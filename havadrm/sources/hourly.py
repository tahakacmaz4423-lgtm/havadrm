"""Saatlik model tahminleri: Open-Meteo (ECMWF, ICON-EU, GFS, ARPEGE) ve MET Norway, ilçe noktaları için."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

from ..config import TZ, Point
from ..net import FetchError, fetch_json
from . import arsiv, om

DISTRICTS: list[Point] = [
    Point("fatih", "Fatih / Merkez", 41.015, 28.950), Point("besiktas", "Beşiktaş / Şişli", 41.060, 29.005),
    Point("sariyer", "Sarıyer", 41.170, 29.050), Point("arnavutkoy", "Arnavutköy", 41.190, 28.740),
    Point("catalca", "Çatalca", 41.143, 28.461), Point("silivri", "Silivri", 41.075, 28.248),
    Point("buyukcekmece", "Büyükçekmece", 41.020, 28.585), Point("bakirkoy", "Bakırköy", 40.980, 28.870),
    Point("kadikoy", "Kadıköy / Üsküdar", 40.995, 29.040), Point("beykoz", "Beykoz", 41.130, 29.110),
    Point("cekmekoy", "Çekmeköy / Sancaktepe", 41.020, 29.220), Point("pendik", "Pendik / Tuzla", 40.880, 29.240),
    Point("sile", "Şile", 41.170, 29.610), Point("adalar", "Adalar", 40.872, 29.125),
]
OM_URL = "https://api.open-meteo.com/v1/forecast"
OM_MODELS = {"ecmwf_ifs025": "ECMWF", "icon_eu": "ICON-EU", "gfs_seamless": "GFS", "meteofrance_arpege_europe": "ARPEGE"}
OM_VARS = ["precipitation", "temperature_2m", "dew_point_2m", "temperature_850hPa", "wind_speed_10m", "wind_direction_10m",
           "wind_speed_700hPa", "wind_direction_700hPa"]
MET_URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
_KEYS = {"precipitation": "mm", "temperature_2m": "t", "dew_point_2m": "td", "temperature_850hPa": "t850",
         "wind_speed_10m": "ws", "wind_direction_10m": "wd", "wind_speed_700hPa": "ws700", "wind_direction_700hPa": "wd700"}


# açık arşivde model → (yer değişkenlerinin ızgarası, üst düzeylerin ızgarası); ICON-EU arşivde bu biçimde yok
OM_ARCHIVE = {"ECMWF": ("ecmwf_ifs025", "ecmwf_ifs025"), "GFS": ("ncep_gfs013", "ncep_gfs025"),
              "ARPEGE": ("meteofrance_arpege_europe",) * 2}
_SURF = ["precipitation", "temperature_2m", "relative_humidity_2m", "wind_u_component_10m", "wind_v_component_10m"]
_UP = ["temperature_850hPa", "wind_u_component_700hPa", "wind_v_component_700hPa"]


def open_meteo(points: list[Point]) -> dict[str, dict[str, dict[datetime, dict]]]:
    try:
        return _api(points)
    except FetchError:
        return _archive(points)


def _archive(points: list[Point]) -> dict[str, dict[str, dict[datetime, dict]]]:
    """API kotası doluyken aynı modeller açık arşivden; ara saatler doğrusal, yağış döneme eşit dağıtılır."""
    t0 = datetime.combine(datetime.now(timezone.utc).date(), datetime.min.time(), timezone.utc)
    hrs = t0.timestamp() / 3600 + np.arange(96)
    raw = om.series([(s, v) for s, _ in OM_ARCHIVE.values() for v in _SURF] + [(u, v) for _, u in OM_ARCHIVE.values() for v in _UP],
                    points, t0, t0 + timedelta(days=4))

    def at(m, v, i):
        t, a = raw[(m, v)]
        ok = np.isfinite(a[i])
        return np.interp(hrs, t[ok], a[i][ok], left=np.nan, right=np.nan) if ok.any() else np.full(len(hrs), np.nan)

    def rain(m, i):                              # [t, t+1) saatinin yağışı: t+1'i içeren dönemden
        t, a = raw[(m, "precipitation")]
        j = np.searchsorted(t, hrs + 1, "left")
        return np.where(j < len(t), a[i][np.minimum(j, len(t) - 1)] / om.GRID[m][4], np.nan)
    wind = lambda u, v: (np.hypot(u, v), np.degrees(np.arctan2(-u, -v)) % 360)
    out = {}
    for i, p in enumerate(points):
        out[p.key] = {}
        for name, (s, up) in OM_ARCHIVE.items():
            t, rh = at(s, "temperature_2m", i), at(s, "relative_humidity_2m", i)
            col = {"mm": rain(s, i), "t": t, "td": arsiv.dew_point(t, rh), "t850": at(up, "temperature_850hPa", i)}
            col["ws"], col["wd"] = wind(at(s, "wind_u_component_10m", i), at(s, "wind_v_component_10m", i))
            col["ws700"], col["wd700"] = wind(at(up, "wind_u_component_700hPa", i), at(up, "wind_v_component_700hPa", i))
            rows = {datetime.fromtimestamp(h * 3600, timezone.utc): {k: float(c[k_]) if np.isfinite(c[k_]) else None for k, c in col.items()}
                    for k_, h in enumerate(hrs)}
            rows = {h: r for h, r in rows.items() if r["mm"] is not None and r["t"] is not None}
            if rows:
                out[p.key][name] = rows
    return out


def _api(points: list[Point]) -> dict[str, dict[str, dict[datetime, dict]]]:
    """{ilçe: {model: {UTC saat: {mm, t, td, t850, ws, wd}}}}"""
    data = fetch_json(OM_URL, params={
        "latitude": ",".join(str(p.lat) for p in points), "longitude": ",".join(str(p.lon) for p in points),
        "hourly": ",".join(OM_VARS), "models": ",".join(OM_MODELS), "timezone": "UTC", "forecast_days": 4,
        "wind_speed_unit": "ms"}, ttl=3000, max_stale=6 * 3600)
    data = [data] if isinstance(data, dict) else data
    out = {}
    for p, loc in zip(points, data):
        h = loc["hourly"]
        # Open-Meteo yağışı "önceki saatin toplamı"dır: [t−1, t] → saat başı t−1'e yaz
        times = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in h["time"]]
        out[p.key] = {}
        for code, name in OM_MODELS.items():
            rows = {}
            for i, t in enumerate(times[:-1]):
                rec = {k: (h.get(f"{v}_{code}") or [None] * len(times))[i + (v == "precipitation")] for v, k in _KEYS.items()}
                if rec["mm"] is not None and rec["t"] is not None:
                    rows[t] = rec
            if rows:
                out[p.key][name] = rows
    return out


def met_norway(points: list[Point]) -> dict[str, dict[str, dict[datetime, dict]]]:
    def one(p: Point):
        j = fetch_json(MET_URL, params={"lat": round(p.lat, 3), "lon": round(p.lon, 3)}, ttl=3000, max_stale=6 * 3600)
        rows = {}
        for x in j["properties"]["timeseries"]:
            n1 = x["data"].get("next_1_hours")
            if not n1:
                continue
            d = x["data"]["instant"]["details"]
            rows[datetime.fromisoformat(x["time"].replace("Z", "+00:00"))] = {
                "mm": n1["details"].get("precipitation_amount", 0.0), "t": d.get("air_temperature"),
                "td": d.get("dew_point_temperature"), "t850": None, "ws": d.get("wind_speed"),
                "wd": d.get("wind_from_direction"), "ws700": None, "wd700": None}
        return p.key, {"MET Norway": rows}
    with ThreadPoolExecutor(4) as ex:
        return dict(ex.map(one, points))


def merge(*srcs: dict) -> dict[str, dict[str, dict[datetime, dict]]]:
    out: dict = {}
    for s in srcs:
        for k, m in (s or {}).items():
            out.setdefault(k, {}).update(m)
    return out


def local(t: datetime) -> datetime:
    return t.astimezone(ZoneInfo(TZ))
