"use strict";
// Interface du panel. Tout texte passe par des nœuds DOM : jamais par innerHTML.
const root = document.getElementById("app");
const notice = document.getElementById("notice");
let dirty = false;
let noticeTimer;
let renderId = 0;

function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

function notify(message, isError = false) {
  clearTimeout(noticeTimer);
  notice.className = isError ? "error" : "";
  notice.textContent = message;
  noticeTimer = setTimeout(() => (notice.textContent = ""), isError ? 8000 : 4000);
}

async function api(method, path, body) {
  if (window.demoApi) return window.demoApi(method, path, body);
  const response = await fetch(`/api/${path}`, {
    method,
    headers: method === "GET" ? {} : { "Content-Type": "application/json" },
    body: method === "GET" ? undefined : JSON.stringify(body ?? {}),
  }).catch(() => {
    throw new Error("Panel injoignable. Vérifiez votre connexion.");
  });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== "login") {
    showLogin();
    throw new Error("Session expirée. Reconnectez-vous.");
  }
  if (!response.ok) throw new Error(data.error || `Erreur ${response.status}`);
  return data;
}

// Désactive le bouton pendant l'action et affiche toute erreur.
function action(label, run, props = {}) {
  return h(
    "button",
    {
      type: "button",
      ...props,
      onclick: async (event) => {
 const button = event.currentTarget;
        button.disabled = true;
 try {
          await run();
        } catch (error) {
          notify(error.message, true);
        } finally {
          button.disabled = false;
        }
      },
    },
    label,
  );
}

const field = (label, control) => h("label", {}, label, control);
const option = (value, label, selected) => h("option", { value, selected: value === selected }, label);
const date = (ms) => new Date(ms).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" });
const head = (title, detail, ...actions) =>
  h("div", { class: "head" }, h("div", {}, h("h1", {}, title), detail && h("p", {}, detail)), h("div", { class: "actions" }, actions));
const aiLabel = { "": "Joueur", auto: "IA ou joueur", fixed: "IA" };
const trackLabel = (t) => (t.layout ? `${t.name} (${t.layout})` : t.name);
const saved = (message) => {
  dirty = false;
  notify(message);
};

const pages = {
  apercu: ["Vue d'ensemble", overviewPage],
  grille: ["Grille", gridPage],
  reglages: ["Réglages", settingsPage],
  trafic: ["Trafic IA", trafficPage],
  presets: ["Presets", presetsPage],
  historique: ["Historique", historyPage],
  compte: ["Compte", accountPage],
};

async function overviewPage() {
  const data = await api("GET", "overview");
  const { live, track } = data;
  const connected = new Map((live.drivers ?? []).map((d) => [d.index, d.name]));
  const image = h("img", {
    alt: `Tracé de ${track.name}`,
    src: window.demoApi ? window.demoOutline : `/api/outline?${new URLSearchParams({ track: track.id, layout: track.layout })}`,
    onerror: (event) => event.target.replaceWith(h("span", { class: "muted" }, "Tracé non fourni par ce circuit")),
  });
  const row = (term, value, tone) => h("div", {}, h("dt", {}, term), h("dd", { class: tone }, value));
  return [
    head(data.name || "Serveur sans nom", live.online ? "Serveur en ligne" : "Serveur hors ligne ou API HTTP injoignable",
      action("Actualiser", render)),
    h("div", { class: "board" },
      h("section", { class: "panel track" },
        h("div", { class: "map" }, image),
 h("div", {}, h("strong", {}, track.name), h("span", { class: "muted" }, track.missing ? "Circuit absent du dossier content" : track.layout || "Tracé principal")),
        h("dl", {},
   row("Pilotes connectés", live.online ? `${live.clients} sur ${live.maxClients}` : "Inconnu", "num"),
          row("Temps restant", live.online ? `${Math.floor(live.timeLeft / 60)} min` : "Inconnu", "num"),
   row("Emplacements au stand", track.pits ?? "Inconnu", "num"),
   row("Trafic IA", data.traffic ? "Activé" : "Désactivé"),
          row("Accès aux fichiers", data.writable ? "Lecture et écriture" : "Lecture seule", data.writable ? "good" : "bad"),
 ),
      ),
      h("section", {},
 h("ol", { class: "sheet" }, data.entries.map((entry, index) =>
   h("li", {},
     h("span", { class: connected.has(index) ? "plate on" : "plate" }, String(index + 1)),
     h("div", {}, h("b", {}, entry.name), h("small", {}, connected.get(index) || entry.driver || entry.skin || "Livrée par défaut")),
     h("span", { class: "muted" }, connected.has(index) ? "En piste" : aiLabel[entry.ai]),
   ))),
      ),
    ),
  ];
}

async function gridPage() {
  const [grid, content] = await Promise.all([api("GET", "grid"), api("GET", "content")]);
  let { entries, version } = grid;
  const names = new Map(content.cars.map((car) => [car.id, car]));
  const list = h("ol", { class: "sheet" });
  const count = h("p", {});
  const title = head("Grille", "", action("Ajouter une voiture", () => edit(null)),
    action("Enregistrer la grille", async () => {
      ({ entries, version } = await api("PUT", "grid", { entries, version }));
      saved("Grille enregistrée. Redémarrez le serveur de jeu pour l'appliquer.");
      draw();
    }, { class: "primary" }));
  title.firstChild.append(count);

  function change(next) {
    entries = next;
    dirty = true;
    draw();
  }

  function draw() {
    const ai = entries.filter((e) => e.ai).length;
    count.textContent = `${entries.length} voitures, dont ${ai} pour l'IA${dirty ? ", non enregistré" : ""}`;
    list.replaceChildren(...entries.map((entry, index) =>
      h("li", {},
        h("span", { class: "plate" }, String(index + 1)),
        h("div", {}, h("b", {}, names.get(entry.model)?.name ?? entry.model),
          h("small", {}, [entry.driver, entry.skin, aiLabel[entry.ai]].filter(Boolean).join(", "))),
        h("div", { class: "actions" },
   action("Modifier", () => edit(index), { class: "quiet" }),
          action("Dupliquer", () => change([...entries.slice(0, index + 1), { ...entry, source: null, driver: "", guid: "" }, ...entries.slice(index + 1)]), { class: "quiet" }),
          action("Retirer", () => change(entries.filter((_, i) => i !== index)), { class: "quiet" })),
      )));
  }

  function edit(index) {
    if (index === null && content.cars.length === 0) throw new Error("Aucune voiture trouvée dans le dossier content.");
    const entry = index === null
      ? { source: null, model: content.cars[0].id, skin: content.cars[0].skins[0] ?? "", driver: "", guid: "", ballast: 0, restrictor: 0, ai: "" }
      : { ...entries[index] };
    const model = h("select", { onchange: () => fillSkins(names.get(model.value)?.skins[0] ?? "") },
      names.has(entry.model) ? null : option(entry.model, `${entry.model} (mod absent)`, entry.model),
      content.cars.map((car) => option(car.id, car.name, entry.model)));
    const skin = h("select");
    const fillSkins = (current) => {
      const skins = names.get(model.value)?.skins ?? [];
      const all = skins.includes(current) ? skins : [current, ...skins];
      skin.replaceChildren(...all.map((s) => option(s, s || "Par défaut", current)));
    };
    fillSkins(entry.skin);
    const driver = h("input", { value: entry.driver, maxLength: 80 });
    const guid = h("input", { value: entry.guid, inputMode: "numeric", placeholder: "17 chiffres, facultatif" });
    const ai = h("select", {}, Object.entries(aiLabel).map(([value, label]) => option(value, label, entry.ai)));
    const ballast = h("input", { type: "number", min: 0, max: 1000, value: entry.ballast, required: true });
    const restrictor = h("input", { type: "number", min: 0, max: 400, value: entry.restrictor, required: true });
    const dialog = h("dialog", { onclose: () => dialog.remove() },
      h("form", {
        onsubmit: (event) => {
          event.preventDefault();
          const next = { ...entry, model: model.value, skin: skin.value, driver: driver.value, guid: guid.value.trim(), ai: ai.value, ballast: Number(ballast.value), restrictor: Number(restrictor.value) };
   change(index === null ? [...entries, next] : entries.map((e, i) => (i === index ? next : e)));
   dialog.close();
        },
      },
      h("h2", {}, index === null ? "Ajouter une voiture" : `Voiture ${index + 1}`),
      h("div", { class: "fields" }, field("Modèle", model), field("Livrée", skin), field("Conduite", ai), field("Pilote", driver),
        field("SteamID64 réservé", guid), field("Lest (kg)", ballast), field("Bride (%)", restrictor)),
      h("div", { class: "actions" }, h("button", { type: "button", onclick: () => dialog.close() }, "Annuler"), h("button", { class: "primary" }, "Valider"))));
    document.body.append(dialog);
    dialog.showModal();
  }

  draw();
  return [title, entries.length ? null : h("p", { class: "soft" }, "La grille est vide : ajoutez une première voiture"), list];
}

const settingGroups = [
  ["Serveur", [["NAME", "Nom affiché"], ["MAX_CLIENTS", "Places joueurs", 1, 255], ["PASSWORD", "Mot de passe joueurs", "secret"], ["ADMIN_PASSWORD", "Mot de passe admin en jeu", "secret"], ["REGISTER_TO_LOBBY", "Visible dans la liste publique", "bool"], ["PICKUP_MODE_ENABLED", "Rejoindre librement", "bool"], ["LOOP_MODE", "Relancer les sessions en boucle", "bool"]]],
  ["Aides autorisées", [["ABS_ALLOWED", "ABS", "aid"], ["TC_ALLOWED", "Antipatinage", "aid"], ["STABILITY_ALLOWED", "Contrôle de stabilité", "bool"], ["AUTOCLUTCH_ALLOWED", "Embrayage automatique", "bool"], ["TYRE_BLANKETS_ALLOWED", "Couvertures chauffantes", "bool"]]],
  ["Conditions", [["DAMAGE_MULTIPLIER", "Dégâts (%)", 0, 100], ["FUEL_RATE", "Consommation (%)", 0, 500], ["TYRE_WEAR_RATE", "Usure des pneus (%)", 0, 500], ["SUN_ANGLE", "Angle du soleil (degrés)", -80, 80]]],
  ["Réseau", [["UDP_PORT", "Port UDP", 1, 65535], ["TCP_PORT", "Port TCP", 1, 65535], ["HTTP_PORT", "Port HTTP", 1, 65535], ["CLIENT_SEND_INTERVAL_HZ", "Fréquence d'envoi (Hz)", 10, 60]]],
];

async function settingsPage() {
  const [{ values, version }, content] = await Promise.all([api("GET", "settings"), api("GET", "content")]);
  const controls = {};
  const currentTrack = `${values.TRACK}\n${values.CONFIG_TRACK}`;
  const known = content.tracks.some((t) => `${t.id}\n${t.layout}` === currentTrack);
  const track = h("select", {},
    known ? null : option(currentTrack, `${values.TRACK || "Aucun"} (absent du dossier content)`, currentTrack),
    content.tracks.map((t) => option(`${t.id}\n${t.layout}`, trackLabel(t), currentTrack)));
  const make = ([key, label, kind, max]) => {
    const value = values[key];
    if (kind === "bool") {
      controls[key] = h("input", { type: "checkbox", checked: value === "1" });
      return h("label", { class: "check" }, controls[key], label);
    }
    if (kind === "aid") {
      controls[key] = h("select", {}, value === "" ? option("", "Non défini", "") : null, option("0", "Interdit", value), option("1", "Selon la voiture", value), option("2", "Forcé", value));
    } else if (kind === "secret") {
      controls[key] = h("input", { type: "password", value, autocomplete: "off", onfocus: (e) => (e.target.type = "text"), onblur: (e) => (e.target.type = "password") });
    } else {
      controls[key] = h("input", typeof kind === "number" ? { type: "number", min: kind, max, value } : { value, maxLength: 120 });
    }
    return field(label, controls[key]);
  };
  const save = async () => {
    if (!form.reportValidity()) return;
    const next = {};
    for (const [key, control] of Object.entries(controls)) {
      const value = control.type === "checkbox" ? (control.checked ? "1" : "0") : control.value;
      // Une clé absente du fichier et laissée vide ou décochée n'est pas ajoutée.
      if (value !== values[key] && !(values[key] === "" && value === "0" && control.type === "checkbox")) next[key] = value;
    }
    if (track.value !== currentTrack) [next.TRACK, next.CONFIG_TRACK] = track.value.split("\n");
    await api("PUT", "settings", { values: next, version });
    saved("Réglages enregistrés. Redémarrez le serveur de jeu pour les appliquer.");
    await render();
  };
  const form = h("form", { class: "stack", oninput: () => (dirty = true), onsubmit: (event) => event.preventDefault() },
    h("section", { class: "panel" }, h("h2", {}, "Circuit"), h("div", { class: "fields" }, field("Circuit et tracé", track))),
    settingGroups.map(([title, fields]) => h("section", { class: "panel" }, h("h2", {}, title), h("div", { class: "fields" }, fields.map(make)))));
  return [head("Réglages", "server_cfg.ini", action("Enregistrer les réglages", save, { class: "primary" })), form];
}

async function trafficPage() {
  let data = await api("GET", "traffic");
  const editor = h("textarea", { value: data.text, spellcheck: false, "aria-label": "Contenu de extra_cfg.yml", oninput: () => { dirty = true; sync(); } });
  const pattern = /^EnableAi:[^\r\n]*/im;
  const toggle = h("input", {
    type: "checkbox",
    onchange: () => {
      const line = `EnableAi: ${toggle.checked}`;
      editor.value = pattern.test(editor.value) ? editor.value.replace(pattern, line) : `${line}\n${editor.value}`;
      dirty = true;
    },
  });
  const sync = () => (toggle.checked = /^EnableAi:\s*true\s*(#.*)?$/im.test(editor.value));
  sync();
  const check = (ok, good, bad) => h("li", {}, h("span", {}, ok ? good : bad), h("span", { class: ok ? "good" : "bad" }, ok ? "Prêt" : "À corriger"));
  return [
    head("Trafic IA", data.exists ? "extra_cfg.yml" : "extra_cfg.yml n'existe pas encore, il sera créé à l'enregistrement",
      action("Enregistrer le trafic", async () => {
        data = await api("PUT", "traffic", { text: editor.value, version: data.version });
        saved("Trafic IA enregistré. Redémarrez le serveur de jeu pour l'appliquer.");
 await render();
      }, { class: "primary" })),
    h("div", { class: "stack" },
      h("ul", { class: "sheet plain" },
        check(data.spline, "Ligne de trafic présente pour ce circuit", "Aucun fichier fast_lane dans le dossier ai du circuit"),
        check(data.aiCars > 0, `${data.aiCars} voitures de la grille acceptent l'IA`, "Aucune voiture de la grille n'accepte l'IA")),
      h("label", { class: "check" }, toggle, "Activer le trafic IA (AssettoServer)"),
      editor),
  ];
}

async function presetsPage() {
  const presets = await api("GET", "presets");
  const name = h("input", { maxLength: 60, "aria-label": "Nom du preset", placeholder: "Nom du preset" });
  return [
    head("Presets", "Circuit, grille, réglages et trafic IA enregistrés ensemble", name,
      action("Enregistrer la configuration actuelle", async () => {
        await api("POST", "presets", { name: name.value });
        saved("Preset enregistré");
        await render();
      }, { class: "primary" })),
    presets.length === 0
      ? h("p", { class: "soft" }, "Aucun preset pour le moment. Donnez un nom à la configuration actuelle pour la retrouver plus tard.")
      : h("ul", { class: "sheet plain" }, presets.map((preset) =>
        h("li", {}, h("div", {}, h("b", {}, preset.name), h("small", {}, `${preset.track}, ${preset.cars} voitures, ${date(preset.createdAt)}`)),
          h("div", { class: "actions" },
     action("Appliquer", async () => {
if (!confirm(`Remplacer la configuration actuelle par « ${preset.name} » ? Elle restera dans l'historique.`)) return;
await api("POST", `presets/${preset.id}/apply`);
       saved("Preset appliqué. Redémarrez le serveur de jeu.");
     }),
     action("Supprimer", async () => {
       if (!confirm(`Supprimer le preset « ${preset.name} » ?`)) return;
await api("DELETE", `presets/${preset.id}`);
       await render();
     }, { class: "quiet" }))))),
  ];
}

async function historyPage() {
  const history = await api("GET", "history");
  return [
    head("Historique", "Chaque fichier est copié ici avant d'être modifié"),
    history.length === 0
      ? h("p", { class: "soft" }, "Aucune modification faite depuis le panel")
      : h("ul", { class: "sheet plain" }, history.map((entry) =>
        h("li", {}, h("div", {}, h("b", {}, entry.file), h("small", {}, `${date(entry.createdAt)}, avant : ${entry.reason}`)),
   h("div", { class: "actions" }, action("Rétablir", async () => {
     if (!confirm(`Rétablir cette version de ${entry.file} ?`)) return;
     await api("POST", `history/${entry.id}/restore`);
            saved("Version rétablie. Redémarrez le serveur de jeu.");
     await render();
   }))))),
  ];
}

async function accountPage() {
  const current = h("input", { type: "password", autocomplete: "current-password", required: true });
  const next = h("input", { type: "password", autocomplete: "new-password", minLength: 12, required: true });
  const form = h("form", { class: "panel stack", onsubmit: (e) => e.preventDefault() },
    h("h2", {}, "Changer le mot de passe"),
    h("div", { class: "fields" }, field("Mot de passe actuel", current), field("Nouveau mot de passe, 12 caractères minimum", next)),
    h("div", { class: "actions" }, action("Changer le mot de passe", async () => {
      if (!form.reportValidity()) return;
      await api("POST", "password", { current: current.value, next: next.value });
      form.reset();
      notify("Mot de passe changé. Les autres sessions sont fermées.");
    }, { class: "primary", type: "submit" })));
  return [head("Compte", "admin", action("Se déconnecter", async () => {
    await api("POST", "logout");
    showLogin();
  })), form];
}

function showLogin() {
  renderId++;
  dirty = false;
  const username = h("input", { value: "admin", autocomplete: "username", required: true });
  const password = h("input", { type: "password", autocomplete: "current-password", required: true });
  root.replaceChildren(h("div", { class: "login" }, h("form", {
    onsubmit: async (event) => {
      event.preventDefault();
      try {
        await api("POST", "login", { username: username.value, password: password.value });
 await render();
      } catch (error) {
        notify(error.message, true);
      }
    },
  }, h("div", { class: "brand" }, h("img", { src: "favicon.svg", alt: "" }), "Assetto Corsa Hub"),
  field("Utilisateur", username), field("Mot de passe", password), h("button", { class: "primary" }, "Se connecter"))));
  password.focus();
}

async function render() {
  const id = ++renderId;
  const page = Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : "apercu";
  let view;
  try {
    view = await pages[page][1]();
  } catch (error) {
    if (id !== renderId) return;
    notify(error.message, true);
    view = [head(pages[page][0], "Chargement impossible", action("Réessayer", render)), h("p", { class: "soft" }, error.message)];
  }
  // Une navigation plus récente, ou l'écran de connexion, a pris la main.
  if (id !== renderId) return;
  root.replaceChildren(h("div", { class: "shell" },
    h("header", { class: "side" },
      h("div", { class: "brand" }, h("img", { src: "favicon.svg", alt: "" }), "Assetto Corsa Hub"),
      h("nav", { "aria-label": "Sections" }, Object.entries(pages).map(([key, [label]]) =>
        h("a", { href: `#${key}`, "aria-current": key === page ? "page" : null }, label)))),
    h("main", {}, view.filter(Boolean))));
}

let currentHash = location.hash;
window.addEventListener("hashchange", () => {
  if (location.hash === currentHash) return;
  if (dirty && !confirm("Quitter sans enregistrer vos modifications ?")) {
    location.hash = currentHash;
    return;
  }
  dirty = false;
  currentHash = location.hash;
  render();
});
window.addEventListener("beforeunload", (event) => {
  if (dirty) event.preventDefault();
});
render();
