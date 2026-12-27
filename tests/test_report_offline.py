"""Ağ olmadan uçtan uca rapor üretimi (kaynaklar yapay veriyle değiştirilir)."""
import json
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from havadrm import report
from havadrm.analysis import senaryo
from havadrm.config import POINTS
from havadrm.sources import ensemble, marine, mjo, seasonal, stratosphere, teleconnections

from .test_core import _fake_clim


def _fake_ensemble(model, forecast_days=15, points=POINTS, variables=None, six_hourly=False, tz=None):
    start = datetime.combine(date.today(), datetime.min.time())
    H = 24 * forecast_days
    times = [start + timedelta(hours=h) for h in range(H)]
    n = 10
    rng = np.random.default_rng(len(model))
    out = {}
    day = np.arange(H) / 24
    if variables and variables[0].startswith("geopotential_height_") and variables[0] != "geopotential_height_500hPa":
        # kutupta ortalanmış güçlü vorteks
        for p in points:
            z = 29000.0 + 40.0 * (90.0 - p.lat)
            out[p.key] = {"times": times, "data": {variables[0]: np.full((n, H), z)}}
        return out
    if variables and "pressure_msl" in variables and "geopotential_height_500hPa" in variables:
        ev = (day > 4) & (day < 7)
        for p in points:
            tr = p.lat <= 45 and p.lon in (20.0, 30.0)
            out[p.key] = {"times": times, "data": {
                "geopotential_height_500hPa": np.broadcast_to(np.where(ev & tr, 5250.0, 5480.0), (n, H)).astype(float),
                "temperature_850hPa": np.broadcast_to(np.where(ev & tr, -12.0, 0.0), (n, H)).astype(float),
                "pressure_msl": np.full((n, H), 1018.0)}}
        return out
    if variables and "pressure_msl" in variables:
        ev = (day > 4) & (day < 7)
        for p in points:
            t850 = {"kirim": np.where(ev, -14.0, 2.0), "istanbul": np.where(ev, -8.0, 3.0)}.get(
                p.key, np.full(H, -15.0 if p.key in ("sibirya", "ural", "barents", "batirusya") else 2.0))
            mslp = {"sh_bati": 1040.0}.get(p.key, 1020.0)
            out[p.key] = {"times": times, "data": {
                "temperature_850hPa": np.broadcast_to(t850, (n, H)).astype(float),
                "wind_direction_850hPa": np.full((n, H), 30.0),
                "wind_speed_850hPa": np.full((n, H), 10.0),
                "pressure_msl": np.full((n, H), mslp)}}
            if six_hourly:                                  # gerçek kaynak gibi 6 saatte bir
                out[p.key] = {"times": times[3::6], "data": {k: v[:, 3::6] for k, v in out[p.key]["data"].items()}}
        return out
    if variables == ["geopotential_height_500hPa"]:
        day = np.arange(H) / 24
        blocked = (day > 3) & (day < 7)
        for p in points:
            # blokta 60°K sırtı: Z60 > Z40 ve Z80 << Z60
            z = {40.0: 5600.0, 60.0: np.where(blocked, 5650.0, 5400.0), 80.0: np.where(blocked, 5300.0, 5200.0)}[p.lat]
            out[p.key] = {"times": times, "data": {"geopotential_height_500hPa": np.broadcast_to(z, (n, H)).astype(float)}}
        return out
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
    from havadrm.analysis import hareket
    from datetime import timezone
    import socket

    def ag_yasak(*args, **kwargs):
        pytest.fail("Çevrimdışı testte ağ erişimi denendi")

    def yapay_kosu(run, adimlar, ex=None):
        # Her işaretin gününe ait iklim normali. Hesap ve rapor üretimi gerçek.
        gun = [run.date() + timedelta(hours=h) for h in adimlar]
        return {k: np.tile([v["nrm"][hareket._doy(d)] for d in gun], (31, 1))
                for k, v in hareket.tablo()["isaret"].items()}

    monkeypatch.setattr(socket.socket, "connect", ag_yasak)
    monkeypatch.setattr(socket, "getaddrinfo", ag_yasak)
    monkeypatch.setattr(hareket, "_son", lambda now: datetime.combine(
        today - timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))
    monkeypatch.setattr(hareket, "kosu", yapay_kosu)
    monkeypatch.setattr(ensemble, "kollar", lambda *a, **kw: [])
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
    monkeypatch.setattr(stratosphere, "load", lambda *_: strat)
    monkeypatch.setattr(stratosphere, "uyeler", lambda once=0: (today, np.full((31, len(stratosphere.GUNLER)), 30.0)))
    monkeypatch.setattr(stratosphere, "kutup", lambda *_: {150: {}})
    monkeypatch.setattr(marine, "load", lambda: {"sst": 10.5, "source": "test"})
    monkeypatch.setattr(report, "load_era5_snow", lambda: clim.snow)
    monkeypatch.setattr(ensemble, "load", _fake_ensemble)
    monkeypatch.setattr(senaryo, "_alan", lambda kod, n: {r: {today + timedelta(k): np.zeros(10) for k in range(n)} for r in senaryo.BOLGE})
    monkeypatch.setattr(seasonal, "load", lambda pts: {
        "weeks": [today + timedelta(days=7 * k) for k in range(7)],
        "data": {k: {v: [0.0] * 6 + [None] for v in seasonal.VARS} for k in ["merkez", *(p.key for p in pts)]}})

    rep = report.build_report_json()
    json.dumps(rep)  # serileştirilebilir olmalı
    assert len(rep["days"]) == 36
    assert rep["ssw"]["seri"]["u"] and rep["ssw"]["adim"]
    assert rep["potential_days"], "soğuk hava girişi günleri potansiyel olarak işaretlenmeli"
    cold_day = (today + timedelta(days=6)).isoformat()
    assert cold_day in rep["potential_days"]
    d6 = next(d for d in rep["days"] if d["date"] == cold_day)
    assert any(r["k"] == "+" for r in d6["reasons"])
    assert {c["key"] for c in rep["signals"]} >= {"ao", "nao", "mjo", "vortex", "sst"}
    a = rep["commentary"]["aday"]
    assert a["start"] <= (today + timedelta(days=7)).isoformat() and a["end"] >= (today + timedelta(days=4)).isoformat()
    assert any("500 hPa oluk" in x for x in a["why"]) and len(rep["weeks"]) == 6
    assert not rep["errors"]
    assert rep["hareket"]["haftalar"] and rep["hareket"]["pen"]
    blk_day = next(d for d in rep["days"] if d["date"] == (today + timedelta(days=5)).isoformat())
    assert blk_day["block"]["p_block"] == 1.0
    assert any("blok" in r["t"] for r in blk_day["reasons"])
    assert next(d for d in rep["days"] if d["date"] == (today + timedelta(days=10)).isoformat())["block"]["p_block"] == 0.0
    assert any(c["key"] == "block" and c["status"] == "destekliyor" for c in rep["signals"])
    # kutup dinamiği
    polar_card = next(c for c in rep["signals"] if c["key"] == "polar")
    assert polar_card["value"] > 20  # kutupta ortalanmış güçlü vorteks → pozitif rüzgar
    assert all(r["p_split"] == 0 and r["p_displace"] == 0 for r in rep["polar"]["ecmwf_ifs025"])
    ob_day = next(d for d in rep["days"] if d["date"] == (today + timedelta(days=5)).isoformat())
    assert ob_day["outbreak"]["p_ne"] == 1.0 and ob_day["outbreak"]["p_siberian"] == 1.0
    assert ob_day["outbreak"]["p_reach"] == 1.0
    assert rep["outbreak"]["events"] and rep["outbreak"]["events"][0]["kind"] == "Sibirya atağı"
    # uzman değerlendirmesi: soğuk hava girişi (4–8. gün) bir pencere olarak yakalanmalı
    c = rep["commentary"]
    assert c["windows"], c["verdict"]
    w = c["windows"][0]
    assert w["start"] <= (today + timedelta(days=6)).isoformat() <= w["end"]
    assert "potansiyel görüyorum" in c["verdict"]
    assert len(c["paragraphs"]) >= 3 and c["watch"]
    # gün gün: 5. gün civarındaki soğuk ve yağışlı günler kar ikonu almalı
    g = {x["d"]: x for x in rep["gunluk"]}
    assert len(g) == 8 and g[(today + timedelta(days=5)).isoformat()]["sf"][:1] == "k" and all(x["lo"] <= x["hi"] for x in g.values())
    # karar: soğuk hava girişine oynanmalı ve net söylenmeli
    k = rep["karar"]
    assert k["hedef"] == "yakin" and k["baslik"].startswith("Kar") and k["yakin"]["satir"] and k["kademe"][0]["var"]
    assert k["yakin"]["start"] <= (today + timedelta(days=7)).isoformat() and k["yakin"]["end"] >= (today + timedelta(days=4)).isoformat()
