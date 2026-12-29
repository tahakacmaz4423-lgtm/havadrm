// Harita motoru (7I), yapay zekâ haritaları: 35 günlük kendi tahminimizin (yz.json) dönem, senaryo ve kanıt bölümleri. Hesap burada yapılmaz; motorun yazdığı sayılar gösterilir.
const HMZ = (() => {
  const C = typeof HMC !== "undefined" ? HMC : require("./hm_cekirdek.js"), K = typeof HMK !== "undefined" ? HMK : require("./hm_katman.js");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const s = (v, b = 0) => K.sayi(v, b), si = (v, b = 0) => K.sayi(v, b, true), yz = (p) => (100 * p < 1 && p > 0 ? "%1'den az" : `%${Math.round(100 * p)}`), dizi = (x) => (Array.isArray(x) ? x : []);
  const bic = (o) => new Intl.DateTimeFormat("tr-TR", { timeZone: "UTC", ...o }), gunu = (g) => Date.parse(g + "T12:00Z");
  const ara = (a, b, kisa) => { const ay = kisa ? "short" : "long", x = new Date(gunu(a)), y = new Date(gunu(b)), G = (d) => d.getUTCDate(), A = (d) => bic({ month: ay }).format(d); return a === b ? `${G(x)} ${A(x)}` : x.getUTCMonth() === y.getUTCMonth() ? `${G(x)}–${G(y)} ${A(y)}` : `${G(x)} ${A(x)}–${G(y)} ${A(y)}`; };
  const BANT = { g1: "1–10. gün", g2: "11–15. gün", h3: "16–21. gün", h4: "22–28. gün", h5: "29–35. gün", hafta: "Hafta hafta" };
  const ALT = { g1: "Günlük tahmin", g2: "Günlük senaryolar", h3: "Gelişim ve normalden fark", h4: "Haftalık senaryolar", h5: "Uzun vadeli eğilim", hafta: "Yedi günlük pencereler" };
  // alan → [düğme, kısa vade katmanı, uzun vade katmanı, paket alanı]
  const ALAN = { z: ["500 hPa farkı", "yzz", "yzzu", "z500n"], t: ["850 hPa sıcaklık farkı", "yzt", "yztu", "t850n"], p: ["Basınç farkı", "yzp", "yzpu", "msln"], T: ["850 hPa sıcaklığı", "t", "t", "t850"], Z: ["500 hPa yüksekliği", "z", "z", "z500"], P: ["Yer basıncı", "msl", "msl", "msl"], y: ["Yağış eğilimi", "yzy", "yzy", "yagn"], b: ["Blokaj payı", "yzb", "yzb", "blokp"], sz: ["500 hPa belirsizliği", "zs", "zs", "z500s"], st: ["850 hPa belirsizliği", "ts", "ts", "t850s"], sp: ["Basınç belirsizliği", "msls", "msls", "msls"] };
  const UST = { z: ["zc"], t: ["izobar"], p: ["izobar"], T: ["izobar"], Z: ["izobar"], P: ["izobar"], y: [], b: ["zc"], sz: ["zc"], st: [], sp: [] };
  const DUZ = { T: 850, Z: 500, sz: 500, st: 850 };
  const gecerli = (j) => !!j && j.sema === 1 && dizi(j.bant).length > 0;
  const bant = (j, k) => j.bant.find((b) => b.kimlik === k) || null, senaryo = (j, q) => { const b = q.s && bant(j, q.b); return b ? dizi(b.senaryo).find((x) => x.kimlik === q.s) || null : null; };
  const uzun = (k) => k !== "g1" && k !== "g2", OZEL = { gercek: "yzg", benzer: "yzb" };          // tahmin olmayan haritalar: sonradan ölçülen hava, geçmiş benzerlerin ortalaması
  // dönem düğmeleri: sabit dönemler tarihi, takvim haftaları adıyla
  const donemler = (j) => { const T = j.bant.filter((b) => b.takvim), g = (k) => BANT[k] && bant(j, k), kayan = dizi(j.kayan); return [...["g1", "g2", "h3", "h4", "h5"].filter(g).map((k) => [k, ara(g(k).ilk, g(k).son, true), BANT[k]]), ...T.map((b) => [b.kimlik, ara(b.ilk, b.son, true), "Takvim haftası"]), ...(kayan.length ? [["hafta", ara(kayan[0].ilk, kayan.at(-1).son, true), "Kaydırarak izle"]] : [])]; };
  const acilis = (j) => (j.bant.find((b) => b.takvim) || bant(j, "h3") || j.bant[0]).kimlik;
  // endeks katkıları üç uzun dönem için ölçüldü: başka pencere, başladığı güne en yakın döneminkini gösterir
  const olculen = (j, b, saat) => (b === "g2" || /^h\d$/.test(b) ? b : b === "g1" ? null : ((g) => (g < 20 ? "h3" : g < 26 ? "h4" : "h5"))((bant(j, b) || {}).s ?? Math.floor((saat || 0) / 24)));
  function urun(j, q) { if (OZEL[q.s]) return OZEL[q.s]; const n = senaryo(j, q); return n ? (q.uye && n.temsil ? n.temsil.urun || n.temsil : n.urun) : q.b === "hafta" && dizi(j.kayan)[0] ? j.kayan[0].urun || "yz" : "yz"; }
  function saatler(j, q) { if (q.b === "hafta") return dizi(j.kayan).map((k) => k.saat); const b = bant(j, q.b); return b ? b.saat : []; }
  const pencere = (j, q, saat) => (q.b === "hafta" ? dizi(j.kayan).find((k) => k.saat === saat) : uzun(q.b) ? bant(j, q.b) : null) || null;
  const an = (j, q, saat) => { const p = pencere(j, q, saat); return p ? `${ara(p.ilk, p.son)} ortalaması` : null; };
  // "17–23. gün": haritanın kapsadığı günler
  const gunleri = (j, q, saat) => { const p = pencere(j, q, saat); if (!p) return null; const g = (x) => Math.round((gunu(x) - gunu(j.gun)) / 864e5); return `${g(p.ilk)}–${g(p.son)}. gün`; };
  // harita alanı → motorun sınadığı alan; yağışın, payların ve dağılımın ayrı ölçüsü vardır ya da yoktur
  const OLCU = { z: "z500", Z: "z500", t: "t850", T: "t850", p: "msl", P: "msl" };
  // ürünün kaydı: senaryonun haritası kendi senaryosunu, en iyi tahmin dönemi verir; tek üye, ölçülen hava ve geçmiş benzerler kimseninkini taşımaz
  const kayit = (j, q, u) => { if (q.b === "hafta") return null; const b = bant(j, q.b); return !b ? null : u === "yz" ? b : dizi(b.senaryo).find((x) => x.urun === u) || null; };
  // haritaya konacak yerler: blokajı ya da soğuk rezervi olağandan sık gösteren bölgeler, soğuğun yolu. u: çizilen ürün
  function isaret(j, q, u = urun(j, q)) { const x = kayit(j, q, u), f = { z: "blok", Z: "blok", b: "blok", p: "blok", P: "blok", t: "rezerv", T: "rezerv" }[q.f]; if (!x || !f) return null; return { L: dizi(x[f]).map((r) => ({ ...r, tur: f })), yol: f === "rezerv" ? dizi(x.yol) : [] }; }
  // haritanın adı: tam ve kısa (kısa ad karşılaştırma etiketine sığar)
  const urunAdi = (j, q, u) => { const n = kayit(j, q, u); return u === "yz" ? "En iyi tahmin" : u === "yzg" ? "Gerçekleşen hava (ERA5T ölçümü)" : u === "yzb" ? "Geçmiş benzerlerin ortalaması" : n ? `“${n.ad}” senaryosu (${yz(n.pay)})` : "Temsilî gidiş"; };
  const kisaAd = (j, q, u) => { const n = kayit(j, q, u), S = dizi((bant(j, q.b) || {}).senaryo), e = n && u !== "yz" && S.some((x) => x !== n && yz(x.pay) === yz(n.pay)); return u === "yz" ? "En iyi tahmin" : u === "yzg" ? "Gerçekleşen, ölçüm" : u === "yzb" ? "Geçmiş benzerler" : n ? (e ? `${S.indexOf(n) + 1}. senaryo, ${yz(n.pay)}` : `${yz(n.pay)} senaryo`) : "Temsilî gidiş"; };
  const olcum = (j, q, saat) => { const p = pencere(j, q, saat), L = dizi((j.gercek || {}).pencere), g = p || { ilk: new Date(gunu(j.gun) + saat * 36e5).toISOString().slice(0, 10) }; return L.find((x) => x.ilk === g.ilk && x.son === (g.son || g.ilk)) || null; };
  const katman = (q) => ALAN[q.f][uzun(q.b) ? 2 : 1];
  const DURUM = { "kanıtlı": ["iyi", "Geçmiş sınamada işe yaradı"], "zayıf": ["orta", "Kanıt zayıf"], "gösterilemedi": ["yok", "Beceri gösterilemedi"] };
  const vade = (j, q, saat) => ((v) => ({ g2: "o11" })[v] || v)(olculen(j, q.b, saat));
  // kanıtın gücü açık haritanın alanı içindir: yağışın kendi sınaması var; blokaj payı, belirsizlik, tek üye ve senaryo ayrıca sınanmadı → null
  function durumu(j, q, saat) { const p = pencere(j, q, saat) || bant(j, q.b) || {}; if (q.s || q.uye) return null; if (q.f === "y") return ((j.yagis_beceri || {})[vade(j, q, saat)] || {}).durum || null; const a = OLCU[q.f]; return a ? ((p.beceri || {})[a] || {}).durum || p.durum || null : null; }
  const gunKaydi = (j, q, saat) => dizi((bant(j, q.b) || {}).gunluk).find((x) => 24 * x.d === saat) || null;
  // açık haritanın kaynak payları: günün kendisininki varsa o; endeks satırı yalnız eklendiği alanda sayılır
  function kaynak(j, q, saat) {
    const b = bant(j, q.b), g = gunKaydi(j, q, saat), L = g && dizi(g.kaynak).length ? g.kaynak : dizi(b && b.kaynak), a = OLCU[q.f];
    return { gun: L.length && g && g.kaynak === L ? g : null, L: L.filter((x) => x.agirlik > 0 && (x.alan ? dizi(x.alan).includes(a) : /^durum:/.test(x.kimlik || "") ? a === "t850" : true)) };
  }
  const sinirda = (b) => { const x = b && [b, b.obek].find((o) => o && o.sinirda), k = x && dizi(x.sinir_k); return !x ? "" : k.length > 1 ? `Senaryo sayısı kesin değil, ${k.join(" ya da ")} olabilir.` : "Senaryo sayısı kesin değil."; };
  const kaynakAdi = (s) => String(s).replace(/^(.+), bugünkü durumundan$/, "$1 durumu");
  const alanAdi = { yagis: "yağış", z500: "500 hPa yüksekliği", t850: "850 hPa sıcaklığı", msl: "yer basıncı", z500n: "500 hPa yüksekliği", t850n: "850 hPa sıcaklığı", msln: "yer basıncı" };
  const beceri = (b) => Object.entries((b && b.beceri) || {}).filter(([, v]) => v && Number.isFinite(v.acc)).map(([a, v]) => `${alanAdi[a] || a} ${s(v.acc, 2)}${dizi(v.aralik).length ? ` (${s(v.aralik[0], 2)}–${s(v.aralik[1], 2)})` : ""}`);

  // o: {fark, iki, bos} ekranın durumu
  function kan(j, q, saat, o = {}) {
    const w = q.b === "hafta" && pencere(j, q, saat), b = bant(j, q.b) || {}, D = DURUM[durumu(j, q, saat)], git = w && w.bant && bant(j, w.bant) ? ` <button data-zb="${esc(w.bant)}">Bu haftanın senaryoları</button>` : "";
    if (o.bos) return "<span>Bu dönemde bu haritanın verisi yok</span>"; if (o.fark) return "<span>İki haritanın farkı, tahmin değil</span>";
    const sag = o.iki === "yzg" ? "<span>Sağdaki harita sonradan ölçülen hava</span>" : o.iki === "yzb" ? "<span>Sağdaki harita geçmişte ne olduğunu gösterir</span>" : "";
    if (OZEL[q.s]) return `<span>${q.s === "gercek" ? "Sonradan ölçülen hava, tahmin değil" : "Geçmişte ne oldu, tahmin değil"}</span>`;
    if (senaryo(j, q)) return `<b class="yok">${q.uye ? "Tek üye, ayrıca sınanmadı" : "Senaryo, ayrıca sınanmadı"}</b> ${sag}`;
    return `${D ? `<b class="${D[0]}">${D[1]}</b> ` : ""}<span>${D ? (q.b === "g2" && !dizi(b.senaryo).length ? ALT.g1 : ALT[q.b] || "Haftalık senaryolar") : q.f === "b" ? "Üye payı, olasılık değil" : /^s/.test(q.f) ? "Üyelerin dağılımı" : ALT[q.b] || "Haftalık senaryolar"}</span>${sag}${git}`;
  }
  // ürünün o alanının saatleri, hangi ızgarada olursa olsun
  const alanSaat = (kat, u, a) => { const e = kat.alan[`${u}/${a}`], iz = e && ["g", "k", "c", "b", "y"].find((x) => e[x]); return iz ? e[iz].saat : []; };
  const varMi = (j, q, kat, f = q.f, u = urun(j, q)) => { const S = alanSaat(kat, u, ALAN[f][3]); return saatler(j, q).some((x) => S.includes(x)); };
  function cubuk(j, q, kat, senaryolarVar, saat, o) {
    const b = bant(j, q.b), n = senaryo(j, q), S = b ? dizi(b.senaryo) : [], T = b ? Object.entries(OZEL).filter(([, u]) => Object.keys(ALAN).some((f) => varMi(j, q, kat, f, u))).map(([k]) => k) : [];
    const F = Object.entries(ALAN).filter(([f]) => varMi(j, q, kat, f));
    return `<div class="hm-bant" role="group" aria-label="Tahmin dönemi">${donemler(j).map(([k, ad, alt]) => `<button data-zb="${esc(k)}" aria-pressed="${q.b === k}"><b>${ad}</b><small>${alt}</small></button>`).join("")}${senaryolarVar ? '<button data-kip="senaryo"><b>Soğuk sistemi</b><small>izlenen dönem</small></button>' : ""}</div>
<p class="hm-kan">${kan(j, q, saat, o)}</p>
${S.length || T.length ? `<div class="hm-cip snr"><button data-zs="" aria-pressed="${!q.s}">En iyi tahmin</button>${S.map((x) => `<button data-zs="${esc(x.kimlik)}" aria-pressed="${x === n}"><b class="num">${yz(x.pay)}</b> ${esc(x.ad)}</button>`).join("")}${T.includes("benzer") ? `<button data-zs="benzer" aria-pressed="${q.s === "benzer"}">Geçmiş benzerler</button>` : ""}${T.includes("gercek") ? `<button data-zs="gercek" aria-pressed="${q.s === "gercek"}">Gerçekleşen</button>` : ""}</div>${n && n.temsil ? `<div class="hm-cip"><button data-zu="0" aria-pressed="${!q.uye}">Senaryonun ortalaması</button><button data-zu="1" aria-pressed="${!!q.uye}">Temsilî gidiş</button></div>` : ""}` : ""}
<div class="hm-cip">${F.map(([k, a]) => `<button data-zf="${k}" aria-pressed="${q.f === k}">${a[0]}</button>`).join("")}</div>`;
  }

  // --- haritanın altındaki bölümler ---
  // uzak haftanın haritası sıfıra değil, son kışların normalden farkına yaklaşır: cümle motorun kendi tanımından gelir
  const sapmaSoz = (j) => { const t = String((j.tanim || {}).sapma || ""); return esc(/^\d/.test(t) ? `Sapmalar ${t}` : t); };
  const satir = (a, b) => `<div><dt>${a}</dt><dd>${b}</dd></div>`;
  function kart(j, q, saat) {
    const b = bant(j, q.b), n = senaryo(j, q), p = b || pencere(j, q, saat), R = [], de = (ad, ic) => R.push(`<details class="hm-bil"><summary>${ad}</summary><div>${ic}</div></details>`), P = (x) => (x ? `<p>${x}</p>` : "");
    if (p) {
      const B = beceri(p), { gun, L: T } = kaynak(j, q, saat), Y = q.f === "y", yb = (j.yagis_beceri || {})[vade(j, q, saat)], bag = "1 tam uyum, 0 bilgi yok demektir; ayraç içi %90 güven aralığıdır.";
      const A = Y ? (yb && dizi(yb.acc).length ? `yağış ${s(yb.acc[0], 2)} (${s(yb.acc[1], 2)}–${s(yb.acc[2], 2)})` : "") : B.join("; ");
      de("Bu tahmin neye dayanıyor", `${A ? P(`Geçmiş kışlarda, o kış hiç görülmeden yapılan sınama. En iyi tahminle gerçekleşen harita arasındaki bağıntı: ${A}. ${bag}`) : ""}${Y ? P("Yağış yalnız GEFS üyelerinden hesaplanır.") : T.length ? `${P(gun ? `${ara(gun.gun, gun.gun)} haritasında kaynakların payı:` : b.tur === "gunluk" ? "Dönem ortalamasında kaynakların payı:" : "Kaynakların payı:")}<ul class="hm-agr">${T.map((x) => `<li><span>${esc(kaynakAdi(x.ad))}</span><i style="--w:${Math.max(2, 100 * x.agirlik)}%"></i><b class="num">${yz(x.agirlik)}</b></li>`).join("")}</ul>` : ""}${j.tanim && j.tanim.sapma ? P(sapmaSoz(j)) : ""}${P(sinirda(b))}${dizi(b && b.not).filter((x) => !(gun && /^Kaynak payları günlerin ortalaması/.test(x))).map((x) => P(esc(x))).join("")}${b && dizi(b.senaryo).length ? P("Senaryonun yüzdesi, o gidişi gösteren üyelerin payıdır; gerçekleşme olasılığı değildir.") : ""}`);
      const G = n ? dizi(b.gecis).filter((x) => x.den === n.kimlik && x.uye > 0).map((x) => { const c = j.bant.find((y) => dizi(y.senaryo).some((m) => m.kimlik === x.e)); return c && { c, m: c.senaryo.find((m) => m.kimlik === x.e), u: x.uye }; }).filter(Boolean) : [];
      if (G.length) de("Bu gidişteki üyelerin sonraki dönemde dağılımı", `${P(`${ara(G[0].c.ilk, G[0].c.son)} döneminde, üye sayısıyla. Olasılık değildir.`)}<ul>${G.map((x) => `<li>${esc(x.m.ad)}: <b class="num">${x.u}</b> üye</li>`).join("")}</ul>`);
    }
    const A = dizi(j.benzer), ist = (x) => (x && Number.isFinite(x.t850n) ? `${si(x.t850n, 1)}` : "–");
    if (A.length) R.push(`<details class="hm-bil"><summary>Geçmişte buna benzeyen düzenler</summary><div><p>Bugünkü atmosfere en yakın geçmiş günler ve sonrasında İstanbul üstünde 850 hPa sıcaklığının normalden farkı (°C).${dizi(j.benzer_not).map((x) => ` ${esc(x)}`).join("")}</p><div class="hm-tab"><table class="num"><thead><tr><th>${A.some((x) => dizi(x.neden_ad).length) ? "Gün ve en çok<br>benzediği<br>yönler" : "Gün"}</th>${["7", "14", "21", "28", "35"].map((d) => `<th>${d}.<br>gün</th>`).join("")}</tr></thead><tbody>${A.slice(0, 12).map((x) => `<tr><th>${bic({ day: "numeric", month: "short", year: "numeric" }).format(gunu(x.gun))}${dizi(x.neden_ad).length ? `<small>${esc(x.neden_ad.join(", "))}</small>` : ""}</th>${["7", "14", "21", "28", "35"].map((d) => `<td>${ist((x.sonra || {})[d])}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div></details>`);
    // endeks satırı: yalnız kullanıldığı alan adıyla; aralığın altı sıfırı geçmiyorsa katkısı kesin sayılmaz
    const alanSoz = (a) => { const L = [].concat(a || []); return L.length ? `, yalnız ${L.map((x) => (x === "t850" ? "850 hPa sıcaklığında" : x === "z500" ? "500 hPa yüksekliğinde" : x === "msl" ? "yer basıncında" : esc(x))).join(" ve ")}` : ""; };
    const endeks = (x) => {
      const k = (x.katki || {})[olculen(j, q.b, saat)], A = k && dizi(k.aralik), kul = k && k.kullanildi && x.kullanildi !== false, soz = !k ? esc(x.not || "Yalnız bilgi") : kul ? `Bu dönemde kullanıldı${alanSoz(k.alan || x.alan)}${Number.isFinite(k.fark) ? `. Sınamadaki katkısı ${si(100 * k.fark, 1)} puan${A.length ? ` (${si(100 * A[0], 1)} … ${si(100 * A[1], 1)})${A[0] > 0 ? "" : ", katkısı kesin değil"}` : ""}` : ""}.` : "Bu dönemde ek katkısı gösterilemedi, yalnız bilgi.";
      return satir(`<span>${esc(x.ad)}</span><span>${Number.isFinite(x.deger) ? `<b class="num">${si(x.deger, x.b ?? 1)}</b>${x.birim ? ` ${esc(x.birim)}` : ""}` : `<b>${typeof x.deger === "string" ? esc(x.deger) : "veri yok"}</b>`}</span>`, `${soz}${x.canli_not ? ` ${esc(x.canli_not)}` : ""}`);
    };
    const E = dizi(j.endeks); if (E.length) de("Endeksler ve katkıları", `<dl class="hm-end">${E.map(endeks).join("")}</dl>`);
    // komut içeren eski kayıtta tamamlama cümlesi yazılmaz: ekranda geliştirici komutu olmaz
    const Y = dizi(j.eksik); if (Y.length) de("Eksik veriler ve nasıl tamamlanır", `<ul>${Y.map((x) => `<li><b>${esc(x.ne)}</b> ${esc(x.neden)}${x.nasil && !/`/.test(x.nasil) ? ` ${esc(x.nasil)}` : ""}</li>`).join("")}</ul>`);
    return R.join("");
  }
  return { gecerli, OZEL, OLCU, BANT, kayit, urunAdi, kisaAd, kaynak, gunKaydi, vade, sinirda, varMi, acilis, gunleri, isaret, olcum, olculen, kan, kaynakAdi, ALAN, UST, DUZ, bant, senaryo, urun, saatler, pencere, an, ara, katman, uzun, durumu, cubuk, kart, beceri, yz, esc };
})();
if (typeof module !== "undefined") module.exports = HMZ;
