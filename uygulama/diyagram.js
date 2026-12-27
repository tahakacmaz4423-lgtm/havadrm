// İstanbul topluluk diyagramı: üstte 1500 m (850 hPa) sıcaklığı, altta 6 saatlik yağış. Yalnız çizim; veri forecast/diyagram.
const DIYAGRAM = (() => {
  const L = 28, R = 354, T0 = 12, T1 = 206, P0 = 226, P1 = 286, K0 = 322, KH = 24, KY = 28, K1 = K0 + KH + 34, SAAT = 36e5;   // K: kar yüzdesi satırları
  const KES = { aifs: "7 4" };                       // AIFS de Avrupa'nın: aynı mavi, kesik çizgi (dördüncü renk renk körlüğü sınavını geçmiyor)
  const RENK = { ecmwf: "light-dark(#257de0,#338ced)", aifs: "light-dark(#257de0,#338ced)", gfs: "light-dark(#f47230,#e76624)", gem: "light-dark(#00b894,#00a888)" };
  const ort = (a, i) => { let s = 0, n = 0; for (const u of a) if (u[i] != null) { s += u[i]; n++; } return n ? s / n / 10 : null; };
  const dilim = (a, i, q) => { const v = a.map((u) => u[i]).filter((x) => x != null).sort((x, y) => x - y); if (!v.length) return null; const k = q * (v.length - 1), j = Math.floor(k); return (v[j] + (v[Math.min(j + 1, v.length - 1)] - v[j]) * (k - j)) / 10; };
  const yol = (P) => { let s = "", on = false; for (const [x, y] of P) { if (y == null) { on = false; continue; } s += (on ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1); on = true; } return s; };
  const ms = (iso) => Date.parse(iso.slice(0, 13) + ":00:00Z");          // yerel saat, takvim aritmetiği için UTC sayılır
  function olcek(d, mods, gun) {
    const a = Date.parse(d.generated.slice(0, 10) + "T00:00:00Z"), b = a + gun * 864e5, X = (t) => L + (R - L) * (t - a) / (b - a);
    let lo = -12, hi = 8, pm = 5;
    for (const m of mods) { const t0 = ms(m.t0); m.t.forEach((u, k) => u.forEach((v, i) => { if (v == null || t0 + i * d.adim * SAAT > b) return; lo = Math.min(lo, v / 10); hi = Math.max(hi, v / 10); if (mods.length === 1) pm = Math.max(pm, m.p[k][i] / 10); })); if (mods.length > 1) m.t[0].forEach((_, i) => { pm = Math.max(pm, ort(m.p, i)); }); }
    lo = Math.floor(lo / 4) * 4; hi = Math.ceil(hi / 4) * 4; pm = Math.min(pm, 30);
    return { a, b, X, lo, hi, pm, Y: (v) => T1 - (T1 - T0) * (v - lo) / (hi - lo), P: (v) => P1 - (P1 - P0) * Math.min(v, pm) / pm };
  }
  // Kar yağdıran üyelerin yüzdesi. 16 günde her gün, 35 günde üçer günlük dilim: o dilimde en az bir kez kar yağdıran üye payı
  const dilimG = (gun) => (gun > 16 ? 3 : 1);
  function karPay(m, a, k, n, alan = "karg") {
    const s = new Set(), G = []; let var_ = 0, G0 = m[alan], uye = m.uye;
    for (let i = k; i < k + n; i++) { const g = new Date(a + i * 864e5).toISOString().slice(0, 10); if (G0[g]) G.push(g); }
    // Üye numarası yalnız kendi koşusunda aynı üyedir: günleri ayrı koşulara düşen dilim tek koşudan okunur, öyle bir koşu yoksa sayılmaz
    if (m.kosug && G.length > 1 && (G.some((g) => m.kosug[g] == null) || new Set(G.map((g) => m.kosug[g])).size > 1)) {
      const e = alan === "karg" && (m.kargek || []).find((x) => G.every((g) => x.gun[g])); if (!e) return null;
      G0 = e.gun; uye = e.uye;
    }
    for (const g of G) { var_++; G0[g].forEach((u) => s.add(u)); }
    return var_ && (alan === "karg" || var_ === n) ? s.size / uye : null;
  }
  const kutu = (x, gen, y, v) => { const dol = Math.min(100, 2 * v); return `<rect x="${(x + .75).toFixed(1)}" y="${y}" width="${(gen - 1.5).toFixed(1)}" height="${KH}" rx="4" style="fill:color-mix(in oklab,var(--dolgu) ${dol}%,var(--surf))"/><text x="${(x + gen / 2).toFixed(1)}" y="${y + KH / 2 + 4}" text-anchor="middle" class="ky${dol > 72 ? " ak" : v ? " var" : ""}${v > 99 ? " yuz" : ""}">${v}</text>`; };
  // Kar ya da karla karışık: tek satır; birden çok modelde eşit ağırlıklı ortalama. Yalnız ölçümde işe yaradığı ilk günler gelir
  function karmaSatir(mods, a, gun, y) {
    const n = dilimG(gun), w = (R - L) * n / gun; let s = `<text x="${L}" y="${y - 9}">Karla karışık da sayılınca, %${mods.length > 1 ? " (ortalama)" : ""}${n > 1 ? ` (${n} günlük)` : ""}</text>`;
    for (let k = 0; k * n < gun; k++) {
      const V = mods.map((m) => karPay(m, a, k * n, n, "karmag")).filter((p) => p != null);
      if (V.length) s += kutu(L + k * w, Math.min(w, R - L - k * w), y, Math.round(100 * V.reduce((x, p) => x + p, 0) / V.length));
    }
    return s;
  }
  function karSatir(mods, a, gun, secim) {
    const K0 = K1;
    if (!mods.length) return "";
    const n = dilimG(gun), w = (R - L) * n / gun;
    let s = `<text x="${L}" y="${K0 - 9}">Kar yağdıran üyeler, %${n > 1 ? ` (${n} günlük)` : ""}</text>`;
    mods.forEach((m, j) => {
      const y = K0 + j * KY;
      s += secim === "hepsi" ? `<circle cx="${L - 12}" cy="${y + KH / 2}" ${KES[m.key] ? `r="4" fill="none" stroke="${RENK[m.key]}" stroke-width="2"` : `r="5" fill="${RENK[m.key]}"`}/>` : "";
      for (let k = 0; k * n < gun; k++) {
        const p = karPay(m, a, k * n, n); if (p == null) continue;
        s += kutu(L + k * w, Math.min(w, R - L - k * w), y, Math.round(100 * p));
      }
    });
    return s;
  }
  // günün (35 günde 3 günün) ortalama 850 hPa sıcaklığı; birden çok modelde modeller eşit ağırlıklı
  function sicSatir(mods, a, gun) {
    const n = dilimG(gun), w = (R - L) * n / gun; let s = `<text x="${L}" y="${K0 - 9}">1500 m (850 hPa) ortalama sıcaklık, °C${n > 1 ? " (3 günlük)" : ""}</text>`;
    for (let k = 0; k * n < gun; k++) {
      const b = a + k * n * 864e5, V = [];
      for (const m of mods) { const t0 = Date.parse(m.t0 + ":00Z"), g = []; for (let i = 0; i < m.t[0].length; i++) { const t = t0 + i * 6 * SAAT; if (t >= b && t < b + n * 864e5) g.push(ort(m.t, i)); } if (g.length >= 3) V.push(g.reduce((x, y) => x + y, 0) / g.length); }
      if (!V.length) continue;
      const v = Math.round(V.reduce((x, y) => x + y, 0) / V.length), x = L + k * w, gen = Math.min(w, R - x), dol = v <= -8 ? 100 : v <= -5 ? 45 : v <= -2 ? 20 : 0;
      s += `<rect x="${(x + .75).toFixed(1)}" y="${K0}" width="${(gen - 1.5).toFixed(1)}" height="${KH}" rx="4" style="fill:color-mix(in oklab,var(--dolgu) ${dol}%,var(--surf))"/><text x="${(x + gen / 2).toFixed(1)}" y="${K0 + KH / 2 + 4}" text-anchor="middle" class="ky${dol > 72 ? " ak" : " var"}${v < -9 && n === 1 ? " yuz" : ""}">${String(v).replace("-", "−")}</text>`;
    }
    return s;
  }
  function ciz(el, d, secim, gun, ad) {
    const mods = secim === "hepsi" ? d.modeller : d.modeller.filter((m) => m.key === secim), o = olcek(d, mods, gun), { X, Y, P, a, b, lo, hi, pm } = o, eksi = (v) => String(v).replace("-", "−");
    let s = `<rect x="${L}" y="${Y(-8)}" width="${R - L}" height="${T1 - Y(-8)}" fill="var(--dolgu)" opacity=".1"/>`;
    for (let v = lo; v <= hi; v += hi - lo > 28 ? 8 : 4) s += `<path d="M${L} ${Y(v)}H${R}" stroke="var(--rule)"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${eksi(v)}</text>`;
    for (const v of [0, pm]) s += `<path d="M${L} ${P(v)}H${R}" stroke="var(--rule)"/><text x="${L - 6}" y="${P(v) + 4}" text-anchor="end">${Math.round(v)}</text>`;
    const kars = mods.filter((m) => m.karg), KS = kars.length, karmas = mods.filter((m) => m.karmag), KM = K1 + KS * KY + 30, alt = karmas.length ? KM + KY : KS ? K1 + KS * KY : K0 + KY, H = alt + 32;
    for (let k = 0; k < gun; k++) { const t = a + k * 864e5, g = new Date(t), et = gun > 16 ? k % 7 === 0 : k % 3 === 0; if (et) s += `<path d="M${X(t)} ${T0}V${P1}" stroke="var(--rule)"/><text x="${X(t)}" y="${alt + 17}" text-anchor="${k ? "middle" : "start"}">${ad(g.toISOString().slice(0, 10))}</text>`; }
    const uc = (m, f) => m.t[0].map((_, i) => [ms(m.t0) + i * d.adim * SAAT, i]).filter(([t]) => t <= b).map(([t, i]) => [X(t), f(i)]);
    const kes = (v, F) => (v == null ? null : F(v));
    if (secim === "hepsi") for (const m of mods.filter((m) => !KES[m.key])) {
      const ust = uc(m, (i) => kes(dilim(m.t, i, 0.9), Y)).filter((p) => p[1] != null), alt = uc(m, (i) => kes(dilim(m.t, i, 0.1), Y)).filter((p) => p[1] != null);
      s += `<path d="${yol(ust)}L${alt.reverse().map((p) => p[0].toFixed(1) + " " + p[1].toFixed(1)).join("L")}Z" fill="${RENK[m.key]}" opacity=".13"/>`;
    } else for (const m of mods) {
      s += `<path d="${m.t.map((u) => yol(uc(m, (i) => kes(u[i], (v) => Y(v / 10))))).join("")}" fill="none" stroke="var(--dolgu)" stroke-width=".9" opacity=".5"/>`;
      s += `<path d="${m.p.map((u) => yol(uc(m, (i) => P(u[i] / 10)))).join("")}" fill="none" stroke="var(--dolgu)" stroke-width=".9" opacity=".5"/>`;
    }
    const nr = d.normal.map((v, k) => [a + (k + 0.5) * 864e5, v]).filter(([t]) => t <= b);
    s += `<path d="${yol(nr.map(([t, v]) => [X(t), Y(v)]))}" fill="none" stroke="var(--soft)" stroke-width="2" stroke-dasharray="5 4"/>`;
    for (const m of mods) {
      const c = secim === "hepsi" ? RENK[m.key] : "var(--ink)", k = secim === "hepsi" && KES[m.key] ? ` stroke-dasharray="${KES[m.key]}"` : "";
      if (secim !== "hepsi" && m.ana) s += `<path d="${yol(uc(m, (i) => kes(m.ana[i], (v) => Y(v / 10))))}" fill="none" stroke="${RENK.gfs}" stroke-width="1.8"/>`;
      s += `<path d="${yol(uc(m, (i) => kes(ort(m.t, i), Y)))}" fill="none" stroke="${c}" stroke-width="2.6" stroke-linejoin="round"${k}/><path d="${yol(uc(m, (i) => P(ort(m.p, i) || 0)))}" fill="none" stroke="${c}" stroke-width="2"${k}/>`;
    }
    s += `<text x="${L + 5}" y="${T1 - 6}" class="et5">−8° altı: kar için yeterli soğuk</text><text x="${L + 5}" y="${T0 + 11}">1500 m sıcaklığı, °C</text><text x="${L + 5}" y="${P0 + 10}">Yağış, mm / 6 saat</text>${sicSatir(mods, a, gun)}${karSatir(kars, a, gun, secim)}${karmas.length ? karmaSatir(karmas, a, gun, KM) : ""}<path class="imlec" stroke="var(--ink)" stroke-width="1.2" visibility="hidden"/>`;
    el.innerHTML = `<svg viewBox="0 0 360 ${H}" width="360" height="${H}" role="img" aria-label="${mods.map((m) => m.ad).join(", ")} topluluk diyagramı">${s}</svg>`;
    el.style.aspectRatio = `360/${H}`;
    return o;
  }
  // x: 0–1 arası yatay konum → o andaki değerler
  function oku(el, d, secim, o, x) {
    const t = o.a + (o.b - o.a) * Math.min(1, Math.max(0, (x * 360 - L) / (R - L))), out = [];
    let an = null;
    for (const m of d.modeller) { if (secim !== "hepsi" && m.key !== secim) continue;
      const i = Math.round((t - ms(m.t0)) / (d.adim * SAAT)); if (i < 0 || i >= m.t[0].length) continue;
      an = ms(m.t0) + i * d.adim * SAAT; const v = m.t.map((u) => u[i]).filter((q) => q != null); if (!v.length) continue;
      out.push({ ad: m.ad, ort: ort(m.t, i), min: Math.min(...v) / 10, max: Math.max(...v) / 10, alt: v.filter((q) => q <= -80).length, n: v.length, mm: ort(m.p, i), kar: m.kar ? m.kar[i] : null, uye: m.uye, gun: m.karg ? karPay(m, an - an % 864e5, 0, 1) : null, karma: m.karmag ? karPay(m, an - an % 864e5, 0, 1, "karmag") : null }); }
    if (an != null) { const c = el.querySelector(".imlec"); c.setAttribute("d", `M${o.X(an)} ${T0}V${P1}`); c.setAttribute("visibility", "visible"); }
    return { an, L: out };
  }
  function pay(el, d, sec, ad, etiket) {
    const G = d.gunler, B0 = 12, B1 = 112, ust = Math.max(0.4, Math.ceil(10 * Math.max(...G.map((g) => Math.max(g.p5, g.n5)))) / 10), w = (R - L) / G.length, Y = (v) => B1 - (B1 - B0) * v / ust;
    let s = "";
    for (let v = 0; v <= ust + 1e-6; v += ust > 0.5 ? 0.25 : 0.1) s += `<path d="M${L} ${Y(v)}H${R}" stroke="var(--rule)"/><text x="${L - 5}" y="${Y(v) + 4}" text-anchor="end">%${Math.round(100 * v)}</text>`;
    G.forEach((g, i) => { const x = L + i * w, h = B1 - Y(g.p5); s += `<path d="M${x + 1} ${B1}v${-Math.max(h, 0)}h${w - 2}v${Math.max(h, 0)}Z" fill="var(--dolgu)" opacity="${sec == null || sec === i ? 1 : 0.45}"/>`;
      if (i % 7 === 0) s += `<text x="${i ? x + w / 2 : x}" y="${B1 + 17}" text-anchor="${i ? "middle" : "start"}">${ad(g.date)}</text>`; });
    s += `<path d="${yol(G.map((g, i) => [L + (i + 0.5) * w, Y(g.n5)]))}" fill="none" stroke="var(--ink)" stroke-width="1.8"/>`;
    const k = G.findIndex((g) => g.lead > 15); if (k > 0) s += `<path d="M${L + k * w} ${B0 - 8}V${B1}" stroke="var(--soft)" stroke-dasharray="3 3"/><text x="${L + k * w + 5}" y="${B0 + 1}">yalnız GFS</text>`;
    el.innerHTML = `<svg viewBox="0 0 360 140" width="360" height="140" role="img" aria-label="${etiket || "Gün gün soğuğu gören üyelerin payı"}">${s}</svg>`;
    return (x) => Math.min(G.length - 1, Math.max(0, Math.floor((x * 360 - L) / w)));
  }
  return { ciz, oku, pay, RENK, KES };
})();
