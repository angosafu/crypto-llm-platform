#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -x "venv/bin/python3" ]]; then
  echo "❌ No se encontró venv/bin/python3 en $ROOT_DIR/venv"
  exit 1
fi

venv/bin/python3 tools/f1_indicator_consistency.py "$@"

