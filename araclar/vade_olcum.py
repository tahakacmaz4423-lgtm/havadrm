"""Tahminin değeri kaçıncı güne kadar sürüyor? Ağırlıkların (report.ensemble_weight, systems.WEEK_CORR/WEEK_SLOPE) ölçümü.

  python araclar/desen_egitim.py   # önce: .cache/ncep_{z,t}_YYYY.npy dosyalarını indirir
  python araclar/vade_olcum.py     # GEFSv12'nin 2000–2019 kışlarındaki 257 eski tahmini (5 üye, NOAA açık verisi, ≈ 5 dk) + sınama
Uygulamanın desen formülü eski tahminlere uygulanır, ERA5 kar günleriyle karşılaştırılır; her kış dışarıda bırakılır.
Sınır: 5 üye ve yalnız GEFS. ECMWF'nin becerisi ölçülmedi. Bulunan kayma systems.DRIFT ile uygulamada çıkarılır.
"""
import json,sys,time
from concurrent.futures import ProcessPoolExecutor,ThreadPoolExecutor
from datetime import date,timedelta
from functools import lru_cache
from pathlib import Path

import eccodes as ec
import httpx
import numpy as np

DATA=Path(__file__).resolve().parents[1]/"havadrm"/"data"; CACHE=Path(".cache")/"gefs_yeniden.npz"
B="https://noaa-gefs-retrospective.s3.amazonaws.com/GEFSv12/reforecast"
MEM=["c00","p01","p02","p03","p04"]; DAY=[2,4,6,9,11,13,16,18,20,23,25,27,30,32,34]
LAT=np.arange(80,19,-5); LON=np.arange(0,360,10)
C=None
def get(u,r=None):
    global C
    C=C or httpx.Client(timeout=60,limits=httpx.Limits(max_connections=40))
    for k in range(5):
        try:
            x=C.get(u,headers={"Range":f"bytes={r[0]}-{r[1]-1}"} if r else None)
            if x.status_code in(403,404):return None
            if x.status_code in(200,206):return x.content
        except httpx.HTTPError: pass
        time.sleep(.5*2**k)
@lru_cache(8)
def ix(ni,la0,lo0,d): return (np.rint((la0-LAT)/d).astype(int)[:,None]*ni+(np.rint(((LON-lo0)%360)/d).astype(int)%ni)[None])
def job(a):
    d,m,f=a; s=f"{d:%Y%m%d}00"; out={}
    for D,days,name in(("1-10",[x for x in DAY if x<=10],"hgt_pres_abv700mb" if f=="z" else "tmp_pres"),("10-35",[x for x in DAY if x>10],"hgt_pres" if f=="z" else "tmp_pres")):
        u=f"{B}/{d.year}/{s}/{m}/Days:{D}/{name}_{s}_{m}.grib2"; i=get(u+".idx")
        if i is None: continue
        L=[q.split(":") for q in i.decode().splitlines()]; lev="500 mb" if f=="z" else "850 mb"
        for k,q in enumerate(L[:-1]):
            if q[4]==lev and q[5].endswith("hour fcst"):
                h=int(q[5].split()[0])
                if h%24==0 and h//24 in days: out[h//24]=(u,int(q[1]),int(L[k+1][1]))
    r=np.full((len(DAY),13,36),np.nan,"f4")
    for h,(u,a0,b0) in out.items():
        c=get(u,(a0,b0))
        if c is None: continue
        g=ec.codes_new_from_message(c); q=lambda k:ec.codes_get(g,k)
        v=ec.codes_get_values(g)[ix(q("Ni"),q("latitudeOfFirstGridPointInDegrees"),q("longitudeOfFirstGridPointInDegrees"),q("iDirectionIncrementInDegrees"))]; ec.codes_release(g)
        r[DAY.index(h)]=v
    return a,r
def batch(js):
    with ThreadPoolExecutor(20) as ex: return list(ex.map(job,js))
def indir(MEM=MEM,CACHE=CACHE):
    S=[d for d in (date(2000,1,1)+timedelta(i) for i in range(7300)) if d.weekday()==2 and d.month in(12,1,2)]
    J=[(d,m,f) for d in S for m in MEM for f in "zt"]; n=max(1,len(J)//60); R={}
    with ProcessPoolExecutor(4) as ex:
        for part in ex.map(batch,[J[i::n] for i in range(n)]): R.update(part); print(len(R),"/",len(J),flush=True)
    A=np.stack([[[R[(d,m,f)] for m in MEM] for f in "zt"] for d in S])
    np.savez_compressed(CACHE,a=A,s=np.array([d.isoformat() for d in S]))


def sina():
    Z=np.load(CACHE); A=Z["a"].astype(float); S=[date.fromisoformat(s) for s in Z["s"]]
    if A[:,1].mean()>100: A[:,1]-=273.15
    c=json.load(open(DATA/"desen.json")); D=c["daily"]
    AY={int(k):v for k,v in json.load(open(".cache/desen_ayri.json")).items()}      # her kışın deseni (normal, ölçek, katsayı, kar sıklığı) o kış görülmeden
    DS=[AY[s.year+(s.month>8)] for s in S]
    Oz,Ot=[{y:np.load(f".cache/ncep_{k}_{y}.npy") for y in range(1999,2021)} for k in "zt"]
    off_t=273.15 if np.mean(Ot[2005])>100 else 0
    ix=lambda a,o:(int((80-a)/5),int((o%360)/10))
    dy=lambda d:min(d.timetuple().tm_yday,365)-1
    V=[[s+timedelta(d) for d in DAY] for s in S]
    sm=lambda O,d,o=0:np.mean([O[(d+timedelta(k)).year][(d+timedelta(k)).timetuple().tm_yday-1] for k in(-1,0,1)],axis=0)-o
    OB=np.array([[[sm(O,d,o) for d in r] for O,o in((Oz,0),(Ot,off_t))] for r in V],float)[:,:,None]
    K=[k for k in D["index"] if D["index"][k]["field"] in "zt"]
    def ind(X,k):
        s=D["index"][k]; f=0 if s["field"]=="z" else 1
        r=sum(w*np.mean([X[:,f][...,ix(a,o)[0],ix(a,o)[1]] for a,o in p],axis=0) for w,p in s["terms"])
        return (r-np.array([[q["index"][k]["clim"][dy(d)] for d in v] for q,v in zip(DS,V)])[:,None])/np.array([q["index"][k]["sd"] for q in DS])[:,None,None]
    F={k:ind(A,k) for k in K}; O={k:ind(OB,k) for k in K}
    base=np.array([[q["base"][dy(d)] for d in v] for q,v in zip(DS,V)]); lo=np.log(base/(1-base))
    snow=set(json.load(open(DATA/"era5_istanbul_snow.json"))["snow_days"])
    Y=np.array([[float(d.isoformat() in snow) for d in v] for v in V])
    sg=lambda x:1/(1+np.exp(-x)); win=np.array([s.year+(s.month>8) for s in S]); W=np.unique(win)
    print("kayma (tahmin−gözlem, sd):"); drift={}
    for k in K:
        b=np.nanmean(F[k].mean(1)-O[k][:,0],axis=0); print(f"  {k:7s}",np.round(b,2))
    CO={k:np.array([q["index"][k]["coef"] for q in DS])[:,None,None] for k in K}; IC=np.array([q["intercept"] for q in DS])[:,None,None]
    def P(bc):
        x=IC
        for k in K:
            f=F[k].copy()
            if bc:
                for w in W: f[win==w]-=np.nanmean(F[k][win!=w].mean(1)-O[k][win!=w][:,0],axis=0)
            x=x+CO[k]*f
        return np.nanmean(sg(x+lo[:,None]),axis=1)
    G=[("2-6",[0,1,2]),("9-13",[3,4,5]),("9",[3]),("11",[4]),("13",[5]),("16-20",[6,7,8]),("23-27",[9,10,11]),("30-34",[12,13,14])]
    rng=np.random.default_rng(0)
    po=sg(IC[:,0]+sum(CO[k][:,0]*O[k][:,0] for k in K)+lo)
    print("gözlenen desenle beceri",round(1-((po-Y)**2).sum()/((base-Y)**2).sum(),3))
    for bc in(0,1):
        p=P(bc); print("\nkayma düzeltmesi" if bc else "\nham")
        for n,g in G:
            a,b,y=p[:,g],base[:,g],Y[:,g]
            wt=lambda m:((a[m]-b[m])*(y[m]-b[m])).sum()/((a[m]-b[m])**2).sum()
            q=np.empty_like(a)
            for w in W: q[win==w]=b[win==w]+np.clip(wt(win!=w),0,1)*(a-b)[win==w]
            s=lambda f,m=slice(None):1-((f[m]-y[m])**2).sum()/((b[m]-y[m])**2).sum()
            B=[wt(np.concatenate([np.where(win==w)[0] for w in rng.choice(W,len(W))])) for _ in range(500)]
            print(f"  gün {n:6s} ort.p {a.mean():.3f} normal {b.mean():.3f} gerçek {y.mean():.3f} | en iyi ağırlık {wt(slice(None)):+.2f} [{np.percentile(B,5):+.2f},{np.percentile(B,95):+.2f}] | beceri ham {s(a):+.3f} ağırlıklı {s(q):+.3f} | 0.35 ile {s(b+.35*(a-b)):+.3f}")
    # haftalık ilişki, 5 üye ve sonsuz üye tahmini, uygulamanın haftalık göstergelerine yakın olanlar
    print("\nhaftalık r (5 üye | 31 | 100 üye)")
    wk=lambda x:x.reshape(*x.shape[:-1],5,3).mean(-1)
    R=[]
    for k in K:
        f=wk(F[k]); o=wk(O[k][:,0]); f=f-np.nanmean(f,axis=(0,1)); o=o-o.mean(0); m=f.mean(1); L=[]
        for h in range(5):
            r=np.corrcoef(m[:,h],o[:,h])[0,1]; wi=f[:,:,h].var(1,ddof=1).mean(); t=m[:,h].var(); si=max(t-wi/5,1e-9)
            L.append([r]+[r*np.sqrt(t/(si+wi/n)) if si>1e-3*wi else r for n in(31,100)])
        R.append(L); print(f"  {k:7s}",[ "/".join(f"{x:.2f}" for x in l) for l in L])
    print("  ortalama",np.round(np.mean(R,axis=0),2).tolist())
    print("\n=== üye gürültüsü düzeltilmiş ağırlık (5 | 31 | 81 üye)")
    x=IC
    for k in K:
        f=F[k].copy()
        for w in W: f[win==w]-=np.nanmean(F[k][win!=w].mean(1)-O[k][win!=w][:,0],axis=0)
        x=x+CO[k]*f
    for ad,pm in(("ham",sg(sum(CO[k]*F[k] for k in K)+IC+lo[:,None])),("düz.",sg(x+lo[:,None]))):
        for n,g in G:
            a=pm.mean(1)[:,g]-base[:,g]; y=Y[:,g]-base[:,g]; wi=pm[:,:,g].var(1,ddof=1).mean(); v=(a**2).mean(); cv=(a*y).mean()
            print(f"  {ad} {n:6s}",[round(cv/(v-wi/5+wi/N),2) for N in(5,31,81)])
    print("haftalık eğim (gözlem ~ topluluk ort.; 5 | 100 üye)")
    for k in K:
        f=wk(F[k]); o=wk(O[k][:,0]); f=f-np.nanmean(f,axis=(0,1)); o=o-o.mean(0); m=f.mean(1); L=[]
        for h in range(5):
            t=(m[:,h]**2).mean(); wi=f[:,:,h].var(1,ddof=1).mean(); cv=(m[:,h]*o[:,h]).mean(); si=max(t-wi/5,.02*wi); L.append(f"{cv/t:.2f}/{cv/(si+wi/100):.2f}")
        print(f"  {k:7s}",L)


if __name__=="__main__":
    if "uye11" in sys.argv:                                   # çarşamba koşularının kalan 6 üyesi (takip_sinav.py için, ≈ 6 dk)
        indir([f"p{i:02d}" for i in range(5,11)],Path(".cache")/"gefs_yeniden_ek.npz"); sys.exit()
    if not CACHE.exists(): indir()
    sina()
