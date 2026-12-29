"""7B.1 • Deneme. Tek bir ist serisinde aynı koşunun sabit sıralı üyelerini sayar.
Üretimde kullanmadan önce kalıcı üye kimlikleri eklenmeli. Farklı kaynaklar bağlanmaz.
python yerel_7b.py DOSYA.girdi.json [YYYY-AA-GG YYYY-AA-GG]
"""
import json
from datetime import date, timedelta, datetime
from pathlib import Path
import sys

def say(ist, gunler, kesim):
    rows = [ist.get(d) for d in gunler]
    if not rows or any(not r for r in rows):
        return {"eksik": "Gün eksik, dönem kurulamıyor."}
    run = rows[0].get('kosu')
    if not run or any(r.get('kosu') != run for r in rows):
        return {"eksik": "Tek ve bilinen koşu yok."}
    t, c = datetime.fromisoformat(run), datetime.fromisoformat(kesim)
    if t.tzinfo is None or c.tzinfo is None or t > c:
        raise ValueError("Başlangıç veya kesim saati hatalı")
    n = rows[0]['n']
    if not 0 < n <= 4096 or any(r['n']!=n for r in rows):
        raise ValueError("Üye sayısı uyuşmuyor")
    mask = (1 << n)-1
    tam, kar, birikim, yagis = mask, 0, 0, 0
    for r in rows:
        valid, snow, acc, wet = [int(r[k],16) for k in ('gecerli','kar','birikme','yagis')]
        if not 1 <= r['saat'] <= 24 or (valid|snow|acc|wet)&~mask or acc&valid&~snow:
            raise ValueError("Saat veya üye verisi tutarsız")
        tam &= valid if r['saat']==24 else 0
        kar |= snow & valid
        birikim |= acc & valid
        yagis |= wet & valid
    # Dönem boyunca en az bir gün eşik aşımı. Kısmi gün olumsuz kanıt değildir.
    gruplar = {
        'kar_ve_birikim':birikim,
        'kar_birikim_esigi_alti':kar & ~birikim & tam,
        'kar_birikim_belirsiz':kar & ~birikim & ~tam,
        'kar_esigi_alti_merkez_yagisli':tam & ~kar & yagis,
        'iki_esik_de_alti':tam & ~kar & ~yagis,
        'kar_belirsiz':mask & ~tam & ~kar
    }
    counts = {k:v.bit_count() for k,v in gruplar.items()}
    if sum(counts.values()) != n:
        raise ValueError('Üye toplamı korunmadı')
    return dict(kosu=run, n=n, kar=kar.bit_count(), kar_esigi_alti=(tam & ~kar).bit_count(), **counts)

def incele(G, ilk=None, son=None):
    if not ilk and not son:
        ilk,son = G['pencere']['start'],G['pencere']['end']
    a,b=date.fromisoformat(ilk),date.fromisoformat(son)
    if not 0 <= (b-a).days < 35:
        raise ValueError('Tarih aralığı hatalı')
    gunler = [(a+timedelta(i)).isoformat() for i in range((b-a).days+1)]
    return {'kesim':G['kesim'],'donem':[ilk,son], 'modeller':{
        model:say(x['ist'],gunler,G['kesim']) for model,x in G['uyeler'].items() if x.get('ist')},
        'not':'Kayıtlı İstanbul serisi. Aynı seride üye sırası sabit varsayıldı. Sayılar olasılık veya bağımsız oy değildir.'}

if __name__ == '__main__':
    if len(sys.argv) not in (2,4):
        raise SystemExit(__doc__)
    print(json.dumps(incele(json.loads(Path(sys.argv[1]).read_text(encoding='utf8')),*sys.argv[2:]),ensure_ascii=False,indent=2))
