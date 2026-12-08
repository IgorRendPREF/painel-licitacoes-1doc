# Acompanhamento por abertura — design

Data: 2026-10-15. Branch: `acompanhamento-por-abertura` (a partir de `master` em 8f2bf10).

## Objetivo

O sistema é do **Secretário de Administração**. Ele precisa de duas coisas:
**acompanhar as compras recentes** e **ver onde estão travando**. A higienização
dos processos velhos não é tarefa dele e fica fora deste trabalho: a fila
"A conferir" continua existindo como está, só sai da vista principal.

Critério de sucesso: ao abrir a tela, o Secretário vê em menos de dez segundos
(1) quantas compras foram abertas no período e em que fase estão, (2) qual setor
segura mais atraso e (3) quais compras estão piores, com quem estão e há quanto
tempo — sem que uma compra recente que travou suma da lista.

O que o usuário disse: o filtro principal é a **data de abertura**, com opção de
ampliar o período; o gargalo é visto **por setor onde o processo está**; e ele
deu liberdade para melhorar o desenho além disso. O resto é decisão deste
documento, justificada abaixo.

## O que está errado hoje (motivação medida)

1. **"Onde está" mostra o setor errado.** `para_linha` usa `pa.destino_setor`,
   que é o destinatário da *emissão original* do PA, não onde ele está agora.
   Em 5 de 6 PAs sorteados do funil (2026-10-15) o local real era outro — o PA
   9310/2026 aparecia na "Procuradoria de Licitações", mas foi tramitado para a
   Divisão de Contratos em 19/06. A coluna "Onde está", o filtro "setor onde
   está" e a parede de TV (`1doc_painel.py:145`) herdam o erro. Um resumo de
   gargalo por setor construído sobre esse campo sairia errado.
2. **Compra recente que trava some da lista principal.** As abas cortam por
   tempo sem tramitar (90/180 dias). Uma requisição aberta há 4 meses e parada
   há 100 dias sai de "Em andamento" e vai para "Esquecidas" — justamente o
   gargalo que o Secretário mais precisa ver.
3. **Período é grosseiro.** O único recorte temporal por abertura é o ano
   (padrão 2026), que em outubro mistura compras de 10 meses atrás com as de
   ontem.
4. **Processo sem etapa vai para o fim.** 23 das 109 compras recentes no ciclo
   não têm etapa registrada; sem mediana, ficam sem "além do normal" e caem no
   rodapé da ordenação — mas no funil, *não ter começado* é gargalo
   (`DIVIDA.md`, "Ativa sem etapa não tem régua").

## Fatos que sustentam as decisões (base de 2026-10-15)

- Compras = cadeias cuja **raiz** está em instrução ou licitação (nasceram como
  Requisição de Compra / modalidade). Cadeias com raiz em contrato ("Gestão de
  Contratos e Atas", aditivos, AF) são gestão de contrato, não compra nova.
- Compras por período de abertura (raiz `data`):

  | aberto nos últimos | total | em andamento | contratadas | encerradas sem contrato |
  |---|---|---|---|---|
  | 30 dias | 22 | 21 | 1 | 0 |
  | 90 dias | 58 | 51 | 4 | 3 |
  | 6 meses | 139 | 101 | 31 | 7 |
  | 12 meses | 283 | 193 | 78 | 12 |
  | tudo | 804 | 404 | 256 | 144 |

- Tempo da abertura até o primeiro PA de contrato: mediana **67 dias**, p75 102
  (compras abertas nos últimos 12 meses; n=91). Histórico: mediana 78.
- Tempo da criação do PA até a primeira etapa registrada, por elo: instrução
  2,5 dias (p75 6,5), licitação 4,5 (7,5), contrato 5,6 (12,6).
- A última tramitação (`movimentacoes[]` com `destino_setor`) traz o setor
  atual com `sigla` em `v_destino_id_setor`, a pessoa (`destino_usuario`), o
  texto do despacho (`conteudo`, HTML) e `privado`.

## Decisões

### D1. "Onde está" passa a vir da última tramitação

Na coleta, `gravar_pa` grava seis colunas novas em `pa`, extraídas do último
item de `movimentacoes()` com `destino_setor` preenchido:

| coluna | origem |
|---|---|
| `setor_atual` | `"{sigla} - {setor}"` de `v_destino_id_setor` (mesmo formato de `destino_setor`, para `_curto` e `secretaria_de` funcionarem sem mudança); só o nome se não houver sigla |
| `usuario_atual` | `destino_usuario` |
| `despacho_texto` | `conteudo` sem HTML, entidades desfeitas, espaços colapsados, até 600 caracteres; **nulo se `privado == "1"`** |
| `despacho_autor` | `origem_usuario` |
| `despacho_em` | `data_hora_gmt` |
| `despacho_privado` | 1 se `privado == "1"`, senão 0 — para a tela distinguir "sigiloso" de "sem texto" |

PA que nunca tramitou: `setor_atual = destino_setor` (aí o destinatário
original *é* onde ele está), demais nulos. Migração por `ALTER TABLE ... ADD
COLUMN` em `conectar()`, como foi feito com `ultima_tramitacao`.

Leitura: tudo que hoje exibe "setor onde está" passa a usar
`setor_atual or destino_setor` — `consulta.para_linha` e `1doc_painel.py:145`.
O `or` cobre linha ainda não recoletada. É troca de rótulo, não de métrica, por
isso a parede de TV entra junto (a métrica dela continua intocada, ver
`DIVIDA.md`, "Duas métricas de urgência").

O valor só existe depois de recoletar: a rodada de atualização completa dos PAs
abertos tem que rodar de novo após o deploy (≈ 1h30 com 2 em paralelo, medido
nesta sessão). Até lá o `or` mantém a tela funcionando com o valor antigo.

Por que a última tramitação e não `setores_envolvidos` com `arquivado=0`: essa
lista acumula 6-8 caixas por PA que nunca arquivaram; não diz onde está.

Limite aceito: tramitação para vários destinos ao mesmo tempo existe no 1Doc;
fica o último destino registrado. Não medido; anotar em `DIVIDA.md`.

### D2. A tela principal vira "compras abertas no período"

Uma lista só, no lugar das abas "Em andamento" e "Esquecidas". Entra toda
**compra** (D-fatos: raiz em instrução/licitação) cuja raiz foi aberta dentro
do período escolhido, **ande ou não ande**.

Cada compra recebe uma `situacao`, decidida no servidor (`consulta.py`):

- `andamento` — `ciclo_compra` verdadeiro (ponta viva no funil, ou contrato
  ainda não vigente). Inclui as dormentes: é aqui que a compra parada aparece.
- `contratada` — algum membro da cadeia está em contrato ou execução e ela não
  está mais no ciclo.
- `encerrada` — todos os PAs finalizados sem nunca chegar a contrato
  (cancelada, deserta, desistência…).

Seletor de período (botões segmentados, no topo): **30 dias · 3 meses ·
6 meses · 12 meses · tudo**. Padrão **6 meses**: cobre a mediana (67 dias) e o
p75 (102) do tempo até contrato com folga, e abre com ~100 compras em
andamento — uma tela útil, não uma lista de 400.

Corte por data: `raiz.data >= hoje - N dias`. Cadeia parcial (raiz que não
temos) tem data de abertura posterior à real; continua com o selo "parcial",
que já existe, e o tooltip dele passa a dizer "aberta antes desta data".

A aba "A conferir" sai da barra de abas e vira uma linha discreta no rodapé
("254 compras paradas há mais de 180 dias aguardam conferência →") que abre a
lista como ela é hoje. Nenhuma regra dela muda.

### D3. Régua do período (fases), no topo

Uma barra horizontal única, proporcional, com a contagem por fase das compras
do período:

`Instrução 34 → Licitação 62 → Contrato 5 → Contratadas 31 · Encerradas 7`

Cada segmento é um botão que filtra a lista por fase (`elo` da ponta para
`andamento`; `situacao` para as duas últimas). Ao lado, uma frase factual:
"mediana de 67 dias da abertura ao contrato (31 contratadas no período)". Sem
seta, sem variação percentual, sem cor de semáforo (`PRODUCT.md`,
anti-referências). Contratadas e encerradas aparecem só na régua; a lista abre
filtrada em `andamento`, porque é o que pede acompanhamento.

Lead time: `data` do primeiro membro em contrato/execução menos `raiz.data`,
mediana sobre as `contratada` do período. Abaixo de 5 contratadas a frase não
aparece (mediana de 3 números não informa nada).

### D4. "Onde está parado" — resumo por setor atual

Acima da tabela, uma faixa com os setores que seguram compras em andamento do
recorte atual, uma linha por setor:

`Procuradoria de Licitações · 14 compras · 9 atrasadas · 410 dias além do normal somados · pior: 96 dias`

- Ordenado por **dias além do normal somados** (soma de `excesso`), não por
  contagem: um setor com 1 compra 200 dias atrasada pesa mais que um com cinco
  em dia. Desempate pela contagem de atrasadas.
- Mostra os 5 primeiros; "ver todos os N setores" expande no lugar.
- Clicar num setor filtra a tabela por ele (e marca o botão como pressionado);
  clicar de novo solta.
- O resumo é calculado **sobre o recorte atual menos o próprio filtro de
  setor** — senão clicar num setor faria o resumo encolher para uma linha só e
  não daria para trocar de setor.
- Setor cuja secretaria (`secretaria_de(setor_atual)`) é a mesma da
  requisitante e diferente da Administração ganha o selo **"com a
  requisitante"**: a compra voltou para quem pediu (ajuste de termo,
  documentação) e a cobrança é com outra secretaria, não com a equipe do
  Secretário. Nesta base, 0 de 109 casos *pelo campo antigo* — o número real
  só aparece depois de D1; se continuar zero após a recoleta, o selo não
  atrapalha.

Calculado no navegador a partir das linhas (mesmo padrão de `agrupar.ts`, que
já conta por secretaria), não numa rota nova: a tela já tem as linhas, e duas
fontes para o mesmo número divergem.

### D5. Compra sem etapa ganha régua: "aguardando início"

PA ponta **sem nenhum evento de etapa** recebe:

- `etapa` = "aguardando início" (rótulo, não nome do 1Doc — por isso entre
  aspas, em itálico, para não violar o princípio 4 do `PRODUCT.md`);
- `dias` = dias desde a criação do PA ponta;
- `normal` = mediana do tempo até a primeira etapa **do mesmo elo**
  (2,5 / 4,5 / 5,6 dias), calculada na leitura a partir de `pa.data` e do
  primeiro `etapa.tipo='entrou'` de cada PA.

Assim entra na ordenação por excesso junto com o resto. PA que já teve etapa e
está sem etapa atual (saiu da última) continua como hoje — sem régua; não é o
mesmo caso.

Fica em `consulta.py`/`espelho.py`, não em `cadeias.carregar`, para não mudar
a métrica da parede de TV (mesma razão da Decisão 3 da spec 2026-08-03).

### D6. Linha da tabela

Colunas: **Compra** (objeto; abaixo, em tinta fraca: PA e demandante) ·
**Onde está** (elo · etapa; abaixo: setor atual · pessoa) · **Aberta em**
(data) · **Na etapa há** · **Além do normal** · **Tramitou há**.

A coluna "Demandante" some como coluna própria: a secretaria já está na barra
lateral e o setor demandante vai para a segunda linha da célula. É o que abre
espaço para "Aberta em" e para a pessoa sem rolagem horizontal em 1366px.
Selos existentes continuam (parcial, piorou, +N no mesmo nível, cobrado há Nd).

Ordem padrão: excesso decrescente (como hoje); quem não tem excesso vai para o
fim por tempo sem tramitar. Os cabeçalhos continuam ordenáveis.

Linha `contratada`: "Onde está" diz "contratada em dd/mm/aa · N dias desde a
abertura"; "Na etapa há" e "Além do normal" ficam vazias (não há etapa a
cumprir). Linha `encerrada`: "encerrada sem contrato", mesmas colunas vazias.
Ordem dessas duas listas: mais recente primeiro.

### D7. Filtros

- **Período** (D2) — topo, sempre visível.
- **Fase** — pela régua (D3).
- **Setor onde está** — pelo resumo (D4); o `<select>` atual é removido (era
  outra porta para o mesmo filtro, e com o setor errado).
- **Tramitou**: qualquer · nos últimos 7 dias · nos últimos 30 dias · parada há
  mais de 30 · parada há mais de 90. Responde "o que está andando" e "o que
  parou" sem misturar com abertura.
- **Secretaria requisitante** (barra lateral) e **setor demandante** (chips) —
  como hoje.
- **Busca** por objeto ou PA — como hoje.
- **Só as atrasadas** — como hoje.
- **Ano** — removido: o período o substitui.

O contador "limpar N filtros" continua, contando os filtros novos; o período
**não** conta como filtro (sempre tem valor) e não é limpo.

### D8. Filtragem no navegador

O servidor devolve, numa chamada, **todas as compras** já projetadas (≈ 800
linhas com "tudo"; medido o tamanho na implementação, esperado < 400 KB) e o
navegador filtra, agrega e ordena. Motivo: o resumo de setor (D4) precisa ser
calculado sobre "o recorte menos o filtro de setor", a régua (D3) sobre "o
recorte menos o filtro de fase", e a barra lateral sobre "o recorte menos a
secretaria" — três universos diferentes que hoje exigem a segunda chamada
`universo` e, com mais dimensões, exigiriam mais. Com tudo no navegador cada
agregado é uma função pura sobre a mesma lista, e trocar filtro é instantâneo
(hoje espera 250 ms de debounce + ida ao servidor).

Rota nova: `GET /api/compras` → `{ linhas: LinhaCompra[], conferir: number }`.
`/api/contratacoes?lista=a_conferir` continua para a fila de faxina. As listas
`andamento` e `esquecidas` dessa rota ficam sem consumidor na tela, mas não são
removidas nesta rodada (os testes delas continuam valendo); a poda fica
registrada em `DIVIDA.md`. O sinal
"cobrado e parado" (`_com_sinal`) é aplicado às linhas `andamento` da rota
nova do mesmo jeito.

Funções puras novas em `web/src/recorte.ts`: `filtrar(linhas, filtros, exceto?)`,
`porSetor(linhas)`, `porFase(linhas)`, `leadTime(linhas)`. Cada uma com teste
no vitest.

### D9. Detalhe da compra

No topo do detalhe (`Contratacao.tsx`), um bloco **"Com quem está"**: setor
atual, pessoa, desde quando (data da última tramitação) e o **último
despacho** — autor, data e texto (até 600 caracteres, com "ver no 1Doc ↗"
para o resto). Despacho privado não é gravado (D1), e o bloco diz "último
despacho é sigiloso". É a resposta a "por que está parado?" sem abrir o 1Doc.

## Fora do escopo

- Higienização (decisão do usuário pendente).
- Mudar a métrica ou as faixas da parede de TV (só o rótulo de setor muda).
- Roteamento por URL / link por compra (dívida conhecida, outro trabalho).
- Gargalo por pessoa como resumo. A pessoa aparece por compra (D6, D9), não
  num ranking de pessoas: o desenho é de cobrança de setor, e um ranking
  nominal na tela do Secretário é outra decisão, não técnica.

## Erros e bordas

- Linha não recoletada: `setor_atual` nulo → usa `destino_setor` (D1).
- `v_destino_id_setor` ausente ou malformado: grava só o nome.
- `conteudo` vazio ou só HTML: `despacho_texto` nulo; o bloco mostra só autor
  e data.
- Período sem compras: a tela diz "Nenhuma compra aberta nos últimos N" e
  oferece ampliar o período (botão que seleciona o próximo maior).
- Falha ao carregar `/api/compras`: mesmo tratamento de hoje (401 reabre o
  login; o resto mostra a falha em destaque, não lista vazia).

## Testes

- Python: extração de setor atual / pessoa / despacho em `gravar_pa`
  (tramitação normal, PA sem tramitação, despacho privado, HTML com
  entidades); `situacao` (andamento, contratada, encerrada); corte de "compra"
  pela raiz; "aguardando início" (com e sem etapa prévia); rota
  `/api/compras` (forma, autenticação, sinal de cobrança).
- TypeScript: `recorte.ts` — período, tramitou, fase, "exceto", agregado por
  setor (ordem pela soma, selo requisitante), lead time com menos de 5.
- Navegador (Playwright, banco real): 1366×768 e 1920×1080 sem rolagem
  horizontal; clicar setor e fase filtra e solta; período troca as contagens;
  detalhe mostra "com quem está".
- Datas dos testes relativas a hoje (lição desta sessão: `test_anotacoes` e
  `test_api` envelheceram com datas fixas).

## Ordem de entrega

1. D1 (coleta + leitura do setor atual) e deploy, para a recoleta começar a
   rodar enquanto o resto é construído.
2. D5 e a classificação `situacao` + rota `/api/compras` (servidor).
3. `recorte.ts` e a tela nova (D2-D4, D6-D7).
4. Detalhe (D9).
5. Verificação no navegador, `OPERACAO.md`/`DIVIDA.md` atualizados.
