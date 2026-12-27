"""Ensemble üyelerinden günlük kar olasılıkları ve fiziksel tanılar."""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime, timedelta

import numpy as np

from ..config import (MAIN_POINT, SEA_EFFECT_DIR, SEA_EFFECT_DT, T2M_ACCUM, T850_COLD,
                      T850_SNOW, WETBULB_SNOW)
from ..sources.ensemble import gun_kosulari
from .climatology import SNOW_EVENT_CM
from .thermo import in_sector, vector_mean_direction, wet_bulb

HEAVY_SNOW_CM = 5.0
KAPSAM = .8                      # bir günün ya da dönemin payı için sonucu bilinen üyelerin en az oranı
TAM_GUN = 24                     # saat: birikim ya da anlık saatleri bundan az olan gün tam gün değildir; o günde göstermeyen üye için söz söylenmez


def _day_slices(times: list[datetime], birikim: bool = False) -> "OrderedDict[date, slice]":
    """{gün: dizideki yeri}. birikim: yağış ve kar, damgadan ÖNCEKİ saatin toplamıdır; gece yarısı damgası biten güne yazılır."""
    if any(b - a != timedelta(hours=1) for a, b in zip(times, times[1:])):
        raise ValueError("Saatlik seri düzensiz veya tekrarlı")
    out: OrderedDict[date, list[int]] = OrderedDict()
    for i, t in enumerate(times):
        out.setdefault((t - timedelta(hours=1) if birikim else t).date(), []).append(i)
    return OrderedDict((d, slice(ix[0], ix[-1] + 1)) for d, ix in out.items() if len(ix) >= 20)

MM_CM = 0.7                      # 1 mm su = 0,7 cm kar: modellerin kendi karı ve sınandığı ERA5 de bu oranı kullanır


def biten_gun(rec: dict) -> dict[str, np.ndarray]:
    """Birikime eşlik edecek anlık değerler: koşunun değiştiği gece yarısında o an, biten günün koşusundan okunur (`arsiv.load` dikişi)."""
    D = rec["data"]
    if not rec.get("dikis"):
        return D
    D = {k: v.copy() for k, v in D.items()}
    for i, e in rec["dikis"].items():
        for k, v in e["biten"].items():
            D[k][:, i] = v
    return D


def member_snow(data: dict[str, np.ndarray]) -> np.ndarray:
    """[üye, an] kar, cm: modelin kendi karı ile fiziksel faz tanısının ortalaması. Biri bilinmiyorsa yalnız öteki; bilinmeyen sıfır sayılmaz."""
    pr, t850 = data["precipitation"], data["temperature_850hPa"]
    sf, tw = data.get("snowfall", np.full_like(pr, np.nan)), wet_bulb(data["temperature_2m"], data["dew_point_2m"])
    faz = np.where((t850 <= T850_SNOW) & (tw <= WETBULB_SNOW), MM_CM * pr, 0.0)
    faz = np.where(np.isfinite(t850) & np.isfinite(tw) & np.isfinite(pr), faz, np.nan)
    return np.nan_to_num(np.where(np.isfinite(sf) & np.isfinite(faz), 0.5 * (sf + faz), np.where(np.isfinite(faz), faz, sf)))


def member_day_stats(times: list[datetime], data: dict[str, np.ndarray], sst, birikim: dict | None = None) -> dict[date, dict]:
    """Bir nokta için {gün: {değişken: dizi[üye]}}. sst: sabit değer ya da gün → °C fonksiyonu.

    birikim: birikimin fazını belirleyen anlık değerler (`biten_gun`); verilmezse data."""
    b = birikim or data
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

    snow = member_snow(b)
    accum = np.where(b["temperature_2m"] <= T2M_ACCUM, snow, 0.0)
    sea = None
    if wd850 is not None:
        sea = ((sst - t850) >= SEA_EFFECT_DT) & (t850 <= T850_COLD) & np.isfinite(wd850) & in_sector(np.nan_to_num(wd850), SEA_EFFECT_DIR)
        if ws850 is not None:
            sea &= ws850 >= 5.0
    t850b, twb = b["temperature_850hPa"], tw if b is data else wet_bulb(b["temperature_2m"], b["dew_point_2m"])
    soguk = np.where(t850b <= T850_COLD, pr, 0.0)
    # Aynı üye, nokta ve yağış saati. Birimler mm su eşdeğeri.
    faz = (t850b <= T850_SNOW) & (twb <= WETBULB_SNOW)
    sinir = (t850b <= T850_SNOW) & (twb <= 2.0) & ~faz
    uygun = np.isfinite(pr_raw) & (pr_raw >= 0) & np.isfinite(t850b) & np.isfinite(twb)
    miktar = np.where(uygun, pr, 0.0)

    out = {}
    yagis = _day_slices(times, True)
    for d, sl in _day_slices(times).items():
        y = yagis.get(d)
        if y is None or not uygun[:, y].any() or np.isnan(pr_raw[:, y]).mean() > .2 or np.isnan(t2[:, sl]).mean() > .2:
            continue  # model ufkunun sonundaki eksik gün
        rec = {
            "gecerli": uygun[:, y].all(1) & np.isfinite(t2[:, sl]).all(1) & np.isfinite(t850[:, sl]).all(1),
            "saat": np.full(t2.shape[0], min(y.stop-y.start, sl.stop-sl.start)),
            "faz_mm": np.where(faz[:, y], miktar[:, y], 0).sum(1),
            "sinir_mm": np.where(sinir[:, y], miktar[:, y], 0).sum(1),
            "ilik_mm": np.where(~(faz[:, y] | sinir[:, y]), miktar[:, y], 0).sum(1),
            "snow_cm": snow[:, y].sum(axis=1),
            "accum_cm": accum[:, y].sum(axis=1),
            "precip_mm": pr[:, y].sum(axis=1),
            "soguk_mm": soguk[:, y].sum(axis=1),
            "t850_min": np.nanmin(t850[:, sl], axis=1),
            "t850_mean": np.nanmean(t850[:, sl], axis=1),
            "t2_min": np.nanmin(t2[:, sl], axis=1),
            "t2_max": np.nanmax(t2[:, sl], axis=1),
            "tw_min": np.nanmin(tw[:, sl], axis=1),
        }
        if wd850 is not None:
            rec["wdir850"] = vector_mean_direction(wd850[:, sl], axis=1)
        if sea is not None and np.isfinite(wd850[:, sl]).mean() >= 0.8:          # yönü bilinmeyen günde deniz etkisi söylenmez
            rec["sea_hours"] = sea[:, sl].sum(axis=1)
        out[d] = rec
    return out


def gun_uyeleri(per_point: dict[str, dict], d: date) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Bir günün üyeleri: ([üye] dört noktada da geçerli mi, [üye] en karlı noktanın karı cm, [üye] sonuç: 1 kar var, 0 yok, −1 bilinmiyor). Asgari kapsam yoksa None.

    Eksik alanı olan üye ne oy ne karşı oydur. Günün saati eksikse (`TAM_GUN`) yalnız kar gösteren üye bilinir."""
    if not all(d in pp for pp in per_point.values()):
        return None
    valid = np.logical_and.reduce([pp[d]["gecerli"] for pp in per_point.values()])
    if not valid.any() or valid.mean() < KAPSAM:
        return None
    kar = np.max([pp[d]["snow_cm"] for pp in per_point.values()], axis=0)
    tam = min(int(pp[d]["saat"][0]) for pp in per_point.values()) >= TAM_GUN
    return valid, kar, np.where(~valid, -1, np.where(kar >= SNOW_EVENT_CM, 1, 0 if tam else -1))


def donem_uyeleri(gunler: list[np.ndarray]) -> np.ndarray:
    """Günlerin [üye] sonuçlarından dönemin sonucu: bir geçerli günde kar varsa 1 (bir kez), bütün günler tam ve karsızsa 0, yoksa −1. Satırlar aynı koşunun aynı üyeleri olmalı."""
    a = np.array(gunler)
    return np.where((a == 1).any(axis=0), 1, np.where((a == 0).all(axis=0), 0, -1))


def model_daily(points_data: dict[str, dict], sst, uye: bool = False) -> dict[date, dict]:
    """Bir modelin tüm noktaları → günlük olasılıklar; `saat` 24'ten azsa paylar yalnız o saatlerindir ve `combine_models` onları kullanmaz. uye: her güne üye üye sonuçlar da eklenir (`_uye`; 35 günlük deneysel analiz okur), hesap değişmez."""
    ref = points_data[MAIN_POINT.key]
    for r in points_data.values():
        if r["times"] != ref["times"] or r["data"]["precipitation"].shape != ref["data"]["precipitation"].shape:
            raise ValueError("İstanbul noktalarında saat veya üye boyutu uyuşmuyor")
    per_point = {k: member_day_stats(v["times"], v["data"], sst, biten_gun(v)) for k, v in points_data.items()}
    kosu = gun_kosulari(ref)
    main = per_point[MAIN_POINT.key]
    out = {}
    for d in main:
        if (g := gun_uyeleri(per_point, d)) is None:
            continue
        valid, snow_any, _ = g
        for pp in per_point.values():
            pp[d] = {k: v[valid] for k, v in pp[d].items()}
        n = len(main[d]["snow_cm"])
        snow_any = snow_any[valid]
        accum_any = np.max([pp[d]["accum_cm"] for pp in per_point.values()], axis=0)
        m = main[d]
        rec = {
            "members": n,
            "_rows": (np.flatnonzero(valid), snow_any >= SNOW_EVENT_CM, m["precip_mm"] >= 1),
            "saat": int(m["saat"][0]), "tum": int(len(valid)), "kosu": kosu.get(d),
            "faz": float(np.mean(m["faz_mm"] >= 1)),
            "sinir": float(np.mean(m["sinir_mm"] >= 1)),
            "ilik": float(np.mean(m["ilik_mm"] >= 1)),
            "p_snow": float(np.mean(snow_any >= SNOW_EVENT_CM)),
            "p_heavy": float(np.mean(snow_any >= HEAVY_SNOW_CM)),
            "p_accum": float(np.mean(accum_any >= SNOW_EVENT_CM)),
            "p_snow_point": {k: float(np.mean(pp[d]["snow_cm"] >= SNOW_EVENT_CM)) for k, pp in per_point.items()},
            "snow_mean_point": {k: float(np.mean(pp[d]["snow_cm"])) for k, pp in per_point.items()},
            "snow_p90_any": float(np.percentile(snow_any, 90)),
            "p_cold": float(np.mean(m["t850_min"] <= T850_COLD)),
            "p_precip": float(np.mean(m["precip_mm"] >= 1.0)),
            "p_soguk_yagis": float(np.mean(m["soguk_mm"] >= 1.0)),      # aynı üyede, aynı saatlerde hem −8° hem yağış
            "t850_q": [float(x) for x in np.nanpercentile(m["t850_mean"], [10, 25, 50, 75, 90])],
            "t850_min_mean": float(np.nanmean(m["t850_min"])),
            "t2_min_mean": float(np.nanmean(m["t2_min"])),
            "t2_max_mean": float(np.nanmean(m["t2_max"])),
            "tw_min_mean": float(np.nanmean(m["tw_min"])),
            "precip_mean": float(np.mean(m["precip_mm"])),
        }
        if "wdir850" in m and np.isfinite(m["wdir850"]).all():
            rec["wdir850"] = float(vector_mean_direction(m["wdir850"]))
            rec["p_ne_flow"] = float(np.mean(in_sector(m["wdir850"], SEA_EFFECT_DIR)))
        if "sea_hours" in m:
            sea_any = np.max([pp[d].get("sea_hours", np.zeros(n)) for pp in per_point.values()], axis=0)
            rec["p_sea_effect"] = float(np.mean(sea_any >= 6))
        if uye:
            def hepsi(x):                                     # sıra bütün üyelerin sırasıdır; geçersiz üye False kalır, `gecerli` ayrıca söyler
                y = np.zeros(len(valid), bool)
                y[valid] = x
                return y
            rec["_no"] = ref.get("member_ids")                 # `_uye` sırasındaki kaynak üye numaraları
            rec["_uye"] = {"gecerli": valid, "kar": hepsi(snow_any >= SNOW_EVENT_CM), "birikme": hepsi(accum_any >= SNOW_EVENT_CM), "soguma": hepsi(m["t850_min"] <= T850_COLD),
                           "yagis": hepsi(m["precip_mm"] >= 1), "birlikte": hepsi(m["soguk_mm"] >= 1), "faz": hepsi(m["faz_mm"] >= 1),
                           "kar_yer": {k: hepsi(pp[d]["snow_cm"] >= SNOW_EVENT_CM) for k, pp in per_point.items()}}
        out[d] = rec
    return out


_AVG_KEYS = ("p_snow", "p_heavy", "p_accum", "p_cold", "p_precip", "p_soguk_yagis", "t850_min_mean", "t2_min_mean",
             "t2_max_mean", "tw_min_mean", "precip_mean", "snow_p90_any", "p_ne_flow", "p_sea_effect")


def agirlik(adlar, yari=()) -> dict[str, float]:
    """Modellerin ağırlığı: `yari` grubu toplamın yarısını kendi içinde, ötekiler kalan yarıyı eşit paylaşır; bir taraf yoksa öteki bütününü alır."""
    a = [n for n in adlar if n in yari]
    b = [n for n in adlar if n not in yari]
    pay = {n: (.5 if a and b else 1.0) / len(g) for g in (a, b) for n in g}
    return pay


def combine_models(models: dict[str, dict[date, dict]], half: tuple | None = None) -> dict[date, dict]:
    """Modelleri eşit ağırlıkla ya da (half) o grup yarıyı, ötekiler kalan yarıyı paylaşarak birleştirir; model ayrışmasını (spread) da kaydeder.

    Modelin saati eksik günü ortalamaya girmez: eksik saatte ne olduğu bilinmediği için göstermeyen üyesi karşı oy olurdu. O gün `eksik` içinde açıklanır."""
    def avg(pairs):
        w = agirlik([n for n, _ in pairs], half or ())
        return float(np.average([v for _, v in pairs], weights=[w[n] for n, _ in pairs]))
    days = sorted({d for m in models.values() for d in m})
    out = {}
    for d in days:
        hepsi = {name: m[d] for name, m in models.items() if d in m}
        avail = {name: r for name, r in hepsi.items() if r.get("saat", TAM_GUN) >= TAM_GUN}
        if not avail:
            continue
        rec: dict = {"models": {name: {"p_snow": r["p_snow"], "members": r["members"], "t850_q": r["t850_q"]}
                                for name, r in avail.items()}}
        if len(avail) < len(hepsi):
            rec["eksik"] = {name: {"saat": r["saat"], "gosteren": round(r["p_snow"] * r["members"]), "uye": r["members"]} for name, r in hepsi.items() if name not in avail}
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
