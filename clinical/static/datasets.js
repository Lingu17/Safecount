// The Datasets page: check four files, upload them, follow the build, switch and delete.
import { capital, el, number, pill, request, showFailure, table } from "./dom.js";

const NAMES = ["patients.csv", "conditions.csv", "medications.csv", "observations.csv"];
const STAGES = [
  ["queued", "Queued"], ["ingest", "Ingest, normalize, privatize"], ["index", "Index"],
  ["leak_check", "Leak check"], ["verify", "Verify against raw files"], ["ready", "Ready"],
];
const BUSY = ["uploading", "queued", "processing"];
const POLL_EVERY = 700;

const find = (id) => document.getElementById(id);
const total = (rows) => Object.values(rows).reduce((sum, count) => sum + count, 0);
const size = (bytes) => (bytes < 1e6 ? `${Math.ceil(bytes / 1000)} KB` : `${number(Math.round(bytes / 1e6))} MB`);

function stageList({ status, stages, rows }) {
  const done = Object.fromEntries(stages.map((stage) => [stage.stage, stage]));
  const current = status === "processing" || status === "failed" ? stages.at(-1)?.stage ?? "queued" : status;
  const now = STAGES.findIndex(([stage]) => stage === current);
  return el("ol", {}, ...STAGES.map(([stage, label], i) => {
    const state = i < now || status === "ready" ? "done" : i > now ? "" : status === "failed" ? "stopped" : "now";
    const seconds = done[stage]?.seconds ?? done[stage]?.elapsed;
    const facts = [seconds == null ? null : `${seconds.toFixed(1)} s`, stage === "ingest" && done.ingest ? `${number(total(rows))} rows` : null];
    return el("li", { class: state, "aria-current": state === "now" ? "step" : null }, label, el("small", {}, facts.filter(Boolean).join(", ")));
  }));
}

export class Datasets {
  constructor(open, changed) {
    Object.assign(this, { open, changed, list: [], files: new Map(), problems: {}, followed: new Set(), timer: null });
    const zone = find("drop-zone");
    for (const type of ["dragenter", "dragover"]) zone.addEventListener(type, (event) => { event.preventDefault(); zone.classList.add("over"); });
    for (const type of ["dragleave", "drop"]) zone.addEventListener(type, (event) => { event.preventDefault(); zone.classList.remove("over"); });
    zone.addEventListener("drop", (event) => this.choose(event.dataTransfer.files));
    find("files-input").addEventListener("change", (event) => {
      this.choose([...event.target.files]);
      event.target.value = "";
    });
    find("dataset-name").addEventListener("input", () => this.drawChosen());
    find("upload").addEventListener("submit", (event) => {
      event.preventDefault();
      this.upload();
    });
    this.drawChosen();
  }

  async load(quiet) {
    this.list = await request("/api/datasets", { quiet });
    this.draw();
    this.changed(this.list);
  }

  async refresh(quiet = false) {
    clearTimeout(this.timer);
    await this.load(quiet).catch(showFailure);
    if (this.list.some((dataset) => BUSY.includes(dataset.status))) this.timer = setTimeout(() => this.refresh(true), POLL_EVERY);
  }

  async choose(files) {
    for (const file of files) this.files.set(file.name.toLowerCase(), file);
    const chosen = [...this.files];
    try {
      const lines = await Promise.all(chosen.map(async ([name, file]) => [name, (await file.slice(0, 65536).text()).split(/\r?\n/)[0]]));
      this.headers = Object.fromEntries(lines);
      this.problems = (await request("/api/datasets/check", { body: this.headers })).problems;
    } catch (error) {
      showFailure(error);
      this.files.clear();
    }
    this.drawChosen();
  }

  drawChosen() {
    const extra = [...this.files.keys()].filter((name) => !NAMES.includes(name));
    find("chosen").replaceChildren(...[...NAMES, ...extra].map((name) => {
      const file = this.files.get(name);
      const problem = this.problems[name];
      const drop = () => { this.files.delete(name); delete this.headers[name]; delete this.problems[name]; this.drawChosen(); };
      const state = !file ? pill("needed") : problem ? el("div", { class: "wrong" }, problem, " ",
        el("button", { type: "button", class: "small", "aria-label": `Remove ${name}`, on: { click: drop } }, "Remove")) : pill("columns ok", "good");
      return el("li", {}, el("code", {}, name), el("span", {}, file ? size(file.size) : ""), state);
    }));
    const complete = NAMES.every((name) => this.files.has(name)) && !extra.length && !Object.keys(this.problems).length;
    find("upload").querySelector("[type=submit]").disabled = !complete || !find("dataset-name").value.trim() || this.sending;
  }

  async upload() {
    const note = find("upload-note");
    this.sending = true;
    this.drawChosen();
    let created;
    try {
      created = await request("/api/datasets", { body: { name: find("dataset-name").value, headers: this.headers } });
      this.followed.add(created.id);
      for (const name of NAMES) {
        const file = this.files.get(name);
        note.textContent = `Uploading ${name}, ${size(file.size)}`;
        await request(`/api/datasets/${created.id}/files/${name}`, { method: "PUT", file });
      }
      this.files.clear();
      find("dataset-name").value = "";
    } catch (error) {
      this.problems = error.problems ?? {};
      showFailure(error);
      if (created) await request(`/api/datasets/${created.id}`, { method: "DELETE", quiet: true }).catch((gone) => gone);
    }
    this.sending = false;
    note.textContent = "";
    this.drawChosen();
    await this.refresh(true);
    if (!this.files.size) find("builds").scrollIntoView({ block: "center" });
  }

  draw() {
    // Redrawing replaces the buttons, so keyboard focus is put back on the same one.
    const focused = document.activeElement?.getAttribute("aria-label");
    this.drawLists();
    if (focused && document.activeElement === document.body) {
      [...find("view-datasets").querySelectorAll("button")].find((button) => button.getAttribute("aria-label") === focused)?.focus();
    }
  }

  drawLists() {
    const shown = this.list.filter((dataset) => dataset.status === "failed" || BUSY.includes(dataset.status) || this.followed.has(dataset.id));
    find("builds").replaceChildren(...shown.map((dataset) => this.build(dataset)));
    const ready = this.list.filter((dataset) => dataset.status === "ready");
    table(find("datasets"), [["Name"], ["Patients", "number"], ["Rows read", "number"], ["Main answer"], ["Added", "time"], ["", "end"]],
      ready.map((dataset) => [dataset.name, number(dataset.patients), number(total(dataset.rows)), this.check(dataset),
        dataset.created_at ? new Date(dataset.created_at).toLocaleString() : "Command line", this.buttons(dataset)]),
      "No datasets yet. Add one below.");
  }

  check({ verified }) {
    if (verified == null) return pill("not checked", "held");
    return verified ? pill("matches raw files", "good") : pill("differs from raw files", "held");
  }

  build(dataset) {
    const { name, status, error } = dataset;
    const kinds = { ready: "good", failed: "bad" };
    return el("div", { class: "card build" },
      el("div", { class: "heading" }, el("div", {}, el("b", {}, name), " ", pill(capital(status), kinds[status] ?? "busy")), this.buttons(dataset)),
      stageList(dataset), error ? el("p", {}, error) : null);
  }

  buttons(dataset) {
    const use = el("button", { type: "button", class: "small", "aria-label": `Open ${dataset.name}`, on: { click: () => this.open(dataset.id) } }, "Open");
    const words = { ready: "Delete", failed: "Dismiss" }[dataset.status] ?? "Cancel";
    const armed = this.armed === dataset.id;
    const remove = el("button", { type: "button", class: "small danger", "aria-label": `${armed ? "Confirm delete" : words} ${dataset.name}`,
      on: { click: () => this.remove(dataset) } }, armed ? "Confirm delete" : words);
    return el("div", { class: "end" }, dataset.status === "ready" ? use : null, dataset.removable ? remove : null);
  }

  // A finished dataset cannot be rebuilt once it is gone, so deleting it takes a second click.
  async remove(dataset) {
    if (dataset.status === "ready" && this.armed !== dataset.id) {
      this.armed = dataset.id;
      this.draw();
      return;
    }
    this.armed = null;
    try {
      await request(`/api/datasets/${dataset.id}`, { method: "DELETE" });
    } catch (error) {
      showFailure(error);
    }
    await this.refresh(true);
  }
}
