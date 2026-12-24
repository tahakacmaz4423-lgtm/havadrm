"""Stratosferik polar vorteks: 10 hPa, 60°K zonal ortalama zonal rüzgar (GFS analiz + 16 gün tahmin)."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import numpy as np

from ..analysis.thermo import zonal_wind
from ..config import Point, simdi, today_local
from ..net import FetchError, fetch_json
from . import arsiv, om

GFS_URL = "https://api.open-meteo.com/v1/gfs"
LONS = list(range(-180, 180, 15))  # 24 boylam → zonal ortalama (Open-Meteo −180…180 ister)
LAT = 60.0

# 10 hPa / 60°K zonal rüzgar günlük klimatolojisi (yaklaşık, m/s); ekim–nisanda yerini data/ssw.json'daki ölçülmüş ERA5 normali alır.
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
    if d.month in (10, 11, 12, 1, 2, 3, 4):                                         # kışın ölçülmüş ERA5 normali: her bölüm aynı normali söylesin
        from ..analysis import ssw
        mean = ssw.normal(d)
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
    t0 = datetime.combine(simdi().date(), datetime.min.time(), timezone.utc)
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


KUTUP_LAT = (62.5, 67.5, 72.5, 77.5, 82.5, 87.5)
KUTUP_SEV = (150,)


def kutup(past_days: int = 60) -> dict[int, dict[date, float]]:
    """{seviye: {gün: 60K kuzeyinin ortalama yüksekliği (m)}}; GFS analizi ve 15 günlük tahmini. Vorteksteki zayıflama aşağı iniyor mu?"""
    P = [Point(f"{la}_{lo}", "", la, float(lo)) for la in KUTUP_LAT for lo in range(-180, 180, 45)]
    w = np.repeat(np.cos(np.radians(KUTUP_LAT)), 8)
    t0 = datetime.combine(simdi().date(), datetime.min.time(), timezone.utc)
    ad = lambda s: f"geopotential_height_{s}hPa"
    D = om.series([("ncep_gfs025", ad(s)) for s in KUTUP_SEV], P, t0 - timedelta(days=past_days), t0 + timedelta(days=16))
    out: dict[int, dict[date, float]] = {}
    for s in KUTUP_SEV:
        t, a = D[("ncep_gfs025", ad(s))]
        z = (a * w[:, None]).sum(0) / w.sum()                                   # tek nokta eksikse o saat sayılmaz
        for k in np.unique(t // 24):
            q = z[t // 24 == k]
            if np.isfinite(q).sum() >= 4:
                out.setdefault(s, {})[date(1970, 1, 1) + timedelta(days=int(k))] = float(np.nanmean(q))
    if not out or max(max(v) for v in out.values()) < today_local():
        raise FetchError("GFS alt stratosfer arşivi eksik")
    return out


UYE = 31
GUNLER = tuple(range(1, 36, 2))        # araclar/ssw_tahmin.py ile aynı günler: üye payı oradaki sınavla okunur


def _uye(is_: tuple) -> float:
    """Bir üyenin bir gündeki 10 hPa, 60K kuşak ortalama batı rüzgarı (m/s)."""
    import eccodes as ec
    run, g, m = is_
    url = arsiv._ge_url(run, 24 * g, m)
    r = arsiv._get(url + ".idx")
    L = r.text.splitlines() if r is not None else []
    i = next((i for i, x in enumerate(L) if ":UGRD:10 mb:" in x), None)
    if i is None:
        return np.nan
    b = arsiv._get(url, (int(L[i].split(":")[1]), int(L[i + 1].split(":")[1])))
    if b is None:
        return np.nan
    h = ec.codes_new_from_message(b.content)
    try:
        nj, ni = ec.codes_get(h, "Nj"), ec.codes_get(h, "Ni")
        return float(ec.codes_get_values(h).reshape(nj, ni)[round(30 / (180 / (nj - 1)))].mean())
    finally:
        ec.codes_release(h)


def uyeler(once: int = 0) -> tuple[date, np.ndarray]:
    """(koşunun günü, u[üye, GUNLER]): GEFS'in 35 günlük son koşusu; once: ondan bu kadar gün önceki."""
    t0 = datetime.combine(simdi().date(), datetime.min.time(), timezone.utc) - timedelta(days=once)
    run = next((r for r in (t0 - timedelta(days=k) for k in range(4))
                if all(arsiv._get(arsiv._ge_url(r, 840, m) + ".idx", head=True) is not None for m in (0, 15, 30))), None)
    if run is None:
        raise FetchError("GEFS 10 hPa: 35 günlük koşu yok")
    with ThreadPoolExecutor(arsiv.THREADS) as ex:
        u = np.array(list(ex.map(_uye, [(run, g, m) for m in range(UYE) for g in GUNLER]))).reshape(UYE, -1)
    u = u[np.isfinite(u).all(1)]
    if len(u) < 20:
        raise FetchError(f"GEFS 10 hPa: yalnız {len(u)} tam üye")
    return run.date(), u


def bicim(gun: date, yari: int = 10) -> dict | None:
    """Olayın iki yanındaki 10'ar günde vorteks moment dizileri (tür ve kaydığı yön için); GFS analizi."""
    from ..analysis import polar
    a = datetime.combine(gun - timedelta(days=yari), datetime.min.time(), timezone.utc)
    b = min(a + timedelta(days=2 * yari + 1), datetime.combine(simdi().date(), datetime.min.time(), timezone.utc))
    ad = "geopotential_height_10hPa"
    t, z = om.series([("ncep_gfs025", ad)], polar.GRID, a, b)[("ncep_gfs025", ad)]
    z = z[:, (t % 24 == 12) & np.isfinite(z).all(0)].T
    if len(z) < 5:
        raise FetchError("GFS 10 hPa yükseklik arşivi eksik")
    return polar.moments(z.reshape(len(z), len(polar.LATS), len(polar.LONS)))
