# Navegação por Secretaria — redesenho da tela Gargalos

Data: 2026-08-03
Estado: aprovado para planejamento

## Problema

A tela Gargalos particiona as contratações em "Na minha mão" / "Esperando terceiros" — decisão medida e documentada em `docs/superpowers/specs/2026-07-28-painel-secretario-design.md`, correta para o público que o sistema tinha então: só o Secretário de Administração, cujo "minha mão" tem sentido literal (ele comanda os setores `PMM-SADM-*` que processam compra de todo mundo).

O uso vai deixar de ser exclusivo do Secretário de Administração. Outros secretários (Saúde, Educação, etc.) vão usar o mesmo painel geral, e para eles "na minha mão" não quer dizer nada — o que importa é "tudo que a minha secretaria demandou", não "onde está parado agora". A nomenclatura também foi apontada como pouco institucional para uma ferramenta de gestão pública.

Adicionalmente, o filtro "Secretaria demandante" que já existe hoje é uma lista achatada de ~30 nomes de setor específicos (`Compras Educação`, `Contratos - Saúde`, `Divisão de Materiais e Serviços`...), sem agrupamento por secretaria — quem quer "tudo da Saúde" precisa saber de antemão todos os nomes de setor que pertencem a ela.

## Escopo

Este redesenho é só da tela **Gargalos** (`web/src/telas/Gargalos.tsx` e `Filtros.tsx`) e do módulo `consulta.py` que a alimenta. Não muda:

- O painel de parede (`1doc_painel.py`, `DESIGN.md`/`PRODUCT.md` — outro produto, outro público, sem interação).
- A tela **Contratação** (detalhe de uma cadeia).
- Autenticação — continua um login único e geral (`docs/superpowers/specs/2026-07-28-painel-secretario-design.md` §Autenticação), sem contas por secretaria nem restrição de acesso. A separação por secretaria é só navegação/filtro.
- Telas estreitas — `web/src/estilo.css` segue sem media query (dívida já registrada em `DIVIDA.md`); a barra lateral fixa nova **piora** esse ponto cego (largura fixa disputando espaço com a tabela), mas não é escopo resolver agora.

## Decisões

### 1. Secretaria substitui "na minha mão / esperando terceiros"

A navegação principal passa a ser por **Secretaria demandante institucional** — quem pediu a compra, agregado no nível de secretaria, não no nível do setor específico. "Onde está" (setor que segura o processo agora) deixa de ser uma partição de primeira classe: continua existindo só como coluna da tabela e como o filtro secundário "Setor onde está" que já existe, sem mudança de comportamento.

O conceito de "minha mão" não desaparece de fato — vira "selecionar Secretaria de Administração", que mostra as próprias demandas dela. Só deixa de ser um caso especial hardcoded (`PREFIXO_SADM` em `consulta.py`) para virar só mais um valor do mesmo mecanismo que serve qualquer secretaria.

### 2. Layout: barra lateral fixa

Mudança de layout de uma coluna para duas: barra lateral fixa à esquerda lista **todas** as secretarias com contratação ativa (sem truncar — nada de "+N outras" escondendo secretaria: essa é a razão de ter descartado a alternativa de abas no topo), ordenada por volume decrescente, com "Todas as secretarias" fixo no topo. Clicar numa secretaria seleciona; clicar nela de novo desliga o filtro e volta para "Todas" — mesmo padrão de toggle que as fichas de setor já têm hoje (`p.setor === s.setor ? "" : s.setor`).

O drill-down para o setor específico dentro da secretaria selecionada (ex.: "Divisão de Materiais e Serviços" dentro de Administração) aparece como uma fileira de chips no topo do painel principal — reaproveita exatamente o componente de fichas que já existe (`Filtros.tsx`), só trocando a fonte dos dados.

Segue a mesma regra de contagem que as fichas já seguem hoje: contadas sobre o universo sem filtro (`todasAsLinhas`), não sobre a lista já filtrada — senão a opção some da barra assim que for selecionada e não há como voltar.

### 3. Cabeçalho institucional

```
PREFEITURA MUNICIPAL DE MAFRA                      coleta há 4 min
Painel de Acompanhamento de Compras          137 contratações em andamento
```

Troca o título "Gargalos" (informal, sem contexto) por um cabeçalho de duas linhas: identificação institucional acima do nome do produto. `faixa-coleta` mantém o comportamento atual (vermelho se coleta > 24h).

### 4. Tabela com mais respiro

Mesma estrutura de colunas de hoje. Ajustes visuais: zebra sutil entre linhas (`--superficie` já existe como token, sem cor nova), cabeçalho em caixa alta cinza mais discreto, números seguem alinhados à direita com `tabular-nums` (já é assim). Não é mudança de conteúdo, é refino de `estilo.css`.

## Derivação de Secretaria a partir do setor

O nome de setor no banco (`origem_setor`, ex.: `"PMM-SEDUC-C - Compras (Educação)"`) tem um código hierárquico que **quase sempre** identifica a secretaria pelo segundo segmento (`PMM-SEDUC` → Educação, `PMM-SMS` → Saúde). A exceção: a SADM hospeda, dentro da própria Divisão de Contratos, uma mesa dedicada a cada secretaria (`PMM-SADM-DGA-SCL-DC-CE - Compras Educação`) — pelo código isso é SADM, pelo nome é Educação, e o nome é o que importa aqui.

Resolvido com uma função `secretaria_de(setor: str) -> str` em `consulta.py`, com uma lista ordenada de prefixos (mais específico primeiro), fallback `"Outros"` para qualquer setor não mapeado:

```python
# Mais específico primeiro: as mesas que a SADM hospeda para outras secretarias
# dentro da própria Divisão de Contratos, identificadas pelo nome, não pelo código.
_SECRETARIA_ESPECIAL = [
    ("PMM-SADM-DGA-SCL-DC-CE",    "Secretaria de Educação"),
    ("PMM-SADM-DGA-SCL-DC-CGAB",  "Gabinete do Prefeito"),
    ("PMM-SADM-DGA-SCL-DC-CMADU", "Secretaria de Meio Ambiente e Desenvolvimento Urbano"),
    ("PMM-SADM-DGA-SCL-DC-COSP",  "Secretaria de Obras e Serviços Públicos"),
    ("PMM-SADM-DGA-SCL-DC-CS",    "Secretaria Municipal de Saúde"),
]

# Regra geral: segundo segmento do código.
_SECRETARIA_POR_PREFIXO = [
    ("PMM-SADM",   "Secretaria de Administração"),
    ("PMM-SMS",    "Secretaria Municipal de Saúde"),
    ("PMM-SEDUC",  "Secretaria de Educação"),
    ("PMM-SASH",   "Secretaria de Assistência Social e Habitação"),
    ("PMM-SMASH",  "Secretaria de Assistência Social e Habitação"),
    ("PMM-SMADU",  "Secretaria de Meio Ambiente e Desenvolvimento Urbano"),
    ("PMM-SOSP",   "Secretaria de Obras e Serviços Públicos"),
    ("PMM-SGDETC", "Secretaria de Governo, Desenvolvimento Econômico, Turismo e Cidadania"),
    ("PMM-SFP",    "Secretaria de Fazenda e Planejamento"),
    ("PMM-SAI",    "Secretaria de Agricultura e Interior"),
    ("PMM-CBM",    "Corpo de Bombeiros Militar"),
    ("PMM-PM",     "Polícia Militar"),
    ("PMM-PC",     "Polícia Civil"),
    ("PMM-CG",     "Gabinete do Prefeito"),
    ("PMM-AC",     "Assessoria de Comunicação"),
    ("PMM-SC",     "Secretaria de Compliance"),
]
```

A lista acima cobre os prefixos identificados numa varredura de `origem_setor` em 2026-08-03 (110 valores distintos); não é exaustiva — setor sem prefixo reconhecido cai em `"Outros"` em vez de quebrar. Completar o mapeamento é trabalho de manutenção incremental, não um bloqueio: a tabela vive em código, versionada, e um novo setor do 1Doc só precisa de uma linha nova quando aparecer agrupado em "Outros" com volume que incomode.

A normalização de espaço solto (`"PMM- SC"` no dado bruto) e comparação por prefixo (não igualdade exata) ficam por conta de `secretaria_de`, não da tabela.

## Mudanças de API e domínio

**Renomeação para evitar colisão de conceito.** Hoje `secretaria` (parâmetro de filtro, prop do frontend) já existe e filtra pelo setor específico que demandou (ex.: `"Compras Educação"`). Esse conceito passa a se chamar `setor_demandante`. `secretaria` fica livre para o novo nível institucional.

`consulta.py`:
- Remove `na_minha_mao`, `PREFIXO_SADM`.
- Adiciona `secretaria_de(setor)` (acima).
- `para_linha`: adiciona campo `secretaria` (resultado de `secretaria_de(origem_setor)`); campo `grupo` sai.
- `filtrar(lista, q, secretaria="", setor_demandante="", setor="", so_atrasadas=False)`: `secretaria` filtra por `l["secretaria"]`; `setor_demandante` filtra por `l["demandante"]` (era o parâmetro `secretaria` antigo); `setor` continua igual (onde está).
- `resumo`: `por_secretaria` (substitui `minha_mao`/`terceiros` — lista de `{secretaria, n}`, ordenada por `n` decrescente, é a fonte da barra lateral) e `por_setor_demandante` (substitui `por_setor` — mesma lista de hoje, mas soma só dentro da secretaria já selecionada, é a fonte dos chips).

`api/esquemas.py` e `api/rotas_contratacoes.py`: troca os mesmos nomes de campo/parâmetro, mecânico.

`web/src/tipos.ts`, `Filtros.tsx`, `Gargalos.tsx`: `grupo` sai; entra `secretaria` (estado da barra lateral) e `setorDemandante` (estado dos chips, renomeado de `setor` no sentido demandante — cuidado para não confundir com o `setor` de "onde está", que continua existindo com esse nome).

## Componente novo: barra lateral

`web/src/componentes/BarraSecretarias.tsx` (novo arquivo — o componente de fichas horizontal não serve para uma lista vertical fixa com item ativo persistente). Recebe a mesma lista `todasAsLinhas` que `Filtros` já recebe hoje, calcula `por_secretaria` no cliente do mesmo jeito que `Filtros` já calcula `por_setor`/`por_secretaria` hoje (ou consome do `resumo` do servidor — a decidir no plano, mas a barra lateral e os chips precisam ficar consistentes um com o outro na mesma fonte).

`estilo.css`: `.pagina` deixa de ser só coluna única; precisa de um contêiner flex com a barra (largura fixa, ~200px) e o conteúdo (`flex: 1; min-width: 0`, mesma lição do comentário já existente sobre `<select>` não encolher).

## O que fica igual

- Busca por objeto/PA, filtro "Setor onde está", "só acima do normal", ordenação por coluna com ciclo de três cliques, faixas de atraso por cor, marcador "piorou", selo "cobrado e parado", hierarquia da cadeia no detalhe — nada disso muda.
- `cadeias.py`, `espelho.py`, ingestão — fora de escopo, este documento é só a camada de apresentação/consulta.

## Casos de borda

- **Setor sem secretaria mapeada.** Cai em `"Outros"` na barra lateral, nunca desaparece nem quebra a lista.
- **Secretaria sem contratação ativa no momento.** Não aparece na barra — mesma regra que hoje já aplica às fichas de setor (lista dinâmica, não um roster fixo de ~25 secretarias sempre visível).
- **Cadeia parcial** (raiz fora da janela coletada, `objeto`/`origem_setor` vêm do meio da cadeia): a secretaria derivada pode enganar do mesmo jeito que o demandante já engana hoje nesse caso — comportamento herdado, já coberto pelo selo "parcial" existente.

## Testes

- `consulta.py`: `secretaria_de` — cada prefixo da tabela, os 5 casos especiais da SADM, um prefixo desconhecido caindo em "Outros", e o `"PMM- SC"` com espaço solto. `filtrar`/`resumo` com os parâmetros renomeados.
- Frontend (Vitest, só lógica pura, como já é convenção aqui): agrupamento de `por_secretaria` se o cálculo for feito no cliente.
- Fumaça: `test_painel_fumaca.py` continua valendo, ajustado para os parâmetros novos se ele os exercitar.
