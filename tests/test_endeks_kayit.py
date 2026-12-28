import json
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import pytest
from araclar import endeks_kayit as k
from tests.test_endeks35 import zincir


def al(zincir,**kw):
    rep,docs=zincir(**kw)
    return k.hazirla({"rep":rep},docs)


def test_ayni_anda(zincir,tmp_path):
    g,x=al(zincir)
    assert g["mjo"]["genlik"]==1 and "pna" not in g["endeks"]
    p=k.sakla(tmp_path,x)
    y=k.oku(p)
    assert y==x and [len(y["kaynak"][i]["veri"]) for i in k.KOD]==[15,15,15,39]
    assert y["kaynak"]["mjo"]["veri"]["2026-12-25"]["genlik"]==.996
    assert "1 altında" in k.ozet(y)
    assert "extrapolated" not in p.read_text()
    assert not any(t>"2026-12-25" for t in y["kaynak"]["mjo"]["veri"])
    with pytest.raises(ValueError): k.sakla(tmp_path,g)


def test_bosluk(zincir,tmp_path):
    _,x=al(zincir,rmm_atla=(6,),tahmin_atla=(3,))
    y=k.oku(k.sakla(tmp_path,x))
    assert y["kaynak"]["mjo"]["eksik_gun"]==["2026-12-21"]
    assert y["kaynak"]["pna"]["eksik_gun"]==["2026-12-30"]
    assert "2026-12-30" not in y["kaynak"]["pna"]["veri"]


def test_koken(zincir,tmp_path):
    _,x=al(zincir,yer="başka kaynak")
    y=k.oku(k.sakla(tmp_path,x))
    assert "eksik" in y["kaynak"]["pna"] and len(y["kaynak"]["ao"]["veri"])==15


def test_cakisma(zincir,tmp_path):
    _,x=al(zincir)
    p=k.sakla(tmp_path,x)
    eski=p.stat().st_mtime_ns
    assert k.sakla(tmp_path,x)==p and p.stat().st_mtime_ns==eski
    y=deepcopy(x)
    y["kaynak"]["mjo"]["veri"]["2026-12-25"]["genlik"]=1.
    with pytest.raises(ValueError): k.sakla(tmp_path,y)
    assert k.oku(p)==x and "1 veya üstünde" in k.ozet(y)


def test_es_zamanli(zincir,tmp_path):
    _,x=al(zincir)
    with ThreadPoolExecutor(5) as th:
        P=list(th.map(lambda _:k.sakla(tmp_path,x),range(12)))
    assert len(set(P))==1 and k.oku(P[0])==x and list(P[0].parent.iterdir())==P[:1]


@pytest.mark.parametrize("hata",["saat","baslangic","bosluk","faz","sonsuz","gun","ad","eski","kesim"])
def test_bozuk(zincir,tmp_path,hata):
    _,x=al(zincir)
    p=k.sakla(tmp_path,x)
    r=x["kaynak"]["pna"]
    if hata=="saat": r["yayin"]="2026-12-27T19:00:00+00:00"
    if hata=="baslangic": r["baslangic"]="2026-12-29"
    if hata=="bosluk": r["eksik_gun"]=["2026-12-29"]
    if hata=="faz": x["kaynak"]["mjo"]["veri"]["2026-12-25"]["faz"]=9
    if hata=="sonsuz": r["veri"]["2026-12-29"]=float("nan")
    if hata=="gun": x["bugun"]="2026-12-28"
    if hata=="ad": r["ad"]="AO"
    if hata=="eski": x["sema"]="7D.1"
    if hata=="kesim": x["kesim"]="2026-12-27T18:00"
    p.write_text(json.dumps(x))
    with pytest.raises(ValueError): k.oku(p)


def test_kesilen_yazim(zincir,tmp_path,monkeypatch):
    _,x=al(zincir)
    def hata(*args): raise OSError("kesildi")
    monkeypatch.setattr(k.os,"link",hata)
    with pytest.raises(OSError): k.sakla(tmp_path,x)
    assert not list((tmp_path/"prova").iterdir())


def test_cift_anahtar(tmp_path):
    p=tmp_path/"x"
    p.write_text('{"sema":1,"sema":2}')
    with pytest.raises(ValueError,match="yinelenmiş"): k.oku(p)


def test_yeniden(zincir,tmp_path,monkeypatch):
    monkeypatch.setenv("HAVADRM_GUNLUK35_NOT","sonradan kuruldu")
    rep,docs=zincir()
    with pytest.raises(ValueError): k.hazirla({"rep":rep},docs,tur="canli")
    _,x=k.hazirla({"rep":rep},docs,tur="yeniden")
    assert k.sakla(tmp_path,x).parent.name=="yeniden"


def test_canli_etiket_yok(zincir):
    rep,docs=zincir()
    with pytest.raises(ValueError): k.hazirla({"rep":rep},docs,tur="canli")


def test_eksik_dosya_dolmaz(zincir,tmp_path):
    _,x=al(zincir)
    p=k.sakla(tmp_path,x)
    p.write_text('{"sema":')
    with pytest.raises(ValueError): k.sakla(tmp_path,x)
    assert p.read_text()=='{"sema":'


def test_gelecek_degisemez(tmp_path,zincir):
    _,x=al(zincir)
    k.sakla(tmp_path,x)
    eski=k.envanter(tmp_path,"2026-12-27T21:00:00+03:00")
    gun="2026-12-25"
    for s,a in ((19,1.004),(20,1.004),(21,.996)):
        x["kesim"]=f"2026-12-27T{s}:00:00Z"
        if s==21:
            x["bugun"]="2026-12-28"
            del x["kaynak"]["mjo"]["veri"]["2026-11-17"]
        x["kaynak"]["mjo"]["veri"][gun]["genlik"]=a
        k.sakla(tmp_path,x)
    assert k.envanter(tmp_path,"2026-12-27T18:00Z")==eski
    assert eski["prova"]["mjo_surumleri"][gun][0]["deger"]["genlik"]==.996
    r=k.envanter(tmp_path)["prova"]
    assert (r["kesim_sayisi"],r["istanbul_gunu"],r["model_baslangic_gunu"],r["mjo_gunu"])==(4,2,1,39)
    assert [v["deger"]["genlik"] for v in r["mjo_surumleri"][gun]]==[.996,1.004,.996]
    assert len(k.envanter(tmp_path,"2026-12-27T19:00Z")["prova"]["mjo_surumleri"][gun])==2


def test_tur_ve_celiski(tmp_path,zincir):
    _,x=al(zincir)
    k.sakla(tmp_path,x)
    k.sakla(tmp_path,dict(x,tur="yeniden"))
    k.sakla(tmp_path/"kop",dict(x,kesim="2026-12-27T21:00:00+03:00"))
    assert k.envanter(tmp_path)["prova"]["kesim_sayisi"]==1
    x["kaynak"]["pna"]["veri"]["2026-12-28"]=.3
    k.sakla(tmp_path/"fark",x)
    r=k.envanter(tmp_path)
    assert r["prova"]["kesim_sayisi"]==r["prova"]["mjo_gunu"]==0
    assert r["yeniden"]["kesim_sayisi"]==1
    assert r["prova"]["celiskili_kesimler"]==["2026-12-27T18:00:00+00:00"]


def test_dosya_filtre(tmp_path,zincir):
    _,x=al(zincir,tahmin_atla=(3,))
    k.sakla(tmp_path,x)
    (tmp_path/"kesik.endeks.json").write_text("{")
    (tmp_path/"eski.json").write_text("{")
    r=k.envanter(tmp_path)
    assert r["okunamayan_dosya"]==1
    p=r["prova"]["kesimler"][0]["kaynak"]["pna"]
    assert p["adet"]==14 and p["eksik_gun"]==["2026-12-30"]
    with pytest.raises(ValueError): k.envanter(tmp_path,"2026-12-27T18:00")
    with pytest.raises(NotADirectoryError): k.envanter(tmp_path/"yok")


def test_rapor_ayri_kalir(tmp_path,zincir,monkeypatch):
    g,x=al(zincir)
    once=deepcopy(g)
    def kes(*args): raise OSError("disk")
    monkeypatch.setattr(k.os,"fsync",kes)
    with pytest.raises(OSError,match="disk"): k.sakla(tmp_path,x)
    assert g==once and not list((tmp_path/"prova").iterdir())
