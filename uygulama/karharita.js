// Kar haritası: yerde biriken, yağan ve tutan kar; ilçe ilçe, saat saat. Veri: forecast/karharita (havadrm/analysis/kar_harita.py)
const KARHARITA = (() => {
  let $, esc, fmt, saat, pct, yas, buyuk, IKON;                    // app.js'in yardımcıları, kurulumda verilir
  const KOD = Array.from({ length: 92 }, (_, i) => String.fromCharCode(35 + i)).filter((c) => !"\\<&".includes(c)).join("");
  const G = KIZGARA, SINIR = [1, 1.5, 4.5, 9.5, 19.5, 29.5],          // yazılan yuvarlak sayı hep kendi renginde: 1 | 2–4 | 5–9 | 10–19 | 20–29 | 30+
    TSINIR = [0.1, 0.35, 0.65], TAD = ["tutmaz", "az tutar", "yarısı tutar", "çoğu tutar"];
  // harita birimi: 1 birim ≈ 111 m. Görünümler 4:3
  const GOR = { il: [262, 102, 1530, 1147.5], merkez: [700, 548, 700, 525] };
  const MER = new Set("Fatih Beşiktaş Şişli Beyoğlu Kâğıthane Sarıyer Eyüpsultan Gaziosmanpaşa Sultangazi Bayrampaşa Esenler Bağcılar Bahçelievler Güngören Zeytinburnu Bakırköy Küçükçekmece Başakşehir Avcılar Beylikdüzü Esenyurt Kadıköy Üsküdar Ümraniye Ataşehir Maltepe Kartal Sancaktepe Sultanbeyli Çekmeköy Beykoz Adalar".split(" "));
  const ILK = { fatih: "Fatih", besiktas: "Beşiktaş", sariyer: "Sarıyer", arnavutkoy: "Arnavutköy", catalca: "Çatalca", silivri: "Silivri", buyukcekmece: "Büyükçekmece", bakirkoy: "Bakırköy", florya: "Bakırköy", kadikoy: "Kadıköy", beykoz: "Beykoz", cekmekoy: "Çekmeköy", pendik: "Pendik", sile: "Şile", adalar: "Adalar" };
  let kok = null, d = null, gec = [], ornek = false, tur = "yer", gor = "merkez", kare = 0, sec = null, tim = null, araci = null;
  const D8 = new Map(), yollar = new Path2D(ILCE.map((q) => q.d).join(""));
  const no = (() => { const a = new Int16Array(G.nx * G.ny).fill(-1); let n = 0; G.m.forEach((h, j) => { [...h].flatMap((c) => [...parseInt(c, 16).toString(2).padStart(4, "0")]).slice(-G.nx).forEach((b, i) => { if (b === "1") a[j * G.nx + i] = n++; }); }); return a; })();
  const hucreSayisi = no.reduce((n,v)=>n+(v>=0),0);
  function uygun(doc){
    const n=doc.an?.length;
    const seri=arr=>Array.isArray(arr)&&arr.length===n&&arr.every(v=>Number.isFinite(v)&&v>=0);
    const alan=arr=>Array.isArray(arr)&&arr.length===n&&arr.every(x=>typeof x==="string"&&x.length===hucreSayisi&&[...x].every(c=>KOD.includes(c)));
    return n>0&&doc.an.every(t=>Number.isFinite(Date.parse(t)))&&doc.ilce?.[doc.enc]&&
      alan(doc.taze)&&alan(doc.yer)&&(!doc.once||alan(doc.kal))&&(!doc.kal||alan(doc.kal))&&
      ILCE.every(({ad})=>{const q=doc.ilce[ad];return q&&seri(q.t)&&seri(q.y)&&(!doc.once||seri(q.k))&&(!q.k||seri(q.k));});
  }
  const coz = (s) => { if (!D8.has(s)) { const a = new Float32Array(s.length); for (let i = 0; i < s.length; i++) { const k = KOD.indexOf(s[i]); a[i] = k < 40 ? k / 2 : k - 20; } D8.set(s, a); if (D8.size > 120) D8.delete(D8.keys().next().value); } return D8.get(s); };
  const cm = (v) => (v < 0.1 ? "0" : v < 1 ? "<1" : String(Math.round(v))), sayi = (v) => (v < 0.1 ? "tutmaz" : v < 1 ? "1 cm'den az" : `${cm(v)} cm`);
  const gunSaat = (iso) => { const t = new Date(iso); return `${fmt(ornek ? { day: "numeric", month: "short" } : { weekday: "short" }).format(t)} ${saat(t)}`; };
  const renk = (ad) => { const e = document.createElement("i"); e.style.color = `var(${ad})`; e.hidden = true; kok.append(e); const c = getComputedStyle(e).color; e.remove(); const x = document.createElement("canvas").getContext("2d", { willReadFrequently: true }); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3); };
  // her pikselin dört komşu hücresi ve ağırlığı görünüm başına bir kez hesaplanır
  const HZ = {};
  function hazir(w, h) {
    const k = gor + w + "-" + h; if (HZ[k]) return HZ[k];
    const [x0, y0, bw, bh] = GOR[gor], N = new Int16Array(w * h * 4), A = new Float32Array(w * h * 4);
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
      const u = (x0 + (i + 0.5) * bw / w - G.x0) / G.dx, v = (y0 + (j + 0.5) * bh / h - G.y0) / G.dy, a = Math.floor(u), b = Math.floor(v), p = (j * w + i) * 4; let t = 0;
      for (let q = 0; q < 4; q++) { const c = a + (q & 1), r = b + (q >> 1), n = c < 0 || r < 0 || c >= G.nx || r >= G.ny ? -1 : no[r * G.nx + c], g = n < 0 ? 0 : (q & 1 ? u - a : 1 - u + a) * (q >> 1 ? v - b : 1 - v + b); N[p + q] = Math.max(0, n); A[p + q] = g; t += g; }
      if (t > 0) for (let q = 0; q < 4; q++) A[p + q] /= t;
    }
    return (HZ[k] = { N, A });
  }
  function boya() {
    const c = kok.querySelector("canvas"), w = c.width, h = c.height, x = c.getContext("2d"), { N, A } = hazir(w, h), im = x.createImageData(w, h), P = im.data, Y = coz((tur === "tut" && d.kal ? d.kal : d.yer)[kare]), F = coz(d.taze[kare]);
    const R = (tur === "tut" ? ["--kt0", "--kt1", "--kt2", "--kt3"] : ["--kc1", "--kc2", "--kc3", "--kc4", "--kc5", "--kc6"]).map(renk), V = tur === "taze" ? F : Y;
    const ara = (Z, p) => Z[N[p]] * A[p] + Z[N[p + 1]] * A[p + 1] + Z[N[p + 2]] * A[p + 2] + Z[N[p + 3]] * A[p + 3] + 1e-4;      // sınırdaki eşit değerler yuvarlama yüzünden benek benek olmasın
    for (let i = 0, p = 0; i < w * h; i++, p += 4) {
      let k = -1;
      if (tur === "tut") { const f = ara(F, p); if (f >= 1) { const o = Math.round(100*Math.min(1,ara(Y,p)/f))/100; k = 0; while (k < 3 && o >= TSINIR[k]) k++; } } else { const v = ara(V, p); while (k < 5 && v >= SINIR[k + 1]) k++; }
      if (k >= 0) { P[p] = R[k][0]; P[p + 1] = R[k][1]; P[p + 2] = R[k][2]; P[p + 3] = 255; }
    }
    if (!araci || araci.width !== w) { araci = document.createElement("canvas"); araci.width = w; araci.height = h; }
    araci.getContext("2d").putImageData(im, 0, 0);
    const [x0, y0, bw] = GOR[gor], z = w / bw;
    x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, w, h); x.save(); x.setTransform(z, 0, 0, z, -x0 * z, -y0 * z); x.clip(yollar); x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(araci, 0, 0); x.restore();
  }
  const kalan = (q, k) => (q.t[k] >= 1 ? Math.min(1, (q.k || q.y)[k] / q.t[k]) : null);      // yalnız bu yağışın yerde kalan payı
  const deger = (ad) => { const q = d.ilce[ad]; return tur === "yer" ? q.y[kare] : tur === "taze" ? q.t[kare] : kalan(q, kare); };
  const yaz = (v) => (v == null ? "–" : tur === "tut" ? pct(v) : esc(cm(v)));
  function ust() {
    const [x0, y0, bw, bh] = GOR[gor], px = bw / (kok.querySelector(".kmap").clientWidth || 390), L = [], B = [];
    const sira = [...ILCE].filter((q) => q.o[0] > x0 && q.o[0] < x0 + bw && q.o[1] > y0 && q.o[1] < y0 + bh).sort((a, b) => (b.ad === sec) - (a.ad === sec) || b.o[2] - a.o[2]);
    for (const q of sira) {
      const w = Math.max(q.ad.length*7.6,44)*px, h = 35*px, x=q.o[0], y=q.o[1];
      if(x-w/2<x0+3*px||x+w/2>x0+bw-3*px)continue;
      if (y - h / 2 < y0 + (x - w / 2 < x0 + 134 * px || x + w / 2 > x0 + bw - (gor === "il" ? 156 : 100) * px ? 74 : 6) * px || y + h / 2 > y0 + bh - 4 * px) continue;
      if (B.some((b) => Math.abs(b[0] - x) < (b[2] + w) / 2 && Math.abs(b[1] - y) < (b[3] + h) / 2)) continue;
      B.push([x, y, w, h]); L.push(`<text x="${x}" y="${y - 2 * px}" font-size="${12 * px}" stroke-width="${3.5 * px}">${esc(q.ad)}</text><text x="${x}" y="${y + 13 * px}" font-size="${15 * px}" stroke-width="${4 * px}" font-weight="800">${yaz(deger(q.ad))}</text>`);
    }
    const s = ILCE.find((q) => q.ad === sec);
    kok.querySelector(".kust").innerHTML = `<path d="${ILCE.map((q) => q.d).join("")}" fill="none" stroke="var(--ink)" stroke-opacity=".28" stroke-width="${px}"/>${s ? `<path d="${s.d}" fill="none" stroke="var(--ink)" stroke-width="${2.4 * px}"/>` : ""}<g text-anchor="middle" fill="var(--ink)" stroke="var(--bg)">${L.join("")}</g>`;
  }
  function ciz() {
    boya(); ust();
    const t = new Date(d.an[kare]);
    kok.querySelector(".kdamga").innerHTML = `<b>${saat(t)}</b>${esc(fmt(ornek ? { weekday: "short", day: "numeric", month: "short" } : { weekday: "long" }).format(t))}${ornek ? "" : (() => { const s = Math.round((t - Date.now()) / 36e5); return `<br>${s > 0 ? `${s} saat sonra` : s < 0 ? `${-s} saat önce` : "şimdi"}`; })()}`;
    const r = kok.querySelector("input"); r.value = kare; r.setAttribute("aria-valuetext", gunSaat(d.an[kare]));
    saatlik();
  }
  const dur = () => { clearInterval(tim); tim = null; const b = kok && kok.querySelector(".koynat"); if (b) { b.innerHTML = IKON.oynat; b.setAttribute("aria-label", "Oynat"); } };
    // karttaki ilk satır sürgünün saatini anlatır, altı bütün fırtınayı
  function saatlik() {
    const e = kok.querySelector(".ksaat"), x = d.ilce[sec]; if (!e || !x) return;
    const o = kalan(x, kare);
    e.innerHTML = `<span>${esc(gunSaat(d.an[kare]))}</span><span>yerde <b>${esc(cm(x.y[kare]))} cm</b></span><span>yağan <b>${esc(cm(x.t[kare]))} cm</b></span>${o == null ? "" : `<span>kalan <b>${pct(o)}</b></span>`}`;
  }
  const etiket = (k, ad = sec) => (k.durum === "yok" ? "kar yok" : sayi(k.i[ad][0]));
  // aynı kar olayının önceki kayıtları: her güncelleme bir öncekine bağlanır, tarihi kayan yağışın geçmişi kopmaz
  function gecmisi() {
    const G = gec.filter((k) => k.t <= d.generated && (k.durum === "yok" || (k.i && k.i[sec]))).sort((a, b) => (a.t < b.t ? 1 : -1)), L = [], B = 12 * 36e5;
    let a = +new Date(d.bas), b = +new Date(d.son);
    for (const k of G) {
      if (k.durum === "yok") { L.push(k); continue; }
      const p = +new Date(k.bas), q = +new Date(k.son);
      if (Math.min(b, q) - Math.max(a, p) <= 0 && !(Math.abs(p - a) < B && Math.abs(q - b) < B)) break;
      L.push(k); [a, b] = [p, q];
    }
    while (L.length > 1 && L[L.length - 1].durum === "yok" && L[L.length - 2].durum === "yok") L.pop();        // karın ilk göründüğünden önce tek "yok" yeter
    if (L.every((k) => k.durum === "yok")) return [];
    const S = []; for (const k of L.reverse()) if (!S.length || etiket(S[S.length - 1]) !== etiket(k)) S.push(k);
    return S;
  }
  function kart() {
    const x = d.ilce[sec], sat = (a, b) => `<dt>${a}</dt><dd>${b}</dd>`, var_ = x.f >= 0.5 || x.mx >= 0.5, o = x.t.length ? kalan(x, x.t.length - 1) : null;
    const M = Object.entries(x.mod).sort((a, b) => b[1] - a[1]), fark = M.length ? M[0][1] - M[M.length - 1][1] : 0;
    const kal = x.mx < 1 ? "" : x.git ? `${esc(gunSaat(x.git))} civarına kadar` : "Gösterdiğim sürenin sonunda hâlâ yerde";
    const tepe = d.an.reduce((m, t, i) => (Math.abs(new Date(t) - new Date(x.en)) < Math.abs(new Date(d.an[m]) - new Date(x.en)) ? i : m), 0);
    kok.querySelector(".kkart").innerHTML = `<h3>${esc(sec)}</h3><div class="ksaat num"></div>` + (!var_ ? `<p style="margin-top:8px">Bu ilçede kar beklemiyorum.</p>` : `
      <div class="kbas"><div><h4>Fırtına boyunca en fazla</h4><button type="button" class="ktepe">${esc(gunSaat(x.en))}: haritada göster</button></div><b class="num">${esc(sayi(x.mx))}</b></div>
      <dl>${sat("Olabilecek", `<b>${x.ar[0]}–${x.ar[1]} cm</b>`)}${sat("Yağan", `Toplam ${esc(sayi(x.f).replace("tutmaz", "1 cm'den az"))} (hepsi tutsa)`)}${x.eski >= 0.5 ? sat("Eski kar", `Bu yağış başlarken yerde ${esc(sayi(x.eski))} var; en fazla değere dahil`) : ""}${o == null ? "" : sat("Sonunda", `Yağanın ${pct(o)} kadarı hâlâ yerde`)}${x.mt && Math.abs(x.ust - x.alt) >= 1 ? sat("Yükseklik", `${x.mt[0]} metrede ${esc(sayi(x.alt))}, ${x.mt[1]} metrede ${esc(sayi(x.ust))}`) : ""}${x.bas ? sat("Kar saati", `${esc(gunSaat(x.bas))} – ${d.acik && x.son >= d.son ? "bitişi görünmüyor" : esc(gunSaat(x.son))}`) : ""}${kal ? sat("Yerde kalır", kal) : ""}${sat("Modeller", (M.length < 2 ? `Yalnız ${esc(M.length ? M[0][0] : "bir model")} var; karşılaştırma yapamıyorum.` : `${M.map(([m, v]) => `${esc(m)} ${esc(cm(v))}`).join(", ")} cm. ${fark < 1.5 ? "Birbirine yakınlar." : fark > Math.max(4, x.mx) ? "Anlaşamıyorlar." : "Miktarda ayrılıyorlar."}`) + ((d.yarim || []).length ? ` ${esc(d.yarim.join(", "))} bu saatleri kapsamıyor.` : ""))}</dl>`);
    const kt = kok.querySelector(".ktepe"); if (kt) kt.onclick = () => { dur(); kare = tepe; ciz(); kok.querySelector(".kmap").scrollIntoView({ block: "center" }); };
    saatlik();
    const e = kok.querySelector(".kgun"); e.hidden = ornek;
    if (ornek) return;
    const L = gecmisi(), s = L[L.length - 1], p = L[L.length - 2], us = Math.max(1, ...L.map((k) => (k.i ? k.i[sec][0] : 0)));
    e.innerHTML = `<h3>Güncellemeler</h3><p class="soft small">${!s ? "Bu karın ilk haritası. Her güncellemede miktarın nasıl değiştiğini burada göreceksin." : p ? `${esc(sec)} için tahmin ${gunSaat(s.t)} güncellemesinde “${esc(etiket(p))}” iken “${esc(etiket(s))}” oldu.` : `${esc(sec)} için tahmin ${gunSaat(s.t)} güncellemesinden beri aynı: ${esc(etiket(s))}.`}</p>`
      + (p ? L.slice(-6).map((k) => `<div class="ksat num"><span>${esc(gunSaat(k.t))}</span><div class="cz"><i style="width:${100 * (k.i ? k.i[sec][0] : 0) / us}%"></i></div><b>${esc(k.durum === "yok" ? "yok" : k.i[sec][0] < 0.1 ? "tutmaz" : `${cm(k.i[sec][0])} cm`)}</b></div>`).join("") : "");
  }
  function liste() {
    const S = Object.entries(d.ilce).filter(([, x]) => x.f >= 0.5 || x.mx >= 0.5).sort((a, b) => b[1].mx - a[1].mx || b[1].f - a[1].f), en = Math.max(1, S.length ? S[0][1].mx : 1), kalan = 39 - S.length;
    const sat = ([ad, x]) => `<button class="ksat num" data-ad="${esc(ad)}" aria-pressed="${ad === sec}"><span>${esc(ad)}</span><div class="cz"><i style="width:${100 * x.mx / en}%"></i></div><b>${x.mx < 0.1 ? "tutmaz" : esc(cm(x.mx)) + " cm"}</b><small>${x.ar[0]}–${x.ar[1]}</small></button>`;
    kok.querySelector(".kliste").innerHTML = `<h3>İlçeler</h3><p class="soft small">Yerdeki en yüksek kalınlık ve olabilecek aralık (cm)${kalan ? `. ${kalan} ilçede kar beklemiyorum` : ""}.</p>` + S.slice(0, 6).map(sat).join("") + (S.length > 6 ? `<details class="cok"><summary><span>Diğer ilçeler (${S.length - 6})</span></summary>${S.slice(6).map(sat).join("")}</details>` : "");
    for (const b of kok.querySelectorAll(".kliste button")) b.onclick = () => { secim(b.dataset.ad); kok.querySelector(".kkart").scrollIntoView({ block: "center" }); };
  }
  function secim(ad) { sec = ad; if (gor === "merkez" && !MER.has(ad)) gorus("il"); for (const b of kok.querySelectorAll(".kliste button")) b.setAttribute("aria-pressed", b.dataset.ad === ad); ust(); kart(); }
  function gorus(g) {
    gor = g; const v = GOR[g].join(" ");
    for (const s of kok.querySelectorAll(".map svg")) s.setAttribute("viewBox", v);
    kok.querySelector(".kyakin").textContent = g === "il" ? "Merkeze yaklaş" : "Tüm il";
    ciz();
  }
  function lejant() {
    const L = tur === "tut" ? ["<%10","%10–34","%35–64","≥%65"].map((t, i) => [`--kt${i}`, buyuk(t)]) : ["1", "2–4", "5–9", "10–19", "20–29", "30+"].map((t, i) => [`--kc${i + 1}`, t + (i === 5 ? " cm" : "")]);
    const e = kok.querySelector(".klej"); e.style.gridTemplateColumns = `repeat(${L.length},1fr)`; e.innerHTML = L.map(([c, t]) => `<span style="--c:var(${c})">${esc(t)}</span>`).join("");
    kok.querySelector(".kacik").textContent = { yer: "O saatte yerde duran karın kalınlığı. Renksiz yerde 1 cm'den az.", taze: "Bu olayda o saate kadar yağan taze kar eşdeğeri. Önceki kar dahil değil. Renksiz alanlar 1 cm altında.", tut: "O saate kadar yağan karın ne kadarı hâlâ yerde. Taze kar 1 cm altında ise oran gösterilmez." }[tur]+" Renk yerel tahmini, yazı ilçe ortalamasını gösterir.";
    for (const b of kok.querySelectorAll(".ktur button")) b.setAttribute("aria-pressed", b.dataset.t === tur);
  }
  function kur() {
    dur(); sec = sec && d.ilce[sec] ? sec : d.ilce[ILK[ilk()]] ? ILK[ilk()] : d.enc;
    // açılışta: şu ana en yakın an; kar henüz başlamadıysa yerdeki karın en yüksek olduğu an
    const en = d.ilce[d.enc], son = d.an.reduce((m,t,i)=>Math.abs(Date.parse(t)-Date.parse(en.en))<Math.abs(Date.parse(d.an[m])-Date.parse(en.en))?i:m,0), simdiki = d.an.findIndex((t) => +new Date(t) >= Date.now());
    kare = !ornek && +new Date(d.bas) <= Date.now() && simdiki >= 0 ? simdiki : son >= 0 ? son : d.an.length - 1;
    kok.innerHTML = `<h2>${ornek ? "Örnek kar haritası" : "Kar haritası"}</h2>${ornek ? `<p class="kornek"><b>Bu bir tahmin değil.</b> 19–24 Şubat 2025 fırtınasının sonradan hesaplanmış haritası. <button type="button" class="kkapat">Örneği kapat</button></p>` : `<p>${esc(d.baslik)}</p>`}
      <div class="bolum ktur" role="group" aria-label="Harita türü"><button data-t="yer">Yerdeki kar</button><button data-t="taze">Yağan kar</button><button data-t="tut">Tutma</button></div>
      <div class="map kmap"><svg aria-hidden="true"><rect x="-500" y="-500" width="3500" height="3000" fill="var(--deniz)"/><path d="${KOMSU}" fill="var(--surf)" stroke="var(--kiyi)" stroke-width="1"/><path d="${ILCE.map((q) => q.d).join("")}" fill="var(--kara)"/></svg><canvas width="800" height="600" role="img" aria-label="İstanbul kar haritası; ilçe değerleri aşağıdaki listede"></canvas><svg class="kust" aria-hidden="true"></svg><div class="kdamga num"></div><button type="button" class="kyakin"></button></div>
      <div class="play"><button type="button" class="koynat"></button><div><input type="range" min="0" max="${d.an.length - 1}" aria-label="Haritanın saati"><div class="eks num"><span>${esc(gunSaat(d.an[0]))}</span><span>${esc(gunSaat(d.an[d.an.length - 1]))}</span></div></div></div>
      <p class="soft small" style="margin-top:4px">Kareler ${d.adim} saat arayla.</p><div class="skala klej num"></div><div class="ind"><button type="button" data-n="kar">Görseli indir</button></div><p class="soft small kacik" style="margin-top:6px"></p><div class="kkart"></div><div class="kgun"></div><div class="kliste"></div>
      ${ornek ? `<p style="margin-top:14px">O fırtınada ölçülen en yüksek kalınlık ve haritanın aynı noktadaki değeri: Atatürk Havalimanı 8 cm (harita 4,5), Sabiha Gökçen 13 (9,5), Sarıyer 11 (9,5), Kartal 6 (6,5).</p>` : d.sonra ? `<p style="margin-top:14px">Bundan sonra ${esc(gunSaat(d.sonra))} civarı yeniden kar görünüyor; o, bu haritada yok.</p>` : ""}
      ${d.once && !ornek ? `<p style="margin-top:14px">Önceki yağıştan yerde kalan kar yerdeki kalınlığa dahil; “Yağan” ve “Tutma” yalnız bu yağışı anlatır.</p>` : ""}${d.bos ? `<p style="margin-top:14px">${d.bos} saatin verisi eksik; o saatlerde kar değişmemiş sayıldı.</p>` : ""}
      <p class="soft small" style="margin-top:14px">Açık ve düz zemin içindir: asfaltta ve işlek yolda daha az, gölgede ve yamaçta daha çok tutar. Dar kar bantları modellerin göremediği kadar küçük olabilir; bant gelince radara bak. Aralık, dört istasyonda ölçülen 22 fırtınayla sınandı (10 olayın 8'i, dışarıda kalanlar daha çoktu); ilçe ilçe sınanmadı. Hesap büyük karları çoğunlukla az söyledi. Beş günden eski kar sayılmaz. İlçe sınırları © OpenStreetMap katkıcıları, yaklaşıktır.</p>`;
    for (const b of kok.querySelectorAll(".ktur button")) b.onclick = () => { tur = b.dataset.t; lejant(); ciz(); };
    kok.querySelector(".kyakin").onclick = () => gorus(gor === "il" ? "merkez" : "il");
    kok.querySelector("input").oninput = (e) => { dur(); kare = +e.target.value; ciz(); };
    kok.querySelector(".koynat").onclick = (e) => { if (tim) return dur(); e.currentTarget.innerHTML = IKON.dur; e.currentTarget.setAttribute("aria-label", "Durdur"); if (kare === d.an.length - 1) kare = -1; tim = setInterval(() => { if (!kok.offsetParent || kare >= d.an.length - 1) return dur(); kare++; ciz(); }, 450); };
    const kp = kok.querySelector(".kkapat"); if (kp) kp.onclick = () => { ornek = false; d = null; sec = null; ver(son_, gec); };
    kok.querySelector(".kmap").onclick = (e) => { if (e.target.closest("button")) return; const r = kok.querySelector("canvas").getBoundingClientRect(), [x0, y0, w, h] = GOR[gor], x = x0 + (e.clientX - r.left) / r.width * w, y = y0 + (e.clientY - r.top) / r.height * h, c = document.createElement("canvas").getContext("2d"), q = ILCE.find((i) => c.isPointInPath(new Path2D(i.d), x, y)); if (q) secim(q.ad); };
    dur(); lejant(); liste(); gorus(MER.has(sec) ? "merkez" : "il"); kart();
  }
  let ilk = () => "fatih";
  const kurulum = (y) => { ({ $, esc, fmt, saat, pct, yas, buyuk, IKON, ilk } = y); };
  let son_ = null, imza = "";
  function ver(doc, G_) {
    kok = $("karharita"); son_ = doc; gec = G_ || [];
    if (ornek) return;
    const taze = doc && yas(doc.generated) < 24 * 60;
    if (!taze || !doc.var) {
      dur(); d = null; imza = "";
      kok.innerHTML = `<p class="soft" style="margin-top:14px">${taze ? "Kar ihtimali belirince ilçe ilçe kar haritası burada kendiliğinden açılır." : "Kar haritası güncel değil; yukarıdaki düğmeyle yenileyebilirsin."}</p><button type="button" class="kornekac">Örneğe bak: Şubat 2025 fırtınası</button>`;
      kok.querySelector(".kornekac").onclick = (e) => { const b = e.currentTarget, ac = () => { if(!uygun(KAR_ORNEK)){b.disabled=false;b.textContent="Örnek verileri eksik";return;} ornek = true; d = KAR_ORNEK; sec = null; kur(); }; if (typeof KAR_ORNEK !== "undefined") return ac(); b.disabled = true; b.textContent = "Örnek yükleniyor…"; const s = document.createElement("script"); s.src = "ornek_kar.js"; s.onload = ac; s.onerror = () => { b.disabled = false; b.textContent = "Yüklenemedi, tekrar dene"; }; document.head.append(s); };
      return;
    }
    const y = doc.generated + JSON.stringify(gec); if (y === imza && d===doc) return;
    if(!uygun(doc)){
      dur(); d=null;imza="";kok.innerHTML='<p role="status">Kar haritası eksik veya ilçe ızgarası uyumsuz. Bu rapor çizilemedi.</p>';return;
    }
    imza = y; d = doc; kur();
  }
  const yenile=()=>{if(d&&kok?.querySelector("canvas"))ciz();};
  if(typeof window!=="undefined"){
    window.addEventListener("resize",yenile);
    window.matchMedia?.("(prefers-color-scheme:dark)")?.addEventListener?.("change",yenile);
    new MutationObserver(yenile).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
  }
  return { kurulum, ver, dur, acik: () => !!d && !ornek };
})();
