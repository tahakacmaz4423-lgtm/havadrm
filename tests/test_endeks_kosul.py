from datetime import date
import numpy as np
import pytest
from araclar import endeks_kosul as e


def yapay():
    rng=np.random.default_rng(92)
    return [(y,d,v,i%2,int(i==1),int(rng.integers(12)) if y<2016 else None,
             i%2,(i+1)%2,i%3-1,0,1,1)
            for y in range(1999,2026) for i,d in enumerate(list(e.haftalar(y))[:6])
            for v in e.V]


def test_iki_pencere():
    d=date(2025,1,1)
    for v in e.V:
        t,u=e.tarihler(d,v)
        assert (d+3*e.G-t).days==v+7 and (t-u).days==7 and t<=d-(v+4)*e.G
    with pytest.raises(ValueError): e.tarihler(d,0)


def test_ham_genlik():
    t=date(2025,1,1)
    def d(x): return {t-i*e.G:x for i in range(3)}
    s=[d(-.5),d(-.5),d(.5)]
    for faz,amp,m in [(4,.996,0),(4,1,-1),(5,1,1),(8,1.004,1)]:
        assert e.isaret(s,{t:(faz,amp)},t)==(1,1,m)
    s[1][t]=-.49
    assert e.isaret(s,{t:(1,1)},t)[0]==0
    s[0].pop(t-2*e.G)
    with pytest.raises(KeyError): e.isaret(s,{t:(1,1)},t)


def test_belge(tmp_path):
    p=tmp_path/"haftalar.csv"
    x=yapay()
    e.yaz(x,p)
    with pytest.raises(FileExistsError): e.yaz(x,p)
    assert e.oku(p)==x
    e.dogrula(x)
    for z in (x[:-1],x+x[:1],x[24:]):
        with pytest.raises(ValueError): e.dogrula(z)


@pytest.mark.parametrize("i,deger",[(1,date(2000,12,1)),(2,35),(3,1),(4,1),(5,12),(6,-1),(8,4)])
def test_kaymis(i,deger):
    a=yapay()
    r=list(a[0])
    r[i]=deger
    a[0]=tuple(r)
    with pytest.raises(ValueError): e.dogrula(a)


def test_yeni_gefs_uydurulmaz():
    a=yapay()
    b=[q[:5]+(1,)+q[6:] if q[0]>2015 else q for q in a]
    with pytest.raises(ValueError): e.dogrula(b)
    c=[q[:5]+(0,)+q[6:] if q[0]<=2015 else q for q in a]
    assert e.tek(a,7,True)==e.tek(c,7,True)


def test_sonraki_kis_giremez():
    a=yapay()
    for yeni,y in [(False,2015),(True,2025)]:
        b=[q[:3]+(1-q[3],0)+q[5:] if q[0]==y else q for q in a]
        x,z=[e.tek(s,28,yeni) for s in (a,b)]
        assert len(x)==60 and x[0][0]==y-9
        assert x[:-6]==z[:-6] and x[-1][5:]==z[-1][5:] and x!=z


def test_esli_haftalar():
    x={v:[(y,"",0,1,1,.5,.5,0.,1.) for y in range(10)] for v in e.V}
    z=e.toplu(x)["7"]
    assert z["aralik"]==[.25,.25] and z["kazanc"]==.25 and z["iyi_kis"]==10
    assert z["onceki_kazanc"]==-.75 and z["grup"]["1,1"]==[10,0]
    x[28].pop()
    with pytest.raises(ValueError): e.toplu(x)
