# Registro nas contratações esquecidas — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permitir registrar acompanhamento nas 254 contratações da aba "Esquecidas" (hoje devolvem 404), e fazer a tela dizer o motivo real quando um registro for recusado.

**Architecture:** A escrita deixa de procurar dentro de `ativas_do_ciclo` e passa a procurar no universo inteiro, aplicando o predicado depois — é isso que permite separar "não existe" (404) de "existe mas não aceita" (409). O frontend passa a carregar o `detail` que o FastAPI devolve, para o motivo chegar à tela.

**Tech Stack:** Python (FastAPI, pytest), TypeScript/React (Vitest) — nenhuma dependência nova.

## Global Constraints

- Comentário só quando o "porquê" não é óbvio; identificadores e comentários em português, seguindo o estilo dos arquivos tocados.
- Nenhum tipo novo de anotação: "cobrança" e "observação" continuam sendo os dois.
- `cadeias.py` e `1doc_painel.py` não são tocados (domínio compartilhado com o painel de parede).
- Testes de frontend: só lógica pura. Componente não tem teste de renderização (o projeto não tem jsdom/testing-library).
- Spec completa: `docs/superpowers/specs/2026-08-04-registro-nas-esquecidas-design.md`.

---

## Task 1: o predicado de escrita e os dois erros

**Files:**
- Modify: `api/rotas_anotacoes.py`
- Modify: `api/cadeia_busca.py` (docstring desatualizada)
- Test: `tests/test_api.py`

**Interfaces:**
- Produces: `POST /api/contratacoes/{id}/anotacoes` passa a aceitar qualquer cadeia com `ciclo_compra` verdadeiro e `ponta` não nula; devolve `409` (não `404`) quando a cadeia existe mas saiu do ciclo. O texto do 409 é consumido pela Task 2, que o mostra na tela.

⚠️ **Um teste existente afirma o comportamento antigo e PRECISA mudar.**
`tests/test_api.py`, em `test_detalhe_de_contratacao_dormente_continua_acessivel`, termina com:

```python
    r2 = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "x"})
    assert r2.status_code == 404
```

Essa cadeia é `elo="licitacao"` com `ultima_movimentacao='2020-01-01'`: dormente, mas dentro do ciclo de compra — exatamente uma "Esquecida". Sob a regra nova ela passa a aceitar registro. **Trocar a asserção para `201` e ajustar a docstring do teste**, que hoje diz "só a escrita continua restrita". Não é o teste que está certo e a implementação errada: a spec muda esse comportamento de propósito.

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_api.py`, acrescentar (a fixture `cliente` já tem a cadeia "Esquecida", `id_emissao=3`):

```python
def test_registra_anotacao_numa_esquecida(cliente):
    # A aba "Esquecidas" existe para decidir se revive ou encerra, e a decisão
    # precisa poder ser registrada. Antes devolvia 404 dizendo "não encontrada
    # no período coletado" sobre uma contratação que está na tela.
    r = cliente.post("/api/contratacoes/3/anotacoes",
                     json={"tipo": "observacao", "texto": "decidido encerrar"})
    assert r.status_code == 201
    assert r.json()["texto"] == "decidido encerrar"


def test_anotacao_na_esquecida_aparece_no_detalhe_dela(cliente):
    cliente.post("/api/contratacoes/3/anotacoes",
                 json={"tipo": "cobranca", "texto": "cobrado o setor"})
    d = cliente.get("/api/contratacoes/3").json()
    assert [a["texto"] for a in d["anotacoes"]] == ["cobrado o setor"]


def test_registra_anotacao_em_ativa_sem_etapa(tmp_path):
    """Regressão: a cadeia ativa sem etapa registrada aceitava anotação até
    2026-08-04, e parou de aceitar quando `ativas_do_ciclo` ganhou o corte de
    etapa — a mesma função servia leitura e escrita."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise", etapa=None)
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "sem etapa, mas viva"})
    assert r.status_code == 201


def test_registro_em_contrato_fora_do_ciclo_devolve_409_e_nao_404(tmp_path):
    """404 diria "não encontrada", e ela existe: está na tela, alcançável pelo
    detalhe. O motivo real é outro, e a tela mostra esse texto ao usuário."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute(
        "UPDATE pa SET elo='contrato', assunto_nome='Gestão de Contratos e Atas',"
        " etapa_atual='Execução' WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 409
    assert "ciclo de compra" in r.json()["detail"]


def test_registro_em_contratacao_encerrada_devolve_409(tmp_path):
    """Cadeia com todos os PAs finalizados não tem ponta viva: não há
    acompanhamento a registrar, que é o que a restrição sempre quis proteger."""
    caminho = str(tmp_path / "cadeias.db")
    con = sqlite3.connect(caminho)
    con.executescript(DDL_TESTE)
    _pa(con, 1, "PMM-SADM-DGA-SCL-SAC - Central de Análise")
    con.execute("UPDATE pa SET situacao='Finalizado' WHERE id_emissao=1")
    con.commit()
    con.close()

    c = _cliente_logado(caminho, str(tmp_path / "acompanhamento.db"))
    r = c.post("/api/contratacoes/1/anotacoes",
               json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 409


def test_registro_em_id_inexistente_continua_404(cliente):
    r = cliente.post("/api/contratacoes/99999/anotacoes",
                     json={"tipo": "observacao", "texto": "x"})
    assert r.status_code == 404
```

E alterar o teste existente conforme o aviso acima: `assert r2.status_code == 404` vira `assert r2.status_code == 201`, e a frase "só a escrita continua restrita" sai da docstring (trocar por algo como "a escrita passou a aceitar toda contratação do ciclo desde 2026-08-04").

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest tests/test_api.py -v`
Expected: os cinco testes novos falham com 404 onde esperam 201/409; o teste alterado falha porque a implementação ainda devolve 404.

- [ ] **Step 3: Implementar**

Em `api/rotas_anotacoes.py`, substituir `_cadeia_com` por:

```python
def _cadeia_para_registro(request, id_emissao):
    """A cadeia de `id_emissao`, se ela aceita registro de acompanhamento.

    Busca no universo inteiro e aplica o predicado depois. Procurar dentro de
    uma lista já filtrada colapsa "não existe" e "não aceita" no mesmo 404 —
    era o que fazia a aba "Esquecidas" recusar registro alegando "não
    encontrada" sobre uma contratação que o usuário tinha acabado de abrir.
    """
    alvo = localizar(request.app.state.espelho.cadeias(), id_emissao)
    if alvo is None:
        raise HTTPException(404, "Contratação não encontrada no período coletado.")
    # Sem ponta viva (tudo finalizado) ou fora do funil (contrato vigente):
    # aí sim não há acompanhamento a registrar, que é o que a restrição
    # original queria proteger. Dormente NÃO entra aqui: é uma "Esquecida",
    # e decidir sobre ela é justamente o que a aba pede.
    if not alvo["ciclo_compra"] or alvo["ponta"] is None:
        raise HTTPException(409, "Esta contratação saiu do ciclo de compra "
                                 "(contrato vigente ou encerrada): não há "
                                 "acompanhamento a registrar.")
    return alvo
```

E em `anotar`, trocar as três primeiras linhas do corpo:

```python
    cadeia = _cadeia_para_registro(request, id_emissao)

    con = request.app.state.acompanhamento
```

(o `if cadeia is None: raise HTTPException(404, ...)` sai, porque `_cadeia_para_registro` já levanta).

Em `api/cadeia_busca.py`, o docstring do módulo afirma que "a escrita continua restrita às ativas do ciclo (anotar cobrança em contratação encerrada não faz sentido)". A segunda metade continua verdadeira, a primeira não. Reescrever para dizer que a escrita procura no mesmo universo e aplica o próprio predicado depois.

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest tests/test_api.py -v` e depois `python -m pytest -q`
Expected: verde nos dois.

- [ ] **Step 5: Commit**

```bash
git add api/rotas_anotacoes.py api/cadeia_busca.py tests/test_api.py
git commit -m "fix: esquecidas aceitam registro, e recusa devolve 409 em vez de 404"
```

---

## Task 2: a tela mostra o motivo que o servidor deu

**Files:**
- Modify: `web/src/api.ts`
- Create: `web/src/api.test.ts`
- Modify: `web/src/componentes/Anotacoes.tsx`

**Interfaces:**
- Consumes: o `409` com `detail` da Task 1
- Produces: `ErroApi.detalhe?: string`

Sem esta task a Task 1 não aparece para ninguém: hoje `Anotacoes.tsx` mostra "Não foi possível gravar. Confira a conexão e tente de novo." para qualquer falha que não seja 401, o que para uma recusa de negócio manda procurar defeito no lugar errado.

- [ ] **Step 1: Escrever o teste que falha**

Criar `web/src/api.test.ts`:

```ts
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, lerColeta } from "./api";

function resposta(status: number, corpo: string, tipo: string) {
  return new Response(corpo, { status, headers: { "Content-Type": tipo } });
}

afterEach(() => { vi.unstubAllGlobals(); });

describe("ErroApi", () => {
  it("carrega o motivo que o servidor deu", async () => {
    vi.stubGlobal("fetch", async () =>
      resposta(409, JSON.stringify({ detail: "saiu do ciclo de compra" }), "application/json"));
    const e = await lerColeta().catch((x) => x);
    expect(e).toBeInstanceOf(ErroApi);
    expect(e.status).toBe(409);
    expect(e.detalhe).toBe("saiu do ciclo de compra");
  });

  it("resposta sem JSON deixa o motivo indefinido", async () => {
    // Rede caída ou 502 de proxy: não há explicação de negócio para mostrar,
    // e quem trata cai na mensagem de falha técnica.
    vi.stubGlobal("fetch", async () => resposta(502, "<html>proxy</html>", "text/html"));
    const e = await lerColeta().catch((x) => x);
    expect(e.detalhe).toBeUndefined();
  });

  it("detail que não é string deixa o motivo indefinido", async () => {
    // O 422 de validação do FastAPI traz `detail` como lista de objetos.
    // Jogar isso na tela mostraria "[object Object]" ao usuário.
    vi.stubGlobal("fetch", async () =>
      resposta(422, JSON.stringify({ detail: [{ msg: "campo inválido" }] }), "application/json"));
    const e = await lerColeta().catch((x) => x);
    expect(e.detalhe).toBeUndefined();
  });
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd web && npx vitest run api`
Expected: falha porque `ErroApi` não tem `detalhe`.

- [ ] **Step 3: Implementar `api.ts`**

Substituir a classe `ErroApi` e acrescentar o auxiliar logo abaixo dela:

```ts
export class ErroApi extends Error {
  status: number;
  /** Motivo que o servidor deu, quando deu. Indefinido quando não houve corpo
   *  JSON (rede caída, 502 de proxy): aí não há explicação de negócio, e quem
   *  trata mostra a mensagem de falha técnica. */
  detalhe?: string;
  constructor(status: number, url: string, detalhe?: string) {
    super(`${status} em ${url}`);
    this.status = status;
    this.detalhe = detalhe;
  }
}

// O FastAPI devolve {"detail": "..."} em HTTPException. Leitura tolerante de
// propósito: o tratamento de erro não pode quebrar por causa de um corpo
// inesperado, e o `detail` do 422 de validação vem como lista, não string.
async function motivoDe(r: Response): Promise<string | undefined> {
  try {
    const corpo: unknown = await r.json();
    const d = (corpo as { detail?: unknown })?.detail;
    return typeof d === "string" ? d : undefined;
  } catch {
    return undefined;
  }
}
```

E nas duas funções que lançam o erro:

```ts
async function pegar<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new ErroApi(r.status, url, await motivoDe(r));
  return r.json() as Promise<T>;
}

async function enviar<T>(url: string, corpo?: unknown): Promise<T> {
  const r = await fetch(url, {
    method: "POST",
    headers: corpo === undefined ? undefined : { "Content-Type": "application/json" },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  if (!r.ok) throw new ErroApi(r.status, url, await motivoDe(r));
  return r.status === 204 ? (undefined as T) : (r.json() as Promise<T>);
}
```

- [ ] **Step 4: Implementar `Anotacoes.tsx`**

No `catch` do `enviar`, inserir um ramo entre o 401 e o genérico:

```tsx
      if (erro instanceof ErroApi && erro.status === 401) {
        setErro("Sua sessão expirou. Entre de novo; o texto foi guardado.");
        aoPedirLogin();
      } else if (erro instanceof ErroApi && erro.detalhe) {
        // O servidor explicou a recusa (ex.: contratação fora do ciclo de
        // compra). "Confira a conexão" aqui manda procurar defeito no lugar
        // errado — não há nada errado com a conexão.
        setErro(erro.detalhe);
      } else {
        // Cobre erro do servidor sem explicação e rede caída: sem este ramo,
        // a rejeição do fetch só reabilitava o botão em silêncio, e quem
        // registrou a cobrança saía da tela achando que tinha gravado.
        setErro("Não foi possível gravar. Confira a conexão e tente de novo.");
      }
```

O 401 continua sendo tratado primeiro: não é mensagem para ler, é instrução para reabrir o login preservando o rascunho.

- [ ] **Step 5: Rodar e ver passar**

Run: `cd web && npx vitest run && npm run lint && npm run build`
Expected: verde nos três (26 testes: os 23 de antes mais os 3 novos).

Se `Response` não existir no ambiente do Vitest (Node antigo), use `vi.stubGlobal("fetch", async () => ({ ok: false, status: 409, json: async () => ({ detail: "..." }) }))` em vez de construir `Response` — o que importa é o formato que `pegar`/`enviar` consomem, não a classe.

- [ ] **Step 6: Commit**

```bash
git add web/src/api.ts web/src/api.test.ts web/src/componentes/Anotacoes.tsx
git commit -m "feat: tela mostra o motivo da recusa em vez de culpar a conexao"
```

---

## Task 3: verificação final

**Files:**
- Modify: `web/dist/` (rebuild), `DIVIDA.md`

- [ ] **Step 1: Suíte inteira**

Run: `python -m pytest -q` e, em `web/`, `npx vitest run && npm run lint && npm run build`
Expected: verde nos quatro.

- [ ] **Step 2: Conferir no navegador**

```bash
python -m uvicorn api.main:app --port 8000
```

O servidor **precisa ser reiniciado** se já estiver rodando: a mudança é em Python e não recarrega sozinha (é a armadilha que o `OPERACAO.md` passou a documentar na rodada anterior).

Logar e conferir, na aba "Esquecidas":

- Abrir uma contratação, registrar uma observação: grava, aparece na lista de anotações abaixo e o formulário limpa.
- Registrar uma cobrança e voltar à lista: a linha ganha o selo "cobrado há Nd, sem andar" (o `_com_sinal` já é genérico, então isso deve funcionar sem ter sido tocado — se não funcionar, é achado, não ajuste).
- Na aba "Em andamento", registrar continua funcionando como antes.

- [ ] **Step 3: Registrar no `DIVIDA.md`**

Acrescentar, na seção "Limites conhecidos, aceitos", uma linha registrando que o predicado de escrita passou a ser o ciclo de compra inteiro (813 cadeias), enquanto só 389 são alcançáveis pela tela hoje: as 424 restantes só ficam graváveis quando existir link por contratação. É consequência aceita da Decisão 1 da spec, não descuido.

- [ ] **Step 4: Reconstruir o `web/dist`**

Run: `cd web && npm run build`
Produção serve `web/dist`, não `web/src`.

- [ ] **Step 5: Commit**

```bash
git add web/dist DIVIDA.md
git commit -m "build: reconstroi dist e registra o alcance do predicado de escrita"
```
