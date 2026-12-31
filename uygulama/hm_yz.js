// Harita motoru (7I, 7J), yapay zekâ haritaları: 35 günlük kendi tahminimizin (yz.json) dönem, senaryo ve kanıt bölümleri. Hesap burada yapılmaz; motorun yazdığı sayılar gösterilir.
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
  // dönem düğmeleri: sabit dönemler tarihiyle. Onlarla örtüşen takvim haftaları kaydırarak izlenir, düğmesi yalnız seçiliyken durur
  const gunSira = (j, b) => { const [x, y] = [b.ilk, b.son].map((g) => Math.round((gunu(g) - gunu(j.gun)) / 864e5)); return `${x}–${y}. gün`; };
  const donemler = (j, sec) => { const T = j.bant.filter((b) => b.takvim && b.kimlik === sec), g = (k) => BANT[k] && bant(j, k), kayan = dizi(j.kayan); return [...["g1", "g2", "h3", "h4", "h5"].filter(g).map((k) => [k, ara(g(k).ilk, g(k).son, true), BANT[k]]), ...T.map((b) => [b.kimlik, ara(b.ilk, b.son, true), new Date(gunu(b.ilk)).getUTCDay() === 1 ? "Takvim haftası" : gunSira(j, b)]), ...(kayan.length ? [["hafta", ara(kayan[0].ilk, kayan.at(-1).son, true), "Kaydırarak izle"]] : [])]; };
  // geliştirilen tahminin (7J) bu haritadaki durumu: "acik" kendi haritası | "ayni" sınamayı geçmedi, temel tahminle aynı | "yok" bu günler ya da bu alan için kurulmadı, temel tahminle aynı | null geliştirilen tahminin kaydı yok
  const SINANAN = { "12,18": "s12", "15,21": "s15", "16,21": "h3", "17,23": "s17", "19,25": "s19", "22,28": "h4", "24,30": "s24", "26,32": "s26", "29,35": "h5" };
  const esBant = (j, w) => (w && j.bant.find((x) => uzun(x.kimlik) && x.ilk === w.ilk && x.son === w.son)) || null;      // günleri kayan haftayla birebir aynı olan sabit dönem
  const motoru = (j, q, saat) => { const A = ((j.yj || {}).motor || {}).acik, a = OLCU[q.f]; if (!A) return null; const k = q.b === "hafta" ? (esBant(j, pencere(j, { ...q, s: null }, saat)) || {}).kimlik || SINANAN[vadesi(j, q, saat).join()] : uzun(q.b) ? q.b : null; return !a || !k ? "yok" : dizi(A[a]).includes(k) ? "acik" : "ayni"; };
  // iki tahminin fark haritası her zaman yeni eksi eskidir, hangisi solda olursa olsun
  const cift = (a, b) => (a === "yz" && b === "yj" ? [b, a] : [a, b]);
  const acilis = (j) => (bant(j, "h3") || j.bant.find((b) => b.takvim) || j.bant[0]).kimlik;
  // geçmiş ölçüm yalnız kendi günlerinindir: haritanın kapsadığı günler ölçülen pencereyle birebir aynı değilse o ölçüm bu harita için yoktur (komşu dönemin sayısı yazılmaz)
  const OLCULEN = { "11,15": "g2", "16,21": "h3", "22,28": "h4", "29,35": "h5" }, vadesi = (j, q, saat) => { const p = pencere(j, { ...q, s: null }, saat), g = (x) => Math.round((gunu(x) - gunu(j.gun)) / 864e5); return p ? [g(p.ilk), g(p.son)] : [Math.floor(saat / 24), Math.floor(saat / 24)]; };
  const olculen = (j, q, saat) => OLCULEN[vadesi(j, q, saat).join()] || null, vadeSoz = ([a, b]) => (a === b ? `${a}. gün` : `${a}–${b}. gün`);
  // haritanın alanının geçmiş başarısı: uzun dönemde pencerenin, ilk 15 günde günün kendi kaydı
  function basari(j, q, saat) { const a = OLCU[q.f], p = pencere(j, { ...q, s: null }, saat), g = !p && gunKaydi(j, q, saat), x = p ? (p.beceri || {})[a] : g && Number.isFinite((g.acc || {})[a]) ? { acc: g.acc[a], aralik: [] } : null; return a && x && Number.isFinite(x.acc) ? { ...x, vade: vadesi(j, q, saat) } : null; }
  function urun(j, q) { if (OZEL[q.s]) return OZEL[q.s]; if (q.s === "yeni") return "yj"; if (q.s === "ayr") return `yj-${q.b}-ayr`; const n = senaryo(j, q); return n ? (q.uye && n.temsil ? n.temsil.urun || n.temsil : n.urun) : q.b === "hafta" && dizi(j.kayan)[0] ? j.kayan[0].urun || "yz" : "yz"; }
  // ulaşan–ulaşmayan farkının kareleri günlüktür ve ürünün kendisindedir: null, "ürünün bütün saatleri" demektir
  function saatler(j, q) { if (q.s === "ayr") return null; if (q.b === "hafta") return dizi(j.kayan).map((k) => k.saat); const b = bant(j, q.b); return b ? b.saat : []; }
  const pencere = (j, q, saat) => (q.s === "ayr" ? null : q.b === "hafta" ? dizi(j.kayan).find((k) => k.saat === saat) : uzun(q.b) ? bant(j, q.b) : null) || null;
  const an = (j, q, saat) => { const p = pencere(j, q, saat); return p ? `${ara(p.ilk, p.son)} ortalaması` : null; };
  // "17–23. gün": haritanın kapsadığı günler
  const gunleri = (j, q, saat) => { const p = pencere(j, q, saat); if (!p) return null; return vadeSoz(vadesi(j, q, saat)); };
  // harita alanı → motorun sınadığı alan; yağışın, payların ve dağılımın ayrı ölçüsü vardır ya da yoktur
  const OLCU = { z: "z500", Z: "z500", t: "t850", T: "t850", p: "msl", P: "msl" };
  // ürünün kaydı: senaryonun haritası kendi senaryosunu, iki tahminin haritası dönemi verir (blokaj ve soğuk payları aynı üyelerden sayılır); tek üye, ölçülen hava ve geçmiş benzerler kimseninkini taşımaz
  const kayit = (j, q, u) => { if (q.b === "hafta") return null; const b = bant(j, q.b); return !b ? null : u === "yz" || u === "yj" ? b : dizi(b.senaryo).find((x) => x.urun === u) || null; };
  // haritaya konacak yerler: blokajı ya da soğuk rezervi olağandan sık gösteren bölgeler, soğuğun yolu. u: çizilen ürün
  function isaret(j, q, u = urun(j, q)) { const x = kayit(j, q, u), f = { z: "blok", Z: "blok", b: "blok", p: "blok", P: "blok", t: "rezerv", T: "rezerv" }[q.f]; if (!x || !f) return null; return { L: dizi(x[f]).map((r) => ({ ...r, tur: f })), yol: f === "rezerv" ? dizi(x.yol) : [] }; }
  // haritanın adı: tam ve kısa (kısa ad karşılaştırma etiketine sığar). Geliştirilen tahmin varsa iki harita her yerde "Temel tahmin" ve "Geliştirilen tahmin" adını taşır
  const urunAdi = (j, q, u) => { const n = kayit(j, q, u); return u === "yz" ? (j.yj ? "Temel tahmin" : "En iyi tahmin") : u === "yj" ? "Geliştirilen tahmin" : /-ayr$/.test(u) ? "Üye gruplarının farkı" : u === "yzg" ? "Gerçekleşen hava (ERA5T ölçümü)" : u === "yzb" ? "Geçmiş benzerlerin ortalaması" : n ? `“${n.ad}” senaryosu (${yz(n.pay)})` : "Temsilî gidiş"; };
  const kisaAd = (j, q, u) => { const n = kayit(j, q, u), S = dizi((bant(j, q.b) || {}).senaryo), e = n && u !== "yz" && S.some((x) => x !== n && yz(x.pay) === yz(n.pay)); return u === "yz" ? (j.yj ? "Temel tahmin" : "En iyi tahmin") : u === "yj" ? "Geliştirilen tahmin" : /-ayr$/.test(u) ? "Grup farkı" : u === "yzg" ? "Gerçekleşen, ölçüm" : u === "yzb" ? "Geçmiş benzerler" : n ? (e ? `${S.indexOf(n) + 1}. senaryo, ${yz(n.pay)}` : `${yz(n.pay)} senaryo`) : "Temsilî gidiş"; };
  const olcum = (j, q, saat) => { const p = pencere(j, q, saat), L = dizi((j.gercek || {}).pencere), g = p || { ilk: new Date(gunu(j.gun) + saat * 36e5).toISOString().slice(0, 10) }; return L.find((x) => x.ilk === g.ilk && x.son === (g.son || g.ilk)) || null; };
  const katman = (q) => ALAN[q.f][uzun(q.b) ? 2 : 1];
  const DURUM = { "kanıtlı": ["iyi", "Geçmiş sınamada işe yaradı"], "zayıf": ["orta", "Kanıt zayıf"], "gösterilemedi": ["yok", "Beceri gösterilemedi"] };
  // yağışın geçmiş sınaması: pencere ortalamasıdır, tek günün haritasına yazılmaz
  const yagisBasari = (j, q, saat) => { const k = pencere(j, { ...q, s: null }, saat) && olculen(j, q, saat); return (k && (j.yagis_beceri || {})[{ g2: "o11" }[k] || k]) || null; };
  // kanıtın gücü açık haritanın alanı içindir: yağışın kendi sınaması var; blokaj payı, belirsizlik, tek üye ve senaryo ayrıca sınanmadı → null
  function durumu(j, q, saat) { if (q.s || q.uye) return null; const p = pencere(j, q, saat) || gunKaydi(j, q, saat) || {}; if (q.f === "y") return (yagisBasari(j, q, saat) || {}).durum || null; const a = OLCU[q.f]; return a ? ((p.beceri || {})[a] || {}).durum || p.durum || null : null; }
  const gunKaydi = (j, q, saat) => dizi((bant(j, q.b) || {}).gunluk).find((x) => 24 * x.d === saat) || null;
  // açık haritanın kaynak payları: günün kendisininki varsa o; endeks satırı yalnız eklendiği alanda sayılır
  function kaynak(j, q, saat) {
    const b = bant(j, q.b), g = gunKaydi(j, q, saat), L = g && dizi(g.kaynak).length ? g.kaynak : dizi(b && b.kaynak), a = OLCU[q.f];
    const D = (x) => x.alan || /^durum:/.test(x.kimlik || ""), S = L.filter((x) => x.agirlik > 0 && (x.alan ? dizi(x.alan).includes(a) : D(x) ? a === "t850" : true)), top = (M) => M.reduce((t, x) => t + x.agirlik, 0), n = top(S.filter(D)), m = top(S.filter((x) => !D(x)));
    // yazılan agirlik üç alanın ortalamasıdır; haritanın payı kendi alanınınkidir (alan_pay). O yoksa endeks satırının payı düşülür, kalan öbür kaynaklara bölünür: toplam her alanda 100 olur
    return { gun: L.length && g && g.kaynak === L ? g : null, L: S.map((x) => ({ ...x, agirlik: Number.isFinite((x.alan_pay || {})[a]) ? x.alan_pay[a] : a && !D(x) && m > 0 ? (x.agirlik / m) * (1 - n) : x.agirlik })).filter((x) => x.agirlik > 0) };
  }
  const sinirda = (b) => { const x = b && [b, b.obek].find((o) => o && o.sinirda), k = x && dizi(x.sinir_k); return !x ? "" : k.length > 1 ? `Senaryo sayısı kesin değil, ${k.join(" ya da ")} olabilir.` : "Senaryo sayısı kesin değil."; };
  const kaynakAdi = (s) => String(s).replace(/^(.+), bugünkü durumundan$/, "$1 durumu");
  const alanAdi = { yagis: "yağış", z500: "500 hPa yüksekliği", t850: "850 hPa sıcaklığı", msl: "yer basıncı", z500n: "500 hPa yüksekliği", t850n: "850 hPa sıcaklığı", msln: "yer basıncı" };
  const beceriSoz = (ad, v) => `${ad} ${s(v.acc, 2)}${dizi(v.aralik).length ? ` (${s(v.aralik[0], 2)}–${s(v.aralik[1], 2)})` : ""}`;
  const ayniVade = (j, q, saat) => { const v = vadeSoz(vadesi(j, q, saat)); return `Bu harita ${v}; geçmiş başarı da ${v} için ölçüldü.`; };

  // o: {fark, iki, bos} ekranın durumu
  function kan(j, q, saat, o = {}) {
    const w = q.b === "hafta" && pencere(j, q, saat), b = bant(j, q.b) || {}, D = DURUM[durumu(j, q, saat)], git = w && w.bant && bant(j, w.bant) ? ` <button data-zb="${esc(w.bant)}">Bu haftanın senaryoları</button>` : "";
    if (o.bos) return "<span>Bu dönemde bu haritanın verisi yok</span>"; if (o.fark) return "<span>İki haritanın farkı, tahmin değil</span>";
    const sag = o.iki === "yzg" ? "<span>Sağdaki harita sonradan ölçülen hava</span>" : o.iki === "yzb" ? "<span>Sağdaki harita geçmişte ne olduğunu gösterir</span>" : "";
    if ((q.s === "yeni" || q.s === "ayr") && o.yeni) return o.yeni + sag; if (q.s === "yeni") return `${motoru(j, q, saat) === "ayni" ? "<span>Temel tahminle aynı: geliştirilen tahmin bu alanda sınamayı geçmedi</span>" : "<span>Temel tahminle aynı: geliştirilen tahmin bu günler için kurulmadı</span>"} ${kan(j, { ...q, s: null }, saat, o)}`; if (OZEL[q.s]) return `<span>${q.s === "gercek" ? "Sonradan ölçülen hava, tahmin değil" : "Geçmişte ne oldu, tahmin değil"}</span>`;
    if (senaryo(j, q)) return `<b class="yok">${q.uye ? "Tek üye, ayrıca sınanmadı" : "Senaryo, ayrıca sınanmadı"}</b> ${sag}`;
    return `${D ? `<b class="${D[0]}">${D[1]}</b> ` : ""}<span>${D ? (q.b === "g2" && !dizi(b.senaryo).length ? ALT.g1 : ALT[q.b] || "Haftalık senaryolar") : q.f === "b" ? "Üye payı, olasılık değil" : /^s/.test(q.f) ? "Üyelerin dağılımı" : ALT[q.b] || "Haftalık senaryolar"}</span>${sag}${git}`;
  }
  // ürünün o alanının saatleri, hangi ızgarada olursa olsun
  const alanSaat = (kat, u, a) => { const e = kat.alan[`${u}/${a}`], iz = e && ["g", "k", "c", "h", "b", "y", "t"].find((x) => e[x]); return iz ? e[iz].saat : []; };
  const varMi = (j, q, kat, f = q.f, u = urun(j, q)) => { const S = alanSaat(kat, u, ALAN[f][3]), Q = saatler(j, q); return Q ? Q.some((x) => S.includes(x)) : S.length > 0; };
  // geliştirilen tahminin düğmesi: haritası temel tahmininkiyle aynıysa bunu üstünde yazar
  const yeniAd = (j, q, kat, saat) => `Geliştirilen tahmin${motoru(j, q, saat) === "acik" ? "" : ` <small>${varMi(j, { ...q, s: null }, kat, q.f, "yj") ? "aynı" : "bu haritada yok"}</small>`}`;
  const ornek = (t) => (t && t.urun) || t, ornekVar = (kat, t) => Object.keys(kat.alan).some((k) => k.startsWith(`${ornek(t)}/`));
  // {urun, alan, saat} biçimindeki harita adresi → {b, s, uye, f, saat}; o ürün ya da alan bu sabahta yoksa null
  function adres(j, x) {
    const f = Object.keys(ALAN).find((k) => ALAN[k][3] === x.alan), u = String(x.urun || ""), ayr = /^yj-(.+)-ayr$/.exec(u); if (!f) return null;
    if (ayr) return bant(j, ayr[1]) ? { b: ayr[1], s: "ayr", f, saat: x.saat } : null;
    if (u === "yz" || u === "yj") { const S = j.bant.filter((b) => dizi(b.saat).includes(x.saat)), b = S.find((y) => y.kimlik === x.b) || S.find((y) => BANT[y.kimlik]) || S[0]; return b ? { b: b.kimlik, s: u === "yj" ? "yeni" : null, f, saat: x.saat } : null; }
    for (const b of j.bant) for (const n of dizi(b.senaryo)) if (n.urun === u || n.temsil && ornek(n.temsil) === u) return { b: b.kimlik, s: n.kimlik, uye: n.urun !== u, f, saat: x.saat };
    return null;
  }
  function cubuk(j, q, kat, senaryolarVar, saat, o) {
    const b = bant(j, q.b), n = senaryo(j, q), S = b ? dizi(b.senaryo) : [], Q = { ...q, s: null }, T = b || q.b === "hafta" ? Object.entries({ yeni: "yj", ...(b ? OZEL : {}) }).filter(([, u]) => Object.keys(ALAN).some((f) => varMi(j, Q, kat, f, u))).map(([k]) => k) : [];
    const F = Object.entries(ALAN).filter(([f]) => varMi(j, q, kat, f));
    return `<div class="hm-bant" role="group" aria-label="Tahmin dönemi">${donemler(j, q.b).map(([k, ad, alt]) => `<button data-zb="${esc(k)}" aria-pressed="${q.b === k}"><b>${ad}</b><small>${alt}</small></button>`).join("")}${senaryolarVar ? '<button data-kip="senaryo"><b>Soğuk sistemi</b><small>izlenen dönem</small></button>' : ""}${o && o.takip ? '<button data-kip="takip"><b>Erken işaretler</b><small>deneysel, sessiz</small></button>' : ""}</div>
<p class="hm-kan">${kan(j, q, saat, o)}</p>
${S.length || T.length ? `<div class="hm-cip snr">${T.includes("yeni") ? `<button data-zs="yeni" aria-pressed="${q.s === "yeni"}"${varMi(j, Q, kat, q.f, "yj") ? "" : " disabled"}>${yeniAd(j, q, kat, saat)}</button>` : ""}<button data-zs="" aria-pressed="${!q.s}">${urunAdi(j, q, "yz")}</button>${q.s === "ayr" ? '<button data-zs="ayr" aria-pressed="true">Üye gruplarının farkı</button>' : ""}${S.map((x) => `<button data-zs="${esc(x.kimlik)}" aria-pressed="${x === n}"><b class="num">${yz(x.pay)}</b> ${esc(x.ad)}</button>`).join("")}${T.includes("benzer") ? `<button data-zs="benzer" aria-pressed="${q.s === "benzer"}">Geçmiş benzerler</button>` : ""}${T.includes("gercek") ? `<button data-zs="gercek" aria-pressed="${q.s === "gercek"}">Gerçekleşen</button>` : ""}</div>${n && n.temsil ? `<div class="hm-cip"><button data-zu="0" aria-pressed="${!q.uye}">Senaryonun ortalaması</button><button data-zu="1" aria-pressed="${!!q.uye}"${ornekVar(kat, n.temsil) ? "" : " disabled"}>Temsilî gidiş</button></div>${ornekVar(kat, n.temsil) ? "" : `<p class="hm-yok">Temsilî gidişin haritası yok. ${esc(K.dusen(kat, ornek(n.temsil)))}.</p>`}` : ""}` : ""}
<div class="hm-cip">${F.map(([k, a]) => `<button data-zf="${k}" aria-pressed="${q.f === k}">${a[0]}</button>`).join("")}</div>`;
  }

  // --- haritanın altındaki bölümler ---
  // uzak haftanın haritası sıfıra değil, son kışların normalden farkına yaklaşır: cümle motorun kendi tanımından gelir
  const sapmaSoz = (j) => { const t = String((j.tanim || {}).sapma || ""); return esc(/^\d/.test(t) ? `Sapmalar ${t}` : t); };
  const satir = (a, b) => `<div><dt>${a}</dt><dd>${b}</dd></div>`;
  function kart(j, q, saat) {
    const b = bant(j, q.b), n = senaryo(j, q), p = b || pencere(j, q, saat), R = [], de = (ad, ic) => R.push(`<details class="hm-bil"><summary>${ad}</summary><div>${ic}</div></details>`), P = (x) => (x ? `<p>${x}</p>` : "");
    if (p) {
      const { gun, L: T } = kaynak(j, q, saat), Y = q.f === "y", yb = yagisBasari(j, q, saat), B = Object.entries({ z500: "z", t850: "t", msl: "p" }).map(([a, f]) => [a, basari(j, { ...q, f }, saat)]).filter(([, x]) => x).map(([a, x]) => beceriSoz(alanAdi[a], x)), bag = "1 tam uyum, 0 bilgi yok demektir; ayraç içi %90 güven aralığıdır.";
      const A = Y ? (yb && dizi(yb.acc).length ? `yağış ${s(yb.acc[0], 2)} (${s(yb.acc[1], 2)}–${s(yb.acc[2], 2)})` : "") : B.join("; ");
      de("Bu tahmin neye dayanıyor", `${j.yj ? P("Buradaki sayılar temel tahminindir; geliştirilen tahmininkiler dönem raporunda.") : ""}${P(A ? ayniVade(j, q, saat) : `${Y ? "Yağışın" : "Tahminin"} geçmiş başarısı tam bu günler (${vadeSoz(vadesi(j, q, saat))}) için ölçülmedi; komşu dönemin sayısı yazılmaz.`)}${A ? P(`Geçmiş kışlarda, o kış hiç görülmeden yapılan sınama. Tahmin edilen ile gerçekleşen harita arasındaki bağıntı: ${A}. ${bag}`) : ""}${Y ? P("Yağış yalnız GEFS üyelerinden hesaplanır.") : T.length ? `${P(gun ? `${ara(gun.gun, gun.gun)} haritasında kaynakların payı:` : b.tur === "gunluk" ? "Dönem ortalamasında kaynakların payı:" : "Kaynakların payı:")}<ul class="hm-agr">${T.map((x) => `<li><span>${esc(kaynakAdi(x.ad))}</span><i style="--w:${Math.max(2, 100 * x.agirlik)}%"></i><b class="num">${yz(x.agirlik)}</b></li>`).join("")}</ul>` : ""}${j.tanim && j.tanim.sapma ? P(sapmaSoz(j)) : ""}${P(sinirda(b))}${dizi(b && b.not).filter((x) => !(gun && /^Kaynak payları günlerin ortalaması/.test(x))).map((x) => P(esc(x))).join("")}${b && dizi(b.senaryo).length ? P("Senaryonun yüzdesi, o gidişi gösteren üyelerin payıdır; gerçekleşme olasılığı değildir.") : ""}`);
      const G = n ? dizi(b.gecis).filter((x) => x.den === n.kimlik && x.uye > 0).map((x) => { const c = j.bant.find((y) => dizi(y.senaryo).some((m) => m.kimlik === x.e)); return c && { c, m: c.senaryo.find((m) => m.kimlik === x.e), u: x.uye }; }).filter(Boolean) : [];
      if (G.length) de("Bu gidişteki üyelerin sonraki dönemde dağılımı", `${P(`${ara(G[0].c.ilk, G[0].c.son)} döneminde, üye sayısıyla. Olasılık değildir.`)}<ul>${G.map((x) => `<li>${esc(x.m.ad)}: <b class="num">${x.u}</b> üye</li>`).join("")}</ul>`);
    }
    const A = dizi(j.benzer), ist = (x) => (x && Number.isFinite(x.t850n) ? `${si(x.t850n, 1)}` : "–");
    const benzerler = (B) => `<div class="hm-tab"><table class="num"><thead><tr><th>${A.some((x) => dizi(x.neden_ad).length) ? "Gün ve en çok<br>benzediği<br>yönler" : "Gün"}</th>${["7", "14", "21", "28", "35"].map((d) => `<th>${d}.<br>gün</th>`).join("")}</tr></thead><tbody>${B.map((x) => `<tr><th>${bic({ day: "numeric", month: "short", year: "numeric" }).format(gunu(x.gun))}${dizi(x.neden_ad).length ? `<small>${esc(x.neden_ad.join(", "))}</small>` : ""}</th>${["7", "14", "21", "28", "35"].map((d) => `<td>${ist((x.sonra || {})[d])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    // dönem raporu varsa oradaki benzer listesi başka yöntemledir: buradaki liste yalnız haritasının günleri olarak adlanır
    if (A.length) de(j.yj ? "“Geçmiş benzerler” haritasının günleri" : "Geçmişte buna benzeyen düzenler", `<p>Bugünkü atmosfere en yakın geçmiş günler ve sonrasında İstanbul üstünde 850 hPa sıcaklığının normalden farkı (°C).${j.yj ? " Temel tahminin listesidir; dönem raporundaki liste gelişim yönüne de bakar, bu yüzden günleri başkadır." : ""}${dizi(j.benzer_not).map((x) => ` ${esc(x)}`).join("")}</p>${benzerler(A.slice(0, 5))}${A.length > 5 ? `<details class="hm-bil ic"><summary>Öbür ${A.slice(5, 12).length} gün</summary><div>${benzerler(A.slice(5, 12))}</div></details>` : ""}`);
    // endeks satırı: yalnız kullanıldığı alan adıyla; aralığın altı sıfırı geçmiyorsa katkısı kesin sayılmaz
    const alanSoz = (a) => { const L = [].concat(a || []); return L.length ? `, yalnız ${L.map((x) => (x === "t850" ? "850 hPa sıcaklığında" : x === "z500" ? "500 hPa yüksekliğinde" : x === "msl" ? "yer basıncında" : esc(x))).join(" ve ")}` : ""; };
    const kay = bant(j, q.b) ? kaynak(j, q, saat).L : [], endeks = (x) => {
      const v = olculen(j, q, saat), k = pencere(j, q, saat) && v && (x.katki || {})[v], A = k && dizi(k.aralik), kul = k && k.kullanildi && x.kullanildi !== false, pay = kay.find((y) => y.kimlik === `durum:${x.kimlik}`), soz = !k ? `${pay ? `Bu haritada payı ${yz(pay.agirlik)}. ` : ""}Katkısı tam bu günler (${vadeSoz(vadesi(j, q, saat))}) için ayrıca ölçülmedi.${pay ? "" : ` ${esc(x.not || "Yalnız bilgi.")}`}` : kul ? `Bu dönemde kullanıldı${alanSoz(k.alan || x.alan)}${Number.isFinite(k.fark) ? `. Sınamadaki katkısı ${si(100 * k.fark, 1)} puan${A.length ? ` (${si(100 * A[0], 1)} … ${si(100 * A[1], 1)})${A[0] > 0 ? "" : ", katkısı kesin değil"}` : ""}` : ""}.` : "Bu dönemde ek katkısı gösterilemedi, yalnız bilgi.";
      return satir(`<span>${esc(x.ad)}</span><span>${Number.isFinite(x.deger) ? `<b class="num">${si(x.deger, x.b ?? 1)}</b>${x.birim ? ` ${esc(x.birim)}` : ""}` : `<b>${typeof x.deger === "string" ? esc(x.deger) : "veri yok"}</b>`}</span>`, `${soz}${x.canli_not ? ` ${esc(x.canli_not)}` : ""}`);
    };
    const E = dizi(j.endeks); if (E.length) de("Endeksler ve katkıları", `<dl class="hm-end">${E.map(endeks).join("")}</dl>`);
    // komut içeren eski kayıtta tamamlama cümlesi yazılmaz: ekranda geliştirici komutu olmaz
    const Y = dizi(j.eksik); if (Y.length) de("Eksik veriler ve nasıl tamamlanır", `<ul>${Y.map((x) => `<li><b>${esc(x.ne)}</b> ${esc(x.neden)}${x.nasil && !/`/.test(x.nasil) ? ` ${esc(x.nasil)}` : ""}</li>`).join("")}</ul>`);
    return R.join("");
  }
  return { gecerli, adres, OZEL, OLCU, BANT, kayit, urunAdi, kisaAd, motoru, esBant, yeniAd, cift, kaynak, gunKaydi, yagisBasari, basari, ayniVade, vadesi, vadeSoz, sinirda, varMi, acilis, gunleri, isaret, olcum, olculen, kan, kaynakAdi, ALAN, UST, DUZ, bant, senaryo, urun, saatler, pencere, an, ara, katman, uzun, durumu, cubuk, kart, yz, esc };
})();
if (typeof module !== "undefined") module.exports = HMZ;
