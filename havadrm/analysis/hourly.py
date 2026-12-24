"""İlçe bazında saat saat hava: ilk 3 saatte radar simülasyonu, sonrasında kendi modelimiz (`kendi.py`)."""
from __future__ import annotations

import math
from datetime import datetime, timedelta

import numpy as np

from . import kendi
from . import nowcast as nowcast_
from .thermo import compass_tr, rh_from_dewpoint, vector_mean_direction

MODEL_BECERI = 0.57     # kendi modelimizin saatlik yağış becerisi (README, 4 kış)
TUR = {"": "yok", "y": "yağmur", "s": "sulu kar", "k": "kar"}


def _mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def olasilik(models: dict[str, dict[datetime, dict]], saatler: list[datetime], sst: float) -> list[dict | None]:
    """Her saat için kendi modelimizin olasılıkları; modellerin ham alanları ayrı ayrı okunup birleştirilir."""
    P = []
    say = lambda x: np.nan if x is None else x
    for m in models.values():
        R = [m.get(t, {}) for t in saatler]
        a = {k: np.array([say(r.get(k)) for r in R], float) for k in ("mm", "t", "td", "t850", "wd850", "ws850")}
        a["rh"] = rh_from_dewpoint(a["t"], np.where(np.isfinite(a["td"]), a["td"], a["t"] - 2))
        kom = lambda d: np.array([say(m.get(t + timedelta(hours=d), {}).get("mm")) for t in saatler], float)
        a["once"], a["sonra"] = (np.where(np.isfinite(x), x, a["mm"]) for x in (kom(-1), kom(1)))
        a["sst"] = np.full(len(R), float(sst))
        P.append(kendi.puan(a))
    if not P:
        return [None] * len(saatler)
    B = kendi.birlestir(P)
    return [{o: float(x[i]) for o, x in B.items()} if np.isfinite(B["yagis"][i]) else None for i in range(len(saatler))]


def radar_payi(m: float) -> float:
    """Radar simülasyonunun m dakika sonrası için payı: iki tahmin, hata karelerinin tersiyle tartılır.

    İki beceri farklı yer ve zamanlarda ölçüldü; pay yaklaşıktır."""
    e = 1 - MODEL_BECERI
    return e / (e + 1 - nowcast_.beceri(max(0.0, m)))


def tutma(t: float) -> float:
    """1 mm kar suyunun yerde kaç cm kar kalınlığı bıraktığı: 0°'de 1,1; 1°'de 0,6; 2°'de 0,1.

    Dört istasyonda 24 saatlik net örtü artışından (`araclar/kalinlik_olcum.py`, 2010–2025)."""
    return 1.18 / (1 + math.exp((t - 1.02) / 0.44))


def aralik(cm: float) -> list[int]:
    """Kar kalınlığı tahmini cm iken ölçülen değerin 10 günün yaklaşık 8'inde kaldığı aralık. 24 saatlik artışla sınandı; daha uzun toplamda yaklaşıktır."""
    return [max(0, round(.4 * cm - 2)), round(3 + 1.2 * cm)]


def build(models: dict[str, dict[datetime, dict]], now: datetime, nowcast: list[dict] | None,
          radar_time: datetime | None, hours: int = 72, sst: float = 10.0) -> list[dict]:
    """Bir ilçenin saatlik satırları. now, UTC ve saat dilimli olmalıdır."""
    h0 = now.replace(minute=0, second=0, microsecond=0)
    S = [h0 + timedelta(hours=i) for i in range(hours)]
    esik = kendi.katsayi()["esik"]["yagis"]
    out = []
    for i, (t, P) in enumerate(zip(S, olasilik(models, S, sst))):
        rec = {n: m[t] for n, m in models.items() if t in m}
        rad = None
        if nowcast and radar_time and i <= 3:
            seg = [r for r in nowcast if t <= radar_time + timedelta(minutes=r["m"]) < t + timedelta(hours=1)]
            seg = [r for r in seg if radar_time + timedelta(minutes=r["m"]) >= now - timedelta(minutes=15)]
            if seg:
                # radarın saatin ne kadarını gördüğü: içinde bulunulan saatte kalan dakikalara, sonrakilerde 60 dakikaya göre
                kalan = 60 - (now - t).total_seconds() / 60 if i == 0 else 60
                rad = (_mean([r["r"] for r in seg]), max(r["p"] for r in seg), _mean([r["m"] for r in seg]), min(1.0, 10 * len(seg) / max(kalan, 10)))
        if P is None and rad is None:
            continue
        mm = _mean([max(0.0, r["mm"]) if r["mm"] is not None else None for r in rec.values()])      # yuvarlama eksi verebiliyor
        P = P or {o: float("nan") for o in kendi.OLAY} | {"yagis": 0.0, "karma": 0.0, "kar": 0.0}
        P["yagis"] = kendi.vadele(P["yagis"], i)
        src = "model"
        if rad is not None:
            w = radar_payi(rad[2]) * rad[3] if mm is not None else 1.0          # görmediği dakikalar modelin
            mm = w * rad[0] + (1 - w) * (mm or 0.0)
            P["yagis"] = w * rad[1] + (1 - w) * P["yagis"]
            src = "radar"
        sf = kendi.sinif(P) if mm >= 0.05 or P["yagis"] >= max(.5, esik) else ""
        temp = _mean([r["t"] for r in rec.values()])
        if sf:
            mm = max(mm, 0.1)
        kar = {"k": P["kar"], "s": .5 * P["karma"]}.get(sf[:1], 0.0)
        dirs = [r["wd"] for r in rec.values() if r["wd"] is not None]
        amounts = [r["mm"] for r in rec.values()]
        out.append({"t": t.isoformat(), "mm": round(mm, 2), "p": round(P["yagis"], 2), "kind": TUR[sf[:1]], "sf": sf,
                    "pk": round(P["yagis"] * P["kar"], 2), "snow": round(mm * kar * tutma(temp or 0.0), 2), "fs": round(P["kar"], 2),
                    "cc": _r(_mean([r.get("cc") for r in rec.values()])), "temp": _r(temp), "ws": _r(_mean([r["ws"] for r in rec.values()])),
                    "wd": compass_tr(float(vector_mean_direction(np.array(dirs)))) if dirs else None,
                    "lo": round(min(amounts), 1) if amounts else None, "hi": round(max(amounts), 1) if amounts else None,
                    "src": src, "n": len(rec)} | ({"po": round(P["orta_kar"], 2)} if sf[:1] == "k" and P["orta_kar"] == P["orta_kar"] else {}))
    return out


def olcume_yasla(rows: list[dict], olcum: float, an: datetime, tau: float = 3.0) -> None:
    """Saatlik sıcaklığı anlık ölçüme yaklaştırır; düzeltme `tau` saatte e'de birine iner. Yağış türüne dokunmaz.

    Atatürk Havalimanı'nda 2023/24'ten beri: 3 saat sonrasının hatası 0,80° → 0,69°; ölçümle fark 2,5°'yi aşınca 1 saat sonrası 2,2° → 0,8°."""
    k = lambda r: max(0.0, (datetime.fromisoformat(r["t"]) - an).total_seconds() / 3600)
    v = [r for r in rows if r["temp"] is not None]
    if not v or not -1 <= (an - datetime.fromisoformat(v[0]["t"])).total_seconds() / 3600 <= 2:
        return
    fark = olcum - min(v, key=lambda r: abs((datetime.fromisoformat(r["t"]) - an).total_seconds()))["temp"]
    for r in v:
        r["temp"] = _r(r["temp"] + fark * math.exp(-k(r) / tau))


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
    start = "Şu anda" if f is rows[0] else f"{day(a).capitalize()} {a:%H:00}'dan itibaren".replace("'dan", " saatinden")
    end = f"{b:%H:00}" if day(a) == day(b) else f"{day(b)} {b:%H:00}"
    amount = f"{total:.1f}".replace(".", ",")
    return f"{start} {kind}, {end} saatine kadar (toplam {amount} mm)."
