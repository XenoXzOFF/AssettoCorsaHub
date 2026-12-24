#!/usr/bin/env bash
# Installe AssettoServer Manager sous macOS, sans droits administrateur.
# Utilisation : bash scripts/install_macos.sh [--service]
set -euo pipefail
# shellcheck source=scripts/lib/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

SERVICE=0
for argument in "$@"; do
  case "$argument" in
    --service) SERVICE=1 ;;
    -h | --help)
      echo "Utilisation : bash scripts/install_macos.sh [--service]"
      echo "  --service  démarre le panel avec votre session (launchd)"
      exit 0
      ;;
    *) die "option inconnue : $argument" ;;
  esac
done

[ "$(uname -s)" = "Darwin" ] || die "ce script est réservé à macOS."
refuse_root
if ! PYTHON="$(find_python)"; then
  command -v brew >/dev/null 2>&1 ||
    die "Python 3.11 ou plus est introuvable. Installez Homebrew (https://brew.sh), puis relancez."
  echo "Python 3.11 ou plus : absent, installation avec Homebrew"
  brew install python
  PYTHON="$(find_python)" || die "Python 3.11 ou plus reste introuvable."
fi

install_panel "$PYTHON"
echo "Rappel : AssettoServer n'existe pas pour macOS. Utilisez le mode simulation sur ce Mac."

if [ "$SERVICE" -eq 1 ]; then
  AGENTS="$HOME/Library/LaunchAgents"
  AGENT="$AGENTS/assettoserver-manager.plist"
  mkdir -p "$AGENTS"
  launchctl unload "$AGENT" 2>/dev/null || true
  render_template "$ROOT/packaging/launchd/assettoserver-manager.plist" "$AGENT"
  launchctl load "$AGENT"
  .venv/bin/python -m app setup-code
  echo "Le panel démarrera avec votre session."
else
  echo "Installation terminée. Lancez le panel avec : bash scripts/start.sh"
fi
