# Sistema de gargalos para o Secretário de Administração

Data: 2026-07-28
Estado: aprovado para planejamento

## Problema

O painel de parede existente serve à equipe da Central de Análise de Compras: fica numa TV, não tem interação, e responde "o que está travado agora". O Secretário de Administração precisa de outra coisa — procurar um processo específico, ver o que aconteceu com ele e quando, e registrar que já cobrou alguém a respeito.

O recorte pedido inicialmente foi "demandas da administração, geralmente iniciadas no setor Contratos - Administração". Medido no banco em 2026-07-28, esse recorte não se sustenta:

| Recorte por demandante (origem da raiz) | Cadeias | Ativas | Ativas no ciclo de compra |
|---|---|---|---|
| Só `PMM-SADM-CA - Contratos - Administração` | 33 | 8 | **1** |
| Toda a Secretaria de Administração (`PMM-SADM-*`) | 890 | 152 | 24 |
| Prefeitura inteira | 1.567 | 405 | 146 |

O recorte correto não é por quem demandou, e sim por **onde o processo está parado**. O `SCL - Setor de Compras e Licitações` fica sob a Secretaria de Administração e processa compra de todas as secretarias: das 146 contratações ativas no ciclo de compra, **80 estão paradas em setor sob o comando do Secretário**, sendo 39 na Central de Análise de Compras e 20 na Divisão de Contratos.

A maior fila isolada, porém, é de terceiros: **54 das 146 estão na Procuradoria de Licitações e Atos Administrativos** (`PMM-ADV-ADM`), fora do comando dele e travando a entrega dele. Um sistema que mostrasse só o que ele comanda esconderia justamente o que ele mais precisa escalar.

## Escopo

**Universo:** as contratações ativas no ciclo de compra da prefeitura inteira, particionadas em "na minha mão" (parada em setor `PMM-SADM-*`) e "esperando terceiros".

**Limite dos dados, declarado:** `cadeias.db` só contém assuntos de compra e contrato (Requisição de Compra, Pregão, Dispensa, Gestão de Contratos e Atas, Aditivo, Credenciamento). Demanda da administração que não seja compra — RH, patrimônio, protocolo — não está coletada e está fora deste sistema.

**Fora de escopo:** designar responsável, arquivar contratação do radar, exportação para planilha, relatório periódico, notificação por e-mail, gráfico de composição. Nada disso foi pedido.

## Decisões tomadas

| Decisão | Escolha | Razão |
|---|---|---|
| Formato | Aplicação web servida | Consulta e escrita, não vigilância passiva |
| Hospedagem | Máquina da prefeitura, rede interna | Secretário e equipe de Compras acessam por IP interno |
| Identificação | Login com senha | Rede interna compartilhada; cobrança registrada em nome de outra pessoa pode virar assunto político |
| Escrita | Cobrança com data e observação livre | O mínimo que transforma consulta em acompanhamento |
| Frontend | React + TypeScript + Vite | Maior chance de outra pessoa assumir a manutenção |
| Tema | Claro | O escuro do painel de parede resolve burn-in e ofuscamento, que não existem num desktop em horário comercial. A escala de cor de idade precisa ser **reverificada em contraste sobre fundo claro**: os tokens de `DESIGN.md` foram medidos sobre fundo escuro e não valem aqui |
| Métrica de gargalo | A que já existe | Razão entre dias na etapa e a mediana daquela etapa, piso de meio dia. Testada, e sem inventar medida nova |
| Unidade | A cadeia, na ponta viva | Igual ao painel de parede |

O build step do Vite foi levantado como risco (dependência de Node numa prefeitura sem equipe de frontend) e a escolha foi mantida. Mitigação adotada: **o bundle compilado é versionado no git e servido pelo FastAPI**, de modo que produção precise só de Python.

## Telas

**Gargalos.** Lista das contratações ativas em dois grupos: na minha mão e esperando terceiros. Colunas: objeto, secretaria demandante, onde está (elo + etapa), PA atual, parado há, o normal da etapa, mexeu há. Ordenação por faixa de atraso e, dentro da faixa, por dias parado — ordenar pela razão crua deixa a coluna de dias visualmente fora de ordem. Filtros: busca por objeto ou número de PA, secretaria demandante, setor onde está, e interruptor "só acima do normal".

**Contratação.** A cadeia inteira: cada PA com número, assunto, situação, setor, e a trilha de etapas com datas de entrada e saída. Ao lado, a linha do tempo de anotações e o formulário para registrar cobrança ou observação.

**Login.** Usuário e senha.

## Arquitetura

```
1Doc API
   │  (tarefa agendada do Windows, de hora em hora)
   ▼
cadeias.db ──────► cadeias.py ──► consulta.py ──┐
(espelho,           (domínio,      (filtro,     │
 só leitura)         38 testes)     ordem)      │
                                                ├──► api/ (FastAPI) ──► JSON
acompanhamento.db ─► acompanhamento.py ─────────┘         │
(escrita)             (domínio da anotação)               │ serve estático
                                                          ▼
                                                    web/dist (React build)
```

**Dois bancos.** `cadeias.db` é espelho descartável do 1Doc; apagar e recoletar precisa ser sempre seguro. `acompanhamento.db` guarda o que só existe aqui. No mesmo arquivo, uma recoleta poderia levar junto o registro de quem cobrou quem.

**Três módulos de domínio, nenhum sabe o que é HTTP** — mesma separação que isolou `cadeias.py` de `1doc_painel.py`:

- `cadeias.py` — existente, entra sem adaptação
- `consulta.py` — filtro, busca, ordenação e a partição SADM/terceiros
- `acompanhamento.py` — leitura e escrita do banco de anotação

**`api/`** só traduz HTTP: valida com Pydantic, chama o domínio, devolve JSON. Arquivos: `main.py`, `auth.py`, `rotas_contratacoes.py`, `rotas_acompanhamento.py`, `esquemas.py`.

**Coleta fora do processo web.** Tarefa agendada chamando `1doc_cadeia_licitacao.py ingerir`. Se o 1Doc cair de madrugada, a aplicação segue no ar mostrando dados de ontem com a data da coleta em destaque, em vez de morrer junto. A aplicação nunca escreve em `cadeias.db`.

**Dependências novas:** `fastapi`, `uvicorn`, `itsdangerous`. Hash de senha por `hashlib.scrypt`, da biblioteca padrão.

## Modelo de dados

**Uma cadeia não existe no banco** — é calculada seguindo `id_emissao_base`. Prender a anotação à cadeia a prende a um objeto instável: 7% das cadeias são parciais porque o pai ainda não foi coletado, e quando esse pai entrar, a raiz muda e a anotação fica órfã.

**A anotação pertence ao PA.** Um `id_emissao` é identidade imutável do 1Doc. O sistema grava a anotação no PA onde ela foi feita e a exibe agregada na cadeia. Se a cadeia depois se juntar a um pai recém-coletado, as anotações seguem seus PAs e continuam aparecendo. Nada órfã, sem tabela de mapeamento para manter.

**Uma tabela para os dois tipos de anotação.** Cobrança e observação são o mesmo gesto — alguém anotou algo, numa data, sobre um processo. Separá-las duplicaria consulta, índice e escrita sem ganho.

```sql
CREATE TABLE usuario (
  id INTEGER PRIMARY KEY,
  login TEXT UNIQUE NOT NULL,
  nome TEXT NOT NULL,
  senha_hash TEXT NOT NULL,
  ativo INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL
);

CREATE TABLE anotacao (
  id INTEGER PRIMARY KEY,
  id_emissao INTEGER NOT NULL,   -- o PA, identidade que nunca muda
  tipo TEXT NOT NULL CHECK (tipo IN ('cobranca','observacao')),
  texto TEXT,
  quando TEXT NOT NULL,          -- data do fato; cobrança pode ser retroativa
  registrado_em TEXT NOT NULL,   -- quando foi digitada
  usuario_id INTEGER NOT NULL REFERENCES usuario(id),
  destino TEXT                   -- só cobrança: o setor cobrado, copiado no momento
);
CREATE INDEX idx_anotacao_pa ON anotacao(id_emissao);
```

`destino` é copiado no momento da cobrança de propósito: dali a um mês o processo terá mudado de setor, e o registro precisa dizer quem foi cobrado então, não quem está com ele agora.

**O único número derivado novo:** cruzando a data da cobrança com a última movimentação do PA, o sistema marca o caso grave — *cobrado e parado desde então*. Uma contratação cobrada há 20 dias que não se mexeu vale mais atenção que uma nunca cobrada.

## Autenticação

Senha com `hashlib.scrypt`. Sessão em cookie assinado via `SessionMiddleware`. Contas criadas por comando de linha (`python -m api.usuarios criar`), sem auto-cadastro — são poucas pessoas conhecidas. Tentativas de login limitadas por IP.

## Desempenho

`cadeias.carregar()` custa **300 ms** (medido: 1.567 cadeias, banco de 6,1 MB) porque lê o banco inteiro e recalcula todas as medianas. Numa SPA que refiltra a cada tecla, isso é intolerável.

Cache em memória no processo, invalidado pelo `mtime` do `cadeias.db`: recarrega quando o coletor terminou, e não antes. Filtro e busca rodam sobre a lista já em memória, não no SQLite.

## Casos de borda

Todos observados nos dados ou no ambiente, nenhum hipotético.

**Coletor escrevendo durante consulta.** O banco está em `journal_mode=delete`, em que o escritor bloqueia o leitor: toda madrugada o usuário tomaria erro de banco travado. Ligar **WAL** no `cadeias.db` e abrir a conexão da aplicação em `file:cadeias.db?mode=ro`.

**`cadeias.db` ausente ou vazio.** Tela dizendo que a coleta ainda não rodou, com o comando para rodá-la. Nunca stack trace.

**Coleta atrasada.** Faixa permanente com "última coleta há X", em destaque se passar de 24 horas. Dado velho sem aviso é pior que tela vazia.

**PA anotado sai da janela coletada.** A anotação sobrevive, porque é por `id_emissao`. A tela mostra "PA fora do período coletado" em vez de sumir com o registro.

**Sessão expira com texto digitado.** O 401 devolve ao login preservando o rascunho. Perder uma observação longa por timeout é o jeito mais rápido de abandonarem o sistema.

**Ponta sem etapa registrada.** Existem pontas com `etapa_atual` nulo. A coluna mostra "sem etapa registrada", a linha ordena pela última movimentação e não entra no cálculo de atraso.

**Cadeia parcial.** 7% dos filhos não têm o pai no banco; para esses, o objeto e a secretaria exibidos vêm do meio da cadeia e podem enganar. Entram marcados como parciais, com a contagem visível.

**`no_ciclo_de_compra` aceita etapa nula.** O predicado testa `etapa_atual != "Execução"`, e `None != "Execução"` é verdadeiro, então contrato sem etapa registrada passa no filtro. Das 146 ativas, 27 estão nessa condição — aparecem como "Contrato · sem etapa registrada" sem trava identificável. Herdado do painel de parede, onde a spec anterior decidiu explicitamente mantê-las visíveis. Este sistema mantém o mesmo comportamento; se incomodar na tela do Secretário, a correção é do predicado em `cadeias.py` e afeta os dois sistemas.

## Testes

- Os 38 testes de `cadeias.py` continuam valendo sem alteração
- `consulta.py` — filtro, busca, partição SADM/terceiros, ordenação; mesmo padrão de `test_paginacao.py`
- `acompanhamento.py` — SQLite em memória: criar usuário, autenticar, senha errada, gravar anotação, listar por cadeia, e o cálculo de "cobrado e parado desde então"
- `api/` — `TestClient`: 401 sem sessão, login válido e inválido, escrita cria registro, filtro devolve o esperado
- Frontend — Vitest só na lógica pura (formatação, agrupamento). Renderização não é testada; o custo não paga
- Fumaça — sobe o app e bate num endpoint real

## Riscos conhecidos

**O build step.** Produção não precisa de Node porque o `dist` é versionado, mas qualquer alteração de interface exige um ambiente com Node funcionando. Daqui a dois anos, um `npm install` num projeto parado pode não rodar. É o custo aceito da escolha por SPA.

**A fila da Procuradoria não é do Secretário.** O sistema mostra e permite cobrar, mas 54 de 146 contratações dependem de um setor fora do comando dele. Se esse for o gargalo real, o sistema o torna visível sem o resolver — o que já é o objetivo.
