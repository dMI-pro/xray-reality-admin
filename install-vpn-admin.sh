#!/usr/bin/env bash
# Install VPN Admin panel + Telegram bot for Xray Reality
# Usage: bash install-vpn-admin.sh
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root"
  exit 1
fi

INSTALL_DIR="/opt/vpn-admin"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/scripts/lib.sh"
SOURCE_DIR="${SCRIPT_DIR}/vpn-admin"

if [[ ! -d "$SOURCE_DIR" ]]; then
  SOURCE_DIR="$SCRIPT_DIR"
fi

echo "==> Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip rsync

echo "==> Copying files to ${INSTALL_DIR}"
mkdir -p "$INSTALL_DIR"
rsync -a --delete \
  --exclude '.env' \
  --exclude 'venv' \
  --exclude 'data' \
  --exclude '__pycache__' \
  "$SOURCE_DIR/" "$INSTALL_DIR/"

echo "==> Creating Python venv"
python3 -m venv "$INSTALL_DIR/venv"
"$INSTALL_DIR/venv/bin/pip" install -q --upgrade pip
"$INSTALL_DIR/venv/bin/pip" install -q -r "$INSTALL_DIR/requirements.txt"

REALITY_PORT_VAL="$(detect_xray_port)"

if [[ ! -f "$INSTALL_DIR/.env" ]]; then
  ADMIN_PASS=$(openssl rand -base64 12 | tr -d '/+=' | head -c 16)
  FLASK_SECRET=$(openssl rand -hex 24)
  cat > "$INSTALL_DIR/.env" << EOF
# Web panel
ADMIN_PASSWORD=${ADMIN_PASS}
WEB_PORT=8080
FLASK_SECRET=${FLASK_SECRET}
TRAFFIC_LIMIT_GB=3072

# Reality client link (port in vless URL; dest/SNI stay on 443)
REALITY_PORT=${REALITY_PORT_VAL}
REALITY_FINGERPRINT=safari

TRAFFIC_BILLING=outgoing
TRAFFIC_INTERFACE=
XRAY_API_PORT=10085

# Telegram bot (fill in to enable bot)
TELEGRAM_BOT_TOKEN=
TELEGRAM_ADMIN_IDS=
EOF
else
  ensure_env_var "$INSTALL_DIR/.env" REALITY_PORT "$REALITY_PORT_VAL"
  ensure_env_var "$INSTALL_DIR/.env" REALITY_FINGERPRINT "safari"
  ensure_env_var "$INSTALL_DIR/.env" TRAFFIC_BILLING "outgoing"
  ensure_env_var "$INSTALL_DIR/.env" XRAY_API_PORT "10085"
fi

echo "==> Bootstrapping database"
cd "$INSTALL_DIR"
"$INSTALL_DIR/venv/bin/python" - << 'PY'
from admin.users import init_db
from admin.xray import import_existing_clients, extract_server_settings, ensure_stats_config, restart_xray
init_db()
count = import_existing_clients()
extract_server_settings()
if ensure_stats_config():
    ok, message = restart_xray()
    print(f"Xray stats enabled, restart: {message}")
print(f"Imported users: {count}")
PY

echo "==> Creating systemd services"
cat > /etc/systemd/system/vpn-admin-web.service << EOF
[Unit]
Description=VPN Admin Web Panel
After=network.target xray.service

[Service]
Type=simple
WorkingDirectory=${INSTALL_DIR}
EnvironmentFile=${INSTALL_DIR}/.env
Environment=VPN_ADMIN_DIR=${INSTALL_DIR}
ExecStart=${INSTALL_DIR}/venv/bin/gunicorn -w 2 -b 0.0.0.0:\${WEB_PORT} web:app
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/vpn-admin-bot.service << EOF
[Unit]
Description=VPN Admin Telegram Bot
After=network.target xray.service

[Service]
Type=simple
WorkingDirectory=${INSTALL_DIR}
EnvironmentFile=${INSTALL_DIR}/.env
Environment=VPN_ADMIN_DIR=${INSTALL_DIR}
ExecStart=${INSTALL_DIR}/venv/bin/python bot.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable vpn-admin-web
systemctl restart vpn-admin-web

if grep -q '^TELEGRAM_BOT_TOKEN=$' "$INSTALL_DIR/.env" || grep -q '^TELEGRAM_BOT_TOKEN=\s*$' "$INSTALL_DIR/.env"; then
  systemctl disable vpn-admin-bot 2>/dev/null || true
  systemctl stop vpn-admin-bot 2>/dev/null || true
  BOT_STATUS="not configured"
else
  systemctl enable vpn-admin-bot
  systemctl restart vpn-admin-bot
  BOT_STATUS="active"
fi

if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  WEB_PORT=$(grep '^WEB_PORT=' "$INSTALL_DIR/.env" | cut -d= -f2)
  ufw allow "${WEB_PORT}/tcp" || true
fi

SERVER_IP=$(curl -4 -fsS https://ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')
WEB_PORT=$(grep '^WEB_PORT=' "$INSTALL_DIR/.env" | cut -d= -f2)
ADMIN_PASS=$(grep '^ADMIN_PASSWORD=' "$INSTALL_DIR/.env" | cut -d= -f2)

cat > /root/vpn-admin-credentials.txt << EOF
=== VPN Admin Panel ===
Web URL: http://${SERVER_IP}:${WEB_PORT}
Password: ${ADMIN_PASS}

Config file: ${INSTALL_DIR}/.env
Edit Telegram settings:
  nano ${INSTALL_DIR}/.env
  systemctl restart vpn-admin-bot

Telegram bot commands:
  /status /users /active /add name /link name /disable name /enable name /delete name
EOF

echo
echo "============================================"
echo " VPN Admin installed"
echo "============================================"
echo "Web panel : http://${SERVER_IP}:${WEB_PORT}"
echo "Password  : ${ADMIN_PASS}"
echo "Bot       : ${BOT_STATUS}"
echo
echo "Credentials saved to /root/vpn-admin-credentials.txt"
echo
echo "To enable Telegram bot:"
echo "  1. Create bot via @BotFather"
echo "  2. Get your Telegram ID via @userinfobot"
echo "  3. Edit ${INSTALL_DIR}/.env"
echo "  4. systemctl enable --now vpn-admin-bot"
