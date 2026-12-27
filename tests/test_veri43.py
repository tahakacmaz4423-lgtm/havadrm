import gzip,json
from datetime import date,datetime,timedelta,timezone
import httpx
import numpy as np
import pytest
from havadrm import veri43 as v
from havadrm.sources import ek43 as e

T=datetime(2026,12,27,0,0,tzinfo=timezone.utc)
R='SEAS YR ANOM\nNDJ 2025 -0.50\nSON 2026 0.90\nOND 2026 1.50\n'
def q(level):
    return (str(level)+' mb zonal wind index - CORe\n ORIGINAL      DATA\n2026 '+
            '   1.00'*10+'   3.00-999.90\n2027'+'-999.90'*12+'\nANOMALY\n2026'+'  20.00'*12)

def api():
    h={'time':[(T+timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M') for i in range(73)]}
    for k in e.fields():
        value=1010 if k=='surface_pressure' else 270 if k.startswith('wind_direction') else 10 if k.startswith('wind_speed') else -10
        h[k]=[value]*73
    return dict(utc_offset_seconds=0,latitude=41.,longitude=29.,hourly=h,hourly_units=e.fields())

def test_roni():
    assert e.monthly(R,'roni',T)['value']==.9
    assert e.monthly(R,'roni',T.replace(month=2))['valid']=='2026-01-31'
    with pytest.raises(ValueError):
        e.monthly(R+'SON 2026 2.40','roni',T)

@pytest.mark.parametrize('lev',[30,50])
def test_qbo(lev):
    d=e.monthly(q(lev),'qbo'+str(lev),T)
    assert d['value']==3 and d['period']=='2026-11'
    with pytest.raises(ValueError):
        e.monthly(q(lev),'qbo'+str(80-lev),T)

def test_integral():
    pts=[(p,.01,10,0) for p in range(1000,299,-50)]
    x,y=e.integral(pts)
    assert abs(x-7000/9.80665)<1e-8 and y==0
    with pytest.raises(ValueError):
        e.integral(pts[:1]+pts[2:])
    assert e.integral([(p,.01,(p-650)/10,0) for p in range(1000,299,-50)])[0]==pytest.approx(0,abs=1e-10)

def test_ivt():
    r=e.ivt(api(),T)
    assert len(r['series'])==72 and r['series'][0]['towards']==90
    assert len(v.card('ivt',dict(read=T.isoformat(),data=r),T)['blocks'])==3
    a=api()
    a['hourly']['dew_point_850hPa'][4]=None
    r=e.ivt(a,T)
    result=v.card('ivt',dict(read=T.isoformat(),data=r),T)
    assert len(result['blocks'])==2 and result['state']=='kısmi'
    assert v.card('ivt',dict(read=T.isoformat(),data=r),T+timedelta(hours=7))['state']=='eski'

@pytest.mark.parametrize('bad',['unit','clock','gap','lat'])
def test_bad(bad):
    x=api()
    if bad=='unit':x['hourly_units']['wind_speed_850hPa']='km/h'
    if bad=='clock':x['utc_offset_seconds']=10800
    if bad=='gap':x['hourly']['time'][10]=x['hourly']['time'][11]
    if bad=='lat':x['latitude']=45
    with pytest.raises(ValueError):
        e.ivt(x,T)

def test_terrain():
    a=api()
    a['hourly']['surface_pressure']=[940]*73
    a['hourly']['wind_speed_950hPa']=[None]*73
    assert len(e.ivt(a,T)['series'])==72

def test_snow_classes():
    a=np.array(([4]*20+[2]*20+[1]*5+[3]*5)*3)
    lat=np.repeat([43.,48.,55.],50)
    lon=np.repeat([25.,34.,40.],50)
    assert all(v['pct']==50 for v in e.region_stats(a,lat,lon).values())
    with pytest.raises(ValueError):
        e.region_stats(a*0,lat,lon)

def test_ims_file(tmp_path):
    nc=pytest.importorskip('netCDF4')
    pj=pytest.importorskip('pyproj')
    path=tmp_path/'ims.nc'
    with nc.Dataset(path,'w') as ds:
        for k in ['x','y']:
            ds.createDimension(k,1024)
            ds.createVariable(k,'f8',(k,))[:]=(np.arange(1024)-511.5)*23684.997
        ds.createDimension('time',1)
        t=ds.createVariable('time','f8',('time',));t.units='seconds since 1970-01-01T00:00:00Z'
        t[:]=[T.timestamp()]
        crs=ds.createVariable('projection','i4')
        crs.crs_wkt=pj.CRS.from_epsg(3413).to_wkt()
        z=ds.createVariable('IMS_Surface_Values','i1',('time','y','x'))
        z.grid_mapping='projection'
        z[:]=4
    raw=gzip.compress(path.read_bytes())
    assert e.ims(raw,T)['regions']['Balkanlar']['pct']==100
    with pytest.raises(ValueError):e.ims(raw,T-timedelta(hours=1))
    # gerçek USNIC dosyası: an, gözlem penceresinin bitişi (20.00 UTC); kart o saati yazar
    with nc.Dataset(path,'a') as ds:
        ds.variables['time'][:]=[(T-timedelta(hours=4)).timestamp()]
        ds.time_coverage_end='2026-12-26T19:59:59Z'
    d=e.ims(path.read_bytes(),T)
    assert d['valid']=='2026-12-26T20:00:00+00:00'
    assert v.card('ims',dict(read=T.isoformat(),data=d),T)['text'].startswith('26.12.2026 20.00 UTC · Balkanlar %100')
    assert v.card('ims',dict(read=T.isoformat(),data=d),T+timedelta(hours=35))['state']=='tam'
    assert v.card('ims',dict(read=T.isoformat(),data=d),T+timedelta(hours=45))['state']=='eski'
    with nc.Dataset(path,'a') as ds:ds.time_coverage_end='2026-12-24T19:59:59Z'
    with pytest.raises(ValueError):e.ims(path.read_bytes(),T)
    with pytest.raises(ValueError,match='NetCDF değil'):e.ims(b'%PDF-1.7 baska urun',T)

def test_load(tmp_path):
    def get(k):
        return {'roni':R,'qbo30':q(30),'qbo50':q(50),'ivt':json.dumps(api())}[k].encode()
    obj=v.collect(T,{},get)
    file=tmp_path/'out.json'
    v.save(obj,file)
    cards=v.summary(v.load(file),T)
    assert [r['state'] for r in cards]==['tam','tam','tam','eksik','tam']+['eksik']*3
    assert all(not c['decision'] for c in cards)
    assert v.collect(T,obj,lambda k:1/0)['roni']==obj['roni']
    assert v.summary(obj,T+timedelta(days=90))[0]['state']=='eski'
    assert v.summary(obj,T-timedelta(seconds=1))[0]['state']=='eksik'

def test_historical(tmp_path,monkeypatch):
    monkeypatch.setattr(v,'FILE',tmp_path/'out.json')
    v.save({},v.FILE)
    out={'snow':{'p':.03},'history':{'p':.03}}
    monkeypatch.setenv('HAVADRM_SIMDI','2026-12-26T00:00:00Z')
    v.attach(out)
    assert out=={'snow':{'p':.03},'history':{'p':.03}}
    monkeypatch.delenv('HAVADRM_SIMDI')
    v.attach(out)
    assert len(out['snow']['atmosfer43'])==8 and out['snow']['p']==.03 and out['history']=={'p':.03}

@pytest.mark.parametrize('k',list(e.PATTERNS))
def test_patterns(k):
    src=f'Monthly Teleconnection Index: {e.PATTERNS[k]} Pattern\nYEAR MONTH INDEX\n2026 10 -0.25\n2026 11 1.12\n'
    assert e.monthly(src,k,T)['value']==1.12
    with pytest.raises(ValueError):e.monthly(src.replace(' 1.12','-99.90'),k,T)

def test_source_identity():
    src='Monthly Teleconnection Index: East Atlantic/ Western Russia Pattern\n2026 11 0.55\n'
    with pytest.raises(ValueError):e.monthly(src,'ea',T)

def test_gecici_hata_yeniden_denenir_kalici_hata_nedeniyle_yazilir(monkeypatch):
    monkeypatch.setattr(v.time,'sleep',lambda s:None)
    def durum(kod):
        r=httpx.Response(kod,request=httpx.Request('GET','https://x.test'))
        return httpx.HTTPStatusError('x',request=r.request,response=r)
    def dizi(*olay):
        L=list(olay);n=[]
        def get(k):
            n.append(k);x=L.pop(0)
            if isinstance(x,Exception):raise x
            return x
        return get,n
    get,n=dizi(durum(503),httpx.ConnectError('x'),R.encode())
    assert v.one('roni',T,{},get)['data']['value']==.9 and len(n)==3
    for exc,ad,kac in [(durum(404),'HTTP 404',1),(httpx.ProxyError('gizli adres'),'ProxyError',1),(durum(503),'HTTP 503',3)]:
        get,n=dizi(*[exc]*3)
        assert v.one('roni',T,{},get)=={'error':ad} and len(n)==kac
    assert v.one('roni',T,{},lambda k:b'bozuk')=={'error':'ValueError: RONI başlığı'}

def test_kart_yazisi_turkce():
    d=lambda s,k:v.card(k,dict(read=T.isoformat(),data=e.monthly(s,k,T)),T)['text']
    assert d(R,'roni').startswith('Eylül–Kasım 2026 · +0,90 °C')
    assert v.donem('roni',date(2027,1,31))=='Kasım 2026–Ocak 2027' and v.donem('roni',date(2026,12,31))=='Ekim–Aralık 2026'
    src='Monthly Teleconnection Index: Scandinavia Pattern\n2026 11 -0.79\n'
    assert d(src,'scand').startswith('Kasım 2026 · −0,79 σ')
