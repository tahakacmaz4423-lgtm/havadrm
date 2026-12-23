// Şimdi sekmesinin çizimi: İstanbul silueti; gökyüzü saate ve havaya göre değişir.
const SAHNE = (() => {
  const gunes = (d) => { // Güneşin İstanbul'daki yüksekliği (derece)
    const r = Math.PI / 180, n = (d - Date.UTC(2000, 0, 1, 12)) / 864e5, g = (357.53 + 0.98560028 * n) * r;
    const L = (280.46 + 0.98564736 * n + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * r, e = 23.44 * r;
    const dec = Math.asin(Math.sin(e) * Math.sin(L)), ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L));
    const ha = (280.4606 + 360.9856473 * n + 28.98) * r - ra, f = 41.02 * r;
    return Math.asin(Math.sin(f) * Math.sin(dec) + Math.cos(f) * Math.cos(dec) * Math.cos(ha)) / r;
  };
  // üst gök, alt gök, uzak tepe, şehir, siluet, siluet ışığı, su üst, su alt, bulut
  const R = {
    gece: ["#131a44", "#4c5ba6", "#36437f", "#222c5e", "#0f1536", "#283266", "#2d3a78", "#141b44", "#3a478a"],
    alaca: ["#34367c", "#f0936c", "#a4617f", "#6a4474", "#2f2450", "#7d4a72", "#b8687a", "#3a2f63", "#8f5f8f"],
    gunduz: ["#1c66bd", "#a7dbf0", "#7fb4cf", "#5b8fb0", "#23496b", "#4d7c9e", "#4f9fc4", "#1d5f8e", "#e4f3fa"],
    yagmur: ["#3c4e63", "#9db0bb", "#7d919f", "#5f7484", "#28394a", "#4d6274", "#6c8494", "#33495b", "#6d8192"],
    gecey: ["#1b2338", "#55617f", "#414c69", "#2c364f", "#141b2d", "#313c57", "#3c4866", "#192136", "#3a4560"],
    kar: ["#4f6278", "#cfdbe4", "#b3c3d0", "#8a9dae", "#364a5f", "#6b8096", "#8ba3b5", "#44596e", "#8296a8"],
  };
  const minare = (x, y, h) => `<path d="M${x} ${y - h}l3.2 15v4h2v4h-2V${y}h-6.4V${y - h + 23}h-2v-4h2v-4Z"/>`;
  const kubbe = (x, y, r) => `<path d="M${x - r} ${y}a${r} ${r * 0.92} 0 0 1 ${2 * r} 0Z"/>`;
  function ciz(el, ust, kind, d) {
    const h = gunes(d), gece = h < -5, wet = kind !== "yok", kar = kind === "kar" || kind === "sulu kar";
    const ad = gece ? (wet ? "gecey" : "gece") : kar ? "kar" : wet ? "yagmur" : h < 6 ? "alaca" : "gunduz", c = R[ad];
    ust.style.setProperty("--gok", `linear-gradient(${c[0]} 34%,${c[1]} 86%)`);
    let ev = "", isik = "", t = 7;
    for (let x = -420; x < 820;) { t = (t * 73 + 41) % 997; const w = 13 + (t % 15), b = 10 + ((t >> 3) % 24); ev += `M${x} 374v${-b - 8}h${w}V374Z`; if (gece) for (let k = 0; k < 2; k++) if ((t >> (k + 2)) % 3 === 0) isik += `<rect x="${x + 4 + k * 5}" y="${374 - b + k * 6}" width="2.4" height="3.2"/>`; x += w; }
    const bulut = (x, y, s, o) => `<path transform="translate(${x} ${y}) scale(${s})" opacity="${o}" fill="${c[8]}" d="M-60 18a18 18 0 0 1 4-35 27 27 0 0 1 48-12 22 22 0 0 1 36 12 17.5 17.5 0 0 1 6 35Z"/>`;
    const goz = gece ? `<path fill="#f6ecc9" d="M330 66a27 27 0 1 1-37 33 30 30 0 0 0 37-33Z"/>` : ad === "alaca" ? `<circle cx="250" cy="322" r="30" fill="#ffd9a0"/>` : `<circle cx="318" cy="96" r="29" fill="#ffe9a8"/>`;
    const yildiz = gece && !wet ? [[262, 66], [286, 140], [366, 150], [372, 52], [236, 118], [-60, 60], [470, 90], [560, 150], [-140, 130]].map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="${i % 3 ? 1.2 : 1.8}" fill="#fff" opacity=".85"/>`).join("") : "";
    let yag = "";
    if (wet) {
      const n = kar ? 46 : 60; let s = "";
      for (let k = -1; k < 4; k++) for (let i = 0; i < n; i++) { const x = -200 + ((i * 137) % 800), y = k * 120 + ((i * 53) % 120); s += kar ? `<circle cx="${x}" cy="${y}" r="${1.4 + (i % 4) * 0.7}"/>` : `<path d="M${x} ${y}l-3 13"/>`; }
      yag = `<defs><linearGradient id="yz" x2="0" y2="1"><stop offset=".3" stop-color="#fff" stop-opacity=".25"/><stop offset=".55" stop-color="#fff"/></linearGradient><mask id="ym" maskUnits="userSpaceOnUse" x="-420" y="0" width="1240" height="470"><rect x="-420" width="1240" height="470" fill="url(#yz)"/></mask></defs><g mask="url(#ym)"><g class="dus${kar ? " k" : ""}" ${kar ? 'fill="#fff" opacity=".9"' : 'stroke="#dbe9f5" stroke-width="1.5" stroke-linecap="round" opacity=".5"'}>${s}</g></g>`;
    }
    const cam = gece || ad === "alaca" ? "#ffd27a" : "#cfe4f0";
    el.innerHTML = `<defs><linearGradient id="su" x2="0" y2="1"><stop stop-color="${c[6]}"/><stop offset="1" stop-color="${c[7]}"/></linearGradient></defs>
${yildiz}${wet ? "" : goz}${bulut(352, wet ? 96 : 150, 1.15, wet ? 1 : 0.8)}${wet ? bulut(224, 60, 1.3, 0.7) : ""}${wet ? bulut(90, 40, 1.7, 0.6) : ""}${bulut(560, 120, 1.4, 0.7)}${bulut(-150, 130, 1.3, 0.7)}
<path fill="${c[2]}" d="M-420 340C-300 296-200 322-90 318S40 292 120 306s120-14 200-6 120 18 200 4 160-14 300 10V380H-420Z"/>
<path fill="${c[3]}" d="${ev}"/><g fill="#ffd27a" opacity=".8">${isik}</g>
<g fill="${c[4]}"><path d="M44 376v-26h22v-14h26v-9h76v9h26v14h22v26Z"/>${kubbe(130, 328, 36)}${kubbe(88, 338, 19)}${kubbe(172, 338, 19)}${kubbe(56, 351, 11)}${kubbe(204, 351, 11)}${minare(80, 376, 128)}${minare(180, 376, 128)}${minare(42, 376, 104)}${minare(218, 376, 104)}<path d="M129 296v-11h2v11Z"/></g>
<g fill="${c[5]}"><path d="M136 295.500A36 33 0 0 1 166 328h-9c0-14-7-26-21-32.500Z"/><path d="M178 320.500A19 17.5 0 0 1 191 338h-6c0-7-2-13-7-17.500Z"/><path d="M181 263h2.200V376H181Z"/><path d="M81 263h2.200V327H81Z"/></g>
${kar ? `<g fill="#fff">${kubbe(130, 309, 24)}${kubbe(88, 328, 12)}${kubbe(172, 328, 12)}</g>` : ""}
<g><path fill="${c[4]}" d="M298 376V304h-3v-8h3v-14h-4v-7h4v-9l20-42 20 42v9h4v7h-4v14h3v8h-3v72Z"/><path fill="${c[5]}" d="M326 376V304h9v72ZM326 296v-14h9v14ZM318 224l20 42h-10Z"/>${kar ? '<path fill="#fff" d="M318 224l13 27q-13 6-26 0Z"/>' : ""}<g fill="${cam}"><path d="M303 296v-8a2.5 2.5 0 0 1 5 0v8ZM312 296v-8a2.5 2.5 0 0 1 5 0v8Z"/><rect x="308" y="318" width="4" height="7" rx="2"/><rect x="308" y="340" width="4" height="7" rx="2"/></g></g>
<path fill="url(#su)" d="M-420 374H820V470H-420Z"/>
<g fill="${c[1]}" opacity=".35"><rect x="296" y="384" width="52" height="2.5" rx="1"/><rect x="306" y="393" width="34" height="2.5" rx="1"/><rect x="24" y="388" width="70" height="2.5" rx="1"/><rect x="60" y="440" width="96" height="3" rx="1.5"/><rect x="286" y="432" width="120" height="3" rx="1.5"/><rect x="-190" y="410" width="130" height="3" rx="1.5"/><rect x="460" y="408" width="140" height="3" rx="1.5"/></g>
<g transform="translate(128 384)"><path fill="#f7f5ee" d="M14 22V6h22V-3h56v9h26v16Z"/><path fill="#d9d5c8" d="M14 22v-5h104v5Z"/><path fill="#f3b61f" d="M58-3v-17h13V-3Z"/><path fill="#23242b" d="M58-15v-5h13v5Z"/><path fill="#f7f5ee" d="M76-3v-8h14v8Z"/><g fill="${gece ? "#ffcf6b" : "#31475a"}"><rect x="19" y="10" width="8" height="5"/><rect x="31" y="10" width="8" height="5"/><rect x="43" y="10" width="8" height="5"/><rect x="55" y="10" width="8" height="5"/><rect x="67" y="10" width="8" height="5"/><rect x="79" y="10" width="8" height="5"/><rect x="91" y="10" width="8" height="5"/><rect x="103" y="10" width="8" height="5"/><rect x="41" y="0" width="12" height="4"/><rect x="78" y="-8" width="10" height="3.5"/></g><path fill="#23242b" d="M4 22h126q-3 14-14 16H16Q7 36 4 22Z"/><path fill="#c8321e" d="M9 32h115q-3 5-8 6H16q-5-2-7-6Z"/></g>
${yag}`;
  }
  return { ciz, gunes };
})();
