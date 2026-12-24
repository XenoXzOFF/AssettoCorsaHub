// Construction du DOM. Les textes passent toujours par des nœuds texte :
// aucune donnée du serveur n'est interprétée comme du HTML.
import { locale, t } from "./i18n.js";
import { play, reduced } from "./motion.js";

const ICONS = {
  gauge: '<path d="M12 14l4-4"/><path d="M3.3 19a10 10 0 1 1 17.4 0"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  download: '<path d="M12 4v11m-5-5 5 5 5-5M4 20h16"/>',
  power: '<path d="M12 3v9"/><path d="M18.4 6.6a9 9 0 1 1-12.8 0"/>',
  terminal: '<path d="m5 8 4 4-4 4M12 17h7"/>',
  car: '<path d="M5 16V12l2-5h10l2 5v4z"/><path d="M5 12h14M7 16v2m10-2v2"/>',
  sliders: '<path d="M4 8h9m5 0h2M4 16h2m5 0h9"/><circle cx="15.5" cy="8" r="2.5"/><circle cx="8.5" cy="16" r="2.5"/>',
  folder: '<path d="M3 6h6l2 2h10v11H3z"/>',
  archive: '<path d="M3 5h18v4H3zM5 9v11h14V9M10 13h4"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1m-8.6 8.6-2.1 2.1"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.500-1-8-4-8-9V6z"/>',
  book: '<path d="M12 6c-2-1.500-5-2-9-2v14c4 0 7 .5 9 2 2-1.500 5-2 9-2V4c-4 0-7 .5-9 2zM12 6v14"/>',
  eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
};

export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = ICONS[name]; // Constantes ci-dessus uniquement.
  return svg;
}

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (["value", "checked", "disabled", "hidden", "selected"].includes(key)) node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

export function toast(message, bad = false) {
  const node = h("div", { class: bad ? "toast bad" : "toast" }, message);
  document.getElementById("toasts").append(node);
  setTimeout(async () => {
    const leaving = play(node, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(24px)" }],
      { duration: 200, fill: "forwards" });
    await leaving?.finished.catch(() => {});
    node.remove();
  }, bad ? 8000 : 4000);
}

// Bouton qui se désactive pendant l'action et affiche ses erreurs.
export function button(label, action, kind = "") {
  const node = h("button", { type: "button", class: `btn ${kind}` }, t(label));
  node.addEventListener("click", async () => {
    node.disabled = true;
    try {
      await action();
    } catch (error) {
      toast(error.message, true);
    } finally {
      node.disabled = false;
    }
  });
  return node;
}

export function field(label, input, help) {
  return h("label", { class: "field" }, h("span", {}, t(label)), input, help && h("small", {}, t(help)));
}

let secretId = 0;

// Champ de mot de passe, masqué par défaut, avec un bouton pour l'afficher.
export function secret(label, props = {}, help) {
  const id = `secret-${++secretId}`;
  const input = h("input", { type: "password", autocomplete: "off", ...props, id });
  const toggle = h("button", { type: "button", class: "reveal", "aria-label": t("Afficher le mot de passe"), "aria-pressed": "false" }, icon("eye"));
  toggle.addEventListener("click", () => {
    const shown = input.type === "password";
    input.type = shown ? "text" : "password";
    toggle.setAttribute("aria-pressed", String(shown));
    toggle.setAttribute("aria-label", t(shown ? "Masquer le mot de passe" : "Afficher le mot de passe"));
  });
  return { input, node: h("div", { class: "field" }, h("label", { for: id }, t(label)),
    h("div", { class: "secret" }, input, toggle), help && h("small", {}, t(help))) };
}
export function check(label, checked = false, onchange) {
  const input = h("input", { type: "checkbox", checked, onchange });
  return { input, node: h("label", { class: "check" }, input, h("span", {}, t(label))) };
}

export function select(options, value, props = {}) {
  return h("select", props, options.map(([key, label]) =>
    h("option", { value: key, selected: String(key) === String(value) }, t(label))));
}

export function card(title, ...children) {
  return h("section", { class: "card stack" }, title && h("h2", {}, t(title)), ...children);
}

export function head(title, subtitle, ...actions) {
  return h("header", { class: "head" },
    h("div", {}, h("h1", {}, t(title)), subtitle && h("p", { class: "soft break" }, subtitle)),
    h("div", { class: "row" }, ...actions));
}

export function table(columns, rows, empty = "Aucun élément") {
  if (!rows.length) return h("p", { class: "muted" }, t(empty));
  return h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, columns.map((c) => h("th", { scope: "col" }, typeof c === "string" ? t(c) : c)))),
    h("tbody", {}, rows)));
}

export function facts(entries) {
  return h("dl", { class: "facts" }, entries.map(([key, value]) =>
    [h("dt", {}, t(key)), h("dd", {}, value === null || value === undefined || value === "" ? "—" : value)]));
}

export function tabs(entries) {
  const body = h("div", {});
  const bar = h("div", { class: "tabs", role: "tablist" });
  const mark = h("span", { class: "tab-mark", "aria-hidden": "true" });
  let current = 0;
  // Le trait glisse vers l'onglet choisi, et suit la barre si elle change de largeur.
  const place = () => {
    const tab = bar.children[current];
    if (tab.offsetWidth) mark.style.transform = `translate(${tab.offsetLeft}px, ${tab.offsetTop + tab.offsetHeight - 2}px) scaleX(${tab.offsetWidth})`;
  };
  const open = async (index) => {
    const side = Math.sign(index - current) * 16;
    current = index;
    bar.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-selected", String(i === index)));
    place();
    try {
      const content = await entries[index][1]();
      if (current !== index) return;
      body.replaceChildren(content);
      if (side) play(body, [{ opacity: 0, transform: `translateX(${side}px)` }, { opacity: 1, transform: "none" }], { duration: 260 });
    } catch (error) {
      body.replaceChildren(h("p", { class: "notice bad" }, error.message));
    }
  };
  entries.forEach(([label], index) =>
    bar.append(h("button", { type: "button", role: "tab", onclick: () => open(index) }, t(label))));
  bar.append(mark);
  new ResizeObserver(place).observe(bar);
  open(0);
  return h("div", { class: "stack" }, bar, body);
}

export function modal(title, content, buttons) {
  const dialog = h("dialog", {}, h("div", { class: "stack" },
    h("h2", {}, t(title)), content, h("div", { class: "row end" }, buttons)));
  // Laisse à la fenêtre le temps de se refermer avant de la retirer.
  dialog.addEventListener("close", () => setTimeout(() => dialog.remove(), reduced() ? 0 : 200));
  document.body.append(dialog);
  dialog.showModal();
  return dialog;
}

// Demande une confirmation ; `phrase` impose de recopier un nom exact.
export function confirmAction(title, message, { action = "Confirmer", phrase, extra } = {}) {
  return new Promise((resolve) => {
    const input = phrase && h("input", { autocomplete: "off" });
    const ok = h("button", { type: "button", class: "btn danger", disabled: Boolean(phrase) }, t(action));
    const cancel = h("button", { type: "button", class: "btn" }, t("Annuler"));
    input?.addEventListener("input", () => { ok.disabled = input.value !== phrase; });
    const dialog = modal(title, h("div", { class: "stack" }, h("p", { class: "soft" }, message),
      phrase && h("label", { class: "field" }, h("span", {}, t("Saisissez « {phrase} »", { phrase })), input),
      extra), [cancel, ok]);
    let answer = false;
    ok.addEventListener("click", () => { answer = true; dialog.close(); });
    cancel.addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => resolve(answer));
  });
}

export const bytes = (value) => {
  if (value === null || value === undefined) return "—";
  const units = ["o", "Kio", "Mio", "Gio", "Tio"];
  let index = 0;
  while (value >= 1024 && index < units.length - 1) { value /= 1024; index += 1; }
  return `${value.toLocaleString(locale(), { maximumFractionDigits: index > 2 ? 1 : 0 })} ${units[index]}`;
};

export const date = (value) => value
  ? new Date(value).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" }) : "—";

export const duration = (seconds) => {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${hours} h ${String(minutes).padStart(2, "0")}` : `${minutes} min ${String(seconds % 60).padStart(2, "0")}`;
};
