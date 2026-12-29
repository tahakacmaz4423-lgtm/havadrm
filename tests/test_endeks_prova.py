from datetime import datetime, timedelta, timezone
import httpx
import pytest

from araclar import endeks_prova as p
from havadrm import gunluk35

T = datetime(2026,12,27,18,0,tzinfo=timezone.utc)
D = T.date()


@pytest.fixture
def zincir3(monkeypatch):
    for k in ("HAVADRM_SIMDI","HAVADRM_GUNLUK35_NOT"):
        monkeypatch.delenv(k,raising=False)
    for mod in (p.cpc,p.mjo,gunluk35):
        monkeypatch.setattr(mod,"simdi",lambda:T)
    monkeypatch.setattr(gunluk35,"now_local",lambda:T.astimezone(p.ek.e.TR))
    monkeypatch.setattr(p,"today_local",lambda:D)
    monkeypatch.setattr(p,"_an",lambda:T.isoformat())
    dur, metin, cagrilar = {}, {}, []
    for k in p.cpc.INDICES:
        metin[k+"_cdas"]=f"year,month,day,{k}_index_cdas\n2026,12,25,0.7"
        metin[k+"_gefs"]=f"lead,member,time,{k}_index,valid_time\n"+"\n".join(
          f"{i},{u},{D},{i/10+u/1000},{D+timedelta(days=i)}" for i in range(1,16) for u in (1,2))
    metin["rmm"]="\n".join(f"{D-timedelta(days=i):%Y %m %d} 0.0 .996 7 .996" for i in range(40,1,-1))
    def getir(url, **kw):
        assert not kw["follow_redirects"]
        ad=p.Okuma().adres[url]
        cagrilar.append(ad)
        return httpx.Response(dur.get(ad,200),request=httpx.Request("GET",url),text=metin[ad])
    monkeypatch.setattr(httpx,"get",getir)
    return dur,metin,cagrilar


def test_gercek_ayristirici_yapay_http(zincir3,tmp_path):
    d,m,c = zincir3
    once = p.kaynak._kayit
    f=p.cpc.fetch_text
    r=p.tek_prova(tmp_path)
    assert p.cpc.fetch_text is f and p.kaynak._kayit is once
    assert set(c)==set(m) and len(c)==7
    assert r["kaydedildi"] and all(x=="ok" for x in r["istek"].values())
    yollar=[f for f in tmp_path.rglob("*") if f.is_file()]
    assert len(yollar)==1
    x=p.ek.oku(yollar[0])
    assert x["tur"]=="prova"
    assert [len(x["kaynak"][k]["veri"]) for k in p.ek.KOD]==[15,15,15,39]
    assert x["kaynak"]["mjo"]["veri"]["2026-12-25"]["genlik"]==.996
    assert x["kaynak"]["pna"]["veri"]["2026-12-28"]==pytest.approx(.1015)
    assert not p.ek.envanter(tmp_path,"2026-12-27T17:59Z")["prova"]["kesim_sayisi"]


@pytest.mark.parametrize("ad,kod,k",[("pna_gefs",429,"pna"),("nao_cdas",503,"nao"),
           ("rmm",404,"mjo"),("ao_gefs",302,"ao")])
def test_kismi(zincir3,tmp_path,ad,kod,k):
    d,m,c=zincir3
    d[ad]=kod
    r=p.tek_prova(tmp_path)
    assert r["kaydedildi"] and len(c)==7
    assert r["istek"][ad]=="HTTP "+str(kod)
    assert r["kaynak"][k]["adet"]==0 and str(kod) in r["kaynak"][k]["eksik"]
    assert sum(bool(z["adet"]) for z in r["kaynak"].values())==3


def test_hepsi_kayip(zincir3,tmp_path):
    d,m,c=zincir3
    d.update(dict.fromkeys(m,500))
    r=p.tek_prova(tmp_path)
    assert not r["kaydedildi"] and len(c)==7 and not list(tmp_path.iterdir())


@pytest.mark.parametrize("ad,yanlis",[("ao_gefs","pna_gefs"),("nao_cdas","ao_cdas")])
def test_urun(zincir3,tmp_path,ad,yanlis):
    _,m,_=zincir3
    m[ad]=m[yanlis]
    r=p.tek_prova(tmp_path)
    assert r["istek"][ad]=="ValueError" and not r["kaynak"][ad.split("_")[0]]["adet"]


@pytest.mark.parametrize("ad",["HAVADRM_SIMDI","HAVADRM_GUNLUK35_NOT"])
def test_zaman(zincir3,tmp_path,monkeypatch,ad):
    monkeypatch.setenv(ad,"dün")
    with pytest.raises(ValueError): p.tek_prova(tmp_path)
    assert not zincir3[2]


def test_gun_degisti(zincir3,tmp_path,monkeypatch):
    monkeypatch.setattr(p,"today_local",lambda:D-timedelta(days=1))
    with pytest.raises(ValueError,match="Gün"): p.tek_prova(tmp_path)
    assert not list(tmp_path.iterdir())


def test_arsiv():
    s="2026 03 01 0 .999 5 .99944192\n"
    a=p.yuvarlama(s+s+"2026 03 02 0 1 5 1\n2026 03 03 0 1 5 .996\n2026 03 03 0 1 5 1.004")
    assert a["esigi_gecen"]==a["celiskili_gun"]==1 and a["olcum_gunu"]==2
    assert a["son_ornekler"]==[["2026-03-01",.99944192]]
    with pytest.raises(ValueError): p.yuvarlama("boş")


def test_celiski(zincir3,tmp_path):
    zincir3[1]["rmm"]+="\n2026 12 25 0 1 7 1.004"
    r=p.tek_prova(tmp_path)
    assert r["istek"]["rmm"]=="ValueError" and not r["kaynak"]["mjo"]["adet"]
