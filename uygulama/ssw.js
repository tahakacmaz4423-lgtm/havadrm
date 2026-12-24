// Kutup vorteksi ve SSW: rüzgar grafiği, basamaklar, İstanbul için anlamı (veri: havadrm/analysis/ssw.py)
const SSW = ({ esc, metin, virgul, pct, tarih }) => {
const SSW_ET = { oldu: ["Oldu", "tamam"], simdi: ["Şimdi", "yakin"], bekle: ["Sırada", "bekle"], yok: ["Yok", "yok"] };
function sswGrafik(s) {
  const W = 340, H = 200, L = 30, R = 8, T = 10, B = 24, tg = s.tg || [], q = s.q || [[], [], []], n = Math.max(s.gun.at(-1), ...tg);
  const hep = [...s.u, ...s.n, ...q.flat(), 0], a = Math.floor(Math.min(...hep) / 10) * 10, b = Math.ceil(Math.max(...hep) / 10) * 10;
  const X = (g) => L + (W - L - R) * g / n, Y = (v) => T + (H - T - B) * (b - v) / (b - a), yol = (g, v) => g.map((k, i) => `${i ? "L" : "M"}${X(k).toFixed(1)} ${Y(v[i]).toFixed(1)}`).join("");
  const son = s.gun.at(-1), t0 = Date.parse(s.bas + "T12:00:00Z"), gun = (k) => new Date(t0 + k * 864e5).toISOString().slice(0, 10);
  let x = "";
  for (let v = Math.ceil(a / 20) * 20; v <= b; v += 20) x += v ? `<path d="M${L} ${Y(v)}H${W - R}" stroke="var(--rule)"/><text x="${L - 5}" y="${Y(v) + 4}" text-anchor="end">${String(v).replace("-", "−")}</text>` : "";
  for (let k = 0; k <= n; k++) { const d = gun(k); if (d.endsWith("-01") && X(k) < W - 34) x += `<path d="M${X(k)} ${H - B}v5" stroke="var(--soft)"/><text x="${X(k)}" y="${H - 6}">${tarih(d, { month: "long" })}</text>`; }
  // sıfırın altı: rüzgar ters
  x += `<rect x="${L}" y="${Y(0)}" width="${W - L - R}" height="${Math.max(0, Y(a) - Y(0))}" fill="var(--kirmizi)" opacity=".12"/><path d="M${L} ${Y(0)}H${W - R}" stroke="var(--kirmizi)" stroke-width="1.5"/><text x="${L - 5}" y="${Y(0) + 4}" text-anchor="end">0</text>`;
  if (tg.length) {
    const g = [son, ...tg], bag = (v) => [s.u.at(-1), ...v];
    x += `<path d="${yol(g, bag(q[2]))}${yol([...g].reverse(), bag(q[0]).reverse()).replace("M", "L")}Z" fill="var(--mavi)" opacity=".2"/><path d="${yol(g, bag(q[1]))}" fill="none" stroke="var(--mavi)" stroke-width="2" stroke-dasharray="5 4"/>`;
  }
  x += `<path d="${yol(s.n.map((_, i) => i), s.n)}" fill="none" stroke="var(--soft)" stroke-width="1.5" stroke-dasharray="2 4"/><path d="${yol(s.gun, s.u)}" fill="none" stroke="var(--mavi)" stroke-width="2.4" stroke-linejoin="round"/>`;
  x += `<path d="M${X(son)} ${T}V${H - B}" stroke="var(--ink)" opacity=".45"/><path class="imlec" stroke="var(--ink)" stroke-width="1.2" visibility="hidden"/>`;
  return { svg: `<svg class="sswg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Kutup rüzgarı, ${esc(tarih(s.bas))} gününden 35 gün sonrasına">${x}</svg>`, W, L, R, n, X, T, alt: H - B, gun, son };
}
return (d, e) => {
  if (!d) { e.innerHTML = ""; return; }
  const s = d.seri, k = d.takvim, g = sswGrafik(s), ms = (v) => `${String(Math.round(v)).replace("-", "−")} m/s`;
  const bugun = `Çizgi kutup rüzgarı, noktalı çizgi mevsim normali${s.tg ? ", gölge 35 günlük senaryoların çoğu" : ""}. Kırmızı alan: rüzgar ters, yani SSW.`;
  const isa = (x) => `<div class="et" style="margin-top:8px"><i class="${x.d === "+" ? "a" : "e"}">${x.d}</i><span><b>Yüksek basınç ${esc(x.yer)}'da</b><br>${metin(x.t)}</span></div>`;
  e.innerHTML = `<h2 style="margin-top:30px">Kutup vorteksi ve SSW</h2><p class="hukm">${metin(d.b)}</p>${k ? `<p style="margin-top:6px">${metin(k.ozet)}</p>` : ""}<p class="sswo" id="sswo">${bugun}</p>${g.svg}`
    + (k ? `<h3>${k.kesin ? "Etkisi ne zaman gelir?" : "Olursa etkisi ne zaman gelir?"}</h3>${k.d && !k.kesin ? `<p class="soft small" style="margin-bottom:6px">Dönüş gören senaryoların ortası ${esc(tarih(k.d))}. SSW kayarsa bu tarihler de o kadar kayar.</p>` : ""}` + k.satir.map((x) => `<div class="sswk${x.gecti ? " gecti" : ""}"><i class="${x.d === "!" ? "g" : x.d ? "b" : ""}">${x.d || "·"}</i><div><div class="bs"><b>${esc(x.ad)}</b>${x.simdi ? '<span class="etk yakin">Şimdi</span>' : x.gecti ? '<span class="etk">Geçti</span>' : ""}</div><strong>${esc(x.b)}</strong><p class="soft small">${metin(x.t)}</p>${x.kar ? `<p class="small">${metin(x.kar)}</p>` : ""}</div></div>`).join("") + `<p style="margin-top:12px">${metin(k.istisna)}</p>` + (k.kar ? `<p style="margin-top:10px">${metin(k.kar)}</p>` : "") : "")
    + d.t.map((x) => `<p style="margin-top:10px">${metin(x)}</p>`).join("")
    + (d.ihtimal.length ? `<h3>Ne zaman olabilir?</h3>` + d.ihtimal.map((x) => `<div class="yo"><b>${esc(x.ad)}</b><b class="num">${pct(x.p)}</b><i style="--p:${Math.round(100 * x.p)}%"></i><small>Olağanı ${pct(x.baz)}. Senaryoların ${pct(x.pay)} kadarı dönüş görüyor.</small></div>`).join("") : "")
    + `<h3 style="margin-bottom:12px">Sıra böyle işler</h3><div>` + d.adim.map((x, i) => { const [ad, c] = SSW_ET[x.d]; return `<div class="adim"><span class="no ${c}">${i + 1}</span><div><div class="bs"><h3>${esc(x.ad)}</h3><span class="etk ${c}">${ad}</span></div><p class="soft small">${metin(x.t)}</p></div></div>`; }).join("")
    + `</div><h3 style="margin-top:0">İstanbul için ne demek?</h3><p>${metin(d.ist.t)}</p>` + d.ist.yol.map(isa).join("") + `<p class="soft small" style="margin:10px 0 12px">${esc(d.ist.not)}</p>`
    + `<details class="cok"><summary><span>Son ${d.gecmis.length} SSW'den sonra İstanbul</span></summary><table class="sswt num"><thead><tr><th>Tarih</th><th>Türü</th><th>İlk kar</th><th>60 günde karlı gün</th></tr></thead><tbody>${[...d.gecmis].reverse().map((x) => `<tr><td>${esc(tarih(x.d, { day: "numeric", month: "short", year: "numeric" }))}</td><td>${esc(x.tur)}</td><td>${x.ilk == null ? "Yok" : x.ilk ? `${x.ilk}. gün` : "Aynı gün"}</td><td>${x.kar[0] + x.kar[1]}</td></tr>`).join("")}</tbody></table></details>`
    + `<p class="soft small" style="margin-top:10px">Kar yüzdesine katılmaz.${d.kosu ? ` GEFS'in ${esc(tarih(d.kosu))} koşusu.` : ""}</p>`;
  const v = e.querySelector("svg"), o = e.querySelector("#sswo"), im = v.querySelector(".imlec");
  const oku = (ev) => {
    const r = v.getBoundingClientRect(), k = Math.max(0, Math.min(g.n, Math.round(((ev.clientX - r.left) * g.W / r.width - g.L) / (g.W - g.L - g.R) * g.n)));
    const yakin = (G) => G.reduce((m, y, i) => (Math.abs(y - k) < Math.abs(G[m] - k) ? i : m), 0);
    const ileri = k > g.son && s.tg, i = yakin(ileri ? s.tg : s.gun), kk = (ileri ? s.tg : s.gun)[i];
    im.setAttribute("d", `M${g.X(kk)} ${g.T}V${g.alt}`); im.setAttribute("visibility", "visible");
    o.innerHTML = `<b>${esc(tarih(g.gun(kk)))}: ${ileri ? `ortanca ${ms(s.q[1][i])}` : ms(s.u[i])}</b>${ileri ? `, çoğu senaryo ${ms(s.q[0][i])} ile ${ms(s.q[2][i])} arasında` : ""}. Normali ${ms(s.n[kk])}.`;
  };
  v.onpointerdown = oku; v.onpointermove = oku; v.onpointerleave = () => { im.setAttribute("visibility", "hidden"); o.textContent = bugun; };
};
};
