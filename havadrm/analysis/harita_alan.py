"""Harita paketlerinin (7I) alanları: hangi ham alan hangi karede gerekir, türetilen alanlar ve haritadan okunan olgular (merkez, iz, jet, blokaj).

Türetmeler bir kez burada yazılır ve ürünler arasında aynıdır; ürüne göre değişen tek şey kaynağın verdiği ham alandır. Diziler [..., enlem (kuzeyden güneye), boylam].
Ham alan bulunmazsa türetilen alan da yoktur; hiçbir değer başka üründen ya da komşu kareden doldurulmaz.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import label, maximum_filter, minimum_filter, uniform_filter
from scipy.optimize import linear_sum_assignment

from .. import config
from ..sources import harita_kaynak as hk
from . import harita_paket as hp

R, OMEGA, G0, KAPPA = 6371229.0, 7.292e-5, 9.80665, 0.2857
A6 = list(range(0, 241, 6))
B12 = [*range(0, 121, 12), *range(144, 241, 24)]
C24 = list(range(0, 241, 24))
UZUN = {"ifs": 360, "aifs": 360, "gfs": 384, "ecort": 360, "geort": 840}     # koşunun yayımlanan son adımı (saat)


def saatler(S: list[int], urun: str, kay: int) -> list[int]:
    """İlk 10 günün saat listesine (A6, B12, C24) koşunun sonuna kadar kareler ekler: 6 saatlik alanlarda 16. güne kadar 12 saatte bir, sonra ve öbür alanlarda günde bir. Koşunun yayımlamadığı kare istenmez."""
    son = UZUN[urun] - kay
    return [s for s in [*S, *(range(252, 385, 12) if S is A6 else range(264, 385, 24)), *range(408, 841, 24)] if s <= son]
IVT_P = (300, 400, 500, 600, 700, 850, 925, 1000)
PV_P = {500: (400, 500, 600), 300: (250, 300, 400), 250: (200, 250, 300)}
DONMA_P = (1000, 925, 850, 700, 600, 500, 400)
NEM = (1000, 925, 850, 700, 500, 300, 250, 200)
KOMSU = 100.0                                                          # km: deniz etkili karda gereken su üstü yol; karada kıyıya en çok bu kadar uzak düğüm
BUZUL_SU, BUZUL_TOPRAK = 1.5, 15.5                                     # IFS: 10 m su eşdeğeri buzul hücresidir; 1,5 m ve üstü ile ona komşu düğüm buzulla karışıktır. GFS: toprak türü 16 buzul
YOL_SON = 600.0                                                        # km: yolun izlendiği en büyük uzaklık
DAG = 1000.0                                                           # m: bundan yüksek yerde deniz seviyesine indirgenmiş basıncın ucu merkez sayılmaz


# --- türetmeler --------------------------------------------------------------------------------------------

def buhar_basinci(t, buz: bool = False):
    """Doygun buhar basıncı (hPa), t °C; IFS'in Tetens katsayıları (su ya da buz üstünde)."""
    a, b = (22.587, -0.7) if buz else (17.502, 32.19)
    return 6.1121 * np.exp(a * np.asarray(t, float) / (np.asarray(t, float) + 273.16 - b))


def bagil_nem(t, q, p):
    """Bağıl nem (%): t °C, özgül nem q kg/kg, p hPa. IFS tanımı: 0 °C üstünde su, −23 °C altında buz, arada ikisinin karışımı."""
    a = np.clip((np.asarray(t, float) + 23) / 23, 0, 1) ** 2
    es = a * buhar_basinci(t) + (1 - a) * buhar_basinci(t, True)
    return 100 * (q * p / (0.622 + 0.378 * q)) / es


def ozgul_nem(td, p):
    """Çiy noktasından (°C) özgül nem (kg/kg)."""
    e = buhar_basinci(td)
    return 0.622 * e / (p - 0.378 * e)


def islak(t, q, p):
    """Islak termometre (°C): sabit basınçta buharlaşmayla soğuma dengesi, cp(T−Tw) = L(Tw)(rs(Tw,p)−r). Basınç hesaba girer, her düzeyde geçerlidir; doymuş havada T'ye eşittir."""
    t, p = np.asarray(t, float), np.asarray(p, float)
    r = np.maximum(np.asarray(q, float), 0) / (1 - np.maximum(np.asarray(q, float), 0))
    L = lambda x: 2.501e6 - 2361.0 * x
    f = lambda x: (1004.7 + 1846.0 * r) * (t - x) - L(x) * (0.622 * (e := buhar_basinci(x)) / (p - e) - r)
    a, b = t - 60.0, t + 0.0
    for _ in range(26):                                                    # f azalır: ikiye bölme, 60/2^26 °C
        m = (a + b) / 2
        ust = f(m) > 0
        a, b = np.where(ust, m, a), np.where(ust, b, m)
    x = (a + b) / 2
    return np.where(np.isfinite(t + r + p), x, np.nan)


def ivt(q: dict, u: dict, v: dict, yer: np.ndarray, P=IVT_P):
    """Dikey toplam nem taşınımı (kg/m/s): −1/g ∫ q·V dp, 1000–300 hPa. Yer basıncının (hPa) altında kalan bölüm sayılmaz. → (büyüklük, doğu, kuzey bileşeni)"""
    out = []
    for w in (u, v):
        s = np.zeros(yer.shape)
        for a, b in zip(P, P[1:]):
            fa, fb = q[a] * w[a], q[b] * w[b]
            alt = np.clip(yer, a, b)
            fc = fa + (fb - fa) * (alt - a) / (b - a)
            s += (fa + fc) / 2 * (alt - a) * 100
        out.append(s / G0)
    return np.hypot(*out), *out


def _turev(a, lat, d):
    """(∂/∂x, ∂/∂y) 1/m: iki komşudan ortalanmış; kenar satır ve sütunları NaN."""
    x, y = np.full(a.shape, np.nan), np.full(a.shape, np.nan)
    dy = np.radians(d) * R
    x[..., 1:-1] = (a[..., 2:] - a[..., :-2]) / (2 * dy * np.cos(np.radians(lat)))[:, None]
    y[..., 1:-1, :] = (a[..., :-2, :] - a[..., 2:, :]) / (2 * dy)
    return x, y


def _dikey(ust, orta, alt, P):
    """∂/∂p (1/Pa), ln p'de eşit aralıklı olmayan üç düzeyden."""
    a, b = np.log(P[1] / P[0]), np.log(P[2] / P[1])
    return ((alt - orta) / b * a + (orta - ust) / a * b) / (a + b) / (P[1] * 100)


def pv(t: dict, u: dict, v: dict, P: tuple, lat: np.ndarray, d: float):
    """Basınç düzeyinde Ertel potansiyel vortisitesi (PVU); t K, P = (üst, orta, alt düzey hPa). PV = −g[(ζ+f)∂θ/∂p − ∂v/∂p ∂θ/∂x + ∂u/∂p ∂θ/∂y]."""
    th = {p: t[p] * (1000 / p) ** KAPPA for p in P}
    p, f = P[1], 2 * OMEGA * np.sin(np.radians(lat))[:, None]
    vx, uy = _turev(v[p], lat, d)[0], _turev(u[p], lat, d)[1]
    ze = vx - uy + u[p] * np.tan(np.radians(lat))[:, None] / R
    tx, ty = _turev(th[p], lat, d)
    D = lambda x: _dikey(*(x[k] for k in P), P)
    return -G0 * ((ze + f) * D(th) - D(v) * tx + D(u) * ty) * 1e6


def donma(t: dict, z: dict, yer_p, yer_t, yer_z, P=DONMA_P):
    """0 °C düzeyinin deniz seviyesinden yüksekliği (m): 2 m sıcaklığından yukarı doğru ilk iniş; sıcaklık yükseklikle doğrusal alınır. 2 m'den başlayarak bütün sütun 0 °C ve altındaysa 0.
    Yerde 0 °C altında olup yukarıda ısınan (terselme) sütunda en üstteki geçiş alınmaz, ilk iniş alınır. Yer altında kalan düzeyler kullanılmaz."""
    out = np.zeros(yer_t.shape)
    ts, zs, bitti = np.array(yer_t, float), np.array(yer_z, float), np.zeros(yer_t.shape, bool)
    for p in P:
        var = (p < yer_p - 1) & (z[p] > zs) & ~bitti
        gec = var & (ts > 0) & (t[p] <= 0)
        out = np.where(gec, zs + (z[p] - zs) * ts / np.where(gec, ts - t[p], 1), out)
        bitti |= gec
        ts, zs = np.where(var, t[p], ts), np.where(var, z[p], zs)
    return np.where(~bitti & (ts > 0) | ~np.isfinite(yer_t + ts), np.nan, out)      # en üst düzeyde de 0 °C üstü: bilinmiyor


def _ornek(a, lat0, lon0, d, la, lo):
    """Düzgün ızgarada doğrusal örnekleme."""
    y, x = np.clip((lat0 - la) / d, 0, a.shape[0] - 1.001), np.clip((lo - lon0) / d, 0, a.shape[1] - 1.001)
    j, i = y.astype(int), x.astype(int)
    f, e = y - j, x - i
    return (a[j, i] * (1 - e) + a[j, i + 1] * e) * (1 - f) + (a[j + 1, i] * (1 - e) + a[j + 1, i + 1] * e) * f


def su_yolu(deniz: np.ndarray, sst: np.ndarray, u: np.ndarray, v: np.ndarray, lat, lon, la, lo, adim: float = 10.0):
    """Havanın geldiği yönde su üstünde kesintisiz yol. deniz: bool, buzsuz su; hepsi aynı ızgarada (lat, lon); la, lo: başlangıç düğümleri (aynı boyda diziler).
    → (yol km, yol boyunca ortalama deniz sıcaklığı). Deniz düğümünde yol kendisinden başlar; karada önce kıyıya kadar en çok KOMSU km gidilir, deniz bulunmazsa NaN.
    `adim` kadar tek bir kara parçası (küçük ada, burun) yolu kesmez ama yola sayılmaz. Rüzgâr alanı o anki durumudur; yol en çok YOL_SON km izlenir."""
    d = lat[0] - lat[1]
    km = np.radians(1) * R / 1000
    la, lo = np.array(la, float), np.array(lo, float)
    out, isi, n = np.zeros(la.shape), np.zeros(la.shape), np.zeros(la.shape)
    girdi, bitti, kara, ic = np.zeros(la.shape, bool), np.zeros(la.shape, bool), np.zeros(la.shape), np.zeros(la.shape)
    for k in range(int(YOL_SON / adim) + int(KOMSU / adim)):
        j, i = np.rint((lat[0] - la) / d).astype(int), np.rint((lo - lon[0]) / d).astype(int)
        dis = (j < 0) | (i < 0) | (j >= len(lat)) | (i >= len(lon))
        bitti |= dis
        j, i = np.clip(j, 0, len(lat) - 1), np.clip(i, 0, len(lon) - 1)
        su = deniz[j, i] & ~bitti
        girdi |= su
        kara = np.where(su, 0, kara + 1)
        bitti |= girdi & (kara > 1)                                        # sudan sonra art arda iki adım kara: yol bitti
        ic += ~girdi
        bitti |= ~girdi & (ic * adim > KOMSU)
        s = np.where(su, sst[j, i], 0)
        if k:
            out += np.where(su, adim, 0)
        isi, n = isi + np.where(np.isfinite(s), s, 0), n + (su & np.isfinite(sst[j, i]))
        bitti |= out >= YOL_SON
        if bitti.all():
            break
        x, y = _ornek(u, lat[0], lon[0], d, la, lo), _ornek(v, lat[0], lon[0], d, la, lo)
        h = np.hypot(x, y)
        bitti |= ~(h >= 1.0)
        h = np.where(h > 0, h, 1)
        la, lo = np.where(bitti, la, la - y / h * adim / km), np.where(bitti, lo, lo - x / h * adim / km / np.cos(np.radians(la)))
    return np.where(girdi, out, np.nan), np.where(n > 0, isi / np.maximum(n, 1), np.nan)


def deniz_etkisi(sst, t850, hiz, yol):
    """0–4: deniz − 850 hPa farkı ≥ SEA_EFFECT_DT; T850 ≤ T850_COLD; 850 hPa rüzgârı ≥ 5 m/s; su üstü yol ≥ KOMSU km. Biri bilinmiyorsa NaN. Yağış miktarı değil, elverişli koşul sayısıdır."""
    s = (sst - t850 >= config.SEA_EFFECT_DT).astype(float) + (t850 <= config.T850_COLD) + (hiz >= 5.0) + (yol >= KOMSU)
    return np.where(np.isfinite(sst + t850 + hiz + yol), s, np.nan)


def blok_an(z: np.ndarray, lat: np.ndarray, d: float) -> np.ndarray:
    """[..., enlem, boylam] bool: 500 hPa'da iki boyutlu Tibaldi–Molteni (Scherrer) ters akış: (Z(φ)−Z(φ−15))/15 > 0 ve (Z(φ+15)−Z(φ))/15 < −10 m/°,
    φ = 45–70° K: 45°'nin güneyinde aynı ölçüt kuzeye kaymış astropikal sırtı da blokaj sayar. Bitişik bölgenin boylamca genişliği en az 15° olmalıdır."""
    n = int(round(15 / d))
    B = np.zeros(z.shape, bool)
    B[..., n:-n, :] = (z[..., n:-n, :] - z[..., 2 * n:, :] > 0) & (z[..., :-2 * n, :] - z[..., n:-n, :] < -150)
    B &= ((lat >= 45) & (lat <= 70))[:, None]
    out = np.zeros_like(B)
    for ix in np.ndindex(B.shape[:-2]):
        L, m = label(B[ix], np.ones((3, 3)))
        for k in range(1, m + 1):
            i = np.nonzero((L == k).any(0))[0]
            if (i[-1] - i[0] + 1) * d >= 15:
                out[ix] |= L == k
    return out


def blok_suren(B: np.ndarray, saat: list, lat, lon, en_az: int = 96) -> tuple[np.ndarray, list[dict]]:
    """[kare, enlem, boylam] bool → (0/1/2, olaylar). Kareden kareye en az bir ortak düğümle süren bölge en az `en_az` saat yaşıyorsa 2'dir. Harita penceresinin dışındaki süre bilinmez."""
    S = np.zeros((3, 3, 3), bool)
    S[1], S[0, 1, 1], S[2, 1, 1] = True, True, True
    L, m = label(B, S)
    out, olay = B.astype(float), []
    for k in range(1, m + 1):
        f, j, i = np.nonzero(L == k)
        if saat[f.max()] - saat[f.min()] < en_az:
            continue
        out[L == k] = 2
        P = []
        for x in np.unique(f):
            w = np.cos(np.radians(lat[j[f == x]]))
            P.append([saat[x], round(float((lat[j[f == x]] * w).sum() / w.sum()), 1), round(float((lon[i[f == x]] * w).sum() / w.sum()), 1), float(lon[i[f == x].min()]), float(lon[i[f == x].max()])])
        olay.append({"ilk": saat[f.min()], "son": saat[f.max()], "p": P})
    return out, sorted(olay, key=lambda e: (e["ilk"], e["p"][0][2]))


# --- olgular -----------------------------------------------------------------------------------------------

def km(la1, lo1, la2, lo2):
    a, b = np.radians(la1), np.radians(la2)
    h = np.sin((b - a) / 2) ** 2 + np.cos(a) * np.cos(b) * np.sin(np.radians(np.asarray(lo2) - lo1) / 2) ** 2
    return 2 * R / 1000 * np.arcsin(np.minimum(1, np.sqrt(h)))


def yuksek_arazi(oro: np.ndarray, d: float) -> np.ndarray:
    """Deniz seviyesine indirgemenin güvenilmediği düğümler: yer DAG metreden yüksek ya da çevresindeki ±1° karenin ortalaması 700 m'nin üstünde (buzul ve sıradağ kenarları)."""
    return (oro > DAG) | (uniform_filter(oro.astype(float), 2 * int(round(1 / d)) + 1, mode="nearest") > 700)


def merkezler(a: np.ndarray, lat, lon, esik: float, dag: np.ndarray | None = None, ayri: float = 500.0) -> list[list]:
    """[[enlem, boylam, değer, "Y"|"A", 0, belirginlik]]: alanın kendi düğümündeki yerel uç değerler. Belirginlik, merkezi içeren ve daha uç bir düğüm içermeyen en geniş kapalı eğrinin merkezden farkıdır;
    `esik`ten küçükse ya da eğri bölgenin kenarına değiyorsa merkez sayılmaz. dag: yüksek arazi; oradaki uçlar atılır ve komşu merkezin belirginliğini de kesmez. Aynı türden iki merkez `ayri` km'den yakınsa belirgin olanı kalır."""
    d, out = lat[0] - lat[1], []
    w = 2 * int(round(1 / d)) + 1
    acik = np.ones(a.shape, bool) if dag is None else ~dag
    for tur, s in (("A", 1.0), ("Y", -1.0)):
        x = s * a
        aday = np.argwhere((x == minimum_filter(x, w, mode="nearest")) & (x < maximum_filter(x, w, mode="nearest")) & acik)
        L = []
        for j, i in aday:
            if min(j, i) == 0 or j == len(lat) - 1 or i == len(lon) - 1:
                continue

            def kapali(h):
                m = label(x < x[j, i] + h)[0]
                m = m == m[j, i]
                return not (m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any() or (x[m & acik] < x[j, i]).any())
            if not kapali(esik):
                continue
            alt, ust = esik, esik * 32
            for _ in range(8):
                o = (alt + ust) / 2
                alt, ust = (o, ust) if kapali(o) else (alt, o)
            L.append([float(lat[j]), float(lon[i]), float(a[j, i]), tur, 0, float(alt)])
        L.sort(key=lambda m: -m[5])
        kal = []
        for m in L:
            if all(km(m[0], m[1], n[0], n[1]) >= ayri for n in kal):
                kal.append(m)
        out += kal
    return out


def izle(M: dict[int, list[list]], en_az: int = 24, hiz: float = 110.0) -> list[dict]:
    """6 saatlik karelerdeki merkezleri birbirine bağlar ve `M`deki iz numaralarını yazar → [{"no", "tur", "p": [[saat, enlem, boylam, hPa]]}].
    Bağ, önceki yer değiştirmenin yarısıyla ilerletilmiş yere en yakın merkezedir; hız `hiz` km/saati, basınç değişimi 12 hPa/6 saati aşamaz; kare atlanmaz. `en_az` saatten kısa izler yazılmaz."""
    iz, acik, S = [], {}, sorted(M)
    for n, s in enumerate(S):
        yeni = {}
        for tur in "AY":
            E = [t for t in acik.values() if t["tur"] == tur] if n and s - S[n - 1] == 6 else []
            Q = [m for m in M[s] if m[3] == tur]
            bag = {}
            if E and Q:
                C = np.full((len(E), len(Q)), 1e6)
                for a, t in enumerate(E):
                    la, lo, p = t["m"][-1][:3]
                    dla, dlo = ((la - t["m"][-2][0]) / 2, (lo - t["m"][-2][1]) / 2) if len(t["m"]) > 1 else (0, 0)
                    for b, m in enumerate(Q):
                        if km(la, lo, m[0], m[1]) <= 6 * hiz and abs(m[2] - p) <= 12:
                            C[a, b] = km(la + dla, lo + dlo, m[0], m[1])
                bag = {b: E[a] for a, b in zip(*linear_sum_assignment(C)) if C[a, b] < 1e6}
            for b, m in enumerate(Q):
                t = bag.get(b) or {"tur": tur, "s": [], "m": []}
                if b not in bag:
                    iz.append(t)
                t["s"].append(s)
                t["m"].append(m)
                yeni[id(t)] = t
        acik = yeni
    out = []
    for t in iz:
        if t["s"][-1] - t["s"][0] >= en_az:
            no = len(out) + 1
            for m in t["m"]:
                m[4] = no
            out.append({"no": no, "tur": t["tur"], "p": [[s, m[0], m[1], round(m[2], 1)] for s, m in zip(t["s"], t["m"])]})
    return out


def jetler(u, v, lat, lon, esik: float = 50.0, ayri: float = 1000.0) -> list[list]:
    """[[enlem, boylam, m/s, yön°]]: 250 hPa hızının yerel en büyükleri; yön rüzgârın estiği (geldiği) yöndür, 270 = batı."""
    h, d = np.hypot(u, v), lat[0] - lat[1]
    L = [(float(h[j, i]), j, i) for j, i in np.argwhere((h == maximum_filter(h, 2 * int(round(2.5 / d)) + 1, mode="nearest")) & (h >= esik)) if 0 < j < len(lat) - 1 and 0 < i < len(lon) - 1]
    kal = []
    for s, j, i in sorted(L, reverse=True):
        if all(km(lat[j], lon[i], m[0], m[1]) >= ayri for m in kal):
            kal.append([float(lat[j]), float(lon[i]), round(s, 1), round(float(np.degrees(np.arctan2(-u[j, i], -v[j, i])) % 360))])
    return kal


# --- iklim -------------------------------------------------------------------------------------------------

@lru_cache(1)
def _iklim() -> dict:
    with np.load(Path(__file__).resolve().parents[1] / "data" / "harita_iklim.npz") as z:
        return {k: z[k] for k in z.files}


def iklim_bilgi() -> dict:
    return json.loads(str(_iklim()["bilgi"]))


def _taban(gun: float, n: int) -> np.ndarray:
    w = 2 * np.pi * gun * np.arange(1, n + 1) / 366
    return np.concatenate([[1.0], np.stack([np.cos(w), np.sin(w)], -1).ravel()])


def iklim(ad: str, an: datetime) -> np.ndarray:
    """ERA5 1990–2019: o günün, o saatin (00/06/12/18 UTC) normali; c ızgarası. ad: t850, z500, msl, t2 … ya da sst_g / sst_y (saatsiz)."""
    I, g = _iklim(), an.timetuple().tm_yday
    adim = iklim_bilgi()["adim"][ad if ad in ("msl", "t2") else "sst" if ad.startswith("sst") else ad[0]]
    if ad.startswith("sst"):
        k = I[ad]
        x = np.tensordot(_taban(g, len(k) // 2), k.astype(float), 1) * adim
        return np.where(k[0] == -32768, np.nan, x)
    k, h = I[f"{ad}_yil"], I[f"{ad}_saat"]
    T = np.tensordot(_taban(g, h.shape[1] // 2), h.astype(float), (0, 1)) * adim
    return I[f"{ad}_ort"] + np.tensordot(_taban(g, len(k) // 2)[1:], k.astype(float), 1) * adim + (T[an.hour // 6] if an.hour < 18 else -T.sum(0))


# --- plan: ürün → ham alanlar, kareler, bölge ----------------------------------------------------------------

TEK = ("ifs", "gfs", "aifs")
N_ALAN = ("msl", "t850", "u850", "v850", "t2", "u10", "v10")               # hem g hem y ızgarası
DUZ_TZ, DUZ_UV, STR = (1000, 925, 850, 700, 500, 300, 250, 200), (1000, 925, 700, 500, 300, 200), (100, 50, 30, 10)
TOP = {"ecort": ("msl", "msls", "z500", "z500s", "t850", "t850s", "z300", "z300s", "t500", "t500s", "ws250", "ws250s", "ws850", "ws850s"),
       "geort": ("msl", "msls", "z500", "z500s", "t850", "t850s", "z300", "z300s", "t500", "t500s", "u250", "v250", "u850", "v850")}
HAFTA_ALAN = ("z500", "t850", "msl")
# uye: iletinin kendi bildirdiği sayı (ECMWF 51, kontrol koşusu dahil; GEFS 30, kontrolsüz)
AD = {"ifs": {"ad": "ECMWF IFS", "kurum": "ECMWF", "tur": "tek"}, "gfs": {"ad": "NCEP GFS", "kurum": "NCEP", "tur": "tek"}, "aifs": {"ad": "ECMWF AIFS", "kurum": "ECMWF", "tur": "tek"},
      "ecort": {"ad": "ECMWF ortalaması", "kurum": "ECMWF", "tur": "topluluk", "uye": 51}, "geort": {"ad": "GEFS ortalaması", "kurum": "NCEP", "tur": "topluluk", "uye": 30}}
YOK = {"ifs": {"t30": "kaynakta yok", "z30": "kaynakta yok", "u30": "kaynakta yok", "v30": "kaynakta yok", "cin": "kaynakta yok"},
       "aifs": {"t30": "kaynakta yok", "z30": "kaynakta yok", "u30": "kaynakta yok", "v30": "kaynakta yok", "cin": "kaynakta yok", "cape": "kaynakta yok", "kar": "kaynakta yok"},
       "ecort": {"u250": "kaynakta yalnız rüzgâr hızı var", "v250": "kaynakta yalnız rüzgâr hızı var"},
       "geort": {"ws250s": "kaynakta yalnız bileşenlerin yayılımı var, hızınki yok", "ws850s": "kaynakta yalnız bileşenlerin yayılımı var, hızınki yok"},
       "iklim": {f"{a}{d}": "iklim kaynağında yok" for a in "tz" for d in (30, 10)}, "gfs": {}}
# 10 hPa rüzgârının adı 10 m rüzgârıyla (u10, v10) çakışır: u10hpa, v10hpa
uv_adi = lambda a, d: f"{a}{d}hpa" if d == 10 else f"{a}{d}"


ALTI = (A6, B12, C24)


def istek(urun: str, kademe: str = "ABC", kay: int = 0) -> dict[tuple[str, str], list[int]]:
    """{(ham alan, bölge): geçerlilik saatleri}. Alan adları `harita_kaynak`ındır; 10 hPa rüzgârı u010, v010 diye istenir."""
    D6 = list(range(6, min(384, UZUN[urun] - kay) + 1, 6))                 # GFS karı 6 saatlik dilimlerden toplanır: seyrek kareler arasında da her dilim gerekir
    A6, B12, C24 = (saatler(S, urun, kay) for S in ALTI)
    if urun in TOP:
        return {(a, "N" if a == "msl" and urun == "ecort" else "S"): A6 for a in TOP[urun]}
    Q, gf = {}, urun == "gfs"
    ek = lambda a, b, s: Q.__setitem__((a, b), sorted({*Q.get((a, b), []), *s}))
    if "A" in kademe:
        for a in N_ALAN:
            ek(a, "N", A6)
        for a in (("tp", "tp6", "cs") if gf else ("tp", "sf")):
            ek(a, "N", A6 if not gf else A6[1:] if a == "tp" else D6)
        for a in ("z500", "t500", "u250", "v250"):
            ek(a, "S", A6)
        for a in ("skt", "lsm") + {"ifs": ("buz",), "gfs": ("buz", "toprak")}.get(urun, ()):
            ek(a, "N", [0])
    if "B" in kademe:
        for d in {*DUZ_TZ, 600, 400}:
            for a in "tz":
                if (a, d) != ("t", 850) and d != 500:
                    ek(f"{a}{d}", "S", B12)
        for d in {*DUZ_UV, 600, 400, 250}:
            for a in "uv":
                ek(f"{a}{d}", "N" if d == 925 else "S", B12)
        if urun != "aifs":
            for d in NEM:
                ek(f"r{d}", "S", B12)
        for d in {*IVT_P, *(NEM if urun == "aifs" else ())}:
            ek(f"q{d}", "S", B12)
        for a in ("w700", "w500", "tcw") + ({"ifs": ("cape",), "gfs": ("cape", "cin", "sifir")}.get(urun, ())):
            ek(a, "S", B12)
        for a in ("sp", "td2") + ({"ifs": ("sd", "rsn"), "gfs": ("kar",)}.get(urun, ())):
            ek(a, "N", B12)
    if "C" in kademe:
        for d in STR:
            if d != 30 or gf:
                for a in "tzuv":
                    ek(f"{a}{d}" if d != 10 or a in "tz" else f"{a}010", "S", C24)
    return Q


KES = {("S", "g"): np.s_[2:143, 2:333], ("S", "k"): np.s_[2:143:2, 2:333:2], ("N", "g"): np.s_[4:285:2, 4:665:2], ("N", "k"): np.s_[4:285:4, 4:665:4], ("N", "y"): np.s_[144:225, 404:565]}


class Oku:
    """Saklanan ham alanları sözleşme birimiyle verir. gun: haritanın 0. saati (00 UTC)."""

    def __init__(self, urun: str, kosu: datetime, gun: datetime):
        self.urun, self.kosu, self.gun, self.kay = urun, kosu, gun, int((gun - kosu).total_seconds() // 3600)

    def ham(self, ad: str, saat: int, bolge: str) -> np.ndarray | None:
        a = hk.al(self.urun, self.kosu, ad, saat + self.kay, bolge)
        return None if a is None else a.astype("float64")

    def al(self, ad: str, saat: int, bolge: str) -> np.ndarray:
        """Yoksa KeyError."""
        a = self.ham(ad, saat, bolge)
        if a is None:
            raise KeyError(f"{ad} +{saat}")
        s = hk.yayilim(ad)
        if ad in ("skt", "td2") or ad == "t2" or ad[0] == "t" and ad[1].isdigit():
            return a if s else a - 273.15
        if ad in ("msl", "msls", "sp", "pvp"):
            return a / 100
        if self.urun == "ifs" and ad in ("tp", "sf"):
            return a * 1000
        return a

    def oro(self, bolge: str) -> np.ndarray:
        a = hk.al(self.urun, self.kosu, "oro", 0, bolge)
        if a is None:
            raise KeyError("oro")
        return a.astype("float64") / (1 if self.urun == "gfs" else G0)

    def deniz(self, bolge: str = "N") -> np.ndarray:
        """Buzsuz deniz yüzeyi sıcaklığı (°C), 0. saat; kara ve buz NaN."""
        t, kara = self.al("skt", 0, bolge), self.al("lsm", 0, bolge)
        buz = t < -1.8
        if self.urun != "aifs":
            b = self.al("buz", 0, bolge)
            buz |= np.nan_to_num(b) >= (.15 if self.urun == "gfs" else .05)
        return np.where((kara >= .5) | buz, np.nan, t)


def _isler(urun: str, kademe: str = "ABC", kay: int = 0) -> list[tuple]:
    """(iş adı, saatler): her iş bir ya da birkaç alan üretir."""
    L = [(a, A6) for a in N_ALAN] + [("tp", A6), ("sf", A6), ("sst", [0])] + [(a, A6) for a in ("z500", "t500", "u250", "v250")]
    L += [(f"{a}{d}", B12) for d in DUZ_TZ for a in "tz" if d != 500 and (a, d) != ("t", 850)] + [(f"r{d}", B12) for d in NEM] + [(f"{a}{d}", B12) for d in DUZ_UV for a in "uv"]
    L += [(a, B12) for a in ("w700", "w500", "tcw", "sifir", "yas2", "yas850", "pv250", "pv300", "pv500", "ivt", "dt", "deniz")]
    L += [(a, B12) for a in {"ifs": ("cape", "kar"), "gfs": ("cape", "cin", "kar")}.get(urun, ())]
    L += [(f"{a}{d}" if a in "tz" else uv_adi(a, d), C24) for d in STR if d != 30 or urun == "gfs" for a in "tzuv"]
    ad = {id(A6): "A", id(B12): "B", id(C24): "C"}
    return [(a, saatler(S, urun, kay) if id(S) in ad else S) for a, S in L if ad.get(id(S), "A") in kademe]


def _kare(o: Oku, ad: str, s: int) -> dict[tuple[str, str], np.ndarray]:
    """Bir işin bir karesi: {(alan, ızgara): dizi}. Ham alan yoksa KeyError."""
    gy = lambda a, x: {(a, "g"): x[KES["N", "g"]], (a, "y"): x[KES["N", "y"]]}
    g = lambda a, x: {(a, "g"): x[KES["S", "g"]]}
    k = lambda a, x: {(a, "k"): x[KES["S", "k"]]}
    ifs, gf = o.urun == "ifs", o.urun == "gfs"
    if ad in N_ALAN:
        return gy(ad, o.al(ad, s, "N"))
    if ad in ("tp", "sf"):
        if s == 0:
            return gy(ad, np.zeros((289, 669)))
        if gf and ad == "sf":
            return gy(ad, o.al("tp6", s, "N") * o.al("cs", s, "N"))        # 6 saatlik dilim; toplamı `uret` alır
        a = o.al(ad, s, "N")
        return gy(ad, np.maximum(a - o.al(ad, 0, "N"), 0) if o.kay else a)
    if ad == "sst":
        return gy(ad, o.deniz())
    if ad == "kar":
        if gf:
            return gy(ad, np.where((o.al("lsm", 0, "N") >= .5) & (o.al("toprak", 0, "N") < BUZUL_TOPRAK), o.al("kar", s, "N") * 100, np.nan))
        sd = o.al("sd", s, "N")
        return gy(ad, np.where((o.al("lsm", 0, "N") >= .5) & (sd < BUZUL_SU) & (maximum_filter(sd, 3) < 9.99), sd * 1000 / o.al("rsn", s, "N") * 100, np.nan))
    if ad == "dt":
        return gy(ad, o.deniz() - o.al("t850", s, "N"))
    if ad == "deniz":
        ss, t, u, v = o.deniz(), o.al("t850", s, "N"), o.al("u850", s, "N"), o.al("v850", s, "N")
        kes, la, lo = KES["N", "y"], *np.meshgrid(hk.ENLEM["N"][KES["N", "y"][0]], hk.BOYLAM["N"][KES["N", "y"][1]], indexing="ij")
        yol, isi = su_yolu(np.isfinite(ss), ss, (u + o.al("u925", s, "N")) / 2, (v + o.al("v925", s, "N")) / 2, hk.ENLEM["N"], hk.BOYLAM["N"], la, lo)
        yer = np.where(np.isfinite(ss[kes]), ss[kes], isi)                 # denizde düğümün kendi suyu, karada havanın üstünden geçtiği su
        return {("deniz", "y"): deniz_etkisi(yer, t[kes], np.hypot(u, v)[kes], yol), ("su", "y"): yol}
    if ad == "yas2":
        p = o.al("sp", s, "N")
        x = islak(o.al("t2", s, "N")[4:285, 4:665], ozgul_nem(o.al("td2", s, "N"), p)[4:285, 4:665], p[4:285, 4:665])
        return {(ad, "g"): x[::2, ::2], (ad, "y"): x[140:221, 400:561]}
    if ad == "yas850":
        c = KES["S", "g"]
        return {(ad, "g"): islak(o.al("t850", s, "S")[c], o.al("q850", s, "S")[c], 850.0)}
    if ad == "sifir":
        if gf:
            return g(ad, o.al("sifir", s, "S"))
        return g(ad, donma({p: o.al(f"t{p}", s, "S") for p in DONMA_P}, {p: o.al(f"z{p}", s, "S") for p in DONMA_P}, o.al("sp", s, "S"), o.al("t2", s, "S"), o.oro("S")))
    if ad == "ivt":
        X = [{p: o.al(f"{a}{p}", s, "S") for p in IVT_P} for a in "quv"]
        A, B, C = ivt(*X, o.al("sp", s, "S"))
        return g("ivt", A) | g("ivtu", B) | g("ivtv", C)
    if ad[:2] == "pv":
        P = PV_P[int(ad[2:])]
        t, u, v = ({p: o.al(f"{a}{p}", s, "S") + (273.15 if a == "t" else 0) for p in P} for a in "tuv")
        return g(ad, pv(t, u, v, P, hk.ENLEM["S"], .5))
    if ad == "cin":
        x = o.al(ad, s, "S")
        return g(ad, np.where(np.abs(x) < 1, 0, x))
    if ad[0] == "r" and not (ifs or gf):
        p = int(ad[1:])
        return g(ad, bagil_nem(o.al(f"t{p}", s, "S"), o.al(f"q{p}", s, "S"), p))
    if ad.endswith("hpa"):
        return k(ad, o.al(f"{ad[0]}010", s, "S"))
    if ad[0] in "uv" and ad[1:].isdigit() and int(ad[1:]) != 250 or ad[0] in "tz" and ad[1:].isdigit() and int(ad[1:]) in STR:
        return k(ad, o.al(ad, s, "S"))
    return g(ad, o.al(ad, s, "S"))


def kaynak(urun: str, ad: str, kay: int = 0) -> str:
    """Katalogdaki "kaynak": ham ya da türetilmenin kısa açıklaması."""
    H = {"sst": "deniz ve kara maskesiyle " + ("yüzey sıcaklığı; buz payı %15 ve üstü çıkarıldı" if urun == "gfs" else "yüzey (skin) sıcaklığı; −1,8 °C altı" + (" ve buzlu" if urun == "ifs" else "") + " su çıkarıldı") + "; 0. saat",
         "dt": "0. saatteki deniz yüzeyi − o anki 850 hPa sıcaklığı", "deniz": "13 °C fark, 850 hPa'da −8 °C ve altı, 5 m/s rüzgâr, 100 km su üstü yol koşullarından sağlananların sayısı",
         "su": "925 ve 850 hPa ortalama rüzgârının geldiği yönde kesintisiz su yolu, en çok 600 km", "ivt": "1000–300 hPa, 8 düzeyden kütle ağırlıklı toplam", "ivtu": "1000–300 hPa, 8 düzeyden kütle ağırlıklı toplam", "ivtv": "1000–300 hPa, 8 düzeyden kütle ağırlıklı toplam",
         "yas2": "2 m sıcaklığı, çiy noktası ve yer basıncından", "yas850": "850 hPa sıcaklığı ve özgül neminden", "pv500": "400, 500, 600 hPa alanlarından Ertel PV", "pv300": "250, 300, 400 hPa alanlarından Ertel PV", "pv250": "200, 250, 300 hPa alanlarından Ertel PV"}
    if ad in H:
        return "türetilmiş: " + H[ad]
    if ad == "sifir" and urun != "gfs":
        return "türetilmiş: 2 m sıcaklığı ve 1000–400 hPa düzeylerinden ilk 0 °C geçişi"
    if ad == "sf" and urun == "gfs":
        return "türetilmiş: 6 saatlik yağış × kar biçiminde yağış payı"
    if ad == "kar":
        return "türetilmiş: karın su eşdeğeri ÷ yoğunluğu; deniz ve buzul çıkarıldı" if urun == "ifs" else "türetilmiş: kaynağın kar kalınlığı; deniz ve buzul çıkarıldı"
    if ad in ("tp", "sf") and kay:
        return "türetilmiş: koşu başından birikimin gün başındakinden farkı"
    if ad[0] == "r" and urun == "aifs":
        return "türetilmiş: sıcaklık ve özgül nemden"
    if urun == "geort" and ad[:2] == "ws":
        return "türetilmiş: ortalama rüzgâr vektörünün hızı (üye hızlarının ortalaması değil)"
    if ad == "blok":
        return "türetilmiş: 500 hPa yüksekliğinden ters akış, en az 15° boylam"
    return "ham"


def _topla(klasor, urun, X: dict, S: dict, kay: int) -> dict:
    out = {}
    for ad in {a for a, _ in X}:
        iz = {i: (S[ad], np.stack(L)) for (a, i), L in X.items() if a == ad}
        if "y" in iz:                                                      # 0,25° Türkiye kutusu yalnız ilk 10 gün: sonrasında bu ayrıntının bilgisi yok
            n = sum(s <= 240 for s in S[ad])
            iz["y"] = (S[ad][:n], iz["y"][1][:n])
        out[f"{urun}/{ad}"] = hp.yaz(klasor, urun, ad, iz, kaynak(urun, ad, kay))
    return out


def uret(klasor: str, urun: str, kosu: datetime, gun: datetime, ad: str, saatler: list[int]) -> tuple[dict, list[dict]]:
    """Bir işi hesaplar, paketlerini yazar → (katalog kayıtları, eksikler). Okunamayan kare listede olmaz ve eksiklere yazılır."""
    o, X, S, yok = Oku(urun, kosu, gun), {}, [], []
    dilim, ist = ad == "sf" and urun == "gfs", set(saatler)
    for s in range(0, saatler[-1] + 1, 6) if dilim else saatler:
        try:
            K = _kare(o, ad, s)
        except KeyError as e:
            yok.append((s, str(e.args[0])))
            if dilim:                                                      # birikim eksik dilimden sonra bilinemez
                yok += [(x, "önceki dilim eksik") for x in saatler if x > s]
                break
            continue
        if dilim:
            top = K = {a: x + top[a] for a, x in K.items()} if s else K
        if s not in ist:
            continue
        S.append(s)
        for a, x in K.items():
            X.setdefault(a, []).append(x)
    E = [{"urun": urun, "alan": ad, "neden": f"{len(yok)} kare yok: +{yok[0][0]} {yok[0][1]}", "saat": [s for s, _ in yok]}] if yok else []
    return (_topla(klasor, urun, X, {a: S for a, _ in X}, o.kay) if S else {}), E


def uret_topluluk(klasor: str, urun: str, kosu: datetime, gun: datetime, ad: str) -> tuple[dict, list[dict]]:
    o, S, L = Oku(urun, kosu, gun), [], []
    T = saatler(A6, urun, o.kay)
    for s in T:
        try:
            if ad[:2] == "ws" and urun == "geort":
                x = np.hypot(o.al(f"u{ad[2:]}", s, "S"), o.al(f"v{ad[2:]}", s, "S"))
            else:
                x = o.al(ad, s, "S")
        except KeyError:
            continue
        S.append(s)
        L.append(x[KES["S", "k"]])
    E = [{"urun": urun, "alan": ad, "neden": f"{len(T) - len(S)} kare yok", "saat": sorted({*T} - {*S})}] if len(S) < len(T) else []
    return ({f"{urun}/{ad}": hp.yaz(klasor, urun, ad, {"k": (S, np.stack(L))}, kaynak(urun, ad))} if S else {}), E


def uret_blok(klasor: str, urun: str, kosu: datetime, gun: datetime) -> tuple[dict, list[dict], list[dict]]:
    """blok alanı ve olayları. Bir kare bile eksikse süre bilinemez: alan üretilmez."""
    o = Oku(urun, kosu, gun)
    T = [s for s in saatler(A6, urun, o.kay) if s <= 384]
    try:
        Z = np.stack([o.al("z500", s, "S")[::2, ::2] for s in T])          # 86–14° K, 91° B–76° D, 1°
    except KeyError as e:
        return {}, [{"urun": urun, "alan": "blok", "neden": str(e.args[0])}], []
    B, olay = blok_suren(blok_an(Z, hk.ENLEM["S"][::2], 1.0), T, hk.ENLEM["S"][::2], hk.BOYLAM["S"][::2])
    return {f"{urun}/blok": hp.yaz(klasor, urun, "blok", {"k": (T, B[:, 1:72, 1:167])}, kaynak(urun, "blok"))}, [], olay


def uret_iklim(klasor: str, gun: datetime, ad: str) -> dict:
    d = int(ad[1:]) if ad[1:].isdigit() and ad != "t2" else 0
    S = [*C24, *range(264, 385, 24)] if ad == "sst" or d in (100, 50) else [*A6, *range(252, 385, 12), *(range(408, 841, 24) if ad != "t2" else ())] if ad in ("msl", "t2", "t850", "z500", "t500") else [*B12, *range(264, 385, 24), *(range(408, 841, 24) if ad == "z300" else ())]
    an = lambda s: gun + timedelta(hours=s)
    iz = {i: (S, np.stack([iklim(f"sst_{i}", an(s)) for s in S])) for i in "gy"} if ad == "sst" else {"c": (S, np.stack([iklim(ad, an(s)) for s in S]))}
    return {f"iklim/{ad}": hp.yaz(klasor, "iklim", ad, iz, "türetilmiş: ERA5 1990–2019 günlük normallerine uydurulmuş yıllık eğri")}


# --- haftalık ----------------------------------------------------------------------------------------------

def hafta_gunleri(gun: datetime) -> list[list[datetime]]:
    """7G ile aynı haftalar: yarından başlayan beş yedi günlük dilim."""
    return [[gun + timedelta(days=7 * h + 1 + i) for i in range(7)] for h in range(5)]


def hafta_saatleri(urun: str, kosu: datetime, gun: datetime) -> list[list[int]]:
    """Hafta başına kullanılacak geçerlilik saatleri (00 ve 12 UTC): ikisi de koşunun içinde olan günler. ECMWF'te yalnız tam kapsanan haftalar."""
    son, kay = {"ecort": 360, "geort": 840}[urun], int((gun - kosu).total_seconds() // 3600)
    out = []
    for H in hafta_gunleri(gun):
        S = [[int((g - gun).total_seconds() // 3600) + h for h in (0, 12)] for g in H]
        S = [x for x in S if x[-1] + kay <= son]
        out.append(sum(S, []) if S and (urun == "geort" or len(S) == 7) else [])
    return out


def hafta_kisa(h: int, n: int) -> str:
    """Yedi günden azı hesaba giren haftanın "eksik" satırındaki nedeni; koşu haftanın hep sonunda biter."""
    return f"hafta {h + 1}: son {7 - n} gün koşuda yok, ortalama ilk {n} günündür"


def uret_hafta(klasor: str, urun: str, kosu: datetime | None, gun: datetime, ad: str, saatler: list[list[int]]) -> tuple[dict, list[dict]]:
    """urun: ecort, geort ya da iklim (iklimin haftası, verilen saatlerin normalidir). Yedi günden kısa GEFS haftası yazılır ve "eksik" listesine de girer."""
    cik, S, L, E = {"ecort": "ech", "geort": "geh", "iklim": "iklimh"}[urun], [], [], []
    for h, T in enumerate(saatler):
        if not T:
            E.append((h, "koşu haftayı tam kapsamıyor"))
            continue
        try:
            x = np.mean([iklim(ad, gun + timedelta(hours=s)) for s in T] if urun == "iklim" else [Oku(urun, kosu, gun).al(ad, s, "S")[KES["S", "k"]] for s in T], 0)
        except KeyError as e:
            E.append((h, str(e.args[0])))
            continue
        S.append(h)
        L.append(x)
    A = {f"{cik}/{ad}": hp.yaz(klasor, cik, ad, {"c" if urun == "iklim" else "k": (S, np.stack(L))}, "türetilmiş: haftanın 00 ve 12 UTC karelerinin ortalaması")} if S else {}
    E = [(h, f"hafta {h + 1}: {n}") for h, n in E] + [(h, hafta_kisa(h, len(saatler[h]) // 2)) for h in S if urun != "iklim" and len(saatler[h]) < 14]
    return A, [{"urun": cik, "alan": ad, "neden": n, "saat": [h]} for h, n in E]


# --- ECMWF 46 gün -------------------------------------------------------------------------------------------

# kaynaktaki ad → (alan, birim, ölçek, adı). Kaynak 0,1 birime yuvarlıdır; yağış yedi günün toplamıdır (ortalama − sapma, yani model iklimi, yuvarlama payı dışında eksiye düşmüyor)
EC46 = {"msl": ("msln", "hPa", .1, "yer basıncı sapması"), "t2m": ("t2mn", "°C", .05, "2 m sıcaklık sapması"), "yagis": ("tpn", "mm/hafta", .1, "haftalık yağış sapması")}
EC46_URUN = {"ad": "ECMWF 46 gün", "kurum": "ECMWF", "tur": "haftalık", "uye": 101,
             "referans": "ECMWF'in aynı modelle son 20 yıl için yaptığı yeniden tahminlerin aynı haftadaki ortalaması (model iklimi). ERA5 normali değildir.",
             "not": "Üye ortalamasının haftalık sapmasıdır; bu haritada mutlak değer yoktur. Değerler 2,5 derecelik kutuların ortalamasıdır. Haftalar pazartesi başlar. Referansı farklı olduğu için ERA5 normaline göre çizilen haritalarla birebir karşılaştırılmaz."}


def uret_ec46(klasor: str, gun: datetime, kesim: datetime, E: dict) -> tuple[dict, dict, list[dict]]:
    """ECMWF 46 günlük tahminin haftalık sapmaları (`canli7i.oku` çıktısı) → (ürün, alanlar, eksikler). Kare numarası 1'den başlayan hafta sırasıdır; haftalar ürünün kendi listesindedir.

    Alan `b` ızgarasına yalnız kesilir (boylamı 75° D'de biter), değer değişmez; eksik düğüm eksik kalır. Kesimden sonra yayımlanmış ya da başka günün dosyası hatadır."""
    from . import fizik7g as f7
    b, an = E["bilgi"], lambda k: datetime.fromisoformat(E["bilgi"][k].replace("Z", "+00:00"))
    la, lo = hp.dugum("b")
    W = [datetime.fromisoformat(str(w)).replace(tzinfo=timezone.utc) for w in E["hafta"]]
    if b["gun"] != f"{gun:%Y-%m-%d}" or an("yayin") > kesim:
        raise ValueError(f"ec46: dosya {b['gun']} günü için, yayını {b['yayin']}; {gun:%Y-%m-%d} gününde kesim {kesim:%Y-%m-%dT%H:%MZ}")
    if not b.get("sapma") or any(b["birim"].get(k) != x[1] for k, x in EC46.items()):
        raise ValueError("ec46: alanlar beklenen birimde sapma değil")
    if not W or any(w.weekday() for w in W) or any((y - x).days != 7 for x, y in zip(W, W[1:])) or W[0] < an("kosu"):
        raise ValueError("ec46: haftalar pazartesiden başlayan, koşunun içinde tam ve art arda haftalar değil")
    if not (np.array_equal(f7.LA, la) and np.array_equal(f7.LO[:len(lo)], lo)):
        raise ValueError("ec46: ızgara değişmiş")
    A, Y = {}, []
    for k, (alan, birim, olc, ad) in EC46.items():
        x = np.asarray(E[k])
        if x.shape != (len(W), len(f7.LA), len(f7.LO)):
            raise ValueError(f"ec46/{alan}: boyut {x.shape}")
        x = x[:, :, :len(lo)]
        S = [h for h in range(len(W)) if np.isfinite(x[h]).any()]
        Y += [{"urun": "ec46", "alan": alan, "neden": f"hafta {h + 1}: kaynakta yok", "saat": [h + 1]} for h in range(len(W)) if h not in S]
        if S:
            A[f"ec46/{alan}"] = hp.yaz(klasor, "ec46", alan, {"b": ([h + 1 for h in S], x[S])}, "ham: haftalık sapma, 2,5° kutu ortalaması", olc) | {"birim": birim, "ad": ad}
    return EC46_URUN | {"kosu": b["kosu"], "yayin": b["yayin"], "hafta": [[f"{w:%Y-%m-%d}", f"{w + timedelta(days=6):%Y-%m-%d}"] for w in W]}, A, Y


# --- olgular: kare kare ------------------------------------------------------------------------------------

def olgu_kare(urun: str, kosu: datetime, gun: datetime, s: int, dag_n, dag_s) -> tuple[int, list | None, list | None, list | None]:
    """(saat, basınç merkezleri, 500 hPa merkezleri, jet çekirdekleri); alan yoksa None."""
    o, out = Oku(urun, kosu, gun), [s]
    b = "S" if urun == "geort" else "N"
    for ad, bol, esik, dag in (("msl", b, 2.0, dag_s if b == "S" else dag_n), ("z500", "S", 20.0, None)):
        a = o.ham(ad, s, bol)
        out.append(None if a is None else merkezler(a / (100 if ad == "msl" else 1), hk.ENLEM[bol], hk.BOYLAM[bol], esik, dag, 500.0 if ad == "msl" else 800.0))
    u, v = o.ham("u250", s, "S"), o.ham("v250", s, "S")
    out.append(None if u is None or v is None else jetler(u, v, hk.ENLEM["S"], hk.BOYLAM["S"]))
    return tuple(out)
