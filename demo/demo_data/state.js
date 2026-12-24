// Données entièrement fictives de la démonstration.
const ago = (hours) => new Date(Date.now() - hours * 3600e3).toISOString();

const car = (id, MODEL, SKIN, DRIVERNAME, TEAM, ai, enabled = true) =>
  ({ id, enabled, ai, values: { MODEL, SKIN, DRIVERNAME, TEAM, AI: ai } });

export const installations = [
  { id: 1, name: "Balade du soir", path: "/srv/demo/balade", available: true, version: "v0.0.54", managed: true, auto_backup_hours: 24 },
  { id: 2, name: "Circuit privé", path: "/srv/demo/circuit", available: true, version: "v0.0.54", managed: true, auto_backup_hours: 168 },
];

export const system = {
  os: "linux", arch: "x64", os_label: "Linux (démonstration)", python: "3.12", service_manager: "systemd",
  is_admin: false, warnings: [], asset: "assetto-server-linux-x64.tar.gz", unsupported_reason: null,
  disk: { free: 182e9, total: 480e9 }, suggested_path: "/srv/demo/nouveau",
};

export const releases = [{ tag: "v0.0.54", prerelease: false }];

export const cars = [
  car("CAR_0", "demo_coupe", "rouge", "", "", "none"),
  car("CAR_1", "demo_coupe", "blanc", "", "", "none"),
  car("CAR_2", "demo_berline", "gris", "", "", "auto"),
  car("CAR_3", "demo_berline", "bleu", "", "", "auto"),
  car("CAR_4", "demo_camion", "livraison", "Trafic 1", "Transport", "fixed"),
  car("CAR_5", "demo_camion", "chantier", "Trafic 2", "Transport", "fixed"),
  car("CAR_6", "demo_utilitaire", "blanc", "Trafic 3", "Artisans", "fixed"),
  car("DISABLED_CAR_0", "demo_bus", "ville", "Trafic 4", "Transport", "fixed", false),
];

export const content = {
  cars: [
    { name: "demo_berline", skins: ["bleu", "gris"], has_data: true },
    { name: "demo_bus", skins: ["ville"], has_data: true },
    { name: "demo_camion", skins: ["chantier", "livraison"], has_data: true },
    { name: "demo_coupe", skins: ["blanc", "rouge"], has_data: true },
    { name: "demo_utilitaire", skins: ["blanc"], has_data: false },
  ],
  tracks: [
    { name: "demo_corniche", layouts: ["boucle", "montee"], has_ai: true },
    { name: "demo_circuit", layouts: [], has_ai: false },
  ],
};

export const serverCfg = `[SERVER]
NAME=Balade du soir
PASSWORD=
ADMIN_PASSWORD=demonstration
TRACK=demo_corniche
CONFIG_TRACK=boucle
MAX_CLIENTS=8
UDP_PORT=9600
TCP_PORT=9600
HTTP_PORT=8081
SUN_ANGLE=48
TIME_OF_DAY_MULT=1
REGISTER_TO_LOBBY=0

[PRACTICE]
NAME=Balade
TIME=120
INFINITE=1

[WEATHER_0]
GRAPHICS=3_clear
BASE_TEMPERATURE_AMBIENT=18
BASE_TEMPERATURE_ROAD=6
`;

export const extraCfg = `# Enable AI traffic
EnableAi: true
# Enable new CSP weather handling. Allows rain and smooth weather transitions
EnableWeatherFx: true
# Maximum ping before autokick
MaxPing: 500
# Port to control the server using Source RCON protocol. 0 to disable.
RconPort: 9700
AiParams:
  # Soft player limit. 0 to disable.
  MaxPlayerCount: 0
  # Default maximum AI speed
  MaxSpeedKph: 80
  # Speed offset for right lanes
  RightLaneOffsetKph: 10
  # Number of AI cars per player the server will try to keep
  AiPerPlayerTargetCount: 10
  # Apply scale to some traffic density related settings
  TrafficDensity: 0.8
  # Enable two way traffic
  TwoWayTraffic: false
`;

const files = ["cfg/entry_list.ini", "cfg/extra_cfg.yml", "cfg/server_cfg.ini", "admins.txt"];
export const backups = [
  { id: "demo-3", created_at: ago(3), version: "v0.0.54", kind: "auto", scope: "config", size: 18432, files },
  { id: "demo-2", created_at: ago(26), version: "v0.0.54", kind: "pre_edit", scope: "config", size: 18190, files },
  { id: "demo-1", created_at: ago(70), version: "v0.0.54", kind: "manual", scope: "config", size: 17920, files },
];

export const operations = [
  { action: "server_start", status: "ok", detail: "PID 4242", created_at: ago(2.4) },
  { action: "config_saved", status: "ok", detail: "entry_list.ini", created_at: ago(2.6) },
  { action: "server_stop", status: "ok", detail: "code de sortie 0", created_at: ago(2.7) },
  { action: "backup_created", status: "ok", detail: "demo-1", created_at: ago(70) },
];

export const logLines = [
  ["INFO", "INF", "AssettoServer (journal fictif de démonstration)"],
  ["DEBUG", "DBG", "Loading server_cfg.ini from cfg/server_cfg.ini"],
  ["INFO", "INF", "Loaded 7 cars"],
  ["WARNING", "WRN", "Exemple d'avertissement : données absentes pour demo_utilitaire"],
  ["INFO", "INF", "Starting HTTP server on port 8081"],
  ["INFO", "INF", "Starting update loop"],
  ["ERROR", "ERR", "Exemple d'erreur : un joueur fictif a perdu la connexion"],
  ["INFO", "INF", "Next session: Practice"],
].map(([level, tag, text], index) => ({ level, text: `[20:14:${String(index * 4).padStart(2, "0")} ${tag}] ${text}` }));
