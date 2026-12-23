"""Tahmin karnesi için gerçekleşen kar ve kar bildirimi kararı.

Gerçekleşen kar, tahminin normaliyle aynı kaynaktan (ERA5; açık arşiv, olmazsa Open-Meteo API) ve aynı tanımla alınır:
İstanbul'un 4 noktasından herhangi birinde günlük kar (cm). Arşiv birkaç gün geriden gelir. Karşılaştırma uygulamada,
saklanan günlük raporlarla (history/…) yapılır.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from ..config import POINTS, TZ, now_local
from ..net import FetchError, fetch_json
from ..sources import metar, om
from .climatology import ARCHIVE_URL
from .commentary import _aralik, pct

DAYS = 120


def observed(today: date) -> dict:
    try:
        return _archive(today)
    except FetchError:
        return _api(today)


def _archive(today: date) -> dict:
    """ERA5 saatlik karı açık arşivden: günlük toplam yerel güne göre, 1 mm su = 0,7 cm kar (Open-Meteo ile aynı)."""
    tz = ZoneInfo(TZ)
    a = datetime.combine(today - timedelta(days=DAYS), datetime.min.time(), tz)
    key = ("copernicus_era5", "snowfall_water_equivalent")
    t, v = om.series([key], POINTS, a, datetime.combine(today, datetime.min.time(), tz))[key]
    per: dict[str, list] = {}
    for i, h in enumerate(t):                    # h anındaki değer önceki saatin toplamıdır
        per.setdefault(datetime.fromtimestamp((h - 1) * 3600, tz).date().isoformat(), []).append(v[:, i])
    days = {d: round(float(np.sum(x, axis=0).max() * 0.7), 1) for d, x in per.items()
            if len(x) == 24 and np.isfinite(x).all()}
    return {"generated": now_local().isoformat(timespec="minutes"), "days": days}


def _api(today: date) -> dict:
    data = fetch_json(ARCHIVE_URL, params={
        "latitude": ",".join(str(p.lat) for p in POINTS), "longitude": ",".join(str(p.lon) for p in POINTS),
        "start_date": (today - timedelta(days=DAYS)).isoformat(), "end_date": (today - timedelta(days=1)).isoformat(),
        "daily": "snowfall_sum", "models": "era5", "timezone": TZ}, ttl=6 * 3600)
    if isinstance(data, dict):
        data = [data]
    days = {}
    for i, t in enumerate(data[0]["daily"]["time"]):
        v = [loc["daily"]["snowfall_sum"][i] for loc in data]
        if all(x is not None for x in v):          # eksik nokta varken "kar yok" denmez
            days[t] = round(max(v), 1)
    return {"generated": now_local().isoformat(timespec="minutes"), "days": days}


def havalimani(today: date, gecmis: list[dict]) -> dict:
    """Üç havalimanının METAR gözlemi: gün gün kar saati ve saatlik modelimizin karnesi (history'deki `saat` kayıtlarıyla)."""
    obs = metar.son(DAYS)
    G = {k: metar.gunluk(v, ZoneInfo(TZ)) for k, v in obs.items()}
    gun = {d: {k: g[d][1:] for k, g in G.items() if d in g and g[d][0] >= 18} for d in sorted({d for g in G.values() for d in g}) if d < today.isoformat()}
    return {"hava": {d: x for d, x in gun.items() if x}, "saatlik": saat_karne(obs, gecmis)}


def saat_karne(obs: dict[str, dict[int, tuple[str, int]]], gecmis: list[dict]) -> dict:
    """{vade: {n, yagis: [söylenen, tutan, olan, yakalanan], kar: [...]}}; vade 1 = ilk 24 saat"""
    out = {str(v): {"n": 0, "yagis": [0, 0, 0, 0], "kar": [0, 0, 0, 0]} for v in (1, 2, 3)}
    for h in gecmis:
        for k, R in (h.get("saat") or {}).items():
            for i, (t, _p, _k, sf) in enumerate(R):
                s = int(datetime.fromisoformat(t + ":00+00:00").timestamp() // 3600)
                o = obs.get(k, {}).get(s)
                if o is None or i // 24 > 2:
                    continue
                r = out[str(i // 24 + 1)]
                r["n"] += 1
                for ad, de, ol in (("yagis", bool(sf), o[0] != "yok"), ("kar", sf[:1] in ("k", "s") and bool(sf), o[0] in ("kar", "sulu kar"))):
                    r[ad] = [a + int(b) for a, b in zip(r[ad], (de, de and ol, ol, de and ol))]
    return out


def read_history(path: str) -> list[dict]:
    """db_list as_file çıktısı (satır başına bir belge) → history belgeleri."""
    out = []
    for line in Path(path).read_text().splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        d = rec.get("data") if isinstance(rec, dict) else None
        if isinstance(d, dict) and "generated" in d and isinstance(d.get("p"), dict):
            out.append(d)
    return out


def _peak(h: dict) -> dict | None:
    a = h.get("aday") or {}
    return a if a.get("p") is not None and a.get("peak") else None


def alert(new: dict, history: list[dict]) -> str | None:
    """Yeni rapor önceki rapora göre haber vermeye değer mi? Değerse bildirim metni (≤ 200 karakter)."""
    a = _peak(new)
    if not a:
        return None
    old = max((h for h in history if h["generated"] < new["generated"]), key=lambda h: h["generated"], default=None)
    r, p, today = _aralik(a["start"], a["end"]), a["p"], date.fromisoformat(new["date"])
    lead = (date.fromisoformat(a["peak"]) - today).days
    o = _peak(old) if old else None
    was = old["p"].get(a["peak"]) if old else None      # aynı günün önceki raporda aldığı değer
    if p >= 0.30 and (was is None or was < 0.30):
        return f"Kar potansiyeli güçlendi: {r}, olasılık {pct(p)} (normali {pct(a['base'])})."
    if lead <= 3 and p >= 0.40 and (was is None or p - was >= 0.10):
        return f"Kar yaklaşıyor: {r}, olasılık {pct(p)}."
    if was is not None and p >= 0.20 and p - was >= 0.10:
        return f"Kar olasılığı arttı: {r}, {pct(was)} → {pct(p)}."
    if o and o["p"] >= 0.30 and new["p"].get(o["peak"]) is not None and new["p"][o["peak"]] < 0.15:
        return f"{_aralik(o['start'], o['end'])} kar potansiyeli zayıfladı: {pct(o['p'])} → {pct(new['p'][o['peak']])}."
    if o and min(p, o["p"]) >= 0.20 and abs((date.fromisoformat(a["peak"]) - date.fromisoformat(o["peak"])).days) >= 3:
        return f"Potansiyel tarih değişti: {_aralik(o['start'], o['end'])} yerine {r}, olasılık {pct(p)}."
    return None


def sinama() -> str:
    """Saatlik modelin eğitimde görmediği kışlardaki sınav sonucu, tek paragraf."""
    from . import kendi
    s = kendi.katsayi()["sinama"]["saat"]
    y, k = s["yagis"], s["kar"]
    return (f"Geçmiş kışlarla sınadım; her kış, model onu hiç görmeden tahmin edildi. Bir gün kala yağış dediği her 100 saatin {100 * y[1] / y[0]:.0f} tanesi yağışlı çıktı. "
            f"Kar dediği {k[0]} saatin {k[1]} tanesinde kar ya da sulu kar yağdı, kar yağan {k[2]} saatin {k[3]} tanesini yakaladı. "
            "Saatin şiddetini (hafif, orta, yoğun) tutturmak daha zor; şiddet ikonunu 3 saat ileri geri düşün.")
