#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python not found: $PYTHON_BIN. Set PYTHON_BIN to your Python executable." >&2
  exit 127
fi
# Explicit --config paths are resolved relative to the caller's current directory.
# The Python entry point supplies its adjacent config.example.json by default.
exec "$PYTHON_BIN" "$SCRIPT_DIR/run.py" "$@"
