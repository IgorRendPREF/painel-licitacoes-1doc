# Como o painel encontra os processos — e o que ele não vê

Este documento responde a duas perguntas: **como um processo entra no painel** e
**temos certeza de que nenhum processo de compra ativo fica de fora**. A segunda
resposta é não, com números — e as razões estão listadas abaixo em ordem de
impacto.

Números medidos no banco atual (`cadeias.db`, 3.218 PAs, 1.576 cadeias),
tirados com `cadeias.carregar()` — a mesma função que o painel usa.

## 1. Não é por setor. É por assunto (`id_assunto`)

A primeira suposição razoável seria "pega tudo que passa pela Central de
Análise de Compras" ou "tudo que tem 'Compras' no nome do setor". As duas
foram testadas e **as duas falham**:

- **A API do 1Doc não aceita filtro de setor no servidor.** Testado
  diretamente: `?destino_id_setor=183` devolve `HTTP 400`. Não dá nem para
  pedir "só o que está no setor de Compras" na origem.
- **O setor muda durante a vida do processo.** Um PA que hoje está na Central
  de Análise de Compras (setor 183) amanhã está no gabinete do Secretário, e
  depois na Procuradoria. Filtrar por "onde está agora" pegaria o processo só
  enquanto ele estivesse literalmente parado naquele setor — ele entraria e
  sairia da lista sem ter mudado de status nenhum.
- **Nem toda secretaria manda o pedido pelo mesmo lugar.** A Saúde tem
  assunto próprio (`43144`, roteado para o setor 111, não para o 183). Se o
  filtro fosse "setor 183", a Saúde inteira ficaria de fora.

**O que funciona, e é o que o sistema usa:** cada etapa da vida de uma
contratação (pedido → licitação → contrato → execução) é um **Processo
Administrativo de um assunto diferente**, e o `id_assunto` é o único campo
que não muda enquanto o processo anda de setor em setor. `1doc_cadeia_licitacao.py`
mantém uma lista fixa de `id_assunto` que interessam:

| Elo da cadeia | O que é | `id_assunto` |
|---|---|---|
| Instrução | Pedido inicial de compra | `44068` Requisição de Compra, `43144` Solicitação de Compra - Saúde |
| Licitação | A modalidade em si (um id por modalidade) | `44123` Pregão Eletrônico, `44124` Concorrência Eletrônica, `44385` Credenciamento, `44403` Chamada Pública, `45186`/`45187`/`45188` Dispensa (Eletrônica / Justificativa / valor), `45762` Leilão Eletrônico, `45812` Inexigibilidade |
| Contrato | Assinatura e vida do contrato | `43209` Gestão de Contratos e Atas, `44386` Termo de Credenciamento, `45836` Aditivo, `44765` Apostilamento, `44402` Rescisão, `45835` Inabilitação de Credenciado, `46455` Errata |
| Execução | Autorização de Fornecimento / empenho | `43210`, `44093`, `47188`, `44764` — **fora do painel por padrão**, ver seção 3 |

A coleta (`1doc_cadeia_licitacao.py ingerir`, rodando de hora em hora) pagina
`GET /processos-administrativos` inteiro e descarta no cliente qualquer item
cujo `id_assunto` não esteja nessa lista. Depois, o campo `id_emissao_base` de
cada PA (que aponta pro PA que o gerou) é o que reconstrói a cadeia inteira —
ver `cadeias.montar_cadeias()`.

## 2. Depois de capturado, ainda precisa passar por dois filtros pra aparecer

Ter o `id_assunto` certo só coloca o PA no banco. Pra aparecer na tela
Gargalos, a **cadeia** (não o PA isolado) precisa passar em dois critérios,
calculados em `cadeias.carregar()` e aplicados em `consulta.ativas_do_ciclo()`:

1. **`ciclo_compra`** — a ponta viva da cadeia (o PA mais avançado ainda não
   finalizado) está entre a Requisição e a assinatura do contrato. Assim que
   o contrato entra em "Execução", a cadeia sai do painel — de propósito,
   ver seção 3.
2. **`estado == "ativa"`** — a ponta viva **tramitou** (passou de um setor
   para outro; despacho com `destino_setor` preenchido) nos **últimos 90
   dias**. Passou disso, vira `"dormente"` e some da lista operacional. Até
   2026-08-17 este critério era "qualquer movimentação", e isso incluía
   arquivamento de caixa — ação do setor, não do processo, que ressuscitava
   contratação morta na tela (ver spec `2026-08-17-entrada-por-tramitacao`).
   `ultima_tramitacao` nasce vazia numa linha ainda não recoletada com o
   código novo; enquanto isso, `cadeias.carregar` cai de volta no critério
   antigo (`ultima_movimentacao`) só para aquela linha, até a rotação da
   coleta passar por ela.

## 3. A resposta direta: não, nem todo processo de compra ativo aparece

"Ativo" no código não quer dizer "processo aberto, ainda em andamento" — quer
dizer **"tramitou (mudou de setor) nos últimos 90 dias"**. São coisas
diferentes, mas a diferença é menor do que uma versão anterior deste
documento afirmava.

Até 2026-08-17 esta seção decompunha as cadeias dormentes em duas: "elo
contrato" (424, sem o que cobrar) e "elo instrução ou licitação" (254,
acionável, virava a aba "Esquecidas"). A spec `2026-08-17-entrada-por-
tramitacao` fez duas mudanças que tornam essa tabela obsoleta: trocou o sinal
de vida (tramitação em vez de qualquer evento, inclusive arquivamento de
caixa) e partiu a antiga "Esquecidas" em duas — 90-180 dias (ainda se cobra)
e +180 dias (provavelmente já acabou, vira faxina de fechar no 1Doc). O corte
de 424 vs 254, por elo, continua existindo por baixo (é a Decisão 4 da spec:
contrato fica de fora das listas do funil), só não aparece mais como tabela
separada — está embutido no contador `sem_rastreio`.

Medido em 2026-08-17 com `consulta.resumo()` sobre o universo do ciclo de
compra (821 cadeias, mesmo total da spec, que fecha por construção — as
quatro contagens abaixo particionam o universo inteiro):

| Lista | Regra | Contagem nesta rodada |
|---|---|---|
| Em andamento | tramitou ≤ 90 dias | **116** |
| Esquecidas | 90 a 180 dias sem tramitar | **69** |
| A conferir | mais de 180 dias sem tramitar | **193** |
| Sem rastreio (rodapé) | contrato ativo sem etapa, ou contrato dormente | **443** |
| Soma | | 821 |

**Estes números ainda não são o estado final da regra nova, e isso é
esperado, não bug.** A coluna `ultima_tramitacao` só é preenchida quando a
coleta recoleta o `/despachos` de um PA; a rodada de hora em hora processa os
PAs que **tramitaram** nos últimos **7 dias** (`JANELA_ATIVA_DIAS`, constante
do coletor em `1doc_cadeia_licitacao.py`) mais até 200 dormentes por vez
(`LIMITE_DORMENTES_POR_RODADA`, mesmo arquivo). Atenção: essa janela de 7
dias é do coletor, não o `"ativa"` de 90 dias definido na seção 2 — uma
cadeia `ativa` no painel **não** tem garantia de ser recoletada toda rodada;
só entra sempre quem tramitou nos últimos 7 dias. Medido: 6947/2025 é `ativa`
no painel (23 dias sem tramitar) e não foi tocado nesta rodada, porque 23 >
7. Uma volta completa pelos PAs abertos leva ~14 rodadas. Nesta primeira
rodada de verdade, a maioria das linhas ainda usa o fallback
(`ultima_movimentacao`, o critério antigo) — é por isso que "Em andamento"
ainda mede 116, praticamente igual ao valor antes da correção. O alvo,
simulado na spec lendo `/despachos` das 821 cadeias de uma vez, é **102 / 49 /
223 / 447** (mesma soma, 821). A convergência é gradual: "Em andamento" cai e
"A conferir" sobe a cada rodada, até estabilizar em torno desses valores.
Reproduzir:

```bash
python -c "
import sqlite3, cadeias, consulta
con = sqlite3.connect('cadeias.db'); con.row_factory = sqlite3.Row
print(consulta.resumo(cadeias.carregar(con)))
"
```

## 4. Outras razões, menor impacto, pela ordem

- **Execução (AF/empenho) não é coletada por padrão.** Decisão de 2026-07-27:
  a Autorização de Fornecimento é ~73% de todo o volume de compras do 1Doc, e
  ficou de fora do escopo pra não explodir o custo de ingestão. Existe um
  `--com-execucao` que liga isso, não usado na coleta agendada
  (`coletar.sh`/`coletar.bat`). Hoje há **249 cadeias ativas mas fora do
  ciclo de compra**: 203 são contrato já vigente (etapa "Execução", saiu do
  funil por definição — o esperado) e **46 têm a ponta num PA de Execução de
  verdade** (Autorização de Fornecimento/empenho) — resíduo de alguma coleta
  anterior que rodou com `--com-execucao`; a coleta de hora em hora atual não
  adiciona PA de Execução novo nem atualiza os que já estão lá.
- **A lista de `id_assunto` não tem garantia de estar completa.** Ela foi
  levantada em 2026-07-27 puxando a árvore de assuntos do nó "Setor de
  Compras e Licitação" (163 assuntos numa chamada). A Saúde tem entrada
  própria (`43144`) porque foi encontrada e adicionada à mão. **Não há
  confirmação de que nenhuma outra secretaria tenha uma via de entrada
  paralela parecida** — isso ficou registrado como pendência no levantamento
  original e não foi fechado. Isso é uma limitação real: o sistema só pode
  contar o que sabe procurar, e o `id_assunto` é curado, não descoberto
  automaticamente.
- **Só o módulo `processos-administrativos`.** O 1Doc separa "Protocolo" e
  "Processo Administrativo" em módulos com numeração própria (confirmado
  testando: usar o hash de um no endpoint do outro devolve `403`). Qualquer
  fluxo de compra que por algum motivo vivesse no módulo errado não seria
  capturado — não há indício de que isso aconteça hoje, mas também não foi
  formalmente descartado.
- **`etapa_atual` nula ainda conta como "no ciclo".** `no_ciclo_de_compra()`
  testa `etapa_atual != "Execução"`, e `None != "Execução"` é verdadeiro — um
  contrato sem etapa registrada passa no filtro. Hoje isso afeta **31 das 135
  cadeias visíveis** (aparecem como "Contrato · sem etapa registrada"). Esse
  é o erro no sentido contrário: não esconde processo, mas pode mostrar como
  "ativo no ciclo" algo cuja etapa real ninguém sabe.
- **8% das cadeias são parciais** (o pai da cadeia está fora da janela que já
  foi coletada) — pra essas, o objeto e a secretaria demandante exibidos vêm
  do meio da cadeia, não da raiz real, e podem enganar. Já vêm marcadas com
  o selo "parcial" na tela.
- **Atraso de até ~14h em cadeia dormente já capturada.** Sem relação com
  "aparecer ou não" — é sobre estar atualizada. A atualização incremental
  (round 2, agosto/2026) reprocessa toda cadeia "ativa" a cada rodada, mas
  cadeias "dormentes" só em lotes de 200 por rodada horária — o texto/etapa
  interna de uma cadeia dormente pode ficar até ~14h desatualizada até ser
  a vez dela girar de novo. Não é perda: eventualmente atualiza.

## Em uma frase

O painel busca por **assunto do processo**, não por setor, porque setor muda e
assunto não — e isso funciona bem para o que captura. Os pontos cegos que
sobram são dois, e nenhum é o que este documento afirmava na primeira versão:
os **contratos parados sem etapa registrada** (443 nesta rodada, contados em
`sem_rastreio`), que nenhum dado disponível permite rastrear, e a **lista de
`id_assunto`**, curada à mão e sem confirmação formal de cobrir todas as
secretarias.
