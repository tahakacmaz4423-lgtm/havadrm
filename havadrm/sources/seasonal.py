"""ECMWF EC46 (46 günlük uzatılmış tahmin): haftalık sapmalar, Open-Meteo seasonal API üzerinden."""
from __future__ import annotations

from datetime import date

from ..config import MAIN_POINT, TZ, Point
from ..net import fetch_json

URL = "https://seasonal-api.open-meteo.com/v1/seasonal"
MODEL = "ecmwf_ec46"
VARS = ["pressure_msl_anomaly", "temperature_2m_anomaly", "precipitation_anomaly", "snowfall_mean", "snowfall_anomaly"]


def load(points: list[Point]) -> dict:
    """{"weeks": [haftanın ilk günü], "data": {nokta: {değişken: [hafta]}}}; ilk nokta İstanbul'dur."""
    pts = [MAIN_POINT, *points]
    data = fetch_json(URL, params={
        "latitude": ",".join(str(p.lat) for p in pts), "longitude": ",".join(str(p.lon) for p in pts),
        "weekly": ",".join(VARS), "models": MODEL, "timezone": TZ, "forecast_days": 46}, ttl=6 * 3600)
    if isinstance(data, dict):
        data = [data]
    weeks = [date.fromisoformat(t[:10]) for t in data[0]["weekly"]["time"]]
    return {"weeks": weeks, "data": {p.key: loc["weekly"] for p, loc in zip(pts, data)}}
