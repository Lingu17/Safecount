// Questions the researcher keeps. They stay in this browser and hold no counts.
import { el } from "./dom.js";

const KEY = "safecount.questions";
const EXAMPLES = [
  { start: { kind: "diagnosis", name: "59621000", max_age: 40 }, criteria: [{ kind: "drug", name: "lisinopril", when: "after" }] },
  { start: { kind: "diagnosis", name: "230690007" }, criteria: [{ kind: "drug", name: "clopidogrel", when: "after" }, { kind: "sex", name: "F" }] },
];

function read() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(saved) ? saved.filter((question) => Array.isArray(question?.criteria)) : [];
  } catch {
    return [];
  }
}

export class Library {
  constructor(target, words, research, open) {
    Object.assign(this, { target, words, open, builtIn: [research, ...EXAMPLES] });
    this.saved = read();
    this.render();
  }

  store(saved) {
    this.saved = saved;
    localStorage.setItem(KEY, JSON.stringify(saved));
    this.render();
  }

  save(question) {
    const same = JSON.stringify(question);
    if (![...this.builtIn, ...this.saved].some((known) => JSON.stringify(known) === same)) this.store([structuredClone(question), ...this.saved]);
  }

  render() {
    const item = (question, index) => {
      const title = this.words.title(question);
      const drop = index == null ? null : el("button", { type: "button", class: "drop", "aria-label": `Delete saved question: ${title}`,
        on: { click: () => this.store(this.saved.filter((_, i) => i !== index)) } }, "×");
      return el("li", {}, el("button", { type: "button", class: "open", title, on: { click: () => this.open(question) } }, el("span", {}, title)), drop);
    };
    const [research, ...examples] = this.builtIn;
    const useful = [research, ...examples.filter((question) => this.words.knows(question))];
    this.target.replaceChildren(...this.saved.map(item), ...useful.map((question) => item(question)));
  }
}
