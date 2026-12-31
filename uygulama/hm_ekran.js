// Harita motoru (7I, 7J, 7K), ekran: paketleri gerektikçe yükler, çizer, dokunmayı ve zaman çizelgesini yürütür. Her kare gerçek bir tahmin anıdır; ara kare üretilmez.
const HM = (() => {
  const C = HMC, K = HMK, RAD = Math.PI / 180, TZ = "Europe/Istanbul", SA = 36e5;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const IST = [28.98, 41.01];
  const GORUNUM = { atlantik: ["Atlantik–Avrupa", null], avrupa: ["Avrupa", [-9, 41, 37, 66]], turkiye: ["Türkiye", [24.6, 46, 33.6, 44.6]], marmara: ["Marmara", [25.6, 31.6, 38.9, 42.6]] };
  const SEHIR = [["İstanbul", 28.98, 41.01, 0], ["Ankara", 32.86, 39.93, 0.14], ["İzmir", 27.14, 38.42, 0.14], ["Antalya", 30.7, 36.9, 0.16], ["Adana", 35.32, 37, 0.18], ["Trabzon", 39.72, 41, 0.16], ["Erzurum", 41.27, 39.9, 0.16], ["Diyarbakır", 40.23, 37.91, 0.18], ["Van", 43.38, 38.49, 0.18], ["Samsun", 36.33, 41.29, 0.18], ["Sivas", 37.02, 39.75, 0.2], ["Konya", 32.48, 37.87, 0.2],
    ["Bursa", 29.06, 40.18, 0.45], ["Edirne", 26.56, 41.68, 0.45], ["Çanakkale", 26.41, 40.15, 0.45], ["Tekirdağ", 27.51, 40.98, 0.45], ["Balıkesir", 27.89, 39.65, 0.45], ["İzmit", 29.92, 40.77, 0.45], ["Şile", 29.61, 41.18, 0.6], ["Kırklareli", 27.22, 41.74, 0.5], ["Bolu", 31.61, 40.73, 0.45],
    ["Londra", -0.13, 51.5, 0.085], ["Paris", 2.35, 48.86, 0.085], ["Berlin", 13.4, 52.52, 0.085], ["Roma", 12.5, 41.9, 0.085], ["Madrid", -3.7, 40.42, 0.085], ["Moskova", 37.62, 55.75, 0.085], ["Kyiv", 30.52, 50.45, 0.085], ["Atina", 23.73, 37.98, 0.12], ["Sofya", 23.32, 42.7, 0.14], ["Bükreş", 26.1, 44.43, 0.12], ["Oslo", 10.75, 59.91, 0.085], ["Helsinki", 24.94, 60.17, 0.085], ["Reykjavik", -21.9, 64.15, 0.085], ["Tiflis", 44.79, 41.72, 0.14], ["Lefkoşa", 33.38, 35.17, 0.18]];

  // --- zaman ---
  const bic = (o) => { const f = new Intl.DateTimeFormat("tr-TR", { timeZone: TZ, ...o }); return (t) => f.format(new Date(t)); };
  const anUzun = bic({ day: "numeric", month: "long", weekday: "long", hour: "2-digit", minute: "2-digit" }), anKisa = bic({ day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }), gunAd = bic({ weekday: "short" }), gunNo = bic({ day: "numeric" }), gunUzun = bic({ day: "numeric", month: "long" });
  const t0 = (gun) => Date.parse(gun + "T00:00:00Z"), hafta = (h) => { const [a, b] = h.map((x) => Date.parse(x + "T12:00:00Z")), x = gunUzun(a), y = gunUzun(b); return x.split(" ")[1] === y.split(" ")[1] ? `${x.split(" ")[0]}–${y}` : `${x} – ${y}`; };

  // --- kaynak: katalog, paket, kare; hepsi istenince iner ve bellekte tutulur ---
  class Bellek { constructor(n) { this.n = n; this.m = new Map(); } al(k, yap) { let v = this.m.get(k); if (v !== undefined) { this.m.delete(k); this.m.set(k, v); return v; } v = yap(); this.m.set(k, v); if (this.m.size > this.n) this.m.delete(this.m.keys().next().value); if (v && v.catch) v.catch(() => this.m.delete(k)); return v; } var(k) { return this.m.get(k); } }
  const bayt = { inen: 0, paket: 0 };
  function kaynakKur(kok) {
    const paket = new Bellek(90), demet = new Bellek(8), kare = new Bellek(260), hazir = new Map();
    const json = typeof kok === "object" ? async (y) => { const d = await kok.json(y), c = kok.sayac; if (c && Number.isFinite(c.bayt)) bayt.inen = c.bayt; return d; } : async (y) => { const r = await fetch(kok + y); if (!r.ok) throw new Error(`${r.status}`); const s = await r.text(); bayt.inen += s.length; return JSON.parse(s); };
    const ek = (kat, urun, alan) => kat.alan[`${urun}/${alan}`];
    const kod = (e) => ["g", "k", "c", "h", "b"].find((x) => e[x]), ykod = (e) => ["y", "t"].find((x) => e[x]);      // geniş ve Türkiye çevresi ızgaraları, inceden kabaya
    async function parca(kat, e, iz, saat) {
      const L = e[iz], i = L.saat.indexOf(saat); if (i < 0) return null; let n = 0; const p = L.p.find(([k]) => (i < n + k ? true : ((n += k), false)));
      const yol = `${kat.gun}/${p[1]}`, ad = `${yol}|${p[3] ?? ""}`, dosya = () => demet.al(yol, async () => { bayt.paket++; return json(yol); });      // birlikte okunan paketler tek dosyada durabilir: p[3] dosyadaki sırasıdır
      const B = await paket.al(ad, async () => { let d = await (p[3] === undefined ? (bayt.paket++, json(yol)) : dosya()); if (p[3] !== undefined) d = d[p[3]]; if (!d || d.sema !== 1) throw new Error("şema"); return C.ac(d); });
      const k = `${ad}#${i - n}`; return kare.al(k, () => C.kare(B, i - n, kat.izgara[iz], e.olcek, e.ekle || 0));
    }
    // → {g, y}: geniş alan ve varsa Türkiye çevresinin ayrıntılı karesi; veri yoksa null
    async function oku(kat, urun, alan, saat, yakin) {
      const e = ek(kat, urun, alan); if (!e) return null; if (e.turet) { const [a, n] = await Promise.all([oku(kat, urun, alan + "n", saat, yakin), oku(kat, e.turet, alan, saat, yakin)]), top = (p, q) => (p && q ? C.isle((x, y) => x + y, p, C.uyar(q, p)) : null); if (!a || !n) return null; const o = { g: top(a.g, n.g), y: top(a.y, n.y || n.g) }; hazir.set(`${kat.gun}/${urun}/${alan}/${saat}`, o); return o; } if (urun === "yj" && kat.es) saat = kat.es[saat] ?? saat; const a = kod(e), n = ykod(e), [g, y] = await Promise.all([a ? parca(kat, e, a, saat) : null, n && (yakin || !a) ? parca(kat, e, n, saat) : null]);
      if (!g && !y) return null; hazir.set(`${kat.gun}/${urun}/${alan}/${saat}`, { g, y }); return { g, y };
    }
    return { json, ek, kod, ykod, oku, bellekte: (kat, urun, alan, saat) => hazir.get(`${kat.gun}/${urun}/${alan}/${(urun === "yj" && kat.es && kat.es[saat]) ?? saat}`), katalog: (gun) => json(`${gun}/katalog.json`), };
  }

  // erken işaretlerde yalnız normalden fark saklanabilir: mutlak değer, aynı günün normali eklenerek telefonda bulunur. Normal, farkın çıkarıldığı alandır (yenorm); o yoksa genel iklim normali
  function mutlak(kat) {
    for (const k of Object.keys(kat.alan)) { const m = /^(ye-[^/]+)\/(t850|z500|msl)n$/.exec(k), nu = m && (kat.alan["yenorm/" + m[2]] ? "yenorm" : "iklim"), n = m && kat.alan[`${nu}/${m[2]}`], a = m && `${m[1]}/${m[2]}`; if (!n || kat.alan[a]) continue;
      const s = new Set(Object.values(n).filter((x) => x && Array.isArray(x.saat)).flatMap((x) => x.saat)); kat.alan[a] = Object.fromEntries(Object.entries(kat.alan[k]).map(([i, v]) => [i, v && Array.isArray(v.saat) ? { ...v, saat: v.saat.filter((x) => s.has(x)) } : v])); kat.alan[a].turet = nu; }
  }

  // --- alan → harita katmanı ---
  const cozAlan = (a) => { const [q, s] = a.split("@"), i = q.indexOf("/"); return { iklim: i > 0, alan: i > 0 ? q.slice(i + 1) : q, kay: s ? +s : 0 }; };
  const iklimi = (H) => (H.kip === "haftalik" ? "iklimh" : "iklim");
  function saatler(H, f, d, urun) {
    const k = K.K[f]; let S = null;
    for (const a of k.alan(d)) { const { iklim, alan, kay } = cozAlan(a), e = H.src.ek(H.kat, iklim ? iklimi(H) : urun, alan); if (!e) return []; const L = e[H.src.kod(e) || H.src.ykod(e)].saat, tek = k.tek ? null : L.map((x) => x - kay); if (tek) S = S ? S.filter((x) => tek.includes(x)) : tek; else S = S || L; }
    return S || [];
  }
  async function katman(H, f, d, urun, saat, yakin) {
    const ad = [H.gun, H.kip, f, d, urun, saat, yakin ? 1 : 0].join("|");
    return H.kare.al(ad, async () => {
      const k = K.K[f] || K.UST[f], L = k.alan(d).map(cozAlan);
      const G = await Promise.all(L.map(({ iklim, alan, kay }) => H.src.oku(H.kat, iklim ? iklimi(H) : urun, alan, k.tek ? 0 : saat + kay, yakin && !iklim || iklim && alan === "sst" && yakin)));
      if (G.some((x) => !x)) return null;
      const uygun = (iz) => G.map((x, i) => (L[i].iklim ? x[iz] || x.g : x[iz])), hes = (X) => (X.some((x) => !x) ? null : k.hesap ? k.hesap(X) : X[0]);
      return { g: hes(uygun("g")), y: yakin ? hes(uygun("y")) : null };
    });
  }
  const varMi = (H, f, d, urun) => saatler(H, f, d, urun).length > 0;
  const degerAl = (G, lo, la) => { if (!G) return NaN; const v = G.y ? C.deger(G.y, lo, la) : NaN; return Number.isFinite(v) || !G.g ? v : C.deger(G.g, lo, la); };

  // --- zemin yolları: bir kez kurulur ---
  let ZEMIN = null;
  function zemin() {
    if (ZEMIN) return ZEMIN;
    const yol = (L, kapa) => { const p = new Path2D(); for (const r of L) { let lo = r[0], la = r[1], q = C.ileri(lo / 100, la / 100); p.moveTo(q[0], q[1]); for (let i = 2; i < r.length; i += 2) { lo += r[i]; la += r[i + 1]; const n = kapa ? Math.ceil(Math.abs(r[i]) / 100) || 1 : 1; for (let k = n - 1; k > 0; k--) p.lineTo(...C.ileri((lo - (r[i] * k) / n) / 100, (la - (r[i + 1] * k) / n) / 100)); q = C.ileri(lo / 100, la / 100); p.lineTo(q[0], q[1]); } if (kapa) p.closePath(); } return p; };
    const b = HM_ZEMIN.yakin.kutu, kutu = new Path2D(), ag = new Path2D(), cerceve = (x0, y0, x1, y1) => { const P = []; for (let i = 0; i <= 20; i++) P.push([x0 + ((x1 - x0) * i) / 20, y0]); for (let i = 0; i <= 20; i++) P.push([x1, y0 + ((y1 - y0) * i) / 20]); for (let i = 20; i >= 0; i--) P.push([x0 + ((x1 - x0) * i) / 20, y1]); for (let i = 20; i >= 0; i--) P.push([x0, y0 + ((y1 - y0) * i) / 20]); return P; };
    cerceve(...b).forEach((p, i) => kutu[i ? "lineTo" : "moveTo"](...C.ileri(...p))); kutu.closePath();
    for (let lo = -90; lo <= 80; lo += 10) for (let la = 10; la <= 85; la += 5) ag[la === 10 ? "moveTo" : "lineTo"](...C.ileri(lo, la));
    for (let la = 20; la <= 80; la += 10) for (let lo = -95; lo <= 85; lo += 3) ag[lo === -95 ? "moveTo" : "lineTo"](...C.ileri(lo, la));
    const dis = new Path2D(); dis.addPath(kutu); dis.rect(-2e4, -2e4, 4e4, 4e4);
    return (ZEMIN = { g: { kara: yol(HM_ZEMIN.genis.kara, 1), kiyi: yol(HM_ZEMIN.genis.kiyi), sinir: yol(HM_ZEMIN.genis.sinir) }, y: { kara: yol(HM_ZEMIN.yakin.kara, 1), kiyi: yol(HM_ZEMIN.yakin.kiyi), sinir: yol(HM_ZEMIN.yakin.sinir) }, kutu, dis, ag });
  }

  // --- görünüm ---
  const yumusa = (x) => { const t = Math.max(0, Math.min(1, x)); return t * t * (3 - 2 * t); };
  // geniş görünümde harita hafifçe saat yönünde yatar: Grönland ile Türkiye dar ekranda birlikte sığar, Afrika azalır. Yakınlaştıkça kuzey yukarı döner
  const egim = (w, h) => Math.max(0, Math.min(18, 7 + (h / w - 1.04) * 28)) * RAD;
  const aci = (g, w, h) => { const y = yumusa((g.s - 0.095) / 0.09); return C.N * Math.max(-60, Math.min(60, C.kay(C.geri(g.x, g.y)[0] - C.L0))) * RAD * y + egim(w, h) * (1 - y); };
  function sigdir(kutu, w, h) {
    const [a, b, c, d] = kutu, P = []; for (let i = 0; i <= 8; i++) for (const la of [c, d]) P.push([a + ((b - a) * i) / 8, la]);
    let g = { x: 0, y: 0, s: 0.1, a: 0 };
    for (let k = 0; k < 4; k++) { const M = C.ekrana({ ...g, x: 0, y: 0 }, 0, 0), Q = P.map((p) => C.uygula(M, ...C.ileri(...p))), X = Q.map((q) => q[0]), Y = Q.map((q) => q[1]), x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y), s = g.s * Math.min(w / (x1 - x0), h / (y1 - y0)), c = Math.cos(g.a), n = Math.sin(g.a), mx = (x0 + x1) / 2 / g.s, my = (y0 + y1) / 2 / g.s; g = { x: c * mx + n * my, y: -n * mx + c * my, s, a: 0 }; g.a = aci(g, w, h); }
    return g;
  }
  // açılış: Grönland'ın güneyi solda, Türkiye'nin doğusu sağda kalacak kadar yakın; üst kenar verinin 80° K sınırına dayanır, artan yükseklik güneye değil ölçeğe gider
  function acilis(w, h) {
    const a = egim(w, h), M = C.ekrana({ x: 0, y: 0, s: 1, a }, 0, 0), D = (lo, la) => C.uygula(M, ...C.ileri(lo, la)), K = [[-44, 59.8], [-51.7, 64.2], [36.2, 36.2], [44, 38.5]].map((p) => D(...p)[0]), x0 = Math.min(...K), x1 = Math.max(...K), X = (x0 + x1) / 2;
    const s = Math.max(h / 6400, w / 8600, Math.min((w - 32) / (x1 - x0), h / 5750)); let ust = -1e9; for (let lo = -90; lo <= 75; lo += 5) { const q = D(lo, 80); if (Math.abs(q[0] - X) < w / 2 / s) ust = Math.max(ust, q[1]); }
    const Y = Math.max(ust + (0.485 * h) / s, D(...IST)[1] - (0.32 * h) / s), c = Math.cos(a), n = Math.sin(a); return { x: c * X + n * Y, y: -n * X + c * Y, s, a };
  }
  const SINIR = { x: 5600, y0: -3700, y1: 3600 };
  function kistir(g, enaz) { g.s = Math.max(enaz, Math.min(2.4, g.s)); g.x = Math.max(-SINIR.x, Math.min(SINIR.x, g.x)); g.y = Math.max(SINIR.y0, Math.min(SINIR.y1, g.y)); return g; }

  // --- boyama: her pikselin boylam/enlemi bulunur, ızgaradan değeri okunur, renk sınıfına gider ---
  // çizgi altındaki rengi örtmez: koyu rengin açığı, açık rengin koyusu
  const karis = (c) => { const R = c & 255, g = (c >> 8) & 255, b = (c >> 16) & 255, h = 0.3 * R + 0.59 * g + 0.11 * b < 150 ? 255 : 12, k = 0.42, f = (v) => Math.round(v + (h - v) * k); return (0xff000000 | (f(b) << 16) | (f(g) << 8) | f(R)) >>> 0; };
  function boya(ctx, W, H, Q, G, T, nokta, tara, yari = 0, sol = 0, sag = W, D) {
    const ADIM = Math.max(5, Math.round((9 * W) / (Q.w || W))), KAL = Math.max(1, Math.round((1.1 * W) / (Q.w || W)));      // tarama çizgisi ekranda 9 pikselde bir, 1 piksel kalınlıkta
    const im = D || ctx.createImageData(W, H), px = new Uint32Array(im.data.buffer), { lo, la } = Q, { T: R, a, k, n } = T, g = G.g, y = G.y;
    const al = (z, x, q, yak) => { if (yak) { const i = Math.round(x), j = Math.round(q); return i >= 0 && j >= 0 && i < z.nx && j < z.ny ? z.v[j * z.nx + i] : NaN; } return C.ornek(z, x, q); };
    for (let j = 0; j < H; j++) for (let i = sol, p = j * W + sol; i < sag; i++, p++) {
      let v = NaN; if (y) v = al(y, (lo[p] - y.lo) / y.d, (y.la - la[p]) / y.d, nokta); if (v !== v && g) v = al(g, (lo[p] - g.lo) / g.d, (g.la - la[p]) / g.d, nokta);
      px[p] = v !== v ? 0 : R[Math.max(0, Math.min(n + 1, Math.floor((v + yari - a) * k) + 1))];
      if (tara && (v === v || !tara.veri) && (i + j) % ADIM < KAL) { const b = tara.g; if (al(b, (lo[p] - b.lo) / b.d, (b.la - la[p]) / b.d, true) >= 0.5) px[p] = karis(px[p] || 0xff39302a); }
    }
    return im;
  }

  const YAZI = "Figtree, system-ui, sans-serif";
  const halo = (x, s, a, b, renk, kasa = "rgba(6,9,16,.88)", w = 3.2) => { x.lineJoin = "round"; x.lineWidth = w; x.strokeStyle = kasa; x.strokeText(s, a, b); x.fillStyle = renk; x.fillText(s, a, b); };
  // etiket yeri: dolu dikdörtgenlere değmeyen
  const yerlesim = (w, h) => { const L = []; return { koy(x, y, a, b, zorla) { const r = [x - a / 2, y - b / 2, x + a / 2, y + b / 2]; if (!zorla && (r[0] < 3 || r[1] < 3 || r[2] > w - 3 || r[3] > h - 3 || L.some((q) => r[0] < q[2] + 3 && r[2] > q[0] - 3 && r[1] < q[3] + 2 && r[3] > q[1] - 2))) return false; L.push(r); return true; } }; };

  // --- eş değer çizgileri: kare başına bir kez hesaplanır, Path2D olarak saklanır ---
  const boyu = (q) => { let t = 0; for (let i = 2; i < q.length; i += 2) t += Math.hypot(q[i] - q[i - 2], q[i + 1] - q[i - 1]); return t; };      // km; 220 km'den kısa çizgi okunmaz, gürültüdür
  const src = (H, u, d, urun) => { const L = K.UST[u].alan(d).map(cozAlan); return L.length === 1 && H.src.ek(H.kat, urun, L[0].alan); };
  function cizgiAl(H, u, d, urun, saat, yakin, G) {
    const U = K.UST[u], ara = U.dizi ? 0 : U.ara(yakin, d), e = src(H, u, d, urun), yari = e ? 0.499 * e.olcek : 0;
    return H.cizgi.al([H.gun, H.kip, u, d, urun, saat, yakin ? 1 : 0, G.y ? 1 : 0].join("|"), () => {
      const yap = (G0) => { if (!G0) return null; const g = G0.d >= 2 ? C.sik(G0, 4) : U.yumusat ? C.yumusat(G0, Math.round(U.yumusat / G0.d)) : G0, [a, b] = C.uclar(g); if (!(b > a)) return []; return C.cizgiler(g, U.dizi || C.kat(a, b, ara), yari).map(({ l, L }) => ({ l, L: L.filter((q) => boyu(q) > 220) })).filter((x) => x.L.length).map(({ l, L }) => { const p = new Path2D(); for (const q of L) { p.moveTo(q[0], q[1]); for (let i = 2; i < q.length; i += 2) p.lineTo(q[i], q[i + 1]); } return { l, p, L: L.filter((q) => q.length > 24) }; }); };
      return { g: yap(G.g), y: yap(G.y) };
    });
  }
  function cizgiCiz(H, x, U, Z, M, g, w, h, yer, etiket) {
    const zem = zemin(), sec = (P, kirp) => { if (!P) return; x.save(); if (kirp) x.clip(kirp, kirp === zem.dis ? "evenodd" : "nonzero");
      for (const { l, p } of P) { const k = (U.kalin && l % U.kalin === 0) || (U.dizi && l === U.dizi[0]) ? 1.75 : 1; if (U.kesik) x.setLineDash(U.kesik.map((v) => v / g.s)); x.strokeStyle = U.kasa || "rgba(5,8,14,.55)"; x.lineWidth = (U.w * k + 1.6) / g.s; if (!U.kesik) x.stroke(p); x.strokeStyle = U.renk; x.lineWidth = (U.w * k) / g.s; x.stroke(p); } x.setLineDash([]); x.restore(); };
    x.save(); x.transform(...M); sec(Z.g, Z.y ? zem.dis : null); if (Z.y) sec(Z.y, zem.kutu); x.restore();
    if (!etiket) return;
    const genis = g.s < 0.09, atla = genis && !U.dizi && !U.kalin ? null : genis && U.kalin ? 2 * U.ara(false) : null;      // geniş görünümde izobarların yarısı etiketlenir
    x.font = `700 12px ${YAZI}`; x.textAlign = "center"; x.textBaseline = "middle";
    for (const { l, L } of [...(Z.y || []), ...(Z.g || [])]) if (!atla || l % atla === 0) for (const q of L) {
      let yol = 0, son = genis ? 46 : 80, o = null;
      for (let i = 0; i < q.length; i += 2) {
        const a = C.uygula(M, q[i], q[i + 1]); if (o) { const s = Math.hypot(a[0] - o[0], a[1] - o[1]); yol += s; if (yol >= son && a[0] > 0 && a[0] < w && a[1] > 0 && a[1] < h && i + 6 < q.length) { const b = C.uygula(M, q[Math.max(0, i - 6)], q[Math.max(1, i - 5)]), c = C.uygula(M, q[i + 6], q[i + 7]), t = K.sayi(l), e = x.measureText(t).width; let r = Math.atan2(c[1] - b[1], c[0] - b[0]); if (r > Math.PI / 2) r -= Math.PI; if (r < -Math.PI / 2) r += Math.PI; const bx = Math.abs(Math.cos(r)) * e + 18, by = Math.abs(Math.sin(r)) * e + 18; if (yer.koy(a[0], a[1], bx, by)) { x.save(); x.translate(a[0], a[1]); x.rotate(r); halo(x, t, 0, 0.5, U.kasa && U.renk < "#4" ? "#ffffff" : U.renk); x.restore(); son = yol + 340; } else son = yol + 30; } } o = a;
      }
    }
  }
  // rüzgâr çentiği: sap rüzgârın geldiği yöne uzanır; yarım 5, tam 10, üçgen 50 deniz mili/saat
  function okCiz(x, G, yer, g, w, h) {
    const A = 44, n = 1.94384; x.lineCap = "round";
    for (let j = 0, py = A / 2; py < h; py += A, j++) for (let px = j % 2 ? A : A / 2; px < w; px += A) {
      const [lo, la] = C.geri(...C.duzleme(g, w, h, px, py)), u = degerAl(G.u, lo, la), v = degerAl(G.v, lo, la); if (!(u === u && v === v) || (yer && !yer.koy(px, py, 14, 14))) continue;
      const t = C.N * C.kay(lo - C.L0) * RAD, X = u * Math.cos(t) - v * Math.sin(t), Y = -u * Math.sin(t) - v * Math.cos(t); let k = Math.round((Math.hypot(u, v) * n) / 5) * 5; const p = new Path2D(), dolu = new Path2D();
      x.save(); x.translate(px, py); x.rotate(Math.atan2(Y, X) + g.a + Math.PI);                                  // x ekseni geldiği yöne bakar
      if (k < 5) p.arc(0, 0, 2, 0, 7); else { p.moveTo(0, 0); p.lineTo(20, 0); let s = 20; while (k >= 50) { dolu.moveTo(s, 0); dolu.lineTo(s - 2, 8); dolu.lineTo(s - 5, 0); s -= 6; k -= 50; } while (k >= 10) { p.moveTo(s, 0); p.lineTo(s + 3, 8); s -= 3.4; k -= 10; } if (k >= 5) { if (s === 20) s -= 3.4; p.moveTo(s, 0); p.lineTo(s + 1.6, 4.4); } }
      x.strokeStyle = "rgba(5,8,14,.6)"; x.lineWidth = 3; x.stroke(p); x.stroke(dolu); x.strokeStyle = x.fillStyle = "#ffffff"; x.lineWidth = 1.25; x.stroke(p); x.fill(dolu); x.restore();
    }
  }
  const RENK = { Y: "#8fd0ff", A: "#ff7b6b" };
  function merkezCiz(x, L, M, w, h, yer, birim, sikis) {
    const D = [], S = [...L].sort((a, b) => b[5] - a[5]), kac = sikis ? 12 : 22; let n = 0;
    for (const [la, lo, p, t] of S) {
      const [a, b] = C.uygula(M, ...C.ileri(lo, la)); if (a < 12 || b < 12 || a > w - 12 || b > h - 22 || n >= kac || !yer.koy(a, b + 5, 34, 36)) continue; n++; D.push([a, b, t, p]);
    }
    return () => { for (const [a, b, t, p] of D) { x.textAlign = "center"; x.textBaseline = "middle"; x.font = `800 19px ${YAZI}`; halo(x, t, a, b - 1, RENK[t], undefined, 4); x.font = `700 11px ${YAZI}`; halo(x, K.sayi(p), a, b + 15, "#fff"); } };
  }
  function yolCiz(x, H, M, g, saat) {
    const O = H.olgu, L = (O && O.iz && O.iz[H.S.urun]) || [];
    x.lineJoin = "round";
    for (const z of L) {
      const P = z.p; if (saat < P[0][0] || saat > P.at(-1)[0]) continue; const E = P.map((p) => [p[0], ...C.uygula(M, ...C.ileri(p[2], p[1]))]), i = E.findLastIndex((e) => e[0] <= saat);
      const hat = (Q, kes) => { if (Q.length < 2) return; x.beginPath(); Q.forEach((q, k) => x[k ? "lineTo" : "moveTo"](q[1], q[2])); x.setLineDash([]); x.lineWidth = 4.4; x.strokeStyle = "rgba(5,8,14,.6)"; x.stroke(); x.setLineDash(kes); x.lineWidth = 2.1; x.strokeStyle = RENK[z.tur]; x.stroke(); x.setLineDash([]); };
      hat(E.slice(0, i + 1), []); hat(E.slice(i), [4, 5]);
      for (const e of E) if (e[0] % 24 === 0) { x.beginPath(); x.arc(e[1], e[2], 2.6, 0, 7); x.fillStyle = RENK[z.tur]; x.fill(); x.lineWidth = 1; x.strokeStyle = "rgba(5,8,14,.8)"; x.stroke(); }
    }
  }
  const senaryodan = (H, urun) => { const s = H.sen && H.S.sis && H.sen.sistem.find((x) => x.kimlik === H.S.sis.kimlik); return s && s.senaryo.find((n) => n.urun === urun || (n.temsil && n.temsil.urun === urun)); };
  const senaryoBul = (H) => { const q = H.S.sis; if (!q || !H.sen) return null; const s = H.sen.sistem.find((x) => x.kimlik === q.kimlik); return s && { s, n: s.senaryo.find((x) => x.tur === q.tur) }; };
  function senaryoCiz(x, H, M, g, saat, urun, w, h, yer) {
    if (H.S.kat !== "senaryo") return; const n = senaryodan(H, urun); if (!n) return;
    if (n.yol && n.yol.p.length > 1) {
      const P = n.yol.p.map((p) => [p[0], ...C.uygula(M, ...C.ileri(p[2], p[1]))]).sort((a, c) => c[0] - a[0]);
      if (n.yol.dag && n.yol.dag.length > 2) { x.beginPath(); n.yol.dag.forEach((p, i) => x[i ? "lineTo" : "moveTo"](...C.uygula(M, ...C.ileri(p[2], p[1])))); x.closePath(); x.fillStyle = "rgba(255,255,255,.16)"; x.fill(); }
      for (const [r, k] of [["rgba(5,8,14,.75)", 6.5], ["#ffe45c", 3]]) { x.beginPath(); P.forEach((p, i) => x[i ? "lineTo" : "moveTo"](p[1], p[2])); x.lineWidth = k; x.strokeStyle = r; x.lineJoin = x.lineCap = "round"; x.stroke(); }
      const [o, s] = P.slice(-2), t = Math.atan2(s[2] - o[2], s[1] - o[1]); x.save(); x.translate(s[1], s[2]); x.rotate(t); x.beginPath(); x.moveTo(3, 0); x.lineTo(-8, 5.5); x.lineTo(-8, -5.5); x.closePath(); x.fillStyle = "#ffe45c"; x.strokeStyle = "rgba(5,8,14,.75)"; x.lineWidth = 1.5; x.stroke(); x.fill(); x.restore();
      x.font = `700 11px ${YAZI}`; x.textAlign = "center"; x.textBaseline = "middle"; for (const p of P) if (p[0] % 24 === 0 && p[0] > 0) { x.beginPath(); x.arc(p[1], p[2], 3.4, 0, 7); x.fillStyle = "#ffe45c"; x.fill(); if (yer.koy(p[1], p[2] - 13, 64, 14)) halo(x, `${p[0]} sa önce`, p[1], p[2] - 13, "#ffe45c"); }
    }
    const r = (n.rezerv || []).find((q) => q[0] === saat); if (r) { const [a, c] = C.uygula(M, ...C.ileri(r[2], r[1])); x.beginPath(); x.arc(a, c, 6, 0, 7); x.lineWidth = 4; x.strokeStyle = "rgba(5,8,14,.75)"; x.stroke(); x.lineWidth = 2; x.strokeStyle = "#7ff0ff"; x.stroke(); x.font = `700 12px ${YAZI}`; x.textAlign = "center"; x.textBaseline = "middle"; if (yer.koy(a, c - 16, 92, 15)) halo(x, "Soğuk rezerv", a, c - 16, "#7ff0ff"); }
  }
  // yapay zekâ haritası: blokajın ya da soğuk rezervin olağandan sık olduğu yerler, soğuğun yolu
  function yzIsaret(x, I, M, saat, w, h, yer) {
    if (!I) return () => {}; const yap = (lo, la) => C.uygula(M, ...C.ileri(lo, la)), G = I.L.map((r) => [r, ...yap(r.lo, r.la)]).filter(([, a, b]) => a >= 8 && b >= 8 && a <= w - 8 && b <= h - 8 && !(a > w - 72 && b < 184));
    x.font = `700 12px ${YAZI}`; for (const [, a, b] of G) yer.koy(a, b, 14, 14, true); for (const q of G) { const [r, a, b] = q, ad = `${r.tur === "blok" ? "Blokaj" : "Soğuk"} %${r.pay}`, e = x.measureText(ad).width; q.push(ad, [b - 19, b + 19].find((y) => yer.koy(a, y, e, 15))); }      // yer çizgi sayılarından önce tutulur
    return () => {
    for (const y of I.yol) { const P = (y.tur === "hava" ? [...y.p].reverse() : y.p).map((p) => [p[0], ...yap(p[2], p[1])]); if (P.length < 2) continue; const renk = y.tur === "hava" ? "#ffe45c" : "#7ff0ff";
      for (const [r, k] of [["rgba(5,8,14,.75)", 6], [renk, 2.8]]) { x.beginPath(); P.forEach((p, i) => x[i ? "lineTo" : "moveTo"](p[1], p[2])); x.lineWidth = k; x.strokeStyle = r; x.lineJoin = x.lineCap = "round"; x.stroke(); }
      const [o, s] = P.slice(-2), t = Math.atan2(s[2] - o[2], s[1] - o[1]); x.save(); x.translate(s[1], s[2]); x.rotate(t); x.beginPath(); x.moveTo(4, 0); x.lineTo(-8, 6); x.lineTo(-8, -6); x.closePath(); x.fillStyle = renk; x.strokeStyle = "rgba(5,8,14,.75)"; x.lineWidth = 1.5; x.stroke(); x.fill(); x.restore();
      if (y.tur === "merkez") { const p = P.find((q) => q[0] === saat); if (p) { x.beginPath(); x.arc(p[1], p[2], 5.5, 0, 7); x.fillStyle = renk; x.fill(); x.lineWidth = 1.5; x.strokeStyle = "rgba(5,8,14,.8)"; x.stroke(); } } }
    x.textAlign = "center"; x.textBaseline = "middle"; x.font = `700 12px ${YAZI}`;
    for (const [r, a, b, ad, y] of G) { const renk = r.tur === "blok" ? "#ffd98a" : "#7ff0ff"; for (const [k, c] of [[5, "rgba(5,8,14,.75)"], [2.4, renk]]) { x.beginPath(); x.arc(a, b, 9, 0, 7); x.lineWidth = k; x.strokeStyle = c; x.stroke(); } if (y !== undefined) halo(x, ad, a, y, renk); }
    };
  }
  // geliştirilen tahminin senaryo raporu: sırt ve oluk eksenleri (dolu: bu dönem, kesikli: önceki), basınç merkezleri ve geldikleri yer
  function j7Ciz(x, I, M, w, h, yer) {
    if (!I) return; const yap = (p) => C.uygula(M, ...C.ileri(p[1], p[0])), ic = (a, b) => a > 10 && b > 10 && a < w - 10 && b < h - 10, hat = (P, renk, kes, k) => { for (const [r, n] of [["rgba(5,8,14,.7)", k + 3], [renk, k]]) { x.beginPath(); P.forEach((p, i) => x[i ? "lineTo" : "moveTo"](...p)); x.setLineDash(kes); x.lineWidth = n; x.strokeStyle = r; x.stroke(); } x.setLineDash([]); };
    x.lineJoin = x.lineCap = "round"; const Y = [];
    for (const e of I.eksen) { const renk = e.tur === "oluk" ? RENK.A : RENK.Y; if (Array.isArray(e.onceki) && e.onceki.length > 1) hat(e.onceki.map(yap), renk, [5, 7], 1.8); const P = e.iz.map(yap); hat(P, renk, [], 3); for (const [a, b] of [P[P.length >> 1], P[0], P.at(-1)]) if (ic(a, b) && yer.koy(a + 24, b, 34, 15)) { Y.push([12, e.tur === "oluk" ? "Oluk" : "Sırt", a + 24, b, renk]); break; } }
    for (const m of I.merkez) { const [a, b] = yap([m.la, m.lo]), o = m.onceki, renk = RENK[m.tur] || "#fff"; if (o && Number.isFinite(o.la) && Number.isFinite(o.lo)) { const q = yap([o.la, o.lo]); if (Math.hypot(q[0] - a, q[1] - b) > 14) { hat([q, [a, b]], renk, [2, 5], 1.6); x.beginPath(); x.arc(...q, 4, 0, 7); x.lineWidth = 2; x.strokeStyle = renk; x.stroke(); } } if (!ic(a, b)) continue; Y.push([19, m.tur, a, b - 1, renk]); if (Number.isFinite(m.hpa)) Y.push([12, K.sayi(m.hpa), a, b + 15, "#fff"]); }
    return () => { x.textAlign = "center"; x.textBaseline = "middle"; for (const [k, ad, a, b, renk] of Y) { x.font = `${k > 12 ? 800 : 700} ${k}px ${YAZI}`; halo(x, ad, a, b, renk, undefined, ...(k > 12 ? [4] : [])); } };      // yazılar bütün çizgilerden sonra
  }
  // tek değerin sınırı: rezervin −4,3 °C sapma çizgisi, −8 °C sınırının şimdiki ve 24 saat önceki yeri
  function sinirCiz(x, H, ad, g, v, M, gor, renk, kesik, w = 2.2) {
    const P = H.cizgi.al("s|" + ad + v, () => { const p = new Path2D(); for (const { L } of C.cizgiler(g, [v])) for (const q of L) if (q.length > 10) { p.moveTo(q[0], q[1]); for (let i = 2; i < q.length; i += 2) p.lineTo(q[i], q[i + 1]); } return p; });
    x.save(); x.transform(...M); x.lineWidth = (w + 2) / gor.s; x.strokeStyle = "rgba(5,8,14,.6)"; if (!kesik) x.stroke(P); if (kesik) x.setLineDash([6 / gor.s, 5 / gor.s]); x.lineWidth = w / gor.s; x.strokeStyle = renk; x.stroke(P); x.restore();
  }

  // ================= ekran =================
  function iskelet() {
    return `<div class="hm-ust"><div class="hm-tur" role="group" aria-label="Harita türü"><button data-tur="model">Model haritaları</button><button data-tur="yz">Yapay zekâ haritaları</button></div><div class="hm-kip" role="group" aria-label="Model haritaları"><button data-kip="tahmin">Günlük</button><button data-kip="haftalik">Haftalık ortalama</button></div><div class="hm-bas"><h3></h3><p class="hm-an" aria-live="polite"></p><p class="hm-kosu"></p></div></div>
<div class="hm-sahne" tabindex="0" role="application" aria-label="Hava haritası. Ok tuşları kaydırır, artı ve eksi yakınlaştırır"><canvas class="hm-z"></canvas><canvas class="hm-r"></canvas><canvas class="hm-v"></canvas><div class="hm-perde" hidden><i></i><b></b><b></b></div>
<div class="hm-dug"><button data-y="+" aria-label="Yakınlaştır">+</button><button data-y="-" aria-label="Uzaklaştır">−</button><button data-tam aria-label="Tam ekran" aria-pressed="false"><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 8V3h5M12 3h5v5M17 12v5h-5M8 17H3v-5"/></svg></button></div><div class="hm-oku" hidden></div><div class="hm-bek" hidden>Harita verisi iniyor</div></div>
<div class="hm-gor" role="group" aria-label="Hızlı görünüm">${Object.entries(GORUNUM).map(([k, [a]]) => `<button data-gor="${k}">${a}</button>`).join("")}</div>
<div class="hm-zaman"><button class="hm-oyn" data-oyn aria-label="Oynat"></button><div class="hm-ser" tabindex="0" role="slider" aria-label="Harita zamanı"><div class="hm-gun"></div><div class="hm-cet"></div><i></i></div></div>
<div class="hm-sen" hidden></div>
<div class="hm-ara"><button data-ac="katman"><small>Harita</small><b></b></button><button data-ac="urun"><small>Model</small><b></b></button><button data-ac="duzey"><small>Düzey</small><b></b></button><button data-ac="kars"><small>Karşılaştır</small><b></b></button></div>
<div class="hm-lej"></div>
<div class="hm-yor"><h3>Yapay zekânın bu haritadan çıkardığı</h3><div aria-live="polite"></div></div>
<div class="hm-7j" hidden></div>
<div class="hm-yz" hidden></div>
<details class="hm-bil son"><summary>Veri, yöntem ve eksikler</summary><div></div></details>
<dialog class="hm-dlg" aria-label="Harita seçenekleri"></dialog>`;
  }

  async function kur(el, sec = {}) {
    if (!el || el.dataset.hm) return el && el.hm; el.dataset.hm = "1";
    const src = kaynakKur(sec.src || sec.kaynak || "harita/"); let gunler = sec.gunler; try { gunler ||= sec.src ? await sec.src.gunler() : await src.json("gunler.json"); } catch { delete el.dataset.hm; return null; }
    if (!Array.isArray(gunler) || !gunler.length) { delete el.dataset.hm; return null; }
    el.hidden = false; el.classList.add("hm"); el.innerHTML = iskelet();
    const $ = (s) => el.querySelector(s), $$ = (s) => [...el.querySelectorAll(s)], dlg = $(".hm-dlg"), sahne = $(".hm-sahne"), cz = $(".hm-z"), cr = $(".hm-r"), cv = $(".hm-v"), xz = cz.getContext("2d"), xr = cr.getContext("2d"), xv = cv.getContext("2d");
    const H = { src, kare: new Bellek(140), cizgi: new Bellek(120), gun: null, kat: null, olgu: null, sen: null, kip: "tahmin", G: null, w: 0, h: 0, oynuyor: false, sira: 0, bas: null };
    const S = (H.S = { urun: "ifs", f: "t", d: 850, ud: null, ust: ["izobar", "merkez"], saat: 0, iki: null, fark: false, perde: 0.5, gor: "atlantik", kat: null, sis: null, nokta: null, tercih: null, not: "", yz: null, ye: null, tara: true, motor: null });      // tara: beceri taraması; seçim ekran açık kaldıkça geçerlidir
    const dpr = () => Math.min(3, window.devicePixelRatio || 1);

    // --- veri hazırlığı: bir kareyi çizmek için gereken her şey ---
    const yakinMi = () => H.G && H.G.s > 0.13, dd = () => (K.K[S.f].d ? S.d : 0), ustD = (u) => (K.UST[u].duzey ? S.ud ?? (K.K[S.f].d && S.d > 2 ? S.d : u === "ruzgar" ? 0 : 500) : 0);
    const kareler = () => { let L = saatler(H, S.f, dd(), S.urun); if (H.kip === "yz") { const Q = HMZ.saatler(H.yz, S.yz); if (Q) L = L.filter((x) => Q.includes(x)); } if (K.K[S.f].tek) L = [0]; if (S.iki) { const B = saatler(H, S.f, dd(), S.iki); L = L.filter((x) => B.includes(x)); } return L; };
    async function takim(saat, urun, yakin) {
      const d = dd(), T = { saat, urun, yakin, ust: {} }, is = [katman(H, S.f, d, urun, saat, yakin).then((g) => { T.g = g; })];
      for (const u of S.ust) { const U = K.UST[u]; if (!U.alan) continue; const q = ustD(u); if (U.ok) is.push(Promise.all(U.alan(q).map((a) => src.oku(H.kat, urun, a, saat, yakin))).then(([a, b]) => { if (a && b) T.ust[u] = { u: a, v: b }; })); else is.push(katman(H, u, q, urun, saat, yakin).then((g) => { if (g) T.ust[u] = g; })); }
      if (S.ust.includes("onceki")) is.push(...[0, -24].map((k) => src.oku(H.kat, urun, "t850", saat + k, yakin).then((g) => { (T.sinir ||= {})[k] = g && (g.g || g.y); })));
      if (H.kip === "yz") { const a = { z: "z500b", Z: "z500b", t: "t850b", T: "t850b", p: "mslb", P: "mslb" }[S.yz.f]; const b = urun !== "yj" ? "yz" : src.ek(H.kat, "yj", a) ? "yj" : HMZ.motoru(H.yz, S.yz, saat) === "acik" ? null : "yz"; if (a && b && !/-ayr$/.test(urun) && urun !== "yzg" && urun !== "yzb" && src.ek(H.kat, b, a)) is.push(src.oku(H.kat, b, a, saat, false).then((g) => { if (g && g.g) T.zayif = { veri: true, g: C.isle((v) => (v === v ? 1 - v : 1), g.g, g.g) }; }).catch(() => {})); }
      if (S.kat === "senaryo") is.push(katman(H, "ta", 850, urun, saat, false).then((g) => { T.rez = g && g.g; }).catch(() => {}));
      await Promise.all(is); return T;
    }
    let cizim = null;
    async function hazirla() {
      const no = ++H.sira, y = yakinMi(), bek = $(".hm-bek"), zam = setTimeout(() => { bek.hidden = false; }, 180);
      try {
        const [A, B] = await Promise.all([takim(S.saat, S.urun, y), S.iki ? takim(S.saat, S.iki, y) : null]); if (no !== H.sira) return false;
        cizim = { A, B, yakin: y, saat: S.saat }; if (S.fark && A.g && B && B.g) { const f = (a, b) => (a && b ? C.fark(a, b) : null), [P, Q] = cift()[0] === S.urun ? [A.g, B.g] : [B.g, A.g]; cizim.F = { g: f(P.g, Q.g), y: f(P.y, Q.y) }; }
        bek.textContent = "Harita verisi iniyor"; ciz(); return true;
      } catch (e) { if (no === H.sira) { bek.textContent = "Bu haritanın verisi inemedi. Bağlantını denetleyip yeniden dene."; bek.hidden = false; H.hata = String(e); } return false; } finally { clearTimeout(zam); if (no === H.sira && !H.hata) bek.hidden = true; H.hata = null; }
    }

    // --- çizim ---
    const cift = () => (H.kip === "yz" ? HMZ.cift(S.urun, S.iki) : [S.urun, S.iki]), ikiMotor = () => S.fark && cift().join() === "yj,yz";
    const palet = () => (ikiMotor() ? K.motorPal(S.f) : S.fark ? K.farkPal(S.f, dd()) : K.K[S.f].pal(dd())), tablolar = new Bellek(40), tabloAl = () => tablolar.al([S.f, dd(), ikiMotor() ? 2 : S.fark ? 1 : 0].join(), () => K.tablo(palet()));
    // değerler ölçeğin katına yuvarlıdır; sınıf sınırı yarım ölçek aşağıda aranır ki yuvarlanınca sınıra eşit çıkan değer o sınıfta kalsın
    const yariAl = (f, d, urun) => { const k = K.K[f] || K.UST[f], a = cozAlan(k.alan(d)[0]), e = !k.kesik && src.ek(H.kat, a.iklim ? iklimi(H) : urun, a.alan); return e ? 0.499 * e.olcek : 0; };
    let boy = null;
    function ciz(hizli) {
      const { w, h, G: g } = H; if (!w || !cizim || !g) return; const q = hizli ? 0.34 : Math.min(1.5, dpr()), W = Math.max(8, Math.round(w * q)), Y = Math.max(8, Math.round(h * q)), ad = [g.x, g.y, g.s, g.a, W, Y].join();
      if (!boy || boy.ad !== ad) { boy = { ad, Q: C.boyEn(g, w, h, W, Y) }; boy.Q.w = w; } if (cr.width !== W || cr.height !== Y) { cr.width = W; cr.height = Y; }
      const { A, B, F } = cizim, sg = (t) => (K.K[S.f].su && t ? (t.ciz ||= { g: t.g && C.uzat(t.g, 1), y: t.y && C.uzat(t.y, 2) }) : t), T = tabloAl(), kes = K.K[S.f].kesik, px = Math.round(W * S.perde), bos = { g: null, y: null }, yf = !!F && H.kip === "yz", tr = (t) => (yf ? null : t && (t.ust.blokaj || (S.tara && t.zayif)));
      const yari = yariAl(S.f, dd(), S.urun); let im; if (F) im = boya(xr, W, Y, boy.Q, sg(F), T, kes, tr(A), yari); else if (B) { im = boya(xr, W, Y, boy.Q, sg(A.g) || bos, T, kes, tr(A), yari, 0, px); im = boya(xr, W, Y, boy.Q, sg(B.g) || bos, T, kes, tr(B), yari, px, W, im); } else im = boya(xr, W, Y, boy.Q, sg(A.g) || bos, T, kes, tr(A), yari);
      xr.putImageData(im, 0, 0);
      const r = dpr(); if (cv.width !== Math.round(w * r) || cv.height !== Math.round(h * r)) { cv.width = Math.round(w * r); cv.height = Math.round(h * r); }
      const x = xv, M = C.ekrana(g, w, h), Z = zemin(), yakin = g.s > 0.16; x.setTransform(r, 0, 0, r, 0, 0); x.clearRect(0, 0, w, h);
      // kara ve deniz zemini ayrı yüzeydedir, yalnız boyanmamış yerde görünür
      if (cz.width !== w || cz.height !== h) { cz.width = w; cz.height = h; } xz.setTransform(1, 0, 0, 1, 0, 0); xz.clearRect(0, 0, w, h); xz.setTransform(...M); xz.fillStyle = "#232a36"; if (yakin) { xz.save(); xz.clip(Z.dis, "evenodd"); xz.fill(Z.g.kara); xz.restore(); xz.save(); xz.clip(Z.kutu); xz.fill(Z.y.kara); xz.restore(); } else xz.fill(Z.g.kara);
      x.save(); x.transform(...M); if (K.K[S.f].su) { x.fillStyle = "#232a36"; if (yakin) { x.save(); x.clip(Z.dis, "evenodd"); x.fill(Z.g.kara); x.restore(); x.save(); x.clip(Z.kutu); x.fill(Z.y.kara); x.restore(); } else x.fill(Z.g.kara); }
      x.lineWidth = 0.5 / g.s; x.strokeStyle = "rgba(255,255,255,.10)"; x.stroke(Z.ag); x.lineJoin = "round";
      const zem = (z) => { const q = yakin ? 1 : 0.8; x.strokeStyle = "rgba(6,9,16,.45)"; x.lineWidth = (2 * q) / g.s; x.stroke(z.kiyi); x.lineWidth = (1.7 * q) / g.s; x.stroke(z.sinir); x.strokeStyle = "#f4f6fb"; x.lineWidth = (1.05 * q) / g.s; x.stroke(z.kiyi); x.strokeStyle = "rgba(240,243,250,.86)"; x.lineWidth = (0.85 * q) / g.s; x.stroke(z.sinir); };
      if (yakin) { x.save(); x.clip(Z.dis, "evenodd"); zem(Z.g); x.restore(); x.save(); x.clip(Z.kutu); zem(Z.y); x.restore(); } else zem(Z.g); x.restore();
      const yer = yerlesim(w, h), sehirler = []; let kondu = false; yer.koy(w - 32, 86, 56, 172, true); { const p = C.uygula(M, ...C.ileri(...IST)); yer.koy(p[0], p[1], 9, 9, true); }
      const sehirKoy = () => { if (kondu) return; kondu = true; for (const [ad, lo, la, s] of SEHIR) if (g.s >= s) {
        const [a, b] = C.uygula(M, ...C.ileri(lo, la)), ist = ad === "İstanbul"; if (a < 4 || b < 4 || a > w - 4 || b > h - 4) continue; x.font = `600 ${ist ? 12.5 : 11.5}px ${YAZI}`; const e = x.measureText(ad).width; let yaz = null;
        if (!hizli) { if (!ist && !yer.koy(a, b, 6, 6)) continue; yaz = [[a + 9 + e / 2, "left", a + 8], [a - 9 - e / 2, "right", a - 8]].find((q) => yer.koy(q[0], b, e, 13)); if (!yaz && !ist) continue; }
        sehirler.push(() => { x.font = `600 ${ist ? 12.5 : 11.5}px ${YAZI}`; x.textBaseline = "middle"; if (yaz) { x.textAlign = yaz[1]; halo(x, ad, yaz[2], b + 0.5, "#fff"); } x.beginPath(); x.arc(a, b, ist ? 3.2 : 2.3, 0, 7); x.fillStyle = "#fff"; x.fill(); x.lineWidth = 1.4; x.strokeStyle = "rgba(6,9,16,.9)"; x.stroke(); });
      } };
      const parca = (t, sol, sag) => {
        x.save(); x.beginPath(); x.rect(sol, 0, sag - sol, h); x.clip();
        const cz = (u) => { const U = K.UST[u], G = t.ust[u]; if (G) cizgiCiz(H, x, U, cizgiAl(H, u, ustD(u), t.urun, t.saat, t.yakin, G), M, g, w, h, yer, !hizli); };
        let mer = null; if (!hizli && S.ust.includes("merkez")) { const o = merkezleri(t.urun, t.saat); if (o) mer = merkezCiz(x, o, M, w, h, yer, "", g.s < 0.075); } sehirKoy(); const isr = H.kip === "yz" && !yf ? yzIsaret(x, HMZ.isaret(H.yz, S.yz, t.urun), M, t.saat, w, h, hizli ? yerlesim(0, 0) : yer) : null;
        const j7i = H.kip === "yz" && !yf ? HMJ.isaret(H.yj, j7B(), t.urun) : null; if (j7i) for (const m of j7i.merkez) { const [a, b] = C.uygula(M, ...C.ileri(m.lo, m.la)); yer.koy(a, b + 5, 34, 36, true); }
        if (!yf) for (const u of ["zc", "tc", "kalc", "jet", "izobar"]) if (S.ust.includes(u)) cz(u);
        if (t.sinir) { if (t.sinir[-24]) sinirCiz(x, H, `${H.gun}${t.urun}${t.saat - 24}`, t.sinir[-24], -8, M, g, "#ffffff", true); if (t.sinir[0]) sinirCiz(x, H, `${H.gun}${t.urun}${t.saat}`, t.sinir[0], -8, M, g, "#ff4fd8"); }
        if (S.kat === "senaryo" && t.rez) sinirCiz(x, H, `${H.gun}${t.urun}${t.saat}r`, t.rez, -4.3, M, g, "#7ff0ff", true);
        if (!hizli && t.ust.ruzgar) okCiz(x, t.ust.ruzgar, yer, g, w, h);
        if (S.ust.includes("iz")) yolCiz(x, H, M, g, t.saat);
        const j7y = j7Ciz(x, j7i, M, w, h, hizli ? yerlesim(0, 0) : yer); if (isr) isr(); if (j7y) j7y();
        if (mer) mer(); senaryoCiz(x, H, M, g, t.saat, t.urun, w, h, hizli ? yerlesim(0, 0) : yer); x.restore();
      };
      if (B && !F) { parca(A, 0, w * S.perde); parca(B, w * S.perde, w); } else parca(A, 0, w);
      for (const f of sehirler) f();
      const fb = farkBolge(); if (fb) for (const q of fb.bolge) if (q.saat === cizim.saat && F2[S.f] === q.alan) { const [a, b] = C.uygula(M, ...C.ileri(q.lo, q.la)); x.beginPath(); x.arc(a, b, 15, 0, 7); x.lineWidth = 5; x.strokeStyle = "rgba(6,9,16,.75)"; x.stroke(); x.lineWidth = 2.2; x.strokeStyle = "#ffe45c"; x.stroke(); x.font = `700 12px ${YAZI}`; x.textAlign = "center"; if (!hizli && yer.koy(a, b + 25, 64, 15)) halo(x, `${K.sayi(q.fark, K.K[S.f].b, true)} ${K.K[S.f].birim}`, a, b + 25, "#ffe45c"); }
      if (S.nokta) { const [a, b] = C.uygula(M, ...C.ileri(...S.nokta)); x.beginPath(); x.arc(a, b, 8, 0, 7); x.moveTo(a - 13, b); x.lineTo(a - 4, b); x.moveTo(a + 4, b); x.lineTo(a + 13, b); x.moveTo(a, b - 13); x.lineTo(a, b - 4); x.moveTo(a, b + 4); x.lineTo(a, b + 13); x.lineWidth = 4; x.strokeStyle = "rgba(6,9,16,.7)"; x.stroke(); x.lineWidth = 1.8; x.strokeStyle = "#fff"; x.stroke(); }
    }
    const F2 = { ayt: "t850", ayz: "z500", ayp: "msl" }, farkBolge = () => { const s = S.sis && H.sen && (S.kat === "ayrisma" || S.kat === "degisim") && H.sen.sistem.find((x) => x.kimlik === S.sis.kimlik); return s ? s[S.kat] : null; };
    const merkezleri = (urun, saat) => { if (H.kip === "yz" || H.kip === "takip") return null; if (S.kat === "senaryo") { const n = senaryodan(H, urun); if (!n) return null; const T = urun === n.urun ? n.merkez : n.temsil && n.temsil.merkez; return ((T || {})[saat] || []).map((m) => [m[0], m[1], m[2], m[3], 0, m[4] || 0]); } const o = H.olgu && H.olgu.merkez && H.olgu.merkez[urun]; const z = K.K[S.f] && /^z/.test(S.f) && !S.ust.includes("izobar") ? null : "msl"; return o && z && o[z] ? o[z][saat] || [] : null; };

    // --- bilgi yazıları ---
    const urunAd = (u) => (H.kat.urun[u] || {}).ad || u, birimi = () => K.K[S.f].birim;
    // haftalık ürün kendi hafta listesini taşıyabilir (46 gün: pazartesi başlar, sıra 1'den); yoksa katalogdaki haftalar. Koşu haftayı doldurmuyorsa yazılan aralık gerçekten ortalamaya giren günlerdir
    const haftaAl = (u = S.urun, saat = S.saat) => { const q = H.kat.urun[u] || {}; return q.hafta ? q.hafta[saat - 1] : (H.kat.hafta || [])[saat]; }, gunEk = (g, n) => new Date(Date.parse(g + "T12:00:00Z") + n * 864e5).toISOString().slice(0, 10);
    const haftaGun = (u = S.urun, saat = S.saat) => { const h = haftaAl(u, saat), n = ((H.kat.urun[u] || {}).gun_sayisi || [])[saat]; return h && n > 0 && n < 7 ? { h: [h[0], gunEk(h[0], n - 1)], n, yok: [gunEk(h[0], n), h[1]] } : { h, n: 7 }; };
    const aralik = ([a, b]) => (a === b ? gunUzun(Date.parse(a + "T12:00:00Z")) : hafta([a, b])), kisaHafta = (u) => { const q = haftaGun(u); return q.n < 7 ? `haftanın 7 gününden ${q.n}${["", "'i", "'si", "'ü", "'ü", "'i", "'sı"][q.n]}, ${aralik(q.yok)} koşuda tam yok` : ""; };
    const an = (saat = S.saat) => (H.kip === "takip" ? HMT.zaman(H.gun, saat) : 0) || (H.kip === "yz" && HMZ.an(H.yz, S.yz, saat)) || (H.kip === "haftalik" ? ((q) => (q.h ? aralik(q.h) : ""))(haftaGun(S.urun, saat)) : anUzun(t0(H.gun) + saat * SA));
    const anYazi = () => (K.K[S.f].tek ? `${gunUzun(t0(H.gun))} çözümlemesi` : !L.length && H.kip === "yz" ? "Bu dönemde veri yok" : an() + (H.kip !== "haftalik" ? "" : haftaGun().n < 7 ? " ortalaması" : " haftasının ortalaması"));
    const baslik = () => (S.kat === "degisim" ? `Bugünkü eksi dünkü tahmin, ${K.K[S.f].uzun.split(", ")[1]}` : H.kip === "yz" && S.yz.s === "ayr" ? `${{ z: "500 hPa yüksekliği", t: "850 hPa sıcaklığı", p: "Yer basıncı" }[S.yz.f] || K.adi(S.f, dd())}, üye gruplarının farkı` : S.fark && S.iki ? `${K.adi(S.f, dd())}, ${cift().map(kisa).join(" − ")}` : K.adi(S.f, dd()));
    const KISA = { ifs: "IFS", gfs: "GFS", aifs: "AIFS", ecort: "ECMWF ort.", geort: "GEFS ort.", geh: "GEFS ort.", ech: "ECMWF ort.", ec46: "ECMWF 46 gün" }, kisa = (u) => (H.kip === "yz" ? HMZ.kisaAd(H.yz, S.yz, u) : H.kip === "takip" ? HMT.kisaAd(H.ye, H.kat, S.ye, u) : 0) || KISA[u] || (H.kat.urun[u] || {}).kisa || (H.kat.urun[u] || {}).ad || u;
    const kosuSoz = (u) => { const q = H.kat.urun[u] || {}; if (u === "yz" && H.yz.yj) return "Yapay zekâ, temel tahmin"; return q.kosu && q.tur !== "yzuye" ? `${esc(q.ad)}, ${anKisa(q.kosu)} koşusu` : esc(q.ad); };      // tek üyenin adı koşusunu zaten taşır
    const kosuYaz = () => { const g = S.saat / 24, k = K.K[S.f], h = H.kip === "haftalik" && [...new Set([S.urun, S.iki].filter(Boolean).map(kisaHafta).filter(Boolean))].join("; "); $(".hm-kosu").innerHTML = (H.kip === "takip" ? HMT.urunSoz(H.ye, H.kat, S.ye, S.urun, S.iki, S.fark && S.iki ? cift() : null) : kosuSoz(S.urun) + (S.iki ? ` · ${kosuSoz(S.iki)}` : "")) + (k.tek || !L.length ? "" : H.kip === "haftalik" ? (h ? ` · ${h}` : "") : ` · ${(H.kip === "yz" && HMZ.gunleri(H.yz, S.yz, S.saat)) || (g < 1 ? "bugün" : `${Math.floor(g)}. gün`)}${H.kip === "takip" && !S.ye.yol ? ((x) => x && `, ${x}`)(HMT.hedefe(HMT.aday(H.ye, H.kat, S.ye.kimlik), H.gun, S.saat)) : ""}`) + (S.not ? `<br>${esc(S.not)}` : ""); };
    const j7B = () => (H.yj && H.kip === "yz" ? HMJ.donemi(H.yj, H.yz, S.yz, S.saat) : null), yzDurum = () => ({ yeni: HMJ.kan(H.yz, j7B(), S.yz, S.saat), fark: S.fark && !!S.iki, iki: S.iki, bos: !L.length, takip: !!H.ye }), kanYaz = () => { const e = $(".hm-kan"); if (H.kip === "yz" && e) e.innerHTML = HMZ.kan(H.yz, S.yz, S.saat, yzDurum()); const y = H.kip === "yz" && $('[data-zs="yeni"]'); if (y) y.innerHTML = HMZ.yeniAd(H.yz, S.yz, H.kat, S.saat); el.classList.toggle("ozel", H.kip === "yz" && (!!HMZ.OZEL[S.yz.s] || S.yz.s === "ayr" || !!S.iki)); };
    function yazilar() {
      const k = K.K[S.f]; $(".hm-bas h3").textContent = baslik(); $(".hm-an").textContent = anYazi(); kosuYaz(); kanYaz();
      const A = $$(".hm-ara button b"); const sn = H.kip === "senaryo", zk = H.kip === "yz" || H.kip === "takip"; $$(".hm-ara button").forEach((b, i) => { b.hidden = zk ? i < 3 || urunler().length < 2 : sn && (i < 3 || S.kat !== "senaryo"); }); A[0].textContent = sn || zk ? k.ad : (K.HAZIR.find((p) => p.f === S.f && (p.d || 0) === (dd() || 0) && !p.fark === !S.fark && !p.h === (H.kip !== "haftalik")) || {}).ad || K.adi(S.f, dd(), 1); A[1].textContent = kisa(S.urun); A[2].textContent = dd() ? (S.f === "yas" && S.d === 2 ? "2 metre" : `${S.d} hPa`) : "yer"; A[3].textContent = S.iki ? `${kisa(S.iki)}${S.fark ? ", fark" : ""}` : "kapalı";
      $(".hm-ara").classList.toggle("hm-tek", zk);
      $$(".hm-ara button")[2].disabled = !k.d || k.d.length < 2;
      $$("[data-kip]").forEach((b) => { b.setAttribute("aria-pressed", b.dataset.kip === H.kip); if (b.dataset.kip === "haftalik") b.hidden = !H.kat.hafta; });
      const yzMi = zk || sn; $$(".hm-tur [data-tur]").forEach((b) => { b.setAttribute("aria-pressed", (b.dataset.tur === "yz") === yzMi); if (b.dataset.tur === "yz") b.disabled = !H.yz && !senVar(); }); $(".hm-kip").hidden = yzMi;
      $$("[data-gor]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.gor === S.gor));
      const pr = $(".hm-perde"); pr.hidden = !S.iki || S.fark; if (!pr.hidden) { pr.style.setProperty("--x", `${100 * S.perde}%`); const [a, b] = pr.querySelectorAll("b"); a.textContent = kisa(S.urun); b.textContent = kisa(S.iki); }
      lejant(); zamanYaz();
    }
    // taranan yerin, haritada verisi olan alandaki payı (yüzde, enlemle ağırlıklı); taranacak yer yoksa null
    const taraPay = () => { let a = 0, b = 0; for (const t of [cizim.A, cizim.B]) if (t && t.zayif && t.g && t.g.g) { const g = t.zayif.g, z = t.g.g, es = z.nx === g.nx && z.ny === g.ny && z.la === g.la && z.lo === g.lo; for (let j = 0, k = 0; j < g.ny; j++) { const w = Math.cos((g.la - j * g.d) * RAD); for (let i = 0; i < g.nx; i++, k++) { const v = es ? z.v[k] : C.deger(z, g.lo + i * g.d, g.la - j * g.d); if (v !== v) continue; b += w; if (g.v[k] >= 0.5) a += w; } } } return a > 0 ? Math.max(1, Math.round((100 * a) / b)) : null; };
    // açık fark haritasının normalinin dönemi: paketin kendi kaydından
    const donem = () => { const q = K.K[S.f].alan(dd()).map(cozAlan).find((x) => x.iklim); return (q && (src.ek(H.kat, iklimi(H), q.alan) || {}).donem) || "1990–2019"; };
    // iki ürünün sapması aynı normale göre mi: yayımcının kendi iklimine göre verilen sapma (ec46) ile ERA5 sapmasının farkı alınmaz
    const uyumlu = (a, b) => !!(H.kat.urun[a] || {}).referans === !!(H.kat.urun[b] || {}).referans;
    const senVar = () => !!(H.sen && H.sen.sistem.length);
    function lejant() {
      const p = palet(), k = K.K[S.f], n = p.r.length, her = Math.ceil(p.e.length / 9), b = k.b && p.e.some((e) => e % 1) ? (p.e.some((e) => (e * 10) % 1) ? 2 : 1) : p.e.some((e) => e % 1) ? (p.e.some((e) => Math.abs(((e * 10) % 1)) > 1e-6) ? 2 : 1) : 0, orta = p.e.length / 2, goster = (i) => (S.fark || k.isaret ? (i < orta ? orta - 1 - i : i - orta) % her === 0 : i % her === 0);
      const UL = S.ust.map((u) => { const U = K.UST[u], d = ustD(u); return { izobar: `<span><i style="--c:#fff"></i>Yer basıncı, ${U.ara && U.ara(yakinMi())} hPa arayla</span>`, zc: `<span><i style="--c:#0b0d12;--k:#fff"></i>${d} hPa yüksekliği, ${U.ara && U.ara(0, d)} m arayla</span>`, tc: `<span><i class="ks" style="--c:#ffe08a"></i>${d} hPa sıcaklığı, 4 °C arayla</span>`, kalc: '<span><i class="ks" style="--c:#ffb3c8"></i>1000–500 kalınlığı, 60 m arayla</span>', jet: '<span><i style="--c:#ff9d2e"></i>250 hPa hızı: 30, 45, 60, 75, 90 m/s</span>', ruzgar: `<span><em>⚑</em>${d ? d + " hPa" : "10 metre"} rüzgârı: yarım çentik 9, tam çentik 19, üçgen 93 km/sa</span>`, merkez: '<span><em class="y">Y</em> yüksek, <em class="a">A</em> alçak basınç, hPa</span>', iz: "<span><i class=\"iz\"></i>Merkezin izi: dolu geçmiş, kesikli sonrası, nokta 24 saat. Rüzgâr yönü değildir</span>", onceki: '<span><i style="--c:#ff4fd8"></i>−8 °C sınırı şimdi <i class="ks" style="--c:#fff"></i>24 saat önce</span>', blokaj: '<span><i class="tr"></i>Blokaj bölgesi</span>' }[u]; });
      let tara = null; const yjMi = H.kip === "yz" && [S.urun, S.iki].includes("yj"), yf = H.kip === "yz" && S.fark && !!S.iki; if (yf) UL.length = 0; if (H.kip === "yz" && !yf && cizim && cizim.A && (cizim.A.zayif || cizim.B && cizim.B.zayif)) tara = taraPay();
      if (H.kip === "yz" && !yf) { const I = [S.urun, S.iki].filter(Boolean).map((u) => HMZ.isaret(H.yz, S.yz, u)).filter(Boolean), Q = I.flatMap((x) => x.L.map((y) => y.tur)), Y = I.flatMap((x) => x.yol.map((y) => y.tur));      // çizilen işaretler; yan yana görünümde iki yanınkiler
        if (Q.includes("blok")) UL.push('<span><i class="hl" style="--c:#ffd98a"></i>Blokajın olağandan sık olduğu yer ve üye payı; fark sıradan oynama olabilir</span>'); if (Q.includes("rezerv")) UL.push('<span><i class="hl" style="--c:#7ff0ff"></i>Soğuk rezervin olağandan sık olduğu yer ve üye payı; fark sıradan oynama olabilir</span>');
        if (Y.includes("hava")) UL.push('<span><i style="--c:#ffe45c;height:3px"></i>İstanbul\'a inen soğuk havanın son iki günlük yolu</span>'); if (Y.includes("merkez")) UL.push('<span><i style="--c:#7ff0ff;height:3px"></i>Soğuk hava merkezinin yolu</span>');
        const J = [S.urun, S.iki].filter(Boolean).map((u) => HMJ.isaret(H.yj, j7B(), u)).filter(Boolean); if (J.some((q) => q.eksen.length)) UL.push('<span><i style="--c:#8fd0ff;height:3px"></i>Sırt ekseni</span><span><i style="--c:#ff7b6b;height:3px"></i>Oluk ekseni</span>', '<span><i class="ks" style="--c:#fff"></i>Kesikli: önceki dönemdeki yeri</span>'); if (J.some((q) => q.merkez.length)) UL.push('<span><em class="y">Y</em> yüksek, <em class="a">A</em> alçak basınç merkezi, hPa</span>'); }
      if (H.kip === "takip" && !S.ye.yol && L.length > 1) UL.push('<span><i style="--c:#fff;width:4px;height:18px;vertical-align:-4px;border-radius:2px"></i>Çizelgedeki beyaz çubuk: hedefin ortası</span>');
      if (S.kat === "senaryo") UL.push('<span><i class="ks" style="--c:#7ff0ff"></i>Soğuk rezerv: normalden en az 4,3 °C soğuk alan</span>', '<span><i style="--c:#ffe45c;height:3px"></i>Soğuğun muhtemel yolu</span>');
      $(".hm-lej").innerHTML = `<div class="hm-ska" style="--n:${n}">${p.r.map((c, i) => `<i style="background:${K.css(c)}"${c ? "" : ' class="bos"'}></i>`).join("")}</div><div class="hm-say num" style="--n:${n}">${p.e.map((e, i) => (goster(i) ? k.kesik && !S.fark ? `<span style="--i:${i + 1.5}">${i + 1}</span>` : `<span${(S.fark || k.isaret) && n > 13 ? (i === orta - 1 ? ' class="sol"' : i === orta ? ' class="sag"' : "") : ""} style="--i:${i + 1}">${K.sayi(e, e % 1 ? b : 0, S.fark || k.isaret)}</span>` : "")).join("")}</div>
<p>${S.f === "deniz" ? "Dört koşuldan kaçı sağlanıyor" : esc(birimi()) || "Boyalı yer: bölge"}${k.ref ? `. Normal: ERA5 ${esc(donem())}, aynı ${H.kip === "haftalik" ? "haftanın" : "günün"} ortalaması` : ""}${H.kip === "yz" && S.yz.s === "ayr" ? `. Artı değer: ${HMJ.ceyrek(H.yj, j7B()) ? "Türkiye'nin en soğuk kaldığı çeyrek" : "soğuk ulaşan"} üyelerde daha yüksek` : (H.kip === "yz" || H.kip === "takip") && k.isaret && !S.fark ? ". Normal: ERA5 1991–2020" : k.hafta46 ? ". Normal: ECMWF'nin kendi geçmiş tahminleri (model iklimi), ERA5 değil" : ""}${S.fark ? `. Artı değer: ${esc(kisa(cift()[0]))} daha yüksek` : S.kat === "ayrisma" ? ". Artı değer: GEFS daha yüksek" : S.kat === "degisim" ? ". Artı değer: bugünkü tahmin daha yüksek" : ""}</p>${tara === null ? "" : `<div class="hm-tar"><span>${S.tara ? '<i class="tr"></i>Taralı yer: ' + (yjMi ? "temel tahminin geçmiş sınamasında beceri gösterilemedi; geliştirilen tahmin nokta nokta sınanmadı" : "geçmiş sınamada beceri gösterilemedi") : `Tarama kapalı. Haritanın yaklaşık ${`%${tara}`} kadarında geçmiş sınamada beceri gösterilemedi`}</span><button data-tara aria-pressed="${S.tara}">${S.tara ? "Taramayı kapat" : "Taramayı aç"}</button></div>`}${UL.length ? `<div class="hm-an2">${UL.join("")}</div>` : ""}`;
    }

    // --- zaman çizelgesi ---
    let L = [];
    function zamanYaz() {
      L = kareler(); const ser = $(".hm-ser"), kutu = $(".hm-zaman"), tek = L.length < 2; kutu.hidden = tek; if (tek) return; const a = L[0], b = L.at(-1), x = (s) => (100 * (s - a)) / (b - a), T = t0(H.gun);
      const hf = H.kip === "haftalik"; ser.classList.toggle("hm-hf", hf); let g = ""; const zh = H.kip === "yz" && S.yz.b === "hafta";
      if (zh) { const adim = Math.ceil(L.length / (H.w < 520 ? 3 : 5)); g = L.map((s, i) => { const p = HMZ.pencere(H.yz, S.yz, s); return i % adim === Math.floor(((L.length - 1) % adim) / 2) ? `<span style="left:${Math.min(86, Math.max(8, x(s)))}%">${HMZ.ara(p.ilk, p.son, true)}</span>` : ""; }).join(""); } else
      if (hf) g = L.map((s) => { const [p, q] = haftaGun(S.urun, s).h; return `<span style="left:${x(s)}%">${H.w < 520 ? HMZ.ara(p, p, true) : HMZ.ara(p, q, true)}</span>`; }).join("");
      else { const her = Math.max(1, Math.ceil((b - a) / 24 / (H.w < 520 ? 6 : 12))); for (let s = Math.ceil((a + 3) / 24) * 24 - 3, i = 0; s <= b; s += 24, i++) g += `<u style="left:${x(s)}%"></u>${i % her === 0 && x(s + 12) < 97 ? `<span style="left:${x(s + 12)}%">${gunAd(T + (s + 12) * SA)}<b>${gunNo(T + (s + 12) * SA)}</b></span>` : ""}`; }
      const hd = H.kip === "takip" && !S.ye.yol ? HMT.hedefSaat(HMT.aday(H.ye, H.kat, S.ye.kimlik), H.gun) : null;
      if (H.kip === "takip") { const her = Math.max(1, Math.ceil(L.length / (H.w < 520 ? 6 : 12))), k = L.includes(hd) ? L.indexOf(hd) : 0; g = L.map((s, i) => ((i - k) % her || x(s) < 3 || x(s) > 97 ? "" : `<span style="left:${x(s)}%">${gunAd(T + s * SA + SA * 12)}<b>${gunNo(T + s * SA + SA * 12)}</b></span>`)).join(""); }      // günlük haritada gün, kendi çentiğinin üstünde; hedef gün hep yazılır
      $(".hm-gun").innerHTML = g; $(".hm-cet").innerHTML = L.map((s) => `<i${s === hd ? ' class="hd"' : ""} style="left:${x(s)}%"></i>`).join(""); ser.style.setProperty("--x", `${x(S.saat)}%`);
      ser.setAttribute("aria-valuemin", 0); ser.setAttribute("aria-valuemax", L.length - 1); ser.setAttribute("aria-valuenow", L.indexOf(S.saat)); ser.setAttribute("aria-valuetext", an());
      const o = $(".hm-oyn"); o.hidden = hf; o.setAttribute("aria-label", H.oynuyor ? "Durdur" : "Oynat"); o.innerHTML = H.oynuyor ? '<svg viewBox="0 0 20 20" width="20" height="20" fill="currentColor"><path d="M5 4h3.6v12H5zM11.4 4H15v12h-3.6z"/></svg>' : '<svg viewBox="0 0 20 20" width="20" height="20" fill="currentColor"><path d="M6 3.5v13l10.5-6.5z"/></svg>';
    }
    const enYakin = (s) => L.reduce((a, b) => (Math.abs(b - s) < Math.abs(a - s) ? b : a), L[0] ?? 0);
    const eski = (v) => { const y = $(".hm-yor"); y.classList.toggle("eski", v); y.setAttribute("aria-busy", v); };      // başka karenin yorumu soluk durur; silinirse sayfa zıplar
    async function saate(s, sessiz) { S.saat = s; yazilarHafif(); eski(true); const o = await hazirla(); if (o && (!sessiz || !H.oynuyor && !sur)) { kartYaz(); yorumla(); } return o; }
    function yazilarHafif() { const a = L[0], b = L.at(-1); if (L.length > 1) $(".hm-ser").style.setProperty("--x", `${(100 * (S.saat - a)) / (b - a)}%`); $(".hm-an").textContent = anYazi(); kosuYaz(); const s = $(".hm-ser"); s.setAttribute("aria-valuenow", L.indexOf(S.saat)); s.setAttribute("aria-valuetext", an()); if (S.nokta) nokta(); kanYaz(); }
    const onYukle = (i, n) => { for (let k = 1; k <= n; k++) { const s = L[(i + k) % L.length]; if (s !== undefined) { takim(s, S.urun, yakinMi()).catch(() => {}); if (S.iki) takim(s, S.iki, yakinMi()).catch(() => {}); } } };
    async function oynat(ac) {
      if (ac === H.oynuyor) return; H.oynuyor = ac; zamanYaz(); if (!ac) { kartYaz(); yorumla(); return; }
      while (H.oynuyor && el.isConnected && !document.hidden && el.offsetParent !== null) { const i = H.giris === S.saat ? 0 : (L.indexOf(S.saat) + 1) % L.length, t = performance.now(); H.giris = null; onYukle(i, 4); if (!(await saate(L[i], true)) && !H.oynuyor) break; await new Promise((r) => setTimeout(r, Math.max(40, (i === L.length - 1 ? 1100 : 420) - (performance.now() - t)))); }
      if (H.oynuyor) { H.oynuyor = false; zamanYaz(); kartYaz(); yorumla(); }
    }

    // --- yorum ---
    // sayı ile birimi satır sonunda ayrılmaz
    const bag = (x) => esc(x).replace(/(\d) (?=(?:°C|hPa|km|mm|cm|m|m\/s|gün|puan|kg\/m\/s|J\/kg)(?![a-zçğıöşü]))/g, "$1\u00a0");
    let yorZaman = 0; const yorumla = () => { clearTimeout(yorZaman); yorZaman = setTimeout(async () => {
      const kut = $(".hm-yor div"), no = H.sira; if (!cizim || cizim.saat !== S.saat || typeof HMY === "undefined") return; const bitti = () => { if (no === H.sira) eski(false); };
      if (H.kip === "takip") { kut.innerHTML = HMT.yorum({ S, cizim }, H.ye, H.kat, S.ye, H.gun).filter((x) => x && x.length).map((x) => (Array.isArray(x) ? `<ul>${x.map((y) => `<li>${bag(y)}</li>`).join("")}</ul>` : `<p>${bag(x)}</p>`)).join(""); return bitti(); }
      if (H.kip === "yz") { try { const o = S.yz.s === "ayr" ? HMJ.ayrYorum({ S, cizim }, H.yj, j7B() || S.yz.b) : await HMY.yz({ H, ...(S.yz.s === "yeni" ? HMJ.yeni(H.yz, S.yz, S.saat, j7B() || S.yz.b) : {}), S: S.yz.s === "yeni" ? { ...S, yz: { ...S.yz, s: null } } : S, cizim, yz: H.yz, urunAd, kisa, oku: (a) => src.oku(H.kat, S.urun, a, S.saat, false).catch(() => null) }); if (no === H.sira) kut.innerHTML = o.filter((x) => x && x.length).map((x) => (Array.isArray(x) ? `<ul>${x.map((y) => `<li>${bag(y)}</li>`).join("")}</ul>` : `<p>${bag(x)}</p>`)).join(""); } catch (e) { H.hata2 = String(e && e.stack); kut.innerHTML = "<p>Bu harita için yorum kurulamadı.</p>"; } return bitti(); }
      try { const o = await HMY.yorum({ H, S: { ...S, d: dd() }, cizim, katman: (f, d, u, s) => katman(H, f, d, u, s, false), saatler: (f, d, u) => saatler(H, f, d, u), an, urunAd, kisa, merkezler: merkezleri(S.urun, S.saat), senaryo: senaryoBul(H), bolge: farkBolge(), kareler: L, hafta: H.kip === "haftalik" ? { ad: aralik(haftaGun().h || [H.gun, H.gun]), ek: kisaHafta(S.urun) } : null, zaman: (s) => t0(H.gun) + s * SA }); if (no === H.sira) kut.innerHTML = o.map((x) => (Array.isArray(x) ? `<ul>${x.map((y) => `<li>${bag(y)}</li>`).join("")}</ul>` : `<p>${bag(x)}</p>`)).join(""); } catch (e) { H.hata2 = String(e && e.stack); kut.innerHTML = "<p>Bu harita için yorum kurulamadı.</p>"; } bitti();
    }, 160); };

    // --- noktaya dokunma ---
    function nokta() {
      const o = $(".hm-oku"); if (!S.nokta || !cizim) { o.hidden = true; return; } const [lo, la] = S.nokta, R = [], k = K.K[S.f], b = k.b, A = cizim.A;
      if (cizim.F) R.push([cift().map(kisa).join(" − "), K.sayi(degerAl(cizim.F, lo, la), b, true), k.birim]); else { const v = degerAl(A.g, lo, la); R.push([S.iki ? `${kisa(S.urun)}: ${k.ad.toLocaleLowerCase("tr")}` : K.adi(S.f, dd(), 1), K.sayi(k.kesik ? Math.round(v) : v, b, k.isaret), k.birim]); if (cizim.B) R.push([`${kisa(S.iki)}`, K.sayi(degerAl(cizim.B.g, lo, la), b, k.isaret), k.birim]); }
      const eklenen = new Set([S.f + dd()]), ek = (ad, a, f = (v) => v, bas = 0, bir = "") => { const g = src.bellekte(H.kat, S.urun, a, S.saat); if (!g) return; const v = degerAl(g, lo, la); if (Number.isFinite(v)) R.push([ad, K.sayi(f(v), bas), bir]); };
      const tam = H.kip !== "yz" && H.kip !== "takip" && S.kat !== "ayrisma" && S.kat !== "degisim"; if (tam) { if (S.f !== "msl") ek("Yer basıncı", "msl", undefined, 1, "hPa"); if (!eklenen.has("t850")) ek("850 hPa sıcaklığı", "t850", undefined, 1, "°C"); if (!eklenen.has("z500")) ek("500 hPa yüksekliği", "z500", undefined, 0, "m"); if (S.f !== "t2") ek("2 metre sıcaklığı", "t2", undefined, 1, "°C");
      for (const [ad, u, v] of [["10 metre rüzgârı", "u10", "v10"], ...(S.d > 2 ? [[`${S.d} hPa rüzgârı`, ...K.RZ(S.d)]] : [])]) { const U = src.bellekte(H.kat, S.urun, u, S.saat), V = src.bellekte(H.kat, S.urun, v, S.saat); if (!U || !V) continue; const a = degerAl(U, lo, la), c = degerAl(V, lo, la); if (a === a && c === c) R.push([ad, `${yonAd((Math.atan2(-a, -c) / RAD + 360) % 360)} ${K.sayi(Math.hypot(a, c) * 3.6)}`, "km/sa"]); } }
      const y = SEHIR.map((s) => [s[0], C.uzaklik(lo, la, s[1], s[2])]).sort((a, c) => a[1] - c[1])[0], konum = `${K.sayi(Math.abs(la), 1)}° ${la < 0 ? "G" : "K"}, ${K.sayi(Math.abs(lo), 1)}° ${lo < 0 ? "B" : "D"}`;
      o.innerHTML = `<button data-kapa aria-label="Noktayı kapat">×</button><b>${y[1] < 28 ? esc(y[0]) : konum}</b>${y[1] < 28 ? `<small>${konum}</small>` : y[1] < 160 ? `<small>${esc(y[0])} yakını, ${Math.round(y[1] / 10) * 10} km</small>` : ""}<dl class="num">${R.map(([a, v, c], i) => `<div${i ? "" : ' class="ilk"'}><dt>${esc(a)}</dt><dd>${esc(v)}${v === "veri yok" ? "" : ` ${esc(c)}`}</dd></div>`).join("")}</dl>${cizim.saat !== S.saat ? "" : `<small>${esc(K.K[S.f].tek ? "" : an())}</small>`}`; o.hidden = false;
    }
    const yonAd = (d) => ["kuzey", "kuzeydoğu", "doğu", "güneydoğu", "güney", "güneybatı", "batı", "kuzeybatı"][Math.round(d / 45) % 8];

    // --- durum değişimi ---
    async function yenile(tam = true) { const k = K.K[S.f]; L = kareler(); if (L.length && !L.includes(S.saat)) S.saat = enYakin(S.saat); if (k.d && !k.d.includes(S.d)) S.d = k.d[0]; yazilar(); if (cizim) eski(true); const o = await hazirla(); if (S.nokta) nokta(); if (o) { if (H.kip === "yz") lejant(); yorumla(); bilgi(); } if (sec.degisti) sec.degisti({ ...S, kip: H.kip, gun: H.gun }); return o; }
    const haftaTut = () => (H.kip === "haftalik" ? { bas: (haftaAl() || [])[0], kendi: !!(H.kat.urun[S.urun] || {}).hafta } : null), haftaEsle = (o) => { if (!o || !o.bas || H.kip !== "haftalik" || o.kendi === !!(H.kat.urun[S.urun] || {}).hafta) return; const u = (s) => Math.abs(Date.parse(haftaAl(S.urun, s)[0]) - Date.parse(o.bas)); S.saat = kareler().reduce((a, b) => (a === null || u(b) < u(a) ? b : a), null) ?? 0; };
    // seçilen haritayı veren ürün yoksa verene geçer ve bunu yazar
    function uydur(istek) {
      if (H.kip === "yz") { S.urun = HMZ.urun(H.yz, S.yz); return; } if (H.kip === "takip") return; // ürün seçilen dönem ve senaryodan gelir, model tercihi karışmaz
      const k = K.K[S.f], d = dd(), U = urunler(); S.not = ""; if (istek) S.tercih = istek; const is = U.includes(S.tercih) ? S.tercih : U[0]; if (varMi(H, S.f, d, is)) S.urun = is; else { const y = U.find((u) => varMi(H, S.f, d, u)); if (y) { if (!k.topluluk && H.kip !== "haftalik") { const n = urunNeden(is); S.not = `${kisa(is)}: ${n.charAt(0).toLocaleLowerCase("tr")}${n.slice(1)}. ${kisa(y)} gösteriliyor.`; } S.urun = y; } }
      if (S.iki && (S.iki === S.urun || !varMi(H, S.f, d, S.iki))) { S.iki = U.find((u) => u !== S.urun && varMi(H, S.f, d, u)) || null; if (!S.iki) S.fark = false; }
      if (!k) return;
    }
    const senaryoUrun = () => { const s = S.sis && H.sen && H.sen.sistem.find((x) => x.kimlik === S.sis.kimlik); return s && S.kat === "senaryo" ? s.senaryo.map((n) => n.urun) : []; };
    const urunler = () => H.kip === "takip" ? takipUrun() : Object.keys(H.kat.urun).filter((u) => { const t = H.kat.urun[u].tur; if (H.kip === "yz") { const b = HMZ.bant(H.yz, S.yz.b); if (u === "yj") return HMZ.varMi(H.yz, { ...S.yz, s: null }, H.kat, S.yz.f, u); if (/^yj-/.test(u)) return u === S.urun; return u === "yz" ? !!b : !!b && (u === "yzb" ? HMZ.uzun(S.yz.b) : u === "yzg" ? b.saat.some((x) => saatler(H, S.f, dd(), u).includes(x)) : (b.senaryo || []).some((n) => n.urun === u)); } return H.kip === "haftalik" ? t === "haftalık" || u === "geh" || u === "ech" : H.kip === "senaryo" ? senaryoUrun().includes(u) : t === "tek" || t === "topluluk"; });
    // fark haritasının ikinci ürünü: önce başka kurumun aynı türden ürünü, sonra başka kurum, en son aynı kurumun öbür ürünü
    const esUrun = () => { const B = H.kat.urun, a = B[S.urun], L = urunler().filter((u) => u !== S.urun && varMi(H, S.f, dd(), u)); return L.find((u) => B[u].kurum !== a.kurum && B[u].tur === a.tur) || L.find((u) => B[u].kurum !== a.kurum) || L[0] || null; };
    function hazir(p) { const hft = p.h ? haftaTut() : null; if (H.kip === "senaryo" || H.kip === "yz" || H.kip === "takip" || (H.kip === "haftalik") !== !!p.h) { S.saat = p.h ? 0 : enYakinGun(); H.kip = p.h ? "haftalik" : "tahmin"; S.kat = S.sis = null; if (!urunler().includes(S.urun)) S.urun = urunler()[0]; $(".hm-sen").hidden = $(".hm-yz").hidden = $(".hm-7j").hidden = true; } S.f = p.f; if (p.d) S.d = p.d; S.ust = [...p.u]; S.ud = p.ud ?? null; S.fark = !!p.fark; if (p.fark) S.iki = S.iki || esUrun(); else S.iki = null; uydur(p.urun); haftaEsle(hft); if (p.g === K.AYRI && S.saat < 72) { L = kareler(); S.saat = enYakin(ayriSaat()); } if (p.gor) gorunum(p.gor); return yenile(); }
    const enYakinGun = () => 0;
    // belirsizlik ve model farkı ilk günlerde neredeyse sıfırdır: izlenen dönemin ortası, yoksa yedinci gün
    const ayriSaat = () => { const s = H.sen && H.sen.sistem[0]; return s ? ((Date.parse(s.ilk + "T12:00Z") + Date.parse(s.son + "T12:00Z")) / 2 - t0(H.gun)) / SA : 168; };
    function gorunum(ad) { S.gor = ad; H.G = !(GORUNUM[ad] || [])[1] ? acilis(H.w, H.h) : sigdir(GORUNUM[ad][1], H.w, H.h); boy = null; }

    // --- erken sistem takibi (7K) ---
    const takipUrun = () => { const q = S.ye || {}, a = q.yol ? null : HMT.aday(H.ye, H.kat, q.kimlik); return q.yol ? HMT.yonler(H.ye, H.kat, q.donem).map((y) => y.harita) : a ? [a.harita.urun, ...HMT.kosular(H.kat, a).map((g) => g.u).filter(Boolean)] : []; };
    // q: {kimlik, urun, kosu} adayın gelişimi ya da (kosu) aynı hedef günün en eski koşusu ile bugünkü yan yana; {donem, bolge} soğuğun yönü; {f} alan. Verilmeyen eskisi gibi kalır
    function takipAc(q = {}) {
      const kat = H.kat, o = (H.kip === "takip" && S.ye) || {}, A = H.ye ? HMT.adaylar(H.ye, kat) : [], D = H.ye ? HMT.donemler(H.ye).map(([d]) => d).filter((d) => HMT.yonler(H.ye, kat, d).length) : []; if (!A.length && !D.length) return false;
      const yol = D.length > 0 && (q.donem !== undefined || !A.length || (q.kimlik === undefined && !!o.yol)), n = { yol, f: q.f || o.f || "t", hepsi: !!(q.hepsi || o.hepsi) }, geldi = H.kip !== "takip"; let u, ilk, h;
      if (yol) { n.donem = D.includes(q.donem) ? q.donem : D.includes(o.donem) ? o.donem : D[0]; const Y = HMT.yonler(H.ye, kat, n.donem), y = Y.find((x) => (x.bolge || x.harita) === q.bolge) || Y.find((x) => x.harita === (q.urun || S.urun)) || Y[0]; u = y.harita; ilk = geldi || !o.yol || o.donem !== n.donem; }
      else { const a = HMT.aday(H.ye, kat, q.kimlik ?? o.kimlik) || A[0]; n.kimlik = a.kimlik; ilk = geldi || o.yol || o.kimlik !== a.kimlik; h = HMT.hedefSaat(a, H.gun); u = q.urun || (ilk || q.kimlik !== undefined ? a.harita.urun : S.urun); if (q.kosu) { const G = HMT.kosular(kat, a).filter((g) => g.u && g.u !== a.harita.urun); if (G.length) { u = G[0].u; S.iki = a.harita.urun; } } }
      H.kip = "takip"; S.ye = n; S.kat = S.sis = null; S.not = ""; S.urun = u; if (ilk && !q.kosu || S.iki === u || !takipUrun().includes(S.iki)) S.iki = null; S.fark = S.fark && !!S.iki; const E = HMT.ALAN; if (!E[n.f] || !HMT.alanVar(kat, u, n.f)) n.f = Object.keys(E).find((f) => HMT.alanVar(kat, u, f)) || "t";
      S.f = E[n.f][1]; S.d = E[n.f][2] || S.d; S.ud = n.f === "z" ? 500 : null; S.ust = E[n.f][3].filter((x) => K.UST[x].alan(x === "zc" ? 500 : E[n.f][2]).every((a) => src.ek(kat, u, a))); if (q.kosu) S.perde = 0.5;
      $(".hm-yz").hidden = $(".hm-7j").hidden = true; el.classList.remove("ozel"); L = kareler(); { const ac = yol ? ilk : ilk || q.kimlik !== undefined || q.kosu; S.saat = !ac ? enYakin(S.saat) : yol || h === null ? L[L.length >> 1] ?? 0 : enYakin(h); if (ac) H.giris = S.saat; } takipCubuk(); return yenile();
    }
    function takipCubuk() { const k = $(".hm-sen"); k.hidden = false; k.innerHTML = HMT.cubuk(H.ye, H.kat, S.ye, S.urun, !!sec.geri, !!H.yz); for (const s of k.querySelectorAll('[aria-pressed="true"]')) { const u = s.parentElement; u.scrollLeft += s.getBoundingClientRect().left - u.getBoundingClientRect().left - 16; } }
    // --- senaryo kipi ---
    // --- yapay zekâ haritaları ---
    // geliştirilen tahmin, kendi haritasını verdiği dönem ve alanda kendiliğinden açılır; elle seçilen motor (S.motor) ekran açık kaldıkça geçerlidir. O alanın geliştirilen tahmin paketi yoksa temel tahmin. Kaydırarak izlemede temel tahmin açılır: geliştirilen tahmin haftaların yalnız bir bölümü için kurulduğundan kareler arasında iki tahmin karışır
    const motorSec = (n) => { if (n.s !== null && n.s !== "yeni") return n.s; if (!HMZ.varMi(H.yz, { ...n, s: null }, H.kat, n.f, "yj")) return null; if (S.iki) return n.s; if (S.motor) return S.motor === "yj" ? "yeni" : null; return n.b !== "hafta" && HMZ.motoru(H.yz, n, 0) === "acik" ? "yeni" : null; };
    function yzAc(q = {}) {
      if (!H.yz) return senaryoAc({}); const o = S.yz || {}, b = q.b || o.b || HMZ.acilis(H.yz), n = { b, s: "s" in q ? q.s : b === o.b ? o.s : null, uye: !!q.uye, f: q.f || o.f || "z" }, geldi = H.kip !== "yz", es = o.b; H.kip = "yz"; if (geldi) S.iki = null; if (n.s === undefined) n.s = null; if (!("s" in q)) n.s = motorSec(n); S.kat = S.sis = null; S.fark = S.fark && !geldi && !("s" in q || "uye" in q); S.not = ""; S.yz = n;
      S.urun = HMZ.urun(H.yz, n); if (!HMZ.varMi(H.yz, n, H.kat)) n.f = Object.keys(HMZ.ALAN).find((f) => HMZ.varMi(H.yz, n, H.kat, f)) || "z"; S.f = HMZ.katman(n); S.d = HMZ.DUZ[n.f] || S.d; S.ud = n.f === "z" || n.f === "b" || n.f === "sz" ? 500 : null; S.ust = HMZ.UST[n.f].filter((u) => K.UST[u].alan(500).every((a) => src.ek(H.kat, S.urun, a))); if (S.iki && (S.iki === S.urun || !urunler().includes(S.iki) || !HMZ.varMi(H.yz, n, H.kat, n.f, S.iki))) S.iki = null; if (!S.iki) S.fark = false;
      L = kareler(); if (q.saat !== undefined) S.saat = enYakin(q.saat); else if (geldi || es !== b || n.s !== o.s && (n.s === "ayr" || o.s === "ayr")) S.saat = b === "hafta" ? enYakin(24 * 17) : L[0] ?? 0; cubukYaz(); return yenile();
    }
    // haritanın altındaki bölümler kareye bağlıdır (kaynak payları güne, endeks katkısı pencereye): değişen metin yeniden yazılır, açık bölümler açık kalır
    function kartYaz() { if (H.kip !== "yz") return; const j = $(".hm-7j"), m7 = j7Kart(); j.hidden = !m7; bolumYaz(j, m7); bolumYaz($(".hm-yz"), HMZ.kart(H.yz, S.yz, S.saat)); }
    function bolumYaz(z, m) { if (z.kart === m && (z.innerHTML || !m)) return; const ad = (x) => x.querySelector("summary").textContent, a = [...z.querySelectorAll("details[open]")].map(ad); z.kart = m; z.innerHTML = m; for (const d of z.querySelectorAll("details")) if (a.includes(ad(d))) d.open = true; }
    const urunVar = (u) => !!u && !!H.kat.urun[u] && (/^yj/.test(u) ? Object.keys(H.kat.alan).some((k) => k.startsWith(`${u}/`)) : !/^yz-/.test(u) || ((HMZ.bant(H.yz, j7B() || S.yz.b) || {}).senaryo || []).some((n) => n.urun === u));
    const j7Kart = () => HMJ.kart(H.yj, { b: j7B(), q: S.yz, urun: S.urun, var: urunVar, yz: H.yz, saat: S.saat });
    function cubukYaz() { const k = $(".hm-sen"); k.hidden = false; k.innerHTML = HMZ.cubuk(H.yz, S.yz, H.kat, senVar(), S.saat, yzDurum()); $(".hm-yz").hidden = false; kartYaz(); for (const s of k.querySelectorAll('[data-zb][aria-pressed="true"], .hm-cip [aria-pressed="true"]')) { const u = s.parentElement; u.scrollLeft += s.getBoundingClientRect().left - u.getBoundingClientRect().left - 16; } }
    // rapordaki düğmeler: senaryoyu, ayrışmayı, eski–yeni çiftini ya da izlenecek yeri haritada açar
    async function j7Git(tur, v) {
      oynat(false); const b = j7B(); sahne.scrollIntoView({ block: "center" });
      if (tur === "sen") return yzAc({ b: b || S.yz.b, s: v, saat: S.saat });
      if (tur === "ayr") { S.iki = null; S.fark = false; return yzAc({ b: S.yz.b === "hafta" ? b : S.yz.b, s: "ayr", saat: 0 }); }
      if (tur === "kars") { const ac = (f) => HMZ.varMi(H.yz, { ...S.yz, s: null }, H.kat, f, "yj") && HMZ.motoru(H.yz, { ...S.yz, f }, S.saat) === "acik", f = [S.yz.f, "z", "t", "p"].find(ac) || S.yz.f; S.iki = null; S.fark = false; await yzAc({ s: null, f, saat: S.saat }); S.iki = "yj"; S.perde = 0.5; cubukYaz(); return yenile(); }
      if (tur === "izle") { const x = ((H.yj || {}).izle || [])[+v]; if (!x) return; S.iki = null; S.fark = false; await yzAc({ b: "g1", s: null, f: { msl: "p", t850: "t", z500: "z" }[x.alan] || (x.tur === "sib_yuk" ? "p" : "z"), saat: 24 * ((x.gun || []).at(-1) || 1) }); S.gor = ""; const [X, Y] = C.ileri(x.lo, x.la); H.G = kistir({ x: X, y: Y, s: Math.max(0.12, H.G.s), a: 0 }, 0.05); H.G.a = aci(H.G, H.w, H.h); boy = null; S.nokta = [x.lo, x.la]; return yenile(); }
    }
    const urunDolu = (u) => Object.keys(H.kat.alan).some((k) => k.startsWith(`${u}/`));
    const katDolu = (s, k) => !!(s[k] && s[k].urun && urunDolu(s[k].urun));      // karşılaştırma haritası bu sabah gerçekten çizildi mi
    function senaryoCubugu() {
      if (H.kip !== "yz") $(".hm-yz").hidden = $(".hm-7j").hidden = true; else return;
      const k = $(".hm-sen"), Q = H.sen && S.sis; k.hidden = H.kip !== "senaryo" || !Q; if (k.hidden) return; const s = H.sen.sistem.find((x) => x.kimlik === S.sis.kimlik), n = s.senaryo.find((x) => x.tur === S.sis.tur) || s.senaryo[0], yz = (p) => `%${Math.round(100 * p)}`;
      k.innerHTML = `${H.yz ? '<div class="hm-cip"><button data-tur="yz">← 35 günlük haritalar</button></div>' : ""}${H.sen.sistem.length > 1 ? `<div class="hm-cip">${H.sen.sistem.map((x) => `<button data-sis="${esc(x.kimlik)}" aria-pressed="${x === s}">${esc(x.baslik)}</button>`).join("")}</div>` : `<p>${s.sistem ? "Sistem" : "İzlenen hafta, sistem değil"}: <b>${esc(s.baslik)}</b></p>`}
<div class="hm-cip tk">${s.senaryo.map((x) => `<button data-sen="${esc(x.tur)}" aria-pressed="${S.kat === "senaryo" && x === n}"><b class="num">${yz(x.pay)}</b> ${x.ana ? "Ana: " : ""}${esc(x.ad)}</button>`).join("")}</div>
<div class="hm-cip"><button data-skat="senaryo" aria-pressed="${S.kat === "senaryo" && !S.sis.uye}">Senaryonun ortalaması</button>${n.temsil ? `<button data-skat="uye" aria-pressed="${S.kat === "senaryo" && !!S.sis.uye}"${urunDolu(n.temsil.urun) ? "" : " disabled"}>Temsilî üye</button>` : ""}${katDolu(s, "ayrisma") ? `<button data-skat="ayrisma" aria-pressed="${S.kat === "ayrisma"}">Modeller nerede ayrışıyor</button>` : ""}${katDolu(s, "degisim") ? `<button data-skat="degisim" aria-pressed="${S.kat === "degisim"}">Dünden bugüne fark</button>` : ""}</div>${n.temsil && !urunDolu(n.temsil.urun) ? `<p class="hm-yok">Temsilî üyenin haritası yok. ${esc(K.dusen(H.kat, n.temsil.urun))}.</p>` : ""}
<div class="hm-cip">${[["t", "850 sıcaklık"], ["ta", "850 fark"], ["z", "500 yükseklik"], ["za", "500 fark"], ["msl", "Basınç"]].filter(() => S.kat === "senaryo").concat(S.kat === "senaryo" ? [] : [["ayt", "850 sıcaklık"], ["ayz", "500 yükseklik"], ["ayp", "Yer basıncı"]]).map(([f, ad]) => `<button data-sf="${f}" aria-pressed="${S.f === f}">${ad}</button>`).join("")}</div>`;
    }
    function senaryoAc({ kimlik, tur, kat = "senaryo", uye = false, saat, f, varis, bas = false }) {
      const s = H.sen.sistem.find((x) => x.kimlik === kimlik) || H.sen.sistem[0], n = s.senaryo.find((x) => x.tur === tur) || s.senaryo.find((x) => x.ana) || s.senaryo[0], yeni = bas || H.kip !== "senaryo" || !S.sis || S.sis.kimlik !== s.kimlik; H.kip = "senaryo"; S.sis = { kimlik: s.kimlik, tur: n && n.tur, uye }; const oncekiKat = S.kat; S.kat = kat; S.iki = null; S.fark = false; S.not = "";
      if (kat === "senaryo") { S.sis.uye = uye = uye && !!n.temsil && urunDolu(n.temsil.urun); S.urun = uye ? n.temsil.urun : n.urun; if (f) S.f = f; else if (yeni || oncekiKat !== "senaryo") S.f = "t"; S.d = /^z/.test(S.f) ? 500 : 850; S.ust = S.f === "z" ? ["izobar", "merkez"] : ["izobar", "merkez"]; }
      else { const e = !f && (s[kat].bolge || [])[0]; S.urun = s[kat].urun; S.f = f || (e ? { t850: "ayt", z500: "ayz", msl: "ayp" }[e.alan] : "ayt"); S.ust = []; if (e && saat === undefined) saat = e.saat; }
      S.ud = null; L = kareler(); if (saat !== undefined) S.saat = saat; else if (yeni && n) H.giris = S.saat = varisSaati(s, n, varis); senaryoCubugu(); return yenile();
    }
    // ilk kare: soğuğun geliş günü (kartın verdiği ortanca); bilinmiyorsa sistemin dördüncü günü
    const varisSaati = (s, n, gun) => enYakin(n.varis ?? (gun ? (Date.parse(gun + "T12:00Z") - t0(H.gun)) / SA : (Date.parse(s.ilk + "T00:00Z") - t0(H.gun)) / SA + 72));

    // --- alt pencereler ---
    // 46 günlük ürün yalnız kendi üç haritasını verir: ona geçerken ve ondan dönerken yakın anlamlı harita açılır
    const hafta46 = (u) => { const a = u === "ec46", b = !!K.K[S.f].hafta46; if (H.kip !== "haftalik" || a === b) return null; const f = a ? { msla: "hbp", za: "hbp" }[S.f] || "hbt" : { hbp: "msla" }[S.f] || "ta"; return K.HAZIR.find((p) => p.h && p.f === f && varMi(H, f, p.d || 0, u)) || null; };
    const kipte = (kip, f) => { const e = H.kip; H.kip = kip; try { return f(); } finally { H.kip = e; } };
    const hazirMi = (p) => kipte(p.h ? "haftalik" : "tahmin", () => { const n = urunler().filter((u) => varMi(H, p.f, p.d || 0, u)).length; return p.fark ? n > 1 : n > 0; }), alanMi = (f) => kipte("tahmin", () => (K.K[f].d || [0]).some((d) => urunler().some((u) => varMi(H, f, d, u))));
    // paketlemede düşen ya da kaynağın vermediği katman: nedeni katalogdan
    const YOKSIRA = ["ifs", "gfs", "aifs", "iklim"], yokNeden = (p) => { const A = K.K[p.f].alan(p.d || 0).map((a) => cozAlan(a).alan), U = p.urun ? [p.urun] : p.h ? ["geh", "ech", "iklimh"] : YOKSIRA; return U.map((u) => K.dusen(H.kat, u, A, "")).find(Boolean) || "Bu sabah kaynaktan gelmedi"; };
    // listede kapalı duran ürünün nedeni: paketten düştüyse katalogdaki söz, değilse o modelde böyle bir harita yoktur
    const urunNeden = (u) => { const A = K.K[S.f].alan(dd()).map(cozAlan), a = A.filter((x) => !x.iklim).map((x) => x.alan); return K.dusen(H.kat, u, a, "") || (A.some((x) => x.iklim) && a.every((x) => src.ek(H.kat, u, x)) && K.dusen(H.kat, iklimi(H), A.filter((x) => x.iklim).map((x) => x.alan), "")) || "Bu haritayı yayımlamıyor"; };
    function pencere(tur) {
      const kap = (ad, ic) => `<div class="hm-pb"><h3>${ad}</h3><button data-kapat>Kapat</button></div>${ic}`, k = K.K[S.f]; let ic = "";
      if (tur === "katman") {
        const var46 = (p) => p.urun !== "ec46" || !!H.kat.urun.ec46, G = [...new Set(K.HAZIR.filter(var46).map((p) => p.g))], dug = (p, v) => `<button data-hz="${K.HAZIR.indexOf(p)}"${v ? "" : " disabled"} aria-pressed="${p.f === S.f && (p.d || 0) === (dd() || 0) && !!p.fark === S.fark && !!p.h === (H.kip === "haftalik")}">${p.ad}</button>`, V = K.HAZIR.filter((p) => var46(p) && hazirMi(p)), Y = K.HAZIR.filter((p) => var46(p) && !V.includes(p)), cip = ["t", "ta", "z", "za", "ruz", "r", "vo", "tas", "t2", "t2a", "tcw", "yas"].filter((f) => alanMi(f));
        ic = kap("Harita seç", `${G.map((g) => { const L = V.filter((p) => p.g === g); return L.length ? `<h4>${g}</h4><div class="hm-lis">${L.map((p) => dug(p, true)).join("")}</div>` : ""; }).join("")}${Y.length ? `<details class="hm-yk"><summary>Bu sabah olmayan haritalar <span class="num">${Y.length}</span></summary>${[...new Set(Y.map(yokNeden))].map((n) => `<p>${esc(n)}.</p><div class="hm-lis">${Y.filter((p) => yokNeden(p) === n).map((p) => dug(p, false)).join("")}</div>`).join("")}</details>` : ""}${cip.length ? `<h4>Başka değişken</h4><div class="hm-cip">${cip.map((f) => `<button data-f="${f}" aria-pressed="${S.f === f}">${K.K[f].ad}</button>`).join("")}</div>` : ""}
<h4>Üst üste bindir</h4><p>En çok üç çizgi türü birlikte okunur.</p><div class="hm-sec">${Object.entries(K.UST).map(([u, U]) => { const v = !U.alan || U.alan(U.duzey ? ustD(u) : 0).every((a) => src.ek(H.kat, S.urun, a)), ek2 = u === "onceki" ? !!src.ek(H.kat, S.urun, "t850") : u === "merkez" ? true : u === "iz" ? !!(H.olgu && H.olgu.iz && H.olgu.iz[S.urun]) && H.kip === "tahmin" : v; return `<label${ek2 ? "" : ' class="yok"'}><input type="checkbox" data-u="${u}"${S.ust.includes(u) ? " checked" : ""}${ek2 ? "" : " disabled"}>${U.ad}${ek2 ? "" : "<small>bu üründe yok</small>"}</label>`; }).join("")}</div>
<h4>Çizgi ve rüzgârın düzeyi</h4><div class="hm-cip"><button data-ud="" aria-pressed="${S.ud === null}">Haritayla aynı</button>${[850, 700, 500, 300, 250].map((d) => `<button data-ud="${d}" aria-pressed="${S.ud === d}">${d} hPa</button>`).join("")}</div>`);
      } else if (tur === "urun") ic = kap("Model", `<div class="hm-lis">${urunler().map((u) => { const q = H.kat.urun[u], v = varMi(H, S.f, dd(), u) || !!hafta46(u); return `<button data-ur="${u}" aria-pressed="${u === S.urun}"${v ? "" : " disabled"}>${esc(q.ad)}<small>${v ? `${anKisa(q.kosu)} koşusu${q.uye ? `, ${q.uye} üye` : ""}` : esc(urunNeden(u))}</small></button>`; }).join("")}</div>`);
      else if (tur === "duzey") ic = kap("Düzey", `<p>Sayı küçüldükçe yükseğe çıkılır.</p><div class="hm-cip buyuk">${(k.d || []).map((d) => `<button data-dz="${d}" aria-pressed="${d === S.d}"${varMi(H, S.f, d, S.urun) || urunler().some((u) => varMi(H, S.f, d, u)) ? "" : " disabled"}>${S.f === "yas" && d === 2 ? "2 metre" : `${d} hPa`}</button>`).join("")}</div>`);
      else if (tur === "kars") ic = kap(H.kip === "senaryo" ? "İki senaryoyu karşılaştır" : H.kip === "yz" || H.kip === "takip" ? "İki haritayı karşılaştır" : "İki modeli karşılaştır", `<p>Aynı geçerlilik anı yan yana gelir. Haritadaki dikey çizgiyi kaydır.</p><div class="hm-lis"><button data-ik="" aria-pressed="${!S.iki}">Kapalı</button>${urunler().filter((u) => u !== S.urun).map((u) => { const q = H.kat.urun[u], v = varMi(H, S.f, dd(), u) && (H.kip !== "yz" || HMZ.varMi(H.yz, S.yz, H.kat, S.yz.f, u)); return `<button data-ik="${u}" aria-pressed="${u === S.iki}"${v ? "" : " disabled"}>${esc(H.kip === "yz" ? HMZ.urunAdi(H.yz, S.yz, u) : H.kip === "takip" ? kisa(u) : q.ad)}<small>${!v ? esc(H.kip === "yz" || H.kip === "takip" || H.kip === "senaryo" ? K.dusen(H.kat, u, null, "Bu alanın haritası yok") : urunNeden(u)) : u === "yj" && HMZ.motoru(H.yz, S.yz, S.saat) !== "acik" ? "bu haritada temel tahminle aynı" : u === "yj" ? "geçmişte sınanan yeni hesap" : u === "yzg" ? "sonradan ölçülen hava, tahmin değil" : u === "yzb" ? `${Number.isFinite(q.uye) ? `${q.uye} geçmiş gün` : "geçmiş günler"}, tahmin değil` : q.kosu ? anKisa(q.kosu) + " koşusu" : Number.isFinite(q.uye) ? `${q.uye} üye` : ""}</small></button>`; }).join("")}</div>${H.kip === "haftalik" && H.kat.urun.ec46 ? `<p>ECMWF 46 günün sapmaları modelin kendi iklimine, öbür haritalarınki ERA5 normaline göredir; haftaları da ayrı günlerde başlar. Bu yüzden aralarında fark haritası verilmez.</p>` : ""}${S.iki && !uyumlu(S.urun, S.iki) ? "<h4>Gösterim</h4><p>Yalnız yan yana: iki haritanın normali farklı, farkları alınamaz.</p>" : S.iki ? `<h4>Gösterim</h4><div class="hm-cip"><button data-fk="0" aria-pressed="${!S.fark}">Yan yana</button><button data-fk="1" aria-pressed="${S.fark}">Fark haritası</button></div>` : ""}`);
      dlg.innerHTML = ic; if (!dlg.open) dlg.showModal(); dlg.dataset.tur = tur;
    }
    function bilgi() {
      const k = K.K[S.f], L2 = k.alan(dd()).map(cozAlan).map(({ iklim, alan }) => [iklim ? iklimi(H) : S.urun, alan]), der = (e, iz) => { const d = (e[iz] || {}).d ?? (H.kat.izgara[iz] || {}).d; return d ? `${K.sayi(d, d % 1 ? (d % 0.5 ? 2 : 1) : 0)}°` : ""; };
      const kay = [...new Set(L2.map(([u, a]) => { const e = src.ek(H.kat, u, a) || {}, yk = src.ykod(e), iz = src.kod(e), G = [iz && der(e, iz) ? `${der(e, iz)} aralıklı noktalar` : "", yk && der(e, yk) ? `Türkiye çevresinde ${der(e, yk)}` : ""].filter(Boolean).join(", "); return `<li>${esc(urunAd(u))}, ${esc(K.alanAdi(a))}${G ? `: ${G}` : ""}. ${e.kaynak && e.kaynak !== "ham" ? esc(K.buyuk(K.sade(e.kaynak))) : "Modelin yayımladığı alan"}.</li>`; }))];
      // bu ürünün gelmeyen alanları nedenine göre; açık haritanın eksik saatleri ayrıca
      const E = (H.kat.eksik || []).filter((x) => x.urun === S.urun && x.neden), YN = new Map(); for (const x of E) if (!H.kat.alan[`${x.urun}/${x.alan}`]) YN.set(x.neden, [...(YN.get(x.neden) || new Set()), K.alanAdi(x.alan)]);
      const eks = [...YN].map(([n, A]) => `${K.buyuk(n)}: ${[...new Set(A)].join(", ")}`), kis = [...new Set(E.filter((x) => x.saat && L2.some(([, a]) => a === x.alan)).map((x) => x.neden))].slice(0, 6), q0 = H.kat.urun[S.urun] || {};
      $(".hm-bil.son div").innerHTML = `${S.not ? `<p>${esc(S.not)}</p>` : ""}<ul>${kay.join("")}</ul>${[q0.not, q0.referans && `Normali: ${q0.referans}`, k.not, ...kis.map((x) => `${K.buyuk(x)}.`)].filter(Boolean).map((x) => `<p>${esc(x)}</p>`).join("")}<p>İzdüşüm Lambert konformal koniktir; bütün katmanlar aynı koordinatlardadır. Izgara noktaları arasındaki renk doğrusal ara değerdir, yeni ayrıntı değildir. İzobarlar çizilmeden önce komşu düğümlerle hafifçe yumuşatılır, çünkü dağlık yerde deniz seviyesine indirgeme küçük titreşimler bırakır; dokununca okunan basınç ve merkez değerleri ham alandandır. Yüksek arazide 1000, 925 ve 850 hPa yerin altında kalabilir; oradaki değer modelin uzatmasıdır.</p>${k.ref ? `<p>Normal: ERA5'in ${esc(donem())} ortalaması, aynı takvim günü. 500 hPa yüksekliği, 850 hPa sıcaklığı ve yer basıncında dönem yapay zekâ haritalarıyla aynıdır (1991–2020); öbür alanlarda 1990–2019 kullanılır. Modelin kendi kayması düzeltilmedi${H.kip === "haftalik" ? "; GEFS uzak haftalarda Balkanlar'da yaklaşık 1 °C fazla soğuktur" : ""}.</p>` : ""}${eks.length ? `<p>${esc(kisa(S.urun))} için bu sabah olmayan alanlar:</p><ul>${eks.map((x) => `<li>${esc(x)}.</li>`).join("")}</ul>` : ""}`;
    }

    // --- olaylar ---
    el.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b || b.disabled) { if (e.target === dlg) dlg.close(); return; } const v = b.dataset, U = { ...v };
      if ("kapat" in v) return dlg.close(); if ("kapa" in v) { S.nokta = null; nokta(); ciz(); return; }
      if (v.ac) return pencere(v.ac); if (v.gor) { gorunum(v.gor); return yenile(); }
      if (v.y) { const g = { ...H.G }; yakinlas(H.w / 2, H.h / 2, v.y === "+" ? 1.6 : 1 / 1.6, H.w / 2, H.h / 2); S.gor = ""; return yenile(); }
      if ("tam" in v) return tamEkran(); if ("oyn" in v) return oynat(!H.oynuyor);
      if (v.tur) { oynat(false); if (v.tur === "yz") return H.kip === "yz" ? undefined : yzAc({}); if (H.kip !== "yz" && H.kip !== "senaryo" && H.kip !== "takip") return; return hazir(K.HAZIR[0]).then(senaryoCubugu); }
      if (v.zb) { oynat(false); return yzAc({ b: v.zb }); } if ("zs" in v) { if (!v.zs || v.zs === "yeni") S.motor = v.zs ? "yj" : "yz"; return yzAc({ s: v.zs || null, saat: S.saat }); } if (v.zu) return yzAc({ uye: v.zu === "1", saat: S.saat }); if (v.zf) { const u = S.yz.uye; return yzAc({ f: v.zf, ...(u ? { uye: u } : {}), saat: S.saat }); };
      if (v.ye) { oynat(false); if (v.ye === "geri") return sec.geri(); return takipAc({ aday: { kimlik: v.v }, donem: { donem: v.v }, urun: { urun: v.v }, yon: { bolge: v.v }, alan: { f: v.v }, hepsi: { hepsi: true } }[v.ye]); }
      if ("tara" in v) { S.tara = !S.tara; ciz(); lejant(); return; } if (v.j7) return j7Git(v.j7, v.v);
      if (v.kip) { if (v.kip === H.kip) return; oynat(false); if (v.kip === "takip") return takipAc({}); if (v.kip === "senaryo") return senaryoAc({}); return hazir(K.HAZIR[v.kip === "haftalik" ? K.HAZIR.findIndex((p) => p.h) : 0]).then(senaryoCubugu); }
      if (v.hz) { dlg.close(); oynat(false); hazir(K.HAZIR[+v.hz]); return; }
      if (v.f) { dlg.close(); S.f = v.f; const k = K.K[v.f]; if (H.kip === "senaryo") { H.kip = "tahmin"; S.kat = S.sis = null; $(".hm-sen").hidden = true; } if (k.d && !k.d.includes(S.d)) S.d = k.d.includes(850) ? 850 : k.d[0]; S.fark = false; uydur(); return yenile(); }
      if (v.ur) { dlg.close(); const p = hafta46(v.ur); if (p) return hazir({ ...p, urun: v.ur }); uydur(v.ur); return yenile(); }
      if (v.dz) { dlg.close(); S.d = +v.dz; uydur(); return yenile(); }
      if ("ik" in v) { S.iki = v.ik || null; if (!S.iki || !uyumlu(S.urun, S.iki)) S.fark = false; pencere("kars"); return yenile(); }
      if ("fk" in v) { S.fark = v.fk === "1"; dlg.close(); return yenile(); }
      if ("ud" in v) { S.ud = v.ud ? +v.ud : null; pencere("katman"); return yenile(); }
      if (v.sis) return senaryoAc({ kimlik: v.sis }); if (v.sen) return senaryoAc({ kimlik: S.sis.kimlik, tur: v.sen, f: S.kat === "senaryo" ? S.f : undefined }); if (v.skat) return senaryoAc({ kimlik: S.sis.kimlik, tur: S.sis.tur, kat: v.skat === "uye" ? "senaryo" : v.skat, uye: v.skat === "uye", f: (v.skat === "senaryo" || v.skat === "uye") && S.kat === "senaryo" ? S.f : undefined }); if (v.sf) return senaryoAc({ kimlik: S.sis.kimlik, tur: S.sis.tur, kat: S.kat, uye: S.sis.uye, f: v.sf });
      return U;
    });
    dlg.addEventListener("change", (e) => { const u = e.target.dataset.u; if (!u) return; const CZ = ["izobar", "zc", "tc", "kalc", "jet"]; if (e.target.checked) { if (CZ.includes(u) && S.ust.filter((x) => CZ.includes(x)).length >= 3) { e.target.checked = false; return; } S.ust.push(u); } else S.ust = S.ust.filter((x) => x !== u); yenile(); });

    // parmak: tek parmak kaydırır, iki parmak yakınlaştırır, kısa dokunuş değer okur
    const P = new Map(); let bas = null, kare = 0, cek = 0; const yer = (e) => { const r = sahne.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    function yakinlas(px, py, k, qx, qy) { const g = H.G, [X, Y] = C.duzleme(g, H.w, H.h, px, py), enaz = 0.62 * acilis(H.w, H.h).s; g.s = Math.max(enaz, Math.min(2.4, g.s * k)); for (let i = 0; i < 3; i++) { g.a = aci(g, H.w, H.h); const c = Math.cos(g.a), s = Math.sin(g.a), a = (qx - H.w / 2) / g.s, b = (qy - H.h / 2) / g.s; g.x = X - (c * a + s * b); g.y = Y - (-s * a + c * b); } kistir(g, enaz); }
    const hizliCiz = () => { if (!kare) kare = requestAnimationFrame(() => { kare = 0; ciz(true); }); };
    const bitir = () => { clearTimeout(cek); cek = setTimeout(() => { cancelAnimationFrame(kare); kare = 0; if (cizim && cizim.yakin !== yakinMi()) hazirla().then((o) => { if (o) { lejant(); if (S.nokta) nokta(); } }); else ciz(); $$("[data-gor]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.gor === S.gor)); }, 60); };
    sahne.addEventListener("pointerdown", (e) => { if (e.target.closest(".hm-dug,.hm-oku")) return; const p = yer(e); if (S.iki && !S.fark && !P.size && Math.abs(p[0] - H.w * S.perde) < 22) { bas = { perde: true, id: e.pointerId }; sahne.setPointerCapture(e.pointerId); return; } try { sahne.setPointerCapture(e.pointerId); } catch { /* yapay olay */ } P.set(e.pointerId, p); if (P.size === 1) bas = { p, t: performance.now(), oyn: false }; else if (bas) bas.oyn = true; });
    sahne.addEventListener("pointermove", (e) => {
      const p = yer(e); if (bas && bas.perde) { S.perde = Math.max(0.04, Math.min(0.96, p[0] / H.w)); $(".hm-perde").style.setProperty("--x", `${100 * S.perde}%`); hizliCiz(); return; }
      if (!P.has(e.pointerId)) return; const o = P.get(e.pointerId); if (bas && !bas.oyn && Math.hypot(p[0] - bas.p[0], p[1] - bas.p[1]) < 7 && P.size === 1) return; if (bas) bas.oyn = true;
      if (P.size === 1) { yakinlas(o[0], o[1], 1, p[0], p[1]); P.set(e.pointerId, p); } else { const [id2] = [...P.keys()].filter((k) => k !== e.pointerId), q = P.get(id2), d0 = Math.hypot(o[0] - q[0], o[1] - q[1]), d1 = Math.hypot(p[0] - q[0], p[1] - q[1]); yakinlas((o[0] + q[0]) / 2, (o[1] + q[1]) / 2, d1 / Math.max(20, d0), (p[0] + q[0]) / 2, (p[1] + q[1]) / 2); P.set(e.pointerId, p); }
      S.gor = ""; hizliCiz();
    });
    const birak = (e) => { if (bas && bas.perde) { bas = null; bitir(); return; } if (!P.delete(e.pointerId)) return; if (e.type === "pointerup" && bas && !bas.oyn && !P.size && performance.now() - bas.t < 700) { S.nokta = C.geri(...C.duzleme(H.G, H.w, H.h, ...yer(e))); nokta(); ciz(); } else if (!P.size) bitir(); if (!P.size) bas = null; };
    sahne.addEventListener("pointerup", birak); sahne.addEventListener("pointercancel", birak);
    sahne.addEventListener("wheel", (e) => { e.preventDefault(); const p = yer(e); yakinlas(...p, Math.exp(-e.deltaY * 0.0016), ...p); S.gor = ""; hizliCiz(); bitir(); }, { passive: false });
    sahne.addEventListener("keydown", (e) => { const y = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] }[e.key]; if (y) { yakinlas(H.w / 2, H.h / 2, 1, H.w / 2 + y[0], H.h / 2 + y[1]); } else if (e.key === "+" || e.key === "=") yakinlas(H.w / 2, H.h / 2, 1.4, H.w / 2, H.h / 2); else if (e.key === "-") yakinlas(H.w / 2, H.h / 2, 1 / 1.4, H.w / 2, H.h / 2); else return; e.preventDefault(); S.gor = ""; hizliCiz(); bitir(); });
    // zaman çizelgesi: parmak nerede ise en yakın gerçek kare
    const ser = $(".hm-ser"); let sur = false, surS = null, suruyor = false; const zamanda = (e) => { const r = $(".hm-cet").getBoundingClientRect(); return enYakin(L[0] + ((e.clientX - r.left) / r.width) * (L.at(-1) - L[0])); };
    const surdur = async () => { if (suruyor) return; suruyor = true; while (surS !== null && surS !== S.saat) await saate(surS, true); suruyor = false; if (!sur) { kartYaz(); yorumla(); } };
    ser.addEventListener("pointerdown", (e) => { sur = true; try { ser.setPointerCapture(e.pointerId); } catch { /* yapay olay */ } oynat(false); surS = zamanda(e); surdur(); onYukle(L.indexOf(surS), 3); });
    ser.addEventListener("pointermove", (e) => { if (!sur) return; const s = zamanda(e); if (s !== surS) { surS = s; surdur(); onYukle(L.indexOf(s), 2); } });
    for (const t of ["pointerup", "pointercancel"]) ser.addEventListener(t, () => { if (sur) { sur = false; if (!suruyor) { kartYaz(); yorumla(); } } });
    ser.addEventListener("keydown", (e) => { const i = L.indexOf(S.saat), j = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: L.length - 1, PageDown: i + 4, PageUp: i - 4 }[e.key]; if (j === undefined) return; e.preventDefault(); oynat(false); saate(L[Math.max(0, Math.min(L.length - 1, j))]); });
    // tam ekran: sayfa içinde bütün ekranı kaplar; tarayıcı izin verirse gerçek tam ekran da açılır
    let kaydirma = 0; function tamEkran(ac = !el.classList.contains("tam")) { if (ac === el.classList.contains("tam")) return; if (ac) kaydirma = scrollY; el.classList.toggle("tam", ac); document.documentElement.classList.toggle("hm-kilit", ac); $("[data-tam]").setAttribute("aria-pressed", ac); $("[data-tam]").setAttribute("aria-label", ac ? "Tam ekrandan çık" : "Tam ekran"); try { if (ac) el.requestFullscreen && el.requestFullscreen().catch(() => {}); else if (document.fullscreenElement) document.exitFullscreen().then(() => requestAnimationFrame(() => scrollTo(0, kaydirma))).catch(() => {}); } catch { /* sayfa içi tam ekran yeter */ } if (!ac) scrollTo(0, kaydirma); }
    document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement && el.classList.contains("tam")) tamEkran(false); }); addEventListener("keydown", (e) => { if (e.key === "Escape" && el.classList.contains("tam") && !dlg.open) tamEkran(false); }); addEventListener("hashchange", () => tamEkran(false)); document.addEventListener("visibilitychange", () => { if (document.hidden) oynat(false); });
    new ResizeObserver(() => { const r = sahne.getBoundingClientRect(), w = Math.round(r.width), h = Math.round(r.height); if (!w || !h || (w === H.w && h === H.h)) return; const o = H.G && H.w ? { ...H.G } : null, ow = H.w; H.w = w; H.h = h; if (S.gor || !o) gorunum(S.gor || "atlantik"); else H.G = o; boy = null; if (cizim) { ciz(); zamanYaz(); } else if (H.kat) yenile(); if (ow === 0 && H.kat) yazilar(); }).observe(sahne);

    async function gunAc(gun) {
      const once = H.kip === "yz" && S.yz ? { ...S.yz } : null;
      oynat(false); H.sira++; const [kat, olgu, sen, yz, yj] = await Promise.all([src.katalog(gun), src.json(`${gun}/olgu.json`).catch(() => null), src.json(`${gun}/senaryo.json`).catch(() => null), src.json(`${gun}/yz.json`).catch(() => null), src.json(`${gun}/yj.json`).catch(() => null)]);
      if (kat.sema !== 1) throw new Error("şema"); mutlak(kat); const D = typeof EKRAN35 !== "undefined" ? EKRAN35.sozlu : (x) => x; for (const [u, q] of Object.entries(kat.urun)) kat.urun[u] = D(q); Object.assign(H, { gun, kat, olgu, sen: sen && sen.sema === 1 && sen.sistem.length ? sen : null, yz: HMZ.gecerli(yz) ? D(yz) : null, yj: HMJ.gecerli(yj) ? D(yj) : null, ye: null, kip: "tahmin" }); cizim = null;
      // erken takip belgesi yalnız katalogda ye-* ürünü varsa istenir
      if (Object.keys(kat.urun).some((u) => u.startsWith("ye-"))) { const ye = await src.json(`${gun}/ye.json`).catch(() => null); if (typeof HMT !== "undefined" && HMT.varMi(ye, kat)) H.ye = D(ye); }
      // iki tahmin aynı ekranda: hm_yz.js adları ve düğmeleri buna göre yazar. Kayan haftanın günleri sabit bir dönemle aynıysa geliştirilen tahminin karesi o dönemden okunur (paket yalnız orada yenidir, temel tahminin iki karesi aynıdır)
      if (H.yz && H.yj && Object.keys(kat.alan).some((k) => k.startsWith("yj/"))) { H.yz.yj = H.yj; kat.es = {}; for (const w of H.yz.kayan || []) { const b = HMZ.esBant(H.yz, w); if (b && b.saat.length === 1 && b.saat[0] !== w.saat) kat.es[w.saat] = b.saat[0]; } } Object.assign(S, { urun: urunler()[0], f: "t", d: 850, ust: ["izobar", "merkez"], saat: 0, iki: null, fark: false, kat: null, sis: null, nokta: null, ud: null, tercih: null, not: "", yz: null, ye: null }); $(".hm-sen").hidden = $(".hm-yz").hidden = $(".hm-7j").hidden = true; el.classList.remove("ozel"); if (once && H.yz && H.w) await yzAc({ b: HMZ.saatler(H.yz, once).length ? once.b : HMZ.acilis(H.yz), f: once.f }); else if (H.w) await yenile(); return true;
    }
    const senMi = (s, tur) => tur == null || s.senaryo.some((n) => n.tur === tur && urunDolu(n.urun));
    const kartSistemi = (kart) => (!H.sen ? null : kart === undefined ? H.sen.sistem[0] : H.sen.sistem.find((x) => x.karttaki === kart) || null);
    // çözümleme kartından geliş: {urun, alan, saat} harita paketinin kendi adresi | {tur: "yz", b, s} | {tur: "model", ad} | {tur: "sistem"|"ayrisma"|"degisim", kart, senaryo, varis} | {tur: "ye", kimlik, kosu} | {tur: "ye", donem, bolge}. İstenen harita yoksa eldeki en yakını açılır ve false döner
    async function git(q = {}) {
      if (q.tur === "ye") return !!(H.ye && (await takipAc(q)));
      if (q.tur === "model") { const p = K.HAZIR.find((x) => x.ad === q.ad), v = !q.ad || !!p && hazirMi(p); if (q.ad || H.kip === "yz" || H.kip === "senaryo" || H.kip === "takip") { await hazir(v && p ? p : K.HAZIR.find(hazirMi) || K.HAZIR[0]); senaryoCubugu(); } return v; }
      if ((!q.tur || q.tur === "yz") && q.urun && q.alan) { const a = H.yz && HMZ.adres(H.yz, q); if (!a || !src.ek(H.kat, q.urun, q.alan)) return false; q = { tur: "yz", ...a }; }
      if (q.tur === "yz") { if (!H.yz) return false; if (q.b && !("s" in q)) S.yz = S.yz && { f: S.yz.f }; S.iki = null; S.fark = false; await yzAc(q); return true; }
      const s = kartSistemi(q.kart), kat = ["ayrisma", "degisim"].includes(q.tur) ? q.tur : "senaryo"; if (!s) return false;
      const acik = kat === "senaryo" ? senMi(s, q.senaryo) : katDolu(s, kat); await senaryoAc({ kimlik: s.kimlik, tur: q.senaryo, kat: acik ? kat : "senaryo", varis: q.varis, bas: true }); return acik;
    }
    HMJ.grafik(el, () => H.yj);
    try { await gunAc(sec.gun && gunler.includes(sec.gun) ? sec.gun : gunler[0]); } catch (e) { el.hidden = true; el.innerHTML = ""; delete el.dataset.hm; console.warn("harita açılamadı:", e); return null; }
    return (el.hm = { gunler, gunAc, git, hazirlar: () => K.HAZIR.filter(hazirMi).map((p) => p.ad), katVar: (kart, k, tur) => { const s = kartSistemi(kart); return !!s && (k === "senaryo" ? senMi(s, tur) : katDolu(s, k)); }, hazir: (ad) => hazir(K.HAZIR.find((p) => p.ad === ad)), durum: () => ({ ...S, kip: H.kip, gun: H.gun, L: [...L], G: { ...H.G }, w: H.w, h: H.h }), ayarla: (o) => { Object.assign(S, o); uydur(); return yenile(); }, deger: (lo, la) => degerAl(cizim && (cizim.F || cizim.A.g), lo, la), bayt, H });
  }
  return { kur, katman, saatler, kaynakKur, GORUNUM, acilis, sigdir, egim };
})();
