"""7B.4 • kayıtlı çiftler ve yapay sınır örnekleri."""
import base64
from pathlib import Path
import json
import pytest
from havadrm import gunluk35 as g
from havadrm.analysis import analiz35 as a, sentez35 as s, revizyon35 as r


@pytest.fixture(scope="module")
def cift():
    out = {}
    for ad in ("kasim","aralik"):
        d,y = [json.loads(f.read_bytes()) for f in sorted((Path(__file__).parents[1]/"ornek/gunluk35_cift"/ad).glob("*.girdi.json"))]
        out[ad] = a.analiz(y,a.analiz(d)["satir"] | {"revizyon35":r.sakla(d)})
    return out


def test_yerel_duyarlilik(cift):
    k = cift["kasim"]["gelisim"]["sentez35"]["gun_farki"]
    assert k["duyarli"] == ["catalca"] and k["gun"] == "2026-12-02"
    assert k["ifs_eksi_gefs_puan"] == 32.32 and k["haric_puan"]["catalca"] == 7.55
    assert [k["urunler"][x]["haric"]["catalca"] for x in s.URUN] == [2,7]
    o = cift["aralik"]["gelisim"]["sentez35"]["gun_farki"]
    assert o["duyarli"] == [] and o["gun"] == "2027-01-09"
    assert max(o["haric_puan"].values()) < -10
    assert [o["urunler"][x]["merkez_fizik"]["soguk_yagis"] for x in s.URUN] == [6,1]


def test_uzak_sinyal(cift):
    A = cift["aralik"]
    Z = A["gelisim"]["sentez35"]["pencereler"]
    assert len(Z) == 16 and Z[0]["tur"]=="inceleme" and "duzen" not in Z[0]
    assert Z[0]["bag"]["gefs16"]["ayri_kosu"]
    x = Z[-2]
    assert x["bag_aileleri"]==["NCEP"] and x["sessiz"]
    v = x["bag"]["gefs16"]
    assert (v["bagli"],v["ayni_gun_kar"],v["ayni_gun_birikim"]) == (13,7,3)
    assert Z[-1]["eksik"]["gefs16"]["gunler"]==["2027-01-30","2027-01-31"]
    assert not Z[-1]["yerel"] and not A["bildirim_uretir"]
    assert A["olasilik"]["deger"] is None and A["aktif_aday"]==0


def test_baglam_ayrimi(cift):
    for ad, beklenen in (("kasim",(8,4)),("aralik",(0,1))):
        L=cift[ad]["gelisim"]["revizyon35"]["izleme"]
        assert tuple(sum(1 for x in L if x["dun"] and x["bugun"] and x["zaman"]==k) for k in ("once","donem"))==beklenen


def test_uyeler_tekrar_toplanmaz():
    r=dict(n=3,no="0-2",saat=24,gecerli="7",kar="7",kosu="x",
           kar_yer=dict(merkez="1",catalca="7",sile="2",anadolu="0"))
    assert s.nokta(r)["haric"]==dict(catalca=2,merkez=3,sile=3,anadolu=3)


@pytest.mark.parametrize("ayar",[{"saat":23},{"gecerli":"3"},{"no":"2,2,3"},{"kar":"1"},{"kar_yer":{"merkez":"3"}}])
def test_kusurlu_nokta_karsilastirilmaz(ayar):
    r=dict(n=3,no="0-2",saat=24,gecerli="7",kar="7",kosu="x",
           kar_yer=dict(merkez="1",catalca="7",sile="2",anadolu="0"))
    assert s.nokta(r|ayar) is None


def test_sikistirilmis_kayit():
    x={"gun":"2026-12-27","uyeler":{"gefs16":{}}}
    z=base64.b64decode(g._sik(x)["z"])
    assert g._gevset(g._sik(x))==x
    for b in [z[:-2],z+b"extra",z+z]:
        with pytest.raises(ValueError):
            g._gevset({"z":base64.b64encode(b).decode()})


def test_buyuk_belge_yerelde_kalir(tmp_path):
    p=tmp_path/"gecmis.json"
    p.write_bytes(b"x"*(g.BELGE_SINIR+1))
    assert g.belge(tmp_path,{"hal":"boş"}) is None and p.exists()
