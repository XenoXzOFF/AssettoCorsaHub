#!/usr/bin/env bash
# Désinstalle AssettoServer Manager sous Linux ou macOS.
# Utilisation : bash scripts/uninstall.sh [options], voir --help
set -euo pipefail
# shellcheck source=scripts/lib/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

SERVICE_NAME="assettoserver-manager"
SYSTEM_DIR="/etc/systemd/system"
DEDICATED_DIR="/opt/assettoserver-manager"
DATA=""
DELETE_ACCOUNT=0
YES=0
ACCOUNT=""

usage() {
  echo "Utilisation : bash scripts/uninstall.sh [options]"
  echo "Sans option, le script demande quoi faire des données."
  echo
  echo "  --keep-data        garder serveurs, sauvegardes et réglages"
  echo "  --delete-data      tout supprimer, sans retour possible"
  echo "  --delete-account   supprimer aussi le compte dédié et son dossier personnel"
  echo "  --yes              ne rien demander ; les données sont gardées par défaut"
  echo "  -h, --help  afficher cette aide"
}

# Arrête les serveurs de jeu placés dans le dossier de données du panel.
stop_servers() {
  local link target count=0
  for link in /proc/[0-9]*/exe; do
    target="$(readlink "$link" 2>/dev/null || true)"
    case "$target" in
      "$PANEL_DIR"/data/*/AssettoServer*)
        link="${link#/proc/}"
        kill "${link%/exe}" 2>/dev/null || true
        count=$((count + 1))
        ;;
    esac
  done
  if [ "$count" -gt 0 ]; then
    echo "Serveurs de jeu arrêtés : $count"
    sleep 5
  fi
}

remove_system_units() {
  local unit
  for unit in "$SERVICE_NAME-update.path" "$SERVICE_NAME-update.service" "$SERVICE_NAME.service"; do
    if [ -f "$SYSTEM_DIR/$unit" ]; then
      systemctl disable --now --quiet "$unit" 2>/dev/null || systemctl stop "$unit" 2>/dev/null || true
      rm -f "$SYSTEM_DIR/$unit"
      echo "Service retiré : $unit"
    fi
  done
  if command -v systemctl >/dev/null 2>&1; then systemctl daemon-reload 2>/dev/null || true; fi
}

remove_user_services() {
  local unit="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$SERVICE_NAME.service"
  local agent="$HOME/Library/LaunchAgents/$SERVICE_NAME.plist"
  if [ -f "$unit" ]; then
    systemctl --user disable --now --quiet "$SERVICE_NAME.service" 2>/dev/null || true
    rm -f "$unit"
    systemctl --user daemon-reload 2>/dev/null || true
    echo "Service utilisateur retiré."
  fi
  if [ -f "$agent" ]; then
    launchctl unload "$agent" 2>/dev/null || true
    rm -f "$agent"
    echo "Lancement automatique macOS retiré."
  fi
}

choose_data() {
  local answer
  [ -z "$DATA" ] || return 0
  DATA="keep"
  if [ "$YES" -eq 1 ] || [ ! -t 0 ]; then return 0; fi
  echo "Que faire des serveurs, des sauvegardes et des réglages ($PANEL_DIR/data) ?"
  echo "  1) Les garder"
  echo "  2) Les supprimer définitivement"
  while true; do
    read -r -p "Votre choix [1] : " answer
    case "${answer:-1}" in
      1) return 0 ;;
      2)
        read -r -p "Écrivez SUPPRIMER pour confirmer : " answer
        [ "$answer" = "SUPPRIMER" ] || die "désinstallation annulée, rien n'a été modifié."
        DATA="delete"
        return 0
        ;;
      *) echo "Répondez 1 ou 2." ;;
    esac
  done
}

remove_program() {
  local item
  if [ "$PANEL_DIR" = "$DEDICATED_DIR" ]; then
    # Copie créée par install.sh : tout son contenu vient du panel.
    for item in "$PANEL_DIR"/* "$PANEL_DIR"/.[!.]*; do
      case "${item##*/}" in
        data | .env) ;;
        *) rm -rf "$item" ;;
      esac
    done
  else
    rm -rf "${PANEL_DIR:?}/.venv" "${PANEL_DIR:?}/.update"
  fi
  if [ "$DATA" = "delete" ]; then
    rm -rf "${PANEL_DIR:?}/data"
    rm -f "${PANEL_DIR:?}/.env"
    if [ "$PANEL_DIR" = "$DEDICATED_DIR" ]; then rmdir "$PANEL_DIR" 2>/dev/null || true; fi
  fi
}

remove_account() {
  local answer=""
  if [ -z "$ACCOUNT" ] || [ "$ACCOUNT" = "root" ] || [ "$DATA" != "delete" ]; then return 0; fi
  id "$ACCOUNT" >/dev/null 2>&1 || return 0
  if [ "$DELETE_ACCOUNT" -eq 0 ] && [ "$YES" -eq 0 ] && [ -t 0 ]; then
    read -r -p "Supprimer aussi le compte $ACCOUNT et son dossier personnel ? [o/N] " answer
    case "$answer" in [oOyY]*) DELETE_ACCOUNT=1 ;; esac
  fi
  if [ "$DELETE_ACCOUNT" -eq 1 ]; then
    userdel -r "$ACCOUNT" 2>/dev/null || true
    if id "$ACCOUNT" >/dev/null 2>&1; then
      echo "Le compte $ACCOUNT est encore utilisé : supprimez-le plus tard avec userdel -r $ACCOUNT"
    else
      echo "Compte $ACCOUNT supprimé."
    fi
  else
    echo "Compte $ACCOUNT conservé."
  fi
}

main() {
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --keep-data) DATA="keep" ;;
      --delete-data) DATA="delete" ;;
      --delete-account) DELETE_ACCOUNT=1 ;;
      --yes) YES=1 ;;
      -h | --help)
        usage
        exit 0
        ;;
      *) die "option inconnue : $1 (voir --help)" ;;
    esac
    shift
  done

  if [ -f "$SYSTEM_DIR/$SERVICE_NAME.service" ]; then
    [ "$(id -u)" -eq 0 ] || die "le panel est un service système : relancez avec sudo."
    PANEL_DIR="$(sed -n 's/^WorkingDirectory=//p' "$SYSTEM_DIR/$SERVICE_NAME.service")"
    ACCOUNT="$(sed -n 's/^User=//p' "$SYSTEM_DIR/$SERVICE_NAME.service")"
  elif [ -d "$DEDICATED_DIR/.venv" ] && [ "$(id -u)" -eq 0 ]; then
    PANEL_DIR="$DEDICATED_DIR"
    ACCOUNT="$(stat -c %U "$DEDICATED_DIR/data")"
  fi
  # Dernière sécurité avant toute suppression.
  if [ ! -f "$PANEL_DIR/app/__main__.py" ] || [ ! -f "$PANEL_DIR/VERSION" ]; then
    die "aucun panel dans $PANEL_DIR."
  fi
  echo "Panel trouvé dans $PANEL_DIR"
  choose_data

  cd /
  remove_system_units
  remove_user_services
  if [ -d /proc ]; then stop_servers; fi
  remove_program
  remove_account

  echo "Le panel est désinstallé."
  if [ "$DATA" = "keep" ]; then echo "Vos données restent dans $PANEL_DIR/data"; fi
  if [ "$PANEL_DIR" = "$ROOT" ] && [ "$PANEL_DIR" != "$DEDICATED_DIR" ]; then
    echo "Le dossier du projet reste en place. Supprimez-le vous-même s'il ne sert plus : $ROOT"
  fi
  echo "Les serveurs placés hors du dossier de données n'ont été ni arrêtés ni supprimés."
}

main "$@"
