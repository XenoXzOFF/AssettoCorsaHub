import { statSync } from "node:fs";
import { join, resolve } from "node:path";
import { createApp } from "./app.js";
import { Game } from "./game.js";
import { Store } from "./store.js";

function directory(name) {
  const path = process.env[name];
  if (!path || !statSync(path, { throwIfNoEntry: false })?.isDirectory()) {
    console.error(`${name} doit désigner un dossier existant et accessible.`);
    process.exit(1);
  }
  return resolve(path);
}

const cfgDir = directory("AC_SERVER_CFG_DIR");
const contentDir = directory("AC_SERVER_CONTENT_DIR");
const store = new Store(join(resolve(process.env.AC_PANEL_DATA || "data"), "database", "panel.db"));
try {
  store.ensureAdmin(process.env.ADMIN_PASSWORD);
} catch (error) {
  console.error(error.message);
  process.exit(1);
}

const host = process.env.HOST || "127.0.0.1";
const port = Number(process.env.PORT || 8080);
const server = createApp({ store, game: new Game({ cfgDir, contentDir, store }) });
server.listen(port, host, () => console.log(`Panel disponible sur http://${host}:${port}`));

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.once(signal, () => {
    server.close(() => {
      store.close();
      process.exit(0);
    });
    server.closeIdleConnections();
    setTimeout(() => process.exit(0), 5000).unref();
  });
}
