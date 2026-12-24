// Tableau de bord, gestion du processus, journaux et console.
import { api, downloadUrl, stream } from "./api.js";
import { button, bytes, card, confirmAction, date, duration, facts, h, head, select, table, toast } from "./dom.js";
import { t } from "./i18n.js";
import { tween } from "./motion.js";
import { changeVersion } from "./pages-system.js";

const STATES = { running: "En ligne", starting: "Démarrage", stopped: "Arrêté", error: "Erreur" };
const ACTIONS = {
  server_start: "Démarrage", server_stop: "Arrêt", server_crash: "Arrêt inattendu", update: "Mise à jour",
  repair: "Réparation", reinstall: "Réinstallation", config_saved: "Configuration enregistrée",
  content_imported: "Contenu importé", content_deleted: "Contenu supprimé", backup_created: "Sauvegarde",
  backup_restored: "Restauration", backup_deleted: "Sauvegarde supprimée", console: "Commande console",
  installation_added: "Installation ajoutée", installation_removed: "Installation retirée",
  login: "Connexion refusée", password_changed: "Mot de passe modifié",
};

// Le drapeau n'est redessiné, donc agité, que si l'état change.
function drawOnce(node) {
  let last;
  return (key, build) => {
    if (key !== last) node.replaceChildren(...build());
    last = key;
  };
}

const flag = (state) => h("div", { class: `flag ${state}` }, h("span", {}, t(STATES[state])));

function history(operations) {
  return table(["Date", "Opération", "Détail"], operations.map((entry) => h("tr", {},
    h("td", {}, date(entry.created_at)), h("td", {}, t(ACTIONS[entry.action] ?? entry.action)),
    h("td", { class: "soft break" }, entry.detail || "—"))), "Aucune opération enregistrée");
}

function controls(context) {
  const send = (action, done) => async () => {
    await api(`${context.base}/${action}`, { method: "POST" });
    toast(t(done));
  };
  const start = button("Démarrer", send("start", "Serveur démarré"), "primary");
  const stop = button("Arrêter", async () => {
    if (!await confirmAction("Arrêter le serveur", t("Les joueurs connectés seront déconnectés"), { action: "Arrêter" })) return;
    const result = await api(`${context.base}/stop`, { method: "POST" });
    toast(t(result.graceful ? "Serveur arrêté" : "Serveur arrêté de force"));
  });
  const restart = button("Redémarrer", async () => {
    if (await confirmAction("Redémarrer le serveur", t("Les joueurs connectés seront déconnectés"), { action: "Redémarrer" })) {
      await send("restart", "Serveur redémarré")();
    }
  });
  const update = (state) => {
    const active = ["running", "starting"].includes(state);
    start.hidden = active;
    stop.hidden = !active;
    restart.hidden = !active;
  };
  return { nodes: [start, restart, stop], update };
}

// Relie un affichage au flux d'état et le ferme en quittant la page.
function live(context, draw) {
  context.onLeave(stream(`${context.base}/events`, draw, (message) => toast(message, true)));
}

const exitText = (process) => {
  if (process.state !== "error") return null;
  return process.exit_code === null
    ? t("Le serveur s'est arrêté sans demande, code de sortie inconnu")
    : t("Le serveur s'est arrêté sans demande, code de sortie {code}", { code: process.exit_code });
};

export async function dashboard(context) {
  const { base, item } = context;
  const [first, operations] = await Promise.all([
    api(`${base}/status`), api(`/operations?installation_id=${item.id}`)]);
  const actions = controls(context);
  const status = h("div", { class: "stack" });
  const details = h("div", {});
  const showStatus = drawOnce(status);
  const stat = (label) => {
    const value = h("strong");
    const note = h("small", { class: "muted" });
    const node = h("div", { class: "card stat" }, h("span", { class: "soft" }, t(label)), value, note);
    return { node, set: (number, text, format) => { tween(value, number, format); note.textContent = text; } };
  };
  const [players, traffic, cpu, memory] = ["Joueurs", "Voitures IA", "Processeur", "Mémoire"].map(stat);
  const stats = h("div", { class: "stats" }, [players, traffic, cpu, memory].map((entry) => entry.node));
  const percent = (value) => `${value.toLocaleString("fr", { maximumFractionDigits: 1 })} %`;
  const draw = ({ process, server }) => {
    actions.update(process.state);
    showStatus(`${process.state} ${process.exit_code}`, () => [flag(process.state), exitText(process)
      && h("p", { class: "notice bad" }, exitText(process), " ", h("a", { href: "#/logs" }, t("Voir les logs")))].filter(Boolean));
    const active = process.state === "running";
    players.set(server.live?.players ?? "—", t("sur {max} places", { max: server.max_clients ?? "—" }));
    traffic.set(server.ai_cars, t("sur {count} voitures actives", { count: server.cars }));
    cpu.set(active ? process.cpu_percent : "—", t("part de la machine entière"), percent);
    memory.set(active ? process.memory_bytes : "—", t("{free} libres sur le disque", { free: bytes(server.disk_free) }), bytes);
    details.replaceChildren(facts([
      ["Nom", server.name],
      ["Circuit", [server.track, server.layout].filter(Boolean).join(" · ")],
      ["Météo", server.live?.weather ?? server.weather],
      ["Adresse", `${server.live?.public_ip || location.hostname}:${server.udp_port ?? "—"}`],
      ["Port HTTP", server.http_port],
      ["En ligne depuis", active ? duration(process.uptime) : null],
      ["Version", item.version ?? t("inconnue")],
    ]));
  };
  draw(first);
  live(context, draw);
  return [
    head("Dashboard", item.name, ...actions.nodes),
    status, stats,
    h("div", { class: "columns" }, card("Dernières opérations", history(operations.slice(0, 8))),
      h("div", { class: "stack" }, card("Serveur", details, h("div", { class: "row" },
 button("Mettre à jour", () => changeVersion(context, item, "update"), "small"),
        button("Sauvegarder", async () => {
          await api(`${base}/backups`, { method: "POST", body: { scope: "config" } });
          toast(t("Sauvegarde créée"));
        }, "small"),
 h("a", { class: "btn small", href: "#/logs" }, t("Ouvrir les logs")))))),
  ];
}

const PORTS = { tcp: "TCP (jeu)", udp: "UDP (jeu)", http: "TCP (informations)" };

// Traduit le diagnostic en une explication et, si possible, en une solution.
function explain({ running, ports, attempt, firewall }) {
  if (!running) return ["Le serveur est arrêté : personne ne peut s'y connecter. Démarrez-le, puis relancez le diagnostic."];
  const silent = ports.filter((port) => !port.answers);
  if (silent.length) {
    return [t("Ne répond pas, même depuis cette machine : {ports}. Vérifiez que ces ports ne sont pas pris par un autre programme, puis lisez le journal « Dernier démarrage ».",
      { ports: silent.map((port) => `${port.port} ${PORTS[port.kind]}`).join(", ") })];
  }
  if (!attempt) {
    return ["Le serveur répond sur cette machine, mais aucune tentative de connexion ne lui est parvenue. Le blocage est donc avant lui : pare-feu, box ou hébergeur.",
      firewall && t("Le pare-feu {name} est actif.", firewall)].filter(Boolean);
  }
  const texts = {
    refused: "Dernière tentative : {player} a atteint le serveur, qui a refusé l'entrée. Contrôlez le mot de passe, la voiture choisie, les places libres et la liste des joueurs bannis.",
    checksum: "Dernière tentative : {player} n'a pas les mêmes fichiers que le serveur ({detail}). Il doit réinstaller ce contenu.",
    accepted: "Dernière tentative : {player} a été accepté. Si le jeu a quand même échoué ensuite, vérifiez que le port UDP est ouvert, et pas seulement le TCP.",
  };
  return [t(texts[attempt.result], attempt)];
}

function connectionCard(base) {
  const result = h("div", { class: "stack" });
  return card("Connexion des joueurs",
    h("p", { class: "soft" }, t("À utiliser quand Assetto Corsa affiche « handshake failed ». Essayez de rejoindre le serveur juste avant.")),
    h("div", { class: "row" }, button("Diagnostiquer", async () => {
      const data = await api(`${base}/diagnostic`);
      const list = data.ports.map((port) => `${port.port}/${port.kind === "udp" ? "udp" : "tcp"}`).join(", ");
      result.replaceChildren(h("ul", { class: "diagnostic" }, explain(data).map((text) => h("li", { class: "notice" }, t(text)))),
        ...(data.firewall ? [h("p", { class: "soft" }, t("Commandes à lancer en root sur le serveur :")), h("pre", { class: "mono break" }, data.firewall.commands.join("\n"))] : []),
        h("p", { class: "muted" }, t("Ports à ouvrir chez l'hébergeur ou à rediriger sur la box : {list}. Le panel ne peut pas vérifier lui-même l'accès depuis Internet.", { list })));
    })), result);
}
export async function management(context) {
  const { base, item } = context;
  const [first, system, operations] = await Promise.all([
    api(`${base}/status`), api("/system"), api(`/operations?installation_id=${item.id}`)]);
  const actions = controls(context);
  const process = h("div", { class: "stack" });
  const state = h("div", {});
  const showState = drawOnce(state);
  const draw = (data) => {
    actions.update(data.process.state);
    showState(data.process.state, () => [flag(data.process.state)]);
    process.replaceChildren(facts([
      ["PID", data.process.pid], ["En ligne depuis", data.process.pid ? duration(data.process.uptime) : null],
      ["Dernier code de sortie", data.process.exit_code], ["Dernier arrêt", date(data.process.stopped_at)]]));
  };
  draw(first);
  live(context, draw);
  const services = {
    systemd: "systemd est disponible : le panel peut démarrer avec la machine, voir la documentation",
    launchd: "launchd est disponible : le panel peut démarrer avec la session, voir la documentation",
    windows: "Le Planificateur de tâches peut lancer le panel à l'ouverture de session",
  };
  const runs = operations.filter((entry) => entry.action.startsWith("server_"));
  return [
    head("Gestion du serveur", item.path, ...actions.nodes),
    h("div", { class: "columns" }, card("Historique des démarrages et arrêts", history(runs)),
      h("div", { class: "stack" }, card("Processus", state, process), connectionCard(base),
        card("Démarrage automatique", h("p", { class: "soft" },
   t(services[system.service_manager] ?? "Aucun gestionnaire de services détecté sur ce système"))))),
  ];
}

export async function logs({ base, onLeave }) {
  const [list, consoleState] = await Promise.all([api(`${base}/logs`), api(`${base}/console`)]);
  const output = h("div", { class: "log", tabindex: "0", "aria-label": t("Contenu du journal") });
  const name = select(list.map((f) => [f.name, f.name === "sortie-panel" ? "Dernier démarrage" : f.name]), list[0]?.name,
    { "aria-label": t("Journal") });
  const level = select([["", "Tous les niveaux"], ["DEBUG", "DEBUG"], ["INFO", "INFO"], ["WARNING", "WARNING"], ["ERROR", "ERROR"]], "",
    { "aria-label": t("Niveau") });
  const search = h("input", { type: "search", placeholder: t("Rechercher"), "aria-label": t("Rechercher") });
  const link = h("a", { class: "btn small", download: true }, t("Télécharger"));
  let request = 0;
  const load = async () => {
    if (!name.value) return;
    const current = ++request;
    const file = `${base}/logs/${encodeURIComponent(name.value)}`;
    link.href = downloadUrl(`${file}/download`);
    try {
      const lines = await api(`${file}?lines=1000&level=${level.value}&search=${encodeURIComponent(search.value)}`);
      if (current !== request) return;
      const atEnd = output.scrollHeight - output.scrollTop - output.clientHeight < 40;
      output.replaceChildren(...(lines.length ? lines.map((line) => h("div", { class: line.level }, line.text))
        : [h("div", {}, t("Aucune ligne ne correspond"))]));
      if (atEnd) output.scrollTop = output.scrollHeight;
    } catch (error) {
      output.replaceChildren(h("div", { class: "ERROR" }, error.message));
    }
  };
  [name, level].forEach((node) => node.addEventListener("change", load));
  search.addEventListener("input", load);
  await load();
  const timer = setInterval(() => !document.hidden && load(), 3000);
  onLeave(() => clearInterval(timer));

  const command = h("input", { placeholder: "say Bonjour", "aria-label": t("Commande"), maxlength: 500 });
  const answer = h("pre", { class: "mono break", hidden: true });
  const send = button("Envoyer", async () => {
    const result = await api(`${base}/console`, { method: "POST", body: { command: command.value } });
    answer.textContent = result.output || t("Commande envoyée, sans réponse");
    answer.hidden = false;
  });
  command.addEventListener("keydown", (event) => event.key === "Enter" && send.click());
  return [
    head("Console et logs", null, link),
    card(null, list.length ? h("div", { class: "row" }, name, level, search)
      : h("p", { class: "muted" }, t("Aucun journal : démarrez le serveur une première fois")), output),
    card("Console RCON", consoleState.available ? h("div", { class: "stack" }, h("div", { class: "row" }, command, send), answer)
      : h("p", { class: "soft" }, t("Pour activer l'interface de commande officielle, choisissez un RconPort différent de 0 dans extra_cfg.yml puis redémarrez le serveur"))),
  ];
}
