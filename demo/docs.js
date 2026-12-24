// Page Documentation de la démo. Les guides viennent du dossier docs/ et sont
// convertis en HTML par scripts/build_site.py : aucune requête n'est nécessaire.
import { guides } from "./demo-docs-data.js";
import { h, head } from "./dom.js";
import { t } from "./i18n.js";
import { play } from "./motion.js";

let query = "";
let previous = null;

// Le HTML provient uniquement du dépôt, jamais d'une saisie.
function parse(html) {
  const template = document.createElement("template");
  template.innerHTML = html;
  return template.content;
}

const simplify = (text) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
const texts = guides.map((guide) => simplify(`${guide.title} ${parse(guide.html).textContent}`));

export async function docsPage({ path }) {
  const index = Math.max(0, guides.findIndex((guide) => guide.name === path[0]));
  const guide = guides[index];
  const article = h("article", { class: "card prose" }, parse(guide.html));
  const links = guides.map((entry, position) =>
    h("a", { href: `#/docs/${entry.name}`, "aria-current": position === index && "page" }, entry.title));
  const empty = h("p", { class: "muted", hidden: true }, t("Aucun guide ne correspond"));
  const search = h("input", {
    type: "search", value: query, placeholder: t("Rechercher"), "aria-label": t("Rechercher dans les guides"),
  });
  const filter = () => {
    query = search.value;
    const words = simplify(query).split(/\s+/).filter(Boolean);
    links.forEach((link, position) => { link.hidden = !words.every((word) => texts[position].includes(word)); });
    empty.hidden = links.some((link) => !link.hidden);
  };
  search.addEventListener("input", filter);
  filter();

  const step = (offset, label) => guides[index + offset] && h("a", { class: "btn", href: `#/docs/${guides[index + offset].name}` },
    `${t(label)} : ${guides[index + offset].title}`);

  // Le guide arrive du côté vers lequel on avance dans la liste.
  if (previous !== null && previous !== index) {
    const side = index > previous ? 24 : -24;
    play(article, [{ opacity: 0, transform: `translateX(${side}px)` }, { opacity: 1, transform: "none" }], { duration: 420 });
  }
  previous = index;
  requestAnimationFrame(() => {
    const target = path[1] && article.querySelector(`#${CSS.escape(decodeURIComponent(path[1]))}`);
    if (target) target.scrollIntoView();
    else window.scrollTo(0, 0);
  });

  return [
    head(guide.title, t("Documentation du panel, consultable sans connexion")),
    h("div", { class: "guides" },
      h("div", { class: "guide-list" }, search, h("nav", { "aria-label": t("Guides") }, links), empty),
      h("div", { class: "stack" }, article, h("div", { class: "row" }, step(-1, "Précédent"), step(1, "Suivant")))),
  ];
}
