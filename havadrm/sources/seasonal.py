"""ECMWF EC46 (46 günlük uzatılmış tahmin): haftalık sapmalar; önce açık arşiv, olmazsa Open-Meteo seasonal API."""
from __future__ import annotations

from datetime import date

from ..config import MAIN_POINT, TZ, Point, today_local
from ..net import FetchError, fetch_json
from . import om

URL = "https://seasonal-api.open-meteo.com/v1/seasonal"
MODEL = "ecmwf_ec46"
VARS = ["pressure_msl_anomaly", "temperature_2m_anomaly", "precipitation_anomaly", "snowfall_mean", "snowfall_anomaly"]

# arşivdeki dosya adı ve birim çarpanı (kar: mm su → cm; Open-Meteo'daki 0,7 oranı)
FILES = {"pressure_msl_anomaly": ("pressure_msl_anomaly", 1), "temperature_2m_anomaly": ("temperature_2m_anomaly", 1),
         "precipitation_anomaly": ("precipitation_anomaly", 1), "snowfall_mean": ("snowfall_water_equivalent_mean", 0.7),
         "snowfall_anomaly": ("snowfall_water_equivalent_anomaly", 0.7)}


def load(points: list[Point]) -> dict:
    """{"weeks": [haftanın ilk günü], "data": {nokta: {değişken: [hafta]}}}; ilk nokta İstanbul'dur."""
    pts = [MAIN_POINT, *points]
    try:
        return om.weekly(FILES, pts, today_local())
    except FetchError:
        return _api(pts)


def _api(pts: list[Point]) -> dict:
    data = fetch_json(URL, params={
        "latitude": ",".join(str(p.lat) for p in pts), "longitude": ",".join(str(p.lon) for p in pts),
        "weekly": ",".join(VARS), "models": MODEL, "timezone": TZ, "forecast_days": 46}, ttl=6 * 3600)
    if isinstance(data, dict):
        data = [data]
    weeks = [date.fromisoformat(t[:10]) for t in data[0]["weekly"]["time"]]
    return {"weeks": weeks, "data": {p.key: loc["weekly"] for p, loc in zip(pts, data)}}
