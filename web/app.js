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
  $("cards").querySelectorAll(".card").forEach((b) => b.addEventListener("click", () => { location.hash = "#s/" + b.dataset.t; }));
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
    let color = "#c3c8d2";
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
  const up = d.p_up > 0.5;
  $("dCall").innerHTML = `<span class="${up ? "up" : "down"}">${up ? "▲ Up" : "▼ Down"} · ${pct(d.p_up)} chance of up</span>
    <span class="sub">by ${niceDate(addTradingDays(d.asof, summary.horizon))} (close after ${summary.horizon} trading days)</span>`;
  const usualTxt = `${d.ticker} closed higher a week later on ${pct(d.usual_up)} of days in its price history.`;
  // (the model section of the company page)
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


// ---------------------------------------------------------------- helpers
const bigMoney = (x) => {
  if (x == null) return "–";
  const a = Math.abs(x);
  if (a >= 1e12) return "$" + (x / 1e12).toFixed(2) + " trillion";
  if (a >= 1e9) return "$" + (x / 1e9).toFixed(1) + " billion";
  if (a >= 1e6) return "$" + (x / 1e6).toFixed(1) + " million";
  return money(x);
};
const cardOf = (t) => (summary ? summary.cards.find((c) => c.ticker === t) : null);
const store = {
  get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode: keep in memory */ } },
};

// ---------------------------------------------------------------- views / routing
const VIEWS = ["discover", "stock", "practice", "predict", "learn"];
function show(view) {
  VIEWS.forEach((v) => ($("v-" + v).hidden = v !== view));
  document.querySelectorAll(".tabs a").forEach((a) =>
    a.setAttribute("aria-selected", String(a.dataset.view === view || (view === "stock" && a.dataset.view === "discover"))));
}

async function route() {
  if (!summary) return;
  const h = decodeURIComponent(location.hash.slice(1));
  let m = h.match(/^s\/([A-Za-z.\-]+)$/);
  if (!m && cardOf(h.toUpperCase())) m = [h, h]; // old links like #AAPL
  if (m) {
    show("stock");
    await openStock(m[1].toUpperCase());
    window.scrollTo(0, 0);
    return;
  }
  const view = ["practice", "predict", "learn"].includes(h) ? h
    : ["scorecard", "prices", "how", "calls"].includes(h) ? "predict" : "discover";
  show(view);
  if (view === "practice") renderPractice();
  if (view === "predict" && h !== "predict" && $(h)) $(h).scrollIntoView();
}

// ---------------------------------------------------------------- discover
const FILTERS = [
  ["dividends", "Pays dividends", (c) => (c.stats.dividend_yield || 0) >= 0.01],
  ["growing", "Growing sales", (c) => (c.stats.revenue_growth || 0) > 0.05],
  ["calm", "Calm price", (c) => c.stats.swing === "calm"],
  ["upyear", "Up this year", (c) => (c.stats.change_ytd || 0) > 0],
  ["goodnews", "Good news lately", (c) => c.news_mood && c.news_mood.good > c.news_mood.bad],
  ["upbeat", "Model more upbeat than usual", (c) => c.lean === "upbeat"],
];
const dc = { sector: "All", filters: new Set(), q: "", sort: "size" };

function swingChip(s) {
  return s ? `<span class="chip swing-${s}" title="How much the price moves around">${{ calm: "🧘 calm", bumpy: "〰️ bumpy", wild: "🎢 wild" }[s]}</span>` : "";
}

function renderDiscoverControls() {
  const sectors = ["All", ...new Set(summary.cards.map((c) => c.sector))];
  $("dcSectors").innerHTML = sectors.map((s) => `<button type="button" data-s="${esc(s)}" aria-pressed="${s === dc.sector}">${esc(s)}</button>`).join("");
  $("dcFilters").innerHTML = FILTERS.map(([k, label]) => `<button type="button" class="f" data-f="${k}" aria-pressed="${dc.filters.has(k)}">${label}</button>`).join("");
  $("dcSectors").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; dc.sector = b.dataset.s; renderDiscoverControls(); renderDiscover(); };
  $("dcFilters").onclick = (e) => {
    const b = e.target.closest("button"); if (!b) return;
    dc.filters.has(b.dataset.f) ? dc.filters.delete(b.dataset.f) : dc.filters.add(b.dataset.f);
    renderDiscoverControls(); renderDiscover();
  };
}

function renderDiscover() {
  const q = dc.q.trim().toLowerCase();
  let list = summary.cards.filter((c) =>
    (dc.sector === "All" || c.sector === dc.sector) &&
    FILTERS.every(([k, , fn]) => !dc.filters.has(k) || fn(c)) &&
    (!q || (c.ticker + " " + c.name + " " + c.sector + " " + (c.one_liner || "")).toLowerCase().includes(q)));
  const v = (x, d = -Infinity) => (x == null ? d : x);
  const sorts = {
    size: (a, b) => v(b.stats.market_cap) - v(a.stats.market_cap),
    ytd: (a, b) => v(b.stats.change_ytd) - v(a.stats.change_ytd),
    ytd_low: (a, b) => v(a.stats.change_ytd, Infinity) - v(b.stats.change_ytd, Infinity),
    div: (a, b) => v(b.stats.dividend_yield) - v(a.stats.dividend_yield),
    growth: (a, b) => v(b.stats.revenue_growth) - v(a.stats.revenue_growth),
    calm: (a, b) => v(a.stats.volatility, Infinity) - v(b.stats.volatility, Infinity),
    name: (a, b) => a.name.localeCompare(b.name),
  };
  list.sort(sorts[dc.sort]);
  $("dcCount").textContent = `${list.length} of ${summary.cards.length} listed`;
  $("dcList").innerHTML = list.length ? `<div class="sp-head"><span>Ticker</span><span>Company</span><span class="sp-what">What it does</span><span class="sp-x">3 months</span><span class="n">Price</span><span class="n">Year</span><span class="n sp-x">Dividend</span></div>` + list.map((c) => {
    const st = c.stats, mood = c.news_mood || { n: 0 };
    return `<a class="sp-row" href="#s/${esc(c.ticker)}">
      <span class="sp-tk mono">${esc(c.ticker)}</span>
      <span class="sp-co"><b>${esc(c.name)}</b><span class="small">${esc(c.sector)}${mood.n ? ` · <i class="up" title="Good-news headlines">${mood.good}▲</i> <i class="down" title="Bad-news headlines">${mood.bad}▼</i>` : ""}</span></span>
      <span class="sp-what">${esc(c.one_liner || "")}</span>
      <span class="sp-x">${spark(c.spark, 110, 28)}</span>
      <span class="n mono">${money(c.close)}</span>
      <span class="n mono ${(st.change_ytd || 0) >= 0 ? "up" : "down"}">${signed((st.change_ytd || 0) * 100, 0)}</span>
      <span class="n mono sp-x">${st.dividend_yield ? pct(st.dividend_yield, 1) : "–"}</span></a>`;
  }).join("") : `<p class="small">No companies match. Try removing a filter.</p>`;
}

// ---------------------------------------------------------------- ticker tape + market strip
function renderFront() {
  $("dcDate").textContent = "Prices as of the " + niceDate(summary.asof) + " close";
  const item = (c) => `<a href="#s/${esc(c.ticker)}"><b>${esc(c.ticker)}</b> ${c.close.toFixed(2)} <span class="${c.day_change >= 0 ? "up" : "down"}">${signed(c.day_change * 100, 2)}</span></a>`;
  const strip = summary.cards.map(item).join("");
  $("tape").innerHTML = strip + strip; // doubled so the scroll loops seamlessly
  const byMove = summary.cards.filter((c) => c.sector !== "Index fund").slice().sort((a, b) => b.day_change - a.day_change);
  const tiles = [["S&P 500 (SPY)", cardOf("SPY")], ["Nasdaq-100 (QQQ)", cardOf("QQQ")], ["Top gainer", byMove[0]], ["Top loser", byMove[byMove.length - 1]]];
  $("glance").innerHTML = tiles.filter((x) => x[1]).map(([label, c]) => `<a class="kpi" href="#s/${esc(c.ticker)}">
      <span class="k-label">${label}</span>
      <span class="k-val mono">${money(c.close)} <span class="${c.day_change >= 0 ? "up" : "down"}">${signed(c.day_change * 100, 2)}</span></span>
      <span class="k-sub">${esc(c.name)}</span>${spark(c.spark, 200, 30)}</a>`).join("");
}

// ---------------------------------------------------------------- one company
function tile(label, value, sub, help) {
  return `<div class="tile"><div class="t-label">${label}${help ? ` <button type="button" class="info" aria-label="What is ${esc(label)}?" title="What does this mean?">ⓘ</button>` : ""}</div>
    <div class="t-value">${value}</div>${sub ? `<div class="t-sub">${sub}</div>` : ""}${help ? `<div class="t-help" hidden>${help}</div>` : ""}</div>`;
}

function priceSVG(dates, closes) {
  const W = 800, H = 200, L = 54, R = 10, T = 10, B = 26;
  const n = closes.length;
  let lo = Math.min(...closes), hi = Math.max(...closes);
  const pad = (hi - lo) * 0.06 || 1; lo -= pad; hi += pad;
  const x = (i) => L + (i / (n - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  let grid = "";
  for (let k = 0; k <= 3; k++) {
    const v = lo + ((hi - lo) * k) / 3;
    grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${v >= 100 ? v.toFixed(0) : v.toFixed(2)}</text>`;
  }
  let last = "";
  dates.forEach((ds, i) => {
    const m = ds.slice(0, 7);
    if (m !== last && i > 3 && i < n - 8) grid += `<text x="${x(i)}" y="${H - 6}" text-anchor="middle" font-size="11" fill="var(--muted)">${niceDate(ds, { month: "short" })}</text>`;
    last = m;
  });
  const up = closes[n - 1] >= closes[0];
  const pts = closes.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Price over the last year">${grid}
    <polygon fill="${up ? "rgba(63,214,160,.12)" : "rgba(255,111,134,.12)"}" points="${x(0)},${H - B} ${pts} ${x(n - 1)},${H - B}"/>
    <polyline fill="none" stroke="${up ? "var(--up)" : "var(--down)"}" stroke-width="2" points="${pts}"/></svg>
    <div class="small">Closing price over the last year: ${money(closes[0])} → ${money(closes[n - 1])} (${signed((closes[n - 1] / closes[0] - 1) * 100)}).</div>`;
}

function renderCompany(d) {
  const c = cardOf(d.ticker), co = d.company || {}, st = co.stats || {}, ex = co.explain || {}, prof = co.profile || {};
  const isFund = d.sector === "Index fund";
  $("sTitle").textContent = prof.long_name || d.name;
  const hq = [prof.city, prof.state, prof.country].filter(Boolean).join(", ");
  $("sSub").textContent = [d.ticker, d.sector, prof.industry, hq].filter(Boolean).join(" · ");
  $("sPrice").innerHTML = `${money(d.close)} <span class="${c.day_change >= 0 ? "up" : "down"}">${signed(c.day_change * 100)}</span><span class="small">close on ${niceDate(d.asof)}</span>`;
  $("sOneLiner").textContent = ex.one_liner || "";

  const list = (arr) => (arr && arr.length ? `<ul>${arr.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "");
  const parts = [];
  if (ex.what_it_does) parts.push(`<p>${esc(ex.what_it_does)}</p>`);
  if (ex.sells && ex.sells.length) parts.push(`<h3>What it sells</h3><div class="chips static">${ex.sells.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>`);
  if (ex.makes_money) parts.push(`<h3>How it makes money</h3><p>${esc(ex.makes_money)}</p>`);
  if (ex.customers) parts.push(`<h3>Who pays them</h3><p>${esc(ex.customers)}</p>`);
  if (ex.things_to_know && ex.things_to_know.length) parts.push(`<h3>Good to know</h3>${list(ex.things_to_know)}`);
  if (!parts.length && prof.summary) parts.push(`<p>${esc(prof.summary)}</p>`);
  if (prof.website) parts.push(`<p class="small"><a href="${esc(prof.website)}" rel="noopener" target="_blank">${esc(prof.website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, ""))}</a></p>`);
  $("sExplain").innerHTML = parts.join("") || `<p class="small">No company description is available yet.</p>`;
  $("sBy").textContent = ex.by === "gemini" ? `Written by AI (Google Gemini) from the public company profile, ${niceDate(ex.date)}. It explains; it doesn't advise.`
    : "From the public company profile.";

  const t = [];
  if (st.market_cap) t.push(tile(isFund ? "Money in the fund" : "Market value", bigMoney(st.market_cap),
    isFund ? "" : st.market_cap >= 1e12 ? "One of the biggest companies in the world" : st.market_cap >= 2e11 ? "A giant company" : st.market_cap >= 1e10 ? "A large company" : "A mid-sized company",
    isFund ? "The total value of everything the fund owns." : "One share's price × all the shares. What the stock market thinks the whole company is worth."));
  t.push(tile("This year", `<span class="${(st.change_ytd || 0) >= 0 ? "up" : "down"}">${signed((st.change_ytd || 0) * 100)}</span>`,
    `1 year: ${signed((st.change_1y || 0) * 100)}${st.change_5y != null ? ` · 5 years: ${signed(st.change_5y * 100, 0)}` : ""}`,
    "How much the share price changed since January 1st (and over 1 and 5 years). Past moves don't promise future ones."));
  t.push(tile("Dividend", st.dividend_yield ? pct(st.dividend_yield, 1) + " a year" : "None",
    st.dividend_yield ? `About ${money(st.dividend_per_year)} per share over the last year` : "Keeps its profit (or has none to share)",
    "Cash some companies pay shareholders, usually every 3 months. The % is the last year's payments ÷ today's price."));
  if (!isFund && st.pe) t.push(tile("Price vs. profit (P/E)", st.pe.toFixed(1),
    `You pay about ${money(st.pe)} for each $1 of yearly profit`,
    "Price ÷ last year's profit per share. A high number usually means people expect strong growth; a low one, slow growth or trouble."));
  if (!isFund && st.revenue != null) t.push(tile("Yearly sales", bigMoney(st.revenue),
    st.revenue_growth != null ? `<span class="${st.revenue_growth >= 0 ? "up" : "down"}">${signed(st.revenue_growth * 100)}</span> vs. a year earlier` : "",
    "All the money customers paid the company over the last 12 months, before costs."));
  if (!isFund && st.profit_margin != null) t.push(tile("Profit per $1 of sales", `${Math.round(st.profit_margin * 100)}¢`,
    st.profit_margin < 0 ? "Losing money right now" : "",
    "Profit margin: how much of each dollar of sales is left as profit after all costs."));
  if (st.swing) t.push(tile("Price swings", { calm: "Calm", bumpy: "Bumpy", wild: "Wild" }[st.swing],
    st.worst_drop_1y != null ? `Biggest fall from a high in the last year: ${signed(st.worst_drop_1y * 100, 0)}` : "",
    "How much the price usually moves (volatility). Wild stocks can rise or fall a lot in weeks. Calm ones move less."));
  if (!isFund && st.employees) t.push(tile("Employees", Number(st.employees).toLocaleString("en-US"), "", ""));
  t.push(tile("Last 52 weeks", `${money(st.low_52w)} – ${money(st.high_52w)}`, "Lowest and highest close in the last year", ""));
  $("sNumbers").innerHTML = t.join("");
  $("sNumbers").onclick = (e) => {
    const b = e.target.closest(".info"); if (!b) return;
    const h = b.closest(".tile").querySelector(".t-help"); h.hidden = !h.hidden;
  };
  $("sYear").innerHTML = priceSVG(d.chart.dates, d.chart.close);

  const news = co.news || [];
  const TAG = { good: "Good for the business", bad: "Bad for the business", mixed: "Mixed", neutral: "Neutral" };
  $("sNewsOverview").hidden = !co.news_overview;
  $("sNewsOverview").textContent = co.news_overview || "";
  const aiNews = news.some((n) => n.plain);
  $("sNewsBy").textContent = news.length ? (aiNews ? "Summaries and tags by AI (Google Gemini)" : "Tagged by simple word rules") + (co.news_date ? `, ${niceDate(co.news_date)}` : "") : "";
  $("sNews").innerHTML = news.length ? news.map((n) => `<article class="news ${n.tag}">
      <span class="chip ${n.tag === "good" ? "upbeat" : n.tag === "bad" ? "cautious" : ""}">${TAG[n.tag] || ""}</span>
      ${n.plain ? `<p>${esc(n.plain)}${n.why ? ` <span class="small">${esc(n.why)}</span>` : ""}</p>` : ""}
      <a href="${esc(n.link)}" rel="noopener" target="_blank">${esc(n.title)}</a>
      <div class="small">${esc(n.source)}${n.date ? " · " + niceDate(n.date) : ""}</div></article>`).join("")
    : `<p class="small">No recent headlines.</p>`;

  $("sTrade").innerHTML = tradeBox(d.ticker);
  bindTrade($("sTrade"));
}

async function openStock(t) {
  if (!cardOf(t)) { location.hash = "#discover"; return; }
  try {
    details[t] = details[t] || (await getJSON(`data/${encodeURIComponent(t)}.json`));
  } catch (e) {
    $("sTitle").textContent = "Couldn't load " + t + ". Please refresh.";
    return;
  }
  document.title = `${details[t].name} (${t}) · Stock Signal`;
  renderCompany(details[t]);
  renderDetail(details[t]);
}

// ---------------------------------------------------------------- practice portfolio
const PKEY = "stocksignal.practice.v1";
const START_CASH = 10000;
let pf = null;

function newPortfolio() {
  const spy = cardOf("SPY");
  return { cash: START_CASH, start: summary ? summary.asof : null, startSpy: spy ? spy.close : null, positions: {}, trades: [], snaps: {} };
}
function loadPortfolio() {
  pf = store.get(PKEY);
  if (!pf || typeof pf.cash !== "number") pf = newPortfolio();
}
function savePortfolio() { store.set(PKEY, pf); }
function holdingsValue() {
  return Object.entries(pf.positions).reduce((s, [t, p]) => s + p.shares * ((cardOf(t) || {}).close || 0), 0);
}

function trade(t, side, dollars) {
  const c = cardOf(t);
  if (!c) return "Unknown stock.";
  const price = c.close;
  const pos = pf.positions[t] || { shares: 0, cost: 0 };
  if (!(dollars > 0)) return "Enter an amount above $0.";
  if (side === "buy") {
    if (dollars > pf.cash + 1e-6) return `You only have ${money(pf.cash)} of pretend cash.`;
    const shares = dollars / price;
    pos.shares += shares; pos.cost += dollars; pf.cash -= dollars;
    pf.positions[t] = pos;
    pf.trades.unshift({ date: summary.asof, t, side, shares, price });
  } else {
    if (!pos.shares) return `You don't own any ${t}.`;
    let shares = dollars / price;
    if (shares > pos.shares - 1e-9) shares = pos.shares;
    const avg = pos.cost / pos.shares;
    pos.shares -= shares; pos.cost -= avg * shares; pf.cash += shares * price;
    if (pos.shares < 1e-9) delete pf.positions[t]; else pf.positions[t] = pos;
    pf.trades.unshift({ date: summary.asof, t, side, shares, price, gain: (price - avg) * shares });
  }
  pf.trades = pf.trades.slice(0, 200);
  savePortfolio();
  return null;
}

function tradeBox(fixed) {
  const pos = fixed && pf.positions[fixed];
  const opts = summary.cards.slice().sort((a, b) => a.name.localeCompare(b.name))
    .map((c) => `<option value="${esc(c.ticker)}"${c.ticker === (fixed || "SPY") ? " selected" : ""}>${esc(c.name)} (${esc(c.ticker)}) · ${money(c.close)}</option>`).join("");
  return `<div class="block-head"><h2>${fixed ? "Practise with pretend money" : "Make a practice trade"}</h2>
      <span class="small">Cash: <b data-cash>${money(pf.cash)}</b>${pos ? ` · You own ${pos.shares.toFixed(4)} shares` : ""}</span></div>
    <form class="tradeform" data-fixed="${fixed || ""}">
      ${fixed ? `<input type="hidden" name="t" value="${esc(fixed)}">` : `<label class="small" for="tfStock">Stock</label><select id="tfStock" name="t">${opts}</select>`}
      <label class="small" for="tfAmt${fixed || ""}">Amount in dollars</label>
      <div class="row amt"><span>$</span><input id="tfAmt${fixed || ""}" name="amt" type="number" inputmode="decimal" min="1" step="any" value="1000"></div>
      <div class="row quick">${[100, 500, 1000, 2500].map((v) => `<button type="button" class="ghost" data-amt="${v}">$${v.toLocaleString()}</button>`).join("")}</div>
      <div class="row"><button type="submit" name="side" value="buy" class="buy">Buy</button><button type="submit" name="side" value="sell" class="sell">Sell</button><button type="button" class="ghost" data-sellall>Sell all</button></div>
      <p class="small" data-preview></p><p class="small" data-msg role="status"></p>
    </form>
    <p class="small">Orders fill at the latest closing price (${niceDate(summary.asof)}), with no fees. Real brokers fill at the live price, may charge fees, and gains can be taxed.</p>`;
}

function bindTrade(root) {
  const f = root.querySelector("form");
  const amt = f.querySelector("[name=amt]");
  const tick = () => f.querySelector("[name=t]").value;
  const preview = () => {
    const c = cardOf(tick()), a = parseFloat(amt.value);
    f.querySelector("[data-preview]").textContent = c && a > 0 ? `${money(a)} buys about ${(a / c.close).toFixed(4)} shares of ${c.ticker} at ${money(c.close)} each.` : "";
  };
  amt.addEventListener("input", preview);
  f.querySelector("[name=t]").addEventListener("change", preview);
  f.querySelectorAll("[data-amt]").forEach((b) => b.addEventListener("click", () => { amt.value = b.dataset.amt; preview(); }));
  let side = "buy";
  f.querySelectorAll("button[type=submit]").forEach((b) => b.addEventListener("click", () => (side = b.value)));
  const done = (err, msg) => {
    f.querySelector("[data-msg]").textContent = err || msg;
    f.querySelector("[data-msg]").className = "small " + (err ? "down" : "up");
    root.querySelector("[data-cash]").textContent = money(pf.cash);
    if (!$("v-practice").hidden) renderPractice(true);
  };
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const t = tick(), a = parseFloat(amt.value);
    const err = trade(t, side, a);
    done(err, `${side === "buy" ? "Bought" : "Sold"} ${money(a)} of ${t} (pretend). See it on the Practice tab.`);
  });
  f.querySelector("[data-sellall]").addEventListener("click", () => {
    const t = tick(), pos = pf.positions[t];
    if (!pos) return done(`You don't own any ${t}.`);
    const value = pos.shares * cardOf(t).close;
    done(trade(t, "sell", value), `Sold all your ${t} for ${money(value)} (pretend).`);
  });
  preview();
}

function renderPractice(keepForm) {
  const hv = holdingsValue(), total = pf.cash + hv, gain = total - START_CASH;
  pf.snaps[summary.asof] = Math.round(total * 100) / 100;
  savePortfolio();
  $("pSummary").innerHTML = [
    tile("Total value", money(total), `<span class="${gain >= 0 ? "up" : "down"}">${gain >= 0 ? "+" : "−"}${money(Math.abs(gain))} (${signed((gain / START_CASH) * 100)})</span> since you started`, ""),
    tile("Invested", money(hv), `${Object.keys(pf.positions).length} ${Object.keys(pf.positions).length === 1 ? "stock" : "stocks"}`, ""),
    tile("Cash", money(pf.cash), "Pretend money not invested yet", ""),
  ].join("");
  const spy = cardOf("SPY");
  $("pVsMarket").textContent = pf.startSpy && spy && pf.trades.length
    ? `If you had put all $10,000 in the S&P 500 fund (SPY) on ${niceDate(pf.start)}, it would be worth ${money(START_CASH * spy.close / pf.startSpy)} now. Comparing with the whole market is how professionals judge their picks.`
    : `Started ${niceDate(pf.start)} with $10,000 of pretend money. Pick a company, read about it, then buy some here or on its page.`;
  const snaps = Object.entries(pf.snaps).sort();
  $("pChart").innerHTML = snaps.length >= 2 ? `<div class="small">Your total value each day you visited:</div>${spark(snaps.map((s) => s[1]), 400, 50)}` : "";
  if (!keepForm) { $("pTrade").innerHTML = tradeBox(null); bindTrade($("pTrade")); }
  else $("pTrade").querySelector("[data-cash]").textContent = money(pf.cash);
  const rows = Object.entries(pf.positions).map(([t, p]) => {
    const c = cardOf(t), value = p.shares * c.close, g = value - p.cost;
    return `<tr><td><a href="#s/${esc(t)}"><b>${esc(t)}</b></a> <span class="small">${esc(c.name)}</span></td>
      <td class="num">${p.shares.toFixed(4)}</td><td class="num">${money(p.cost / p.shares)}</td><td class="num">${money(c.close)}</td>
      <td class="num">${money(value)}</td><td class="num ${g >= 0 ? "up" : "down"}">${g >= 0 ? "+" : "−"}${money(Math.abs(g))} (${signed((g / p.cost) * 100)})</td></tr>`;
  });
  $("pHoldings").innerHTML = rows.length
    ? `<div class="tablewrap"><table><thead><tr><th>Stock</th><th>Shares</th><th>Paid per share</th><th>Price now</th><th>Value</th><th>Gain / loss</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>`
    : `<p class="small">Nothing yet. Tip: many beginners start with an index fund like SPY, then add a company they understand.</p>`;
  $("pTrades").innerHTML = pf.trades.length ? `<ul class="trades">${pf.trades.map((x) =>
    `<li>${niceDate(x.date)}: ${x.side === "buy" ? "Bought" : "Sold"} ${x.shares.toFixed(4)} ${esc(x.t)} at ${money(x.price)} = ${money(x.shares * x.price)}${x.gain != null ? ` <span class="${x.gain >= 0 ? "up" : "down"}">(${x.gain >= 0 ? "gain" : "loss"} ${money(Math.abs(x.gain))})</span>` : ""}</li>`).join("")}</ul>`
    : "No trades yet.";
}

// ---------------------------------------------------------------- start
async function main() {
  loadPortfolio();
  $("pReset").addEventListener("click", () => {
    if (pf.trades.length && !window.confirm("Sell everything and start again with $10,000 of pretend money?")) return;
    pf = newPortfolio(); savePortfolio(); renderPractice();
  });
  try {
    summary = await getJSON("data/summary.json");
  } catch (e) {
    $("dcList").innerHTML = `<div class="small">The data couldn't load. Please refresh the page.</div>`;
    $("asof").textContent = "Offline";
    show("discover");
    return;
  }
  if (!pf.startSpy || !pf.start) { const spy = cardOf("SPY"); pf.startSpy = spy && spy.close; pf.start = summary.asof; }
  $("asof").textContent = "Close of " + niceDate(summary.asof);
  $("updated").textContent = "Updated " + summary.updated.replace("T", " ").replace("Z", " UTC");
  renderFront();
  renderDiscoverControls();
  renderDiscover();
  $("dcSearch").addEventListener("input", (e) => { dc.q = e.target.value; renderDiscover(); });
  $("dcSort").addEventListener("change", (e) => { dc.sort = e.target.value; renderDiscover(); });
  renderCards();
  renderOverall();
  window.addEventListener("hashchange", route);
  route();
}

main();
