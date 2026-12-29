"""7D.8 • Önceki kışlardan öğrenilen bölgesel alt üçte bir. Çevrimdışı."""
import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from araclar.endeks_katki import olasilik

G = timedelta(days=1)
VADE = (7, 14, 21, 28)
KIS = tuple(range(2006, 2026))
HEDEF = ("balkan_t850", "turkiye_z500", "ikisi")
MODEL = ("takvim", "isaret", "sayisal", "sayisal_eski")
B = ("hafta", "balkan_t850_c", "turkiye_z500_m")
E = ("son_gun", "ao3", "nao3", "pna3", "rmm1", "rmm2", "ortak", "pna", "mjo")


def oku(p, alan):
    veri = {}
    with p.open(encoding="utf8", newline="") as f:
        r = csv.reader(f)
        if tuple(next(r, ())) != alan:
            raise ValueError("Sütun veya birim")
        for sat in r:
            if len(sat) != len(alan):
                raise ValueError("Sütun sayısı")
            d = date.fromisoformat(sat[0])
            x = tuple(map(float, sat[1:]))
            if d in veri or not np.isfinite(x).all():
                raise ValueError("Tekrar veya geçersiz değer")
            if alan == B:
                if not (d.weekday() == 2 and d.month in (12,1,2,3)
                        and date(1999,12,1) <= d <= date(2026,3,11)
                        and -65 <= x[0] <= 60 and 4300 <= x[1] <= 6200):
                    raise ValueError("Bölge")
            elif (d.weekday() != 5 or max(map(abs, x[:5])) > 50
                  or x[5] != int(max(x[:2]) <= -.5) or x[6] != int(x[2] >= .5)
                  or x[7] not in (-1, 0, 1)):
                raise ValueError("Endeks")
            veri[d] = x
    return veri


def kis(d):
    return d.year if d.month == 12 else d.year-1


def son_gun(d, v, gec=4):
    if v not in VADE or gec not in (4,11):
        raise ValueError("Vade veya gecikme")
    return d-(v+gec)*G


def diziler(bolge, endeks):
    D = sorted(bolge)
    y = np.array([kis(d) for d in D])
    if len(D) != 459 or set(y) != set(range(1999,2026)) or (y < KIS[0]).sum() != 122:
        raise ValueError("Bölgesel kapsam")
    bekle = {son_gun(d,v,u) for d in D for v in VADE for u in (4,11)}
    if set(endeks) != bekle:
        raise ValueError("Endeks tarihleri eksik veya fazla")
    t = np.array([(d-date(kis(d)+1,1,15)).days/45 for d in D])
    sezon = np.c_[t, t*t]
    X = {}
    for v in VADE:
        x = np.array([endeks[son_gun(d,v)] for d in D])
        eski = np.array([endeks[son_gun(d,v,11)][:5] for d in D])
        b,p,m = x[:,5:].T
        X[v] = (sezon, np.c_[sezon,b,p,m,b*m], np.c_[sezon,x[:,:5]], np.c_[sezon,eski])
    return D,y,np.array([bolge[d] for d in D]),X


def etiket(sezon, alan, eg):
    # Tahmin yapılan kışın sıcaklık ve yükseklik değerleri eşiğe giremez.
    H = np.column_stack((np.ones(len(alan)),sezon))
    w, _, rank, _ = np.linalg.lstsq(H[eg], alan[eg], rcond=None)
    if rank != 3:
        raise ValueError("Mevsim eğrisi kurulamadı")
    sapma = alan-H@w
    sinir = np.quantile(sapma[eg], 1/3, axis=0)
    alt = sapma <= sinir
    return np.c_[alt, alt.all(axis=1)].astype(int), H@w+sinir


def yurut(bolge, endeks, coz=olasilik):
    D,Y,A,X = diziler(bolge,endeks)
    kayit = []
    for yil in KIS:
        eg, te = Y < yil, Y == yil
        o, s = etiket(X[7][0],A,eg)
        P = np.empty((int(te.sum()),len(HEDEF),len(VADE),len(MODEL)))
        for h in range(len(HEDEF)):
            for i,v in enumerate(VADE):
                for j,x in enumerate(X[v]):
                    P[:,h,i,j] = coz(x[eg],o[eg,h],x[te])
        if not ((P>=0)&(P<=1)).all():
            raise ValueError("Geçersiz model çıktısı")
        kayit.extend((D[i],int(eg.sum()),s[i],o[i],P[j]) for j,i in enumerate(np.flatnonzero(te)))
    return kayit


def puanla(kayit):
    # Kış bloklarını her iki alan, ortak hedef, yöntem ve vadeler için birlikte çek.
    Y = np.array([kis(q[0]) for q in kayit])
    O = np.array([q[3] for q in kayit])
    P = np.array([q[4] for q in kayit])
    if len(set(q[0] for q in kayit)) != 337 or len(Y) != 337 or set(Y) != set(KIS):
        raise ValueError("Sınama tarihleri")
    hata = (P-O[:,:,None,None])**2
    n = np.array([sum(Y==y) for y in KIS])
    toplam = np.array([hata[Y==y].sum(axis=0) for y in KIS])
    fark = toplam[:,:,:,:1]-toplam[:,:,:,1:]
    kazanc = fark.sum(axis=0)/len(Y)
    cek = np.random.default_rng(708).multinomial(len(KIS),[1/len(KIS)]*len(KIS),size=10000)
    f = fark.reshape(len(n),-1)
    dag = (cek@f)/(cek@n)[:,None] - kazanc.ravel()
    pay = np.quantile(np.abs(dag).max(axis=1),.95)
    say = lambda a: round(float(a),7)
    sonuc = {}
    for h,ad in enumerate(HEDEF):
        tablo = {}
        for i,v in enumerate(VADE):
            r = {"brier":dict(zip(MODEL,map(say,hata[:,h,i,:].mean(axis=0))))}
            for j,m in enumerate(MODEL[1:]):
                a = kazanc[h,i,j]
                q = fark[:,h,i,j]
                r[m] = dict(kazanc=say(a), aralik=[say(a-pay),say(a+pay)],
                    iyi_kis=int((q>0).sum()), ilk_10_kis=say(q[:10].sum()/n[:10].sum()),
                    son_10_kis=say(q[10:].sum()/n[10:].sum()))
            tablo[f"{v+1}-{v+7}"] = r
        sonuc[ad] = dict(olay=int(O[:,h].sum()), vadeler=tablo)
    return dict(hafta=len(Y),kis=len(n),bakis=int(kazanc.size),ortak_pay=say(pay),hedef=sonuc)


def iz(p, kayit):
    with p.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(("hafta","egitim_haftasi","t850_sinir","z500_sinir","hedef","etiket",
                    "gun_farki","kosu","son_endeks","eski_endeks",*MODEL))
        for d,n,s,o,pred in kayit:
            for h,ad in enumerate(HEDEF):
                for i,v in enumerate(VADE):
                    w.writerow([d,n,*s,ad,o[h],v,d-v*G,son_gun(d,v),son_gun(d,v,11),*pred[h,i]])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for ad in ("bolge","endeks","iz"):
        p.add_argument("--"+ad,type=Path,required=ad!="iz")
    args = p.parse_args()
    kayit = yurut(oku(args.bolge,B),oku(args.endeks,E))
    sonuc = puanla(kayit)
    if args.iz:
        iz(args.iz,kayit)
    print(json.dumps(sonuc,ensure_ascii=False,indent=2,allow_nan=False))
