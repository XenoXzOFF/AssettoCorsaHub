# shellcheck shell=bash
# Questions et paquets, communs aux scripts réservés à Linux.

YES=0
APT_UPDATED=0

interactive() {
  [ "$YES" -eq 0 ] && [ -t 0 ]
}

# Question oui/non. La réponse par défaut est oui.
confirm() {
  local answer
  interactive || return 0
  while true; do
    read -r -p "$1 [O/n] " answer
    case "$answer" in
      "" | [oOyY]*) return 0 ;;
      [nN]*) return 1 ;;
    esac
  done
}

valid_host() {
  [[ "$1" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]]
}

has_systemd() {
  [ -d /run/systemd/system ] && command -v systemctl >/dev/null 2>&1
}

server_address() {
  local address
  # Adresse par laquelle la session SSH en cours a joint ce serveur.
  read -r _ _ address _ <<<"${SSH_CONNECTION:-}" || true
  if ! valid_host "$address"; then
    read -r address _ <<<"$(hostname -I 2>/dev/null || true)" || true
  fi
  if valid_host "$address"; then echo "$address"; fi
}

# Lance une commande avec les droits d'administration, seulement pour les paquets.
as_root() {
  if [ "$(id -u)" -eq 0 ]; then
    "$@"
  else
    command -v sudo >/dev/null 2>&1 || die "sudo est introuvable. Relancez ce script en root."
    sudo "$@"
  fi
}

package_manager() {
  local name
  for name in apt-get dnf pacman; do
    if command -v "$name" >/dev/null 2>&1; then
      echo "$name"
      return 0
    fi
  done
  return 1
}

install_packages() {
  case "$(package_manager || true)" in
    apt-get)
      if [ "$APT_UPDATED" -eq 0 ]; then
        as_root apt-get -o DPkg::Lock::Timeout=120 update -q
        APT_UPDATED=1
      fi
      as_root env DEBIAN_FRONTEND=noninteractive \
        apt-get -o DPkg::Lock::Timeout=120 install -y -q "$@"
      ;;
    dnf) as_root dnf install -y "$@" ;;
    pacman)
      # Synchroniser seulement une base absente évite une mise à jour partielle.
      if ! ls /var/lib/pacman/sync/*.db >/dev/null 2>&1; then as_root pacman -Sy; fi
      as_root pacman -S --needed --noconfirm "$@"
      ;;
    *) die "gestionnaire de paquets non reconnu. Installez vous-même : $*" ;;
  esac
}

has_library() {
  PATH="$PATH:/usr/sbin:/sbin" ldconfig -p | grep -F "$1"
}

has_certificates() {
  [ -s /etc/ssl/certs/ca-certificates.crt ] || [ -s /etc/pki/tls/certs/ca-bundle.crt ] ||
    [ -s /etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem ]
}

has_python() {
  local python
  python="$(find_python)" && "$python" -c 'import ensurepip, venv'
}

install_python() {
  case "$(package_manager || true)" in
    apt-get)
      install_packages python3 python3-venv
      # Ubuntu 22.04 fournit Python 3.11 à côté de sa version par défaut.
      has_python >/dev/null 2>&1 || install_packages python3.11 python3.11-venv ||
        die "cette version du système ne fournit pas Python 3.11. Mettez le système à jour."
      ;;
    dnf)
      install_packages python3
      has_python >/dev/null 2>&1 || install_packages python3.11
      ;;
    pacman) install_packages python ;;
    *) die "gestionnaire de paquets non reconnu. Installez Python 3.11 ou plus, puis relancez." ;;
  esac
}
