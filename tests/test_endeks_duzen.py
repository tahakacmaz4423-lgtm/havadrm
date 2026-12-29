from datetime import date
import numpy as np
import pytest

from araclar import endeks_duzen as d, endeks_bolge as b
from tests.test_endeks_kosul import yapay


def veri():
    rows=yapay()
    z={q[1]:(q[3],7,q[3]) for q in rows}
    return rows,z


def test_ortalama():
    t=date(2010,12,29)
    s={t+j*d.G:-.5 for j in range(7)}
    assert d.ortak(s,s,t)==(1,7)
    a=s.copy()
    a[t]=-.49
    assert d.ortak(s,a,t)==(0,7)
    a[t]=np.nan
    assert d.ortak(s,a,t)==(None,6)
    del a[t]
    assert d.ortak(a,s,t)==(None,6)


def test_dosya(tmp_path):
    p=tmp_path/"z.csv"
    h,z=veri()
    z[h[0][1]]=(None,6,0)
    d.yaz(p,z)
    d.dogrula(h,d.oku(p))
    assert d.oku(p)==z
    with pytest.raises(FileExistsError): d.yaz(p,z)
    with p.open("a") as f:
        f.write(f"{h[0][1]},0,7,0\n")
    with pytest.raises(ValueError): d.oku(p)


@pytest.mark.parametrize("v",[(None,7,0),(1,6,0),(2,7,0),(1,7,1)])
def test_etiket(v):
    rows,z=veri()
    z[rows[0][1]]=v
    with pytest.raises(ValueError): d.dogrula(rows,z)


def test_ayri_hedef():
    rows,z=veri()
    gun={q[1]+j*d.G:q[3] for q in rows for j in range(7)}
    a=d.sinav(rows,z,gun)
    for t in gun:
        gun[t]=1-gun[t]
    b2=d.sinav(rows,z,gun)
    assert a["kar_kontrol"]!=b2["kar_kontrol"]
    assert a["duzen"]==b2["duzen"] and a["eslesme"]!=b2["eslesme"]
    del gun[rows[0][1]]
    with pytest.raises(ValueError): d.sinav(rows,z,gun)


def test_egitim():
    rows,z=veri()
    t=rows[-1][1]
    eski=d.oncu(rows,z,14)
    z[t]=(0,7,z[t][2])
    yeni=d.oncu(rows,z,14)
    assert eski[:-1]==yeni[:-1] and eski[-1][4:]==yeni[-1][4:] and eski!=yeni


def test_esli():
    r={v:[(y,"",1,0,.5,.5,1.) for y in range(2006,2026)] for v in d.k.V}
    x=d.puanla(r)["7"]
    assert x["kazanc"]==.25 and x["aralik"]==[.25,.25]
    assert x["onceki_durum"]["1"]["kazanc"] is None
    r[7].pop()
    with pytest.raises(ValueError): d.puanla(r)


def test_bolge(tmp_path):
    t=date(2020,12,30)
    for y,n in [(2020,366),(2021,365)]:
        Z=np.zeros((n,13,36))
        Z[:,8,2]=5400
        Z[:,8,3]=5500
        np.save(tmp_path/f"ncep_z_{y}.npy",Z)
        T=np.zeros_like(Z)
        T[:,7,2:4]=273.15 if y==2020 else 7
        np.save(tmp_path/f"ncep_t_{y}.npy",T)
    assert b.bolge(tmp_path,{t})==([(t,5.,5450.)],[])
    (tmp_path/"ncep_z_2020.npy").unlink()
    assert b.bolge(tmp_path,{t})==([],["z2020"])


@pytest.mark.parametrize("s",[(365,13,36),(366,13,36)])
def test_boza(tmp_path,s):
    np.save(tmp_path/"ncep_z_2020.npy",np.zeros(s))
    with pytest.raises(ValueError): b.yil_oku(tmp_path,"z",2020)
