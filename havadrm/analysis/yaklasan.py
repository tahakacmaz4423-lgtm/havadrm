"""Önümüzdeki 72 saat: kar hangi ilçeye, ne zaman, ne kadar; Karadeniz kar bandı kurulur mu?"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from ..sources.hourly import local
from ..sources.marine import NOT
from ..config import T850_COLD
from . import kendi
from .hourly import aralik
from .thermo import vector_mean_direction

KAR = ("k", "s")
BANT = 0.8                                                   # deniz etkisi gücü bu düzeyi geçince bant konuşulur
GUN = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")


def _an(t: datetime) -> str:
    x = local(t)
    return f"{GUN[x.weekday()]} {x:%H:00}"


def deniz_etkisi(m: dict[str, dict[datetime, dict]], sst: float, now: datetime, saat: int = 72, yedek: bool = False) -> dict:
    """Merkez noktası üzerinden saat saat deniz etkisi: güç, deniz − 1500 m farkı, yön; en güçlü an ve bandın süresi."""
    H = [now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=i) for i in range(saat)]
    G = []
    for t in H:
        R = [r[t] for r in m.values() if t in r and None not in (r[t].get("t850"), r[t].get("wd850"), r[t].get("ws850"))]
        if not R:
            continue
        t850, ws = np.mean([r["t850"] for r in R]), np.mean([r["ws850"] for r in R])
        wd = float(vector_mean_direction(np.array([r["wd850"] for r in R])))
        G.append((t, float(np.mean([kendi.deniz(sst, r["t850"], r["wd850"], r["ws850"]) for r in R])), sst - t850, wd, ws, t850))
    if not G:
        return {}
    ust = max(G, key=lambda g: g[1])
    if ust[1] < 0.05:
        ust = max(G, key=lambda g: g[2])                     # etki yok: en büyük sıcaklık farkının olduğu an
    bant = [g for g in G if g[1] >= BANT]
    kar = [g for g in bant if g[5] <= T850_COLD]              # bant bulutu fark 13°'yi geçince kurulur; kar olması için ayrıca −8° gerekir
    out = {"guc": round(ust[1], 2), "fark": round(ust[2], 1), "an": ust[0].isoformat(), "yon": round(ust[3]), "ruzgar": round(ust[4] * 3.6),
           "t850": round(ust[5], 1), "sst": round(sst, 1), "saat": len(bant)}
    if bant:
        out |= {"bas": bant[0][0].isoformat(), "son": bant[-1][0].isoformat()}
        yer = ("en çok Çatalca, Arnavutköy ve Avrupa yakasının batısı alır" if 45 <= ust[3] < 200 else "bant şehrin tamamına girer, kuzey ilçeler daha çok alır"
               if ust[3] < 45 or ust[3] >= 350 else "en çok Boğaz'ın doğusu, Beykoz, Çekmeköy ve Şile alır")
        Y = [np.mean([r[g[0]]["mm"] for r in m.values() if g[0] in r and r[g[0]].get("mm") is not None] or [np.nan]) for g in bant]
        kuru = np.isfinite(Y).any() and np.nansum(Y) < .5
        out["metin"] = (f"Karadeniz {'kar ' if kar else 'yağış '}bandı için koşullar {'uygun' if kar else 'var ama kar için ılık'}: {_an(bant[0][0])} ile {_an(bant[-1][0])} arasında {len(bant)} saat. Deniz {out['sst']:.0f}°, 1500 metre {out['t850']:.0f}°; "
                        f"fark {out['fark']:.0f}°. Bu rüzgarda {yer}."
                        + ("" if kar else " Kar için 1500 metrede genellikle −8° gerekir; bu bant yağmur ya da karla karışık getirir.")
                        + (" Modeller o saatlerde belirgin yağış göstermiyor; bant çıkarsa radarda belli olur." if kuru else ""))
    else:
        neden = []
        if ust[2] < 13:
            neden.append(f"deniz ile 1500 metre arasındaki fark en çok {ust[2]:.0f}°, en az 13° gerek")
        if kendi.fetch(np.array(ust[3])) < .3:
            neden.append("rüzgar Karadeniz'den esmiyor")
        if not neden:
            neden.append("rüzgar ve sıcaklık farkı sınırda kalıyor")
        out["metin"] = "Karadeniz kar bandı beklemiyorum: " + ", ".join(neden) + "."
    if yedek:
        out |= {"yedek": True, "metin": out["metin"] + f" Deniz sıcaklığı: {NOT}."}
    out["metin"] = out["metin"].replace("-", "−")
    return out


def kuvvet(kar: list[dict]) -> float | None:
    """Karın kuvvetlenme olasılığı: karlı günlerin en yükseği"""
    G: dict = {}
    for r in kar:
        if r.get("po") is not None:
            G.setdefault(local(datetime.fromisoformat(r["t"])).date(), []).append(r["po"])
    return round(max(kendi.kuvvetlenme(v) for v in G.values()), 2) if G else None


def build(ilceler: dict[str, dict], merkez: dict, sst: float, now: datetime, yedek: bool = False) -> dict:
    """ilceler: {anahtar: {"name", "rows"}} → {"var", "baslik", "ilce": [...], "deniz": {...}}"""
    L = []
    for k, x in ilceler.items():
        R = x["rows"][:72]
        kar = [r for r in R if r["sf"][:1] in KAR]
        if not kar:
            continue
        saf = [r for r in kar if r["sf"][:1] == "k"]
        L.append({"k": k, "name": x["name"], "bas": kar[0]["t"], "son": kar[-1]["t"], "saat": len(kar), "cm": round(sum(r["snow"] for r in kar), 1),
                  "p": max(r["pk"] for r in kar), "sf": max((r["sf"] for r in saf), default="s"),
                  "gec": next((r["t"] for r in saf), None) if saf and kar[0]["sf"] == "s" else None,
                  "kuv": kuvvet(kar), "yagmur": any(r["sf"][:1] == "y" and r["t"] < kar[0]["t"] for r in R)})
    for r in L:
        r["ar"] = aralik(r["cm"])
    L.sort(key=lambda r: -r["cm"])
    pk = max((r["pk"] for x in ilceler.values() for r in x["rows"][:72]), default=0.0)
    if L:
        a = min(L, key=lambda r: r["bas"])
        b = f"Kar {_an(datetime.fromisoformat(a['bas']))} civarı {a['name']} tarafından başlıyor"
        b += f"; yerde en çok {L[0]['name']} tutar, {L[0]['cm']:.0f} cm civarı." if L[0]["cm"] >= 1 else "; tutacak miktar görünmüyor."
    elif not any(x["rows"] for x in ilceler.values()):
        b = "Saatlik tahmin alınamadı; kar var ya da yok diyemiyorum."
    else:
        n = max(len(x["rows"][:72]) for x in ilceler.values())
        b = f"{n} saat içinde hiçbir ilçede kar beklemiyorum." + (f" En yüksek saatlik kar olasılığı %{round(100 * pk)}." if pk >= .05 else "")
    return {"var": bool(L), "baslik": b, "pk": round(pk, 2), "ilce": L, "deniz": deniz_etkisi(merkez, sst, now, yedek=yedek)}
