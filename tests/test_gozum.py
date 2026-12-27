"""Gözüm bu haftada: hafta seçimi, nedenler ve dürüst "kritik hafta yok" sözü"""
from datetime import date, timedelta

from havadrm.analysis import candidate, gozum

BUGUN = date(2026, 12, 23)


def _h(bas, duzey="olağan", puan=2, yon="aynı", iz=(2, 2), isaret=None, avrupa=None, destek=("NCEP",), karsi=()):
    return {"start": bas, "duzey": duzey, "puan": puan, "yon": yon, "iz": [[str(BUGUN - timedelta(3 * i)), p] for i, p in zip(range(len(iz) - 1, -1, -1), iz)],
            "isaret": isaret or [], "avrupa": avrupa, "guven": "aday", "karar": {"destek": list(destek), "karsi": list(karsi)}}


def _w(bas, hp=.24, hbase=.30, one=False, why=("Takvim uygun: x.",), missing=()):
    return {"start": bas, "hp": hp, "hbase": hbase, "one_cikan": one, "why": list(why), "missing": list(missing), "desen": []}


def _snow(H, W):
    return {"generated": "2026-12-23T21:18+03:00", "hareket": {"haftalar": H}, "commentary": {"haftalar": W}}


def test_isaret_yoksa_kritik_denmez():
    g = gozum.build(_snow([_h("2027-01-04"), _h("2027-01-11", "izlemede")], [_w("2027-01-11"), _w("2027-01-18", one=True, missing=["ECMWF altında."])]))
    assert g["duzey"] == "sakin" and g["baslik"] == "Şu an kritik hafta yok" and g["start"] == "2027-01-18"
    assert "18–24 Ocak" in g["alt"] and "takvim" in g["alt"] and g["eksik"] == ["ECMWF altında."] and not g["uzunu"]


def test_hareketli_hafta_one_gecer_ve_nedenini_yazar():
    I = [{"ad": "Ural bloğu", "ne": "Sibirya soğuğunu batıya iter", "g": 2, "kar": 1.6, "ec": "+"}]
    g = gozum.build(_snow([_h("2027-01-04", "hareketli", 7, "güçleniyor", (3, 5, 7), I, destek=("NCEP", "ECMWF")), _h("2027-01-11", "kıpırdanma", 5)], [_w("2027-01-18", one=True, hp=.5)]))
    assert g["start"] == "2027-01-04" and g["duzey"] == "kritik" and "kritik" in g["baslik"] and "12 gün kaldı" in g["alt"]
    assert g["neden"][0] == {"d": "+", "t": "Ural bloğu, belirgin: Sibirya soğuğunu batıya iter. Avrupa modeli de görüyor."}
    assert g["gidis"]["d"] == "+" and "3 → 5 → 7" in g["gidis"]["t"] and not any("Hareket puanı 6" in x["ne"] for x in g["izle"])


def test_tek_modelin_hareketli_haftasi_kritik_degildir():
    for k in ({}, {"destek": ("NCEP", "ECMWF"), "karsi": ("ECCC",)}):
        g = gozum.build(_snow([_h("2027-01-04", "hareketli", 7, "güçleniyor", (3, 5, 7), **k)], []))
        assert g["start"] == "2027-01-04" and g["duzey"] == "kıpırdanma" and "doğrulamadı" in g["alt"] and "kritik" not in g["baslik"]


def test_avrupa_modeli_normalin_ustundeyse_erken_isaret():
    g = gozum.build(_snow([], [_w("2027-01-11", one=True), _w("2027-01-25", hp=.42, hbase=.33)]))
    assert g["duzey"] == "erken işaret" and g["start"] == "2027-01-25" and "boşa çıkar" in g["alt"]


def test_gidis_onceki_raporlardan():
    P = [{"date": "2026-12-22", "hafta": {"2027-01-18": [.15, .3]}, "gozum": ["2027-01-18", "sakin"]}, {"date": "2026-12-21", "hafta": {}, "gozum": ["2027-01-18", "sakin"]},
         {"date": "2026-12-23", "hafta": {"2027-01-18": [.9, .3]}}]
    t = gozum.build(_snow([], [_w("2027-01-18", one=True)]), P)["gidis"]
    assert t["d"] == "+" and "%15, şimdi %24" in t["t"] and "Önceki 2 raporda" in t["t"]
    assert gozum.build(_snow([], [_w("2027-01-18", one=True)]))["gidis"] is None and gozum.build(_snow([], [])) is None


def test_izlenecek_tarihi_gecenleri_yazmaz():
    pzt = date(2027, 1, 18)
    assert len(candidate.izlenecek(pzt, BUGUN)) == 4
    yakin = candidate.izlenecek(pzt, date(2027, 1, 14))
    assert [x["t"] for x in yakin] == ["14–15 Ocak", "14–16 Ocak"] and candidate.izlenecek(pzt, date(2027, 1, 17)) == []
