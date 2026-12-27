// Draws counts as people. One figure is a head and a body, the same shape as in the logo.
const SVG = "http://www.w3.org/2000/svg";
const WIDE = 10;
const TALL = 21;
const MOST_FIGURES = 260;
const UNITS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000];

const figure = (x, y) => `M${x + 2.4} ${y + 3.6}a2.600 2.600 0 1 0 5.200 0a2.600 2.600 0 1 0-5.200 0z`
  + `M${x + 2.8} ${y + 9.8}a2.200 2.200 0 0 1 4.400 0v6.600a2.200 2.200 0 0 1-4.400 0z`;

function path(places, columns, kind) {
  const node = document.createElementNS(SVG, "path");
  node.setAttribute("class", kind);
  node.setAttribute("d", places.map((place) => figure((place % columns) * WIDE, Math.floor(place / columns) * TALL)).join(""));
  return node;
}

// Spread the chosen figures through the crowd in a fixed order. Which figure is which means nothing.
export function shuffled(total) {
  const places = Array.from({ length: total }, (_, i) => i);
  let seed = 7;
  for (let i = total - 1; i > 0; i -= 1) {
    seed = (seed * 48271) % 2147483647;
    const other = seed % (i + 1);
    [places[i], places[other]] = [places[other], places[i]];
  }
  return places;
}

export const unitFor = (total) => UNITS.find((unit) => total / unit <= MOST_FIGURES) ?? UNITS.at(-1);

export function crowd(total, chosen, columns, unit = 1) {
  const figures = Math.max(1, Math.round(total / unit));
  const strong = Math.min(figures, Math.round(chosen / unit));
  const places = shuffled(figures);
  const picture = document.createElementNS(SVG, "svg");
  picture.setAttribute("viewBox", `0 0 ${columns * WIDE} ${Math.ceil(figures / columns) * TALL}`);
  picture.setAttribute("class", "crowd");
  picture.setAttribute("aria-hidden", "true");
  picture.append(path(places.slice(strong), columns, "others"), path(places.slice(0, strong), columns, "chosen-people"));
  return picture;
}
