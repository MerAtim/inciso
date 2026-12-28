// Interfaz de Inciso (ADR-0015). Todo lo que viene de la API entra como texto
// (textContent), nunca como HTML: parte de la respuesta la escribió un modelo.
"use strict";

const ENDPOINT = "/api/consultas";
const OFFICIAL_SITE = "https://www.argentina.gob.ar/";

// El motivo de "no encontré" se traduce a un mensaje; el código no se muestra.
const REASONS = {
  sin_fragmento_relevante:
    "No encontré en la normativa cargada un artículo que hable de esto.",
  el_modelo_no_encontro:
    "Encontré artículos parecidos, pero ninguno responde la pregunta.",
  cita_no_verificada:
    "La respuesta citaba un texto que no está en la norma, así que no la muestro.",
  enlace_en_la_respuesta:
    "La respuesta traía un enlace que no sale de la norma, así que no la muestro.",
  el_modelo_fallo:
    "El modelo no pudo armar una respuesta esta vez. Probá de nuevo en un rato.",
  formato_invalido:
    "El modelo no pudo armar una respuesta esta vez. Probá de nuevo en un rato.",
};
const UNKNOWN_REASON = "No encontré una respuesta en la normativa cargada.";

const form = document.getElementById("consulta");
const question = document.getElementById("pregunta");
const button = document.getElementById("enviar");
const result = document.getElementById("resultado");
const notice = document.getElementById("aviso");

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function show(...nodes) {
  result.replaceChildren(...nodes);
}

function showMessage(text, kind) {
  show(element("p", text, `mensaje ${kind}`));
}

function waitText(seconds) {
  return `Buscando en la normativa… ${seconds} s`;
}

function minutesText(seconds) {
  const minutes = Math.ceil(seconds / 60);
  return minutes <= 1 ? "un minuto" : `${minutes} minutos`;
}

function sourceNode(source) {
  const item = element("li", undefined, "fuente");
  const title = [source.norm, source.provision, source.annex].filter(Boolean).join(", ");
  const heading = element("p", undefined, "fuente-titulo");
  if (typeof source.url === "string" && source.url.startsWith(OFFICIAL_SITE)) {
    const link = element("a", title);
    link.href = source.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    heading.append(link);
  } else {
    heading.textContent = title;
  }
  item.append(heading, element("blockquote", source.quote));
  return item;
}

function showAnswer(data) {
  // El aviso de la API reemplaza el de la página: está siempre a la vista, una sola vez.
  if (typeof data.notice === "string" && data.notice) notice.textContent = data.notice;
  if (!data.found) {
    show(
      element("h2", "No encontré la respuesta"),
      element("p", REASONS[data.reason] ?? UNKNOWN_REASON),
    );
    return;
  }
  const list = element("ol", undefined, "fuentes");
  list.append(...data.sources.map(sourceNode));
  show(
    element("h2", "Respuesta"),
    element("p", data.answer, "respuesta"),
    element("h3", "Fuentes"),
    list,
  );
}

function errorText(response) {
  if (response.status === 429) {
    const wait = Number(response.headers.get("Retry-After"));
    const when = Number.isFinite(wait) && wait > 0 ? minutesText(wait) : "unos minutos";
    return `Hiciste muchas preguntas seguidas. Probá de nuevo en ${when}.`;
  }
  if (response.status === 503) {
    // Con Retry-After es que hay otra consulta en curso; sin él, faltan los modelos.
    return response.headers.has("Retry-After")
      ? "Hay otra consulta en curso. Probá de nuevo en un minuto."
      : "El servidor de modelos no está disponible ahora. Probá más tarde.";
  }
  if (response.status === 422) {
    return "La pregunta tiene que tener entre 1 y 1000 caracteres.";
  }
  return "Algo falló del lado del servidor. Probá de nuevo más tarde.";
}

async function ask(text) {
  let response;
  try {
    response = await fetch(ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
    });
  } catch {
    showMessage("No pude conectarme con el servidor.", "error");
    return;
  }
  if (!response.ok) {
    showMessage(errorText(response), "error");
    return;
  }
  showAnswer(await response.json());
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text) {
    showMessage("Escribí una pregunta.", "error");
    question.focus();
    return;
  }
  button.disabled = true;
  // El contador cambia cada segundo: va fuera de lo que anuncia el lector de pantalla.
  const counter = element("span", waitText(0));
  counter.setAttribute("aria-hidden", "true");
  const status = element("p", undefined, "mensaje espera");
  const announced = "Buscando en la normativa. Puede tardar cerca de un minuto.";
  status.append(element("span", announced, "solo-lector"), counter);
  show(status);
  const started = Date.now();
  const timer = setInterval(() => {
    counter.textContent = waitText(Math.round((Date.now() - started) / 1000));
  }, 1000);
  try {
    await ask(text);
  } finally {
    clearInterval(timer);
    button.disabled = false;
  }
});
