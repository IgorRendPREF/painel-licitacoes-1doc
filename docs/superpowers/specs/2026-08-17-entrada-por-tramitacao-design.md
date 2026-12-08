# Entrada por tramitação: o que o painel considera vivo

Data: 2026-08-17
Estado: aprovado para planejamento

## Problema

Quem abre o sistema hoje encontra, nas primeiras linhas, contratações paradas
há 300 a 724 dias. O pedido que originou este spec foi: *"entrar no sistema traz
várias atrasadas com centenas de dias, mas podem só não terem sido finalizadas
na 1Doc, sendo coisas de 2025 ou até antes. Devemos focar, ao entrar no sistema,
em coisas recentes"*.

A desconfiança está certa. A causa, medida, é outra.

### O sinal de vida do painel está contaminado

`cadeias.py:209-210` decide ativa vs dormente com uma linha:

```python
quieto = dias_desde(ponta.get("ultima_movimentacao"), hoje)
estado = "ativa" if (quieto is not None and quieto <= janela_ativa) else "dormente"
```

`ultima_movimentacao` vem de `data_hora_ultima_movimentacao_gmt` do 1Doc, que é
a data de **qualquer** evento — inclusive arquivamento de caixa. E arquivar, no
1Doc, é ação da caixa de cada setor, não do processo: o setor de origem limpa a
caixa dele e o processo segue aberto no destino.

O efeito é que uma faxina de caixa ressuscita um processo morto. PA 4163/2024,
a primeira linha da tela em 2026-08-17:

```
2024-12-20  Arquivado             Central de Análise de Compras
2024-12-20  Parou de acompanhar   Central de Análise de Compras
2026-07-14  Arquivado             Diretoria de Engenharia   ← lido como "mexeu há 33 dias"
```

Última tramitação real: **22/08/2024**. O painel o classifica como ativo, e ele
ocupa o topo da lista operacional com "724 dias".

### O tamanho

Medido contra a coleta de 2026-08-17, chamando `/despachos` das 116 cadeias da
lista operacional:

| | Linhas |
|---|---|
| Lista operacional hoje | 116 |
| Tramitaram nos últimos 90 dias (vivas) | **91** |
| Não tramitam há mais de 90 dias (fantasmas) | **25** |

Os 25 fantasmas por ano do PA inicial: 2024 → 5, 2025 → 5, **2026 → 15**.

### Por que o filtro de ano não resolve

O filtro de ano padrão 2026, pedido no enunciado, erra nos dois sentidos:

- **Deixa passar 15 dos 25 fantasmas**, que são PAs de 2026 (2834, 4103, 5584,
  3136, 6600, 6773 entre eles) — nasceram este ano e não tramitam há meses.
- **Esconde 7 cadeias antigas que estão vivas.** A pior delas é o PA 6947/2025,
  "Solicitação de Credenciamento": tramitou em **14/08/2026, três dias antes da
  medição**, circulando entre a Secretaria de Assistência Social e o CREAS, e
  está travado em "Liberação e Bloqueio de Saldo" desde maio de 2025. É o
  gargalo mais legítimo da tela inteira, e o ano de nascimento o apagaria.

O eixo certo não é quando o processo nasceu, é **quando alguém o passou adiante
pela última vez**.

### O discriminador está nos próprios dados

As movimentações do 1Doc separam os dois casos sem ambiguidade:

| Campo | Tramitação | Arquivamento de caixa |
|---|---|---|
| `destino_setor` | preenchido | `null` |
| `arquivamento` | `null` | preenchido (`"1"`) |
| `id_emissao_evento` | `null` | preenchido |

Exemplo real, PA 6947/2025:

```json
{"data":"2026-08-14","evento":null,"origem_setor":"CREAS (Coordenação)",
 "destino_setor":"Secretaria de Assistência Social e Habitação","arquivamento":null}
{"data":"2026-08-14","evento":"Arquivado","origem_setor":"Execução Orçamentária",
 "destino_setor":null,"arquivamento":"1"}
```

**Regra: evento com `destino_setor` preenchido é tramitação. O resto não é.**

## Decisões

### Decisão 1 — `ultima_tramitacao` vira o sinal de vida

Coluna nova na tabela `pa`, preenchida em `gravar_pa` a partir das movimentações
que a coleta **já tem em mãos**: nenhuma chamada extra à API do 1Doc, nenhum
custo de coleta. Valor: `data_hora_gmt` do último evento com `destino_setor`
preenchido.

`cadeias.carregar` passa a derivar `dias_sem_mover` dela. É a única linha que
decide ativa vs dormente, então a correção inteira acontece num ponto só.
`ultima_movimentacao` continua gravada — sai da decisão, não do banco.

### Decisão 2 — sem tramitação nenhuma, conta a idade do PA

PA que nunca tramitou não é PA abandonado: pode ser PA que acabou de nascer. O
13340/2026 é exatamente isso — criado em 10/08/2026, arquivado pela origem no
mesmo minuto, zero tramitações. Com a regra crua ele viraria `None` → dormente →
faxina no dia seguinte ao nascimento.

**Sem tramitação, `dias_sem_mover` é a idade desde `pa.data`.** O 13340 fica na
lista operacional com 7 dias, que é a verdade: chegou na Central de Análise e
ninguém deu início.

**A regra vale na gravação, não na leitura**, e isso é o que a torna
implementável: se `ultima_tramitacao` ficasse nula para o PA que nunca tramitou,
nulo passaria a significar duas coisas incompatíveis — "nunca tramitou" e "linha
ainda não recoletada" — e o fallback da Decisão 1 não teria como escolher entre
elas. Então `gravar_pa` grava `ultima_tramitacao = <última tramitação> or
pa.data`. Nulo passa a significar **só** "ainda não recoletada", que é o que o
fallback precisa saber.

### Decisão 3 — três listas, cortadas por tempo sem tramitar

| Lista | Regra | O que o usuário faz | Ordem |
|---|---|---|---|
| **Em andamento** | tramitou nos últimos 90 dias | cobra quem está segurando | por excesso sobre o normal da etapa (como hoje) |
| **Esquecidas** | 90 a 180 dias sem tramitar | decide se revive ou encerra | mais parada primeiro |
| **A conferir** | mais de 180 dias sem tramitar | fecha no 1Doc | mais parada primeiro, com link direto para o 1Doc |

**Fronteiras, sem ambiguidade:** `0 ≤ dias ≤ 90` → Em andamento; `90 < dias ≤
180` → Esquecidas; `dias > 180` → A conferir. Os valores exatos 90 e 180 ficam
na lista **menos** grave das duas que os disputam.

"Em andamento" mantém o corte de etapa que entrou em 2026-08-17: contrato sem
etapa registrada continua fora, instrução e licitação sem etapa continuam
dentro, porque ali não ter etapa é o gargalo. Esse predicado não é substituído
pelo corte de tramitação, é somado a ele.

O corte é só por tempo. Não usa etapa terminal ("Deserta, Fracassada, Revogada
ou Anulada") nem handoff sem filho como sinal: os dois estão levantados em
`SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md`, e aquele documento condiciona seu uso a
uma conferência manual no 1Doc que ainda não foi feita. Tempo sem tramitar é
mensurável hoje, sem interpretar nada.

"Em andamento" mantém o nome que a tela já usa. "Cobrança" foi considerado e
descartado: o vocabulário da tela já é este.

### Decisão 4 — a faxina herda o recorte do funil

"A conferir" só aceita `elo` em instrução ou licitação, igual às Esquecidas de
hoje. Sem esse recorte ela nasce com os 426 contratos dormentes sem etapa
registrada dentro, e faxina de 400 itens não é feita por ninguém — a aba viraria
o mesmo depósito, só que com nome novo. Contrato continua onde está: na linha de
honestidade do rodapé, contada por `sem_rastreio`.

### Decisão 5 — o ano é lente, não corte, e a faxina é exceção

O filtro de ano do PA inicial entra na barra de filtros, ao lado de secretaria e
setor. Valor inicial **2026** em "Em andamento" e "Esquecidas"; **todos os anos**
em "A conferir".

A exceção não é capricho: a fila de faxina é feita de coisa velha por definição
(218 das 261 esquecidas de hoje são de 2024/2025). Com padrão 2026 nas três, o
usuário abriria "A conferir" e veria lista vazia — que é o pior resultado
possível, porque some o problema **e** some a fila de trabalho.

Depois da Decisão 1, o ano deixa de carregar peso: quem limpa a entrada é a
tramitação. Ele fica porque responde a outra pergunta legítima, "me mostra só o
que nasceu neste exercício".

**Onde mora o valor inicial:** na tela. A rota recebe `ano` e filtra pelo que
receber; sem `ano`, não filtra. O padrão 2026 (e a exceção da faxina) é decisão
de apresentação, e a API não deve carregar uma regra que muda de ano em ano —
senão em janeiro alguém precisa lembrar de mexer no servidor.

**O ano filtrado é o do PA inicial** (`cadeia["raiz"]["ano"]`), como pedido, não
o da ponta. Isso significa que 3 cadeias nascidas em 2025 com PA de 2026 na
ponta ficam de fora do padrão — número medido em 2026-08-17, e aceito: quem
quiser vê-las troca o filtro.

### Decisão 6 — a entrada mostra três blocos, não três abas

Os três números viram blocos clicáveis acima da lista; o bloco selecionado é a
lista aberta. Cada bloco carrega a contagem e a ação daquela pilha:

```
┌──────────────────────┬──────────────────────┬──────────────────────┐
│ 91                   │ ...                  │ ...                  │
│ Em andamento         │ Esquecidas           │ A conferir           │
│ tramitou nos últimos │ 90 a 180 dias sem    │ +180 dias — provável │
│ 90 dias — é aqui que │ tramitar — revive    │ que já tenha acabado,│
│ se cobra             │ ou encerra           │ falta fechar no 1Doc │
└──────────────────────┴──────────────────────┴──────────────────────┘
```

O `PRODUCT.md` separa os dois públicos: secretário quer o agregado, a Central
quer a densidade. Os blocos entregam o agregado em três números sem tirar a
lista de ninguém.

Descartada a variante que agrupa a lista por faixa de gravidade com subtítulos:
quebra a ordenação por urgência em compartimentos, e o pior item de um grupo
passa a aparecer visualmente acima de um item pior do grupo anterior.

### Decisão 7 — a coluna "Mexeu há" vira "Tramitou há"

Mesmo lugar na tabela, número diferente e nome honesto. É o número que decide em
que lista a linha caiu, então precisa estar visível: sem ele, a mudança de
composição das listas fica inexplicável para quem usa.

## Dimensionamento

Simulado com as regras acima sobre a coleta de 2026-08-17, lendo `/despachos`
das 821 cadeias do ciclo de compra (748 com tramitação registrada, 73 sem
nenhuma — essas entram pela idade do PA, Decisão 2):

| Lista | Antes | Depois |
|---|---|---|
| Em andamento | 116 | **102** |
| Esquecidas | 261 | **49** |
| A conferir | — | **223** |
| Sem rastreio (rodapé) | 444 | **447** |
| Soma | 821 | 821 |

A soma fecha o universo do ciclo nos dois lados, que é o teste de que as
listas particionam de verdade.

Com o filtro de ano em 2026, a entrada abre com **95 linhas** (2023 → 1,
2025 → 6, 2026 → 95 nas 102). Era este o pedido original — "focar em coisas
recentes" —, e vale notar que a correção de tramitação sozinha já fez o
trabalho maior: das 14 linhas que saem da entrada, o ano derruba mais 7.

"Esquecidas" cai de 261 para 49 porque 223 das antigas eram, na verdade,
faxina: paradas há mais de 180 dias, com toda a chance de já terem acabado sem
ninguém fechar no 1Doc. É o número que o `SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md`
estimou em "~100 das 254" pela leitura das etapas; medido por tempo sem
tramitar, é maior.

## Arquitetura

O corte por camada é o que já existe; nada de módulo novo.

| Camada | Arquivo | Mudança |
|---|---|---|
| Coleta | `1doc_cadeia_licitacao.py` | `ultima_tramitacao` derivada das movimentações em `gravar_pa`; coluna no `CREATE TABLE` |
| Espelho | `espelho.py` | migração idempotente da coluna nova |
| Domínio | `cadeias.py` | `quieto` deriva de `ultima_tramitacao`, com os fallbacks das Decisões 1 e 2 |
| Domínio | `consulta.py` | `esquecidas_no_funil` vira faixa 90-180; nasce `a_conferir`; `sem_rastreio` continua por complemento |
| HTTP | `api/rotas_contratacoes.py`, `api/esquemas.py` | `lista` aceita `a_conferir`; parâmetro `ano`; `resumo` ganha o terceiro contador |
| Tela | `web/src/telas/Gargalos.tsx`, `tipos.ts` | blocos no lugar das abas, seletor de ano, coluna renomeada, link 1Doc na faxina |

**Fluxo de dados** (inalterado em forma): coleta grava no espelho → `cadeias.
carregar` monta as cadeias → `consulta` reparte em três listas e projeta linhas
→ rota serve JSON → tela desenha. A mudança inteira é *qual campo* alimenta o
`quieto` e *onde* o corte cai.

## Casos de borda

1. **Coluna vazia entre a subida do código e a primeira coleta.** As linhas
   existentes nascem sem `ultima_tramitacao`. Fallback para `ultima_movimentacao`
   enquanto for nula: o comportamento é o de hoje, nada quebra. `atualizar_abertos`
   já busca `/despachos` de todo PA aberto, então uma coleta normal preenche
   tudo que importa; PA finalizado pode ficar sem, e não faz falta.
2. **PA sem tramitação nenhuma** — Decisão 2, resolvido na gravação: a coluna
   recebe `pa.data`. Na leitura ele é indistinguível de um PA que tramitou
   naquele dia, que é exatamente a semântica desejada.
3. **PA sem `data` e sem tramitação.** Não deve existir, mas se existir a coluna
   fica nula, o fallback cai em `ultima_movimentacao` e, se essa também for
   ilegível, `quieto = None` → dormente, como hoje. Não inventar data.
4. **Cadeia com ponta encerrada** — já tratada em `cadeias.py`, não muda.
5. **O painel de parede muda junto.** `cadeias.py` é domínio compartilhado com
   `1doc_painel.py`, e o `DIVIDA.md` avisa que critério de fim de cadeia mexe nos
   dois sistemas ao mesmo tempo. Aqui o efeito é o mesmo e é desejável — a TV
   também para de mostrar fantasma — mas as contagens da parede mudam no mesmo
   dia, sem tocar naquele arquivo. Registrar em `DIVIDA.md`.
6. **Fuso.** `data_hora_gmt` é o campo já usado por `ultima_movimentacao`; usar o
   mesmo, não `data` + `hora` local, para não introduzir uma segunda convenção.

## Testes

Os cortes têm fixture própria em `tests/test_consulta.py` (`cadeia()`), e a
extração de tramitação é função pura sobre a lista de movimentações — os dois
testam sem rede.

- `ultima_tramitacao` ignora evento de arquivamento e pega o último com
  `destino_setor`; caso real do 4163/2024 (arquivamento de 2026 depois de
  tramitação de 2024) como fixture.
- Sem tramitação nenhuma → cai na idade do PA (13340/2026 como fixture).
- Coluna nula → fallback para `ultima_movimentacao`.
- As três listas particionam o universo do ciclo junto com `sem_rastreio`
  (estender o teste que já existe, `test_as_tres_contagens_particionam_o_universo`).
- Fronteiras exatas: 90 dias fica em Em andamento, 91 vai para Esquecidas; 180
  fica em Esquecidas, 181 vai para A conferir.
- "A conferir" recusa contrato.
- Rota aceita `lista=a_conferir` e `ano`, e o `resumo` continua contando o
  universo inteiro, não o filtrado.

## Fora de escopo

- Etapa terminal e handoff sem filho como sinal de fim (depende da conferência
  manual que o `SUSPEITA_PROCESSOS_NAO_FINALIZADOS.md` exige).
- Régua para linha sem etapa registrada — dívida aberta em `DIVIDA.md`, some da
  ordenação por excesso e continua no fim da lista.
- Link por contratação / roteamento no navegador, que tornaria os 426 contratos
  alcançáveis. Continua na dívida.
- Fechar processo no 1Doc a partir do painel. A faxina leva ao 1Doc; quem fecha
  é o 1Doc.
