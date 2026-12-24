// Premier lancement : code affiché par l'installateur, contrôle, compte.
import { api, setCsrf } from "./api.js";
import { button, bytes, facts, field, h, secret } from "./dom.js";
import { t } from "./i18n.js";

const STEPS = ["Code", "Vérification", "Compte"];

export function setupForm(brand, onDone) {
  const form = h("form", { class: "card stack" });
  const code = h("input", { autocomplete: "off", spellcheck: "false", placeholder: "XXXX-XXXX-XXXX", maxlength: 20 });
  const [, page, fromLink] = location.hash.split("/");
  if (page === "setup" && fromLink) code.value = decodeURIComponent(fromLink);
  let submit = () => {};
  const show = (step, title, content, next, label) => {
    const action = button(label, next, "primary");
    submit = () => action.click();
    form.replaceChildren(brand,
      h("ol", { class: "steps", "aria-label": t("Étapes") }, STEPS.map((name, index) =>
        h("li", { "aria-current": index === step && "step" }, `${index + 1}. ${t(name)}`))),
      h("h1", {}, t(title)), ...content, h("div", { class: "row end" }, action));
    form.querySelector("input")?.focus();
  };
  const askCode = () => show(0, "Installer le panel", [
    h("p", { class: "soft" }, t("Saisissez le code affiché par l'installateur ou dans la fenêtre du panel. Il prouve que ce serveur est le vôtre.")),
    field("Code d'installation", code, "Code perdu : lancez « python -m app setup-code » sur le serveur"),
  ], async () => showSystem(await api("/setup/check", { method: "POST", body: { code: code.value } })), "Continuer");

  const showSystem = (system) => show(1, "Votre machine", [
    facts([["Système", system.os_label], ["Architecture", system.arch], ["Python", system.python],
      ["Espace libre", bytes(system.disk.free)], ["AssettoServer", system.asset]]),
    ...[system.unsupported_reason, ...system.warnings].filter(Boolean).map((text) => h("p", { class: "notice" }, text)),
  ], async () => askAccount(), "Continuer");

  const askAccount = () => {
    const name = h("input", { autocomplete: "username", maxlength: 40 });
    const first = secret("Mot de passe", { autocomplete: "new-password" }, "12 caractères au minimum");
    const again = secret("Confirmation", { autocomplete: "new-password" });
    show(2, "Votre compte administrateur", [field("Nom", name, "De 3 à 40 lettres, chiffres, points ou tirets"), first.node, again.node], async () => {
      if (first.input.value !== again.input.value) throw new Error(t("Les deux mots de passe sont différents"));
      const { csrf } = await api("/setup", { method: "POST", body: { code: code.value, name: name.value, password: first.input.value } });
      setCsrf(csrf);
      // Le code ne reste ni dans l'adresse ni dans l'historique.
      history.replaceState(null, "", "#/install");
      await onDone();
    }, "Créer le compte");
  };
  form.addEventListener("submit", (event) => { event.preventDefault(); submit(); });
  // Permet de valider avec la touche Entrée malgré les boutons ordinaires.
  form.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.target.tagName === "INPUT") { event.preventDefault(); submit(); }
  });
  askCode();
  return form;
}
