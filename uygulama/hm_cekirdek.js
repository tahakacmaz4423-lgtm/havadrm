// Harita motoru (7I), çekirdek: izdüşüm, ızgara çözme, örnekleme, eş değer çizgileri, türetilen alanlar. Çizim yapmaz, hüküm vermez.
// Bütün katmanlar aynı düzleme taşınır: Lambert konformal konik (küre, ölçüt enlemleri 35° ve 65° K), birim km, y aşağı doğru artar.
const HMC = (() => {
  const RAD = Math.PI / 180, R = 6371.229, tan = (la) => Math.tan(Math.PI / 4 + (la * RAD) / 2);
  const L0 = 10, F1 = 35, F2 = 65, F0 = 50;
  const N = Math.log(Math.cos(F1 * RAD) / Math.cos(F2 * RAD)) / Math.log(tan(F2) / tan(F1)), F = (R * Math.cos(F1 * RAD) * tan(F1) ** N) / N, RO0 = F / tan(F0) ** N;
  const kay = (d) => { while (d > 180) d -= 360; while (d < -180) d += 360; return d; };
  const ileri = (lo, la) => { const r = F / tan(Math.max(-60, Math.min(89.9, la))) ** N, t = N * kay(lo - L0) * RAD; return [r * Math.sin(t), r * Math.cos(t) - RO0]; };
  const geri = (x, y) => { const Y = y + RO0, r = Math.hypot(x, Y); return [L0 + Math.atan2(x, Y) / RAD / N, r ? (2 * Math.atan((F / r) ** (1 / N)) - Math.PI / 2) / RAD : 90]; };
  // o noktada doğunun düzlemdeki açısı (radyan): rüzgâr yönü bununla döner
  const donus = (lo) => -N * kay(lo - L0) * RAD;
  const uzaklik = (lo1, la1, lo2, la2) => 2 * R * Math.asin(Math.min(1, Math.sqrt(Math.sin(((la2 - la1) * RAD) / 2) ** 2 + Math.cos(la1 * RAD) * Math.cos(la2 * RAD) * Math.sin(((lo2 - lo1) * RAD) / 2) ** 2)));

  // --- paket çözme ---
  // Paket: {sema: 1, iz, saat: [...], v}. Değer = tam sayı × ölçek + ekle; en büyük tam sayı "yok"tur. Ölçek, ekle ve ızgara katalogdadır.
  // Kare: önce alçak, sonra yüksek baytlar; tam sayılar soldaki ve üstteki komşudan farkın zigzagıdır.
  // Biçim 1: v base64, akış yalnız karelerdir. Biçim 2 (b: 2): v base85; karelerden sonra istenirse eksik maskesi, sonda 5 bayt künye [bol, kat, çarpan, bayrak, 2].
  // Künyenin anlamı havadrm/analysis/harita_paket.py içindedir; akışın boyu yalnız biçim 2'de tek sayıdır. deflate'in ilk baytı sabit olduğundan base64 "e", base85 "c" ile başlar.
  const A85 = (() => { const T = new Uint8Array(128).fill(255); [..."0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~"].forEach((c, i) => { T[c.charCodeAt(0)] = i; }); return T; })();
  function b85(s) {
    const n = s.length, tam = Math.ceil(n / 5), art = tam * 5 - n, o = new Uint8Array(tam * 4); if (art === 4) throw new Error("base85 boyu");
    for (let i = 0, k = 0; i < n; ) {
      let t = 0, kotu = 0; for (let j = 0; j < 5; j++, i++) { const c = i < n ? s.charCodeAt(i) : 126, x = c < 128 ? A85[c] : 255; kotu |= x; t = t * 85 + x; }
      if (kotu > 127 || t > 4294967295) throw new Error("base85 verisi bozuk"); o[k++] = t >>> 24; o[k++] = t >>> 16; o[k++] = t >>> 8; o[k++] = t;
    }
    return art ? o.subarray(0, o.length - art) : o;
  }
  const inflate = async (b) => { if (typeof DecompressionStream === "undefined") throw new Error("tarayıcı eski"); return new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer()); };
  // p: paket ya da yalnız onun v metni
  async function ac(p) {
    const s = typeof p === "string" ? p : p.v, yeni = typeof p === "string" ? s[0] === "c" : p.b === 2; if (typeof p !== "string" && p.b > 2) throw new Error("bilinmeyen paket biçimi");
    return inflate(yeni ? b85(s) : Uint8Array.from(atob(s), (c) => c.charCodeAt(0)));
  }
  const YOK = 32767;
  // k. karenin tam sayıları; a verilirse üstüne eklenir
  function tamlar(B, k, nx, ny, a) {
    const n = nx * ny, o = 2 * n * k, q = new Int32Array(n);
    for (let j = 0, i = 0; j < ny; j++) for (let x = 0; x < nx; x++, i++) {
      const z = B[o + i] | (B[o + n + i] << 8), d = (z >>> 1) ^ -(z & 1), s = x ? q[i - 1] : 0, u = j ? q[i - nx] : 0, c = x && j ? q[i - nx - 1] : 0;
      q[i] = ((((d + (x && j ? s + u - c : s + u)) + 32768) % 65536) + 65536) % 65536 - 32768;
    }
    if (a) for (let i = 0; i < n; i++) q[i] += a[i]; return q;
  }
  function kare(B, k, g, olcek, ekle = 0) {
    if (B.length % 2) return kare2(B, k, g, olcek, ekle); const q = tamlar(B, k, g.nx, g.ny), v = new Float32Array(q.length);
    for (let i = 0; i < v.length; i++) v[i] = q[i] === YOK ? NaN : q[i] * olcek + ekle; return { ...g, v };
  }
  function kare2(B, k, g, olcek, ekle) {
    const S = B.length - 5, bol = B[S], kat = B[S + 1], o = olcek * B[S + 2], f = B[S + 3]; if (B[S + 4] !== 2 || !bol || !kat) throw new Error("bilinmeyen paket biçimi");
    const nx = Math.ceil((g.nx - 1) / bol) + 1, ny = Math.ceil((g.ny - 1) / bol) + 1, X = (g.nx - 1) * kat + 1, Y = (g.ny - 1) * kat + 1, m = (X * Y + 7) >> 3;
    let q = null; if (f & 2) for (let i = 0; i <= k; i++) q = tamlar(B, i, nx, ny, q); else q = tamlar(B, k, nx, ny);
    let v = new Float32Array(q.length); for (let i = 0; i < v.length; i++) v[i] = q[i] === YOK ? NaN : q[i] * o + ekle;
    if (bol * kat > 1) { const s = sik({ nx, ny, d: 1, v }, bol * kat); v = s.v; if (s.nx !== X || s.ny !== Y) { const w = new Float32Array(X * Y); for (let j = 0; j < Y; j++) w.set(v.subarray(j * s.nx, j * s.nx + X), j * X); v = w; } if (f & 1) for (let i = 0; i < v.length; i++) if (v[i] < ekle) v[i] = ekle; }
    if (f & 12) { const n = 2 * nx * ny, M = f & 8 ? n * Math.floor(S / (n + m)) + m * k : S - m - (m % 2); for (let i = 0; i < v.length; i++) if (!((B[M + (i >> 3)] >> (7 - (i & 7))) & 1)) v[i] = NaN; }
    return { ...g, d: g.d / kat, nx: X, ny: Y, v };
  }

  // --- örnekleme: dört komşudan doğrusal; komşulardan biri yoksa değer yoktur ---
  function deger(g, lo, la) {
    const x = (kay(lo - g.lo - (g.nx * g.d) / 2) + (g.nx * g.d) / 2) / g.d, y = (g.la - la) / g.d;
    return ornek(g, x, y);
  }
  function ornek(g, x, y) {
    if (!(x >= 0 && y >= 0 && x <= g.nx - 1 && y <= g.ny - 1)) return NaN;
    const i = Math.min(g.nx - 2, x | 0), j = Math.min(g.ny - 2, y | 0), a = x - i, b = y - j, k = j * g.nx + i, v = g.v;
    return a === 0 && b === 0 ? v[k] : (v[k] * (1 - a) + v[k + 1] * a) * (1 - b) + (v[k + g.nx] * (1 - a) + v[k + g.nx + 1] * a) * b;
  }
  const yerler = new Map();                                              // ızgara düğümlerinin düzlemdeki yeri bir kez hesaplanır
  function yer(g) {
    const ad = [g.lo, g.la, g.d, g.nx, g.ny].join(); let p = yerler.get(ad); if (p) return p;
    p = new Float32Array(2 * g.nx * g.ny);
    for (let j = 0, k = 0; j < g.ny; j++) { const la = g.la - j * g.d, r = F / tan(la) ** N; for (let i = 0; i < g.nx; i++, k += 2) { const t = N * kay(g.lo + i * g.d - L0) * RAD; p[k] = r * Math.sin(t); p[k + 1] = r * Math.cos(t) - RO0; } }
    yerler.set(ad, p); return p;
  }

  // --- eş değer çizgileri: ızgara hücrelerinde yürüyen kareler; → düzlemde uç uca eklenmiş [x0, y0, x1, y1, …] dizileri ---
  function cizgiler(g, duzey, kaydir = 0) {
    const { nx, ny, v } = g, P = yer(g), N2 = nx * ny, en = new Float32Array(N2), ust = new Float32Array(N2);
    for (let j = 0; j < ny - 1; j++) for (let i = 0, a = j * nx; i < nx - 1; i++, a++) { const A = v[a], B = v[a + 1], C = v[a + nx + 1], D = v[a + nx]; en[a] = Math.min(A, B, C, D); ust[a] = Math.max(A, B, C, D); }   // eksik köşeli hücre NaN kalır, atlanır
    for (let j = 0; j < ny; j++) en[j * nx + nx - 1] = NaN; en.fill(NaN, N2 - nx);
    const no = new Int32Array(2 * N2), X = [], Y = [], n1 = [], n2 = [], kul = [];                      // no: kenar → nokta sırası + 1
    let l = 0;
    const nokta = (e) => { let k = no[e]; if (k) return k - 1; const a = e >> 1, b = e & 1 ? a + nx : a + 1, t = (l - v[a]) / (v[b] - v[a]); X.push(P[2 * a] + t * (P[2 * b] - P[2 * a])); Y.push(P[2 * a + 1] + t * (P[2 * b + 1] - P[2 * a + 1])); n1.push(-1); n2.push(-1); kul.push(e); return (no[e] = X.length) - 1; };
    const ek = (e, f) => { const p = nokta(e), q = nokta(f); if (n1[p] < 0) n1[p] = q; else n2[p] = q; if (n1[q] < 0) n1[q] = p; else n2[q] = p; };
    return [...duzey].sort((a, b) => a - b).map((d) => {
      l = d - kaydir; X.length = Y.length = n1.length = n2.length = kul.length = 0;
      for (let a = 0; a < N2; a++) {
        if (!(en[a] < l && ust[a] >= l)) continue;
        const A = v[a], B = v[a + 1], C = v[a + nx + 1], D = v[a + nx], u = 2 * a, r = 2 * a + 3, alt = 2 * (a + nx), s = 2 * a + 1;      // üst, sağ, alt, sol kenar
        switch ((A >= l) | ((B >= l) << 1) | ((C >= l) << 2) | ((D >= l) << 3)) {
          case 1: case 14: ek(u, s); break; case 2: case 13: ek(u, r); break; case 3: case 12: ek(r, s); break; case 4: case 11: ek(r, alt); break; case 6: case 9: ek(u, alt); break; case 7: case 8: ek(alt, s); break;
          case 5: if ((A + B + C + D) / 4 >= l) { ek(u, r); ek(alt, s); } else { ek(u, s); ek(r, alt); } break;                               // eyer: hücrenin ortası hangi yandaysa
          case 10: if ((A + B + C + D) / 4 >= l) { ek(u, s); ek(r, alt); } else { ek(u, r); ek(alt, s); } break;
        }
      }
      const n = X.length, gez = new Uint8Array(n), L = [], yuru = (b) => { const p = []; let o = -1, k = b; while (k >= 0 && !gez[k]) { gez[k] = 1; p.push(X[k], Y[k]); const w = n1[k] !== o ? n1[k] : n2[k]; o = k; k = w; } if (k === b && p.length > 4) p.push(p[0], p[1]); if (p.length > 2) L.push(p); };
      for (let k = 0; k < n; k++) if (n2[k] < 0 && !gez[k]) yuru(k); for (let k = 0; k < n; k++) if (!gez[k]) yuru(k);
      for (const e of kul) no[e] = 0; return { l: d, L };
    });
  }
  // 1-2-1 süzgeci, n geçiş; eksik komşu katılmaz, eksik düğüm eksik kalır
  function yumusat(g, n) {
    const { nx, ny } = g; let v = g.v; const gec = (v, ad, say, sat, adet) => { const o = new Float32Array(v.length); for (let j = 0; j < adet; j++) for (let i = 0; i < say; i++) { const k = j * sat + i * ad, m = v[k], a = i ? v[k - ad] : NaN, b = i < say - 1 ? v[k + ad] : NaN; let t = 2 * m, w = 2; if (a === a) { t += a; w++; } if (b === b) { t += b; w++; } o[k] = t / w; } return o; };
    for (let k = 0; k < n; k++) v = gec(gec(v, 1, nx, nx, ny), nx, ny, 1, nx); return { ...g, v };
  }
  // eksik düğüme, değeri olan komşularının ortalaması (n geçiş): deniz katmanı kıyıya kadar çizilsin diye; okunan ve sayılan değerlere girmez
  function uzat(g, n) {
    const { nx, ny } = g; let v = g.v; for (let q = 0; q < n; q++) { const o = Float32Array.from(v); for (let j = 0, k = 0; j < ny; j++) for (let i = 0; i < nx; i++, k++) { if (v[k] === v[k]) continue; let t = 0, w = 0; for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) { const x = j + b < 0 || j + b >= ny || i + a < 0 || i + a >= nx ? NaN : v[k + b * nx + a]; if (x === x) { t += x; w++; } } if (w) o[k] = t / w; } v = o; } return { ...g, v };
  }
  // kaba ızgarada (2,5°) çizgi köşeli görünmesin diye: düğüm değerlerinden aynen geçen üçüncü derece ara değer (Catmull–Rom), k kat sık düğüm. Yalnız çizgi yolu içindir
  function sik(g, k) {
    const { nx, ny } = g, ara = (v, NX, NY, x) => {                         // x: satır boyunca mı, sütun boyunca mı
      const X = x ? (NX - 1) * k + 1 : NX, Y = x ? NY : (NY - 1) * k + 1, o = new Float32Array(X * Y), ad = x ? 1 : NX;
      for (let j = 0; j < Y; j++) for (let i = 0; i < X; i++) {
        const q = x ? i : j, n = x ? NX : NY, a = Math.min(n - 2, (q / k) | 0), t = q / k - a, z = x ? j * NX + a : a * NX + i, p1 = v[z], p2 = v[z + ad];
        if (t === 0 || t === 1) { o[j * X + i] = t ? p2 : p1; continue; } let p0 = a ? v[z - ad] : NaN, p3 = a < n - 2 ? v[z + 2 * ad] : NaN; if (p0 !== p0) p0 = 2 * p1 - p2; if (p3 !== p3) p3 = 2 * p2 - p1;
        o[j * X + i] = p1 + 0.5 * t * (p2 - p0 + t * (2 * p0 - 5 * p1 + 4 * p2 - p3 + t * (3 * (p1 - p2) + p3 - p0)));
      }
      return o; };
    return { ...g, d: g.d / k, nx: (nx - 1) * k + 1, ny: (ny - 1) * k + 1, v: ara(ara(g.v, nx, ny, true), (nx - 1) * k + 1, ny, false) };
  }
  const kat = (en, ust, a) => { const L = []; for (let k = Math.ceil(en / a - 1e-6); k * a <= ust + 1e-6; k++) L.push(+(k * a).toFixed(6)); return L; };
  const uclar = (g) => { let a = Infinity, b = -Infinity; for (const x of g.v) { if (x < a) a = x; if (x > b) b = x; } return [a, b]; };

  // --- türetilen alanlar ---
  const es = (a, b) => a.nx === b.nx && a.ny === b.ny && a.d === b.d && a.lo === b.lo && a.la === b.la;
  // b, a'nın ızgarasında değilse a'nın düğümlerine doğrusal taşınır; kabası incesinden türetilmez
  const uyar = (b, a) => { if (es(a, b)) return b; const v = new Float32Array(a.nx * a.ny); for (let j = 0, k = 0; j < a.ny; j++) for (let i = 0; i < a.nx; i++, k++) v[k] = deger(b, a.lo + i * a.d, a.la - j * a.d); return { ...a, v }; };
  const isle = (f, ...G) => { const a = G.reduce((p, q) => (q.d > p.d ? q : p)), X = G.map((g) => uyar(g, a).v), v = new Float32Array(a.v.length); for (let k = 0; k < v.length; k++) v[k] = f(...X.map((x) => x[k])); return { ...a, v }; };
  const fark = (a, b) => { const o = a.d >= b.d ? a : b, x = uyar(a, o).v, y = uyar(b, o).v, v = new Float32Array(x.length); for (let k = 0; k < v.length; k++) v[k] = x[k] - y[k]; return { ...o, v }; };
  // normalden fark: iklim değeri zaten düzgün bir alandır, modelin kendi düğümlerine taşınır
  const sapma = (a, n) => { const y = uyar(n, a).v, v = new Float32Array(y.length); for (let k = 0; k < v.length; k++) v[k] = a.v[k] - y[k]; return { ...a, v }; };
  const hiz = (u, v) => { const w = uyar(v, u).v, s = new Float32Array(w.length); for (let k = 0; k < s.length; k++) s[k] = Math.hypot(u.v[k], w[k]); return { ...u, v: s }; };
  // yatay sıcaklık taşınımı −V·∇T, °C/saat; türevler ±1° komşudan. Negatif: soğuk hava taşınıyor
  function tasinim(t, u, w) {
    const { nx, ny, d } = t, U = uyar(u, t).v, W = uyar(w, t).v, T = t.v, v = new Float32Array(nx * ny).fill(NaN), h = Math.max(1, Math.round(1 / d)), dy = 2 * h * d * RAD * R * 1000;
    for (let j = h; j < ny - h; j++) { const dx = dy * Math.cos((t.la - j * d) * RAD); for (let i = h; i < nx - h; i++) { const k = j * nx + i; v[k] = -3600 * ((U[k] * (T[k + h] - T[k - h])) / dx + (W[k] * (T[k - h * nx] - T[k + h * nx])) / dy); } }
    return { ...t, v };
  }

  // --- ekran: görünüm {x, y: düzlemde ortadaki nokta; s: ekran pikseli / km; a: dönme} ---
  const ekrana = (g, w, h) => { const c = Math.cos(g.a) * g.s, s = Math.sin(g.a) * g.s; return [c, s, -s, c, w / 2 - (c * g.x - s * g.y), h / 2 - (s * g.x + c * g.y)]; };   // canvas setTransform sırası
  const uygula = (M, x, y) => [M[0] * x + M[2] * y + M[4], M[1] * x + M[3] * y + M[5]];
  const duzleme = (g, w, h, px, py) => { const X = (px - w / 2) / g.s, Y = (py - h / 2) / g.s, c = Math.cos(g.a), s = Math.sin(g.a); return [g.x + c * X + s * Y, g.y - s * X + c * Y]; };
  // W×H örüntüsünün boylam ve enlemi: 8 pikselde bir tam, arada doğrusal; kutup ve 180° yakınında her piksel tam
  function boyEn(g, w, h, W, H) {
    const A = 8, nx = Math.ceil(W / A) + 1, ny = Math.ceil(H / A) + 1, Q = new Float64Array(2 * nx * ny), lo = new Float32Array(W * H), la = new Float32Array(W * H), tam = (px, py) => geri(...duzleme(g, w, h, ((px + 0.5) * w) / W, ((py + 0.5) * h) / H));
    for (let j = 0, k = 0; j < ny; j++) for (let i = 0; i < nx; i++, k += 2) [Q[k], Q[k + 1]] = tam(i * A, j * A);
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const a = 2 * (j * nx + i), b = a + 2, c = a + 2 * nx, d = c + 2, zor = Math.max(Q[a + 1], Q[b + 1], Q[c + 1], Q[d + 1]) > 80 || Math.max(Q[a], Q[b], Q[c], Q[d]) - Math.min(Q[a], Q[b], Q[c], Q[d]) > 40;
      for (let y = 0; y < A && j * A + y < H; y++) for (let x = 0; x < A && i * A + x < W; x++) {
        const k = (j * A + y) * W + i * A + x; if (zor) { const p = tam(i * A + x, j * A + y); lo[k] = p[0]; la[k] = p[1]; continue; }
        const f = x / A, q = y / A; lo[k] = (Q[a] * (1 - f) + Q[b] * f) * (1 - q) + (Q[c] * (1 - f) + Q[d] * f) * q; la[k] = (Q[a + 1] * (1 - f) + Q[b + 1] * f) * (1 - q) + (Q[c + 1] * (1 - f) + Q[d + 1] * f) * q;
      }
    }
    return { lo, la, W, H };
  }
  return { N, L0, R, kay, ileri, geri, donus, uzaklik, b85, inflate, ac, kare, deger, ornek, yer, yumusat, uzat, sik, cizgiler, kat, uclar, es, uyar, isle, fark, sapma, hiz, tasinim, ekrana, uygula, duzleme, boyEn };
})();
if (typeof module !== "undefined") module.exports = HMC;
