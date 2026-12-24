// Remplace app/static/js/api.js dans la démonstration. Tout se passe en
// mémoire : ce fichier n'effectue aucune requête réseau.
import * as data from "./demo-data.js";
import { docsPage } from "./demo-docs.js";

const clone = (value) => JSON.parse(JSON.stringify(value));
const db = clone({ ...data });
let signedIn = true;
let revision = 1;
let nextId = 10;
const running = new Map([[1, Date.now() - 2.4 * 3600e3]]);
const jobs = new Map();

const fail = (message) => { throw new Error(message); };
const log = (action, detail = "") =>
  db.operations.unshift({ action, status: "ok", detail, created_at: new Date().toISOString() });

// --- Fichiers de configuration, lus et modifiés ligne par ligne ---------

function iniIndex(section, key) {
  const lines = db.serverCfg.split("\n");
  const start = lines.indexOf(`[${section}]`);
  if (start < 0) return [lines, -1, -1];
  let end = lines.findIndex((line, index) => index > start && line.startsWith("["));
  if (end < 0) end = lines.length;
  return [lines, lines.findIndex((line, i) => i > start && i < end && line.startsWith(`${key}=`)), start];
}

function iniGet(section, key) {
  const [lines, index] = iniIndex(section, key);
  return index < 0 ? null : lines[index].slice(key.length + 1);
}

function iniSet(section, key, value) {
  const [lines, index, start] = iniIndex(section, key);
  if (index >= 0) lines[index] = `${key}=${value}`;
  else if (start >= 0) lines.splice(start + 1, 0, `${key}=${value}`);
  else lines.push(`[${section}]`, `${key}=${value}`, "");
  db.serverCfg = lines.join("\n");
}

const FIELDS = [
  ["SERVER", "NAME", "Nom du serveur", "Général"], ["SERVER", "PASSWORD", "Mot de passe", "Général", "password"],
  ["SERVER", "ADMIN_PASSWORD", "Mot de passe administrateur", "Général", "password"],
  ["SERVER", "MAX_CLIENTS", "Nombre maximum de joueurs", "Général", "number"],
  ["SERVER", "REGISTER_TO_LOBBY", "Publier dans le lobby", "Général", "bool"],
  ["SERVER", "TRACK", "Circuit", "Circuit"], ["SERVER", "CONFIG_TRACK", "Configuration de piste", "Circuit"],
  ["SERVER", "UDP_PORT", "Port UDP", "Réseau", "number"], ["SERVER", "TCP_PORT", "Port TCP", "Réseau", "number"],
  ["SERVER", "HTTP_PORT", "Port HTTP", "Réseau", "number"],
  ["SERVER", "SUN_ANGLE", "Angle du soleil", "Météo", "number"], ["WEATHER_0", "GRAPHICS", "Type de météo", "Météo"],
  ["PRACTICE", "NAME", "Nom de la session", "Pratique"], ["PRACTICE", "TIME", "Durée (minutes)", "Pratique", "number"],
  ["PRACTICE", "INFINITE", "Pratique infinie", "Pratique", "bool"],
];

function extraOptions() {
  let group = "";
  let description = [];
  const options = [];
  for (const line of db.extraCfg.split("\n")) {
    const match = line.match(/^( *)([\w]+):\s*(.*)$/);
    if (line.trim().startsWith("#")) description.push(line.trim().slice(2));
    else if (match) {
      const [, indent, name, value] = match;
      if (!indent) group = "";
      if (value === "") group = name;
      else {
 const type = /^(true|false)$/.test(value) ? "bool" : /^-?[\d.]+$/.test(value) ? "number" : "string";
        options.push({ path: indent ? `${group}.${name}` : name, group: indent ? group : "", name, type,
   value: type === "bool" ? value === "true" : value, description: description.join(" ") });
      }
      description = [];
    }
  }
  return options;
}

function entryList() {
  return db.cars.map((car) => `[${car.id}]\n${Object.entries(car.values)
    .filter(([, value]) => value).map(([key, value]) => `${key}=${value}`).join("\n")}\n`).join("\n");
}

function saved(name) {
  revision += 1;
  db.backups.unshift({ id: `demo-${nextId++}`, created_at: new Date().toISOString(), version: "v0.0.54",
    kind: "pre_edit", scope: "config", size: 18500, files: db.backups[0]?.files ?? ["cfg/server_cfg.ini"] });
  log("config_saved", name);
  return { revision, restart_required: running.has(1) };
}

function renumber() {
  let active = 0;
  let disabled = 0;
  db.cars.forEach((car) => { car.id = car.enabled ? `CAR_${active++}` : `DISABLED_CAR_${disabled++}`; });
}

function editTraffic({ action, ids = [], values = {}, count = 1 }) {
  const chosen = db.cars.filter((car) => ids.includes(car.id));
  const active = (list) => list.some((car) => car.enabled) || fail("AssettoServer exige au moins une voiture active.");
  if (action === "add") {
    if (!values.MODEL) fail("Le modèle de voiture est obligatoire.");
    if (!(count >= 1 && count <= 50)) fail("La démo accepte de 1 à 50 exemplaires.");
    for (let i = 0; i < count; i += 1) db.cars.push({ id: "", enabled: true, ai: values.AI ?? "none", values: { ...values } });
  } else if (action === "update") {
    chosen.forEach((car) => { Object.assign(car.values, values); car.ai = car.values.AI ?? "none"; });
  } else if (action === "remove") {
    const rest = db.cars.filter((car) => !chosen.includes(car));
    active(rest);
    db.cars = rest;
  } else {
    const enabled = action === "enable";
    active(db.cars.map((car) => (chosen.includes(car) ? { ...car, enabled } : car)));
    chosen.forEach((car) => { car.enabled = enabled; });
  }
  renumber();
  return saved("entry_list.ini");
}

// --- Serveur et tâches --------------------------------------------------

function status(id) {
  const started = running.get(id);
  const cars = db.cars.filter((car) => car.enabled);
  const wave = (Math.sin(Date.now() / 9000) + 1) / 2;
  return {
    process: started
      ? { state: "running", pid: 4242, uptime: Math.floor((Date.now() - started) / 1000), cpu_percent: Math.round(40 + wave * 60) / 10,
 memory_bytes: Math.round((310 + wave * 24) * 1024 ** 2), exit_code: null, stopped_at: null }
      : { state: "stopped", pid: null, uptime: 0, cpu_percent: 0, memory_bytes: 0, exit_code: 0, stopped_at: new Date().toISOString() },
    server: {
      name: iniGet("SERVER", "NAME"), track: iniGet("SERVER", "TRACK"), layout: iniGet("SERVER", "CONFIG_TRACK"),
      udp_port: iniGet("SERVER", "UDP_PORT"), tcp_port: iniGet("SERVER", "TCP_PORT"), http_port: iniGet("SERVER", "HTTP_PORT"),
      max_clients: iniGet("SERVER", "MAX_CLIENTS"), weather: iniGet("WEATHER_0", "GRAPHICS"),
      cars: cars.length, ai_cars: cars.filter((car) => car.ai !== "none").length, disk_free: 182e9,
      live: started ? { players: 3, weather: "Clear", ambient: 18, road: 24, public_ip: "203.0.113.10" } : null,
    },
  };
}

function startJob(finish) {
  const id = `job-${nextId++}`;
  jobs.set(id, { percent: 0, finish });
  return { job: id };
}

const STEPS = [[10, "Téléchargement simulé"], [60, "Contrôle de l'archive simulé"], [75, "Extraction simulée"], [90, "Mise en place simulée"]];

function jobState(id) {
  const job = jobs.get(id) ?? fail("Tâche introuvable.");
  job.percent = Math.min(100, job.percent + 7);
  if (job.percent < 100) {
    const [, message] = STEPS.findLast(([limit]) => job.percent >= limit) ?? [0, "Préparation"];
    return { state: "running", percent: job.percent, message };
  }
  job.result ??= job.finish();
  return { state: "done", percent: 100, message: "Opération simulée terminée", result: job.result };
}

// --- Routes d'une installation -------------------------------------------

function installationRoute(item, method, path, query, body) {
  const [section, second, third, fourth] = path.split("/").map(decodeURIComponent);
  const write = method !== "GET";
  switch (section) {
    case "status": return status(item.id);
    case "diagnostic": return { running: running.has(item.id), firewall: null,
      ports: [["tcp", 9600], ["udp", 9600], ["http", 8081]].map(([kind, port]) => ({ kind, port, answers: running.has(item.id) })),
      attempt: { player: "Pilote fictif", result: "accepted", detail: "" } };
    case "start": running.set(item.id, Date.now()); log("server_start", "PID 4242"); return { ok: true };
    case "stop": running.delete(item.id); log("server_stop", "code de sortie 0"); return { ok: true, graceful: true };
    case "restart": running.set(item.id, Date.now()); log("server_start", "PID 4242"); return { ok: true };
    case "update-check": return { current: item.version, latest: "v0.0.54", different: item.version !== "v0.0.54" };
    case "version": return startJob(() => {
      item.version = body.version || "v0.0.54";
      log(body.mode, item.version);
      return { version: item.version };
    });
    case "remove":
      if (body.confirmation !== item.name) fail("Confirmation incorrecte.");
      db.installations = db.installations.filter((entry) => entry !== item);
      return { ok: true };
    case "logs":
      if (!second) return [{ name: "sortie-panel", size: 2048 }, { name: "log-demo.txt", size: 1024 }];
      return db.logLines.filter((line) => (!query.get("level") || line.level === query.get("level"))
 && line.text.toLowerCase().includes((query.get("search") ?? "").toLowerCase()));
    case "console":
      if (!write) return { available: true };
      if (!running.has(item.id)) fail("Le serveur simulé est arrêté.");
      return { output: `Réponse simulée à « ${body.command} »` };
    case "config": {
      const key = { "server_cfg.ini": "serverCfg", "extra_cfg.yml": "extraCfg" }[second];
      if (!write) return { text: key ? db[key] : entryList(), revision };
      if (!key) fail("Dans la démo, ce fichier se modifie depuis la page Trafic IA.");
      db[key] = body.text;
      return saved(second);
    }
    case "forms": return form(second, third, write, body);
    case "traffic": return write ? editTraffic(body) : { cars: db.cars, revision };
    case "content":
      if (!write) return db.content;
      if (fourth !== "delete") fail("L'import de fichiers est désactivé dans la démo.");
      db.content[second] = db.content[second].filter((entry) => entry.name !== third);
      log("content_deleted", third);
      return { ok: true };
    case "browse": return browse(query.get("path") ?? "");
    case "backups": return backups(method, second, third, body);
    default: return fail("Fonction absente de la démo.");
  }
}

function form(name, extra, write, body) {
  if (extra === "infinite-practice") { iniSet("PRACTICE", "INFINITE", "1"); return saved("server_cfg.ini"); }
  if (name === "server") {
    if (!write) {
      const infinite = iniGet("PRACTICE", "INFINITE") === "1";
      return { fields: FIELDS.map(([section, key, label, group, type = "text"]) =>
        ({ id: `${section}.${key}`, label, group, type, help: "", value: iniGet(section, key) })),
      infinite_practice: infinite, warnings: infinite ? [] : ["INFINITE=1 est absent de la section [PRACTICE]."], revision };
    }
    for (const [id, value] of Object.entries(body.changes)) {
      iniSet(...id.split("."), typeof value === "boolean" ? Number(value) : value);
    }
    return saved("server_cfg.ini");
  }
  if (!write) return { options: extraOptions(), revision };
  const types = new Map(extraOptions().map((option) => [option.path, option.type]));
  for (const [path, value] of Object.entries(body.changes)) {
    if (types.get(path) === "number" && !Number.isFinite(Number(String(value).replace(",", ".") || NaN))) fail(`${path} attend un nombre.`);
    const key = path.split(".").pop();
    db.extraCfg = db.extraCfg.replace(new RegExp(`^( *${key}: ).*$`, "m"), (_, start) => start + String(value).replace(",", "."));
  }
  return saved("extra_cfg.yml");
}

function browse(path) {
  const tree = { "": ["cfg/", "content/", "logs/", "AssettoServer"], cfg: ["entry_list.ini", "extra_cfg.yml", "server_cfg.ini"],
    content: ["cars/", "tracks/"], "content/cars": db.content.cars.map((c) => `${c.name}/`), "content/tracks": db.content.tracks.map((c) => `${c.name}/`),
    logs: ["log-demo.txt"] };
  return (tree[path] ?? []).map((name) => {
    const directory = name.endsWith("/");
    const label = directory ? name.slice(0, -1) : name;
    return { name: label, path: path ? `${path}/${label}` : label, directory, size: directory ? null : 2048 };
  });
}

function backups(method, id, action, body) {
  if (!id && method === "GET") return db.backups.map(({ files, ...rest }) => ({ ...rest, file_count: files.length }));
  if (!id) {
    const backup = { id: `demo-${nextId++}`, created_at: new Date().toISOString(), version: "v0.0.54", kind: "manual",
      scope: body.scope, size: 18600, files: ["cfg/entry_list.ini", "cfg/extra_cfg.yml", "cfg/server_cfg.ini"] };
    db.backups.unshift(backup);
    log("backup_created", backup.id);
    return backup;
  }
  const backup = db.backups.find((entry) => entry.id === id) ?? fail("Sauvegarde introuvable.");
  if (action === "delete") { db.backups = db.backups.filter((entry) => entry !== backup); log("backup_deleted", id); }
  if (action === "restore") {
    if (running.size) fail("Arrêtez d'abord le serveur.");
    Object.assign(db, { serverCfg: data.serverCfg, extraCfg: data.extraCfg, cars: clone(data.cars) });
    revision += 1;
    log("backup_restored", id);
  }
  return backup;
}

function addInstallation(name, path) {
  const item = { id: nextId++, name, path, available: true, version: "v0.0.54", managed: true, auto_backup_hours: 24 };
  db.installations.push(item);
  return item;
}

function route(method, url, body) {
  const [path, search = ""] = url.split("?");
  const query = new URLSearchParams(search);
  const match = path.match(/^\/installations\/(\d+)(?:\/(.*))?$/);
  if (match) {
    const item = db.installations.find((entry) => entry.id === Number(match[1])) ?? fail("Installation introuvable.");
    return match[2] ? installationRoute(item, method, match[2], query, body) : Object.assign(item, body);
  }
  if (path.startsWith("/jobs/")) return jobState(path.split("/")[2]);
  switch (`${method} ${path}`) {
    case "GET /session": return { authenticated: signedIn, configured: true, named: false, simulation: true, demo: true, csrf: "demo", version: "démo" };
    case "POST /login": signedIn = true; return { csrf: "demo" };
    case "POST /logout": signedIn = false; return { ok: true };
    case "POST /password": return fail("Le mot de passe ne se change pas dans la démo.");
    case "GET /system": return db.system;
    case "GET /releases": return db.releases;
    case "GET /check-path": return { path: query.get("path"), empty: !db.installations.some((i) => i.path === query.get("path")), free: 182e9 };
    case "GET /installations": return db.installations;
    case "POST /installations": return addInstallation(body.name, body.path);
    case "POST /installations/install": return startJob(() => ({ version: "v0.0.54", installation: addInstallation(body.name, body.path) }));
    case "GET /operations": return db.operations;
    case "GET /export": return { installations: db.installations.map(({ name, path: folder }) => ({ name, path: folder })) };
    default: return fail("Fonction absente de la démo.");
  }
}

// --- Même interface publique que le vrai api.js --------------------------

export const extraPages = [["docs", "Documentation", "book", docsPage]];
export const setCsrf = () => {};
export const downloadUrl = () =>
  `data:text/plain;charset=utf-8,${encodeURIComponent("Fichier fictif de la démonstration d'AssettoServer Manager\n")}`;

export async function api(path, { method = "GET", body } = {}) {
  await new Promise((resolve) => { setTimeout(resolve, 60); });
  return clone(route(method, path, body));
}

export function stream(path, onData, onFailure = () => {}) {
  let timer;
  const stop = () => clearInterval(timer);
  const source = path.replace(/\/events$/, path.startsWith("/jobs/") ? "" : "/status");
  const tick = () => {
    try {
      onData(clone(route("GET", source)), stop);
    } catch (error) {
      stop();
      onFailure(error.message);
    }
  };
  timer = setInterval(tick, path.startsWith("/jobs/") ? 180 : 2000);
  return stop;
}
