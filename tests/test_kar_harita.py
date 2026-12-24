"""Kar haritası: birikme, erime, olay seçimi, kodlama ve saatlik tahminle tutarlılık."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from havadrm import app_data
from havadrm.analysis import hourly, kar_harita as kh

NOW = datetime(2026, 1, 10, 6, tzinfo=timezone.utc)
KAR = {"mm": 1.0, "t": -1.5, "td": -2.5, "t850": -9.0, "wd850": 10.0, "ws850": 40.0, "wd": 10.0, "ws": 20.0, "gust": 35.0}
KURU = {"mm": 0.0, "t": 3.0, "td": -4.0, "t850": -3.0, "wd850": 200.0, "ws850": 20.0, "wd": 200.0, "ws": 10.0, "gust": 15.0}
YAGMUR = {"mm": 2.0, "t": 8.0, "td": 7.0, "t850": 3.0, "wd850": 200.0, "ws850": 40.0, "wd": 10.0, "ws": 20.0, "gust": 35.0}


def hava(kar, modeller=("ecmwf", "gfs"), son=72, aksi=KURU, nokta=None):
    """Bütün noktalarda aynı hava; `kar`: karlı saatlerin kümesi"""
    r = {NOW + timedelta(hours=i): dict(KAR if i in kar else aksi) for i in range(-48, son)}
    N = nokta or kh.NOKTA
    return {p.key: {m: r for m in modeller} for p in N}, {p.key: 0.0 for p in N}


def yap(*a, **k):
    m, y = hava(*a, **k)
    return kh.build(m, y, 9.0, NOW)


def coz(s):
    k = np.array([kh.KOD.index(c) for c in s])
    return np.where(k < 40, k / 2, k - 20.0)


def test_kar_yoksa_harita_yok():
    assert yap(set()) == {"var": False}
    assert yap(set(), aksi=YAGMUR) == {"var": False}


def test_birikir_sonra_erir():
    d = yap(range(10, 20))
    assert d["var"] and datetime.fromisoformat(d["bas"]) == NOW + timedelta(hours=10) and datetime.fromisoformat(d["son"]) == NOW + timedelta(hours=20)
    x = d["ilce"]["Fatih"]
    assert 5 < x["mx"] <= x["f"] and x["y"][-1] < x["mx"]
    assert x["t"] == sorted(x["t"]) and x["t"][-1] == x["f"]
    assert all(b <= a + .11 for a, b in zip(x["t"], x["y"]))                            # yerdeki kar yağandan çok olamaz
    assert x["mod"][0] <= x["mx"] <= x["mod"][1] and x["ar"][0] <= x["mx"] <= x["ar"][1]
    assert not d["acik"] and not d["once"] and d["sonra"] is None


def test_az_kar_ne_zaman_kalkar():
    x = yap(range(10, 13))["ilce"]["Fatih"]
    assert 2 < x["mx"] < 5 and datetime.fromisoformat(x["git"]) > datetime.fromisoformat(x["son"])


def test_saatlik_tahminle_ayni_miktar():
    kar = range(10, 20)
    m, y = hava(kar)
    d = kh.build(m, y, 9.0, NOW)
    p = next(p for p in kh.DISTRICTS if p.key == "fatih")
    R = [r for r in hourly.build(m[p.key], NOW, None, None, 72, 9.0) if r["sf"][:1] in ("k", "s")]
    assert len(R) == len(kar)
    z = kh.izgara()
    j = np.argmin(z["h"] + 1e3 * (np.hypot(z["lat"] - p.lat, z["lon"] - p.lon) > .15))      # deniz seviyesine en yakın hücre
    cm = max(coz(s)[j] for s in d["yer"])
    assert cm == pytest.approx(sum(r["snow"] for r in R), rel=.2)


def test_bitmis_kar_varken_gelen_kar_gosterilir():
    d = yap([*range(-12, -4), *range(20, 28)])
    assert d["once"] and datetime.fromisoformat(d["bas"]) == NOW + timedelta(hours=20)
    d = yap([*range(5, 10), *range(40, 48)])
    assert not d["once"] and datetime.fromisoformat(d["sonra"]) == NOW + timedelta(hours=40)
    d = yap(range(-12, -4))
    assert d["var"] and "bitti" in d["baslik"]
    assert yap(range(-46, -36)) == {"var": False}


def test_sonu_gorunmeyen_kar_acik_birakilir():
    d = yap(range(-3, 72))
    assert d["acik"] and d["baslik"].startswith("Kar sürüyor.") and all(x["git"] is None for x in d["ilce"].values())


def test_yuksekte_daha_cok_tutar():
    m, y = hava(range(10, 20))
    for v in m.values():
        for r in v.values():
            for h in r.values():
                if h["mm"] == 1.0:
                    h["t"], h["td"] = 1.4, .2
    d = kh.build(m, y, 9.0, NOW)
    h, en = kh.izgara()["h"], np.max([coz(x) for x in d["yer"]], axis=0)
    assert len(en) == len(h) and en[h > 250].mean() > 1.5 * en[h < 40].mean()


def test_kodlama_geri_acilir():
    x = np.array([0, .2, .3, 4.74, 19.9, 20.4, 33.6, 500])
    assert coz(kh.kodla(x)).tolist() == [0, 0, .5, 4.5, 20, 20, 34, len(kh.KOD) - 21]
    assert not set(kh.KOD) & set('"\\<&')


def test_eksik_model_ve_nokta():
    m, y = hava(range(10, 20), ("ecmwf", "gfs", "icon"))
    for p in kh.EK:
        m[p.key].pop("icon")                                   # ek noktalarda bir model eksik olabilir
    d = kh.build(m, y, 9.0, NOW)
    assert d["model"] == ["ecmwf", "gfs", "icon"]
    for p in kh.DISTRICTS[4:]:
        m[p.key].pop("icon")                                   # 12 noktadan az: o model haritaya girmez
    assert kh.build(m, y, 9.0, NOW)["model"] == ["ecmwf", "gfs"]
    with pytest.raises(ValueError):
        kh.build({}, {}, 9.0, NOW)


def test_aralik_olculenle_uyumlu():
    for h in (0, 1, 5, 10, 25):
        a, u = kh.aralik(h)
        assert 0 <= a <= h < u and u >= hourly.aralik(h)[1]


def test_belge_ve_guncelleme_kaydi(monkeypatch):
    m, y = hava(range(10, 20))
    il = {p.key for p in kh.DISTRICTS}
    istek = []
    monkeypatch.setattr(app_data.src, "open_meteo", lambda N: istek.append(N) or {p.key: m[p.key] for p in N})
    monkeypatch.setattr(app_data.src, "YUKSEK", y)
    ilceler = {"fatih": {"rows": [{"sf": "yok", "pk": 0.0}]}}
    X = app_data._kar_harita({k: v for k, v in m.items() if k in il}, ilceler, 9.0, NOW)
    assert X["karharita"]["var"] is False and "kar_guncel" not in X and not istek      # kar yokken ek nokta indirilmez
    ilceler["fatih"]["rows"][0]["pk"] = .4
    X = app_data._kar_harita({k: v for k, v in m.items() if k in il}, ilceler, 9.0, NOW)
    assert X["karharita"]["var"] and len(X["kar_guncel"]["i"]) == 39 and len(istek) == 1
    assert X["kar_guncel"]["i"]["Fatih"][0] == X["karharita"]["ilce"]["Fatih"]["mx"]
