"""İlçe bazında saat saat yağış: ilk 3 saatte radar simülasyonu, sonrasında modellerin ortak tahmini."""
from __future__ import annotations

import math
from datetime import datetime, timedelta

import numpy as np

from .thermo import compass_tr, vector_mean_direction, wet_bulb

RADAR_WEIGHT = (0.9, 0.65, 0.35)     # 0–1, 1–2, 2–3. saat: radar simülasyonunun payı


def model_chance(mm: float) -> float:
    """Tek bir modelin miktarından kaba yağış olasılığı: 0.1 mm "kesin yağar", 0 mm "kesin yağmaz" demek değildir."""
    return 0.05 if mm <= 0 else min(0.9, 0.4 + 0.5 * mm)


def snow_fraction(t: float, td: float | None, t850: float | None) -> float:
    """Yağışın kar olarak düşme payı (0 yağmur, 0.5 sulu kar, 1 kar): ıslak termometre + varsa 850 hPa."""
    tw = float(wet_bulb(np.array(t), np.array(td if td is not None else t - 1.5)))
    f = 1.0 if tw <= 0.3 else 0.0 if tw >= 1.7 else (1.7 - tw) / 1.4
    if t850 is not None and t850 > -3.0:          # üst seviyede erime: kıyıda kar beklenmez
        f *= max(0.0, 1 - (t850 + 3.0) / 3.0)
    return f


def _mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def build(models: dict[str, dict[datetime, dict]], now: datetime, nowcast: list[dict] | None,
          radar_time: datetime | None, hours: int = 48) -> list[dict]:
    """Bir ilçenin saatlik satırları. now, UTC ve saat dilimli olmalıdır."""
    h0 = now.replace(minute=0, second=0, microsecond=0)
    out = []
    for i in range(hours):
        t = h0 + timedelta(hours=i)
        rec = {n: m[t] for n, m in models.items() if t in m}
        rad = None
        if nowcast and radar_time and i <= 3:
            seg = [r for r in nowcast if t <= radar_time + timedelta(minutes=r["m"]) < t + timedelta(hours=1)]
            seg = [r for r in seg if radar_time + timedelta(minutes=r["m"]) >= now - timedelta(minutes=15)]
            if seg:
                rad = (_mean([r["r"] for r in seg]), max(r["p"] for r in seg))
        if not rec and rad is None:
            continue
        mm = _mean([r["mm"] for r in rec.values()])
        p = _mean([model_chance(r["mm"]) for r in rec.values()])
        src = "model"
        if rad is not None:
            w = RADAR_WEIGHT[min(2, max(0, int((t - now).total_seconds() / 3600 + 0.5)))] if mm is not None else 1.0
            mm = w * rad[0] + (1 - w) * (mm or 0.0)
            p = w * rad[1] + (1 - w) * (p or 0.0)
            src = "radar"
        fr = _mean([snow_fraction(r["t"], r["td"], r["t850"]) for r in rec.values() if r["t"] is not None])
        dirs = [r["wd"] for r in rec.values() if r["wd"] is not None]
        kind = "yok"
        if p >= 0.3 and mm >= 0.05:
            kind = "yağış" if fr is None else "yağmur" if fr < 0.25 else "sulu kar" if fr < 0.7 else "kar"
        amounts = [r["mm"] for r in rec.values()]
        out.append({"t": t.isoformat(), "mm": round(mm, 2), "p": round(p, 2), "kind": kind,
                    "snow": round(mm * (fr or 0) ** 2, 2), "fs": round(fr, 2) if fr is not None else None,
                    "temp": _r(_mean([r["t"] for r in rec.values()])), "ws": _r(_mean([r["ws"] for r in rec.values()])),
                    "wd": compass_tr(float(vector_mean_direction(np.array(dirs)))) if dirs else None,
                    "lo": round(min(amounts), 1) if amounts else None, "hi": round(max(amounts), 1) if amounts else None,
                    "src": src, "n": len(rec)})
    return out


def _r(x):
    return round(x, 1) if x is not None else None


def steering(models: dict[str, dict[datetime, dict]], now: datetime) -> tuple[float, float] | None:
    """700 hPa rüzgarı → yağış sistemlerinin taşınma vektörü (u, v km/sa)."""
    t = now.replace(minute=0, second=0, microsecond=0)
    uv = []
    for m in models.values():
        r = m.get(t)
        if r and r.get("ws700") is not None and r.get("wd700") is not None:
            a = math.radians(r["wd700"])
            uv.append((-r["ws700"] * math.sin(a) * 3.6, -r["ws700"] * math.cos(a) * 3.6))
    return (sum(u for u, _ in uv) / len(uv), sum(v for _, v in uv) / len(uv)) if uv else None


def summary(rows: list[dict]) -> str:
    """Tek cümlelik saatlik özet."""
    from ..sources.hourly import local
    wet = [r for r in rows if r["kind"] != "yok"]
    if not wet:
        return f"Önümüzdeki {len(rows)} saatte yağış beklenmiyor."
    f = wet[0]
    block = [f]
    for r in rows[rows.index(f) + 1:]:
        if r["kind"] == "yok":
            break
        block.append(r)
    total = sum(r["mm"] for r in block)
    a, b = local(datetime.fromisoformat(block[0]["t"])), local(datetime.fromisoformat(block[-1]["t"])) + timedelta(hours=1)
    day = lambda d: {0: "bugün", 1: "yarın"}.get((d.date() - local(datetime.fromisoformat(rows[0]["t"])).date()).days,
                                                    f"{d.day}.{d.month:02d}")
    kinds = {r["kind"] for r in block}
    kind = "kar" if kinds == {"kar"} else "yağmur" if kinds == {"yağmur"} else "yağış" if "yağış" in kinds else "karla karışık yağış"
    start = "Şu anda" if f is rows[0] else f"{day(a).capitalize()} {a:%H.00}'dan itibaren".replace("'dan", " saatinden")
    end = f"{b:%H.00}" if day(a) == day(b) else f"{day(b)} {b:%H.00}"
    amount = f"{total:.1f}".replace(".", ",")
    return f"{start} {kind}, {end} saatine kadar (toplam {amount} mm)."
