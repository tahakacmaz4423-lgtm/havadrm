"""Haftalık anomali haritasının sabitleri → havadrm/data/iklim.npz  (≈1–2 dk; psl.noaa.gov, NOAA ve ECMWF arşivleri gerekir)

  normal   1991–2020 günlük normaller (NCEP/NCAR), yıllık ortalama + 3 harmonik; 2,5°, 90K–60G
  fark     model analizi − NCEP yeniden analizi (2025–26 kışı, 5 günde bir; NCEP günlük arşivi Mart 2026'da bitiyor): modelin kendi seviyesi anomali sanılmasın
  dag      yer basıncı 850 hPa'dan düşük yüksek arazi (orada basınç ve 850 hPa haritası gösterilmez)
  kat, tablo  göstergelerin 1991–2020'deki karlı hafta oranını normalin kaç katına çıkardığı
  sd       yorumda kullanılan bölge göstergelerinin 7 günlük ortalamalarının standart sapması (Kasım–Mart, 1991–2020)
"""
from __future__ import annotations

import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.analysis import anomali  # noqa: E402
from havadrm.analysis.climatology import load_era5_snow  # noqa: E402
from havadrm.sources import arsiv  # noqa: E402

PSL = "https://psl.noaa.gov/thredds/dodsC/Datasets/"
F = {"z500": ("pressure/hgt", "hgt", "[5:1:5]"), "msl": ("surface/slp", "slp", ""), "t850": ("pressure/air", "air", "[2:1:2]")}
NLAT, NLON = anomali.SHAPE


def dap(path, var, sel, n):
    """OPeNDAP ASCII → [n, enlem, boylam]"""
    for _ in range(4):
        try:
            tx = httpx.get(f"{PSL}{path}.ascii?{var}.{var}{sel}[0:1:{NLAT - 1}][0:1:143]", timeout=120).text
        except httpx.HTTPError:
            continue
        rows = re.findall(r"^\[\d+\](?:\[\d+\])+, (.*)$", tx, re.M)
        if len(rows) == n * NLAT:
            a = np.array([np.array(r.split(","), float) for r in rows]).reshape(n, NLAT, NLON)
            return a / 100 if var in ("slp", "pres") else a
    raise RuntimeError(path)


def normal(f):
    p, v, lev = F[f]
    a = dap(f"ncep.reanalysis.derived/{p}.day.ltm.1991-2020.nc", v, f"[0:5:364]{lev}", 73)
    x = anomali.harmonics(np.arange(1, 366, 5))
    c, *_ = np.linalg.lstsq(x, a.reshape(73, -1), rcond=None)
    print(f, "uyum artığı", np.abs(a.reshape(73, -1) - x @ c).mean().round(3), flush=True)
    return c.reshape(-1, NLAT, NLON)


def analysis(job):
    """Model analizi (0. saat), 00 ve 12Z ortalaması, NCEP birimlerinde (m, hPa, °C)."""
    m, d = job
    out = {f: [] for f in F}
    for h in (0, 12):
        r = datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc)
        if m == "gfs05":
            t = arsiv._index_one(("ge", arsiv._ge_url(r, 0, 0), set(F), (0, r, 0)))
        else:
            u = arsiv._ec_url(r, 0).replace("/enfo/", "/oper/").replace("-enfo-ef", "-oper-fc")
            t = arsiv._index_one(("ec_fc", u, set(F), (r, 0)))
        for x in t:
            for key, v in arsiv._fetch_one(x, anomali.points()):
                out[key[0]].append(anomali.to_unit(key[0], v))
    return m, d, {f: np.mean(v, axis=0) for f, v in out.items() if len(v) == 2}


def kat(save: dict) -> None:
    """Göstergelerin karlı hafta katları; yalnız kar kaydı değişince: python araclar/iklim_uret.py kat"""
    # bölge göstergelerinin haftalık değişkenliği (desen_egitim.py ile aynı önbellek)
    from desen_egitim import YEARS, download
    fld = {}
    for f, k in (("z500", "z"), ("msl", "p"), ("t850", "t")):
        with ThreadPoolExecutor(6) as ex:
            fld[f] = np.concatenate(list(ex.map(download, [(y, k) for y in YEARS])))
    t = [date(YEARS[0], 1, 1) + timedelta(days=i) for i in range(len(fld["z500"]))]
    doy = np.array([min(x.timetuple().tm_yday, 365) for x in t])
    ok = np.array([x.month in (11, 12, 1, 2, 3) and x.year > 1990 for x in t])
    sd = {}
    snow = load_era5_snow()
    # her günden başlayan 7 günlük pencere: karlı hafta mı ve o tarihin normali
    y = np.array([any(snow.get(d + timedelta(days=j), False) for j in range(-3, 4)) for d in t], float)
    ay = np.array([x.month in (12, 1, 2, 3) and 1991 <= x.year for x in t])
    hs = anomali.harmonics(doy)
    base = np.clip(hs @ np.linalg.lstsq(hs, y, rcond=None)[0], 0.01, 1)
    lift = lambda c: float((y[c & ay].sum() + 15) / (base[c & ay].sum() + 15))        # 15 sanal hafta ile büzülür
    z, kat = {}, {}
    for k, (f, *_) in anomali.BOX.items():
        x = anomali.index(fld[f], k, np.arange(80, 19, -5), np.arange(0, 360, 10)) / (100 if f == "msl" else 1)
        h = anomali.harmonics(doy)
        x = x - h @ np.linalg.lstsq(h, x, rcond=None)[0]
        x = np.convolve(x, np.ones(7) / 7, "same")
        sd[k] = float(x[ok].std())
        z[k] = x / sd[k]
        kat[k + "+"], kat[k + "-"] = lift(z[k] >= anomali.ESIK), lift(z[k] <= -anomali.ESIK)
    print({k: round(v, 2) for k, v in sd.items()})
    cls = lambda v: np.where(v <= -anomali.ESIK, 0, np.where(v >= anomali.ESIK, 2, 1))
    save["tablo"] = np.array([[lift((cls(z["turkiye"]) == a) & (cls(z["soguk"]) == b)) for b in range(3)] for a in range(3)])
    print({k: round(v, 2) for k, v in kat.items()}, "\noluk/sırt × soğuk/ılık\n", save["tablo"].round(2))
    print("rastgele haftada pay", {k: (round(float((z[k][ok] >= anomali.ESIK).mean()), 2), round(float((z[k][ok] <= -anomali.ESIK).mean()), 2)) for k in z})
    save["kat_ad"], save["kat"] = np.array(list(kat)), np.array(list(kat.values()))
    save["sd_ad"], save["sd"] = np.array(list(sd)), np.array(list(sd.values()))
    np.savez_compressed(anomali.DATA, **save)


def main():
    days = [date(2025, 12, 1) + timedelta(days=5 * i) for i in range(21)]
    with ThreadPoolExecutor(3) as ex:
        clim = dict(zip(F, ex.map(normal, F)))

    def obs(job):
        f, d = job
        p, v, lev = F[f]
        i = d.timetuple().tm_yday - 1
        a = dap(f"ncep.reanalysis.dailyavgs/{p}.{d.year}.nc", v, f"[{i}:1:{i}]{lev}", 1)[0]
        return (f, d), a - (273.15 if f == "t850" and a.mean() > 150 else 0)
    with ThreadPoolExecutor(8) as ex:
        ncep = dict(ex.map(obs, [(f, d) for f in F for d in days]))
    with ThreadPoolExecutor(12) as ex:
        an = list(ex.map(analysis, [(m, d) for m in arsiv.MODELS for d in days]))
    # yüksek dağlarda deniz seviyesine indirgenmiş basınç ve yerin altında kalan 850 hPa anlamsızdır
    yer = dap("ncep.reanalysis.derived/surface/pres.sfc.day.ltm.1991-2020.nc", "pres", "[15:1:15]", 1)[0]
    save = {"dag": yer < 850}
    print("dağ maskesi", float(save["dag"].mean().round(3)))
    for f in F:
        c = clim[f]
        if f == "t850" and c[0].mean() > 150:
            c[0] -= 273.15
        s = np.abs(c).max(axis=(1, 2)) / 32000
        save[f"normal_{f}"], save[f"olcek_{f}"] = np.rint(c / s[:, None, None]).astype("int16"), s
        for m in arsiv.MODELS:
            dif = [x[f].reshape(NLAT, NLON) - ncep[(f, d)] for mm, d, x in an if mm == m and f in x]
            b = np.mean(dif, axis=0)
            nh = slice(4, 29)
            print(m, f, len(dif), "gün; ort fark", b[nh].mean().round(2), "|fark|", np.abs(b[nh]).mean().round(2),
                  "günlük saçılma", np.std(dif, axis=0)[nh].mean().round(2), flush=True)
            save[f"fark_{m}_{f}"] = b.astype("float16")
    kat(save)
    print(anomali.DATA.stat().st_size)


if __name__ == "__main__":
    if sys.argv[1:] == ["kat"]:
        with np.load(anomali.DATA) as eski:
            tum = {k: eski[k] for k in eski.files}
        kat(tum)
    else:
        main()
