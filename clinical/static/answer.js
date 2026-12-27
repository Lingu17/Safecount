// Draws one answer: the count, the path that led to it, and safe breakdowns.
import { capital, download, el, number, pill, request } from "./dom.js";
import { choices } from "./editor.js";
import { crowd, unitFor } from "./people.js";

const COLUMNS = matchMedia("(max-width: 760px)");

const about = (outcome, count) => (outcome === "rounded" ? `≈ ${number(count)}` : number(count));

function bars(rows) {
  const widest = Math.max(1, ...rows.map((row) => row.count ?? 0));
  return el("ol", { class: "bars" }, ...rows.map(({ label, count, outcome, note }) => {
    const fill = el("i");
    fill.style.width = `${((count ?? 0) / widest) * 100}%`;
    const value = count == null ? pill("withheld", "held") : el("b", {}, about(outcome, count));
    return el("li", {}, el("div", {}, el("span", {}, label, note ? el("small", {}, note) : null), value), el("div", { class: "track", "aria-hidden": "true" }, fill));
  }));
}

function breakdown({ question, dataset, breakdowns, fail }) {
  const target = el("div", { "aria-live": "polite" });
  const options = [["sex", "Sex"], ...(question.start ? [["age", "Age"]] : []), ["race", "Race"]];
  const labels = { F: "Female", M: "Male" };
  const show = async (by) => {
    try {
      const { groups } = await request(`/api/breakdown?dataset=${dataset.id}`, { body: { question, by } });
      breakdowns[by] = groups;
      target.replaceChildren(bars(groups.map(({ group, count, outcome }) => ({ label: labels[group] ?? capital(group), count, outcome }))));
    } catch (error) {
      fail(error);
    }
  };
  return el("div", { class: "more" },
    el("div", { class: "heading" }, el("h2", {}, "Break this down"), choices("Break down by", options, null, show)),
    el("p", {}, "Each group is checked like a separate question, so small ones are withheld and later answers may be approximate."), target);
}

export function qualityFacts(overview) {
  const { name, dataset, version, files, rules, leak_scan, seconds, verified, accuracy } = overview;
  return { dataset: name, dataset_sha256: dataset, code_version: version, files, rules, leak_scan, seconds, matches_raw_files: verified, accuracy };
}

// Everything needed to repeat and check a count. It only repeats numbers already shown on the page.
async function cohortReceipt({ question, result, words, dataset, breakdowns }) {
  const sql = await request("/api/explain", { body: question });
  const { outcome, count, message, steps, receipt } = result;
  return {
    document: "Safecount cohort receipt", created_at: new Date().toISOString(), receipt, question_text: words.title(question), question,
    result: { outcome, count, message, steps }, breakdowns, sql, data_quality: qualityFacts(dataset.overview),
  };
}

// The exact SQL, one query per step, in the order the steps are applied.
async function showQuery({ question, words }) {
  const queries = await request("/api/explain", { body: question });
  const { start, criteria } = question;
  const applied = [...(start ? ["start"] : []), ...((start?.min_age ?? start?.max_age) != null ? ["age"] : []), ...criteria.keys()];
  const labels = ["Everyone in the dataset", ...applied.map((step) => words.step(question, step))];
  const dialog = el("dialog", { class: "query", "aria-label": "Query behind this count", on: { close: () => dialog.remove() } },
    el("form", { method: "dialog", class: "heading" }, el("h2", {}, "Query behind this count"), el("button", { class: "small" }, "Close")),
    el("p", { class: "hint" }, "Each step finds a set of patients and keeps only those also in the step before. The privacy check runs on the result."),
    el("ol", {}, ...queries.map(({ sql, parameters }, i) => el("li", {}, el("b", {}, labels[i]), el("code", {}, sql),
      el("small", {}, Object.entries(parameters).map(([name, value]) => `:${name} = ${value}`).join(", "))))));
  document.body.append(dialog);
  dialog.showModal();
}

function actions(context, headline, summary) {
  const { question, result, words, fail } = context;
  const button = (text, click) => el("button", { type: "button", class: "small", on: { click } }, text);
  const copy = button("Copy result", async () => {
    await navigator.clipboard.writeText(`${words.title(question)}: ${headline} (${summary}). Receipt ${result.receipt.id}.`);
    copy.textContent = "Copied";
  });
  return el("div", { class: "actions" }, copy,
    button("Show query", () => showQuery(context).catch(fail)),
    button("Print report", () => print()),
    button("Download question", () => download("question.json", question)),
    button("Download cohort receipt", () => cohortReceipt(context).then((facts) => download(`receipt-${result.receipt.id}.json`, facts), fail)));
}

// How many each condition ruled out, as in a trial flow diagram. Only plain subtraction of two exact counts on the page.
function withExclusions(steps, outcome) {
  return steps.map((step, i) => {
    const before = steps[i - 1]?.count;
    const exact = before != null && step.count != null && outcome === "answered";
    const out = exact ? before - step.count : 0;
    return { ...step, note: out >= 10 ? `${number(out)} excluded` : null };
  });
}

// Wilson score interval, which stays inside 0 to 100% for small and large shares.
function interval(part, whole) {
  const z = 1.959964;
  const share = part / whole;
  const middle = share + z ** 2 / (2 * whole);
  const spread = z * Math.sqrt((share * (1 - share)) / whole + z ** 2 / (4 * whole ** 2));
  return [middle - spread, middle + spread].map((edge) => edge / (1 + z ** 2 / whole));
}

function rate({ question, words }, steps, count, outcome) {
  const whole = steps[0].count;
  if (outcome !== "answered" || !question.start || steps.length < 2 || !whole) return null;
  const percent = (share) => `${(share * 100).toFixed(1)}%`;
  const [low, high] = interval(count, whole);
  return el("p", { class: "rate" }, el("b", {}, percent(count / whole)), ` of the ${number(whole)} who ${question.start.kind === "drug" ? "" : "were "}${words.start(question.start)}`,
    el("br"), `95% CI ${percent(low)} to ${percent(high)}`);
}

// The people still matching, inside the largest group the question started from.
function people(steps, count, outcome, buttons) {
  const total = Math.max(...steps.map((step) => step.count ?? 0), count);
  const unit = unitFor(total);
  const about = unit > 1 || outcome === "rounded" ? "about " : "";
  const caption = `Each figure is ${about}${unit === 1 ? "one patient" : `${number(unit)} patients`}. The red ones match the whole question.`;
  return el("div", { class: "crowd-strip" }, crowd(total, count, COLUMNS.matches ? 30 : 108, unit),
    el("div", { class: "strip-foot" }, el("p", {}, caption), buttons));
}

// A withheld answer offers every condition for removal. The list never hints at which one made the group small.
function escape({ question, words, open }) {
  const without = (change) => { const wider = structuredClone(question); change(wider); return wider; };
  const { start, criteria } = question;
  const options = criteria.map((_, i) => [words.step(question, i), "Leave out", without((wider) => wider.criteria.splice(i, 1))]);
  if (start && (start.min_age ?? start.max_age) != null) {
    options.unshift([words.step(question, "age"), "Any age", without((wider) => { delete wider.start.min_age; delete wider.start.max_age; })]);
  }
  return el("div", {},
    el("p", { class: "empty" }, "The steps are hidden too, because they could reveal the count. ",
      options.length ? "To get a number, change the question:" : "To get a number, choose a broader starting point."),
    el("ul", { class: "escape" }, ...options.map(([label, action, wider]) => el("li", {},
      el("button", { type: "button", "data-action": action, "aria-label": `${action}: ${label}`, on: { click: () => open(wider) } }, label)))));
}

function covered({ dataset }) {
  const { patients } = dataset.overview;
  return el("div", { class: "crowd-strip" }, crowd(patients, 0, COLUMNS.matches ? 30 : 108, unitFor(patients)),
    el("p", {}, `All ${number(patients)} patients in the dataset. The matching group is not shown.`));
}

export function drawAnswer(target, context) {
  const { question, result, words, dataset, previous } = context;
  const { outcome, count, message, receipt } = result;
  const headline = outcome === "refused" ? "Withheld" : about(outcome, count);
  const summary = message ?? `of ${number(dataset.overview.patients)} patients in the dataset`;
  const last = question.criteria.length ? question.criteria.length - 1 : "start";
  const steps = [...result.steps.filter((step) => step.applied !== "everyone"), { applied: last, count, outcome }];
  const buttons = actions(context, headline, summary);
  const path = outcome === "refused"
    ? escape(context)
    : bars(withExclusions(steps, outcome).map((step) => ({ ...step, label: words.step(question, step.applied) })));
  target.replaceChildren(
    el("p", { class: "report-line" }, `Safecount cohort report. Dataset: ${dataset.overview.name}. Printed ${new Date().toLocaleString()}.`),
    el("div", { class: "result" },
      el("div", { class: `total ${outcome}` }, el("h2", {}, "Patients"), el("strong", {}, headline), el("p", {}, summary),
        rate(context, steps, count, outcome),
        previous ? el("p", { class: "previous", title: previous.title }, "Previous answer: ", el("b", {}, previous.headline)) : null,
        el("p", { class: "receipt", title: "Identifies this question, dataset and code version" }, "Receipt ", el("code", {}, receipt.id))),
      el("div", { class: "steps" }, el("h2", {}, "Cohort selection"), path),
      outcome === "refused" ? buttons : null),
    ...(outcome === "refused" ? [covered(context)] : [people(steps, count, outcome, buttons), breakdown(context)]));
  return { title: words.title(question), headline };
}
