#!/usr/bin/env bash
# Lance le panel sous Linux ou macOS. Option : --simulation
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ ! -x .venv/bin/python ]; then
  echo "Installez d'abord le panel : bash scripts/install.sh (ou install_macos.sh)" >&2
  exit 1
fi
if [ "${1:-}" = "--simulation" ]; then
  export ASM_SIMULATION=1
  .venv/bin/python -m app set-password --if-missing
fi
exec .venv/bin/python -m app
