#!/usr/bin/env bash
# Instala o painel nesta pasta: ambiente Python isolado (.venv), dependencias,
# configuracao (.env), primeiro administrador e coleta de hora em hora no cron.
# Pode rodar de novo sem estragar nada (serve para atualizar).
set -euo pipefail
cd "$(dirname "$0")"

PY=${PYTHON:-python3}
command -v "$PY" >/dev/null || {
  echo "python3 nao encontrado. Debian/Ubuntu: sudo apt install python3 python3-venv"; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' || {
  echo "Precisa de Python 3.10 ou mais novo (achei: $("$PY" -V 2>&1))."; exit 1; }

echo "==> Ambiente Python (.venv) e dependencias"
# O pip e o teste: um venv que falhou no meio deixa o python la, sem pip.
if [ ! -x .venv/bin/pip ]; then
  rm -rf .venv
  "$PY" -m venv .venv || {
    rm -rf .venv
    echo "Nao consegui criar o ambiente. Debian/Ubuntu: sudo apt install python3-venv"; exit 1; }
fi
.venv/bin/python -m pip install --quiet -r requirements.txt

echo "==> Configuracao (.env)"
if [ ! -f .env ]; then
  cp .env.example .env
  chave=$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')
  sed -i "s/^CHAVE_SESSAO=.*/CHAVE_SESSAO=$chave/" .env
  chmod 600 .env
  echo "    .env criado com uma CHAVE_SESSAO nova."
fi

if [ "$(.venv/bin/python -m api.usuarios listar | wc -l)" -eq 0 ]; then
  echo "==> Primeiro administrador (login: admin)"
  .venv/bin/python -m api.usuarios criar admin "Administrador" --admin
fi

echo "==> Coleta de hora em hora (cron)"
if ! grep -q '^ONEDOC_API_KEY=.\+' .env; then
  echo "    ONEDOC_API_KEY ainda vazia no .env: cron nao foi agendado."
  echo "    Preencha a chave e rode ./instalar.sh de novo."
elif crontab -l 2>/dev/null | grep -qF "$PWD/coletar.sh"; then
  echo "    ja agendada."
else
  (crontab -l 2>/dev/null || true; echo "0 * * * * \"$PWD/coletar.sh\"") | crontab -
  echo "    agendada (crontab -l para ver)."
fi

cat <<MSG

Pronto. Para subir:  ./iniciar.sh
Para ficar no ar sempre (systemd):  sudo ./servico.sh
Detalhes em LEIA-ME.md
MSG
