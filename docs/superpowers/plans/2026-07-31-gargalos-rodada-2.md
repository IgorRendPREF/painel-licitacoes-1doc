# Segunda rodada da tela de gargalos — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tornar a lista de gargalos ordenável e navegável por setor, e a tela de detalhe legível como hierarquia de PAs com o tempo de cada passagem visível.

**Architecture:** Todo conhecimento de domínio continua em Python (`cadeias.py`, `consulta.py`); o navegador recebe números e faixas prontas e só arruma pixel. As três adições de API existem porque o cliente não pode deduzir domínio: ordem do fluxo, pai de cada PA, e passagens emparelhadas. No frontend, tudo que tem lógica vira função pura testada no Vitest; componente só renderiza.

**Tech Stack:** Python 3.12 · FastAPI · Pydantic v2 · SQLite (somente leitura) · pytest · React 19 · TypeScript · Vite · Vitest.

**Spec:** `docs/superpowers/specs/2026-07-31-gargalos-rodada-2-design.md`

## Global Constraints

- **Nenhuma dependência nova**, Python ou npm. Sem Tailwind, sem biblioteca de tabela, sem componente de árvore.
- **Nenhuma quarta cópia de domínio.** Limiar, ordem de elo e rótulo de faixa moram em Python. O `DIVIDA.md` já registra três cópias dos rótulos de faixa e duas já divergiram.
- **Português em código, comentário, teste e tela.** Nomes de função e variável em português, como o resto do repositório.
- **Comentário explica o porquê, não o quê.** É o padrão do repositório; um comentário que reafirma a linha abaixo é ruído.
- **Mensagem de commit sem acento no assunto**, prefixo `feat:`/`fix:`/`refactor:`/`test:`/`docs:`, corpo em português normal. Rodapé:
  ```
  Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>
  ```
- **Comandos**: `python -m pytest -q` na raiz · `npx vitest run` dentro de `web/` · `npm run build` dentro de `web/` · `python verifica_contraste_claro.py` na raiz.
- **Windows:** os testes rodam com `PYTHONIOENCODING=utf-8` no ambiente quando a saída tem acento.
- **`web/dist` é versionado.** Toda tarefa que mexe em `web/src` termina com `npm run build` antes do commit, e o `dist` entra no mesmo commit.

---

### Task 1: `ordem_elo` na Linha

A posição do elo no fluxo, para o navegador ordenar "Onde está" sem saber que Instrução vem antes de Licitação.

**Files:**
- Modify: `consulta.py:1-24` (import), `consulta.py:62-84` (`para_linha`)
- Modify: `api/esquemas.py:26-43` (`Linha`)
- Modify: `web/src/tipos.ts:3-21` (`Linha`)
- Test: `tests/test_consulta.py`

**Interfaces:**
- Consumes: `cadeias.ORDEM_ELO` (`{"instrucao": 0, "licitacao": 1, "contrato": 2, "execucao": 3, "": 9}`), já existente em `cadeias.py:13`.
- Produces: `consulta.para_linha(cadeia)["ordem_elo"] -> int`; campo `ordem_elo: int` no JSON de cada linha.

- [ ] **Step 1: Escrever o teste que falha**

Em `tests/test_consulta.py`, ao lado de `test_para_linha_projeta_os_campos_da_tela`:

```python
def test_para_linha_traz_a_posicao_do_elo_no_fluxo():
    # O navegador ordena "Onde está" por este número: sem ele, o TypeScript
    # precisaria saber que Instrução vem antes de Licitação, e viraria a
    # quarta cópia de conhecimento de domínio duplicado.
    assert consulta.para_linha(cadeia(1, elo="instrucao"))["ordem_elo"] == 0
    assert consulta.para_linha(cadeia(2, elo="licitacao"))["ordem_elo"] == 1
    assert consulta.para_linha(cadeia(3, elo="contrato"))["ordem_elo"] == 2


def test_para_linha_manda_elo_desconhecido_para_o_fim_da_ordem():
    c = cadeia(4)
    c["ponta"]["elo"] = None
    assert consulta.para_linha(c)["ordem_elo"] == 9
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_consulta.py -q -k ordem_elo`
Expected: FAIL com `KeyError: 'ordem_elo'`.

- [ ] **Step 3: Implementar**

Em `consulta.py`, logo abaixo de `import unicodedata`:

```python
from cadeias import ORDEM_ELO
```

Em `para_linha`, dentro do dict devolvido, logo depois de `"elo": p.get("elo") or "",`:

```python
        "ordem_elo": ORDEM_ELO.get(p.get("elo") or "", 9),
```

Em `api/esquemas.py`, na classe `Linha`, depois de `elo: str`:

```python
    # Posição do elo no fluxo. O cliente ordena por este número sem saber o
    # que ele significa; a ordem em si mora em cadeias.ORDEM_ELO.
    ordem_elo: int = 9
```

Em `web/src/tipos.ts`, na interface `Linha`, depois de `elo: string;`:

```ts
  ordem_elo: number;
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q` e, em `web/`, `npm run build`
Expected: pytest verde; build sem erro de tipo.

- [ ] **Step 5: Commit**

```bash
git add consulta.py api/esquemas.py web/src/tipos.ts web/dist tests/test_consulta.py
git commit -m "feat: linha carrega a posicao do elo no fluxo"
```

---

### Task 2: `id_emissao_base` no Membro

Sem o pai de cada PA, não há hierarquia possível na tela de detalhe: hoje a ordem dos membros é convenção implícita da busca em largura.

**Files:**
- Modify: `api/esquemas.py:73-82` (`Membro`)
- Modify: `api/rotas_contratacoes.py:83-88` (construção do `Membro`)
- Modify: `web/src/tipos.ts:51-55` (`Membro`)
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `p["id_emissao_base"]`, coluna já existente na tabela `pa` e já lida por `SELECT *` em `cadeias.montar_cadeias`.
- Produces: campo `id_emissao_base: int | null` em cada membro do `/api/contratacoes/{id}`.

- [ ] **Step 1: Escrever o teste que falha**

Em `tests/test_api.py`, depois de `test_detalhe_traz_a_cadeia_com_as_etapas`:

```python
def test_detalhe_diz_quem_gerou_cada_pa(tmp_path):
    # A tela desenha a hierarquia com este campo. O PA 3 nasceu do PA 1.
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central", elo="instrucao")
    _pa(con, 3, "PMM-SADM-DGA-SCL-SAC - Central", elo="licitacao", base=1)
    con.commit()
    con.close()
    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))

    d = c.get("/api/contratacoes/3").json()
    por_id = {m["id_emissao"]: m for m in d["membros"]}
    assert por_id[1]["id_emissao_base"] is None
    assert por_id[3]["id_emissao_base"] == 1
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_api.py -q -k gerou_cada_pa`
Expected: FAIL com `KeyError: 'id_emissao_base'`.

- [ ] **Step 3: Implementar**

Em `api/esquemas.py`, na classe `Membro`, depois de `id_emissao: Optional[int] = None`:

```python
    # Quem gerou este PA. É o que permite a tela desenhar a hierarquia; sem
    # ele, a ordem da lista é convenção implícita que o cliente não conhece.
    id_emissao_base: Optional[int] = None
```

Em `api/rotas_contratacoes.py`, na construção do `Membro`, na mesma linha do `id_emissao`:

```python
            id_emissao=p.get("id_emissao"),
            id_emissao_base=p.get("id_emissao_base"),
```

Em `web/src/tipos.ts`, na interface `Membro`:

```ts
export interface Membro {
  id_emissao: number | null; id_emissao_base: number | null; pa: string;
  assunto: string; elo: string; situacao: string; setor: string;
  etapa_atual: string | null; ultima_movimentacao: string | null; etapas: Etapa[];
}
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q` e, em `web/`, `npm run build`
Expected: verde nos dois.

- [ ] **Step 5: Commit**

```bash
git add api/esquemas.py api/rotas_contratacoes.py web/src/tipos.ts web/dist tests/test_api.py
git commit -m "feat: detalhe diz qual PA gerou qual"
```

---

### Task 3: `consulta.passagens()` — o emparelhamento

O ponto mais delicado do trabalho. O 1Doc grava evento (`entrou`, `saiu`), não permanência; emparelhar é regra de domínio e mora em `consulta.py`, testada, com a camada `api/` só serializando.

**Files:**
- Modify: `cadeias.py:25-35` (extrair `quando` de `dias_desde`)
- Modify: `consulta.py` (nova função `passagens` e helper `_dias_entre`)
- Test: `tests/test_consulta.py`, `tests/test_cadeias.py`

**Interfaces:**
- Consumes: `cadeias.ORDEM_ELO` (Task 1), linhas de evento com as chaves `etapa`, `tipo`, `data_hora`, `setor`, `usuario` — é o que `Espelho.etapas_de(hash)` devolve (`sqlite3.Row`, indexável por nome como dict).
- Produces:
  - `cadeias.quando(texto) -> datetime | None`
  - `consulta.passagens(eventos, id_assunto=None, por_par=None, por_nome=None, hoje=None) -> list[dict]`, cada dict com as chaves `etapa: str`, `setor: str`, `usuario: str`, `inicio: str`, `fim: str | None`, `dias: float | None`, `normal: float | None`, `razao: float | None`, `faixa: str | None`.

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_cadeias.py`, junto dos testes de `dias_desde`:

```python
def test_quando_le_os_dois_formatos_e_devolve_none_no_ilegivel():
    assert cadeias.quando("2026-07-26 10:00:00").hour == 10
    assert cadeias.quando("2026-07-26").day == 26
    assert cadeias.quando("26/07/2026") is None
    assert cadeias.quando(None) is None
```

Em `tests/test_consulta.py`, no fim do arquivo:

```python
from datetime import datetime


def ev(etapa, tipo, data_hora, setor="Setor", usuario="Fulano"):
    return {"etapa": etapa, "tipo": tipo, "data_hora": data_hora,
            "setor": setor, "usuario": usuario}


HOJE = datetime(2026, 7, 31, 12, 0, 0)


def test_passagens_emparelha_entrou_e_saiu_numa_linha_so():
    # O 1Doc grava dois eventos por transição, com o mesmo horário. Quem lê a
    # tela quer saber onde o tempo foi, e isso é o par, não o evento.
    p = consulta.passagens([
        ev("Análise", "entrou", "2026-07-01 10:00:00"),
        ev("Análise", "saiu", "2026-07-04 10:00:00"),
        ev("Dotação", "entrou", "2026-07-04 10:00:00"),
        ev("Dotação", "saiu", "2026-07-05 10:00:00"),
    ], hoje=HOJE)
    assert [x["etapa"] for x in p] == ["Análise", "Dotação"]
    assert p[0]["inicio"] == "2026-07-01 10:00:00"
    assert p[0]["fim"] == "2026-07-04 10:00:00"
    assert p[0]["dias"] == 3.0
    assert p[1]["dias"] == 1.0


def test_passagens_conta_a_etapa_atual_ate_agora():
    p = consulta.passagens([ev("Assinatura", "entrou", "2026-07-21 12:00:00")],
                           hoje=HOJE)
    assert p[0]["fim"] is None
    assert p[0]["dias"] == 10.0


def test_passagens_com_data_ilegivel_aparece_sem_duracao():
    # Some da tela seria pior: o processo passou por ali, e o registro ruim é
    # do 1Doc. A tela mostra a passagem e cala sobre o tempo.
    p = consulta.passagens([ev("Análise", "entrou", "26/07/2026"),
                            ev("Análise", "saiu", "2026-07-28 10:00:00")],
                           hoje=HOJE)
    assert len(p) == 1
    assert p[0]["dias"] is None
    assert p[0]["razao"] is None
    assert p[0]["faixa"] is None


def test_passagens_colore_pela_razao_sobre_a_mediana_da_propria_etapa():
    # 10 dias numa etapa cuja mediana é 1 é grave; 10 dias numa de mediana 8
    # é normal. A escala é a mesma da lista.
    eventos = [ev("Assinatura", "entrou", "2026-07-01 12:00:00"),
               ev("Assinatura", "saiu", "2026-07-11 12:00:00")]
    grave = consulta.passagens(eventos, id_assunto=44068,
                               por_par={(44068, "Assinatura"): 1.0}, hoje=HOJE)
    assert grave[0]["normal"] == 1.0
    assert grave[0]["razao"] == 10.0
    assert grave[0]["faixa"] == "age-3"

    normal = consulta.passagens(eventos, id_assunto=44068,
                                por_par={(44068, "Assinatura"): 8.0}, hoje=HOJE)
    assert normal[0]["faixa"] == "age-0"


def test_passagens_cai_para_a_mediana_do_nome_quando_o_par_nao_tem_amostra():
    eventos = [ev("Assinatura", "entrou", "2026-07-01 12:00:00"),
               ev("Assinatura", "saiu", "2026-07-03 12:00:00")]
    p = consulta.passagens(eventos, id_assunto=99, por_par={},
                           por_nome={"Assinatura": 2.0}, hoje=HOJE)
    assert p[0]["normal"] == 2.0


def test_passagens_sem_mediana_de_referencia_fica_sem_cor():
    p = consulta.passagens([ev("Etapa nova", "entrou", "2026-07-01 12:00:00"),
                            ev("Etapa nova", "saiu", "2026-07-30 12:00:00")],
                           hoje=HOJE)
    assert p[0]["dias"] == 29.0
    assert p[0]["normal"] is None
    assert p[0]["faixa"] is None       # sem referência não se inventa cor


def test_passagens_ignora_saida_sem_entrada_correspondente():
    p = consulta.passagens([ev("Órfã", "saiu", "2026-07-01 12:00:00"),
                            ev("Análise", "entrou", "2026-07-01 12:00:00")],
                           hoje=HOJE)
    assert [x["etapa"] for x in p] == ["Análise"]


def test_passagens_de_pa_sem_evento_e_lista_vazia():
    assert consulta.passagens([], hoje=HOJE) == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_consulta.py tests/test_cadeias.py -q -k "passagens or quando"`
Expected: FAIL com `AttributeError: module 'consulta' has no attribute 'passagens'` e `... 'cadeias' has no attribute 'quando'`.

- [ ] **Step 3: Implementar em `cadeias.py`**

Substituir `dias_desde` (linhas 25-35) por:

```python
def quando(texto):
    """Data do banco -> datetime, ou None se ilegível.

    O 1Doc já entregou data fora do formato, e nenhuma tela pode cair por
    isso. Regra de leitura de data do sistema inteiro: quem precisar de data,
    passa por aqui.
    """
    if isinstance(texto, datetime):
        return texto
    t = str(texto or "").strip()
    for fmt, corte in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(t[:corte], fmt)
        except ValueError:
            continue
    return None


def dias_desde(texto, hoje):
    """Dias inteiros entre `texto` e `hoje`. None se a data não for legível."""
    d = quando(texto)
    return max((hoje - d).days, 0) if d else None
```

- [ ] **Step 4: Implementar em `consulta.py`**

Trocar o import do topo por:

```python
from cadeias import ORDEM_ELO, quando
```

E acrescentar no fim do arquivo:

```python
def _dias_entre(inicio, fim):
    """Dias fracionários entre duas datas do banco. None se alguma não lê.

    Fracionário porque a maioria das passagens fecha no mesmo dia: em dias
    inteiros, quase tudo viraria zero.
    """
    a, b = quando(inicio), quando(fim)
    if a is None or b is None:
        return None
    return max((b - a).total_seconds() / 86400.0, 0.0)


def passagens(eventos, id_assunto=None, por_par=None, por_nome=None, hoje=None):
    """Emparelha os eventos de etapa de um PA em passagens, com duração e faixa.

    O 1Doc grava evento, não permanência: uma linha `entrou` numa etapa e uma
    `saiu` da anterior, com o mesmo horário. Lido cru, o leitor tem que fazer a
    subtração de cabeça para saber onde o processo ficou preso — que é
    exatamente a pergunta da tela.

    A passagem ainda aberta é a etapa atual: conta até agora, e é a única sem
    `fim`. Uma `saiu` sem `entrou` correspondente é ignorada: não dá para dizer
    quanto tempo durou algo cujo começo não foi registrado.
    """
    hoje = hoje or datetime.now()
    por_par = por_par or {}
    por_nome = por_nome or {}

    abertas, saida = {}, []
    for e in eventos:
        nome = e["etapa"]
        if e["tipo"] == "entrou":
            p = {"etapa": nome, "setor": e["setor"] or "",
                 "usuario": e["usuario"] or "", "inicio": e["data_hora"],
                 "fim": None}
            abertas[nome] = p
            saida.append(p)
        elif nome in abertas:
            abertas.pop(nome)["fim"] = e["data_hora"]

    for p in saida:
        normal = por_par.get((id_assunto, p["etapa"]), por_nome.get(p["etapa"]))
        d = _dias_entre(p["inicio"], p["fim"] or hoje)
        razao = (d / max(normal, 0.5)
                 if d is not None and normal is not None else None)
        p.update(dias=d, normal=normal, razao=razao, faixa=_faixa(razao))
    return saida
```

E, no topo de `consulta.py`, acrescentar `from datetime import datetime` junto dos outros imports.

A ordem de saída é a de entrada em cada etapa, que já é cronológica — os eventos vêm ordenados por `seq`. Não há sort.

- [ ] **Step 5: Rodar e ver passar**

Run: `python -m pytest -q`
Expected: tudo verde, inclusive os testes antigos de `dias_desde` que agora passam por `quando`.

- [ ] **Step 6: Commit**

```bash
git add cadeias.py consulta.py tests/test_consulta.py tests/test_cadeias.py
git commit -m "feat: emparelha evento de etapa em passagem com duracao e faixa"
```

---

### Task 4: `Espelho.medianas()` com cache

As medianas já são calculadas dentro de `cadeias.carregar()` e descartadas. O detalhe precisa delas para colorir; recalcular a cada abertura de tela custaria uma varredura da tabela `etapa`.

**Files:**
- Modify: `espelho.py:37-53` (estado), fim da classe (método novo)
- Test: `tests/test_espelho.py`

**Interfaces:**
- Consumes: `cadeias.medianas_por_etapa(con) -> (por_par, por_nome)`, existente em `cadeias.py:119`.
- Produces: `Espelho.medianas() -> tuple[dict, dict]` — `por_par` indexado por `(id_assunto, etapa)`, `por_nome` por `etapa`.

**Cuidado que o teste precisa cobrir:** `self._lock` é um `threading.Lock` comum, não reentrante. `medianas()` **não pode** chamar `self.cadeias()`, que também toma o lock — travaria o servidor. A versão é lida dentro do próprio bloco.

- [ ] **Step 1: Escrever o teste que falha**

Em `tests/test_espelho.py`, seguindo o estilo dos testes de cache que já existem no arquivo:

```python
def test_medianas_ficam_em_cache_ate_o_coletor_escrever(tmp_path):
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    for i in range(4):
        con.execute("INSERT INTO pa (hash, id_emissao, num, ano, id_assunto,"
                    " assunto_nome, elo, situacao) VALUES (?,?,?,?,?,?,?,?)",
                    (f"H{i}", i + 1, i + 1, 2026, 44068, "Requisição de Compra",
                     "instrucao", "Recebido"))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,0,'Análise','entrou','2026-07-01 10:00:00')", (f"H{i}",))
        con.execute("INSERT INTO etapa (hash, seq, etapa, tipo, data_hora)"
                    " VALUES (?,1,'Análise','saiu','2026-07-03 10:00:00')", (f"H{i}",))
    con.commit()
    con.close()

    e = espelho.Espelho(caminho)
    por_par, por_nome = e.medianas()
    assert por_nome["Análise"] == 2.0
    # Mesmo objeto na segunda chamada: sem cache, cada abertura de detalhe
    # varreria a tabela etapa inteira.
    assert e.medianas()[0] is por_par


def test_medianas_sob_threads_simultaneas(tmp_path):
    # medianas() não pode chamar cadeias(): o lock é comum, não reentrante, e
    # travaria o servidor na primeira abertura de detalhe.
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    con.commit()
    con.close()

    e = espelho.Espelho(caminho)
    erros = []

    def bate():
        try:
            for _ in range(20):
                e.medianas()
                e.cadeias()
        except Exception as exc:      # noqa: BLE001 - o teste existe para vê-la
            erros.append(exc)

    ts = [threading.Thread(target=bate) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=10)
    assert not any(t.is_alive() for t in ts), "deadlock entre medianas() e cadeias()"
    assert erros == []
```

Conferir no topo de `tests/test_espelho.py` se `threading` e `DDL_TESTE` já estão importados; se não, acrescentar `import threading` e `from test_cadeias import DDL_TESTE`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_espelho.py -q -k medianas`
Expected: FAIL com `AttributeError: 'Espelho' object has no attribute 'medianas'`.

- [ ] **Step 3: Implementar**

Em `espelho.py`, no `__init__`, junto dos outros campos de cache:

```python
        self._medianas = None
        self._versao_medianas = None
```

E, depois de `cadeias()`:

```python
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
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q`
Expected: verde. Se o teste de threads pendurar, `medianas()` está chamando `cadeias()` — é o defeito que ele existe para pegar.

- [ ] **Step 5: Commit**

```bash
git add espelho.py tests/test_espelho.py
git commit -m "feat: espelho guarda as medianas junto das cadeias"
```

---

### Task 5: o detalhe passa a servir passagens

Troca o evento cru pela passagem emparelhada no contrato HTTP. `Etapa` sai; `Passagem` entra.

**Files:**
- Modify: `api/esquemas.py:64-82` (remove `Etapa`, cria `Passagem`, ajusta `Membro`)
- Modify: `api/rotas_contratacoes.py:75-88`
- Modify: `web/src/tipos.ts:47-55`
- Test: `tests/test_api.py:84-94` (reescrever os dois testes existentes)

**Interfaces:**
- Consumes: `consulta.passagens(...)` (Task 3), `Espelho.medianas()` (Task 4), `Espelho.etapas_de(hash)`.
- Produces: `Membro.passagens: list[Passagem]`; o campo `etapas` **deixa de existir** no JSON.

- [ ] **Step 1: Reescrever os testes existentes**

Em `tests/test_api.py`, substituir `test_detalhe_traz_a_cadeia_com_as_etapas` e o teste vizinho de PA sem etapa por:

```python
def test_detalhe_traz_a_cadeia_com_as_passagens(cliente):
    d = cliente.get("/api/contratacoes/1").json()
    assert d["linha"]["id"] == 1
    assert len(d["membros"]) == 1
    p = d["membros"][0]["passagens"][0]
    assert p["etapa"] == "Publicação"
    assert p["inicio"] == "2026-06-01 10:00:00"
    assert p["fim"] is None            # etapa atual: ainda está nela
    assert p["dias"] > 0


def test_detalhe_de_pa_sem_etapa_devolve_lista_vazia(cliente):
    d = cliente.get("/api/contratacoes/2").json()
    assert d["membros"][0]["passagens"] == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_api.py -q -k passagens`
Expected: FAIL com `KeyError: 'passagens'`.

- [ ] **Step 3: Implementar o esquema**

Em `api/esquemas.py`, substituir a classe `Etapa` por:

```python
class Passagem(BaseModel):
    """Uma permanência numa etapa, do `entrou` ao `saiu`. A faixa vem pronta:
    os limiares moram em consulta.FAIXAS e não se repetem no cliente."""
    etapa: str
    setor: str
    usuario: str
    inicio: str
    fim: Optional[str] = None          # None = ainda está nela
    dias: Optional[float] = None
    normal: Optional[float] = None
    razao: Optional[float] = None
    faixa: Optional[str] = None
```

E em `Membro`, trocar `etapas: list[Etapa]` por:

```python
    passagens: list[Passagem]
```

- [ ] **Step 4: Implementar a rota**

Em `api/rotas_contratacoes.py`, na função `detalhe`, substituir o bloco que monta `etapas` e `membros` por:

```python
    por_par, por_nome = e.medianas()
    membros = []
    for p in alvo["membros"]:
        # A consulta mora no espelho e o emparelhamento em consulta.py: esta
        # camada não conhece o schema do banco nem a regra de domínio.
        passagens = [esquemas.Passagem(**x) for x in consulta.passagens(
            e.etapas_de(p["hash"]), id_assunto=p.get("id_assunto"),
            por_par=por_par, por_nome=por_nome)]
        membros.append(esquemas.Membro(
            id_emissao=p.get("id_emissao"),
            id_emissao_base=p.get("id_emissao_base"),
            pa=f"{p.get('num')}/{p.get('ano')}",
            assunto=p.get("assunto_nome") or "", elo=p.get("elo") or "",
            situacao=p.get("situacao") or "", setor=p.get("destino_setor") or "",
            etapa_atual=p.get("etapa_atual"),
            ultima_movimentacao=p.get("ultima_movimentacao"),
            passagens=passagens))
```

- [ ] **Step 5: Ajustar os tipos do cliente**

Em `web/src/tipos.ts`, substituir a interface `Etapa` por:

```ts
export interface Passagem {
  etapa: string; setor: string; usuario: string;
  inicio: string; fim: string | null;
  dias: number | null; normal: number | null;
  razao: number | null; faixa: string | null;
}
```

E em `Membro`, trocar `etapas: Etapa[]` por `passagens: Passagem[]`.

Em `web/src/telas/Contratacao.tsx`, a tabela de etapas deixa de compilar: `tipo` e `data_hora` não existem em `Passagem`. Substituir a `<table>` inteira pelo mínimo que compila e mostra a informação — a tela final é a Task 11:

```tsx
            <table style={{ marginTop: "0.6rem" }}>
              <thead><tr><th>Etapa</th><th>Entrou</th><th>Saiu</th><th>Setor</th></tr></thead>
              <tbody>
                {m.passagens.map((p) => (
                  <tr key={p.inicio + p.etapa} style={{ cursor: "default" }}>
                    <td>{p.etapa}</td>
                    <td>{p.inicio.slice(0, 16)}</td>
                    <td>{p.fim ? p.fim.slice(0, 16) : "—"}</td>
                    <td>{p.setor}</td>
                  </tr>
                ))}
              </tbody>
            </table>
```

E trocar `m.etapas.length === 0` por `m.passagens.length === 0` na condição logo acima.

- [ ] **Step 6: Rodar e ver passar**

Run: `python -m pytest -q` e, em `web/`, `npm run build`
Expected: verde nos dois.

- [ ] **Step 7: Commit**

```bash
git add api/esquemas.py api/rotas_contratacoes.py web/src/tipos.ts web/src/telas/Contratacao.tsx web/dist tests/test_api.py
git commit -m "feat: detalhe serve passagem no lugar de evento cru"
```

---

### Task 6: `formato.ts` — data num lugar só, e duração em minutos

**Files:**
- Modify: `web/src/formato.ts`
- Test: `web/src/formato.test.ts`

**Interfaces:**
- Produces: `data(iso: string | null): string` (DD/MM/AA); `dur` passa a formatar minutos abaixo de uma hora.

- [ ] **Step 1: Escrever o teste que falha**

Em `web/src/formato.test.ts`, dentro do `describe`:

```ts
  it("mostra data em DD/MM/AA", () => {
    expect(data("2026-07-26 18:34:00")).toBe("26/07/26");
    expect(data("2024-01-05")).toBe("05/01/24");
    expect(data(null)).toBe("—");
  });

  it("mostra passagem curta em minutos", () => {
    // Transição de três minutos aparecia como "1h": a tela mentia sobre onde
    // o tempo foi.
    expect(dur(3 / 1440)).toBe("3min");
    expect(dur(0)).toBe("<1min");
    expect(dur(0.25)).toBe("6h");
  });
```

E ajustar o import da primeira linha para `import { dias, dur, data, desdeColeta } from "./formato";`

- [ ] **Step 2: Rodar e ver falhar**

Run (em `web/`): `npx vitest run`
Expected: FAIL — `data` não existe; `dur(3/1440)` devolve `"1h"`.

- [ ] **Step 3: Implementar**

Em `web/src/formato.ts`, substituir `dur` e acrescentar `data`:

```ts
// A mediana de uma etapa costuma ser fracionária, e uma passagem pode ser de
// minutos: "0,002 d" não se lê, "3min" sim.
export function dur(d: number | null): string {
  if (d === null || d === undefined) return "—";
  if (d * 1440 < 1) return "<1min";
  if (d < 1 / 24) return `${Math.round(d * 1440)}min`;
  if (d < 1) return `${Math.max(Math.round(d * 24), 1)}h`;
  return `${Math.round(d)}d`;
}

// DD/MM/AA a partir do "AAAA-MM-DD HH:MM:SS" que o banco guarda. Um lugar só:
// era um slice com dois replace embutido no meio do JSX.
export function data(iso: string | null): string {
  if (!iso) return "—";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return a && m && d ? `${d}/${m}/${a.slice(2)}` : "—";
}
```

- [ ] **Step 4: Rodar e ver passar**

Run (em `web/`): `npx vitest run`
Expected: PASS, inclusive os três testes que já existiam.

- [ ] **Step 5: Commit**

```bash
cd web && npm run build && cd ..
git add web/src/formato.ts web/src/formato.test.ts web/dist
git commit -m "feat: data em um lugar so e duracao curta em minutos"
```

---

### Task 7: `ordenacao.ts` — ordenar linhas e aninhar membros

Duas funções puras, testadas sem renderizar nada, no padrão que `formato.test.ts` já usa.

**Files:**
- Create: `web/src/ordenacao.ts`
- Test: `web/src/ordenacao.test.ts`

**Interfaces:**
- Consumes: `Linha` e `Membro` de `tipos.ts`, com `ordem_elo` (Task 1) e `id_emissao_base` (Task 2).
- Produces:
  - `type Coluna = "objeto" | "demandante" | "onde" | "pa" | "dias" | "normal" | "quieto"`
  - `DECRESCENTE_PRIMEIRO: Coluna[]`
  - `ordenar(linhas: Linha[], coluna: Coluna | null, desc: boolean): Linha[]`
  - `interface MembroComNivel { membro: Membro; nivel: number }`
  - `comNivel(membros: Membro[]): MembroComNivel[]`

- [ ] **Step 1: Escrever o teste que falha**

Criar `web/src/ordenacao.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { comNivel, ordenar } from "./ordenacao";
import type { Linha, Membro } from "./tipos";

function linha(p: Partial<Linha>): Linha {
  return {
    id: 1, objeto: "Obj", demandante: "Saúde", onde: "Licitação · Publicação",
    elo: "licitacao", ordem_elo: 1, etapa: "Publicação", setor: "Central",
    pa: "1/2026", dias: 10, normal: 2, quieto: 3, razao: 5, faixa: "age-2",
    parcial: false, irmaos: 0, grupo: "minha_mao", cobrado_ha: null, ...p,
  };
}

function membro(p: Partial<Membro>): Membro {
  return {
    id_emissao: 1, id_emissao_base: null, pa: "1/2026", assunto: "Pregão",
    elo: "instrucao", situacao: "Recebido", setor: "Central",
    etapa_atual: null, ultima_movimentacao: null, passagens: [], ...p,
  };
}

describe("ordenar", () => {
  it("sem coluna escolhida devolve a ordem do servidor", () => {
    // A ordem padrão é a de gravidade, decidida no servidor: o terceiro
    // clique volta para ela em vez de inventar uma ordem própria.
    const l = [linha({ id: 1 }), linha({ id: 2 })];
    expect(ordenar(l, null, false)).toBe(l);
  });

  it("ordena número do maior para o menor quando desc", () => {
    const l = [linha({ id: 1, dias: 5 }), linha({ id: 2, dias: 50 })];
    expect(ordenar(l, "dias", true).map((x) => x.id)).toEqual([2, 1]);
    expect(ordenar(l, "dias", false).map((x) => x.id)).toEqual([1, 2]);
  });

  it("ordena texto ignorando acento e caixa", () => {
    const l = [linha({ id: 1, objeto: "Óleo" }), linha({ id: 2, objeto: "asfalto" })];
    expect(ordenar(l, "objeto", false).map((x) => x.id)).toEqual([2, 1]);
  });

  it("manda nulo para o fim nas duas direções", () => {
    // Ordenar null como zero mente: "normal —" não é "normal 0".
    const l = [linha({ id: 1, dias: null }), linha({ id: 2, dias: 7 })];
    expect(ordenar(l, "dias", true).map((x) => x.id)).toEqual([2, 1]);
    expect(ordenar(l, "dias", false).map((x) => x.id)).toEqual([2, 1]);
  });

  it("ordena Onde está pela posição no fluxo e depois pela etapa", () => {
    const l = [
      linha({ id: 1, ordem_elo: 2, etapa: "Assinatura" }),
      linha({ id: 2, ordem_elo: 0, etapa: "Dotação" }),
      linha({ id: 3, ordem_elo: 0, etapa: "Análise" }),
    ];
    expect(ordenar(l, "onde", false).map((x) => x.id)).toEqual([3, 2, 1]);
  });

  it("não muda o array recebido", () => {
    const l = [linha({ id: 1, dias: 5 }), linha({ id: 2, dias: 50 })];
    ordenar(l, "dias", true);
    expect(l.map((x) => x.id)).toEqual([1, 2]);
  });
});

describe("comNivel", () => {
  it("dá profundidade a cada PA a partir de quem o gerou", () => {
    const m = [
      membro({ id_emissao: 1, id_emissao_base: null }),
      membro({ id_emissao: 2, id_emissao_base: 1 }),
      membro({ id_emissao: 3, id_emissao_base: 2 }),
    ];
    expect(comNivel(m).map((x) => x.nivel)).toEqual([0, 1, 2]);
  });

  it("trata pai fora da cadeia como raiz", () => {
    // 23% das cadeias têm a raiz anterior ao período coletado.
    const m = [membro({ id_emissao: 9, id_emissao_base: 4 })];
    expect(comNivel(m)[0].nivel).toBe(0);
  });
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run (em `web/`): `npx vitest run ordenacao`
Expected: FAIL — o módulo não existe.

- [ ] **Step 3: Implementar**

Criar `web/src/ordenacao.ts`:

```ts
import type { Linha, Membro } from "./tipos";

export type Coluna =
  | "objeto" | "demandante" | "onde" | "pa" | "dias" | "normal" | "quieto";

// Coluna de número começa do maior: quem está parado há mais tempo é o que
// interessa. Coluna de texto começa de A a Z.
export const DECRESCENTE_PRIMEIRO: Coluna[] = ["dias", "normal", "quieto"];

const texto = new Intl.Collator("pt-BR", { sensitivity: "base", numeric: true });

function valor(l: Linha, c: Coluna): string | number | null {
  switch (c) {
    case "objeto": return l.objeto;
    case "demandante": return l.demandante;
    case "pa": return l.pa;
    case "onde": return l.ordem_elo;   // o desempate pela etapa vem depois
    case "dias": return l.dias;
    case "normal": return l.normal;
    case "quieto": return l.quieto;
  }
}

/** Ordena as linhas já carregadas. `coluna` nula devolve o array recebido,
 *  que já vem na ordem de gravidade decidida pelo servidor. */
export function ordenar(linhas: Linha[], coluna: Coluna | null, desc: boolean): Linha[] {
  if (coluna === null) return linhas;
  const sinal = desc ? -1 : 1;
  return [...linhas].sort((a, b) => {
    const va = valor(a, coluna);
    const vb = valor(b, coluna);
    // Nulo vai para o fim nas duas direções: ordenar null como zero mente.
    if (va === null && vb === null) return 0;
    if (va === null) return 1;
    if (vb === null) return -1;
    if (typeof va === "number" && typeof vb === "number") {
      if (va !== vb) return (va - vb) * sinal;
    } else {
      const c = texto.compare(String(va), String(vb));
      if (c !== 0) return c * sinal;
    }
    return coluna === "onde" ? texto.compare(a.etapa, b.etapa) * sinal : 0;
  });
}

export interface MembroComNivel { membro: Membro; nivel: number }

/** Profundidade de cada PA na cadeia, a partir de quem o gerou.
 *
 *  Os membros chegam do servidor em largura a partir da raiz, então o pai
 *  sempre aparece antes do filho e uma passada só basta. Pai que não está na
 *  cadeia (raiz anterior ao período coletado) vira raiz. */
export function comNivel(membros: Membro[]): MembroComNivel[] {
  const nivel = new Map<number, number>();
  return membros.map((m) => {
    const pai = m.id_emissao_base;
    const n = pai !== null && nivel.has(pai) ? (nivel.get(pai) as number) + 1 : 0;
    if (m.id_emissao !== null) nivel.set(m.id_emissao, n);
    return { membro: m, nivel: n };
  });
}
```

- [ ] **Step 4: Rodar e ver passar**

Run (em `web/`): `npx vitest run`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/ordenacao.ts web/src/ordenacao.test.ts
git commit -m "feat: funcoes puras de ordenacao e de nivel na cadeia"
```

---

### Task 8: cabeçalho ordenável na lista

**Files:**
- Modify: `web/src/telas/Gargalos.tsx:114-153`
- Modify: `web/src/estilo.css`

**Interfaces:**
- Consumes: `ordenar`, `DECRESCENTE_PRIMEIRO`, `Coluna` de `ordenacao.ts` (Task 7).

- [ ] **Step 1: Implementar o estado e o ciclo de três cliques**

Em `web/src/telas/Gargalos.tsx`, acrescentar ao import:

```ts
import { DECRESCENTE_PRIMEIRO, ordenar } from "../ordenacao";
import type { Coluna } from "../ordenacao";
```

Junto dos outros `useState`:

```ts
  const [coluna, setColuna] = useState<Coluna | null>(null);
  const [desc, setDesc] = useState(false);
```

Antes do `return`:

```ts
  // Três cliques: escolhe a coluna no sentido útil, inverte, volta à ordem de
  // gravidade do servidor. Sem a volta, não há como desfazer a ordenação.
  function clicar(c: Coluna) {
    const padrao = DECRESCENTE_PRIMEIRO.includes(c);
    if (coluna !== c) { setColuna(c); setDesc(padrao); return; }
    if (desc === padrao) { setDesc(!padrao); return; }
    setColuna(null);
  }

  const linhas = ordenar(dados?.linhas ?? [], coluna, desc);
```

- [ ] **Step 2: Trocar o cabeçalho e o corpo da tabela**

Substituir o `<thead>` inteiro por:

```tsx
        <thead>
          <tr>
            {([
              ["objeto", "Contratação", ""],
              ["demandante", "Demandante", ""],
              ["onde", "Onde está", ""],
              ["pa", "PA", ""],
              ["dias", "Parado há", "num"],
              ["normal", "Normal", "num"],
              ["quieto", "Mexeu há", "num"],
            ] as [Coluna, string, string][]).map(([c, rotulo, classe]) => (
              <th
                key={c}
                className={classe}
                aria-sort={coluna === c ? (desc ? "descending" : "ascending") : "none"}
              >
                <button type="button" className="ordenar" onClick={() => clicar(c)}>
                  {rotulo}
                  {/* A seta é o único sinal de por que a tabela está nesta
                      ordem; sem ela o usuário acha que a lista mudou sozinha. */}
                  <span aria-hidden="true">{coluna === c ? (desc ? " ↓" : " ↑") : ""}</span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
```

E trocar `{(dados?.linhas ?? []).map((l) => {` por `{linhas.map((l) => {`.

Trocar também a condição da mensagem de lista vazia, de `dados.linhas.length === 0` para `linhas.length === 0`.

- [ ] **Step 3: Estilo do cabeçalho clicável**

Em `web/src/estilo.css`, depois da regra de `thead th`:

```css
/* O cabeçalho vira botão de verdade: papel, foco e Enter/Espaço nativos, sem
   tirar as colunas da leitura por tabela. */
.ordenar { background: none; border: 0; padding: 0; margin: 0; font: inherit;
  color: inherit; text-transform: inherit; letter-spacing: inherit;
  cursor: pointer; }
.ordenar:focus-visible { outline: 2px solid var(--tinta); outline-offset: 2px; }
th.num .ordenar { display: block; width: 100%; text-align: right; }
th[aria-sort]:not([aria-sort="none"]) .ordenar { color: var(--tinta); }
```

- [ ] **Step 4: Verificar**

Run (em `web/`): `npm run lint && npx vitest run && npm run build`
Expected: verde nos três. A ordenação em si já está coberta pelos testes da Task 7.

- [ ] **Step 5: Commit**

```bash
git add web/src/telas/Gargalos.tsx web/src/estilo.css web/dist
git commit -m "feat: cabecalho da lista ordena por clique"
```

---

### Task 9: fichas de setor e filtros com contagem

O `resumo.por_setor` já é calculado, já está tipado e nunca é renderizado. Vira o caminho de um clique para preparar cobrança.

**Files:**
- Modify: `web/src/componentes/Filtros.tsx` (arquivo inteiro)
- Modify: `web/src/estilo.css`

**Interfaces:**
- Consumes: `Resumo.por_setor: { setor: string; n: number; grupo: Grupo }[]`, já existente; `p.todasAsLinhas` (universo sem filtro), já recebido.
- Produces: `Filtros` ganha a prop `aoLimparTudo: () => void`; `Gargalos` passa uma função que zera busca, grupo, setor, secretaria e `soAtrasadas`.

- [ ] **Step 1: Implementar as fichas**

Substituir o corpo de `web/src/componentes/Filtros.tsx` por:

```tsx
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
  aoLimparTudo: () => void;
}

const caixa = {
  padding: "0.5rem 0.7rem",
  border: "1px solid var(--linha)",
  borderRadius: 6,
  font: "inherit",
};

// Contagem por valor, para as caixas de seleção dizerem quantos são. Sai do
// universo sem filtro: a opção precisa continuar existindo depois de filtrar,
// senão não há como voltar atrás.
function contar(linhas: Linha[], campo: "setor" | "demandante") {
  const m = new Map<string, number>();
  for (const l of linhas) m.set(l[campo], (m.get(l[campo]) ?? 0) + 1);
  return m;
}

export function Filtros(p: Props) {
  const r = p.resumo;
  const porSetor = contar(p.todasAsLinhas, "setor");
  const porSecretaria = contar(p.todasAsLinhas, "demandante");
  const setores = [...porSetor.keys()].sort();
  const secretarias = [...porSecretaria.keys()].sort();

  const ativos = [p.busca, p.setor, p.secretaria].filter(Boolean).length
    + (p.grupo !== "todos" ? 1 : 0) + (p.soAtrasadas ? 1 : 0);

  const fichas = (grupo: "minha_mao" | "terceiros") =>
    (r?.por_setor ?? []).filter((s) => s.grupo === grupo);

  const linhaDeFichas = (rotulo: string, grupo: "minha_mao" | "terceiros") => {
    const lista = fichas(grupo);
    if (lista.length === 0) return null;
    return (
      <div className="fichas">
        <span className="fichas-rotulo">{rotulo}</span>
        {lista.map((s) => (
          <button
            key={s.setor}
            type="button"
            className="ficha"
            aria-pressed={p.setor === s.setor}
            // Clicar na ficha ativa desliga: é o jeito de voltar sem caçar
            // "Qualquer setor" na caixa de seleção.
            onClick={() => p.aoMudarSetor(p.setor === s.setor ? "" : s.setor)}
          >
            {s.setor} <b>{s.n}</b>
          </button>
        ))}
      </div>
    );
  };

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

      {linhaDeFichas("Na minha mão", "minha_mao")}
      {linhaDeFichas("Esperando terceiros", "terceiros")}

      <div className="grupos">
        <input
          type="search"
          placeholder="Buscar por objeto ou número do PA"
          aria-label="Buscar por objeto ou número do PA"
          value={p.busca}
          onChange={(e) => p.aoMudarBusca(e.target.value)}
          style={caixa}
        />
        <select value={p.secretaria} onChange={(e) => p.aoMudarSecretaria(e.target.value)}
                style={caixa} aria-label="Secretaria demandante">
          <option value="">Toda secretaria</option>
          {secretarias.map((s) => (
            <option key={s} value={s}>{s} ({porSecretaria.get(s)})</option>
          ))}
        </select>
        <select value={p.setor} onChange={(e) => p.aoMudarSetor(e.target.value)}
                style={caixa} aria-label="Setor onde está">
          <option value="">Qualquer setor</option>
          {setores.map((s) => (
            <option key={s} value={s}>{s} ({porSetor.get(s)})</option>
          ))}
        </select>
        <button
          type="button"
          className="ficha"
          aria-pressed={p.soAtrasadas}
          onClick={() => p.aoMudarAtrasadas(!p.soAtrasadas)}
        >
          só acima do normal
        </button>
        {/* Sem este contador dá para esquecer um filtro ligado e achar que a
            lista encolheu sozinha. */}
        {ativos > 0 && (
          <button type="button" className="limpar" onClick={p.aoLimparTudo}>
            limpar {ativos} {ativos === 1 ? "filtro" : "filtros"} ×
          </button>
        )}
      </div>
    </>
  );
}
```

- [ ] **Step 2: Ligar `aoLimparTudo` na tela**

Em `web/src/telas/Gargalos.tsx`, na chamada de `<Filtros ...>`, acrescentar:

```tsx
        aoLimparTudo={() => {
          setBusca(""); setGrupo("todos"); setSetor("");
          setSecretaria(""); setSoAtrasadas(false);
        }}
```

- [ ] **Step 3: Estilo**

Em `web/src/estilo.css`, depois da regra `.grupos button[aria-pressed="true"]`:

```css
/* Fichas de setor: a mesma pergunta que a caixa de seleção responde, mas com
   a contagem na cara e a um clique — é o caminho de preparar cobrança. */
.fichas { display: flex; flex-wrap: wrap; align-items: baseline;
  gap: 0.4rem; margin: 0.6rem 0; }
.fichas-rotulo { font-size: 0.75rem; text-transform: uppercase;
  letter-spacing: 0.05em; color: var(--tinta-fraca); font-weight: 600;
  margin-right: 0.3rem; }
.ficha { padding: 0.25rem 0.6rem; border: 1px solid var(--linha);
  background: var(--bg); border-radius: 999px; font: inherit;
  font-size: 0.85rem; color: var(--tinta); cursor: pointer; }
.ficha b { font-variant-numeric: tabular-nums; }
.ficha[aria-pressed="true"] { background: var(--tinta); color: var(--bg);
  border-color: var(--tinta); }
.ficha:focus-visible, .limpar:focus-visible { outline: 2px solid var(--tinta);
  outline-offset: 2px; }
.limpar { border: 0; background: none; font: inherit; font-size: 0.85rem;
  color: var(--tinta-fraca); text-decoration: underline; cursor: pointer; }
```

- [ ] **Step 4: Verificar**

Run (em `web/`): `npm run lint && npm run build`
Expected: verde.

- [ ] **Step 5: Commit**

```bash
git add web/src/componentes/Filtros.tsx web/src/telas/Gargalos.tsx web/src/estilo.css web/dist
git commit -m "feat: fichas de setor, contagem nas opcoes e limpar filtros"
```

---

### Task 10: marcador "piorou desde a última visita"

**Files:**
- Create: `web/src/visita.ts`
- Test: `web/src/visita.test.ts`
- Modify: `web/src/telas/Gargalos.tsx`
- Modify: `DIVIDA.md`

**Interfaces:**
- Produces: `piorou(linhas: Linha[], anterior: Record<string, string> | null): Set<number>`, `lerFaixas(): Record<string, string> | null`, `gravarFaixas(linhas: Linha[]): void`.

**Cuidado:** comparar e gravar a partir do **universo sem filtro**, nunca da lista filtrada — gravar o filtrado apagaria do histórico tudo que o filtro escondeu, e na visita seguinte metade da tela pareceria nova.

- [ ] **Step 1: Escrever o teste que falha**

Criar `web/src/visita.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { piorou } from "./visita";
import type { Linha } from "./tipos";

function linha(id: number, faixa: string | null): Linha {
  return {
    id, objeto: "Obj", demandante: "Saúde", onde: "x", elo: "licitacao",
    ordem_elo: 1, etapa: "Publicação", setor: "Central", pa: "1/2026",
    dias: 10, normal: 2, quieto: 3, razao: 5, faixa, parcial: false,
    irmaos: 0, grupo: "minha_mao", cobrado_ha: null,
  };
}

describe("piorou", () => {
  it("marca só quem subiu de faixa", () => {
    const antes = { "1": "age-0", "2": "age-2", "3": "age-1" };
    const agora = [linha(1, "age-2"), linha(2, "age-1"), linha(3, "age-1")];
    expect([...piorou(agora, antes)]).toEqual([1]);
  });

  it("não marca nada na primeira visita", () => {
    // Marcar tudo ensinaria a ignorar o marcador já na primeira abertura.
    expect(piorou([linha(1, "age-3")], null).size).toBe(0);
  });

  it("não marca contratação que ainda não existia nem quem não tem faixa", () => {
    expect(piorou([linha(9, "age-3")], { "1": "age-0" }).size).toBe(0);
    expect(piorou([linha(1, null)], { "1": "age-0" }).size).toBe(0);
  });
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run (em `web/`): `npx vitest run visita`
Expected: FAIL — módulo não existe.

- [ ] **Step 3: Implementar**

Criar `web/src/visita.ts`:

```ts
import type { Linha } from "./tipos";

const CHAVE = "gargalos:faixas";
const ORDEM = ["age-0", "age-1", "age-2", "age-3"];

/** Quem subiu de faixa desde a última visita. Só piora conta: melhorar não é
 *  notícia numa tela cuja pergunta é "o que travou". */
export function piorou(
  linhas: Linha[], anterior: Record<string, string> | null,
): Set<number> {
  const saida = new Set<number>();
  if (!anterior) return saida;          // primeira visita não marca nada
  for (const l of linhas) {
    const antes = anterior[String(l.id)];
    if (!antes || !l.faixa) continue;
    if (ORDEM.indexOf(l.faixa) > ORDEM.indexOf(antes)) saida.add(l.id);
  }
  return saida;
}

// localStorage estoura em modo privado e com cota cheia. Marcador é conforto:
// a falha dele não pode derrubar a tela toda.
export function lerFaixas(): Record<string, string> | null {
  try {
    const t = localStorage.getItem(CHAVE);
    return t ? (JSON.parse(t) as Record<string, string>) : null;
  } catch {
    return null;
  }
}

export function gravarFaixas(linhas: Linha[]): void {
  const m: Record<string, string> = {};
  for (const l of linhas) if (l.faixa) m[String(l.id)] = l.faixa;
  try {
    localStorage.setItem(CHAVE, JSON.stringify(m));
  } catch {
    /* idem */
  }
}
```

- [ ] **Step 4: Ligar na tela**

Em `web/src/telas/Gargalos.tsx`, acrescentar ao import:

```ts
import { gravarFaixas, lerFaixas, piorou } from "../visita";
```

Junto dos outros `useState`:

```ts
  const [pioraram, setPioraram] = useState<Set<number>>(new Set());
```

No efeito que carrega o universo, substituir o corpo por:

```ts
  useEffect(() => {
    listarContratacoes({}).then((d) => {
      setUniverso(d.linhas);
      // Compara e grava sobre o universo, nunca sobre a lista filtrada:
      // gravar o filtrado apagaria do histórico tudo que o filtro escondeu, e
      // na visita seguinte metade da tela pareceria nova.
      setPioraram(piorou(d.linhas, lerFaixas()));
      gravarFaixas(d.linhas);
    }).catch((e) => seExpirouReabreLogin(e, aoPedirLogin));
  }, [aoPedirLogin]);
```

Na célula do objeto, junto dos outros selos:

```tsx
                  {pioraram.has(l.id) && <span className="selo selo-piorou">piorou</span>}
```

Em `web/src/estilo.css`, junto de `.selo`:

```css
.selo-piorou { background: var(--age-2); color: var(--bg); }
```

- [ ] **Step 5: Registrar o limite**

Em `DIVIDA.md`, na seção "Limites conhecidos, aceitos":

```markdown
- **O marcador "piorou" é por navegador.** As faixas da visita anterior ficam
  no `localStorage`, então abrir de outra máquina parece primeira visita e não
  marca nada. Guardar por usuário exigiria tabela no `acompanhamento.db` e uma
  rota de escrita; o marcador não vale isso enquanto for um usuário só.
```

- [ ] **Step 6: Verificar**

Run (em `web/`): `npx vitest run && npm run lint && npm run build`
Expected: verde.

- [ ] **Step 7: Commit**

```bash
git add web/src/visita.ts web/src/visita.test.ts web/src/telas/Gargalos.tsx web/src/estilo.css web/dist DIVIDA.md
git commit -m "feat: marca o que piorou desde a ultima visita"
```

---

### Task 11: detalhe com hierarquia e trilha de passagens

**Files:**
- Modify: `web/src/telas/Contratacao.tsx:36-93`
- Modify: `web/src/estilo.css`

**Interfaces:**
- Consumes: `comNivel` de `ordenacao.ts` (Task 7); `data` e `dur` de `formato.ts` (Task 6); `Membro.passagens` (Task 5).

- [ ] **Step 1: Reescrever o corpo da tela**

Em `web/src/telas/Contratacao.tsx`, trocar os imports:

```ts
import { data, dias, dur } from "../formato";
import { comNivel } from "../ordenacao";
```

E substituir o bloco `{d.parcial && ...}` junto com todo o `{d.membros.map(...)}` por:

```tsx
      {comNivel(d.membros).map(({ membro: m, nivel }, i) => (
        <section
          key={m.pa}
          className={nivel > 0 ? "pa pa-filho" : "pa"}
          style={{ marginLeft: `${nivel * 1.6}rem` }}
        >
          <h2 className="pa-titulo">
            PA {m.pa}
            <span className="pa-meta"> · {m.assunto} · {m.situacao}</span>
            {/* Só a raiz leva selo, e só quando a cadeia tem mais de um PA:
                nas 43% de cadeia com um PA só, o selo seria moldura sem quadro. */}
            {i === 0 && d.membros.length > 1 && (
              <span className="selo">
                {d.parcial ? "origem anterior ao período coletado" : "processo originário"}
              </span>
            )}
          </h2>
          <p className="pa-meta">{ROTULO_ELO[m.elo] ?? m.elo} · {m.setor}</p>
          {m.passagens.length === 0 ? (
            <p className="pa-meta" style={{ marginTop: "0.5rem" }}>
              Sem etapas registradas no 1Doc para este processo.
            </p>
          ) : (
            <table style={{ marginTop: "0.6rem" }}>
              <thead>
                <tr>
                  <th>Etapa</th><th>Entrou</th><th>Saiu</th>
                  <th className="num">Levou</th><th className="num">Normal</th>
                  <th>Setor</th>
                </tr>
              </thead>
              <tbody>
                {m.passagens.map((p) => (
                  <tr key={p.inicio + p.etapa} style={{ cursor: "default" }}>
                    <td>{p.etapa}</td>
                    <td>{data(p.inicio)}</td>
                    <td>{p.fim ? data(p.fim) : <span className="pa-meta">ainda nela</span>}</td>
                    {/* Sem mediana de referência não há cor: a escala é razão
                        sobre o normal da própria etapa, não dias brutos. */}
                    <td
                      className="num dias"
                      style={{ ["--cor" as string]: p.faixa ? `var(--${p.faixa})` : "var(--tinta)" }}
                    >
                      {dur(p.dias)}
                    </td>
                    <td className="num">{dur(p.normal)}</td>
                    <td>{p.setor}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      ))}
```

E, no topo do arquivo, junto dos imports:

```ts
// Os rótulos vêm do slug sem acento que o banco guarda; `capitalize()`
// escreveria "Instrucao" na tela.
const ROTULO_ELO: Record<string, string> = {
  instrucao: "Instrução", licitacao: "Licitação",
  contrato: "Contrato", execucao: "Execução",
};
```

O parágrafo solto de cadeia parcial que existia antes sai: a informação passa a estar no selo da raiz.

- [ ] **Step 2: Estilo**

Em `web/src/estilo.css`:

```css
/* O recuo é a hierarquia. A borda à esquerda dá o fio de ligação sem desenhar
   árvore nenhuma, e só existe em quem tem pai na cadeia: nas 43% de cadeia com
   um PA só, nenhum enfeite aparece. */
.pa { margin-top: 2rem; }
.pa-filho { border-left: 2px solid var(--superficie); padding-left: 1rem; }
.pa-titulo { font-size: 1.05rem; }
.pa-meta { color: var(--tinta-fraca); font-weight: 400; font-size: 0.9rem; }
```

- [ ] **Step 3: Verificar**

Run (em `web/`): `npm run lint && npx vitest run && npm run build`
Expected: verde.

- [ ] **Step 4: Commit**

```bash
git add web/src/telas/Contratacao.tsx web/src/estilo.css web/dist
git commit -m "feat: detalhe mostra hierarquia e quanto tempo cada etapa levou"
```

---

### Task 12: verificação final — contraste, navegador, limpeza

O `DIVIDA.md` registra que a primeira rodada foi ao ar sem ninguém abrir a tela, e dois defeitos só apareceram lá. Esta tarefa é a que fecha isso.

**Files:**
- Modify: `DIVIDA.md` (seção "Precisa acontecer antes do primeiro uso real")
- Delete: `docs/superpowers/specs/2026-07-31-gargalos-rodada-2-design.md` (opcional, ver Step 5)

- [ ] **Step 1: Contraste**

Run: `python verifica_contraste_claro.py`
Expected: todos os pares passam. Nenhum token novo foi criado nesta rodada — `.selo-piorou` usa `--age-2` sobre `--bg`, que é par já verificado, e `.ficha[aria-pressed]` usa `--tinta`/`--bg`, idem. Se algum par reprovar, **olhar todos**, não só o que mudou: nesta base, escurecer uma borda para passar no piso já quebrou o contraste de um selo que usava o mesmo token como fundo.

- [ ] **Step 2: Suíte inteira**

Run: `python -m pytest -q` e, em `web/`, `npx vitest run && npm run lint && npm run build`
Expected: verde nos quatro.

- [ ] **Step 3: Abrir no navegador**

```bash
python -m uvicorn api.main:app --port 8000
```

Conferir em **1366×768** (a resolução que revelou os dois últimos defeitos) e em 1920×1080:

- A linha de fichas quebra em várias linhas sem empurrar nada para fora da tela.
- Clicar numa ficha filtra; clicar de novo desliga; o contador "limpar N filtros" aparece e some.
- Clicar em cada um dos sete cabeçalhos: primeiro clique no sentido útil, segundo inverte, terceiro volta à ordem de gravidade, seta visível no cabeçalho ativo.
- Abrir uma contratação com cadeia de 3+ PAs: o recuo mostra quem gerou quem, o selo de origem aparece só na raiz.
- Uma contratação com um PA só: nenhum recuo, nenhum selo de origem.
- A trilha tem uma linha por passagem, a última diz "ainda nela", e a coluna "Levou" está colorida onde há mediana.

- [ ] **Step 4: Atualizar o `DIVIDA.md`**

A seção "Precisa acontecer antes do primeiro uso real" fala de um layout nunca visto no navegador. Reescrever para dizer o que ficou verificado (resoluções, data) e o que continua desconhecido, ou remover a seção se nada mais se aplicar. Não deixar afirmação velha no arquivo: é ele que o próximo leitor vai usar para decidir.

- [ ] **Step 5: Commit**

```bash
git add DIVIDA.md
git commit -m "docs: registra a verificacao no navegador da segunda rodada"
```

A spec em `docs/superpowers/specs/2026-07-31-gargalos-rodada-2-design.md` fica no repositório junto das duas anteriores, como registro da decisão. Não apagar.
