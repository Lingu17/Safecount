// Draws one answer: the count, the path that led to it, and safe breakdowns.
import { capital, download, el, number, pill, request } from "./dom.js";
import { choices } from "./editor.js";
import { crowd, unitFor } from "./people.js";

const COLUMNS = matchMedia("(max-width: 760px)");

const about = (outcome, count) => (outcome === "rounded" ? `≈ ${number(count)}` : number(count));

function bars(rows) {
  const widest = Math.max(1, ...rows.map((row) => row.count ?? 0));
  return el("ol", { class: "bars" }, ...rows.map(({ label, count, outcome }) => {
    const fill = el("i");
    fill.style.width = `${((count ?? 0) / widest) * 100}%`;
    const value = count == null ? pill("withheld", "held") : el("b", {}, about(outcome, count));
    return el("li", {}, el("div", {}, el("span", {}, label), value), el("div", { class: "track", "aria-hidden": "true" }, fill));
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
    el("p", {}, "Each group is checked like a separate question, so small ones are withheld and later answers may be rounded."), target);
}

export function qualityFacts(overview) {
  const { name, dataset, version, files, rules, leak_scan, seconds, verified } = overview;
  return { dataset: name, dataset_sha256: dataset, code_version: version, files, rules, leak_scan, seconds, matches_raw_files: verified };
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

function actions(context, headline, summary) {
  const { question, result, words, fail } = context;
  const button = (text, click) => el("button", { type: "button", class: "small", on: { click } }, text);
  const copy = button("Copy result", async () => {
    await navigator.clipboard.writeText(`${words.title(question)}: ${headline} (${summary}). Receipt ${result.receipt.id}.`);
    copy.textContent = "Copied";
  });
  return el("div", { class: "actions" }, copy,
    button("Download question", () => download("question.json", question)),
    button("Download cohort receipt", () => cohortReceipt(context).then((facts) => download(`receipt-${result.receipt.id}.json`, facts), fail)));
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

export function drawAnswer(target, context) {
  const { question, result, words, dataset } = context;
  const { outcome, count, message, receipt } = result;
  const headline = outcome === "refused" ? "Withheld" : about(outcome, count);
  const summary = message ?? `of ${number(dataset.overview.patients)} patients in the dataset`;
  const last = question.criteria.length ? question.criteria.length - 1 : "start";
  const steps = [...result.steps.filter((step) => step.applied !== "everyone"), { applied: last, count, outcome }];
  const buttons = actions(context, headline, summary);
  const path = outcome === "refused"
    ? el("p", { class: "empty" }, "The steps are hidden too, because they could reveal the count. Try a wider value or remove a condition.")
    : bars(steps.map((step) => ({ ...step, label: words.step(question, step.applied) })));
  target.replaceChildren(
    el("div", { class: "result" },
      el("div", { class: `total ${outcome}` }, el("h2", {}, "Patients"), el("strong", {}, headline), el("p", {}, summary),
        el("code", { class: "chip", title: "Identifies this question, dataset and code version" }, receipt.id)),
      el("div", { class: "steps" }, el("h2", {}, "How the count was reached"), path),
      outcome === "refused" ? buttons : null),
    ...(outcome === "refused" ? [] : [people(steps, count, outcome, buttons), breakdown(context)]));
}
