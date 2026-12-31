// 35 günlük atmosfer analizi ekranı (7H, 7L; deneme). gunluk35/motor belgesindeki `ekran` bölümünü ve varsa gunluk35/analiz belgesini çizer; kendisi hüküm vermez, sayı üretmez. Haritası yoktur; harita düğmeleri ancak opts.harita verilirse görünür.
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
  const bag = (h) => h.replace(/>([^<]+)(?=<)/g, (_, t) => ">" + soz(t).replace(BIRIM, "$1\u00a0").replace(/\b(GEFS|A?IFS|GEM|ECMWF|yaklaşık) (?=[%\d−+])/g, "$1\u00a0").replace(/(\d\.) (?=gün)/g, "$1\u00a0").replace(/ECMWF (?=A?IFS)/g, "ECMWF\u00a0").replace(/(\d)([/–])(?=[%\d])/g, "$1$2\u2060").replace(/ ([–→]) (?=[%\d])/g, (x, c) => (c === "→" ? "\u00a0→\u00a0" : "\u00a0– ")));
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
  // kışın olağanı bütün satırlarda aynıysa bir kez, listenin üstünde yazılır. Uzak dönemlerin belgesi varsa 14. günden sonrası, olasılığı yazılmış hafta dışında, yalnız orada anlatılır
  const haftalar = (E, y, A) => { const uzak = donemL(A).length > 0, L = E.haftalar.filter((h) => !uzak || h.bant[1] <= 14 || h.olasilik && h.olasilik.soguk), O = [...new Set(L.map(olagan).filter(Boolean))], ortak = O.length === 1; return `<h3>Hafta hafta</h3>${O.length ? `<p class="soft small">Sağda soğuğun İstanbul'un üstüne ulaşma olasılığı${ortak ? `; kışın olağanı yaklaşık ${O[0]}` : ""}.</p>` : ""}<div class="e35hl">${L.map((h) => haftaSatir(h, y, ortak)).join("")}</div>${L.length < E.haftalar.length ? '<button class="e35git" data-git="e35uz"><span>Sonraki günler, dönem dönem<small>Üye payları ve gelişimler</small></span></button>' : ""}`; };

  // --- senaryolar, değişim, kartlar ---
  // harita düğmeleri yalnız haritayı açan bir işlev verildiyse çizilir
  // ayrışma ve değişim haritası o sabah çizilmediyse düğmesi de yoktur. Katalog okunana kadar: ayrışma iki kurumun üyesi olan kartta durur, değişim gizli kalır
  const katYok = (opts, tur, i, k) => { if (tur === "sistem") return false; const v = opts.merkez && opts.merkez.katVar ? opts.merkez.katVar(i, tur) : null, U = (k || {}).ulasan || {}; return v !== null ? !v : tur === "degisim" || !(U.gefs && (U.ifs || U.aifs)); };
  const hg = (opts, tur, i, soz = "Haritada gör", sen, k) => (opts && typeof opts.harita === "function" && !opts.kartsiz && i >= 0 ? `<button class="e35hg" data-harita${tur === "sistem" ? "" : "-" + tur}="${i}"${sen === undefined ? "" : ` data-senaryo="${esc(sen)}"`}${katYok(opts, tur, i, k) ? " hidden" : ""}>${soz}</button>` : "");
  // yazılan yüzdelerin toplamı 100 değilse kalanı söylenir
  const kalani = (L) => { const n = 100 - L.reduce((t, x) => t + Math.round(100 * (+x.pay || 0)), 0); return L.length > 1 && n >= 2 ? `<p class="soft small">Kalan %${n} birkaç küçük gruba dağılıyor.</p>` : ""; };
  const senaryo = (k, i, opts) => { const L = dizi(k.senaryo), var1 = L.some((x) => x.ana); return L.map((x, j) => `<div class="e35s${x.ana ? " ana" : ""}"><small>${x.ana ? "Ana senaryo" : var1 ? "Alternatif" : `${j + 1}. grup`}</small><b>${esc(x.ad)}</b><span class="e35p"><i style="width:${Math.max(1, 100 * (+x.pay || 0))}%"></i></span><em class="num">${yz(+x.pay || 0)}</em><small class="soft">${kes(x.uye)}</small>${hg(opts, "sistem", i, "Haritada gör", x.tur ?? x.ad ?? j)}</div>`).join("") + kalani(L); };
  const YON = { "güçlendi": "▲ güçlendi", "zayıfladı": "▼ zayıfladı", "belirgin değişmedi": "belirgin değişmedi" };
  const dambil = (v) => `<span class="e35n du" aria-hidden="true"><s style="left:${100 * Math.min(v[0], v[1])}%;width:${100 * Math.abs(v[1] - v[0])}%"></s><i style="left:${100 * v[1]}%"></i><i class="on" style="left:${100 * v[0]}%"></i></span>`;
  const hukum = (v) => (!v[2] ? "belirgin değişmedi" : v[1] > v[0] ? "güçlendi" : "zayıfladı");
  const degisimSatir = (x) => `<div class="e35o"><b>${ara(x.ilk, x.son)}${tekKurum(x.urun) ? ` <span class="e35c">yalnız ${tekKurum(x.urun)}</span>` : ""}</b>${dambil(x.soguk)}<small>Soğuk ${yz(x.soguk[0])} → ${yz(x.soguk[1])}${hukum(x.soguk) === hukum(x.duzen) ? "" : `, <strong>${YON[hukum(x.soguk)]}</strong>`}. Düzen ${yz(x.duzen[0])} → ${yz(x.duzen[1])}${hukum(x.soguk) === hukum(x.duzen) ? `. İkisi de <strong>${YON[hukum(x.soguk)]}</strong>` : `, ${hukum(x.duzen)}`}.</small></div>`;
  const ETIKET = { sistem: () => "Soğuk sistemi", tek: (k) => `Yalnız ${esc(k.tek)}, sessizce izleniyor`, izlenen: () => "İzlenen hafta, sistem değil", isaret: () => "Uzak işaret" };
  const sayi = (ad, U) => (sirali(U).length ? `<div class="e35o"><b>${esc(ad)}</b><small>${kes(U)}</small></div>` : olcu(ad, U));
  // başlık kartın ana senaryosuysa öyle olduğu yazılır: "soğuk sistemi" ile "belirgin soğuk inmiyor" yan yana çelişki gibi durmasın
  const enCok = (k) => dizi(k.senaryo).some((x) => x.ana && x.ad === k.baslik), kucuk = (x) => String(x).replace(/^./, (a) => a.toLocaleLowerCase("tr"));
  const kart = (k, i, opts) => { const ust = `<span class="e35c${k.tur === "sistem" ? " var" : ""}">${ETIKET[k.tur] ? ETIKET[k.tur](k) : ""}</span><strong>${ara(k.ilk, k.son)}</strong>`; return k.tur === "isaret" ? `<div class="e35x">${ust}${dizi(k.soz).map((x) => `<span class="soft">${esc(x)}</span>`).join("")}</div>`
    : `<div class="e35x"><button class="e35xb" data-k35="${i}">${ust}<span>${enCok(k) ? `En çok üye: ${esc(kucuk(k.baslik))}` : esc(k.baslik)}</span>${olcu("Soğuk İstanbul'un üstüne ulaşıyor", k.ulasan)}${sayi("Bölgesel düzen kuruluyor", k.duzen)}${sayi("Kentin bir yerinde kar", karU(k.kar))}<span class="e35ac">Ayrıntılı incele</span></button>${hg(opts, "sistem", i)}</div>`; };
  const karSatir = (k) => { const L = sirali(karU(k.kar)); return L.length ? `<div class="e35ms">${L.map(([m, v]) => { const q = k.kar[m], z = num(q.merkez); return `<div class="e35m"><span>${KISA[m] || esc(m)}</span><span class="e35p"><i class="ac" style="width:${(100 * v[0]) / v[1]}%"></i>${z === null ? "" : `<i style="width:${(100 * z) / v[1]}%"></i>`}</span><span class="num">${+v[0]}/${+v[1]}</span><small>${z === null ? "" : `Merkezde ${z}. `}En kalabalık gün ${uzun(q.gun)}: ${+q.gun_k}/${+v[1]}</small></div>`; }).join("")}</div><p class="e35k"><span><i class="ac"></i>kentin bir yerinde</span><span><i></i>merkezde</span></p>` : '<p class="soft">Bu sabahın verisinde İstanbul karı yok, değerlendirilmedi.</p>'; };
  const bolge = (T) => { const L = Object.entries(T || {}).filter(([, v]) => num(v) !== null); return L.length ? `<div class="e35u num">${L.map(([a, v]) => `<div><b>${yz(v)}</b>${esc(a)}</div>`).join("")}</div>` : ""; };
  const gucboz = (k, y) => { const g = dizi(k.guclendiren), b = dizi(k.bozan); return g.length ? `<div class="e35gb"><div><h3>▲ Güçlendirir</h3>${liste(g.map(buyuk))}</div><div><h3>▼ Bozar</h3>${liste(b.map(buyuk))}</div></div><p class="soft small">${y("Bu koşuda soğuğun ulaştığı ve ulaşmadığı üyeleri ayıran ölçülerdir. Eşlik eder, nedeni kanıtlamaz.")}</p>` : '<p>Üyeler bu koşuda birbirinden ölçülebilir bir koşulla ayrılmıyor; neyin güçlendireceği ya da bozacağı bu veriden söylenemez.</p>'; };
  // birkaç ayrılık aynı sözle başlıyorsa söz bir kez yazılır; bakılacaklar listesi ayrılığın sayılarını yinelemez
  const ORTAK = "Üye yayılımına göre en belirgin ayrılık ";
  const ayrilik = (k, bos) => { const L = dizi(k.ayrisma).map(String), o = L.length > 1 && L.every((x) => x.startsWith(ORTAK)); return (o ? "<p>Üye yayılımına göre en belirgin ayrılıklar:</p>" : "") + liste(o ? L.map((x) => buyuk(x.slice(ORTAK.length))) : L, bos); };
  const izle = (k) => dizi(k.izle).map(String).map((x) => { const i = x.indexOf(": "); return i > 0 && dizi(k.ayrisma).some((a) => String(a).endsWith(x.slice(i + 2))) ? x.slice(0, i) + "?" : x; });
  const anaKart = (E) => E.kartlar.find((k) => k.tur === "sistem") || E.kartlar.find((k) => k.tur !== "isaret");
  const varis = (V) => { const L = Object.entries(V || {}).filter(([, v]) => dizi(v).length === 3 && v.every(tarihMi)); return L.length ? `<p>Soğuğun geliş günü, üyelerin ortası: ${L.map(([m, v]) => `${KISA[m] || esc(m)} ${kisa(v[1])}${v[0] === v[2] ? "" : ` (${kisa(v[0])} – ${kisa(v[2])})`}`).join(", ")}.</p>` : ""; };
  const ortaVaris = (k) => Object.values((k && k.varis) || {}).filter((v) => dizi(v).length === 3 && tarihMi(v[1])).map((v) => v[1]).sort().reduce((_, x, i, L) => L[L.length >> 1], undefined);      // modellerin ortancalarının ortası
  const seri = (k) => { const L = dizi(k.seri).filter((x) => tarihMi(x[0])); return L.length > 1 ? `<div class="e35w"><table class="e35b num"><thead><tr><th>Sabah</th><th>Düzen</th><th>Soğuk</th><th>Kar</th></tr></thead><tbody>${L.map((x) => `<tr><td>${kisa(x[0])}</td>${[1, 2, 3].map((j) => `<td>${num(x[j]) === null ? "yok" : yz(x[j])}</td>`).join("")}</tr>`).join("")}</tbody></table></div><p class="soft small">Üye payları. Kar sütunu en çok kar gösteren modelin payıdır.</p>` : ""; };

  // ana kartın bölümleri ana ekranda açık durur; ayrıntı penceresi onları yinelemez, yalnız ekranda olmayanı ekler
  function ayrinti(E, k, opts) {
    const i = E.kartlar.indexOf(k), ana = k === anaKart(E), y = birKez(), S = seri(k), tekSen = dizi(k.senaryo).some((x) => x.ana && x.ad === k.baslik), guc = dizi(k.guclendiren).length > 0;
    const gecmis = suz(y, dizi(k.degisim).map((x) => (S ? String(x).replace(/^Soğuğun İstanbul üstüne ulaştığı üye payı: \d[^.]*\.\s*/, "") : x)));
    return bag(`<div class="e35ust"><div><span class="e35c${k.tur === "sistem" ? " var" : ""}">${ETIKET[k.tur](k)}</span><h2 id="e35db">${ara(k.ilk, k.son)}</h2></div><button data-kapat aria-label="Kapat">Kapat</button></div>
<div class="e35ic" tabindex="-1">${tekSen ? "" : `<p class="e35bb">${esc(k.baslik)}</p>`}${k.neden ? `<p>Tek bir ana senaryo yok: ${esc(k.neden)}.</p>` : ""}
${anahtar({ ...karU(k.kar), ...k.ulasan })}${olcu("Bölgesel düzen kuruluyor", k.duzen)}${olcu("Soğuk İstanbul'un üstüne ulaşıyor", k.ulasan)}${olcu("Kentin bir yerinde kar", karU(k.kar), k.kar_not)}${varis(k.varis)}${hg(opts, "sistem", i)}
<h3>Güzergâhlar</h3>${senaryo(k, i, opts)}${liste(k.senaryo_not)}
${ana ? "" : `<h3>Modeller ve üyeler nerede ayrışıyor</h3>${ayrilik(k, "Belirgin bir ayrılma ölçülmedi.")}${hg(opts, "ayrisma", i, "Ayrılığı haritada gör", undefined, k)}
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
  const adi = (s) => baslikDuz(String(s).replace(/^(?:Sistem|SİSTEM) \d+ · /, "Soğuk sistemi, ")), baslikDuz = (s) => (s.length > 4 && s === s.toLocaleUpperCase("tr") ? s.charAt(0) + s.slice(1).toLocaleLowerCase("tr") : s.replace(/^[A-ZÇĞİÖŞÜ]{5,}(?= )/, (a) => a.charAt(0) + a.slice(1).toLocaleLowerCase("tr")));

  // --- sayfanın bölümleri: sırası, adı, dizindeki kısa adı ---
  const BOL = [["ozet", "Günün meteorolojik özeti", "Özet"], ["degisim", "Dünden bugüne", "Değişim"], ["cizelge", "35 günlük zaman çizelgesi", "Çizelge"], ["sistem", "Takip edilen sistemler", "Sistemler"], ["senaryo", "Ana ve alternatif senaryolar", "Senaryolar"], ["model", "Model haritaları", "Model haritaları"], ["yz", "Yapay zekâ tahmin haritaları", "Yapay zekâ haritaları"], ["erken", "Erken sistem takibi", "Erken işaretler"], ["bilim", "Ayrıntılı bilimsel analiz", "Bilimsel analiz"], ["veri", "Veri güncelliği ve güvenilirlik", "Veri"]];
  const bolumu = (k, ic, alt = "", ad) => `<section class="e35bl" id="b35-${k}" aria-labelledby="b35h-${k}"><h2 id="b35h-${k}">${esc(ad || BOL.find(([x]) => x === k)[1])}</h2>${alt ? `<p class="soft small">${alt}</p>` : ""}${ic}</section>`;
  // belgelerde iki tahminin iç adları geçer; ekranda her yerde aynı iki ad kullanılır
  const AD2 = { eski: "temel tahmin", yeni: "geliştirilen tahmin", iki: "iki tahmin" }, EK2 = (x) => x.replace(/a/g, "e").replace(/[uı]/g, "i");
  // sınama metinlerindeki "yeni yöntem" ile "eski yöntem": ekranda ne yaptıklarını söyleyen adlarıyla
  const YONTEM = { "": "yöntemi", in: "yönteminin", e: "yöntemine", i: "yöntemini", de: "yönteminde", den: "yönteminden", le: "yöntemiyle" }, yontem = (x) => x.replace(/([yY])eni yöntem(in|den|de|le|e|i)?(?![a-zçğıöşü])/g, (_, y, ek) => `${y === "Y" ? "E" : "e"}rken işaret ${YONTEM[ek || ""]}`).replace(/eski yöntem/g, "haftalık yöntem").replace(/Eski yöntem/g, "Haftalık yöntem").replace(/eski haftalık (?=tahmin|yöntem)/g, "haftalık ");
  // belgelerdeki dünya saati İstanbul saatine çevrilir; ekranın kalanı da öyle yazar
  const yerel = (x) => (!x.includes("UTC") ? x : x.replace(/(\d{4}-\d\d-\d\d) (\d\d:\d\d) UTC/g, (_, g, s) => an(`${g}T${s}Z`)).replace(/\b([01]?\d|20)(?::(\d\d))? UTC/g, (_, s, d) => `${String(+s + 3).padStart(2, "0")}:${d || "00"}`));
  const soz = (x) => (typeof x !== "string" ? x : yerel(/yöntem|eski haftalık/i.test(x) ? yontem(motorSoz(x)) : motorSoz(x)));
  const motorSoz = (x) => (!/motor/i.test(x) ? x : x.replace(/(eski|[yY]eni|[iİ]ki)( haftalık)? motor([a-zçğıöşü]*)( da(?![a-zçğıöşü]))?/gi, (_, a, h, ek, da) => { const y = AD2[a.toLocaleLowerCase("tr")] + EK2(ek) + (da ? " de" : ""); return /^[EYİI]/.test(a) ? buyuk(y) : y; }).replace(/([bB]u) motor([a-zçğıöşü]*)/g, (_, b, ek) => `${b} analiz${EK2(ek)}`).replace(/(geliştirilen tahmin\S*) eskiden/gi, "$1 temel tahminden").replace(/(geliştirilen tahmin\S*) eskiye/gi, "$1 temel tahmine"));
  const sozlu = (x) => (typeof x === "string" ? soz(x) : Array.isArray(x) ? x.map(sozlu) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k, sozlu(v)])) : x);

  // --- verinin yaşı: telefonun saatine göre; [data-yas] yerleri gunluk35.js dakikada bir yeniler ---
  const yas = (t, simdi = Date.now()) => { const d = (simdi - Date.parse(t)) / 6e4; return !Number.isFinite(d) ? "" : d < 2 ? "az önce" : d < 90 ? `${Math.round(d)} dakika önce` : d < 2880 ? `${Math.round(d / 60)} saat önce` : `${Math.floor(d / 1440)} gün önce`; };
  const yasli = (t, simdi) => (yas(t, simdi) ? `<span data-yas="${esc(t)}">${yas(t, simdi)}</span>` : "");
  const BAYAT = 26 * 36e5;

  // --- gunluk35/analiz: bu sabahın günü ve kesimi motor belgesiyle aynıysa kullanılır, değilse yok sayılır ---
  const analizi = (A, d) => (A && typeof A === "object" && A.sema === 1 && A.gun === d.gun && (!A.kesim || Date.parse(A.kesim) === Date.parse(d.kesim)) ? A : null);
  const nesne = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : {}), nesneler = (L) => dizi(L).filter((x) => x && typeof x === "object");
  const qd = (q, ad, alt = "", k = "") => `<button class="e35hg${k}" data-q="${esc(JSON.stringify(q))}"><span>${esc(ad)}${alt ? `<small>${esc(alt)}</small>` : ""}</span></button>`;
  const donemAd = (gun, a, b) => ara(kay(gun, a), kay(gun, b));
  // 11. günden sonrası: her dönemin üye öbekleri; pay üye payıdır. ana: öne çıkan öbeğin sırası, null ise yoktur
  const donemL = (A) => nesneler(A && A.donem).filter((x) => tarihMi(x.ilk) && tarihMi(x.son));
  const payi = (k) => (num(k.uye) !== null && num(k.toplam) ? `${+k.toplam} üyenin ${+k.uye} tanesi` : num(k.pay) === null ? "" : yz(+k.pay));
  function donemler(A, m, opts) {
    const L = donemL(A); if (!L.length) return ""; const hrt = (q, ad) => (m && m.yz && q && opts && typeof opts.harita === "function" ? qd(q, ad) : ""), G = L.map((x) => [fark(A.gun, x.ilk) , fark(A.gun, x.son)]);
    return `<h3 id="e35uz">${G[0][0]}. günden sonra, dönem dönem</h3><p class="soft small">Yüzdeler o gelişimi gösteren üyelerin payıdır, olasılık değildir. “Türkiye'ye soğuk”, 850 hPa sıcaklığı normalin en az 4,3 °C altında demektir; kar için yeterli soğuk anlamına gelmez.</p>${L.map((x, i) => { const K = nesneler(x.kume), ana = x.ana === undefined ? 0 : x.ana, on = K[ana];
      return `<details${i ? "" : " open"}><summary><span>${ara(x.ilk, x.son)}<small>${G[i][0]}–${G[i][1]}. gün${on ? `. En çok üye: ${esc(on.ad)}` : K.length ? "" : ". Öne çıkan gelişim yok"}</small></span></summary><div class="e35d">${G[i][0] <= 14 ? '<p class="soft small">14. güne kadar olan günlerin ana değerlendirmesi çizelgenin altındaki haftalardadır; burada yalnız üye payları var.</p>' : ""}${par([x.metin, x.gidis].filter((t) => typeof t === "string" && t.trim()))}${K.map((k, j) => `<div class="e35s${j === ana && K.length > 1 ? " ana" : ""}"><small>${K.length < 2 ? "Tek gelişim" : j === ana ? (x.yakin ? "En çok üye, az farkla" : "Ana senaryo") : ana === null ? `${j + 1}. grup` : "Alternatif"}</small><b>${esc(k.ad)}</b><span class="e35p"><i style="width:${Math.max(1, Math.min(100, 100 * (+k.pay || 0)))}%"></i></span><em class="num">${num(k.pay) === null ? "" : yz(+k.pay)}</em>${num(k.uye) !== null && num(k.toplam) ? `<small class="soft">${payi(k)}</small>` : ""}${k.metin ? `<small class="soft">${esc(String(k.metin).replace(/^Üyelerin %\d+'\S+\.\s*/, ""))}</small>` : ""}${hrt(k.harita, "Haritada gör")}</div>`).join("")}${hrt(x.harita, "Bu dönemin haritası")}</div></details>`; }).join("")}`;
  }

  // --- haritalara geçiş ---
  // m.hazir: o sabah çizilebilen kısayolların adları; katalog okunmadan bilinmez, o zaman hepsi durur
  const HAZIR = [["850 hPa sıcaklık ve basınç", "Soğuk hava nerede"], ["500 hPa ve yer basıncı", "Üst hava ve basınç"], ["Kar birikimi", "Yağan karın su karşılığı"], ["24 saatlik yağış", "Günlük yağış"], ["Deniz etkili kar göstergesi", "Marmara ve Karadeniz"], ["Haftalık 850 hPa sıcaklık farkı", "Haftanın normalden farkı"]];
  const BANT = [["g1", 1, 10, "gün gün"], ["g2", 11, 15, "gün gün senaryolar"], ["h3", 16, 21, "dönem ortalaması"], ["h4", 22, 28, "dönem ortalaması"], ["h5", 29, 35, "dönem ortalaması"]];
  const gecTarih = (m, d) => (m.gun === d.gun ? "" : `<p class="g35u">Bu sabahın haritaları henüz yok. Açılan haritalar ${esc(uzun(m.gun))} sabahının.</p>`);
  const modelBol = (m, d) => (m && m.model ? `${gecTarih(m, d)}${qd({ tur: "model" }, "Bütün model haritaları", "Katman, model, düzey ve gün seçilir", " ana")}<div class="e35hz">${HAZIR.filter(([ad]) => !Array.isArray(m.hazir) || m.hazir.includes(ad)).map(([ad, alt]) => qd({ tur: "model", ad }, ad, alt)).join("")}</div>` : `<p>${esc((m && m.neden) || "Bu sabahın haritaları henüz yok. Rapor haritalardan bağımsızdır, eksilmez.")}</p>`);
  const yzBol = (m, d) => (m && m.yz ? `${gecTarih(m, d)}<div class="e35hz">${BANT.map(([b, x, y, alt]) => qd({ tur: "yz", b }, donemAd(m.gun, x, y), `${x}–${y}. gün, ${alt}`)).join("")}</div>` : `<p>${esc((m && m.nedenYz) || "Bu sabah yapay zekâ haritaları yok.")}</p>`);

  // 7K "Erken sistem takibi": opts.erken geçerli bir ye.json ise bölümü erken7k.js doldurur; "bekle" ise yeri tutulur; yoksa nedeni yazılır
  const erken = (opts) => typeof ERKEN7K !== "undefined" && !!opts && ERKEN7K.gecerli(opts.erken);
  const erkenBol = (opts) => (erken(opts) ? '<div class="e7"></div>' : opts && opts.erken === "bekle" ? '<div class="e7bk"><p class="soft">Erken işaretler açılıyor.</p></div>' : `<p>${esc((opts && opts.erkenNeden) || "Bu sabah erken işaret kaydı yok.")}</p>`);
  const DONEM = (E) => (E.atmosfer_donem ? `Akış ve sıcaklık ${esc(E.atmosfer_donem)} tahmininin ortalamasıdır, bugünün gözlemi değildir.` : "4–10. gün tahmininin ortalamasıdır.");

  // --- veri: her kaynağın koşusu, yaşı, üyesi, son günü ---
  function veriBol(E, d, A, y, simdi) {
    const K = nesneler(A && A.kaynak).filter((k) => k.ad), zaman = (t) => typeof t === "string" && !Number.isNaN(Date.parse(t)), sat = (ad, sag, L, not) => `<div class="e35v"><b>${esc(ad)}</b><span>${sag}</span><small>${L.filter(Boolean).join("; ")}${not ? `. ${esc(not)}` : ""}</small></div>`;
    const kosu = (k) => (zaman(k.kosu) ? `${esc(an(k.kosu))} koşusu, ${yasli(k.kosu, simdi)}` : "koşu saati yazılmamış"), eksikG = (x) => { const L = dizi(x).filter(tarihMi); return num(x) ? `eksik ${+x} gün` : L.length ? `eksik ${L.length > 1 ? "günler" : "gün"}: ${L.map(kisa).join(", ")}` : ""; };
    const kay2 = K.length ? K.map((k) => sat(k.ad, num(k.uye) ? `${+k.uye} üye` : "", [kosu(k), tarihMi(k.son_gun) ? `son günü ${uzun(k.son_gun)}` : num(k.son_gun) ? `${+k.son_gun}. güne kadar` : "", eksikG(k.eksik_gun)], k.not)).join("") : dizi(E.kaynak).filter((k) => k && k.ad).map((k) => sat(k.ad, num(k.uye) ? `${+k.uye} üye` : "", [kosu(k), tarihMi(k.ilk) && tarihMi(k.son) ? ara(k.ilk, k.son) : "", dizi(k.eksik).length ? `inmeyen ${k.eksik.length} gün` : ""])).join("");
    const cum = (L, ad, m) => dizi(L).map((x) => (typeof x === "string" ? { [m]: x } : nesne(x))).filter((x) => x[ad] || x[m]), G = cum(A && A.guvenilirlik, "aralik", "metin"), X = cum(A && A.eksik, "ad", "neden"), kur = K.length ? y(nesne(A.kurum).metin) : "", bayat = simdi - Date.parse(d.kesim) > BAYAT;
    return `${bayat ? `<p class="g35u">Bu analizin verisi ${yasli(d.kesim, simdi)} toplandı. Yeni koşular bu sayfada yok.</p>` : ""}<p>Analiz, ${esc(an(d.kesim))} saatine kadar yayımlanan koşularla hazırlandı (${yasli(d.kesim, simdi)}). Yeni analiz her sabah gelir.</p>
${kay2 ? `<h3>Kullanılan koşular</h3>${kay2}` : ""}${kur ? `<p class="soft small">${esc(kur)}</p>` : ""}
${X.length ? `<h3>Bu sabah eksik kalanlar</h3><ul class="e35l">${X.map((x) => `<li>${x.ad ? `<b>${esc(x.ad)}</b>` : ""}${x.ad && x.neden ? ": " : ""}${esc(x.neden ?? "")}</li>`).join("")}</ul>` : ""}
${G.length ? `<h3>Ne kadar güvenilir</h3>${G.map((x) => `<div class="e35v">${x.aralik ? `<b>${esc(x.aralik)}</b>` : ""}<small>${esc(x.metin ?? "")}${x.kaynak ? ` <i>${esc(x.kaynak)}</i>` : ""}</small></div>`).join("")}` : ""}
${dizi(E.belirsizlik).length ? `<h3>Belirsizlikler</h3>${liste(suz(y, E.belirsizlik))}` : ""}`;
  }
  // başlık kartı: verinin alındığı saat, en yeni koşunun yaşı, gelmeyen model
  function tazelik(A, d, gun, simdi) {
    const g = new Date(d.kesim), yeni = nesneler(A && A.kaynak).map((k) => k.kosu).filter((t) => Date.parse(t) <= g).sort((a, b) => Date.parse(b) - Date.parse(a))[0], X = nesneler(A && A.eksik).map((x) => x.ad).filter((ad) => /^(GEFS|GFS|ECMWF)/.test(ad || ""));
    const ne = g.toLocaleDateString("en-CA", { timeZone: TZ }) === gun ? `bugün ${g.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: TZ })}` : an(d.kesim);
    return `Veriler ${esc(ne)} itibarıyla alındı${yeni ? `; en yeni model koşusu ${yasli(yeni, simdi)}` : ""}.${X.length ? ` Eksik: ${esc(X.join("; "))}.` : ""}`;
  }
  // iki sabahın farkı: analiz belgesinin satırları, sonra haftaların iki noktalı çizgisi
  function degisimBol(E, d, A, y, opts, ai) {
    const D = E.degisim || {}, L = dizi(A && nesne(A.degisim).satir).map((x) => { const m = typeof x === "string" && /^([^:.]{3,40}): (.+)$/s.exec(x); return m ? { konu: m[1], metin: buyuk(m[2]) } : typeof x === "string" ? { metin: x } : nesne(x) === x ? { ...x } : null; }).filter(Boolean), v = (x) => (x === null || x === undefined || x === "" ? "" : esc(String(x)));
    // iki sayının başında aynı tarih duruyorsa bir kez de yazılmaz: başlıkta zaten var
    for (const x of L) { const [a, b] = [x.once, x.simdi].map((q) => /^(.+), (%[\d,]+)$/.exec(String(q ?? ""))); if (a && b && a[1] === b[1]) Object.assign(x, { once: a[2], simdi: b[2] }); }
    const ic = L.map((x, i) => { const m = y(x.metin); return v(x.once) || v(x.simdi) || m ? `<div class="e35f">${x.konu && !(i && x.konu === L[i - 1].konu) ? `<b>${esc(x.konu)}</b>` : ""}${v(x.once) && v(x.simdi) ? `<span class="num">${v(x.once) === v(x.simdi) ? "" : `${v(x.once)} → `}${v(x.simdi)}</span>` : ""}${m ? `<p>${esc(m)}</p>` : ""}</div>` : ""; }).join("");
    const cizgi = dizi(D.L).map(degisimSatir).join("");
    return (tarihMi(D.gun) ? (D.ayni_kosu ? "<p>Önceki sabahtan beri yeni koşu yok; değişim değerlendirilmedi.</p>" : ic + (cizgi ? `${ic ? "<h3>Haftaların değişimi</h3>" : ""}<p class="soft small">Aynı takvim günleri. Boş halka önceki, dolu nokta bugün.</p>${cizgi}` : "") + hg(opts, "degisim", ai, "Değişimi haritada gör")) : ic || "<p>Karşılaştırılacak önceki kayıt yok; değişim bugünden itibaren izlenecek.</p>") + acilir("Neler değişti, ayrıntı", liste(suz(y, D.soz)));
  }

  function html(d, gun = bugun(), S = { tur: "soguk", sec: null }, opts) {
    if (!gecerli(d)) return "";
    const E = d.ekran, K = E.kartlar, ana = anaKart(E), ai = K.indexOf(ana), D = E.degisim || {}, sis = E.durum.tip === "sistem", y = birKez(), o = opts || {}, A = analizi(o.analiz, d), m = o.merkez || null, simdi = o.simdi || Date.now();
    // sayıları aşağıdaki kartta ve İstanbul bölümünde duran cümleler değerlendirmede yinelenmez
    const oz = suz(y, nesne(A && A.ozet).satir), deg = suz(y, dizi(E.degerlendirme).filter((x) => !(ana && ((/^İstanbul'da kar ayrı bir soru/.test(x) && sirali(karU(ana.kar)).length) || (/^O hafta yine de izleniyor/.test(x) && ana.tur === "izlenen")))));
    // sistem yokken: başlıktaki hükmü ve aşağıdaki güçlendiren–bozan listesini yineleyen sözler çıkar
    const olc = ana ? [...dizi(ana.guclendiren), ...dizi(ana.bozan)] : [], neden = dizi(E.neden).filter((x) => !dizi(E.atmosfer).includes(x) && !(olc.length && olc.every((q) => String(x).includes(q)))).map((x) => buyuk(String(x).replace(/^Ölçütü geçen sistem yok: /, "")));
    const sec = S.sec ?? tepe(E, S.tur, ana), kutu = (h, i) => { const o = h.olasilik && h.olasilik.soguk; return `<div><b class="soz">${o ? esc(buyuk(String(o.soz ?? "").replace("yaklaşık ", ""))) : h.bant[1] <= 14 ? "Veri eksik" : "Belirsiz"}</b>${i < 2 ? ara(h.ilk, h.son, kisa) : `${kisa(h.ilk)} sonrası`}</div>`; };
    const og = [...new Set(E.haftalar.slice(0, 3).map(olagan).filter(Boolean))], olag = og.length === 1 ? og[0] : "";
    const soru = E.soru ? buyuk(String(E.soru).replace(/^Sonraki analizin yanıtlaması gereken soru: /, "")) : "";
    const ust = oz.length ? oz.slice(0, 3) : deg.slice(0, 2), kalan = oz.length ? oz.slice(3) : deg.slice(2), once = tarihMi(D.gun) ? D.gun : A && tarihMi(nesne(A.degisim).onceki) ? A.degisim.onceki : null;
    return bag(`<div class="e35">
${d.gun === gun ? "" : `<p class="g35u">Bugünün analizi henüz yok. Bu, ${esc(uzun(d.gun))} analizidir.</p>`}
<section class="e35bl ilk" id="b35-ozet" aria-labelledby="b35h-ozet"><div class="e35k1"><h2 id="b35h-ozet" class="e35et">Günün meteorolojik özeti</h2><p class="e35ta">${esc(haftali(d.gun))}</p>
<p class="e35bas">${esc(E.durum.baslik)}</p><p class="e35alt">${esc(E.durum.alt)}</p>
<h3>İstanbul'un üstüne soğuk ulaşma olasılığı</h3><div class="uclu num">${E.haftalar.slice(0, 3).map(kutu).join("")}</div>
${olag ? `<p class="e35ol">Kışın olağanı yaklaşık ${olag}. Kar değil, yaklaşık 1500 metredeki soğuktur.</p>` : ""}
<p class="e35ys">${tazelik(A, d, gun, simdi)} Deneme raporudur, ana tahmini değiştirmez.</p></div>
<div class="e35ix" role="navigation" aria-label="Rapordaki bölümler">${BOL.slice(1).map(([k, , ad]) => `<button data-b35="${k}">${ad}</button>`).join("")}</div>
<div class="e35deg"><h3>Yapay zekânın bugünkü değerlendirmesi</h3>${par(ust)}${acilir("Devamı", par([...kalan, ...(sis && !oz.length ? suz(y, [E.yakin]) : [])]) + (sis && dizi(E.atmosfer).length ? `<h4>Atmosferin genel düzeni</h4><p class="soft">${DONEM(E)}</p>${par(suz(y, E.atmosfer))}` : "") + (soru && !ana ? par([soru]) : ""))}</div>
${sis ? "" : `<h3>Neden sistem yok?</h3>${par(suz(y, neden.slice(0, 1)))}${E.yakin ? `<h3>Önümüzdeki üç gün</h3>${par(suz(y, [E.yakin]))}` : ""}${acilir("Atmosferin genel düzeni", (dizi(E.atmosfer).length ? `<p class="soft">${DONEM(E)}</p>` : "") + liste(suz(y, E.atmosfer), "Bu sabahın verisi bu soruyu yanıtlamaya yetmiyor."))}${acilir("Ölçüte en çok yaklaşan işaretler", liste(suz(y, neden.slice(1))))}`}</section>

${bolumu("degisim", degisimBol(E, d, A, y, opts, ai), once ? `${uzun(once)} sabahı ile ${uzun(d.gun)} sabahı` : "", once && fark(once, d.gun) !== 1 ? "Önceki analizden bugüne" : "")}

${bolumu("cizelge", `<div class="secim e35sec" role="group" aria-label="Çizelgede ne görünsün">${Object.entries(TUR).map(([k, [a]]) => `<button data-t35="${k}" aria-pressed="${k === S.tur}">${a}</button>`).join("")}</div>
<p class="soft small e35ne">${TUR[S.tur][1]}.</p>
<div id="e35cz">${cizelge(E, S.tur, sec)}</div>
${haftalar(E, y, A)}
${acilir("Günlük sayılar, tablo", `<div class="e35tb">${tablo(E, S.tur) || "Bu ölçü bugünün verisinde yok."}</div>`)}`, `Bir güne dokun, sayıları gör. ${y("Üye payı olasılık değildir.")}`)}

${bolumu("sistem", `${K.length ? (ana ? anahtar(ana.ulasan) : "") + K.map((k, i) => kart(k, i, opts)).join("") : "<p>Bugün izlenen bir sistem ya da hafta yok.</p>"}
<h3>İstanbul'da ne olabilir</h3>${ana ? `<p class="soft small">${ara(ana.ilk, ana.son)}. Kar gösteren üyeler</p>${karSatir(ana)}` : ""}${liste(suz(y, E.istanbul && E.istanbul.soz))}`, ana ? "Karta dokununca ayrıntısı açılır" : "")}

${bolumu("senaryo", `${ana ? `<h3>${ara(ana.ilk, ana.son)}</h3><p class="soft small">Yüzdeler kurumlara eşit ağırlık verilmiş üye payıdır.</p>${ana.neden ? `<p>Tek bir ana senaryo yok: ${esc(ana.neden)}.</p>` : ""}${senaryo(ana, ai, opts)}${dizi(ana.senaryo).some((x) => x.ana && x.pay < 0.5) ? "<p>Ana senaryo en kalabalık gelişimdir, ama üyelerin yarısına ulaşmıyor.</p>" : ""}
<h3>Modeller nerede anlaşamıyor</h3><p class="soft small">Noktalar birbirinden uzaksa modeller ayrışıyor</p>${anahtar({ ...karU(ana.kar), ...ana.ulasan }, true)}${olcu("Bölgesel düzen", ana.duzen)}${olcu("Soğuk İstanbul'un üstünde", ana.ulasan)}${olcu("İstanbul merkezde kar", karU(ana.kar, "merkez"))}${ayrilik(ana)}${hg(opts, "ayrisma", ai, "Ayrılığı haritada gör", undefined, ana)}
<h3>Güçlenmesi ya da bozulması için</h3>${gucboz(ana, y)}<h3>Sonraki koşuda bakılacaklar</h3>${liste([...(soru ? [soru] : []), ...izle(ana)])}` : "<p>Bugün senaryoya ayrılacak bir sistem ya da hafta yok.</p>"}${donemler(A, m, opts)}`)}

${bolumu("model", modelBol(m, d), "GEFS, GFS ve ECMWF koşularının kendi haritaları")}
${bolumu("yz", yzBol(m, d), "Bütün modellerin üyelerinden kurulan 35 günlük tahmin haritaları. 15. günden sonrası neredeyse yalnız GEFS üyelerine dayanır.")}
${bolumu("erken", `<p class="e35dn"><span class="e35c">Deneysel işaret, sessizce izlenir</span></p>${erkenBol(opts)}`)}
${bolumu("bilim", [...dizi(E.bilim), ...dizi(d.bolum)].map((b) => acilir(adi(String(b.ad)), dizi(b.satir).map((x) => bilimSatir(String(x))).join(""))).join("") || "<p>Raporun uzun metni bu sabah yok.</p>", "Raporun bütün metni ve geçmiş sınaması")}
${bolumu("veri", `${veriBol(E, d, A, y, simdi)}<p class="soft small e35son">Veri kesimi ${esc(an(d.kesim))}, hazırlanma ${esc(an(d.uretim))}.</p>`)}
<dialog class="e35dlg" aria-labelledby="e35db"></dialog></div>`);
  }

  // erken takip bölümü sayfadan sonra gelebilir: yalnız kendi yeri değişir
  function erkenKur(el, opts) { const b = el.querySelector("#b35-erken"); if (!b) return; const yer = b.querySelector(".e7, .e7bk") || b.lastElementChild; yer.outerHTML = bag(erkenBol(opts)); if (erken(opts)) ERKEN7K.bagla(b.querySelector(".e7"), opts.erken, { harita: opts.harita, bag, basliksiz: true }); }
  // S: ekrandaki seçim ({tur, sec}); belge yenilenince korunur. Dönen değer aynı S'dir.
  // opts.harita(q): verilirse harita düğmeleri çizilir ve dokununca çağrılır; q = {tur: "sistem"|"ayrisma"|"degisim", kart, senaryo} | {tur: "yz", b, s} | {tur: "model", ad} | {tur: "ye", …}
  // opts.merkez: {gun, model, yz, neden, nedenYz} harita merkezinin durumu; opts.analiz: gunluk35/analiz belgesi; opts.erken: o günün ye.json'u ya da "bekle"; opts.erkenNeden: yoksa yazılacak söz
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
    if (erken(opts)) erkenKur(el, opts);
    // ölçü değişince yalnız çizelge ve tablo yenilenir; açık bölümler ve sayfanın yeri kalır
    for (const b of el.querySelectorAll("[data-t35]")) b.onclick = () => {
      S.tur = b.dataset.t35; for (const x of el.querySelectorAll("[data-t35]")) x.setAttribute("aria-pressed", x === b);
      bul(".e35ne").textContent = TUR[S.tur][1] + "."; bul("#e35cz").innerHTML = bag(cizelge(E, S.tur, S.sec)); bul(".e35tb").innerHTML = bag(tablo(E, S.tur)) || "Bu ölçü bugünün verisinde yok."; cizelgeOlay();
    };
    for (const b of el.querySelectorAll("[data-k35]")) b.onclick = () => { const p = bul(".e35dlg"); S.kart = b.dataset.k35; p.innerHTML = ayrinti(E, E.kartlar[+b.dataset.k35], opts); p.querySelector("[data-kapat]").onclick = () => p.close(); p.onclick = (e) => { if (e.target === p) p.close(); }; p.showModal(); };
    for (const b of el.querySelectorAll("[data-b35]")) b.onclick = () => bul(`#b35-${b.dataset.b35}`).scrollIntoView({ block: "start" });
    for (const b of el.querySelectorAll("[data-git]")) b.onclick = () => bul("#" + b.dataset.git).scrollIntoView({ block: "start" });
    if (opts && opts.harita) el.onclick = (e) => {
      const b = e.target.closest && e.target.closest(".e35hg"); if (!b) return; if (b.dataset.q) return opts.harita(JSON.parse(b.dataset.q));
      const v = b.dataset, tur = "harita" in v ? "sistem" : "haritaAyrisma" in v ? "ayrisma" : "degisim", p = bul(".e35dlg"); if (p.open) p.close();
      const kart = +(v.harita ?? v.haritaAyrisma ?? v.haritaDegisim); opts.harita({ tur, kart, senaryo: v.senaryo ?? null, varis: ortaVaris(E.kartlar[kart]) });
    };
    return S;
  }
  // geri gidilip bölüm gizlenirse açık kart sayfayı kilitli bırakmasın
  if (typeof addEventListener === "function") for (const x of ["hashchange", "popstate"]) addEventListener(x, () => { const p = document.querySelector(".e35dlg[open]"); if (p) p.close(); });
  return { gecerli, analizi, html, ayrinti, bagla, erkenKur, tablo, soz, sozlu, yas };
})();
if (typeof module !== "undefined") module.exports = EKRAN35;
