"""Stratosferik polar vorteks: 10 hPa, 60°K zonal ortalama zonal rüzgar (GFS analiz + 16 gün tahmin)."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np

from ..analysis.thermo import zonal_wind
from ..config import Point, today_local
from ..net import FetchError, fetch_json
from . import om

GFS_URL = "https://api.open-meteo.com/v1/gfs"
LONS = list(range(-180, 180, 15))  # 24 boylam → zonal ortalama (Open-Meteo −180…180 ister)
LAT = 60.0

# 10 hPa / 60°K zonal rüzgar günlük klimatolojisi (ERA5 1991–2020'den yaklaşık, m/s).
# Ay ortası değerleri; günlere doğrusal enterpolasyon yapılır.
CLIM_MONTH_MID = {1: 31.0, 2: 26.0, 3: 16.0, 4: 3.0, 5: -6.0, 6: -12.0,
                  7: -14.0, 8: -7.0, 9: 3.0, 10: 15.0, 11: 24.0, 12: 30.0}
CLIM_SD = {1: 14.0, 2: 15.0, 3: 12.0, 4: 7.0, 5: 3.0, 6: 2.0,
           7: 2.0, 8: 2.0, 9: 4.0, 10: 6.0, 11: 9.0, 12: 12.0}


def climatology(d: date) -> tuple[float, float]:
    """Gün için (ortalama, standart sapma)."""
    mid = date(d.year, d.month, 15)
    if d >= mid:
        m2 = d.month % 12 + 1
        y2 = d.year + (1 if d.month == 12 else 0)
        nxt = date(y2, m2, 15)
        f = (d - mid).days / (nxt - mid).days
        a, b = d.month, m2
    else:
        m0 = (d.month - 2) % 12 + 1
        y0 = d.year - (1 if d.month == 1 else 0)
        prv = date(y0, m0, 15)
        f = (d - prv).days / (mid - prv).days
        a, b = m0, d.month
    mean = CLIM_MONTH_MID[a] * (1 - f) + CLIM_MONTH_MID[b] * f
    sd = CLIM_SD[a] * (1 - f) + CLIM_SD[b] * f
    return mean, sd


def daily_zonal_mean(payload: list[dict]) -> list[tuple[date, float]]:
    """Open-Meteo çok noktalı yanıtından günlük zonal ortalama u."""
    by_day: dict[date, list[float]] = defaultdict(list)
    for loc in payload:
        h = loc["hourly"]
        ws = np.array(h["wind_speed_10hPa"], dtype=float)
        wd = np.array(h["wind_direction_10hPa"], dtype=float)
        u = zonal_wind(ws, wd)
        for t, val in zip(h["time"], u):
            if np.isfinite(val):
                by_day[datetime.fromisoformat(t).date()].append(float(val))
    n_loc = len(payload)
    out = []
    for d in sorted(by_day):
        vals = by_day[d]
        if len(vals) >= n_loc * 4:  # günde en az 4 saat, tüm boylamlar
            out.append((d, float(np.mean(vals))))
    return out


def _archive(past_days: int) -> list[tuple[date, float]]:
    """Açık arşivden günlük zonal ortalama; u bileşeni doğrudan okunur."""
    t0 = datetime.combine(datetime.now(timezone.utc).date(), datetime.min.time(), timezone.utc)
    t, a = om.series([("ncep_gfs025", "wind_u_component_10hPa")], [Point(str(x), "", LAT, x) for x in LONS],
                     t0 - timedelta(days=past_days), t0 + timedelta(days=16))[("ncep_gfs025", "wind_u_component_10hPa")]
    out = []
    for k in np.unique(t // 24):
        b = a[:, t // 24 == k]
        if b.shape[1] and np.isfinite(b).mean(axis=1).min() * b.shape[1] >= 4:
            out.append((date(1970, 1, 1) + timedelta(days=int(k)), float(np.nanmean(b))))
    if not any(d > today_local() for d, _ in out) or len(out) < past_days // 2:
        raise FetchError("GFS 10 hPa arşivi eksik")
    return out


def _api(past_days: int) -> list[tuple[date, float]]:
    params = {
        "latitude": ",".join([str(LAT)] * len(LONS)),
        "longitude": ",".join(str(x) for x in LONS),
        "hourly": "wind_speed_10hPa,wind_direction_10hPa",
        "wind_speed_unit": "ms",
        "timezone": "UTC",
        "past_days": past_days,
        "forecast_days": 16,
    }
    data = fetch_json(GFS_URL, params=params, ttl=3 * 3600)
    return daily_zonal_mean([data] if isinstance(data, dict) else data)


def load(past_days: int = 45) -> list[dict]:
    try:
        rows = _archive(past_days)
    except FetchError:
        rows = _api(past_days)
    today = today_local()
    out = []
    for d, u in rows:
        m, sd = climatology(d)
        out.append({"date": d, "u": u, "clim": m, "clim_sd": sd, "forecast": d > today})
    return out
