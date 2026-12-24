#!/usr/bin/env bash
# Lance le panel sous Linux ou macOS. Option : --simulation
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

SERVICE="assettoserver-manager"
if [ "${1:-}" != "--simulation" ] && [ -f "/etc/systemd/system/$SERVICE.service" ]; then
  # Installé en service système : le lancer une seconde fois occuperait le même port.
  if ! systemctl is-active --quiet "$SERVICE"; then
    systemctl start "$SERVICE"
  fi
  echo "Le panel tourne en service système. État : systemctl status $SERVICE"
  exit 0
fi

if [ ! -x .venv/bin/python ]; then
  echo "Installez d'abord le panel : bash scripts/install.sh (ou install_macos.sh)" >&2
  exit 1
fi
if [ "${1:-}" = "--simulation" ]; then
  export ASM_SIMULATION=1
  .venv/bin/python -m app set-password --if-missing
fi
exec .venv/bin/python -m app
