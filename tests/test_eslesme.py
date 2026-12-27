"""Eşleşme ile fiziksel yön ayrıdır (7A.2). Kayıtlar YAPAYDIR; takip ve karar işlevleri gerçektir."""
import itertools
from datetime import date, timedelta

import pytest

from havadrm.analysis import aile, analiz35, erken, sistem_takip as st, uyari
from tests.test_uyari import C, GUC, R, haber, haftalar, olay, pen, rapor

BASKA = {"blok": 2, "ural": 2, "gronland": 2}                        # aynı tarihte başka düzen
A2 = {a: {"oy": "destek", "neden": "", "baslangic": str(R)} for a in ("NCEP", "ECMWF")}
iz = lambda *x: [[str(R - timedelta(n)), p, str(C)] for n, p in x]
kayit = lambda i, **k: {"id": 1, "orta": str(C), "ilk": str(C), "durum": "açık", "p": GUC, "iz": i, "aileler": A2, "hafta": {"duzey": "hareketli", "kar": 6}} | k


def test_eslesmeyen_pencerenin_puani_ayri_yazilir():
    S = rapor(None, R, ifs=GUC)
    once = olay(S)
    S2 = rapor(S, R + timedelta(1), guc=BASKA, ifs=GUC)
    o = next(o for o in S2["olay"] if o["id"] == once["id"])
    assert o["iz"] == once["iz"] and o["kars"] == [[str(R + timedelta(1)), 6, str(C)]] and o["kacan"] == 1
    assert o["p"] == once["p"] and o["z"] == once["z"]                  # başka düzenin işaretleri kaydın işareti olmaz
    k = uyari.karar(o, R + timedelta(1))
    assert k["eslesme"]["durum"] == "belirsiz" and not k["haber"] and k["neden"].startswith("son koşuda ayrı eşleşme yok (son eşleşme 20 Aralık koşusu, puan 6; aynı tarihlerin şimdiki puanı 6)")
    json_ = st.belge(S2, [], R + timedelta(1))
    x = next(x for x in json_["acik"] if x["id"] == o["id"])
    assert x["eslesme"] == k["eslesme"] and k["neden"] in x["haber"] and "Yönü belirsiz" in x["gidis"] and [p for _, p in x["iz"]] == [6, 6] and [p for _, p in x["kars"]] == [6]


@pytest.mark.parametrize("simdi", [0, 3, 5, 8, 16])
def test_eslesmeyen_puan_ne_egilim_ne_sureklilik(simdi):
    """Aynı tarihlerin puanı ne olursa olsun karar aynıdır; yalnız nedende yazar."""
    k = uyari.karar(kayit(iz((3, 6), (0, simdi)), kacan=1), R)
    assert k["haller"] == uyari.karar(kayit(iz((3, 6)), kars=iz((0, simdi)), kacan=1), R)["haller"] == [uyari.DESTEK, uyari.ILK]
    assert uyari.TEKRAR not in k["haller"] and not k["haber"] and f"şimdiki puanı {simdi})" in k["neden"]


def test_hicbir_kayit_ayni_anda_guclenip_zayiflamaz():
    for p in itertools.product((0, 3, 4, 6, 9), repeat=3):
        for kacan in (0, 1, 2):
            H = uyari.karar(kayit(iz(*zip((6, 3, 0), p)), kacan=kacan), R)["haller"]
            assert not {uyari.GUCLU, uyari.ZAYIF} <= set(H) and not (kacan and {uyari.GUCLU, uyari.ZAYIF} & set(H)) and set(H) <= set(uyari.HALLER), (p, kacan, H)


def test_gercek_zayiflama_eslesmelerden_okunur():
    k = uyari.karar(kayit(iz((4, 9), (2, 8), (0, 6))), R)
    assert k["hal"] == uyari.ZAYIF and k["eslesme"] == {"durum": "güncel", "neden": ""} and not k["haber"] and k["neden"] == "sinyal zayıflıyor"
    # kayıpla kesilen iniş, geri gelince yine eşleşmelerden görülür
    k = uyari.karar(kayit(iz((4, 9), (0, 5)), kars=iz((2, 0)), kacan=0), R)
    assert k["hal"] == uyari.ZAYIF
    k = uyari.karar(kayit(iz((4, 6), (0, 6)), kars=iz((2, 0)), kacan=0), R)
    assert uyari.ZAYIF not in k["haller"] and k["haber"]


# --- eski kayıt -------------------------------------------------------------------------------------------------

def test_eski_kayit_okunur_ve_ilk_kosuda_ayrilir():
    e = kayit(iz((8, 5), (4, 6), (0, 8)), kacan=1, z=pen(R)[3]["z"], sahip="gefs35")
    assert uyari.izler(e) == (iz((8, 5), (4, 6)), iz((0, 8))) and uyari.izler(kayit(iz((0, 8)), kacan=2)) == (iz((0, 8)), [])
    S = {"kosu": str(R), "sira": 1, "olay": [e]}
    r = R + timedelta(1)
    y = st.guncelle(S, r, pen(r))
    o, = y["olay"]
    assert [x[1] for x in o["iz"]] == [5, 6, 6] and o["kars"] == iz((0, 8)) and o["kacan"] == 0 and uyari.karar(o, r)["eslesme"]["durum"] == "güncel"
    assert "kars" not in e and len(e["iz"]) == 3                        # verilen kayıt değiştirilmez
    assert st.guncelle(y, r, pen(r)) == y                               # aynı koşu ikinci kez işlenmez


# --- haber korumaları -----------------------------------------------------------------------------------------------

def test_geri_gelen_kayit_yeniden_degerlendirilir():
    S = rapor(None, R, ifs=GUC)
    S = rapor(S, R + timedelta(1), guc={}, ifs=GUC)
    assert haber(S, R + timedelta(1)) is None and olay(S)["kacan"] == 1
    S = rapor(S, R + timedelta(2), ifs=GUC)
    assert len(S["olay"]) == 1 and uyari.karar(olay(S), R + timedelta(2))["haber"] and haber(S, R + timedelta(2))


def test_baska_kaydin_penceresi_ikinci_haber_uretmez():
    """26 Kasım'daki 2 ve 3 numaranın durumu: yakındaki pencere 2'ye yazıldı, 3 eşleşmedi ama aynı tarihlerin puanı arttı."""
    iki = kayit(iz((3, 6), (0, 9)), id=2, orta=str(C - timedelta(1)))
    uc = kayit(iz((3, 6), (0, 8)), id=3, kacan=1)
    S = {"olay": [iki, uc]}
    assert uyari.haber(S, R) and S["olay"][0].get("haber") and not S["olay"][1].get("haber")
    assert uyari.haber(S, R + timedelta(1)) is None
    S = {"olay": [uc | {"haber": None}]}
    assert uyari.haber(S, R) is None                                    # tek başınayken de: kacan denetimi kaldırılmış olsaydı haber çıkardı
    # sonraki koşuda eşleşse bile haberi verilmiş döneme beş günden yakındır
    S = {"olay": [iki | {"haber": str(R), "haber_orta": iki["orta"]}, kayit(iz((3, 6)) + [[str(R + timedelta(1)), 8, str(C)]], id=3, kars=iz((0, 8)))]}
    assert uyari.karar(S["olay"][1], R + timedelta(1))["haber"] and uyari.haber(S, R + timedelta(1)) is None


def test_ayni_sistem_icin_haber_yinelenmez_ve_susturma_surer():
    S = rapor(None, R, ifs=GUC)
    assert haber(S, R, [{"s": str(C - timedelta(3)), "e": str(C + timedelta(3)), "id": 1}]) is None
    assert uyari.haber(S, R) and uyari.haber(S, R) is None
    S = rapor(S, R + timedelta(1), guc={}, ifs=GUC)
    S = rapor(S, R + timedelta(2), ifs=GUC)
    assert olay(S)["haber"] == str(R) and uyari.haber(S, R + timedelta(2)) is None


def test_sahip_degisince_yeni_kaynakla_eslesene_kadar_belirsiz():
    S = rapor(None, R, ifs=GUC)
    S = rapor(S, R + timedelta(1), guc={}, ifs=GUC)
    r = R + timedelta(2)
    gefs = st.guncelle(S, r, pen(r, {}), baska={"ifs_ens": pen(r, GUC, C, 12)})
    o = olay(gefs)
    assert (o["sahip"], o["kacan"], o["devir"]) == ("ifs_ens", 0, True) and uyari.karar(o, r)["eslesme"]["durum"] == "belirsiz" and len(o["iz"]) == 2 and len(o["kars"]) == 2
    s = olay(st.guncelle(gefs, r, pen(r, GUC, C, 12), "ifs_ens"))
    assert "devir" not in s and uyari.karar(s, r)["eslesme"]["durum"] == "güncel" and s["iz"][-1] == [str(r), 6, str(C)]


# --- ekran ve rapor ----------------------------------------------------------------------------------------------------

def test_hafta_once_eslesen_kaydi_okur_ve_eslesmeyen_one_cikmaz():
    bir, iki = kayit(iz((3, 6), (0, 8)), kacan=1, id=1), kayit(iz((3, 4)), id=2, orta=str(C + timedelta(1)), aileler={})
    w = haftalar(R)
    h = next(x for x in w if x["puan"])
    assert uyari.sistem({"olay": [bir, iki]}, h["start"], R)["id"] == 2
    k = uyari.sistem({"olay": [bir]}, h["start"], R)
    assert k["id"] == 1 and "Son koşuda ayrı eşleşme yok" in k["metin"]
    assert erken.duzey(h | {"karar": k}, str(R), R, 11, k) == ("Bağımsız modellerle destekleniyor · eşleşme belirsiz", uyari.ONEM[uyari.IZLEME])


def test_raporda_makine_ile_metin_ayni_seyi_soyler():
    from tests.test_gunluk35 import girdi, gun, olay as kayit35
    A = analiz35.analiz(girdi(olay=[kayit35(12, id=3, iz=[[gun(-3), 6, gun(12)], [gun(-1), 8, gun(12)]], kacan=1), kayit35(15, id=4)]))
    assert [o["id"] for o in A["olaylar"]] == [4, 3]
    o = A["olaylar"][1]
    assert o["yon"] == "belirsiz" and not {uyari.ZAYIF, uyari.GUCLU} & set(o["teshis"]["haller"]) and not o["bildirim_karari"]["haber"] and "aynı tarihlerin şimdiki puanı 8" in o["bildirim_karari"]["neden"]
    assert "Eşleşme kaybı zayıflama sayılmadı" in analiz35.metin(A) and aile.ESIK == 4
