"""Sistem takibi: kimlik, kayma, kapanma ve aynı koşunun iki kez sayılmaması."""
from datetime import date, timedelta

import numpy as np

from havadrm.analysis import hareket, sistem_takip as st
from havadrm.app_data import takip

R = date(2026, 12, 16)
HEDEF = date(2027, 1, 7)


def pen(run, gucler, merkez=HEDEF):
    """Hedefin çevresinde verilen puanlarla, başka yerde boş pencereler."""
    out = []
    for lead in range(8, 33):
        c = run + timedelta(lead)
        p = {k: gucler.get(k, 0) if c == merkez else 0 for k in st.K}
        out.append({"c": c, "lead": lead, "p": p, "z": [float(v) - .3 for v in p.values()]})
    return out


GUC = {"balkan": 2, "ncp": 2}


def test_ayni_kosu_ikinci_kez_sayilmaz():
    a = st.guncelle(None, R, pen(R, GUC))
    assert st.guncelle(a, R, pen(R, {"balkan": 2, "ncp": 2, "oluk": 2})) == a
    assert st.guncelle(a, R - timedelta(1), pen(R, {})) == a
    assert [o["iz"] for o in a["olay"]] == [[["2026-12-16", 4, "2027-01-07"]]]


def test_iki_gun_kayan_ayni_kimlikte_kalir_ilk_aralik_korunur():
    a = st.guncelle(None, R, pen(R, GUC))
    b = st.guncelle(a, R + timedelta(3), pen(R + timedelta(3), {"balkan": 2, "ncp": 2, "sirt": 1}, HEDEF + timedelta(2)))
    o, = b["olay"]
    assert (o["id"], o["ilk"], o["orta"]) == (1, "2027-01-07", "2027-01-09")
    x, = st.belge(b, [], R + timedelta(3))["acik"]
    assert x["kayma"] == "2 gün gecikti" and "4–10 Ocak görünüyordu" in x["ilk"]


def test_dort_gun_kayan_ya_da_benzemeyen_yeni_sistemdir():
    a = st.guncelle(None, R, pen(R, GUC))
    n = R + timedelta(3)
    assert len(st.guncelle(a, n, pen(n, GUC, HEDEF + timedelta(4)))["olay"]) == 2
    assert len(st.guncelle(a, n, pen(n, {"blok": 2, "ural": 2}, HEDEF + timedelta(1)))["olay"]) == 2


def test_ilk_tarihten_toplam_kayma_sinirli():
    S = None
    for i in range(4):
        r = R + timedelta(i)
        S = st.guncelle(S, r, pen(r, GUC, HEDEF + timedelta(2 * i)))
    assert [o["ilk"] for o in S["olay"]] == ["2027-01-07", "2027-01-13"]


def test_dususu_gizlemez_iki_kosuda_kapanir():
    S = None
    for i, p in enumerate((GUC, {}, {"balkan": 2, "ncp": 2, "sirt": 1})):
        S = st.guncelle(S, R + timedelta(i), pen(R + timedelta(i), p))
    o, = S["olay"]
    assert [x[1] for x in o["iz"]] == [4, 0, 5] and o["durum"] == "açık"
    assert st._gidis(o) == "Son koşuda puanı 0'dan 5'e çıktı; ilk göründüğünden 1 puan yüksek, arada 0'a kadar inmişti."
    for i in (3, 4):
        S = st.guncelle(S, R + timedelta(i), pen(R + timedelta(i), {}))
    assert S["olay"][0]["durum"] == "kapandı" and len(S["olay"][0]["iz"]) == 5
    b = st.belge(S, [], R + timedelta(4))
    assert not b["acik"] and "Kapandı" in b["biten"][0]["son"] and b["ozet"]["b"].startswith("İzlemeye değer")


def test_eksik_kosu_kayip_sayilmaz():
    a = st.guncelle(None, R, pen(R, GUC))
    b = st.guncelle(a, R + timedelta(1), [])
    assert b["olay"][0]["kacan"] == 0 and b["olay"][0]["durum"] == "açık"


def test_yaklasan_ve_sonuc():
    a = st.guncelle(None, R, pen(R, GUC))
    r = HEDEF - timedelta(7)
    S = st.guncelle(a, r, pen(r, {}))
    assert S["olay"][0]["durum"] == "yaklaştı"
    gun = {str(HEDEF + timedelta(i)): 0.0 for i in range(-3, 4)}
    assert "kar" not in st.sonucla(S, {k: v for k, v in list(gun.items())[1:]})["olay"][0]       # eksik gözlemde sonuç yok
    assert st.sonucla(S, gun | {str(HEDEF): 2.0})["olay"][0]["kar"] is True


def test_avrupa_verisi_yoksa_karsilastirilamadi():
    a = st.guncelle(None, R, pen(R, GUC))
    assert "karşılaştıramadım" in st.belge(a, [], R)["acik"][0]["avrupa"]["t"]
    ec = [{"start": "2027-01-04", "end": "2027-01-10", "z": {"balkan": 3.0, "ncp": -1.0}}]
    t = st.belge(a, ec, R)["acik"][0]["avrupa"]["t"]
    assert "2 işaretten 2" in t and "Gördüğü: Balkanlarda soğuk." in t and "Görmediği: kuzeyli akış." in t


def test_pencere_yedi_gunu_ister():
    G = [R + timedelta(i) for i in range(5, 36)]
    ham = {k: np.zeros((3, len(G))) for k in hareket.tablo()["isaret"]}
    assert [w["lead"] for w in st.pencereler(ham, R, G)] == list(range(8, 33))
    assert st.pencereler({k: v[:, :6] for k, v in ham.items()}, R, G[:6]) == []


def test_kayit_gecmisten_surer_ve_kosu_yoksa_korunur():
    P = lambda r, m=HEDEF: {"kosu": str(r), "P": [w | {"c": str(w["c"])} for w in pen(r, GUC, m)]}
    S, _ = takip({"pen": [P(R)]}, [], [], None, R)
    n = R + timedelta(1)
    S2, b = takip({"pen": [P(R), P(n, HEDEF + timedelta(1))]}, [], [{"date": str(R), "takip": S}], None, n)
    assert len(S2["olay"][0]["iz"]) == 2 and b["acik"][0]["id"] == 1
    assert takip(None, [], [{"date": str(R), "takip": S}], None, n) == (S, None)


def test_haber_ayni_kosudan_iki_raporu_iki_kanit_saymaz():
    w = {"start": "2027-01-04", "ad": "4–10 Ocak", "duzey": "hareketli", "avrupa": "destekliyor", "kar": {"p": .5, "n": .25},
         "isaret": [{"ad": "Balkanlarda soğuk", "g": 2, "kar": 2.0}, {"ad": "Kuzeyli akış", "g": 2, "kar": 1.9}]}
    yeni = lambda **k: {"kosu": "2026-12-24", "haftalar": [w | k]}
    ayni = {"date": "2026-12-24", "kosu": "2026-12-24", "hareket": {"2027-01-04": [6]}}
    dun = {"date": "2026-12-23", "kosu": "2026-12-23", "hareket": {"2027-01-04": [5]}}
    assert hareket.haber(yeni(), [ayni]) is None
    assert hareket.haber(yeni(), [dun, ayni])
    assert "karşılaştıramadım" in hareket.haber(yeni(avrupa=None), [dun])
    assert hareket.haber(yeni(), [dun, ayni | {"hareket": {"2027-01-04": [6, 1]}}]) is None


def test_kapanisin_nedeni_dogru_yazilir():
    def bitir(sonraki):
        S = st.guncelle(None, R, pen(R, GUC))
        for i in (1, 2):
            S = st.guncelle(S, R + timedelta(i), sonraki(R + timedelta(i)))
        return next(x["son"] for x in st.belge(S, [], R + timedelta(2))["biten"] if x["id"] == 1)
    assert "4'ün altında" in bitir(lambda r: pen(r, {}))
    assert "işaretleri başka" in bitir(lambda r: pen(r, {"blok": 2, "ural": 2}))
    # ilk tarihten beş günden çok uzaklaşan benzer sistem
    S = st.guncelle(None, R, pen(R, GUC))
    S = st.guncelle(S, R + timedelta(1), pen(R + timedelta(1), GUC, HEDEF + timedelta(3)))
    for i in (2, 3):
        S = st.guncelle(S, R + timedelta(i), pen(R + timedelta(i), GUC, HEDEF + timedelta(6)))
    assert S["olay"][0]["neden"] == "tarih" and "çok uzaklaştı" in st.belge(S, [], R + timedelta(3))["biten"][0]["son"]


def test_tek_kar_iki_donemde_bir_kez_sayilir():
    S = {"kosu": str(R), "sira": 2, "olay": [{"id": i, "durum": "yaklaştı", "ilk": str(c), "orta": str(c)} for i, c in ((1, HEDEF), (2, HEDEF + timedelta(5)))]}
    kar = {str(HEDEF + timedelta(i)): 0.0 for i in range(-5, 12)} | {str(HEDEF + timedelta(2)): 6.0}
    a, b = st.sonucla(S, kar)["olay"]
    assert a["kar"] and b["kar"] and "ortak" not in a and b["ortak"]


def test_eksik_sicaklik_puan_kaybi_sayilmaz():
    G = [R + timedelta(i) for i in range(5, 36)]
    ham = {k: np.zeros((3, len(G))) for k in hareket.tablo()["isaret"]}
    ham["balkan"][:] = np.nan
    assert st.pencereler(ham, R, G) == []


def test_hafta_sinirini_asan_sistemin_haberi_bir_kez_verilir():
    w = {"start": "2027-01-11", "ad": "11–17 Ocak", "duzey": "hareketli", "avrupa": "destekliyor", "kar": {"p": .5, "n": .25},
         "isaret": [{"ad": "Balkanlarda soğuk", "g": 2, "kar": 2.0}, {"ad": "Kuzeyli akış", "g": 2, "kar": 1.9}]}
    dun = {"date": "2026-12-23", "kosu": "2026-12-23", "hareket": {"2027-01-04": [5]}}                  # dün öteki haftadaydı
    y = {"kosu": "2026-12-24", "haftalar": [w]}
    assert hareket.haber(y, [dun]) is None
    T = {"olay": [{"id": 1, "durum": "açık", "orta": "2027-01-12", "iz": [["2026-12-23", 5, "2027-01-10"], ["2026-12-24", 6, "2027-01-12"]]}]}
    assert hareket.haber(y, [dun], takip=T) and T["olay"][0]["haber"] == "2026-12-24"
    assert hareket.haber(y, [dun], takip=T) is None


def test_havalimani_kari_era5_eksikken_de_sayilir():
    from havadrm.app_data import gercek_kar
    G = [str(HEDEF + timedelta(i)) for i in range(-3, 4)]
    S = lambda: {"kosu": str(R), "sira": 1, "olay": [{"id": 1, "durum": "yaklaştı", "ilk": str(HEDEF), "orta": str(HEDEF)}]}
    g = {"days": {d: 0.0 for d in G if d != str(HEDEF)}, "hava": {str(HEDEF): {"LTFM": [4, 1]}}}
    assert st.sonucla(S(), gercek_kar(g))["olay"][0]["kar"] is True
    assert "kar" not in st.sonucla(S(), gercek_kar(g | {"hava": {str(HEDEF): {"LTFM": [2, 1]}}}))["olay"][0]      # kanıt yok, gün eksik: beklenir
    assert gercek_kar(None) == {}


def test_uzak_hafta_haberi_haftanin_degerleriyle():
    from havadrm.analysis import karne
    a = {"start": "2027-01-25", "end": "2027-01-31", "peak": "2027-01-27", "p": .32, "base": .11, "hafta": True, "hp": .48, "hbase": .33}
    y = {"date": "2026-12-24", "generated": "2026-12-24", "aday": a, "p": {"2027-01-27": .32}}
    e = {"date": "2026-12-23", "generated": "2026-12-23", "aday": a, "p": {"2027-01-27": .15}, "hafta": {"2027-01-25": [.35, .33]}}
    m = karne.alert(y, [e])
    assert "%35 → %48 (normali %33)" in m and "%32" not in m
    assert karne.alert(y, [e | {"hafta": {"2027-01-25": [.47, .33]}}]) is None and karne.alert(y, []) is None      # zaten yüksekti; kıyas yok
    assert karne.alert(y | {"aday": a | {"hp": .26}}, [e]) is None                                              # günün yüzdesi haftayı haber yapmaz
    assert karne.alert(y, [e], [{"s": "2027-01-25", "e": "2027-01-31", "id": None}]) is None


def test_sessizlik_kayan_sistemi_izler():
    w = {"start": "2027-01-11", "end": "2027-01-17", "ad": "11–17 Ocak", "duzey": "hareketli", "avrupa": "destekliyor", "kar": {"p": .5, "n": .25},
         "isaret": [{"ad": "Balkanlarda soğuk", "g": 2, "kar": 2.0}, {"ad": "Kuzeyli akış", "g": 2, "kar": 1.9}]}
    T = lambda: {"olay": [{"id": 7, "durum": "açık", "orta": "2027-01-13", "iz": [["2026-12-23", 5, "2027-01-10"], ["2026-12-24", 6, "2027-01-13"]]}]}
    y = lambda: {"kosu": "2026-12-24", "haftalar": [dict(w)]}
    s = {"s": "2027-01-07", "e": "2027-01-13", "id": 7}                                                        # yalnız üç ortak gün, ama aynı sistem
    assert hareket.haber(y(), [], [s], T()) is None
    assert hareket.haber(y(), [], [s | {"id": 3}], T())
