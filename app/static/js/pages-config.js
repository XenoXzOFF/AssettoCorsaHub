// Éditeurs de configuration et trafic IA.
import { api } from "./api.js";
import { button, card, check, confirmAction, field, h, head, modal, secret, select, table, tabs, toast } from "./dom.js";
import { t } from "./i18n.js";

const saved = (result) => toast(t(result.restart_required
  ? "Enregistré, redémarrez le serveur pour l'appliquer" : "Configuration enregistrée"));

// Coloration légère : commentaires, sections et clés.
function highlight(text) {
  return text.split("\n").flatMap((line) => {
    if (/^\s*([#;]|\/\/)/.test(line)) return [h("span", { class: "tok-comment" }, line), "\n"];
    const key = line.match(/^(\s*(?:- )?)([^\s:=[\]#][^:=]*)([:=].*)$/);
    if (key) return [key[1], h("span", { class: "tok-key" }, key[2]), key[3], "\n"];
    return [/^\s*\[.*\]\s*$/.test(line) ? h("span", { class: "tok-key" }, line) : line, "\n"];
  });
}

async function rawEditor(base, name) {
  const data = await api(`${base}/config/${name}`);
  let { revision } = data;
  const colors = h("pre", { "aria-hidden": "true" });
  const area = h("textarea", { spellcheck: "false", wrap: "off", "aria-label": name });
  area.value = data.text;
  const draw = () => {
    colors.replaceChildren(...highlight(area.value));
    colors.scrollTop = area.scrollTop;
    colors.scrollLeft = area.scrollLeft;
  };
  area.addEventListener("input", draw);
  area.addEventListener("scroll", () => {
    colors.scrollTop = area.scrollTop;
    colors.scrollLeft = area.scrollLeft;
  });
  draw();
  const problem = h("p", { class: "notice bad", hidden: true });
  return h("div", { class: "stack" }, h("div", { class: "editor" }, colors, area), problem,
    h("div", { class: "row" }, button("Valider et enregistrer", async () => {
      problem.hidden = true;
      try {
        const result = await api(`${base}/config/${name}`, { method: "PUT", body: { text: area.value, revision } });
        revision = result.revision;
        saved(result);
      } catch (error) {
        problem.textContent = error.message;
        problem.hidden = false;
      }
    }, "primary")));
}

// Formulaire générique : seules les valeurs modifiées sont envoyées.
function formView(url, groups, revision) {
  const changes = {};
  const input = (item) => {
    const change = (value) => { changes[item.id] = value; };
    if (item.type === "bool") {
      const on = item.value === true || item.value === "1";
      const box = check(item.label, on, (event) => change(event.target.checked));
      return h("div", { class: "field" }, box.node, item.help && h("small", {}, item.help));
    }
    if (item.type === "password") {
      return secret(item.label, { value: item.value ?? "", oninput: (event) => change(event.target.value) }, item.help).node;
    }
    return field(item.label, h("input", {
      type: "text", inputmode: item.type === "number" && "decimal",
      autocomplete: "off", value: item.value ?? "", oninput: (event) => change(event.target.value),
    }), item.help);
  };
  return h("div", { class: "stack" },
    [...groups].map(([title, items]) => card(title, h("div", { class: "grid" }, items.map(input)))),
    h("div", { class: "row" }, button("Enregistrer", async () => {
      if (!Object.keys(changes).length) return toast(t("Aucune modification"));
      const result = await api(url, { method: "PATCH", body: { revision, changes } });
      revision = result.revision;
      Object.keys(changes).forEach((key) => delete changes[key]);
      return saved(result);
    }, "primary")));
}

const groupBy = (items, key) => items.reduce((map, item) =>
  map.set(item[key], [...(map.get(item[key]) ?? []), item]), new Map());

async function serverForm(base) {
  const data = await api(`${base}/forms/server`);
  const holder = h("div", { class: "stack" });
  holder.append(...data.warnings.map((warning) => h("p", { class: "notice" }, warning)));
  if (!data.infinite_practice) {
    holder.append(h("div", { class: "row" }, button("Ajouter INFINITE=1 dans [PRACTICE]", async () => {
      saved(await api(`${base}/forms/server/infinite-practice`, { method: "POST", body: { revision: data.revision } }));
      holder.replaceWith(await serverForm(base));
    })));
  }
  holder.append(formView(`${base}/forms/server`, groupBy(data.fields, "group"), data.revision));
  return holder;
}

async function extraForm(base) {
  const data = await api(`${base}/forms/extra`);
  const options = data.options.map((o) => ({ ...o, id: o.path, label: o.name, help: o.description, group: o.group || "Général" }));
  const search = h("input", { type: "search", placeholder: t("Filtrer les options"), "aria-label": t("Filtrer les options") });
  const view = formView(`${base}/forms/extra`, groupBy(options, "group"), data.revision);
  search.addEventListener("input", () => {
    const words = search.value.toLowerCase();
    view.querySelectorAll(".field").forEach((node) => { node.hidden = !node.textContent.toLowerCase().includes(words); });
    view.querySelectorAll(".card").forEach((node) => { node.hidden = !node.querySelector(".field:not([hidden])"); });
  });
  return h("div", { class: "stack" },
    h("p", { class: "soft" }, t("Ces options sont lues dans le fichier généré par votre version d'AssettoServer")), search, view);
}

export async function general({ base, item }) {
  return [head("Configuration générale", item.name), tabs([
    ["Serveur", () => serverForm(base)],
    ["Options AssettoServer", () => extraForm(base)],
    ["server_cfg.ini", () => rawEditor(base, "server_cfg.ini")],
    ["extra_cfg.yml", () => rawEditor(base, "extra_cfg.yml")],
    ["entry_list.ini", () => rawEditor(base, "entry_list.ini")],
  ])];
}

const AI = [["none", "none : joueur uniquement"], ["auto", "auto : joueur ou IA"], ["fixed", "fixed : IA uniquement"]];
const MAIN_KEYS = ["MODEL", "SKIN", "DRIVERNAME", "TEAM"];

export async function traffic({ base, item }) {
  let data = await api(`${base}/traffic`);
  const inventory = (await api(`${base}/content`)).cars;
  const selected = new Set();
  const body = h("div", {});
  const count = h("span", { class: "soft" });
  const models = h("select", { "aria-label": t("Modèle") });
  const drivers = h("select", { "aria-label": t("Pilote") });
  const search = h("input", { type: "search", placeholder: t("Rechercher"), "aria-label": t("Rechercher") });

  const send = async (action, ids, extra = {}) => {
    saved(await api(`${base}/traffic`, { method: "POST", body: { revision: data.revision, action, ids, ...extra } }));
    data = await api(`${base}/traffic`);
    selected.clear();
    fillFilters();
    draw();
  };
  const fillFilters = () => {
    for (const [node, key, label] of [[models, "MODEL", "Tous les modèles"], [drivers, "DRIVERNAME", "Tous les pilotes"]]) {
      const { value } = node;
      const values = [...new Set(data.cars.map((car) => car.values[key]).filter(Boolean))].sort();
      node.replaceChildren(h("option", { value: "" }, t(label)), ...values.map((v) => h("option", { value: v }, v)));
      node.value = values.includes(value) ? value : "";
    }
  };
  const visible = () => data.cars.filter((car) =>
    (!models.value || car.values.MODEL === models.value) && (!drivers.value || car.values.DRIVERNAME === drivers.value)
    && Object.values(car.values).join(" ").toLowerCase().includes(search.value.toLowerCase()));

  const edit = (car) => {
    const list = h("datalist", { id: "car-models" }, inventory.map((entry) => h("option", { value: entry.name })));
    const inputs = {};
    const keys = [...new Set([...MAIN_KEYS, ...Object.keys(car?.values ?? {}).filter((key) => key !== "AI")])];
    const labels = { MODEL: "Modèle", SKIN: "Skin", DRIVERNAME: "Pilote", TEAM: "Équipe" };
    const fields = keys.map((key) => {
      inputs[key] = h("input", { value: car?.values[key] ?? "", list: key === "MODEL" && "car-models" });
      return field(labels[key] ?? key, inputs[key]);
    });
    const ai = select(AI, car?.ai ?? "none");
    const number = h("input", { type: "number", min: 1, max: 255, value: 1 });
    const cancel = h("button", { type: "button", class: "btn", onclick: () => dialog.close() }, t("Annuler"));
    const save = button("Enregistrer", async () => {
      const values = {};
      for (const [key, input] of Object.entries(inputs)) {
 if (input.value !== (car?.values[key] ?? "")) values[key] = input.value;
      }
      if (!car || ai.value !== car.ai) values.AI = ai.value;
      if (car) await send("update", [car.id], { values });
      else await send("add", [], { values, count: Number(number.value) });
      dialog.close();
    }, "primary");
    const dialog = modal(car ? "Modifier la voiture" : "Ajouter une voiture", h("div", { class: "stack" }, list, fields,
      field("Mode IA", ai), !car && field("Nombre d'exemplaires", number)), [cancel, save]);
  };
  const remove = async (ids) => {
    if (await confirmAction("Supprimer", t("{count} voiture(s) seront supprimées de entry_list.ini", { count: ids.length }), { action: "Supprimer" })) {
      await send("remove", ids);
    }
  };

  const bulkMode = select(AI, "auto", { "aria-label": t("Mode IA") });
  const bulk = h("div", { class: "row" }, count, bulkMode,
    button("Appliquer le mode IA", () => send("update", [...selected], { values: { AI: bulkMode.value } }), "small"),
    button("Activer", () => send("enable", [...selected]), "small"),
    button("Désactiver", () => send("disable", [...selected]), "small"),
    button("Supprimer", () => remove([...selected]), "small danger"));
  const updateBulk = () => {
    bulk.hidden = !selected.size;
    count.textContent = t("{count} sélectionnée(s)", { count: selected.size });
  };

  function draw() {
    const cars = visible();
    const all = h("input", { type: "checkbox", "aria-label": t("Tout sélectionner"),
      checked: cars.length > 0 && cars.every((car) => selected.has(car.id)),
      onchange: (event) => { cars.forEach((car) => (event.target.checked ? selected.add(car.id) : selected.delete(car.id))); draw(); } });
    body.replaceChildren(table([all, "Emplacement", "Modèle", "Skin", "Pilote", "Équipe", "IA", "Autres", ""], cars.map((car) => {
      const others = Object.entries(car.values).filter(([key]) => ![...MAIN_KEYS, "AI"].includes(key));
      return h("tr", { class: !car.enabled && "off" },
        h("td", {}, h("input", { type: "checkbox", checked: selected.has(car.id), "aria-label": car.id,
          onchange: (event) => { if (event.target.checked) selected.add(car.id); else selected.delete(car.id); updateBulk(); } })),
        h("td", { class: "mono" }, car.enabled ? car.id : t("désactivée")),
        MAIN_KEYS.map((key) => h("td", {}, car.values[key] || "—")), h("td", {}, car.ai),
        h("td", { class: "soft" }, others.map(([key, value]) => `${key}=${value}`).join(", ") || "—"),
        h("td", { class: "actions" }, button("Modifier", async () => edit(car), "small"), button("Supprimer", () => remove([car.id]), "small danger")));
    }), "Aucune voiture ne correspond"));
    updateBulk();
  }
  [models, drivers].forEach((node) => node.addEventListener("change", draw));
  search.addEventListener("input", draw);
  fillFilters();
  draw();
  return [head("Trafic IA", item.name, button("Ajouter une voiture", async () => edit(null), "primary")),
    h("p", { class: "soft" }, t("Le trafic exige aussi EnableAi dans les options AssettoServer et un circuit doté d'une spline IA")),
    card(null, h("div", { class: "row" }, search, models, drivers), bulk, body)];
}
