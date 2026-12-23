"use strict";

const NS = "http://www.w3.org/2000/svg";
const AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
const GUNLER = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"];
const SEQ = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"];

const $ = (id) => document.getElementById(id);
const pct = (x) => (x == null ? "–" : `%${Math.round(100 * x)}`);
const num = (x, d = 1) => (x == null ? "–" : x.toFixed(d).replace("-", "−"));
const signed = (x, d = 1) => (x == null ? "–" : (x > 0 ? "+" : "") + num(x, d));
const pd = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const dShort = (s) => { const d = pd(s); return `${d.getDate()} ${AYLAR[d.getMonth()]}`; };
const dLong = (s) => { const d = pd(s); return `${d.getDate()} ${AYLAR[d.getMonth()]} ${GUNLER[d.getDay()]}`; };
const css = (v) => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(v).trim();

function h(tag, attrs = {}, children = []) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  for (const c of [].concat(children)) if (c != null) el.append(c);
  return el;
}
function hh(tag, attrs = {}, html = "") {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (html) el.innerHTML = html;
  return el;
}
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

// ---------------- tooltip ----------------
const tip = $("tip");
function showTip(ev, html) {
  tip.innerHTML = html; tip.hidden = false;
  const r = tip.getBoundingClientRect();
  let x = ev.clientX + 14, y = ev.clientY + 14;
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - 14;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - 14;
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
const hideTip = () => { tip.hidden = true; };

function scale(d0, d1, r0, r1) { const f = (v) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0); return f; }
function niceTicks(lo, hi, n = 5) {
  const span = hi - lo, step0 = span / n, mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || mag * 10;
  const out = []; for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}
function barPath(x, y, w, hgt, r = 4) {
  if (hgt <= 0) return "";
  r = Math.min(r, w / 2, hgt);
  return `M${x},${y + hgt}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + hgt}Z`;
}
function legend(el, items) {
  el.innerHTML = items.map((i) => i.type === "line"
    ? `<span class="key"><span class="ln${i.dash ? " dash" : ""}" style="border-color:${i.color}"></span>${esc(i.label)}</span>`
    : `<span class="key"><span class="sw" style="background:${i.color}"></span>${esc(i.label)}</span>`).join("");
}

// ---------------- main ----------------
const STATIC = document.body.dataset.mode === "static";
async function load(refresh = false) {
  $("loading").hidden = false;
  try {
    const url = STATIC ? "report.json?t=" + Date.now() : "api/report" + (refresh ? "?refresh=true" : "");
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(r.status + " " + r.statusText);
    render(await r.json());
  } catch (e) {
    $("loading").textContent = "Rapor alınamadı: " + e.message;
    return;
  }
  $("loading").hidden = true;
}
$("refresh").addEventListener("click", () => load(true));
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-table]");
  if (t) { const el = $(t.dataset.table); el.hidden = !el.hidden; t.textContent = el.hidden ? "Tablo görünümü" : "Tabloyu gizle"; }
});

let LAST = null;
function render(rep) {
  LAST = rep;
  $("app").hidden = false;
  $("generated").textContent = "Güncelleme: " + rep.generated.replace("T", " ") + (STATIC ? " · her 6 saatte bir otomatik" : "");
  const errs = $("errors");
  if (rep.errors && rep.errors.length) {
    errs.hidden = false;
    errs.innerHTML = "<b>Bazı veri kaynaklarına ulaşılamadı</b>; analiz eldeki verilerle yapıldı:<br>" + rep.errors.map(esc).join("<br>");
  } else errs.hidden = true;

  const best = rep.days.find((d) => d.date === rep.headline.best);
  $("hero-p").textContent = best ? pct(best.p) : "–";
  $("hero-date").textContent = best ? `${dLong(best.date)} · ${best.category} · güven: ${best.confidence.toLowerCase()}` : "";
  $("headline").textContent = rep.headline.text;

  commentaryBlock(rep);
  drawDays(rep);
  daysTable(rep);
  potentials(rep);
  signals(rep);
  teleCharts(rep);
  mjoChart(rep);
  vortexChart(rep);
  t850Chart(rep);
  pointsHeat(rep);
  blockChart(rep);
  blockHov(rep);
  polarCharts(rep);
  outbreakCharts(rep);
  methodBlock(rep);
}

// ---------------- uzman değerlendirmesi ----------------
const STRENGTH = { "güçlü": "--seq-ens", "orta": "--seq-ext", "zayıf": "--seq-reg" };
function commentaryBlock(rep) {
  const c = rep.commentary;
  if (!c || !c.verdict) { document.querySelector(".commentary").hidden = true; return; }
  $("verdict").textContent = c.verdict;
  $("windows").innerHTML = c.windows.map((w) =>
    `<div class="window" style="border-left-color:${css(STRENGTH[w.strength])}">${esc(w.text)}</div>`).join("");
  const p = c.paragraphs.map((t) => {
    const i = t.indexOf(":");
    return i > 0 ? `<p><b>${esc(t.slice(0, i))}:</b>${esc(t.slice(i + 1))}</p>` : `<p>${esc(t)}</p>`;
  });
  $("paragraphs").innerHTML = p.join("");
  $("watch").innerHTML = c.watch.map((t) => `<li>${esc(t)}</li>`).join("");
  const el = $("pi-chart"); el.innerHTML = "";
  legend($("pi-legend"), [{ type: "line", color: css("--series-1"), label: "Günlük potansiyel endeksi (0–100)" }, { type: "line", dash: true, color: css("--text-secondary"), label: "Pencere eşiği 25" }]);
  lineChart(el, {
    xDates: c.index.map((x) => x.date), yLabel: "Kar potansiyeli endeksi", height: 150, yMin: 0, yMax: 60,
    series: [{ name: "Endeks", color: css("--series-1"), pts: c.index.map((x) => ({ date: x.date, v: x.index })) }],
    refs: [{ v: 25, label: "Eşik 25" }], fmt: (x) => num(x, 0),
  });
}

// ---------------- 35 günlük olasılık ----------------
const SRC = {
  "ensemble": { v: "--seq-ens", label: "Ensemble (ECMWF + GEFS) ağırlıklı" },
  "uzatılmış ensemble": { v: "--seq-ext", label: "Uzatılmış GEFS + rejim" },
  "rejim": { v: "--seq-reg", label: "Yalnız büyük ölçek rejimi (eğilim)" },
};
function drawDays(rep) {
  legend($("days-legend"), [
    ...Object.values(SRC).map((s) => ({ color: css(s.v), label: s.label })),
    { type: "line", dash: true, color: css("--text-secondary"), label: rep.climatology && rep.climatology.approximate ? "Klimatoloji (yaklaşık)" : "ERA5 klimatolojisi" },
  ]);
  const W = Math.max(320, Math.round($("days-chart").clientWidth || 1000)), narrow = W < 640;
  const days = rep.days, H = narrow ? 240 : 290, m = { l: 36, r: narrow ? 56 : 70, t: 22, b: 42 };
  const step = narrow ? 7 : 3;
  const iw = W - m.l - m.r, ih = H - m.t - m.b, band = iw / days.length;
  const maxP = Math.max(...days.map((d) => d.p), ...days.map((d) => d.base));
  const yMax = Math.max(0.2, Math.ceil((maxP + 0.04) * 10) / 10);
  const y = scale(0, yMax, m.t + ih, m.t);
  const svg = h("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "35 günlük kar olasılığı sütun grafiği" });
  for (const t of niceTicks(0, yMax, 5)) {
    svg.append(h("line", { x1: m.l, x2: m.l + iw, y1: y(t), y2: y(t), stroke: t === 0 ? css("--axis") : css("--grid"), "stroke-width": 1 }));
    svg.append(h("text", { x: m.l - 6, y: y(t) + 4, "text-anchor": "end" }, `%${Math.round(t * 100)}`));
  }
  const bw = Math.min(24, band * 0.68);
  const top = [...days].sort((a, b) => b.p - a.p).slice(0, 3).filter((d) => d.category !== "Düşük").map((d) => d.date);
  days.forEach((d, i) => {
    const cx = m.l + band * (i + 0.5);
    const yy = y(d.p);
    svg.append(h("path", { d: barPath(cx - bw / 2, yy, bw, y(0) - yy), fill: css(SRC[d.source].v) }));
    if (top.includes(d.date)) svg.append(h("text", { x: cx, y: yy - 6, "text-anchor": "middle", class: "ink" }, pct(d.p)));
    if (i % step === 0) svg.append(h("text", { x: cx, y: H - m.b + 16, "text-anchor": "middle" }, dShort(d.date)));
    if (i % step === 0) svg.append(h("text", { x: cx, y: H - m.b + 30, "text-anchor": "middle" }, GUNLER[pd(d.date).getDay()]));
  });
  const pts = days.map((d, i) => `${m.l + band * (i + 0.5)},${y(d.base)}`).join(" ");
  svg.append(h("polyline", { points: pts, fill: "none", stroke: css("--text-secondary"), "stroke-width": 1.5, "stroke-dasharray": "6 4" }));
  const last = days[days.length - 1];
  svg.append(h("text", { x: m.l + iw + 6, y: y(last.base) + 4 }, narrow ? `Klim. ${pct(last.base)}` : `Klimatoloji ${pct(last.base)}`));
  days.forEach((d, i) => {
    const hit = h("rect", { x: m.l + band * i, y: m.t, width: band, height: ih, fill: "transparent" });
    hit.addEventListener("mousemove", (ev) => showTip(ev, dayTip(d)));
    hit.addEventListener("mouseleave", hideTip);
    svg.append(hit);
  });
  const el = $("days-chart"); el.innerHTML = ""; el.append(svg);
}
function dayTip(d) {
  const e = d.ens;
  return `<b>${dLong(d.date)}</b> · ${d.category}<br>Olasılık <b>${pct(d.p)}</b> (güven: ${d.confidence.toLowerCase()})<br>` +
    `Ensemble ${pct(d.p_ensemble)} · Rejim ${pct(d.p_regime)}<br>Klimatoloji ${pct(d.base)} · rejim çarpanı ${num(d.lift, 2)}×` +
    (e ? `<br>T850 min ort. ${num(e.t850_min_mean)}°C · yağış ${num(e.precip_mean)} mm` : "") +
    (d.block ? `<br>Avrupa bloklaması ${pct(d.block.p_block)}` : "") +
    (d.outbreak ? `<br>Soğuk hava kapısı ${pct(d.outbreak.p_gate)} · Türkiye'ye ulaşma ${pct(d.outbreak.p_reach)}` : "") +
    `<br><span style="opacity:.7">${d.source}</span>`;
}
function daysTable(rep) {
  const rows = rep.days.map((d) => `<tr><td>${dLong(d.date)}</td><td>${pct(d.p)}</td><td>${pct(d.p_ensemble)}</td><td>${pct(d.p_regime)}</td>` +
    `<td>${pct(d.base)}</td><td>${num(d.lift, 2)}×</td><td>${pct(d.p_heavy)}</td><td>${d.category}</td><td>${d.confidence}</td><td>${d.source}</td></tr>`).join("");
  $("days-table").innerHTML = `<table><thead><tr><th>Tarih</th><th>Olasılık</th><th>Ensemble</th><th>Rejim</th><th>Klimatoloji</th><th>Çarpan</th><th>≥5 cm</th><th>Kategori</th><th>Güven</th><th>Kaynak</th></tr></thead><tbody>${rows}</tbody></table>`;
}

// ---------------- potansiyel günler ----------------
const CAT = { "Yüksek": "--seq-ens", "Orta": "--seq-ext", "İzlenmeli": "--seq-reg" };
function potentials(rep) {
  const el = $("potentials"); el.innerHTML = "";
  const list = rep.days.filter((d) => rep.potential_days.includes(d.date));
  if (!list.length) { el.append(hh("p", { class: "muted" }, "35 günlük ufukta klimatolojinin belirgin üzerinde bir kar sinyali yok.")); return; }
  for (const d of list) {
    const e = d.ens;
    const meta = [`Ensemble ${pct(d.p_ensemble)}`, `Rejim ${pct(d.p_regime)}`, `Klimatoloji ${pct(d.base)}`, `Güven: ${d.confidence}`];
    const phys = e ? [`T850 min ${num(e.t850_min_mean)}°C`, e.wdir850_txt ? `850 hPa rüzgar ${e.wdir850_txt}` : null,
      `Yağış ${num(e.precip_mean)} mm`, e.snow_p90_any != null ? `Kar (üyelerin %90'ı altında) ${num(e.snow_p90_any, 0)} cm` : null,
      e.p_heavy != null ? `≥5 cm ${pct(e.p_heavy)}` : null].filter(Boolean) : [];
    const reasons = d.reasons.map((r) => {
      const cls = r.k === "+" ? "plus" : r.k === "−" ? "minus" : "info";
      const sym = r.k === "+" ? "+" : r.k === "−" ? "−" : "•";
      return `<li><span class="mark ${cls}" aria-label="${cls === "plus" ? "destekleyen" : cls === "minus" ? "sınırlayan" : "bilgi"}">${sym}</span><span>${esc(r.t)}</span></li>`;
    }).join("");
    el.append(hh("div", { class: "card" },
      `<div class="row"><h3>${dLong(d.date)}</h3><span class="badge"><span class="dot" style="background:${css(CAT[d.category])}"></span>${d.category}</span></div>` +
      `<div class="row"><span class="val">${pct(d.p)}</span><span class="meta">${d.source}</span></div>` +
      `<div class="meta">${meta.join(" · ")}</div>` + (phys.length ? `<div class="meta">${phys.join(" · ")}</div>` : "") +
      `<ul>${reasons || "<li><span class='mark info'>•</span><span>Ayrıntılı gerekçe yok.</span></li>"}</ul>`));
  }
}

// ---------------- sinyaller ----------------
const STATUS = {
  "destekliyor": { sym: "▲", v: "--good", label: "Kar lehine" },
  "aleyhte": { sym: "▼", v: "--critical", label: "Kar aleyhine" },
  "nötr": { sym: "●", v: "--neutral", label: "Nötr" },
  "bağlam": { sym: "○", v: "--neutral", label: "Bağlam" },
};
function signals(rep) {
  const el = $("signals"); el.innerHTML = "";
  for (const c of rep.signals) {
    const st = STATUS[c.status] || STATUS["nötr"];
    let val = "";
    if (["ao", "nao", "pna"].includes(c.key)) val = signed(c.value, 2);
    else if (c.key === "mjo") val = `Faz ${c.phase} · ${num(c.value, 2)}`;
    else if (c.key === "vortex") val = `${num(c.value, 0)} m/s`;
    else if (c.key === "sst") val = `${num(c.value)}°C`;
    else if (c.key === "block") val = `${pct(c.value)} üye`;
    else if (c.key === "polar") val = `${num(c.value, 0)} m/s`;
    else if (c.key === "outbreak") val = `${pct(c.value)} üye`;
    let meta = c.date ? `Son veri: ${dShort(c.date)}` : "";
    if ((c.key === "block" || c.key === "outbreak") && c.date) meta = `En güçlü gün: ${dShort(c.date)}`;
    if (c.key === "polar") meta = "10 hPa / 60°K zonal rüzgar, ECMWF ensemble medyanı";
    if (c.trend7 != null) meta += ` · 7 günlük değişim ${signed(c.trend7, 2)}`;
    if (c.forecast_mean != null) meta += ` · GEFS 2. hafta ort. ${signed(c.forecast_mean, 2)}`;
    el.append(hh("div", { class: "card" },
      `<div class="row"><h3>${esc(c.title)}</h3><span class="badge"><span style="color:${css(st.v)}">${st.sym}</span>${st.label}</span></div>` +
      `<div class="val">${val}</div><div class="meta">${meta}</div><p>${esc(c.text)}</p>`));
  }
}

// ---------------- çizgi grafik yardımcısı ----------------
function lineChart(el, { series, refs = [], bands = [], yLabel = "", height = 170, xDates, fmt = (v) => num(v, 2), yMin, yMax }) {
  const W = Math.max(300, Math.round(el.clientWidth || 600)), H = height, m = { l: 40, r: W < 480 ? 64 : 92, t: 12, b: 24 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const t0 = pd(xDates[0]).getTime(), t1 = pd(xDates[xDates.length - 1]).getTime();
  const x = scale(t0, t1, m.l, m.l + iw);
  const vals = [...series.flatMap((s) => s.pts.map((p) => p.v)), ...refs.flatMap((r) => r.pts ? r.pts.map((p) => p.v) : [r.v]),
    ...bands.flatMap((b) => b.pts.flatMap((p) => [p.lo, p.hi]))].filter((v) => v != null);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad;
  if (yMin != null) lo = yMin;
  if (yMax != null) hi = Math.max(yMax, hi);
  const y = scale(lo, hi, m.t + ih, m.t);
  const svg = h("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": yLabel });
  for (const t of niceTicks(lo, hi, 4)) {
    svg.append(h("line", { x1: m.l, x2: m.l + iw, y1: y(t), y2: y(t), stroke: css("--grid") }));
    svg.append(h("text", { x: m.l - 6, y: y(t) + 4, "text-anchor": "end" }, num(t, Math.abs(hi - lo) < 6 ? 1 : 0)));
  }
  const step = Math.max(1, Math.round(xDates.length / (W < 480 ? 4 : 6)));
  xDates.forEach((d, i) => { if (i % step === 0) svg.append(h("text", { x: x(pd(d).getTime()), y: H - 6, "text-anchor": "middle" }, dShort(d))); });
  for (const b of bands) {
    const p = b.pts.filter((q) => q.lo != null && q.hi != null);
    if (!p.length) continue;
    const up = p.map((q) => `${x(pd(q.date).getTime())},${y(q.hi)}`), dn = p.slice().reverse().map((q) => `${x(pd(q.date).getTime())},${y(q.lo)}`);
    svg.append(h("polygon", { points: up.concat(dn).join(" "), fill: b.fill }));
  }
  for (const r of refs) {
    if (r.pts) {
      svg.append(h("polyline", { points: r.pts.map((q) => `${x(pd(q.date).getTime())},${y(q.v)}`).join(" "), fill: "none", stroke: css("--text-secondary"), "stroke-width": 1.5, "stroke-dasharray": "6 4" }));
      const lp = r.pts[r.pts.length - 1];
      svg.append(h("text", { x: m.l + iw + 6, y: y(lp.v) + 4 }, r.label));
    } else {
      svg.append(h("line", { x1: m.l, x2: m.l + iw, y1: y(r.v), y2: y(r.v), stroke: css("--text-secondary"), "stroke-width": 1.5, "stroke-dasharray": "6 4" }));
      svg.append(h("text", { x: m.l + iw + 6, y: y(r.v) + 4 }, r.label));
    }
  }
  for (const s of series) {
    if (!s.pts.length) continue;
    svg.append(h("polyline", { points: s.pts.map((q) => `${x(pd(q.date).getTime())},${y(q.v)}`).join(" "), fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    const lp = s.pts[s.pts.length - 1];
    svg.append(h("circle", { cx: x(pd(lp.date).getTime()), cy: y(lp.v), r: 4, fill: s.color, stroke: css("--surface-1"), "stroke-width": 2 }));
  }
  // crosshair
  const cross = h("line", { y1: m.t, y2: m.t + ih, stroke: css("--axis"), visibility: "hidden" });
  svg.append(cross);
  const hit = h("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" });
  hit.addEventListener("mousemove", (ev) => {
    const box = svg.getBoundingClientRect();
    const px = ((ev.clientX - box.left) / box.width) * W;
    const t = t0 + ((px - m.l) / iw) * (t1 - t0);
    const d = xDates.reduce((a, b) => (Math.abs(pd(b).getTime() - t) < Math.abs(pd(a).getTime() - t) ? b : a));
    cross.setAttribute("x1", x(pd(d).getTime())); cross.setAttribute("x2", x(pd(d).getTime())); cross.setAttribute("visibility", "visible");
    const lines = series.map((s) => { const p = s.pts.find((q) => q.date === d); return p ? `<span style="color:${s.color}">■</span> ${esc(s.name)}: <b>${fmt(p.v)}</b>` : null; }).filter(Boolean);
    for (const r of refs) { const p = r.pts ? r.pts.find((q) => q.date === d) : { v: r.v }; if (p) lines.push(`${esc(r.label)}: ${num(p.v, 1)}`); }
    for (const b of bands) { const p = b.pts.find((q) => q.date === d); if (p && p.lo != null) lines.push(`${esc(b.name)}: ${num(p.lo, 1)} – ${num(p.hi, 1)}`); }
    showTip(ev, `<b>${dLong(d)}</b><br>` + lines.join("<br>"));
  });
  hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
  svg.append(hit);
  el.append(svg);
}

function teleCharts(rep) {
  const el = $("tele-charts"); el.innerHTML = "";
  const names = { ao: "AO", nao: "NAO", pna: "PNA" };
  const box = hh("div", { class: "legend" }); el.append(box);
  legend(box, [{ type: "line", color: css("--series-1"), label: "Gözlem" }, { type: "line", color: css("--series-2"), label: "GEFS tahmini (ortalama)" }, { color: "rgba(244,114,48,.18)", label: "Üye %10–90" }]);
  for (const k of ["ao", "nao", "pna"]) {
    const s = rep.series[k];
    if (!s || !s.observed.length) continue;
    const obs = s.observed.map((p) => ({ date: p.date, v: p.v }));
    const fc = s.forecast.map((p) => ({ date: p.date, v: p.v }));
    const dates = [...new Set([...obs.map((p) => p.date), ...fc.map((p) => p.date)])].sort();
    const wrap = hh("div", { class: "chart" }, `<div class="meta" style="margin:6px 0 0"><b class="ink">${names[k]}</b></div>`);
    el.append(wrap);
    lineChart(wrap, {
      xDates: dates, yLabel: `${names[k]} indeksi`, height: 150,
      series: [{ name: "Gözlem", color: css("--series-1"), pts: obs }, { name: "GEFS", color: css("--series-2"), pts: fc }],
      bands: [{ name: "Üye %10–90", fill: "rgba(244,114,48,.18)", pts: s.forecast }],
      refs: [{ v: 0, label: "0" }],
    });
  }
}

function vortexChart(rep) {
  const el = $("vortex-chart"); el.innerHTML = "";
  const v = rep.series.vortex;
  const ens = (rep.polar || {}).ecmwf_ifs025;
  if ((!v || !v.length) && ens && ens.length) {
    const box = hh("div", { class: "legend" }); el.append(box);
    legend(box, [{ type: "line", color: css("--series-1"), label: "ECMWF ENS medyan" }, { color: css("--band"), label: "Üye %10–90" }, { type: "line", dash: true, color: css("--text-secondary"), label: "Klimatoloji / SSW eşiği" }]);
    lineChart(el, {
      xDates: ens.map((p) => p.date), yLabel: "10 hPa 60°K zonal rüzgar (m/s)", height: 220, fmt: (x) => num(x, 0) + " m/s",
      series: [{ name: "Medyan", color: css("--series-1"), pts: ens.map((p) => ({ date: p.date, v: p.u60_q[1] })) }],
      bands: [{ name: "Üye %10–90", fill: css("--band"), pts: ens.map((p) => ({ date: p.date, lo: p.u60_q[0], hi: p.u60_q[2] })) }],
      refs: [{ label: "Normal", pts: ens.map((p) => ({ date: p.date, v: p.clim })) }, { v: 0, label: "SSW (0 m/s)" }],
    });
    el.append(hh("p", { class: "muted small" }, "GFS analizi alınamadığı için ECMWF ensemble'ından (jeostrofik, 15 gün) gösteriliyor."));
    return;
  }
  if (!v || !v.length) { el.innerHTML = '<p class="muted small">Stratosfer verisi alınamadı (üstteki uyarıya bakın).</p>'; return; }
  const obs = v.filter((p) => !p.forecast).map((p) => ({ date: p.date, v: p.u }));
  const fc = v.filter((p) => p.forecast).map((p) => ({ date: p.date, v: p.u }));
  if (obs.length && fc.length) fc.unshift(obs[obs.length - 1]);
  const box = hh("div", { class: "legend" }); el.append(box);
  legend(box, [{ type: "line", color: css("--series-1"), label: "GFS analiz" }, { type: "line", color: css("--series-2"), label: "GFS tahmin" }, { type: "line", dash: true, color: css("--text-secondary"), label: "Klimatoloji / SSW eşiği" }]);
  lineChart(el, {
    xDates: v.map((p) => p.date), yLabel: "10 hPa 60°K zonal rüzgar (m/s)", height: 220,
    series: [{ name: "Analiz", color: css("--series-1"), pts: obs }, { name: "Tahmin", color: css("--series-2"), pts: fc }],
    refs: [{ label: "Normal", pts: v.map((p) => ({ date: p.date, v: p.clim })) }, { v: 0, label: "SSW (0 m/s)" }],
  });
}

function t850Chart(rep) {
  const el = $("t850-chart"); el.innerHTML = "";
  const days = rep.days.filter((d) => d.ens && d.ens.models);
  if (!days.length) { el.textContent = "Ensemble verisi yok."; return; }
  const names = [...new Set(days.flatMap((d) => Object.keys(d.ens.models)))];
  const colors = [css("--series-1"), css("--series-2"), css("--series-3")];
  const series = names.map((n, i) => ({ name: n + " medyan", color: colors[i % 3], pts: days.filter((d) => d.ens.models[n]).map((d) => ({ date: d.date, v: d.ens.models[n].t850_q[2] })) }));
  const bandModel = names.find((n) => n.startsWith("ECMWF")) || names[0];
  const band = days.filter((d) => d.ens.models[bandModel]).map((d) => ({ date: d.date, lo: d.ens.models[bandModel].t850_q[0], hi: d.ens.models[bandModel].t850_q[4] }));
  legend($("t850-legend"), [...series.map((s) => ({ type: "line", color: s.color, label: s.name })), { color: css("--band"), label: `${bandModel} %10–90` }, { type: "line", dash: true, color: css("--text-secondary"), label: "Kar eşiği −5°C" }]);
  lineChart(el, { xDates: days.map((d) => d.date), yLabel: "850 hPa sıcaklık", height: 220, series, bands: [{ name: `${bandModel} %10–90`, fill: css("--band"), pts: band }], refs: [{ v: -8, label: "−8°C" }] });
}

// ---------------- MJO faz diyagramı ----------------
function mjoChart(rep) {
  const el = $("mjo-chart"); el.innerHTML = "";
  const s = rep.series.mjo;
  if (!s) { el.textContent = "Veri yok."; return; }
  const S = 400, c = S / 2, R = 3.2, k = (S / 2 - 30) / R;
  const X = (v) => c + v * k, Y = (v) => c - v * k;
  const svg = h("svg", { viewBox: `0 0 ${S} ${S}`, role: "img", "aria-label": "MJO RMM faz diyagramı" });
  svg.append(h("rect", { x: X(-R), y: Y(R), width: 2 * R * k, height: 2 * R * k, fill: "none", stroke: css("--grid") }));
  for (const [x1, y1, x2, y2] of [[-R, 0, R, 0], [0, -R, 0, R], [-R, -R, R, R], [-R, R, R, -R]])
    svg.append(h("line", { x1: X(x1), y1: Y(y1), x2: X(x2), y2: Y(y2), stroke: css("--grid") }));
  svg.append(h("circle", { cx: c, cy: c, r: k, fill: css("--page"), stroke: css("--axis") }));
  svg.append(h("text", { x: c, y: c + 4, "text-anchor": "middle" }, "zayıf"));
  const ph = [[-2.6, -1.1, 1], [-1.1, -2.6, 2], [1.1, -2.6, 3], [2.6, -1.1, 4], [2.6, 1.1, 5], [1.1, 2.6, 6], [-1.1, 2.6, 7], [-2.6, 1.1, 8]];
  for (const [a, b, n] of ph) svg.append(h("text", { x: X(a), y: Y(b) + 5, "text-anchor": "middle", class: "ink", "font-size": 14 }, String(n)));
  svg.append(h("text", { x: c, y: 16, "text-anchor": "middle" }, "Batı Pasifik"));
  svg.append(h("text", { x: c, y: S - 6, "text-anchor": "middle" }, "Hint Okyanusu"));
  svg.append(h("text", { x: 10, y: c - 8, "text-anchor": "start" }, "Batı Yarımküre"));
  svg.append(h("text", { x: 10, y: c + 8, "text-anchor": "start" }, "ve Afrika"));
  svg.append(h("text", { x: S - 10, y: c - 8, "text-anchor": "end" }, "Denizcil"));
  svg.append(h("text", { x: S - 10, y: c + 8, "text-anchor": "end" }, "Kıta"));
  const clip = (v) => Math.max(-R, Math.min(R, v));
  const obs = s.observed, ext = s.extrapolated;
  svg.append(h("polyline", { points: obs.map((p) => `${X(clip(p.x))},${Y(clip(p.y))}`).join(" "), fill: "none", stroke: css("--series-1"), "stroke-width": 2, "stroke-linejoin": "round" }));
  if (obs.length && ext.length) {
    const e = [obs[obs.length - 1], ...ext];
    svg.append(h("polyline", { points: e.map((p) => `${X(clip(p.x))},${Y(clip(p.y))}`).join(" "), fill: "none", stroke: css("--series-2"), "stroke-width": 2, "stroke-dasharray": "4 4" }));
  }
  if (obs.length) {
    const f = obs[0], l = obs[obs.length - 1];
    svg.append(h("text", { x: X(clip(f.x)) + 6, y: Y(clip(f.y)) - 6 }, dShort(f.date)));
    svg.append(h("circle", { cx: X(clip(l.x)), cy: Y(clip(l.y)), r: 5, fill: css("--series-1"), stroke: css("--surface-1"), "stroke-width": 2 }));
    svg.append(h("text", { x: X(clip(l.x)) + 8, y: Y(clip(l.y)) + 14, class: "ink" }, dShort(l.date)));
  }
  for (const p of [...obs.map((q) => ({ ...q, src: "gözlem" })), ...ext.map((q) => ({ ...q, src: "ekstrapolasyon" }))]) {
    const hc = h("circle", { cx: X(clip(p.x)), cy: Y(clip(p.y)), r: 7, fill: "transparent" });
    hc.addEventListener("mousemove", (ev) => showTip(ev, `<b>${dLong(p.date)}</b> (${p.src})<br>Faz ${p.phase} · genlik ${num(p.amp, 2)}<br>RMM1 ${num(p.x, 2)} · RMM2 ${num(p.y, 2)}`));
    hc.addEventListener("mouseleave", hideTip);
    svg.append(hc);
  }
  el.append(svg);
  const lg = hh("div", { class: "legend" }); el.append(lg);
  legend(lg, [{ type: "line", color: css("--series-1"), label: "Gözlem (BoM RMM)" }, { type: "line", color: css("--series-2"), label: "Ekstrapolasyon (15 gün)" }]);
}

// ---------------- bölge ısı tablosu ----------------
function pointsHeat(rep) {
  const days = rep.days.filter((d) => d.ens && d.ens.p_snow_point && d.source === "ensemble");
  const el = $("points-heat");
  if (!days.length) { el.textContent = "Ensemble verisi yok."; return; }
  const head = days.map((d) => `<th>${dShort(d.date)}</th>`).join("");
  const rows = rep.points.map((p) => `<tr><td>${esc(p.name)}</td>` + days.map((d) => {
    const v = d.ens.p_snow_point[p.key] || 0;
    return heatCell(v, `${p.name} · ${dLong(d.date)} · ${pct(v)}`);
  }).join("") + "</tr>").join("");
  el.innerHTML = `<table class="heat"><thead><tr><th>Bölge</th>${head}</tr></thead><tbody>${rows}</tbody></table>`;
}

// ---------------- bloklama ----------------
function heatCell(v, title) {
  const i = Math.min(SEQ.length - 1, Math.round(v * (SEQ.length - 1)));
  const bg = v < 0.02 ? "transparent" : SEQ[i];
  const fg = v < 0.02 ? "var(--text-secondary)" : i >= 6 ? "#ffffff" : "#0b0b0b";
  return `<td class="c" style="background:${bg};color:${fg}" title="${esc(title)}">${pct(v)}</td>`;
}
function blockChart(rep) {
  const el = $("block-chart"); el.innerHTML = "";
  const days = rep.days.filter((d) => d.block);
  if (!days.length) { el.innerHTML = '<p class="muted small">Bloklama verisi alınamadı.</p>'; return; }
  const names = [...new Set(days.flatMap((d) => Object.keys(d.block.models || {})))];
  const colors = [css("--series-1"), css("--series-2")];
  const series = names.map((n, i) => ({ name: n, color: colors[i % 2], pts: days.filter((d) => d.block.models[n] != null).map((d) => ({ date: d.date, v: 100 * d.block.models[n] })) }));
  legend($("block-legend"), series.map((s) => ({ type: "line", color: s.color, label: s.name + " (% üye)" })));
  lineChart(el, { xDates: days.map((d) => d.date), yLabel: "Blok görülen üye oranı (%)", height: 200, series, refs: [{ v: 0, label: "%0" }] });
}
function blockHov(rep) {
  const el = $("block-hov");
  const days = rep.days.filter((d) => d.block);
  if (!days.length) { el.textContent = ""; return; }
  const lons = Object.keys(days[0].block.p_lon).map(Number).sort((a, b) => b - a);
  const head = days.map((d) => `<th>${dShort(d.date)}</th>`).join("");
  const rows = lons.map((lon) => `<tr><td>${lon}°D</td>` + days.map((d) => heatCell(d.block.p_lon[lon] || 0, `${lon}°D · ${dLong(d.date)} · ${pct(d.block.p_lon[lon] || 0)}`)).join("") + "</tr>").join("");
  el.innerHTML = `<table class="heat"><thead><tr><th>Boylam</th>${head}</tr></thead><tbody>${rows}</tbody></table>`;
}

// ---------------- kutup dinamiği ----------------
const pctFmt = (x) => `%${Math.round(x)}`;
function polarCharts(rep) {
  const el = $("polar-charts"); el.innerHTML = "";
  const P = rep.polar || {};
  const cfg = [
    ["ecmwf_ifs025", "ECMWF ENS · 10 hPa · 15 gün", "p_ssw", "SSW (rüzgar < 0)"],
    ["gfs05", "GEFS · 50 hPa · 35 gün", "p_reversal", "Rüzgar ters dönüşü"],
  ];
  let any = false;
  for (const [code, title, k3, l3] of cfg) {
    const recs = P[code];
    if (!recs || !recs.length) continue;
    any = true;
    const wrap = hh("div", { class: "chart" }, `<div class="meta" style="margin:8px 0 4px"><b class="ink">${title}</b></div>`);
    el.append(wrap);
    const lg = hh("div", { class: "legend" }); wrap.append(lg);
    const series = [
      { name: "Bölünme", color: css("--series-1"), pts: recs.map((r) => ({ date: r.date, v: 100 * r.p_split })) },
      { name: "Kayma", color: css("--series-2"), pts: recs.map((r) => ({ date: r.date, v: 100 * r.p_displace })) },
      { name: l3, color: css("--series-3"), pts: recs.map((r) => ({ date: r.date, v: 100 * (r[k3] || 0) })) },
    ];
    legend(lg, series.map((s) => ({ type: "line", color: s.color, label: s.name })));
    lineChart(wrap, { xDates: recs.map((r) => r.date), yLabel: title, height: 160, series, fmt: pctFmt, yMin: 0, yMax: 40 });
  }
  if (!any) el.innerHTML = '<p class="muted small">Vorteks ensemble verisi alınamadı.</p>';
}
function outbreakCharts(rep) {
  const ob = rep.outbreak;
  const el = $("ob-chart"); el.innerHTML = ""; $("sh-chart").innerHTML = "";
  if (!ob || !ob.days.length) { el.innerHTML = '<p class="muted small">Veri alınamadı.</p>'; $("ob-events").textContent = ""; return; }
  const d = ob.days;
  const series = [
    { name: "Kırım / KD kapısı", color: css("--series-1"), pts: d.map((r) => ({ date: r.date, v: 100 * r.p_ne })) },
    { name: "Balkan kapısı", color: css("--series-2"), pts: d.map((r) => ({ date: r.date, v: 100 * r.p_nw })) },
    { name: "Türkiye'ye ulaşma", color: css("--series-3"), pts: d.map((r) => ({ date: r.date, v: 100 * r.p_reach })) },
  ];
  legend($("ob-legend"), series.map((s) => ({ type: "line", color: s.color, label: s.name })));
  lineChart(el, { xDates: d.map((r) => r.date), yLabel: "Soğuk hava boşalması olasılığı", height: 190, series, fmt: pctFmt, yMin: 0, yMax: 40 });
  $("ob-events").innerHTML = ob.events.length
    ? "<b>Tespit edilen olaylar:</b><ul class='events'>" + ob.events.map((e) => `<li>${esc(e.kind)}: ${dShort(e.start)}–${dShort(e.end)} · kapı ${pct(e.p_gate)} · Türkiye'ye ulaşma ${pct(e.p_reach)} · kaynak ${esc(e.source)} (${num(e.source_t850, 0)}°C)</li>`).join("") + "</ul>"
    : "35 günlük ufukta %25 eşiğini aşan soğuk hava boşalması yok.";
  const sh = [
    { name: "Merkez (50°K 95°D)", color: css("--series-1"), pts: d.map((r) => ({ date: r.date, v: r.sh_center })) },
    { name: "Batı uzantısı (50°K 50°D)", color: css("--series-2"), pts: d.map((r) => ({ date: r.date, v: r.sh_west })) },
  ];
  legend($("sh-legend"), [...sh.map((s) => ({ type: "line", color: s.color, label: s.name })), { type: "line", dash: true, color: css("--text-secondary"), label: "1035 hPa" }]);
  lineChart($("sh-chart"), { xDates: d.map((r) => r.date), yLabel: "Sibirya yüksek basıncı (hPa)", height: 170, series: sh, refs: [{ v: 1035, label: "1035 hPa" }], fmt: (x) => num(x, 0) + " hPa" });
}

// ---------------- yöntem ----------------
function methodBlock(rep) {
  $("method").innerHTML = rep.method.map((m) => `<li>${esc(m)}</li>`).join("");
  const c = rep.climatology;
  if (!c || !c.monthly) { $("clim").innerHTML = ""; return; }
  const monthName = { 11: "Kasım", 12: "Aralık", 1: "Ocak", 2: "Şubat", 3: "Mart" };
  let html = `<h2 style="margin-top:14px">İstanbul kar klimatolojisi</h2><p class="muted small">Kaynak: ${esc(c.source)}. Yılda ortalama ${num(c.snow_days_per_year, 1)} kar günü (≥1 cm, 4 noktadan herhangi birinde).` +
    (c.approximate ? " <b>ERA5 arşivine ulaşılamadığı için değerler yaklaşıktır; çarpanlar literatür tabanlı varsayılandır.</b>" : "") + `</p>`;
  html += `<div class="table-wrap"><table><thead><tr><th>Ay (ortası)</th>${[11, 12, 1, 2, 3].map((m) => `<th>${monthName[m]}</th>`).join("")}</tr></thead><tbody><tr><td>Günlük kar olasılığı</td>${[11, 12, 1, 2, 3].map((m) => `<td>${pct(c.monthly[m])}</td>`).join("")}</tr></tbody></table></div>`;
  const liftRow = (name, arr) => arr ? `<tr><td>${name}</td>${arr.map((b) => `<td title="n=${b.n} gün, ${b.events} kar günü">${num(b.lift, 2)}×</td>`).join("")}</tr>` : "";
  if (c.ao_lifts) {
    html += `<div class="table-wrap"><table><thead><tr><th>Koşullu çarpan (Kas–Mar)</th>${c.ao_lifts.map((b) => `<th>${esc(b.label)}</th>`).join("")}</tr></thead><tbody>${liftRow("AO", c.ao_lifts)}${liftRow("NAO", c.nao_lifts)}</tbody></table></div>`;
  }
  if (c.mjo_lifts) {
    const keys = ["1", "2", "3", "4", "5", "6", "7", "8", "zayif"];
    html += `<div class="table-wrap"><table><thead><tr><th>MJO fazından 8–16 gün sonra</th>${keys.map((k) => `<th>${k === "zayif" ? "Zayıf" : "Faz " + k}</th>`).join("")}</tr></thead><tbody><tr><td>Kar günü çarpanı</td>${keys.map((k) => c.mjo_lifts[k] ? `<td title="n=${c.mjo_lifts[k].n} gün">${num(c.mjo_lifts[k].lift, 2)}×</td>` : "<td>–</td>").join("")}</tr></tbody></table></div>`;
  }
  $("clim").innerHTML = html;
}

matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => LAST && render(LAST));
let lastW = innerWidth, rT = null;
addEventListener("resize", () => {
  if (Math.abs(innerWidth - lastW) < 40) return;   // telefonda kaydırırken adres çubuğu yüksekliği değişir: yoksay
  lastW = innerWidth; clearTimeout(rT); rT = setTimeout(() => LAST && render(LAST), 200);
});
if (STATIC) {
  $("refresh").textContent = "Yeniden yükle";
  $("loading").textContent = "Rapor yükleniyor…";
}
load();
