#!/usr/bin/env bash
# One-time bootstrap: clone xray-reality-admin and link update command
# Usage: bash scripts/setup-vps-repo.sh
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root"
  exit 1
fi

REPO_URL="${REPO_URL:-https://github.com/dMI-pro/xray-reality-admin.git}"
REPO_DIR="/opt/xray-reality-admin"
BRANCH="${BRANCH:-new-trafic}"

apt-get update -qq
apt-get install -y -qq git

if [[ -d "$REPO_DIR/.git" ]]; then
  echo "==> Repo already exists at $REPO_DIR"
  cd "$REPO_DIR"
  git remote set-url origin "$REPO_URL"
  git fetch origin
  git checkout "$BRANCH"
  git pull --ff-only origin "$BRANCH" || true
else
  echo "==> Cloning $REPO_URL → $REPO_DIR (branch $BRANCH)"
  git clone --branch "$BRANCH" "$REPO_URL" "$REPO_DIR"
fi

chmod +x "$REPO_DIR/scripts/"*.sh "$REPO_DIR/"*.sh

ln -sf "$REPO_DIR/scripts/update-vpn.sh" /usr/local/bin/update-vpn
ln -sf "$REPO_DIR/scripts/update-portal.sh" /usr/local/bin/update-portal

echo
echo "============================================"
echo " VPS repo setup complete"
echo "============================================"
echo "VPN repo  : $REPO_DIR"
echo "Portal    : /opt/ceh-portal (already present)"
echo
echo "Deploy VPN (first time or reinstall):"
echo "  bash $REPO_DIR/scripts/deploy-vpn.sh"
echo
echo "Update VPN after git push:"
echo "  update-vpn"
echo "  update-vpn $BRANCH"
echo "  RESTART_XRAY=1 update-vpn $BRANCH"
echo
echo "Update portal:"
echo "  update-portal"
echo "  update-portal staging"
