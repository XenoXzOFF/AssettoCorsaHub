// Animations de l'interface. Chacune explique un changement : un nombre qui
// évolue, une page qui change, une notification qui part. Rien ne boucle.
const EASE = "cubic-bezier(.22, 1, .36, 1)";
const preference = window.matchMedia("(prefers-reduced-motion: reduce)");

export const reduced = () => preference.matches;

// Joue une animation, ou rien si le système demande moins de mouvement.
export function play(node, frames, options = {}) {
  if (!node || reduced()) return null;
  return node.animate(frames, { duration: 320, easing: EASE, fill: "backwards", ...options });
}

const shown = new WeakMap();

// Affiche une valeur. Un nombre rejoint la nouvelle valeur en passant par les intermédiaires.
export function tween(node, value, format = (number) => String(Math.round(number))) {
  const previous = shown.get(node);
  if (previous?.value === value) return;
  if (previous) cancelAnimationFrame(previous.frame);
  if (typeof value !== "number") {
    shown.set(node, { value });
    node.textContent = value;
    return;
  }
  const from = typeof previous?.current === "number" ? previous.current : 0;
  const entry = { value, current: from };
  shown.set(node, entry);
  if (reduced() || document.hidden) {
    entry.current = value;
    node.textContent = format(value);
    return;
  }
  let start;
  const step = (now) => {
    start ??= now;
    const progress = Math.min(1, Math.max(0, (now - start) / 600));
    entry.current = progress === 1 ? value : from + (value - from) * (1 - (1 - progress) ** 4);
    node.textContent = format(entry.current);
    if (progress < 1) entry.frame = requestAnimationFrame(step);
  };
  node.textContent = format(from);
  entry.frame = requestAnimationFrame(step);
}

let lastTop = null;

// La navigation est reconstruite à chaque page : le repère part de l'ancienne ligne.
export function moveNavMark(nav, mark) {
  const top = nav.querySelector("[aria-current]")?.offsetTop ?? 0;
  const place = (value) => `translateY(${value}px)`;
  mark.style.transform = place(top);
  if (lastTop !== null && lastTop !== top) {
    play(mark, [{ transform: place(lastTop) }, { transform: place(top) }], { duration: 360 });
  }
  lastTop = top;
}
