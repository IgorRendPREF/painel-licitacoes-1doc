# Painel por contratação com recorte de atividade — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fazer o painel mostrar contratações (cadeias de PAs) ativas em vez de PAs individuais, para que processos antigos que já passaram o bastão parem de ocupar a tela.

**Architecture:** Um módulo de domínio novo, `cadeias.py`, monta o grafo de PAs ligados por `id_emissao_base`, escolhe a ponta viva de cada cadeia e a classifica em ativa ou dormente pela última movimentação. `1doc_painel.py` passa a renderizar o que esse módulo entrega, com a tela 1 paginada por contratação e a tela 2 ganhando o bloco de dormentes. `1doc_cadeia_licitacao.py` troca sua `montar_cadeia` pela do módulo.

**Tech Stack:** Python 3.12, sqlite3 e html da biblioteca padrão, pytest 9.1.1. Sem dependência nova.

## Global Constraints

- Nenhuma alteração na coleta: `ingerir`, `backfill` e o schema de `cadeias.db` ficam intactos.
- `cadeias.py` não pode importar `1doc_cadeia_licitacao.py`: aquele módulo chama `carregar_env()` no nível do módulo e faz `sys.exit` quando não acha `ONEDOC_API_KEY`.
- Nomes de arquivo começando com dígito não são importáveis em Python. Só `cadeias.py` é testável por import; `1doc_painel.py` se testa por subprocesso.
- Janela de atividade padrão: 90 dias, exposta como `--janela-ativa`.
- Ciclo de compra: elo `instrucao` ou `licitacao`, ou assunto em `{"Gestão de Contratos e Atas", "Termo de Credenciamento"}` com etapa atual diferente de `"Execução"`.
- Ordem dos elos: `instrucao` < `licitacao` < `contrato` < `execucao`.
- Piso de meio dia no divisor da razão de atraso (`max(normal, 0.5)`), como já faz o painel.
- Todo cálculo de "hoje" entra por parâmetro, para o teste ser determinístico.
- Texto de tela em português, sem travessão (o projeto usa vírgula, dois-pontos ou parênteses).

---

## Estrutura de arquivos

| Arquivo | Responsabilidade |
|---|---|
| `cadeias.py` (novo) | Domínio. Lê o banco, monta cadeias, escolhe ponta, classifica estado e atraso. Não sabe o que é HTML. |
| `tests/test_cadeias.py` (novo) | Testes de unidade do domínio, com banco sqlite em memória. |
| `tests/test_painel_fumaca.py` (novo) | Gera o painel por subprocesso e confere invariantes do HTML. |
| `1doc_painel.py` (modificar) | Só renderização. Consome `cadeias.py`. Perde `travados`, `medianas_por_etapa`, `setores_travados`, `por_fase` e `fila_por_etapa`; ganha `paginas_contratacao`, `resumo_dormentes` e `etapas_das_ativas`. |
| `1doc_cadeia_licitacao.py` (modificar) | Comando `cadeia` passa a usar `cadeias.py`; `montar_cadeia` é removida. |
| `PRODUCT.md` (modificar) | Descrição das telas, que mudam. |

---

### Task 0: Versionar o projeto

A pasta não é repositório git, então nenhum passo de commit funciona sem isto.

**⚠️ Confirme com o usuário antes de rodar.** Ele pediu para perguntar antes de criar repositório no Desktop dele.

**Files:**
- Create: `.gitignore`

**Interfaces:**
- Consumes: nada
- Produces: repositório git com primeiro commit, para os demais passos de commit funcionarem

- [ ] **Step 1: Criar o .gitignore**

```gitignore
cadeias.db
painel.html
*.png
__pycache__/
.pytest_cache/
env.txt
.playwright-mcp/
```

`env.txt` entra na lista porque contém as chaves de API de produção do 1Doc e do e-Publica.

- [ ] **Step 2: Inicializar e commitar**

```bash
git init
git add .gitignore 1doc_cadeia_licitacao.py 1doc_painel.py verifica_contraste.py PRODUCT.md DESIGN.md docs/
git commit -m "chore: versiona o projeto do painel de licitacao"
```

- [ ] **Step 3: Conferir que a chave ficou de fora**

Run: `git ls-files | grep -c env.txt`
Expected: `0`

---

### Task 1: Montagem do grafo de cadeias

**Files:**
- Create: `cadeias.py`
- Create: `tests/test_cadeias.py`

**Interfaces:**
- Consumes: tabela `pa` de `cadeias.db` (colunas `hash`, `id_emissao`, `id_emissao_base`, `num`, `ano`, `id_assunto`, `assunto_nome`, `elo`, `objeto`, `data`, `origem_setor`, `destino_setor`, `situacao`, `etapa_atual`, `ultima_movimentacao`)
- Produces: `montar_cadeias(con) -> list[list[dict]]`, cada item é uma lista de PAs (dicts) da mesma cadeia, com a raiz na posição 0

- [ ] **Step 1: Escrever o teste que falha**

Criar `tests/test_cadeias.py`:

```python
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cadeias

DDL_TESTE = """
CREATE TABLE pa (
    hash TEXT PRIMARY KEY, id_emissao INTEGER UNIQUE, id_emissao_base INTEGER,
    num INTEGER, ano INTEGER, id_assunto INTEGER, assunto_nome TEXT, elo TEXT,
    objeto TEXT, data TEXT, origem_setor TEXT, destino_setor TEXT,
    situacao TEXT, total_despachos INTEGER, etapa_atual TEXT,
    ultima_movimentacao TEXT, coletado_em TEXT
);
CREATE TABLE etapa (
    hash TEXT, seq INTEGER, etapa TEXT, tipo TEXT,
    data_hora TEXT, setor TEXT, usuario TEXT, PRIMARY KEY (hash, seq)
);
"""


def banco(pas=(), etapas=()):
    """Banco em memória com o mesmo schema de cadeias.db."""
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(DDL_TESTE)
    for p in pas:
        campos = {
            "hash": p["hash"], "id_emissao": p["id_emissao"],
            "id_emissao_base": p.get("id_emissao_base"),
            "num": p.get("num", 0), "ano": p.get("ano", 2026),
            "id_assunto": p.get("id_assunto", 44068),
            "assunto_nome": p.get("assunto_nome", "Requisição de Compra"),
            "elo": p.get("elo", "instrucao"), "objeto": p.get("objeto", "obj"),
            "data": p.get("data", "2026-01-01"),
            "origem_setor": p.get("origem_setor", "SEC - Secretaria"),
            "destino_setor": p.get("destino_setor", "SET - Setor"),
            "situacao": p.get("situacao", "Recebido"),
            "total_despachos": 0, "etapa_atual": p.get("etapa_atual"),
            "ultima_movimentacao": p.get("ultima_movimentacao", "2026-07-01 10:00:00"),
            "coletado_em": "2026-07-28 00:00:00",
        }
        con.execute(
            "INSERT INTO pa ({}) VALUES ({})".format(
                ",".join(campos), ",".join("?" * len(campos))),
            list(campos.values()))
    for i, et in enumerate(etapas):
        con.execute(
            "INSERT INTO etapa (hash, seq, etapa, tipo, data_hora, setor, usuario)"
            " VALUES (?,?,?,?,?,?,?)",
            (et["hash"], et.get("seq", i), et["etapa"], et["tipo"],
             et["data_hora"], et.get("setor", ""), et.get("usuario", "")))
    con.commit()
    return con


def test_monta_cadeia_de_tres_pas_na_ordem():
    con = banco([
        {"hash": "A", "id_emissao": 100, "elo": "instrucao"},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100, "elo": "licitacao"},
        {"hash": "C", "id_emissao": 300, "id_emissao_base": 200, "elo": "contrato"},
    ])
    resultado = cadeias.montar_cadeias(con)
    assert len(resultado) == 1
    assert [p["hash"] for p in resultado[0]] == ["A", "B", "C"]


def test_pa_orfao_vira_raiz_da_propria_cadeia():
    # o pai 999 não está no banco (anterior à janela coletada)
    con = banco([{"hash": "B", "id_emissao": 200, "id_emissao_base": 999}])
    resultado = cadeias.montar_cadeias(con)
    assert len(resultado) == 1
    assert resultado[0][0]["hash"] == "B"


def test_grafo_com_ciclo_termina_e_nao_duplica_pa():
    con = banco([
        {"hash": "A", "id_emissao": 100, "id_emissao_base": 200},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100},
    ])
    resultado = cadeias.montar_cadeias(con)
    hashes = [p["hash"] for c in resultado for p in c]
    assert sorted(hashes) == ["A", "B"]      # cada PA aparece exatamente uma vez


def test_nenhum_pa_se_perde_na_montagem():
    con = banco([
        {"hash": "A", "id_emissao": 100},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100},
        {"hash": "C", "id_emissao": 300, "id_emissao_base": 999},   # órfão
        {"hash": "D", "id_emissao": 400, "id_emissao_base": 500},   # ciclo
        {"hash": "E", "id_emissao": 500, "id_emissao_base": 400},
    ])
    resultado = cadeias.montar_cadeias(con)
    hashes = [p["hash"] for c in resultado for p in c]
    assert sorted(hashes) == ["A", "B", "C", "D", "E"]
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `cd "C:/Users/Igor.PREFMAFRA/Desktop/1DOC API" && python -m pytest tests/test_cadeias.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'cadeias'`

- [ ] **Step 3: Escrever a implementação mínima**

Criar `cadeias.py`:

```python
# -*- coding: utf-8 -*-
"""Domínio das cadeias de contratação do 1Doc.

Uma contratação em Mafra não é um documento: é uma sequência de Processos
Administrativos com números próprios, ligados pelo campo `id_emissao_base`.
Este módulo monta essas cadeias e as classifica. Não sabe o que é HTML.
"""
import collections

# Ordem dos elos da cadeia. O `""` cobre PA de assunto fora da taxonomia.
ORDEM_ELO = {"instrucao": 0, "licitacao": 1, "contrato": 2, "execucao": 3, "": 9}


def montar_cadeias(con):
    """Agrupa os PAs do banco em cadeias, seguindo id_emissao_base.

    Devolve uma lista de listas de dicts; a raiz de cada cadeia vem na posição 0.
    Um PA cujo pai não está no banco (23% dos casos, porque a raiz é anterior à
    janela coletada) vira raiz da própria cadeia.
    """
    pas = {}
    for r in con.execute("SELECT * FROM pa"):
        d = dict(r)
        if d.get("id_emissao"):
            pas[d["id_emissao"]] = d

    filhos = collections.defaultdict(list)
    for p in pas.values():
        base = p.get("id_emissao_base")
        if base and base in pas and base != p["id_emissao"]:
            filhos[base].append(p["id_emissao"])

    raizes = [p for p in pas.values()
              if not p.get("id_emissao_base") or p["id_emissao_base"] not in pas]

    vistos_global = set()
    resultado = []
    for raiz in sorted(raizes, key=lambda p: p["id_emissao"]):
        membros, fila, vistos = [], [raiz["id_emissao"]], set()
        while fila:
            i = fila.pop(0)
            if i in vistos:
                continue
            vistos.add(i)
            membros.append(pas[i])
            fila.extend(sorted(filhos.get(i, [])))
        vistos_global |= vistos
        resultado.append(membros)

    # Um ciclo puro (A->B->A) não tem raiz e ficaria de fora; recolhe o resto
    # para que nenhum PA suma da contagem.
    sobra = [i for i in sorted(pas) if i not in vistos_global]
    for i in sobra:
        if i in vistos_global:
            continue
        membros, fila, vistos = [], [i], set()
        while fila:
            j = fila.pop(0)
            if j in vistos:
                continue
            vistos.add(j)
            membros.append(pas[j])
            fila.extend(sorted(filhos.get(j, [])))
        vistos_global |= vistos
        resultado.append(membros)
    return resultado
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_cadeias.py -v`
Expected: PASS nos 4 testes

- [ ] **Step 5: Conferir contra o banco real**

Run:
```bash
python -c "import sqlite3, cadeias; con=sqlite3.connect('cadeias.db'); con.row_factory=sqlite3.Row; c=cadeias.montar_cadeias(con); print('cadeias:',len(c),'PAs:',sum(len(x) for x in c), 'no banco:', con.execute('SELECT COUNT(*) FROM pa WHERE id_emissao IS NOT NULL').fetchone()[0])"
```
Expected: o total de PAs somado nas cadeias é igual ao total no banco (nenhum PA perdido)

- [ ] **Step 6: Commit**

```bash
git add cadeias.py tests/test_cadeias.py
git commit -m "feat: monta cadeias de PAs a partir de id_emissao_base"
```

---

### Task 2: Ponta, estado e recorte de ciclo de compra

**Files:**
- Modify: `cadeias.py`
- Modify: `tests/test_cadeias.py`

**Interfaces:**
- Consumes: `montar_cadeias(con)` da Task 1
- Produces:
  - `ASSUNTOS_CONTRATO_INICIAL: set[str]`
  - `JANELA_ATIVA_PADRAO: int` (90)
  - `escolher_ponta(membros) -> dict | None`
  - `no_ciclo_de_compra(ponta) -> bool`
  - `dias_desde(texto, hoje) -> int | None`

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar em `tests/test_cadeias.py`:

```python
from datetime import datetime

HOJE = datetime(2026, 7, 28, 12, 0, 0)


def test_ponta_e_o_pa_mais_avancado_ainda_aberto():
    membros = [
        {"hash": "A", "elo": "instrucao", "situacao": "Recebido",
         "ultima_movimentacao": "2026-01-01 10:00:00"},
        {"hash": "B", "elo": "licitacao", "situacao": "Recebido",
         "ultima_movimentacao": "2026-07-01 10:00:00"},
    ]
    assert cadeias.escolher_ponta(membros)["hash"] == "B"


def test_ponta_ignora_pa_finalizado_e_pega_o_irmao_aberto():
    membros = [
        {"hash": "A", "elo": "instrucao", "situacao": "Recebido",
         "ultima_movimentacao": "2026-07-20 10:00:00"},
        {"hash": "B", "elo": "licitacao", "situacao": "Finalizado",
         "ultima_movimentacao": "2026-07-01 10:00:00"},
    ]
    assert cadeias.escolher_ponta(membros)["hash"] == "A"


def test_empate_no_mesmo_elo_resolve_pela_movimentacao_mais_recente():
    membros = [
        {"hash": "A", "elo": "contrato", "situacao": "Recebido",
         "ultima_movimentacao": "2026-03-01 10:00:00"},
        {"hash": "B", "elo": "contrato", "situacao": "Recebido",
         "ultima_movimentacao": "2026-07-10 10:00:00"},
    ]
    assert cadeias.escolher_ponta(membros)["hash"] == "B"


def test_cadeia_toda_finalizada_nao_tem_ponta():
    membros = [{"hash": "A", "elo": "instrucao", "situacao": "Finalizado",
                "ultima_movimentacao": "2026-01-01 10:00:00"}]
    assert cadeias.escolher_ponta(membros) is None


def test_ciclo_de_compra_aceita_instrucao_e_licitacao():
    assert cadeias.no_ciclo_de_compra(
        {"elo": "instrucao", "assunto_nome": "Requisição de Compra", "etapa_atual": "Revisão/Correção"})
    assert cadeias.no_ciclo_de_compra(
        {"elo": "licitacao", "assunto_nome": "Pregão Eletrônico", "etapa_atual": "Publicação"})


def test_ciclo_de_compra_aceita_contrato_em_confeccao_mas_nao_em_execucao():
    em_confeccao = {"elo": "contrato", "assunto_nome": "Gestão de Contratos e Atas",
                    "etapa_atual": "Formalização e Assinaturas"}
    vigente = {"elo": "contrato", "assunto_nome": "Gestão de Contratos e Atas",
               "etapa_atual": "Execução"}
    assert cadeias.no_ciclo_de_compra(em_confeccao)
    assert not cadeias.no_ciclo_de_compra(vigente)


def test_ciclo_de_compra_recusa_aditivo_e_execucao():
    assert not cadeias.no_ciclo_de_compra(
        {"elo": "contrato", "assunto_nome": "Aditivo de Contrato", "etapa_atual": "Publicação"})
    assert not cadeias.no_ciclo_de_compra(
        {"elo": "execucao", "assunto_nome": "Autorização de Fornecimento", "etapa_atual": "Assinaturas"})


def test_dias_desde_aceita_data_com_e_sem_hora():
    assert cadeias.dias_desde("2026-07-18 12:00:00", HOJE) == 10
    assert cadeias.dias_desde("2026-07-18", HOJE) == 10
    assert cadeias.dias_desde(None, HOJE) is None
    assert cadeias.dias_desde("lixo", HOJE) is None
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_cadeias.py -v`
Expected: FAIL com `AttributeError: module 'cadeias' has no attribute 'escolher_ponta'`

- [ ] **Step 3: Escrever a implementação**

Acrescentar em `cadeias.py`, logo depois de `ORDEM_ELO`:

```python
from datetime import datetime

# Assuntos de contrato que ainda contam como ciclo de compra enquanto o contrato
# não entrou em vigência. Aditivo, apostilamento e rescisão são outro trabalho.
ASSUNTOS_CONTRATO_INICIAL = {"Gestão de Contratos e Atas", "Termo de Credenciamento"}

# "Execução" é estado permanente: contrato vigente, não fila parada.
ETAPA_CONTRATO_VIGENTE = "Execução"

JANELA_ATIVA_PADRAO = 90


def dias_desde(texto, hoje):
    """Dias inteiros entre `texto` e `hoje`. None se a data não for legível."""
    if not texto:
        return None
    t = str(texto).strip()
    for fmt, corte in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d", 10)):
        try:
            return max((hoje - datetime.strptime(t[:corte], fmt)).days, 0)
        except ValueError:
            continue
    return None


def escolher_ponta(membros):
    """O PA não finalizado mais avançado da cadeia, ou None se todos fecharam.

    Ordena por elo e desempata pela movimentação mais recente: uma cadeia pode ter
    dois PAs abertos no mesmo elo (credenciamento com vários termos, por exemplo).
    """
    abertos = [p for p in membros if (p.get("situacao") or "") != "Finalizado"]
    if not abertos:
        return None
    return sorted(
        abertos,
        key=lambda p: (ORDEM_ELO.get(p.get("elo") or "", 9),
                       p.get("ultima_movimentacao") or ""),
    )[-1]


def no_ciclo_de_compra(ponta):
    """A contratação ainda está no funil de compra (até assinar o contrato)?"""
    if ponta is None:
        return False
    if (ponta.get("elo") or "") in ("instrucao", "licitacao"):
        return True
    return (ponta.get("assunto_nome") in ASSUNTOS_CONTRATO_INICIAL
            and (ponta.get("etapa_atual") or "") != ETAPA_CONTRATO_VIGENTE)
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_cadeias.py -v`
Expected: PASS nos 12 testes

- [ ] **Step 5: Commit**

```bash
git add cadeias.py tests/test_cadeias.py
git commit -m "feat: escolhe a ponta viva da cadeia e recorta o ciclo de compra"
```

---

### Task 3: Medianas e montagem da visão completa

Move `medianas_por_etapa` de `1doc_painel.py` para `cadeias.py`, porque é regra de domínio, e monta a função de entrada que o painel vai consumir.

**Files:**
- Modify: `cadeias.py`
- Modify: `tests/test_cadeias.py`
- Modify: `1doc_painel.py:76-115` (remover `medianas_por_etapa`, passar a importar de `cadeias`)

**Interfaces:**
- Consumes: `montar_cadeias`, `escolher_ponta`, `no_ciclo_de_compra`, `dias_desde`
- Produces:
  - `medianas_por_etapa(con, min_amostras=4, retornar_brutos=False)` — assinatura idêntica à que sai do painel
  - `carregar(con, janela_ativa=JANELA_ATIVA_PADRAO, hoje=None) -> list[dict]`, cada dict com as chaves: `membros`, `raiz`, `ponta`, `parcial`, `estado`, `ciclo_compra`, `dias_sem_mover`, `dias_na_etapa`, `normal`, `razao`, `irmaos_no_elo`

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar em `tests/test_cadeias.py`:

```python
def test_carregar_marca_ativa_e_dormente_na_fronteira_da_janela():
    con = banco([
        {"hash": "A", "id_emissao": 1, "elo": "instrucao",
         "ultima_movimentacao": "2026-04-29 12:00:00"},   # 90 dias
        {"hash": "B", "id_emissao": 2, "elo": "instrucao",
         "ultima_movimentacao": "2026-04-28 12:00:00"},   # 91 dias
    ])
    por_hash = {c["ponta"]["hash"]: c for c in cadeias.carregar(con, hoje=HOJE)}
    assert por_hash["A"]["estado"] == "ativa"
    assert por_hash["B"]["estado"] == "dormente"


def test_carregar_marca_cadeia_parcial_quando_falta_o_pai():
    con = banco([{"hash": "B", "id_emissao": 200, "id_emissao_base": 999}])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["parcial"] is True


def test_carregar_nao_marca_parcial_quando_a_raiz_esta_no_banco():
    con = banco([
        {"hash": "A", "id_emissao": 100},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100},
    ])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["parcial"] is False


def test_ponta_sem_etapa_nao_quebra_e_fica_sem_atraso():
    con = banco([{"hash": "A", "id_emissao": 1, "etapa_atual": None,
                  "ultima_movimentacao": "2026-07-20 12:00:00"}])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["dias_na_etapa"] is None
    assert c["razao"] is None
    assert c["dias_sem_mover"] == 8


def test_razao_usa_a_mediana_da_etapa_com_piso_de_meio_dia():
    # 6 passagens fechadas de 2h em "Assinatura" -> mediana bem abaixo do piso
    etapas = []
    pas = []
    for i in range(6):
        h = f"F{i}"
        pas.append({"hash": h, "id_emissao": 500 + i, "situacao": "Finalizado",
                    "etapa_atual": "Assinatura"})
        etapas.append({"hash": h, "seq": 0, "etapa": "Assinatura", "tipo": "entrou",
                       "data_hora": "2026-05-01 08:00:00"})
        etapas.append({"hash": h, "seq": 1, "etapa": "Assinatura", "tipo": "saiu",
                       "data_hora": "2026-05-01 10:00:00"})
    pas.append({"hash": "X", "id_emissao": 1, "etapa_atual": "Assinatura",
                "ultima_movimentacao": "2026-07-20 12:00:00"})
    etapas.append({"hash": "X", "seq": 0, "etapa": "Assinatura", "tipo": "entrou",
                   "data_hora": "2026-07-18 12:00:00"})
    con = banco(pas, etapas)
    alvo = [c for c in cadeias.carregar(con, hoje=HOJE) if c["ponta"]["hash"] == "X"][0]
    assert alvo["dias_na_etapa"] == 10
    assert alvo["razao"] == pytest.approx(20.0)   # 10 dias / piso de 0,5


def test_irmaos_no_elo_conta_os_outros_abertos_no_mesmo_nivel():
    con = banco([
        {"hash": "A", "id_emissao": 100, "elo": "instrucao"},
        {"hash": "B", "id_emissao": 200, "id_emissao_base": 100, "elo": "contrato",
         "ultima_movimentacao": "2026-07-01 10:00:00"},
        {"hash": "C", "id_emissao": 300, "id_emissao_base": 100, "elo": "contrato",
         "ultima_movimentacao": "2026-07-20 10:00:00"},
    ])
    (c,) = cadeias.carregar(con, hoje=HOJE)
    assert c["ponta"]["hash"] == "C"
    assert c["irmaos_no_elo"] == 1
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_cadeias.py -v`
Expected: FAIL com `AttributeError: module 'cadeias' has no attribute 'carregar'`

- [ ] **Step 3: Escrever a implementação**

Acrescentar `import statistics` no topo de `cadeias.py` e, ao final do arquivo:

```python
def medianas_por_etapa(con, min_amostras=4, retornar_brutos=False):
    """Mediana de dias por (id_assunto, etapa), medida em passagens já encerradas.

    É a referência do que é "normal" naquela etapa. Só conta par entrou/saiu fechado;
    passagem ainda aberta não entra, senão a própria demora que queremos detectar
    contaminaria a referência. Em dias fracionários: medida em dias inteiros, a
    mediana viraria 0, porque a maioria das passagens fecha no mesmo dia.
    """
    duracoes = {}
    for r in con.execute("SELECT hash, id_assunto FROM pa"):
        abertas = {}
        for e in con.execute(
                "SELECT etapa, tipo, data_hora FROM etapa WHERE hash=? ORDER BY seq",
                (r["hash"],)):
            nome = e["etapa"]
            if e["tipo"] == "entrou":
                abertas[nome] = e["data_hora"]
            elif nome in abertas:
                ini, fim = abertas.pop(nome), e["data_hora"]
                try:
                    d0 = datetime.strptime(str(ini).strip()[:19], "%Y-%m-%d %H:%M:%S")
                    d1 = datetime.strptime(str(fim).strip()[:19], "%Y-%m-%d %H:%M:%S")
                except (ValueError, AttributeError):
                    continue
                duracoes.setdefault((r["id_assunto"], nome), []).append(
                    max((d1 - d0).total_seconds() / 86400.0, 0.0))

    por_par = {k: statistics.median(v) for k, v in duracoes.items()
               if len(v) >= min_amostras}
    por_nome = {}
    for (_, nome), v in duracoes.items():
        por_nome.setdefault(nome, []).extend(v)
    por_nome = {k: statistics.median(v) for k, v in por_nome.items()
                if len(v) >= min_amostras}
    if retornar_brutos:
        return por_par, por_nome, duracoes
    return por_par, por_nome


def _entradas_de_etapa(con):
    """(hash, etapa) -> data_hora da última entrada naquela etapa."""
    saida = {}
    for r in con.execute(
            "SELECT hash, etapa, MAX(data_hora) AS dh FROM etapa"
            " WHERE tipo='entrou' GROUP BY hash, etapa"):
        saida[(r["hash"], r["etapa"])] = r["dh"]
    return saida


def carregar(con, janela_ativa=JANELA_ATIVA_PADRAO, hoje=None):
    """Cadeias do banco, já com ponta, estado e atraso.

    É a única função que o painel precisa chamar.
    """
    hoje = hoje or datetime.now()
    por_par, por_nome = medianas_por_etapa(con)
    entradas = _entradas_de_etapa(con)
    ids_no_banco = {r["id_emissao"] for r in con.execute(
        "SELECT id_emissao FROM pa WHERE id_emissao IS NOT NULL")}

    saida = []
    for membros in montar_cadeias(con):
        raiz = membros[0]
        ponta = escolher_ponta(membros)
        # Parcial: a raiz que montamos aponta para um pai que não temos, logo o
        # objeto e a secretaria exibidos vêm do meio da cadeia e podem enganar.
        base_raiz = raiz.get("id_emissao_base")
        parcial = bool(base_raiz) and base_raiz not in ids_no_banco

        if ponta is None:
            saida.append({
                "membros": membros, "raiz": raiz, "ponta": None, "parcial": parcial,
                "estado": "encerrada", "ciclo_compra": False, "dias_sem_mover": None,
                "dias_na_etapa": None, "normal": None, "razao": None,
                "irmaos_no_elo": 0,
            })
            continue

        quieto = dias_desde(ponta.get("ultima_movimentacao"), hoje)
        estado = "ativa" if (quieto is not None and quieto <= janela_ativa) else "dormente"

        etapa = ponta.get("etapa_atual")
        dias_na_etapa = dias_desde(entradas.get((ponta["hash"], etapa)), hoje) if etapa else None
        normal = None
        if etapa:
            normal = por_par.get((ponta.get("id_assunto"), etapa), por_nome.get(etapa))
        razao = (dias_na_etapa / max(normal, 0.5)
                 if dias_na_etapa is not None and normal is not None else None)

        elo_ponta = ponta.get("elo") or ""
        irmaos = sum(1 for p in membros
                     if p is not ponta
                     and (p.get("situacao") or "") != "Finalizado"
                     and (p.get("elo") or "") == elo_ponta)

        saida.append({
            "membros": membros, "raiz": raiz, "ponta": ponta, "parcial": parcial,
            "estado": estado, "ciclo_compra": no_ciclo_de_compra(ponta),
            "dias_sem_mover": quieto, "dias_na_etapa": dias_na_etapa,
            "normal": normal, "razao": razao, "irmaos_no_elo": irmaos,
        })
    return saida
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_cadeias.py -v`
Expected: PASS nos 18 testes

- [ ] **Step 5: Apontar o painel para o módulo**

Em `1doc_painel.py`, apagar a função `medianas_por_etapa` inteira (linhas 76 a 115) e acrescentar no bloco de imports:

```python
import cadeias
from cadeias import medianas_por_etapa
```

- [ ] **Step 6: Verificar que o painel ainda gera**

Run: `python 1doc_painel.py --linhas 16`
Expected: imprime "Painel gerado" sem traceback

- [ ] **Step 7: Commit**

```bash
git add cadeias.py tests/test_cadeias.py 1doc_painel.py
git commit -m "feat: carrega cadeias classificadas e move medianas para o dominio"
```

---

### Task 4: Tela 1 por contratação, paginada

**Files:**
- Modify: `1doc_painel.py` (remover `travados` e `setores_travados`; nova função `linhas_contratacao`; reescrever a tela 1 em `render`)

**Interfaces:**
- Consumes: `cadeias.carregar(con, janela_ativa, hoje)` da Task 3
- Produces: `paginas_contratacao(lista_cadeias, por_pagina) -> list[list[dict]]`, cada dict com `objeto`, `demandante`, `onde`, `pa`, `dias`, `normal`, `quieto`, `razao`, `parcial`, `irmaos`

- [ ] **Step 1: Escrever o teste que falha**

Criar `tests/test_paginacao.py`:

```python
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import importlib.util

spec = importlib.util.spec_from_file_location(
    "painel", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "1doc_painel.py"))
painel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(painel)


def cadeia_falsa(hash_, razao, dias, quieto=1, ciclo=True, estado="ativa"):
    return {
        "raiz": {"objeto": f"objeto {hash_}", "origem_setor": "PMM-SEC - Secretaria X"},
        "ponta": {"hash": hash_, "num": 1, "ano": 2026, "elo": "licitacao",
                  "assunto_nome": "Pregão Eletrônico", "etapa_atual": "Publicação"},
        "parcial": False, "estado": estado, "ciclo_compra": ciclo,
        "dias_sem_mover": quieto, "dias_na_etapa": dias, "normal": 2.0,
        "razao": razao, "irmaos_no_elo": 0,
    }


def test_so_entram_cadeias_ativas_do_ciclo_de_compra():
    entrada = [
        cadeia_falsa("A", 10.0, 30),
        cadeia_falsa("B", 10.0, 30, estado="dormente"),
        cadeia_falsa("C", 10.0, 30, ciclo=False),
    ]
    paginas = painel.paginas_contratacao(entrada, 16)
    assert [l["pa"] for p in paginas for l in p] == ["1/2026"]


def test_ordena_por_faixa_e_depois_por_dias():
    entrada = [
        cadeia_falsa("A", 2.0, 500),    # faixa 1,5-3
        cadeia_falsa("B", 10.0, 10),    # faixa 6+
        cadeia_falsa("C", 10.0, 40),    # faixa 6+, mais dias
    ]
    (pagina,) = painel.paginas_contratacao(entrada, 16)
    assert [l["dias"] for l in pagina] == [40, 10, 500]


def test_sem_referencia_vai_para_o_fim():
    sem_ref = cadeia_falsa("S", None, None)
    sem_ref["normal"] = None
    entrada = [sem_ref, cadeia_falsa("A", 2.0, 5)]
    (pagina,) = painel.paginas_contratacao(entrada, 16)
    assert pagina[-1]["razao"] is None


def test_quebra_em_paginas_do_tamanho_pedido():
    entrada = [cadeia_falsa(str(i), 10.0, 100 - i) for i in range(35)]
    paginas = painel.paginas_contratacao(entrada, 16)
    assert [len(p) for p in paginas] == [16, 16, 3]


def test_lista_vazia_devolve_uma_pagina_vazia():
    assert painel.paginas_contratacao([], 16) == [[]]
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_paginacao.py -v`
Expected: FAIL com `AttributeError: module 'painel' has no attribute 'paginas_contratacao'`

- [ ] **Step 3: Escrever a implementação**

Em `1doc_painel.py`, apagar as funções `travados` (linhas 118-184) e `setores_travados` (254-271), e acrescentar:

```python
def paginas_contratacao(lista, por_pagina):
    """Linhas da tela 1, ordenadas e quebradas em páginas.

    Só entram cadeias ativas do ciclo de compra. Ordena pela faixa de atraso e,
    dentro dela, por dias parado: ordenar pela razão crua deixaria a coluna de dias
    visualmente fora de ordem, o que a 4 metros lê como tabela quebrada. Quem não
    tem mediana de referência não tem faixa e vai para o fim.
    """
    ordem_faixa = {tok: i for i, (_, _, tok, _) in enumerate(reversed(FAIXAS))}
    alvo = [c for c in lista if c["estado"] == "ativa" and c["ciclo_compra"]]

    def chave(c):
        if c["razao"] is None:
            return (99, 0)
        return (ordem_faixa[faixa(c["razao"])], -(c["dias_na_etapa"] or 0))

    alvo.sort(key=chave)

    linhas = []
    for c in alvo:
        p = c["ponta"]
        elo = (p.get("elo") or "").capitalize() or "?"
        etapa = p.get("etapa_atual") or "sem etapa registrada"
        linhas.append({
            "objeto": c["raiz"].get("objeto") or "",
            "demandante": setor_curto(c["raiz"].get("origem_setor")),
            "onde": f"{elo} · {etapa}",
            "pa": f"{p.get('num')}/{p.get('ano')}",
            "dias": c["dias_na_etapa"],
            "normal": c["normal"],
            "quieto": c["dias_sem_mover"],
            "razao": c["razao"],
            "parcial": c["parcial"],
            "irmaos": c["irmaos_no_elo"],
        })

    if not linhas:
        return [[]]
    return [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_paginacao.py -v`
Expected: PASS nos 5 testes

- [ ] **Step 5: Renderizar as páginas como telas**

Em `render`, substituir o bloco da tela 1 (linhas 472-524) por um laço que gera uma `<section class="tela">` por página:

```python
    telas_html = []
    paginas = dados["paginas"]
    for i, pagina in enumerate(paginas, 1):
        linhas = []
        for r in pagina:
            cor = f"var(--{faixa(r['razao'])})" if r["razao"] is not None else "var(--age-0)"
            selos = ""
            if r["parcial"]:
                selos += '<span class="mais" title="raiz fora do periodo coletado">parcial</span>'
            if r["irmaos"]:
                selos += f'<span class="mais">+{r["irmaos"]} no mesmo nível</span>'
            dias = f'{r["dias"]}<span class="u">d</span>' if r["dias"] is not None else "—"
            normal = dur(r["normal"]) if r["normal"] is not None else "—"
            quieto = f'{r["quieto"]}<span class="u">d</span>' if r["quieto"] is not None else "—"
            linhas.append(f"""<tr>
        <td class="objeto">{e(corta(r['objeto'], 46))}{selos}</td>
        <td class="setor">{e(r['demandante'])}</td>
        <td class="etapa" style="--cor:{cor}">{e(corta(r['onde'], 40))}</td>
        <td class="pa">{e(r['pa'])}</td>
        <td class="dias" style="--cor:{cor}">{dias}</td>
        <td class="normal">{normal}</td>
        <td class="normal">{quieto}</td>
      </tr>""")

        telas_html.append(f"""<section class="tela" data-nome="Compras em andamento">
      <header class="topo">
        <h1 class="titulo">Compras em andamento
          <span>· {dados['n_ativas']} contratações no ciclo de compra</span></h1>
        <div class="meta">
          <div>página<br><b>{i} de {len(paginas)}</b></div>
          <div>coleta<br><b>{e(coleta)}</b></div>
          <div>agora<br><b id="relogio">--:--</b></div>
        </div>
      </header>
      <div class="corpo">
        <table>
          <colgroup><col class="c-obj"><col class="c-set"><col class="c-eta">
            <col class="c-pa"><col class="c-dia"><col class="c-nor"><col class="c-nor"></colgroup>
          <thead><tr>
            <th>Contratação</th><th>Demandante</th><th>Onde está</th><th>PA atual</th>
            <th class="num">Parado há</th><th class="num">Normal</th><th class="num">Mexeu há</th>
          </tr></thead>
          <tbody>{''.join(linhas)}</tbody>
        </table>
      </div>
    </section>""")
```

O `id="relogio"` passa a existir em várias páginas, e `getElementById` só acha o primeiro: as demais páginas mostrariam `--:--` para sempre. Trocar a classe e o seletor. No HTML acima, usar `class="relogio"` em vez de `id="relogio"`, e no bloco `JS` substituir:

```javascript
  var rel=document.getElementById('relogio');
  function tic(){
    var d=new Date();
    rel.textContent=String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');
  }
  tic(); setInterval(tic,20000);
```

por:

```javascript
  var rels=document.querySelectorAll('.relogio');
  function tic(){
    var d=new Date();
    var t=String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');
    for(var k=0;k<rels.length;k++){ rels[k].textContent=t; }
  }
  tic(); setInterval(tic,20000);
```

Ajustar as larguras das colunas no CSS:

```css
col.c-obj{width:30%} col.c-set{width:14%} col.c-eta{width:23%}
col.c-pa{width:11%} col.c-dia{width:8%} col.c-nor{width:7%}
```

- [ ] **Step 6: Gerar e conferir no navegador**

Run: `python 1doc_painel.py --linhas 16`
Expected: imprime o número de páginas geradas

Abrir `painel.html` e conferir: a página 1 mostra as contratações mais atrasadas, a coluna "Parado há" desce monotonicamente dentro de cada cor, e nenhuma linha passa do rodapé.

- [ ] **Step 7: Commit**

```bash
git add 1doc_painel.py tests/test_paginacao.py
git commit -m "feat: tela 1 por contratacao, paginada e so com cadeias ativas"
```

---

### Task 5: Tela 2 com o bloco de dormentes

**Files:**
- Modify: `1doc_painel.py` (nova função `resumo_dormentes`; substituir o bloco de setores na tela 2)

**Interfaces:**
- Consumes: `cadeias.carregar` da Task 3
- Produces: `resumo_dormentes(lista_cadeias, limite=5) -> dict` com `total` e `piores` (lista de dicts com `objeto`, `setor`, `quieto`)

- [ ] **Step 1: Escrever o teste que falha**

Acrescentar em `tests/test_paginacao.py`:

```python
def test_resumo_dormentes_conta_so_o_ciclo_de_compra_parado():
    entrada = [
        cadeia_falsa("A", 10.0, 30, quieto=200, estado="dormente"),
        cadeia_falsa("B", 10.0, 30, quieto=400, estado="dormente"),
        cadeia_falsa("C", 10.0, 30, quieto=500, estado="dormente", ciclo=False),
        cadeia_falsa("D", 10.0, 30, quieto=2),
    ]
    r = painel.resumo_dormentes(entrada, limite=5)
    assert r["total"] == 2
    assert [p["quieto"] for p in r["piores"]] == [400, 200]


def test_resumo_dormentes_respeita_o_limite():
    entrada = [cadeia_falsa(str(i), 10.0, 30, quieto=100 + i, estado="dormente")
               for i in range(9)]
    assert len(painel.resumo_dormentes(entrada, limite=5)["piores"]) == 5


def test_resumo_dormentes_sem_nenhuma_dormente():
    r = painel.resumo_dormentes([cadeia_falsa("A", 10.0, 30)], limite=5)
    assert r["total"] == 0
    assert r["piores"] == []
```

- [ ] **Step 2: Rodar e verificar que falha**

Run: `python -m pytest tests/test_paginacao.py -v`
Expected: FAIL com `AttributeError: module 'painel' has no attribute 'resumo_dormentes'`

- [ ] **Step 3: Escrever a implementação**

```python
def resumo_dormentes(lista, limite=5):
    """Compras do ciclo que pararam de andar.

    Saem da lista principal porque não são trâmite atual, mas continuam no painel:
    são compras que travaram sem ninguém perceber, e esconder zeraria a chance de
    alguém retomar.
    """
    dorm = [c for c in lista if c["estado"] == "dormente" and c["ciclo_compra"]]
    dorm.sort(key=lambda c: -(c["dias_sem_mover"] or 0))
    return {
        "total": len(dorm),
        "piores": [{
            "objeto": c["raiz"].get("objeto") or "",
            "setor": setor_curto((c["ponta"] or {}).get("destino_setor")),
            "quieto": c["dias_sem_mover"],
        } for c in dorm[:limite]],
    }
```

- [ ] **Step 4: Rodar e verificar que passa**

Run: `python -m pytest tests/test_paginacao.py -v`
Expected: PASS nos 8 testes

- [ ] **Step 5: Trocar o bloco de setores pelo de dormentes na tela 2**

Substituir a construção de `b_setores` por:

```python
    dorm = dados["dormentes"]
    if dorm["total"]:
        b_dorm = "".join(f"""<div class="barra" style="--cor:var(--age-3)">
            <span class="rot">{e(corta(d['objeto'], 40))}</span>
            <span class="val">{d['quieto']}<span class="u">d</span></span>
            <span class="trilho"><span class="preenche" style="width:{100 * d['quieto'] / max(dorm['piores'][0]['quieto'], 1):.0f}%"></span></span>
          </div>""" for d in dorm["piores"])
    else:
        b_dorm = '<p class="nota">Nenhuma compra parada há mais de 3 meses.</p>'
```

e o bloco correspondente no HTML da tela 2:

```python
        <div class="bloco">
          <h2>Paradas há mais de {dados['janela_ativa']} dias
            <em>({dorm['total']} compras)</em></h2>
          <div class="barras">{b_dorm}</div>
          <p class="nota">Saíram da lista principal por não terem movimentação recente.
             As cinco mais antigas estão acima.</p>
        </div>
```

- [ ] **Step 6: Trocar a distribuição por PA pela distribuição por cadeia**

O bloco "Onde estão os processos" hoje chama `por_fase(con)`, que conta PAs. A spec pede a distribuição das cadeias ativas. Acrescentar:

```python
def etapas_das_ativas(lista, limite=8):
    """Onde as contratações ativas do ciclo estão empilhando, por etapa da ponta."""
    contagem = {}
    for c in lista:
        if c["estado"] != "ativa" or not c["ciclo_compra"]:
            continue
        p = c["ponta"]
        elo = (p.get("elo") or "").capitalize() or "?"
        etapa = p.get("etapa_atual") or "sem etapa registrada"
        contagem[f"{elo} · {etapa}"] = contagem.get(f"{elo} · {etapa}", 0) + 1
    ordenado = sorted(contagem.items(), key=lambda kv: -kv[1])[:limite]
    return [{"rotulo": k, "n": n} for k, n in ordenado]
```

e trocar, na tela 2, a construção de `b_fases` para consumir `dados["etapas_ativas"]` em vez de `dados["por_fase"]`, mantendo o mesmo formato de barra:

```python
    fases = dados["etapas_ativas"]
    max_fase = max((f["n"] for f in fases), default=1)
    b_fases = "".join(f"""<div class="barra" style="--cor:var(--age-0)">
        <span class="rot">{e(corta(f['rotulo'], 38))}</span><span class="val">{f['n']}</span>
        <span class="trilho"><span class="preenche" style="width:{100 * f['n'] / max_fase:.0f}%"></span></span>
      </div>""" for f in fases)
```

O título do bloco passa a ser `Onde as compras ativas estão` e a nota, `Contratações em andamento, pela etapa da ponta da cadeia.`

As funções `por_fase` e `fila_por_etapa` deixam de ser chamadas: apagar as duas de `1doc_painel.py`.

- [ ] **Step 7: Ligar tudo em `main`**

Substituir a montagem de `dados` em `main` por:

```python
    lista = cadeias.carregar(con, janela_ativa=a.janela_ativa)
    paginas = paginas_contratacao(lista, a.linhas)
    ativas = [c for c in lista if c["estado"] == "ativa" and c["ciclo_compra"]]
    dados = {
        "paginas": paginas,
        "n_ativas": len(ativas),
        "dormentes": resumo_dormentes(lista),
        "janela_ativa": a.janela_ativa,
        "parciais": sum(1 for c in ativas if c["parcial"]),
        "etapas_ativas": etapas_das_ativas(lista),
        "etapas_lentas": etapas_lentas(con, limite=6),
        "cobertura": cobertura(con),
    }
```

`parciais` vai para o cabeçalho da tela 1, senão a ressalva da spec não chega à tela. No bloco `<div class="meta">` de cada página, entre `página` e `coleta`:

```python
          <div>cadeias parciais<br><b>{dados['parciais']}</b></div>
```

e acrescentar o argumento:

```python
    p.add_argument("--janela-ativa", type=int, default=cadeias.JANELA_ATIVA_PADRAO,
                   dest="janela_ativa",
                   help="dias sem movimentação para considerar a compra dormente")
```

O intervalo de rotação passa a ser por página: `p.add_argument("--intervalo", type=int, default=12)`.

- [ ] **Step 8: Gerar e conferir**

Run: `python 1doc_painel.py --linhas 16 && python -m pytest tests/ -v`
Expected: painel gerado, todos os testes passam

Abrir `painel.html`: a tela 2 mostra o contador de dormentes com as 5 piores, e a rotação passa por todas as páginas antes de chegar nela.

- [ ] **Step 9: Commit**

```bash
git add 1doc_painel.py tests/test_paginacao.py
git commit -m "feat: bloco de compras dormentes e distribuicao por cadeia"
```

---

### Task 6: Coletor usa o módulo de cadeias

**Files:**
- Modify: `1doc_cadeia_licitacao.py:369-390` (remover `montar_cadeia`), `393` (`imprimir_cadeia` passa a usar `cadeias`)

**Interfaces:**
- Consumes: `cadeias.montar_cadeias(con)` da Task 1
- Produces: nenhum símbolo novo; elimina a duplicação da lógica de encadeamento

- [ ] **Step 1: Registrar o comportamento atual antes de mexer**

Run: `python 1doc_cadeia_licitacao.py cadeia --pa 6324/2026 > /tmp/cadeia_antes.txt; head -8 /tmp/cadeia_antes.txt`
Expected: a cadeia de 3 PAs do Pregão de oxigênio medicinal

- [ ] **Step 2: Trocar a implementação**

Apagar `montar_cadeia` e, em `imprimir_cadeia`, trocar a chamada por:

```python
import cadeias as dominio_cadeias

...

def imprimir_cadeia(con, texto):
    pa = buscar_pa(con, texto)
    if not pa:
        print(f"PA {texto} não está no banco. Rode `ingerir` cobrindo a data dele.")
        return
    todas = dominio_cadeias.montar_cadeias(con)
    cadeia = next((c for c in todas
                   if any(p["hash"] == pa["hash"] for p in c)), [dict(pa)])
```

O resto de `imprimir_cadeia` continua igual: já itera sobre a lista de PAs.

- [ ] **Step 3: Conferir que a saída não mudou**

Run: `python 1doc_cadeia_licitacao.py cadeia --pa 6324/2026 > /tmp/cadeia_depois.txt; diff /tmp/cadeia_antes.txt /tmp/cadeia_depois.txt && echo "identico"`
Expected: `identico`

- [ ] **Step 4: Conferir uma cadeia de 4 níveis**

Run: `python 1doc_cadeia_licitacao.py cadeia --pa 3997/2026 | head -30`
Expected: as 4 etapas do credenciamento (instrução, licitação, termo, contrato)

- [ ] **Step 5: Commit**

```bash
git add 1doc_cadeia_licitacao.py
git commit -m "refactor: coletor usa o modulo de cadeias, sem duplicar encadeamento"
```

---

### Task 7: Teste de fumaça e documentação

**Files:**
- Create: `tests/test_painel_fumaca.py`
- Modify: `PRODUCT.md`

**Interfaces:**
- Consumes: tudo das tasks anteriores
- Produces: nenhum símbolo; garante que o HTML gerado tem as invariantes de tela

- [ ] **Step 1: Escrever o teste de fumaça**

```python
import os
import re
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def gerar(tmp_path):
    saida = tmp_path / "painel.html"
    r = subprocess.run(
        [sys.executable, "1doc_painel.py", "--saida", str(saida), "--linhas", "16"],
        cwd=RAIZ, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return saida.read_text(encoding="utf-8")


def test_painel_e_autocontido(tmp_path):
    html = gerar(tmp_path)
    externos = [u for u in re.findall(r'(?:src|href)="(https?://[^"]+)"', html)]
    assert externos == []


def test_painel_tem_a_tela_de_compras_e_a_de_fluxo(tmp_path):
    html = gerar(tmp_path)
    assert 'data-nome="Compras em andamento"' in html
    assert 'data-nome="Visão do fluxo"' in html


def test_nenhuma_pagina_passa_do_limite_de_linhas(tmp_path):
    html = gerar(tmp_path)
    for corpo in re.findall(r"<tbody>(.*?)</tbody>", html, re.S):
        assert corpo.count("<tr>") <= 16


def test_respeita_movimento_reduzido(tmp_path):
    assert "prefers-reduced-motion" in gerar(tmp_path)
```

- [ ] **Step 2: Rodar**

Run: `python -m pytest tests/test_painel_fumaca.py -v`
Expected: PASS nos 4 testes

- [ ] **Step 3: Conferir as quatro resoluções no navegador**

Abrir `painel.html` e, em 1366×768, 1920×1080, 2560×1440 e 3840×2160, confirmar que nenhuma página tem linha passando do rodapé e que não há rolagem. Foi assim que os defeitos de escala apareceram da última vez.

- [ ] **Step 4: Atualizar o PRODUCT.md**

Na seção "Contexto de uso", substituir a linha da rotação por:

```markdown
- **Rotação automática** entre as páginas de compras em andamento (12s cada) e a
  tela do fluxo (25s), com indicador de página para quem chega no meio.
```

Na seção "Job principal", substituir o parágrafo que começa em "O painel é ordenado por tempo parado" por:

```markdown
O painel mostra uma linha por contratação, não por processo, e só as que tiveram
movimentação nos últimos 90 dias. A ordenação é pela faixa de atraso em relação
ao tempo normal da etapa e, dentro da faixa, pelos dias parados. As compras que
pararam de andar saem da lista e viram um contador na tela do fluxo.
```

Acrescentar ao final da seção "Princípios":

```markdown
5. **A unidade é a contratação, não o processo.** Um PA de instrução que já gerou
   o PA de licitação não está travado: passou o bastão. Medido em 2026-07-28, 61%
   dos processos parados há mais de 180 dias estavam nessa condição. O painel
   segue a cadeia até a ponta viva e mostra uma linha por compra.
```

- [ ] **Step 5: Rodar a suíte inteira**

Run: `python -m pytest tests/ -v`
Expected: PASS em todos

- [ ] **Step 6: Commit**

```bash
git add tests/test_painel_fumaca.py PRODUCT.md
git commit -m "test: fumaca do painel gerado e atualiza o PRODUCT.md"
```

---

## Verificação final

- [ ] `python -m pytest tests/ -v` passa inteiro
- [ ] `python 1doc_painel.py --linhas 16` gera sem traceback
- [ ] `python 1doc_painel.py --janela-ativa 30 --linhas 16` gera menos páginas que o padrão
- [ ] `python 1doc_cadeia_licitacao.py cadeia --pa 3997/2026` mostra os 4 níveis
- [ ] `python 1doc_cadeia_licitacao.py reguas | head -20` continua funcionando
- [ ] Nenhum PA de contrato em Execução aparece na tela 1
- [ ] O contador de dormentes bate com `resumo_dormentes(...)["total"]`
- [ ] `grep -n "def travados\|def setores_travados\|def por_fase\|def fila_por_etapa\|def medianas_por_etapa" 1doc_painel.py` não devolve nada (as cinco saíram)
- [ ] O relógio marca a hora em todas as páginas, não só na primeira
