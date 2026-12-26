// The one chart the app draws: weight over time. The server works out the averages; this only places them.
import { dateText, el } from "./format.js";

const SVG = "http://www.w3.org/2000/svg";
const HEIGHT = 200, MARGIN = { top: 10, right: 10, bottom: 24, left: 40 };
const DAY_MS = 86400000;
const SERIES = [["kg", "Reading", "dot"], ["ema_5", "5-day average", "fast"], ["ema_10", "10-day average", "slow"]];

function shape(tag, attributes, className) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (className) node.setAttribute("class", className);
  return node;
}

// Round weights to put the lines at, five at most, with half a kilo of room when the weight hardly moves.
function scale(points) {
  const values = points.flatMap((p) => [p.kg, p.ema_5, p.ema_10]);
  const middle = (Math.min(...values) + Math.max(...values)) / 2;
  const low = Math.min(...values, middle - 0.5), high = Math.max(...values, middle + 0.5);
  const step = [0.5, 1, 2, 5, 10, 20].find((s) => Math.ceil(high / s) - Math.floor(low / s) <= 5) || 50;
  const from = Math.floor(low / step) * step, to = Math.ceil(high / step) * step;
  const ticks = [];
  for (let value = from; value <= to + step / 10; value += step) ticks.push(value);
  return { from, to, ticks };
}

export function weightChart(points) {
  const box = el("div", null, "chart");
  const readout = el("p", null, "chart-readout");
  readout.setAttribute("aria-live", "polite");
  const when = el("strong");
  const values = {};
  readout.append(when);
  for (const [key, label, look] of SERIES) {
    const item = el("span", null, "chart-key");
    values[key] = el("b");
    item.append(el("i", null, look), `${label} `, values[key]);
    readout.append(item);
  }

  const last = points.length - 1;
  const days = points.map((p) => Date.parse(p.date) / DAY_MS);
  const span = days[last] - days[0];
  const svg = shape("svg", { height: HEIGHT, tabindex: 0, role: "img" });
  svg.setAttribute("aria-label", `Weight from ${dateText(points[0].date)} to ${dateText(points[last].date)}: each reading, with its 5-day and 10-day exponential average. The arrow keys step through the readings.`);
  let xs = [], y = null, mark = null, chosen = last;

  function choose(index, showMark = true) {
    chosen = Math.max(0, Math.min(last, index));
    const point = points[chosen];
    when.textContent = dateText(point.date);
    for (const [key] of SERIES) values[key].textContent = `${point[key].toFixed(1)} kg`;
    if (!mark) return;
    mark.replaceChildren();
    if (!showMark) return;
    mark.append(shape("line", { x1: xs[chosen], x2: xs[chosen], y1: MARGIN.top, y2: HEIGHT - MARGIN.bottom }, "crosshair"));
    for (const [key, , look] of SERIES) mark.append(shape("circle", { cx: xs[chosen], cy: y(point[key]), r: 4 }, look));
  }

  function draw(width) {
    const right = width - MARGIN.right, bottom = HEIGHT - MARGIN.bottom, plot = right - MARGIN.left;
    if (plot <= 0) return;
    const { from, to, ticks } = scale(points);
    const x = (day) => MARGIN.left + ((day - days[0]) / span) * plot;
    y = (kg) => bottom - ((kg - from) / (to - from)) * (bottom - MARGIN.top);
    xs = days.map(x);
    svg.setAttribute("width", width);
    svg.setAttribute("viewBox", `0 0 ${width} ${HEIGHT}`);
    svg.replaceChildren();
    const write = (text, at, className) => { const node = shape("text", at, className); node.textContent = text; svg.append(node); };
    for (const tick of ticks) {
      svg.append(shape("line", { x1: MARGIN.left, x2: right, y1: y(tick), y2: y(tick) }, "grid"));
      write(tick.toFixed(1), { x: MARGIN.left - 8, y: y(tick) + 4, "text-anchor": "end" });
    }
    const room = Math.max(1, Math.floor(plot / 80));
    const step = span > 14 ? Math.ceil(span / 7 / room) * 7 : Math.ceil(span / room);
    for (let day = days[last]; day >= days[0]; day -= step) {
      const at = x(day);
      write(dateText(new Date(day * DAY_MS).toISOString(), { day: "numeric", month: "short" }), { x: at, y: HEIGHT - 6, "text-anchor": at > right - 20 ? "end" : at < MARGIN.left + 20 ? "start" : "middle" });
    }
    const radius = Math.max(2.5, Math.min(4, plot / span / 3));
    points.forEach((p, i) => svg.append(shape("circle", { cx: xs[i], cy: y(p.kg), r: radius }, "dot")));
    for (const [key, look] of [["ema_10", "slow"], ["ema_5", "fast"]]) {
      svg.append(shape("polyline", { points: points.map((p, i) => `${xs[i].toFixed(1)},${y(p[key]).toFixed(1)}`).join(" ") }, `line ${look}`));
    }
    mark = shape("g", {});
    svg.append(mark);
    choose(chosen, document.activeElement === svg);
  }

  const nearest = (event) => {
    const at = event.clientX - svg.getBoundingClientRect().left;
    return xs.reduce((best, value, i) => (Math.abs(value - at) < Math.abs(xs[best] - at) ? i : best), 0);
  };
  for (const name of ["pointerdown", "pointermove"]) svg.addEventListener(name, (event) => choose(nearest(event)));
  for (const name of ["pointerleave", "blur"]) svg.addEventListener(name, () => choose(last, false));
  svg.addEventListener("focus", () => choose(chosen));
  svg.addEventListener("keydown", (event) => {
    const to = { ArrowLeft: chosen - 1, ArrowRight: chosen + 1, Home: 0, End: last }[event.key];
    if (to === undefined) return;
    event.preventDefault();
    choose(to);
  });
  choose(last, false);
  box.append(readout, svg);
  let drawn = 0;
  new ResizeObserver(([entry]) => {  // drawn at its real width, so the text keeps its size on a phone
    const width = Math.floor(entry.contentRect.width);
    if (width && width !== drawn) draw(drawn = width);
  }).observe(box);
  return box;
}
