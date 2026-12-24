#!/usr/bin/env bash
# Installe, met à jour ou désinstalle AssettoServer Manager sous Linux.
# En root : compte dédié ou root, au choix. Avec un compte ordinaire : dans ce compte.
# Utilisation : bash scripts/install.sh [options], voir --help
set -euo pipefail
umask 022
# shellcheck source=scripts/lib/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
# shellcheck source=scripts/lib/linux.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/linux.sh"

SERVICE_NAME="assettoserver-manager"
SYSTEM_UNIT="/etc/systemd/system/$SERVICE_NAME.service"
DEDICATED_DIR="/opt/assettoserver-manager"
ARGUMENTS=("$@")
ACTION=""
ACCOUNT=""
SERVICE=""
NETWORK=""
MISSING=()

usage() {
  echo "Utilisation : bash scripts/install.sh [options]"
  echo "Sans option, le script pose les questions nécessaires."
  echo
  echo "  --install          installer le panel"
  echo "  --update           mettre à jour le panel, sans toucher aux données"
  echo "  --uninstall        désinstaller le panel (voir scripts/uninstall.sh)"
  echo "  --account NOM      compte dédié, créé si besoin (en root)"
  echo "  --root             faire tourner le panel en root (en root, déconseillé)"
  echo "  --service          démarrage automatique avec systemd"
  echo "  --no-service       pas de démarrage automatique"
  echo "  --network ADRESSE  accès direct depuis le réseau, par cette IP ou ce nom"
  echo "  --yes              ne rien demander"
  echo "  -h,                --help  afficher cette aide"
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --account | --network)
      [ "$#" -ge 2 ] || die "$1 attend une valeur."
      if [ "$1" = "--account" ]; then ACCOUNT="$2"; else NETWORK="$2"; fi
      shift
      ;;
    --install | --update | --uninstall) ACTION="${1#--}" ;;
    --root) ACCOUNT="root" ;;
    --service) SERVICE=1 ;;
    --no-service) SERVICE=0 ;;
    --yes) YES=1 ;;
    -h | --help)
      usage
      exit 0
      ;;
    *) die "option inconnue : $1 (voir --help)" ;;
  esac
  shift
done

valid_account() {
  [[ "$1" =~ ^[a-z_][a-z0-9_-]{0,30}$ ]]
}

is_installed() {
  [ -f "$SYSTEM_UNIT" ] || [ -x "$DEDICATED_DIR/.venv/bin/python" ] || [ -x "$ROOT/.venv/bin/python" ]
}

# Première question : installer, mettre à jour ou désinstaller.
choose_action() {
  local answer default=1
  if [ -z "$ACTION" ] && interactive; then
    if is_installed; then default=2; fi
    echo "Que voulez-vous faire ?"
    echo "  1) Installer le panel"
    echo "  2) Mettre à jour le panel : données, serveurs et réglages sont conservés"
    echo "  3) Désinstaller le panel"
    while [ -z "$ACTION" ]; do
      read -r -p "Votre choix [$default] : " answer
      case "${answer:-$default}" in
        1) ACTION="install" ;;
        2) ACTION="update" ;;
        3) ACTION="uninstall" ;;
        *) echo "Répondez 1, 2 ou 3." ;;
      esac
    done
  fi
  if [ "$ACTION" = "update" ] || [ "$ACTION" = "uninstall" ]; then
    is_installed || die "le panel n'est pas installé sur cette machine."
  fi
}

# Récupère la dernière version du dépôt, puis relance ce script s'il a changé.
update_sources() {
  local before after
  [ -z "${ASM_SOURCES_UPDATED:-}" ] || return 0
  if [ ! -e "$ROOT/.git" ] || ! command -v git >/dev/null 2>&1; then
    echo "Ce dossier ne vient pas de git clone : la version présente ici est utilisée."
    return 0
  fi
  before="$(git -c safe.directory="$ROOT" -C "$ROOT" rev-parse HEAD)"
  git -c safe.directory="$ROOT" -C "$ROOT" pull --ff-only ||
    die "récupération impossible. Vérifiez la connexion et : git -C $ROOT status"
  after="$(git -c safe.directory="$ROOT" -C "$ROOT" rev-parse HEAD)"
  if [ "$before" = "$after" ]; then
    echo "Le dépôt est déjà à jour."
    return 0
  fi
  export ASM_SOURCES_UPDATED=1
  exec bash "$ROOT/scripts/install.sh" "${ARGUMENTS[@]}" --update
}

# Une mise à jour garde le compte et le service déjà en place.
keep_installation() {
  if [ -f "$SYSTEM_UNIT" ]; then
    ACCOUNT="$(sed -n 's/^User=//p' "$SYSTEM_UNIT")"
    SERVICE="${SERVICE:-1}"
  elif [ -x "$DEDICATED_DIR/.venv/bin/python" ]; then
    ACCOUNT="$(stat -c %U "$DEDICATED_DIR/data")"
    SERVICE="${SERVICE:-0}"
  else
    ACCOUNT="root"
    SERVICE="${SERVICE:-0}"
  fi
}

choose_account() {
  local current="" answer default=1
  if [ -f "$SYSTEM_UNIT" ]; then
    current="$(sed -n 's/^User=//p' "$SYSTEM_UNIT")"
  fi
  if [ -z "$ACCOUNT" ] && ! interactive; then
    [ -n "$current" ] || die "précisez --account NOM ou --root."
    ACCOUNT="$current"
  fi
  if [ -z "$ACCOUNT" ]; then
    if [ "$current" = "root" ]; then default=2; fi
    echo "Avec quel compte faire tourner le panel ?"
    echo "  1) Un compte dédié (recommandé) : le panel et les serveurs n'ont pas accès au reste du système"
    echo "  2) root : plus simple, mais une faille du panel ou d'un serveur donnerait accès à toute la machine"
    while [ -z "$ACCOUNT" ]; do
      read -r -p "Votre choix [$default] : " answer
      case "${answer:-$default}" in
        1)
          default="$current"
          if [ -z "$default" ] || [ "$default" = "root" ]; then default="asm"; fi
          while true; do
            read -r -p "Nom du compte [$default] : " answer
            ACCOUNT="${answer:-$default}"
            if valid_account "$ACCOUNT"; then break; fi
            echo "Utilisez des minuscules, des chiffres, - ou _ (31 caractères au plus)."
          done
          ;;
        2) ACCOUNT="root" ;;
        *) echo "Répondez 1 ou 2." ;;
      esac
    done
  fi
  valid_account "$ACCOUNT" || die "nom de compte invalide : $ACCOUNT"
  if [ -n "$current" ] && [ "$current" != "$ACCOUNT" ]; then
    echo "Attention : le panel tournait avec le compte $current. Ses données ne sont pas déplacées."
    confirm "Continuer avec le compte $ACCOUNT ?" || die "installation annulée."
  fi
}

# Nom affiché, paquet, puis commande qui réussit si la dépendance est présente.
check_dependency() {
  local label="$1" package="$2"
  shift 2
  if "$@" >/dev/null 2>&1; then
    echo "  $label : présent"
  else
    echo "  $label : absent, à installer"
    MISSING+=("$package")
  fi
}

# Vérifie chaque dépendance, puis installe celles qui manquent.
prepare_system() {
  local cxx="libstdc++6" accounts="passwd"
  case "$(package_manager || true)" in
    dnf) cxx="libstdc++" accounts="shadow-utils" ;;
    pacman) cxx="gcc-libs" accounts="shadow" ;;
  esac
  echo "Vérification des dépendances :"
  check_dependency "tar" tar command -v tar
  check_dependency "git" git command -v git
  check_dependency "certificats HTTPS" ca-certificates has_certificates
  check_dependency "OpenSSL" openssl has_library libssl.so
  check_dependency "bibliothèque C++" "$cxx" has_library libstdc++.so.6
  if [ -n "$ACCOUNT" ] && [ "$ACCOUNT" != "root" ]; then
    check_dependency "runuser" util-linux command -v runuser
    check_dependency "useradd" "$accounts" command -v useradd
  fi
  if [ "${#MISSING[@]}" -gt 0 ]; then
    echo "Installation : ${MISSING[*]}"
    install_packages "${MISSING[@]}"
  fi

  if has_python >/dev/null 2>&1; then
    echo "  Python 3.11 ou plus, avec venv : présent"
  else
    echo "  Python 3.11 ou plus, avec venv : absent, installation"
    install_python
  fi
  has_python >/dev/null 2>&1 || die "Python 3.11 ou plus, avec le module venv, reste introuvable."
  PYTHON="$(find_python)"
}

create_account() {
  local shell
  if id "$ACCOUNT" >/dev/null 2>&1; then
    [ "$(id -u "$ACCOUNT")" -ne 0 ] || die "$ACCOUNT est un compte administrateur."
    echo "Compte $ACCOUNT : déjà présent, réutilisé."
  else
    shell="$(command -v nologin || echo /usr/sbin/nologin)"
    useradd --system --user-group --create-home --shell "$shell" "$ACCOUNT"
    echo "Compte $ACCOUNT créé, sans mot de passe ni connexion possible."
  fi
}

# Copie le programme hors de /root, que le compte dédié ne peut pas lire.
copy_program() {
  [ "$ROOT" != "$PANEL_DIR" ] || return 0
  if [ -d "$PANEL_DIR" ] && [ ! -f "$PANEL_DIR/app/__main__.py" ] &&
    [ -n "$(ls -A "$PANEL_DIR")" ]; then
    die "$PANEL_DIR existe déjà et contient autre chose que le panel."
  fi
  if [ -f "$PANEL_DIR/VERSION" ] && [ "$(cat "$PANEL_DIR/VERSION")" != "$(cat "$ROOT/VERSION")" ] &&
    [ "$(sort -V "$PANEL_DIR/VERSION" "$ROOT/VERSION" | tail -n 1)" = "$(cat "$PANEL_DIR/VERSION")" ]; then
    # Le panel a été mis à jour depuis sa page : ce dossier est plus ancien.
    echo "Version $(cat "$PANEL_DIR/VERSION") conservée, plus récente que celle de ce dossier."
    return 0
  fi
  mkdir -p "$PANEL_DIR"
  # Les fichiers retirés du projet ne doivent pas rester.
  rm -rf "${PANEL_DIR:?}/app"
  tar -C "$ROOT" --exclude=./.git --exclude=./.venv --exclude=./.env --exclude=./.update --exclude=./data -cf - . |
    tar -C "$PANEL_DIR" --no-same-owner -xf -
  if [ -f "$ROOT/.env" ] && [ ! -f "$PANEL_DIR/.env" ]; then
    cp "$ROOT/.env" "$PANEL_DIR/.env"
  fi
  chmod go+rx "$PANEL_DIR"
  chmod -R go+rX "$PANEL_DIR/app" "$PANEL_DIR/scripts"
  echo "Programme copié dans $PANEL_DIR."
}

# Crée .env au premier passage. Un fichier existant n'est jamais modifié.
configure_access() {
  local answer address
  if [ -f "$PANEL_DIR/.env" ]; then
    echo "Réglages existants conservés : $PANEL_DIR/.env"
    if [ -n "$NETWORK" ]; then echo "Option --network ignorée : modifiez ce fichier."; fi
    return 0
  fi
  if [ -z "$NETWORK" ] && interactive; then
    address="$(server_address)"
    echo "Comment ouvrir le panel ?"
    echo "  1) Depuis cette machine ou par tunnel SSH (recommandé, rien n'est exposé)"
    echo "  2) Directement par le réseau, en HTTP : le mot de passe circule en clair"
    while true; do
      read -r -p "Votre choix [1] : " answer
      case "${answer:-1}" in
        1) return 0 ;;
        2) break ;;
        *) echo "Répondez 1 ou 2." ;;
      esac
    done
    while ! valid_host "$NETWORK"; do
      read -r -p "Adresse IP ou nom à taper dans le navigateur [$address] : " NETWORK
      NETWORK="${NETWORK:-$address}"
    done
  fi
  [ -n "$NETWORK" ] || return 0
  valid_host "$NETWORK" || die "adresse invalide : $NETWORK (sans http:// ni port)"
  printf 'ASM_HOST=0.0.0.0\nASM_ALLOWED_HOSTS=127.0.0.1,localhost,%s\n' "$NETWORK" \
    >"$PANEL_DIR/.env"
}

# Attend que le panel réponde sur son port.
wait_for_panel() {
  local attempt
  for attempt in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if as_panel .venv/bin/python -c 'import socket
from app.core.config import load_settings
s = load_settings()
host = "127.0.0.1" if s.host == "0.0.0.0" else s.host
socket.create_connection((host, s.port), 2).close()' 2>/dev/null; then
      return 0
    fi
    [ "$attempt" -eq 15 ] || sleep 1
  done
  return 1
}

setup_system_service() {
  local unit
  render_template "$ROOT/packaging/systemd/$SERVICE_NAME-system.service" "$SYSTEM_UNIT" "$ACCOUNT"
  # Une unité séparée remplace le programme quand le panel le demande.
  for unit in "$SERVICE_NAME-update.service" "$SERVICE_NAME-update.path"; do
    render_template "$ROOT/packaging/systemd/$unit" "/etc/systemd/system/$unit"
  done
  systemctl daemon-reload
  systemctl enable --quiet --now "$SERVICE_NAME-update.path"
  systemctl enable --quiet "$SERVICE_NAME.service"
  systemctl restart "$SERVICE_NAME.service"
  if ! wait_for_panel || ! systemctl is-active --quiet "$SERVICE_NAME.service"; then
    die "le panel ne répond pas. Consultez : journalctl -u $SERVICE_NAME -n 50"
  fi
  echo "Service actif, et relancé à chaque démarrage de la machine."
}

setup_user_service() {
  local units
  if ! command -v systemctl >/dev/null 2>&1 || ! systemctl --user show-environment >/dev/null 2>&1; then
    die "systemd utilisateur est indisponible. Lancez le panel avec : bash scripts/start.sh"
  fi
  units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  mkdir -p "$units"
  render_template "$ROOT/packaging/systemd/$SERVICE_NAME.service" "$units/$SERVICE_NAME.service"
  systemctl --user daemon-reload
  systemctl --user enable --quiet "$SERVICE_NAME.service"
  systemctl --user restart "$SERVICE_NAME.service"
  echo "Service activé. Pour le garder actif sans session ouverte :"
  echo "  sudo loginctl enable-linger $(id -un)"
}

show_access() {
  local host port address
  host="$(as_panel .venv/bin/python -c 'from app.core.config import load_settings; print(load_settings().host)')"
  port="$(as_panel .venv/bin/python -c 'from app.core.config import load_settings; print(load_settings().port)')"
  address="$(server_address)"
  echo
  if [ "$host" = "127.0.0.1" ] || [ "$host" = "localhost" ]; then
    echo "Panel : http://127.0.0.1:$port (sur cette machine)"
    echo "Depuis un autre ordinateur, ouvrez-y d'abord ce tunnel, puis la même adresse :"
    echo "  ssh -L $port:127.0.0.1:$port $(id -un)@${address:-ADRESSE_DU_SERVEUR}"
  else
    echo "Panel : http://${NETWORK:-${address:-ADRESSE_DU_SERVEUR}}:$port"
    echo "Ouvrez le port TCP $port dans le pare-feu, si possible pour votre seule adresse."
    echo "Pour un accès par Internet, préférez un proxy HTTPS : docs/security.md"
  fi
  echo
  as_panel .venv/bin/python -m app setup-code
}

# Un port de jeu fermé empêche les joueurs d'entrer : « handshake failed ».
offer_ports() {
  if ! { command -v ufw >/dev/null 2>&1 && ufw status | grep "^Status: active" >/dev/null; } &&
    ! { command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; }; then
    return 0
  fi
  if interactive && confirm "Ouvrir dans le pare-feu les ports de jeu des serveurs enregistrés ?"; then
    bash "$ROOT/scripts/open_ports.sh" || true
  else
    echo "Après avoir créé un serveur, ouvrez ses ports avec : bash scripts/open_ports.sh"
  fi
}

[ "$(uname -s)" = "Linux" ] || die "ce script est réservé à Linux."

choose_action
if [ "$ACTION" = "uninstall" ]; then
  if [ "$YES" -eq 1 ]; then exec bash "$ROOT/scripts/uninstall.sh" --yes; fi
  exec bash "$ROOT/scripts/uninstall.sh"
fi
if [ "$ACTION" = "update" ]; then update_sources; fi

if [ "$(id -u)" -ne 0 ]; then
  [ -z "$ACCOUNT" ] || die "--account et --root demandent les droits root (sudo bash scripts/install.sh)."
  prepare_system
  configure_access
  install_panel "$PYTHON"
  if [ "$ACTION" = "update" ] && [ -z "$SERVICE" ] &&
    [ -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$SERVICE_NAME.service" ]; then
    SERVICE=1
  fi
  if [ "${SERVICE:-0}" -eq 1 ]; then
    setup_user_service
  else
    echo "Installation terminée. Lancez le panel avec : bash scripts/start.sh"
  fi
  show_access
  exit 0
fi

if [ "$ACTION" = "update" ]; then keep_installation; fi
choose_account
if [ "$ACCOUNT" != "root" ]; then
  PANEL_DIR="$DEDICATED_DIR"
  as_panel() {
    runuser -u "$ACCOUNT" -- env HOME="$(getent passwd "$ACCOUNT" | cut -d: -f6)" "$@"
  }
fi

prepare_system
if [ "$ACCOUNT" != "root" ]; then
  create_account
  copy_program
fi
configure_access
install_panel "$PYTHON"
if [ "$ACCOUNT" != "root" ]; then
  # Seules les données appartiennent au compte : il ne peut pas modifier le programme.
  chown -R "$ACCOUNT:$(id -gn "$ACCOUNT")" data
  if [ -f .env ]; then
    chown "root:$(id -gn "$ACCOUNT")" .env
    chmod 640 .env
  fi
  as_panel .venv/bin/python -m app --help >/dev/null ||
    die "le compte $ACCOUNT ne peut pas lancer le panel."
fi

if [ -z "$SERVICE" ]; then
  SERVICE=0
  if has_systemd && confirm "Démarrer le panel maintenant et à chaque démarrage de la machine ?"; then
    SERVICE=1
  fi
fi
if [ "$SERVICE" -eq 1 ]; then
  has_systemd || die "systemd n'est pas actif sur cette machine. Relancez avec --no-service."
  setup_system_service
  echo "Commandes utiles :"
  echo "  systemctl status $SERVICE_NAME"
  echo "  systemctl restart $SERVICE_NAME"
  echo "  journalctl -u $SERVICE_NAME -f"
else
  echo "Installation terminée. Lancez le panel avec :"
  if [ "$ACCOUNT" = "root" ]; then
    echo "  bash scripts/start.sh"
  else
    echo "  runuser -u $ACCOUNT -- bash $PANEL_DIR/scripts/start.sh"
  fi
fi
show_access
offer_ports
