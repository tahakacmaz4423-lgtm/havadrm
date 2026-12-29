"""7E • Arşiv tahminlerinde geniş alan sınaması. Yayın veya ağ erişimi yok."""
import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
import json

import numpy as np
from araclar import endeks_bolge78 as ref

G=timedelta(days=1)
V=(0,7,14,21,28)
KIS=tuple(range(2006,2016))
ALAN=("tas","zg","psl","ua")
EK={"tas":(np.arange(49,40,-2),np.arange(15,36,5),None,180,340),
    "zg":(np.arange(80,34,-5),np.arange(0,51,5),500,4000,6300),
    "psl":(np.arange(70,29,-5),np.arange(0,51,5),None,85000,112000),
    "ua":(np.arange(65,24,-5),np.arange(0,51,5),200,-150,180)}
BASLIK="hafta kosu gun_farki yerel t2_iki z5_iki t2_alan z5_alan dp_hpa du_ms ters u_uye".split()
HEDEF=("t850","z500","ortak","kar_arsiv","kar_uygulama")
MODEL=("takvim","yerel","iki","alan","duzen")


def denetle(k,z):
    y,x,p,lo,hi=EK[k]
    if not np.array_equal(z["Y"],y) or not np.array_equal(z["X"],x):
        raise ValueError("Koordinat")
    if (p is None and "P" in z) or (p is not None and not np.array_equal(z["P"],[p])):
        raise ValueError("Basınç seviyesi")
    if not np.array_equal(z["M"],np.arange(11)) or not np.array_equal(z["L"],np.arange(35)+.5):
        raise ValueError("Üye veya vade")
    s=z["S"]
    if s.ndim!=1 or not len(s) or not np.isfinite(s).all() or (s!=np.floor(s)).any() or (np.diff(s)!=7).any():
        raise ValueError("Koşu sırası")
    a=z[k]
    boy=(len(s),11,35,len(y),len(x))
    if a.shape!=((1,)+boy if p else boy) or (k!="ua" and not ((a>=lo)&(a<=hi)).all()):
        raise ValueError("Boyut veya eksik hücre")
    return a.reshape(boy)


def ort(a,y):
    # Son iki eksen enlem ve boylam. Hücre alanıyla orantılı ağırlık.
    return np.average(a.mean(axis=-1),axis=-1,weights=np.cos(np.radians(y)))


def ters(z):
    # Üye, gün, enlem, boylam. Aynı iki komşu boylamda üç günlük ters gradyan.
    a=z[...,4,2:9]  # 60 K, 10–40 D
    b=(a>z[...,8,2:9])&((z[...,0,2:9]-a)<-200)
    yan=b[...,1:]&b[...,:-1]
    uc=yan[:,:-2]&yan[:,1:-1]&yan[:,2:]
    return int(uc.any(axis=(1,2)).sum())


def ruzgar(u):
    if u.shape!=(11,7,9,11):
        raise ValueError("Rüzgâr boyutu")
    iyi=((u>=-150)&(u<=180)).all(axis=(1,2,3))
    if iyi.sum()<10:
        raise ValueError("Rüzgârda on tam üye gerekli")
    return u[iyi]


def gostergeler(w):
    t,z,p,u=(np.asarray(w[k],float) for k in ALAN)
    for k,a in zip(ALAN,(t,z,p,u)):
        y,x,_,lo,hi=EK[k]
        if k=="ua":
            continue
        if a.shape!=(11,7,len(y),len(x)) or not ((a>=lo)&(a<=hi)).all():
            raise ValueError("Eksik hafta")
    # Yüzey basıncının kuzeybatı ve güneydoğu farkı. U200 kuzey eksi güney.
    dp=p[:,:,2:5,2:6].mean()-p[:,:,6:8,6:9].mean()
    u=ruzgar(u)
    du=u[:,:,2:5,2:9].mean()-u[:,:,6:8,2:9].mean()
    return (t[:,:,2,[1,3]].mean()-273.15,z[:,:,8,[4,6]].mean(),
            ort(t,EK["tas"][0]).mean()-273.15,ort(z[:,:,7:10,3:8],[45,40,35]).mean(),
            dp/100,du,ters(z),len(u))


def satirlar(p,hedef):
    a={}
    with p.open(encoding="utf8",newline="") as f:
        r=csv.reader(f)
        if next(r)!=BASLIK:
            raise ValueError("Başlık")
        for h,s,v,*q in r:
            d=date.fromisoformat(h)
            v=int(v)
            if d not in hedef or v not in V or d-v*G!=date.fromisoformat(s) or (d,v) in a:
                raise ValueError("Koşu, hedef veya vade")
            x=tuple(map(float,q))
            if len(x)!=9 or not np.isfinite(x).all() or x[0] not in range(12) or x[-2] not in range(12) or x[-1] not in (10,11):
                raise ValueError("Üye")
            if not all(-90<t<65 for t in x[1:5:2]) or not all(4000<z<6300 for z in x[2:5:2]) or abs(x[5])>150 or abs(x[6])>200:
                raise ValueError("Birim")
            a[d,v]=x
    if len(a)!=len(hedef)*len(V):
        raise ValueError("Eksik eşleşme")
    return a


def kar_oku(p):
    with p.open(encoding="utf8",newline="") as f:
        z={}
        for q in csv.DictReader(f):
            d=date.fromisoformat(q["hedef"])
            if d in z or q["arsiv"] not in ("0","1") or q["uygulama"] not in ("0","1"):
                raise ValueError("Kar etiketi")
            z[d]=int(q["arsiv"]),int(q["uygulama"])
    return z


def hesap(bolge,kar,x):
    D=sorted(bolge)
    Y=np.array([ref.kis(d) for d in D])
    if len(D)!=289 or (Y<2006).sum()!=122 or set(Y)!=set(range(1999,2016)) or set(D)!=set(kar):
        raise ValueError("Kapsam")
    t=np.array([(d-date(ref.kis(d)+1,1,15)).days/45 for d in D])
    sezon=np.c_[t,t*t]
    A=np.array([bolge[d] for d in D])
    R=[]
    for y in KIS:
        eg,te=Y<y,Y==y
        o,_=ref.etiket(sezon,A,eg)
        o=np.c_[o,np.array([kar[d] for d in D])]
        for v in V:
            F=np.array([x[d,v] for d in D])
            yer=np.c_[sezon,F[:,0]/11]
            for h,ad in enumerate(HEDEF):
                baz=yer if h>=3 else sezon
                modeller=(sezon,yer,np.c_[baz,F[:,1:3]],np.c_[baz,F[:,3:5]],np.c_[baz,F[:,3:8]])
                tah=np.array([ref.olasilik(a[eg],o[eg,h],a[te]) for a in modeller]).T
                for i,pred in zip(np.flatnonzero(te),tah):
                    R.append((y,D[i],v,ad,int(o[i,h]),*map(float,pred)))
    return R


def puan(R):
    tablo={}
    farklar=[]
    test=[]
    tarihler=None
    for h in HEDEF:
        tablo[h]={}
        for v in V:
            rows=sorted(q for q in R if q[2]==v and q[3]==h)
            d=[q[1] for q in rows]
            if tarihler is None:
                tarihler=d
            if tarihler!=d or len(set(d))!=167 or len(d)!=167:
                raise ValueError("Sınama haftaları farklı")
            y=np.array([q[0] for q in rows])
            o=np.array([q[4] for q in rows])
            P=np.array([q[5:] for q in rows])
            if not ((P>=0)&(P<=1)).all():
                raise ValueError("Tahmin sınırı")
            hata=(P-o[:,None])**2
            cift=[]
            for yil in KIS:
                a=P[(y==yil)&(o==1)]
                b=P[(y==yil)&(o==0)]
                cift.append((a[:,None,:]-b[None,:,:]).reshape(-1,len(MODEL)))
            c=np.concatenate(cift)
            n=np.array([sum(y==s) for s in KIS])
            if min(n)==0 or len(c)==0:
                raise ValueError("Kış veya çift eksik")
            k=f"{v+1}-{v+7}"
            tab=dict(olay=int(o.sum()),brier=dict(zip(MODEL,hata.mean(0).round(7).tolist())),
                     cift=len(c),siralama=dict(zip(MODEL,((c>0)+.5*(c==0)).mean(0).round(7).tolist())))
            tablo[h][k]=tab
            for isim,i,j in (("temel_duzen",1 if h.startswith("kar") else 0,4),("iki_alan",2,3),("alan_duzen",3,4)):
                f=hata[:,i]-hata[:,j]
                farklar.append([float(f[y==s].sum()) for s in KIS])
                test.append((tab,isim))
    f=np.array(farklar).T
    w=np.random.default_rng(710).multinomial(10,[.1]*10,size=10000)
    ortalama=f.sum(0)/n.sum()
    pay=float(np.quantile(abs((w@f)/(w@n)[:,None]-ortalama).max(1),.95))
    for i,(tab,isim) in enumerate(test):
        a=float(ortalama[i])
        tab[isim]=dict(kazanc=round(a,7),aralik=[round(a-pay,7),round(a+pay,7)],iyi_kis=int(sum(f[:,i]>0)))
    return dict(kis=10,hafta=167,karsilastirma=len(test),sonuc=tablo)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paket",type=Path,required=True)
    parser.add_argument("--iz",type=Path)
    a=parser.parse_args()
    p=a.paket
    b=ref.oku(p/"BOLGE.csv",ref.B)
    R=hesap(b,kar_oku(p/"KAR.csv"),satirlar(p/"ALAN.csv",b))
    son=puan(R)
    if a.iz:
        with a.iz.open("x",encoding="utf8",newline="") as f:
            w=csv.writer(f,lineterminator="\n")
            w.writerow(("kis","hafta","gun_farki","hedef","olay",*MODEL))
            w.writerows(R)
    print(json.dumps(son,indent=2,ensure_ascii=False,allow_nan=False))
