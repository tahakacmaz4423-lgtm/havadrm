"""Güneybatı Karadeniz deniz yüzeyi sıcaklığı (SST)."""
from __future__ import annotations

from datetime import date

import numpy as np

from .. import dogrula, kaynak, net
from ..config import SEA_POINT, SEA_YOL, TZ, now_local, today_local
from ..net import FetchError, fetch_json

MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
KAYNAK = "Karadeniz su sıcaklığı"
YER = "Open-Meteo Marine"
EN_AZ = 36                     # saat; son üç günün en az yarısı gelmeden ortalama "ölçüm" sayılmaz
ARALIK = (-2.0, 35.0)          # °C; dışındaki değer başka birimdedir ya da bozuktur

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


def yedek_mi(sst: dict | None) -> bool:
    return bool((sst or {}).get("yedek"))


NOT = "iklim normali, güncel ölçüm yok"       # yedek değerin yanında bütün ekranlarda yazılan söz


def ek(sst: dict | None) -> str:
    """Değerin yanına yazılacak açıklama: yedekte " (iklim normali, …)", ölçümde boş."""
    return f" ({NOT})" if yedek_mi(sst) else ""


def yedek() -> dict:
    return {"sst": climatology(today_local()), "yol": None, "yedek": True, "source": "Klimatoloji (yaklaşık)"}


def _istek() -> dict:
    P = (SEA_POINT, *SEA_YOL)
    return {"latitude": ",".join(str(p[0]) for p in P), "longitude": ",".join(str(p[1]) for p in P),
            "hourly": "sea_surface_temperature", "timezone": TZ, "past_days": 3, "forecast_days": 1}


def load() -> dict:
    """sst: İstanbul açığı (modellerin ayarlandığı nokta); yol: kuzeydoğu rüzgarının geçtiği hattın ortalaması, yalnız bilgi olarak gösterilir."""
    try:
        L = dogrula.noktalar(fetch_json(MARINE_URL, params=_istek(), ttl=6 * 3600), [SEA_POINT, *SEA_YOL], ad="Deniz sıcaklığı",
                             degisken=["sea_surface_temperature"], tz=TZ)
        simdi = now_local().strftime("%Y-%m-%dT%H:%M")            # yalnız geçmiş 3 gün: gelecek günlerin soğuması `outlook`ta ayrıca hesaplanır
        ilk = str(today_local())
        if not L[0]["hourly"]["time"][0] < ilk <= L[0]["hourly"]["time"][-1][:10]:
            raise FetchError("Deniz sıcaklığı: tarih aralığı bugünü içermiyor")

        def ort(x):
            v = [v for t, v in zip(x["hourly"]["time"], x["hourly"]["sea_surface_temperature"]) if t <= simdi and v is not None and ARALIK[0] <= v <= ARALIK[1]]
            return float(np.mean(v)) if len(v) >= EN_AZ else None
        T = [ort(x) for x in L]
        if T[0] is None:
            raise FetchError("Deniz sıcaklığı: İstanbul açığında yeterli saat yok")
    except (FetchError, LookupError, ValueError, TypeError, AttributeError) as e:
        kaynak.yaz(KAYNAK, "yedek", yer="Aylık iklim normali", not_=f"Güncel veri alınamadı; yaklaşık iklim normali kullanılıyor. Neden: {e}"[:240])
        return yedek()
    yol = [t for t in T[1:] if t is not None]
    kaynak.yaz(KAYNAK, "güncel", yer=YER, indirme=net.bilgi(MARINE_URL, _istek())["indirme"], gecerli=(L[0]["hourly"]["time"][0][:10], ilk),
               not_="Son üç günün ortalaması. Model başlangıcını kaynak bildirmiyor.")
    return {"sst": T[0], "yol": round(float(np.mean(yol)), 1) if yol else None, "source": "Open-Meteo Marine (son 3 gün)"}
