# Painel de Acompanhamento de Compras (1Doc) — servidor Linux

## Requisitos
- Linux com **Python 3.10 ou mais novo** e o módulo `venv`
  (Debian/Ubuntu: `sudo apt install python3 python3-venv`).
- Acesso à internet **no momento da instalação** (o `pip` baixa 4 pacotes) e,
  depois, acesso à API do 1Doc para a coleta.
- Porta 8000 liberada na rede interna (ou a que você pôr no `.env`).

## Instalar
Extraia **com o usuário que vai rodar o painel** (não use sudo), entre na
pasta e rode:

    tar xzf painel-1doc-*.tar.gz
    cd painel-1doc
    ./instalar.sh

O script cria o ambiente Python (`.venv`), instala as dependências e agenda
a coleta de hora em hora no cron.

O pacote de primeira instalação (sem `-sem-dados` no nome) **já vem
configurado**: `.env` com a chave do 1Doc e a chave da sessão, o espelho
`cadeias.db` e o usuário `admin` (com a senha que ele tinha na máquina de
origem). **Ele tem credenciais dentro: guarde e transfira como se fosse uma
senha, e apague o `.tar.gz` do servidor depois de extrair.** Serve só para a
primeira instalação; extraído por cima de uma instalação em uso, sobrescreve
`.env` e usuários (para atualizar, veja abaixo).

Se o pacote for o `-sem-dados`, o `instalar.sh` cria o `.env` (preencha
`ONEDOC_API_KEY` e rode `./instalar.sh` de novo para agendar o cron) e pede a
senha do primeiro administrador.

## Subir
    ./iniciar.sh                 # em primeiro plano; Ctrl+C para
    sudo ./servico.sh            # como serviço: sobe com a máquina e volta se cair

Acesso: `http://<endereço do servidor>:8000`. Se você usar o serviço:
`systemctl status painel-1doc`, `systemctl restart painel-1doc`,
`journalctl -u painel-1doc -f`.

## Dados
- `cadeias.db` — espelho do 1Doc. Pode ser apagado e recoletado a qualquer
  hora. Se o pacote veio **com dados**, o painel já abre preenchido; se veio
  sem, rode a carga histórica uma vez (demora): `.venv/bin/python
  1doc_cadeia_licitacao.py backfill --meses 18`.
- `acompanhamento.db` — **usuários, cobranças, observações, arquivamentos e
  registro de atividades. Não é recoletável: faça backup dele.**

## Coleta
Automática de hora em hora (cron, ver `crontab -l`) e também pelo botão
"Atualizar dados agora" na tela (no máximo uma a cada 30 minutos).
Para rodar na mão: `./coletar.sh`. O log fica em `coleta.log`.

## Usuários
Administração pela própria tela (botão "Administração", só para admin). Pela
linha de comando, se perder o acesso:

    .venv/bin/python -m api.usuarios listar
    .venv/bin/python -m api.usuarios senha admin

## Atualizar para uma versão nova
Use o pacote `-sem-dados` (`python deploy/empacotar.py --sem-dados`):
extraia por cima da pasta atual, rode `./instalar.sh` e, se usa o serviço,
`sudo systemctl restart painel-1doc`. Ele não traz `.env` nem bancos, então
nada seu é sobrescrito.

## Problemas comuns
- **Todo mundo é deslogado ao reiniciar:** `CHAVE_SESSAO` vazia ou trocada no `.env`.
- **"A coleta ainda não rodou" na tela:** pacote sem dados; veja "Dados".
- **Coleta não atualiza:** veja `coleta.log`; quase sempre é `ONEDOC_API_KEY` vazia.
- **Outros computadores não abrem a página:** firewall bloqueando a porta 8000.
