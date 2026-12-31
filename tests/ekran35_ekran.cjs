// Node 18+ ile proje kökünde çalıştırılır. 35 günlük analiz ekranı (7H): kayıtlı iki sabahın belgesiyle; metin güvenliği, eksik veri, iki belgenin önceliği.
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const E = require("../uygulama/ekran35.js");
const oku = (g) => JSON.parse(fs.readFileSync(`ornek/motor7g/${g}.belge.json`, "utf8")), kop = (x) => JSON.parse(JSON.stringify(x));
const duz = (x) => x.replace(/\u2060/g, "").replace(/<[^>]+>/g, " ").replace(/&#39;/g, "'").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/\s+/g, " ");
const cumle = (x) => String(x).match(/.+?(?:[.!?](?=\s+[A-ZÇĞİÖŞÜ])|$)/g).map((c) => c.trim().replace(/\s+/g, " "));
const G = ["2026-11-26", "2026-12-27"], D = Object.fromEntries(G.map((g) => [g, oku(g)]));
for (const g of G) {
  const d = D[g], h = E.html(d, g), t = duz(h), e = d.ekran;
  assert(E.gecerli(d) && !/undefined|NaN|\[object|null/.test(h) && !t.includes("Bugünün analizi henüz yok") && E.html(d, "2027-01-01").includes("Bugünün analizi henüz yok"));
  // dokuz bölüm ve "Dünden bugüne", bu sırayla; her birinin kendi başlığı var
  assert.deepEqual([...h.matchAll(/<h2 id="b35h-\w+"[^>]*>([^<]+)<\/h2>/g)].map((x) => duz(x[1])), ["Günün meteorolojik özeti", d.ekran.degisim.gun === new Date(Date.parse(g) - 864e5).toISOString().slice(0, 10) ? "Dünden bugüne" : "Önceki analizden bugüne", "35 günlük zaman çizelgesi", "Takip edilen sistemler", "Ana ve alternatif senaryolar", "Model haritaları", "Yapay zekâ tahmin haritaları", "Erken sistem takibi", "Ayrıntılı bilimsel analiz", "Veri güncelliği ve güvenilirlik"]);
  for (const x of ["Yapay zekânın bugünkü değerlendirmesi", "Modeller nerede anlaşamıyor", "Güçlenmesi ya da bozulması için", "İstanbul'da ne olabilir", "Belirsizlikler"]) assert(t.includes(x), x);
  assert(t.includes("Neden sistem yok?") === (g === "2026-12-27"));
  // hiçbir cümle kaybolmaz; sayıları kartta duran iki değerlendirme cümlesi ile "olasılık yok" sözünün ikincisi dışında her cümle sayfada
  const kucuk = t.toLocaleLowerCase("tr"), yok = /^İstanbul'da kar ayrı bir soru|^O hafta yine de izleniyor|^O günleri olasılık yazmadan izliyorum/;
  for (const x of [...e.degerlendirme, ...e.belirsizlik, ...e.atmosfer, ...e.istanbul.soz, ...(e.yakin ? [e.yakin] : [])].flatMap(cumle)) if (!yok.test(x)) assert(kucuk.includes(x.toLocaleLowerCase("tr")), x);
  // hiçbir açıklama cümlesi iki kez yazılmaz: raporun bütün metninden önceki ekran ve her ayrıntı penceresi kendi içinde, ana kartınki ekranla birlikte
  const parca = (y) => y.replace(/\u2060/g, "").split(/<[^>]+>/).flatMap((q) => (q.trim() ? cumle(q.replace(/&#39;/g, "'")) : [])).filter((c) => c.length > 60 && !/\d+\/\d+ ·/.test(c)), iki = (L) => L.filter((c, i) => L.indexOf(c) !== i);
  const govde = h.split("Ayrıntılı bilimsel analiz")[0], ad = e.kartlar.flatMap((k) => k.senaryo.map((q) => q.ad));
  assert.deepEqual(iki(parca(govde)), []); assert.deepEqual(iki([...parca(govde), ...parca(E.ayrinti(e, e.kartlar[0]))]).filter((c) => !ad.includes(c)), []);
  for (const q of ["Üye payı olasılık değildir", "Kanıtlanmamış", "Kışın olağanı", "neden kanıtı değildir"]) assert(duz(govde).split(q).length <= 2, q);
  for (const b of d.bolum) for (const x of b.satir) assert(t.includes(E.soz(x).replace(/^— /, "").replace(/\s+/g, " ")), x);
  // olasılık yalnız ilk iki haftada
  const H = h.split('class="e35h"').slice(1).map((x) => duz(x.split("</p></div>")[0]));
  assert(H.length === 5 && H.slice(0, 2).every((x) => /%/.test(x) && /haftada soğuk \d+ kez geldi/.test(x)) && H.slice(2).every((x) => !/%|kez geldi/.test(x) && /İzleniyor/.test(x)) && /Kanıtlanmamış, bu yüzden olasılık yok/.test(H[2]) && t.includes("Sağda soğuğun İstanbul'un üstüne ulaşma olasılığı; kışın olağanı yaklaşık %50"));
  // çizelge: tablo ile aynı sayılar, eksik gün sıfır değil "yok"
  const T = E.tablo(e, "soguk"), r = T.split("<tr>").slice(2).map((x) => duz(x).trim().split(" ").slice(-3));
  assert(r.length === 35);
  r.forEach((x, i) => ["gefs", "ifs", "aifs"].forEach((m, j) => assert(x[j] === (e.gunluk.soguk[m][i] === null ? "yok" : "%" + e.gunluk.soguk[m][i]))));
  e.kartlar.forEach((k) => { const a = E.ayrinti(e, k), y = duz(a); assert(!/undefined|NaN|\[object|null/.test(a)); for (const s of k.senaryo) assert(y.includes(s.ad)); for (const x of [...k.mekanizma, ...k.sinama].flatMap(cumle)) assert(y.includes(x) || /^Eşlik etmedir|^Üyelerin neredeyse hepsi/.test(x), x); });
  // ana kartın bakılacakları ve ayrılıkları ana ekranda; ana olmayan kartın hepsi kendi penceresinde
  { const k = e.kartlar[0], x = kop(e); x.kartlar.push(kop(k)); const z = duz(E.ayrinti(x, x.kartlar[1])); for (const y of [t, z]) { for (const q of k.ayrisma) assert(y.includes(q.replace("Üye yayılımına göre en belirgin ayrılık ", "").replace(/\s+/g, " ")), q); for (const q of k.izle) assert(y.includes(q.split(": ")[0]), q); } assert(z.includes("Kentin bir yerinde") && z.includes("Sonraki koşuda bakılacaklar") && !duz(E.ayrinti(e, k)).includes("Sonraki koşuda bakılacaklar ")); }
}
// her lejantta her model bir kez; karın altında soğuğun becerisi yok
for (const g of G) for (const h of [E.html(D[g], g), ...D[g].ekran.kartlar.map((k) => E.ayrinti(D[g].ekran, k))]) for (const x of h.split('class="e35k"').slice(1)) { const L = [...x.split("</p>")[0].matchAll(/<\/i>(\w+)<\/span>/g)].map((y) => y[1]); assert(new Set(L).size === L.length, L.join()); }
{ const f = (tur) => E.html(D[G[1]], G[1], { tur, sec: 3 }).split('class="e35g be">')[1].split("</div>")[0]; assert(f("kar") !== f("soguk") && f("kar").includes("--p:19%") && !f("kar").includes("--p:76%") && f("duzen") !== f("soguk")); }
// işaret şeritleri: eşit ve uçtaki (%0, %100) değerler ayrı şeritte, hiçbiri öbürünü örtmez
{ const serit = (U) => { const x = kop(D[G[0]]); x.ekran.kartlar[0].ulasan = U; const p = E.html(x, x.gun).split('class="e35n"')[1].split("</span>")[0]; return [...p.matchAll(/data-m="(\w+)" style="left:([\d.]+)%;--k:(\d)"/g)].map((m) => [m[1], +m[2], +m[3]]); };
  for (const [U, n] of [[{ gefs: [31, 31], ifs: [50, 50], aifs: [51, 51] }, 3], [{ gefs: [0, 31], ifs: [0, 50], aifs: [0, 51], gem: [0, 21] }, 4], [{ gefs: [10, 20], ifs: [25, 50], aifs: [26, 51] }, 3], [{ gefs: [0, 31], ifs: [25, 50], aifs: [51, 51] }, 1]]) { const L = serit(U); assert(L.length === Object.keys(U).length && new Set(L.map((q) => q[2])).size === n); L.forEach((a, i) => L.slice(i + 1).forEach((b) => assert(a[2] !== b[2] || Math.abs(a[1] - b[1]) >= 8))); } }
// kesir, yüzde aralığı, birim ve tarih satır sonunda bölünmez
for (const g of G) { const h = E.html(D[g], g) + E.ayrinti(D[g].ekran, D[g].ekran.kartlar[0]); for (const m of h.matchAll(/>([^<]+)</g)) assert(!/\d\/\d|\d–[%\d]|\d (°C|hPa|Ocak|Aralık|Kasım)|(GEFS|IFS) \d/.test(m[1]), m[1].slice(0, 90)); }
// harita düğmeleri: işlev verilmezse yok; verilirse kart, senaryo, ayrışma ve değişim doğru dizinle
for (const g of G) { const e = D[g].ekran, k = e.kartlar[0], o = { harita() {} }; assert(!/e35hg|data-harita/.test(E.html(D[g], g) + E.ayrinti(e, k) + E.html(D[g], g, undefined, {})));
  const h = E.html(D[g], g, undefined, o), a = E.ayrinti(e, k, o); for (const y of [h, a]) { assert((y.match(/data-harita="0"/g) || []).length === 1 + k.senaryo.length); for (const s of k.senaryo) assert(y.includes(`data-harita="0" data-senaryo="${s.tur}"`)); }
  // ayrışma ve değişim düğmesi yalnız haritası varsa görünür: katalog okunmadan ayrışma iki kurumun üyesiyle durur, değişim gizlidir; katalog okununca o karar verir
  const dug = (o2, k2 = k) => { const x = kop(D[g]); x.ekran.kartlar[0] = k2; const t = E.html(x, g, undefined, { ...o, ...o2 }); return ["ayrisma", "degisim"].map((a) => new RegExp(`data-harita-${a}="0">`).test(t)); }, iki = k.ulasan.gefs && (k.ulasan.ifs || k.ulasan.aifs);
  assert.deepEqual(dug({}), [!!iki, false]); assert.deepEqual(dug({}, { ...k, ulasan: { ifs: [31, 50], aifs: [25, 51] } }), [false, false]); assert.deepEqual(dug({ merkez: { katVar: () => null } }), [!!iki, false]); assert.deepEqual(dug({ merkez: { katVar: () => false } }), [false, false]); assert.deepEqual(dug({ merkez: { katVar: () => true } }), [true, true]);
  assert(h.includes('data-harita-ayrisma="0"') && h.includes('data-harita-degisim="0"') && !/<button[^>]*>(?:(?!<\/button>).)*<button/s.test(h + a)); }
{ const cagri = [], sahte = () => ({ querySelector: () => S0, querySelectorAll: () => [] }), S0 = { dataset: { sec: "3" }, open: true, close() { this.open = false; } }, el = sahte();
  E.bagla(el, D[G[1]], G[1], undefined, { harita: (x) => cagri.push(x) });
  for (const v of [{ harita: "0" }, { harita: "0", senaryo: "balkan" }, { haritaAyrisma: "0" }, { haritaDegisim: "0" }]) el.onclick({ target: { closest: () => ({ dataset: v }) } }); el.onclick({ target: { closest: () => null } });
  const varis = "2027-01-09"; assert.deepEqual(cagri, [{ tur: "sistem", kart: 0, senaryo: null, varis }, { tur: "sistem", kart: 0, senaryo: "balkan", varis }, { tur: "ayrisma", kart: 0, senaryo: null, varis }, { tur: "degisim", kart: 0, senaryo: null, varis }]); assert(S0.open === false); const el2 = sahte(); E.bagla(el2, D[G[1]], G[1]); assert(!el2.onclick); }
// eksik hafta: nedeni eksik gün, "kanıtlanmamış" değil
{ const x = kop(D[G[1]]); x.ekran.haftalar[1].olasilik = {}; x.ekran.haftalar[1].olculen.ifs = 6; const t = duz(E.html(x, x.gun).split('class="e35h"')[2]); assert(t.includes("Hafta eksik olduğu için") && t.includes("IFS haftanın 6 gününü") && !t.includes("Kanıtlanmamış") && duz(E.html(x, x.gun)).includes("Veri eksik")); }
// tek kurumun gördüğü işaret; IFS ile AIFS tek kurum
{ const x = kop(D[G[0]]); Object.assign(x.ekran.kartlar[0], { tur: "tek", tek: "ECMWF" }); x.ekran.gunluk.soguk.gefs = Array(35).fill(null); const h = E.html(x, x.gun), t = duz(h); assert(t.includes("Yalnız ECMWF, sessizce izleniyor") && h.includes('data-k35="0"') && !/<i class="" style="grid-column/.test(h) && t.includes("Bu güne yalnız ECMWF bakıyor") && duz(E.ayrinti(x.ekran, x.ekran.kartlar[0])).includes("sessizce izleniyor")); }
// sakin gün: kart yok, yine açıklama var
const s = kop(D["2026-12-27"]); s.ekran.kartlar = []; s.ekran.durum = { tip: "sakin", baslik: "Etkin sistem yok", alt: "Yakından izlenen bir hafta da yok" };
{ const t = duz(E.html(s, s.gun)); assert(t.includes("Neden sistem yok?") && t.includes("Atmosferin genel düzeni") && t.includes("bugünün gözlemi değildir") && t.includes("Bugün izlenen bir sistem ya da hafta yok") && !t.includes("Haritada gör")); }
// uzak işaret: ayrıntı düğmesi yok
{ const x = kop(s); x.ekran.kartlar = [{ id: 1, tur: "isaret", ilk: "2027-01-15", son: "2027-01-20", vade: 19, kurum: [], baslik: "Uzak işaret", soz: ["Yalnız GEFS gösteriyor; sessizce izliyorum."] }]; const h = E.html(x, x.gun); assert(h.includes("sessizce izliyorum") && !h.includes("data-k35") && !E.html(x, x.gun, undefined, { harita() {} }).includes("e35hg") && !/undefined|NaN/.test(h)); }
// önceki kayıt yok; yeni koşu yok
{ const x = kop(s); x.ekran.degisim = { gun: null, ayni_kosu: false, L: [], soz: [] }; assert(E.html(x, x.gun).includes("Karşılaştırılacak önceki kayıt yok")); x.ekran.degisim = { gun: "2026-12-26", ayni_kosu: true, L: D["2026-12-27"].ekran.degisim.L, soz: [] }; const h = E.html(x, x.gun); assert(h.includes("yeni koşu yok") && !h.includes("▲ güçlendi")); }
// metin güvenliği: belgedeki her metne işaretleme konur, hiçbiri sayfaya öge olarak geçmez
{ const K = "<img src=x onerror=alert(1)>\"'", bul = (x, y) => (typeof x === "string" ? (/^\d{4}-\d\d-\d\d/.test(x) || ["tip", "tur", "sema"].includes(y) ? x : x + K) : Array.isArray(x) ? x.map((v) => bul(v, y)) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [["uye", "ulasan", "kar", "turkiye"].includes(y) ? k + K : k, bul(v, k)])) : x);
  for (const g of G) { const x = bul(D[g]); x.gun = g; assert(E.gecerli(x)); const o = { harita() {} }; assert(!/<img/.test(E.html(x, g, undefined, o)) && x.ekran.kartlar.every((k) => !/<img/.test(E.ayrinti(x.ekran, k, o)))); x.ekran.kartlar[0].senaryo[0].tur = K; assert(!/<img/.test(E.html(x, g, undefined, o))); } }
// sayı yerine metin gelirse öge ya da öznitelik kırılmaz
{ const x = kop(D["2026-12-27"]); const K = '"><script>'; x.ekran.beceri.soguk[3] = K; x.ekran.haftalar[0].olculen.ifs = K; x.ekran.haftalar[0].olasilik.soguk.aralik = K; x.ekran.yakin = K; x.ekran.atmosfer_donem = K; x.ekran.gunluk.soguk.gefs[2] = K; x.ekran.haftalar[0].bant = [K, K]; x.ekran.haftalar[0].olasilik.soguk.gecmis = [K, K]; x.ekran.kartlar[0].id = K; x.ekran.kartlar[0].senaryo[0].pay = K; x.ekran.kartlar[0].ulasan.gefs = [K, 31]; x.ekran.kaynak[0].uye = K; assert(!/<script/.test(E.html(x, x.gun) + E.ayrinti(x.ekran, x.ekran.kartlar[0]))); }
for (const x of [null, {}, { ...D[G[0]], sema: 2 }, { ...D[G[0]], ekran: null }, { ...D[G[0]], gun: "2026-11-27" }, { ...D[G[0]], ekran: { ...D[G[0]].ekran, kartlar: [{ ilk: "x", son: "y" }] } }]) assert(!E.gecerli(x) && E.html(x) === "");
// uygulama: motor belgesi ayrı okunur; eskiyse ya da bozuksa eski rapor kalır
const app = fs.readFileSync("uygulama/app.js", "utf8"), sayfa = fs.readFileSync("uygulama/index.html", "utf8");
{ const L = ["harita.js", "hm_cekirdek.js", "anomali.js", "ekran35.js", "gunluk35.js", "app.js"].map((x) => sayfa.indexOf(`"${x}"`)); assert(L.every((x, i) => x > 0 && (!i || x > L[i - 1])) && sayfa.includes('<div id="hm" hidden></div>') && !/HM\.kur|"hm_(zemin|ekran|katman|yz|yorum)|hm\.css/.test(app.replace(/zeminle[^\n]*/g, "") + sayfa.replace(/hm_cekirdek/g, ""))); }
assert(!/\.e35[^{]*\{[^}]*position:(sticky|fixed)/.test(sayfa));                   // içeriği örten sabit parça yok
assert(/GUNLUK35\.baglan\(db, \{/.test(app) && !/"gunluk35\/(motor|analiz|isaret)"/.test(app) && sayfa.indexOf('"ekran35.js"') > 0 && sayfa.indexOf('"ekran35.js"') < sayfa.indexOf('"gunluk35.js"'));
// 11. günden sonrası: az farkla önde olana ana senaryo denmez, harita iki adres biçiminde de açılır; kısayol adları harita listesinde var
{ const d = D["2026-12-27"], m = { gun: d.gun, model: true, yz: true }, A = (x) => ({ sema: 1, gun: d.gun, kesim: d.kesim, donem: [{ ilk: "2027-01-12", son: "2027-01-17", ana: 0, kume: [{ ad: "Ilık", pay: 0.52, uye: 20, harita: { urun: "yz-h3-1", alan: "t850n", saat: 384 } }, { ad: "Soğuk", pay: 0.48, uye: 18 }], metin: "Metin.", harita: { urun: "yj", alan: "z500", saat: 384 }, ...x }] });
  const ek = (a, z = {}) => E.html(d, d.gun, undefined, { harita: () => {}, merkez: { ...m, ...z }, analiz: a }), uz = (h) => h.split('id="e35uz"')[1].split("</section>")[0], h = uz(ek(A({})));
  assert(h.includes("Ana senaryo") && /data-q="[^"]*yz-h3-1/.test(h) && /data-q="[^"]*yj/.test(h)); const y = uz(ek(A({ yakin: true }))); assert(!y.includes("Ana senaryo") && y.includes("En çok üye, az farkla")); assert(duz(uz(ek(A({ ana: null, kume: [] })))).includes("Öne çıkan gelişim yok"));
  const K = require("../uygulama/hm_katman.js"), ad = [...ek(null).matchAll(/data-q="([^"]+)"/g)].map((q) => JSON.parse(q[1].replace(/&quot;/g, '"'))).filter((q) => q.tur === "model" && q.ad).map((q) => q.ad); assert(ad.length > 4 && ad.every((x) => K.HAZIR.some((p) => p.ad === x)), ad.join());
  { const q = kop(d); q.bolum = [{ ad: "KAPSAM", satir: ["GEFS: 2026-12-26 12:00 UTC koşusu, 31 üye; kar 27 Aralık 00 UTC koşusundan."] }]; const t = duz(E.html(q, q.gun)); assert(!t.includes("UTC") && /26 Aralık 15:00 koşusu, 31.üye; kar 27.Aralık 03:00 koşusundan/.test(t)); }
  assert(!K.HAZIR.some((p) => /6 saat/.test(p.ad))); const az = ek(null, { hazir: [ad[0]] }); assert(az.includes(ad[0]) && !az.includes(`>${ad[1]}<`));
  assert.equal(K.sade("7I'nın seçimleri, 7J'nin parçaları; yeni motorun sapması"), "Temel tahminin seçimleri, geliştirilen tahminin parçaları; geliştirilen tahminin sapması"); }
{ const cagri = [], X = { g35: {}, g35b: {} }, ctx = vm.createContext({ document: { getElementById: (i) => X[i] }, Date, Intl, scrollY: 0, console: { warn() {} } });
  vm.runInContext(fs.readFileSync("uygulama/ekran35.js", "utf8") + fs.readFileSync("uygulama/gunluk35.js", "utf8") + ";var bag = EKRAN35.bagla; globalThis.G35 = GUNLUK35; EKRAN35.bagla = (el, d) => { if (globalThis.kir) throw 1; globalThis.say = (globalThis.say || 0) + 1; el.innerHTML = 'YENİ'; };", ctx);
  const rapor = (gun) => ({ sema: 1, gun, uretim: gun + "T08:00+03:00", kesim: gun + "T05:00:00+00:00", tam: true, ozet: ["Özet"], bolum: [{ ad: "KISA ÖZET", satir: ["Özet"] }] }), m = D["2026-12-27"];
  ctx.G35.geldi(null); assert(X.g35b.hidden === true); ctx.G35.motorGeldi(m); assert(X.g35b.hidden === false && X.g35.innerHTML === "YENİ");
  ctx.G35.geldi(rapor("2026-12-27")); ctx.G35.motorGeldi(kop(m)); assert(X.g35.innerHTML === "YENİ" && ctx.say === 1); ctx.G35.motorGeldi({ ...m, uretim: "x" }); assert(ctx.say === 2); ctx.G35.geldi(rapor("2026-12-28")); assert(X.g35.innerHTML.includes("35 günlük rapor"));
  ctx.G35.geldi(rapor("2026-12-27")); ctx.kir = true; ctx.G35.motorGeldi(m); assert(X.g35.innerHTML.includes("35 günlük rapor") && X.g35b.hidden === false); ctx.G35.motorGeldi(null); assert(X.g35.innerHTML.includes("35 günlük rapor")); }
console.log("35 günlük analiz ekranı: on bölüm, olasılık sınırı, yinelenmeyen cümle, işaret şeritleri, harita düğmeleri, eksik veri, metin güvenliği ve belge önceliği geçti.");
