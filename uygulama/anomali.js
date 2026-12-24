// Haftalık hava haritası. Her harita tek soruya cevap verir: kar soğuğu nerede, nerede normalden soğuk, hava hangi yoldan geliyor, basınç nerede yüksek.
const ANOMALI = (() => {
  const RAD = Math.PI / 180, K = 3, NX = 144, YOK = -128, INCE = 4; // INCE: 2,5° ızgara kübik ara değerle 0,625°'ye inceltilir
  // görünüm: genişlik, yükseklik, [boylam, enlem] → [x, y] ve tersi (görünmüyorsa null)
  const MY = (la) => (1.25 / RAD) * Math.log(Math.tan(Math.PI / 4 + 0.4 * la * RAD)), SOL = -170, UST = MY(80);
  const lambert = (la0, lo0, R, h) => { // Lambert azimutal eş alan
    const LO0 = lo0 * RAD, S0 = Math.sin(la0 * RAD), C0 = Math.cos(la0 * RAD), OY = h / 2;
    return { w: 360, h, ileri(lo, la) {
      const l = lo * RAD - LO0, s = Math.sin(la * RAD), c = Math.cos(la * RAD), k = 1 + S0 * s + C0 * c * Math.cos(l);
      if (k < 0.35) return null; const q = R * Math.sqrt(2 / k); return [180 + q * c * Math.sin(l), OY - q * (C0 * s - S0 * c * Math.cos(l))];
    }, geri(x, y) {
      const X = x - 180, Y = OY - y, r = Math.hypot(X, Y); if (r < 1e-6) return [lo0, la0]; const c = 2 * Math.asin(r / 2 / R), s = Math.sin(c), k = Math.cos(c);
      return [(LO0 + Math.atan2(X * s, r * C0 * k - Y * S0 * s)) / RAD, Math.asin(k * S0 + (Y * s * C0) / r) / RAD];
    } };
  };
  const G = {
    yakin: lambert(50, 24, 400, 340), avrupa: lambert(53, 18, 218, 320),
    dunya: { w: 360, h: Math.round(UST - MY(-28)), ileri: (lo, la) => (la < -29 ? null : [(((lo - SOL) % 360) + 360) % 360, UST - MY(la)]), // Miller
      geri: (x, y) => [x + SOL, (2.5 * Math.atan(Math.exp((0.8 * (UST - y) * RAD))) - 0.625 * Math.PI) / RAD] },
  };
  // t850: normalden fark (°C). Kırmızı–mavi yalnız sıcaklıktadır
  const ESIK = [1, 3, 6], FARK = { acik: ["#1f62bd", "#6fa6ea", "#c4dbf6", "#f2f1ed", "#fbd5c0", "#ee9874", "#ba382b"], koyu: ["#6fb0fb", "#2c6fc4", "#234a76", "#2b2e34", "#6b3a30", "#ad4e3b", "#f38a6c"] };
  // g850: gerçek sıcaklık, dört bölge. −8° kar sınırıdır
  const BOLGE = { e: [-16, -8, 0], acik: ["#3a2a86", "#2f74d0", "#cfe2f7", "#fbeac8"], koyu: ["#b9a5ff", "#4f97f0", "#22384f", "#4a3a1d"] };
  // z500: havanın bu haftaki yolu ile olağan yolunun arası boyanır. dil: [oluk: soğuk olağandan güneyde, sırt: ılık olağandan kuzeyde]
  const YOL = { e: [-150, 0, 100], acik: ["#b9d2f1", "#dfe9f6", "#fbf1dc", "#f7e3bd"], koyu: ["#22405f", "#263343", "#37322a", "#4a3e28"], dil: { acik: ["#3a7fdb", "#f08c33"], koyu: ["#4b93f0", "#d97a26"] } };
  const BASINC = { e: [1000, 1010, 1019, 1027], acik: ["#8a62c6", "#d3c3ee", "#f2f1ed", "#f8dfa0", "#e6b94f"], koyu: ["#9670dc", "#4b3a72", "#2b2e34", "#5d4a1f", "#a57f27"] };
  const SEHIR = [["Moskova", 55.8, 37.6], ["Kiev", 50.4, 30.5], ["Berlin", 52.5, 13.4], ["Roma", 41.9, 12.5], ["Londra", 51.5, 0], ["Helsinki", 60.2, 25], ["Paris", 48.9, 2.3], ["Kahire", 30, 31.2], ["Oslo", 60, 10.7], ["Volgograd", 48.7, 44.5]];
  // en yakın soğuğun yerini söylemek için
  const YERLER = [["Kırım", 45.3, 34], ["Bulgaristan", 42.7, 25], ["Romanya", 45.8, 25], ["Güney Ukrayna", 47.5, 33], ["Kiev", 50.4, 30.5], ["Kafkaslar", 43, 43], ["Volgograd", 48.7, 44.5], ["Moskova", 55.8, 37.6], ["Belarus", 53.5, 28], ["Baltık ülkeleri", 57, 25], ["Finlandiya", 62.5, 26], ["Kuzey Norveç", 69, 20], ["İsveç", 62, 15], ["Güney Norveç", 60.5, 8], ["Polonya", 52, 20], ["Alpler", 47, 10], ["Sırbistan", 44, 21], ["Kazan", 55.8, 49], ["Ural Dağları", 58, 58], ["Kuzey Kazakistan", 51, 65], ["Batı Kazakistan", 49, 54], ["Arhangelsk", 64.5, 40.5], ["Doğu Anadolu", 39.5, 42], ["Hazar'ın kuzeyi", 47, 50], ["Kola Yarımadası", 67.5, 35], ["Barents Denizi", 73, 40], ["İzlanda", 65, -19], ["Grönland", 70, -40]];
  const CIZGI = { acik: { ink: "#14161c", kasa: "#ffffff", soguk: "#0b3fc4", ilik: "#c3200f", sirt: "#8a5300", alcak: "#5b2f9e", nokta: "#c3200f", iyi: "#14703a", kotu: "#b8261a", sinir: "#14161c" }, koyu: { ink: "#ffffff", kasa: "#101216", soguk: "#5aa9ff", ilik: "#ff7a5c", sirt: "#ffc861", alcak: "#c8aaff", nokta: "#ff7a5c", iyi: "#6fdc97", kotu: "#ff8f7d", sinir: "#ffffff" } };
  const coz = (b, T = Int8Array) => new T(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)).buffer);
  const basamak = (v) => { const a = Math.abs(v); let n = 0; while (n < 3 && a >= ESIK[n]) n++; return v < 0 ? 3 - n : 3 + n; };
  const kat = (v, e) => { let n = 0; while (n < e.length && v > e[n]) n++; return n; };
  // sapma alanı: dağ delikleri komşudan doldurulur (çizimde ayrıca gri kalır), sonra kübik ara değerle inceltilir
  const bellek = new WeakMap(), kimlikler = new WeakMap(); let sira = 0; // her yeni belge kendi hesabını yapar: eski raporun rengi kalmaz
  const kimlik = (D) => kimlikler.get(D) || kimlikler.set(D, ++sira).get(D);
  function alan(hafta, f) {
    const B = bellek.get(hafta) || bellek.set(hafta, {}).get(hafta); if (B[f]) return B[f];
    const d = coz(hafta.alan[f].d), ny = d.length / NX, v = Float32Array.from(d), dag = Uint8Array.from(d, (x) => +(x === YOK));
    for (let tur = 0, kalan = true; kalan && tur < 40; tur++) { kalan = false; const y = [];
      for (let n = 0; n < v.length; n++) if (v[n] === YOK) { let s = 0, w = 0; const j = (n / NX) | 0, i = n % NX;
        for (const [q, k] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) { const J = j + q; if (J < 0 || J >= ny) continue; const x = v[J * NX + ((i + k + NX) % NX)]; if (x !== YOK) { s += x; w++; } }
        if (w) y.push([n, s / w]); else kalan = true; }
      for (const [n, x] of y) v[n] = x; }
    const N = NX * INCE, M = (ny - 1) * INCE + 1, o = new Float32Array(N * M), ara = new Float32Array(NX * M);
    // tekdüze kübik ara değer (Fritsch–Carlson sınırı): sonuç iki komşunun arasında kalır, veride olmayan soğuk ada doğmaz
    const egim = (a, b) => (a * b <= 0 ? 0 : Math.sign(a) * Math.min(Math.abs(a + b) / 2, 3 * Math.abs(a), 3 * Math.abs(b)));
    const cr = (p, q, r, s, t) => { const d = r - q, a = egim(q - p, d), b = egim(d, s - r); return q + t * (a + t * (3 * d - 2 * a - b + t * (a + b - 2 * d))); };
    for (let j = 0; j < M; j++) { const y = Math.min((j / INCE) | 0, ny - 2), t = j / INCE - y, s = [y - 1, y, y + 1, y + 2].map((k) => Math.min(Math.max(k, 0), ny - 1) * NX);
      for (let i = 0; i < NX; i++) ara[j * NX + i] = cr(v[s[0] + i], v[s[1] + i], v[s[2] + i], v[s[3] + i], t); }
    for (let j = 0; j < M; j++) for (let i = 0; i < N; i++) { const x = (i / INCE) | 0, t = i / INCE - x, b = j * NX; o[j * N + i] = cr(ara[b + ((x + NX - 1) % NX)], ara[b + x], ara[b + ((x + 1) % NX)], ara[b + ((x + 2) % NX)], t); }
    return (B[f] = { o, N, M, dag, ny });
  }
  const iki = (o, N, M, adim, lo, la) => { // iki doğrusal ara değer
    const y = Math.min(Math.max((90 - la) / adim, 0), M - 1.001), x = (((lo % 360) + 360) % 360) / adim, j = y | 0, i = (x | 0) % N, t = y - j, u = x - (x | 0), k = (i + 1) % N, p = j * N, q = p + N;
    return (1 - t) * ((1 - u) * o[p + i] + u * o[p + k]) + t * ((1 - u) * o[q + i] + u * o[q + k]);
  };
  const deger = (A, lo, la) => iki(A.o, A.N, A.M, 2.5 / INCE, lo, la);
  // haftanın normali: belgede ilk ve son hafta 5° ızgarada; aradakiler arasına oturur. Yoksa null (eski belge)
  function normal(D, i, f) {
    if (!D.normal) return null; const [z, a] = D.normal.kod[f], H = D.normal.hafta && D.normal.hafta[f];
    if (H && H[i]) { const o = Float32Array.from(coz(H[i]), (x) => z + a * x); return (lo, la) => iki(o, 72, 19, 5, lo, la); } // en soğuk günün normali haftanın gün sayısına bağlı: her haftanınki ayrı gelir
    const p = coz(D.normal.ilk[f]), q = coz(D.normal.son[f]), t = D.weeks.length > 1 ? i / (D.weeks.length - 1) : 0;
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
  const fmtKm = (k) => String(Math.round(k / 50) * 50).replace(/(\d)(\d{3})$/, "$1.$2");
  const isaretli = (v, n = 0) => (+v.toFixed(n) < 0 ? "−" : "+") + Math.abs(v).toFixed(n).replace(".", ",");
  // gerçek değer (normal + sapma) işlevi
  function gercek(D, i, f) { const N = normal(D, i, f); if (!N) return null; const A = alan(D.weeks[i], f), k = D.olcek[f]; return (lo, la) => N(lo, la) + deger(A, lo, la) * k; }
  const KM = (la, lo) => { const s = Math.sin(((la - 41) * RAD) / 2) ** 2 + Math.cos(41 * RAD) * Math.cos(la * RAD) * Math.sin(((lo - 29) * RAD) / 2) ** 2; return 12742 * Math.asin(Math.sqrt(s)); };
  // −8° ve altındaki havanın İstanbul'a en kısa uzaklığı. Çevresi de soğuk olmayan tek nokta sayılmaz; yüksek dağ ve etekleri de sayılmaz, orada 1500 metre yerin altındadır
  const uzakSakli = new Map();
  function uzak(D, i, olagan) {
    const a = [kimlik(D), i, !!olagan].join("|"); if (uzakSakli.has(a)) return uzakSakli.get(a);
    const V = olagan ? normal(D, i, SN(D)) : gercek(D, i, SF(D.weeks[i])); if (!V) return null;
    const A = alan(D.weeks[i], "t850"), dag = (lo, la) => { for (let a = -5; a <= 5; a += 2.5) for (let b = -5; b <= 5; b += 2.5) if (iki(A.dag, NX, A.ny, 2.5, lo + b, la + a) > 0.3) return true; return false; }, soguk = (lo, la) => V(lo, la) <= -8; let en = null;
    if (soguk(29, 41)) en = { km: 0, la: 41, lo: 29, yer: "İstanbul" };
    else for (let la = 30; la <= 84; la++) for (let lo = -60; lo <= 95; lo++) { const km = KM(la, lo); if ((en && km >= en.km) || !soguk(lo, la) || dag(lo, la)) continue; if ([[2, 0], [-2, 0], [0, 2], [0, -2]].filter(([x, y]) => soguk(lo + x, la + y)).length < 3) continue; en = { km, la, lo }; }
    if (en && en.km) { let d = Infinity; for (const [ad, la, lo] of YERLER) { const u = Math.hypot(la - en.la, (lo - en.lo) * Math.cos(la * RAD)); if (u < d) { d = u; en.yer = ad; } } if (d > 9) en.yer = null; }
    if (uzakSakli.size > 40) uzakSakli.clear(); uzakSakli.set(a, en); return en;
  }
  // yüksek basınç bize doğru nereye kadar uzanıyor: merkeze bağlı, en çok 9 hPa düşük alanın İstanbul'a en yakın noktası
  function kol(V, la, lo, v) {
    const e = Math.max(1019, v - 9), gor = new Set(), L = [[Math.round(la / 2) * 2, Math.round(lo / 2) * 2]]; let en = null, d0 = KM(la, lo);
    while (L.length) { const [a, o] = L.pop(), k = a + "," + o; if (gor.has(k) || a < 24 || a > 76 || o < -70 || o > 100 || V(o, a) < e) continue; gor.add(k); const u = KM(a, o); if (!en || u < en[2]) en = [a, o, u]; L.push([a + 2, o], [a - 2, o], [a, o + 2], [a, o - 2]); }
    return en && en[2] < d0 - 500 ? en : null;
  }
  // İstanbul'un batısında ve doğusunda ne var: −1 oluk, 1 sırt, 0 belirgin değil
  function yan(D, i) {
    const V = gercek(D, i, "z500"), N = normal(D, i, "z500"), H = N(29, 41);
    return [[16, 27, 34, 46], [31, 42, 38, 52]].map(([a, b, c, d]) => { let e = 0, o = 0, n = 0; for (let lo = a; lo <= b; lo++) for (let la = c; la <= d; la++) { const v = V(lo, la) >= H, u = N(lo, la) >= H; n++; if (v && !u) e++; if (!v && u) o++; } return Math.max(e, o) < 0.12 * n ? 0 : e > o ? 1 : -1; });
  }
  // hafta ortası 11 günden uzaksa: kesin yol, merkez ve uzaklık geçmişte tutmadı; yalnız üyelerin en az dörtte üçünün aynı yönü gösterdiği yerler çizilir
  const erken = (hafta) => hafta.erken ?? ((hafta.yorum || {}).istanbul || "").startsWith("Kar için hüküm");
  // kar soğuğu haritasının alanı: haftanın en soğuk günü (kar 1–3 günlük soğukla gelir). Uzak haftada yalnız olağanı vardır
  const SF = (hafta) => (hafta.alan.tmin ? "tmin" : "t850"), SN = (D) => (D.normal && D.normal.kod.tmin ? "tmin" : "t850");
  function uzlasma(hafta, f) { if (!hafta.alan[f].uz) return () => 1; const ub = coz(hafta.alan[f].uz, Uint8Array), uy = ((alan(hafta, f).ny + 1) / 2) | 0, uz = new Float32Array(72 * uy); for (let n = 0; n < uz.length; n++) uz[n] = (ub[n >> 3] >> (7 - (n & 7))) & 1; return (lo, la) => iki(uz, 72, uy, 5, lo, la); }
  // uzak haftada dört harita da aynı ölçütle boyanır: o hava senaryolarda olağanın kaç katı sıklıkta (analysis/egilim.py, soguk_yon.py; 80–20K, 5°)
  const kat5 = (d) => { const a = coz(d, Uint8Array); return (lo, la) => (la < 30 || la > 80 ? 1 : iki(a, 72, 13, 5, lo, la + 10) / 50); };
  function yonler(hafta, f) { const e = hafta.eg; if (!e || !hafta.yon) return null; const a = f === "t850" ? kat5(hafta.yon.d) : kat5(e[f].alt), u = kat5(e[f].ust); return [a, u, (lo, la) => { const x = a(lo, la), y = u(lo, la); return x >= 1.3 && x > 1.15 * y ? -1 : y >= 1.3 && y > 1.15 * x ? 1 : 0; }]; } // iki yan başa başsa boyanmaz; kartların kuralı da budur (app.js yanBul)
  // uzak haftada kar soğuğunun nereye indiği: haftanın en soğuk gününde −8° ve altını gören senaryo payı (analysis/anomali.py kar_sogugu; 80–20K, 2,5°)
  const pay8 = (hafta) => { if (!hafta.kar8) return null; const a = coz(hafta.kar8.d, Uint8Array); return (lo, la) => (la < 20 || la > 80 ? 0 : iki(a, 144, 25, 2.5, lo, la + 10) / 100); };
  const PAYRENK = { acik: ["#2f74d0", "#7fb0ec", "#cfe2f7", "#f2f1ed"], koyu: ["#4f97f0", "#2c5f9e", "#22384f", "#2b2e34"] }, PAYK = [0.5, 0.25, 0.1], payKat = (v) => { const k = PAYK.findIndex((x) => v >= x); return k < 0 ? 3 : k; };
  const DIS = (la) => la < 30 || la > 80; // eğilim hesabının dışı
  // noktadaki eğilim: −1 alt yan (soğuk, oluk, alçak) olağandan sık, 1 üst yan, 0 belli değil
  function egilim(D, i, f, lo, la) { const y = yonler(D.weeks[i], f); return y ? y[2](lo, la) : 0; }
  const EGAD = { t850: ["Soğuk", "Ilık"], z500: ["OLUK", "SIRT"], msl: ["Alçak", "Yüksek"] };
  const EGRENK = { t850: (t) => [YONRENK[t][1], FARK[t][FARK[t].length - 2]], z500: (t) => YOL.dil[t], msl: (t) => [BASINC[t][0], BASINC[t][BASINC[t].length - 1]] };
  // soğuğun yönü: üyelerde soğuğun olağanın kaç katı sıklıkta girdiği (analysis/soguk_yon.py; 80–20K, 5°)
  const YONRENK = { acik: ["#2f6fcf", "#8db9ee", "#f7dcc0"], koyu: ["#4d8fe8", "#2c5a94", "#4a3a2a"] };
  const koyuMavi = (hafta) => !(hafta.vade > 17); // daha uzakta koyu yer açık maviden sık soğumadı: tek ton
  const cizili = new Map();
  function ciz(tuval, svg, D, i, tur, g, koyu) {
    const hafta = D.weeks[i], f = tur === "g850" ? SF(hafta) : tur, { w, h, ileri, geri } = G[g], W = w * K, H = h * K, { P, T } = izgara(g), er = erken(hafta), A = alan(hafta, er ? "t850" : f), tema = koyu ? "koyu" : "acik", C = CIZGI[tema], dunya = g === "dunya";
    const p8 = er && tur === "g850" ? pay8(hafta) : null; const hex = (c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16)), gri = hex(koyu ? "#45484e" : "#c9c8c4"), V = er ? null : gercek(D, i, f), I = ileri(29, 41), NR = tur === "z500" ? normal(D, i, f) : null, zI = NR ? NR(29, 41) : V ? V(29, 41) : 0, dil = YOL.dil[tema].map((c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16)));
    const Z = { g850: BOLGE, z500: YOL, msl: BASINC }[tur], rgb = (Z || { [tema]: FARK[tema] })[tema].map(hex), bos0 = hex(koyu ? "#2b2e34" : "#f2f1ed");
    const uz = er ? null : uzlasma(hafta, f), er2 = er && tur !== "g850" ? EGRENK[f](tema).map(hex) : null, yy = er ? yonler(hafta, tur === "g850" ? "t850" : f) : null, yr3 = YONRENK[tema].map(hex), pr = PAYRENK[tema].map(hex), tara = hex(koyu ? "#3d4148" : "#dcdbd6");
    tuval.width = W; tuval.height = H;
    const cx = tuval.getContext("2d"), im = cx.createImageData(W, H), px = im.data;
    const anh = [kimlik(D), i, tur, g, tema].join("|"), sakli = cizili.get(anh); // çizilmiş zemin saklanır: haftalar ve düğmeler arasında gidip gelirken yeniden hesaplanmaz
    if (!sakli) for (let n = 0; n < T.length; n++) {
      const lo = P[2 * n], la = P[2 * n + 1], m = 4 * n, dag = (f === "t850" || f === "tmin") && iki(A.dag, NX, A.ny, 2.5, lo, la) > 0.5; let c, s = 0;
      if (er) { const q = yy ? yy[2](lo, la) : 0, X = n % W, Y = (n / W) | 0; if (dag) c = gri; else if (p8 ? la < 20 || la > 80 : DIS(la)) c = (X + Y) % (5 * K) < K ? tara : bos0; else if (p8) c = pr[payKat(p8(lo, la))]; else if (er2) c = q ? er2[q < 0 ? 0 : 1] : bos0; else { const v = yy ? yy[0](lo, la) : 1; c = q < 0 ? yr3[v >= 1.7 && koyuMavi(hafta) ? 0 : 1] : v <= 0.6 ? yr3[2] : bos0; } } else if (dag) c = gri; else if (Z) if (la < 1 && dunya) c = bos0; else { const v = V(lo, la) - (NR ? zI : 0), n = NR ? NR(lo, la) - zI : v; c = v < 0 && n >= 0 && NR ? dil[0] : v >= 0 && n < 0 && NR ? dil[1] : rgb[kat(v, Z.e)]; }
      else { c = rgb[basamak(deger(A, lo, la) * D.olcek[f])]; s = 0.62 * (1 - Math.min(1, Math.max(0, uz(lo, la) * 1.6 - 0.3))); } // soluk: üyeler uzlaşmıyor
      const t = T[n] / 255, k = koyu ? 0.78 + 0.22 * t : 1 - 0.08 * t; // kara denizden ayrılır
      for (let q = 0; q < 3; q++) px[m + q] = (c[q] + (bos0[q] - c[q]) * s) * k; px[m + 3] = 255;
    }
    if (!sakli) { cizili.set(anh, im); if (cizili.size > 6) cizili.delete(cizili.keys().next().value); }
    cx.putImageData(sakli || im, 0, 0);
    const dolu = [], ic = (x, y, p = 14) => x > p && x < w - p && y > p && y < h - p;
    const bos = (x, y, a, b) => !dolu.some((q) => Math.abs(q[0] - x) < q[2] + a && Math.abs(q[1] - y) < q[3] + b), al = (x, y, a, b) => dolu.push([x, y, a, b]);
    const kasali = (d, renk, kal, ek = "", uc = "round") => `<path d="${d}" fill="none" stroke="${C.kasa}" stroke-width="${kal + 2.6}" stroke-linejoin="round" stroke-linecap="${uc}" stroke-opacity=".9"/><path d="${d}" fill="none" stroke="${renk}" stroke-width="${kal}" stroke-linejoin="round" stroke-linecap="${uc}" ${ek}/>`;
    const yazi = (x, y, b, t, renk = C.ink, ek = "") => `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" font-size="${b}" fill="${renk}" ${ek}>${t}</text>`;
    // etiket: dolu hap, içinde yazı. Sığmazsa çevrede boş yer arar
    const hap = (x, y, t, zemin, renk, ara = 0, b = 13.5) => {
      const a = t.length * b * 0.29 + 9, y2 = b * 0.78; let en = null; x = Math.min(Math.max(x, a + 6), w - a - 6); y = Math.min(Math.max(y, y2 + 6), h - y2 - 6); // kenara taşan ad silinmez, içeri alınır
      for (let dx = -ara; dx <= ara; dx += 6) for (let dy = -ara; dy <= ara; dy += 6) { const u = Math.hypot(dx, dy); if ((en && en[0] <= u) || x + dx < a + 5 || x + dx > w - a - 5 || y + dy < y2 + 5 || y + dy > h - y2 - 5 || !bos(x + dx, y + dy, a, y2)) continue; en = [u, x + dx, y + dy]; }
      if (!en) return; al(en[1], en[2], a + 2, y2 + 2);
      yz += `<rect x="${(en[1] - a).toFixed(1)}" y="${(en[2] - y2).toFixed(1)}" width="${(2 * a).toFixed(1)}" height="${(2 * y2).toFixed(1)}" rx="${y2.toFixed(1)}" fill="${zemin}" stroke="${C.kasa}" stroke-width="1.6" paint-order="stroke"/>` + yazi(en[1], en[2] + b * 0.35, b, t, renk, 'stroke="none"');
    };
    let merkez = [], alt = "", ust = "", yz = "", sonra = () => {}; const derece = (v) => `${isaretli(v, 0).replace("+", "")}°`;
    // İstanbul'un adı oklar yerleştikten sonra, boş kalan yakın yere yazılır
    const istYaz = () => { if (!dunya) hap(I[0] + 48, I[1] + 15, tur === "g850" && !er ? `İstanbul ${derece(f === "tmin" || !hafta.ist850 ? zI : hafta.ist850.ort)}` : "İstanbul", C.ink, C.kasa, 96); };
    al(I[0], I[1], 7, 7);
    const agi = (a) => { const nx = w / a + 1, ny = Math.floor(h / a) + 1, z = new Float32Array(nx * ny); for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const [lo, la] = geri(x * a, y * a); z[y * nx + x] = V(lo, la); } return [z, nx, ny]; };
    const uzanti = (q0, q1, renk, kal) => { if (Math.hypot(q1[0] - q0[0], q1[1] - q0[1]) < 2.4 * kal) return; /* sapı ucundan kısa ok ters döner */ const e = Math.atan2(q1[1] - q0[1], q1[0] - q0[0]), B = 2 * kal, X = q1[0] - B * 0.8 * Math.cos(e), Y = q1[1] - B * 0.8 * Math.sin(e);
      for (let t = 0; t <= 1; t += 0.2) al(q0[0] + t * (q1[0] - q0[0]), q0[1] + t * (q1[1] - q0[1]), kal * 0.7, kal * 0.7);
      ust += kasali(`M${q0[0].toFixed(1)} ${q0[1].toFixed(1)}L${X.toFixed(1)} ${Y.toFixed(1)}`, renk, kal, "", "butt") + `<path d="${M([q1, [X + B * 0.62 * Math.cos(e + 1.57), Y + B * 0.62 * Math.sin(e + 1.57)], [X + B * 0.62 * Math.cos(e - 1.57), Y + B * 0.62 * Math.sin(e - 1.57)]])}Z" fill="${renk}" stroke="${C.kasa}" stroke-width="1.3" stroke-linejoin="round" paint-order="stroke"/>`; };
    // Türkiye'ye gelen hava: tek ok
    const dagsiz = (L) => L.flatMap((p) => { const o = []; let k = []; for (const q of p) { const [a, b] = geri(q[0], q[1]); if (iki(A.dag, NX, A.ny, 2.5, a, b) > 0.5) { if (k.length > 4) o.push(k); k = []; } else k.push(q); } if (k.length > 4) o.push(k); return o; }); // yüksek dağda 850 hPa yerin altındadır
    const kirp = (q, d) => { const p = q.map((x) => [...x]); while (p.length > 1) { const a = p[p.length - 2], b = p[p.length - 1], u = Math.hypot(b[0] - a[0], b[1] - a[1]); if (u > d + 0.5) { p[p.length - 1] = [a[0] + (b[0] - a[0]) * (1 - d / u), a[1] + (b[1] - a[1]) * (1 - d / u)]; return p; } d -= u; p.pop(); } return p; }; // yolu sonundan d kadar kısaltır
    const okCiz = () => { const gl = hafta.gelen; if (dunya || !gl || !gl.ad || gl.pay < 0.6) return istYaz();
      let MK = merkez; const kal = 7, q0 = gl.p.map(([la, lo]) => ileri(lo, la)); if (q0.some((x) => !x)) return istYaz();
      let q = kirp(q0, 8 + 2.2 * kal); if (MK.length) { q = q.flatMap((p, k) => (k ? Array.from({ length: 6 }, (_, t) => [q[k - 1][0] + ((t + 1) / 6) * (p[0] - q[k - 1][0]), q[k - 1][1] + ((t + 1) / 6) * (p[1] - q[k - 1][1])]) : [p])); let s = 0; q.forEach((p, k) => { if (MK.some((c) => Math.hypot(c[0] - p[0], c[1] - p[1]) < 20)) s = k + 1; }); const [kx, ky] = q[Math.min(s, q.length - 1)]; q = q.slice(s); if (q.length < 2 || Math.hypot(q.at(-1)[0] - q[0][0], q.at(-1)[1] - q[0][1]) < 14) { istYaz(); return hap(kx, ky + 26, gl.c < 0 ? "Soğuk geliyor" : gl.c > 0 ? "Ilık geliyor" : "Gelen hava", gl.c < 0 ? C.soguk : gl.c > 0 ? C.ilik : C.ink, C.kasa, 78); } } // ok basınç merkezinin üstünden geçmez
      const n = q.length; if (n < 2) return istYaz(); // ucu İstanbul işaretinin hemen önünde biter
      const u = Math.atan2(q[n - 1][1] - q[n - 2][1], q[n - 1][0] - q[n - 2][0]), [x1, y1] = q[n - 1], r = gl.c < 0 ? C.soguk : gl.c > 0 ? C.ilik : C.ink, B = 2.2 * kal;
      for (const [x, y] of q) al(x, y, 8, 8);
      ust += kasali(yumusak(q), r, kal, "", "butt") + `<path d="${M([[x1 + B * Math.cos(u), y1 + B * Math.sin(u)], [x1 + B * 0.95 * Math.cos(u + 2), y1 + B * 0.95 * Math.sin(u + 2)], [x1 + B * 0.95 * Math.cos(u - 2), y1 + B * 0.95 * Math.sin(u - 2)]])}Z" fill="${r}" stroke="${C.kasa}" stroke-width="1.3" stroke-linejoin="round" paint-order="stroke"/>`;
      for (let t = 0.25; t <= 1; t += 0.25) al(q[n - 2][0] + t * (x1 - q[n - 2][0]), q[n - 2][1] + t * (y1 - q[n - 2][1]), 9, 9);
      istYaz(); const [x, y] = q[Math.min(1, n - 1)]; hap(x, y + 18, gl.c < 0 ? "Soğuk geliyor" : gl.c > 0 ? "Ilık geliyor" : "Gelen hava", r, C.kasa, 78);
    };
    if (er) {
      if (tur === "g850") { // kesikli: yılın bu haftasındaki olağan yer; düz: senaryoların yarısında bu haftanın yeri
        const N = normal(D, i, SN(D)), nx = w / 4 + 1, ny = Math.floor(h / 4) + 1, z = new Float32Array(nx * ny); for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const [lo, la] = geri(x * 4, y * 4); z[y * nx + x] = N(lo, la); }
        const L = dagsiz(esdeger(z, nx, ny, 4, -8 + 1e-3)).filter((p) => p.length > 9); alt += kasali(L.map((p) => yumusak(p.filter((_, k) => k % 3 === 0 || k === p.length - 1))).join(""), p8 ? (koyu ? "#c3c8d1" : "#4b505a") : C.ink, dunya ? 1.2 : p8 ? 1.8 : 2.4, 'stroke-dasharray="6 5"', "butt");
        let L8 = []; if (p8) { for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const [lo, la] = geri(x * 4, y * 4); z[y * nx + x] = la > 80 ? 1 : p8(lo, la); } L8 = dagsiz(esdeger(z, nx, ny, 4, 0.5)).filter((p) => p.length > 9); alt += kasali(L8.map((p) => yumusak(p.filter((_, k) => k % 3 === 0 || k === p.length - 1))).join(""), C.ink, dunya ? 1.6 : hafta.vade > 24 ? 1.8 : 3); } // 24. günden sonra yeri takvimden iyi bilinmedi: çizgi ince
        const Y = hafta.yon, ad = [], kisaAd = (r) => D.yon_bolge[r][0].replace(/ ve Marmara| çevresi/, ''); // en çok üç yer: önce bizimki, sonra en belirginler
        if (Y && !dunya) for (const [r, yol] of [...Y.ok].sort((a, b) => !b[0] - !a[0] || Y.b[b[0]][2] - Y.b[a[0]][2]).slice(0, 3)) { const [n, , k] = Y.b[r], q = kirp(yol.map(([la, lo]) => ileri(lo, la)).filter(Boolean), 2.1 * 9); if (q.length < 3) { const [a, b] = ileri(D.yon_bolge[r][3], D.yon_bolge[r][2]); ad.push([a, b, `${kisaAd(r)} ${n}/${Y.n}`]); continue; } const kal = 9, m = q.length, u = Math.atan2(q[m - 1][1] - q[m - 2][1], q[m - 1][0] - q[m - 2][0]), [x1, y1] = q[m - 1], B = 2.1 * kal;
          for (let j = 1; j < m; j++) for (let t = 0; t <= 1; t += 0.25) al(q[j - 1][0] + t * (q[j][0] - q[j - 1][0]), q[j - 1][1] + t * (q[j][1] - q[j - 1][1]), 7, 7);
          ust += kasali(yumusak(q), C.soguk, kal, "", "butt") + `<path d="${M([[x1 + B * Math.cos(u), y1 + B * Math.sin(u)], [x1 + B * 0.95 * Math.cos(u + 2), y1 + B * 0.95 * Math.sin(u + 2)], [x1 + B * 0.95 * Math.cos(u - 2), y1 + B * 0.95 * Math.sin(u - 2)]])}Z" fill="${C.soguk}" stroke="${C.kasa}" stroke-width="1.3" stroke-linejoin="round" paint-order="stroke"/>`;
          al(x1 + 0.4 * B * Math.cos(u), y1 + 0.4 * B * Math.sin(u), 1.1 * B, 1.1 * B); ad.push([x1 + 30 * Math.cos(u), y1 + 30 * Math.sin(u), `${kisaAd(r)} ${n}/${Y.n}`]); }
        istYaz(); for (const [x, y, t] of ad) hap(x, y, t, C.soguk, C.kasa, 54, 12.5);
        if (!dunya && L.length) { const p = L.sort((a, b) => b.length - a.length)[0], q = p[Math.floor(p.length * 0.75)]; for (const [x, y] of p) al(x, y, 2, 2); if (!p8) hap(q[0], q[1] - 16, "Olağan sınır, −8°", C.kasa, C.ink, 70, 11.5); else { const b = L8.map((c) => c.filter(([x, y]) => ic(x, y, 60))).sort((a, b) => b.length - a.length)[0], e = b && b[Math.floor(b.length * 0.6)]; if (e) hap(e[0], e[1] - 16, hafta.vade > 24 ? "Tahmini −8°, zayıf" : "Bu hafta −8°", C.ink, C.kasa, 80, 12.5); const o = p.filter(([x, y]) => ic(x, y, 60) && (!b || Math.min(...b.map((c) => Math.hypot(c[0] - x, c[1] - y))) > 26)), m = o[Math.floor(o.length * 0.5)]; if (m) hap(m[0], m[1] + 15, "Olağan yeri", C.kasa, C.ink, 24, 11.5); } }
      } else { istYaz();
        const a = 4, nx = Math.floor(w / a) + 1, ny = Math.floor(h / a) + 1, tip = new Int8Array(nx * ny), gor = new Uint8Array(nx * ny), B2 = []; for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const [lo, la] = geri(x * a, y * a); if (yy) tip[y * nx + x] = yy[2](lo, la); }
        for (let n = 0; n < tip.length; n++) { if (!tip[n] || gor[n]) continue; const L = [n], B = []; gor[n] = 1; while (L.length) { const k = L.pop(), x = k % nx, y = (k / nx) | 0; B.push([x * a, y * a]); for (const [i2, j2] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const X = x + i2, Y = y + j2, m = Y * nx + X; if (X < 0 || Y < 0 || X >= nx || Y >= ny || gor[m] || tip[m] !== tip[n]) continue; gor[m] = 1; L.push(m); } } if (B.length > (dunya ? 50 : 110)) B2.push([B, tip[n]]); }
        for (const [B, t] of B2.sort((p, q) => q[0].length - p[0].length).slice(0, 7)) { const ox = B.reduce((s, q) => s + q[0], 0) / B.length, oy = B.reduce((s, q) => s + q[1], 0) / B.length, dis = (q) => [[-28, 0], [28, 0], [-16, 0], [16, 0], [0, -10], [0, 10]].filter(([i2, j2]) => { const X = Math.round((q[0] + i2) / a), Y = Math.round((q[1] + j2) / a); return X >= 0 && Y >= 0 && X < nx && Y < ny && tip[Y * nx + X] !== t; }).length, pu = (q) => Math.hypot(q[0] - ox, q[1] - oy) + 25 * dis(q) + (ic(q[0], q[1], 26) ? 0 : 60) + (bos(q[0], q[1], 28, 12) ? 0 : 250); let en = null; for (const q of B) { const s = pu(q); if (!en || s < en[1]) en = [q, s]; } const [x, y] = en[0]; // ad kendi renginin içinde durur
          hap(x, y, EGAD[f][t < 0 ? 0 : 1], f === "z500" ? (t < 0 ? C.soguk : C.sirt) : f === "msl" ? (t < 0 ? C.alcak : C.sirt) : t < 0 ? C.soguk : C.ilik, C.kasa, 36, dunya ? 11 : 13.5); }
      }
    } else if (tur === "g850" && V) {
      const [z, nx, ny] = agi(4), L = dagsiz(esdeger(z, nx, ny, 4, -8 + 1e-3)).filter((p) => p.length > 9);
      alt += kasali(L.map(M).join(""), C.ink, dunya ? 1.2 : 2);
      const u = uzak(D, i);
      if (u && u.km && !dunya) {
        const p = ileri(u.lo, u.la); if (p) { const X = p[0] - I[0], Y = p[1] - I[1], n = Math.hypot(X, Y);
          ust += kasali(`M${I[0]} ${I[1]}L${p[0].toFixed(1)} ${p[1].toFixed(1)}`, C.ink, 2.2, 'stroke-dasharray="1 5.5"') + `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="4.5" fill="${C.soguk}" stroke="${C.kasa}" stroke-width="2"/>`;
          for (let t = 0.1; t < 1; t += 0.05) al(I[0] + X * t, I[1] + Y * t, 3, 3);
          sonra = () => { if (n > 45) hap(I[0] + X * 0.55, I[1] + Y * 0.55, `${fmtKm(u.km)} km`, C.kasa, C.ink, 30, 15); }; dolu.pop(); }
      }
      okCiz(); const nk = dolu.filter((q) => q[2] === 3); dolu.splice(0, dolu.length, ...dolu.filter((q) => q[2] !== 3)); sonra(); dolu.push(...nk); // uzaklık etiketi kendi çizgisinin üstüne oturur
      if (!dunya && u) { // soğuk bölgenin adı: görünen koyu mavinin bize yakın, ama kenarından içeride bir yeri
        let en = null; for (let y = 3; y < ny - 3; y++) for (let x = 8; x < nx - 8; x++) if (z[y * nx + x] <= -8 && [[-4, 0], [4, 0], [0, -4], [0, 4], [0, 2]].every(([a, b]) => { const v = z[(y + b) * nx + x + a]; return v === undefined || v <= -8; })) { const d = Math.hypot(4 * x - I[0], 4 * y - I[1]); if ((!en || d < en[0]) && bos(4 * x, 4 * y, 48, 11)) en = [d, 4 * x, 4 * y]; }
        if (en) hap(en[1], en[2], "Kar soğuğu", C.soguk, C.kasa, 30);
      }
      if (!dunya) for (const [ad, la, lo] of SEHIR) { const [x, y] = ileri(lo, la); if (!ic(x, y, 26) || !bos(x, y, 22, 13)) continue; al(x, y, 24, 14); yz += yazi(x, y + 2, 16, derece(V(lo, la))) + yazi(x, y + 14, 11, ad, C.ink, 'style="font-weight:600"'); }
    }
    if (tur === "t850" && !er) {
      okCiz(); let say = 0; // en belirgin soğuk ve ılık yerler: yazı aynı kütlenin içinde kayabilir
      for (const [la, lo, v] of [...hafta.alan[f].merkez].sort((a, b) => Math.abs(b[2]) - Math.abs(a[2]))) {
        const p = ileri(lo, la); if (!p || Math.abs(v) < 2 || (dunya && la < 15) || say >= (dunya ? 8 : 5)) continue; let en = null; const a = 27, b = 16;
        for (let dx = -40; dx <= 40; dx += 8) for (let dy = -40; dy <= 40; dy += 8) { const u = Math.hypot(dx, dy), x = p[0] + dx, y = p[1] + dy; if (u > (dunya ? 18 : 42) || !ic(x, y, 30) || !bos(x, y, a, b) || (en && en[0] <= u)) continue; const q = geri(x, y); if ((deger(A, q[0], q[1]) * D.olcek[f]) / v >= 0.6) en = [u, x, y]; }
        if (!en) continue; const [, x, y] = en; al(x, y, a, b); say++;
        yz += yazi(x, y + 1, dunya ? 14 : 18, `${Math.abs(v).toFixed(0)}°`) + yazi(x, y + (dunya ? 13 : 15), dunya ? 12 : 13.5, v < 0 ? "soğuk" : "ılık");
      }
    }
    if (tur === "z500" && V && !er) { // iki eş yükseklik çizgisi: kesikli olağan yol İstanbul'dan geçer, kalın çizgi bu haftanın yoludur
      const a = 4, [z, nx, ny] = agi(a), zn = new Float32Array(nx * ny); for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const [lo, la] = geri(x * a, y * a); zn[y * nx + x] = NR(lo, la); }
      const uzunluk = (p) => p.reduce((t, q, k) => (k ? t + Math.hypot(q[0] - p[k - 1][0], q[1] - p[k - 1][1]) : 0), 0), sik = (p) => p.filter((_, k) => k % 2 === 0 || k === p.length - 1);
      for (const p of esdeger(zn, nx, ny, a, zI + 1e-3)) if (uzunluk(p) > 60) alt += kasali(yumusak(sik(p)), C.ink, dunya ? 1.2 : 2.2, `stroke-dasharray="${dunya ? "3 3" : "6 5"}"`, "butt");
      const kal = dunya ? 3 : 7; for (const q0 of esdeger(z, nx, ny, a, zI + 1e-3)) {
        if (uzunluk(q0) < (dunya ? 40 : 90)) continue; let p = q0; const n = p.length, m = Math.min(n - 2, n >> 1), dx = p[m + 1][0] - p[m][0], dy = p[m + 1][1] - p[m][1], u = Math.hypot(dx, dy) || 1, q = geri(p[m][0] + (dy / u) * 6, p[m][1] - (dx / u) * 6);
        if (V(q[0], q[1]) > zI) p = [...p].reverse(); // kuzey yarımkürede hava, alçağı solunda bırakarak akar
        alt += kasali(yumusak(sik(p)), C.ink, kal);
        let yol = 0; for (let k = 1; k < n - 2; k++) { yol += Math.hypot(p[k][0] - p[k - 1][0], p[k][1] - p[k - 1][1]); if (yol < (dunya ? 26 : 30)) continue; yol = 0; const e = Math.atan2(p[k + 1][1] - p[k - 1][1], p[k + 1][0] - p[k - 1][0]), B = dunya ? 1.7 : 3.2; alt += `<path d="${M([[p[k][0] - B * Math.cos(e - 0.9), p[k][1] - B * Math.sin(e - 0.9)], p[k], [p[k][0] - B * Math.cos(e + 0.9), p[k][1] - B * Math.sin(e + 0.9)]])}" fill="none" stroke="${C.kasa}" stroke-width="${dunya ? 1 : 1.9}" stroke-linecap="round" stroke-linejoin="round"/>`; }
      }
      // yolun olağandan en çok ayrıldığı boylamlar: ok olağan yoldan bu haftanın yoluna gider
      const enlem = (F, lo) => { for (let la = 76; la > 20; la -= 0.5) if (F(lo, la) >= zI) return la; return 20; }, S = [];
      for (let lo = dunya ? -168 : -30; lo <= (dunya ? 188 : 70); lo += 2) { const l0 = enlem(NR, lo), l1 = enlem(V, lo); S.push([lo, l0, l1, l1 - l0]); }
      const arada = !dunya && ((hafta.yorum || {}).maddeler || []).some((m) => m.ad === "Türkiye ve Balkanlar" && m.t.startsWith("Oluk ya da")); // üzerimizde belirgin değilse ok İstanbul'un üstünden geçmez
      const sec = []; for (const q of [...S].sort((x, y) => Math.abs(y[3]) - Math.abs(x[3]))) { if (Math.abs(q[3]) < 3.5 || sec.length >= (dunya ? 6 : 3)) break; if (arada && Math.abs(q[0] - 29) < 10) continue; if (!dunya && [-5, 0, 5].some((k) => (q[3] > 0 ? V(q[0] + k, q[1] - 2.5) < zI : V(q[0] + k, q[1] + 2.5) >= zI))) continue; if (!dunya && sec.filter((k) => k[3] * q[3] > 0).length > 1) continue; if (sec.some((k) => Math.abs(k[0] - q[0]) < (dunya ? 32 : 22) && k[3] * q[3] > 0)) continue; const p = ileri(q[0], q[2]); if (p && ic(p[0], p[1], 22)) sec.push(q); }
      const tip = (n) => (z[n] < zI && zn[n] >= zI ? -1 : z[n] >= zI && zn[n] < zI ? 1 : 0);
      const icYer = (px, py, t, R) => { let en = null; for (let y = 2; y < ny - 2; y++) for (let x = 4; x < nx - 4; x++) { const X = 4 * x, Y = 4 * y, u = Math.hypot(X - px, Y - py); if (u > R || tip(y * nx + x) !== t || !ic(X, Y, 14)) continue; // ad kendi renginin içinde durur
        const dis = [[-7, 0], [7, 0], [-4, 0], [4, 0], [0, -2], [0, 2]].filter(([a2, b2]) => tip(Math.min(ny - 1, Math.max(0, y + b2)) * nx + Math.min(nx - 1, Math.max(0, x + a2))) !== t).length, s = u + 14 * dis + (bos(X, Y, dunya ? 20 : 27, 11) ? 0 : 250); if (!en || s < en[2]) en = [X, Y, s]; } return en; };
      const yr = []; for (const [lo, l0, l1, d] of sec) { const t = d > 0 ? 1 : -1, e = t > 0 ? C.sirt : C.soguk, A2 = ileri(lo, l0 - t * (dunya ? 1 : 1.5)), B2 = ileri(lo, l1 - t * 0.8); if (!A2 || !B2) continue; uzanti(A2, B2, e, dunya ? 4 : 9); yr.push([[(A2[0] + B2[0]) / 2, (A2[1] + B2[1]) / 2], t, e]); }
      const adl = []; istYaz(); for (const [q, t, e] of yr) { const k = icYer(q[0], q[1], t, dunya ? 45 : 120); if (k && !adl.some((p) => p[2] === t && Math.hypot(p[0] - k[0], p[1] - k[1]) < 75) && adl.push([k[0], k[1], t])) hap(k[0], k[1], t > 0 ? "SIRT" : "OLUK", e, C.kasa, 24, dunya ? 11 : 14); }
      if (!dunya) { // okun girmediği ama büyük renkli alanlar da adını taşır (kopmuş soğuk hava gibi)
        const gor = new Uint8Array(nx * ny);
        for (let n = 0; n < gor.length; n++) { const t = tip(n); if (!t || gor[n]) continue; const L = [n], B = []; gor[n] = 1; while (L.length) { const k = L.pop(), x = k % nx, y = (k / nx) | 0; B.push([x, y]); for (const [i2, j2] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const X = x + i2, Y = y + j2, m = Y * nx + X; if (X < 0 || Y < 0 || X >= nx || Y >= ny || gor[m] || tip(m) !== t) continue; gor[m] = 1; L.push(m); } }
          if (B.length < 70 || sec.some((q) => q[3] * t > 0 && ((p) => p && B.some(([x, y]) => Math.hypot(4 * x - p[0], 4 * y - p[1]) < 12))(ileri(q[0], (q[1] + q[2]) / 2)))) continue;
          const k = icYer((4 * B.reduce((a, q) => a + q[0], 0)) / B.length, (4 * B.reduce((a, q) => a + q[1], 0)) / B.length, t, 120); if (k && k[2] < 250) hap(k[0], k[1], t > 0 ? "SIRT" : "OLUK", t > 0 ? C.sirt : C.soguk, C.kasa, 24, 14); }
      }
      if (!dunya) { const say = [0, 0]; for (const [ad, sg, yer] of [["Soğuk taraf", 1, [[62, 35], [60, 15], [66, 25], [58, 45], [64, 0]]], ["Ilık taraf", 0, [[34, 6], [32, 0], [31, 12], [31, 38], [29, 30], [36, 0]]]]) for (const [la, lo] of yer) { const q = ileri(lo, la); if (say[sg] || !q || !ic(q[0], q[1], 46) || (V(lo, la) < zI) !== !!sg || !bos(q[0], q[1], 48, 14)) continue; say[sg] = 1; al(q[0], q[1], 42, 10); yz += yazi(q[0], q[1] + 5, 15, ad); } }
    }
    if (tur === "msl" && V && !er) {
      const [z, nx, ny] = agi(4); let lo = Infinity, hi = -Infinity; for (const v of z) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
      if (!dunya) for (let v = Math.ceil(lo / 5) * 5; v < hi; v += 5) alt += `<path d="${esdeger(z, nx, ny, 4, v + 1e-3).map(M).join("")}" fill="none" stroke="${C.ink}" stroke-opacity=".28" stroke-width=".9"/>`;
      const H = Object.fromEntries(((hafta.yorum || {}).maddeler || []).map((m) => [m.ad, m.d])), rk = (d) => (d === "+" ? C.iyi : d === "−" ? C.kotu : C.ink), im2 = (d) => (d === "+" ? "✓ " : d === "−" ? "✕ " : "");
      const UZ = Object.fromEntries(((hafta.yorum || {}).maddeler || []).map((m) => [m.ad, /uzanıyor/.test(m.t)])), BM = [...(hafta.basinc || [])].sort((a, b) => !!b[4] - !!a[4]), adli = [];
      const Y0 = [], kollar = []; // önce bütün merkezler kendi yerine konur; ok ve adlar sonra gelir
      for (const [la, lo2, v, t, ad] of BM) {
        const p = ileri(lo2, la), uza = !dunya && t === "Y" && UZ[ad]; if (!p || (dunya && !ad)) continue; const [x, y] = p, q = dunya ? 10 : 13, gorunur = ic(x, y, 12);
        if (gorunur && bos(x, y, 12, 12)) { al(x, y, q + 2, q + 2); Y0.push([x, y]); if (ad && !dunya) adli.push([x, y + 27, ad]);
          yz += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${q}" fill="${t === "Y" ? C.sirt : C.alcak}" stroke-width="2"/>` + yazi(x, y + (dunya ? 5 : 6), dunya ? 14 : 17, t, C.kasa, 'stroke="none"'); }
        if (uza) kollar.push([la, lo2, v, x, y, ad, gorunur]);
      }
      for (const [la, lo2, v, x, y, ad, gorunur] of kollar) { const y2 = kol(V, la, lo2, v); let q2 = y2 && ileri(y2[1], y2[0]); if (!q2) continue;
        const e = Math.atan2(q2[1] - y, q2[0] - x); let b = [x + 16 * Math.cos(e), y + 16 * Math.sin(e)]; const en = Y0.find((c) => Math.hypot(c[0] - q2[0], c[1] - q2[1]) < 22); if (en) q2 = [en[0] - 17 * Math.cos(e), en[1] - 17 * Math.sin(e)]; // ucu başka bir merkezin üstüne gelmez
        if (!gorunur) { if (!ic(q2[0], q2[1], 8)) continue; let t = 0; while (t < 1 && !ic(b[0] + t * (q2[0] - b[0]), b[1] + t * (q2[1] - b[1]), 3)) t += 0.01; b = [b[0] + t * (q2[0] - b[0]), b[1] + t * (q2[1] - b[1])]; adli.push([b[0], b[1] + 24, ad, "", x > w ? " →" : x < 0 ? " ←" : ""]); } // merkez görüntünün dışında: işareti taşınmaz, ok kenardan girer
        if (Math.hypot(q2[0] - b[0], q2[1] - b[1]) > 30) uzanti(b, q2, C.sirt, 7); }
      const az = hafta.azor || {}; for (const [ad, la, lo2] of [...(az.kenar ? [] : [["Azor yükseği", az.lat ?? 38, az.lon ?? -14]]), ["İzlanda alçağı", 64, -22], ["Sibirya yükseği", 50, 52]]) if (!dunya && H[ad] && H[ad] !== "·" && !adli.some((q) => q[2] === ad)) { const p = ileri(lo2, la); if (p && (ad[0] === "A" || ic(p[0], p[1], 5))) adli.push([p[0], p[1], ad, p[0] < 12 ? "← " : ""]); }
      for (const [x, y, ad, yn2 = "", yn3 = ""] of adli) hap(x, y, yn2 + im2(H[ad]) + ad + yn3, rk(H[ad]), C.kasa, 40, 12.5);
      merkez = Y0; okCiz();
    }
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = `<g fill="none" stroke="${C.sinir}" stroke-linejoin="round"><path d="${cizgi(g, "kiyi", MAP_DUNYA)}" stroke-opacity=".5" stroke-width="${dunya ? 0.6 : 0.9}"/>${dunya ? "" : `<path d="${cizgi(g, "sinir", MAP_SINIR)}" stroke-opacity=".16" stroke-width=".7"/>`}</g>${alt}<path d="${cizgi(g, "tr", MAP_TR)}" fill="none" stroke="${C.ink}" stroke-width="${dunya ? 1.1 : 1.8}" stroke-linejoin="round"/>${ust}<circle cx="${I[0]}" cy="${I[1]}" r="${dunya ? 3 : 5}" fill="${C.nokta}" stroke="${C.kasa}" stroke-width="2"/><g text-anchor="middle" font-weight="800" stroke="${C.kasa}" stroke-width="3.2" paint-order="stroke" stroke-linejoin="round">${yz}</g><g id="aim"></g>`;
  }
  // haritadaki noktanın (0–1 oranı) enlemi, boylamı, sapması ve gerçek değeri; imleç oraya konur
  function oku(svg, D, i, tur, g, fx, fy) {
    const f = tur === "g850" ? SF(D.weeks[i]) : tur;
    const { w, h, geri } = G[g], x = fx * w, y = fy * h, [lo, la] = geri(x, y), er = erken(D.weeks[i]), A = alan(D.weeks[i], er ? "t850" : f), dag = (f === "t850" || f === "tmin") && iki(A.dag, NX, A.ny, 2.5, lo, la) > 0.5, v = dag ? NaN : er ? 0 : deger(A, lo, la) * D.olcek[f], N = er ? null : normal(D, i, f), yy = er ? yonler(D.weeks[i], f) : null, im = svg.querySelector("#aim");
    if (im) im.innerHTML = `<circle cx="${x}" cy="${y}" r="7" fill="none" stroke="var(--bg)" stroke-width="5"/><circle cx="${x}" cy="${y}" r="7" fill="none" stroke="var(--ink)" stroke-width="2.2"/>`;
    return { lo: ((((lo + 180) % 360) + 360) % 360) - 180, la, v, eg: yy ? yy[2](lo, la) : er ? 0 : null, dis: er && DIS(la), kat: yy ? [yy[0](lo, la), yy[1](lo, la)] : null, pay: er && tur === "g850" && pay8(D.weeks[i]) && la >= 20 && la <= 80 ? pay8(D.weeks[i])(lo, la) : null, top: N && la >= 2 ? N(lo, la) + v : null };
  }
  return { ciz, oku, erken, egilim, EGRENK, YONRENK, PAYRENK, uzak, yan, gercek, fmtKm, G, ESIK, FARK, BOLGE, YOL, BASINC, CIZGI, YERLER };
})();
