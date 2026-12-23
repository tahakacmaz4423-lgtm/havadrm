"""ECMWF IFS ENS ve NCEP GEFS üyeleri: önce ham model arşivi (`arsiv.py`, sınırsız), olmazsa Open-Meteo API (kotalı)."""
from __future__ import annotations

import re
from datetime import datetime

import numpy as np

from ..config import POINTS, TZ, Point
from ..net import FetchError, fetch_json
from . import arsiv

ENS_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"

VARIABLES = [
    "temperature_2m",
    "dew_point_2m",
    "precipitation",
    "snowfall",
    "temperature_850hPa",
    "wind_speed_850hPa",
    "wind_direction_850hPa",
]

_MEMBER_RE = re.compile(r"^(?P<var>.+?)(?:_member(?P<n>\d+))?$")


def parse_members(hourly: dict) -> tuple[list[datetime], dict[str, np.ndarray]]:
    """'var', 'var_member01', ... anahtarlarını {var: dizi[üye, saat]} biçimine çevirir."""
    times = [datetime.fromisoformat(t) for t in hourly["time"]]
    groups: dict[str, dict[int, list]] = {}
    for key, vals in hourly.items():
        if key == "time":
            continue
        m = _MEMBER_RE.match(key)
        if not m:
            continue
        var = m.group("var")
        n = int(m.group("n") or 0)
        groups.setdefault(var, {})[n] = vals
    out = {}
    for var, members in groups.items():
        arr = np.array([[np.nan if v is None else v for v in members[k]] for k in sorted(members)], dtype=float)
        out[var] = arr
    return times, out


ARSIV_HATA: set[str] = set()   # bu çalıştırmada arşivden alınamayanlar (günlüğe yazılır)
CHUNK = 40  # Open-Meteo dakikalık kotası için istek başına en fazla nokta


def load(model: str, points: list[Point] = POINTS, forecast_days: int = 16,
         variables: list[str] = VARIABLES, six_hourly: bool = False, tz: str = TZ) -> dict[str, dict]:
    """Her nokta için {times, data{var: [üye, saat]}} döner. Çok noktalı istekler parçalara bölünür."""
    if model in arsiv.MODELS:
        try:
            return arsiv.load(model, points, forecast_days, variables, six_hourly, tz)
        except FetchError as e:
            ARSIV_HATA.add(str(e))
    out: dict[str, dict] = {}
    for i in range(0, len(points), CHUNK):
        out.update(_load_chunk(model, points[i:i + CHUNK], forecast_days, variables, six_hourly, tz))
    return out


def _load_chunk(model: str, points: list[Point], forecast_days: int, variables: list[str],
                six_hourly: bool, tz: str) -> dict[str, dict]:
    params = {
        "latitude": ",".join(str(p.lat) for p in points),
        "longitude": ",".join(str(p.lon) for p in points),
        "hourly": ",".join(variables),
        "models": model,
        "timezone": tz,
        "forecast_days": forecast_days,
        "wind_speed_unit": "ms",
    }
    if six_hourly:
        params["temporal_resolution"] = "hourly_6"
    data = fetch_json(ENS_URL, params=params, ttl=3 * 3600, timeout=180)
    if isinstance(data, dict):
        data = [data]
    out = {}
    for p, loc in zip(points, data):
        times, arrs = parse_members(loc["hourly"])
        out[p.key] = {"times": times, "data": arrs}
    return out
