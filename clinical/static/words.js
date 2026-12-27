// Turns a question into plain English. Every label on the page comes from here.
export const COMPARE = { ">": "above", ">=": "at least", "<": "below", "<=": "at most", "=": "exactly" };
export const KINDS = { diagnosis: "Diagnosis", lab: "Lab result", drug: "Drug", sex: "Sex" };
export const HAS = {
  diagnosis: ["with", "without"], drug: ["prescribed", "never prescribed"], lab: ["with", "without"], sex: ["who are", "who are not"],
};

// The notation and code systems printed on the band and in the lists.
const SYMBOLS = { ">": ">", ">=": "≥", "<": "<", "<=": "≤", "=": "=" };
const SYSTEMS = { diagnosis: "SNOMED", lab: "LOINC" };

// Published cut-offs for common tests: ADA for HbA1c, WHO for body mass index, ACC/AHA for blood pressure.
export const THRESHOLDS = {
  "4548-4": [[5.7, "Prediabetes"], [6.5, "Diabetes"]],
  "39156-5": [[25, "Overweight"], [30, "Obesity"]],
  "8480-6": [[130, "Stage 1 hypertension"], [140, "Stage 2 hypertension"]],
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

  // Drugs are grouped by ingredient, so they have a name and no code.
  code(kind, code) {
    return SYSTEMS[kind] ? `${SYSTEMS[kind]} ${code}` : "";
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
      const drug = start.kind === "drug";
      return [drug ? "Index drug" : "Index diagnosis", this.name(start.kind, start.name), drug ? "first prescription" : this.code(start.kind, start.name)];
    }
    if (key === "age") return ["Age at index", this.age(start).replace(/^(aged|at) /, "")];
    const { kind, name, compare, value, when, exclude } = criteria[key];
    const label = { diagnosis: ["Diagnosis", "Without diagnosis"], drug: ["Prescribed", "Never prescribed"], lab: ["Lab result", "Without lab result"],
      sex: ["Sex", "Sex is not"] }[kind][exclude ? 1 : 0];
    const unit = this.units[name] ?? "";
    const measure = kind === "lab" ? ` ${SYMBOLS[compare]} ${value ?? "…"}${unit === "%" ? "" : " "}${unit}`.trimEnd() : "";
    const timing = start && when && when !== "any" ? `${when} index` : "";
    return [label, this.name(kind, name) + measure, [this.code(kind, name), timing].filter(Boolean).join(", ")];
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
