"""Büyük ölçekli sinyaller (AO, NAO, PNA, MJO, polar vorteks) → güne göre rejim tabanlı kar olasılığı."""
from __future__ import annotations

import math
from datetime import date, timedelta

from ..config import today_local
from ..sources import mjo as mjo_src
from .climatology import Climatology, log_lift, lookup_index_lift

MJO_LAG = 12          # MJO fazının etkisinin İstanbul'a yansıması için kullanılan merkez gecikme (gün)
PERSIST_EFOLD = 10.0  # tahmin ufku ötesinde AO/NAO'nun sıfıra sönümlenme ölçeği (gün)
LOG_LIFT_CLIP = 1.6


def status_of(lift: float) -> str:
    if lift >= 1.15:
        return "destekliyor"
    if lift <= 0.87:
        return "aleyhte"
    return "nötr"


# ---------------------------------------------------------------------------
# İndeks değerleri

def index_value(idx: dict, d: date) -> tuple[float, str] | None:
    obs = idx["observed"]
    if not obs:
        return None
    obs_map = dict(obs)
    if d in obs_map:
        return obs_map[d], "gözlem"
    fc = idx.get("forecast")
    if fc and fc["dates"]:
        fmap = dict(zip(fc["dates"], fc["mean"]))
        if d in fmap:
            return fmap[d], "GEFS tahmini"
        last_d, last_v = fc["dates"][-1], fc["mean"][-1]
    else:
        last_d, last_v = obs[-1]
    if d < obs[0][0]:
        return None
    lead = (d - last_d).days
    return last_v * math.exp(-lead / PERSIST_EFOLD), "sönümlenen persistans"


def index_horizon(idx: dict) -> date | None:
    fc = idx.get("forecast")
    if fc and fc["dates"]:
        return fc["dates"][-1]
    return idx["observed"][-1][0] if idx["observed"] else None


# ---------------------------------------------------------------------------
# MJO

def mjo_track(rmm: list[dict], extend_days: int = 40) -> list[dict]:
    if not rmm:
        return []
    return rmm + mjo_src.extrapolate(rmm[-1], extend_days)


def mjo_state(track_map: dict[date, dict], d: date) -> dict | None:
    return track_map.get(d)


# ---------------------------------------------------------------------------
# Polar vorteks

def vortex_summary(strat: list[dict]) -> dict:
    if not strat:
        return {}
    today = today_local()
    analysed = [s for s in strat if not s["forecast"]] or strat
    cur = analysed[-1]
    fc = [s for s in strat if s["forecast"]]
    ssw_dates = []
    for prev, s in zip(strat, strat[1:]):
        if prev["u"] >= 0 > s["u"] and s["date"].month in (11, 12, 1, 2, 3):
            ssw_dates.append(s["date"])
    z = (cur["u"] - cur["clim"]) / cur["clim_sd"] if cur["clim_sd"] else 0.0
    fmin = min(fc, key=lambda s: s["u"]) if fc else None
    # Geçmişteki bir rüzgar dönüşü, vorteks sonradan toparlandıysa artık SSW sayılmaz: yalnız tahmindeki
    # dönüşler ve vorteksin hâlâ normalin altında olduğu durumlar etkindir.
    past = [d for d in ssw_dates if d <= cur["date"]]
    ssw_dates = [d for d in ssw_dates if d > cur["date"] or z < 0]
    recovered = past[-1] if past and z >= 0 else None
    if ssw_dates:
        state = "ani stratosferik ısınma (SSW)"
    elif z <= -1.0:
        state = "zayıf / bozulmuş vorteks"
    elif z >= 1.0:
        state = "güçlü vorteks"
    else:
        state = "normale yakın"
    return {
        "date": cur["date"], "u": cur["u"], "clim": cur["clim"], "z": z, "state": state,
        "ssw_dates": ssw_dates, "recovered": recovered, "forecast_min": fmin, "today": today,
    }


def vortex_lift(vs: dict, d: date) -> tuple[float, str]:
    """Literatür tabanlı çarpan (Baldwin & Dunkerton 2001; Domeisen vd. 2020):
    SSW sonrası 1–8 hafta içinde AO/NAO negatif fazı ≈ 2/3 olasılıkla baskın olur."""
    if not vs:
        return 1.0, ""
    for sd in vs["ssw_dates"]:
        lag = (d - sd).days
        if 7 <= lag <= 55:
            return 1.4, f"{sd:%d.%m} SSW'sinden {lag} gün sonra (troposfere iniş penceresi)"
    if vs["z"] <= -1.0:
        return 1.15, "zayıf polar vorteks"
    if vs["z"] >= 1.0:
        return 0.85, "güçlü polar vorteks (soğuk hava kutupta hapis)"
    return 1.0, ""


# ---------------------------------------------------------------------------
# Rejim olasılığı

class RegimeModel:
    def __init__(self, clim: Climatology, tele: dict, rmm: list[dict], strat: list[dict]):
        self.clim = clim
        self.tele = tele
        self.lifts = {k: clim.index_lifts(v["observed"], k) for k, v in tele.items() if k in ("ao", "nao")}
        self.mjo_lifts = clim.mjo_lifts(rmm) if rmm else {}
        self.track = mjo_track(rmm)
        self.track_map = {r["date"]: r for r in self.track}
        self.vortex = vortex_summary(strat)
        self.ao_horizon = index_horizon(tele["ao"]) if "ao" in tele else None

    def prior(self, d: date) -> dict:
        base = self.clim.base_rate(d)
        comps = []
        idx_logs = []
        for name in ("ao", "nao"):
            if name not in self.tele:
                continue
            iv = index_value(self.tele[name], d)
            if iv is None:
                continue
            val, src = iv
            b = lookup_index_lift(self.lifts[name], val)
            idx_logs.append(log_lift(b["lift"]))
            comps.append({"signal": name.upper(), "value": val, "source": src, "lift": b["lift"],
                          "bin": b["label"], "n": b["n"]})
        total = sum(idx_logs) / len(idx_logs) if idx_logs else 0.0  # AO ve NAO korele: ortalama

        ms = self.track_map.get(d - timedelta(days=MJO_LAG))
        if ms and self.mjo_lifts:
            key = str(ms["phase"]) if ms["amp"] >= 1.0 else "zayif"
            ml = self.mjo_lifts.get(key, {"lift": 1.0, "n": 0})
            total += 0.6 * log_lift(ml["lift"])
            comps.append({"signal": "MJO", "phase": ms["phase"], "amp": ms["amp"],
                          "source": "tahmini yayılım" if ms.get("extrapolated") else "gözlem",
                          "lift": ml["lift"], "n": ml["n"], "lag": MJO_LAG})

        # Vorteks bilgisi yalnızca AO tahmin ufkunun ötesinde eklenir (AO tahmini zaten içerir)
        if self.ao_horizon is None or d > self.ao_horizon:
            vl, why = vortex_lift(self.vortex, d)
            if vl != 1.0:
                total += log_lift(vl)
                comps.append({"signal": "Vorteks", "lift": vl, "note": why})

        total = max(-LOG_LIFT_CLIP, min(LOG_LIFT_CLIP, total))
        lift = math.exp(total)
        # Kış-dışarıda-bırak doğrulamada (1992–2020, 3516 gün) AO/NAO/MJO çarpanları taban orana göre beceri
        # katmadı (Brier beceri skoru −0.002, %95 GA −0.006…+0.003). Bu yüzden çarpan yalnız bilgi olarak
        # raporlanır, olasılığı değiştirmez.
        p = base
        return {"base": base, "lift": lift, "p": p, "components": comps}
