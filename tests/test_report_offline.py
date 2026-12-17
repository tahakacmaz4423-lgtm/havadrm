"""Ağ olmadan uçtan uca rapor üretimi (kaynaklar yapay veriyle değiştirilir)."""
import json
from datetime import date, datetime, timedelta

import numpy as np

from havadrm import report
from havadrm.config import POINTS
from havadrm.sources import ensemble, marine, mjo, stratosphere, teleconnections

from .test_core import _fake_clim


def _fake_ensemble(model, forecast_days=15, points=POINTS):
    start = datetime.combine(date.today(), datetime.min.time())
    H = 24 * forecast_days
    times = [start + timedelta(hours=h) for h in range(H)]
    n = 10
    rng = np.random.default_rng(len(model))
    out = {}
    for p in points:
        # 5. günden itibaren soğuk hava girişi
        day = np.arange(H) / 24
        t850 = np.where((day > 4) & (day < 8), -7.0, 3.0) + rng.normal(0, 2, (n, H))
        out[p.key] = {"times": times, "data": {
            "temperature_2m": t850 + 6,
            "dew_point_2m": t850 + 4,
            "precipitation": np.full((n, H), 0.2),
            "snowfall": np.where(t850 < -3, 0.2, 0.0),
            "temperature_850hPa": t850,
            "wind_speed_850hPa": np.full((n, H), 8.0),
            "wind_direction_850hPa": np.where(t850 < 0, 30.0, 220.0),
        }}
    return out


def test_build_report_offline(monkeypatch):
    clim = _fake_clim()
    today = date.today()
    obs = [(today - timedelta(days=k), -1.2) for k in range(90, 0, -1)]
    hist = [(d, -2.0 if s else 0.8) for d, s in clim.snow.items()]
    tele = {k: {"observed": sorted(hist + obs), "forecast": {
        "dates": [today + timedelta(days=k) for k in range(14)], "mean": [-1.5] * 14,
        "members": [[-2.0, -1.0]] * 14}} for k in ("ao", "nao", "pna")}
    rmm = [{"date": today - timedelta(days=k), "rmm1": 0.2, "rmm2": 1.5, "phase": 6, "amp": 1.5}
           for k in range(20, 0, -1)]
    strat = [{"date": today + timedelta(days=k), "u": 25 - k, "clim": 30.0, "clim_sd": 12.0, "forecast": k > 0}
             for k in range(-10, 16)]

    monkeypatch.setattr(teleconnections, "load_all", lambda: tele)
    monkeypatch.setattr(mjo, "load", lambda: rmm)
    monkeypatch.setattr(stratosphere, "load", lambda: strat)
    monkeypatch.setattr(marine, "load", lambda: {"sst": 10.5, "source": "test"})
    monkeypatch.setattr(report, "load_era5_snow", lambda: clim.snow)
    monkeypatch.setattr(ensemble, "load", _fake_ensemble)

    rep = report.build_report_json()
    json.dumps(rep)  # serileştirilebilir olmalı
    assert len(rep["days"]) == 36
    assert rep["potential_days"], "soğuk hava girişi günleri potansiyel olarak işaretlenmeli"
    cold_day = (today + timedelta(days=6)).isoformat()
    assert cold_day in rep["potential_days"]
    d6 = next(d for d in rep["days"] if d["date"] == cold_day)
    assert any(r["k"] == "+" for r in d6["reasons"])
    assert {c["key"] for c in rep["signals"]} >= {"ao", "nao", "mjo", "vortex", "sst"}
    assert not rep["errors"]
