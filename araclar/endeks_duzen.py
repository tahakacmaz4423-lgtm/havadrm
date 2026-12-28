"""7D.6 • Önce hedefleri ayır. Çevrimdışı çalışma, tarihsel endeks değerleri."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path

import numpy as np
from araclar import endeks_kosul as k
from araclar import endeks_katki as a

G=a.G
ALAN=("hedef","ortak_dusuk","yedi_gun","arsiv_kar")
KAR=Path(__file__).resolve().parents[1]/"havadrm/data/era5_istanbul_snow.json"


def hazir(p):
    meta=json.loads(p.read_text(encoding="utf-8"))
    ilk,son=map(date.fromisoformat,(meta["start"],meta["end"]))
    gun={date.fromisoformat(t) for t in meta["snow_days"]}
    if not gun or len(gun)!=len(meta["snow_days"]) or not ilk<=min(gun)<=max(gun)<=son:
        raise ValueError("Kar listesi")
    return {ilk+i*G:int(ilk+i*G in gun) for i in range((son-ilk).days+1)}


def ortak(ao,nao,d):
    # İki yedi günlük ortalama. Günlerden biri bile eksikse hedef belirlenmez.
    gun=[d+j*G for j in range(7)]
    dolu=[t for t in gun if all(t in s and np.isfinite(s[t]) for s in (ao,nao))]
    if len(dolu)!=7:
        return None,len(dolu)
    return int(all(sum(s[t] for t in gun)/7<=-.5 for s in (ao,nao))),7


def uret(sat,kok):
    seri,_=a.endeksler(kok)
    sonuc={}
    for y in sorted({r[0] for r in sat}):
        kar=a.kar(kok,y,False)
        for _,d,v,o,*_ in sat:
            if v!=7 or d not in k.haftalar(y):
                continue
            x=int(max(kar[d+i*G] for i in range(7))>=1)
            if x!=o:
                raise ValueError(f"7D.5 karı farklı {d}")
            sonuc[d]=(*ortak(*seri[:2],d),x)
    return sonuc


def yaz(path,veri):
    with path.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(ALAN)
        for d,q in sorted(veri.items()):
            w.writerow([d,*q])


def oku(path):
    z={}
    with path.open(encoding="utf-8",newline="") as f:
        it=csv.reader(f)
        if tuple(next(it,()))!=ALAN:
            raise ValueError("Başlık")
        for t,b,n,x in it:
            d=date.fromisoformat(t)
            if d in z:
                raise ValueError("Tekrarlı hedef")
            z[d]=(int(b) if b else None,int(n),int(x))
    return z


def dogrula(sat,z):
    k.dogrula(sat)
    if set(z)!={r[1] for r in sat}:
        raise ValueError("Haftalar farklı")
    for _,d,_,o,*_ in sat:
        b,n,x=z[d]
        if n not in range(8) or (n==7 and b not in (0,1)) or (n<7 and b is not None) or x!=o:
            raise ValueError(f"Geçersiz hafta {d}")


def denetle(sat,gun):
    # Uygulama listesini hedeflerle yalnız tarih üzerinden karşılaştır.
    yeni=[]
    ayrim={}
    for y,d,v,o,m,n,*x in sat:
        try:
            p=max(gun[d+i*G] for i in range(7))
        except KeyError as exc:
            raise ValueError("Kar aralığı yetersiz") from exc
        if p!=o:
            ayrim[str(d)]=[o,p]
        # Hazır liste yalnız dört noktanın birleşimini verir. Merkez sütunu kullanılmaz.
        yeni.append((y,d,v,p,None,n,*x))
    sonuc={"ayri_haftalar":ayrim}
    for yeni_donem,ad in ((False,"gefs"),(True,"takvim")):
        sonuc[ad]={}
        for veri,isim in ((sat,"arsiv"),(yeni,"hazir")):
            r=k.toplu({v:k.tek(veri,v,yeni_donem,False) for v in k.V})
            sonuc[ad][isim]={v:{c:q[c] for c in ("n","olay","kazanc","aralik")} for v,q in r.items()}
    return sonuc


def oncu(sat,z,v):
    # Başlangıç göstergesi koşudan en az 4 gün önceki ölçümlere dayanır.
    h=sorted((r for r in sat if r[2]==v and z[r[1]][0] is not None),key=lambda r:r[1])
    y=np.array([r[0] for r in h])
    O=np.array([z[r[1]][0] for r in h])
    t=np.array([(r[1]-date(r[0]+1,1,15)).days/45 for r in h])
    b,p,m,B=np.array([r[6:10] for r in h]).T
    sezon=np.c_[t,t*t]
    durum=np.c_[sezon,b,B]
    genis=np.c_[durum,p,m,b*m]
    puan=[]
    for yil in range(2006,2026):
        eg,te=y<yil,y==yil
        if not te.any():
            raise ValueError("Sınama kışı yok")
        P=[a.olasilik(x[eg],O[eg],x[te]) for x in (sezon,durum,genis)]
        for i,j in enumerate(np.flatnonzero(te)):
            puan.append((yil,str(h[j][1]),int(O[j]),int(b[j]),*[float(r[i]) for r in P]))
    return puan


def puanla(R):
    kontrol=[r[:3] for r in R[7]]
    if any([r[:3] for r in R[v]]!=kontrol for v in k.V):
        raise ValueError("Hedef tarihleri veya etiketleri farklı")
    kis=list(range(2006,2026))
    n=np.array([sum(r[0]==y for r in kontrol) for y in kis])
    if min(n)<=0:
        raise ValueError("Eksik kış")
    hata=np.array([[[sum((r[j]-r[2])**2 for r in R[v] if r[0]==y)
                    for j in (4,5,6)] for v in k.V] for y in kis])
    fark=hata[:,:,1]-hata[:,:,2]
    kazan=fark.sum(0)/n.sum()
    i=np.random.default_rng(706).integers(0,len(kis),(10000,len(kis)))
    sap=fark[i].sum(1)/n[i].sum(1)[:,None]-kazan
    pay=float(np.quantile(abs(sap).max(1),.95))
    sonuc={}
    for j,v in enumerate(k.V):
        r=R[v]
        gruplar={}
        for b in (0,1):
            alt=[q for q in r if q[3]==b]
            say=np.array([sum(q[0]==y for q in alt) for y in kis])
            fh=np.array([sum((q[5]-q[2])**2-(q[6]-q[2])**2 for q in alt if q[0]==y)
                         for y in kis])
            adet=say[i].sum(1)
            sec=adet>0
            vals=fh[i].sum(1)[sec]/adet[sec]
            gruplar[str(b)]={"hafta":len(alt),"olay":sum(q[2] for q in alt),
                "kazanc":round(float(fh.sum()/len(alt)),7) if alt else None,
                "kesif_aralik":np.quantile(vals,[.025,.975]).round(7).tolist() if len(vals) and np.count_nonzero(say)>=2 else None}
        skor=(hata[:,j].sum(0)/n.sum()).round(7).tolist()
        sonuc[str(v)]=dict(hafta=len(r),olay=sum(q[2] for q in r),
            takvim=skor[0],gecmis=skor[1],genis=skor[2],
            kazanc=round(float(kazan[j]),7),aralik=[round(float(kazan[j])+i*pay,7) for i in (-1,1)],
            onceki_durum=gruplar,
            iyi_kis=int((fark[:,j]>0).sum()))
    return sonuc


def sinav(sat,z,gun):
    dogrula(sat,z)
    h=denetle(sat,gun)
    bol={}
    for ilk in (2006,2016):
        x=[(z[d][0],o,max(gun[d+i*G] for i in range(7))) for y,d,v,o,*_ in sat
           if v==7 and ilk<=y<ilk+10 and z[d][0] is not None]
        bol[str(ilk)]={str(b):[sum(q[0]==b for q in x),sum(q[1] for q in x if q[0]==b),
                               sum(q[2] for q in x if q[0]==b)] for b in (0,1)}
    return dict(kar_kontrol=h,eksik=[str(d) for d in sorted(z) if z[d][0] is None],
                eslesme=bol,duzen=puanla({v:oncu(sat,z,v) for v in k.V}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--haftalar",required=True,type=Path)
    sec=p.add_mutually_exclusive_group(required=True)
    sec.add_argument("--ham",type=Path)
    sec.add_argument("--hedef",type=Path)
    p.add_argument("--yaz",type=Path)
    args=p.parse_args()
    sat=k.oku(args.haftalar)
    k.dogrula(sat)
    z=uret(sat,args.ham) if args.ham else oku(args.hedef)
    son=sinav(sat,z,hazir(KAR))
    if args.yaz:
        yaz(args.yaz,z)
    print(json.dumps(son,indent=2,ensure_ascii=False,allow_nan=False))
