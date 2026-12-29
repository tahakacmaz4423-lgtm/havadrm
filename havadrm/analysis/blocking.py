"""Avrupa–Batı Rusya bloklaması: ensemble 500 hPa yüksekliklerinden Tibaldi–Molteni (1990) ölçütü.

Her boylamda: GHGS = (Z60 − Z40) / 20°, GHGN = (Z80 − Z60) / 20°.
Blok: GHGS > 0 (güneyde ters gradyan → doğulu akış) ve GHGN < −10 m/°enlem (kuzeyde güçlü batılı akış).
Sektör bloklu sayılır: komşu en az iki boylam aynı anda bloklu.
İstanbul için önemli sektör 10–60°D'dir: Skandinavya / Batı Rusya bloğunun doğu kenarındaki kuzeyli–kuzeydoğulu
akış, soğuk havayı Karadeniz üzerinden Türkiye'ye taşır.

Eksik veri "blok yok" oyu değildir. Bir üyenin noktası, günün saatlerinin %80'inden çoğu varsa geçerlidir. Boylam payı o boylamın üç
enlemi, sektör payı on sekiz noktanın hepsi geçerli üyelerle hesaplanır; böyle üye %80'den azsa o gün sonuç verilmez.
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


KAPSAM = 0.8


def _daily_means(times, arr: np.ndarray) -> "OrderedDict[date, np.ndarray]":
    """{gün: [üye]}; günün saatlerinin %80'i ya da azı bulunan üye NaN kalır."""
    idx: OrderedDict[date, list[int]] = OrderedDict()
    for i, t in enumerate(times):
        idx.setdefault(t.date(), []).append(i)
    out = OrderedDict()
    for d, ix in idx.items():
        if len(ix) >= 20:
            block = arr[:, ix]
            var = np.isfinite(block)
            n = var.sum(1)
            out[d] = np.where(n > KAPSAM * len(ix), np.where(var, block, 0.0).sum(1) / np.maximum(n, 1), np.nan)
    return out


def daily_blocking(points_data: dict[str, dict], uye: dict | None = None) -> dict[date, dict]:
    """{gün: {p_block, p_lon{boylam: pay}, members: geçerli üye, uye: toplam üye}}. Kapsamı yetersiz gün yazılmaz.

    uye verilirse {gün: {no, kosu, gecerli, blok: [üye]}} içine konur; sonuç değişmez."""
    z = {}
    for p in GRID:
        rec = points_data.get(p.key)
        if rec is None or VAR not in rec["data"]:
            return {}
        z[(p.lat, p.lon)] = _daily_means(rec["times"], rec["data"][VAR])
    days = set.intersection(*(set(v) for v in z.values()))
    out = {}
    if uye is not None:
        ilk = points_data[GRID[0].key]
        kosu, no = {d: k for d, k in ensemble.gun_kosulari(ilk).items() if k != ensemble.TEK}, ilk.get("member_ids")
    for d in sorted(days):
        a = np.array([[z[(lat, lon)][d] for lat in LATS] for lon in LONS])       # [boylam, enlem, üye]
        ghgs = (a[:, 1] - a[:, 0]) / 20.0
        ghgn = (a[:, 2] - a[:, 1]) / 20.0
        b = (ghgs > 0) & (ghgn < GHGN_MAX)          # [boylam, üye]
        var = np.isfinite(a).all(1)                 # boylamın üç enlemi de geçerli
        tam = var.all(0)
        if tam.mean() < KAPSAM:
            continue
        sector = np.any(b[:-1] & b[1:], axis=0)     # komşu iki boylam
        if uye is not None and kosu.get(d) and no is not None:
            uye[d] = {"no": no, "kosu": kosu[d], "gecerli": tam, "blok": sector & tam}
        out[d] = {
            "p_block": float(sector[tam].mean()),
            "p_lon": {int(lon): float(b[i, var[i]].mean()) for i, lon in enumerate(LONS)},
            "members": int(tam.sum()),
            "uye": int(tam.size),
        }
    return out


def load(model: str, forecast_days: int, uye: dict | None = None) -> dict[date, dict]:
    pts = ensemble.load(model, points=GRID, forecast_days=forecast_days, variables=[VAR])
    return daily_blocking(pts) if uye is None else daily_blocking(pts, uye.setdefault(model, {}))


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
            "kapsam": {k: [r["members"], r["uye"]] for k, r in recs.items()},        # [geçerli, toplam] üye
        }
    return out
