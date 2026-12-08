# Registro de acompanhamento nas contratações esquecidas

Data: 2026-08-04
Estado: aprovado para planejamento

## Problema

A rodada de 2026-08-04 criou a aba "Esquecidas": 254 contratações paradas há
mais de 90 dias, ainda no funil de compra. A spec daquela rodada define o
propósito da aba em uma frase: "a ação aqui não é cobrar, é decidir se revive
ou encerra".

**Essa decisão não pode ser registrada.** Medido contra o servidor rodando:

```
GET  /api/contratacoes/56049           -> 200   (a tela abre normalmente)
POST /api/contratacoes/56049/anotacoes -> 404   "Contratação não encontrada
                                                 no período coletado."
```

A causa é `api/rotas_anotacoes.py`, que restringe a escrita a
`consulta.ativas_do_ciclo`. Essa função ganhou o corte de etapa na mesma
rodada, e o efeito colateral não foi notado:

| Grupo | Aparece na tela | Aceita registro |
|---|---|---|
| Em andamento | 104 | 104 |
| **Esquecidas** | **254** | **0** |
| Ativas sem etapa | contadas no rodapé | **0** — aceitavam antes |

Dois agravantes:

1. **A mensagem de erro é falsa.** Diz "não encontrada no período coletado",
   mas a contratação está coletada e na tela: o usuário acabou de clicar nela.
   Quem tentar vai procurar defeito no lugar errado.
2. **É regressão parcial.** As 31 cadeias ativas sem etapa registrada
   aceitavam anotação antes de 2026-08-04. O corte que estreitou a lista
   operacional levou junto o direito de escrever nelas, sem que isso fosse
   pedido nem notado.

O comentário que justifica a restrição diz: "anotar cobrança numa contratação
encerrada ou fora do ciclo não faz sentido". O raciocínio continua correto
para **encerrada** e para **fora do ciclo**. As Esquecidas não são nenhum dos
dois: estão dentro do ciclo de compra, e são exatamente onde há decisão a
registrar.

## Decisão 1: o predicado de escrita é o ciclo de compra

A busca passa a acontecer sobre o **universo inteiro** de cadeias
(`espelho.cadeias()`), como já faz a rota de detalhe, e o predicado de escrita
é aplicado depois, sobre a cadeia encontrada:

```python
alvo["ciclo_compra"] and alvo["ponta"] is not None
```

Buscar no universo inteiro e filtrar depois é o que permite distinguir "não
existe" de "existe mas não aceita" (Decisão 2). Procurar dentro de uma lista
já filtrada colapsa as duas situações no mesmo 404, que é o defeito atual.

Cobertura resultante, medida no banco atual (1.576 cadeias):

- **813 cadeias** passam a aceitar registro (todas as do ciclo de compra)
- dessas, **389 estão alcançáveis na tela hoje**: 104 em andamento, 254
  esquecidas, 31 ativas sem etapa
- as outras **424** (contratos dormentes sem etapa registrada) não têm como
  ser alcançadas na tela hoje — não estão em nenhuma lista e não há link por
  contratação. Na prática nada muda para elas agora.

**Continua bloqueado**, e é o que a restrição sempre quis proteger:
contratação encerrada (todos os PAs finalizados, `ponta is None`) e
contratação que já saiu do ciclo (contrato vigente, em Execução).

**Por que o ciclo inteiro e não exatamente a união das duas listas.** Duas
razões. É uma regra só, em vez de um predicado composto que teria de ser
mantido em sincronia com as definições de `ativas_do_ciclo` e
`esquecidas_no_funil` — foi justamente um predicado divergindo do outro que
produziu este defeito. E os 424 passam a aceitar registro no dia em que
existir link por contratação, que o `DIVIDA.md` registra como "o primeiro
pedido que costuma vir"; amarrar a escrita à composição atual das listas
criaria a mesma armadilha de novo.

## Decisão 2: separar "não existe" de "não aceita"

Hoje as duas situações devolvem o mesmo 404 com o mesmo texto. Passam a ser
distintas:

| Situação | Resposta |
|---|---|
| `id_emissao` não está no espelho | `404` — "Contratação não encontrada no período coletado." (texto atual, agora verdadeiro) |
| Existe, mas fora do ciclo de compra | `409` — "Esta contratação saiu do ciclo de compra (contrato vigente ou encerrada): não há acompanhamento a registrar." |

O texto do 409 é o que a tela vai mostrar ao usuário (Decisão 3), então
precisa explicar a recusa sem jargão de código.

`409 Conflict` e não `400`: o pedido está bem formado, o conflito é com o
estado atual do recurso.

## Decisão 3: a tela mostra o motivo que o servidor deu

`web/src/api.ts` define `ErroApi` carregando só `status`. `Anotacoes.tsx`
trata 401 como sessão expirada e **qualquer outra falha** como "Não foi
possível gravar. Confira a conexão e tente de novo." Para uma recusa de
negócio isso é errado duas vezes: não é a conexão, e a explicação que o
servidor deu é descartada.

Sem esta decisão, a Decisão 2 não aparece para ninguém.

- `ErroApi` passa a carregar o `detail` do corpo da resposta quando houver
  (FastAPI devolve `{"detail": "..."}` em `HTTPException`). O corpo é lido de
  forma tolerante: resposta sem JSON, sem `detail`, ou com `detail` que não
  seja string deixa o campo indefinido em vez de quebrar o tratamento de erro.
- `Anotacoes.tsx` mostra esse texto quando existe, e cai na mensagem de
  conexão quando não existe — que é exatamente o caso de falha de rede real,
  em que não houve resposta nenhuma.

O 401 continua tendo tratamento próprio antes de tudo: ele não é uma
mensagem para ler, é uma instrução para reabrir o login preservando o
rascunho.

## O que fica igual, de propósito

- **Nenhum tipo novo de anotação.** "Observação" já registra o que se
  decidiu, e "cobrança" continua fazendo sentido num processo parado há 300
  dias: vale cobrar. Um tipo "decisão" seria vocabulário novo para o mesmo
  gesto — alguém anotou algo, numa data, sobre um processo — que a spec de
  2026-07-28 já decidiu não duplicar.
- **Os rótulos do formulário não mudam por aba.** O mesmo formulário serve às
  duas listas.
- **`destino`** continua copiado no momento da cobrança a partir de
  `ponta.destino_setor`, e funciona igual para qualquer cadeia com ponta.
- **`_com_sinal`** não muda: já é genérico sobre o universo que recebe, então
  o selo "cobrado há Nd, sem andar" passa a funcionar na aba Esquecidas sem
  nenhuma alteração.

## Casos de borda

- **Cadeia encerrada** (`ponta is None`): 409. O predicado testa `ponta` antes
  de qualquer acesso a ela, então não há risco de `NoneType`.
- **Cadeia que sai do ciclo entre a leitura e a escrita** (a coleta roda de
  hora em hora e pode mover a ponta para Execução enquanto a tela está
  aberta): o POST devolve 409 e a tela mostra o motivo. É o comportamento
  desejado; o dado mudou de verdade.
- **Anotação já gravada em cadeia que depois sai do ciclo**: nada acontece
  com ela. A anotação pertence ao PA (`id_emissao`), não à cadeia, e continua
  aparecendo no detalhe — comportamento herdado da spec de 2026-07-28.
- **Resposta de erro sem corpo JSON** (proxy, 502, conexão cortada):
  `ErroApi.detail` fica indefinido e a tela mostra a mensagem de conexão.

## Testes

**`tests/test_api.py`**
- registrar anotação numa cadeia dormente do funil (uma "Esquecida") → 201
- registrar numa cadeia ativa sem `etapa_atual` → 201, cobrindo a regressão
- registrar numa cadeia fora do ciclo de compra → 409, e não 404
- registrar num `id_emissao` inexistente → 404
- a anotação gravada numa Esquecida aparece no detalhe dela

**`web/src/api.test.ts`** (arquivo novo, lógica pura, sem renderização —
mesma convenção dos demais testes de frontend)
- `ErroApi` carrega o `detail` quando o corpo tem um
- corpo sem JSON, sem `detail`, ou com `detail` não-string deixa o campo
  indefinido sem lançar

Sem teste de renderização para `Anotacoes.tsx`: o projeto não tem
jsdom/testing-library, e a convenção é que componente não tem teste de
renderização.

## Fora de escopo

- Link por contratação e roteamento no navegador (segue no `DIVIDA.md`).
- Os 424 contratos sem rastreio continuam sem lugar na tela; esta rodada só
  os torna graváveis quando forem alcançáveis.
- O filtro "só as atrasadas" persistir ao trocar para a aba Esquecidas
  (Minor deferido na revisão anterior).
- O padrão ARIA das abas (Minor deferido na revisão anterior).
