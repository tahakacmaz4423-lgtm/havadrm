"""Bölgesel desen → İstanbul karı ilişkisini NCEP/NCAR yeniden analizinden (1991–2020) öğrenir.

  python araclar/desen_egitim.py    → havadrm/data/desen.json   (≈1–2 dk, psl.noaa.gov erişimi gerekir)
Doğrulama: her kış dışarıda bırakılır; beceri o tarihin normaline (ERA5 kar günü oranı) göre Brier becerisidir.
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.analysis.climatology import load_era5_snow, son_kislar  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "havadrm" / "data"
BASE = "https://psl.noaa.gov/thredds/dodsC/Datasets/ncep.reanalysis.dailyavgs/"
FIELDS = {"z": ("pressure/hgt", "hgt", "[5]"), "p": ("surface/slp", "slp", ""),
          "t": ("pressure/air", "air", "[2]"), "s": ("surface/air.sig995", "air", "")}
YEARS = range(1990, 2021)
# gösterge: (alan, [(işaret, [(enlem, boylam), ...]), ...]); alan z=500 hPa yükseklik, p=basınç, t=850 hPa, s=yüzey sıcaklığı
DAILY = {
    "sirt": ("z", [(1, [(55, -10), (60, 0)])]),
    "oluk": ("z", [(-1, [(40, 20), (40, 30)])]),
    "ncp": ("z", [(1, [(55, 0), (55, 10)]), (-1, [(45, 50), (45, 60)])]),
    "balkan": ("t", [(-1, [(45, 20), (45, 30)])]),
    "rusya": ("t", [(-1, [(50, 40), (55, 30)])]),
    "poyraz": ("p", [(1, [(50, 30)]), (-1, [(40, 30)])]),
}
WEEKLY = {
    "sirt": ("p", [(1, [(55, -10), (60, 0)])]),
    "poyraz": ("p", [(1, [(50, 30)]), (-1, [(40, 30)])]),
    "balkan": ("s", [(-1, [(45, 20), (45, 30)])]),
    "rusya": ("s", [(-1, [(50, 40), (55, 30)])]),
    "turkiye": ("s", [(-1, [(40, 30)])]),
    "ncp": ("p", [(1, [(55, 0), (55, 10)]), (-1, [(45, 50), (45, 60)])]),
}


def download(job):
    y, k = job
    cache = Path(".cache") / f"ncep_{k}_{y}.npy"
    if cache.exists():
        return np.load(cache)
    path, var, lev = FIELDS[k]
    n = 365 if y % 4 == 0 else 364
    url = f"{BASE}{path}.{y}.nc.ascii?{var}.{var}[0:1:{n}]{lev}[4:2:28][0:4:143]"
    for _ in range(3):
        rows = re.findall(r"^\[\d+\](?:\[\d+\])+, (.*)$", httpx.get(url, timeout=90).text, re.M)
        if len(rows) == (n + 1) * 13:
            a = np.array([[float(v) for v in r.split(",")] for r in rows]).reshape(n + 1, 13, 36)
            cache.parent.mkdir(exist_ok=True)
            np.save(cache, a.astype(np.float32))
            return a
    raise RuntimeError(f"{y} {k} indirilemedi")


def index(fields, spec):
    f, terms = spec
    return sum(s * np.mean([fields[f][:, int((80 - la) / 5), int((lo % 360) / 10)] for la, lo in pts], axis=0)
               for s, pts in terms)


def smooth(x, n):
    return np.convolve(x, np.ones(n) / n, "same")


def fit(X, y, off, lam=20.0):
    b, pen = np.zeros(X.shape[1]), np.eye(X.shape[1]) * lam
    pen[0, 0] = 0
    for _ in range(15):
        p = 1 / (1 + np.exp(-(X @ b + off)))
        b = b + np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + pen, X.T @ (y - p) - pen @ b)
    return b


def guncel(n: int) -> np.ndarray:
    """Son 30 kışta gün numarasına göre, ortasında o gün olan n günlük pencerede kar günü görülme oranı (±10 gün)."""
    kis = son_kislar(load_era5_snow())
    G = sorted(kis)
    y = np.array([kis[d] for d in G], float)
    if n > 1:
        y = np.array([y[max(0, i - n // 2):i + n // 2 + 1].max() for i in range(len(y))])
    doy = np.array([min(d.timetuple().tm_yday, 365) - 1 for d in G])
    return np.array([y[np.abs((doy - k + 182) % 365 - 182) <= 10].mean() for k in range(365)])


def main():
    jobs = [(y, k) for k in FIELDS for y in YEARS]
    with ThreadPoolExecutor(6) as ex:
        res = dict(zip(jobs, ex.map(download, jobs)))
    fields = {k: np.concatenate([res[(y, k)] for y in YEARS]) for k in FIELDS}
    if fields["p"].mean() > 2000:
        fields["p"] = fields["p"] / 100
    for k in "ts":
        if fields[k].mean() > 100:
            fields[k] = fields[k] - 273.15
    days = [date(1990, 1, 1) + timedelta(i) for i in range(len(fields["z"]))]
    doy = np.array([min(d.timetuple().tm_yday, 365) - 1 for d in days])
    near = lambda k: np.abs((doy - k + 182) % 365 - 182) <= 10
    snow = set(json.loads((DATA / "era5_istanbul_snow.json").read_text())["snow_days"])
    y = np.array([d.isoformat() in snow for d in days], float)
    yw = np.array([y[max(0, i - 3):i + 4].max() for i in range(len(y))])
    era = np.array([1991 <= d.year for d in days])
    sel = np.where(era & np.isin([d.month for d in days], (12, 1, 2, 3)))[0]
    sel = sel[sel < len(y) - 5]
    win = np.array([d.year + (d.month > 6) for d in days])[sel]
    out = {"source": "NCEP/NCAR yeniden analizi + ERA5 kar günleri, 1991–2020"}
    kis_hep = np.array([d.year + (d.month > 6) for d in days])
    ayri = {}                                                   # {kış: o kış hiç görülmeden kurulan desen}; araclar/vade_olcum.py bununla sınar
    for name, specs, n, target in (("daily", DAILY, 3, y), ("weekly", WEEKLY, 7, yw)):
        rec = {"smooth": n, "index": {}}
        ham = {k: index(fields, spec) for k, spec in specs.items()}

        def hazirla(haric=None):
            """Normal, ölçek ve kar sıklığı `haric` kışı görülmeden: (tasarım matrisi, kar sıklığı, [normal], [ölçek])"""
            al = era & (kis_hep != haric)
            yakin = [near(k) for k in range(365)]
            base_all = np.array([target[q & al].mean() for q in yakin])
            cols, C, SD, gor = [np.ones(len(sel))], [], [], win != haric
            for raw in ham.values():
                clim = np.array([raw[q & (kis_hep != haric)].mean() for q in yakin])
                clim = np.array([clim[np.arange(d - 10, d + 11) % 365].mean() for d in range(365)])
                a = smooth(raw - clim[doy], n)[sel]
                SD.append(float(a[gor].std())), C.append(clim)
                cols.append(a / SD[-1])
            return np.column_stack(cols), base_all, C, SD
        t = target[sel]
        logit = lambda x: np.log(x / (1 - x))
        p, base = np.zeros(len(t)), np.zeros(len(t))
        for q in np.unique(win):
            te = win == q
            X, ba, C, SD = hazirla(q)
            off = logit(ba[doy[sel]])
            b = fit(X[~te], t[~te], off[~te])
            p[te], base[te] = 1 / (1 + np.exp(-(X[te] @ b + off[te]))), ba[doy[sel]][te]
            if name == "daily":
                ayri[int(q)] = {"intercept": float(b[0]), "base": ba.tolist(), "index": {k: {"field": s[0], "terms": s[1], "sd": sd, "clim": c.tolist(), "coef": float(v)}
                                                                                       for (k, s), sd, c, v in zip(specs.items(), SD, C, b[1:])}}
        X, base_all, C, SD = hazirla()
        for (k, spec), clim, sd in zip(specs.items(), C, SD):
            rec["index"][k] = {"field": spec[0], "terms": spec[1], "sd": round(sd, 3), "clim": [round(float(v), 1) for v in clim]}
        b = fit(X, t, logit(base_all[doy[sel]]))
        rec["spread"] = round(float((X[:, 1:] @ b[1:]).std()), 4)  # desen puanının iklimsel dağılımı
        rec["intercept"] = round(float(b[0]), 4)
        for k, v in zip(specs, b[1:]):
            rec["index"][k]["coef"] = round(float(v), 4)
        # katsayılar 1991–2020'den, uygulanan normal son 30 kıştan
        rec["base"] = [round(float(v), 4) for v in guncel(7 if name == "weekly" else 1)]
        rec["skill"] = round(float(1 - ((p - t) ** 2).sum() / ((base - t) ** 2).sum()), 3)
        rec["reliability"] = [[round(float(p[m].mean()), 3), round(float(t[m].mean()), 3), int(m.sum())]
                              for lo, hi in ((0, .05), (.05, .15), (.15, .3), (.3, .5), (.5, .7), (.7, 1.01))
                              if (m := (p >= lo) & (p < hi)).any()]
        if name == "daily":
            for k, c in (("oluk", 2), ("sirt", 1), ("balkan", 4)):
                m = X[:, c] >= 1
                rec["index"][k]["freq"] = round(float(m.mean()), 3)
                rec["index"][k]["ratio"] = round(float(t[m].mean() / base[m].mean()), 2)
        out[name] = rec
        print(name, "beceri", rec["skill"], {k: (v["coef"], v.get("freq"), v.get("ratio")) for k, v in rec["index"].items()})
    # gecikmeli etki hesabının İskandinav bloğu göstergesi: 7 günlük ortalama ≥ 1.3 standart sapma
    spec = ("z", [(1, [(60, 20), (65, 20), (65, 30), (60, 30)])])
    raw = index(fields, spec)
    clim = np.array([raw[near(d)].mean() for d in range(365)])
    out["isk"] = {"field": "z", "terms": spec[1], "sd": round(float(smooth(raw - clim[doy], 7)[sel].std()), 1),
                  "clim": [round(float(v), 1) for v in clim]}
    Path(".cache/desen_ayri.json").write_text(json.dumps(ayri))
    (DATA / "desen.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
