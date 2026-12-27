"""MJO'nun önden uyarısı."""
from datetime import date, timedelta

from havadrm.analysis import hareket, mjo_uyari as u, sistem_takip

T = date(2026, 12, 24)


def _rmm(f, son=T - timedelta(2)):
    return [{"date": d, "phase": f(d)[0], "amp": f(d)[1]} for i in range(60, -1, -1) if (d := son - timedelta(i))]


def test_guclu_erken_faz_fren_sayilir_ve_ne_zaman_kalktigi_soylenir():
    m = u.build(_rmm(lambda d: (3, 2.5) if d <= date(2026, 12, 19) else (2, .4)), T)
    assert m["donem"][0]["d"] == "−" and m["donem"][0]["end"] == "2027-01-09" and "9 Ocak gününe kadar fren" in m["b"] and "fren kalkıyor" in m["t"]
    assert "zayıf (genlik 0,4)" in m["simdi"] and max(m["gun"]) == "2027-01-12"                 # son ölçümden 21 gün ötesine söz yok
    assert "Aleyhte" in u.kisa(m, date(2027, 1, 5)) and "26 Aralık" in u.kisa(m, date(2027, 1, 16))


def test_gec_faz_destek_ama_kar_sozu_yok():
    m = u.build(_rmm(lambda d: (6, 1.8)), T)
    assert "biraz lehte" in m["b"] and m["donem"][0]["d"] == "+" and "kar demek değil" in m["donem"][0]["t"] and "6. faz, genlik 1,8" in m["simdi"]


def test_zayif_mjo_celiskili_faz_ve_eksik_veri():
    assert u.build(_rmm(lambda d: (7, .6)), T)["b"] == "MJO şu an yön göstermiyor" and u.build([], T) is None
    M = {T: {"phase": 6, "amp": 2.0}, T - timedelta(7): {"phase": 3, "amp": 2.0}}
    assert u.gun(M, T + timedelta(14)) == ("·", True)                                          # iki gecikme ters yönde: yön yok
    assert u.gun(M, T + timedelta(21)) == ("+", False) and u.gun(M, T + timedelta(30)) is None


def test_ileride_baslayan_fren_bugunden_baslatilmaz():
    m = u.build(_rmm(lambda d: (3, 2.0) if d >= date(2026, 12, 18) else (3, .3)), T)
    assert m["b"].startswith("MJO fren yapacak") and m["donem"][0]["start"] == "2027-01-01"


def test_olculmeyen_aya_soz_soylenmez():
    b = date(2027, 2, 20)
    m = u.build(_rmm(lambda d: (3, 2.0), b - timedelta(2)), b)
    assert max(m["gun"]) == "2027-02-28" and u.kisa(m, date(2027, 3, 5)) is None


def test_takip_karti_ve_telefon_haberi_mjoyu_soyler():
    S = {"kosu": "2026-12-23", "olay": [{"id": 1, "durum": "açık", "ilk": "2027-01-05", "orta": "2027-01-05", "z": [0] * 8, "p": {"ural": 2}, "iz": [["2026-12-23", 5, "2027-01-05"]], "kacan": 0}]}
    m = u.build(_rmm(lambda d: (3, 2.5)), T)
    assert "Aleyhte" in sistem_takip.belge(S, [], T, m)["acik"][0]["mjo"] and sistem_takip.belge(S, [], T)["acik"][0]["mjo"] is None
    w = {"start": "2027-01-04", "end": "2027-01-10", "ad": "4–10 Ocak", "duzey": "hareketli", "avrupa": "aynı", "kar": {"p": .4, "n": .25}, "mjo": "−",
         "isaret": [{"k": k, "ad": k, "g": 2, "kar": 2.0, "ec": "+"} for k in ("balkan", "ncp", "rusya")], "puan": 6}
    g = [{"date": "2026-12-20", "kosu": "2026-12-20", "hareket": {"2027-01-04": [6]}}]
    assert hareket.haber({"kosu": "2026-12-23", "ec_kosu": "2026-12-23", "haftalar": [w]}, g, bugun=T).endswith("MJO ise aleyhte.")
