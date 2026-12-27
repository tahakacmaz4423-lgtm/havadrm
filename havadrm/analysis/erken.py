"""Aynı hedef haftanın bölgesel örüntülerini izler. Endeksler kar yüzdesine eklenmez."""
from datetime import date, timedelta
from math import isfinite
from ..sources.marine import ek
from ..sources.teleconnections import OLCUM_GUN
from . import uyari
from .aile import ESIK, YAS
from .yorum import label, num
from .mjo_uyari import gun, KIS

DAY = timedelta(days=1)


def ok(x):
    return isinstance(x,(float,int)) and isfinite(x)


def index_week(s, start, today):
    # Günlük P10 ve P90'ın aralığı haftalık güven aralığı değildir.
    a = max(start, today)
    b = min(start + 6*DAY, today + 14*DAY)
    rows = {date.fromisoformat(r["date"]): r for r in s.get("forecast",[]) if ok(r.get("v"))}
    rec = [r for d,r in sorted(rows.items()) if a<=d<=b]
    if len(rec)<3:
        return None
    vals = [r["v"] for r in rec]
    spread = [r for r in rec if ok(r.get("lo")) and ok(r.get("hi"))]
    return {"n":len(rec),"from":rec[0]["date"],"to":rec[-1]["date"],
            "mean":round(sum(vals)/len(vals),2),"delta":round(vals[-1]-vals[0],2),
            "mixed":sum(r["lo"]<0<r["hi"] for r in spread),"count":len(spread)}


def tahmin_notu(s):
    """AO/NAO tahmininin başlangıcı; güncel değilse kullanılmadığı."""
    init, hal = s.get("init"), s.get("tahmin")
    gun = label(date.fromisoformat(init)) if init else ""
    if hal=="güncel" and gun:
        return f" GEFS tahmini {gun} başlangıçlı."
    if hal=="eski" and gun:
        return f" GEFS tahmini eski ({gun} başlangıçlı), kullanmadım."
    if hal=="başlangıcı bilinmiyor":
        return " Tahminin başlangıcı bilinmiyor, kullanmadım."
    return " Tahmin alınamadı." if hal=="yok" else ""


def describe_index(name,x):
    d = x["delta"]
    trend = "yükseliyor" if d>=.5 else "geriliyor" if d<=-.5 else "az değişiyor"
    span = label(date.fromisoformat(x["from"]))+" – "+label(date.fromisoformat(x["to"]))
    spread = f" {x['count']} günün {x['mixed']} tanesinde orta %80 hem artı hem eksi değer içeriyor." if x["count"] else ""
    return f"{name} · {span} ({x['n']} gün) ortalaması {num(x['mean'])}. İlk günden son güne {trend} (fark {num(d)})."+spread


def regional(report, start, ob):
    from .yorum import pct
    end=start+6*DAY
    days = [r for r in report.get("days",[]) if str(start)<=r["date"]<=str(end) and r.get("lead",99)<=15]
    lines = []
    def peak(source,key):
        a=[(r[source][key],r["date"]) for r in days if ok((r.get(source) or {}).get(key))]
        return max(a,default=None)
    for source,key,name in [("block","p_block","Kuzeyde blokaj"),("ens","p_sea_effect","Karadeniz etkisine uygun koşullar")]:
        v=peak(source,key)
        if v:
            lines.append(f"{name} için en yüksek günlük üye payı {label(date.fromisoformat(v[1]))} günü {pct(v[0])}." if v[0] > 0
                         else f"{name}: model verisi olan günlerde hiçbir üyede yok.")
    # Geçiş sayıları günlük kayıttakilerin aynısıdır (tasinim.py); burada yalnız haftanın en yüksek günleri seçilir.
    week = [(r["p_gate"],d,r) for d,r in ob.items() if start<=d<=end]
    if week and days and len(days)==7 and days[-1]["lead"]<=13:
        p,d,r = max(week,key=lambda x:(x[0],-x[1].toordinal()))
        if p<=0:
            lines.append(f"Balkanlar ve Kırım geçitlerinde soğuk ve uygun rüzgâr {len(week)} günde hiçbir üyede aynı saatte görünmüyor.")
        else:
            lines.append(f"Soğuk geçişi için en güçlü gün {label(d)}: üyelerin {pct(p)} kadarında geçitte aynı saatte hem yeterli soğuk hem kuzeyli rüzgâr var "
                         f"(Balkanlar {pct(r['p_nw'])}, Kırım {pct(r['p_ne'])}). Aynı üye iki yolda da görülebilir.")
            reach = [(x["p_reach_ist"],e,x) for _,e,x in week if x["p_reach_ist"] is not None]
            if reach:
                p,d,r = max(reach,key=lambda x:(x[0],-x[1].toordinal()))
                lines.append(f"Geçişten 6–48 saat sonra İstanbul’da 850 hPa düzeyinde −8 °C veya altını gösterenler en çok {pct(p)}"
                             + (f" ({label(d)} geçişi; Balkanlar {pct(r['p_reach_ist_nw'])}, Kırım {pct(r['p_reach_ist_ne'])})." if p>0 else "."))
            if len(reach)<len(week):
                lines.append(f"{len(week)-len(reach)} günün sonraki 48 saati tahminin sonunu aşıyor ya da eksik; o günlerde ulaşmayı ölçmedim.")
    ssw=report.get("ssw") or {}
    for r in ssw.get("ihtimal",[]) or []:
        if r["start"]<=str(end) and r["end"]>=str(start) and ok(r.get("p")):
            lines.append(f"Stratosferde rüzgârın tersine dönme olasılığı {r['ad']} döneminin tamamında {pct(r['p'])}. Bu oran İstanbul’daki karı ölçmez.")
    return lines


def duzey(h, kosu, today, lead, k):
    """Haftanın durum adı ve önceliği. k: `uyari.karar`; hafta bir sisteme girmiyorsa None."""
    if not kosu:
        return "Koşu tarihi yok",0
    if not 0<=(today-date.fromisoformat(kosu)).days<=YAS:
        return "Koşu güncel değil",0
    if lead>21 or h.get("lead",lead)>21:
        return "Yalnız izleme"+(f" · {k['hal']}" if k and h.get("karar") else ""),0
    if not k or (h.get("puan",ESIK)<ESIK and not h.get("karar")) or h.get("duzey") not in ("hareketli","kıpırdanma") and not h.get("karar"):
        return "İzleme eşiğinin altında",0
    if (k.get("eslesme") or {}).get("durum")=="belirsiz":           # son koşuda ayrı eşleşmesi yok: durumu yazılır, öne çıkarılmaz
        return f"{k['hal']} · eşleşme belirsiz",min(uyari.ONEM[k["hal"]],uyari.ONEM[uyari.IZLEME])
    return k["hal"],uyari.ONEM[k["hal"]]


def duzeyle(e, H, kosu, today):
    """Haftaların durumunu sistem kaydının kararıyla yazar; öne çıkan hafta ona göre seçilir. H: `karar` alanı eklenmiş hareket haftaları."""
    if not e or not e.get("weeks"):
        return
    runs = {w["start"]:w for w in H}
    for r in e["weeks"]:
        h = runs.get(r["start"])
        if h is None:
            continue
        r["level"],r["rank"] = duzey(h,kosu,today,r["lead"],h.get("karar"))
        if (h.get("karar") or {}).get("metin"):
            r["lines"].insert(0,h["karar"]["metin"])
    e["focus"] = odak(e["weeks"])


def odak(rows):
    x = max((r for r in rows if r["rank"] and 7<=r["lead"]<=21),key=lambda r:r["rank"],default=None)
    return x["start"] if x else None


def build(report, today, ob=None):
    ser = report.get("series") or {}
    obs = {date.fromisoformat(r["date"]):r for r in (ser.get("mjo") or {}).get("observed",[])
           if r["date"]<=str(today) and ok(r.get("amp")) and r.get("phase") in range(1,9)}
    now = []
    if obs:
        d = max(obs)
        v = obs[d]
        now.append(f"MJO · {label(d)}, faz {v['phase']}, genlik {num(v['amp'])}."+
                   (" Genlik 1’in altında, sinyal zayıf." if v["amp"]<1 else "")+
                   (" Ölçüm eski." if (today-d).days>4 else ""))
    else:
        now.append("MJO ölçümü yok.")
    for k in ("ao","nao"):
        series = ser.get(k) or {}
        r = [v for v in series.get("observed",[]) if v["date"]<=str(today) and ok(v.get("v"))]
        if r:
            v = max(r,key=lambda x:x["date"])
            eski = (today-date.fromisoformat(v["date"])).days>OLCUM_GUN
            now.append(f"{k.upper()} · {label(date.fromisoformat(v['date']))} ölçümü {num(v['v'])}."+(" Ölçüm eski." if eski else "")+tahmin_notu(series))
        elif not series.get("forecast"):
            now.append(f"{k.upper()} verisi yok.")
    polar = (report.get("lagged") or {}).get("text")
    if polar:
        now.append(polar)
    stages = (report.get("ssw") or {}).get("adim") or []
    if len(stages)>2 and stages[1]["d"]=="oldu":
        now.append("Alt seviyelere yansıma · "+stages[2]["t"])
    sst=(report.get("sst") or {}).get("sst")
    if ok(sst):
        now.append(f"Karadeniz yüzey suyu {num(sst)} °C{ek(report.get('sst'))}. Deniz etkisi için sıcaklık farkını ve rüzgârı birlikte izliyorum.")
    model = report.get("hareket") or {}
    runs = {w["start"]:w for w in model.get("haftalar",[])}
    rows = []
    for w in report.get("yorum",{}).get("weeks",[]):
        start = date.fromisoformat(w["start"])
        mid = start+3*DAY
        lead = (mid-today).days
        if start>today+35*DAY or date.fromisoformat(w["end"])<today:
            continue
        h = runs.get(w["start"]) or {}
        lines = []
        idx = {}
        for k in ("ao","nao"):
            x = index_week(ser.get(k) or {},start,today)
            if x:
                idx[k] = x
                lines.append(describe_index(k.upper(),x))
        if len(idx)==1:
            lines.append(("NAO" if "ao" in idx else "AO")+" için yeterli tahmin yok.")
        if not idx and lead>=7:
            lines.append("Bu hafta için yeterli AO ve NAO tahmini yok.")
        if len(idx)==2:
            a,b = idx["ao"]["mean"],idx["nao"]["mean"]
            if a<=-.5 and b<=-.5:
                lines.append("İki endeks de negatif. Soğuğun İstanbul’a yönelip yönelmediğini Balkanlar ve kuzeyli akıştan kontrol et.")
            elif a*b<0 and min(abs(a),abs(b))>=.5:
                lines.append("AO ile NAO ters işaretli. İkisini tek bir soğuma sinyali olarak yorumlamadım.")
        mj = gun(obs,mid) if mid.month in KIS else None
        if mj:
            direction,full = mj
            sign = {"−":"daha seyrek", "+":"biraz daha sık", "·":"belirgin bir yöne işaret etmemiş"}[direction]
            msg = f"Geçmiş kışlarda benzer fazlarda Türkiye üzerinde 500 hPa oluğu {sign} görülmüş." if direction!="·" else "Gecikmeli MJO ölçümleri bu hafta için yön göstermiyor."
            lines.append(("MJO · 14 ve 21 gün önceki ölçümler. " if full else "MJO · Yalnız 21 gün önceki ölçüm var. ")+msg)
        elif lead>=7:
            lines.append("Bu haftaya karşılık gelen kış MJO ölçümü yok. Fazı ileri taşımadım.")
        level = "Günlük takip" if lead<7 else "Bölgesel veri eksik"
        rank = 0
        repeat = []
        if h:
            signs = h.get("isaret") or []
            repeat = [i for i in signs if i.get("tekrar")]
            agree = [i for i in repeat if i.get("ec")=="+"]
            oppose = [i for i in signs if i.get("ec")=="−"]
            named = lambda L: ", ".join(i["ad"] for i in L)
            desc = ["GEFS · "+(named(signs) if signs else "Belirgin bölgesel işaret yok")+"."]
            if repeat:
                desc.append("GEFS’in önceki çalıştırmasında da vardı — "+named(repeat)+". Bu süreklilik gösterir, ikinci bir model değildir.")
            if agree:
                desc.append("EC46’da da aynı yönde — "+named(agree)+".")
            if oppose:
                desc.append("EC46 karşı yönde — "+named(oppose)+".")
            if signs and all(i.get("ec") is None for i in signs):
                desc.append("Bu işaretler için EC46 karşılaştırması yok.")
            keys = {i["k"] for i in signs}
            route = {"ncp","balkan"} <= keys
            if route:
                desc.append("Balkan soğuğu ve kuzeyli akış birlikte öne çıkıyor. İstanbul’da yağışla aynı saate denk gelmesi ayrıca izlenmeli.")
            elif keys & {"ural","blok","sirt","gronland","rusya","ncp","balkan"}:
                desc.append("Balkan soğuğu ile kuzeyli akış birlikte öne çıkmıyor. Soğuğun İstanbul’a ulaşacağı henüz belirsiz.")
            if "oluk" in keys and mj and mj[0]=="−":
                desc.append("MJO geçmişi ile GEFS’in oluk sinyali uyuşmuyor.")
            level,rank = duzey(h,model.get("kosu"),today,lead,uyari.karar(uyari.hafta_olayi(h,model,today),today))
            if model.get("kosu"):
                desc.insert(0,"GEFS başlangıcı "+label(date.fromisoformat(model["kosu"]))+".")
            lines = desc+lines
        if lead>=7 and not h:
            lines.insert(0,"Bu dönem için GEFS hareket raporu yok.")
        lines.extend(regional(report,start,ob or {}))
        rows.append(dict(start=w["start"],end=w["end"],lead=lead,level=level,rank=rank,
                         repeated=[i["k"] for i in repeat],indices=idx,lines=lines))
    return {"now":now, "weeks":rows, "focus":odak(rows)}
