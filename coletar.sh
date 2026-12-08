#!/bin/sh
# Coleta incremental do 1Doc. Chamado pelo cron.
# Roda fora do processo web de proposito: se a API do 1Doc cair de madrugada,
# o sistema continua no ar mostrando o dado de ontem, em vez de morrer junto.
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8
# A chave do 1Doc mora no .env (mesmo arquivo que o iniciar.sh le).
[ -f .env ] && { set -a; . ./.env; set +a; }
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
"$PY" 1doc_cadeia_licitacao.py ingerir >> coleta.log 2>&1
