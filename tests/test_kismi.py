"""GRIB iletisinin başından okuma: eccodes'un bütün iletiden verdiğiyle bit bit aynı mı, yetmeyen parça ve yanlış ileti ne olur. Ağ yok."""
from datetime import datetime, timezone
from pathlib import Path

import eccodes
import numpy as np
import pytest

from havadrm.sources import arsiv, ek7g, kismi

O = Path(__file__).parents[1] / "ornek/kismi"
SEKTOR, DUNYA = ek7g._nokta("sektor", 30.0), ek7g._nokta("dunya", 15.0)


def uret(paket: str, bit: int, tohum: int, **ek) -> bytes:
    h = eccodes.codes_grib_new_from_samples("regular_ll_pl_grib2")
    for k, v in ({"productDefinitionTemplateNumber": 1, "Ni": 144, "Nj": 73, "latitudeOfFirstGridPointInDegrees": 90, "latitudeOfLastGridPointInDegrees": -90, "longitudeOfFirstGridPointInDegrees": 0, "longitudeOfLastGridPointInDegrees": 357.5,
                  "iDirectionIncrementInDegrees": 2.5, "jDirectionIncrementInDegrees": 2.5, "shortName": "t", "level": 850, "number": 7, "dataDate": 20261229, "stepRange": "24", "packingType": paket, "bitsPerValue": bit} | ek).items():
        eccodes.codes_set(h, k, v)
    eccodes.codes_set_values(h, (np.random.default_rng(tohum).normal(size=(73, 144)).cumsum(1) + 280).ravel())
    b = eccodes.codes_get_message(h)
    eccodes.codes_release(h)
    return b


@pytest.mark.parametrize("ad", ["aifs", "gefs"])
@pytest.mark.parametrize("nokta", [SEKTOR, DUNYA])
def test_gercek_iletinin_basi_butunuyle_ayni(ad, nokta):
    b = (O / f"{ad}_t850.grib2").read_bytes()
    tam = arsiv._decode(b, nokta)
    assert np.array_equal(kismi.coz(b, nokta), tam) and 200 < tam.min() < tam.max() < 320
    pay = ek7g.PAY["ge" if ad == "gefs" else "ec"]["t850", 30.0 if nokta is SEKTOR else 15.0]
    assert np.array_equal(kismi.coz(b[:int(len(b) * pay) + 300], nokta), tam)
    for p in (0, 3, 60, 180, 1000, int(len(b) * .15)):                    # yetmeyen parça değer uydurmaz
        with pytest.raises((kismi.Kisa, kismi.Tam)):
            kismi.coz(b[:p], nokta) if p > 8 else kismi.coz(b[:p] + b"\0" * 9, nokta)


@pytest.mark.parametrize("paket", ["grid_ccsds", "grid_complex_spatial_differencing"])
@pytest.mark.parametrize("bit", [8, 12, 16, 20])
def test_uretilmis_iletiler_ayni(paket, bit):
    for t in range(3):
        b = uret(paket, bit, t)
        assert np.array_equal(kismi.coz(b, DUNYA), arsiv._decode(b, DUNYA))


def test_butun_ileti_de_alan_ve_duzeyini_soyler():
    k = {"kosu": datetime(2026, 12, 29, tzinfo=timezone.utc), "saat": 24, "uye": 7, "alan": (0, 0, 0), "duzey": 85000}
    assert arsiv._decode(uret("grid_simple", 16, 1, dataTime=0), SEKTOR, "K", k).shape == (len(SEKTOR),)
    for ek in ({"level": 500}, {"shortName": "u"}):
        with pytest.raises(ValueError):
            arsiv._decode(uret("grid_simple", 16, 1, dataTime=0, **ek), SEKTOR, None, k)


def test_taninmayan_paketleme_butun_iletiyi_ister():
    with pytest.raises(kismi.Tam):
        kismi.coz(uret("grid_simple", 16, 1), SEKTOR)


def test_baska_kosu_uye_saat_ya_da_alan_reddedilir():
    b = uret("grid_ccsds", 16, 1, dataTime=0)
    k = {"kosu": datetime(2026, 12, 29, tzinfo=timezone.utc), "saat": 24, "uye": 7, "alan": (0, 0, 0), "duzey": 85000}
    assert kismi.kimlik(b) == k and kismi.coz(b, SEKTOR, k).shape == (len(SEKTOR),)
    for a, x in (("kosu", datetime(2026, 12, 28, tzinfo=timezone.utc)), ("saat", 48), ("uye", 8), ("alan", (0, 3, 5)), ("duzey", 50000)):
        with pytest.raises(ValueError, match="istenen ileti"):
            kismi.coz(b, SEKTOR, k | {a: x})


class Yanit:
    def __init__(self, b):
        self.content, self.text = b, b.decode("utf-8", "replace")


def test_getir_parca_yetmezse_kalani_ister_yanlis_iletiyi_almaz(monkeypatch):
    b, istek = (O / "aifs_t850.grib2").read_bytes(), []
    k = kismi.kimlik(b)
    monkeypatch.setattr(arsiv, "_get", lambda u, r=None, head=False, bitis=None: istek.append(r) or Yanit(b[r[0]:r[1]]))
    tam = arsiv._decode(b, SEKTOR)
    for w, n in ((int(len(b) * .36), 1), (int(len(b) * .1), 2)):
        istek.clear()
        L = ek7g.getir(("u", 0, w, [(0, w, len(b), ("t850", "sektor", k["uye"], k["saat"]))], "aifs", k["kosu"]))
        assert len(istek) == n and np.array_equal(L[0][1], tam) and L[-1] == ("#", n, w if n == 1 else len(b), len(b))
    L = ek7g.getir(("u", 0, len(b), [(0, len(b), len(b), ("t850", "sektor", k["uye"] + 1, k["saat"]))], "aifs", k["kosu"]))
    assert [x[0] for x in L] == ["#"]


def test_onbellek_yalniz_tamam_olani_saklar(tmp_path, monkeypatch):
    """Aynı koşu ikinci kez inmez; üyesi eksik adım saklanmaz, yeniden istenir; başka koşu eskisini okumaz."""
    monkeypatch.setattr(ek7g.net, "CACHE_DIR", tmp_path)
    gorev, eksik = [], {48}

    def paralel(ex, fn, T, *_):
        if fn is ek7g.dizin:
            return [("#", 1, 10)] + [([t[2], 0, 5, [(0, 5, 9, (a, z, m, t[5]))]] + [t[0], t[1]]) for t in T for a, z in t[3].items() for m in range(51)]
        gorev.append(len(T))
        return [(p[3], np.full(len(ek7g._nokta(p[3][1], 30.0)), 1.0, "float32")) for t in T for p in t[3] if not (p[3][3] in eksik and p[3][2] == 4)] + [("#", len(T), 5 * len(T), 9 * len(T))]
    monkeypatch.setattr(arsiv, "_parallel", paralel)
    monkeypatch.setattr(ek7g, "adres", lambda ad, run, s, m=0: [f"{run:%d%H}-{s}"])
    r = datetime(2026, 12, 29, tzinfo=timezone.utc)
    ist = {s: {"t850": "sektor"} for s in (24, 48)}
    A, o = ek7g.indir("aifs", r, ist, None)
    assert o["onbellek"] == 0 and o["alan"] == 101 and o["beklenen"] == 102 and np.isnan(A["t850", 48][4]).all()
    eksik.clear()
    B, o = ek7g.indir("aifs", r, ist, None)
    assert o["onbellek"] == 51 and o["alan"] == 51 and np.array_equal(A["t850", 24], B["t850", 24], equal_nan=True) and np.isfinite(B["t850", 48][4]).any()
    assert ek7g.indir("aifs", r, ist, None)[1]["istek"] == 0
    assert ek7g.indir("aifs", r.replace(hour=6), ist, None)[1]["onbellek"] == 0


def test_yarim_dizin_asil_adi_almaz(tmp_path, monkeypatch):
    """Disk dolarsa yarım dizin "tamam" sanılmaz; geçici dosya da kalmaz."""
    from pathlib import Path as P

    def yarim(self, s, **k):
        self.write_bytes(s.encode()[:40])
        raise OSError("disk dolu")
    monkeypatch.setattr(P, "write_text", yarim)
    arsiv._dizin_sakla(str(tmp_path), "http://x/y", '{"param": "t", "levelist": "850"}\n' * 9, True)
    assert not list(tmp_path.iterdir())


def test_onbellek_gecici_adi_sureclere_ayridir(tmp_path, monkeypatch):
    monkeypatch.setattr(ek7g.net, "CACHE_DIR", tmp_path)
    ad, asil = [], np.save
    monkeypatch.setattr(ek7g.np, "save", lambda p, x: ad.append(p.name) or asil(p, x))
    monkeypatch.setattr(arsiv, "_parallel", lambda ex, fn, T, *_: [["u", 0, 5, [], "aifs", None]] if fn is ek7g.dizin else [(("t850", "sektor", i, 24), np.ones(5, "float32")) for i in range(51)])
    r = datetime(2026, 12, 29, tzinfo=timezone.utc)
    ek7g.indir("aifs", r, {24: {"t850": "sektor"}}, None, sakla=False)
    assert not ad and not (tmp_path / "ek7g").exists()
    ek7g.indir("aifs", r, {24: {"t850": "sektor"}}, None)
    import os
    assert ad == [f"yarim_{os.getpid()}.npy"] and [p.name for p in (tmp_path / "ek7g/aifs_2026122900").iterdir()] == ["t850_sektor30_24.npy"]


def test_dizin_sabahin_sakladigini_okur(tmp_path, monkeypatch):
    satir = '{"param": "t", "levelist": "850", "type": "pf", "number": "3", "_offset": 100, "_length": 200000}\n{"param": "t", "levelist": "500", "type": "pf", "number": "3", "_offset": 0, "_length": 100}\n'
    istek = []
    monkeypatch.setattr(arsiv, "_get", lambda u, *a, **k: istek.append(u) or Yanit(satir.encode()))
    r = datetime(2026, 12, 29, tzinfo=timezone.utc)
    g = ("ifs", r, "http://x/y", {"t850": "sektor"}, 0, 24)
    a = ek7g.dizin(g, str(tmp_path))
    p = arsiv.dizin_dosyasi(str(tmp_path), "http://x/y")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(satir, encoding="utf-8")
    b = ek7g.dizin(g, str(tmp_path))
    assert len(istek) == 1 and a[0][1] == 1 and b[0] == ("#", 0, 0) and a[1:] == b[1:]
    assert b[1][0].endswith(".grib2") and b[1][3][0][3] == ("t850", "sektor", 3, 24) and b[1][3][0][1] < b[1][3][0][2] == 200000
