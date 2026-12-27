"""7B.2 • Kayıtlı ve yapay örneklerde kapı ve kapsam kuralları."""
import json
from pathlib import Path
import pytest
from havadrm.analysis import analiz35 as a, gelisim as g

KOK = Path(__file__).parents[1] / 'ornek/gunluk35'
DOSYALAR=sorted(KOK.glob('*/*.girdi.json'))


@pytest.mark.parametrize('dosya',DOSYALAR,ids=lambda f:f.stem)
def test_yollar_ayrik(dosya):
    A=a.analiz(json.loads(dosya.read_text(encoding="utf8")))['gelisim']
    for pencere in A['ana']+A['dilimler']:
        for r in pencere['bag'].values():
            if r['neden']:
                assert 'gecis_yollari' not in r
                continue
            Y=r['gecis_yollari']
            assert sum(x['n'] for x in Y.values()) == r['gecis']['bagli']
            assert sum(x['ayni_gun_kar'] for x in Y.values()) == r['bagli_kar']['ayni_gun']
            for x in Y.values():
                assert x['ayni_gun_birikim'] <= x['ayni_gun_kar']
                assert x['ayni_gun_kar'] + x['kar_esigi_alti'] + x['kar_belirsiz'] == x['n']


def test_iki_kapi_tek_uye():
    m={'gun':{'d':{'tam_hedef':{2},'kar':{1},'birikme':set()}}}
    y=g._yollar({'balkan':{1,2,3},'kirim':{1}},{'d':{'nw':{1,2,3},'ne':{1}}},m,{1,2,3})
    assert y['iki_kapi']['n']==y['iki_kapi']['ayni_gun_kar']==1
    assert y['iki_kapi']['birikim_belirsiz']==1
    assert y['balkan']['kar_belirsiz']==y['balkan']['kar_esigi_alti']==1
    assert y['kirim']['n']==0


def test_eksik_birikim_ve_ayri_kosu():
    G=json.loads(next((KOK/'bugun').glob('*.girdi.json')).read_text(encoding='utf8'))
    A=a.analiz(G)['gelisim']
    assert any('AIFS tüm üyeler belirsiz (51)' in x for x in A['ayrinti'])          # 7B.4'ten beri telefon özetinde değil, ayrıntıda
    assert A['senaryolar'][0]['sonraki_olcum']['bilinmiyor']['aifs']==51
    x=A['ana'][0]
    assert x['bag']['gefs16']['kosu']!=x['modeller']['gefs16']['kosu']
    assert all('gefs16' not in s['gelisim'] for s in A['senaryolar'])
    assert x['toplam']['kar']==32 and x['toplam']['kar_belirsiz']==44
