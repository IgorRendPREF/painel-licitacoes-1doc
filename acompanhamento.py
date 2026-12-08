# -*- coding: utf-8 -*-
"""O que só existe aqui: usuários e anotações sobre processos.

Banco separado do espelho de propósito. `cadeias.db` é descartável e recoletável;
apagá-lo tem que ser sempre seguro. Se o registro de quem cobrou quem morasse no
mesmo arquivo, uma recoleta poderia levá-lo junto.

A anotação pertence ao PA, não à cadeia. Uma cadeia é calculada em tempo de
execução seguindo `id_emissao_base`, e muda quando um pai que faltava é coletado
(7% das cadeias estão nessa condição). Um `id_emissao` nunca muda. Anotar o PA e
agregar na cadeia é o que mantém o registro estável.
"""
import hashlib
import hmac
import os
import sqlite3
import threading
from datetime import datetime

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuario (
  id INTEGER PRIMARY KEY,
  login TEXT UNIQUE NOT NULL,
  nome TEXT NOT NULL,
  senha_hash TEXT NOT NULL,
  ativo INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS anotacao (
  id INTEGER PRIMARY KEY,
  id_emissao INTEGER NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('cobranca','observacao')),
  texto TEXT,
  quando TEXT NOT NULL,
  registrado_em TEXT NOT NULL,
  usuario_id INTEGER NOT NULL REFERENCES usuario(id),
  destino TEXT
);
CREATE INDEX IF NOT EXISTS idx_anotacao_pa ON anotacao(id_emissao);
-- Arquivamento manual: o 1Doc só finaliza um PA quando todos os setores
-- arquivam, e isso quase nunca acontece. Eventos, não estado: se arquivada ou
-- não é derivado (consulta.arquivo_vigente), inclusive a volta automática
-- quando o processo tramita depois do arquivo.
CREATE TABLE IF NOT EXISTS arquivamento (
  id INTEGER PRIMARY KEY,
  id_emissao INTEGER NOT NULL,
  acao TEXT NOT NULL CHECK (acao IN ('arquivar','desarquivar')),
  motivo TEXT,
  texto TEXT,
  em TEXT NOT NULL,
  usuario_id INTEGER NOT NULL REFERENCES usuario(id)
);
CREATE INDEX IF NOT EXISTS idx_arquivamento_pa ON arquivamento(id_emissao);
-- Quem fez o quê e quando, para a tela de administração. Gravado na mesma
-- transação da ação (registrar, registrar_arquivo...), não pelo chamador:
-- auditoria que depende de cada rota lembrar de chamar acaba com buracos.
CREATE TABLE IF NOT EXISTS atividade (
  id INTEGER PRIMARY KEY,
  em TEXT NOT NULL,
  usuario_id INTEGER NOT NULL,
  acao TEXT NOT NULL,
  id_emissao INTEGER,
  detalhe TEXT
);
CREATE INDEX IF NOT EXISTS idx_atividade_em ON atividade(em);
"""

# Ações que entram no registro. As do PA levam `id_emissao`.
ACOES = ("cobranca", "observacao", "arquivar", "desarquivar", "coleta",
         "usuario_criado", "usuario_desativado", "usuario_reativado",
         "senha_redefinida")

# Parâmetros do scrypt, medidos em ~500ms por verificação nesta máquina (ver
# task-6-report.md). OWASP considera N=2**14 seguro só com p=5; preferimos
# subir N a inflar p, então N=2**16, r=8, p=2. Ficam gravados em cada hash
# (formato abaixo), então subir estes valores no futuro não invalida logins
# antigos: `_confere` sempre deriva com os parâmetros lidos do registro, nunca
# com estas constantes.
_N, _R, _P = 2 ** 16, 8, 2

# Serializa as escritas nesta conexão compartilhada (`check_same_thread=False`,
# usada por múltiplas threads do pool do FastAPI). Sem isso, o commit() de uma
# thread pode fechar a transação implícita do INSERT de outra no meio.
_escrita = threading.Lock()

# Hash de preenchimento para `autenticar` gastar o mesmo tempo quando o login
# não existe (ver função abaixo). Calculado uma vez, na primeira necessidade,
# para não pagar ~450ms na importação do módulo. Lock próprio, separado de
# `_escrita`: é inicialização, não persistência, e não há motivo para uma
# travar a outra.
_lock_preenchimento = threading.Lock()
_hash_preenchimento_cache = None


def criar_esquema(con):
    con.executescript(ESQUEMA)
    colunas = [r[1] for r in con.execute("PRAGMA table_info(usuario)")]
    if "admin" not in colunas:
        # Migração de 2026-11-03: o login `admin`, que já existia, vira o
        # primeiro administrador.
        con.execute("ALTER TABLE usuario ADD COLUMN admin INTEGER NOT NULL DEFAULT 0")
        con.execute("UPDATE usuario SET admin=1 WHERE login='admin'")
    if con.execute("SELECT COUNT(*) FROM atividade").fetchone()[0] == 0:
        # Primeira vez: o que já estava gravado entra no registro.
        con.execute(
            "INSERT INTO atividade (em, usuario_id, acao, id_emissao, detalhe)"
            " SELECT registrado_em, usuario_id, tipo, id_emissao, texto FROM anotacao")
        con.execute(
            "INSERT INTO atividade (em, usuario_id, acao, id_emissao, detalhe)"
            " SELECT em, usuario_id, acao, id_emissao,"
            " COALESCE(motivo, '') || COALESCE(': ' || texto, '') FROM arquivamento")
    con.commit()


def _atividade(con, usuario_id, acao, id_emissao=None, detalhe=None, em=None):
    """Grava no registro. Sem commit: quem chama está dentro de `_escrita` e
    faz o commit junto com a ação."""
    assert acao in ACOES, acao
    con.execute(
        "INSERT INTO atividade (em, usuario_id, acao, id_emissao, detalhe) VALUES (?,?,?,?,?)",
        (em or datetime.now().strftime("%Y-%m-%d %H:%M:%S"), usuario_id, acao,
         id_emissao, detalhe))


def registrar_atividade(con, usuario_id, acao, id_emissao=None, detalhe=None):
    with _escrita:
        _atividade(con, usuario_id, acao, id_emissao, detalhe)
        con.commit()


def atividades(con, usuario_id=None, limite=500):
    filtro, args = ("WHERE a.usuario_id=?", [usuario_id]) if usuario_id else ("", [])
    return [dict(r) for r in con.execute(
        f"SELECT a.id, a.em, a.acao, a.id_emissao, a.detalhe, a.usuario_id,"
        f" COALESCE(u.nome, 'Usuário removido') AS autor FROM atividade a"
        f" LEFT JOIN usuario u ON u.id = a.usuario_id {filtro}"
        f" ORDER BY a.em DESC, a.id DESC LIMIT ?", args + [limite])]


def usuarios(con):
    return [dict(r) for r in con.execute(
        "SELECT id, login, nome, ativo, admin, criado_em FROM usuario ORDER BY nome")]


def definir_ativo(con, usuario_id, ativo, por):
    with _escrita:
        cur = con.execute("UPDATE usuario SET ativo=? WHERE id=?", (int(ativo), usuario_id))
        if cur.rowcount:
            login = con.execute("SELECT login FROM usuario WHERE id=?", (usuario_id,)).fetchone()[0]
            _atividade(con, por, "usuario_reativado" if ativo else "usuario_desativado",
                       detalhe=login)
        con.commit()
        return cur.rowcount > 0


def _maxmem(n, r, p):
    """`hashlib.scrypt` recusa N grande sem `maxmem` explícito. A memória do
    algoritmo é ~128*r*N por lane de paralelismo; soma-se 1 MiB de folga."""
    return 128 * r * n * max(p, 1) + 1024 * 1024


def _derivar(senha, sal, n, r, p):
    return hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=n, r=r, p=p,
                           dklen=32, maxmem=_maxmem(n, r, p))


def _hash(senha, sal=None):
    sal = sal or os.urandom(16)
    dk = _derivar(senha, sal, _N, _R, _P)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${dk.hex()}"


def _hash_preenchimento():
    """Hash com o mesmo formato de um registro real, para `autenticar` derivar
    contra ele quando o login não existe. Sem isso, o `or` de curto-circuito
    faria o caso "login inexistente" custar ~0.1ms contra os ~450ms do caso
    "senha errada" — uma diferença de milhares de vezes, medível por
    cronômetro mesmo com ruído de rede, que entrega quais logins existem tão
    bem quanto uma mensagem de erro diferente entregaria.

    Calculado uma vez (lazy, protegido por `_lock_preenchimento` para duas
    chamadas concorrentes não derivarem em paralelo à toa) e cacheado.
    `autenticar` chama esta função incondicionalmente, antes de saber se o
    login existe, então a variação fica restrita à primeira chamada de todo o
    processo (contra as demais, já com cache quente) e não distingue login
    existente de inexistente — as duas passam pelo mesmo aquecimento.
    """
    global _hash_preenchimento_cache
    if _hash_preenchimento_cache is None:
        with _lock_preenchimento:
            if _hash_preenchimento_cache is None:
                _hash_preenchimento_cache = _hash("preenchimento-nao-e-senha-de-ninguem")
    return _hash_preenchimento_cache


def _confere(senha, guardado):
    """Confere a senha contra o formato `scrypt$<n>$<r>$<p>$<sal>$<derivado>`.

    N, r e p vêm do próprio registro, não das constantes do módulo: assim um
    hash antigo continua verificável depois que o custo padrão for aumentado.
    Qualquer formato inesperado recusa a senha em vez de derrubar a chamada:
    tanto malformação estrutural (vazio, sem `$`, campos a mais ou a menos,
    sal/derivado que não seja hexadecimal) quanto N/r/p sintaticamente
    inteiros mas que o próprio `hashlib.scrypt` rejeita (N que não é potência
    de 2, N ou r zero/negativo, N grande demais para C long). `_derivar` por
    isso também roda dentro do bloco protegido, não só o parsing: um
    `senha_hash` corrompido não pode virar erro 500 no login por nenhuma das
    duas portas.
    """
    try:
        partes = guardado.split("$")
        if len(partes) != 6 or partes[0] != "scrypt":
            return False
        _, n, r, p, sal_hex, dk_hex = partes
        n, r, p = int(n), int(r), int(p)
        sal = bytes.fromhex(sal_hex)
        esperado = bytes.fromhex(dk_hex)
        obtido = _derivar(senha, sal, n, r, p)
    except (ValueError, AttributeError, TypeError, OverflowError):
        return False
    return hmac.compare_digest(obtido, esperado)


def criar_usuario(con, login, nome, senha, admin=False, por=None):
    """`por` é o administrador que cadastrou; None pela linha de comando."""
    hash_ = _hash(senha)
    with _escrita:
        cur = con.execute(
            "INSERT INTO usuario (login, nome, senha_hash, criado_em, admin) VALUES (?,?,?,?,?)",
            (login, nome, hash_, datetime.now().isoformat(timespec="seconds"), int(admin)))
        if por is not None:
            _atividade(con, por, "usuario_criado", detalhe=login + (" (admin)" if admin else ""))
        con.commit()
        return cur.lastrowid


def usuario_ativo(con, usuario_id):
    """Usuário se ainda estiver ativo, senão None. Consulta indexada por
    chave primária, a cada requisição: desativar alguém precisa surtir
    efeito na próxima requisição da sessão dele, não só no próximo login."""
    r = con.execute("SELECT id, login, nome, admin FROM usuario WHERE id=? AND ativo=1",
                    (usuario_id,)).fetchone()
    return {**dict(r), "admin": bool(r["admin"])} if r is not None else None


def redefinir_senha(con, login, senha, por=None):
    """Troca o hash de um usuário existente. Devolve False se o login não existir.

    É o caminho normal para senha esquecida. Sem ele, o operador apagava e
    recriava o usuário (login é UNIQUE); como `PRAGMA foreign_keys` vem
    desligado, o INNER JOIN de `anotacoes_de`/`anotacoes_por_pa` faria o
    histórico dessa pessoa sumir de toda tela em silêncio.
    """
    hash_ = _hash(senha)
    with _escrita:
        cur = con.execute("UPDATE usuario SET senha_hash=? WHERE login=?",
                          (hash_, login))
        if cur.rowcount and por is not None:
            _atividade(con, por, "senha_redefinida", detalhe=login)
        con.commit()
        return cur.rowcount > 0


def autenticar(con, login, senha):
    # Aquece o cache do hash de preenchimento incondicionalmente, antes de
    # saber se o login existe. Se isso só acontecesse no ramo "não existe" (só
    # ali que o valor é usado), a primeiríssima chamada de todo o processo
    # ainda denunciaria a diferença: um login existente sempre custaria ~450ms
    # nessa chamada, enquanto um login inexistente custaria ~900ms (aquece +
    # deriva) só dessa vez. Chamar aqui, sempre, faz as duas primeiras
    # chamadas — existente ou não — pagarem o mesmo aquecimento.
    preenchimento = _hash_preenchimento()
    r = con.execute(
        "SELECT id, login, nome, senha_hash FROM usuario WHERE login=? AND ativo=1",
        (login,)).fetchone()
    # Deriva sempre, exista ou não o login: um `or` de curto-circuito que só
    # roda `_confere` quando `r` existe faz o caso "não existe" custar ~0.1ms
    # contra os ~450ms do caso "senha errada" — um oráculo de tempo que entrega
    # quais logins existem tão bem quanto uma mensagem de erro diferente.
    alvo = r["senha_hash"] if r is not None else preenchimento
    confere = _confere(senha, alvo)
    if r is None or not confere:
        return None
    return {"id": r["id"], "login": r["login"], "nome": r["nome"]}


def registrar(con, id_emissao, tipo, texto, usuario_id, quando=None, destino=None):
    agora = datetime.now()
    with _escrita:
        cur = con.execute(
            "INSERT INTO anotacao (id_emissao, tipo, texto, quando, registrado_em,"
            " usuario_id, destino) VALUES (?,?,?,?,?,?,?)",
            (id_emissao, tipo, texto, quando or agora.date().isoformat(),
             agora.isoformat(timespec="seconds"), usuario_id, destino))
        _atividade(con, usuario_id, tipo, id_emissao, texto)
        con.commit()
        return cur.lastrowid


def anotacoes_de(con, ids_emissao):
    """Todas as anotações dos PAs de uma cadeia, mais recente primeiro."""
    ids = [i for i in ids_emissao if i is not None]
    if not ids:
        return []
    marcas = ",".join("?" * len(ids))
    # LEFT JOIN, não INNER: se o autor for apagado (ex.: no lugar de redefinir
    # a senha), a anotação continua aparecendo em vez de sumir em silêncio.
    return [dict(r) for r in con.execute(
        f"SELECT a.id, a.id_emissao, a.tipo, a.texto, a.quando, a.registrado_em,"
        f" a.destino, COALESCE(u.nome, 'Usuário removido') AS autor FROM anotacao a"
        f" LEFT JOIN usuario u ON u.id = a.usuario_id"
        f" WHERE a.id_emissao IN ({marcas})"
        f" ORDER BY a.quando DESC, a.id DESC", ids)]


def anotacoes_por_pa(con):
    """Todas as anotações do banco, agrupadas por PA, numa consulta só.

    A lista de gargalos precisa do sinal de cobrança para as 146 linhas de uma
    vez. Chamar `anotacoes_de` por linha faria 146 consultas para trazer, quase
    sempre, nada: a tabela inteira cabe numa varredura.
    """
    saida = {}
    for r in con.execute(
            "SELECT a.id, a.id_emissao, a.tipo, a.texto, a.quando, a.registrado_em,"
            " a.destino, COALESCE(u.nome, 'Usuário removido') AS autor FROM anotacao a"
            " LEFT JOIN usuario u ON u.id = a.usuario_id"
            " ORDER BY a.quando DESC, a.id DESC"):
        saida.setdefault(r["id_emissao"], []).append(dict(r))
    return saida


def ultima_cobranca(con, ids_emissao):
    for a in anotacoes_de(con, ids_emissao):
        if a["tipo"] == "cobranca":
            return a
    return None


def cobrado_e_parado(anotacoes, ultima_movimentacao, hoje):
    """Dias desde a cobrança, se o processo não se mexeu depois dela.

    É o único sinal derivado do sistema: uma contratação cobrada há vinte dias
    que continua parada vale mais atenção que uma nunca cobrada. Devolve None
    quando não houve cobrança ou quando o processo andou depois dela. Com mais
    de uma cobrança, usa a mais recente.

    Limitação de granularidade, não corrigida de propósito: a comparação
    trunca em dia (`[:10]`). Cobrança e movimentação no mesmo dia contam como
    "parado", mesmo que a movimentação tenha sido horas depois da cobrança,
    porque nem `quando` nem `ultima_movimentacao` garantem hora confiável em
    todas as fontes.
    """
    cobrancas = [a for a in anotacoes if a["tipo"] == "cobranca"]
    if not cobrancas:
        return None
    quando = max(a["quando"] for a in cobrancas)
    try:
        d_cobranca = datetime.strptime(quando[:10], "%Y-%m-%d")
        d_mov = datetime.strptime(str(ultima_movimentacao).strip()[:10], "%Y-%m-%d")
    except (ValueError, AttributeError):
        return None
    if d_mov > d_cobranca:
        return None
    return max((hoje - d_cobranca).days, 0)


def registrar_arquivo(con, id_emissao, acao, usuario_id, motivo=None, texto=None):
    # Formato do 1Doc ("AAAA-MM-DD HH:MM:SS"), não isoformat: é comparado com
    # `ultima_tramitacao` por `cadeias.quando`, que não lê o "T".
    em = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _escrita:
        cur = con.execute(
            "INSERT INTO arquivamento (id_emissao, acao, motivo, texto, em, usuario_id)"
            " VALUES (?,?,?,?,?,?)", (id_emissao, acao, motivo, texto, em, usuario_id))
        _atividade(con, usuario_id, acao, id_emissao,
                   (motivo or "") + (f": {texto}" if texto else "") or None, em=em)
        con.commit()
        return cur.lastrowid


def arquivos_por_pa(con):
    """Todos os eventos de arquivamento, por PA, mais recente primeiro. A tabela
    inteira numa consulta: a lista de compras precisa dela para todas as linhas."""
    saida = {}
    for r in con.execute(
            "SELECT a.id, a.id_emissao, a.acao, a.motivo, a.texto, a.em,"
            " COALESCE(u.nome, 'Usuário removido') AS autor FROM arquivamento a"
            " LEFT JOIN usuario u ON u.id = a.usuario_id ORDER BY a.em DESC, a.id DESC"):
        saida.setdefault(r["id_emissao"], []).append(dict(r))
    return saida
