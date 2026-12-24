# shellcheck shell=bash
# Fonctions communes à install.sh et install_macos.sh (compatible bash 3.2).

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# Dossier où tourne le panel. install.sh le change pour un compte dédié.
PANEL_DIR="$ROOT"

die() {
  echo "Erreur : $*" >&2
  exit 1
}

refuse_root() {
  if [ "$(id -u)" -eq 0 ]; then
    die "ne lancez pas ce script en root. Utilisez un compte ordinaire."
  fi
}

# Exécute une commande avec le compte du panel. install.sh la redéfinit.
as_panel() {
  "$@"
}

# Affiche le premier Python 3.11 ou plus récent.
find_python() {
  local candidate
  for candidate in python3.14 python3.13 python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}

install_panel() {
  local python="$1"
  cd "$PANEL_DIR"
  echo "Python : $("$python" --version)"
  # Une tentative interrompue peut laisser un environnement sans pip.
  if ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
    "$python" -m venv --clear .venv ||
      die "création de .venv impossible (paquet python3-venv manquant ?)."
  fi
  echo "Dépendances Python : vérification, et installation si besoin..."
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
  .venv/bin/python -m pip check --disable-pip-version-check
  mkdir -p data
  chmod 700 data
  if [ -f .env ]; then chmod 600 .env; fi
}

create_password() {
  local attempt
  if [ ! -t 0 ]; then
    echo "Terminal non interactif : le mot de passe du panel reste à créer (commande set-password)."
    return 0
  fi
  for attempt in 1 2 3; do
    if as_panel .venv/bin/python -m app set-password --if-missing; then
      return 0
    fi
    [ "$attempt" -eq 3 ] || echo "Nouvel essai."
  done
  die "mot de passe non créé. Relancez ce script pour réessayer."
}

# Remplit un modèle de service : modèle, destination, compte (facultatif).
render_template() {
  local content
  case "$PANEL_DIR" in
    *[\&\<\>%\"\\]*) die "le chemin du panel contient un caractère incompatible avec un service." ;;
  esac
  content="$(cat "$1")"
  content="${content//@ROOT@/$PANEL_DIR}"
  printf '%s\n' "${content//@USER@/${3:-}}" >"$2"
}
