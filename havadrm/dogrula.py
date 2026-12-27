"""Open-Meteo API yanıtının denetimi: nokta sayısı ve yeri, birim, saat dilimi, saat dizisi ve sütun boyu.

İstenenle uyuşmayan yanıt düzeltilmez, FetchError ile geri çevrilir: °F ya da başka yerin verisi tahmine sessizce girmesin.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from math import asin, cos, degrees, radians, sin, sqrt
from zoneinfo import ZoneInfo

from .config import simdi
from .net import FetchError

BIRIM = {"temperature": "°C", "dew_point": "°C", "wind_speed": "m/s", "wind_direction": "°", "precipitation": "mm", "snowfall": "cm",
         "pressure_msl": "hPa", "surface_pressure": "hPa", "geopotential_height": "m", "cloud_cover": "%", "relative_humidity": "%",
         "sea_surface_temperature": "°C", "temperature_2m_anomaly": "K"}
YAKIN = 1.0                    # derece (yay): istenen nokta ile yanıttaki model hücresi arasında en çok bu kadar uzaklık
_UYE = re.compile(r"_member\d+$")


def beklenen(ad: str) -> str | None:
    """Değişkenin beklenen birimi; en uzun eşleşen ad geçerlidir."""
    a = _UYE.sub("", ad)
    k = max((k for k in BIRIM if a.startswith(k)), key=len, default=None)
    return BIRIM[k] if k else None


def uzaklik(a: tuple[float, float], b: tuple[float, float]) -> float:
    """İki nokta arasındaki yay, derece (boylam 180'i geçse de doğru)."""
    la, lb = radians(a[0]), radians(b[0])
    h = sin((la - lb) / 2) ** 2 + cos(la) * cos(lb) * sin(radians(a[1] - b[1]) / 2) ** 2
    return degrees(2 * asin(min(1.0, sqrt(h))))


def saatler(times: list[str], ad: str = "yanıt") -> list[datetime]:
    """Saat dizisi: dilimsiz, kesintisiz ve eşit aralıklı olmalı."""
    try:
        T = [datetime.fromisoformat(t) for t in times]
    except (TypeError, ValueError) as e:
        raise FetchError(f"{ad}: saat okunamadı") from e
    if len(T) < 2 or any(t.tzinfo for t in T) or T[1] <= T[0] or any(b - a != T[1] - T[0] for a, b in zip(T, T[1:])):
        raise FetchError(f"{ad}: saat dizisi boş, düzensiz ya da kaymış")
    return T


def noktalar(data, pts: list[tuple[float, float]], blok: str = "hourly", ad: str = "Open-Meteo", degisken: list[str] = (), tz: str | None = None,
             ilk: date | None = None) -> list[dict]:
    """Yanıtı nokta sırasıyla döndürür. degisken: bulunması zorunlu alanlar; tz: istenen saat dilimi; ilk: beklenen ilk gün (önbellekten bir gün eski olabilir)."""
    L = data if isinstance(data, list) else [data]
    if len(L) != len(pts) or not all(isinstance(x, dict) for x in L):
        raise FetchError(f"{ad}: {len(pts)} nokta istendi, {len(L)} geldi")
    zaman = None
    for x, p in zip(L, pts):
        h, u = x.get(blok), x.get(blok + "_units")
        if not isinstance(h, dict) or not isinstance(u, dict) or not h.get("time"):
            raise FetchError(f"{ad}: veri ya da birim bölümü yok")
        try:
            d = uzaklik(p, (float(x["latitude"]), float(x["longitude"])))
        except (KeyError, TypeError, ValueError) as e:
            raise FetchError(f"{ad}: nokta koordinatı yok") from e
        if not d <= YAKIN:
            raise FetchError(f"{ad}: istenen nokta {p[0]:g}, {p[1]:g}; gelen {x['latitude']:g}, {x['longitude']:g}")
        if tz is not None:
            fark = ZoneInfo(tz).utcoffset(simdi().replace(tzinfo=None)).total_seconds()
            if x.get("utc_offset_seconds") != fark:
                raise FetchError(f"{ad}: saat dilimi farkı {x.get('utc_offset_seconds')} s, beklenen {fark:.0f} s")
        if zaman is None:
            zaman = h["time"]
        elif h["time"] != zaman:
            raise FetchError(f"{ad}: noktaların geçerlilik zamanları farklı")
        for k, v in h.items():
            if k == "time":
                continue
            if not isinstance(v, list) or len(v) != len(zaman):
                raise FetchError(f"{ad}: {k} sütunu eksik")
            b = beklenen(k)
            if b and u.get(k) != b and any(q is not None for q in v):          # bütünüyle boş alanın birimi "undefined" gelebilir
                raise FetchError(f"{ad}: {k} birimi {u.get(k)}, beklenen {b}")
        yok = [k for k in degisken if not any(_UYE.sub("", q) == k for q in h)]
        if yok:
            raise FetchError(f"{ad}: alan gelmedi: {', '.join(yok)}")
    if ilk is not None:
        g = date.fromisoformat(str(zaman[0])[:10])
        if not ilk - timedelta(days=1) <= g <= ilk:
            raise FetchError(f"{ad}: ilk gün {g}, beklenen {ilk}")
    return L
