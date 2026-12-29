"""7I durum tanımları: ızgara, birim, zaman ve saklama. Ağ kullanmaz."""
from datetime import date

import numpy as np
import pytest

from havadrm.analysis import durum7i as d, fizik7g as f

ILA, ILO = np.arange(90, -90.1, -1.0), np.arange(0, 360, 1.0)


def _duz(la, lo):
    """Düzgün, yönü ayırt edilebilir küresel alan."""
    a, b = np.radians(np.asarray(la, float))[:, None], np.radians(np.asarray(lo, float))
    return 10 * np.sin(a) + 5 * np.cos(a) * np.cos(b) + 3 * np.cos(a) * np.sin(b)


def test_ara_deger_yonu_ve_boylam_cevrimi():
    for la, lo in ((d.WLA, d.WLO), (d.WLA[::-1], d.WLO)):
        r = d.ara(_duz(la, lo), la, lo, f.LA, f.LO)                      # hedef boylamları −90..130
        assert np.abs(r - _duz(f.LA, f.LO)).max() < .01
    r = d.ara(_duz([90, 60, 30], d.WLO), [90, 60, 30], d.WLO, [45, 20], [0])
    assert np.isfinite(r[0, 0]) and np.isnan(r[1, 0])                    # kapsam dışı uydurulmaz


def test_boylam_eksikse_reddedilir():
    with pytest.raises(ValueError):
        d.ara(np.zeros((3, 10)), [0, 1, 2], np.arange(10.), [1], [5])


def test_alan_indirme_ortalamayi_korur_ve_eksigi_doldurmaz():
    a = _duz(ILA, ILO)
    r = d.alan_indir(a, ILA, ILO, d.WLA, d.WLO)
    assert np.abs(r - _duz(d.WLA, d.WLO)).max() < .06                 # kutup satırı 1,5° dilimin ortalamasıdır
    assert np.allclose(d.alan_indir(np.full((181, 360), 7.), ILA, ILO, d.SLA, d.SLO), 7)
    a[:, 100:140] = np.nan
    r = d.alan_indir(a, ILA, ILO, d.SLA, d.SLO)
    assert np.isnan(r[:, 21:27]).all() and np.isfinite(r[:, :19]).all()
    b = np.where(np.arange(360) % 5 == 0, 3., np.nan) * np.ones((181, 1))  # hücrenin beşte biri dolu
    assert np.isnan(d.alan_indir(b, ILA, ILO, d.SLA, d.SLO)).all() and np.allclose(d.alan_indir(b, ILA, ILO, d.SLA, d.SLO, 0), 3)


def test_kutu_agirligi_ve_sifir_boylami():
    x = np.zeros((29, 144))
    x[:, d.NLO == 0] = 1
    assert d.kutu(x, ((40, 60), (355, 5))) == pytest.approx(.25)
    e = np.repeat(d.WLA[:, None], 240, 1)
    assert d.kutu(e, ((-5, 5), (0, 360)), d.WLA, d.WLO) == pytest.approx(0, abs=1e-9)
    assert d.kutu(e, ((0, 1.5), (190, 240)), d.WLA, d.WLO) == pytest.approx(.75, abs=.01)
    assert np.isnan(d.kutu(np.full((29, 144), np.nan), d.SIBIRYA))


def test_kara_maskesi_bilinen_yerler():
    k = d.kara()
    v = lambda la, lo: bool(k[int(round((90 - la) / 2.5)), int(round(lo % 360 / 2.5))])
    assert all(v(*p) for p in ((60, 100), (40, 32.5), (50, 10), (45, -100), (25, 5)))
    assert not any(v(*p) for p in ((40, -40), (35, 20), (0 + 25, -170), (42.5, 35), (75, -40)))      # okyanus, Akdeniz, Karadeniz, Grönland buzulu


def test_durum_birlestirir_ve_izgaradan_bagimsizdir():
    def G(la, lo):
        a = _duz(la, lo)[None].repeat(2, 0)
        sst = a.copy()
        sst[:, :, (np.asarray(lo) >= 60) & (np.asarray(lo) < 120)] = np.nan
        return {x: (a, la, lo) for x in ("z500", "u50", "tp", "kar")} | {"sst": (sst, la, lo)}
    A, B = d.durum(G(d.WLA, d.WLO)), d.durum(G(ILA, ILO))
    assert {k: v.shape for k, v in A.items()} == {"z500": (2, 29, 144), "u50eq": (2,), "u50_60": (2,), "tp": (2, 25, 89), "kar": (2, 29, 144), "sst": (2, 27, 72), "nino34": (2,)}
    for k in A:
        assert np.nanmax(np.abs(A[k] - B[k])) < .07, k
    assert A["u50_60"][0] == pytest.approx(10 * np.sin(np.radians(60)), abs=.01) and A["u50eq"][0] == pytest.approx(0, abs=.01)
    assert (np.isnan(A["kar"][0]) == ~d.kara()).all() and np.isnan(A["sst"][0][:, 13:23]).all()
    with pytest.raises(KeyError):
        d.durum({"bilinmeyen": (np.zeros((1, 121, 240)), d.WLA, d.WLO)})


def test_gunler_gelecegi_kullanmaz():
    b = d.bilinen(date(2026, 12, 29))
    assert b[0] == date(2026, 12, 22) and b[-1] == date(2026, 12, 28) and len(b) == 7
    assert d.mevsim(date(2015, 10, 1)) == 2016 and d.mevsim(date(2016, 5, 15)) == 2016
    assert list(d.kar_parca([2004, 2005, 2027])) == [0, 1, 1]


def test_gunluk_ortalama_ogleye_ortalanir():
    t = np.arange(5) * 6.
    assert d.gun_ort(t[:, None])[0] == pytest.approx(12) and t[:4].mean() == 9
    assert d.an00(np.array(12.), np.array(36.)) == 24


def test_pencere_saat_sifir_anlarina_ortalanir():
    x = (np.arange(60) + .5)[:, None]                                    # G gününün ortalaması = G,5 anındaki değer
    assert d.pencere00(x, 10, 8)[0] == pytest.approx(10 + 8 + 3)         # d = 8..14'ün ortası
    assert np.isnan(d.pencere00(x, 30, 29)).all() and np.isfinite(d.pencere00(x, 24, 29)).all() and np.isnan(d.pencere00(x, 0, 0)).all()


def test_endeks_isaretleri():
    x = np.zeros((29, 144))
    x[np.abs(d.NLA - 65) < 4] = -8
    x[np.abs(d.NLA - 35) < 4] = 4
    assert d.ao_kutu(x) == pytest.approx(12) and d.nao_kutu(x) == pytest.approx(12)      # alçak kutup, yüksek alt tropik: pozitif
    y = np.where((d.NLO > 100) & (d.NLO < 250), 5 * x, 0)                               # yalnız Büyük Okyanus: NAO görmez
    assert d.nao_kutu(y) == pytest.approx(0) and d.ao_kutu(y) > 1
    z = np.zeros((29, 144))
    for la, lo, i in d.PNA:
        z[int((90 - la) / 2.5), int(lo / 2.5)] = 100 * i
    assert d.pna_nokta(z) > 50


def test_yukleme_ve_izdusum_deseni_geri_verir():
    r = np.random.default_rng(1)
    s, P = r.normal(size=400), _duz(d.NLA, d.NLO)
    x = s[:, None, None] * P + r.normal(size=(400, 29, 144))
    x[5, 3, 3] = np.nan
    Y = d.yukleme(x[:300], s[:300])
    assert d.izdusum(Y, Y) == pytest.approx(1)
    assert np.corrcoef(d.izdusum(x[300:], Y), s[300:])[0, 1] > .99


def test_normal_mevsimi_ogrenir_eksigi_doldurmaz():
    g = np.concatenate([np.arange(f"{y}-10-01", f"{y + 1}-05-16", dtype="datetime64[D]") for y in range(1990, 2000)])
    t = 2 * np.pi * (g - g.astype("datetime64[Y]")).astype(int) / 365.25
    x = (5 + 3 * np.cos(t) - np.sin(2 * t))[:, None] * np.ones((1, 2))
    x[:, 1] = np.nan
    N = d.normal(d.normal_kur(g, x), g)
    assert np.abs(N[:, 0] - x[:, 0]).max() < .01 and np.isnan(N[:, 1]).all()


def test_saklama_gidis_donus(tmp_path):
    X = {"gun": np.array(["2020-01-01"]), "msl": np.array([[1036.42, np.nan]]), "z50": np.array([[20650., 18000.]]), "kar": np.array([[10., .0123]]), "sst": np.array([[-1.8, 31.2]]), "nino34": np.array([26.543], "f4")}
    np.savez_compressed(tmp_path / "a.npz", **{k: d.paketle(k, v) for k, v in X.items()})
    Y = d.oku(tmp_path / "a.npz")
    assert Y["gun"][0] == "2020-01-01" and np.isnan(Y["msl"][0, 1])
    for k, e in (("msl", .011), ("z50", .5), ("kar", .0002), ("sst", .006), ("nino34", 1e-5)):
        assert np.nanmax(np.abs(Y[k] - X[k])) <= e, k
    assert set(d.oku(tmp_path / "a.npz", ("msl",))) == {"msl"}
