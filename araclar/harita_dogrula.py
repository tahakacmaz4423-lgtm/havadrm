"""Bitmiş harita paketlerini (7I) kaynağıyla karşılaştırır: paketler Python'daki çözücüyle açılır, ham değerler o anda yeniden indirilen bütün GRIB iletilerinden eccodes ile okunur.

  python -m araclar.harita_dogrula KLASÖR/GÜN [--saat 24,120,216] [--rastgele 120]

Önbellek kullanılmaz. Türetilen alanlar burada `harita_alan`dan bağımsız, nokta nokta yazılmış hesapla yeniden bulunur. Hata, alanın ölçek adımı cinsindendir: yalnız yuvarlama varsa en çok 0,5'tir.
Sonuç yazdırılır ve katalogun yanına dogrula.json olarak konur. İklim alanları özgün ERA5 özetiyle karşılaştırılır (numcodecs varsa); oradaki fark uydurma hatasını da içerir.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from havadrm.analysis import harita_alan as ha
from havadrm.analysis import harita_paket as hp
from havadrm.sources import harita_kaynak as hk

YER = {"İstanbul": (41.0, 29.0), "Ankara": (39.93, 32.86), "İzmir": (38.42, 27.14), "Trabzon": (41.0, 39.72), "Karadeniz": (43.0, 34.0), "Berlin": (52.52, 13.4), "Reykjavik": (64.15, -21.94), "Moskova": (55.75, 37.62),
       "Roma": (41.9, 12.5), "Atlantik ortası": (45.0, -35.0), "Kahire": (30.04, 31.24), "Londra": (51.5, -.13), "Madrid": (40.42, -3.7), "Grönland": (72.0, -40.0), "Kuzey Denizi": (56.0, 3.0), "Akdeniz": (34.5, 28.0)}
EC_KISA = {"msl": ("msl", "prmsl"), "t2": ("2t",), "u10": ("10u",), "v10": ("10v",), "tp": ("tp",), "sf": ("sf",), "td2": ("2d",)}


def _zaman(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


class Taze:
    """Bir ürünün bir karesi için yeniden inen bütün alanlar."""

    def __init__(self, urun: str, kosu: datetime, gun: datetime, kesim: datetime):
        self.urun, self.kosu, self.gun, self.kesim, self.kay = urun, kosu, gun, kesim, int((gun - kosu).total_seconds() // 3600)
        self.dizin, self.dizi, self.say = {}, {}, {"istek": 0, "bayt": 0}
        self.n = {a for a, b in ha.istek(urun) if b == "N"} | {"oro"}

    def tum(self, ad: str, saat: int):
        """(dizi [enlem, boylam], ilk boylam, adım), ileti biriminde."""
        k = (ad, saat)
        if k not in self.dizi:
            import eccodes as ec
            b, adim = "N" if ad in self.n else "S", 0 if ad == "oro" else saat + self.kay
            url, ix = hk.dosya(self.urun, self.kosu, adim, b, hk.yayilim(ad))
            if ix not in self.dizin:
                self.dizin[ix] = hk._dizin(ix)
            from havadrm.sources import arsiv
            yer = hk.bul(self.urun, self.dizin[ix], {ad}, adim, lambda: int(arsiv._get(url, head=True).headers["content-length"]))[ad]
            m = hk.ileti(url, *yer, self.kesim, self.say)
            h = ec.codes_new_from_message(m)
            try:
                g = lambda x: ec.codes_get(h, x)
                an = datetime.strptime(f"{g('dataDate')}{g('dataTime'):04d}", "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
                if an != self.kosu or g("endStep") != adim or ad in EC_KISA and g("shortName") not in EC_KISA[ad] or ad[1:].isdigit() and ad not in EC_KISA and g("level") != int(ad[1:]):
                    raise ValueError(f"{ad} +{saat}: yanlış ileti {an} {g('endStep')} {g('shortName')} {g('level')}")
                ec.codes_set(h, "missingValue", 1e20)
                v = ec.codes_get_values(h).reshape(g("Nj"), g("Ni"))
                self.dizi[k] = np.where(np.abs(v) > 9e19, np.nan, v), g("longitudeOfFirstGridPointInDegrees"), g("iDirectionIncrementInDegrees")
            finally:
                ec.codes_release(h)
        return self.dizi[k]

    def v(self, ad: str, saat: int, la, lo):
        """Düğümdeki ham değer; istenen nokta düğüm değilse hata."""
        a, lo0, d = self.tum(ad, saat)
        j, i = (90 - np.asarray(la, float)) / d, ((np.asarray(lo, float) - lo0) % 360) / d
        if max(np.abs(j - np.rint(j)).max(), np.abs(i - np.rint(i)).max()) > 1e-6:
            raise ValueError(f"{ad}: nokta kaynağın düğümü değil")
        return a[np.rint(j).astype(int), np.rint(i).astype(int) % a.shape[1]]


def es(t, buz=False):
    return 6.1121 * math.exp((22.587 * t / (t + 273.86)) if buz else (17.502 * t / (t + 240.97)))


def islak(t, q, p):
    from scipy.optimize import brentq
    r = max(q, 0) / (1 - max(q, 0))
    f = lambda x: (1004.7 + 1846 * r) * (t - x) - (2.501e6 - 2361 * x) * (.622 * es(x) / (p - es(x)) - r)
    return t if f(t) >= 0 else brentq(f, t - 60, t, xtol=1e-7)


def yol_tek(T: Taze, s: int, la: float, lo: float, sst):
    """Tek noktadan su üstü yol (km) ve yol boyunca ortalama su sıcaklığı."""
    yol = isi = n = 0
    deniz_oldu, kara, ic = False, 0, 0

    def ruz(a, b):
        j, i = min((86 - a) / .25, 287.999), min((b + 91) / .25, 667.999)
        J, I, f, e = int(j), int(i), j % 1, i % 1
        out = []
        for c in "uv":
            q = 0
            for x, w in (((J, I), (1 - f) * (1 - e)), ((J, I + 1), (1 - f) * e), ((J + 1, I), f * (1 - e)), ((J + 1, I + 1), f * e)):
                q += w * sum(float(T.v(f"{c}{d}", s, 86 - .25 * x[0], -91 + .25 * x[1])) for d in (850, 925)) / 2
            out.append(q)
        return out
    for k in range(70):
        t = sst(86 - .25 * np.rint((86 - la) / .25), -91 + .25 * np.rint((lo + 91) / .25))
        if np.isfinite(t):
            deniz_oldu, kara, isi, n = True, 0, isi + t, n + 1
            yol += 10 if k else 0
        elif deniz_oldu:
            kara += 1
            if kara > 1:
                break
        else:
            ic += 1
            if ic > 10:
                break
        if yol >= 600:
            break
        x, y = ruz(la, lo)
        h = math.hypot(x, y)
        if h < 1:
            break
        km = math.radians(1) * 6371.229
        la, lo = la - y / h * 10 / km, lo - x / h * 10 / km / math.cos(math.radians(la))
    return (yol, isi / n) if deniz_oldu else (math.nan, math.nan)


def beklenen(T: Taze, ad: str, s: int, la, lo) -> np.ndarray:
    """Alanın sözleşme birimindeki değeri, yalnız taze iletilerden."""
    u, V = T.urun, lambda a, x=s: T.v(a, x, la, lo)
    C = lambda a, x=s: V(a, x) - 273.15

    def sst(x=la, y=lo):
        t, kara = T.v("skt", 0, x, y) - 273.15, T.v("lsm", 0, x, y)
        buz = 0 if u == "aifs" else np.nan_to_num(T.v("buz", 0, x, y))
        return np.where((kara >= .5) | (t < -1.8) | (buz >= (.15 if u == "gfs" else .05)), np.nan, t)
    her = lambda f, *X: np.array([f(*(float(x[i]) for x in X)) for i in range(len(la))])
    if ad in ("tp", "sf"):
        if s == 0:
            return np.zeros(len(la))
        if u == "gfs" and ad == "sf":
            return sum(V("tp6", x) * V("cs", x) for x in range(6, s + 1, 6))
        c = 1000 if u == "ifs" else 1
        return V(ad) * c if not T.kay else np.maximum((V(ad) - V(ad, 0)) * c, 0)
    if ad == "sst":
        return sst()
    if ad == "dt":
        return sst() - C("t850")
    if ad in ("deniz", "su"):
        Y = np.array([yol_tek(T, s, float(a), float(b), sst) for a, b in zip(la, lo)])
        if ad == "su":
            return Y[:, 0]
        x = np.where(np.isfinite(sst()), sst(), Y[:, 1])
        return np.where(np.isfinite(Y[:, 0]), 1.0 * (x - C("t850") >= 13) + (C("t850") <= -8) + (np.hypot(V("u850"), V("v850")) >= 5) + (Y[:, 0] >= 100), np.nan)
    if ad == "kar":
        if u == "gfs":
            return np.where((V("lsm", 0) >= .5) & (V("toprak", 0) < 15.5), V("kar") * 100, np.nan)
        kom = np.max([T.v("sd", s, la + .25 * y, lo + .25 * x) for x in (-1, 0, 1) for y in (-1, 0, 1)], 0)
        return np.where((V("lsm", 0) >= .5) & (V("sd") < 1.5) & (kom < 9.99), V("sd") * 1e5 / V("rsn"), np.nan)
    if ad == "yas2":
        q = lambda td, p: .622 * es(td) / (p - .378 * es(td))
        return her(lambda t, td, p: islak(t, q(td, p), p), C("t2"), C("td2"), V("sp") / 100)
    if ad == "yas850":
        return her(lambda t, q: islak(t, q, 850), C("t850"), V("q850"))
    if ad == "cin":
        return np.where(np.abs(V("cin")) < 1, 0, V("cin"))
    if ad == "sifir" and u != "gfs":
        P = (1000, 925, 850, 700, 600, 500, 400)
        t, z, t2, sp, h = [C(f"t{p}") for p in P], [V(f"z{p}") for p in P], C("t2"), V("sp") / 100, V("oro") / 9.80665

        def tek(i):
            S = [(h[i], t2[i])] + [(b[i], a[i]) for p, a, b in zip(P, t, z) if p < sp[i] - 1 and b[i] > h[i]]
            for (z0, t0), (z1, t1) in zip(S, S[1:]):
                if t0 > 0 >= t1:
                    return z0 + (z1 - z0) * t0 / (t0 - t1)
            return math.nan if S[-1][1] > 0 else 0
        return np.array([tek(i) for i in range(len(la))])
    if ad[:3] == "ivt":
        P = [300, 400, 500, 600, 700, 850, 925, 1000]
        q, sp = [V(f"q{p}") for p in P], V("sp") / 100

        def top(c):
            w = [V(f"{c}{p}") for p in P]
            out = []
            for i in range(len(la)):
                x = np.unique(np.concatenate([np.linspace(300, min(sp[i], 1000), 1500), [p for p in P if p <= sp[i]]]))
                out.append(np.trapezoid(np.interp(x, P, [a[i] * b[i] for a, b in zip(q, w)]), x) * 100 / 9.80665)
            return np.array(out)
        return top("u") if ad == "ivtu" else top("v") if ad == "ivtv" else np.hypot(top("u"), top("v"))
    if ad[:2] == "pv":
        p = int(ad[2:])
        A, B = {500: (400, 600), 300: (250, 400), 250: (200, 300)}[p]
        th = lambda q, x=la, y=lo: T.v(f"t{q}", s, x, y) * (1000 / q) ** .2857
        W = lambda c, q, x=la, y=lo: T.v(f"{c}{q}", s, x, y)
        # ln p'de ikinci derece eğrinin orta düzeydeki eğimi
        egim = lambda f: np.array([np.polyval(np.polyder(np.polyfit(np.log([A / p, 1, B / p]), k, 2)), 0) for k in np.stack([f(A), f(p), f(B)], 1)]) / (p * 100)
        f, a = np.radians(la), 6371229.0
        dx, dy = 2 * a * np.cos(f) * math.radians(.5), 2 * a * math.radians(.5)
        zeta = (W("v", p, la, lo + .5) - W("v", p, la, lo - .5)) / dx - (W("u", p, la + .5) - W("u", p, la - .5)) / dy + W("u", p) * np.tan(f) / a
        tx, ty = (th(p, la, lo + .5) - th(p, la, lo - .5)) / dx, (th(p, la + .5) - th(p, la - .5)) / dy
        return -9.80665e6 * ((zeta + 2 * 7.292e-5 * np.sin(f)) * egim(th) - egim(lambda q: W("v", q)) * tx + egim(lambda q: W("u", q)) * ty)
    if ad[0] == "r" and u == "aifs":
        p = int(ad[1:])

        def nem(t, q):
            k = min(max((t + 23) / 23, 0), 1) ** 2
            return 100 * q * p / (.622 + .378 * q) / (k * es(t) + (1 - k) * es(t, True))
        return her(nem, C(f"t{p}"), V(f"q{p}"))
    if ad[:2] == "ws" and u == "geort":
        return np.hypot(V("u" + ad[2:]), V("v" + ad[2:]))
    if ad.endswith("hpa"):
        return V(ad[0] + "010")
    x = V(ad)
    if ad in ("msl", "msls"):
        return x / 100
    return x - 273.15 if ad[0] == "t" and ad[1].isdigit() and not hk.yayilim(ad) else x


def noktalar(iz: str, n: int, tohum: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    g, r = hp.IZGARA[iz], np.random.default_rng(tohum)
    J, I = r.integers(0, g["ny"], n), r.integers(0, g["nx"], n)
    for la, lo in YER.values():
        j, i = round((g["la"] - la) / g["d"]), round((lo - g["lo"]) / g["d"])
        if 0 <= j < g["ny"] and 0 <= i < g["nx"]:
            J, I = np.append(J, j), np.append(I, i)
    return J, I, g["la"] - g["d"] * J, g["lo"] + g["d"] * I


def kare_oku(klasor: Path, x: dict, iz: str, saat: int) -> np.ndarray:
    n = 0
    for k, p, _ in x[iz]["p"]:
        if saat in x[iz]["saat"][n:n + k]:
            return hp.coz(json.loads((klasor / p).read_text()), x["olcek"], x["ekle"])[x[iz]["saat"][n:n + k].index(saat)]
        n += k
    raise KeyError(saat)


def olc(a: np.ndarray, b: np.ndarray, olcek: float) -> list:
    """[en büyük hata (adım), karşılaştırılan nokta, eksiklik uyuşmazlığı]"""
    e = np.abs(a - b)[np.isfinite(a) & np.isfinite(b)] / olcek
    return [round(float(e.max()), 3) if len(e) else 0.0, len(e), int((np.isfinite(a) != np.isfinite(b)).sum())]


def is_kare(klasor: Path, urun: str, s: int, n: int) -> tuple[dict, dict]:
    """Bir ürünün bir karesindeki bütün alanlar ve basınç merkezleri."""
    hk.basla()
    K = hp.katalog_oku(klasor)
    T = Taze(urun, _zaman(K["urun"][urun]["kosu"]), _zaman(K["gun"] + "T00:00Z"), _zaman(K["kesim"]))
    out = {}
    for ad, x in K["alan"].items():
        if ad.split("/")[0] != urun:
            continue
        ad = ad.split("/")[1]
        for iz in [i for i in hp.IZGARA if i in x and s in x[i]["saat"]]:
            J, I, la, lo = noktalar(iz, min(n, 40) if ad in ("deniz", "su") else n, 1000 * s + len(ad))
            a = kare_oku(klasor, x, iz, s)[J, I]
            if ad == "blok":                                               # ters akış koşulu; genişlik ve süre ölçütü burada yinelenmez
                z = lambda d: np.where(np.abs(la + d) <= 90, T.v("z500", s, np.clip(la + d, -90, 90), lo), np.nan)
                kos = (la >= 45) & (la <= 70) & (z(0) - z(-15) > 0) & (z(15) - z(0) < -150)
                out[ad, iz] = [float(((a > 0) & ~kos).sum()), len(a), 0]
            else:
                out[ad, iz] = olc(a, beklenen(T, ad, s, la, lo), x["olcek"])
    O = json.loads((klasor / "olgu.json").read_text(encoding="utf-8"))["merkez"].get(urun, {}).get("msl", {}).get(str(s), [])
    h = []
    for la, lo, p, tur, *_ in O:                                           # merkez kendi düğümünde ve çevresindeki sekiz düğümden daha uçta mı
        d = .5 if urun == "geort" else .25
        q = np.array([[float(T.v("msl", s, la + d * y, lo + d * x)) / 100 for x in (-1, 0, 1)] for y in (-1, 0, 1)])
        h.append((abs(q[1, 1] - p) / .1, (q.min() if tur == "A" else q.max()) == q[1, 1]))
    if O:
        out["olgu merkez msl", "düğüm"] = [round(max(e for e, _ in h), 3), len(h), sum(not u for _, u in h)]
    return out, T.say


def is_hafta(klasor: Path, urun: str, n: int) -> tuple[dict, dict]:
    hk.basla()
    K = hp.katalog_oku(klasor)
    cik, gun = {"ecort": "ech", "geort": "geh"}[urun], _zaman(K["gun"] + "T00:00Z")
    T, out = Taze(urun, _zaman(K["urun"][urun]["kosu"]), gun, _zaman(K["kesim"])), {}
    for ad in ha.HAFTA_ALAN:
        x = K["alan"].get(f"{cik}/{ad}")
        if not x:
            continue
        for h in x["k"]["saat"][-1:]:                                      # son hafta: koşunun ucunda gün sayısı da denetlenir
            J, I, la, lo = noktalar("k", n, h)
            S = [24 * (7 * h + 1 + d) + c for d in range(K["urun"][cik]["gun_sayisi"][h]) for c in (0, 12)]
            b = []
            for s in S:
                b.append(beklenen(T, ad, s, la, lo))
                T.dizi.clear()
            out[ad, f"k hafta {h + 1}"] = olc(kare_oku(klasor, x, "k", h)[J, I], np.mean(b, 0), x["olcek"])
    return out, T.say


def is_iklim(klasor: Path, saatler: list[int], n: int) -> tuple[dict, dict] | None:
    """Özgün ERA5 özetiyle fark (alanın adımı cinsinden)."""
    try:
        from numcodecs import Blosc
    except ImportError:
        return None
    import httpx

    from araclar import harita_iklim as hi
    K, say, out, C = hp.katalog_oku(klasor), {"istek": 0, "bayt": 0}, {}, {}
    F = None

    def parca(u):
        if u not in C:
            r = httpx.get(u, timeout=120, headers={"User-Agent": "python-httpx"}).raise_for_status()
            say["istek"] += 1
            say["bayt"] += len(r.content)
            C[u] = Blosc().decode(r.content)
        return C[u]
    for ad, x in K["alan"].items():
        u, ad = ad.split("/")
        if u != "iklim":
            continue
        for iz in [i for i in hp.IZGARA if i in x]:
            E = []
            for s in [s for s in saatler if s in x[iz]["saat"]]:
                J, I, la, lo = noktalar(iz, n, s)
                an = _zaman(K["gun"] + "T00:00Z") + timedelta(hours=s)
                q = an.timetuple().tm_yday - 1
                if ad == "sst":
                    b = np.frombuffer(parca(hi.DEN + f"1.{q // 3}.0.0"), "<f4").reshape(-1, 3, 721, 1440)[0, q % 3][np.rint((90 - la) / .25).astype(int), np.rint(lo % 360 / .25).astype(int) % 1440] - 273.15
                else:
                    v = {"msl": "mean_sea_level_pressure", "t2": "2m_temperature"}.get(ad) or {"t": "temperature", "z": "geopotential"}[ad[0]]
                    l = None if ad in ("msl", "t2") else hi.DUZEY.index(int(ad[1:]))
                    b = np.frombuffer(parca(hi.ATM + f"{v}/0.{q // 30}." + ("" if l is None else f"{l // 3}.") + "0.0"), "<f4").reshape((4, 30) + (() if l is None else (3,)) + (240, 121))[an.hour // 6, q % 30]
                    b = (b if l is None else b[l % 3])[np.rint(lo % 360 / 1.5).astype(int) % 240, np.rint((la + 90) / 1.5).astype(int)].astype(float)
                    b = b / 100 if ad == "msl" else b / 9.80665 if ad[0] == "z" else b - 273.15
                if x.get("donem") == hi.YENI:                                     # paket 1991–2020 normalidir: özgün 1990–2019 özetine dönem farkı eklenir
                    F = F if F is not None else hi.donem_farki()
                    b = b + np.array([hi.fark_al(F, ad, an.date(), np.array([p]), np.array([q]))[0, 0] for p, q in zip(la, lo)])
                E.append(olc(kare_oku(klasor, x, iz, s)[J, I], b, x["olcek"]))
            if E:
                out[ad, iz] = [max(e[0] for e in E), sum(e[1] for e in E), sum(e[2] for e in E)]
    return out, say


def is_fizik(klasor: Path, s: int) -> tuple[dict, dict]:
    """Türetme yöntemlerinin GFS'in kendi alanlarıyla sınanması (30° K'in kuzeyi). PV: paketlerde kullanılan düzeylerden hesaplanıp GFS'in 2 PVU yüzeyine (ln p, ln PV'de doğrusal) taşınan değer 2'ye yakın olmalıdır.
    Donma düzeyi: GFS sıcaklık kesitinden bulunan yükseklik ile GFS'in 0 °C düzeyinin farkı (ikisi de sıfırdan büyükken) ve ikisinin de "sütun 0 °C altında" dediği düğüm payı."""
    hk.basla()
    K = hp.katalog_oku(klasor)
    T = Taze("gfs", _zaman(K["urun"]["gfs"]["kosu"]), _zaman(K["gun"] + "T00:00Z"), _zaman(K["kesim"]))

    def S(ad, x=s):
        a, lo0, d = T.tum(ad, x)
        a = hk._kes(a, lo0, d, "S").astype(float)
        T.dizi.clear()
        return a
    P, la = (100, 150, 200, 250, 300, 400, 500, 600, 700), hk.ENLEM["S"]
    A = {c: {p: S(f"{c}{p}") for p in P} for c in "tuv"}
    Q = np.stack([ha.pv(*(A[c] for c in "tuv"), P[i - 1:i + 2], la, .5) for i in range(1, len(P) - 1)])
    M, y = np.log(np.array(P[1:-1], float)), np.log(S("pvp") / 100)
    m = (la >= 30)[:, None] & (y > M[0]) & (y < M[-1]) & np.isfinite(Q).all(0)
    J, I = np.nonzero(m)
    i = np.searchsorted(M, y[m]) - 1
    f, a, b = (y[m] - M[i]) / (M[i + 1] - M[i]), np.maximum(Q[i, J, I], .01), np.maximum(Q[i + 1, J, I], .01)
    q = np.exp(np.log(a) * (1 - f) + np.log(b) * f)
    D = ha.DONMA_P
    x = ha.donma({p: S(f"t{p}") - 273.15 for p in D}, {p: S(f"z{p}") for p in D}, S("sp") / 100, S("t2") - 273.15, S("oro", 0))
    k = S("sifir")
    g = (x > 0) & (k > 0)
    return {"saat": s, "pv_2pvu_yuzeyinde": {"nokta": len(q), "%10-25-50-75-90": [round(float(v), 2) for v in np.quantile(q, [.1, .25, .5, .75, .9])]},
            "donma_gfs": {"nokta": int(g.sum()), "ortalama_fark_m": round(float((x - k)[g].mean()), 1), "mutlak_fark_m_%50-90-99": [round(float(v)) for v in np.quantile(np.abs(x - k)[g], [.5, .9, .99])], "ikisi_de_0": round(float(((x == 0) & (k == 0)).mean()), 3), "yalniz_biri_0": round(float(((x == 0) != (k == 0)).mean()), 3)}}, T.say


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("klasor", type=Path)
    a.add_argument("--saat", default="66,24,120,216")
    a.add_argument("--rastgele", type=int, default=120)
    a = a.parse_args()
    t0, S = time.time(), [int(x) for x in a.saat.split(",")]
    K, R, say = hp.katalog_oku(a.klasor), {}, {"istek": 0, "bayt": 0}
    with ProcessPoolExecutor(4, mp_context=get_context("spawn"), max_tasks_per_child=2) as ex:
        F = [(u, ex.submit(is_kare, a.klasor, u, s, a.rastgele)) for s in (0, *S) for u in (*ha.TEK, *ha.TOP) if u in K["urun"]]
        F += [({"ecort": "ech", "geort": "geh"}[u], ex.submit(is_hafta, a.klasor, u, a.rastgele)) for u in ha.TOP if u in K["urun"]]
        Z = [ex.submit(is_fizik, a.klasor, s) for s in (24, 120)] if "gfs" in K["urun"] else []
        F.append(("iklim", ex.submit(is_iklim, a.klasor, S, a.rastgele)))
        for u, f in F:
            if (x := f.result()) is None:
                print("iklim karşılaştırılmadı: numcodecs yok", flush=True)
                continue
            for (ad, iz), (e, n, y) in x[0].items():
                q = R.setdefault(f"{u}/{ad}", {}).setdefault(iz, [0.0, 0, 0])
                R[f"{u}/{ad}"][iz] = [max(q[0], e), q[1] + n, q[2] + y]
            for k in say:
                say[k] += x[1][k]
        fizik = []
        for z in Z:
            x, y = z.result()
            fizik.append(x)
            print("yöntem sınaması", x, flush=True)
            for k in say:
                say[k] += y[k]
    ham, tur = [], []
    for ad in sorted(R):
        k = K["alan"].get(ad, {}).get("kaynak", "")
        print(f"{ad:22s}", "  ".join(f"{iz}: {e:.3f} adım, {n} nokta" + (f", {y} UYUŞMAZLIK" if y else "") for iz, (e, n, y) in R[ad].items()), "" if k == "ham" else "(türetilmiş)", flush=True)
        if not ad.startswith("iklim/"):
            (ham if k == "ham" else tur).append(max(e for e, *_ in R[ad].values()))
    bilinen = {f"{a}" for a in K["alan"] if a.split("/")[0] in {*ha.TEK, *ha.TOP, "ech", "geh", "iklim"}}
    kalan = sorted(bilinen - set(R))
    O = {"sema": 1, "an": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}", "saat": [0, *S], "birim": "ölçek adımı; [en büyük hata, nokta sayısı, eksiklik uyuşmazlığı]", "alan": R, "en_buyuk": {"ham": max(ham, default=None), "turetilmis": max(tur, default=None)}, "yontem": fizik, "karsilastirilmayan": kalan, "indirme": say}
    with hp.kilit(a.klasor):
        hp._atomik(a.klasor / "dogrula.json", json.dumps(O, ensure_ascii=False, separators=(",", ":")))
    print("en büyük hata (adım): ham", O["en_buyuk"]["ham"], "türetilmiş", O["en_buyuk"]["turetilmis"], "| uyuşmazlık", sum(y for x in R.values() for *_, y in x.values()), "| karşılaştırılmayan", kalan, "|", say, round(time.time() - t0), "sn")


if __name__ == "__main__":
    main()
