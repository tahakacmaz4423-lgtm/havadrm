from pathlib import Path
import json
from copy import deepcopy
import pytest
from havadrm.analysis import dallar35 as m
from araclar.dallar35_prova import metin

K="2026-12-02"
J="2027-01-08"
def girdi(k="kasim"):
    return json.loads(next(Path("ornek/gunluk35_"+("cift/kasim" if k=="kasim" else "canli")).glob("*26_0541Z.girdi.json" if k=="kasim" else "*.girdi.json")).read_text())

@pytest.mark.parametrize("a,b,c",[
 ([-1,-2],[-1,-2],"serin_dusuk"),([-1,-2],[1,2],"serin_yuksek"),
 ([1,2],[-1,-2],"ilik_dusuk"),([1,2],[1,2],"ilik_yuksek"),
 ([1,-2],[1,2],"karisik"),([0,-2],[-1,-2],"karisik"),
 ([None,1],[0,1],"eksik"),([1,2],[float('nan'),2],"eksik"),
 ([1],[1,2],"eksik"),([True,2],[1,2],"eksik")])
def test_isaret(a,b,c):
    assert m.dal(a,b)==c

@pytest.mark.parametrize("d,k,n,e,c,t",[(K,"gefs16",30,3,2,22),(K,"ifs_ens",36,17,3,8),
                                        (J,"gefs16",15,4,3,13),(J,"ifs_ens",8,1,0,6)])
def test_sayim(d,k,n,e,c,t):
    G=girdi("kasim" if d==K else "aralik")
    r=m.gun(G,k,d)["gruplar"]["serin_dusuk"]
    assert [r["n"],r["yerel"]["kar"][0],r["yerel"]["merkez"][0],r["duyarlilikta_kalan"]]==[n,e,c,t]

def test_yerel_ve_hedef_grup_secmez():
    G=girdi()
    def oku():
        return {k:r["no"] for k,r in m.gun(G,"ifs_ens",K)["gruplar"].items()}
    once=oku()
    G["uyeler"]={}
    G["buyuk"]["ifs_ens"]["desen"][K]["d"]={}
    assert once==oku()
    for r in m.gun(G,"ifs_ens",K)["gruplar"].values():
        assert r["yerel"]["kar"]==[0,0,r["n"]]

def test_sira():
    G=girdi()
    once=m.gun(G,"gefs16",K)
    z=G["buyuk"]["gefs16"]["desen"]["2026-12-01"]
    z["no"]=",".join(str(x) for x in range(30,-1,-1))
    for v in z["d"].values(): v.reverse()
    assert m.gun(G,"gefs16",K)==once

@pytest.mark.parametrize("hata",["kosu","yayin","gecerli","no","bos","eski","yanlis_urun"])
def test_engel(hata):
    G=girdi()
    r=G["buyuk"]["gefs16"]["desen"]["2026-12-01"]
    q=next(z for z in G["kaynaklar"] if z["ad"]==m.a.Kaynaklar(G).bak("gefs16")["kaynak"])
    if hata=="kosu": r["kosu"]="2026-11-25T12:00+00:00"
    if hata=="yayin": q["yayin"]="2026-11-27T00:00+00:00"
    if hata=="gecerli": q["durum"]="eksik"
    if hata=="no": r["no"]="0-29,29"
    if hata=="bos": G["buyuk"]={}
    if hata=="eski": G["bugun"]="2026-11-30"
    if hata=="yanlis_urun": q["baslangic"]="2026-11-25T00:00+00:00"
    assert "neden" in m.gun(G,"gefs16",K)

def test_eksik_saat():
    G=girdi()
    r=G["uyeler"]["gefs16"]["ist"][K]
    r["saat"]=23
    x=m.gun(G,"gefs16",K)["gruplar"]["serin_dusuk"]
    assert x["yerel"]["kar"]==[3,0,27]

def test_farkli_kosu():
    G=girdi()
    G["uyeler"]["gefs16"]["ist"][K]["kosu"]="2026-11-25T12:00+00:00"
    assert m.gun(G,"gefs16",K)["gruplar"]["serin_dusuk"]["yerel"]["kar"]==[0,0,30]

def test_eksik_deger():
    G=girdi()
    G["buyuk"]["gefs16"]["desen"]["2026-12-01"]["d"]["balkan"][0]=None
    assert m.gun(G,"gefs16",K)["gruplar"]["eksik"]["no"]==[0]

def test_sinir():
    assert m.dal([-1,-2],[-20,-30],1,20)=="karisik"
    assert m.dal([-1.1,-2],[-21,-30],1,20)=="serin_dusuk"

def test_ornekler():
    for f in Path("ornek").rglob("*.girdi.json"):
        G=json.loads(f.read_text())
        once=deepcopy(G)
        A=m.analiz(G)
        assert G==once and len(A["gunler"])==35
        json.dumps(A,allow_nan=False)
        for d,modeller in A["gunler"].items():
            for k,x in modeller.items():
                if "neden" in x: continue
                assert x["oncu"]==[m.a.kaydir(d,-2),m.a.kaydir(d,-1)]
                assert all(g<d for g in x["oncu"])
                L=[]
                for z in x["gruplar"].values():
                    L.extend(z["no"])
                    assert all(sum(y)==z["n"] and min(y)>=0 for y in z["yerel"].values())
                assert len(L)==len(set(L))==x["n"]
    R=m.analiz(girdi("aralik"))
    assert all("neden" in y for y in R["gunler"]["2027-01-31"].values())
    assert "ölçülemedi" in metin(m.analiz(girdi()),K)
    assert "%" not in metin(R,J)


def test_iki_sinir_ayri():
    z=m.gun(girdi(),"ifs_ens",K)["gruplar"]["serin_dusuk"]
    assert z["dar_yerel"]["kar"]==[3,5,0]
    assert z["dar_yerel"]["merkez"]==[0,8,0]
    assert z["yerel"]["merkez"]==[3,33,0]


def test_uzak_ufuk():
    R=m.analiz(girdi("aralik"))["gunler"]
    assert R["2027-01-21"]["gefs35"]["n"]==31
    assert "neden" in R["2027-01-21"]["ifs_ens"]
    assert R[J]["gefs35"]["aile"]==R[J]["gefs16"]["aile"]
