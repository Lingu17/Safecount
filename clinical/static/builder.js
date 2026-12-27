import { el } from "./dom.js";

const COMPARE = { ">": "above", ">=": "at least", "<": "below", "<=": "at most", "=": "exactly" };
const WHEN = { any: "at any time", after: "after that first date", before: "before that first date" };
const HAS = { diagnosis: ["with", "without"], drug: ["prescribed", "never prescribed"], lab: ["with", "without"], sex: ["who are", "who are not"] };
const SEXES = [["F", "female"], ["M", "male"]];
const FIRST_CHOICE = { diagnosis: "44054006", lab: "4548-4", drug: "metformin", sex: "F" };

const clean = (name) => name.replace(/ \((disorder|finding|situation|procedure)\)$/, "");

export class Builder {
  constructor(target, concepts) {
    this.target = target;
    this.options = { sex: SEXES };
    this.units = {};
    for (const kind of ["diagnosis", "drug", "lab"]) {
      const found = concepts.filter((concept) => concept.kind === kind);
      const names = found.map((concept) => clean(concept.name));
      this.options[kind] = found.map((concept, i) =>
        [concept.code, names.filter((name) => name === names[i]).length > 1 ? `${names[i]} (${concept.code})` : names[i]]);
      for (const concept of found) this.units[concept.code] = concept.unit;
    }
  }

  load(question) {
    this.question = structuredClone({ start: question.start ?? null, criteria: question.criteria ?? [] });
    this.render();
  }

  add(kind) {
    const name = this.options[kind].some(([code]) => code === FIRST_CHOICE[kind]) ? FIRST_CHOICE[kind] : this.options[kind][0]?.[0];
    if (!name) return;
    this.question.criteria.push(kind === "lab" ? { kind, name, compare: ">", value: 6.5 } : { kind, name });
    this.render();
    this.target.lastElementChild.querySelector("select").focus();
  }

  render() {
    const clauses = this.question.criteria.map((criterion, index) => this.criterion(criterion, index));
    this.target.replaceChildren(this.start(), ...clauses);
  }

  pick(label, options, value, change, className) {
    const known = options.some(([code]) => code === value) ? options : [[value, value], ...options];
    const items = known.map(([code, text]) => el("option", { value: code, selected: code === value }, text));
    return el("select", { "aria-label": label, class: className, on: { change: (event) => change(event.target.value) } }, ...items);
  }

  numberBox(label, value, change, limits) {
    const read = (event) => change(event.target.value === "" ? null : Number(event.target.value));
    return el("input", { type: "number", "aria-label": label, value, ...limits, on: { input: read } });
  }

  start() {
    const start = this.question.start;
    const kinds = [["", "are in the dataset"], ["drug", "started"], ["diagnosis", "were first diagnosed with"]];
    const words = [this.pick("Starting point", kinds, start?.kind ?? "", (kind) => this.changeStart(kind))];
    if (start) {
      const age = { min: 0, max: 90, step: 1, placeholder: "any" };
      words.push(
        this.pick("Starting drug or diagnosis", this.options[start.kind], start.name, (name) => { start.name = name; }, "name"),
        "aged", this.numberBox("Youngest age", start.min_age, (value) => { start.min_age = value; }, age),
        "to", this.numberBox("Oldest age", start.max_age, (value) => { start.max_age = value; }, age), "at the time",
      );
    }
    return el("div", { class: "clause" }, el("div", { class: "words" }, ...words));
  }

  changeStart(kind) {
    this.question.start = kind ? { kind, name: FIRST_CHOICE[kind] } : null;
    if (!kind) for (const criterion of this.question.criteria) delete criterion.when;
    this.render();
  }

  criterion(criterion, index) {
    const { kind } = criterion;
    const words = [
      this.pick("Include or exclude", HAS[kind].map((text, i) => [String(i), text]), criterion.exclude ? "1" : "0",
        (value) => { criterion.exclude = value === "1"; }),
      this.pick(`${kind} name`, this.options[kind], criterion.name,
        (name) => { criterion.name = name; if (kind === "lab") this.render(); }, kind === "sex" ? null : "name"),
    ];
    if (kind === "lab") {
      words.push(this.pick("Comparison", Object.entries(COMPARE), criterion.compare, (value) => { criterion.compare = value; }),
        this.numberBox("Value", criterion.value, (value) => { criterion.value = value; }, { step: "any", required: true }),
        this.units[criterion.name] ?? "");
    }
    if (this.question.start && kind !== "sex") {
      words.push(this.pick("Timing", Object.entries(WHEN), criterion.when ?? "any", (value) => { criterion.when = value; }));
    }
    const remove = el("button", { type: "button", class: "remove", "aria-label": `Remove condition ${index + 1}`,
      on: { click: () => { this.question.criteria.splice(index, 1); this.render(); } } }, "×");
    return el("div", { class: "clause" }, el("div", { class: "words" }, ...words), remove);
  }

  nameOf(kind, code) {
    return this.options[kind].find(([known]) => known === code)?.[1] ?? code;
  }

  describe(question, applied) {
    const { start } = question;
    if (applied === "everyone") return "Everyone in the dataset";
    if (applied === "start") return `${start.kind === "drug" ? "Started" : "First diagnosed with"} ${this.nameOf(start.kind, start.name)}`;
    if (applied === "age") {
      if (start.max_age == null) return `Aged ${start.min_age} or over at the time`;
      return start.min_age == null ? `Aged ${start.max_age} or under at the time` : `Aged ${start.min_age} to ${start.max_age} at the time`;
    }
    const { kind, name, compare, value, when, exclude } = question.criteria[applied];
    const verb = HAS[kind][exclude ? 1 : 0];
    const parts = [verb[0].toUpperCase() + verb.slice(1), this.nameOf(kind, name)];
    if (kind === "lab") parts.push(COMPARE[compare], value, this.units[name] ?? "");
    if (when && when !== "any") parts.push(WHEN[when]);
    return parts.filter((part) => part !== "").join(" ");
  }

  sentence(question) {
    const parts = question.start ? ["start"] : [];
    if (question.start && (question.start.min_age ?? question.start.max_age) != null) parts.push("age");
    return [...parts, ...question.criteria.keys()].map((applied) => this.describe(question, applied)).join(", ");
  }
}
