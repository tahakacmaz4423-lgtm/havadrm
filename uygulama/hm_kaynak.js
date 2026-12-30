// Harita motoru (7L), veri kaynağı: harita verisini dosyadan ya da uygulama veritabanından aynı arayüzle okur. Çizim yapmaz.
//   src.gunler() → ["2026-12-30"]                    src.json("2026-12-30/katalog.json") → katalog, olgu, yz, yj, ye, senaryo
//   src.json("2026-12-30/07") → belgenin paket dizisi (katalogdaki [kare, belge, bayt, sıra])      src.sayac → {belge, bayt, istek, yeniden}
// Veritabanında her belge işaretin sürümünü taşır; taşımıyorsa kullanılmaz. İşaret değişmişse `yenilendi(işaret)` çağrılır ve bu kaynak kapanır: yarısı eski, yarısı yeni harita çizilmez.
const HMV = (() => {
  const C = typeof HMC !== "undefined" ? HMC : require("./hm_cekirdek.js");
  const AYNI = 4, SURE = 1e4, BELLEK = 8e6, bekle = (ms) => new Promise((r) => setTimeout(r, ms));      // aynı anda okuma, bir okumanın süresi (ms), bellekte tutulan belge metni (bayt)
  const hata = (kod, ek) => Object.assign(new Error(ek ? `${kod}: ${ek}` : kod), { kod });              // kod: yok, sure, surum, bozuk, kapali ya da veritabanının kendi kodu
  const sureli = (p, ms) => { let z; return Promise.race([p, new Promise((_, r) => { z = setTimeout(() => r(hata("sure")), ms); })]).finally(() => clearTimeout(z)); };
  // aynı anda en çok n iş; bekleyenler sırayla başlar
  const kuyruk = (n) => { let acik = 0; const S = [], bas = () => { while (acik < n && S.length) { const [f, r, x] = S.shift(); acik++; f().then(r, x).finally(() => { acik--; bas(); }); } }; return (f) => new Promise((r, x) => { S.push([f, r, x]); bas(); }); };
  // belge belleği: aynı belge aynı anda bir kez istenir; toplam bayt sınırı aşılınca en eski kullanılan bırakılır; hata bellekte kalmaz
  function bellek(sinir) {
    const M = new Map(); let top = 0; const at = (k) => { const e = M.get(k); if (e) { top -= e.b; M.delete(k); } };
    return { al(k, yap) { let e = M.get(k); if (e) { M.delete(k); M.set(k, e); return e.p; } e = { b: 0, p: null }; M.set(k, e); e.p = yap((b) => { if (M.get(k) !== e) return; e.b = b; top += b; for (const a of M.keys()) { if (top <= sinir || a === k) break; if (M.get(a).b) at(a); } }); e.p.catch(() => { if (M.get(k) === e) at(k); }); return e.p; }, bosalt() { M.clear(); top = 0; }, get bayt() { return top; } };
  }
  const gecici = (e) => !e || !["yok", "surum", "bozuk", "kapali", "resource_exhausted", "permission_denied", "invalid_argument"].includes(e.kod || e.code);
  // bir okuma, geçici hatada kısa rastgele bekleyişten sonra bir kez daha
  const ikiKez = async (f, sayac, ara) => { try { return await f(); } catch (e) { if (!gecici(e)) throw e; sayac.yeniden++; await bekle(ara * (0.5 + Math.random())); return f(); } };
  const ayar = (s = {}) => ({ sure: SURE, bellek: BELLEK, ara: 1000, ...s });

  function dosya(kok, sec) {
    const A = ayar(sec), sayac = { belge: 0, bayt: 0, istek: 0, yeniden: 0 }, B = bellek(A.bellek), sira = kuyruk(AYNI);
    const json = (yol) => B.al(yol, (boy) => sira(() => ikiKez(async () => { sayac.istek++; const c = new AbortController(), s = await sureli((async () => { const r = await fetch(kok + yol, { signal: c.signal }); if (!r.ok) throw hata(r.status < 500 ? "yok" : "sunucu", yol); return r.text(); })(), A.sure).catch((e) => { c.abort(); throw e; }); let j; try { j = JSON.parse(s); } catch { throw hata("bozuk", yol); } sayac.belge++; sayac.bayt += s.length; boy(s.length); return j; }, sayac, A.ara)));
    return { json, gunler: () => json("gunler.json"), sayac, bosalt: B.bosalt };
  }

  // işaret: gunluk35/isaret belgesinin içeriği. sec: {yol, yenilendi(yeniIsaret), sure, bellek}
  const gecerli = (i) => !!i && i.sema === 1 && typeof i.gun === "string" && typeof i.surum === "string" && typeof i.taban === "string" && !!i.meta && Array.isArray(i.meta.katalog) && i.meta.katalog.length > 0;
  function depo(db, isaret, sec) {
    if (!gecerli(isaret)) return null; const A = ayar(sec), sayac = { belge: 0, bayt: 0, istek: 0, yeniden: 0 }, B = bellek(A.bellek), sira = kuyruk(AYNI), isYol = A.yol || "gunluk35/isaret"; let kapali = false, bak = null;
    const al = async (yol) => { sayac.istek++; const s = await sureli(Promise.resolve(db.doc(yol).get()), A.sure); return { x: s.exists ? s.data() : null, eski: !!(s.metadata && s.metadata.fromCache) }; };
    // sürüm tutmadı ya da belge yok: işarete yeniden bakılır; değişmişse bu kaynak kapanır
    const isarete = () => (bak ||= (async () => { const { x } = await sira(() => ikiKez(() => al(isYol), sayac, A.ara)); if (gecerli(x) && x.surum !== isaret.surum) { kapali = true; B.bosalt(); if (A.yenilendi) A.yenilendi(x); } })().finally(() => { bak = null; }));
    const uygun = (x) => !!x && x.sema === 1 && x.surum === isaret.surum;
    const oku = (no) => B.al(no, async (boy) => {
      if (kapali) throw hata("kapali"); const yol = isaret.taban + no; let { x, eski } = await sira(() => ikiKez(() => al(yol), sayac, A.ara));
      if (!uygun(x)) { sayac.yeniden++; if (eski) await bekle(A.ara * (0.5 + Math.random())); ({ x } = await sira(() => al(yol))); }                                                 // önbellekteki eski kopya olabilir
      if (!uygun(x)) { await isarete().catch(() => {}); throw hata(kapali ? "kapali" : x ? "surum" : "yok", yol); }
      const b = x.z ? x.z.length : (Array.isArray(x.L) ? x.L : []).reduce((t, p) => t + ((p && p.v && p.v.length) || 0) + 60, 0); sayac.belge++; sayac.bayt += b; boy(b); return x;
    });
    async function meta(ad) { const L = isaret.meta[ad]; if (!Array.isArray(L) || !L.length) throw hata("yok", ad); const P = await Promise.all(L.map(oku)); if (P.some((p) => typeof p.z !== "string")) throw hata("bozuk", ad); try { return JSON.parse(new TextDecoder().decode(await C.inflate(C.b85(P.map((p) => p.z).join(""))))); } catch { throw hata("bozuk", ad); } }
    async function json(yol) {
      if (yol === "gunler.json") return [isaret.gun]; const i = yol.indexOf("/"), ad = yol.slice(i + 1); if (i < 0 || yol.slice(0, i) !== isaret.gun) throw hata("yok", yol); if (kapali) throw hata("kapali");
      if (/\.json$/.test(ad)) return meta(ad.slice(0, -5)); const x = await oku(ad); if (!Array.isArray(x.L)) throw hata("bozuk", yol); return x.L;
    }
    return { json, gunler: async () => [isaret.gun], sayac, isaret, bosalt: B.bosalt, get kapali() { return kapali; } };
  }
  return { dosya, depo, gecerli };
})();
if (typeof module !== "undefined") module.exports = HMV;
