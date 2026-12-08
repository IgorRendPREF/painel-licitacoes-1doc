# Entrada por tramitação — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fazer o painel considerar vivo só o processo que tramitou de verdade entre setores, repartir o ciclo de compra em três listas por tempo sem tramitar, e dar ao usuário um filtro de ano do PA inicial.

**Architecture:** A coleta passa a derivar `ultima_tramitacao` das movimentações que já busca (nenhuma chamada extra ao 1Doc). `cadeias.carregar` troca a fonte de `dias_sem_mover` para essa coluna, e com isso o corte ativa/dormente deixa de contar arquivamento de caixa. `consulta.py` reparte o ciclo em três faixas de tempo sem tramitar; a rota e a tela ganham a terceira lista, o filtro de ano e o rótulo honesto na coluna.

**Tech Stack:** Python 3.12, SQLite (WAL), FastAPI + Pydantic v2, pytest, React 18 + TypeScript + Vite.

**Spec:** `docs/superpowers/specs/2026-08-17-entrada-por-tramitacao-design.md`

## Global Constraints

- **Fronteiras exatas, em dias inteiros sem tramitar:** `0 ≤ d ≤ 90` → Em andamento; `90 < d ≤ 180` → Esquecidas; `d > 180` → A conferir.
- **Esquecidas e A conferir só aceitam `elo` em `("instrucao", "licitacao")`** (a constante `consulta.ELOS_DO_FUNIL`). Contrato nunca entra nas duas.
- **Em andamento mantém o corte de etapa de 2026-08-17:** entra se tem `etapa_atual` **ou** se o elo está no funil. Esse predicado é somado ao corte de tramitação, não substituído por ele.
- **`sem_rastreio` continua definido por complemento**, nunca por um quarto predicado independente: `no_ciclo - em_andamento - esquecidas - a_conferir`.
- **`resumo` conta o universo inteiro**, não a lista filtrada nem a aba aberta.
- **O valor inicial do filtro de ano mora na tela, não na API.** A rota filtra pelo `ano` que receber e não filtra quando não recebe.
- **Datas do banco lêem-se por `cadeias.quando` / `cadeias.dias_desde`**, nunca com `strptime` solto.
- Comentários e docstrings em português, como o resto do repositório. Comentário explica *por quê*, não *o quê*.
- Rodar a suíte inteira antes de cada commit: `python -m pytest -q` (164 testes hoje, ~70s).

---

### Task 1: `ultima_tramitacao` na coleta

Deriva, grava e migra a coluna. O resto do sistema ainda não a usa ao fim desta tarefa — ela só passa a existir e a ser preenchida.

**Files:**
- Modify: `1doc_cadeia_licitacao.py` (função nova perto de `extrair_etapas`; `DDL`; `conectar`; `gravar_pa`)
- Test: `tests/test_tramitacao.py` (criar)

**Interfaces:**
- Consumes: nada.
- Produces: `ultima_tramitacao(movs) -> str | None` em `1doc_cadeia_licitacao`, e a coluna `pa.ultima_tramitacao TEXT`.

- [ ] **Step 1: Write the failing test**

Criar `tests/test_tramitacao.py`. O módulo do coletor começa com dígito, então `import` normal não funciona — `importlib.import_module` funciona e é o caminho usado aqui.

```python
# -*- coding: utf-8 -*-
"""Extração da última tramitação real a partir das movimentações do 1Doc."""
import importlib

col = importlib.import_module("1doc_cadeia_licitacao")


def mov(data_hora, destino=None, evento=None, arquivamento=None):
    return {"data_hora_gmt": data_hora, "destino_setor": destino,
            "evento": evento, "arquivamento": arquivamento}


def test_ultima_tramitacao_ignora_arquivamento_de_caixa():
    # Caso real do PA 4163/2024: última tramitação em 2024, e um arquivamento
    # de 2026 que fazia o painel lê-lo como "mexeu há 33 dias".
    movs = [
        mov("2024-08-22 10:00:00", destino="PMM-SADM-DGA-SCL-SC - Setor de Compras"),
        mov("2024-12-20 16:28:56", evento="Arquivado", arquivamento="1"),
        mov("2026-07-14 14:36:09", evento="Arquivado", arquivamento="1"),
    ]
    assert col.ultima_tramitacao(movs) == "2024-08-22 10:00:00"


def test_ultima_tramitacao_pega_a_mais_recente():
    movs = [
        mov("2026-08-12 09:00:00", destino="Secretaria de Assistência Social"),
        mov("2026-08-14 11:00:00", destino="CREAS (Coordenação)"),
    ]
    assert col.ultima_tramitacao(movs) == "2026-08-14 11:00:00"


def test_ultima_tramitacao_sem_tramitacao_nenhuma():
    # PA 13340/2026: criado e arquivado pela origem no mesmo minuto.
    movs = [mov("2026-08-10 15:01:36", evento="Arquivado", arquivamento="1")]
    assert col.ultima_tramitacao(movs) is None


def test_ultima_tramitacao_lista_vazia():
    assert col.ultima_tramitacao([]) is None


def test_ultima_tramitacao_cai_para_data_e_hora_sem_gmt():
    # O 1Doc já entregou evento sem `data_hora_gmt`; não pode devolver None
    # nem quebrar quando os campos soltos existem.
    movs = [{"data": "2026-05-04", "hora": "08:30:00",
             "destino_setor": "Setor de Compras", "data_hora_gmt": None}]
    assert col.ultima_tramitacao(movs) == "2026-05-04 08:30:00"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_tramitacao.py -v`
Expected: FAIL com `AttributeError: module '1doc_cadeia_licitacao' has no attribute 'ultima_tramitacao'`

- [ ] **Step 3: Write minimal implementation**

Em `1doc_cadeia_licitacao.py`, logo depois de `extrair_etapas`:

```python
def ultima_tramitacao(movs):
    """Data do último evento que passou o processo de um setor para outro.

    Arquivar, no 1Doc, é ação da caixa de cada setor, não do processo: o evento
    "Arquivado" vem com `destino_setor` nulo e `arquivamento` preenchido, e o
    processo segue aberto no destino. Contar arquivamento como movimento faz
    processo morto parecer vivo — o PA 4163/2024 teve a última tramitação em
    2024-08-22 e aparecia no topo da tela como "mexeu há 33 dias", por causa de
    um arquivamento de 2026-07-14 feito pela Diretoria de Engenharia.

    `movs` chega ordenada por `data_hora_gmt` (ver `movimentacoes`), então a
    última tramitação é a última da lista que tem destino.
    """
    for m in reversed(movs):
        if (m.get("destino_setor") or "").strip():
            return (m.get("data_hora_gmt")
                    or f"{m.get('data', '')} {m.get('hora', '')}".strip())
    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_tramitacao.py -v`
Expected: PASS (5 testes)

- [ ] **Step 5: Adicionar a coluna ao schema e à migração**

Em `1doc_cadeia_licitacao.py`, no `DDL`, dentro do `CREATE TABLE IF NOT EXISTS pa`:

```python
    etapa_atual TEXT, ultima_movimentacao TEXT, ultima_tramitacao TEXT,
```

`CREATE TABLE IF NOT EXISTS` não altera tabela existente, então banco já criado precisa de `ALTER`. Em `conectar()`, depois de `con.executescript(DDL)`:

```python
    # `CREATE TABLE IF NOT EXISTS` não acrescenta coluna em tabela que já
    # existe: sem este ALTER, um cadeias.db anterior a 2026-08-17 continuaria
    # sem `ultima_tramitacao` e a coleta gravaria num campo inexistente.
    if "ultima_tramitacao" not in {r[1] for r in con.execute("PRAGMA table_info(pa)")}:
        con.execute("ALTER TABLE pa ADD COLUMN ultima_tramitacao TEXT")
```

- [ ] **Step 6: Gravar a coluna em `gravar_pa`**

Em `gravar_pa`, depois de `movs = movimentacoes(despachos)`:

```python
    # `or it.get("data")`: PA que nunca tramitou não pode gravar nulo, senão
    # nulo passaria a significar duas coisas incompatíveis — "nunca tramitou" e
    # "linha ainda não recoletada" — e o fallback de `cadeias.carregar` não teria
    # como escolher entre elas. Com a data de criação, nulo quer dizer só "ainda
    # não recoletada". Ver spec 2026-08-17, Decisão 2.
    tramitou_em = ultima_tramitacao(movs) or it.get("data")
```

No `INSERT`, acrescentar a coluna, o placeholder e o `DO UPDATE SET`:

```python
        INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,
                        assunto_nome, elo, objeto, data, origem_setor, destino_setor,
                        situacao, total_despachos, etapa_atual, ultima_movimentacao,
                        ultima_tramitacao, coletado_em)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))
        ON CONFLICT(hash) DO UPDATE SET
            id_emissao_base=excluded.id_emissao_base, situacao=excluded.situacao,
            destino_setor=excluded.destino_setor, total_despachos=excluded.total_despachos,
            etapa_atual=excluded.etapa_atual, ultima_movimentacao=excluded.ultima_movimentacao,
            ultima_tramitacao=excluded.ultima_tramitacao,
            coletado_em=excluded.coletado_em
```

E na tupla de valores, entre `it.get("data_hora_ultima_movimentacao_gmt")` e o fim:

```python
        atual, it.get("data_hora_ultima_movimentacao_gmt"), tramitou_em,
```

- [ ] **Step 7: Verificar a migração num banco de verdade**

Run:
```bash
python -c "import importlib; c=importlib.import_module('1doc_cadeia_licitacao'); con=c.conectar(); print([r[1] for r in con.execute('PRAGMA table_info(pa)')])"
```
Expected: a lista termina com `'ultima_tramitacao'`, e o comando não levanta erro ao rodar duas vezes seguidas.

- [ ] **Step 8: Rodar a suíte inteira**

Run: `python -m pytest -q`
Expected: PASS, sem regressão (164 + 5 novos).

- [ ] **Step 9: Commit**

```bash
git add 1doc_cadeia_licitacao.py tests/test_tramitacao.py
git commit -m "feat: coleta grava ultima_tramitacao, ignorando arquivamento de caixa"
```

---

### Task 2: `cadeias.carregar` passa a medir vida por tramitação

**Files:**
- Modify: `cadeias.py:209` (a linha que calcula `quieto`)
- Test: `tests/test_cadeias.py`

**Interfaces:**
- Consumes: coluna `pa.ultima_tramitacao` (Task 1).
- Produces: `cadeia["dias_sem_mover"]` medido em dias desde a última tramitação. Nenhuma chave nova no dicionário de cadeia; o significado do valor é que muda.

- [ ] **Step 1: Ensinar a coluna nova ao helper de teste**

`tests/test_cadeias.py` monta o banco com o helper `banco(pas, etapas)`, que tem
schema e defaults próprios. Sem tocar nele, todo teste novo escreveria numa
coluna inexistente.

Em `DDL_TESTE`, na tabela `pa`:

```python
    ultima_movimentacao TEXT, ultima_tramitacao TEXT, coletado_em TEXT
```

E em `banco()`, no dicionário `campos`, logo depois de `ultima_movimentacao`:

```python
            "ultima_tramitacao": p.get("ultima_tramitacao"),
```

O default é `None` de propósito: os testes que já existem não falam de
tramitação e devem continuar exercitando o fallback.

- [ ] **Step 2: Write the failing test**

Acrescentar a `tests/test_cadeias.py`:

```python
def test_estado_usa_tramitacao_e_nao_arquivamento():
    # PA 4163/2024: tramitou pela última vez em 2024, e um arquivamento de
    # 2026-07-14 o mantinha "ativo" no topo da lista operacional.
    con = banco([{"hash": "A", "id_emissao": 1, "num": 4163, "ano": 2024,
                  "elo": "instrucao", "etapa_atual": "Revisão / Correção",
                  "ultima_movimentacao": "2026-07-14 14:36:09",
                  "ultima_tramitacao": "2024-08-22 10:00:00"}])
    # Meio-dia, como o `HOJE` que o arquivo já usa: `dias_desde` conta dias
    # inteiros, e à meia-noite estes dois casos dariam 724 e 6.
    c = cadeias.carregar(con, hoje=datetime(2026, 8, 17, 12, 0, 0))[0]
    assert c["estado"] == "dormente"
    assert c["dias_sem_mover"] == 725


def test_estado_cai_para_movimentacao_quando_a_coluna_esta_vazia():
    # Entre subir o código e rodar a primeira coleta a coluna está nula em
    # todas as linhas: o comportamento tem que ser o de antes, não "tudo
    # dormente de uma vez".
    con = banco([{"hash": "A", "id_emissao": 1, "num": 1, "ano": 2026,
                  "elo": "instrucao", "etapa_atual": "Revisão/Correção",
                  "ultima_movimentacao": "2026-08-10 09:00:00",
                  "ultima_tramitacao": None}])
    # Meio-dia, como o `HOJE` que o arquivo já usa: `dias_desde` conta dias
    # inteiros, e à meia-noite estes dois casos dariam 724 e 6.
    c = cadeias.carregar(con, hoje=datetime(2026, 8, 17, 12, 0, 0))[0]
    assert c["estado"] == "ativa"
    assert c["dias_sem_mover"] == 7


def test_fronteira_de_90_dias_separa_ativa_de_dormente():
    # A janela de 90 dias mora aqui, não em consulta.py: é `janela_ativa` que
    # decide, e é este o único arquivo onde o valor pode ser exercitado de
    # verdade (em consulta o estado já chega pronto pela fixture).
    def com(tramitou_em):
        con = banco([{"hash": "A", "id_emissao": 1, "num": 1, "ano": 2026,
                      "elo": "instrucao", "etapa_atual": "Revisão/Correção",
                      "ultima_tramitacao": tramitou_em}])
        return cadeias.carregar(con, hoje=datetime(2026, 8, 17, 12, 0, 0))[0]

    assert com("2026-05-19 12:00:00")["dias_sem_mover"] == 90
    assert com("2026-05-19 12:00:00")["estado"] == "ativa"
    assert com("2026-05-18 12:00:00")["dias_sem_mover"] == 91
    assert com("2026-05-18 12:00:00")["estado"] == "dormente"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python -m pytest tests/test_cadeias.py -k tramitacao -v`
Expected: FAIL — o primeiro teste dá `estado == "ativa"` (lê `ultima_movimentacao` de 2026).

- [ ] **Step 4: Write minimal implementation**

Em `cadeias.py`, trocar a linha 209:

```python
        # A tramitação (evento com destino de setor) é o único sinal de vida
        # confiável: `ultima_movimentacao` inclui arquivamento de caixa, e
        # arquivar no 1Doc é ação do setor, não do processo — em 2026-08-17,
        # 25 das 116 linhas da lista operacional estavam ali por causa disso.
        # O `or` cobre o banco ainda não recoletado, em que a coluna é nula:
        # PA que nunca tramitou já grava a data de criação (ver `gravar_pa`),
        # então nulo significa só "linha velha". Ver spec 2026-08-17.
        quieto = dias_desde(ponta.get("ultima_tramitacao")
                            or ponta.get("ultima_movimentacao"), hoje)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python -m pytest tests/test_cadeias.py -v`
Expected: PASS

- [ ] **Step 6: Rodar a suíte inteira**

Run: `python -m pytest -q`
Expected: PASS. Se algum teste de `test_consulta.py` quebrar, é fixture que grava só `ultima_movimentacao` — acrescentar `ultima_tramitacao` à fixture, não afrouxar o código.

- [ ] **Step 7: Commit**

```bash
git add cadeias.py tests/test_cadeias.py
git commit -m "fix: estado da cadeia mede vida por tramitacao, nao por arquivamento"
```

---

### Task 3: As três listas em `consulta.py`

**Files:**
- Modify: `consulta.py` (constantes novas; `esquecidas_no_funil`; `a_conferir` nova; `sem_rastreio`; `resumo`; `para_linha`; `filtrar`)
- Test: `tests/test_consulta.py`

**Interfaces:**
- Consumes: `cadeia["dias_sem_mover"]` já corrigido (Task 2).
- Produces:
  - `consulta.LIMITE_ESQUECIDA = 90`, `consulta.LIMITE_CONFERIR = 180`
  - `consulta.a_conferir(cadeias) -> list[cadeia]`
  - `consulta.resumo(cadeias) -> {"em_andamento": int, "esquecidas": int, "a_conferir": int, "sem_rastreio": int}`
  - `para_linha` passa a devolver `ano: int | None` (ano do PA inicial) e `hash: str` (identidade do 1Doc, para o link da faxina)
  - `filtrar(..., ano="")` — string vazia não filtra

- [ ] **Step 1: Write the failing test**

Acrescentar a `tests/test_consulta.py` (o helper `cadeia()` já existe no arquivo e aceita `quieto=`):

```python
def test_esquecidas_agora_e_faixa_de_90_a_180():
    lista = [cadeia(1, estado="dormente", elo="instrucao", quieto=120),
             cadeia(2, estado="dormente", elo="instrucao", quieto=400)]   # vai para faxina
    assert [c["ponta"]["id_emissao"] for c in consulta.esquecidas_no_funil(lista)] == [1]


def test_a_conferir_pega_o_que_nao_tramita_ha_mais_de_180_dias():
    lista = [cadeia(1, estado="dormente", elo="licitacao", quieto=400),
             cadeia(2, estado="dormente", elo="instrucao", quieto=120),   # esquecidas
             cadeia(3, estado="dormente", elo="contrato", quieto=900)]    # sem rastreio
    assert [c["ponta"]["id_emissao"] for c in consulta.a_conferir(lista)] == [1]


def test_fronteira_de_180_fica_na_lista_menos_grave():
    # Fixa o operador: 180 é esquecida, 181 é faxina. Sem isto, trocar <= por
    # < move a fronteira sem quebrar nenhum outro teste.
    #
    # A fronteira de 90 NÃO é testada aqui: quem decide ativa vs dormente é
    # `cadeias.carregar` (janela_ativa), e o helper `cadeia()` deste arquivo
    # recebe `estado` pronto. Testá-la aqui seria afirmar o que a fixture já
    # entregou. Ela é coberta em tests/test_cadeias.py.
    assert len(consulta.esquecidas_no_funil([cadeia(1, estado="dormente", quieto=180)])) == 1
    assert len(consulta.a_conferir([cadeia(1, estado="dormente", quieto=180)])) == 0
    assert len(consulta.esquecidas_no_funil([cadeia(1, estado="dormente", quieto=181)])) == 0
    assert len(consulta.a_conferir([cadeia(1, estado="dormente", quieto=181)])) == 1


def test_as_quatro_contagens_particionam_o_universo_do_ciclo():
    lista = [
        cadeia(1, estado="ativa", ciclo=True, etapa="Publicação", quieto=10),
        cadeia(2, estado="dormente", ciclo=True, elo="instrucao", quieto=120),
        cadeia(3, estado="dormente", ciclo=True, elo="licitacao", quieto=400),
        cadeia(4, estado="dormente", ciclo=True, elo="contrato", quieto=900),
        cadeia(5, estado="ativa", ciclo=False, quieto=1),
    ]
    r = consulta.resumo(lista)
    total = sum(1 for c in lista if c["ciclo_compra"])
    assert r["em_andamento"] + r["esquecidas"] + r["a_conferir"] + r["sem_rastreio"] == total
    assert r == {"em_andamento": 1, "esquecidas": 1, "a_conferir": 1, "sem_rastreio": 1}


def test_para_linha_traz_o_ano_do_pa_inicial():
    c = cadeia(1)
    c["raiz"]["ano"] = 2025
    assert consulta.para_linha(c)["ano"] == 2025


def test_filtrar_por_ano_usa_o_pa_inicial():
    a, b = cadeia(1), cadeia(2)
    a["raiz"]["ano"], b["raiz"]["ano"] = 2026, 2025
    assert [l["id"] for l in consulta.filtrar([a, b], ano="2026")] == [1]
    assert [l["id"] for l in consulta.filtrar([a, b], ano="")] == [1, 2]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: FAIL com `AttributeError: module 'consulta' has no attribute 'a_conferir'` e `KeyError: 'ano'`.

- [ ] **Step 3: Write minimal implementation**

Em `consulta.py`, junto de `ELOS_DO_FUNIL`:

```python
# Faixas de tempo sem tramitar, em dias. O corte é só por tempo: etapa terminal
# ("Deserta, Fracassada, Revogada ou Anulada") e handoff sem filho são sinais
# levantados em SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md, e aquele documento
# condiciona o uso deles a uma conferência manual no 1Doc que não foi feita.
LIMITE_ESQUECIDA = 90    # até aqui, ainda se cobra
LIMITE_CONFERIR = 180    # daqui em diante, provavelmente já acabou
```

Trocar `esquecidas_no_funil` e acrescentar `a_conferir`:

```python
def esquecidas_no_funil(cadeias):
    """Compras paradas no funil entre 90 e 180 dias sem tramitar.

    Lista própria, e não uma seção da operacional, porque a ação é outra: aqui
    não se cobra andamento, se decide se revive ou encerra. O teto de 180 dias
    entrou em 2026-08-17: acima dele a chance de o processo já ter acabado sem
    ninguém fechar no 1Doc é alta demais para chamar de esquecida, e a ação
    passa a ser conferir, não reviver (`a_conferir`).
    """
    return [c for c in cadeias
            if c["ciclo_compra"] and c["estado"] == "dormente"
            and (c["ponta"] or {}).get("elo") in ELOS_DO_FUNIL
            and (c["dias_sem_mover"] or 0) <= LIMITE_CONFERIR]


def a_conferir(cadeias):
    """A fila de faxina: no funil e sem tramitar há mais de 180 dias.

    Não se cobra, se fecha no 1Doc — a tela leva ao processo pelo link. Herda o
    recorte do funil de propósito: com contrato dentro, a lista nasceria com os
    426 contratos dormentes sem etapa registrada, e faxina de 400 itens não é
    feita por ninguém. Contrato continua contado em `sem_rastreio`.
    """
    return [c for c in cadeias
            if c["ciclo_compra"] and c["estado"] == "dormente"
            and (c["ponta"] or {}).get("elo") in ELOS_DO_FUNIL
            and (c["dias_sem_mover"] or 0) > LIMITE_CONFERIR]
```

Em `sem_rastreio`, descontar também a lista nova:

```python
    no_ciclo = sum(1 for c in cadeias if c["ciclo_compra"])
    return (no_ciclo - len(ativas_do_ciclo(cadeias))
            - len(esquecidas_no_funil(cadeias)) - len(a_conferir(cadeias)))
```

Em `resumo`, acrescentar a chave:

```python
        "a_conferir": len(a_conferir(cadeias)),
```

Em `para_linha`, junto das outras chaves projetadas:

```python
        "ano": cadeia["raiz"].get("ano"),
        # Identidade do 1Doc, não do nosso banco: é o que monta o link "abrir
        # no 1Doc" na aba de faxina, onde a ação é fechar o processo lá.
        "hash": p.get("hash") or "",
```

Em `filtrar`, novo parâmetro e novo corte:

```python
def filtrar(lista, q="", secretaria="", setor_demandante="", setor="",
            so_atrasadas=False, ano=""):
```

e, dentro do laço:

```python
        # `ano` chega como texto da querystring; comparar como texto evita um
        # int() que quebraria com valor inválido vindo da URL.
        if ano and str(l["ano"] or "") != str(ano):
            continue
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: PASS

- [ ] **Step 5: Rodar a suíte inteira**

Run: `python -m pytest -q`
Expected: PASS. `test_api.py` pode quebrar por causa da chave nova em `resumo` — corrigir lá na Task 4, não afrouxar aqui.

- [ ] **Step 6: Commit**

```bash
git add consulta.py tests/test_consulta.py
git commit -m "feat: tres listas por tempo sem tramitar, com filtro de ano"
```

---

### Task 4: Rota e schema

**Files:**
- Modify: `api/esquemas.py` (`Resumo`, `Linha`)
- Modify: `api/rotas_contratacoes.py:48-67` (`listar`)
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `consulta.a_conferir`, `consulta.resumo` com quatro chaves, `consulta.filtrar(..., ano=)` (Task 3).
- Produces: `GET /api/contratacoes?lista=a_conferir&ano=2026`; `Resumo.a_conferir: int`; `Linha.ano: int | None`.

- [ ] **Step 1: Write the failing test**

Acrescentar a `tests/test_api.py`, seguindo o padrão de cliente já usado no arquivo:

```python
def test_lista_a_conferir_devolve_so_a_faxina(cliente):
    r = cliente.get("/api/contratacoes?lista=a_conferir")
    assert r.status_code == 200
    assert "a_conferir" in r.json()["resumo"]


def test_filtro_de_ano_reduz_as_linhas_sem_mexer_no_resumo(cliente):
    todas = cliente.get("/api/contratacoes").json()
    de_2026 = cliente.get("/api/contratacoes?ano=2026").json()
    assert len(de_2026["linhas"]) <= len(todas["linhas"])
    assert all(l["ano"] == 2026 for l in de_2026["linhas"])
    # O resumo conta o universo, não o filtrado: é o que mantém o cabeçalho
    # honesto enquanto a pessoa estreita a busca.
    assert de_2026["resumo"] == todas["resumo"]


def test_ano_invalido_nao_derruba_a_rota(cliente):
    r = cliente.get("/api/contratacoes?ano=abacaxi")
    assert r.status_code == 200
    assert r.json()["linhas"] == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_api.py -k "a_conferir or ano" -v`
Expected: FAIL — `lista` só aceita `andamento|esquecidas` (422) e `Linha` não tem `ano`.

- [ ] **Step 3: Write minimal implementation**

Em `api/esquemas.py`:

```python
class Linha(BaseModel):
    ...
    ano: Optional[int] = None          # ano do PA inicial, o que o filtro usa
    hash: str = ""                     # identidade do 1Doc, para o link da faxina


class Resumo(BaseModel):
    # Contagens do universo inteiro, não do filtrado: alimentam os blocos e a
    # linha de honestidade do rodapé.
    em_andamento: int
    esquecidas: int
    a_conferir: int
    sem_rastreio: int
```

Em `api/rotas_contratacoes.py`:

```python
@rotas.get("/contratacoes", response_model=esquemas.ListaContratacoes)
def listar(request: Request, q: str = "", secretaria: str = "",
           setor_demandante: str = "", setor: str = "", so_atrasadas: bool = False,
           ano: str = "",
           lista: Literal["andamento", "esquecidas", "a_conferir"] = "andamento"):
    todas = _espelho(request).cadeias()
    universo = {"esquecidas": consulta.esquecidas_no_funil,
                "a_conferir": consulta.a_conferir}.get(
                    lista, consulta.ativas_do_ciclo)(todas)
    linhas = _com_sinal(request, universo, [consulta.para_linha(c) for c in universo])
    filtradas = consulta.filtrar(
        linhas, q=q, secretaria=secretaria, setor_demandante=setor_demandante,
        setor=setor, so_atrasadas=so_atrasadas, ano=ano)
    # O resumo conta o universo inteiro, não o filtrado nem a lista aberta: o
    # cabeçalho tem que continuar dizendo quanto existe dos três lados enquanto
    # o usuário estreita a busca.
    return esquemas.ListaContratacoes(
        resumo=consulta.resumo(todas),
        linhas=(consulta.ordenar(filtradas) if lista == "andamento"
                else consulta.ordenar_por_abandono(filtradas)),
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_api.py -v`
Expected: PASS

- [ ] **Step 5: Rodar a suíte inteira**

Run: `python -m pytest -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add api/esquemas.py api/rotas_contratacoes.py tests/test_api.py
git commit -m "feat: rota serve a lista a_conferir e o filtro de ano"
```

---

### Task 5: A tela — três blocos, seletor de ano, coluna honesta

**Files:**
- Modify: `web/src/tipos.ts` (`Resumo`, `Linha`, `FiltroConsulta`)
- Modify: `web/src/api.ts:58-67` (`listarContratacoes`)
- Modify: `web/src/telas/Gargalos.tsx` (abas viram blocos; estado `ano`; cabeçalho da coluna; link do 1Doc)
- Modify: `web/src/estilo.css` (classes dos blocos)
- Modify: `web/src/componentes/Filtros.tsx` (seletor de ano)

**Interfaces:**
- Consumes: `resumo.a_conferir`, `linha.ano`, `?lista=a_conferir`, `?ano=` (Task 4).
- Produces: nada consumido por tarefa posterior.

- [ ] **Step 1: Ajustar os tipos**

Em `web/src/tipos.ts`:

```ts
export type Resumo = {
  em_andamento: number;
  esquecidas: number;
  a_conferir: number;
  sem_rastreio: number;
};
```

Acrescentar `ano: number | null;` a `Linha`, e `ano?: string;` a `FiltroConsulta`.

Em `web/src/api.ts`, dentro de `listarContratacoes`:

```ts
  if (f.ano) p.set("ano", f.ano);
```

- [ ] **Step 2: Trocar as abas pelos três blocos**

Em `Gargalos.tsx`, substituir o `<div className="abas">` inteiro por:

```tsx
<div className="blocos-estado" role="tablist">
  {([
    ["andamento", "Em andamento", dados?.resumo.em_andamento ?? 0,
     "tramitou nos últimos 90 dias — é aqui que se cobra"],
    ["esquecidas", "Esquecidas", dados?.resumo.esquecidas ?? 0,
     "90 a 180 dias sem tramitar — revive ou encerra"],
    ["a_conferir", "A conferir", dados?.resumo.a_conferir ?? 0,
     "mais de 180 dias — provável que já tenha acabado, falta fechar no 1Doc"],
  ] as [string, string, number, string][]).map(([id, rotulo, n, ajuda]) => (
    <button key={id} type="button" role="tab" className="bloco-estado"
            aria-selected={lista === id}
            onClick={() => setLista(id)}>
      <span className="bloco-n">{n}</span>
      <span className="bloco-rotulo">{rotulo}</span>
      <span className="bloco-ajuda">{ajuda}</span>
    </button>
  ))}
</div>
```

- [ ] **Step 3: Estado do ano, com o padrão por lista**

Em `Gargalos.tsx`, junto dos outros `useState`:

```tsx
const [ano, setAno] = useState("2026");
```

E, no efeito que já reage a `lista` (o que limpa filtros ao trocar de aba):

```tsx
// A faxina é feita de processo velho por definição: com o padrão 2026 ela
// abriria vazia, e sumiria o problema junto com a fila de trabalho.
setAno(lista === "a_conferir" ? "" : "2026");
```

Acrescentar `ano` às dependências e ao objeto passado a `listarContratacoes` no efeito de busca — **só no efeito da lista filtrada**, nunca no que carrega o universo das secretarias (aquele precisa continuar vendo tudo, senão a barra lateral perde secretaria).

- [ ] **Step 4: Seletor de ano nos filtros**

Em `Filtros.tsx`, ao lado do seletor de setor. Os anos saem das linhas do universo, não de uma lista fixa:

```tsx
<select value={ano} onChange={(e) => aoMudarAno(e.target.value)}
        aria-label="Ano do PA inicial">
  <option value="">Qualquer ano</option>
  {[...new Set(todasAsLinhas.map((l) => l.ano).filter(Boolean))]
    .sort((a, b) => Number(b) - Number(a))
    .map((a) => <option key={a} value={String(a)}>{a}</option>)}
</select>
```

Passar `ano` e `aoMudarAno` pelas props, como os outros filtros já fazem.

- [ ] **Step 5: Coluna honesta e link do 1Doc**

No cabeçalho da tabela em `Gargalos.tsx`, trocar o rótulo (a chave `quieto` continua a mesma):

```tsx
["quieto", "Tramitou há", "num"],
```

Na aba `a_conferir`, a coluna "Além do normal" não diz nada útil (o processo não está andando) e o que falta é o caminho para o 1Doc. Renderizar, só nessa lista, o link no lugar dela:

```tsx
{lista === "a_conferir" && (
  <a className="link-1doc" target="_blank" rel="noopener noreferrer"
     href={`https://mafra.1doc.com.br/?pg=doc/ver&hash=${l.hash}`}>
    abrir no 1Doc ↗
  </a>
)}
```

`linha.hash` já vem do servidor (Tasks 3 e 4); falta só declará-lo em `tipos.ts` (`hash: string;` em `Linha`). A tela de detalhe já monta esse link do mesmo jeito — seguir o padrão dela.

- [ ] **Step 6: Estilo dos blocos**

Em `estilo.css`, seguindo os tokens existentes (`--superficie`, `--linha`, `--marca`):

```css
.blocos-estado { display: flex; gap: 0.75rem; margin-bottom: 1rem; }
.bloco-estado { flex: 1; display: flex; flex-direction: column; gap: 0.15rem;
  text-align: left; padding: 0.7rem 0.9rem; border-radius: 5px;
  background: var(--superficie); border: 1px solid var(--linha);
  color: var(--tinta); cursor: pointer; }
.bloco-estado[aria-selected="true"] { border-color: var(--marca); }
.bloco-n { font-size: 1.6rem; font-weight: 700; line-height: 1.1; }
.bloco-rotulo { font-weight: 600; }
.bloco-ajuda { font-size: 0.78rem; color: var(--tinta-fraca); }
```

- [ ] **Step 7: Compilar e conferir no navegador**

```bash
cd web && npm install && npm run build && cd ..
```

Subir `uvicorn api.main:app --port 8000`, entrar e conferir: três blocos com números, "A conferir" abre com todos os anos, as outras duas em 2026, coluna diz "Tramitou há", e o link do 1Doc aparece só na faxina. Esquecer o `npm run build` é o erro que o `OPERACAO.md` cita como mais fácil de cometer aqui.

- [ ] **Step 8: Commit**

```bash
git add web/src web/dist
git commit -m "feat: entrada em tres blocos, filtro de ano e coluna Tramitou ha"
```

---

### Task 6: Recoleta, verificação real e documentação

Tudo acima passa nos testes com dados sintéticos. Esta tarefa é a que confirma contra o 1Doc de verdade — e sem ela a coluna nova fica nula em produção, com o sistema servindo o comportamento antigo pelo fallback.

**Files:**
- Modify: `DIVIDA.md`, `OPERACAO.md`, `COBERTURA_DO_PAINEL.md`
- Modify: `SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md` (fechar o que este spec respondeu)

- [ ] **Step 1: Rodar a coleta**

```bash
./coletar.sh          # ou coletar.bat no Windows, pelo caminho absoluto
```
Esperado em `coleta.log`: "Atualização concluída: N/N PAs abertos atualizados", sem traceback.

- [ ] **Step 2: Conferir que a coluna encheu**

```bash
python -c "import sqlite3; c=sqlite3.connect('cadeias.db'); print(c.execute('SELECT COUNT(*) FILTER (WHERE ultima_tramitacao IS NOT NULL), COUNT(*) FROM pa').fetchone())"
```
Expected: o primeiro número cobre pelo menos todos os PAs abertos.

- [ ] **Step 3: Conferir os três casos nomeados no spec**

```bash
python -c "
import sqlite3, cadeias, consulta
con = sqlite3.connect('cadeias.db'); con.row_factory = sqlite3.Row
cs = cadeias.carregar(con)
print(consulta.resumo(cs))
for num in (4163, 6947, 13340):
    c = [x for x in cs if (x['ponta'] or {}).get('num') == num][0]
    print(num, c['estado'], c['dias_sem_mover'])
"
```
Expected: `4163` dormente com ~725 dias (saiu da entrada), `6947` ativa com ~3 dias (continua cobrável), `13340` ativa com ~7 dias (não foi para a faxina).

**Não espere os números simulados já na primeira coleta.** `atualizar_abertos`
refaz 241 PAs por rodada (`JANELA_ATIVA_DIAS` pega os ativos, e
`LIMITE_DORMENTES_POR_RODADA = 200` gira o resto por `coletado_em`, mais
atrasado primeiro). O próprio código traz um comentário `ponytail:` dizendo que
a volta completa leva ~14 rodadas — refazer os 2.864 abertos de uma vez levaria
~2h, inviável de hora em hora. Ou seja: `ultima_tramitacao` nasce preenchida só
para os 241 PAs daquela rodada, e todo o resto continua no fallback de
`ultima_movimentacao` até a sua vez chegar.

O que verificar, então:

1. **Direção, não destino.** `em_andamento` cai e `a_conferir` sobe a cada
   rodada, convergindo para os valores simulados no spec
   (`{"em_andamento": 102, "esquecidas": 49, "a_conferir": 223,
   "sem_rastreio": 447}`) ao longo de ~14 coletas, não numa só.
2. **A soma fecha exatamente** o total do ciclo do dia, em qualquer rodada: as
   quatro contagens particionam o universo por construção, então soma diferente
   do total é bug, não variação de dado.
3. **Os três PAs nomeados**, desde que a rodada os tenha tocado. Nenhum dos três
   entra por ser "ativo": `atualizar_abertos` define ativo por
   `JANELA_ATIVA_DIAS = 7` — movimento nos últimos **sete** dias —, que é outra
   coisa do que o "ativa" de 90 dias do painel. Medido em 2026-08-17, depois da
   primeira rodada, os três moveram há 33, 23 e 7 dias e **nenhum** foi tocado:
   `ultima_tramitacao` continua nula nos três e o estado antigo persiste. Isso é
   o fallback funcionando, não falha. Eles chegam pelo rodízio de dormentes, nas
   rodadas seguintes.

- [ ] **Step 4: Registrar nos documentos**

- `DIVIDA.md`: a entrada de "Ativa sem etapa não tem régua" continua valendo; acrescentar que o painel de parede passou a usar o mesmo critério de vida sem ter sido tocado, e que a métrica dele muda junto.
- `OPERACAO.md`: na tabela de diagnóstico, duas linhas novas — *"Números das três listas mudaram muito depois de atualizar"* → *"esperado: o critério de vida passou a ser tramitação, não qualquer evento; ver spec 2026-08-17"*; e *"A aba 'A conferir' cresce a cada coleta nas primeiras horas"* → *"esperado: a coleta refaz 241 PAs por rodada, então o critério novo chega em ~14 rodadas (~14 h de agendador). Não é a lista inflando, é ela terminando de nascer."* Essa segunda linha é a que evita um chamado de suporte no dia seguinte à instalação.
- `COBERTURA_DO_PAINEL.md`: atualizar as contagens com os números do Step 3.
- `SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md`: acrescentar, no fim, que a saída 3 daquele documento ("se a maioria já acabou, 'parado há X dias' perde credibilidade") foi endereçada por este spec pelo lado do sinal de vida, e que as saídas 1 e 2 (etapa terminal, handoff sem filho) continuam abertas e ainda dependem da conferência manual.

- [ ] **Step 5: Commit**

```bash
git add DIVIDA.md OPERACAO.md COBERTURA_DO_PAINEL.md SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md
git commit -m "docs: registra o criterio de vida por tramitacao e o efeito nas metricas"
```

---

## Ordem e dependências

Sequencial: 1 → 2 → 3 → 4 → 5 → 6. Cada tarefa deixa a suíte verde e o sistema funcionando — parar depois da 2, por exemplo, entrega a correção do sinal de vida sem as três listas, o que já é uma tela melhor que a de hoje.
