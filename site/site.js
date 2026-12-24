// Site statique : apparitions au défilement, copie des commandes, sommaire actif.
// Sans JavaScript, ou avec les animations réduites, tout le contenu reste visible.
document.documentElement.classList.add("js");

document.addEventListener("DOMContentLoaded", () => {
  const make = (tag, className, text) => {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = text;
    return node;
  };

  // Titre d'accueil : un masque par mot, le texte reste lisible par les lecteurs d'écran.
  const title = document.querySelector(".hero h1");
  if (title) {
    const words = title.textContent.split(" ");
    title.replaceChildren(...words.flatMap((word, index) => {
      const mask = make("span", "word", "");
      const inner = make("span", "", word);
      inner.style.setProperty("--i", index);
      mask.append(inner);
      return index ? [" ", mask] : [mask];
    }));
  }

  // Commandes : une ligne après l'autre, et un bouton pour copier.
  document.querySelectorAll("pre").forEach((block) => {
    const code = block.querySelector("code") ?? block;
    const text = code.textContent.trimEnd();
    if (block.closest(".commands")) {
      code.replaceChildren(...text.split("\n").flatMap((line, index) => {
        const node = make("span", "line", line);
 node.style.setProperty("--i", index);
 return index ? ["\n", node] : [node];
      }));
    }
    const frame = make("div", "code", "");
    const button = make("button", "copy", "Copier");
    button.type = "button";
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(text);
 button.textContent = "Copié";
      } catch {
        // Presse-papiers refusé par le navigateur : sélectionne le texte à la place.
        window.getSelection().selectAllChildren(code);
        button.textContent = "Texte sélectionné";
      }
      button.classList.add("done");
      setTimeout(() => {
        button.textContent = "Copier";
        button.classList.remove("done");
      }, 2000);
    });
    block.replaceWith(frame);
    frame.append(block, button);
  });

  // Rangs utilisés par le CSS pour décaler les lignes d'une même liste.
  document.querySelectorAll(".list dl, .install tbody").forEach((group) => {
    [...group.children].forEach((row, index) => row.style.setProperty("--i", index));
  });

  const seen = new IntersectionObserver((entries) => entries.forEach((entry) => {
    if (!entry.isIntersecting) return;
    entry.target.classList.add("seen");
    seen.unobserve(entry.target);
  }), { threshold: 0.2 });
  document.querySelectorAll(".feature, .list, .commands, .install .table, footer").forEach((node) => seen.observe(node));

  // Sommaire d'un guide : le repère suit la section en cours de lecture.
  const toc = document.querySelector(".toc");
  if (!toc) return;
  const mark = toc.querySelector(".mark");
  const links = [...toc.querySelectorAll("a")];
  const headings = links.map((link) => document.getElementById(decodeURIComponent(link.hash.slice(1))));
  let waiting = false;
  const follow = () => {
    waiting = false;
    const end = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
    const passed = headings.filter((heading) => heading && heading.getBoundingClientRect().top < 120).length;
    const index = end && window.scrollY > 0 ? links.length - 1 : Math.max(0, passed - 1);
    links.forEach((link, position) => link.classList.toggle("active", position === index));
    mark.style.transform = `translateY(${links[index].offsetTop}px) scaleY(${links[index].offsetHeight})`;
  };
  const schedule = () => {
    if (!waiting) requestAnimationFrame(follow);
    waiting = true;
  };
  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", schedule);
  follow();
});
