import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import http from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { createApp } from "../src/app.js";
import { Game } from "../src/game.js";
import { Ini } from "../src/ini.js";
import { Store } from "../src/store.js";

const PASSWORD = "mot-de-passe-de-test";
const root = mkdtempSync(join(tmpdir(), "acpanel-"));
const cfg = join(root, "cfg");
const content = join(root, "content");
let app, store, gameServer, base, cookie;

const put = (path, text) => {
  mkdirSync(join(path, ".."), { recursive: true });
  writeFileSync(path, text);
};
const file = (name) => readFileSync(join(cfg, name), "utf8");
const listen = (server) => new Promise((done) => server.listen(0, "127.0.0.1", () => done(server.address().port)));

async function call(method, path, body, headers = {}) {
  const response = await fetch(base + path, {
    method,
    headers: { cookie: cookie ?? "", ...(body !== undefined && { "content-type": "application/json" }), ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: response.status, headers: response.headers, data: await response.json().catch(() => null) };
}

before(async () => {
  gameServer = http.createServer((request, response) => {
    const cars = [{ DriverName: "Lea", IsConnected: true }, { DriverName: "", IsConnected: false }];
    response.end(JSON.stringify(request.url === "/INFO" ? { clients: 1, maxclients: 8, timeleft: 600 } : { Cars: cars }));
  });
  const gamePort = await listen(gameServer);
  put(
    join(cfg, "server_cfg.ini"),
    `; commentaire\r\n[SERVER]\r\nNAME=Test\r\nCARS=car_a\r\nTRACK=csp/2144/../ring\r\nCONFIG_TRACK=nord\r\nMAX_CLIENTS=8\r\nHTTP_PORT=${gamePort}\r\nINCONNU=1\r\n\r\n[PRACTICE]\r\nTIME=10\r\n`,
  );
  put(join(cfg, "entry_list.ini"), "[CAR_0]\nMODEL=car_a\nSKIN=rouge\nDRIVERNAME=\nGUID=\nPERSO=garde\n\n[CAR_1]\nMODEL=mod_absent\nSKIN=x\nAI=fixed\n");
  put(join(cfg, "extra_cfg.yml"), "EnableAi: true\n");
  put(join(content, "cars/car_a/ui/ui_car.json"), '{"name": "Voiture A",\n "description": "ligne\ncassee"}');
  mkdirSync(join(content, "cars/car_a/skins/rouge"), { recursive: true });
  mkdirSync(join(content, "cars/car_b/skins/bleu"), { recursive: true });
  put(join(content, "tracks/ring/ui/nord/ui_track.json"), '{"name": "Ring Nord", "pitboxes": "24"}');
  put(join(content, "tracks/ring/ui/nord/outline.png"), "png");
  put(join(content, "tracks/ring/nord/ai/fast_lane.ai"), "x");
  put(join(content, "tracks/ovale/ui/ui_track.json"), '{"name": "Ovale", "pitboxes": 12}');
  store = new Store(join(root, "db", "panel.db"));
  store.ensureAdmin(PASSWORD);
  app = createApp({ store, game: new Game({ cfgDir: cfg, contentDir: content, store }) });
  base = `http://127.0.0.1:${await listen(app)}`;
});

after(() => {
  app.close();
  app.closeAllConnections();
  gameServer.close();
  gameServer.closeAllConnections();
  store.close();
  rmSync(root, { recursive: true, force: true });
});

test("INI : aller-retour identique, y compris BOM et CRLF", () => {
  const text = "\uFEFF; a\r\n[S]\r\nCARS=a;b\r\n\r\n[T]\r\nX = 1\r\n";
  const ini = new Ini(text);
  assert.equal(ini.toString(), text);
  assert.equal(ini.get("S", "CARS"), "a;b");
  assert.throws(() => ini.set("S", "CARS", "a\n[X]"));
});

test("un premier démarrage sans mot de passe solide est refusé", () => {
  const empty = new Store(":memory:");
  assert.throws(() => empty.ensureAdmin("court"), /ADMIN_PASSWORD/);
  empty.close();
});

test("santé publique, le reste exige une connexion", async () => {
  assert.deepEqual((await call("GET", "/api/health")).data, { status: "ok" });
  for (const path of ["overview", "content", "settings", "grid", "traffic", "presets", "history", "outline"]) {
    assert.equal((await call("GET", `/api/${path}`)).status, 401, path);
  }
  assert.equal((await fetch(`${base}/`)).status, 200);
  assert.equal((await fetch(`${base}/demo`)).status, 200);
  assert.equal((await fetch(`${base}/../src/server.js`)).status, 404);
});

test("connexion, protection CSRF et limitation des essais", async () => {
  assert.equal((await call("POST", "/api/login", { username: "admin", password: "faux" })).status, 401);
  const form = await fetch(`${base}/api/login`, { method: "POST", body: "username=admin" });
  assert.equal(form.status, 415);
  const ok = await call("POST", "/api/login", { username: "admin", password: PASSWORD });
  assert.equal(ok.status, 200);
  assert.match(ok.headers.get("set-cookie"), /HttpOnly; SameSite=Strict/);
  cookie = ok.headers.get("set-cookie").split(";")[0];
  const proxy = { "x-forwarded-for": "203.0.113.9" };
  for (let i = 0; i < 10; i++) await call("POST", "/api/login", { username: "admin", password: "faux" }, proxy);
  assert.equal((await call("POST", "/api/login", { username: "admin", password: PASSWORD }, proxy)).status, 429);
});

test("vue d'ensemble : fichiers et état en direct", async () => {
  const { data } = await call("GET", "/api/overview");
  assert.equal(data.track.name, "Ring Nord");
  assert.equal(data.track.spline, true);
  assert.equal(data.entries[0].name, "Voiture A");
  assert.deepEqual([data.live.online, data.live.clients, data.live.drivers[0].name], [true, 1, "Lea"]);
  assert.equal((await call("GET", "/api/outline?track=ring&layout=nord")).status, 200);
  assert.equal((await call("GET", "/api/outline?track=../..&layout=")).status, 404);
});

test("réglages : préfixe CSP, commentaires et clés inconnues conservés", async () => {
  const { data } = await call("GET", "/api/settings");
  assert.equal(data.values.TRACK, "ring");
  const save = (values, version = data.version) => call("PUT", "/api/settings", { values, version });
  assert.equal((await save({ NAME: "a\n[X]" })).status, 400);
  assert.equal((await save({ MAX_CLIENTS: "0" })).status, 400);
  assert.equal((await save({ INCONNU: "2" })).status, 400);
  assert.equal((await save({ TRACK: "inexistant" })).status, 400);
  assert.equal((await save({ NAME: "Nouveau", TRACK: "ovale", CONFIG_TRACK: "" })).status, 200);
  assert.match(file("server_cfg.ini"), /^; commentaire\r\n/);
  assert.match(file("server_cfg.ini"), /TRACK=csp\/2144\/\.\.\/ovale\r\n/);
  assert.match(file("server_cfg.ini"), /INCONNU=1\r\n/);
  assert.equal((await save({ NAME: "Ancien" })).status, 409);
});

test("grille : ajout, mod absent conservé, CARS synchronisé", async () => {
  const { data } = await call("GET", "/api/grid");
  assert.equal(data.entries[1].ai, "fixed");
  const added = { source: null, model: "car_b", skin: "bleu", driver: "Max", guid: "", ballast: 10, restrictor: 0, ai: "auto" };
  const bad = await call("PUT", "/api/grid", { version: data.version, entries: [{ ...added, model: "../x" }] });
  assert.equal(bad.status, 400);
  const saved = await call("PUT", "/api/grid", { version: data.version, entries: [...data.entries, added] });
  assert.equal(saved.status, 200, saved.data.error);
  assert.equal(saved.data.entries.length, 3);
  assert.match(file("entry_list.ini"), /PERSO=garde/);
  assert.match(file("entry_list.ini"), /\[CAR_2\]\n[\s\S]*AI=auto/);
  assert.match(file("server_cfg.ini"), /CARS=car_a;mod_absent;car_b/);
});

test("trafic IA, presets et historique", async () => {
  const { data } = await call("GET", "/api/traffic");
  assert.deepEqual([data.enabled, data.aiCars], [true, 2]);
  assert.equal((await call("POST", "/api/presets", { name: "Soirée" })).status, 200);
  assert.equal((await call("POST", "/api/presets", { name: "Soirée" })).status, 409);
  assert.equal((await call("PUT", "/api/traffic", { text: "\tA: 1", version: data.version })).status, 400);
  assert.equal((await call("PUT", "/api/traffic", { text: "EnableAi: false\n", version: data.version })).data.enabled, false);
  const [preset] = (await call("GET", "/api/presets")).data;
  assert.equal((await call("POST", `/api/presets/${preset.id}/apply`, {})).status, 200);
  assert.equal(file("extra_cfg.yml"), "EnableAi: true\n");
  const [latest] = (await call("GET", "/api/history")).data;
  assert.equal(latest.file, "extra_cfg.yml");
  assert.equal((await call("POST", `/api/history/${latest.id}/restore`, {})).status, 200);
  assert.equal(file("extra_cfg.yml"), "EnableAi: false\n");
  assert.equal((await call("DELETE", `/api/presets/${preset.id}`, {})).data.length, 0);
});

test("mot de passe et déconnexion", async () => {
  assert.equal((await call("POST", "/api/password", { current: "faux", next: "nouveau-mot-de-passe" })).status, 400);
  assert.equal((await call("POST", "/api/password", { current: PASSWORD, next: "court" })).status, 400);
  assert.equal((await call("POST", "/api/password", { current: PASSWORD, next: "nouveau-mot-de-passe" })).status, 200);
  assert.equal((await call("POST", "/api/logout", {})).status, 200);
  assert.equal((await call("GET", "/api/session")).status, 401);
});
