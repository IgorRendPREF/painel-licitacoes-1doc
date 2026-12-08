# Dívida conhecida

Levantada durante a construção do sistema, avaliada, e deixada de propósito.
Cada item traz por que não foi corrigido, para a decisão poder ser revista com
o mesmo contexto que a tomou.

## Verificado no navegador em 2026-08-03

A pendência anterior desta seção — "ninguém abriu a aplicação num navegador" —
foi fechada. A tela foi aberta contra o banco real (131 contratações ativas),
em **1366x768 e 1920x1080**, e conferida item a item:

- Nenhuma rolagem horizontal nas duas resoluções.
- A barra lateral lista as secretarias com contratação ativa, mais "Todas as
  secretarias" no topo; clicar numa filtra a tabela e escopa os chips de
  setor demandante a ela, sem empurrar nada para fora.
- O ciclo de três cliques do cabeçalho funciona nas duas direções e volta à
  ordem de gravidade do servidor, com `aria-sort` acompanhando.
- Nulo cai para o fim da coluna nas duas direções.
- Uma cadeia de 8 PAs e profundidade 4 desenha a hierarquia por recuo; o selo
  de origem só aparece na raiz; uma cadeia de um PA só não tem recuo nem selo.
- Passagem sem mediana de referência fica em tinta neutra, não numa cor de
  idade inventada (conferido por `getComputedStyle`, não a olho).
- O marcador "piorou" aparece só em quem subiu de faixa e grava o universo
  inteiro (104 ids), não a lista filtrada.

A Tarefa 10 (navegação por secretaria) repetiu a conferência nas mesmas duas
resoluções para a barra lateral, os chips e a tabela: contagem de secretarias
e de chips batendo com a linha filtrada, `aria-pressed` alternando certo em
botão de secretaria e de chip, zebra e hover conferidos por
`getComputedStyle` (não a olho) e ausência de rolagem horizontal medida por
`scrollWidth`/`clientWidth`. Detalhes em
`.superpowers/sdd/2026-08-03-navegacao-secretaria/task-10-report.md`.

A Tarefa 8 (rodada de 2026-08-04) mediu a troca de métrica no navegador, contra
o banco real: aba "Em andamento" com 104 linhas (era 135), `age-3` em 14 delas
— 13,5%, minoria, contra os 58% da razão antiga — e nenhuma linha "sem etapa
registrada"; aba "Esquecidas" com 254 linhas, ordenadas por "Mexeu há"
decrescente, primeira linha em 977 dias. Troca de aba preservou filtros e
secretaria selecionada; "limpar N filtros" não trocou a aba. Detalhes em
`.superpowers/sdd/2026-08-04-ranqueamento-por-excesso/task-8-report.md`.

**O que continua desconhecido:** 2560x1440 e 3840x2160 (a parede de TV usa o
`1doc_painel.py`, que é outro programa, mas a aplicação também pode acabar lá);
qualquer navegador que não seja o Chromium do Playwright; e telas estreitas —
`web/src/estilo.css` continua sem nenhuma media query. A barra lateral fixa
(220px) piora esse ponto cego: numa tela estreita ela agora disputa espaço com
a tabela, sem media query pra nenhum dos dois lados.

**O que a conferência revelou de layout, e ficou assim de propósito:** os
chips de setor demandante só aparecem depois de escolher uma secretaria na
barra lateral, então não empurram a tabela por padrão. Com uma secretaria
grande selecionada a lista de chips ainda pode ocupar mais de uma linha
antes da tabela; numa tela de consulta com rolagem isso é aceitável.

## Duas métricas de urgência, de propósito

**`consulta.py` e `1doc_painel.py` deixaram de medir a mesma coisa.** Até
2026-08-03 os dois usavam razão (múltiplos da mediana da etapa) e divergiam
só nos rótulos. Desde a rodada de 2026-08-04, esta aplicação mede **dias além
do normal** e o painel de parede continua em razão.

A troca foi feita porque a razão saturava: 58% das linhas caíam na faixa mais
grave, com mediana de 35× contra um topo de escala que começa em 6×, porque
muitas etapas têm mediana sub-diária e o divisor pequeno faz a razão explodir.
O painel de parede não foi migrado junto porque é outro contexto de uso (TV a
quatro metros, sem interação) e não foi verificado nesta rodada: migrar às
cegas trocaria um problema medido por um não medido. Ver
`docs/superpowers/specs/2026-08-03-ranqueamento-por-excesso-design.md`,
Decisão 3.

Consequência: os rótulos das faixas seguem existindo em três lugares
(`consulta.py`, `1doc_painel.py`, `web/src/componentes/Faixa.tsx`), e agora
dois deles descrevem grandezas diferentes. Quem for unificar precisa verificar
o painel de parede no contexto dele antes, não só copiar os limiares.

**O critério de vida também é compartilhado, e mudou junto sem tocar no
painel de parede.** Desde a spec 2026-08-17 (entrada por tramitação),
`cadeias.carregar` decide ativa vs dormente por `ultima_tramitacao` (evento
com `destino_setor` preenchido) em vez de `ultima_movimentacao` (que incluía
arquivamento de caixa, ação do setor, não do processo). `1doc_painel.py`
chama a mesma `cadeias.carregar`, então herdou a correção sem receber nenhum
commit — a TV também para de mostrar como "ativo" um processo cuja última
tramitação real foi há centenas de dias. O efeito é desejável (o painel de
parede tinha o mesmo defeito que a tela principal), mas quem olhar as
contagens da parede vai vê-las mudar no mesmo dia da coleta, sem explicação
nenhuma no próprio arquivo — a explicação está aqui e na spec.

E não são só duas escalas: `1doc_painel.py` também carrega `FAIXAS_DIAS`
(8/21/46, dias absolutos, sem dividir por mediana nenhuma), usada onde não há
mediana de referência para calcular razão. Quem for unificar tem três
grandezas para conciliar, não duas — razão, dias além do normal, e dias
absolutos como fallback.

## Teste que não protege

**`test_limite_de_tentativas_e_atomico_sob_concorrencia` passa mesmo com o lock
removido** (verificado: 0 detecções em 50 tentativas). Ele valida que a exclusão
mútua funciona quando está lá, mas não falharia se alguém a removesse. Um teste
que não pode falhar é pior que nenhum, porque o próximo a mexer confia nele.
Vale renomear para dizer o que realmente cobre, ou remover.

## Armadilha para quem for endurecer a senha

**O hash de preenchimento usa os parâmetros correntes do módulo**, não os do
registro. Enquanto todos os usuários tiverem o mesmo custo, tudo bem. Se alguém
subir `_N`, `_R` ou `_P` em `acompanhamento.py` sem regerar os hashes
existentes, o tempo de resposta volta a diferenciar login que existe de login
que não existe (medido: cerca de 4x), reabrindo parcialmente a enumeração de
usuários que foi fechada de propósito. O subcomando `python -m api.usuarios
senha` é a ferramenta para regerar.

## Limites conhecidos, aceitos

- **Limitador de tentativas de login vive na memória do processo.** Com mais de
  um worker do uvicorn, cada um conta por conta própria e o limite multiplica.
  Ver `OPERACAO.md`.
- **A sessão não é revogável antes de expirar**, exceto desativando o usuário
  (que agora funciona de imediato). O `SessionMiddleware` é sem estado por
  desenho, e guardar sessão exigiria dependência nova.
- **`normpath` não resolve link simbólico** ao servir arquivos do `web/dist`.
  Um symlink apontando para fora vazaria, mas criá-lo exige acesso de escrita ao
  diretório, o que já seria comprometimento total.
- **Busca linear por `id_emissao`** a cada requisição de detalhe: 3,1 ms
  medidos com 1.567 cadeias. Otimizar sem problema medido não paga.
- **O cookie de sessão é assinado, não cifrado.** `id`, `login` e `nome` são
  legíveis por quem vir o cookie. Rede interna sem TLS.
- **Sem roteamento no navegador.** O botão Voltar sai da aplicação, e não há
  link para uma contratação específica. É o primeiro pedido que costuma vir.
- **A tela de detalhe não mostra a faixa de coleta**, só a de gargalos. Dá para
  ficar nela sem sinal de que o dado está velho.
- **O marcador "piorou" é por navegador.** As faixas da visita anterior ficam
  no `localStorage`, então abrir de outra máquina parece primeira visita e não
  marca nada. Guardar por usuário exigiria tabela no `acompanhamento.db` e uma
  rota de escrita; o marcador não vale isso enquanto for um usuário só.
- **O predicado de escrita aceita as 813 cadeias do ciclo de compra, mas só
  389 são alcançáveis pela tela hoje** (104 em andamento, 254 esquecidas, 31
  ativas sem etapa). As outras 424 — contratos dormentes sem etapa registrada
  — não aparecem em nenhuma lista e não há link por contratação para chegar
  nelas, então continuam sem lugar na tela apesar de já aceitarem registro.
  É a Decisão 1 da spec: uma regra de escrita só, em vez de um predicado
  duplicado que diverge da composição das listas. Os 424 ficam graváveis na
  prática no dia em que existir link por contratação. (Desde 2026-08-17 as
  ativas sem etapa **do funil** entram na lista operacional — não ter etapa em
  instrução ou licitação é o gargalo, não a falta dele. Só as de contrato
  continuam fora.)
- **Compra que nunca entrou em etapa ganha régua de "aguardando início"
  (2026-10-15), mas quem saiu da última etapa e não entrou em outra continua
  sem régua.** O primeiro caso é "ninguém começou" e tem mediana medida (tempo
  até a primeira etapa, por elo); o segundo não tem referência honesta, então
  vai para o fim da ordem como antes.
- **"Onde está" é o destino da última tramitação.** Tramitação para vários
  destinos ao mesmo tempo existe no 1Doc e fica o último registrado — não
  medido quantas vezes acontece. Linha ainda não recoletada depois de
  2026-10-15 cai no `destino_setor` (destinatário original), que é o valor
  errado de antes; some sozinha com a coleta horária.
- **`/api/contratacoes?lista=andamento|esquecidas` ficaram sem consumidor na
  tela** desde a tela de compras por abertura (spec 2026-10-15). Só
  `lista=a_conferir` é chamada. Não foram removidas para não reescrever os
  testes delas na mesma rodada; podar junto com `ativas_do_ciclo`,
  `esquecidas_no_funil`, `resumo` e `sem_rastreio` quando ninguém mais usar.
- **A tela principal ainda se chama `Gargalos.tsx`** e o marcador "piorou"
  ainda grava na chave `gargalos:faixas`. Renomear o arquivo não muda nada
  para quem usa; renomear a chave apagaria o histórico de "piorou" de todo
  navegador.
- **`/api/compras` manda todas as compras (≈ 800, ~500 KB sem compressão,
  com gzip ligado).** O navegador recorta tudo; enquanto a base for da ordem
  de milhar isso é instantâneo. Se passar de dezenas de milhares, mover o
  corte de período para o servidor.
