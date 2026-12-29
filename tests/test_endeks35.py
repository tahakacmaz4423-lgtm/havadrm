import json
import subprocess
import sys
from datetime import date,timedelta
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
import pytest
from araclar import endeks35 as e
from havadrm import gunluk35,kaynak,net,report
from havadrm.analysis import lagged,regime
from havadrm.analysis.climatology import Climatology
from havadrm.sources import mjo,teleconnections as tele

def veri():
    return json.loads(next(Path("ornek/gunluk35_canli").glob("*.girdi.json")).read_text())

def test_kayit():
    g=veri()
    ilk=deepcopy(g)
    r=e._rapor(g)
    assert ilk==g
    assert len(r["gunler"])==35
    assert r["gunler"]["2027-01-08"]["ao"]==-1.26
    assert r["gunler"]["2027-01-08"]["nao"]==.16
    assert r["gunler"]["2027-01-08"]["mjo_gozlem"]["14"]==dict(faz=4,genlik=.49)
    assert r["gunler"]["2027-01-12"]["ao"] is None
    assert [len(x["veri"]) for x in r["kaynak"].values()]==[15,15,0,1]
    assert "saklanmamış" in r["kaynak"]["pna"]["eksik"]

def test_ayni_hesap(monkeypatch):
    from havadrm import report
    g=veri()
    t=date.fromisoformat(g["bugun"])
    obs=[{"date":t-timedelta(days=j),"phase":3,"amp":1.2,"rmm1":0,"rmm2":1.2} for j in range(30,1,-1)]
    tele={"pna":{"observed":[],"forecast":{"dates":[t+timedelta(days=1)],"members":None,"mean":[0.]},
                 "init":t,"tahmin":"güncel"}}
    seri=report._series(tele,obs,None,[],t)
    seri["mjo"]["extrapolated"]=[{"date":str(t),"phase":8,"amp":2}]
    monkeypatch.setenv("HAVADRM_SIMDI",g["kesim"])
    r=e.hesaptan({"rep":{"series":seri}},{"snow":{"kaynaklar":g["kaynaklar"]}},False,[])
    assert r["gunler"]["2026-12-28"]["pna"]==0
    assert r["gunler"]["2026-12-29"]["pna"] is None
    assert len(r["kaynak"]["mjo"]["veri"])==29
    assert r["gunler"]["2027-01-10"]["mjo_gozlem"]["14"] is None
    assert r["gunler"]["2027-01-08"]["mjo_gozlem"]["14"]["genlik"]==1.2
    seri["pna"]["init"]="2026-12-26"
    assert not e._rapor(g,seri)["kaynak"]["pna"]["veri"]

@pytest.mark.parametrize("alan,v",[
 ("yayin","2026-12-27T19:00+00:00"),("indirme","2026-12-27T19:00+00:00"),
 ("yayin","2026-12-27T13:00"),("durum","eski"),("baslangic","2026-12-24"),
 ("baslangic","2026-12-28"),("gecerli",["2026-12-28","2027-01-10"])])
def test_kaynak(alan,v):
    g=veri()
    next(s for s in g["kaynaklar"] if s["ad"]=="AO")[alan]=v
    r=e._rapor(g)["kaynak"]
    assert not r["ao"]["veri"] and len(r["nao"]["veri"])==15

@pytest.mark.parametrize("alan,v",[("faz",0),("faz",9),("genlik",float("nan")),("genlik",-1),("gun","2026-12-28")])
def test_mjo(alan,v):
    g=veri()
    g["mjo"][alan]=v
    assert not e._rapor(g)["kaynak"]["mjo"]["veri"]

def test_ayri_kesim():
    hazir=set()
    for f in Path("ornek").rglob("*.girdi.json"):
        r=e._rapor(json.loads(f.read_text()))
        if r["kaynak"]["ao"]["veri"]: hazir.add(r["kesim"])
        json.dumps(r,allow_nan=False)
    assert len(hazir)==3


def test_celiski():
    g=veri()
    assert len(e.envanter([g,g])["ao"]["kesimler"])==1
    h=deepcopy(g)
    h["endeks"]["ao"]["tahmin"]["2027-01-08"]=0
    r=e.envanter([g,h])
    assert len(r["ao"]["celiski"])==1 and r["ao"]["gun_sayisi"]==0 and r["nao"]["gun_sayisi"]==1

def test_eksik_sifir_olmaz():
    g=veri()
    g["endeks"]["pna"]={"tahmin":{"2027-01-08":0}}
    r=e._rapor(g)["gunler"]
    assert r["2027-01-08"]["pna"]==0 and r["2027-01-09"]["pna"] is None


# --- envanter ---

def yaz(k,ad,g):
    f=k/f"{ad}.girdi.json"
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(g if isinstance(g,str) else json.dumps(g),encoding="utf-8")

def test_envanter_ornekler():
    x=e.envanter_klasor("ornek")
    assert (x["dosya"],x["bozuk"],x["kesim_sayisi"],x["gun_sayisi"])==(13,{},7,5)
    E=x["endeks"]
    for k in ("ao","nao"):
        assert len(E[k]["kesimler"])==3 and E[k]["gun_sayisi"]==2 and E[k]["baslangiclar"]==["2026-12-26","2026-12-27","2026-12-28"]
        assert E[k]["yeniden_kurulan"]==["2026-12-27T12:40:00+00:00"] and not E[k]["celiski"]
    assert not E["pna"]["kesimler"]
    assert len(E["mjo"]["kesimler"])==3 and E["mjo"]["olcum_gunleri"]==["2026-12-25","2026-12-27"] and not E["mjo"]["degeri_degisen"]

def test_envanter_bozuk_ve_celiski(tmp_path):
    g=veri()
    h=deepcopy(g)
    h["kesim"]="2026-12-27T21:48:09+03:00"                    # aynı an, başka yazım
    h["endeks"]["nao"]["tahmin"]["2027-01-08"]=0
    yaz(tmp_path,"a/x",g); yaz(tmp_path,"b/x",h)
    yaz(tmp_path,"b/yarim",'{"kesim":'); yaz(tmp_path,"b/liste",[]); yaz(tmp_path,"b/gun",g|{"bugun":"2026-12-26"})
    (tmp_path/"b/ikili.girdi.json").write_bytes(b"\xff\xfe\x00")
    (tmp_path/"baska.json").write_text("{")
    x=e.envanter_klasor(tmp_path)
    assert x["dosya"]==6 and set(x["bozuk"])=={"b/yarim.girdi.json","b/liste.girdi.json","b/gun.girdi.json","b/ikili.girdi.json"}
    E=x["endeks"]
    assert len(E["ao"]["kesimler"])==1 and len(E["mjo"]["kesimler"])==1 and x["kesim_sayisi"]==1
    assert not E["nao"]["kesimler"] and E["nao"]["celiski"]==["2026-12-27T18:48:09+00:00"] and not E["nao"]["baslangiclar"]
    s=e.envanter_metni(x)
    assert "b/yarim.girdi.json" in s and "dışarıda: 2026-12-27T18:48:09" in s

def test_ayni_olcum_iki_gozlem_degil():
    g=veri()
    h=deepcopy(g)
    h["kesim"]="2026-12-27T19:48:09+00:00"
    m=e.envanter([g,h])["mjo"]
    assert len(m["kesimler"])==2 and m["olcum_gunleri"]==["2026-12-25"] and not m["degeri_degisen"]
    h["mjo"]["genlik"]=.6
    m=e.envanter([g,h])["mjo"]
    assert m["olcum_gunleri"]==m["degeri_degisen"]==["2026-12-25"] and not m["celiski"]

def test_envanter_araci(tmp_path):
    calis=lambda *a: subprocess.run([sys.executable,"-m","araclar.endeks35",*a],capture_output=True,text=True)
    r=calis("--envanter","ornek")
    assert r.returncode==0 and "MJO · 3 farklı kesim, 2 İstanbul günü, 2 ayrı ölçüm tarihi" in r.stdout
    assert calis("--envanter",str(tmp_path/"yok")).returncode==2 and calis().returncode==2
    assert json.loads(calis("--envanter",str(tmp_path),"--json").stdout)["dosya"]==0


# --- aynı hesap, uçtan uca (YAPAY metinler; gerçek ayrıştırıcı, _series ve girdi) ---

T=date(2026,12,27)

@pytest.fixture
def zincir(monkeypatch):
    """kur(...) → (rep, docs): indirilen metinden report._series'e kadar üretim yolu. Yalnız indirme taklit edilir."""
    def kur(rmm_atla=(),tahmin_atla=(),init=T,yer=None):
        gun=[T-timedelta(days=j) for j in range(60,1,-1)]
        olcum="\n".join(f"{d:%Y %m %d} 0.5" for d in gun)
        def tahmin(idx):
            L=[f"lead,member,time,{idx}_index,valid_time"]
            for j in range(1,16):
                if j not in tahmin_atla:
                    L+=[f"{j},{m},{init},{j/10+m*.002:.4f},{init+timedelta(days=j)}" for m in range(3)]
            return "\n".join(L)
        # Sabit faz; son iki ölçümün genliği 1'in hemen altında
        rmm="\n".join(f"{d.year} {d.month} {d.day} 0.0 {a} 7 {a} x" for d in gun if (T-d).days not in rmm_atla for a in [.996 if (T-d).days<4 else 1.5])
        def getir(url,**_):
            if url==mjo.RMM_URL: return rmm
            idx=url.split("norm.daily.")[1][:3]
            return tahmin(idx.strip(".")) if ".gefs." in url else olcum
        monkeypatch.setenv("HAVADRM_SIMDI","2026-12-27T18:00:00+00:00")
        monkeypatch.setattr(kaynak,"_kayit",{})
        for M in (tele,mjo): monkeypatch.setattr(M,"fetch_text",getir)
        monkeypatch.setattr(net,"bilgi",lambda *_: {"indirme":"2026-12-27T17:00+00:00","yayin":"2026-12-27T14:00+00:00"})
        te,R=tele.load_all(),mjo.load()
        S=report._series(te,R,SimpleNamespace(track=regime.mjo_track(R)),[],T)
        if yer: kaynak._kayit["PNA"]["yer"]=yer
        return {"series":S},{"snow":{"kaynaklar":kaynak.liste()}}
    return kur

def test_uctan_uca_fark(zincir):
    """PNA tahmini ve MJO geçmişi aynı hesapta vardır, saklanan JSON'da yoktur; eski JSON sonradan dolmaz."""
    rep,docs=zincir()
    yeni=e.hesaptan({"rep":rep},docs,False,[])
    g=json.loads(json.dumps(gunluk35.girdi({"rep":rep},docs,False,[])))
    eski=e._rapor(g)
    n=lambda r: [len(z["veri"]) for z in r["kaynak"].values()]
    assert n(yeni)==[15,15,15,39] and n(eski)==[15,15,0,1]    # MJO: 40 gün öncesinden iki gün öncesine
    assert "pna" not in g["endeks"] and "saklanmamış" in eski["kaynak"]["pna"]["eksik"]
    for k in ("ao","nao"):
        assert all(round(v,2)==eski["kaynak"][k]["veri"][d] for d,v in yeni["kaynak"][k]["veri"].items())
    say=lambda r: {q:sum(v["mjo_gozlem"][q] is not None for v in r["gunler"].values()) for q in ("12","14","21")}
    assert say(yeni)=={"12":10,"14":12,"21":19} and say(eski)=={"12":1,"14":1,"21":1}
    assert yeni["kaynak"]["mjo"]["eksik_gun"]==[] and eski["kaynak"]["mjo"]["eksik_gun"] is None
    # Saklanan genlik iki haneye yuvarlanır: 0,996 ölçümü JSON'da 1,0 görünür, 1 eşiğinin öteki yanına geçer.
    assert yeni["kaynak"]["mjo"]["veri"]["2026-12-25"]["genlik"]==.996 and eski["kaynak"]["mjo"]["veri"]["2026-12-25"]["genlik"]==1

def test_yayilim_gozlem_degildir(zincir):
    rep,docs=zincir()
    U=rep["series"]["mjo"]["extrapolated"]
    assert len(U)==15 and U[0]["date"]=="2026-12-26"
    r=e.hesaptan({"rep":rep},docs,False,[])
    assert not {x["date"] for x in U} & set(r["kaynak"]["mjo"]["veri"])
    assert r["gunler"]["2027-01-07"]["mjo_gozlem"]["12"] is None
    rep["series"]["mjo"]["observed"]+=[{k:U[0][k] for k in ("date","phase","amp")}]      # karışsa bile kaynak satırının son ölçüm tarihi yakalar
    assert not e.hesaptan({"rep":rep},docs,False,[])["kaynak"]["mjo"]["veri"]

def test_eksik_gun_yazilir_doldurulmaz(zincir):
    rep,docs=zincir(rmm_atla=(5,6),tahmin_atla=(4,))
    r=e.hesaptan({"rep":rep},docs,False,[])
    assert r["kaynak"]["mjo"]["eksik_gun"]==["2026-12-21","2026-12-22"] and r["kaynak"]["pna"]["eksik_gun"]==["2026-12-31"]
    assert r["gunler"]["2026-12-31"]["pna"] is None and r["gunler"]["2027-01-04"]["mjo_gozlem"]["14"] is None
    assert "PNA · kaynağın kapsadığı 1 gün kayıtta yok: 2026-12-31" in e.metin(r)

def test_eski_kosu_ve_koken(zincir):
    rep,docs=zincir(init=T-timedelta(days=3))
    r=e.hesaptan({"rep":rep},docs,False,[])
    assert [len(z["veri"]) for z in r["kaynak"].values()]==[0,0,0,39]
    rep,docs=zincir(yer="başka kaynak")
    r=e.hesaptan({"rep":rep},docs,False,[])
    assert r["kaynak"]["pna"]["eksik"]=="kaynak kökeni farklı" and len(r["kaynak"]["ao"]["veri"])==15

def test_olcum_yayindan_sonra_olamaz():
    g=veri()
    next(s for s in g["kaynaklar"] if s["ad"]=="MJO (RMM)")["yayin"]="2026-12-24T22:00+00:00"
    assert "erişim" in e._rapor(g)["kaynak"]["mjo"]["eksik"]


# --- hesapta mı, yalnız ekranda mı ---

def test_endeksler_kar_yuzdesini_degistirmez(monkeypatch):
    """prior: AO, NAO ve MJO `lift`i değiştirir, `p` normal değerde kalır. lagged: MJO'nun çarpanı 1; 1'den farklı tek çarpan blokajındır."""
    clim=Climatology({})
    d=T+timedelta(days=5)
    def kur(v,faz):
        t={k:{"observed":[(T,v)],"forecast":{"dates":[d],"mean":[v]}} for k in ("ao","nao","pna")}
        return regime.RegimeModel(clim,t,[{"date":d-timedelta(days=12),"rmm1":1.,"rmm2":1.,"phase":faz,"amp":2.}],[]).prior(d)
    a,b=kur(-3.,7),kur(3.,3)
    assert a["lift"]>1>b["lift"] and a["p"]==b["p"]==clim.base_rate(d)
    assert {c["signal"] for c in a["components"]}=={"AO","NAO","MJO"}
    L=lagged.detect(T,[],[{"date":T-timedelta(days=j),"phase":f,"amp":2.} for j,f in ((25,7),(20,5))],{})
    assert {x["key"] for x in L}=={"mjo78","mjo56"} and all(lagged.factor(L,T+timedelta(days=i))==1 for i in range(36))
    assert {k for k,E in lagged.EFFECTS.items() if any(x["factor"]!=1 for x in E)}=={"blok"}
