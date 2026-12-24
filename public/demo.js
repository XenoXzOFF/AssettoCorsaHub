"use strict";
// Serveur fictif en mémoire : même contrat que l'API réelle, sans réseau.
(() => {
  const clone = (value) => structuredClone(value);
  const cars = [
    { id: "ks_mazda_mx5_cup", name: "Mazda MX-5 Cup", skins: ["00_official", "07_atelier_nord"] },
    { id: "ks_toyota_ae86", name: "Toyota AE86", skins: ["panda", "rouge"] },
    { id: "ks_nissan_skyline_r34", name: "Nissan Skyline GT-R R34", skins: ["bayside_blue", "white_pearl"] },
    { id: "ks_mazda_rx7_spirit_r", name: "Mazda RX-7 Spirit R", skins: ["titanium_grey", "vintage_red"] },
  ];
  const tracks = [
    { id: "ks_highlands", layout: "layout_long", name: "Highlands", pits: 24, spline: true },
    { id: "magione", layout: "", name: "Magione", pits: 18, spline: false },
    { id: "ks_brands_hatch", layout: "gp", name: "Brands Hatch GP", pits: 30, spline: false },
  ];
  const car = (source, model, skin, driver, ai = "") => ({ source, model, skin, driver, guid: "", ballast: 0, restrictor: 0, ai });
  let cfg = {
    settings: {
      NAME: "Balade du jeudi", TRACK: "ks_highlands", CONFIG_TRACK: "layout_long", MAX_CLIENTS: "12", PASSWORD: "", ADMIN_PASSWORD: "exemple",
      UDP_PORT: "9600", TCP_PORT: "9600", HTTP_PORT: "8081", CLIENT_SEND_INTERVAL_HZ: "20", REGISTER_TO_LOBBY: "1", PICKUP_MODE_ENABLED: "1",
      LOOP_MODE: "1", ABS_ALLOWED: "1", TC_ALLOWED: "1", STABILITY_ALLOWED: "0", AUTOCLUTCH_ALLOWED: "1", TYRE_BLANKETS_ALLOWED: "1",
      DAMAGE_MULTIPLIER: "40", FUEL_RATE: "100", TYRE_WEAR_RATE: "100", SUN_ANGLE: "16",
    },
    grid: [
      car(0, "ks_mazda_mx5_cup", "07_atelier_nord", "Léa M."), car(1, "ks_toyota_ae86", "panda", "Karim B."),
      car(2, "ks_nissan_skyline_r34", "bayside_blue", ""), car(3, "ks_mazda_rx7_spirit_r", "vintage_red", "Jonas W."),
      car(4, "ks_mazda_mx5_cup", "00_official", ""), car(5, "ks_toyota_ae86", "rouge", "", "auto"),
      car(6, "ks_mazda_mx5_cup", "00_official", "", "fixed"), car(7, "ks_nissan_skyline_r34", "white_pearl", "", "fixed"),
    ],
    traffic: "EnableAi: true\nAiParams:\n  MaxAiTargetCount: 40\n  AiPerPlayerTargetCount: 8\n",
  };
  let version = 1;
  let nextId = 1;
  let presets = [{ id: nextId++, name: "Balade du jeudi", track: "Highlands", cars: 8, createdAt: Date.now() - 6 * 864e5, cfg: clone(cfg) }];
  let history = [];
  const files = { settings: "server_cfg.ini", grid: "entry_list.ini", traffic: "extra_cfg.yml" };

  const track = () => tracks.find((t) => t.id === cfg.settings.TRACK && t.layout === cfg.settings.CONFIG_TRACK);
  const isOn = () => /^EnableAi:\s*true/im.test(cfg.traffic);
  const record = (part, reason) => {
    history.unshift({ id: nextId++, file: files[part], part, value: clone(cfg[part]), reason, createdAt: Date.now() });
    version++;
  };
  const traffic = () => ({ text: cfg.traffic, exists: true, version, enabled: isOn(), aiCars: cfg.grid.filter((e) => e.ai).length, spline: track().spline });

  const routes = {
    "GET overview": () => ({
      name: cfg.settings.NAME, maxClients: Number(cfg.settings.MAX_CLIENTS), track: track(), traffic: isOn(), writable: true,
      entries: cfg.grid.map((e) => ({ ...e, name: cars.find((c) => c.id === e.model).name })),
      live: { online: true, clients: 3, maxClients: Number(cfg.settings.MAX_CLIENTS), timeLeft: 2460, drivers: [{ index: 0, name: "Léa M." }, { index: 1, name: "Karim B." }, { index: 3, name: "Jonas W." }].filter((d) => cfg.grid[d.index]) },
    }),
    "GET content": () => ({ cars, tracks }),
    "GET settings": () => ({ values: cfg.settings, version }),
    "PUT settings": ({ values }) => {
      record("settings", "Réglages modifiés");
      Object.assign(cfg.settings, values);
      return { values: cfg.settings, version };
    },
    "GET grid": () => ({ entries: cfg.grid, version }),
    "PUT grid": ({ entries }) => {
      if (!entries.length) throw new Error("La grille doit contenir entre 1 et 255 voitures.");
      record("grid", "Grille modifiée");
      cfg.grid = entries.map((entry, source) => ({ ...entry, source }));
      return { entries: cfg.grid, version };
    },
    "GET traffic": traffic,
    "PUT traffic": ({ text }) => {
      record("traffic", "Trafic IA modifié");
      cfg.traffic = text;
      return traffic();
    },
    "GET presets": () => presets,
    "POST presets": ({ name }) => {
      if (!name.trim()) throw new Error("Donnez un nom au preset.");
      if (presets.some((p) => p.name === name.trim())) throw new Error("Un preset porte déjà ce nom.");
      presets.push({ id: nextId++, name: name.trim(), track: track().name, cars: cfg.grid.length, createdAt: Date.now(), cfg: clone(cfg) });
      return presets;
    },
    "POST presets/:id/apply": (_, id) => {
      const preset = presets.find((p) => p.id === id);
      for (const part of Object.keys(files)) record(part, `Preset « ${preset.name} » appliqué`);
      cfg = clone(preset.cfg);
    },
    "DELETE presets/:id": (_, id) => (presets = presets.filter((p) => p.id !== id)),
    "GET history": () => history,
    "POST history/:id/restore": (_, id) => {
      const entry = history.find((e) => e.id === id);
      record(entry.part, "Version précédente rétablie");
      cfg[entry.part] = clone(entry.value);
    },
    "POST password": () => {
      throw new Error("Le compte est désactivé dans la démonstration.");
    },
    "POST logout": () => {
      throw new Error("Aucune session à fermer dans la démonstration.");
    },
  };

  window.demoApi = async (method, path, body = {}) => {
    const id = path.match(/\/(\d+)/)?.[1];
    return clone(routes[`${method} ${id ? path.replace(id, ":id") : path}`](clone(body), Number(id)) ?? { ok: true });
  };
  window.demoOutline = `data:image/svg+xml,${encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 280"><path d="M62 214C30 190 36 150 70 138l58-18c26-8 30-28 22-50-10-28 14-48 42-38l84 30c22 8 34 2 50-12 24-20 60-6 62 28 2 30-20 40-44 48-28 10-34 26-22 48 16 30-4 58-38 52l-92-16c-20-4-30 2-44 14-22 18-58 12-86-10Z" fill="none" stroke="#ecedee" stroke-width="9" stroke-linejoin="round"/><path d="m92 118 12 32" stroke="#f0c332" stroke-width="7"/></svg>',
  )}`;
})();
