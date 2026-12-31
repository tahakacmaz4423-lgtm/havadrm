// Erken sistem takibi (7K, deneme): ye.json'daki adayları, 35 günün çizgisini, koşudan koşuya değişimi, soğuğun beş yönünü ve geçmiş sınamayı gösterir. Hesap yapmaz, hüküm vermez; yazılmamış anahtarın satırı çıkmaz.
// Bildirim ya da rozet üretmez. Bütün paylar 0–1 arasındadır, yalnız siddet.yuzdelik 0–100'dür; null "veri yok"tur ve sıfır diye çizilmez.
const ERKEN7K = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const S = (x) => typeof x === "number" && Number.isFinite(x), dizi = (x) => (Array.isArray(x) ? x : []), nesne = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : {}), GUN = 864e5;
  const tarihMi = (g) => typeof g === "string" && /^\d{4}-\d\d-\d\d$/.test(g) && !Number.isNaN(Date.parse(g)), gunu = (g) => Date.parse(g + "T12:00:00Z");
  const bic = (o) => { const f = new Intl.DateTimeFormat("tr-TR", { timeZone: "UTC", ...o }); return (g) => (tarihMi(g) ? f.format(gunu(g)) : "?"); };
  const uzun = bic({ day: "numeric", month: "long" }), kisa = bic({ day: "numeric", month: "short" }), haftali = bic({ day: "numeric", month: "long", weekday: "long" });
  const kay = (g, n) => new Date(gunu(g) + n * GUN).toISOString().slice(0, 10), fark = (a, b) => Math.round((gunu(b) - gunu(a)) / GUN);
  const ara = (a, b, f = uzun) => (!tarihMi(b) || a === b ? f(a) : a.slice(0, 7) === b.slice(0, 7) ? `${+a.slice(8)}–${f(b)}` : `${f(a)} – ${f(b)}`);
  const sayi = (v, b = 0) => (S(v) ? `${v < 0 && +v.toFixed(b) ? "−" : ""}${Math.abs(v).toLocaleString("tr-TR", { minimumFractionDigits: b, maximumFractionDigits: b })}` : "?"), si = (v, b = 0) => (v > 0 && +v.toFixed(b) ? "+" : "") + sayi(v, b);
  const yz = (p) => (!S(p) ? "?" : p > 0 && p < 0.01 ? "%1'den az" : `%${Math.round(100 * p)}`), buyuk = (s) => String(s).charAt(0).toLocaleUpperCase("tr") + String(s).slice(1);
  const kunye = (L) => dizi(L).filter((x) => typeof x === "string" && x.trim());
  const liste = (L) => (kunye(L).length ? `<ul class="e35l">${kunye(L).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""), par = (x, k = "") => (x ? `<p${k ? ` class="${k}"` : ""}>${esc(x)}</p>` : "");
  const acilir = (ad, ic, alt = "", k = "") => (ic ? `<details class="${k}"><summary><span>${ad}${alt ? `<small>${esc(alt)}</small>` : ""}</span></summary><div class="e35d">${ic}</div></details>` : "");
  // doğrulanmamış adayın metninde bu sözler yer almaz; geçerse o cümle yazılmaz
  // aynı dönem iki kez ölçülmüşse metinde art arda yinelenir; bir kez yazılır
  const YINE = /(\d+[^,;.]*?–\d+ [^,;.%]*(?:%\d+|[+−-]\d+(?:,\d+)? °C)(?: \([^)]*\))?)(?:, \1)+(?!\d)/g;
  const YASAK = /olasılı|uyarı(?!nca)|alarm/i, temiz = (x) => (typeof x !== "string" ? "" : (x.match(/.+?(?:[.!?](?=\s+[A-ZÇĞİÖŞÜ])|$)/gs) || []).map((c) => c.trim()).filter((c) => c && !YASAK.test(c)).join(" ")), temizL = (L) => kunye(L).map((x) => temiz(x.replace(YINE, "$1"))).filter(Boolean);

  const BOLGE = [["turkiye", "Türkiye", "Türkiye'de"], ["balkanlar", "Balkanlar", "Balkanlar'da"], ["italya", "İtalya", "İtalya'da"], ["batiavrupa", "Batı Avrupa", "Batı Avrupa'da"], ["kafkasya", "Kafkasya", "Kafkasya'da"]], bolgeAd = (k) => (BOLGE.find(([b]) => b === k) || [k, k])[1];
  const KAYNAK = { gefs: "GEFS", ifs: "ECMWF IFS", aifs: "ECMWF AIFS", gem: "GEM" }, KURUM = { ifs: "ecmwf", aifs: "ecmwf" };
  // yapısı bozuk belge açılmaz; eksik anahtar bozukluk değildir
  const gecerli = (j) => !!j && j.sema === 1 && tarihMi(j.gun) && !!(j.hukum || dizi(j.aday).length || dizi(j.zaman).length || j.sinama);

  // --- düzey: ad, işaretin biçimi. Tek kurumun gösterdiği aday, belgede ne yazarsa yazsın sessiz izlenir ---
  const DUZEY = { sessiz: "Sessiz izleme", ayrisan: "Ayrışan işaret", guvenilir: "Güvenilir destek" };
  const kurumlar = (a) => [...new Set(dizi(a.kaynak).map((k) => KURUM[k] || k))], tekMi = (a) => a.tek_kaynak === true || kurumlar(a).length === 1;
  const duzeyi = (a) => (tekMi(a) || !DUZEY[a.duzey] ? "sessiz" : a.duzey), isaret = (d) => `<i class="e7s ${d}" aria-hidden="true"></i>`, rozet = (d) => `<span class="e7d">${isaret(d)}${DUZEY[d]}</span>`;
  const adaylar = (j) => dizi(j.aday).filter((a) => a && typeof a === "object" && a.kimlik !== undefined && tarihMi(nesne(a.hedef).merkez || nesne(a.hedef).ilk));
  const hedefi = (a) => { const h = a.hedef, m = h.merkez || h.ilk; return { ilk: tarihMi(h.ilk) ? h.ilk : m, son: tarihMi(h.son) ? h.son : m, merkez: m }; };
  const yeri = (a) => a.bolge_ad || bolgeAd(a.bolge) || "", turu = (a) => a.tur_ad || a.tur || "";

  // --- ortak çizim: tek ölçekli pay çizgisi, arkasında olağan aralık ve olağan pay. Boş gün boşluktur ---
  // D: [{pay, olagan, alt, ust}]; dönen m: çizimdeki yerler
  const TAVAN = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1];
  function olcek(D) { const en = Math.max(0, ...D.flatMap((d) => [d.pay, d.olagan, d.ust]).filter(S)); return TAVAN.find((t) => t >= en * 1.12) || 1; }
  const kesitler = (D, dolu) => { const R = []; D.forEach((d, i) => { if (!dolu(d)) return; const s = R.at(-1); if (s && s.at(-1) === i - 1) s.push(i); else R.push([i]); }); return R; };
  function egri(D, tavan) {
    const n = D.length, X = (i) => (100 * (i + 0.5)) / n, Y = (v) => 100 - (100 * Math.min(v, tavan)) / tavan, f = (v) => +v.toFixed(2), yar = 50 / n;
    const cizgi = (a) => kesitler(D, (d) => S(d[a]) && !(a === "pay" && d.syl)).map((s) => (s.length === 1 ? `M${f(X(s[0]) - yar * 0.6)} ${f(Y(D[s[0]][a]))}h${f(1.2 * yar)}` : s.map((i, k) => `${k ? "L" : "M"}${f(X(i))} ${f(Y(D[i][a]))}`).join(""))).join("");
    // aralığın uçları yarım hücre taşar: tek günlük aralık da görünür
    const bant = kesitler(D, (d) => S(d.alt) && S(d.ust)).map((s) => { const p = [[X(s[0]) - yar, s[0]], ...s.map((i) => [X(i), i]), [X(s.at(-1)) + yar, s.at(-1)]]; return `M${p.map(([x, i]) => `${f(x)} ${f(Y(D[i].ust))}`).join("L")}L${[...p].reverse().map(([x, i]) => `${f(x)} ${f(Y(D[i].alt))}`).join("L")}Z`; }).join("");
    return { X, Y, svg: `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="kl" d="M0 0H100M0 50H100"/><path class="bn" d="${bant}"/><path class="tb" d="M0 100H100"/><path class="ol" d="${cizgi("olagan")}"/><path class="py" d="${cizgi("pay")}"/></svg>` };
  }
  const eksen = (t) => `<span class="e7y num" aria-hidden="true"><b style="top:0">${yz(t)}</b><b style="top:50%">${yz(t / 2)}</b><b style="top:100%">0</b></span>`;
  const anahtar = (D, ek = "") => `<p class="e7k">${D.some((d) => S(d.pay)) ? "<span><i></i>üye payı</span>" : ""}${D.some((d) => S(d.olagan)) ? `<span><i class="ol"></i>olağan pay${D.some((d) => S(d.ust)) ? " ve aralığı" : ""}</span>` : ""}${ek}</p>`;
  const tam = (v) => Math.round(100 * v), durumu = (d) => (!S(d.pay) || !S(d.ust) ? "" : tam(d.pay) > tam(d.ust) ? "olağan aralığın üstünde" : S(d.alt) && tam(d.pay) < tam(d.alt) ? "olağan aralığın altında" : "olağan aralığın içinde");
  const olagani = (d) => (S(d.olagan) ? `olağanı ${yz(d.olagan)}${S(d.alt) && S(d.ust) ? ` (${yz(d.alt)}–${yz(d.ust)})` : ""}` : "");

  // --- 1–35. gün çizgisi ---
  // belgenin baktığı ana dönem; yalnız ilk 35 günün içine düşen bölümü işaretlenir
  const donemi = (j) => { const d = dizi(j.donem).find((x) => x && tarihMi(x.ilk) && tarihMi(x.son)); if (!d) return null; const a = fark(j.gun, d.ilk), b = fark(j.gun, d.son); return b >= 1 && a <= 35 && b >= a ? { a: Math.max(1, a), b: Math.min(35, b) } : null; };
  function gunler(j, b) { const L = Array.from({ length: 35 }, () => ({})); for (const z of dizi(j.zaman)) { const i = tarihMi(z && z.tarih) ? fark(j.gun, z.tarih) - 1 : -1; if (i >= 0 && i < 35) L[i] = nesne(nesne(z.bolge)[b]); } return L; }
  const bolgeler = (j) => BOLGE.filter(([b]) => gunler(j, b).some((d) => S(d.pay)));
  const acilisGun = (j, D) => { const p = donemi(j), ust = (d) => (S(d.pay) ? d.pay - (S(d.ust) ? d.ust : S(d.olagan) ? d.olagan : 0) : -9), en = (L) => L.reduce((a, i) => (ust(D[i]) > ust(D[a]) ? i : a), L[0]), I = D.map((_, i) => i).filter((i) => S(D[i].pay)); const ic = p ? I.filter((i) => i + 1 >= p.a && i + 1 <= p.b) : []; return en(ic.length ? ic : I) ?? 0; };
  const okuGun = (j, b, D, i) => { const g = kay(j.gun, i + 1), d = D[i]; return `<b>${haftali(g)}</b><span class="soft">${i + 1}. gün</span><p>${S(d.pay) ? `Bu güne en çok 2 gün uzakta başlayan soğuk sistemi gösteren üyeler <b class="num">${yz(d.pay)}</b>${olagani(d) ? `, ${olagani(d)}` : ""}${durumu(d) ? `; ${durumu(d)}` : ""}.` : `Bu güne ait veri yok.${D.slice(0, i).some((x) => S(x.pay)) && !D.slice(i).some((x) => S(x.pay)) ? " Bu günleri bütünüyle gören koşu henüz yok." : ""}`}</p>`; };
  // bölgenin adaylarının hedef günleri; çakışanlar alt şeride iner
  function serit(j, b) {
    const R = [], L = adaylar(j).filter((a) => a.bolge === b).map((a) => { const h = hedefi(a); return { x: Math.max(1, fark(j.gun, h.ilk)), y: Math.min(35, fark(j.gun, h.son)), d: duzeyi(a) }; }).filter((q) => q.y >= 1 && q.x <= 35 && q.y >= q.x).sort((p, q) => (p.d === "sessiz") - (q.d === "sessiz") || p.x - q.x).slice(0, 12);
    for (const q of L) { let s = 0; while ((R[s] ||= []).some((o) => q.x <= o.y && q.y >= o.x)) s++; if (s > 2) continue; R[s].push(q); q.s = s; }
    const C = L.filter((q) => q.s !== undefined), kat = Math.max(0, ...C.map((q) => q.s + 1)); return kat ? `<div class="e7h" style="height:${kat * 11}px" aria-hidden="true">${C.map((q) => `<i class="${q.d}" style="left:${(100 * (q.x - 1)) / 35}%;width:${(100 * (q.y - q.x + 1)) / 35}%;top:${q.s * 11}px"></i>`).join("")}</div>` : "";
  }
  function zamanHtml(j, b, sec) {
    const D = gunler(j, b), t = olcek(D), { X, Y, svg } = egri(D, t), I = D.map((_, i) => i).filter((i) => S(D[i].pay)), en = I.reduce((a, i) => (D[i].pay > D[a].pay ? i : a), I[0]), p = donemi(j), k = [0, 7, 14, 21, 28], ser = serit(j, b);
    return `${anahtar(D, `${ser ? '<span><i class="hd"></i>izlenen adayın günleri</span>' : ""}${I.length < 35 ? '<span><i class="yt"></i>veri yok</span>' : ""}`)}<div class="e7g" data-e7c="gun" tabindex="0" role="slider" aria-label="Gün seç" aria-valuemin="1" aria-valuemax="35" aria-valuenow="${sec + 1}" aria-valuetext="${haftali(kay(j.gun, sec + 1))}">${p ? `<div class="e7p" style="left:${(100 * (p.a - 1)) / 35}%;width:${(100 * (p.b - p.a + 1)) / 35}%"><span>${ara(kay(j.gun, p.a), kay(j.gun, p.b))}</span></div>` : ""}<div class="e7c">${eksen(t)}${kesitler(D, (d) => !S(d.pay)).map((s) => `<i class="yt" style="left:${(100 * s[0]) / 35}%;width:${(100 * s.length) / 35}%"></i>`).join("")}${svg}${en === undefined ? "" : `<i class="nk" style="left:${X(en)}%;top:${Y(D[en].pay)}%"></i><b class="e7e num" style="left:${Math.min(94, Math.max(5, X(en)))}%;top:${Y(D[en].pay)}%">${yz(D[en].pay)}</b>`}<u style="left:${X(sec)}%"></u></div>${ser}<div class="e7x">${k.map((i) => `<span style="left:${(100 * i) / 35}%">${kisa(kay(j.gun, i + 1))}</span>`).join("")}</div></div><div class="e35y num" aria-live="polite">${okuGun(j, b, D, sec)}</div>`;
  }
  const tablo = (bas, R, k = "") => `<div class="e35w"><table class="e35b num${k && ` ${k}`}"><thead><tr>${bas.map((x) => `<th>${x}</th>`).join("")}</tr></thead><tbody>${R.map((r) => `<tr>${r.map((x) => `<td>${x}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const zamanTablo = (j, b) => tablo(["Gün", "Üye payı", "Olağan", "Aralığı"], gunler(j, b).map((d, i) => [kisa(kay(j.gun, i + 1)), S(d.pay) ? yz(d.pay) : "yok", S(d.olagan) ? yz(d.olagan) : "yok", S(d.alt) && S(d.ust) ? `${yz(d.alt)}–${yz(d.ust)}` : "yok"]));

  // --- adayın koşudan koşuya değişimi ---
  // "sayılmadı": koşu günü görüyor ama o yakınlıkta olağan pay ölçülmemiş; payı ayrı işaretle durur, çizgiye ve adayın payına girmez. "yetişmiyor": koşunun günleri hedefe varmıyor; sıfır değildir. "yok": koşu varıyor, hiçbir üye göstermiyor; gerçek sıfırdır
  const gecmisi = (a) => dizi(a.gecmis).filter((x) => x && tarihMi(x.kosu)).sort((x, y) => (x.kosu < y.kosu ? -1 : 1)).map((x) => ({ ...x, yet: x.durum === "yetişmiyor", kis: x.durum === "yetişmiyor" && tarihMi(x.son) && tarihMi(nesne(a.hedef).ilk) && x.son >= a.hedef.ilk, syl: x.durum === "sayılmadı", pay: x.durum === "yetişmiyor" ? null : S(x.pay) ? x.pay : x.durum === "yok" ? 0 : S(x.uye) && x.toplam > 0 ? x.uye / x.toplam : null, ...(x.durum === "yetişmiyor" ? { olagan: null, alt: null, ust: null } : {}) }));
  // arada hiç kaydı olmayan gün de boş yer tutar; araları uzak koşularda her koşu bir sıradır
  function sutunlar(a) { const G = gecmisi(a); if (G.length < 2) return G; const n = fark(G[0].kosu, G.at(-1).kosu) + 1; return n > 14 ? G : Array.from({ length: n }, (_, i) => { const g = kay(G[0].kosu, i); return G.find((x) => x.kosu === g) || { kosu: g, bos: true, pay: null }; }); }
  const okuKosu = (d) => `<b>${uzun(d.kosu)} koşusu</b>${S(d.vade) ? `<span class="soft">hedefe ${sayi(d.vade)} gün</span>` : ""}<p>${d.bos ? "Bu günün koşusu arşivde yok." : d.kis ? `Koşu ${uzun(d.son)} gününde bitiyor; bu günlerin hepsini görmüyor, sayılmadı.` : d.yet ? "Koşu bu günlere yetişmiyor; değer yok." : S(d.pay) ? `${S(d.uye) && S(d.toplam) ? `<b>${sayi(d.uye)} / ${sayi(d.toplam)} üye</b>, ` : ""}${yz(d.pay)}${olagani(d) ? `; ${olagani(d)}` : ""}${durumu(d) ? `, ${durumu(d)}` : ""}.${d.syl ? " Bu kadar yakın günler için olağan pay ölçülmedi; bu koşu adayın payına katılmadı." : ""}${S(d.siddet) ? ` Şiddet ${si(d.siddet, 1)} °C.` : ""}${tarihMi(d.merkez) ? ` Hedefin ortası ${uzun(d.merkez)}.` : ""}` : "Bu koşunun değeri yazılmamış."}</p>`;
  function degisim(a) {
    const D = sutunlar(a), I = D.map((_, i) => i).filter((i) => S(D[i].pay)); if (!I.length) return "";
    if (D.length < 2) return par(`Bu aday ilk kez ${uzun(D[0].kosu)} koşusunda görüldü; değişimi sonraki koşularla izlenecek.`);
    const t = olcek(D), { X, Y, svg } = egri(D, t), ilk = I[0], son = I.at(-1), C = I.filter((i) => !D[i].syl), en = C.reduce((p, i) => (D[i].pay > D[p].pay ? i : p), C[0] ?? ilk), yaz = new Set([ilk, son, en]), her = Math.ceil(D.length / 5), ilkKosu = a.ilk_kosu || a.ilk_gorulme, bas = D.findIndex((d) => d.kosu === ilkKosu);
    const oz = `Koşudan koşuya üye payı: ${uzun(D[ilk].kosu)} ${yz(D[ilk].pay)}, ${uzun(D[son].kosu)} ${yz(D[son].pay)}`, yatay = D.map((d, i) => ((D.length - 1 - i) % her ? "" : `<span style="left:${X(i)}%">${kisa(d.kosu)}</span>`)).join("");
    return `<h4>İlk görülmesinden bugüne</h4>${anahtar(D, `${D.some((d) => d.yet) ? `<span><i class="yt"></i>koşu bu günler${D.some((d) => d.kis) ? (D.every((d) => !d.yet || d.kis) ? "in hepsini görmüyor" : "e yetişmiyor ya da hepsini görmüyor") : "e yetişmiyor"}</span>` : ""}${D.some((d) => d.bos) ? '<span><i class="bs"></i>arşivde koşu yok</span>' : ""}${D.some((d) => d.syl) ? '<span><i class="sy"></i>olağanı ölçülmedi, paya katılmadı</span>' : ""}`)}<div class="e7g ks" data-e7c="kosu" data-a="${esc(a.kimlik)}" tabindex="0" role="slider" aria-label="${esc(oz)}. Koşu seç" aria-valuemin="1" aria-valuemax="${D.length}" aria-valuenow="${son + 1}" aria-valuetext="${uzun(D[son].kosu)} koşusu"><div class="e7c">${eksen(t)}${D.map((d, i) => (d.yet || d.bos ? `<i class="${d.yet ? "yt" : "bs"}" style="left:${(100 * i) / D.length}%;width:${100 / D.length}%"></i>` : "")).join("")}${svg}${I.map((i) => `<i class="nk${D[i].syl ? " sy" : D[i].pay ? "" : " sf"}" style="left:${X(i)}%;top:${Y(D[i].pay)}%"></i>`).join("")}${[...yaz].map((i) => `<b class="e7e num" style="left:${Math.min(94, Math.max(6, X(i)))}%;top:${Y(D[i].pay)}%">${yz(D[i].pay)}</b>`).join("")}<u style="left:${X(son)}%"></u></div><div class="e7x or">${yatay}</div></div><div class="e35y num" aria-live="polite">${okuKosu(D[son])}</div>${bas > 0 ? `<p class="soft small">İlk görüldüğü koşu ${uzun(ilkKosu)}; daha eski koşular karşılaştırma içindir.</p>` : ""}${acilir("Tablo", tablo(["Koşu", "Üye", "Pay", "Olağan", "Şiddet"], D.filter((d) => !d.bos).map((d) => [kisa(d.kosu), d.kis ? "hepsini görmüyor" : d.yet ? "yetişmiyor" : S(d.uye) && S(d.toplam) ? `${sayi(d.uye)}/${sayi(d.toplam)}` : "yok", S(d.pay) ? yz(d.pay) : "yok", S(d.olagan) ? yz(d.olagan) : d.syl ? "ölçülmedi" : "yok", S(d.siddet) ? `${si(d.siddet, 1)} °C` : "yok"])), "", "e7ic")}`;
  }

  // --- adayın kartı ---
  const destek = (a) => { const d = nesne(a.destek), p = S(d.pay) ? d.pay : S(d.uye) && d.toplam > 0 ? d.uye / d.toplam : null; return { ...d, pay: p, soz: S(d.uye) && S(d.toplam) ? `${sayi(d.uye)} / ${sayi(d.toplam)} üye` : p === null ? "" : `üyelerin ${yz(p)}`, ol: S(d.olagan) ? `olağanı ${yz(d.olagan)}` : "" }; };
  const satir = (ad, ic) => (ic ? `<div><dt>${ad}</dt><dd>${ic}</dd></div>` : "");
  const sureSoz = (a) => { const s = nesne(a.sure), G = dizi(s.gun).filter(S), top = G.reduce((x, y) => x + y, 0); return `${S(s.ortanca) ? `<b>${sayi(s.ortanca, s.ortanca % 1 ? 1 : 0)} gün</b> (üyelerin ortası)` : ""}${top > 0 && G.length === 4 ? `<small>${G.map((n, i) => (n > 0 ? `${i === 3 ? "4 gün ve üstü" : `${i + 1} gün`}: ${top > 1.5 ? `${sayi(n)} üye` : yz(n / top)}` : "")).filter(Boolean).join(", ")}</small>` : ""}`; };
  const siddetSoz = (a) => { const q = nesne(a.siddet), [o, x, y] = dizi(q.t850n), [en, az] = S(x) && S(y) ? [Math.min(x, y), Math.max(x, y)] : []; return `${S(o) ? `<b>${si(o, 1)} °C</b>, 850 hPa'da normalden fark` : ""}${S(en) ? `<small>Üyelerin çoğu ${si(en, 1)} ile ${si(az, 1)} °C arasında</small>` : ""}${S(q.yuzdelik) ? `<small>${temiz(`Kış günlerinin en soğuk %${sayi(q.yuzdelik, q.yuzdelik < 1 ? 1 : 0)} dilimi`)}</small>` : ""}`; };
  // güzergâh: durum bilinen üç sözden biri değilse belirlenmemiş sayılır
  const YOLD = { "türetilmiş rüzgârla eğilim": "Türetilmiş rüzgârla eğilim", "gerçek rüzgârla": "Gerçek rüzgârla izlendi" };
  const cubuk = (R, k = "") => { const en = Math.max(0.1, ...R.flatMap((r) => [r.pay, r.olagan]).filter(S)), o = TAVAN.find((t) => t >= en) || 1; return `<ul class="e7b ${k}">${R.map((r) => `<li><span>${esc(r.ad)}</span><i style="--w:${(100 * Math.min(o, r.pay || 0)) / o}%">${S(r.olagan) ? `<u style="left:${(100 * Math.min(o, r.olagan)) / o}%"></u>` : ""}</i><b class="num">${S(r.pay) ? yz(r.pay) : "yok"}</b></li>`).join("")}</ul>`; };
  function guzergah(a) {
    const g = nesne(a.guzergah), ad = YOLD[g.durum], m = temiz(g.metin); if (!a.guzergah) return "";
    const R = ad ? BOLGE.filter(([b]) => S(nesne(g.pay)[b])).map(([b, x]) => ({ ad: x, pay: g.pay[b] })) : [];
    return acilir("Güzergâh", `${m ? par(m) : ad ? "" : par("Bu günlerde rüzgâr verisi soğuğun hangi yoldan geldiğini göstermeye yetmiyor.")}${R.length ? `${cubuk(R, g.durum === "gerçek rüzgârla" ? "" : "eg")}<p class="soft small">Bu gidişi gösteren üyelerden kaçının soğuğu o bölgeden geçiyor.${g.durum === "gerçek rüzgârla" ? "" : " Rüzgâr, basınç ve yükseklik alanından türetildi; kesin yol değildir."}</p>` : ""}`, ad || "Belirlenemedi", "e7ic");
  }
  const basariSoz = (g) => { const x = nesne(g); return temiz(x.metin) || (S(x.benzer_isaret) && S(x.tuttu) ? `${x.vade ? `${esc(x.vade)}. gün arasındaki ` : ""}benzer ${sayi(x.benzer_isaret)} geçmiş işaretin ${sayi(x.tuttu)} tanesi tuttu${S(x.sans) ? `; rastlantıyla yaklaşık ${sayi(x.sans)} beklenirdi` : ""}.` : ""); };
  const haritaVar = (h) => !!h && typeof h.urun === "string";
  const dugmeler = (a, harita) => { const h = a.harita, k = haritaVar(h) ? dizi(h.kosular).filter((x) => typeof x === "string") : []; return harita && haritaVar(h) ? `<div class="e7dg"><button data-e7="izle" data-a="${esc(a.kimlik)}">Haritada izle</button>${k.length ? `<button class="iki" data-e7="kosu" data-a="${esc(a.kimlik)}">Koşuları karşılaştır</button>` : ""}</div>` : ""; };
  function ayrinti(a, harita) {
    const d = destek(a), k = nesne(a.kuvvetli), o = nesne(a.oynaklik), h = hedefi(a), kay2 = kurumlar(a).length ? dizi(a.kaynak).map((x) => KAYNAK[x] || x).join(", ") : "", neden = temiz(a.kaynak_metin) ? esc(temiz(a.kaynak_metin)) : tekMi(a) ? `Yalnız ${esc(kay2 || "tek kaynak")}; başka kurumun tahmini bunu desteklemiyor ya da bu günlere yetişmiyor.` : esc(kay2);
    const son = kunye([temiz(o.metin) || (S(o.p) ? `Koşular arasındaki sıradan oynamadan ${o.anlamli ? "ayrılıyor" : "ayrılmıyor"} (p = ${sayi(o.p, 2)}).` : ""), a.haftada_kaybolur === true ? "Haftalık ortalamada görünmüyor; ancak günlük bakınca ortaya çıkıyor." : ""]);
    return `<dl class="e7o">${satir("Destek", d.soz ? `<b>${d.soz}</b>${S(d.pay) && S(d.uye) ? ` (${yz(d.pay)})` : ""}${d.ol ? `, ${d.ol}` : ""}${S(d.etkin) && S(d.toplam) && d.etkin < d.toplam ? `<small>Üyeler birbirine benzediği için yaklaşık ${sayi(d.etkin)} bağımsız üye değerinde</small>` : ""}` : "")}${satir("Kuvvetli", S(k.uye) ? `<b>${sayi(k.uye)} üyede</b>${d.toplam > 0 ? ` (${yz(k.uye / d.toplam)})` : ""}${S(k.olagan) ? `, olağanı ${yz(k.olagan)}` : ""}` : "")}${satir("İlk görülme", tarihMi(a.ilk_gorulme) ? `<b>${uzun(a.ilk_gorulme)}</b>${tarihMi(a.ilk_kosu) ? ` sabahı, ${uzun(a.ilk_kosu)} koşusunda` : " koşusu"}, hedefe ${sayi(fark(a.ilk_gorulme, h.merkez))} gün kala` : "")}${satir("Şiddet", siddetSoz(a))}${satir("Süre", sureSoz(a))}${satir("Kaynak", neden)}</dl>${dugmeler(a, harita)}${degisim(a)}${son.map((x) => par(x)).join("")}${guzergah(a)}${acilir("Gelişim ve bakılacaklar", `${temizL(a.metin).length ? `<h4>Atmosferde ne gelişiyor</h4>${liste(temizL(a.metin))}` : ""}${temizL(a.izle).length ? `<h4>Sonraki koşularda bakılacaklar</h4>${liste(temizL(a.izle))}` : ""}${basariSoz(a.gecmis_basari) ? `<h4>Geçmişte benzerleri</h4>${par(buyuk(basariSoz(a.gecmis_basari)))}` : ""}`, "", "e7ic")}`;
  }
  const baslik = (a) => { const h = hedefi(a); return { tarih: ara(h.ilk, h.son), ad: [yeri(a), turu(a)].filter(Boolean).join(", ") }; };
  const asar = (a) => nesne(a.oynaklik).anlamli === true && a.durum !== "yok";                  // koşular arası sıradan oynamayı aşıyor; güvenilir demek değildir
  const ozet = (a) => { const d = destek(a), o = nesne(a.oynaklik); return [[S(d.pay) && S(d.uye) ? `${yz(d.pay)} (${d.soz})` : d.soz, d.ol].filter(Boolean).join(", "), S(o.p) ? (asar(a) ? "sıradan oynamayı aşıyor" : "sıradan oynamadan ayrılmıyor") : ""].filter(Boolean).join("; "); };
  // önce sıradan oynamayı aşanlar, içlerinde Türkiye'nin en belirgini, sonra olağandan uzaklığı (p); sönmüş aday sona kalır. n verilirse aynı bölgenin örtüşen günlerinden yalnız biri alınır
  function onde(L, n) {
    const p = (a) => { const v = nesne(a.oynaklik).p; return S(v) ? v : 1; }, yok = (a) => a.durum === "yok", R = [...dizi(L)].sort((a, b) => asar(b) - asar(a) || yok(a) - yok(b) || p(a) - p(b)), t = R.findIndex((a) => a.bolge === "turkiye"); if (t > 0 && !yok(R[t]) && asar(R[t]) === asar(R[0])) R.unshift(...R.splice(t, 1));
    if (n === undefined) return R; const Q = []; for (const a of R) { const h = hedefi(a); if (Q.length < n && !Q.some((b) => b.bolge === a.bolge && hedefi(b).ilk <= h.son && hedefi(b).son >= h.ilk)) Q.push(a); } return Q;
  }
  const kart = (a, harita) => { const b = baslik(a), d = duzeyi(a); return `<article class="e35x e7kt">${rozet(d)}<strong>${b.tarih}</strong><p class="e7ad">${esc(b.ad)}</p>${ayrinti(a, harita)}</article>`; };
  const satirKart = (a, harita) => { const b = baslik(a), d = duzeyi(a); return `<details class="e7sk" data-k="${esc(a.kimlik)}"><summary>${isaret(d)}<span>${b.tarih}, ${esc(b.ad)}<small>${esc(ozet(a))}</small></span></summary><div class="e35d">${ayrinti(a, harita)}</div></details>`; };
  // açılışta en çok ENCOK aday görünür: ayrışanlar kartıyla, sıradan oynamayı aşan sessizler kapalı satırıyla. Öbürleri kapalı listededir
  const ENCOK = 3;
  function kartlar(j, harita) {
    const A = adaylar(j), on = A.filter((a) => duzeyi(a) !== "sessiz" && a.zayif !== true), sz = A.filter((a) => !on.includes(a)), L = (Q) => Q.map((a) => satirKart(a, harita)).join(""), kac = sz.filter(asar).length, one = onde(sz.filter(asar), Math.max(0, ENCOK - on.length)), kal = sz.filter((a) => !one.includes(a));
    const tarihli = (Q) => [...Q].sort((a, b) => (hedefi(a).merkez < hedefi(b).merkez ? -1 : 1)), ilk = kal.length > ENCOK + 1 ? onde(kal, ENCOK) : tarihli(kal), art = tarihli(kal.filter((a) => !ilk.includes(a))), olc = kal.length > 0 && kal.every((a) => S(nesne(a.oynaklik).p) && !asar(a));
    const soz = on.length ? "" : kac ? `<p>Sıradan oynamayı aşan ${kac} aday var. ${kac > 1 ? "Hiçbiri güvenilir" : "Güvenilir"} işaret sayılmıyor; yalnız izleniyor, tahmin değildir.${kac > one.length ? ` ${one.length} tanesi burada, öbürleri kapalı listede.` : ""}</p>` : A.length ? "<p>Bugün olağandan güvenilir biçimde ayrışan aday yok.</p>" : Array.isArray(j.aday) ? "<p>Bugün izlenen aday yok.</p>" : "";
    return `${soz}${on.slice(0, ENCOK).map((a) => kart(a, harita)).join("")}${on.length > ENCOK ? acilir(`Öbür ${on.length - ENCOK} ayrışan aday`, L(on.slice(ENCOK))) : ""}${L(one)}${kal.length ? acilir(`${one.length ? "Öbür sessiz izlenenler" : "Sessizce izlenenler"} <em class="num">${kal.length}</em>`, `<p class="soft small">${isaret("sessiz")} Az üyede, tek kaynakta ya da tek koşuda görülenler. Yalnız kaydı tutulur.${art.length ? " Önce olağandan en uzak olanlar." : ""}</p>${L(ilk)}${art.length ? `<h4>Öbür ${art.length} aday</h4>${liste(art.map((a) => { const d = destek(a); return `${baslik(a).tarih}, ${yeri(a)}${S(d.pay) ? `: ${yz(d.pay)}` : ""}${d.ol ? `, ${d.ol}` : ""}`; }))}` : ""}`, olc ? "Hiçbiri sıradan oynamadan ayrılmıyor; tahmin değildir" : "Yalnız kaydı tutulur, tahmin değildir") : ""}`;
  }

  // --- ana dönem, bölge bölge ---
  function donemler(j) {
    const D = dizi(j.donem).filter((d) => d && dizi(d.bolge).length); if (!D.length) return "";
    return [...D].reverse().map((d) => { const t = nesne(d.tablo), T = dizi(t.satir).length ? tablo(dizi(t.bas).map(esc), t.satir.map((r) => dizi(r).map(esc)), "e7dn") : ""; return acilir(`${esc(d.ad)} dönemi, bölge bölge`, `${temizL(d.metin).length ? liste(temizL(d.metin)) : ""}${T}${d.bolge.map((b) => acilir(esc(b.ad || bolgeAd(b.bolge)), liste(temizL(b.metin)), "", "e7ic")).join("")}`, "Kayan beş günlük pencereler, süre, haftada kaybolan"); }).join("");
  }

  // --- soğuğun beş yönü ---
  function yollar(j, harita) {
    const Y = nesne(j.yollar), P = Object.entries(Y).filter(([k, v]) => Array.isArray(v) && k !== "ayiran" && v.some((x) => x && typeof x === "object" && (x.bolge || x.ad))); if (!P.length) return "";
    const ic = P.map(([ad, L]) => { const R = L.filter((x) => x && (x.bolge || x.ad)).sort((a, b) => (b.pay ?? -1) - (a.pay ?? -1)), adi = (x) => x.ad || bolgeAd(x.bolge);
      return `<h4>${esc(ad)}</h4>${cubuk(R.map((x) => ({ ad: adi(x), pay: x.pay, olagan: x.olagan })))}<p class="soft small">Çubuk, dönemdeki en kuvvetli soğuğu o bölgeye giden üyelerin payı; dik çizgi olağan pay. Her üye bir kez sayıldı.</p>${R.map((x) => acilir(esc(adi(x)), `${liste(temizL(x.kosul)) || "<p>Bu yönü öbürlerinden ayıran ölçülebilir bir koşul bulunmadı.</p>"}${harita && typeof x.harita === "string" ? `<div class="e7dg"><button data-e7="yol" data-p="${esc(ad)}" data-b="${esc(x.bolge || "")}">Haritada izle</button></div>` : ""}`, [S(x.uye) ? `${sayi(x.uye)} üye` : "", S(x.pay) ? yz(x.pay) : "", S(x.olagan) ? `olağanı ${yz(x.olagan)}` : ""].filter(Boolean).join(", "), "e7ic")).join("")}`; }).join("");
    return acilir("Soğuk hangi yöne gidebilir", `${temiz(Y.metin) ? par(temiz(Y.metin)) : ""}${Y.kesin === true ? "" : '<p class="e7yd"><b>Güzergâh kesin değil</b></p>'}${ic}${temizL(Y.ayiran).length ? `<h4>Yönleri birbirinden ayıran</h4>${liste(temizL(Y.ayiran))}` : ""}`, `${P.map(([k]) => k).join(", ")}: ${P[0][1].length} yön`);
  }

  // --- geçmiş sınama ---
  const YON = [["yeni", "Erken işaret yöntemi"], ["m1", "Haftalık en iyi tahmin"], ["m2", "Haftası soğuk üye payı"], ["m3", "Güzergâh payı"], ["yalin", "Yalnız olay sayımı"]];
  const h2 = (v) => (S(v) ? sayi(v, v % 1 ? 1 : 0) : "yok");
  function sinama(j) {
    const s = j.sinama; if (!s || typeof s !== "object") return ""; const D = dizi(s.dilim).filter((x) => x && x.vade), gec = D.filter((x) => x.gecti === true), k = nesne(s.kaybolan), i = nesne(s.ilk_sinyal), g = nesne(s.guvenilir), kis = dizi(s.kis);
    const T = D.length ? `<div class="e35w"><table class="e35b num e7t"><thead><tr><th>Yöntem</th><th>Yaka-<br>lanan</th><th>Kaçan</th><th>Boşa<br>çıkan</th><th>Şansla<br>yakalanan</th></tr></thead>${D.map((x) => `<tbody><tr class="bs"><th colspan="5">${esc(x.vade)} gün önce: <span>${x.gecti === true ? "daha iyi" : "üstünlük kanıtlanmadı"}</span></th></tr>${YON.filter(([y]) => x[y]).map(([y, ad]) => `<tr${y === "yeni" ? ' class="yn"' : ""}><td>${ad}</td>${["yakalanan", "kacan", "bosa", "sans"].map((q) => `<td>${q === "sans" ? sayi(x[y][q], 1) : h2(x[y][q])}</td>`).join("")}</tr>`).join("")}${dizi(x.fark).length === 3 && x.fark.every(S) ? `<tr class="fk"><td colspan="5">Karşılaştırılan yöntemlerin en iyisinden fark: ${si(x.fark[0], x.fark[0] % 1 ? 1 : 0)} sistem (%90 aralık ${si(x.fark[1], x.fark[1] % 1 ? 1 : 0)} … ${si(x.fark[2], x.fark[2] % 1 ? 1 : 0)})</td></tr>` : ""}</tbody>`).join("")}</table></div><p class="soft small">Bütün yöntemler kış başına aynı sayıda işaret verecek biçimde ayarlandı. Şansla yakalanan: aynı takvim gününün başka yıllardaki koşularıyla beklenen sayı. Boşa çıkan: günü çevresinde gerçek sistem olmayan işaret.</p>` : "";
    const O = [satir("Daha erken yakalanan", S(s.daha_erken) ? `<b>${sayi(s.daha_erken)} sistem</b>${s.daha_erken_metin ? `<small>${esc(s.daha_erken_metin)}</small>` : ""}` : ""), satir("Haftalık ortalamada kaybolan", S(k.toplam) ? `<b>${sayi(k.toplam)} olay</b>${S(k.yeni) ? `; erken işaret yöntemi ${sayi(k.yeni)}` : ""}${S(k.eski) ? `, haftalık yöntem ${sayi(k.eski)} tanesini buldu` : S(k.yeni) ? " tanesini buldu" : ""}${S(k.sans) ? `<small>Şansla beklenen ${h2(k.sans)}</small>` : ""}${k.metin ? `<small>${esc(k.metin)}</small>` : ""}` : ""), satir("İlk sinyal", S(i.ortanca) ? `<b>${h2(i.ortanca)} gün önce</b> (sistemlerin ortası)${dizi(i.aralik).length === 2 ? `<small>${h2(i.aralik[0])}–${h2(i.aralik[1])} gün arasında</small>` : ""}${i.metin ? `<small>${esc(i.metin)}</small>` : ""}` : ""), satir("Güvenilir destek", S(g.ortanca) ? `<b>${h2(g.ortanca)} gün önce</b>${g.metin ? `<small>${esc(g.metin)}</small>` : ""}` : s.guvenilir ? esc(g.metin || "Hiçbir uzaklıkta oluşmadı.") : "")].join("");
    const W = dizi(s.kis_kis).filter((x) => x && x.kis !== undefined), hu = (v) => (v && typeof v === "object" ? `${h2(v.yakalanan)} / ${h2(v.bosa)}` : h2(v)), kk = W.length ? `${tablo(["Kış", "Sistem", "Erken işaret", "Haftalık"], W.map((x) => [`${esc(S(x.kis) ? `${x.kis - 1}/${String(x.kis).slice(2)}` : x.kis)}${x.vade ? ` · ${esc(x.vade)}` : ""}`, h2(x.sistem), hu(x.yeni), hu(x.eski)]))}<p class="soft small">Yakalanan / boşa çıkan. Bütün kışlar burada; seçme yapılmadı.</p>` : "";
    // sonuç açıkta en çok altı cümleyle yazılır, kalanı kapalı bölümde
    const M = kunye(s.metin), ilk = []; let n = 0; for (const x of M) { n += (x.match(/[.!?](?=\s+[A-ZÇĞİÖŞÜ0-9]|$)/g) || []).length; if (ilk.length && n > 6) break; ilk.push(x); }
    return acilir("Geçmişte işe yaradı mı", `${ilk.map((x) => par(x)).join("")}${acilir("Sınamanın ayrıntısı", M.slice(ilk.length).map((x) => par(x)).join(""), "", "e7ic")}${kis.length === 2 ? `<p class="soft small">Ayarlar önceki kışlarda seçildi ve donduruldu. Sayılar ${kis[0]}–${kis[1]} kışlarındaki${S(s.sistem) ? ` ${sayi(s.sistem)}` : ""} gerçek soğuk sistemdendir; birbirine yakın soğuklar tek sayıldı.</p>` : ""}${O ? `<dl class="e7o">${O}</dl>` : ""}${T}${acilir("Kış kış sonuçlar", kk, "", "e7ic")}${acilir("Sınamanın sınırları", liste(s.sinir), "", "e7ic")}`, D.length ? (gec.length ? `${gec.map((x) => x.vade).join(", ")} gün önce daha iyi` : "Temel tahmine üstünlüğü kanıtlanmadı") : "");
  }
  // --- motor ---
  const PEN = (k) => { const m = /^s(\d+)$/.exec(k); return m ? `${m[1]}–${+m[1] + 6}. gün` : { g1: "1–10. gün", g2: "11–15. gün", h3: "16–21. gün", h4: "22–28. gün", h5: "29–35. gün" }[k] || k; };
  function motor(j) {
    const m = nesne(j.motor), E = Object.entries(nesne(m.etkin)).filter(([k, v], i, L) => S(v) && L.findIndex(([q]) => PEN(q) === PEN(k)) === i), X = dizi(m.eksik).map((x) => (typeof x === "string" ? x : [nesne(x).ad, nesne(x).neden].filter(Boolean).join(": "))).filter(Boolean), alt = [kunye(m.uye).length && "üyeler", kunye(m.nao).length && "NAO", kunye(m.deniz).length && "deniz sıcaklığı"].filter(Boolean);
    return acilir("Bu tahminler ne kadar güvenilir", `${kunye(m.uye).length ? `<h4>Üyeler nereden geliyor</h4>${liste(m.uye)}` : ""}${E.length ? `<h4>Türkiye'ye soğuk ulaşan üye payı kaç bağımsız üyeninki kadar oynar</h4>${tablo(["Dönem", "Bağımsız üye"], E.map(([k, v]) => [esc(PEN(k)), sayi(v)]))}` : ""}${kunye(m.nao).length ? `<h4>NAO</h4>${liste(m.nao)}` : ""}${kunye(m.deniz).length ? `<h4>Deniz sıcaklığı</h4>${liste(m.deniz)}` : ""}${X.length ? `<h4>Bu sabah hesaplanamayanlar</h4>${liste(X)}` : ""}`, buyuk(alt.length > 1 ? `${alt.slice(0, -1).join(", ")} ve ${alt.at(-1)}` : alt[0] || ""));
  }
  // --- kaydın durumu ve ana dönemin önüne geçmiş adaylar ---
  const yakin = (j) => { const L = dizi(j.yakin).map((x) => { const y = nesne(x), h = nesne(y.hedef), g = tarihMi(h.ilk) && tarihMi(h.son) ? ara(h.ilk, h.son) : tarihMi(y.hedef) ? uzun(y.hedef) : tarihMi(h.merkez) ? uzun(h.merkez) : ""; return { ad: [y.bolge_ad || (y.bolge && bolgeAd(y.bolge)), g].filter(Boolean).join(", "), m: temiz(y.metin) }; }).filter((x) => x.ad || x.m); return L.length ? acilir(`Günü yaklaşanlar <em class="num">${L.length}</em>`, `<ul class="e35l">${L.map((x) => `<li>${x.ad ? `<b>${esc(x.ad)}</b>${x.m ? ": " : ""}` : ""}${esc(x.m)}</li>`).join("")}</ul>`, "Daha önce görülen, artık yakın günlere düşen işaretler") : ""; };
  const kayit = (j) => { const L = temizL(nesne(j.kayit).metin); return L.length ? `<p class="soft small e7ky">${esc(L.join(" "))}</p>` : ""; };

  // --- bütün bölüm ---
  const ilkCumle = (h) => { const m = /^(.+?[.!?])(?=\s+[A-ZÇĞİÖŞÜ0-9])\s+([\s\S]+)$/.exec(String(h || "").trim()); return m ? [m[1], m[2]] : [String(h || "").trim(), ""]; };
  // uzun hükmün gövdesi: bakılamayan günler ile yöntemin sonucu açıkta kalır, dökümü kapalıdır; aday aday sayılan cümle maddelere bölünür
  function govde(m) {
    const C = m.match(/.+?[.!?](?=\s+[A-ZÇĞİÖŞÜ0-9])|.+$/gs)?.map((c) => c.trim()).filter(Boolean) || []; if (m.length < 260 || C.length < 3) return par(m);
    const ac = C.filter((c, i) => i === C.length - 1 || /koşu(?: henüz)? yok|bu sınırı aştı, çoğu tutmadı/.test(c)), dok = C.filter((c) => !ac.includes(c)).flatMap((c) => { const q = c.split("; "); return q.length > 3 ? q.map((x) => x.replace(/\.$/, "")) : [c]; });
    return `${par(ac.join(" "))}${dok.length ? acilir("Ayrıntısı", liste(dok), "", "e7ic") : ""}`;
  }
  const ilkDurum = (j) => { const B = bolgeler(j), b = (B[0] || ["turkiye"])[0]; return { bolge: b, sec: acilisGun(j, gunler(j, b)) }; };
  function html(j, T, opts) {
    if (!gecerli(j)) return ""; const [bas, dev] = ilkCumle(j.hukum), B = bolgeler(j), s = T || ilkDurum(j), h = !!(opts && typeof opts.harita === "function");
    return `${opts && opts.basliksiz ? "" : '<h2 id="e7bas">Erken sistem takibi</h2>'}<p class="soft small">Haftalık ortalamada kaybolabilecek kısa ve kuvvetli soğuklar, üye üye. Buradaki soğuk, o bölgenin kış günlerinin en soğuk onda birine girmektir. Ana tahmini değiştirmez.</p>${bas ? `<p class="e7hk">${esc(bas)}</p>` : ""}${dev ? govde(dev) : ""}
${B.length ? `<h3 class="e7zb">Önümüzdeki 35 gün</h3>${B.length > 1 ? `<div class="e7r" role="group" aria-label="Bölge">${B.map(([b, ad]) => `<button data-e7b="${b}" aria-pressed="${b === s.bolge}">${ad}</button>`).join("")}</div>` : ""}<div class="e7z">${zamanHtml(j, s.bolge, s.sec)}</div>${acilir("Tablo", `<div class="e7zt">${zamanTablo(j, s.bolge)}</div>`, "", "e7ic")}` : ""}
${Array.isArray(j.aday) ? `<h3>İzlenen adaylar</h3>${kayit(j)}${kartlar(j, h)}` : kayit(j)}<div class="e7al">${yakin(j)}${donemler(j)}${yollar(j, h)}${sinama(j)}${motor(j)}</div>`;
  }
  // el: boş bölüm. opts.harita verilirse harita düğmeleri çizilir; opts.bag: satır sonu düzeltmesi. Dönen değer seçimdir ({bolge, sec})
  function bagla(el, j, opts = {}) {
    if (!el || !gecerli(j)) return null; const bag = opts.bag || ((x) => x), T = ilkDurum(j); el.innerHTML = bag(html(j, T, opts)); el.hidden = false;
    const A = adaylar(j), aday = (k) => A.find((a) => String(a.kimlik) === k);
    function sec(g, i) {
      const kosu = g.dataset.e7c === "kosu", D = kosu ? sutunlar(aday(g.dataset.a)) : gunler(j, T.bolge), n = D.length; i = Math.max(0, Math.min(n - 1, i)); if (!kosu) T.sec = i;
      g.querySelector(".e7c>u").style.left = `${(100 * (i + 0.5)) / n}%`; g.setAttribute("aria-valuenow", i + 1); g.setAttribute("aria-valuetext", kosu ? `${uzun(D[i].kosu)} koşusu` : haftali(kay(j.gun, i + 1)));
      g.nextElementSibling.innerHTML = bag(kosu ? okuKosu(D[i]) : okuGun(j, T.bolge, D, i));
    }
    // parmak: dokunup bırakınca ya da yana sürükleyince seçer, sayfayı kaydırmak seçimi değiştirmez
    let bas = null; const yer = (g, e) => { const r = g.querySelector(".e7c").getBoundingClientRect(); return Math.floor((+g.getAttribute("aria-valuemax") * (e.clientX - r.left)) / r.width); }, bul = (e) => e.target.closest && e.target.closest(".e7g");
    el.onpointerdown = (e) => { const g = bul(e); if (!g) return; bas = { g, x: e.clientX, y: e.clientY, sur: e.pointerType === "mouse" }; if (bas.sur) sec(g, yer(g, e)); };
    el.onpointermove = (e) => { const g = bas ? bas.g : bul(e); if (!g) return; if (bas && !bas.sur && Math.abs(e.clientX - bas.x) > 10 && Math.abs(e.clientX - bas.x) > 1.5 * Math.abs(e.clientY - bas.y)) bas.sur = true; if (bas ? bas.sur : e.pointerType === "mouse") sec(g, yer(g, e)); };
    el.onpointerup = (e) => { if (bas && !bas.sur && Math.hypot(e.clientX - bas.x, e.clientY - bas.y) <= 10) sec(bas.g, yer(bas.g, e)); bas = null; }; el.onpointercancel = () => { bas = null; };
    el.onkeydown = (e) => { const g = bul(e), n = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 7, PageDown: -7 }[e.key]; if (!g || !(n || e.key === "Home" || e.key === "End")) return; e.preventDefault(); sec(g, e.key === "Home" ? 0 : e.key === "End" ? 999 : +g.getAttribute("aria-valuenow") - 1 + n); };
    // haritadan dönülünce sayfa bölümün başında değil, bırakılan düğmede açılır
    let don = null, gizli = false; if (el.e7ro) el.e7ro.disconnect(); if (typeof ResizeObserver !== "undefined") { el.e7ro = new ResizeObserver(() => { if (!el.offsetHeight) { gizli = true; return; } if (gizli && don && don.isConnected) { don.scrollIntoView({ block: "center", behavior: "instant" }); don = null; } gizli = false; }); el.e7ro.observe(el); }
    el.onclick = (e) => {
      const b = e.target.closest && e.target.closest("button"); if (!b) return; const v = b.dataset;
      if (v.e7b) { T.bolge = v.e7b; for (const x of el.querySelectorAll("[data-e7b]")) x.setAttribute("aria-pressed", x === b); el.querySelector(".e7z").innerHTML = bag(zamanHtml(j, T.bolge, T.sec)); el.querySelector(".e7zt").innerHTML = bag(zamanTablo(j, T.bolge)); return; }
      if (v.e7 && opts.harita) { e.stopPropagation(); don = b; gizli = false; opts.harita(v.e7 === "yol" ? { tur: "ye", donem: v.p, bolge: v.b } : { tur: "ye", kimlik: v.a, kosu: v.e7 === "kosu" }); }
    };
    return T;
  }
  return { gecerli, html, bagla, duzeyi, onde, temiz, gunler, sutunlar, donemi };
})();
if (typeof module !== "undefined") module.exports = ERKEN7K;
