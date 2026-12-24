import { readFileSync, writeFileSync } from "node:fs";
const self = readFileSync(new URL(import.meta.url), "utf8").replace(/\r\n/g, "\n");
let src = readFileSync("setup.sh", "utf8").replace(/\r\n/g, "\n");
const blocks = [...self.matchAll(/^@@OLD\n([\s\S]*?)^@@NEW\n([\s\S]*?)^@@END$/gm)];
let bad = 0;
blocks.forEach(([, oldText, newText], i) => {
  const parts = src.split(oldText);
  if (parts.length !== 2) {
    bad++;
    console.log(`bloc ${i + 1} : ${parts.length - 1} correspondance(s) : ${oldText.split("\n")[0]}`);
    return;
  }
  src = parts.join(newText);
});
if (bad === 0) {
  writeFileSync("setup.sh", src);
  console.log(`${blocks.length} blocs appliques`);
} else {
  console.log("rien n'a ete ecrit");
  process.exit(1);
}
/*
@@OLD
  # Base : auto|sqlite|postgresql|none (none = aucune base sauvegardée)
  [AC_PANEL_DB_TYPE]="auto"
@@NEW
@@END
@@OLD
  # Serveur de jeu : dossier externe et accès du service (ro|rw)
  [AC_SERVER_DIR]=""
  [AC_SERVER_ACCESS]="ro"
)
@@NEW
  # Serveur de jeu : chemins absolus OBLIGATOIRES, jamais devinés.
  #   AC_SERVER_DIR : dossier contenant l'exécutable AssettoServer (ou acServer)
  #   AC_SERVER_CFG_DIR : dossier contenant server_cfg.ini et entry_list.ini
  #   AC_SERVER_CONTENT_DIR : dossier contenant cars et tracks
  [AC_SERVER_DIR]=""
  [AC_SERVER_CFG_DIR]=""
  [AC_SERVER_CONTENT_DIR]=""
  # Accès du service à ces dossiers : ro (lecture seule) ou rw
  [AC_SERVER_ACCESS]="ro"
)
readonly GAME_PATH_KEYS=(AC_SERVER_DIR AC_SERVER_CFG_DIR AC_SERVER_CONTENT_DIR)
@@END
@@OLD
  AC_PANEL_HEALTHCHECK_TIMEOUT AC_PANEL_DB_TYPE AC_PANEL_APP_ENV_FILE
@@NEW
  AC_PANEL_HEALTHCHECK_TIMEOUT AC_PANEL_APP_ENV_FILE
@@END
@@OLD
  AC_PANEL_MEMORY_MAX AC_SERVER_DIR AC_SERVER_ACCESS
@@NEW
  AC_PANEL_MEMORY_MAX
  AC_SERVER_DIR AC_SERVER_CFG_DIR AC_SERVER_CONTENT_DIR AC_SERVER_ACCESS
@@END
@@OLD
  require_match AC_PANEL_DB_TYPE '^(auto|sqlite|postgresql|none)$' "auto, sqlite, postgresql ou none."
@@NEW
@@END
@@OLD
validate_settings() {
  local key
@@NEW
validate_settings() {
  local key root
@@END
@@OLD
  if [[ -n $AC_SERVER_DIR ]]; then
    if [[ $AC_SERVER_DIR != /* || $AC_SERVER_DIR == *[\"\\]* ]]; then
      die "$EX_USAGE" "AC_SERVER_DIR doit être un chemin absolu sans guillemet ni antislash."
    fi
    AC_SERVER_DIR="$(realpath -m -- "$AC_SERVER_DIR")"
    if [[ $AC_SERVER_DIR == / ]]; then
      die "$EX_USAGE" "AC_SERVER_DIR ne peut pas être la racine du système."
    fi
    for key in AC_PANEL_HOME AC_PANEL_DATA AC_PANEL_CONFIG; do
      if paths_overlap "$AC_SERVER_DIR" "${!key}"; then
        die "$EX_CONFLICT" "Le dossier du serveur Assetto Corsa chevauche $key : installations à séparer."
      fi
    done
  fi
}
@@NEW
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
@@END
@@OLD
  if [[ -n $AC_SERVER_DIR && ! -d $AC_SERVER_DIR ]]; then
    die "$EX_PREREQ" "AC_SERVER_DIR introuvable : $AC_SERVER_DIR (disque non monté ?)."
  fi
@@NEW
@@END
@@OLD
  if [[ -n $AC_SERVER_DIR ]] && paths_overlap "$path" "$AC_SERVER_DIR"; then
    error "Suppression refusée : $path chevauche le serveur Assetto Corsa."
    return 1
  fi
@@NEW
  for root in "${GAME_PATH_KEYS[@]}"; do
    if [[ -n ${!root} ]] && paths_overlap "$path" "${!root}"; then
      error "Suppression refusée : $path chevauche $root (serveur Assetto Corsa)."
      return 1
    fi
  done
@@END
@@OLD
has_nested_mount() {
@@NEW
# Vérifie en lecture seule qu'un chemin correspond bien à l'élément attendu.
# $1 = clé, $2 = chemin. Motif du refus dans GAME_PATH_ERROR.
GAME_PATH_ERROR=""
check_game_path() {
  local path="$2" name
  GAME_PATH_ERROR=""
  if [[ $path != /* ]]; then
    GAME_PATH_ERROR="un chemin absolu est attendu (commençant par /)"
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
    value="${!key}"
    while [[ -z $value ]] || ! check_game_path "$key" "$value"; do
      if [[ -n $value ]]; then error "$key refusé : $GAME_PATH_ERROR"; fi
      if ! is_interactive; then
        die "$EX_PREREQ" "$key est obligatoire et doit être valide. $label."
      fi
      read -r -p "$label : " value || die "$EX_USAGE" "Saisie interrompue."
    done
    printf -v "$key" '%s' "$value"
  done
  validate_settings
  for key in "${GAME_PATH_KEYS[@]}"; do info "$key = ${!key}"; done
}

# Signale les accès manquants sans jamais modifier les permissions du jeu.
# Retourne 1 si au moins un accès manque.
check_game_access() {
  local key flag status=0 flags=(-r -x)
  if [[ $AC_SERVER_ACCESS == rw ]]; then flags+=(-w); fi
  for key in "${GAME_PATH_KEYS[@]}"; do
    for flag in "${flags[@]}"; do
      if ! runuser -u "$AC_PANEL_USER" -- test "$flag" "${!key}"; then
        warn "$AC_PANEL_USER n'a pas l'accès « ${flag#-} » à ${!key}. Accordez-le vous-même : le script ne modifie pas ce dossier."
        status=1
      fi
    done
  done
  return "$status"
}

has_nested_mount() {
@@END
@@OLD
  for name in environment setup.conf secrets/pg_service.conf; do
@@NEW
  for name in environment setup.conf; do
@@END
@@OLD
detect_database() {
  local sqlite=0 postgres=0
  if [[ $AC_PANEL_DB_TYPE == auto ]]; then
    if project_mentions '"(mysql2?|mariadb|mongodb|mongoose)"|pymysql|mysqlclient|aiomysql|pymongo|provider *= *"(mysql|mongodb|sqlserver)"'; then
      die "$EX_PREREQ" "Base MySQL/MongoDB/SQL Server détectée : sauvegarde non prise en charge. AC_PANEL_DB_TYPE=none permet de continuer si vous la sauvegardez vous-même."
    fi
    if project_mentions '"(better-)?sqlite3"|"@libsql/client"|aiosqlite|provider *= *"sqlite"'; then sqlite=1; fi
    if project_mentions '"(pg|postgres)"|psycopg|asyncpg|provider *= *"postgresql"'; then postgres=1; fi
    if ((sqlite == 1 && postgres == 1)); then
      die "$EX_PREREQ" "SQLite et PostgreSQL détectés : précisez AC_PANEL_DB_TYPE."
    fi
    if ((postgres == 1)); then AC_PANEL_DB_TYPE=postgresql; fi
    if ((sqlite == 1)); then AC_PANEL_DB_TYPE=sqlite; fi
  fi
  if [[ $AC_PANEL_DB_TYPE == postgresql ]]; then
    install_packages postgresql-client
    if [[ ! -f $AC_PANEL_CONFIG/secrets/pg_service.conf ]]; then
      die "$EX_PREREQ" "PostgreSQL : créez $AC_PANEL_CONFIG/secrets/pg_service.conf (section [ac-panel] avec host, port, dbname, user, password), nécessaire aux sauvegardes."
    fi
  fi
  info "Base de données : $AC_PANEL_DB_TYPE (les fichiers SQLite du dossier de données sont toujours sauvegardés)"
}
@@NEW
# SQLite est la seule base prise en charge : tout autre moteur est refusé.
check_sqlite_only() {
  if project_mentions '"(pg|postgres|mysql2?|mariadb|mongodb|mongoose|mssql)"|psycopg|asyncpg|pymysql|mysqlclient|aiomysql|pymongo|provider *= *"(postgresql|mysql|mongodb|sqlserver|cockroachdb)"'; then
    die "$EX_PREREQ" "Le projet référence une autre base que SQLite (PostgreSQL, MySQL, MongoDB...). Retirez cette dépendance : seul SQLite est pris en charge."
  fi
  info "Base de données : SQLite, à enregistrer dans $AC_PANEL_DATA/database"
}
@@END
@@OLD
  if project_mentions 'psycopg2([^-]|$)|mysqlclient|cryptography|bcrypt'; then
    install_packages build-essential python3-dev libpq-dev
@@NEW
  if project_mentions 'cryptography|bcrypt'; then
    install_packages build-essential python3-dev
@@END
@@OLD
  detect_database
@@NEW
  check_sqlite_only
@@END
@@OLD
  local home_protection=true game="${AC_SERVER_DIR//%/%%}"
  case "$AC_SERVER_DIR" in /home/* | /root/*) home_protection=read-only ;; esac
@@NEW
  local home_protection=true key game directive=ReadOnlyPaths
  if [[ $AC_SERVER_ACCESS == rw ]]; then directive=ReadWritePaths; fi
  for key in "${GAME_PATH_KEYS[@]}"; do
    case "${!key}" in /home/* | /root/*) home_protection=read-only ;; esac
  done
@@END
@@OLD
  if [[ -n $AC_SERVER_DIR ]]; then printf 'RequiresMountsFor="%s"\n' "$game"; fi
@@NEW
  for key in "${GAME_PATH_KEYS[@]}"; do
    if [[ -n ${!key} ]]; then printf 'RequiresMountsFor="%s"\n' "${!key//%/%%}"; fi
  done
@@END
@@OLD
  if [[ -n $AC_SERVER_DIR ]]; then
    printf 'Environment="AC_SERVER_DIR=%s"\n' "$game"
    if [[ $AC_SERVER_ACCESS == rw ]]; then
      printf 'ReadWritePaths="-%s"\n' "$game"
    else
      printf 'ReadOnlyPaths="-%s"\n' "$game"
    fi
  fi
@@NEW
  for key in "${GAME_PATH_KEYS[@]}"; do
    if [[ -z ${!key} ]]; then continue; fi
    game="${!key//%/%%}"
    printf 'Environment="%s=%s"\n%s="-%s"\n' "$key" "$game" "$directive" "$game"
  done
@@END
@@OLD
pg_run() {
  PGSERVICEFILE="$AC_PANEL_CONFIG/secrets/pg_service.conf" PGCONNECT_TIMEOUT=15 "$@"
}
@@NEW
count_databases() {
  local entry count=0
  while IFS= read -r -d '' entry; do
    if [[ -f $AC_PANEL_DATA/$entry ]] && is_sqlite "$AC_PANEL_DATA/$entry"; then count=$((count + 1)); fi
  done < <(list_data_entries)
  printf '%d' "$count"
}
@@END
@@OLD
  if [[ $AC_PANEL_DB_TYPE == postgresql ]]; then
    pg_run pg_dump --format=custom --file="$partial/database/postgresql.dump" --dbname='service=ac-panel'
  fi
@@NEW
@@END
@@OLD
    --arg node "$(release_meta "$release" node-dist)" --arg db "$AC_PANEL_DB_TYPE" \
@@NEW
    --arg node "$(release_meta "$release" node-dist)" \
@@END
@@OLD
      database: {type: $db, sqlite_files: $sqlite}, includes_code: ($code == 1),
@@NEW
      database: {type: "sqlite", sqlite_files: $sqlite}, includes_code: ($code == 1),
@@END
@@OLD
apply_postgresql() {
  local dump="$AC_PANEL_DATA/backups/$1/database/postgresql.dump"
  if [[ ! -f $dump ]]; then return 0; fi
  info "Restauration de PostgreSQL"
  pg_run pg_restore --clean --if-exists --no-owner --single-transaction \
    --dbname='service=ac-panel' "$dump" 2>&1 | mask_stream >&2
}

@@NEW
@@END
@@OLD
  PG_TOUCHED=1
  apply_postgresql "$OPT_BACKUP"
@@NEW
@@END
@@OLD
PG_TOUCHED=0

@@NEW

@@END
@@OLD
  apply_postgresql "$MIGRATION_BACKUP"
@@NEW
@@END
@@OLD
  if ((PG_TOUCHED == 1)); then apply_postgresql "$SAFETY_BACKUP" || failed=1; fi
@@NEW
@@END
@@OLD
      if ((OPT_FORCE == 0)) && [[ $(release_meta "$PREVIOUS_RELEASE" revision) == "$REMOTE_REVISION" ]]; then
        info "Le panel est déjà à jour. Utilisez --force pour reconstruire et appliquer de nouveaux paramètres."
@@NEW
      # Un paramètre modifié (chemins du jeu, port...) change l'unité systemd et
      # impose donc un redéploiement, même à version identique.
      if ((OPT_FORCE == 0)) && [[ $(release_meta "$PREVIOUS_RELEASE" revision) == "$REMOTE_REVISION" ]] &&
        render_unit | cmp -s -- - "$(unit_path)"; then
 info "Le panel est déjà à jour. Utilisez --force pour le reconstruire."
@@END
@@OLD
  info "Version active : $(release_meta "$NEW_RELEASE" version) (${REMOTE_REVISION:0:12})"
@@NEW
  info "Version active : $(release_meta "$NEW_RELEASE" version) (${REMOTE_REVISION:0:12})"
  if [[ $(count_databases) == 0 ]]; then
    warn "Aucune base SQLite dans $AC_PANEL_DATA. Configurez l'application pour l'enregistrer dans $AC_PANEL_DATA/database, sinon elle ne sera pas sauvegardée."
  fi
@@END
@@OLD
  if ! confirm "Installer le panel dans $AC_PANEL_HOME (données : $AC_PANEL_DATA) ?"; then
@@NEW
  require_game_paths
  if ! confirm "Installer le panel dans $AC_PANEL_HOME (données : $AC_PANEL_DATA) ?"; then
@@END
@@OLD
  if [[ -n $AC_SERVER_DIR ]] && ! runuser -u "$AC_PANEL_USER" -- test -r "$AC_SERVER_DIR"; then
    warn "$AC_PANEL_USER ne peut pas lire $AC_SERVER_DIR. Accordez cet accès vous-même : le script ne modifie pas ce dossier."
  fi
@@NEW
  check_game_access || true
@@END
@@OLD
  if ! confirm "Mettre à jour le panel ?"; then
@@NEW
  require_game_paths
  if ! confirm "Mettre à jour le panel ?"; then
@@END
@@OLD
    if [[ $AC_PANEL_DB_TYPE == postgresql ]]; then warn "La base PostgreSQL n'a pas été supprimée."; fi
@@NEW
@@END
@@OLD
  local release code=0 api last user=absent address="$AC_PANEL_HOST" databases=0 entry
@@NEW
  local release code=0 api last user=absent address="$AC_PANEL_HOST" databases=0
@@END
@@OLD
  if [[ -d $AC_PANEL_DATA ]]; then
    while IFS= read -r -d '' entry; do
      if [[ -f $AC_PANEL_DATA/$entry ]] && is_sqlite "$AC_PANEL_DATA/$entry"; then databases=$((databases + 1)); fi
    done < <(list_data_entries)
  fi
@@NEW
  if [[ -d $AC_PANEL_DATA ]]; then databases="$(count_databases)"; fi
@@END
@@OLD
Base de données : $AC_PANEL_DB_TYPE, $databases fichier(s) SQLite
@@NEW
Base de données : SQLite, $databases fichier(s)
Dossier AssettoServer : ${AC_SERVER_DIR:-non configuré}
Dossier cfg : ${AC_SERVER_CFG_DIR:-non configuré}
Dossier content : ${AC_SERVER_CONTENT_DIR:-non configuré}
@@END
@@OLD
  if ((count == 0)) && [[ $AC_PANEL_DB_TYPE == sqlite ]]; then
@@NEW
  if ((count == 0)); then
@@END
@@OLD
  if [[ $AC_PANEL_DB_TYPE == postgresql ]]; then
    if pg_run psql --no-psqlrc -d 'service=ac-panel' -Atc 'SELECT 1' >/dev/null 2>&1; then
      report OK "Base PostgreSQL"
    else
      report ERROR "Base PostgreSQL inaccessible"
    fi
  fi
@@NEW
@@END
@@OLD
  if [[ -n $AC_SERVER_DIR ]]; then
    if [[ -d $AC_SERVER_DIR ]]; then report OK "Dossier Assetto Corsa présent (non modifié)"; else report WARN "Dossier Assetto Corsa introuvable : $AC_SERVER_DIR"; fi
  fi
@@NEW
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
    if check_game_access; then report OK "Accès au serveur de jeu ($AC_SERVER_ACCESS)"; else report WARN "Accès au serveur de jeu incomplet pour $AC_PANEL_USER"; fi
  fi
@@END
@@OLD
  AC_SERVER_DIR, AC_SERVER_ACCESS (ro|rw)

Exemple :
  sudo AC_PANEL_REPOSITORY=URL AC_PANEL_HEALTH_PATH=/chemin bash setup.sh install --yes
@@NEW

Chemins du serveur de jeu, obligatoires (demandés en mode interactif) :
  AC_SERVER_DIR : dossier contenant l'exécutable AssettoServer
  AC_SERVER_CFG_DIR : dossier contenant server_cfg.ini et entry_list.ini
  AC_SERVER_CONTENT_DIR : dossier contenant cars et tracks
  AC_SERVER_ACCESS : ro (défaut) ou rw

Exemple :
  sudo AC_PANEL_REPOSITORY=URL AC_PANEL_HEALTH_PATH=/chemin \
    AC_SERVER_DIR=/chemin AC_SERVER_CFG_DIR=/chemin/cfg \
    AC_SERVER_CONTENT_DIR=/chemin/content bash setup.sh install --yes
@@END
*/
