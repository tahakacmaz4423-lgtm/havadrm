"""Sabitler: konumlar, eşikler, veri kaynağı adresleri."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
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
SEA_YOL = ((42.0, 30.0), (42.4, 30.6), (43.2, 31.7), (44.0, 32.8))     # kuzeydoğu rüzgarının Karadeniz'de geçtiği hat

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


def gun_bitti(d: date) -> bool:
    """UTC günü bütünüyle geride kaldı mı? Bitmemiş günün ortalaması tahmin saatleri taşır; İstanbul'da gün üç saat önce başlar."""
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=1) <= simdi()


def son_tam_gun() -> date:
    """Tamamlanmış son UTC günü."""
    return simdi().date() - timedelta(days=1)


# Kar fiziği eşikleri
T850_SNOW = -3.0          # °C, bu değerin altında yağış kar olarak inmeye başlar (yağış şiddetiyle birlikte)
# Havalimanı gözlemleriyle ölçüldü (araclar/esik_olcum.py, 34 654 yağışlı saat): −9…−8'de yağışın %77'si kar, −8…−7'de %36'sı,
# −6…−5'te %5'i (%84 yağmur). T850_SNOW ise tek başına kullanılmaz; ıslak termometre şartıyla birlikte faz tanısıdır
# (o şart sağlanınca −6…−5'te bile gözlemin %92'si kar; eşiği −8'e çekmek hatayı büyütüyor).
T850_COLD = -8.0          # °C, sahilde de kar için elverişli üst seviye soğuğu; tek başına garanti değildir (yağış ve yüzey koşulu da gerekir)
T850_MIXED = -6.0         # °C, bunun üstünde yağış yağmurdur; −8 ile −6 arası çoğu zaman yağmur ya da karla karışık
WETBULB_SNOW = 1.0        # °C, yüzey ıslak termometre eşiği
T2M_ACCUM = 0.5           # °C, karın yerde tutması için yüzey sıcaklığı
SEA_EFFECT_DT = 13.0      # °C, deniz yüzeyi − 850 hPa farkı (göl/deniz etkili kar kriteri)


def sea_effect_t850(sst: float) -> float:
    """Karadeniz bandının kar getirdiği 850 hPa üst sınırı: bant için su ile fark, kar için T850_COLD birlikte sağlanmalı."""
    return min(sst - SEA_EFFECT_DT, T850_COLD)


SEA_EFFECT_DIR = (330.0, 80.0)   # derece, Karadeniz üzerinden İstanbul'a fetch veren rüzgar sektörü (KKB→DKD)

# Open-Meteo ensemble modelleri: (kod, ad, gün). GEFS 0.25° basınç seviyesi değişkeni vermediği için
# 850 hPa verisi olan ve 35 güne uzanan 0.5° koşusu kullanılır.
ECMWF = ("ecmwf_ifs025", "ECMWF IFS ENS", 15)
GEFS = ("gfs05", "NCEP GEFS", 35)
# ECMWF'nin yapay zekâ topluluğu (51 üye). AIFS_FROM'dan sonra Avrupa'nın payını IFS ile yarı yarıya paylaşır: Aralık 2025–Şubat 2026'da
# 1500 m sıcaklığında IFS'e eşit, 5–7. gün yağışında daha iyiydi (araclar/aifs_sinav.py; 3. günden kısası ölçülmedi).
AIFS = ("ecmwf_aifs025_ensemble", "ECMWF AIFS ENS", 15)
AIFS_FROM = 3
AVRUPA = (ECMWF[1], AIFS[1])
GEM = ("gem_global", "GEM GEPS", 16)      # Kanada; 21 üye, yalnız Open-Meteo API'sinden

HORIZON_DAYS = 35

CACHE_DIR = Path(os.environ.get("HAVADRM_CACHE", Path.cwd() / ".cache"))

# Klimatoloji dönemi (ERA5)
CLIM_START = "1991-01-01"
CLIM_END = "2026-06-30"
