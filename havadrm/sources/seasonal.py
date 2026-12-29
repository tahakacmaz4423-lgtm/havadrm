"""ECMWF EC46 (46 günlük uzatılmış tahmin): haftalık sapmalar; önce açık arşiv, olmazsa Open-Meteo seasonal API."""
from __future__ import annotations

from datetime import date, timedelta

from .. import dogrula, kaynak, net
from ..config import MAIN_POINT, TZ, Point, simdi, today_local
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
        out = om.weekly(FILES, pts, today_local())
        k = {"baslangic": om.EC46.get("baslangic"), "yayin": om.EC46.get("yayin"), "indirme": simdi()}
        yer = "Open-Meteo açık arşivi"
    except FetchError:
        try:
            out, k, yer = _api(pts), {"indirme": net.bilgi(URL, _istek(pts))["indirme"]}, "Open-Meteo API"
        except FetchError as e:
            kaynak.eksik(KAYNAK, "Open-Meteo", e)
            raise
    b = k.get("baslangic")
    kaynak.yaz(KAYNAK, "eski" if b and simdi() - b > timedelta(days=3) else "güncel", yer=yer, **k,
               gecerli=(out["weeks"][0], out["weeks"][-1] + timedelta(days=6)), not_="" if b else "Model başlangıcını kaynak bildirmiyor.")
    return out


KAYNAK = "ECMWF 46 günlük tahmin (EC46)"


def _istek(pts: list[Point]) -> dict:
    return {"latitude": ",".join(str(p.lat) for p in pts), "longitude": ",".join(str(p.lon) for p in pts),
            "weekly": ",".join(VARS), "models": MODEL, "timezone": TZ, "forecast_days": 46}


def _api(pts: list[Point]) -> dict:
    data = dogrula.noktalar(fetch_json(URL, params=_istek(pts), ttl=6 * 3600), [(p.lat, p.lon) for p in pts], blok="weekly", ad="EC46", degisken=VARS, tz=TZ)
    try:
        weeks = [date.fromisoformat(t[:10]) for t in data[0]["weekly"]["time"]]       # bütün noktalarda aynı olduğu denetlendi
    except (TypeError, ValueError) as e:
        raise FetchError("EC46: hafta tarihi okunamadı") from e
    om.haftalar(weeks, today_local())
    return {"weeks": weeks, "data": {p.key: loc["weekly"] for p, loc in zip(pts, data)}}
