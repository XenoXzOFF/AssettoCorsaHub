#!/usr/bin/env bash
# Test d'installation réel. DESTRUCTIF pour un panel existant : il se termine par
# une purge. À lancer uniquement sur une machine jetable, en root.
set -Eeuo pipefail
trap 'echo "::error::ÉCHEC ligne $LINENO : $(tail -n 3 /var/log/ac-panel-setup.log | tr "\n" " ")"; journalctl -u ac-panel -n 40 --no-pager >&2 || true' ERR

if [[ -z ${CI:-}${GITHUB_ACTIONS:-} && ${AC_PANEL_TEST_MACHINE:-} != jetable ]]; then
  if [[ -e /opt/ac-panel || -e /var/lib/ac-panel || -e /etc/ac-panel ]]; then
    echo "Un panel existe sur cette machine : test refusé." >&2
    exit 1
  fi
fi
cd "$(dirname "$0")/.."

title() { printf '\n=== %s ===\n' "$1"; }
expect() { # code attendu, commande...
  local want="$1" got=0
  shift
  "$@" || got=$?
  if [[ $got != "$want" ]]; then
    echo "Code $got au lieu de $want : $*" >&2
    return 1
  fi
}
healthy() { [[ $(curl -fsS http://127.0.0.1:8080/api/health) == *'"ok"'* ]]; }

game="/srv/assetto test"
mkdir -p "$game/cfg" "$game/content/cars/car_a/skins/rouge" "$game/content/tracks/ring/ui"
touch "$game/AssettoServer"
printf '[SERVER]\nNAME=Avant\nCARS=car_a\nTRACK=ring\nCONFIG_TRACK=\nMAX_CLIENTS=8\nHTTP_PORT=8081\n' >"$game/cfg/server_cfg.ini"
printf '[CAR_0]\nMODEL=car_a\nSKIN=rouge\n' >"$game/cfg/entry_list.ini"
printf 'EnableAi: true\n' >"$game/cfg/extra_cfg.yml"
export AC_SERVER_DIR="$game" AC_SERVER_CFG_DIR="$game/cfg" AC_SERVER_CONTENT_DIR="$game/content" AC_SERVER_ACCESS=rw
snapshot() { find "$game" -printf '%p %m %u %g\n' | sort; find "$game" -type f -exec sha256sum {} + | sort; }
before="$(snapshot)"

title "Chemin invalide refusé"
expect 3 env AC_SERVER_DIR=/srv/absent bash setup.sh install --yes

title "Première installation"
bash setup.sh install --yes
healthy
[[ "$(snapshot)" == "$before" ]]
[[ $(systemctl show ac-panel -p User --value) == acpanel ]]
systemctl is-enabled ac-panel

title "Connexion et modification réelle de cfg"
chgrp -R acpanel "$game/cfg"
chmod -R g+rwX "$game/cfg"
password="$(sed -n 's/^ADMIN_PASSWORD=//p' /etc/ac-panel/environment)"
jar="$(mktemp)"
api() { curl -fsS -b "$jar" -c "$jar" -H 'Content-Type: application/json' "$@"; }
jq -n --arg password "$password" '{username: "admin", password: $password}' |
  api -d @- http://127.0.0.1:8080/api/login
version="$(api http://127.0.0.1:8080/api/settings | jq -r .version)"
api -X PUT -d "{\"version\":\"$version\",\"values\":{\"NAME\":\"Après\"}}" http://127.0.0.1:8080/api/settings >/dev/null
grep -qx 'NAME=Après' "$game/cfg/server_cfg.ini"
[[ $(api -d '{"name":"preset du test"}' http://127.0.0.1:8080/api/presets) == *'preset du test'* ]]
before="$(snapshot)"

title "Statut, diagnostic, journaux, redémarrage"
bash setup.sh status
bash setup.sh doctor
bash setup.sh restart
bash setup.sh logs --lines 20
if grep -rqF "$password" /var/log/ac-panel-setup.log; then
  echo "Mot de passe présent dans le journal" >&2
  exit 1
fi

title "Sauvegarde puis restauration"
id="$(bash setup.sh backup --with-code | tail -n 1)"
api -X DELETE -d '{}' http://127.0.0.1:8080/api/presets/1 >/dev/null
[[ $(api http://127.0.0.1:8080/api/presets | jq length) == 0 ]]
bash setup.sh restore --backup "$id" --yes
healthy
[[ $(api http://127.0.0.1:8080/api/presets | jq length) == 1 ]]

title "Réinstallation et mise à jour"
bash setup.sh install --yes
bash setup.sh update --force --yes
healthy
[[ $(sed -n 's/^ADMIN_PASSWORD=//p' /etc/ac-panel/environment) == "$password" ]]

title "Mise à jour cassée : retour arrière"
expect 8 env AC_PANEL_START_CMD="node absent.js" AC_PANEL_HEALTHCHECK_TIMEOUT=30 bash setup.sh update --force --yes
healthy
[[ $(api http://127.0.0.1:8080/api/presets | jq length) == 1 ]]

title "Désinstallation, réinstallation, purge"
bash setup.sh uninstall --yes
[[ ! -e /opt/ac-panel && -f /var/lib/ac-panel/database/panel.db ]]
bash setup.sh install --yes
[[ $(api http://127.0.0.1:8080/api/presets | jq length) == 1 ]]
bash setup.sh uninstall --purge --yes
[[ ! -e /opt/ac-panel && ! -e /var/lib/ac-panel && ! -e /etc/ac-panel ]]
if getent passwd acpanel; then exit 1; fi

title "Serveur de jeu intact"
# Le groupe supprimé apparaît sous forme numérique : on compare les contenus.
[[ "$(snapshot | grep -E '^[0-9a-f]{64} ')" == "$(grep -E '^[0-9a-f]{64} ' <<<"$before")" ]]

title "Serveur dans /root : refusé sans accord, puis installation au clavier"
unset AC_SERVER_DIR AC_SERVER_CFG_DIR AC_SERVER_CONTENT_DIR AC_SERVER_ACCESS
root_game=/root/assettoserver
cp -R "$game" "$root_game"
chmod 700 /root
expect 3 env AC_SERVER_DIR="$root_game" AC_SERVER_CFG_DIR="$root_game/cfg" AC_SERVER_CONTENT_DIR="$root_game/content" bash setup.sh install --yes
apt-get install -y expect >/dev/null
SUDO_USER=root /usr/bin/expect <<'EXPECT'
set timeout 600
spawn bash setup.sh install
proc answer {question reply} {
  expect {
    $question { send -- "$reply\r" }
    timeout { exit 90 }
    eof { exit 91 }
  }
}
answer "(contient l'ex" "   "
answer "(contient l'ex" " ~/assettoserver/AssettoServer "
answer "(contient server_cfg.ini)" "\"/root/assettoserver/cfg\""
answer "(contient cars et tracks)" "root/assettoserver/content"
answer "du dossier cfg ?" "o"
answer "Installer le panel dans" "o"
answer "cuter ces commandes" "o"
expect {
  "une seule fois" {}
  timeout { exit 92 }
  eof { exit 93 }
}
expect eof
lassign [wait] pid spawnid os_error code
exit $code
EXPECT
healthy
grep -qx "AC_SERVER_DIR=$root_game" /etc/ac-panel/setup.conf
password="$(sed -n 's/^ADMIN_PASSWORD=//p' /etc/ac-panel/environment)"
jq -n --arg password "$password" '{username: "admin", password: $password}' |
  api -d @- http://127.0.0.1:8080/api/login
version="$(api http://127.0.0.1:8080/api/settings | jq -r .version)"
api -X PUT -d "{\"version\":\"$version\",\"values\":{\"NAME\":\"Depuis root\"}}" http://127.0.0.1:8080/api/settings >/dev/null
grep -qx 'NAME=Depuis root' "$root_game/cfg/server_cfg.ini"
bash setup.sh doctor
bash setup.sh uninstall --purge --yes
[[ -f $root_game/AssettoServer ]]
printf '\nTous les scénarios ont réussi.\n'
