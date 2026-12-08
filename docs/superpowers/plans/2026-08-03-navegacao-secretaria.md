# Navegação por Secretaria — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Substituir a partição "Na minha mão / Esperando terceiros" da tela Gargalos por uma navegação hierárquica por Secretaria institucional (quem demandou), com barra lateral fixa, para que o painel sirva qualquer secretário, não só o de Administração.

**Architecture:** `consulta.py` ganha `secretaria_de(setor)`, uma função pura que deriva o nome institucional da secretaria a partir do código do setor de origem, via tabela de prefixos curada. Esse valor entra em `para_linha` como o campo `secretaria`, substituindo `grupo`. A barra lateral e os chips de drill-down são calculados **no cliente**, a partir do universo sem filtro que a tela já busca hoje (mesmo princípio que já vale para os filtros de setor/secretaria demandante) — não há novo campo agregado no `Resumo` do servidor, que fica só com `total`.

**Tech Stack:** Python (FastAPI, Pydantic), TypeScript/React, Vitest, pytest — mesma stack do projeto, nenhuma dependência nova.

## Global Constraints

- Comentário só quando o "porquê" não é óbvio; nenhum comentário do tipo "o que" (padrão já seguido no projeto).
- Nenhum token de cor novo em `estilo.css` — reusar `--tinta`, `--tinta-fraca`, `--bg`, `--superficie`, `--linha`, `--selo-bg`, `--age-0..3`.
- Testes de domínio Python: pytest, seguindo o padrão de `tests/test_consulta.py` (fixture `cadeia(...)`) e `tests/test_api.py` (fixture `cliente`).
- Testes de frontend: Vitest só na lógica pura (`agrupar.ts`). Componentes (`BarraSecretarias.tsx`, `Filtros.tsx`, `Gargalos.tsx`) não têm teste de renderização — verificação é `npm run build` + checagem visual no navegador, mesma convenção já em uso no projeto.
- Login continua único e geral — nenhuma mudança de autenticação/autorização por secretaria.
- Fora de escopo: telas estreitas (sem media query, dívida já registrada em `DIVIDA.md`), painel de parede (`1doc_painel.py`), tela `Contratacao.tsx`.
- Spec completa: `docs/superpowers/specs/2026-08-03-navegacao-secretaria-design.md`.

---

## Task 1: `secretaria_de` em `consulta.py`

**Files:**
- Modify: `consulta.py` (topo do arquivo, após os imports e antes de `_faixa`)
- Test: `tests/test_consulta.py`

**Interfaces:**
- Produces: `consulta.secretaria_de(setor: str | None) -> str` — usada pela Task 2.

- [ ] **Step 1: Escrever os testes que falham**

Adicionar em `tests/test_consulta.py`, depois dos imports (`import consulta`):

```python
def test_secretaria_de_prefixo_geral():
    assert consulta.secretaria_de(
        "PMM-SMS-DS-SS-CC - Contratos - Saúde") == "Secretaria Municipal de Saúde"
    assert consulta.secretaria_de(
        "PMM-SEDUC-C - Compras (Educação)") == "Secretaria de Educação"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC - Divisão de Contratos") == "Secretaria de Administração"


def test_secretaria_de_mesa_hospedada_pela_sadm_usa_o_nome_nao_o_codigo():
    # PMM-SADM-DGA-SCL-DC-CE é, pelo código, uma divisão da SADM — mas a mesa
    # atende só a Educação, então tem que aparecer como Educação, não SADM.
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CE - Compras Educação") == "Secretaria de Educação"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CS - Compras Saúde") == "Secretaria Municipal de Saúde"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CGAB - Compras Gabinete") == "Gabinete do Prefeito"
    assert consulta.secretaria_de(
        "PMM-SADM-DGA-SCL-DC-CADM - Compras Administração") == "Secretaria de Administração"


def test_secretaria_de_setor_sem_prefixo_reconhecido_cai_em_outros():
    assert consulta.secretaria_de(
        "CCSS - Comissão de Credenciamento da Secretaria Municipal de Saúde") == "Outros"
    assert consulta.secretaria_de("PA - Parecer Controle Interno") == "Outros"


def test_secretaria_de_espaco_solto_apos_o_prefixo():
    # O dado bruto do 1Doc tem "PMM- SC" (espaço depois do hífen) para
    # Compliance — não pode cair em "Outros" por causa de um espaço a mais.
    assert consulta.secretaria_de(
        "PMM- SC - Secretaria de Compliance") == "Secretaria de Compliance"


def test_secretaria_de_setor_ausente_cai_em_outros():
    assert consulta.secretaria_de(None) == "Outros"
    assert consulta.secretaria_de("") == "Outros"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_consulta.py -k secretaria_de -v`
Expected: `AttributeError: module 'consulta' has no attribute 'secretaria_de'`

- [ ] **Step 3: Implementar**

Em `consulta.py`, adicionar `import re` no topo (junto de `import unicodedata`), e inserir depois da constante `LIMITE_ATRASO` e antes de `ROTULO_ELO`:

```python
# Mais específico primeiro: as mesas que a SADM hospeda para outras secretarias
# dentro da própria Divisão de Contratos, identificadas pelo nome da mesa, não
# pelo código (que é todo SADM). Ver spec 2026-08-03, seção "Derivação de
# Secretaria a partir do setor".
_SECRETARIA_ESPECIAL = [
    ("PMM-SADM-DGA-SCL-DC-CE", "Secretaria de Educação"),
    ("PMM-SADM-DGA-SCL-DC-CGAB", "Gabinete do Prefeito"),
    ("PMM-SADM-DGA-SCL-DC-CMADU", "Secretaria de Meio Ambiente e Desenvolvimento Urbano"),
    ("PMM-SADM-DGA-SCL-DC-COSP", "Secretaria de Obras e Serviços Públicos"),
    ("PMM-SADM-DGA-SCL-DC-CS", "Secretaria Municipal de Saúde"),
]

# Regra geral: segundo segmento do código do setor.
_SECRETARIA_POR_PREFIXO = [
    ("PMM-SADM", "Secretaria de Administração"),
    ("PMM-SMS", "Secretaria Municipal de Saúde"),
    ("PMM-SEDUC", "Secretaria de Educação"),
    ("PMM-SASH", "Secretaria de Assistência Social e Habitação"),
    ("PMM-SMASH", "Secretaria de Assistência Social e Habitação"),
    ("PMM-SMADU", "Secretaria de Meio Ambiente e Desenvolvimento Urbano"),
    ("PMM-SOSP", "Secretaria de Obras e Serviços Públicos"),
    ("PMM-SGDETC", "Secretaria de Governo, Desenvolvimento Econômico, Turismo e Cidadania"),
    ("PMM-SFP", "Secretaria de Fazenda e Planejamento"),
    ("PMM-SAI", "Secretaria de Agricultura e Interior"),
    ("PMM-CBM", "Corpo de Bombeiros Militar"),
    ("PMM-PM", "Polícia Militar"),
    ("PMM-PC", "Polícia Civil"),
    ("PMM-CG", "Gabinete do Prefeito"),
    ("PMM-AC", "Assessoria de Comunicação"),
    ("PMM-SC", "Secretaria de Compliance"),
]

OUTROS = "Outros"


def secretaria_de(setor):
    """Deriva a secretaria institucional a partir do código do setor.

    Checa as mesas hospedadas pela SADM primeiro (mais específico), depois o
    prefixo geral. Setor sem prefixo reconhecido cai em "Outros" em vez de
    quebrar — a tabela é curada e incompleta de propósito, ver spec.
    """
    t = re.sub(r"^PMM-\s+", "PMM-", (setor or "").strip())
    for prefixo, nome in _SECRETARIA_ESPECIAL:
        if t.startswith(prefixo):
            return nome
    for prefixo, nome in _SECRETARIA_POR_PREFIXO:
        if t.startswith(prefixo):
            return nome
    return OUTROS
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest tests/test_consulta.py -k secretaria_de -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add consulta.py tests/test_consulta.py
git commit -m "feat: deriva secretaria institucional a partir do setor"
```

---

## Task 2: `para_linha`/`filtrar`/`resumo` — trocar grupo por secretaria

**Files:**
- Modify: `consulta.py:51-146` (remove `na_minha_mao`/`PREFIXO_SADM`, reescreve `para_linha`, `filtrar`, `resumo`)
- Test: `tests/test_consulta.py`

**Interfaces:**
- Consumes: `consulta.secretaria_de` (Task 1)
- Produces: `consulta.para_linha(cadeia) -> dict` com campo `"secretaria"` (não mais `"grupo"`); `consulta.filtrar(lista, q="", secretaria="", setor_demandante="", setor="", so_atrasadas=False)`; `consulta.resumo(lista) -> {"total": int}`. Usados pela Task 3.

- [ ] **Step 1: Reescrever os testes que dependem do formato antigo**

Em `tests/test_consulta.py`, remover as duas funções `test_na_minha_mao_olha_o_setor_onde_esta_nao_quem_demandou` e `test_na_minha_mao_com_setor_ausente_nao_quebra` (a função `na_minha_mao` deixa de existir).

Em `test_para_linha_projeta_os_campos_da_tela`, trocar:

```python
    assert l["grupo"] == "minha_mao"
```
por:
```python
    assert l["secretaria"] == "Secretaria Municipal de Saúde"
```

Trocar `test_filtrar_por_grupo` inteira por:

```python
def test_filtrar_por_secretaria():
    lista = [cadeia(1, origem="PMM-SMS-DS-SS-CC - Contratos - Saúde"),
             cadeia(2, origem="PMM-SEDUC-C - Compras Educação")]
    assert [c["id"] for c in consulta.filtrar(
        lista, secretaria="Secretaria Municipal de Saúde")] == [1]
    assert [c["id"] for c in consulta.filtrar(
        lista, secretaria="Secretaria de Educação")] == [2]


def test_filtrar_por_setor_demandante():
    lista = [cadeia(1, origem="PMM-SMS - Secretaria de Saúde"),
             cadeia(2, origem="PMM-SEDUC - Secretaria de Educação")]
    assert [c["id"] for c in consulta.filtrar(
        lista, setor_demandante="Secretaria de Saúde")] == [1]
```

Trocar `test_resumo_conta_os_dois_grupos_e_os_setores` inteira por:

```python
def test_resumo_conta_o_total():
    lista = [cadeia(1), cadeia(2), cadeia(3)]
    assert consulta.resumo(lista) == {"total": 3}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: falhas em `test_para_linha_projeta_os_campos_da_tela` (KeyError: 'secretaria'), `test_filtrar_por_secretaria`/`test_filtrar_por_setor_demandante` (TypeError: unexpected keyword) e `test_resumo_conta_o_total` (KeyError: 'minha_mao' ausente do lado esperado — na verdade vai ser o dict antigo com chaves demais; conferir que falha, não que passe por acaso)

- [ ] **Step 3: Implementar em `consulta.py`**

Remover a função `na_minha_mao` e a constante `PREFIXO_SADM` (linhas 16-17 e 51-58 do arquivo original).

Substituir `para_linha` por:

```python
def para_linha(cadeia):
    """A projeção que a tela consome. Decide o que o Secretário vê."""
    p = cadeia["ponta"]
    elo = ROTULO_ELO.get(p.get("elo") or "", "?")
    etapa = p.get("etapa_atual") or "sem etapa registrada"
    origem = cadeia["raiz"].get("origem_setor")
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
        "razao": cadeia["razao"],
        "faixa": _faixa(cadeia["razao"]),
        "parcial": cadeia["parcial"],
        "irmaos": cadeia["irmaos_no_elo"],
    }
```

Substituir `filtrar` por:

```python
def filtrar(lista, q="", secretaria="", setor_demandante="", setor="", so_atrasadas=False):
    """Filtra linhas já projetadas por `para_linha`, ou cadeias cruas.

    Aceita os dois para o chamador não precisar projetar duas vezes: se o item
    não tem a chave `id`, ele é projetado aqui.
    """
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    alvo = _sem_acento(q)
    saida = []
    for l in linhas:
        if secretaria and l["secretaria"] != secretaria:
            continue
        if setor_demandante and l["demandante"] != setor_demandante:
            continue
        if setor and l["setor"] != setor:
            continue
        if so_atrasadas and (l["razao"] is None or l["razao"] < LIMITE_ATRASO):
            continue
        if alvo and alvo not in _sem_acento(l["objeto"]) and alvo not in _sem_acento(l["pa"]):
            continue
        saida.append(l)
    return saida
```

Substituir `resumo` por:

```python
def resumo(lista):
    """Contagem do cabeçalho. O agrupamento por secretaria e por setor
    demandante roda no cliente, a partir do universo sem filtro que a tela já
    busca — mesmo princípio que já valia para os filtros de setor."""
    linhas = [x if "id" in x else para_linha(x) for x in lista]
    return {"total": len(linhas)}
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest tests/test_consulta.py -v`
Expected: todos passam

- [ ] **Step 5: Commit**

```bash
git add consulta.py tests/test_consulta.py
git commit -m "feat: troca grupo minha_mao/terceiros por secretaria em para_linha/filtrar/resumo"
```

---

## Task 3: Camada de API

**Files:**
- Modify: `api/esquemas.py:26-59`
- Modify: `api/rotas_contratacoes.py:47-59`
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `consulta.para_linha`, `consulta.filtrar`, `consulta.resumo` (Task 2)
- Produces: `GET /api/contratacoes?q=&secretaria=&setor_demandante=&setor=&so_atrasadas=` — `secretaria`/`setor_demandante` substituem `grupo`/`secretaria` (sentido antigo). Consumido pela Task 4/5.

- [ ] **Step 1: Reescrever os testes existentes**

Em `tests/test_api.py`, a função `_pa` ganha um parâmetro `origem` (hoje é fixo no SQL) e a fixture `cliente` passa origens diferentes para os dois PAs, senão não dá para testar filtro por secretaria:

```python
def _pa(con, id_emissao, destino, objeto="Merenda escolar", elo="licitacao",
        etapa="Publicação", base=None, origem="PMM-SMS - Secretaria de Saúde"):
    con.execute(
        "INSERT INTO pa (hash, id_emissao, id_emissao_base, num, ano, id_assunto,"
        " assunto_nome, elo, objeto, data, origem_setor, destino_setor, situacao,"
        " total_despachos, etapa_atual, ultima_movimentacao, coletado_em)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (f"H{id_emissao}", id_emissao, base, id_emissao, 2026, 43208,
         "Pregão Eletrônico", elo, objeto, "2026-01-01",
         origem, destino, "Recebido", 0, etapa,
         "2026-07-26 10:00:00", "2026-07-28 00:00:00"))
```

Na fixture `cliente`, trocar as duas chamadas de `_pa` por:

```python
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    _pa(con, 2, "PMM-ADV-ADM - Procuradoria de Licitações", objeto="Asfalto",
        origem="PMM-SEDUC-C - Compras Educação")
```

Trocar `test_lista_devolve_resumo_e_linhas` por:

```python
def test_lista_devolve_resumo_e_linhas(cliente):
    d = cliente.get("/api/contratacoes").json()
    assert d["resumo"]["total"] == 2
    assert {l["secretaria"] for l in d["linhas"]} == {
        "Secretaria Municipal de Saúde", "Secretaria de Educação"}
```

Trocar `test_lista_filtra_por_grupo` por:

```python
def test_lista_filtra_por_secretaria(cliente):
    d = cliente.get("/api/contratacoes",
                    params={"secretaria": "Secretaria de Educação"}).json()
    assert [l["objeto"] for l in d["linhas"]] == ["Asfalto"]
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_api.py -v`
Expected: `test_lista_devolve_resumo_e_linhas` e `test_lista_filtra_por_secretaria` falham (`KeyError: 'secretaria'` no schema, ou 422 por parâmetro desconhecido)

- [ ] **Step 3: Implementar o esquema**

Em `api/esquemas.py`, na classe `Linha`, trocar:

```python
    parcial: bool
    irmaos: int
    grupo: str
    cobrado_ha: Optional[int] = None
```
por:
```python
    parcial: bool
    irmaos: int
    secretaria: str
    cobrado_ha: Optional[int] = None
```

Remover a classe `SetorContagem` inteira (não é mais usada). Trocar a classe `Resumo`:

```python
class SetorContagem(BaseModel):
    setor: str
    n: int
    grupo: str


class Resumo(BaseModel):
    total: int
    minha_mao: int
    terceiros: int
    por_setor: list[SetorContagem]
```
por:
```python
class Resumo(BaseModel):
    total: int
```

- [ ] **Step 4: Implementar a rota**

Em `api/rotas_contratacoes.py`, trocar a assinatura e o corpo de `listar`:

```python
@rotas.get("/contratacoes", response_model=esquemas.ListaContratacoes)
def listar(request: Request, q: str = "", secretaria: str = "",
           setor_demandante: str = "", setor: str = "", so_atrasadas: bool = False):
    ativas = consulta.ativas_do_ciclo(_espelho(request).cadeias())
    linhas = _com_sinal(request, ativas, [consulta.para_linha(c) for c in ativas])
    # O resumo conta o universo inteiro, não o filtrado: o cabeçalho tem que
    # continuar dizendo quanto existe enquanto o usuário estreita a busca.
    return esquemas.ListaContratacoes(
        resumo=consulta.resumo(linhas),
        linhas=consulta.ordenar(consulta.filtrar(
            linhas, q=q, secretaria=secretaria, setor_demandante=setor_demandante,
            setor=setor, so_atrasadas=so_atrasadas)),
    )
```

- [ ] **Step 5: Rodar e ver passar**

Run: `python -m pytest tests/test_api.py -v`
Expected: todos passam

- [ ] **Step 6: Commit**

```bash
git add api/esquemas.py api/rotas_contratacoes.py tests/test_api.py
git commit -m "feat: expoe secretaria e setor_demandante na API de contratacoes"
```

---

## Task 4: Tipos e cliente HTTP do frontend

**Files:**
- Modify: `web/src/tipos.ts`
- Modify: `web/src/api.ts`

**Interfaces:**
- Consumes: `GET /api/contratacoes` (Task 3)
- Produces: `Linha` com `secretaria: string` (sem `grupo`); `Resumo` só com `total`; `listarContratacoes(f: FiltroConsulta)` com `f.secretaria`/`f.setorDemandante` (mapeados para os query params `secretaria`/`setor_demandante`). Usados pelas Tasks 5-8.

Este passo é só troca de tipos/plumbing — não compila sozinho até a Task 8 (os componentes que ainda referenciam `grupo`/o `secretaria` antigo vão quebrar o `tsc` até serem ajustados). Isso é esperado: a verificação de tipo do projeto todo só fica verde no fim da Task 8, mesma situação que já valeu para a rodada anterior deste painel.

- [ ] **Step 1: Implementar `tipos.ts`**

Remover a linha `export type Grupo = "minha_mao" | "terceiros";`.

Trocar a interface `Linha`:
```ts
  parcial: boolean;
  irmaos: number;
  grupo: Grupo;
  cobrado_ha: number | null;
```
por:
```ts
  parcial: boolean;
  irmaos: number;
  secretaria: string;
  cobrado_ha: number | null;
```

Trocar a interface `Resumo`:
```ts
export interface Resumo {
  total: number;
  minha_mao: number;
  terceiros: number;
  por_setor: { setor: string; n: number; grupo: Grupo }[];
}
```
por:
```ts
export interface Resumo {
  total: number;
}
```

- [ ] **Step 2: Implementar `api.ts`**

Trocar `FiltroConsulta` e `listarContratacoes`:

```ts
export interface FiltroConsulta {
  q?: string;
  secretaria?: string;
  setorDemandante?: string;
  setor?: string;
  so_atrasadas?: boolean;
}

export function listarContratacoes(f: FiltroConsulta): Promise<ListaContratacoes> {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  if (f.secretaria) p.set("secretaria", f.secretaria);
  if (f.setorDemandante) p.set("setor_demandante", f.setorDemandante);
  if (f.setor) p.set("setor", f.setor);
  if (f.so_atrasadas) p.set("so_atrasadas", "true");
  return pegar(`/api/contratacoes?${p}`);
}
```

- [ ] **Step 3: Commit**

```bash
git add web/src/tipos.ts web/src/api.ts
git commit -m "feat: tipos e cliente HTTP com secretaria no lugar de grupo"
```

---

## Task 5: `agrupar.ts` — contagem compartilhada

**Files:**
- Create: `web/src/agrupar.ts`
- Test: `web/src/agrupar.test.ts`

**Interfaces:**
- Consumes: `Linha` (Task 4)
- Produces: `contar<T, K extends keyof T>(linhas: T[], campo: K) -> Map<string, number>`; `secretariasOrdenadas(linhas: Linha[]) -> { secretaria: string; n: number }[]`. Usados pelas Tasks 6 e 7.

- [ ] **Step 1: Escrever o teste que falha**

Criar `web/src/agrupar.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { contar, secretariasOrdenadas } from "./agrupar";
import type { Linha } from "./tipos";

describe("contar", () => {
  it("agrupa e conta por campo", () => {
    const linhas = [{ x: "a" }, { x: "b" }, { x: "a" }];
    const m = contar(linhas, "x");
    expect(m.get("a")).toBe(2);
    expect(m.get("b")).toBe(1);
  });

  it("lista vazia dá mapa vazio", () => {
    expect(contar([], "x" as never).size).toBe(0);
  });
});

function linha(p: Partial<Linha>): Linha {
  return {
    id: 1, objeto: "Obj", demandante: "Central", secretaria: "Secretaria de Administração",
    onde: "Licitação · Publicação", elo: "licitacao", ordem_elo: 1, etapa: "Publicação",
    setor: "Central", pa: "1/2026", dias: 10, normal: 2, quieto: 3, razao: 5,
    faixa: "age-2", parcial: false, irmaos: 0, cobrado_ha: null, ...p,
  };
}

describe("secretariasOrdenadas", () => {
  it("ordena por volume decrescente", () => {
    const linhas = [
      linha({ id: 1, secretaria: "Secretaria de Educação" }),
      linha({ id: 2, secretaria: "Secretaria de Administração" }),
      linha({ id: 3, secretaria: "Secretaria de Administração" }),
    ];
    expect(secretariasOrdenadas(linhas)).toEqual([
      { secretaria: "Secretaria de Administração", n: 2 },
      { secretaria: "Secretaria de Educação", n: 1 },
    ]);
  });

  it("lista vazia dá lista vazia", () => {
    expect(secretariasOrdenadas([])).toEqual([]);
  });
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd web && npx vitest run agrupar`
Expected: FAIL — `Failed to resolve import "./agrupar"`

- [ ] **Step 3: Implementar**

Criar `web/src/agrupar.ts`:

```ts
import type { Linha } from "./tipos";

// Contagem por valor, genérica: serve tanto pra "setor onde está" (Filtros)
// quanto pra "secretaria" (BarraSecretarias). Sai do universo sem filtro que
// o chamador já busca — a opção precisa continuar existindo depois de
// filtrar, senão não há como voltar atrás.
export function contar<T, K extends keyof T>(linhas: T[], campo: K): Map<string, number> {
  const m = new Map<string, number>();
  for (const l of linhas) {
    const chave = String(l[campo]);
    m.set(chave, (m.get(chave) ?? 0) + 1);
  }
  return m;
}

export function secretariasOrdenadas(linhas: Linha[]): { secretaria: string; n: number }[] {
  const m = contar(linhas, "secretaria");
  return [...m.entries()]
    .map(([secretaria, n]) => ({ secretaria, n }))
    .sort((a, b) => b.n - a.n);
}
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd web && npx vitest run agrupar`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add web/src/agrupar.ts web/src/agrupar.test.ts
git commit -m "feat: contagem compartilhada e ordenacao de secretarias por volume"
```

---

## Task 6: `BarraSecretarias.tsx`

**Files:**
- Create: `web/src/componentes/BarraSecretarias.tsx`

**Interfaces:**
- Consumes: `secretariasOrdenadas` (Task 5), `Linha` (Task 4)
- Produces: componente `BarraSecretarias({ todasAsLinhas, ativa, aoSelecionar })`. Usado pela Task 8.

Sem teste de renderização (convenção do projeto — só lógica pura é testada, e a lógica de ordenação já foi coberta na Task 5).

- [ ] **Step 1: Implementar**

Criar `web/src/componentes/BarraSecretarias.tsx`:

```tsx
import { secretariasOrdenadas } from "../agrupar";
import type { Linha } from "../tipos";

interface Props {
  todasAsLinhas: Linha[];
  ativa: string;
  aoSelecionar: (secretaria: string) => void;
}

export function BarraSecretarias(p: Props) {
  const itens = secretariasOrdenadas(p.todasAsLinhas);

  return (
    <nav className="barra-secretarias" aria-label="Secretaria demandante">
      <button
        type="button"
        className="barra-item"
        aria-pressed={p.ativa === ""}
        onClick={() => p.aoSelecionar("")}
      >
        <span>Todas as secretarias</span>
        <b>{p.todasAsLinhas.length}</b>
      </button>
      {itens.map((it) => (
        <button
          key={it.secretaria}
          type="button"
          className="barra-item"
          aria-pressed={p.ativa === it.secretaria}
          // Clicar na secretaria ativa desliga: mesmo padrão das fichas de
          // setor em Filtros.tsx.
          onClick={() => p.aoSelecionar(p.ativa === it.secretaria ? "" : it.secretaria)}
        >
          <span>{it.secretaria}</span>
          <b>{it.n}</b>
        </button>
      ))}
    </nav>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add web/src/componentes/BarraSecretarias.tsx
git commit -m "feat: barra lateral de secretarias"
```

---

## Task 7: `Filtros.tsx` — remove grupo, chips escopados por secretaria

**Files:**
- Modify: `web/src/componentes/Filtros.tsx` (reescrita quase completa)

**Interfaces:**
- Consumes: `contar` (Task 5), `Linha` (Task 4)
- Produces: `Filtros({ todasAsLinhas, secretaria, setorDemandante, setor, busca, soAtrasadas, aoMudarSetorDemandante, aoMudarBusca, aoMudarSetor, aoMudarAtrasadas, aoLimparTudo })` — sem mais `resumo`, `grupo`/`aoMudarGrupo`. Usado pela Task 8.

Sem teste de renderização (mesma convenção).

- [ ] **Step 1: Implementar**

Substituir o conteúdo inteiro de `web/src/componentes/Filtros.tsx` por:

```tsx
import type { Linha } from "../tipos";
import { contar } from "../agrupar";

interface Props {
  todasAsLinhas: Linha[];
  secretaria: string;
  setorDemandante: string;
  setor: string;
  busca: string;
  soAtrasadas: boolean;
  aoMudarSetorDemandante: (s: string) => void;
  aoMudarBusca: (q: string) => void;
  aoMudarSetor: (s: string) => void;
  aoMudarAtrasadas: (v: boolean) => void;
  aoLimparTudo: () => void;
}

const caixa = {
  padding: "0.5rem 0.7rem",
  border: "1px solid var(--linha)",
  borderRadius: 6,
  font: "inherit",
};

export function Filtros(p: Props) {
  const porSetor = contar(p.todasAsLinhas, "setor");
  const setores = [...porSetor.keys()].sort();

  // Os chips de setor demandante só fazem sentido dentro de uma secretaria
  // escolhida na barra lateral — sem secretaria selecionada seria a lista
  // achatada de antes, que foi exatamente o que a barra veio substituir.
  const naSecretaria = p.secretaria
    ? p.todasAsLinhas.filter((l) => l.secretaria === p.secretaria)
    : [];
  const porDemandante = contar(naSecretaria, "demandante");
  const demandantes = [...porDemandante.keys()].sort();

  const ativos = [p.busca, p.setor, p.setorDemandante, p.secretaria].filter(Boolean).length
    + (p.soAtrasadas ? 1 : 0);

  return (
    <>
      {p.secretaria && demandantes.length > 0 && (
        <div className="fichas">
          <span className="fichas-rotulo">setor demandante em {p.secretaria}</span>
          {demandantes.map((d) => (
            <button
              key={d}
              type="button"
              className="ficha"
              aria-pressed={p.setorDemandante === d}
              onClick={() => p.aoMudarSetorDemandante(p.setorDemandante === d ? "" : d)}
            >
              {d} <b>{porDemandante.get(d)}</b>
            </button>
          ))}
        </div>
      )}

      <div className="grupos">
        <input
          type="search"
          placeholder="Buscar por objeto ou número do PA"
          aria-label="Buscar por objeto ou número do PA"
          value={p.busca}
          onChange={(e) => p.aoMudarBusca(e.target.value)}
          style={caixa}
        />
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

- [ ] **Step 2: Commit**

```bash
git add web/src/componentes/Filtros.tsx
git commit -m "feat: filtros perdem os grupos, chips passam a ser escopados por secretaria"
```

---

## Task 8: `Gargalos.tsx` — estado, layout e cabeçalho institucional

**Files:**
- Modify: `web/src/telas/Gargalos.tsx` (quase completo)

**Interfaces:**
- Consumes: `BarraSecretarias` (Task 6), `Filtros` novo (Task 7), `listarContratacoes` (Task 4)

- [ ] **Step 1: Reescrever o corpo da tela**

Substituir o conteúdo inteiro de `web/src/telas/Gargalos.tsx` por:

```tsx
import { useEffect, useState } from "react";
import { listarContratacoes, lerColeta, ErroApi } from "../api";
import { BarraSecretarias } from "../componentes/BarraSecretarias";
import { Filtros } from "../componentes/Filtros";
import { Faixa } from "../componentes/Faixa";
import { dias, dur, desdeColeta } from "../formato";
import { DECRESCENTE_PRIMEIRO, ordenar } from "../ordenacao";
import type { Coluna } from "../ordenacao";
import { gravarFaixas, lerFaixas, piorou } from "../visita";
import type { Coleta, Linha, ListaContratacoes } from "../tipos";

interface Props { aoAbrir: (id: number) => void; aoPedirLogin: () => void; }

// Sessão pode cair a qualquer momento (dura 8h, a aba fica aberta o dia
// todo): 401 não é "falha ao consultar", é "reabra o login", nunca um
// código cru na tela. Função de módulo (não fecha sobre nada do componente)
// para não virar dependência que muda a cada render dos efeitos abaixo.
function seExpirouReabreLogin(e: unknown, aoPedirLogin: () => void): boolean {
  if (e instanceof ErroApi && e.status === 401) { aoPedirLogin(); return true; }
  return false;
}

export function Gargalos({ aoAbrir, aoPedirLogin }: Props) {
  const [dados, setDados] = useState<ListaContratacoes | null>(null);
  const [universo, setUniverso] = useState<Linha[]>([]);
  const [coleta, setColeta] = useState<Coleta | null>(null);
  const [erroColeta, setErroColeta] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [secretaria, setSecretaria] = useState("");
  const [setorDemandante, setSetorDemandante] = useState("");
  const [busca, setBusca] = useState("");
  const [setor, setSetor] = useState("");
  const [soAtrasadas, setSoAtrasadas] = useState(false);
  const [pioraram, setPioraram] = useState<Set<number>>(new Set());
  const [coluna, setColuna] = useState<Coluna | null>(null);
  const [desc, setDesc] = useState(false);

  // Falha ao consultar não é a mesma coisa que "ainda carregando" nem que
  // "nunca coletou": um painel de gestão que esconde a própria lacuna é pior
  // que nenhum painel. Os três estados têm que se distinguir na tela.
  useEffect(() => {
    lerColeta().then(setColeta)
      .catch((e) => { if (!seExpirouReabreLogin(e, aoPedirLogin)) setErroColeta(true); });
  }, [aoPedirLogin]);

  // Uma busca sem filtro, só para a barra lateral e as caixas de seleção:
  // elas têm que listar todas as secretarias/setores que existem, não só os
  // que sobraram do filtro atual, senão o usuário não consegue voltar atrás.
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

  useEffect(() => {
    // 250 ms de espera: sem isso cada tecla vira uma requisição.
    const t = setTimeout(() => {
      listarContratacoes({ q: busca, secretaria, setorDemandante, setor, so_atrasadas: soAtrasadas })
        .then((d) => { setDados(d); setErro(null); })
        .catch((e) => { if (!seExpirouReabreLogin(e, aoPedirLogin)) setErro(String(e)); });
    }, 250);
    return () => clearTimeout(t);
  }, [busca, secretaria, setorDemandante, setor, soAtrasadas, aoPedirLogin]);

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

  // Três estados, não dois: carregando (nada dito ainda), coleta conhecida
  // (há quanto tempo, vermelho se > 24 h) e falha ao consultar (avisa em
  // destaque, não fica em silêncio cinza como se ainda estivesse carregando).
  let textoColeta: string;
  let alertaColeta: boolean;
  if (erroColeta) {
    textoColeta = "não foi possível saber quando a coleta rodou";
    alertaColeta = true;
  } else if (!coleta) {
    textoColeta = "verificando coleta…";
    alertaColeta = false;
  } else {
    textoColeta = `coleta ${desdeColeta(coleta.coletado_em)}`;
    alertaColeta = coleta.coletado_em
      ? Date.now() - new Date(coleta.coletado_em.replace(" ", "T")).getTime() > 86_400_000
      : true;
  }

  // Três cliques: escolhe a coluna no sentido útil, inverte, volta à ordem de
  // gravidade do servidor. Sem a volta, não há como desfazer a ordenação.
  function clicar(c: Coluna) {
    const padrao = DECRESCENTE_PRIMEIRO.includes(c);
    if (coluna !== c) { setColuna(c); setDesc(padrao); return; }
    if (desc === padrao) { setDesc(!padrao); return; }
    setColuna(null);
  }

  const linhas = ordenar(dados?.linhas ?? [], coluna, desc);

  return (
    <div className="pagina">
      <header className="topo">
        <div>
          <div className="eyebrow">Prefeitura Municipal de Mafra</div>
          <h1 className="titulo">Painel de Acompanhamento de Compras</h1>
        </div>
        <div className="topo-meta">
          <span className="faixa-coleta" data-velho={alertaColeta ? "" : undefined}>
            {textoColeta}
          </span>
          <span className="total-contratacoes">
            {dados?.resumo.total ?? 0} contratações em andamento
          </span>
        </div>
      </header>

      <div className="corpo">
        <BarraSecretarias
          todasAsLinhas={universo}
          ativa={secretaria}
          aoSelecionar={(s) => { setSecretaria(s); setSetorDemandante(""); }}
        />

        <div className="conteudo">
          <Filtros
            todasAsLinhas={universo}
            secretaria={secretaria} setorDemandante={setorDemandante}
            setor={setor} busca={busca} soAtrasadas={soAtrasadas}
            aoMudarSetorDemandante={setSetorDemandante} aoMudarBusca={setBusca}
            aoMudarSetor={setSetor} aoMudarAtrasadas={setSoAtrasadas}
            aoLimparTudo={() => {
              setBusca(""); setSecretaria(""); setSetorDemandante("");
              setSetor(""); setSoAtrasadas(false);
            }}
          />

          <Faixa />

          {erro && <p style={{ color: "var(--age-3)" }}>Falha ao carregar: {erro}</p>}

          <table>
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
            <tbody>
              {linhas.map((l) => {
                const cor = l.faixa ? `var(--${l.faixa})` : "var(--age-0)";
                return (
                  <tr key={l.id} onClick={() => aoAbrir(l.id)}>
                    <td>
                      {l.parcial && <span className="selo">parcial</span>}
                      <button
                        type="button"
                        className="link-objeto"
                        onClick={(e) => { e.stopPropagation(); aoAbrir(l.id); }}
                      >
                        {l.objeto}
                      </button>
                      {pioraram.has(l.id) && <span className="selo selo-piorou">piorou</span>}
                      {l.irmaos > 0 && <span className="selo">+{l.irmaos} no mesmo nível</span>}
                      {l.cobrado_ha !== null && (
                        <span className="selo" style={{ background: "var(--age-3)", color: "var(--bg)" }}>
                          cobrado há {l.cobrado_ha}d, sem andar
                        </span>
                      )}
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
          {dados && linhas.length === 0 && (
            <p style={{ marginTop: "2rem", color: "var(--tinta-fraca)" }}>
              Nenhuma contratação com esses filtros.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Rodar e ver passar**

Run: `cd web && npx vitest run && npm run build`
Expected: os quatro arquivos de teste passam (16 testes, agora 18 com `agrupar.test.ts`), `tsc -b && vite build` sem erro — este é o ponto em que o projeto volta a compilar inteiro depois da Task 4.

- [ ] **Step 3: Commit**

```bash
git add web/src/telas/Gargalos.tsx
git commit -m "feat: tela liga a barra de secretarias e o cabecalho institucional"
```

---

## Task 9: `estilo.css` — layout de duas colunas, cabeçalho e tabela

**Files:**
- Modify: `web/src/estilo.css`

- [ ] **Step 1: Cabeçalho institucional**

Trocar:
```css
.topo { display: flex; align-items: baseline; justify-content: space-between;
  gap: 2rem; border-bottom: 1px solid var(--linha); padding-bottom: 1rem; }
.titulo { font-size: 1.5rem; font-weight: 700; letter-spacing: -0.015em; }
.faixa-coleta { font-size: 0.9rem; color: var(--tinta-fraca); }
.faixa-coleta[data-velho] { color: var(--age-3); font-weight: 600; }
```
por:
```css
.topo { display: flex; align-items: flex-end; justify-content: space-between;
  gap: 2rem; border-bottom: 1px solid var(--linha); padding-bottom: 1rem; }
.eyebrow { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.08em;
  color: var(--tinta-fraca); margin-bottom: 0.2rem; }
.titulo { font-size: 1.4rem; font-weight: 700; letter-spacing: -0.015em; }
.topo-meta { text-align: right; font-size: 0.85rem; color: var(--tinta-fraca); }
.total-contratacoes { display: block; font-weight: 600; color: var(--tinta);
  margin-top: 0.15rem; }
.faixa-coleta { font-size: 0.85rem; color: var(--tinta-fraca); }
.faixa-coleta[data-velho] { color: var(--age-3); font-weight: 600; }
```

- [ ] **Step 2: Barra lateral e coluna de conteúdo**

Adicionar, depois do bloco acima:

```css
/* Barra fixa + conteúdo: mesma lição do <select> que não pode encolher
   sozinho (comentário de .grupos abaixo), agora pro par barra/conteúdo
   inteiro. Sem media query ainda — telas estreitas continuam dívida
   registrada em DIVIDA.md, e essa barra fixa piora esse ponto cego. */
.corpo { display: flex; gap: 1.5rem; align-items: flex-start; margin-top: 1.2rem; }
.barra-secretarias { flex: 0 0 220px; display: flex; flex-direction: column;
  gap: 0.15rem; }
.barra-item { display: flex; justify-content: space-between; gap: 0.5rem;
  padding: 0.45rem 0.7rem; border: 0; background: none; border-radius: 6px;
  font: inherit; font-size: 0.9rem; text-align: left; color: var(--tinta);
  cursor: pointer; }
.barra-item b { font-variant-numeric: tabular-nums; font-weight: 600;
  color: var(--tinta-fraca); }
.barra-item[aria-pressed="true"] { background: var(--tinta); color: var(--bg); }
.barra-item[aria-pressed="true"] b { color: var(--bg); }
.barra-item:focus-visible { outline: 2px solid var(--tinta); outline-offset: 2px; }
.conteudo { flex: 1; min-width: 0; }
```

- [ ] **Step 3: Tabela — zebra e hover que não somem um no outro**

Trocar:
```css
tbody tr:hover { background: var(--superficie); }
```
por:
```css
/* Zebra e hover não podem usar a mesma cor: numa linha par já cinza,
   hover com o mesmo tom não muda nada visualmente. */
tbody tr:nth-child(even) { background: var(--superficie); }
tbody tr:hover { filter: brightness(0.97); }
```

- [ ] **Step 4: Verificar**

Run: `python verifica_contraste_claro.py`
Expected: `TODOS OS PARES PASSAM` — nenhum token novo foi criado (`.eyebrow`/`.total-contratacoes` usam `ink-muted`/`ink` sobre `bg`, já verificados; `.barra-item[aria-pressed]` usa `bg` sobre `ink`, mesma razão de contraste que `ink` sobre `bg` já verificado, a fórmula é simétrica).

- [ ] **Step 5: Commit**

```bash
git add web/src/estilo.css
git commit -m "feat: layout de duas colunas, cabecalho institucional e zebra na tabela"
```

---

## Task 10: verificação final e `DIVIDA.md`

**Files:**
- Modify: `DIVIDA.md` (seção sobre telas estreitas)

- [ ] **Step 1: Suíte inteira**

Run: `python -m pytest -q` e, em `web/`, `npx vitest run && npm run lint && npm run build`
Expected: verde nos quatro.

- [ ] **Step 2: Abrir no navegador**

```bash
python -m uvicorn api.main:app --port 8000
```

Conferir em **1366×768** e **1920×1080**:

- A barra lateral lista todas as secretarias com contratação ativa, sem truncar, "Todas as secretarias" no topo com o total.
- Clicar numa secretaria filtra a tabela e faz aparecer os chips de setor demandante dela; clicar de novo desliga.
- Trocar de secretaria limpa o chip de setor demandante que estava ligado.
- "limpar N filtros" conta a secretaria ativa e limpa a barra lateral junto com o resto.
- Cabeçalho mostra "Prefeitura Municipal de Mafra" / "Painel de Acompanhamento de Compras" à esquerda, coleta + total à direita.
- Tabela com zebra visível e hover perceptível tanto em linha par quanto ímpar.
- Nenhuma rolagem horizontal nas duas resoluções.

- [ ] **Step 3: Atualizar o `DIVIDA.md`**

Na seção que fala de telas estreitas (dentro de "Verificado no navegador em 2026-08-03"), acrescentar uma frase dizendo que a barra lateral fixa (220px) piora esse ponto cego — uma tela estreita agora disputa espaço entre a barra e a tabela, sem media query pra nenhum dos dois lados.

- [ ] **Step 4: Commit**

```bash
git add DIVIDA.md
git commit -m "docs: registra a verificacao no navegador da navegacao por secretaria"
```
