// Haritayı ya da diyagramı PNG kart olarak kaydeder: başlık, hüküm, çizim, renk açıklaması, tarih.
// Kaydetme claude.ai'nin "downloads" yeteneğidir; iPhone'da paylaşma ekranı açılır. Yetenek yoksa düğmeler görünmez.
const INDIR = (() => {
  const G = 1080, P = 54, AD = "Figtree", yazi = (k, b) => `${k} ${b}px ${AD}, system-ui, sans-serif`;
  const OZ = ["fill", "fill-opacity", "fill-rule", "stroke", "stroke-opacity", "stroke-width", "stroke-dasharray", "stroke-linecap", "stroke-linejoin", "opacity", "font-size", "font-weight", "letter-spacing", "text-anchor", "dominant-baseline", "paint-order", "display", "visibility", "transform", "transform-origin", "stop-color", "stop-opacity"];
  let font = null, kayit = null;
  // görselin içindeki yazılar için yazı tipi: svg görseli sayfanın yazı tipini göremez
  const fontCss = () => (font = font || Promise.all([["figtree-latin-wght-normal.woff2", "U+0-FF,U+131,U+2000-206F,U+2190-2193,U+2212"], ["figtree-latin-ext-wght-normal.woff2", "U+100-130,U+132-2AF"]].map(async ([d, u]) => {
    const b = new Uint8Array(await (await fetch(d)).arrayBuffer()); let s = ""; for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode(...b.subarray(i, i + 8192));
    return `@font-face{font-family:${AD};font-weight:300 900;src:url(data:font/woff2;base64,${btoa(s)}) format("woff2");unicode-range:${u}}`;
  })).then((L) => L.join("")).catch(() => ""));
  const zeminOf = (e) => { for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (c !== "rgba(0, 0, 0, 0)" && c !== "transparent") return c; } return "#fff"; }; // saydamsa arkasındaki renk
  const bekle = (ms) => new Promise((r) => setTimeout(r, ms));
  async function svgResim(svg, w, h) {
    const k = svg.cloneNode(true), A = [svg, ...svg.querySelectorAll("*")], B = [k, ...k.querySelectorAll("*")];
    A.forEach((e, i) => { const c = getComputedStyle(e); B[i].setAttribute("style", OZ.map((p) => [p, c.getPropertyValue(p)]).filter(([p, v]) => v && !(p === "transform" && v === "none")).map(([p, v]) => `${p}:${v}`).join(";") + (/^(text|tspan)$/.test(e.tagName) ? `;font-family:${AD},system-ui,sans-serif` : "")); });
    k.setAttribute("xmlns", "http://www.w3.org/2000/svg"); k.setAttribute("width", w); k.setAttribute("height", h); k.style.position = "static"; k.style.transform = "none";
    const st = document.createElementNS("http://www.w3.org/2000/svg", "style"); st.textContent = await fontCss(); k.prepend(st);
    const im = new Image(); im.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(new XMLSerializer().serializeToString(k)); await im.decode(); await bekle(120); return im; // bekleme: Safari gömülü yazı tipini geç yükler
  }
  // üst üste duran tuval ve svg katmanlarını sırayla çizer
  async function katmanlar(x, el, X, Y, W) {
    const r = el.getBoundingClientRect(), o = W / r.width, H = r.height * o, zemin = zeminOf(el);
    x.save(); x.beginPath(); x.rect(X, Y, W, H); x.clip(); x.fillStyle = zemin; x.fillRect(X, Y, W, H);
    for (const k of el.querySelectorAll("svg,canvas")) {
      if (k.closest("button") || !k.getClientRects().length) continue; const q = k.getBoundingClientRect(), D = [X + (q.left - r.left) * o, Y + (q.top - r.top) * o, q.width * o, q.height * o];
      x.drawImage(k.tagName === "CANVAS" ? k : await svgResim(k, Math.round(D[2]), Math.round(D[3])), ...D);
    }
    x.restore(); return H;
  }
  const satirla = (x, t, w) => { const L = []; let s = ""; for (const k of t.split(/\s+/)) { if (s && x.measureText(s + " " + k).width > w) { L.push(s); s = k; } else s = s ? s + " " + k : k; } if (s) L.push(s); return L; };
  const hap = (x, X, Y, w, h, r) => { x.beginPath(); x.moveTo(X + r, Y); x.arcTo(X + w, Y, X + w, Y + h, r); x.arcTo(X + w, Y + h, X, Y + h, r); x.arcTo(X, Y + h, X, Y, r); x.arcTo(X, Y, X + w, Y, r); x.closePath(); };
  function lejant(x, el, Y, ink, soft) {
    if (!el) return Y;
    const kendi = getComputedStyle(el).backgroundColor;
    if (kendi !== "rgba(0, 0, 0, 0)" && kendi !== "transparent" && x.canvas.dataset.lejant !== "1") { // lejantın kendi zemini varsa görselde de o zeminde durur
      const c = document.createElement("canvas"); c.width = G; c.height = 700; c.dataset.lejant = "1"; const q = c.getContext("2d"), cs = getComputedStyle(el), h = lejant(q, el, 0, cs.color, cs.color) + 26;
      x.fillStyle = kendi; x.fillRect(0, Y, G, h); x.drawImage(c, 0, 0, G, h, 0, Y, G, h); return Y + h;
    }
    const W = G - 2 * P, serit = el.matches(".skala") ? [...el.children].map((s) => [getComputedStyle(s, "::before").backgroundColor, s.textContent]) : [...el.querySelectorAll(".fs i")].map((i) => [getComputedStyle(i).backgroundColor, ""]);
    if (serit.length) {
      const w = W / serit.length; Y += 26; serit.forEach(([c, t], i) => { x.fillStyle = c; x.fillRect(P + i * w, Y, w + 0.5, 28); x.fillStyle = soft; x.font = yazi(500, 30); x.fillText(t, P + i * w, Y + 64, w-4); });
      const B = [...el.querySelectorAll(".fs b")]; if (B.some((b) => b.dataset.x)) { x.font = yazi(600, 26); x.fillStyle = ink; x.textAlign = "center"; for (const b of B) x.fillText(b.textContent, P + W * b.dataset.x, Y + 58); x.textAlign = "left"; Y += 62; } else { B.forEach((b, i) => { x.font = yazi(600, 30); x.textAlign = ["left", "center", "right"][i]; x.fillText(b.textContent, [P, G / 2, G - P][i], Y + 64); }); x.textAlign = "left"; return Y + 78; }
    }
    let X = P; Y += 24;
    for (const s of el.querySelectorAll("span")) {
      const i = s.querySelector("i"), harf = i && i.textContent, t = s.textContent.slice(harf ? harf.length : 0).trim(); x.font = yazi(600, 32); const w = 62 + x.measureText(t).width + 36; if (X > P && X + w - 36 > G - P) { X = P; Y += 52; }
      if (harf) { x.font = yazi(800, 42); x.fillStyle = getComputedStyle(i).color; x.fillText(harf, X + 8, Y + 31); x.font = yazi(600, 32); }
      else if (i) { const c = getComputedStyle(i), b = parseFloat(c.borderTopWidth), h = i.offsetHeight > b + 2 ? 34 : 0;
        if (h) { const y = c.borderRadius === "50%", bicim = () => hap(x, X + (y ? 6 : 0), Y, y ? 34 : 46, h, y ? 17 : 9); bicim(); x.fillStyle = zeminOf(i); x.fill(); if (i.matches(".yan,.tara")) { x.save(); x.clip(); x.strokeStyle = i.matches(".yan") ? "rgba(0,0,0,.45)" : "rgba(150,165,190,.7)"; x.lineWidth = 5; for (let q = -40; q < 60; q += 14) { x.beginPath(); x.moveTo(X + q, Y + 40); x.lineTo(X + q + 44, Y - 4); x.stroke(); } x.restore(); bicim(); } x.lineWidth = b > 4 ? 8 : 2; x.strokeStyle = soft; x.setLineDash(c.borderTopStyle === "dashed" ? [7, 6] : []); x.stroke(); x.setLineDash([]); }
        else { x.strokeStyle = c.borderTopColor; x.lineWidth = b * 2; x.setLineDash(c.borderTopStyle === "dashed" ? [11, 7] : []); x.beginPath(); x.moveTo(X, Y + 17); x.lineTo(X + 46, Y + 17); x.stroke(); x.setLineDash([]); } }
      x.fillStyle = ink; x.fillText(t, X + 60, Y + 28); X += w;
    }
    return Y + 44;
  }
  // o: { ust, h: ["✕ Kötü", renk], bas, metin: [satır], el, lej, alt }
  async function kart(o) {
    const cs = getComputedStyle(document.body), ink = cs.color, soft = getComputedStyle(document.querySelector(".soft")).color, c = document.createElement("canvas"); c.width = G; c.height = 3000;
    const x = c.getContext("2d"); await Promise.all([500, 600, 800].map((k) => document.fonts.load(yazi(k, 40), "ışğİ"))).catch(() => {}); x.fillStyle = cs.backgroundColor; x.fillRect(0, 0, G, 3000); let Y = 84;
    x.font = yazi(600, 34); x.fillStyle = soft; x.fillText(o.ust, P, Y, G - 2*P - (o.h ? 80+x.measureText(o.h[0]).width : 0));
    if (o.h) { x.font = yazi(700, 32); const w = x.measureText(o.h[0]).width + 44; hap(x, G - P - w, Y - 39, w, 54, 27); x.fillStyle = o.h[1]; x.fill(); x.fillStyle = "#fff"; x.fillText(o.h[0], G - P - w + 22, Y - 1); }
    Y += 18; x.font = yazi(800, 56); x.fillStyle = ink; for (const s of satirla(x, o.bas, G - 2 * P)) x.fillText(s, P, (Y += 62));
    x.font = yazi(500, 36); Y += 8; for (const m of o.metin || []) { for (const s of satirla(x, m, G - 2 * P)) x.fillText(s, P, (Y += 48)); Y += 6; }
    Y += 30; const g = o.kenar ? P : 0; Y += await katmanlar(x, o.el, g, Y, G - 2 * g); Y = lejant(x, o.lej, Y, ink, soft);
    Y += 50; x.font = yazi(600, 30); x.fillStyle = soft; x.fillText("İstanbul kar takibi", P, Y); x.textAlign = "right"; x.fillText(o.alt || "", G - P, Y); Y += 44;
    const s = document.createElement("canvas"); s.width = G; s.height = Math.ceil(Y); s.getContext("2d").drawImage(c, 0, 0); return s;
  }
  // kartlar iki sütun: dört ya da iki kart
  function birlestir(L) {
    const h = [0, 2].map((i) => Math.max(0, ...L.slice(i, i + 2).map((k) => k.height))), c = document.createElement("canvas"); c.width = 2 * G; c.height = h[0] + h[1]; const x = c.getContext("2d"); x.fillStyle = getComputedStyle(document.body).backgroundColor; x.fillRect(0, 0, c.width, c.height);
    L.forEach((k, i) => x.drawImage(k, (i % 2) * G, i > 1 ? h[0] : 0)); return c;
  }
  const png = (c) => new Promise((r, x) => c.toBlob((b) => (b ? r(b) : x(new Error("png"))), "image/png"));
  // görseli ekranda gösterir: kaydetme yolu kapalıysa basılı tutup kaydetmek için
  function goster(b) { const d = document.getElementById("gorsel"), i = d.querySelector("img"); if (i.src) URL.revokeObjectURL(i.src); i.src = URL.createObjectURL(b); d.showModal(); }
  async function kaydet(ad, uret, dugme) {
    if (dugme.disabled) return; const y = dugme.textContent, son = (t) => { dugme.textContent = t; setTimeout(() => { dugme.textContent = y; }, 2600); }; dugme.disabled = true; dugme.textContent = "Hazırlanıyor…"; let b = null;
    try { b = await png(await uret()); await kayit.save({ filename: ad.replace(/[^\p{L}\p{N}]+/gu, "-") + ".png", data: b }); son("Kaydedildi"); }
    catch (e) { const k = e && e.code; if (k === "declined") son("Vazgeçildi"); else if (k === "rate_limited") son("Biraz sonra dene"); else if (b) { dugme.textContent = y; goster(b); } else son("Görsel hazırlanamadı"); }
    dugme.disabled = false;
  }
  async function basla() { try { kayit = typeof claude === "undefined" ? null : await claude.use("downloads"); } catch { kayit = null; } document.body.classList.toggle("indvar", !!kayit); }
  return { kart, birlestir, kaydet, basla };
})();
