"""7C.1. İki öncü günün atmosferik sapmalarından gruplar. Yerel sonuç daha sonra okunur.

Gün D için D-2 ve D-1 kullanılır. Normalden sapmalar gunluk35.buyuk_olcek
tarafından zaten doğal yönde yazılmıştır. Ürünler toplanmaz. Tahmin veya alarm üretmez.
"""
from __future__ import annotations
from math import isfinite
from statistics import median

from . import analiz35 as a, sentez35

# kaynak kaydı -> (üye tablosu, örnekleme, aile)
KAYNAK = {"gefs16": ("gefs16", "desen", "NCEP"),
          "ifs_ens": ("ifs_ens", "desen", "ECMWF"),
          "gefs35": ("gefs16", "hareket", "NCEP")}
DALLAR = ("serin_dusuk", "serin_yuksek", "ilik_dusuk", "ilik_yuksek", "karisik", "eksik")
YER = ("kar", "merkez", "yagis", "soguma")


def _sayi(x):
    return type(x) in (int, float) and isfinite(x)


def dal(t, z, dt=0, dz=0):
    """t ve z sırasıyla Balkan T850 ve Türkiye–Balkan Z500 sapmalarının iki günlük dizileri."""
    if len(t) != 2 or len(z) != 2 or not all(_sayi(v) for v in (*t,*z)):
        return "eksik"
    def yon(v, sinir, alt, ust):
        return alt if max(v) < -sinir else ust if min(v) > sinir else None
    u = yon(t, dt, "serin", "ilik")
    v = yon(z, dz, "dusuk", "yuksek")
    return f"{u}_{v}" if u and v else "karisik"


def _alan(r, ad, no):
    l = r.get("d", {}).get(ad)
    return dict(zip(no,l)) if isinstance(l,list) and len(l) == len(no) else {}


def _yerel(G, kod, d, kosu):
    x = G.get("uyeler",{}).get(kod) or {}
    rows = [(s.get("ist") or {}).get(d) for s in [x, *x.get("ek",[])]]
    rows = [r for r in rows if r and r.get("kosu") == kosu]
    if not rows:
        return {}, "aynı koşunun İstanbul satırı yok"
    r = rows[0]
    if any(q != r for q in rows[1:]):
        return {}, "aynı koşuda çelişkili İstanbul kayıtları"
    if not r.get("n") or not a.numaralar(r):
        return {}, "yerel üye numarası doğrulanamadı"
    no, f = a._cevir(r)
    def oku(h):
        try:
            return f(h) if 0 <= a.bit(h) < 1 << len(no) else None
        except (ValueError, TypeError):
            return None
    ok = oku(r.get("gecerli"))
    if ok is None or type(r.get("saat")) is not int or not 0 < r["saat"] <= 24:
        return {}, "geçerlilik veya saat sayısı eksik"
    son = {}
    for k in YER:
        h = (r.get("kar_yer") or {}).get(k) if k == "merkez" else r.get(k)
        v = oku(h)
        if v is not None:
            son[k] = (v & ok, ok - v if r["saat"] == 24 else set())
    if "merkez" in son and "kar" in son and son["merkez"][0] - son["kar"][0]:
        return {}, "merkez ve toplam kar kayıtları çelişiyor"
    return son, None if r["saat"] == 24 else "saat eksik, yalnız görülenler sayıldı"


def _bol(G, kaynak, K, d):
    kod, tur, aile = KAYNAK[kaynak]
    B = (G.get("buyuk") or {}).get(kod) or {}
    g = [a.kaydir(d,-2), a.kaydir(d,-1)]
    x = {"kaynak":kaynak, "aile":aile, "hedef":d, "oncu":g, "ornekleme":tur}
    def yok(s):
        return x | {"neden":s}
    if not B.get(tur):
        return yok("bu girdide üye alanı yok")
    R = B[tur]
    if tur == "hareket":
        R = {t:{"n":R.get("n"), "no":R.get("no"), "kosu":R.get("kosu"), "d":u}
             for t,u in (R.get("gun") or {}).items()}
    if d not in R:
        return yok("hedef gün kaynakta yok")
    if not all(t in R for t in g):
        return yok("iki öncü gün tam değil")
    kosu = R[d].get("kosu")
    meta = K.bak(kaynak)
    if (meta["durum"] != "güncel" or not sentez35.temiz(K,kaynak,kosu)
            or a.an(meta["baslangic"]) != a.an(kosu)):
        return yok("koşu ile kaynak zamanı doğrulanamadı")
    if any(R[t].get("kosu") != kosu for t in g):
        return yok("öncü günlerde koşu değişiyor")
    ids = [a.numaralar(R[t]) if R[t].get("n") else None for t in g]
    if not all(ids):
        return yok("öncü üye numarası eksik veya yinelenmiş")
    evren = set(ids[0]) | set(ids[1])
    alan = {k:[_alan(R[t],k,m) for t,m in zip(g,ids)] for k in ("balkan","oluk","rusya","blok")}
    deger = {m:{k:[u.get(m) for u in v] for k,v in alan.items()} for m in sorted(evren)}
    grup = {k:[] for k in DALLAR}
    for m,v in deger.items():
        grup[dal(v["balkan"],v["oluk"])].append(m)
    # Gruplar sabitlendi. Hedef günün kar, sıcaklık veya yağış bilgisi önceki satırlara giremez.
    yer, notu = _yerel(G,kod,d,kosu)
    def acikla(k,L):
        S = set(L)
        def ayir(z, S=S):
            var, yok_ = yer.get(z,(set(),set()))
            return [len(S & var),len(S & yok_),len(S - var - yok_)]
        def orta(ad):
            u = [sum(deger[m][ad])/2 for m in L if all(_sayi(q) for q in deger[m][ad])]
            return {"n":len(u),"ortanca":round(median(u),2) if u else None}
        dar = {m for m in L if dal(deger[m]["balkan"],deger[m]["oluk"],1,20)==k} if k in DALLAR[:4] else None
        return {"n":len(L), "no":L, "yerel":{z:ayir(z) for z in YER},
                "sapma":{ad:orta(ad) for ad in alan},
                "duyarlilikta_kalan":len(dar) if dar is not None else None,
                "dar_yerel":{z:ayir(z,dar) for z in YER} if dar is not None else None}
    return x | {"kosu":kosu, "n":len(evren), "yerel_not":notu,
                "gruplar":{k:acikla(k,L) for k,L in grup.items()}}


def gun(G, kaynak, d):
    """Tek kaynak ve tek hedef. Eksik kaynak diğer kaynağı bozmaz."""
    try:
        return _bol(G,kaynak,a.Kaynaklar(G),d)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError, IndexError) as e:
        return {"kaynak":kaynak,"hedef":d,"neden":"geçersiz girdi ("+type(e).__name__+")"}


def analiz(G):
    # Ayrı deneysel çıktı. Başarılı ve ölçülemeyen hedefler birlikte kalır.
    return {"sema":1,"kesim":G["kesim"],"gunler":{
        d:{u:gun(G,u,d) for u in KAYNAK}
        for d in a.gunler(a.kaydir(G["bugun"],1),a.kaydir(G["bugun"],35))}}
