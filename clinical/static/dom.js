// Text always goes in as text nodes, so names from the data can never become markup.
export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name === "on") for (const [event, handler] of Object.entries(value)) node.addEventListener(event, handler);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.filter((child) => child != null));
  return node;
}

// The instruments are decoration, so screen readers skip them.
export const tool = (name, size) => el("img", { class: "tool", src: `/static/tools/${name}.svg`, alt: "", width: size, height: size });

export const number = (value) => value.toLocaleString("en-US");

export const pill = (text, kind = "") => el("span", { class: `pill ${kind}` }, text);

export const capital = (text) => text[0].toUpperCase() + text.slice(1);

const OFFLINE = "The server did not respond. Check that 'python -m clinical serve' is still running.";

export function showFailure(error, retry) {
  const banner = document.getElementById("failure");
  const [text, button] = banner.children;
  text.textContent = error.message;
  button.hidden = !retry;
  button.onclick = retry ?? null;
  banner.hidden = false;
}

export function clearFailure() {
  document.getElementById("failure").hidden = true;
}

// Any success proves the server is back. Background polling leaves other messages for the person to read.
function serverAnswered(quiet) {
  if (!quiet || document.querySelector("#failure span").textContent === OFFLINE) clearFailure();
}

export async function request(path, { body, method = body === undefined ? "GET" : "POST", file, quiet = false } = {}) {
  const options = file ? { method, body: file } : { method, signal: AbortSignal.timeout(20000) };
  if (body !== undefined) Object.assign(options, { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error(OFFLINE);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(typeof data?.detail === "string" ? capital(data.detail) : `The server returned error ${response.status}.`);
    throw Object.assign(error, { problems: data?.problems ?? {}, status: response.status });
  }
  serverAnswered(quiet);
  return data;
}

export function download(filename, content) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(content, null, 2)], { type: "application/json" }));
  el("a", { href: url, download: filename }).click();
  URL.revokeObjectURL(url);
}

export function skeleton(target, rows = 4) {
  target.replaceChildren(el("tbody", {}, ...Array.from({ length: rows }, () => el("tr", {}, el("td", {}, el("span", { class: "bone wide" }))))));
}

export function table(target, headings, rows, emptyText) {
  const head = el("tr", {}, ...headings.map(([text, kind]) => el("th", { scope: "col", class: kind }, text)));
  const body = rows.length
    ? rows.map((cells) => el("tr", {}, ...cells.map((cell, i) => el("td", { class: headings[i][1] }, ...[cell].flat()))))
    : [el("tr", {}, el("td", { colspan: headings.length, class: "empty" }, emptyText))];
  target.replaceChildren(el("thead", {}, head), el("tbody", {}, ...body));
}
