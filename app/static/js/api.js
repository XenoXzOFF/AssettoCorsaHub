// Accès à l'API REST. La démo statique remplace ce fichier par une version
// simulée : aucune autre partie de l'interface ne parle au réseau.
let csrf = "";

// Pages ajoutées par la démo : le vrai panel n'en a pas.
export const extraPages = [];

export const setCsrf = (value) => { csrf = value || ""; };
export const downloadUrl = (path) => `/api${path}`;

export async function api(path, { method = "GET", body, file } = {}) {
  const headers = {};
  if (method !== "GET") headers["X-CSRF-Token"] = csrf;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: file ?? (body === undefined ? undefined : JSON.stringify(body)),
    });
  } catch {
    throw new Error("Le panel ne répond pas.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && path !== "/login") {
      window.dispatchEvent(new Event("asm:logout"));
    }
    const error = new Error(data?.error?.message ?? `Erreur ${response.status}`);
    error.code = data?.error?.code;
    throw error;
  }
  return data;
}

// Flux temps réel ; renvoie une fonction qui le ferme.
export function stream(path, onData, onFailure = () => {}) {
  const source = new EventSource(`/api${path}`);
  source.onmessage = (event) => onData(JSON.parse(event.data), () => source.close());
  source.addEventListener("failure", (event) => {
    source.close();
    const failure = JSON.parse(event.data);
    if (failure.code === "unauthenticated") window.dispatchEvent(new Event("asm:logout"));
    else onFailure(failure.message);
  });
  return () => source.close();
}
