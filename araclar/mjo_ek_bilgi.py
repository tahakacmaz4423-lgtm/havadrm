"""MJO, GEFS uzak tahmininin üstüne bilgi katıyor mu? 2000–2020 kışlarının 257 eski tahmini (python -m araclar.mjo_ek_bilgi, ~10 sn).

Gözlenen düzen = a + b·(GEFS tahmini) + c·(çıkış günündeki MJO kolu: faz 1–4 −1, 5–8 +1, zayıf 0); c'nin %90 aralığı kışların yeniden örneklenmesiyle.
"""
import numpy as np, json, sys
from datetime import date, timedelta
sys.path.insert(0, 'araclar')
from araclar.mjo_olcum import seri
from havadrm.sources import mjo
import hareket_olcum as ho
A,S,O=ho.yukle(); G,Z=seri(); ix={d:i for i,d in enumerate(G)}; R={r["date"]:r for r in mjo.load()}
T=json.load(open('havadrm/data/hareket.json'))['isaret']
win=np.array([s.year+(s.month>8) for s in S]); W=np.unique(win)
g=lambda X,terms: sum(w*np.mean([X[...,ho.ij(a,o)[0],ho.ij(a,o)[1]] for a,o in p],axis=0) for w,p in terms)
kol=np.array([0 if (r:=R.get(s)) is None or r["amp"]<1 else (-1 if r["phase"]<=4 else 1) for s in S],float)
print("n",len(S),"faz1-4",(kol<0).sum(),"faz5-8",(kol>0).sum())
rng=np.random.default_rng(0)
for h,ii in ho.HAFTA.items():
    m=ho.ORTA[h]; s="%-6s"%h
    for k in ("oluk","PUAN"):
        ks=[k] if k=="oluk" else list(T)
        f=[];o=[]
        for q in ks:
            x=np.nanmean(g(A[:,0 if T[q]['alan']=='z' else 1],T[q]['terim'])[:,:,ii],axis=(1,2)); mon=np.array([d.month for d in S]); x=x-np.array([x[mon==a].mean() for a in mon]); f.append(x/x.std()); o.append([Z[q][ix[d+timedelta(m)]] for d in S])
        f=np.array(f); o=np.array(o); 
        sc=lambda v: ((v>=.84)+(v>=1.28).astype(int)).sum(0).astype(float) if k=="PUAN" else v[0]
        x,y=sc(f),sc(o)
        def b(i):
            M=np.c_[np.ones(len(i)),x[i],kol[i]]; return np.linalg.lstsq(M,y[i],rcond=None)[0]
        t=b(np.arange(len(S))); B=np.array([b(np.concatenate([np.where(win==w)[0] for w in rng.choice(W,len(W))])) for _ in range(1000)])
        s+=f"  {k}: tahmin {t[1]:+.2f}, MJO kolu {t[2]:+.2f} [{np.quantile(B[:,2],.05):+.2f} … {np.quantile(B[:,2],.95):+.2f}]  gözlem ort faz1-4 {y[kol<0].mean():+.2f}, zayıf {y[kol==0].mean():+.2f}, 5-8 {y[kol>0].mean():+.2f}"
    print(s)
