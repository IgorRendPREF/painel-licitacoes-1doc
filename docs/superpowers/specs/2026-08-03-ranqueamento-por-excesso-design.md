# Ranqueamento por excesso de dias, e a separação das duas listas

Data: 2026-08-03
Estado: aprovado para planejamento

## Problema

O `PRODUCT.md` define a hierarquia visual do sistema em uma frase: "a variável
mais alta da hierarquia visual é a idade da parada". A cor codifica urgência, e
tudo o mais serve a ela. Medido contra o banco real em 2026-08-03, essa
hierarquia deixou de funcionar.

Das 135 linhas visíveis hoje:

| Faixa | Linhas | % |
|---|---|---|
| `age-3` (6× o normal ou mais) | 78 | **58%** |
| sem faixa (nenhuma cor) | 34 | 25% |
| `age-2` (3–6×) | 11 | 8% |
| `age-0` + `age-1` | 12 | 9% |

A razão mediana é **35×**; a faixa mais grave começa em 6×. O máximo é 723×.
A linha mediana está seis vezes além do ponto onde a escala satura. Dentro do
`age-3` convivem 13 linhas paradas há ≤30 dias e 10 paradas há +180 dias,
todas pintadas igual: a cor parou de discriminar.

**Causa raiz.** A razão é `dias_na_etapa / max(normal, 0.5)`, e muitas etapas
têm mediana sub-diária — "Publicação do Aviso de Dispensa" normalmente leva
**0,04 dia (~1 hora)**. Um processo parado 97 dias ali dá 194×, mesmo com o
piso de meio dia no divisor. A métrica foi desenhada supondo etapas medidas em
dias; boa parte das etapas é medida em minutos, e o denominador pequeno faz a
razão explodir.

**Problema irmão, e por que resolver junto.** O `COBERTURA_DO_PAINEL.md`
registra que 678 cadeias abertas no ciclo de compra somem da tela por não se
mexerem há +90 dias. Corrigir a cobertura antes da métrica entregaria uma tela
pior que a de hoje: o universo saltaria para 813 linhas e a proporção no topo
da escala aumentaria. Os dois são sintoma da mesma pergunta não resolvida —
**o que exatamente esta tela ranqueia?**

## Correção de um número já publicado

O `COBERTURA_DO_PAINEL.md`, escrito hoje mais cedo, afirma que "678 de 813
cadeias genuinamente abertas (83%) estão invisíveis". O número está certo e a
moldura engana. Medido:

- **424 das 678 são elo `contrato`** e **443 não têm etapa registrada**.
  Trazê-las para a tela não revelaria gargalo: inundaria de contrato velho sem
  rastreio, sobre o qual não há o que cobrar.
- **254 estão de fato ainda no funil** (instrução 155, licitação 99), e
  **226 dessas têm etapa registrada**. Essas são compra esquecida de verdade:
  mediana de 312 dias parada, máximo 977, e 39 delas abertas em 2026.

O número acionável é **254, não 678**. Ainda é quase o dobro do que a tela
mostra hoje, mas é outra história, e a diferença muda o desenho. Este
documento é a fonte correta; o `COBERTURA_DO_PAINEL.md` deve ser corrigido na
implementação.

## Decisão 1: excesso de dias no lugar da razão

```
excesso = max(dias_na_etapa − normal, 0)
```

Em dias, não em múltiplos. Bandas, em dias além do normal da própria etapa:

| Banda | Token | Significado |
|---|---|---|
| `[0, 15)` | `age-0` | dentro do aceitável |
| `[15, 45)` | `age-1` | atenção |
| `[45, 120)` | `age-2` | alerta |
| `[120, ∞)` | `age-3` | crítico |

Intervalos semiabertos (`lo <= v < hi`), mesma convenção do `FAIXAS` atual em
`consulta.py`: excesso de exatamente 15 dias cai em `age-1`, não em `age-0`.

Distribuição resultante na lista operacional (104 linhas, ver Decisão 2):
**26% / 21% / 36% / 13%**, mais 3% sem sinal. O topo passa de 58% para 13%.

Os cortes são números redondos e explicáveis (quinze dias, mês e meio, quatro
meses), escolhidos por serem defensáveis em voz alta e conferidos contra a
distribuição real, não ajustados para produzir um histograma bonito.

**Por que excesso e não razão recalibrada.** Duas razões, nesta ordem:

1. **É dizível.** "Está 87 dias além do normal desta etapa" é uma frase que o
   secretário usa para cobrar alguém. "Está 194× o normal" não é. O sistema
   existe para produzir cobrança, e a métrica que ele mostra é o argumento
   dessa cobrança.
2. **Não explode.** A razão é instável por construção quando o denominador é
   sub-diário; nenhuma recalibração de faixas conserta isso, só desloca o
   ponto de saturação.

O comportamento nas bordas é o desejado: uma etapa que normalmente leva 60
dias, ocupada há 70, dá excesso de 10 dias (baixa urgência — correto); uma que
leva 1 dia, ocupada há 70, dá 69 dias (alta urgência — correto). A razão
diria 1,2× e 70×, sobrepesando a segunda em termos relativos quando o que
importa para decidir atenção é o tempo absoluto perdido.

**Alternativas descartadas.** Percentil histórico dentro da própria etapa
("pior que 95% das passagens desta etapa") discrimina bem e é estatisticamente
mais defensável, mas é ininteligível para quem lê a tela e não vira frase de
cobrança. Razão com recalibração de faixas foi descartada pelo motivo 2 acima.

**Alcance da escala.** A mesma escala vale na tela de detalhe, onde cada
passagem já é colorida por razão (`consulta.passagens`). Uma escala que
significa uma coisa na lista e outra no detalhe não é uma escala.

**O filtro "só acima do normal"** passa a significar excesso ≥ 15 dias (a
primeira fronteira de banda) e é renomeado para **"só as atrasadas"**. Hoje o
rótulo promete um corte que o limiar de 1,5× não entrega.

## Decisão 2: dois recortes, duas listas

A tela mistura duas perguntas com ações diferentes, e é essa mistura que
satura qualquer escala única.

**Lista A — "Em andamento" (104 linhas).** No ciclo de compra, movimentada há
≤90 dias, **com etapa registrada**. Ordenada por banda de excesso e, dentro da
banda, por excesso decrescente. É a tela de cobrar quem está segurando.

**Lista B — "Esquecidas" (254 linhas).** No ciclo de compra, elo `instrucao`
ou `licitacao`, parada há +90 dias. Ordenada por tempo sem mover, decrescente.
A ação aqui não é cobrar, é decidir se revive ou encerra — por isso lista
própria, e não uma seção da primeira.

Alternância por duas abas acima da tabela. A barra lateral de secretaria e os
demais filtros valem para as duas listas.

**Fora das duas: 424 contratos dormentes sem etapa registrada.** Não viram
lista porque não há o que cobrar num registro sem rastreio, e não somem no
silêncio: entram como uma linha de honestidade no rodapé, seguindo o princípio
2 do `PRODUCT.md` ("um painel de gestão que esconde a própria lacuna é pior que
nenhum painel").

**O corte "com etapa registrada" na Lista A** é o que remove 31 das 34 linhas
sem cor de hoje. São contratos que entram pela borda do predicado
`no_ciclo_de_compra`, onde `etapa_atual != "Execução"` aceita nulo. O corte é
aplicado em `consulta.ativas_do_ciclo`, **não** no predicado de `cadeias.py`
— ver Decisão 3.

## Decisão 3: a fronteira do trabalho

Tudo acontece em `consulta.py` e na camada web. **`cadeias.py` e
`1doc_painel.py` ficam intocados.**

`razao` nasce em `cadeias.carregar()` (domínio compartilhado) e o painel de
parede a consome em `1doc_painel.py:97,116,387` com faixas próprias, calibradas
para outro contexto (TV a quatro metros). Mudar o domínio quebraria o painel de
parede ou exigiria migrar os dois de uma vez.

Não é necessário: `consulta.para_linha` já recebe `dias_na_etapa` e `normal` da
cadeia, e portanto calcula `excesso` sozinho. `FAIXAS` e `_faixa` já moram em
`consulta.py` — o cálculo de banda sempre pertenceu a esta camada. O painel de
parede continua lendo `razao`, que continua sendo produzido.

Consequência aceita: por um tempo os dois sistemas usam escalas diferentes.
É melhor que a alternativa (migrar às cegas um programa cujo contexto de uso
não está sendo verificado nesta rodada) e está registrado aqui como decisão,
não como esquecimento.

## Mudanças por arquivo

**`consulta.py`**
- `FAIXAS`: limiares em dias (15, 45, 120) no lugar de múltiplos
- `LIMITE_ATRASO`: 15 dias, no lugar de 1,5×
- `_faixa(excesso)` no lugar de `_faixa(razao)`
- `para_linha`: campo `excesso` no lugar de `razao`; `dias` e `normal` seguem
- `passagens()`: mesma troca, para o detalhe usar a mesma escala
- `ativas_do_ciclo`: passa a exigir `etapa_atual` não nulo
- nova `esquecidas_no_funil(cadeias)`: dormentes com elo instrução/licitação
- nova `sem_rastreio(cadeias)`: contagem para a linha de honestidade
- `ordenar`: mesma lógica (banda, depois magnitude), lendo `excesso`
- `resumo`: devolve `em_andamento`, `esquecidas`, `sem_rastreio`

**`api/`**
- `esquemas.Linha`: `razao` → `excesso`
- `esquemas.Resumo`: `total` → `em_andamento`, `esquecidas`, `sem_rastreio`
- `rotas_contratacoes.listar`: parâmetro `lista` (`"andamento"` | `"esquecidas"`,
  padrão `"andamento"`), escolhendo o universo antes de filtrar

**`web/src/`**
- `tipos.ts`: `razao` → `excesso`; `Resumo` com os três contadores
- `api.ts`: `lista` em `FiltroConsulta`, mapeado para o parâmetro homônimo
- `componentes/Faixa.tsx`: rótulos em dias ("até 15d além do normal", "15 a
  45d", "45 a 120d", "+120d")
- `componentes/Filtros.tsx`: rótulo do interruptor vira "só as atrasadas"
- `telas/Gargalos.tsx`: abas de lista; contadores das abas vindos do `resumo`;
  a busca do universo (barra lateral e chips) passa a levar a lista ativa;
  linha de honestidade no rodapé

**`COBERTURA_DO_PAINEL.md`**: corrigir a seção 3 com a decomposição das 678
(424 contrato / 254 no funil), apontando para esta spec.

## Casos de borda

- **`normal` maior que `dias_na_etapa`** (processo mais rápido que a mediana):
  `excesso` é 0 pelo piso, cai na primeira banda. Correto: não está atrasado.
- **`dias_na_etapa` nulo** (sem etapa registrada): `excesso` nulo, sem cor.
  Na Lista A isso praticamente desaparece pelo novo corte; na Lista B
  permanece possível (28 das 254), e a ordenação por tempo sem mover não
  depende de excesso.
- **Etapa sem mediana** (menos de 4 amostras): `normal` nulo, `excesso` nulo,
  sem cor. 12 casos no universo aberto. Comportamento herdado, inalterado: sem
  referência não se inventa cor.
- **Passagens fracionárias no detalhe**: `_dias_entre` devolve dias
  fracionários, então o excesso ali também é fracionário. Uma passagem de 3
  horas numa etapa de 1 hora dá excesso de ~0,08 dia e cai na primeira banda.
- **Cadeia parcial** (raiz fora da janela coletada): sem mudança, o selo
  "parcial" continua valendo nas duas listas.

## Testes

**`tests/test_consulta.py`**
- `excesso` com `normal` fracionário, com `dias` nulo, e com `normal` maior que
  `dias` (piso em 0)
- cada fronteira de banda: excesso exatamente 15, 45 e 120 cai na banda de
  cima (intervalo semiaberto), e 14,9 / 44,9 / 119,9 na de baixo
- ordenação: por banda primeiro, por excesso dentro da banda, nulo por último
- `ativas_do_ciclo` excluindo ponta com `etapa_atual` nula
- `esquecidas_no_funil` incluindo instrução e licitação, excluindo contrato e
  excluindo o que ainda está ativo
- `resumo` com os três contadores

**`tests/test_api.py`**: campo `excesso` na resposta; `lista=esquecidas`
devolvendo universo diferente de `lista=andamento`; contadores do resumo.

**`web/`**: sem teste de renderização (convenção do projeto — só lógica pura
tem Vitest). A conferência é `npm run build` mais navegador nas duas
resoluções de sempre.

## O que este design não resolve, de propósito

- Os 424 contratos sem etapa continuam invisíveis: não há dado para rastreá-los.
- A lista de `id_assunto` da coleta continua curada à mão, sem confirmação de
  cobrir todas as secretarias (registrado no `COBERTURA_DO_PAINEL.md`).
- Nada aqui é sobre adoção — link compartilhável por contratação, contas reais,
  exportação. O sistema ainda não tem data de uso; isso volta quando tiver.
- O painel de parede segue na escala antiga (Decisão 3).
