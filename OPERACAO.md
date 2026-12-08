# Operação

Este documento é para quem vai subir, parar e cuidar do sistema no dia a dia,
não para quem programou. Os comandos abaixo são para digitar exatamente como
estão, num terminal (PowerShell ou Prompt de Comando). Onde os dois terminais
precisam de um comando diferente, os dois estão escritos, com o nome do
terminal na frente.

## Subir

    pip install -r requirements.txt

Depois, defina a chave da sessão. O comando é diferente conforme o terminal
que você abriu (os dois fazem a mesma coisa, use só o que corresponde à sua
janela):

Prompt de Comando (a janela preta clássica, "cmd"):

    set CHAVE_SESSAO=<uma string longa e fixa, escolhida uma vez>

PowerShell (a janela azul, mais comum no Windows atual):

    $env:CHAVE_SESSAO = "<uma string longa e fixa, escolhida uma vez>"

Por fim, em qualquer um dos dois terminais:

    uvicorn api.main:app --host 0.0.0.0 --port 8000

Depois disso o sistema fica disponível em `http://<endereço do servidor>:8000`
para qualquer computador da rede interna.

`CHAVE_SESSAO` precisa ser sempre a mesma string, toda vez que o servidor
subir. Se ela não for definida, o sistema funciona normalmente, mas todo
mundo que estiver logado é derrubado sempre que o servidor reiniciar (porque
a sessão de cada pessoa é assinada com essa chave). Anote a string escolhida
em lugar seguro: sem ela não dá para recuperar a sessão de ninguém, só pedir
para logarem de novo.

## Parar

Feche a janela do terminal onde o `uvicorn` está rodando, ou use Ctrl+C
dentro dela. Não existe outro processo em segundo plano para derrubar.

## Login: toda a tela exige entrar primeiro

Desde esta versão, nada no sistema é visível sem login, nem a lista, nem o
detalhe de uma contratação. Só a própria tela de login (e os arquivos que ela
usa para se desenhar) ficam abertos sem sessão. Isso é intencional: o
detalhe de uma contratação mostra quem cobrou o quê, e esse texto não é para
qualquer pessoa da rede ver sem se identificar.

A verificação de senha demora cerca de meio segundo (0,45s) de propósito, em
qualquer login, certo ou errado. É assim para encarecer quem tentar adivinhar
senha por tentativa e erro. Se alguém reclamar que "o login demora", essa
demora é o desenho do sistema, não um defeito para investigar.

Depois de 5 tentativas erradas do mesmo computador, a porta fica fechada por
15 minutos para esse computador, mesmo com a senha certa. Não precisa reiniciar
nada, é só esperar.

## Criar usuário

    python -m api.usuarios criar <login> "<Nome Completo>"
    python -m api.usuarios listar

Não existe cadastro pela própria tela: só quem tem acesso a este terminal
cria gente nova. Para desativar alguém (sem apagar o histórico do que essa
pessoa registrou):

    python -c "import sqlite3; c=sqlite3.connect('acompanhamento.db'); c.execute('UPDATE usuario SET ativo=0 WHERE login=?', ('<login>',)); c.commit()"

Isso tira o acesso na hora: a próxima requisição dessa pessoa, mesmo com a
sessão ainda aberta, recebe 401.

Para redefinir a senha de alguém que esqueceu: não apague e recrie o usuário
para "resolver" isso. O `login` é único, e apagar o registro faz o histórico
de anotações dessa pessoa perder o autor (o texto continua, com "Usuário
removido" no lugar do nome). Use o subcomando `senha`, que pede a senha nova
duas vezes, do mesmo jeito que `criar`:

    python -m api.usuarios senha <login>

## Coleta

O sistema não busca dados do 1Doc sozinho: alguma coisa precisa chamar a
coleta de tempos em tempos. No Windows isso é feito pelo Agendador de
Tarefas, rodando o arquivo `coletar.bat` desta pasta de hora em hora; no
Linux, o mesmo papel é do cron, rodando `coletar.sh`.

### Windows

Para registrar a tarefa (uma vez só, num terminal aberto como administrador,
dentro desta pasta), o comando muda conforme o terminal, porque `%CD%` (a
pasta atual) só é entendido pelo Prompt de Comando; no PowerShell essa
notação não expande e a tarefa ficaria apontando para um caminho que não
existe. Use o que corresponde à sua janela:

Prompt de Comando ("cmd"):

    schtasks /create /tn "1Doc coleta" /tr "\"%CD%\coletar.bat\"" /sc hourly /ru SYSTEM /f

PowerShell:

    schtasks /create /tn "1Doc coleta" /tr "`"$PWD\coletar.bat`"" /sc hourly /ru SYSTEM /f

Nos dois casos as aspas duplicadas ao redor do caminho são propositais: sem
elas a tarefa quebra porque o nome desta pasta tem espaço ("1DOC API").
Depois de criar, confira com:

    schtasks /query /tn "1Doc coleta"

Se o terminal não for de administrador, `/ru SYSTEM` é recusado ("Acesso
negado"). Sem ele (`schtasks /create /tn "1Doc coleta" /tr "..." /sc hourly /f`)
a tarefa é criada no usuário atual e só roda **enquanto esse usuário estiver
logado** ("Modo de Logon: Interativo apenas"). Foi assim que ela ficou
registrada em 2026-10-14; para rodar com a máquina sem ninguém logado, recriar
como administrador com `/ru SYSTEM`.

Para rodar a coleta na mão, sem esperar a hora certa: dê dois cliques em
`coletar.bat`, ou rode `coletar.bat` num terminal aberto nesta pasta.

### Linux

O equivalente é `coletar.sh`. Dar permissão de execução uma vez só:

    chmod +x coletar.sh

Registrar no cron do usuário que vai rodar o servidor (`crontab -e`),
usando o caminho absoluto desta pasta:

    0 * * * * /caminho/absoluto/para/1DOC\ API/coletar.sh

A barra invertida antes do espaço é proposital: sem ela o cron entende
"1DOC" e "API/coletar.sh" como duas coisas diferentes, porque o nome da
pasta tem espaço. Depois de salvar, confira com `crontab -l`.

Para rodar a coleta na mão, sem esperar a hora certa: `./coletar.sh` dentro
desta pasta.

### Em qualquer sistema

O resultado da coleta fica registrado em `coleta.log`, que só cresce (nada
nele é apagado sozinho).

A coleta roda separada do site de propósito: se o 1Doc ficar fora do ar de
madrugada, o site continua no ar mostrando o dado de ontem, em vez de cair
junto. A tela de listagem sempre mostra a data e hora da última coleta, para
dar para perceber quando ela parou de rodar.

A aplicação percebe sozinha quando a coleta terminou e passa a mostrar o dado
novo: não precisa reiniciar o `uvicorn` depois de rodar `coletar.bat`.

## Se mexeram na tela (frontend) e não fica igual

Se alguém alterar qualquer coisa dentro da pasta `web/src` (o código da
tela), é preciso recompilar antes que a mudança apareça:

    cd web
    npm install
    npm run build

O servidor entrega os arquivos já prontos que estão em `web/dist`, não o
código fonte. Esquecer o `npm run build` depois de mexer em `web/src` é o
erro mais fácil de cometer aqui: o site continua no ar, os testes automáticos
continuam passando (nenhum deles olha para a tela), e mesmo assim quem abrir
o navegador vai ver a versão antiga. Depois de rodar o `npm run build`, é
preciso commitar o resultado (a pasta `web/dist` é versionada junto com o
código) para a mudança ir para o próximo lugar onde o sistema for instalado.

## Se mexeram no Python (backend) e não fica igual

Ao contrário da coleta (que a aplicação percebe sozinha), uma mudança no
código Python (`consulta.py`, `api/`, qualquer `.py`) só passa a valer depois
de reiniciar o `uvicorn` à mão: pare o processo (Ctrl+C) e suba de novo com o
mesmo comando de "Subir". Como `web/dist` é versionado e servido do disco,
atualizar a pasta do sistema (`git pull` ou equivalente) já coloca a tela
nova no ar na hora — mas o `uvicorn` antigo continua respondendo com o
formato de dados antigo até ser reiniciado, e a combinação (tela nova, dados
no formato velho) não dá erro nenhum, só números errados na tela.

## Diagnóstico

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Tela diz que a coleta não rodou | `cadeias.db` ausente | Rodar `coletar.bat` (Windows) ou `./coletar.sh` (Linux) |
| Faixa de coleta em vermelho, ou data muito antiga | Coleta parada há mais de 24 h | Ver `coleta.log` e conferir o agendamento: `schtasks /query /tn "1Doc coleta"` (Windows) ou `crontab -l` (Linux) |
| Erro de banco travado (`database is locked`) | WAL desligado no espelho | `python -c "import espelho; print(espelho.garantir_wal('cadeias.db'))"` |
| Todo mundo deslogado depois de reiniciar o servidor | `CHAVE_SESSAO` não foi fixada no ambiente | Definir a variável de ambiente com uma string fixa antes de subir o `uvicorn` |
| Login demorando cerca de meio segundo | Não é defeito: custo de propósito da verificação de senha | Nada a fazer |
| Interface em branco, ou aviso de "interface não compilada" | `web/dist` não foi compilado depois de uma mudança em `web/src` | `cd web && npm install && npm run build`, depois commitar `web/dist` |
| Números zerados no cabeçalho, ou as duas abas mostrando a mesma lista, depois de uma atualização | O `uvicorn` não foi reiniciado depois de uma mudança no Python: a tela nova já está no ar, mas o servidor ainda responde no formato antigo | Parar e subir o `uvicorn` de novo |
| Alguém procura `/api/docs` e recebe página não encontrada | Documentação automática da API foi desligada de propósito, para não expor a topologia da API sem login | Não é bug |
| Números das três listas mudaram muito depois de atualizar | esperado: o critério de vida passou a ser tramitação, não qualquer evento; ver spec 2026-08-17 | Nada a fazer |
| A aba "A conferir" cresce a cada coleta nas primeiras horas | esperado: cada rodada horária refaz só os PAs que tramitaram nos últimos 7 dias (`JANELA_ATIVA_DIAS`, do coletor — não os 90 dias do "ativa" do painel) mais até 200 dormentes por vez (`LIMITE_DORMENTES_POR_RODADA`), então o critério novo chega em ~14 rodadas (~14 h de agendador). Não é a lista inflando, é ela terminando de nascer. | Nada a fazer, deixar o agendador rodar; some sozinha depois de ~14 coletas |
| "Onde está" mudou de setor para muitas compras de uma vez depois de atualizar | esperado: desde 2026-10-15 o setor vem da última tramitação, não do destinatário original do PA (que estava errado na maioria dos casos) | Nada a fazer |
| Dispensa aparece "contratada" sem nenhum PA de contrato na cadeia | esperado desde 2026-10-15: na dispensa por valor a AF é assinada dentro do próprio PA; sair da etapa "Assinatura da AF" conta como compra feita, na data da assinatura. O PA continua aberto no 1Doc até o agente finalizar | Nada a fazer no sistema; encerrar o PA no 1Doc |
| "Com quem está" sem pessoa nem último despacho, e com o setor que o PA mostrava antes | a compra ainda não foi recoletada depois da atualização de 2026-10-15: até lá o setor exibido é o destinatário original do PA, que pode estar errado. Despacho sigiloso aparece como "o último despacho é sigiloso" | Esperar a coleta horária; ou rodar `coletar.bat` |

## O que pode ser apagado sem medo, e o que precisa de backup

`cadeias.db` (e os arquivos que andam junto com ele, `cadeias.db-wal` e
`cadeias.db-shm`) é o espelho do 1Doc: descartável. Pode apagar os três e
rodar `coletar.bat` de novo que ele se reconstrói sozinho, buscando os dados
outra vez do 1Doc.

`acompanhamento.db` **não pode ser apagado nem perdido**: é onde ficam os
usuários cadastrados e todas as anotações (quem cobrou o quê, de qual
contratação, e quando). Esse dado não existe em nenhum outro lugar, nem no
1Doc, nem em planilha nenhuma. **Este é o único arquivo deste sistema que
precisa de rotina de backup.** Uma cópia periódica de `acompanhamento.db`
(por exemplo, todo fim de dia, para outro lugar fora desta pasta) já
resolve.

## Um aviso para quando o sistema crescer

O controle de tentativas de login (o limite de 5 erros por 15 minutos) fica
na memória do processo do `uvicorn`, não no banco de dados. Enquanto o
`uvicorn` sobe com um único processo (como neste procedimento), isso funciona
como esperado. Se um dia alguém decidir subir mais de um processo de
`uvicorn` para atender mais gente ao mesmo tempo (mais de um "worker"), cada
processo passa a contar as tentativas por conta própria, e o limite efetivo
de tentativas multiplica pelo número de processos. Se isso vier a acontecer,
vale revisitar esse controle antes de escalar.
