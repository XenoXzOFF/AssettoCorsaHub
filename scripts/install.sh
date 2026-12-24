#!/usr/bin/env bash
# Installe AssettoServer Manager sous Linux, sans droits administrateur.
# Utilisation : bash scripts/install.sh [--service]
set -euo pipefail
# shellcheck source=scripts/lib/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

SERVICE=0
for argument in "$@"; do
  case "$argument" in
    --service) SERVICE=1 ;;
    -h | --help)
      echo "Utilisation : bash scripts/install.sh [--service]"
      echo "  --service  démarre le panel avec votre session (systemd utilisateur)"
      exit 0
      ;;
    *) die "option inconnue : $argument" ;;
  esac
done

[ "$(uname -s)" = "Linux" ] || die "ce script est réservé à Linux."
refuse_root

if ! PYTHON="$(find_python)"; then
  echo "Python 3.11 ou plus est introuvable. Installez-le puis relancez ce script :" >&2
  if command -v apt >/dev/null 2>&1; then
    echo "  sudo apt install python3 python3-venv" >&2
  elif command -v dnf >/dev/null 2>&1; then
    echo "  sudo dnf install python3" >&2
  elif command -v pacman >/dev/null 2>&1; then
    echo "  sudo pacman -S python" >&2
  fi
  exit 1
fi

install_panel "$PYTHON"
create_password

if [ "$SERVICE" -eq 1 ]; then
  if ! command -v systemctl >/dev/null 2>&1 || ! systemctl --user show-environment >/dev/null 2>&1; then
    die "systemd utilisateur est indisponible. Lancez le panel avec : bash scripts/start.sh"
  fi
  UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  mkdir -p "$UNITS"
  render_template "$ROOT/packaging/systemd/assettoserver-manager.service" \
    "$UNITS/assettoserver-manager.service"
  systemctl --user daemon-reload
  systemctl --user enable --now assettoserver-manager.service
  echo "Service activé. Pour le garder actif sans session ouverte :"
  echo "  sudo loginctl enable-linger $(id -un)"
else
  echo "Installation terminée. Lancez le panel avec : bash scripts/start.sh"
fi
