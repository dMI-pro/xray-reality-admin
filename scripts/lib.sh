#!/usr/bin/env bash
# Shared helpers for VPN deploy scripts
set -euo pipefail

pick_reality_port() {
  local port="${REALITY_PORT:-}"
  if [[ -n "$port" ]]; then
    echo "$port"
    return
  fi
  if command -v ss >/dev/null 2>&1 && ss -tln 2>/dev/null | grep -qE ':443[[:space:]]'; then
    echo "==> Port 443 is busy (Docker/site?) — using 8443 for VPN" >&2
    echo "8443"
    return
  fi
  echo "443"
}

ensure_dns() {
  # Do not break systemd-resolved stub; only fix if resolution fails
  if curl -4 -fsS --max-time 5 https://github.com -o /dev/null 2>/dev/null; then
    return 0
  fi
  echo "==> DNS fix (github.com unreachable)" >&2
  if [[ -L /etc/resolv.conf ]] && readlink /etc/resolv.conf | grep -q systemd; then
    mkdir -p /etc/systemd/resolved.conf.d
    cat > /etc/systemd/resolved.conf.d/vpn-dns.conf << 'EOF'
[Resolve]
DNS=1.1.1.1 8.8.8.8
FallbackDNS=8.8.4.4
EOF
    systemctl restart systemd-resolved 2>/dev/null || true
  else
    printf "nameserver 1.1.1.1\nnameserver 8.8.8.8\n" > /etc/resolv.conf
  fi
}

detect_xray_port() {
  python3 - << 'PY'
import json
from pathlib import Path
p = Path("/usr/local/etc/xray/config.json")
if p.exists():
    cfg = json.loads(p.read_text())
    for ib in cfg.get("inbounds", []):
        if ib.get("protocol") == "vless":
            print(ib.get("port", 443))
            break
    else:
        print(443)
else:
    print(443)
PY
}

ensure_env_var() {
  local file="$1" key="$2" value="$3"
  if grep -q "^${key}=" "$file" 2>/dev/null; then
    return 0
  fi
  echo "${key}=${value}" >> "$file"
}

# Open a port in ufw only if the firewall is active. Safe no-op otherwise.
open_firewall_port() {
  local port="$1" proto="${2:-tcp}"
  if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
    ufw allow "${port}/${proto}" >/dev/null 2>&1 || true
    echo "==> ufw: allowed ${port}/${proto}" >&2
  fi
}
