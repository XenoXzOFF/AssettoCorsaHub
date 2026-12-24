// Installations, assistant, paramètres et sécurité.
import { api } from "./api.js";
import { button, bytes, card, check, confirmAction, facts, field, h, head, modal, select, table, toast } from "./dom.js";
import { t } from "./i18n.js";
import { watchJob } from "./jobs.js";

const versionOptions = (releases) => [["", "Dernière version stable"],
  ...releases.map((r) => [r.tag, r.prerelease ? `${r.tag} (préversion)` : r.tag])];

const MODES = { update: "Mettre à jour", repair: "Réparer", reinstall: "Réinstaller" };

export async function changeVersion(context, item, mode) {
  const releases = await api("/releases");
  const options = versionOptions(releases);
  if (mode === "repair" && item.managed) options[0] = ["", `Version installée (${item.version})`];
  const version = select(options, "");
  const accepted = await confirmAction(MODES[mode], t("Une sauvegarde est créée avant l'opération ; vos configurations et votre contenu sont conservés"),
    { action: MODES[mode], extra: field("Version", version) });
  if (!accepted) return;
  const { job } = await api(`/installations/${item.id}/version`, { method: "POST", body: { mode, version: version.value || null } });
  const result = await watchJob(job, MODES[mode]);
  toast(t("Version {version} en place", { version: result.version }));
  await context.reload();
}

function editInstallation(context, item) {
  const name = h("input", { value: item.name, maxlength: 60 });
  const path = h("input", { value: item.path });
  const cancel = h("button", { type: "button", class: "btn", onclick: () => dialog.close() }, t("Annuler"));
  const save = button("Enregistrer", async () => {
    const body = { name: name.value };
    if (path.value !== item.path) body.path = path.value;
    await api(`/installations/${item.id}`, { method: "PATCH", body });
    dialog.close();
    await context.reload();
  }, "primary");
  const dialog = modal("Modifier l'installation", h("div", { class: "stack" }, field("Nom", name),
    field("Dossier", path, "Indiquez le nouvel emplacement si vous avez déplacé le dossier vous-même")), [cancel, save]);
}

async function removeInstallation(context, item) {
  const files = check("Supprimer aussi les fichiers du serveur");
  const accepted = await confirmAction("Retirer l'installation", t("Sans cette option, le dossier reste sur le disque"),
    { action: "Retirer", phrase: item.name, extra: item.managed && files.node });
  if (!accepted) return;
  await api(`/installations/${item.id}/remove`, { method: "POST", body: { confirmation: item.name, delete_files: files.input.checked } });
  toast(t("Installation retirée"));
  await context.reload();
}

export async function installations(context) {
  const name = h("input", { maxlength: 60 });
  const path = h("input", {});
  const rows = context.items.map((item) => h("tr", {},
    h("td", {}, item.name), h("td", { class: "mono break" }, item.path),
    h("td", {}, item.available ? item.version ?? t("inconnue") : t("dossier introuvable")),
    h("td", { class: "actions" },
      button("Vérifier", async () => {
        const result = await api(`/installations/${item.id}/update-check`);
        toast(result.different ? t("Dernière version stable : {latest}", result) : t("La dernière version stable est installée"));
      }, "small"),
      ...Object.keys(MODES).map((mode) => button(MODES[mode], () => changeVersion(context, item, mode), "small")),
      button("Modifier", () => editInstallation(context, item), "small"),
      button("Retirer", () => removeInstallation(context, item), "small danger"))));
  return [
    head("Installations", null, h("a", { class: "btn primary", href: "#/install" }, t("Nouvelle installation"))),
    card(null, table(["Nom", "Dossier", "Version", ""], rows, "Aucune installation enregistrée")),
    card("Ajouter une installation existante", h("div", { class: "grid" }, field("Nom", name),
      field("Dossier", path, "Dossier contenant l'exécutable AssettoServer")),
    h("div", { class: "row" }, button("Ajouter", async () => {
      const item = await api("/installations", { method: "POST", body: { name: name.value, path: path.value } });
      context.select(item.id);
      toast(t("Installation ajoutée"));
      await context.reload();
    }))),
  ];
}

export async function wizard(context) {
  const system = await api("/system");
  const summary = card("1. Système détecté", facts([
    ["Système", system.os_label], ["Architecture", system.arch], ["Python", system.python],
    ["Gestionnaire de services", system.service_manager], ["Espace libre", bytes(system.disk.free)],
    ["Archive officielle", system.asset]]),
  system.warnings.map((warning) => h("p", { class: "notice" }, warning)));
  if (!system.asset) {
    return [head("Installation AssettoServer"), summary, h("p", { class: "notice bad" }, system.unsupported_reason)];
  }
  const name = h("input", { value: "Mon serveur", maxlength: 60 });
  const path = h("input", { value: system.suggested_path });
  let releases = [];
  let warning = null;
  try {
    releases = await api("/releases");
  } catch (error) {
    warning = h("p", { class: "notice bad" }, error.message);
  }
  const version = select(versionOptions(releases), "");
  const result = h("p", { class: "soft break" });
  const verify = async () => {
    const info = await api(`/check-path?path=${encodeURIComponent(path.value)}`);
    result.textContent = info.empty ? t("Dossier utilisable, {free} libres", { free: bytes(info.free) }) : t("Ce dossier n'est pas vide");
    return info.empty;
  };
  return [
    head("Installation AssettoServer", t("Téléchargement depuis le dépôt officiel, contrôle, extraction et test de l'exécutable")),
    summary, warning,
    card("2. Version et emplacement", h("div", { class: "grid" }, field("Nom", name), field("Version", version)),
      field("Dossier d'installation", path, "Dossier vide ou inexistant"),
      h("div", { class: "row" }, button("Vérifier le dossier", verify),
        button("Installer", async () => {
   if (!await verify()) throw new Error(t("Choisissez un dossier vide"));
   const { job } = await api("/installations/install", { method: "POST",
     body: { name: name.value, path: path.value, version: version.value || null } });
          const done = await watchJob(job, "Installation d'AssettoServer");
          context.select(done.installation.id);
          await context.reload();
          location.hash = "#/content";
        }, "primary")), result),
    card("3. Avant le premier démarrage", h("p", { class: "soft" },
      t("AssettoServer ne fournit ni voitures ni circuits. Importez leurs données depuis votre propre copie d'Assetto Corsa dans la page Contenu, puis choisissez le circuit et les voitures."))),
  ];
}

export async function settings(context) {
  const cards = context.items.map((item) => {
    const hours = select([[0, "Désactivée"], [6, "Toutes les 6 heures"], [12, "Toutes les 12 heures"], [24, "Chaque jour"], [168, "Chaque semaine"]],
      item.auto_backup_hours);
    return card(item.name, field("Sauvegarde automatique", hours, "Les 14 dernières sauvegardes automatiques sont conservées"),
      h("div", { class: "row" }, button("Enregistrer", async () => {
        await api(`/installations/${item.id}`, { method: "PATCH", body: { auto_backup_hours: Number(hours.value) } });
 toast(t("Paramètres enregistrés"));
      })));
  });
  return [
    head("Paramètres"), ...cards,
    card("Paramètres du panel", h("p", { class: "soft" },
      t("Le port, l'adresse d'écoute et le dossier de données se règlent dans le fichier .env, puis au redémarrage du panel")),
    h("div", { class: "row" }, button("Exporter les paramètres", async () => {
      const data = JSON.stringify(await api("/export"), null, 2);
      const url = URL.createObjectURL(new Blob([data], { type: "application/json" }));
      h("a", { href: url, download: "assettoserver-manager.json" }).click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }))),
  ];
}

export async function security(context) {
  const system = await api("/system");
  const password = (autocomplete) => h("input", { type: "password", autocomplete });
  const [current, next, again] = [password("current-password"), password("new-password"), password("new-password")];
  return [
    head("Sécurité"),
    system.is_admin && h("p", { class: "notice bad" }, t("Le panel tourne avec des privilèges administrateur : utilisez un compte ordinaire")),
    card("Changer le mot de passe", h("div", { class: "grid" }, field("Mot de passe actuel", current),
      field("Nouveau mot de passe", next, "12 caractères au minimum"), field("Confirmation", again)),
    h("div", { class: "row" }, button("Changer le mot de passe", async () => {
      if (next.value !== again.value) throw new Error(t("Les deux mots de passe sont différents"));
      await api("/password", { method: "POST", body: { current: current.value, new: next.value } });
      toast(t("Mot de passe modifié, reconnectez-vous"));
      await context.signedOut();
    }, "primary"))),
    card("Accès au panel", facts([
      ["Adresse utilisée", location.host],
      ["Chiffrement", location.protocol === "https:" ? "HTTPS" : t("aucun, à réserver à cette machine ou à un VPN")],
      ["Session", t("12 heures, cookie HttpOnly")],
      ["Tentatives", t("5 échecs par tranche de 15 minutes")]])),
  ];
}
