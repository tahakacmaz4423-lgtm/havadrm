"""Düzeltmeden sonra geçmesi beklenen sözleşmeler. Bu dosyayı prova_7a2.py ile aynı dizinde tut."""
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prova_7a2 as denetim
from tests.test_gunluk35 import olay, gun, BUGUN
from datetime import date

@pytest.mark.parametrize("ad,hedef",[("kuru",0),("eksik",1),("yalniz_gecersiz",0),("son_saat",.1)])
def test_ayni_gecerli_uyeler(ad,hedef):
    gunluk,senaryo=denetim.dene(ad)
    assert gunluk == pytest.approx(hedef)
    assert senaryo == pytest.approx(gunluk)

def test_eslesme_belirsizse_yon_ve_haber_yok():
    o=olay(12,iz=[[gun(-3),6,gun(12)],[gun(-1),8,gun(12)]],kacan=1)
    u=denetim.uyari
    r=u.karar(o,date.fromisoformat(BUGUN))
    assert not r['haber']
    assert not {u.ZAYIF,u.GUCLU}.intersection(r['haller'])

def test_eslesmis_kontrol():
    o=olay(12,iz=[[gun(-3),6,gun(12)],[gun(-1),8,gun(12)]],kacan=0)
    u=denetim.uyari
    r=u.karar(o,date.fromisoformat(BUGUN))
    assert r['haber'] and u.ZAYIF not in r['haller']
