# Projeto 1Doc — acompanhamento de compras

Painel que espelha os processos de compra do 1Doc e mostra onde cada um está
parado. Para subir, parar e cuidar do sistema: [`OPERACAO.md`](OPERACAO.md).

## O que mora onde

| Pasta ou arquivo | O que é |
|---|---|
| `api/` | Servidor (FastAPI): rotas, login, administração |
| `web/` | Tela (React). `web/src` é o código; `web/dist` é a versão compilada que o servidor entrega |
| `acompanhamento.py`, `cadeias.py`, `consulta.py`, `espelho.py` | Regras do painel: usuários e anotações, cadeias de PAs, consultas, leitura do espelho |
| `1doc_cadeia_licitacao.py` | **Coleta** do 1Doc (grava `cadeias.db`) |
| `coleta_manual.py` | Coleta disparada pelo botão da tela |
| `1doc_painel.py` | Painel de parede (TV), gera `painel.html` |
| `painel.bat`, `coletar.bat`, `coletar.sh` | Controle do painel e coleta (Windows / Linux). O Agendador de Tarefas aponta para `coletar.bat`: não mova |
| `deploy/` | Pacote e scripts para o servidor Linux (`python deploy/empacotar.py`) |
| `tests/` | Testes do servidor (`python -m pytest`); os da tela rodam em `web/` (`npx vitest run`) |
| `docs/` | Documentação: dívida técnica, cobertura, API do 1Doc, planos e specs (`superpowers/`), capturas de tela (`capturas/`) |
| `orbenk/` | Estudo da merendeira (projeto à parte) |
| `Notificação de prazo/` | Análise e script de notificação de prazo (projeto à parte) |
| `trabalhos/` | Planilhas e PDFs de levantamentos |
| `logs/` | Logs antigos. O `coleta.log` fica na raiz porque a coleta escreve nele |

Na raiz também ficam `PRODUCT.md` e `DESIGN.md` (diretrizes de produto e de
visual da tela) e os dados e segredos locais, que não vão para o git:
`cadeias.db` (espelho, recoletável), `acompanhamento.db` (usuários e
anotações, **não recoletável**) e `env.txt` (chave do 1Doc).

## Por que o código não está em subpastas
Os módulos se importam pela raiz (`import cadeias`), o servidor sobe por
`api.main:app` e o Agendador, o `painel.bat` e o pacote Linux apontam para estes
nomes. Mover quebraria a coleta agendada sem aviso. Se um dia valer a pena,
é uma tarefa própria, com os testes rodando entre cada passo.
