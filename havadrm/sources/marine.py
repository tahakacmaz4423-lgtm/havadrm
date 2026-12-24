"""Güneybatı Karadeniz deniz yüzeyi sıcaklığı (SST)."""
from __future__ import annotations

from datetime import date

import numpy as np

from ..config import SEA_POINT, SEA_YOL, TZ, now_local, today_local
from ..net import FetchError, fetch_json

MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"

# SW Karadeniz aylık ortalama SST klimatolojisi (°C, yaklaşık); veri alınamazsa kullanılır.
SST_CLIM = {1: 9.0, 2: 8.0, 3: 8.3, 4: 10.5, 5: 15.5, 6: 21.5,
            7: 24.5, 8: 25.0, 9: 22.5, 10: 18.5, 11: 14.5, 12: 11.5}


def climatology(d: date) -> float:
    """Ay ortası değerleri arasında doğrusal enterpolasyon."""
    a = date(d.year, d.month, 15)
    if d < a:
        b, a = a, date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 15)
    else:
        b = date(d.year + (d.month == 12), d.month % 12 + 1, 15)
    f = (d - a).days / (b - a).days
    return SST_CLIM[a.month] * (1 - f) + SST_CLIM[b.month] * f


def outlook(sst_now: float, today: date, d: date) -> float:
    """Bugünkü SST'yi mevsimsel eğilimle ileri taşır (35 günde birkaç derece soğuyabilir)."""
    return sst_now + climatology(d) - climatology(today)


def load() -> dict:
    """sst: İstanbul açığı (modellerin ayarlandığı nokta); yol: kuzeydoğu rüzgarının geçtiği hattın ortalaması, yalnız bilgi olarak gösterilir."""
    P = (SEA_POINT, *SEA_YOL)
    try:
        data = fetch_json(MARINE_URL, params={
            "latitude": ",".join(str(p[0]) for p in P), "longitude": ",".join(str(p[1]) for p in P),
            "hourly": "sea_surface_temperature", "timezone": TZ,
            "past_days": 3, "forecast_days": 1,
        }, ttl=6 * 3600)
        simdi = now_local().strftime("%Y-%m-%dT%H:%M")            # yalnız geçmiş 3 gün: gelecek günlerin soğuması `outlook`ta ayrıca hesaplanır
        def ort(x):
            v = [v for t, v in zip(x["hourly"]["time"], x["hourly"]["sea_surface_temperature"]) if t <= simdi and v is not None]
            return float(np.mean(v)) if v else None
        T = [ort(x) for x in (data if isinstance(data, list) else [data])]
        if T and T[0] is not None:
            yol = [t for t in T[1:] if t is not None]
            return {"sst": T[0], "yol": round(float(np.mean(yol)), 1) if yol else None, "source": "Open-Meteo Marine (son 3 gün)"}
    except (FetchError, LookupError, ValueError, TypeError, AttributeError):
        pass
    return {"sst": climatology(today_local()), "yedek": True, "source": "Klimatoloji (yaklaşık)"}
