from datetime import date
import csv
import numpy as np
import pytest
from araclar import alan7e as a


def hafta():
    return {k:np.full((11,7,len(a.EK[k][0]),len(a.EK[k][1])),v,dtype=float)
            for k,v in zip(a.ALAN,[273.15,5500,101000,10])}


def test_sabit():
    assert a.gostergeler(hafta())==pytest.approx((0,5500,0,5500,0,0,0,11))


def test_konum():
    w=hafta()
    w["psl"][:,:,2:5,2:6]+=1200
    w["ua"][:,:,6:8,2:9]-=4
    w["tas"][:,:,2,1]+=2
    w["zg"][:,:,8,6]-=120
    t,z,x,y,dp,du,*_=a.gostergeler(w)
    assert (dp,du,t,z)==pytest.approx((12,4,1,5440))
    assert 0<x<1 and 5440<y<5500


@pytest.mark.parametrize("gun,boy,son",[(3,2,1),(3,1,0),(2,2,0)])
def test_ters(gun,boy,son):
    z=hafta()["zg"]
    z[2,:gun,4,2:2+boy]=5800
    assert a.ters(z)==son


def test_ayri_uyeler():
    z=hafta()["zg"]
    z[0,:2,4,3:6]=5800
    z[1,2,4,3:6]=5800
    assert a.ters(z)==0


def test_ruzgar():
    w=hafta()
    w["ua"][6,2]=304890
    assert a.gostergeler(w)[-1]==10
    assert a.gostergeler(w)[5]==0
    w["ua"][7,1,0,0]=np.nan
    with pytest.raises(ValueError):
        a.gostergeler(w)


@pytest.mark.parametrize("k",["tas","zg","psl"])
def test_eksik(k):
    w=hafta()
    w[k][0,0,0,0]=np.nan
    with pytest.raises(ValueError):
        a.gostergeler(w)


@pytest.mark.parametrize("alan",["X","Y","P","M","L"])
def test_eksen(alan):
    y,x,*_=a.EK["zg"]
    r=dict(S=np.array([14000]),X=x,Y=y,P=np.array([500]),L=np.arange(35)+.5,M=np.arange(11),
           zg=np.full((1,1,11,35,10,11),5500))
    assert a.denetle("zg",r).shape==(1,11,35,10,11)
    r[alan]=r[alan]+1
    with pytest.raises(ValueError):
        a.denetle("zg",r)


@pytest.mark.parametrize("hata",["tarih","birim","eksik","tekrar","bozuk"])
def test_girdi(tmp_path,hata):
    d=date(2014,12,3)
    rows=[[d,d-v*a.G,v,2,1,5500,2,5400,0,10,1,11] for v in a.V]
    p=tmp_path/"a.csv"
    def run():
        with p.open("w") as f:
            csv.writer(f).writerows([a.BASLIK,*rows])
        return a.satirlar(p,{d})
    assert len(run())==5
    if hata=="tarih":rows[0][1]=d+a.G
    if hata=="birim":rows[0][4]=270
    if hata=="eksik":rows.pop()
    if hata=="tekrar":rows.append(rows[0])
    if hata=="bozuk":rows[0][-1]=9
    with pytest.raises(ValueError):
        run()
