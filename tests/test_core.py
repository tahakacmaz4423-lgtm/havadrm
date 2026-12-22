from datetime import date, datetime, timedelta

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
    assert m == pytest.approx(31.0)
    m2, _ = stratosphere.climatology(date(2025, 1, 1))
    assert 30.0 < m2 < 31.0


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
    rec = lambda mm, t: {"mm": mm, "t": t, "td": t - 0.5, "t850": -9.0, "ws": 5, "wd": 30, "ws700": 10, "wd700": 0}
    m = {"A": {now + timedelta(hours=i): rec(1.0 if i >= 5 else 0.0, -1.0) for i in range(12)}}
    nc = [{"m": k, "r": 2.0, "p": 1.0} for k in range(0, 181, 10)]
    rows = hourly.build(m, now, nc, now, 12)
    assert rows[0]["src"] == "radar" and rows[0]["kind"] == "kar" and rows[0]["mm"] > 1.5
    assert rows[4]["kind"] == "yok" and rows[6]["kind"] == "kar" and rows[6]["src"] == "model"
    assert hourly.snow_fraction(6.0, 5.0, -2.0) == 0
    u, v = hourly.steering(m, now)
    assert v < 0 and abs(u) < 1e-6           # kuzeyden esen rüzgar güneye taşır


def test_watch_focus_order():
    from havadrm.analysis import watch
    w = watch.build({"days": _days(0.12, 0.12), "sst": {"sst": 9.0}, "commentary": {"windows": []}})
    assert w["focus"] == "blok" and "bloğu" in w["text"]
    assert all(s["state"] in watch.STATES for s in w["steps"])
