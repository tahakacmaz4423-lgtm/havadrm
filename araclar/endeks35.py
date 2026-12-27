"""7D.1 | Deneysel veri denetimi. Ağ, rapor, takip ve bildirim yok; oy ya da katsayı üretmez.

  python -m araclar.endeks35 GİRDİ [--json]
  python -m araclar.endeks35 --envanter KLASÖR [--json]
"""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from math import isfinite
from pathlib import Path

CPC = ("ao","nao","pna")
YER = dict.fromkeys(CPC,"NOAA CPC (GEFS)") | {"mjo":"Avustralya BoM"}
GECMIS = 40                      # gün: report._series MJO ölçümünü bu kadar geriden saklar
TR = timezone(timedelta(hours=3))


def an(v):
    t = datetime.fromisoformat(v)
    if t.tzinfo is None:
        raise ValueError("saat dilimi yok")
    return t.astimezone(timezone.utc)


def sayi(v):
    if type(v) not in (float,int) or not isfinite(v):
        raise ValueError("geçersiz sayı")
    return v


def _oku(g, k, kesim, seri):
    ad = "MJO (RMM)" if k=="mjo" else k.upper()
    satir = [x for x in g["kaynaklar"] if x.get("ad")==ad]
    if len(satir)!=1:
        raise ValueError("kaynak yok veya yinelenmiş")
    s = satir[0]
    if s.get("durum")!="güncel":
        raise ValueError("kaynak güncel değil")
    if s.get("yer")!=YER[k]:
        raise ValueError("kaynak kökeni farklı")
    zaman = [an(s[j]) for j in ("yayin","indirme") if s.get(j)]
    if not zaman or max(zaman)>kesim:
        raise ValueError("kesim anında erişim doğrulanamadı")
    ilk,son = map(date.fromisoformat, s["gecerli"])
    if ilk>son:
        raise ValueError("geçerlilik sırası bozuk")
    r = {j:s.get(j) for j in ("ad","yer","baslangic","yayin","indirme","gecerli")}
    v = {}
    if k in CPC:
        b = date.fromisoformat(s["baslangic"])
        if not 0 <= (kesim.date()-b).days <= 2 or b>min(zaman).date():
            raise ValueError("başlangıç eski veya tutarsız")
        r.update(tur="GEFS endeks tahmini", aile="NCEP")
        if seri is not None:
            S=seri[k]
            if S.get("init")!=s["baslangic"] or S.get("tahmin")!="güncel":
                raise ValueError("koşu uyuşmuyor")
            sat = [(x["date"],x["v"]) for x in S["forecast"]]
        else:
            sat = list(g.get("endeks",{}).get(k,{}).get("tahmin",{}).items())
        for t,x in sat:
            d=date.fromisoformat(t)
            if d.isoformat()!=t or t in v or not ilk<=d<=son or not 1<=(d-b).days<=15:
                raise ValueError("geçersiz tahmin tarihi")
            v[t]=sayi(x)
        if not v:
            raise ValueError("kaynak var, seri saklanmamış")
        bas = ilk
    else:
        r.update(tur="RMM gözlemi",aile=None)
        if seri is None:
            m=g.get("mjo")
            if not m:
                raise ValueError("ölçüm saklanmamış")
            sat=[(m["gun"],m["faz"],m["genlik"])]
        else:
            sat=[(x["date"],x["phase"],x["amp"]) for x in seri[k]["observed"]]
        for t,f,amp in sat:
            d=date.fromisoformat(t)
            if d.isoformat()!=t or t in v or not ilk<=d<=son or d>kesim.date():
                raise ValueError("geçersiz ölçüm tarihi")
            if type(f) is not int or not 1<=f<=8 or not 0<=sayi(amp)<=50:
                raise ValueError("geçersiz RMM")
            v[t]={"faz":f,"genlik":amp}
        if not v or max(v)!=son.isoformat() or not 0<=(kesim.date()-son).days<=4:
            raise ValueError("son ölçüm eksik veya eski")
        if son>min(zaman).date():
            raise ValueError("ölçüm erişim zamanından sonra")
        # Eski JSON'da geçmiş zaten yok: boşluk sayılamaz, None "bilinmiyor" demektir.
        bas = None if seri is None else max(ilk,kesim.astimezone(TR).date()-timedelta(days=GECMIS))
    eksik = None if bas is None else [t for i in range((son-bas).days+1) if (t:=(bas+timedelta(days=i)).isoformat()) not in v]
    return r | {"veri":dict(sorted(v.items())),"eksik_gun":eksik}


def _rapor(g, seri=None):
    t = an(g["kesim"])
    b = date.fromisoformat(g["bugun"])
    if t.astimezone(TR).date()!=b:
        raise ValueError("İstanbul günü uyuşmuyor")
    kaynak={}
    for k in (*CPC,"mjo"):
        try:
            kaynak[k]=_oku(g,k,t,seri)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as err:
            kaynak[k]={"eksik":str(err) if isinstance(err,ValueError) else "eksik veya bozuk kayıt","veri":{}}
    gunler={}
    for i in range(1,36):
        d=b+timedelta(days=i)
        x={k:kaynak[k]["veri"].get(d.isoformat()) for k in CPC}
        x["mjo_gozlem"]={str(lag):kaynak["mjo"]["veri"].get((d-timedelta(days=lag)).isoformat())
                         for lag in (12,14,21)}
        gunler[d.isoformat()]=x
    return {"sema":1,"kesim":g["kesim"],"bugun":g["bugun"],"yeniden":bool(g.get("yeniden_kurulan")),
            "girdi":"eski JSON" if seri is None else "aynı hesap","kaynak":kaynak,"gunler":gunler}


def hesaptan(ham, docs, partial, hatalar):
    """Sadece ayrı, elle çağrılan provada. Başka bir raporla birleştirmez."""
    from havadrm.gunluk35 import girdi
    g = girdi(ham,docs,partial,hatalar)
    return _rapor(g,ham["rep"].get("series") or {})


def metin(r):
    L=[r["kesim"]+" · "+r["girdi"]+(" · sonradan kuruldu" if r["yeniden"] else "")]
    for k in CPC:
        z=r["kaynak"][k]
        n=sum(v[k] is not None for v in r["gunler"].values())
        L.append(f"{k.upper()} · {n}/35 gün · "+(z.get("eksik") or "son tarih "+max(z["veri"])))
    L.append("MJO · "+(r["kaynak"]["mjo"].get("eksik") or str(len(r["kaynak"]["mjo"]["veri"]))+" gözlem"))
    for lag in ("12","14","21"):
        n=sum(v["mjo_gozlem"][lag] is not None for v in r["gunler"].values())
        L.append(f"{lag} gün önceki RMM ölçümü {n}/35 hedefte kayıtlı.")
    L += [f"{k.upper()} · kaynağın kapsadığı {len(z['eksik_gun'])} gün kayıtta yok: "+", ".join(z["eksik_gun"])
          for k,z in r["kaynak"].items() if z.get("eksik_gun")]
    L.append("AO, NAO ve PNA aynı model ailesinden gelir. Bu sayım tahmin katkısını ölçmez.")
    return "\n".join(L)


def envanter(girdiler):
    """Aynı saati iki kez sayma. Çelişen kaynak çiftini yalnız ilgili endeksten dışla.

    Aynı kesimde birinde okunan, ötekinde okunamayan kayıt da çelişkidir. Farklı kesim ayrı gözlem demek değildir:
    MJO'da ayrı ölçüm tarihleri, CPC endekslerinde ayrı model başlangıçları ayrıca sayılır."""
    return _say([_rapor(g) for g in girdiler])


def _say(raporlar):
    gunler={}
    yeniden={}
    for r in raporlar:
        t=an(r["kesim"]).isoformat()
        yeniden[t]=yeniden.get(t,True) and r["yeniden"]
        for k,z in r["kaynak"].items():
            gunler.setdefault(k,{}).setdefault(t,set()).add(json.dumps(z,sort_keys=True))
    out={}
    for k,saat in gunler.items():
        kabul={t:z for t,L in saat.items() if len(L)==1 and (z:=json.loads(next(iter(L))))["veri"]}
        out[k]={"kesimler":sorted(kabul),"gun_sayisi":len({an(t).astimezone(TR).date() for t in kabul}),
                "yeniden_kurulan":sorted(t for t in kabul if yeniden[t]),
                "celiski":sorted(t for t,L in saat.items() if len(L)>1)}
        if k in CPC:
            out[k]["baslangiclar"]=sorted({z["baslangic"] for z in kabul.values()})
        else:
            olcum={}
            for z in kabul.values():
                for d,v in z["veri"].items():
                    olcum.setdefault(d,set()).add(json.dumps(v,sort_keys=True))
            out[k]|={"olcum_gunleri":sorted(olcum),"degeri_degisen":sorted(d for d,L in olcum.items() if len(L)>1)}
    return out


def envanter_klasor(klasor):
    """Alt klasörlerle birlikte *.girdi.json. Bozuk dosya adıyla yazılır, ötekiler sayılır."""
    klasor=Path(klasor)
    if not klasor.is_dir():
        raise ValueError(f"klasör yok: {klasor}")
    iyi,bozuk=[],{}
    dosya=sorted(klasor.rglob("*.girdi.json"))
    for f in dosya:
        try:
            iyi.append(_rapor(json.loads(f.read_text(encoding="utf-8"))))
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError) as err:
            bozuk[f.relative_to(klasor).as_posix()]=type(err).__name__
    kesim={an(r["kesim"]) for r in iyi}
    return {"sema":1,"dosya":len(dosya),"bozuk":bozuk,"kesim_sayisi":len(kesim),
            "gun_sayisi":len({t.astimezone(TR).date() for t in kesim}),"endeks":_say(iyi)}


def envanter_metni(e):
    L=[f"{e['dosya']} dosya, {len(e['bozuk'])} bozuk · {e['kesim_sayisi']} farklı kesim, {e['gun_sayisi']} İstanbul günü"]
    L+=[f"Okunamadı: {ad} ({n})" for ad,n in e["bozuk"].items()]
    for k,z in e["endeks"].items():
        s=f"{k.upper()} · {len(z['kesimler'])} farklı kesim, {z['gun_sayisi']} İstanbul günü, "
        s+=f"{len(z['baslangiclar'])} model başlangıcı" if k in CPC else f"{len(z['olcum_gunleri'])} ayrı ölçüm tarihi"
        if z["yeniden_kurulan"]:
            s+=f"; {len(z['yeniden_kurulan'])} kesim sonradan kuruldu"
        if z["celiski"]:
            s+="; çelişki nedeniyle dışarıda: "+", ".join(z["celiski"])
        if z.get("degeri_degisen"):
            s+="; değeri kesimler arasında değişen ölçüm: "+", ".join(z["degeri_degisen"])
        L.append(s)
    L.append("Aynı ölçüm tarihi iki kesimde de olsa tek MJO gözlemidir. AO, NAO ve PNA aynı model ailesindendir.")
    return "\n".join(L)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("girdi",type=Path,nargs="?")
    g.add_argument("--envanter",type=Path,metavar="KLASÖR")
    p.add_argument("--json",action="store_true")
    args=p.parse_args()
    if args.envanter:
        try:
            r,yaz=envanter_klasor(args.envanter),envanter_metni
        except ValueError as err:
            p.error(str(err))
    else:
        r,yaz=_rapor(json.loads(args.girdi.read_text(encoding="utf-8"))),metin
    print(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=2) if args.json else yaz(r))
