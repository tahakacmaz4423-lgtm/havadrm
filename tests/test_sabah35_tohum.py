"""7I/7J tohumları: açma düzeni, sıkıştırma ve küçültülmüş dosyayı okuyan yerler. Ağ ve `.cache` gerekmez."""
import json

import numpy as np
import pytest

from havadrm.sabah35 import tohum, tohum7j as t


def test_sayi_gidis_donus():
    x = np.array([[1.234, -5.678, np.nan], [0, 32.0, -32.0]])
    q = t.birlestir(t.ayir(t.tam(x, .001), 1), 1)
    y = t.geri(q, .001)
    assert np.isnan(y[0, 2]) and np.nanmax(np.abs(y - x)) <= .0006
    with pytest.raises(ValueError):
        t.tam(np.array([33.0]), .001)


@pytest.fixture(scope="module")
def acik(tmp_path_factory):
    k, eski = tmp_path_factory.mktemp("bos"), tohum.MODUL
    tohum.MODUL = ("tohum7j",)
    ilk = tohum.ac(k)
    yield k, ilk
    tohum.MODUL = eski


def test_bos_makinede_acilir(acik):
    k, ilk = acik
    assert set(ilk.values()) == {"açıldı"} and set(tohum.ac(k).values()) == {"var"}
    assert sum((tohum.PAKET / x.dosya).stat().st_size for x in t.DOSYA) < 25e6
    with np.load(k / ".cache/7i_ufuk/senaryo_referans.npz") as z:
        assert z["say"].sum() == 343 and z["blok_gun"].shape == (len(z["gun"]), 35, 25, 89)
    with np.load(k / ".cache/7j/rejim_gefsr.npz") as z:
        assert z["var"].dtype == bool and z["var"].shape[:3] == (343, 11, 35) and z["ek_v"].shape[-1] == len(z["ek"])
    with np.load(k / ".cache/7j/rejim_era.npz") as z:
        assert z["var"].shape == (len(z["gun"]), len(z["tur"])) and 0 < z["var"].mean() < 1


def test_arastirma_dosyasina_dokunulmaz(acik, tmp_path):
    h = tmp_path / ".cache/7j/senaryo_gecmis.json"
    h.parent.mkdir(parents=True)
    h.write_text("{}")
    assert tohum.ac(tmp_path)["7j/senaryo_gecmis.json"] == "var" and h.read_text() == "{}"


def test_model_gecmisi_iki_bicimde_ayni(tmp_path, monkeypatch):
    """Koşu koşu dosya ile takvim günü toplamları aynı ortalamaları verir."""
    from araclar import canli_tohum7j as c, ufuk7i as a
    r, n = np.random.default_rng(1), 9
    (tmp_path / "7i_ufuk").mkdir()
    gun = np.array(["2001-12-20", "2001-12-27", "2002-12-20", "2003-12-20", "2003-12-27", "2004-01-05", "2005-01-05", "2005-07-01", "2006-01-12"], "M8[D]")
    t2 = r.integers(1, 900, (n, 35, 25, 89)).astype("u2")
    t2[:, 1] = 0
    X = {"blok_gun": r.integers(0, 12, (n, 35, 25, 89)).astype("u1"), "t2": t2, **{k: r.integers(0, 12, (n, len(a.REF_PEN), 25, 89)).astype("u1") for k in ("blok_per", "rez")}}
    yol = tmp_path / "7i_ufuk/senaryo_referans.npz"
    np.savez(yol, gun=gun.astype(str), pencere=np.array(a.REF_PEN), yagis=r.integers(0, 3000, (n, 25, 25, 89)).astype("u2"), yagis_puan=np.array("{}"), **X)
    monkeypatch.setattr(a, "REF", yol)
    tam_ = a.Ref(np.datetime64("2026-12-30"))
    c.referans(tmp_path, tmp_path / "p.npz")
    t._referans(tmp_path / "p.npz", tmp_path / "q.npz")
    monkeypatch.setattr(a, "REF", tmp_path / "q.npz")
    kucuk = a.Ref(np.datetime64("2026-12-30"))
    assert tam_.n == kucuk.n == 8
    for k, x in vars(tam_).items():
        if isinstance(x, np.ndarray) and x.dtype.kind == "f":
            assert np.allclose(x, getattr(kucuk, k), rtol=.02, atol=.05, equal_nan=True), k


def test_benzer_gunler_kis_sonunda_durur(tmp_path):
    from havadrm.analysis.ufuk7i_senaryo import IZ_LO
    g = np.r_[np.arange("2001-05-01", "2001-05-16", dtype="M8[D]"), np.arange("2001-10-01", "2001-12-01", dtype="M8[D]")]
    m, c = 25 * int(IZ_LO.sum()), np.arange(len(g))[:, None].astype("i2")
    np.savez(tmp_path / "b.npz", gun=g, **{f"{k}_{a}": v for a in ("z500", "t850", "msl") for k, v in (("c", c), ("v", np.ones((1, m), "f4")), ("adim", np.float32(2)), ("ist", c[:, 0].astype("f4")))})
    X, S = t.benzer_sapma(tmp_path / "b.npz", ["2001-05-10", "2001-10-02"])
    assert np.isfinite(S["t850"][0]).sum() == 5 and np.isfinite(S["t850"][1]).all()
    assert S["t850"][1, 0] == 16.5 and X["z500"][1, 0][..., IZ_LO].min() == 33 and np.isnan(X["z500"][1, 0][..., ~IZ_LO]).all()


def test_harita_normali_donem_farki_hazir(acik, tmp_path):
    from araclar import harita_iklim as h
    k, _ = acik
    F = h.donem_farki(k / ".cache/7i_ufuk/era")                           # arşiv klasörü yok: hazır kayıt
    assert set(F) == {"z500", "t850", "msl"} and all(x.shape == (5, 29, 144) and np.isfinite(x).all() for x in F.values())
