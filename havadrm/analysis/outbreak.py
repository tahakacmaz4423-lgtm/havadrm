"""Soğuk hava boşalmaları: Sibirya atağı ve kutup (Arktik) kaçakları, Türkiye'ye yönelme olasılığı.

Ensemble üyeleriyle, kaynak → kapı → hedef zinciri izlenir:
  Kaynak bölgeler (850 hPa soğuk hava rezervuarları): Batı Sibirya, Urallar, Barents/Kara Denizi, Batı Rusya.
  Kapılar:
    - Kuzeydoğu kapısı (Kırım / Azak, 46°K 34°D): Rusya–Ukrayna üzerinden Karadeniz'e inen KD/K akış.
      Sibirya yüksek basıncının batı uzantısıyla birlikteyse "Sibirya atağı".
    - Kuzey / Balkan kapısı (Romanya–Bulgaristan, 44.5°K 26°D): Skandinavya/Polonya üzerinden inen K/KB akış,
      Arktik kökenli "kutup kaçağı"nın Trakya'ya giriş yolu.
  Hedef: İstanbul (T850 ≤ −8°C) veya Ankara (T850 ≤ −12°C), kapı geçişinden 6–48 saat sonra.
Geçiş ve ulaşma `tasinim.py` içinde, aynı üye, nokta ve saatte hesaplanır; burada yalnız günlük kayda yazılır.
Koşunun değiştiği yerin hemen önündeki günlerde geçiş ile sonraki 48 saat iki koşuya bölünür: o günün kaydı, ikisini de kapsayan tek koşudan
okunur (`ensemble.kollar`). Böyle bir koşu yoksa geçiş payı durur, ulaşma None kalır ve nedeni yazılır.
Sibirya yüksek basıncı: merkez (50°K 95°D) ve batı uzantısı (50°K 50°D) deniz seviyesi basıncı.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, timedelta

import numpy as np

from ..config import Point
from . import tasinim
from ..sources import ensemble

PTS = [
    Point("sibirya", "Batı Sibirya", 60.0, 75.0),
    Point("ural", "Urallar", 58.0, 58.0),
    Point("barents", "Barents / Kara Denizi kıyısı", 68.0, 45.0),
    Point("batirusya", "Batı Rusya (Moskova)", 55.0, 38.0),
    Point("kirim", "Kırım / Azak (KD kapısı)", 46.0, 34.0),
    Point("balkan", "Romanya–Bulgaristan (Balkan kapısı)", 44.5, 26.0),
    Point("sh_merkez", "Sibirya yüksek basıncı merkezi", 50.0, 95.0),
    Point("sh_bati", "Sibirya yüksek basıncı batı uzantısı", 50.0, 50.0),
    Point("istanbul", "İstanbul", 41.01, 28.98),
    Point("ankara", "Ankara", 39.93, 32.86),
]
SOURCES = ("sibirya", "ural", "barents", "batirusya")
VARS = ["temperature_850hPa", "wind_direction_850hPa", "wind_speed_850hPa", "pressure_msl"]

# günlük kaydın alanı ← tasinim.scan alanı
GECIS = {"p_ne": "ne", "p_nw": "nw", "p_gate": "gate", "p_siberian": "siberian", "p_reach": "tr", "p_reach_ist": "both",
         "p_reach_ist_ne": "ne_ist", "p_reach_ist_nw": "nw_ist", "p_turkey_cold": "tr_cold", "p_ist": "ist"}


def _daily(times, arr, how):
    idx: OrderedDict[date, list[int]] = OrderedDict()
    for k, t in enumerate(times):
        idx.setdefault(t.date(), []).append(k)
    out = OrderedDict()
    for d, ks in idx.items():
        block = arr[:, ks]
        if len(ks) >= 3 and np.isfinite(block).mean() > 0.8:
            out[d] = how(block)
    return out


def member_days(pts: dict) -> tuple[list[date], dict[str, dict[str, np.ndarray]]]:
    """{nokta: {alan: dizi[gün, üye]}}: günün en düşük 850 hPa sıcaklığı ve ortalama basıncı. Kapı geçişi bunlardan hesaplanmaz."""
    res: dict[str, dict[str, np.ndarray]] = {}
    days_sets = []
    for p in PTS:
        rec = pts[p.key]
        t, d = rec["times"], rec["data"]
        tmin = _daily(t, d["temperature_850hPa"], lambda b: np.where(np.isfinite(b).all(1), b.min(1), np.nan))
        mslp = _daily(t, d["pressure_msl"], lambda b: b.mean(1))
        days_sets.append(set(tmin) & set(mslp))
        res[p.key] = {"tmin": tmin, "mslp": mslp}
    days = sorted(set.intersection(*days_sets))
    out = {k: {f: np.array([v[f][d] for d in days]) for f in ("tmin", "mslp")} for k, v in res.items()}
    return days, out


def analyse(pts: dict, uye: bool = False) -> dict[date, dict]:
    days, m = member_days(pts)
    gecis = tasinim.scan(pts)
    bag = tasinim.baglanti(pts) if uye else {}
    kosu = ensemble.gun_kosulari(pts["istanbul"])
    out = {}
    for i, d in enumerate(days):
        if d not in gecis:                                       # yeterli üyede ölçülemeyen gün "geçiş yok" sayılmaz
            continue
        g = gecis[d]
        orta = lambda k, f: float(np.nanmedian(m[k][f][i]))
        src_t = {s: orta(s, "tmin") for s in SOURCES}
        out[d] = {k: g[v] for k, v in GECIS.items()} | {
            "p_reach_given_gate": min(1.0, g["tr"] / g["gate"]) if g["gate"] and g["tr"] is not None else None,
            "kirim_t850": orta("kirim", "tmin"),
            "balkan_t850": orta("balkan", "tmin"),
            "sh_center": orta("sh_merkez", "mslp"),
            "sh_west": orta("sh_bati", "mslp"),
            "source_t850": src_t,
            "coldest_source": min(src_t, key=src_t.get),
            "members": g["n"], "kapsam": [g["n"], g["n_ulas"], g["uye"]], "kosu": kosu.get(d), "ulasma_neden": g["neden"],
        } | ({"_uye": bag[d], "_no": pts["istanbul"].get("member_ids")} if d in bag else {})
    return out


def load(model: str, days: int, uye: bool = False) -> dict[date, dict]:
    """uye: hangi üyenin geçişi İstanbul'da hangi gün soğumaya bağlanıyor, o da eklenir (`_uye`); günlük paylar değişmez."""
    return tek_kosu(analyse(ensemble.load(model, points=PTS, forecast_days=days, variables=VARS, six_hourly=True), uye), kollar(model, days, uye))


def kollar(model: str, days: int, uye: bool = False) -> list[dict[date, dict]]:
    """Koşu değişen yerin iki yanı, her biri tek koşudan; `analyse` biçiminde."""
    return [analyse(x, uye) for x in ensemble.kollar(model, points=PTS, forecast_days=days, variables=VARS, six_hourly=True)]


def tek_kosu(ana: dict[date, dict], ek: list[dict[date, dict]]) -> dict[date, dict]:
    """Ulaşması koşu değişimi yüzünden ölçülemeyen gün, geçişi de ulaşmayı da tek koşudan veren kayıtla değişir. Kayıt bütün hâlinde alınır: geçiş ve ulaşma payları aynı üyelerindir."""
    return {d: next((x[d] for x in ek if r["p_reach_ist"] is None and r["ulasma_neden"].startswith("geçiş ile") and d in x and x[d]["p_reach_ist"] is not None), r) for d, r in ana.items()}


def combine(models: dict[str, dict[date, dict]]) -> dict[date, dict]:
    """Modellerin eşit ağırlıklı ortalaması. Bir pay o günün bütün modellerinde ölçülemediyse None kalır: yoksa ulaşma ile geçiş
    farklı modellerden gelir ve karşılaştırılamaz."""
    keys_avg = (*GECIS, "p_reach_given_gate", "kirim_t850", "balkan_t850", "sh_center", "sh_west")
    out = {}
    for d in sorted({d for m in models.values() for d in m}):
        recs = {k: m[d] for k, m in models.items() if d in m}
        v = {k: [r[k] for r in recs.values() if r[k] is not None] for k in keys_avg}
        rec = {k: float(np.mean(x)) if len(x) == len(recs) or (x and k == "p_reach_given_gate") else None for k, x in v.items()}
        srcs = next(iter(recs.values()))["source_t850"].keys()
        rec["source_t850"] = {s: float(np.mean([r["source_t850"][s] for r in recs.values()])) for s in srcs}
        rec["coldest_source"] = min(rec["source_t850"], key=rec["source_t850"].get)
        rec["models"] = {k: r["p_gate"] for k, r in recs.items()}
        rec["kapsam"] = {k: r["kapsam"] for k, r in recs.items()}
        rec["ulasma_neden"] = {k: r["ulasma_neden"] for k, r in recs.items() if r.get("ulasma_neden")}
        out[d] = rec
    return out


SOURCE_NAMES = {p.key: p.name for p in PTS}


def events(comb: dict[date, dict], threshold: float = 0.25) -> list[dict]:
    """Ardışık günlerde kapı olasılığı eşiği aşan dönemleri olay olarak gruplar."""
    evs: list[dict] = []
    cur = None
    for d in sorted(comb):
        r = comb[d]
        if r["p_gate"] >= threshold:
            if cur and (d - cur["end"]) <= timedelta(days=1):
                cur["end"] = d
                cur["days"].append(d)
            else:
                cur = {"start": d, "end": d, "days": [d]}
                evs.append(cur)
    out = []
    for e in evs:
        recs = [comb[d] for d in e["days"]]
        peak = max(e["days"], key=lambda d: comb[d]["p_gate"])
        pr = comb[peak]
        kind = ("Sibirya atağı" if (pr["p_siberian"] or 0) >= 0.5 * pr["p_ne"] and pr["p_ne"] >= pr["p_nw"]
                else "Kuzeydoğu (Rusya) girişi" if pr["p_ne"] >= pr["p_nw"] else "Kutup kaçağı (Balkan kapısı)")
        out.append({
            "start": e["start"].isoformat(), "end": e["end"].isoformat(), "peak": peak.isoformat(),
            "p_gate": pr["p_gate"], "p_reach": max((r["p_reach"] for r in recs if r["p_reach"] is not None), default=None),
            "p_reach_ist": max((r["p_reach_ist"] for r in recs if r["p_reach_ist"] is not None), default=None),
            "p_reach_given_gate": pr["p_reach_given_gate"], "kind": kind,
            "source": SOURCE_NAMES[pr["coldest_source"]], "source_t850": pr["source_t850"][pr["coldest_source"]],
            "sh_west": pr["sh_west"],
        })
    return out
