#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY_BIN="${PYTHON_BIN:-$ROOT_DIR/venv/bin/python3}"

if [[ ! -x "$PY_BIN" ]]; then
  echo "Python no encontrado en: $PY_BIN"
  echo "Define PYTHON_BIN o crea venv en $ROOT_DIR/venv"
  exit 1
fi

"$PY_BIN" "$ROOT_DIR/tools/f0_generate_report.py" "$@"
