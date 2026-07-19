#!/usr/bin/env bash
# Full VPN deploy on VPS (Xray + admin panel). Safe next to Docker on 80/443.
# Usage:
#   BRANCH=main bash scripts/deploy-vpn.sh
#   REALITY_PORT=8443 bash scripts/deploy-vpn.sh "MyVPN-Name"
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SERVER_NAME="${1:-MyVPS-Reality}"
BRANCH="${BRANCH:-$(git -C "$REPO_DIR" branch --show-current 2>/dev/null || echo main)}"

# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/lib.sh"

echo "==> Deploy VPN from $REPO_DIR (branch: $BRANCH)"
ensure_dns

PORT="$(pick_reality_port)"
export REALITY_PORT="$PORT"

# Open the VPN port in the firewall (if ufw is active). The panel port (8080)
# is opened by install-vpn-admin.sh.
open_firewall_port "$PORT" tcp

echo "==> Install Xray Reality on port $PORT"
bash "$REPO_DIR/install-xray-reality.sh" "$SERVER_NAME"

echo "==> Install VPN admin panel"
bash "$REPO_DIR/install-vpn-admin.sh"

ENV="/opt/vpn-admin/.env"
ensure_env_var "$ENV" REALITY_PORT "$PORT"
ensure_env_var "$ENV" REALITY_FINGERPRINT "safari"
ensure_env_var "$ENV" TRAFFIC_BILLING "outgoing"
ensure_env_var "$ENV" XRAY_API_PORT "10085"

systemctl restart vpn-admin-web

echo
echo "============================================"
echo " VPN deploy complete"
echo "============================================"
echo "Branch      : $BRANCH"
echo "Reality port: $PORT"
echo "Panel       : http://$(curl -4 -fsS https://ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}'):8080"
echo "Password    : $(grep '^ADMIN_PASSWORD=' "$ENV" | cut -d= -f2-)"
echo
echo "Docker site on 80/443 is untouched."
echo "Update later: update-vpn $BRANCH"
