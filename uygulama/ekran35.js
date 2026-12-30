// 35 günlük atmosfer analizi ekranı (7H, deneme). gunluk35/motor belgesindeki `ekran` bölümünü çizer; kendisi hüküm vermez, sayı üretmez. Haritası yoktur; harita düğmeleri ancak opts.harita verilirse görünür.
const EKRAN35 = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const TZ = "Europe/Istanbul", GUN = 864e5, SIRA = ["gefs", "ifs", "aifs", "gem"];
  const KISA = { gefs: "GEFS", ifs: "IFS", aifs: "AIFS", gem: "GEM", GEFS: "GEFS", "ECMWF IFS": "IFS", "ECMWF AIFS": "AIFS", GEM: "GEM" };
  const kod = (k) => ({ GEFS: "gefs", IFS: "ifs", AIFS: "aifs", GEM: "gem" }[KISA[k]] || "gem");
  const num = (x) => (Number.isFinite(+x) && x !== null && x !== "" ? +x : null), dizi = (x) => (Array.isArray(x) ? x : []);
  const tarihMi = (g) => typeof g === "string" && /^\d{4}-\d\d-\d\d$/.test(g) && !Number.isNaN(Date.parse(g));
  const bic = (o) => { const f = new Intl.DateTimeFormat("tr-TR", { timeZone: "UTC", ...o }); return (g) => (tarihMi(g) ? f.format(new Date(g + "T12:00:00Z")) : "?"); };
  const uzun = bic({ day: "numeric", month: "long" }), kisa = bic({ day: "numeric", month: "short" }), haftali = bic({ day: "numeric", month: "long", weekday: "long" });
  const kay = (g, n) => new Date(Date.parse(g + "T00:00:00Z") + n * GUN).toISOString().slice(0, 10), fark = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / GUN);
  const ara = (a, b, f = uzun) => (a === b ? f(a) : a.slice(0, 7) === b.slice(0, 7) ? `${+a.slice(8)}–${f(b)}` : `${f(a)} – ${f(b)}`);
  const an = (t) => new Date(t).toLocaleString("tr-TR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZone: TZ });
  const bugun = () => new Date().toLocaleDateString("en-CA", { timeZone: TZ });
  const yz = (p) => `%${Math.round(100 * p)}`, buyuk = (s) => s.charAt(0).toLocaleUpperCase("tr") + s.slice(1);
  const sirali = (U) => Object.entries(U || {}).filter(([, v]) => Array.isArray(v) && num(v[0]) !== null && num(v[1])).sort(([a], [b]) => SIRA.indexOf(kod(a)) - SIRA.indexOf(kod(b)));
  const kes = (U) => sirali(U).map(([k, v]) => `${KISA[k] || esc(k)} ${+v[0]}/${+v[1]}`).join(" · ");
  // sayı ile birimi, tarih, kesir ve aralık satır sonunda bölünmez (yalnız öğe metinlerine uygulanır)
  const AY = "Oca(?:k)?|Şub(?:at)?|Mar(?:t)?|Nis(?:an)?|May(?:ıs)?|Haz(?:iran)?|Tem(?:muz)?|Ağu(?:stos)?|Eyl(?:ül)?|Eki(?:m)?|Kas(?:ım)?|Ara(?:lık)?", BIRIM = new RegExp(`(\\d) (?=metre|gün|puan|üye|hafta|(?:°C|°|hPa|m/s|m|cm|km|UTC|${AY})(?![a-zçğıöşü]))`, "g");
  const bag = (h) => h.replace(/>([^<]+)(?=<)/g, (_, t) => ">" + t.replace(BIRIM, "$1\u00a0").replace(/\b(GEFS|A?IFS|GEM|ECMWF|yaklaşık) (?=[%\d−+])/g, "$1\u00a0").replace(/(\d\.) (?=gün)/g, "$1\u00a0").replace(/ECMWF (?=A?IFS)/g, "ECMWF\u00a0").replace(/(\d)([/–])(?=[%\d])/g, "$1$2\u2060").replace(/ ([–→]) (?=[%\d])/g, (x, c) => (c === "→" ? "\u00a0→\u00a0" : "\u00a0– ")));
  // aynı cümle bir ekranda bir kez yazılır; aynı şeyi söyleyen kalıplar tek cümle sayılır
  const ES = [/^(?:Eşlik (?:etmedir|eder)|Neden kanıtı)/, /olasılık yazmadan izliyorum|bu yüzden olasılık yok/];
  const birKez = () => { const G = new Set(); return (s) => (String(s ?? "").match(/.+?(?:[.!?](?=\s+[A-ZÇĞİÖŞÜ])|$)/gs) || []).map((c) => c.trim()).filter((c) => { const i = ES.findIndex((q) => q.test(c)), a = i < 0 ? c : i; return c && !G.has(a) && G.add(a); }).join(" "); };
  const suz = (y, L) => dizi(L).map(y).filter(Boolean);
  const par = (L) => L.map((x) => `<p>${esc(x)}</p>`).join("");
  const liste = (L, bos = "") => (dizi(L).length ? `<ul class="e35l">${L.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : bos && `<p class="soft">${esc(bos)}</p>`);
  const acilir = (ad, ic, acik = false) => (ic ? `<details${acik ? " open" : ""}><summary><span>${esc(ad)}</span></summary><div class="e35d">${ic}</div></details>` : "");
  const bas = (ad, alt = "") => `<h2>${esc(ad)}</h2>${alt ? `<p class="soft small">${alt}</p>` : ""}`;

  const gecerli = (d) => !!d && d.sema === 1 && tarihMi(d.gun) && !!d.ekran && d.ekran.sema === 1 && d.ekran.gun === d.gun && !!d.ekran.durum && Array.isArray(d.ekran.haftalar) && Array.isArray(d.ekran.kartlar)
    && !!d.ekran.gunluk && tarihMi(d.ekran.gunluk.ilk) && d.ekran.haftalar.every((h) => h && tarihMi(h.ilk) && tarihMi(h.son)) && d.ekran.kartlar.every((k) => k && tarihMi(k.ilk) && tarihMi(k.son));

  // --- ortak çizimler: üye payı 0–100 çizgisinde her modelin yeri ---
  // birbirine %8'den yakın işaret alttaki şeride iner: hiçbir model öbürünün altında kaybolmaz
  const nokta = (U) => {
    const S = []; for (const [k, v] of sirali(U)) { const x = (100 * v[0]) / v[1]; let s = 0; while ((S[s] || []).some(([, y]) => Math.abs(x - y) < 8)) s++; (S[s] ||= []).push([k, x]); }
    return `<span class="e35n" style="--s:${Math.max(0, S.length - 1)}" aria-hidden="true">${S.map((L, s) => L.map(([k, x]) => `<i data-m="${kod(k)}" style="left:${x}%;--k:${s}"></i>`).join("")).join("")}</span>`;
  };
  const anahtar = (U, kisa = false) => `<p class="e35k">${[...new Map(sirali(U).map(([k]) => [kod(k), KISA[k] || esc(k)]))].map(([m, ad]) => `<span><i data-m="${m}"></i>${ad}</span>`).join("")}${kisa ? "" : '<span class="soft">üyelerin payı, %0–100</span>'}</p>`;
  const olcu = (ad, U, not = "") => (sirali(U).length ? `<div class="e35o"><b>${esc(ad)}</b>${nokta(U)}<small>${kes(U)}${not ? `. ${esc(not)}` : ""}</small></div>` : `<div class="e35o"><b>${esc(ad)}</b><small>${esc(not || "Bu sabahın verisinde yok, değerlendirilmedi.")}</small></div>`);
  const karU = (kar, f = "k") => Object.fromEntries(Object.entries(kar || {}).filter(([, v]) => v && num(v[f]) !== null).map(([m, v]) => [m, [v[f], v.n]]));

  // --- 35 günlük çizelge ---
  const TUR = { soguk: ["Soğuk", "O gün İstanbul'un 1.500 metre üstünde belirgin soğuk (normalin en az 4,3° altı) gösteren üyelerin payı"], duzen: ["Düzen", "O gün Balkanlar'da soğuk ya da Türkiye–Balkan üstünde alçak basınçlı üst hava gösteren üyelerin payı"], kar: ["Kar", "O gün İstanbul'un dört noktasından en az birinde 1 cm kar gösteren üyelerin payı. Yalnız ilk 15 gün"] };
  const pay = (E, tur) => {
    if (tur !== "kar") return Object.fromEntries(Object.entries(E.gunluk[tur] || {}).map(([m, L]) => [m, dizi(L)]));
    const X = {}; for (const r of dizi(E.istanbul && E.istanbul.gun)) { const i = fark(E.gunluk.ilk, r.gun); if (i >= 0 && i < 35) for (const [m, v] of sirali(r.kar)) (X[m] ||= Array(35).fill(null))[i] = Math.round((100 * v[0]) / v[1]); }
    return X;
  };
  const satirlar = (P) => Object.entries(P).sort(([a], [b]) => SIRA.indexOf(kod(a)) - SIRA.indexOf(kod(b)));
  // IFS ile AIFS tek kurumdur: veri tek kurumdan geliyorsa adı, değilse ""
  const KURUM = { gefs: "GEFS", ifs: "ECMWF", aifs: "ECMWF", gem: "GEM" };
  const tekKurum = (L) => { const S = [...new Set(L.map((k) => KURUM[kod(k)]))]; return S.length === 1 ? S[0] : ""; };
  const okuma = (E, tur, i) => {
    const g = kay(E.gunluk.ilk, i), L = satirlar(pay(E, tur)).filter(([, v]) => num(v[i]) !== null);
    return `<b>${haftali(g)}</b><span class="soft">${i + 1}. gün</span><p>${L.length ? L.map(([m, v]) => `${KISA[m] || esc(m)} %${+v[i]}`).join(" · ") : "Bu güne ait veri yok"}${tekKurum(L.map(([m]) => m)) ? `. Bu güne yalnız ${tekKurum(L.map(([m]) => m))} bakıyor` : ""}</p>`;
  };
  function cizelge(E, tur, sec) {
    const b = E.gunluk.ilk, S = satirlar(pay(E, tur)), hafta = [0, 7, 14, 21, 28];
    const hucre = (v, i) => (num(v) === null ? `<i class="yok" data-i="${i}"></i>` : `<i data-i="${i}" style="--p:${Math.round(12 + 0.88 * Math.max(0, Math.min(100, +v)))}%${+v < 1 ? ";--p:0%" : ""}"></i>`);
    const serit = E.kartlar.map((k) => { const x = Math.max(0, fark(b, k.ilk)), y = Math.min(34, fark(b, k.son)); return y < 0 || x > 34 ? "" : `<i class="${k.tur === "sistem" ? "" : "iz"}" style="grid-column:${x + 1}/${y + 2}"></i>`; }).join("");
    return `<div class="e35z" data-sec="${sec}" tabindex="0" role="slider" aria-label="Gün seç" aria-valuemin="1" aria-valuemax="35" aria-valuenow="${sec + 1}" aria-valuetext="${haftali(kay(b, sec))}">
<div class="e35r"><span></span><div class="e35t">${hafta.map((i) => `<span>${kisa(kay(b, i))}</span>`).join("")}</div></div>
${serit ? `<div class="e35r"><span>${E.kartlar.some((k) => k.tur === "sistem") ? "Sistem" : "İzlenen"}</span><div class="e35g dr">${serit}</div></div>` : ""}
${S.map(([m, v]) => `<div class="e35r"><span>${KISA[m] || esc(m)}</span><div class="e35g">${Array.from({ length: 35 }, (_, i) => hucre(v[i], i)).join("")}</div></div>`).join("") || '<p class="soft">Bu ölçü bugünün verisinde yok.</p>'}
<div class="e35r"><span>Beceri</span><div class="e35g be">${dizi(E.beceri && E.beceri[tur]).slice(0, 35).map((v, i) => `<i data-i="${i}" style="--p:${Math.max(0, Math.min(100, +v || 0))}%"></i>`).join("")}</div></div>
<u style="--i:${sec}"></u></div>
<div class="e35a small"><span>%0<i></i>%100 üye</span><span><em></em>veri yok</span></div>
<div class="e35y num" aria-live="polite">${okuma(E, tur, sec)}</div>
<p class="soft small">${BECERI[tur]}</p>`;
  }
  const BECERI = { soguk: "Beceri: geçmişte haftalık soğuk tahmininin takvime göre kazancı. Soluk günler yalnız izlenir.", duzen: "Beceri: geçmişte haftalık düzen tahmininin takvime göre kazancı. Soluk günler yalnız izlenir.", kar: "Beceri: geçmişte İstanbul karı tahmininin takvime göre kazancı, haftalık dilimlerle. Soğuğunkinden belirgin düşüktür." };
  // açılışta seçili gün: ilk kartın döneminde üye payının en yüksek olduğu gün
  const tepe = (E, tur, k) => { if (!k) return 0; const V = Object.values(pay(E, tur)); let i = 0, en = -1; for (let j = Math.max(0, fark(E.gunluk.ilk, k.ilk)); j <= Math.min(34, fark(E.gunluk.ilk, k.son)); j++) { const L = V.map((v) => num(v[j])).filter((x) => x !== null), o = L.length ? L.reduce((a, b) => a + b, 0) / L.length : -1; if (o > en) { en = o; i = j; } } return i; };
  const tablo = (E, tur) => { const S = satirlar(pay(E, tur)); return S.length ? `<div class="e35w"><table class="e35b num"><thead><tr><th>Gün</th>${S.map(([m]) => `<th>${KISA[m] || esc(m)}</th>`).join("")}</tr></thead><tbody>${Array.from({ length: 35 }, (_, i) => `<tr><td>${kisa(kay(E.gunluk.ilk, i))}</td>${S.map(([, v]) => `<td>${num(v[i]) === null ? "yok" : "%" + +v[i]}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : ""; };

  const olagan = (h) => { const s = h.olasilik && h.olasilik.soguk; return s ? yz(Math.round(s.siklik * 20) / 20) : null; };
  const haftaSatir = (h, y, ortak) => {
    const o = h.olasilik || {}, s = o.soguk, z = o.duzen, tek = sirali(h.soguk), eksik = Object.entries(h.olculen || {}).filter(([k, n]) => num(n) !== null && n < 7 && (h.bant[1] <= 14 || (h.soguk || {})[k])).map(([k, n]) => `${KISA[k] || esc(k)} haftanın ${+n} gününü kapsıyor`).join(", ");
    const neden = h.bant[1] <= 14 ? "Hafta eksik olduğu için olasılık yazılmadı." : y("Kanıtlanmamış, bu yüzden olasılık yok.");
    const alt = s || z ? [s && s.gecmis ? `Geçmişte olasılığı ${esc(s.aralik)} bulunan ${+s.gecmis[0]} haftada soğuk ${+s.gecmis[1]} kez geldi.` : "", s && !ortak ? `Kışın olağanı yaklaşık ${olagan(h)}.` : "", z ? `Bölgesel düzen ${esc(z.soz)}.` : ""].filter(Boolean).join(" ")
      : tek.length ? `${tekKurum(tek.map(([k]) => k)) ? "Yalnız " : ""}${kes(h.soguk)} üyede soğuk. ${neden}` : "Hiçbir model haftayı yeterince kapsamıyor.";
    return `<div class="e35h"><div><b>${ara(h.ilk, h.son)}</b><small>${+h.bant[0]}–${+h.bant[1]}. gün</small></div><div>${s ? `<b>${esc(s.soz)}</b>` : `<b class="soluk">${tek.length ? "İzleniyor" : "Veri yok"}</b>`}</div><p>${alt}${eksik ? ` ${eksik}.` : ""}</p></div>`;
  };
  // kışın olağanı bütün satırlarda aynıysa bir kez, listenin üstünde yazılır
  const haftalar = (E, y) => { const O = [...new Set(E.haftalar.map(olagan).filter(Boolean))], ortak = O.length === 1; return `<h3>Hafta hafta</h3>${O.length ? `<p class="soft small">Sağda soğuğun İstanbul'un üstüne ulaşma olasılığı${ortak ? `; kışın olağanı yaklaşık ${O[0]}` : ""}.</p>` : ""}<div class="e35hl">${E.haftalar.map((h) => haftaSatir(h, y, ortak)).join("")}</div>`; };

  // --- senaryolar, değişim, kartlar ---
  // harita düğmeleri yalnız haritayı açan bir işlev verildiyse çizilir
  const hg = (opts, tur, i, soz = "Haritada gör", sen) => (opts && typeof opts.harita === "function" && i >= 0 ? `<button class="e35hg" data-harita${tur === "sistem" ? "" : "-" + tur}="${i}"${sen === undefined ? "" : ` data-senaryo="${esc(sen)}"`}>${soz}</button>` : "");
  const senaryo = (k, i, opts) => dizi(k.senaryo).map((x, j) => `<div class="e35s${x.ana ? " ana" : ""}"><small>${x.ana ? "Ana senaryo" : "Alternatif"}</small><b>${esc(x.ad)}</b><span class="e35p"><i style="width:${Math.max(1, 100 * (+x.pay || 0))}%"></i></span><em class="num">${yz(+x.pay || 0)}</em><small class="soft">${kes(x.uye)}</small>${hg(opts, "sistem", i, "Haritada gör", x.tur ?? x.ad ?? j)}</div>`).join("");
  const YON = { "güçlendi": "▲ güçlendi", "zayıfladı": "▼ zayıfladı", "belirgin değişmedi": "belirgin değişmedi" };
  const dambil = (v) => `<span class="e35n du" aria-hidden="true"><s style="left:${100 * Math.min(v[0], v[1])}%;width:${100 * Math.abs(v[1] - v[0])}%"></s><i style="left:${100 * v[1]}%"></i><i class="on" style="left:${100 * v[0]}%"></i></span>`;
  const hukum = (v) => (!v[2] ? "belirgin değişmedi" : v[1] > v[0] ? "güçlendi" : "zayıfladı");
  const degisimSatir = (x) => `<div class="e35o"><b>${ara(x.ilk, x.son)}${tekKurum(x.urun) ? ` <span class="e35c">yalnız ${tekKurum(x.urun)}</span>` : ""}</b>${dambil(x.soguk)}<small>Soğuk ${yz(x.soguk[0])} → ${yz(x.soguk[1])}${hukum(x.soguk) === hukum(x.duzen) ? "" : `, <strong>${YON[hukum(x.soguk)]}</strong>`}. Düzen ${yz(x.duzen[0])} → ${yz(x.duzen[1])}${hukum(x.soguk) === hukum(x.duzen) ? `. İkisi de <strong>${YON[hukum(x.soguk)]}</strong>` : `, ${hukum(x.duzen)}`}.</small></div>`;
  const ETIKET = { sistem: (k) => `Sistem ${esc(k.id ?? "")}`, tek: (k) => `Yalnız ${esc(k.tek)}, sessizce izleniyor`, izlenen: () => "İzlenen hafta, sistem değil", isaret: () => "Uzak işaret" };
  const sayi = (ad, U) => (sirali(U).length ? `<div class="e35o"><b>${esc(ad)}</b><small>${kes(U)}</small></div>` : olcu(ad, U));
  const kart = (k, i, opts) => { const ust = `<span class="e35c${k.tur === "sistem" ? " var" : ""}">${ETIKET[k.tur] ? ETIKET[k.tur](k) : ""}</span><strong>${ara(k.ilk, k.son)}</strong>`; return k.tur === "isaret" ? `<div class="e35x">${ust}${dizi(k.soz).map((x) => `<span class="soft">${esc(x)}</span>`).join("")}</div>`
    : `<div class="e35x"><button class="e35xb" data-k35="${i}">${ust}<span>${esc(k.baslik)}</span>${olcu("Soğuk İstanbul'un üstüne ulaşıyor", k.ulasan)}${sayi("Bölgesel düzen kuruluyor", k.duzen)}${sayi("Kentin bir yerinde kar", karU(k.kar))}<span class="e35ac">Ayrıntılı incele</span></button>${hg(opts, "sistem", i)}</div>`; };
  const karSatir = (k) => { const L = sirali(karU(k.kar)); return L.length ? `<div class="e35ms">${L.map(([m, v]) => { const q = k.kar[m], z = num(q.merkez); return `<div class="e35m"><span>${KISA[m] || esc(m)}</span><span class="e35p"><i class="ac" style="width:${(100 * v[0]) / v[1]}%"></i>${z === null ? "" : `<i style="width:${(100 * z) / v[1]}%"></i>`}</span><span class="num">${+v[0]}/${+v[1]}</span><small>${z === null ? "" : `Merkezde ${z}. `}En kalabalık gün ${uzun(q.gun)}: ${+q.gun_k}/${+v[1]}</small></div>`; }).join("")}</div><p class="e35k"><span><i class="ac"></i>kentin bir yerinde</span><span><i></i>merkezde</span></p>` : '<p class="soft">Bu sabahın verisinde İstanbul karı yok, değerlendirilmedi.</p>'; };
  const bolge = (T) => { const L = Object.entries(T || {}).filter(([, v]) => num(v) !== null); return L.length ? `<div class="e35u num">${L.map(([a, v]) => `<div><b>${yz(v)}</b>${esc(a)}</div>`).join("")}</div>` : ""; };
  const gucboz = (k, y) => { const g = dizi(k.guclendiren), b = dizi(k.bozan); return g.length ? `<div class="e35gb"><div><h3>▲ Güçlendirir</h3>${liste(g.map(buyuk))}</div><div><h3>▼ Bozar</h3>${liste(b.map(buyuk))}</div></div><p class="soft small">${y("Bu koşuda soğuğun ulaştığı ve ulaşmadığı üyeleri ayıran ölçülerdir. Eşlik eder, nedeni kanıtlamaz.")}</p>` : '<p>Üyeler bu koşuda birbirinden ölçülebilir bir koşulla ayrılmıyor; neyin güçlendireceği ya da bozacağı bu veriden söylenemez.</p>'; };
  // birkaç ayrılık aynı sözle başlıyorsa söz bir kez yazılır; bakılacaklar listesi ayrılığın sayılarını yinelemez
  const ORTAK = "Üye yayılımına göre en belirgin ayrılık ";
  const ayrilik = (k, bos) => { const L = dizi(k.ayrisma).map(String), o = L.length > 1 && L.every((x) => x.startsWith(ORTAK)); return (o ? "<p>Üye yayılımına göre en belirgin ayrılıklar:</p>" : "") + liste(o ? L.map((x) => buyuk(x.slice(ORTAK.length))) : L, bos); };
  const izle = (k) => dizi(k.izle).map(String).map((x) => { const i = x.indexOf(": "); return i > 0 && dizi(k.ayrisma).some((a) => String(a).endsWith(x.slice(i + 2))) ? x.slice(0, i) + "?" : x; });
  const anaKart = (E) => E.kartlar.find((k) => k.tur === "sistem") || E.kartlar.find((k) => k.tur !== "isaret");
  const varis = (V) => { const L = Object.entries(V || {}).filter(([, v]) => dizi(v).length === 3 && v.every(tarihMi)); return L.length ? `<p>Soğuğun geliş günü, üyelerin ortası: ${L.map(([m, v]) => `${KISA[m] || esc(m)} ${kisa(v[1])}${v[0] === v[2] ? "" : ` (${kisa(v[0])} – ${kisa(v[2])})`}`).join(", ")}.</p>` : ""; };
  const seri = (k) => { const L = dizi(k.seri).filter((x) => tarihMi(x[0])); return L.length > 1 ? `<div class="e35w"><table class="e35b num"><thead><tr><th>Sabah</th><th>Düzen</th><th>Soğuk</th><th>Kar</th></tr></thead><tbody>${L.map((x) => `<tr><td>${kisa(x[0])}</td>${[1, 2, 3].map((j) => `<td>${num(x[j]) === null ? "yok" : yz(x[j])}</td>`).join("")}</tr>`).join("")}</tbody></table></div><p class="soft small">Üye payları. Kar sütunu en çok kar gösteren modelin payıdır.</p>` : ""; };

  // ana kartın bölümleri ana ekranda açık durur; ayrıntı penceresi onları yinelemez, yalnız ekranda olmayanı ekler
  function ayrinti(E, k, opts) {
    const i = E.kartlar.indexOf(k), ana = k === anaKart(E), y = birKez(), S = seri(k), tekSen = dizi(k.senaryo).some((x) => x.ana && x.ad === k.baslik), guc = dizi(k.guclendiren).length > 0;
    const gecmis = suz(y, dizi(k.degisim).map((x) => (S ? String(x).replace(/^Soğuğun İstanbul üstüne ulaştığı üye payı: \d[^.]*\.\s*/, "") : x)));
    return bag(`<div class="e35ust"><div><span class="e35c${k.tur === "sistem" ? " var" : ""}">${ETIKET[k.tur](k)}</span><h2 id="e35db">${ara(k.ilk, k.son)}</h2></div><button data-kapat aria-label="Kapat">Kapat</button></div>
<div class="e35ic" tabindex="-1">${tekSen ? "" : `<p class="e35bb">${esc(k.baslik)}</p>`}${k.neden ? `<p>Tek bir ana senaryo yok: ${esc(k.neden)}.</p>` : ""}
${anahtar({ ...karU(k.kar), ...k.ulasan })}${olcu("Bölgesel düzen kuruluyor", k.duzen)}${olcu("Soğuk İstanbul'un üstüne ulaşıyor", k.ulasan)}${olcu("Kentin bir yerinde kar", karU(k.kar), k.kar_not)}${varis(k.varis)}${hg(opts, "sistem", i)}
<h3>Güzergâhlar</h3>${senaryo(k, i, opts)}${liste(k.senaryo_not)}
${ana ? "" : `<h3>Modeller ve üyeler nerede ayrışıyor</h3>${ayrilik(k, "Belirgin bir ayrılma ölçülmedi.")}${hg(opts, "ayrisma", i, "Ayrılığı haritada gör")}
<h3>Güçlenmesi ya da bozulması için</h3>${gucboz(k, y)}`}${dizi(k.gecmis_etki).length ? `${ana ? "<h3>Geçmişte bu yolla birlikte görülenler</h3>" : ""}${liste(suz(y, k.gecmis_etki))}` : ""}
<h3>Önceki günlerden bugüne</h3>${k.tur === "izlenen" ? "<p>Sistem sayılmadığı için ayrı geçmişi tutulmuyor. Haftanın değişimi ana ekranda.</p>" : S + liste(gecmis)}
<h3>${ana ? "Türkiye" : "İstanbul"}</h3>${ana ? "" : karSatir(k)}<p>Soğuğun ulaştığı üye payı, Türkiye'nin öbür bölgeleri:</p>${bolge(k.turkiye)}
${ana ? "" : `<h3>Sonraki koşuda bakılacaklar</h3>${liste(izle(k))}`}
${acilir("Atmosferik mekanizma", liste(suz(y, dizi(k.mekanizma).filter((x) => guc || !/^Üyelerin neredeyse hepsi aynı sonucu/.test(x)))))}${acilir("Yolun kanıtı", kanit(k.kanit))}${acilir("Geçmiş sınama bu vade için ne diyor", liste(k.sinama))}
${ana ? '<p class="soft small e35son">Modellerin ayrıldığı yerler, güçlendiren ve bozan koşullar, İstanbul karının günleri ve sonraki koşuda bakılacaklar ana ekranda.</p>' : ""}</div>`);
  }
  // üç modelin aynı kalıptaki kanıt cümlesi: kanıtın ne olduğu bir kez, sayılar model model
  const KANIT = /^(.+?): soğuğun ulaştığı (\d+) üyenin (\d+) tanesinde en az iki kanıt \(([^)]*)\) aynı yolu gösteriyor, hiçbiri karşı çıkmıyor; (\d+) üyede kanıtlar iki yolu birden gösteriyor\.$/;
  const kanit = (L) => { const M = dizi(L).map((x) => KANIT.exec(x)); return M.length > 1 && M.every((m) => m && m[4] === M[0][4]) ? `<p>Soğuğun ulaştığı üyelerde en az iki kanıt (${esc(M[0][4])}) aynı yolu gösteriyor ve hiçbiri karşı çıkmıyor:</p>${liste(M.map((m) => `${m[1]}: ${m[2]} üyenin ${m[3]} tanesi${+m[5] ? `; ${m[5]} üyede kanıtlar iki yolu birden gösteriyor` : ""}`))}` : liste(L); };

  const bilimSatir = (x) => (x.startsWith("— ") ? `<h4>${esc(x.slice(2))}</h4>` : `<p>${esc(x)}</p>`);
  const adi = (s) => (s.length > 4 && s === s.toLocaleUpperCase("tr") ? s.charAt(0) + s.slice(1).toLocaleLowerCase("tr") : s);
  const kaynak = (E) => dizi(E.kaynak).map((k) => `<div class="e35v"><b>${esc(k.ad)}</b><span>${+k.uye} üye</span><small>${esc(an(k.kosu))} koşusu; ${ara(k.ilk, k.son)}${dizi(k.eksik).length ? `; inmeyen ${k.eksik.length} gün` : ""}</small></div>`).join("");

  // 7K "Erken sistem takibi": opts.erken geçerli bir ye.json ise bölümü erken7k.js doldurur; yoksa ekran aynen kalır
  const erken = (opts) => typeof ERKEN7K !== "undefined" && !!opts && ERKEN7K.gecerli(opts.erken);
  const DONEM = (E) => (E.atmosfer_donem ? `Akış ve sıcaklık ${esc(E.atmosfer_donem)} tahmininin ortalamasıdır, bugünün gözlemi değildir.` : "4–10. gün tahmininin ortalamasıdır.");
  function html(d, gun = bugun(), S = { tur: "soguk", sec: null }, opts) {
    if (!gecerli(d)) return "";
    const E = d.ekran, K = E.kartlar, ana = anaKart(E), ai = K.indexOf(ana), D = E.degisim || {}, sis = E.durum.tip === "sistem", y = birKez();
    // sayıları aşağıdaki kartta ve İstanbul bölümünde duran cümleler değerlendirmede yinelenmez
    const deg = suz(y, dizi(E.degerlendirme).filter((x) => !(ana && ((/^İstanbul'da kar ayrı bir soru/.test(x) && sirali(karU(ana.kar)).length) || (/^O hafta yine de izleniyor/.test(x) && ana.tur === "izlenen")))));
    // sistem yokken: başlıktaki hükmü ve aşağıdaki güçlendiren–bozan listesini yineleyen sözler çıkar
    const olc = ana ? [...dizi(ana.guclendiren), ...dizi(ana.bozan)] : [], neden = dizi(E.neden).filter((x) => !dizi(E.atmosfer).includes(x) && !(olc.length && olc.every((q) => String(x).includes(q)))).map((x) => buyuk(String(x).replace(/^Ölçütü geçen sistem yok: /, "")));
    const sec = S.sec ?? tepe(E, S.tur, ana), kutu = (h, i) => { const o = h.olasilik && h.olasilik.soguk; return `<div><b class="soz">${o ? esc(buyuk(String(o.soz ?? "").replace("yaklaşık ", ""))) : h.bant[1] <= 14 ? "Veri eksik" : "Belirsiz"}</b>${i < 2 ? ara(h.ilk, h.son, kisa) : `${kisa(h.ilk)} sonrası`}</div>`; };
    const soru = E.soru ? buyuk(String(E.soru).replace(/^Sonraki analizin yanıtlaması gereken soru: /, "")) : "";
    return bag(`<div class="e35">
${d.gun === gun ? "" : `<p class="g35u">Bugünün analizi henüz yok. Bu, ${esc(uzun(d.gun))} analizidir.</p>`}
<section class="e35k1"><p class="e35et"><span>Deneme</span>${esc(uzun(d.gun))} sabahı. Ana tahmini değiştirmez.</p>
<h2 class="e35bas">${esc(E.durum.baslik)}</h2><p class="e35alt">${esc(E.durum.alt)}</p>
<h3>İstanbul'un üstüne soğuk ulaşma olasılığı</h3><div class="uclu num">${E.haftalar.slice(0, 3).map(kutu).join("")}</div></section>
<section class="e35deg"><h3>Yapay zekânın bugünkü değerlendirmesi</h3>${par(deg.slice(0, 2))}${acilir("Devamı", par([...deg.slice(2), ...(sis ? suz(y, [E.yakin]) : [])]) + (sis && dizi(E.atmosfer).length ? `<h4>Atmosferin genel düzeni</h4><p class="soft">${DONEM(E)}</p>${par(suz(y, E.atmosfer))}` : "") + (soru && !ana ? par([soru]) : ""))}</section>

${bas("35 günün çizelgesi", `Bir güne dokun, sayıları gör. ${y("Üye payı olasılık değildir.")}`)}
<div class="secim e35sec" role="group" aria-label="Çizelgede ne görünsün">${Object.entries(TUR).map(([k, [a]]) => `<button data-t35="${k}" aria-pressed="${k === S.tur}">${a}</button>`).join("")}</div>
<p class="soft small e35ne">${TUR[S.tur][1]}.</p>
<div id="e35cz">${cizelge(E, S.tur, sec)}</div>
${haftalar(E, y)}
${acilir("Günlük sayılar, tablo", `<div class="e35tb">${tablo(E, S.tur) || "Bu ölçü bugünün verisinde yok."}</div>`)}
${erken(opts) ? '<section class="e7" aria-labelledby="e7bas"></section>' : ""}

${sis ? "" : `${bas("Neden sistem yok?")}${par(suz(y, neden.slice(0, 1)))}${E.yakin ? `<h3>Önümüzdeki üç gün</h3>${par(suz(y, [E.yakin]))}` : ""}<h3>Atmosferin genel düzeni</h3>${dizi(E.atmosfer).length ? `<p class="soft small">${DONEM(E)}</p>` : ""}${liste(suz(y, E.atmosfer), "Bu sabahın verisi bu soruyu yanıtlamaya yetmiyor.")}${acilir("Ölçüte en çok yaklaşan işaretler", liste(suz(y, neden.slice(1))))}`}

${bas("Takip edilen sistemler", ana ? "Karta dokununca ayrıntısı açılır" : "")}${K.length ? (ana ? anahtar(ana.ulasan) : "") + K.map((k, i) => kart(k, i, opts)).join("") : '<p>Bugün izlenen bir sistem ya da hafta yok.</p>'}

${ana ? `${bas("Ana senaryo ve alternatif güzergâhlar", `${ara(ana.ilk, ana.son)}. Kurumlar eşit ağırlıklı üye payı`)}${ana.neden ? `<p>Tek bir ana senaryo yok: ${esc(ana.neden)}.</p>` : ""}${senaryo(ana, ai, opts)}${dizi(ana.senaryo).some((x) => x.ana && x.pay < 0.5) ? "<p>Ana senaryo en kalabalık gelişimdir, ama üyelerin yarısına ulaşmıyor.</p>" : ""}
${bas("Modeller nerede anlaşamıyor", `${ara(ana.ilk, ana.son)}. Noktalar birbirinden uzaksa modeller ayrışıyor`)}${anahtar({ ...karU(ana.kar), ...ana.ulasan }, true)}${olcu("Bölgesel düzen", ana.duzen)}${olcu("Soğuk İstanbul'un üstünde", ana.ulasan)}${olcu("İstanbul merkezde kar", karU(ana.kar, "merkez"))}${ayrilik(ana)}${hg(opts, "ayrisma", ai, "Ayrılığı haritada gör")}` : ""}

${bas("Önceki sabahtan bugüne", tarihMi(D.gun) ? `${uzun(D.gun)} ile bugün, aynı takvim günleri. Boş halka önceki, dolu nokta bugün` : "")}${tarihMi(D.gun) ? (D.ayni_kosu ? "<p>Önceki sabahtan beri yeni koşu yok; değişim değerlendirilmedi.</p>" : dizi(D.L).map(degisimSatir).join("") + hg(opts, "degisim", ai, "Değişimi haritada gör")) : "<p>Karşılaştırılacak önceki kayıt yok; değişim bugünden itibaren izlenecek.</p>"}${acilir("Neler değişti, ayrıntı", liste(D.soz))}

${ana ? `${bas("Güçlenmesi ya da bozulması için", ara(ana.ilk, ana.son))}${gucboz(ana, y)}<h3>Sonraki koşuda bakılacaklar</h3>${liste([...(soru ? [soru] : []), ...izle(ana)])}` : ""}

${bas("İstanbul'da ne olabilir", ana ? `${ara(ana.ilk, ana.son)}. Kar gösteren üyeler` : "")}${ana ? karSatir(ana) : ""}${liste(suz(y, E.istanbul && E.istanbul.soz))}

${bas("Belirsizlikler ve veri eksikleri")}${liste(suz(y, E.belirsizlik))}${kaynak(E)}

${bas("Ayrıntılı bilimsel analiz", "Raporun bütün metni ve geçmiş sınaması")}
${[...dizi(E.bilim), ...dizi(d.bolum)].map((b) => acilir(adi(String(b.ad)), dizi(b.satir).map((x) => bilimSatir(String(x))).join(""))).join("")}
<p class="soft small e35son">Veri kesimi ${esc(an(d.kesim))}, hazırlanma ${esc(an(d.uretim))}.</p>
<dialog class="e35dlg" aria-labelledby="e35db"></dialog></div>`);
  }

  // S: ekrandaki seçim ({tur, sec}); belge yenilenince korunur. Dönen değer aynı S'dir.
  // opts.harita({tur: "sistem"|"ayrisma"|"degisim", kart, senaryo}): verilirse harita düğmeleri çizilir ve dokununca çağrılır. opts.erken: o günün ye.json'u.
  function bagla(el, d, gun, S = { tur: "soguk", sec: null }, opts) {
    const E = d.ekran, g = gun || bugun(), bul = (x) => el.querySelector(x);
    el.innerHTML = html(d, g, S, opts);
    function secGun(i) {
      S.sec = Math.max(0, Math.min(34, i)); const z = bul(".e35z");
      z.querySelector("u").style.setProperty("--i", S.sec); z.setAttribute("aria-valuenow", S.sec + 1); z.setAttribute("aria-valuetext", haftali(kay(E.gunluk.ilk, S.sec)));
      bul(".e35y").innerHTML = bag(okuma(E, S.tur, S.sec));
    }
    function cizelgeOlay() {
      const z = bul(".e35z"), yer = (e) => { const r = z.querySelector(".be").getBoundingClientRect(); return Math.floor((35 * (e.clientX - r.left)) / r.width); };
      let bas = null, surer = false;
      S.sec = +z.dataset.sec;
      // parmak: dokunup bırakınca ya da yana sürükleyince seçer; sayfayı kaydırmak günü değiştirmez. Model adına dokunmak gün seçmez.
      const dene = (e) => { const i = yer(e); if (i >= 0) secGun(i); };
      z.onpointerdown = (e) => { bas = [e.clientX, e.clientY]; surer = e.pointerType === "mouse"; if (surer) dene(e); };
      z.onpointermove = (e) => { if (bas && !surer && Math.abs(e.clientX - bas[0]) > 10 && Math.abs(e.clientX - bas[0]) > 1.5 * Math.abs(e.clientY - bas[1])) surer = true; if ((bas && surer) || e.pointerType === "mouse") dene(e); };
      z.onpointerup = (e) => { if (bas && !surer && Math.hypot(e.clientX - bas[0], e.clientY - bas[1]) <= 10) dene(e); bas = null; };
      z.onpointercancel = z.onpointerleave = () => { bas = null; };
      z.onkeydown = (e) => { const n = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 7, PageDown: -7 }[e.key]; const y = e.key === "Home" ? 0 : e.key === "End" ? 34 : n ? S.sec + n : null; if (y !== null) { e.preventDefault(); secGun(y); } };
    }
    cizelgeOlay();
    if (erken(opts)) ERKEN7K.bagla(bul(".e7"), opts.erken, { harita: opts.harita, bag });
    // ölçü değişince yalnız çizelge ve tablo yenilenir; açık bölümler ve sayfanın yeri kalır
    for (const b of el.querySelectorAll("[data-t35]")) b.onclick = () => {
      S.tur = b.dataset.t35; for (const x of el.querySelectorAll("[data-t35]")) x.setAttribute("aria-pressed", x === b);
      bul(".e35ne").textContent = TUR[S.tur][1] + "."; bul("#e35cz").innerHTML = bag(cizelge(E, S.tur, S.sec)); bul(".e35tb").innerHTML = bag(tablo(E, S.tur)) || "Bu ölçü bugünün verisinde yok."; cizelgeOlay();
    };
    for (const b of el.querySelectorAll("[data-k35]")) b.onclick = () => { const p = bul(".e35dlg"); S.kart = b.dataset.k35; p.innerHTML = ayrinti(E, E.kartlar[+b.dataset.k35], opts); p.querySelector("[data-kapat]").onclick = () => p.close(); p.onclick = (e) => { if (e.target === p) p.close(); }; p.showModal(); };
    if (opts && opts.harita) el.onclick = (e) => {
      const b = e.target.closest && e.target.closest(".e35hg"); if (!b) return;
      const v = b.dataset, tur = "harita" in v ? "sistem" : "haritaAyrisma" in v ? "ayrisma" : "degisim", p = bul(".e35dlg"); if (p.open) p.close();
      opts.harita({ tur, kart: +(v.harita ?? v.haritaAyrisma ?? v.haritaDegisim), senaryo: v.senaryo ?? null });
    };
    return S;
  }
  // geri gidilip bölüm gizlenirse açık kart sayfayı kilitli bırakmasın
  if (typeof addEventListener === "function") for (const x of ["hashchange", "popstate"]) addEventListener(x, () => { const p = document.querySelector(".e35dlg[open]"); if (p) p.close(); });
  return { gecerli, html, ayrinti, bagla, tablo };
})();
if (typeof module !== "undefined") module.exports = EKRAN35;
