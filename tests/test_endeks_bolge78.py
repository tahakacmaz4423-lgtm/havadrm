from datetime import date
import numpy as np
import pytest
from araclar import endeks_bolge78 as a
from araclar.endeks_kosul import haftalar


@pytest.mark.parametrize("v", a.VADE)
def test_zaman(v):
    d = date(2025, 1, 1)
    assert a.son_gun(d,v) == d-(v+4)*a.G
    assert a.son_gun(d,v,11) == d-(v+11)*a.G
    assert a.kis(d) == a.kis(d-10*a.G) == 2024


@pytest.mark.parametrize("v,g", [(0,4),(21,0),(35,11)])
def test_bilinmeyen_vade(v,g):
    with pytest.raises(ValueError):
        a.son_gun(date(2025,1,1),v,g)


@pytest.mark.parametrize("baslik,sat", [
    (a.B,"2026-03-18,1,5600"),(a.B,"2025-01-02,1,5600"),
    (a.B,"2025-01-01,270,5500"),(a.B,"2025-01-01,1,NaN"),
    (a.E,"2024-12-21,0,0,0,1,1,1,0,0"),
    (a.E,"2024-12-21,0,0,0,1,1,0,1,0"),
    (a.E,"2024-12-22,0,0,0,1,1,0,0,0"),
    (a.E,"2024-12-21,0,0,0,1,1,0,0,2"),
    (a.E,"2024-12-21,0,0,0,999,1,0,0,0"),
    (a.B,"2025-01-01,1,5500\n2025-01-01,2,5555")])
def test_bozuk(tmp_path,baslik,sat):
    p=tmp_path/"veri.csv"
    p.write_text(",".join(baslik)+"\n"+sat)
    with pytest.raises(ValueError):
        a.oku(p,baslik)


def veri():
    D=[d for y in range(1999,2026) for d in haftalar(y) if d<=date(2026,3,11)]
    D=[d for d in D if not (date(2006,12,1)<=d<date(2007,6,1)) or
       d in [date(2006,12,13)+i*7*a.G for i in range(11)]]
    assert len(D)==459
    rng=np.random.default_rng(42)
    b={d:(rng.normal(),5550+rng.normal()*60) for d in D}
    e={a.son_gun(d,v,u):(i,1,1,1,1,0,1,1)
       for i,d in enumerate(D) for v in a.VADE for u in (4,11)}
    return b,e


def test_eksik():
    b,e=veri()
    with pytest.raises(ValueError):
        a.diziler(b,{})
    b.pop(min(b))
    with pytest.raises(ValueError):
        a.diziler(b,e)


def test_esikler_sadece_egitim():
    b,e=veri()
    D,Y,A,X=a.diziler(b,e)
    eg=Y<2019
    O,S=a.etiket(X[7][0],A,eg)
    A[~eg] += 1000
    yeni, s=a.etiket(X[7][0],A,eg)
    np.testing.assert_array_equal(S,s)
    np.testing.assert_array_equal(O[eg],yeni[eg])
    assert np.array_equal(O[:,2],O[:,0]*O[:,1])
    assert not yeni[~eg].any()


def test_tarih_ve_sira():
    b,e=veri()
    D,Y,A,X=a.diziler(b,e)
    for i,d in enumerate(D):
        for v in a.VADE:
            assert X[v][2][i,2]==e[d-(v+4)*a.G][0]
            assert X[v][3][i,2]==e[d-(v+11)*a.G][0]
    for v in (7,14,21):
        np.testing.assert_array_equal(X[v][3],X[v+7][2])


def test_ileri_yurume():
    b,e=veri()
    boy=[]
    def sabit(eg,o,te):
        boy.append((len(eg),len(te)))
        return np.full(len(te),o.mean())
    R=a.yurut(b,e,sabit)
    for i,y in enumerate(a.KIS):
        bekle=(sum(a.kis(d)<y for d in b),sum(a.kis(d)==y for d in b))
        assert boy[i*48:(i+1)*48]==[bekle]*48
    assert len(R)==337
    s=a.puanla(R)
    assert s["ortak_pay"]==0 and s["bakis"]==36
    assert all(r["sayisal"]["kazanc"]==0 for h in s["hedef"].values() for r in h["vadeler"].values())
    with pytest.raises(ValueError):
        a.puanla(R[:-1]+[R[0]])


def test_sonraki_kis_etkisiz():
    b,e=veri()
    ilk=a.yurut(b,e)
    ikinci=a.yurut({d:(45,6010) if a.kis(d)==2025 else x for d,x in b.items()},e)
    for (d,n,s,o,p),(_,_,s2,o2,p2) in zip(ilk,ikinci):
        np.testing.assert_array_equal(s,s2)
        np.testing.assert_array_equal(p,p2)
        if a.kis(d)<2025:
            np.testing.assert_array_equal(o,o2)
