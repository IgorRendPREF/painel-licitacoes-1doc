#!/usr/bin/env bash
# Instala o painel como servico do systemd: sobe junto com a maquina e volta
# sozinho se cair.   Uso: sudo ./servico.sh [usuario]
# O usuario que roda o painel e, por padrao, o dono desta pasta.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Rode com sudo."; exit 1; }
cd "$(dirname "$0")"
DIR=$PWD
USUARIO=${1:-$(stat -c %U "$DIR")}
[ -x .venv/bin/python ] || { echo "Rode ./instalar.sh primeiro."; exit 1; }

cat > /etc/systemd/system/painel-1doc.service <<UNIT
[Unit]
Description=Painel de Acompanhamento de Compras (1Doc)
After=network.target

[Service]
User=$USUARIO
WorkingDirectory=$DIR
ExecStart="$DIR/iniciar.sh"
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now painel-1doc
systemctl --no-pager status painel-1doc | head -5 || true
echo "Logs: journalctl -u painel-1doc -f"
