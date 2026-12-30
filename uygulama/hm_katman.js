// Harita motoru (7I, 7J), katman kitaplığı: her haritanın okuduğu alanlar, hesabı, renkleri, birimi ve üstüne binebilen çizgiler. Eşik renk sınırıdır; tahmin hükmü değildir.
const HMK = (() => {
  const C = typeof HMC !== "undefined" ? HMC : require("./hm_cekirdek.js");
  const DUZEY = [1000, 925, 850, 700, 500, 300, 250, 200, 100, 50, 30, 10];
  // --- renk ---
  const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  // duraklar arasında doğrusal renk; e: sınırlar → sınır sayısından bir fazla renk
  const rampa = (D) => (v) => { let i = 0; while (i < D.length - 2 && v > D[i + 1][0]) i++; const [a, p] = D[i], [b, q] = D[i + 1], t = Math.max(0, Math.min(1, (v - a) / (b - a))), P = hex(p), Q = hex(q); return P.map((x, k) => Math.round(x + (Q[k] - x) * t)); };
  const seri = (a, b, d) => { const L = []; for (let v = a; v <= b + 1e-9; v += d) L.push(+v.toFixed(4)); return L; };
  const surekli = (e, D) => { const f = rampa(D); return { e, r: [f(e[0] - (e[1] - e[0]) / 2), ...e.slice(1).map((v, i) => f((v + e[i]) / 2)), f(e.at(-1) + (e.at(-1) - e.at(-2)) / 2)] }; };
  const SICAK = [[-44, "#e6c8ff"], [-36, "#a94fe0"], [-28, "#6a2fd0"], [-22, "#3338cf"], [-16, "#1f5fe6"], [-10, "#1f97f2"], [-5, "#2fc7ee"], [-1, "#6fe3d6"], [1, "#37b96f"], [5, "#86cf45"], [9, "#e2df3f"], [13, "#fbb52f"], [17, "#f57a20"], [22, "#dd3a1c"], [28, "#a3121f"], [36, "#6b0d3f"]];
  const yay = (a, b) => { const k = (b - a) / (SICAK.length - 1); return SICAK.map(([, c], i) => [a + i * k, c]); };        // aynı renk sırası düzeyin kendi aralığına yayılır
  // iki yönlü ölçek: ortadaki sınıf nötrdür; iki kolda da açıklık (OKLab L) sınıftan sınıfa eşit artar, yani büyük sapma her zaman daha parlaktır. Mavi–turuncu çifti kırmızı-yeşil renk körlüğünde de ayrılır
  const NOTR = "#2a2f39", KOL = { soguk: ["#394863", "#3a5690", "#3168c4", "#2a8adf", "#32aae6", "#5dc9eb", "#93e1f1", "#c5f6fb"], sicak: ["#603d3c", "#873f3c", "#b83930", "#db4d25", "#f0720a", "#fa9b1d", "#fac55c", "#f9e99a"], kuru: ["#6d4a26", "#9c6c2e", "#c69b55", "#eace8c"], yas: ["#115e5e", "#078985", "#43baae", "#84ead7"] };
  const kol = (ad, n) => { const f = rampa(KOL[ad].map((c, i, L) => [i / (L.length - 1), c])); return Array.from({ length: n }, (_, i) => f(n < 2 ? 0.5 : i / (n - 1))); };
  const ikiKol = (e, eksi, arti) => { const n = e.length / 2; return { e, r: [...kol(eksi, n).reverse(), hex(NOTR), ...kol(arti, n)] }; };
  const iki = (P) => ikiKol([...P.map((x) => -x).reverse(), ...P], "soguk", "sicak");
  const esik = (e, r, bos = true) => ({ e, r: [bos ? null : hex(r[0]), ...(bos ? r : r.slice(1)).map(hex)] });
  const T_AR = { 500: [-52, -4], 300: [-68, -28], 250: [-72, -36], 200: [-76, -40], 100: [-84, -44], 50: [-90, -40], 30: [-90, -36], 10: [-90, -10] };
  const T_PAL = (d) => (T_AR[d] ? surekli(seri(...T_AR[d], d > 200 ? 2 : 3), yay(...T_AR[d])) : surekli(seri(-36, 32, 2), SICAK));
  const Z_AR = { 1000: [-240, 360, 30], 925: [440, 1000, 40], 850: [1160, 1640, 40], 700: [2640, 3240, 40], 500: [4860, 5940, 60], 300: [8280, 9720, 80], 250: [9480, 10960, 80], 200: [10880, 12480, 80], 100: [15000, 16800, 120], 50: [18900, 21000, 150], 30: [21900, 24300, 200], 10: [28400, 31800, 240] };
  const Z_ARA = { 1000: 40, 925: 40, 850: 40, 700: 40, 500: 60, 300: 120, 250: 120, 200: 120, 100: 160, 50: 160, 30: 240, 10: 320 };
  const Z_FARK = (d) => iki(d >= 700 ? [10, 30, 50, 80, 120, 160, 200] : d >= 500 ? [20, 50, 80, 120, 160, 200, 260, 320] : [30, 60, 100, 150, 200, 280, 360, 450]);
  const HIZ = (d) => esik(d >= 700 ? [8, 12, 16, 20, 25, 30, 40] : [30, 40, 50, 60, 70, 80, 90, 100], d >= 700 ? ["#24506e", "#2a86a8", "#35b59b", "#8fd052", "#f0d03c", "#f58b28", "#de3324"] : ["#1f5f8f", "#2495c9", "#33c5a8", "#a5d948", "#f7d23b", "#f68a26", "#df3425", "#e25bd0"]);
  const YAGIS = esik([0.2, 1, 2, 5, 10, 15, 20, 30, 40, 60, 80, 120], ["#2b5a86", "#2f7fc0", "#36a9e6", "#3fd0c9", "#3fbd63", "#a4d23f", "#f3e03a", "#f9a62b", "#ef5d24", "#cf2130", "#c02b9c", "#f3c4f5"]);
  const KAR = esik([0.2, 1, 2, 4, 7, 10, 15, 20, 30, 50, 80], ["#3a4a78", "#4a68b5", "#5c8fe0", "#82b8f5", "#b5dcff", "#e4f3ff", "#cdb6ff", "#a678f0", "#8238d2", "#c22fa6", "#ff8fc9"]);
  const YAYILIM = (e) => esik(e, ["#2d3a66", "#2f5686", "#2a749a", "#2594a0", "#37b394", "#79cd74", "#c2dd55", "#fbe96b"].slice(0, e.length));
  const DAGIT = (e, r) => esik(e, r);

  const RZ = (d) => (d === 10 ? ["u10hpa", "v10hpa"] : [`u${d}`, `v${d}`]);                       // u10, v10: 10 metre rüzgârı
  // --- dolgu katmanları: alan(d) → okunan paketler; hesap(okunan ızgaralar, d) ---
  const K = {
    t: { ad: "Sıcaklık", d: DUZEY, birim: "°C", alan: (d) => [`t${d}`], pal: T_PAL, b: 1, grup: "Sıcaklık" },
    ta: { ad: "Sıcaklık farkı", uzun: "Sıcaklığının normalden farkı", d: [1000, 925, 850, 700, 500, 300, 250, 200, 100, 50], birim: "°C", alan: (d) => [`t${d}`, `iklim/t${d}`], hesap: (G) => C.sapma(G[0], G[1]), pal: () => iki([1, 2, 3, 4, 6, 8, 10, 13, 16]), b: 1, isaret: true, ref: true, grup: "Sıcaklık" },
    z: { ad: "Yükseklik", uzun: "Jeopotansiyel yükseklik", d: DUZEY, birim: "m", alan: (d) => [`z${d}`], pal: (d) => surekli(seri(...Z_AR[d]), yay(Z_AR[d][0], Z_AR[d][1])), b: 0, grup: "Yükseklik ve basınç" },
    za: { ad: "Yükseklik farkı", uzun: "Yüksekliğinin normalden farkı", d: [1000, 925, 850, 700, 500, 300, 250, 200, 100, 50], birim: "m", alan: (d) => [`z${d}`, `iklim/z${d}`], hesap: (G) => C.sapma(G[0], G[1]), pal: Z_FARK, b: 0, isaret: true, ref: true, grup: "Yükseklik ve basınç" },
    ruz: { ad: "Rüzgâr hızı", d: DUZEY, birim: "m/s", alan: RZ, hesap: (G) => C.hiz(G[0], G[1]), pal: HIZ, b: 0, grup: "Rüzgâr" },
    tas: { ad: "Sıcaklık taşınımı", d: [1000, 925, 850, 700, 500], birim: "°C/sa", alan: (d) => [`t${d}`, `u${d}`, `v${d}`], hesap: (G) => { const o = G.reduce((a, b) => (b.d > a.d ? b : a)); return C.yumusat(C.tasinim(C.uyar(G[0], o), G[1], G[2]), Math.round(1 / o.d)); }, pal: () => iki([0.25, 0.5, 1, 1.5, 2, 3, 4]), b: 1, isaret: true, grup: "Rüzgâr", not: "Rüzgârın sıcaklığı taşımasıdır (−V·∇T); eksi değer soğuk havanın geldiğini gösterir. Sıcaklık değişiminin tamamı değildir. Türev, ızgara gürültüsünü almak için komşu düğümlerle yumuşatılır." },
    vo: { ad: "Bağıl vortisite", d: DUZEY.filter((d) => d >= 200), birim: "10⁻⁵/s", alan: RZ, hesap: (G) => vort(G[0], G[1]), pal: () => iki([2, 4, 8, 12, 18, 25, 35]), b: 0, isaret: true, grup: "Dinamik", not: "Artı değer siklonik (saat yönünün tersine) dönmedir." },
    r: { ad: "Bağıl nem", d: DUZEY.filter((d) => d >= 200), birim: "%", alan: (d) => [`r${d}`], pal: () => DAGIT([10, 20, 30, 40, 50, 60, 70, 80, 90, 95], ["#6b3f1d", "#8a5a2a", "#a88046", "#7d7a55", "#4c6a58", "#2f7a63", "#25966c", "#23b38b", "#2fc6c9", "#4fa6f0"]), b: 0, grup: "Nem ve yağış" },
    w: { ad: "Dikey hız", uzun: "Dikey hız (omega)", d: [700, 500], birim: "Pa/s", alan: (d) => [`w${d}`], pal: () => iki([0.1, 0.2, 0.4, 0.7, 1, 1.5, 2.5]), b: 2, isaret: true, grup: "Dinamik", not: "Eksi değer yükselen, artı değer alçalan havadır." },
    pv: { ad: "Potansiyel vortisite", d: [500, 300, 250], birim: "PVU", alan: (d) => [`pv${d}`], pal: () => DAGIT([0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10], ["#1f3d52", "#22627a", "#23909a", "#f0d23e", "#f6a12c", "#ee6426", "#d42a30", "#ad1c6c", "#8a3fd0", "#d9b8ff"]), b: 1, grup: "Dinamik", not: "2 PVU stratosfer havasının sınırı sayılır; üstündeki değerler tropopozun o düzeye indiğini gösterir." },
    msl: { ad: "Yer basıncı", uzun: "Deniz seviyesine indirgenmiş basınç", birim: "hPa", alan: () => ["msl"], pal: () => surekli(seri(960, 1050, 5), [[955, "#a24fe0"], [970, "#4f3fd6"], [985, "#1f6fe8"], [998, "#24a6dc"], [1008, "#2f9f94"], [1015, "#3f8a5c"], [1021, "#93b23f"], [1028, "#e6c234"], [1036, "#f5922a"], [1045, "#e2482a"], [1055, "#b01c3c"]]), b: 0, grup: "Yükseklik ve basınç" },
    msla: { ad: "Basınç farkı", uzun: "Yer basıncının normalden farkı", birim: "hPa", alan: () => ["msl", "iklim/msl"], hesap: (G) => C.sapma(G[0], G[1]), pal: () => iki([2, 4, 7, 10, 15, 20, 28, 36]), b: 0, isaret: true, ref: true, grup: "Yükseklik ve basınç" },
    ...Object.fromEntries([12, 24].map((n) => [`dp${n}`, { ad: `Basınç değişimi, ${n} sa`, uzun: `Son ${n} saatte basınç değişimi`, birim: "hPa", once: n, alan: () => ["msl", `msl@-${n}`], hesap: (G) => C.fark(G[0], G[1]), pal: () => iki(n === 12 ? [1, 2, 4, 7, 10, 15, 20] : [2, 4, 7, 10, 15, 20, 30]), b: 0, isaret: true, grup: "Yükseklik ve basınç" }])),
    kal: { ad: "Kalınlık 1000–500", uzun: "1000–500 hPa kalınlığı", birim: "m", alan: () => ["z500", "z1000"], hesap: (G) => C.fark(G[0], G[1]), pal: () => surekli(seri(4860, 5820, 40), yay(4860, 5820)), b: 0, grup: "Yükseklik ve basınç", not: "Alt katmanın ortalama sıcaklığını gösterir; ince katman soğuktur." },
    t2: { ad: "2 metre sıcaklığı", birim: "°C", alan: () => ["t2"], pal: () => surekli(seri(-36, 40, 2), SICAK), b: 1, grup: "Sıcaklık" },
    t2a: { ad: "2 metre sıcaklık farkı", uzun: "2 metre sıcaklığının normalden farkı", birim: "°C", alan: () => ["t2", "iklim/t2"], hesap: (G) => C.sapma(G[0], G[1]), pal: () => iki([1, 2, 3, 4, 6, 8, 10, 13, 16]), b: 1, isaret: true, ref: true, grup: "Sıcaklık" },
    yas: { ad: "Islak termometre", uzun: "Islak termometre sıcaklığı", d: [2, 850], birim: "°C", alan: (d) => [`yas${d}`], pal: () => surekli(seri(-30, 26, 2), SICAK), b: 1, grup: "Sıcaklık", not: "Yağışın buharlaşarak soğutabileceği en düşük sıcaklıktır; kar ile yağmuru ayırmada kullanılır." },
    sifir: { ad: "Donma seviyesi", uzun: "0 °C seviyesinin deniz seviyesinden yüksekliği", birim: "m", alan: () => ["sifir"], pal: () => surekli([100, 200, 400, 600, 800, 1000, 1250, 1500, 2000, 2500, 3000, 3500, 4000], [[0, "#7a2fd0"], [300, "#2f55e0"], [800, "#2aa2ee"], [1300, "#44d0c0"], [1900, "#5cc05a"], [2500, "#d8d940"], [3200, "#f6952a"], [4200, "#d3321f"]]), b: 0, grup: "Sıcaklık" },
    tp: { ad: "Toplam yağış", uzun: "Haritanın başından bu ana toplam yağış", birim: "mm", alan: () => ["tp"], pal: () => YAGIS, b: 1, grup: "Nem ve yağış" },
    tp24: { ad: "24 saatlik yağış", uzun: "Son 24 saatin yağışı", birim: "mm", once: 24, alan: () => ["tp", "tp@-24"], hesap: (G) => C.isle((a, b) => Math.max(0, a - b), G[0], G[1]), pal: () => YAGIS, b: 1, grup: "Nem ve yağış" },
    tp6: { ad: "6 saatlik yağış", uzun: "Son 6 saatin yağışı", birim: "mm", once: 6, alan: () => ["tp", "tp@-6"], hesap: (G) => C.isle((a, b) => Math.max(0, a - b), G[0], G[1]), pal: () => YAGIS, b: 1, grup: "Nem ve yağış" },
    sf: { ad: "Kar birikimi", uzun: "Haritanın başından bu ana yağan kar, su eşdeğeri", birim: "mm", alan: () => ["sf"], pal: () => KAR, b: 1, grup: "Kar", not: "Yağan karın su karşılığıdır, yerdeki kalınlık değildir." },
    sf24: { ad: "24 saatlik kar", uzun: "Son 24 saatte yağan kar, su eşdeğeri", birim: "mm", once: 24, alan: () => ["sf", "sf@-24"], hesap: (G) => C.isle((a, b) => Math.max(0, a - b), G[0], G[1]), pal: () => KAR, b: 1, grup: "Kar", not: "Yağan karın su karşılığıdır, yerdeki kalınlık değildir." },
    kar: { ad: "Kar örtüsü", uzun: "Yerdeki kar kalınlığı", birim: "cm", alan: () => ["kar"], pal: () => esik([1, 3, 5, 10, 20, 30, 50, 75, 100, 150], ["#46516b", "#5f739c", "#7f9fd0", "#a7ccf2", "#d8eeff", "#c9b2ff", "#a06cf0", "#7a35cf", "#b42aa0", "#ff93cf"]), b: 0, grup: "Kar" },
    deniz: { ad: "Deniz etkili kar göstergesi", su: true, birim: "/ 4", alan: () => ["deniz"], pal: () => esik([0.5, 1.5, 2.5, 3.5], ["#2c4a63", "#2f86b5", "#8a6cf0", "#ff5fa8"]), b: 0, kesik: true, grup: "Kar", not: "Dört koşulun kaçının sağlandığıdır: deniz ile 850 hPa arasında en az 13 °C fark, 850 hPa'da −8 °C ve altı, en az 5 m/s rüzgâr, su üstünde en az 100 km yol. Kar tahmini değildir." },
    dt: { ad: "Deniz–850 hPa farkı", su: true, uzun: "Deniz yüzeyi ile 850 hPa arasındaki sıcaklık farkı", birim: "°C", alan: () => ["dt"], pal: () => esik([6, 9, 11, 13, 15, 17, 20, 24], ["#23405a", "#246a86", "#2a9a92", "#e6d23f", "#f59a2b", "#e4502a", "#c02060", "#8d3fd8"]), b: 1, grup: "Kar", not: "13 °C ve üstü, deniz etkili yağış için aranan farktır." },
    ivt: { ad: "Nem taşınımı (IVT)", uzun: "Dikey toplam nem taşınımı", birim: "kg/m/s", alan: () => ["ivt"], pal: () => esik([150, 250, 350, 500, 650, 800, 1000], ["#22587a", "#238fa3", "#33bd86", "#d6d63f", "#f6992b", "#e14328", "#b92391"]), b: 0, grup: "Nem ve yağış" },
    tcw: { ad: "Yağışa geçebilir su", birim: "kg/m²", alan: () => ["tcw"], pal: () => surekli([4, 8, 12, 16, 20, 25, 30, 35, 40, 50], [[2, "#5a4326"], [8, "#7f7348"], [14, "#3f7560"], [20, "#22a07f"], [28, "#2fb6e0"], [36, "#3f6cf0"], [46, "#8a3fe0"], [60, "#f08fe0"]]), b: 0, grup: "Nem ve yağış" },
    cape: { ad: "CAPE", uzun: "CAPE, kararsızlık enerjisi", birim: "J/kg", alan: () => ["cape"], pal: () => esik([50, 100, 200, 400, 700, 1000, 1500, 2500], ["#24506e", "#2a8f9f", "#4cb86a", "#d8d441", "#f7a02c", "#ea5a25", "#cc2240", "#b03bd0"]), b: 0, grup: "Dinamik" },
    cin: { ad: "CIN", uzun: "CIN, yükselmeyi engelleyen enerji", birim: "J/kg", alan: () => ["cin"], pal: () => ({ e: [-200, -150, -100, -75, -50, -25, -10], r: [...["#e25bd0", "#c92a4a", "#ec6a27", "#f3b431", "#8cc152", "#2f9d95", "#27597a"].map(hex), null] }), b: 0, grup: "Dinamik" },
    sst: { ad: "Deniz yüzeyi sıcaklığı", su: true, birim: "°C", alan: () => ["sst"], tek: true, pal: () => surekli(seri(-1, 29, 1), yay(-2, 30)), b: 1, grup: "Deniz" },
    ssta: { ad: "Deniz sıcaklığı farkı", su: true, uzun: "Deniz yüzeyi sıcaklığının normalden farkı", birim: "°C", alan: () => ["sst", "iklim/sst"], tek: true, hesap: (G) => C.sapma(G[0], G[1]), pal: () => iki([0.5, 1, 1.5, 2, 3, 4, 5]), b: 1, isaret: true, ref: true, grup: "Deniz" },
    zs: { ad: "Yükseklik belirsizliği", uzun: "Yüksekliğinde üyelerin dağılımı (standart sapma)", d: [500], birim: "m", alan: (d) => [`z${d}s`], pal: () => YAYILIM([10, 20, 35, 50, 75, 100, 140, 180]), b: 0, topluluk: true, grup: "Topluluk" },
    ts: { ad: "Sıcaklık belirsizliği", uzun: "Sıcaklığında üyelerin dağılımı (standart sapma)", d: [850], birim: "°C", alan: (d) => [`t${d}s`], pal: () => YAYILIM([0.5, 1, 1.5, 2, 3, 4, 5, 7]), b: 1, topluluk: true, grup: "Topluluk" },
    msls: { ad: "Basınç belirsizliği", uzun: "Yer basıncında üyelerin dağılımı (standart sapma)", birim: "hPa", alan: () => ["msls"], pal: () => YAYILIM([1, 2, 3, 5, 7, 10, 13, 17]), b: 1, topluluk: true, grup: "Topluluk" },
    blok: { ad: "Blokaj bölgeleri", birim: "", alan: () => ["blok"], pal: () => esik([0.5, 1.5], ["#6b5a2a", "#e0a030"]), b: 0, kesik: true, grup: "Dinamik", not: "500 hPa akışının ters döndüğü yerdir. Parlak renk tahminde en az dört gün süren ters akışı gösterir; kalıcı blokaj için beş gün aranır." },
    // yalnız senaryo ürünlerinde: model ailelerinin farkı ve üye yayılımına oranı
    ayz: { ad: "500 hPa ayrışması", uzun: "GEFS eksi ECMWF, 500 hPa yüksekliği", birim: "m", alan: () => ["z500"], pal: () => Z_FARK(500), b: 0, isaret: true, ozel: true },
    ayt: { ad: "850 hPa ayrışması", uzun: "GEFS eksi ECMWF, 850 hPa sıcaklığı", birim: "°C", alan: () => ["t850"], pal: () => iki([1, 2, 3, 4, 6, 8, 10]), b: 1, isaret: true, ozel: true },
    // yapay zekâ haritaları: motorun yazdığı farklar; uzak dönemde sapma küçülür, ölçek de inceltilir
    ...Object.fromEntries([["yzz", "500 hPa farkı", "500 hPa yüksekliğinin normalden farkı", "z500n", "m", 0, [20, 50, 80, 120, 160, 200, 260, 320], [10, 20, 35, 50, 75, 100, 140, 180]], ["yzt", "850 hPa sıcaklık farkı", "850 hPa sıcaklığının normalden farkı", "t850n", "°C", 1, [1, 2, 3, 4, 6, 8, 10, 13, 16], [0.5, 1, 1.5, 2, 3, 4, 6, 8]], ["yzp", "Basınç farkı", "Yer basıncının normalden farkı", "msln", "hPa", 1, [2, 4, 7, 10, 15, 20, 28, 36], [1, 2, 3, 4.5, 6, 9, 12, 16]]].flatMap(([f, ad, uz, a, birim, b, e, u]) => [[f, e], [f + "u", u]].map(([q, L]) => [q, { ad, uzun: uz, birim, alan: () => [a], pal: () => iki(L), b, isaret: true, yz: true }]))),
    yzy: { ad: "Yağış eğilimi", uzun: "Yağışın normale oranı", birim: "%", alan: () => ["yagn"], pal: () => ikiKol([40, 60, 75, 90, 110, 125, 150, 200], "kuru", "yas"), b: 0, yz: true, not: "100 normaldir. Eğilimdir; miktar ya da kar hükmü vermez." },
    yzb: { ad: "Blokaj payı", uzun: "Blokaj gösteren üyelerin payı", birim: "%", alan: () => ["blokp"], pal: () => esik([10, 20, 30, 40, 50, 65, 80], ["#4a4028", "#6f5a28", "#94742a", "#b88f30", "#d9ab3e", "#f0c964", "#ffe9ad"]), b: 0, yz: true, not: "500 hPa akışının ters döndüğü üyelerin payıdır; olasılık değildir." },
    // ECMWF 46 gün: yalnız haftalık sapma yayımlanır; normali modelin kendi geçmiş tahminleridir
    hbp: { ad: "Basınç farkı", uzun: "Yer basıncının model ikliminden farkı", birim: "hPa", alan: () => ["msln"], pal: () => iki([1, 2, 3, 4.5, 6, 9, 12, 16]), b: 1, isaret: true, hafta46: true },
    hbt: { ad: "2 metre sıcaklık farkı", uzun: "2 metre sıcaklığının model ikliminden farkı", birim: "°C", alan: () => ["t2mn"], pal: () => iki([0.5, 1, 1.5, 2, 3, 4, 6, 8]), b: 1, isaret: true, hafta46: true },
    hby: { ad: "Haftalık yağış farkı", uzun: "Haftalık yağışın model ikliminden farkı", birim: "mm/hafta", alan: () => ["tpn"], pal: () => ikiKol([-40, -20, -10, -5, -2, 2, 5, 10, 20, 40], "kuru", "yas"), b: 1, isaret: true, hafta46: true },
    ayp: { ad: "Basınç ayrışması", uzun: "GEFS eksi ECMWF, yer basıncı", birim: "hPa", alan: () => ["msl"], pal: () => iki([1, 2, 4, 6, 9, 13, 18]), b: 1, isaret: true, ozel: true },
  };
  function vort(u, w) {
    const { nx, ny, d } = u, U = u.v, V = C.uyar(w, u).v, v = new Float32Array(nx * ny).fill(NaN), RAD = Math.PI / 180, h = Math.max(1, Math.round(1 / d)), dy = 2 * h * d * RAD * C.R * 1000;
    for (let j = h; j < ny - h; j++) { const la = (u.la - j * d) * RAD, dx = dy * Math.cos(la); for (let i = h; i < nx - h; i++) { const k = j * nx + i; v[k] = 1e5 * ((V[k + h] - V[k - h]) / dx - (U[k - h * nx] - U[k + h * nx]) / dy + (U[k] * Math.tan(la)) / (C.R * 1000)); } }
    return { ...u, v };
  }
  // --- üste binen katmanlar ---
  const UST = {
    izobar: { yumusat: 1, ad: "Basınç çizgileri", alan: () => ["msl"], ara: (yakin) => (yakin ? 2 : 4), kalin: 20, renk: "#ffffff", w: 1.2, birim: "hPa" },
    zc: { ad: "Yükseklik çizgileri", duzey: true, alan: (d) => [`z${d}`], ara: (_, d) => Z_ARA[d], kalin: 0, renk: "#0b0d12", kasa: "rgba(255,255,255,.55)", w: 1.5, birim: "m" },
    tc: { ad: "Sıcaklık çizgileri", duzey: true, alan: (d) => [`t${d}`], ara: () => 4, kalin: 0, renk: "#ffe08a", kesik: [5, 4], w: 1, birim: "°C" },
    kalc: { ad: "Kalınlık çizgileri", alan: () => ["z500", "z1000"], hesap: (G) => C.fark(G[0], G[1]), ara: () => 60, kalin: 0, renk: "#ffb3c8", kesik: [6, 4], w: 1.1, birim: "m" },
    jet: { ad: "Jet çizgileri, 250 hPa", alan: () => ["u250", "v250"], hesap: (G) => C.hiz(G[0], G[1]), dizi: [30, 45, 60, 75, 90], renk: "#ff9d2e", w: 1.4, birim: "m/s" },
    ruzgar: { ad: "Rüzgâr okları", duzey: true, alan: (d) => (d ? RZ(d) : ["u10", "v10"]), ok: true },
    merkez: { ad: "Yüksek ve alçak basınç", isaret: true },
    iz: { ad: "Merkezlerin yolu", isaret: true },
    onceki: { ad: "24 saat önceki sınır", isaret: true },
    blokaj: { ad: "Blokaj bölgesi", alan: () => ["blok"], tara: true },
  };
  // --- hazır haritalar: dolgu, düzey, üst katmanlar, istenirse ürün ---
  const HAZIR = [
    { ad: "850 hPa sıcaklık ve basınç", f: "t", d: 850, u: ["izobar", "merkez"], g: "Ana haritalar" },
    { ad: "500 hPa ve yer basıncı", f: "z", d: 500, u: ["izobar", "merkez"], g: "Ana haritalar" },
    { ad: "500 hPa sıcaklık ve yükseklik", f: "t", d: 500, u: ["zc"], g: "Ana haritalar" },
    { ad: "Yer basıncı ve siklonlar", f: "msl", u: ["izobar", "merkez", "iz"], g: "Ana haritalar" },
    { ad: "250 hPa jet akımı", f: "ruz", d: 250, u: ["zc", "ruzgar"], g: "Ana haritalar" },
    { ad: "300 hPa jet akımı", f: "ruz", d: 300, u: ["zc", "ruzgar"], g: "Ana haritalar" },
    { ad: "850 hPa sıcaklık farkı", f: "ta", d: 850, u: ["izobar"], g: "Normalden fark" },
    { ad: "500 hPa yükseklik farkı", f: "za", d: 500, u: ["zc"], g: "Normalden fark" },
    { ad: "Yer basıncı farkı", f: "msla", u: ["izobar"], g: "Normalden fark" },
    { ad: "Haftalık 850 hPa sıcaklık farkı", f: "ta", d: 850, u: ["izobar"], h: true, g: "Normalden fark" },
    { ad: "Haftalık 500 hPa yükseklik farkı", f: "za", d: 500, u: ["zc"], h: true, g: "Normalden fark" },
    { ad: "Haftalık basınç farkı", f: "msla", u: ["izobar"], h: true, g: "Normalden fark" },
    { ad: "Basınç farkı, 6 hafta", f: "hbp", u: [], h: true, g: "ECMWF 46 gün, haftalık", urun: "ec46" },
    { ad: "2 metre sıcaklık farkı, 6 hafta", f: "hbt", u: [], h: true, g: "ECMWF 46 gün, haftalık", urun: "ec46" },
    { ad: "Yağış farkı, 6 hafta", f: "hby", u: [], h: true, g: "ECMWF 46 gün, haftalık", urun: "ec46" },
    { ad: "850 hPa rüzgâr ve sıcaklık taşınımı", f: "tas", d: 850, u: ["ruzgar", "tc"], g: "Dinamik" },
    { ad: "Blokaj bölgeleri", f: "za", d: 500, u: ["zc", "blokaj"], g: "Dinamik" },
    { ad: "700 hPa dikey hız", f: "w", d: 700, u: ["izobar"], g: "Dinamik" },
    { ad: "Potansiyel vortisite, 300 hPa", f: "pv", d: 300, u: ["ruzgar"], g: "Dinamik" },
    { ad: "Basınç değişimi, 12 saat", f: "dp12", u: ["izobar"], g: "Dinamik" },
    { ad: "Basınç değişimi, 24 saat", f: "dp24", u: ["izobar"], g: "Dinamik" },
    { ad: "1000–500 hPa kalınlığı", f: "kal", u: ["izobar"], g: "Dinamik" },
    { ad: "CAPE", f: "cape", u: ["izobar"], g: "Dinamik" },
    { ad: "CIN", f: "cin", u: [], g: "Dinamik", urun: "gfs" },
    { ad: "Toplam yağış", f: "tp", u: ["izobar"], g: "Yağış, kar ve nem" },
    { ad: "24 saatlik yağış", f: "tp24", u: ["izobar"], g: "Yağış, kar ve nem" },
    { ad: "Kar birikimi", f: "sf", u: ["izobar"], g: "Yağış, kar ve nem" },
    { ad: "Kar örtüsü", f: "kar", u: [], g: "Yağış, kar ve nem" },
    { ad: "Nem taşınımı (IVT)", f: "ivt", u: ["izobar"], g: "Yağış, kar ve nem" },
    { ad: "700 hPa bağıl nem", f: "r", d: 700, u: ["zc"], g: "Yağış, kar ve nem" },
    { ad: "Donma seviyesi", f: "sifir", u: [], g: "Yağış, kar ve nem" },
    { ad: "Islak termometre, 2 metre", f: "yas", d: 2, u: [], g: "Yağış, kar ve nem" },
    { ad: "Deniz etkili kar göstergesi", f: "deniz", u: ["ruzgar"], ud: 850, gor: "turkiye", g: "Deniz" },
    { ad: "Deniz–850 hPa sıcaklık farkı", f: "dt", u: ["izobar"], g: "Deniz" },
    { ad: "Deniz yüzeyi sıcaklığı", f: "sst", u: [], g: "Deniz" },
    { ad: "Deniz yüzeyi sıcaklık farkı", f: "ssta", u: [], g: "Deniz" },
    { ad: "500 hPa belirsizliği", f: "zs", d: 500, u: ["zc"], g: "Belirsizlik ve model farkı", urun: "ecort" },
    { ad: "850 hPa sıcaklık belirsizliği", f: "ts", d: 850, u: ["izobar"], g: "Belirsizlik ve model farkı", urun: "ecort" },
    { ad: "Basınç belirsizliği", f: "msls", u: ["izobar"], g: "Belirsizlik ve model farkı", urun: "ecort" },
    { ad: "Model farkı, 850 hPa sıcaklık", f: "t", d: 850, u: [], g: "Belirsizlik ve model farkı", fark: true },
    { ad: "Model farkı, 500 hPa yükseklik", f: "z", d: 500, u: [], g: "Belirsizlik ve model farkı", fark: true },
    { ad: "Model farkı, yer basıncı", f: "msl", u: [], g: "Belirsizlik ve model farkı", fark: true },
  ];
  // iki ürünün farkı için ölçek: alanın kendi fark ölçeği
  // iki motorun farkı tahminin kendisinden küçüktür: kendi ölçeği
  const motorPal = (f) => iki({ yzz: [2, 5, 10, 15, 20, 30], z: [2, 5, 10, 15, 20, 30], yzt: [0.1, 0.2, 0.4, 0.6, 1, 1.5], t: [0.1, 0.2, 0.4, 0.6, 1, 1.5] }[f.replace(/u$/, "")] || [0.2, 0.5, 1, 1.5, 2, 3]);
  const farkPal = (f, d) => (K[f] && (K[f].yz || K[f].hafta46) ? (K[f].isaret ? K[f].pal(d) : iki([5, 10, 20, 30, 45, 60])) : f === "z" || f === "za" || f === "zs" ? Z_FARK(d) : f === "ruz" ? iki([2, 4, 7, 10, 15, 20, 30]) : f === "msl" || f === "msla" || f.startsWith("dp") || f === "msls" ? iki([1, 2, 4, 6, 9, 13, 18]) : f === "r" ? iki([5, 10, 20, 30, 40, 60]) : /^(tp|sf|kar)/.test(f) ? iki([1, 2, 5, 10, 20, 30, 50]) : f === "ivt" ? iki([50, 100, 150, 250, 350, 500]) : f === "sifir" ? iki([100, 200, 400, 600, 1000, 1500]) : f === "cape" || f === "cin" ? iki([50, 100, 200, 400, 700, 1000]) : f === "kal" ? Z_FARK(500) : f === "tcw" ? iki([1, 2, 4, 6, 10, 15]) : f === "w" || f === "pv" ? iki([0.2, 0.4, 0.7, 1, 1.5, 2.5]) : iki([1, 2, 3, 4, 6, 8, 11]));
  // değer → renk: sınırlar arasında ikili arama yerine sık tablo
  function tablo(p) {
    const n = 4096, a = p.e[0], b = p.e.at(-1), k = (n - 1) / (b - a || 1), T = new Uint32Array(n + 2), renk = (c) => (c ? (255 << 24) | (c[2] << 16) | (c[1] << 8) | c[0] : 0);
    const R = p.r.map(renk), sinif = (v) => { let i = 0; while (i < p.e.length && v >= p.e[i]) i++; return i; };
    for (let i = 0; i < n; i++) T[i + 1] = R[sinif(a + (i + 0.5) / k)]; T[0] = R[0]; T[n + 1] = R.at(-1);
    return { T, a, k, n, sinif };
  }
  const css = (c) => (c ? `rgb(${c.join()})` : "transparent");
  const sayi = (v, b = 0, isaret = false) => { if (!Number.isFinite(v)) return "veri yok"; const s = Math.abs(v).toLocaleString("tr-TR", { minimumFractionDigits: b, maximumFractionDigits: b, useGrouping: Math.abs(v) >= 1e4 }), sifir = !+Math.abs(v).toFixed(b); return (sifir ? "" : v < 0 ? "−" : isaret ? "+" : "") + s; };
  const adi = (f, d, kisa) => { const k = K[f]; return `${f === "yas" ? (d === 2 ? "2 metre " : `${d} hPa `) : k.d && d ? `${d} hPa ` : ""}${(kisa ? k.ad : k.uzun || k.ad).replace(/^./, (c) => (k.d && d ? c.toLocaleLowerCase("tr") : c))}`; };
  // alanın ekranda okunan adı; katalogdaki kısaltma hiçbir yerde görünmez
  const ADLAR = { msl: "yer basıncı", t2: "2 metre sıcaklığı", tp: "yağış", sf: "kar yağışı", kar: "yerdeki kar", blok: "blokaj", blokp: "blokaj payı", yagn: "yağış eğilimi", dt: "deniz ile hava sıcaklığı farkı", sst: "deniz yüzeyi sıcaklığı", ivt: "nem taşınımı", cape: "kararsızlık enerjisi", sifir: "sıfır derece yüksekliği", yas2: "2 metre yaş termometre sıcaklığı", deniz: "deniz etkili kar göstergesi", u10: "10 metre rüzgârı", v10: "10 metre rüzgârı", tcw: "havadaki toplam nem", su: "havadaki toplam su", ivtu: "nem taşınımının yönü", ivtv: "nem taşınımının yönü" }, TURU = { z: "yüksekliği", t: "sıcaklığı", u: "rüzgârı", v: "rüzgârı", w: "düşey hareketi", r: "bağıl nemi", q: "özgül nemi", vo: "dönmesi", pv: "potansiyel vortisitesi", yas: "yaş termometre sıcaklığı" };
  const alanAdi = (a) => { const f = (x) => { const m = /^([a-z]+?)(\d{3,4})$/.exec(x); return ADLAR[x] || (m && TURU[m[1]] ? `${+m[2]} hPa ${TURU[m[1]]}` : ""); }, ek = { n: "normalden farkı", s: "belirsizliği", b: "hata payı" }[a.slice(-1)]; return f(a) || (f(a.slice(0, -1)) && ek ? `${f(a.slice(0, -1))}, ${ek}` : "öbür alanlar"); };
  // ürünün (ve verilirse alanlarının) bu sabah neden olmadığı; katalogda yazmıyorsa "Bu sabah üretilmedi"
  const buyuk = (x) => String(x).replace(/^./, (c) => c.toLocaleUpperCase("tr")).replace(/\.$/, "");
  const dusen = (kat, u, alanlar, yoksa = "Bu sabah üretilmedi") => { const L = (kat.eksik || []).filter((x) => x.urun === u && x.neden && (!alanlar || alanlar.includes(x.alan)) && !kat.alan[`${u}/${x.alan}`]), al = ((kat.alinmayan || {})[u] || []).some((a) => !alanlar || alanlar.includes(a)); return L.length ? buyuk((L.find((x) => !x.saat) || L[0]).neden) : al ? "Günlük harita paketine alınmıyor" : yoksa; };
  // belgelerin iç adları ekranda sade: eski/yeni motor ile 7I/7J, temel/geliştirilen tahmindir
  const SADE = [[/yeni motorun/g, "geliştirilen tahminin"], [/eski motorun/g, "temel tahminin"], [/yeni motor/g, "geliştirilen tahmin"], [/eski motor/g, "temel tahmin"], [/7I'n[ıi]n/g, "temel tahminin"], [/7J'n[ıi]n/g, "geliştirilen tahminin"], [/7I(?![a-z])/g, "temel tahmin"], [/7J(?![a-z])/g, "geliştirilen tahmin"]];
  const sade = (t) => SADE.reduce((s, [a, b]) => s.replace(a, b), String(t)).replace(/^[a-zçğıöşü]/, (c) => (/^7|motor/.test(String(t).slice(0, 12)) ? c.toLocaleUpperCase("tr") : c));
  return { sade, alanAdi, dusen, buyuk, RZ, DUZEY, K, UST, HAZIR, Z_ARA, farkPal, motorPal, tablo, css, sayi, adi, iki, KOL, NOTR };
})();
if (typeof module !== "undefined") module.exports = HMK;
