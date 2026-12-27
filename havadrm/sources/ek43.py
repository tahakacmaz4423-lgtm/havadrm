"""İstanbul için deneysel gösterge okuyucuları. Kar puanına yazmaz."""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
import gzip
from math import cos,sin,radians,hypot,atan2,degrees,exp,isfinite
import re
from zoneinfo import ZoneInfo
from ..config import TZ, MAIN_POINT

UTC = timezone.utc
CPC = 'https://www.cpc.ncep.noaa.gov/data/indices/'
URLS = dict(roni=CPC+'RONI.ascii.txt', qbo30=CPC+'qbo.u30.index',
            qbo50=CPC+'qbo.u50.index', ims='https://usicecenter.gov/File/DownloadCurrent?pId=231',
            ivt='https://api.open-meteo.com/v1/gfs')
PATTERNS={'scand':'Scandinavia','eawr':'East Atlantic/ Western Russia','ea':'East Atlantic'}
URLS.update({k:f'https://ftp.cpc.ncep.noaa.gov/wd52dg/data/indices/{k}_index.tim' for k in PATTERNS})
SEASONS='DJF JFM FMA MAM AMJ MJJ JJA JAS ASO SON OND NDJ'.split()
LEVELS=(1000,975,950,925,900,875,850,825,800,775,750,725,700,650,600,550,500,450,400,350,300)
BOXES={'Balkanlar':(42,46,21,28),'Karadeniz kuzeyi':(46,50,29,37),'Batı Rusya':(52,58,32,45)}
def check(test,msg):
    if not test:
        raise ValueError(msg)

def lastday(y,m):
    return date(y,m,monthrange(y,m)[1])

def monthly(text,key,now):
    rows={}
    if key in PATTERNS:
        header=''.join(text.splitlines()[0].lower().split())
        check(header==('monthlyteleconnectionindex:'+PATTERNS[key].lower().replace(' ','')+'pattern'),'CPC desen adı')
        for line in text.splitlines():
            if not re.match(r'^\s*\d{4}',line):
                continue
            match=re.fullmatch(r'\s*(\d{4})\s+(\d{1,2})\s*([+-]?\d+\.\d+)\s*',line)
            check(match is not None,'CPC desen satırı')
            y,m,val=match.groups()
            d=lastday(int(y),int(m))
            if d<now.date():
                check(d not in rows,'CPC tekrar')
                rows[d]=float(val)
        check(bool(rows),'CPC ay yok')
        end=max(rows)
        check(abs(rows[end])<10,'CPC son ay eksik veya tanımsız')
        return dict(valid=end.isoformat(),period=str(end)[:7],value=rows[end],unit='σ',
                    family='CPC teleconnections',source='NOAA CPC',run=None)
    if key=='roni':
        check('SEAS YR ANOM' in ' '.join(text.split()),'RONI başlığı')
        for line in text.splitlines():
            x=line.split()
            if not x or x[0] not in SEASONS:
                continue
            check(len(x)==3,'RONI sütunları')
            year=int(x[1])
            m=SEASONS.index(x[0])+1
            end=lastday(year+int(m==12),m%12+1)
            value=float(x[2])
            if end<now.date() and value not in (-99.9,-999.9,-999.0,-99.99):
                check(isfinite(value) and abs(value)<10 and end not in rows,'RONI aralık/tekrar')
                rows[end]=(value,f'{x[0]} {year}')
    else:
        check(key in ('qbo30','qbo50'),'QBO seviyesi')
        first=text.upper().split('ANOMALY')[0]
        check(key[-2:]+' MB ZONAL WIND' in ' '.join(first.split()) and
              re.search(r'ORIGINAL\s+DATA',first),'QBO orijinal tablo/seviye')
        for line in first.splitlines():
            line=line.strip()
            if not re.match(r'^\d{4}',line):
                continue
            year=int(line[:4])
            # CPC sabit genişlikli. Aralık boşken “14.57-999.90” mümkün.
            vals=re.findall(r'[+-]?\d+\.\d{2}',line[4:])
            check(len(vals)==12 and ''.join(vals)==''.join(line[4:].split()),'QBO aylık satır')
            for m,v in enumerate(vals,1):
                end=lastday(year,m)
                value=float(v)
                if end<now.date() and value not in (-999.9,-999.0,-99.9):
                    check(isfinite(value) and abs(value)<80 and end not in rows,'QBO aralık/tekrar')
                    rows[end]=(value,f'{year}-{m:02d}')
    check(bool(rows),'Tamamlanmış dönem yok')
    d=max(rows)
    v,label=rows[d]
    unit='°C' if key=='roni' else 'm/s'
    return dict(valid=d.isoformat(),period=label,value=v,unit=unit,source='NOAA CPC',
                family='ERSST' if key=='roni' else 'CPC QBO',run=None)

def fields():
    out={'surface_pressure':'hPa','dew_point_2m':'°C','wind_speed_10m':'m/s','wind_direction_10m':'°'}
    for lev in LEVELS:
        for var,unit in [('dew_point','°C'),('wind_speed','m/s'),('wind_direction','°')]:
            out[f'{var}_{lev}hPa']=unit
    return out

def request():
    return dict(latitude=MAIN_POINT.lat,longitude=MAIN_POINT.lon,timezone='UTC',
                hourly=','.join(fields()),wind_speed_unit='ms',forecast_days=4)

def integral(rows):
    """Basınç yüksekten düşüğe. (hPa, kg/kg, doğuya m/s, kuzeye m/s)."""
    check(len(rows)>=2 and rows[-1][0]==300 and 800<=rows[0][0]<=1070,'IVT sınır')
    x=y=0.
    for p,q,u,v in rows:
        check(all(isfinite(z) for z in (p,q,u,v)) and 0<=q<=.06 and hypot(u,v)<200,'IVT fiziksel sınır')
    for (p,q,u,v),(p1,q1,u1,v1) in zip(rows,rows[1:]):
        check(0<p-p1<=70,'IVT seviye aralığı')
        w=(p-p1)*100/(2*9.80665)
        x+=w*(q*u+q1*u1)
        y+=w*(q*v+q1*v1)
    return x,y

def vector(p,td,speed,wd):
    check(-120<=td<=45 and 0<=speed<200 and 0<=wd<=360,'IVT girdi sınırı')
    e=6.112*exp(17.67*td/(td+243.5))
    q=.622*e/(p-.378*e)
    return p,q,-speed*sin(radians(wd)),-speed*cos(radians(wd))

def ivt(data,now):
    check(data['utc_offset_seconds']==0 and abs(data['latitude']-MAIN_POINT.lat)<.6
          and abs(data['longitude']-MAIN_POINT.lon)<.6,'GFS koordinatı veya UTC')
    h=data['hourly']
    units=data['hourly_units']
    times=[datetime.fromisoformat(t) for t in h['time']]
    check(times and all(t.tzinfo is None and t.minute==t.second==0 for t in times)
          and all(b-a==timedelta(hours=1) for a,b in zip(times,times[1:])),'GFS saat sırası')
    for key,unit in fields().items():
        check(units[key]==unit and len(h[key])==len(times),'GFS birim veya sütun')
    series=[]
    for i,t in enumerate(times):
        utc=t.replace(tzinfo=UTC)
        if not now<utc<=now+timedelta(hours=72):
            continue
        def read(key):
            z=h[key][i]
            check(type(z) in (int,float) and isfinite(z),'Eksik IVT değeri')
            return z
        try:
            sp=read('surface_pressure')
            rows=[vector(sp,read('dew_point_2m'),read('wind_speed_10m'),read('wind_direction_10m'))]
            rows.extend(vector(p,read(f'dew_point_{p}hPa'),read(f'wind_speed_{p}hPa'),
                               read(f'wind_direction_{p}hPa')) for p in LEVELS if p<sp)
            u,v=integral(rows)
        except ValueError:
            continue
        val=hypot(u,v)
        series.append(dict(time=utc.isoformat(),value=round(val,1),east=round(u,1),
                           north=round(v,1),towards=round(degrees(atan2(u,v)))%360 if val>=1 else None))
    check(series,'Eksiksiz IVT profili yok')
    return dict(source='Open-Meteo GFS',family='NCEP GFS',run=None,unit='kg m⁻¹ s⁻¹',series=series,
                lat=data['latitude'],lon=data['longitude'])

def region_stats(a,lat,lon):
    import numpy as np
    check(a.shape==lat.shape==lon.shape,'IMS ızgara')
    out={}
    for name,(s,n,w,e) in BOXES.items():
        ix=(lat>=s)&(lat<n)&(lon>=w)&(lon<e)
        v=a[ix]
        check(len(v)>=25 and np.isin(v,[1,2,3,4]).mean()>=.95,'IMS kapsama')
        land=int(np.isin(v,[2,4]).sum())
        check(land>=20,'IMS kara sayısı')
        snow=int((v==4).sum())
        out[name]=dict(land=land,snow=snow,pct=round(100*snow/land,1))
    return out

def ims(raw,now):
    """USNIC 24 km. Kara hücresi payı. Alan ağırlıklı km² hesabı yapılmaz."""
    import numpy as np
    import netCDF4 as nc
    from pyproj import CRS,Transformer
    import io
    size=32*1024**2
    if raw[:2]==b'\x1f\x8b':
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            raw=f.read(size+1)
    check(len(raw)<=size and raw.startswith((b'CDF',b'\x89HDF')),'IMS dosyası NetCDF değil')
    with nc.Dataset('ims.nc',memory=raw) as ds:
        v=ds.variables
        time=v['time']
        check(time.size==1 and str(time.units).lower().startswith('seconds since 1970-01-01'),'IMS zaman')
        epoch=float(np.asarray(time[:]).item())
        stamp=datetime.fromtimestamp(epoch,UTC)
        # Gerçek dosyada an 00 UTC değil, gözlem penceresinin bitişidir (ör. 20.00 UTC). Saat varsayılmaz, pencereyle karşılaştırılır.
        check(stamp<=now and stamp.minute==stamp.second==0,'IMS geçerlilik')
        son=getattr(ds,'time_coverage_end',None)
        if son:
            fark=stamp-datetime.fromisoformat(son.replace('Z','+00:00'))
            check(timedelta(0)<=fark<=timedelta(hours=24),'IMS geçerlilik ve gözlem penceresi')
        z=v['IMS_Surface_Values']
        check(tuple(z.dimensions[-2:])==('y','x') and z.shape[-2:]==(1024,1024)
              and z.size==1024**2,'IMS boyut veya yön')
        a=np.ma.asarray(z[:]).astype(float).filled(np.nan).squeeze()
        pr=v[getattr(z,'grid_mapping','projection')]
        attrs={k:pr.getncattr(k) for k in pr.ncattrs()}
        wkt=attrs.get('crs_wkt') or attrs.get('spatial_ref')
        crs=CRS.from_wkt(wkt) if wkt else CRS.from_cf(attrs)
        check(crs.is_projected and crs.axis_info[0].unit_conversion_factor==1,'IMS projeksiyon')
        x,y=[np.asarray(v[k][:],dtype=float) for k in ('x','y')]
        for axis in (x,y):
            diff=np.diff(axis)
            check(np.all((diff>23000)&(diff<25000)) or np.all((diff< -23000)&(diff> -25000)),'IMS hücre aralığı')
        lon,lat=Transformer.from_crs(crs,4326,always_xy=True).transform(*np.meshgrid(x,y))
        regions=region_stats(a,lat,lon)
    return dict(source='USNIC IMS 24 km',family='IMS',valid=stamp.isoformat(),
                unit='% kara hücresi',regions=regions,run=None)
