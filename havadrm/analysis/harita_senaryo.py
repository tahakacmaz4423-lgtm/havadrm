"""Senaryo haritaları: 7G'nin üye–senaryo atamasından senaryo ortalaması, temsilî üye, soğuk rezerv, soğuğun yolu ve basınç merkezleri; modeller ve günler arası fark. Ağ, saat, dosya yok.

Alanlar 1° düğümlerdedir ("harita" ızgarası: 85–15° kuzey, 90° batı–75° doğu; 20° kuzeyin güneyi inmez, NaN'dır), [üye, gün, enlem, boylam], 00 UTC; °C, hPa, m.
Ortalama yalnız o senaryodaki üyelerdendir; karşıt senaryolar tek haritada birleştirilmez. Ağırlık motorunkidir (`senaryo7g.denk`): kurum içinde ürünler, sonra kurumlar eşit.
Ortalama alanda merkezler gerçek üyelerdekinden sönüktür; bu yüzden her senaryonun yanında ortalamaya en yakın gerçek üye de verilir.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import label, maximum_filter

from . import akis, anomali, fizik7g as f, harita_alan as ha, senaryo7g as sn

ALAN = ("msl", "z500", "t850")
LA, LO = np.arange(85.0, 14.9, -1.0), np.arange(-90.0, 75.1, 1.0)
GUNEY_SATIR = int((LA >= 20).sum())                                       # inen satırlar
SOGUK = -4.3                                                              # °C: motorun soğuk eşiği (`fizik7g.SD`, 4,289) bir haneye yuvarlanmış
YAKIN = ((30.0, 65.0), (-10.0, 50.0))                                     # temsilî üyenin karşılaştırıldığı Avrupa–Türkiye kutusu
REZERV = ((36.0, 75.0), (-30.0, 75.0))                                    # rezervin merkezinin aranacağı kutu: güneydeki (Libya, İran) soğuk alanlar bölgeyi beslemez
REZERV_KM, REZERV_EN_AZ = 1500.0, 1e5                                     # km: uzaklık ağırlığının ölçeği; km²: bundan küçük soğuk alan rezerv sayılmaz
SAAT = tuple(range(6, 49, 6))
REZERV_BAG = 1800.0                                                       # km/gün: ertesi ya da önceki gün bu kadar yakında devamı olmayan uzak soğuk alan rezerv sayılmaz
UZAK_REZERV = 2500.0                                                      # km: İstanbul'a hiç bundan çok yaklaşmayan soğuk alan bölgeyi beslemez, not düşülür
MERKEZ_KM = 750.0
MERKEZ_KUTU = ((28.0, 75.0), (-65.0, 70.0))
BELIRGIN = 1.0                                                            # hPa: merkezi çeviren en geniş kapalı eğrinin farkı (`harita_alan.merkezler`)
YUKSEK = {"msl": 800.0, "t850": 1200.0}                                   # m: 1° çevresinde bundan yüksek arazide yer basıncı indirgemedir, 850 hPa yerin altında kalabilir
YER_ALTI = 1500.0                                                         # m: bundan yüksek düğümde 850 hPa yerin altındadır; soğuk alana katılmaz
FARK_KUTU = ((30.0, 75.0), (-60.0, 60.0))
AYRI_KM = 1500.0
YERLER = akis.YERLER + (("Kanada'nın doğusu", 53, -70), ("Baffin çevresi", 68, -70), ("Grönland", 71, -42), ("Labrador Denizi", 57, -52), ("Kuzey Atlantik'in ortası", 52, -35), ("Azor Adaları çevresi", 38, -27), ("İzlanda çevresi", 64, -20),
                         ("Atlantik'in batısı", 40, -52), ("Norveç Denizi", 68, 3), ("Svalbard çevresi", 77, 15), ("Barents Denizi", 72, 40), ("Kara Denizi (Sibirya)", 73, 65), ("Ural Dağları", 60, 58), ("Kuzey Denizi", 56, 3),
                         ("Batı Anadolu", 39, 29), ("İç Anadolu", 39, 34), ("Orta Asya", 42, 64), ("Kazakistan", 49, 65), ("Irak", 33, 43), ("Fas açıkları", 32, -15), ("Kuzeybatı Rusya", 63, 38), ("Biskay açıkları", 46, -12), ("Libya–Mısır", 29, 25))
_en = np.cos(np.radians(LA))
HUCRE = np.where(LA[:, None] >= 20, (f.KM ** 2) * _en[:, None], 0) * np.ones(len(LO))       # km²


km = ha.km


def kutu(k) -> np.ndarray:
    return ((LA >= k[0][0]) & (LA <= k[0][1]))[:, None] & ((LO >= k[1][0]) & (LO <= k[1][1]))[None]


def tasi(x: np.ndarray, la: np.ndarray, lo: np.ndarray) -> np.ndarray:
    """Kuzeyden güneye, batıdan doğuya eşit aralıklı [..., enlem, boylam] alanı 1° düğümlere doğrusal taşır; dışarısı NaN."""
    d = la[0] - la[1]
    y, z = (la[0] - LA) / d, (LO - lo[0]) / d
    iyi = ((y >= 0) & (y <= len(la) - 1))[:, None] & ((z >= 0) & (z <= len(lo) - 1))[None]
    j, i = np.clip(y.astype(int), 0, len(la) - 2), np.clip(z.astype(int), 0, len(lo) - 2)
    a, b = (y - j)[:, None], z - i
    g = lambda p, q: x[..., p, :][..., q]
    return np.where(iyi, (1 - a) * ((1 - b) * g(j, i) + b * g(j, i + 1)) + a * ((1 - b) * g(j + 1, i) + b * g(j + 1, i + 1)), np.nan)


def _dunya(x: np.ndarray) -> np.ndarray:
    """2,5° dünya alanından (90…−60, 0…357,5) 1° düğümlere."""
    i = np.arange(-36, 32) % 144
    return tasi(x[..., i], anomali.LATS, np.arange(-36, 32) * 2.5)


def yuksek(arazi: np.ndarray, alan: str) -> np.ndarray:
    """1° düğümde ya da komşusunda arazi (m) `YUKSEK` sınırını geçiyor mu."""
    return maximum_filter(arazi, 3, mode="nearest") >= YUKSEK[alan]


def duzey_farki(alan: str) -> np.ndarray:
    """GEFS ile ECMWF'in ölçülmüş düzey farkı (motorun iki normal kaydının farkı), 1° düğümlerde, alanın biriminde."""
    c = anomali._const()
    return _dunya(c[f"fark_gfs05_{alan}"] - c[f"fark_ecmwf_ifs025_{alan}"])


def yer_adi(la: float, lo: float) -> str:
    return min(YERLER, key=lambda y: km(la, lo, y[1], y[2]))[0]


# --- ortalama ve temsilî üye -------------------------------------------------------------------------------------

def agirlik(K: dict, adlar) -> dict[str, float]:
    """`senaryo7g.denk`in ürünlere verdiği ağırlık: kurumlar eşit, kurum içinde ürünler eşit."""
    L = [[ad for ad in q if ad in adlar] for q in sn.aileler(K).values()]
    L = [q for q in L if q]
    return {ad: 1 / len(L) / len(q) for q in L for ad in q}


def bilesik(K: dict, X: dict[str, np.ndarray], sira: dict[str, list[int]]) -> np.ndarray:
    """X: {ürün: [üye, gün, enlem, boylam]}, sira: {ürün: üye sıraları} → ağırlıklı ortalama [gün, enlem, boylam]. Alanı eksik üyenin noktası eksik kalır."""
    W = agirlik(K, [ad for ad, i in sira.items() if len(i)])
    return sum(w * X[ad][sira[ad]].astype("float64").mean(0) for ad, w in W.items())


def temsil(X: dict[str, dict[str, np.ndarray]], sira: dict[str, list[int]], C: dict[str, np.ndarray], g: slice) -> list[tuple[float, str, int]]:
    """Senaryonun üyeleri ortalamaya yakınlık sırasıyla [(uzaklık, ürün, üye sırası)]. Uzaklık: `YAKIN` kutusunda, `g` günlerinde üç alanın farkı, alanın senaryo içi oynamasına bölünmüş, alan ağırlıklı karesel ortalama."""
    m = kutu(YAKIN)
    w = (HUCRE * m)[m] / HUCRE[m].sum()
    D = {}
    for a in ALAN:
        d = {(ad, i): ((X[ad][a][i, g][:, m] - C[a][g][:, m]) ** 2 @ w).mean() for ad, L in sira.items() for i in L}
        s = np.mean(list(d.values()))
        for k, v in d.items():
            D[k] = D.get(k, 0) + v / max(s, 1e-9) / len(ALAN)
    return sorted((float(v ** .5), *k) for k, v in D.items())


# --- soğuk rezerv ------------------------------------------------------------------------------------------------

def rezervler(s: np.ndarray, esik: float = SOGUK) -> list[dict]:
    """Bir günün 850 hPa sapmasında (°C) eşiğin altındaki bitişik alanlar; ilk sırada bölgeyi besleyen: soğukluk × alan, İstanbul'a uzaklıkla (`REZERV_KM`) azalan ağırlıkla en büyük olan.

    {la, lo: soğukluk ağırlıklı merkez, min °C, alan km², kenar: haritanın dışına taşıyor}"""
    L, n = label(np.nan_to_num(s, nan=9.0) <= esik)
    out, uz = [], np.exp(-km(LA[:, None], LO[None], *f.IST) / REZERV_KM)
    c, d, e = _en[:, None] * np.cos(np.radians(LO)), _en[:, None] * np.sin(np.radians(LO)), np.sin(np.radians(LA))[:, None]
    for q in range(1, n + 1):
        b = L == q
        alan = float(HUCRE[b].sum())
        if alan < REZERV_EN_AZ:
            continue
        w = np.where(b, (esik + .1 - np.nan_to_num(s)) * HUCRE, 0)
        x, y, z = ((w * k).sum() for k in (c, d, e))
        la, lo = float(np.degrees(np.arctan2(z, np.hypot(x, y)))), float(np.degrees(np.arctan2(y, x)))
        if REZERV[0][0] <= la <= REZERV[0][1] and REZERV[1][0] <= lo <= REZERV[1][1]:
            out.append({"la": round(la, 1), "lo": round(lo, 1), "min": round(float(s[b].min()), 1), "alan": round(alan, -3), "agirlik": float((w * uz).sum()), "kenar": bool(b[:, [0, -1]].any() or b[0].any())})
    return sorted(out, key=lambda r: -r["agirlik"])


def rezerv(S: np.ndarray) -> list[dict | None]:
    """Gün gün [gün, enlem, boylam] sapmadan bölgeyi besleyen soğuk rezerv; yoksa None. Uzakta tek gün görünüp önceki ya da ertesi gün devamı olmayan alan rezerv sayılmaz, sıradaki aday bakılır."""
    L = [rezervler(x) for x in S]
    surer = lambda r, d: any(km(r["la"], r["lo"], q["la"], q["lo"]) <= REZERV_BAG for k in (d - 1, d + 1) if 0 <= k < len(L) for q in L[k])
    return [next((r for r in Q if km(r["la"], r["lo"], *f.IST) <= REZERV_KM or surer(r, d)), None) for d, Q in enumerate(L)]


# --- soğuğun yolu ------------------------------------------------------------------------------------------------

def yuzdelik(x: np.ndarray, w: np.ndarray, q: float) -> float:
    """Ağırlıklı yüzdelik; birikimli ağırlığın orta noktaları arasında doğrusal."""
    i = np.argsort(x, kind="stable")
    c = np.cumsum(w[i]) - w[i] / 2
    return float(np.interp(q * w.sum(), c, x[i]))


def yol(K: dict, R: dict, tur: str, U: dict[str, tuple[np.ndarray, np.ndarray]]) -> tuple[dict | None, str]:
    """Senaryoda İstanbul'a varan üyelerin havasının varış gününden geriye yolu. U: {ürün: (u850, v850)} 2,5° [üye, gün, …] m/s → ({"p", "dag", "uye"} | None, neden).

    Üyenin yolu beş parçalık demetin ortancası; "p" üyelerin kurum ağırlıklı ortancasıdır. "dag" kapalı çokgendir: önce İstanbul, sonra İstanbul'dan o saatin ortanca yerine çizilen
    doğruya dik yönde %25 kıyısı 6…48 saat, sonra %75 kıyısı 48…6 saat; geliş yönünün yayılımını gösterir, hızınkini göstermez. Saat başına demetinin tümü izlenemeyen (sektör ya da koşu dışı) üye o saatte sayılmaz; varan üyelerin yarısından azı kalırsa yol orada biter."""
    if tur not in sn.ULASAN:
        return None, "Bu senaryoda soğuk İstanbul'a ulaşmıyor; varış yolu yok."
    P, n = [], {}
    for ad, r in R.items():
        V = [(K["bilgi"]["urun"][ad]["uye"].index(no), u["varis"]) for no in r.get("tur", {}).get(tur, []) for u in [r["uye"][no]] if u["varis"] is not None]
        if V and ad in U:
            i = f.yorunge(*U[ad], np.array([g for _, g in V]), np.array([m for m, _ in V]), saat=SAAT)
            q = np.median(np.nan_to_num(i), 1)
            P.append(np.where(np.isfinite(i).all((1, 3))[..., None], q, np.nan))
            n[ad] = len(V)
    if sum(n.values()) < sn.EN_AZ:
        return None, "Dönem içinde varışı ölçülen üye üçten az; yol yazılmadı."
    A = agirlik(K, n)
    W = np.concatenate([np.full(k, A[ad] / k) for ad, k in n.items()])
    P = np.concatenate(P)
    p = [(0, *f.IST)]
    for h, s in enumerate(SAAT):
        ok = np.isfinite(P[:, h]).all(-1)
        if ok.sum() < max(sn.EN_AZ, len(P) / 2):
            break
        p.append((s, *(yuzdelik(P[ok, h, k], W[ok], .5) for k in (0, 1))))
    kiyi = {.25: [], .75: []}
    for h in range(1, len(p)):
        _, la, lo = p[h]
        e = np.cos(np.radians(la))
        y, x = la - f.IST[0], (lo - f.IST[1]) * e
        r = np.hypot(x, y) or 1.0
        ny, nx = x / r, -y / r
        ok = np.isfinite(P[:, h - 1]).all(-1)
        t = (P[ok, h - 1, 0] - la) * ny + (P[ok, h - 1, 1] - lo) * e * nx
        for q in kiyi:
            v = yuzdelik(t, W[ok], q)
            kiyi[q].append([p[h][0], round(la + v * ny, 2), round(lo + v * nx / e, 2)])
    return {"p": [[s, round(la, 2), round(lo, 2)] for s, la, lo in p], "dag": [[0, *f.IST]] + kiyi[.25] + kiyi[.75][::-1], "uye": len(P)}, ""


# --- basınç merkezleri -------------------------------------------------------------------------------------------

def merkezler(p: np.ndarray, kapali: np.ndarray) -> list[list]:
    """Yer basıncının (hPa, 1°) yüksek ve alçak merkezleri, belirginlik sırasıyla (`harita_alan.merkezler`). Yüksek arazide (`kapali`) aranmaz; en geniş kapalı eğrisi haritanın kenarına değen merkez yazılmaz."""
    g = slice(0, GUNEY_SATIR)
    return sorted(ha.merkezler(p[g].astype("float64"), LA[g], LO, BELIRGIN, kapali[g], MERKEZ_KM), key=lambda m: -m[5])


def kutudakiler(M: list[list]) -> list[list]:
    """`merkezler`den `MERKEZ_KUTU` içindekiler: [[la, lo, hPa, tür]]."""
    (g, k), (b, d) = MERKEZ_KUTU
    return [[la, lo, round(p, 1), h] for la, lo, p, h, *_ in M if g <= la <= k and b <= lo <= d]


def merkez_say(C: np.ndarray, M: list[list[list]], kapali: np.ndarray) -> list[list]:
    """Ortalamanın (C [enlem, boylam]) `MERKEZ_KUTU` içindeki merkezleri ve M'de (üye başına `merkezler`) her birinin `MERKEZ_KM` yakınında aynı cins merkezi olan üye sayısı: [[la, lo, hPa, tür, sayı, toplam]]."""
    return [[la, lo, p, h, sum(any(q[3] == h and km(q[0], q[1], la, lo) <= MERKEZ_KM for q in m) for m in M), len(M)] for la, lo, p, h in kutudakiler(merkezler(C, kapali))]


# --- farklar -----------------------------------------------------------------------------------------------------

def yayilim(X: dict[str, np.ndarray], K: dict) -> np.ndarray:
    """Üye yayılımı: kurum içinde ürünlerin varyans ortalaması, sonra kurumların ortalaması, karekökü ([gün, enlem, boylam])."""
    return sum(w * X[ad].astype("float64").var(0) for ad, w in agirlik(K, X).items()) ** .5


def ortak(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """İki ölçü aynı yöndeyse küçüğü, değilse 0: fark hem haritada hem bilinen düzey farkı çıkınca durmalı."""
    return np.where(np.sign(a) == np.sign(b), np.minimum(np.abs(a), np.abs(b)), 0)


def fark_siniri(n: int, m: int) -> float:
    """İki ortalamanın farkının yayılıma oranı bundan küçükse yer yazılmaz; `senaryo7g.modeller` ile aynı ölçüt."""
    return max(.5, 4 * (1 / n + 1 / m) ** .5)


def bolgeler(F: dict[str, np.ndarray], N: dict[str, np.ndarray], S: dict[str, np.ndarray], la: np.ndarray, lo: np.ndarray, saat: list[int], sinir: float, en_cok: int = 3) -> list[dict]:
    """Yayılıma bölünmüş farkın en büyük olduğu, birbirinden en az `AYRI_KM` uzak yerler; `sinir`ı geçmeyen yazılmaz. F: fark, N: haritadaki fark / yayılım, S: sıralama ölçüsü; {alan: [gün, enlem, boylam]}."""
    m = ((la >= FARK_KUTU[0][0]) & (la <= FARK_KUTU[0][1]))[:, None] & ((lo >= FARK_KUTU[1][0]) & (lo <= FARK_KUTU[1][1]))[None]
    A = {a: np.where(m & np.isfinite(x), np.abs(np.nan_to_num(x)), 0) for a, x in S.items()}
    out = []
    while len(out) < en_cok:
        a = max(A, key=lambda k: A[k].max())
        d, j, i = np.unravel_index(A[a].argmax(), A[a].shape)
        if A[a][d, j, i] < sinir:
            break
        out.append({"la": float(la[j]), "lo": float(lo[i]), "ad": yer_adi(la[j], lo[i]), "alan": a, "fark": round(float(F[a][d, j, i]), 1), "n": round(float(N[a][d, j, i]), 2), "saat": saat[d]})
        uzak = km(la[:, None], lo[None], la[j], lo[i]) >= AYRI_KM
        A = {k: x * uzak for k, x in A.items()}
    return out
