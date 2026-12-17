#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_USER="${SUDO_USER:-$USER}"

echo "============================================================"
echo "  Angel One Telegram Algo Bot — 1-Click VPS Installer"
echo "============================================================"

sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip

cd "$APP_DIR"
if [ ! -d "venv" ]; then
  python3 -m venv venv
fi
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "Created .env from .env.example (PAPER_TRADING=True)."
fi

mkdir -p data logs

sudo tee /etc/systemd/system/angelbot.service >/dev/null <<EOF
[Unit]
Description=Angel One Telegram Algo Trading Engine
After=network.target

[Service]
Type=simple
User=${APP_USER}
WorkingDirectory=${APP_DIR}
ExecStart=${APP_DIR}/venv/bin/python ${APP_DIR}/main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/angelbot-web.service >/dev/null <<EOF
[Unit]
Description=Angel One Algo Desk Web Dashboard
After=network.target

[Service]
Type=simple
User=${APP_USER}
WorkingDirectory=${APP_DIR}
ExecStart=${APP_DIR}/venv/bin/python ${APP_DIR}/web_app.py --no-browser
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now angelbot-web.service
sudo systemctl enable angelbot.service

PUBLIC_IP="$(curl -s ifconfig.me || echo '<VPS_IP>')"
echo ""
echo "Installation complete!"
echo "1. Open Browser Setup: http://${PUBLIC_IP}:8080/settings"
echo "2. Enter client Angel One + Telegram credentials and click Save."
echo "3. Start trading engine: sudo systemctl start angelbot.service"
echo "============================================================"
