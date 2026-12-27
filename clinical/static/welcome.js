// What the Ask page shows before the first count: who is in the dataset and what can be asked.
import { el, number, tool } from "./dom.js";
import { crowd, unitFor } from "./people.js";

const NARROW = matchMedia("(max-width: 760px)");
const SHOWN = 4;
const TOPICS = [
  ["diagnosis", "stethoscope", "diagnoses", "SNOMED CT", ["44054006", "59621000", "230690007", "53741008"]],
  ["drug", "capsule", "drugs", "by ingredient", ["metformin", "lisinopril", "simvastatin", "clopidogrel"]],
  ["lab", "vials", "lab results", "LOINC", [["4548-4", 5.7], ["39156-5", 30], ["8480-6", 140], ["18262-6", 130]]],
];

function questions(kind, familiar, words) {
  if (kind === "lab") {
    return familiar.map(([name, value]) => ({ start: null, criteria: [{ kind, name, compare: ">", value }] })).filter((question) => words.knows(question));
  }
  const known = familiar.map((name) => ({ start: { kind, name }, criteria: [] })).filter((question) => words.knows(question));
  return known.length ? known : words.options[kind].slice(0, SHOWN).map(([name]) => ({ start: { kind, name }, criteria: [] }));
}

function topic([kind, instrument, label, system, familiar], words, open) {
  const items = questions(kind, familiar, words).map((question) => {
    const { name } = question.start ?? question.criteria[0];
    const code = words.code(kind, name) ? el("small", {}, name) : null;
    return el("li", {}, el("button", { type: "button", on: { click: () => open(question) } }, words.title(question), code));
  });
  return el("section", {}, el("h2", {}, tool(instrument, 30), el("b", {}, number(words.options[kind].length)), ` ${label}`, el("small", {}, system)), el("ul", {}, ...items));
}

export function welcome({ overview: { patients, files }, words }, open) {
  const unit = unitFor(patients);
  const each = unit === 1 ? "one patient" : `about ${number(unit)} patients`;
  const totals = ["conditions", "medications", "observations"].map((name) => el("div", {}, el("dt", {}, number(files[name].stored)), el("dd", {}, name)));
  return el("div", { class: "welcome" },
    el("section", { class: "everyone" },
      el("div", { class: "everyone-head" }, el("p", {}, el("strong", {}, number(patients)), " patients are ready to be counted"), el("dl", {}, ...totals)),
      crowd(patients, 0, NARROW.matches ? 30 : 90, unit),
      el("p", { class: "caption" }, `Each figure is ${each}. Select a field on the band to change the question, then count.`)),
    el("div", { class: "topics" }, ...TOPICS.map((entry) => topic(entry, words, open))));
}
