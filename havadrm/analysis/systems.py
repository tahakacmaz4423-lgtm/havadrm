"""Türkiye'ye sistem gelişi: bölgesel basınç deseninden İstanbul kar olasılığı (günlük ve haftalık).

Model yağışına değil, uzun vadede daha iyi tahmin edilen büyük ölçekli desene bakar:
  oluk     Türkiye–Balkan üzerinde 500 hPa oluğu (yağışlı sistem)          sırt     Britanya–Norveç sırtı
  ncp      Kuzey Denizi–Hazar farkı (artı: Türkiye'ye kuzeyli akış)        balkan   Balkanlarda 850 hPa soğuğu
  rusya    Batı Rusya'da soğuk hava deposu                                poyraz   Ukrayna–Türkiye basınç farkı
Katsayılar araclar/desen_egitim.py ile 1991–2020'den öğrenildi, uygulanan normal son 30 kıştır (data/desen.json); her kış dışarıda bırakılarak
sınandığında, desen doğru bilindiğinde normale göre beceri günlükte +0.35, haftalıkta +0.31'dir.
"""
from __future__ import annotations

import json
import math
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..config import Point, today_local
from ..sources import ensemble, seasonal

FIELD_VAR = {"z": "geopotential_height_500hPa", "t": "temperature_850hPa", "p": "pressure_msl"}
# EC46 haftalık ortalamasının gerçekleşenle tipik ilişkisi (1., 2., ... hafta); kalan belirsizlik olasılığa katılır.
# GEFSv12'nin 2000–2019 kışlarındaki 257 eski tahmininde beş göstergenin ortalaması (araclar/vade_olcum.py, 100 üyeye
# uyarlanmış). WEEK_SLOPE: tahmin edilen sapmanın ne kadarının gerçekleştiği. EC46'nın kendi geçmişi sınanmadı.
WEEK_CORR = (0.90, 0.62, 0.28, 0.20, 0.10, 0.10, 0.10)
WEEK_SLOPE = (1.0, 0.90, 0.75, 0.45, 0.45, 0.45, 0.45)
# GEFS'in vadeyle büyüyen sistematik kayması (gösterge sapması, sd; aynı ölçümden). Çıkarılmazsa uzak haftalar hep
# olduğundan soğuk görünür. ECMWF için ölçülmedi, 0 alınır.
DRIFT_LEAD = (2, 6, 11, 18, 25, 32)
DRIFT = {"gfs05": {"balkan": (.03, .10, .18, .25, .25, .24), "rusya": (0, .07, .14, .23, .24, .15),
                   "oluk": (.10, .07, .11, .11, .05, .03), "ncp": (0, .03, .08, .07, .10, .06)}}
WEEK_VAR = {"p": "pressure_msl_anomaly", "s": "temperature_2m_anomaly"}


@lru_cache
def coefficients() -> dict:
    return json.loads((Path(__file__).resolve().parents[1] / "data" / "desen.json").read_text())


def _doy(d: date) -> int:
    return min(d.timetuple().tm_yday, 365) - 1


def _key(la: float, lo: float) -> str:
    return f"d{int(la)}_{int(lo)}"


def _points(specs) -> list[Point]:
    xs = {(la, lo) for s in specs for _, pts in s["terms"] for la, lo in pts}
    return [Point(_key(la, lo), f"{la}K {lo}D", float(la), float(lo)) for la, lo in sorted(xs)]


def grid() -> list[Point]:
    c = coefficients()
    return _points([*c["daily"]["index"].values(), c["isk"]])


def week_grid() -> list[Point]:
    return _points(coefficients()["weekly"]["index"].values())


def _sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def _logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def _smooth(a: np.ndarray, n: int, kosu: list | None = None) -> np.ndarray:
    """Zaman ekseninde ortalanmış n günlük ortalama; uçlarda eldeki günler kullanılır. a: [gün, üye].

    kosu: her günün koşusu. Başka koşunun günü o üyenin komşu günü değildir, ortalamaya girmez; koşusu bilinmeyen gün yalnız kendisiyle kalır."""
    h = n // 2
    kom = lambda i: [j for j in range(max(0, i - h), min(len(a), i + h + 1)) if kosu is None or j == i or kosu[j] is not None and kosu[j] == kosu[i]]
    return np.stack([np.nanmean(a[kom(i)], axis=0) for i in range(len(a))])


def _daily_mean(rec: dict, var: str) -> dict[date, np.ndarray]:
    idx: dict[date, list[int]] = {}
    for i, t in enumerate(rec["times"]):
        idx.setdefault(t.date(), []).append(i)
    out = {}
    for d, ks in idx.items():
        b = rec["data"][var][:, ks]
        if len(ks) >= 3 and np.isfinite(b).mean() > 0.8:
            out[d] = np.nanmean(b, axis=1)
    return out


def _index(means: dict, days: list[date], spec: dict) -> np.ndarray:
    raw = sum(s * np.mean([[means[(_key(la, lo), spec["field"])][d] for d in days] for la, lo in pts], axis=0)
              for s, pts in spec["terms"])
    return raw - np.array([spec["clim"][_doy(d)] for d in days])[:, None]


def analyse(pts: dict, model: str | None = None, today: date | None = None) -> dict[date, dict]:
    """Bir modelin ızgara noktaları → {gün: {p_pattern, p_trough, p_cold, p_ridge, p_isk}}."""
    c = coefficients()
    daily = c["daily"]
    need = {(_key(la, lo), s["field"]) for s in [*daily["index"].values(), c["isk"]] for _, ps in s["terms"] for la, lo in ps}
    means = {(k, f): _daily_mean(pts[k], FIELD_VAR[f]) for k, f in need}
    days = sorted(set.intersection(*(set(v) for v in means.values())))
    if not days:
        return {}
    gk = ensemble.gun_kosulari(pts[next(iter(need))[0]])
    kosu = [gk[d] for d in days]
    logit = daily["intercept"]
    z = {}
    for k, spec in daily["index"].items():
        z[k] = _smooth(_index(means, days, spec), daily["smooth"], kosu) / spec["sd"]
        if k in DRIFT.get(model, {}):
            z[k] = z[k] - np.interp([(d - (today or days[0])).days for d in days], DRIFT_LEAD, DRIFT[model][k])[:, None]
        logit = logit + spec["coef"] * z[k]
    isk = _smooth(_index(means, days, c["isk"]), 7, kosu) / c["isk"]["sd"]
    off = np.array([_logit(daily["base"][_doy(d)]) for d in days])[:, None]
    p = np.nanmean(_sigmoid(logit + off), axis=1)
    return {d: {"p_pattern": float(p[i]), "p_trough": float((z["oluk"][i] >= 1).mean()),
                "p_cold": float((z["balkan"][i] >= 1).mean()), "p_ridge": float((z["sirt"][i] >= 1).mean()),
                "p_isk": float((isk[i] >= 1.3).mean())} for i, d in enumerate(days)}


def uye_sapmalari(pts: dict) -> dict[date, dict]:
    """{gün: {no, kosu, d: {gösterge: [üye] günün dört saatinin ortalaması − normal, ham birimle}}}. Günler arası yumuşatma yok: öncü gün sonraki günü görmez.

    Bir saati eksik üye NaN kalır. Üye numarası yoksa, noktalar arasında tutmuyorsa ya da gün tek koşudan değilse gün yazılmaz. Yalnız 35 günlük deneysel analiz okur."""
    c = coefficients()
    spec = c["daily"]["index"] | {"blok": c["isk"]}
    ilk = next(iter(pts.values()))
    no = ilk.get("member_ids")
    if no is None or any(r.get("member_ids") != no or r["times"] != ilk["times"] for r in pts.values()):
        return {}
    gun: dict[date, list[int]] = {}
    for i, t in enumerate(ilk["times"]):
        gun.setdefault(t.date(), []).append(i)
    kosu, out = ensemble.gun_kosulari(ilk), {}
    for d, ix in gun.items():
        if len(ix) == 4 and kosu.get(d) and kosu[d] != ensemble.TEK:
            ort = lambda la, lo, f: pts[_key(la, lo)]["data"][FIELD_VAR[f]][:, ix].mean(1)
            out[d] = {"no": no, "kosu": kosu[d], "d": {k: sum(s * np.mean([ort(la, lo, x["field"]) for la, lo in ps], axis=0) for s, ps in x["terms"]) - x["clim"][_doy(d)] for k, x in spec.items()}}
    return out


def load(model: str, days: int, uye: dict | None = None) -> dict[date, dict]:
    """uye verilirse üye değerleri (`uye_sapmalari`) aynı okumadan içine konur; dönen sonuç değişmez."""
    pts = ensemble.load(model, points=grid(), forecast_days=days, variables=list(FIELD_VAR.values()), six_hourly=True)
    if uye is not None:
        uye[model] = uye_sapmalari(pts)
    return analyse(pts, model, today_local())


def combine(models: dict[str, dict[date, dict]]) -> dict[date, dict]:
    out = {}
    for d in sorted({d for m in models.values() for d in m}):
        recs = {k: m[d] for k, m in models.items() if d in m}
        out[d] = {k: float(np.mean([r[k] for r in recs.values()])) for k in next(iter(recs.values()))}
        out[d]["models"] = {k: r["p_pattern"] for k, r in recs.items()}
    return out


def weekly(ec: dict, today: date | None = None) -> list[dict]:
    """EC46 haftalık sapmaları → haftada en az bir kar günü olasılığı ve o haftanın normali."""
    w = coefficients()["weekly"]
    ist = ec["data"]["merkez"]
    gx, gw = np.polynomial.hermite_e.hermegauss(21)
    gw = gw / gw.sum()
    out = []
    for i, start in enumerate(ec["weeks"]):
        lead = max(0, round((start - (today or ec["weeks"][0])).days / 7))      # kaçıncı hafta
        x, ok = w["intercept"], True
        z = {}
        for k, spec in w["index"].items():
            v = [(s, [ec["data"][_key(la, lo)][WEEK_VAR[spec["field"]]][i] for la, lo in pts]) for s, pts in spec["terms"]]
            if any(q is None for _, vs in v for q in vs):
                ok = False
                break
            z[k] = sum(s * sum(vs) / len(vs) for s, vs in v) / spec["sd"]
            x += spec["coef"] * z[k] * WEEK_SLOPE[min(lead, len(WEEK_SLOPE) - 1)]
        if not ok:
            continue
        # Topluluk ortalaması belirsizliği gizler: iklimsel dağılımın açıklanmayan kısmı üzerinden ortalama al
        resid = w["spread"] * math.sqrt(1 - WEEK_CORR[min(lead, len(WEEK_CORR) - 1)] ** 2)
        base = w["base"][_doy(start + timedelta(days=3))]
        get = lambda k: ist.get(k, [None] * (i + 1))[i]
        out.append({"start": start.isoformat(), "end": (start + timedelta(days=6)).isoformat(),
                    "p": float(np.sum(gw * _sigmoid(x + _logit(base) + resid * gx))), "base": base,
                    "z": {k: round(float(v), 2) for k, v in z.items()}, "t_anom": get("temperature_2m_anomaly"), "precip_anom": get("precipitation_anomaly"),
                    "snow_mean": get("snowfall_mean"), "snow_anom": get("snowfall_anomaly")})
    return out


def load_weeks() -> list[dict]:
    return [w for w in weekly(seasonal.load(week_grid()), today_local()) if w["end"] >= today_local().isoformat()]


def week_base(start: date) -> float:
    """Pazartesi başlayan haftada en az bir kar günü görülmesinin normali."""
    return coefficients()["weekly"]["base"][_doy(start + timedelta(days=3))]


def odds_mul(p: float, factor: float) -> float:
    o = p / max(1e-6, 1 - p) * factor
    return o / (1 + o)


def week_factor(weeks: list[dict], d: date) -> float:
    """Haftalık EC46 sinyalinin günlük normale çarpanı: olasılık oranının karekökü, 0.5–2 arasında."""
    for w in weeks:
        if w["start"] <= d.isoformat() <= w["end"]:
            r = math.exp(_logit(w["p"]) - _logit(w["base"]))
            return min(2.0, max(0.5, math.sqrt(r)))
    return 1.0
