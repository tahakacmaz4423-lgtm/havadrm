from datetime import date
from copy import deepcopy
import numpy as np
import pytest
from araclar import endeks_katki as a

def test_dort_gun():
    d=date(2024,1,15)
    s={d-a.G*i:i for i in range(12)}
    r={d-a.G*i:(i,i) for i in range(12)}
    assert a.gecmis([s]*3,r,d,4)==[5,5,5,4,4]
    assert a.gecmis([s]*3,r,d,7)==[8,8,8,7,7]
    del s[d-5*a.G]
    with pytest.raises(KeyError): a.gecmis([s]*3,r,d,4)
    with pytest.raises(ValueError): a.gecmis([s]*3,r,d,0)


def test_egitim_ayri():
    A=np.arange(18).reshape(9,2)
    y=np.array([0,1,1,0,0,0,1,1,1])
    p=a.olasilik(A,y,A[:1])
    assert 0<p[0]<1
    assert p[0]==pytest.approx(a.olasilik(A,y,np.array([[0,1],[700,310]]))[0])
    with pytest.raises(ValueError): a.olasilik(A,y*0,A)


def test_sabit():
    X=np.zeros((10,2))
    assert np.allclose(a.olasilik(X,np.array([1]*3+[0]*7),X),.3)


def test_gelecek_kis():
    rng=np.random.default_rng(4)
    rows=[(k,v,date(k,12,1)+i*7*a.G,i%2,rng.normal(size=8)) for k in a.YILLAR
          for v in a.V for i in range(4)]
    x=a.bloklar(rows)
    z=a.bloklar([(k,v,d,1-y if k==2015 else y,j) for k,v,d,y,j in rows])
    assert x!=z
    assert all(x[v][:-1]==z[v][:-1] for v in x)
    assert x["0"][0][0]==2006 and len(x["0"])==10
    with pytest.raises(ValueError): a.bloklar(rows+rows[:1])


def test_esli_skor():
    z={str(v):[[k,10,5,3,2,1,2,2,2,2] for k in a.YILLAR[7:]] for v in a.V}
    t=a.ozet(z)["28"]
    assert t["kazanc"]==.1 and t["aralik"]==[.1,.1] and t["iyi_kis"]==10
    for i,v in [(0,2000),(1,0),(2,4),(4,float("nan")),(5,-1)]:
        u=deepcopy(z)
        u["7"][0][i]=v
        with pytest.raises(ValueError): a.ozet(u)


def test_celiski():
    assert a.biricik([(1,3),(1,3)])=={1:3}
    with pytest.raises(ValueError): a.biricik([(1,3),(1,4)])


def test_nokta(tmp_path):
    t=date(2002,12,1)
    data=[dict(latitude=x,longitude=y,timezone="Europe/Istanbul",
               daily_units={"snowfall_sum":"cm"},daily={"time":[str(t)],"snowfall_sum":[2 if x>41 else 0]})
          for x,y in a.NOKTA]
    p=tmp_path/"era2002.json"
    p.write_text(a.json.dumps(data))
    assert a.kar(tmp_path,2002,False)[t]==2
    assert a.kar(tmp_path,2002,True)[t]==0
    data[0]["daily"]["snowfall_sum"][0]=None
    p.write_text(a.json.dumps(data))
    assert t not in a.kar(tmp_path,2002,False)
    data[1]["daily_units"]["snowfall_sum"]="mm"
    p.write_text(a.json.dumps(data))
    with pytest.raises(ValueError): a.kar(tmp_path,2002,False)


def test_eksen(tmp_path):
    gun=(date(2001,11,7)-date(1960,1,1)).days
    a1=dict(S=[gun],M=np.arange(11),L=np.arange(35)+.5,X=[29],Y=[41],boyut=list("SMLYX"))
    A=np.zeros((1,11,35,1,1))
    np.savez(tmp_path/"hindcast_2001_tas.npz",tas=A+273,**a1)
    p=tmp_path/"hindcast_2001_pr.npz"
    A[0,1,34]=2/86400
    np.savez(p,pr=A,**a1)
    a2=a.kosular(tmp_path,2001)[date(2001,11,7)]
    assert a2.sum()==1 and a2[1,34]
    np.savez(p,pr=A,**(a1|{"M":np.arange(11)[::-1]}))
    with pytest.raises(ValueError): a.kosular(tmp_path,2001)
