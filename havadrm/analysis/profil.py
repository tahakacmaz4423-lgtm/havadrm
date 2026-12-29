"""İstanbul merkez için GFS tahmin profili. Radiosonde gözlemi değildir."""
from datetime import datetime, timedelta, timezone
from math import isfinite, ceil
from zoneinfo import ZoneInfo
import numpy as np
from .. import dogrula, kaynak, net
from ..config import MAIN_POINT, TZ, now_local
from ..net import FetchError, fetch_json
from ..sources import arsiv, om
from .yorum import num, label

LEVELS=(1000,975,950,925,900,875,850,825,800,775,750,725,700,650,600,550,500,450,400,350,300)
FIELDS=["surface_pressure","temperature_2m","dew_point_2m","precipitation"]+[
    f"{k}_{p}hPa" for p in LEVELS for k in ("temperature","dew_point")]


def profile(h,i):
    def get(k):
        a=h.get(k) or []
        return a[i] if i<len(a) and isinstance(a[i],(int,float)) and isfinite(a[i]) else None
    sp,t,td,mm=map(get,FIELDS[:4])
    if None in (sp,t,td,mm) or not 940<sp<1060 or not 0<=mm<500:
        return None
    col=[[sp,t,td]]
    for p in LEVELS:
        if p>=sp:
            continue
        col.append([p,get(f"temperature_{p}hPa"),get(f"dew_point_{p}hPa")])
    if any(a is None or b is None or not -120<=b<=a+.3 or not -100<=a<=60 for _,a,b in col):
        return None
    warm=[p for p,a,b in col[1:] if a>0 and p>=500]
    dry=[p for p,a,b in col if p>=850 and a-b>=5]
    if mm<.1:
        msg="Bu saatte belirgin yağış yok. Profilden yağış türü çıkarmadım."
    elif t<=0 and warm:
        msg="Yüzey donma noktasında veya altında, üstte sıfırın üzerinde bir katman var. Kar eriyebilir, yüzeydeki yağış türü belirsiz."
    elif warm or t>0:
        msg="Yüzeyde veya üstünde sıcaklık sıfırı aşıyor. Kar taneleri yere ulaşırken eriyebilir."
    else:
        msg="Yüzeyden 500 hPa’a kadar örneklenen seviyeler sıfırı aşmıyor. Sıcaklık profili karla uyumlu."
    if warm:
        msg+=f" En üst pozitif örnek {min(warm)} hPa."
    if dry:
        msg+=" Alt seviyede sıcaklık ile çiy noktası farkı en az 5 °C. Buharlaşma ve soğuma mümkün."
    return {"mm":mm,"col":col,"warm":warm,"dry":dry,"text":msg}


def select(data,now):
    h=data["hourly"]
    blocks=[[] for _ in range(3)]
    now=now.astimezone(ZoneInfo(TZ))
    for i,v in enumerate(h["time"]):
        d=datetime.fromisoformat(v)
        d=d.replace(tzinfo=ZoneInfo(TZ)) if d.tzinfo is None else d.astimezone(ZoneInfo(TZ))
        lead=(d-now).total_seconds()/3600
        if not 0<lead<=72:
            continue
        r=profile(h,i)
        if r:
            blocks[ceil(lead/24)-1].append({**r,"t":d.isoformat(timespec="minutes"),
                "ad":label(d.date())+d.strftime(" %H.%M")})
    out=[]
    for k,block in enumerate(blocks):
        if block:
            peak=max(block,key=lambda r:r["mm"])
            out.append({**peak,"n":len(block),"block":k})
    if not out:
        raise FetchError("Yeterli GFS profili yok")
    return out


def _arsiv(now):
    """Aynı GFS alanları Open-Meteo'nun açık arşivinden (istek sınırı yok), API yanıtının biçiminde."""
    yer, ust = "ncep_gfs013", "ncep_gfs025"
    jobs = [(yer,"temperature_2m"),(yer,"relative_humidity_2m"),(yer,"precipitation"),(ust,"pressure_msl")]+[
        (ust,f"{k}_{p}hPa") for p in LEVELS for k in ("temperature","relative_humidity")]
    t0 = now.astimezone(timezone.utc).replace(minute=0,second=0,microsecond=0)
    raw = om.series(jobs,[MAIN_POINT],t0,t0+timedelta(hours=73))
    saat = np.arange(73)+t0.timestamp()/3600
    def al(job):
        t,a = raw[job]
        v = dict(zip(t.tolist(),a[0].tolist()))
        return np.array([v.get(h,np.nan) for h in saat],float)
    t,rh = al(jobs[0]),al(jobs[1])
    z = om.yuzey(yer,[MAIN_POINT])[0]                 # 2 m sıcaklığının ait olduğu zemin; basınç da oraya indirilir
    if z is None:
        raise FetchError("GFS zemin yüksekliği okunamadı")
    h = {"temperature_2m":t,"dew_point_2m":arsiv.dew_point(t,rh),"precipitation":al(jobs[2]),
         "surface_pressure":al(jobs[3])*(1-.0065*z/(t+.0065*z+273.15))**5.257}
    for p in LEVELS:
        a = al((ust,f"temperature_{p}hPa"))
        h |= {f"temperature_{p}hPa":a,f"dew_point_{p}hPa":arsiv.dew_point(a,al((ust,f"relative_humidity_{p}hPa")))}
    tz = ZoneInfo(TZ)
    return {"hourly":{"time":[datetime.fromtimestamp(s*3600,tz).isoformat() for s in saat],
                      **{k:np.round(v,2).tolist() for k,v in h.items()}}}


KAYNAK="İstanbul dikey profili (GFS)"
URL="https://api.open-meteo.com/v1/gfs"
ISTEK={"latitude":MAIN_POINT.lat,"longitude":MAIN_POINT.lon,"timezone":TZ,"forecast_days":4,"hourly":",".join(FIELDS)}


def load():
    now = now_local()
    try:
        r = select(_arsiv(now),now)
        k = om.kosu("ncep_gfs025")
        kaynak.yaz(KAYNAK,"güncel" if k["baslangic"] is None or now-k["baslangic"]<=timedelta(hours=30) else "eski",yer="Open-Meteo açık arşivi",**k,indirme=now,
                   gecerli=(now,now+timedelta(hours=72)),not_="" if k["baslangic"] else "Model başlangıcı okunamadı.")
        return r
    except FetchError:                                # arşiv okunamazsa kotalı API
        pass
    try:
        r = select(_api(now),now)
    except FetchError as e:
        kaynak.eksik(KAYNAK,"Open-Meteo",e)
        raise
    kaynak.yaz(KAYNAK,"güncel",yer="Open-Meteo API",indirme=net.bilgi(URL,ISTEK)["indirme"],gecerli=(now,now+timedelta(hours=72)),not_="Model başlangıcını kaynak bildirmiyor.")
    return r


def _api(now):
    d = dogrula.noktalar(fetch_json(URL,params=ISTEK,ttl=3600,timeout=20,max_stale=3*3600),[(MAIN_POINT.lat,MAIN_POINT.lon)],ad="GFS profili",degisken=FIELDS,tz=TZ,ilk=now.date())[0]
    dogrula.saatler(d["hourly"]["time"],"GFS profili")
    return d
