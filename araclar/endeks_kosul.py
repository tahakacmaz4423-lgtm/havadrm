"""7D.5 • Haftalık işaretlerle ileri yürüyen, ağsız araştırma. Karar motoruna bağlanmaz."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path

import numpy as np

from araclar import endeks_katki as a
from havadrm.sources import mjo

G=a.G
V=(7,14,21,28)
BASLIK=("kis","hedef","gun_farki","olay","merkez","uye","birlikte","pna","mjo","once_birlikte","once_pna","once_mjo")
DENEY=("temel","isaret","kosullu","eski")
# Eşikler önceki yerel endeks sınaması ve mjo_uyari._kol ile aynı.
def isaret(c,r,t):
    ao,nao,pna=(sum(s[t-i*G] for i in range(3))/3 for s in c)
    faz,genlik=r[t]
    if not all(np.isfinite([ao,nao,pna,genlik])) or faz not in range(1,9) or not 0<=genlik<=50:
        raise ValueError("Geçersiz endeks")
    m=0 if genlik<1 else (-1 if faz<=4 else 1)
    return int(max(ao,nao)<=-.5),int(pna>=.5),m


def tarihler(d,v):
    if v not in V:
        raise ValueError("Geçersiz vade")
    kosu=d-v*G
    return kosu-4*G,kosu-11*G


def haftalar(y):
    d=date(y,12,1)
    d+=((2-d.weekday())%7)*G
    while d<=date(y+1,3,31):
        yield d
        d+=7*G


def uret(kok):
    c,_=a.endeksler(kok)
    r=a.biricik((x["date"],(x["phase"],x["amp"])) for x in
                mjo.parse_rmm((kok/"rmm.txt").read_text(encoding="utf-8-sig")))
    sat=[]
    for y in range(1999,2026):
        z=a.kosular(kok,y) if y<=2015 else None
        kar,mer=(a.kar(kok,y,b) for b in (False,True))
        for d in haftalar(y):
            grup=[]
            try:
                olay,merkez=(int(max(s[d+i*G] for i in range(7))>=1) for s in (kar,mer))
                for v in V:
                    n=int(z[d-v*G][:,v:v+7].any(axis=1).sum()) if z is not None else None
                    t,u=tarihler(d,v)
                    grup.append((y,d,v,olay,merkez,n,*isaret(c,r,t),*isaret(c,r,u)))
            except KeyError:
                continue
            sat.extend(grup)
    return sat


def yaz(sat,p):
    with p.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(BASLIK)
        w.writerows(sat)


def oku(p):
    with p.open(encoding="utf-8",newline="") as f:
        it=csv.reader(f)
        if tuple(next(it,()))!=BASLIK:
            raise ValueError("Başlık")
        return [(int(y),date.fromisoformat(d),int(v),int(o),int(m),int(n) if n else None,
                 *map(int,k)) for y,d,v,o,m,n,*k in it]


def dogrula(sat):
    haftalik={}
    for y,d,v,o,m,n,b,p,l,B,P,L in sat:
        if (not 1999<=y<=2025 or d not in haftalar(y) or v not in V or
                any(q not in (0,1) for q in (o,m,b,p,B,P)) or m>o or
                l not in (-1,0,1) or L not in (-1,0,1)):
            raise ValueError("Bozuk hafta")
        if (y<=2015 and n not in range(12)) or (y>2015 and n is not None):
            raise ValueError("Üye sayısı veya arşiv dönemi")
        grup=haftalik.setdefault(d,{})
        if v in grup:
            raise ValueError("Tekrarlı vade")
        grup[v]=(o,m)
    if not haftalik or any(set(g)!=set(V) or len(set(g.values()))!=1 for g in haftalik.values()):
        raise ValueError("Haftalar eşleşmedi")
    if {q[0] for q in sat}!=set(range(1999,2026)):
        raise ValueError("Eksik kış")


def tek(sat,v,yeni,merkez=False):
    # Girdi satırları yalnız ilgili vade için kullanılır. Yeni yıllarda GEFS yok.
    h=sorted((q for q in sat if q[2]==v and (yeni or q[0]<=2015)),key=lambda x:x[1])
    Y=np.array([q[0] for q in h])
    O=np.array([q[4 if merkez else 3] for q in h])
    z=np.array([(d-date(y+1,1,15)).days/45 for y,d,*_ in h])
    taban=np.column_stack([z,z*z])
    if not yeni:
        taban=np.column_stack([taban,[q[5]/11 for q in h]])
    def ek(j):
        b,p,m=np.array([q[j:j+3] for q in h]).T
        return np.column_stack([taban,b,p,m]),np.column_stack([taban,b,p,m,b*m])
    yal,etki=ek(6)
    _,eski=ek(9)
    ilk=2016 if yeni else 2006
    satir=[]
    for y in range(ilk,ilk+10):
        eg,te=Y<y,Y==y
        sonuc=[a.olasilik(A[eg],O[eg],A[te]) for A in (taban,yal,etki,eski)]
        for i,idx in enumerate(np.flatnonzero(te)):
            q=h[idx]
            satir.append((y,str(q[1]),int(O[idx]),q[6],q[8],*[float(p[i]) for p in sonuc]))
    return satir


def olc(rows):
    t=np.array([[r[0],r[2],*r[5:]] for r in rows],float)
    hata=(t[:,2:]-t[:,1,None])**2
    y=t[:,0]
    kisim=sorted(set(y))
    n=np.array([(y==k).sum() for k in kisim])
    kh=np.array([hata[y==k].sum(0) for k in kisim])
    return n,kh


def toplu(R):
    # Aynı 10 kış blok olarak, bütün vadelerde aynı sırayla yeniden örneklenir.
    if any([q[:3] for q in R[v]]!=[q[:3] for q in R[7]] for v in V):
        raise ValueError("Aynı hedef haftaları ve sonuçları gerekli")
    liste=[olc(R[v]) for v in V]
    n=liste[0][0]
    if len(n)!=10 or any(not np.array_equal(n,u[0]) for u in liste):
        raise ValueError("Kışlar eşlenmedi")
    toplam=np.stack([q[1] for q in liste],axis=1)
    fark=toplam[:,:,0]-toplam[:,:,2]
    ort=fark.sum(0)/n.sum()
    j=np.random.default_rng(705).integers(0,len(n),(10000,len(n)))
    dagilim=fark[j].sum(1)/n[j].sum(1)[:,None]
    pay=float(np.quantile(np.max(np.abs(dagilim-ort),axis=1),.95))
    cevap={}
    for i,v in enumerate(V):
        h=R[v]
        skor=toplam[:,i].sum(0)/n.sum()
        grup={}
        for b in (0,1):
            for m in (-1,0,1):
                alt=[q for q in h if q[3:5]==(b,m)]
                grup[f"{b},{m}"]=[len(alt),sum(q[2] for q in alt)]
        cevap[str(v)]=dict(n=len(h),olay=sum(q[2] for q in h),
            orta_gune_gecikme=v+7,skor=dict(zip(DENEY,skor.round(7).tolist())),
            kazanc=round(float(ort[i]),7),aralik=[round(float(ort[i])+s*pay,7) for s in (-1,1)],
            etkilesim_kazanci=round(float(skor[1]-skor[2]),7),
            onceki_kazanc=round(float(skor[0]-skor[3]),7),
            iyi_kis=int((fark[:,i]>0).sum()),grup=grup)
    return cevap


def sinav(sat):
    dogrula(sat)
    sonuc={}
    for y,ad in [(False,"gefs"),(True,"takvim")]:
        for m in (False,True):
            R={v:tek(sat,v,y,m) for v in V}
            sonuc[ad+("_merkez" if m else "")]=toplu(R)
    return sonuc


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--ham",type=Path)
    g.add_argument("--haftalar",type=Path)
    p.add_argument("--yaz",type=Path)
    args=p.parse_args()
    sat=uret(args.ham) if args.ham else oku(args.haftalar)
    sonuc=sinav(sat)
    if args.yaz:
        yaz(sat,args.yaz)
    print(json.dumps(sonuc,ensure_ascii=False,allow_nan=False,indent=2))
