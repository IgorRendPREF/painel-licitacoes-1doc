# DESIGN.md — Painel de Licitações de Mafra

## Cena

Quadro de avisos de repartição sob luz baixa: grafite escuro, números em tinta clara, carimbo laranja onde algo está atrasado. Não é centro de comando, é a parede da sala de compras.

## Estratégia de cor

**Committed, com a cor saturada carregando o dado.** A escala de laranja não enfeita: ela codifica dias parado. Fora dela, a superfície é grafite neutro e o texto é claro. Nenhum outro acento saturado na tela, para que o único vermelho visível signifique sempre a mesma coisa.

Semente da marca: `oklch(0.695 0.205 43.2)`. Ela é o terceiro degrau da escala de idade, não um acento à parte.

## Tokens

```css
--bg:        oklch(0.175 0.008 43);   /* fundo da tela */
--surface:   oklch(0.232 0.010 43);   /* painéis e linhas alternadas */
--line:      oklch(0.450 0.014 43);   /* divisórias */
--ink:       oklch(0.970 0.004 43);   /* texto principal */
--ink-muted: oklch(0.760 0.012 43);   /* rótulos, metadados */

/* escala de idade — dias parado na etapa atual */
--age-0:  oklch(0.720 0.020 43);   /* 0-7 dias   — em movimento */
--age-1:  oklch(0.800 0.130 68);   /* 8-20 dias  — atenção */
--age-2:  oklch(0.720 0.195 43);   /* 21-45 dias — alerta (a semente) */
--age-3:  oklch(0.655 0.205 22);   /* 46+ dias   — crítico */
```

Contraste verificado com `verifica_contraste.py`, todos os pares de texto sobre `--bg` e sobre `--surface`. Piso: 4.5:1 no corpo, 3:1 em texto grande.

## Tipografia

Uma família só: a sans do sistema (`Segoe UI` no Windows da prefeitura, `system-ui` como recuo). Sem fonte externa, porque o arquivo roda offline.

Escala fluida ancorada na largura da TV, porque o alvo é uma tela fixa vista a 4 metros: `font-size: calc(0.42vw + 9px)` na raiz. Num painel de 1920px isso dá ~17px de raiz, e o corpo da tabela sai em ~22px reais.

- Números sempre com `font-variant-numeric: tabular-nums`, para as colunas de dias alinharem.
- Razão de escala 1.25. Pesos 400 / 600 / 700, sem itálico.
- Nome de etapa e de setor saem com o texto exato do 1Doc, sem reescrita.

## Layout

Duas telas em rotação, cada uma ocupando a viewport inteira, sem rolagem.

- **Operacional:** tabela densa ordenada por dias parado, decrescente. Colunas: PA · modalidade · objeto · setor atual · etapa atual · dias. A linha inteira recebe a cor da faixa de idade na coluna de dias e num filete à esquerda do número, nunca como fundo colorido da linha (fundo saturado em linha inteira destrói a legibilidade a distância).
- **Gerencial:** três blocos: distribuição por fase da cadeia, funil da modalidade com mais volume, e as etapas que mais seguram processo (tempo mediano de permanência).

Cabeçalho fixo em ambas: identificação do painel, data/hora da coleta, e o aviso de cadeias incompletas. Rodapé com o indicador de rotação.

## Movimento

- Troca de tela: crossfade de 400ms com `ease-out-quart`. Nada mais se move.
- Barra de progresso da rotação: transição linear, é um relógio, não um enfeite.
- `prefers-reduced-motion`: crossfade vira corte seco, a rotação continua.

## Proibições específicas deste painel

- Nada de KPI gigante com seta de tendência.
- Nada de gráfico de pizza; composição sai em barra ordenada.
- Nada de fundo de linha saturado na tabela.
- Nada de ícone decorativo. Se um símbolo aparecer, ele carrega informação.
