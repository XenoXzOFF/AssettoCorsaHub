// Contenu du serveur et sauvegardes.
import { api, downloadUrl } from "./api.js";
import { button, bytes, card, check, confirmAction, date, facts, field, h, head, modal, select, table, tabs, toast } from "./dom.js";
import { t } from "./i18n.js";

export async function content(context) {
  const { base, item } = context;
  const data = await api(`${base}/content`);
  const remove = (kind, name) => button("Supprimer", async () => {
    if (!await confirmAction("Supprimer le contenu", t("Le contenu est sauvegardé avant la suppression"), { action: "Supprimer", phrase: name })) return;
    await api(`${base}/content/${kind}/${encodeURIComponent(name)}/delete`, { method: "POST", body: { confirm: true } });
    toast(t("Contenu supprimé"));
    await context.reload();
  }, "small danger");

  const importer = () => {
    const kind = select([["cars", "Voitures et skins"], ["tracks", "Circuits"]], "cars");
    const file = h("input", { type: "file", accept: ".zip" });
    const overwrite = check("Remplacer les fichiers existants, après sauvegarde");
    return card(null, h("div", { class: "grid" }, field("Type de contenu", kind), field("Archive ZIP", file)), overwrite.node,
      h("p", { class: "soft" }, t("L'archive contient un dossier par voiture ou par circuit, ou un chemin content/cars ou content/tracks. Les fichiers exécutables sont refusés.")),
      h("div", { class: "row" }, button("Importer", async () => {
        if (!file.files[0]) throw new Error(t("Choisissez une archive ZIP"));
 const result = await api(`${base}/content/${kind.value}?overwrite=${overwrite.input.checked}`, { method: "PUT", file: file.files[0] });
 toast(t("{files} fichier(s) importés : {items}", { files: result.files, items: result.items.join(", ") }));
        await context.reload();
      }, "primary")));
  };

  const browser = async () => {
    const holder = h("div", { class: "stack" });
    const open = async (path) => {
      const entries = await api(`${base}/browse?path=${encodeURIComponent(path)}`);
      const parent = path.split("/").slice(0, -1).join("/");
      holder.replaceChildren(h("div", { class: "row" }, path && button("Dossier parent", () => open(parent), "small"),
        h("span", { class: "mono soft break" }, `/${path}`)),
      table(["Nom", "Taille"], entries.map((entry) => h("tr", {},
        h("td", {}, entry.directory ? button(`${entry.name}/`, () => open(entry.path), "small plain") : entry.name),
        h("td", {}, entry.directory ? "—" : bytes(entry.size)))), "Dossier vide"));
    };
    await open("");
    return card(null, holder);
  };

  return [head("Contenu", item.name), tabs([
    ["Voitures", () => card(null, table(["Voiture", "Skins", "Données", ""], data.cars.map((car) => h("tr", {},
      h("td", {}, car.name), h("td", { class: "soft break" }, car.skins.join(", ") || "—"),
      h("td", {}, t(car.has_data ? "data.acd présent" : "data.acd absent")),
      h("td", { class: "actions" }, remove("cars", car.name)))), "Aucune voiture importée"))],
    ["Circuits", () => card(null, table(["Circuit", "Configurations", "Spline IA", ""], data.tracks.map((track) => h("tr", {},
      h("td", {}, track.name), h("td", { class: "soft break" }, track.layouts.join(", ") || "—"),
      h("td", {}, t(track.has_ai ? "présente" : "absente")), h("td", { class: "actions" }, remove("tracks", track.name)))), "Aucun circuit importé"))],
    ["Importer", importer],
    ["Fichiers", browser],
  ])];
}

const KINDS = { manual: "Manuelle", auto: "Automatique", pre_update: "Avant mise à jour", pre_edit: "Avant modification", pre_restore: "Avant restauration" };
const SCOPES = { config: "Configurations", content: "Configurations et contenu", program: "Programme et configurations", full: "Installation complète" };

export async function backups(context) {
  const { base, item } = context;
  const list = await api(`${base}/backups`);
  const scope = select(Object.entries(SCOPES), "config", { "aria-label": t("Contenu de la sauvegarde") });
  const show = async (backup) => {
    const detail = await api(`${base}/backups/${backup.id}`);
    const close = h("button", { type: "button", class: "btn", onclick: () => dialog.close() }, t("Fermer"));
    const dialog = modal("Détail de la sauvegarde", h("div", { class: "stack" }, facts([
      ["Date", date(detail.created_at)], ["Type", t(KINDS[detail.kind])], ["Version", detail.version], ["Taille", bytes(detail.size)]]),
    h("div", { class: "log" }, detail.files.map((name) => h("div", {}, name)))), [close]);
  };
  const act = (backup, action, title, message, done) => async () => {
    if (!await confirmAction(title, t(message), { action: title })) return;
    await api(`${base}/backups/${backup.id}/${action}`, { method: "POST", body: { confirm: true } });
    toast(t(done));
    await context.reload();
  };
  const rows = list.map((backup) => h("tr", {},
    h("td", {}, date(backup.created_at)), h("td", {}, t(KINDS[backup.kind])), h("td", {}, t(SCOPES[backup.scope])),
    h("td", {}, backup.version ?? "—"), h("td", {}, backup.file_count), h("td", {}, bytes(backup.size)),
    h("td", { class: "actions" }, button("Détail", () => show(backup), "small"),
      h("a", { class: "btn small", href: downloadUrl(`${base}/backups/${backup.id}/download`), download: true }, t("Exporter")),
      button("Restaurer", act(backup, "restore", "Restaurer", "L'état actuel est sauvegardé avant la restauration ; le serveur doit être arrêté", "Sauvegarde restaurée"), "small"),
      button("Supprimer", act(backup, "delete", "Supprimer", "Cette sauvegarde sera définitivement perdue", "Sauvegarde supprimée"), "small danger"))));
  return [
    head("Sauvegardes", item.name, scope, button("Sauvegarder", async () => {
      await api(`${base}/backups`, { method: "POST", body: { scope: scope.value } });
      toast(t("Sauvegarde créée"));
      await context.reload();
    }, "primary")),
    card(null, table(["Date", "Type", "Contenu", "Version", "Fichiers", "Taille", ""], rows, "Aucune sauvegarde pour cette installation")),
  ];
}
