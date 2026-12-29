"""7J denetimi: kilit, ortak sınama işlevleri, ayrışmanın toplamı, 7I sayılarının yeniden üretimi. Alanlar yapaydır; arşiv isteyen iki sınama arşiv yoksa atlanır."""
import json
from pathlib import Path

import numpy as np
import pytest

from araclar import denetim7j as d, sinama7i as s7
from havadrm.analysis import fizik7g as f, ufuk7i as u

KOK = Path(__file__).parents[1]
P = ("s15", "h4", "h5")


@pytest.fixture(scope="module")
def yapay(tmp_path_factory):
    """Taban, başvuru dosyaları ve kilit yolları geçici klasörde; 2007–2020, kışta 6 haftalık koşu."""
    k, m = tmp_path_factory.mktemp("j"), pytest.MonkeyPatch()
    (k / "ogren").mkdir()
    m.setattr(s7, "OZ", k / "ogren")
    s7.taban("b")
    for a in ("KIYAS", "IST_DOSYA", "KILIT", "KAYIT"):
        m.setattr(d, a, k / getattr(d, a).name)
    rng = np.random.default_rng(1)
    D = np.concatenate([np.datetime64(f"{y - 1}-12-03") + np.arange(0, 42, 7).astype("m8[D]") for y in range(2007, 2021)])
    K, n, ol = u.kis(D), len(D), np.linspace(3, .1, s7.R)
    X = {"D": D.astype(str), "kis": K, "pencere": np.array(d.PEN)}
    for a in u.ALAN:
        y = (rng.standard_normal((n, len(d.PEN), s7.R)) * ol).astype("f4")
        g = lambda q: (q * y + (rng.standard_normal(y.shape) * ol).astype("f4") * .5).astype("f4")
        X |= {f"gercek_{a}": y} | {f"{q}_{a}": g(.3) for q in d.MOTOR}
    np.savez(d.KIYAS, **X)
    y = rng.standard_normal((n, len(d.PEN)))
    np.savez(d.IST_DOSYA, D=D.astype(str), kis=K, pencere=np.array(d.PEN), gercek=y, esik=np.broadcast_to([-.43, .43], (*y.shape, 2)), **{q: y[..., None] * .5 + rng.standard_normal((*y.shape, 11)) for q in ("ham", "duzeltilmis", "eski")})
    yield {"D": D, "K": K, "rng": rng}
    m.undo()


def test_kilitli_kislar_kilitsiz_acilmaz(yapay):
    X = {"a": {"t850": np.zeros((len(yapay["D"]), 1, s7.R), "f4")}}
    for is_ in (lambda: d.kiyas_oku(d.TUM), lambda: d.kiyas_oku((2020,)), lambda: d.degerlendir(X, yapay["D"], ("h4",), kislar=(2013, 2014)), lambda: d.uclu_degerlendir({}, yapay["D"], P, kislar=d.KILITLI)):
        with pytest.raises(d.Kilitli):
            is_()
    assert set(d.kiyas_oku()["kis"]) == set(range(2007, 2014))            # verilmezse yalnız geliştirme kışları
    d.KILIT.write_text("{}")
    with pytest.raises(d.Kilitli):
        d.kiyas_oku(d.TUM)
    d.KILIT.write_text(json.dumps({"zaman": "2026-12-29T00:00Z"}))
    try:
        assert set(d.kiyas_oku(d.TUM)["kis"]) == set(d.TUM)
        d.degerlendir(X, yapay["D"], ("h4",), kislar=d.KILITLI, bolgeler=("harita",), tekrar=50)
        L = [json.loads(x) for x in d.KAYIT.read_text().splitlines()]
        assert [q["is"] for q in L] == ["kiyas_oku", "degerlendir"] and L[1]["aday"] == ["a"] and L[1]["kis"] == list(d.KILITLI)
    finally:
        d.KILIT.unlink()


def test_tam_aralik_butun_orneklemelerdir():
    S, n = d.ornekler(4)
    assert n.sum() == 4 ** 4 and len(S) == 35 and (S.sum(1) == 4).all() and d.ornekler(7)[1].sum() == 7 ** 7
    rng = np.random.default_rng(0)
    K, T, olc = np.repeat([1, 2, 3, 4], 5), rng.standard_normal((20, 2)) ** 2, lambda q: q[..., 0] / q[..., 1]
    B = np.stack([T[K == k].sum(0) for k in (1, 2, 3, 4)])
    i = np.stack(np.meshgrid(*[range(4)] * 4), -1).reshape(-1, 4)
    assert np.allclose(d.tam_aralik(T, K, olc), np.percentile(olc(B[i].sum(1)), (5, 95))) and d.ucle(T, K, olc) == d.ucle(T, K, olc, tekrar=1)      # rastgelelik yok


@pytest.mark.skipif(not (KOK / ".cache/7i_ufuk/ogren/durum/2014.pkl").exists(), reason="arşiv yok")
def test_nao_canlidaki_gunlerle(monkeypatch, request):
    import pickle
    monkeypatch.setattr(s7, "OZ", KOK / ".cache/7i_ufuk/ogren")          # `yapay` düzeneği yolu değiştirmiş olabilir
    d._nao_sapma.cache_clear()
    request.addfinalizer(d._nao_sapma.cache_clear)
    r = pickle.loads((KOK / ".cache/7i_ufuk/ogren/durum/2014.pkl").read_bytes())
    o = r["dog"]["yalniz_nao"]
    assert np.abs(d.nao_kaynagi(r, 1) - o).max() < 1e-2                   # D−1 ile 7I'nın kaydı
    assert .02 < np.sqrt(((d.nao_kaynagi(r) - o) ** 2).mean() / (o ** 2).mean()) < .3


def test_olculer_bilinen_adaylarda(yapay):
    Q = d.kiyas_oku()
    j = [Q["pencere"].index(p) for p in P]
    A = {"kusursuz": {"t850": Q["gercek"]["t850"][:, j]}, "sifir": {"t850": 0 * Q["gercek"]["t850"][:, j]}, "eski": {"t850": Q["tahmin"]["eski"]["t850"][:, j]}}
    L = d.degerlendir(A, Q["D"], P, tekrar=200)
    assert len(L) == 3 * 3 * 3
    for q in L:
        assert q["kis"] == [2007, 2013] and q["kis_sayisi"] == 7 and q["kosu"] == 42 and q["vade"] == list(u.PENCERE[q["pencere"]])
        if q["aday"] == "kusursuz":
            assert q["mse"] == [100, 100, 100] and q["acc"][0] == pytest.approx(1, abs=1e-3)
        if q["aday"] == "sifir":
            assert q["mse"][0] == pytest.approx(0, abs=.01) and q["fark"]["klim"][0] == pytest.approx(0, abs=.01)
        if q["aday"] == "eski":
            assert q["fark"]["eski"] == [0, 0, 0] and q["acc_farki"]["eski"] == [0, 0, 0] and q["fark"]["klim"] == q["mse"]
            assert q["mse"][1] <= q["mse"][0] <= q["mse"][2]


def test_alan_ve_katsayi_ayni_sonuc_ve_satir_kurallari(yapay):
    Q = d.kiyas_oku()
    x = Q["tahmin"]["duzeltilmis"]["z500"][:, :1]
    p, ters = Q["pencere"][:1], slice(None, None, -1)
    a = d.degerlendir({"k": {"z500": x}}, Q["D"], p, tekrar=100)
    b = d.degerlendir({"k": {"z500": d.alana(x)[ters]}}, Q["D"][ters], p, tekrar=100)      # satır sırası önemsiz, günle eşlenir
    for q, r in zip(a, b):
        assert q["mse"] == pytest.approx(r["mse"], abs=.02) and q["fark"]["ham"] == pytest.approx(r["fark"]["ham"], abs=.02)
    with pytest.raises(ValueError, match="başvuru koşusu yok"):
        d.degerlendir({"k": {"z500": x[1:]}}, Q["D"][1:], p)
    r = d.degerlendir({"k": {"z500": x[1:]}}, Q["D"][1:], p, tekrar=50, eksik=True)[0]
    assert r["kosu"] == 41 and r["eksik"] == 1
    y = x.copy()
    y[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="eksik değer"):
        d.degerlendir({"k": {"z500": y}}, Q["D"], p)


def test_istanbul_bolge_ve_etkin_kosu(yapay):
    x = yapay["rng"].standard_normal((len(f.LA), len(f.LO)))
    assert d.bolge_agirligi("istanbul") @ x.ravel() == pytest.approx(f.nokta(x, *f.IST))
    assert all(d.bolge_agirligi(b).sum() == pytest.approx(1) for b in d.BOLGELER)
    D = np.datetime64("2010-12-01") + np.arange(0, 28, 3).astype("m8[D]")
    assert d.etkin(D, "h4") == 4 and d.etkin(D[::3], "h4") == 4           # 7 günlük pencere: 0, 9, 18, 27


def test_uclu_puan(yapay):
    e, y = np.array([[-.4, .4]]), np.array([1.0])
    assert d.rps(np.array([[0, 0, 1.0]]), y, e)[0] == 0 and d.rps(np.array([[1.0, 0, 0]]), y, e)[0] == 2
    x = yapay["rng"].standard_normal((20000, 5))                          # adil puan: az üyeli kusursuz havuz klimatolojiden kötü görünmez
    g = yapay["rng"].standard_normal(20000)
    E = np.broadcast_to([-.4307, .4307], (20000, 2))
    F = d.uclu(x, E)
    k = d.rps(np.full((20000, 3), 1 / 3), g, E).mean()
    assert d.rps(F, g, E, 5).mean() == pytest.approx(k, abs=.006) and d.rps(F, g, E).mean() > k + .05
    Q = d._ist_oku(d.GELISTIRME)
    q = d.uclu_degerlendir({"klim": np.full((len(Q["D"]), len(P), 3), 1 / 3)}, Q["D"], P, tekrar=50)[0]
    assert q["rpss"] == [0, 0, 0] and q["eskiye_gore"][0] < 0


def test_sonumsuz_motor_ogrenileni_degistirmez():
    L = u.yukle()
    k = L.V["C_gefs_t850"].copy()
    M = d._sonumsuz(L)
    assert np.array_equal(L.V["C_gefs_t850"], k) and M.V is not L.V and np.allclose(M.V["kaynak_pay"].sum(-1), 1)
    X = np.random.default_rng(2).standard_normal((8, *d.BIC)).astype("f4")
    assert np.allclose(M.birlestir("t850", "h4", {"gefs": X})["orta"], X.mean(0), atol=2e-3)


# --- üretilmiş dosya ----------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def J():
    return json.loads(d.CIKTI.read_text(encoding="utf-8"))


def test_dosya_yedi_i_sayilarini_yeniden_uretir(J):
    A = json.loads(u.PUAN.read_text(encoding="utf-8"))["arsiv"]["gefsr"]
    say = 0
    for q in J["kiyas"]:
        if q["bolge"] == "harita" and q["kis"] == [2007, 2020]:
            assert q["kosu"] == A["n"]
            for k, o in (("ham", "ham"), ("duzeltilmis", "kaymasiz"), ("sonumlu", "model"), ("eski_7i", "birlesim")):
                z = A[o][q["alan"]][q["pencere"]]
                assert q[k]["mse"] == pytest.approx([100 * x for x in z["mse"]], abs=.02) and q[k]["acc0"] == pytest.approx(z["acc"], abs=.002)
                say += 1
        if q["bolge"] == "harita" and q["alan"] != "t850":                # NAO yalnız 850 hPa'da açıktır: girdi düzeltmesi öbürlerini değiştirmez
            assert q["eski"]["mse"] == q["eski_7i"]["mse"]
    assert say == 3 * 6 * 4 and any(q["eski"]["mse"] != q["eski_7i"]["mse"] for q in J["kiyas"])
    for q in J["kiyas"]:                                                  # adımlar toplanır: kayma + sönüm + endeks = eski − ham
        c = q["katki"]
        assert c["kayma"][0] + c["sonum"][0] + c["endeks"][0] == pytest.approx(c["hepsi"][0], abs=.03) and c["hepsi"][0] == pytest.approx(q["eski"]["mse"][0] - q["ham"]["mse"][0], abs=.03)


def test_dosya_ayrisma_ve_pay(J):
    assert set(J["canli"]) == set(d.GUN)
    for g, c in J["canli"].items():
        for q in c["ayrisma"]:
            assert sum(x["deger"] for x in q["satir"]) == pytest.approx(q["toplam"], abs=.004)
            if q["bolge"] != "istanbul":
                assert sum(x["haritadaki_pay"] for x in q["satir"]) == pytest.approx(1, abs=.004)
        for w in c["agirlik"].values():
            assert w["gefs_pay"] == pytest.approx(np.mean([a["pay"]["gefs"] for a in w["alan"].values()]), abs=1e-3)
        K = {q["kimlik"]: q for q in c["girdi"]}
        assert {k for k, q in K.items() if not q["kullaniliyor"]} == {"z500", "yakin", "t850", "msl", "vorteks", "jet", "blokaj", "basinc", "sst", "kar", "ao", "pna", "mjo", "enso", "qbo", "benzerler", "ec46", "gefs_u250", "gefs_yagis", "dil"}
        assert K["ifs"]["harita_degisimi"]["s17"]["z500"]["harita"] == 0 < K["ifs"]["harita_degisimi"]["g10"]["z500"]["harita"] and K["gefs"]["harita_degisimi"]["s17"]["t850"] is None
    w = J["canli"]["2026-12-29"]["agirlik"]["s17"]
    assert w["gefs_pay"] == pytest.approx(.976, abs=5e-4) and "—" not in json.dumps(J, ensure_ascii=False)


@pytest.mark.skipif(not (KOK / ".cache/7i_ufuk/canli/2026-12-29/gefs_20261228.npz").exists(), reason="canlı girdi arşivi yok")
def test_ayrisma_canli_motorla_ayni():
    C = d.Canli("2026-12-29")
    R = C.H.tahmin("s17", C.p)
    for a in u.ALAN:
        x = C.ayristir("s17", a)
        assert np.allclose(x["orta"], R["orta"][a], atol=1e-4) and np.allclose(sum(x["parca"].values()), x["harita"], atol=1e-3)
        assert np.allclose(x["harita"], R["orta"][a] + C.iklim(a, "s17"), atol=1e-4)
