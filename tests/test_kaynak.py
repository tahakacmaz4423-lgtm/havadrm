"""Saat, kapsam ve birim: bozuk, eksik, gecikmiş, yanlış birimli ve tarihi kaymış veri tahmine sessizce girmemeli."""
import copy
import json
import threading
import time
from datetime import date, datetime, timedelta, timezone

import httpx
import numpy as np
import pytest

from havadrm import app_data, dogrula, kaynak, net, report, veri43
from havadrm.analysis import commentary, diyagram, erken, explain, lagged, regime, ssw, uzman, watch, yaklasan
from havadrm.config import MAIN_POINT, SEA_POINT, SEA_YOL, Point
from havadrm.net import FetchError
from havadrm.sources import arsiv, ensemble, florya, hourly, marine, mjo, om, seasonal, stratosphere, teleconnections as tc

UTC = timezone.utc
AN = "2026-12-27T13:15:00+03:00"
BUGUN = date(2026, 12, 27)


@pytest.fixture(autouse=True)
def ortam(monkeypatch, tmp_path):
    monkeypatch.setenv("HAVADRM_SIMDI", AN)
    monkeypatch.setattr(net, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(net.time, "sleep", lambda s: None)
    net._olmadi.clear()
    net.STALE.clear()
    kaynak.temizle()
    yield
    net._olmadi.clear()
    kaynak.temizle()


def durum(ad: str) -> dict:
    return next(r for r in kaynak.liste() if r["ad"] == ad)


# --- istek, önbellek, 429 ----------------------------------------------------------------------

def sunucu(monkeypatch, *yanit):
    """Sırayla verilen (kod, metin[, başlık]) yanıtları; istek listesini döndürür."""
    L, S = [], list(yanit)

    def get(url, **k):
        L.append(url)
        kod, metin, *b = S.pop(0) if len(S) > 1 else S[0]
        return httpx.Response(kod, text=metin, headers=b[0] if b else {}, request=httpx.Request("GET", url))
    monkeypatch.setattr(net.httpx, "get", get)
    return L


def test_gunluk_sinir_dolunca_sunucu_yeniden_yoklanmaz(monkeypatch):
    L = sunucu(monkeypatch, (429, json.dumps({"reason": "Daily API request limit exceeded. Please try again tomorrow."})))
    for u in ("a", "b", "c"):
        with pytest.raises(FetchError, match="429.*Daily API"):
            net.fetch_json(f"https://ornek.test/{u}")
    assert len(L) == 1                                                       # üç ayrı analiz, tek istek
    with pytest.raises(FetchError):
        net.fetch_json("https://baska.test/a")
    assert len(L) == 2                                                       # sınır sunucuya özeldir
    s = time.time()
    monkeypatch.setattr(net.time, "time", lambda: s + 3700)
    assert net.kota_dolu("ornek.test") is None                               # en geç bir saat sonra yeniden denenir


def test_dakikalik_sinirda_beklenir(monkeypatch):
    L = sunucu(monkeypatch, (429, '{"reason": "Minutely API request limit exceeded"}'), (200, "{}"))
    assert net.fetch_json("https://ornek.test/a") == {} and len(L) == 2 and net.kota_dolu("ornek.test") is None


def test_sinir_doluyken_yeni_onbellek_kullanilir_ve_soylenir(monkeypatch, tmp_path):
    sunucu(monkeypatch, (200, '{"a": 1}'))
    net.fetch_json("https://ornek.test/a")
    sunucu(monkeypatch, (429, '{"reason": "Daily API request limit exceeded"}'))
    assert net.fetch_json("https://ornek.test/a", ttl=0) == {"a": 1} and "ornek.test" in net.bayat()[0]
    with pytest.raises(FetchError):
        net.fetch_json("https://ornek.test/a", ttl=0, max_stale=0)


@pytest.mark.parametrize("metin", ("<html>bakım</html>", '{"error": true, "reason": "x"}', ""))
def test_bozuk_yanit_onbellege_yazilmaz(monkeypatch, tmp_path, metin):
    sunucu(monkeypatch, (200, metin))
    with pytest.raises(FetchError):
        net.fetch_json("https://ornek.test/a")
    assert not list(tmp_path.glob("*.txt"))
    net._olmadi.clear()
    sunucu(monkeypatch, (200, '{"a": 0}'))
    assert net.fetch_json("https://ornek.test/a") == {"a": 0}
    next(tmp_path.glob("*.txt")).write_text('{"a": ')                         # yarım kalmış dosya
    assert net.fetch_json("https://ornek.test/a") == {"a": 0}


def test_ayni_istek_bir_kez_iner(monkeypatch):
    L = sunucu(monkeypatch, (200, "[1]"))
    T = [threading.Thread(target=net.fetch_json, args=("https://ornek.test/a",)) for _ in range(6)]
    [t.start() for t in T], [t.join() for t in T]
    assert len(L) == 1


def test_yanit_vermeyen_adres_her_analizde_yeniden_beklenmez(monkeypatch):
    L = sunucu(monkeypatch, (503, "yok"))
    for _ in range(3):
        with pytest.raises(FetchError):
            net.fetch_json("https://ornek.test/a")
    assert len(L) == 3                                                       # ilk çağrının üç denemesi; sonrakiler beklemez


def test_yayin_ani_yalniz_sunucu_bildirirse(monkeypatch):
    sunucu(monkeypatch, (200, "a", {"last-modified": "Sat, 26 Dec 2026 14:06:30 GMT"}), (200, "b"))
    net.fetch_text("https://ornek.test/a"), net.fetch_text("https://ornek.test/b")
    assert net.bilgi("https://ornek.test/a")["yayin"] == "2026-12-26T14:06:30+00:00"
    assert net.bilgi("https://ornek.test/b")["yayin"] is None and net.bilgi("https://ornek.test/b")["indirme"]
    assert net.bilgi("https://ornek.test/yok") == {"indirme": None, "yayin": None}


def test_durum_kaydi_bilinmeyeni_uydurmaz():
    r = kaynak.yaz("X", "güncel", yer="Y", indirme="2026-12-27T10:07:31.387784+00:00")
    assert r["baslangic"] is None and r["yayin"] is None and r["gecerli"] == [None, None] and r["indirme"] == "2026-12-27T10:07+00:00"
    with pytest.raises(ValueError):
        kaynak.yaz("X", "güncel", yer="Y", baslangic=datetime(2026, 12, 27))     # dilimsiz an kabul edilmez


# --- API yanıtının denetimi -----------------------------------------------------------------------

def yanit(P, alan, n=48, bas="2026-12-27T00:00", fark=10800, adim=1):
    t0 = datetime.fromisoformat(bas)
    t = [(t0 + timedelta(hours=adim * i)).isoformat(timespec="minutes") for i in range(n)]
    return [{"latitude": p[0] + .1, "longitude": p[1] - .1, "utc_offset_seconds": fark, "hourly_units": {k: dogrula.beklenen(k) for k in alan},
             "hourly": {"time": t, **{k: [v] * n for k, v in alan.items()}}} for p in P]


NP = [(41.0, 29.0), (60.0, 179.95)]


def _boz(ad):
    y = yanit(NP, {"temperature_2m": 1.0, "wind_speed_10m_member01": 3.0})
    h, u = y[1]["hourly"], y[1]["hourly_units"]
    if ad == "nokta eksik": y.pop()
    if ad == "koordinat": y[1]["latitude"] = 40.0
    if ad == "sıra": y.reverse()
    if ad == "koordinat yok": del y[1]["longitude"]
    if ad == "fahrenheit": u["temperature_2m"] = "°F"
    if ad == "km/sa": u["wind_speed_10m_member01"] = "km/h"
    if ad == "birim yok": del y[1]["hourly_units"]
    if ad == "saat dilimi": y[1]["utc_offset_seconds"] = 0
    if ad == "saatler farklı": h["time"] = h["time"][1:] + ["2026-12-29T00:00"]
    if ad == "kısa sütun": h["temperature_2m"] = h["temperature_2m"][:-1]
    if ad == "alan yok": del h["temperature_2m"]
    if ad == "dün": y = yanit(NP, {"temperature_2m": 1.0}, bas="2026-12-25T00:00")
    if ad == "yarın": y = yanit(NP, {"temperature_2m": 1.0}, bas="2026-12-28T00:00")
    return y


def _oku(y):
    return dogrula.noktalar(y, NP, degisken=["temperature_2m"], tz="Europe/Istanbul", ilk=BUGUN)


def test_saglam_yanit_gecer():
    assert len(_oku(_boz(""))) == 2                                          # 179,95 ile 179,85 ve −179,9 komşudur
    assert dogrula.uzaklik((60, 179.9), (60, -179.9)) < .2


@pytest.mark.parametrize("ad", ("nokta eksik", "koordinat", "sıra", "koordinat yok", "fahrenheit", "km/sa", "birim yok", "saat dilimi", "saatler farklı", "kısa sütun",
                                "alan yok", "dün", "yarın"))
def test_bozuk_yanit_geri_cevrilir(ad):
    with pytest.raises(FetchError):
        _oku(_boz(ad))


@pytest.mark.parametrize("t", ([], ["2026-12-27T00:00"], ["2026-12-27T00:00", "2026-12-27T01:00", "2026-12-27T03:00"], ["2026-12-27T01:00", "2026-12-27T00:00"], ["x", "y"]))
def test_saat_dizisi_bosluksuz(t):
    with pytest.raises(FetchError):
        dogrula.saatler(t)


def test_topluluk_yaniti(monkeypatch):
    P = [Point("a", "A", 41.0, 29.0)]
    A = {f"{v}{m}": 1.0 for v in ("temperature_2m", "precipitation") for m in ("", "_member01", "_member02")}
    y = yanit([(41.0, 29.0)], A)
    monkeypatch.setattr(ensemble, "fetch_json", lambda *a, **k: copy.deepcopy(y))
    oku = lambda: ensemble.load("gem_global", P, 2, ["temperature_2m", "precipitation"])
    assert oku()["a"]["data"]["precipitation"].shape == (3, 48)
    r = durum("Kanada topluluğu (GEM)")
    assert r["durum"] == "kısmi" and "3/21 üye" in r["not"] and r["baslangic"] is None
    assert r["gecerli"][0] == "2026-12-26T21:00+00:00"                       # İstanbul gece yarısı, UTC 21
    y[0]["hourly_units"]["temperature_2m_member02"] = "°F"
    with pytest.raises(FetchError, match="°F"):
        oku()
    assert durum("Kanada topluluğu (GEM)")["durum"] == "eksik"
    y[0]["hourly_units"]["temperature_2m_member02"] = "°C"
    y[0]["hourly"]["precipitation"][3] = None                                # eksik saat sıfır yağış olmaz
    assert np.isnan(oku()["a"]["data"]["precipitation"][0, 3])


# --- kutup rüzgarı ------------------------------------------------------------------------------------

def test_dort_boylam_kusak_sayilmaz():
    L = [{"hourly": {"time": [f"2026-12-27T{h:02}:00" for h in range(24)], "wind_speed_10hPa": [12 if i < 4 else None] * 24, "wind_direction_10hPa": [90] * 24}} for i in range(24)]
    assert stratosphere.daily_zonal_mean(L) == []
    for x in L:
        x["hourly"]["wind_speed_10hPa"] = [12] * 24
    assert stratosphere.daily_zonal_mean(L)[0][1] == pytest.approx(-12)
    L[7]["hourly"]["wind_speed_10hPa"] = [None] * 24                        # 23 boylam da kuşak değildir
    assert stratosphere.daily_zonal_mean(L) == []


def test_her_boylam_gunun_dort_diliminde_olmali():
    t = np.arange(24) + 24 * 20814
    a = np.full((24, 24), 20.0)
    assert stratosphere._kusak(t, a) == [(date(1970, 1, 1) + timedelta(20814), 20.0)]
    b = a.copy(); b[5, 6:] = np.nan                                          # altı saati var ama hepsi gece
    assert stratosphere._kusak(t, b) == []
    c = a.copy(); c[0] = 44.0; c[0, 1::6] = c[0, 2::6] = c[0, 3::6] = np.nan  # seyrek boylam öteki kadar ağırlık taşır
    assert stratosphere._kusak(t, c)[0][1] == pytest.approx(21.0)


def _arsiv(monkeypatch, init, son=5, u=30.0):
    monkeypatch.setattr(stratosphere, "_archive", lambda n: [(BUGUN + timedelta(k), u) for k in range(-20, son)])
    monkeypatch.setattr(om, "kosu", lambda m: {"baslangic": init, "yayin": None})


@pytest.mark.parametrize("an,init,son", (
    ("2026-12-27T00:16+03:00", datetime(2026, 12, 26, 12, tzinfo=UTC), date(2026, 12, 25)),      # İstanbul'da gün başladı, UTC günü sürüyor
    ("2026-12-27T08:41+03:00", datetime(2026, 12, 26, 18, tzinfo=UTC), date(2026, 12, 26)),
    ("2026-12-27T23:59+00:00", datetime(2026, 12, 27, 18, tzinfo=UTC), date(2026, 12, 26)),
    ("2026-12-28T00:00+00:00", datetime(2026, 12, 27, 18, tzinfo=UTC), date(2026, 12, 27)),
    ("2026-12-27T13:15+03:00", datetime(2026, 12, 24, 0, tzinfo=UTC), date(2026, 12, 23)),       # kaynak üç gün gecikmiş: aradaki günler tahmindir
    ("2026-12-27T13:15+03:00", None, date(2026, 12, 26)),
))
def test_bitmemis_gun_gecmis_sayilmaz(monkeypatch, an, init, son):
    monkeypatch.setenv("HAVADRM_SIMDI", an)
    _arsiv(monkeypatch, init)
    r = stratosphere.load()
    assert max(x["date"] for x in r if not x["forecast"]) == son
    k = durum(stratosphere.KAYNAK)
    assert k["baslangic"] == (init.isoformat(timespec="minutes") if init else None) and f"{son:%d.%m.%Y}" in k["not"]
    assert k["durum"] == ("eski" if son == date(2026, 12, 23) else "güncel")


def test_tahmin_gunu_ssw_oldu_dedirtmez(monkeypatch):
    b = date(2027, 1, 20)
    R = sorted({b - timedelta(k): 25.0 for k in range(80)}.items() | {(b, -8.0)} - {(b, 25.0)})
    R = [(d, u) for d, u in dict(R).items()]
    R = sorted((dict(R) | {b: -8.0}).items())
    x = ssw.build(b, R, None, son_tam=b - timedelta(1))
    assert x["olay"] is None and x["asama"] != "oldu" and f"{ssw._tarih(str(b - timedelta(1)))} günü" in x["t"][0]
    assert ssw.build(b, R, None, son_tam=b)["asama"] == "oldu"
    kutup = {b: 99999.0}                                                     # bitmemiş günün yüksekliği de aşağı iniş saydırmaz
    assert ssw.build(b, R, None, kutup=kutup, son_tam=b - timedelta(1))["adim"][2]["d"] == "yok"
    monkeypatch.setenv("HAVADRM_SIMDI", "2027-01-20T00:16+03:00")
    monkeypatch.setattr(stratosphere, "uyeler", lambda *a: (_ for _ in ()).throw(FetchError("yok")))
    monkeypatch.setattr(stratosphere, "kutup", lambda *a: (_ for _ in ()).throw(FetchError("yok")))
    assert "18 Ocak" in ssw.topla(b, R, None, None, [])["t"][0]
    with pytest.raises(FetchError):
        ssw.topla(b, R, None, None, [], son_tam=date.min)                    # bütün günler tahmin


def test_yalniz_tahmin_varsa_simdiki_vorteks_soylenmez():
    S = [{"date": BUGUN + timedelta(k), "u": 30.0 - k, "clim": 30.0, "clim_sd": 10.0, "forecast": True} for k in range(16)]
    assert regime.vortex_summary(S) == {}
    v = lagged.vortex_state(S)
    assert v["now"] is None and v["min_fc"] == 15.0 and "tamamlanmış gün yok" in lagged.summary(BUGUN, S, [])["text"]


# --- AO, NAO, MJO --------------------------------------------------------------------------------------

def _cpc(monkeypatch, init="2026-12-26", son="2026-12-24", bicim="uzun", v=0.0):
    G = [date.fromisoformat(son) - timedelta(k) for k in range(20)][::-1]
    olc = "\n".join(["year,month,day,x"] + [f"{d.year},{d.month},{d.day},{v}" for d in G])
    i = date.fromisoformat(init)
    uzun = "\n".join(["lead,member,time,ao_index,valid_time"] + [f"{k},{m},{init},{v},{i + timedelta(k)}" for k in range(16) for m in range(3)])
    genis = "\n".join(["date,m1,m2"] + [f"{i + timedelta(k)},{v},{v}" for k in range(1, 15)])
    monkeypatch.setattr(tc, "fetch_text", lambda url, **k: (k["kontrol"](t := olc if "cdas" in url else uzun if bicim == "uzun" else genis), t)[1])


def test_guncel_endeks_baslangici_kaybolmaz(monkeypatch):
    _cpc(monkeypatch)
    t = tc.load_all()
    s = report._series(t, [], None, [], BUGUN)["ao"]
    assert s["init"] == "2026-12-26" and s["tahmin"] == "güncel" and s["forecast"][0]["v"] == 0.0       # geçerli sıfır eksik sayılmaz
    n = erken.build({"series": {"ao": s}}, BUGUN)["now"]
    assert any("AO · 24 Aralık ölçümü 0" in x and "26 Aralık başlangıçlı" in x for x in n)
    r = durum("AO")
    assert r["durum"] == "güncel" and r["baslangic"] == "2026-12-26" and r["gecerli"] == ["2026-12-27", "2027-01-10"]


@pytest.mark.parametrize("init,bicim,soz", (("2026-12-20", "uzun", "eski (20 Aralık başlangıçlı)"), ("2026-12-26", "geniş", "başlangıcı bilinmiyor"), ("2026-12-29", "uzun", "eski")))
def test_eski_endeks_tahmini_guncel_gorunmez(monkeypatch, init, bicim, soz):
    _cpc(monkeypatch, init, bicim=bicim)
    t = tc.load_all()
    assert t["ao"]["forecast"] is None and (t["ao"]["init"] is None) == (bicim == "geniş")
    s = report._series(t, [], None, [], BUGUN)
    e = erken.build({"series": s}, BUGUN)["now"]
    assert soz in " ".join(e) and erken.index_week(s["ao"], BUGUN, BUGUN) is None
    k = {c["key"]: c for c in explain.signal_cards(t, None, {}, {}, {}, {"sst": 9.0, "source": "x"})}["ao"]
    assert k["forecast_mean"] is None and "kullanılmadı" in k["text"] and durum("AO")["durum"] == "eski"


def test_eski_ve_gelecekten_olcum(monkeypatch):
    _cpc(monkeypatch, son="2026-12-20")
    k = {c["key"]: c for c in explain.signal_cards(tc.load_all(), None, {}, {}, {}, {"sst": 9.0, "source": "x"})}["ao"]
    assert k["text"].startswith("Ölçüm eski: son değer 7 gün") and durum("AO")["durum"] == "eski"
    _cpc(monkeypatch, son="2026-12-30")
    assert tc.load_all()["ao"]["observed"][-1][0] == BUGUN
    satir = "{} {} {} 0.5 0.5 5 0.7 x\n"
    monkeypatch.setattr(mjo, "fetch_text", lambda *a, **k: satir.format(2026, 12, 25) + satir.format(2027, 1, 3))
    assert [r["date"] for r in mjo.load()] == [date(2026, 12, 25)] and durum("MJO (RMM)")["durum"] == "güncel"


# --- deniz sıcaklığı ----------------------------------------------------------------------------------------

def _deniz(v=9.4, **k):
    return yanit((SEA_POINT, *SEA_YOL), {"sea_surface_temperature": v}, n=96, bas="2026-12-24T00:00", **k)


def test_deniz_olcumu(monkeypatch):
    monkeypatch.setattr(marine, "fetch_json", lambda *a, **k: _deniz())
    assert marine.load() == {"sst": pytest.approx(9.4), "yol": 9.4, "source": "Open-Meteo Marine (son 3 gün)"} and durum(marine.KAYNAK)["durum"] == "güncel"


@pytest.mark.parametrize("ad", ("kesinti", "°F", "°F etiketsiz", "seyrek", "eski tarih", "saat dilimi"))
def test_bozuk_deniz_verisi_iklim_normaline_doner(monkeypatch, ad):
    y = _deniz(49.0 if "°F" in ad else 9.4, fark=0 if ad == "saat dilimi" else 10800)
    if ad == "°F": y[0]["hourly_units"]["sea_surface_temperature"] = "°F"
    if ad == "seyrek": y[0]["hourly"]["sea_surface_temperature"][5:] = [None] * 91
    if ad == "eski tarih":
        for x in y: x["hourly"]["time"] = [t.replace("2026-12", "2026-11") for t in x["hourly"]["time"]]

    def get(*a, **k):
        if ad == "kesinti":
            raise FetchError("yok")
        return y
    monkeypatch.setattr(marine, "fetch_json", get)
    x = marine.load()
    assert x["yedek"] and x["sst"] == marine.climatology(BUGUN) and durum(marine.KAYNAK)["durum"] == "yedek"


def test_iklim_normali_butun_ekranlarda_yazar():
    y, g = marine.yedek(), {"sst": 10.0, "yol": None, "source": "Open-Meteo Marine (son 3 gün)"}
    e = {"p_sea_effect": .5, "t850_min_mean": -9., "t2_min_mean": 1., "t2_max_mean": 2., "p_cold": .5, "p_soguk_yagis": .3, "p_snow": .3, "precip_mean": 2.}
    now = datetime(2026, 12, 27, 10, tzinfo=UTC)
    m = lambda t850, wd: {"GFS": {now + timedelta(hours=i): {"t850": t850, "wd850": wd, "ws850": 10.0, "mm": 0.2} for i in range(80)}}
    gun = [{"date": str(BUGUN + timedelta(i)), "lead": i, "ens": e} for i in range(11)]

    def metinler(s):
        return {"sebep": " ".join(r["t"] for r in explain.ensemble_reasons(e, s)), "kart": explain.signal_cards({}, None, {}, {}, {}, s)[-1]["text"],
                "izle": " ".join(commentary._watch([], [], [], s)), "adım": watch.build({"days": gun, "sst": s})["steps"][-1]["now"],
                "uzman": " ".join(json.dumps(x, ensure_ascii=False) for x in uzman.build({"days": gun, "karar": {}, "sst": s})["malzeme"]),
                "erken": " ".join(erken.build({"sst": s}, BUGUN)["now"]),
                "bant var": yaklasan.deniz_etkisi(m(-9., 30.), s["sst"], now, yedek=marine.yedek_mi(s))["metin"],
                "bant yok": yaklasan.deniz_etkisi(m(5., 200.), s["sst"], now, yedek=marine.yedek_mi(s))["metin"]}
    A, B = metinler(y), metinler(g)
    assert [k for k, t in A.items() if "iklim normali" not in t] == [] and [k for k, t in B.items() if "iklim normali" in t] == []


# --- haftalık tahmin, arşiv alanları -----------------------------------------------------------------------------

def _haftalik(P, ilk="2026-12-21"):
    t = [str(date.fromisoformat(ilk) + timedelta(7 * i)) for i in range(7)]
    B = {"pressure_msl_anomaly": "hPa", "temperature_2m_anomaly": "K", "precipitation_anomaly": "mm", "snowfall_mean": "cm", "snowfall_anomaly": "cm"}
    return [{"latitude": p.lat, "longitude": p.lon, "utc_offset_seconds": 10800, "weekly_units": dict(B), "weekly": {"time": list(t), **{v: [0.0] * 7 for v in B}}} for p in P]


def test_haftalik_tahmin_her_noktanin_haftasini_dogrular(monkeypatch):
    P = [MAIN_POINT, Point("b", "", 60.0, 30.0)]
    dene = lambda y: (monkeypatch.setattr(seasonal, "fetch_json", lambda *a, **k: y), seasonal._api(P))[1]
    assert dene(_haftalik(P))["weeks"][0] == date(2026, 12, 21)
    y = _haftalik(P); y[1]["weekly"]["time"] = _haftalik(P, "2026-12-28")[1]["weekly"]["time"]
    z = _haftalik(P); z[1]["weekly_units"]["temperature_2m_anomaly"] = "°F"
    for bozuk in (y, z, _haftalik(P, "2026-12-22"), _haftalik(P, "2027-01-11"), _haftalik(P)[:1], _haftalik(P[::-1])):
        with pytest.raises(FetchError):
            dene(bozuk)


def test_arsivde_birim_ve_izgara(monkeypatch):
    a = np.full((2, 100), 271.0)
    with pytest.raises(FetchError, match="birim"):
        om._birim("temperature_2m", a)                                       # K
    b = np.full((2, 100), 1.0); b[0, 0] = 999.0
    x = om._birim("temperature_2m", b)
    assert np.isnan(x[0, 0]) and np.nansum(x) == 199.0                       # tek bozuk değer eksik olur, sıfır değil

    class R:
        shape = (100, 200, 481)

        def __getitem__(self, k):
            return np.zeros(481)
    monkeypatch.setattr(om, "_open", lambda p: R())
    with pytest.raises(FetchError):
        om.series([("ncep_gfs025", "temperature_2m")], [MAIN_POINT], datetime(2026, 12, 26, tzinfo=UTC), datetime(2026, 12, 27, tzinfo=UTC))
    monkeypatch.setattr(om, "_open", lambda p: (_ for _ in ()).throw(FileNotFoundError("yok")))
    assert om.yuzey("ncep_gfs013", [MAIN_POINT]) == [None]                   # okunamayan yükseklik 0 m değildir


def test_kosu_ani_okunamazsa_bos_kalir(monkeypatch):
    monkeypatch.setattr(om, "fetch_json", lambda *a, **k: {"last_run_initialisation_time": 1798329600, "last_run_availability_time": 1798350444})
    assert om.kosu("ncep_gfs025") == {"baslangic": datetime(2026, 12, 27, tzinfo=UTC), "yayin": datetime(2026, 12, 27, 5, 47, 24, tzinfo=UTC)}
    for bozuk in ({}, [], {"last_run_initialisation_time": "x"}):
        monkeypatch.setattr(om, "fetch_json", lambda *a, **k: bozuk)
        assert om.kosu("ncep_gfs025") == {"baslangic": None, "yayin": None}


def test_eksik_kosu_saklanmaz(tmp_path):
    say = []
    f = lambda v: lambda: (say.append(1), np.array([1.0, v]))[1]
    arsiv.sakla("x", f(np.nan)), arsiv.sakla("x", f(2.0)), arsiv.sakla("x", f(3.0))
    assert len(say) == 2 and arsiv.sakla("x", f(9.0)).tolist() == [1.0, 2.0]


def test_grib_birimi():
    ec = pytest.importorskip("eccodes")
    h = ec.codes_grib_new_from_samples("regular_ll_pl_grib2")
    ec.codes_set(h, "shortName", "t")
    m = ec.codes_get_message(h)
    assert arsiv._decode(m, ((41.0, 29.0),), "K").shape == (1,)
    with pytest.raises(ValueError, match="birim"):
        arsiv._decode(m, ((41.0, 29.0),), "m s**-1")


# --- saatlik veri ve gözlem ----------------------------------------------------------------------------------------

def test_esit_bolunen_yagis_soylenir(monkeypatch):
    t = datetime(2026, 12, 27, tzinfo=UTC)
    monkeypatch.setattr(hourly, "_api", lambda P: (_ for _ in ()).throw(FetchError("api.open-meteo.com: istek limiti aşıldı (HTTP 429)")))
    monkeypatch.setattr(hourly, "_archive", lambda P: {"a": {"ECMWF": {t: {}}, "GFS": {t: {}}}})
    monkeypatch.setattr(om, "kosu", lambda m: {"baslangic": None, "yayin": None})
    hourly.open_meteo([Point("a", "A", 41.0, 29.0)])
    r = durum(hourly.KAYNAK)
    assert hourly.ESIT == {"ECMWF": 3} and r["durum"] == "yedek" and "429" in r["not"] and "ECMWF 3 saatlik toplam" in r["not"] and "GFS başlangıcı bilinmiyor" in r["not"]
    monkeypatch.setattr(hourly, "_api", lambda P: {"a": {"ECMWF": {t: {}}}})
    hourly.open_meteo([Point("a", "A", 41.0, 29.0)])
    assert hourly.ESIT == {} and durum(hourly.KAYNAK)["durum"] == "kısmi"


def test_olculmeyen_ruzgar_sakin_sayilmaz(monkeypatch):
    d = {"tmpf": 32.0, "sknt": None, "utc_valid": "2026-12-27T10:00:00Z", "raw": "LTBA 271000Z 9999 00/M02 Q1016", "drct": None}
    monkeypatch.setattr(florya.httpx, "get", lambda u, **k: httpx.Response(200, json={"data": [d]}, request=httpx.Request("GET", u)))
    x = florya.havalimani()
    assert x["ruzgar"] is None and x["hissedilen"] is None
    d["sknt"] = 0
    assert florya.havalimani()["ruzgar"] == 0 and florya.havalimani()["hissedilen"] == 0.0       # ölçülmüş sıfır sıfırdır


def test_ana_kosudaki_bosluk_doldurulmaz(monkeypatch):
    ts = [datetime(2026, 12, 27, 3) + timedelta(hours=6 * i) for i in range(20)]
    t = np.arange(120.0) + datetime(2026, 12, 27, tzinfo=UTC).timestamp() / 3600
    v = np.full((1, 120), 5.0); v[0, :8] = np.nan; v[0, 40:60] = np.nan
    monkeypatch.setattr(diyagram.om, "series", lambda j, *a: {j[0]: (t, v)})
    x = diyagram.main_run("ncep_gfs025", ts)
    assert x[0] is None and x[8] is None and x[3] == 50


# --- sekiz gösterge --------------------------------------------------------------------------------------------------

def test_sekiz_gosterge_durum_listesinde():
    T = datetime(2026, 12, 27, 10, tzinfo=UTC)
    q = {"read": T.isoformat(), "published": "2026-12-08T14:00:00+00:00", "data": {"valid": "2026-11-30", "period": "x", "value": 0.0, "unit": "m/s", "source": "NOAA CPC", "family": "QBO", "run": None}}
    veri43.durum(veri43.summary({"qbo30": q}, T))
    K = {r["ad"]: r for r in kaynak.liste()}
    assert set(K) == set(veri43.NAMES.values()) and len(K) == 8
    r = K["QBO · 30 hPa"]
    assert r["durum"] == "güncel" and r["yayin"].startswith("2026-12-08") and r["gecerli"][1] == "2026-11-30" and r["baslangic"] is None
    assert K["İstanbul · Nem taşınımı"]["durum"] == "eksik"
    veri43.durum(veri43.summary({"qbo30": q}, T + timedelta(days=5)))
    assert durum("QBO · 30 hPa")["durum"] == "eski"


def test_gosterge_dolu_kotaya_sormaz(monkeypatch):
    net.kota_yaz("api.open-meteo.com", "Daily API request limit exceeded")
    monkeypatch.setattr(veri43.httpx, "Client", lambda **k: pytest.fail("istek yapılmamalı"))
    assert "İstek sınırı" in veri43.one("ivt", datetime(2026, 12, 27, 10, tzinfo=UTC), {}, veri43.download)["error"]
