// Turns a question into plain English. Every label on the page comes from here.
export const COMPARE = { ">": "above", ">=": "at least", "<": "below", "<=": "at most", "=": "exactly" };
export const KINDS = { diagnosis: "Diagnosis", lab: "Lab result", drug: "Drug", sex: "Sex" };
export const HAS = {
  diagnosis: ["with", "without"], drug: ["prescribed", "never prescribed"], lab: ["with", "without"], sex: ["who are", "who are not"],
};

const plain = (name) => name.replace(/ \((disorder|finding|situation|procedure)\)$/, "");

export class Words {
  constructor(concepts) {
    this.options = { sex: [["F", "female"], ["M", "male"]] };
    this.units = {};
    for (const kind of ["diagnosis", "drug", "lab"]) {
      const found = concepts.filter((concept) => concept.kind === kind);
      const names = found.map((concept) => plain(concept.name));
      const shared = new Set(names.filter((name, i) => names.indexOf(name) !== i));
      this.options[kind] = found.map(({ code }, i) => [code, shared.has(names[i]) ? `${names[i]} (${code})` : names[i]]);
      this.options[kind].sort((a, b) => a[1].localeCompare(b[1]));
      for (const concept of found) this.units[concept.code] = concept.unit;
    }
  }

  knows({ start, criteria = [] }) {
    return [start, ...criteria].every((part) => !part || this.options[part.kind].some(([code]) => code === part.name));
  }

  name(kind, code) {
    return this.options[kind].find(([known]) => known === code)?.[1] ?? code;
  }

  start(start) {
    if (!start) return "in the dataset";
    return `${start.kind === "drug" ? "started" : "first diagnosed with"} ${this.name(start.kind, start.name)}`;
  }

  age({ min_age: low, max_age: high }) {
    if (low == null && high == null) return "at any age";
    if (high == null) return `aged ${low} or over`;
    return low == null ? `aged ${high} or under` : `aged ${low} to ${high}`;
  }

  timing(when, start) {
    if (!start || !when || when === "any") return "";
    return start.kind === "drug" ? `${when} starting ${this.name("drug", start.name)}` : `${when} that diagnosis`;
  }

  criterion({ kind, name, compare, value, when, exclude }, start) {
    const unit = this.units[name] ?? "";
    const measure = kind === "lab" ? [COMPARE[compare], `${value ?? "…"}${unit === "%" ? "" : " "}${unit}`.trim()] : [];
    return [HAS[kind][exclude ? 1 : 0], this.name(kind, name), ...measure, this.timing(when, start)]
      .filter((part) => part !== "" && part != null).join(" ");
  }

  // The same part as printed on the band: what kind of field it is, its value, and when it applies.
  printed(question, key) {
    const { start, criteria } = question;
    if (key === "start") {
      if (!start) return ["Group", "Everyone"];
      return [start.kind === "drug" ? "Started" : "First diagnosed with", this.name(start.kind, start.name)];
    }
    if (key === "age") return [start.kind === "drug" ? "Age at start" : "Age at diagnosis", this.age(start).replace(/^(aged|at) /, "")];
    const { kind, name, when, exclude } = criteria[key];
    const label = { diagnosis: ["Diagnosis", "Without diagnosis"], drug: ["Prescribed", "Never prescribed"], lab: ["Lab result", "Without lab result"],
      sex: ["Sex", "Sex is not"] }[kind][exclude ? 1 : 0];
    const value = this.criterion({ ...criteria[key], when: null }, start).slice(HAS[kind][exclude ? 1 : 0].length + 1);
    return [label, kind === "sex" ? this.name(kind, name) : value, this.timing(when, start)];
  }

  step(question, applied) {
    const text = applied === "start" ? this.start(question.start)
      : applied === "age" ? this.age(question.start) : this.criterion(question.criteria[applied], question.start);
    return text[0].toUpperCase() + text.slice(1);
  }

  title(question) {
    const { start, criteria = [] } = question;
    const age = start && (start.min_age ?? start.max_age) != null ? [this.age(start)] : [];
    const parts = [...(start ? [this.start(start)] : []), ...age, ...criteria.map((criterion) => this.criterion(criterion, start))];
    const text = parts.join(", ") || "everyone in the dataset";
    return text[0].toUpperCase() + text.slice(1);
  }
}
