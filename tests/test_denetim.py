"""Dış denetimin bulduğu hataların karşı örnekleri: her biri düzeltilmeden önce yanlış sonuç veriyordu."""
from datetime import date, datetime, timedelta, timezone

import numpy as np

UTC = timezone.utc
GUN = datetime(2027, 1, 5)


def _nokta(n=2, saat=49, **k):
    """n üyelik saatlik kayıt; k: değiştirilecek alanlar (sabit ya da [üye, an])"""
    d = {"temperature_2m": 0.0, "dew_point_2m": -1.0, "precipitation": 0.0, "snowfall": 0.0, "temperature_850hPa": -10.0,
         "wind_direction_850hPa": 30.0, "wind_speed_850hPa": 12.0} | k
    return {"times": [GUN + timedelta(hours=i) for i in range(saat)], "data": {a: np.broadcast_to(np.asarray(v, float), (n, saat)).copy() for a, v in d.items()}}


def test_gece_yarisi_damgali_kar_onceki_gune_yazilir():
    from havadrm.analysis import gunluk, snow
    x = np.zeros(49)
    x[24] = 2.0                                                # 6 Ocak 00:00 damgası: 5 Ocak 23–24 arasında yağdı
    r = _nokta(precipitation=x, snowfall=0.7 * x)
    g = snow.member_day_stats(r["times"], r["data"], 9.0)
    assert g[date(2027, 1, 5)]["snow_cm"].min() > 1 and g[date(2027, 1, 6)]["snow_cm"].max() == 0
    u = gunluk.uyeler({"merkez": r}, lambda d: 9.0)
    assert u[date(2027, 1, 5)]["mm"].min() == 2 and u[date(2027, 1, 6)]["mm"].max() == 0


def test_uyeler_sirayla_degil_numarayla_eslenir():
    from havadrm.sources import ensemble
    h = {"time": ["2027-01-05T00:00", "2027-01-05T01:00"], "temperature_2m": [0, 0], "temperature_2m_member01": [1, 1], "temperature_2m_member02": [2, 2],
         "precipitation": [0, 0], "precipitation_member02": [2, 2]}
    _, d = ensemble.parse_members(h)
    assert d["temperature_2m"][:, 0].tolist() == [0, 1, 2]
    assert np.isnan(d["precipitation"][1]).all() and d["precipitation"][2, 0] == 2           # 2. üyenin yağışı 1. üyeye geçmez


def test_yarim_uye_kar_yok_oyu_vermez():
    from havadrm.sources import ensemble
    r = _nokta(n=4)
    r["data"]["precipitation"][3] = np.nan
    out = ensemble.tam_uyeler({"a": r, "b": _nokta(n=4)})
    assert {len(v["data"]["temperature_2m"]) for v in out.values()} == {3}


def test_bilinmeyen_ruzgar_yonu_kuzey_sayilmaz():
    from havadrm.analysis import snow
    f = lambda **k: (lambda r: snow.member_day_stats(r["times"], r["data"], 9.0)[date(2027, 1, 5)])(_nokta(**k))
    assert f()["sea_hours"].min() >= 6 and "sea_hours" not in f(wind_direction_850hPa=np.nan)


def test_bilinmeyen_kar_sifir_sayilmaz():
    from havadrm.analysis import snow
    a = snow.member_snow(_nokta(precipitation=1.0, snowfall=0.7)["data"])
    assert np.allclose(snow.member_snow(_nokta(precipitation=1.0, snowfall=np.nan)["data"]), a)                  # eksikken yarıya inmez
    assert np.allclose(snow.member_snow(_nokta(precipitation=1.0, snowfall=0.7, temperature_850hPa=np.nan)["data"]), 0.7)


def test_soguk_ve_yagis_ayni_saatte_aranir():
    from havadrm.analysis import snow
    t, y = np.full(49, -3.0), np.zeros(49)
    t[:8], y[15:20] = -10.0, 2.0                               # sabah soğuk ve kuru, öğleden sonra ılık ve yağışlı
    r = snow.model_daily({"merkez": _nokta(precipitation=y, temperature_850hPa=t)}, 9.0)[date(2027, 1, 5)]
    assert r["p_cold"] == 1 and r["p_precip"] == 1 and r["p_soguk_yagis"] == 0


def test_cok_gunluk_toplam_farkli_ilcelerden_toplanmaz():
    from havadrm.analysis import senaryo
    t = date(2026, 12, 23)
    ort = dict(t=-9.0, tort=-8.0, mm=5.0, yon=40.0, deniz=10.0)
    N = {3: [5.0, 0.0], 4: [0.0, 5.0]}                          # ilk gün bir noktada, ertesi gün ötekinde 5 cm
    M = {k: {t + timedelta(i): {"kar": np.full(20, max(N.get(i, [0]))), "nokta": np.tile(np.array(N.get(i, [0.0, 0.0]))[:, None], (1, 20)),
                                **{a: np.full(20, b) for a, b in ort.items()}} for i in range(16)} for k in ("ecmwf", "gfs")}
    r = senaryo.tarif(M, {}, senaryo.sec(M, t, lambda d: .1, 1, 15, 3, 1.0), t)
    assert r["cm"][3] == 5.0                                    # 10 değil


def test_iki_gunu_olan_model_uc_gunluk_oy_vermez():
    from havadrm.analysis import senaryo
    t = date(2026, 12, 23)
    m = lambda n: {t + timedelta(i): {"kar": np.full(10, 5.0)} for i in range(n)}
    assert set(senaryo.pay({"ecmwf": m(15), "gfs": m(35)}, [t + timedelta(i) for i in (13, 14, 15)])) == {"gfs"}


def test_takvim_ve_senaryo_ayni_modelleri_kullanir():
    from havadrm.analysis import senaryo
    t = date(2026, 12, 23)
    M = dict.fromkeys(("ecmwf", "gfs", "gem"), {})
    f = lambda i: set(senaryo.modeller(M, t, [t + timedelta(i)]))
    assert f(2) == {"ecmwf", "gfs"} and f(15) == {"ecmwf", "gfs", "gem"} and f(16) == {"gfs"}


def test_tek_model_yuksek_guven_veremez():
    from havadrm import report
    assert report._confidence(1, .9, {"members": 31}) == "Orta" and report._confidence(1, .9, {"members": 31, "model_spread": .02}) == "Yüksek"


def test_kucuk_olasilik_sifir_yazilmaz():
    from havadrm.analysis import uzman, yaklasan
    from havadrm.analysis.commentary import pct
    assert pct(0) == "%0" and pct(.002) == "%1'den az" and pct(.006) == "%1"
    assert "%1'den az" in uzman._en(.002, {"date": "2027-01-05"}) and uzman._en(0, {}) == "Hiçbir üyede yok"
    b = yaklasan.build({}, {}, 9.0, datetime(2027, 1, 5, tzinfo=UTC))
    assert "diyemiyorum" in b["baslik"] and "beklemiyorum" not in b["baslik"]                  # veri yok ≠ kar yok


def test_deniz_bandi_iliksa_kar_denmez():
    from havadrm.analysis import yaklasan
    now = datetime(2027, 1, 5, tzinfo=UTC)
    m = lambda t850, mm=1.0: {"A": {now + timedelta(hours=i): {"t850": t850, "wd850": 25.0, "ws850": 14.0, "mm": mm} for i in range(72)}}
    a, b, c = (yaklasan.deniz_etkisi(m(*x), 12.0, now)["metin"] for x in ((-5.0,), (-11.0,), (-11.0, 0.0)))
    assert "kar için ılık" in a and "kar bandı için koşullar uygun" in b and "yağış göstermiyor" in c and "yağış göstermiyor" not in b


def test_ankara_sogugu_istanbul_gostergesine_girmez():
    from havadrm.analysis import commentary
    d = lambda **o: [{"date": "2027-01-05", "lead": 5, "p": 0.0, "base": .1, "ens": {"p_cold": 0.0}, "block": None, "outbreak": {"p_gate": 0.0, **o}}]
    f = lambda **o: commentary.components(d(**o))[0]["index"]
    assert f(p_turkey_cold=1.0, p_reach=1.0, p_ist=0.0, p_reach_ist=0.0) == 0 < f(p_ist=1.0, p_reach_ist=1.0)


def test_tek_tarafi_kuru_radar_sinavi_elenmez():
    from havadrm.analysis import nowcast
    a = np.zeros(nowcast.IN_RANGE.shape)
    b = np.where(nowcast.IN_RANGE, 2.0, 0.0)
    assert nowcast.csi(b, a) == 0 and nowcast.csi(a, b) == 0 and nowcast.csi(a, a) is None


def test_radar_saatin_gordugu_kadarini_belirler():
    from havadrm.analysis import hourly
    now = datetime(2027, 1, 5, 9, tzinfo=UTC)
    satir = {"t": 8.0, "rh": 60.0, "mm": 0.0, "ws": 3.0, "wd": 200.0, "cc": 50.0, "t850": 2.0, "wd850": 200.0, "ws850": 5.0}
    M = {"A": {now + timedelta(hours=i): dict(satir) for i in range(-1, 6)}}
    nc = lambda n: [{"m": 10 * i, "r": 4.0, "p": 1.0} for i in range(n)]
    tam, iki = (hourly.build(M, now, nc(n), now, 2, 9.0)[0]["mm"] for n in (6, 2))
    assert tam > iki and 0 < iki < 4 / 3 + .01                                 # 20 dakikalık radar saatin tamamını yazmaz


def test_saatlik_karne_vadeyi_uretim_anindan_sayar():
    from havadrm.analysis import karne
    s = lambda i: (datetime(2027, 1, 5, tzinfo=UTC) + timedelta(hours=i)).strftime("%Y-%m-%dT%H")
    obs = {"LTFM": {int((datetime(2027, 1, 5, tzinfo=UTC) + timedelta(hours=i)).timestamp() // 3600): ("yok", 0) for i in range(72)}}
    R = [[s(i), 0.0, 0.0, ""] for i in range(12, 48)]           # ilk 12 saat eksik
    k = karne.saat_karne(obs, [{"an": "2027-01-05T00:00:00+00:00", "saat": {"LTFM": R}}])
    assert (k["1"]["n"], k["2"]["n"]) == (12, 24)


def test_metar_ozeti_bildirim_sirasindan_etkilenmez():
    from havadrm.sources import metar
    R = [("yağmur", 1), ("kar", 2), ("yağmur", 3)]
    assert len({metar.ozetle(list(x)) for x in (R, R[::-1], [R[1], R[0], R[2]])}) == 1 and metar.ozetle(R)[0] == "sulu kar"


def test_gecmis_nobet_araligi_radar_indirmez(monkeypatch, tmp_path):
    import json

    from havadrm import app_data, nobet
    monkeypatch.setattr(app_data, "build", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(nobet, "simdi", lambda: datetime(2027, 1, 6, tzinfo=UTC))
    (tmp_path / "nobet.json").write_text(json.dumps({"pencere": {"bas": "2027-01-05T00:00:00+00:00", "son": "2027-01-05T12:00:00+00:00"}}))
    assert nobet.tut(str(tmp_path)) == {"files": [], "arsiv": [], "errors": [], "bildirim": None, "surdur": False}


def test_zayif_mjo_fazin_etkisiyle_anlatilmaz():
    from havadrm.analysis import explain
    c = {"signal": "MJO", "phase": 7, "amp": .5, "source": "gözlem", "lift": 1.3, "n": 40, "lag": 12, "value": None}
    t = explain.regime_reasons({"components": [c]})[0]["t"]
    assert "zayıftı" in t and "faz 7" not in t and "faz 7" in explain.regime_reasons({"components": [c | {"amp": 1.5}]})[0]["t"]


def test_ilk_eksik_dilim_atilir_ve_gun_payi_saatlerden_gelir():
    from havadrm.analysis import diyagram
    ts = [datetime(2027, 1, 5) + timedelta(hours=i) for i in range(49)]
    k = np.zeros((1, 49))
    k[0, 24] = 1.0                                              # 6 Ocak 00:00 damgası = 5 Ocak'ın son saati
    a, _, kar = diyagram.six_hourly({"times": ts, "data": {"temperature_850hPa": k, "precipitation": k}})
    o = diyagram.kar_ozeti(a, kar, (ts, k))
    assert a[0].hour == 9 and o["karg"]["2027-01-05"] == [0] and o["karg"]["2027-01-06"] == []


def test_kismi_hafta_gunleriyle_yazilir():
    from havadrm.analysis import anomali
    wk = [(date(2027, 1, 11), date(2027, 1, 17))]
    gun = [date(2027, 1, 11) + timedelta(i) for i in range(5)]
    n = anomali.SHAPE[0] * anomali.SHAPE[1]
    an = anomali.anomalies({"gfs05": {f: [(gun, np.zeros((3, n)))] for f in anomali.FIELDS}}, wk)
    assert an["gunler"] == [gun] and anomali.document(an, wk, {}, date(2027, 1, 5))["weeks"][0]["kapsam"] == [5, 7]


def test_uzun_boslukta_ara_deger_uretilmez(monkeypatch):
    from havadrm.config import Point
    from havadrm.sources import hourly
    monkeypatch.setattr(hourly, "simdi", lambda: datetime(2027, 1, 5, tzinfo=UTC))
    t = datetime(2027, 1, 5, tzinfo=UTC).timestamp() / 3600 + np.arange(24.0 * hourly.DAYS)
    a = np.full((1, len(t)), 5.0)
    a[0, 10:22], a[0, 30:33] = np.nan, np.nan                   # 12 saatlik ve 3 saatlik boşluk
    monkeypatch.setattr(hourly.om, "series", lambda alan, *k: {x: (t, a if x[1] != "precipitation" else np.zeros_like(a)) for x in alan})
    monkeypatch.setattr(hourly.om, "yuzey", lambda model, points: [0.0] * len(points))
    r = next(iter(hourly._archive([Point("a", "A", 41.0, 29.0)])["a"].values()))
    o = lambda s: (r.get(datetime(2027, 1, 5, tzinfo=UTC) + timedelta(hours=s)) or {}).get("t")
    assert o(15) is None and o(31) == 5.0 and o(5) == 5.0


def test_soguk_yagis_rapora_ve_sinav_metnine_ulasir():
    from havadrm import report
    from havadrm.analysis import karne
    assert report._slim({"p_soguk_yagis": .4}) == {"p_soguk_yagis": .4}
    t = karne._donem_ad({"2025": ["2025-03-31", 1], "2026": ["2026-03-31", 1], "2027": ["2026-12-23", 1]})
    assert t == "Son 2 kış ve başlamış olan kışın 23 Aralık gününe kadarki bölümü"


def test_kuvvetli_yagis_beklenen_yere_cizilir():
    """Haritada en kuvvetli yağış, beklenen şiddetin yüksek olduğu yerde durur; alan ve şiddet dağılımı değişmez."""
    import numpy as np
    from havadrm.analysis import nowcast as N
    y, x = np.mgrid[:N.SIZE, :N.SIZE]
    c = N.SIZE // 2
    kare = lambda k: 45 * np.exp(-((x - c - 3 * k) ** 2 + (y - c) ** 2) / (2 * 40 ** 2)).astype(np.float32)
    st = np.stack([kare(k) for k in range(7)])
    mv = N.motion(st)
    E, P = N.simulate(st, mv, [30])
    eski, yeni = N.kareler(st, mv, P)[30], N.kareler(st, mv, P, E=E)[30]
    assert np.allclose(np.sort(eski.ravel()), np.sort(yeni.ravel()))
    r = lambda k: np.corrcoef(k[k > 0], E[30][k > 0])[0, 1]
    assert r(yeni) > r(eski)


def test_pencere_avrupa_modelini_dusurmez():
    """Avrupa modelinin görmediği son güne taşan üç günlük pencere seçilmez; yoksa o model oylamadan düşer."""
    from datetime import date, timedelta
    import numpy as np
    from havadrm.analysis import senaryo
    t = date(2026, 12, 24)
    kar = lambda n, son: {t + timedelta(k): {"kar": np.full(n, 5.0 if k >= son else 0.0)} for k in range(1, 40)}
    M = {"gfs": kar(31, 15), "ecmwf": {d: {"kar": np.zeros(51)} for d in (t + timedelta(k) for k in range(1, 15))}}
    w = senaryo.sec(M, t, lambda d: .1, 1, senaryo.GUN_VADESI, 3, 1.0)
    assert "ecmwf" in w["p"] and w["g"][-1] <= t + timedelta(14)


def test_diyagramda_karla_karisik_ayri_sayilir():
    """−8 kuralı kar satırında kalır; −3°/2° sınırı yalnız ikinci satırdadır ve kar satırını her zaman içerir."""
    import numpy as np
    from havadrm.analysis import diyagram as D
    t = np.array([[-9.0, -5.0, -2.0, -9.0]])
    d = {"temperature_850hPa": t, "temperature_2m": np.array([[0.0, 1.5, 1.0, 6.0]]), "precipitation": np.ones((1, 4))}
    d["dew_point_2m"] = d["temperature_2m"] - .3
    kar, karma = D.kar_yagisi(d), D.kar_yagisi(d, *D.KARMA)
    assert kar.tolist() == [[1, 0, 0, 0]] and karma.tolist() == [[1, 1, 0, 0]]
    r = lambda ad, k, m: {"ad": ad, "uye": 10, "karg": {"2027-01-05": k}, "karmag": {"2027-01-05": m}}
    assert D.karma_cumlesi([r("GFS", [1], [1, 2, 3]), r("GEM", [], [4])]) == "Karla karışık yağmuru da sayınca öne çıkan gün 5 Ocak: GFS %30, GEM %10."
    assert D.karma_cumlesi([r("GFS", [1, 2], [1, 2])]) is None and D.karma_cumlesi([{"ad": "GFS", "uye": 5, "karg": {}}]) is None


def test_hizli_bant_yavas_kutlenin_yaninda_kendi_hiziyla_gider():
    """24 Aralık 2026: doğudaki bant 80 km/sa giderken batıdaki büyük, yavaş kütlenin hızıyla taşınmıştı."""
    from datetime import datetime, timedelta, timezone
    import numpy as np
    from scipy import ndimage as ndi
    from havadrm.analysis import nowcast as N
    from havadrm.sources.mgm_radar import Frame
    rng = np.random.default_rng(3)
    doku = lambda: ndi.gaussian_filter(rng.standard_normal((N.SIZE, N.SIZE)), 6)
    A, B = (np.where(d > 0, 15 + 200 * d, 0) for d in (doku(), doku()))
    y, x = np.mgrid[:N.SIZE, :N.SIZE]
    kutle, bant = (x > 60) & (x < 280) & (y > 120) & (y < 620), (x > 430) & (x < 520) & (y > 440) & (y < 640)
    kare = lambda k: np.maximum(ndi.shift(np.where(kutle, A, 0), (-k, 0), order=0), ndi.shift(np.where(bant, B, 0), (-8 * k, 0), order=0)).astype(np.float32)
    st = np.stack([kare(k) for k in range(8)])                                   # 6 dakikada 1 ve 8 piksel ≈ 10 ve 82 km/sa
    mv = N.motion(st)
    assert mv["v"][480, 475] > 70 and mv["v"][360, 160] < 20
    F = [Frame(datetime(2026, 12, 24, 20, tzinfo=timezone.utc) + timedelta(minutes=6 * k), z) for k, z in enumerate(st)]
    L = N.interpret(F, mv, {30: np.zeros((N.SIZE, N.SIZE))}, [], (41.05, 28.98))["lines"]
    s = next(q for q in L if "farklı hızlarda" in q)
    assert "saatte yaklaşık 80 km" in s and "saatte yaklaşık 10 km" in s


def test_harita_disindan_gelen_havaya_yagis_cizilmez():
    """Hızlı akışta alt kenardan radarın görmediği hava girer; kenar pikseli çoğaltılınca olmayan dikey yağış çizgileri çıkıyordu."""
    import numpy as np
    from havadrm.analysis import nowcast as N
    z = np.zeros((N.SIZE, N.SIZE), np.float32)
    z[560:, 330:430] = 28
    st = np.stack([z] * 7)
    mv = {"u": np.zeros_like(z), "v": np.full_like(z, 80.0), "source": "radar", "n": 9}
    E, P = N.simulate(st, mv, [60, 120])
    for m, f in N.kareler(st, mv, P, 0, E).items():
        assert (f > 0).any() and not (f[N.SIZE - int(80 * m / 60 / N.KM_PER_PX) + 2:] > 0).any()
