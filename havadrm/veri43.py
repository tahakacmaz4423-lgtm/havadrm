"""python -m havadrm.veri43  •  Yalnız sunucuda ve kar raporundan önce."""
import json, os, tempfile, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone,date
from pathlib import Path
from zoneinfo import ZoneInfo
import httpx
from . import kaynak,net
from .config import CACHE_DIR,TZ
from .sources import ek43 as e

UTC=timezone.utc
NAMES={'roni':'ENSO · RONI','qbo30':'QBO · 30 hPa','qbo50':'QBO · 50 hPa',
       'ims':'Bölgesel kar örtüsü','ivt':'İstanbul · Nem taşınımı'}
NAMES.update(scand='SCAND · İskandinavya',eawr='EA/WR · Doğu Atlantik ve Batı Rusya',ea='EA · Doğu Atlantik')
FILE=CACHE_DIR/'atmosfer43.json'
TTL={'roni':24,'qbo30':24,'qbo50':24,'ims':6,'ivt':3}
TTL.update({k:24 for k in e.PATTERNS})
def instant(text):
    t=datetime.fromisoformat(text)
    e.check(t.tzinfo is not None,'Zaman dilimi yok')
    return t.astimezone(UTC)

YAYIN={}                       # gösterge → sunucunun bildirdiği yayımlanma anı; bildirmiyorsa None

def download(key):
    # Kotası az önce dolan sunucuya (IVT ile saatlik tahmin aynı adresi kullanır) yeniden sorulmaz.
    e.check(not net.kota_dolu(httpx.URL(e.URLS[key]).host),'İstek sınırı dolu')
    params=e.request() if key=='ivt' else None
    cap=10*1024**2 if key=='ims' else 2*1024**2
    with httpx.Client(timeout=15,follow_redirects=True,max_redirects=3) as c:
        with c.stream('GET',e.URLS[key],params=params) as r:
            if r.status_code==429:
                r.read()
                net.kota_yaz(r.url.host,net._neden(r) or 'istek sınırı')
            r.raise_for_status()
            YAYIN[key]=net._zaman(r)
            e.check(r.url.scheme=='https','HTTPS gerekli')
            result=bytearray()
            for chunk in r.iter_bytes(65536):
                e.check(len(result)+len(chunk)<=cap,'Yanıt boyutu')
                result.extend(chunk)
    return bytes(result)

def gecici(exc):
    """Yeniden denemeye değer: bağlantı, zaman aşımı ve sunucu hatası. 4xx ve biçim hatası tekrarlanmaz."""
    if isinstance(exc,httpx.HTTPStatusError):
        return exc.response.status_code>=500
    return isinstance(exc,httpx.TransportError) and not isinstance(exc,httpx.ProxyError)

def hata(exc):
    """Kayda giren neden: yalnız bizim yazdığımız metin veya hata türü, uzak yanıtın içeriği değil."""
    if isinstance(exc,httpx.HTTPStatusError):
        return f'HTTP {exc.response.status_code}'
    return f'ValueError: {exc}' if type(exc) is ValueError else type(exc).__name__

def indir(fetch,key,bekle=2):
    for i in range(3):
        try:
            return fetch(key)
        except Exception as exc:
            if i==2 or not gecici(exc):
                raise
            time.sleep(bekle*(i+1))

def parse(key,b,now):
    if key=='ims':
        return e.ims(b,now)
    if key=='ivt':
        return e.ivt(json.loads(b),now)
    return e.monthly(b.decode('utf-8-sig'),key,now)

def one(k,now,old,fetch):
    prev=old.get(k,{})
    try:
        if 'data' in prev and not prev.get('error'):
            age=now-instant(prev['read'])
            if timedelta(0)<=age<timedelta(hours=TTL[k]):
                return prev
        b=indir(fetch,k)
        obj=parse(k,b,now)
        return {'read':now.isoformat(),'data':obj,'published':YAYIN.get(k)}
    except Exception as exc:
        # Hata hiçbir zaman eski kaydı yeni bir tarih ile yayımlamaz.
        return {'error':hata(exc)}

def load(path):
    try:
        data=json.loads(Path(path).read_text(encoding='utf8'))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}

def collect(now,old,fetch=download):
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(NAMES,pool.map(lambda k:one(k,now,old,fetch),NAMES)))

def save(data,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        tmp=Path(f.name)
        json.dump(data,f,ensure_ascii=False,allow_nan=False)
    tmp.replace(path)

def card(k,item,now):
    base=dict(key=k,name=NAMES[k],url=e.URLS[k],decision=False)
    if not item.get('data'):
        return dict(base,state='eksik',text='Veri yok. Bu gösterge kullanılmadı.',error=item.get('error','not_loaded'))
    d=item['data']
    ts=instant(item['read'])
    age=now-ts
    e.check(age>=timedelta(0),'Gelecekten kayıt')
    base.update(read=ts.isoformat(),published=item.get('published'),source=d['source'],family=d['family'],run=d['run'])
    old=age>timedelta(hours={'ivt':6,'ims':36}.get(k,72))
    if k=='ivt':
        hours=[r for r in d['series'] if now<instant(r['time'])<=now+timedelta(hours=72)]
        if old or not hours:
            return dict(base,state='eski',text='Yeni GFS profili bekleniyor.')
        blocks=[]
        for i in range(3):
            start=now+timedelta(hours=i*24)
            h=[r for r in hours if start<instant(r['time'])<=start+timedelta(hours=24)]
            if len(h)==24:
                blocks.append(dict(start=h[0]['time'],end=h[-1]['time'],peak=max(h,key=lambda r:r['value'])))
        if not blocks:
            return dict(base,state='eksik',text='Tam 24 saatlik IVT aralığı yok.')
        def label(b):
            p=b['peak']
            local=instant(p['time']).astimezone(ZoneInfo(TZ))
            deg=p['towards']
            direction='' if deg is None else ' · '+str(deg)+'° yönüne'
            return f"{local:%d.%m %H.%M} · {p['value']:.0f} {d['unit']}"+direction
        return dict(base,state='tam' if len(blocks)==3 else 'kısmi',blocks=blocks,unit=d['unit'],
                    text='Tam 24 saatlik aralıkların en yüksek değerleri, İstanbul saati. '+
                         ' / '.join(map(label,blocks))+'. Akışın gittiği yön kuzeyden saat yönünde ölçülür. Model başlangıcı bilinmiyor.')
    if k=='ims':
        valid=instant(d['valid'])
        e.check(valid<=ts,'IMS gelecekte')
        old=old or now-valid>timedelta(hours=48)
        text=f'{valid:%d.%m.%Y %H.%M} UTC · '+', '.join(f"{n} %{r['pct']:g}".replace('.',',') for n,r in d['regions'].items())
        text+='. Karla kaplı kara hücrelerinin payı. Kar kalınlığı ölçülmez.'
    else:
        valid=date.fromisoformat(d['valid'])
        e.check(valid<ts.date(),'Açık ay')
        old=old or (now.date()-valid).days>62
        text=f"{donem(k,valid)} · {d['value']:+.2f} {d['unit']}".replace('.',',').replace('-','−')
        if k in e.PATTERNS:
            text+=' · Aylık atmosfer deseni, 1981–2010 referansı.'
        elif k=='roni':
            text+=' · Üç aylık göreli Niño 3.4 sapması.'
        else:
            text+=' · '+('Batılı' if d['value']>0 else 'Doğulu' if d['value']<0 else 'Sıfır')+' ekvator rüzgârı.'
    if old:
        return dict(base,state='eski',valid=d['valid'],text='Eski dönem. Yeni veri bekleniyor.')
    return dict(base,state='tam',text=text,values=d)

AYLAR='Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık'.split()

def donem(k,valid):
    """Okunur dönem: CPC'nin "SON 2026" kısaltması Türkçede "son 2026" diye okunuyor."""
    ay=AYLAR[valid.month-1]
    if k!='roni':
        return f'{ay} {valid.year}'
    ilk=AYLAR[(valid.month-3)%12]
    return f'{ilk}{"" if valid.month>2 else " "+str(valid.year-1)}–{ay} {valid.year}'

def summary(data,now):
    out=[]
    for k in NAMES:
        try:
            out.append(card(k,data.get(k,{}),now))
        except (TypeError,ValueError,KeyError,AttributeError,IndexError,OverflowError):
            out.append(card(k,{'error':'invalid'},now))
    return out

def attach(out):
    if os.getenv('HAVADRM_SIMDI') or not FILE.exists():
        return
    A=summary(load(FILE),datetime.now(UTC))
    out['snow']['atmosfer43']=A
    durum(A)

def durum(cards):
    """Sekiz gösterge de öteki kaynaklarla aynı durum listesine yazılır."""
    cevir={'tam':'güncel','kısmi':'kısmi','eski':'eski','eksik':'eksik'}
    for c in cards:
        B=c.get('blocks') or []
        son=B[-1]['end'] if B else (c.get('values') or c).get('valid')
        kaynak.yaz(c['name'],cevir[c['state']],yer=c.get('source') or httpx.URL(c['url']).host,yayin=c.get('published'),indirme=c.get('read'),
                   gecerli=(B[0]['start'] if B else None,son),not_='Neden: '+c['error'] if c.get('error') else
                   'Model başlangıcını kaynak bildirmiyor.' if c['key']=='ivt' else 'Gözlem ya da analiz; model başlangıcı yok.')

def main():
    if os.getenv('HAVADRM_SIMDI'):
        raise SystemExit('Tarihsel provada güncel veri çağrısı kapalı.')
    now=datetime.now(UTC)
    data=collect(now,load(FILE))
    save(data,FILE)
    cards=summary(data,now)
    print(json.dumps(cards,ensure_ascii=False,indent=2,allow_nan=False))
    if '--strict' in sys.argv and any(c['state']!='tam' for c in cards):
        raise SystemExit(2)

if __name__=='__main__':
    main()
