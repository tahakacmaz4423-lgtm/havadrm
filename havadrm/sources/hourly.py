"""Kendi saatlik modelimizin girdisi: dört atmosfer hesabının (ECMWF, ICON-EU, GFS, ARPEGE) ham alanları, ilçe noktaları için.

Hazır tahmin (hava kodu, yağış olasılığı, kar tahmini) alınmaz; bunları `analysis/kendi.py` hesaplar."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

from .. import dogrula, kaynak, net
from ..config import TZ, Point, simdi
from ..net import FetchError, fetch_json
from . import arsiv, om

DISTRICTS: list[Point] = [
    Point("fatih", "Fatih / Merkez", 41.015, 28.950), Point("besiktas", "Beşiktaş / Şişli", 41.060, 29.005),
    Point("sariyer", "Sarıyer", 41.170, 29.050), Point("arnavutkoy", "Arnavutköy", 41.190, 28.740),
    Point("catalca", "Çatalca", 41.143, 28.461), Point("silivri", "Silivri", 41.075, 28.248),
    Point("buyukcekmece", "Büyükçekmece", 41.020, 28.585), Point("bakirkoy", "Bakırköy", 40.980, 28.870),
    Point("florya", "Florya", 40.976, 28.787),
    Point("kadikoy", "Kadıköy / Üsküdar", 40.995, 29.040), Point("beykoz", "Beykoz", 41.130, 29.110),
    Point("cekmekoy", "Çekmeköy / Sancaktepe", 41.020, 29.220), Point("pendik", "Pendik / Tuzla", 40.880, 29.240),
    Point("sile", "Şile", 41.170, 29.610), Point("adalar", "Adalar", 40.872, 29.125),
]
OM_URL = "https://api.open-meteo.com/v1/forecast"
OM_MODELS = {"ecmwf_ifs025": "ECMWF", "icon_eu": "ICON-EU", "gfs_seamless": "GFS", "meteofrance_arpege_europe": "ARPEGE"}
OM_VARS = ["precipitation", "temperature_2m", "dew_point_2m", "temperature_850hPa", "wind_speed_10m", "wind_direction_10m",
           "wind_speed_700hPa", "wind_direction_700hPa", "wind_speed_850hPa", "wind_direction_850hPa", "cloud_cover"]
_KEYS = {"precipitation": "mm", "temperature_2m": "t", "dew_point_2m": "td", "temperature_850hPa": "t850",
         "wind_speed_10m": "ws", "wind_direction_10m": "wd", "wind_speed_700hPa": "ws700", "wind_direction_700hPa": "wd700",
         "wind_speed_850hPa": "ws850", "wind_direction_850hPa": "wd850", "cloud_cover": "cc"}
DAYS = 5
GECMIS = 5                    # gün; başlamış bir fırtınanın ve yerde duran karın hesabı eksik kalmasın (kar haritası)
ESIT: dict[str, int] = {}      # son yüklemede yağışı dönem toplamından saatlere eşit bölünen modeller → dönem (saat). Saatlik ölçülmüş şiddet değildir.
KAYNAK = "Saatlik model verisi"
YUKSEK: dict[str, float | dict[str, float]] = {}      # nokta → sıcaklığın ait olduğu yükseklik (m); arşivde model model


# açık arşivde model → (yer değişkenlerinin ızgarası, üst düzeylerin ızgarası); ICON-EU arşivde bu biçimde yok
OM_ARCHIVE = {"ECMWF": ("ecmwf_ifs025", "ecmwf_ifs025"), "GFS": ("ncep_gfs013", "ncep_gfs025"),
              "ARPEGE": ("meteofrance_arpege_europe",) * 2}
_SURF = ["precipitation", "temperature_2m", "relative_humidity_2m", "wind_u_component_10m", "wind_v_component_10m", "cloud_cover"]
_UP = ["temperature_850hPa", "wind_u_component_700hPa", "wind_v_component_700hPa", "wind_u_component_850hPa", "wind_v_component_850hPa"]


def open_meteo(points: list[Point]) -> dict[str, dict[str, dict[datetime, dict]]]:
    ESIT.clear()
    try:
        out = _api(points)
        kaynak.yaz(KAYNAK, *_hal(out), yer="Open-Meteo API", indirme=net.bilgi(OM_URL, _istek(points))["indirme"], gecerli=_aralik(out),
                   not_="Modeller: " + ", ".join(_adlar(out)) + ". Model başlangıcını kaynak bildirmiyor.")
        return out
    except FetchError as e:
        neden = e
    try:
        out = _archive(points)
    except FetchError as e:
        kaynak.eksik(KAYNAK, "Open-Meteo", f"{neden}; {e}")
        raise
    ESIT.update({m: om.GRID[s][4] for m, (s, _) in OM_ARCHIVE.items() if om.GRID[s][4] > 1 and m in _adlar(out)})
    K = {m: om.kosu(s) for m, (s, _) in OM_ARCHIVE.items() if m in _adlar(out)}
    kaynak.yaz(KAYNAK, "yedek", yer="Open-Meteo açık arşivi", indirme=simdi(), gecerli=_aralik(out),
               not_=f"Asıl kaynak alınamadı ({neden}). " + "; ".join(f"{m} başlangıcı " + (f"{k['baslangic']:%d.%m %H.%M} UTC" if k["baslangic"] else "bilinmiyor") for m, k in K.items())
               + (". Saatlere eşit bölünen yağış: " + ", ".join(f"{m} {n} saatlik toplam" for m, n in ESIT.items()) if ESIT else "") + ".")
    return out


def _adlar(out: dict) -> list[str]:
    return sorted({m for x in out.values() for m in x})


def _hal(out: dict) -> tuple[str]:
    return ("güncel" if all(set(x) == set(OM_MODELS.values()) for x in out.values()) else "kısmi",)


def _aralik(out: dict) -> tuple:
    T = [t for x in out.values() for r in x.values() for t in r]
    return (min(T), max(T)) if T else (None, None)


def _archive(points: list[Point]) -> dict[str, dict[str, dict[datetime, dict]]]:
    """API kotası doluyken aynı modeller açık arşivden; ara saatler doğrusal, yağış döneme eşit dağıtılır."""
    t0 = datetime.combine(simdi().date(), datetime.min.time(), timezone.utc)
    hrs = t0.timestamp() / 3600 + np.arange(-24 * GECMIS, 24 * DAYS)
    raw = om.series([(s, v) for s, _ in OM_ARCHIVE.values() for v in _SURF] + [(u, v) for _, u in OM_ARCHIVE.values() for v in _UP],
                    points, t0 - timedelta(days=GECMIS), t0 + timedelta(days=DAYS))
    YUKSEK.update({p.key: {} for p in points})
    for name, (s, _) in OM_ARCHIVE.items():
        for p, h in zip(points, om.yuzey(s, points)):
            YUKSEK[p.key][name] = h

    def at(m, v, i):
        t, a = raw[(m, v)]
        ok = np.isfinite(a[i])
        if ok.sum() < 2:
            return np.full(len(hrs), np.nan)
        j = np.clip(np.searchsorted(t[ok], hrs), 1, ok.sum() - 1)                # 6 saatten uzun boşluk doldurulmaz
        return np.where(t[ok][j] - t[ok][j - 1] <= 6, np.interp(hrs, t[ok], a[i][ok], left=np.nan, right=np.nan), np.nan)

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
            col["ws850"], col["wd850"] = wind(at(up, "wind_u_component_850hPa", i), at(up, "wind_v_component_850hPa", i))
            col["cc"] = at(s, "cloud_cover", i)
            rows = {datetime.fromtimestamp(h * 3600, timezone.utc): {k: float(c[k_]) if np.isfinite(c[k_]) else None for k, c in col.items()}
                    for k_, h in enumerate(hrs)}
            rows = {h: r for h, r in rows.items() if r["mm"] is not None and r["t"] is not None}
            if rows:
                out[p.key][name] = rows
    return out


def _istek(points: list[Point]) -> dict:
    return {"latitude": ",".join(str(p.lat) for p in points), "longitude": ",".join(str(p.lon) for p in points),
            "hourly": ",".join(OM_VARS), "models": ",".join(OM_MODELS), "timezone": "UTC", "forecast_days": DAYS, "past_days": GECMIS, "wind_speed_unit": "ms"}


def _api(points: list[Point]) -> dict[str, dict[str, dict[datetime, dict]]]:
    """{ilçe: {model: {UTC saat: {mm, t, td, t850, ws, wd}}}}"""
    data = dogrula.noktalar(fetch_json(OM_URL, params=_istek(points), ttl=3000, max_stale=6 * 3600), [(p.lat, p.lon) for p in points], ad="Saatlik veri", tz="UTC",
                            ilk=simdi().date() - timedelta(days=GECMIS))
    dogrula.saatler(data[0]["hourly"]["time"], "Saatlik veri")
    out = {}
    for p, loc in zip(points, data):
        h = loc["hourly"]
        YUKSEK[p.key] = loc.get("elevation")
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


def local(t: datetime) -> datetime:
    return t.astimezone(ZoneInfo(TZ))
