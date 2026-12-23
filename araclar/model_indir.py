"""Kendi saatlik modelimizin eğitim verisi (.cache/egitim): havalimanı gözlemleri ve aynı saatlerin ham atmosfer alanları.

  python araclar/model_indir.py        # ≈ 3 dk; inen dosyalar yeniden indirilmez
Gözlem: NOAA Global Hourly (METAR/SYNOP), 2005–2025. Atmosfer: Open-Meteo açık arşivi, 2021–2025 kışları (Kasım–Mart).
"""
import csv
import io
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.sources import metar, om  # noqa: E402

D = Path(__file__).resolve().parents[1] / ".cache/egitim"
ISD = "https://noaa-global-hourly-pds.s3.amazonaws.com"
YER = ["precipitation", "showers", "snowfall_water_equivalent", "temperature_2m", "relative_humidity_2m", "wind_u_component_10m",
       "wind_v_component_10m", "cloud_cover"]
UST = ["temperature_850hPa", "temperature_925hPa", "relative_humidity_700hPa", "wind_u_component_850hPa", "wind_v_component_850hPa", "cape"]
MODEL = {"GFS": ("ncep_gfs013", "ncep_gfs025"), "ICON": ("dwd_icon_eu",) * 2, "ARPEGE": ("meteofrance_arpege_europe",) * 2,
         "ECMWF": ("ecmwf_ifs025",) * 2}
KISLAR = range(2024, 2028)
IEM = {"170600": "LTBA", "170630": "LTFJ", "LTFM": "LTFM"}          # 2025 Ağustos sonrası ve yeni havalimanı bu arşivden


def bayat(f: Path, son: float) -> bool:
    """Süren yılın/kışın dosyası bir günden eskiyse yeniden indirilir; `son` (epoch sn) geçtikten sonra yazılmış dosya tamdır."""
    return not f.exists() or f.stat().st_mtime < min(son + 5 * 86400, time.time() - 86400)


def gozlem(job):
    k, y = job
    f = D / f"g_{k}_{y}.csv"
    if bayat(f, datetime(y + 1, 1, 1, tzinfo=timezone.utc).timestamp()):
        f.unlink(missing_ok=True)
    if not f.exists() and k in IEM and (y >= 2025 or k == "LTFM"):
        if k == "LTFM" and y < 2019:
            return f.name, 404
        with f.open("w") as o:
            csv.writer(o).writerows(metar.iem(IEM[k], date(y, 1, 1), date(y + 1, 1, 1)))
    if not f.exists():
        import httpx
        r = httpx.get(f"{ISD}/{y}/{k}99999.csv", timeout=90)
        if r.status_code != 200:
            return f.name, r.status_code
        sat = metar.isd(list(csv.DictReader(io.StringIO(r.text))))
        with f.open("w") as o:
            csv.writer(o).writerows(sat)
    return f.name, 200


def alan(job):
    ad, m, v = job
    f = D / f"a_{ad}_{v}.npz"
    if not bayat(f, datetime(KISLAR[-1], 4, 1, tzinfo=timezone.utc).timestamp()):
        return f.name, 0
    la0, lo0, da, do, dt, n = om.GRID[m]
    cs = set()
    for y in KISLAR:
        a, b = (int(datetime(*x, tzinfo=timezone.utc).timestamp() // 3600) // dt for x in ((y - 1, 11, 1), (y, 4, 1)))
        cs |= set(range(a // n, b // n + 1))
    pts = [(round((p.lat - la0) / da), round((p.lon - lo0) / do)) for p in metar.ISTASYON.values()]

    def go(c):
        try:
            r = om._open(f"data/{m}/{v}/chunk_{c}.om")
            if len(r.shape) == 2:                                      # eski dosyalar düz dizilmiştir
                w = {904689: 1377, 386061: 741}.get(r.shape[0], round(360 / do))
                return c, np.stack([np.concatenate([np.array(r[k * w + j - 1:k * w + j + 2, 0:n]) for k in (i - 1, i, i + 1)])
                                    for i, j in pts]).astype("f4")
            return c, np.stack([np.array(r[i - 1:i + 2, j - 1:j + 2, 0:n]).reshape(9, n) for i, j in pts]).astype("f4")
        except FileNotFoundError:
            return c, None
    with ThreadPoolExecutor(10) as ex:
        got = [x for x in ex.map(go, sorted(cs)) if x[1] is not None]
    if not got:
        return f.name, -1
    np.savez(f, t=np.concatenate([(np.arange(n) + c * n) * dt for c, _ in got]), v=np.concatenate([x for _, x in got], 2))
    return f.name, len(got)


if __name__ == "__main__":
    D.mkdir(parents=True, exist_ok=True)
    G = [(k, y) for k in metar.ISTASYON for y in range(2005, 2027)]
    A = [(ad, m, v) for ad, (s, u) in MODEL.items() for m, vs in ((s, YER), (u, UST)) for v in vs]
    with ProcessPoolExecutor(4) as ex:
        for r in ex.map(alan, A):
            print(*r, flush=True)
    with ThreadPoolExecutor(3) as ex:
        kotu = [r for r in ex.map(gozlem, G) if r[1] != 200]
    print("gözlem dosyası", len(list(D.glob("g_*"))), "eksik", kotu)
