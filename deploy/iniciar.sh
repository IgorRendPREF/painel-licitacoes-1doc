#!/usr/bin/env bash
# Sobe o painel, em primeiro plano (Ctrl+C para). Para ficar sempre no ar,
# instale como servico: sudo ./servico.sh
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Rode ./instalar.sh primeiro."; exit 1; }
set -a; [ -f .env ] && . ./.env; set +a
exec .venv/bin/python -m uvicorn api.main:app \
  --host "${PAINEL_HOST:-0.0.0.0}" --port "${PAINEL_PORTA:-8000}"
