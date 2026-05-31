#!/usr/bin/env bash
# Switch Reality mask (SNI/dest) on an already installed Xray
# Usage: bash scripts/set-reality-sni.sh [sni-host]
# Example: bash scripts/set-reality-sni.sh www.cloudflare.com
#
# IMPORTANT: After running, users must DELETE the old profile in v2rayNG/Happ
# and import a fresh link from the panel (Copy link / Show QR).
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root"
  exit 1
fi

SNI="${1:-www.cloudflare.com}"
DEST="${SNI}:443"
XRAY_CONFIG="/usr/local/etc/xray/config.json"
SERVER_JSON="/opt/vpn-admin/data/server.json"
XRAY_BIN="/usr/local/bin/xray"

if [[ ! -f "$XRAY_CONFIG" ]]; then
  echo "Xray config not found: $XRAY_CONFIG"
  exit 1
fi

echo "==> Checking dest $DEST"
if ! curl -fsSI --connect-timeout 8 "https://${SNI}/" >/dev/null 2>&1; then
  echo "WARNING: cannot reach https://${SNI}/ from this VPS"
  echo "Reality may not work with this dest. Continue anyway? (ctrl+C to abort)"
  sleep 3
fi

echo "==> Set Reality mask to $SNI"

python3 - <<PY
import json
from pathlib import Path

sni = "${SNI}"
dest = "${DEST}"
config_path = Path("${XRAY_CONFIG}")
config = json.loads(config_path.read_text())
for inbound in config.get("inbounds", []):
    if inbound.get("protocol") != "vless":
        continue
    rs = inbound["streamSettings"]["realitySettings"]
    rs["serverNames"] = [sni]
    rs["dest"] = dest
    break
else:
    raise SystemExit("VLESS inbound not found")
config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n")

server_path = Path("${SERVER_JSON}")
if server_path.exists():
    data = json.loads(server_path.read_text())
    data["sni"] = sni
    data["dest"] = dest
    server_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
PY

echo "==> Validate config"
"$XRAY_BIN" run -test -config "$XRAY_CONFIG"

systemctl restart xray
sleep 1

echo
echo "============================================"
echo " Reality SNI updated"
echo "============================================"
echo "Xray : $(systemctl is-active xray)"
echo "SNI  : $SNI"
echo "Dest : $DEST"
echo
echo "NEXT STEPS (required):"
echo "  1. Open panel → Users → Copy link (or Show QR)"
echo "  2. On phone: DELETE old VPN profile completely"
echo "  3. Import the NEW link (check sni=$SNI in URL)"
echo
echo "TLS handshake error = old profile with wrong sni= still on phone."
