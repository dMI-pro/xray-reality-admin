#!/usr/bin/env bash
# Switch Reality mask (SNI/dest) on an already installed Xray
# Usage: bash scripts/set-reality-sni.sh [sni-host]
# Example: bash scripts/set-reality-sni.sh www.microsoft.com
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root"
  exit 1
fi

SNI="${1:-www.microsoft.com}"
DEST="${SNI}:443"
XRAY_CONFIG="/usr/local/etc/xray/config.json"
SERVER_JSON="/opt/vpn-admin/data/server.json"

if [[ ! -f "$XRAY_CONFIG" ]]; then
  echo "Xray config not found: $XRAY_CONFIG"
  exit 1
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

systemctl restart xray
sleep 1

echo "Xray: $(systemctl is-active xray)"
echo "SNI : $SNI"
echo
echo "Users must re-import links from the panel (SNI changed in vless:// URL)."
