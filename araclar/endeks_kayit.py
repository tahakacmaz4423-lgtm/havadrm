"""7D.2 • Yalnız açıkça çağrılan yerel prova. Üretim belgelerini değiştirmez."""
from datetime import date, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
import argparse
import json
import os

from araclar import endeks35 as e

KOD = (*e.CPC, "mjo")
TUR = ("prova", "yeniden")


def _metin(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)


def _belge(g, seri, tur):
    if tur not in TUR or bool(g.get("yeniden_kurulan")) != (tur=="yeniden"):
        raise ValueError("girdi türü uyuşmuyor")
    if not isinstance(seri,dict):
        raise ValueError("hesap serisi gerekli")
    r=e._rapor(g,seri)
    for k in KOD:
        z=r["kaynak"][k]
        if not z["veri"]:
            continue
        if k=="mjo":
            ilk=date.fromisoformat(g["bugun"])-timedelta(days=e.GECMIS)
            if any(date.fromisoformat(t)<ilk for t in z["veri"]):
                raise ValueError("RMM kayıt aralığı aşıldı")
        elif any(abs(v)>=50 for v in z["veri"].values()):
            raise ValueError("endeks aralık dışında")
    return {"sema":"7D.2","tur":tur,"kesim":r["kesim"],"bugun":r["bugun"],
            "kaynak":r["kaynak"]}


def hazirla(ham,docs,partial=False,hatalar=(),*,tur="prova"):
    """Aynı hesapta bir kez girdi üretir. G ve ayrı belgeyi döndürür."""
    from havadrm.gunluk35 import girdi
    from havadrm.app_data import _nan_to_none
    g=_nan_to_none(girdi(ham,docs,partial,list(hatalar)))
    return g,_belge(g,ham["rep"].get("series"),tur)


def denetle(x):
    """Kayıtlı değerleri ve saatleri aynı kurallardan tekrar geçirir."""
    if not isinstance(x,dict) or x.get("sema")!="7D.2" or x.get("tur") not in TUR:
        raise ValueError("yalnız 7D.2 endeks belgesi okunabilir")
    g={"bugun":x["bugun"],"kesim":x["kesim"],"yeniden_kurulan":x["tur"]=="yeniden","kaynaklar":[]}
    seri={}
    if set(x["kaynak"])!=set(KOD):
        raise ValueError("kaynak listesi bozuk")
    for k,z in x["kaynak"].items():
        if not z["veri"]:
            if set(z)!={"eksik","veri"} or z["veri"]!={} or not isinstance(z["eksik"],str) or not z["eksik"]:
                raise ValueError("eksiklik nedeni yok")
            continue
        g["kaynaklar"].append({p:z[p] for p in ("ad","yer","baslangic","yayin","indirme","gecerli")} | {"durum":"güncel"})
        if k=="mjo":
            seri[k]={"observed":[{"date":d,"phase":v["faz"],"amp":v["genlik"]} for d,v in z["veri"].items()]}
        else:
            seri[k]={"init":z["baslangic"],"tahmin":"güncel",
                     "forecast":[{"date":d,"v":v} for d,v in z["veri"].items()]}
    tekrar=_belge(g,seri,x["tur"])
    for k in KOD:
        if not x["kaynak"][k]["veri"]:
            tekrar["kaynak"][k]=x["kaynak"][k]
    if _metin(x)!=_metin(tekrar):
        raise ValueError("kayıt tutarsız")
    return x


def _tek(pairs):
    r={}
    for k,v in pairs:
        if k in r:
            raise ValueError("yinelenmiş JSON alanı")
        r[k]=v
    return r


def oku(yol):
    try:
        return denetle(json.loads(Path(yol).read_text(encoding="utf-8"),object_pairs_hook=_tek))
    except (KeyError,TypeError,AttributeError,OverflowError) as err:
        raise ValueError("bozuk endeks belgesi") from err


def sakla(klasor,x):
    """Tam dosya tek adımda görünür. İlk kaydı asla ezmez."""
    denetle(x)
    p=Path(klasor)/x["tur"]
    p.mkdir(mode=0o700, parents=True,exist_ok=True)
    hedef=p/e.an(x["kesim"]).strftime("%Y%m%dT%H%M%S%fZ.endeks.json")
    with NamedTemporaryFile(dir=p,delete=False) as tmp:
        ad=Path(tmp.name)
        try:
            tmp.write((_metin(x)+"\n").encode())
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            try:
                os.link(ad,hedef)
            except FileExistsError:
                if hedef.is_symlink() or _metin(oku(hedef))!=_metin(x):
                    raise ValueError("aynı kesimde farklı içerik, ilk kayıt korundu")
        finally:
            ad.unlink(missing_ok=True)
    return hedef


def ozet(x):
    z=denetle(x)["kaynak"]
    L=[x["kesim"]+" · "+x["tur"]]
    for k in KOD:
        q=z[k]
        if not q["veri"]:
            L.append(k.upper()+" · "+q["eksik"])
            continue
        L.append(f"{k.upper()} · {len(q['veri'])} değer · {len(q['eksik_gun'])} eksik gün")
    m=z["mjo"]["veri"]
    if m:
        t=max(m)
        a=m[t]["genlik"]
        L.append(f"{t} · RMM genliği {a} · "+("1 altında" if a<1 else "1 veya üstünde"))
    return "\n".join(L)


def _say(kayitlar):
    gunler, kosular, gecmis = set(), set(), {}
    atlanan, ozetler = [], []
    for an, belgeler in sorted(kayitlar.items()):
        if len(belgeler)!=1:
            atlanan.append(an.isoformat())
            continue
        x=next(iter(belgeler.values()))
        gunler.add(x["bugun"])
        kaynak=x["kaynak"]
        for k in e.CPC:
            if kaynak[k]["veri"]:
                kosular.add(kaynak[k]["baslangic"])
        for gun, deger in kaynak["mjo"]["veri"].items():
            seri=gecmis.setdefault(gun,[])
            if not seri or seri[-1]["deger"]!=deger:
                seri.append({"kesim":an.isoformat(),"deger":deger})
        ozetler.append({"kesim":an.isoformat(),"kaynak":{
            k:{"adet":len(z["veri"]), "eksik_gun":z.get("eksik_gun"),
               "neden":z.get("eksik"), "baslangic":z.get("baslangic")}
            for k,z in kaynak.items()}})
    return {"kesim_sayisi":len(ozetler),"istanbul_gunu":len(gunler),
            "model_baslangic_gunu":len(kosular),"mjo_gunu":len(gecmis),
            "celiskili_kesimler":atlanan,"kesimler":ozetler,"mjo_surumleri":gecmis}


def envanter(klasor, sinir=None):
    """Kesim dahil. Aynı andaki farklı içerikler tek tür içinde birlikte dışlanır."""
    son=e.an(sinir) if sinir is not None else None
    kok=Path(klasor)
    if not kok.is_dir():
        raise NotADirectoryError(str(kok))
    gruplar={tur:{} for tur in TUR}
    bozuk=0
    for yol in sorted(kok.rglob("*.endeks.json")):
        try:
            if yol.is_symlink() or not yol.is_file():
                raise ValueError("sıradan dosya bekleniyor")
            x=oku(yol)
        except (OSError,ValueError,RecursionError):
            # Okunamayan dosyaların kesimi bilinemez. Sınırlı sonuca karıştırma.
            bozuk+=1
            continue
        t=e.an(x["kesim"])
        if son is not None and t>son:
            continue
        x["kesim"]=t.isoformat()
        grup=gruplar[x["tur"]].setdefault(t,{})
        grup[_metin(x)]=x
    return {"sinir":son.isoformat() if son else None,
            "okunamayan_dosya":bozuk if son is None else None,
            **{tur:_say(g) for tur,g in gruplar.items()}}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    secim=p.add_mutually_exclusive_group(required=True)
    secim.add_argument("dosya",type=Path,nargs="?")
    secim.add_argument("--envanter",type=Path)
    p.add_argument("--kesim",help="Bu ana kadar, saat dilimi içeren ISO 8601")
    args=p.parse_args()
    try:
        if args.envanter is not None:
            print(_metin(envanter(args.envanter,args.kesim)))
        elif args.kesim is not None:
            p.error("--kesim yalnızca --envanter ile kullanılır")
        else:
            print(ozet(oku(args.dosya)))
    except (OSError,ValueError,OverflowError) as err:
        p.error(str(err))
