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
    r = {NOW + timedelta(hours=i): dict(KAR if i in kar else aksi) for i in range(-119, son)}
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
    assert set(x["mod"]) == {"ecmwf", "gfs"} and min(x["mod"].values()) - .11 <= x["mx"] <= max(x["mod"].values()) + .11 and x["ar"][0] <= x["mx"] <= x["ar"][1]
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
    assert yap(range(-46, -43)) == {"var": False}                                      # bitti ve eridi
    assert yap(range(-46, -36), aksi=KURU | {"t": -3.0})["var"]                          # bitti ama hâlâ yerde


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
    bos, _ = hava(set(), aksi=YAGMUR)
    il = {p.key for p in kh.DISTRICTS}
    istek = []
    monkeypatch.setattr(app_data.src, "open_meteo", lambda N: istek.append(N) or {p.key: m[p.key] for p in N})
    monkeypatch.setattr(app_data.src, "YUKSEK", y)
    k = app_data._kar_harita({k: v for k, v in bos.items() if k in il}, 9.0, NOW, [])
    assert k == {"var": False} and not istek                                            # kar yokken ek nokta indirilmez
    assert kh.ozet(k, "t") == {"t": "t", "durum": "yok"} and kh.ozet(None, "t")["durum"] == "hata"
    k = app_data._kar_harita({k: v for k, v in m.items() if k in il}, 9.0, NOW, [])
    o = kh.ozet(k, "t")
    assert k["var"] and len(istek) == 1 and o["durum"] == "kar" and len(o["i"]) == 39 and o["model"] == ["ecmwf", "gfs"]
    assert o["i"]["Fatih"][0] == k["ilce"]["Fatih"]["mx"]


def test_ek_nokta_inmezse_harita_yine_cizilir(monkeypatch):
    m, y = hava(range(10, 20), nokta=kh.DISTRICTS)
    monkeypatch.setattr(app_data.src, "open_meteo", lambda N: 1 / 0)
    monkeypatch.setattr(app_data.src, "YUKSEK", y)
    hata = []
    assert app_data._kar_harita(m, 9.0, NOW, hata)["var"] and hata


# --- dış denetimin örnekleri
def test_baska_ilcede_suren_kar_erimeyi_durdurmaz():
    w = np.zeros((2, 60))
    w[0, :5], w[1] = 1.0, 1.0
    y = kh.ortu(w, np.zeros((2, 60)), np.where(w >= kh.ESIK, -1.0, 3.0))
    assert y[0, -1] < y[0, 4] - 3 and y[1, -1] > 50


@pytest.mark.parametrize("ara", (11, 12, 13))
def test_iki_yagis_arasindaki_bosluk_eski_kari_silmez(ara):
    soguk = KURU | {"t": -2.0, "td": -6.0}
    d = yap([*range(-20, -10), *range(-10 + ara, ara)], aksi=soguk)
    tek = yap(range(-10 + ara, ara), aksi=soguk)
    x, t = d["ilce"]["Fatih"], tek["ilce"]["Fatih"]
    assert x["mx"] > 1.6 * t["mx"]
    assert d["once"] == (ara >= kh.ARA) and (x["f"] == pytest.approx(t["f"], abs=.2) if d["once"] else x["f"] > 1.9 * t["f"])      # "yağan" yalnız seçilen olay
    if d["once"]:
        assert x["eski"] > 5 and x["k"][-1] <= x["t"][-1] + .11 and x["y"][-1] > x["k"][-1] and len(d["kal"]) == len(d["an"])


def test_uzun_firtinanin_ilk_gunleri_kaybolmaz():
    d = yap(range(-90, 5))
    assert datetime.fromisoformat(d["bas"]) == NOW - timedelta(hours=90) and d["ilce"]["Fatih"]["f"] > 100


def test_tek_noktanin_eksigi_haritayi_silmez():
    m, y = hava(range(10, 20))
    tam = kh.build(m, y, 9.0, NOW)["ilce"]
    m["fatih"] = {k: {t: h | {"mm": None, "t": None} for t, h in r.items()} for k, r in m["fatih"].items()}
    d = kh.build(m, y, 9.0, NOW)
    assert d["var"] and all(abs(d["ilce"][k]["mx"] - tam[k]["mx"]) < 1 for k in tam)


def test_eksik_saat_kar_yok_sayilmaz():
    m, y = hava(range(10, 20))
    for v in m.values():
        for r in v.values():
            for i in range(40, 72):
                r[NOW + timedelta(hours=i)] = {k: None for k in KAR}
    d = kh.build(m, y, 9.0, NOW)
    assert d["var"] and datetime.fromisoformat(d["an"][-1]) <= NOW + timedelta(hours=41)
    for v in m.values():
        for r in v.values():
            for h in list(r):
                r[h] = {k: None for k in KAR}
    with pytest.raises(ValueError):
        kh.build(m, y, 9.0, NOW)


def test_bilinmeyen_yukseklik_deniz_seviyesi_degil():
    m, y = hava(range(10, 20))
    tam = kh.build(m, y, 9.0, NOW)["ilce"]["Çatalca"]["mx"]
    d = kh.build(m, y | {"catalca": None}, 9.0, NOW)
    assert d["ilce"]["Çatalca"]["mx"] == pytest.approx(tam, abs=1)
    with pytest.raises(ValueError):
        kh.build(m, {k: None for k in y}, 9.0, NOW)


def test_yukseklik_satiri_gercek_yukseklikten():
    a, h = np.ones(9), np.array([0, 10, 20, 100, 110, 120, 300, 310, 320.])
    x = kh._yukseklik(np.array([9, 9, 9, 5, 5, 5, 1, 1, 1.]), a, h)
    assert (x["alt"], x["ust"], x["mt"]) == (9, 1, [10, 310])                         # alçakta çoksa öyle yazar
    assert kh._yukseklik(np.arange(9.), a, h / 10) == {}


def test_modeller_adiyla_ve_yarim_model_ayri():
    m, y = hava(range(10, 20))
    assert set(yap(range(10, 20), ("gfs",))["ilce"]["Fatih"]["mod"]) == {"gfs"}
    for v in m.values():
        v["gfs"] = {t: h for t, h in v["gfs"].items() if t < NOW + timedelta(hours=12)}
    d = kh.build(m, y, 9.0, NOW)
    assert d["model"] == ["ecmwf"] and d["yarim"] == ["gfs"]
