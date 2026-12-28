from datetime import date
from io import BytesIO
import numpy as np
import pytest
from scipy.io import netcdf_file
from araclar import bolge77 as b, sile77 as s


def yap(k="air",y=2025,degis=""):
    a,son=b.aralik(y)
    N=(son-a).days+1
    f=BytesIO()
    ds=netcdf_file(f,"w",version=2)
    for key,unit,ver in [("lon","degrees_east",[30,20] if degis!="lon" else [30,21]),
                         ("time",f"hours since {y}-01-01 00:00:00",np.arange(N)*24+(1 if degis=="zaman" else 0)),
                         ("lev","Pa",[100*b.ALAN[k][1] if degis!="seviye" else 1]),
                         ("lat","degrees_north",[40,45])]:
        ds.createDimension(key,len(ver))
        v=ds.createVariable(key,"d",(key,))
        v.units=unit
        v[:]=ver
    x=ds.createVariable(k,"h",("lon","time","lev","lat"))
    x.units="F" if degis=="birim" else ("K" if k=="air" else "m")
    x.scale_factor=0.5
    x.add_offset=0.
    x.missing_value=-32000
    x[:]=0
    ilat=1 if k=="air" else 0
    t=550 if ilat else 11000
    x[0,:,0,ilat]=t
    x[1,:,0,ilat]=t+10
    if degis=="eksik":
        x[0,0,0,ilat]=-32000
    ds.flush()
    data=f.getvalue()
    ds.close()
    return data


def test_net():
    for y,n in [(2024,366),(2025,365),(2026,76)]:
        for k in b.ALAN:
            r=b.oku(yap(k,y),y,k)
            assert len(r)==n and max(r)==b.aralik(y)[1]
            assert r[min(r)]==pytest.approx((6.85,1.85) if k=="air" else (5505.,5500.))


@pytest.mark.parametrize("h",["lon","seviye","zaman","birim","eksik"])
def test_red(h):
    with pytest.raises(ValueError):
        b.oku(yap(degis=h),2025,"air")


def test_format():
    with pytest.raises(ValueError):
        b.oku(b"<html>",2025,"air")
    assert b.sorgu(2026,"hgt")[1]["time_end"]=="2026-03-17T00:00:00Z"
    assert b.sorgu(2016,"air")[1]["vertCoord"]==850


def test_yeniden(tmp_path,monkeypatch):
    c=[]
    def getir(y,k):
        c.append(k)
        return yap(k,y)
    monkeypatch.setattr(b,"indir",getir)
    monkeypatch.setattr(b.time,"sleep",lambda *_:None)
    for _ in range(2):
        v=b.gunler(tmp_path,[2025],True)
    assert c==["air","hgt"]
    assert b.haftalar(v,[date(2025,1,1)])==[(date(2025,1,1),4.35,5502.5)]
    with pytest.raises(FileExistsError): b.sakla(tmp_path/"r1_air_2025.nc",b"")
    del v["hgt"][date(2025,1,2)]
    assert not b.haftalar(v,[date(2025,1,1)])


def test_eksik_indirme(tmp_path,monkeypatch):
    monkeypatch.setattr(b,"indir",lambda *_:b"eksik")
    with pytest.raises(RuntimeError):
        b.gunler(tmp_path,[2025],True)
    assert not list(tmp_path.iterdir())


def test_sinir():
    d=date(2026,3,11)
    v={k:{d+i*b.G:(1,1) for i in range(14)} for k in b.ALAN}
    assert len(b.haftalar(v,[d,d+7*b.G]))==1


def test_sile():
    d=date(2008,12,31)
    A=np.zeros((168,5))
    A[0,3]=2
    A[1,4]=1.4
    assert s.dene(d,A)==(1.4,.98,1,0,1,1)
    A[0,0]=5
    assert s.dene(d,A)==(3.5,3.5,1,1,1,1)
    A[-1,4]=float("nan")
    with pytest.raises(ValueError): s.dene(d,A)


def test_istanbul():
    assert len(list(s.saatler(date(2009,3,25))))==167
    assert len(list(s.saatler(date(2009,10,21))))==169
    assert len(list(s.saatler(date(2025,3,26))))==168
    class R:
        shape=(721,1440,8784)
        def __getitem__(self,idx):
            assert idx[0:2]==(slice(524,526),slice(834,839))
            n=idx[2].stop-idx[2].start
            return np.broadcast_to(np.arange(10).reshape(2,5,1),(2,5,n))
    yil=[]
    def ac(y):
        yil.append(y)
        return R()
    x=s.oku(date(2008,12,31),ac)
    assert yil==[2008,2009] and x.shape==(168,5) and list(x[0])==[2,5,3,4,9]
