import { drawAnswer, qualityFacts } from "./answer.js";
import { Datasets } from "./datasets.js";
import { capital, clearFailure, download, el, number, pill, request, showFailure, skeleton, table } from "./dom.js";
import { choices, Editor } from "./editor.js";
import { Library } from "./library.js";
import { Words } from "./words.js";
import { welcome } from "./welcome.js";

const find = (id) => document.getElementById(id);
const VIEWS = ["ask", "quality", "safety", "log", "datasets", "empty"];
const REMEMBERED = "safecount.dataset";
const ACTION_KINDS = { rejected: "bad" };

let current = null; // { id, overview, words } of the dataset on screen
let editor;
let library;
let datasets;
let previous = null; // the last answer shown, so a changed question can be compared with it

function clearAnswer() {
  clearFailure();
  find("answer").replaceChildren(...(current ? [welcome(current, openQuestion)] : []));
}

function showView() {
  const wanted = location.hash.slice(1);
  let view = VIEWS.includes(wanted) ? wanted : "ask";
  if (!current && view !== "datasets") view = "empty";
  for (const name of VIEWS) find(`view-${name}`).hidden = name !== view;
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === `#${view}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  scrollTo(0, 0);
  if (view === "log") showLog().catch(showFailure);
}

function changeView() {
  clearFailure();
  showView();
  if (location.hash === "#datasets") datasets.refresh();
}

async function ask(event) {
  event.preventDefault();
  const button = event.target.querySelector("[type=submit]");
  const question = structuredClone(editor.question);
  const dataset = current;
  clearFailure();
  find("answer").replaceChildren(el("div", { class: "waiting" }, "Counting patients."));
  button.disabled = true;
  try {
    const result = await request(`/api/count?dataset=${dataset.id}`, { body: question });
    // Drop the answer if the question or dataset changed while it was being counted.
    if (dataset !== current || JSON.stringify(question) !== JSON.stringify(editor.question)) return;
    const different = previous?.title === dataset.words.title(question) ? null : previous;
    previous = drawAnswer(find("answer"), { question, result, words: dataset.words, dataset, breakdowns: {}, previous: different, fail: showFailure, open: openQuestion });
  } catch (error) {
    clearAnswer();
    showFailure(error);
  } finally {
    button.disabled = false;
  }
}

function openQuestion(question) {
  editor.load(question);
  clearAnswer();
  location.hash = "ask";
}

function showRules(action) {
  const rules = current.overview.rules.filter((rule) => action === "all" || rule.action === action);
  table(find("rules"), [["Rows", "number"], ["Rule and reason"], ["File"], ["Result"]],
    rules.map((rule) => [number(rule.rows), [rule.title, el("small", {}, rule.why)], rule.source, pill(rule.action, ACTION_KINDS[rule.action])]),
    "No rule had to change anything.");
}

// Only checks that were really made on this dataset are listed.
function showAccuracy({ verified, accuracy }) {
  const facts = [];
  if (verified != null) facts.push(["Main question", verified ? "Same count when separate code reads the raw files directly." : "The raw files gave a different count. Do not rely on this dataset."]);
  if (accuracy) {
    const { questions, different, labs, diagnoses } = accuracy;
    facts.push([`${number(questions)} random questions`, `${number(different)} gave a different count from the raw files.`],
      ["What they covered", `${number(labs)} lab tests and ${number(diagnoses)} diagnoses, in random mixes with drugs, ages, dates and sex.`]);
  }
  find("accuracy").replaceChildren(...facts.map(([title, text]) => el("div", {}, el("dt", {}, title), el("dd", {}, text))));
}

function showQuality({ files, rules }) {
  table(find("files"), [["File"], ["Rows read", "number"], ["Stored", "number"], ["Rejected or removed", "number"]],
    Object.entries(files).map(([name, total]) => [`${name}.csv`, number(total.read), number(total.stored), number(total.rejected)]));
  const actions = [...new Set(rules.map((rule) => rule.action))];
  const options = [["all", "All"], ...actions.map((action) => [action, capital(action)])];
  find("actions-filter").replaceChildren(choices("Show rules that were", options, "all", showRules));
  showRules("all");
}

function showSafety({ leak_scan: { values_checked: checked, found }, attacks }) {
  find("scan").textContent = `Before this dataset was published, ${number(checked)} stored values were compared with every original name, address and ID number. ${found} were found. One match would have stopped it.`;
  table(find("attacks"), [["Attack"], ["Response"], ["Result"]],
    attacks.map((attack) => [attack.attack, attack.response, attack.passed ? pill("Handled", "good") : pill("Got through", "bad")]),
    "The attack suite runs from the command line, on a folder of raw files: python -m clinical stress --data <folder>");
}

function showTrust({ patients, files, leak_scan, min_count: least }) {
  find("least").textContent = least;
  const rows = Object.values(files).reduce((sum, total) => sum + total.read, 0);
  const short = rows < 1e6 ? number(rows) : `${(rows / 1e6).toFixed(2)}M`;
  find("trust").replaceChildren(...[[`${number(patients)} patients`], [`${short} rows`], [`${leak_scan.found} leaks found`, leak_scan.found ? "bad" : "good"],
    [`Groups under ${least} withheld`]].map(([text, kind]) => el("li", { class: `pill ${kind ?? ""}` }, text)));
}

async function showLog() {
  const outcomes = { answered: ["Exact count", "good"], rounded: ["Approximate", "held"], refused: ["Withheld", "held"], "broken down": ["Broken down"] };
  const { id, words } = current;
  skeleton(find("history"));
  let entries = [];
  try {
    entries = await request(`/api/log?dataset=${id}`);
  } catch (error) {
    find("history").replaceChildren();
    throw error;
  }
  if (id !== current?.id) return;
  table(find("history"), [["Asked", "time"], ["Question"], ["Outcome"], ["", "end"]],
    entries.map((entry) => [new Date(entry.asked_at).toLocaleString(), words.title(entry.question), pill(...outcomes[entry.outcome]),
      el("button", { type: "button", class: "small", "aria-label": `Ask again: ${words.title(entry.question)}`, on: { click: () => openQuestion(entry.question) } }, "Ask again")]),
    "No questions yet.");
}

function showSwitcher(list) {
  const ready = list.filter((dataset) => dataset.status === "ready");
  find("switcher-list").replaceChildren(...ready.map((dataset) => el("button", {
    type: "button", "aria-current": dataset.id === current?.id ? "true" : null, on: { click: () => openDataset(dataset.id) },
  }, el("span", {}, dataset.name), el("small", {}, number(dataset.patients)))));
  find("switcher").hidden = !ready.length;
  if (current && !ready.some((dataset) => dataset.id === current.id)) loadDataset(ready[0]?.id).catch(showFailure);
}

async function openDataset(id) {
  find("switcher-list").hidePopover();
  try {
    await loadDataset(id);
  } catch (error) {
    showFailure(error);
  }
}

async function loadDataset(id) {
  if (!id) {
    current = null;
    find("trust").replaceChildren();
    find("version").textContent = "";
    find("library").replaceChildren();
    showView();
    return;
  }
  for (const name of ["files", "rules", "attacks"]) skeleton(find(name));
  const [overview, concepts] = await Promise.all([request(`/api/overview?dataset=${id}`), request(`/api/concepts?dataset=${id}`)]);
  current = { id, overview, words: new Words(concepts) };
  previous = null;
  localStorage.setItem(REMEMBERED, id);
  editor.words = current.words;
  editor.load(editor.question ?? overview.research_question);
  library ??= new Library(find("library"), current.words, overview.research_question, openQuestion);
  library.words = current.words;
  library.render();
  find("switcher-name").textContent = overview.name;
  find("version").textContent = `Version ${overview.version}, dataset ${overview.dataset.slice(0, 8)}`;
  clearAnswer();
  showTrust(overview);
  showAccuracy(overview);
  showQuality(overview);
  showSafety(overview);
  showSwitcher(datasets.list);
  showView();
}

async function start() {
  await datasets.load();
  datasets.refresh(true);
  const ready = datasets.list.filter((dataset) => dataset.status === "ready").map((dataset) => dataset.id);
  const remembered = localStorage.getItem(REMEMBERED);
  await loadDataset(ready.includes(remembered) ? remembered : ready[0]);
}

function main() {
  editor = new Editor(find("sentence"), find("editor"), null, clearAnswer);
  datasets = new Datasets(async (id) => {
    await openDataset(id);
    location.hash = "ask";
  }, showSwitcher);
  find("question").addEventListener("submit", ask);
  find("save").addEventListener("click", () => library.save(editor.question));
  find("quality-report").addEventListener("click", () => download("data-quality-report.json", qualityFacts(current.overview)));
  find("switcher-list").addEventListener("toggle", (event) => {
    const { left, bottom } = find("switcher").getBoundingClientRect();
    if (event.newState === "open") Object.assign(event.target.style, { left: `${Math.min(left, innerWidth - 292)}px`, top: `${bottom + scrollY + 4}px` });
  });
  addEventListener("hashchange", changeView);
  const attempt = () => start().catch((error) => showFailure(error, attempt));
  attempt();
}

main();
