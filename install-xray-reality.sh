#!/usr/bin/env bash
# Install Xray with VLESS + Reality on Ubuntu/Debian VPS
# Usage: bash install-xray-reality.sh [SERVER_NAME]
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root: sudo bash install-xray-reality.sh"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/scripts/lib.sh"

SERVER_NAME="${1:-MyVPS-Reality}"
PORT="$(pick_reality_port)"
SNI="www.cloudflare.com"
DEST="www.cloudflare.com:443"
XRAY_VER="v26.3.27"
INSTALL_DIR="/usr/local/bin"
CONFIG_DIR="/usr/local/etc/xray"
SHARE_DIR="/usr/local/share/xray"
OUTPUT="/root/xray-client-info.txt"

ensure_dns

echo "==> Installing packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq curl unzip openssl qrencode

echo "==> Downloading Xray ${XRAY_VER}"
TMP=$(mktemp -d)
cd "$TMP"
curl -4 -fsSL -o xray.zip "https://github.com/XTLS/Xray-core/releases/download/${XRAY_VER}/Xray-linux-64.zip"
unzip -o xray.zip xray geoip.dat geosite.dat
install -m 755 xray "$INSTALL_DIR/xray"
mkdir -p "$CONFIG_DIR" "$SHARE_DIR"
mv geoip.dat geosite.dat "$SHARE_DIR/"
rm -rf "$TMP"

echo "==> Creating systemd service"
cat > /etc/systemd/system/xray.service << 'EOF'
[Unit]
Description=Xray Service
After=network.target nss-lookup.target

[Service]
Type=simple
User=root
ExecStart=/usr/local/bin/xray run -config /usr/local/etc/xray/config.json
Restart=on-failure
RestartSec=3
LimitNOFILE=1000000

[Install]
WantedBy=multi-user.target
EOF

echo "==> Generating credentials"
UUID=$("$INSTALL_DIR/xray" uuid)
KEYS=$("$INSTALL_DIR/xray" x25519)
PRIV_KEY=$(echo "$KEYS" | awk '/PrivateKey:/ {print $2}')
PUB_KEY=$(echo "$KEYS" | awk '/Password \(PublicKey\):/ {print $3}')
if [[ -z "$PUB_KEY" ]]; then
  PRIV_KEY=$(echo "$KEYS" | awk '/Private key:/ {print $3}')
  PUB_KEY=$(echo "$KEYS" | awk '/Public key:/ {print $3}')
fi
SHORT_ID=$(openssl rand -hex 4)
SERVER_IP=$(curl -4 -fsS https://ifconfig.me || curl -4 -fsS https://api.ipify.org)

echo "==> Writing Xray config"
cat > "$CONFIG_DIR/config.json" << EOF
{
  "log": {"loglevel": "error"},
  "stats": {},
  "api": {
    "tag": "api",
    "services": ["StatsService"]
  },
  "policy": {
    "levels": {
      "0": {
        "statsUserUplink": true,
        "statsUserDownlink": true
      }
    },
    "system": {
      "statsInboundUplink": true,
      "statsInboundDownlink": true,
      "statsOutboundUplink": true,
      "statsOutboundDownlink": true
    }
  },
  "inbounds": [{
    "tag": "vless-in",
    "listen": "0.0.0.0",
    "port": ${PORT},
    "protocol": "vless",
    "settings": {
      "clients": [{"id": "${UUID}", "flow": "xtls-rprx-vision", "level": 0}],
      "decryption": "none"
    },
    "streamSettings": {
      "network": "tcp",
      "security": "reality",
      "realitySettings": {
        "show": false,
        "dest": "${DEST}",
        "xver": 0,
        "serverNames": ["${SNI}"],
        "privateKey": "${PRIV_KEY}",
        "shortIds": ["", "${SHORT_ID}"]
      }
    },
    "sniffing": {
      "enabled": true,
      "destOverride": ["http", "tls", "quic"]
    }
  }, {
    "listen": "127.0.0.1",
    "port": 10085,
    "protocol": "dokodemo-door",
    "settings": {"address": "127.0.0.1"},
    "tag": "api"
  }],
  "outbounds": [
    {"protocol": "freedom", "tag": "direct", "settings": {"domainStrategy": "UseIPv4"}},
    {"protocol": "blackhole", "tag": "block"},
    {"protocol": "freedom", "tag": "api"}
  ],
  "routing": {
    "domainStrategy": "UseIPv4",
    "rules": [
      {"type": "field", "inboundTag": ["api"], "outboundTag": "api"},
      {"type": "field", "ip": ["::/0"], "outboundTag": "block"},
      {"type": "field", "ip": ["geoip:private"], "outboundTag": "block"}
    ]
  }
}
EOF

echo "==> Applying network optimizations (BBR)"
cat > /etc/sysctl.d/99-vpn-performance.conf << 'EOF'
net.core.default_qdisc = fq
net.ipv4.tcp_congestion_control = bbr
net.core.rmem_max = 16777216
net.core.wmem_max = 16777216
net.core.netdev_max_backlog = 5000
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 65536 16777216
net.ipv4.tcp_fastopen = 3
net.ipv4.tcp_mtu_probing = 1
net.ipv4.tcp_slow_start_after_idle = 0
EOF
sysctl --system >/dev/null 2>&1

echo "==> Starting Xray"
systemctl daemon-reload
systemctl enable xray
systemctl restart xray
sleep 2

VLESS_LINK="vless://${UUID}@${SERVER_IP}:${PORT}?encryption=none&flow=xtls-rprx-vision&security=reality&sni=${SNI}&fp=chrome&pbk=${PUB_KEY}&sid=${SHORT_ID}&type=tcp&headerType=none#${SERVER_NAME}"

cat > "$OUTPUT" << EOF
=== VLESS + REALITY ===
Server IP: ${SERVER_IP}
Port: ${PORT}
UUID: ${UUID}
Flow: xtls-rprx-vision
Security: reality
SNI: ${SNI}
Public Key: ${PUB_KEY}
Short ID: ${SHORT_ID}
Fingerprint: chrome

=== Import link (copy entire line) ===
${VLESS_LINK}
EOF

qrencode -t PNG -o /root/xray-qr.png "$VLESS_LINK"

echo
echo "============================================"
echo " Xray installed successfully"
echo "============================================"
echo "Server IP : ${SERVER_IP}"
echo "Port      : ${PORT}"
if [[ "$PORT" != "443" ]]; then
  echo "Note      : 443 busy — clients must use port ${PORT} in vless link"
  echo "            Set REALITY_PORT=${PORT} in /opt/vpn-admin/.env"
fi
echo "Status    : $(systemctl is-active xray)"
echo
echo "Client link saved to: ${OUTPUT}"
echo "QR code saved to    : /root/xray-qr.png"
echo
echo "Import link:"
echo "${VLESS_LINK}"
echo
echo "Download to your PC:"
echo "  scp root@${SERVER_IP}:/root/xray-client-info.txt ."
echo "  scp root@${SERVER_IP}:/root/xray-qr.png ."
