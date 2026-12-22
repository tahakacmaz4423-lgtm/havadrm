{
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const TZ = "Europe/Istanbul";
const fmt = (o) => new Intl.DateTimeFormat("tr-TR", { timeZone: TZ, ...o });
const fClock = fmt({ hour: "2-digit", minute: "2-digit" }), fDay = fmt({ weekday: "long", day: "numeric", month: "long" });
const saat = (d) => fClock.format(d), gunAdi = (d) => fDay.format(d);
const tarih = (iso, o = { day: "numeric", month: "long" }) => new Intl.DateTimeFormat("tr-TR", { timeZone: "UTC", ...o }).format(new Date(iso + "T12:00:00Z"));
const pct = (x) => "%" + Math.round(100 * x);
const num = (x, n = 1) => x.toFixed(n).replace(".", ",").replace("-", "−");
const COL = ["#2f86b5", "#46b1dd", "#7ddbe6", "#c8f1b4", "#ffe27a", "#ffae4d", "#ff7259", "#ea4b93"];
const LABEL = ["0,1", "0,3", "0,8", "2", "4", "8", "16", "32+ mm/sa"];
// Uygulamadaki güncelleme görevlerinin kimlikleri meta/ayar belgesinden okunur
const D = { info: null, past: null, sim: null, hourly: null, snow: null, hist: [], ayar: null, mr: null, mk: null };
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* yok say */ } } };
let ilce = store.get("ilce") || "fatih", hepsi = false, frames = [], fi = 0, timer = null, secili = null, bekle = 0;

// --- sekmeler ---------------------------------------------------------------
const TABS = ["simdi", "radar", "kar", "takip"];
const tab = () => (TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "simdi");
function goster() {
  const t = tab();
  for (const k of TABS) $("s-" + k).hidden = k !== t;
  for (const a of document.querySelectorAll("nav a")) a.hash.slice(1) === t ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  if (t !== "radar") dur();
  $("ilce").style.visibility = t === "simdi" || t === "radar" ? "" : "hidden";
  durum();
  scrollTo(0, 0);
}
addEventListener("hashchange", goster);

// --- veri yaşı ve uyarılar ----------------------------------------------------
const yas = (iso) => (Date.now() - new Date(iso)) / 60000;
const yasTxt = (m) => (m < 1.5 ? "az önce" : m < 90 ? Math.round(m) + " dk önce" : m < 2880 ? Math.round(m / 60) + " saat önce" : Math.round(m / 1440) + " gün önce");
function durum() {
  const t = tab(), kar = t === "kar" || t === "takip";
  const doc = kar ? D.snow : t === "radar" ? D.info : D.hourly;
  const ref = doc && (t === "radar" ? doc.radar_time : doc.generated);
  if (bekle) $("durum").textContent = "Güncelleme başladı; yeni veriler 2–5 dakika içinde kendiliğinden gelir.";
  else if (!ref) $("durum").textContent = "Henüz veri yok.";
  else $("durum").textContent = (t === "radar" ? "Radar görüntüsü " : "Son güncelleme ") + saat(new Date(ref)) + " (" + yasTxt(yas(ref)) + ")";
  const w = [];
  if (ref && !kar && yas(ref) > 75) w.push(t === "radar" ? "Bu radar görüntüsü eski. Güncel durum için Güncelle'ye bas." : "Saatlik tahmin eski; radar payı artık geçerli değil. Güncelle'ye bas.");
  if (ref && kar && yas(ref) > 26 * 60) w.push("Kar raporu bir günden eski.");
  const eski = w.length > 0, m = kar ? D.mk : D.mr;
  if (m && m.errors && m.errors.length) w.push("Eksik veri: " + m.errors.map((e) => e.split(":")[0]).filter((x, i, a) => a.indexOf(x) === i).join(", ") + ".");
  $("uyari").hidden = !w.length;
  $("uyari").className = "warn" + (eski ? "" : " hafif");
  $("uyari").textContent = w.join(" ");
}
setInterval(durum, 30000);

// --- şimdi ---------------------------------------------------------------------
function simdi() {
  const h = D.hourly;
  if (!h) { $("ozet").textContent = "Saatlik tahmin henüz gelmedi"; return; }
  const keys = Object.keys(h.districts);
  if (!keys.includes(ilce)) ilce = keys[0];
  const sel = $("ilce"), order = keys.sort((a, b) => h.districts[a].name.localeCompare(h.districts[b].name, "tr"));
  if (sel.dataset.k !== order.join()) { sel.dataset.k = order.join(); sel.innerHTML = order.map((k) => `<option value="${esc(k)}">${esc(h.districts[k].name)}</option>`).join(""); }
  sel.value = ilce;
  const x = h.districts[ilce];
  const rows = x.rows.filter((r) => +new Date(r.t) + 3600e3 > Date.now());
  const wet = rows.filter((r) => r.kind !== "yok");
  $("ozet").textContent = x.summary;
  const snow = rows.reduce((a, r) => a + r.snow, 0), mm = rows.reduce((a, r) => a + (r.kind === "yok" ? 0 : r.mm), 0);
  $("ozet2").textContent = (wet.length ? `Önümüzdeki ${rows.length} saatte toplam ${num(mm)} mm yağış, ${wet.length} saatte.` : "") +
    (snow >= 0.5 ? ` Yaklaşık ${num(snow, 0)} cm kar.` : " Kar beklenmiyor.") + ` Kaynak: ${(h.sources || []).join(", ") || "yalnız radar"}${h.radar_time ? " ve ilk 3 saatte radar" : ""}.`;
  const max = Math.max(2, ...rows.map((r) => r.mm));
  let out = "", last = "";
  for (const r of rows.slice(0, hepsi ? 99 : 18)) {
    const d = new Date(r.t), g = gunAdi(d);
    if (g !== last) { out += `<div class="day">${esc(g)}</div>`; last = g; }
    const c = r.kind === "kar" ? "kar" : r.kind === "sulu kar" ? "sulu" : "";
    const w = r.kind === "yok" ? 0 : Math.max(3, 62 * r.mm / max);
    const lab = r.kind === "yok" ? "yağış yok" : r.kind === "kar" ? `kar ${num(r.mm)} cm` : `${r.kind} ${num(r.mm)} mm`;
    out += `<div class="hour"><b>${saat(d)}</b><div class="bar ${c}"><i style="width:${w}%"></i><span>${esc(lab)}</span></div><span class="num">${pct(r.p)}</span><span class="num soft">${r.temp == null ? "" : Math.round(r.temp) + "°"}</span></div>`;
  }
  $("saatler").innerHTML = out;
  $("hepsi").hidden = rows.length <= 18;
  $("hepsi").textContent = hepsi ? "Daha az göster" : `${rows.length} saatin tamamını göster`;
}
$("hepsi").onclick = () => { hepsi = !hepsi; simdi(); };
$("ilce").onchange = (e) => { ilce = e.target.value; store.set("ilce", ilce); simdi(); radarUst(); radarIlce(); };

// --- radar -----------------------------------------------------------------------
$("rland").innerHTML = `<path d="${MAP_RADAR.d}" fill="var(--land)" stroke="var(--line)" stroke-width="1.2"/>`;
$("skala").innerHTML = COL.map((c, i) => `<span style="--c:${c}">${LABEL[i]}</span>`).join("");
const RGB = COL.map((c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)));
async function coz(b64) {
  const im = new Image();
  im.src = "data:image/png;base64," + b64;
  await im.decode();
  const c = document.createElement("canvas"); c.width = im.width; c.height = im.height;
  const x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(im, 0, 0);
  const d = x.getImageData(0, 0, c.width, c.height);
  for (let i = 0; i < d.data.length; i += 4) {
    const v = d.data[i];
    if (!v) d.data[i + 3] = 0;
    else { const k = RGB[Math.min(v, 8) - 1]; d.data[i] = k[0]; d.data[i + 1] = k[1]; d.data[i + 2] = k[2]; d.data[i + 3] = 235; }
  }
  x.putImageData(d, 0, 0);
  return c;
}
let yukle = 0;
async function kareler() {
  if (!D.past || !D.sim || !D.info) return;
  const no = ++yukle, t0 = new Date(D.info.radar_time);
  const src = [...D.past.frames.map((f) => ({ t: new Date(f.t), png: f.png, sim: false })), ...D.sim.frames.map((f) => ({ t: new Date(+t0 + f.m * 60000), png: f.png, sim: true, m: f.m }))];
  const out = await Promise.all(src.map(async (f) => ({ ...f, c: await coz(f.png) })));
  if (no !== yukle) return;
  frames = out;
  $("kare").max = frames.length - 1;
  fi = D.past.frames.length - 1;
  ciz();
}
function ciz() {
  const f = frames[fi]; if (!f) return;
  const x = $("rcan").getContext("2d");
  x.clearRect(0, 0, 504, 504); x.imageSmoothingEnabled = f.sim; x.drawImage(f.c, 0, 0, 504, 504);
  $("kare").value = fi;
  $("stamp").className = "stamp" + (f.sim ? " sim" : "");
  $("stamp").innerHTML = `<b>${saat(f.t)}</b>${f.sim ? `simülasyon, +${f.m} dk` : "radar gözlemi"}`;
}
const dur = () => { clearInterval(timer); timer = null; $("oynat").textContent = "Oynat"; };
$("oynat").onclick = () => { if (timer) return dur(); $("oynat").textContent = "Durdur"; timer = setInterval(() => { fi = (fi + 1) % frames.length; ciz(); }, 420); };
$("kare").oninput = (e) => { dur(); fi = +e.target.value; ciz(); };
// Azimutal eşit uzaklık (radar merkezli), sunucudaki to_xy ile aynı
function xy(lat, lon) {
  const i = D.info, R = Math.PI / 180, p0 = i.origin[0] * R, p = lat * R, l = (lon - i.origin[1]) * R;
  const c = Math.acos(Math.min(1, Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(l))), k = 6371 * (c > 1e-9 ? c / Math.sin(c) : 1);
  return [360 + k * Math.cos(p) * Math.sin(l) / i.km_per_px - i.offset_px[0], 360 - k * (Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(l)) / i.km_per_px - i.offset_px[1]];
}
const SEHIR = [["Edirne", 41.68, 26.56], ["Tekirdağ", 40.98, 27.51], ["Bursa", 40.19, 29.06], ["İzmit", 40.77, 29.94], ["Zonguldak", 41.45, 31.79], ["Balıkesir", 39.65, 27.88]];
function radarUst() {
  if (!D.info) return;
  let s = SEHIR.map(([n, a, b]) => { const [x, y] = xy(a, b); return x < 20 || x > 470 || y > 495 ? "" : `<circle cx="${x}" cy="${y}" r="2.5" fill="#fff"/><text x="${x + 6}" y="${y + 5}" style="font-weight:500;font-size:14px">${n}</text>`; }).join("");
  const d = D.hourly && D.hourly.districts[ilce];
  if (d) { const [x, y] = xy(d.lat, d.lon); s += `<circle cx="${x}" cy="${y}" r="7" fill="none" stroke="#ff6a94" stroke-width="3"/><text x="${x + 11}" y="${y - 8}">${esc(d.name)}</text>`; }
  const i = D.info;
  if (i.toward != null) { const [x, y] = [452, 452], a = i.toward; s += `<g transform="translate(${x} ${y})"><circle r="34" fill="var(--deep)"/><path transform="rotate(${a})" d="M0-22 9 4H3V20H-3V4H-9Z" fill="#fff"/></g><text x="${x}" y="${y + 50}" text-anchor="middle" style="font-size:14px">${esc(i.speed)} km/sa</text>`; }
  $("rtop").innerHTML = s;
}
function radarIlce() {
  const h = D.hourly; if (!h || !D.info) return;
  const t0 = +new Date(D.info.radar_time);
  $("rilce").innerHTML = Object.entries(h.districts).filter(([, v]) => v.nowcast).map(([k, v]) => {
    const n = v.nowcast, wet = (r) => r.r >= 0.1 && r.p >= 0.3, a = n.findIndex(wet);
    let t = "3 saat içinde yağış görünmüyor";
    if (a >= 0) { const e = n.findIndex((r, i) => i > a && !wet(r)), mx = Math.max(...n.map((r) => r.r)); t = (a === 0 ? "yağış var" : saat(new Date(t0 + n[a].m * 60000)) + " civarı başlıyor") + (e > 0 ? ", " + saat(new Date(t0 + n[e].m * 60000)) + " civarı bitiyor" : ", sürüyor") + `, en çok ${num(mx)} mm/sa`; }
    return { k, a: a < 0 ? 99 : a, html: `<li><b>${esc(v.name)}</b>: <span class="soft">${esc(t)}</span></li>` };
  }).sort((p, q) => (q.k === ilce) - (p.k === ilce) || p.a - q.a).map((r) => r.html).join("");
}
function radar() {
  const i = D.info;
  if (!i) { $("ryorum").innerHTML = "<li>Radar verisi henüz gelmedi.</li>"; return; }
  $("ryorum").innerHTML = i.lines.map((l) => `<li>${esc(l)}</li>`).join("") + (i.upstream ? `<li>Bundan sonra İstanbul'un ${esc(i.upstream.dir)} tarafını izle: 2 saat içinde gelecek yağış şu an yaklaşık ${esc(i.upstream.km)} km uzakta olmalı.</li>` : "");
  $("rbasari").textContent = i.checks && i.checks.length ? "Bugünkü radarla sınadım: " + i.checks.map((c) => `${c.lead} dakika öncesinden yapılan simülasyon ${pct(c.csi)} örtüştü (yağış yerinde kalsa ${pct(c.persistence)})`).join("; ") + "." : "Radarda sınama yapacak kadar yağış yok.";
  radarUst(); radarIlce();
}

// --- kar -------------------------------------------------------------------------
function kar() {
  const s = D.snow;
  if (!s) { $("hukum").textContent = "Kar raporu henüz gelmedi"; $("t-baslik").textContent = "Takip rehberi kar raporuyla birlikte gelecek"; return; }
  const c = s.commentary, days = s.days, ix = Object.fromEntries((c.index || []).map((x) => [x.date, x]));
  const cut = c.verdict.indexOf(". ") + 1;
  $("hukum").textContent = cut ? c.verdict.slice(0, cut) : c.verdict;
  $("hukum2").textContent = cut ? c.verdict.slice(cut).trim() : "";
  const win = (d) => (c.windows || []).some((w) => d >= w.start && d <= w.end);
  const top = Math.max(0.25, ...days.map((d) => Math.max(d.p, d.base))) * 1.08;
  $("grafik").innerHTML = days.map((d) => `<button data-d="${esc(d.date)}" class="${win(d.date) ? "win" : ""} ${d.source === "rejim" ? "none" : ""}" aria-label="${esc(tarih(d.date))}, ${pct(d.p)}"><i style="height:${100 * d.p / top}%"></i><u style="bottom:${100 * d.base / top}%"></u></button>`).join("");
  const n = days.length;
  $("eksen").innerHTML = [0, Math.floor(n / 3), Math.floor(2 * n / 3), n - 1].map((i) => `<span>${esc(tarih(days[i].date, { day: "numeric", month: "short" }))}</span>`).join("");
  if (!days.some((d) => d.date === secili)) secili = (c.windows && c.windows.length ? c.windows[0].peak : days.reduce((a, d) => (d.source !== "rejim" && d.p > a.p ? d : a), days[0]).date);
  for (const b of $("grafik").children) b.onclick = () => { secili = b.dataset.d; gun(ix); };
  gun(ix);
  $("pencere").innerHTML = (c.windows || []).map((w) => `<h2>${esc(tarih(w.start))} – ${esc(tarih(w.end))}: ${esc(w.strength)}</h2><p>${esc(w.text)}</p>`).join("");
  $("paragraf").innerHTML = (c.paragraphs || []).map((p) => { const i = p.indexOf(":"); return `<details><summary>${esc(p.slice(0, i))}</summary><p>${esc(p.slice(i + 1).trim())}</p></details>`; }).join("");
  $("sinyal").innerHTML = (s.signals || []).map((x) => `<details><summary>${esc(x.title)}: ${esc(x.status)}</summary><p>${esc(x.text)}</p></details>`).join("");
  // dünden bugüne
  const gen = s.generated.slice(0, 10), old = D.hist.filter((h) => h.date < gen).sort((a, b) => (a.date < b.date ? 1 : -1))[0];
  let t = "";
  if (old) {
    const ds = days.filter((d) => old.p[d.date] != null && d.source !== "rejim").map((d) => ({ d: d.date, x: d.p - old.p[d.date], a: old.p[d.date], b: d.p })).sort((a, b) => Math.abs(b.x) - Math.abs(a.x))[0];
    t = ds && Math.abs(ds.x) >= 0.05 ? `${tarih(old.date)} raporuna göre en büyük değişim ${tarih(ds.d)}: ${pct(ds.a)} → ${pct(ds.b)}.` : `${tarih(old.date)} raporuna göre belirgin değişim yok.`;
  }
  $("degisim").textContent = t;
  takip();
}
function gun(ix) {
  const d = D.snow.days.find((x) => x.date === secili); if (!d) return;
  for (const b of $("grafik").children) b.setAttribute("aria-pressed", b.dataset.d === secili);
  const r = d.base > 0.005 ? d.p / d.base : null;
  $("gun").innerHTML = `<b>${esc(tarih(d.date, { weekday: "long", day: "numeric", month: "long" }))}</b>` +
    (d.source === "rejim" ? `<p class="soft">Bu gün için model verisi yok. Normali ${pct(d.base)}.</p>` :
      `<strong>${pct(d.p)}</strong><p>Bu tarihin normali ${pct(d.base)}${r ? `, yani normalin ${num(r)} katı` : ""}. Güven: ${esc(d.confidence.toLowerCase())}.</p>` +
      `<p class="soft">${Object.entries(d.models || {}).map(([k, v]) => `${esc(k)} ${pct(v)}`).join(", ")}${d.t850 != null ? `; 1500 m'de en düşük ${num(d.t850)}°C` : ""}</p>` +
      (d.reasons || []).slice(0, 5).map((x) => `<p class="small">${esc(x.t)}</p>`).join(""));
}

// --- takip -------------------------------------------------------------------------
const LCC = (() => { const r = Math.PI / 180, p1 = 45 * r, p2 = 70 * r, p0 = 55 * r, q = (p) => Math.tan(Math.PI / 4 + p / 2), n = Math.log(Math.cos(p1) / Math.cos(p2)) / Math.log(q(p2) / q(p1)), F = Math.cos(p1) * q(p1) ** n / n, r0 = F / q(p0) ** n;
  return (lat, lon) => { const o = F / q(lat * r) ** n, th = n * (lon - 40) * r; return [1000 * o * Math.sin(th), -1000 * (r0 - o * Math.cos(th))]; }; })();
const CLS = { tamam: "tamam", "yaklaşıyor": "yakin", uzak: "uzak", "veri yok": "yok" };
// yakın noktalar üst üste binmesin
const KAY = { istanbul: [-34, 34], karadeniz: [8, 14], kirim: [14, -8], balkan: [-18, -10] };
const FILL = { tamam: "#ff6a94", yakin: "#8fd3ff", uzak: "#0b2a45", yok: "none" };
function takip() {
  const w = D.snow.watch; $("t-baslik").textContent = w.text;
  $("tmap").innerHTML = `<path d="${MAP_WIDE.d}" fill="var(--land)" stroke="var(--line)" stroke-width="1.5"/>` + w.steps.map((s, i) => {
    const o = KAY[s.key] || [0, 0], [a, b] = LCC(s.lat, s.lon), x = a + o[0], y = b + o[1], c = CLS[s.state], f = s.key === w.focus;
    return (f ? `<circle cx="${x}" cy="${y}" r="42" fill="none" stroke="#fff" stroke-width="5"/>` : "") + `<circle cx="${x}" cy="${y}" r="27" fill="${FILL[c]}" stroke="#fff" stroke-width="3"/><text x="${x}" y="${y + 10}" text-anchor="middle" style="font-size:29px;stroke:none;fill:${c === "tamam" || c === "yakin" ? "#052033" : "#fff"}">${i + 1}</text>`;
  }).join("");
  $("adim").innerHTML = w.steps.map((s, i) => `<div class="step"><span class="dot ${CLS[s.state]}">${i + 1}</span><div><h3>${esc(s.name)}</h3><p><b>${esc(s.state === "tamam" ? "Koşul oluştu" : s.state === "yaklaşıyor" ? "Yaklaşıyor" : s.state === "uzak" ? "Uzak" : "Veri yok")}.</b> ${esc(s.now)}</p><p class="soft">${esc(s.when)}: ${esc(s.need)}. ${esc(s.why)}</p></div></div>`).join("");
}

// --- veri bağlantısı -----------------------------------------------------------------
function yeni(k, v) {
  const once = JSON.stringify(D[k]); D[k] = v;
  if (once === JSON.stringify(v)) return;
  if (k === "mr" || k === "mk") { if (bekle && v && +new Date(v.generated) > bekle) { bekle = 0; $("yenile").disabled = false; } }
  if (k === "hourly") { simdi(); radarUst(); radarIlce(); }
  if (k === "info") radar();
  if (k === "past" || k === "sim" || k === "info") kareler();
  if (k === "snow" || k === "hist") kar();
  durum();
}
$("yenile").onclick = async () => {
  const t = tab(), id = D.ayar && (t === "kar" || t === "takip" ? D.ayar.kar : D.ayar.radar);
  const ret = (m) => { $("durum").textContent = m; $("yenile").disabled = false; };
  $("yenile").disabled = true; $("durum").textContent = "Güncelleme isteniyor…";
  const mcp = await claude.use("mcp");
  if (!mcp || !id) return ret("Buradan başlatılamadı. Claude sohbetine “radarı güncelle” yazman yeterli.");
  try {
    await mcp.callTool(D.ayar.sunucu, "fire_trigger", { trigger_id: id });
    bekle = Date.now(); durum();
    setTimeout(() => { if (bekle) { bekle = 0; ret("Yeni veri henüz gelmedi; birazdan tekrar dene."); } }, 8 * 60000);
  } catch (e) { ret("Güncelleme başlatılamadı (" + (e && e.code ? e.code : "hata") + "). Claude sohbetine “radarı güncelle” yazabilirsin."); }
};
goster(); simdi(); radar(); kar();
(async () => {
  const db = await claude.use("db");
  if (!db) { $("durum").textContent = "Veriye ulaşılamadı. Uygulamayı Claude içinde, kendi hesabınla aç."; return; }
  const M = { info: "radar/info", past: "radar/past", sim: "radar/sim", hourly: "forecast/hourly", snow: "forecast/snow", ayar: "meta/ayar", mr: "meta/radar", mk: "meta/kar" };
  const err = () => { $("durum").textContent = "Bağlantı sorunu; birazdan yeniden denenecek."; };
  for (const [k, p] of Object.entries(M)) db.doc(p).onSnapshot((s) => { if (s.exists) yeni(k, s.data()); }, err);
  db.collection("history").orderBy("date", "desc").limit(3).onSnapshot((q) => yeni("hist", q.docs.map((x) => x.data())), err);
})();
}
