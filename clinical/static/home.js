import { showMolecule } from "./molecule.js";
import { crowd } from "./people.js";

const STARTED = 215;
const find = (id) => document.getElementById(id);
const narrow = matchMedia("(max-width: 900px)");
let chosen = "66";

function draw() {
  const hidden = chosen === "";
  // While covered, the crowd behind is drawn with nobody marked, so the picture gives nothing away.
  find("crowd").replaceChildren(crowd(STARTED, Number(chosen), narrow.matches ? 24 : 72));
  find("cover").classList.toggle("on", hidden);
  find("cover").setAttribute("aria-hidden", String(!hidden));
  find("readout").textContent = hidden ? "Withheld" : chosen;
  const all = Number(chosen) === STARTED;
  find("readout-note").textContent = hidden ? "The count is too small to share safely."
    : all ? "patients. Each figure is one of them." : `of ${STARTED} patients. Each figure is one of them.`;
}

const buttons = [...document.querySelectorAll(".controls button")];
for (const button of buttons) {
  button.addEventListener("click", () => {
    chosen = button.dataset.chosen;
    for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
    draw();
  });
}
narrow.addEventListener("change", draw);
for (const bar of document.querySelectorAll(".bar")) bar.style.width = `${bar.dataset.share}%`;
find("nine").append(crowd(9, 9, 12));
find("twelve").append(crowd(12, 12, 12));
draw();
showMolecule(find("molecule"));
