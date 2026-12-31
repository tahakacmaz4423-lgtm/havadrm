// 35 günlük deneysel rapor: ana tahminden ayrı üretilir, ayrı belgelerden (gunluk35/*) okunur ve ayrı bölümde gösterilir. Harita merkezini ve erken takibi de bu dosya, ancak istenince yükler.
const GUNLUK35 = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const TZ = "Europe/Istanbul", DEG = "METEOROLOJİK DEĞERLENDİRME";
  const gunAd = (g) => new Date(g + "T12:00:00Z").toLocaleDateString("tr-TR", { day: "numeric", month: "long", timeZone: "UTC" });
  const an = (t) => new Date(t).toLocaleString("tr-TR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZone: TZ });
  const bugun = () => new Date().toLocaleDateString("en-CA", { timeZone: TZ });
  const gecerli = (d) => !!d && d.sema === 1 && /^\d{4}-\d\d-\d\d$/.test(d.gun) && Array.isArray(d.ozet) && Array.isArray(d.bolum) && d.bolum.every((b) => b && typeof b.ad === "string" && Array.isArray(b.satir));
  // "• Ad: metin" → kalın ad ve metin; girintili satır bir öncekinin devamıdır
  const satir = (x) => {
    const m = /^•\s+([^:]{2,60}):\s+(.+)$/.exec(x), t = esc(x.replace(/^•\s*/, "").trim());
    if (m) return `<p class="g35s"><b>${esc(m[1])}</b>${esc(m[2])}</p>`;
    return `<p class="${/^\s/.test(x) ? "g35i" : x.startsWith("•") ? "g35s" : "g35d"}">${t}</p>`;
  };
  function html(d, gun = bugun(), not = "") {
    if (!gecerli(d)) return '<p class="soft">35 günlük deneme raporu henüz yok ya da okunamadı.</p>';
    const D = d.bolum.find((b) => b.ad === DEG), kalan = d.bolum.filter((b) => b !== D && b.ad !== "KISA ÖZET");
    const i = D ? D.satir.findIndex((x) => x.startsWith("Günler ve dönemler")) : -1, ana = D ? (i < 0 ? D.satir : D.satir.slice(0, i)) : [], gunler = i < 0 ? [] : D.satir.slice(i + 1);
    return `${not ? `<p class="g35u">${esc(not)}</p>` : ""}<div class="g35n"><b>Deneme raporu</b><p>Uygulamanın ana tahmininden ayrı hazırlanır. Takvimi, olasılıkları ve bildirimleri değiştirmez. Geçmiş isabeti henüz ölçülmedi.</p></div>
<h2>35 günlük rapor, ${esc(gunAd(d.gun))}</h2>
<p class="soft small">Hazırlanma ${esc(an(d.uretim))}, veri kesimi ${esc(an(d.kesim))}.${d.gecmis && d.gecmis.n ? ` Saklanan rapor günü: ${+d.gecmis.n}.` : ""}</p>
${d.gun === gun ? "" : `<p class="g35u">Bugünün raporu henüz yok. Bu, ${esc(gunAd(d.gun))} raporudur.</p>`}${d.tam ? "" : '<p class="g35u">Bazı ana kaynaklar alınamadı; rapor eksik.</p>'}
<div class="pick g35o">${d.ozet.map((x) => `<p>${esc(x)}</p>`).join("")}</div>
${ana.length ? `<h2>Meteorolojik değerlendirme</h2>${ana.map(satir).join("")}` : ""}
${gunler.length ? `<h2>Gün gün ve dönem dönem</h2><p class="soft small">Önde olan sonuç ve onu gösteren model üyeleri</p>${gunler.map(satir).join("")}` : ""}
<h2>Teknik bölümler</h2><p class="soft small" style="margin-bottom:10px">Raporun kalan bütün metni</p>
${kalan.map((b) => `<details><summary><span>${esc(b.ad.length > 3 ? b.ad.charAt(0) + b.ad.slice(1).toLocaleLowerCase("tr") : b.ad)}</span></summary>${b.satir.map(satir).join("")}</details>`).join("")}`;
  }
  // --- dosyalar istenince yüklenir; aynı dosya bir kez, düşen dosya yeniden istenebilir ---
  const yuk = {}, $ = (id) => document.getElementById(id);
  const ekle = (ad, yap) => (yuk[ad] ||= new Promise((ok, dus) => { const e = yap(); e.onload = () => ok(); e.onerror = () => { delete yuk[ad]; e.remove(); dus(new Error(ad)); }; document.head.append(e); }));
  const betik = (ad) => ekle(ad, () => Object.assign(document.createElement("script"), { src: ad, async: false })), bicem = (ad) => ekle(ad, () => Object.assign(document.createElement("link"), { rel: "stylesheet", href: ad }));
  const HARITA = ["hm_kaynak.js", "hm_zemin.js", "hm_katman.js", "hm_yz.js", "hm_yorum.js", "hm_7j.js", "hm_7k.js", "hm_ekran.js"];

  // belgeler: R gunluk35/rapor (düz metin), M gunluk35/motor (yapılı ekran), A gunluk35/analiz, I gunluk35/isaret (o sabahın haritaları). Motorun belgesi okunuyorsa ve rapordan eski değilse yeni ekran çizilir; yoksa eski rapor kalır.
  let R = null, M = null, A = null, I = null, cizili = "", S, HR = null, db = null, bagli = false, bekle = false, app = {}, notSaat = 0;
  const yeni = () => typeof EKRAN35 !== "undefined" && EKRAN35.gecerli(M) && !(gecerli(R) && R.gun > M.gun);
  const isaretli = (d) => !!d && d.sema === 1 && /^\d{4}-\d\d-\d\d$/.test(d.gun) && typeof d.surum === "string" && +d.n > 0 && !!d.meta && Array.isArray(d.meta.katalog) && d.meta.katalog.length > 0;
  const neden = (ad) => { const x = I && I.adim && I.adim[ad]; return x && x.durum !== "tamam" && typeof x.neden === "string" ? x.neden : ""; };
  const metaVar = (ad) => !!I && Array.isArray(I.meta[ad]) && I.meta[ad].length > 0;
  const merkez = () => (I ? { gun: I.gun, model: true, yz: metaVar("yz"), nedenYz: neden("yz"), hazir: hm && hm.surum === I.surum ? hm.hazirlar() : null, katVar: (kart, k) => (hm && I && hm.surum === I.surum ? hm.katVar(kart, k) : null) } : HR ? { gun: HR.gunler[0], model: true, yz: true, katVar: () => true } : null);
  // eski rapor yeni ekranın yerine çıkıyorsa nedeni tek cümleyle yazılır. Ayrıntılı analiz rapordan yarım saat kadar sonra gelir: o süre dolmadan "hazırlanamadı" denmez
  const GECIKME = 40 * 6e4, hazirlaniyor = () => { const g = gecerli(R) ? Date.now() - Date.parse(R.uretim) : NaN; return g > -GECIKME && g < GECIKME; };
  const eskiNot = () => (!gecerli(R) || typeof EKRAN35 === "undefined" ? "" : M && !EKRAN35.gecerli(M) || M && yeni() ? "Ayrıntılı analiz okunamadı. Onun yerine sabah raporu gösteriliyor." : (M || bagli) && hazirlaniyor() ? "Ayrıntılı analiz hazırlanıyor. Şimdilik sabah raporu gösteriliyor." : M ? "Ayrıntılı analiz bu sabah hazırlanamadı. Onun yerine sabah raporu gösteriliyor." : bagli ? "Ayrıntılı analiz bu sabah yok. Onun yerine sabah raporu gösteriliyor." : "");
  function secenek() {
    const h = HR && HR.gunler.includes(M.gun) ? (q) => HR.git(M.gun, q) : I ? git : null;      // kartların haritası yalnız aynı sabahın senaryo haritaları varsa
    return { analiz: A, merkez: merkez(), erken: ERK.d, erkenNeden: ERK.neden, ...(h ? { harita: h, kartsiz: h === git && (I.gun !== M.gun || !metaVar("senaryo")) } : {}) };
  }
  function ciz() {
    const el = $("g35"), b = $("g35b"); if (!el || !b) return;
    b.hidden = !gecerli(R) && !yeni() && !I;
    if (bekle && !yeni()) { if (!cizili) el.innerHTML = '<p class="soft g35bk" role="status">Analiz açılıyor.</p>'; return; }
    const k = yeni() ? [M.gun, M.uretim, bugun(), I ? I.surum : "", A ? A.uretim : "", HR && HR.gunler.includes(M.gun) ? "h" : ""].join(" ") : ""; if (k && cizili === k) return;                    // ekrandaki belge değişmedi: seçim, açık bölüm ve kart kalır
    const p = el.querySelector && el.querySelector(".e35dlg[open]"); if (p) { if (!p.bekler) { p.bekler = true; p.addEventListener("close", ciz, { once: true }); } return; }      // kart okunurken yenilenmez, kapanınca yenilenir
    if (k) try {
      const L = (x) => [...((el.querySelectorAll && el.querySelectorAll(x)) || [])], ad = (x) => x.querySelector("summary").textContent;
      const eski = cizili ? L("details").map((x) => [ad(x), x.open]) : [], sabit = () => L("[data-k35], .e35bl").find((x) => x.getBoundingClientRect().bottom > 80), t = cizili && scrollY > 200 ? sabit() : null, no = t && (t.id ? "#" + t.id : `[data-k35="${t.dataset.k35}"]`), once = t && t.getBoundingClientRect().top;
      if (!ERK.gun || ERK.gun !== (I || {}).surum) erkenSifir();
      const kart = cizili && S && document.activeElement && document.activeElement.dataset && document.activeElement.dataset.k35;
      S = EKRAN35.bagla(el, M, undefined, S && S.gun === M.gun ? S : undefined, secenek()); if (S) S.gun = M.gun;
      for (const x of L("details")) { const e = eski.find(([a]) => a === ad(x)); if (e) x.open = e[1]; }
      if (no && L(no)[0]) scrollBy(0, L(no)[0].getBoundingClientRect().top - once); if (kart !== undefined && kart !== false && kart !== null && L(`[data-k35="${kart}"]`)[0]) L(`[data-k35="${kart}"]`)[0].focus({ preventScroll: true });
      cizili = k; erkenIzle(el); return;
    } catch (e) { /* bozuk alan ekranı düşürmesin: rapor gösterilir */ console.warn("35 gün ekranı çizilemedi:", e); b.hidden = !gecerli(R); }
    cizili = ""; el.innerHTML = html(R, undefined, eskiNot()); if (notSaat) clearTimeout(notSaat); if ((M || bagli) && hazirlaniyor()) notSaat = setTimeout(ciz, Date.parse(R.uretim) + GECIKME - Date.now() + 1000);
  }

  // --- erken sistem takibi: bölüme yaklaşınca yüklenir ---
  let ERK = { d: null, neden: "" }, goz = null, depo = null;
  const depoAl = async () => { if (!depo || depo.surum !== I.surum) { await betik("hm_kaynak.js"); depo = Object.assign(HMV.depo(db, I, { yenilendi: isaretGeldi }), { surum: I.surum }); } return depo; };
  function erkenSifir() { ERK = I && M && I.gun === M.gun && metaVar("ye") ? { d: "bekle", gun: I.surum, neden: "" } : { d: null, gun: (I || {}).surum, neden: I && M && I.gun !== M.gun ? "Bu sabahın erken işaretleri henüz yok." : neden("erken") }; }
  function erkenIzle(el) {
    if (goz) { goz.disconnect(); goz = null; } const yer = el.querySelector && el.querySelector("#b35-erken"); if (!yer || ERK.d !== "bekle" || typeof IntersectionObserver === "undefined") return;
    goz = new IntersectionObserver((L) => { if (L.some((x) => x.isIntersecting)) { goz.disconnect(); goz = null; erkenAc(el); } }, { rootMargin: "500px 0px" }); goz.observe(yer);
  }
  async function erkenAc(el) {
    const s = I.surum;
    try { const [d] = await Promise.all([depoAl().then((x) => x.json(`${I.gun}/ye.json`)), betik("erken7k.js"), bicem("erken7k.css")]); if (!I || I.surum !== s) return; ERK = ERKEN7K.gecerli(d) ? { d: EKRAN35.sozlu(d), gun: s, neden: "" } : { d: null, gun: s, neden: "Erken işaret kayıtları okunamadı." }; }
    catch { ERK = { d: null, gun: s, neden: "Erken işaret kayıtları indirilemedi. Bağlantı gelince sayfayı yeniden aç." }; }
    const alt = el.querySelector("#b35-bilim"); if (!alt || !yeni()) return; const ust = alt.getBoundingClientRect().top; EKRAN35.erkenKur(el, secenek()); if (ust < innerHeight) scrollBy(0, alt.getBoundingClientRect().top - ust);      // bölüm yukarıda kaldıysa okunan yer kaymaz
  }

  // --- harita merkezi: ilk açılışta betikler ve o sabahın kataloğu iner ---
  let hm = null, aciliyor = null, donus = null;
  const durum = (h) => { const e = $("hmdurum"); if (!e) return; e.hidden = !h; e.innerHTML = h || ""; const b = e.querySelector("button"); if (b) b.onclick = () => { if (hm) yenile(); else haritaAc(); }; };
  function haritaAc() {
    if (!I) return Promise.resolve(null); if (hm) return Promise.resolve(hm); if (aciliyor) return aciliyor;
    durum('<p role="status">Haritalar açılıyor.</p>');
    aciliyor = (async () => {
      const s = I.surum, gun = I.gun; await Promise.all([bicem("hm.css"), ...HARITA.map(betik)]);
      const h = await HM.kur($("hm"), { src: await depoAl(), gun }); if (!h) throw new Error("katalog"); h.surum = s; hm = h; durum(I && I.surum !== s ? YENI : ""); kisayol(); return h;
    })().catch((e) => { console.warn("harita merkezi açılamadı:", e); depo = null; const x = $("hm"); if (x) x.hidden = true; durum("<p>Haritalar açılamadı. Bağlantını denetle.</p><button>Yeniden dene</button>"); return null; }).finally(() => { aciliyor = null; });
    return aciliyor;
  }
  const YENI = "<p>Bu sabahın haritaları geldi.</p><button>Yeni haritaları aç</button>";
  // açık haritanın altından veri değişmez: yeni sabah gelince kullanıcı ister, merkez baştan kurulur
  function yenile(q) { const e = $("hm"), y = document.createElement("div"); y.id = "hm"; y.hidden = true; document.documentElement.classList.remove("hm-kilit"); e.replaceWith(y); hm = null; depo = null; return haritaAc(); }
  // karttan haritaya: dönüşte sayfa bırakılan yerde açılır
  async function git(q) {
    donus = { y: scrollY }; const d = $("hmdon"); if (d) d.hidden = false; app.bolumSec("harita"); const ustte = () => (d || $("bolum")).scrollIntoView({ block: "start" }), y0 = (ustte(), scrollY);
    if (hm && I && hm.surum !== I.surum) await yenile(); const h = await haritaAc(); if (!h) return false; const o = await h.git(q); if (Math.abs(scrollY - y0) < 8) ustte();      // ilk açılışta sayfa harita gelince uzar; kullanıcı kaydırdıysa dokunulmaz
    if (!o) durum("<p>Bu harita bu sabah yok. Eldeki haritalar açıldı.</p>"); else if (hm === h && h.surum === (I || {}).surum) durum(""); return o;
  }
  // katalog ancak harita merkeziyle iner: o sabah çizilemeyen kısayollar ilk açılıştan sonra analiz sayfasından kalkar
  function kisayol() { const el = $("g35"); if (!el || !el.querySelectorAll || !I || hm.surum !== I.surum) return; const V = hm.hazirlar(); for (const b of el.querySelectorAll('#b35-model .e35hz [data-q]')) b.hidden = !V.includes(JSON.parse(b.dataset.q).ad); if (el.querySelector("[data-harita]")) for (const [k, ad, sor] of [["senaryo", "harita", "[data-harita]"], ["ayrisma", "haritaAyrisma", "[data-harita-ayrisma]"], ["degisim", "haritaDegisim", "[data-harita-degisim]"]]) for (const b of el.querySelectorAll(sor)) b.hidden = !hm.katVar(+b.dataset[ad], k, b.dataset.senaryo); }
  function don() { const y = donus ? donus.y : 0; donus = null; const d = $("hmdon"); if (d) d.hidden = true; app.bolumSec("gunluk35"); scrollTo(0, y); }
  const haritaVar = () => !!I;

  // --- belgeler ---
  const geldi = (d) => { R = d; ciz(); }, motorGeldi = (d) => { bekle = false; M = d; ciz(); }, analizGeldi = (d) => { A = d; if (M) ciz(); }, haritaGeldi = (h) => { HR = h; if (M) ciz(); };
  function isaretGeldi(d) { const eski = I; I = isaretli(d) ? d : null; if (app.haritaDegisti) app.haritaDegisti(); if (hm && I && hm.surum !== I.surum) durum(YENI); if (!eski !== !I || eski && I && eski.surum !== I.surum) ciz(); }
  // uygulama: açılışta yalnız işaret dinlenir; analiz belgeleri bölüm ilk açıldığında istenir
  function baglan(vt, x) { db = vt; app = x || {}; db.doc("gunluk35/isaret").onSnapshot((s) => isaretGeldi(s.exists ? s.data() : null), () => { /* harita kaydı okunamazsa sayfanın kalanı etkilenmez */ }); if (acik) ac(); }
  let acik = false;
  function ac() {
    acik = true; if (!db || bagli) return; bagli = true; bekle = true; setTimeout(() => { if (bekle) { bekle = false; ciz(); } }, 6000); ciz();
    db.doc("gunluk35/motor").onSnapshot((s) => motorGeldi(s.exists ? s.data() : null), () => motorGeldi(M));
    db.doc("gunluk35/analiz").onSnapshot((s) => analizGeldi(s.exists ? s.data() : null), () => { /* ek bölümler okunamazsa ekran motor belgesiyle çizilir */ });
  }
  if (typeof document !== "undefined" && document.querySelectorAll) setInterval(() => { if (!document.hidden && typeof EKRAN35 !== "undefined") for (const e of document.querySelectorAll("#g35 [data-yas]")) e.textContent = EKRAN35.yas(e.dataset.yas); }, 60000);
  return { geldi, motorGeldi, analizGeldi, isaretGeldi, haritaGeldi, html, gecerli, baglan, ac, haritaAc, haritaVar, don, betik };
})();
if (typeof module !== "undefined") module.exports = GUNLUK35;
