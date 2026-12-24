import { createHash } from "node:crypto";
import { accessSync, constants, existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import http from "node:http";
import { join } from "node:path";
import { Ini } from "./ini.js";

export class UserError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const SERVER = "server_cfg.ini";
const GRID = "entry_list.ini";
const EXTRA = "extra_cfg.yml";
export const FILES = [SERVER, GRID, EXTRA];

const text = (max) => ({ type: "text", max });
const int = (min, max) => ({ type: "int", min, max });
const bool = { type: "bool" };

// Seules ces clés de [SERVER] sont modifiables depuis les réglages.
const SETTINGS = {
  NAME: text(120),
  TRACK: text(120),
  CONFIG_TRACK: text(120),
  MAX_CLIENTS: int(1, 255),
  PASSWORD: text(64),
  ADMIN_PASSWORD: text(64),
  UDP_PORT: int(1, 65535),
  TCP_PORT: int(1, 65535),
  HTTP_PORT: int(1, 65535),
  CLIENT_SEND_INTERVAL_HZ: int(10, 60),
  REGISTER_TO_LOBBY: bool,
  PICKUP_MODE_ENABLED: bool,
  LOOP_MODE: bool,
  ABS_ALLOWED: int(0, 2),
  TC_ALLOWED: int(0, 2),
  STABILITY_ALLOWED: bool,
  AUTOCLUTCH_ALLOWED: bool,
  TYRE_BLANKETS_ALLOWED: bool,
  DAMAGE_MULTIPLIER: int(0, 100),
  FUEL_RATE: int(0, 500),
  TYRE_WEAR_RATE: int(0, 500),
  SUN_ANGLE: int(-80, 80),
};

const AI_MODES = ["", "auto", "fixed"];
const digest = (content) => createHash("sha256").update(content).digest("hex").slice(0, 16);
const cars = (ini) =>
  ini.sections
    .map((s) => s.name?.match(/^CAR_(\d+)$/)?.[1])
    .filter((n) => n !== undefined)
    .map(Number)
    .sort((a, b) => a - b);

function cleanText(value, max, label) {
  if (typeof value !== "string" || value.length > max || /[\x00-\x1f]/.test(value)) {
    throw new UserError(400, `${label} : texte invalide (${max} caractères maximum).`);
  }
  return value.trim();
}

function cleanInt(value, min, max, label) {
  const number = Number(value);
  if (value === "" || value === null || !Number.isInteger(number) || number < min || number > max) {
    throw new UserError(400, `${label} : nombre entier entre ${min} et ${max} attendu.`);
  }
  return number;
}

function directories(path) {
  try {
    return readdirSync(path, { withFileTypes: true })
      .filter((e) => e.isDirectory() || e.isSymbolicLink())
      .map((e) => e.name)
      .sort((a, b) => a.localeCompare(b));
  } catch {
    return [];
  }
}

// Les fichiers ui_*.json des mods sont souvent du JSON invalide : on ne lit
// que les champs utiles, sans exiger un document correct.
function uiFields(file, ...fields) {
  let raw = "";
  try {
    raw = readFileSync(file, "utf8");
  } catch {
    /* fichier facultatif */
  }
  return fields.map((field) => raw.match(new RegExp(`"${field}"\\s*:\\s*"?([^",\\r\\n}]*)`))?.[1].trim() ?? "");
}

export class Game {
  constructor({ cfgDir, contentDir, store }) {
    this.cfgDir = cfgDir;
    this.contentDir = contentDir;
    this.store = store;
    this.cache = null;
  }

  read(name) {
    const path = join(this.cfgDir, name);
    if (!existsSync(path)) return { exists: false, content: "", version: digest("") };
    const content = readFileSync(path, "utf8");
    return { exists: true, content, version: digest(content) };
  }

  writable() {
    try {
      for (const name of FILES) {
 const path = join(this.cfgDir, name);
        accessSync(existsSync(path) ? path : this.cfgDir, constants.W_OK);
      }
      return true;
    } catch {
      return false;
    }
  }

  // Écrit sur place pour garder propriétaire et permissions. L'ancien contenu
  // est historisé avant, et remis en place si une écriture du lot échoue.
  write(changes, reason) {
    const pending = Object.entries(changes)
      .map(([name, content]) => ({ name, content, before: this.read(name) }))
      .filter(({ content, before }) => !before.exists || before.content !== content);
    if (pending.length === 0) return;
    if (!this.writable()) {
      throw new UserError(403, "Le dossier cfg est en lecture seule pour le panel (voir AC_SERVER_ACCESS dans le README).");
    }
    for (const { name, before } of pending) {
      if (before.exists) this.store.addHistory(name, before.content, reason);
    }
    const done = [];
    try {
      for (const change of pending) {
        done.push(change);
        writeFileSync(join(this.cfgDir, change.name), change.content);
      }
    } catch (error) {
      for (const { name, before } of done) {
 if (before.exists) writeFileSync(join(this.cfgDir, name), before.content);
      }
      throw error;
    }
  }

  expect(name, version) {
    const file = this.read(name);
    if (file.version !== version) {
      throw new UserError(409, `${name} a été modifié entre-temps. Rechargez la page avant d'enregistrer.`);
    }
    return file;
  }

  content() {
    if (this.cache && Date.now() - this.cache.at < 30_000) return this.cache.value;
    const carsDir = join(this.contentDir, "cars");
    const tracksDir = join(this.contentDir, "tracks");
    const carList = directories(carsDir).map((id) => ({
      id,
      name: uiFields(join(carsDir, id, "ui", "ui_car.json"), "name")[0] || id,
      skins: directories(join(carsDir, id, "skins")),
    }));
    const tracks = directories(tracksDir).flatMap((id) => {
      const root = join(tracksDir, id);
      const layouts = directories(join(root, "ui")).filter((l) => existsSync(join(root, "ui", l, "ui_track.json")));
      return (layouts.length ? layouts : [""]).map((layout) => {
        const [name, pits] = uiFields(join(root, "ui", layout, "ui_track.json"), "name", "pitboxes");
        const ai = join(root, layout, "ai");
 return {
   id,
   layout,
          name: name || id,
   pits: Number.parseInt(pits, 10) || null,
   spline: ["fast_lane.ai", "fast_lane.aip"].some((f) => existsSync(join(ai, f))),
        };
      });
    });
    const value = { cars: carList, tracks };
    this.cache = { at: Date.now(), value };
    return value;
  }

  findTrack(id, layout) {
    return this.content().tracks.find((t) => t.id === id && t.layout === layout);
  }

  outline(id, layout) {
    if (!this.findTrack(id, layout)) return null;
    const file = join(this.contentDir, "tracks", id, "ui", layout, "outline.png");
    return existsSync(file) ? readFileSync(file) : null;
  }

  settings() {
    const file = this.read(SERVER);
    const ini = new Ini(file.content);
    const values = {};
    for (const key of Object.keys(SETTINGS)) values[key] = ini.get("SERVER", key) ?? "";
    // AssettoServer accepte « csp/<version>/../piste » : on n'affiche que la piste.
    values.TRACK = values.TRACK.split("/").at(-1);
    return { values, version: file.version };
  }

  saveSettings({ values, version }) {
    if (!values || typeof values !== "object") throw new UserError(400, "Réglages manquants.");
    const ini = new Ini(this.expect(SERVER, version).content);
    const current = this.settings().values;
    for (const [key, value] of Object.entries(values)) {
      const rule = Object.hasOwn(SETTINGS, key) ? SETTINGS[key] : null;
      if (!rule) throw new UserError(400, `Réglage inconnu : ${key}`);
      if (String(value) === current[key]) continue;
      if (rule.type === "text") ini.set("SERVER", key, cleanText(value, rule.max, key));
      else if (rule.type === "bool") ini.set("SERVER", key, cleanInt(value, 0, 1, key));
      else ini.set("SERVER", key, cleanInt(value, rule.min, rule.max, key));
    }
    const track = String(values.TRACK ?? current.TRACK);
    const layout = String(values.CONFIG_TRACK ?? current.CONFIG_TRACK);
    if (track !== current.TRACK || layout !== current.CONFIG_TRACK) {
      if (!this.findTrack(track, layout)) throw new UserError(400, "Circuit ou tracé absent du dossier content.");
      const raw = new Ini(this.read(SERVER).content).get("SERVER", "TRACK") ?? "";
      ini.set("SERVER", "TRACK", raw.slice(0, raw.lastIndexOf("/") + 1) + track);
    }
    this.write({ [SERVER]: ini.toString() }, "Réglages modifiés");
    return this.settings();
  }

  grid() {
    const file = this.read(GRID);
    const ini = new Ini(file.content);
    const entries = cars(ini).map((number) => {
      const pairs = ini.pairs(`CAR_${number}`);
      const value = (key) => pairs.get(key) ?? "";
      return {
        source: number,
        model: value("MODEL"),
        skin: value("SKIN"),
        driver: value("DRIVERNAME"),
        guid: value("GUID"),
 ballast: Number(value("BALLAST")) || 0,
        restrictor: Number(value("RESTRICTOR")) || 0,
        ai: AI_MODES.includes(value("AI").toLowerCase()) ? value("AI").toLowerCase() : "",
      };
    });
    return { entries, version: file.version };
  }

  saveGrid({ entries, version }) {
    if (!Array.isArray(entries) || entries.length === 0 || entries.length > 255) {
      throw new UserError(400, "La grille doit contenir entre 1 et 255 voitures.");
    }
    const ini = new Ini(this.expect(GRID, version).content);
    const known = new Map(this.content().cars.map((car) => [car.id, car]));
    const previous = new Map(this.grid().entries.map((entry) => [entry.source, entry]));
    const sections = entries.map((entry, index) => {
      const label = `Voiture ${index + 1}`;
      const model = cleanText(entry?.model, 120, `${label}, modèle`);
      const skin = cleanText(entry.skin, 120, `${label}, livrée`);
      const before = previous.get(entry.source);
      // Une entrée existante reste acceptée même si son mod manque en local.
      if (before?.model !== model || before?.skin !== skin) {
        const car = known.get(model);
        if (!car) throw new UserError(400, `${label} : modèle « ${model} » absent du dossier content.`);
        if (skin && !car.skins.includes(skin)) throw new UserError(400, `${label} : livrée « ${skin} » introuvable.`);
      }
      const guid = cleanText(entry.guid, 200, `${label}, GUID`);
      if (!/^(\d{17}(;\d{17})*)?$/.test(guid)) throw new UserError(400, `${label} : SteamID64 attendu (17 chiffres).`);
      if (!AI_MODES.includes(entry.ai)) throw new UserError(400, `${label} : mode IA invalide.`);
      const pairs = before ? ini.pairs(`CAR_${entry.source}`) : new Map([["SPECTATOR_MODE", "0"], ["TEAM", ""]]);
      pairs.set("MODEL", model);
      pairs.set("SKIN", skin);
      pairs.set("DRIVERNAME", cleanText(entry.driver, 80, `${label}, pilote`));
      pairs.set("GUID", guid);
      pairs.set("BALLAST", cleanInt(entry.ballast, 0, 1000, `${label}, lest`));
      pairs.set("RESTRICTOR", cleanInt(entry.restrictor, 0, 400, `${label}, bride`));
      if (entry.ai) pairs.set("AI", entry.ai);
      else pairs.delete("AI");
      return {
        name: `CAR_${index}`,
        header: `[CAR_${index}]`,
        lines: [...[...pairs].map(([key, value]) => `${key}=${value}`), ""],
      };
    });
    ini.sections = [...ini.sections.filter((s) => !/^CAR_\d+$/.test(s.name ?? "")), ...sections];
    // CARS doit lister chaque modèle présent sur la grille.
    const server = new Ini(this.read(SERVER).content);
    server.set("SERVER", "CARS", [...new Set(entries.map((e) => e.model.trim()))].join(";"));
    this.write({ [GRID]: ini.toString(), [SERVER]: server.toString() }, "Grille modifiée");
    return this.grid();
  }

  traffic() {
    const file = this.read(EXTRA);
    const { TRACK, CONFIG_TRACK } = this.settings().values;
    return {
      text: file.content,
      exists: file.exists,
      version: file.version,
      enabled: /^EnableAi:\s*true\s*(#.*)?$/im.test(file.content),
      aiCars: this.grid().entries.filter((e) => e.ai).length,
      spline: this.findTrack(TRACK, CONFIG_TRACK)?.spline ?? false,
    };
  }

  saveTraffic({ text: content, version }) {
    if (typeof content !== "string" || content.length > 500_000) throw new UserError(400, "Contenu invalide.");
    const line = content.split(/\r?\n/).findIndex((l) => /^ *\t/.test(l));
    if (line >= 0) throw new UserError(400, `Ligne ${line + 1} : le YAML interdit les tabulations en début de ligne.`);
    this.expect(EXTRA, version);
    this.write({ [EXTRA]: content }, "Trafic IA modifié");
    return this.traffic();
  }

  savePreset(name) {
    const label = cleanText(name, 60, "Nom");
    if (!label) throw new UserError(400, "Donnez un nom au preset.");
    const files = Object.fromEntries(
      FILES.map((file) => [file, this.read(file)]).filter(([, f]) => f.exists).map(([file, f]) => [file, f.content]),
    );
    const { TRACK, CONFIG_TRACK } = this.settings().values;
    const track = this.findTrack(TRACK, CONFIG_TRACK)?.name ?? TRACK;
    if (!this.store.addPreset(label, files, track, this.grid().entries.length)) {
      throw new UserError(409, "Un preset porte déjà ce nom.");
    }
  }

  applyPreset(id) {
    const preset = this.store.preset(id);
    if (!preset) throw new UserError(404, "Preset introuvable.");
    this.write(preset.files, `Preset « ${preset.name} » appliqué`);
  }

  restore(id) {
    const entry = this.store.historyEntry(id);
    if (!entry || !FILES.includes(entry.file)) throw new UserError(404, "Version introuvable.");
    this.write({ [entry.file]: entry.content }, "Version précédente rétablie");
  }

  // Interroge l'API HTTP publique du serveur de jeu, sur la même machine.
  async live() {
    const port = Number(new Ini(this.read(SERVER).content).get("SERVER", "HTTP_PORT"));
    if (!Number.isInteger(port) || port < 1 || port > 65535) return { online: false };
    try {
      const info = await getJson(port, "/INFO");
      const detail = await getJson(port, "/JSON|0").catch(() => null);
      return {
        online: true,
        clients: Number(info.clients) || 0,
 maxClients: Number(info.maxclients) || 0,
        timeLeft: Number(info.timeleft) || 0,
 drivers: (detail?.Cars ?? [])
   .map((car, index) => ({ index, name: String(car.DriverName ?? ""), connected: car.IsConnected === true }))
   .filter((car) => car.connected),
      };
    } catch {
      return { online: false };
    }
  }

  async overview() {
    const { values } = this.settings();
    const names = new Map(this.content().cars.map((car) => [car.id, car.name]));
    return {
      name: values.NAME,
      maxClients: Number(values.MAX_CLIENTS) || 0,
      track: this.findTrack(values.TRACK, values.CONFIG_TRACK) ?? {
 id: values.TRACK, layout: values.CONFIG_TRACK, name: values.TRACK, pits: null, spline: false, missing: true,
      },
      entries: this.grid().entries.map((e) => ({ ...e, guid: undefined, name: names.get(e.model) ?? e.model })),
      traffic: this.traffic().enabled,
      writable: this.writable(),
      live: await this.live(),
    };
  }
}

function getJson(port, path) {
  return new Promise((resolve, reject) => {
    const request = http.get({ host: "127.0.0.1", port, path, timeout: 1500 }, (response) => {
      let body = "";
      response.setEncoding("utf8");
      response.on("data", (chunk) => {
        body += chunk;
        if (body.length > 1_000_000) request.destroy(new Error("Réponse trop longue"));
      });
      response.on("end", () => {
        try {
   if (response.statusCode !== 200) throw new Error(`HTTP ${response.statusCode}`);
   resolve(JSON.parse(body));
        } catch (error) {
   reject(error);
        }
      });
    });
    request.on("timeout", () => request.destroy(new Error("Délai dépassé")));
    request.on("error", reject);
  });
}
