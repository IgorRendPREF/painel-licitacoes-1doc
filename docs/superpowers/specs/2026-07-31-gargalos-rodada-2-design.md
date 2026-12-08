# Spec — segunda rodada da tela de gargalos

Fechada no brainstorm de 30/07. Documento de trabalho: sai do repositório quando
a implementação terminar. O que não está aqui, não entra nesta rodada.

Usos que a tela precisa servir, na ordem que você marcou: **varredura periódica**
("o que mudou desde ontem"), **preparação de cobrança** ("quem está segurando o
quê, para eu levar a lista"), e **consulta pontual** ("cadê o processo X"). O que
você não marcou: acompanhar o que você mesmo cobrou — logo, nada nesta rodada é
otimizado para isso.

---

## 1. Servidor

### 1.1 `Linha.ordem_elo: int`

A posição do elo no fluxo, tirada do `ORDEM_ELO` que já existe em `cadeias.py`
(`instrucao 0, licitacao 1, contrato 2, execucao 3, "" 9`). Preenchida em
`consulta.para_linha`.

Existe por um motivo só: ordenar "Onde está" no navegador sem que o navegador
precise saber que Instrução vem antes de Licitação. Sem o campo, o TypeScript
vira a quarta cópia de conhecimento de domínio duplicado — o `DIVIDA.md` já
registra três cópias dos rótulos de faixa, e duas delas divergiram.

### 1.2 `Membro.id_emissao_base: int | null`

O pai de cada PA, já presente no banco e usado por `cadeias.montar_cadeias`.
Hoje o frontend recebe os membros numa ordem que é convenção implícita (busca em
largura a partir da raiz) e não tem como desenhar hierarquia. Só serializa o que
já está em `p["id_emissao_base"]`.

### 1.3 `Detalhe.membros[].passagens` no lugar de `etapas`

Hoje a API manda evento cru: uma linha `saiu` de uma etapa e uma linha `entrou`
na seguinte, com o mesmo horário. Emparelhar é regra de domínio, não formatação
— então mora numa função nova em `consulta.py`, testada, e a camada `api/` só
serializa.

```
Passagem:
  etapa: str
  setor: str          # onde a passagem aconteceu
  usuario: str
  inicio: str         # ISO, como vem do banco
  fim: str | null     # null = ainda está nela
  dias: float | null  # fracionário; null quando não dá para calcular
  normal: float | null
  razao: float | null
  faixa: str | null   # "age-0".."age-3"; null = sem referência
```

Quatro casos que existem nos dados reais e a função tem que acertar:

| caso | comportamento |
|---|---|
| passagem fechada normal | `fim` preenchido, `dias = fim - inicio` |
| passagem aberta (etapa atual) | `fim = null`, `dias` conta até agora |
| data ilegível | `dias/razao/faixa = null`, a passagem **aparece** mesmo assim |
| etapa sem mediana (< 4 amostras) | `normal/razao/faixa = null`, fica sem cor |

**Desvio deliberado do que combinamos:** a API manda `faixa` pronta, não a
mediana crua. Você aprovou "mandar a mediana de cada etapa"; mandar a faixa é
menos dado e evita reimplementar os limiares de `FAIXAS` em TypeScript — que
seria exatamente a duplicação que o item 1.1 existe para impedir. `normal`
continua indo junto, porque a tela mostra "normal: 3d". Se preferir a mediana
crua, é o mesmo trabalho, avise.

**Ordem das passagens:** cronológica pelo `inicio`, com a aberta por último.

### 1.4 De onde saem as medianas

`cadeias.medianas_por_etapa(con)` já é calculada dentro de `cadeias.carregar()` e
descartada. O `Espelho` passa a cachear as medianas sob a mesma chave de
invalidação (`PRAGMA data_version`) que já governa o cache das cadeias, com o
mesmo `_lock`. Custo: uma varredura extra da tabela `etapa` por recoleta —
uma vez por dia, na primeira abertura de detalhe depois da coleta.

Não mexo na assinatura de `cadeias.carregar()`, que o painel de parede também
chama.

---

## 2. A lista (`Gargalos.tsx`)

### 2.1 Ordenação por clique

As sete colunas ordenáveis. Estado em `useState`, nenhuma ida ao servidor — as
linhas já chegam todas (134 hoje; a API não pagina).

- Números (Parado há, Normal, Mexeu há): primeiro clique **maior → menor**.
- Texto (Contratação, Demandante, PA): primeiro clique **A → Z**, sem acento.
- "Onde está": ordena por `ordem_elo` e, dentro do elo, pela etapa em ordem
  alfabética.
- Segundo clique inverte. Terceiro volta à **ordem padrão de gravidade** (faixa
  de atraso, depois dias parado), que é a que o servidor já manda.
- O cabeçalho ativo mostra seta e fica visualmente distinto. Sem isso ninguém
  sabe por que a tabela está naquela ordem.
- Nulo vai para o fim em qualquer direção. Ordenar `null` como zero mente.

A função é pura sobre as linhas já carregadas, em `ordenacao.ts`, testada no
Vitest sem renderizar nada — que é o padrão que `formato.test.ts` já usa.

### 2.2 Fichas de setor

O `resumo.por_setor` já é calculado, já está tipado, e **nunca é renderizado
hoje**. Vira uma linha de fichas acima da tabela, em dois grupos:

```
NA MINHA MÃO          Central de Análise 39 · Divisão de Contratos 18 · Subdiretoria 5
ESPERANDO TERCEIROS   Procuradoria de Licitações 46 · Procuradoria Geral 8
```

Clicar numa ficha aplica o filtro de setor; clicar na ficha ativa desliga.
Resolve preparação de cobrança em um clique: ele vê que a Procuradoria segura
46, clica, e tem a lista. Hoje isso exige caçar o nome numa caixa de seleção que
não diz quantos são.

As fichas seguem o resumo, que conta o universo inteiro e não o filtrado — as
contagens não mudam ao filtrar, de propósito.

### 2.3 Filtros

- Contador de filtros ativos com **limpar tudo**. Hoje dá para esquecer um filtro
  ligado e achar que a lista encolheu sozinha.
- Cada opção das caixas de seleção mostra a contagem, calculada do `universo`
  que a tela já carrega sem filtro.
- "só acima do normal" vira ficha no mesmo padrão das de setor, em vez de caixa
  de marcar solta no meio dos seletores.

### 2.4 Marcador "piorou desde a última visita"

Ao carregar a lista, compara a faixa de cada contratação com a guardada no
`localStorage`; quem subiu de faixa ganha um selo. Grava o estado novo depois de
comparar.

Limite honesto, que fica registrado no `DIVIDA.md`: é por navegador. Abrir de
outra máquina parece primeira visita e não marca nada. Primeira visita não marca
nada em vez de marcar tudo.

---

## 3. A tela de detalhe (`Contratacao.tsx`)

### 3.1 Hierarquia

Cada PA recuado sob quem o gerou, via `id_emissao_base`; a raiz com selo de
origem e o elo escrito por extenso (`ROTULO_ELO`, não `capitalize()`).

Nas **43% de cadeias com um PA só** (57 de 132 ativas), nenhum enfeite de árvore
aparece — seria moldura sem quadro. A cadeia mais funda tem 8 PAs.

Cadeia parcial: o selo da raiz diz que a origem é anterior ao período coletado,
substituindo o parágrafo solto de hoje.

### 3.2 Trilha de passagens

Uma linha por passagem, com entrada, saída e duração — a informação que hoje não
está na tela, está na aritmética do leitor:

```
hoje                                     proposto
Análise de Documentação  saiu   26/07    Análise de Documentação  26/07/24 → 26/07/24   3min
Documentos Aprovados     entrou 26/07    Documentos Aprovados     26/07/24 → 26/07/24   3min
Documentos Aprovados     saiu   26/07    Solicitação de Dotação   26/07/24 → 29/07/24   3d
Solicitação de Dotação   entrou 26/07    Liberação de Saldo       29/07/24 → 19/08/24   21d
```

Corta a tabela pela metade. A passagem aberta aparece como "desde 19/08/24".

### 3.3 Cor

A mesma escala da lista — **razão sobre a mediana da própria etapa**, não dias
brutos. Uma "Assinatura" de 21 dias numa etapa cuja mediana é 1 fica vermelha;
uma "Execução" de 300 dias fica neutra, porque é assim que ela é. Etapa sem
mediana fica sem cor, não finge uma.

Visualmente reusa o padrão que a lista já tem (`--cor` na célula, tokens
`--age-0..3`): nenhum par novo de cor entra, então o risco de contraste é o de
sempre e não um novo. Ainda assim, `verifica_contraste_claro.py` roda e eu olho
**todos** os pares — nesta sessão, escurecer uma borda para passar no piso
quebrou o contraste de um selo que usava o mesmo token como fundo.

### 3.4 Data

`DD/MM/AA` num lugar só, em `formato.ts`, junto de `dias` e `dur`, onde já
existem testes. Hoje é um `slice(0,16)` com dois `replace` no meio do JSX.

Observação, não discordância: o sistema mostra processos de 2023 a 2026, e o ano
com dois dígitos economiza dois caracteres ao custo de alguma ambiguidade em
documento oficial. `DD/MM/AAAA` é o mesmo trabalho, se preferir.

---

## 4. Fora do escopo, de propósito

Exportar para planilha · roteamento no navegador (o botão Voltar continua saindo
da aplicação) · destaque para "cobrado e parado" · paginação · qualquer
dependência nova (sem Tailwind, sem biblioteca de tabela, sem componente de
árvore — o que está descrito cabe em CSS e função pura).

## 5. Como fica verificado

- `pytest` inteiro verde (113 hoje, mais os novos de `passagens` e `ordem_elo`).
- `npx vitest run` com os testes novos de `ordenacao.ts` e das datas.
- `verifica_contraste_claro.py` em todos os pares.
- **A tela aberta no navegador**, em 1366×768 — o `DIVIDA.md` registra que a
  primeira rodada foi ao ar sem isso e dois defeitos só apareceram lá.
