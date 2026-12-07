#!/usr/bin/env bash
# Set up the cococ development environment on Arch Linux (WSL), without sudo.
#
#   core     : Python >= 3.11 standard library only (always works)
#   --z3     : Python venv with z3-solver + lxml -> SMT cross-check (`cococ check --z3`)
#              and fast Akoma Ntoso validation (xmllint is used if lxml is absent)
#   --lean   : elan + Lean 4 stable          -> certificate checking (`make lean`)
#
# Usage:  bash setup.sh [--z3] [--lean]
set -euo pipefail

VENV="${COCOC_VENV:-$HOME/.venvs/cococ}"

want_z3=0; want_lean=0
for a in "$@"; do
  case "$a" in
    --z3) want_z3=1 ;;
    --lean) want_lean=1 ;;
    --all) want_z3=1; want_lean=1 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done

python3 - <<'EOF'
import sys
assert sys.version_info >= (3, 11), "cococ needs Python >= 3.11"
print("python", sys.version.split()[0], "ok")
EOF

if [ "$want_z3" = 1 ]; then
  if [ ! -x "$VENV/bin/python" ]; then
    python3 -m venv "$VENV"
  fi
  "$VENV/bin/python" -m pip install --quiet --upgrade pip
  "$VENV/bin/python" -m pip install --quiet z3-solver lxml
  "$VENV/bin/python" -c 'import z3; print("z3", z3.get_version_string(), "ok")'
  "$VENV/bin/python" -c 'import lxml.etree; print("lxml ok (Akoma Ntoso validation)")'
  echo "venv: $VENV   (make PY=$VENV/bin/python ...)"
fi

if [ "$want_lean" = 1 ]; then
  if ! command -v "$HOME/.elan/bin/lean" >/dev/null 2>&1; then
    curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh \
      | sh -s -- -y --no-modify-path --default-toolchain leanprover/lean4:stable
  fi
  "$HOME/.elan/bin/lean" --version
fi
