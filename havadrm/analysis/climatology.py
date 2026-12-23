"""ERA5 İstanbul kar günü klimatolojisi ve teleconnection koşullu olasılık çarpanları.

Normal, son 30 kışın (araclar/kar_kaydi.py ile kurulan kayıt; karneyle aynı kaynak) kar günü oranıdır. 1981–2026 kışlarında
yalnız geçmişe bakılarak sınandı: son 5–15 kışa bakmak ya da eğilimi uzatmak sonraki kışı daha kötü bildi.

Olay tanımı (ensemble analiziyle aynı): İstanbul noktalarından herhangi birinde günlük kar ≥ 1 cm.
Çarpan (lift) = gözlenen kar günü / mevsimsel taban orandan beklenen kar günü, Bayes büzülmesiyle.
"""
from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from ..config import CLIM_END, CLIM_START, POINTS, TZ
from ..net import fetch_json

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
SNOW_EVENT_CM = 1.0
SHRINK = 15.0  # büzülme için sanal beklenen olay sayısı
KIS = 30       # normalin dayandığı kış sayısı
WINDOW = 15    # taban oran yumuşatma yarı genişliği (gün)

AO_BINS = [(-99, -1.5, "≤ −1.5"), (-1.5, -0.5, "−1.5 … −0.5"), (-0.5, 0.5, "nötr (−0.5 … 0.5)"),
           (0.5, 1.5, "0.5 … 1.5"), (1.5, 99, "≥ 1.5")]
MJO_LAGS = range(8, 17)  # MJO etkisinin Avrupa/Akdeniz'e ulaşma gecikmesi (gün)


BUNDLED = Path(__file__).resolve().parent.parent / "data" / "era5_istanbul_snow.json"


def load_era5_snow() -> dict[date, bool]:
    """Depodaki hazır ERA5 kar günü listesini okur; yoksa Open-Meteo arşivinden indirir."""
    if BUNDLED.exists():
        meta = json.loads(BUNDLED.read_text())
        snow = {date.fromisoformat(x) for x in meta["snow_days"]}
        d, end = date.fromisoformat(meta["start"]), date.fromisoformat(meta["end"])
        out = {}
        while d <= end:
            out[d] = d in snow
            d += timedelta(days=1)
        return out
    return download_era5_snow()


def download_era5_snow() -> dict[date, bool]:
    data = fetch_json(ARCHIVE_URL, params={
        "latitude": ",".join(str(p.lat) for p in POINTS),
        "longitude": ",".join(str(p.lon) for p in POINTS),
        "start_date": CLIM_START, "end_date": CLIM_END,
        "daily": "snowfall_sum", "timezone": TZ,
    }, ttl=-1, timeout=300)  # geçmiş değişmez: kalıcı önbellek
    if isinstance(data, dict):
        data = [data]
    days = [date.fromisoformat(t) for t in data[0]["daily"]["time"]]
    arr = np.array([[np.nan if v is None else v for v in loc["daily"]["snowfall_sum"]] for loc in data], dtype=float)
    mx = np.nanmax(arr, axis=0)
    return {d: bool(v >= SNOW_EVENT_CM) for d, v in zip(days, mx) if np.isfinite(v)}


def _doy(d: date) -> int:
    """29 Şubat'ı 28 Şubat'a katlayan 1–365 gün numarası."""
    if d.month == 2 and d.day == 29:
        d = d - timedelta(days=1)
    return date(2001, d.month, d.day).timetuple().tm_yday


# ERA5 indirilemediğinde kullanılan yaklaşık değerler (açıkça "yaklaşık" olarak raporlanır).
# Aylık günlük kar olasılığı: İstanbul'un 4 noktasından herhangi birinde ≥1 cm.
APPROX_MONTHLY = {1: 0.14, 2: 0.13, 3: 0.05, 4: 0.004, 5: 0.0, 6: 0.0, 7: 0.0, 8: 0.0, 9: 0.0,
                  10: 0.0, 11: 0.01, 12: 0.06}
# Literatüre dayalı varsayılan çarpanlar (negatif AO/NAO → Balkan/Karadeniz soğuk hava girişleri;
# MJO faz 6–8 → 10–15 gün sonra NAO−, faz 2–4 → NAO+; Cassou 2008, Türkeş & Erlat 2003).
APPROX_INDEX_LIFT = {"ao": [2.0, 1.4, 1.0, 0.7, 0.45], "nao": [1.7, 1.3, 1.0, 0.8, 0.6]}
APPROX_MJO_LIFT = {"1": 1.0, "2": 0.85, "3": 0.8, "4": 0.85, "5": 1.0, "6": 1.25, "7": 1.35, "8": 1.25,
                   "zayif": 1.0}


def son_kislar(snow: dict[date, bool], n: int = KIS) -> dict[date, bool]:
    """Kaydın son n kışı (Temmuz–Haziran)."""
    son = max(snow)
    kis = son.year + (son.month > 6)
    return {d: s for d, s in snow.items() if d.year + (d.month > 6) > kis - n}


def _oran(snow: dict[date, bool]) -> np.ndarray:
    counts, totals, base = np.zeros(366), np.zeros(366), np.zeros(366)
    for d, s in snow.items():
        k = _doy(d)
        counts[k] += s
        totals[k] += 1
    for k in range(1, 366):
        idx = [((k - 1 + j) % 365) + 1 for j in range(-WINDOW, WINDOW + 1)]
        n = totals[idx].sum()
        base[k] = counts[idx].sum() / n if n else 0.0
    return base


class Climatology:
    def __init__(self, snow: dict[date, bool]):
        self.snow = snow
        self.approximate = not snow
        self.source = "ERA5 (Open-Meteo arşivi), son 30 kış" if snow else "Yaklaşık (ERA5 indirilemedi; literatür tabanlı)"
        if snow:
            self._hep = _oran(snow)                         # çarpanlar bütün kayıttan ölçülür, kendi normaliyle kıyaslanır
            base = _oran(son_kislar(snow))
        else:
            base = np.zeros(366)
            raw = np.zeros(366)
            for k in range(1, 366):
                raw[k] = APPROX_MONTHLY[(date(2001, 1, 1) + timedelta(days=k - 1)).month]
            for k in range(1, 366):
                idx = [((k - 1 + j) % 365) + 1 for j in range(-WINDOW, WINDOW + 1)]
                base[k] = raw[idx].mean()
        self._base = base
        self._hep = self._hep if snow else base
        self.years = len({d.year for d in snow})

    def base_rate(self, d: date) -> float:
        return float(self._base[_doy(d)])

    def winter_days_per_season(self) -> float:
        return float(sum(self._base[1:366]))

    # --- koşullu çarpanlar ---------------------------------------------------
    def _lift(self, days: list[date], lag: int = 0) -> tuple[float, int, float]:
        obs = exp = 0.0
        n = 0
        for d in days:
            t = d + timedelta(days=lag)
            if t in self.snow:
                obs += self.snow[t]
                exp += self._hep[_doy(t)]
                n += 1
        lift = (obs + SHRINK) / (exp + SHRINK) if n else 1.0
        return lift, n, obs

    def index_lifts(self, series: list[tuple[date, float]], name: str = "ao") -> list[dict]:
        """AO/NAO gibi bir indeksin aralıklarına göre aynı gün kar çarpanları (Kasım–Mart)."""
        if self.approximate:
            return [{"lo": lo, "hi": hi, "label": label, "lift": lf, "n": 0, "events": 0}
                    for (lo, hi, label), lf in zip(AO_BINS, APPROX_INDEX_LIFT.get(name, APPROX_INDEX_LIFT["nao"]))]
        out = []
        winter = [(d, v) for d, v in series if d in self.snow and d.month in (11, 12, 1, 2, 3)]
        for lo, hi, label in AO_BINS:
            days = [d for d, v in winter if lo < v <= hi]
            lift, n, obs = self._lift(days)
            out.append({"lo": lo, "hi": hi, "label": label, "lift": lift, "n": n, "events": int(obs)})
        return out

    def mjo_lifts(self, rmm: list[dict]) -> dict:
        """MJO fazı (genlik ≥ 1) sonrası 8–16 gün içindeki kar çarpanları."""
        if self.approximate:
            return {k: {"lift": v, "n": 0, "events": 0} for k, v in APPROX_MJO_LIFT.items()}
        out = {}
        winter = [r for r in rmm if r["date"] in self.snow and r["date"].month in (11, 12, 1, 2, 3)]
        groups: dict[str, list[date]] = {str(p): [] for p in range(1, 9)}
        groups["zayif"] = []
        for r in winter:
            key = str(r["phase"]) if r["amp"] >= 1.0 else "zayif"
            groups[key].append(r["date"])
        for key, days in groups.items():
            obs = exp = 0.0
            for lag in MJO_LAGS:
                for d in days:
                    t = d + timedelta(days=lag)
                    if t in self.snow:
                        obs += self.snow[t]
                        exp += self._hep[_doy(t)]
            lift = (obs / len(MJO_LAGS) + SHRINK) / (exp / len(MJO_LAGS) + SHRINK) if days else 1.0
            out[key] = {"lift": lift, "n": len(days), "events": int(round(obs / len(MJO_LAGS)))}
        return out


def lookup_index_lift(lifts: list[dict], value: float) -> dict:
    for b in lifts:
        if b["lo"] < value <= b["hi"]:
            return b
    return {"lift": 1.0, "label": "?", "n": 0, "events": 0}


def log_lift(x: float) -> float:
    return math.log(max(x, 1e-3))
