#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ -z "${BOT_TOKEN:-}" ]; then
  echo "BOT_TOKEN is not set. Export it first: export BOT_TOKEN=123456:ABC..."
  exit 1
fi

exec python3 bot.py
