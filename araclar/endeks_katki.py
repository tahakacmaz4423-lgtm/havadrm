"""7D.4 • Yerel arşivde ileri yürüyen karşılaştırma. Canlı tahmin veya oy üretmez."""
from datetime import date, timedelta
from pathlib import Path
import argparse
import json
import numpy as np

from havadrm.sources import mjo, teleconnections as cpc

G = timedelta(days=1)
V = (0,7,14,21,28)
AD = ("takvim","gefs","tum","ao","nao","pna","mjo")
# Sütunlar: mevsim eğrisi, GEFS destek payı, AO, NAO, PNA, RMM1 ve RMM2.
KOLON = ((0,1),(0,1,2),tuple(range(8)),(0,1,2,3),(0,1,2,4),(0,1,2,5),(0,1,2,6,7))
YILLAR = tuple(range(1999,2016))
NOKTA = {(41.,29.), (41.25,28.5), (41.,29.25), (41.,29.5)}


def biricik(ciftler):
    d={}
    for t,v in ciftler:
        if t in d and d[t]!=v:
            raise ValueError(f"Çelişkili kayıt {t}")
        d[t]=v
    return d


def endeksler(kok):
    seri=[]
    for k in cpc.INDICES:
        s=(kok/f"{k}.csv").read_text(encoding="utf-8-sig")
        if s.splitlines()[0].strip().lower().split(",")[-1]!=k+"_index_cdas":
            raise ValueError("Gözlem başlığı uyuşmuyor")
        seri.append(biricik(cpc.parse_ymd_series(s)))
    r=mjo.parse_rmm((kok/"rmm.txt").read_text(encoding="utf-8-sig"))
    return seri,biricik((v["date"],(v["rmm1"],v["rmm2"])) for v in r)


def gecmis(seri, rmm, kosu, gecikme):
    if gecikme not in (4,7):
        raise ValueError("Gecikme 4 veya 7 gün")
    t=kosu-gecikme*G
    return [sum(s[t-i*G] for i in range(3))/3 for s in seri]+list(rmm[t])


def kar(kok,y,merkez):
    ham=json.loads((kok/f"era{y}.json").read_text())
    nokta={(q["latitude"],q["longitude"]):q for q in ham}
    if len(ham)!=4 or set(nokta)!=NOKTA:
        raise ValueError("ERA5 noktaları değişti")
    a=[]
    for pos,q in nokta.items():
        if merkez and pos!=(41.,29.):
            continue
        if q["daily_units"]["snowfall_sum"]!="cm" or q["timezone"]!="Europe/Istanbul":
            raise ValueError("Kar birimi veya saat dilimi")
        s=q["daily"]
        if len(s["time"])!=len(set(s["time"])):
            raise ValueError("Tekrarlı gün")
        a.append({date.fromisoformat(t):v for t,v in zip(s["time"],s["snowfall_sum"],strict=True)
                  if type(v) in (int,float) and np.isfinite(v) and v>=0})
    return {t:max(m[t] for m in a) for t in set.intersection(*(set(m) for m in a))}


def kosular(kok,y):
    with np.load(kok/f"hindcast_{y}_tas.npz") as t, np.load(kok/f"hindcast_{y}_pr.npz") as p:
        if not all(np.array_equal(t[k],p[k]) for k in ("S","M","L","Y","X","boyut")):
            raise ValueError("Üye, zaman veya konum uyuşmuyor")
        if (list(t["boyut"])!=list("SMLYX") or list(t["X"])!=[29] or list(t["Y"])!=[41]
            or not np.array_equal(t["L"],np.arange(35)+.5) or not np.array_equal(t["M"],np.arange(11))
            or t["tas"].shape!=p["pr"].shape or p["pr"].shape!=(len(t["S"]),11,35,1,1)):
            raise ValueError("SubX eksenleri")
        T=t["tas"][:,:,:,0,0].astype(float)-273.15
        P=p["pr"][:,:,:,0,0].astype(float)*86400
        if not ((T>=-80)&(T<=60)&(P>=0)&(P<1000)).all():
            raise ValueError("Geçersiz model değeri")
        a={}
        for j,s in enumerate(t["S"]):
            d=date(1960,1,1)+int(s)*G
            if s!=int(s) or d in a or not date(y,11,1)<=d<=date(y+1,4,1):
                raise ValueError("Koşu tarihi")
            a[d]=(T[j]<=2)&(P[j]>=1)
        return a


def tablo(kok, gecikme=4, merkez=False):
    seri,rmm=endeksler(kok)
    tablo_=[]
    n=0
    for y in YILLAR:
        obs=kar(kok,y,merkez)
        model=kosular(kok,y)
        for d in sorted(model):
            if not date(y,12,1)<=d<=date(y+1,3,31):
                continue
            n+=1
            try:
                hedef=int(max(obs[d+i*G] for i in range(7))>=1)
                z=(d-date(y+1,1,15)).days/45
                grup=[]
                for v in V:
                    run=d-v*G
                    pay=model[run][:,v:v+7].any(axis=1).mean()
                    grup.append((y,v,d,hedef,[z,z*z,pay]+gecmis(seri,rmm,run,gecikme)))
            except KeyError:
                continue
            tablo_.extend(grup)
    return tablo_,n-len(tablo_)//len(V)


def olasilik(A,y,B):
    # Ortalama ve ölçek yalnız eğitim kümesinden, sabit L2 cezası, sabit terim cezasız.
    if not np.isfinite(A).all() or not np.isfinite(B).all() or set(y)!={0,1}:
        raise ValueError("Eğitim verisi yetersiz")
    m=A.mean(0)
    s=A.std(0)
    def hazirla(X):
        return np.column_stack((np.ones(len(X)),(X-m)/np.where(s>1e-9,s,1)))
    def sig(x):
        return 1/(1+np.exp(-np.clip(x,-40,40)))
    X=hazirla(A)
    w=np.zeros(X.shape[1])
    R=np.diag([0.]+[5.]*(len(w)-1))
    for _ in range(60):
        p=sig(X@w)
        H=(X.T*(p*(1-p)))@X+R
        dw=np.linalg.solve(H,X.T@(p-y)+R@w)
        w-=dw
        if np.max(abs(dw))<1e-9:
            return sig(hazirla(B)@w)
    raise ValueError("Uyum yakınsamadı")


def bloklar(rows):
    sonuc={}
    for v in V:
        a=[r for r in rows if r[1]==v]
        yil=np.array([r[0] for r in a])
        X=np.array([r[4] for r in a],float)
        y=np.array([r[3] for r in a])
        if set(yil)!=set(YILLAR) or len({r[2] for r in a})!=len(a):
            raise ValueError("Eksik kış veya tekrarlı hedef")
        kayit=[]
        for k in YILLAR[7:]:
            eg=yil<k
            sin=yil==k
            hata=[]
            for c in KOLON:
                p=olasilik(X[eg][:,c],y[eg],X[sin][:,c])
                hata.append(float(np.square(p-y[sin]).sum()))
            kayit.append([k,int(sin.sum()),int(y[sin].sum()),*hata])
        sonuc[str(v)]=kayit
    return sonuc


def ozet(blok):
    son={}
    for v in V:
        a=np.asarray(blok[str(v)],float)
        if a.shape!=(10,10) or list(a[:,0])!=list(YILLAR[7:]) or not np.isfinite(a).all():
            raise ValueError("Kış tablosu bozuk")
        n=a[:,1]
        if (n<1).any() or (a[:,2:]<0).any() or (a[:,2:]>n[:,None]).any():
            raise ValueError("Sayım veya hata toplamı bozuk")
        bs=a[:,3:].sum(0)/n.sum()
        fark=a[:,4]-a[:,5]  # GEFS hata toplamı eksi dört endeksli model
        i=np.random.default_rng(704).integers(0,len(a),(10000,len(a)))
        q=np.quantile(fark[i].sum(1)/n[i].sum(1),[.025,.975])
        son[str(v)]=dict(n=int(n.sum()),olay=int(a[:,2].sum()),brier=dict(zip(AD,bs.round(6).tolist())),
                         kazanc=round(float(bs[1]-bs[2]),6),aralik=q.round(6).tolist(),
                         iyi_kis=int((fark>0).sum()))
    if any([r[:3] for r in blok[str(v)]]!=[r[:3] for r in blok["0"]] for v in V):
        raise ValueError("Vade grupları aynı kış ve olay sayısını kullanmalı")
    return son


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--ham",type=Path)
    g.add_argument("--ozet",type=Path)
    args=p.parse_args()
    if args.ham:
        sonuc={}
        ortak=None
        for ad,gec,mer in (("ana",4,False),("gecikme7",7,False),("merkez",4,True)):
            tablo_,dis=tablo(args.ham,gec,mer)
            if ortak is None:
                ortak={r[2] for r in tablo_}
            if not ortak.issubset({r[2] for r in tablo_}):
                raise ValueError("Duyarlılık sınamasında eksik hedefler")
            dis+=len(tablo_)//len(V)-len(ortak)
            sonuc[ad]={"dislanan_hafta":dis,"blok":bloklar([r for r in tablo_ if r[2] in ortak])}
    else:
        sonuc={k:ozet(v["blok"]) for k,v in json.loads(args.ozet.read_text()).items()}
    print(json.dumps(sonuc,ensure_ascii=False,indent=2,allow_nan=False))
