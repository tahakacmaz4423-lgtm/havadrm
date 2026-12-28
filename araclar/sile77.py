"""7D.7 • Şile hücresini aynı saatlerle değiştir. Ana kar listesine yazmaz."""
import argparse
from datetime import date,datetime,timedelta,timezone
import csv
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np

from araclar.bolge77 import tarihler

# 41,29 • 41.25,28.5 • 41,29.25 • 41,29.5 • 41.25,29.5
H=((0,2),(1,0),(0,3),(0,4),(1,4))
UTC=timezone.utc
IST=ZoneInfo("Europe/Istanbul")
G=timedelta(days=1)
SAAT=timedelta(hours=1)


def incele(p,hedef):
    sepet={}
    with p.open(encoding="utf-8",newline="") as f:
        for q in csv.DictReader(f):
            d=date.fromisoformat(q["hedef"])
            a,b=map(int,(q["arsiv"],q["uygulama"]))
            m,c,s,i=(float(q[j]) for j in ("merkez","catalca","sile_41","anadolu"))
            if d in sepet or b not in (0,1) or not all(0<=x<500 for x in (m,c,s,i)) or a!=int(max(m,c,s,i)>=1):
                raise ValueError("Hafta veya eşik")
            sepet[d]=(a,b,s>=1 and max(m,c,i)<1)
    if list(sepet)!=tarihler(hedef):
        raise ValueError("Haftalar farklı")
    with hedef.open(encoding="utf-8",newline="") as f:
        if any(sepet[date.fromisoformat(q["hedef"])][0]!=int(q["arsiv_kar"]) for q in csv.DictReader(f)):
            raise ValueError("Arşiv karı farklı")
    return sepet


def sec(z):
    return {d:r for d,r in z.items() if r[0]!=r[1] or r[2]}


def saatler(d):
    # Saat sonundaki toplam önceki saatindir. Yıl değişimi ve yaz saati dahil.
    t=datetime(d.year,d.month,d.day,tzinfo=IST)
    bas=t.astimezone(UTC)+SAAT
    son=(t+7*G).astimezone(UTC)+SAAT
    while bas<son:
        yield bas
        bas+=SAAT


def oku(d,ac):
    istek={}
    for t in saatler(d):
        i=int((t-datetime(t.year,1,1,tzinfo=UTC))/SAAT)
        istek.setdefault(t.year,[]).append(i)
    A=[]
    for y,I in istek.items():
        r=ac(y)
        # Güneyden kuzeye 0.25 derece. 524 = (41+90)*4, 834 = (28.5+180)*4
        if tuple(r.shape[:2])!=(721,1440) or len(r.shape)!=3 or r.shape[2]<=max(I):
            raise ValueError("ERA5 ekseni")
        x=np.asarray(r[524:526,834:839,I[0]:I[-1]+1])
        if x.shape!=(2,5,len(I)):
            raise ValueError("ERA5 saat boyutu")
        A.append(np.stack([x[i,j,:] for i,j in H],axis=1))
    return np.concatenate(A)


def dene(d,A):
    t=list(saatler(d))
    if A.shape!=(len(t),5) or not ((A>=0)&(A<=500)).all():
        raise ValueError("Eksik veya geçersiz saat")
    per={}
    for saat,a in zip(t,A.astype(float)):
        gun=(saat-SAAT).astimezone(IST).date()
        per[gun]=per.get(gun,0)+a
    cm=np.stack(list(per.values()))*.7
    x=max(cm[:,:3].max(),cm[:,3].max())
    y=max(cm[:,:3].max(),cm[:,4].max())
    return (round(float(x),5),round(float(y),5),int(x>=1),int(y>=1),
            int(round(float(x),1)>=1),int(round(float(y),1)>=1))


def canli(z,p):
    from havadrm.sources import om
    if tuple(om.GRID["copernicus_era5"][:4])!=(-90.,-180.,.25,.25):
        raise ValueError("Izgara değişmiş")
    dosya={}
    def ac(y):
        if y not in dosya:
            dosya[y]=om._open(f"data/copernicus_era5/snowfall_water_equivalent/year_{y}.om")
        return dosya[y]
    sat=[]
    for d,(a,b,_) in sec(z).items():
        sat.append((d,a,b,*dene(d,oku(d,ac))))
    with p.open("x",newline="",encoding="utf-8") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(("hafta","arsiv","uygulama","cm41","cm4125","ham41","ham4125","yuvarlak41","yuvarlak4125"))
        w.writerows(sat)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kar",type=Path,required=True)
    p.add_argument("--hedef",type=Path,required=True)
    p.add_argument("--ag-cikti",type=Path)
    a=p.parse_args()
    z=incele(a.kar,a.hedef)
    print("Toplam",len(z),"fark",sum(u!=v for u,v,s in z.values()),
          "yalnız Şile",sum(s for u,v,s in z.values()),"yalnız Şile ve fark",sum(s and u!=v for u,v,s in z.values()))
    if a.ag_cikti:
        if len(sec(z))!=15 or a.ag_cikti.exists():
            p.error("Beklenen 15 hafta ve yeni dosya gerekli")
        canli(z,a.ag_cikti)
