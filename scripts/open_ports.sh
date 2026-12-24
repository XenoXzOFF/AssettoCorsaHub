#!/usr/bin/env bash
# Ouvre dans le pare-feu les ports de jeu de tous les serveurs du panel.
# Utilisation, en root : bash scripts/open_ports.sh
set -euo pipefail
# shellcheck source=scripts/lib/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ "$(uname -s)" = "Linux" ] || die "ce script est réservé à Linux."
[ "$(id -u)" -eq 0 ] || die "relancez ce script en root : sudo bash scripts/open_ports.sh"

# Le panel installé avec un compte dédié se trouve dans /opt.
if [ -x /opt/assettoserver-manager/.venv/bin/python ]; then
  PANEL_DIR="/opt/assettoserver-manager"
fi
cd "$PANEL_DIR"
[ -x .venv/bin/python ] || die "le panel n'est pas installé : lancez d'abord scripts/install.sh."

list_ports() {
  # Lecture seule : la base n'est ni créée ni modifiée.
  .venv/bin/python - <<'EOF'
import sqlite3
from pathlib import Path

from app.core.config import load_settings
from app.services.connection import read_ports

database = load_settings().data_dir / "panel.db"
if database.is_file():
    connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
    found = set()
    for (path,) in connection.execute("SELECT path FROM installations"):
        ports = read_ports(Path(path))
        found |= {f"{ports['tcp']}/tcp", f"{ports['udp']}/udp", f"{ports['http']}/tcp"}
    print("\n".join(sorted(found)))
EOF
}

rules="$(list_ports)"
[ -n "$rules" ] || die "aucun serveur n'est enregistré dans le panel."
echo "Ports des serveurs : $(echo "$rules" | tr '\n' ' ')"

if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "^Status: active"; then
  for rule in $rules; do ufw allow "$rule"; done
elif command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
  for rule in $rules; do firewall-cmd --permanent --add-port="$rule"; done
  firewall-cmd --reload
else
  echo "Ni ufw ni firewalld n'est actif : rien à ouvrir sur cette machine."
fi
echo "Ouvrez aussi ces ports dans le pare-feu de votre hébergeur, ou redirigez-les sur votre box."
