"""Senaryo haritaları (7I): ağırlık, ortalama, temsilî üye, soğuk rezerv, yol, merkez ve fark bölgeleri. Ağ yok; motorun yayımladığı sayılarla karşılaştırma yalnız üye alanları diskteyse çalışır."""
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import fizik7g as f, harita_paket as hp, harita_senaryo as hs, senaryo7g as sn
from havadrm.sources import arsiv, ek7g, kismi

KOK = Path(__file__).parents[1]
K = {"bilgi": {"urun": {"gefs": {"uye": list(range(6)), "gun": []}, "ifs": {"uye": list(range(1, 7)), "gun": []}, "aifs": {"uye": list(range(6)), "gun": []}}}}
LA, LO = hs.LA[:, None], hs.LO[None]
canak = lambda la, lo, boy, km_=600.0: boy * np.exp(-(hs.km(la, lo, LA, LO) / km_) ** 2)


def test_harita_izgarasi_sozlesmedeki_k_ve_oburleri_ayni():
    la, lo = hp.dugum("k")
    assert ek7g._NOKTA["harita"] == tuple((float(a), float(o)) for a in la for o in lo) and ek7g.BICIM["harita"] == (len(la), len(lo)) == hs.HUCRE.shape
    assert np.array_equal(hs.LA, la) and np.array_equal(hs.LO, lo)
    assert len(ek7g._nokta("harita", 20.0)) == hs.GUNEY_SATIR * len(lo)
    assert "msl" not in ek7g.ALAN and ek7g.ALAN == ("z500", "t850", "u850", "v850", "u250", "v250")          # sektör basıncını yalnız senaryo haritası ister, 7G motoru istemez


@pytest.mark.parametrize("ad", ["aifs", "gefs"])
def test_harita_dugumleri_gercek_iletinin_basindan_ayni(ad):
    b = (KOK / f"ornek/kismi/{ad}_t850.grib2").read_bytes()
    p = ek7g._nokta("harita", 20.0)
    w = int(len(b) * ek7g.PAY["ge" if ad == "gefs" else "ec"]["t850", 20.0]) + 300
    assert np.array_equal(kismi.coz(b[:w], p), arsiv._decode(b, p))


def test_agirlik_motorunkiyle_ayni():
    r = np.random.default_rng(1)
    for L in (("gefs", "ifs", "aifs"), ("ifs", "aifs"), ("gefs", "aifs"), ("gefs",)):
        x = {ad: float(r.normal()) for ad in L}
        w = hs.agirlik(K, L)
        assert sum(w.values()) == pytest.approx(1) and sum(w[a] * x[a] for a in L) == pytest.approx(sn.denk(K, x))
    assert hs.agirlik(K, ("gefs", "ifs", "aifs")) == {"gefs": .5, "ifs": .25, "aifs": .25}


def test_ortalama_yalniz_senaryonun_uyelerinden():
    X = {ad: np.arange(6.0)[:, None, None, None] + k * np.ones((6, 2, 3, 3)) for ad, k in (("gefs", 0), ("ifs", 100), ("aifs", 200))}
    C = hs.bilesik(K, X, {"gefs": [0, 1], "ifs": [5], "aifs": []})
    assert C == pytest.approx(np.full((2, 3, 3), (.5 + 105) / 2))
    X["gefs"][1, 0, 0, 0] = np.nan
    assert np.isnan(hs.bilesik(K, X, {"gefs": [0, 1]})[0, 0, 0])            # eksik üye başkasıyla doldurulmaz


def test_temsil_ortalamaya_en_yakin_uye():
    r = np.random.default_rng(2)
    X = {ad: {a: r.normal(size=(6, 3, *hs.HUCRE.shape)) for a in hs.ALAN} for ad in ("gefs", "ifs")}
    sira = {"gefs": [0, 2], "ifs": [1, 3, 4]}
    C = {a: hs.bilesik(K, {ad: X[ad][a] for ad in X}, sira) for a in hs.ALAN}
    for a in hs.ALAN:
        X["ifs"][a][3] = C[a] + .1
        X["gefs"][a][5] = C[a]                                             # senaryoda olmayan üye seçilemez
    T = hs.temsil(X, sira, C, slice(0, 3))
    assert T[0][1:] == ("ifs", 3) and len(T) == 5 and T[0][0] < T[1][0]


def test_tasima_dogrusal_alanda_tam():
    la, lo = hp.dugum("c")
    x = hs.tasi(2 * la[:, None] - lo[None], la, lo)
    assert np.allclose(x, 2 * LA - LO)
    assert np.isnan(hs.tasi(np.ones((3, 3)), np.array([50., 48, 46]), np.array([10., 12, 14]))[0, 0])


def test_rezerv_yeri_alani_ve_yoklugu():
    s = np.where(hs.km(50, 36, LA, LO) <= 800, -8.0, 0.0) + np.where(hs.km(70, -80, LA, LO) <= 1500, -20.0, 0)
    r = hs.rezervler(s)[0]
    assert abs(r["la"] - 50) < .6 and abs(r["lo"] - 36) < .6 and r["min"] == -8 and r["alan"] == pytest.approx(np.pi * 800 ** 2, rel=.05) and not r["kenar"]
    assert hs.rezervler(np.full(s.shape, -4.2)) == [] == hs.rezervler(np.full(s.shape, np.nan))
    uzak = np.where(hs.km(70, -20, LA, LO) <= 600, -9.0, 0.0)
    assert hs.rezerv(np.stack([uzak, 0 * s, s])) == [None, None, r]          # devamı olmayan uzak alan sayılmaz
    assert [x is not None for x in hs.rezerv(np.stack([uzak, uzak]))] == [True, True]


def _akis(uv):
    B = K["bilgi"]["urun"]
    U = {ad: tuple(np.full((6, 6, len(f.LA), len(f.LO)), q, "float32") for q in uv) for ad in B}
    R = {ad: {"tur": {"karadeniz": B[ad]["uye"][:3], "yok": B[ad]["uye"][3:]}, "uye": {no: {"varis": 4 if i < 3 else None} for i, no in enumerate(B[ad]["uye"])}} for ad in B}
    return R, U


def test_yol_ruzgarin_geldigi_yone_gider():
    R, U = _akis((-5.0, -5.0))                                             # kuzeydoğudan
    y, neden = hs.yol(K, R, "karadeniz", U)
    assert neden == "" and y["uye"] == 9 and [p[0] for p in y["p"]] == [0, *hs.SAAT] and y["p"][0] == [0, 41.0, 29.0]
    assert y["p"][-1][1] == pytest.approx(41 + 5 * 48 * 3.6 / f.KM, abs=.05) and y["p"][-1][2] > 38
    assert [d[0] for d in y["dag"]] == [0, *hs.SAAT, *hs.SAAT[::-1]]


def test_yol_zarfi_ortancayi_sarar():
    R, U = _akis((-5.0, -8.0))
    for ad in U:
        U[ad][0][:] += np.linspace(-6, 6, 6)[:, None, None, None]
    y, _ = hs.yol(K, R, "karadeniz", U)
    n = len(hs.SAAT)
    for h in range(n):
        lo = sorted((y["dag"][h + 1][2], y["dag"][2 * n - h][2]))
        assert lo[0] < y["p"][h + 1][2] < lo[1]


def test_ulasmayan_senaryonun_yolu_yok():
    R, U = _akis((0.0, -5.0))
    y, neden = hs.yol(K, R, "yok", U)
    assert y is None and "ulaşmıyor" in neden
    R["gefs"]["tur"] = R["ifs"]["tur"] = R["aifs"]["tur"] = {"suruyor": [1]}
    for r in R.values():
        r["uye"][1]["varis"] = None
    assert hs.yol(K, R, "suruyor", U)[0] is None


def test_agirlikli_yuzdelik():
    x = np.array([3., 1, 2])
    assert hs.yuzdelik(x, np.ones(3), .5) == 2 and hs.yuzdelik(x, np.array([1., 10, 1]), .5) < 1.5


def test_merkezler_ve_uye_sayisi():
    P = lambda la, lo: 1015 + canak(la, lo, -25) + canak(45, 20, 15)
    U = [P(60, -20), P(62, -18), P(50, -40)]
    acik = np.zeros(hs.HUCRE.shape, bool)
    M = [hs.merkezler(x, acik) for x in U]
    C = hs.merkez_say(U[0], M, acik)
    assert [[60.0, -20.0, "A", 2, 3], [45.0, 20.0, "Y", 3, 3]] == [[*c[:2], *c[3:]] for c in sorted(C, key=lambda c: c[2])]
    assert [c[3] for c in hs.merkez_say(U[0], M, hs.km(60, -20, LA, LO) < 400)] == ["Y"]      # yüksek arazide merkez aranmaz


def test_fark_bolgeleri_uzak_belirgin_ve_adli():
    n = np.stack([canak(55, 40, 3.0) + canak(55, 60, 2.5) + canak(45, -40, -2.0) + canak(20, 20, 9.0), canak(40, 5, .8)])
    L = hs.bolgeler({"t850": 10 * n}, {"t850": n}, {"t850": n}, hs.LA, hs.LO, [24, 48], 1.0)
    assert [(b["la"], b["lo"], b["saat"]) for b in L] == [(55.0, 40.0, 24), (45.0, -40.0, 24)] and L[0]["ad"] == "Batı Rusya" and L[1]["fark"] == -20.0
    assert hs.ortak(np.array([2., 2, -3]), np.array([1., -1, -4])).tolist() == [1, 0, 3]


def test_dun_ile_ayni_dugumler():
    la, lo = hp.dugum("b")
    assert np.array_equal(f.LA, la) and np.array_equal(f.LO[:67], lo)


def test_arazi_depoda_ve_ag_istemez(monkeypatch):
    from araclar import harita_senaryo as ah
    monkeypatch.setattr(arsiv, "_get", None)
    x = ah.arazi()
    assert x.shape == ek7g.BICIM["harita"] and 4000 < x.max() < 6000 and x.min() > -100


def test_ikinci_calismada_kendiyle_karsilastirilmaz():
    """Aynı sabahın ikinci çalışmasında hafızanın sonunda bugünün kendisi durur."""
    K = {"bilgi": {"urun": {"ifs": {"kosu": "2026-12-30T12:00+00:00"}}}}
    H = {"hafta": [{"gun": "2026-12-30", "kosu": {"ifs": "1999-12-29T12:00+00:00"}}, {"gun": "2026-12-31", "kosu": {"ifs": "2026-12-30T12:00+00:00"}}]}
    from araclar import harita_senaryo as ah
    a = ("2026-12-31", {}, K, H, {"ifs": None}, [], [], None, "1", None)
    assert ah.degisim(*a)["dun"] == "2026-12-30"
    assert ah.degisim("2026-12-30", *a[1:])["dun"] is None



def test_yayimlanan_sayilar_tutuyor():
    """27 Aralık, 9 Ocak, İstanbul 850 hPa: senaryonun ürün ortalamaları."""
    from araclar import harita_senaryo as h
    if not (h.SEKTOR / "gefs_2026122600.npz").exists():
        pytest.skip("üye alanları diskte yok")
    A, D, *_ = h.motor("2026-12-27")
    R = sn.gruplar(D, *A["izlenen"]["pencere"])
    from datetime import datetime
    for ad, yok, balkan in (("gefs", 1.9, -7.9), ("ifs", 1.6, -4.1), ("aifs", .5, -5.6)):
        u = D["bilgi"]["urun"][ad]
        t = h.sektor(ad, datetime.fromisoformat(u["kosu"]), ("t850",))["t850"][:, u["gun"].index("2027-01-09")]
        for tur, x in (("yok", yok), ("balkan", balkan)):
            i = [u["uye"].index(no) for no in R[ad]["tur"][tur]]
            assert f.nokta(t[i].mean(0), *f.IST) == pytest.approx(x, abs=.06)
