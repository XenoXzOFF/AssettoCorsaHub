import { readFileSync } from "node:fs";
import http from "node:http";
import { UserError } from "./game.js";
import { MIN_PASSWORD } from "./store.js";

const asset = (name) => readFileSync(new URL(`../public/${name}`, import.meta.url));
const STATIC = {
  "/": ["index.html", "text/html; charset=utf-8"],
  "/demo": ["demo.html", "text/html; charset=utf-8"],
  "/app.js": ["app.js", "text/javascript; charset=utf-8"],
  "/demo.js": ["demo.js", "text/javascript; charset=utf-8"],
  "/style.css": ["style.css", "text/css; charset=utf-8"],
  "/favicon.svg": ["favicon.svg", "image/svg+xml"],
};
const MAX_BODY = 1_000_000;
const MAX_FAILURES = 10;
const FAILURE_WINDOW = 10 * 60 * 1000;

export function createApp({ store, game }) {
  const files = new Map(Object.entries(STATIC).map(([path, [name, type]]) => [path, { body: asset(name), type }]));
  const failures = new Map();

  const routes = {
    "GET /api/overview": () => game.overview(),
    "GET /api/content": () => game.content(),
    "GET /api/settings": () => game.settings(),
    "PUT /api/settings": ({ body }) => game.saveSettings(body),
    "GET /api/grid": () => game.grid(),
    "PUT /api/grid": ({ body }) => game.saveGrid(body),
    "GET /api/traffic": () => game.traffic(),
    "PUT /api/traffic": ({ body }) => game.saveTraffic(body),
    "GET /api/presets": () => store.presets(),
    "POST /api/presets": ({ body }) => (game.savePreset(body.name), store.presets()),
    "POST /api/presets/:id/apply": ({ id }) => (game.applyPreset(id), { ok: true }),
    "DELETE /api/presets/:id": ({ id }) => {
      if (!store.deletePreset(id)) throw new UserError(404, "Preset introuvable.");
      return store.presets();
    },
    "GET /api/history": () => store.history(),
    "POST /api/history/:id/restore": ({ id }) => (game.restore(id), store.history()),
    "GET /api/session": ({ user }) => ({ username: user.username }),
    "POST /api/logout": ({ token, response }) => {
      store.logout(token);
      response.setHeader("Set-Cookie", "acp_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0");
      return { ok: true };
    },
    "POST /api/password": ({ body, user, token }) => {
      if (typeof body.next !== "string" || body.next.length < MIN_PASSWORD || body.next.length > 200) {
 throw new UserError(400, `Le nouveau mot de passe doit faire au moins ${MIN_PASSWORD} caractères.`);
      }
      if (!store.changePassword(user.id, String(body.current ?? ""), body.next, token)) {
        throw new UserError(400, "Mot de passe actuel incorrect.");
      }
      return { ok: true };
    },
  };

  function login(request, response, body) {
    const ip = clientIp(request);
    const now = Date.now();
    for (const [key, entry] of failures) if (now - entry.at > FAILURE_WINDOW) failures.delete(key);
    if ((failures.get(ip)?.count ?? 0) >= MAX_FAILURES) {
      throw new UserError(429, "Trop de tentatives. Réessayez dans 10 minutes.");
    }
    const password = String(body.password ?? "");
    const session = password.length <= 200 ? store.login(String(body.username ?? ""), password) : null;
    if (!session) {
      failures.set(ip, { count: (failures.get(ip)?.count ?? 0) + 1, at: now });
      throw new UserError(401, "Identifiants incorrects.");
    }
    failures.delete(ip);
    const secure = request.headers["x-forwarded-proto"] === "https" ? "; Secure" : "";
    response.setHeader(
      "Set-Cookie",
      `acp_session=${session.token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${session.maxAge}${secure}`,
    );
    return { ok: true };
  }

  async function api(request, response, url) {
    const { method } = request;
    if (url.pathname === "/api/health") return { status: store.ping() ? "ok" : "error" };
    let body = {};
    if (method !== "GET") {
      // Un formulaire d'un autre site ne peut pas envoyer ce type sans CORS.
      if (!/^application\/json\b/.test(request.headers["content-type"] ?? "")) {
        throw new UserError(415, "Content-Type application/json attendu.");
      }
      body = await readBody(request);
    }
    if (method === "POST" && url.pathname === "/api/login") return login(request, response, body);

    const token = request.headers.cookie?.match(/(?:^|;\s*)acp_session=([\w-]+)/)?.[1];
    const user = store.session(token);
    if (!user) throw new UserError(401, "Connexion requise.");
    if (method === "GET" && url.pathname === "/api/outline") {
      const image = game.outline(url.searchParams.get("track") ?? "", url.searchParams.get("layout") ?? "");
      if (!image) throw new UserError(404, "Tracé indisponible.");
      return image;
    }
    const id = url.pathname.match(/\/(\d{1,15})(?=\/|$)/)?.[1];
    const route = routes[`${method} ${id ? url.pathname.replace(`/${id}`, "/:id") : url.pathname}`];
    if (!route) throw new UserError(404, "Route inconnue.");
    return route({ body, user, token, response, id: Number(id) });
  }

  return http.createServer(async (request, response) => {
    response.setHeader("X-Content-Type-Options", "nosniff");
    response.setHeader("Referrer-Policy", "same-origin");
    response.setHeader(
      "Content-Security-Policy",
      "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    );
    try {
      const url = new URL(request.url, "http://panel");
      if (url.pathname.startsWith("/api/")) {
        const result = await api(request, response, url);
        response.setHeader("Cache-Control", "no-store");
 if (Buffer.isBuffer(result)) return response.setHeader("Content-Type", "image/png").end(result);
        return json(response, 200, result);
      }
      const file = files.get(url.pathname);
      if (!file || request.method !== "GET") throw new UserError(404, "Page introuvable.");
      response.setHeader("Cache-Control", "no-cache");
      response.setHeader("Content-Type", file.type);
      return response.end(file.body);
    } catch (error) {
      if (error instanceof UserError) return json(response, error.status, { error: error.message });
      console.error(error);
      return json(response, 500, { error: "Erreur interne. Consultez les journaux du panel." });
    }
  });
}

function json(response, status, value) {
  response.statusCode = status;
  response.setHeader("Content-Type", "application/json; charset=utf-8");
  response.end(JSON.stringify(value));
}

// L'en-tête du proxy n'est cru que s'il vient de la machine elle-même.
function clientIp(request) {
  const remote = request.socket.remoteAddress ?? "";
  if (!/^(::1|(::ffff:)?127\.)/.test(remote)) return remote;
  return request.headers["x-forwarded-for"]?.split(",").at(-1).trim() || remote;
}

async function readBody(request) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > MAX_BODY) throw new UserError(413, "Requête trop volumineuse.");
    chunks.push(chunk);
  }
  try {
    const value = JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
    if (value && typeof value === "object" && !Array.isArray(value)) return value;
  } catch {
    /* erreur renvoyée ci-dessous */
  }
  throw new UserError(400, "JSON invalide.");
}
