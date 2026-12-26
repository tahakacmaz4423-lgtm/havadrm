{
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const TZ = "Europe/Istanbul";
const fmt = (o) => new Intl.DateTimeFormat("tr-TR", { timeZone: TZ, ...o });
const fClock = fmt({ hour: "2-digit", minute: "2-digit" }), fDay = fmt({ weekday: "long", day: "numeric", month: "long" });
const saat = (d) => fClock.format(d), gunAdi = (d) => fDay.format(d);
const tarih = (iso, o = { day: "numeric", month: "long" }) => new Intl.DateTimeFormat("tr-TR", { timeZone: "UTC", ...o }).format(new Date(iso + "T12:00:00Z"));
const pct = (x) => (x > 0 && x < 0.005 ? "<%1" : "%" + Math.round(100 * x));
const num = (x, n = 1) => x.toFixed(n).replace(".", ",").replace("-", "−");
const COL = ["#6fb9ee", "#2f8be0", "#1f5bd0", "#17a05a", "#f0c000", "#f28500", "#e0342b", "#a81f94"], ESIK = [0.1, 0.3, 0.8, 2, 4, 8, 16, 32];
const LABEL = ["0,1", "0,3", "0,8", "2", "4", "8", "16", "32"];
const renk = (r) => COL[ESIK.filter((e) => r >= e).length - 1];
const virgul = (t) => esc(t).replace(/(\d)\.(\d+)(?=\s?(?:°C|×|m\/s))/g, "$1,$2").replace(/\b(\d+)\.(\d)\b/g, "$1,$2").replace(/-(?=\d+(?:,\d+)?\s?°C)/g, "−");
// --- terim sözlüğü: metindeki ilk geçişe dokununca açıklama açılır -------------------
const SOZ = {
  h850: ["850 hPa", "Yaklaşık 1500 metre seviyesindeki sıcaklık. Kar için yağış anındaki sıcaklık ve yere yakın nem de önemlidir."],
  h500: ["500 hPa", "Yaklaşık 5,5 kilometre yükseklik. Hava sistemlerini taşıyan büyük akım burada izlenir."],
  h10: ["10 hPa", "Yaklaşık 30 kilometre yükseklik, stratosfer. Kutup rüzgarının gücü burada ölçülür."],
  oluk: ["Oluk", "Yüksekte güneye sarkan soğuk hava dalgası. İstanbul’a yağış getirip getirmeyeceği ayrıca incelenir."],
  blok: ["Blok", "Haftalarca yerinden kıpırdamayan yüksek basınç. Batıdan gelen ılık havayı durdurur, kenarından soğuk havayı güneye indirir."],
  mjo: ["MJO", "Hint Okyanusu'ndan Pasifik'e 30–60 günde ilerleyen dev fırtına alanı. Bulunduğu yere 1–8 arası faz denir; etkisi bize haftalar sonra ulaşır."],
  ao: ["AO", "Arktik Salınım. Artı ise soğuk kutupta kalır, eksi ise güneye sarkar. Eksi olması tek başına Türkiye'ye kar getirmez."],
  nao: ["NAO", "Kuzey Atlantik Salınımı: İzlanda ile Azor Adaları arasındaki basınç farkı. Avrupa'ya ılık mı soğuk mu hava geleceğini etkiler."],
  vorteks: ["Kutup vorteksi", "Kışın kutbun üzerinde dönen çok soğuk rüzgar halkası. Zayıflayınca soğuk güneye kaçabilir; geçmişte bu soğuk önce Batı Avrupa'ya indi."],
  ssw: ["SSW (ani stratosferik ısınma)", "Yaklaşık 30 kilometre yükseklikte kutbun birkaç günde hızla ısınması. Kutup vorteksinin batı rüzgarı ters döner. Havayı haftalarca etkileyebilir, ama soğuğun nereye ineceğini tek başına söylemez."],
  uye: ["Model üyesi", "Tahmin tek seferde değil, küçük farklarla onlarca kez çalıştırılır. Her çalıştırma bir üyedir. Üyelerin %30'u kar veriyorsa ham olasılık %30'dur."],
  gefs: ["GEFS", "Amerikan hava tahmin modeli. Burada 35 güne kadar 31 üyesiyle kullanılıyor."],
  ecmwf: ["ECMWF", "Avrupa hava tahmin modeli. İlk 15 günde günlük, 46 güne kadar haftalık tahmini kullanılıyor."],
  gfs: ["GFS", "Amerikan hava tahmin modeli. 31 üyesi 35 güne kadar gidiyor; uzak günlerin tek kaynağı bu."],
  aifs: ["AIFS", "Avrupa merkezinin yapay zekâ modeli. 51 üye, 15 gün. Kar yüzdesinde 3. günden sonra Avrupa'nın payını ECMWF ile yarı yarıya paylaşıyor. Geçen kış 5–7 gün sonrasının yağışını ECMWF'den iyi bildi."],
  gem: ["GEM", "Kanada hava tahmin modeli. 21 üye, 16 gün. Kar yüzdesine 4. günden 15. güne kadar dörtte bir ağırlıkla giriyor."],
  dbz: ["dBZ", "Radarın yağıştan aldığı yankının gücü. 20 civarı hafif, 40 ve üstü kuvvetli yağıştır."],
};
const SOZ_RE = [["ssw", /SSW/], ["h850", /850 hPa/], ["h500", /500 hPa/], ["h10", /(?<!\d)10 hPa/], ["oluk", /(?<!\p{L})olu[kğ]\p{L}*/u], ["blok", /(?<!\p{L})[Bb]lo[kğ]\p{L}*/u], ["mjo", /MJO/], ["nao", /NAO/], ["ao", /(?<!\p{L})AO/u], ["vorteks", /(?<!\p{L})[Vv]orteks\p{L}*/u], ["uye", /(?<!\p{L})(?:model )?üye\p{L}*/u], ["gefs", /GEFS/], ["aifs", /AIFS/], ["ecmwf", /ECMWF/], ["gfs", /GFS/], ["gem", /GEM/], ["dbz", /dBZ/]];
// Girdi kaçışlanmış metindir; yer tutucu kullanılır ki bir terim başka terimin düğmesine denk gelmesin
function terim(h) {
  const b = [];
  for (const [k, re] of SOZ_RE) h = h.replace(re, (m) => { b.push(`<button type="button" class="trm" data-z="${k}">${m}</button>`); return `\u0001${b.length - 1}\u0002`; });
  return h.replace(/\((\u0001\d+\u0002)/g, '<span class="tek">($1</span>').replace(/\u0001(\d+)\u0002/g, (_, n) => b[+n]);
}
const metin = (t) => terim(virgul(t));
document.addEventListener("click", (e) => {
  const z = e.target.closest && e.target.closest(".trm"); if (!z) return;
  [$("sozad").textContent, $("sozmetin").textContent] = SOZ[z.dataset.z]; $("sozluk").showModal();
});
$("sozluk").onclick = (e) => { if (e.target === $("sozluk") || e.target.id === "sozkapat") $("sozluk").close(); };

// Uygulamadaki güncelleme görevlerinin kimlikleri meta/ayar belgesinden okunur
let SDB = null;
const D = { info: null, past: null, sim: null, ust: null, hourly: null, snow: null, gozlem: null, anomali: null, diyagram: null, florya: null, kh: null, kg: [], hist: [], rk: [], ayar: null, sessiz: [], mr: null, mk: null };
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* yok say */ } } };
let ilce = store.get("ilce") || "florya", frames = [], fi = 0, timer = null, secili = null, hata = "";
const acilis = Date.now();
// Sürmekte olan güncellemeler; uygulama kapatılıp açılsa da hatırlanır
const SURE = { radar: 8, kar: 20 }, is = { radar: 0, kar: 0 }, sonuc = { radar: "", kar: "" };
for (const p in is) { const t = +store.get("is-" + p) || 0; if (Date.now() - t < SURE[p] * 60000) is[p] = t; }
const parca = (t) => (t === "kar" || t === "takip" ? "kar" : "radar");
const isle = (p, t) => { is[p] = t; store.set("is-" + p, t); };

// --- sekmeler ---------------------------------------------------------------
const TABS = ["simdi", "radar", "kar", "takip"];
const tab = () => (TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "simdi");
function goster() {
  const t = tab();
  for (const k of TABS) $("s-" + k).hidden = k !== t;
  for (const a of document.querySelectorAll("nav a")) a.hash.slice(1) === t ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  if (t !== "radar") dur();
  $("ust").dataset.t = t;
  for (const e of document.querySelectorAll("[data-u]")) e.hidden = e.dataset.u !== t;
  $("ad").hidden = parca(t) === "radar"; $("ad").textContent = t === "kar" ? "Kar görünümü" : "Nereyi izlemeli?";
  durum();
  scrollTo(0, 0);
}
addEventListener("hashchange", goster);

// --- veri yaşı ve uyarılar ----------------------------------------------------
const yas = (iso) => (Date.now() - new Date(iso)) / 60000;
const yasTxt = (m) => (m < 1.5 ? "az önce" : m < 90 ? Math.round(m) + " dk önce" : m < 2880 ? Math.round(m / 60) + " saat önce" : Math.round(m / 1440) + " gün önce");
// Son rapor denemesi sonuçsuz kaldıysa nedeni; uygulama kapatılıp açılsa da görünsün diye veriden çıkarılır
function basarisiz() {
  const m = D.mk; if (!m || !D.snow) return "";
  const son0 = +new Date(m.generated), eski = m.rapor !== undefined ? m.rapor !== D.snow.generated && son0 > +new Date(D.snow.generated) : son0 - new Date(D.snow.generated) >= 1800e3;      // rapor: o çalıştırmanın ürettiği raporun saati
  if (!eski) return "";
  const son = new Date(m.generated), e = m.errors || [];
  const bas = `${gunKisa(son) === gunKisa(new Date()) ? "" : gunKisa(son) + " "}${saat(son)} denemesinde yeni rapor çıkmadı`;
  if (!e.some((x) => /Daily API/.test(x))) return `${bas}: bazı kaynaklar yanıt vermedi. Önceki rapor duruyor, tekrar deneyebilirsin.`;
  const acil = new Date(son); acil.setUTCHours(24, 0, 0, 0);  // kaynağın günlük sınırı 00:00 UTC'de sıfırlanır
  return `${bas}: ücretsiz veri kaynağının günlük sınırı dolmuştu. Önceki rapor duruyor. ${Date.now() < acil ? `Saat ${saat(acil)}'ten sonra tekrar dene.` : "Sınır açıldı, şimdi tekrar deneyebilirsin."}`;
}
// Radar düğmesi için aynısı: son çalıştırma bu sekmenin verisini yenileyemediyse
function radarHata(t) {
  const m = D.mr, d = t === "radar" ? D.info : D.hourly, y = m && (t === "radar" ? m.radar : m.saatlik);
  if (!d || !m || y === undefined || y === d.generated || new Date(m.generated) <= new Date(d.generated)) return "";
  return `${saat(new Date(m.generated))} denemesinde ${t === "radar" ? "radar görüntüsü" : "saatlik tahmin"} alınamadı; ${saat(new Date(t === "radar" ? d.radar_time : d.generated))} verisi gösteriliyor.`;
}
function durum() {
  const t = tab(), kar = t === "kar" || t === "takip";
  const doc = kar ? D.snow : t === "radar" ? D.info : D.hourly;
  const ref = doc && (t === "radar" ? kareT || doc.radar_time : doc.generated);
  const p = parca(t), dk = Math.floor((Date.now() - is[p]) / 60000);
  if (is[p] && dk >= SURE[p]) { isle(p, 0); sonuc[p] = "Yeni veri gelmedi. Biraz sonra tekrar dene."; }
  const s = !!is[p], sur = dk < 1 ? "az önce başladı" : dk + " dakikadır sürüyor";
  $("yenile").classList.toggle("don", s); $("yenile").disabled = s;
  $("durum").textContent = hata || (!ref ? (Date.now() - acilis < 10000 ? "Veriler yükleniyor…" : "Henüz veri yok") : (t === "radar" ? "Radar görüntüsü " : t === "simdi" ? "Güncelleme " : "Rapor ") + saat(new Date(ref)) + ", " + yasTxt(yas(ref)));
  // Kar raporunu elle alma düğmesi
  const olmadi = basarisiz(); $("raporalt").classList.toggle("dikkat", !is.kar && !sonuc.kar && !!olmadi);
  $("rapor").disabled = !!is.kar; $("rapor").textContent = is.kar ? "Rapor hazırlanıyor" : "Yeni kar raporu al";
  $("raporalt").textContent = is.kar ? `Yaklaşık 2–15 dakika; ${sur}. Uygulamayı kapatabilirsin, rapor yine gelir.` : sonuc.kar || olmadi || "Her sabah 08:41'de kendiliğinden gelir; istediğin an buradan da alabilirsin. Saatlik tahmin ve radar da birlikte yenilenir.";
  let w = "";
  if (s && p === "radar") w = `Yeni veri hazırlanıyor, 1–5 dakika; ${sur}.`;
  else if (s && t === "takip") w = `Yeni rapor hazırlanıyor; ${sur}.`;
  else if (sonuc[p] && t !== "kar") w = sonuc[p];
  else if (t === "radar" && kareNot) w = kareNot;
  else if (p === "radar" && radarHata(t)) w = radarHata(t);
  else if (ref && p === "radar" && yas(ref) > 75) w = (t === "radar" ? "Radar görüntüsü " : "Tahmin ") + yasTxt(yas(ref)) + " alındı";
  else if (ref && kar && yas(ref) > 26 * 60) w = `Kar raporu ${yasTxt(yas(ref))} alındı`;
  $("uyari").hidden = !w; $("uyari").innerHTML = w ? `<span>${esc(w)}</span>${s ? "" : '<button type="button">Güncelle</button>'}` : "";
  const ub = $("uyari").querySelector("button"); if (ub) ub.onclick = guncelle;
  for (const [k, v] of [["simdi", D.hourly], ["radar", D.info], ["kar", D.snow], ["takip", D.snow]]) $("s-" + k).toggleAttribute("data-bos", !v);
  $("tharita").hidden = !D.snow; $("stamp").hidden = !frames.length; $("ilce").hidden = !D.hourly || p !== "radar";
  const eksik = (m) => { const a = m && m.errors ? [...new Set(m.errors.filter((e) => !/önceki veri kullanıldı/.test(e)).map((e) => e.split(":")[0]))] : []; return !a.length ? "" : a.length > 3 ? `Bu güncellemede ${a.length} kaynaktan veri alınamadı; eldekilerle hazırlandı.` : "Bu güncellemede alınamayan kaynak: " + a.join(", ") + "."; }, bayatlar = (m) => { const a = ((m && m.errors) || []).filter((e) => /önceki veri kullanıldı/.test(e)); return a.length ? ` ${a.length} kaynağa ulaşılamadı, birkaç saat önceki verisi kullanıldı.` : ""; };
  $("not2").textContent = eksik(D.mr) + bayatlar(D.mr); $("not3").textContent = $("not4").textContent = eksik(D.mk) + bayatlar(D.mk);
  if (olmadi && D.snow) $("not3").textContent = $("not4").textContent = "Son denemede yeni rapor çıkmadı; ekrandaki, bir önceki rapordur.";
  $("not1").textContent = (D.hourly ? `${D.hourly.yaklasan ? "Kendi modelim; ham atmosfer verisi" : "Kaynak"}: ${(D.hourly.sources || []).join(", ") || "yalnız radar"}${D.hourly.radar_time ? "; ilk 3 saatte MGM radarı" : ""}. ` : "") + eksik(D.mr) + bayatlar(D.mr);
}
setInterval(durum, 30000);

// --- şimdi ---------------------------------------------------------------------
const derece = (t) => `${Math.round(t) || 0}°`.replace("-", "−");
const TUR = { "yağmur": "Yağmur", "sulu kar": "Sulu kar", kar: "Kar" };
const isoGun = (d) => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Istanbul" }).format(d), gd = (x) => new Date(`${x}T12:00:00+03:00`);
const gecemi = (d) => SAHNE.gunes(d) < -2;
const gunKisa = (d) => fmt({ weekday: "long" }).format(d), ayniGun = (a, b) => isoGun(a) === isoGun(b);
const olcTaze = () => (D.florya && yas(D.florya.t) < 90 ? D.florya : null);
const YONLER = ["K", "KKD", "KD", "DKD", "D", "DGD", "GD", "GGD", "G", "GGB", "GB", "BGB", "B", "BKB", "KB", "KKB"];
function olcum() {
  const o = D.florya; if (!o) { $("olcum").innerHTML = ""; return; }
  const d = new Date(o.t), mgm = o.kaynak === "MGM Florya", k = o.sf || (/az bulutlu|parçalı/i.test(o.hadise || "") ? "parcali" : /açık|güneş/i.test(o.hadise || "") ? "acik" : "kapali");
  const L = [["Nem", o.nem == null ? "" : pct(o.nem / 100)], ["Rüzgar", o.ruzgar == null ? "" : `${o.yon == null || o.ruzgar < 1 ? "" : YON[YONLER[Math.round(o.yon / 22.5) % 16]] + " "}${Math.round(o.ruzgar)} km/sa`], ["Hissedilen", Math.abs(o.hissedilen - o.sicaklik) < 0.5 ? "" : `${num(o.hissedilen)}°`.replace("-", "−")], ["Yağış, 03:00'ten beri", o.yagis == null ? "" : `${num(o.yagis)} mm`], ["Basınç", o.basinc == null ? "" : `${Math.round(o.basinc)} hPa`]].filter((x) => x[1]);
  $("olcum").innerHTML = `<div class="olc"><h2>${mgm ? "Florya'da" : "Florya yakınında"} ${yas(o.t) < 90 ? "şu an" : "son ölçüm"}</h2><div class="bas"><b>${num(o.sicaklik)}°</b>${HAVA.svg(k, 40, gecemi(d), false)}<span>${esc(o.hadise || "")}<small class="soft">${saat(d)} ölçümü, ${yasTxt(yas(o.t))}</small></span></div><dl>${L.map(([a, b]) => `<div><dt class="soft">${a}</dt><dd>${esc(b)}</dd></div>`).join("")}</dl><p class="soft small" style="margin-top:12px">${mgm ? "MGM'nin Florya istasyonu. En yeni ölçüm için Güncelle'ye bas." : "MGM Florya istasyonuna ulaşılamadı; 3 km doğudaki Atatürk Havalimanı'nın ölçümü."}</p></div>`.replace(/(<b>)-/, "$1−");
}
setInterval(olcum, 30000);
// üst bölümde tek satır: kar var mı, ne zaman, ne kadar
function karSatiri(x) {
  const R = D.snow && D.snow.karar, S = x.rows.filter((r) => +new Date(r.t) + 3600e3 > Date.now()), K = S.filter((r) => /^[ks]/.test(r.sf || "")), cm = K.reduce((t, r) => t + r.snow, 0);
  let t = "";
  if (K.length) { const a = new Date(K[0].t); t = `Kar: ${ayniGun(a, new Date()) ? "bugün" : gunKisa(a)} ${saat(a)}, ${cm < 0.5 ? "tutacak miktar yok" : `yerde yaklaşık ${Math.round(cm) || 1} cm`}`; }
  else if (R && yas(D.snow.generated) < 48 * 60) t = R.baslik;
  $("karek").textContent = t; $("karek").hidden = !t;
}
function simdi() {
  olcum();
  const h = D.hourly;
  if (!h) { $("ne").textContent = "Saatlik tahmin bekleniyor"; SAHNE.ciz($("cizim"), $("ust"), "yok", new Date()); return; }
  const keys = Object.keys(h.districts);
  if (!keys.includes(ilce)) ilce = keys[0];
  const sel = $("ilce"), order = keys.sort((a, b) => h.districts[a].name.localeCompare(h.districts[b].name, "tr"));
  if (sel.dataset.k !== order.join()) { sel.dataset.k = order.join(); sel.innerHTML = order.map((k) => `<option value="${esc(k)}">${esc(h.districts[k].name)}</option>`).join(""); }
  sel.value = ilce;
  const x = h.districts[ilce], rows = x.rows.filter((r) => +new Date(r.t) + 3600e3 > Date.now()), n0 = rows[0];
  const su = n0 && +new Date(n0.t) <= Date.now(), ara = (i) => new Date(rows[i].t) - new Date(rows[i - 1].t) > 3600e3;      // su: ilk satır şu anı kapsıyor mu; ara: arada eksik saat var
  $("sstbas").hidden = $("sstalt").hidden = !n0; if (!n0) $("yaklasan").innerHTML = $("onbes").innerHTML = ""; $("karek").hidden = true;
  if (!n0) { $("der").textContent = ""; $("ne").textContent = "Tahmin süresi doldu"; $("ek").textContent = "Sağ üstten güncelle."; $("saatler").innerHTML = ""; $("d3").hidden = true; SAHNE.ciz($("cizim"), $("ust"), "yok", new Date()); return; }
  // özet: şimdi ve sıradaki yağış dönemi
  const wet = (r) => r.kind !== "yok", simdiki = su && wet(n0), B = [];
  for (let i = 0; i < rows.length; i++) if (wet(rows[i])) { if (!i || !wet(rows[i - 1]) || ara(i)) B.push([i, i]); B[B.length - 1][1] = i + 1; }
  // yağmıyorsa ilk çiselemeyi değil, ilk kayda değer yağışı söyler; hepsi önemsizse en çok yağanı
  const top = ([i, j]) => rows.slice(i, j).reduce((t, r) => t + r.mm, 0), [a, b] = (simdiki ? B[0] : B.find((x) => top(x) >= 0.5) || [...B].sort((x, z) => top(z) - top(x))[0]) || [-1, -1];
  const blok = a >= 0 ? rows.slice(a, b) : [], mm = blok.reduce((t, r) => t + r.mm, 0), cm = blok.reduce((t, r) => t + r.snow, 0);
  const tur = blok.some((r) => r.kind === "kar") ? "kar" : blok.some((r) => r.kind === "sulu kar") ? "sulu kar" : "yağmur";
  const bas = a >= 0 && new Date(rows[a].t), son = a >= 0 && new Date(+new Date(rows[b - 1].t) + 3600e3), mik = (tur === "kar" ? kalin(cm) : `${num(mm)} mm`);
  const uzun = b - a >= 12 ? `${b - a} saat, ` : "";
  const olc = ilce === "florya" ? olcTaze() : null, sahne = olc && olc.sf ? { k: "kar", s: "sulu kar", y: "yağmur" }[olc.sf[0]] : su ? n0.kind : "yok";
  $("der").textContent = olc ? derece(olc.sicaklik) : !su || n0.temp == null ? "" : derece(n0.temp);
  $("ne").textContent = simdiki ? `${HAVA.AD[HAVA.kod(n0)]}, ${b >= rows.length ? `${rows.length} saat içinde bitmiyor` : `${ayniGun(son, new Date()) ? "" : gunKisa(son) + " "}${saat(son)} civarı bitiyor`}` : olc && olc.sf ? `Şu an ${HAVA.AD[olc.sf].toLocaleLowerCase("tr")}` : su ? "Şu an yağış yok" : "Şu an için tahmin yok";
  $("ek").textContent = (a < 0 ? `${rows.length} saat boyunca yağış beklenmiyor` : simdiki ? `${uzun}${tur === "kar" && cm < 0.5 ? "" : "toplam "}${mik}`.replace(/^[ty]/, (c) => c.toUpperCase()) : `${TUR[tur]} ${ayniGun(bas, new Date()) ? "bugün" : gunKisa(bas)} ${saat(bas)}${ayniGun(bas, son) || son - bas <= 43200e3 ? "–" : ` – ${gunKisa(son)} `}${saat(son)}, ${uzun}${mik}`) + (n0.ws == null ? "" : `. Rüzgar ${esc(YON[n0.wd] || n0.wd)} ${Math.round(n0.ws * 3.6)} km/sa`);
  if (!su) $("ek").textContent = `İlk tahmin ${ayniGun(new Date(n0.t), new Date()) ? "" : gunKisa(new Date(n0.t)) + " "}${saat(new Date(n0.t))}: ${HAVA.AD[HAVA.kod(n0)].toLocaleLowerCase("tr")}${n0.temp == null ? "" : `, ${derece(n0.temp)}`}`;
  if (!su || a < 0 || tur === "yağmur") karSatiri(x);                 // kar zaten üstteki satırdaysa bir daha yazılmaz
  SAHNE.ciz($("cizim"), $("ust"), sahne, new Date());
  // 48 saatlik şerit
  const max = Math.max(1.5, ...rows.map((r) => (r.kind === "kar" ? r.snow : r.mm)));
  let last = "";
  $("saatler").innerHTML = rows.map((r, i) => {
    const d = new Date(r.t), g = fmt({ day: "numeric", weekday: "short" }).format(d), yeni = g !== last; last = g;
    const v = r.kind === "yok" ? 0 : r.kind === "kar" ? r.snow : r.mm, c = r.kind === "kar" ? "kar" : r.kind === "sulu kar" ? "sulu" : "";
    return `<div class="sa ${c}${yeni && i ? " yeni" : ""}${i || !su ? "" : " ilk"}"><span class="g">${yeni ? esc(g) : ""}</span><span class="s">${i || !su ? saat(d) : "Şimdi"}</span>${HAVA.svg(HAVA.kod(r), 36, gecemi(d))}<div class="c">${v ? `${num(v)}<i style="height:${Math.max(5, 44 * v / max)}px"></i>` : ""}</div><span class="p${r.p < 0.3 ? " az" : ""}">${pct(r.p)}</span><span class="t">${r.temp == null ? "" : derece(r.temp)}</span></div>`;
  }).join("");
  gunGun(x); yaklasan(h.yaklasan);
  // radardan 10 dakikalık adımlar
  const t0 = h.radar_time && +new Date(h.radar_time), nc = t0 && x.nowcast ? x.nowcast.filter((r) => t0 + r.m * 60000 > Date.now() - 6e5) : [];
  $("d3").hidden = nc.length < 6;
  if (nc.length >= 6) {
    const isl = (r) => r.r >= 0.1 && (r.y == null ? r.p >= 0.3 : r.y === 1), i = nc.findIndex(isl), at = (r) => new Date(t0 + r.m * 60000), mx = Math.max(1, ...nc.map((r) => r.r));
    $("d3t").textContent = (i < 0 ? `${saat(at({ m: Math.min(120, nc[nc.length - 1].m) }))} saatine kadar bu ilçede yağış görünmüyor.` : i === 0 ? "Yağış şu an ilçenin üzerinde." : nc[i].m > 120 ? "İki saatten sonra yağış gelebilir; saati kestirilemez." : `İlk yağış ${saat(at(nc[i]))} civarı.`) + (nc[nc.length - 1].m > 120 ? ` İlk 2 saat sınandı; ${saat(at({ m: 120 }))} sonrası deneme.` : "");
    $("dakika").hidden = $("deks").hidden = i < 0;
    $("dakika").innerHTML = nc.map((r) => (isl(r) ? `<i style="background:${renk(r.r)};height:${Math.max(12, 100 * r.r / mx)}%"></i>` : "<i></i>")).join("");
    $("deks").innerHTML = [0, nc.length >> 1, nc.length - 1].map((k) => `<span>${saat(at(nc[k]))}</span>`).join("");
  }
}
$("ilce").onchange = (e) => sec(e.target.value);
function sec(k) { ilce = k; store.set("ilce", k); simdi(); radarUst(); ciz(); radarIlce(); }

// --- radar -----------------------------------------------------------------------
$("rland").innerHTML = `<path d="${MAP_RADAR.d}" fill="var(--kara)" stroke="var(--kiyi)" stroke-width="1.2"/>`;
$("skala").innerHTML = COL.map((c, i) => `<span style="--c:${c}">${LABEL[i]}</span>`).join("");
const RGB = COL.map((c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)));
async function coz(b64) {
  const im = new Image();
  im.src = "data:image/png;base64," + b64;
  await im.decode();
  const c = document.createElement("canvas"); c.width = im.width; c.height = im.height;
  const x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(im, 0, 0);
  const d = x.getImageData(0, 0, c.width, c.height);
  for (let i = 0; i < d.data.length; i += 4) {
    const v = d.data[i];
    if (!v) d.data[i + 3] = 0;
    else { const k = RGB[Math.min(v, 8) - 1]; d.data[i] = k[0]; d.data[i + 1] = k[1]; d.data[i + 2] = k[2]; d.data[i + 3] = 225; }
  }
  x.putImageData(d, 0, 0);
  return c;
}
let yukle = 0, kareT = "", kareNot = "";        // kareT: çizilen serinin gözlem saati
async function kareler() {
  if (!D.past || !D.sim || !D.info) return;
  if (!D.past.frames.length && !D.sim.frames.length) return;
  // üç belge aynı çalıştırmadan değilse yeni saat eski karelere yazılmaz: eldeki seri kalır
  const no = ++yukle, t0 = new Date(D.info.radar_time), ayni = D.past.generated === D.info.generated && D.sim.generated === D.info.generated;
  if (!ayni && frames.length) { kareNot = `Yeni kareler bekleniyor; ${saat(new Date(kareT))} görüntüsü gösteriliyor.`; durum(); return; }
  const src = [...D.past.frames.map((f) => ({ t: new Date(f.t), png: f.png, sim: false })), ...(ayni ? D.sim.frames : []).map((f) => ({ t: new Date(+t0 + f.m * 60000), png: f.png, sim: true, m: f.m }))];
  // aynı saatin yukarıdaki yağışı; yoksa kare yine çizilir. Simülasyonu yalnız aynı çalıştırmadansa kullanılır
  const ust = new Map((D.ust ? D.ust.frames : []).map((f) => [+new Date(f.t), f.png])), ustS = new Map((D.ust && D.ust.sim && D.ust.generated === D.info.generated ? D.ust.sim : []).map((f) => [f.m, f.png]));
  const hep = await Promise.all(src.map(async (f) => { const u = f.sim ? ustS.get(f.m) : ust.get(+f.t); try { return { ...f, c: await coz(f.png), u: u ? await cozUst(u).catch(() => null) : null }; } catch { return { ...f, c: null }; } }));
  if (no !== yukle) return;
  const G = hep.filter((f) => !f.sim), sonG = G[G.length - 1], bozuk = hep.filter((f) => !f.c).length;
  let out = hep.filter((f) => f.c);
  if (!sonG || !sonG.c) out = out.filter((f) => !f.sim);          // son gözlem açılmadıysa ondan yürütülen kareler de gösterilmez
  const ng = out.filter((f) => !f.sim).length;
  if (!ng) { kareNot = `Yeni radar görüntüsü açılamadı${frames.length ? `; ${saat(new Date(kareT))} görüntüsü gösteriliyor` : ""}.`; durum(); return; }
  frames = out; kareT = out[ng - 1].t.toISOString();
  kareNot = !ayni ? "Yeni kareler bekleniyor; şimdilik yalnız gözlem var." : !sonG.c ? `Son radar görüntüsü açılamadı; ${saat(out[ng - 1].t)} gözlemi gösteriliyor, simülasyon yok.` : bozuk ? `${bozuk} kare açılamadı ve atlandı.` : "";
  $("kare").max = frames.length - 1;
  $("kare").style.setProperty("--s", 100 * (ng - 1) / Math.max(1, frames.length - 1) + "%");
  $("e0").textContent = saat(frames[0].t); $("e1").textContent = saat(frames[frames.length - 1].t);
  fi = ng - 1;
  ciz(); durum();
}
// Bütün yüksekliklerdeki yağış: alçak taramanın altına aynı renklerle çizilir; yere inmeyen yerler çizgilidir. Çizgi sıklığı yakınlaşınca değişmez
let ustAcik = store.get("ust2") !== "0", ustT = null;
$("ustd").onclick = () => { ustAcik = !ustAcik; store.set("ust2", ustAcik ? "1" : "0"); ciz(); };
async function cozUst(b64) {
  const im = new Image(); im.src = "data:image/png;base64," + b64; await im.decode();
  const [r, c] = [0, 1].map(() => { const k = document.createElement("canvas"); k.width = im.width; k.height = im.height; return k; }), x = r.getContext("2d", { willReadFrequently: true }), y = c.getContext("2d");
  x.drawImage(im, 0, 0); const d = x.getImageData(0, 0, im.width, im.height), m = y.createImageData(im.width, im.height);
  for (let i = 0; i < d.data.length; i += 4) {
    const v = d.data[i];
    if (!v) { d.data[i + 3] = 0; continue; }
    const k = RGB[(v > 7 ? v - 7 : v) - 1]; d.data[i] = k[0]; d.data[i + 1] = k[1]; d.data[i + 2] = k[2]; d.data[i + 3] = 225; if (v > 7) m.data[i + 3] = 255;
  }
  x.putImageData(d, 0, 0); y.putImageData(m, 0, 0);
  return { r, c };
}
function ustCiz(u, g, yumusak) {
  if (!ustT) ustT = [0, 1].map(() => { const k = document.createElement("canvas"); k.width = k.height = 504; return k; });
  const [a, b] = ustT, x = a.getContext("2d"), y = b.getContext("2d"), o = u.r.width / 504, K = [g.x * o, g.y * o, g.w * o, g.w * o, 0, 0, 504, 504];
  y.globalCompositeOperation = "source-over"; y.clearRect(0, 0, 504, 504); y.imageSmoothingEnabled = yumusak; y.drawImage(u.c, ...K);
  y.globalCompositeOperation = "destination-in"; y.lineWidth = 2.6; y.beginPath(); for (let i = -504; i < 504; i += 8) { y.moveTo(i, 504); y.lineTo(i + 504, 0); } y.stroke();
  x.globalCompositeOperation = "source-over"; x.globalAlpha = 1; x.clearRect(0, 0, 504, 504); x.imageSmoothingEnabled = yumusak; x.drawImage(u.r, ...K);
  x.globalCompositeOperation = "destination-out"; x.globalAlpha = 0.8; x.drawImage(b, 0, 0);
  return a;
}
function ciz() {
  const f = frames[fi]; if (!f) return;
  const x = $("rcan").getContext("2d"), g = gorus(), o = f.c.width / 504;
  x.clearRect(0, 0, 504, 504); if (f.u && ustAcik) x.drawImage(ustCiz(f.u, g, f.sim), 0, 0);
  x.imageSmoothingEnabled = f.sim; x.drawImage(f.c, g.x * o, g.y * o, g.w * o, g.w * o, 0, 0, 504, 504);
  const uv = frames.some((k) => k.u); $("ustd").hidden = !uv; $("ustd").setAttribute("aria-pressed", ustAcik); $("usta").textContent = ustAcik ? "Açık" : "Kapalı";
  $("ustn").textContent = !ustAcik ? "Gizli; yalnız yere yakın yağış çiziliyor" : f.u ? "Çizgili yer: havada var, yere inmiyor gibi" : "Bu saat için görüntü yok";
  $("kare").value = fi; $("kare").setAttribute("aria-valuetext", `${saat(f.t)}, ${f.sim ? "simülasyon" : "gözlem"}`);
  $("stamp").className = "num" + (f.sim ? " sim" : "");
  $("stamp").innerHTML = `<b>${saat(f.t)}</b>${f.sim ? `simülasyon, +${f.m} dk${f.m > 120 ? "<br>sınanmadı" : ""}` : "radar gözlemi"}`;
}
const IKON = { oynat: '<svg viewBox="0 0 24 24"><path d="M7 4.200v15.600a1 1 0 0 0 1.500.9l12.500-7.800a1 1 0 0 0 0-1.700L8.500 3.300A1 1 0 0 0 7 4.200Z"/></svg>', dur: '<svg viewBox="0 0 24 24"><rect x="5.500" y="4" width="4.500" height="16" rx="1.500"/><rect x="14" y="4" width="4.500" height="16" rx="1.500"/></svg>' };
const dugme = (k) => { $("oynat").innerHTML = IKON[k]; $("oynat").setAttribute("aria-label", k === "dur" ? "Durdur" : "Oynat"); };
const dur = () => { clearInterval(timer); timer = null; dugme("oynat"); };
$("oynat").onclick = () => { if (timer) return dur(); if (!frames.length) return; dugme("dur"); timer = setInterval(() => { fi = (fi + 1) % frames.length; ciz(); }, 420); };
$("kare").oninput = (e) => { dur(); fi = +e.target.value; ciz(); };
// Azimutal eşit uzaklık (radar merkezli), sunucudaki to_xy ile aynı
function xy(lat, lon) {
  const i = D.info, R = Math.PI / 180, p0 = i.origin[0] * R, p = lat * R, l = (lon - i.origin[1]) * R;
  const c = Math.acos(Math.min(1, Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(l))), k = 6371 * (c > 1e-9 ? c / Math.sin(c) : 1);
  return [360 + k * Math.cos(p) * Math.sin(l) / i.km_per_px - i.offset_px[0], 360 - k * (Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(l)) / i.km_per_px - i.offset_px[1]];
}
// Haritanın görünen parçası (504 birimlik karede): bütün bölge ya da seçili ilçenin çevresi (≈ 75 km)
let yakin = null;
const yakinMi = () => yakin ?? !!(D.info && ((D.info.florya && D.info.florya.gelis != null) || (D.info.bant && D.info.bant.var && D.info.bant.uzak < 60)));
function gorus() {
  const d = D.hourly && D.hourly.districts[ilce];
  if (!d || !D.info || !yakinMi()) return { x: 0, y: 0, w: 504 };
  const [x, y] = xy(d.lat, d.lon), w = 150, k = (v) => Math.max(0, Math.min(504 - w, v - w / 2));
  return { x: k(x), y: k(y), w };
}
$("yakin").onclick = () => { yakin = !yakinMi(); radarUst(); ciz(); };
const SEHIR = [["Edirne", 41.68, 26.56], ["Tekirdağ", 40.98, 27.51], ["Bursa", 40.19, 29.06], ["İzmit", 40.77, 29.94], ["Zonguldak", 41.45, 31.79], ["Balıkesir", 39.65, 27.88]];
function radarUst() {
  if (!D.info) return;
  const yazi = 'fill="var(--ink)" stroke="var(--kara)" stroke-width="4"';
  const g = gorus(), z = 504 / g.w, kon = (a, b) => { const [x, y] = xy(a, b); return [(x - g.x) * z, (y - g.y) * z]; }, d = D.hourly && D.hourly.districts[ilce];
  $("rland").setAttribute("viewBox", `${g.x} ${g.y} ${g.w} ${g.w}`); $("rland").firstElementChild.setAttribute("stroke-width", 1.2 / Math.sqrt(z));
  $("yakin").hidden = !d; $("yakin").textContent = z > 1 ? "Tüm bölge" : `${d ? d.name.split(" / ")[0] : ""} yakını`;
  let yer = SEHIR;
  if (z > 1) {                                                 // yakında ilçe adları: seçiliye ve birbirine çakışmayanlar
    const m = kon(d.lat, d.lon), dolu = [m], ad = d.name.split(" / ")[0]; yer = [];   // seçili ilçenin adı noktanın sağ üstünde durur
    for (const v of Object.values(D.hourly.districts)) { const p = kon(v.lat, v.lon), n = v.name.split(" / ")[0];
      if (p[0] > 10 && p[0] < 500 - 10 * n.length && p[1] > 70 && p[1] < 490 && dolu.every((q) => Math.abs(q[0] - p[0]) > 105 || Math.abs(q[1] - p[1]) > 26) && (p[0] > m[0] + 24 + 12 * ad.length || p[0] + 12 + 10 * n.length < m[0] || Math.abs(p[1] - m[1] + 12) > 26)) { dolu.push(p); yer.push([n, v.lat, v.lon]); } }
  }
  let s = "";
  const B = D.info.bant;
  if (B && B.var) { const [p, q] = B.uc.map(([x, y]) => [(x - D.info.offset_px[0] - g.x) * z, (y - D.info.offset_px[1] - g.y) * z]);
    s += `<path d="M${p}L${q}" stroke="var(--ink)" stroke-width="3" stroke-dasharray="2 9" stroke-linecap="round" fill="none"/>`; }
  s += yer.map(([n, a, b]) => { const [x, y] = kon(a, b); return x < 20 || x > 440 || y > 495 ? "" : `<circle cx="${x}" cy="${y}" r="3" fill="var(--ink)"/><text x="${x + 7}" y="${y + 6}" font-size="17" ${yazi}>${n}</text>`; }).join("");
  if (d) { const [x, y] = kon(d.lat, d.lon); s += `<circle cx="${x}" cy="${y}" r="9" fill="#cf3520" stroke="#fff" stroke-width="3.500"/><text x="${x + 14}" y="${y - 9}" font-size="20" style="font-weight:800" ${yazi}>${esc(d.name.split(" / ")[0])}</text>`; }
  const i = D.info;
  if (i.toward != null) s += `<g transform="translate(448 440)"><circle r="38" fill="var(--bg)"/><path transform="translate(0 -7) rotate(${+i.toward}) scale(.8)" d="M0-22 10 4H3.500V20h-7V4H-10Z" fill="var(--mavi)"/><text y="28" text-anchor="middle" font-size="15" style="font-weight:800" fill="var(--ink)">${esc(i.speed)} km/s</text></g>`.replace("km/s<", "km/sa<");
  $("rtop").innerHTML = s;
}
function radarIlce() {
  const h = D.hourly; if (!h || !D.info) return;
  const t0 = +new Date(D.info.radar_time), simdiki = Math.max(0, (Date.now() - t0) / 60000), v = Object.entries(h.districts).filter(([, x]) => x.nowcast);
  const isl = (r) => r.r >= 0.1 && (r.y == null ? r.p >= 0.3 : r.y === 1), ilk = (x) => x.nowcast.findIndex((r) => r.m + 10 > simdiki && isl(r)), n = v[0] ? v[0][1].nowcast : [];
  const bitti = !n.length || n[n.length - 1].m <= simdiki;
  $("rilcen").textContent = bitti ? "Bu tablonun 3 saatlik süresi doldu. Güncelleyince yeniden dolar." : "Her kutu 10 dakika, renkler haritayla aynı; soluk kutular geçti.";
  const kuru = !bitti && v.every(([, x]) => ilk(x) < 0);
  if (kuru) $("rilcen").textContent = `Saat ${saat(new Date(t0 + Math.min(120, n[n.length - 1].m) * 60000))} öncesinde ${v.length} noktanın hiçbirinde yağış görünmüyor.`;
  $("ieks").hidden = bitti || kuru;
  if (bitti || kuru) { $("rilce").innerHTML = ""; return; }
  const sira = v.map(([k, x]) => ({ k, x, i: ilk(x) })).map((o) => ({ ...o, a: o.i < 0 ? 99 : o.i })).sort((p, q) => (q.k === ilce) - (p.k === ilce) || p.a - q.a || p.x.name.localeCompare(q.x.name, "tr"));
  const goster = sira.filter((o) => o.i >= 0 || o.k === ilce), kalan = sira.length - goster.length;
  if (kalan) $("rilcen").textContent += ` Öteki ${kalan} noktada yağış görünmüyor.`;
  $("rilce").innerHTML = goster.map(({ k, x, i }) => { const ac = i < 0 ? `${saat(new Date(t0 + Math.min(120, n[n.length - 1].m) * 60000))} saatine kadar yağış görünmüyor` : x.nowcast[i].m > 120 ? "iki saatten sonra olabilir" : `ilk yağış ${saat(new Date(t0 + x.nowcast[i].m * 60000))}`;
    return `<button class="ilc" data-k="${esc(k)}" aria-pressed="${k === ilce}" aria-label="${esc(x.name)}, ${ac}"><span>${esc(x.name.split(" / ")[0])}</span><span class="hucre">${x.nowcast.map((r) => `<i${r.m + 10 <= simdiki ? ' class="gecti"' : ""}${isl(r) ? ` style="background:${renk(r.r)}"` : ""}></i>`).join("")}</span></button>`; }).join("");
  for (const b of $("rilce").children) b.onclick = () => sec(b.dataset.k);
  $("ieks").innerHTML = [0, 0.333, 0.667, 1].map((f) => `<span>${saat(new Date(t0 + n[Math.round(f * (n.length - 1))].m * 60000))}</span>`).join("");
}
function radar() {
  const i = D.info;
  if (!i) { $("ryorum").innerHTML = "<p>Radar verisi henüz gelmedi.</p>"; return; }
  const eskiR = yas(i.radar_time) > 180;
  $("ryzaman").textContent = `${ayniGun(new Date(i.radar_time), new Date()) ? "" : tarih(isoGun(new Date(i.radar_time))) + ", "}${saat(new Date(i.radar_time))} görüntüsüne göre${eskiR ? "; artık geçerli değil, güncelle" : ""}`;
  if (eskiR) { $("ryorum").innerHTML = "<p>Bu görüntü eskidi; yorum için sağ üstten güncelle.</p>"; return; }
  $("ryorum").innerHTML = i.lines.map((l) => `<p>${terim(esc(l))}</p>`).join("") + (i.upstream ? `<p>Gözün İstanbul'un ${esc(YON[i.upstream.dir] || i.upstream.dir)} tarafında olsun: ${i.upstream.km && i.eta ? `gelen yağış şu an yaklaşık ${esc(i.upstream.km)} km uzakta` : "yağış o yandan ilerliyor"}.</p>` : "");
  const paragraf = (L) => `<div class="yorum">${L.map((l) => `<p>${terim(esc(l))}</p>`).join("")}</div>`, F = i.florya, B = i.bant, dz = D.hourly && D.hourly.yaklasan && D.hourly.yaklasan.deniz;
  $("rflorya").innerHTML = F && F.metin ? `<h2>${esc(F.ad)}</h2>` + paragraf(F.metin) : "";
  $("rust").innerHTML = D.ust && D.ust.metin && D.ust.generated === i.generated ? "<h2>Yukarıdaki yağış</h2>" + paragraf(D.ust.metin) : "";
  $("rbant").innerHTML = B ? "<h2>Karadeniz bandı</h2>" + paragraf(B.var ? B.metin : ["Şu an radarda Karadeniz'den uzanan bir bant yok.", ...(dz && dz.metin ? [dz.metin] : [])]) : "";
  $("rblk").hidden = !i.ikinci;
  const bu = i.checks && i.checks.length ? "Aynı radar görüntüleriyle sınandı. " + i.checks.map((c) => `${c.lead} dakika sonrası için yağış alanının ${pct(c.csi)} kadarı örtüştü; yağış yerinde kalsa ${pct(c.persistence)} olurdu`).join(". ") + "." : "Şu anki görüntülerde sınama yapacak kadar yağış yok.";
  // Karne: her güncellemede saklanan sınamaların ortalaması
  const K = [30, 60].map((l) => { const c = D.rk.flatMap((r) => r.c.filter((q) => q.lead === l)), o = (a) => c.reduce((t, q) => t + q[a], 0) / c.length; return { l, n: c.length, s: o("csi"), p: o("persistence") }; }).filter((k) => k.n > 1);
  const S = Object.entries(i.sinama || {});
  $("rbasari").innerHTML = `<p class="soft">${esc(bu)}</p>`
    + (K.length ? `<p style="margin-top:12px;font-weight:700">Şimdiye kadarki güncellemeler</p><div class="rk num"><span>Kaç dakika sonrası</span><span>Simülasyon</span><span>Yağış yerinde kalsa</span>${K.map((k) => `<span>${k.l} <span class="soft">(${k.n} sınama)</span></span><b>${pct(k.s)}</b><span>${pct(k.p)}</span>`).join("")}</div>` : "")
    + (S.length ? `<p style="margin-top:14px;font-weight:700">Türkiye'nin yağış gören radarlarında</p><p class="soft small">Yöntem, ayarı yapılırken hiç görmediği radarlarda denendi. %100 kusursuz, %0 hep ortalamayı söylemek demek.</p><div class="rk num"><span>Kaç dakika sonrası</span><span>Simülasyon</span><span>Yağış yerinde kalsa</span>${S.map(([m, [p, , y]]) => `<span>${m}</span><b>${pct(Math.max(0, y))}</b><span>${pct(Math.max(0, p))}</span>`).join("")}</div>` : "");
  radarUst(); radarIlce();
}
const YON = { K: "kuzey", KKD: "kuzey-kuzeydoğu", KD: "kuzeydoğu", DKD: "doğu-kuzeydoğu", D: "doğu", DGD: "doğu-güneydoğu", GD: "güneydoğu", GGD: "güney-güneydoğu", G: "güney", GGB: "güney-güneybatı", GB: "güneybatı", BGB: "batı-güneybatı", B: "batı", BKB: "batı-kuzeybatı", KB: "kuzeybatı", KKB: "kuzey-kuzeybatı" };

// --- kar -------------------------------------------------------------------------
const UFUK = 15;   // gün gün tahminin son günü; sonrası yalnız haftalık
const TAKVIM = 30; // takvimin son günü; UFUK'tan sonrası kesik çerçeveli, haftalık eğilim
function haftaYon(s, iso) {
  const w = (s.weeks || []).find(a => a.start <= iso && iso <= a.end);
  return w && Number.isFinite(w.p) && w.base > 0 ? w.p / w.base : null;
}
function profilSvg(col) {
  if(!Array.isArray(col)||col.length<3||col.some(v=>!Array.isArray(v)||v.length!==3||!v.every(Number.isFinite)||v[0]<300||v[0]>1060))return "";
  const z=p=>Math.log(1060/p)/Math.log(1060/300), y=p=>269-248*z(p);
  const vals=col.flatMap(([p,a,b])=>[a+40*z(p),b+40*z(p)]);
  const low=Math.floor(Math.min(-30,...vals)/10)*10,high=Math.ceil(Math.max(30,...vals)/10)*10;
  const x=(t,p)=>45+293*(t+40*z(p)-low)/(high-low);
  let grid="",axis="";
  for(const p of [1000,925,850,775,700,600,500,400,350,300]){
    grid+='<path d="M45 '+y(p)+'H338" stroke="#d2dfeb"/>';
    axis+='<text x="39" text-anchor="end" y="'+(y(p)+4)+'">'+p+'</text>';
  }
  for(let t=low-40;t<=high;t+=10){
    grid+='<path d="M'+x(t,1060)+' 269 L'+x(t,300)+' 21" stroke="'+(t===0?'#4888db':'#dbe4ef')+'" stroke-dasharray="'+(t===0?'4 3':'0')+'"/>';
    if(t>=low)axis+='<text text-anchor="middle" x="'+x(t,1060)+'" y="286">'+t+'</text>';
  }
  const line=(i,color,dash)=>'<polyline points="'+col.map(v=>x(v[i],v[0])+','+y(v[0])).join(" ")+'" stroke="'+color+'" stroke-width="2.6" stroke-dasharray="'+dash+'" fill="none"/>';
  return '<svg viewBox="0 0 360 302" style="width:100%;height:auto;display:block;background:#f8fbff;border-radius:12px" aria-label="Basınca göre sıcaklık ve çiy noktası" role="img"><g font-size="11.5" fill="#354766"><text x="8" y="13">hPa</text><text x="319" y="13">°C</text>'+axis+'</g><svg x="45" y="21" width="293" height="248" viewBox="45 21 293 248" overflow="hidden">'+grid+line(2,"#007762","5 3")+line(1,"#bc3524","0")+'</svg></svg>';
}
function profilYaz(s) {
  const p = s.profil;
  if(!Array.isArray(p))return "";
  if(!p.length)return '<h2>Skew-T · İstanbul merkez</h2><p>GFS profili alınamadı. Dikey katmanları değerlendiremedim.</p>';
  return '<h2>Skew-T · İstanbul merkez</h2><p class="soft small">GFS tahmini · Önümüzdeki 72 saatin her 24 saatlik bölümünde en fazla yağış gösteren geçerli saat. Kırmızı sıcaklık, kesikli yeşil çiy noktası, kesikli mavi 0 °C. Saatler İstanbul saatidir.</p>'+
  p.map(r=>'<details><summary><span>'+esc(r.ad)+'</span><span>'+esc(num(r.mm))+' mm</span></summary><p>'+esc(r.text)+'</p>'+profilSvg(r.col)+'<p class="soft small">'+esc(r.n)+'/24 geçerli profil. Yağış, yazan saatte biten bir saatlik toplamdır. İnce katmanlar modelde kaçabilir.</p></details>').join("");
}
function erkenYaz(s,bugun){
  const e=s.erken;
  if(!e?.weeks?.length)return "";
  const focus=e.weeks.find(w=>w.start===e.focus && w.start>=bugun);
  const ad=w=>tarih(w.start)+" – "+tarih(w.end);
  const title=focus ? ad(focus)+" · "+focus.level : e.weeks.some(w=>w.lead>=7&&w.lead<=21&&w.level==="İzleme eşiğinin altında")?"Öne çıkan bir hafta yok":"İzleme için yeterli güncel veri yok";
  return '<h2>Erken takip · İstanbul</h2><div class="pick"><strong>'+esc(title)+'</strong><p class="soft small" style="margin-top:6px">Aynı işaret farklı model çalıştırmalarında sürüyor mu? EC46 destekliyor mu? 21 günden uzaktaki haftalar yalnız izlenir.</p></div><details><summary><span>Bugünkü göstergeler</span></summary>'+
    e.now.map(t=>'<p style="margin:7px 0">'+esc(t)+'</p>').join("")+'</details>';
}
function sinyaller(s,w){
  const a=s.erken?.weeks?.find(r=>r.start===w.start);
  if(!a)return "";
  return '<p style="margin:8px 0;font-weight:700">'+esc(a.level)+'</p>'+
    a.lines.map(t=>'<p class="soft" style="margin:8px 0">'+esc(t)+'</p>').join("");
}
function haftaYaz(s, bugun) {
  const el = $("haftayorum");
  if (!el) return;
  const rows = ((s.yorum || {}).weeks || []).filter(w => w.end >= bugun);
  const short = d => tarih(d, {day:"numeric",month:"short"});
  el.innerHTML = erkenYaz(s,bugun) + (!rows.length ? "" : "<h2>Hafta hafta İstanbul</h2>" +
    rows.map((w,i) => `<details${(s.erken?.focus ? w.start===s.erken.focus : i===0)?" open":""}><summary><span>${esc(short(w.start))} – ${esc(short(w.end))}</span><span class="soft small">${s.erken?.focus===w.start?"Takip":w.covered ? w.covered+" gün" : "Eğilim"}</span></summary><p style="padding:8px 0 14px">${esc(w.text)}</p>${sinyaller(s,w)}</details>`).join("") +
    '<p class="soft small">Merkezde yağış eşiği günde 1 mm. Kar hesabında İstanbul’daki dört noktadan herhangi birinde günde en az 1 cm yağan kar aranır. Senaryo payları doğrudan model çıktılarından gelir. Kar takviminde ayrıca mevsim normali ve tahmin süresi hesaba katılır.</p>') + profilYaz(s);
}
function kar() {
  const s = D.snow;
  if (!s) { if ($("haftayorum")) $("haftayorum").innerHTML=""; $("hukum").textContent = "Kar raporu henüz gelmedi"; $("tbas").textContent = "Takip rehberi kar raporuyla birlikte gelecek"; $("gk").textContent = "–"; $("gkt").textContent = "Kar raporu bekleniyor"; $("gtt").textContent = "Takip rehberi bekleniyor"; return; }
  const c = s.commentary, bugun = isoGun(new Date()), kalan = s.days.filter((d) => d.date >= bugun), days = kalan.length ? kalan : s.days;   // eski raporda geçen günler gösterilmez
  const W = c.windows || [], mod = days.filter((d) => d.source !== "rejim");
  const kisa = (iso) => tarih(iso, { day: "numeric", month: "short" });
  const A = c.aday, A2 = c.aday2, U = c.uzak, yakin = days.filter((d) => d.lead <= UFUK);
  const olas = (a) => (a.hafta ? `Haftada en az bir kar günü olasılığı ${pct(a.hp)}, normali ${pct(a.hbase)}` : `Kar olasılığı ${pct(a.p)}, normali ${pct(a.base)}`);
  $("hukum0").textContent = A && A.hafta ? "Takibe değer hafta" : "En potansiyel tarih";
  $("hukum0").hidden = !A;
  if (A) { $("hukum").textContent = A.range.replace(" haftası", ""); $("hukum2").textContent = `${A.label}. ${olas(A)}. Güven ${A.confidence}.`; }
  else if (W.length) { const w = W.reduce((a, b) => ((b.p || 0) > (a.p || 0) ? b : a)); $("hukum").textContent = `${tarih(w.start)} – ${tarih(w.end)} arası kar potansiyeli var`; $("hukum2").textContent = c.verdict; }
  else { const k = c.verdict.match(/^(.+? tarihine kadar)/); $("hukum").textContent = mod.length && k ? k[1] + " belirgin kar potansiyeli yok" : c.verdict; $("hukum2").textContent = ""; }
  const R = s.karar, uzakta = R && R.hedef === "uzak" && s.hareket, H = R && (R.hedef === "yakin" ? R.yakin : R.yakin || R.uzak);
  if (H) { $("hukum0").hidden = false; $("hukum0").textContent = yas(s.generated) < 36 * 60 ? "Kararım" : `${tarih(isoGun(new Date(s.generated)))} raporundaki kararım`; $("hukum").textContent = R.baslik; $("hukum2").textContent = [R.hedef === "yakin" ? H.ozet : "", R.alt].filter(Boolean).join(" "); }
  const enb = (a, b) => mod.filter((d) => d.lead >= a && d.lead <= b).reduce((m, d) => (!m || d.p > m.p ? d : m), null);
  $("uclu").innerHTML = [[0, 7, "7. güne kadar"], [8, 15, "8–15. gün"], [16, 35, "16–35. gün"]].map(([a, b, n]) => { if (a > UFUK) return `<div>${n}<b class="soz">${U ? ({ hafif: "Artı", "düşük": "Düşük" }[U.strength] || "Normal") : "–"}</b>yalnız haftalık eğilim</div>`; const d = enb(a, b); return `<div>${n}<b class="num">${d ? pct(d.p) : "–"}</b>${d ? `${esc(kisa(d.date))}, normali ${pct(d.base)}` : "veri yok"}</div>`; }).join("");
  if (R && R.kademe && R.kademe.length) $("uclu").innerHTML = R.kademe.map((x) => `<div>${esc(x.ad)}<b class="soz">${esc(x.s)}</b>geçmişte 10'da ${x.on} ${/^(Kar yok|Zayıf)$/.test(x.s) ? "karsız geçti" : "kar yağdı"}${x.tk && /^(Kar yok|Zayıf)$/.test(x.s) ? `; takvime göre ${x.tk}` : ""}</div>`).join("");
  senaryo(R, H);
  neden(H || (A && A.hafta && c.haftalar) ? null : A, A2);
  hareket(); gozum(); haftaYaz(s, bugun);
  if (s.hareket) $("hafta").innerHTML = ""; else if (c.haftalar && c.haftalar.length) haftalar(c.haftalar, A); else hafta((s.weeks || []).filter((w) => w.end > (yakin.at(-1) || days[0]).date));
  $("sogukozet").innerHTML = D.diyagram && D.diyagram.donemler ? `<h2>Dönem dönem tahmin</h2><p class="soft small" style="margin-bottom:12px">Avrupa (ECMWF ve AIFS), Amerikan ve Kanada modellerinin ortak görüntüsü. 15. günden sonrası yalnız GFS eğilimidir. Üye payı kar olasılığı değildir; yer sıcaklığını hesaba katmaz.</p>`
    + D.diyagram.donemler.map((x) => `<div class="zt"><b>${esc(x.ad)}</b><span${x.uzak ? ' class="soft"' : ""}>${metin(x.t)}</span></div>`).join("") : "";
  const win = (d) => (A && d >= A.start && d <= A.end) || W.some((w) => d >= w.start && d <= w.end), bos = (new Date(days[0].date + "T12:00:00Z").getUTCDay() + 6) % 7;
  $("winkey").hidden = !yakin.some((d) => win(d.date));
  $("takvim").innerHTML = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"].map((g) => `<span>${g}</span>`).join("") + "<span></span>".repeat(bos) + days.filter((d) => d.lead <= TAKVIM).map((d, i) => {
    const ileri = d.lead > UFUK, o = ileri ? haftaYon(s,d.date) : d.p / (d.base || 1);
    const m = ileri ? o != null : d.source !== "rejim", yon = o >= 1.2 ? ["▲", "normalinin üstünde"] : o <= 0.8 ? ["▼", "normalinin altında"] : ["=", "normaline yakın"], no = +d.date.slice(8);
    // Uzak tarihlerde haftanın tamamı aynı EC46 temelli işareti taşır.
    const k = !m ? 0 : ileri ? (o >= 1.2 ? 30 : 0) : Math.min(100, Math.round(200 * d.p)), sec = !ileri && win(d.date);
    return `<button class="gn${k > 67 ? " ak" : ""}${sec ? " win" : ""}${m ? (ileri ? " ileri" : "") : " bos"}" style="--k:${k > 67 ? Math.max(k, 80) : k}%" data-d="${esc(d.date)}" aria-label="${esc(tarih(d.date))}, ${m ? (ileri ? `kar olasılığı ${yon[1]}, yalnız eğilim` : pct(d.p)) : "model verisi yok"}">${!i || no === 1 ? esc(kisa(d.date)) : no}<b>${!m ? "–" : ileri ? yon[0] : pct(d.p)}</b></button>`; }).join("");
  if (!days.some((d) => d.date === secili && d.lead <= TAKVIM)) secili = A && !A.hafta ? A.peak : W.length ? W[0].peak : (yakin.length ? yakin : days).reduce((a, d) => (d.p > a.p ? d : a)).date;
  for (const b of $("takvim").querySelectorAll("button")) b.onclick = () => { secili = b.dataset.d; gun(); $("gun").scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" }); };
  gun(); degisim(); karne();
  $("pencere").innerHTML = (c.windows || []).map((w) => `<h2>${esc(tarih(w.start))} – ${esc(tarih(w.end))}: ${esc(w.strength)}</h2><p>${esc(w.text)}</p>`).join("");
  uzman();
  const en = A ? A : W.length ? days.find((d) => d.date === W[0].peak) : (yakin.length ? yakin : days).reduce((a, d) => (d.p > a.p ? d : a));
  $("gk").textContent = pct(A && A.hafta ? A.hp : en.p);
  $("gkt").innerHTML = `<b>${A ? (A.hafta ? "Takibe değer hafta: " : "En potansiyel tarih: ") + esc(A.hafta ? A.range.replace(" haftası", "") : A.range) : W.length ? "Kar potansiyeli var" : "Belirgin kar sinyali yok"}</b><span class="soft small">${A ? `${esc(A.label)}; ${A.hafta ? "haftanın " : ""}normali ${pct(A.hafta ? A.hbase : A.base)}` : `En yüksek gün ${esc(tarih(en.date))}, o günün normali ${pct(en.base)}`}</span>`;
  if (H) { $("gk").textContent = pct(H.pay); $("gkt").innerHTML = `<b>${esc(R.baslik)}</b><span class="soft small">Kar gösteren üyelerin payı; bu dönemin normali ${pct(H.base)}.${R.hedef === "yakin" ? " " + esc(H.ozet || "") : ""}</span>`; }
  if (uzakta) { const e = enb(1, UFUK); $("gk").textContent = e ? pct(e.p) : "–"; $("gkt").innerHTML = `<b>${esc(R.baslik)}</b><span class="soft small">${e ? `15 günün en yüksek kar olasılığı, ${esc(tarih(e.date))}; normali ${pct(e.base)}. ` : ""}${esc(s.hareket.ozet.b)}.</span>`; }
  // dünden bugüne
  const gen = s.generated.slice(0, 10), old = D.hist.filter((h) => h.date < gen).sort((a, b) => (a.date < b.date ? 1 : -1))[0];
  let t = "";
  if (old) {
    const ds = days.filter((d) => old.p[d.date] != null && d.lead <= UFUK).map((d) => ({ d: d.date, x: d.p - old.p[d.date], a: old.p[d.date], b: d.p })).sort((a, b) => Math.abs(b.x) - Math.abs(a.x))[0];
    t = ds && Math.abs(ds.x) >= 0.05 ? `${tarih(old.date)} raporuna göre en büyük değişim ${tarih(ds.d)}: ${pct(ds.a)} → ${pct(ds.b)}.` : `${tarih(old.date)} raporuna göre belirgin değişim yok.`;
  }
  if (t && !H) $("hukum2").textContent = ($("hukum2").textContent + " " + t).trim();
  takip();
}
// --- uzman tahmini: üç neden ve karın koşulları; uzun anlatım dokununca ------------------
const acilir = (ad, ek, ic) => (ic ? `<details><summary><span>${esc(ad)}</span><span class="soft small">${esc(ek || "")}</span></summary>${ic}</details>` : "");
const KDUR = { tamam: ["tamam", "Tamam"], "sınırda": ["yakin", "Sınırda"], eksik: ["", "Eksik"] };
function uzman() {
  const u = D.snow.uzman, S = D.snow.signals || [];
  const ETK = { lehte: "iyi", destekliyor: "iyi", aleyhte: "kotu" }, AD = { lehte: "Kar lehine", destekliyor: "Kar lehine", aleyhte: "Kar aleyhine", "nötr": "Nötr", "bağlam": "Bilgi" };
  const buyukOlcek = acilir("Gecikmeli etkiler", "20–40 gün", gecikme(D.snow.lagged)) + acilir("Büyük ölçek sinyalleri", S.length + " sinyal", S.map((x) => `<div class="ko"><div class="bs"><b>${esc(x.title)}</b><span class="etk ${ETK[x.status] || ""}">${esc(AD[x.status] || x.status)}</span></div><p class="soft">${metin(x.text)}</p></div>`).join(""));
  if (!u || !u.malzeme) { $("uzman").innerHTML = `<h2>Neden?</h2><p class="soft">Bir sonraki kar raporuyla birlikte gelecek.</p>`; $("sinyal").innerHTML = buyukOlcek; return; }
  const top = u.modeller.reduce((t, m) => [t[0] + m.n, t[1] + m.uye], [0, 0]), I = { "+": '<i class="a">+</i>', "−": '<i class="e">−</i>', "·": '<i class="o">·</i>' };
  const kisa = u.kisa || u.neden.map((t) => ({ d: "·", t: t.split(/(?<=[^\d]\.) /)[0] })), eksik = u.malzeme.filter((m) => m.durum === "eksik").length;
  // üstte yalnız karar, üç neden ve koşullar; uzun anlatım dokununca açılır
  $("uzman").innerHTML = `<div class="uz"><h2>Neden?</h2>${kisa.map((x) => `<div class="et">${I[x.d] || I["·"]}<span>${metin(x.t)}</span></div>`).join("")}${u.degisim ? `<p class="soft">${metin(u.degisim)}</p>` : ""}
    <h2>${eksik ? `Kar için ${eksik} koşul eksik` : "Kar koşulları"}</h2><p class="soft small" style="margin:0 0 10px">${esc(u.malzeme_ad)}. Koşula dokun, ne gerektiğini gör.</p>${u.malzeme.map((m) => `<details class="kosul"><summary><span>${esc(m.ad)}<small>${esc(m.simdi)}</small></span><span class="etk ${KDUR[m.durum][0]}">${KDUR[m.durum][1]}</span></summary><p>Gereken: ${metin(kucuk(m.gerek))}. ${metin(m.neden)}</p></details>`).join("")}</div>`;
  const varsa = (ad, ek, L) => (L.length ? acilir(ad, ek, satirlar(L)) : "");
  $("sinyal").innerHTML = `<div class="uz"><h2>Ayrıntılar</h2>${acilir("Nedenlerin uzun anlatımı", "", u.neden.map((t) => `<p>${metin(t)}</p>`).join(""))}${acilir("Dönem dönem beklentim", "", u.donem.map((d) => `<div class="dn"><b>${esc(d.ad)}</b> <span class="soft small">${esc(d.gun)}</span><p>${metin(d.t)}</p></div>`).join(""))}
    ${u.guven ? acilir("Ne kadar eminim?", "", `<p>${metin(u.guven)}</p>`) : ""}${varsa("Nerede yanılabilirim?", "", u.yanilma)}${varsa("Fikrimi ne değiştirir?", "", u.bakilacak.map((x) => ({ b: x.t, t: x.ne })))}${top[1] ? varsa("Modeller ne diyor?", `${top[0]}/${top[1]} üye`, [...u.modeller.map((m) => ({ b: m.ad, t: `${m.uye} üyenin ${m.n} tanesi ${u.model_ad} arasında kar gösteriyor (${pct(m.p)}).` })), ...(u.avrupa ? [{ b: "Avrupa (ECMWF), haftalık", t: u.avrupa }] : [])]) : ""}${buyukOlcek}</div>`;
}
const madde = (L, k) => L.map((t) => `<div class="et">${k}<span>${metin(t)}</span></div>`).join("");
// --- karar ve senaryo ---------------------------------------------------------------------
const satirlar = (L) => `<div class="sen">${L.map((x) => `<div><h3>${esc(x.b)}</h3><p>${metin(x.t)}</p></div>`).join("")}</div>`;
function senaryo(R, H) {
  if (!H) { $("senaryo").innerHTML = ""; return; }
  const O = R.uzak === H ? null : R.uzak, G = R.gunler || [], onceki = D.hist.filter((h) => h.iddia && h.date < D.snow.generated.slice(0, 10)).sort((a, b) => (a.date < b.date ? 1 : -1))
    .map((h) => ({ d: h.date, i: h.iddia.find((i) => !i.u) })).filter((x) => x.i);
  let ust = 0; while (ust < onceki.length && onceki[ust].i.start <= H.end && onceki[ust].i.end >= H.start) ust++;
  const degis = !onceki.length ? "" : ust ? `Önceki ${ust} raporda da aynı dönemi seçmiştim.` : `Önceki raporda ${tarih(onceki[0].i.start)} – ${tarih(onceki[0].i.end)} demiştim; karar değişti.`;
  $("senaryo").innerHTML = `<h2>${R.hedef === "yakin" ? "Kar dönemi" : "En çok üyenin kar gösterdiği 3 gün"}: ${esc(H.ad)}</h2>${degis ? `<p class="soft small" style="margin-bottom:12px">${esc(degis)}</p>` : ""}${satirlar(H.satir.slice(0, 1))}${acilir("Senaryonun ayrıntısı", "", satirlar(H.satir.slice(1)))}
    <h2>Kar gösteren üyeler</h2><p class="soft small">Her günün çubuğu, o gün kar yağdıran üyelerin payı. Çizgi o günün normali. Güne dokun.</p><div class="dsvg" id="spay" style="aspect-ratio:360/140"></div><p class="soft small num" id="spoku" aria-live="polite"></p>
    ${O ? `<details><summary><span>Uzakta en çok üye: ${esc(O.ad)}</span><span></span></summary>${satirlar(O.satir)}</details>` : ""}`;
  if (!G.length) return;
  let i = Math.max(0, G.findIndex((g) => g.date === (H.peak || H.start))), sec;
  const ciz = () => { const g = G[i]; sec = DIYAGRAM.pay($("spay"), { gunler: G }, i, kisaT, "Gün gün kar gösteren üyelerin payı"); $("spoku").innerHTML = `<b style="color:var(--ink)">${esc(tarih(g.date))}: ${pct(g.p5)}</b>, normali ${pct(g.n5)}.`; };
  kaydir("spay", (x) => { i = sec(x); ciz(); }); ciz();
}
function neden(A, B) {
  if (!A) { $("neden").innerHTML = ""; return; }
  const P = '<i class="a">+</i>', M = '<i class="e">−</i>', kalan = Math.max(0, A.why.length - 3) + Math.max(0, A.missing.length - 2);
  $("neden").innerHTML = `<h2>Neden ${esc(A.range)}?</h2>` + madde(A.why.slice(0, 3), P) + madde(A.missing.slice(0, 2), M) + (kalan ? `<details class="cok"><summary><span>Diğer nedenler (${kalan})</span><span></span></summary>${madde(A.why.slice(3), P)}${madde(A.missing.slice(2), M)}</details>` : "")
    + (A.need.length ? `<h3 style="margin-top:22px">Potansiyelin güçlenmesi için</h3>` + A.need.map((t) => `<div class="et sade"><span>${metin(t)}</span></div>`).join("") : "")
    + (B ? `<h3 style="margin-top:22px">İkinci aday: ${esc(B.range)}</h3><p style="margin-top:6px">${B.hafta ? `Haftada en az bir kar günü olasılığı ${pct(B.hp)}, normali ${pct(B.hbase)}` : `Kar olasılığı ${pct(B.p)}, normali ${pct(B.base)}`}. ${esc(B.label)}.</p>` : "");
}
// 15. günden sonraki haftalar: listeden seçilen haftanın kendi analizi
let seciliH = null;
const TAKIP = { "yüksek": "Yakından izle", orta: "Gözün üstünde olsun", "düşük": "Şimdilik sönük" };
function haftalar(L, A) {
  if (!L.some((w) => w.start === seciliH)) seciliH = null;
  const ust = Math.max(0.5, ...L.map((w) => Math.max(w.hp, w.hbase))), kisa = (iso) => tarih(iso, { day: "numeric", month: "short" });
  $("hafta").innerHTML = `<h2>Takibe değer haftalar</h2><p class="soft small" style="margin-bottom:12px">Bir haftaya dokun, analizi altında açılsın; yeniden dokununca kapanır. Çubuk o hafta en az bir kar günü olasılığı, dik çizgi normali.${L.some((w) => w.hp >= 1.1 * w.hbase) ? "" : " Şu an hiçbiri normalin üstünde değil."}</p>`
    + L.map((w) => `<button class="hf num" data-h="${esc(w.start)}"><span>${esc(w.start.slice(5, 7) === w.end.slice(5, 7) ? +w.start.slice(8) + "–" + kisa(w.end) : kisa(w.start) + " – " + kisa(w.end))}${w.one_cikan ? "<small>en yatkın</small>" : ""}</span><div class="cb"><i style="width:${100 * w.hp / ust}%"></i><u style="left:${100 * w.hbase / ust}%"></u></div><span><b>${pct(w.hp)}</b>normali ${pct(w.hbase)}</span></button>`).join("") + `<div class="pick" id="hanaliz" aria-live="polite"></div>`;
  for (const b of $("hafta").querySelectorAll("button.hf")) b.onclick = () => { seciliH = seciliH === b.dataset.h ? null : b.dataset.h; haftaAnaliz(L); };
  haftaAnaliz(L);
}
function haftaSoguk(w) {
  const G = ((D.diyagram && D.diyagram.gunler) || []).filter((g) => g.date >= w.start && g.date <= w.end); if (!G.length) return "";
  const e = G.reduce((a, g) => (g.p5 > a.p5 ? g : a)), o = G.reduce((t, g) => t + g.p5, 0) / G.length, n = G.reduce((t, g) => t + g.n5, 0) / G.length;
  return `<h4>Soğuğu gören üyeler</h4><p>Hafta ortalaması ${pct(o)}, olağanı ${pct(n)}. En yüksek gün ${esc(tarih(e.date))}: ${pct(e.p5)}.</p><button class="hgit" id="dgit">Diyagramını aç</button>`;
}
// --- uzak haftalarda hareket --------------------------------------------------------------
const HDUR = { hareketli: "tamam", "kıpırdanma": "yakin" }, HYON = { "güçleniyor": "↗ güçleniyor", "zayıflıyor": "↘ zayıflıyor", "aynı": "→ aynı", yeni: "yeni" };
const buyuk = (t) => t.charAt(0).toLocaleUpperCase("tr") + t.slice(1);
function hareket() {
  const h = D.snow.hareket, e = $("hareket"); e.hidden = !h || !h.haftalar.length; if (e.hidden) return;
  if (!h.haftalar.some((w) => w.start === seciliH)) seciliH = null;
  const kisa = (iso) => tarih(iso, { day: "numeric", month: "short" }), son = h.haftalar[0].iz;
  e.innerHTML = `<h2>Uzak haftalarda hareket</h2><p class="soft small" style="margin-bottom:12px">Hava düzeni olağanından ayrılıyor mu, güçleniyor mu? Çubuklar son ${son.length} koşunun hareket puanı${son.length > 1 ? ` (${esc(son.map((x) => kisa(x[0])).join(", "))})` : ""}. Haftaya dokun, nedeni açılsın.</p>`
    + h.haftalar.map((w) => `<button class="hr num" data-h="${esc(w.start)}"><span><b>${esc(w.ad)}</b><small>${((n) => (n > 0 ? `${n} gün sonra` : "içindeyiz"))(gunNo(w.start) - gunNo(isoGun(new Date())))}</small></span><span class="mb" role="img" aria-label="Hareket puanı ${esc(w.iz.map((x) => x[1]).join(", "))}">${w.iz.map((x) => `<i style="height:${Math.min(100, 8 + 9.2 * x[1])}%"></i>`).join("")}</span><span><b class="etk ${HDUR[w.duzey] || ""}">${esc(buyuk(w.duzey))}</b><small>${esc(HYON[w.yon])}</small></span></button>`).join("") + `<div class="pick" id="hdetay" aria-live="polite"></div>`;
  for (const b of e.querySelectorAll("button.hr")) b.onclick = () => { seciliH = seciliH === b.dataset.h ? null : b.dataset.h; hareketDetay(h); };
  hareketDetay(h);
}
// --- gözüm bu haftada: takibe en değer uzak hafta, nedenleriyle -----------------------------
const GDUR = { kritik: "tamam", "kıpırdanma": "yakin", "erken işaret": "yakin" }, GYON = { "+": "↗ Güçleniyor.", "−": "↘ Zayıflıyor." };
function gozum() {
  const g = D.snow.gozum, e = $("gozum"); if (!g) { e.innerHTML = ""; return; }
  const I = { "+": '<i class="a">+</i>', "·": '<i class="o">·</i>' }, sakin = g.duzey === "sakin", ne = sakin ? g.ad : "bu hafta";
  e.innerHTML = `<div class="uz"><div class="gbas"><h2>Gözüm bu haftada</h2>${sakin ? "" : `<span class="etk ${GDUR[g.duzey] || ""}">${esc(buyuk(g.duzey))}</span>`}</div><p class="hukm">${esc(g.baslik)}</p><p>${metin(g.alt.replace(/\d+ (?=gün (kaldı|sonra))/, Math.max(0, gunNo(g.start) - gunNo(isoGun(new Date()))) + " "))}</p>`
    + `<h3>Neden ${esc(ne)}?</h3>` + (g.neden.map((x) => `<div class="et">${I[x.d]}<span>${metin(x.t)}</span></div>`).join("") || `<p>Şimdilik lehine bir işaret yok.</p>`)
    + (g.eksik.length ? `<h3>Kar için eksik olan</h3>` + madde(g.eksik, '<i class="e">−</i>') : "")
    + (g.gidis ? `<h3>Güçleniyor mu?</h3><p>${GYON[g.gidis.d] ? `<b>${GYON[g.gidis.d]}</b> ` : ""}${metin(g.gidis.t)}</p>` : "")
    + `<h3>Ne zaman, neye bakmalı?</h3><div class="gizle">${g.izle.map((x) => `<div class="zt"><b>${esc(x.t)}</b><span>${metin(x.ne)}</span></div>`).join("")}</div>`
    + `<p class="soft small">${esc(EMIN[g.guven])}</p>` + (g.uzunu ? `<button class="hgit" id="ggit">Haftanın bütün analizini aç</button>` : "") + "</div>";
  if ($("ggit")) $("ggit").onclick = () => { seciliH = g.start; hareketDetay(D.snow.hareket); $("hdetay").scrollIntoView({ block: "start" }); };
}
const EMIN = { "aday": "Bu mesafede hareket görülebiliyor; ama kar yağacak haftayı takvimden iyi seçtiği kanıtlanmadı.", "zayıf": "Bu mesafede işaretler zayıf; çoğu boşa çıkar.", "yalnız izleme": "Bu mesafede işaretler geçmişte tutmadı; yalnız nereye gittiğini izliyoruz." };
function hareketDetay(h) {
  const w = h.haftalar.find((x) => x.start === seciliH), d = $("hdetay"), EC = { "+": " Avrupa modeli de görüyor.", "−": " Avrupa modeli görmüyor.", "·": " Avrupa modeli kararsız." };
  for (const b of $("hareket").querySelectorAll("button.hr")) b.setAttribute("aria-expanded", b.dataset.h === seciliH);
  d.hidden = !w; if (!w) return;
  const L = D.snow.commentary.haftalar || [], v = L.find((x) => x.start === w.start);
  d.innerHTML = `<h3>${esc(w.ad)}: ${esc(w.duzey)}</h3><p style="margin-top:6px">${esc(EMIN[w.guven])} Hareket puanı ${w.iz.map((x) => x[1]).join(" → ")} (en çok 16).</p>`
    + (w.isaret.length ? `<h4>Ne kıpırdıyor?</h4>` + w.isaret.map((i) => `<div class="et"><i class="${i.kar >= 1.5 ? "a" : "o"}">${i.kar >= 1.5 ? "+" : "·"}</i><span><b>${metin(i.ad)}${i.g > 1 ? ", belirgin" : ""}</b><br>${metin(buyuk(i.ne))}. Geçmişte böyle görününce ${pct(i.p)} kuruldu, olağanı ${pct(i.hep)}.${i.ec ? EC[i.ec] : ""}</span></div>`).join("") : `<h4>Ne kıpırdıyor?</h4><p>İzlediğim sekiz düzenin hiçbiri olağanından belirgin ayrılmıyor.</p>`)
    + (w.mjo === "+" || w.mjo === "−" ? `<div class="et"><i class="${w.mjo === "+" ? "a" : "e"}">${w.mjo}</i><span><b>${w.mjo === "+" ? "MJO biraz lehte" : "MJO fren yapıyor"}</b><br>${w.mjo === "+" ? "Böyle haftalarda Türkiye'ye yağışlı sistem normalden biraz sık geldi; etki küçük ve kesin değil." : "Böyle haftalarda Türkiye'ye yağışlı sistem normalden belirgin seyrek geldi."}</span></div>` : "")
    + `<h4>Kar için ne demek?</h4><p>${metin(w.kar.t)}</p>` + (v ? `<details class="cok" open><summary><span>Haftanın bütün ayrıntıları</span><span></span></summary><div id="hanaliz"></div></details>` : "");
  if (v) haftaAnaliz(L);
}
function haftaAnaliz(L) {
  const w = L.find((x) => x.start === seciliH), P = '<i class="a">+</i>', M = '<i class="e">−</i>', im = { "+": P, "−": M }; if (!$("hanaliz")) return;
  for (const b of $("hafta").querySelectorAll("button.hf")) b.setAttribute("aria-expanded", b.dataset.h === seciliH);
  $("hanaliz").hidden = !w; if (!w) return;
  const an = anHafta(), k = an.findIndex((x) => x.start === w.start);
  const iz = D.hist.filter((h) => h.hafta && h.hafta[w.start]).slice(0, 7).reverse().map((h) => `${tarih(h.date, { day: "numeric", month: "short" })} <b>${pct(h.hafta[w.start][0])}</b>`);
  $("hanaliz").innerHTML = `<h3>${esc(w.range)}: ${TAKIP[w.takip].toLocaleLowerCase("tr")}</h3><p style="margin-top:6px">${esc(w.label)}. Haftada en az bir kar günü olasılığı ${pct(w.hp)}, normali ${pct(w.hbase)}.</p>`
    + (w.desen.length ? `<h4>Modelin gördüğü desen</h4>` + w.desen.map((x) => `<div class="et">${im[x.d] || '<i class="o">·</i>'}<span><b>${metin(x.ad)} ${pct(x.p)}</b>${x.n != null ? `, olağanı ${pct(x.n)}` : ""} <span class="soft">(${esc(x.t)})</span></span></div>`).join("") : "")
    + (D.snow.karar && D.snow.karar.hafta && D.snow.karar.hafta[w.start] ? `<h4>Kar gelen üyelerde bu hafta</h4>${satirlar(D.snow.karar.hafta[w.start])}` : "")
    + haftaSoguk(w)
    + `<h4>Neden bu hafta?</h4>` + madde(w.why, P) + madde(w.missing, M)
    + (k >= 0 ? `<h4>O haftanın haritası</h4><p>${ANOMALI.erken(an[k]) ? esc(eOzet(an[k])) : `${esc(an[k].yorum.ozet)}. <span class="soft">Haritadaki desene güven ${esc(an[k].yorum.guven)}.</span>`}</p><button class="hgit" id="hgit">Haritasını aç</button>` : "")
    + `<h4>Nasıl takip etmelisin?</h4>` + w.izle.map((x) => `<div class="zt"><b>${esc(x.t)}</b><span>${metin(x.ne)}</span></div>`).join("")
    + `<h4>Rapordan rapora olasılığı</h4><p class="num">${iz.length > 1 ? iz.join(" → ") : `<span class="soft">Bugünkü değer ${pct(w.hp)}. Yarından itibaren her raporda nasıl değiştiği burada birikecek; üst üste artıyorsa asıl işaret odur.</span>`}</p>`
    + `<p class="soft small" style="margin-top:16px">Bu analiz eğilim gösterir, söz vermez. Geçmiş sınamada 3. haftadan sonrası kar gününü takvimden daha iyi bilemedi.</p>`;
  if ($("dgit")) $("dgit").onclick = () => { DY.m = "gfs"; DY.s = 35; DY.gun = D.diyagram.gunler.findIndex((g) => g.date === w.peak); bolumSec("diyagram"); $("bolum").scrollIntoView({ block: "start" }); };
  if (k >= 0) $("hgit").onclick = () => { AN.i = k; bolumSec("harita"); $("bolum").scrollIntoView({ block: "start" }); };
}
function hafta(L) {
  if (!L.length) { $("hafta").innerHTML = ""; return; }
  const ust = Math.max(0.5, ...L.map((w) => Math.max(w.p, w.base))), kisa = (iso) => tarih(iso, { day: "numeric", month: "short" });
  $("hafta").innerHTML = `<h2>Sonrası, hafta hafta</h2><p class="soft small" style="margin-bottom:12px">15. günden sonra tek gün söylemek yanıltıcı olur. Burada Avrupa modeline göre o haftada en az bir kar günü olasılığı var; dik çizgi haftanın normali. Çubuk çizgiye yakınsa belirgin sinyal yok demektir.</p>`
    + L.map((w) => `<div class="hf num"><span>${esc(w.start.slice(5, 7) === w.end.slice(5, 7) ? +w.start.slice(8) + "–" + kisa(w.end) : kisa(w.start) + " – " + kisa(w.end))}</span><div class="cb"><i style="width:${100 * w.p / ust}%"></i><u style="left:${100 * w.base / ust}%"></u></div><span><b>${pct(w.p)}</b>normali ${pct(w.base)}</span></div>`).join("");
}
// --- kar bölümleri, tarihin değişimi, karne --------------------------------------------
let bolum = "ozet";
function bolumSec(b) {
  bolum = b;
  for (const e of $("bolum").children) { e.setAttribute("aria-pressed", e.dataset.b === b); if (e.dataset.b === b && e.scrollIntoView) $("bolum").scrollLeft = e.offsetLeft - 40; }
  for (const e of document.querySelectorAll("[data-k]")) e.hidden = e.dataset.k !== b;
  if (b === "harita") anomaliCiz();
  if (b === "diyagram") diyagramCiz();
}
for (const e of $("bolum").children) e.onclick = () => { bolumSec(e.dataset.b); $("bolum").scrollIntoView({ block: "start" }); };
const GUN = 864e5, gunNo = (iso) => Date.parse(iso + "T00:00:00Z") / GUN;
function degisim() {
  // bütün raporlar sırayla: aradaki adaysız rapor seriyi keser; aynı sayılarla gelen rapor ikinci kez sayılmaz
  const T = D.hist.filter((h, i, H) => h.aday && !(H[i + 1] && JSON.stringify(H[i + 1].p) === JSON.stringify(h.p))).slice(0, 14), varmi = (h) => !!h.aday.peak && !h.aday.hafta, L = T.filter(varmi), bas = "<h2>Potansiyel tarih nasıl değişti?</h2>";
  if (L.length < 2) { $("degisim").innerHTML = bas + `<p class="soft">Her günün raporu saklanıyor. İkinci günden sonra tarihin yerinde mi durduğunu, kaydığını mı burada göreceksin.</p>`; return; }
  const kisa = (iso) => tarih(iso, { day: "numeric", month: "short" });
  let ayni = 0; while (ayni < T.length && varmi(T[ayni]) && varmi(T[0]) && T[ayni].aday.start <= T[0].aday.end && T[ayni].aday.end >= T[0].aday.start) ayni++;
  const atla = ayni > 1 && gunNo(T[0].date) - gunNo(T[ayni - 1].date) + 1 > ayni, kes = ayni && ayni < T.length && !varmi(T[ayni]) && T.slice(ayni).some((h) => varmi(h) && h.aday.start <= T[0].aday.end && h.aday.end >= T[0].aday.start);
  const a = Math.min(...L.map((h) => gunNo(h.aday.start))), b = Math.max(...L.map((h) => gunNo(h.aday.end))) + 1, x = (n) => 100 * (n - a) / (b - a);
  const iso = (n) => new Date(n * GUN).toISOString().slice(0, 10);
  $("degisim").innerHTML = bas + `<p style="margin-bottom:10px">${!ayni ? "Son raporda belirgin bir tarih yok; önceki adaylar aşağıda." : ayni >= 3 ? `Art arda ${ayni} rapor aynı dönemi gösteriyor; bu, tarihe güveni artırır.${atla ? " Aradaki bazı günlerin raporu yok." : ""}` : kes ? "Bu dönem bir ara kaybolmuştu, yeniden göründü; oturdu diyemem." : "Tarih henüz oturmadı."}</p><div>`
    + T.map((h) => { if (!varmi(h)) return `<div class="dg num"><span>${esc(kisa(h.date))}</span><div class="cz"></div><span class="soft">yok</span></div>`; const s = gunNo(h.aday.start), e = gunNo(h.aday.end) + 1; return `<div class="dg num" role="img" aria-label="${esc(tarih(h.date))} raporu: ${esc(tarih(h.aday.start))} – ${esc(tarih(h.aday.end))}, ${pct(h.aday.p)}"><span>${esc(kisa(h.date))}</span><div class="cz"><i style="left:${x(s)}%;width:${x(e) - x(s)}%"></i></div><span>${pct(h.aday.p)}</span></div>`; }).join("")
    + `</div><div class="eks dgeks num"><span>${esc(kisa(iso(a)))}</span><span>${esc(kisa(iso(b - 1)))}</span></div><p class="soft small" style="margin-top:8px">Solda raporun günü, ortada işaret ettiği dönem, sağda o dönemin en olası gününün kar olasılığı.</p>`;
}
const KOVA = [[0, 0.05, "%5'ten az"], [0.05, 0.15, "%5–15"], [0.15, 0.3, "%15–30"], [0.3, 0.5, "%30–50"], [0.5, 1.01, "%50 ve üstü"]], EN_AZ = 20;
// Geçmiş iddialar: dönem bitti ve gözlem geldiyse tuttu / tutmadı
// ERA5 dar bantları kaçırır: bir havalimanında en az 3 saat kar yağdıysa da kar günüdür
const havaKar = (d) => Object.values((D.gozlem && D.gozlem.hava && D.gozlem.hava[d]) || {}).some((v) => v[0] >= 3);
function iddiaKarne(g) {
  const L = [], gor = new Set(), son = g ? Object.keys(g).filter((d) => g[d] != null).sort().pop() : "";
  for (const h of [...D.hist].sort((a, b) => (a.date < b.date ? -1 : 1))) for (const i of h.iddia || []) { const k = i.start + i.end; if (gor.has(k)) continue; gor.add(k);
    // olumlu kanıt tek başına yeter; "tutmadı" demek için dönemin her gününün gözlemi gerekir
    const G = []; for (let n = gunNo(i.start); n <= gunNo(i.end); n++) G.push(new Date(n * GUN).toISOString().slice(0, 10));
    const kar = G.some((d) => (g && g[d] >= 1) || havaKar(d)), tam = !!g && G.every((d) => g[d] != null);
    L.push({ ...i, h: h.date, s: kar ? "tuttu" : tam ? "tutmadı" : son && gunNo(son) - gunNo(i.end) > 10 ? "eksik" : "bekleniyor" }); }
  const B = L.filter((x) => /^tut/.test(x.s)), t = B.filter((x) => x.s === "tuttu").length;
  $("iddia").innerHTML = L.length ? `<h2>İddialarım</h2><p class="soft small" style="margin-bottom:12px">${B.length ? `Sonuçlanan ${B.length} iddianın ${t} tanesi tuttu.` : "Henüz sonuçlanan iddia yok."} Tuttu demek: dönemde en az 1 cm kar ya da bir havalimanında en az 3 saat kar. Söylediğim her tarih burada kalır.</p>` + L.reverse().slice(0, 12).map((x) => `<div class="zt num"><b>${esc(tarih(x.start, { day: "numeric", month: "short" }))} – ${esc(tarih(x.end, { day: "numeric", month: "short" }))}</b><span><b>${x.s === "tuttu" ? "Tuttu" : x.s === "tutmadı" ? "Tutmadı" : x.s === "eksik" ? "Gözlem eksik, sayılmadı" : "Bekleniyor"}</b><br><span class="soft small">${esc(tarih(x.h))} raporunda söyledim; o vadede geçmiş isabet ${pct(x.isabet)}</span></span></div>`).join("") : "";
}
// --- gün gün ve kar yaklaşırken ---------------------------------------------------------
const kalin = (cm) => (cm < 0.5 ? "yerde tutmaz" : `${num(cm)}\u00a0cm`);
function gunGun(x) {
  const G = (D.snow && D.snow.gunluk) || [], bugun = isoGun(new Date());
  $("onbes").innerHTML = !G.length ? "" : `<h2>7 günlük tahmin</h2><p class="soft small" style="margin-bottom:8px">İlçe satırında yüzde, kapsanan saatlerdeki en yüksek olasılıktır. İl genelinde günlük yağış payı dört noktadan en az birinde 1 mm eşiğini kullanır. Sıcaklıklar merkez içindir.</p>` + G.filter((g) => g.d >= bugun).slice(0, 7).map((g) => {
    // saatlik tahminin tam kapsadığı günlerde seçili ilçenin toplamı kullanılır
    const S = x.rows.filter(r => isoGun(new Date(r.t)) === g.d && (g.d !== bugun || Date.parse(r.t)+3600000>Date.now()));
    const first = g.d === bugun ? Number(fmt({hour:"2-digit",hourCycle:"h23"}).format(new Date())) : 0;
    const hours = new Set(S.map(r => Number(fmt({hour:"2-digit",hourCycle:"h23"}).format(new Date(r.t)))));
    const tam = S.length === hours.size && S.every(r => r.sf != null && [r.p,r.pk,r.mm,r.snow].every(Number.isFinite)) && Array.from({length:24-first},(_,i)=>first+i).every(h=>hours.has(h));
    let sf = g.sf, mm = g.mm, cm = g.cm, p = g.p, pk = g.pk, hi = g.hi, lo = g.lo;
    const olc = g.d === bugun && ilce === "florya" ? olcTaze() : null;
    if (olc) { hi = Math.max(hi, olc.sicaklik); lo = Math.min(lo, olc.sicaklik); }
    if (tam) {
      p = Math.max(...S.map((r) => r.p)); pk = Math.max(...S.map((r) => r.pk));
      mm = S.reduce((t, r) => t + r.mm, 0); cm = S.reduce((t, r) => t + r.snow, 0);
      const kar = S.some((r) => r.kind === "kar"), sulu = S.some((r) => r.kind === "sulu kar"), var_ = S.some((r) => r.sf);
      sf = !var_ ? "" : kar && (cm >= 0.5 || S.every((r) => !r.sf || r.kind === "kar")) ? `k${1 + [2, 7, 15].filter((q) => cm >= q).length}` : kar || sulu ? "s" : `y${1 + [5, 20].filter((q) => mm >= q).length}`;
    }
    const kuruCc = tam ? S.reduce((t, r) => t + (r.cc || 0), 0) / S.length : null, k = sf || (p >= HAVA.OLABILIR ? "o" : tam ? HAVA.kod({ sf: "", cc: kuruCc }) : "parcali");
    const ad = sf || tam || k === "o" ? HAVA.AD[k] : HAVA.AD.kuru, mik = sf[0] === "k" ? kalin(cm) : sf ? `${num(mm)}\u00a0mm` : k === "o" && !tam && mm >= 1 ? `yağarsa ${num(mm)}\u00a0mm` : "";
    const alt = sf[0] !== "k" && !tam && g.pk >= 0.1 && g.ks ? `Kar gelirse: ${HAVA.AD[g.ks].toLocaleLowerCase("tr")}, ${kalin(g.cm)}` : "";
    return `<div class="gun num"><b>${g.d === bugun ? "Bugün" : esc(fmt({ weekday: "short" }).format(gd(g.d)))}<small>${esc(fmt({ day: "numeric", month: "short" }).format(gd(g.d)))}</small></b>${HAVA.svg(k, 38, false, false)}<span class="a">${ad}${mik ? `, ${mik}` : ""}<small>${tam ? (g.d === bugun ? "İlçe · kalan saatler" : "İlçe · saatlik tepe") : "İl geneli"} · ${sf[0] === "k" ? "Kar" : `Yağış ${pct(p)}, kar`} ${pct(pk)}${alt ? `. ${alt}` : ""}</small></span><span class="d">${derece(hi)} <span>${derece(lo)}</span></span></div>`;
  }).join("") + `<details><summary><span>İkonlar ne demek?</span><span></span></summary><div class="lej">${[["k1", "günde 2 cm'den az"], ["k2", "2–7 cm"], ["k3", "7–15 cm"], ["k4", "15 cm ve üstü"], ["s", "yağmurla karışık"], ["o", "olasılık %30–50"], ["y1", "günde 5 mm'den az"], ["y2", "5–20 mm"], ["y3", "20 mm ve üstü"]].map(([k, t]) => `<div>${HAVA.svg(k, 38, false, false)}<span>${HAVA.AD[k]}<small>${t}</small></span></div>`).join("")}</div><p class="soft small" style="padding-bottom:12px">Kar miktarı, yerde tutması beklenen kalınlıktır. Saatlik ikonlarda şiddet, havalimanlarının hafif / orta / yoğun ölçüsüyle belirlenir.</p></details>`;
}
function havaKarne() {
  const g = D.gozlem || {}, AD = { LTBA: "Atatürk", LTFJ: "Sabiha Gökçen", LTFM: "İstanbul Havalimanı" }, SID = ["", "hafif", "orta", "yoğun"];
  if (!g.hava) { $("havakarne").innerHTML = ""; return; }
  const K = Object.entries(g.hava).filter(([, x]) => Object.values(x).some((v) => v[0])).reverse(), S = g.saatlik || {}, T = g.sinama;
  const v = (n) => { const r = S[n]; return !r || r.n < 24 ? "" : `<div class="gc"><h3>${n}. gün</h3><p class="soft">${r.n} saat karşılaştırıldı. Yağış dediğim ${r.yagis[0]} saatin ${r.yagis[1]} tanesi tuttu; yağan ${r.yagis[2]} saatin ${r.yagis[3]} tanesini yakaladım.${r.kar[0] || r.kar[2] ? ` Kar dediğim ${r.kar[0]} saatin ${r.kar[1]} tanesi tuttu, kar yağan ${r.kar[2]} saatin ${r.kar[3]} tanesini yakaladım.` : ""}</p></div>`; };
  const sk = ["1", "2", "3"].map(v).join("");
  $("havakarne").innerHTML = `<h2>Havalimanlarında gerçekten kar</h2><p class="soft small" style="margin-bottom:8px">Son ${Object.keys(g.hava).length} günün yarım saatte bir yapılan gözlemi; dar kar bantlarını da görür.</p>` + (K.length ? K.slice(0, 6).map(([d, x]) => `<div class="zt num"><b>${esc(fmt({ day: "numeric", month: "long" }).format(gd(d)))}</b><span>${Object.entries(x).filter(([, q]) => q[0]).map(([k, q]) => `${AD[k]} ${q[0]} saat (${SID[Math.min(3, q[1])]})`).join(", ")}</span></div>`).join("") : "<p>Bu dönemde kar gözlenmedi.</p>")
    + `<h2>Saatlik modelimin karnesi</h2>` + (sk || `<p>Bugünden itibaren her sabah havalimanları için ne dediğimi saklıyorum; ilk sonuç yarınki raporda çıkar.</p>`)
    + (T ? `<p class="soft" style="margin-top:10px">${esc(T)}</p>` : "");
}
function yaklasan(y) {
  $("yaklasan").innerHTML = $("karnot").innerHTML = "";
  if (!y || yas(D.hourly.generated) > 24 * 60) return;
  const an = (t) => { const d = new Date(t); return `${fmt({ weekday: "short" }).format(d)} ${saat(d)}`; };
  const sat = (r) => `<div class="ilkar num">${HAVA.svg(r.sf, 38, false)}<span><b>${esc(r.name)}</b><small>${an(r.bas)} – ${an(r.son)}, ${r.saat} saat${r.gec ? `; ${an(r.gec)} sonrası tam kar` : ""}</small></span><span class="m">${r.cm < 0.5 ? "tutmaz" : `${r.cm < 1 ? "1" : Math.round(r.cm)} cm`}${r.ar && r.cm >= 0.5 ? `<small>${r.ar[0]}–${r.ar[1]}</small>` : ""}</span></div>`;
  // hafiften kuvvetliye dönme: seçili ilçe ve en yükseği tek cümlede
  const V = y.ilce.filter((r) => r.kuv >= 0.1).sort((a, b) => b.kuv - a.kuv), sec = V.find((r) => r.k === ilce), yz = (r) => `${esc(r.name.split(" / ")[0])} ${pct(Math.min(r.kuv, 0.95))}`;
  const kuv = !V.length ? "" : `<p class="soft" style="margin-top:6px">Karın en az bir saat orta ya da yoğun yağma olasılığı: ${sec ? yz(sec) : ""}${sec && V[0].kuv - sec.kuv >= 0.05 ? ", en yüksek " : ""}${!sec || V[0].kuv - sec.kuv >= 0.05 ? yz(V[0]) : ""}. Az sayıda fırtınayla sınandı; saati kestirilemez.</p>`;
  const son = (y.deniz.metin ? `<p class="soft" style="margin-top:10px">${esc(y.deniz.metin)}</p>` : "")
    + (nobetAra() && +new Date(nobetAra().son) > Date.now() ? `<p class="soft" style="margin-top:10px">Kar nöbeti: ${an(nobetAra().bas)} – ${an(nobetAra().son)} arasında radar kendiliğinden yenilenir; kar yaklaşınca telefonuna haber gelir.</p>` : "");
  if (KARHARITA.acik()) { $("karnot").innerHTML = `<h2>Karın gücü ve Karadeniz</h2>` + kuv + son; return; }      // ilçe listesi haritada
  $("yaklasan").innerHTML = `<h2>${Math.max(...Object.values(D.hourly.districts).map((q) => q.rows.length))} saatte kar</h2><p>${esc(y.baslik)}</p>` + kuv + (y.ilce.length ? `<div style="margin-top:10px">${y.ilce.slice(0, 5).map(sat).join("")}${y.ilce.length > 5 ? `<details class="cok"><summary><span>Diğer ilçeler (${y.ilce.length - 5})</span></summary>${y.ilce.slice(5).map(sat).join("")}</details>` : ""}</div>${y.ilce.some((r) => r.ar && r.cm >= 0.5) ? `<p class="soft small" style="margin-top:10px">Yerde tutması beklenen kar kalınlığı. Alttaki aralık: geçmişte 24 saatte ölçülen artış, 10 günün yaklaşık 8'inde bu sınırlarda kaldı; bir günden uzun yağışta ve ara erimede şaşabilir.</p>` : ""}` : "") + son;
}
// Aynı hedef ve vade için tek kayıt. Pazar günü yayımlanan tahminle gelecek haftayı sınar.
function yorumSkor(hist, obs, week, lead, ec=false) {
  const targets = new Map(), prob = p => Number.isFinite(p) && p>=0 && p<=1;
  for(const h of hist) {
    const y = h.yorum1;
    if (!y || !h.date || !Number.isFinite(Date.parse(h.generated)) || isoGun(new Date(h.generated)) !== h.date) continue;
    for (const [d,p] of Object.entries((ec ? y.ec : week ? y.week : y.day) || {})) {
      if (gunNo(d)-gunNo(h.date)!==lead || !prob(p)) continue;
      const ref = week ? h.hafta?.[d]?.[1] : h.base?.[d];
      const data = Array.from({length:week?7:1},(_,i)=>obs?.[new Date((gunNo(d)+i)*GUN).toISOString().slice(0,10)]);
      if (!prob(ref) || !data.every(x=>Number.isFinite(x) && x>=0)) continue;
      if (!targets.has(d) || targets.get(d).time<h.generated)
        targets.set(d,{p,ref,o:+data.some(x=>x>=1),time:h.generated});
    }
  }
  const a = [...targets.values()], n=a.length;
  const loss = key => a.reduce((z,v)=>z+(v[key]-v.o)**2,0)/n;
  return {n,events:a.filter(v=>v.o).length,bs:n?loss("p"):null,ref:n?loss("ref"):null};
}
function yorumKarne(g) {
  const el = $("yorumKarne");
  if(!el) return;
  el.innerHTML = "<h2>Yeni tahminin hata puanı</h2>" +
    [[false,1,"Yarın"],[false,7,"7 gün sonrası"],[true,1,"Pazar gününden sonraki hafta"],[true,8,"8 gün sonra başlayan hafta · EC46",true],[true,15,"15 gün sonra başlayan hafta · EC46",true],[true,22,"22 gün sonra başlayan hafta · EC46",true]].map(([week,lead,ad,ec])=>{
      const a=yorumSkor(D.hist,g,week,lead,ec);
      return `<div class="gc"><h3>${ad}</h3><p>${a.n ? `${a.n} karşılaştırma · ${a.events} karlı. Tahmin ${num(a.bs,3)}, mevsim normali ${num(a.ref,3)}.` : "Tam gözlem ve tahmin kaydı bekleniyor."}</p></div>`;
    }).join("") + '<p class="soft small">Brier puanında düşük değer daha iyidir. Günlük eşik 1 cm kar. Haftada en az bir gün bu miktara ulaşılması yeterli. Uzak haftalarda EC46 deseninden hesaplanan kar olasılığı sınanır. Erken takip etiketleri puanlanmaz. Referans ERA5 kaydıdır. Az örnekle üstünlük çıkarılamaz.</p>';
}
function karne() {
  const g = D.gozlem && D.gozlem.days, C = [];
  if (g) for (const h of D.hist) for (const [d, p] of Object.entries(h.p || {})) { const l = gunNo(d) - gunNo(h.date); if (l >= 1 && l <= UFUK && Number.isFinite(p) && Number.isFinite(g[d]) && Number.isFinite(h.base?.[d])) C.push({ d, l, p, n: h.base[d], o: g[d] >= 1 ? 1 : 0 }); }
  yorumKarne(g); iddiaKarne(g); havaKarne();
  const bas = "<h2>Tahmin karnesi</h2>", gunler = new Set(C.map((c) => c.d)).size;
  if (gunler < EN_AZ) { $("karne").innerHTML = bas + `<p>Söylediğim olasılıklar gerçekleşen karla karşılaştırılacak. Örneğin “%30” dediğim günlerin yaklaşık üçte birinde kar yağmış olmalı.</p><p class="soft" style="margin-top:8px">Şu an ${gunler} gün birikti; anlamlı bir karne için en az ${EN_AZ} gün gerekiyor. Gerçekleşen kar birkaç gün geriden gelir.</p>`; return; }
  const ort = (L, f) => L.reduce((t, c) => t + f(c), 0) / L.length;
  const sat = KOVA.map(([a, b, ad]) => { const L = C.filter((c) => c.p >= a && c.p < b); return L.length < 10 ? "" : `<div class="hf num"><span>${ad}</span><div class="cb"><i style="width:${100 * ort(L, (c) => c.o)}%"></i><u style="left:${100 * ort(L, (c) => c.p)}%"></u></div><span><b>${pct(ort(L, (c) => c.o))}</b>${L.length} tahmin</span></div>`; }).join("");
  const van = [[1, 7, "İlk 7 gün"], [8, 15, "8–15. gün"]].map(([a, b, ad]) => {
    const L = C.filter((c) => c.l >= a && c.l <= b), r = L.length && ort(L, (c) => (c.n - c.o) ** 2), k = r ? 1 - ort(L, (c) => (c.p - c.o) ** 2) / r : 0;
    const az = new Set(L.map((c) => c.d)).size < EN_AZ;
    return `<div class="gc"><h3>${ad}</h3><p class="soft">${az || !r ? "Henüz yeterli gün yok." : k > 0.05 ? `Hata puanı takvim ortalamasından %${Math.round(100 * k)} düşük.` : k < -0.05 ? "Takvim ortalamasından daha isabetsiz; bu vadeye temkinli bak." : "Takvim ortalaması kadar isabetli; ek bilgi vermiyor."}</p></div>`; }).join("");
  $("karne").innerHTML = bas + `<p class="soft small" style="margin-bottom:12px">${gunler} günün karı ile karşılaştırıldı. Çubuk gerçekte kar yağan günlerin oranı, dik çizgi benim söylediğim ortalama olasılık. İkisi yakınsa tahmin dürüst demektir.</p>${sat}<h3 style="margin:24px 0 10px;font-size:17px">Ne kadar önceden işe yarıyor?</h3>${van}`;
}
// --- topluluk diyagramları -----------------------------------------------------------------
const DY = { m: "gfs", s: 16, gun: null, o: null, pay: null };
const kisaT = (iso) => tarih(iso, { day: "numeric", month: "short" });
// Diyagram dünden kaldıysa geçmiş günler gösterilmez; belge her raporda baştan yazılır
function diyagramGeldi() {
  const d = D.diyagram; $("diyagramb").hidden = !d;
  if (!d) { if (bolum === "diyagram") bolumSec("ozet"); return; }
  for (const b of $("dmod").children) b.hidden = b.dataset.m !== "hepsi" && !d.modeller.some((m) => m.key === b.dataset.m);
  if (!d.modeller.some((m) => m.key === DY.m)) DY.m = d.modeller[0].key;
  if (bolum === "diyagram") diyagramCiz();
  if (D.snow) kar();
}
function diyagramCiz() {
  const d = D.diyagram; if (!d) return;
  const y = d.yorum, uzun = DY.m === "gfs" || DY.m === "hepsi", gun = uzun ? DY.s : 16;
  $("dbas").textContent = y.baslik;
  $("dmetin").innerHTML = y.metin.map((t) => `<p style="margin-top:8px">${metin(t)}</p>`).join("");
  $("dsure").hidden = !uzun;
  for (const b of $("dmod").children) b.setAttribute("aria-pressed", b.dataset.m === DY.m);
  for (const b of $("dsure").children) b.setAttribute("aria-pressed", +b.dataset.s === DY.s);
  DY.o = DIYAGRAM.ciz($("dciz"), d, DY.m, gun, kisaT);
  $("doku").textContent = "Bir ana dokun ya da parmağını kaydır, değerleri burada çıksın.";
  const c = (r, ad, k) => `<span><i${k ? ' class="k"' : ""} style="--c:${r}"></i>${ad}</span>`, M = d.modeller.find((m) => m.key === DY.m);
  $("dlej").innerHTML = (DY.m === "hepsi" ? d.modeller.map((m) => c(DIYAGRAM.RENK[m.key], `${m.ad} ortalaması`, DIYAGRAM.KES[m.key])).join("") : c("var(--dolgu)", `${M.uye} üyenin her biri`) + c("var(--ink)", "üyelerin ortalaması") + (M.ana ? c(DIYAGRAM.RENK.gfs, M.anaad) : "")) + c("var(--soft)", "1991–2020 normali", 1);
  $("dnot").textContent = `${DY.m === "hepsi" ? "Renkli alan GFS, ECMWF ve GEM üyelerinin %80'ini kapsar. " : ""}İstanbul merkez noktası. ${d.modeller.map((m) => `${m.ad} ${m.uye} üye`).join(", ")}. ${d.modeller.some((m) => m.karg) ? `Kar satırı: 1500 metrede −8° ya da altı ve yere yakın hava da soğukken yağış gösteren üyelerin payı. ${d.modeller.some((m) => m.karmag) ? "Altındaki satır karla karışık yağmuru da sayar; yalnız işe yaradığı ilk 11 gün için çizilir. " : "Ilık havadaki sulu kar sayılmaz. "}Az kar da sayıldığı için takvimdeki olasılıktan (en az 1 cm) farklı olabilir. ` : ""}GFS'in uzak günlerdeki ölçülmüş soğuk kayması çubuklardan düşülür, diyagramda ham değer çizilir.${d.eksik.length ? " Bu raporda alınamayan model var." : ""} ${saat(new Date(d.generated))}, ${tarih(d.generated.slice(0, 10))} hesabı.`;
  payCiz();
}
function payCiz() {
  const d = D.diyagram, y = d.yorum; if (!d.gunler.length) return;
  if (DY.gun == null || !d.gunler[DY.gun]) { const h = y.yakin && y.yakin.durum !== "yok" ? y.yakin : y.uzak || y.yakin; DY.gun = h ? Math.max(0, d.gunler.findIndex((g) => g.date === h.start) + 1) : 0; }
  DY.pay = DIYAGRAM.pay($("dpay"), d, DY.gun, kisaT);
  const g = d.gunler[DY.gun], AD = Object.fromEntries(d.modeller.map((m) => [m.key, m.ad])), once = D.hist.filter((h) => h.soguk8 && h.soguk8[g.date] != null && h.date < d.generated.slice(0, 10)).sort((a, b) => (a.date < b.date ? 1 : -1))[0];
  $("dpoku").innerHTML = `<b style="color:var(--ink)">${esc(tarih(g.date))}: ${pct(g.p5)}</b>, olağanı ${pct(g.n5)}. ${Object.entries(g.m).map(([k, v]) => `${esc(AD[k])} ${pct(v)}`).join(", ")}. Soğuk ve yağış birlikte ${pct(g.pk)}.${once ? ` ${esc(tarih(once.date))} raporunda ${pct(once.soguk8[g.date])} idi.` : ""}`;
}
$("dmod").onclick = (e) => { const b = e.target.closest("button"); if (b) { DY.m = b.dataset.m; diyagramCiz(); } };
$("dsure").onclick = (e) => { const b = e.target.closest("button"); if (b) { DY.s = +b.dataset.s; diyagramCiz(); } };
const konum = (e, el) => { const r = el.getBoundingClientRect(); return (e.clientX - r.left) / r.width; };
const kaydir = (id, f) => { const el = $(id); el.addEventListener("pointerdown", (e) => f(konum(e, el))); el.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" || e.buttons) f(konum(e, el)); }); };
kaydir("dpay", (x) => { if (DY.pay) { DY.gun = DY.pay(x); payCiz(); } });
kaydir("dciz", (x) => {
  if (!DY.o) return; const { an, L } = DIYAGRAM.oku($("dciz"), D.diyagram, DY.m, DY.o, x); if (an == null) return;
  const t = new Date(an).toISOString(), n = (v) => v.toFixed(1).replace("-", "−").replace(".", ",");
  $("doku").innerHTML = `<b style="color:var(--ink)">${esc(tarih(t.slice(0, 10)))} ${t.slice(11, 16)}</b> ` + L.map((m) => `${esc(m.ad)}: ortalama ${n(m.ort)}°, en soğuk üye ${n(m.min)}°, en ılık ${n(m.max)}°; ${m.n} üyeden ${m.alt} tanesi −8° altında; yağış ${n(m.mm)} mm${m.kar != null ? `; kar yağdıran ${m.kar} üye (${pct(m.kar / m.uye)})${m.gun != null ? `, gün boyunca ${pct(m.gun)}` : ""}` : ""}${m.karma != null ? `; karla karışık da sayılınca gün boyunca ${pct(m.karma)}` : ""}.`).join(" ");
});
// --- haftalık anomali haritası -----------------------------------------------------------
const AN = { i: 0, g: "yakin", f: "g850" }, BIRIM = { z500: "m", msl: "hPa", t850: "°C", g850: "°C" };
const agor = (w, f) => (ANOMALI.erken(w) ? "avrupa" : AGOR[f]);                    // uzak haftanın dört haritası aynı çerçevede durur, yan yana karşılaştırılsın
const AGOR = { g850: "yakin", t850: "yakin", z500: "yakin", msl: "avrupa" };   // her haritanın en iyi okunduğu görünüm
const AAD = { g850: "Kar soğuğu", t850: "Normalden farkı", z500: "Sırt ve oluk", msl: "Basınç" }, HUK = { iyi: "✓ İyi", kotu: "✕ Kötü", arada: "Etkisiz" }, hukSoz = (k) => (k.soz ? k.soz : k.uz ? { iyi: "Belki iyi", kotu: "Belki kötü" }[k.h] : HUK[k.h]);
const AKAT = {
  g850: "Her noktada her üyenin haftadaki en düşük günlük ortalama 850 hPa sıcaklığı alınır. Harita bunların ortancasını gösterir. En soğuk gün her noktada farklı olabilir. −8 °C bir takip eşiğidir.",
  t850: "Normalden farkı haritası, 1500 metredeki havanın 1991–2020 ortalamasından ne kadar soğuk ya da ılık olduğunu gösterir. Renk soluksa model üyeleri uzlaşmıyor demektir.",
  z500: "Kalın çizgi, İstanbul’un haftalık normal 500 hPa yüksekliğine ait eş yükseklik eğrisidir. Kesikli çizgi normal konumu gösterir. Tek bir eğriden hava kütlesinin kesin rotası çıkarılamaz.",
  msl: "Deniz seviyesine indirgenmiş basınç. Y yüksek ve A alçak basınç merkezidir. Çizgi aralığı 5 hPa. İstanbul yönündeki akış, sıcaklık ve basınçtan yaklaşık hesaplanır.",
};
const YUKARI = ["Türkiye ve Balkanlar", "İskandinavya", "Grönland"];   // 5,5 km yukarıdan okunur; ötekiler yer basıncından
const aMadde = (w, ad) => w.yorum.maddeler.find((m) => m.ad === ad) || { d: "·", t: "" };
const sogukH = (w) => { const s = w.soguk; return !s ? null : s.p >= 0.5 || (s.p >= 0.2 && s.p >= 1.3 * s.olagan) ? "iyi" : s.p <= 0.6 * s.olagan ? "kotu" : "arada"; }; // haftada en az bir gün −8° gören senaryoların payı
const aHukum = (w) => { if (ANOMALI.erken(w)) return "arada"; const d = { lehine: "iyi", aleyhine: "kotu" }[w.yorum.yon] || "arada", s = sogukH(w); return (d === "iyi" && s === "kotu") || (d === "kotu" && s === "iyi") ? "arada" : d; };
const aYon = { "+": "iyi", "−": "kotu", "·": "arada" };
const kmy = (u) => (u ? (u.km < 1 ? "üzerimizde" : `${ANOMALI.fmtKm(u.km)} km`) : "çok uzakta");
// her harita için: hüküm, karttaki kısa söz, başlık ve bir iki cümle
function aKart(w) {
  if (ANOMALI.erken(w)) return eKart(w);
  const i = D.anomali.weeks.indexOf(w), u = ANOMALI.uzak(D.anomali, i), n = ANOMALI.uzak(D.anomali, i, true), t = w.ist850, f = t ? t.fark ?? t.ort - t.normal : 0, tr = aMadde(w, "Türkiye ve Balkanlar"), egilim = tr.guc === "eğilim" ? " Bu henüz yalnız bir eğilim." : "";
  const O = {}, sg = w.soguk, sh = sogukH(w), en = u ? (u.km < 1 ? "" : ` Senaryoların ortasına göre en yakın geniş kar soğuğu ${u.yer ? `${u.yer} çevresinde: ` : ""}${kmy(u)}${n ? `, olağanı ${kmy(n)}` : ""}.`) : "";
  if (sg) O.g850 = { h: sh, ...(sh === "iyi" && sg.p < 0.5 ? { uz: 1 } : {}), k: sg.p < 0.005 ? "Hiçbir senaryoda" : `Senaryoların ${pct(sg.p)} kadarında`, b: sg.p >= 0.5 ? "Kar soğuğu İstanbul'a uğruyor" : sh === "iyi" ? "Kar soğuğu İstanbul'a uğrayabilir" : sh === "kotu" ? "Kar soğuğu bizden uzak duruyor" : "Kar soğuğu ihtimali olağan kadar",
    t: `${sg.p < 0.005 ? "Hiçbir senaryoda İstanbul −8° soğuğu görmüyor" : `Senaryoların ${pct(sg.p)} kadarında İstanbul en az bir gün −8° soğuğu görüyor`}; yılın bu haftasının olağanı ${pct(sg.olagan)}. Harita haftanın en soğuk gününü gösterir, koyu mavi kar soğuğudur.${en}${sg.p >= 0.5 ? " Kar için yağış da gerekir." : ""}` };
  else O.g850 = { h: "arada", soz: "Belirsiz", k: `${kmy(u)} uzakta`, b: `Kar soğuğu İstanbul'a ${kmy(u)} uzakta`, t: "Koyu mavi, yağışı kara çevirecek kadar soğuk havadır." };
  const y = ANOMALI.YERLER, M = [...w.alan.t850.merkez].filter((m) => m[2] <= -2 && m[0] > 28 && m[0] < 72 && m[1] > -15 && m[1] < 60).sort((a, b) => a[2] - b[2])[0], yer = M && y.map((q) => [Math.hypot(q[1] - M[0], (q[2] - M[1]) * Math.cos((M[0] * Math.PI) / 180)), q[0]]).sort((a, b) => a[0] - b[0])[0];
  O.t850 = { h: f <= -2 ? "iyi" : f >= 1 ? "kotu" : "arada", k: Math.abs(f) < 0.5 ? "Normal" : `Bizde ${num(Math.abs(f)).replace(",0", "")}° ${f < 0 ? "soğuk" : "ılık"}`, b: Math.abs(f) < 0.5 ? "İstanbul normal sıcaklığında" : `İstanbul normalinden ${num(Math.abs(f)).replace(",0", "")}° ${f < 0 ? "soğuk" : "ılık"}`,
    t: `Mavi yerler normalden soğuk, kırmızı yerler normalden ılık.${yer && yer[0] < 9 ? ` En belirgin soğuk ${yer[1]} çevresinde.` : ""} Yağış türü için günlük koşullara bakın.` };
  const z = tr.z500_yon;
  const zt = z === -1 ? "Bölgesel yükseklik normalin altında" : z === 1 ? "Bölgesel yükseklik normalin üzerinde" : z === 0 ? "Belirgin sapma yok" : "Yeni rapor bekleniyor";
  O.z500 = {h:"arada", soz:"500 hPa", k:zt, b:zt, t:"Balkanlar ve Marmara çevresinin ortalaması. İstanbul’da yağış için günlük veriye bakın." + egilim};





  const B = w.yorum.maddeler.filter((m) => !YUKARI.includes(m.ad)), al = (d) => B.filter((m) => m.d === d).map((m) => m.ad), art = al("+"), eks = al("−"), bk = B.reduce((x, m) => x * (m.d === "·" ? 1 : m.kat || 1), 1);
  const ned = (m) => { const c = (m.t.match(/Avrupa'ya (?:doğru )?uzan.*$/) || [m.t.split(/[.;] /)[0]])[0].replace(/\.$/, ""); return `<span class="hr2" data-h="${aYon[m.d]}">${m.d === "+" ? "✓" : "✕"}</span> <b>${esc(m.ad)}:</b> ${metin(c.startsWith("Avrupa") ? c : c.charAt(0).toLocaleLowerCase("tr") + c.slice(1))}.`; }, ks = art.length && eks.length, mh = ks ? "arada" : bk >= 1.2 ? "iyi" : bk <= 0.8 ? "kotu" : "arada";
  O.msl = { h: mh, soz: ks ? "Karışık" : "", k: art.length + eks.length ? [art.length && `${art.length} iyi`, eks.length && `${eks.length} kötü`].filter(Boolean).join(", ") + " işaret" : "Belirgin işaret yok",
    b: ks ? "Basınç düzeni karışık" : mh === "iyi" ? "Basınç düzeni kar için iyi" : mh === "kotu" ? "Basınç düzeni kar için kötü" : "Basınç düzeni ne iyi ne kötü", h2: B.filter((m) => m.d !== "·").map((m) => `<span class="nd">${ned(m)}</span>`).join("") || "Bu hafta kar için iyi ya da kötü sayılacak bir basınç merkezi yok." };
  return O;
}
// uzak hafta: dört harita aynı ölçütle okunur (o hava senaryolarda olağandan sık mı), hüküm tektir. Söz geçmişteki başarıya göre zayıflar (araclar/egilim_olcum.py)
const TUTAN = { t850: [[[37, 19], [51, 30]], [[26, 18], [42, 30]], [[24, 19], [37, 30]]], z500: [[[38, 18], [54, 28]], [[28, 17], [42, 29]], [[26, 18], [36, 29]]], msl: [[[68, 33], [43, 21]], [[53, 32], [38, 24]], [[44, 32], [42, 28]]] }; // [boyanan yerde öyle olma payı, olağanı] %: vade × yan
const vadeNo = (v) => (v <= 17 ? 0 : v <= 24 ? 1 : 2), sonu = (v) => (v > 24 ? " Yalnız fikir verir." : v > 17 ? " Zayıf bir ipucudur." : "");
const AVR = { "-1": "Avrupa'da alçak basınç varken bize güneybatının ılık havası gelir: geçmiş kışlarda böyle haftaların %51 kadarı bizde belirgin ılık, yalnız %2 kadarı soğuk geçti.", 1: "Avrupa'da yüksek basınç varken bize kuzeyin soğuk havası iner: geçmiş kışlarda böyle haftaların %57 kadarı bizde belirgin soğuk, %6 kadarı ılık geçti." }; // NCEP 1991–2020, araclar/egilim_olcum.py
const isabet = (f, yan, v) => { const [a, b] = TUTAN[f][vadeNo(v)], ad = { t850: ["soğuk", "ılık"], z500: ["oluk", "sırt"], msl: ["alçak", "yüksek"] }[f];
  return (yan ? ` Geçmişte bu kadar önden ${ad[yan < 0 ? 0 : 1]} diye boyanan yerlerin %${(yan < 0 ? a : b)[0]} kadarı öyle çıktı, olağanı %${(yan < 0 ? a : b)[1]}.` : ` Geçmişte bu kadar önden boyanan yerlerin %${Math.min(a[0], b[0])}–${Math.max(a[0], b[0])} kadarı tuttu.`) + sonu(v); };
const yanBul = ([an, ak, un, uk]) => (ak >= 1.3 && ak > 1.15 * uk && an >= 5 ? -1 : uk >= 1.3 && uk > 1.15 * ak && un >= 5 ? 1 : 0), tane = (n) => (n ? `${n} tanesinde` : "hiçbirinde"); // iki yan başa başsa yön söylenmez
function uzakSicak(w) { // bizim bölgede sıcaklık: [yan, hüküm]; soğuk −1, ılık 1
  const [n, , k] = w.yon.b[0], [, , un, uk] = w.eg.biz.biz_t, d = yanBul([n, k, un, uk]), s = sogukH(w);
  return [d, d < 0 && s !== "kotu" ? "iyi" : (d > 0 || (!d && k <= 0.6)) && s !== "iyi" ? "kotu" : "arada"];
}
// kart bölgenin bütününe, harita noktaya bakar: İstanbul'un boyası bölgeninkiyle aynı değilse kart bunu söyler
function kenar(w, f, yan, ad) {
  const p = ANOMALI.egilim(D.anomali, D.anomali.weeks.indexOf(w), f, 29, 41);
  if (p === yan) return null;
  if (!yan) return { k: `${ad[p < 0 ? 0 : 1]} kenarındayız`, b: `${ad[p < 0 ? 0 : 1]} kenarındayız`, t: " Boyalı alan İstanbul'a uzanıyor ama bölgemizin bütününde belirgin değil." };
  return p ? { h: "arada", soz: "Belirsiz", uz: 0, b: "İki alanın sınırındayız", k: "İki alanın sınırındayız", t: " Bölgemizin çoğu bir yanda, İstanbul öteki yanda kalıyor." } : { t: " İstanbul'un kendisi boyalı alanın dışında kalıyor." };
}
function eKart(w) {
  const O = {}, bil = { h: "arada", soz: "Belirsiz" }; if (!w.yon || !w.eg) { for (const f of Object.keys(AAD)) O[f] = { ...bil, k: "Henüz belli değil", b: "Bu hafta için eğilim hesabı yok", t: "Yeni kar raporu alınca dolar." }; return O; }
  const v = w.vade || 14, Y = w.yon, B = D.anomali.yon_bolge, z = w.eg.biz.biz_z, m = w.eg.biz.avrupa || [0, 0, 0, 0], [d, sic] = uzakSicak(w), kati = (x) => `olağanın ${num(x)} katı`, hk = (h) => (v > 24 || h === "arada" ? bil : { h, uz: 1 });
  const g = Y.b.map((x, r) => [r, ...x]).filter((x) => x[3] >= 1.3 && x[1] >= 5).sort((p, q) => q[3] - p[3]), n0 = Y.b[0][0], bizde = g.some((x) => x[0] === 0) ? "" : ` Balkanlar ve Marmara'ya ${n0 ? `${n0} senaryoda giriyor` : "hiçbir senaryoda girmiyor"}.`;
  O.g850 = { ...hk(sic), k: g.length ? `${B[g[0][0]][1]} doğru` : sic === "kotu" ? "Bizden uzak duruyor" : "Belirgin bir yön yok",
    b: g.length ? (v <= 17 ? `Soğuk ${B[g[0][0]][1]} sokuluyor` : `Senaryolarda öne çıkan: ${B[g[0][0]][0]}`) : sic === "kotu" ? "Soğuk bizden uzak duruyor" : "Soğuk belirgin bir yere sokulmuyor",
    t: (g.length ? `Soğuk ${Y.n} senaryonun ${g[0][1]} tanesinde oraya giriyor, ${kati(g[0][3])}.${g[1] ? ` İkinci yer ${B[g[1][0]][0]}: ${g[1][1]} senaryo, ${kati(g[1][3])}.` : ""}` : "Avrupa'da hiçbir bölgeye olağandan belirgin sık girmiyor.") + bizde + (g.length ? [" Geçmişte bu kadar önden öne çıkan bölge olağanın 2 katı sık soğudu.", " Geçmişte bu kadar önden öne çıkan bölge olağanın 1,3 katı sık soğudu.", " Geçmişte bu kadar önden öne çıkan bölge olağandan sık soğumadı."] : [" Geçmişte bu kadar önden uzak görünen soğuk, olağanın yarısı kadar sık geldi.", " Geçmişte bu kadar önden uzak görünen soğuk, olağanın 0,7 katı sık geldi.", " Geçmişte bu kadar önden uzak görünen soğuk, olağanın 0,8 katı sık geldi."])[vadeNo(v)].repeat(g.length || sic === "kotu" ? 1 : 0) + sonu(v) };
  if (w.kar8) { // harita bu haftanın kendi −8° sınırını çizer: önce onu söyle
    const x = w.kar8, km = 100 * Math.round(Math.abs(x.kuzey) / 100), yer = km < 200 ? "olağan yerine yakın" : `olağan yerinden yaklaşık ${ANOMALI.fmtKm(km)} km ${x.kuzey > 0 ? "kuzeyde: soğuk geri çekilmiş" : "güneyde: soğuk bize doğru sarkmış"}`;
    O.g850 = { ...O.g850, k: x.ist < 0.005 ? "Hiçbir senaryoda" : `Senaryoların ${pct(x.ist)} kadarında`, b: km < 200 ? O.g850.b : x.kuzey > 0 ? "Kar soğuğu kuzeyde kalıyor" : "Kar soğuğu güneye sarkıyor",
      t: `Doğu Avrupa'da −8° sınırı ${yer}. İstanbul'da en az bir gün −8° gören senaryo ${pct(x.ist)}${w.soguk ? `, olağanı ${pct(w.soguk.olagan)}` : ""}. ${g.length ? O.g850.t.split(" Geçmişte")[0].replace(" oraya giriyor", ` ${B[g[0][0]][1]} giriyor`) : ""}${["Bu mesafede sınırın kaydığı yön geçmişte 10'da 7 tuttu.", "Bu mesafede sınırın kaydığı yön geçmişte 10'da 6 tuttu: zayıf bir ipucu.", "Bu mesafede sınırın kaydığı yön geçmişte yazı turaya yakındı: yalnız fikir verir."][vadeNo(v)].replace(/^/, " ")}`.replace(/  +/g, " ") };
  }
  const un = w.eg.biz.biz_t[2];
  O.t850 = { ...hk(sic), k: d < 0 ? "Bizde soğuk sık" : d > 0 ? "Bizde ılık sık" : sic === "kotu" ? "Bizde soğuk seyrek" : "Bizde belirgin değil", b: d < 0 ? "Bizde soğuk olağandan sık" : d > 0 ? "Bizde ılık hava olağandan sık" : sic === "kotu" ? "Bizde soğuk olağandan seyrek" : "Bizde belirgin soğuk ya da ılık yok",
    t: `Bizim bölge ${Y.n} senaryonun ${tane(n0)} normalden belirgin soğuk, ${tane(un)} belirgin ılık. Mavi yerlerde soğuk, kırmızı yerlerde ılık hava olağandan sık.`, son: isabet("t850", d, v) };
  const o = yanBul(z), k = avrYan(w), ters = (x) => (x < 0 ? (sic === "kotu" ? "arada" : "iyi") : x > 0 ? (sic === "iyi" ? "arada" : "kotu") : "arada");
  O.z500 = { ...hk(ters(o)), k: o < 0 ? "Bizde oluk sık" : o > 0 ? "Bizde sırt sık" : "Bizde belirgin değil", b: o < 0 ? "Üzerimizde oluk olağandan sık" : o > 0 ? "Üzerimizde sırt olağandan sık" : "Üzerimizde belirgin sırt ya da oluk yok",
    t: `Bizim üzerimizde ${Y.n} senaryonun ${tane(z[0])} oluk, ${tane(z[2])} sırt var.` + (o < 0 && sic === "kotu" ? " Oluk yağış getirebilir ama soğuk uzak durduğu için tek başına kar işareti değil." : o > 0 && sic === "iyi" ? " Soğuk da olağandan sık: ikisi birbirini tutmadığı için hüküm vermiyorum." : ""), son: isabet("z500", o, v) };
  for (const [f, yan, ad] of [["t850", d, ["Soğuk alanın", "Ilık alanın"]], ["z500", o, ["Oluğun", "Sırtın"]]]) { const x = kenar(w, f, yan, ad); O[f] = { ...O[f], ...x, t: O[f].t + (x ? x.t : "") + O[f].son }; }
  O.msl = {h:"arada", soz:v>24?"Belirsiz":"Basınç", k:k>0?"Avrupa’da yüksek":k<0?"Avrupa’da alçak":"Belirsiz", b:"Orta Avrupa basınç eğilimi",
    t:`Orta Avrupa’da ${Y.n} senaryonun ${tane(m[0])} alçak, ${tane(m[2])} yüksek basınç var. İstanbul’daki sıcaklık eğilimi ayrı hesaplanır.` + isabet("msl",k,v) };
  return O;
}
// basınçla sıcaklık birbirini açıklıyor mu, yoksa ters mi: kullanıcı dört haritayı buradan bağlar
function eBag(w) { const k = avrYan(w), s = uzakSicak(w)[1]; if (!k || s === "arada") return "";
  return " Orta Avrupa’daki basınç tek başına İstanbul’a gelecek havanın yönünü belirlemez."; }

// Avrupa'daki basınç: olağandan sık olması yetmez, öteki yandan da belirgin çok senaryo gerekir (8'e karşı 7 hüküm değildir)
const avrYan = (w) => { const m = w.eg.biz.avrupa || [0, 0, 0, 0], k = yanBul(m); return k && Math.max(m[0], m[2]) < 1.3 * Math.min(m[0], m[2]) ? 0 : k; };
const eOzet = (w) => (!w.yon || !w.eg ? "Bu hafta için eğilim hesabı henüz yok." : { iyi: "Senaryolar soğuğu bize olağandan sık getiriyor: bu haftayı izle.", kotu: "Senaryolarda soğuk bizden uzak duruyor.", arada: "Senaryolar bizim için belirgin bir yön göstermiyor." }[uzakSicak(w)[1]] + eBag(w) + (w.vade > 24 ? " Bu kadar önden harita yalnız fikir verir." : " Yer ve gün için henüz erken; hafta yaklaşınca harita ayrıntılanır."));
function aLejant(koyu, er, k8) {
  const t = koyu ? "koyu" : "acik", C = ANOMALI.CIZGI[t], s = (c, ad) => `<span><i style="--c:${c}"></i>${ad}</span>`, A = ANOMALI;
  if (er) { const dis = `<span><i class="tara"></i>Hesap dışı</span>`; if (AN.f === "g850" && k8) return s(A.PAYRENK[t][0], "Senaryoların yarısı ve çoğunda −8°") + s(A.PAYRENK[t][1], "4'te 1'inden çoğunda") + s(A.PAYRENK[t][2], "10'da 1'inden çoğunda") + s(A.PAYRENK[t][3], "Daha azında") + `<span><i class="cz ince"></i>Bu haftanın −8° sınırı</span><span><i class="cz ol"></i>Olağan yeri</span>` + dis; if (AN.f === "g850") return s(A.YONRENK[t][1], "Soğuk olağandan sık giriyor") + (er > 17 ? "" : s(A.YONRENK[t][0], "Çok daha sık")) + s(A.YONRENK[t][2], "Soğuk uzak duruyor") + `<span><i class="cz ol"></i>−8° sınırının olağan yeri</span>` + dis; const [a, b] = A.EGRENK[AN.f](t), [p, q] = { t850: ["Soğuk olağandan sık", "Ilık olağandan sık"], z500: ["Oluk olağandan sık", "Sırt olağandan sık"], msl: ["Alçak basınç olağandan sık", "Yüksek basınç olağandan sık"] }[AN.f]; return s(a, p) + s(b, q) + s(koyu ? "#2b2e34" : "#f2f1ed", "Belirgin değil") + dis; }
  if (AN.f === "g850") return s(A.BOLGE[t][0], "Çok soğuk, −16° ve altı") + s(A.BOLGE[t][1], "Kar soğuğu, −8° ve altı") + s(A.BOLGE[t][2], "Soğuk ama kar için yetmez") + s(A.BOLGE[t][3], "Sıfırın üstü");
  if (AN.f === "t850") return `<div class="fs"><div>${A.FARK[t].map((c) => `<i style="--c:${c}"></i>`).join("")}</div><div><b>6° ve çok soğuk</b><b>normal</b><b>6° ve çok ılık</b></div></div><span class="soluk">Soluk renk: modeller anlaşamıyor</span>`;
  if (AN.f === "z500") return s(A.YOL.dil[t][0], "Oluk: soğuk olağandan güneye inmiş") + s(A.YOL.dil[t][1], "Sırt: ılık hava olağandan kuzeye çıkmış") + `<span><i class="cz"></i>Bu haftanın hava yolu</span><span><i class="cz ol"></i>Olağan yol</span>`;
  return s(C.iyi, "✓ kar için iyi") + s(C.kotu, "✕ kar için kötü") + s(C.sirt, "Y yüksek basınç") + s(C.alcak, "A alçak basınç");
}
const anHafta = () => { const b = isoGun(new Date()); // hafta İstanbul gece yarısında değişir
  return ((D.anomali && D.anomali.weeks) || []).filter((w) => w.end >= b); };
function anomali() {
  const L = anHafta(); $("haritab").hidden = !L.length || !D.anomali.normal;
  if ($("haritab").hidden) { if (bolum === "harita") bolumSec("ozet"); return; }
  AN.i = Math.min(AN.i, L.length - 1);
  const kisa = (iso) => tarih(iso, { day: "numeric", month: "short" });
  $("ahafta").innerHTML = L.map((w, i) => `<button data-i="${i}" data-h="${aHukum(w)}" aria-label="${esc(tarih(w.start))} – ${esc(tarih(w.end))}, kar için ${{ iyi: "iyi", kotu: "kötü", arada: "belirsiz" }[aHukum(w)]}"><span>${esc(kisa(w.start))}</span><span>${esc(kisa(w.end))}</span></button>`).join("");
  if (bolum === "harita") anomaliCiz();
}
// senaryolar soğuğu nereye sokuyor: bölge × hafta
function yonTablo(L, w) {
  const B = D.anomali.yon_bolge; if (!B || L.some((q) => !q.yon)) return "";
  const gun = (iso) => tarih(iso, { day: "numeric", month: "short" });
  return `<h2 style="margin-top:28px">Hafta hafta: soğuk nereye sokuluyor?</h2><p class="soft small" style="margin-bottom:8px">Senaryoların kaçında soğuk o bölgeye giriyor. Mavi, olağandan sık demektir; altında olağanın kaç katı olduğu yazar.</p><table class="yt num"><thead><tr><th scope="col">Bölge</th>${L.map((q) => `<th scope="col"${q === w ? " data-s" : ""}>${esc(gun(q.start))}</th>`).join("")}</tr></thead><tbody>`
    + B.map((b, r) => `<tr${r ? "" : ' class="biz"'}><th scope="row">${esc(b[0])}</th>${L.map((q) => { const [n, p, k] = q.yon.b[r], m = k >= 1.3 && n >= 5; return `<td data-k="${m ? (k >= 1.7 && !(q.vade > 17) ? 2 : 1) : 0}">${pct(p)}${m ? `<small>${num(k)} kat</small>` : ""}</td>`; }).join("")}</tr>`).join("")
    + `</tbody></table><p class="soft small" style="margin-top:8px">Son altı kışın eski tahminlerinde mavi görünen yer, 11–17 gün önceden olağanın 2 katı, 18–24 gün önceden 1,3 katı sık soğudu. Daha uzakta bölge adı tutmadı; ilk iki hafta ayrıca sınanmadı.</p>`;
}
function anomaliCiz() {
  const L = anHafta(), w = L[AN.i]; if (!w || !D.anomali.normal) return;
  const y = w.yorum, koyu = (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light")) === "dark", h = aHukum(w), K = aKart(w); const g = ANOMALI.G[AN.g], k = K[AN.f], er = ANOMALI.erken(w), lj = er && (w.vade || 1);
  $("ahukum").dataset.h = h;
  $("ahukum").innerHTML = `<b>${h === "iyi" ? "Bu hafta kar için iyi" : h === "kotu" ? "Bu hafta kar için kötü" : er ? "Bu hafta için hüküm erken" : "Bu hafta kar için ne iyi ne kötü"}</b><span>${esc(er ? eOzet(w) : buyuk(y.istanbul.replace(/^(Kar aleyhine|Kar lehine)[:.] ?/, "")) + (y.guven === "yüksek" ? "" : ` Haritaya güven ${y.guven}; hafta yaklaştıkça değişebilir.`))}${!er && w.yorum.yon === "lehine" && sogukH(w) === "kotu" ? " Ama kar soğuğu senaryoların çoğunda bize ulaşmıyor." : !er && w.yorum.yon === "aleyhine" && sogukH(w) === "iyi" ? " Yine de bir iki günlük kar soğuğu uğrayabilir." : ""}${h === "kotu" && K.msl.h === "iyi" ? " Basınç düzeni uygun ama tek başına kar getirmez: soğuk ve oluk da gerekir." : ""}</span>`;
  $("akat").innerHTML = Object.keys(AAD).map((f) => `<button data-f="${f}" data-h="${K[f].h}">${er && f === "g850" && !w.kar8 ? "Soğuğun yönü" : AAD[f]}<span class="hr2${K[f].uz ? " uz" : ""}">${hukSoz(K[f])}</span><small>${esc(K[f].k)}</small></button>`).join("");
  for (const [id, a, v] of [["ahafta", "i", String(AN.i)], ["agor", "g", AN.g], ["akat", "f", AN.f]]) for (const b of $(id).children) b.setAttribute("aria-pressed", b.dataset[a] === v);
  $("amap").style.aspectRatio = `${g.w}/${g.h}`;
  ANOMALI.ciz($("acan"), $("asvg"), D.anomali, D.anomali.weeks.indexOf(w), AN.f, AN.g, koyu);
  $("acan").setAttribute("aria-label", `${tarih(w.start)} – ${tarih(w.end)}, ${AAD[AN.f]} haritası. ${k.b}`);
  $("aozet").textContent = k.b; $("aalt").innerHTML = k.h2 || metin(k.t); $("alej").innerHTML = aLejant(koyu, lj, w.kar8);
  $("aoku").textContent = "Bir yerin değeri için haritaya dokun.";
  // haftada en az bir gün kar soğuğu gören senaryolar, hafta hafta
  const mx = 1.04 * Math.max(0.4, ...L.map((q) => (q.soguk ? Math.max(q.soguk.p, q.soguk.olagan) : 0))), yz = (x) => `${((100 * x) / mx).toFixed(1)}%`;
  $("akm").innerHTML = AN.f !== "g850" ? "" : (L.every((q) => q.soguk) ? `<h2>Kar soğuğu İstanbul'a uğruyor mu?</h2><p class="soft small" style="margin-bottom:8px">Senaryoların kaçında haftanın en az bir günü −8° ya da altında. Dik çizgi o haftanın olağanıdır; çubuk çizgiyi geçerse soğuk olağandan olasıdır.</p>` + L.map((q) => `<div class="yk num"${q === w ? " data-s" : ""}${ANOMALI.erken(q) ? " data-e" : ""}><span>${esc(tarih(q.start, { day: "numeric", month: "short" }))}</span><i style="--p:${yz(q.soguk.p)};--n:${yz(q.soguk.olagan)}"></i><b>${pct(q.soguk.p)}</b></div>`).join("") + `<p class="soft small" style="margin-top:8px">Taralı haftalar uzaktır. Geçmişte bu haftalarda düşük çubuk çoğunlukla doğru çıktı, yüksek çubuk ise tek başına güvenilir olmadı.${L.filter((q) => q.yon && q.soguk.uye < q.yon.n).map((q) => ` ${esc(tarih(q.start))} haftasında yalnız haftanın tamamını gören ${q.soguk.uye} senaryo sayılır.`).join("")}</p>` : "") + yonTablo(L, w);
  $("akatt").textContent = er && AN.f === "g850" && w.kar8 ? "Renk, haftanın en soğuk gününde 1500 metrede −8° ya da altını gören senaryoların payıdır. Düz çizgi bu payın yarıyı geçtiği yer, yani bu haftanın −8° sınırı; kesikli çizgi aynı sınırın yılın bu haftasındaki olağan yeridir ve haftadan haftaya az değişir. Modelin uzak vadede fazla soğuk göstermesi (İstanbul çevresinde yaklaşık 1°) düzeltilir. 2020–2025'in 66 tahmininde söylenen paylar tuttu: %25–50 denen yerlerin %35–36'sında, %50–75 denen yerlerin %65–68'inde oldu. Ama 18. günden sonra paylar takvimden daha iyi bilemedi. Gri yerler yüksek dağdır." : er ? "Yaklaşık 11 günden uzak haftalarda bu harita şu soruyu yanıtlar: o hava senaryolarda olağandan sık mı? Olağanın 1,3 katını geçen yer boyanır (en az 5 senaryoyla ve öteki yandan belirgin çoksa); 0,6 katının altı uzak duruyor demektir. Senaryo sayıları hamdır, oranlarda modeller eşit ağırlık alır. Hava yolu, basınç merkezleri, uzaklık ve dereceler çizilmez; altı kışın eski tahminlerinde bunlar tutmadı. Afrika'da soğuk kar anlamı taşımadığı için 30. enlemin güneyi ve 80. enlemin kuzeyi hesap dışıdır. Gri yerler yüksek dağdır." : AKAT[AN.f] + (AN.f === "g850" || AN.f === "t850" ? " Gri yerler yüksek dağdır." : "");
  $("aist").innerHTML = `${w.ist850 ? `<p>İstanbul'da 1500 metrede haftanın ortalaması <b>${num(w.ist850.ort)}°C</b>, normali ${num(w.ist850.normal)}°C. Üyelerin çoğunda hafta ortalaması ${num(w.ist850.alt)}° ile ${num(w.ist850.ust)}° arasında.${w.soguk ? ` En az bir gün −8° ya da altını gören senaryo ${pct(w.soguk.p)}, olağanı ${pct(w.soguk.olagan)}.` : ""}</p>` : ""}${w.gelen && !er ? `<p>${metin(w.gelen.t)}</p>` : ""}${w.kapsam && w.kapsam[0] < w.kapsam[1] ? `<p><b>Kısmi hafta:</b> ${w.kapsam[1]} günün ${w.kapsam[0]} günü var; ortalama ve olağan değerler yalnız onlarındır.</p>` : ""}<p><b>Haritadaki desene güven ${esc(y.guven)}.</b> ${metin(y.guven_t)}</p>`;
  $("aybas").hidden = $("ayorum").hidden = er; $("aybas").textContent = `${tarih(w.start)} – ${tarih(w.end)}: nerede ne var?`;
  $("ayorum").innerHTML = `<p>${metin(y.ozet)}.</p>` + y.maddeler.map((m) => `<div class="nv"><h4>${esc(m.ad)}${m.ad !== YUKARI[0] && YUKARI.includes(m.ad) ? " (5,5 km yukarıda)" : ""} ${`<span class="hr2" data-h="${aYon[m.d] || "arada"}">${HUK[aYon[m.d] || "arada"]}</span>`}</h4>${metin(m.t)}${m.p != null ? ` <span class="soft">Üyelerin ${pct(m.p)} kadarı böyle.</span>` : ""}</div>`).join("");
  $("anot").textContent = `İyi ve kötü, İstanbul'da geçmiş kar haftalarına göre söylenir. Harita ${w.modeller.length > 1 ? "Avrupa (50 üye) ve Amerikan (31 üye) modellerinin" : "Amerikan modelinin (31 üye)"} haftalık ortalaması; normal 1991–2020. Hafta uzaklaştıkça harita sadeleşir: bu, havanın sakin olacağını değil, tahminin zayıfladığını gösterir. ${saat(new Date(D.anomali.generated))}, ${tarih(D.anomali.generated.slice(0, 10))} hesabı.`;
}
for (const [id, k] of [["ahafta", "i"], ["agor", "g"], ["akat", "f"]]) $(id).onclick = (e) => { const b = e.target.closest("button"); if (!b) return; AN[k] = k === "i" ? +b.dataset.i : b.dataset[k]; if (k !== "g" && AN.g === "yakin") AN.g = agor(anHafta()[AN.i], AN.f); for (const x of $(id).children) x.setAttribute("aria-pressed", x === b); requestAnimationFrame(() => setTimeout(anomaliCiz)); };
$("amap").onclick = (e) => {
  const w = anHafta()[AN.i], r = $("acan").getBoundingClientRect(); if (!w) return;
  const { lo, la, v, top, eg, dis, kat, pay } = ANOMALI.oku($("asvg"), D.anomali, D.anomali.weeks.indexOf(w), AN.f, AN.g, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
  const yr = `${Math.round(Math.abs(la))}°${la < 0 ? "G" : "K"} ${Math.round(Math.abs(lo))}°${lo < 0 ? "B" : "D"}`, n = AN.f === "z500" ? 0 : 1, sic = AN.f === "t850" || AN.f === "g850";
  const ger = top == null || v !== v ? "" : sic ? ` ${AN.f === "g850" ? "Haftanın en soğuk günü" : "Haftanın ortalaması"} ${num(top)}°C.` : AN.f === "msl" ? ` Haftanın ortalaması ${Math.round(top)} hPa.` : "";
  if (pay != null && v === v) { $("aoku").textContent = `${yr}: senaryoların ${pct(pay)} kadarında en az bir gün −8° ya da altı.`; return; }
  if (eg != null) { const [p, q] = { g850: ["soğuk", "ılık hava"], t850: ["soğuk", "ılık hava"], z500: ["oluk", "sırt"], msl: ["alçak basınç", "yüksek basınç"] }[AN.f];
    $("aoku").textContent = `${yr}: ` + (v !== v ? "yüksek dağ, değer gösterilmiyor." : dis || !kat ? "burada uzak dönem hesabı yapılmıyor." : `${p} olağanın ${num(kat[0])} katı, ${q} ${num(kat[1])} katı sık.${eg ? "" : kat[0] >= 1.3 && kat[1] >= 1.3 ? " İkisi de sık: senaryolar ikiye ayrılıyor." : " Belirgin bir yan yok."}`); return; }
  $("aoku").textContent = (v !== v ? `${yr}: yüksek dağ, değer gösterilmiyor.` : Math.abs(v) < 0.5 * 10 ** -n ? `${yr}: normaline eşit.` : `${yr}: normalden ${num(Math.abs(v), n)} ${BIRIM[AN.f]} ${v > 0 ? (sic ? "ılık" : "yüksek") : sic ? "soğuk" : "alçak"}.`) + ger;
};
matchMedia("(prefers-color-scheme:dark)").addEventListener("change", () => { if (bolum === "harita") anomaliCiz(); });
function gecikme(g) {
  if (!g) return "";
  const im = { "+": '<i class="a">+</i>', "−": '<i class="e">−</i>', "~": '<i class="o">·</i>' };
  return `<p style="padding-bottom:4px">${virgul(g.text)}</p>` + g.signals.map((x) => `<div class="gc"><h3>${esc(x.title)}</h3><p class="soft small">${esc(tarih(x.date))}${x.forecast ? ", model tahmini" : ""}; ${esc(x.now)}</p>`
    + x.effects.map((e) => `<div class="et">${im[e.dir] || im["~"]}<span><b>${esc(tarih(e.start))} – ${esc(tarih(e.end))}.</b> ${metin(e.text)}</span></div>`).join("") + "</div>").join("");
}
// 15. günden sonra tek gün değil hafta anlatılır; o haftanın hangi gününe dokunulursa dokunulsun aynı özet açılır
function uzakHafta(bas, d) {
  const s = D.snow, son = new Date((gunNo(bas) + 6) * GUN).toISOString().slice(0, 10), bul = (L) => (L || []).find((x) => x.start === bas), w = bul(s.weeks), h = bul(s.hareket && s.hareket.haftalar), iz = bul(s.commentary.haftalar);
  const G = D.hist.map((x) => x.hafta && x.hafta[bas]).filter(Boolean).slice(0, 3).reverse(), o = w && w.p / (w.base || 1), m = w && Math.max(w.p, w.base, 0.2), sat = (a, b) => `<dt>${a}</dt><dd>${b}</dd>`;
  const bar = (v, ad, c) => `<b class="num ${c}">${pct(v)}</b><div class="${c ? "g" : ""}"><i style="width:${100 * v / m}%"></i>${ad}</div>`;
  return `<h3>${esc(h ? h.ad : bas.slice(0, 7) === son.slice(0, 7) ? `${+bas.slice(8)}–${tarih(son)}` : `${tarih(bas)} – ${tarih(son)}`)} haftası</h3><p class="soft small" style="margin-top:6px">${gunNo(bas) - gunNo(isoGun(new Date()))} gün sonra başlıyor. Bu kadar uzakta tek gün seçilemez, haftaya bakılır.</p>`
    + (w ? `<div class="kiyas">${bar(w.p, "haftada en az bir kar günü", "")}${bar(w.base, "bu haftanın normali", "n")}</div><p style="margin-top:8px">${o >= 1.2 ? "Normalinin üstünde; bu uzaklıkta zayıf bir eğilimdir." : o <= 0.8 ? "Normalinin altında." : "Normalinden belirgin ayrılmıyor."}</p>` : `<p style="margin-top:8px">Bu hafta için haftalık tahmin yok.</p>`)
    + `<dl class="uzh">${h ? sat("Hareket", `${esc(buyuk(h.duzey))}. Son koşularda puanı ${esc(h.iz.slice(-3).map((x) => x[1]).join(" → "))} (en çok 16)`) + (h.isaret.length ? sat("Görünen", metin(h.isaret.map((x) => x.ad).join(", "))) : "") : ""}${G.length > 1 ? sat("Kar eğilimi", `Son ${G.length} raporda ${G.map((x) => pct(x[0])).join(" → ")}`) : ""}${iz && iz.izle && iz.izle.length ? sat("Yeniden bak", `${esc(iz.izle[0].t)}: ${metin(iz.izle[0].ne)}`) : ""}</dl>`;
}
function gun() {
  const d = D.snow.days.find((x) => x.date === secili); if (!d) return;
  const pzt = (g) => gunNo(g) - ((new Date(g + "T12:00:00Z").getUTCDay() + 6) % 7), uz = d.lead > UFUK, ileri = (g) => (D.snow.days.find((x) => x.date === g) || {}).lead > UFUK;
  for (const b of $("takvim").querySelectorAll("button")) b.setAttribute("aria-pressed", b.dataset.d === secili || (uz && ileri(b.dataset.d) && pzt(b.dataset.d) === pzt(secili)));      // uzakta haftanın tamamı seçilir
  if (uz) { $("gun").innerHTML = uzakHafta(new Date(pzt(secili) * GUN).toISOString().slice(0, 10), d); return; }
  const bas = `<h3>${esc(tarih(d.date, { weekday: "long", day: "numeric", month: "long" }))}</h3>`;
  if (d.source === "rejim") { $("gun").innerHTML = bas + `<p class="soft" style="margin-top:6px">Bu gün için model verisi yok. Geçmişte bu tarihte kar olasılığı ${pct(d.base)}.</p>`; return; }
  const uzak = d.lead > UFUK ? `<p class="small" style="margin-top:8px">${d.lead} gün sonrası için tek gün seçilemez. Bu yüzde büyük ölçüde takvimin normalidir; önemli olan ondan ayrılıp ayrılmadığı.${w ? ` ${esc(w.ad)} haftasının hareketi: <b>${esc(w.duzey)}</b>, ${esc(HYON[w.yon].replace(/^\S+ /, ""))}.` : ""}</p>` : "";
  const m = Math.max(d.p, d.base, 0.2), bar = (v, ad, c) => `<b class="num ${c}">${pct(v)}</b><div class="${c ? "g" : ""}"><i style="width:${100 * v / m}%"></i>${ad}</div>`;
  const bilgi = Object.entries(d.models || {}).map(([k, v]) => `${esc(k)} kar payı ${pct(v)}`).concat(d.t850 != null ? [`850 hPa ortalama minimumu ${num(d.t850)}°C`] : [], [`güven ${esc(d.confidence.toLocaleLowerCase("tr"))}`]).join(" · ");
  const im = (k) => (k === "+" ? '<i class="a">+</i>' : k === "−" || k === "-" ? '<i class="e">−</i>' : '<i class="o">·</i>');
  const data = D.snow.yorum, info = data?.days?.find(g => g.date === d.date);
  const note = info?.models ? `<p style="margin:8px 0"><b>${esc(info.title)}</b></p><p>${esc(info.text)}</p><p class="soft small">${info.members} üye · ${info.models.length} model · İstanbul merkez</p>` : "";
  $("gun").innerHTML = bas + note + `<div class="kiyas">${bar(d.p, "il genelinde ≥1 cm kar", "")}${bar(d.base, "bu tarihin normali", "n")}</div><p class="soft small" style="margin-top:8px">${bilgi}</p>` + (info ? [] : (d.reasons || []).slice(0, 5)).map((x) => `<div class="et">${im(x.k)}<span>${metin(x.t)}</span></div>`).join("");
}

// --- takip -------------------------------------------------------------------------
const LCC = (() => { const r = Math.PI / 180, p1 = 45 * r, p2 = 70 * r, p0 = 55 * r, q = (p) => Math.tan(Math.PI / 4 + p / 2), n = Math.log(Math.cos(p1) / Math.cos(p2)) / Math.log(q(p2) / q(p1)), F = Math.cos(p1) * q(p1) ** n / n, r0 = F / q(p0) ** n;
  return (lat, lon) => { const o = F / q(lat * r) ** n, th = n * (lon - 40) * r; return [1000 * o * Math.sin(th), -1000 * (r0 - o * Math.cos(th))]; }; })();
const CLS = { tamam: "tamam", "yaklaşıyor": "yakin", uzak: "uzak", "veri yok": "yok" };
// yakın noktalar ve adları üst üste binmesin: nokta kayması, ad konumu
const YER = { vorteks: [0, 20, 44, 12, "start", "Kutup vorteksi"], blok: [0, 0, 44, 12, "start", "İskandinavya"], sibirya: [0, 0, 44, 12, "start", "Sibirya"], kirim: [14, -22, 44, 8, "start", "Kırım"], balkan: [-24, -14, -44, 8, "end", "Balkanlar"], istanbul: [-36, 42, -44, 14, "end", "İstanbul"], karadeniz: [14, 16, 44, 16, "start", "Karadeniz"] };
const FILL = { tamam: "#1f43b8", yakin: "#fff", uzak: "var(--alan-takip)", yok: "none" };
const kucuk = (t) => t.charAt(0).toLocaleLowerCase("tr") + t.slice(1);
const DURUM = { tamam: "Koşul oluştu", "yaklaşıyor": "Yaklaşıyor", uzak: "Uzak", "veri yok": "Veri yok" };
const ASAMA = { "yakın takip": "tamam", izleme: "yakin", tarama: "" };
// Susturulan dönemler history/sessiz belgesinde durur; sabah raporu okur, o dönemin uzaktan haberini göndermez
// kural sunucudakiyle aynıdır (hareket.haber): aynı sistem ya da dönemin en az 4 günü
const susar = (s, x) => (s.id != null && s.id === x.id && Math.abs(gunNo(s.s) - gunNo(x.start)) <= 14) || Math.min(gunNo(s.e), gunNo(x.end)) - Math.max(gunNo(s.s), gunNo(x.start)) >= 3;
const susmus = (x) => D.sessiz.some((s) => susar(s, x));
const kayan = (x) => { const s = D.sessiz.find((q) => susar(q, x)); return s && s.s !== x.start ? `${tarih(s.s)} – ${tarih(s.e)}` : ""; };
const sus = (x) => (SDB ? `<button class="sus" data-s="${esc(x.start)}" data-e="${esc(x.end)}" data-i="${x.id == null ? "" : x.id}" aria-pressed="${susmus(x)}">${susmus(x) ? "Haberleri aç" : "Bu dönemi sessize al"}</button>${susmus(x) ? '<p class="soft small">Sessizde: uzaktan hareket haberi gelmez. Kar yaklaşırsa yine haber veririm.</p>' + (kayan(x) ? `<p class="soft small">${esc(kayan(x))} için istemiştin; dönem kaydı, sessizlik onunla geldi.</p>` : "") : ""}` : "");
$("sistem").onclick = async (e) => {
  const b = e.target.closest(".sus"); if (!b || b.disabled) return;
  const x = { start: b.dataset.s, end: b.dataset.e, id: b.dataset.i ? +b.dataset.i : null }, eski = D.sessiz, g = isoGun(new Date());
  $("sistem").querySelectorAll(".sus").forEach((q) => { q.disabled = true; });
  D.sessiz = susmus(x) ? eski.filter((s) => !susar(s, x)) : [...eski.filter((s) => s.e >= g), { s: x.start, e: x.end, ...(x.id == null ? {} : { id: x.id }) }];
  try { await SDB.set({ L: D.sessiz }); sistemler(); } catch { D.sessiz = eski; sistemler(); $("sistem").insertAdjacentHTML("afterbegin", '<p role="alert" style="margin-top:16px">Kaydedilemedi, sessize alma değişmedi. Biraz sonra yeniden dene.</p>'); }
};
// Soğuğun yolu: önümüzdeki 14 günde her üye tek gruba girer
function yollar() {
  const y = D.snow.yollar, e = $("yollar"); if (!y) { e.innerHTML = ""; return; }
  const kisaAd = { "ECMWF IFS ENS": "ECMWF", "ECMWF AIFS ENS": "AIFS", "NCEP GEFS": "GFS" };
  e.innerHTML = `<h2 style="margin-top:30px">Soğuk hangi yoldan gelir?</h2><p class="hukm">${esc(y.b)}</p><p class="soft small" style="margin-bottom:12px">Önümüzdeki ${y.gun} gün. Her model üyesi ayrı bir senaryodur ve tek gruba girer. Yalnız soğuğa bakar, yağışa bakmaz.</p>`
    + y.grup.map((g) => `<div class="yo"><b>${esc(g.ad)}</b><b class="num">${pct(g.pay)}</b><i style="--p:${Math.round(100 * g.pay)}%${g.k === "yok" || g.k === "kacti" ? ";--c:var(--soft)" : ""}"></i><small>${esc(Object.entries(g.n).map(([k, n]) => `${kisaAd[k] || k} ${n}/${y.uye[k]}`).join(", "))}${g.bas ? `. Varış ${esc(g.bas === g.son ? tarih(g.bas) : `${tarih(g.bas)} – ${tarih(g.son)}`)}` : ""}${g.not ? `. ${esc(buyuk(g.not))}` : ""}</small></div>`).join("");
}
function sistemler() {
  const t = D.snow.takip, e = $("sistem"); if (!t) { e.innerHTML = ""; return; }
  const bugun = gunNo(isoGun(new Date())), kisa = (iso) => tarih(iso, { day: "numeric", month: "short" });
  const kart = (x) => { const n = gunNo(x.start) - bugun; return `<div class="sis"><div class="ust2"><h3>${esc(x.ad)}</h3><span class="etk ${x.zayif ? "" : ASAMA[x.asama]}">${esc(x.zayif ? "Zayıflıyor" : buyuk(x.asama))}</span></div><p class="soft small">${n > 0 ? `${n} gün kaldı` : "içindeyiz"}${x.kayma ? `, ${esc(x.kayma)}` : ""}</p>`
    + `<div class="koc num" role="img" aria-label="Hareket puanı ${esc(x.iz.map((i) => `${kisa(i[0])}: ${i[1]}`).join(", "))}">${x.iz.slice(-6).map((i) => `<span><b>${i[1]}</b><i style="height:${4 + 3.5 * i[1]}px"></i>${esc(kisa(i[0]))}</span>`).join("")}</div><p>${metin(x.gidis)}</p>`
    + `<dl><dt>Görünen</dt><dd>${x.isaret.length ? metin(x.isaret.join(", ")) : "Artık belirgin işaret yok"}</dd><dt>Avrupa</dt><dd>${metin(x.avrupa.t)}</dd>${x.mjo ? `<dt>MJO</dt><dd>${esc(x.mjo)}</dd>` : ""}<dt>Risk</dt><dd>${metin(x.risk)}</dd><dt>Sırada</dt><dd>${metin(x.sirada)}</dd><dt>Geçmiş</dt><dd>${esc(x.ilk)}</dd></dl>${n > 7 ? sus(x) : ""}</div>`; };
  const one = t.acik.filter((x) => x.asama !== "tarama").slice(0, 2), oteki = t.acik.filter((x) => !one.includes(x));
  e.innerHTML = `<h2 style="margin-top:26px">İzlediğim sistemler</h2><p class="hukm">${esc(t.ozet.b)}</p>${one.length ? "" : `<p style="margin-bottom:14px">${esc(t.ozet.t)}</p>`}` + one.map(kart).join("")
    + (oteki.length ? `<details class="cok"><summary><span>Uzakta kaydını tuttuklarım</span><span class="soft small">${oteki.length}</span></summary>${oteki.map(kart).join("")}</details>` : "")
    + (t.biten.length ? `<details class="cok"><summary><span>Biten takipler</span><span class="soft small">${t.biten.length}</span></summary>${t.biten.map((x) => `<div class="dn"><b>${esc(x.ad)}</b><p>Puanı ${esc(x.iz.map((i) => i[1]).join(" → "))}. ${esc(x.ilk)} ${esc(x.son)}</p></div>`).join("")}</details>` : "")
    + `<p class="soft small" style="margin-top:12px">Son koşu ${esc(tarih(t.kosu))}. Puan 16 üzerinden hareketi ölçer, kar olasılığı değildir. 2000–2019'da 15–21 gün kala görünen işaretlerin yarısı bir hafta sonra kaybolmuştu; erken işaret kar sözü değildir.</p>`;
}
// MJO: 2–3 hafta sonrası için fren ya da destek
function mjo() {
  const m = D.snow.mjo, e = $("mjo"); if (!m) { e.innerHTML = ""; return; }
  e.innerHTML = `<h2 style="margin-top:30px">MJO önden ne diyor?</h2><p class="hukm">${esc(m.b)}</p><p>${metin(m.t)}</p>`
    + m.donem.map((x) => `<div class="et" style="margin-top:12px"><i class="${x.d === "+" ? "a" : "e"}">${x.d}</i><span><b>${esc(x.ad)}</b><br>${metin(x.t)}</span></div>`).join("")
    + `<p class="soft small" style="margin-top:10px">${metin(m.simdi)} 36 kışta ölçüldü. Yağışlı sistemi anlatır, karı değil; kar yüzdesine ve hareket puanına katılmaz.</p>`;
}
const sswCiz = SSW({ esc, metin, virgul, pct, tarih });
function takip() {
  sistemler(); sswCiz(D.snow.ssw, $("ssw")); mjo(); yollar();
  const w = D.snow.watch, o = w.steps.find((x) => x.key === w.focus);
  $("tbas").textContent = o ? `Şu an izle: ${o.name}` : w.text;
  $("tbas2").textContent = w.ozet || (o ? `Şu an ${kucuk(o.now)}. Beklenen: ${kucuk(o.need)}.` : "");
  $("gtt").innerHTML = o ? `<b>Şu an izle: ${esc(o.name)}</b><span class="soft small">${esc(w.ozet || o.now)}</span>` : `<b>${esc(w.text)}</b>`;
  const P = w.steps.map((s) => { const y = YER[s.key] || [0, 0, 44, 12, "start", s.name], [a, b] = LCC(s.lat, s.lon); return { s, y, x: a + y[0], z: b + y[1], c: CLS[s.state] }; });
  $("tmap").innerHTML = `<path d="${MAP_WIDE.d}" fill="var(--takip-kara)"/>` + P.map(({ s, y, x, z, c }, i) => {
    const f = s.key === w.focus;
    return (f ? `<circle cx="${x}" cy="${z}" r="50" fill="#fff" opacity=".28"/>` : "") + `<circle cx="${x}" cy="${z}" r="31" fill="${FILL[c]}" stroke="#fff" stroke-width="4"${c === "yok" ? ' stroke-dasharray="8 7"' : ""}/><text x="${x}" y="${z + 12}" text-anchor="middle" font-size="34" style="font-weight:800" fill="${c === "yakin" ? "#0b5c66" : "#fff"}">${i + 1}</text><text x="${x + y[2] * (f ? 1.35 : 1)}" y="${z + y[3]}" text-anchor="${y[4]}" font-size="${f ? 44 : 37}" style="font-weight:${f ? 800 : 600}" fill="#fff" stroke="var(--alan-takip)" stroke-width="9">${esc(y[5])}</text>`;
  }).join("");
  $("adim").innerHTML = w.steps.map((s, i) => { const c = CLS[s.state]; return `<div class="adim"><span class="no ${c}">${i + 1}</span><div><div class="bs"><h3>${esc(s.name)}</h3><span class="etk ${c}">${esc(DURUM[s.state] || s.state)}</span></div><dl><dt>Şu an</dt><dd>${terim(esc(s.now))}</dd><dt>Gereken</dt><dd>${terim(esc(s.need))}</dd><dt>Zamanı</dt><dd>Kardan ${esc(s.when.toLocaleLowerCase("tr"))}</dd></dl><p class="soft small">${terim(esc(s.why))}</p></div></div>`; }).join("").replaceAll("Kardan aynı gün", "Karla aynı gün");
}

// --- veri bağlantısı -----------------------------------------------------------------
function yeni(k, v) {
  hata = "";
  if (k === "hourly" && !Object.keys((v && v.districts) || {}).length) { durum(); return; }      // boş tahmin eldekinin yerine geçmez; yaşı zaten yazıyor
  const once = JSON.stringify(D[k]); D[k] = v;
  if (once === JSON.stringify(v)) return;
  // generated dakikaya yuvarlanır: aynı dakikada biten güncelleme de sayılmalı
  const p = k === "mr" ? "radar" : k === "mk" ? "kar" : "";
  if (p && is[p] && v && +new Date(v.generated) + 60000 > is[p]) {
    const bas = is[p]; isle(p, 0); sonuc[p] = "";
    if (p === "kar") setTimeout(() => { sonuc.kar = D.snow && (v.rapor !== undefined ? v.rapor === D.snow.generated : +new Date(D.snow.generated) + 60000 > bas) ? `Yeni rapor geldi, ${saat(new Date(D.snow.generated))}.` : ""; durum(); }, 4000);
  }
  if ((k === "snow" || k === "florya") && D.hourly) simdi(); else if (k === "florya") olcum();
  if (k === "hourly") { simdi(); radar(); ciz(); }
  if (k === "info" || k === "rk") radar();
  if (k === "info" || k === "hourly") setTimeout(nobet, 5000);
  if (k === "past" || k === "sim" || k === "info" || k === "ust") kareler();
  if (k === "ust") radar();
  if (k === "snow" || k === "hist") kar();
  if (k === "kh" || k === "kg") { KARHARITA.ver(D.kh, D.kg); if (D.hourly) yaklasan(D.hourly.yaklasan); }
  if (k === "anomali") anomali();
  if (k === "diyagram") diyagramGeldi();
  if (k === "gozlem") karne();
  durum();
}
setInterval(() => { if (!document.hidden) { simdi(); radarIlce(); } }, 300000);
async function guncelle(ne) {
  const p = typeof ne === "string" ? ne : parca(tab()), id = D.ayar && D.ayar[p], elle = `Claude sohbetine “${p === "kar" ? "kar raporunu" : "radarı"} güncelle” yaz.`;
  if (is[p]) return;
  sonuc[p] = ""; isle(p, Date.now()); durum();
  try {
    const mcp = typeof claude === "undefined" ? null : await claude.use("mcp");
    if (!mcp || !id) throw 0;
    await mcp.callTool(D.ayar.sunucu, "fire_trigger", { trigger_id: id });
  } catch { isle(p, 0); sonuc[p] = "Güncelleme başlatılamadı. " + elle; }
  durum();
}
// Kar saatlerinde uygulama açıkken radar kendi kendine tazelenir; kar beklenmiyorsa hiç çalışmaz
const NOBET_DK = 20;
const nobetAra = () => (D.hourly && D.hourly.nobet) || (D.snow && D.snow.nobet) || null;
const nobetVar = () => { const n = nobetAra(), t = Date.now(); return !!n && t >= +new Date(n.bas) && t <= +new Date(n.son); };
let sonDeneme = 0;
function nobet() {
  if (document.hidden || is.radar || is.kar || !nobetVar() || !D.info || yas(D.info.radar_time) < NOBET_DK || Date.now() - sonDeneme < NOBET_DK * 6e4) return;
  sonDeneme = Date.now(); guncelle("radar");
}
setInterval(nobet, 60000); addEventListener("visibilitychange", () => setTimeout(nobet, 3000));
$("yenile").onclick = $("rapor").onclick = guncelle;
// --- görsel indirme ----------------------------------------------------------------------
const metni = (e) => (e ? e.innerText.replace(/\s+/g, " ").trim() : "");
const hRenk = { iyi: "#14703a", kotu: "#b8261a", arada: "#555b66" }, hesap = (g) => `${tarih(g.slice(0, 10))} ${saat(new Date(g))} hesabı`;
const aBaslik = (w, f, k) => ({ ust: `${tarih(w.start)} – ${tarih(w.end)}, ${(f === "g850" && ANOMALI.erken(w) && !w.kar8 ? "Soğuğun yönü" : AAD[f]).toLocaleLowerCase("tr")}`, h: [hukSoz(k), k.uz ? hRenk.arada : hRenk[k.h]], bas: k.b, alt: hesap(D.anomali.generated) });
async function dortKart() { // dört harita görünmeyen bir kutuda çizilir, ekrandaki harita değişmez
  const w = anHafta()[AN.i], K = aKart(w), koyu = (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light")) === "dark", eski = AN.f, L = [];
  for (const f of Object.keys(AAD)) {
    const G = agor(w, f), g = ANOMALI.G[G], e = document.createElement("div"); e.style.cssText = "position:fixed;left:-2000px;top:0;width:390px"; e.innerHTML = `<div class="map amap" style="margin:0;aspect-ratio:${g.w}/${g.h}"><canvas></canvas><svg></svg></div><p>${K[f].h2 || esc(K[f].t)}</p>`;
    AN.f = f; e.insertAdjacentHTML("beforeend", `<div class="alej small">${aLejant(koyu, ANOMALI.erken(w) && (w.vade || 1), w.kar8)}</div>`); AN.f = eski; document.body.append(e);
    try { ANOMALI.ciz(e.querySelector("canvas"), e.querySelector("svg"), D.anomali, D.anomali.weeks.indexOf(w), f, G, koyu); const nd = [...e.querySelectorAll(".nd")];
      L.push(await INDIR.kart({ ...aBaslik(w, f, K[f]), metin: nd.length ? nd.map(metni) : [metni(e.querySelector("p"))], el: e.querySelector(".map"), lej: e.querySelector(".alej") })); } finally { e.remove(); }
  }
  return INDIR.birlestir(L);
}
const GORSEL = {
  hafta: () => { const w = anHafta()[AN.i], k = aKart(w)[AN.f], nd = [...$("aalt").querySelectorAll(".nd")]; $("asvg").querySelector("#aim").innerHTML = ""; return [`kar-${AAD[AN.f]}-${w.start}`, () => INDIR.kart({ ...aBaslik(w, AN.f, k), metin: nd.length ? nd.map(metni) : [metni($("aalt"))], el: $("amap"), lej: $("alej") })]; },
  dort: () => [`kar-haritalari-${anHafta()[AN.i].start}`, dortKart],
  radar: () => { const s = metni($("stamp").querySelector("b")), t = metni($("stamp")).slice(s.length).trim(); return [`radar-${s}`, () => INDIR.kart({ ust: "Marmara radarı, mm/saat", bas: `${s} ${t}`, metin: frames[fi] && frames[fi].u && ustAcik ? ["Çizgili yerlerde yağış havada, yere inmiyor görünüyor."] : [], el: $("rmap"), lej: $("skala"), alt: `radar görüntüsü ${saat(new Date(D.info.radar_time))}` })]; },
  kar: (b) => { const k = b.closest("#karharita"); return ["kar-haritasi", () => INDIR.kart({ ust: metni(k.querySelector("h2")), bas: metni(k.querySelector('.ktur [aria-pressed="true"]')), metin: [metni(k.querySelector(".kdamga"))], el: k.querySelector(".kmap"), lej: k.querySelector(".klej"), alt: metni(k.querySelector("h2")).startsWith("Örnek") ? "Tahmin değil: Şubat 2025 fırtınası" : D.hourly ? hesap(D.hourly.generated) : "" })]; },
  takip: () => ["takip-haritasi", () => INDIR.kart({ ust: "Takip haritası", bas: metni($("tbas")), metin: [metni($("tbas2"))], el: $("tharita"), lej: document.querySelector(".tlej"), alt: hesap(D.snow.generated) })],
  pay: () => ["soguk-uyeler", () => INDIR.kart({ ust: "İstanbul, 1500 metre", bas: "−8° altını gören üyelerin payı", metin: [metni($("dpoku"))], el: $("dpay"), kenar: 1, alt: hesap(D.diyagram.generated) })],
  diyagram: () => { const m = metni($("dmod").querySelector('[aria-pressed="true"]')); return [`diyagram-${m}`, () => INDIR.kart({ ust: "İstanbul diyagramı", bas: m === "Hepsi" ? "Bütün modeller" : `${m} modeli`, el: $("dciz"), lej: $("dlej"), kenar: 1, alt: hesap(D.diyagram.generated) })]; },
};
document.addEventListener("click", (e) => { const b = e.target.closest(".ind button"); if (!b) return; e.stopPropagation(); const [ad, uret] = GORSEL[b.dataset.n](b); INDIR.kaydet(ad, uret, b); });
$("gorsel").querySelector("button").onclick = () => $("gorsel").close();
INDIR.basla();
KARHARITA.kurulum({ $, esc, fmt, saat, pct, yas, buyuk, IKON, ilk: () => ilce });
dugme("oynat"); bolumSec("ozet"); goster(); simdi(); radar(); kar();
(async () => {
  const db = typeof claude === "undefined" ? null : await claude.use("db");
  const kapali = "Veri açılamadı. Uygulamayı Claude içinde, kendi hesabınla aç.";
  if (!db) { hata = kapali; durum(); return; }
  const M = { info: "radar/info", past: "radar/past", sim: "radar/sim", ust: "radar/ust", hourly: "forecast/hourly", snow: "forecast/snow", gozlem: "forecast/gozlem", anomali: "forecast/anomali", diyagram: "forecast/diyagram", florya: "forecast/florya", kh: "forecast/karharita", ayar: "meta/ayar", mr: "meta/radar", mk: "meta/kar" };
  const err = () => { hata = kapali; durum(); };
  SDB = db.doc("history/sessiz");
  SDB.onSnapshot((s) => { const v = s.exists ? s.data() : null; D.sessiz = v && Array.isArray(v.L) ? v.L.filter((x) => x && x.s && x.e) : []; if (D.snow) sistemler(); }, () => {});
  for (const [k, p] of Object.entries(M)) db.doc(p).onSnapshot((s) => { if (s.exists) yeni(k, s.data()); }, err);
  db.collection("radar_karne").orderBy("t", "desc").limit(300).onSnapshot((q) => yeni("rk", q.docs.map((x) => x.data())), () => { /* karne yoksa sekme yine çalışır */ });
  db.collection("kar_guncel").orderBy("t", "desc").limit(150).onSnapshot((q) => yeni("kg", q.docs.map((x) => x.data())), () => { /* güncelleme kaydı yoksa harita yine çalışır */ });
  db.collection("history").orderBy("date", "desc").limit(120).onSnapshot((q) => yeni("hist", q.docs.map((x) => x.data())), err);
})();
}
