// Harita motoru (7K), erken sistem takibi: ye.json'daki adayın gelişimi, aynı hedef günün koşudan koşuya hâli ve soğuğun beş yönü. Haritalar ye-* ürünleridir; hesap burada yapılmaz.
// Ürünün saatleri bütün koşularda BUGÜNÜN 00 UTC'sinden sayılır: aynı saat, aynı takvim günüdür.
const HMT = (() => {
  const C = typeof HMC !== "undefined" ? HMC : require("./hm_cekirdek.js"), K = typeof HMK !== "undefined" ? HMK : require("./hm_katman.js"), Z = typeof HMZ !== "undefined" ? HMZ : require("./hm_yz.js"), Y = typeof HMY !== "undefined" ? HMY : require("./hm_yorum.js");
  const esc = Z.esc, L_ = (x) => (Array.isArray(x) ? x : []), S = (v) => Number.isFinite(v), si = (v, b = 1) => K.sayi(v, b, true), s = (v, b = 0) => K.sayi(v, b), yz = Z.yz;
  const gunu = (g) => Date.parse(g + "T12:00Z"), bic = (o) => { const f = new Intl.DateTimeFormat("tr-TR", { timeZone: "UTC", ...o }); return (t) => f.format(t); }, uzun = bic({ day: "numeric", month: "long", weekday: "long" }), kisa = bic({ day: "numeric", month: "short" }), tam = bic({ day: "numeric", month: "long" });
  const gecerli = (j) => !!j && j.sema === 1 && typeof j === "object";
  // alan → [düğme, katman, düzey, çizgiler]
  const ALAN = { t: ["850 hPa sıcaklık farkı", "yzt", 0, ["izobar"]], z: ["500 hPa farkı", "yzz", 0, ["zc"]], p: ["Basınç farkı", "yzp", 0, ["izobar"]], T: ["850 hPa sıcaklığı", "t", 850, ["izobar"]], Z: ["500 hPa yüksekliği", "z", 500, ["izobar"]], r: ["850 hPa rüzgârı", "ruz", 850, ["ruzgar"]] };
  const urunu = (kat, u) => typeof u === "string" && !!kat.urun[u] && Object.keys(kat.alan).some((k) => k.startsWith(`${u}/`));
  const adaylar = (j, kat) => L_(j.aday).filter((a) => a && a.harita && urunu(kat, a.harita.urun)), aday = (j, kat, k) => adaylar(j, kat).find((a) => String(a.kimlik) === String(k)) || null;
  const donemler = (j) => Object.entries((j && j.yollar) || {}).filter(([k, v]) => Array.isArray(v) && k !== "ayiran"), yonler = (j, kat, d) => L_((donemler(j).find(([k]) => k === d) || donemler(j)[0] || [])[1]).filter((x) => x && urunu(kat, x.harita));
  const varMi = (j, kat) => gecerli(j) && (adaylar(j, kat).length > 0 || donemler(j).some(([d]) => yonler(j, kat, d).length > 0));
  // adayın koşuları: bugünkü birleşik ürün ve önceki koşuların kendi ürünleri, eskiden yeniye. Hedefe yetişmeyen ya da adayı göstermeyen koşunun haritası yoktur, düğmesi kapalıdır
  function kosular(kat, a) {
    const P = L_(a.harita.kosular).filter((u) => urunu(kat, u)).map((u) => ({ u, k: String(kat.urun[u].kosu || "").slice(0, 10) })), G = L_(a.gecmis).filter((g) => g && g.kosu).map((g) => ({ ...g, kis: String(g.son || "") >= String((a.hedef || {}).ilk || "9"), u: (P.find((p) => p.k === g.kosu) || {}).u || null }));
    for (const p of P) if (!G.some((g) => g.u === p.u)) G.push({ kosu: p.k, u: p.u }); return G.sort((x, y) => (x.kosu < y.kosu ? -1 : 1));
  }
  const hedefSaat = (a, gun) => { const h = (a && a.hedef) || {}, m = h.merkez || h.ilk, q = L_(a && a.harita && a.harita.saat); return S(gunu(m)) ? 24 * Math.round((gunu(m) - gunu(gun)) / 864e5) : S(q[1]) ? q[1] : null; };
  const adi = (a) => { const h = a.hedef || {}, i = h.ilk || h.merkez, n = h.son || h.merkez; return `${i && n ? `${Z.ara(i, n)}, ` : ""}${a.bolge_ad || ""}`.replace(/, $/, ""); };
  const kosuAdi = (kat, u) => { const k = (kat.urun[u] || {}).kosu; return S(Date.parse(k)) ? kisa(Date.parse(k)) : ""; };
  // haritanın kısa adı (karşılaştırma etiketi)
  const kisaAd = (j, kat, q, u) => { if (q.yol) { const y = yonler(j, kat, q.donem).find((x) => x.harita === u); return y ? y.ad || y.bolge : ""; } const a = aday(j, kat, q.kimlik); return a && a.harita.urun === u ? "Bugün, hepsi" : `${kosuAdi(kat, u)} koşusu`; };
  // haritanın üst yazısı. Karşılaştırmada iki ürünün uzun adı yerine ortak başlık ve iki yanın kısa adı; cift: farkta [eksilen, çıkan]
  const uyeSoz = (kat, u) => { const n = (kat.urun[u] || {}).uye; return S(n) ? `, ${s(n)} üye` : ""; };
  function urunSoz(j, kat, q, u, iki, cift) {
    if (!iki) return esc((kat.urun[u] || {}).ad || u); const a = q.yol ? null : aday(j, kat, q.kimlik), k = (x) => `${a && x === a.harita.urun ? (L_(a.gecmis).some((g) => g && g.durum === "sayılmadı") ? "paya giren koşular" : "bugünkü bütün koşular") : kisaAd(j, kat, q, x)}${uyeSoz(kat, x)}`;
    return esc(`${a ? adi(a) : q.donem}: ${cift ? `${k(cift[0])} eksi ${k(cift[1])}` : `solda ${k(u)}; sağda ${k(iki)}`}. Üyelerin ortalamasıdır, tahmin değildir`);
  }
  const alanVar = (kat, u, f) => K.K[ALAN[f][1]].alan(ALAN[f][2]).every((a) => kat.alan[`${u}/${a}`]);
  const kosuNot = (g) => (g.durum === "yetişmiyor" ? (g.kis ? "hepsini görmüyor" : "yetişmiyor") : g.durum === "sayılmadı" ? "olağanı ölçülmedi" : S(g.pay) ? yz(g.pay) : "");
  // çubukta en çok üç aday ile bakılan aday durur; öbürleri düğmeyle açılır
  const cubukta = (A, a, hepsi) => { if (hepsi || A.length < 6) return A; const Q = typeof ERKEN7K !== "undefined" && ERKEN7K.onde ? ERKEN7K.onde(A, 3) : A.slice(0, 3); return A.filter((x) => x === a || Q.includes(x)); };
  function cubuk(j, kat, q, u, geri, yzVar) {
    const A = adaylar(j, kat), a = q.yol ? null : aday(j, kat, q.kimlik), D = donemler(j).filter(([d]) => yonler(j, kat, d).length), F = Object.keys(ALAN).filter((f) => alanVar(kat, u, f)), B = cubukta(A, a, q.hepsi), ic = [];
    ic.push(`<div class="hm-cip">${geri ? '<button data-ye="geri">← Erken sistem takibi</button>' : ""}${yzVar ? '<button data-tur="yz">35 günlük haritalar</button>' : ""}</div>`);
    if (A.length + D.length > 1) ic.push(`<div class="hm-bant" role="group" aria-label="Aday">${B.map((x) => `<button data-ye="aday" data-v="${esc(x.kimlik)}" aria-pressed="${x === a}"><b>${esc(adi(x))}</b><small>${esc(x.tur_ad || "")}</small></button>`).join("")}${B.length < A.length ? `<button data-ye="hepsi"><b>Öbür ${A.length - B.length} aday</b><small>sessiz izlenen</small></button>` : ""}${D.map(([d]) => `<button data-ye="donem" data-v="${esc(d)}" aria-pressed="${!!q.yol && q.donem === d}"><b>${esc(d)}</b><small>soğuğun yönleri</small></button>`).join("")}</div>`);
    if (a) {
      if (A.length + D.length < 2) ic.push(`<p><b>${esc(adi(a))}</b>${a.tur_ad ? `, ${esc(a.tur_ad)}` : ""}</p>`); const G = kosular(kat, a);
      if (G.some((g) => g.u)) ic.push(`<div class="hm-cip" role="group" aria-label="Koşu"><button data-ye="urun" data-v="${esc(a.harita.urun)}" aria-pressed="${u === a.harita.urun}">Bugün, hepsi</button>${[...G].reverse().map((g) => `<button data-ye="urun" data-v="${esc(g.u || "")}" aria-pressed="${!!g.u && u === g.u}"${g.u ? "" : " disabled"}>${kisa(gunu(g.kosu))} koşusu <small>${kosuNot(g)}</small></button>`).join("")}</div>`);
    } else if (q.yol) ic.push(`<div class="hm-cip" role="group" aria-label="Soğuğun yönü">${yonler(j, kat, q.donem).map((y) => `<button data-ye="yon" data-v="${esc(y.bolge || y.harita)}" aria-pressed="${y.harita === u}">${esc(y.ad || y.bolge)} <small>${S(y.pay) ? yz(y.pay) : ""}</small></button>`).join("")}</div>`);
    if (F.length > 1) ic.push(`<div class="hm-cip" role="group" aria-label="Alan">${F.map((f) => `<button data-ye="alan" data-v="${f}" aria-pressed="${q.f === f}">${ALAN[f][0]}</button>`).join("")}</div>`);
    return ic.join("");
  }
  const zaman = (gun, saat) => { const t = gunu(gun) + saat * 36e5; return `${uzun(t)}`; }, uzakligi = (saat) => `${Math.round(saat / 24)}. gün`;
  const hedefe = (a, gun, saat) => { const h = hedefSaat(a, gun), n = S(h) ? Math.round((h - saat) / 24) : NaN; return !S(n) ? "" : n > 0 ? `hedefe ${n} gün` : n < 0 ? `hedeften ${-n} gün sonra` : "hedefin ortası"; };
  // yorum yalnız çizilen haritadan ölçülür
  function yorum(c, j, kat, q, gun) {
    const { S: T, cizim } = c, g = cizim.A.g && (cizim.A.g.g || cizim.A.g.y), k = K.K[T.f], a = q.yol ? null : aday(j, kat, q.kimlik), n = (kat.urun[T.urun] || {}).uye; if (!g) return ["Bu gün için veri yok."];
    const v = C.deger(g, 28.98, 41.01), o = k.isaret ? Y.ol(g, [-50, 60, 30, 76]) : null, d = a && a.destek, bug = a && T.urun === a.harita.urun, L = [];
    const bas = `Bu harita tahmin değildir: ${a ? "yalnız bu gidişi gösteren" : "soğuğu bu yöne gönderen"} ${S(n) ? `${s(n)} üyenin` : "üyelerin"} ortalamasıdır.${bug && d && S(d.toplam) && S(d.uye) ? ` Toplam ${s(d.toplam)} üyenin ${s(d.toplam - d.uye)} tanesi bu gidişi göstermiyor.` : ""}`;
    if (o) L.push(`En büyük eksi fark ${si(o.en, k.b)} ${k.birim} ile ${Y.yerAd(...o.ye)}, en büyük artı fark ${si(o.ust, k.b)} ${k.birim} ile ${Y.yerAd(...o.yu)} çevresinde.`);
    if (S(v)) L.push(k.isaret ? `İstanbul üstünde normalden ${s(Math.abs(v), k.b)} ${k.birim} ${/t/.test(T.f) ? (v < 0 ? "soğuk" : "sıcak") : v < 0 ? "düşük" : "yüksek"}.` : `İstanbul üstünde ${s(v, k.b)} ${k.birim}.`);
    if (cizim.B && cizim.B.g && !cizim.F) { const h = cizim.B.g.g || cizim.B.g.y, w = h && C.deger(h, 28.98, 41.01); if (S(w)) L.push(`Sağdaki haritada İstanbul üstünde ${si(w, k.b)} ${k.birim}.`); }
    if (a && !bug) L.push(kosular(kat, a).some((x) => x.u === T.urun && x.kosu === gun) ? "Yalnız bugünkü koşunun üyeleridir." : "Aynı takvim gününün önceki koşudaki hâlidir."); if (a && kosular(kat, a).some((x) => x.u === T.urun && x.durum === "sayılmadı")) L.push("Bu koşu hedefe çok yakın: bu yakınlıkta olağan pay ölçülmediği için adayın payına katılmadı."); if (S(n) && n < 5) L.push("Üye sayısı çok az; haritanın ayrıntısı rastlantı olabilir.");
    if (a && a.guzergah && a.guzergah.durum !== "gerçek rüzgârla") L.push(a.guzergah.durum === "türetilmiş rüzgârla eğilim" ? "Güzergâh türetilmiş rüzgârla eğilimdir, kesin değildir." : "Soğuğun güzergâhı belirlenemedi.");
    return [bas, L];
  }
  return { gecerli, ALAN, varMi, adaylar, aday, donemler, yonler, kosular, hedefSaat, kisaAd, urunSoz, alanVar, cubuk, zaman, uzakligi, hedefe, yorum };
})();
if (typeof module !== "undefined") module.exports = HMT;
