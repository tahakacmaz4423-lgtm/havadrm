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
  // haritaya konacak yerler: blokajı ya da soğuk rezervi olağandan sık gösteren bölgeler, soğuğun yolu
  function isaret(j, q) { const x = OZEL[q.s] || q.uye || q.b === "hafta" ? null : senaryo(j, q) || bant(j, q.b), f = { z: "blok", Z: "blok", b: "blok", p: "blok", P: "blok", t: "rezerv", T: "rezerv" }[q.f]; if (!x || !f) return null; const L = dizi(x[f]).map((r) => ({ ...r, tur: f })); return { L, yol: f === "rezerv" ? dizi(x.yol) : [] }; }
  const olcum = (j, q, saat) => { const p = pencere(j, q, saat), L = dizi((j.gercek || {}).pencere), g = p || { ilk: new Date(gunu(j.gun) + saat * 36e5).toISOString().slice(0, 10) }; return L.find((x) => x.ilk === g.ilk && x.son === (g.son || g.ilk)) || null; };
  const katman = (q) => ALAN[q.f][uzun(q.b) ? 2 : 1];
  const DURUM = { "kanıtlı": ["iyi", "Geçmiş sınamada işe yaradı"], "zayıf": ["orta", "Kanıt zayıf"], "gösterilemedi": ["yok", "Beceri gösterilemedi"] };
  const durumu = (j, q, saat) => (pencere(j, q, saat) || bant(j, q.b) || {}).durum;
  const kaynakAdi = (s) => String(s).replace(/^(.+), bugünkü durumundan$/, "$1 durumu");
  const alanAdi = { z500: "500 hPa yüksekliği", t850: "850 hPa sıcaklığı", msl: "yer basıncı", z500n: "500 hPa yüksekliği", t850n: "850 hPa sıcaklığı", msln: "yer basıncı" };
  const beceri = (b) => Object.entries((b && b.beceri) || {}).filter(([, v]) => v && Number.isFinite(v.acc)).map(([a, v]) => `${alanAdi[a] || a} ${s(v.acc, 2)}${dizi(v.aralik).length ? ` (${s(v.aralik[0], 2)}–${s(v.aralik[1], 2)})` : ""}`);

  function kan(j, q, saat) { const D = DURUM[durumu(j, q, saat)], w = q.b === "hafta" && pencere(j, q, saat), t = OZEL[q.s] ? (q.s === "gercek" ? "Sonradan ölçülen hava, tahmin değil" : "Geçmişte ne oldu, tahmin değil") : (q.b === "g2" && !dizi((bant(j, q.b) || {}).senaryo).length ? ALT.g1 : ALT[q.b] || "Haftalık senaryolar"); return OZEL[q.s] ? `<span>${t}</span>` : `${D ? `<b class="${D[0]}">${D[1]}</b> ` : ""}<span>${t}</span>${w && w.bant && bant(j, w.bant) ? ` <button data-zb="${esc(w.bant)}">Bu haftanın senaryoları</button>` : ""}`; }
  function cubuk(j, q, kat, senaryolarVar, saat) {
    const b = bant(j, q.b), n = senaryo(j, q), S = b ? dizi(b.senaryo) : [], U = urun(j, q), e = kat.alan, saati = (u) => { const x = Object.keys(e).find((a) => a.startsWith(u + "/") && e[a].b); return x ? e[x].b.saat : []; }, T = b ? Object.entries(OZEL).filter(([, u]) => b.saat.some((x) => saati(u).includes(x))).map(([k]) => k) : [];
    const F = Object.entries(ALAN).filter(([, a]) => e[`${U}/${a[3]}`]);
    return `<div class="hm-bant" role="group" aria-label="Tahmin dönemi">${donemler(j).map(([k, ad, alt]) => `<button data-zb="${esc(k)}" aria-pressed="${q.b === k}"><b>${ad}</b><small>${alt}</small></button>`).join("")}${senaryolarVar ? '<button data-kip="senaryo"><b>Soğuk sistemi</b><small>izlenen dönem</small></button>' : ""}</div>
<p class="hm-kan">${kan(j, q, saat)}</p>
${S.length || T.length ? `<div class="hm-cip snr"><button data-zs="" aria-pressed="${!q.s}">En iyi tahmin</button>${S.map((x) => `<button data-zs="${esc(x.kimlik)}" aria-pressed="${x === n}"><b class="num">${yz(x.pay)}</b> ${esc(x.ad)}</button>`).join("")}${T.includes("benzer") ? `<button data-zs="benzer" aria-pressed="${q.s === "benzer"}">Geçmiş benzerler</button>` : ""}${T.includes("gercek") ? `<button data-zs="gercek" aria-pressed="${q.s === "gercek"}">Gerçekleşen</button>` : ""}</div>${n && n.temsil ? `<div class="hm-cip"><button data-zu="0" aria-pressed="${!q.uye}">Senaryonun ortalaması</button><button data-zu="1" aria-pressed="${!!q.uye}">Temsilî gidiş</button></div>` : ""}` : ""}
<div class="hm-cip">${F.map(([k, a]) => `<button data-zf="${k}" aria-pressed="${q.f === k}">${a[0]}</button>`).join("")}</div>`;
  }

  // --- haritanın altındaki bölümler ---
  const satir = (a, b) => `<div><dt>${a}</dt><dd>${b}</dd></div>`;
  function kart(j, q, saat) {
    const b = bant(j, q.b), n = senaryo(j, q), R = [];
    if (b) {
      const B = beceri(b), T = dizi(b.kaynak).filter((x) => x.agirlik > 0);
      R.push(`<details class="hm-bil"><summary>Bu tahmin neye dayanıyor</summary><div>${B.length ? `<p>Geçmiş kışlarda, o kış hiç görülmeden yapılan sınama. Tahmin haritasıyla gerçekleşen harita arasındaki bağıntı: ${B.join("; ")}. 1 tam uyum, 0 bilgi yok demektir; ayraç içi %90 güven aralığıdır.</p>` : ""}${T.length ? `<ul class="hm-agr">${T.map((x) => `<li><span>${esc(kaynakAdi(x.ad))}</span><i style="--w:${Math.max(2, 100 * x.agirlik)}%"></i><b class="num">${yz(x.agirlik)}</b></li>`).join("")}</ul>` : ""}${dizi(b.not).map((x) => `<p>${esc(x)}</p>`).join("")}${dizi(b.senaryo).length ? "<p>Senaryonun yüzdesi, o gidişi gösteren üyelerin payıdır; gerçekleşme olasılığı değildir.</p>" : ""}</div></details>`);
    }
    const A = dizi(j.benzer), ist = (x) => (x && Number.isFinite(x.t850n) ? `${si(x.t850n, 1)}` : "–");
    if (A.length) R.push(`<details class="hm-bil"><summary>Geçmişte buna benzeyen düzenler</summary><div><p>Bugünkü atmosfere en yakın geçmiş günler ve sonrasında İstanbul üstünde 850 hPa sıcaklığının normalden farkı (°C).${dizi(j.benzer_not).map((x) => ` ${esc(x)}`).join("")}</p><div class="hm-tab"><table class="num"><thead><tr><th>Gün</th>${["7", "14", "21", "28", "35"].map((d) => `<th>${d}. gün</th>`).join("")}</tr></thead><tbody>${A.slice(0, 12).map((x) => `<tr><th>${bic({ day: "numeric", month: "short", year: "numeric" }).format(gunu(x.gun))}</th>${["7", "14", "21", "28", "35"].map((d) => `<td>${ist((x.sonra || {})[d])}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div></details>`);
    const E = dizi(j.endeks); if (E.length) R.push(`<details class="hm-bil"><summary>Endeksler ve katkıları</summary><div><dl class="hm-end">${E.map((x) => { const k = (x.katki || {})[olculen(j, q.b, saat)]; return satir(`${esc(x.ad)}${Number.isFinite(x.deger) ? ` <b class="num">${si(x.deger, x.b ?? 1)}</b>${x.birim ? ` ${esc(x.birim)}` : ""}` : typeof x.deger === "string" ? ` <b>${esc(x.deger)}</b>` : ' <b>veri yok</b>'}`, k ? (k.kullanildi ? `Bu dönemde kullanıldı${Number.isFinite(k.fark) ? `, sınamadaki katkısı ${si(100 * k.fark, 1)} puan${dizi(k.aralik).length ? ` (${si(100 * k.aralik[0], 1)} … ${si(100 * k.aralik[1], 1)})` : ""}` : ""}` : "Bu dönemde ek katkısı gösterilemedi, yalnız bilgi") : esc(x.not || "Yalnız bilgi")); }).join("")}</dl></div></details>`);
    const Y = dizi(j.eksik); if (Y.length) R.push(`<details class="hm-bil"><summary>Eksik veriler ve nasıl tamamlanır</summary><div><ul>${Y.map((x) => `<li><b>${esc(x.ne)}</b> ${esc(x.neden)}${x.nasil ? ` ${esc(x.nasil)}` : ""}</li>`).join("")}</ul></div></details>`);
    return R.join("");
  }
  return { gecerli, OZEL, BANT, acilis, gunleri, isaret, olcum, olculen, kan, kaynakAdi, ALAN, UST, DUZ, bant, senaryo, urun, saatler, pencere, an, ara, katman, uzun, durumu, cubuk, kart, beceri, yz, esc };
})();
if (typeof module !== "undefined") module.exports = HMZ;
