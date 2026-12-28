from datetime import date
import numpy as np
import pytest
from araclar import kalibrasyon79 as a


def veri():
    y=np.repeat(a.e.KIS,2)
    o=np.array([[i%2,int(i%3==0),int(i%4==1)] for i in range(len(y))])
    p=np.full((len(y),3,9),.4)
    p[:,1,1]=.1
    return y,o,p


def test_baslangic():
    y,o,p=veri()
    r=a.duzelt(y,o,p)
    assert np.isnan(r[:10]).all() and np.isfinite(r[10:]).all()
    np.testing.assert_array_equal(r[10:12,...,1],r[10:12,...,2])
    np.testing.assert_allclose(r[10:,...,0],p[10:])


def test_pencere():
    y,o,p=veri()
    o[:]=0
    o[:2]=1
    r=a.duzelt(y,o,p)
    assert r[10,0,0,1]==pytest.approx(.2)
    assert r[12,0,0,1]==pytest.approx(0)
    assert r[12,0,0,2]==pytest.approx(1/6)


def test_gelecek_yok():
    y,o,p=veri()
    r=a.duzelt(y,o,p)
    o[y>=2017]=1-o[y>=2017]
    p[y>2017]=.99
    s=a.duzelt(y,o,p)
    np.testing.assert_array_equal(r[y<=2017],s[y<=2017])
    assert not np.array_equal(r[y>2017],s[y>2017])


def test_hedef_ve_model_ayri():
    y,o,p=veri()
    r=a.duzelt(y,o,p)
    p[0,2,3]+=.2
    s=a.duzelt(y,o,p)
    np.testing.assert_array_equal(r[:,:2],s[:,:2])
    np.testing.assert_array_equal(r[:,:,0],s[:,:,0])
    assert r[10,2,3,2]!=s[10,2,3,2]


def test_sinir():
    y,o,p=veri()
    o[:10,0]=0
    p[:10,0]=1
    o[:10,1]=1
    p[:10,1]=0
    r=a.duzelt(y,o,p)
    assert r[10,0,0,1]==0 and r[10,1,0,1]==1


@pytest.mark.parametrize("hata", ["ters","eksik","etiket","nan","yuzde"])
def test_ret(hata):
    y,o,p=veri()
    if hata=="ters":
        y=y[::-1]
    elif hata=="eksik":
        y[y==2007]=2006
    elif hata=="etiket":
        o[1,0]=2
    elif hata=="nan":
        p[0,0,0]=np.nan
    else:
        p[0,0,0]=1.1
    with pytest.raises(ValueError):
        a.duzelt(y,o,p)


def test_siralama():
    y=np.array([2011,2011,2012,2012,2013,2013])
    o=np.array([1,0,1,0,0,0])
    p=np.array([.9,.1,.2,.2,.1,.6])
    assert a.siralama(y,o,p)==dict(cift=2,oran=.75)
    assert a.siralama(y,o,p+.01)==a.siralama(y,o,p)
    assert a.siralama(y,0*o,p)["oran"] is None


def test_nokta_eslesmesi(tmp_path):
    p=tmp_path/"g.csv"
    p.write_text(",".join(a.b.BASLIK)+"\n"+"".join(
        f"{date(2025,1,i)},1,3,5400,5500\n" for i in range(1,8)))
    with pytest.raises(ValueError,match="bölge"):
        a.nokta({date(2025,1,1):(1,5450)},p)


def test_blok():
    y=np.repeat(a.YILLAR,2)
    x=np.ones((len(y),3,2))*.05
    k,pay=a.aralik(y,x,709)
    assert pay==pytest.approx(0)
    assert a.ozet(k[:,0,0],pay,np.full(15,2))["iyi_kis"]==15
    with pytest.raises(ValueError):
        a.aralik(y[2:],x[2:],709)


def test_ayni_hafta_iki_kez():
    with pytest.raises(ValueError,match="Tekil"):
        a.hazir([(date(2015,1,1),1,None,np.zeros(3),np.ones((3,4,4)))]*337)
