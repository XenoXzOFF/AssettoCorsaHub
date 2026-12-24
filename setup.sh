#!/usr/bin/env bash
# =============================================================================
# 1. HEADER ET MÉTADONNÉES
# =============================================================================
# setup.sh - Installation et administration d'un panel web Assetto Corsa.
#
# Cibles   : Ubuntu Server >= 22.04, Debian >= 11, x86_64, systemd, Bash >= 4.4
# Licence  : à définir par le propriétaire du dépôt
#
# Principes :
#   - Le dossier du serveur Assetto Corsa est une ressource externe : ce script
#     ne le modifie jamais (ni contenu, ni propriétaire, ni permissions).
#   - Chaque version est construite dans releases/<id>, puis activée par la
#     bascule atomique du lien « current ».
#   - Une information inconnue (démarrage, endpoint de santé, migration...) est
#     détectée dans le projet, demandée, ou provoque un arrêt explicite.
#
# Codes de sortie :
#   0 succès, 5 conflit ou verrou indisponible
#   1 erreur générale       6 sauvegarde ou restauration échouée
#   2 argument invalide     7 healthcheck échoué
#   3 prérequis manquant           8 rollback effectué ou requis
#   4 permissions insuffisantes    130/143 interruption (sans rollback)
# =============================================================================
set -Eeuo pipefail
IFS=$'\n\t'

if ((BASH_VERSINFO[0] < 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] < 4))); then
  printf 'Bash 4.4 ou supérieur est requis (version détectée : %s).\n' "$BASH_VERSION" >&2
  exit 3
fi

umask 077
export LC_ALL=C.UTF-8
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

# =============================================================================
# 2. OPTIONS ET CONSTANTES
# =============================================================================
readonly SCRIPT_VERSION="1.0.1"
readonly BACKUP_FORMAT="1"
readonly LOCK_FILE="/run/lock/ac-panel-setup.lock"
readonly LOG_FILE="/var/log/ac-panel-setup.log"
readonly UNIT_MARKER="# Managed by ac-panel setup.sh"
readonly DEFAULT_NODE_MAJOR="24"
readonly RELEASES_TO_KEEP="3"
readonly BACKUP_ID_REGEX='^[0-9]{8}_[0-9]{6}(_[a-z]+)?$'
readonly EX_GENERAL=1 EX_USAGE=2 EX_PREREQ=3 EX_PERM=4 EX_CONFLICT=5
readonly EX_BACKUP=6 EX_HEALTH=7 EX_ROLLBACK=8

SCRIPT_PATH="$(readlink -f -- "${BASH_SOURCE[0]}")"
readonly SCRIPT_PATH

# Options de ligne de commande
COMMAND=""
OPT_YES=0
OPT_NON_INTERACTIVE=0
OPT_PURGE=0
OPT_FOLLOW=0
OPT_ERRORS=0
OPT_WITH_CODE=0
OPT_DATA_ONLY=0
OPT_FORCE=0
OPT_DEBUG=0
OPT_LINES=100
OPT_BACKUP=""

# État interne de l'exécution
CURRENT_STEP="initialisation"
STEP_CODE=1
WORK_DIR=""
MASK_FILE=""
LOCK_FD=""
ROLLBACK_KIND=""
PREVIOUS_RELEASE=""
NEW_RELEASE=""
INCOMPLETE_RELEASE=""
PARTIAL_BACKUP=""
SAFETY_BACKUP=""
MIGRATION_BACKUP=""
MIGRATION_UNIT=""
LAST_BACKUP=""
ADMIN_PASSWORD_KEY=""
TEMP_DIRS=()
SWAP_ROOTS=()
declare -A SWAP_PHASE=() SWAP_STAGED=() SWAP_DISPLACED=()

# Résultats de la détection du projet
PROJECT_DIR=""
PROJECT_RUNTIME=""
PROJECT_PM=""
PROJECT_PATH=""
PROJECT_NODE_DIST=""
BUILD_ARGV=()
START_ARGV=()
MIGRATE_ARGV=()

# =============================================================================
# 3. VARIABLES D'ENVIRONNEMENT
# =============================================================================
# Priorité : environnement > /etc/ac-panel/setup.conf > valeur par défaut.
# Avec sudo : sudo AC_PANEL_REPOSITORY=https://... bash setup.sh install
#
# Les commandes *_CMD sont découpées sur les espaces et exécutées SANS shell :
# guillemets, variables, tubes et redirections y sont refusés.
declare -A DEFAULTS=(
  # Utilisateur système et nom de l'unité systemd
  [AC_PANEL_USER]="acpanel"
  [AC_PANEL_SERVICE]="ac-panel"
  # Code (sous /opt ou /srv) et données (sous /var/lib ou /srv)
  [AC_PANEL_HOME]="/opt/ac-panel"
  [AC_PANEL_DATA]="/var/lib/ac-panel"
  # Source : dépôt Git OU archive de release HTTPS avec SHA-256 obligatoire
  [AC_PANEL_REPOSITORY]="https://github.com/XenoXzOFF/AssettoCorsaHub.git"
  [AC_PANEL_BRANCH]=""
  [AC_PANEL_COMMIT]=""
  [AC_PANEL_RELEASE_URL]=""
  [AC_PANEL_RELEASE_SHA256]=""
  # Projet : sous-dossier, runtime (auto|node|python), gestionnaire Node
  # (auto|npm|pnpm|yarn), version majeure de Node.js
  [AC_PANEL_APP_SUBDIR]=""
  [AC_PANEL_RUNTIME]="auto"
  [AC_PANEL_PACKAGE_MANAGER]="auto"
  [AC_PANEL_NODE_MAJOR]=""
  # Commandes (vide = détection ; « none » désactive BUILD et MIGRATE)
  [AC_PANEL_BUILD_CMD]=""
  [AC_PANEL_START_CMD]=""
  [AC_PANEL_MIGRATE_CMD]=""
  # Réseau et healthcheck (port vide = détection, puis 8080)
  [AC_PANEL_HOST]="127.0.0.1"
  [AC_PANEL_PORT]="8080"
  [AC_PANEL_HEALTH_PATH]="/api/health"
  [AC_PANEL_HEALTHCHECK_TIMEOUT]="60"
  # Fichier de variables applicatives importé à la première installation
  [AC_PANEL_APP_ENV_FILE]=""
  # Noms (séparés par des virgules) de secrets applicatifs à générer
  [AC_PANEL_SECRET_KEYS]="ADMIN_PASSWORD"
  # Sauvegardes conservées (0 = illimité), espace libre minimal, mémoire max
  [AC_PANEL_BACKUP_RETENTION]="10"
  [AC_PANEL_MIN_FREE_MB]="2048"
  [AC_PANEL_MEMORY_MAX]="1G"
  # Serveur de jeu : chemins absolus OBLIGATOIRES, jamais devinés.
  #   AC_SERVER_DIR : dossier contenant l'exécutable AssettoServer (ou acServer)
  #   AC_SERVER_CFG_DIR : dossier contenant server_cfg.ini et entry_list.ini
  #   AC_SERVER_CONTENT_DIR : dossier contenant cars et tracks
  [AC_SERVER_DIR]=""
  [AC_SERVER_CFG_DIR]=""
  [AC_SERVER_CONTENT_DIR]=""
  # Accès du panel au dossier cfg : ro (lecture seule) ou rw
  [AC_SERVER_ACCESS]="ro"
)
readonly GAME_PATH_KEYS=(AC_SERVER_DIR AC_SERVER_CFG_DIR AC_SERVER_CONTENT_DIR)
readonly SETTING_KEYS=(
  AC_PANEL_USER AC_PANEL_SERVICE AC_PANEL_HOME AC_PANEL_DATA
  AC_PANEL_REPOSITORY AC_PANEL_BRANCH AC_PANEL_COMMIT
  AC_PANEL_RELEASE_URL AC_PANEL_RELEASE_SHA256
  AC_PANEL_APP_SUBDIR AC_PANEL_RUNTIME AC_PANEL_PACKAGE_MANAGER
  AC_PANEL_NODE_MAJOR AC_PANEL_BUILD_CMD AC_PANEL_START_CMD
  AC_PANEL_MIGRATE_CMD AC_PANEL_HOST AC_PANEL_PORT AC_PANEL_HEALTH_PATH
  AC_PANEL_HEALTHCHECK_TIMEOUT AC_PANEL_APP_ENV_FILE
  AC_PANEL_SECRET_KEYS AC_PANEL_BACKUP_RETENTION AC_PANEL_MIN_FREE_MB
  AC_PANEL_MEMORY_MAX
  AC_SERVER_DIR AC_SERVER_CFG_DIR AC_SERVER_CONTENT_DIR AC_SERVER_ACCESS
)
# Emplacement de la configuration : uniquement par l'environnement, puisque
# setup.conf s'y trouve.
AC_PANEL_CONFIG="${AC_PANEL_CONFIG:-/etc/ac-panel}"

# Lit setup.conf sans l'exécuter. $1=force : remplace aussi les valeurs actives.
read_settings_file() {
  local mode="${1:-}" file="$AC_PANEL_CONFIG/setup.conf" line key value
  if [[ ! -f $file ]]; then return 0; fi
  if [[ -L $file || $(stat -c %u -- "$file") != 0 ]]; then
    die "$EX_PERM" "$file doit être un fichier régulier appartenant à root."
  fi
  while IFS= read -r line || [[ -n $line ]]; do
    if [[ ! $line =~ ^([A-Z][A-Z0-9_]*)=(.*)$ ]]; then continue; fi
    key="${BASH_REMATCH[1]}"
    value="${BASH_REMATCH[2]}"
    if [[ ! -v DEFAULTS[$key] ]]; then continue; fi
    case "$key" in
      AC_PANEL_USER | AC_PANEL_SERVICE | AC_PANEL_HOME | AC_PANEL_DATA)
        if [[ $mode != force && -v $key && ${!key} != "$value" ]]; then
          die "$EX_CONFLICT" "$key vaut déjà « $value » pour cette installation et ne peut pas être modifié."
        fi
        ;;
    esac
    if [[ $mode == force || ! -v $key ]]; then
      printf -v "$key" '%s' "$value"
    fi
  done <"$file"
}

load_settings() {
  local key
  if ! valid_root_path "$AC_PANEL_CONFIG" /etc; then
    die "$EX_USAGE" "AC_PANEL_CONFIG invalide : attendu /etc/ac-panel*, sans lien symbolique."
  fi
  read_settings_file
  for key in "${SETTING_KEYS[@]}"; do
    if [[ ! -v $key ]]; then
      printf -v "$key" '%s' "${DEFAULTS[$key]}"
    fi
  done
  validate_settings
}

save_settings() {
  local key tmp
  tmp="$(mktemp "$AC_PANEL_CONFIG/.setup.conf.XXXXXX")"
  {
    printf '# Paramètres de setup.sh (CLÉ=valeur, sans guillemets, jamais exécuté).\n'
    for key in "${SETTING_KEYS[@]}"; do
      printf '%s=%s\n' "$key" "${!key}"
    done
  } >"$tmp"
  chmod 0600 -- "$tmp"
  mv -fT -- "$tmp" "$AC_PANEL_CONFIG/setup.conf"
}

require_match() {
  local key="$1" regex="$2" help="$3"
  if [[ ! ${!key} =~ $regex ]]; then
    die "$EX_USAGE" "$key invalide : $help"
  fi
}

validate_settings() {
  local key root
  for key in "${SETTING_KEYS[@]}"; do
    if [[ ${!key} == *[$'\n\r']* ]]; then
      die "$EX_USAGE" "$key ne doit pas contenir de retour à la ligne."
    fi
  done
  require_match AC_PANEL_USER '^[a-z_][a-z0-9_-]{0,30}$' "nom d'utilisateur Linux attendu."
  if [[ $AC_PANEL_USER == root ]]; then
    die "$EX_USAGE" "AC_PANEL_USER ne peut pas être root."
  fi
  require_match AC_PANEL_SERVICE '^ac-panel[a-z0-9-]*$' "le nom doit commencer par « ac-panel »."
  if ! valid_root_path "$AC_PANEL_HOME" /opt /srv; then
    die "$EX_USAGE" "AC_PANEL_HOME invalide : attendu /opt/ac-panel* ou /srv/ac-panel*, sans lien symbolique."
  fi
  if ! valid_root_path "$AC_PANEL_DATA" /var/lib /srv; then
    die "$EX_USAGE" "AC_PANEL_DATA invalide : attendu /var/lib/ac-panel* ou /srv/ac-panel*, sans lien symbolique."
  fi
  if paths_overlap "$AC_PANEL_HOME" "$AC_PANEL_DATA"; then
    die "$EX_USAGE" "AC_PANEL_HOME et AC_PANEL_DATA doivent être distincts."
  fi
  require_match AC_PANEL_RUNTIME '^(auto|node|python)$' "auto, node ou python."
  require_match AC_PANEL_PACKAGE_MANAGER '^(auto|npm|pnpm|yarn)$' "auto, npm, pnpm ou yarn."
  require_match AC_PANEL_NODE_MAJOR '^([1-9][0-9])?$' "version majeure attendue, par exemple 24."
  require_match AC_PANEL_HOST '^[0-9A-Fa-f:.]+$' "adresse IP attendue."
  require_match AC_PANEL_PORT '^([1-9][0-9]{3,4})?$' "port entre 1024 et 65535 attendu."
  if [[ -n $AC_PANEL_PORT ]] && ((AC_PANEL_PORT < 1024 || AC_PANEL_PORT > 65535)); then
    die "$EX_USAGE" "AC_PANEL_PORT doit être compris entre 1024 et 65535 (reverse proxy pour 80/443)."
  fi
  require_match AC_PANEL_HEALTH_PATH '^(/[A-Za-z0-9._~/?=&-]*)?$' "chemin HTTP attendu, par exemple /api/status."
  require_match AC_PANEL_HEALTHCHECK_TIMEOUT '^[1-9][0-9]{0,3}$' "nombre de secondes attendu."
  require_match AC_PANEL_BACKUP_RETENTION '^(0|[1-9][0-9]{0,3})$' "nombre entier attendu."
  require_match AC_PANEL_MIN_FREE_MB '^[1-9][0-9]{0,6}$' "nombre de Mio attendu."
  require_match AC_PANEL_MEMORY_MAX '^([1-9][0-9]*[KMGT]?|infinity)$' "taille systemd attendue, par exemple 1G."
  require_match AC_PANEL_SECRET_KEYS '^([A-Z][A-Z0-9_]*(,[A-Z][A-Z0-9_]*)*)?$' "noms de variables séparés par des virgules."
  require_match AC_PANEL_BRANCH '^([A-Za-z0-9][A-Za-z0-9._/-]*)?$' "nom de branche ou de tag attendu."
  require_match AC_PANEL_COMMIT '^([0-9a-f]{40})?$' "SHA-1 complet (40 caractères) attendu."
  require_match AC_PANEL_RELEASE_SHA256 '^([0-9A-Fa-f]{64})?$' "empreinte SHA-256 attendue."
  AC_PANEL_RELEASE_SHA256="${AC_PANEL_RELEASE_SHA256,,}"
  require_match AC_SERVER_ACCESS '^(ro|rw)$' "ro ou rw."
  if [[ -n $AC_PANEL_APP_SUBDIR ]]; then
    require_match AC_PANEL_APP_SUBDIR '^[A-Za-z0-9_][A-Za-z0-9._/-]*$' "chemin relatif attendu."
    if [[ "/$AC_PANEL_APP_SUBDIR/" == */../* ]]; then
      die "$EX_USAGE" "AC_PANEL_APP_SUBDIR ne doit pas contenir « .. »."
    fi
  fi
  if [[ -n $AC_PANEL_REPOSITORY ]]; then
    require_match AC_PANEL_REPOSITORY '^(https://|ssh://|git@)[A-Za-z0-9._~:/@%+-]+$' "URL https://, ssh:// ou git@ attendue."
    if [[ $AC_PANEL_REPOSITORY == https://*@* ]]; then
      die "$EX_USAGE" "AC_PANEL_REPOSITORY ne doit pas contenir d'identifiants. Utilisez une clé de déploiement SSH."
    fi
  fi
  if [[ -n $AC_PANEL_RELEASE_URL ]]; then
    require_match AC_PANEL_RELEASE_URL '^https://[^[:space:]@]+$' "URL HTTPS sans identifiants attendue."
  fi
  for key in "${GAME_PATH_KEYS[@]}"; do
    if [[ -z ${!key} ]]; then continue; fi
    if [[ ${!key} != /* || ${!key} == *[\"\\]* ]]; then
      die "$EX_USAGE" "$key doit être un chemin absolu sans guillemet ni antislash."
    fi
    printf -v "$key" '%s' "$(realpath -m -- "${!key}")"
    if [[ ${!key} == / ]]; then
      die "$EX_USAGE" "$key ne peut pas être la racine du système."
    fi
    for root in AC_PANEL_HOME AC_PANEL_DATA AC_PANEL_CONFIG; do
      if paths_overlap "${!key}" "${!root}"; then
        die "$EX_CONFLICT" "$key chevauche $root : le panel et le serveur de jeu doivent être séparés."
      fi
    done
  done
}

# =============================================================================
# 4. FONCTIONS DE LOGGING
# =============================================================================
mask_stream() {
  if [[ -n $MASK_FILE && -f $MASK_FILE ]]; then
    sed -u -E -f "$MASK_FILE"
  else
    cat
  fi
}

# Prépare les règles de masquage : motifs génériques + valeurs réelles connues.
build_mask_file() {
  local line key value escaped file="$AC_PANEL_CONFIG/environment"
  MASK_FILE="$WORK_DIR/mask.sed"
  cat >"$MASK_FILE" <<'SED'
s#(://[^/:@[:space:]]*:)[^@/[:space:]]+@#\1***@#g
s#((password|passwd|secret|token|api[_-]?key|session[_-]?key|private[_-]?key)["']?[[:space:]]*[:=][[:space:]]*["']?)[^"',;&[:space:]]+#\1***#Ig
s#((bearer|basic)[[:space:]]+)[A-Za-z0-9._~+/=-]{8,}#\1***#Ig
SED
  if [[ ! -r $file ]]; then return 0; fi
  while IFS= read -r line || [[ -n $line ]]; do
    if [[ ! $line =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then continue; fi
    key="${BASH_REMATCH[1]^^}"
    value="${BASH_REMATCH[2]}"
    if [[ ! $key =~ (SECRET|PASS|TOKEN|KEY|URL|DSN|CREDENTIAL) ]]; then continue; fi
    value="${value#[\"\']}"
    value="${value%[\"\']}"
    if ((${#value} < 6)); then continue; fi
    escaped="$(printf '%s' "$value" | sed -e 's/[][\\.*^$+?(){}|#]/\\&/g')"
    printf 's#%s#***#g\n' "$escaped" >>"$MASK_FILE"
  done <"$file"
}

log() {
  local level="$1" message stamp
  shift
  if [[ $level == DEBUG ]] && ((OPT_DEBUG == 0)); then return 0; fi
  message="$(printf '%s' "$*" | mask_stream)"
  printf -v stamp '%(%Y-%m-%d %H:%M:%S)T' -1
  printf '[%s] [%s] %s\n' "$stamp" "$level" "$message" >&2
  if ((EUID == 0)); then
    if [[ ! -L $LOG_FILE ]]; then
      printf '[%s] [%s] %s\n' "$stamp" "$level" "$message" >>"$LOG_FILE" 2>/dev/null || true
    fi
    if command -v logger >/dev/null 2>&1; then
      logger -t ac-panel-setup -- "[$level] $message" 2>/dev/null || true
    fi
  fi
}
info() { log INFO "$@"; }
warn() { log WARN "$@"; }
error() { log ERROR "$@"; }
debug() { log DEBUG "$@"; }

# Exécute une commande en journalisant sa sortie masquée ; conserve son code.
run_logged() {
  "$@" 2>&1 | mask_stream | tee -a "$LOG_FILE" >&2
}

# =============================================================================
# 5. GESTION DES ERREURS
# =============================================================================
die() {
  local code="$1"
  shift
  error "$@"
  exit "$code"
}

# $1 = libellé, $2 = code de sortie si une commande de l'étape échoue.
step() {
  CURRENT_STEP="$1"
  STEP_CODE="${2:-1}"
  info "$CURRENT_STEP"
}

handle_error() {
  local code="$1"
  if ((BASH_SUBSHELL > 0)); then exit "$code"; fi
  trap - ERR
  error "Échec pendant l'étape « $CURRENT_STEP » (code $code, fonction ${FUNCNAME[1]:-main}, ligne ${BASH_LINENO[0]:-?})."
  exit "$STEP_CODE"
}

handle_interrupt() {
  trap '' INT TERM
  warn "Interruption reçue pendant « $CURRENT_STEP »."
  exit "$1"
}

cleanup() {
  local code=$? kind dir
  trap - EXIT ERR
  trap '' INT TERM
  set +e
  if ((code != 0)) && [[ -n $ROLLBACK_KIND ]]; then
    kind="$ROLLBACK_KIND"
    ROLLBACK_KIND=""
    error "Cause de l'échec : étape « $CURRENT_STEP » (code $code)."
    case "$kind" in
      install) rollback_install ;;
      update)
        rollback_update
        code="$EX_ROLLBACK"
        ;;
      restore)
        rollback_restore
        code="$EX_ROLLBACK"
        ;;
    esac
  fi
  if [[ -n $INCOMPLETE_RELEASE && -d $INCOMPLETE_RELEASE && $(current_release) != "$INCOMPLETE_RELEASE" ]]; then safe_remove "$INCOMPLETE_RELEASE"; fi
  if [[ -n $PARTIAL_BACKUP && -d $PARTIAL_BACKUP ]]; then safe_remove "$PARTIAL_BACKUP"; fi
  for dir in "${TEMP_DIRS[@]}"; do
    if [[ -d $dir ]]; then safe_remove "$dir"; fi
  done
  if [[ $WORK_DIR == /run/ac-panel-setup.* && -d $WORK_DIR && ! -L $WORK_DIR ]]; then
    rm -rf --one-file-system -- "$WORK_DIR"
  fi
  if [[ -n $LOCK_FD ]]; then flock -u "$LOCK_FD"; fi
  exit "$code"
}

install_traps() {
  trap cleanup EXIT
  trap 'handle_error $?' ERR
  trap 'handle_interrupt 130' INT
  trap 'handle_interrupt 143' TERM
}

# =============================================================================
# 6. VERROUILLAGE
# =============================================================================
acquire_lock() {
  if [[ -L $LOCK_FILE || (-e $LOCK_FILE && $(stat -c %u -- "$LOCK_FILE") != 0) ]]; then
    die "$EX_CONFLICT" "Verrou suspect : $LOCK_FILE n'est pas un fichier appartenant à root."
  fi
  exec {LOCK_FD}>>"$LOCK_FILE"
  if ! flock -n "$LOCK_FD"; then
    LOCK_FD=""
    die "$EX_CONFLICT" "Une autre opération setup.sh est en cours. Réessayez une fois celle-ci terminée."
  fi
  check_interrupted_operation
}

# Journal d'opération : permet de repérer un arrêt brutal (SIGKILL, coupure).
operation_begin() {
  printf 'operation=%s\nbackup=%s\nprevious_release=%s\n' \
    "$1" "${2:-aucune}" "${PREVIOUS_RELEASE##*/}" >"$AC_PANEL_DATA/backups/.operation"
}

operation_end() {
  rm -f -- "$AC_PANEL_DATA/backups/.operation"
}

check_interrupted_operation() {
  local file="$AC_PANEL_DATA/backups/.operation" line
  if [[ ! -f $file ]]; then return 0; fi
  warn "Une opération précédente a été interrompue brutalement ou a exigé un rollback :"
  while IFS= read -r line; do warn "  $line"; done <"$file"
  warn "En cas d'anomalie, restaurez la sauvegarde indiquée avec « restore --backup ID »."
}

# =============================================================================
# 7. VÉRIFICATION DES PRÉREQUIS
# =============================================================================
require_root() {
  if ((EUID != 0)); then
    die "$EX_PERM" "Droits root requis. Relancez avec : sudo bash setup.sh ${COMMAND:-}"
  fi
}

# Renseigne OS_LABEL ; retourne 1 si le système n'est pas pris en charge.
OS_LABEL="inconnu"
os_supported() {
  local id="" version="" line value major minor
  if [[ ! -r /etc/os-release ]]; then return 1; fi
  while IFS= read -r line; do
    value="${line#*=}"
    value="${value//\"/}"
    case "$line" in
      ID=*) id="$value" ;;
      VERSION_ID=*) version="$value" ;;
      PRETTY_NAME=*) OS_LABEL="$value" ;;
    esac
  done </etc/os-release
  if [[ ! $version =~ ^([0-9]+)(\.([0-9]+))?$ ]]; then return 1; fi
  major="${BASH_REMATCH[1]}"
  minor="${BASH_REMATCH[3]:-0}"
  case "$id" in
    ubuntu) ((major * 100 + 10#$minor >= 2204)) ;;
    debian) ((major >= 11)) ;;
    *) return 1 ;;
  esac
}

# Affiche l'espace libre en Mio du premier parent existant.
free_mb() {
  local path="$1"
  while [[ ! -d $path ]]; do
    path="${path%/*}"
    path="${path:-/}"
  done
  df -Pm -- "$path" | awk 'NR==2 {print $4}'
}

check_system() {
  local path available
  step "Vérification du système" "$EX_PREREQ"
  if ! os_supported; then
    die "$EX_PREREQ" "Système non pris en charge ($OS_LABEL). Requis : Ubuntu >= 22.04 ou Debian >= 11."
  fi
  if [[ $(uname -m) != x86_64 ]]; then
    die "$EX_PREREQ" "Architecture non prise en charge : $(uname -m). Requis : x86_64."
  fi
  if [[ ! -d /run/systemd/system ]] || ! command -v systemctl >/dev/null 2>&1; then
    die "$EX_PREREQ" "systemd n'est pas le gestionnaire de services actif."
  fi
  for path in "$AC_PANEL_HOME" "$AC_PANEL_DATA"; do
    available="$(free_mb "$path")"
    if ((available < AC_PANEL_MIN_FREE_MB)); then
      die "$EX_PREREQ" "Espace insuffisant pour $path : $available Mio libres, $AC_PANEL_MIN_FREE_MB Mio requis."
    fi
  done
  info "Système compatible : $OS_LABEL"
}

port_listeners() {
  ss -Hltnp "sport = :$AC_PANEL_PORT" 2>/dev/null
}

port_owned_by_service() {
  local listeners pid
  listeners="$(port_listeners)" || return 1
  while IFS= read -r pid; do
    if [[ -n $pid ]] && grep -qF "/$AC_PANEL_SERVICE.service" "/proc/$pid/cgroup" 2>/dev/null; then
      return 0
    fi
  done < <(grep -oP 'pid=\K[0-9]+' <<<"$listeners" || true)
  return 1
}

check_port() {
  if [[ -n $(port_listeners) ]] && ! port_owned_by_service; then
    die "$EX_CONFLICT" "Le port $AC_PANEL_PORT est déjà utilisé par un autre programme. Définissez AC_PANEL_PORT."
  fi
}

is_interactive() {
  ((OPT_NON_INTERACTIVE == 0)) && [[ -t 0 && -t 2 ]]
}

confirm() {
  local answer
  if ((OPT_YES == 1)); then return 0; fi
  if ! is_interactive; then
    die "$EX_USAGE" "Confirmation requise (« $1 ») : ajoutez --yes en mode non interactif."
  fi
  read -r -p "$1 [o/N] " answer || return 1
  [[ $answer =~ ^([oO]|[oO][uU][iI]|[yY]|[yY][eE][sS])$ ]]
}

# Demande une valeur : $1 = variable, $2 = question, $3 = valeur proposée.
ask_setting() {
  local answer
  read -r -p "$2${3:+ [$3]} : " answer || die "$EX_USAGE" "Saisie interrompue."
  printf -v "$1" '%s' "${answer:-$3}"
  validate_settings
}

# =============================================================================
# 8. GESTION DES CHEMINS ET PERMISSIONS
# =============================================================================
paths_overlap() {
  [[ $1 == "$2" || $1 == "$2"/* || $2 == "$1"/* ]]
}

# Racine acceptée : <parent autorisé>/ac-panel*, canonique, sans lien symbolique.
valid_root_path() {
  local path="$1" parent
  shift
  if [[ -z $path || $path == *[$'\n\r']* || -L $path ]]; then return 1; fi
  for parent in "$@"; do
    if [[ $path =~ ^"$parent"/ac-panel[A-Za-z0-9._-]*$ && $(realpath -m -- "$path") == "$path" ]]; then
      return 0
    fi
  done
  return 1
}

contains_game_server() {
  [[ -n $(find "$1" -xdev -type f \( -name acServer -o -name acServer.exe -o -name AssettoServer \
    -o -name AssettoServer.exe -o -name AssettoServer.dll \) -print -quit 2>/dev/null) ]]
}

# Vérifie en lecture seule qu'un chemin correspond bien à l'élément attendu.
# $1 = clé, $2 = chemin. Motif du refus dans GAME_PATH_ERROR.
GAME_PATH_ERROR=""
check_game_path() {
  local path="$2" name
  GAME_PATH_ERROR=""
  if [[ $path != /* ]]; then
    GAME_PATH_ERROR="un chemin absolu est attendu, reçu : $(printf '%q' "$path")"
    return 1
  fi
  if [[ ! -d $path ]]; then
    GAME_PATH_ERROR="dossier introuvable : $path (faute de frappe ou disque non monté ?)"
    return 1
  fi
  case "$1" in
    AC_SERVER_DIR)
      for name in AssettoServer AssettoServer.exe AssettoServer.dll acServer acServer.exe; do
        if [[ -f $path/$name ]]; then return 0; fi
      done
      GAME_PATH_ERROR="aucun exécutable AssettoServer ou acServer directement dans $path"
      ;;
    AC_SERVER_CFG_DIR)
      if [[ -f $path/server_cfg.ini && -f $path/entry_list.ini ]]; then return 0; fi
      GAME_PATH_ERROR="server_cfg.ini et entry_list.ini doivent se trouver directement dans $path"
      ;;
    AC_SERVER_CONTENT_DIR)
      if [[ -d $path/cars && -d $path/tracks ]]; then return 0; fi
      GAME_PATH_ERROR="les dossiers cars et tracks doivent se trouver directement dans $path"
      ;;
  esac
  return 1
}

# Nettoie une saisie : séquences de touches, caractères invisibles, espaces,
# guillemets, « ~ », « / » oublié, ou fichier donné à la place de son dossier.
# Résultat : NORMALIZED_PATH.
NORMALIZED_PATH=""
normalize_game_path() {
  local value="$1" home char sequence=$'\e''[[O][0-9;]*[A-Za-z~]'
  while [[ $value =~ $sequence ]]; do value="${value/"${BASH_REMATCH[0]}"/}"; done
  value="${value//[[:cntrl:]]/}"
  for char in $'\u00a0' $'\u200b' $'\ufeff'; do value="${value//"$char"/ }"; done
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  if [[ $value =~ ^\"(.*)\"$ || $value =~ ^\'(.*)\'$ ]]; then value="${BASH_REMATCH[1]}"; fi
  if [[ $value =~ ^[~](/|$) ]]; then
    home="$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6 || true)"
    value="${home:-/root}${value:1}"
  elif [[ -n $value && $value != /* && -e /$value ]]; then
    value="/$value"
  fi
  if [[ $value == /* && -f $value ]]; then value="$(dirname -- "$value")"; fi
  NORMALIZED_PATH="$value"
}

# Exige les trois chemins du serveur de jeu : demandés en mode interactif,
# erreur bloquante sinon. Aucune valeur n'est proposée ni déduite.
require_game_paths() {
  local key value label
  step "Vérification des chemins du serveur de jeu" "$EX_PREREQ"
  for key in "${GAME_PATH_KEYS[@]}"; do
    case "$key" in
      AC_SERVER_DIR) label="Chemin exact du dossier AssettoServer (contient l'exécutable)" ;;
      AC_SERVER_CFG_DIR) label="Chemin exact du dossier cfg (contient server_cfg.ini)" ;;
      *) label="Chemin exact du dossier content (contient cars et tracks)" ;;
    esac
    normalize_game_path "${!key}"
    value="$NORMALIZED_PATH"
    while [[ -z $value ]] || ! check_game_path "$key" "$value"; do
      if [[ -n $value ]]; then error "$key refusé : $GAME_PATH_ERROR"; fi
      if ! is_interactive; then
        die "$EX_PREREQ" "$key est obligatoire et doit être valide. $label."
      fi
      # -e : édition de ligne et complétion avec Tab.
      read -e -r -p "$label : " value || die "$EX_USAGE" "Saisie interrompue."
      normalize_game_path "$value"
      value="$NORMALIZED_PATH"
    done
    printf -v "$key" '%s' "$value"
  done
  if [[ $AC_SERVER_ACCESS == ro ]] && is_interactive && confirm "Autoriser le panel à modifier les fichiers du dossier cfg ?"; then
    AC_SERVER_ACCESS=rw
  fi
  validate_settings
  for key in "${GAME_PATH_KEYS[@]}"; do info "$key = ${!key}"; done
}

# Vérifie, sous l'identité du panel, l'accès à tout le contenu d'un dossier.
# $1 = clé, $2 = ro|rw.
game_accessible() (
  local refused filter=(! -readable -o -type d ! -executable)
  if [[ $2 == rw ]]; then filter+=(-o ! -writable); fi
  # find échoue si son répertoire courant (/root par exemple) est interdit.
  cd / || exit 1
  refused="$(runuser -u "$AC_PANEL_USER" -- find "${!1}" ! -type l \( "${filter[@]}" \) -print -quit 2>/dev/null)" || exit 1
  [[ -z $refused ]]
)

print_command() {
  printf '  sudo'
  printf ' %q' "$@"
  printf '\n'
}

# Passe à $1 (affichage ou exécution) les commandes ACL strictement nécessaires :
# traversée des dossiers parents, puis accès à cfg et content.
game_acl() {
  local run="$1" key parent rights
  for key in AC_SERVER_CFG_DIR AC_SERVER_CONTENT_DIR; do
    rights=rX
    if [[ $key == AC_SERVER_CFG_DIR && $AC_SERVER_ACCESS == rw ]]; then rights=rwX; fi
    if game_accessible "$key" "$([[ $rights == rwX ]] && printf rw || printf ro)"; then continue; fi
    parent="${!key%/*}"
    while [[ -n $parent ]]; do
      if [[ $(stat -c %A -- "$parent") != *[xt] ]]; then "$run" setfacl -m "u:$AC_PANEL_USER:x" "$parent" || return 1; fi
      parent="${parent%/*}"
    done
    "$run" setfacl -R -m "u:$AC_PANEL_USER:$rights" "${!key}" || return 1
    "$run" setfacl -R -d -m "u:$AC_PANEL_USER:$rights" "${!key}" || return 1
  done
}

game_access_complete() {
  game_accessible AC_SERVER_CFG_DIR "$AC_SERVER_ACCESS" && game_accessible AC_SERVER_CONTENT_DIR ro
}

# Les permissions du jeu ne changent qu'après un accord explicite au clavier :
# --yes ne suffit pas. Sans lecture possible, le panel ne pourrait pas démarrer.
ensure_game_access() {
  step "Vérification de l'accès aux dossiers du jeu" "$EX_PREREQ"
  if game_access_complete; then return 0; fi
  warn "L'utilisateur $AC_PANEL_USER n'a pas tous les accès nécessaires. Commandes à exécuter (paquet acl) :"
  game_acl print_command >&2
  if is_interactive && confirm "Exécuter ces commandes maintenant ? Elles ajoutent des droits, sans en retirer"; then
    install_packages acl
    game_acl run_logged
    if ! game_access_complete; then die "$EX_PREREQ" "Accès toujours refusé à $AC_PANEL_USER : vérifiez les droits de ces dossiers."; fi
    info "Accès accordés à $AC_PANEL_USER."
    return 0
  fi
  if ! game_accessible AC_SERVER_CFG_DIR ro || ! game_accessible AC_SERVER_CONTENT_DIR ro; then
    die "$EX_PREREQ" "Le panel ne pourrait pas lire le serveur de jeu. Exécutez les commandes ci-dessus, puis relancez setup.sh."
  fi
  warn "Le panel restera en lecture seule sur cfg tant que ces commandes n'auront pas été exécutées."
}

has_nested_mount() {
  local target
  while IFS= read -r target; do
    if [[ $target == "$1" || $target == "$1"/* ]]; then return 0; fi
  done < <(awk '{print $5}' /proc/self/mountinfo)
  return 1
}

# Contrôle, sans rien supprimer, qu'un répertoire du panel peut être effacé.
# $2=root autorise la racine elle-même.
can_remove() {
  local path="$1" scope="${2:-}" root allowed=0
  if [[ ! -e $path && ! -L $path ]]; then return 0; fi
  for root in "$AC_PANEL_HOME" "$AC_PANEL_DATA" "$AC_PANEL_CONFIG"; do
    if [[ $path == "$root"/?* || ($scope == root && $path == "$root") ]]; then allowed=1; fi
  done
  if ((allowed == 0)) || [[ -L $path || ! -d $path || $(realpath -e -- "$path") != "$path" ]]; then
    error "Suppression refusée (chemin non autorisé) : $path"
    return 1
  fi
  for root in "${GAME_PATH_KEYS[@]}"; do
    if [[ -n ${!root} ]] && paths_overlap "$path" "${!root}"; then
      error "Suppression refusée : $path chevauche $root (serveur Assetto Corsa)."
      return 1
    fi
  done
  if has_nested_mount "$path"; then
    error "Suppression refusée : un système de fichiers est monté dans $path. Démontez-le d'abord."
    return 1
  fi
  if contains_game_server "$path"; then
    error "Suppression refusée : un serveur Assetto Corsa semble installé dans $path."
    return 1
  fi
}

# Seule fonction de suppression récursive des répertoires du panel.
safe_remove() {
  can_remove "$@" || return 1
  if [[ -d $1 ]]; then rm -rf --one-file-system -- "$1"; fi
}

ensure_dir() {
  local path="$1" owner="$2" group="$3" mode="$4"
  if [[ -L $path || (-e $path && ! -d $path) ]]; then
    die "$EX_CONFLICT" "$path existe mais n'est pas un répertoire réel."
  fi
  install -d -o "$owner" -g "$group" -m "$mode" -- "$path"
}

ensure_directories() {
  local name
  ensure_dir "$AC_PANEL_HOME" root root 0755
  ensure_dir "$AC_PANEL_HOME/bin" root root 0755
  ensure_dir "$AC_PANEL_HOME/releases" root root 0755
  ensure_dir "$AC_PANEL_HOME/runtimes" root root 0755
  ensure_dir "$AC_PANEL_DATA" root "$AC_PANEL_USER" 0750
  ensure_dir "$AC_PANEL_DATA/backups" root root 0700
  for name in database logs uploads presets runtime; do
    ensure_dir "$AC_PANEL_DATA/$name" "$AC_PANEL_USER" "$AC_PANEL_USER" 0750
  done
  ensure_dir "$AC_PANEL_CONFIG" root "$AC_PANEL_USER" 0750
  ensure_dir "$AC_PANEL_CONFIG/secrets" root "$AC_PANEL_USER" 0750
  for name in environment setup.conf; do
    if [[ -f $AC_PANEL_CONFIG/$name && ! -L $AC_PANEL_CONFIG/$name ]]; then
      chown root:root -- "$AC_PANEL_CONFIG/$name"
      chmod 0600 -- "$AC_PANEL_CONFIG/$name"
    fi
  done
}

init_work_dir() {
  WORK_DIR="$(mktemp -d /run/ac-panel-setup.XXXXXX)"
  build_mask_file
}

# =============================================================================
# 9. GESTION DE L'UTILISATEUR SYSTÈME
# =============================================================================
# Affiche les groupes privilégiés de l'utilisateur, s'il y en a.
privileged_groups() {
  id -nG -- "$AC_PANEL_USER" | tr ' ' '\n' | grep -xE 'root|sudo|admin|wheel|docker|lxd|disk|shadow' || true
}

ensure_user() {
  local entry shell groups
  step "Vérification de l'utilisateur système $AC_PANEL_USER"
  if ! entry="$(getent passwd "$AC_PANEL_USER")"; then
    if ! getent group "$AC_PANEL_USER" >/dev/null; then
      groupadd --system -- "$AC_PANEL_USER"
    fi
    useradd --system --gid "$AC_PANEL_USER" --home-dir "$AC_PANEL_DATA/runtime" \
      --no-create-home --shell /usr/sbin/nologin -- "$AC_PANEL_USER"
    info "Utilisateur $AC_PANEL_USER créé."
    return 0
  fi
  if (($(id -u -- "$AC_PANEL_USER") == 0 || $(id -u -- "$AC_PANEL_USER") >= 1000)); then
    die "$EX_CONFLICT" "$AC_PANEL_USER existe mais n'est pas un compte système. Choisissez un autre AC_PANEL_USER."
  fi
  if [[ $(id -gn -- "$AC_PANEL_USER") != "$AC_PANEL_USER" ]]; then
    die "$EX_CONFLICT" "Le groupe principal de $AC_PANEL_USER doit être le groupe dédié $AC_PANEL_USER."
  fi
  groups="$(privileged_groups)"
  if [[ -n $groups ]]; then
    die "$EX_CONFLICT" "$AC_PANEL_USER appartient à des groupes privilégiés (${groups//$'\n'/, }). Retirez-les d'abord."
  fi
  shell="${entry##*:}"
  if [[ $shell != /usr/sbin/nologin && $shell != /bin/false && $shell != /usr/bin/false ]]; then
    if ! confirm "$AC_PANEL_USER possède le shell $shell. Le désactiver ?"; then
      die "$EX_CONFLICT" "Le compte du panel ne doit pas avoir de shell interactif."
    fi
    usermod --shell /usr/sbin/nologin -- "$AC_PANEL_USER"
  fi
  usermod --lock -- "$AC_PANEL_USER"
}

# Exécute une commande du projet sans privilèges, avec un environnement vierge.
# $1 = répertoire de travail, le reste = commande.
run_as_panel() (
  cd -- "$1"
  shift
  exec runuser -u "$AC_PANEL_USER" -- env -i \
    HOME="$AC_PANEL_DATA/runtime" USER="$AC_PANEL_USER" LANG=C.UTF-8 CI=1 \
    PATH="${PROJECT_PATH:+$PROJECT_PATH:}/usr/local/bin:/usr/bin:/bin" \
    COREPACK_ENABLE_DOWNLOAD_PROMPT=0 POETRY_VIRTUALENVS_IN_PROJECT=true \
    UV_PYTHON_DOWNLOADS=never PIP_DISABLE_PIP_VERSION_CHECK=1 "$@"
)

# =============================================================================
# 10. INSTALLATION DES DÉPENDANCES
# =============================================================================
readonly BASE_PACKAGES=(
  curl wget git jq ca-certificates tar gzip unzip openssl util-linux
  coreutils findutils iproute2 sqlite3
)

package_installed() {
  [[ $(dpkg-query -W -f='${db:Status-Status}' "$1" 2>/dev/null) == installed ]]
}

install_packages() {
  local package missing=()
  for package in "$@"; do
    if ! package_installed "$package"; then missing+=("$package"); fi
  done
  if ((${#missing[@]} == 0)); then
    debug "Paquets déjà présents."
    return 0
  fi
  local IFS=' '
  step "Installation des paquets : ${missing[*]}" "$EX_PREREQ"
  # NEEDRESTART_SUSPEND évite qu'APT redémarre d'autres services, dont le
  # serveur de jeu.
  run_logged env DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 \
    apt-get -o DPkg::Lock::Timeout=120 update
  run_logged env DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 \
    apt-get -o DPkg::Lock::Timeout=120 install -y --no-install-recommends "${missing[@]}"
}

download() {
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --tlsv1.2 --retry 3 --connect-timeout 15 --max-time 1800 --output "$2" -- "$1"
}

# Installe l'archive officielle de Node.js dans un dossier privé au panel.
# $1 = « latest-v24.x » ou une version exacte « v24.1.0 ». Résultat : NODE_DIR.
NODE_DIR=""
install_private_node() {
  local channel="$1" base="https://nodejs.org/dist/$1" tmp line name
  step "Installation privée de Node.js ($channel)" "$EX_PREREQ"
  tmp="$(mktemp -d "$AC_PANEL_HOME/runtimes/.download-XXXXXX")"
  TEMP_DIRS+=("$tmp")
  download "$base/SHASUMS256.txt" "$tmp/SHASUMS256.txt"
  line="$(grep -E '^[0-9a-f]{64}  node-v[0-9]+\.[0-9]+\.[0-9]+-linux-x64\.tar\.gz$' "$tmp/SHASUMS256.txt")"
  name="${line##* }"
  NODE_DIR="$AC_PANEL_HOME/runtimes/${name%.tar.gz}"
  if [[ -x $NODE_DIR/bin/node ]]; then
    info "Runtime déjà présent : ${NODE_DIR##*/}"
    return 0
  fi
  download "$base/$name" "$tmp/$name"
  if ! (cd -- "$tmp" && sha256sum --check --strict --status <<<"$line"); then
    die "$EX_PREREQ" "Somme de contrôle Node.js invalide : installation refusée."
  fi
  tar -xzf "$tmp/$name" -C "$tmp" --no-same-owner
  chmod -R u=rwX,go=rX -- "$tmp/${name%.tar.gz}"
  mv -T -- "$tmp/${name%.tar.gz}" "$NODE_DIR"
}

# Choisit Node.js : version système si compatible, sinon archive privée.
# Le Node.js du système n'est jamais remplacé.
select_node() {
  local wanted="$AC_PANEL_NODE_MAJOR" exact=1 raw="" file current=0 bin
  if [[ -z $wanted ]]; then
    for file in .nvmrc .node-version; do
      if [[ -z $wanted && -f $PROJECT_DIR/$file ]]; then
        raw="$(head -n 1 -- "$PROJECT_DIR/$file")"
        if [[ $raw =~ ^v?([0-9]+) ]]; then wanted="${BASH_REMATCH[1]}"; fi
      fi
    done
  fi
  if [[ -z $wanted ]]; then
    raw="$(jq -r '.engines.node // empty' "$PROJECT_DIR/package.json")"
    if [[ $raw =~ ([0-9]+) ]]; then wanted="${BASH_REMATCH[1]}"; fi
    if [[ -z $wanted ]]; then
      warn "Version de Node.js non précisée par le projet : version $DEFAULT_NODE_MAJOR retenue par défaut."
      wanted="$DEFAULT_NODE_MAJOR"
    elif [[ $raw =~ ^\>=?[^\<]*$ ]]; then
      exact=0
    fi
  fi
  bin="$(command -v node || true)"
  if [[ -n $bin ]] && command -v npm >/dev/null 2>&1; then
    raw="$("$bin" --version)"
    if [[ $raw =~ ^v([0-9]+) ]]; then current="${BASH_REMATCH[1]}"; fi
    if ((current == wanted || (exact == 0 && current > wanted))); then
      info "Node.js système compatible : $raw"
      PROJECT_NODE_DIST=""
      return 0
    fi
  fi
  if ((exact == 0 && wanted < DEFAULT_NODE_MAJOR)); then wanted="$DEFAULT_NODE_MAJOR"; fi
  install_private_node "latest-v${wanted}.x"
  PROJECT_NODE_DIST="${NODE_DIR##*/}"
  PROJECT_PATH="$NODE_DIR/bin"
}

# =============================================================================
# 11. TÉLÉCHARGEMENT ET DÉPLOIEMENT
# =============================================================================
require_source() {
  if [[ -z $AC_PANEL_REPOSITORY && -z $AC_PANEL_RELEASE_URL ]] && is_interactive && ((OPT_YES == 0)); then
    ask_setting AC_PANEL_REPOSITORY "URL du dépôt Git du panel" ""
    ask_setting AC_PANEL_BRANCH "Branche ou tag (vide = branche par défaut)" ""
  fi
  # Une archive demandée explicitement remplace le dépôt officiel par défaut.
  if [[ -n $AC_PANEL_RELEASE_URL && $AC_PANEL_REPOSITORY == "${DEFAULTS[AC_PANEL_REPOSITORY]}" ]]; then
    AC_PANEL_REPOSITORY=""
  fi
  if [[ -n $AC_PANEL_REPOSITORY && -n $AC_PANEL_RELEASE_URL ]]; then
    die "$EX_USAGE" "Définissez soit AC_PANEL_REPOSITORY, soit AC_PANEL_RELEASE_URL, pas les deux."
  fi
  if [[ -z $AC_PANEL_REPOSITORY && -z $AC_PANEL_RELEASE_URL ]]; then
    die "$EX_PREREQ" "Source du panel inconnue : définissez AC_PANEL_REPOSITORY, ou AC_PANEL_RELEASE_URL avec AC_PANEL_RELEASE_SHA256."
  fi
  if [[ -n $AC_PANEL_RELEASE_URL && -z $AC_PANEL_RELEASE_SHA256 ]]; then
    die "$EX_PREREQ" "AC_PANEL_RELEASE_SHA256 est obligatoire pour vérifier l'archive."
  fi
}

git_safe() {
  GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" \
    git -c core.hooksPath=/dev/null -c protocol.file.allow=never "$@"
}

# Résultat : REMOTE_REVISION (commit Git ou empreinte SHA-256 de la release).
REMOTE_REVISION=""
resolve_remote_revision() {
  local output refs=(HEAD)
  if [[ -n $AC_PANEL_RELEASE_URL ]]; then
    REMOTE_REVISION="$AC_PANEL_RELEASE_SHA256"
    return 0
  fi
  if [[ $AC_PANEL_REPOSITORY != https://* ]]; then install_packages openssh-client; fi
  step "Contact du dépôt Git" "$EX_PREREQ"
  if [[ -n $AC_PANEL_BRANCH ]]; then
    refs=("refs/heads/$AC_PANEL_BRANCH" "refs/tags/$AC_PANEL_BRANCH" "refs/tags/$AC_PANEL_BRANCH^{}")
  fi
  if ! output="$(git_safe ls-remote --exit-code -- "$AC_PANEL_REPOSITORY" "${refs[@]}")"; then
    die "$EX_PREREQ" "Dépôt inaccessible, ou branche/tag introuvable. Vérifiez l'URL, le réseau et les droits d'accès."
  fi
  REMOTE_REVISION="$(awk 'END {print $1}' <<<"$output")"
}

# Refuse les liens symboliques absolus ou sortant de l'arborescence.
links_are_safe() {
  local root="$1" link target
  while IFS= read -r -d '' link; do
    target="$(readlink -- "$link")"
    if [[ $target == /* || $(realpath -m -- "${link%/*}/$target") != "$root"/* ]]; then
      error "Lien symbolique dangereux : ${link#"$root"/}"
      return 1
    fi
  done < <(find "$root" -type l -print0)
}

# Valide les noms d'une archive avant extraction (absolus, « .. »).
archive_names_safe() {
  local file="$1" list
  if [[ $file == *.zip ]]; then
    list="$(unzip -Z1 -- "$file")" || return 1
  else
    list="$(tar -tzf "$file")" || return 1
  fi
  if [[ -z $list ]] || grep -qE '^/|(^|/)\.\.(/|$)' <<<"$list"; then return 1; fi
}

fetch_git() {
  local target="$1" args=(clone --depth 1 --single-branch)
  if [[ -n $AC_PANEL_BRANCH ]]; then args+=(--branch "$AC_PANEL_BRANCH"); fi
  step "Récupération du dépôt Git" "$EX_PREREQ"
  run_logged git_safe "${args[@]}" -- "$AC_PANEL_REPOSITORY" "$target"
  if [[ -f $target/.gitmodules ]]; then
    run_logged git_safe -C "$target" submodule update --init --recursive --depth 1
  fi
  REMOTE_REVISION="$(git_safe -C "$target" rev-parse HEAD)"
  if [[ -n $AC_PANEL_COMMIT && $REMOTE_REVISION != "$AC_PANEL_COMMIT" ]]; then
    die "$EX_PREREQ" "Commit reçu ($REMOTE_REVISION) différent d'AC_PANEL_COMMIT : déploiement refusé."
  fi
}

fetch_release() {
  local target="$1" tmp file entries=()
  step "Téléchargement de la release" "$EX_PREREQ"
  tmp="$(mktemp -d "$AC_PANEL_HOME/releases/.download-XXXXXX")"
  TEMP_DIRS+=("$tmp")
  case "${AC_PANEL_RELEASE_URL%%\?*}" in
    *.tar.gz | *.tgz) file="$tmp/release.tar.gz" ;;
    *.zip) file="$tmp/release.zip" ;;
    *) die "$EX_USAGE" "Format de release non pris en charge : .tar.gz, .tgz ou .zip attendu." ;;
  esac
  download "$AC_PANEL_RELEASE_URL" "$file"
  if ! sha256sum --check --strict --status <<<"$AC_PANEL_RELEASE_SHA256  $file"; then
    die "$EX_PREREQ" "Release corrompue ou modifiée : l'empreinte SHA-256 ne correspond pas."
  fi
  if ! archive_names_safe "$file"; then
    die "$EX_PREREQ" "Archive refusée : illisible ou contenant des chemins dangereux."
  fi
  mkdir -- "$tmp/content"
  if [[ $file == *.zip ]]; then
    unzip -q -- "$file" -d "$tmp/content"
  else
    tar -xzf "$file" -C "$tmp/content" --no-same-owner --no-same-permissions
  fi
  mapfile -d '' -t entries < <(find "$tmp/content" -mindepth 1 -maxdepth 1 -print0)
  rmdir -- "$target"
  if ((${#entries[@]} == 1)) && [[ -d ${entries[0]} && ! -L ${entries[0]} ]]; then
    mv -T -- "${entries[0]}" "$target"
  else
    mv -T -- "$tmp/content" "$target"
  fi
}

# Découpe une commande configurée en arguments, sans shell. Résultat : PARSED_ARGV.
PARSED_ARGV=()
parse_command() {
  local name="$1" value="$2"
  if [[ ! $value =~ ^[A-Za-z0-9_./:=@,+%\ -]+$ ]]; then
    die "$EX_USAGE" "$name contient des caractères refusés (guillemets, variables, tubes, redirections)."
  fi
  IFS=' ' read -r -a PARSED_ARGV <<<"$value"
  if ((${#PARSED_ARGV[@]} == 0)); then die "$EX_USAGE" "$name est vide."; fi
}

package_script() {
  jq -e --arg name "$1" '.scripts[$name] // empty | length > 0' "$PROJECT_DIR/package.json" >/dev/null 2>&1
}

detect_runtime() {
  local has_node=0 has_python=0
  if [[ -f $PROJECT_DIR/package.json ]]; then has_node=1; fi
  if [[ -f $PROJECT_DIR/requirements.txt || -f $PROJECT_DIR/pyproject.toml ]]; then has_python=1; fi
  PROJECT_RUNTIME="$AC_PANEL_RUNTIME"
  if [[ $PROJECT_RUNTIME == auto ]]; then
    case "$has_node$has_python" in
      10) PROJECT_RUNTIME=node ;;
      01) PROJECT_RUNTIME=python ;;
      11) die "$EX_PREREQ" "Projet mixte Node.js/Python : précisez AC_PANEL_RUNTIME et, si besoin, AC_PANEL_APP_SUBDIR." ;;
      *) die "$EX_PREREQ" "Aucun package.json, requirements.txt ou pyproject.toml trouvé. Vérifiez la source ou définissez AC_PANEL_APP_SUBDIR." ;;
    esac
  elif [[ ($PROJECT_RUNTIME == node && $has_node == 0) || ($PROJECT_RUNTIME == python && $has_python == 0) ]]; then
    die "$EX_PREREQ" "AC_PANEL_RUNTIME=$PROJECT_RUNTIME ne correspond pas aux fichiers du projet."
  fi
  info "Runtime détecté : $PROJECT_RUNTIME"
}

project_mentions() {
  local file files=()
  for file in package.json requirements.txt pyproject.toml prisma/schema.prisma; do
    if [[ -f $PROJECT_DIR/$file ]]; then files+=("$PROJECT_DIR/$file"); fi
  done
  ((${#files[@]} > 0)) && grep -qiE -- "$1" "${files[@]}"
}

# SQLite est la seule base prise en charge : tout autre moteur est refusé.
check_sqlite_only() {
  if project_mentions '"(pg|postgres|mysql2?|mariadb|mongodb|mongoose|mssql)"|psycopg|asyncpg|pymysql|mysqlclient|aiomysql|pymongo|provider *= *"(postgresql|mysql|mongodb|sqlserver|cockroachdb)"'; then
    die "$EX_PREREQ" "Le projet référence une autre base que SQLite (PostgreSQL, MySQL, MongoDB...). Retirez cette dépendance : seul SQLite est pris en charge."
  fi
  info "Base de données : SQLite, à enregistrer dans $AC_PANEL_DATA/database"
}

detect_node_manager() {
  local found=()
  if [[ -f $PROJECT_DIR/package-lock.json || -f $PROJECT_DIR/npm-shrinkwrap.json ]]; then found+=(npm); fi
  if [[ -f $PROJECT_DIR/pnpm-lock.yaml ]]; then found+=(pnpm); fi
  if [[ -f $PROJECT_DIR/yarn.lock ]]; then found+=(yarn); fi
  if [[ $AC_PANEL_PACKAGE_MANAGER != auto ]]; then
    local IFS=' '
    if [[ " ${found[*]} " != *" $AC_PANEL_PACKAGE_MANAGER "* ]]; then
      die "$EX_PREREQ" "Aucun lockfile $AC_PANEL_PACKAGE_MANAGER dans le projet."
    fi
    PROJECT_PM="$AC_PANEL_PACKAGE_MANAGER"
  elif ((${#found[@]} == 1)); then
    PROJECT_PM="${found[0]}"
  elif ((${#found[@]} == 0)); then
    die "$EX_PREREQ" "Aucun lockfile npm, pnpm ou yarn : installation reproductible impossible. Ajoutez-le au dépôt."
  else
    die "$EX_PREREQ" "Plusieurs lockfiles présents : précisez AC_PANEL_PACKAGE_MANAGER."
  fi
  info "Gestionnaire de dépendances : $PROJECT_PM"
}

# Installe pnpm ou yarn dans la release, à la version attendue par le projet.
install_node_manager() {
  local tools="$1" declared version package lock
  if [[ $PROJECT_PM == npm ]]; then return 0; fi
  declared="$(jq -r '.packageManager // empty' "$PROJECT_DIR/package.json")"
  version=""
  if [[ $declared == "$PROJECT_PM"@* ]]; then
    version="${declared#*@}"
    version="${version%%+*}"
  fi
  package="$PROJECT_PM"
  if [[ $PROJECT_PM == pnpm && -z $version ]]; then
    lock="$(grep -m1 -oE "^lockfileVersion: *'?[0-9]+" "$PROJECT_DIR/pnpm-lock.yaml" | grep -oE '[0-9]+$')"
    case "$lock" in
      9) version=9 ;;
      6) version=8 ;;
      5) version=7 ;;
      *) die "$EX_PREREQ" "Version de pnpm indéterminée : ajoutez « packageManager » au package.json." ;;
    esac
  elif [[ $PROJECT_PM == yarn ]]; then
    if grep -q '^__metadata:' "$PROJECT_DIR/yarn.lock"; then
      package="@yarnpkg/cli-dist"
      if [[ -z $version ]]; then
        die "$EX_PREREQ" "Yarn moderne : ajoutez « packageManager » au package.json pour fixer sa version."
      fi
    else
      version="${version:-1.22.22}"
    fi
  fi
  if [[ ! $version =~ ^[0-9]+(\.[0-9]+){0,2}(-[A-Za-z0-9.]+)?$ ]]; then
    die "$EX_PREREQ" "Version de $PROJECT_PM invalide dans package.json."
  fi
  install -d -o "$AC_PANEL_USER" -g "$AC_PANEL_USER" -m 0750 -- "$tools"
  run_logged run_as_panel "$tools" npm install --prefix "$tools" --no-audit --no-fund "$package@$version"
  PROJECT_PATH="$tools/node_modules/.bin${PROJECT_PATH:+:$PROJECT_PATH}"
}

build_node() {
  local release="$1"
  detect_node_manager
  select_node
  if grep -qE '(better-sqlite3|/sqlite3|bcrypt|argon2|node-gyp|node-pty)' \
    "$PROJECT_DIR"/{package-lock.json,npm-shrinkwrap.json,pnpm-lock.yaml,yarn.lock} 2>/dev/null; then
    install_packages build-essential python3
  fi
  step "Installation des dépendances applicatives ($PROJECT_PM)"
  install_node_manager "$release/tools"
  case "$PROJECT_PM" in
    npm) run_logged run_as_panel "$PROJECT_DIR" npm ci --include=dev --no-audit --no-fund ;;
    pnpm) run_logged run_as_panel "$PROJECT_DIR" pnpm install --frozen-lockfile ;;
    yarn)
      if grep -q '^__metadata:' "$PROJECT_DIR/yarn.lock"; then
        run_logged run_as_panel "$PROJECT_DIR" yarn install --immutable
      else
        run_logged run_as_panel "$PROJECT_DIR" yarn install --frozen-lockfile --non-interactive
      fi
      ;;
  esac
  PROJECT_PATH="$PROJECT_DIR/node_modules/.bin${PROJECT_PATH:+:$PROJECT_PATH}"
  if [[ -z $AC_PANEL_BUILD_CMD ]] && package_script build; then BUILD_ARGV=("$PROJECT_PM" run build); fi
  if [[ -z $AC_PANEL_START_CMD ]] && package_script start; then START_ARGV=("$PROJECT_PM" run start); fi
}

build_python() {
  local release="$1" tool="" venv="$PROJECT_DIR/.venv"
  install_packages python3 python3-venv python3-pip
  if project_mentions 'cryptography|bcrypt'; then
    install_packages build-essential python3-dev
  fi
  step "Installation des dépendances applicatives (Python)"
  if [[ -f $PROJECT_DIR/uv.lock ]]; then
    tool=uv
  elif [[ -f $PROJECT_DIR/poetry.lock ]]; then
    tool=poetry
  fi
  if [[ -n $tool ]]; then
    install -d -o "$AC_PANEL_USER" -g "$AC_PANEL_USER" -m 0750 -- "$release/tools"
    run_logged run_as_panel "$release/tools" python3 -m venv "$release/tools/venv"
    run_logged run_as_panel "$release/tools" "$release/tools/venv/bin/pip" install "$tool"
  fi
  case "$tool" in
    uv) run_logged run_as_panel "$PROJECT_DIR" "$release/tools/venv/bin/uv" sync --frozen --no-dev ;;
    poetry) run_logged run_as_panel "$PROJECT_DIR" "$release/tools/venv/bin/poetry" install --only main --no-interaction ;;
    *)
      run_logged run_as_panel "$PROJECT_DIR" python3 -m venv "$venv"
      if [[ -f $PROJECT_DIR/requirements.txt ]]; then
        run_logged run_as_panel "$PROJECT_DIR" "$venv/bin/pip" install -r requirements.txt
      else
        run_logged run_as_panel "$PROJECT_DIR" "$venv/bin/pip" install .
      fi
      ;;
  esac
  PROJECT_PATH="$venv/bin"
}

# N'exécute que des outils de migration identifiés ou explicitement configurés.
detect_migrations() {
  MIGRATE_ARGV=()
  if [[ $AC_PANEL_MIGRATE_CMD == none ]]; then
    warn "Migrations désactivées par AC_PANEL_MIGRATE_CMD=none."
  elif [[ -n $AC_PANEL_MIGRATE_CMD ]]; then
    parse_command AC_PANEL_MIGRATE_CMD "$AC_PANEL_MIGRATE_CMD"
    MIGRATE_ARGV=("${PARSED_ARGV[@]}")
  elif [[ -d $PROJECT_DIR/prisma/migrations ]]; then
    MIGRATE_ARGV=(prisma migrate deploy)
  elif [[ -f $PROJECT_DIR/alembic.ini ]]; then
    MIGRATE_ARGV=(alembic upgrade head)
  elif [[ -f $PROJECT_DIR/manage.py ]]; then
    MIGRATE_ARGV=(python manage.py migrate --noinput)
  elif [[ -n $(find "$PROJECT_DIR" \( -name node_modules -o -name .venv \) -prune -o -type d -name migrations -print -quit) ]] ||
    { [[ $PROJECT_RUNTIME == node ]] && jq -e '.scripts // {} | keys | any(test("migrat"))' "$PROJECT_DIR/package.json" >/dev/null; }; then
    die "$EX_PREREQ" "Migrations présentes mais outil non reconnu : définissez AC_PANEL_MIGRATE_CMD (ou « none » si l'application les applique elle-même)."
  fi
}

# Détecte port et endpoint de santé à partir des fichiers réels du projet.
detect_network() {
  local file value candidate detected=""
  if [[ -z $AC_PANEL_PORT ]]; then
    for file in .env.example .env.sample .env.dist .env.template; do
      if [[ -z $detected && -f $PROJECT_DIR/$file ]]; then
        value="$(grep -m1 -E '^PORT=' "$PROJECT_DIR/$file" || true)"
        if [[ $value =~ ^PORT=[\"\']?([1-9][0-9]{3,4}) ]]; then detected="${BASH_REMATCH[1]}"; fi
      fi
    done
    AC_PANEL_PORT="${detected:-8080}"
    if [[ -z $detected ]]; then
      warn "Port non détecté : 8080 est transmis via la variable PORT. L'application doit la respecter, sinon définissez AC_PANEL_PORT."
    fi
    validate_settings
  fi
  if [[ -z $AC_PANEL_HEALTH_PATH ]]; then
    detected=""
    for candidate in /api/health /api/healthz /api/v1/health /healthz /health; do
      if [[ -z $detected ]] && grep -rqE --include='*.js' --include='*.mjs' --include='*.cjs' --include='*.ts' --include='*.py' \
        --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=.git -- "[\"'\`]$candidate/?[\"'\`]" "$PROJECT_DIR"; then
        detected="$candidate"
      fi
    done
    if is_interactive && ((OPT_YES == 0)); then
      ask_setting AC_PANEL_HEALTH_PATH "Chemin de l'endpoint de santé" "$detected"
    else
      AC_PANEL_HEALTH_PATH="$detected"
    fi
    if [[ -z $AC_PANEL_HEALTH_PATH ]]; then
      die "$EX_PREREQ" "Endpoint de santé inconnu : définissez AC_PANEL_HEALTH_PATH avec une URL réelle du panel répondant en 2xx sans authentification."
    fi
    info "Endpoint de santé retenu : $AC_PANEL_HEALTH_PATH"
  fi
}

project_version() {
  local version=""
  if [[ $PROJECT_RUNTIME == node ]]; then
    version="$(jq -r '.version // empty' "$PROJECT_DIR/package.json")"
  elif [[ -f $PROJECT_DIR/pyproject.toml ]]; then
    version="$(sed -nE 's/^version *= *"([^"]+)".*/\1/p' "$PROJECT_DIR/pyproject.toml" | head -n 1)"
  fi
  printf '%s' "${version:-sans-version}" | tr -cd 'A-Za-z0-9._+-'
}

# Prépare entièrement une release sans toucher à la version active.
prepare_release() {
  local id release app
  step "Préparation de la nouvelle version"
  printf -v id '%(%Y%m%d_%H%M%S)T' -1
  id="$id-${REMOTE_REVISION:0:12}"
  release="$AC_PANEL_HOME/releases/$id"
  app="$release/app"
  if [[ -e $release ]]; then die "$EX_CONFLICT" "La release $id existe déjà."; fi
  install -d -o root -g "$AC_PANEL_USER" -m 0750 -- "$release"
  INCOMPLETE_RELEASE="$release"
  install -d -m 0750 -- "$app" "$release/meta"
  if [[ -n $AC_PANEL_REPOSITORY ]]; then fetch_git "$app"; else fetch_release "$app"; fi
  if ! links_are_safe "$app"; then
    die "$EX_PREREQ" "Le code source contient des liens symboliques dangereux : déploiement refusé."
  fi
  PROJECT_DIR="$app${AC_PANEL_APP_SUBDIR:+/$AC_PANEL_APP_SUBDIR}"
  if [[ ! -d $PROJECT_DIR || $(realpath -e -- "$PROJECT_DIR") != "$PROJECT_DIR" ]]; then
    die "$EX_PREREQ" "AC_PANEL_APP_SUBDIR introuvable dans le projet."
  fi
  chown -Rh "$AC_PANEL_USER:$AC_PANEL_USER" -- "$app"

  PROJECT_PATH=""
  BUILD_ARGV=()
  START_ARGV=()
  step "Analyse du projet" "$EX_PREREQ"
  detect_runtime
  check_sqlite_only
  detect_network
  "build_$PROJECT_RUNTIME" "$release"

  if [[ -n $AC_PANEL_BUILD_CMD && $AC_PANEL_BUILD_CMD != none ]]; then
    parse_command AC_PANEL_BUILD_CMD "$AC_PANEL_BUILD_CMD"
    BUILD_ARGV=("${PARSED_ARGV[@]}")
  fi
  if ((${#BUILD_ARGV[@]} > 0)); then
    step "Construction de l'application"
    run_logged run_as_panel "$PROJECT_DIR" "${BUILD_ARGV[@]}"
  else
    info "Aucune étape de build pour ce projet."
  fi
  if [[ -n $AC_PANEL_START_CMD ]]; then
    parse_command AC_PANEL_START_CMD "$AC_PANEL_START_CMD"
    START_ARGV=("${PARSED_ARGV[@]}")
  fi
  if ((${#START_ARGV[@]} == 0)); then
    die "$EX_PREREQ" "Commande de démarrage inconnue : définissez AC_PANEL_START_CMD (par exemple la commande documentée par le projet)."
  fi
  detect_migrations

  step "Finalisation de la release"
  printf '%s\n' "${START_ARGV[@]}" >"$release/meta/start.argv"
  if ((${#MIGRATE_ARGV[@]} > 0)); then
    printf '%s\n' "${MIGRATE_ARGV[@]}" >"$release/meta/migrate.argv"
  fi
  printf '%s\n' "$PROJECT_DIR" >"$release/meta/workdir"
  printf '%s\n' "$PROJECT_PATH" >"$release/meta/path"
  printf '%s\n' "$REMOTE_REVISION" >"$release/meta/revision"
  printf '%s\n' "$PROJECT_NODE_DIST" >"$release/meta/node-dist"
  printf '%s\n' "$PROJECT_RUNTIME" >"$release/meta/runtime"
  project_version >"$release/meta/version"
  # Le service lit son code mais ne peut pas le modifier.
  chown -Rh "root:$AC_PANEL_USER" -- "$release"
  chmod -R u=rwX,g=rX,o= -- "$release"
  NEW_RELEASE="$release"
}

current_release() {
  local target
  if [[ ! -L $AC_PANEL_HOME/current ]]; then return 0; fi
  target="$(readlink -f -- "$AC_PANEL_HOME/current" || true)"
  if [[ $target == "$AC_PANEL_HOME"/releases/?* && -f $target/meta/start.argv ]]; then
    printf '%s' "$target"
  fi
}

release_meta() {
  local file="$1/meta/$2"
  if [[ -f $file ]]; then head -n 1 -- "$file"; fi
}

switch_release() {
  local link="$AC_PANEL_HOME/current"
  if [[ -e $link && ! -L $link ]]; then
    error "$link existe et n'est pas un lien symbolique."
    return 1
  fi
  ln -sfn -- "$1" "$link.new" && mv -fT -- "$link.new" "$link"
}

prune_releases() {
  local release active count=0
  active="$(current_release)"
  while IFS= read -r release; do
    if [[ $release == "$active" || $release == "$PREVIOUS_RELEASE" ]]; then continue; fi
    count=$((count + 1))
    if ((count > RELEASES_TO_KEEP - 2)); then
      safe_remove "$release" || warn "Ancienne release conservée : ${release##*/}"
    fi
  done < <(find "$AC_PANEL_HOME/releases" -mindepth 1 -maxdepth 1 -type d -name '[0-9]*' | sort -r)
}

# =============================================================================
# 12. CONFIGURATION INITIALE
# =============================================================================
environment_has() {
  grep -qE "^$1=" "$AC_PANEL_CONFIG/environment"
}

# Crée ou complète le fichier d'environnement sans modifier une valeur existante.
configure_environment() {
  local env_file="$AC_PANEL_CONFIG/environment" tmp example="" file key keys=() missing=()
  step "Configuration de l'application"
  if [[ -L $env_file ]]; then die "$EX_CONFLICT" "$env_file ne doit pas être un lien symbolique."; fi
  if [[ ! -f $env_file ]]; then
    tmp="$(mktemp "$AC_PANEL_CONFIG/.environment.XXXXXX")"
    if [[ -n $AC_PANEL_APP_ENV_FILE ]]; then
      if [[ ! -f $AC_PANEL_APP_ENV_FILE ]]; then
        rm -f -- "$tmp"
        die "$EX_PREREQ" "AC_PANEL_APP_ENV_FILE introuvable : $AC_PANEL_APP_ENV_FILE"
      fi
      cat -- "$AC_PANEL_APP_ENV_FILE" >"$tmp"
    else
      printf '# Variables du panel (format EnvironmentFile de systemd).\n' >"$tmp"
    fi
    chmod 0600 -- "$tmp"
    mv -T -- "$tmp" "$env_file"
  else
    info "Configuration existante conservée."
  fi

  for file in .env.example .env.sample .env.dist .env.template; do
    if [[ -z $example && -f $PROJECT_DIR/$file ]]; then example="$PROJECT_DIR/$file"; fi
  done
  if [[ -n $AC_PANEL_SECRET_KEYS ]]; then IFS=',' read -r -a keys <<<"$AC_PANEL_SECRET_KEYS"; fi
  if [[ -n $example ]]; then
    for key in APP_SECRET SECRET_KEY SESSION_SECRET JWT_SECRET COOKIE_SECRET AUTH_SECRET NEXTAUTH_SECRET; do
      if grep -qE "^$key=" "$example"; then keys+=("$key"); fi
    done
    for key in ADMIN_PASSWORD INITIAL_ADMIN_PASSWORD DEFAULT_ADMIN_PASSWORD; do
      if [[ -z $ADMIN_PASSWORD_KEY ]] && grep -qE "^$key=" "$example" && ! environment_has "$key"; then
        ADMIN_PASSWORD_KEY="$key"
        keys+=("$key")
      fi
    done
  fi
  # Garantit un retour à la ligne final avant tout ajout.
  if [[ -s $env_file && -n $(tail -c 1 -- "$env_file") ]]; then printf '\n' >>"$env_file"; fi
  for key in "${keys[@]}"; do
    if ! environment_has "$key"; then
      if [[ $key == *ADMIN_PASSWORD ]]; then ADMIN_PASSWORD_KEY="$key"; fi
      printf '%s=%s\n' "$key" "$(openssl rand -hex 32)" >>"$env_file"
      info "Secret généré pour $key (valeur non affichée)."
    fi
  done
  if [[ -n $example ]]; then
    while IFS= read -r key; do
      case "$key" in HOST | PORT | NODE_ENV) continue ;; esac
      if ! environment_has "$key"; then missing+=("$key"); fi
    done < <(grep -oE '^[A-Za-z_][A-Za-z0-9_]*=' "$example" | tr -d '=' | sort -u || true)
  fi
  if ((${#missing[@]} > 0)); then
    local IFS=' '
    warn "Variables d'exemple absentes de $env_file, à renseigner si nécessaire : ${missing[*]}"
  fi
  if ((${#keys[@]} == 0)); then
    info "Aucun secret applicatif reconnu. AC_PANEL_SECRET_KEYS permet d'en déclarer."
  fi
  build_mask_file
}

# Affiche une seule fois le mot de passe généré, sur le terminal uniquement.
show_admin_password() {
  local line
  if [[ -z $ADMIN_PASSWORD_KEY ]]; then return 0; fi
  if ! is_interactive; then
    info "Mot de passe administrateur généré : variable $ADMIN_PASSWORD_KEY de $AC_PANEL_CONFIG/environment (root uniquement)."
    return 0
  fi
  line="$(grep -m1 -E "^$ADMIN_PASSWORD_KEY=" "$AC_PANEL_CONFIG/environment")"
  printf '\nMot de passe administrateur initial (affiché une seule fois) : %s\n\n' "${line#*=}" >/dev/tty
}

# =============================================================================
# 13. GESTION SYSTEMD
# =============================================================================
unit_path() {
  printf '/etc/systemd/system/%s.service' "$AC_PANEL_SERVICE"
}

# Lanceur appartenant à root : lit la commande dans la release et l'exécute.
write_runner() {
  local target="$AC_PANEL_HOME/bin/ac-panel-run" tmp
  tmp="$(mktemp "$AC_PANEL_HOME/bin/.run.XXXXXX")"
  cat >"$tmp" <<'RUNNER'
#!/usr/bin/env bash
# Généré par setup.sh. Usage : ac-panel-run start|migrate <release>
set -euo pipefail
action="$1"
release="$(readlink -f -- "$2")"
case "$action" in start | migrate) ;; *) exit 2 ;; esac
mapfile -t argv <"$release/meta/$action.argv"
extra_path="$(<"$release/meta/path")"
export PATH="${extra_path:+$extra_path:}/usr/local/bin:/usr/bin:/bin"
cd -- "$(<"$release/meta/workdir")"
exec "${argv[@]}"
RUNNER
  chmod 0755 -- "$tmp"
  mv -fT -- "$tmp" "$target"
}

render_unit() {
  local home_protection=true key game directive=ReadOnlyPaths
  for key in "${GAME_PATH_KEYS[@]}"; do
    case "${!key}" in /home/* | /root/*) home_protection=read-only ;; esac
  done
  cat <<UNIT
$UNIT_MARKER
# Personnalisation : utilisez « systemctl edit $AC_PANEL_SERVICE », jamais ce fichier.
[Unit]
Description=Assetto Corsa Web Panel
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=300
StartLimitBurst=5
RequiresMountsFor=$AC_PANEL_HOME $AC_PANEL_DATA
UNIT
  for key in "${GAME_PATH_KEYS[@]}"; do
    if [[ -n ${!key} ]]; then printf 'RequiresMountsFor="%s"\n' "${!key//%/%%}"; fi
  done
  # AC_PANEL_HOST est affecté dynamiquement par load_settings.
  # shellcheck disable=SC2153
  cat <<UNIT

[Service]
Type=exec
User=$AC_PANEL_USER
Group=$AC_PANEL_USER
WorkingDirectory=$AC_PANEL_DATA/runtime
Environment=HOME=$AC_PANEL_DATA/runtime NODE_ENV=production PYTHONUNBUFFERED=1
Environment=HOST=$AC_PANEL_HOST PORT=$AC_PANEL_PORT AC_PANEL_DATA=$AC_PANEL_DATA
EnvironmentFile=$AC_PANEL_CONFIG/environment
ExecStart=$AC_PANEL_HOME/bin/ac-panel-run start $AC_PANEL_HOME/current
Restart=on-failure
RestartSec=5
TimeoutStopSec=30
MemoryMax=$AC_PANEL_MEMORY_MAX
TasksMax=512
LimitNOFILE=65536
StandardOutput=journal
StandardError=journal
SyslogIdentifier=$AC_PANEL_SERVICE
UMask=0027
NoNewPrivileges=true
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=$home_protection
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
LockPersonality=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
ReadWritePaths=$AC_PANEL_DATA
UNIT
  for key in "${GAME_PATH_KEYS[@]}"; do
    if [[ -z ${!key} ]]; then continue; fi
    game="${!key//%/%%}"
    # Le panel ne modifie que cfg : le reste demeure en lecture seule.
    directive=ReadOnlyPaths
    if [[ $AC_SERVER_ACCESS == rw && $key == AC_SERVER_CFG_DIR ]]; then directive=ReadWritePaths; fi
    printf 'Environment="%s=%s"\n%s="-%s"\n' "$key" "$game" "$directive" "$game"
  done
  cat <<'UNIT'

[Install]
WantedBy=multi-user.target
UNIT
}

write_unit() {
  local target tmp backup
  target="$(unit_path)"
  tmp="$WORK_DIR/unit.new"
  render_unit >"$tmp"
  if [[ -L $target ]]; then die "$EX_CONFLICT" "$target est un lien symbolique : unité masquée ou gérée ailleurs."; fi
  if [[ -f $target ]]; then
    if cmp -s -- "$tmp" "$target"; then return 0; fi
    if ! grep -qF "$UNIT_MARKER" "$target"; then
      printf -v backup '%s/unit-%(%Y%m%d_%H%M%S)T.bak' "$AC_PANEL_CONFIG" -1
      cp -- "$target" "$backup"
      warn "Unité préexistante sauvegardée dans $backup."
    fi
  fi
  install -o root -g root -m 0644 -- "$tmp" "$target"
  systemctl daemon-reload
}

service_exists() { [[ -f $(unit_path) ]]; }
service_property() { systemctl show "$AC_PANEL_SERVICE.service" --property="$1" --value 2>/dev/null; }

service_stop() {
  if service_exists; then systemctl stop "$AC_PANEL_SERVICE.service"; fi
}

service_restart() {
  systemctl reset-failed "$AC_PANEL_SERVICE.service" 2>/dev/null || true
  systemctl restart "$AC_PANEL_SERVICE.service"
}

# Exécute la migration sous l'utilisateur du panel, hors de tout secret en argument.
run_migrations() {
  if [[ ! -f $NEW_RELEASE/meta/migrate.argv ]]; then return 0; fi
  step "Exécution des migrations"
  MIGRATION_UNIT="$AC_PANEL_SERVICE-migrate-$$"
  run_logged systemd-run --quiet --wait --pipe --collect --unit="$MIGRATION_UNIT" \
    --uid="$AC_PANEL_USER" --gid="$AC_PANEL_USER" \
    --property=EnvironmentFile="$AC_PANEL_CONFIG/environment" \
    --property=NoNewPrivileges=true --property=ProtectSystem=strict \
    --property=ReadWritePaths="$AC_PANEL_DATA" --property=PrivateTmp=true \
    --setenv=HOME="$AC_PANEL_DATA/runtime" --setenv=NODE_ENV=production \
    --setenv=HOST="$AC_PANEL_HOST" --setenv=PORT="$AC_PANEL_PORT" \
    "$AC_PANEL_HOME/bin/ac-panel-run" migrate "$NEW_RELEASE" </dev/null
  MIGRATION_UNIT=""
}

# =============================================================================
# 14. HEALTHCHECK
# =============================================================================
health_url() {
  local host="$AC_PANEL_HOST"
  case "$host" in
    0.0.0.0) host=127.0.0.1 ;;
    ::) host='[::1]' ;;
    *:*) host="[$host]" ;;
  esac
  printf 'http://%s:%s%s' "$host" "$AC_PANEL_PORT" "$AC_PANEL_HEALTH_PATH"
}

# Résultat détaillé dans HEALTH_DETAIL. Aucun effet de bord.
HEALTH_DETAIL=""
health_check_once() {
  local status
  if [[ -z $AC_PANEL_PORT || -z $AC_PANEL_HEALTH_PATH ]]; then
    HEALTH_DETAIL="port ou endpoint de santé non configuré"
    return 1
  fi
  if [[ $(service_property ActiveState) != active ]]; then
    HEALTH_DETAIL="service inactif"
    return 1
  fi
  if ! port_owned_by_service; then
    HEALTH_DETAIL="le service n'écoute pas sur le port $AC_PANEL_PORT"
    return 1
  fi
  status="$(curl --silent --noproxy '*' --max-time 5 --output /dev/null --write-out '%{http_code}' "$(health_url)")" || status=000
  HEALTH_DETAIL="HTTP $status sur $AC_PANEL_HEALTH_PATH"
  [[ $status == 2* ]]
}

show_recent_logs() {
  journalctl -u "$AC_PANEL_SERVICE.service" -n 40 --no-pager -o short-iso 2>/dev/null | mask_stream >&2 || true
}

wait_healthy() {
  local deadline=$((SECONDS + AC_PANEL_HEALTHCHECK_TIMEOUT)) successes=0 restarts
  info "Attente du healthcheck (délai maximal : ${AC_PANEL_HEALTHCHECK_TIMEOUT} s)"
  while ((SECONDS < deadline)); do
    if health_check_once; then
      successes=$((successes + 1))
      if ((successes >= 2)); then
        info "Healthcheck réussi : $HEALTH_DETAIL"
        return 0
      fi
    else
      successes=0
      restarts="$(service_property NRestarts || true)"
      if [[ $(service_property ActiveState || true) == failed ]] || ((${restarts:-0} >= 3)); then
        HEALTH_DETAIL="le service s'arrête au démarrage"
        break
      fi
    fi
    sleep 2
  done
  error "Healthcheck échoué : $HEALTH_DETAIL. Derniers journaux :"
  show_recent_logs
  return 1
}

# =============================================================================
# 15. SAUVEGARDES
# =============================================================================
# Liste, séparée par des NUL, le contenu persistant (hors sauvegardes et cache).
list_data_entries() (
  cd -- "$AC_PANEL_DATA"
  find . -mindepth 1 \( -path ./backups -o -path ./logs -o -path ./runtime -o -path ./lost+found \
    -o -path './.restore-*' -o -path './.displaced-*' \) -prune -o \( -type f -o -type d -o -type l \) -print0
)

is_sqlite() {
  local magic=""
  IFS= read -r -N 15 magic <"$1" 2>/dev/null || true
  [[ $magic == "SQLite format 3" ]]
}

data_exists() {
  local entry
  while IFS= read -r -d '' entry; do
    if [[ ! -d $AC_PANEL_DATA/$entry ]]; then return 0; fi
  done < <(list_data_entries)
  return 1
}

count_databases() {
  local entry count=0
  while IFS= read -r -d '' entry; do
    if [[ -f $AC_PANEL_DATA/$entry ]] && is_sqlite "$AC_PANEL_DATA/$entry"; then count=$((count + 1)); fi
  done < <(list_data_entries)
  printf '%d' "$count"
}

backup_sqlite_files() {
  local target="$1" stage entry snapshot result index=0
  shift
  stage="$(mktemp -d "$AC_PANEL_DATA/runtime/.snapshot-XXXXXX")"
  TEMP_DIRS+=("$stage")
  chown "$AC_PANEL_USER:$AC_PANEL_USER" -- "$stage"
  for entry in "$@"; do
    index=$((index + 1))
    snapshot="$stage/$index.db"
    # « .backup » utilise l'API de sauvegarde en ligne : cohérent même en WAL.
    runuser -u "$AC_PANEL_USER" -- sqlite3 -batch -cmd '.timeout 15000' \
      "$AC_PANEL_DATA/$entry" ".backup '$snapshot'"
    result="$(runuser -u "$AC_PANEL_USER" -- sqlite3 -batch "$snapshot" 'PRAGMA integrity_check;')"
    if [[ $result != ok || -L $snapshot || ! -f $snapshot ]]; then
      die "$EX_BACKUP" "Base SQLite inaccessible ou corrompue : $entry"
    fi
    mkdir -p -- "$target/$(dirname -- "$entry")"
    cp -P -- "$snapshot" "$target/$entry"
  done
  safe_remove "$stage"
}

archive_data() {
  local target="$1" entry skip base attempt list="$WORK_DIR/data.list"
  shift
  for attempt in 1 2 3; do
    : >"$list"
    while IFS= read -r -d '' entry; do
      skip=0
      for base in "$@"; do
        case "$entry" in "$base" | "$base-wal" | "$base-shm" | "$base-journal") skip=1 ;; esac
      done
      if ((skip == 0)); then printf '%s\0' "$entry" >>"$list"; fi
    done < <(list_data_entries)
    if tar -C "$AC_PANEL_DATA" -czf "$target" --no-recursion --null --verbatim-files-from -T "$list"; then
      return 0
    fi
    warn "Des fichiers ont changé pendant la sauvegarde (tentative $attempt/3)."
    sleep 1
  done
  die "$EX_BACKUP" "Impossible d'obtenir une archive cohérente des données."
}

# $1 = type (manual|update|premigration|safety), $2 = 1 pour inclure le code.
# Résultat : LAST_BACKUP.
create_backup() {
  local kind="$1" with_code="$2" id partial release entry needed available sqlite=()
  step "Création d'une sauvegarde ($kind)" "$EX_BACKUP"
  while :; do
    printf -v id '%(%Y%m%d_%H%M%S)T' -1
    if [[ $kind != manual ]]; then id="${id}_$kind"; fi
    if [[ ! -e $AC_PANEL_DATA/backups/$id ]]; then break; fi
    sleep 1
  done
  release="$(current_release)"
  if [[ -z $release ]]; then with_code=0; fi

  needed="$(du -sm --exclude="$AC_PANEL_DATA/backups" -- "$AC_PANEL_DATA" | awk '{print $1}')"
  if ((with_code == 1)); then needed=$((needed + $(du -sm -- "$release" | awk '{print $1}'))); fi
  available="$(free_mb "$AC_PANEL_DATA")"
  if ((available < needed + 100)); then
    die "$EX_BACKUP" "Espace insuffisant pour la sauvegarde : $available Mio libres, environ $((needed + 100)) Mio nécessaires."
  fi

  partial="$AC_PANEL_DATA/backups/.partial-$id"
  mkdir -- "$partial"
  PARTIAL_BACKUP="$partial"
  mkdir -- "$partial/database"
  while IFS= read -r -d '' entry; do
    if [[ -f $AC_PANEL_DATA/$entry && ! -L $AC_PANEL_DATA/$entry ]] && is_sqlite "$AC_PANEL_DATA/$entry"; then
      sqlite+=("$entry")
    fi
  done < <(list_data_entries)
  if ((${#sqlite[@]} > 0)); then backup_sqlite_files "$partial/database/sqlite" "${sqlite[@]}"; fi
  archive_data "$partial/data.tar.gz" "${sqlite[@]}"
  tar -C "$AC_PANEL_CONFIG" -czf "$partial/config.tar.gz" \
    --exclude='./.restore-*' --exclude='./.displaced-*' .
  if ((with_code == 1)); then
    tar -C "$AC_PANEL_HOME/releases" -czf "$partial/code.tar.gz" -- "${release##*/}"
  fi

  jq -n --arg format "$BACKUP_FORMAT" --arg id "$id" --arg kind "$kind" \
    --arg created "$(date --iso-8601=seconds)" --arg script "$SCRIPT_VERSION" \
    --arg release "${release##*/}" --arg version "$(release_meta "$release" version)" \
    --arg revision "$(release_meta "$release" revision)" \
    --arg node "$(release_meta "$release" node-dist)" \
    --arg home "$AC_PANEL_HOME" --arg data "$AC_PANEL_DATA" --arg user "$AC_PANEL_USER" \
    --arg service "$AC_PANEL_SERVICE" --argjson code "$with_code" --argjson sqlite "${#sqlite[@]}" \
    '{format: $format, id: $id, kind: $kind, created_at: $created, script_version: $script,
      release: $release, version: $version, revision: $revision, node_dist: $node,
      database: {type: "sqlite", sqlite_files: $sqlite}, includes_code: ($code == 1),
      home: $home, data: $data, user: $user, service: $service}' >"$partial/manifest.json"
  (
    cd -- "$partial"
    find . -type f -print0 | sort -z | xargs -0 sha256sum -- >"$WORK_DIR/checksums"
  )
  mv -T -- "$WORK_DIR/checksums" "$partial/checksums.sha256"
  if ! verify_backup "$partial"; then die "$EX_BACKUP" "La sauvegarde créée n'est pas valide."; fi
  sync -f "$partial"
  mv -T -- "$partial" "$AC_PANEL_DATA/backups/$id"
  PARTIAL_BACKUP=""
  LAST_BACKUP="$id"
  info "Sauvegarde vérifiée : $id"
}

# Contrôle manifest, empreintes, fichiers non déclarés et lisibilité des archives.
verify_backup() {
  local dir="$1" archive declared actual
  if [[ ! -d $dir || -L $dir || ! -f $dir/manifest.json || ! -f $dir/checksums.sha256 ]]; then
    error "Sauvegarde absente ou incomplète : ${dir##*/}"
    return 1
  fi
  if [[ -n $(find "$dir" ! -type f ! -type d -print -quit) ]]; then
    error "La sauvegarde contient des fichiers spéciaux ou des liens."
    return 1
  fi
  if grep -qE '^\\?[0-9a-f]{64} [ *](/|(.*/)?\.\./)' "$dir/checksums.sha256" ||
    ! (cd -- "$dir" && sha256sum --check --strict --quiet checksums.sha256 >&2); then
    error "Empreintes invalides : sauvegarde corrompue ou modifiée."
    return 1
  fi
  declared="$(wc -l <"$dir/checksums.sha256")"
  actual="$(find "$dir" -type f ! -name checksums.sha256 ! -path "$dir/KEEP" -printf x | wc -c)"
  if ((declared != actual)); then
    error "La sauvegarde contient des fichiers non déclarés."
    return 1
  fi
  if ! jq -e --arg format "$BACKUP_FORMAT" '.format == $format' "$dir/manifest.json" >/dev/null; then
    error "Format de sauvegarde incompatible avec ce script."
    return 1
  fi
  for archive in "$dir/config.tar.gz" "$dir/data.tar.gz" "$dir/code.tar.gz"; do
    if [[ ! -f $archive && $archive == */code.tar.gz ]]; then continue; fi
    # Une archive de données vide est légitime ; une archive illisible ne l'est pas.
    if ! tar -tzf "$archive" >"$WORK_DIR/archive.list" 2>/dev/null ||
      grep -qE '^/|(^|/)\.\.(/|$)' "$WORK_DIR/archive.list"; then
      error "Archive illisible ou dangereuse : ${archive##*/}"
      return 1
    fi
  done
}

list_backups() {
  local name
  if [[ ! -d $AC_PANEL_DATA/backups ]]; then return 0; fi
  while IFS= read -r name; do
    if [[ $name =~ $BACKUP_ID_REGEX ]]; then printf '%s\n' "$name"; fi
  done < <(find "$AC_PANEL_DATA/backups" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort -r)
}

prune_backups() {
  local id count=0
  if ((AC_PANEL_BACKUP_RETENTION == 0)); then return 0; fi
  while IFS= read -r id; do
    if [[ -e $AC_PANEL_DATA/backups/$id/KEEP ]]; then continue; fi
    count=$((count + 1))
    if ((count > AC_PANEL_BACKUP_RETENTION)); then
      info "Suppression de l'ancienne sauvegarde $id"
      safe_remove "$AC_PANEL_DATA/backups/$id" || warn "Sauvegarde $id non supprimée."
    fi
  done < <(list_backups)
}

cmd_backup() {
  check_system
  install_packages "${BASE_PACKAGES[@]}"
  if [[ ! -d $AC_PANEL_CONFIG || ! -d $AC_PANEL_DATA/backups ]] || ! getent passwd "$AC_PANEL_USER" >/dev/null; then
    die "$EX_PREREQ" "Aucune installation du panel à sauvegarder."
  fi
  create_backup manual "$OPT_WITH_CODE"
  prune_backups
  printf '%s\n' "$LAST_BACKUP"
}

# =============================================================================
# 16. RESTAURATIONS
# =============================================================================
# Les fonctions de restauration retournent un code au lieu de quitter : elles
# servent aussi pendant un rollback.
is_kept_entry() {
  local root="$1" name="$2"
  case "$name" in .restore-* | .displaced-*) return 0 ;; esac
  if [[ $root == "$AC_PANEL_DATA" ]]; then
    case "$name" in backups | logs | runtime | lost+found) return 0 ;; esac
  fi
  return 1
}

move_entries() {
  local from="$1" to="$2" root="$3" entry name entries=()
  mapfile -d '' -t entries < <(find "$from" -mindepth 1 -maxdepth 1 -print0)
  for entry in "${entries[@]}"; do
    name="${entry##*/}"
    if is_kept_entry "$root" "$name"; then continue; fi
    if [[ -e $to/$name || -L $to/$name ]]; then
      error "Conflit pendant l'échange : $to/$name existe déjà."
      return 1
    fi
    mv -T -- "$entry" "$to/$name" || return 1
  done
}

# Remplace le contenu de $1 par celui de $2 ; l'ancien contenu est mis de côté.
swap_in() {
  local root="$1" staged="$2" displaced
  displaced="$(mktemp -d "$root/.displaced-XXXXXX")" || return 1
  SWAP_ROOTS+=("$root")
  SWAP_STAGED[$root]="$staged"
  SWAP_DISPLACED[$root]="$displaced"
  SWAP_PHASE[$root]=out
  move_entries "$root" "$displaced" "$root" || return 1
  SWAP_PHASE[$root]=in
  move_entries "$staged" "$root" "$root"
}

undo_swaps() {
  local root status=0
  for root in "${SWAP_ROOTS[@]}"; do
    if [[ ${SWAP_PHASE[$root]} == in ]] && ! move_entries "$root" "${SWAP_STAGED[$root]}" "$root"; then
      status=1
      continue
    fi
    if move_entries "${SWAP_DISPLACED[$root]}" "$root" "$root"; then
      rmdir -- "${SWAP_DISPLACED[$root]}" || true
    else
      status=1
    fi
  done
  if ((status != 0)); then error "Données d'origine conservées dans les dossiers .displaced-* : intervention manuelle requise."; fi
  SWAP_ROOTS=()
  return "$status"
}

commit_swaps() {
  local root
  for root in "${SWAP_ROOTS[@]}"; do
    safe_remove "${SWAP_DISPLACED[$root]}" || warn "Dossier temporaire conservé : ${SWAP_DISPLACED[$root]}"
  done
  SWAP_ROOTS=()
}

apply_data() {
  local dir="$AC_PANEL_DATA/backups/$1" stage
  stage="$(mktemp -d "$AC_PANEL_DATA/.restore-XXXXXX")" || return 1
  TEMP_DIRS+=("$stage")
  tar -xzf "$dir/data.tar.gz" -C "$stage" --no-same-owner || return 1
  if [[ -d $dir/database/sqlite ]]; then
    cp -R --no-dereference -- "$dir/database/sqlite/." "$stage/" || return 1
  fi
  chown -Rh "$AC_PANEL_USER:$AC_PANEL_USER" -- "$stage" || return 1
  swap_in "$AC_PANEL_DATA" "$stage"
}

apply_config() {
  local dir="$AC_PANEL_DATA/backups/$1" stage key value
  stage="$(mktemp -d "$AC_PANEL_CONFIG/.restore-XXXXXX")" || return 1
  TEMP_DIRS+=("$stage")
  tar -xzf "$dir/config.tar.gz" -C "$stage" || return 1
  chown root:root -- "$stage" && chmod 0700 -- "$stage" || return 1
  if [[ -L $stage/setup.conf || -L $stage/environment || -L $stage/secrets ]]; then
    error "La configuration sauvegardée contient des liens symboliques inattendus."
    return 1
  fi
  if [[ -f $stage/setup.conf ]]; then
    for key in AC_PANEL_HOME AC_PANEL_DATA AC_PANEL_USER AC_PANEL_SERVICE; do
      value="$(sed -n "s/^$key=//p" "$stage/setup.conf")"
      if [[ $value != "${!key}" ]]; then
        error "La sauvegarde utilise une autre valeur de $key ($value)."
        return 1
      fi
    done
  fi
  swap_in "$AC_PANEL_CONFIG" "$stage"
}

# Rend disponible sur disque la release $2 de la sauvegarde $1.
restore_code() {
  local dir="$AC_PANEL_DATA/backups/$1" name="$2" target="$AC_PANEL_HOME/releases/$2" stage node
  if [[ ! -f $target/meta/start.argv ]]; then
    stage="$(mktemp -d "$AC_PANEL_HOME/releases/.restore-XXXXXX")"
    TEMP_DIRS+=("$stage")
    tar -xzf "$dir/code.tar.gz" -C "$stage" --no-same-owner
    if [[ ! -f $stage/$name/meta/start.argv || -L $stage/$name ]]; then
      die "$EX_BACKUP" "L'archive de code ne contient pas la release attendue."
    fi
    chown -Rh "root:$AC_PANEL_USER" -- "$stage/$name"
    chmod -R u=rwX,g=rX,o= -- "$stage/$name"
    if [[ -e $target ]]; then safe_remove "$target"; fi
    mv -T -- "$stage/$name" "$target"
  fi
  node="$(release_meta "$target" node-dist)"
  if [[ -n $node && ! -x $AC_PANEL_HOME/runtimes/$node/bin/node ]]; then
    if [[ ! $node =~ ^node-(v[0-9]+\.[0-9]+\.[0-9]+)-linux-x64$ ]]; then
      die "$EX_BACKUP" "Runtime Node.js inconnu dans la sauvegarde."
    fi
    install_private_node "${BASH_REMATCH[1]}"
  fi
}

select_backup() {
  local ids=() index choice
  if [[ -n $OPT_BACKUP ]]; then return 0; fi
  mapfile -t ids < <(list_backups)
  if ((${#ids[@]} == 0)); then die "$EX_BACKUP" "Aucune sauvegarde disponible."; fi
  if ! is_interactive || ((OPT_YES == 1)); then
    die "$EX_USAGE" "Précisez --backup ID. Plus récente : ${ids[0]}"
  fi
  printf '\nSauvegardes disponibles :\n' >&2
  for index in "${!ids[@]}"; do printf '  [%d] %s\n' "$((index + 1))" "${ids[$index]}" >&2; done
  read -r -p "Numéro (vide pour annuler) : " choice || choice=""
  if [[ -z $choice ]]; then
    info "Restauration annulée."
    exit 0
  fi
  if [[ ! $choice =~ ^[1-9][0-9]{0,4}$ ]] || ((choice > ${#ids[@]})); then
    die "$EX_USAGE" "Choix invalide."
  fi
  OPT_BACKUP="${ids[$((choice - 1))]}"
}

cmd_restore() {
  local dir manifest key target="" release
  check_system
  install_packages "${BASE_PACKAGES[@]}"
  select_backup
  dir="$AC_PANEL_DATA/backups/$OPT_BACKUP"
  step "Vérification de la sauvegarde $OPT_BACKUP" "$EX_BACKUP"
  if ! verify_backup "$dir"; then die "$EX_BACKUP" "Restauration refusée : sauvegarde invalide."; fi
  manifest="$dir/manifest.json"
  for key in HOME DATA USER SERVICE; do
    local setting="AC_PANEL_$key"
    if [[ $(jq -r --arg key "${key,,}" '.[$key]' "$manifest") != "${!setting}" ]]; then
      die "$EX_BACKUP" "Sauvegarde incompatible : $setting diffère de l'installation actuelle."
    fi
  done
  PREVIOUS_RELEASE="$(current_release)"
  release="$(jq -r '.release // empty' "$manifest")"
  if ((OPT_DATA_ONLY == 0)) && [[ -n $release ]]; then
    if [[ ! $release =~ ^[0-9]{8}_[0-9]{6}-[0-9a-f]{12}$ ]]; then
      die "$EX_BACKUP" "Identifiant de release invalide dans le manifest."
    fi
    if [[ ! -f $AC_PANEL_HOME/releases/$release/meta/start.argv && ! -f $dir/code.tar.gz ]]; then
      die "$EX_BACKUP" "La version $release n'est plus disponible et la sauvegarde ne contient pas le code. --data-only conserve le code actuel, sans garantie de compatibilité des données."
    fi
    target="$AC_PANEL_HOME/releases/$release"
  else
    target="$PREVIOUS_RELEASE"
    if ((OPT_DATA_ONLY == 1)) && [[ ${target##*/} != "$release" ]]; then
      warn "Les données proviennent d'une autre version du panel : leur compatibilité n'est pas garantie."
    fi
  fi
  if ! confirm "Remplacer l'état actuel du panel par la sauvegarde $OPT_BACKUP ?"; then
    info "Restauration annulée."
    return 0
  fi

  ensure_user
  ensure_directories
  create_backup safety 1
  SAFETY_BACKUP="$LAST_BACKUP"
  save_unit
  operation_begin restore "$SAFETY_BACKUP"
  ROLLBACK_KIND=restore
  step "Restauration de la sauvegarde $OPT_BACKUP" "$EX_BACKUP"
  if [[ -n $target && $target != "$PREVIOUS_RELEASE" ]]; then restore_code "$OPT_BACKUP" "$release"; fi
  service_stop
  apply_data "$OPT_BACKUP"
  apply_config "$OPT_BACKUP"
  read_settings_file force
  validate_settings
  ensure_directories
  build_mask_file
  if [[ -n $target ]]; then
    switch_release "$target"
    write_runner
    write_unit
    systemctl enable "$AC_PANEL_SERVICE.service" 2>/dev/null
    step "Démarrage du service restauré" "$EX_HEALTH"
    service_restart
    if ! wait_healthy; then die "$EX_HEALTH" "Le panel restauré ne répond pas."; fi
  else
    warn "Aucun code installé : données restaurées, lancez « install » pour déployer le panel."
  fi
  ROLLBACK_KIND=""
  commit_swaps
  operation_end
  info "Restauration réussie. État précédent conservé dans la sauvegarde $SAFETY_BACKUP."
}

# =============================================================================
# 17. ROLLBACK
# =============================================================================
# Appelées depuis cleanup : aucune ne doit quitter le script.

save_unit() {
  if service_exists; then cp -- "$(unit_path)" "$WORK_DIR/unit.prev"; fi
}

restore_unit() {
  if [[ -f $WORK_DIR/unit.prev ]]; then
    install -o root -g root -m 0644 -- "$WORK_DIR/unit.prev" "$(unit_path)"
  elif service_exists; then
    systemctl disable "$AC_PANEL_SERVICE.service" 2>/dev/null
    rm -f -- "$(unit_path)"
  fi
  systemctl daemon-reload
}

keep_backup() {
  if [[ -n $1 && -d $AC_PANEL_DATA/backups/$1 ]]; then : >"$AC_PANEL_DATA/backups/$1/KEEP"; fi
}

# Annule les effets d'une migration à partir de la copie faite service arrêté.
revert_migration() {
  if [[ -n $MIGRATION_UNIT ]]; then systemctl stop "$MIGRATION_UNIT.service" 2>/dev/null; fi
  if [[ -z $MIGRATION_BACKUP ]]; then return 0; fi
  keep_backup "$MIGRATION_BACKUP"
  warn "Restauration des données d'avant migration ($MIGRATION_BACKUP)."
  if apply_data "$MIGRATION_BACKUP"; then
    commit_swaps
  else
    undo_swaps
    error "Données non restaurées : utilisez « restore --backup $MIGRATION_BACKUP »."
    return 1
  fi
}

restart_previous() {
  if [[ -z $PREVIOUS_RELEASE ]]; then
    if [[ -L $AC_PANEL_HOME/current ]]; then rm -f -- "$AC_PANEL_HOME/current"; fi
    warn "Aucune version précédente à redémarrer."
    return 0
  fi
  switch_release "$PREVIOUS_RELEASE" || return 1
  service_restart || return 1
  wait_healthy
}

rollback_install() {
  warn "Annulation de l'installation (configuration, secrets et données conservés)."
  service_stop
  revert_migration
  restore_unit
  if [[ -L $AC_PANEL_HOME/current ]]; then rm -f -- "$AC_PANEL_HOME/current"; fi
  operation_end
}

rollback_update() {
  local failed=0
  warn "Rollback vers ${PREVIOUS_RELEASE##*/}"
  keep_backup "$SAFETY_BACKUP"
  service_stop
  revert_migration || failed=1
  read_settings_file force
  restore_unit
  restart_previous || failed=1
  if ((failed == 0)); then
    operation_end
    info "Rollback réussi : la version précédente fonctionne."
  else
    error "Rollback incomplet : intervention requise. Sauvegarde conservée : $SAFETY_BACKUP"
  fi
}

rollback_restore() {
  local failed=0
  warn "Retour à l'état antérieur à la restauration."
  keep_backup "$SAFETY_BACKUP"
  service_stop
  undo_swaps || failed=1
  read_settings_file force
  restore_unit
  restart_previous || failed=1
  if ((failed == 0)); then
    operation_end
    info "État précédent rétabli."
  else
    error "Retour arrière incomplet. Sauvegarde de sécurité conservée : $SAFETY_BACKUP"
  fi
}

# =============================================================================
# 18. INSTALLATION
# =============================================================================
# Déploiement transactionnel commun à install et update.
deploy() {
  local command
  require_source
  resolve_remote_revision
  PREVIOUS_RELEASE="$(current_release)"
  if [[ -n $PREVIOUS_RELEASE ]]; then
    if health_check_once; then
      info "Service actuel opérationnel ($HEALTH_DETAIL)."
      # Un paramètre modifié (chemins du jeu, port...) change l'unité systemd et
      # impose donc un redéploiement, même à version identique.
      if ((OPT_FORCE == 0)) && [[ $(release_meta "$PREVIOUS_RELEASE" revision) == "$REMOTE_REVISION" ]] &&
        render_unit | cmp -s -- - "$(unit_path)"; then
        info "Le panel est déjà à jour. Utilisez --force pour le reconstruire."
        return 0
      fi
    else
      warn "Le service actuel n'est pas opérationnel : $HEALTH_DETAIL."
    fi
  fi
  if [[ -n $PREVIOUS_RELEASE ]] || data_exists; then
    create_backup update 1
    SAFETY_BACKUP="$LAST_BACKUP"
  fi
  prepare_release
  configure_environment
  check_port

  if [[ -f $NEW_RELEASE/meta/migrate.argv ]]; then
    command="$(tr '\n' ' ' <"$NEW_RELEASE/meta/migrate.argv")"
    info "Migration prévue : $command"
    if ! confirm "Exécuter cette migration (une sauvegarde sera faite juste avant) ?"; then
      die "$EX_GENERAL" "Migration refusée : déploiement annulé, version actuelle inchangée."
    fi
  fi

  save_unit
  operation_begin "$COMMAND" "$SAFETY_BACKUP"
  if [[ -n $PREVIOUS_RELEASE ]]; then ROLLBACK_KIND=update; else ROLLBACK_KIND=install; fi
  write_runner
  if [[ -f $NEW_RELEASE/meta/migrate.argv ]]; then
    service_stop
    create_backup premigration 0
    MIGRATION_BACKUP="$LAST_BACKUP"
    run_migrations
  fi
  step "Activation de la nouvelle version"
  switch_release "$NEW_RELEASE"
  write_unit
  systemctl enable "$AC_PANEL_SERVICE.service" 2>/dev/null
  step "Démarrage et vérification du service" "$EX_HEALTH"
  service_restart
  if ! wait_healthy; then die "$EX_HEALTH" "La nouvelle version ne répond pas."; fi

  step "Validation du déploiement"
  save_settings
  date --iso-8601=seconds >"$NEW_RELEASE/meta/deployed-at"
  ROLLBACK_KIND=""
  INCOMPLETE_RELEASE=""
  operation_end
  prune_releases
  prune_backups
  info "Version active : $(release_meta "$NEW_RELEASE" version) (${REMOTE_REVISION:0:12})"
  if [[ $(count_databases) == 0 ]]; then
    warn "Aucune base SQLite dans $AC_PANEL_DATA. Configurez l'application pour l'enregistrer dans $AC_PANEL_DATA/database, sinon elle ne sera pas sauvegardée."
  fi
}

prepare_host() {
  check_system
  install_packages "${BASE_PACKAGES[@]}"
  ensure_user
  ensure_directories
}

cmd_install() {
  info "Installation démarrée (setup.sh $SCRIPT_VERSION)"
  if [[ -n $(current_release) ]]; then
    warn "Le panel est déjà installé : vérification et mise à niveau, sans perte de configuration."
  fi
  require_game_paths
  if ! confirm "Installer le panel dans $AC_PANEL_HOME (données : $AC_PANEL_DATA) ?"; then
    info "Installation annulée."
    return 0
  fi
  prepare_host
  ensure_game_access
  deploy
  show_admin_password
  info "Panel accessible sur $AC_PANEL_HOST:$AC_PANEL_PORT"
  if [[ $AC_PANEL_HOST != 127.* && $AC_PANEL_HOST != ::1 ]]; then
    warn "Le panel écoute hors de la boucle locale sans HTTPS. Placez-le derrière un reverse proxy TLS."
  else
    info "Accès distant : reverse proxy HTTPS ou tunnel SSH. Le pare-feu n'a pas été modifié."
  fi
}

# =============================================================================
# 19. MISE À JOUR
# =============================================================================
cmd_update() {
  if [[ -z $(current_release) ]]; then
    die "$EX_PREREQ" "Le panel n'est pas installé. Lancez d'abord « install »."
  fi
  require_game_paths
  if ! confirm "Mettre à jour le panel ?"; then
    info "Mise à jour annulée."
    return 0
  fi
  prepare_host
  ensure_game_access
  deploy
}

# =============================================================================
# 20. DÉSINSTALLATION
# =============================================================================
purge_user() {
  if ! getent passwd "$AC_PANEL_USER" >/dev/null; then return 0; fi
  if (($(id -u -- "$AC_PANEL_USER") == 0 || $(id -u -- "$AC_PANEL_USER") >= 1000)); then
    warn "$AC_PANEL_USER n'est pas un compte système : conservé."
    return 0
  fi
  userdel -- "$AC_PANEL_USER"
  if getent group "$AC_PANEL_USER" >/dev/null; then
    groupdel -- "$AC_PANEL_USER" || warn "Groupe $AC_PANEL_USER conservé (encore utilisé)."
  fi
}

cmd_uninstall() {
  local answer path unit
  unit="$(unit_path)"
  if service_exists && ! grep -qF "$UNIT_MARKER" "$unit"; then
    die "$EX_CONFLICT" "$unit n'a pas été créé par ce script : désinstallation refusée."
  fi
  if ((OPT_PURGE == 1)); then
    warn "PURGE : code, configuration, secrets, bases locales et sauvegardes du panel seront supprimés définitivement."
    warn "Le serveur Assetto Corsa n'est pas concerné."
  fi
  if ! confirm "Désinstaller le panel ?"; then
    info "Désinstallation annulée."
    return 0
  fi
  if ((OPT_PURGE == 1 && OPT_YES == 0)); then
    read -r -p "Seconde confirmation, saisissez PURGE : " answer || answer=""
    if [[ $answer != PURGE ]]; then
      info "Purge annulée, rien n'a été supprimé."
      return 0
    fi
  fi
  # Toutes les suppressions sont validées avant d'effectuer la première.
  step "Contrôle des chemins à supprimer" "$EX_CONFLICT"
  can_remove "$AC_PANEL_HOME" root
  if ((OPT_PURGE == 1)); then
    can_remove "$AC_PANEL_DATA" root
    can_remove "$AC_PANEL_CONFIG" root
  fi

  step "Arrêt et suppression du service"
  info "État du service : $(service_property ActiveState || true)"
  if service_exists; then
    systemctl stop "$AC_PANEL_SERVICE.service"
    systemctl disable "$AC_PANEL_SERVICE.service" 2>/dev/null
    rm -f -- "$unit"
    systemctl daemon-reload
    systemctl reset-failed "$AC_PANEL_SERVICE.service" 2>/dev/null || true
  fi
  if [[ -d $unit.d ]]; then warn "Personnalisations systemd conservées : $unit.d"; fi

  step "Suppression du code du panel"
  safe_remove "$AC_PANEL_HOME" root
  if ((OPT_PURGE == 1)); then
    step "Suppression des données et de la configuration"
    for path in "$AC_PANEL_DATA" "$AC_PANEL_CONFIG"; do safe_remove "$path" root; done
    purge_user
    info "Purge terminée. Journal conservé : $LOG_FILE"
  else
    info "Désinstallation terminée. Conservés : $AC_PANEL_DATA, $AC_PANEL_CONFIG et l'utilisateur $AC_PANEL_USER."
  fi
}

# =============================================================================
# 21. STATUT
# =============================================================================
cmd_status() {
  local release code=0 api last user=absent address="$AC_PANEL_HOST" databases=0
  release="$(current_release)"
  if getent passwd "$AC_PANEL_USER" >/dev/null; then user="$AC_PANEL_USER"; fi
  if [[ -z $release ]] || ! service_exists; then
    code="$EX_PREREQ"
    api="panel non installé"
  elif health_check_once; then
    api="OK ($HEALTH_DETAIL)"
  else
    code="$EX_HEALTH"
    api="ERREUR ($HEALTH_DETAIL)"
  fi
  if [[ -d $AC_PANEL_DATA ]]; then databases="$(count_databases)"; fi
  last="$(list_backups | sed -n 1p)"
  cat <<STATUS
=========================================
 AC PANEL - STATUS
=========================================

Version : $(release_meta "$release" version) ($(release_meta "$release" revision | cut -c1-12))
État du service : $(service_property ActiveState || true)
Démarrage automatique : $(service_property UnitFileState || true)
Utilisateur système : $user
Adresse d'écoute : $address
Port : ${AC_PANEL_PORT:-non configuré}
API : $api
Base de données : SQLite, $databases fichier(s)
Dossier AssettoServer : ${AC_SERVER_DIR:-non configuré}
Dossier cfg : ${AC_SERVER_CFG_DIR:-non configuré}
Dossier content : ${AC_SERVER_CONTENT_DIR:-non configuré}
Espace disque : $(free_mb "$AC_PANEL_DATA") Mio libres
Dernière sauvegarde : ${last:-aucune}
Dernière mise à jour : $(release_meta "$release" deployed-at)

=========================================
STATUS
  return "$code"
}

# =============================================================================
# 22. REDÉMARRAGE
# =============================================================================
cmd_restart() {
  if ! service_exists || [[ -z $(current_release) ]]; then
    die "$EX_PREREQ" "Le service $AC_PANEL_SERVICE n'est pas installé."
  fi
  info "État avant redémarrage : $(service_property ActiveState)"
  step "Redémarrage du service" "$EX_HEALTH"
  service_restart
  if ! wait_healthy; then die "$EX_HEALTH" "Service redémarré, mais l'API ne répond pas."; fi
}

# =============================================================================
# 23. LOGS
# =============================================================================
cmd_logs() {
  local args=(-u "$AC_PANEL_SERVICE.service" -n "$OPT_LINES" --no-pager -o short-iso)
  if ! command -v journalctl >/dev/null 2>&1; then
    die "$EX_PREREQ" "journalctl est indisponible."
  fi
  if ((OPT_ERRORS == 1)); then args+=(--grep='error|erreur|exception|fatal|failed' --case-sensitive=false); fi
  if ((OPT_FOLLOW == 1)); then
    args+=(--follow)
    # Ctrl+C est la façon normale de quitter le suivi.
    trap 'exit 0' INT
  fi
  # journalctl retourne 1 si le filtre ne trouve rien.
  journalctl "${args[@]}" | mask_stream || info "Aucune entrée correspondante."
}

# =============================================================================
# 24. DIAGNOSTIC
# =============================================================================
DOCTOR_ERRORS=0
report() {
  if [[ $1 == ERROR ]]; then DOCTOR_ERRORS=$((DOCTOR_ERRORS + 1)); fi
  printf '[%s] %s\n' "$1" "$2"
}

doctor_permissions() {
  local spec path expected actual bad=0
  for spec in \
    "$AC_PANEL_HOME|root:root 755" \
    "$AC_PANEL_DATA|root:$AC_PANEL_USER 750" \
    "$AC_PANEL_DATA/backups|root:root 700" \
    "$AC_PANEL_DATA/database|$AC_PANEL_USER:$AC_PANEL_USER 750" \
    "$AC_PANEL_CONFIG|root:$AC_PANEL_USER 750" \
    "$AC_PANEL_CONFIG/environment|root:root 600" \
    "$AC_PANEL_CONFIG/setup.conf|root:root 600"; do
    path="${spec%|*}"
    expected="${spec#*|}"
    actual="$(stat -c '%U:%G %a' -- "$path" 2>/dev/null || printf 'absent')"
    if [[ $actual != "$expected" ]]; then
      report ERROR "Permissions de $path : $actual (attendu : $expected)"
      bad=1
    fi
  done
  if ((bad == 0)); then report OK "Permissions"; fi
}

doctor_databases() {
  local entry count=0 result
  if ! command -v sqlite3 >/dev/null 2>&1 || ! getent passwd "$AC_PANEL_USER" >/dev/null || [[ ! -d $AC_PANEL_DATA ]]; then
    report WARN "Bases SQLite non vérifiables"
    return 0
  fi
  while IFS= read -r -d '' entry; do
    if [[ ! -f $AC_PANEL_DATA/$entry ]] || ! is_sqlite "$AC_PANEL_DATA/$entry"; then continue; fi
    count=$((count + 1))
    result="$(runuser -u "$AC_PANEL_USER" -- sqlite3 -batch -readonly -cmd '.timeout 5000' \
      "$AC_PANEL_DATA/$entry" 'PRAGMA quick_check;' 2>/dev/null || true)"
    if [[ $result == ok ]]; then
      report OK "Base SQLite ${entry#./}"
    else
      report ERROR "Base SQLite inaccessible ou corrompue : ${entry#./}"
    fi
  done < <(list_data_entries)
  if ((count == 0)); then
    report WARN "Aucune base SQLite dans $AC_PANEL_DATA : vérifiez que l'application l'y enregistre, sinon elle n'est pas sauvegardée"
  fi
}

cmd_doctor() {
  local tool missing=() release last age available node key value
  if os_supported; then report OK "OS compatible : $OS_LABEL"; else report ERROR "OS non pris en charge : $OS_LABEL"; fi
  if [[ $(uname -m) == x86_64 ]]; then report OK "Architecture x86_64"; else report ERROR "Architecture $(uname -m)"; fi
  report OK "Bash $BASH_VERSION"
  if [[ -d /run/systemd/system ]]; then report OK "systemd"; else report ERROR "systemd inactif"; fi
  for tool in curl wget git jq tar gzip unzip openssl flock sha256sum find ss sqlite3; do
    if ! command -v "$tool" >/dev/null 2>&1; then missing+=("$tool"); fi
  done
  if ((${#missing[@]} == 0)); then report OK "Dépendances"; else report ERROR "Dépendances manquantes : $(
    IFS=' '
    printf '%s' "${missing[*]}"
  )"; fi

  release="$(current_release)"
  if [[ -z $release ]]; then
    report ERROR "Aucune version active du panel"
  else
    report OK "Version active : ${release##*/}"
    if [[ $(release_meta "$release" runtime) == python ]]; then
      report OK "$(python3 --version 2>&1 || printf 'Python introuvable')"
    else
      node="$(release_meta "$release" node-dist)"
      node="${node:+$AC_PANEL_HOME/runtimes/$node/bin/node}"
      if value="$("${node:-node}" --version 2>/dev/null)"; then report OK "Node.js $value"; else report ERROR "Node.js introuvable"; fi
    fi
  fi
  if ! getent passwd "$AC_PANEL_USER" >/dev/null; then
    report ERROR "Utilisateur système $AC_PANEL_USER absent"
  elif [[ -n $(privileged_groups) ]]; then
    report ERROR "$AC_PANEL_USER appartient à un groupe privilégié"
  else
    report OK "Utilisateur système"
  fi
  doctor_permissions

  if ! service_exists; then
    report ERROR "Unité systemd absente"
  elif [[ $(service_property ActiveState) == active ]]; then
    report OK "Service actif"
  else
    report ERROR "Service $(service_property ActiveState || true)"
  fi
  if [[ $(service_property UnitFileState || true) != enabled ]]; then report WARN "Démarrage automatique désactivé"; fi
  if [[ -n $AC_PANEL_PORT ]]; then
    if port_owned_by_service; then
      report OK "Port $AC_PANEL_PORT utilisé par le panel"
    elif [[ -n $(port_listeners || true) ]]; then
      report ERROR "Port $AC_PANEL_PORT occupé par un autre programme"
    else
      report WARN "Port $AC_PANEL_PORT sans écoute"
    fi
  fi
  if health_check_once; then report OK "API Healthcheck : $HEALTH_DETAIL"; else report ERROR "API Healthcheck : $HEALTH_DETAIL"; fi
  doctor_databases

  if [[ -f $AC_PANEL_CONFIG/environment ]]; then
    for key in HOST PORT; do
      value="$(sed -nE "s/^$key=[\"']?([^\"']*)[\"']?$/\1/p" "$AC_PANEL_CONFIG/environment" | tail -n 1)"
      tool="AC_PANEL_$key"
      if [[ -n $value && $value != "${!tool}" ]]; then
        report ERROR "$key diffère entre environment ($value) et setup.conf (${!tool})"
      fi
    done
  fi
  available="$(free_mb "$AC_PANEL_DATA")"
  if ((available < AC_PANEL_MIN_FREE_MB)); then report WARN "Espace disque faible : $available Mio"; else report OK "Espace disque : $available Mio"; fi

  last="$(list_backups | sed -n 1p)"
  if [[ -z $last ]]; then
    report WARN "Aucune sauvegarde"
  elif ! command -v jq >/dev/null 2>&1; then
    report WARN "Sauvegarde $last non vérifiable (jq absent)"
  elif verify_backup "$AC_PANEL_DATA/backups/$last" 2>/dev/null; then
    age=$((($(date +%s) - $(stat -c %Y -- "$AC_PANEL_DATA/backups/$last/manifest.json")) / 86400))
    if ((age > 30)); then report WARN "Dernière sauvegarde âgée de $age jours"; else report OK "Dernière sauvegarde intègre : $last"; fi
  else
    report ERROR "Dernière sauvegarde corrompue : $last"
  fi
  if [[ -f $AC_PANEL_DATA/backups/.operation ]]; then report WARN "Une opération précédente ne s'est pas terminée correctement"; fi
  if [[ -n $AC_PANEL_REPOSITORY ]] && command -v git >/dev/null 2>&1; then
    if timeout 20 env GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND='ssh -o BatchMode=yes' \
      git ls-remote --exit-code -- "$AC_PANEL_REPOSITORY" HEAD >/dev/null 2>&1; then
      report OK "Dépôt Git joignable"
    else
      report WARN "Dépôt Git injoignable"
    fi
  fi
  value=0
  for key in "${GAME_PATH_KEYS[@]}"; do
    if [[ -z ${!key} ]]; then
      report ERROR "$key non configuré"
      value=1
    elif check_game_path "$key" "${!key}"; then
      report OK "$key : ${!key}"
    else
      report ERROR "$key : $GAME_PATH_ERROR"
      value=1
    fi
  done
  if ((value == 0)) && getent passwd "$AC_PANEL_USER" >/dev/null; then
    if game_accessible AC_SERVER_CFG_DIR "$AC_SERVER_ACCESS" && game_accessible AC_SERVER_CONTENT_DIR ro; then report OK "Accès au serveur de jeu ($AC_SERVER_ACCESS)"; else report WARN "Accès au serveur de jeu incomplet pour $AC_PANEL_USER"; fi
  fi
  if ((DOCTOR_ERRORS > 0)); then
    printf '\n%d erreur(s) détectée(s).\n' "$DOCTOR_ERRORS"
    return "$EX_GENERAL"
  fi
}

# =============================================================================
# 25. MENU INTERACTIF
# =============================================================================
# Chaque action s'exécute dans un processus distinct : une erreur ou Ctrl+C
# ramène au menu, avec ses propres nettoyages et rollback.
menu_action() {
  local code=0
  trap ':' INT
  "$BASH" "$SCRIPT_PATH" "$@" || code=$?
  trap 'handle_interrupt 130' INT
  if ((code != 0)); then printf '\nOpération terminée avec le code %d.\n' "$code" >&2; fi
  read -r -p "Entrée pour revenir au menu... " _ || exit 0
}

show_menu() {
  local choice answer
  while :; do
    cat <<'MENU'

=========================================
       ASSETTO CORSA WEB PANEL
=========================================

[1] Installer le panel
[2] Mettre à jour le panel
[3] Désinstaller le panel
[4] Afficher le statut
[5] Redémarrer le service
[6] Consulter les logs
[7] Créer une sauvegarde
[8] Restaurer une sauvegarde
[9] Diagnostic système
[0] Quitter

MENU
    read -r -p "Votre choix : " choice || exit 0
    case "$choice" in
      1) menu_action install ;;
      2) menu_action update ;;
      3)
        read -r -p "Supprimer aussi données, secrets et sauvegardes ? [o/N] " answer || exit 0
        if [[ $answer =~ ^[oOyY] ]]; then menu_action uninstall --purge; else menu_action uninstall; fi
        ;;
      4) menu_action status ;;
      5) menu_action restart ;;
      6) menu_action logs ;;
      7) menu_action backup ;;
      8) menu_action restore ;;
      9) menu_action doctor ;;
      0) return 0 ;;
      *) printf 'Choix invalide : saisissez un chiffre de 0 à 9.\n' >&2 ;;
    esac
  done
}

# =============================================================================
# 26. PARSING CLI
# =============================================================================
usage() {
  cat <<'USAGE'
Usage : sudo bash setup.sh [COMMANDE] [OPTIONS]

Sans commande : menu interactif.

Commandes :
  install     Installer le panel, ou réparer et mettre à niveau l'existant
  update      Mettre à jour, avec sauvegarde et rollback automatique
  uninstall   Désinstaller en conservant données et configuration
  status      Afficher l'état du panel
  restart     Redémarrer et vérifier l'API
  logs        Afficher les journaux
  backup      Créer une sauvegarde
  restore     Restaurer une sauvegarde
  doctor      Lancer un diagnostic non destructif

Options générales :
  -y, --yes : accepter les confirmations (implique --non-interactive)
  --non-interactive : ne jamais poser de question
  --debug : journalisation détaillée
  -h, --help : afficher cette aide
  --version : afficher la version

Options par commande :
  install, update --force : reconstruire même si la version est identique
  uninstall --purge : supprimer aussi données, secrets et sauvegardes
  logs [--follow] [--lines N] [--errors] : suivre, limiter ou filtrer
  backup --with-code : inclure le code déployé
  restore --backup ID : choisir la sauvegarde
  restore --data-only : garder le code actuel

Variables principales (liste complète en section 3 du script) :
  Source Git : AC_PANEL_REPOSITORY, AC_PANEL_BRANCH
  Source archive : AC_PANEL_RELEASE_URL, AC_PANEL_RELEASE_SHA256
  AC_PANEL_START_CMD, AC_PANEL_HEALTH_PATH, AC_PANEL_PORT

Chemins du serveur de jeu, obligatoires (demandés en mode interactif) :
  AC_SERVER_DIR : dossier contenant l'exécutable AssettoServer
  AC_SERVER_CFG_DIR : dossier contenant server_cfg.ini et entry_list.ini
  AC_SERVER_CONTENT_DIR : dossier contenant cars et tracks
  AC_SERVER_ACCESS : ro (défaut) ou rw

Exemple :
  sudo AC_PANEL_REPOSITORY=URL AC_PANEL_HEALTH_PATH=/chemin \
    AC_SERVER_DIR=/chemin AC_SERVER_CFG_DIR=/chemin/cfg \
    AC_SERVER_CONTENT_DIR=/chemin/content bash setup.sh install --yes
USAGE
}

usage_error() {
  printf 'Erreur : %s\nConsultez : bash setup.sh --help\n' "$1" >&2
  exit "$EX_USAGE"
}

# $1 = option, $2 = commandes compatibles séparées par |.
require_command() {
  if [[ "|$2|" != *"|$COMMAND|"* ]]; then
    usage_error "$1 n'est pas compatible avec la commande « ${COMMAND:-aucune} »."
  fi
}

parse_cli() {
  while (($# > 0)); do
    case "$1" in
      install | update | uninstall | status | restart | logs | backup | restore | doctor)
        if [[ -n $COMMAND ]]; then usage_error "une seule commande est acceptée."; fi
        COMMAND="$1"
        ;;
      -h | --help)
        usage; exit 0
        ;;
      --version)
        printf 'setup.sh %s\n' "$SCRIPT_VERSION"; exit 0
        ;;
      -y | --yes)
        OPT_YES=1
        OPT_NON_INTERACTIVE=1
        ;;
      --non-interactive) OPT_NON_INTERACTIVE=1 ;;
      --purge) OPT_PURGE=1 ;;
      --follow | -f) OPT_FOLLOW=1 ;;
      --errors) OPT_ERRORS=1 ;;
      --with-code) OPT_WITH_CODE=1 ;;
      --data-only) OPT_DATA_ONLY=1 ;;
      --force) OPT_FORCE=1 ;;
      --debug) OPT_DEBUG=1 ;;
      --lines | --backup)
        if (($# < 2)); then usage_error "$1 attend une valeur."; fi
        if [[ $1 == --lines ]]; then OPT_LINES="$2"; else OPT_BACKUP="$2"; fi
        shift
        ;;
      --lines=*) OPT_LINES="${1#*=}" ;;
      --backup=*) OPT_BACKUP="${1#*=}" ;;
      *) usage_error "argument inconnu : $1" ;;
    esac
    shift
  done
  if [[ ! $OPT_LINES =~ ^[1-9][0-9]{0,6}$ ]]; then usage_error "--lines attend un entier positif."; fi
  if [[ -n $OPT_BACKUP && ! $OPT_BACKUP =~ $BACKUP_ID_REGEX ]]; then usage_error "identifiant de sauvegarde invalide."; fi
  if ((OPT_PURGE == 1)); then require_command --purge uninstall; fi
  if ((OPT_FORCE == 1)); then require_command --force 'install|update'; fi
  if ((OPT_WITH_CODE == 1)); then require_command --with-code backup; fi
  if ((OPT_DATA_ONLY == 1)); then require_command --data-only restore; fi
  if [[ -n $OPT_BACKUP ]]; then require_command --backup restore; fi
  if ((OPT_FOLLOW == 1)); then require_command --follow logs; fi
  if ((OPT_ERRORS == 1)); then require_command --errors logs; fi
}

# =============================================================================
# 27. POINT D'ENTRÉE PRINCIPAL
# =============================================================================
main() {
  local code=0
  parse_cli "$@"
  if [[ -z $COMMAND ]] && ! is_interactive; then
    usage_error "commande requise en mode non interactif."
  fi
  require_root
  install_traps
  if [[ -z $COMMAND ]]; then
    show_menu
    return 0
  fi
  load_settings
  init_work_dir
  case "$COMMAND" in
    install | update | uninstall | restart | backup | restore)
      acquire_lock
      "cmd_$COMMAND"
      ;;
    # Lecture seule : sans verrou. Leur code non nul décrit l'état observé.
    status | doctor)
      trap - ERR
      set +e
      "cmd_$COMMAND"
      code=$?
      exit "$code"
      ;;
    logs) cmd_logs ;;
  esac
}

main "$@"
