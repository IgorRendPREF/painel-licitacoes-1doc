# Acompanhamento por abertura — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trocar a tela principal por "compras abertas no período", com o setor atual verdadeiro, régua de fases, resumo de onde está parado e "com quem está" no detalhe.

**Architecture:** O coletor passa a gravar setor atual / pessoa / último despacho a partir da última tramitação. O servidor classifica cada compra (`andamento` / `contratada` / `encerrada`) e devolve todas numa rota só (`/api/compras`); o navegador filtra, agrega (setor, fase, lead time) e ordena com funções puras em `recorte.ts`.

**Tech Stack:** Python 3.12 + FastAPI + SQLite (pytest); React 18 + TypeScript + Vite (vitest); Playwright para conferir no navegador.

**Spec:** `docs/superpowers/specs/2026-10-15-acompanhamento-por-abertura-design.md`

## Global Constraints

- Período padrão: **6 meses** (180 dias). Opções: 30, 90, 180, 365 dias, tudo.
- "Compra" = cadeia cuja **raiz** tem `elo` em `("instrucao", "licitacao")`.
- `despacho_texto`: sem HTML, entidades desfeitas, espaços colapsados, **até 600 caracteres**; nulo se `privado == "1"`.
- "Atrasada" = `excesso >= 15` (mesmo `LIMITE_ATRASO` de `consulta.py`).
- Lead time só aparece com **5 ou mais** contratadas no recorte.
- Resumo de setor: top **5** visíveis, ordenado por soma de `excesso`, desempate por atrasadas.
- A métrica e as faixas da parede de TV (`1doc_painel.py`) **não mudam**; só o rótulo de setor.
- Datas de teste sempre relativas a hoje quando a lógica usa `datetime.now()`.
- Vocabulário do 1Doc nas etapas; o único rótulo nosso é *"aguardando início"* (itálico na tela).
- Sem rolagem horizontal em 1366×768 e 1920×1080.

## Review Focus

1. PA cuja última tramitação tem `v_destino_id_setor` ausente/nulo → `setor_atual` é só o nome, sem quebrar `_curto`/`secretaria_de` (Task 1, teste `test_onde_esta_sem_sigla`).
2. Compra encerrada (ponta `None`) aberta pelo detalhe → tela, não 500 (Task 4, teste `test_detalhe_de_compra_encerrada_nao_estoura`).
3. Clicar num setor não pode fazer o resumo encolher para um setor só (Task 5, teste `"porSetor ignora o próprio filtro de setor"`).
4. Período sem nenhuma compra → mensagem e botão de ampliar, não tabela vazia muda (Task 6, conferido no navegador e por `proximoPeriodo` em teste).
5. Linha ainda não recoletada (colunas novas nulas) → tela usa `destino_setor` e segue funcionando (Task 2, teste `test_para_linha_sem_setor_atual_usa_destino`).

---

### Task 1: Coletor grava onde o PA está, com quem e o último despacho

**Files:**
- Modify: `1doc_cadeia_licitacao.py` (DDL ~151-177, `conectar` ~180-193, nova `onde_esta` após `ultima_tramitacao` ~265, `gravar_pa` ~271-320)
- Modify: `tests/test_cadeias.py:14-27` (DDL_TESTE ganha as 6 colunas)
- Test: `tests/test_tramitacao.py`

**Interfaces:**
- Produces: `onde_esta(movs, destino_original) -> dict` com chaves `setor_atual, usuario_atual, despacho_texto, despacho_autor, despacho_em, despacho_privado`; colunas homônimas em `pa`.

- [ ] **Step 1: testes que falham** — em `tests/test_tramitacao.py`:

```python
def tram(data_hora, destino, sigla="PMM-SADM-DGA-SCL-DC", usuario="Amanda Wosniak",
         conteudo="<p>Segue para confec&ccedil;&atilde;o do contrato.</p>",
         autor="Luiz Ceccon", privado="0"):
    return {"data_hora_gmt": data_hora, "destino_setor": destino,
            "v_destino_id_setor": {"id_setor": "25", "setor": destino, "sigla": sigla} if sigla else None,
            "destino_usuario": usuario, "conteudo": conteudo,
            "origem_usuario": autor, "privado": privado}


def test_onde_esta_usa_a_ultima_tramitacao_e_ignora_arquivamento():
    movs = [tram("2026-06-01 10:00:00", "Procuradoria de Licitações", sigla="PMM-ADV-ADM"),
            tram("2026-06-19 18:19:49", "Divisão de Contratos"),
            mov("2026-07-01 09:00:00", evento="Arquivado", arquivamento="1")]
    o = col.onde_esta(movs, "PMM-ADV-ADM - Procuradoria de Licitações")
    assert o["setor_atual"] == "PMM-SADM-DGA-SCL-DC - Divisão de Contratos"
    assert o["usuario_atual"] == "Amanda Wosniak"
    assert o["despacho_texto"] == "Segue para confecção do contrato."
    assert o["despacho_autor"] == "Luiz Ceccon"
    assert o["despacho_em"] == "2026-06-19 18:19:49"
    assert o["despacho_privado"] == 0


def test_onde_esta_sem_tramitacao_fica_no_destino_original():
    o = col.onde_esta([mov("2026-08-10 15:01:36", evento="Arquivado", arquivamento="1")],
                      "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    assert o["setor_atual"] == "PMM-SADM-DGA-SCL-SAC - Central de Análise"
    assert o["usuario_atual"] is None and o["despacho_texto"] is None


def test_onde_esta_sem_sigla():
    o = col.onde_esta([tram("2026-06-19 10:00:00", "Setor X", sigla=None)], None)
    assert o["setor_atual"] == "Setor X"


def test_onde_esta_despacho_privado_nao_guarda_texto():
    o = col.onde_esta([tram("2026-06-19 10:00:00", "Setor X", privado="1")], None)
    assert o["despacho_texto"] is None
    assert o["despacho_privado"] == 1
    assert o["despacho_autor"] == "Luiz Ceccon"


def test_onde_esta_corta_texto_longo_e_colapsa_espacos():
    o = col.onde_esta([tram("2026-06-19 10:00:00", "S", conteudo="<p>a   b</p>\n<div>" + "x" * 900 + "</div>")], None)
    assert o["despacho_texto"].startswith("a b x")
    assert len(o["despacho_texto"]) == 600


def test_gravar_pa_grava_setor_atual(tmp_path, monkeypatch):
    monkeypatch.setattr(col, "DB_PATH", str(tmp_path / "c.db"))
    con = col.conectar()
    det = {"data": [{"hash": "HX", "id_emissao": "7", "num": "9310", "ano": "2026",
                     "id_assunto": "44068", "data": "2026-05-01",
                     "destino_setor": "PMM-ADV-ADM - Procuradoria", "situacao_atual_str": "Recebido"}]}
    dsp = {"data": [{"movimentacoes": [tram("2026-06-19 18:19:49", "Divisão de Contratos")]}]}
    assert col.gravar_pa(con, det, dsp) == "HX"
    r = con.execute("SELECT setor_atual, usuario_atual, despacho_texto FROM pa").fetchone()
    assert r["setor_atual"] == "PMM-SADM-DGA-SCL-DC - Divisão de Contratos"
    assert r["usuario_atual"] == "Amanda Wosniak"
```

- [ ] **Step 2:** `python -m pytest tests/test_tramitacao.py -q` → FAIL (`onde_esta` não existe).

- [ ] **Step 3: implementação** — em `1doc_cadeia_licitacao.py`:

```python
import html as html_mod   # junto dos imports

# DDL da tabela pa: após `ultima_tramitacao TEXT,`
#     setor_atual TEXT, usuario_atual TEXT, despacho_texto TEXT,
#     despacho_autor TEXT, despacho_em TEXT, despacho_privado INTEGER,

COLUNAS_TARDIAS = ("ultima_tramitacao", "setor_atual", "usuario_atual", "despacho_texto",
                   "despacho_autor", "despacho_em", "despacho_privado")
# em conectar(), no lugar do if único:
    existentes = {r[1] for r in con.execute("PRAGMA table_info(pa)")}
    for coluna in COLUNAS_TARDIAS:
        if coluna not in existentes:
            tipo = "INTEGER" if coluna == "despacho_privado" else "TEXT"
            con.execute(f"ALTER TABLE pa ADD COLUMN {coluna} {tipo}")

TEXTO_DESPACHO_MAX = 600

def _texto_despacho(conteudo):
    t = re.sub(r"<[^>]+>", " ", conteudo or "")
    t = re.sub(r"\s+", " ", html_mod.unescape(t)).strip()
    return t[:TEXTO_DESPACHO_MAX] or None

def onde_esta(movs, destino_original):
    """Onde o PA está agora, com quem, e o último despacho (docstring: por que não destino_setor)."""
    for m in reversed(movs):
        nome = (m.get("destino_setor") or "").strip()
        if not nome:
            continue
        v = m.get("v_destino_id_setor")
        sigla = (v.get("sigla") or "").strip() if isinstance(v, dict) else ""
        privado = 1 if str(m.get("privado") or "0") == "1" else 0
        return {
            "setor_atual": f"{sigla} - {nome}" if sigla else nome,
            "usuario_atual": (m.get("destino_usuario") or "").strip() or None,
            "despacho_texto": None if privado else _texto_despacho(m.get("conteudo")),
            "despacho_autor": (m.get("origem_usuario") or "").strip() or None,
            "despacho_em": m.get("data_hora_gmt")
                           or f"{m.get('data', '')} {m.get('hora', '')}".strip() or None,
            "despacho_privado": privado,
        }
    return {"setor_atual": destino_original, "usuario_atual": None, "despacho_texto": None,
            "despacho_autor": None, "despacho_em": None, "despacho_privado": 0}
```

Em `gravar_pa`: `onde = onde_esta(movs, it.get("destino_setor"))`; acrescentar as 6 colunas ao INSERT, ao `ON CONFLICT ... DO UPDATE SET` (`setor_atual=excluded.setor_atual`, …) e aos valores (`onde["setor_atual"], …`). Em `tests/test_cadeias.py` DDL_TESTE: acrescentar as 6 colunas após `ultima_tramitacao TEXT,`.

- [ ] **Step 4:** `python -m pytest -q` → tudo verde.
- [ ] **Step 5: commit** `feat(coleta): grava setor atual, pessoa e último despacho da última tramitação`.
- [ ] **Step 6: recoleta** — disparar em segundo plano a passada completa dos PAs abertos (script `refresh_paralelo.py` do scratchpad, 2 em paralelo, corte = horário do commit em UTC). Roda enquanto as tasks 2-7 são feitas.

---

### Task 2: Leitura do setor atual, "com a requisitante" e data de abertura na linha

**Files:**
- Modify: `consulta.py` (`para_linha` ~250-273)
- Modify: `1doc_painel.py:145`
- Modify: `api/esquemas.py` (`Linha`)
- Test: `tests/test_consulta.py`

**Interfaces:**
- Produces: campos novos na linha: `pessoa: str`, `aberta_em: str|None` (AAAA-MM-DD), `com_requisitante: bool`. `setor` passa a vir de `setor_atual or destino_setor`.

- [ ] **Step 1: testes que falham:**

```python
def _cad(ponta_extra=None, raiz_extra=None):
    ponta = {"id_emissao": 2, "hash": "H2", "num": 2, "ano": 2026, "elo": "licitacao",
             "etapa_atual": "Publicação", "destino_setor": "PMM-ADV-ADM - Procuradoria",
             **(ponta_extra or {})}
    raiz = {"id_emissao": 1, "objeto": "Merenda", "origem_setor": "PMM-SMS - Saúde",
            "data": "2026-05-04", "ano": 2026, **(raiz_extra or {})}
    return {"membros": [raiz, ponta], "raiz": raiz, "ponta": ponta, "parcial": False,
            "estado": "ativa", "ciclo_compra": True, "dias_sem_mover": 3,
            "dias_na_etapa": 10, "normal": 2.0, "razao": 5.0, "irmaos_no_elo": 0}

def test_para_linha_usa_o_setor_atual():
    l = consulta.para_linha(_cad({"setor_atual": "PMM-SADM-DGA-SCL-DC - Divisão de Contratos",
                                  "usuario_atual": "Amanda"}))
    assert l["setor"] == "Divisão de Contratos" and l["pessoa"] == "Amanda"

def test_para_linha_sem_setor_atual_usa_destino():
    assert consulta.para_linha(_cad())["setor"] == "Procuradoria"

def test_para_linha_traz_data_de_abertura_da_raiz():
    assert consulta.para_linha(_cad())["aberta_em"] == "2026-05-04"

def test_com_requisitante_quando_o_setor_atual_e_da_secretaria_que_pediu():
    l = consulta.para_linha(_cad({"setor_atual": "PMM-SMS-DAF - Compras Saúde"}))
    assert l["com_requisitante"] is True

def test_com_requisitante_nunca_para_a_administracao():
    l = consulta.para_linha(_cad({"setor_atual": "PMM-SADM-X - Central"},
                                 {"origem_setor": "PMM-SADM-Y - Apoio"}))
    assert l["com_requisitante"] is False
```

- [ ] **Step 2:** rodar → FAIL.
- [ ] **Step 3: implementação** em `para_linha`:

```python
    setor_atual = p.get("setor_atual") or p.get("destino_setor")
    sec_req = secretaria_de(origem)
    ...
        "setor": _curto(setor_atual),
        "pessoa": p.get("usuario_atual") or "",
        "aberta_em": (cadeia["raiz"].get("data") or "")[:10] or None,
        "com_requisitante": (sec_req not in (OUTROS, ADMINISTRACAO)
                             and secretaria_de(setor_atual) == sec_req),
```
com `ADMINISTRACAO = "Secretaria de Administração"` ao lado de `OUTROS`. Em `esquemas.Linha`: `pessoa: str = ""`, `aberta_em: Optional[str] = None`, `com_requisitante: bool = False`. Em `1doc_painel.py:145`: `setor_curto((c["ponta"] or {}).get("setor_atual") or (c["ponta"] or {}).get("destino_setor"))`.

- [ ] **Step 4:** `python -m pytest -q` → verde (inclui `test_painel_fumaca`).
- [ ] **Step 5: commit** `fix: "onde está" vem do setor atual, não do destinatário original`.

---

### Task 3: "aguardando início" para PA sem nenhuma etapa

**Files:**
- Modify: `consulta.py` (nova `regua_de_inicio`, `para_linha` ganha `inicio=None, hoje=None`)
- Modify: `espelho.py` (novo `inicio()` com cache por `data_version`)
- Test: `tests/test_consulta.py`, `tests/test_espelho.py`

**Interfaces:**
- Produces: `consulta.regua_de_inicio(linhas: iterable[(hash, elo, data, primeira_entrada)]) -> (dict elo->mediana_dias, set hashes_com_etapa)`; `Espelho.inicio() -> mesma tupla`; `consulta.ROTULO_AGUARDANDO = "aguardando início"`.

- [ ] **Step 1: testes que falham:**

```python
from datetime import datetime, timedelta

def test_regua_de_inicio_mede_ate_a_primeira_etapa_por_elo():
    med, com = consulta.regua_de_inicio([
        ("A", "instrucao", "2026-01-01 00:00:00", "2026-01-03 00:00:00"),
        ("B", "instrucao", "2026-01-01 00:00:00", "2026-01-05 00:00:00"),
        ("C", "licitacao", "2026-01-01 00:00:00", None),
    ])
    assert med == {"instrucao": 3.0}
    assert com == {"A", "B"}

def test_ponta_sem_etapa_nenhuma_ganha_regua_de_aguardando_inicio():
    hoje = datetime.now()
    c = _cad({"etapa_atual": None, "elo": "instrucao", "hash": "H2",
              "data": str(hoje - timedelta(days=10))[:19]})
    l = consulta.para_linha(c, inicio=({"instrucao": 2.5}, set()), hoje=hoje)
    assert l["etapa"] == consulta.ROTULO_AGUARDANDO
    assert l["dias"] == 10 and l["normal"] == 2.5 and l["excesso"] == 7.5

def test_ponta_que_ja_teve_etapa_continua_sem_regua():
    c = _cad({"etapa_atual": None, "hash": "H2"})
    l = consulta.para_linha(c, inicio=({"licitacao": 4.5}, {"H2"}))
    assert l["etapa"] == "sem etapa registrada" and l["excesso"] is None
```
E em `tests/test_espelho.py`, usando o helper de banco que o arquivo já tem: `test_inicio_le_do_banco` — PA com etapa `entrou` 2 dias depois de `data` → `({"instrucao": 2.0}, {hash})`.

- [ ] **Step 2:** rodar → FAIL.
- [ ] **Step 3: implementação:**

```python
ROTULO_AGUARDANDO = "aguardando início"

def regua_de_inicio(linhas):
    """Mediana, por elo, de quanto um PA leva da criação até a primeira etapa."""
    por_elo, com_etapa = {}, set()
    for h, elo, criado, primeira in linhas:
        if primeira is None:
            continue
        com_etapa.add(h)
        d = _dias_entre(criado, primeira)
        if d is not None and elo:
            por_elo.setdefault(elo, []).append(d)
    return {e: statistics.median(v) for e, v in por_elo.items()}, com_etapa
```
`para_linha(cadeia, inicio=None, hoje=None)`: se `not p.get("etapa_atual")` e `inicio` e `p["hash"] not in inicio[1]`: `etapa = ROTULO_AGUARDANDO`, `dias = dias_desde(p.get("data"), hoje or datetime.now())`, `normal = inicio[0].get(p.get("elo"))`; senão os valores atuais da cadeia. `excesso`/`faixa` calculados desses. `Espelho.inicio()` segue o padrão de `medianas()`: SQL `SELECT p.hash, p.elo, p.data, MIN(e.data_hora) FROM pa p LEFT JOIN etapa e ON e.hash = p.hash AND e.tipo = 'entrou' GROUP BY p.hash`, cache por `data_version`, devolve `({}, set())` sem banco.

- [ ] **Step 4:** `python -m pytest -q` → verde.
- [ ] **Step 5: commit** `feat: compra sem etapa ganha régua de "aguardando início"`.

---

### Task 4: Situação da compra, rota `/api/compras` e detalhe sem 500

**Files:**
- Modify: `consulta.py` (novas `e_compra`, `situacao`, `projetar`, `ordenar_compras`)
- Modify: `api/esquemas.py` (`Linha` + `situacao`, `concluida_em`, `lead`; novos `ListaCompras`, `ComQuem`; `Detalhe.com_quem`)
- Modify: `api/rotas_contratacoes.py` (rota nova; detalhe usa `projetar` e preenche `com_quem`)
- Test: `tests/test_consulta.py`, `tests/test_api.py`

**Interfaces:**
- Consumes: `para_linha(cadeia, inicio, hoje)` (Task 3), `Espelho.inicio()`.
- Produces: `GET /api/compras -> {linhas: Linha[], conferir: int}`; `Linha.situacao: "andamento"|"contratada"|"encerrada"`, `Linha.concluida_em: str|None`, `Linha.lead: int|None`; `Detalhe.com_quem: {setor, pessoa, desde, despacho_texto, despacho_autor, despacho_em, despacho_privado} | None`.

- [ ] **Step 1: testes que falham** (`test_consulta.py`):

```python
def test_situacao_andamento_contratada_encerrada():
    a = _cad()
    assert consulta.situacao(a) == "andamento"
    c = _cad(); c["ciclo_compra"] = False
    c["membros"].append({"id_emissao": 3, "elo": "contrato", "data": "2026-07-10"})
    assert consulta.situacao(c) == "contratada"
    e = _cad(); e["ponta"] = None; e["ciclo_compra"] = False
    assert consulta.situacao(e) == "encerrada"

def test_e_compra_pela_raiz():
    assert consulta.e_compra(_cad())
    g = _cad(raiz_extra={"elo": "contrato"}); assert not consulta.e_compra(g)

def test_projetar_contratada_traz_data_e_lead():
    c = _cad(); c["ciclo_compra"] = False
    c["membros"].append({"id_emissao": 3, "elo": "contrato", "data": "2026-07-13", "hash": "H3"})
    l = consulta.projetar(c)
    assert l["situacao"] == "contratada" and l["concluida_em"] == "2026-07-13"
    assert l["lead"] == 70 and l["excesso"] is None

def test_projetar_encerrada_sem_ponta_nao_estoura():
    e = _cad(); e["ponta"] = None; e["ciclo_compra"] = False
    l = consulta.projetar(e)
    assert l["situacao"] == "encerrada" and l["id"] == 2
```
(`_cad` cria raiz com `"elo": "instrucao"` por padrão — acrescentar ao helper.) Em `test_api.py`: `test_compras_exige_login`, `test_compras_devolve_linhas_e_conferir` (fixture atual: as linhas de compra existem, `conferir` é inteiro), e `test_detalhe_de_compra_encerrada_nao_estoura` (marcar todos os PAs da cadeia `situacao='Finalizado'` e pedir o detalhe → 200).

- [ ] **Step 2:** rodar → FAIL.
- [ ] **Step 3: implementação:**

```python
ELOS_CONTRATO = ("contrato", "execucao")

def e_compra(cadeia):
    return (cadeia["raiz"].get("elo") or "") in ELOS_DO_FUNIL

def situacao(cadeia):
    if cadeia["ponta"] is not None and cadeia["ciclo_compra"]:
        return "andamento"
    if any((m.get("elo") or "") in ELOS_CONTRATO for m in cadeia["membros"]):
        return "contratada"
    return "encerrada"

def _primeiro_contrato(cadeia):
    datas = sorted((m.get("data") or "")[:10] for m in cadeia["membros"]
                   if (m.get("elo") or "") in ELOS_CONTRATO and m.get("data"))
    return datas[0] if datas else None

def projetar(cadeia, inicio=None, hoje=None):
    sit = situacao(cadeia)
    if sit == "andamento":
        return {**para_linha(cadeia, inicio, hoje), "situacao": sit,
                "concluida_em": None, "lead": None}
    # Sem ponta viva: projeta pela ponta se houver (contrato vigente), senão pelo
    # último membro — a tela não tem etapa a cumprir, só o fato de ter terminado.
    base = dict(cadeia, ponta=cadeia["ponta"] or cadeia["membros"][-1],
                dias_na_etapa=None, normal=None)
    l = para_linha(base, None, hoje)
    quando_fim = _primeiro_contrato(cadeia) if sit == "contratada" else None
    aberta = quando(l["aberta_em"]) if l["aberta_em"] else None
    lead = (quando(quando_fim) - aberta).days if (quando_fim and aberta) else None
    rotulo = (f"contratada em {quando_fim[8:10]}/{quando_fim[5:7]}/{quando_fim[2:4]}"
              if quando_fim else ("contratada" if sit == "contratada" else "encerrada sem contrato"))
    return {**l, "situacao": sit, "onde": rotulo, "etapa": rotulo, "excesso": None,
            "faixa": None, "dias": None, "concluida_em": quando_fim, "lead": lead}

def ordenar_compras(linhas):
    andamento = ordenar([l for l in linhas if l["situacao"] == "andamento"])
    resto = sorted((l for l in linhas if l["situacao"] != "andamento"),
                   key=lambda l: l["concluida_em"] or l["aberta_em"] or "", reverse=True)
    return andamento + resto
```
Rota:

```python
@rotas.get("/compras", response_model=esquemas.ListaCompras)
def compras(request: Request):
    e = _espelho(request)
    todas, inicio = e.cadeias(), e.inicio()
    alvo = [c for c in todas if consulta.e_compra(c)]
    linhas = [consulta.projetar(c, inicio) for c in alvo]
    _com_sinal(request, [c for c in alvo if consulta.situacao(c) == "andamento"], linhas)
    return esquemas.ListaCompras(linhas=consulta.ordenar_compras(linhas),
                                 conferir=len(consulta.a_conferir(todas)))
```
Detalhe: `linha=consulta.projetar(alvo, e.inicio())`; `com_quem` montado da ponta (ou `None` sem ponta): `setor=_curto(setor_atual or destino_setor)`, `pessoa=usuario_atual`, `desde=ultima_tramitacao`, campos `despacho_*`. `_com_sinal` precisa tolerar linha sem ponta (já pula `por_id.get` nulo). Esquemas: `situacao: str = "andamento"`, `concluida_em: Optional[str] = None`, `lead: Optional[int] = None`; `ListaCompras(linhas: list[Linha], conferir: int)`; `ComQuem` com os 7 campos opcionais; `Detalhe.com_quem: Optional[ComQuem] = None`.

- [ ] **Step 4:** `python -m pytest -q` → verde.
- [ ] **Step 5: commit** `feat: rota /api/compras com situação de cada compra; detalhe de encerrada deixa de dar 500`.

---

### Task 5: `recorte.ts` — filtros e agregados puros

**Files:**
- Create: `web/src/recorte.ts`, `web/src/recorte.test.ts`
- Modify: `web/src/tipos.ts` (`Linha` + `pessoa`, `aberta_em`, `com_requisitante`, `situacao`, `concluida_em`, `lead`; `ListaCompras`; `ComQuem`; `Detalhe.com_quem`)
- Modify: `web/src/api.ts` (`listarCompras`)

**Interfaces:**
- Produces:
```ts
export type Fase = "" | "instrucao" | "licitacao" | "contrato" | "contratada" | "encerrada";
export type Tramitou = "" | "ate7" | "ate30" | "mais30" | "mais90";
export interface Recorte { periodo: number | null; fase: Fase; tramitou: Tramitou;
  secretaria: string; setorDemandante: string; setor: string; busca: string; soAtrasadas: boolean; }
export const RECORTE_INICIAL: Recorte;
export const PERIODOS: { dias: number | null; rotulo: string }[];
export function filtrar(linhas: Linha[], r: Recorte, exceto?: (keyof Recorte)[], hoje?: Date): Linha[];
export function porFase(linhas: Linha[]): Record<Exclude<Fase, "">, number>;
export interface SetorParado { setor: string; n: number; atrasadas: number; soma: number; pior: number; comRequisitante: boolean; }
export function porSetor(linhas: Linha[]): SetorParado[];
export function leadTime(linhas: Linha[]): { mediana: number; n: number } | null;
export function proximoPeriodo(p: number | null): number | null;
export function filtrosAtivos(r: Recorte): number;
export const listarCompras: () => Promise<ListaCompras>;   // em api.ts
```

- [ ] **Step 1: testes que falham** (`recorte.test.ts`), com um `linha(p)` igual ao de `ordenacao.test.ts` acrescido dos campos novos (`situacao: "andamento"`, `aberta_em` = hoje − 10 dias, etc.):
  - período 30 corta `aberta_em` de 40 dias atrás; `null` mantém tudo;
  - fase `""` só mostra `andamento`; `"licitacao"` só andamento em licitação; `"contratada"` só contratadas;
  - tramitou `ate7` mantém `quieto=3`, corta `quieto=20`; `mais90` só `quieto>90`; `quieto=null` sai em todos menos `""`;
  - busca ignora acento e caixa no objeto e no PA;
  - `exceto: ["setor"]` ignora o filtro de setor;
  - `porSetor` soma excesso, conta atrasadas (>=15), ordena pela soma, marca `comRequisitante`, ignora não-andamento;
  - **"porSetor ignora o próprio filtro de setor"**: com `setor = "A"`, `porSetor(filtrar(l, r, ["setor"]))` tem A e B;
  - `porFase` conta as cinco fases;
  - `leadTime` com 4 contratadas → `null`; com 5 → mediana correta;
  - `proximoPeriodo(30) === 90`, `proximoPeriodo(365) === null`;
  - `filtrosAtivos` não conta período nem fase.
- [ ] **Step 2:** `npx vitest run src/recorte.test.ts` → FAIL.
- [ ] **Step 3: implementação** — funções puras, `semAcento = (s) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()`, período por `Date.parse(aberta_em) >= hoje - dias*86400000`, mediana por ordenação simples.
- [ ] **Step 4:** `npx vitest run` → verde; `npx tsc -b` → sem erro.
- [ ] **Step 5: commit** `feat(web): recorte.ts com filtros e agregados da tela de compras`.

---

### Task 6: Tela "Compras abertas no período"

**Files:**
- Create: `web/src/componentes/Periodo.tsx`, `web/src/componentes/Regua.tsx`, `web/src/componentes/OndeParado.tsx`, `web/src/telas/Conferir.tsx`
- Modify: `web/src/telas/Gargalos.tsx` (reescrita sobre `listarCompras` + `recorte.ts`)
- Modify: `web/src/componentes/Filtros.tsx` (sai select de setor e de ano; entra select "Tramitou")
- Modify: `web/src/ordenacao.ts` (+ coluna `aberta`; `onde` mantém), `web/src/ordenacao.test.ts`
- Modify: `web/src/main.tsx` (rota interna para `Conferir`)
- Modify: `web/src/estilo.css`

**Interfaces:**
- Consumes: tudo de `recorte.ts`; `listarCompras`; `listarContratacoes({lista: "a_conferir"})` (existente).

- [ ] **Step 1:** teste de ordenação para a coluna `aberta` (texto ISO, nulo no fim) em `ordenacao.test.ts`; rodar → FAIL; implementar `case "aberta": return l.aberta_em;`; verde.
- [ ] **Step 2: componentes:**
  - `Periodo` — `role="radiogroup"`, um botão por `PERIODOS` com `aria-checked`.
  - `Regua` — barra flex com 5 segmentos `flex-grow` proporcionais à contagem (mínimo visível para contagem > 0), cada um botão `aria-pressed` com rótulo e número; clicar na fase ativa volta para `""`. Ao lado, a frase de lead time quando `leadTime` não é nulo.
  - `OndeParado` — lista `porSetor`: nome, `n` compras, `atrasadas`, `dur(soma)` "além do normal somados", "pior: dur(pior)", selo "com a requisitante"; top 5 e botão "ver todos os N setores"; clique alterna `setor`.
  - `Conferir` — tabela da fila de faxina (objeto, demandante, onde, PA, tramitou há, link 1Doc), botão voltar.
- [ ] **Step 3: `Gargalos.tsx`** — um `useEffect` busca `listarCompras()` uma vez (e `lerColeta`); estado `Recorte` com `RECORTE_INICIAL`; derivados:
  - `linhas = ordenar(filtrar(todas, r), coluna, desc)`
  - `fases = porFase(filtrar(todas, r, ["fase"]))`
  - `setores = porSetor(filtrar(todas, r, ["setor"]))`
  - `lead = leadTime(filtrar(todas, r, ["fase"]))`
  - barra lateral: `filtrar(todas, r, ["secretaria", "setorDemandante"])` só `andamento`.
  Topo: título "Compras abertas no período", `Periodo`, faixa de coleta. Tabela D6: Compra (objeto + linha fraca "PA · demandante"), Onde está (`onde` + linha fraca "setor · pessoa", selo "com a requisitante"; etapa "aguardando início" em itálico), Aberta em, Na etapa há, Além do normal, Tramitou há. Vazio: "Nenhuma compra aberta nos últimos N" + botão `ampliar para …` (`proximoPeriodo`). Rodapé: "N compras paradas há mais de 180 dias aguardam conferência →" abre `Conferir`. Marcador "piorou": `piorou`/`gravarFaixas` sobre as linhas `andamento` de `todas`, uma vez por carga.
- [ ] **Step 4:** `npx vitest run && npx tsc -b && npm run build` → verde.
- [ ] **Step 5: commit** `feat(web): tela de compras abertas no período, com régua de fases e onde está parado` (inclui `web/dist`).

---

### Task 7: Detalhe — "Com quem está"

**Files:**
- Modify: `web/src/telas/Contratacao.tsx`, `web/src/estilo.css`

- [ ] **Step 1:** bloco logo abaixo do cabeçalho quando `d.com_quem`: "Com quem está: **setor** · pessoa · desde dd/mm/aa (há Nd)"; "Último despacho — autor, dd/mm/aa:" + texto em bloco citado; `despacho_privado` → "o último despacho é sigiloso"; sem texto → só autor e data. Cabeçalho deixa de dizer "parado há" para compra concluída (usa `d.linha.onde`).
- [ ] **Step 2:** `npx tsc -b && npm run build`.
- [ ] **Step 3: commit** `feat(web): detalhe mostra com quem a compra está e o último despacho`.

---

### Task 8: Verificação no navegador, documentação e revisão

**Files:**
- Modify: `OPERACAO.md` (tabela de diagnóstico: "setor mudou depois de atualizar" é esperado; recoleta), `DIVIDA.md` (remove "Detalhe de contratação encerrada estoura 500" e "Ativa sem etapa não tem régua"; acrescenta "tramitação para vários destinos fica o último", "rota /api/contratacoes ficou só para a_conferir na tela — andamento/esquecidas sem consumidor, podar"), memória `painel-licitacao-mafra.md`.

- [ ] **Step 1:** subir `uvicorn` local com usuário de teste; Playwright em 1366×768 e 1920×1080: sem rolagem horizontal (`scrollWidth <= clientWidth`); período troca contagens; clicar fase e setor filtra e solta; resumo não encolhe com setor clicado; detalhe de uma compra mostra "com quem está"; período sem compra mostra o botão de ampliar; screenshots no scratchpad.
- [ ] **Step 2:** suíte completa Python + vitest + build.
- [ ] **Step 3:** documentação acima; commit `docs: operação e dívida do acompanhamento por abertura`.
- [ ] **Step 4:** revisão do branch inteiro por um revisor novo (code-review); corrigir o que for confirmado; merge em `master` por fast-forward.
