# Ranqueamento por excesso de dias — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trocar a métrica de urgência de razão (múltiplos do normal, que satura em 58% no topo) por excesso de dias, e separar a lista operacional das compras esquecidas em duas listas com ordenações próprias.

**Architecture:** Tudo em `consulta.py` (domínio de consulta desta aplicação) e na camada web. `cadeias.py` e `1doc_painel.py` ficam intocados: `razao` nasce no domínio compartilhado e o painel de parede a consome com faixas próprias. `consulta.para_linha` já recebe `dias_na_etapa` e `normal`, então calcula `excesso` sozinho.

**Tech Stack:** Python (FastAPI, Pydantic, pytest), TypeScript/React (Vitest, Vite) — nenhuma dependência nova.

## Global Constraints

- Comentário só quando o "porquê" não é óbvio; identificadores e comentários em português, seguindo o estilo já existente nos arquivos tocados.
- **`cadeias.py` e `1doc_painel.py` NÃO podem ser modificados.** Se alguma tarefa parecer exigir isso, pare e reporte: é sinal de que a fronteira da spec está errada.
- Nenhum token de cor novo: `age-0`..`age-3` continuam, só mudam os limiares que mapeiam para eles.
- Testes Python: pytest, seguindo o padrão de `tests/test_consulta.py` (fixture `cadeia(...)`) e `tests/test_api.py` (fixture `cliente`).
- Testes de frontend: Vitest só em lógica pura. Componentes não têm teste de renderização — verificação é `npm run build` + navegador.
- Bandas em intervalo semiaberto (`lo <= v < hi`): excesso de exatamente 15 dias cai em `age-1`.
- Spec completa: `docs/superpowers/specs/2026-08-03-ranqueamento-por-excesso-design.md`.

---

## Task 1: a métrica em `consulta.py`

**Files:**
- Modify: `consulta.py` (constantes `FAIXAS`/`LIMITE_ATRASO`, `_faixa`, novo `_excesso`, `para_linha`, `filtrar`, `ordenar`, `passagens`)
- Test: `tests/test_consulta.py`

**Interfaces:**
- Produces: `consulta._excesso(dias, normal) -> float | None`; `para_linha` devolve `"excesso"` no lugar de `"razao"`; `passagens()` devolve `excesso` no lugar de `razao` em cada passagem. Consumidos pelas Tasks 2 e 3.

`para_linha` e `passagens` mudam juntos de propósito: os dois usam as mesmas `FAIXAS`, e trocar só um deixaria o outro mapeando razão contra limiar de dias (razão 4,0 cairia em `age-0`), o que é pior que qualquer dos dois estados consistentes.

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_consulta.py`, a fixture `cadeia(...)` ganha controle de excesso via `dias`/`normal` (o parâmetro `razao` continua existindo porque `cadeias.carregar()` ainda o produz, mas `para_linha` deixa de lê-lo). Adicionar:

```python
def test_excesso_e_dias_alem_do_normal_da_etapa():
    l = consulta.para_linha(cadeia(1, dias=30, normal=7.5))
    assert l["excesso"] == 22.5


def test_excesso_tem_piso_em_zero_quando_o_processo_e_mais_rapido_que_a_mediana():
    # Mais rápido que o normal não é atraso negativo, é zero atraso.
    l = consulta.para_linha(cadeia(1, dias=3, normal=7.5))
    assert l["excesso"] == 0.0
    assert l["faixa"] == "age-0"


def test_excesso_e_nulo_sem_dias_ou_sem_mediana():
    assert consulta.para_linha(cadeia(1, dias=None, normal=7.5))["excesso"] is None
    assert consulta.para_linha(cadeia(1, dias=30, normal=None))["excesso"] is None
    assert consulta.para_linha(cadeia(1, dias=30, normal=None))["faixa"] is None


def test_faixa_usa_intervalo_semiaberto_nas_tres_fronteiras():
    # Exatamente na fronteira cai na banda de cima; um décimo abaixo, na de baixo.
    def faixa_de(excesso):
        return consulta.para_linha(cadeia(1, dias=excesso, normal=0.0))["faixa"]

    assert faixa_de(14.9) == "age-0"
    assert faixa_de(15.0) == "age-1"
    assert faixa_de(44.9) == "age-1"
    assert faixa_de(45.0) == "age-2"
    assert faixa_de(119.9) == "age-2"
    assert faixa_de(120.0) == "age-3"


def test_faixa_de_etapa_rapida_nao_estoura_mais_para_o_topo():
    # A armadilha que motivou a troca: "Publicação do Aviso de Dispensa" tem
    # mediana de 0,04 dia. Pela razão, 10 dias parado ali dava 20x — topo da
    # escala. Por excesso são 10 dias além do normal: atenção, não crítico.
    l = consulta.para_linha(cadeia(1, dias=10, normal=0.04))
    assert l["faixa"] == "age-0"
```

Trocar `test_filtrar_so_atrasadas_usa_o_limite_de_uma_vez_e_meia` por:

```python
def test_filtrar_so_atrasadas_corta_abaixo_de_quinze_dias_de_excesso():
    lista = [cadeia(1, dias=60, normal=0.0),    # 60d de excesso
             cadeia(2, dias=10, normal=0.0),    # 10d, abaixo do limite
             cadeia(3, dias=None, normal=None)] # sem sinal
    assert [c["id"] for c in consulta.filtrar(lista, so_atrasadas=True)] == [1]
```

Trocar `test_ordenar_por_faixa_e_depois_por_dias` e o teste de mediana ausente por:

```python
def test_ordenar_por_banda_e_depois_por_excesso():
    lista = [cadeia(1, dias=20, normal=0.0),    # age-1
             cadeia(2, dias=200, normal=0.0),   # age-3
             cadeia(3, dias=130, normal=0.0)]   # age-3, menor excesso
    assert [c["id"] for c in consulta.ordenar(lista)] == [2, 3, 1]


def test_ordenar_manda_quem_nao_tem_excesso_para_o_fim_pela_movimentacao():
    lista = [cadeia(1, dias=None, normal=None, quieto=80),
             cadeia(2, dias=20, normal=0.0),
             cadeia(3, dias=None, normal=None, quieto=3)]
    assert [c["id"] for c in consulta.ordenar(lista)] == [2, 3, 1]
```

Atualizar `test_para_linha_projeta_os_campos_da_tela`: a asserção `assert l["faixa"] == "age-2"` deixa de valer com os defaults da fixture (`dias=30, normal=7.5` → excesso 22,5 → `age-1`). Trocar para `assert l["faixa"] == "age-1"`.

Nos testes de `passagens`, trocar as asserções de `razao` por `excesso`:

- `test_passagens_colore_pela_razao_sobre_a_mediana_da_propria_etapa` → renomear para `test_passagens_colore_pelo_excesso_sobre_a_mediana_da_propria_etapa`; com `entrou 2026-07-01`, `saiu 2026-07-11` (10 dias) e `por_par={(44068,"Assinatura"): 1.0}`, esperar `excesso == 9.0` e `faixa == "age-0"`; o segundo caso (`normal=8.0`) esperar `excesso == 2.0` e `faixa == "age-0"`.
- `test_passagens_pisa_o_divisor_em_meio_dia_para_a_razao_nao_estourar` → **remover**. O piso de meio dia era um remendo para a razão não explodir com denominador pequeno; com excesso não há divisão e o problema não existe. Substituir por:

```python
def test_passagens_de_poucas_horas_numa_etapa_rapida_nao_vira_gargalo():
    # Sem divisão não há denominador para estourar: 6h numa etapa de 2,4min
    # são 0,25 dia de excesso, não 150x.
    eventos = [ev("X", "entrou", "2026-07-01 10:00:00"),
               ev("X", "saiu", "2026-07-01 16:00:00")]
    p = consulta.passagens(eventos, por_nome={"X": 0.0017}, hoje=HOJE)
    assert p[0]["dias"] == 0.25
    assert round(p[0]["excesso"], 4) == 0.2483
    assert p[0]["faixa"] == "age-0"
```

- `test_passagens_sem_mediana_de_referencia_fica_sem_cor` → trocar `p[0]["normal"] is None` (segue valendo) e acrescentar `assert p[0]["excesso"] is None`.
- `test_passagens_com_data_ilegivel_aparece_sem_duracao` → trocar `p[0]["razao"] is None` por `p[0]["excesso"] is None`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: falhas por `KeyError: 'excesso'` nos testes novos e nos de passagens.

- [ ] **Step 3: Implementar as constantes e os auxiliares**

Em `consulta.py`, substituir o bloco de `FAIXAS`/`LIMITE_ATRASO` (linhas 19-23) por:

```python
# Bandas de atraso, em DIAS além do normal da própria etapa. Intervalo
# semiaberto (lo <= v < hi): excesso de exatamente 15 dias cai em age-1.
#
# Era razão (múltiplos do normal) até 2026-08-03, e saturava: 58% das linhas
# caíam na faixa mais grave, com razão mediana de 35x contra um topo que
# começa em 6x. A causa é que muitas etapas têm mediana sub-diária (0,04 dia
# em "Publicação do Aviso de Dispensa"), e o divisor pequeno faz a razão
# explodir. Em dias além do normal o topo cai para 13% e o número vira frase
# de cobrança: "87 dias além do normal" se diz, "194x o normal" não.
#
# `1doc_painel.py` continua na escala de razão, com FAIXAS próprias: é outro
# contexto de uso (TV a quatro metros) e não foi verificado nesta rodada.
# Ver spec 2026-08-03-ranqueamento-por-excesso-design.md, Decisão 3.
FAIXAS = [(0.0, 15.0, "age-0"), (15.0, 45.0, "age-1"),
          (45.0, 120.0, "age-2"), (120.0, float("inf"), "age-3")]

# "só as atrasadas" começa na segunda banda.
LIMITE_ATRASO = 15.0
```

Substituir `_faixa` (linhas 100-106) por:

```python
def _faixa(excesso):
    if excesso is None:
        return None
    for lo, hi, token in FAIXAS:
        if lo <= excesso < hi:
            return token
    return "age-3"


def _excesso(dias, normal):
    """Dias além do normal da etapa, com piso em zero.

    Piso porque processo mais rápido que a mediana não tem atraso negativo,
    tem atraso zero. Sem `dias` ou sem `normal` devolve None: sem referência
    não se inventa urgência.
    """
    if dias is None or normal is None:
        return None
    return max(dias - normal, 0.0)
```

- [ ] **Step 4: Implementar em `para_linha`, `filtrar`, `ordenar` e `passagens`**

Em `para_linha`, calcular o excesso antes do dict e trocar as duas chaves:

```python
def para_linha(cadeia):
    """A projeção que a tela consome. Decide o que o Secretário vê."""
    p = cadeia["ponta"]
    elo = ROTULO_ELO.get(p.get("elo") or "", "?")
    etapa = p.get("etapa_atual") or "sem etapa registrada"
    origem = cadeia["raiz"].get("origem_setor")
    excesso = _excesso(cadeia["dias_na_etapa"], cadeia["normal"])
    return {
        "id": p["id_emissao"],
        "objeto": cadeia["raiz"].get("objeto") or "",
        "demandante": _curto(origem),
        "secretaria": secretaria_de(origem),
        "onde": f"{elo} · {etapa}",
        "elo": p.get("elo") or "",
        "ordem_elo": ORDEM_ELO.get(p.get("elo") or "", 9),
        "etapa": etapa,
        "setor": _curto(p.get("destino_setor")),
        "pa": f"{p.get('num')}/{p.get('ano')}",
        "dias": cadeia["dias_na_etapa"],
        "normal": cadeia["normal"],
        "quieto": cadeia["dias_sem_mover"],
        "excesso": excesso,
        "faixa": _faixa(excesso),
        "parcial": cadeia["parcial"],
        "irmaos": cadeia["irmaos_no_elo"],
    }
```

Em `filtrar`, trocar a linha do interruptor:

```python
        if so_atrasadas and (l["excesso"] is None or l["excesso"] < LIMITE_ATRASO):
            continue
```

Substituir `ordenar` por:

```python
def ordenar(lista):
    """Por banda de atraso e, dentro dela, por excesso.

    Dentro da banda a ordem é por excesso, não por dias parado: excesso é a
    grandeza ranqueada e é a que a tela mostra na coluna "Além do normal", então
    é ela que precisa descer monotonicamente para a tabela não se ler como
    quebrada. Quem não tem mediana de referência não tem banda e vai para o
    fim, ordenado pela movimentação mais recente.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    ordem = {tok: i for i, (_, _, tok) in enumerate(reversed(FAIXAS))}

    def chave(l):
        if l["excesso"] is None:
            return (99, l["quieto"] if l["quieto"] is not None else 10 ** 6)
        return (ordem[l["faixa"]], -l["excesso"])

    return sorted(linhas, key=chave)
```

Em `passagens`, no laço final, trocar o cálculo da razão por excesso:

```python
    for p in saida:
        normal = por_par.get((id_assunto, p["etapa"]), por_nome.get(p["etapa"]))
        d = _dias_entre(p["inicio"], p["fim"] or hoje)
        excesso = _excesso(d, normal)
        p.update(dias=d, normal=normal, excesso=excesso, faixa=_faixa(excesso))
    return saida
```

E atualizar o trecho da docstring de `passagens` que fala em razão, se houver, para falar em excesso.

- [ ] **Step 5: Rodar e ver passar**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: todos passam.

- [ ] **Step 6: Commit**

```bash
git add consulta.py tests/test_consulta.py
git commit -m "feat: urgencia medida em dias alem do normal, nao em multiplos"
```

---

## Task 2: os dois recortes em `consulta.py`

**Files:**
- Modify: `consulta.py` (`ativas_do_ciclo`, novas `esquecidas_no_funil`/`sem_rastreio`/`ordenar_por_abandono`, `resumo`)
- Test: `tests/test_consulta.py`

**Interfaces:**
- Consumes: `para_linha` (Task 1)
- Produces: `ativas_do_ciclo(cadeias)` (agora exigindo etapa); `esquecidas_no_funil(cadeias)`; `sem_rastreio(cadeias) -> int`; `ordenar_por_abandono(lista)`; `resumo(cadeias) -> {"em_andamento", "esquecidas", "sem_rastreio"}`. **`resumo` passa a receber cadeias cruas, não linhas projetadas** — mudança de contrato que a Task 3 consome.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_ativas_do_ciclo_exige_etapa_registrada():
    # Contrato sem etapa entra pela borda de `no_ciclo_de_compra`
    # (None != "Execução" é verdadeiro) e é um quarto da tela sem sinal
    # nenhum de urgência. A lista operacional existe para cobrar, e não há
    # o que cobrar num processo sem etapa.
    com = cadeia(1, etapa="Publicação")
    sem = cadeia(2, etapa=None)
    assert [c["ponta"]["id_emissao"] for c in consulta.ativas_do_ciclo([com, sem])] == [1]


def test_esquecidas_no_funil_pega_dormente_de_instrucao_e_licitacao():
    lista = [cadeia(1, estado="dormente", elo="instrucao"),
             cadeia(2, estado="dormente", elo="licitacao"),
             cadeia(3, estado="dormente", elo="contrato"),   # fora: sem rastreio
             cadeia(4, estado="ativa", elo="instrucao")]     # fora: não está parada
    ids = [c["ponta"]["id_emissao"] for c in consulta.esquecidas_no_funil(lista)]
    assert ids == [1, 2]


def test_esquecidas_inclui_quem_nao_tem_etapa_registrada():
    # Ao contrário da lista operacional: aqui a pergunta é "há quanto tempo
    # ninguém toca nisto", que não depende de etapa.
    lista = [cadeia(1, estado="dormente", elo="instrucao", etapa=None)]
    assert len(consulta.esquecidas_no_funil(lista)) == 1


def test_sem_rastreio_conta_o_dormente_fora_do_funil():
    lista = [cadeia(1, estado="dormente", elo="contrato"),
             cadeia(2, estado="dormente", elo="instrucao"),
             cadeia(3, estado="ativa", elo="contrato")]
    assert consulta.sem_rastreio(lista) == 1


def test_ordenar_por_abandono_usa_tempo_parado_nao_banda():
    lista = [cadeia(1, quieto=100, dias=200, normal=0.0),
             cadeia(2, quieto=900, dias=5, normal=0.0),
             cadeia(3, quieto=400, dias=None, normal=None)]
    assert [c["id"] for c in consulta.ordenar_por_abandono(lista)] == [2, 3, 1]


def test_resumo_conta_as_duas_listas_e_o_que_fica_de_fora():
    lista = [cadeia(1, estado="ativa", etapa="Publicação"),
             cadeia(2, estado="dormente", elo="instrucao"),
             cadeia(3, estado="dormente", elo="licitacao"),
             cadeia(4, estado="dormente", elo="contrato")]
    assert consulta.resumo(lista) == {
        "em_andamento": 1, "esquecidas": 2, "sem_rastreio": 1}
```

Remover `test_resumo_conta_o_total` (o contrato de `resumo` mudou) e ajustar `test_ativas_do_ciclo_descarta_dormente_e_fora_do_ciclo` se ele usar cadeia sem etapa.

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: `AttributeError` para `esquecidas_no_funil`/`sem_rastreio`/`ordenar_por_abandono` e falha de contrato em `resumo`.

- [ ] **Step 3: Implementar**

Substituir `ativas_do_ciclo` (linhas 115-116) por:

```python
# Os elos em que ainda há compra a destravar. Contrato já assinado é outra
# conversa, e execução está fora do escopo da coleta.
ELOS_DO_FUNIL = ("instrucao", "licitacao")


def ativas_do_ciclo(cadeias):
    """A lista operacional: no ciclo de compra, movimentada nos últimos 90
    dias, e com etapa registrada.

    O corte de etapa é o que mantém a lista acionável. `no_ciclo_de_compra`
    testa `etapa_atual != "Execução"`, e `None != "Execução"` é verdadeiro,
    então contrato sem etapa registrada entrava pela borda: 31 das 135 linhas,
    um quarto da tela sem sinal de urgência e sem nada a cobrar. Corrigido
    aqui, não no predicado de `cadeias.py`, porque aquele módulo é
    compartilhado com o painel de parede (spec, Decisão 3).
    """
    return [c for c in cadeias
            if c["estado"] == "ativa" and c["ciclo_compra"]
            and (c["ponta"] or {}).get("etapa_atual")]


def esquecidas_no_funil(cadeias):
    """Compras paradas no funil: ainda em instrução ou licitação, sem
    movimentação há mais de 90 dias.

    Lista própria, e não uma seção da operacional, porque a ação é outra: aqui
    não se cobra andamento, se decide se revive ou encerra. Dormente fora do
    funil fica de fora — 424 dos 678 dormentes são contrato sem etapa
    registrada, e não há o que cobrar num registro sem rastreio.
    """
    return [c for c in cadeias
            if c["ciclo_compra"] and c["estado"] == "dormente"
            and (c["ponta"] or {}).get("elo") in ELOS_DO_FUNIL]


def sem_rastreio(cadeias):
    """Quantas cadeias do ciclo ficam fora das duas listas.

    Não viram lista porque não há o que cobrar, mas viram número: um painel de
    gestão que esconde a própria lacuna é pior que nenhum painel
    (PRODUCT.md, princípio 2).
    """
    return sum(1 for c in cadeias
               if c["ciclo_compra"] and c["estado"] == "dormente"
               and (c["ponta"] or {}).get("elo") not in ELOS_DO_FUNIL)
```

Adicionar `ordenar_por_abandono` logo depois de `ordenar`:

```python
def ordenar_por_abandono(lista):
    """A ordem da lista de esquecidas: quem está parado há mais tempo primeiro.

    Não usa banda de excesso porque a pergunta é outra. Na lista operacional
    interessa quanto o processo passou do normal daquela etapa; aqui interessa
    há quanto tempo ninguém toca nele, e uma cadeia parada há três anos importa
    mais que uma parada há quatro meses mesmo que a etapa da segunda seja mais
    rápida.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    return sorted(linhas, key=lambda l: -(l["quieto"] or 0))
```

Substituir `resumo` por:

```python
def resumo(cadeias):
    """Contadores das abas e da linha de honestidade.

    Recebe cadeias cruas, não linhas projetadas: as três contagens são sobre o
    universo inteiro, independentes da lista aberta e de qualquer filtro, para
    o cabeçalho continuar dizendo quanto existe enquanto o usuário estreita a
    busca. O agrupamento por secretaria e por setor demandante segue no
    cliente, a partir do universo sem filtro que a tela já busca.
    """
    return {
        "em_andamento": len(ativas_do_ciclo(cadeias)),
        "esquecidas": len(esquecidas_no_funil(cadeias)),
        "sem_rastreio": sem_rastreio(cadeias),
    }
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: todos passam.

- [ ] **Step 5: Commit**

```bash
git add consulta.py tests/test_consulta.py
git commit -m "feat: separa lista operacional das compras esquecidas no funil"
```

---

## Task 3: camada API

**Files:**
- Modify: `api/esquemas.py` (`Linha`, `Resumo`)
- Modify: `api/rotas_contratacoes.py` (`listar`)
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `consulta.ativas_do_ciclo`, `esquecidas_no_funil`, `resumo`, `ordenar`, `ordenar_por_abandono` (Tasks 1-2)
- Produces: `GET /api/contratacoes?lista=andamento|esquecidas&q=&secretaria=&setor_demandante=&setor=&so_atrasadas=`; `Linha.excesso`; `Resumo{em_andamento, esquecidas, sem_rastreio}`. Consumido pela Task 4.

- [ ] **Step 1: Reescrever os testes**

Em `tests/test_api.py`, a fixture `cliente` precisa de uma cadeia dormente no funil para a lista B ter conteúdo. `_pa` já aceita `origem`; acrescentar um PA cuja `ultima_movimentacao` seja antiga. Adaptar a fixture:

```python
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    _pa(con, 2, "PMM-ADV-ADM - Procuradoria de Licitações", objeto="Asfalto",
        origem="PMM-SEDUC-C - Compras Educação")
    # Dormente no funil: alimenta a lista "esquecidas". A data antiga é o que
    # a coloca fora da janela de 90 dias.
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("H3", 3, None, 3, 2024, 43208, "Pregão Eletrônico", "instrucao",
         "Esquecida", "2024-01-01", "PMM-SMS - Secretaria de Saúde",
         "PMM-SADM-DGA-SCL-SAC - Central de Análise", "Recebido", 0,
         "Publicação", "2024-02-01 10:00:00", "2026-07-28 00:00:00"))
```

Trocar `test_lista_devolve_resumo_e_linhas` por:

```python
def test_lista_devolve_resumo_com_as_duas_contagens(cliente):
    d = cliente.get("/api/contratacoes").json()
    assert d["resumo"]["em_andamento"] == 2
    assert d["resumo"]["esquecidas"] == 1
    assert {l["secretaria"] for l in d["linhas"]} == {
        "Secretaria Municipal de Saúde", "Secretaria de Educação"}


def test_lista_esquecidas_devolve_universo_diferente(cliente):
    d = cliente.get("/api/contratacoes", params={"lista": "esquecidas"}).json()
    assert [l["objeto"] for l in d["linhas"]] == ["Esquecida"]


def test_linha_traz_excesso_no_lugar_da_razao(cliente):
    l = cliente.get("/api/contratacoes").json()["linhas"][0]
    assert "excesso" in l
    assert "razao" not in l
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_api.py -v`
Expected: falhas de campo ausente no schema e de parâmetro desconhecido.

- [ ] **Step 3: Implementar o esquema**

Em `api/esquemas.py`, na classe `Linha`, trocar:

```python
    razao: Optional[float] = None
```
por:
```python
    excesso: Optional[float] = None
```

E a classe `Resumo`:

```python
class Resumo(BaseModel):
    total: int
```
por:
```python
class Resumo(BaseModel):
    # Contagens do universo inteiro, não do filtrado: alimentam as abas e a
    # linha de honestidade do rodapé.
    em_andamento: int
    esquecidas: int
    sem_rastreio: int
```

Na classe `Passagem`, trocar `razao: Optional[float] = None` por `excesso: Optional[float] = None`.

- [ ] **Step 4: Implementar a rota**

Em `api/rotas_contratacoes.py`, substituir `listar` por:

```python
@rotas.get("/contratacoes", response_model=esquemas.ListaContratacoes)
def listar(request: Request, q: str = "", secretaria: str = "",
           setor_demandante: str = "", setor: str = "", so_atrasadas: bool = False,
           lista: str = "andamento"):
    todas = _espelho(request).cadeias()
    esquecidas = lista == "esquecidas"
    universo = (consulta.esquecidas_no_funil(todas) if esquecidas
                else consulta.ativas_do_ciclo(todas))
    linhas = _com_sinal(request, universo, [consulta.para_linha(c) for c in universo])
    filtradas = consulta.filtrar(
        linhas, q=q, secretaria=secretaria, setor_demandante=setor_demandante,
        setor=setor, so_atrasadas=so_atrasadas)
    # O resumo conta o universo inteiro, não o filtrado nem a lista aberta: o
    # cabeçalho tem que continuar dizendo quanto existe dos dois lados enquanto
    # o usuário estreita a busca.
    return esquemas.ListaContratacoes(
        resumo=consulta.resumo(todas),
        linhas=(consulta.ordenar_por_abandono(filtradas) if esquecidas
                else consulta.ordenar(filtradas)),
    )
```

- [ ] **Step 5: Rodar e ver passar**

Run: `python -m pytest tests/test_api.py -v`
Expected: todos passam.

- [ ] **Step 6: Commit**

```bash
git add api/esquemas.py api/rotas_contratacoes.py tests/test_api.py
git commit -m "feat: API expoe excesso e as duas listas"
```

---

## Task 4: tipos, cliente HTTP e ordenação do frontend

**Files:**
- Modify: `web/src/tipos.ts`, `web/src/api.ts`, `web/src/ordenacao.ts`
- Modify: `web/src/ordenacao.test.ts`, `web/src/agrupar.test.ts`, `web/src/visita.test.ts` (fixtures de `Linha`)

**Interfaces:**
- Consumes: a API da Task 3
- Produces: `Linha.excesso`; `Resumo` com três contadores; `FiltroConsulta.lista`; `Coluna` com `"excesso"` no lugar de `"normal"`. Consumidos pelas Tasks 5-6.

Este passo não compila sozinho até a Task 6 (`Gargalos.tsx` ainda referencia `resumo.total` e a coluna `"normal"`). Isso é esperado; a verificação de tipo do projeto volta ao verde no fim da Task 6.

- [ ] **Step 1: Implementar `tipos.ts`**

Na interface `Linha`, trocar `razao: number | null;` por `excesso: number | null;`.

Trocar a interface `Resumo` inteira por:

```ts
export interface Resumo {
  em_andamento: number;
  esquecidas: number;
  sem_rastreio: number;
}
```

Na interface `Passagem`, trocar `razao: number | null;` por `excesso: number | null;`.

- [ ] **Step 2: Implementar `api.ts`**

Em `FiltroConsulta`, acrescentar `lista?: string;`. Em `listarContratacoes`, acrescentar antes do `return`:

```ts
  if (f.lista && f.lista !== "andamento") p.set("lista", f.lista);
```

- [ ] **Step 3: Implementar `ordenacao.ts`**

Trocar o tipo e as duas referências a `"normal"`:

```ts
export type Coluna =
  | "objeto" | "demandante" | "onde" | "pa" | "dias" | "excesso" | "quieto";

export const DECRESCENTE_PRIMEIRO: Coluna[] = ["dias", "excesso", "quieto"];
```

E no `switch` de `valor`, trocar `case "normal": return l.normal;` por `case "excesso": return l.excesso;`.

- [ ] **Step 4: Ajustar as fixtures dos testes**

Em `web/src/ordenacao.test.ts`, `web/src/agrupar.test.ts` e `web/src/visita.test.ts`, a fixture `linha(...)` monta um `Linha` completo e tem `razao: 5`. Trocar por `excesso: 22.5` nas três.

- [ ] **Step 5: Rodar os testes de lógica pura**

Run: `cd web && npx vitest run`
Expected: 22 passam (Vitest usa esbuild e não faz checagem de tipo completa; o `tsc` só fecha no fim da Task 6).

- [ ] **Step 6: Commit**

```bash
git add web/src/tipos.ts web/src/api.ts web/src/ordenacao.ts web/src/ordenacao.test.ts web/src/agrupar.test.ts web/src/visita.test.ts
git commit -m "feat: tipos e cliente HTTP com excesso e parametro de lista"
```

---

## Task 5: rótulos da legenda e do filtro

**Files:**
- Modify: `web/src/componentes/Faixa.tsx`, `web/src/componentes/Filtros.tsx`

- [ ] **Step 1: Implementar `Faixa.tsx`**

Substituir o array `FAIXAS` e o comentário acima dele por:

```tsx
// Legenda das quatro bandas de atraso: a cor de "Além do normal" e da etapa
// reflete quantos dias o processo já passou da mediana daquela etapa. Os
// limiares numéricos vivem em consulta.py (FAIXAS); estes rótulos são texto
// de tela deste sistema, não vêm de nenhum endpoint.
const FAIXAS = [
  { tok: "age-0", rotulo: "até 15d além do normal" },
  { tok: "age-1", rotulo: "15 a 45d além" },
  { tok: "age-2", rotulo: "45 a 120d além" },
  { tok: "age-3", rotulo: "mais de 120d além" },
];
```

- [ ] **Step 2: Implementar `Filtros.tsx`**

Trocar o texto do botão de `só acima do normal` para `só as atrasadas`. O rótulo antigo prometia um corte que o limiar de 1,5× não entregava; o novo diz o que o filtro faz (excesso ≥ 15 dias).

- [ ] **Step 3: Commit**

```bash
git add web/src/componentes/Faixa.tsx web/src/componentes/Filtros.tsx
git commit -m "feat: legenda e filtro falam em dias alem do normal"
```

---

## Task 6: abas, coluna "Além do normal" e linha de honestidade

**Files:**
- Modify: `web/src/telas/Gargalos.tsx`
- Modify: `web/src/estilo.css` (estilo das abas e da linha de rodapé)

**Interfaces:**
- Consumes: tudo das Tasks 4-5

A coluna nova não é enfeite: o `PRODUCT.md` exige que "a escala de idade nunca é o único canal: dias sempre aparecem como número". Com o excesso virando a escala, ele precisa aparecer como número — hoje a tabela mostra "Normal" (a mediana), que só servia como base para o leitor calcular o excesso de cabeça. A coluna "Normal" dá lugar a "Além do normal"; a mediana continua visível por passagem na tela de detalhe.

- [ ] **Step 1: Estado da lista e contadores**

Em `Gargalos.tsx`, adicionar ao estado, junto dos outros filtros:

```tsx
  const [lista, setLista] = useState("andamento");
```

No efeito do universo (a busca sem filtro que alimenta barra lateral e chips), passar a lista e **não gravar o histórico de faixas quando a lista for a de esquecidas**:

```tsx
  useEffect(() => {
    listarContratacoes({ lista }).then((d) => {
      setUniverso(d.linhas);
      // O marcador "piorou" é da lista operacional. Gravar as faixas da lista
      // de esquecidas por cima apagaria o histórico dela e faria metade da
      // tela parecer nova na visita seguinte.
      if (lista === "andamento") {
        setPioraram(piorou(d.linhas, lerFaixas()));
        gravarFaixas(d.linhas);
      }
    }).catch((e) => seExpirouReabreLogin(e, aoPedirLogin));
  }, [lista, aoPedirLogin]);
```

No efeito da busca filtrada, acrescentar `lista` ao objeto e ao array de dependências:

```tsx
      listarContratacoes({ q: busca, secretaria, setorDemandante, setor,
                           so_atrasadas: soAtrasadas, lista })
```
```tsx
  }, [busca, secretaria, setorDemandante, setor, soAtrasadas, lista, aoPedirLogin]);
```

Em `limparTudo`, **não** resetar `lista`: a aba é navegação, não filtro, e "limpar filtros" não deve jogar o usuário para outra lista.

- [ ] **Step 2: Cabeçalho e abas**

Trocar o bloco `<div className="topo-meta">` para usar o contador da aba ativa:

```tsx
        <div className="topo-meta">
          <span className="faixa-coleta" data-velho={alertaColeta ? "" : undefined}>
            {textoColeta}
          </span>
          <span className="total-contratacoes">
            {lista === "esquecidas"
              ? `${dados?.resumo.esquecidas ?? 0} paradas há mais de 90 dias`
              : `${dados?.resumo.em_andamento ?? 0} contratações em andamento`}
          </span>
        </div>
```

Logo no início de `<div className="conteudo">`, antes do `<Filtros …>`, inserir as abas:

```tsx
          <div className="abas" role="tablist">
            <button type="button" role="tab" className="aba"
                    aria-selected={lista === "andamento"}
                    onClick={() => setLista("andamento")}>
              Em andamento <b>{dados?.resumo.em_andamento ?? 0}</b>
            </button>
            <button type="button" role="tab" className="aba"
                    aria-selected={lista === "esquecidas"}
                    onClick={() => setLista("esquecidas")}>
              Esquecidas <b>{dados?.resumo.esquecidas ?? 0}</b>
            </button>
          </div>
```

- [ ] **Step 3: Coluna "Além do normal"**

No array de cabeçalhos, trocar a entrada `["normal", "Normal", "num"]` por `["excesso", "Além do normal", "num"]`.

No corpo da tabela, trocar a célula `<td className="num">{dur(l.normal)}</td>` por:

```tsx
                        <td className="num dias" style={{ ["--cor" as string]: cor }}>
                          {dur(l.excesso)}
                        </td>
```

E no bloco de esqueleto, a linha correspondente continua igual (já é um `<td className="num">` com barra genérica).

- [ ] **Step 4: Linha de honestidade**

Logo depois do bloco de "Nenhuma contratação com esses filtros", acrescentar:

```tsx
          {dados && dados.resumo.sem_rastreio > 0 && (
            <p className="rodape-cobertura">
              {dados.resumo.sem_rastreio} contratos parados sem etapa registrada
              não entram em nenhuma das duas listas: sem etapa não há o que cobrar.
            </p>
          )}
```

- [ ] **Step 5: Estilo das abas e do rodapé**

Em `web/src/estilo.css`, acrescentar antes do bloco de `.grupos`:

```css
/* Abas de lista: navegação entre dois universos com ações diferentes
   (cobrar andamento / decidir se revive), não um filtro a mais. Por isso
   ficam acima dos filtros e fora do contador de "limpar N filtros". */
.abas { display: flex; gap: 0.25rem; border-bottom: 1px solid var(--linha);
  margin-top: 1rem; }
.aba { padding: 0.5rem 0.9rem; border: 0; background: none; font: inherit;
  font-size: 0.95rem; color: var(--tinta-fraca); cursor: pointer;
  border-bottom: 2px solid transparent; margin-bottom: -1px;
  transition: color 150ms ease-out, border-color 150ms ease-out; }
.aba:hover { color: var(--tinta); }
.aba b { font-variant-numeric: tabular-nums; margin-left: 0.3rem; }
.aba[aria-selected="true"] { color: var(--tinta); font-weight: 600;
  border-bottom-color: var(--marca); }
.aba:focus-visible { outline: 2px solid var(--marca); outline-offset: -2px; }
.rodape-cobertura { margin-top: 2rem; padding-top: 0.8rem;
  border-top: 1px solid var(--superficie); font-size: 0.85rem;
  color: var(--tinta-fraca); }
```

- [ ] **Step 6: Rodar e ver passar**

Run: `cd web && npx vitest run && npm run lint && npm run build`
Expected: 22 testes passam, lint sai 0, `tsc -b && vite build` sem erro. Este é o ponto em que o projeto volta a compilar inteiro depois da Task 4.

- [ ] **Step 7: Commit**

```bash
git add web/src/telas/Gargalos.tsx web/src/estilo.css
git commit -m "feat: abas das duas listas, coluna Alem do normal e linha de cobertura"
```

---

## Task 7: corrigir o `COBERTURA_DO_PAINEL.md`

**Files:**
- Modify: `COBERTURA_DO_PAINEL.md`

O documento foi escrito em 2026-08-03 e afirma que "678 de 813 cadeias genuinamente abertas (83%) estão invisíveis". O número está certo e a moldura engana: 424 das 678 são elo `contrato` e 443 não têm etapa registrada. O número acionável é 254. Deixar a afirmação antiga é pior que não ter o documento, porque é ele que o próximo leitor usa para decidir.

- [ ] **Step 1: Reescrever a seção 3**

Substituir tudo entre o título `## 3. A resposta direta: não, nem todo processo de compra ativo aparece` e o título `## 4. Outras razões, menor impacto, pela ordem` por:

```markdown
"Ativo" no código não quer dizer "processo aberto, ainda em andamento" — quer
dizer **"alguém mexeu nele nos últimos 90 dias"**. São coisas diferentes, mas a
diferença é menor do que uma versão anterior deste documento afirmava.

Das 813 cadeias abertas no ciclo de compra, 678 estavam paradas há mais de 90
dias. Decompondo esse grupo:

| Dormentes no ciclo de compra | Quantidade | O que são |
|---|---|---|
| Elo `contrato` | **424** | contrato já assinado, registro parado; 443 do grupo todo não têm etapa registrada |
| **Elo instrução ou licitação** | **254** | **compra parada no funil, acionável** |

**O número acionável é 254, não 678.** Uma versão anterior desta seção dizia
"678 cadeias genuinamente abertas invisíveis (83%)". O número estava certo e a
moldura enganava: a maior parte é contrato velho sem etapa registrada, sobre o
qual não há o que cobrar. Das 254 que sobram, 226 têm etapa registrada,
a mediana de tempo parado é de **312 dias**, a pior tem **977**, e 39 foram
abertas em 2026.

**Desde a rodada de 2026-08-04, essas 254 não estão mais invisíveis:** elas têm
aba própria ("Esquecidas"), separada da lista operacional porque a ação é
outra — não se cobra andamento, se decide se revive ou encerra. Os 424
contratos sem rastreio aparecem como contagem no rodapé, não como lista: sem
etapa registrada não há o que cobrar. Ver
`docs/superpowers/specs/2026-08-03-ranqueamento-por-excesso-design.md`.

A régua de 90 dias continua existindo, agora como a fronteira entre as duas
listas em vez de um corte que apaga.
```

- [ ] **Step 2: Atualizar a frase final**

Substituir o parágrafo inteiro da seção `## Em uma frase` por:

```markdown
O painel busca por **assunto do processo**, não por setor, porque setor muda e
assunto não — e isso funciona bem para o que captura. Os pontos cegos que
sobram são dois, e nenhum é o que este documento afirmava na primeira versão:
os **424 contratos parados sem etapa registrada**, que nenhum dado disponível
permite rastrear, e a **lista de `id_assunto`**, curada à mão e sem confirmação
formal de cobrir todas as secretarias.
```

- [ ] **Step 3: Commit**

```bash
git add COBERTURA_DO_PAINEL.md
git commit -m "docs: corrige a decomposicao das cadeias dormentes"
```

---

## Task 8: verificação final

**Files:**
- Modify: `web/dist/` (rebuild), `DIVIDA.md`

- [ ] **Step 1: Suíte inteira**

Run: `python -m pytest -q` e, em `web/`, `npx vitest run && npm run lint && npm run build`
Expected: verde nos quatro.

- [ ] **Step 2: Contraste**

Run: `python verifica_contraste_web.py`
Expected: `TODOS OS PARES PASSAM`. Nenhum token novo foi criado nesta rodada (as bandas mudaram de limiar, não de cor), então este passo é confirmação, não descoberta. Se falhar, algo fora do escopo mudou.

- [ ] **Step 3: Conferir no navegador**

```bash
python -m uvicorn api.main:app --port 8000
```

O servidor **precisa ser reiniciado** se já estiver rodando: mudanças em Python não recarregam sozinhas, e o schema mudou.

Conferir em 1366×768 e 1920×1080, logando com uma conta existente:

- A aba "Em andamento" mostra ~104 linhas (não mais 135) e a distribuição de cor deixou de ser dominada por vermelho: contar quantas linhas estão em `age-3` e confirmar que é minoria, não maioria.
- Nenhuma linha "sem etapa registrada" sobrou na aba "Em andamento".
- A coluna "Além do normal" aparece no lugar de "Normal", com número e cor, e desce monotonicamente dentro de cada bloco de cor.
- A aba "Esquecidas" mostra ~254 linhas, ordenadas por "Mexeu há" decrescente, e a primeira tem centenas de dias.
- Trocar de aba não zera os filtros nem a secretaria selecionada; "limpar N filtros" não muda a aba.
- O rodapé mostra a contagem de contratos sem etapa registrada.
- A legenda fala em dias além do normal, e o botão diz "só as atrasadas".
- Nenhuma rolagem horizontal nas duas resoluções (a coluna trocou de nome, não aumentou a contagem).

- [ ] **Step 4: Reconstruir o `web/dist`**

Run: `cd web && npm run build`
Produção serve `web/dist`, não `web/src`: sem isso o deploy continua mostrando a escala antiga.

- [ ] **Step 5: Atualizar o `DIVIDA.md`**

Substituir a seção `## Duplicação que já divergiu uma vez` inteira por:

```markdown
## Duas métricas de urgência, de propósito

**`consulta.py` e `1doc_painel.py` deixaram de medir a mesma coisa.** Até
2026-08-03 os dois usavam razão (múltiplos da mediana da etapa) e divergiam
só nos rótulos. Desde a rodada de 2026-08-04, esta aplicação mede **dias além
do normal** e o painel de parede continua em razão.

A troca foi feita porque a razão saturava: 58% das linhas caíam na faixa mais
grave, com mediana de 35× contra um topo de escala que começa em 6×, porque
muitas etapas têm mediana sub-diária e o divisor pequeno faz a razão explodir.
O painel de parede não foi migrado junto porque é outro contexto de uso (TV a
quatro metros, sem interação) e não foi verificado nesta rodada: migrar às
cegas trocaria um problema medido por um não medido. Ver
`docs/superpowers/specs/2026-08-03-ranqueamento-por-excesso-design.md`,
Decisão 3.

Consequência: os rótulos das faixas seguem existindo em três lugares
(`consulta.py`, `1doc_painel.py`, `web/src/componentes/Faixa.tsx`), e agora
dois deles descrevem grandezas diferentes. Quem for unificar precisa verificar
o painel de parede no contexto dele antes, não só copiar os limiares.
```

Acrescentar, na seção de verificação no navegador, uma linha nova com o que o Step 3 mostrou de fato: as contagens observadas nas duas abas e a proporção real de `age-3` na aba "Em andamento" (o número medido no navegador, não o previsto por este plano).

- [ ] **Step 6: Commit**

```bash
git add web/dist DIVIDA.md
git commit -m "build: reconstroi dist e registra a divergencia de metrica entre os dois paineis"
```
