"""25°D doğrultusunda üst seviye rüzgâr ve Ege deniz seviyesi basınç farkı.
İzleme amaçlı beş nokta. Jet ekseni veya siklon merkezi tayini değildir.
"""
from datetime import timedelta
import numpy as np
from .. import dogrula, kaynak, net
from ..config import TZ
from ..sources import ensemble
from ..net import FetchError, fetch_json
from .yorum import pct

POINTS=((38.5,25.),(43.,25.),(34.,25.),(38.5,19.5),(38.5,30.5))
W,P="wind_speed_300hPa","pressure_msl"


def sample(a,now):
    if not isinstance(a,list) or len(a)!=len(POINTS):
        raise FetchError("Beş ortak örnek noktası bulunamadı")
    points={}
    for i,loc in enumerate(a):
        if abs(loc["latitude"]-POINTS[i][0])>1 or abs(loc["longitude"]-POINTS[i][1])>1:
            raise FetchError("GEFS nokta sırası bozuk")
        units=loc.get("hourly_units") or {}
        if units.get(W,"m/s")!="m/s" or units.get(P,"hPa")!="hPa":
            raise FetchError("Beklenmeyen GEFS birimi")
        h=loc["hourly"]
        ts,d=ensemble.parse_members(h)
        ids=sorted({int(m.group("n") or 0) for k in h if k!="time" and (m:=ensemble._MEMBER_RE.match(k))})
        if W not in d or P not in d:
            raise FetchError("GEFS basınç veya üst rüzgâr alanı yok")
        points[i]=dict(times=ts,data=d,member_ids=ids)
    if any(r["times"]!=ts for r in points.values()):
        raise FetchError("Örnek saatleri farklı")
    rows=ensemble.tam_uyeler(points)
    return compute([rows[i]["data"] for i in range(5)],ts,now)


def compute(data,ts,today):
    if len(ts)<2 or ts[1]-ts[0] not in (timedelta(hours=1),timedelta(hours=6)):
        raise FetchError("GEFS zaman çözünürlüğü geçersiz")
    if any(b-a!=ts[1]-ts[0] for a,b in zip(ts,ts[1:])):
        raise FetchError("GEFS zaman aralığı düzensiz")
    ix=[i for i,t in enumerate(ts) if t.hour%6==3 and t.date()>=today]
    if not ix:
        raise FetchError("İstanbul saatiyle 03/09/15/21 verisi yok")
    winds=np.stack([v[W][:,ix] for v in data[:3]])
    press=np.stack([v[P][:,ix] for v in data])
    good=((winds>=0)&(winds<200)).all(0)&((press>850)&(press<1100)).all(0)
    cen,north,south=winds
    low=(press[0]<press[1:].min(0)) & (press[1:].mean(0)-press[0]>=2)
    southjet=(south>=30)&(south>cen)&(south>north)
    northjet=(north>=30)&(north>cen)&(north>south)
    out={}
    for start in sorted({ts[i].date()-timedelta(ts[i].weekday()) for i in ix}):
        sel=[j for j,i in enumerate(ix) if start<=ts[i].date()<start+timedelta(7)]
        if len(sel)<12:
            continue
        valid=good[:,sel].all(1)
        if valid.sum()<16 or valid.mean()<.8:
            continue
        def share(mask):
            z=mask[valid][:,sel]
            return round(float((z[:,:-1]&z[:,1:]).any(1).mean()),3)
        out[str(start)]={"south":share(southjet),"north":share(northjet),"low":share(low),
                         "joint":share(southjet&low),"members":int(valid.sum()),
                         "start":str(ts[ix[sel[0]]].date()),"end":str(ts[ix[sel[-1]]].date()),"slots":len(sel)}
    if not out:
        raise FetchError("GEFS ortak rüzgâr ve basınç kapsamı yetersiz")
    return out


def load(today):
    params={"latitude":",".join(str(p[0]) for p in POINTS),"longitude":",".join(str(p[1]) for p in POINTS),
            "timezone":TZ,"models":"gfs05","forecast_days":22,"wind_speed_unit":"ms","hourly":W+","+P}
    ad,yer="Jet ve Ege örneği (GEFS)","Open-Meteo API"
    try:
        a=dogrula.noktalar(fetch_json(ensemble.ENS_URL,params=params,ttl=6*3600,timeout=30,max_stale=8*3600),list(POINTS),ad="GEFS jet",degisken=[W,P],tz=TZ,ilk=today)
        r=sample(a,today)
    except FetchError as e:
        kaynak.eksik(ad,yer,e)
        raise
    kaynak.yaz(ad,"güncel",yer=yer,indirme=net.bilgi(ensemble.ENS_URL,params)["indirme"],gecerli=(min(x["start"] for x in r.values()),max(x["end"] for x in r.values())),
               not_="Model başlangıcını kaynak bildirmiyor.")
    return r


def attach(doc,today):
    rows=load(today)
    for w in (doc.get("erken") or {}).get("weeks",[]):
        r=rows.get(w["start"])
        if not r:
            continue
        w["jet"]=r
        tag="Haftanın tamamı" if r["slots"]==28 else f"Kısmi dönem {r['start']} – {r['end']}"
        w["lines"].append(f"300 hPa · {tag}, {r['members']} GEFS üyesi. En güçlü rüzgârı en az 30 m/s ile güneyde gösterenler {pct(r['south'])}, kuzeyde gösterenler {pct(r['north'])}. Bir üye farklı günlerde iki gruba girebilir.")
        w["lines"].append(f"Ege’de çevreye göre alçak basınç gösterenler {pct(r['low'])}. Aynı zamanlarda güneyde üst seviye rüzgârı da öne çıkanlar {pct(r['joint'])}. İki ardışık 6 saatlik örnek aranır. Bu beş noktalı kontrol kar olasılığı vermez.")
    return True
