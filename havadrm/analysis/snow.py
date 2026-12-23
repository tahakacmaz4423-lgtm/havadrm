"""Ensemble üyelerinden günlük kar olasılıkları ve fiziksel tanılar."""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime

import numpy as np

from ..config import (MAIN_POINT, SEA_EFFECT_DIR, SEA_EFFECT_DT, T2M_ACCUM, T850_COLD,
                      T850_SNOW, WETBULB_SNOW)
from .climatology import SNOW_EVENT_CM
from .thermo import in_sector, vector_mean_direction, wet_bulb

HEAVY_SNOW_CM = 5.0


def _day_slices(times: list[datetime]) -> "OrderedDict[date, slice]":
    out: OrderedDict[date, list[int]] = OrderedDict()
    for i, t in enumerate(times):
        out.setdefault(t.date(), []).append(i)
    return OrderedDict((d, slice(ix[0], ix[-1] + 1)) for d, ix in out.items() if len(ix) >= 20)

MM_CM = 0.7                      # 1 mm su = 0,7 cm kar: modellerin kendi karı ve sınandığı ERA5 de bu oranı kullanır


def member_snow(data: dict[str, np.ndarray]) -> np.ndarray:
    """[üye, an] kar, cm: modelin kendi karı ile fiziksel faz tanısının ortalaması; 850 hPa yoksa yalnız model karı."""
    pr, t850 = np.nan_to_num(data["precipitation"]), data["temperature_850hPa"]
    sf = np.nan_to_num(data.get("snowfall", np.zeros_like(pr)))
    cold_phase = (t850 <= T850_SNOW) & (wet_bulb(data["temperature_2m"], data["dew_point_2m"]) <= WETBULB_SNOW)
    return np.where(np.isfinite(t850), 0.5 * (sf + np.where(cold_phase, MM_CM * pr, 0.0)), sf)


def member_day_stats(times: list[datetime], data: dict[str, np.ndarray], sst) -> dict[date, dict]:
    """Bir nokta için {gün: {değişken: dizi[üye]}}. sst: sabit değer ya da gün → °C fonksiyonu."""
    if callable(sst):
        sst = np.array([sst(t.date()) for t in times])
    t2 = data["temperature_2m"]
    td = data["dew_point_2m"]
    pr_raw = data["precipitation"]
    pr = np.nan_to_num(pr_raw)
    t850 = data["temperature_850hPa"]
    wd850 = data.get("wind_direction_850hPa")
    ws850 = data.get("wind_speed_850hPa")
    if wd850 is not None and np.isnan(wd850).all():      # GEM üyelerinde 850 hPa rüzgarı yok: "deniz etkisi yok" sayılmasın
        wd850 = ws850 = None
    tw = wet_bulb(t2, td)

    snow = member_snow(data)
    accum = np.where(t2 <= T2M_ACCUM, snow, 0.0)
    sea = None
    if wd850 is not None:
        sea = ((sst - t850) >= SEA_EFFECT_DT) & (t850 <= T850_COLD) & in_sector(np.nan_to_num(wd850), SEA_EFFECT_DIR)
        if ws850 is not None:
            sea &= ws850 >= 5.0

    out = {}
    for d, sl in _day_slices(times).items():
        if np.isnan(pr_raw[:, sl]).mean() > 0.2 or np.isnan(t2[:, sl]).mean() > 0.2:
            continue  # model ufkunun sonundaki eksik gün
        rec = {
            "snow_cm": snow[:, sl].sum(axis=1),
            "accum_cm": accum[:, sl].sum(axis=1),
            "precip_mm": pr[:, sl].sum(axis=1),
            "t850_min": np.nanmin(t850[:, sl], axis=1),
            "t850_mean": np.nanmean(t850[:, sl], axis=1),
            "t2_min": np.nanmin(t2[:, sl], axis=1),
            "t2_max": np.nanmax(t2[:, sl], axis=1),
            "tw_min": np.nanmin(tw[:, sl], axis=1),
        }
        if wd850 is not None:
            rec["wdir850"] = vector_mean_direction(wd850[:, sl], axis=1)
        if sea is not None:
            rec["sea_hours"] = sea[:, sl].sum(axis=1)
        out[d] = rec
    return out


def model_daily(points_data: dict[str, dict], sst) -> dict[date, dict]:
    """Bir modelin tüm noktaları → günlük olasılıklar."""
    per_point = {k: member_day_stats(v["times"], v["data"], sst) for k, v in points_data.items()}
    main = per_point[MAIN_POINT.key]
    out = {}
    for d in main:
        if not all(d in pp for pp in per_point.values()):
            continue
        n = len(main[d]["snow_cm"])
        snow_any = np.max([pp[d]["snow_cm"] for pp in per_point.values()], axis=0)
        accum_any = np.max([pp[d]["accum_cm"] for pp in per_point.values()], axis=0)
        m = main[d]
        rec = {
            "members": n,
            "p_snow": float(np.mean(snow_any >= SNOW_EVENT_CM)),
            "p_heavy": float(np.mean(snow_any >= HEAVY_SNOW_CM)),
            "p_accum": float(np.mean(accum_any >= SNOW_EVENT_CM)),
            "p_snow_point": {k: float(np.mean(pp[d]["snow_cm"] >= SNOW_EVENT_CM)) for k, pp in per_point.items()},
            "snow_mean_point": {k: float(np.mean(pp[d]["snow_cm"])) for k, pp in per_point.items()},
            "snow_p90_any": float(np.percentile(snow_any, 90)),
            "p_cold": float(np.mean(m["t850_min"] <= T850_COLD)),
            "p_precip": float(np.mean(m["precip_mm"] >= 1.0)),
            "t850_q": [float(x) for x in np.nanpercentile(m["t850_mean"], [10, 25, 50, 75, 90])],
            "t850_min_mean": float(np.nanmean(m["t850_min"])),
            "t2_min_mean": float(np.nanmean(m["t2_min"])),
            "t2_max_mean": float(np.nanmean(m["t2_max"])),
            "tw_min_mean": float(np.nanmean(m["tw_min"])),
            "precip_mean": float(np.mean(m["precip_mm"])),
        }
        if "wdir850" in m:
            rec["wdir850"] = float(vector_mean_direction(m["wdir850"]))
            rec["p_ne_flow"] = float(np.mean(in_sector(m["wdir850"], SEA_EFFECT_DIR)))
        if "sea_hours" in m:
            sea_any = np.max([pp[d].get("sea_hours", np.zeros(n)) for pp in per_point.values()], axis=0)
            rec["p_sea_effect"] = float(np.mean(sea_any >= 6))
        out[d] = rec
    return out


_AVG_KEYS = ("p_snow", "p_heavy", "p_accum", "p_cold", "p_precip", "t850_min_mean", "t2_min_mean",
             "t2_max_mean", "tw_min_mean", "precip_mean", "snow_p90_any", "p_ne_flow", "p_sea_effect")


def combine_models(models: dict[str, dict[date, dict]], half: str | None = None) -> dict[date, dict]:
    """Modelleri eşit ağırlıkla ya da (half) biri yarıyı, ötekiler kalan yarıyı paylaşarak birleştirir; model ayrışmasını (spread) da kaydeder."""
    def avg(pairs):
        return float(np.average([v for _, v in pairs], weights=[max(len(pairs) - 1, 1) if n == half else 1 for n, _ in pairs]))
    days = sorted({d for m in models.values() for d in m})
    out = {}
    for d in days:
        avail = {name: m[d] for name, m in models.items() if d in m}
        rec: dict = {"models": {name: {"p_snow": r["p_snow"], "members": r["members"], "t850_q": r["t850_q"]}
                                for name, r in avail.items()}}
        for k in _AVG_KEYS:
            vals = [(n, r[k]) for n, r in avail.items() if k in r]
            if vals:
                rec[k] = avg(vals)
        dirs = [r["wdir850"] for r in avail.values() if "wdir850" in r]
        if dirs:
            rec["wdir850"] = float(vector_mean_direction(np.array(dirs)))
        keys = next(iter(avail.values()))["p_snow_point"].keys()
        rec["p_snow_point"] = {k: avg([(n, r["p_snow_point"][k]) for n, r in avail.items()]) for k in keys}
        rec["snow_mean_point"] = {k: avg([(n, r["snow_mean_point"][k]) for n, r in avail.items()]) for k in keys}
        ps = [r["p_snow"] for r in avail.values()]
        rec["model_spread"] = float(max(ps) - min(ps)) if len(ps) > 1 else None
        rec["members"] = int(sum(r["members"] for r in avail.values()))
        out[d] = rec
    return out
