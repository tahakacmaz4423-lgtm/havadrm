"""4967cf2 için çevrimdışı tanı. Proje kökünden python /yol/prova_7a2.py ile çalıştır.
Gözlenen kusurları doğru sonuç olarak sabitlemez. Üretim kodunu veya verileri yazmaz."""
from datetime import datetime, timedelta, date
from pathlib import Path
import sys
import json
import numpy as np

sys.path.insert(0, str(Path.cwd()))
from havadrm import config
from havadrm.analysis import senaryo, snow, uyari

def dene(ad, saat_sayisi=25):
    t = datetime(2027,1,9)
    gun = t.date()
    zaman = [t + timedelta(hours=i) for i in range(saat_sayisi)]
    veri = {k: np.full((10,25),v,dtype=float) for k,v in
            [('temperature_2m',-2),('dew_point_2m',-3),('temperature_850hPa',-9),
             ('precipitation',0),('snowfall',0)]}
    if ad == 'eksik':
        veri['precipitation'][0,:] = np.nan
        veri['snowfall'][0,:] = np.nan
        veri['precipitation'][1:,12] = 2
        veri['snowfall'][1:,12] = 1.4
    elif ad == 'son_saat':
        veri['precipitation'][0,24] = 2
        veri['snowfall'][0,24] = 1.4
    elif ad == 'yalniz_gecersiz':
        veri['precipitation'][0,1] = np.nan
        veri['precipitation'][0,12] = 2
        veri['snowfall'][0,12] = 1.4
    d = {p.key:{'times':zaman,'data':{k:a[:,:saat_sayisi].copy() for k,a in veri.items()}} for p in config.POINTS}
    r = snow.model_daily(d,10).get(gun,{})
    m = senaryo.uyeler(d,10)
    s = senaryo.pay({'gfs':m},[gun]).get('gfs')
    print(ad, 'damga',saat_sayisi,'saat',r.get('saat'),'geçerli',r.get('members'),'günlük pay',r.get('p_snow'),'senaryo payı',s)
    return r.get("p_snow"),s

def iz():
    from tests.test_gunluk35 import olay, gun, BUGUN
    for k in (0,1):
        o=olay(12,iz=[[gun(-3),6,gun(12)],[gun(-1),8,gun(12)]],kacan=k)
        r=uyari.karar(o,date.fromisoformat(BUGUN))
        print('6 → 8, kacan',k,r['haller'],'haber',r['haber'],r['neden'])

def arsiv():
    for p in sorted(Path('ornek/gunluk35').glob('*/*.girdi.json')):
        G=json.loads(p.read_text(encoding='utf-8'))
        for gun,kosular in G['koken']['gefs16']['gun'].items():
            if len(kosular)>1 and gun>G['bugun']:
                n=G['urunler']['gefs16']['gun'].get(gun,{}).get('sira')
                print(p.name,gun,'koşu sayısı',len(kosular),'kayıtlı sıra',n)

if __name__=='__main__':
    print('Yapay kontroller. Günlük ve senaryo payları ham üye oranlarıdır.')
    for ad in ['kuru','eksik','yalniz_gecersiz','son_saat']:
        dene(ad)
    dene('son_saat',24)
    iz()
    print('Eski kayıtlı girdiler. Bu liste yalnız riskli sınırları gösterir, yeni motor hesabı değildir.')
    arsiv()
