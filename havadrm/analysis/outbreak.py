"""Soğuk hava boşalmaları: Sibirya atağı ve kutup (Arktik) kaçakları, Türkiye'ye yönelme olasılığı.

Ensemble üyeleriyle, kaynak → kapı → hedef zinciri izlenir:
  Kaynak bölgeler (850 hPa soğuk hava rezervuarları): Batı Sibirya, Urallar, Barents/Kara Denizi, Batı Rusya.
  Kapılar:
    - Kuzeydoğu kapısı (Kırım / Azak, 46°K 34°D): Rusya–Ukrayna üzerinden Karadeniz'e inen KD/K akış.
      Sibirya yüksek basıncının batı uzantısıyla birlikteyse "Sibirya atağı".
    - Kuzey / Balkan kapısı (Romanya–Bulgaristan, 44.5°K 26°D): Skandinavya/Polonya üzerinden inen K/KB akış,
      Arktik kökenli "kutup kaçağı"nın Trakya'ya giriş yolu.
  Hedef: İstanbul (T850 ≤ −8°C) veya Ankara (T850 ≤ −12°C), kapı olayından 0–2 gün sonra.
Sibirya yüksek basıncı: merkez (50°K 95°D) ve batı uzantısı (50°K 50°D) deniz seviyesi basıncı.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, timedelta

import numpy as np

from ..config import T850_COLD, Point
from .thermo import in_sector, vector_mean_direction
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

NE_T850 = -10.0
NE_SECTOR = (330.0, 100.0)   # K → D
NW_T850 = -8.0
NW_SECTOR = (290.0, 40.0)    # KB → KD
IST_T850 = T850_COLD
ANK_T850 = -12.0
SH_WEST_STRONG = 1035.0
REACH_DAYS = 2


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
    """{nokta: {alan: dizi[gün, üye]}}"""
    res: dict[str, dict[str, np.ndarray]] = {}
    days_sets = []
    for p in PTS:
        rec = pts[p.key]
        t, d = rec["times"], rec["data"]
        tmin = _daily(t, d["temperature_850hPa"], lambda b: np.nanmin(b, axis=1))
        wdir = _daily(t, d["wind_direction_850hPa"], lambda b: vector_mean_direction(b, axis=1))
        mslp = _daily(t, d["pressure_msl"], lambda b: np.nanmean(b, axis=1))
        days_sets.append(set(tmin) & set(wdir) & set(mslp))
        res[p.key] = {"tmin": tmin, "wdir": wdir, "mslp": mslp}
    days = sorted(set.intersection(*days_sets))
    out = {k: {f: np.array([v[f][d] for d in days]) for f in ("tmin", "wdir", "mslp")} for k, v in res.items()}
    return days, out


def analyse(pts: dict) -> dict[date, dict]:
    days, m = member_days(pts)
    if not days:
        return {}
    ne = (m["kirim"]["tmin"] <= NE_T850) & in_sector(m["kirim"]["wdir"], NE_SECTOR)
    nw = (m["balkan"]["tmin"] <= NW_T850) & in_sector(m["balkan"]["wdir"], NW_SECTOR)
    gate = ne | nw
    tr_cold = (m["istanbul"]["tmin"] <= IST_T850) | (m["ankara"]["tmin"] <= ANK_T850)
    n_days = len(days)
    ist_cold = m["istanbul"]["tmin"] <= IST_T850
    ulas = lambda c: np.array([gate[i] & c[[j for j in range(i, n_days) if (days[j] - days[i]).days <= REACH_DAYS]].any(axis=0) for i in range(n_days)])
    reach, reach_ist = ulas(tr_cold), ulas(ist_cold)
    sh_w = m["sh_bati"]["mslp"]
    siberian = ne & (sh_w >= SH_WEST_STRONG)
    out = {}
    for i, d in enumerate(days):
        g = gate[i]
        src_t = {s: float(np.median(m[s]["tmin"][i])) for s in SOURCES}
        out[d] = {
            "p_ne": float(ne[i].mean()),
            "p_nw": float(nw[i].mean()),
            "p_gate": float(g.mean()),
            "p_siberian": float(siberian[i].mean()),
            "p_reach": float(reach[i].mean()),
            "p_reach_given_gate": float(reach[i].sum() / g.sum()) if g.sum() else None,
            "p_turkey_cold": float(tr_cold[i].mean()),
            "p_ist": float(ist_cold[i].mean()),                 # yalnız İstanbul; Ankara'nın soğuğu İstanbul'un kar göstergesine girmez
            "p_reach_ist": float(reach_ist[i].mean()),
            "kirim_t850": float(np.median(m["kirim"]["tmin"][i])),
            "balkan_t850": float(np.median(m["balkan"]["tmin"][i])),
            "sh_center": float(np.median(m["sh_merkez"]["mslp"][i])),
            "sh_west": float(np.median(sh_w[i])),
            "source_t850": src_t,
            "coldest_source": min(src_t, key=src_t.get),
            "members": int(g.shape[0]),
        }
    return out


def load(model: str, days: int) -> dict[date, dict]:
    pts = ensemble.load(model, points=PTS, forecast_days=days, variables=VARS, six_hourly=True)
    out = analyse(pts)
    from .tasinim import scan
    for d,r in scan(pts).items():
        if d in out:
            out[d]["passage"] = r
    return out


def combine(models: dict[str, dict[date, dict]]) -> dict[date, dict]:
    keys_avg = ("p_ne", "p_nw", "p_gate", "p_siberian", "p_reach", "p_reach_ist", "p_turkey_cold", "p_ist", "kirim_t850", "balkan_t850",
                "sh_center", "sh_west")
    out = {}
    for d in sorted({d for m in models.values() for d in m}):
        recs = {k: m[d] for k, m in models.items() if d in m}
        rec = {k: float(np.mean([r[k] for r in recs.values()])) for k in keys_avg}
        cg = [r["p_reach_given_gate"] for r in recs.values() if r["p_reach_given_gate"] is not None]
        rec["p_reach_given_gate"] = float(np.mean(cg)) if cg else None
        srcs = next(iter(recs.values()))["source_t850"].keys()
        rec["source_t850"] = {s: float(np.mean([r["source_t850"][s] for r in recs.values()])) for s in srcs}
        rec["coldest_source"] = min(rec["source_t850"], key=rec["source_t850"].get)
        rec["models"] = {k: r["p_gate"] for k, r in recs.items()}
        rec["passage"] = {k:r["passage"] for k,r in recs.items() if "passage" in r}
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
        kind = ("Sibirya atağı" if pr["p_siberian"] >= 0.5 * pr["p_ne"] and pr["p_ne"] >= pr["p_nw"]
                else "Kuzeydoğu (Rusya) girişi" if pr["p_ne"] >= pr["p_nw"] else "Kutup kaçağı (Balkan kapısı)")
        out.append({
            "start": e["start"].isoformat(), "end": e["end"].isoformat(), "peak": peak.isoformat(),
            "p_gate": pr["p_gate"], "p_reach": max(r["p_reach"] for r in recs),
            "p_reach_given_gate": pr["p_reach_given_gate"], "kind": kind,
            "source": SOURCE_NAMES[pr["coldest_source"]], "source_t850": pr["source_t850"][pr["coldest_source"]],
            "sh_west": pr["sh_west"],
        })
    return out
