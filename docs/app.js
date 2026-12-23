// Crew Explorer: draws replays precomputed by src/robust_crew/site_export.py.
// Times are Eastern wall-clock minutes from the operating day's midnight.
"use strict";

const $ = (id) => document.getElementById(id);
const picked = (name) => document.querySelector(`input[name="${name}"]:checked`).value;
const num = (n) => n.toLocaleString("en-US");
const plural = (n, word) => `${num(n)} ${word}${n === 1 ? "" : "s"}`;

const BANDS = [["None", "typical"], ["Minor", "moderate"], ["Moderate", "elevated"], ["Severe", "high"]];
const band = (min) => (min <= 0 ? 0 : min <= 15 ? 1 : min <= 60 ? 2 : 3);
const FROM = 4 * 60, TO = 32 * 60; // 04:00 to 08:00 the next morning

let index, day; // day: the loaded day file
let wanted = 0; // latest day request, so a slow earlier one cannot overwrite it
const cache = new Map();

function dateText(iso, options) {
  return new Date(iso + "T00:00:00Z").toLocaleDateString("en-US", { ...options, timeZone: "UTC" });
}

function clock(min) {
  const m = ((min % 1440) + 1440) % 1440;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

function clockCell(min) {
  const days = Math.floor(min / 1440);
  return clock(min) + (days > 0 ? ` <span class="note">+${days}d</span>` : "");
}

// --- Loading ---------------------------------------------------------------

async function getJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
}

function fillDays() {
  $("day").innerHTML = index.days.filter((d) => d.season === picked("season")).map((d) =>
    `<option value="${d.date}">${dateText(d.date, { weekday: "short", month: "short", day: "numeric" })}  ·  ${num(d.delay_h)} h delay</option>`).join("");
}

async function loadDay() {
  const date = $("day").value, request = ++wanted;
  try {
    if (!cache.has(date)) {
      $("status").textContent = "Loading…";
      $("status").hidden = false;
      cache.set(date, await getJSON(`days/${date}.json`));
    }
    if (request !== wanted) return;
    day = cache.get(date);
    render();
    $("status").hidden = true;
    $("results").hidden = false;
    drawChart();
  } catch (error) {
    if (request !== wanted) return;
    console.error(error);
    $("results").hidden = true;
    $("status").hidden = false;
    $("status").textContent = "This day could not be loaded. Check your connection and pick it again.";
  }
}

// --- Numbers and sentences ---------------------------------------------------

const lambda = () => index.lambdas[$("lam").value];
const plan = (name) => day.plans[name === "cheapest" ? "cheapest" : String(lambda())][picked("mode")];

function stat(value, label, base) {
  const d = value - base;
  const change = d === 0 ? '<span class="chg">same as cheapest plan</span>'
    : `<span class="chg ${d < 0 ? "better" : "worse"}">${d < 0 ? "↓" : "↑"} ${num(Math.abs(d))} ${d < 0 ? "fewer" : "more"} than cheapest (${num(base)})</span>`;
  return `<li><strong>${num(value)}</strong>${label}${change}</li>`;
}

function sentences(b, s, repair) {
  const broken = s.broken - b.broken, delay = s.delay - b.delay, crews = s.crews - b.crews;
  const word = (d) => (d < 0 ? "fewer" : "more");
  const bits = [];
  if (broken) bits.push(`${Math.abs(broken)} ${word(broken)} broken connection${Math.abs(broken) === 1 ? "" : "s"}`);
  if (delay) bits.push(`${num(Math.abs(delay))} ${word(delay)} minute${Math.abs(delay) === 1 ? "" : "s"} of crew-caused delay`);
  const cost = crews === 0 ? "The same number of crews" : `${Math.abs(crews)} ${word(crews)} crew${Math.abs(crews) === 1 ? "" : "s"}`;
  return [bits.length ? `${bits.join(" and ")} than the cheapest plan.` : "No change in disruption.",
    cost + (repair ? ", with day-of repair running on both plans." : ", before any day-of repair.")];
}

function render() {
  const repair = picked("mode") === "repair";
  const b = plan("cheapest").m, s = plan("robust").m;
  const season = picked("season") === "winter" ? "Winter" : "Summer";
  $("dateline").textContent = `${season} 2023 test window · ${dateText(day.date, { weekday: "long", month: "long", day: "numeric" })}`;
  $("lam-out").textContent = lambda();
  const stats = [["broken", "broken crew connections"], ["delay", "minutes of crew-caused delay"], ["crews", "crews flying"],
    ["replaced", "crews replaced at the duty limit"], ["duty", "duty-limit overruns in the air"]];
  if (repair) stats.push(["reserves", "reserve crews called"], ["swaps", "crew swaps"]);
  $("stats").innerHTML = stats.map(([key, label]) => stat(s[key], label, b[key])).join("");
  [$("effect").textContent, $("cost").textContent] = sentences(b, s, repair);
  drawTable();
  if (!$("results").hidden) drawChart();
}

// --- Timeline ----------------------------------------------------------------

function drawChart() {
  $("tip").hidden = true;
  let crews = plan(picked("view")).crews;
  if ($("affected").checked) crews = crews.filter((legs) => legs.some((leg) => leg[4] > 0));
  const late = crews.flat().filter((leg) => leg[2] > TO).length;
  $("late").textContent = late ? `${plural(late, "leg")} finished after 08:00 the next morning and ${late === 1 ? "runs" : "run"} off the right edge.` : "";
  if (!crews.length) {
    $("chart").innerHTML = '<p class="note">No crew caused any delay on this day.</p>';
    return;
  }
  const width = Math.max($("chart").clientWidth, 640), pad = 18, row = 14, bottom = crews.length * row + 4;
  const x = (min) => pad + (Math.min(Math.max(min, FROM), TO) - FROM) / (TO - FROM) * (width - 2 * pad);
  const bar = (from, to, y, height, attrs) => (to <= FROM || from >= TO ? ""
    : `<rect x="${x(from).toFixed(1)}" y="${y}" width="${Math.max(x(to) - x(from), 1).toFixed(1)}" height="${height}" ${attrs}/>`);
  let svg = "";
  for (let t = 6 * 60; t <= TO; t += 180) {
    svg += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="0" y2="${bottom}"/><text x="${x(t)}" y="${bottom + 15}" text-anchor="middle">${clock(t)}</text>`;
  }
  let bars = ""; // drawn after every schedule line, so a late leg is never hidden behind one
  crews.forEach((legs, i) => {
    for (const [f, dep, arr, wait, caused] of legs) {
      const flight = day.flights[f], data = `data-leg="${[f, dep, wait, caused]}"`;
      svg += bar(flight[2], flight[3], i * row + 5.5, 3, `class="sched" ${data}`);
      bars += bar(dep, arr, i * row + 2.5, 9, `rx="2" class="leg b${band(caused)}" ${data}`);
    }
  });
  const label = `Timeline of ${plural(crews.length, "crew")}. Flights that waited for a crew are listed in the table below.`;
  $("chart").innerHTML = `<svg width="${width}" height="${bottom + 22}" role="img" aria-label="${label}">${svg}${bars}</svg>`;
}

function showTip(event) {
  document.querySelector(".leg.on")?.classList.remove("on");
  const target = event.target.closest?.("[data-leg]"), tip = $("tip");
  tip.hidden = !target;
  if (!target) return;
  if (target.classList.contains("leg")) target.classList.add("on");
  const [f, dep, wait, caused] = target.dataset.leg.split(",").map(Number);
  const [name, route, sched, , own] = day.flights[f];
  tip.innerHTML = `<strong>${name} · ${route}</strong>Scheduled ${clock(sched)}, replayed ${clock(dep)}<br>Own delay ${num(own)} min<br>Waited for crew ${num(wait)} min<br>Crew-caused, incl. knock-on ${num(caused)} min`;
  const box = tip.getBoundingClientRect();
  tip.style.left = `${Math.max(8, Math.min(event.clientX + 12, innerWidth - box.width - 8))}px`;
  tip.style.top = `${event.clientY + 16 + box.height > innerHeight ? event.clientY - box.height - 12 : event.clientY + 16}px`;
}

// --- Table ---------------------------------------------------------------------

function drawTable() {
  const view = picked("view");
  $("held-note").textContent = `${view === "cheapest" ? "Cheapest" : "Robust"} plan, worst first. Own delay is the flight’s delay before any crew effect.`;
  const held = plan(view).crews.flat().filter((leg) => leg[3] > 0).sort((p, q) => q[3] - p[3]);
  if (!held.length) {
    $("held").innerHTML = '<p class="note">No flight waited for a late crew on this day.</p>';
    return;
  }
  const rows = held.map(([f, dep, , wait, caused]) => {
    const [name, route, sched, , own] = day.flights[f], [label, cls] = BANDS[band(caused)];
    return `<tr><td>${name}</td><td>${route}</td><td class="num">${clockCell(sched)}</td><td class="num">${clockCell(dep)}</td>`
      + `<td class="num">${num(own)}</td><td class="num">${num(wait)}</td><td class="num">${num(caused)}</td><td><span class="badge ${cls}">${label}</span></td></tr>`;
  });
  $("held").innerHTML = `<div class="table-wrap"><table class="rules"><thead><tr><th>Flight</th><th>Route</th><th class="num">Scheduled</th><th class="num">Replayed</th><th class="num">Own delay, min</th><th class="num">Waited for crew, min</th><th class="num">Crew-caused, min</th><th>Band</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

// --- Start -----------------------------------------------------------------------

async function start() {
  try {
    index = await getJSON("days/index.json");
  } catch (error) {
    console.error(error);
    $("status").textContent = "The list of days could not be loaded. Reload the page to try again.";
    return;
  }
  $("lam").max = index.lambdas.length - 1;
  $("lam").value = index.lambdas.indexOf(index.selected);
  $("lam-note").textContent = `λ = ${index.selected} was chosen on calibration days, before any test day was seen. Higher values buy more robustness with more crews.`;
  fillDays();
  await loadDay();

  document.querySelectorAll('input[name="season"]').forEach((el) => el.addEventListener("change", () => { fillDays(); loadDay(); }));
  $("day").addEventListener("change", loadDay);
  document.querySelectorAll('input[name="mode"], input[name="view"], #lam, #affected').forEach((el) =>
    el.addEventListener("input", () => day && render()));
  $("controls").addEventListener("submit", (event) => event.preventDefault());
  $("chart").addEventListener("pointermove", showTip);
  $("chart").addEventListener("pointerdown", showTip);
  $("chart").addEventListener("pointerleave", (event) => { if (event.pointerType === "mouse") showTip(event); });
  addEventListener("scroll", () => { $("tip").hidden = true; }, { passive: true });
  let width = innerWidth;
  addEventListener("resize", () => { if (innerWidth !== width && day) { width = innerWidth; drawChart(); } });
}

start();
