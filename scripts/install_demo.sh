#!/usr/bin/env bash
# Héberge la vitrine, la documentation et la démo sur votre serveur, avec nginx.
# Utilisation, en root : bash scripts/install_demo.sh [options], voir --help
set -euo pipefail
umask 022
# shellcheck source=scripts/lib/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
# shellcheck source=scripts/lib/linux.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/linux.sh"

SITE_DIR="/var/www/assetto-demo"
CONFIG="/etc/nginx/conf.d/assetto-demo.conf"
DOMAIN=""
PORT=""
EMAIL=""
HTTPS=""
REMOVE=0

usage() {
  echo "Utilisation : bash scripts/install_demo.sh [options]"
  echo "Relancez le script pour mettre le site à jour."
  echo
  echo "  --domain NOM       nom de domaine qui pointe vers ce serveur (port 80)"
  echo "  --port PORT        sans domaine : port d'écoute, 8080 par défaut"
  echo "  --https            obtenir un certificat Let's Encrypt avec certbot"
  echo "  --email ADR        adresse pour Let's Encrypt, exigée avec --https --yes"
  echo "  --remove           retirer le site et sa configuration"
  echo "  --yes              ne rien demander"
  echo "  -h,                --help     afficher cette aide"
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --domain | --port | --email)
      [ "$#" -ge 2 ] || die "$1 attend une valeur."
      case "$1" in
        --domain) DOMAIN="$2" ;;
        --port) PORT="$2" ;;
        --email) EMAIL="$2" ;;
      esac
      shift
      ;;
    --https) HTTPS=1 ;;
    --remove) REMOVE=1 ;;
    --yes) YES=1 ;;
    -h | --help)
      usage
      exit 0
      ;;
    *) die "option inconnue : $1 (voir --help)" ;;
  esac
  shift
done

reload_nginx() {
  nginx -t -q || die "configuration nginx invalide : $CONFIG"
  if has_systemd; then
    systemctl enable --quiet nginx
    systemctl reload-or-restart nginx
  else
    nginx -s reload 2>/dev/null || nginx
  fi
}

[ "$(uname -s)" = "Linux" ] || die "ce script est réservé à Linux."
[ "$(id -u)" -eq 0 ] || die "relancez ce script en root : sudo bash scripts/install_demo.sh"

if [ "$REMOVE" -eq 1 ]; then
  rm -f "$CONFIG"
  rm -rf "$SITE_DIR"
  if command -v nginx >/dev/null 2>&1; then reload_nginx; fi
  echo "Site retiré. nginx reste installé."
  exit 0
fi

case "$(package_manager || true)" in
  apt-get | dnf) ;;
  *) die "ce script prend en charge apt et dnf. Autres systèmes : docs/demo-site.md" ;;
esac

if [ -z "$DOMAIN" ] && [ -z "$PORT" ] && interactive; then
  echo "Nom de domaine du site, par exemple demo.example.com."
  read -r -p "Laissez vide pour utiliser seulement l'adresse IP : " DOMAIN
fi
if [ -n "$DOMAIN" ]; then
  valid_host "$DOMAIN" || die "nom de domaine invalide : $DOMAIN"
  PORT="${PORT:-80}"
else
  [ -z "$HTTPS" ] || die "--https demande un nom de domaine."
  PORT="${PORT:-8080}"
fi
[[ "$PORT" =~ ^[0-9]{1,5}$ ]] && [ "$PORT" -ge 1 ] && [ "$PORT" -le 65535 ] || die "port invalide : $PORT"
if [ -n "$DOMAIN" ] && [ "$PORT" = "80" ] && [ -z "$HTTPS" ] && interactive; then
  if confirm "Activer HTTPS avec un certificat gratuit Let's Encrypt ?"; then HTTPS=1; fi
fi
if [ -n "$HTTPS" ] && [ "$PORT" != "80" ]; then die "--https demande le port 80."; fi
if [ -n "$HTTPS" ] && ! interactive && [ -z "$EMAIL" ]; then die "--https demande aussi --email."; fi

command -v nginx >/dev/null 2>&1 || install_packages nginx
has_python >/dev/null 2>&1 || install_python
PYTHON="$(find_python)" || die "Python 3.11 ou plus reste introuvable."

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
echo "Construction du site..."
"$PYTHON" -m venv "$WORK/venv"
"$WORK/venv/bin/python" -m pip install --disable-pip-version-check -q -r "$ROOT/requirements-dev.txt"
if [ -n "$HTTPS" ]; then
  address="https://$DOMAIN"
else
  address="http://${DOMAIN:-$(server_address)}"
  if [ "$PORT" != "80" ]; then address="$address:$PORT"; fi
fi
(cd "$ROOT" && SITE_URL="$address" "$WORK/venv/bin/python" scripts/build_site.py "$WORK/site")

# Remplace le site d'un coup : un visiteur ne voit jamais une copie incomplète.
mkdir -p "$(dirname "$SITE_DIR")"
rm -rf "$SITE_DIR.new"
cp -r "$WORK/site" "$SITE_DIR.new"
chmod -R a+rX "$SITE_DIR.new"
rm -rf "$SITE_DIR"
mv "$SITE_DIR.new" "$SITE_DIR"
if command -v restorecon >/dev/null 2>&1; then restorecon -R "$SITE_DIR"; fi

# certbot complète ce fichier : il n'est réécrit que si l'adresse change.
if ! grep -q "^    server_name ${DOMAIN:-_};" "$CONFIG" 2>/dev/null ||
  ! grep -Eq "^    listen $PORT;|managed by Certbot" "$CONFIG"; then
  cat >"$CONFIG" <<EOF
# Site de démonstration, créé par scripts/install_demo.sh
server {
    listen $PORT;
    server_name ${DOMAIN:-_};
    root $SITE_DIR;
    index index.html;
    server_tokens off;
    add_header X-Content-Type-Options nosniff;
    add_header X-Frame-Options DENY;
    location / {
        try_files \$uri \$uri/ =404;
    }
}
EOF
fi
reload_nginx

if [ -n "$HTTPS" ]; then
  case "$(package_manager)" in
    apt-get) install_packages certbot python3-certbot-nginx ;;
    dnf) install_packages certbot python3-certbot-nginx ;;
  esac
  if [ -n "$EMAIL" ]; then
    certbot --nginx -d "$DOMAIN" --redirect --keep-until-expiring --non-interactive --agree-tos -m "$EMAIL"
  else
    certbot --nginx -d "$DOMAIN" --redirect --keep-until-expiring
  fi
fi

echo "Site en ligne : $address"
echo "Démo : $address/demo/"
echo "Ouvrez le port $PORT dans le pare-feu${HTTPS:+, ainsi que le port 443}."
