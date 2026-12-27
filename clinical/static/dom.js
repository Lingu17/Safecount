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

export const number = (value) => value.toLocaleString("en-US");

export async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(path, { ...options, signal: AbortSignal.timeout(20000) });
  } catch {
    throw new Error("The server did not respond. Check that 'python -m clinical serve' is still running.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `The server returned error ${response.status}.`);
  return data;
}

export function table(target, headings, rows, emptyText) {
  const head = el("tr", {}, ...headings.map(([text, kind]) => el("th", { scope: "col", class: kind }, text)));
  const body = rows.length
    ? rows.map((cells) => el("tr", {}, ...cells.map((cell, i) => el("td", { class: headings[i][1] }, ...[cell].flat()))))
    : [el("tr", {}, el("td", { colspan: headings.length, class: "empty" }, emptyText))];
  target.replaceChildren(el("thead", {}, head), el("tbody", {}, ...body));
}
