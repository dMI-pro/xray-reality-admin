#!/usr/bin/env bash
# Update VPN admin panel from GitHub and apply to /opt/vpn-admin
# Usage: bash scripts/update-vpn.sh [branch]
# Run on VPS as root from /opt/xray-reality-admin
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root: sudo bash scripts/update-vpn.sh"
  exit 1
fi

REPO_DIR="/opt/xray-reality-admin"
BRANCH="${1:-main}"
RESTART_XRAY="${RESTART_XRAY:-0}"

if [[ ! -d "$REPO_DIR/.git" ]]; then
  echo "Repository not found at $REPO_DIR"
  echo "Clone first:"
  echo "  git clone https://github.com/dMI-pro/xray-reality-admin.git $REPO_DIR"
  exit 1
fi

echo "==> Pull $BRANCH from GitHub"
cd "$REPO_DIR"
git fetch origin
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"

echo "==> Apply panel update"
bash "$REPO_DIR/install-vpn-admin.sh"

if [[ "$RESTART_XRAY" == "1" ]]; then
  echo "==> Restart Xray"
  systemctl restart xray
fi

echo
echo "============================================"
echo " VPN update complete"
echo "============================================"
echo "Branch    : $BRANCH"
echo "Commit    : $(git rev-parse --short HEAD) — $(git log -1 --pretty=%s)"
echo "Panel     : $(systemctl is-active vpn-admin-web)"
echo "Xray      : $(systemctl is-active xray)"
echo
echo "Tip: RESTART_XRAY=1 bash scripts/update-vpn.sh  — also restart Xray"
