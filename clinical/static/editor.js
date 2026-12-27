// The question as a patient wristband. Each printed field opens a small editor below it.
// The whole sentence stays in the page as hidden text, so screen readers hear a question and not a form.
import { el, tool } from "./dom.js";
import { COMPARE, HAS, KINDS, THRESHOLDS } from "./words.js";

const INSTRUMENTS = { diagnosis: "stethoscope", lab: "vials", drug: "capsule", sex: "person" };
const FIRST = { diagnosis: "44054006", lab: "4548-4", drug: "metformin", sex: "F" };

export function choices(label, options, current, change) {
  const buttons = options.map(([value, text]) => el("button", {
    type: "button", "aria-pressed": String(value === current),
    on: { click: (event) => {
      for (const button of buttons) button.setAttribute("aria-pressed", String(button === event.currentTarget));
      change(value);
    } },
  }, text));
  return el("div", { class: "choices", role: "group", "aria-label": label }, ...buttons);
}

function searchList(label, options, current, choose, caption = () => "") {
  let active = -1;
  let shown = [];
  const list = el("ul", { class: "options", role: "listbox", id: "options", "aria-label": label });
  const input = el("input", {
    type: "search", placeholder: `Search ${options.length} options`, autocomplete: "off", role: "combobox", "aria-label": label,
    "aria-expanded": "true", "aria-controls": "options", on: { input: () => draw(), keydown: (event) => move(event) },
  });
  const pick = (code) => { current = code; choose(code); draw(); };
  const mark = (index) => {
    active = index;
    [...list.children].forEach((item, i) => item.classList.toggle("active", i === index));
    list.children[index]?.scrollIntoView({ block: "nearest" });
    if (shown[index]) input.setAttribute("aria-activedescendant", `option-${index}`);
    else input.removeAttribute("aria-activedescendant");
  };
  const draw = () => {
    const words = input.value.toLowerCase().split(/\s+/);
    shown = options.filter(([code, name]) => words.every((word) => `${name} ${code}`.toLowerCase().includes(word)));
    list.replaceChildren(...shown.map(([code, name], i) => el("li", {
      role: "option", id: `option-${i}`, "aria-selected": String(code === current), on: { click: () => pick(code) },
    }, el("span", {}, name), caption(code) ? el("small", {}, caption(code)) : null)));
    if (!shown.length) list.append(el("li", { class: "none" }, "Nothing matches. Names held by fewer than 10 patients are not listed."));
    mark(shown.findIndex(([code]) => code === current));
  };
  const move = (event) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && shown.length) mark((active + step + shown.length) % shown.length);
    else if (event.key === "Enter" && shown.length) pick(shown[Math.max(active, 0)][0]);
    else return;
    event.preventDefault();
  };
  draw();
  return el("div", {}, input, list);
}

function numberField(label, value, change, limits = {}) {
  const read = (event) => change(event.target.value === "" ? null : Number(event.target.value));
  return el("label", {}, label, el("input", { type: "number", value, ...limits, on: { input: read } }));
}

export class Editor {
  constructor(sentence, popup, words, changed) {
    Object.assign(this, { sentence, popup, words, changed });
    popup.addEventListener("toggle", (event) => {
      if (event.newState === "open") return;
      const [part] = this.sentence.querySelectorAll(".part.open");
      part?.classList.remove("open");
      if (document.activeElement === document.body) part?.focus();
    });
  }

  // The usual first choice, or the first one this dataset has.
  first(kind) {
    const known = this.words.options[kind];
    return known.some(([code]) => code === FIRST[kind]) ? FIRST[kind] : known[0]?.[0];
  }

  load(question) {
    this.question = structuredClone({ start: question.start ?? null, criteria: question.criteria ?? [] });
    this.popup.hidePopover();
    this.render();
  }

  update() {
    this.render();
    this.changed();
  }

  render() {
    const { start, criteria } = this.question;
    const parts = [["start", this.words.start(start), () => this.editStart()]];
    if (start) parts.push(["age", this.words.age(start), () => this.editAge()]);
    criteria.forEach((criterion, i) => parts.push([i, this.words.criterion(criterion, start), () => this.editCriterion(i)]));
    const firstComma = start ? 1 : 0;
    const pieces = parts.flatMap((part, i) => {
      const last = i === parts.length - 1;
      const mark = last ? "?" : i >= firstComma ? "," : "";
      const joined = i > firstComma && last && criteria.length > 1;
      return [joined ? el("span", { class: "sr" }, "and ") : "", this.part(...part, mark), " "];
    });
    this.sentence.replaceChildren(el("span", { class: "clasp" }, "How many patients "),
      start?.kind === "drug" ? "" : el("span", { class: "sr" }, "were "), ...pieces,
      this.part("add", "add a condition", () => this.chooseKind(), "", "part add"));
  }

  // The comma or question mark sits inside the button, so it can never wrap onto the next line alone.
  part(key, text, edit, mark, style = "part") {
    const open = this.popup.matches(":popover-open") && this.key === key;
    return el("button", { type: "button", class: open ? `${style} open` : style, "data-part": key, "aria-haspopup": "dialog",
      on: { click: (event) => { this.key = key; this.show(event.currentTarget, edit()); } } },
      el("span", { class: "sr" }, text), el("span", { class: "sr", "aria-hidden": "true" }, mark), this.print(key));
  }

  print(key) {
    const [label, value, note] = key === "add" ? ["", "Add a condition"] : this.words.printed(this.question, key);
    return el("span", { class: "print", "aria-hidden": "true" },
      label ? el("small", {}, label) : null, el("b", {}, value), note ? el("small", {}, note) : null);
  }

  show(part, fields) {
    this.popup.replaceChildren(...fields);
    const line = part.getClientRects()[0];
    this.popup.showPopover();
    const right = document.documentElement.clientWidth - this.popup.offsetWidth - 12;
    this.popup.style.left = `${Math.max(12, Math.min(line.left, right))}px`;
    this.popup.style.top = `${line.bottom + scrollY + 8}px`;
    part.classList.add("open");
    this.focus();
    this.popup.scrollIntoView({ block: "nearest" });
  }

  refresh(fields) {
    this.popup.replaceChildren(...fields);
    this.focus();
  }

  focus() {
    const list = this.popup.querySelector(".options");
    const chosen = list?.querySelector("[aria-selected=true]");
    if (chosen) list.scrollTop = chosen.offsetTop - list.offsetTop;
    this.popup.querySelector("input, button").focus({ preventScroll: true });
  }

  done(remove) {
    const close = el("button", { type: "button", on: { click: () => this.popup.hidePopover() } }, "Done");
    return el("div", { class: "foot" }, close, remove);
  }

  editStart() {
    const { start } = this.question;
    const kinds = [["drug", "Started a drug"], ["diagnosis", "Diagnosed"], ["", "Anyone"]].filter(([kind]) => !kind || this.first(kind));
    const fields = [choices("Starting point", kinds, start?.kind ?? "", (kind) => {
      this.question.start = kind ? { kind, name: this.first(kind), min_age: start?.min_age, max_age: start?.max_age } : null;
      if (!kind) for (const criterion of this.question.criteria) delete criterion.when;
      this.update();
      this.refresh(this.editStart());
    })];
    if (start) fields.push(searchList("Drug or diagnosis", this.words.options[start.kind], start.name, (name) => { start.name = name; this.update(); }, (code) => this.words.code(start.kind, code)));
    return [...fields, this.done()];
  }

  editAge() {
    const { start } = this.question;
    const limits = { min: 0, max: 90, step: 1, placeholder: "any" };
    return [el("div", { class: "pair" },
      numberField("Youngest", start.min_age, (value) => { start.min_age = value; this.update(); }, limits),
      numberField("Oldest", start.max_age, (value) => { start.max_age = value; this.update(); }, limits)), this.done()];
  }

  chooseKind() {
    return Object.entries(KINDS).filter(([kind]) => this.first(kind)).map(([kind, text]) => el("button", { type: "button", class: "kind", on: { click: () => this.add(kind) } },
      tool(INSTRUMENTS[kind], 24), text));
  }

  add(kind) {
    const name = this.first(kind);
    this.question.criteria.push(kind === "lab" ? { kind, name, compare: ">", value: 6.5 } : { kind, name });
    this.popup.hidePopover();
    this.update();
    this.sentence.querySelector(`[data-part="${this.question.criteria.length - 1}"]`).click();
  }

  // Known cut-offs fill in "at least" and the value together.
  thresholds(index) {
    const criterion = this.question.criteria[index];
    const known = THRESHOLDS[criterion.name];
    if (!known) return null;
    const current = criterion.compare === ">=" ? criterion.value : null;
    return el("div", { class: "threshold" }, el("p", {}, "Clinical cut-offs"),
      choices("Clinical cut-offs", known.map(([value, text]) => [value, `${text} ≥ ${value}`]), current, (value) => {
        Object.assign(criterion, { compare: ">=", value });
        this.update();
        this.refresh(this.editCriterion(index));
      }));
  }

  // A different test has different cut-offs, so the whole editor is drawn again.
  rename(index, name) {
    const criterion = this.question.criteria[index];
    if (criterion.name === name) return;
    criterion.name = name;
    this.update();
    if (criterion.kind === "lab") this.refresh(this.editCriterion(index));
  }

  editCriterion(index) {
    const criterion = this.question.criteria[index];
    const { kind } = criterion;
    const set = (key) => (value) => { criterion[key] = value; this.update(); };
    const fields = [
      choices("Include or exclude", HAS[kind].map((text, i) => [i === 1, text]), Boolean(criterion.exclude), set("exclude")),
      kind === "sex" ? choices("Sex", this.words.options.sex, criterion.name, set("name"))
        : searchList(KINDS[kind], this.words.options[kind], criterion.name, (name) => this.rename(index, name), (code) => this.words.code(kind, code)),
    ];
    if (kind === "lab") {
      const cutoffs = this.thresholds(index);
      if (cutoffs) fields.push(cutoffs);
      fields.push(choices("Comparison", Object.entries(COMPARE), criterion.compare, set("compare")),
        numberField("Value", criterion.value, set("value"), { step: "any" }));
    }
    if (this.question.start && kind !== "sex") {
      fields.push(choices("Timing", [["any", "At any time"], ["before", "Before"], ["after", "After"]], criterion.when ?? "any", set("when")));
    }
    const remove = el("button", { type: "button", class: "danger", on: { click: () => {
      this.question.criteria.splice(index, 1);
      this.popup.hidePopover();
      this.update();
    } } }, "Remove condition");
    return [...fields, this.done(remove)];
  }
}
