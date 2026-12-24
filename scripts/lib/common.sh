# Fonctions communes à install.sh et install_macos.sh (compatible bash 3.2).

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

die() {
  echo "Erreur : $*" >&2
  exit 1
}

refuse_root() {
  if [ "$(id -u)" -eq 0 ]; then
    die "ne lancez pas ce script en root. Utilisez un compte ordinaire."
  fi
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
  cd "$ROOT"
  echo "Python : $("$python" --version)"
  if [ ! -x .venv/bin/python ]; then
    "$python" -m venv .venv || die "création de .venv impossible (paquet python3-venv manquant ?)."
  fi
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
  mkdir -p data
  chmod 700 data
  if [ -f .env ]; then chmod 600 .env; fi
}

create_password() {
  if [ -t 0 ]; then
    .venv/bin/python -m app set-password --if-missing
  else
    echo "Terminal non interactif : créez ensuite le mot de passe avec"
    echo "  .venv/bin/python -m app set-password"
  fi
}

# Remplit un modèle de service avec le dossier du panel.
render_template() {
  local content
  case "$ROOT" in
    *[\&\<\>%\"\\]*) die "le chemin du panel contient un caractère incompatible avec un service." ;;
  esac
  content="$(cat "$1")"
  printf '%s\n' "${content//@ROOT@/"$ROOT"}" >"$2"
}
