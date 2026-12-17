"""Stratosferik polar vorteks geometrisi (ensemble): bölünme, kayma ve SSW olasılıkları.

Yöntem: "vorteks momentleri" (Waugh 1997; Mitchell vd. 2011; Seviour vd. 2013).
Her üye ve gün için kutup çevresi jeopotansiyel alanında, kenar değerinin (60°K zonal ortalaması) altında kalan
bölge vorteks sayılır. Ağırlıklı merkez (centroid) ve ikinci momentlerden en/boy oranı hesaplanır:
  - Kayma (displacement): merkez enlemi < 66°K
  - Bölünme (split): en/boy oranı > 2.4
  - SSW: 60°K zonal ortalama zonal rüzgar < 0 (yalnız 10 hPa; jeostrofik, 55–65°K farkından)
ECMWF IFS ENS 10 hPa (51 üye, 15 gün) ve NCEP GEFS 50 hPa (31 üye, 35 gün) kullanılır.
Kaba ızgara (10° enlem × 20° boylam) nedeniyle değerler yaklaşık tanı niteliğindedir.
"""
from __future__ import annotations

import math
from collections import OrderedDict
from datetime import date

import numpy as np

from ..config import Point
from ..sources import ensemble

LATS = (40.0, 45.0, 50.0, 55.0, 60.0, 65.0, 70.0, 75.0, 80.0, 85.0)
LONS = tuple(float(x) for x in range(-180, 180, 20))
GRID = [Point(f"v{int(la)}_{int(lo)}", "", la, lo) for la in LATS for lo in LONS]

SPLIT_AR = 2.4
DISPLACE_LAT = 66.0
G = 9.80665
OMEGA = 7.2921e-5

LEVELS = {"ecmwf_ifs025": (10, "ECMWF IFS ENS", 15), "gfs05": (50, "NCEP GEFS", 35)}


def _daily_field(points_data: dict, var: str) -> "OrderedDict[date, np.ndarray]":
    """{gün: dizi[üye, enlem, boylam]} (günlük ortalama)."""
    first = points_data[GRID[0].key]
    times = first["times"]
    n_mem = first["data"][var].shape[0]
    cube = np.empty((n_mem, len(times), len(LATS), len(LONS)))
    for i, la in enumerate(LATS):
        for j, lo in enumerate(LONS):
            cube[:, :, i, j] = points_data[f"v{int(la)}_{int(lo)}"]["data"][var]
    idx: OrderedDict[date, list[int]] = OrderedDict()
    for k, t in enumerate(times):
        idx.setdefault(t.date(), []).append(k)
    out = OrderedDict()
    for d, ks in idx.items():
        block = cube[:, ks]
        if len(ks) >= 3 and np.isfinite(block).mean() > 0.95:
            out[d] = np.nanmean(block, axis=1)
    return out


def moments(z: np.ndarray) -> dict:
    """z: [üye, enlem, boylam] → üye başına merkez enlemi/boylamı, en/boy oranı, dalga genlikleri, U60."""
    lat = np.deg2rad(np.array(LATS))[None, :, None]
    lon = np.deg2rad(np.array(LONS))[None, None, :]
    r = (90.0 - np.array(LATS))[None, :, None]
    x = r * np.cos(lon)
    y = r * np.sin(lon)
    i60 = LATS.index(60.0)
    edge = z[:, i60, :].mean(axis=1)[:, None, None]
    w = np.clip(edge - z, 0, None) * np.cos(lat)
    W = w.sum(axis=(1, 2))
    W = np.where(W > 0, W, np.nan)
    xc = (w * x).sum(axis=(1, 2)) / W
    yc = (w * y).sum(axis=(1, 2)) / W
    dx = x - xc[:, None, None]
    dy = y - yc[:, None, None]
    j11 = (w * dx * dx).sum(axis=(1, 2)) / W
    j22 = (w * dy * dy).sum(axis=(1, 2)) / W
    j12 = (w * dx * dy).sum(axis=(1, 2)) / W
    a = j11 + j22
    b = np.sqrt((j11 - j22) ** 2 + 4 * j12 ** 2)
    ar = np.sqrt((a + b) / np.maximum(a - b, 1e-6))
    clat = 90.0 - np.hypot(xc, yc)
    clon = np.mod(np.rad2deg(np.arctan2(yc, xc)), 360.0)
    # 60°K dalga genlikleri
    f = np.fft.rfft(z[:, i60, :], axis=1)
    n = len(LONS)
    a1 = 2 * np.abs(f[:, 1]) / n
    a2 = 2 * np.abs(f[:, 2]) / n
    # jeostrofik zonal ortalama rüzgar, 60°K
    i55, i65 = LATS.index(55.0), LATS.index(65.0)
    fcor = 2 * OMEGA * math.sin(math.radians(60))
    dyy = 10 * 111_195.0
    u60 = -(G / fcor) * (z[:, i65, :].mean(axis=1) - z[:, i55, :].mean(axis=1)) / dyy
    return {"clat": clat, "clon": clon, "ar": ar, "a1": a1, "a2": a2, "u60": u60}


def lon_sector(lon: float) -> str:
    lon = lon % 360
    if lon < 60 or lon >= 340:
        return "Avrupa / Batı Rusya"
    if lon < 150:
        return "Sibirya"
    if lon < 230:
        return "Pasifik / Alaska"
    return "Kanada / Kuzey Atlantik"


def daily_vortex(points_data: dict, var: str, level: int) -> dict[date, dict]:
    out = {}
    for d, z in _daily_field(points_data, var).items():
        m = moments(z)
        ok = np.isfinite(m["clat"])
        if not ok.any():
            continue
        clat, clon, ar = m["clat"][ok], m["clon"][ok], m["ar"][ok]
        disp = clat < DISPLACE_LAT
        # kayan üyelerin vorteks merkezi hangi sektöre gidiyor
        sectors: dict[str, int] = {}
        for lo in clon[disp]:
            s = lon_sector(float(lo))
            sectors[s] = sectors.get(s, 0) + 1
        rec = {
            "level": level,
            "members": int(ok.sum()),
            "p_split": float(np.mean(ar > SPLIT_AR)),
            "p_displace": float(np.mean(disp)),
            "p_displace_eurasia": float(np.mean(disp & np.isin([lon_sector(float(x)) for x in clon],
                                                               ["Avrupa / Batı Rusya", "Sibirya"]))),
            "displace_sectors": {k: v / int(ok.sum()) for k, v in sectors.items()},
            "clat_med": float(np.median(clat)),
            "ar_med": float(np.median(ar)),
            "a1_med": float(np.median(m["a1"])),
            "a2_med": float(np.median(m["a2"])),
            "u60_q": [float(x) for x in np.percentile(m["u60"], [10, 50, 90])],
        }
        if level == 10:
            rec["p_ssw"] = float(np.mean(m["u60"] < 0))
        else:
            rec["p_reversal"] = float(np.mean(m["u60"] < 0))
        out[d] = rec
    return out


def load(model: str) -> dict[date, dict]:
    level, _name, days = LEVELS[model]
    var = f"geopotential_height_{level}hPa"
    pts = ensemble.load(model, points=GRID, forecast_days=days, variables=[var], six_hourly=True, tz="UTC")
    return daily_vortex(pts, var, level)
