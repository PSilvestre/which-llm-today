"use strict";

const byId = id => document.getElementById(id);
const chart = byId("chart");
const slider = byId("day");
const goals = [...document.querySelectorAll("[data-key]")];
const periods = [...document.querySelectorAll("[data-days]")];
const colors = ["#74e4cf", "#ffb879", "#a8b9ff"];
const units = {
  q: "Quality score", c: "USD / task", t: "Minutes / task",
  ct: "USD × minutes", qc: "Adjusted score", qt: "Adjusted score", qct: "Adjusted score"
};
const dateLabel = (iso, year = false) => new Date(iso).toLocaleDateString("en-GB", {
  timeZone: "UTC", day: "numeric", month: "short", year: year ? "numeric" : undefined
});
const dayAge = iso => Math.floor(Date.now() / 86400000) - Math.floor(Date.parse(iso) / 86400000);

let mode = "q";
let period = 7;
let cursor = null;
let left, right;

function element(tag, attrs, text = "") {
  const node = document.createElementNS(chart.namespaceURI, tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  node.textContent = text;
  chart.append(node);
}

function plot(days, rows, index, higher) {
  chart.replaceChildren();
  const {width, height} = chart.getBoundingClientRect();
  const values = rows.flatMap(row => row.line).filter(Number.isFinite);
  if (!values.length) {
    element("text", {x:width / 2, y:height / 2, "text-anchor":"middle"}, "No results in this period");
    return;
  }
  const low = Math.min(...values), high = Math.max(...values);
  const extent = high - low || 1;
  const step = 10 ** Math.floor(Math.log10(extent / 4));
  const tick = [1, 2, 2.5, 5, 10].map(n => n * step).find(n => n >= extent / 4);
  const start = Math.floor(low / tick) * tick;
  const end = Math.ceil(high / tick) * tick + (high === start ? tick : 0);
  const x = i => left + (right - left) * i / (days.length - 1);
  const y = n => 18 + (height - 56) * (higher ? end - n : n - start) / (end - start);
  const line = (x1, y1, x2, y2, stroke, attrs) =>
    element("line", {x1, y1, x2, y2, stroke, ...attrs});

  for (let v = start; v <= end + tick / 2; v += tick) {
    line(left, y(v), right, y(v), "#303335");
    element("text", {x:0, y:y(v) + 4}, String(+v.toFixed(3)));
  }
  // Skip whole days on small screens so adjacent labels never touch.
  const stride = Math.ceil(64 * (days.length - 1) / (right - left));
  const labels = Math.max(2, Math.floor((days.length - 1) / stride) + 1);
  for (let i = 0; i < labels; i++) {
    const k = Math.round(i * (days.length - 1) / (labels - 1));
    element("text", {x:x(k), y:height - 6, "text-anchor":"middle"}, dateLabel(days[k]));
  }
  if (cursor !== null) line(x(index), 6, x(index), height - 26, "#868a8c");
  for (const {line: series, color} of rows) {
    const dots = series.flatMap((v,i) => v == null ? [] : [i]);
    const dash = {"stroke-dasharray":"5 6", "stroke-opacity":.62, "stroke-width":1.5};
    if (dots.length === 1) {
      const level = y(series[dots[0]]);
      line(left, level, right, level, color, dash);
    }
    dots.forEach((i,j) => {
      const prev = dots[j-1];
      if (j) line(x(prev), y(series[prev]), x(i), y(series[i]), color,
        i - prev === 1 ? {"stroke-width":2.5} : dash);
      element("circle", {cx:x(i), cy:y(series[i]), r: i === index ? 5.5 : 4,
        fill:color, stroke:"#111213", "stroke-width":1.5});
    });
  }
}

function render() {
  const data = measurements.views[mode];
  const higher = mode.includes("q");
  const pastDue = higher && (data.stale || dayAge(data.asOf) > 14);
  const days = data.days.slice(-period);
  const latest = days.indexOf(data.asOf);
  const index = cursor ?? latest;
  const selected = days[index] ?? data.asOf;
  slider.max = days.length - 1;
  slider.value = Math.max(0, index);
  slider.setAttribute("aria-valuetext", dateLabel(selected, true));
  const rows = data.models.map((model,i) => ({
    name:model.name, color:colors[i], line:model.line.slice(-period),
    value:cursor === null ? model.value : model.line.at(index - days.length)
  }));

  left = 46;
  right = chart.clientWidth - 25;
  plot(days, rows, index, higher);
  byId("unit").textContent = units[mode];
  byId("direction").textContent = higher ? "Higher is better" : "Lower is better";
  byId("date").dateTime = selected;
  byId("date").textContent = dateLabel(selected, true);
  byId("kind").textContent = cursor === null ? (pastDue ? "Last release" : "Latest results") : "Daily results";
  const sorted = rows.filter(row => row.value != null)
    .sort((a,b) => higher ? b.value - a.value : a.value - b.value);
  const unranked = rows.filter(row => row.value == null);
  byId("ranking").replaceChildren(...[...sorted, ...unranked].map(row => {
    const item = document.createElement("li");
    item.style.setProperty("--series",row.color);
    const name = document.createElement("span");
    name.className = "model";
    name.textContent = row.name;
    const value = document.createElement("span");
    value.className = "value";
    value.textContent = row.value == null ? "—" : (mode === "c" ? "$" : "") + row.value.toFixed(2);
    const note = document.createElement("small");
    const count = row.line.filter(Number.isFinite).length;
    note.textContent = !count ? "No dates in view" : count === 1 ? "One date only" : count + " dates in view";
    item.append(name, value, note);
    return item;
  }));
  let message;
  if (cursor === null && pastDue) message = "No current pick. Arena’s latest release is over 14 days old.";
  else if (!sorted.length) message = "No measurements for this date.";
  else if (cursor !== null && index !== latest) message = "Showing published values for the selected day.";
  else if (data.confidence === "Intervals overlap") {
    message = data.lead + " leads, but the confidence intervals overlap.";
  } else if (data.lead) message = higher ? data.lead + " leads. " + data.confidence + "."
    : data.lead + " leads on these two tasks.";
  else message = "No eligible models in this release.";
  byId("confidence").textContent = message;
  const date = dateLabel(measurements.dates.tasks, true);
  byId("scope").textContent = mode === "q"
    ? "Arena overall at Max effort, adjusted with LiveNerf where available."
    : (higher ? "Quality adjusted using " : "Based on ") +
      "two Blender tasks at High effort (" + date + ").";
}

for (const button of goals) button.onclick = () => {
  const active = button.getAttribute("aria-pressed") === "true";
  if (active && mode.length === 1) return;
  button.setAttribute("aria-pressed", !active);
  mode = goals.filter(b => b.getAttribute("aria-pressed") === "true").map(b => b.dataset.key).join("");
  cursor = null;
  render();
};
for (const button of periods) button.onclick = () => {
  period = Number(button.dataset.days);
  for (const other of periods) other.setAttribute("aria-pressed", other === button);
  cursor = null;
  render();
};
function inspect(value) {
  if (value === cursor) return;
  cursor = value;
  render();
}
function point(event) {
  const position = (event.clientX - slider.getBoundingClientRect().left - left) / (right - left);
  inspect(Math.round(Math.min(1, Math.max(0, position)) * Number(slider.max)));
}
slider.onpointermove = point;
slider.onpointerup = point;
slider.onpointerleave = event => { if (event.pointerType === "mouse") inspect(null); };
slider.oninput = () => inspect(Number(slider.value));
slider.onblur = () => inspect(null);
slider.onkeydown = event => { if (event.key === "Escape") inspect(null); };

if (typeof measurements === "undefined") {
  byId("warning").hidden = false;
  byId("warning").textContent = "The benchmark report could not load. Reload to try again.";
  document.querySelector(".comparison").hidden = true;
  document.querySelector(".controls").hidden = true;
} else {
  for (const [key, date] of Object.entries(measurements.dates)) {
    byId(key).dateTime = date;
    byId(key).textContent = dateLabel(date, true);
  }
  const check = measurements.checked;
  byId("checked").dateTime = check;
  byId("checked").textContent = "Checked " + dateLabel(check) + " · " + check.slice(11,16) + " UTC";
  if (Date.now() - Date.parse(check) > 24 * 3600000) {
    byId("warning").hidden = false;
    byId("warning").textContent = "Feed check overdue. These are the last saved results.";
  }
  render();
  new ResizeObserver(render).observe(chart);
}
