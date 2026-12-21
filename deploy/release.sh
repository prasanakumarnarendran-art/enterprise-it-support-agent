#!/usr/bin/env bash
# Run on the prepared Linux host after selecting the exact Git commit.
set -euo pipefail
cd "$(dirname "$0")/.."
export IMAGE_PREFIX=ghcr.io/prasanakumarnarendran-art/enterprise-it-support-agent
IMAGE_TAG=$(git rev-parse HEAD)
export IMAGE_TAG
test -s .secrets/app_password && test -s .secrets/admin_password || {
  echo "Initialize Compose secrets for a new installation or restore existing credentials." >&2
  exit 1
}
docker compose config --quiet
docker compose pull db api web
docker compose up -d --no-build --wait --wait-timeout 180
python3 deploy/smoke.py
