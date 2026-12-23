// Hava ikonları. Kod: y1–y3 yağmur, s sulu kar, k1–k4 kar; yağışsızda bulut oranına göre güneş/ay, parçalı, kapalı.
const HAVA = (() => {
  const AD = { y1: "Hafif yağmur", y2: "Yağmur", y3: "Şiddetli yağmur", s: "Sulu kar", k1: "Hafif kar", k2: "Kar yağışı", k3: "Yoğun kar", k4: "Çok yoğun kar", acik: "Açık", parcali: "Parçalı bulutlu", kapali: "Kapalı", kuru: "Yağışsız", o: "Yağış olabilir" };
  const bulut = (y, koyu) => `<path fill="var(--ib${koyu})" d="M11.500 ${y + 22}a7.500 7.500 0 0 1-.6-15 10.500 10.500 0 0 1 20-2.600 8.200 8.200 0 0 1 6.100 15.900 6 6 0 0 1-2.500 1.700Z"/>`;
  const damla = (x, y, u = 6) => `<path d="M${x} ${y}l${-u * 0.36} ${u}"/>`;
  const tane = (x, y, r) => `<path d="M${x} ${y - r}v${2 * r}M${x - r * 0.87} ${y - r / 2}l${r * 1.74} ${r}M${x + r * 0.87} ${y - r / 2}l${-r * 1.74} ${r}"/>`;
  const Y = (s, w = 2.6) => `<g stroke="var(--iy)" stroke-width="${w}" stroke-linecap="round" fill="none">${s}</g>`;
  const K = (s, w = 1.7) => `<g stroke="var(--ik)" stroke-width="${w}" stroke-linecap="round" fill="none">${s}</g>`;
  const gunes = (x, y, r) => `<g stroke="var(--ig)" stroke-width="2.400" stroke-linecap="round"><circle cx="${x}" cy="${y}" r="${r}" fill="var(--ig)" stroke="none"/>${[0, 45, 90, 135, 180, 225, 270, 315].map((a) => { const c = Math.cos(a * Math.PI / 180), s = Math.sin(a * Math.PI / 180); return `<path d="M${(x + c * (r + 3.2)).toFixed(1)} ${(y + s * (r + 3.2)).toFixed(1)}L${(x + c * (r + 6)).toFixed(1)} ${(y + s * (r + 6)).toFixed(1)}"/>`; }).join("")}</g>`;
  const ay = (x, y, s) => `<path transform="translate(${x} ${y}) scale(${s})" fill="var(--ia)" d="M4-11A11 11 0 1 0 11 4 9 9 0 0 1 4-11Z"/>`;
  const C = {
    acik: (g) => (g ? ay(24, 24, 1.25) : gunes(24, 24, 9)),
    parcali: (g) => (g ? ay(32, 15, 0.8) : gunes(32, 16, 6.500)) + bulut(15, 1),
    kapali: () => `<g transform="translate(9 -5) scale(.8)">${bulut(12, 2)}</g>${bulut(14, 1)}`,
    y1: () => bulut(5, 1) + Y(damla(20, 33) + damla(30, 33)),
    y2: () => bulut(3, 2) + Y(damla(15, 31, 8) + damla(24, 34, 8) + damla(33, 31, 8)),
    y3: () => bulut(1, 3) + Y(damla(12, 28, 9) + damla(20, 28, 16) + damla(28, 28, 9) + damla(36, 28, 16) + damla(26, 39.500, 6), 3),
    o: () => bulut(5, 1) + `<path d="M24 30.500c3.600 4.600 5.300 7.200 5.300 9.700a5.300 5.300 0 0 1-10.600 0c0-2.500 1.700-5.100 5.300-9.700Z" fill="none" stroke="var(--iy)" stroke-width="2.200" stroke-linejoin="round"/>`,
    s: () => bulut(4, 2) + Y(damla(15, 32, 8) + damla(33, 32, 8)) + K(tane(24, 38, 4.200)),
    k1: () => bulut(5, 1) + K(tane(24, 37, 4.800)),
    k2: () => bulut(3, 1) + K(tane(14, 33, 4) + tane(24, 40, 4) + tane(34, 33, 4)),
    k3: () => bulut(1, 2) + K(tane(12, 31, 4) + tane(24, 31, 4) + tane(36, 31, 4) + tane(18, 41, 4) + tane(30, 41, 4), 1.900),
    k4: () => bulut(-1, 3) + K(tane(9, 28, 3.600) + tane(19, 28, 3.600) + tane(29, 28, 3.600) + tane(39, 28, 3.600) + tane(14, 37, 3.600) + tane(24, 37, 3.600) + tane(34, 37, 3.600), 1.900) + `<path d="M5 46q9.500-5 19-2.500T43 46Z" fill="var(--ik)"/>`,
  };
  const OLABILIR = 0.3;   // yağış simgesi eşiğinin altında kalan ama yok sayılamayacak olasılık
  const kuru = (cc) => (cc == null ? "kapali" : cc < 25 ? "acik" : cc < 75 ? "parcali" : "kapali");
  // eski belgelerde şiddet yok: tür ve miktardan
  const kod = (r) => r.sf != null ? r.sf || (r.p >= OLABILIR ? "o" : kuru(r.cc)) : r.kind === "yok" ? "kapali" : r.kind === "kar" ? (r.snow >= 1.5 ? "k3" : r.snow >= 0.5 ? "k2" : "k1") : r.kind === "sulu kar" ? "s" : r.mm >= 4 ? "y3" : r.mm >= 1 ? "y2" : "y1";
  const svg = (k, b = 34, gece = false, etiket = true) => `<svg class="hik" width="${b}" height="${b}" viewBox="0 0 48 48" ${etiket ? `role="img" aria-label="${AD[k] || ""}"` : 'aria-hidden="true"'}>${(C[k] || C.kapali)(gece)}</svg>`;
  return { AD, svg, kod, OLABILIR };
})();
