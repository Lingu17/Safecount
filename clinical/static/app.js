import { Builder } from "./builder.js";
import { el, number, request, table } from "./dom.js";

const find = (id) => document.getElementById(id);
const VIEWS = ["ask", "quality", "safety", "log"];
let builder;
let overview;

function fail(error) {
  find("failure").textContent = error.message;
  find("failure").hidden = false;
}

function showView() {
  const wanted = location.hash.slice(1);
  const view = VIEWS.includes(wanted) ? wanted : "ask";
  for (const name of VIEWS) find(`view-${name}`).hidden = name !== view;
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === `#${view}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  scrollTo(0, 0);
  if (view === "log") showLog().catch(fail);
}

function bar(share) {
  const space = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(space, "svg");
  svg.setAttribute("class", "track");
  svg.setAttribute("aria-hidden", "true");
  const rect = document.createElementNS(space, "rect");
  rect.setAttribute("width", `${Math.max(share * 100, 0.5)}%`);
  rect.setAttribute("height", "8");
  rect.setAttribute("rx", "2");
  svg.append(rect);
  return svg;
}

function showAnswer(question, result) {
  const { outcome, count } = result;
  const headline = { answered: () => number(count), rounded: () => `≈ ${number(count)}`, refused: () => "Withheld" }[outcome]();
  const last = question.criteria.length - 1;
  const finalStep = { applied: last >= 0 ? last : "start", count, outcome };
  const steps = outcome === "refused" ? [] : [...result.steps, finalStep];
  const shown = steps.filter((step) => step.applied !== "everyone");
  const widest = Math.max(1, ...shown.map((step) => step.count ?? 0));
  const items = shown.map((step) => el("li", {},
    el("div", { class: "step" }, el("span", {}, builder.describe(question, step.applied)),
      el("b", {}, step.count == null ? "withheld" : `${step.outcome === "rounded" ? "≈ " : ""}${number(step.count)}`)),
    step.count == null ? null : bar(step.count / widest)));
  const path = items.length ? el("ol", {}, ...items)
    : el("p", { class: "empty" }, "The steps are hidden too, because they could reveal the count. Try a wider value or remove a condition.");
  const save = el("button", { type: "button", on: { click: () => download(question) } }, "Download question");
  find("answer").replaceChildren(
    el("div", { class: "result" },
      el("div", { class: `total ${outcome}` }, el("strong", {}, headline),
        el("p", {}, result.message ?? `of ${number(overview.patients)} patients in the dataset`)),
      el("div", { class: "path" }, path)),
    el("div", { class: "receipt" }, el("span", {}, "Receipt ", el("code", {}, result.receipt.id),
      ". The same question, data and code always give this receipt."), save));
}

function download(question) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(question, null, 2)], { type: "application/json" }));
  el("a", { href: url, download: "question.json" }).click();
  URL.revokeObjectURL(url);
}

async function ask(event) {
  event.preventDefault();
  const button = event.target.querySelector("[type=submit]");
  const question = structuredClone(builder.question);
  find("failure").hidden = true;
  button.disabled = true;
  try {
    showAnswer(question, await request("/api/count", question));
  } catch (error) {
    find("answer").replaceChildren();
    fail(error);
  } finally {
    button.disabled = false;
  }
}

function showQuality() {
  table(find("files"), [["File"], ["Rows read", "number"], ["Stored", "number"], ["Rejected or removed", "number"]],
    Object.entries(overview.files).map(([name, total]) => [`${name}.csv`, number(total.read), number(total.stored), number(total.rejected)]));
  table(find("rules"), [["Rows", "number"], ["Rule and reason"], ["File"], ["Result"]],
    overview.rules.map((rule) => [number(rule.rows), [rule.title, el("small", {}, rule.why)], rule.source,
      el("span", { class: "tag" }, rule.action)]));
}

function showSafety() {
  const { values_checked: checked, found } = overview.leak_scan;
  find("scan").textContent = `After every build, ${number(checked)} stored values are compared with every original name, address and ID number. ${found} were found. One match would stop the dataset being published.`;
  table(find("attacks"), [["Attack"], ["Response"], ["Result"]],
    overview.attacks.map((attack) => [attack.attack, attack.response,
      el("span", { class: attack.passed ? "tag" : "tag bad" }, attack.passed ? "Handled" : "Got through")]),
    "Not run yet. Run: python -m clinical stress --data <folder>");
}

async function showLog() {
  const names = { answered: "Exact count", rounded: "Rounded", refused: "Withheld" };
  table(find("history"), [["Asked"], ["Question"], ["Outcome"]],
    (await request("/api/log")).map((entry) => [new Date(entry.asked_at).toLocaleString(), builder.sentence(entry.question),
      el("span", { class: entry.outcome === "answered" ? "tag" : "tag held" }, names[entry.outcome])]),
    "No questions yet.");
}

async function main() {
  const [facts, concepts] = await Promise.all([request("/api/overview"), request("/api/concepts")]);
  overview = facts;
  builder = new Builder(find("clauses"), concepts);
  builder.load(overview.research_question);
  find("version").textContent = `Version ${overview.version}, dataset ${overview.dataset.slice(0, 12)}.`;
  find("question").addEventListener("submit", ask);
  // An answer belongs to the question that was asked, so any edit clears it.
  for (const event of ["input", "click"]) {
    find("question").addEventListener(event, (e) => {
      if (event === "input" || e.target.closest("button[type=button]")) find("answer").replaceChildren();
    });
  }
  find("reset").addEventListener("click", () => builder.load(overview.research_question));
  for (const button of document.querySelectorAll("[data-add]")) button.addEventListener("click", () => builder.add(button.dataset.add));
  showQuality();
  showSafety();
  addEventListener("hashchange", showView);
  showView();
}

main().catch(fail);
