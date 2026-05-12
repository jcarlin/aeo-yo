#!/usr/bin/env bash
# One-shot bootstrap for the AEO platform dev environment.
# Idempotent: safe to re-run.
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> Syncing dependencies via uv"
uv sync --all-groups

echo "==> Installing Playwright Chromium (for Crawl4AI)"
uv run playwright install chromium

if [ ! -f .env ]; then
  echo "==> Copying .env.example -> .env (fill in API keys)"
  cp .env.example .env
fi

if [ ! -f config/settings.dev.toml ]; then
  echo "==> Copying dev settings template"
  cp config/settings.dev.toml.example config/settings.dev.toml
fi

echo "==> Ensuring data/ directories exist"
mkdir -p data/snapshots data/logs output/reports output/assets

echo "==> Running database migrations"
uv run alembic upgrade head

echo "==> Installing pre-commit hooks"
uv run pre-commit install

echo ""
echo "==> Setup complete."
echo "    Try: uv run aeo --help"
echo "    Set AEO_ENV=dev for cheap dev mode."
