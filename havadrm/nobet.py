"""Kar nöbeti: kar yaklaşınca radarı kendi kendine tazeler ve bant gelirken haber verir.

Nöbet yalnız kar beklenen saatlerde çalışır; kar yokken hiç başlamaz. Bekleme bu programın içinde geçer, bu yüzden
nöbet sürerken Claude çalışmaz: program ancak haber verecek bir şey olduğunda ya da süresi dolduğunda biter.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import radar_arsiv
from .analysis import nowcast
from .config import TZ, simdi

ONCE = timedelta(hours=3)        # ilk kar saatinden bu kadar önce başlar
SONRA = timedelta(hours=3)       # son kar saatinden bu kadar sonra biter
UFUK = timedelta(hours=48)
ESIK_SAAT, ESIK_GUN = .25, .40   # saatlik kar olasılığı; kar raporundaki günlük olasılık
HABER_DK, SESSIZ = 90, timedelta(hours=6)
ILK = "florya"


def _yerel(s: str, saat: int) -> datetime:
    from zoneinfo import ZoneInfo
    return datetime.fromisoformat(s).replace(hour=saat, tzinfo=ZoneInfo(TZ))


def pencere(hourly: dict | None, days: list[dict] | None, now: datetime) -> dict | None:
    """Önümüzdeki 48 saatte nöbet tutulacak aralık: {"bas", "son"} ya da None."""
    H = []
    for x in ((hourly or {}).get("districts") or {}).values():
        H += [datetime.fromisoformat(r["t"]) for r in x["rows"] if r["sf"][:1] in ("k", "s") or r["pk"] >= ESIK_SAAT]
    H = [t for t in H if now - timedelta(hours=1) <= t <= now + UFUK]
    if H:
        bas, son = min(H) - ONCE, max(H) + SONRA
    else:                                                   # saatlik model görmüyor ama kar raporu ciddi görüyorsa o gün boyunca bakılır
        G = [d["date"] for d in days or [] if d["lead"] <= 2 and (d.get("p") or 0) >= ESIK_GUN]
        if not G:
            return None
        bas, son = _yerel(min(G), 0), _yerel(max(G), 23)
    bas, son = max(bas, now), min(son, now + UFUK)
    return {"bas": bas.isoformat(timespec="minutes"), "son": son.isoformat(timespec="minutes")} if son > bas else None


def haber(hourly: dict, radar_time: str, now: datetime, son_haber: dict | None) -> dict | None:
    """Kar 90 dakika içinde bir ilçeye ulaşıyorsa bildirim. Aynı yağış için 6 saat içinde ikinci kez haber verilmez;
    tek istisna: önce başka ilçe haber verildiyse, Florya'ya ulaşırken bir kez daha."""
    t0, L = datetime.fromisoformat(radar_time), []
    for k, x in hourly["districts"].items():
        if not x.get("nowcast"):
            continue
        n = nowcast.nokta_yorumu(x["name"], x["nowcast"], t0, now, x["rows"])
        if n.get("gelis") is not None and n["gelis"] <= HABER_DK and n["tur"] in ("kar", "sulu kar"):
            L.append((k != ILK, n["gelis"], k, n))
    if not L:
        return None
    baslar = [x for x in L if x[1] <= 0]
    _, _, k, n = min(baslar or L, key=lambda x: x[:2])           # yağmaya başlayan yer önce söylenir; Florya'ya varış hemen ardından
    ilk = next((x[3] for x in L if x[2] == ILK and k != ILK), None)
    yer = ILK if ilk else k
    if son_haber and now - datetime.fromisoformat(son_haber["t"]) < SESSIZ and (son_haber["yer"] == ILK or yer != ILK):
        return None
    metin = " ".join([n["metin"][0], ilk["metin"][0]] if ilk else n["metin"][:2])
    diger = sum(x[2] not in (k, yer) for x in L)
    if diger:
        metin += f" {diger} ilçede daha kar görünüyor."
    return {"t": now.isoformat(timespec="minutes"), "yer": yer, "metin": ("Kar yaklaşıyor: " if n["gelis"] > 0 else "Kar başladı: ") + metin}


def tut(cikti: str, dakika: float = 105, aralik: float = 15) -> dict:
    """Süre dolana ya da haber çıkana kadar radarı `aralik` dakikada bir tazeler. Dönen: app_data.build çıktısı + bildirim, surdur."""
    from .app_data import build
    d = Path(cikti)
    durum = d / "nobet.json"
    S = json.loads(durum.read_text()) if durum.exists() else {}
    bitis = time.monotonic() + 60 * dakika
    while True:
        p = S.get("pencere")
        if p and simdi() >= datetime.fromisoformat(p["son"]):          # süresi geçmiş aralık: radar indirmeden biter
            return {"files": [], "arsiv": [], "errors": [], "bildirim": None, "surdur": False}
        if p and simdi() < datetime.fromisoformat(p["bas"]):          # kar saati gelmedi: radar bile indirilmez
            kalan = (datetime.fromisoformat(p["bas"]) - simdi()).total_seconds()
            if kalan > bitis - time.monotonic():
                time.sleep(max(0.0, bitis - time.monotonic()))
                return {"files": [], "arsiv": [], "errors": [], "bildirim": None, "surdur": True}
            time.sleep(kalan)
        m, h = build("radar", cikti, arsivle=False), None
        if any(f["path"] == "forecast/hourly" for f in m["files"]):
            h = json.loads((d / "hourly.json").read_text())
            yeni = pencere(h, None, simdi())
            if p and yeni:                                             # pencere yalnız uzayabilir; kar kesin bitmeden nöbet bırakılmaz
                p["son"] = max(p["son"], yeni["son"], key=datetime.fromisoformat)
            S["pencere"] = p or yeni
        x = haber(h, h["radar_time"], simdi(), S.get("haber")) if h and h.get("radar_time") else None
        if x:
            S["haber"] = x
        durum.write_text(json.dumps(S, ensure_ascii=False))
        surdur = bool(S.get("pencere")) and simdi() < datetime.fromisoformat(S["pencere"]["son"])
        if x or not surdur or time.monotonic() + 60 * aralik > bitis:
            fs = next((r.get("fs") for r in ((h or {}).get("districts", {}).get(ILK) or {}).get("rows") or []), None)
            return {**m, "arsiv": radar_arsiv.paketle(d, fs), "bildirim": x and x["metin"], "surdur": surdur}
        time.sleep(60 * aralik)
