// Haftalık anomali haritası: 2,5° ızgarayı izdüşürüp renk basamaklarıyla boyar; kıyı ve etiketler SVG'dir.
const ANOMALI = (() => {
  const RAD = Math.PI / 180, K = 3, NY = 61, NX = 144, YOK = -128;
  // görünüm: genişlik, yükseklik, [boylam, enlem] → [x, y] ve tersi (görünmüyorsa null)
  const MY = (la) => (1.25 / RAD) * Math.log(Math.tan(Math.PI / 4 + 0.4 * la * RAD)), SOL = -170, UST = MY(84);
  const LA0 = 56 * RAD, LO0 = 20 * RAD, R = 205, S0 = Math.sin(LA0), C0 = Math.cos(LA0);
  const G = {
    avrupa: { w: 360, h: 270, ileri(lo, la) { // Lambert azimutal eş alan
      const l = lo * RAD - LO0, s = Math.sin(la * RAD), c = Math.cos(la * RAD), k = 1 + S0 * s + C0 * c * Math.cos(l);
      if (k < 0.35) return null; const q = R * Math.sqrt(2 / k); return [180 + q * c * Math.sin(l), 135 - q * (C0 * s - S0 * c * Math.cos(l))];
    }, geri(x, y) {
      const X = x - 180, Y = 135 - y, r = Math.hypot(X, Y); if (r < 1e-6) return [20, 56]; const c = 2 * Math.asin(r / 2 / R), s = Math.sin(c), k = Math.cos(c);
      return [(LO0 + Math.atan2(X * s, r * C0 * k - Y * S0 * s)) / RAD, Math.asin(k * S0 + (Y * s * C0) / r) / RAD];
    } },
    dunya: { w: 360, h: Math.round(UST - MY(-55)), ileri: (lo, la) => (la < -56 ? null : [(((lo - SOL) % 360) + 360) % 360, UST - MY(la)]), // Miller
      geri: (x, y) => [x + SOL, (2.5 * Math.atan(Math.exp((0.8 * (UST - y) * RAD))) - 0.625 * Math.PI) / RAD] },
  };
  const ESIK = { z500: [20, 50, 100, 180], msl: [1.5, 4, 8, 14], t850: [1, 2.5, 5, 8] };
  // güçlü eksi … nötr … güçlü artı
  const RENK = {
    acik: ["#0f4a96", "#257de0", "#6aabf1", "#b6d5f8", "#efefef", "#f9c9c2", "#ee8b80", "#d2433f", "#8c1d20"],
    koyu: ["#9dcbff", "#3f97f5", "#2160b5", "#23406a", "#383838", "#5f2b29", "#9e3430", "#e0524b", "#ff9f95"],
  };
  const coz = (b, T = Int8Array) => new T(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)).buffer);
  const basamak = (v, e) => { const a = Math.abs(v); let n = 0; while (n < 4 && a >= e[n]) n++; return v < 0 ? 4 - n : 4 + n; };
  function deger(d, lo, la) { // iki doğrusal ara değer; dağ hücresinde NaN
    const y = Math.min(Math.max((90 - la) / 2.5, 0), NY - 1.001), x = (((lo % 360) + 360) % 360) / 2.5, j = y | 0, i = (x | 0) % NX, t = y - j, u = x - (x | 0), i2 = (i + 1) % NX, p = j * NX, q = p + NX;
    const a = d[p + i], b = d[p + i2], c = d[q + i], e = d[q + i2];
    let s = 0, w = 0, k = (1 - t) * (1 - u);
    if (a !== YOK) { s += a * k; w += k; } k = (1 - t) * u; if (b !== YOK) { s += b * k; w += k; }
    k = t * (1 - u); if (c !== YOK) { s += c * k; w += k; } k = t * u; if (e !== YOK) { s += e * k; w += k; }
    if (w < 0.5) return NaN;
    return s / w;
  }
  const uzlasik = (m, lo, la) => { const n = Math.min(30, Math.max(0, Math.round((90 - la) / 5))) * 72 + (Math.round((((lo % 360) + 360) % 360) / 5) % 72); return (m[n >> 3] >> (7 - (n & 7))) & 1; };
  const yer = {}, kiyi = {}; // piksel → enlem/boylam ve kıyı yolu bir kez hesaplanır
  function izgara(g) {
    if (yer[g]) return yer[g];
    const { w, h, geri } = G[g], W = w * K, H = h * K, P = new Float32Array(2 * W * H);
    for (let y = 0, n = 0; y < H; y++) for (let x = 0; x < W; x++) { const q = geri((x + 0.5) / K, (y + 0.5) / K); P[n++] = q[0]; P[n++] = q[1]; }
    return (yer[g] = P);
  }
  function kiyiYolu(g) {
    if (kiyi[g]) return kiyi[g];
    const { w, h, ileri } = G[g]; let d = "";
    for (const r of MAP_DUNYA) {
      let o = null, s = false;
      for (let i = 0; i < r.length; i += 2) {
        const p = ileri(r[i] / 10, r[i + 1] / 10), kenar = i && Math.abs(r[i]) === 1800 && Math.abs(r[i - 2]) === 1800;
        const ic = p && p[0] > -40 && p[0] < w + 40 && p[1] > -40 && p[1] < h + 40;
        if (ic && o && !kenar && Math.abs(p[0] - o[0]) < 90) { d += (s ? "" : `M${o[0].toFixed(1)} ${o[1].toFixed(1)}`) + `L${p[0].toFixed(1)} ${p[1].toFixed(1)}`; s = true; } else s = false;
        o = ic ? p : null;
      }
    }
    return (kiyi[g] = d);
  }
  const isaretli = (v, f) => { const a = Math.abs(v); return (v < 0 ? "−" : "+") + (f === "z500" ? Math.round(a) : a.toFixed(a < 10 && f !== "msl" ? 1 : 0).replace(".", ",")); };
  function ciz(tuval, svg, hafta, f, g, olcek, koyu) {
    const { w, h, ileri, geri } = G[g], W = w * K, H = h * K, P = izgara(g), d = coz(hafta.alan[f].d), u = coz(hafta.alan[f].uz, Uint8Array), e = ESIK[f].map((x) => x / olcek[f]);
    const rgb = RENK[koyu ? "koyu" : "acik"].map((c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16))), bos = koyu ? [17, 18, 21] : [255, 255, 255];
    tuval.width = W; tuval.height = H;
    const cx = tuval.getContext("2d"), im = cx.createImageData(W, H), px = im.data;
    for (let i = 0, n = 0; i < P.length; i += 2, n += 4) { const v = deger(d, P[i], P[i + 1]), c = v === v ? rgb[basamak(v, e)] : bos; px[n] = c[0]; px[n + 1] = c[1]; px[n + 2] = c[2]; px[n + 3] = 255; }
    cx.putImageData(im, 0, 0);
    // üyelerin uzlaşmadığı renkli yerlere nokta
    cx.fillStyle = koyu ? "rgba(255,255,255,.6)" : "rgba(20,22,28,.55)";
    for (let y = 3, r = 0; y < h; y += 5.5, r++) for (let x = r % 2 ? 6 : 3; x < w; x += 6) { const [lo, la] = geri(x, y), v = deger(d, lo, la); if (v === v && basamak(v, e) !== 4 && !uzlasik(u, lo, la)) { cx.beginPath(); cx.arc(x * K, y * K, 0.75 * K, 0, 7); cx.fill(); } }
    const I = ileri(29, 41), dolu = [[I[0], I[1] + 8, 26, 14]], ad = f === "t850" ? null : ["Y", "A"];
    let t = "";
    for (const [la, lo, v] of [...hafta.alan[f].merkez].sort((a, b) => Math.abs(b[2]) - Math.abs(a[2]))) {
      const p = ileri(lo, la); if (!p) continue;
      const [x, y] = p; if (x < 22 || x > w - 22 || y < 20 || y > h - 20 || dolu.length > (g === "dunya" ? 9 : 8)) continue;
      if (dolu.some((q) => Math.abs(q[0] - x) < q[2] + 20 && Math.abs(q[1] - y) < q[3] + 12)) continue;
      dolu.push([x, y, 20, 16]);
      t += (ad ? `<text x="${x.toFixed(1)}" y="${(y + 2).toFixed(1)}" font-size="20" style="font-weight:800">${ad[v < 0 ? 1 : 0]}</text>` : "") + `<text x="${x.toFixed(1)}" y="${(y + (ad ? 15 : 5)).toFixed(1)}" font-size="${ad ? 13 : 15}" style="font-weight:700">${isaretli(v, f)}${ad ? "" : "°"}</text>`;
    }
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = `<path d="${kiyiYolu(g)}" fill="none" stroke="${koyu ? "#fff" : "#14161c"}" stroke-opacity=".62" stroke-width="${g === "dunya" ? 0.6 : 0.8}" stroke-linejoin="round"/><circle cx="${I[0]}" cy="${I[1]}" r="4.5" fill="var(--ink)" stroke="var(--bg)" stroke-width="2"/><g text-anchor="middle" fill="var(--ink)" stroke="var(--bg)" stroke-width="3.5"><text x="${I[0]}" y="${I[1] + 18}" font-size="13" style="font-weight:700">Türkiye</text>${t}</g>`;
  }
  // haritadaki noktanın (0–1 oranı) enlemi, boylamı ve sapması
  function oku(hafta, f, g, olcek, fx, fy) { const [lo, la] = G[g].geri(fx * G[g].w, fy * G[g].h), v = deger(coz(hafta.alan[f].d), lo, la) * olcek[f]; return { lo: ((((lo + 180) % 360) + 360) % 360) - 180, la, v }; }
  return { ciz, oku, G, ESIK, RENK };
})();
