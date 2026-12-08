# PRODUCT.md — Painel de Licitações de Mafra

## Register

**Product.** Design serve a tarefa. Nenhuma superfície de marketing, nenhuma landing page. É um quadro de situação operacional.

## O que é

Um painel que mostra em que etapa está cada processo de compra da Prefeitura de Mafra, do pedido inicial (Requisição de Compra) até o contrato assinado. Os dados saem da API do 1Doc e ficam num SQLite local (`cadeias.db`), alimentado por `1doc_cadeia_licitacao.py`.

Um processo de compra em Mafra não é um documento só: é uma cadeia de Processos Administrativos distintos, cada um com número próprio, ligados pelo campo `id_emissao_base`. O painel existe porque essa cadeia é invisível na interface do 1Doc: quem olha um PA não vê que ele gerou outro, nem quanto tempo o conjunto já levou.

## Usuários

Dois públicos, em telas separadas que se alternam sozinhas:

1. **Equipe da Central de Análise de Compras.** Tocam os processos. Precisam de densidade e de nomes próprios: qual PA, qual setor, qual etapa, há quantos dias.
2. **Secretários e gestores.** Querem o agregado: onde o fluxo está entupido, quanto tempo cada fase leva, quantos processos estão em cada modalidade.

## Job principal

**"O que está travado?"**

O painel mostra uma linha por contratação, não por processo, e só as que tiveram movimentação nos últimos 90 dias. A ordenação é pela faixa de atraso em relação ao tempo normal da etapa e, dentro da faixa, pelos dias parados. As compras que pararam de andar saem da lista e viram um contador na tela do fluxo.

A variável mais alta da hierarquia visual é a idade da parada. Um processo esquecido há 40 dias tem que gritar mais alto que um que entrou ontem.

Perguntas secundárias que ele responde: onde as compras ativas empilham, e qual etapa consome mais tempo em média.

## Contexto de uso

TV de parede na sala da Central de Compras, ligada o dia inteiro, sob luz fluorescente, olhada de relance a 3-4 metros por quem passa. Sem teclado, sem mouse, sem ninguém na frente dela.

Consequências que mandam no design:

- **Nenhuma interação.** Nada de hover, clique, busca, tooltip ou filtro. Tudo que importa está visível ou entra na rotação.
- **Legibilidade a 4 metros.** Corpo de texto grande. Contraste alto. Nada de cinza claro sobre cinza.
- **Rotação automática** entre as páginas de compras em andamento (12s cada) e a
  tela do fluxo (25s), com indicador de página para quem chega no meio.
- **Superfície escura**, por dois motivos concretos: reduz risco de burn-in num painel estático ligado meses a fio, e evita ofuscamento quando a sala está com pouca luz. Não é dark mode por estética de ferramenta.
- **Autonomia.** Arquivo HTML self-contained: sem servidor, sem rede, sem CDN. Abre e roda.

## Princípios

1. **Idade é a informação.** Cor, peso e posição servem para comunicar há quanto tempo algo não anda. Cor não decora.
2. **Honestidade sobre a cobertura.** O painel diz quando os dados foram coletados e quantas cadeias estão incompletas. Um painel de gestão que esconde a própria lacuna é pior que nenhum painel.
3. **Retrabalho é visível.** Processos voltam etapas. O painel mostra retorno, não só avanço, porque um PA que voltou duas vezes para Revisão/Correção é o problema que ninguém está vendo.
4. **Vocabulário do 1Doc.** As etapas aparecem com o nome exato que o servidor vê no sistema. Nada de renomear "Liberação e Bloqueio de Saldo" para algo mais bonito.
5. **A unidade é a contratação, não o processo.** Um PA de instrução que já gerou
   o PA de licitação não está travado: passou o bastão. Medido em 2026-07-28, 61%
   dos processos parados há mais de 180 dias estavam nessa condição. O painel
   segue a cadeia até a ponta viva e mostra uma linha por compra.

## Anti-referências

- **Dashboard de SaaS com KPI gigante e seta verde.** O número grande no topo com "+12% este mês" não serve: não existe meta de crescimento aqui, existe processo parado.
- **Neon sobre preto com gráfico de linha brilhando.** O visual de "centro de comando" é fantasia; isso é um quadro de trabalho de repartição.
- **Semáforo verde/amarelo/vermelho decorativo.** Se usar escala de cor, ela codifica dias, com faixas declaradas na legenda.
- **Gráfico de pizza.** Para composição por modalidade, barra ordenada.

## Acessibilidade

- Contraste mínimo 4.5:1 no corpo, 3:1 em texto grande, medido de verdade.
- A escala de idade nunca é o único canal: dias sempre aparecem como número.
- `prefers-reduced-motion` desliga as transições da rotação (a troca vira corte seco), mas a rotação em si continua, porque é a única forma de ver as duas telas.
