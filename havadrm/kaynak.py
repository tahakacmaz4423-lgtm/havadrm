"""Her veri kaynağının durumu: model başlangıcı, yayımlanma, indirilme ve geçerlilik anları ayrı tutulur.

Kaynağın söylemediği an None kalır; indirilme ya da ilk geçerlilik saatinden başlangıç türetilmez.
Durum: "güncel", "kısmi" (bir bölümü gelmedi), "eski" (veri var ama yeterince yeni değil), "yedek" (asıl kaynağın yerine başka veri), "eksik".
"""
from __future__ import annotations

import threading
from datetime import date, datetime, timezone

SIRA = {"eksik": 0, "yedek": 1, "eski": 2, "kısmi": 3, "güncel": 4}
_kayit: dict[str, dict] = {}
_kilit = threading.Lock()


def temizle() -> None:
    with _kilit:
        _kayit.clear()


def iso(t: datetime | date | str | float | None) -> str | None:
    """UTC an ya da gün metni; saat dilimi olmayan an kabul edilmez."""
    if isinstance(t, str):
        t = datetime.fromisoformat(t) if "T" in t else date.fromisoformat(t)
    if t is None:
        return None
    if isinstance(t, (int, float)):
        t = datetime.fromtimestamp(t, timezone.utc)
    if isinstance(t, datetime):
        if t.tzinfo is None:
            raise ValueError("saat dilimi bilinmeyen an")
        return t.astimezone(timezone.utc).isoformat(timespec="minutes")
    return t.isoformat()


def yaz(ad: str, durum: str, *, yer: str, baslangic=None, yayin=None, indirme=None, gecerli=(None, None), not_: str = "") -> dict:
    """Aynı ad yeniden yazılırsa son bilgi kalır. gecerli: (ilk, son) an ya da gün."""
    if durum not in SIRA:
        raise ValueError(f"bilinmeyen durum: {durum}")
    r = {"ad": ad, "durum": durum, "yer": yer, "baslangic": iso(baslangic), "yayin": iso(yayin), "indirme": iso(indirme),
         "gecerli": [iso(gecerli[0]), iso(gecerli[1])], "not": not_}
    with _kilit:
        _kayit[ad] = r
    return r


def eksik(ad: str, yer: str, neden) -> None:
    yaz(ad, "eksik", yer=yer, not_=str(neden)[:240])


def liste() -> list[dict]:
    with _kilit:
        return sorted((dict(r) for r in _kayit.values()), key=lambda r: (SIRA[r["durum"]], r["ad"]))
