// Stock Signal: draws the calls and scorecards from data/*.json (written daily by update.py).
"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x, d = 0) => (x == null ? "–" : (x * 100).toFixed(d) + "%");
const signed = (x, d = 1) => (x == null ? "–" : (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(d) + "%");
const money = (x) => "$" + Number(x).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const niceDate = (s, opts = { month: "short", day: "numeric", year: "numeric" }) =>
  new Date(s + "T12:00:00Z").toLocaleDateString("en-US", { ...opts, timeZone: "UTC" });

const METHODS = [
  ["lstm", "LSTM (this site)"],
  ["always_up", "Always up"],
  ["momentum", "Momentum"],
  ["sma", "20-day average"],
  ["ema", "Tutorial EMA"],
];
const LEAN_TEXT = {
  upbeat: "Upbeat",
  cautious: "Cautious",
  usual: "Usual",
};

let summary = null;
const details = {};

async function getJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(path + ": " + r.status);
  return r.json();
}

function spark(values, w = 200, h = 36) {
  const lo = Math.min(...values), hi = Math.max(...values);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, h - 2 - ((v - lo) / (hi - lo || 1)) * (h - 4)]);
  const up = values[values.length - 1] >= values[0];
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">
    <polyline fill="none" stroke="${up ? "var(--up)" : "var(--down)"}" stroke-width="2" vector-effect="non-scaling-stroke"
      points="${pts.map((p) => p.map((n) => n.toFixed(1)).join(",")).join(" ")}"/></svg>`;
}

function chanceBar(p, usual) {
  return `<div class="bar" title="Chance of up: ${pct(p)}. Usual: ${pct(usual)}"><i style="width:${(p * 100).toFixed(1)}%"></i><b style="left:calc(${(usual * 100).toFixed(1)}% - 1px)"></b></div>`;
}

function renderCards() {
  $("cards").innerHTML = summary.cards.map((c) => {
    const dir = c.p_up > 0.5 ? "up" : "down";
    return `<button class="card" data-t="${esc(c.ticker)}" aria-pressed="false">
      <div class="row1"><span class="tk">${esc(c.ticker)}</span><span class="px">${money(c.close)} <span class="${c.day_change >= 0 ? "up" : "down"}">${signed(c.day_change * 100)}</span></span></div>
      <div class="nm">${esc(c.name)} · ${esc(c.sector)}</div>
      ${spark(c.spark)}
      <div class="callrow"><b class="${dir}">${dir === "up" ? "▲ Up" : "▼ Down"} ${pct(dir === "up" ? c.p_up : 1 - c.p_up)}</b><span class="chip ${c.lean}" title="Compared with how often ${esc(c.ticker)} usually rises in a week (${pct(c.usual_up)})">${LEAN_TEXT[c.lean]}</span></div>
      ${chanceBar(c.p_up, c.usual_up)}
      <div class="foot2">Right ${pct(c.test_acc)} in test · always-up ${pct(c.always_up_acc)}${c.live_n ? ` · live ${c.live_right}/${c.live_n}` : ""}</div>
    </button>`;
  }).join("");
  $("cards").querySelectorAll(".card").forEach((b) => b.addEventListener("click", () => select(b.dataset.t, true)));
}

function scoreTable(m, opts = {}) {
  const base = m.always_up.acc;
  const rows = METHODS.map(([k, label]) => {
    const r = m[k];
    if (!r || r.acc == null) return "";
    return `<tr><td>${label}</td><td class="num"><b>${pct(r.acc, 1)}</b></td>
      <td style="width:60%"><div class="hbar"><i class="${k === "lstm" ? "me" : ""}" style="width:${(r.acc * 100).toFixed(1)}%"></i><s style="left:${(base * 100).toFixed(1)}%" title="Always up"></s></div></td></tr>`;
  }).join("");
  const conf = m.lstm_confident && m.lstm_confident.n
    ? `<tr><td>LSTM, only its surest calls <span class="small">(${pct(m.confident_share ?? (m.lstm_confident.n / m.lstm.n))} of weeks)</span></td><td class="num">${pct(m.lstm_confident.acc, 1)}</td><td><div class="hbar"><i class="me" style="opacity:.6;width:${(m.lstm_confident.acc * 100).toFixed(1)}%"></i><s style="left:${(base * 100).toFixed(1)}%"></s></div></td></tr>`
    : "";
  return `<div class="tablewrap"><table><thead><tr><th>Method</th><th>Right</th><th>${opts.caption || "Hit rate (line = always up)"}</th></tr></thead><tbody>${rows}${conf}</tbody></table></div>`;
}

function verdictText(m, who) {
  const diff = m.lstm.acc - m.always_up.acc;
  const margin = m.margin;
  let v;
  if (Math.abs(diff) <= margin) v = `That gap is inside the margin of error (±${pct(margin, 1)}), so the LSTM shows <b>no real edge</b> over always guessing "up".`;
  else if (diff > 0) v = `That is better than always guessing "up" by more than the margin of error (±${pct(margin, 1)}).`;
  else v = `That is worse than always guessing "up", by more than the margin of error (±${pct(margin, 1)}).`;
  return `${who} the LSTM was right <b>${pct(m.lstm.acc, 1)}</b> of the time. Saying "up" every week was right <b>${pct(m.always_up.acc, 1)}</b>. ${v}`;
}

function thirdsText(t, subject) {
  if (!t || t.top == null) return "";
  const better = t.top > t.bottom;
  return `In the weeks the model was most upbeat (top third), ${subject} moved <b>${signed(t.top, 2)}</b> on average; in its most cautious third, <b>${signed(t.bottom, 2)}</b>. ` +
    (better ? "So its mood did line up a little with what happened next." : "So its mood did not line up with what happened next.");
}

function renderOverall() {
  const o = summary.overall;
  $("verdict").innerHTML = verdictText(o, `Across all ${summary.cards.length} stocks, over ${niceDate(summary.splits.test[0])} to ${niceDate(summary.splits.test[1])},`);
  $("overall").innerHTML = scoreTable(o);
  const live = summary.live;
  $("overallNote").innerHTML = thirdsText(o.thirds, "stocks") +
    (live.n ? ` <br>Live record since ${niceDate(live.since)}: <b>${live.right} of ${live.n}</b> calls right (${pct(live.right / live.n)}).`
      : ` <br>Live record: calls are saved every weekday since ${live.since ? niceDate(live.since) : "launch"} and scored a week later; the first results appear after 5 trading days.`);

  const pe = summary.cards.map((c) => `<tr><td><b>${esc(c.ticker)}</b></td><td class="num">${c.price_error.yesterday.toFixed(2)}%</td><td class="num">${c.price_error.sma.toFixed(2)}%</td><td class="num">${c.price_error.ema.toFixed(2)}%</td></tr>`).join("");
  $("priceTable").innerHTML = `<div class="tablewrap"><table><thead><tr><th>Stock</th><th>Repeat today's price</th><th>20-day average</th><th>Tutorial EMA</th></tr></thead><tbody>${pe}</tbody></table></div>`;

  $("featList").textContent = summary.features.map((f) => f.help).join(", ");
  document.querySelectorAll(".v-window").forEach((e) => (e.textContent = summary.window));
  document.querySelectorAll(".v-h").forEach((e) => (e.textContent = summary.horizon));
  document.querySelectorAll(".v-ens").forEach((e) => (e.textContent = summary.ensemble));
  const s = summary.splits;
  $("splitText").textContent = `learning ${niceDate(s.train[0], { year: "numeric" })} to ${niceDate(s.train[1])}, stopping point ${niceDate(s.val[0])} to ${niceDate(s.val[1])}, final test ${niceDate(s.test[0])} to ${niceDate(s.test[1])}`;
}

function chartSVG(d) {
  const W = 800, H = 300, L = 54, R = 10, T = 10, B = 52, strip = 12;
  const n = d.chart.dates.length;
  const vals = d.chart.close.concat(d.chart.ema20);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo) * 0.06 || 1;
  lo -= pad; hi += pad;
  const x = (i) => L + (i / (n - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const line = (arr) => arr.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");

  let grid = "";
  for (let k = 0; k <= 4; k++) {
    const v = lo + ((hi - lo) * k) / 4;
    grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)" stroke-width="1"/>
      <text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${v >= 100 ? v.toFixed(0) : v.toFixed(2)}</text>`;
  }
  let lastMonth = "";
  d.chart.dates.forEach((ds, i) => {
    const m = ds.slice(0, 7);
    if (m !== lastMonth && i > 3 && i < n - 8) {
      grid += `<text x="${x(i)}" y="${H - 6}" text-anchor="middle" font-size="11" fill="var(--muted)">${niceDate(ds, { month: "short" })}</text>`;
    }
    lastMonth = m;
  });

  const calls = new Map(d.past_calls.map(([ds, p, up]) => [ds, [p, up]]));
  const sy = H - B + 12;
  const bw = (W - L - R) / n;
  let ticks = "";
  d.chart.dates.forEach((ds, i) => {
    const c = calls.get(ds);
    let color = "#5b5490";
    if (c) color = (c[0] > 0.5) === !!c[1] ? "var(--up)" : "var(--down)";
    ticks += `<rect x="${(x(i) - bw / 2).toFixed(1)}" y="${sy}" width="${Math.max(bw - 0.4, 0.8).toFixed(1)}" height="${strip}" fill="${color}"/>`;
  });

  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(d.ticker)} price over the last year with the model's weekly calls">
    ${grid}
    <polyline fill="none" stroke="var(--accent)" stroke-width="1.6" points="${line(d.chart.ema20)}"/>
    <polyline fill="none" stroke="var(--ink)" stroke-width="2" points="${line(d.chart.close)}"/>
    ${ticks}
    <text x="${L}" y="${sy - 4}" font-size="11" fill="var(--muted)">Each day's up/down call for the following week</text>
    <line id="hoverLine" x1="0" x2="0" y1="${T}" y2="${sy + strip}" stroke="var(--muted)" stroke-dasharray="3 3" visibility="hidden"/>
    <rect id="hoverZone" x="${L}" y="${T}" width="${W - L - R}" height="${sy + strip - T}" fill="transparent"/>
  </svg><div class="small" id="hoverText">Hover or tap the chart to see a day.</div>`;
}

function bindHover(d) {
  const svg = $("dChart").querySelector("svg");
  const zone = svg.querySelector("#hoverZone"), hl = svg.querySelector("#hoverLine");
  const n = d.chart.dates.length;
  const calls = new Map(d.past_calls.map(([ds, p, up]) => [ds, [p, up]]));
  const show = (ev) => {
    const pt = svg.createSVGPoint();
    pt.x = ev.clientX; pt.y = ev.clientY;
    const loc = pt.matrixTransform(svg.getScreenCTM().inverse());
    const i = Math.max(0, Math.min(n - 1, Math.round(((loc.x - 54) / (800 - 64)) * (n - 1))));
    const xx = 54 + (i / (n - 1)) * (800 - 64);
    hl.setAttribute("x1", xx); hl.setAttribute("x2", xx); hl.setAttribute("visibility", "visible");
    const ds = d.chart.dates[i], c = calls.get(ds);
    let txt = `<b>${niceDate(ds)}</b>: closed at ${money(d.chart.close[i])} (20-day average ${money(d.chart.ema20[i])}).`;
    if (c) txt += ` Called <b>${c[0] > 0.5 ? "up" : "down"}</b> (${pct(c[0])} chance of up); the next week it went <b>${c[1] ? "up" : "down"}</b>: ${(c[0] > 0.5) === !!c[1] ? "right ✓" : "wrong ✗"}.`;
    else txt += " Its week isn't over yet.";
    $("hoverText").innerHTML = txt;
  };
  zone.addEventListener("pointermove", show);
  zone.addEventListener("pointerdown", show);
}

function renderDetail(d) {
  $("detail").hidden = false;
  $("dTitle").textContent = `${d.ticker} · ${d.name}`;
  $("dSub").textContent = `Last close ${money(d.close)} on ${niceDate(d.asof)}`;
  const up = d.p_up > 0.5;
  $("dCall").innerHTML = `<span class="${up ? "up" : "down"}">${up ? "▲ Up" : "▼ Down"} · ${pct(d.p_up)} chance of up</span>
    <span class="sub">by ${niceDate(addTradingDays(d.asof, summary.horizon))} (close after ${summary.horizon} trading days)</span>`;
  const usualTxt = `${d.ticker} closed higher a week later on ${pct(d.usual_up)} of days in its price history.`;
  const leanTxt = {
    upbeat: `The model is <b>more upbeat than usual</b>. ${usualTxt}`,
    cautious: `The model is <b>more cautious than usual</b>. ${usualTxt}`,
    usual: `The model's call is <b>about what usually happens</b>. ${usualTxt}`,
  }[d.lean];
  $("dLean").innerHTML = leanTxt + ` Treat anything near the usual rate as a coin toss.`;
  $("dChart").innerHTML = chartSVG(d);
  bindHover(d);
  const m = d.metrics;
  $("dTestNote").innerHTML = verdictText(m, `On ${d.ticker} over the last two years (${m.lstm.n} weekly calls, never seen in training),`);
  $("dScore").innerHTML = scoreTable(m);
  $("dThirds").innerHTML = thirdsText(m.thirds, d.ticker);
  const live = d.live_calls.slice().reverse();
  const scored = live.filter((h) => h.outcome != null);
  $("dLive").innerHTML = (scored.length
    ? `<b>${scored.filter((h) => h.outcome).length} of ${scored.length}</b> live calls right so far. `
    : "Every weekday's call is saved here and checked once its week is over. ") +
    `<div class="live">${live.slice(0, 30).map((h) => `<span class="${h.outcome == null ? "" : h.outcome ? "ok" : "bad"}">${niceDate(h.date, { month: "short", day: "numeric" })}: ${h.p > 0.5 ? "▲" : "▼"} ${pct(h.p)}${h.outcome == null ? " · pending" : h.outcome ? " ✓" : " ✗"}</span>`).join("")}</div>`;
}

function addTradingDays(ds, k) {
  const d = new Date(ds + "T12:00:00Z");
  while (k > 0) {
    d.setUTCDate(d.getUTCDate() + 1);
    const wd = d.getUTCDay();
    if (wd !== 0 && wd !== 6) k--;
  }
  return d.toISOString().slice(0, 10);
}

async function select(t, scroll) {
  document.querySelectorAll(".card").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.t === t)));
  try {
    details[t] = details[t] || (await getJSON(`data/${encodeURIComponent(t)}.json`));
    renderDetail(details[t]);
    history.replaceState(null, "", "#" + t);
    if (scroll) $("detail").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) {
    $("detail").hidden = false;
    $("dTitle").textContent = "Couldn't load " + t;
  }
}

async function main() {
  try {
    summary = await getJSON("data/summary.json");
  } catch (e) {
    $("cards").innerHTML = `<div class="small">The data couldn't load. Please refresh the page.</div>`;
    $("asof").textContent = "Offline";
    return;
  }
  $("asof").textContent = "Prices as of " + niceDate(summary.asof);
  $("updated").textContent = "Retrained " + summary.updated.replace("T", " ").replace("Z", " UTC");
  renderCards();
  renderOverall();
  const want = decodeURIComponent(location.hash.slice(1)).toUpperCase();
  const first = summary.cards.find((c) => c.ticker === want) ? want : summary.cards[0].ticker;
  select(first, summary.cards.some((c) => c.ticker === want));
}

main();
