// Haftalık hava haritası: sapma renkle; sırt/oluk eksenleri, −8° çizgisi, akış okları ve basınç merkezleri SVG ile çizilir.
const ANOMALI = (() => {
  const RAD = Math.PI / 180, K = 3, NX = 144, YOK = -128, INCE = 4; // INCE: 2,5° ızgara kübik ara değerle 0,625°'ye inceltilir
  // görünüm: genişlik, yükseklik, [boylam, enlem] → [x, y] ve tersi (görünmüyorsa null)
  const MY = (la) => (1.25 / RAD) * Math.log(Math.tan(Math.PI / 4 + 0.4 * la * RAD)), SOL = -170, UST = MY(80);
  const LA0 = 53 * RAD, LO0 = 18 * RAD, R = 218, OY = 160, S0 = Math.sin(LA0), C0 = Math.cos(LA0);
  const G = {
    avrupa: { w: 360, h: 320, ileri(lo, la) { // Lambert azimutal eş alan
      const l = lo * RAD - LO0, s = Math.sin(la * RAD), c = Math.cos(la * RAD), k = 1 + S0 * s + C0 * c * Math.cos(l);
      if (k < 0.35) return null; const q = R * Math.sqrt(2 / k); return [180 + q * c * Math.sin(l), OY - q * (C0 * s - S0 * c * Math.cos(l))];
    }, geri(x, y) {
      const X = x - 180, Y = OY - y, r = Math.hypot(X, Y); if (r < 1e-6) return [18, 53]; const c = 2 * Math.asin(r / 2 / R), s = Math.sin(c), k = Math.cos(c);
      return [(LO0 + Math.atan2(X * s, r * C0 * k - Y * S0 * s)) / RAD, Math.asin(k * S0 + (Y * s * C0) / r) / RAD];
    } },
    dunya: { w: 360, h: Math.round(UST - MY(-28)), ileri: (lo, la) => (la < -29 ? null : [(((lo - SOL) % 360) + 360) % 360, UST - MY(la)]), // Miller
      geri: (x, y) => [x + SOL, (2.5 * Math.atan(Math.exp((0.8 * (UST - y) * RAD))) - 0.625 * Math.PI) / RAD] },
  };
  const ESIK = { t850: [1, 2, 4, 6, 9, 12], z500: [20, 50, 100, 150, 200, 270], msl: [1.5, 4, 7, 11, 15, 20] };
  // güçlü eksi … nötr … güçlü artı. Kırmızı–mavi yalnız sıcaklıktadır; basınç haritaları mor–kehribar
  const SIC = { acik: ["#123c86", "#1f62bd", "#4688dc", "#7db0ec", "#aecdf3", "#d8e6f7", "#f2f1ed", "#fbe3d6", "#f7c3a8", "#ee9874", "#dc6647", "#ba382b", "#841b20"],
    koyu: ["#a6d2ff", "#6fb0fb", "#3f8eec", "#2c6fc4", "#235592", "#21405f", "#2b2e34", "#54332d", "#7f3f33", "#ad4e3b", "#d86449", "#f38a6c", "#ffbda3"] };
  const BAS = { acik: ["#45207f", "#6539a6", "#8a62c6", "#ad8fdb", "#cdbbea", "#e7dff4", "#f2f1ed", "#f8ebc8", "#f3d790", "#e6b94f", "#cc9423", "#a26c10", "#704708"],
    koyu: ["#d9c4ff", "#b795f5", "#9670dc", "#7552b5", "#573f86", "#40345a", "#2b2e34", "#473c22", "#69541f", "#91711f", "#bd9228", "#e0b448", "#fbdc8c"] };
  const RENK = { t850: SIC, z500: BAS, msl: BAS };
  // 850 hPa'nın gerçek sıcaklığı: −8° sınırı, renk ailesinin değiştiği yerdir (altı koyu mavi)
  const GER = { e: [-20, -16, -12, -8, -4, 0, 4, 8, 12, 16], acik: ["#3b1f73", "#28409c", "#1f62bd", "#4688dc", "#b5d3f4", "#dfeaf7", "#fdf3d3", "#fbdca0", "#f6b56c", "#e78548", "#cc5531"],
    koyu: ["#c9b4ff", "#9fc4ff", "#6fb0fb", "#3f8eec", "#27517f", "#22384f", "#3a3526", "#5c4a24", "#855f26", "#b3702f", "#de8045"] };
  const SEHIR = [["Londra", 51.5, 0], ["Varşova", 52.2, 21], ["Moskova", 55.8, 37.6], ["Roma", 41.9, 12.5], ["Madrid", 40.4, -3.7], ["Kiev", 50.4, 30.5], ["Oslo", 60, 10.7], ["Bağdat", 33.3, 44.4], ["Tunus", 36.8, 10.2], ["Reykjavik", 64.1, -21.9], ["Sofya", 42.7, 23.3], ["Arhangelsk", 64.5, 40.5], ["Astrahan", 46.3, 48]];
  const CIZGI = { acik: { ink: "#14161c", kasa: "#ffffff", soguk: "#0b3fc4", ilik: "#c3200f", sinir: "#14161c" }, koyu: { ink: "#ffffff", kasa: "#101216", soguk: "#5aa9ff", ilik: "#ff7a5c", sinir: "#ffffff" } };
  const coz = (b, T = Int8Array) => new T(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)).buffer);
  const basamak = (v, e) => { const a = Math.abs(v); let n = 0; while (n < 6 && a >= e[n]) n++; return v < 0 ? 6 - n : 6 + n; };
  // sapma alanı: dağ delikleri komşudan doldurulur (çizimde ayrıca gri kalır), sonra Catmull–Rom ile inceltilir
  const bellek = new Map();
  function alan(hafta, f) {
    const a = `${hafta.start}${f}${hafta.alan[f].d.length}${hafta.alan[f].d.slice(4000, 4040)}`; if (bellek.has(a)) return bellek.get(a);
    const d = coz(hafta.alan[f].d), ny = d.length / NX, v = Float32Array.from(d), dag = Uint8Array.from(d, (x) => +(x === YOK));
    for (let tur = 0, kalan = true; kalan && tur < 40; tur++) { kalan = false; const y = [];
      for (let n = 0; n < v.length; n++) if (v[n] === YOK) { let s = 0, w = 0; const j = (n / NX) | 0, i = n % NX;
        for (const [q, k] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) { const J = j + q; if (J < 0 || J >= ny) continue; const x = v[J * NX + ((i + k + NX) % NX)]; if (x !== YOK) { s += x; w++; } }
        if (w) y.push([n, s / w]); else kalan = true; }
      for (const [n, x] of y) v[n] = x; }
    const N = NX * INCE, M = (ny - 1) * INCE + 1, o = new Float32Array(N * M), ara = new Float32Array(NX * M);
    const cr = (p, q, r, s, t) => q + 0.5 * t * (r - p + t * (2 * p - 5 * q + 4 * r - s + t * (3 * (q - r) + s - p)));
    for (let j = 0; j < M; j++) { const y = Math.min((j / INCE) | 0, ny - 2), t = j / INCE - y, s = [y - 1, y, y + 1, y + 2].map((k) => Math.min(Math.max(k, 0), ny - 1) * NX);
      for (let i = 0; i < NX; i++) ara[j * NX + i] = cr(v[s[0] + i], v[s[1] + i], v[s[2] + i], v[s[3] + i], t); }
    for (let j = 0; j < M; j++) for (let i = 0; i < N; i++) { const x = (i / INCE) | 0, t = i / INCE - x, b = j * NX; o[j * N + i] = cr(ara[b + ((x + NX - 1) % NX)], ara[b + x], ara[b + ((x + 1) % NX)], ara[b + ((x + 2) % NX)], t); }
    const r = { o, N, M, dag, ny }; if (bellek.size > 8) bellek.clear(); bellek.set(a, r); return r;
  }
  const iki = (o, N, M, adim, lo, la) => { // iki doğrusal ara değer
    const y = Math.min(Math.max((90 - la) / adim, 0), M - 1.001), x = (((lo % 360) + 360) % 360) / adim, j = y | 0, i = (x | 0) % N, t = y - j, u = x - (x | 0), k = (i + 1) % N, p = j * N, q = p + N;
    return (1 - t) * ((1 - u) * o[p + i] + u * o[p + k]) + t * ((1 - u) * o[q + i] + u * o[q + k]);
  };
  const deger = (A, lo, la) => iki(A.o, A.N, A.M, 2.5 / INCE, lo, la);
  // haftanın normali: belgede ilk ve son hafta 5° ızgarada; aradakiler arasına oturur. Yoksa null (eski belge)
  function normal(D, i, f) {
    if (!D.normal) return null; const [z, a] = D.normal.kod[f], p = coz(D.normal.ilk[f]), q = coz(D.normal.son[f]), t = D.weeks.length > 1 ? i / (D.weeks.length - 1) : 0;
    const o = Float32Array.from(p, (x, n) => z + a * (x * (1 - t) + q[n] * t)); return (lo, la) => iki(o, 72, 19, 5, lo, la);
  }
  // --- zemin: kara maskesi ve piksel → enlem/boylam bir kez hesaplanır
  const yer = {}, yol = {}; let kara = null;
  function karaMaske() {
    if (kara) return kara; const W = 1440, H = 720, c = document.createElement("canvas"); c.width = W; c.height = H; const x = c.getContext("2d", { willReadFrequently: true }); x.fillStyle = "#fff"; x.beginPath();
    for (const r of MAP_DUNYA) for (const kay of [-360, 0, 360]) { let o = r[0] / 10, tur = kay; // 180° boylamını aşan halka kesintisiz izlenir
      for (let i = 0; i < r.length; i += 2) { const lo = r[i] / 10; if (lo - o > 180) tur -= 360; else if (o - lo > 180) tur += 360; o = lo; x[i ? "lineTo" : "moveTo"]((lo + tur + 180) * 4, (90 - r[i + 1] / 10) * 4); } }
    x.fill("evenodd"); const d = x.getImageData(0, 0, W, H).data, m = new Uint8Array(W * H); for (let i = 0; i < m.length; i++) m[i] = d[4 * i + 3]; return (kara = m);
  }
  function izgara(g) {
    if (yer[g]) return yer[g];
    const { w, h, geri } = G[g], W = w * K, H = h * K, P = new Float32Array(2 * W * H), T = new Uint8Array(W * H), m = karaMaske();
    for (let y = 0, n = 0; y < H; y++) for (let x = 0; x < W; x++, n++) { const [lo, la] = geri((x + 0.5) / K, (y + 0.5) / K); P[2 * n] = lo; P[2 * n + 1] = la; T[n] = m[Math.min(719, Math.max(0, ((90 - la) * 4) | 0)) * 1440 + (((((lo + 180) % 360) + 360) % 360) * 4 | 0)]; }
    return (yer[g] = { P, T });
  }
  function cizgi(g, ad, L) {
    const a = g + ad; if (yol[a] != null) return yol[a];
    const { w, h, ileri } = G[g]; let d = "";
    for (const r of L) {
      let o = null, s = false;
      for (let i = 0; i < r.length; i += 2) {
        const p = ileri(r[i] / 10, r[i + 1] / 10), kenar = i && Math.abs(r[i]) === 1800 && Math.abs(r[i - 2]) === 1800;
        const ic = p && p[0] > -40 && p[0] < w + 40 && p[1] > -40 && p[1] < h + 40;
        if (ic && o && !kenar && Math.abs(p[0] - o[0]) < 90) { d += (s ? "" : `M${o[0].toFixed(1)} ${o[1].toFixed(1)}`) + `L${p[0].toFixed(1)} ${p[1].toFixed(1)}`; s = true; } else s = false;
        o = ic ? p : null;
      }
    }
    return (yol[a] = d);
  }
  // eş değer çizgileri: ekranda 4 birimlik ızgarada yürüyen kareler, uç uca eklenir → [[x, y], …]
  function esdeger(z, nx, ny, a, v) {
    const uc = new Map(), kes = (i, j, k) => { const p = z[j * nx + i], q = k ? z[(j + 1) * nx + i] : z[j * nx + i + 1], t = (v - p) / (q - p); return k ? [i * a, (j + t) * a] : [(i + t) * a, j * a]; };
    const ekle = (p, q) => { for (const [x, y] of [[p, q], [q, p]]) { const k = x[0] + "," + x[1] + "," + x[2]; (uc.get(k) || uc.set(k, []).get(k)).push([x, y]); } };
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const A = z[j * nx + i] > v, B = z[j * nx + i + 1] > v, C = z[(j + 1) * nx + i + 1] > v, E = z[(j + 1) * nx + i] > v, L = [];
      if (A !== B) L.push([i, j, 0]); if (B !== C) L.push([i + 1, j, 1]); if (E !== C) L.push([i, j + 1, 0]); if (A !== E) L.push([i, j, 1]);
      if (L.length === 2) ekle(L[0], L[1]); else if (L.length === 4) { ekle(L[0], L[3]); ekle(L[1], L[2]); }
    }
    const gor = new Set(), out = [], ad = (x) => x[0] + "," + x[1] + "," + x[2];
    const yuru = (k) => { const p = []; while (k && !gor.has(k)) { gor.add(k); const [x] = uc.get(k)[0]; p.push(kes(...x)); k = uc.get(k).map((e) => ad(e[1])).find((n) => !gor.has(n)); } return p; };
    for (const tek of [true, false]) for (const [k, e] of uc) if (!gor.has(k) && (!tek || e.length === 1)) { const p = yuru(k); if (!tek && p.length > 2) p.push(p[0]); if (p.length > 5) out.push(p); }
    return out;
  }
  const M = (p) => "M" + p.map((q) => q[0].toFixed(1) + " " + q[1].toFixed(1)).join("L");
  function yumusak(p) { // noktalardan geçen eğri (Catmull–Rom → Bézier)
    let d = `M${p[0][0].toFixed(1)} ${p[0][1].toFixed(1)}`;
    for (let i = 0; i < p.length - 1; i++) { const a = p[i - 1] || p[i], b = p[i], c = p[i + 1], e = p[i + 2] || c; d += `C${[b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6, c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6, c[0], c[1]].map((x) => x.toFixed(1)).join(" ")}`; }
    return d;
  }
  const isaretli = (v, n = 0) => (+v.toFixed(n) < 0 ? "−" : "+") + Math.abs(v).toFixed(n).replace(".", ",");
  const cizili = new Map();
  function ciz(tuval, svg, D, i, tur, g, koyu) {
    const f = tur === "g850" ? "t850" : tur, ger = tur === "g850"; // g850: sapma değil, gerçek sıcaklık
    const hafta = D.weeks[i], { w, h, ileri, geri } = G[g], W = w * K, H = h * K, { P, T } = izgara(g), A = alan(hafta, f), e = ESIK[f].map((x) => x / D.olcek[f]), tema = koyu ? "koyu" : "acik", C = CIZGI[tema], av = g === "avrupa";
    const hex = (c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16)), rgb = RENK[f][tema].map(hex), notr = rgb[6], gri = hex(koyu ? "#45484e" : "#c9c8c4");
    const ub = coz(hafta.alan[f].uz, Uint8Array), uy = ((A.ny + 1) / 2) | 0, uz = new Float32Array(72 * uy); for (let n = 0; n < uz.length; n++) uz[n] = (ub[n >> 3] >> (7 - (n & 7))) & 1;
    const N = normal(D, i, f), GR = GER[tema].map(hex), kat = (v) => { let n = 0; while (n < 10 && v > GER.e[n]) n++; return n; };
    tuval.width = W; tuval.height = H;
    const cx = tuval.getContext("2d"), im = cx.createImageData(W, H), px = im.data;
    const anh = [D.generated, i, tur, g, tema].join("|"), sakli = cizili.get(anh); // çizilmiş zemin saklanır: haftalar ve düğmeler arasında gidip gelirken yeniden hesaplanmaz
    if (!sakli) for (let n = 0; n < T.length; n++) {
      const lo = P[2 * n], la = P[2 * n + 1], m = 4 * n, dag = f !== "z500" && iki(A.dag, NX, A.ny, 2.5, lo, la) > 0.5, c = dag ? gri : ger ? (av || la > 1 ? GR[kat(N(lo, la) + deger(A, lo, la) * D.olcek.t850)] : notr) : rgb[basamak(deger(A, lo, la), e)];
      const s = dag || ger ? 0 : 0.62 * (1 - Math.min(1, Math.max(0, iki(uz, 72, uy, 5, lo, la) * 1.6 - 0.3))), t = T[n] / 255, k = koyu ? 0.8 + 0.2 * t : 1 - 0.055 * t; // soluk: üyeler uzlaşmıyor; kara denizden ayrılır
      for (let q = 0; q < 3; q++) px[m + q] = (c[q] + (notr[q] - c[q]) * s) * k; px[m + 3] = 255;
    }
    if (!sakli) { cizili.set(anh, im); if (cizili.size > 6) cizili.delete(cizili.keys().next().value); }
    cx.putImageData(sakli || im, 0, 0);
    const I = ileri(29, 41), dolu = [], ic = (x, y, p = 14) => x > p && x < w - p && y > p && y < h - p;
    const bos = (x, y, a, b) => !dolu.some((q) => Math.abs(q[0] - x) < q[2] + a && Math.abs(q[1] - y) < q[3] + b), al = (x, y, a, b) => dolu.push([x, y, a, b]);
    const kasali = (d, renk, kal, ek = "", uc = "round") => `<path d="${d}" fill="none" stroke="${C.kasa}" stroke-width="${kal + 2.6}" stroke-linejoin="round" stroke-linecap="${uc}" stroke-opacity=".85"/><path d="${d}" fill="none" stroke="${renk}" stroke-width="${kal}" stroke-linejoin="round" stroke-linecap="${uc}" ${ek}/>`;
    const yazi = (x, y, b, t, renk = C.ink, ek = "") => `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" font-size="${b}" fill="${renk}" ${ek}>${t}</text>`;
    let alt = "", ust = "", yz = ""; const sonra = []; // etiketi oklardan sonra yerleşenler
    al(I[0] + (av ? 18 : 5), I[1] + (av ? 12 : 0), av ? 28 : 16, av ? 18 : 9);
    // gerçek alan (normal + sapma)
    if (N && av) {
      const a = 4, nx = w / a + 1, ny = h / a + 1, z = new Float32Array(nx * ny);
      for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const [lo, la] = geri(x * a, y * a); z[y * nx + x] = N(lo, la) + deger(A, lo, la) * D.olcek[f]; }
      if (ger) { const v = N(29, 41) + deger(A, 29, 41) * D.olcek.t850; yz += `<rect x="${I[0] - 45}" y="${I[1] + 15}" width="90" height="21" rx="10.5" fill="${C.ink}" stroke="${C.kasa}" stroke-width="1.6"/>` + yazi(I[0], I[1] + 30.2, 13.5, `İstanbul ${isaretli(v, 0).replace("+", "")}°`, C.kasa, 'stroke="none"'); al(I[0], I[1] + 14, 45, 18);
        for (const s of [-16, -12, -4, 0, 4, 8]) alt += `<path d="${esdeger(z, nx, ny, a, s + 1e-3).map(M).join("")}" fill="none" stroke="${C.ink}" stroke-opacity="${s ? 0.3 : 0.6}" stroke-width="${s ? 0.8 : 1.4}"/>`;
        for (const [ad, la, lo] of SEHIR) { const [x, y] = ileri(lo, la); if (!ic(x, y, 22) || !bos(x, y, 17, 11)) continue; al(x, y, 17, 12); yz += yazi(x, y + 2, 15, `${isaretli(N(lo, la) + deger(A, lo, la) * D.olcek.t850, 0).replace("+", "")}°`) + yazi(x, y + 13, 10.5, ad, C.ink, 'style="font-weight:600"'); } }
      if (f === "t850") for (const p of esdeger(z, nx, ny, a, -8)) { if (p.length < 14) continue; alt += kasali(M(p), C.soguk, 2, 'stroke-dasharray="2 5"');
        sonra.push(() => { const o = [0.5, 0.3, 0.7, 0.15, 0.85, 0.4, 0.6].map((q) => p[(p.length * q) | 0]).find((q) => ic(q[0], q[1], 24) && bos(q[0], q[1], 14, 9)); if (o) { al(o[0], o[1], 14, 9); yz += `<rect x="${o[0] - 14}" y="${o[1] - 8}" width="28" height="16" rx="8" fill="${C.kasa}" stroke="${C.soguk}" stroke-width="1.4"/>` + yazi(o[0], o[1] + 4.2, 12, "−8°", C.soguk, 'stroke="none"'); } }); }
      else { const adim = f === "z500" ? 80 : 5; let lo = Infinity, hi = -Infinity; for (const v of z) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
        for (let v = Math.ceil(lo / adim) * adim; v < hi; v += adim) alt += `<path d="${esdeger(z, nx, ny, a, v + 1e-3).map(M).join("")}" fill="none" stroke="${C.ink}" stroke-opacity=".5" stroke-width="${f === "msl" && v % 20 === 0 ? 1.7 : 0.9}"/>`; }
    }
    // akış okları: Türkiye'ye gelen hava her zaman, ötekiler yalnız sıcaklık haritasında
    const ok = (p, c, kal) => { const q = p.map(([la, lo]) => ileri(lo, la)); if (q.some((x) => !x)) return ""; const [x1, y1] = q[q.length - 1], [x0, y0] = q[q.length - 2], a = Math.atan2(y1 - y0, x1 - x0), b = 2.3 * kal, r = c < 0 ? C.soguk : c > 0 ? C.ilik : C.ink;
      const u = [[x1 + b * Math.cos(a), y1 + b * Math.sin(a)], [x1 + b * 0.95 * Math.cos(a + 2), y1 + b * 0.95 * Math.sin(a + 2)], [x1 + b * 0.95 * Math.cos(a - 2), y1 + b * 0.95 * Math.sin(a - 2)]];
      for (const [x, y] of q) al(x, y, 7, 7);
      return kasali(yumusak(q), r, kal, "", "butt") + `<path d="${M(u)}Z" fill="${r}" stroke="${C.kasa}" stroke-width="1.3" stroke-linejoin="round" paint-order="stroke"/>`; };
    if (av && hafta.gelen && !ger) {
      const gl = hafta.gelen;
      if (f === "t850") for (const o of hafta.ok) { const q = o.p.map(([la, lo]) => ileri(lo, la)).filter((x) => x && ic(x[0], x[1], 10)); if (q.length === o.p.length) ust += ok(o.p, o.c, 4.5); }
      if (f !== "z500" && gl.ad && gl.pay >= 0.6) { const son = gl.p.slice(0, -1), [a, b] = [gl.p[gl.p.length - 2], gl.p[gl.p.length - 1]]; ust += ok([...son, [a[0] + 0.15 * (b[0] - a[0]), a[1] + 0.15 * (b[1] - a[1])]], gl.c, 6.5); }
    }
    for (const f of sonra) f();
    // sıcaklık ve (eski belgede) sapma merkezleri: yazı sığmazsa aynı kütlenin içinde yakın bir yere kayar
    if (!ger && (f === "t850" || !hafta.eksen)) { let say = 0;
      for (const [la, lo, v] of [...hafta.alan[f].merkez].sort((a, b) => Math.abs(b[2]) - Math.abs(a[2]))) {
        const p = ileri(lo, la); if (!p || (f === "t850" && Math.abs(v) < 2) || (!av && la < 15) || say > (av ? 7 : 9)) continue; const a = av ? 25 : 21, b = 14; let en = null;
        for (let dx = -40; dx <= 40; dx += 8) for (let dy = -40; dy <= 40; dy += 8) { const u = Math.hypot(dx, dy), x = p[0] + dx, y = p[1] + dy; if (u > (av ? 42 : 18) || !ic(x, y, 27) || !bos(x, y, a, b) || (en && en[0] <= u)) continue; const q = geri(x, y); if (deger(A, q[0], q[1]) * D.olcek[f] / v >= 0.6) en = [u, x, y]; }
        if (!en) continue; const [, x, y] = en; al(x, y, a, b); say++;
        yz += (f === "t850" ? yazi(x, y - 1, av ? 12.5 : 11, v < 0 ? "SOĞUK" : "ILIK", C.ink, 'letter-spacing=".03em"') : "") + yazi(x, y + 13, av ? 14 : 12, isaretli(v) + (f === "t850" ? "°" : ""));
      } }
    // sırt ve oluk eksenleri
    if (f !== "msl" && !ger && hafta.eksen) for (const x of hafta.eksen) {
      const p = []; for (const [la, lo] of x.p) { const q = ileri(lo, la); if (q && q[0] > -5 && q[0] < w + 5 && q[1] > -5 && q[1] < h + 5 && (!p.length || Math.abs(q[0] - p[p.length - 1][0]) < 60)) p.push(q); }
      if (p.length < 4) continue; const sirt = x.t === "sirt", kal = f === "z500" ? 3 : 2.2;
      if (sirt) alt += kasali(yumusak(p), C.ink, kal); else alt += kasali(yumusak(p), C.ink, kal, 'stroke-dasharray="7 5"', "butt");
      const ad = sirt ? "SIRT" : "OLUK", o = [0.5, 0.35, 0.65, 0.2, 0.8, 0.05, 0.95].map((q) => p[Math.min(p.length - 1, (p.length * q) | 0)]).find((q) => ic(q[0], q[1], 20) && bos(q[0], q[1], 19, 9));
      if (o) { al(o[0], o[1], 19, 9); yz += `<rect x="${(o[0] - 18).toFixed(1)}" y="${(o[1] - 8.5).toFixed(1)}" width="36" height="17" rx="8.5" fill="${C.ink}" stroke="${C.kasa}" stroke-width="1.5" paint-order="stroke"/>` + yazi(o[0], o[1] + 4, 11, ad, C.kasa, 'stroke="none" letter-spacing=".04em"'); }
    }
    if (f === "msl" && hafta.basinc) for (const [la, lo, v, t, ad] of [...hafta.basinc].sort((a, b) => !!b[4] - !!a[4])) {
      const p = ileri(lo, la); if (!p || !ic(p[0], p[1], 20) || !bos(p[0], p[1], 16, 20)) continue; const [x, y] = p, L = ad ? ad.split(" ") : []; if (!av && !ad) continue;
      al(x, y + (ad && av ? 10 : 0), av && ad ? 26 : 16, av && ad ? 30 : 18);
      yz += yazi(x, y + 5, 23, t, C.ink) + yazi(x, y + 18, 12, v) + (ad ? (av ? L : []).map((s, k) => yazi(x, y + 31 + 12.5 * k, 12, s)).join("") : "");
    }
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = `<g fill="none" stroke="${C.sinir}" stroke-linejoin="round"><path d="${cizgi(g, "kiyi", MAP_DUNYA)}" stroke-opacity=".6" stroke-width="${av ? 0.9 : 0.6}"/>${av ? `<path d="${cizgi(g, "sinir", MAP_SINIR)}" stroke-opacity=".22" stroke-width=".7"/>` : ""}</g>${alt}<path d="${cizgi(g, "tr", MAP_TR)}" fill="${C.kasa}" fill-opacity=".28" stroke="${C.kasa}" stroke-width="${av ? 4 : 2.4}" stroke-linejoin="round"/><path d="${cizgi(g, "tr", MAP_TR)}" fill="none" stroke="${C.ink}" stroke-width="${av ? 1.9 : 1.1}" stroke-linejoin="round"/>${ust}<circle cx="${I[0]}" cy="${I[1]}" r="${av ? 4.5 : 3}" fill="${C.ink}" stroke="${C.kasa}" stroke-width="2"/><g text-anchor="middle" font-weight="800" stroke="${C.kasa}" stroke-width="3.2" paint-order="stroke" stroke-linejoin="round">${yz}${av && !ger ? yazi(I[0] + 23, I[1] + 27, 12.5, "Türkiye") : ""}</g><g id="aim"></g>`;
  }
  // haritadaki noktanın (0–1 oranı) enlemi, boylamı, sapması ve gerçek değeri; imleç oraya konur
  function oku(svg, D, i, tur, g, fx, fy) {
    const f = tur === "g850" ? "t850" : tur;
    const { w, h, geri } = G[g], x = fx * w, y = fy * h, [lo, la] = geri(x, y), A = alan(D.weeks[i], f), dag = f !== "z500" && iki(A.dag, NX, A.ny, 2.5, lo, la) > 0.5, v = dag ? NaN : deger(A, lo, la) * D.olcek[f], N = normal(D, i, f), im = svg.querySelector("#aim");
    if (im) im.innerHTML = `<circle cx="${x}" cy="${y}" r="7" fill="none" stroke="var(--bg)" stroke-width="5"/><circle cx="${x}" cy="${y}" r="7" fill="none" stroke="var(--ink)" stroke-width="2.2"/>`;
    return { lo: ((((lo + 180) % 360) + 360) % 360) - 180, la, v, top: N && la >= 2 ? N(lo, la) + v : null };
  }
  return { ciz, oku, G, ESIK, RENK, CIZGI, GER };
})();
