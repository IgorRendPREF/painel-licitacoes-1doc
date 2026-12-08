# Sistema de gargalos do Secretário de Administração — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dar ao Secretário de Administração uma aplicação web onde ele procura uma contratação, vê em que etapa está e desde quando, e registra que já cobrou alguém a respeito.

**Architecture:** Um backend FastAPI serve JSON a partir de dois SQLite: `cadeias.db` (espelho do 1Doc, aberto somente para leitura, com cache em memória invalidado por `mtime`) e `acompanhamento.db` (escrita: usuários e anotações). Toda regra fica em módulos de domínio que não sabem o que é HTTP (`cadeias.py` existente, `consulta.py` e `acompanhamento.py` novos); `api/` só traduz HTTP. O frontend é uma SPA React compilada pelo Vite, cujo `dist` é versionado e servido pelo próprio FastAPI num único processo e numa única porta.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, itsdangerous, sqlite3 e hashlib da biblioteca padrão, pytest, httpx (só teste). React 18 + TypeScript + Vite, Vitest.

## Global Constraints

- **A aplicação NUNCA escreve em `cadeias.db`.** Conexão sempre aberta em `file:...?mode=ro`.
- **Dependências novas de produção, somente estas três:** `fastapi`, `uvicorn`, `itsdangerous`. Fixadas em `requirements.txt`. `httpx` e `pytest` vão em `requirements-dev.txt`.
- **Node só em desenvolvimento.** `web/dist` é versionado; produção roda com Python apenas.
- **Nenhuma alteração em `cadeias.py`, `1doc_cadeia_licitacao.py` ou `1doc_painel.py`.** Os 38 testes existentes devem continuar passando sem edição.
- **Todo cálculo de "hoje" entra por parâmetro**, para o teste ser determinístico.
- **Texto de tela em português, sem travessão** (o projeto usa vírgula, dois-pontos ou parênteses).
- **Prefixo dos setores da Secretaria de Administração:** `PMM-SADM` (22 setores distintos no banco).
- **Métrica de atraso:** a de `cadeias.py`, razão entre `dias_na_etapa` e a mediana da etapa com piso de meio dia. Nenhuma medida nova além de "cobrado e parado desde então".
- **Faixas de atraso:** `[(0,1.5),(1.5,3),(3,6),(6,∞)]`, iguais às de `1doc_painel.py`.
- **Tema claro.** A escala de cor de idade precisa ser reverificada em contraste sobre fundo claro; os tokens de `DESIGN.md` foram medidos sobre fundo escuro e não valem aqui.

---

## Estrutura de arquivos

| Arquivo | Responsabilidade |
|---|---|
| `consulta.py` (novo) | Domínio da consulta: partição SADM/terceiros, filtro, busca, ordenação, projeção de linha. Não sabe o que é HTTP nem SQL. |
| `espelho.py` (novo) | Abre `cadeias.db` somente para leitura, garante WAL, e mantém em memória o resultado de `cadeias.carregar()` invalidado por `mtime`. |
| `acompanhamento.py` (novo) | Domínio do banco de escrita: esquema, usuários, hash de senha, anotações, sinal "cobrado e parado desde então". |
| `api/main.py` (novo) | Cria o app, registra rotas, monta o `dist`. |
| `api/esquemas.py` (novo) | Modelos Pydantic do contrato HTTP. |
| `api/rotas_contratacoes.py` (novo) | Endpoints de leitura. |
| `api/auth.py` (novo) | Sessão, login, dependência de usuário logado, limite de tentativas. |
| `api/rotas_anotacoes.py` (novo) | Endpoints de escrita. |
| `api/usuarios.py` (novo) | Comando de linha para criar e listar usuários. |
| `web/` (novo) | Projeto Vite. `src/api.ts`, `src/tipos.ts`, `src/telas/Gargalos.tsx`, `src/telas/Contratacao.tsx`, `src/telas/Login.tsx`, `src/componentes/*`. |
| `tests/test_consulta.py`, `tests/test_acompanhamento.py`, `tests/test_api.py` (novos) | Testes de unidade e de contrato HTTP. |

**Ponto de corte:** ao fim da Task 5 o sistema de leitura está completo e utilizável num único processo. Tasks 6 a 8 acrescentam autenticação e anotações.

---

### Task 1: Domínio da consulta

**Files:**
- Create: `consulta.py`
- Create: `tests/test_consulta.py`

**Interfaces:**
- Consumes: `cadeias.carregar(con)` — lista de dicts com as chaves `membros`, `raiz`, `ponta`, `parcial`, `estado`, `ciclo_compra`, `dias_sem_mover`, `dias_na_etapa`, `normal`, `razao`, `irmaos_no_elo`. Cada PA tem `ano, assunto_nome, coletado_em, data, destino_setor, elo, etapa_atual, hash, id_assunto, id_emissao, id_emissao_base, num, objeto, origem_setor, situacao, total_despachos, ultima_movimentacao`.
- Produces:
  - `PREFIXO_SADM: str`
  - `na_minha_mao(cadeia) -> bool`
  - `ativas_do_ciclo(cadeias) -> list[dict]`
  - `filtrar(lista, q="", grupo="todos", setor="", secretaria="", so_atrasadas=False) -> list[dict]`
  - `ordenar(lista) -> list[dict]`
  - `para_linha(cadeia) -> dict` com as chaves `id, objeto, demandante, onde, elo, etapa, pa, dias, normal, quieto, razao, faixa, parcial, irmaos, grupo`
  - `resumo(lista) -> dict` com `total, minha_mao, terceiros, por_setor`

- [ ] **Step 1: Escrever o teste que falha**

Criar `tests/test_consulta.py`:

```python
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import consulta


def cadeia(id_emissao=1, destino="PMM-SADM-DGA-SCL-SAC - Central de Análise",
           origem="PMM-SMS - Secretaria de Saúde", objeto="Merenda escolar",
           etapa="Publicação", elo="licitacao", razao=4.0, dias=30, quieto=3,
           estado="ativa", ciclo=True, parcial=False, irmaos=0, normal=7.5):
    ponta = {"id_emissao": id_emissao, "num": id_emissao, "ano": 2026,
             "elo": elo, "etapa_atual": etapa, "destino_setor": destino,
             "assunto_nome": "Pregão Eletrônico", "hash": f"H{id_emissao}"}
    return {"membros": [ponta], "raiz": {"objeto": objeto, "origem_setor": origem},
            "ponta": ponta, "parcial": parcial, "estado": estado,
            "ciclo_compra": ciclo, "dias_sem_mover": quieto, "dias_na_etapa": dias,
            "normal": normal, "razao": razao, "irmaos_no_elo": irmaos}


def test_na_minha_mao_olha_o_setor_onde_esta_nao_quem_demandou():
    # O demandante é a Saúde, mas o processo está parado num setor da SADM:
    # é o Secretário de Administração que segura, e é o que o sistema existe
    # para mostrar.
    assert consulta.na_minha_mao(cadeia(destino="PMM-SADM-DGA-SCL-SAC - Central"))
    assert not consulta.na_minha_mao(
        cadeia(destino="PMM-ADV-ADM - Procuradoria de Licitações"))


def test_na_minha_mao_com_setor_ausente_nao_quebra():
    c = cadeia()
    c["ponta"]["destino_setor"] = None
    assert consulta.na_minha_mao(c) is False


def test_ativas_do_ciclo_descarta_dormente_e_fora_do_ciclo():
    lista = [cadeia(1), cadeia(2, estado="dormente"), cadeia(3, ciclo=False)]
    assert [c["ponta"]["id_emissao"] for c in consulta.ativas_do_ciclo(lista)] == [1]


def test_para_linha_projeta_os_campos_da_tela():
    l = consulta.para_linha(cadeia(7))
    assert l["id"] == 7
    assert l["objeto"] == "Merenda escolar"
    assert l["demandante"] == "Secretaria de Saúde"
    assert l["onde"] == "Licitação · Publicação"
    assert l["grupo"] == "minha_mao"
    assert l["faixa"] == "age-2"          # razão 4.0 cai em 3x a 6x


def test_para_linha_nomeia_a_ponta_sem_etapa():
    l = consulta.para_linha(cadeia(8, etapa=None, razao=None, dias=None))
    assert l["onde"] == "Licitação · sem etapa registrada"
    assert l["faixa"] is None


def test_filtrar_por_busca_acha_no_objeto_e_no_numero_do_pa():
    lista = [cadeia(1, objeto="Merenda escolar"), cadeia(2, objeto="Asfalto")]
    assert [c["id"] for c in consulta.filtrar(lista, q="merenda")] == [1]
    assert [c["id"] for c in consulta.filtrar(lista, q="2/2026")] == [2]


def test_filtrar_ignora_acento_e_caixa_na_busca():
    lista = [cadeia(1, objeto="Aquisição de LUMINÁRIAS")]
    assert len(consulta.filtrar(lista, q="luminarias")) == 1
    assert len(consulta.filtrar(lista, q="AQUISICAO")) == 1


def test_filtrar_por_grupo():
    lista = [cadeia(1, destino="PMM-SADM-X - Um"),
             cadeia(2, destino="PMM-ADV-ADM - Procuradoria")]
    assert [c["id"] for c in consulta.filtrar(lista, grupo="minha_mao")] == [1]
    assert [c["id"] for c in consulta.filtrar(lista, grupo="terceiros")] == [2]


def test_filtrar_so_atrasadas_usa_o_limite_de_uma_vez_e_meia():
    lista = [cadeia(1, razao=4.0), cadeia(2, razao=1.2), cadeia(3, razao=None)]
    assert [c["id"] for c in consulta.filtrar(lista, so_atrasadas=True)] == [1]


def test_ordenar_por_faixa_e_depois_por_dias():
    lista = [cadeia(1, razao=2.0, dias=500), cadeia(2, razao=10.0, dias=10),
             cadeia(3, razao=10.0, dias=40)]
    assert [c["id"] for c in consulta.ordenar(lista)] == [3, 2, 1]


def test_ordenar_manda_quem_nao_tem_mediana_para_o_fim_pela_movimentacao():
    lista = [cadeia(1, razao=None, dias=None, quieto=80),
             cadeia(2, razao=2.0, dias=5),
             cadeia(3, razao=None, dias=None, quieto=3)]
    assert [c["id"] for c in consulta.ordenar(lista)] == [2, 3, 1]


def test_resumo_conta_os_dois_grupos_e_os_setores():
    lista = [cadeia(1, destino="PMM-SADM-A - Central"),
             cadeia(2, destino="PMM-SADM-A - Central"),
             cadeia(3, destino="PMM-ADV-ADM - Procuradoria")]
    r = consulta.resumo(lista)
    assert r["total"] == 3
    assert r["minha_mao"] == 2
    assert r["terceiros"] == 1
    assert r["por_setor"][0] == {"setor": "Central", "n": 2, "grupo": "minha_mao"}
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'consulta'`

- [ ] **Step 3: Escrever a implementação**

Criar `consulta.py`:

```python
# -*- coding: utf-8 -*-
"""Consulta sobre as cadeias, do ponto de vista do Secretário de Administração.

A pergunta que este módulo responde não é "quem pediu", é "quem está segurando".
O Setor de Compras e Licitações fica sob a Secretaria de Administração e processa
compra de todas as secretarias: o Secretário precisa separar o que está na mão
dele do que está esperando terceiros, porque a ação é diferente em cada caso.

Não sabe o que é HTTP nem SQL. Recebe a lista que `cadeias.carregar()` devolve.
"""
import unicodedata

# Prefixo dos 22 setores sob a Secretaria de Administração.
PREFIXO_SADM = "PMM-SADM"

# Iguais às de 1doc_painel.py: a régua de atraso é a mesma nos dois sistemas.
FAIXAS = [(0.0, 1.5, "age-0"), (1.5, 3.0, "age-1"),
          (3.0, 6.0, "age-2"), (6.0, float("inf"), "age-3")]

LIMITE_ATRASO = 1.5

ROTULO_ELO = {"instrucao": "Instrução", "licitacao": "Licitação",
              "contrato": "Contrato", "execucao": "Execução"}


def _sem_acento(t):
    """Busca em português tem que achar "luminarias" quando o texto diz
    "LUMINÁRIAS": ninguém digita acento numa caixa de busca."""
    t = unicodedata.normalize("NFKD", str(t or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def _faixa(razao):
    if razao is None:
        return None
    for lo, hi, token in FAIXAS:
        if lo <= razao < hi:
            return token
    return "age-3"


def _curto(setor):
    """'PMM-SADM-DGA-SCL-SAC - Central de Análise' -> 'Central de Análise'."""
    t = (setor or "").strip()
    return t.split(" - ", 1)[1] if " - " in t else t


def na_minha_mao(cadeia):
    """A contratação está parada em setor sob o comando do Secretário?

    Olha o setor onde o processo ESTÁ, não quem o demandou. Pelo demandante, o
    recorte teria uma contratação ativa; por onde está parado, tem oitenta.
    """
    ponta = cadeia.get("ponta") or {}
    return (ponta.get("destino_setor") or "").startswith(PREFIXO_SADM)


def ativas_do_ciclo(cadeias):
    return [c for c in cadeias if c["estado"] == "ativa" and c["ciclo_compra"]]


def para_linha(cadeia):
    """A projeção que a tela consome. Decide o que o Secretário vê."""
    p = cadeia["ponta"]
    elo = ROTULO_ELO.get(p.get("elo") or "", "?")
    etapa = p.get("etapa_atual") or "sem etapa registrada"
    return {
        "id": p["id_emissao"],
        "objeto": cadeia["raiz"].get("objeto") or "",
        "demandante": _curto(cadeia["raiz"].get("origem_setor")),
        "onde": f"{elo} · {etapa}",
        "elo": p.get("elo") or "",
        "etapa": etapa,
        "setor": _curto(p.get("destino_setor")),
        "pa": f"{p.get('num')}/{p.get('ano')}",
        "dias": cadeia["dias_na_etapa"],
        "normal": cadeia["normal"],
        "quieto": cadeia["dias_sem_mover"],
        "razao": cadeia["razao"],
        "faixa": _faixa(cadeia["razao"]),
        "parcial": cadeia["parcial"],
        "irmaos": cadeia["irmaos_no_elo"],
        "grupo": "minha_mao" if na_minha_mao(cadeia) else "terceiros",
    }


def filtrar(lista, q="", grupo="todos", setor="", secretaria="", so_atrasadas=False):
    """Filtra linhas já projetadas por `para_linha`, ou cadeias cruas.

    Aceita os dois para o chamador não precisar projetar duas vezes: se o item
    não tem a chave `id`, ele é projetado aqui.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    alvo = _sem_acento(q)
    saida = []
    for l in linhas:
        if grupo != "todos" and l["grupo"] != grupo:
            continue
        if setor and l["setor"] != setor:
            continue
        if secretaria and l["demandante"] != secretaria:
            continue
        if so_atrasadas and (l["razao"] is None or l["razao"] < LIMITE_ATRASO):
            continue
        if alvo and alvo not in _sem_acento(l["objeto"]) and alvo not in _sem_acento(l["pa"]):
            continue
        saida.append(l)
    return saida


def ordenar(lista):
    """Por faixa de atraso e, dentro dela, por dias parado.

    Ordenar pela razão crua deixaria a coluna de dias visualmente fora de ordem,
    o que se lê como tabela quebrada. Quem não tem mediana de referência não tem
    faixa e vai para o fim, ordenado pela movimentação mais recente.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    ordem = {tok: i for i, (_, _, tok) in enumerate(reversed(FAIXAS))}

    def chave(l):
        if l["razao"] is None:
            return (99, l["quieto"] if l["quieto"] is not None else 10 ** 6)
        return (ordem[l["faixa"]], -(l["dias"] or 0))

    return sorted(linhas, key=chave)


def resumo(lista):
    """Contagens do cabeçalho: quanto está na minha mão, quanto espera terceiros."""
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    por_setor = {}
    for l in linhas:
        d = por_setor.setdefault(l["setor"], {"setor": l["setor"], "n": 0,
                                              "grupo": l["grupo"]})
        d["n"] += 1
    return {
        "total": len(linhas),
        "minha_mao": sum(1 for l in linhas if l["grupo"] == "minha_mao"),
        "terceiros": sum(1 for l in linhas if l["grupo"] == "terceiros"),
        "por_setor": sorted(por_setor.values(), key=lambda x: -x["n"]),
    }
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: PASS nos 12 testes

- [ ] **Step 5: Conferir contra o banco real**

Run:
```bash
python -c "import sqlite3, cadeias, consulta; con=sqlite3.connect('cadeias.db'); con.row_factory=sqlite3.Row; a=consulta.ativas_do_ciclo(cadeias.carregar(con)); r=consulta.resumo(a); print(r['total'], r['minha_mao'], r['terceiros']); print(r['por_setor'][:3])"
```
Expected: `146 80 66` (ou números próximos se o banco tiver sido recoletado), e a Procuradoria de Licitações no topo de `por_setor` com grupo `terceiros`

- [ ] **Step 6: Commit**

```bash
git add consulta.py tests/test_consulta.py
git commit -m "feat: consulta por onde o processo esta parado, nao por quem demandou"
```

---

### Task 2: Acesso ao espelho, somente leitura e com cache

**Files:**
- Create: `espelho.py`
- Create: `tests/test_espelho.py`

**Interfaces:**
- Consumes: `cadeias.carregar(con)`
- Produces:
  - `garantir_wal(caminho) -> str` (devolve o journal_mode resultante)
  - `Espelho(caminho)` com `.cadeias() -> list[dict]`, `.conexao() -> sqlite3.Connection`, `.etapas_de(hash_pa) -> list[sqlite3.Row]`, `.info() -> dict` com `coletado_em, cadeias, recarregado_em`, e `.pronto() -> bool`

- [ ] **Step 1: Escrever o teste que falha**

Criar `tests/test_espelho.py`:

```python
import os
import sqlite3
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import espelho
from test_cadeias import DDL_TESTE


def banco_em_arquivo(tmp_path, n=2):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    for i in range(1, n + 1):
        con.execute(
            "INSERT INTO pa (hash, id_emissao, num, ano, id_assunto, assunto_nome,"
            " elo, objeto, data, origem_setor, destino_setor, situacao,"
            " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"H{i}", i, i, 2026, 44068, "Requisição de Compra", "instrucao",
             "obj", "2026-01-01", "SEC - Secretaria", "PMM-SADM-X - Setor",
             "Recebido", 0, "Análise", "2026-07-20 10:00:00", "2026-07-28 00:00:00"))
    con.commit()
    con.close()
    return caminho


def test_garantir_wal_liga_o_modo_wal(tmp_path):
    caminho = banco_em_arquivo(tmp_path)
    assert espelho.garantir_wal(caminho) == "wal"


def test_garantir_wal_nao_cria_banco_fantasma(tmp_path):
    """sqlite3.connect criaria o arquivo vazio, e aí pronto() mentiria: diria que
    está tudo bem enquanto a primeira consulta estoura com "no such table: pa".
    É o que aconteceria em todo primeiro deploy."""
    caminho = str(tmp_path / "ainda_nao_existe.db")
    assert espelho.garantir_wal(caminho) == "ausente"
    assert not os.path.exists(caminho)
    assert espelho.Espelho(caminho).pronto() is False


def test_espelho_le_as_cadeias(tmp_path):
    e = espelho.Espelho(banco_em_arquivo(tmp_path, n=3))
    assert len(e.cadeias()) == 3


def test_espelho_nao_relê_enquanto_o_arquivo_nao_muda(tmp_path):
    e = espelho.Espelho(banco_em_arquivo(tmp_path))
    e.cadeias()
    primeira = e.info()["recarregado_em"]
    e.cadeias()
    assert e.info()["recarregado_em"] == primeira


def test_espelho_relê_quando_o_coletor_mexe_no_arquivo(tmp_path):
    """Em WAL, que é o modo que a aplicação liga: a escrita vai para o arquivo
    -wal e o mtime do principal não muda. Se a invalidação olhasse o mtime, este
    teste falharia, e em produção o cache serviria dado velho em silêncio."""
    caminho = banco_em_arquivo(tmp_path, n=1)
    assert espelho.garantir_wal(caminho) == "wal"
    e = espelho.Espelho(caminho)
    assert len(e.cadeias()) == 1

    time.sleep(0.01)
    con = sqlite3.connect(caminho)
    con.execute(
        "INSERT INTO pa (hash, id_emissao, num, ano, id_assunto, assunto_nome,"
        " elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES ('H9',9,9,2026,44068,'Requisição de Compra','instrucao','obj',"
        " '2026-01-01','SEC - S','PMM-SADM-X - S','Recebido',0,'Análise',"
        " '2026-07-20 10:00:00','2026-07-28 00:00:00')")
    con.commit()
    con.close()

    assert len(e.cadeias()) == 2


def test_espelho_nao_escreve_no_banco(tmp_path):
    e = espelho.Espelho(banco_em_arquivo(tmp_path))
    e.cadeias()
    with pytest.raises(sqlite3.OperationalError):
        e.conexao().execute("DELETE FROM pa")


def test_espelho_sem_arquivo_nao_estoura(tmp_path):
    e = espelho.Espelho(str(tmp_path / "nao_existe.db"))
    assert e.pronto() is False
    assert e.cadeias() == []
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_espelho.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'espelho'`

- [ ] **Step 3: Escrever a implementação**

Criar `espelho.py`:

```python
# -*- coding: utf-8 -*-
"""Leitura do espelho do 1Doc, sem nunca escrever nele.

`cadeias.carregar()` custa 300 ms porque lê o banco inteiro e recalcula todas as
medianas. Numa interface que refiltra a cada tecla isso é intolerável, então o
resultado fica em memória e só é recalculado quando o coletor mexeu no arquivo.
"""
import os
import sqlite3
import time
from datetime import datetime

import cadeias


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
    """Cache de `cadeias.carregar()` invalidado pelo mtime do arquivo."""

    def __init__(self, caminho):
        self.caminho = caminho
        self._con = None
        self._cache = None
        self._versao = None
        self._recarregado_em = None

    def pronto(self):
        return os.path.exists(self.caminho)

    def conexao(self):
        """Conexão somente-leitura, compartilhada. Pública porque quem lê as
        etapas de um PA precisa dela e não deveria abrir a sua própria."""
        if self._con is None:
            # mode=ro é a garantia dura de que a aplicação não escreve no espelho:
            # o próprio SQLite recusa, em vez de depender de disciplina de código.
            uri = f"file:{self.caminho.replace(os.sep, '/')}?mode=ro"
            self._con = sqlite3.connect(uri, uri=True, check_same_thread=False)
            self._con.row_factory = sqlite3.Row
        return self._con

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
        try:
            versao = self.conexao().execute("PRAGMA data_version").fetchone()[0]
        except sqlite3.Error:
            return self._cache or []
        if self._cache is None or versao != self._versao:
            self._cache = cadeias.carregar(self.conexao())
            self._versao = versao
            self._recarregado_em = time.time()
        return self._cache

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
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_espelho.py -v`
Expected: PASS nos 6 testes

- [ ] **Step 5: Ligar WAL no banco real e conferir o ganho**

Run:
```bash
python -c "import espelho, time; print('modo:', espelho.garantir_wal('cadeias.db')); e=espelho.Espelho('cadeias.db'); t=time.perf_counter(); e.cadeias(); print(f'primeira: {(time.perf_counter()-t)*1000:.0f} ms'); t=time.perf_counter(); e.cadeias(); print(f'segunda: {(time.perf_counter()-t)*1000:.0f} ms')"
```
Expected: `modo: wal`, primeira em torno de 300 ms, segunda abaixo de 1 ms

- [ ] **Step 6: Commit**

```bash
git add espelho.py tests/test_espelho.py
git commit -m "feat: espelho somente leitura com WAL e cache por mtime"
```

---

### Task 3: API de leitura

**Files:**
- Create: `api/__init__.py`, `api/main.py`, `api/esquemas.py`, `api/rotas_contratacoes.py`
- Create: `requirements.txt`, `requirements-dev.txt`
- Create: `tests/test_api.py`

**Interfaces:**
- Consumes: `espelho.Espelho`, `consulta.filtrar/ordenar/resumo/para_linha/ativas_do_ciclo`
- Produces:
  - `GET /api/coleta` -> `{coletado_em, cadeias, pronto}`
  - `GET /api/contratacoes?q=&grupo=&setor=&secretaria=&so_atrasadas=` -> `{resumo: {...}, linhas: [...]}`
  - `GET /api/contratacoes/{id_emissao}` -> `{linha, membros: [...], parcial}`, 404 se o PA não estiver no espelho
  - `api.main.criar_app(caminho_espelho=None) -> FastAPI`

- [ ] **Step 1: Declarar as dependências**

Criar `requirements.txt`:

```
fastapi==0.115.6
uvicorn==0.34.0
itsdangerous==2.2.0
```

Criar `requirements-dev.txt`:

```
-r requirements.txt
pytest==8.3.4
httpx==0.28.1
```

Run: `pip install -r requirements-dev.txt`

- [ ] **Step 2: Escrever o teste que falha**

Criar `tests/test_api.py`:

```python
import os
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.main import criar_app
from test_cadeias import DDL_TESTE


def _pa(con, id_emissao, destino, objeto="Merenda escolar", elo="licitacao",
        etapa="Publicação", base=None):
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (f"H{id_emissao}", id_emissao, base, id_emissao, 2026, 43208,
         "Pregão Eletrônico", elo, objeto, "2026-01-01",
         "PMM-SMS - Secretaria de Saúde", destino, "Recebido", 0, etapa,
         "2026-07-26 10:00:00", "2026-07-28 00:00:00"))


@pytest.fixture
def cliente(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    _pa(con, 2, "PMM-ADV-ADM - Procuradoria de Licitações", objeto="Asfalto")
    con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
                " VALUES ('H1',0,'Publicação','entrou','2026-06-01 10:00:00','X','Y')")
    con.commit()
    con.close()
    return TestClient(criar_app(caminho_espelho=caminho))


def test_coleta_informa_o_espelho(cliente):
    r = cliente.get("/api/coleta")
    assert r.status_code == 200
    assert r.json()["pronto"] is True
    assert r.json()["cadeias"] == 2


def test_lista_devolve_resumo_e_linhas(cliente):
    d = cliente.get("/api/contratacoes").json()
    assert d["resumo"]["total"] == 2
    assert d["resumo"]["minha_mao"] == 1
    assert d["resumo"]["terceiros"] == 1
    assert {l["grupo"] for l in d["linhas"]} == {"minha_mao", "terceiros"}


def test_lista_filtra_por_grupo(cliente):
    d = cliente.get("/api/contratacoes?grupo=terceiros").json()
    assert [l["objeto"] for l in d["linhas"]] == ["Asfalto"]


def test_lista_filtra_por_busca_sem_acento(cliente):
    d = cliente.get("/api/contratacoes?q=MERENDA").json()
    assert len(d["linhas"]) == 1


def test_detalhe_traz_a_cadeia_com_as_etapas(cliente):
    d = cliente.get("/api/contratacoes/1").json()
    assert d["linha"]["id"] == 1
    assert len(d["membros"]) == 1
    assert d["membros"][0]["etapas"][0]["etapa"] == "Publicação"


def test_detalhe_de_pa_sem_etapa_devolve_lista_vazia_e_nao_erro(cliente):
    # 644 dos 3196 PAs do banco real não têm nenhuma linha de etapa.
    d = cliente.get("/api/contratacoes/2").json()
    assert d["membros"][0]["etapas"] == []


def test_detalhe_de_pa_inexistente_devolve_404(cliente):
    assert cliente.get("/api/contratacoes/99999").status_code == 404


def test_espelho_ausente_nao_derruba_a_api(tmp_path):
    c = TestClient(criar_app(caminho_espelho=str(tmp_path / "nao_existe.db")))
    assert c.get("/api/coleta").json()["pronto"] is False
    assert c.get("/api/contratacoes").json()["linhas"] == []
```

- [ ] **Step 3: Rodar e verificar que falha**

Run: `python -m pytest tests/test_api.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'api'`

- [ ] **Step 4: Escrever os esquemas**

Criar `api/__init__.py` (vazio) e `api/esquemas.py`:

```python
# -*- coding: utf-8 -*-
"""Contrato HTTP. Só forma de dado; nenhuma regra mora aqui."""
from typing import Optional

from pydantic import BaseModel


class Coleta(BaseModel):
    pronto: bool
    coletado_em: Optional[str] = None
    cadeias: int = 0


class Linha(BaseModel):
    id: int
    objeto: str
    demandante: str
    onde: str
    elo: str
    etapa: str
    setor: str
    pa: str
    dias: Optional[int] = None
    normal: Optional[float] = None
    quieto: Optional[int] = None
    razao: Optional[float] = None
    faixa: Optional[str] = None
    parcial: bool
    irmaos: int
    grupo: str


class SetorContagem(BaseModel):
    setor: str
    n: int
    grupo: str


class Resumo(BaseModel):
    total: int
    minha_mao: int
    terceiros: int
    por_setor: list[SetorContagem]


class ListaContratacoes(BaseModel):
    resumo: Resumo
    linhas: list[Linha]


class Etapa(BaseModel):
    seq: int
    etapa: str
    tipo: str
    data_hora: str
    setor: str
    usuario: str


class Membro(BaseModel):
    id_emissao: Optional[int] = None
    pa: str
    assunto: str
    elo: str
    situacao: str
    setor: str
    etapa_atual: Optional[str] = None
    ultima_movimentacao: Optional[str] = None
    etapas: list[Etapa]


class Detalhe(BaseModel):
    linha: Linha
    membros: list[Membro]
    parcial: bool
```

- [ ] **Step 5: Escrever as rotas de leitura**

Criar `api/rotas_contratacoes.py`:

```python
# -*- coding: utf-8 -*-
"""Endpoints de leitura. Traduzem HTTP; a regra está em consulta.py."""
from fastapi import APIRouter, HTTPException, Request

import consulta
from api import esquemas

rotas = APIRouter(prefix="/api")


def _espelho(request: Request):
    return request.app.state.espelho


@rotas.get("/coleta", response_model=esquemas.Coleta)
def coleta(request: Request):
    e = _espelho(request)
    info = e.info()
    return esquemas.Coleta(pronto=e.pronto(), coletado_em=info["coletado_em"],
                           cadeias=info["cadeias"])


@rotas.get("/contratacoes", response_model=esquemas.ListaContratacoes)
def listar(request: Request, q: str = "", grupo: str = "todos", setor: str = "",
           secretaria: str = "", so_atrasadas: bool = False):
    ativas = consulta.ativas_do_ciclo(_espelho(request).cadeias())
    linhas = [consulta.para_linha(c) for c in ativas]
    # O resumo conta o universo inteiro, não o filtrado: o cabeçalho tem que
    # continuar dizendo quanto existe enquanto o usuário estreita a busca.
    return esquemas.ListaContratacoes(
        resumo=consulta.resumo(linhas),
        linhas=consulta.ordenar(consulta.filtrar(
            linhas, q=q, grupo=grupo, setor=setor, secretaria=secretaria,
            so_atrasadas=so_atrasadas)),
    )


@rotas.get("/contratacoes/{id_emissao}", response_model=esquemas.Detalhe)
def detalhe(request: Request, id_emissao: int):
    e = _espelho(request)
    alvo = None
    for c in consulta.ativas_do_ciclo(e.cadeias()):
        if any((p.get("id_emissao") == id_emissao) for p in c["membros"]):
            alvo = c
            break
    if alvo is None:
        raise HTTPException(404, "Contratação não encontrada no período coletado.")

    membros = []
    for p in alvo["membros"]:
        # A consulta mora no espelho: se a tabela `etapa` mudar, muda num lugar só,
        # e esta camada continua sem conhecer o schema do banco.
        etapas = [esquemas.Etapa(seq=r["seq"], etapa=r["etapa"], tipo=r["tipo"],
                                 data_hora=r["data_hora"], setor=r["setor"] or "",
                                 usuario=r["usuario"] or "")
                  for r in e.etapas_de(p["hash"])]
        membros.append(esquemas.Membro(
            id_emissao=p.get("id_emissao"), pa=f"{p.get('num')}/{p.get('ano')}",
            assunto=p.get("assunto_nome") or "", elo=p.get("elo") or "",
            situacao=p.get("situacao") or "", setor=p.get("destino_setor") or "",
            etapa_atual=p.get("etapa_atual"),
            ultima_movimentacao=p.get("ultima_movimentacao"), etapas=etapas))

    return esquemas.Detalhe(linha=consulta.para_linha(alvo), membros=membros,
                            parcial=alvo["parcial"])
```

- [ ] **Step 6: Escrever o app**

Criar `api/main.py`:

```python
# -*- coding: utf-8 -*-
"""Aplicação do painel do Secretário de Administração.

    uvicorn api.main:app --host 0.0.0.0 --port 8000

Um processo, uma porta: serve o JSON em /api e a SPA compilada no resto.
"""
import os

from fastapi import FastAPI

import espelho
from api.rotas_contratacoes import rotas as rotas_contratacoes

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESPELHO_PADRAO = os.path.join(BASE_DIR, "cadeias.db")


def criar_app(caminho_espelho=None):
    caminho = caminho_espelho or ESPELHO_PADRAO
    app = FastAPI(title="Gargalos, Secretaria de Administração", docs_url="/api/docs")
    if os.path.exists(caminho):
        espelho.garantir_wal(caminho)
    app.state.espelho = espelho.Espelho(caminho)
    app.include_router(rotas_contratacoes)
    return app


app = criar_app()
```

- [ ] **Step 7: Rodar e verificar que passa**

Run: `python -m pytest tests/test_api.py -v`
Expected: PASS nos 8 testes

- [ ] **Step 8: Conferir contra o banco real**

Run: `python -c "import json,urllib.request" && uvicorn api.main:app --port 8000 &` e então
```bash
curl -s "http://127.0.0.1:8000/api/contratacoes?grupo=minha_mao" | python -c "import json,sys; d=json.load(sys.stdin); print(d['resumo']); print(len(d['linhas']), 'linhas')"
```
Expected: resumo com `total` 146, `minha_mao` 80, `terceiros` 66, e 80 linhas

- [ ] **Step 9: Commit**

```bash
git add requirements.txt requirements-dev.txt api tests/test_api.py
git commit -m "feat: api de leitura das contratacoes ativas"
```

---

### Task 4: Frontend, tela de Gargalos

**Files:**
- Create: `web/package.json`, `web/vite.config.ts`, `web/tsconfig.json`, `web/index.html`
- Create: `web/src/main.tsx`, `web/src/tipos.ts`, `web/src/api.ts`, `web/src/estilo.css`
- Create: `web/src/telas/Gargalos.tsx`, `web/src/componentes/Faixa.tsx`, `web/src/componentes/Filtros.tsx`
- Create: `web/src/formato.ts`, `web/src/formato.test.ts`

**Interfaces:**
- Consumes: `GET /api/contratacoes`, `GET /api/coleta`
- Produces: `web/dist` (build), e `formato.ts` com `dias(n: number|null): string`, `dur(dias: number|null): string`, `desdeColeta(iso: string|null): string`

- [ ] **Step 1: Criar o projeto Vite**

```bash
cd web && npm create vite@latest . -- --template react-ts && npm install && npm install --save-dev vitest
```

Ajustar `web/vite.config.ts` para o proxy de desenvolvimento e a base relativa:

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/",
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { environment: "node" },
});
```

- [ ] **Step 2: Escrever o teste de formatação que falha**

Criar `web/src/formato.test.ts`:

```typescript
import { describe, expect, it } from "vitest";
import { dias, dur, desdeColeta } from "./formato";

describe("formato", () => {
  it("mostra travessão quando não há dias", () => {
    expect(dias(null)).toBe("—");
    expect(dias(41)).toBe("41d");
  });

  it("mostra mediana curta em horas quando é menos de um dia", () => {
    expect(dur(0.25)).toBe("6h");
    expect(dur(7.4)).toBe("7d");
    expect(dur(null)).toBe("—");
  });

  it("diz há quanto tempo foi a coleta", () => {
    const agora = new Date("2026-07-28T15:00:00");
    expect(desdeColeta("2026-07-28 14:00:00", agora)).toBe("há 1 h");
    expect(desdeColeta("2026-07-26 15:00:00", agora)).toBe("há 2 dias");
    expect(desdeColeta(null, agora)).toBe("nunca");
  });
});
```

- [ ] **Step 3: Rodar e verificar que falha**

Run: `cd web && npx vitest run`
Expected: FAIL, `Cannot find module './formato'`

- [ ] **Step 4: Escrever formato.ts**

Criar `web/src/formato.ts`:

```typescript
export function dias(n: number | null): string {
  return n === null || n === undefined ? "—" : `${n}d`;
}

// A mediana de uma etapa costuma ser fracionária: "0,25 d" não se lê, "6 h" sim.
export function dur(d: number | null): string {
  if (d === null || d === undefined) return "—";
  if (d < 1) return `${Math.max(Math.round(d * 24), 1)}h`;
  return `${Math.round(d)}d`;
}

export function desdeColeta(iso: string | null, agora = new Date()): string {
  if (!iso) return "nunca";
  const t = new Date(iso.replace(" ", "T"));
  const h = Math.floor((agora.getTime() - t.getTime()) / 3_600_000);
  if (h < 1) return "agora há pouco";
  if (h < 24) return `há ${h} h`;
  const d = Math.floor(h / 24);
  return d === 1 ? "há 1 dia" : `há ${d} dias`;
}
```

- [ ] **Step 5: Rodar e verificar que passa**

Run: `cd web && npx vitest run`
Expected: PASS nos 3 testes

- [ ] **Step 6: Escrever os tipos e o cliente da API**

Criar `web/src/tipos.ts`:

```typescript
export type Grupo = "minha_mao" | "terceiros";

export interface Linha {
  id: number;
  objeto: string;
  demandante: string;
  onde: string;
  elo: string;
  etapa: string;
  setor: string;
  pa: string;
  dias: number | null;
  normal: number | null;
  quieto: number | null;
  razao: number | null;
  faixa: string | null;
  parcial: boolean;
  irmaos: number;
  grupo: Grupo;
}

export interface Resumo {
  total: number;
  minha_mao: number;
  terceiros: number;
  por_setor: { setor: string; n: number; grupo: Grupo }[];
}

export interface ListaContratacoes {
  resumo: Resumo;
  linhas: Linha[];
}

export interface Coleta {
  pronto: boolean;
  coletado_em: string | null;
  cadeias: number;
}
```

Criar `web/src/api.ts`:

```typescript
import type { Coleta, ListaContratacoes } from "./tipos";

async function pegar<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status} em ${url}`);
  return r.json() as Promise<T>;
}

export interface FiltroConsulta {
  q?: string;
  grupo?: string;
  setor?: string;
  secretaria?: string;
  so_atrasadas?: boolean;
}

export function listarContratacoes(f: FiltroConsulta): Promise<ListaContratacoes> {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  if (f.grupo && f.grupo !== "todos") p.set("grupo", f.grupo);
  if (f.setor) p.set("setor", f.setor);
  if (f.secretaria) p.set("secretaria", f.secretaria);
  if (f.so_atrasadas) p.set("so_atrasadas", "true");
  return pegar(`/api/contratacoes?${p}`);
}

export const lerColeta = () => pegar<Coleta>("/api/coleta");
```

- [ ] **Step 7: Escrever o estilo base**

Criar `web/src/estilo.css`:

```css
/* Tema claro: o escuro do painel de parede resolve burn-in e ofuscamento, que
   não existem num desktop em horário comercial. As quatro cores de idade abaixo
   PRECISAM ser reverificadas em contraste sobre fundo claro no Step 10. */
:root {
  --bg: oklch(0.99 0.002 250);
  --superficie: oklch(0.97 0.004 250);
  --linha: oklch(0.88 0.006 250);
  --tinta: oklch(0.28 0.01 250);
  --tinta-fraca: oklch(0.52 0.012 250);
  --age-0: oklch(0.52 0.012 250);
  --age-1: oklch(0.55 0.13 75);
  --age-2: oklch(0.52 0.17 45);
  --age-3: oklch(0.48 0.19 25);
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  background: var(--bg); color: var(--tinta);
  font-family: "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
}
.pagina { max-width: 1600px; margin: 0 auto; padding: 1.5rem 2rem 3rem; }
.topo { display: flex; align-items: baseline; justify-content: space-between;
  gap: 2rem; border-bottom: 1px solid var(--linha); padding-bottom: 1rem; }
.titulo { font-size: 1.5rem; font-weight: 700; letter-spacing: -0.015em; }
.faixa-coleta { font-size: 0.9rem; color: var(--tinta-fraca); }
.faixa-coleta[data-velho] { color: var(--age-3); font-weight: 600; }
.grupos { display: flex; gap: 0.5rem; margin: 1.2rem 0; }
.grupos button { padding: 0.5rem 1rem; border: 1px solid var(--linha);
  background: var(--bg); border-radius: 6px; font-size: 0.95rem; cursor: pointer; }
.grupos button[aria-pressed="true"] { background: var(--tinta); color: var(--bg); }
table { width: 100%; border-collapse: collapse; font-size: 0.98rem; }
thead th { text-align: left; font-size: 0.8rem; text-transform: uppercase;
  letter-spacing: 0.05em; color: var(--tinta-fraca); font-weight: 600;
  padding: 0 0.7rem 0.5rem; border-bottom: 1px solid var(--linha); }
tbody td { padding: 0.6rem 0.7rem; border-bottom: 1px solid var(--superficie); }
tbody tr { cursor: pointer; }
tbody tr:hover { background: var(--superficie); }
td.num { text-align: right; white-space: nowrap; }
td.dias { font-weight: 700; color: var(--cor); }
.etapa { font-weight: 600; color: var(--cor); }
.selo { display: inline-block; margin-left: 0.4rem; padding: 0.05rem 0.4rem;
  border-radius: 3px; background: var(--linha); font-size: 0.72rem; font-weight: 600; }
```

- [ ] **Step 8: Escrever a tela de Gargalos**

Criar `web/src/componentes/Filtros.tsx`:

```tsx
import type { Resumo } from "../tipos";

import type { Linha, Resumo } from "../tipos";

interface Props {
  resumo: Resumo | null;
  todasAsLinhas: Linha[];
  grupo: string;
  busca: string;
  setor: string;
  secretaria: string;
  soAtrasadas: boolean;
  aoMudarGrupo: (g: string) => void;
  aoMudarBusca: (q: string) => void;
  aoMudarSetor: (s: string) => void;
  aoMudarSecretaria: (s: string) => void;
  aoMudarAtrasadas: (v: boolean) => void;
}

const caixa = {
  padding: "0.5rem 0.7rem",
  border: "1px solid var(--linha)",
  borderRadius: 6,
  font: "inherit",
};

export function Filtros(p: Props) {
  const r = p.resumo;
  // As opções saem dos dados, não de uma lista fixa: setor novo no 1Doc aparece
  // sozinho, e setor que sumiu não fica sobrando na caixa.
  const setores = [...new Set(p.todasAsLinhas.map((l) => l.setor))].sort();
  const secretarias = [...new Set(p.todasAsLinhas.map((l) => l.demandante))].sort();

  return (
    <>
      <div className="grupos">
        <button aria-pressed={p.grupo === "todos"} onClick={() => p.aoMudarGrupo("todos")}>
          Todas {r ? `(${r.total})` : ""}
        </button>
        <button aria-pressed={p.grupo === "minha_mao"} onClick={() => p.aoMudarGrupo("minha_mao")}>
          Na minha mão {r ? `(${r.minha_mao})` : ""}
        </button>
        <button aria-pressed={p.grupo === "terceiros"} onClick={() => p.aoMudarGrupo("terceiros")}>
          Esperando terceiros {r ? `(${r.terceiros})` : ""}
        </button>
      </div>
      <div className="grupos">
        <input
          type="search"
          placeholder="Buscar por objeto ou número do PA"
          value={p.busca}
          onChange={(e) => p.aoMudarBusca(e.target.value)}
          style={{ ...caixa, flex: 1 }}
        />
        <select value={p.secretaria} onChange={(e) => p.aoMudarSecretaria(e.target.value)}
                style={caixa} aria-label="Secretaria demandante">
          <option value="">Toda secretaria</option>
          {secretarias.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select value={p.setor} onChange={(e) => p.aoMudarSetor(e.target.value)}
                style={caixa} aria-label="Setor onde está">
          <option value="">Qualquer setor</option>
          {setores.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <label style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
          <input
            type="checkbox"
            checked={p.soAtrasadas}
            onChange={(e) => p.aoMudarAtrasadas(e.target.checked)}
          />
          só acima do normal
        </label>
      </div>
    </>
  );
}
```

Criar `web/src/telas/Gargalos.tsx`:

```tsx
import { useEffect, useState } from "react";
import { listarContratacoes, lerColeta } from "../api";
import { Filtros } from "../componentes/Filtros";
import { dias, dur, desdeColeta } from "../formato";
import type { Coleta, Linha, ListaContratacoes } from "../tipos";

export function Gargalos({ aoAbrir }: { aoAbrir: (id: number) => void }) {
  const [dados, setDados] = useState<ListaContratacoes | null>(null);
  const [universo, setUniverso] = useState<Linha[]>([]);
  const [coleta, setColeta] = useState<Coleta | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [grupo, setGrupo] = useState("todos");
  const [busca, setBusca] = useState("");
  const [setor, setSetor] = useState("");
  const [secretaria, setSecretaria] = useState("");
  const [soAtrasadas, setSoAtrasadas] = useState(false);

  useEffect(() => { lerColeta().then(setColeta).catch(() => {}); }, []);

  // Uma busca sem filtro, só para as caixas de seleção: elas têm que listar
  // todos os setores e secretarias que existem, não só os que sobraram do
  // filtro atual, senão o usuário não consegue voltar atrás.
  useEffect(() => {
    listarContratacoes({}).then((d) => setUniverso(d.linhas)).catch(() => {});
  }, []);

  useEffect(() => {
    // 250 ms de espera: sem isso cada tecla vira uma requisição.
    const t = setTimeout(() => {
      listarContratacoes({ q: busca, grupo, setor, secretaria, so_atrasadas: soAtrasadas })
        .then((d) => { setDados(d); setErro(null); })
        .catch((e) => setErro(String(e)));
    }, 250);
    return () => clearTimeout(t);
  }, [busca, grupo, setor, secretaria, soAtrasadas]);

  if (coleta && !coleta.pronto) {
    return (
      <div className="pagina">
        <h1 className="titulo">A coleta ainda não rodou</h1>
        <p style={{ marginTop: "1rem" }}>
          Rode <code>python 1doc_cadeia_licitacao.py ingerir</code> e recarregue.
        </p>
      </div>
    );
  }

  const velho = coleta?.coletado_em
    ? Date.now() - new Date(coleta.coletado_em.replace(" ", "T")).getTime() > 86_400_000
    : true;

  return (
    <div className="pagina">
      <header className="topo">
        <h1 className="titulo">
          Gargalos{" "}
          <span style={{ color: "var(--tinta-fraca)", fontWeight: 400 }}>
            · {dados?.resumo.total ?? 0} contratações em andamento
          </span>
        </h1>
        <span className="faixa-coleta" data-velho={velho ? "" : undefined}>
          coleta {desdeColeta(coleta?.coletado_em ?? null)}
        </span>
      </header>

      <Filtros
        resumo={dados?.resumo ?? null}
        todasAsLinhas={universo}
        grupo={grupo} busca={busca} setor={setor} secretaria={secretaria}
        soAtrasadas={soAtrasadas}
        aoMudarGrupo={setGrupo} aoMudarBusca={setBusca}
        aoMudarSetor={setSetor} aoMudarSecretaria={setSecretaria}
        aoMudarAtrasadas={setSoAtrasadas}
      />

      {erro && <p style={{ color: "var(--age-3)" }}>Falha ao carregar: {erro}</p>}

      <table>
        <thead>
          <tr>
            <th>Contratação</th><th>Demandante</th><th>Onde está</th><th>PA</th>
            <th className="num">Parado há</th><th className="num">Normal</th>
            <th className="num">Mexeu há</th>
          </tr>
        </thead>
        <tbody>
          {(dados?.linhas ?? []).map((l) => {
            const cor = l.faixa ? `var(--${l.faixa})` : "var(--age-0)";
            return (
              <tr key={l.id} onClick={() => aoAbrir(l.id)}>
                <td>
                  {l.parcial && <span className="selo">parcial</span>}
                  {l.objeto}
                  {l.irmaos > 0 && <span className="selo">+{l.irmaos} no mesmo nível</span>}
                </td>
                <td>{l.demandante}</td>
                <td className="etapa" style={{ ["--cor" as string]: cor }}>{l.onde}</td>
                <td>{l.pa}</td>
                <td className="num dias" style={{ ["--cor" as string]: cor }}>{dias(l.dias)}</td>
                <td className="num">{dur(l.normal)}</td>
                <td className="num">{dias(l.quieto)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {dados && dados.linhas.length === 0 && (
        <p style={{ marginTop: "2rem", color: "var(--tinta-fraca)" }}>
          Nenhuma contratação com esses filtros.
        </p>
      )}
    </div>
  );
}
```

Criar `web/src/main.tsx`:

```tsx
import React, { useState } from "react";
import ReactDOM from "react-dom/client";
import { Gargalos } from "./telas/Gargalos";
import "./estilo.css";

function App() {
  const [aberta, setAberta] = useState<number | null>(null);
  // A tela de Contratação entra na Task 5; por ora, abrir só registra.
  if (aberta !== null) console.log("abrir", aberta);
  return <Gargalos aoAbrir={setAberta} />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><App /></React.StrictMode>
);
```

- [ ] **Step 9: Conferir no navegador**

Em dois terminais:
```bash
uvicorn api.main:app --port 8000
cd web && npm run dev
```
Abrir `http://127.0.0.1:5173`. Conferir: os três botões mostram 146, 80 e 66; digitar "merenda" filtra; marcar "só acima do normal" reduz a lista; a coluna "Parado há" desce dentro de cada cor.

- [ ] **Step 10: Verificar o contraste das quatro cores de idade**

Run: `python verifica_contraste.py` (adaptar os pares para o fundo claro `oklch(0.99 0.002 250)`)
Expected: mínimo 4.5:1 para texto de corpo em `--age-0` a `--age-3` sobre `--bg`. Ajustar as cores em `estilo.css` até passar. Este passo não é opcional: os tokens vieram de um tema escuro e não valem aqui.

- [ ] **Step 11: Commit**

```bash
git add web requirements-dev.txt
git commit -m "feat: tela de gargalos, com filtro por grupo e busca"
```

---

### Task 5: Tela de Contratação e servir o build num processo só

**Files:**
- Create: `web/src/telas/Contratacao.tsx`
- Modify: `web/src/main.tsx`
- Modify: `api/main.py`
- Create: `tests/test_api_estatico.py`

**Interfaces:**
- Consumes: `GET /api/contratacoes/{id}` (Task 3)
- Produces: `web/dist` versionado; `GET /` serve `index.html`; qualquer rota não `/api` cai no `index.html` (a SPA cuida do roteamento)

- [ ] **Step 1: Escrever a tela de detalhe**

Criar `web/src/telas/Contratacao.tsx`:

```tsx
import { useEffect, useState } from "react";
import { dias, dur } from "../formato";
import type { Linha } from "../tipos";

interface Etapa { seq: number; etapa: string; tipo: string; data_hora: string; setor: string; usuario: string; }
interface Membro {
  id_emissao: number | null; pa: string; assunto: string; elo: string;
  situacao: string; setor: string; etapa_atual: string | null;
  ultima_movimentacao: string | null; etapas: Etapa[];
}
interface Detalhe { linha: Linha; membros: Membro[]; parcial: boolean; }

export function Contratacao({ id, aoVoltar }: { id: number; aoVoltar: () => void }) {
  const [d, setD] = useState<Detalhe | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    fetch(`/api/contratacoes/${id}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(setD)
      .catch(() => setErro("Contratação não encontrada no período coletado."));
  }, [id]);

  if (erro) return <div className="pagina"><button onClick={aoVoltar}>Voltar</button><p>{erro}</p></div>;
  if (!d) return <div className="pagina">Carregando…</div>;

  return (
    <div className="pagina">
      <button onClick={aoVoltar} style={{ marginBottom: "1rem" }}>← Voltar</button>
      <header className="topo">
        <h1 className="titulo">{d.linha.objeto}</h1>
        <span className="faixa-coleta">
          {d.linha.demandante} · parado há {dias(d.linha.dias)} · normal {dur(d.linha.normal)}
        </span>
      </header>

      {d.parcial && (
        <p style={{ marginTop: "1rem", color: "var(--tinta-fraca)" }}>
          Cadeia incompleta: o processo que originou esta compra é anterior ao período
          coletado, então o objeto acima pode vir do meio da cadeia.
        </p>
      )}

      {d.membros.map((m) => (
        <section key={m.pa} style={{ marginTop: "2rem" }}>
          <h2 style={{ fontSize: "1.05rem" }}>
            PA {m.pa} <span style={{ color: "var(--tinta-fraca)", fontWeight: 400 }}>
              · {m.assunto} · {m.situacao}
            </span>
          </h2>
          <p style={{ color: "var(--tinta-fraca)", fontSize: "0.9rem" }}>{m.setor}</p>
          {m.etapas.length === 0 ? (
            <p style={{ color: "var(--tinta-fraca)", marginTop: "0.5rem" }}>
              Sem etapas registradas no 1Doc para este processo.
            </p>
          ) : (
            <table style={{ marginTop: "0.6rem" }}>
              <thead><tr><th>Etapa</th><th></th><th>Quando</th><th>Setor</th><th>Quem</th></tr></thead>
              <tbody>
                {m.etapas.map((e) => (
                  <tr key={e.seq} style={{ cursor: "default" }}>
                    <td>{e.etapa}</td>
                    <td style={{ color: "var(--tinta-fraca)" }}>{e.tipo}</td>
                    <td>{e.data_hora.slice(0, 16).replace("-", "/").replace("-", "/")}</td>
                    <td>{e.setor}</td>
                    <td>{e.usuario}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      ))}
    </div>
  );
}
```

- [ ] **Step 2: Ligar as duas telas**

Substituir `web/src/main.tsx`:

```tsx
import React, { useState } from "react";
import ReactDOM from "react-dom/client";
import { Contratacao } from "./telas/Contratacao";
import { Gargalos } from "./telas/Gargalos";
import "./estilo.css";

function App() {
  const [aberta, setAberta] = useState<number | null>(null);
  return aberta === null
    ? <Gargalos aoAbrir={setAberta} />
    : <Contratacao id={aberta} aoVoltar={() => setAberta(null)} />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><App /></React.StrictMode>
);
```

- [ ] **Step 3: Escrever o teste do estático que falha**

Criar `tests/test_api_estatico.py`:

```python
import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.main import criar_app

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEM_BUILD = os.path.exists(os.path.join(RAIZ, "web", "dist", "index.html"))


def test_raiz_serve_a_spa():
    c = TestClient(criar_app())
    r = c.get("/")
    if not TEM_BUILD:
        assert r.status_code == 503        # diz o que fazer, não estoura
        assert "npm run build" in r.text
        return
    assert r.status_code == 200
    assert "<div id=\"root\">" in r.text


def test_rota_desconhecida_cai_na_spa():
    if not TEM_BUILD:
        return
    c = TestClient(criar_app())
    assert c.get("/contratacao/123").status_code == 200


def test_api_inexistente_continua_dando_404():
    c = TestClient(criar_app())
    assert c.get("/api/nao_existe").status_code == 404
```

- [ ] **Step 4: Rodar e verificar que falha**

Run: `python -m pytest tests/test_api_estatico.py -v`
Expected: FAIL — hoje `GET /` devolve 404, não 503 nem a SPA

- [ ] **Step 5: Servir o build**

Acrescentar em `api/main.py`, dentro de `criar_app` e depois do `include_router`:

```python
    _montar_spa(app)
    return app


DIST = os.path.join(BASE_DIR, "web", "dist")


def _montar_spa(app):
    """Serve a SPA compilada. Qualquer rota que não seja /api cai no index.html,
    porque o roteamento é do lado do navegador.

    O 503 com instrução existe para o caso de alguém subir o servidor sem ter
    rodado o build: uma tela em branco não diz o que fazer, esta mensagem diz.
    """
    from fastapi.responses import FileResponse, HTMLResponse
    from fastapi.staticfiles import StaticFiles

    indice = os.path.join(DIST, "index.html")
    assets = os.path.join(DIST, "assets")
    if os.path.isdir(assets):
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{caminho:path}", include_in_schema=False)
    def spa(caminho: str):
        if caminho.startswith("api/"):
            from fastapi import HTTPException
            raise HTTPException(404)
        if not os.path.exists(indice):
            return HTMLResponse(
                "<h1>Interface não compilada</h1>"
                "<p>Rode <code>cd web &amp;&amp; npm install &amp;&amp; npm run build</code>.</p>",
                status_code=503)
        return FileResponse(indice)
```

- [ ] **Step 6: Compilar e rodar**

```bash
cd web && npm run build && cd ..
python -m pytest tests/ -v
uvicorn api.main:app --port 8000
```
Expected: todos os testes passam; `http://127.0.0.1:8000` abre a lista, clicar numa linha abre a cadeia com as etapas, "Voltar" retorna

- [ ] **Step 7: Conferir um PA sem etapas**

Abrir uma contratação cujo PA não tenha etapa registrada (644 dos 3.196 estão nessa condição).
Expected: a seção mostra "Sem etapas registradas no 1Doc para este processo", sem tabela vazia nem erro

- [ ] **Step 8: Commit**

```bash
git add web api/main.py tests/test_api_estatico.py
git commit -m "feat: tela da contratacao e SPA servida pelo proprio backend"
```

---

### Task 6: Banco de acompanhamento

**Files:**
- Create: `acompanhamento.py`
- Create: `tests/test_acompanhamento.py`

**Interfaces:**
- Consumes: nada dos módulos anteriores
- Produces:
  - `criar_esquema(con)`
  - `criar_usuario(con, login, nome, senha) -> int`
  - `autenticar(con, login, senha) -> dict | None` (devolve `{id, login, nome}`)
  - `registrar(con, id_emissao, tipo, texto, usuario_id, quando=None, destino=None) -> int`
  - `anotacoes_de(con, ids_emissao) -> list[dict]`
  - `anotacoes_por_pa(con) -> dict[int, list[dict]]`
  - `ultima_cobranca(con, ids_emissao) -> dict | None`
  - `cobrado_e_parado(anotacoes, ultima_movimentacao, hoje) -> int | None`

- [ ] **Step 1: Escrever o teste que falha**

Criar `tests/test_acompanhamento.py`:

```python
import os
import sqlite3
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento

HOJE = datetime(2026, 7, 28, 12, 0, 0)


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(c)
    return c


def test_usuario_autentica_com_a_senha_certa(con):
    acompanhamento.criar_usuario(con, "igor", "Igor Macedo", "senha-boa")
    u = acompanhamento.autenticar(con, "igor", "senha-boa")
    assert u["nome"] == "Igor Macedo"


def test_usuario_nao_autentica_com_a_senha_errada(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "senha-boa")
    assert acompanhamento.autenticar(con, "igor", "senha-ruim") is None
    assert acompanhamento.autenticar(con, "ninguem", "senha-boa") is None


def test_senha_nao_fica_em_texto_puro(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "senha-boa")
    guardado = con.execute("SELECT senha_hash FROM usuario").fetchone()[0]
    assert "senha-boa" not in guardado


def test_login_repetido_e_recusado(con):
    acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    with pytest.raises(sqlite3.IntegrityError):
        acompanhamento.criar_usuario(con, "igor", "Outro", "y")


def test_usuario_inativo_nao_autentica(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    con.execute("UPDATE usuario SET ativo=0 WHERE id=?", (uid,))
    assert acompanhamento.autenticar(con, "igor", "x") is None


def test_registrar_e_listar_anotacao_do_pa(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 4163, "cobranca", "liguei para a Procuradoria",
                             uid, quando="2026-07-20", destino="PMM-ADV-ADM - Proc")
    acompanhamento.registrar(con, 4163, "observacao", "esperando parecer", uid)
    a = acompanhamento.anotacoes_de(con, [4163])
    assert len(a) == 2
    assert a[0]["autor"] == "Igor"
    assert {x["tipo"] for x in a} == {"cobranca", "observacao"}


def test_anotacao_e_por_pa_e_agrega_a_cadeia_inteira(con):
    # A cadeia tem três PAs; a anotação foi feita em dois deles. Prender a
    # anotação à cadeia a prenderia a um objeto que muda quando o pai é coletado.
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 100, "observacao", "na instrução", uid)
    acompanhamento.registrar(con, 300, "cobranca", "cobrei", uid)
    assert len(acompanhamento.anotacoes_de(con, [100, 200, 300])) == 2


def test_tipo_invalido_e_recusado(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    with pytest.raises(sqlite3.IntegrityError):
        acompanhamento.registrar(con, 1, "bilhete", "x", uid)


def test_ultima_cobranca_ignora_observacao(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "primeira", uid, quando="2026-07-01")
    acompanhamento.registrar(con, 1, "observacao", "nota", uid, quando="2026-07-25")
    acompanhamento.registrar(con, 1, "cobranca", "segunda", uid, quando="2026-07-10")
    assert acompanhamento.ultima_cobranca(con, [1])["quando"] == "2026-07-10"


def test_anotacoes_por_pa_agrupa_tudo_numa_consulta_so(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 100, "observacao", "a", uid)
    acompanhamento.registrar(con, 100, "cobranca", "b", uid)
    acompanhamento.registrar(con, 300, "cobranca", "c", uid)
    por_pa = acompanhamento.anotacoes_por_pa(con)
    assert sorted(por_pa) == [100, 300]
    assert len(por_pa[100]) == 2
    assert por_pa[100][0]["autor"] == "Igor"


def test_anotacoes_por_pa_com_banco_vazio(con):
    assert acompanhamento.anotacoes_por_pa(con) == {}


def test_cobrado_e_parado_conta_os_dias_desde_a_cobranca(con):
    """O caso grave: cobrado e, ainda assim, sem se mexer desde então."""
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "cobrei", uid, quando="2026-07-08")
    a = acompanhamento.anotacoes_de(con, [1])
    assert acompanhamento.cobrado_e_parado(a, "2026-07-01 10:00:00", HOJE) == 20


def test_cobrado_mas_andou_depois_nao_e_caso_grave(con):
    uid = acompanhamento.criar_usuario(con, "igor", "Igor", "x")
    acompanhamento.registrar(con, 1, "cobranca", "cobrei", uid, quando="2026-07-08")
    a = acompanhamento.anotacoes_de(con, [1])
    assert acompanhamento.cobrado_e_parado(a, "2026-07-20 10:00:00", HOJE) is None


def test_sem_cobranca_nao_e_caso_grave(con):
    assert acompanhamento.cobrado_e_parado([], "2026-07-01 10:00:00", HOJE) is None
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_acompanhamento.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'acompanhamento'`

- [ ] **Step 3: Escrever a implementação**

Criar `acompanhamento.py`:

```python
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
import os
import sqlite3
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
"""

# Parâmetros do scrypt. n=2**14 leva algumas dezenas de milissegundos, que é
# imperceptível num login e caro o bastante para tentativa em massa.
_N, _R, _P = 2 ** 14, 8, 1


def criar_esquema(con):
    con.executescript(ESQUEMA)
    con.commit()


def _hash(senha, sal=None):
    sal = sal or os.urandom(16)
    dk = hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${sal.hex()}${dk.hex()}"


def _confere(senha, guardado):
    try:
        _, sal_hex, _ = guardado.split("$")
    except (ValueError, AttributeError):
        return False
    return _hash(senha, bytes.fromhex(sal_hex)) == guardado


def criar_usuario(con, login, nome, senha):
    cur = con.execute(
        "INSERT INTO usuario (login, nome, senha_hash, criado_em) VALUES (?,?,?,?)",
        (login, nome, _hash(senha), datetime.now().isoformat(timespec="seconds")))
    con.commit()
    return cur.lastrowid


def autenticar(con, login, senha):
    r = con.execute(
        "SELECT id, login, nome, senha_hash FROM usuario WHERE login=? AND ativo=1",
        (login,)).fetchone()
    if r is None or not _confere(senha, r["senha_hash"]):
        return None
    return {"id": r["id"], "login": r["login"], "nome": r["nome"]}


def registrar(con, id_emissao, tipo, texto, usuario_id, quando=None, destino=None):
    agora = datetime.now()
    cur = con.execute(
        "INSERT INTO anotacao (id_emissao, tipo, texto, quando, registrado_em,"
        " usuario_id, destino) VALUES (?,?,?,?,?,?,?)",
        (id_emissao, tipo, texto, quando or agora.date().isoformat(),
         agora.isoformat(timespec="seconds"), usuario_id, destino))
    con.commit()
    return cur.lastrowid


def anotacoes_de(con, ids_emissao):
    """Todas as anotações dos PAs de uma cadeia, mais recente primeiro."""
    ids = [i for i in ids_emissao if i is not None]
    if not ids:
        return []
    marcas = ",".join("?" * len(ids))
    return [dict(r) for r in con.execute(
        f"SELECT a.id, a.id_emissao, a.tipo, a.texto, a.quando, a.registrado_em,"
        f" a.destino, u.nome AS autor FROM anotacao a"
        f" JOIN usuario u ON u.id = a.usuario_id"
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
            " a.destino, u.nome AS autor FROM anotacao a"
            " JOIN usuario u ON u.id = a.usuario_id"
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
    quando não houve cobrança ou quando o processo andou depois dela.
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
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_acompanhamento.py -v`
Expected: PASS nos 12 testes

- [ ] **Step 5: Commit**

```bash
git add acompanhamento.py tests/test_acompanhamento.py
git commit -m "feat: banco de acompanhamento, anotacao por PA e sinal de cobrado e parado"
```

---

### Task 7: Autenticação na API

**Files:**
- Create: `api/auth.py`, `api/usuarios.py`
- Modify: `api/main.py` (middleware de sessão, banco de acompanhamento no estado, incluir rotas de auth)
- Modify: `api/esquemas.py` (modelos de login)
- Create: `tests/test_auth.py`

**Interfaces:**
- Consumes: `acompanhamento.autenticar/criar_esquema`
- Produces:
  - `POST /api/login` body `{login, senha}` -> `{id, login, nome}` ou 401
  - `POST /api/logout` -> 204
  - `GET /api/eu` -> usuário ou 401
  - `api.auth.usuario_logado(request) -> dict` (dependência do FastAPI; levanta 401)
  - `criar_app(caminho_espelho=None, caminho_acompanhamento=None, chave_sessao=None)`

- [ ] **Step 1: Escrever o teste que falha**

Criar `tests/test_auth.py`:

```python
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento
import sqlite3
from api.main import criar_app


@pytest.fixture
def cliente(tmp_path):
    caminho = str(tmp_path / "acompanhamento.db")
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)
    acompanhamento.criar_usuario(con, "igor", "Igor Macedo", "senha-boa")
    con.close()
    app = criar_app(caminho_espelho=str(tmp_path / "vazio.db"),
                    caminho_acompanhamento=caminho, chave_sessao="teste")
    return TestClient(app)


def test_eu_sem_sessao_devolve_401(cliente):
    assert cliente.get("/api/eu").status_code == 401


def test_login_valido_cria_sessao(cliente):
    r = cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    assert r.status_code == 200
    assert r.json()["nome"] == "Igor Macedo"
    assert cliente.get("/api/eu").json()["login"] == "igor"


def test_login_invalido_devolve_401_sem_dizer_o_que_errou(cliente):
    r = cliente.post("/api/login", json={"login": "igor", "senha": "errada"})
    assert r.status_code == 401
    # Nunca distinguir "usuário não existe" de "senha errada": a diferença
    # entrega quais logins são válidos.
    assert "senha" not in r.json()["detail"].lower()


def test_logout_encerra_a_sessao(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    assert cliente.post("/api/logout").status_code == 204
    assert cliente.get("/api/eu").status_code == 401


def test_leitura_continua_aberta_sem_login(cliente):
    # A lista é leitura: exigir login nela só atrapalharia sem proteger nada
    # que o 1Doc já não mostre a quem tem acesso à rede.
    assert cliente.get("/api/contratacoes").status_code == 200


def test_tentativas_de_login_sao_limitadas(cliente):
    for _ in range(10):
        cliente.post("/api/login", json={"login": "igor", "senha": "errada"})
    r = cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    assert r.status_code == 429
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_auth.py -v`
Expected: FAIL com `TypeError: criar_app() got an unexpected keyword argument 'caminho_acompanhamento'`

- [ ] **Step 3: Acrescentar os esquemas de login**

Acrescentar em `api/esquemas.py`:

```python
class Credenciais(BaseModel):
    login: str
    senha: str


class Usuario(BaseModel):
    id: int
    login: str
    nome: str


class Anotacao(BaseModel):
    id: int
    id_emissao: int
    tipo: str
    texto: Optional[str] = None
    quando: str
    registrado_em: str
    destino: Optional[str] = None
    autor: str


class NovaAnotacao(BaseModel):
    tipo: str
    texto: Optional[str] = None
    quando: Optional[str] = None
```

- [ ] **Step 4: Escrever a autenticação**

Criar `api/auth.py`:

```python
# -*- coding: utf-8 -*-
"""Sessão e login.

Numa rede interna de prefeitura qualquer máquina alcança o servidor. Sem senha,
qualquer pessoa registraria cobrança no nome do Secretário, e essa anotação pode
virar assunto político. Leitura fica aberta; escrita exige sessão.
"""
import time

from fastapi import APIRouter, HTTPException, Request, Response

import acompanhamento
from api import esquemas

rotas = APIRouter(prefix="/api")

# Limite de tentativas por IP: senha fraca em rede interna cai em força bruta
# em minutos. Cinco erros fecham a porta por quinze minutos.
_MAX_ERROS = 5
_JANELA = 900
_erros: dict[str, list[float]] = {}


def _bloqueado(ip):
    agora = time.time()
    tentativas = [t for t in _erros.get(ip, []) if agora - t < _JANELA]
    _erros[ip] = tentativas
    return len(tentativas) >= _MAX_ERROS


def _anotar_erro(ip):
    _erros.setdefault(ip, []).append(time.time())


def usuario_logado(request: Request):
    """Dependência das rotas de escrita. Levanta 401 se não houver sessão."""
    u = request.session.get("usuario")
    if not u:
        raise HTTPException(401, "Faça login para registrar.")
    return u


@rotas.post("/login", response_model=esquemas.Usuario)
def login(request: Request, dados: esquemas.Credenciais):
    ip = request.client.host if request.client else "?"
    if _bloqueado(ip):
        raise HTTPException(429, "Tentativas demais. Aguarde quinze minutos.")
    u = acompanhamento.autenticar(request.app.state.acompanhamento,
                                  dados.login, dados.senha)
    if u is None:
        _anotar_erro(ip)
        # Mensagem única de propósito: distinguir "não existe" de "errada"
        # entregaria quais logins são válidos.
        raise HTTPException(401, "Credenciais inválidas.")
    _erros.pop(ip, None)
    request.session["usuario"] = u
    return u


@rotas.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()
    return Response(status_code=204)


@rotas.get("/eu", response_model=esquemas.Usuario)
def eu(request: Request):
    return usuario_logado(request)
```

Criar `api/usuarios.py`:

```python
# -*- coding: utf-8 -*-
"""Cria e lista usuários pela linha de comando.

    python -m api.usuarios criar igor "Igor Macedo"
    python -m api.usuarios listar

Não há auto-cadastro: são poucas pessoas conhecidas, e um formulário de
cadastro aberto numa rede interna é porta de entrada, não conveniência.
"""
import argparse
import getpass
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAMINHO = os.path.join(BASE_DIR, "acompanhamento.db")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("criar")
    c.add_argument("login")
    c.add_argument("nome")
    sub.add_parser("listar")
    a = p.parse_args()

    con = sqlite3.connect(CAMINHO)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)

    if a.cmd == "criar":
        senha = getpass.getpass("Senha: ")
        if len(senha) < 8:
            raise SystemExit("Senha curta demais: mínimo de 8 caracteres.")
        if senha != getpass.getpass("Confirme: "):
            raise SystemExit("As senhas não conferem.")
        acompanhamento.criar_usuario(con, a.login, a.nome, senha)
        print(f"Usuário {a.login} criado.")
    else:
        for r in con.execute("SELECT login, nome, ativo, criado_em FROM usuario"):
            estado = "ativo" if r["ativo"] else "inativo"
            print(f"{r['login']:20s} {r['nome']:30s} {estado}  {r['criado_em']}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Ligar no app**

Substituir `criar_app` em `api/main.py`:

```python
def criar_app(caminho_espelho=None, caminho_acompanhamento=None, chave_sessao=None):
    caminho = caminho_espelho or ESPELHO_PADRAO
    app = FastAPI(title="Gargalos, Secretaria de Administração", docs_url="/api/docs")

    # A chave assina o cookie de sessão. Fixá-la no ambiente mantém a sessão
    # válida entre reinícios do servidor; sem ela, todo mundo é deslogado a
    # cada reinício.
    from starlette.middleware.sessions import SessionMiddleware
    app.add_middleware(
        SessionMiddleware,
        secret_key=chave_sessao or os.environ.get("CHAVE_SESSAO") or os.urandom(32).hex(),
        session_cookie="sessao", same_site="lax", https_only=False, max_age=8 * 3600)

    if os.path.exists(caminho):
        espelho.garantir_wal(caminho)
    app.state.espelho = espelho.Espelho(caminho)

    con = sqlite3.connect(caminho_acompanhamento or ACOMPANHAMENTO_PADRAO,
                          check_same_thread=False)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)
    app.state.acompanhamento = con

    app.include_router(rotas_contratacoes)
    app.include_router(rotas_auth)
    _montar_spa(app)
    return app
```

E no topo do arquivo:

```python
import sqlite3

import acompanhamento
from api.auth import rotas as rotas_auth

ACOMPANHAMENTO_PADRAO = os.path.join(BASE_DIR, "acompanhamento.db")
```

- [ ] **Step 6: Rodar e verificar que passa**

Run: `python -m pytest tests/test_auth.py -v`
Expected: PASS nos 6 testes

- [ ] **Step 7: Criar o primeiro usuário e conferir na mão**

```bash
python -m api.usuarios criar igor "Igor Macedo"
python -m api.usuarios listar
```
Expected: usuário listado como ativo; `acompanhamento.db` criado; `git status` deve mostrá-lo como ignorado (acrescentar `acompanhamento.db` ao `.gitignore` neste passo)

- [ ] **Step 8: Commit**

```bash
git add api/auth.py api/usuarios.py api/main.py api/esquemas.py tests/test_auth.py .gitignore
git commit -m "feat: login com senha, sessao assinada e limite de tentativas"
```

---

### Task 8: Anotações, rotas e tela

**Files:**
- Create: `api/rotas_anotacoes.py`
- Modify: `api/main.py` (incluir as rotas), `api/rotas_contratacoes.py` (juntar anotações ao detalhe e o sinal à linha)
- Modify: `api/esquemas.py` (`Detalhe` ganha `anotacoes`; `Linha` ganha `cobrado_ha`)
- Create: `web/src/componentes/Anotacoes.tsx`, `web/src/telas/Login.tsx`
- Modify: `web/src/telas/Contratacao.tsx`, `web/src/main.tsx`, `web/src/tipos.ts`
- Create: `tests/test_anotacoes.py`

**Interfaces:**
- Consumes: `acompanhamento.registrar/anotacoes_de/cobrado_e_parado`, `api.auth.usuario_logado`
- Produces:
  - `POST /api/contratacoes/{id_emissao}/anotacoes` body `{tipo, texto, quando?}` -> `Anotacao`, 401 sem sessão
  - `GET /api/contratacoes/{id}` passa a devolver `anotacoes: [...]`
  - `Linha` passa a ter `cobrado_ha: int | null`

- [ ] **Step 1: Escrever o teste que falha**

Criar `tests/test_anotacoes.py`:

```python
import os
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento
from api.main import criar_app
from test_cadeias import DDL_TESTE


@pytest.fixture
def cliente(tmp_path):
    esp = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(esp)
    con.executescript(DDL_TESTE)
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES ('H1',1,NULL,1,2026,43208,'Pregão Eletrônico','licitacao','Merenda',"
        " '2026-01-01','PMM-SMS - Saúde','PMM-ADV-ADM - Procuradoria','Recebido',0,"
        " 'Publicação','2026-07-01 10:00:00','2026-07-28 00:00:00')")
    con.commit()
    con.close()

    aco = str(tmp_path / "acompanhamento.db")
    c2 = sqlite3.connect(aco)
    c2.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(c2)
    acompanhamento.criar_usuario(c2, "igor", "Igor", "senha-boa")
    c2.close()

    return TestClient(criar_app(caminho_espelho=esp, caminho_acompanhamento=aco,
                                chave_sessao="teste"))


def test_registrar_sem_login_devolve_401(cliente):
    r = cliente.post("/api/contratacoes/1/anotacoes",
                     json={"tipo": "cobranca", "texto": "cobrei"})
    assert r.status_code == 401


def test_registrar_com_login_grava_e_aparece_no_detalhe(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    r = cliente.post("/api/contratacoes/1/anotacoes",
                     json={"tipo": "cobranca", "texto": "liguei", "quando": "2026-07-08"})
    assert r.status_code == 201
    assert r.json()["autor"] == "Igor"
    # O setor cobrado é copiado no momento: daqui a um mês o processo terá
    # mudado de setor e o registro precisa dizer quem foi cobrado então.
    assert "Procuradoria" in r.json()["destino"]

    d = cliente.get("/api/contratacoes/1").json()
    assert len(d["anotacoes"]) == 1


def test_tipo_invalido_devolve_422(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    r = cliente.post("/api/contratacoes/1/anotacoes", json={"tipo": "bilhete"})
    assert r.status_code == 422


def test_anotar_pa_fora_do_espelho_devolve_404(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    r = cliente.post("/api/contratacoes/99999/anotacoes",
                     json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 404


def test_linha_marca_cobrado_e_parado(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    cliente.post("/api/contratacoes/1/anotacoes",
                 json={"tipo": "cobranca", "texto": "cobrei", "quando": "2026-07-08"})
    linhas = cliente.get("/api/contratacoes").json()["linhas"]
    # O PA não se moveu desde 2026-07-01, e foi cobrado em 08/07: é caso grave.
    assert linhas[0]["cobrado_ha"] is not None
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_anotacoes.py -v`
Expected: FAIL com 404 no POST (a rota não existe)

- [ ] **Step 3: Escrever as rotas de escrita**

Criar `api/rotas_anotacoes.py`:

```python
# -*- coding: utf-8 -*-
"""Endpoints de escrita. Só chega aqui quem tem sessão."""
from fastapi import APIRouter, Depends, HTTPException, Request

import acompanhamento
import consulta
from api import esquemas
from api.auth import usuario_logado

rotas = APIRouter(prefix="/api")

TIPOS = ("cobranca", "observacao")


def _cadeia_com(request, id_emissao):
    for c in consulta.ativas_do_ciclo(request.app.state.espelho.cadeias()):
        if any(p.get("id_emissao") == id_emissao for p in c["membros"]):
            return c
    return None


@rotas.post("/contratacoes/{id_emissao}/anotacoes",
            response_model=esquemas.Anotacao, status_code=201)
def anotar(request: Request, id_emissao: int, dados: esquemas.NovaAnotacao,
           usuario=Depends(usuario_logado)):
    if dados.tipo not in TIPOS:
        raise HTTPException(422, f"Tipo inválido. Use um de: {', '.join(TIPOS)}.")
    cadeia = _cadeia_com(request, id_emissao)
    if cadeia is None:
        raise HTTPException(404, "Contratação não encontrada no período coletado.")

    con = request.app.state.acompanhamento
    novo_id = acompanhamento.registrar(
        con, id_emissao, dados.tipo, dados.texto, usuario["id"],
        quando=dados.quando,
        # Copiado agora de propósito: o registro tem que dizer quem foi cobrado
        # naquele momento, não quem está com o processo hoje.
        destino=cadeia["ponta"].get("destino_setor") if dados.tipo == "cobranca" else None)
    for a in acompanhamento.anotacoes_de(con, [id_emissao]):
        if a["id"] == novo_id:
            return a
    raise HTTPException(500, "Anotação gravada mas não encontrada.")
```

- [ ] **Step 4: Juntar as anotações à leitura**

Em `api/esquemas.py`, acrescentar `cobrado_ha: Optional[int] = None` em `Linha` e `anotacoes: list[Anotacao] = []` em `Detalhe`.

Em `web/src/tipos.ts`, acrescentar o mesmo campo à interface `Linha`, senão o TypeScript não deixa a tabela usá-lo:

```typescript
  cobrado_ha: number | null;
```

E marcar a linha cobrada e parada na tabela de `Gargalos.tsx`, logo depois da célula de objeto:

```tsx
                  {l.cobrado_ha !== null && (
                    <span className="selo" style={{ background: "var(--age-3)", color: "var(--bg)" }}>
                      cobrado há {l.cobrado_ha}d, sem andar
                    </span>
                  )}
```

Em `api/rotas_contratacoes.py`, substituir `listar` e o fim de `detalhe`:

```python
from datetime import datetime

import acompanhamento


def _com_sinal(request, cadeias_ativas, linhas):
    """Marca as linhas cobradas que não andaram desde a cobrança.

    Uma consulta só para todas as linhas: por linha seriam 146 idas ao banco
    para trazer, quase sempre, nada.
    """
    por_pa = acompanhamento.anotacoes_por_pa(request.app.state.acompanhamento)
    hoje = datetime.now()
    por_id = {c["ponta"]["id_emissao"]: c for c in cadeias_ativas}
    for l in linhas:
        c = por_id.get(l["id"])
        if c is None:
            continue
        anot = [a for p in c["membros"]
                for a in por_pa.get(p.get("id_emissao"), [])]
        l["cobrado_ha"] = acompanhamento.cobrado_e_parado(
            anot, c["ponta"].get("ultima_movimentacao"), hoje)
    return linhas
```

Substituir o corpo de `listar` por:

```python
@rotas.get("/contratacoes", response_model=esquemas.ListaContratacoes)
def listar(request: Request, q: str = "", grupo: str = "todos", setor: str = "",
           secretaria: str = "", so_atrasadas: bool = False):
    ativas = consulta.ativas_do_ciclo(_espelho(request).cadeias())
    linhas = _com_sinal(request, ativas, [consulta.para_linha(c) for c in ativas])
    # O resumo conta o universo inteiro, não o filtrado: o cabeçalho tem que
    # continuar dizendo quanto existe enquanto o usuário estreita a busca.
    return esquemas.ListaContratacoes(
        resumo=consulta.resumo(linhas),
        linhas=consulta.ordenar(consulta.filtrar(
            linhas, q=q, grupo=grupo, setor=setor, secretaria=secretaria,
            so_atrasadas=so_atrasadas)),
    )
```

E trocar o `return` de `detalhe` por:

```python
    return esquemas.Detalhe(
        linha=consulta.para_linha(alvo),
        membros=membros,
        parcial=alvo["parcial"],
        anotacoes=acompanhamento.anotacoes_de(
            request.app.state.acompanhamento,
            [p.get("id_emissao") for p in alvo["membros"]]),
    )
```

**Atenção:** `consulta.ordenar` e `consulta.filtrar` reprojetam itens sem a chave `id`. Como `_com_sinal` devolve linhas já projetadas (que têm `id`), elas passam intactas e o `cobrado_ha` sobrevive ao filtro.

Incluir as rotas em `api/main.py`:

```python
from api.rotas_anotacoes import rotas as rotas_anotacoes
...
    app.include_router(rotas_anotacoes)
```

- [ ] **Step 5: Rodar e verificar que passa**

Run: `python -m pytest tests/ -v`
Expected: PASS em toda a suíte, incluindo os 38 testes antigos de `cadeias.py`

- [ ] **Step 6: Escrever a tela de login**

Criar `web/src/telas/Login.tsx`:

```tsx
import { useState } from "react";

export function Login({ aoEntrar }: { aoEntrar: () => void }) {
  const [login, setLogin] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    const r = await fetch("/api/login", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ login, senha }),
    });
    if (r.ok) { aoEntrar(); return; }
    setErro(r.status === 429
      ? "Tentativas demais. Aguarde quinze minutos."
      : "Credenciais inválidas.");
  }

  return (
    <div className="pagina" style={{ maxWidth: 380, marginTop: "10vh" }}>
      <h1 className="titulo">Entrar</h1>
      <form onSubmit={enviar} style={{ display: "grid", gap: "0.8rem", marginTop: "1.5rem" }}>
        <input placeholder="usuário" value={login} onChange={(e) => setLogin(e.target.value)}
               autoFocus style={{ padding: "0.6rem", border: "1px solid var(--linha)", borderRadius: 6 }} />
        <input type="password" placeholder="senha" value={senha}
               onChange={(e) => setSenha(e.target.value)}
               style={{ padding: "0.6rem", border: "1px solid var(--linha)", borderRadius: 6 }} />
        <button type="submit" style={{ padding: "0.6rem", borderRadius: 6, cursor: "pointer" }}>
          Entrar
        </button>
        {erro && <p style={{ color: "var(--age-3)" }}>{erro}</p>}
      </form>
    </div>
  );
}
```

- [ ] **Step 7: Escrever o componente de anotações**

Criar `web/src/componentes/Anotacoes.tsx`:

```tsx
import { useEffect, useState } from "react";

export interface Anotacao {
  id: number; id_emissao: number; tipo: string; texto: string | null;
  quando: string; registrado_em: string; destino: string | null; autor: string;
}

interface Props { id: number; anotacoes: Anotacao[]; aoGravar: () => void; }

export function Anotacoes({ id, anotacoes, aoGravar }: Props) {
  const chave = `rascunho:${id}`;
  const [tipo, setTipo] = useState("cobranca");
  // O rascunho sobrevive à sessão expirada: perder uma observação longa por
  // timeout é o jeito mais rápido de abandonarem o sistema.
  const [texto, setTexto] = useState(() => localStorage.getItem(chave) ?? "");
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => { localStorage.setItem(chave, texto); }, [chave, texto]);

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    const r = await fetch(`/api/contratacoes/${id}/anotacoes`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tipo, texto }),
    });
    if (r.status === 401) { setErro("Sua sessão expirou. Entre de novo; o texto foi guardado."); return; }
    if (!r.ok) { setErro("Não foi possível gravar."); return; }
    localStorage.removeItem(chave);
    setTexto(""); setErro(null); aoGravar();
  }

  return (
    <section style={{ marginTop: "2rem" }}>
      <h2 style={{ fontSize: "1.05rem" }}>Acompanhamento</h2>
      <form onSubmit={enviar} style={{ display: "grid", gap: "0.6rem", margin: "0.8rem 0" }}>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <label><input type="radio" checked={tipo === "cobranca"}
                        onChange={() => setTipo("cobranca")} /> Registrar cobrança</label>
          <label><input type="radio" checked={tipo === "observacao"}
                        onChange={() => setTipo("observacao")} /> Observação</label>
        </div>
        <textarea value={texto} onChange={(e) => setTexto(e.target.value)} rows={3}
                  placeholder={tipo === "cobranca" ? "Com quem falou, e o que disseram" : "O que precisa ficar registrado"}
                  style={{ padding: "0.6rem", border: "1px solid var(--linha)", borderRadius: 6, font: "inherit" }} />
        <button type="submit" style={{ justifySelf: "start", padding: "0.5rem 1rem", borderRadius: 6, cursor: "pointer" }}>
          Gravar
        </button>
        {erro && <p style={{ color: "var(--age-3)" }}>{erro}</p>}
      </form>

      {anotacoes.length === 0 && <p style={{ color: "var(--tinta-fraca)" }}>Nada registrado ainda.</p>}
      {anotacoes.map((a) => (
        <div key={a.id} style={{ borderLeft: "3px solid var(--linha)", padding: "0.4rem 0 0.4rem 0.8rem", marginBottom: "0.8rem" }}>
          <div style={{ fontSize: "0.85rem", color: "var(--tinta-fraca)" }}>
            {a.tipo === "cobranca" ? "Cobrança" : "Observação"} · {a.quando} · {a.autor}
            {a.destino && ` · ${a.destino}`}
          </div>
          <div>{a.texto}</div>
        </div>
      ))}
    </section>
  );
}
```

- [ ] **Step 8: Ligar na tela de Contratação e no App**

Em `web/src/telas/Contratacao.tsx`, trocar o topo do componente por:

```tsx
import { useCallback, useEffect, useState } from "react";
import { Anotacoes, type Anotacao } from "../componentes/Anotacoes";
import { dias, dur } from "../formato";
import type { Linha } from "../tipos";

// ... (Etapa e Membro continuam iguais)
interface Detalhe { linha: Linha; membros: Membro[]; parcial: boolean; anotacoes: Anotacao[]; }

export function Contratacao({ id, aoVoltar }: { id: number; aoVoltar: () => void }) {
  const [d, setD] = useState<Detalhe | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    fetch(`/api/contratacoes/${id}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(setD)
      .catch(() => setErro("Contratação não encontrada no período coletado."));
  }, [id]);

  useEffect(() => { carregar(); }, [carregar]);
```

e, antes do `</div>` final do `return`, acrescentar:

```tsx
      <Anotacoes id={id} anotacoes={d.anotacoes} aoGravar={carregar} />
```

Substituir `web/src/main.tsx`:

```tsx
import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { Contratacao } from "./telas/Contratacao";
import { Gargalos } from "./telas/Gargalos";
import { Login } from "./telas/Login";
import "./estilo.css";

function App() {
  const [aberta, setAberta] = useState<number | null>(null);
  const [logado, setLogado] = useState<boolean | null>(null);
  const [pedindoLogin, setPedindoLogin] = useState(false);

  useEffect(() => {
    fetch("/api/eu").then((r) => setLogado(r.ok)).catch(() => setLogado(false));
  }, []);

  // A leitura fica aberta: exigir login para ver a lista não protegeria nada
  // que o 1Doc já não mostre a quem tem acesso à rede. O login só aparece
  // quando alguém tenta gravar.
  if (pedindoLogin) {
    return <Login aoEntrar={() => { setLogado(true); setPedindoLogin(false); }} />;
  }
  if (aberta !== null) {
    return <Contratacao id={aberta} aoVoltar={() => setAberta(null)} />;
  }
  return <Gargalos aoAbrir={setAberta} />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><App /></React.StrictMode>
);
```

Em `web/src/componentes/Anotacoes.tsx`, acrescentar `aoPedirLogin: () => void` às `Props` e chamá-lo no ramo do 401, para que a tela de login apareça em vez de só a mensagem. Passar `aoPedirLogin={() => setPedindoLogin(true)}` de `App` até `Anotacoes`, via prop de `Contratacao`.

- [ ] **Step 9: Compilar, rodar a suíte e conferir na mão**

```bash
cd web && npm run build && cd ..
python -m pytest tests/ -v
uvicorn api.main:app --port 8000
```
Conferir: abrir uma contratação, tentar gravar sem login e receber a mensagem; entrar; gravar uma cobrança; ela aparece na linha do tempo com autor e setor cobrado; voltar à lista e ver a marca de cobrado.

- [ ] **Step 10: Commit**

```bash
git add api web tests/test_anotacoes.py
git commit -m "feat: registro de cobranca e observacao, com rascunho preservado"
```

---

### Task 9: Operação, coleta agendada e documentação

Sem esta task o sistema mostra o mesmo dado para sempre: nada dispara a coleta.

**Files:**
- Create: `coletar.bat`
- Create: `OPERACAO.md`
- Modify: `.gitignore`

**Interfaces:**
- Consumes: `1doc_cadeia_licitacao.py ingerir` (existente, incremental, com pausa de 1 s e retry em 429 e 5xx)
- Produces: tarefa agendada do Windows chamando `coletar.bat`; `OPERACAO.md` com o procedimento de subir, parar e diagnosticar

- [ ] **Step 1: Escrever o script de coleta**

Criar `coletar.bat`:

```bat
@echo off
REM Coleta incremental do 1Doc. Chamado pelo Agendador de Tarefas do Windows.
REM Roda fora do processo web de proposito: se a API do 1Doc cair de madrugada,
REM o sistema continua no ar mostrando o dado de ontem, em vez de morrer junto.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python 1doc_cadeia_licitacao.py ingerir >> coleta.log 2>&1
```

- [ ] **Step 2: Conferir que a coleta roda e o log registra**

Run: `coletar.bat && type coleta.log`
Expected: o log termina sem traceback, e `python -c "import sqlite3; print(sqlite3.connect('cadeias.db').execute('SELECT MAX(coletado_em) FROM pa').fetchone()[0])"` mostra a data de hoje

- [ ] **Step 3: Registrar a tarefa agendada**

Run (num terminal como administrador):
```bat
schtasks /create /tn "1Doc coleta" /tr "\"%CD%\coletar.bat\"" /sc hourly /ru SYSTEM /f
schtasks /query /tn "1Doc coleta"
```
Expected: a tarefa aparece com agendamento de hora em hora

- [ ] **Step 4: Conferir que a coleta não derruba quem está consultando**

Com `uvicorn api.main:app --port 8000` no ar e a lista aberta no navegador, rodar `coletar.bat` e recarregar a página.
Expected: nenhum erro de banco travado (é o WAL da Task 2 fazendo efeito), e a faixa de coleta passa a dizer "agora há pouco"

- [ ] **Step 5: Ignorar o log e o banco de escrita**

Acrescentar ao `.gitignore`:

```gitignore
acompanhamento.db
coleta.log
```

- [ ] **Step 6: Escrever o procedimento**

Criar `OPERACAO.md`:

```markdown
# Operação

## Subir

    pip install -r requirements.txt
    set CHAVE_SESSAO=<uma string longa e fixa>
    uvicorn api.main:app --host 0.0.0.0 --port 8000

`CHAVE_SESSAO` precisa ser fixa entre reinícios; sem ela, todo mundo é
deslogado sempre que o servidor reinicia.

## Criar usuário

    python -m api.usuarios criar <login> "<Nome Completo>"
    python -m api.usuarios listar

Não existe auto-cadastro. Para desativar alguém:

    python -c "import sqlite3; c=sqlite3.connect('acompanhamento.db'); c.execute('UPDATE usuario SET ativo=0 WHERE login=?', ('<login>',)); c.commit()"

## Coleta

Roda de hora em hora pelo Agendador de Tarefas do Windows, tarefa "1Doc coleta".
Para rodar na mão: `coletar.bat`. O log fica em `coleta.log`.

A aplicação relê o banco sozinha quando a coleta termina; não precisa reiniciar.

## Diagnóstico

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Tela diz que a coleta não rodou | `cadeias.db` ausente | Rodar `coletar.bat` |
| Faixa de coleta em vermelho | Coleta parada há mais de 24 h | Ver `coleta.log` e a tarefa agendada |
| Erro de banco travado | WAL desligado no espelho | `python -c "import espelho; print(espelho.garantir_wal('cadeias.db'))"` |
| Todo mundo deslogado após reinício | `CHAVE_SESSAO` não fixada | Definir a variável de ambiente |
| Interface em branco com aviso | `web/dist` não compilado | `cd web && npm install && npm run build` |

## O que pode ser apagado sem medo

`cadeias.db` é espelho descartável: apagar e rodar `coletar.bat` reconstrói.
`acompanhamento.db` **não**: guarda usuários e as anotações, e não existe em
outro lugar. É o único arquivo deste sistema que precisa de backup.
```

- [ ] **Step 7: Conferir o backup do que não é reconstruível**

Run: `python -c "import sqlite3; c=sqlite3.connect('acompanhamento.db'); print(c.execute('SELECT COUNT(*) FROM anotacao').fetchone()[0], 'anotações'); print(c.execute('SELECT COUNT(*) FROM usuario').fetchone()[0], 'usuários')"`
Expected: os números batem com o que foi registrado, e `OPERACAO.md` deixa claro que só este arquivo precisa de backup

- [ ] **Step 8: Commit**

```bash
git add coletar.bat OPERACAO.md .gitignore
git commit -m "chore: coleta agendada, procedimento de operacao e diagnostico"
```

---

## Verificação final

- [ ] `python -m pytest tests/ -v` passa inteiro, incluindo os 38 testes originais de `cadeias.py` sem edição
- [ ] `cd web && npx vitest run` passa
- [ ] `grep -rn "cadeias.db" api/ espelho.py` não mostra nenhuma conexão de escrita além de `garantir_wal`
- [ ] `uvicorn api.main:app --port 8000` sobe e serve lista, detalhe e login numa porta só
- [ ] Os três botões somam: `Todas` = `Na minha mão` + `Esperando terceiros`
- [ ] Buscar "merenda" sem acento acha "Aquisição de merenda"
- [ ] Uma contratação sem etapa registrada abre sem erro e diz "Sem etapas registradas no 1Doc"
- [ ] Apagar `cadeias.db`, recarregar a página: a aplicação diz que a coleta não rodou, e as anotações continuam em `acompanhamento.db`
- [ ] Rodar `1doc_cadeia_licitacao.py ingerir` com a aplicação no ar: nenhum erro de banco travado, e a lista reflete os novos dados sem reiniciar o servidor
- [ ] `python verifica_contraste.py` aprova as quatro cores de idade sobre o fundo claro
- [ ] `git status` não mostra `acompanhamento.db`, `cadeias.db` nem `coleta.log` como não versionados
- [ ] `schtasks /query /tn "1Doc coleta"` mostra a tarefa agendada de hora em hora
- [ ] As caixas de secretaria e de setor listam todas as opções mesmo com um filtro aplicado
- [ ] `web/dist` está versionado: `git ls-files web/dist | head` devolve arquivos
