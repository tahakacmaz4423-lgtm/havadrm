// Haftalık hava haritası. Her harita tek soruya cevap verir: kar soğuğu nerede, nerede normalden soğuk, 500 hPa yüksekliği, basınç nerede yüksek.
// Zemin iki temada da koyudur. İzdüşüm ve çizgi hesabı harita motorunun çekirdeğindedir (HMC), kıyı ve sınırlar HM_ZEMIN'den gelir.
const ANOMALI = (() => {
  const RAD = Math.PI / 180, K = 3, NX = 144, INCE = 5;
  // görünüm: genişlik, yükseklik, [boylam, enlem] → [x, y] ve tersi (görünmüyorsa null). M: düzlemdeki km → ekran
  const MY = (la) => (1.25 / RAD) * Math.log(Math.tan(Math.PI / 4 + 0.4 * la * RAD)), SOL = -170, UST = MY(80);
  const konik = (lo0, la0, s, h) => { // Lambert konformal konik; ortadaki boylamda kuzey yukarıdadır
    const [x, y] = HMC.ileri(lo0, la0), g = { x, y, s, a: -HMC.donus(lo0) }, M = HMC.ekrana(g, 360, h);
    return { w: 360, h, g, M, ileri: (lo, la) => HMC.uygula(M, ...HMC.ileri(lo, la)), geri: (px, py) => HMC.geri(...HMC.duzleme(g, 360, h, px, py)) };
  };
  const G = {
    yakin: konik(27, 46.5, 0.079, 340), avrupa: konik(4, 50, 0.0405, 330), takip: konik(36, 60.5, 0.046, 283),
    dunya: { w: 360, h: Math.round(UST - MY(-28)), ileri: (lo, la) => (la < -29 ? null : [(((lo - SOL) % 360) + 360) % 360, UST - MY(la)]), // Miller
      geri: (x, y) => [x + SOL, (2.5 * Math.atan(Math.exp((0.8 * (UST - y) * RAD))) - 0.625 * Math.PI) / RAD] },
  };
  // --- renk ---
  const hex = (c) => [1, 3, 5].map((j) => parseInt(c.slice(j, j + 2), 16)), css = (c) => `rgb(${c.join()})`;
  const rampa = (D, v) => { let i = 0; while (i < D.length - 2 && v > D[i + 1][0]) i++; const [a, p] = D[i], [b, q] = D[i + 1], t = Math.max(0, Math.min(1, (v - a) / (b - a))), Q = hex(q); return hex(p).map((x, k) => Math.round(x + (Q[k] - x) * t)); };
  const orta = (e, D) => [e[0] - (e[1] - e[0]) / 2, ...e.slice(1).map((v, i) => (v + e[i]) / 2), e.at(-1) + (e.at(-1) - e.at(-2)) / 2].map((v) => rampa(D, v));
  const iki = (P, D) => { const n = P.length, r = P.map((_, i) => (i + 1) / n); return { e: [...P.map((x) => -x).reverse(), ...P], r: [...r.map((v) => rampa(D, -v)).reverse(), rampa(D, 0), ...r.map((v) => rampa(D, v))] }; };
  const seri = (a, b, d) => Array.from({ length: Math.round((b - a) / d) + 1 }, (_, k) => a + k * d);
  // g850: en soğuk günlük ortalama, 2 °C aralık. −8 °C üst seviye takip eşiği, kalın çizgi
  const BOLGE = ((e) => ({ e, r: orta(e, [[-36, "#a94fe0"], [-28, "#6a2fd0"], [-22, "#3338cf"], [-16, "#1f5fe6"], [-10, "#1f97f2"], [-5, "#2fc7ee"], [-1, "#6fe3d6"], [1, "#37b96f"], [5, "#86cf45"], [9, "#e2df3f"], [13, "#fbb52f"], [18, "#f57a20"]]) }))(seri(-30, 14, 2));
  // t850: normalden fark. Kırmızı–mavi yalnız sıcaklıktadır; 500 hPa farkı mor–sarıdır
  const FARK = iki([1, 2, 3, 4, 5, 6, 8, 10], [[-1, "#d9f1ff"], [-0.8, "#7fd0ff"], [-0.55, "#2f8ef0"], [-0.3, "#2a5fc4"], [-0.12, "#26406f"], [0, "#242a35"], [0.12, "#5e3330"], [0.3, "#a83c2c"], [0.55, "#ee5a2c"], [0.8, "#ffa63d"], [1, "#ffe39a"]]);
  const ZRENK = iki([20, 40, 60, 80, 100, 120, 160, 200], [[-1, "#eadcff"], [-0.75, "#b892ff"], [-0.45, "#7b4fe0"], [-0.2, "#4a3591"], [-0.12, "#362d62"], [0, "#242a35"], [0.12, "#4a3d22"], [0.2, "#6d5520"], [0.45, "#b88318"], [0.75, "#f3c02f"], [1, "#fff0b0"]]);
  // uzak hafta: tek renkli sıklık ölçeği. Basınç, yükseklik ya da sıcaklık değeri değildir
  const PAY = [[0, "#232a33"], [0.12, "#1d4648"], [0.35, "#1c7a72"], [0.6, "#29ab90"], [0.82, "#6ad9b0"], [1, "#c4f7dc"]];
  const PAYRENK = ((e) => ({ e, r: [0, ...e].map((_, i, L) => rampa(PAY, i / (L.length - 1))) }))([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]);
  const KATRENK = { e: [1.3, 1.6, 2, 2.5, 3], r: [0, 0.3, 0.45, 0.62, 0.8, 1].map((v) => rampa(PAY, v)) };
  const BASINC = { ara: 5, deniz: "#121822", kara: "#262e3b", e: [], r: [] };
  const CIZGI = { ink: "#ffffff", kasa: "#0b0f16", yuksek: "#86c2ff", alcak: "#ff8f7c", yok: [27, 32, 41], tara: [66, 75, 90] };
  const SEHIR = [["Moskova", 55.8, 37.6], ["Kyiv", 50.4, 30.5], ["Berlin", 52.5, 13.4], ["Roma", 41.9, 12.5], ["Londra", 51.5, 0], ["Helsinki", 60.2, 25], ["Paris", 48.9, 2.3], ["Kahire", 30, 31.2], ["Oslo", 60, 10.7], ["Volgograd", 48.7, 44.5], ["Madrid", 40.4, -3.7], ["Reykjavik", 64.1, -21.9]];
  const YAKINDA = [["Ankara", 39.9, 32.9], ["Atina", 38, 23.7], ["Bükreş", 44.4, 26.1], ["Viyana", 48.2, 16.4], ["Tiflis", 41.7, 44.8]];
  const AD = { g850: ["850 hPa, haftanın en soğuk günü", "°C"], t850: ["850 hPa sıcaklığının normalden farkı", "°C"], z500: ["500 hPa yüksekliği ve normalden farkı", "m"], msl: ["Yer basıncı", "hPa"] };
  const UZAK = { g850: "−8 °C sıklığı", t850: "Soğuk ve ılık sıklığı", z500: "500 hPa sıklığı", msl: "Basınç sıklığı" };
  const YON = { t850: ["soğuk sık", "ılık sık"], z500: ["düşük sık", "yüksek sık"], msl: ["alçak sık", "yüksek sık"], g850: ["soğuk sık", ""] };

  // --- alanlar: belgedeki düğümler okunur, aradaki değerler düğümlerden geçen üçüncü derece eğriyle bir kez hesaplanır ---
  // Renk, çizgi, dokunarak okuma ve kart aynı ince ızgaradan okur. Dört köşesinden biri eksik olan hücre boştur.
  const coz = (b) => Uint8Array.from(atob(b), (c) => c.charCodeAt(0));
  function incelt(a, n, h) {
    const m = INCE, N = n * m, H = (h - 1) * m + 1, ara = new Float32Array(N * h), v = new Float32Array(N * H);
    const W = Array.from({ length: m }, (_, k) => { const t = k / m; return [(-t + 2 * t * t - t ** 3) / 2, (2 - 5 * t * t + 3 * t ** 3) / 2, (t + 4 * t * t - 3 * t ** 3) / 2, (t ** 3 - t * t) / 2]; });
    const kub = (w, p, q, r, s) => { const P = p === p ? p : 2 * q - r, S = s === s ? s : 2 * r - q; return w[0] * P + w[1] * q + w[2] * r + w[3] * S; };
    for (let j = 0; j < h; j++) for (let i = 0; i < n; i++) {
      const o = j * n, q = a[o + i], r = a[o + ((i + 1) % n)], p = a[o + ((i + n - 1) % n)], s = a[o + ((i + 2) % n)], u = j * N + i * m; ara[u] = q;
      for (let k = 1; k < m; k++) ara[u + k] = kub(W[k], p, q, r, s);
    }
    for (let j = 0; j < h; j++) for (let i = 0; i < N; i++) {
      const o = j * N + i, u = j * m * N + i, q = ara[o]; v[u] = q; if (j === h - 1) continue;
      const r = ara[o + N], p = j ? ara[o - N] : NaN, s = j < h - 2 ? ara[o + 2 * N] : NaN; for (let k = 1; k < m; k++) v[u + k * N] = kub(W[k], p, q, r, s);
    }
    return { v, n: N, h: H };
  }
  // dizi: d derece aralıklı, "top" enleminden güneye, boylamda dünyayı dolanan ızgara
  function grid(raw, n, h, top, step, scale = 1, kind = "s", zero = 0) {
    if (!raw || typeof raw !== "string") return null;
    let x; try { x = coz(raw); } catch { return null; }
    if (x.length !== (kind === "bit" ? Math.ceil((n * h) / 8) : n * h * (kind === "i16" || kind === "p" ? 2 : 1))) return null;
    const view = new DataView(x.buffer), a = new Float32Array(n * h);
    for (let k = 0; k < a.length; k++) {
      if (kind === "bit") { a[k] = (x[k >> 3] >> (7 - (k % 8))) & 1 ? NaN : 0; continue; }
      const v = kind === "i16" ? view.getInt16(k * 2, true) : kind === "p" ? view.getUint16(k * 2, true) : kind === "u" ? x[k] : view.getInt8(k);
      a[k] = (kind === "i16" ? v === -32768 : kind === "p" ? v === 0 : kind === "s" && v === -128) ? NaN : zero + scale * v;
    }
    return { ...incelt(a, n, h), top, d: step / INCE };
  }
  const mix = (l, r, t) => (t < 1e-5 ? l : t > 1 - 1e-5 ? r : l + (r - l) * t);
  function al(F, lo, la) {
    if (!F) return NaN; const y = (F.top - la) / F.d; if (!(y >= 0 && y <= F.h - 1)) return NaN;
    const x = ((((lo % 360) + 360) % 360) / F.d) % F.n, i = Math.floor(x), j = Math.min(F.h - 2, Math.floor(y)), l = j * F.n + i, r = j * F.n + ((i + 1) % F.n), t = x - i, v = F.v;
    return Math.round(mix(mix(v[l], v[r], t), mix(v[l + F.n], v[r + F.n], t), y - j) * 1e4) / 1e4;
  }
  const isle = (F, f) => { const v = new Float32Array(F.v.length); for (let j = 0, k = 0; j < F.h; j++) for (let i = 0; i < F.n; i++, k++) v[k] = f(F.v[k], i * F.d, F.top - j * F.d); return { ...F, v }; };
  function normal(D, i, f) { // eski belge: normal ayrı ve kaba ızgaradadır
    const N = D.normal, k = N?.kod?.[f]; if (!k) return null;
    const parse = (x) => grid(x, 72, 19, 90, 5, k[1], "s", k[0]);
    if (N.hafta?.[f]?.[i]) return parse(N.hafta[f][i]);
    const a = parse(N.ilk?.[f]), b = parse(N.son?.[f]), t = i / Math.max(1, D.weeks.length - 1);
    return a && b ? { ...a, v: a.v.map((x, q) => x * (1 - t) + b.v[q] * t) } : null;
  }
  const erken = (w) => w.erken ?? (w.yorum?.istanbul || "").startsWith("Kar için hüküm");
  const format = (n, k = 0) => (Math.abs(n) < 0.5 * 10 ** -k ? 0 : n).toFixed(k).replace(".", ",").replace("-", "−");
  const plus = (n, k) => (n >= 0.5 * 10 ** -k ? "+" : "") + format(n, k);
  // uzak hafta: bir yanın öne çıkması için olağanın en az 1,3 katı ve karşı yandan %15 fazla olması gerekir
  const yon = (x, y) => (x >= 1.3 && !(x <= y * 1.15) ? -1 : y >= 1.3 && y > x * 1.15 ? 1 : 0);
  const cache = new WeakMap();
  function katman(D, i, tur) {
    const w = D.weeks[i], er = erken(w), T = w.alan || {}, k8 = er && tur === "g850" && !!w.kar8?.d, save = cache.get(w) || cache.set(w, {}).get(w);
    if (save[tur]) return save[tur];
    const alt = tur === "g850" ? "t850" : tur;
    const field = (name, key = "d", u = T[name]?.k ?? D.olcek?.[name], type = "s") => (T[name]?.[key] && Number.isFinite(u) ? grid(T[name][key], NX, name === "tmin" ? 37 : D.grid?.ny || 49, 90, 2.5, u, type) : null);
    const mask = er && alt !== "z500" ? (D.dag ? grid(D.dag, NX, D.grid?.ny || 49, 90, 2.5, 1, "bit") : field("t850", "d", 1)) : null;
    let val = null, sec = null, contour = null, old = false;
    const ekle = (a, b) => { old = true; return isle(a, (v, lo, la) => v + al(b, lo, la)); };
    if (k8) val = grid(w.kar8.d, 144, 25, 80, 2.5, 0.01, "u");
    else if (er) {
      const read = (raw) => grid(raw, 72, 13, 80, 5, 0.02, "u");
      val = read(alt === "t850" ? w.yon?.d : w.eg?.[alt]?.alt); sec = read(w.eg?.[alt]?.ust);
      if (!sec && tur !== "g850") val = null;
    } else if (tur === "msl" || tur === "g850") {
      const f = tur === "msl" ? "msl" : "tmin", isP = f === "msl", key = isP ? "hpa10" : "t10";
      if (T[f]?.[key]) val = field(f, key, 0.1, isP ? "p" : "i16");
      else { const a = field(f), b = normal(D, i, f); if (a && b) val = ekle(a, b); }
    } else {
      val = tur === "z500" && T.z500?.f1 ? field("z500", "f1", 1, "i16") : field(tur);
      if (tur === "z500") { if (T.z500?.z1) contour = field("z500", "z1", 1, "i16"); else { const N = normal(D, i, "z500"); if (N && val) contour = ekle(val, N); } }
    }
    if (er && alt === "t850" && !mask) val = null;                  // eski belgede maske yalnız 850 hPa alanındadır, basınç da onu kullanır
    const kes = (F, dolu) => F && isle(F, (v, lo, la) => (!k8 && (la < 30 || la > 80)) || (mask && !Number.isFinite(al(mask, lo, la))) ? NaN : dolu(v));
    if (er) { val = kes(val, (v) => Math.max(0, k8 ? Math.min(1, v) : v)); sec = kes(sec, (v) => Math.max(0, v)); }
    // Renk, ekranda yazan yuvarlanmış sayıdan seçilir: "+1,0 °C" yazan yer "1 ≤ Δ" renginde olur.
    const say = er ? (k8 ? 1000 : 100) : tur === "msl" || tur === "z500" ? 1 : 10, yu = (x) => Math.round(x * say + 1e-7) / say, yg = tur === "g850" ? NaN : 0;
    const P = k8 ? PAYRENK : er ? KATRENK : { g850: BOLGE, t850: FARK, z500: ZRENK, msl: BASINC }[tur], sol = er || tur === "g850" ? 0 : P.e.length / 2;
    const index = (v, b) => {
      if (!Number.isFinite(v) || (sec && !Number.isFinite(b))) return -1;
      v = yu(v); if (er && !k8) { const q = yon(v, sec ? yu(b) : yg); v = q < 0 ? v : q > 0 ? yu(b) : 0; }
      let n = 0; for (const x of P.e) if (er ? v >= x : tur === "g850" ? v > x : x < 0 ? v > x : v >= x) n++; return n;      // sınır değer: soğukta soğuk sınıfa, farkta büyük sınıfa düşer
    };
    const V = (x, y) => al(val, x, y), B = (x, y) => al(sec, x, y), taraf = (v, b) => (er && !k8 && Number.isFinite(v) ? yon(yu(v), sec ? yu(b) : yg) : 0);
    const describe = (x, y) => {
      const v = yu(V(x, y)), b = yu(B(x, y));
      if (index(v, b) < 0) return "Veri yok";
      if (k8) return "%" + format(100 * v, 1);
      if (er) { if (tur === "g850") return "Soğuk sıklığı " + format(v, 2) + " kat"; const a = { t850: ["Soğuk", "ılık"], z500: ["Düşük", "yüksek"], msl: ["Alçak", "yüksek"] }[tur]; return a[0] + " " + format(v, 2) + " kat · " + a[1] + " " + format(b, 2) + " kat"; }
      return tur === "msl" ? v + " hPa" : tur === "g850" ? format(v, 1) + " °C" : tur === "z500" ? plus(v, 0) + " m" : plus(v, 1) + " °C";
    };
    return (save[tur] = { tur, V, B, F: val, S: sec, index, taraf, say, pal: P, sol, describe, old, er, k8, contour: contour && ((x, y) => al(contour, x, y)), C: contour, ready: !!val });
  }
  const gercek = (D, i, f) => katman(D, i, f).V;

  // --- zemin: kara, kıyı, sınır yolları ve piksel → ızgara yeri bir kez hesaplanır ---
  const yer = new Map(), ust = {}, yollar = {};
  const yolu = (ad, f) => (yollar[ad] = yollar[ad] || f());
  function yay(L, bas, kapali) { // HM_ZEMIN yayı: ilk nokta, sonra farklar; yüzde bir derece
    const p = new Path2D();
    for (const r of L) { let lo = 0, la = 0; for (let i = 0; i < r.length; i += 2) { const d = i && Math.abs(r[i]) > 18000 ? r[i] - 36000 * Math.sign(r[i]) : r[i], n = i ? Math.ceil(Math.abs(d) / 200) || 1 : 1; for (let k = 1; k <= n; k++) p[i ? "lineTo" : "moveTo"](...bas((lo + (d * k) / n) / 100, (la + (r[i + 1] * k) / n) / 100)); lo += r[i]; la += r[i + 1]; } if (kapali) p.closePath(); }     // enlem boyunca giden uzun kenar yaydır; 180° boylamını aşan kenar kısa yandan gider
    return p;
  }
  function dunya(L, kapali) { // MAP_DUNYA, MAP_SINIR: onda bir derece; 180° boylamını aşan halka kesintisiz izlenir ve üç kez çizilir
    const p = new Path2D();
    for (const r of L) for (const kay of [-360, 0, 360]) { let o = r[0] / 10, tur = kay; for (let i = 0; i < r.length; i += 2) { const lo = r[i] / 10; if (lo - o > 180) tur -= 360; else if (o - lo > 180) tur += 360; o = lo; p[i ? "lineTo" : "moveTo"](lo + tur - SOL, UST - MY(r[i + 1] / 10)); } if (kapali) p.closePath(); }
    return p;
  }
  const dogu = (L, kapali) => { const p = new Path2D(); for (const r of L) { for (let i = 0; i < r.length; i += 2) p[i ? "lineTo" : "moveTo"](...HMC.ileri(r[i] / 10, r[i + 1] / 10)); if (kapali) p.closePath(); } return p; };
  const dilim = () => { const p = new Path2D(); [[94.7, 89.9], [94.7, 0], [140, 0], [185, 0], [185, 89.9]].forEach((q, i) => p[i ? "lineTo" : "moveTo"](...HMC.ileri(...q))); p.closePath(); return p; };
  const kutu = () => { const [a, b, c, d] = HM_ZEMIN.yakin.kutu, p = new Path2D(), N = 24, k = []; for (let i = 0; i <= N; i++) k.push([a + ((c - a) * i) / N, b]); for (let i = 0; i <= N; i++) k.push([c - ((c - a) * i) / N, d]); k.forEach((q, i) => p[i ? "lineTo" : "moveTo"](...HMC.ileri(...q))); p.closePath(); return p; };
  // iş(ayrıntı): yakın görünümde Türkiye çevresi ince yaylarla; geniş yayların bittiği 95° D ötesi kaba dünya halkalarıyla çizilir
  function parcala(x, g, is) {
    if (!G[g].M) return is("dunya"); const y = g === "yakin", ic = y ? yolu("kutu", kutu) : yolu("dilim", dilim);
    x.save(); if (y) x.clip(yolu("kutuDis", () => { const p = new Path2D(); p.rect(-2e4, -2e4, 4e4, 4e4); p.addPath(ic); return p; }), "evenodd"); is("genis"); x.restore();
    x.save(); x.clip(ic); is(y ? "yakin" : "dogu"); x.restore();
  }
  const kara = (a) => yolu(a + "kara", () => (a === "dunya" ? dunya(MAP_DUNYA, true) : a === "dogu" ? dogu(MAP_DUNYA, true) : yay(HM_ZEMIN[a].kara, HMC.ileri, true)));
  const cizgi = (a, ad) => yolu(a + ad, () => { const L = ad === "kiyi" ? MAP_DUNYA : MAP_SINIR; return a === "dunya" ? dunya(L) : a === "dogu" ? dogu(L) : yay(HM_ZEMIN[a][ad], HMC.ileri); });
  const kur = (x, g) => { const M = G[g].M; if (M) x.setTransform(...M.map((v) => v * K)); else x.setTransform(K, 0, 0, K, 0, 0); return M ? 1 / G[g].g.s : 1; };
  const tuvali = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; };
  function zemin(x, g) { x.fillStyle = BASINC.deniz; x.setTransform(1, 0, 0, 1, 0, 0); x.fillRect(0, 0, G[g].w * K, G[g].h * K); x.save(); kur(x, g); x.fillStyle = BASINC.kara; parcala(x, g, (a) => x.fill(kara(a), "evenodd")); x.restore(); }
  function altlik(tuval, g) { tuval.width = G[g].w * K; tuval.height = Math.round(G[g].h * K); const x = tuval.getContext("2d"); zemin(x, g); x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(ustu(g, 0), 0, 0); }
  // dolgunun üstüne binen saydam katman: deniz bir ton koyu, sınırlar ince, kıyı belirgin
  function ustu(g, dolu) {
    const ad = g + dolu; if (ust[ad]) return ust[ad]; const { w, h } = G[g], c = tuvali(w * K, h * K), x = c.getContext("2d"), km = kur(x, g), dun = !G[g].M;
    if (dolu) { x.fillStyle = "rgba(6,10,18,.13)"; x.save(); x.setTransform(1, 0, 0, 1, 0, 0); x.fillRect(0, 0, w * K, h * K); x.restore(); x.save(); x.globalCompositeOperation = "destination-out"; x.fillStyle = "#000"; parcala(x, g, (a) => x.fill(kara(a), "evenodd")); x.restore(); }
    x.lineJoin = "round";
    parcala(x, g, (a) => { x.strokeStyle = dolu ? "rgba(8,12,20,.5)" : "rgba(170,186,208,.42)"; x.lineWidth = 0.65 * km; if (!dun) x.stroke(cizgi(a, "sinir")); if (dolu) { x.strokeStyle = "rgba(6,10,18,.55)"; x.lineWidth = (dun ? 1.1 : 1.9) * km; x.stroke(cizgi(a, "kiyi")); } x.strokeStyle = dolu ? "rgba(244,248,255,.86)" : "rgba(198,211,230,.8)"; x.lineWidth = (dun ? 0.5 : 0.75) * km; x.stroke(cizgi(a, "kiyi")); });
    return (ust[ad] = c);
  }
  // her piksel için ince ızgaradaki hücre ve iki ağırlık; ızgaranın dışı −1
  function pikseller(g, F) {
    const ad = [g, F.top, F.d, F.h].join(); if (yer.has(ad)) return yer.get(ad);
    const { w, h, geri } = G[g], W = w * K, H = h * K, Y = G[g].g ? HMC.boyEn(G[g].g, w, h, W, H) : null, ix = new Int32Array(W * H), a = new Float32Array(W * H), b = new Float32Array(W * H);
    for (let y = 0, k = 0; y < H; y++) for (let x = 0; x < W; x++, k++) {
      const [lo, la] = Y ? [Y.lo[k], Y.la[k]] : geri((x + 0.5) / K, (y + 0.5) / K), q = (F.top - la) / F.d; if (!(q >= 0 && q < F.h - 1)) { ix[k] = -1; continue; }
      const p = ((((lo % 360) + 360) % 360) / F.d) % F.n, i = p | 0, j = q | 0; ix[k] = j * F.n + i; a[k] = p - i; b[k] = q - j;
    }
    if (yer.size > 3) yer.delete(yer.keys().next().value);
    const o = { ix, a, b }; yer.set(ad, o); return o;
  }
  function boya(x, L, g) {
    const { w, h } = G[g], W = w * K, H = h * K, im = x.createImageData(W, H), C = new Uint32Array(im.data.buffer), { ix, a, b } = pikseller(g, L.F), u32 = (c, s = 255) => ((s << 24) | (c[2] << 16) | (c[1] << 8) | c[0]) >>> 0;
    const N = L.F.n, v = L.F.v, s = L.S && L.S.v, R = L.pal.r.map((c) => u32(c)), Q = L.pal.r.map((c) => u32(c.map((z) => Math.round(z * 0.62)))), bos = u32(CIZGI.yok), tara = u32(CIZGI.tara), say = L.say;
    const tek = !L.er || L.k8 || !s, lut = new Map(), sinif = (z) => { const q = Math.round(z * say + 1e-7); let c = lut.get(q); if (c === undefined) lut.set(q, (c = L.index(q / say))); return c; };
    const T = tek && R.length ? (() => { let en = Infinity, us = -Infinity; for (const z of v) { if (z < en) en = z; if (z > us) us = z; } const o = Math.floor(en * say) - 1, D = new Uint32Array(Math.max(1, Math.ceil(us * say) - o + 2)); for (let q = 0; q < D.length; q++) D[q] = R[sinif((q + o) / say)] ?? 0; return { o, D }; })() : null;
    for (let y = 0, k = 0; y < H; y++) for (let q = 0; q < W; q++, k++) {
      const i = ix[k]; let z = NaN, e = 0, ob, oa, sg;
      if (i >= 0) { sg = (i + 1) % N ? i + 1 : i + 1 - N; oa = a[k]; ob = b[k]; z = (v[i] * (1 - oa) + v[sg] * oa) * (1 - ob) + (v[i + N] * (1 - oa) + v[sg + N] * oa) * ob; }
      if (z !== z) { C[k] = (q + y) % 15 < 2 ? tara : bos; continue; }
      if (T) { C[k] = T.D[Math.round(z * say + 1e-7) - T.o]; continue; }
      if (!s) continue;                                                      // basınç: zemin görünür, yalnız eksik yerler boyanır
      e = (s[i] * (1 - oa) + s[sg] * oa) * (1 - ob) + (s[i + N] * (1 - oa) + s[sg + N] * oa) * ob;
      const t = L.index(z, e); C[k] = t > 0 && L.taraf(z, e) > 0 && (q - y + 3 * H) % 12 < 4 ? Q[t] : R[t];     // karşı yan (ılık, yüksek) çizgilidir
    }
    if (L.pal.r.length) { x.putImageData(im, 0, 0); return; }
    const c = tuvali(W, H); c.getContext("2d").putImageData(im, 0, 0); x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(c, 0, 0);
  }
  // görünümün gördüğü ızgara parçası, çizgi hesabı için
  function parca(F, g) {
    const kac = Math.max(1, Math.round((g === "yakin" ? 0.5 : 1) / F.d)), d = F.d * kac, [lo, en] = g === "yakin" ? [-20, 100] : [SOL, 360], ku = Math.max(0, Math.round((F.top - (g === "yakin" ? 76 : 88)) / d)), gu = g === "dunya" ? -32 : 15;
    const nx = Math.round(en / d) + 1, ny = Math.min(Math.floor((F.h - 1) / kac), Math.round((F.top - gu) / d)) - ku + 1, v = new Float32Array(nx * ny);
    for (let j = 0, k = 0; j < ny; j++) for (let i = 0; i < nx; i++, k++) v[k] = F.v[(j + ku) * kac * F.n + ((((Math.round(lo / F.d) + i * kac) % F.n) + F.n) % F.n)];
    return { la: F.top - ku * d, lo, d, nx, ny, v };
  }
  // düzlemdeki çizgi → ekranda görünen parçalar [[x, y], …]
  function ekranda(p, g) {
    const { M, w, h, ileri } = G[g], out = []; let q = [], o = null;
    for (let i = 0; i < p.length; i += 2) {
      const e = M ? HMC.uygula(M, p[i], p[i + 1]) : ileri(...HMC.geri(p[i], p[i + 1])), ic = e && e[0] > -12 && e[0] < w + 12 && e[1] > -12 && e[1] < h + 12;
      if (ic && (!o || Math.abs(e[0] - o[0]) < 90)) q.push(e); else { if (q.length > 1) out.push(q); q = ic ? [e] : []; } o = ic ? e : null;
    }
    if (q.length > 1) out.push(q); return out;
  }
  const gun = (a) => new Date(a + "T12:00:00Z").toLocaleDateString("tr-TR", { day: "numeric", month: "short", timeZone: "UTC" });

  function ciz(tuval, svg, D, i, tur, g) {
    const w = D.weeks[i], L = katman(D, i, tur), { er, k8 } = L, { w: W, h: H, ileri, geri } = G[g], world = g === "dunya", { ink, kasa } = CIZGI, dolu = L.pal.r.length ? 1 : 0;
    tuval.width = W * K; tuval.height = H * K; const x = tuval.getContext("2d");
    if (!dolu || !L.F) zemin(x, g); if (L.F) boya(x, L, g);
    x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(ustu(g, dolu), 0, 0);
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const I = ileri(28.98, 41.01), dolular = [], sigar = (a, b, c, d) => a > 3 && c < W - 3 && b > 3 && d < H - 3 && dolular.every((q) => a >= q[2] || c <= q[0] || b >= q[3] || d <= q[1]), tut = (...q) => dolular.push(q);
    let yazi = "", yolSvg = "";
    const en = (t, b) => String(t).length * b * 0.58, yaz = (a, b, boy, t, ek = "") => `<text x="${a.toFixed(1)}" y="${b.toFixed(1)}" font-size="${boy}" ${ek}>${t}</text>`;
    // başlık şeridi ve künye haritanın kendisine aittir, indirilen görselde de kalır
    const ad = er ? UZAK[tur] : AD[tur][0], alt = [w.start && `${gun(w.start)} – ${gun(w.end)}`, er ? (k8 ? "üyelerin payı" : "olağanın kaç katı") : `${tur === "g850" ? "üyelerin ortancası" : "haftalık ortalama"}, ${AD[tur][1]}`].filter(Boolean).join(" · "), sh = world ? 17 : 36;
    const serit = `<rect width="${W}" height="${sh}" fill="${kasa}" fill-opacity=".72" stroke="none"/>` + (world ? yaz(7, 12, 9.5, ad, 'text-anchor="start" font-weight="800"') + yaz(W - 7, 12, 8.5, alt, 'text-anchor="end" font-weight="600" fill="#cfd8e6"') : yaz(9, 16, 12, ad, 'text-anchor="start" font-weight="800"') + yaz(9, 29, 9.5, alt, 'text-anchor="start" font-weight="600" fill="#cfd8e6"')); tut(0, 0, W, sh);
    const kunye = `${(w.modeller || []).map((m) => ({ ecmwf_ifs025: "ECMWF", gfs05: "GEFS" })[m] || m).join(" + ")}${w.modeller?.length ? " · " : ""}${er && !k8 ? "5" : "2,5"}° ızgara${!er && (tur === "t850" || tur === "z500") ? " · normal NCEP/NCAR 1991–2020" : ""}`, kb = en(kunye, 8) + 12; tut(W - kb, H - 14, W, H);
    const kose = `<rect x="${(W - kb).toFixed(1)}" y="${H - 14}" width="${kb.toFixed(1)}" height="14" fill="${kasa}" fill-opacity=".72" stroke="none"/>` + yaz(W - 6, H - 4, 8, kunye, 'text-anchor="end" font-weight="600" fill="#cfd8e6"');
    const isim = (px, py, boy, t, koyu) => { // nokta adı: çevresinde boş bulduğu ilk yere yazılır
      const n = en(t, boy), b = boy, y = b * 0.36;
      for (const [yer, dx, dy] of [["start", 6, y], ["end", -6, y], ["middle", 0, -6], ["middle", 0, b + 4], ["start", 4, -5], ["end", -4, -5], ["start", 4, b + 3], ["end", -4, b + 3]]) { const x0 = px + dx - (yer === "end" ? n : yer === "middle" ? n / 2 : 0), y0 = py + dy; if (!sigar(x0 - 1, y0 - b, x0 + n + 1, y0 + 3)) continue; tut(x0 - 2, y0 - b - 1, x0 + n + 2, y0 + 4); return yaz(px + dx, y0, boy, t, `text-anchor="${yer}" ` + (koyu ? 'font-weight="800"' : 'font-weight="600" fill="#e6ebf4"')); }
      return "";
    };
    tut(I[0] - 4, I[1] - 4, I[0] + 4, I[1] + 4);
    if (!world) yazi += isim(I[0], I[1], 12, "İstanbul", true);
    if (!er && tur === "msl") for (const [lat, lon, ref, sym] of w.basinc || []) {
      if (![lat, lon, ref].every(Number.isFinite) || !["A", "Y"].includes(sym)) continue;
      const p = ileri(lon, lat), v = L.V(lon, lat); if (!p || !Number.isFinite(v) || Math.abs(v - ref) > 1.5) continue;
      const [a, b] = p, t = String(Math.round(v)), k = world ? 0.62 : 1; if (!sigar(a - 9 * k, b - 11 * k, a + (12 + t.length * 7) * k, b + 11 * k)) continue; tut(a - 11 * k, b - 13 * k, a + (14 + t.length * 7) * k, b + 12 * k);
      yazi += `<g data-hpa="${t}" fill="${sym === "Y" ? CIZGI.yuksek : CIZGI.alcak}">${yaz(a, b + 8 * k, 23 * k, sym, 'font-weight="800"')}${yaz(a + (sym === "A" ? 11.5 : 10) * k, b + 6 * k, 11.5 * k, t, 'text-anchor="start" font-weight="700" fill="#fff"')}</g>`;
    }
    function cizgiler(F, ara, tur2, only) {
      const Z = parca(F, g), D2 = only || HMC.kat(...HMC.uclar(Z), ara), hep = [];
      for (const { l, L: S } of HMC.cizgiler(Z, D2)) {
        const E = S.flatMap((p) => ekranda(p, g)).sort((a, b) => b.length - a.length); if (!E.length) continue;
        const kalin = tur2 === "pay" || (tur2 === "soguk" && l === -8) || (tur2 === "isobar" && l % 20 === 0) || (tur2 === "yukseklik" && l % 240 === 0), d = E.map((p) => "M" + p.map((q) => q[0].toFixed(1) + " " + q[1].toFixed(1)).join("L")).join(""), k = world ? 0.6 : 1;
        yolSvg += `<path d="${d}" stroke="${kasa}" stroke-opacity=".45" stroke-width="${(kalin ? 3.6 : 2.4) * k}"/><path data-${tur2}="${l}" d="${d}" stroke="${ink}" stroke-opacity="${kalin ? 1 : 0.86}" stroke-width="${(kalin ? 1.9 : 1) * k}"/>`;
        if (!world) hep.push([l, E, kalin]);
      }
      // sayı çizginin üstüne, çizginin yönünde yazılır; önce kalın çizgiler, sonra on ya da iki aralıkta bir
      const t = (l) => (tur2 === "pay" ? "%50" : tur2 === "soguk" ? format(l) + "°" : String(l));
      for (const tur3 of [0, 1]) for (const [l, E, kalin] of hep) {
        if ((tur3 === 0) !== (kalin || (tur2 === "isobar" ? l % 10 === 0 : tur2 === "yukseklik" ? l % 120 === 0 : false))) continue;
        for (const p of E.slice(0, tur3 ? 1 : 3)) {
          const U = [0]; for (let k = 1; k < p.length; k++) U.push(U[k - 1] + Math.hypot(p[k][0] - p[k - 1][0], p[k][1] - p[k - 1][1])); const boy = U.at(-1); if (boy < (tur3 ? 110 : 62)) continue;
          let konan = 0; for (const f of [0.5, 0.3, 0.7, 0.18, 0.82, 0.4, 0.6]) {
            const m = f * boy, n = U.findIndex((q) => q >= m), s = U.findIndex((q) => q >= m - 11), e = U.findIndex((q) => q >= m + 11); if (s < 0 || e < 0 || s === e) continue; const [a, b] = p[n], du = Math.hypot(p[e][0] - p[s][0], p[e][1] - p[s][1]); if (du < 0.9 * (U[e] - U[s])) continue;
            let ac = Math.atan2(p[e][1] - p[s][1], p[e][0] - p[s][0]) / RAD; if (ac > 90) ac -= 180; if (ac < -90) ac += 180; const n2 = en(t(l), 9.5) / 2 + 2, c = Math.abs(Math.cos(ac * RAD)), si = Math.abs(Math.sin(ac * RAD)), r = n2 * c + 6 * si, q = n2 * si + 6 * c;
            if (!sigar(a - r, b - q, a + r, b + q)) continue; tut(a - r - 7, b - q - 7, a + r + 7, b + q + 7);
            yazi += yaz(a, b + 3.4, 9.5, t(l), `font-weight="700" transform="rotate(${ac.toFixed(0)} ${a.toFixed(1)} ${b.toFixed(1)})"`); if (++konan > (kalin && boy > 420 ? 1 : 0)) break;
          }
        }
      }
    }
    if (k8 && L.F) cizgiler(L.F, 1, "pay", [0.5]);
    if (!er && L.F) { if (tur === "msl") cizgiler(L.F, BASINC.ara, "isobar"); if (tur === "g850") cizgiler(L.F, 8, "soguk", [-8]); if (tur === "z500" && L.C) cizgiler(L.C, 60, "yukseklik"); }
    if (er && !k8 && L.F && !world) yazi += bolgeler(L, g, sigar, tut, yaz, en);
    if (!world) for (const [ad2, lat, lon] of g === "yakin" ? [...SEHIR, ...YAKINDA] : SEHIR) {
      const p = ileri(lon, lat); if (!p || !(p[0] > 4 && p[0] < W - 4 && p[1] > 4 && p[1] < H - 4) || !sigar(p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2)) continue; const y = isim(p[0], p[1], 8.8, ad2);
      if (y) { tut(p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2); yazi += `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="1.5" stroke-width="1.6"/>` + y; }
    }
    svg.innerHTML = `<g fill="none" stroke-linejoin="round" stroke-linecap="round">${yolSvg}</g><g text-anchor="middle" fill="${ink}" stroke="${kasa}" stroke-width="2.6" stroke-opacity=".88" paint-order="stroke" stroke-linejoin="round">${serit}${kose}${yazi}</g>
    <circle cx="${I[0].toFixed(1)}" cy="${I[1].toFixed(1)}" r="${world ? 1.8 : 3}" fill="${ink}" stroke="${kasa}" stroke-width="${world ? 1 : 1.6}"/><g id="aim"></g>`;
  }
  // uzak hafta: öne çıkan her geniş bölgeye ne olduğu ve en yüksek katı yazılır
  function bolgeler(L, g, sigar, tut, yaz, en) {
    const { w, h, geri } = G[g], A = 6, nx = Math.floor(w / A), ny = Math.floor(h / A), S = new Int8Array(nx * ny), Z = new Float32Array(nx * ny), out = []; let s = "";
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const [lo, la] = geri((i + 0.5) * A, (j + 0.5) * A), v = L.V(lo, la), b = L.B(lo, la), q = L.index(v, b) > 0 ? L.taraf(v, b) : 0; S[j * nx + i] = q; Z[j * nx + i] = q < 0 ? v : b; }
    for (let k = 0; k < S.length; k++) { if (!S[k]) continue; const q = S[k], Y = [k], T = []; S[k] = 0; while (Y.length) { const c = Y.pop(), i = c % nx; T.push(c); for (const [n, ok] of [[c - 1, i > 0], [c + 1, i < nx - 1], [c - nx, c >= nx], [c + nx, c + nx < S.length]]) if (ok && S[n] === q) { S[n] = 0; Y.push(n); } } if (T.length > 28) out.push([q, T]); }
    for (const [q, T] of out.sort((a, b) => b[1].length - a[1].length)) {
      const mx = T.reduce((a, c) => a + (c % nx), 0) / T.length, my = T.reduce((a, c) => a + Math.floor(c / nx), 0) / T.length, t = YON[L.tur][q < 0 ? 0 : 1], alt = `en çok ${format(Math.max(...T.map((c) => Z[c])), 1)} kat`, n = Math.max(en(t, 11), en(alt, 9)) / 2 + 2;
      for (const c of T.sort((a, b) => Math.hypot((a % nx) - mx, Math.floor(a / nx) - my) - Math.hypot((b % nx) - mx, Math.floor(b / nx) - my)).slice(0, 60)) { const a = ((c % nx) + 0.5) * A, b = (Math.floor(c / nx) + 0.5) * A; if (!sigar(a - n, b - 11, a + n, b + 13)) continue; tut(a - n - 4, b - 14, a + n + 4, b + 16); s += yaz(a, b, 11, t, 'font-weight="800"') + yaz(a, b + 11, 9, alt, 'font-weight="600"'); break; }
    }
    return s;
  }

  // renk çubuğu: her sınıf bir hücre, sayılar sınırların altında; altta çizgilerin ve boş yerlerin anlamı
  function lejant(D, i, tur) {
    const L = katman(D, i, tur), { e, r } = L.pal, n = r.length, span = (s, ad) => `<span>${s}${ad}</span>`, yok = span('<i class="tara"></i>', "Veri yok");
    const et = (v) => (L.k8 ? "%" + Math.round(100 * v) : L.er ? format(v, 1) : L.sol ? plus(v, 0) : format(v)), yaz = (v, k) => (L.er ? true : tur === "t850" ? Math.abs(v) !== 8 : tur === "g850" ? v % 4 === 0 : (k < L.sol ? L.sol - k : k - L.sol + 1) % 2 === 0);
    const cubuk = !n ? "" : `<div class="fs olcek"><div>${r.map((c) => `<i style="--c:${css(c)};background:${css(c)}"></i>`).join("")}</div><div>${e.map((v, k) => (yaz(v, k) ? `<b data-x="${((k + 1) / n).toFixed(4)}" style="left:${((100 * (k + 1)) / n).toFixed(2)}%">${et(v)}</b>` : "")).join("")}</div></div>`;
    const cz = (k) => `<i class="cz${k ? "" : " ince"}"></i>`;
    const ek = L.er ? (L.k8 ? [span(cz(1), "Üyelerin yarısı")] : tur === "g850" ? [] : [span(`<i style="--c:${css(r[3])};background:${css(r[3])}"></i>`, YON[tur][0]), span(`<i class="yan" style="--c:${css(r[3])}"></i>`, YON[tur][1])])
      : tur === "msl" ? [span(cz(0), `${BASINC.ara} hPa aralıklı eş basınç`), span('<i class="harfi" style="color:#86c2ff">Y</i>', "yüksek, hPa"), span('<i class="harfi" style="color:#ff8f7c">A</i>', "alçak, hPa")] : tur === "g850" ? [span(cz(1), "−8 °C eşiği")] : tur === "z500" && L.contour ? [span(cz(0), "60 m aralıklı yükseklik")] : [];
    return cubuk + ek.join("") + yok;
  }
  const ad = (w, tur) => (erken(w) ? (tur === "g850" && !w.kar8?.d ? "Soğuk sıklığı" : UZAK[tur]) : { g850: "Kar soğuğu", t850: "Sıcaklık farkı", z500: "500 hPa", msl: "Basınç" }[tur]);
  function oku(svg, D, i, tur, g, fx, fy) {
    const { w, h, geri } = G[g], x = fx * w, y = fy * h, [lo, la] = geri(x, y), L = katman(D, i, tur), im = svg.querySelector("#aim");
    if (im) im.innerHTML = `<circle cx="${x}" cy="${y}" r="6" fill="none" stroke="#0b0f16" stroke-width="4"/><circle cx="${x}" cy="${y}" r="6" fill="none" stroke="#fff" stroke-width="1.8"/>`;
    return { lo: ((lo + 540) % 360) - 180, la, top: L.V(lo, la), text: L.describe(lo, la) };
  }
  return { ciz, altlik, oku, erken, gercek, katman, lejant, ad, G, BASINC, CIZGI, PAYRENK, BOLGE, FARK, ZRENK };
})();
