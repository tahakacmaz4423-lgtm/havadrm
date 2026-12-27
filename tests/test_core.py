import json
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from havadrm.analysis import snow, thermo
from havadrm.analysis.climatology import Climatology
from havadrm.analysis.regime import RegimeModel, index_value
from havadrm.sources import ensemble, mjo, stratosphere, teleconnections


def test_wet_bulb_reasonable():
    tw = thermo.wet_bulb(np.array([20.0, 2.0]), np.array([20.0, -4.0]))
    assert abs(tw[0] - 20.0) < 0.6       # doymuş hava: Tw ≈ T
    assert -1.5 < tw[1] < 0.5            # kuru, soğuk hava: Tw < T


def test_zonal_wind_and_sector():
    assert thermo.zonal_wind(np.array([10.0]), np.array([270.0]))[0] == pytest.approx(10.0)  # batıdan
    assert thermo.zonal_wind(np.array([10.0]), np.array([90.0]))[0] == pytest.approx(-10.0)  # doğudan
    assert thermo.in_sector(np.array([350.0, 30.0, 180.0]), (330.0, 80.0)).tolist() == [True, True, False]
    assert thermo.compass_tr(45) == "KD" and thermo.compass_tr(225) == "GB"


def test_parse_cpc_ascii():
    txt = " 2024 12  1  -1.234\n 2024 12  2 0.5E+00\nheader junk\n 2024 12  3 -999.9\n"
    s = teleconnections.parse_ymd_series(txt)
    assert s == [(date(2024, 12, 1), -1.234), (date(2024, 12, 2), 0.5)]


def test_parse_gefs_csv():
    txt = "date,mem1,mem2,ensmean\n2024-12-05,-1.0,-2.0,-1.5\n2024-12-06,0.0,1.0,0.5\n"
    fc = teleconnections.parse_gefs_csv(txt)
    assert fc["dates"] == [date(2024, 12, 5), date(2024, 12, 6)]
    assert fc["mean"] == [-1.5, 0.5]


def test_rmm_parse_and_phase():
    txt = "RMM values\nyear month day RMM1 RMM2 phase amplitude\n 2024 12 1 -1.0 -0.5 1 1.118 Final\n 2024 12 2 1.E36 1.E36 999 1.E36 Missing\n"
    r = mjo.parse_rmm(txt)
    assert len(r) == 1 and r[0]["phase"] == 1
    assert mjo.phase_from_rmm(-1.0, -0.5) == 1
    assert mjo.phase_from_rmm(0.5, 1.0) == 6
    assert mjo.phase_from_rmm(-1.0, 0.5) == 8
    ext = mjo.extrapolate(r[0], 10)
    assert ext[-1]["amp"] < r[0]["amp"] and ext[-1]["phase"] in (1, 2, 3)


def test_vortex_climatology_interp():
    m, sd = stratosphere.climatology(date(2025, 1, 15))
    from havadrm.analysis import ssw
    assert m == ssw.normal(date(2025, 1, 15))                    # her bölüm aynı ölçülmüş normali söyler
    m2, _ = stratosphere.climatology(date(2025, 1, 1))
    assert m2 > m                                               # vorteks yılbaşında ocak ortasından güçlüdür


def test_parse_members():
    hourly = {"time": ["2025-01-01T00:00", "2025-01-01T01:00"],
              "temperature_2m": [1.0, 2.0], "temperature_2m_member01": [3.0, None]}
    times, arr = ensemble.parse_members(hourly)
    assert arr["temperature_2m"].shape == (2, 2)
    assert np.isnan(arr["temperature_2m"][1, 1])


def _synthetic_point(cold: bool, n_members=10, days=3):
    t0 = datetime(2025, 1, 10)
    times = [t0 + timedelta(hours=h) for h in range(24 * days)]
    H = len(times)
    shape = (n_members, H)
    t850 = np.full(shape, -8.0 if cold else 4.0)
    return times, {
        "temperature_2m": np.full(shape, 0.0 if cold else 9.0),
        "dew_point_2m": np.full(shape, -1.0 if cold else 6.0),
        "precipitation": np.full(shape, 0.3),
        "snowfall": np.full(shape, 0.3 if cold else 0.0),
        "temperature_850hPa": t850,
        "wind_speed_850hPa": np.full(shape, 10.0),
        "wind_direction_850hPa": np.full(shape, 40.0 if cold else 220.0),
        "geopotential_height_500hPa": np.full(shape, 5400.0),
    }


@pytest.mark.parametrize("cold", [True, False])
def test_snow_model_daily(cold):
    pts = {}
    for k in ("merkez", "catalca", "sile", "anadolu"):
        times, data = _synthetic_point(cold)
        pts[k] = {"times": times, "data": data}
    out = snow.model_daily(pts, sst=10.0)
    rec = out[date(2025, 1, 10)]
    if cold:
        assert rec["p_snow"] == 1.0 and rec["p_cold"] == 1.0 and rec["p_sea_effect"] == 1.0
    else:
        assert rec["p_snow"] == 0.0 and rec["p_cold"] == 0.0


def _fake_clim():
    snow_days = {}
    d = date(1991, 1, 1)
    rng = np.random.default_rng(1)
    while d <= date(2020, 12, 31):
        p = 0.12 if d.month in (1, 2) else (0.05 if d.month in (12, 3) else 0.0)
        snow_days[d] = bool(rng.random() < p)
        d += timedelta(days=1)
    return Climatology(snow_days)


def test_climatology_and_regime():
    clim = _fake_clim()
    assert clim.base_rate(date(2025, 1, 20)) > clim.base_rate(date(2025, 12, 1)) > clim.base_rate(date(2025, 7, 1))
    # AO serisi: kar olan günlerde negatif → negatif kutuda çarpan > 1 olmalı
    ao = [(d, -2.0 if s else 1.0) for d, s in clim.snow.items()]
    lifts = clim.index_lifts(ao)
    assert lifts[0]["lift"] > 2 and lifts[3]["lift"] < 1
    today = date.today()
    tele = {"ao": {"observed": [(today - timedelta(days=1), -2.0)] + ao, "forecast": None},
            "nao": {"observed": [(today - timedelta(days=1), -2.0)] + ao, "forecast": None}}
    tele["ao"]["observed"].sort()
    tele["nao"]["observed"].sort()
    v, src = index_value(tele["ao"], today + timedelta(days=10))
    assert src == "sönümlenen persistans" and -2.0 < v < 0
    rm = RegimeModel(clim, tele, [], [])
    pr = rm.prior(today + timedelta(days=1))
    assert pr["lift"] > 1.5


def test_tibaldi_molteni():
    from havadrm.analysis import blocking
    t0 = datetime(2025, 1, 1)
    times = [t0 + timedelta(hours=h) for h in range(48)]
    n = 4
    data = {}
    for p in blocking.GRID:
        # yalnız 20 ve 30°D bloklu (komşu iki boylam) → sektör bloklu
        blocked = p.lon in (20.0, 30.0)
        z = {40.0: 5600.0, 60.0: 5650.0 if blocked else 5400.0, 80.0: 5300.0 if blocked else 5200.0}[p.lat]
        data[p.key] = {"times": times, "data": {blocking.VAR: np.full((n, 48), z)}}
    out = blocking.daily_blocking(data)
    rec = out[date(2025, 1, 1)]
    assert rec["p_block"] == 1.0 and rec["p_lon"][20] == 1.0 and rec["p_lon"][50] == 0.0
    # tek boylam bloklu → sektör bloklu sayılmaz
    for p in blocking.GRID:
        if p.lon == 30.0:
            z = {40.0: 5600.0, 60.0: 5400.0, 80.0: 5200.0}[p.lat]
            data[p.key]["data"][blocking.VAR] = np.full((n, 48), z)
    assert blocking.daily_blocking(data)[date(2025, 1, 1)]["p_block"] == 0.0


def test_vortex_moments_split_and_displacement():
    from havadrm.analysis import polar
    lat = np.array(polar.LATS)[:, None]
    lon = np.deg2rad(np.array(polar.LONS))[None, :]
    base = 29000.0 + 40.0 * (90.0 - lat) + 0 * lon
    # kutupta ortalanmış vorteks
    m = polar.moments(base[None])
    assert m["clat"][0] > 80 and m["u60"][0] > 0
    # merkezi 62°K 40°D'ye kaymış vorteks: Z, kayık merkezden açısal uzaklıkla artar
    la, lo = np.deg2rad(lat), lon
    c_la, c_lo = np.deg2rad(62.0), np.deg2rad(40.0)
    dist = np.rad2deg(np.arccos(np.clip(np.sin(la) * np.sin(c_la) + np.cos(la) * np.cos(c_la) * np.cos(lo - c_lo), -1, 1)))
    disp = 29000.0 + 40.0 * dist
    m = polar.moments(disp[None])
    assert m["clat"][0] < polar.DISPLACE_LAT and m["a1"][0] > m["a2"][0]
    assert polar.lon_sector(m["clon"][0]) == "Avrupa / Batı Rusya"
    # dalga-2: iki lob → yüksek en/boy oranı
    split = 29000.0 + 40.0 * np.abs(90.0 - lat) * 0.2 - 600.0 * np.cos(2 * lon) * np.exp(-((lat - 65) / 10) ** 2)
    m = polar.moments(split[None])
    assert m["ar"][0] > polar.SPLIT_AR and m["a2"][0] > m["a1"][0]


def test_commentary_no_window():
    from havadrm.analysis import commentary
    today = date.today()
    days = [{"date": (today + timedelta(days=i)).isoformat(), "lead": i, "p": 0.02, "base": 0.08, "lift": 0.9,
             "ens": {"p_cold": 0.0, "t850_min_mean": 4.0, "p_precip": 0.3}, "block": {"p_block": 0.0},
             "outbreak": {"p_gate": 0.0, "p_reach": 0.0, "p_turkey_cold": 0.0}} for i in range(36)]
    c = commentary.build({"days": days, "signals": []})
    assert not c["windows"]
    assert "potansiyeli görmüyorum" in c["verdict"]


# --- denetimde bulunan hatalar -------------------------------------------------

def _days(p, base, n=20, ens=True):
    e = {"p_cold": 0.27, "p_precip": 0.5, "p_sea_effect": 0.3, "t850_min_mean": -3.0} if ens else None
    o = {"p_gate": 0.12, "p_reach": 0.1, "p_turkey_cold": 0.2, "p_siberian": 0.0, "p_ne": 0.1, "p_nw": 0.05,
         "kirim_t850": -4.0, "balkan_t850": -2.0, "sh_west": 1027.0} if ens else None
    return [{"date": (date(2027, 1, 5) + timedelta(days=i)).isoformat(), "lead": i, "p": p, "base": base, "lift": 1.0,
             "ens": e, "outbreak": o, "block": {"p_block": 0.13, "p_lon": {30: 0.1, 40: 0.2}} if ens else None} for i in range(n)]


def test_normal_january_is_not_a_window():
    from havadrm.analysis import commentary
    out = commentary.build({"days": _days(0.12, 0.12), "signals": []})
    assert out["windows"] == [] and "görmüyorum" in out["verdict"]
    out = commentary.build({"days": _days(0.30, 0.12), "signals": []})
    assert out["windows"] and "normali %12" in out["windows"][0]["text"]


def test_missing_data_is_not_zero():
    from havadrm.analysis import commentary
    days = _days(0.12, 0.12)
    full = commentary.components(days)[-1]["index"]
    for d in days[10:]:
        d["ens"] = d["outbreak"] = d["block"] = None
    c = commentary.components(days)
    assert abs(c[-1]["index"] - full) < 10 and not c[-1]["has_model"]
    days = _days(0.5, 0.12, ens=False)
    assert commentary.build({"days": days, "signals": []})["windows"] == []


def test_recovered_reversal_is_not_ssw(monkeypatch):
    from havadrm.analysis import regime
    t = date(2026, 12, 22)
    monkeypatch.setattr(regime, "today_local", lambda: t)
    mk = lambda u: [{"date": t - timedelta(days=len(u) - 1 - i), "u": x, "clim": 30.0, "clim_sd": 12.0, "forecast": False}
                    for i, x in enumerate(u)]
    v = regime.vortex_summary(mk([2, -3, 10, 30, 52]))
    assert v["ssw_dates"] == [] and v["state"] == "güçlü vorteks" and v["recovered"]
    assert regime.vortex_summary(mk([20, 5, -3, -5, 4]))["ssw_dates"]


def test_old_cache_is_refused(tmp_path, monkeypatch):
    import os, time
    import httpx, pytest
    from havadrm import net
    monkeypatch.setattr(net, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(net.time, "sleep", lambda s: None)
    url = "https://example.test/x"
    f = net._cache_path(url + "?{}", "txt")
    f.write_text("eski")
    def boom(*a, **k):
        raise httpx.ConnectError("yok")
    monkeypatch.setattr(net.httpx, "get", boom)
    os.utime(f, (time.time() - 5 * 3600,) * 2)
    net.STALE.clear()
    assert net.fetch_text(url) == "eski" and net.STALE[0][0] == "example.test"
    os.utime(f, (time.time() - 5 * 86400,) * 2)
    with pytest.raises(net.FetchError):
        net.fetch_text(url)


# --- radar ----------------------------------------------------------------------

def _moving(n=15, kmh=(-42.4, -42.4)):
    from scipy import ndimage as ndi
    from havadrm.sources.mgm_radar import IN_RANGE, KM_PER_PX
    g = ndi.gaussian_filter(np.random.default_rng(1).normal(size=(1100, 1100)), 12)
    g = np.clip((g / g.std() - 0.8) * 18, 0, 45)
    k = 0.1 / KM_PER_PX
    return np.array([ndi.shift(g, (-kmh[1] * k * i, kmh[0] * k * i), order=1)[190:910, 190:910] * IN_RANGE for i in range(n)])


def test_radar_motion_and_skill():
    from havadrm.analysis import nowcast
    st = _moving(11)
    mv = nowcast.motion(st)
    assert mv["source"] == "radar"
    assert abs(mv["u"][360, 360] + 42.4) < 4 and abs(mv["v"][360, 360] + 42.4) < 4
    r = nowcast.rain_rate(st[-6])
    ob = nowcast.rain_rate(st[-1])
    assert nowcast.csi(nowcast.advect(r, nowcast.motion(st[:-5]), 30), ob) > 0.8 > nowcast.csi(r, ob)


def test_radar_decode_colours_and_geometry():
    from havadrm.sources import mgm_radar as R
    rgb = np.zeros((720, 880, 3), np.uint8)
    rgb[:, :720] = (148, 201, 255)
    rgb[300:330, 400:430] = (0, 187, 39)     # ≈ 28 dBZ yeşil
    rgb[400:430, 300:330] = (255, 255, 222)  # kara: yankı değil
    z = R.decode(rgb)
    assert 20 < z[315, 415] < 34 and z[415, 315] == 0 and z[100, 360] == 0
    x, y = R.to_xy(41.01, 28.98)             # görüntüde "IST" işareti ≈ (408, 397)
    assert abs(x - 409) < 5 and abs(y - 397) < 5


def test_hourly_blend_prefers_radar_then_model():
    from datetime import datetime, timezone
    from havadrm.analysis import hourly
    now = datetime(2027, 1, 5, 12, 0, tzinfo=timezone.utc)
    rec = lambda mm, t: {"mm": mm, "t": t, "td": t - 0.5, "t850": -9.0, "ws": 5, "wd": 30, "ws700": 10, "wd700": 0, "ws850": 9, "wd850": 200}
    m = {"A": {now + timedelta(hours=i): rec(1.0 if i >= 5 else 0.0, -1.0) for i in range(12)}}
    nc = [{"m": k, "r": 2.0, "p": 1.0} for k in range(0, 181, 10)]
    rows = hourly.build(m, now, nc, now, 12)
    assert rows[0]["src"] == "radar" and rows[0]["kind"] == "kar" and rows[0]["mm"] > 0.9
    pay = [hourly.radar_payi(k) for k in (0, 30, 60, 120, 180)]
    assert pay == sorted(pay, reverse=True) and pay[0] > 0.7 and pay[-1] < 0.42      # radar yakında baskın, uzakta model
    assert rows[3]["kind"] == "yok" and rows[6]["kind"] == "kar" and rows[6]["src"] == "model"
    u, v = hourly.steering(m, now)
    assert v < 0 and abs(u) < 1e-6           # kuzeyden esen rüzgar güneye taşır


def test_watch_focus_order():
    from havadrm.analysis import watch
    w = watch.build({"days": _days(0.12, 0.12), "sst": {"sst": 9.0}, "commentary": {"windows": []}})
    assert w["focus"] == "blok" and "bloğu" in w["text"]
    assert all(s["state"] in watch.STATES for s in w["steps"])


# --- potansiyel tarih, sistem deseni, gecikmeli etkiler --------------------------

def test_candidate_always_present():
    from havadrm.analysis import commentary
    days = _days(0.05, 0.12, n=36)
    days[20]["p"] = days[21]["p"] = 0.10
    out = commentary.build({"days": days, "signals": []})
    a = out["aday"]
    assert out["windows"] == [] and a["start"] <= days[20]["date"] <= a["end"]
    assert a["strength"] == "düşük" and a["why"] and a["need"] and a["confidence"] == "düşük"
    assert a["hafta"] and date.fromisoformat(a["start"]).weekday() == 0 and "haftası" in a["range"]   # 15. günden sonra gün yok
    days[18]["p"] = days[19]["p"] = 0.6                   # uzak ve güçlü görünse de pencere sayılmaz
    assert commentary.build({"days": days, "signals": []})["windows"] == []
    # model verisi hiç yoksa da bir tarih verilir
    assert commentary.build({"days": _days(0.1, 0.1, ens=False), "signals": []})["aday"]
    # pencere varsa aday penceredir
    days[8]["p"] = days[9]["p"] = days[10]["p"] = 0.6
    out = commentary.build({"days": days, "signals": []})
    assert out["aday"]["strength"] == "güçlü" and out["aday"]["peak"] in (days[8]["date"], days[9]["date"], days[10]["date"])


def _system_pts(shift, n_days=6, members=4):
    from havadrm.analysis import systems
    c = systems.coefficients()
    t0 = datetime(2027, 1, 10)
    times = [t0 + timedelta(hours=6 * i) for i in range(4 * n_days)]
    base = {"z": 5400.0, "t": -3.0, "p": 1018.0}
    pts = {p.key: {"times": times, "data": {systems.FIELD_VAR[f]: np.full((members, len(times)), base[f]) for f in base}}
           for p in systems.grid()}
    # göstergeleri tam klimatolojiye oturtacak kaydırma yerine soğuk/oluk farkını sına
    for la, lo in ((40, 20), (40, 30)):
        pts[f"d{la}_{lo}"]["data"]["geopotential_height_500hPa"] += -shift * c["daily"]["index"]["oluk"]["sd"]
    for la, lo in ((45, 20), (45, 30)):
        pts[f"d{la}_{lo}"]["data"]["temperature_850hPa"] += -shift * c["daily"]["index"]["balkan"]["sd"]
    return systems.analyse(pts)


def test_trough_and_cold_raise_pattern_probability():
    warm, cold = _system_pts(-1.5), _system_pts(2.5)
    d = date(2027, 1, 12)
    assert cold[d]["p_pattern"] > 3 * warm[d]["p_pattern"] and cold[d]["p_trough"] >= warm[d]["p_trough"]


def test_weekly_neutral_equals_normal_and_missing_week_dropped():
    from havadrm.analysis import systems
    rec = lambda v: {"pressure_msl_anomaly": [0.0, v], "temperature_2m_anomaly": [0.0, v]}
    data = {p.key: rec(None) for p in systems.week_grid()} | {"merkez": rec(None)}
    w = systems.weekly({"weeks": [date(2027, 1, 11), date(2027, 1, 18)], "data": data})
    assert len(w) == 1 and w[0]["p"] < w[0]["base"]      # 1. hafta, desen nötr: belirsizlik az, normalin altında
    w5 = systems.weekly({"weeks": [date(2027, 1, 11)] * 6, "data": {k: {a: [0.0] * 6 for a in v} for k, v in data.items()}},
                        today=date(2026, 12, 7))
    assert abs(w5[-1]["p"] - w5[-1]["base"]) < 0.04      # uzak hafta, sinyal yok: normale döner
    assert systems.week_factor(w, date(2027, 3, 1)) == 1.0


def test_gefs_drift_removed_only_for_gefs():
    from havadrm.analysis import systems
    pts = {p.key: {"times": [datetime(2027, 1, 10) + timedelta(hours=6 * i) for i in range(24)],
                   "data": {v: np.random.default_rng(0).normal(m, s, (20, 24)) for v, m, s in
                            (("geopotential_height_500hPa", 5400, 60), ("temperature_850hPa", -3, 4), ("pressure_msl", 1018, 6))}}
           for p in systems.grid()}
    d, t = date(2027, 1, 13), date(2026, 12, 23)
    raw, ec, gf = (systems.analyse(pts, m, t)[d] for m in (None, "ecmwf_ifs025", "gfs05"))
    assert raw == ec and gf["p_pattern"] < raw["p_pattern"] and gf["p_cold"] <= raw["p_cold"]


def test_far_week_uses_ec46_and_weight_drops():
    from havadrm.analysis import commentary
    from havadrm.report import ensemble_weight
    days = _days(0.02, 0.12, n=36)
    s = date.fromisoformat(days[20]["date"])
    s -= timedelta(days=s.weekday())
    for d in days:
        d["p"] = 0.2 if s.isoformat() <= d["date"] <= (s + timedelta(days=6)).isoformat() else d["p"]
    wk = {"start": s.isoformat(), "end": (s + timedelta(days=6)).isoformat(), "p": 0.55, "base": 0.35}
    a = commentary.build({"days": days, "signals": [], "weeks": [wk]})["aday"]
    assert a["start"] == wk["start"] and a["hp"] == 0.55 and a["strength"] == "hafif" and "%55" in a["why"][0]
    days[20]["system"] = {"p_trough": 0.5, "p_cold": 0.05}
    L = commentary.build({"days": days, "signals": [], "weeks": [wk]})["haftalar"]
    h = next(x for x in L if x["start"] == wk["start"])
    assert h["one_cikan"] and sum(x["one_cikan"] for x in L) == 1 and h["takip"] == "yüksek"
    assert [x["d"] for x in h["desen"]][:2] == ["+", "−"] and h["izle"][0]["ne"].startswith("Bu hafta 15 günlük")
    w = [ensemble_weight(i) for i in range(36)]
    assert w[0] == w[1] == 0.97 and 0.6 < w[13] < 0.7 and w[16] == w[35] == 0.10 and w == sorted(w, reverse=True)


def test_vortex_slowdown_starts_calendar():
    from havadrm.analysis import lagged
    t = date(2026, 12, 22)
    mk = lambda f: [{"date": t + timedelta(days=i), "u": f(i), "clim": 30.0, "clim_sd": 12.0, "forecast": i > 0} for i in range(-30, 16)]
    assert lagged.detect(t, mk(lambda i: 45.0), [], {}) == []
    s = lagged.detect(t, mk(lambda i: 45.0 if i < -10 else 5.0), [], {})
    assert s[0]["key"] == "vorteks" and s[0]["effects"][-1]["dir"] == "−"
    start = date.fromisoformat(s[0]["date"])
    assert s[0]["effects"][-1]["start"] == (start + timedelta(days=20)).isoformat()
    assert lagged.factor(s, start + timedelta(days=25)) == 1.0
    rmm = [{"date": t - timedelta(days=k), "phase": 7, "amp": 1.5} for k in range(8, 3, -1)]
    m = lagged.detect(t, [], rmm, {})
    assert m[0]["key"] == "mjo78" and lagged.factor(m, t + timedelta(days=20)) == 1.0


# --- karne ve bildirim ------------------------------------------------------------

def _hist(gen, start, peak, end, p, series=None):
    return {"date": gen[:10], "generated": gen, "aday": {"start": start, "end": end, "peak": peak, "p": p, "base": 0.11},
            "p": {peak: p, **(series or {})}, "base": {}}


def test_alert_only_on_real_change(tmp_path):
    import json
    from havadrm.analysis import karne
    old = _hist("2026-12-23T08:45+03:00", "2027-01-08", "2027-01-10", "2027-01-12", 0.12, {"2027-01-20": 0.10})
    # kar artışı uzak günde ancak iki güncel aileyle haberdir; başlangıcı bilinmeyen GEM ve aynı ailenin AIFS'i ikinci aile sayılmaz
    def iki(h, gun, *modeller, an="2026-12-24T00:00+00:00"):
        return h | {"base": {gun: .10}, "mod": {m: {gun: .30} for m in modeller}, "kosu_an": {m: None if m == "GEM GEPS" else an for m in modeller}}
    mk = lambda p, peak="2027-01-10", **k: iki(_hist("2026-12-24T08:45+03:00", peak, peak, peak, p, k), peak, "ECMWF IFS ENS", "NCEP GEFS")
    f = tmp_path / "h.txt"
    f.write_text('başlık satırı\n' + json.dumps({"id": "2026-12-23", "data": old, "version": 1}) + "\n")
    h = karne.read_history(str(f))
    assert len(h) == 1
    assert karne.alert(mk(0.12), h) is None and karne.alert(mk(0.18, "2027-01-20"), h) is None
    assert "güçlendi" in karne.alert(mk(0.35), h) and "arttı" in karne.alert(mk(0.24), h)
    strong = [_hist("2026-12-23T08:45+03:00", "2027-01-08", "2027-01-10", "2027-01-12", 0.40)]
    assert karne.alert(mk(0.42), strong) is None          # zaten bildirilmişti
    weak = _hist("2026-12-24T08:45+03:00", "2027-01-20", "2027-01-20", "2027-01-20", 0.12, {"2027-01-10": 0.08})
    assert "zayıfladı" in karne.alert(weak, strong)
    assert karne.alert(mk(0.12), []) is None
    tek = lambda *m, **k: iki(_hist("2026-12-24T08:45+03:00", *["2027-01-10"] * 3, 0.35, {}), "2027-01-10", *m, **k)
    for m in (("NCEP GEFS",), ("ECMWF IFS ENS", "ECMWF AIFS ENS"), ("NCEP GEFS", "GEM GEPS")):
        assert karne.alert(tek(*m), h) is None
    assert karne.alert(tek("ECMWF IFS ENS", "NCEP GEFS", an="2026-12-20T00:00+00:00"), h) is None                       # eski koşular
    yarin = lambda x: x | {"date": "2026-12-25", "generated": "2026-12-25T08:45+03:00", "kosu_an": {m: "2026-12-25T00:00+00:00" for m in x["mod"]}}
    assert "güçlendi" in karne.alert(yarin(mk(0.36)), [tek("NCEP GEFS")])                                              # ikinci aile ertesi gün katıldı: haber kaçmaz
    assert karne.alert(yarin(mk(0.36)), [mk(0.35)]) is None
    guclu = iki(strong[0], "2027-01-10", "ECMWF IFS ENS", "NCEP GEFS", an="2026-12-23T00:00+00:00")
    assert karne.alert(weak | {"mod": {"NCEP GEFS": {"2027-01-10": .08}}, "kosu_an": {}}, [guclu]) is None               # model alınamadığı için düştü: zayıflama değil


def test_observed_drops_incomplete_days(monkeypatch):
    from havadrm.analysis import karne
    loc = lambda p, v, b="cm": {"latitude": p.lat, "longitude": p.lon, "utc_offset_seconds": 10800, "daily_units": {"snowfall_sum": b},
                                "daily": {"time": ["2026-12-20", "2026-12-21"], "snowfall_sum": v}}
    V = [[0.0, 0.0], [2.13, None], [0.0, 0.0], [0.0, 0.0]]
    monkeypatch.setattr(karne, "_archive", lambda t: (_ for _ in ()).throw(karne.FetchError("yok")))
    monkeypatch.setattr(karne, "fetch_json", lambda *a, **k: [loc(p, v) for p, v in zip(karne.POINTS, V)])
    assert karne.observed(date(2026, 12, 23))["days"] == {"2026-12-20": 2.1}
    monkeypatch.setattr(karne, "fetch_json", lambda *a, **k: [loc(p, v, "inch") for p, v in zip(karne.POINTS, V)])
    with pytest.raises(karne.FetchError):
        karne.observed(date(2026, 12, 23))


# --- ham model arşivi --------------------------------------------------------------

def test_archive_plan_uses_newest_run_and_whole_accumulations():
    from datetime import timezone
    from havadrm.sources import arsiv
    U = lambda d, h: datetime(2026, 12, d, h, tzinfo=timezone.utc)
    pl = arsiv.plan("ecmwf_ifs025", [(U(22, 12), 360), (U(22, 0), 360), (U(21, 12), 360)], U(22, 0), U(23, 0))
    # 7A.2: bir İstanbul gününün saatleri tek koşudan. 22 Aralık'ı (21Z'ye kadar) baştan veren koşu 00Z'dir; 12Z koşusu ertesi günden başlar
    ana = {(t, r) for t, r, *_ in pl["t850"]}
    assert {r for t, r in ana if t < U(22, 18)} == {U(22, 0)} and (U(23, 0), U(22, 12)) in ana
    assert all(r <= t - timedelta(hours=dt) for t, r, _, dt in pl["tp"])      # birikim tek koşunun içinde kalır


def test_archive_output_matches_api_shape(monkeypatch):
    from havadrm.config import POINTS
    from havadrm.sources import arsiv, ensemble
    a, b = arsiv._window(3, "Europe/Istanbul")
    t0 = a.timestamp() / 3600 - 3
    n = len(arsiv.all_points())
    t = t0 + 6 * np.arange(14)
    one = lambda v: (t, np.full(14, 6), np.full((25, 14, n), v, "float32"))
    c = {"t850": one(263.15), "u850": one(0.0), "v850": one(-10.0), "t2": one(273.15), "rh": one(100.0), "tp": one(6.0), "cs": one(1.0)}
    monkeypatch.setattr(arsiv, "cube", lambda m: c)
    r = ensemble.load("gfs05", points=POINTS, forecast_days=3)["merkez"]
    # 7A.2: yağış damgadan önceki saatindir; üç tam gün için son günün 24.00 damgası da verilir
    assert len(r["times"]) == 73 and r["times"][0].hour == 0 == r["times"][-1].hour
    d = {k: v[0] for k, v in r["data"].items()}
    assert np.allclose(d["temperature_850hPa"], -10, atol=1e-3) and np.allclose(d["precipitation"], 1.0)
    assert np.allclose(d["snowfall"], 0.7) and np.allclose(d["wind_direction_850hPa"] % 360, 0, atol=1e-3)
    assert np.allclose(d["dew_point_2m"], d["temperature_2m"], atol=1e-6)


def test_o320_grid():
    from havadrm.sources import om
    lat, nlon, first = om._o320()
    assert nlon.sum() == 421120 and lat[0] > 89.7 and abs(lat[0] + lat[-1]) < 1e-9 and om.o320_index(90, 0) == 0


# --- haftalık anomali haritası -------------------------------------------------------------
def _anomali_alan(anomali, **bump):
    """Üye sayısı 20 olan, istenen göstergelerde ±2 sd sapmalı yapay anomali."""
    c = anomali._const()
    sd = dict(zip(c["sd_ad"].tolist(), c["sd"].tolist()))
    an = {f: [{"gfs05": np.zeros((20, *anomali.SHAPE))}] for f in anomali.FIELDS}
    for k, v in bump.items():
        f, terms, _ = anomali.BOX[k]
        for sign, box in terms:
            an[f][0]["gfs05"] += sign * v * sd[k] * (anomali.box_weight(anomali.LATS, anomali.LONS, box) > 0)
    return an


def test_soguk_yon_bolgeyi_ve_yolu_bulur():
    from havadrm.analysis import anomali as an, soguk_yon as sy
    g = [date(2027, 1, 11) + timedelta(days=i) for i in range(7)]
    n = {f: an.normal(f, g).mean(axis=0) for f in an.FIELDS}
    la, lo = an.LATS[:, None], (an.LONS[None, :] + 180) % 360 - 180
    tepe = lambda a, b, s: np.exp(-(((la - a) / s) ** 2 + ((lo - b) * np.cos(np.radians(a)) / s) ** 2))
    t, p = np.zeros((2, 20, *an.SHAPE))
    t[:12] -= 9 * tepe(46, 27, 11)                          # 12 üyede Balkanlar soğuk, Rusya'nın batısında yüksek, Ege'de alçak basınç
    p[:12] += 24 * tepe(58, 22, 11) - 24 * tepe(36, 30, 9)
    r = sy.hafta({"gfs05": t}, {"gfs05": p}, n["t850"], n["msl"], 21)
    assert r["n"] == 20 and r["b"][0][0] == 12 and r["b"][0][2] >= sy.YONELIYOR and r["b"][7][0] == 0
    assert 0 in [k for k, _ in r["ok"]] and 7 not in [k for k, _ in r["ok"]]
    assert not any(yol for _, yol in r["ok"])                    # 17. günden sonra ok çizilmez
    bos = sy.hafta({"gfs05": t * 0}, {"gfs05": p * 0}, n["t850"], n["msl"], 21)
    assert not bos["ok"] and all(b[0] == 0 for b in bos["b"])


def test_anomali_haftalari_pazartesi_baslar():
    from havadrm.analysis import anomali
    w = anomali.weeks(date(2026, 12, 23))                  # Çarşamba: kalan 5 gün + 4 tam hafta
    assert w[0] == (date(2026, 12, 23), date(2026, 12, 27)) and len(w) == 5
    assert all(a.weekday() == 0 and (b - a).days == 6 for a, b in w[1:])
    assert anomali.weeks(date(2026, 12, 26))[0][0] == date(2026, 12, 28)   # 2 günlük kalıntı sayılmaz


def test_anomali_haftalik_ortalama_ve_eksik():
    from havadrm.analysis import anomali
    t0 = datetime(2026, 12, 28, tzinfo=timezone.utc).timestamp() / 3600
    t = np.array([t0 + 12 * i for i in range(12)])         # 6 gün
    wk = [(date(2026, 12, 28), date(2027, 1, 3)), (date(2027, 1, 4), date(2027, 1, 10))]
    r = anomali.member_weeks(t, lambda j: np.full((2, 3), float(j)), wk)
    assert len(r[0][0]) == 6 and np.allclose(r[0][1], 5.5) and r[1] is None
    m = anomali.member_weeks(t, lambda j: np.full((2, 3), float(j)), wk, en_az=True)
    assert len(m[0][0]) == 6 and np.allclose(m[0][1], 0.5)                       # ilk günün ortalaması


def test_kar_sogugu_haftanin_en_soguk_gunune_bakar():
    import base64
    from havadrm.analysis import anomali
    today = date(2026, 12, 28)
    wk = anomali.weeks(today)
    g = [[a + timedelta(days=i) for i in range(7)] for a, _ in wk]
    an = {f: [{"gfs05": np.random.default_rng(3).normal(0, 1, (20, *anomali.SHAPE))} for _ in wk] for f in anomali.FIELDS}
    n, olagan = anomali.en_soguk(g[0])
    assert 0.1 < olagan < 0.35 and -5 < (n - anomali.normal("t850", g[0]).mean(axis=0))[20, 12] < -2.5       # Aralık–Ocak, 40K 30D
    an["tmin"] = [{"gfs05": np.repeat(anomali.en_soguk(x)[0][None], 20, 0)} for x in g]
    an["tmin"][0]["gfs05"][:14] = -10.0                     # 14 üyede bir gün −10°; haftalık ortalama normaline yakın
    an["model_gun"] = [{"gfs05": x} for x in g]
    d = anomali.document(an, wk, {}, today)["weeks"]
    assert d[0]["soguk"] == {"p": 0.7, "olagan": round(olagan, 3), "uye": 20, "gun": [7, 7]} and d[1]["soguk"]["p"] == 0
    assert "tmin" in d[0]["alan"] and [w["erken"] for w in d] == [False, False, True, True, True][:len(d)] and "tmin" not in d[-1]["alan"]
    assert all(("kar8" in w) == (w["erken"] and "soguk" in w) for w in d)
    assert "eg" not in d[0] and all(set(w["eg"]["biz"]) == {"biz_t", "biz_z", "avrupa"} for w in d if w["erken"])
    t = [np.frombuffer(base64.b64decode(w["alan"]["tmin"]["t10"]), "<i2").reshape(37, 144)[20, 12] / 10 for w in d[:2]]
    assert t[0] == -10 and abs(t[1] - anomali.en_soguk(g[1])[0][20, 12]) < 0.06      # ortanca üye −10°; ikinci hafta o haftanın olağanında


def test_uzak_haftanin_dort_haritasi_tek_olcutle_boyanir():
    import base64
    from havadrm.analysis import anomali as an, egilim as eg
    la, lo = an.LATS[:, None], (an.LONS[None, :] + 180) % 360 - 180
    kutu = lambda g, k, b, d: ((la >= g) & (la <= k) & (lo >= b) & (lo <= d)) * 1.0
    A = {f: [{"gfs05": np.zeros((20, *an.SHAPE))}] for f in an.FIELDS}
    A["t850"][0]["gfs05"][:15] += 9 * kutu(35, 50, 10, 40)          # 15 üyede ılık, sırt ve Avrupa'da yüksek basınç
    A["z500"][0]["gfs05"][:15] += 200 * kutu(30, 50, 10, 40)
    A["msl"][0]["gfs05"][:15] += 15 * kutu(40, 60, -5, 35)
    r = eg.hafta(A, 0, 21)
    for k in ("biz_t", "biz_z", "avrupa"):
        assert r["biz"][k][:2] == [0, 0.0] and r["biz"][k][2] == 15 and r["biz"][k][3] >= eg.SIK
    u = np.frombuffer(base64.b64decode(r["t850"]["ust"]), "uint8").reshape(13, 72) / 50
    assert u[8, 6] >= eg.SIK and u[4, 40] == 0                      # 40K 30D boyanır, uzak yer boyanmaz


def test_yuvarlama_boyama_kararini_degistirmez():
    from havadrm.analysis import soguk_yon as sy
    assert sy.yuvarla(np.array([1.292, 1.30, 0.604, 0.60, 1.695]), 50).tolist() == [64, 65, 31, 30, 84]
    assert float(sy.yuvarla(1.296)) == 129 and float(sy.yuvarla(1.3)) == 130


def test_uzak_haftada_payda_alanin_kendi_modellerindendir():
    from havadrm.analysis import anomali as an, egilim as eg
    sifir = lambda n: np.zeros((n, *an.SHAPE))
    z = sifir(31)
    z[:9] += 200                                                     # sırt yalnız GEFS'te var; 850 hPa'yı iki model de veriyor
    tek = {"t850": [{"gfs05": sifir(31)}], "z500": [{"gfs05": z}], "msl": [{"gfs05": sifir(31)}]}
    cift = {**tek, "t850": [{"gfs05": sifir(31), "ecmwf_ifs025": sifir(50)}]}
    assert eg.hafta(tek, 0, 14)["z500"] == eg.hafta(cift, 0, 14)["z500"]
    assert eg.hafta(tek, 0, 14)["biz"]["biz_z"] == eg.hafta(cift, 0, 14)["biz"]["biz_z"]


def test_ayrisan_modellerin_araligi_uyeleri_kapsar():
    from havadrm.analysis import anomali
    alt, ust = anomali._yuzdelik({"a": np.full(31, -4.0), "b": np.full(50, 4.0)}, (10, 90))
    assert alt == -4 and ust == 4


def test_en_soguk_uc_gun_eksik_gunu_atlamaz():
    from havadrm.analysis import diyagram
    gun = lambda k: {"date": f"2027-01-{k:02d}", "lead": k, "p5": 0.4, "n5": 0.1, "pk": 0.0, "m": {}}
    assert diyagram.coldest([gun(4), gun(6), gun(8)], 1, 15) is None
    assert diyagram.coldest([gun(4), gun(6), gun(7), gun(8)], 1, 15)["start"] == "2027-01-06"


def test_anomali_yorumu_esiklere_dayanir():
    from havadrm.analysis import anomali
    az = {"lat": 40.0, "lon": -15.0, "hpa": 1030, "nlat": 35.0, "nlon": -17.5, "nhpa": 1023}
    kar = anomali.comment(_anomali_alan(anomali, turkiye=-2, soguk=-2, avrupa=2), 0, az, None)
    assert kar["yon"] == "lehine" and "uzanıyor" in kar["maddeler"][0]["t"] and kar["maddeler"][0]["p"] == 1
    assert "normalin altında" in kar["maddeler"][-1]["t"] and kar["maddeler"][-1]["z500_yon"] == kar["maddeler"][-1]["t850_yon"] == -1
    ilik = anomali.comment(_anomali_alan(anomali, turkiye=2, soguk=2, avrupa=-2), 0, az, None)
    assert ilik["yon"] == "aleyhine" and "uzanamıyor" in ilik["maddeler"][0]["t"]
    uzak = anomali.comment(_anomali_alan(anomali, turkiye=2, soguk=2, avrupa=-2), 0, az, None, vade=20)
    assert uzak["yon"] == "nötr" and "erken" in uzak["istanbul"] and uzak["ozet"].startswith("Eğilim")
    r = np.random.default_rng(1)                           # üyeler rastgele dağılınca güven düşük ve desen "zayıf"
    an = _anomali_alan(anomali)
    for f, s in (("z500", 100), ("msl", 8), ("t850", 4)):
        an[f][0]["gfs05"] = r.normal(0, s, (20, 1, 1)) + r.normal(0, s, (20, *anomali.SHAPE))
    z = anomali.comment(an, 0, az, None)
    assert z["guven"] == "düşük" and "zayıf bir eğilim" in z["guven_t"] and "seçilemiyor" in z["maddeler"][0]["t"]


def test_oluk_yazisi_haritanin_rengiyle_celismez():
    """Bölge ortalaması haritanın ilk renk sınırının (30 m) altındaysa metin "oluk altında" demez, sayıyı yazar."""
    from havadrm.analysis import anomali
    az = {"lat": 40.0, "lon": -15.0, "hpa": 1030, "nlat": 35.0, "nlon": -17.5, "nhpa": 1023}
    an = _anomali_alan(anomali, turkiye=-2)
    tam = float(anomali.index(anomali._mean(an["z500"][0]), "turkiye"))
    assert tam < -30 and "oluk altında" in anomali.comment(an, 0, az, None)["ozet"]
    an["z500"][0]["gfs05"][11:] *= -1                      # üyelerin 11'i oluk, 9'u sırt: ortalama −0,1 kat
    y = anomali.comment(an, 0, az, None)
    assert abs(tam * 0.1) < 30 and "biraz altında" in y["ozet"] and "oluk" not in y["ozet"] + y["istanbul"]
    assert f"bölge ortalaması −{abs(tam) * 0.1:.0f} m, haritada belirgin değil" in y["maddeler"][-1]["t"]


def test_azor_metni_haritadaki_guclu_merkezi_soyler():
    from havadrm.analysis import anomali
    la, lo = np.meshgrid(anomali.LATS, (anomali.LONS + 180) % 360 - 180, indexing="ij")
    tepe = lambda a, b, h: h * np.exp(-((la - a) ** 2 + (lo - b) ** 2) / 40)
    n = 1010 + tepe(35, -25, 12)
    az = anomali.azores(1010 + tepe(37.5, -25, 15) + tepe(40, -5, 19), n)
    assert (az["lat"], az["lon"], az["hpa"], az["dogu"]) == (37.5, -25.0, 1025, [40.0, -5.0, 1029])
    t = anomali.comment(_anomali_alan(anomali), 0, az, None)["maddeler"][0]["t"]
    assert "Azor Adaları çevresinde" in t and "İspanya üzerinde 1029 hPa ile daha güçlü ikinci bir merkez var, normal güçte" in t
    assert "dogu" not in anomali.azores(1010 + tepe(37.5, -25, 15), n)                 # tek merkez
    assert "dogu" not in anomali.azores(1010 + tepe(37.5, -20, 15) + tepe(40, -5, 9), n)   # ikincisi zayıf


def test_anomali_belgesi_sinirda_ve_dag_bos():
    import base64
    from havadrm import app_data
    from havadrm.analysis import anomali
    r = np.random.default_rng(2)
    wk = anomali.weeks(date(2026, 12, 23))
    an = {f: [{m: r.normal(0, s, (5, *anomali.SHAPE)) for m in ("ecmwf_ifs025", "gfs05")} for _ in wk]
          for f, s in (("z500", 100), ("msl", 8), ("t850", 4))}
    d = anomali.document(an, wk, {1: an["msl"][1]["gfs05"].mean(axis=0)})
    assert len(json.dumps(d, ensure_ascii=False).encode()) < app_data.LIMIT and len(d["weeks"]) == 5
    ny, nx = d["grid"]["ny"], d["grid"]["nx"]
    coz = lambda f, k, t: np.frombuffer(base64.b64decode(d["weeks"][0]["alan"][f][k]), t).reshape(ny, nx).astype(float)
    dag = anomali._const()["dag"][:49]
    p = coz("msl", "hpa10", "<u2") / 10
    assert ny == 49 and ((p == 0) == dag).all() and ((coz("t850", "d", "int8") == anomali.YOK) == dag).all()          # 30° G'ye kadar
    assert (np.unpackbits(np.frombuffer(base64.b64decode(d["dag"]), "u1"))[:ny * nx].reshape(ny, nx) == dag).all()    # uzak haftanın maskesi
    gun = [wk[0][0] + timedelta(days=k) for k in range((wk[0][1] - wk[0][0]).days + 1)]
    m = lambda f: (anomali.normal(f, gun).mean(axis=0) + np.mean([a.mean(axis=0) for a in an[f][0].values()], axis=0))[:49]
    assert np.abs(p - m("msl"))[~dag].max() < 0.051 and np.abs(coz("z500", "z1", "<i2") - m("z500")).max() <= 0.5     # çizilen mutlak alan, normal + sapma
    assert np.abs(coz("z500", "z1", "<i2") - anomali.normal("z500", gun).mean(axis=0)[:49] - coz("z500", "f1", "<i2")).max() <= 1.01   # renk ile çizgi aynı alandan
    t, k = coz("t850", "d", "int8"), d["weeks"][0]["alan"]["t850"]["k"]
    assert k <= 0.2 and np.abs(k * t - np.mean([a.mean(axis=0) for a in an["t850"][0].values()], axis=0)[:49])[~dag].max() <= k / 2 + 1e-9
    assert abs(d["weeks"][0]["ist850"]["ort"] - d["weeks"][0]["ist850"]["normal"]) < 6 and len(d["weeks"][0]["gelen"]["t"]) > 20
    assert d["weeks"][1]["ec46"] > 0.2 and d["weeks"][0]["ec46"] is None


def test_anomali_belgesi_en_uzun_takvimde_sigar():
    """Cuma günü altı hafta sığar (ikisi yakın): belge veritabanının sınırını aşmamalı."""
    from havadrm import app_data
    from havadrm.analysis import anomali
    today, r = date(2027, 1, 1), np.random.default_rng(4)
    wk = anomali.weeks(today)
    an = {f: [{"gfs05": r.normal(0, s, (6, *anomali.SHAPE))} for _ in wk] for f, s in (("z500", 100), ("msl", 8), ("t850", 4))}
    g = [[a + timedelta(days=k) for k in range((b - a).days + 1)] for a, b in wk]
    an["tmin"], an["model_gun"] = [{"gfs05": anomali.en_soguk(x)[0][None] + r.normal(0, 4, (6, *anomali.SHAPE))} for x in g], [{"gfs05": x} for x in g]
    d = anomali.document(an, wk, {}, today)
    assert len(wk) == 6 and [w["erken"] for w in d["weeks"]].count(False) == 2 and all("kar8" in w for w in d["weeks"][2:])
    assert len(json.dumps(d, ensure_ascii=False).encode()) < app_data.LIMIT


def test_anomali_merkezi_yamaci_saymaz():
    from havadrm.analysis import anomali
    la, lo = np.meshgrid(anomali.LATS, anomali.LONS, indexing="ij")
    x = (lo + 180) % 360 - 180
    a = 200 * np.exp(-((la - 60) / 25) ** 2 - ((x - 20) / 45) ** 2)
    m = anomali.centres(a, "z500")
    assert m == [[60.0, 20.0, 200.0]]


def test_harita_katmanlari_sirt_oluk_akis_ve_merkez():
    """Batıda sırt, 27° D'de oluk: eksenler yerinde, Türkiye'ye kuzeyden soğuk hava; düz akışta hiçbiri çizilmez."""
    from havadrm.analysis import akis, anomali
    la, lo = np.meshgrid(akis.LATS, (akis.LONS + 180) % 360 - 180, indexing="ij")
    tepe = lambda a, b, s=14: np.exp(-((lo - b) / s) ** 2 - ((la - a) / 16) ** 2)
    duz = 5500 - 8 * (la - 45)
    sap = 200 * tepe(50, 0) - 200 * tepe(48, 36)
    e = akis.eksenler(duz + sap, sap)
    assert {x["t"] for x in e} == {"sirt", "oluk"} and akis.eksenler(duz, 0 * duz) == []
    for ad, b in (("sirt", 0), ("oluk", 36)):
        p = next(x["p"] for x in e if x["t"] == ad)
        assert len(p) >= 5 and all(abs(q[1] - b) < 4 for q in p)
    msl = 1015 + 20 * tepe(48, 5) - 20 * tepe(45, 48)
    t = 10 - 0.6 * (la - 25)
    u, v = akis.ruzgar(msl, t)
    g = akis.gelen([(u[None], v[None])], u, v, t, t)
    assert g["yon"] in (0, 7) and g["c"] == -1 and g["pay"] == 1 and "kuzey" in akis.gelen_cumle(g) and "soğuk" in akis.gelen_cumle(g)
    dag = np.zeros_like(la, bool)
    m = akis.merkezler(msl, dag)
    assert {(x[3], abs(x[0] - 47) < 5) for x in m if abs(x[1] - 26) < 30} == {("Y", True), ("A", True)}
    assert all(akis._km(q, (39.5, 33)) > 900 for o in akis.oklar(u, v, t, dag) for q in o["p"])
    durgun = akis.gelen([(0 * u[None], 0 * v[None])], 0 * u, 0 * v, t, t)
    assert durgun["ad"] is None and "belirgin" in akis.gelen_cumle(durgun)


# --- topluluk diyagramları ----------------------------------------------------------

def _uye(today, ort, n=20, gun=16):
    ts = [datetime.combine(today, datetime.min.time()) + timedelta(hours=3 + 6 * i) for i in range(4 * gun)]
    t = np.stack([[ort(u, (x.date() - today).days) for x in ts] for u in range(n)]).astype(float)
    return ts, t, np.full_like(t, 2.0)


def test_diyagram_soguk_isareti_olaganla_kiyaslanir():
    from havadrm.analysis import diyagram
    t = date(2026, 12, 23)
    # 8–10. günlerde üyelerin yarısı −9°C, kalan zaman ve üyeler +4°C
    soguk = {"ecmwf": diyagram.daily(*_uye(t, lambda u, d: -9 if u < 10 and 8 <= d <= 10 else 4), t)}
    r = diyagram.shares(soguk, t)
    c = diyagram.comment(r, soguk, t)
    assert c["yakin"]["start"] == "2026-12-31" and c["yakin"]["durum"] == "güçlü" and "Güçlü" in c["baslik"]
    assert r[9]["p5"] == 0.5 and r[9]["pk"] == 0.5 and c["ayrisma"] == "2026-12-31"
    dn = diyagram.periods(r, soguk, t)
    assert dn[0]["start"] == "2026-12-23" and dn[-1]["end"] == r[-1]["date"] and any(x["pk"] == 0.5 and "%50" in x["t"] for x in dn)
    assert all((date.fromisoformat(b["start"]) - date.fromisoformat(a["end"])).days == 1 for a, b in zip(dn, dn[1:]))
    ilik = {"gem": diyagram.daily(*_uye(t, lambda u, d: 4), t)}
    c = diyagram.comment(diyagram.shares(ilik, t), ilik, t)
    assert c["yakin"]["durum"] == "yok" and c["ayrisma"] is None and c["uzak"] is None


def test_diyagram_saatlik_kayit_alti_saate_iner():
    from havadrm.analysis import diyagram
    ts = [datetime(2026, 12, 23) + timedelta(hours=i) for i in range(24)]
    rec = {"times": ts, "data": {"temperature_850hPa": np.arange(24.)[None], "precipitation": np.ones((1, 24))}}
    a, t, p = diyagram.six_hourly(rec)
    assert [x.hour for x in a] == [9, 15, 21] and t[0, 0] == 9 and p[0].tolist() == [6, 6, 6]              # 03:00 dilimi eksik: atılır


def test_gem_yariyi_paylasir_ve_ruzgarsiz_model_deniz_etkisini_bozmaz():
    from havadrm.analysis import snow
    d = date(2027, 1, 5)
    r = lambda p, **k: {d: {"p_snow": p, "members": 20, "t850_q": [0] * 5, "p_snow_point": {"merkez": p}, "snow_mean_point": {"merkez": p}, **k}}
    m = {"E": r(0.4, p_sea_effect=0.6), "G": r(0.0, p_sea_effect=0.0), "K": r(0.8)}
    c = snow.combine_models(m, half=("E",))[d]
    assert abs(c["p_snow"] - 0.4) < 1e-9 and abs(c["p_sea_effect"] - 0.3) < 1e-9          # K'da deniz etkisi yok: E ile G eşit
    m.pop("K")
    assert abs(snow.combine_models(m, half=("E", "Y"))[d]["p_snow"] - 0.2) < 1e-9                 # GEM yoksa eskisi gibi yarı yarıya
    m.pop("G")
    assert abs(snow.combine_models(m, half=("E",))[d]["p_snow"] - 0.4) < 1e-9


# --- karar ve senaryo -----------------------------------------------------------------

def _senaryo_uye(today, n, gun, kar_uye, kar_gun):
    from collections import defaultdict
    out = defaultdict(dict)
    for i in range(gun):
        k = np.zeros(n)
        if i in kar_gun:
            k[:kar_uye] = 5.0
        out[today + timedelta(i)] = {"kar": k, "nokta": k[None], "t": np.where(k > 0, -9.0, 2.0), "tort": np.where(k > 0, -8.0, 3.0), "mm": np.full(n, 4.0), "yon": np.full(n, 40.0), "deniz": np.full(n, 12.0)}
    return dict(out)


def test_senaryo_uyelerin_bulustugu_tarihe_oynar():
    from havadrm.analysis import senaryo
    t = date(2026, 12, 23)
    M = {"ecmwf": _senaryo_uye(t, 50, 15, 40, {3, 4}), "gfs": _senaryo_uye(t, 30, 34, 24, {3, 4})}
    base = lambda d: 0.1
    y = senaryo.sec(M, t, base, 1, 15, 3, 1.0)
    r = senaryo.tarif(M, {}, y, t)
    assert set(date(2026, 12, d) for d in (26, 27)) & set(y["g"]) and abs(y["pay"] - 0.8) < 1e-9 and r["uye"] == [64, 80]
    assert r["yol"][0][0].startswith("kuzeydoğudan") and r["cm"][1] in (5.0, 10.0)
    kd = senaryo.kademe(M, t, base)
    k = senaryo.karar(r, None, kd)
    assert k["baslik"].startswith("Kar geliyor") and k["hedef"] == "yakin" and kd[0]["s"] == "Kar var" and kd[2]["s"] == "Kar yok"


def test_senaryo_yakinda_kar_yoksa_uzak_hedef_ve_oncu():
    from havadrm.analysis import senaryo
    t = date(2026, 12, 23)
    M = {"gfs": _senaryo_uye(t, 30, 34, 12, {24, 25})}
    u = senaryo.sec(M, t, lambda d: 0.1, 16, 33, 5, 0.6)
    assert t + timedelta(24) in u["g"]
    g = np.random.default_rng(0).normal(0, 20, (30, 34))
    A = {"gfs": {r: {t + timedelta(i): g[:, i].copy() for i in range(34)} for r in senaryo.BOLGE}}
    for i in range(12, 26):
        A["gfs"]["iskandinavya"][t + timedelta(i)][:12] += 150          # kar gelen üyelerde önceden blok var
    r = senaryo.tarif(M, A, u, t)
    assert r["oncu"][0]["bolge"] == "iskandinavya" and r["oncu"][0]["kar"] > 0.9 > r["oncu"][0]["diger"]
    k = senaryo.karar(senaryo.tarif(M, A, senaryo.sec(M, t, lambda d: 0.1, 1, 15, 3, 1.0), t), r, senaryo.kademe(M, t, lambda d: 0.1))
    # bu mesafede üye sayısı takvimden iyi bilmiyor: başlık yakın hükmü söyler, uzak tarih hedef diye sunulmaz
    assert k["hedef"] == "uzak" and k["baslik"] == "1 Ocak gününe kadar kar beklemiyorum" and r["ad"] in k["alt"] and "kar sözü değil" in k["alt"]
    z = senaryo.karar(None, r, [])
    assert z["baslik"].startswith("İzlediğim dönem: ") and "normali" in z["alt"]
    assert senaryo.karar(None, None, [])["hedef"] == "yok"


# --- kendi saatlik modelimiz, ikonlar, gözlem karnesi -------------------------------------

def _firtina(now, soguk=True):
    out = {}
    for i in range(-1, 80):
        x = max(0.0, 1 - abs(i - 30) / 12)
        t = 8 - min(max(i, 0), 24) * (0.45 if soguk else 0.0)
        out[now + timedelta(hours=i)] = {"mm": 3 * x, "t": t, "td": t - (1 if x else 6), "t850": (2 - min(max(i, 0), 24) * 0.5) if soguk else 4.0, "ws": 8, "wd": 20, "ws700": 10,
                                         "wd700": 0, "ws850": 14, "wd850": 25, "cc": 90}
    return out


def test_metar_tur_ve_siddeti():
    from havadrm.sources import metar
    h = lambda s: metar.hava("METAR LTFM 241250Z 33029KT " + s)
    assert h("0400 R05/0650N +SHSN SCT008 M01/M01 Q1024 NOSIG")[:2] == ("kar", 3)
    assert h("3000 -RASN BKN020 M01/M01 Q1024 RESHSN")[:2] == ("sulu kar", 1)
    assert h("9999 SCT020 10/01 Q1024 TEMPO SHSN")[:2] == ("yok", 0)          # beklenti ve geçmiş hava gözlem değildir
    r = metar.coz("station,valid,metar\nLTFM,2026-01-10 12:20,LTFM 101220Z 34022KT 0400 +SHSN BKN025 M01/M02 Q1024\nLTFM,2026-01-10 12:50,LTFM 101250Z 34022KT 9999 -SHRA SCT012 01/M02 Q1024\n")
    assert r[0][5] == -1.0 and r[0][7] == 400.0
    assert list(metar.saatlik(r).values()) == [("sulu kar", 3)]               # aynı saatte kar ve yağmur


def test_kendi_model_soguk_firtinada_kar_iliksa_yagmur():
    from datetime import datetime, timezone
    from havadrm.analysis import hourly, yaklasan
    now = datetime(2027, 1, 5, 12, tzinfo=timezone.utc)
    for soguk in (True, False):
        m = {n: _firtina(now, soguk) for n in ("ECMWF", "GFS", "ARPEGE")}
        rows = hourly.build(m, now, None, None, sst=9.0)
        tepe = rows[30]
        assert len(rows) == 72 and rows[60]["sf"] == "" and rows[60]["snow"] == 0
        y = yaklasan.build({"x": {"name": "Arnavutköy", "rows": rows}}, m["GFS"] and m, 9.0, now)
        if soguk:
            assert tepe["kind"] == "kar" and tepe["sf"] in ("k2", "k3", "k4") and tepe["snow"] > 1.5
            assert y["var"] and y["ilce"][0]["cm"] > 10 and y["deniz"]["saat"] > 6 and "kuzey ilçeler" in y["deniz"]["metin"]
        else:
            assert tepe["kind"] == "yağmur" and tepe["snow"] == 0 and not y["var"] and "beklemiyorum" in y["baslik"]


def test_deniz_bandi_kosulu_kuru_modellerde_alarm_vermez():
    """Soğuk ve poyraz tek başına yetmez: bütün modeller kuruysa gözlemde o kuru havalı (nem < %75) saatlerin yalnız %8–9'u yağışlı."""
    from havadrm.analysis import kendi
    a = lambda mm: {k: np.array([float(v)]) for k, v in dict(mm=mm, once=mm, sonra=mm, t=2, rh=68, t850=-10, wd850=25, ws850=14, sst=9).items()}
    P = lambda mm: float(kendi.birlestir([kendi.puan(a(mm))] * 3)["yagis"][0])
    assert P(0) < .35 < .7 < P(.3) < P(2)


def test_saatlik_siniflar_ve_gunluk_ikon():
    from havadrm.analysis import gunluk, kendi
    e = {"yagis": .4, "orta_kar": .4, "yogun_kar": .3, "cok_yogun_kar": .2, "orta_yagmur": .3, "yogun_yagmur": .1}
    P = dict(yagis=.9, kar=.9, karma=.95, orta_kar=.5, yogun_kar=.1, cok_yogun_kar=.0, orta_yagmur=.5, yogun_yagmur=.2)
    assert kendi.sinif(P, e) == "k2" and kendi.sinif(P | {"yagis": .3}, e) == "" and kendi.sinif(P | {"cok_yogun_kar": .3}, e) == "k4"
    assert kendi.sinif(P | {"kar": .2}, e) == "s" and kendi.sinif(P | {"kar": .1, "karma": .2}, e) == "y3"
    assert [gunluk.kod(.6, c, .9, 5, 0) for c in (1, 3, 9, 20)] == ["k1", "k2", "k3", "k4"]
    assert gunluk.kod(.2, 5, .7, 25, .1) == "y3" and gunluk.kod(.2, 5, .4, 25, .1) == ""


def test_saatlik_karne_vadeye_gore_sayar():
    from havadrm.analysis import karne
    s = lambda g, h: f"2027-01-{g:02d}T{h:02d}"
    obs = {"LTFM": {int(datetime.fromisoformat(s(5 + i // 24, i % 24) + ":00+00:00").timestamp() // 3600): ("kar", 1) if i in (3, 30) else ("yok", 0) for i in range(48)}}
    R = [[s(5 + i // 24, i % 24), .5, .5, "k1" if i in (3, 4) else ""] for i in range(72)]
    k = karne.saat_karne(obs, [{"saat": {"LTFM": R}}, {"p": {}}])
    assert k["1"] == {"n": 24, "yagis": [2, 1, 1, 1], "kar": [2, 1, 1, 1], "brier": [.25, .25]} and k["2"]["kar"] == [0, 0, 1, 0] and k["3"]["n"] == 0


def test_florya_olcumu_mgm_satiri_ve_yedek(monkeypatch):
    from datetime import datetime, timezone
    from havadrm.net import FetchError
    from havadrm.sources import florya
    r = {"hucre": ["FLORYA\n31 Aralık - 23.55(Yükseklik: 37m)", "", "-1,6", "0,2", "", "20", "91", "1015", "1019,5"], "ad": "Kuvvetli Kar Yağışlı", "yon": 20}
    x = florya.coz(r, datetime(2026, 12, 31, 21, 2, tzinfo=timezone.utc))        # Türkiye'de 1 Ocak 00.02
    assert x["t"] == "2026-12-31T20:55+00:00" and x["sicaklik"] == -1.6 and x["sf"] == "k3" and x["hissedilen"] < -6
    assert [florya.simge(a) for a in ("Çok Bulutlu", "Hafif Yağmurlu", "Sağanak Yağışlı", "Karla Karışık Yağmurlu", "Hafif Kar Yağışlı", "")] == ["", "y1", "y2", "s", "k1", None]
    for bozuk in (["BAKIRKÖY\n31 Aralık - 23.55"] + r["hucre"][1:], [r["hucre"][0], "", "-"] + r["hucre"][3:]):
        try:
            florya.coz(r | {"hucre": bozuk}, datetime(2026, 12, 31, 21, 2, tzinfo=timezone.utc))
            assert False
        except FetchError:
            pass
    def yok(_):
        raise FetchError("MGM Florya: kapalı")
    monkeypatch.setattr(florya, "mgm", yok)
    monkeypatch.setattr(florya, "havalimani", lambda: {"kaynak": "Atatürk Havalimanı", "t": "2026-12-31T20:50+00:00"})
    e = []
    assert florya.son(e)["kaynak"] == "Atatürk Havalimanı" and e == ["MGM Florya: kapalı"]


def test_saatlik_sicaklik_olcume_yaslanir():
    from datetime import datetime, timezone
    from havadrm.analysis import hourly
    t0 = datetime(2027, 1, 5, 10, tzinfo=timezone.utc)
    R = lambda: [{"t": (t0 + timedelta(hours=i)).isoformat(), "temp": 5.0} for i in range(24)]
    a = R()
    hourly.olcume_yasla(a, 8.0, t0 + timedelta(minutes=20))
    assert a[0]["temp"] == 8.0 and 7 < a[1]["temp"] < 8 and 5.8 < a[4]["temp"] < 6.2 and a[23]["temp"] == 5.0
    b = R()
    hourly.olcume_yasla(b, 8.0, t0 - timedelta(hours=3))                       # eski ölçümle düzeltme yapılmaz
    assert b == R()


def test_senaryo_pencere_disindaki_karli_gunu_de_soyler():
    from havadrm.analysis import senaryo
    g = [{"date": f"2022-01-{d}", "lead": d - 18, "p5": p} for d, p in ((18, .8), (19, .97), (20, .0), (21, .6), (22, .94), (23, .9), (24, .5), (25, .7))]
    assert senaryo.baska(g, {"start": "2022-01-21", "end": "2022-01-23"}) == "Ayrıca kar beklediğim günler: 19 Ocak, 25 Ocak."
    assert senaryo.baska(g[3:6], {"start": "2022-01-21", "end": "2022-01-23"}) == ""


def test_uzun_pencere_olaylara_bolunur():
    from havadrm.analysis import commentary
    P = [.57, 0, .95, .87, .04, .38, .67, .63, .51, .2, .15]                          # 16 Ocak 2022 provası
    L = commentary._bol([{"d": i, "p": p} for i, p in enumerate(P)])
    assert [(s[0]["d"], s[-1]["d"]) for s in L] == [(0, 0), (2, 3), (5, 8)]


# --- uzak haftalarda hareket ------------------------------------------------------------------

def _hareket(gun_z):
    """gun_z: koşu başına {işaret: sd}; bütün haftalarda aynı sapma → yaz() girdisi (yeniden eskiye)"""
    from havadrm.analysis import hareket as H
    T, son, K = H.tablo()["isaret"], date(2027, 1, 4), []
    a, b = H.haftalar(son)[0][0], H.haftalar(son)[-1][1]
    for n, z in zip((0, 3, 7), gun_z):
        run = son - timedelta(n)
        g = [a + timedelta(i) for i in range((b - a).days + 1) if (a + timedelta(i) - run).days <= 35]
        K.append((run, {k: np.array([[x["nrm"][H._doy(d)] + (z.get(k, 0) + np.interp((d - run).days, H.tablo()["hafta"], x["kayma"])) * x["sd"] for d in g]] * 3) for k, x in T.items()}, g))
    return H, K


def test_hareket_duzeyi_vadeyi_asmaz():
    guclu = {k: 2.0 for k in ("balkan", "ncp", "rusya", "blok")}
    H, K = _hareket([guclu, guclu, {}])
    h = H.yaz(K, [])
    d = [(w["lead"], w["duzey"]) for w in h["haftalar"]]
    assert d[0][1] == "hareketli" and all(x == "izlemede" for lead, x in d if lead > H.ORTA)
    assert all(x == "kıpırdanma" for lead, x in d if H.YAKIN < lead <= H.ORTA)
    assert h["haftalar"][0]["yon"] == "güçleniyor" and h["haftalar"][0]["puan"] == 8 and [p for _, p in h["haftalar"][0]["iz"]] == [0, 8, 8]
    assert "hareketli" in h["ozet"]["b"] and h["ozet"]["hafta"] == h["haftalar"][0]["start"]
    json.dumps(h)


def test_hareket_yoksa_hep_tarih_gosterilmez():
    H, K = _hareket([{}, {}, {}])
    h = H.yaz(K, [])
    assert h["ozet"]["hafta"] is None and "hareket yok" in h["ozet"]["b"] and "%" not in h["ozet"]["t"]
    k = {"hedef": "uzak", "baslik": "Zayıf aday: 17–21 Ocak", "alt": "1 Ocak gününe kadar kar beklemiyorum. 17–21 Ocak arasında üyeler %32."}
    H.basliga(k, h)
    assert k["baslik"] == "1 Ocak gününe kadar kar beklemiyorum" and "%" not in k["alt"]
    y = {"hedef": "yakin", "baslik": "Kar geliyor", "alt": "a"}
    H.basliga(y, h)
    assert y["baslik"] == "Kar geliyor"


def test_hareket_haberi_iki_rapor_ister_ve_bir_kez_gider():
    guclu = {k: 2.0 for k in ("balkan", "ncp", "rusya", "blok")}
    H, K = _hareket([guclu, guclu, guclu])
    w0 = H.yaz(K, [])["haftalar"][0]["start"]
    R = date(2027, 1, 4)
    ec = [{"start": w0, "z": {"balkan": 1.0, "rusya": .8, "ncp": 1.0, "sirt": 0}}]
    yeni = lambda ec=ec: H.yaz(K, list(ec), "2027-01-03")
    H_haber, G = H.haber, [{"date": "2027-01-03", "hareket": {w0: [6]}}]
    haber = lambda y, g: H_haber(y, g, bugun=R)
    assert haber(H.yaz(K, ec, "2027-01-03"), G) and haber(H.yaz(K, []), G) is None and haber(H.yaz(K, ec), G) is None      # EC46 yok; başlangıcı bilinmiyor
    tek = H.yaz([K[0]], ec, "2027-01-03")                                            # ilk koşu: tekrarı beklenir
    assert haber(tek, []) is None
    n = haber(yeni(), G)
    assert len(n) <= 200 and "GEFS ve ECMWF" in n and "Kar beklentisi ayrı" in n and "%" not in n
    assert haber(yeni(), [{"date": "2027-01-02", "hareket": {w0: [8, 1]}}, {"date": "2027-01-03", "hareket": {w0: [8]}}]) is None
    karsi = [{"start": w0, "z": {"balkan": -1, "rusya": -1, "ncp": -1, "sirt": 0}}]
    assert haber(yeni(karsi), G) is None


# --- uzman tahmini, takip özeti, kar nöbeti ------------------------------------------------

def _uzman_gun(gun, i, **k):
    e = {"t850_min_mean": k.get("t", 0.0), "p_cold": k.get("c", 0.0), "p_precip": k.get("y", .4), "p_soguk_yagis": min(k.get("c", 0.0), k.get("y", .4)), "p_sea_effect": k.get("s", 0.0), "t2_min_mean": k.get("t2", 6.0),
         "wdir850": k.get("yon", 200.0), "model_spread": .1, "p_snow_point": {"merkez": .2, "sile": .6}}
    return {"date": (gun + timedelta(i)).isoformat(), "lead": i, "p": k.get("p", .02), "base": .1, "ens": e, "block": {"p_block": k.get("b", .1)},
            "outbreak": {"p_gate": k.get("k", 0.0), "sh_west": 1030.0}}


def test_uzman_tahmini_kar_yokken_asil_eksigi_soyler():
    from havadrm.analysis import uzman
    t = date(2026, 12, 23)
    k = {"baslik": "Zayıf aday: 17–21 Ocak", "alt": "1 Ocak gününe kadar kar beklemiyorum.", "hedef": "uzak", "kademe": [{"ad": "24–28 Aralık", "on": 9, "var": False}]}
    u = uzman.build({"days": [_uzman_gun(t, i, b=.54) for i in range(16)], "karar": k, "sst": {"sst": 9.3}})
    D = {m["ad"]: m["durum"] for m in u["malzeme"]}
    assert D["Kuzeyde engelleyici yüksek (blok)"] == "tamam" and D["İstanbul üzerinde yeterli soğuk"] == "eksik" and len(D) == 6
    assert "Asıl eksik" in " ".join(u["ozet"]) and "soğuk bizim tarafa akmıyor" in " ".join(u["neden"])
    assert "10'da 9" in u["guven"] and [d["ad"] for d in u["donem"]] == ["Bugün–2. gün", "3–6. gün", "7–15. gün"]
    assert uzman.build({"days": [{"date": t.isoformat(), "lead": 0}]}) == {}


def test_uzman_tahmini_kar_beklerken_nedeni_ve_riski_soyler():
    from havadrm.analysis import uzman
    t = date(2026, 1, 10)
    D = [_uzman_gun(t, i, b=.6) if i < 5 else _uzman_gun(t, i, t=-6.5, c=.8, y=.8, s=.6, k=.7, yon=20.0, p=.7, t2=0.5) for i in range(16)]
    y = {"start": D[5]["date"], "end": D[7]["date"], "ad": "15–17 Ocak", "lead": 5, "pay": .7, "base": .2, "isabet": .91, "uye": [77, 110], "m": {"ecmwf": [40, 50], "gfs": [37, 60]},
         "cm": [2.0, 5.0, 9.0, 20.0], "deniz": .6}
    old = {"date": "2026-01-09", "generated": "2026-01-09T08:00", "p": {D[5]["date"]: .3}, "iddia": [{"u": False, "start": D[5]["date"], "end": D[6]["date"]}]}
    u = uzman.build({"days": D, "karar": {"baslik": "Kar geliyor: 15–17 Ocak", "hedef": "yakin", "yakin": y, "kademe": []}, "sst": {"sst": 9.0}}, None, [old])
    assert all(m["durum"] == "tamam" for m in u["malzeme"]) and "kar bekliyorum" in u["ozet"][0]
    assert {"Kar yerine yağmur", "Herkese aynı yağmaz", "Miktar şaşırtabilir"} <= {x["b"] for x in u["yanilma"]}
    assert "güçleniyor" in u["degisim"] and "yerinde duruyor" in u["degisim"]


def test_takip_ozeti_ne_olustu_ne_eksik():
    from havadrm.analysis import watch
    s = lambda **k: [{"key": a, "name": "İskandinavya bloğu" if a == "blok" else a, "state": k.get(a, "uzak")} for a in ("vorteks", "blok", "sibirya", "kirim", "balkan", "istanbul", "karadeniz")]
    assert watch.ozet(s(blok="tamam", sibirya="tamam")).startswith("İskandinavya bloğu bekleniyor; Sibirya yükseğinin batıya uzanması bekleniyor, yani ilk koşullar oluşabilir. Ama")
    assert "verisi alınamadı" in watch.ozet(s(kirim="veri yok")) and "ilk koşullar bile yok" in watch.ozet(s()) and "yola çıktı" in watch.ozet(s(kirim="tamam")) and "ulaşıyor" in watch.ozet(s(istanbul="tamam"))


def test_kar_nobeti_yalniz_kar_varken_ve_bir_kez_haber():
    from havadrm import nobet
    now = datetime(2026, 1, 10, 6, tzinfo=timezone.utc)
    row = lambda i, sf, pk: {"t": (now + timedelta(hours=i)).isoformat(), "sf": sf, "pk": pk, "fs": 1.0}
    kuru = {"districts": {"florya": {"name": "Florya", "rows": [row(i, "", 0.0) for i in range(72)]}}}
    assert nobet.pencere(kuru, [{"date": "2026-01-11", "lead": 1, "p": .1}], now) is None
    assert nobet.pencere(kuru, [{"date": "2026-01-11", "lead": 1, "p": .5}], now)["bas"].startswith("2026-01-11T00:00")
    R = [row(i, "k1" if 20 <= i <= 25 else "", .5 if 20 <= i <= 25 else 0.0) for i in range(72)]
    w = nobet.pencere({"districts": {"florya": {"rows": R}}}, None, now)
    assert datetime.fromisoformat(w["bas"]) == now + timedelta(hours=17) and datetime.fromisoformat(w["son"]) == now + timedelta(hours=28)
    assert nobet.pencere({"districts": {"florya": {"rows": [row(i, "k1", .9) for i in range(60, 72)]}}}, None, now) is None      # 48 saatten uzak
    nc = lambda bas: [{"m": m, "r": 1.0 if m >= bas else 0.0, "p": .8 if m >= bas else 0.0} for m in range(0, 180, 10)]
    ist = lambda f, s: {"districts": {"florya": {"name": "Florya", "rows": [row(i, "k1", .8) for i in range(4)], "nowcast": nc(f)},
                                      "sile": {"name": "Şile", "rows": [row(i, "k1", .8) for i in range(4)], "nowcast": nc(s)}}}
    x = nobet.haber(ist(170, 40), now.isoformat(), now, None)
    assert x["yer"] == "sile" and x["metin"].startswith("Kar yaklaşıyor: Şile") and len(x["metin"]) < 200
    assert nobet.haber(ist(170, 20), now.isoformat(), now + timedelta(minutes=15), x) is None                                    # aynı yağış, ikinci haber yok
    f = nobet.haber(ist(60, 0), now.isoformat(), now + timedelta(minutes=30), x)
    assert f["yer"] == "florya" and nobet.haber(ist(30, 0), now.isoformat(), now + timedelta(hours=1), f) is None
    assert nobet.haber(ist(170, 170), now.isoformat(), now, None) is None
    b = nobet.haber(ist(80, 0), now.isoformat(), now, None)                                                      # yağan yer önce, sıradaki varış ardından
    assert b["metin"].startswith("Kar başladı: Şile'de") and "Florya'ya" in b["metin"] and b["yer"] == "florya" and "ilçede daha" not in b["metin"]


def test_nobet_dongusu_beklerken_radar_indirmez_haberde_biter(tmp_path, monkeypatch):
    import json
    from havadrm import app_data, nobet
    an = [datetime(2026, 1, 10, 6, tzinfo=timezone.utc)]
    sure = lambda: (an[0] - datetime(2026, 1, 10, 6, tzinfo=timezone.utc)).total_seconds()
    monkeypatch.setattr(nobet, "simdi", lambda: an[0])
    monkeypatch.setattr(nobet.time, "monotonic", sure)
    monkeypatch.setattr(nobet.time, "sleep", lambda s: an.__setitem__(0, an[0] + timedelta(seconds=s)))
    cagri = []

    def build(part, cikti, arsivle=True):
        assert not arsivle                                                           # kareler nöbet boyunca birikir, bitince paketlenir
        cagri.append(an[0])
        gel = datetime(2026, 1, 10, 11, tzinfo=timezone.utc)                      # kar 11.00'de ulaşır
        m0 = (gel - an[0]).total_seconds() / 60
        h = {"radar_time": an[0].isoformat(), "districts": {"florya": {"name": "Florya", "nowcast": [{"m": m, "r": 1.0 * (m >= m0), "p": .8 * (m >= m0)} for m in range(0, 180, 10)],
             "rows": [{"t": (an[0].replace(minute=0) + timedelta(hours=i)).isoformat(), "sf": "k1", "pk": .8, "fs": 1.0} for i in range(8)]}}}
        (tmp_path / "hourly.json").write_text(json.dumps(h))
        return {"files": [{"path": "forecast/hourly"}], "errors": []}
    monkeypatch.setattr(app_data, "build", build)
    (tmp_path / "nobet.json").write_text(json.dumps({"pencere": {"bas": "2026-01-10T09:00+00:00", "son": "2026-01-10T15:00+00:00"}}))
    r = nobet.tut(str(tmp_path), 105)
    assert r["surdur"] and not r["files"] and not cagri                              # pencere uzakta: hiç indirme yok
    r = nobet.tut(str(tmp_path), 105)
    assert cagri and cagri[0].hour == 9 and r["bildirim"].startswith("Kar yaklaşıyor: Florya") and an[0].hour == 9
    n = len(cagri)
    r = nobet.tut(str(tmp_path), 105)
    assert len(cagri) - n >= 6 and r["bildirim"] is None and r["surdur"]                # aynı yağış için ikinci haber yok, radar tazelenmeye devam eder


def test_normal_son_30_kis_ve_soguk_esigi():
    """Normal yalnız son 30 kıştan gelir; −8 kar, −5 yağmur sayılır."""
    from havadrm import config
    from havadrm.analysis import explain, systems
    from havadrm.analysis.climatology import Climatology, load_era5_snow, son_kislar
    kar = load_era5_snow()
    kis = son_kislar(kar)
    assert min(kis) == date(max(kar).year - 30, 7, 1) and max(kis) == max(kar)
    c = Climatology(kar)
    assert 7 < c.winter_days_per_season() < 10
    eski = Climatology({**{d: False for d in kis}, **{d: True for d in kar if d not in kis and d.month == 1}})
    assert eski.base_rate(date(2027, 1, 15)) == 0                      # 30 kıştan eskisi normale girmez
    assert .15 < systems.week_base(date(2027, 1, 11)) < .33
    assert config.T850_COLD == -8
    metin = lambda t, p: " ".join(x["t"] for x in explain.ensemble_reasons({"p_cold": p, "t850_min_mean": t, "p_precip": .5}, 10))
    assert "güçlü soğuk sinyali yok" in metin(-5, 0) and "karla karışık" in metin(-7, .1) and "aynı saate denk gelmesi" in metin(-10, .9)


def test_diyagram_kar_yuzdesi_uyelerden_sayilir():
    """Kar satırı: 850 hPa ≤ −8 ve yere yakın hava soğukken yağış; ılık havada modelin kendi karı sayılmaz."""
    from havadrm.analysis import diyagram
    ts = [datetime(2027, 1, 5, 3) + timedelta(hours=6 * i) for i in range(8)]
    n = (4, 8)
    d = {"precipitation": np.full(n, 2.0), "snowfall": np.zeros(n), "temperature_850hPa": np.full(n, -9.0),
         "temperature_2m": np.full(n, 6.0), "dew_point_2m": np.full(n, 5.0)}
    d["temperature_2m"][0, 4:] = d["dew_point_2m"][0, 4:] = -1.0            # üye 0: ikinci gün yer de soğuk
    d["snowfall"][1, 5] = 3.0                                                # üye 1: yer ılık, model yine de kar diyor
    d["temperature_2m"][2, 6] = d["dew_point_2m"][2, 6] = 0.0                # üye 2: tek an yer soğuk
    d["temperature_2m"][3] = d["dew_point_2m"][3] = 0.0
    d["temperature_850hPa"][3] = -6.0                                        # üye 3: 1500 m yeterince soğuk değil
    o = diyagram.kar_ozeti(ts, diyagram.kar_yagisi(d))
    assert o["kar"] == [0, 0, 0, 0, 1, 1, 2, 1] and o["karg"] == {"2027-01-05": [], "2027-01-06": [0, 2]}
    r = [{"ad": "GFS", "uye": 4, **o}, {"ad": "GEM", "uye": 2, "karg": {"2027-01-05": [], "2027-01-06": [1]}}]
    assert diyagram.kar_cumlesi(r, date(2027, 1, 5)).endswith("6 Ocak: GFS %50, GEM %50.")
    assert "üye yok" in diyagram.kar_cumlesi([{"ad": "GFS", "uye": 4, "karg": {"2027-01-05": []}}], date(2027, 1, 5))


def test_uzak_haftanin_eksi8_siniri_kendi_tahminidir():
    """Uzak haftada çizilen −8 sınırı üyelerden gelir: soğuk üyelerle güneye, ılık üyelerle kuzeye gider; yılın olağanı değildir."""
    import base64
    from havadrm.analysis import anomali
    g = [date(2027, 1, 18) + timedelta(days=k) for k in range(7)]
    nrm, _ = anomali.en_soguk(g)
    kay = {v: k for v, k in zip(*anomali._kayma())}[28.0]
    yap = lambda fark, i=0: anomali.kar_sogugu({"tmin": [{"gfs05": np.repeat((nrm + kay + fark)[None], 31, axis=0)}]}, 0, 28, nrm)
    s, o, i = yap(-6), yap(0), yap(6)
    assert s["kuzey"] < -300 < 300 < i["kuzey"] and abs(o["kuzey"]) < 60        # kayma çıkınca olağan üyeler olağan sınırı verir
    assert s["ist"] > o["ist"] > i["ist"] and len(base64.b64decode(s["d"])) == 25 * 144
    assert anomali.kar_sogugu({"tmin": [None]}, 0, 28, nrm) is None
