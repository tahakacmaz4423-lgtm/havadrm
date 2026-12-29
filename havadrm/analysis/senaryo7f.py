"""7F: üyelerden sistem ve senaryo. Ağ, saat, karar yok; girdi `alan7f` kaydıdır.

Sistem: bir model ailesinde art arda en az iki gün, Balkanlar'da soğuğu ya da Türkiye–Balkan üzerinde alçak yüksekliği (≥ 1 sd, `systems` günlük göstergeleri) gösteren üyelerin
payı 1991–2020 sıklığını az üyeden doğan oynamanın iki katından çok aşıyorsa vardır. Ölçülemeyen üye "gösteriyor" sayılmaz. Hiçbir dönem ölçütü geçmiyorsa sistem yoktur ve
senaryo kurulmaz. 35 gün, iki gösterge ve iki aile arandığı için rastlantıyla da kısa bir dönem çıkabilir.

Senaryo: önce üyelerin kendiliğinden ayrı kümeler oluşturup oluşturmadığına bakılır (`kumeler`). Üye, soğuğun o üyede ölçülen yoluna göre tek gruba girer; hiçbir tanıma uymayan
üye "adlandırılmayan"da kalır. Grup ancak bir ailenin en az onda birinde ve en az üç üyede varsa senaryo olur; olmayanlar sayılıp bırakılır. Üye payı olasılık değildir.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage

from . import akis, alan7f as al, analiz35 as a, sentez35, systems

SD_T = systems.coefficients()["daily"]["index"]["balkan"]["sd"]          # °C: Balkan göstergesinin günlük oynaması; "soğuk" en az bunun kadar normalin altıdır
EN_AZ = 3                                                                 # üye
ARA = 1                                                                   # gün: bundan kısa kesinti sistemi bölmez
GIRIS = 5                                                                 # gün: girişin incelendiği süre (ilk gün dahil); bir gün önce başlar
SENARYO_UFUK = 17                                                         # gün: bundan sonra başlayan döneme üye senaryosu kurulmaz
SIKLON_AYRIK = 5.0                                                        # hPa: Akdeniz alçağının 11°'lik halkadan ayrıklığı; yalnız ad verirken kullanılır, sınanmadı
SIKLON_YER = (30, 43, 10, 37)
GOSTERGE = {"balkan": "Balkanlar'da 850 hPa soğuğu", "oluk": "Türkiye–Balkan üzerinde alçak 500 hPa yüksekliği"}
KISA = {"gefs": "GEFS", "ifs": "ECMWF"}

TUR = {
    "balkan": "Balkanlar üzerinden soğuk giriş",
    "karadeniz": "Karadeniz üzerinden kuzeyli soğuk giriş",
    "balkan_siklon": "Balkanlar üzerinden soğuk giriş, Akdeniz siklonuyla etkileşim",
    "karadeniz_siklon": "Karadeniz üzerinden kuzeyli soğuk giriş, Akdeniz siklonuyla etkileşim",
    "bati": "Batı Avrupa ya da İtalya'ya kayan sistem",
    "dogu": "Doğuya, Kafkasya'ya kayan sistem",
    "yuksek": "Yüksek basınç nedeniyle zayıflayan sistem",
    "kuzeyde": "Balkanlar'da kalan, Marmara'ya ulaşmayan soğuk",
    "zonal": "Ilık ve zonal akışın sürmesi",
    "diger": "Adlandırılmayan düzen",
}
GIREN = ("balkan", "karadeniz", "balkan_siklon", "karadeniz_siklon")
_ix = lambda K, ad: {g: i for i, g in enumerate(K["bilgi"]["urun"][ad]["gun"])}
aileler = lambda K: [ad for ad in al.AILE if ad in K["bilgi"]["urun"]]


# --- alan okuma ----------------------------------------------------------------------------------------

def bolge(K: dict, ad: str, f: str) -> np.ndarray:
    """[üye, gün, enlem, boylam] sapma: z m, t °C, p hPa; eksik NaN."""
    x = K[f"{ad}_{f}"].astype(float)
    return np.where(x == -32768, np.nan, x) / {"z": 1, "t": 10, "p": 10}[f]


def yerde(x: np.ndarray, la: float, lo: float) -> np.ndarray:
    """5° bölge ızgarasında iki doğrusal ara değer."""
    y, w = (al.LA[0] - la) / 5, (lo - al.LO[0]) / 5
    j, i = min(int(y), len(al.LA) - 2), min(int(w), len(al.LO) - 2)
    u, v = y - j, w - i
    return (1 - u) * ((1 - v) * x[..., j, i] + v * x[..., j, i + 1]) + u * ((1 - v) * x[..., j + 1, i] + v * x[..., j + 1, i + 1])


def gostergeler(K: dict, ad: str) -> dict[str, np.ndarray]:
    """{gösterge: [üye, gün] soğuk ve alçak artı, sd}: `systems.analyse` ile aynı işlem (üç gün ortalama, GEFS'in ölçülmüş kayması çıkarılır)."""
    D, B = systems.coefficients()["daily"], K["bilgi"]["urun"][ad]
    out = {}
    for k in GOSTERGE:
        x = -K[f"{ad}_isaret"][:, :, al.ISARET.index(k)].astype(float)
        z = systems._smooth(x.T, D["smooth"]).T / D["index"][k]["sd"]
        if kay := systems.DRIFT.get(al.MODEL[ad], {}).get(k):
            z = z - np.interp([(a.g(d) - a.g(K["bilgi"]["gun"])).days for d in B["gun"]], systems.DRIFT_LEAD, kay)
        out[k] = z
    return out


# --- sistem --------------------------------------------------------------------------------------------

def sinir(f: float, n: int) -> float:
    return f + sentez35.HATA_KAT * (f * (1 - f) / n) ** .5


def paylar(K: dict) -> dict:
    """{aile: {gün: {gösterge: [gösteren, geçerli, üye], "var": ölçütü geçen göstergeler}}}; bugünden önceki günler yazılmaz. Pay ölçülen üyeyedir: eksik üye "göstermiyor" sayılmaz."""
    D, bugun = systems.coefficients()["daily"]["index"], K["bilgi"]["gun"]
    out = {}
    for ad in aileler(K):
        Z, n = gostergeler(K, ad), len(K["bilgi"]["urun"][ad]["uye"])
        out[ad] = {}
        for g, i in _ix(K, ad).items():
            if g < bugun:
                continue
            r = {k: [int((z[:, i] >= 1).sum()), int(np.isfinite(z[:, i]).sum()), n] for k, z in Z.items()}
            if min(v[1] for v in r.values()) < n / 2:          # çoğu üyesi ölçülemeyen gün ölçülmemiş sayılır, "göstermiyor" değil
                continue
            out[ad][g] = r | {"var": [k for k, (x, m, _) in r.items() if x / m >= sinir(D[k]["freq"], m)]}
    return out


def _diziler(G: list[str], ara: int) -> list[list[str]]:
    out = []
    for g in sorted(G):
        if out and (a.g(g) - a.g(out[-1][-1])).days <= ara + 1:
            out[-1].append(g)
        else:
            out.append([g])
    return out


def sistemler(K: dict, P: dict | None = None) -> list[dict]:
    """[{ilk, son, zirve, aileler: {aile: gösteriyor | göstermiyor | ölçemiyor}, gunler}]. Dönem, ölçütü en az iki gün art arda geçen ailelerin günlerinden kurulur."""
    P = P or paylar(K)
    gun = {ad: {g for L in _diziler([g for g, r in X.items() if r["var"]], 0) if len(L) >= 2 for g in L} for ad, X in P.items()}
    out = []
    for L in _diziler(sorted(set().union(*gun.values())), ARA):
        ilk, son = L[0], L[-1]
        A = {}
        for ad, X in P.items():
            var = [g for g in a.gunler(ilk, son) if g in X]
            A[ad] = {"hal": "gösteriyor" if gun[ad] & set(L) else "ölçemiyor" if len(var) < 2 else "göstermiyor", "gun": sorted(gun[ad] & set(L)), "olculen": [len(var), len(a.gunler(ilk, son))]}
        ort = lambda g: np.mean([max(X[g][k][0] / X[g][k][1] for k in GOSTERGE) for X in P.values() if g in X])
        z = max(L, key=lambda g: (ort(g), -a.g(g).toordinal()))
        out.append({"ilk": ilk, "son": son, "zirve": z, "aileler": A, "gosterge": sorted({k for ad in P for g in L if g in P[ad] for k in P[ad][g]["var"]}),
                    "vade": [(a.g(x) - a.g(K["bilgi"]["gun"])).days for x in (ilk, son)]})
    return out


def desen(K: dict, ilk: str, son: str) -> list[int] | None:
    """Dönemin aile dengeli ortalama sapması (850 hPa sıcaklığı ile 500 hPa yüksekliği, kendi büyüklüğüne bölünmüş, yüzde): ertesi günkü eşleştirmenin desen karşılaştırması."""
    R = []
    for f in "tz":
        L = [np.nanmean(bolge(K, ad, f)[:, i], (0, 1)) for ad in aileler(K) if (i := [j for g, j in _ix(K, ad).items() if ilk <= g <= son and j < K[f"{ad}_{f}"].shape[1]])]
        if not L:
            return None
        x = np.mean(L, 0)
        R.append(x / max(np.sqrt((x ** 2).mean()), 1e-6))
    return [int(round(100 * v)) for v in np.concatenate([r[:, ::1].ravel() for r in R])]


# --- kendiliğinden kümelenme var mı ----------------------------------------------------------------------

def kumeler(K: dict, ilk: str, son: str, sinama: int = 100) -> dict:
    """Üyelerin gelişimi (günlük sıcaklık ve yükseklik sapması) ayrı kümelere ayrılıyor mu? Ward kümelemesinin açıkladığı pay, aynı bileşen büyüklüğünde tek parça (normal dağılmış)
    yapay topluluklarla karşılaştırılır. Tohum sabittir. Ayrılmıyorsa senaryolar sürekli bir dağılımın bölümleridir ve sınırları keskin değildir."""
    AD = [ad for ad in aileler(K)]
    ort = [g for g in a.gunler(ilk, son) if all(g in _ix(K, ad) and _ix(K, ad)[g] < K[f"{ad}_t"].shape[1] for ad in AD)]
    if len(ort) < 3:
        AD, ort = ["gefs"], [g for g in a.gunler(ilk, son) if "gefs" in AD and _ix(K, "gefs").get(g, 99) < K["gefs_t"].shape[1]]
    if len(ort) < 3:
        return {"neden": "yeterli gün yok"}
    w = np.sqrt(np.cos(np.radians(al.LA)))[:, None]
    X = []
    for f in "tz":
        x = np.concatenate([(bolge(K, ad, f)[:, [_ix(K, ad)[g] for g in ort]] * w).reshape(len(K[f"{ad}_t"]), -1) for ad in AD])
        x = x[np.isfinite(x).all(1)] if not np.isfinite(x).all() else x
        x = x - x.mean(0)
        X.append(x / np.sqrt((x ** 2).mean()))
    if len(X[0]) != len(X[1]) or len(X[0]) < 20:
        return {"neden": "eksik üye çok"}
    u, s, _ = np.linalg.svd(np.concatenate(X, 1), full_matrices=False)
    n = int(np.searchsorted((s ** 2).cumsum() / (s ** 2).sum(), .8)) + 1
    Y = u[:, :n] * s[:n]

    def aciklanan(Y, k):
        l = fcluster(linkage(Y, "ward"), k, "maxclust")
        return 1 - sum(((Y[l == c] - Y[l == c].mean(0)) ** 2).sum() for c in set(l)) / ((Y - Y.mean(0)) ** 2).sum()
    rng = np.random.default_rng(7)
    R = [rng.standard_normal(Y.shape) * Y.std(0) for _ in range(sinama)]
    T = {k: (aciklanan(Y, k), float(np.percentile([aciklanan(y, k) for y in R], 95))) for k in (2, 3, 4)}
    return {"neden": "", "gun": [ort[0], ort[-1]], "aile": AD, "uye": len(Y), "deneme": {k: [round(x, 3), round(y, 3)] for k, (x, y) in T.items()}, "ayri": bool(any(x > y for x, y in T.values()))}


# --- üyenin yolu -----------------------------------------------------------------------------------------

def uye_yolu(t: np.ndarray, z: np.ndarray, p: np.ndarray, iz: np.ndarray, siklon: np.ndarray) -> dict:
    """Tek üyenin dönemi (günler ilk eksen) → {tur, varis: sıra ya da None, cekirdek: [enlem, boylam, °C] en soğuk an, ...}. Sınırlar yere bakar, İstanbul'daki kar sonucuna bakmaz.

    Varış: İstanbul üzerinde 850 hPa sapması ≤ −1 sd olan ilk gün. Yol: varış gününde (okunamıyorsa bir gün önce) İstanbul'a gelen akış çizgisi 400 km geride nerede: 28° doğunun
    doğusu ve 41,5° kuzeyin kuzeyi Karadeniz, batısı ve 39° kuzeyin kuzeyi Balkanlar. Ulaşmayan soğuğun yeri: 40–45° kuzeyde en soğuk noktanın boylamı."""
    if not (np.isfinite(t).all() and np.isfinite(z).all() and np.isfinite(p).all()):
        return {"tur": None}
    ist = yerde(t, *al.IST)
    S = [j for j, la in enumerate(al.LA) if 40 <= la <= 45]
    dogu = np.flatnonzero(al.LO >= 0)
    c = t[:, S][:, :, dogu]
    d, j, i = np.unravel_index(c.argmin(), c.shape)
    r = {"en_soguk": float(ist.min()), "cekirdek": [float(al.LA[S[j]]), float(al.LO[dogu[i]]), float(c.min())], "z": float(yerde(z, *al.IST).mean()), "p": float(yerde(p, *al.IST).mean()), "varis": None, "iz": None, "siklon": False}
    v = np.flatnonzero(ist <= -SD_T)
    if len(v):
        k = int(v[0])
        q = next((iz[n, 0] for n in (k, max(k - 1, 0)) if np.isfinite(iz[n, 0]).all()), None)
        y = siklon[max(k - 1, 0):k + 2].reshape(-1, 4)
        g, u, b, e = SIKLON_YER
        s = bool(np.any((y[:, 0] >= g) & (y[:, 0] <= u) & (y[:, 1] >= b) & (y[:, 1] <= e) & (y[:, 3] >= SIKLON_AYRIK)))
        yol = None if q is None else "karadeniz" if q[1] >= 28 and q[0] > 41.5 else "balkan" if q[1] < 28 and q[0] >= 39 else None
        return r | {"tur": yol or "diger", "varis": k, "iz": None if q is None else [float(x) for x in q], "iz800": next(([float(y) for y in iz[n, 1]] for n in (k, max(k - 1, 0)) if np.isfinite(iz[n]).all()), None), "siklon": bool(yol and s)}
    if c.min() <= -SD_T:
        lo = r["cekirdek"][1]
        return r | {"tur": "bati" if lo < 17.5 else "dogu" if lo > 37.5 else "yuksek" if r["z"] > 0 and r["p"] > 0 else "kuzeyde"}
    if r["z"] > 0 and r["p"] > 0:
        return r | {"tur": "yuksek"}
    bati = np.nanmean(iz[:, 0, 1] < al.IST[1] - 2) if np.isfinite(iz[:, 0, 1]).any() else 0
    return r | {"tur": "zonal" if bati > .5 and ist.mean() >= 0 else "diger"}


def donemler(K: dict, s: dict) -> list[dict]:
    """Sistemin incelenen parçaları: giriş (bir gün öncesiyle), sonra varsa devam. 17. günden sonrası senaryoya girmez.

    Devamın sonu, orada en az üç gün ölçebilen her ailenin kapsadığı son güne çekilir; aradan çıkan günler `kalan`da yazılır."""
    bugun = K["bilgi"]["gun"]
    son = min(s["son"], a.kaydir(bugun, SENARYO_UFUK))
    if s["vade"][0] > SENARYO_UFUK:
        return []
    b = a.kaydir(s["ilk"], -1)
    e = min(max(son, a.kaydir(s["ilk"], 2)), a.kaydir(s["ilk"], GIRIS - 1))
    b = max(b, min(K["bilgi"]["urun"][ad]["gun"][0] for ad in aileler(K)), a.kaydir(bugun, -1))
    L = [{"k": "giriş", "ilk": b, "son": e}]
    if (a.g(son) - a.g(e)).days >= 3:
        b2, e2 = a.kaydir(e, 1), min(son, a.kaydir(e, 7))
        uc = [min(e2, K["bilgi"]["urun"][ad]["gun"][min(K[f"{ad}_t"].shape[1], len(_ix(K, ad))) - 1]) for ad in aileler(K)]
        e3 = min([u for u in uc if u >= a.kaydir(b2, 2)], default=e2)
        L.append({"k": "devam", "ilk": b2, "son": e3, "kalan": [a.kaydir(e3, 1), s["son"]] if e3 < s["son"] else None})
    return L


def gruplar(K: dict, ilk: str, son: str) -> dict:
    """{aile: {"n", "gun", "uye": {üye numarası: yol}, "tur": {tür: [üye]}, "eksik": [üye]}}; dönemi bütün günleriyle kapsamayan aile {"neden"}."""
    out = {}
    for ad in aileler(K):
        ix = [_ix(K, ad).get(g, 999) for g in a.gunler(ilk, son)]
        if max(ix) >= K[f"{ad}_t"].shape[1]:
            out[ad] = {"neden": f"koşu bu dönemi bütünüyle kapsamıyor (son gün {a._tarih(K['bilgi']['urun'][ad]['gun'][min(K[f'{ad}_t'].shape[1], len(_ix(K, ad))) - 1])})"}
            continue
        T, Z, P = (bolge(K, ad, f)[:, ix] for f in "tzp")
        no = K["bilgi"]["urun"][ad]["uye"]
        U = {m: uye_yolu(T[i], Z[i], P[i], K[f"{ad}_iz"][i, ix], K[f"{ad}_siklon"][i, ix]) for i, m in enumerate(no)}
        G: dict[str, list] = {}
        for y in ("balkan", "karadeniz"):                     # siklonlu ve siklonsuz üyeler ancak ikisi de yeterince varsa ayrı senaryo olur
            L = [m for m, u in U.items() if u["tur"] == y]
            c = [m for m in L if U[m]["siklon"]]
            G[y] = L
            G[y + "_siklon"] = c
        for m, u in U.items():
            if u["tur"] and u["tur"] not in ("balkan", "karadeniz"):
                G.setdefault(u["tur"], []).append(m)
        out[ad] = {"n": len(no), "gun": a.gunler(ilk, son), "uye": U, "tur": G, "eksik": [m for m, u in U.items() if not u["tur"]]}
    var = {ad: r for ad, r in out.items() if "neden" not in r}
    yeter = lambda L, r: len(L) >= max(EN_AZ, a.FARK * r["n"])
    for y in ("balkan", "karadeniz"):
        c = {ad: r["tur"].pop(y + "_siklon") for ad, r in var.items()}
        if any(yeter(c[ad], r) for ad, r in var.items()) and any(yeter(set(r["tur"][y]) - set(c[ad]), r) for ad, r in var.items()):
            for ad, r in var.items():
                r["tur"][y], r["tur"][y + "_siklon"] = [m for m in r["tur"][y] if m not in c[ad]], c[ad]
    for r in var.values():
        r["tur"] = {t: L for t, L in r["tur"].items() if L}
    return out


def senaryolar(R: dict) -> tuple[list[dict], dict[str, dict[str, int]], str]:
    """(senaryolar büyükten küçüğe, küçük gruplar, ana senaryo neden seçildi/seçilmedi). Sıra, ailelerin paylarının eşit ağırlıklı ortalamasıdır; üyeler toplanmaz."""
    V = {ad: r for ad, r in R.items() if "neden" not in r}
    T = sorted({t for r in V.values() for t in r["tur"]})
    say = {t: {ad: [len(r["tur"].get(t, [])), r["n"], len(r["eksik"])] for ad, r in V.items()} for t in T}
    ort = lambda t: float(np.mean([x / n for x, n, _ in say[t].values()]))
    buyuk = [t for t in T if any(x >= max(EN_AZ, a.FARK * n) for x, n, _ in say[t].values())]
    L = [{"tur": t, "ad": TUR[t], "uye": say[t], "pay": round(ort(t), 3)} for t in sorted(buyuk, key=ort, reverse=True)]
    kucuk = {t: {ad: x[0] for ad, x in say[t].items()} for t in T if t not in buyuk}
    if not L:
        return L, kucuk, "hiçbir grup senaryo sayılacak büyüklükte değil"
    if len(L) == 1:
        return L, kucuk, "tek senaryo"
    one = {ad: max(L, key=lambda s: s["uye"][ad][0])["tur"] for ad in V}
    fark = [ad for ad in V if L[0]["uye"][ad][0] / V[ad]["n"] - L[1]["uye"][ad][0] / V[ad]["n"] >= max(a.FARK, sentez35.HATA_KAT * ((L[0]["uye"][ad][0] + L[1]["uye"][ad][0]) / V[ad]["n"] ** 2) ** .5)]
    if len(set(one.values())) > 1:
        return L, kucuk, "ayrı"
    return L, kucuk, "önde" if fark else "yakın"


# --- senaryonun gelişimi, gerekçesi ------------------------------------------------------------------------

def _sec(K: dict, ad: str, no: list[int]) -> list[int]:
    U = K["bilgi"]["urun"][ad]["uye"]
    return [U.index(m) for m in no]


def gelisim(K: dict, R: dict, tur: str, ilk: str, son: str) -> dict:
    """Grubun gün gün izi, aile aile: oluk ekseni, soğuk çekirdek, Akdeniz alçağı, bölgelerin sıcaklık sapması. Ortancalar yalnız ölçülebilen üyelerden, sayısıyla."""
    out = {}
    for ad, r in R.items():
        if "neden" in r or not r["tur"].get(tur):
            continue
        s = _sec(K, ad, r["tur"][tur])
        T = np.nanmean(bolge(K, ad, "t")[s], 0)
        satir = []
        for g in a.gunler(ilk, son):
            i = _ix(K, ad)[g]
            S = [j for j, la in enumerate(al.LA) if 40 <= la <= 50]
            dogu = np.flatnonzero(al.LO >= 0)
            c = T[i][S][:, dogu]
            j, k = np.unravel_index(c.argmin(), c.shape)
            ek, sk = K[f"{ad}_eksen"][s, i, 0], K[f"{ad}_siklon"][s, i, 0]
            q = sk[(sk[:, 3] >= SIKLON_AYRIK) & (sk[:, 0] <= SIKLON_YER[1])]
            med = lambda x: None if not len(x := x[np.isfinite(x)]) else round(float(np.median(x)), 1)
            satir.append({"gun": g, "cekirdek": [float(al.LA[S[j]]), float(al.LO[dogu[k]]), round(float(c.min()), 1)], "yer": akis.yer(float(al.LA[S[j]]), float(al.LO[dogu[k]])),
                          "oluk": med(ek), "oluk_n": int(np.isfinite(ek).sum()), "siklon": [med(q[:, 0]), med(q[:, 1]), med(q[:, 2])] if len(q) else None, "siklon_n": len(q),
                          "t": {b: round(float(yerde(T[i], *x)), 1) for b, x in BOLGELER.items()}})
        out[ad] = {"n": len(s), "gun": satir}
    return out


BOLGELER = {"Marmara": (41, 29), "Orta Anadolu": (39.5, 34), "Doğu Anadolu": (39.5, 41), "Akdeniz kıyısı": (36.5, 32)}
# üyeler arasında karşılaştırılan öncüler: ad → (açıklama, birim, artınca ne demek)
ONCU = {"tm_avrupa": ("10° batı–40° doğu arasında blokaj", "üye payı"), "sirt": ("Britanya–Norveç üzerinde 500 hPa yüksekliği", "m"), "blok": ("İskandinavya üzerinde 500 hPa yüksekliği", "m"),
        "ural": ("Ural üzerinde 500 hPa yüksekliği", "m"), "gronland": ("Grönland üzerinde 500 hPa yüksekliği", "m"), "rusya": ("Batı Rusya'da 850 hPa sıcaklığı", "°C"),
        "izlanda": ("İzlanda çevresinde deniz seviyesi basıncı", "hPa"), "azor": ("Azorlar çevresinde deniz seviyesi basıncı", "hPa"), "sibirya": ("Sibirya'da deniz seviyesi basıncı", "hPa")}


def oncu(K: dict, ad: str, k: str) -> np.ndarray:
    return K[f"{ad}_tm"][:, :, 1].astype(float) if k == "tm_avrupa" else K[f"{ad}_isaret"][:, :, al.ISARET.index(k)].astype(float)


def jet_kuzey(K: dict, ad: str) -> np.ndarray:
    """[üye, gün]: jet vekili 50° kuzeyde ya da kuzeyinde mi (1/0). Ortanca enlem kullanılmaz: jet çoğu zaman iki kollu, ortası boştur."""
    x = K[f"{ad}_jet"][:, :, 0].astype(float)
    return np.where(np.isfinite(x), (x >= 50).astype(float), np.nan)


def gerekce(K: dict, R: dict, tur: str, ilk: str) -> dict[str, dict]:
    """Grubun öteki üyelerden farkı, dönemin ilk iki gününde (soğuk gelmeden önceki düzen): {öncü: {aile: {fark, hata, grup, oteki, n}}}; yalnız farkı hatasının iki katını geçenler.

    Dokuz öncü bakıldığı için bir bölümü rastlantıyla çıkabilir; iki ailede aynı yönde çıkan ayrıca işaretlenir. Birlikte görülmedir, neden değildir."""
    out: dict[str, dict] = {}
    G = a.gunler(a.kaydir(ilk, -1), a.kaydir(ilk, 1))
    for ad, r in R.items():
        if "neden" in r or not r["tur"].get(tur):
            continue
        s = _sec(K, ad, r["tur"][tur])
        o = [i for i in range(r["n"]) if i not in s]
        ix = [_ix(K, ad)[g] for g in G if g in _ix(K, ad)]
        if len(s) < EN_AZ or len(o) < EN_AZ or not ix:
            continue
        for k in ONCU:
            x = np.nanmean(oncu(K, ad, k)[:, ix], 1)
            f, h = x[s].mean() - x[o].mean(), (x[s].var(ddof=1) / len(s) + x[o].var(ddof=1) / len(o)) ** .5
            if h > 0 and abs(f) >= sentez35.HATA_KAT * h:
                out.setdefault(k, {})[ad] = {"fark": round(float(f), 2), "hata": round(float(h), 2), "grup": round(float(x[s].mean()), 2), "oteki": round(float(x[o].mean()), 2), "n": [len(s), len(o)]}
    iki = lambda q: len(q) == 2 and len({v["fark"] > 0 for v in q.values()}) == 1
    return dict(sorted(((k, v | {"_iki": iki(v)}) for k, v in out.items()), key=lambda x: (not x[1]["_iki"], -max(abs(v["fark"]) / v["hata"] for q, v in x[1].items() if q != "_iki"))))


def ayiran(K: dict, R: dict, t1: str, t2: str, ilk: str) -> dict[str, dict]:
    """İki senaryoyu aynı aile içinde ayıran öncüler; `gerekce` ile aynı ölçü, karşı taraf öteki senaryonun üyeleridir."""
    Q = {}
    for ad, r in R.items():
        if "neden" not in r and r["tur"].get(t1) and r["tur"].get(t2):
            U = r["tur"][t1] + r["tur"][t2]
            K2 = {f"{ad}_{f}": K[f"{ad}_{f}"][_sec(K, ad, U)] for f in ("tm", "isaret")} | {"bilgi": {"gun": K["bilgi"]["gun"], "urun": {ad: K["bilgi"]["urun"][ad] | {"uye": U}}}}
            for k, v in gerekce(K2, {ad: r | {"n": len(U)}}, t1, ilk).items():
                Q.setdefault(k, {})[ad] = v[ad]
    return {k: v | {"_iki": len(v) == 2 and len({x["fark"] > 0 for x in v.values()}) == 1} for k, v in Q.items()}


def yerel(G: dict | None, K: dict, R: dict, tur: str, ilk: str, son: str) -> dict:
    """Grubun üyelerinde İstanbul sonucu, dönemin en az bir gününde: {aile: {"kar": [gösteren, göstermeyen, bilinmeyen], ...} ya da {"neden"}}. Yalnız aynı koşu ve aynı üye numarasıyla (`dallar35`)."""
    from . import dallar35
    out = {}
    for ad, r in R.items():
        if "neden" in r or not r["tur"].get(tur):
            continue
        kod = {"gefs": "gefs16", "ifs": "ifs_ens"}[ad]
        kosu = K["bilgi"]["urun"][ad]["kosu"]
        S = set(r["tur"][tur])
        Y = [dallar35._yerel(G or {}, kod, g, kosu)[0] for g in a.gunler(ilk, son)]
        if not all(Y):
            var = sum(map(bool, Y))
            out[ad] = {"neden": f"bu koşunun İstanbul satırları {len(Y)} günün {var} gününde kayıtlı; üye bağı kurulmadı" if G else "o sabahın İstanbul girdisi yok"}
            continue
        out[ad] = {}
        for k in ("kar", "merkez", "yagis", "soguma"):
            if all(k in y for y in Y):
                e = set().union(*(y[k][0] for y in Y)) & S
                h = set.intersection(*(set(y[k][1]) for y in Y)) & S
                out[ad][k] = [len(e), len(h), len(S) - len(e) - len(h)]
    return out
