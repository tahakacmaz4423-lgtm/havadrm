"""7D.7 • NOAA PSL NCEP/NCAR R1 günlük NCSS alt kümesi. Tek başına çalışır."""
import argparse
import csv
from datetime import date,datetime,timedelta,timezone
from io import BytesIO
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time

import numpy as np
from scipy.io import netcdf_file

SON=date(2026,3,17)
G=timedelta(days=1)
URL="https://psl.noaa.gov/thredds/ncss/grid/Datasets/ncep.reanalysis.dailyavgs/pressure/"
ALAN={"air":(45,850),"hgt":(40,500)}
LIMIT=2000000


def aralik(y):
    if not 1999<=y<=2026:
        raise ValueError("Yıl")
    return date(y,1,1),min(date(y,12,31),SON)


def sorgu(y,k):
    a,b=aralik(y)
    lat,seviye=ALAN[k]
    return URL+f"{k}.{y}.nc",dict(var=k,north=lat+1,south=lat-1,west=19,east=31,
        vertCoord=seviye,time_start=f"{a}T00:00:00Z",time_end=f"{b}T00:00:00Z",accept="netcdf3")


def metin(x):
    return (x.decode("ascii") if isinstance(x,bytes) else str(x)).strip().lower()


def sayi(v):
    x=v[:].astype(float)
    for key in ("_FillValue","missing_value"):
        if hasattr(v,key):
            x[np.isin(x,getattr(v,key))]=np.nan
    return x*float(getattr(v,"scale_factor",1))+float(getattr(v,"add_offset",0))


def oku(raw,y,k):
    if len(raw)>LIMIT or raw[:4] not in (b"CDF\x01",b"CDF\x02"):
        raise ValueError("NetCDF3 değil veya boyut aşıldı")
    a,b=aralik(y)
    lat,seviye=ALAN[k]
    with netcdf_file(BytesIO(raw),"r",mmap=False) as f:
        v=f.variables[k]
        eks={}
        for dim in v.dimensions:
            z=f.variables[dim]
            bir=metin(z.units)
            if bir in ("degrees_north","degree_north","degrees_n"):
                ad="lat"
            elif bir in ("degrees_east","degree_east","degrees_e"):
                ad="lon"
            elif bir in ("hpa","mb","millibar","millibars","pa","mbar"):
                ad="p"
            elif " since " in bir:
                ad="t"
            else:
                raise ValueError("Eksen birimi "+bir)
            if ad in eks or z.dimensions!=(dim,):
                raise ValueError("Eksen çakışması")
            eks[ad]=(dim,sayi(z),bir)
        if set(eks)!={"t","lat","lon","p"}:
            raise ValueError("Dört doğrulanabilir eksen gerekli")
        X=sayi(v).transpose([v.dimensions.index(eks[c][0]) for c in ("t","p","lat","lon")])
        def index(ad,deger):
            i=np.flatnonzero(np.isclose(eks[ad][1],deger,rtol=0,atol=1e-5))
            if len(i)!=1:
                raise ValueError(f"Eksen {ad} {deger}")
            return int(i[0])
        iz=index("p",seviye*(100 if eks["p"][2]=="pa" else 1))
        ij=index("lat",lat)
        A=X[:,iz,ij,:][:,[index("lon",20),index("lon",30)]]
        bir=metin(v.units)
        if k=="air":
            if bir in ("k","kelvin","degk","degrees_k"):
                A=A-273.15
            elif bir not in ("degc","c","degree_celsius","degrees_celsius","celsius","degrees_c"):
                raise ValueError("850 hPa sıcaklık birimi "+bir)
            lo,hi=-65,60
        else:
            if bir not in ("m","meter","meters","gpm","geopotential meters"):
                raise ValueError("500 hPa yükseklik birimi "+bir)
            lo,hi=4300,6200
        if not ((A>=lo)&(A<=hi)).all():
            raise ValueError("Eksik veya geçersiz hücre")
        ad,t,bir=eks["t"]
        if metin(getattr(f.variables[ad],"calendar","standard")) not in ("standard","gregorian","proleptic_gregorian"):
            raise ValueError("Takvim")
        bir,ref=bir.split(" since ",1)
        ref=re.sub(r" *(utc|z)$","",ref.strip())
        ref=re.sub(r"\b(\d)\b",r"0\1",ref)
        bas=datetime.fromisoformat(ref)
        if bas.tzinfo:
            bas=bas.astimezone(timezone.utc).replace(tzinfo=None)
        saniye={"days":86400,"hours":3600,"minutes":60,"seconds":1}[bir]
        bekle=(datetime(a.year,1,1)-bas).total_seconds()+np.arange((b-a).days+1)*86400
        if t.shape!=bekle.shape or not np.allclose(t*saniye,bekle,atol=1,rtol=0):
            raise ValueError("UTC gün/saat dizisi")
        return {a+i*G:tuple(map(float,x)) for i,x in enumerate(A)}


def indir(y,k):
    import httpx
    url,par=sorgu(y,k)
    with httpx.stream("GET",url,params=par,timeout=45,follow_redirects=False,
                      headers={"User-Agent":"Python scientific data client"}) as r:
        if r.status_code!=200:
            raise ValueError(f"HTTP {r.status_code}")
        buf=bytearray()
        for c in r.iter_bytes(chunk_size=65536):
            buf.extend(c)
            if len(buf)>LIMIT:
                raise ValueError("Boyut sınırı")
        return bytes(buf)


def sakla(p,raw):
    p.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=p.parent,delete=False) as t:
        gec=Path(t.name)
        try:
            t.write(raw)
            t.close()
            os.link(gec,p)
        finally:
            gec.unlink(missing_ok=True)


def gunler(depo,yillar,ag=False):
    veri={k:{} for k in ALAN}
    for y in yillar:
        for k in ALAN:
            p=depo/f"r1_{k}_{y}.nc"
            if p.exists():
                d=oku(p.read_bytes(),y,k)
            elif ag:
                try:
                    raw=indir(y,k)
                    d=oku(raw,y,k)
                except Exception as exc:
                    raise RuntimeError(f"{k} {y}: {type(exc).__name__} {str(exc)[:140]}") from exc
                sakla(p,raw)
                time.sleep(.5)
            else:
                continue
            veri[k].update(d)
    return veri


def tarihler(p):
    with p.open(encoding="utf-8",newline="") as f:
        D=[date.fromisoformat(q["hedef"]) for q in csv.DictReader(f)]
    if len(D)!=461 or D!=sorted(set(D)) or any(d.weekday()!=2 or not 1999<=d.year<=2026 for d in D):
        raise ValueError("7D.6 hedef listesi")
    return D


def haftalar(veri,D):
    rows=[]
    for d in D:
        g=[d+i*G for i in range(7)]
        if g[-1]>SON or any(t not in veri[k] for t in g for k in ALAN):
            continue
        rows.append((d,*(round(float(np.mean([veri[k][t] for t in g])),4) for k in ALAN)))
    return rows


def cikti(p,rows):
    if rows:
        with p.open("x",encoding="utf-8",newline="") as f:
            w=csv.writer(f,lineterminator="\n")
            w.writerow(("hafta","balkan_t850_c","turkiye_z500_m"))
            w.writerows(rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--depo",type=Path,required=True)
    p.add_argument("--hedef",type=Path,required=True)
    p.add_argument("--ag",choices=("prova","tam"))
    p.add_argument("--cikti",type=Path)
    a=p.parse_args()
    D=tarihler(a.hedef)
    if a.ag=="tam" and not all((a.depo/f"r1_{k}_2025.nc").is_file() for k in ALAN):
        p.error("Önce 2025 provası")
    Y=[2025] if a.ag=="prova" else [2025]+[y for y in range(1999,2027) if y!=2025]
    v=gunler(a.depo,Y,bool(a.ag))
    rows=haftalar(v,D)
    print(f"Tam hafta {len(rows)}/{len(D)}. Tarih sınırı sonrası {sum(d+6*G>SON for d in D)}.")
    if a.cikti:
        cikti(a.cikti,rows)
