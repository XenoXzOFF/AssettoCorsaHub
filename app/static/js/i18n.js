// Traductions. Le texte français sert de clé : pour ajouter une langue, créer
// un dictionnaire { "Démarrer": "Start" } et l'enregistrer dans LOCALES.
const LOCALES = { fr: {} };

let current = "fr";

export function setLocale(name) {
  if (LOCALES[name]) {
    current = name;
    document.documentElement.lang = name;
  }
}

export function t(text, values = {}) {
  const translated = LOCALES[current][text] ?? text;
  return translated.replace(/\{(\w+)\}/g, (match, key) => values[key] ?? match);
}

export const locale = () => current;
