"""Son saat ve kapsam (7A.2): İstanbul gününün anlık saatleri 00–23, birikim damgaları 01–24. Değerler YAPAYDIR; yükleyiciler gerçektir."""
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from havadrm import dogrula, gunluk35
from havadrm.analysis import analiz35, diyagram, snow, yorum
from havadrm.config import POINTS
from havadrm.sources import ensemble, om
from tests.test_kosu_kimligi import T, U, iso, kur

SON = date(2027, 1, 10)                      # 27 Aralık'tan başlayan 15 günün sonuncusu
GECE = datetime(2027, 1, 11)


def son_saatte_kar(uye, an):
    """Yalnız `uye` numaralı üyede, `an`da biten 6 saatte kar; hava her yerde soğuk. ECMWF birikimi koşunun başından beri toplamdır."""
    def deger(f, r, m, t, dt):
        kar = m == uye and t >= an
        return {"t850": 263.0, "t2": 271.0, "td": 270.0, "tp": .012 * kar, "sf": .012 * kar}.get(f, 0.0)
    return deger


# --- arşiv yolu ---------------------------------------------------------------------------------------------

def test_on_bes_gunluk_pencere_tam_gun_verir(monkeypatch, tmp_path):
    kur(monkeypatch, tmp_path, son_saatte_kar(4, U(1, 11, 0, 2027)), "ecmwf_ifs025", [(U(12, 27, 0), 360), (U(12, 26, 12), 360), (U(12, 26, 0), 360)])
    P = ensemble.load("ecmwf_ifs025", forecast_days=15)
    r = P["merkez"]
    assert r["times"][0] == datetime(2026, 12, 27) and r["times"][-1] == GECE and len(r["times"]) == 15 * 24 + 1 == len(set(r["times"]))
    G = snow.model_daily(P, 10, True)
    assert sorted(G) == [date(2026, 12, 27) + timedelta(i) for i in range(15)]                       # yılbaşını aşar; son damga yeni gün açmaz
    assert {x["saat"] for x in G.values()} == {24} and max(ensemble.gun_kosulari(r)) == SON
    # 11 Ocak 00Z'de biten 6 saat = 10 Ocak 21.00 – 11 Ocak 03.00: üç saati 10 Ocak'ındır
    assert [d for d, x in G.items() if x["p_snow"]] == [SON] and np.flatnonzero(G[SON]["_uye"]["kar"]).tolist() == [4]
    toplam = np.nansum(r["data"]["precipitation"][4])
    assert toplam == pytest.approx(6.0) and G[SON]["snow_mean_point"]["merkez"] * 20 == pytest.approx((6 * .7 + 9 * .7) / 2)       # gece yarısı bir kez sayılır; modelin karı 12 saatlik dönemdir, 9 saati bu gündedir


def test_kosu_yetmiyorsa_son_damga_uydurulmaz(monkeypatch, tmp_path):
    """26 Aralık 12Z koşusu 10 Ocak 15.00'te biter: gün yarım kalır, tam gün gibi yazılmaz."""
    kur(monkeypatch, tmp_path, son_saatte_kar(4, U(1, 11, 0, 2027)), "ecmwf_ifs025", [(U(12, 26, 12), 360), (U(12, 26, 0), 360)])
    P = ensemble.load("ecmwf_ifs025", forecast_days=15)
    assert P["merkez"]["times"][-1] == datetime(2027, 1, 10, 23) and max(snow.model_daily(P, 10)) == date(2027, 1, 9)


# --- API yolu -------------------------------------------------------------------------------------------------

def api(monkeypatch, son_damga: bool, gun=15, kar=GECE):
    """Yanıt biçimi Open-Meteo'nunki; istenen gün sayısı kadar damga döner, kaynağın ufkundan sonrası boştur."""
    istek = []

    def get_json(url, params, **k):
        istek.append(params)
        t0, n = datetime(2026, 12, 27), 24 * int(params["forecast_days"])
        T_ = [t0 + timedelta(hours=i) for i in range(n)]
        bitis = GECE if son_damga else GECE - timedelta(hours=1)
        out = []
        for a, b in zip(params["latitude"].split(","), params["longitude"].split(",")):
            h = {"time": [t.isoformat(timespec="minutes") for t in T_]}
            for v in params["hourly"].split(","):
                for m in range(10):
                    taban = {"temperature_2m": -2, "dew_point_2m": -3, "temperature_850hPa": -9}.get(v, 0.0)
                    h[v if m == 0 else f"{v}_member{m:02d}"] = [None if t > bitis else {"precipitation": 2.0, "snowfall": 1.4}.get(v, taban) if m == 3 and t == kar else taban for t in T_]
            out.append({"latitude": float(a), "longitude": float(b), "utc_offset_seconds": 10800, "hourly": h, "hourly_units": {k: dogrula.beklenen(k) for k in h}})
        return out
    monkeypatch.setenv("HAVADRM_SIMDI", U(12, 27, 13).isoformat())
    monkeypatch.setattr(ensemble, "fetch_json", get_json)
    monkeypatch.setattr(om, "api_kosu", lambda *a: {"baslangic": U(12, 27, 0), "yayin": None})
    return ensemble.load(ensemble.AIFS[0], points=POINTS, forecast_days=gun), istek


def test_api_son_gece_yarisi_varsa_kullanilir(monkeypatch):
    P, istek = api(monkeypatch, True)
    r = P["merkez"]
    assert {x["forecast_days"] for x in istek} == {16} and r["times"][-1] == GECE and len(r["times"]) == 15 * 24 + 1
    G = snow.model_daily(P, 10)
    assert max(G) == SON and (G[SON]["saat"], G[SON]["p_snow"]) == (24, .1)
    assert ensemble.gun_kosulari(r)[SON] == iso(U(12, 27, 0))


@pytest.mark.parametrize("kar,gosteren", [(GECE, 0), (GECE - timedelta(hours=3), 1)])
def test_api_son_saat_yoksa_sifir_kesin_sonuc_degil(monkeypatch, kar, gosteren):
    P, _ = api(monkeypatch, False, kar=kar)
    assert P["merkez"]["times"][-1] == GECE - timedelta(hours=1)
    G = snow.model_daily(P, 10, True)
    assert G[SON]["saat"] == 23
    tam = {d: r | {"p_snow": .4} for d, r in G.items()}
    for r in tam.values():
        r["saat"] = 24
    e = snow.combine_models({"A": tam, "B": G})[SON]
    assert e["p_snow"] == .4 and list(e["models"]) == ["A"] and e["eksik"] == {"B": {"saat": 23, "gosteren": gosteren, "uye": 10}}       # eksik model ne oy ne karşı oy
    assert SON not in snow.combine_models({"B": G}) and "eksik" not in snow.combine_models({"A": tam, "B": G})[SON - timedelta(1)]
    ham = {"kar": {"ECMWF AIFS ENS": G}}
    bugun = date(2026, 12, 27)
    g = gunluk35.urunler(ham, bugun)["aifs"]["gun"]
    assert "kar" not in g[str(SON)] and g[str(SON)]["soguma"] == [10, 10] and g[str(SON - timedelta(1))]["kar"] == [0, 10]
    d = analiz35.donem({"uyeler": gunluk35.uyeler(ham, bugun), "kaynaklar": []}, "aifs", "kar", "2027-01-08", "2027-01-10")
    assert (d["gosteren"], d["gostermeyen"], d["bilinmiyor"], d["kismi_gun"]) == (gosteren, 0, 10 - gosteren, {"2027-01-10": 23})


def test_eksik_saat_gun_yorumunda_aciklanir(monkeypatch):
    P, _ = api(monkeypatch, False)
    G = snow.model_daily(P, 10)
    tam = {d: r | {"saat": 24} for d, r in G.items()}
    e = snow.combine_models({"NCEP GEFS": tam, "ECMWF AIFS ENS": G})[SON]
    y = yorum.daily({"date": str(SON), "ens": e, "p": .1, "lead": 14}, {"NCEP GEFS": tam, "ECMWF AIFS ENS": G})
    assert "ECMWF AIFS ENS bu günün yalnız 23 saatini veriyor, ortalamaya katılmadı" in y["text"] and "kalanı bilinmiyor" in y["text"] and y["models"] == ["NCEP GEFS"]


def test_diyagram_saati_eksik_gune_yuzde_yazmaz(monkeypatch):
    for son, var in ((True, True), (False, False)):
        r = api(monkeypatch, son)[0]["merkez"]
        kh = diyagram.kar_yagisi(r["data"])
        g = diyagram.kar_ozeti(diyagram.six_hourly(r)[0], diyagram.six_hourly(r, kh)[2], (r["times"], kh, diyagram.bilinen_saat(r)))["karg"]
        assert (str(SON) in g) is var and g[str(SON - timedelta(1))] == [] and (not var or g[str(SON)] == [3])


def test_uzun_istekte_api_siniri_asilmaz(monkeypatch):
    _, istek = api(monkeypatch, True, 35)
    assert {x["forecast_days"] for x in istek} == {35}


# --- kısa özet ------------------------------------------------------------------------------------------------

def test_kisa_ozet_uc_sayiyi_birlikte_verir():
    from tests.test_gunluk35 import _sayimli
    G = _sayimli([3, 4])
    for d, r in G["uyeler"]["gefs16"]["ist"].items():
        r["saat"] = 23
    m = analiz35.metin(analiz35.analiz(G))
    b = m.split("üye hesabı".upper())[0] if "ÜYE HESABI" in m else m
    assert "gösteriyor, 0 göstermiyor" in b and "bilinmiyor)" in b, m[:1500]
