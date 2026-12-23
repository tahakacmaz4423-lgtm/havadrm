"""Sabitler: konumlar, eşikler, veri kaynağı adresleri."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Point:
    key: str
    name: str
    lat: float
    lon: float


# İstanbul'un kar açısından farklı davranan dört alt bölgesi.
# Kuzey ve yüksek kesimler (Çatalca, Arnavutköy, Sancaktepe) ile Karadeniz kıyısı (Şile)
# çoğu olayda merkezden önce ve daha fazla kar alır.
POINTS: list[Point] = [
    Point("merkez", "İstanbul merkez", 41.01, 28.98),
    Point("catalca", "Çatalca / Arnavutköy", 41.20, 28.55),
    Point("sile", "Şile (Karadeniz kıyısı)", 41.17, 29.61),
    Point("anadolu", "Sancaktepe / Çekmeköy", 41.00, 29.24),
]
MAIN_POINT = POINTS[0]

# Güneybatı Karadeniz: İstanbul'a kuzeydoğulu akışta denizden nem ve ısı taşınan bölge.
SEA_POINT = (41.60, 29.20)

TZ = "Europe/Istanbul"


def simdi() -> datetime:
    """Şu an (UTC). HAVADRM_SIMDI ayarlıysa o an: geçmiş bir günü yeniden yaşatmak için (araclar/prova.py)."""
    s = os.environ.get("HAVADRM_SIMDI")
    return datetime.fromisoformat(s).astimezone(timezone.utc) if s else datetime.now(timezone.utc)


def now_local() -> datetime:
    return simdi().astimezone(ZoneInfo(TZ))


def today_local() -> date:
    """İstanbul takvim günü (sunucu UTC'de çalışsa da)."""
    return now_local().date()


# Kar fiziği eşikleri
T850_SNOW = -3.0          # °C, bu değerin altında yağış kar olarak inmeye başlar (yağış şiddetiyle birlikte)
T850_COLD = -5.0          # °C, kıyıya kadar tutan kar için klasik eşik
WETBULB_SNOW = 1.0        # °C, yüzey ıslak termometre eşiği
T2M_ACCUM = 0.5           # °C, karın yerde tutması için yüzey sıcaklığı
SEA_EFFECT_DT = 13.0      # °C, deniz yüzeyi − 850 hPa farkı (göl/deniz etkili kar kriteri)
SEA_EFFECT_DIR = (330.0, 80.0)   # derece, Karadeniz üzerinden İstanbul'a fetch veren rüzgar sektörü (KKB→DKD)

# Open-Meteo ensemble modelleri: (kod, ad, gün). GEFS 0.25° basınç seviyesi değişkeni vermediği için
# 850 hPa verisi olan ve 35 güne uzanan 0.5° koşusu kullanılır.
ECMWF = ("ecmwf_ifs025", "ECMWF IFS ENS", 15)
GEFS = ("gfs05", "NCEP GEFS", 35)
GEM = ("gem_global", "GEM GEPS", 16)      # Kanada; 21 üye, yalnız Open-Meteo API'sinden

HORIZON_DAYS = 35

CACHE_DIR = Path(os.environ.get("HAVADRM_CACHE", Path.cwd() / ".cache"))

# Klimatoloji dönemi (ERA5)
CLIM_START = "1991-01-01"
CLIM_END = "2020-12-31"
