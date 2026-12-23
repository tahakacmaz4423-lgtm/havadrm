"""Kar/yağmur ayrımı için eski kışlar: Kasım–Mart ERA5 atmosferi, 2005–2022.  → .cache/egitim/era5.npz

  python araclar/era5_indir.py      # model_indir.py'den sonra; ≈ 15 dk. Yer alanları Open-Meteo, üst seviyeler WeatherBench 2 arşivinden.
"""
import csv
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar.ecmwf_kar_olcum import bloklar  # noqa: E402
from araclar.model_indir import D  # noqa: E402
from havadrm.sources import metar, om  # noqa: E402

W = "https://storage.googleapis.com/weatherbench2/datasets/era5/1959-2023_01_10-wb13-6h-1440x721.zarr"
T0 = int(datetime(1959, 1, 1, tzinfo=timezone.utc).timestamp() // 3600)
NY, NX = 721, 1440
YER = ["temperature_2m", "dew_point_2m", "precipitation", "sea_surface_temperature"]
ST = metar.ISTASYON
UST = {"t850": ("temperature", 10), "t925": ("temperature", 11), "u850": ("u_component_of_wind", 10), "v850": ("v_component_of_wind", 10)}


def anlar() -> list[int]:
    """Herhangi bir istasyonda soğukken yağış görülen saatlerin iki yanındaki 6 saatlik analizler."""
    s = set()
    for f in D.glob("g_*.csv"):
        for r in csv.reader(f.open()):
            h = int(r[0]) // 60
            if r[1] != "yok" and r[5] and float(r[5]) <= 6 and datetime.fromtimestamp(h * 3600, timezone.utc).year < 2023:
                s |= {h // 6 * 6, h // 6 * 6 + 6}
    for y in range(2005, 2023):                                      # yağış olasılığı için bütün kış saatleri
        a, b, c, d = (int(datetime(y, *x, tzinfo=timezone.utc).timestamp() // 3600) for x in ((1, 1), (4, 1), (11, 1), (12, 31)))
        s |= {*range(a, b + 1, 6), *range(c, d + 1, 6)}
    return sorted(s)


def ust(parca):
    import httpx
    c = httpx.Client(timeout=60, limits=httpx.Limits(max_connections=40))
    c.havuz = ThreadPoolExecutor(30)
    iy, ix = round((90 - 41.0) / .25), round(29.0 / .25)            # bu arşivde enlem kuzeyden güneye

    def bir(h):
        n, o = (h - T0) // 6, {}
        for v in ("temperature", "u_component_of_wind", "v_component_of_wind"):
            k = [(a, lv) for a, (d, lv) in UST.items() if d == v]
            try:
                x = bloklar(c, f"{W}/{v}/{n}.0.0.0", [(lv * NY + iy) * NX + ix for _, lv in k])
            except (OSError, FileNotFoundError):
                x = [np.nan] * len(k)
            o |= {a: y for (a, _), y in zip(k, x)}
        return [o[a] for a in UST]
    with ThreadPoolExecutor(8) as ex:
        return list(ex.map(bir, parca))


def yer(job):
    v, y = job
    try:
        r = om._open(f"data/copernicus_era5/{v}/year_{y}.om")
        n = r.shape[-1]
        a = [np.array(r[round((p.lat + 90) / .25), round((p.lon + 180) / .25), 0:n]).ravel() for p in ST.values()]
    except FileNotFoundError:
        return None
    return v, int(datetime(y, 1, 1, tzinfo=timezone.utc).timestamp() // 3600), np.stack(a)


if __name__ == "__main__":
    t0, H = time.time(), anlar()
    print("analiz anı", len(H), flush=True)
    f, U = D / "era5.npz", {}
    if f.exists():
        z = np.load(f)
        U = {int(h): u for h, u in zip(z["h"], z["ust"]) if np.isfinite(u).all()}
    ek = [h for h in H if h not in U]
    P = [ek[i:i + 60] for i in range(0, len(ek), 60)]
    with ProcessPoolExecutor(4) as ex:
        yy = [x for x in ex.map(yer, [(v, y) for v in YER for y in range(2005, 2023)]) if x]
        print("yer alanları", len(yy), round(time.time() - t0), "sn", flush=True)
        for k, u in enumerate(ex.map(ust, P)):
            U.update(zip(P[k], u))
            if k % 20 == 19:
                np.savez(f, h=np.array(sorted(U)), ust=np.array([U[h] for h in sorted(U)]), **{f"{v}_{h}": a for v, h, a in yy})
            if k % 8 == 0:
                print(k, "/", len(P), round(time.time() - t0), "sn", flush=True)
    np.savez(f, h=np.array(H), ust=np.array([U[h] for h in H]), ad=list(UST), **{f"{v}_{h}": a for v, h, a in yy})
