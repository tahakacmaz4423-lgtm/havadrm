// 35 günlük deneysel rapor: ana tahminden ayrı üretilir, ayrı belgeden (gunluk35/rapor) okunur ve ayrı bölümde gösterilir.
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
  function html(d, gun = bugun()) {
    if (!gecerli(d)) return '<p class="soft">35 günlük deneme raporu henüz yok ya da okunamadı.</p>';
    const D = d.bolum.find((b) => b.ad === DEG), kalan = d.bolum.filter((b) => b !== D && b.ad !== "KISA ÖZET");
    const i = D ? D.satir.findIndex((x) => x.startsWith("Günler ve dönemler")) : -1, ana = D ? (i < 0 ? D.satir : D.satir.slice(0, i)) : [], gunler = i < 0 ? [] : D.satir.slice(i + 1);
    return `<div class="g35n"><b>Deneme raporu</b><p>Uygulamanın ana tahmininden ayrı hazırlanır. Takvimi, olasılıkları ve bildirimleri değiştirmez. Geçmiş isabeti henüz ölçülmedi.</p></div>
<h2>35 günlük rapor, ${esc(gunAd(d.gun))}</h2>
<p class="soft small">Hazırlanma ${esc(an(d.uretim))}, veri kesimi ${esc(an(d.kesim))}.${d.gecmis && d.gecmis.n ? ` Saklanan rapor günü: ${+d.gecmis.n}.` : ""}</p>
${d.gun === gun ? "" : `<p class="g35u">Bugünün raporu henüz yok. Bu, ${esc(gunAd(d.gun))} raporudur.</p>`}${d.tam ? "" : '<p class="g35u">Bazı ana kaynaklar alınamadı; rapor eksik.</p>'}
<div class="pick g35o">${d.ozet.map((x) => `<p>${esc(x)}</p>`).join("")}</div>
${ana.length ? `<h2>Meteorolojik değerlendirme</h2>${ana.map(satir).join("")}` : ""}
${gunler.length ? `<h2>Gün gün ve dönem dönem</h2><p class="soft small">Önde olan sonuç ve onu gösteren model üyeleri</p>${gunler.map(satir).join("")}` : ""}
<h2>Teknik bölümler</h2><p class="soft small" style="margin-bottom:10px">Raporun kalan bütün metni</p>
${kalan.map((b) => `<details><summary><span>${esc(b.ad.length > 3 ? b.ad.charAt(0) + b.ad.slice(1).toLocaleLowerCase("tr") : b.ad)}</span></summary>${b.satir.map(satir).join("")}</details>`).join("")}`;
  }
  // iki belge: gunluk35/rapor (düz metin) ve gunluk35/motor (7G motoru, yapılı ekran). Motorun belgesi okunuyorsa ve rapordan eski değilse yeni ekran çizilir; yoksa eski rapor kalır.
  let R = null, M = null, cizili = "", S, HR = null;      // HR: kart düğmesinden haritaya geçiş; harita kataloğu yoksa null kalır ve düğme çizilmez
  const yeni = () => typeof EKRAN35 !== "undefined" && EKRAN35.gecerli(M) && !(gecerli(R) && R.gun > M.gun);
  function ciz() {
    const el = document.getElementById("g35"), b = document.getElementById("g35b"); if (!el || !b) return;
    b.hidden = !gecerli(R) && !yeni();
    const k = yeni() ? `${M.gun} ${M.uretim} ${bugun()} ${HR && HR.gunler.includes(M.gun) ? "h" : ""}` : ""; if (k && cizili === k) return;                    // ekrandaki belge değişmedi: seçim, açık bölüm ve kart kalır
    const p = el.querySelector && el.querySelector(".e35dlg[open]"); if (p) { if (!p.bekler) { p.bekler = true; p.addEventListener("close", ciz, { once: true }); } return; }      // kart okunurken yenilenmez, kapanınca yenilenir
    if (k) try {
      const L = (x) => [...((el.querySelectorAll && el.querySelectorAll(x)) || [])], ad = (x) => x.querySelector("summary").textContent;
      const acik = cizili ? L("details[open]").map(ad) : [], kart = cizili && S && S.kart, ust = () => { const x = L(`[data-k35="${kart}"]`)[0]; return x && x.getBoundingClientRect().top; }, once = kart ? ust() : undefined;
      S = EKRAN35.bagla(el, M, undefined, S && S.gun === M.gun ? S : undefined, HR && HR.gunler.includes(M.gun) ? { harita: (q) => HR.git(M.gun, q) } : undefined); if (S) S.gun = M.gun;
      for (const x of L("details")) if (acik.includes(ad(x))) x.open = true;
      if (once !== undefined && ust() !== undefined) { scrollBy(0, ust() - once); L(`[data-k35="${kart}"]`)[0].focus({ preventScroll: true }); }
      cizili = k; return;
    } catch { /* bozuk alan ekranı düşürmesin: rapor gösterilir */ b.hidden = !gecerli(R); }
    cizili = ""; el.innerHTML = html(R);
  }
  const geldi = (d) => { R = d; ciz(); }, motorGeldi = (d) => { M = d; ciz(); }, haritaGeldi = (h) => { HR = h; if (M) ciz(); };
  return { geldi, motorGeldi, haritaGeldi, html, gecerli };
})();
if (typeof module !== "undefined") module.exports = GUNLUK35;
