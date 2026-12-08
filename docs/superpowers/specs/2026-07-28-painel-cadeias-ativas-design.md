# Painel por contratação, com recorte de atividade

Data: 2026-07-28
Estado: aprovado para planejamento

## Problema

O painel atual lista Processos Administrativos individuais e ordena por atraso na etapa. Isso produz uma tela dominada por processos de 2025 com 500 dias de atraso que não estão travados: eles já geraram o PA seguinte e o trabalho migrou. Ninguém volta para encerrar o pai, então ele fica aberto para sempre.

Medido no banco em 2026-07-28:

- 61% dos PAs parados há 180 dias ou mais **já geraram um PA filho**. São handoffs, não travas.
- 47% de todos os PAs em andamento (488 de 1.033) estão nessa condição.
- "Parado na etapa" e "sem movimentação" são sinais independentes: 62 processos estão há 180+ dias na mesma etapa mas movimentaram nos últimos 90 dias. Recebem despachos e assinaturas sem trocar de etapa.

Consequência: o secretário não consegue ver os trâmites atuais, porque o passado não encerrado ocupa a tela.

## Decisão de recorte

Cortar por **data de abertura** é o filtro errado. A cadeia com raiz no PA 2035/2025, aberta há 537 dias, tem como ponta viva o PA 9375/2026, um aditivo que movimentou há 12 dias. São 10 PAs na mesma contratação, e ela está ativa. Um corte por abertura a descartaria.

O recorte correto combina três coisas: a unidade passa a ser a contratação, o estado vem da última movimentação da ponta, e o escopo se limita ao ciclo de compra.

## Modelo de domínio

**Cadeia.** Conjunto de PAs ligados por `id_emissao_base` a partir de uma raiz. Objeto e secretaria demandante vêm da raiz, porque é assim que a compra é conhecida.

**Ponta.** O PA não finalizado mais avançado da cadeia, na ordem instrução → licitação → contrato → execução. Empate resolve pela movimentação mais recente. Cadeia sem nenhum PA aberto não tem ponta e fica fora do painel.

**Estado.** Derivado da última movimentação da ponta:
- `ativa` — movimentou dentro da janela (padrão 90 dias)
- `dormente` — não movimentou

**Atraso.** Dias que a ponta está na etapa atual, dividido pela mediana daquela etapa (piso de meio dia), como já faz o painel hoje. É independente do estado: uma cadeia pode estar ativa e atrasada ao mesmo tempo, e esse é o caso mais interessante.

**Ciclo de compra.** Predicado sobre a ponta: verdadeiro quando o elo é `instrucao` ou `licitacao`, ou quando o assunto é `Gestão de Contratos e Atas` ou `Termo de Credenciamento` e a etapa atual não é `Execução`. Aditivo, apostilamento, rescisão e contrato vigente ficam fora, porque são outro trabalho, com outro dono.

Volumes com esse recorte (2026-07-28, 2.064 PAs, 852 cadeias): 307 cadeias no ciclo de compra com PA aberto, das quais **137 ativas** e **170 dormentes**. Das 137 ativas, 102 estão acima do tempo normal da etapa, 10 dentro do normal e 25 sem referência de mediana.

Todos os números desta spec são de um banco em carga: o backfill de 36 meses estava rodando durante a medição, então os volumes sobem conforme mais história entra. As proporções é que importam, não os absolutos. Em particular, a fatia de cadeias parciais tende a cair conforme o backfill avança.

## Arquitetura

```
cadeias.db  ->  cadeias.py  ->  1doc_painel.py  ->  painel.html
                    |
                    +-------->  1doc_cadeia_licitacao.py (comando `cadeia`)
```

Novo módulo `cadeias.py`, com uma responsabilidade: ler o banco e devolver cadeias classificadas. Não sabe o que é HTML. Expõe uma função principal que recebe a conexão e os limiares e devolve a lista de cadeias com ponta, estado, atraso, marcação de ciclo de compra e marcação de cadeia parcial.

Motivo da extração: `1doc_painel.py` está com cerca de 650 linhas misturando consulta, regra de negócio e geração de HTML. Somar encadeamento e classificação levaria o arquivo a perto de 900 linhas, com a regra que decide o que o secretário vê enterrada entre geradores de `<td>`. Separado, a classificação fica testável sem renderizar nada, e o comando `cadeia` do coletor passa a usar o mesmo módulo, eliminando a lógica de encadeamento hoje duplicada em `montar_cadeia`.

Limiares como parâmetros com padrão declarado no módulo, expostos como flags: `--janela-ativa` (padrão 90 dias) e `--linhas` por página. Ajustar o recorte não exige editar código.

Nada muda na coleta. `cadeias.db` continua sendo alimentado por `ingerir` e `backfill`.

## Telas

### Tela 1 — Compras em andamento

Uma linha por contratação, mostrando todas as cadeias **ativas** do ciclo de compra. Ordenação: faixa de atraso primeiro e, dentro da faixa, dias parado decrescente. As cadeias sem referência de mediana não têm faixa e vão para o fim da lista, ordenadas pela movimentação mais recente. Paginada de 16 em 16, 12 segundos por página, indicador "página N de M". A página 1 é sempre a mais grave.

Colunas: contratação (objeto da raiz) · demandante · onde está (elo + etapa) · PA da ponta · parado há · normal · mexeu há.

"Onde está" responde a pergunta do secretário em duas palavras. "Mexeu há" separa o processo que anda sem sair do lugar daquele que está esquecido.

Decisão de paginar em vez de mostrar só as 16 piores: filtrar para "acima do normal" reduz de 137 para 102, ou seja, o custo em páginas é praticamente o mesmo. E como as piores mudam pouco, uma tela fixa de 16 ficaria idêntica por semanas e deixaria de ser lida. Paginando, quem passa de relance cai na página 1 e vê o mais grave; quem olha mais tempo vê o conjunto.

### Tela 2 — Onde estão e o que parou

Três blocos:

1. Distribuição das cadeias ativas pelas etapas do ciclo, para ver onde empilha.
2. **Dormentes**: contador "N compras paradas há mais de 3 meses", com as 5 piores e o setor de cada uma. Elas saem da lista principal mas não desaparecem do painel: são compras que pararam sem ninguém perceber, e esconder reduziria a zero a chance de alguém retomar.
3. Etapas que mais seguram, em mediana.

Rotação: as M páginas da tela 1 a 12s, depois a tela 2 a 25s. Ciclo completo em torno de dois minutos.

## Casos de borda

Todos observados nos dados, não hipotéticos.

**Cadeia parcial.** 23% dos PAs filhos não têm o pai no banco, porque a raiz é anterior à janela coletada. Para esses, a raiz montada não é a verdadeira, e o objeto e a secretaria exibidos vêm de um PA do meio da cadeia, podendo estar errados. Essas cadeias entram marcadas como parciais e o painel informa quantas são. Exibir com ressalva é melhor que esconder, porque esconder abriria buracos silenciosos na contagem.

**Ponta sem etapa registrada.** Existem pontas com `etapa_atual` nulo (ex: PA 6212/2025). A coluna mostra "sem etapa registrada", a linha ordena pela última movimentação e não entra no cálculo de atraso. São 25 das 137 ativas. Não pode levantar exceção nem sumir.

**Empate na ponta.** Uma cadeia pode ter dois ou mais PAs abertos no mesmo elo, como credenciamento com vários termos. Desempate pela movimentação mais recente, e a linha indica que há outros PAs abertos no mesmo nível.

**Ciclo no grafo.** Não observado, mas `id_emissao_base` não é garantidamente acíclico. A montagem usa conjunto de visitados e não entra em laço.

## Testes

A classificação passa a ser testável isolada, sobre cadeias montadas à mão, sem tocar a API nem o banco de produção:

- cadeia de 3 PAs em que o pai gerou filho: a ponta é o filho, o pai não conta como travado
- cadeia com ponta finalizada e irmão aberto no mesmo elo: escolhe o irmão, pela movimentação mais recente
- cadeia órfã: marcada como parcial
- ponta sem etapa: não levanta exceção e ordena pela movimentação
- fronteira da janela: 90 e 91 dias caem em estados diferentes
- grafo com ciclo: termina, não entra em laço infinito

Mais um teste de fumaça que gera o painel a partir do banco real e confere que as telas cabem sem rolagem, nas resoluções já verificadas (1366×768, 1920×1080, 2560×1440, 3840×2160).

## Fora de escopo

- Histórico de estados da cadeia (quantas estavam dormentes mês passado). Exigiria tabela materializada; ninguém pediu.
- Tela dedicada à vida contratual (aditivo, apostilamento, rescisão). Fica fora do ciclo de compra por decisão explícita.
- Qualquer alteração na coleta.
