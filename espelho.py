# -*- coding: utf-8 -*-
"""Leitura do espelho do 1Doc, sem nunca escrever nele.

`cadeias.carregar()` custa 300 ms porque lê o banco inteiro e recalcula todas as
medianas. Numa interface que refiltra a cada tecla isso é intolerável, então o
resultado fica em memória e só é recalculado quando o coletor mexeu no arquivo.
"""
import os
import sqlite3
import threading
import time

import cadeias
import consulta


def garantir_wal(caminho):
    """Liga WAL no espelho e devolve o modo resultante.

    Sem WAL, o coletor escrevendo de madrugada bloqueia quem estiver consultando,
    e o usuário toma erro de banco travado. Precisa de conexão de escrita, então
    roda uma vez na subida, não a cada consulta.

    Devolve "ausente" sem criar nada quando o arquivo não existe: `sqlite3.connect`
    criaria um banco vazio, e aí `pronto()` passaria a dizer que está tudo bem
    enquanto a primeira consulta estoura com "no such table: pa". É o que
    aconteceria em todo primeiro deploy, antes do coletor rodar uma vez.
    """
    if not os.path.exists(caminho):
        return "ausente"
    con = sqlite3.connect(caminho)
    try:
        return con.execute("PRAGMA journal_mode=WAL").fetchone()[0]
    finally:
        con.close()


class Espelho:
    """Cache de `cadeias.carregar()` invalidado pela data_version do banco."""

    def __init__(self, caminho):
        self.caminho = caminho
        self._con = None
        self._cache = None
        self._versao = None
        self._recarregado_em = None
        self._medianas = None
        self._versao_medianas = None
        self._inicio = None
        self._versao_inicio = None
        # A conexão é uma só, compartilhada entre as threads do pool do servidor.
        # O sqlite3 não serializa duas consultas simultâneas na mesma conexão: o
        # navegador pede /api/coleta e /api/contratacoes juntos no primeiro
        # carregamento, as duas caem em threads diferentes, e sem este lock a
        # conexão estoura com "bad parameter or other API misuse". Acontecia em
        # toda subida do servidor, e nenhum teste pegava porque testes são
        # sequenciais.
        self._lock = threading.Lock()

    def pronto(self):
        return os.path.exists(self.caminho)

    def conexao(self):
        """Conexão somente-leitura, compartilhada. Pública porque quem lê as
        etapas de um PA precisa dela e não deveria abrir a sua própria.

        Quem usa esta conexão fora da classe precisa segurar `lock()`.
        """
        if self._con is None:
            # mode=ro é a garantia dura de que a aplicação não escreve no espelho:
            # o próprio SQLite recusa, em vez de depender de disciplina de código.
            uri = f"file:{self.caminho.replace(os.sep, '/')}?mode=ro"
            self._con = sqlite3.connect(uri, uri=True, check_same_thread=False)
            self._con.row_factory = sqlite3.Row
        return self._con

    def lock(self):
        """O lock que protege a conexão compartilhada, para uso externo."""
        return self._lock

    def etapas_de(self, hash_pa):
        """Trilha de etapas de um PA, na ordem em que aconteceram.

        Mora aqui, e não na camada HTTP, para que o schema do banco tenha um
        dono só: se a tabela `etapa` mudar, muda neste arquivo e mais nenhum.
        """
        with self._lock:
            return self.conexao().execute(
                "SELECT seq, etapa, tipo, data_hora, setor, usuario FROM etapa"
                " WHERE hash=? ORDER BY seq", (hash_pa,)).fetchall()

    def cadeias(self):
        """Recarrega quando outro processo escreveu no banco, senão devolve o cache.

        O sinal é `PRAGMA data_version`, não o mtime do arquivo. Sob WAL, que é o
        modo que `garantir_wal` liga, a escrita do coletor vai para `cadeias.db-wal`
        e o mtime do arquivo principal pode não mudar por horas, até um checkpoint:
        o cache serviria dado velho em silêncio. `data_version` incrementa a cada
        escrita feita por outra conexão, que é exatamente a pergunta aqui.
        """
        if not self.pronto():
            return []
        with self._lock:
            try:
                versao = self.conexao().execute("PRAGMA data_version").fetchone()[0]
            except sqlite3.Error:
                return self._cache or []
            if self._cache is None or versao != self._versao:
                self._cache = cadeias.carregar(self.conexao())
                self._versao = versao
                self._recarregado_em = time.time()
            return self._cache

    def medianas(self):
        """(por_par, por_nome) das durações normais de cada etapa, em cache.

        A tela de detalhe colore cada passagem pela razão sobre a mediana da
        própria etapa; sem cache, cada abertura varreria a tabela `etapa`
        inteira. Invalidada pelo mesmo `data_version` que invalida as cadeias.

        Não chama `self.cadeias()`: o lock é comum, não reentrante, e as duas
        se travariam. A versão é lida aqui dentro.
        """
        if not self.pronto():
            return {}, {}
        with self._lock:
            try:
                versao = self.conexao().execute("PRAGMA data_version").fetchone()[0]
            except sqlite3.Error:
                return self._medianas or ({}, {})
            if self._medianas is None or versao != self._versao_medianas:
                self._medianas = cadeias.medianas_por_etapa(self.conexao())
                self._versao_medianas = versao
            return self._medianas

    def inicio(self):
        """Régua de "aguardando início" (`consulta.regua_de_inicio`), em cache.

        Mesmo padrão de `medianas`: lida sob o lock, invalidada pelo
        `data_version`.
        """
        if not self.pronto():
            return {}, set()
        with self._lock:
            try:
                versao = self.conexao().execute("PRAGMA data_version").fetchone()[0]
            except sqlite3.Error:
                return self._inicio or ({}, set())
            if self._inicio is None or versao != self._versao_inicio:
                self._inicio = consulta.regua_de_inicio(self.conexao().execute(
                    "SELECT p.hash, p.elo, p.data, MIN(e.data_hora) FROM pa p"
                    " LEFT JOIN etapa e ON e.hash = p.hash AND e.tipo = 'entrou'"
                    " GROUP BY p.hash").fetchall())
                self._versao_inicio = versao
            return self._inicio

    def info(self):
        """Dados da faixa de honestidade: quando foi a coleta, quanto tem."""
        if not self.pronto():
            return {"coletado_em": None, "cadeias": 0, "recarregado_em": None}
        lista = self.cadeias()
        coleta = None
        for c in lista:
            v = (c["ponta"] or c["raiz"]).get("coletado_em")
            if v and (coleta is None or v > coleta):
                coleta = v
        return {"coletado_em": coleta, "cadeias": len(lista),
                "recarregado_em": self._recarregado_em}
