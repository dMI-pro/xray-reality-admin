#!/usr/bin/env bash
# Update CEH portal (Docker site) from Git
# Usage: bash scripts/update-portal.sh [branch]
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root"
  exit 1
fi

PORTAL_DIR="/opt/ceh-portal"
BRANCH="${1:-staging}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod-vps.yml}"

if [[ ! -d "$PORTAL_DIR/.git" ]]; then
  echo "Portal repo not found at $PORTAL_DIR"
  exit 1
fi

echo "==> Pull $BRANCH"
cd "$PORTAL_DIR"
git fetch origin
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"

echo "==> Rebuild and restart containers"
docker compose -f "$COMPOSE_FILE" up -d --build

echo
echo "============================================"
echo " Portal update complete"
echo "============================================"
echo "Branch  : $BRANCH"
echo "Commit  : $(git rev-parse --short HEAD)"
docker compose -f "$COMPOSE_FILE" ps
