"""Tahmin karnesi için gerçekleşen kar ve kar bildirimi kararı.

Gerçekleşen kar, tahminin normaliyle aynı kaynaktan (Open-Meteo arşivi, ERA5 tabanlı) ve aynı tanımla alınır:
İstanbul'un 4 noktasından herhangi birinde günlük kar (cm). Arşiv birkaç gün geriden gelir. Karşılaştırma uygulamada,
saklanan günlük raporlarla (history/…) yapılır.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from ..config import POINTS, TZ, now_local
from ..net import fetch_json
from .climatology import ARCHIVE_URL
from .commentary import _aralik, pct

DAYS = 120


def observed(today: date) -> dict:
    data = fetch_json(ARCHIVE_URL, params={
        "latitude": ",".join(str(p.lat) for p in POINTS), "longitude": ",".join(str(p.lon) for p in POINTS),
        "start_date": (today - timedelta(days=DAYS)).isoformat(), "end_date": (today - timedelta(days=1)).isoformat(),
        "daily": "snowfall_sum", "timezone": TZ}, ttl=6 * 3600)
    if isinstance(data, dict):
        data = [data]
    days = {}
    for i, t in enumerate(data[0]["daily"]["time"]):
        v = [loc["daily"]["snowfall_sum"][i] for loc in data]
        if all(x is not None for x in v):          # eksik nokta varken "kar yok" denmez
            days[t] = round(max(v), 1)
    return {"generated": now_local().isoformat(timespec="minutes"), "days": days}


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
