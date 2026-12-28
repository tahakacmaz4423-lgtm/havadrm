"""7D.9 • 7D.8 eşiklerini koruyarak yalnız bitmiş kışların hatasını düzelt."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from araclar import endeks_bolge78 as e, bolge771 as b, bolge77

YILLAR = e.KIS[5:]
YONTEM = ("ham", "son5", "tum")
MODELLER = ("takvim",) + tuple(f"{m}_{v+1}_{v+7}" for m in ("isaret","sayisal") for v in e.VADE)


def duzelt(y, olay, p):
    """Dizi sırası hafta, hedef, model. İlk beş kış sadece geçmiş sağlar."""
    if tuple(sorted(set(y))) != e.KIS or np.any(np.diff(y)<0):
        raise ValueError("Kış dizisi")
    if p.shape[:2] != olay.shape or len(y) != len(p) or not np.isin(olay,[0,1]).all():
        raise ValueError("Boyut veya etiket")
    if not ((0 <= p) & (p <= 1)).all():
        raise ValueError("Geçersiz tahmin")
    hata = olay[:,:,None] - p
    out = np.full(p.shape+(3,),np.nan)
    for yil in YILLAR:
        te = y==yil
        out[te,...,0] = p[te]
        for i,eg in enumerate(((y>=yil-5)&(y<yil), y<yil),1):
            out[te,...,i] = np.clip(p[te]+hata[eg].mean(axis=0),0,1)
    return out


def nokta(bolge, gunluk):
    D = sorted(bolge)
    g = b.oku(gunluk,D)
    if bolge77.haftalar(g,D) != [(d,*bolge[d]) for d in D]:
        raise ValueError("Günlük değerlerle bölge uyuşmuyor")
    yil = np.array([e.kis(d) for d in D])
    t = np.array([(d-e.date(e.kis(d)+1,1,15)).days/45 for d in D])
    # İki nokta için kendi tarihsel eşiklerini aynı yöntemle ayrı ayrı hesapla.
    et = np.empty((len(D),2,2),dtype=int)
    for j,k in enumerate(("air","hgt")):
        a = np.array([[g[k][d+i*e.G] for i in range(7)] for d in D]).mean(axis=1)
        for y in e.KIS:
            o,_ = e.etiket(np.c_[t,t*t],a,yil<y)
            et[yil==y,j,:] = o[yil==y,:2]
    return {d:et[i] for i,d in enumerate(D) if yil[i]>=e.KIS[0]}


def hazir(kayit):
    d = [r[0] for r in kayit]
    y = np.array([e.kis(x) for x in d])
    o = np.array([r[3] for r in kayit])
    t = np.array([r[4] for r in kayit])
    if len(d)!=337 or sorted(set(d))!=d or t.shape!=(337,3,4,4):
        raise ValueError("Tekil hedef haftaları")
    if not np.allclose(t[:,:,:,0],t[:,:,:1,0],rtol=0,atol=1e-12):
        raise ValueError("Takvim vadeye göre değişti")
    if not np.allclose(t[:,:,:-1,3],t[:,:,1:,2],rtol=0,atol=1e-12):
        raise ValueError("Gecikme eşleşmesi")
    p = np.concatenate((t[:,:,:1,0],t[:,:,:,1],t[:,:,:,2]),axis=2)
    return d,y,o,p


def say(x):
    return round(float(x),7)


def aralik(y, fark, tohum):
    """Yöntemleri her çekimde aynı kışlarda eşleştir. En büyük mutlak sapmayı kullan."""
    n = np.array([sum(y==s) for s in YILLAR])
    if min(n)==0 or n.sum()!=len(y) or not np.isfinite(fark).all():
        raise ValueError("Eşleşmeyen sınama")
    k = np.array([fark[y==s].sum(axis=0) for s in YILLAR])
    w = np.random.default_rng(tohum).multinomial(len(n),[1/len(n)]*len(n),10000)
    x = k.reshape(len(n),-1)
    sap = (w@x)/(w@n)[:,None] - x.sum(0)/n.sum()
    pay = np.quantile(abs(sap).max(axis=1),.95)
    return k, pay


def ozet(k, pay, n):
    a = k.sum()/n.sum()
    tek = (k.sum()-k)/(n.sum()-n)
    return dict(kazanc=say(a),aralik=[say(a-pay),say(a+pay)],iyi_kis=int(sum(k>0)),
                bir_kis_disarida=[say(tek.min()),say(tek.max())])


def siralama(y,o,p):
    # Aynı kıştaki bir olumlu ve bir olumsuz haftanın olası tüm çiftleri.
    dogru = 0
    adet = 0
    for yil in YILLAR:
        a = p[(y==yil)&(o==1)]
        b0 = p[(y==yil)&(o==0)]
        x = a[:,None]-b0[None,:]
        adet += x.size
        dogru += int((x>0).sum()) + 0.5*int((x==0).sum())
    return dict(cift=adet,oran=say(dogru/adet) if adet else None)


def olc(kayit, hucre, iz=None):
    d,y,o,p = hazir(kayit)
    if set(d)!=set(hucre):
        raise ValueError("Nokta tarihleri")
    h = np.array([hucre[t] for t in d])
    if h.shape!=(337,2,2) or not np.isin(h,[0,1]).all():
        raise ValueError("Nokta etiketleri")
    r = duzelt(y,o,p)
    sec = y>=YILLAR[0]
    n = np.array([sum(y==s) for s in YILLAR])
    hata = (r[sec]-o[sec,:,None,None])**2
    # Altı ana karşılaştırma. Endeks eklemeleri ayrı 24 karşılaştırma.
    fk,pk = aralik(y[sec],hata[:,:,0,:1]-hata[:,:,0,1:],709)
    fe,pe = aralik(y[sec],hata[:,:,:1,1]-hata[:,:,1:,1],710)
    sonuc = dict(hafta=len(d),sinama_hafta=int(sec.sum()),sinama_kis=len(n),hedef={})
    for j,ad in enumerate(e.HEDEF):
        q = {}
        for isim,m in (("tum20",y>=2006),("ilk10",y<2016),("son10",y>=2016),("sinama",sec)):
            q[isim] = dict(hafta=int(m.sum()),olay=int(o[m,j].sum()),
                           oran=say(o[m,j].mean()),beklenen=say(p[m,j,0].mean()))
        q["kislar"] = {str(s):dict(hafta=int(sum(y==s)),olay=int(sum(o[y==s,j])),
                           beklenen=say(p[y==s,j,0].sum())) for s in e.KIS}
        if j<2:
            a = h[o[:,j]==1,j,:]
            q["noktalar"] = {ad2:int(sum((a[:,0]==b1)&(a[:,1]==b2))) for ad2,b1,b2 in
                               (("ikisi",1,1),("yalniz20",1,0),("yalniz30",0,1),("hicbiri",0,0))}
        q["fazla_kis"] = sum(v["beklenen"]>v["olay"] for v in q["kislar"].values())
        q["siralama"] = {m:siralama(y[sec],o[sec,j],r[sec,j,0,i]) for i,m in enumerate(YONTEM)}
        taban = np.array([o[y<u,j].mean() for u in y[sec]])
        q["sadece_gecmis_siklik_brier"] = say(np.mean((taban-o[sec,j])**2))
        q["takvim"] = {}
        for i,m in enumerate(YONTEM):
            z = dict(ortalama=say(r[sec,j,0,i].mean()),brier=say(hata[:,j,0,i].mean()))
            if i:
                z.update(ozet(fk[:,j,i-1],pk,n))
            q["takvim"][m] = z
        q["son5_endeks"] = {m:dict(brier=say(hata[:,j,i,1].mean()),**ozet(fe[:,j,i-1],pe,n))
                             for i,m in enumerate(MODELLER[1:],1)}
        sonuc["hedef"][ad] = q
    if iz is not None:
        with iz.open("x",encoding="utf8",newline="") as f:
            w = csv.writer(f,lineterminator="\n")
            w.writerow(("hafta","kis","hedef","olay","nokta20","nokta30","model","ham","son5","tum"))
            for i,t in enumerate(d):
                for j,ad in enumerate(e.HEDEF):
                    for m,model in enumerate(MODELLER):
                        w.writerow((t,y[i],ad,o[i,j],*(h[i,j] if j<2 else ("","")),model,p[i,j,m],
                                    *(r[i,j,m,1:] if sec[i] else ("",""))))
    return sonuc


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paket",type=Path,required=True)
    parser.add_argument("--iz",type=Path)
    args = parser.parse_args()
    a = e.oku(args.paket/"BOLGE.csv",e.B)
    z = e.oku(args.paket/"ENDEKS.csv",e.E)
    print(json.dumps(olc(e.yurut(a,z),nokta(a,args.paket/"GUNLUK.csv"),args.iz),
                     indent=2,ensure_ascii=False,allow_nan=False))
