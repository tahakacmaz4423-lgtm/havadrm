"""Gönderilen kabul testleri (7B.1). yerel_7b.py ile aynı dizinde durur."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from yerel_7b import incele, say
import json
import pytest

C='2026-12-27T12:40+00:00'
K='2026-12-27T00:00+00:00'
def row(**kw):
    return dict(n=3,saat=24,kosu=K,gecerli='7',kar='0',birikme='0',yagis='0') | kw

def test_iki_gun_ayni_uye():
    x=say({'a':row(kar='1'),'b':row(kar='3',birikme='2',yagis='4')},['a','b'],C)
    assert (x['kar'],x['kar_ve_birikim'],x['kar_birikim_esigi_alti'],x['kar_esigi_alti_merkez_yagisli'])==(2,1,1,1)

def test_eksik_saat():
    x=say({'a':row(kar='3',birikme='1',saat=23)},['a'],C)
    assert (x['kar'],x['kar_birikim_belirsiz'],x['kar_belirsiz'],x['kar_esigi_alti'])==(2,1,1,0)

def test_gecersiz_oy():
    x=say({'a':row(kar='1',gecerli='6')},['a'],C)
    assert (x['kar'],x['kar_belirsiz'])==(0,1)

@pytest.mark.parametrize('r',[None,row(kosu=None),row(kosu='2026-12-26T00:00+00:00')])
def test_kapsam(r):
    assert 'eksik' in say({'a':row(),'b':r},['a','b'],C)

@pytest.mark.parametrize('r',[row(kosu='2027-01-01T00:00+00:00'),row(n=1),row(birikme='2'),row(saat=25)])
def test_hatali(r):
    with pytest.raises(ValueError):
        say({'a':r},['a'],C)

@pytest.mark.parametrize('klasor,ad,bas,son,hedef',[
    ('bugun','2026-12-27_1240Z','2027-01-08','2027-01-10',(32,77,44)),
    ('aralik','2026-12-27_0541Z','2027-01-07','2027-01-09',(14,67,0)),
    ('kasim','2026-11-26_0541Z','2026-12-02','2026-12-08',(41,40,0))])
def test_kayitli(klasor,ad,bas,son,hedef):
    G=json.loads((Path('ornek/gunluk35')/klasor/(ad+'.girdi.json')).read_text(encoding='utf8'))
    r=incele(G,bas,son)['modeller']
    assert tuple(sum(x[k] for x in r.values()) for k in ['kar','kar_esigi_alti','kar_belirsiz']) == hedef
