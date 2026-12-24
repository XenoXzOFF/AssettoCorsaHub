// Suivi d'une tâche longue dans une modale.
import { stream } from "./api.js";
import { h, modal } from "./dom.js";
import { t } from "./i18n.js";

export function watchJob(id, title) {
  return new Promise((resolve, reject) => {
    const bar = h("progress", { max: 100 });
    const message = h("p", { class: "soft break" }, t("Préparation"));
    const close = h("button", { type: "button", class: "btn", disabled: true }, t("Fermer"));
    const dialog = modal(title, h("div", { class: "stack" }, bar, message), [close]);
    let finish = () => {};
    dialog.addEventListener("cancel", (event) => close.disabled && event.preventDefault());
    close.addEventListener("click", () => dialog.close());
    const end = (text, callback) => {
      message.textContent = text;
      close.disabled = false;
      finish = callback;
    };
    const stop = stream(`/jobs/${id}/events`, (job, done) => {
      bar.value = job.percent;
      message.textContent = job.message;
      if (job.state === "running") return;
      done();
      end(job.message, () => (job.state === "done" ? resolve(job.result) : reject(new Error(job.message))));
    }, (error) => end(error, () => reject(new Error(error))));
    dialog.addEventListener("close", () => { stop(); finish(); });
  });
}
