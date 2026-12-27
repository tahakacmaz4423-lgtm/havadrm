// Node 18+ ile proje kökünde çalıştırılır. 35 günlük deneysel raporun ayrı bölümü; gerçek kayıttan üretilmiş metinle.
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const G = require("../uygulama/gunluk35.js");
const metin = fs.readFileSync("ornek/gunluk35/bugun/2026-12-27_1240Z.txt", "utf8"), bolum = [];
metin.split("\n").forEach((x, i, L) => { if (i && !L[i - 1].trim() && x.trim()) bolum.push({ ad: x, satir: [] }); else if (bolum.length && x.trim()) bolum.at(-1).satir.push(x); });
const d = { sema: 1, gun: "2026-12-27", uretim: "2026-12-27T21:55+03:00", kesim: "2026-12-27T18:50:00+00:00", tam: true, ozet: bolum[0].satir, bolum, gecmis: { n: 1, ilk: "2026-12-27" } };
const h = G.html(d, "2026-12-27");
const duz = (x) => x.replace(/<[^>]+>/g, "\n").replace(/&#39;/g, "'").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"');
assert(h.includes("Deneme raporu") && h.includes("ana tahmininden ayrı") && h.includes("27 Aralık") && h.includes("21:55") && !h.includes("Bugünün raporu henüz yok") && !h.includes("rapor eksik"));
assert(h.indexOf("g35o") < h.indexOf("Meteorolojik değerlendirme") && h.indexOf("Meteorolojik değerlendirme") < h.indexOf("Gün gün") && h.indexOf("Gün gün") < h.indexOf("Teknik bölümler"));
const S = duz(h).replace(/\s+/g, "");                                             // hiçbir satır kaybolmaz
for (const b of bolum) for (const x of b.satir) if (!x.startsWith("Günler ve dönemler")) for (const p of x.replace(/^•\s*/, "").split(/:\s/)) assert(S.includes(p.replace(/\s+/g, "")), p);
assert(G.html(d, "2026-12-28").includes("Bugünün raporu henüz yok. Bu, 27 Aralık raporudur.") && G.html({ ...d, tam: false }, d.gun).includes("rapor eksik"));
const kotu = G.html({ ...d, ozet: ['<img src=x onerror=alert(1)>'], bolum: [{ ad: "<b>X", satir: ["• <i>a</i>: <script>", "• K: x"] }] }, d.gun);
assert(!/<img|<script|<i>a|<b>X/.test(kotu));
for (const x of [null, {}, { ...d, sema: 2 }, { ...d, bolum: [{ ad: "x" }] }, { ...d, gun: "<b>" }]) assert(G.html(x).includes("henüz yok ya da okunamadı") && !G.gecerli(x));
// uygulamadaki yeri: ayrı sekme, ayrı belge, kendi hata işleyicisi
const app = fs.readFileSync("uygulama/app.js", "utf8"), sayfa = fs.readFileSync("uygulama/index.html", "utf8");
assert(/db\.doc\("gunluk35\/rapor"\)\.onSnapshot\(.*GUNLUK35\.geldi.*\(\) => \{ \/\*/.test(app) && !/const M = \{[^}]*gunluk35/.test(app));
assert(sayfa.includes('data-b="gunluk35" id="g35b" hidden') && sayfa.includes('data-k="gunluk35" id="g35" hidden') && sayfa.indexOf("gunluk35.js") < sayfa.indexOf('"app.js"'));
const E = { g35: {}, g35b: {} }, ctx = vm.createContext({ document: { getElementById: (i) => E[i] }, Date, Intl });
vm.runInContext(fs.readFileSync("uygulama/gunluk35.js", "utf8") + ";GUNLUK35.geldi(null)", ctx); assert(E.g35b.hidden === true);
ctx.d = d; vm.runInContext("GUNLUK35.geldi(d)", ctx); assert(E.g35b.hidden === false && E.g35.innerHTML.includes("35 günlük rapor"));
console.log("35 günlük deneme bölümü: ayrı belge, sıra, eksik ve eski rapor, metin güvenliği geçti.");
