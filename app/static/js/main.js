// Point d'entrée : session, navigation et choix de l'installation.
import { api, extraPages, setCsrf } from "./api.js";
import { button, field, h, icon, secret, select, toast } from "./dom.js";
import { t } from "./i18n.js";
import { moveNavMark } from "./motion.js";
import * as files from "./pages-files.js";
import * as config from "./pages-config.js";
import * as server from "./pages-server.js";
import * as system from "./pages-system.js";
import { setupForm } from "./setup.js";

const PAGES = [
  ["dashboard", "Dashboard", "gauge", server.dashboard, true],
  ["installations", "Installations", "server", system.installations],
  ["install", "Installation AssettoServer", "download", system.wizard],
  ["server", "Gestion du serveur", "power", server.management, true],
  ["logs", "Console et logs", "terminal", server.logs, true],
  ["traffic", "Trafic IA", "car", config.traffic, true],
  ["config", "Configuration générale", "sliders", config.general, true],
  ["content", "Contenu", "folder", files.content, true],
  ["backups", "Sauvegardes", "archive", files.backups, true],
  ["settings", "Paramètres", "settings", system.settings],
  ["security", "Sécurité", "shield", system.security],
  ...extraPages,
];

const legal = () => h("footer", { class: "legal" }, h("p", {}, "© 2026 XenoXzOFF"),
  h("p", {}, t("Logiciel libre sous licence MIT, indépendant de Kunos Simulazioni")));

const root = document.getElementById("app");
const state = { items: [], id: Number(localStorage.getItem("asm:installation")), session: null };
let cleanups = [];
let renderId = 0;

function leave() {
  cleanups.forEach((clean) => clean());
  cleanups = [];
}

function showLogin(session) {
  leave();
  renderId += 1;
  document.querySelectorAll("dialog").forEach((dialog) => dialog.close());
  const brand = h("div", { class: "brand" }, h("img", { src: new URL("../img/favicon.svg", import.meta.url).href, alt: "" }), "AssettoServer Manager");
  if (!session.configured) {
    root.replaceChildren(h("main", { class: "login" }, setupForm(brand, boot), legal()));
    return;
  }
  const name = h("input", { autocomplete: "username", required: true });
  const { input: password, node: passwordField } = secret("Mot de passe administrateur", { autocomplete: "current-password", required: true });
  const submit = h("button", { class: "btn primary" }, t("Se connecter"));
  const form = h("form", { class: "card stack" }, brand, session.named && field("Nom", name), passwordField, submit);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    try {
      await api("/login", { method: "POST", body: { name: name.value, password: password.value } });
      await boot();
    } catch (error) {
      toast(error.message, true);
      password.select();
    } finally {
      submit.disabled = false;
    }
  });
  root.replaceChildren(h("main", { class: "login" }, form, legal()));
  (session.named ? name : password).focus();
}

async function refresh() {
  state.items = await api("/installations");
  if (!state.items.some((item) => item.id === state.id)) state.id = state.items[0]?.id ?? 0;
}

async function render() {
  leave();
  const current = ++renderId;
  const [name, ...path] = (location.hash.slice(2) || "dashboard").split("/");
  const page = PAGES.find(([key]) => key === name) ?? PAGES[0];
  const main = h("main", { class: "main" }, h("p", { class: "muted" }, t("Chargement")));
  const picker = select(state.items.map((item) => [item.id, item.name]), state.id, {
    "aria-label": t("Installation active"),
    onchange: (event) => {
      state.id = Number(event.target.value);
      localStorage.setItem("asm:installation", state.id);
      render();
    },
  });
  const brand = () => h("div", { class: "brand" },
    h("img", { src: new URL("../img/favicon.svg", import.meta.url).href, alt: "" }), "AssettoServer Manager");
  const mark = h("span", { class: "nav-mark", "aria-hidden": "true" });
  const shell = h("div", { class: "shell" },
    h("div", { class: "topbar" }, brand(),
      h("button", { type: "button", class: "btn small", "aria-label": t("Menu"), onclick: () => shell.classList.toggle("open") }, icon("menu"))),
    h("aside", { class: "sidebar" }, brand(), state.items.length > 0 && picker,
      h("nav", { class: "nav", "aria-label": t("Navigation principale") }, mark, PAGES.map(([key, label, glyph]) =>
 h("a", { href: `#/${key}`, "aria-current": key === page[0] && "page" }, icon(glyph), t(label)))),
      h("footer", {}, h("small", { class: "muted" }, `Version ${state.session.version}`),
 button("Se déconnecter", async () => {
          await api("/logout", { method: "POST" });
          await boot();
 }, "small"))),
    main);
  root.replaceChildren(...[state.session.simulation && h("div", { class: "banner" },
    t(state.session.demo ? "DEMO – MODE SIMULATION" : "MODE SIMULATION – aucun vrai serveur n'est lancé")), shell].filter(Boolean));
  moveNavMark(shell.querySelector(".nav"), mark);
  document.title = `${t(page[1])} · AssettoServer Manager`;

  const item = state.items.find((entry) => entry.id === state.id);
  const context = {
    item,
    items: state.items,
    session: state.session,
    path,
    base: `/installations/${state.id}`,
    onLeave: (clean) => (current === renderId ? cleanups.push(clean) : clean()),
    reload: async () => { await refresh(); if (current === renderId) await render(); },
    select: (id) => { state.id = id; localStorage.setItem("asm:installation", id); },
    signedOut: boot,
  };
  try {
    const content = page[4] && !item
      ? h("section", { class: "card stack" }, h("h1", {}, t("Aucun serveur enregistré")),
        h("p", { class: "soft" }, t("Installez AssettoServer ou ajoutez une installation existante")),
        h("div", { class: "row" }, h("a", { class: "btn primary", href: "#/install" }, t("Installer AssettoServer")),
          h("a", { class: "btn", href: "#/installations" }, t("Ajouter une installation"))))
      : await page[3](context);
    if (current !== renderId) return;
    // Les éléments n'arrivent en cascade qu'à l'ouverture, pas à chaque mise à jour.
    const view = h("div", { class: "page fresh" }, content);
    main.replaceChildren(view, legal());
    setTimeout(() => view.classList.remove("fresh"), 900);
  } catch (error) {
    if (current === renderId) main.replaceChildren(h("p", { class: "notice bad" }, error.message));
  }
}

async function boot() {
  const session = await api("/session");
  state.session = session;
  if (!session.authenticated) return showLogin(session);
  setCsrf(session.csrf);
  await refresh();
  return render();
}

const start = () => boot().catch((error) => root.replaceChildren(h("p", { class: "boot" }, error.message)));
window.addEventListener("hashchange", () => state.session?.authenticated && render());
window.addEventListener("asm:logout", () => {
  if (state.session?.authenticated) {
    state.session = { ...state.session, authenticated: false };
    start();
  }
});
start();
