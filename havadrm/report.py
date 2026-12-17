"""Tüm kaynakları birleştirip JSON'a hazır kar potansiyeli raporu üretir."""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta

from .analysis import explain, snow
from .analysis.climatology import Climatology, load_era5_snow
from .analysis.regime import RegimeModel
from .config import ECMWF, GEFS, HORIZON_DAYS, POINTS
from .net import FetchError
from .sources import ensemble, marine, mjo, stratosphere, teleconnections

log = logging.getLogger("havadrm")


def ensemble_weight(lead: int, extended_only: bool) -> float:
    """Ensemble olasılığının rejim olasılığına karşı ağırlığı (öngörü süresiyle azalır)."""
    if extended_only:
        return 0.35
    return max(0.6, 0.97 - 0.025 * (lead - 1))


def _safe(fn, name: str, errors: list[str], default=None):
    try:
        return fn()
    except (FetchError, KeyError, ValueError) as e:
        log.warning("%s alınamadı: %s", name, e)
        errors.append(f"{name}: {e}")
        return default


def build_report() -> dict:
    errors: list[str] = []
    today = date.today()

    tele = _safe(teleconnections.load_all, "CPC teleconnection", errors, {}) or {}
    rmm = _safe(mjo.load, "MJO RMM", errors, []) or []
    strat = _safe(stratosphere.load, "Stratosfer (GFS 10 hPa)", errors, []) or []
    sst = marine.load()
    clim = Climatology(_safe(load_era5_snow, "ERA5 klimatoloji", errors, {}) or {})

    # --- ensemble ------------------------------------------------------------
    models_daily: dict[str, dict] = {}
    for code, name, ndays in (ECMWF, GEFS):
        pts = _safe(lambda c=code, n=ndays: ensemble.load(c, forecast_days=n), f"Ensemble {name}", errors)
        if pts:
            models_daily[name] = snow.model_daily(pts, sst["sst"])
    ecmwf = models_daily.get(ECMWF[1], {})
    gefs = models_daily.get(GEFS[1], {})
    # ECMWF ufku içinde iki model eşit ağırlıklı; sonrasında GEFS tek başına (uzatılmış)
    core_last = max(ecmwf) if ecmwf else today
    core = snow.combine_models({k: v for k, v in {
        ECMWF[1]: ecmwf,
        GEFS[1]: {d: r for d, r in gefs.items() if d <= core_last},
    }.items() if v})
    ext_only = snow.combine_models({GEFS[1] + " (uzatılmış)": {d: r for d, r in gefs.items() if d > core_last}})

    # --- rejim ---------------------------------------------------------------
    regime = RegimeModel(clim, tele, rmm, strat) if tele else None

    days = []
    for i in range(HORIZON_DAYS + 1):
        d = today + timedelta(days=i)
        lead = i
        prior = regime.prior(d) if regime else {"base": clim.base_rate(d), "lift": 1.0,
                                                 "p": clim.base_rate(d), "components": []}
        e = core.get(d)
        source = "ensemble"
        if e is None:
            e = ext_only.get(d)
            source = "uzatılmış ensemble" if e else "rejim"
        if e is not None:
            w = ensemble_weight(max(lead, 1), source == "uzatılmış ensemble")
            p = w * e["p_snow"] + (1 - w) * prior["p"]
        else:
            w = 0.0
            p = prior["p"]
        reasons = (explain.ensemble_reasons(e, sst["sst"]) if e else []) + explain.regime_reasons(prior)
        cat = explain.category(p, prior["base"])
        days.append({
            "date": d.isoformat(),
            "lead": lead,
            "p": p,
            "p_ensemble": e["p_snow"] if e else None,
            "p_regime": prior["p"],
            "p_heavy": e.get("p_heavy") if e else None,
            "p_accum": e.get("p_accum") if e else None,
            "base": prior["base"],
            "lift": prior["lift"],
            "weight_ensemble": w,
            "source": source,
            "category": cat,
            "confidence": _confidence(lead, source, e),
            "reasons": reasons,
            "ens": _slim(e) if e else None,
        })

    potentials = sorted([x for x in days if x["category"] != "Düşük" and x["lead"] >= 0],
                        key=lambda x: -x["p"])
    mjo_now = rmm[-1] if rmm else None
    cards = explain.signal_cards(tele, mjo_now, regime.mjo_lifts if regime else {},
                                 regime.vortex if regime else {}, regime.lifts if regime else {}, sst)

    return {
        "generated": datetime.now().isoformat(timespec="minutes"),
        "location": "İstanbul",
        "points": [{"key": p.key, "name": p.name, "lat": p.lat, "lon": p.lon} for p in POINTS],
        "headline": _headline(days, potentials, cards),
        "days": days,
        "potential_days": [x["date"] for x in potentials],
        "signals": cards,
        "series": _series(tele, rmm, regime, strat, today),
        "climatology": _clim_info(clim, regime),
        "sst": sst,
        "errors": errors,
        "method": METHOD_NOTES,
    }


def _confidence(lead: int, source: str, e: dict | None) -> str:
    if source == "rejim":
        return "Eğilim"
    if source == "uzatılmış ensemble":
        return "Düşük"
    spread = (e or {}).get("model_spread") or 0.0
    if lead <= 3 and spread < 0.25:
        return "Yüksek"
    if lead <= 7 and spread < 0.35:
        return "Orta"
    return "Düşük"


def _slim(e: dict) -> dict:
    keys = ("p_snow", "p_heavy", "p_accum", "p_cold", "p_precip", "p_sea_effect", "p_ne_flow", "t850_min_mean",
            "t2_min_mean", "t2_max_mean", "precip_mean", "snow_p90_any", "wdir850", "p_snow_point",
            "snow_mean_point", "model_spread", "members", "models")
    out = {k: e[k] for k in keys if k in e}
    if "wdir850" in out:
        out["wdir850_txt"] = explain.compass_tr(out["wdir850"])
    return out


def _headline(days: list[dict], potentials: list[dict], cards: list[dict]) -> dict:
    support = [c["title"] for c in cards if c["status"] == "destekliyor"]
    against = [c["title"] for c in cards if c["status"] == "aleyhte"]
    best = max(days, key=lambda x: x["p"]) if days else None
    if best and best["category"] != "Düşük":
        txt = (f"Önümüzdeki {HORIZON_DAYS} günde en güçlü kar sinyali {best['date']} için "
               f"(%{round(100 * best['p'])}, {best['category'].lower()} potansiyel, güven: {best['confidence'].lower()}).")
    else:
        txt = f"Önümüzdeki {HORIZON_DAYS} günde belirgin bir kar sinyali yok."
    if support:
        txt += " Destekleyen büyük ölçek sinyalleri: " + ", ".join(support) + "."
    if against:
        txt += " Aleyhte olanlar: " + ", ".join(against) + "."
    return {"text": txt, "best": best["date"] if best else None, "best_p": best["p"] if best else None,
            "count_potential": len(potentials)}


def _series(tele: dict, rmm: list[dict], regime: RegimeModel | None, strat: list[dict], today: date) -> dict:
    start = today - timedelta(days=60)
    out: dict = {}
    for k, v in tele.items():
        obs = [{"date": d.isoformat(), "v": x} for d, x in v["observed"] if d >= start]
        fc = v.get("forecast")
        fcs = []
        if fc:
            for i, d in enumerate(fc["dates"]):
                mem = fc["members"][i] if fc["members"] else []
                mem_sorted = sorted(mem)
                q = (lambda f: mem_sorted[min(len(mem_sorted) - 1, int(f * len(mem_sorted)))] if mem_sorted else None)
                fcs.append({"date": d.isoformat(), "v": fc["mean"][i], "lo": q(0.1), "hi": q(0.9)})
        out[k] = {"observed": obs, "forecast": fcs}
    if rmm:
        recent = [r for r in rmm if r["date"] >= today - timedelta(days=40)]
        track = regime.track if regime else rmm
        ext = [r for r in track if r.get("extrapolated")][:15]
        out["mjo"] = {
            "observed": [{"date": r["date"].isoformat(), "x": r["rmm1"], "y": r["rmm2"], "phase": r["phase"],
                          "amp": r["amp"]} for r in recent],
            "extrapolated": [{"date": r["date"].isoformat(), "x": r["rmm1"], "y": r["rmm2"], "phase": r["phase"],
                              "amp": r["amp"]} for r in ext],
        }
    if strat:
        out["vortex"] = [{"date": s["date"].isoformat(), "u": s["u"], "clim": s["clim"],
                          "forecast": s["forecast"]} for s in strat]
    return out


def _clim_info(clim: Climatology, regime: RegimeModel | None) -> dict:
    info = {"snow_days_per_year": clim.winter_days_per_season(), "years": clim.years,
            "source": clim.source, "approximate": clim.approximate, "monthly": {}}
    for m in (11, 12, 1, 2, 3):
        d = date(2001, m, 15)
        info["monthly"][m] = clim.base_rate(d)
    if regime:
        info["ao_lifts"] = regime.lifts.get("ao")
        info["nao_lifts"] = regime.lifts.get("nao")
        info["mjo_lifts"] = regime.mjo_lifts
    return info


METHOD_NOTES = [
    "Olay tanımı: İstanbul'daki 4 noktadan (merkez, Çatalca/Arnavutköy, Şile, Sancaktepe/Çekmeköy) herhangi birinde günlük kar ≥ 1 cm.",
    "Ensemble olasılığı: ECMWF IFS ENS 0.25° (51 üye, 15 gün) ve NCEP GEFS 0.5° (31 üye) eşit ağırlıkla; 16–35. günler yalnız GEFS (uzatılmış).",
    "Her üye için kar miktarı = model kar yağışı ile fiziksel faz tanısının (850 hPa ≤ −3°C ve yüzey ıslak termometre ≤ 1°C iken düşen yağış) ortalaması.",
    "Rejim olasılığı = ERA5 1991–2020 mevsimsel taban oranı × AO/NAO (aynı gün) ve MJO (12 gün gecikmeli) için geçmiş veriden hesaplanan koşullu çarpanlar; SSW/vorteks çarpanı AO tahmin ufkunun ötesinde eklenir.",
    "Nihai olasılık = w·ensemble + (1−w)·rejim; w öngörü süresiyle 0.97'den 0.60'a iner, uzatılmış ensemble için 0.35'tir.",
    "Deniz etkili kar kriteri: SST − T850 ≥ 13°C, 850 hPa rüzgarı KKB–DKD sektöründe ve ≥ 5 m/s, günde ≥ 6 saat.",
]


def _nan_to_none(o):
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    if isinstance(o, dict):
        return {k: _nan_to_none(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_nan_to_none(v) for v in o]
    return o


def build_report_json() -> dict:
    return _nan_to_none(build_report())
