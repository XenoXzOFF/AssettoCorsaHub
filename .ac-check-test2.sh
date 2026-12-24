#!/usr/bin/env bash
# Tests temporaires : chemins du jeu obligatoires et SQLite uniquement.
set -u
T="$(mktemp -d)"
sed -e '$d' -e "s#^readonly LOG_FILE=.*#readonly LOG_FILE=$T/log#" "$1" >"$T/lib.sh"
pass=0 fail=0
check() {
  local label="$1" want="$2" body="$3" got=0
  T="$T" bash -c '. "$T/lib.sh"; '"$body" >"$T/out" 2>&1 </dev/null || got=$?
  if [[ $got == "$want" ]]; then pass=$((pass + 1)); printf 'ok   %s\n' "$label"
  else fail=$((fail + 1)); printf 'FAIL %s (code %s, attendu %s)\n' "$label" "$got" "$want"; tail -n 12 "$T/out"; fi
}
G="$T/jeu avec espace"
mkdir -p "$G/cfg" "$G/content/cars" "$G/content/tracks" "$T/p/prisma" "$T/vide"
: >"$G/AssettoServer"; : >"$G/cfg/server_cfg.ini"; : >"$G/cfg/entry_list.ini"
S="AC_SERVER_DIR='$G';" C="AC_SERVER_CFG_DIR='$G/cfg';" N="AC_SERVER_CONTENT_DIR='$G/content';"
R="load_settings; require_game_paths"
before="$(cd "$G" && find . -exec stat -c '%n %a %Y %s' {} + | sort)"

check "trois chemins valides" 0 "$S$C$N$R; [[ \$AC_SERVER_DIR == '$G' ]]"
check "aucun chemin : bloqué" 3 "$R"
check "cfg manquant : bloqué" 3 "$S$N$R"
check "content manquant : bloqué" 3 "$S$C$R"
check "dossier inexistant" 3 "AC_SERVER_DIR='$G-x';$C$N$R"
check "dossier sans exécutable" 3 "AC_SERVER_DIR='$T/vide';$C$N$R"
check "cfg sans server_cfg.ini" 3 "$S AC_SERVER_CFG_DIR='$T/vide';$N$R"
check "content sans cars/tracks" 3 "$S$C AC_SERVER_CONTENT_DIR='$T/vide';$R"
check "chemin relatif" 2 "AC_SERVER_DIR=jeu;$C$N$R"
check "cfg dans les données du panel" 5 "$S AC_SERVER_CFG_DIR=/var/lib/ac-panel/cfg;$N$R"
check "suppression bloquée si content chevauche" 1 "load_settings; AC_PANEL_DATA='$T/d'; mkdir -p '$T/d/x'; AC_SERVER_CONTENT_DIR='$T/d/x/content'; can_remove '$T/d/x' || exit 1"
check "unité : 3 chemins en lecture seule" 0 "$S$C$N$R; AC_PANEL_PORT=8080; u=\"\$(render_unit)\"; [[ \$(grep -c '^ReadOnlyPaths=' <<<\"\$u\") == 3 && \$(grep -c '^RequiresMountsFor=\"' <<<\"\$u\") == 3 && \$u == *'\"AC_SERVER_CFG_DIR=$G/cfg\"'* ]]"
check "unité : rw" 0 "AC_SERVER_ACCESS=rw;$S$C$N$R; [[ \$(render_unit | grep -c '^ReadWritePaths=\"') == 3 ]]"

project() { printf '%s\n' "$1" >"$T/p/package.json"; }
D="load_settings; PROJECT_DIR='$T/p'; check_sqlite_only"
project '{"dependencies":{"better-sqlite3":"1"}}'; check "better-sqlite3 accepté" 0 "$D"
project '{"dependencies":{"pg":"1"}}'; check "pg refusé" 3 "$D"
project '{"dependencies":{"mysql2":"1"}}'; check "mysql2 refusé" 3 "$D"
project '{}'; echo 'provider = "postgresql"' >"$T/p/prisma/schema.prisma"; check "Prisma PostgreSQL refusé" 3 "$D"
echo 'provider = "sqlite"' >"$T/p/prisma/schema.prisma"; check "Prisma SQLite accepté" 0 "$D"

mkdir -p "$T/d2/database"; printf 'SQLite format 3\0reste' >"$T/d2/database/a.db"; echo x >"$T/d2/database/b.txt"
check "comptage des bases SQLite" 0 "load_settings; AC_PANEL_DATA='$T/d2'; [[ \$(count_databases) == 1 ]]"
after="$(cd "$G" && find . -exec stat -c '%n %a %Y %s' {} + | sort)"
if [[ $before == "$after" ]]; then pass=$((pass + 1)); echo "ok   dossier du jeu inchangé"; else fail=$((fail + 1)); echo "FAIL dossier du jeu modifié"; fi
printf '\n%d réussis, %d échoués\n' "$pass" "$fail"
rm -rf -- "$T"
((fail == 0))
