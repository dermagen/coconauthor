#!/usr/bin/env bash
# Run a command from the repository root with the cococ venv's python (if present)
# and Lean on PATH (see setup.sh).
# Usage:
#   bash dev.sh cococ check examples/acme.coco
#   bash dev.sh make all
# From Windows, inside the repository folder:  wsl -- bash dev.sh make all
cd "$(dirname "$0")"
export PATH="$HOME/.elan/bin:$PATH"
if [ -x "$HOME/.venvs/cococ/bin/python" ]; then
  export PY="$HOME/.venvs/cococ/bin/python"
else
  export PY=python3
fi
if [ "$1" = cococ ]; then
  shift
  exec "$PY" -m cococ "$@" 2>&1
fi
exec "$@" 2>&1
