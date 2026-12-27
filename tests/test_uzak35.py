import json
from pathlib import Path
from copy import deepcopy
import pytest
from havadrm.analysis import uzak35 as u

def veri(path="gunluk35_canli/*.girdi.json"):
    return json.loads(next(Path("ornek").glob(path)).read_text())

def h(g):
    return g["buyuk"]["gefs16"]["hareket"]

def dun():
    return veri("gunluk35_cift/aralik/*26_*.girdi.json")

def kaynak(g):
    return next(r for r in g["kaynaklar"] if r["ad"] == u.a.Kaynaklar(g).bak("gefs35")["kaynak"])

D="2027-01-20"

def test_kayit():
    g=veri()
    kop=deepcopy(g)
    R=u.analiz(g,dun())
    q=R["pencereler"][D]
    assert g==kop and q["vade"]==[23,24,25,26,27]
    assert q["ham"]["111"]==6 and q["duyarlilik"]["111"]==5
    assert q["ham"]["011"]==3 and q["fark"]["ham"]["111"]==5
    assert R["eksik_hedef_gunleri"]==["2027-01-31"]
    assert R["bloklar"][-1]["ham"]==dict(var=3,yok=0,bilinmiyor=28,tam_pencere=1)
    assert "%" not in u.metin(R)
    assert "fark" not in R["pencereler"]["2027-01-28"]

def test_dogrudan_say():
    files=list(Path("ornek/gunluk35_cift").rglob("*.girdi.json"))+list(Path("ornek/gunluk35_canli").glob("*.girdi.json"))
    assert len(files)==5
    for p in files:
        g=json.loads(p.read_text())
        r=u.analiz(g)
        assert len(r["pencereler"])==19
        assert sum("neden" not in x for x in r["pencereler"].values())==18
        assert sum(bool(x.get("duyarlilik")) for x in r["pencereler"].values())==15
        G=h(g)["gun"]
        for z in r["bloklar"]:
            hits=set()
            for j,x in r["pencereler"].items():
                if "neden" in x or j<z["ilk"] or x["hedef"][-1]>z["son"]: continue
                yes={m for m in range(31) if all(G[t]["rusya"][m]<0 for t in x["once"])
                     and all(G[t]["balkan"][m]<0 and G[t]["oluk"][m]<0 for t in x["hedef"])}
                assert len(yes)==x["ham"]["111"]
                hits.update(yes)
            assert len(hits)==z["ham"]["var"]
        for x in r["pencereler"].values():
            if "neden" in x: continue
            assert sum(x["ham"].values())==31
            if x["duyarlilik"]:
                assert sum(x["gecis"].values())==sum(x["duyarlilik"].values())==31
                assert x["duyarlilik"]["111"]<=x["ham"]["111"]
        json.dumps(r,allow_nan=False)

@pytest.mark.parametrize("hata",["no","kosu","gelecek","eski","yayin","eksik","degil","naif","gun","eksik_alan"])
def test_kaynak(hata):
    g=veri()
    q=kaynak(g)
    if hata=="no": h(g)["no"]="0-29,29"
    if hata=="kosu": h(g)["kosu"]="2026-12-27T00:00:00+00:00"
    if hata=="gelecek": q["baslangic"]=h(g)["kosu"]="2026-12-28T00:00+00:00"
    if hata=="eski": q["baslangic"]=h(g)["kosu"]="2026-12-21T00:00+00:00"
    if hata=="yayin": q["yayin"]="2026-12-25T00:00+00:00"
    if hata=="eksik": q["durum"]="eksik"
    if hata=="degil": q["baslangic"]=h(g)["kosu"]="2026-12-26T06:00+00:00"
    if hata=="naif": h(g)["kosu"]="2026-12-26T00:00"
    if hata=="gun": g["bugun"]="2026-12-26"
    if hata=="eksik_alan": g.pop("buyuk")
    assert "neden" in u.analiz(g)

@pytest.mark.parametrize("deger",[False,float("inf"),float("nan"),None,"0"])
def test_deger(deger):
    g=veri()
    h(g)["gun"][D]["balkan"][0]=deger
    x=u.analiz(g,dun())["pencereler"][D]
    assert x["ham"]["eksik"]==1 and x["gecerli"]==30
    assert "fark" not in x

def test_sirali():
    g=veri()
    R=u.analiz(g)
    h(g)["no"]=",".join(str(i) for i in reversed(range(31)))
    for l in h(g)["gun"].values():
        for v in l.values(): v.reverse()
    assert u.analiz(g)==R

def test_tek_uye_ve_takvim():
    g=veri()
    for x in h(g)["gun"].values():
        for k in u.ALAN: x[k]=[-1.0]*31
    b=u.analiz(g)["bloklar"][1]
    assert b["ham"]["var"]==31 and b["pencere"]==5
    for x in h(g)["gun"].values():
        x["rusya"]=[-1.0]*15+[2.0]*16
        x["balkan"]=[2.0]*15+[-1.0]*16
    assert u.analiz(g)["bloklar"][1]["ham"]["var"]==0

def test_yerel_yok():
    g=veri()
    r=u.analiz(g)
    for k in ("ec46","pencereler","uyeler","takip","hareket"): g.pop(k,None)
    assert r==u.analiz(g)

def test_eksik_gun():
    g=veri()
    del h(g)["gun"][D]
    RR=u.analiz(g)
    assert RR["pencereler"][D]["eksik_gun"]==[D]
    assert "ham" not in RR["pencereler"][D]

def test_sinir():
    assert u.ek("balkan",25)==pytest.approx(3.66*.29)
    assert u.ek("balkan",33) is None and u.ek("balkan",10) is None
    assert u._grup(([-1,0],[-1]*3,[-1]*3))=="011"

def test_eski_kosu_ile_fark_yok():
    g=veri()
    d=dun()
    kaynak(d)["baslangic"]=h(d)["kosu"]=h(g)["kosu"]
    assert "fark_yok" in u.analiz(g,d)

def test_sonuc_bilinmiyor():
    g=veri()
    h(g)["gun"][D]["oluk"]=[]
    assert u.analiz(g)["pencereler"][D]["neden"]=="tam üye yok"
