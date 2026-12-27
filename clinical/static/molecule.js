// A turning model of metformin, the drug in the main question. It is drawn on a plain canvas, with no library.
// Atoms are [element, x, y, z] in angstroms. Bonds are [from, to, order].
const ATOMS = [
  ["N", -1.29, -0.25, -0.48], ["C", -0.11, 0.43, -0.48], ["N", 1.08, -0.25, -0.48], ["C", 2.02, 0.05, 0.40],
  ["N", -0.11, 1.73, -0.48], ["H", -0.99, 2.24, -0.48], ["N", 1.80, 1.05, 1.30], ["H", 2.52, 1.28, 1.97],
  ["H", 0.93, 1.55, 1.30], ["N", 3.19, -0.63, 0.40], ["H", 3.91, -0.39, 1.07], ["H", 3.35, -1.37, -0.27],
  ["C", -2.55, 0.48, -0.48], ["H", -3.31, -0.11, 0.04], ["H", -2.42, 1.43, 0.04], ["H", -2.87, 0.66, -1.50],
  ["C", -1.29, -1.71, -0.48], ["H", -0.40, -2.07, 0.04], ["H", -2.18, -2.07, 0.04], ["H", -1.29, -2.07, -1.50],
];
const BONDS = [
  [0, 1, 1], [1, 2, 1], [2, 3, 2], [1, 4, 2], [4, 5, 1], [3, 6, 1], [6, 7, 1], [6, 8, 1], [3, 9, 1], [9, 10, 1],
  [9, 11, 1], [0, 12, 1], [12, 13, 1], [12, 14, 1], [12, 15, 1], [0, 16, 1], [16, 17, 1], [16, 18, 1], [16, 19, 1],
];
const LOOK = {
  C: { radius: 0.50, light: "#9b8a83", base: "#4a3b36", dark: "#1f1614" },
  N: { radius: 0.50, light: "#ee7d72", base: "#a92522", dark: "#5c100e" },
  H: { radius: 0.31, light: "#ffffff", base: "#f1e6e0", dark: "#c3aea4" },
};
const PAPER = "#f8f6f5";
const CAMERA = 15;
const SPIN = 0.32; // radians a second
const REACH = { across: 4.6, up: 3.9 }; // furthest any atom gets from the centre, in angstroms, at every angle

function sphere(paint) {
  const size = 256;
  const canvas = Object.assign(document.createElement("canvas"), { width: size, height: size });
  const ink = canvas.getContext("2d");
  const half = size / 2;
  const shade = ink.createRadialGradient(half * 0.68, half * 0.6, half * 0.04, half, half, half);
  paint(shade);
  ink.fillStyle = shade;
  ink.beginPath();
  ink.arc(half, half, half - 1, 0, 2 * Math.PI);
  ink.fill();
  return canvas;
}

const ball = ({ light, base, dark }) => sphere((shade) => {
  shade.addColorStop(0, "#ffffff");
  shade.addColorStop(0.16, light);
  shade.addColorStop(0.58, base);
  shade.addColorStop(1, dark);
});

const mist = () => sphere((shade) => shade.addColorStop(0, PAPER));

// A rod starts at the surface of its atom, so it never shows through the ball.
const RODS = BONDS.map(([a, b, order]) => {
  const [from, to] = [ATOMS[a], ATOMS[b]];
  const length = Math.hypot(to[1] - from[1], to[2] - from[2], to[3] - from[3]);
  const along = (share) => [1, 2, 3].map((axis) => from[axis] + (to[axis] - from[axis]) * share);
  return { order, ends: [along((LOOK[from[0]].radius * 0.93) / length), along(1 - (LOOK[to[0]].radius * 0.93) / length)] };
});

// Turn a point, then apply perspective. Larger depth is nearer to the viewer.
function camera(turn, tilt, scale, middle) {
  return ([x, y, z]) => {
    const across = x * Math.cos(turn) + z * Math.sin(turn);
    const away = z * Math.cos(turn) - x * Math.sin(turn);
    const up = y * Math.cos(tilt) - away * Math.sin(tilt);
    const depth = y * Math.sin(tilt) + away * Math.cos(tilt);
    const near = CAMERA / (CAMERA - depth);
    return { depth, near, x: middle.x + across * scale * near, y: middle.y - up * scale * near };
  };
}

const fade = (depth) => Math.max(0, Math.min(0.6, 0.1 - depth * 0.15));

function drawBond(ink, from, to, order, scale) {
  const length = Math.hypot(to.x - from.x, to.y - from.y);
  if (length < 1) return;
  const side = { x: -(to.y - from.y) / length, y: (to.x - from.x) / length };
  const width = scale * (order === 2 ? 0.085 : 0.12) * (from.near + to.near) / 2;
  for (const shift of order === 2 ? [-1.5, 1.5] : [0]) {
    const at = (end, edge) => [end.x + side.x * width * (shift + edge), end.y + side.y * width * (shift + edge)];
    const shade = ink.createLinearGradient(...at(from, -1), ...at(from, 1));
    shade.addColorStop(0, "#a3938b");
    shade.addColorStop(0.4, "#f4ece8");
    shade.addColorStop(1, "#8d7b73");
    ink.beginPath();
    for (const corner of [at(from, -1), at(to, -1), at(to, 1), at(from, 1)]) ink.lineTo(...corner);
    ink.closePath();
    ink.fillStyle = shade;
    ink.fill();
    ink.globalAlpha = fade((from.depth + to.depth) / 2);
    ink.fillStyle = PAPER;
    ink.fill();
    ink.globalAlpha = 1;
  }
}

function drawAtom(ink, element, atom, sprites, scale) {
  const radius = LOOK[element].radius * scale * atom.near;
  const box = [atom.x - radius, atom.y - radius, 2 * radius, 2 * radius];
  ink.drawImage(sprites[element], ...box);
  ink.globalAlpha = fade(atom.depth);
  ink.drawImage(sprites.mist, ...box);
  ink.globalAlpha = 1;
}

function drawModel(ink, sprites, { width, height }, turn, tilt) {
  const scale = Math.min(width / REACH.across, height / REACH.up) / 2;
  const see = camera(turn, tilt, scale, { x: width / 2, y: height / 2 });
  const parts = [
    ...ATOMS.map(([element, ...place]) => {
      const atom = see(place);
      return { depth: atom.depth, draw: () => drawAtom(ink, element, atom, sprites, scale) };
    }),
    ...RODS.map(({ order, ends }) => {
      const [from, to] = ends.map(see);
      return { depth: (from.depth + to.depth) / 2, draw: () => drawBond(ink, from, to, order, scale) };
    }),
  ].sort((one, other) => one.depth - other.depth);
  ink.clearRect(0, 0, width, height);
  for (const part of parts) part.draw();
}

export function showMolecule(canvas) {
  const ink = canvas.getContext("2d");
  if (!ink) return;
  const sprites = { C: ball(LOOK.C), N: ball(LOOK.N), H: ball(LOOK.H), mist: mist() };
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const lean = { x: 0, y: 0, wantedX: 0, wantedY: 0 };
  let size = { width: 0, height: 0 };
  let turn = 0.5;
  let last = 0;
  let frame = 0;
  let visible = false;

  const draw = () => size.width && drawModel(ink, sprites, size, turn + lean.x, 0.32 + lean.y);
  const tick = (now) => {
    // A long gap means the tab was hidden, so the model carries on from where it stopped.
    const passed = Math.min(0.05, (now - last) / 1000);
    last = now;
    turn = (turn + SPIN * passed) % (2 * Math.PI);
    lean.x += (lean.wantedX - lean.x) * passed * 3;
    lean.y += (lean.wantedY - lean.y) * passed * 3;
    draw();
    frame = requestAnimationFrame(tick);
  };
  const run = () => {
    cancelAnimationFrame(frame);
    if (visible && !still.matches) frame = requestAnimationFrame((now) => { last = now; tick(now); });
    else draw();
  };

  new ResizeObserver(([{ contentRect: { width, height } }]) => {
    const sharp = Math.min(devicePixelRatio || 1, 2);
    size = { width, height };
    canvas.width = Math.round(width * sharp);
    canvas.height = Math.round(height * sharp);
    ink.setTransform(sharp, 0, 0, sharp, 0, 0);
    draw();
  }).observe(canvas);
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; run(); }).observe(canvas);
  still.addEventListener("change", run);
  canvas.closest("section").addEventListener("pointermove", (event) => {
    lean.wantedX = (event.clientX / innerWidth - 0.5) * 0.7;
    lean.wantedY = (event.clientY / innerHeight - 0.5) * 0.5;
  });
}
