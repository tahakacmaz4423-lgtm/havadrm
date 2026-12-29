"""7I durum arşivi: ERA5 günlük ortalamaları (1959–2023-01-10) ve yayımlanmış günlük endeksler. Elle çalışır, kaldığı yerden sürer.

  MALLOC_ARENA_MAX=2 python -m araclar.arsiv7i era [ilk son]    ekim–15 mayıs, mevsim başına bir dosya, yeniden eskiye
  python -m araclar.arsiv7i endeks                              NOAA CPC AO/NAO/PNA, BoM RMM
  python -m araclar.arsiv7i denetle [son_egitim]                dosyaların bütünlüğü ve kendi endeks tanımlarımızın yayımlanmış serilerle uyumu
  python -m araclar.arsiv7i maske                               `durum7i._KARA` metnini üretir (bir kez)

ERA5, WeatherBench 2'nin günlük deposundandır (Google Cloud, anonim, zarr; parça 48 gün × 13 düzey) ve `numcodecs` ister; proje bağımlılığı değildir.
Tanımlar `havadrm/analysis/durum7i.py`dedir. Hedef: `.cache/7i_ufuk/{era/YYYY.npz,endeks.npz}`; okuma `durum7i.oku`.
"""
from __future__ import annotations

import base64
import concurrent.futures as cf
import sys
import time
import zlib
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from araclar.arsiv7g import _kilit, _yaz, ac, al
from havadrm.analysis import durum7i as d

KOK = Path(".cache/7i_ufuk")
GUNLUK = "https://storage.googleapis.com/weatherbench2/datasets/era5_daily/1959-2023_01_10-1h-240x121_equiangular_with_poles_conservative.zarr/"
SAAT6 = "https://storage.googleapis.com/weatherbench2/datasets/era5/1959-2023_01_10-6h-240x121_equiangular_with_poles_conservative.zarr/"
DUZEY = (50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 850, 925, 1000)
BAS, GUN_SAYISI, PARCA = date(1959, 1, 1), 23386, 48
YERCEKIMI = 9.80665
# depo değişkeni: (düzeyli mi, {ad: (düzey, çarpan, ek)})
DEGISKEN = {"geopotential": (True, {"z500": (500, 1 / YERCEKIMI, 0), "z50": (50, 1 / YERCEKIMI, 0)}),
            "temperature": (True, {"t850": (850, 1, -273.15)}),
            "u_component_of_wind": (True, {"u250": (250, 1, 0), "u50": (50, 1, 0)}),
            "mean_sea_level_pressure": (False, {"msl": (None, .01, 0)}),
            "total_precipitation_24hr": (False, {"tp": (None, 1000, 0)}),
            "sea_surface_temperature": (False, {"sst": (None, 1, -273.15)}),
            "snow_depth": (False, {"kar": (None, 1, 0)})}


def parca(v: str, k: int, i: np.ndarray) -> dict[str, np.ndarray] | None:
    """Parça k'nin i. günleri, `durum` tanımında. Depoda olmayan parça None."""
    duz, A = DEGISKEN[v]
    b = al(f"{GUNLUK}{v}/{k}{'.0' if duz else ''}.0.0")
    if b is None:
        return None
    with _kilit:
        a = ac(b).reshape((PARCA, 13, 240, 121) if duz else (PARCA, 240, 121))
        G = {ad: ((a[i, DUZEY.index(L)] if duz else a[i]).swapaxes(-1, -2) * c + o, d.WLA, d.WLO) for ad, (L, c, o) in A.items()}
        del a
        return d.durum(G)


def gunler(s: int) -> list[date]:
    """Mevsimin günleri: 1 ekim – 15 mayıs, deponun kapsadığı kadar."""
    g = [date(s - 1, 10, 1) + timedelta(days=k) for k in range((date(s, 5, 15) - date(s - 1, 10, 1)).days + 1)]
    return [t for t in g if 0 <= (t - BAS).days < GUN_SAYISI]


def era(ilk: str = "1960", son: str = "2023") -> None:
    (KOK / "era").mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(4) as ex:
        for s in range(int(son), int(ilk) - 1, -1):
            h, t0 = KOK / "era" / f"{s}.npz", time.time()
            if h.exists():
                continue
            G = gunler(s)
            n = np.array([(t - BAS).days for t in G])
            J = {ex.submit(parca, v, int(k), n[n // PARCA == k] % PARCA): (v, k) for v in DEGISKEN for k in np.unique(n // PARCA)}
            X: dict[str, np.ndarray] = {}
            for q in cf.as_completed(J):
                v, k = J[q]
                if (r := q.result()) is None:
                    print("eksik parça", s, v, k, flush=True)
                    continue
                for ad, x in r.items():
                    if ad not in X:
                        X[ad] = np.full((len(G), *x.shape[1:]), np.nan, "f4")
                    X[ad][n // PARCA == k] = x
            _yaz(h, gun=np.array([str(t) for t in G]), **{ad: d.paketle(ad, x) for ad, x in X.items()})
            print(s, len(G), "gün", round(h.stat().st_size / 1e6, 1), "MB", round(time.time() - t0), "sn", flush=True)


def endeks() -> None:
    """BoM bu aracın isteğini 403 ile geri çevirir; RMM, uygulamanın olağan yoldan indirdiği son dosyadan (`net` önbelleği) okunur. O dosya yoksa RMM alınamaz."""
    from havadrm import net
    from havadrm.sources import mjo, teleconnections as tc
    S = {i: dict(tc.parse_ymd_series(al(tc._obs_url(i)).decode())) for i in tc.INDICES}
    R = mjo.parse_rmm(net._yol(mjo.RMM_URL, None).read_text())
    print("RMM dosyası", net.bilgi(mjo.RMM_URL))
    S |= {k: {r["date"]: r[a] for r in R} for k, a in (("rmm1", "rmm1"), ("rmm2", "rmm2"), ("rmm_g", "amp"))}
    son = max(max(q) for q in S.values())
    G = [BAS + timedelta(days=k) for k in range((son - BAS).days + 1)]
    KOK.mkdir(parents=True, exist_ok=True)
    _yaz(KOK / "endeks.npz", gun=np.array([str(t) for t in G]), **{k: np.array([q.get(t, np.nan) for t in G], "f4") for k, q in S.items()})
    for k, q in S.items():
        a = [t for t in G if t in q]
        print(k, a[0], a[-1], len(a), "eksik (kendi aralığında)", (a[-1] - a[0]).days + 1 - len(a))


SINIR = {"z500": (4300, 6100), "z50": (17500, 21500), "t850": (-60, 45), "msl": (920, 1090), "u250": (-80, 125), "tp": (-.1, 326), "sst": (-3, 36), "kar": (0, 9),
         "u50eq": (-45, 30), "u50_60": (-35, 75), "nino34": (22, 31)}


def _butunluk() -> dict[int, dict]:
    S = {}
    for p in sorted((KOK / "era").glob("????.npz")):
        s, X = int(p.stem), d.oku(p)
        g = X["gun"].astype("datetime64[D]")
        beklenen = gunler(s)
        k = d.kara()
        eksik = {"kar": ~k}
        s0 = np.isnan(X["sst"]).all(0)
        for ad, x in X.items():
            if ad == "gun":
                continue
            alt, ust = np.nanmin(x), np.nanmax(x)
            nan = np.isnan(x) & ~eksik.get(ad, s0 if ad == "sst" else np.zeros(x.shape[1:], bool))
            if nan.any() or not (SINIR[ad][0] <= alt and ust <= SINIR[ad][1]):
                print("DİKKAT", s, ad, "eksik", int(nan.sum()), "aralık", round(float(alt), 2), round(float(ust), 2))
        if len(g) != len(beklenen) or (np.diff(g).astype(int) != 1).any() or str(g[0]) != str(beklenen[0]):
            print("DİKKAT", s, "gün ekseni", g[0], g[-1], len(g))
        S[s] = {"gun": g, "z500": X["z500"], "msl": X["msl"], "ds": s0, "kar": d.kar_ortusu(X["kar"])} | {a: X[a] for a in d.SERI}
    m = {s: int(v["ds"].sum()) for s, v in S.items()}
    print(len(S), "mevsim,", sum(len(v["gun"]) for v in S.values()), "gün,", round(sum(p.stat().st_size for p in (KOK / "era").glob("????.npz")) / 1e6), "MB; denizsiz SST hücresi", sorted(set(m.values())))
    return S


def _r(a: np.ndarray, b: np.ndarray) -> str:
    k = np.isfinite(a) & np.isfinite(b)
    return f"{np.corrcoef(a[k], b[k])[0, 1]:.3f} (n={k.sum()})"


def _aylik(gun: np.ndarray, x: np.ndarray, seri: dict[str, float]) -> tuple[np.ndarray, np.ndarray]:
    """Tamamı arşivde olan ayların ortalaması ile yayımlanmış aylık değer."""
    ay = gun.astype("datetime64[M]")
    A = [a for a in np.unique(ay) if (ay == a).sum() == ((a + np.timedelta64(1, "M")).astype("datetime64[D]") - a.astype("datetime64[D]")).astype(int) and str(a) in seri]
    return np.array([x[ay == a].mean() for a in A]), np.array([seri[str(a)] for a in A])


def denetle(son_egitim: str = "2000") -> None:
    """Normal, ölçek ve yükleme deseni yalnız `son_egitim` ve öncesinden; korelasyonlar sonraki kışlardan."""
    S = _butunluk()
    y = np.concatenate([np.full(len(v["gun"]), s) for s, v in S.items()])
    B = {a: np.concatenate([v[a] for v in S.values()]) for a in ("gun", "z500", "msl", "kar", *d.SERI)}
    e = y <= int(son_egitim)
    X = {a: B[a] - d.normal(d.normal_kur(B["gun"][e], B[a][e]), B["gun"]) for a in ("z500", "msl")}
    E = d.oku(KOK / "endeks.npz")
    j = {g: i for i, g in enumerate(E["gun"])}
    J = np.array([j[str(g)] for g in B["gun"]])
    K = {"ao": ("msl", d.ao_kutu(X["msl"])), "nao": ("z500", d.nao_kutu(X["msl"])), "pna": ("z500", d.pna_nokta(X["z500"]))}
    kis = np.isin(B["gun"].astype("datetime64[M]").astype(int) % 12, (10, 11, 0, 1, 2))
    hafta = lambda x: np.convolve(x, np.ones(7) / 7, "same")
    for a, (alan, kutu) in K.items():
        g = E[a][J]
        iz = d.izdusum(X[alan], d.yukleme(X[alan][e & kis], g[e & kis]))
        t = ~e & kis
        for ad, k in (("kutu", kutu), (f"{alan} izdüşümü", iz)):
            print(a.upper(), ad, "günlük", _r(k[t], g[t]), "7 günlük", _r(hafta(k)[t], hafta(g)[t]))
    n34, qbo = {}, {}
    for r in al("https://www.cpc.ncep.noaa.gov/data/indices/ersst5.nino.mth.91-20.ascii").decode().splitlines()[1:]:
        q = r.split()
        n34[f"{q[0]}-{int(q[1]):02d}"] = float(q[8])
    for r in al("https://www.cpc.ncep.noaa.gov/data/indices/qbo.u50.index").decode().split("STANDARDIZED")[0].splitlines():
        q = [r[:4]] + [r[4 + 7 * i:11 + 7 * i] for i in range(12)]
        if q[0].isdigit():
            qbo |= {f"{q[0]}-{i + 1:02d}": float(v) for i, v in enumerate(q[1:]) if v.strip() and abs(float(v)) < 900}
    for ad, seri, ref in (("nino34", "ERSSTv5", n34), ("u50eq", "CPC QBO 50 hPa", qbo)):
        a, b = _aylik(B["gun"], B[ad], ref)
        print(ad, seri, "aylık", _r(a, b), f"ortalama fark {np.mean(a - b):.2f}, rms {np.sqrt(np.mean((a - b) ** 2)):.2f}")
    for s0, s1 in ((1960, 1978), (1979, 2004), (2005, 2023)):
        m = (y >= s0) & (y <= s1) & (B["gun"].astype("datetime64[M]").astype(int) % 12 == 10)
        if m.any():
            print("Avrasya kar örtüsü payı, kasım", s0, s1, round(float(B["kar"][m].mean()), 3))


def maske() -> None:
    """Kara: ERA5 kara payı ≥ 0,5. Sürekli buz: ağustos 2022 kar su eşdeğeri 0,2 m üstünde (ERA5'te buzul 10 m sabittir)."""
    ksm = ac(al(SAAT6 + "land_sea_mask/0.0")).reshape(240, 121).T
    n = (date(2022, 8, 15) - BAS).days
    kar = ac(al(f"{GUNLUK}snow_depth/{n // PARCA}.0.0")).reshape(PARCA, 240, 121)[n % PARCA].T
    k, b = (d.alan_indir(x, d.WLA, d.WLO, d.NLA, d.NLO) for x in (ksm, kar))
    m = (k >= .5) & (b < .2)
    print(m.sum(), "hücre;", ((k >= .5) & (b >= .2)).sum(), "buzul hücresi dışarıda")
    print(base64.b64encode(zlib.compress(np.packbits(m).tobytes(), 9)).decode())


if __name__ == "__main__":
    {"era": era, "endeks": endeks, "denetle": denetle, "maske": maske}[sys.argv[1]](*sys.argv[2:])
