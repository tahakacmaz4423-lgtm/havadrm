"""Avrupa–Batı Rusya bloklaması: ensemble 500 hPa yüksekliklerinden Tibaldi–Molteni (1990) ölçütü.

Her boylamda: GHGS = (Z60 − Z40) / 20°, GHGN = (Z80 − Z60) / 20°.
Blok: GHGS > 0 (güneyde ters gradyan → doğulu akış) ve GHGN < −10 m/°enlem (kuzeyde güçlü batılı akış).
Sektör bloklu sayılır: komşu en az iki boylam aynı anda bloklu.
İstanbul için önemli sektör 10–60°D'dir: Skandinavya / Batı Rusya bloğunun doğu kenarındaki kuzeyli–kuzeydoğulu
akış, soğuk havayı Karadeniz üzerinden Türkiye'ye taşır.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import date

import numpy as np

from ..config import Point
from ..sources import ensemble

LATS = (40.0, 60.0, 80.0)
LONS = (10.0, 20.0, 30.0, 40.0, 50.0, 60.0)
GHGN_MAX = -10.0
VAR = "geopotential_height_500hPa"

GRID = [Point(f"{int(lat)}_{int(lon)}", f"{lat}K {lon}D", lat, lon) for lon in LONS for lat in LATS]


def _daily_means(times, arr: np.ndarray) -> "OrderedDict[date, np.ndarray]":
    idx: OrderedDict[date, list[int]] = OrderedDict()
    for i, t in enumerate(times):
        idx.setdefault(t.date(), []).append(i)
    out = OrderedDict()
    for d, ix in idx.items():
        block = arr[:, ix]
        if len(ix) >= 20 and np.isfinite(block).mean() > 0.8:
            out[d] = np.nanmean(block, axis=1)
    return out


def daily_blocking(points_data: dict[str, dict]) -> dict[date, dict]:
    """{gün: {p_block, p_lon{boylam: p}, members}}."""
    z = {}
    for p in GRID:
        rec = points_data.get(p.key)
        if rec is None or VAR not in rec["data"]:
            return {}
        z[(p.lat, p.lon)] = _daily_means(rec["times"], rec["data"][VAR])
    days = set.intersection(*(set(v) for v in z.values()))
    out = {}
    for d in sorted(days):
        per_lon = []
        for lon in LONS:
            z40, z60, z80 = (z[(lat, lon)][d] for lat in LATS)
            ghgs = (z60 - z40) / 20.0
            ghgn = (z80 - z60) / 20.0
            per_lon.append((ghgs > 0) & (ghgn < GHGN_MAX))
        b = np.array(per_lon)                      # [boylam, üye]
        sector = np.any(b[:-1] & b[1:], axis=0)     # komşu iki boylam
        out[d] = {
            "p_block": float(sector.mean()),
            "p_lon": {int(lon): float(b[i].mean()) for i, lon in enumerate(LONS)},
            "members": int(b.shape[1]),
        }
    return out


def load(model: str, forecast_days: int) -> dict[date, dict]:
    pts = ensemble.load(model, points=GRID, forecast_days=forecast_days, variables=[VAR])
    return daily_blocking(pts)


def combine(models: dict[str, dict[date, dict]]) -> dict[date, dict]:
    days = sorted({d for m in models.values() for d in m})
    out = {}
    for d in days:
        recs = {k: m[d] for k, m in models.items() if d in m}
        lons = next(iter(recs.values()))["p_lon"].keys()
        out[d] = {
            "p_block": float(np.mean([r["p_block"] for r in recs.values()])),
            "p_lon": {lon: float(np.mean([r["p_lon"][lon] for r in recs.values()])) for lon in lons},
            "models": {k: r["p_block"] for k, r in recs.items()},
        }
    return out
