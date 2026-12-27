"""7B.3 • iki yeniden kurulmuş sabah çifti ve eksik veri kontrolleri."""
import json
from pathlib import Path

import pytest
from havadrm.analysis import analiz35 as a, revizyon35 as r
from havadrm import gunluk35
from araclar import gunluk35_rastlanti as rast

K = Path(__file__).resolve().parents[1]/"ornek"/"gunluk35"


def oku(ad):
    return [json.loads(f.read_bytes()) for f in sorted((K/ad).glob("*.girdi.json"))]


def cift(ad):
    d, s = oku(ad)
    return a.analiz(s, a.analiz(d)["satir"] | {"revizyon35":r.sakla(d)})["gelisim"]["revizyon35"]["pencereler"]


def test_zirve_ve_sabit_tarih():
    L = cift("kasim")
    assert L[0]["eslesme"] == "eşleşti"
    assert L[0]["urunler"]["gefs16"]["kar"]["bugun"] == [13,31,0]
    assert L[0]["urunler"]["ifs_ens"]["gecis"]["yon"] == "belirsiz"
    assert L[0]["urunler"]["gefs16"]["gecis"]["yon"] is None
    assert next(x for x in L if x["k"] == 3)["eslesme"] == "belirsiz"
    x = next(x for x in L if x["tur"]=="gün" and x["start"]=="2026-12-02")
    assert [x["urunler"]["gefs16"]["kar"][k][0] for k in ("dun","bugun")] == [2,3]


def test_uzak_hafta():
    L = cift("aralik")
    x = L[-2]["urunler"]["gefs16"]
    assert x["gecis"]["dun"] == [5,31,1] and x["gecis"]["bugun"] == [13,31,0]
    assert x["gecis"]["yon"] == "arttı" and not x["gecis"]["oncu"]
    assert x["kar"]["dun"] == [10,31,0] and x["kar"]["bugun"] == [11,31,0]
    assert L[-1]["urunler"]["gefs16"]["kar"]["yon"] is None
    x = L[0]["urunler"]["gefs16"]
    assert x["kar"]["kosu"] != x["gecis"]["kosu"]


@pytest.mark.parametrize("p,q,y", [
    ([5,31,1],[13,31,0],"arttı"),
    ([13,50,6],[14,50,2],"belirsiz"),
    ([13,31,0],[5,31,1],"azaldı"),
    ([5,31,0],[5,31,0],"aynı"),
    ([5,31,0],[7,50,0],"kapsam değişti"),
    ([0,51,51],[1,51,0],"belirsiz")
])
def test_sinirlar(p,q,y):
    assert r.yon(p,q)==y


def test_ayni_gun_eski_satir_ve_ayni_kosu():
    d, s = oku("aralik")
    once = a.analiz(d)["satir"] | {"revizyon35":r.sakla(d)}
    bugun = a.analiz(s)["satir"] | {"revizyon35":r.sakla(s)}
    assert r.hesap(bugun,bugun,{})["neden"]
    assert r.hesap({},bugun,{})["neden"]
    h = dict(kosu="2026-12-25T18:00+00:00", kar=4,n=31,kar_belirsiz=0)
    q = r.kiyas(h, h, "kar", a.Kaynaklar(d),a.Kaynaklar(s),"gefs16")
    assert q["yon"] is None and q["neden"]
    once["revizyon35"]["yeniden"]=False
    assert r.hesap(once,bugun,{})["neden"]


def test_temiz_makine(tmp_path):
    d,s = oku("aralik")
    gunluk35.uret(tmp_path,d)
    b = tmp_path/"aktar"/"yeniden"
    b.mkdir(parents=True)
    (b/"gecmis.json").write_bytes((tmp_path/"yeniden"/"gecmis.json").read_bytes())
    gunluk35.uret(b.parent,s)
    rapor = gunluk35.rapor(b,s["bugun"])
    assert rapor["gelisim"]["revizyon35"]["pencereler"] == cift("aralik")
    assert rapor["bildirim_uretir"] is False


def test_tek_uye_rastlanti(capsys):
    dosya = next((K.parent/"gunluk35_buyuk").glob("2026-12*girdi.json"))
    rast.main(str(dosya),"ifs_ens","2027-01-08","2027-01-08")
    rapor = capsys.readouterr().out
    assert "ölçülemedi" in rapor and "300/300" not in rapor


def test_gecmiste_yalniz_son_iki_tarih(tmp_path):
    gunler = ["2026-12-25","2026-12-26","2026-12-27"]
    gunluk35._sakla(tmp_path,{d:{"gun":d,"revizyon35":{"surum":1}} for d in gunler})
    S = gunluk35._satirlar(tmp_path)
    assert ["revizyon35" in S[d] for d in gunler] == [False, True, True]


def test_oncu_farki_ayni_olcekte_YAPAY():
    d,s=oku("aralik")
    def bag(t,tip):
        u = {"olculen":[5,5],"hata":0.8,"fark":-2.1}
        return dict(kosu=t,eslesen=31,gecis_n=31,yerel_n=31,oncu_gun={"d":2},
                    gecis=dict(bagli=5,gecis_olculemedi=0,baglanti_bilinmiyor=0),
                    kapi={},bagli_kar={"ayni_gun":1},
                    buyuk={"kaynak":tip,"gruplar":{"bagli":{"once":{"rusya":u,"balkan":u}}}})
    def veri(tip):
        return r.kiyas(bag("2026-12-25T00:00+00:00","desen"),
                       bag("2026-12-26T00:00+00:00",tip),"gecis",
                       a.Kaynaklar(d),a.Kaynaklar(s),"gefs16")
    assert not veri("hareket")["oncu"]
    assert list(veri("desen")["oncu"])==["rusya"]
