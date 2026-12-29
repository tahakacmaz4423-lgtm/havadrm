// Node 18+ ile proje kökünde çalıştırılır. 35 günlük analiz ekranı (7H): kayıtlı iki sabahın belgesiyle; metin güvenliği, eksik veri, iki belgenin önceliği.
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const E = require("../uygulama/ekran35.js");
const oku = (g) => JSON.parse(fs.readFileSync(`ornek/motor7g/${g}.belge.json`, "utf8")), kop = (x) => JSON.parse(JSON.stringify(x));
const duz = (x) => x.replace(/<[^>]+>/g, " ").replace(/&#39;/g, "'").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/\s+/g, " ");
const G = ["2026-11-26", "2026-12-27"], D = Object.fromEntries(G.map((g) => [g, oku(g)]));
for (const g of G) {
  const d = D[g], h = E.html(d, g), t = duz(h), e = d.ekran;
  assert(E.gecerli(d) && !/undefined|NaN|\[object|null/.test(h) && !t.includes("Bugünün analizi henüz yok") && E.html(d, "2027-01-01").includes("Bugünün analizi henüz yok"));
  // istenen on başlık
  for (const x of ["Yapay zekânın bugünkü değerlendirmesi", "35 günün çizelgesi", "Takip edilen sistemler", "Ana senaryo ve alternatif güzergâhlar", "Modeller nerede anlaşamıyor", "Önceki sabahtan bugüne", "Güçlenmesi ya da bozulması için", "İstanbul'da ne olabilir", "Belirsizlikler ve veri eksikleri", "Ayrıntılı bilimsel analiz"]) assert(t.includes(x), x);
  assert(t.includes("Neden sistem yok?") === (g === "2026-12-27"));
  for (const x of [...e.degerlendirme, ...e.belirsizlik, ...e.atmosfer, ...e.istanbul.soz]) assert(t.includes(x.replace(/\s+/g, " ")), x);                  // hiçbir cümle kaybolmaz
  for (const b of d.bolum) for (const x of b.satir) assert(t.includes(x.replace(/^— /, "").replace(/\s+/g, " ")), x);
  // olasılık yalnız ilk iki haftada
  const H = h.split('class="e35h"').slice(1).map((x) => duz(x.split("</p></div>")[0]));
  assert(H.length === 5 && H.slice(0, 2).every((x) => /ulaşma olasılığı/.test(x) && /haftada soğuk \d+ kez geldi/.test(x)) && H.slice(2).every((x) => !/ulaşma olasılığı/.test(x) && /Kanıtlanmamış/.test(x)));
  // çizelge: tablo ile aynı sayılar, eksik gün sıfır değil "yok"
  const T = E.tablo(e, "soguk"), r = T.split("<tr>").slice(2).map((x) => duz(x).trim().split(" ").slice(-3));
  assert(r.length === 35);
  r.forEach((x, i) => ["gefs", "ifs", "aifs"].forEach((m, j) => assert(x[j] === (e.gunluk.soguk[m][i] === null ? "yok" : "%" + e.gunluk.soguk[m][i]))));
  e.kartlar.forEach((k) => { const a = E.ayrinti(e, k), y = duz(a); assert(!/undefined|NaN|\[object|null/.test(a)); for (const s of k.senaryo) assert(y.includes(s.ad)); for (const x of [...k.mekanizma, ...k.izle, ...k.ayrisma, ...k.sinama]) assert(y.includes(x.replace(/\s+/g, " ")), x); });
}
// her lejantta her model bir kez; karın altında soğuğun becerisi yok
for (const g of G) for (const h of [E.html(D[g], g), ...D[g].ekran.kartlar.map((k) => E.ayrinti(D[g].ekran, k))]) for (const x of h.split('class="e35k"').slice(1)) { const L = [...x.split("</p>")[0].matchAll(/<\/i>(\w+)<\/span>/g)].map((y) => y[1]); assert(new Set(L).size === L.length, L.join()); }
{ const f = (tur) => E.html(D[G[1]], G[1], { tur, sec: 3 }).split('class="e35g be">')[1].split("</div>")[0]; assert(f("kar") !== f("soguk") && f("kar").includes("--p:19%") && !f("kar").includes("--p:76%") && f("duzen") !== f("soguk")); }
// eksik hafta: nedeni eksik gün, "kanıtlanmamış" değil
{ const x = kop(D[G[1]]); x.ekran.haftalar[1].olasilik = {}; x.ekran.haftalar[1].olculen.ifs = 6; const t = duz(E.html(x, x.gun).split('class="e35h"')[2]); assert(t.includes("Hafta eksik olduğu için") && t.includes("IFS haftanın 6 gününü") && !t.includes("Kanıtlanmamış") && duz(E.html(x, x.gun)).includes("Veri eksik")); }
// tek kurumun gördüğü işaret; IFS ile AIFS tek kurum
{ const x = kop(D[G[0]]); Object.assign(x.ekran.kartlar[0], { tur: "tek", tek: "ECMWF" }); x.ekran.gunluk.soguk.gefs = Array(35).fill(null); const h = E.html(x, x.gun), t = duz(h); assert(t.includes("Yalnız ECMWF, sessizce izleniyor") && h.includes('data-k35="0"') && !/<i class="" style="grid-column/.test(h) && t.includes("Bu güne yalnız ECMWF bakıyor") && duz(E.ayrinti(x.ekran, x.ekran.kartlar[0])).includes("sessizce izleniyor")); }
// sakin gün: kart yok, yine açıklama var
const s = kop(D["2026-12-27"]); s.ekran.kartlar = []; s.ekran.durum = { tip: "sakin", baslik: "Etkin sistem yok", alt: "Yakından izlenen bir hafta da yok" };
{ const t = duz(E.html(s, s.gun)); assert(t.includes("Neden sistem yok?") && t.includes("Atmosferin genel düzeni") && t.includes("bugünün gözlemi değildir") && t.includes("Bugün izlenen bir sistem ya da hafta yok") && !t.includes("alternatif güzergâhlar")); }
// uzak işaret: ayrıntı düğmesi yok
{ const x = kop(s); x.ekran.kartlar = [{ id: 1, tur: "isaret", ilk: "2027-01-15", son: "2027-01-20", vade: 19, kurum: [], baslik: "Uzak işaret", soz: ["Yalnız GEFS gösteriyor; sessizce izliyorum."] }]; const h = E.html(x, x.gun); assert(h.includes("sessizce izliyorum") && !h.includes("data-k35") && !/undefined|NaN/.test(h)); }
// önceki kayıt yok; yeni koşu yok
{ const x = kop(s); x.ekran.degisim = { gun: null, ayni_kosu: false, L: [], soz: [] }; assert(E.html(x, x.gun).includes("Karşılaştırılacak önceki kayıt yok")); x.ekran.degisim = { gun: "2026-12-26", ayni_kosu: true, L: D["2026-12-27"].ekran.degisim.L, soz: [] }; const h = E.html(x, x.gun); assert(h.includes("yeni koşu yok") && !h.includes("▲ güçlendi")); }
// metin güvenliği: belgedeki her metne işaretleme konur, hiçbiri sayfaya öge olarak geçmez
{ const K = "<img src=x onerror=alert(1)>\"'", bul = (x, y) => (typeof x === "string" ? (/^\d{4}-\d\d-\d\d/.test(x) || ["tip", "tur", "sema"].includes(y) ? x : x + K) : Array.isArray(x) ? x.map((v) => bul(v, y)) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [["uye", "ulasan", "kar", "turkiye"].includes(y) ? k + K : k, bul(v, k)])) : x);
  for (const g of G) { const x = bul(D[g]); x.gun = g; assert(E.gecerli(x)); assert(!/<img/.test(E.html(x, g)) && x.ekran.kartlar.every((k) => !/<img/.test(E.ayrinti(x.ekran, k)))); } }
// sayı yerine metin gelirse öge ya da öznitelik kırılmaz
{ const x = kop(D["2026-12-27"]); const K = '"><script>'; x.ekran.beceri.soguk[3] = K; x.ekran.haftalar[0].olculen.ifs = K; x.ekran.haftalar[0].olasilik.soguk.aralik = K; x.ekran.yakin = K; x.ekran.atmosfer_donem = K; x.ekran.gunluk.soguk.gefs[2] = K; x.ekran.haftalar[0].bant = [K, K]; x.ekran.haftalar[0].olasilik.soguk.gecmis = [K, K]; x.ekran.kartlar[0].id = K; x.ekran.kartlar[0].senaryo[0].pay = K; x.ekran.kartlar[0].ulasan.gefs = [K, 31]; x.ekran.kaynak[0].uye = K; assert(!/<script/.test(E.html(x, x.gun) + E.ayrinti(x.ekran, x.ekran.kartlar[0]))); }
for (const x of [null, {}, { ...D[G[0]], sema: 2 }, { ...D[G[0]], ekran: null }, { ...D[G[0]], gun: "2026-11-27" }, { ...D[G[0]], ekran: { ...D[G[0]].ekran, kartlar: [{ ilk: "x", son: "y" }] } }]) assert(!E.gecerli(x) && E.html(x) === "");
// uygulama: motor belgesi ayrı okunur; eskiyse ya da bozuksa eski rapor kalır
const app = fs.readFileSync("uygulama/app.js", "utf8"), sayfa = fs.readFileSync("uygulama/index.html", "utf8");
assert(/db\.doc\("gunluk35\/motor"\)\.onSnapshot\(.*GUNLUK35\.motorGeldi.*\(\) => \{ \/\*/.test(app) && sayfa.indexOf('"ekran35.js"') > 0 && sayfa.indexOf('"ekran35.js"') < sayfa.indexOf('"gunluk35.js"'));
{ const cagri = [], X = { g35: {}, g35b: {} }, ctx = vm.createContext({ document: { getElementById: (i) => X[i] }, Date, Intl });
  vm.runInContext(fs.readFileSync("uygulama/ekran35.js", "utf8") + fs.readFileSync("uygulama/gunluk35.js", "utf8") + ";var bag = EKRAN35.bagla; globalThis.G35 = GUNLUK35; EKRAN35.bagla = (el, d) => { if (globalThis.kir) throw 1; globalThis.say = (globalThis.say || 0) + 1; el.innerHTML = 'YENİ'; };", ctx);
  const rapor = (gun) => ({ sema: 1, gun, uretim: gun + "T08:00+03:00", kesim: gun + "T05:00:00+00:00", tam: true, ozet: ["Özet"], bolum: [{ ad: "KISA ÖZET", satir: ["Özet"] }] }), m = D["2026-12-27"];
  ctx.G35.geldi(null); assert(X.g35b.hidden === true); ctx.G35.motorGeldi(m); assert(X.g35b.hidden === false && X.g35.innerHTML === "YENİ");
  ctx.G35.geldi(rapor("2026-12-27")); ctx.G35.motorGeldi(kop(m)); assert(X.g35.innerHTML === "YENİ" && ctx.say === 1); ctx.G35.motorGeldi({ ...m, uretim: "x" }); assert(ctx.say === 2); ctx.G35.geldi(rapor("2026-12-28")); assert(X.g35.innerHTML.includes("35 günlük rapor"));
  ctx.G35.geldi(rapor("2026-12-27")); ctx.kir = true; ctx.G35.motorGeldi(m); assert(X.g35.innerHTML.includes("35 günlük rapor") && X.g35b.hidden === false); ctx.G35.motorGeldi(null); assert(X.g35.innerHTML.includes("35 günlük rapor")); }
console.log("35 günlük analiz ekranı: on bölüm, olasılık sınırı, eksik veri, metin güvenliği ve belge önceliği geçti.");
