"""7I öğrenen çekirdek: sızıntısızlık (sonraki kışlar sınanan kışı değiştiremez), benzer seçimi, sönüm, birleştirme, üye ayarı, öğrenilmiş dosyanın kullanımı. Alanlar yapaydır; ağ ve arşiv yok."""
import re
from pathlib import Path

import numpy as np
import pytest

from araclar import sinama7i as s
from havadrm.analysis import fizik7g as f, ufuk7i as u

KOK = Path(__file__).parents[1]
r_ = 45                                                                   # yapay taban boyu


def _yumusak(rng, n, r, a=.9):
    e = rng.standard_normal((n, r)).astype("f4") * np.linspace(3, .5, r, dtype="f4")
    for i in range(1, n):
        e[i] = a * e[i - 1] + np.sqrt(1 - a * a) * e[i]
    return e


@pytest.fixture(scope="module")
def yapay():
    """Sapmalar sözlüğü: 2000–2010 kışları, `sapmalar` çıktısının biçiminde."""
    rng = np.random.default_rng(1)
    g = np.concatenate([np.arange(np.datetime64(f"{y - 1}-10-01"), np.datetime64(f"{y}-05-16")) for y in range(2000, 2011)])
    A = {"gun": g, "kis": u.kis(g)}
    for k in {k for al, _ in s.BLOK.values() for k in al} | {f"c_{a}" for a in u.ALAN}:
        A[k] = _yumusak(rng, len(g), r_)
    for k in {k for _, se in s.BLOK.values() for k in se}:
        A[k] = _yumusak(rng, len(g), 1)[:, 0]
    return A


def _boz(A, w):
    """Sonraki kışların her şeyi, sınanan kışın ise durumda kullanılmayan hedef alanları değişir."""
    B = {k: v.copy() for k, v in A.items()}
    for k, v in B.items():
        if k not in ("gun", "kis"):
            v[A["kis"] > w] = v[A["kis"] > w] * -7 + 100
    for k in ("c_t850", "c_msl"):
        B[k][A["kis"] == w] = 55
    return B


def _durum(A, w):
    kume = {k: s.KUME[k] for k in ("hepsi", "yalniz_nao", "yalniz_vorteks")}
    return s._durum_kis(w, A, s.satirlar(A, 10), s.satirlar(A, 4, "10-20", "03-10", hedef=False), kumeler=kume)


# --- sızıntı ----------------------------------------------------------------------------------------------

def test_sonraki_kislar_durum_tahminini_degistiremez(yapay):
    """Bileşenler, ölçekler, sırt katsayıları, uzaklık ağırlıkları, benzer havuzu: hepsi sınanan kıştan öncekilerden."""
    w = 2007
    a, b = _durum(yapay, w), _durum(_boz(yapay, w), w)
    assert len(a["D"]) and (a["D"] == b["D"]).all() and (u.kis(a["D"]) == w).all()
    for k in a["dog"]:
        assert np.array_equal(a["dog"][k], b["dog"][k]), k
    for k in a["ben"]:
        assert np.array_equal(a["ben"][k], b["ben"][k]), k
    assert np.array_equal(a["V"], b["V"]) and np.array_equal(a["omega"], b["omega"])
    for sec in a["sec"].values():
        assert all((u.kis(g) < w).all() for g, _ in sec)
    assert not np.array_equal(a["z"], b["z"])                             # bozma gerçekten hedefi değiştirdi


def test_onceki_kislar_degistirir(yapay):
    """Karşı sınama: önceki kış değişirse tahmin de değişir; yoksa üstteki eşitlik bir şey kanıtlamazdı."""
    B = {k: v.copy() for k, v in yapay.items()}
    B["c_t850"][yapay["kis"] == 2006] *= -3
    assert not np.array_equal(_durum(yapay, 2007)["dog"]["hepsi"], _durum(B, 2007)["dog"]["hepsi"])


def test_normal_yalniz_onceki_kislardan():
    rng = np.random.default_rng(2)
    g = np.concatenate([np.arange(np.datetime64(f"{y - 1}-10-01"), np.datetime64(f"{y}-05-16")) for y in range(1960, 1990)])
    c, K = rng.standard_normal((len(g), 3)), u.kis(g)
    d = c.copy()
    d[K >= 1985] += 50
    a, b = s.onceki_normal(c, g, K), s.onceki_normal(d, g, K)
    assert np.array_equal(a[1985], b[1985]) and not np.allclose(a[1986], b[1986])
    d = c.copy()
    d[K < 1965] += 50                                                     # 20 kıştan eskisi de girmez
    assert np.array_equal(a[1985], s.onceki_normal(d, g, K)[1985])


def _kosular(rng, isaret=.6, uye=6):
    D = np.concatenate([np.datetime64(f"{y - 1}-11-03") + 7 * np.arange(14).astype("m8[D]") for y in range(2000, 2011)])
    n = len(D)
    ort = rng.standard_normal((n, 1, r_)) * np.linspace(3, .5, r_)
    y = ort * isaret + rng.standard_normal((n, 35, r_)) * .5
    x = ort[:, None] * isaret + rng.standard_normal((n, uye, 35, r_)) + 2.0      # 2.0: modelin kayması
    return {"D": D, "kis": u.kis(D), "A": {"z500": x.astype("f4")}, "Y": {"z500": y.astype("f4")}}


def test_sonraki_kislar_dinamik_tahmini_degistiremez(monkeypatch):
    monkeypatch.setattr(s, "R", r_)
    H = _kosular(np.random.default_rng(3))
    V = {w: np.stack([np.eye(r_, dtype="f4")] * 3) for w in range(2000, 2011)}
    J = {"D": H["D"], "kis": H["kis"], "A": {"z500": H["A"]["z500"].copy()}, "Y": {"z500": H["Y"]["z500"].copy()}}
    J["A"]["z500"][H["kis"] > 2007] = 9
    J["Y"]["z500"][H["kis"] >= 2007] = -9                                 # sınanan kışın gerçeği de bilinmez
    a, b = s.dinamik(H, V)["z500"], s.dinamik(J, V)["z500"]
    m = H["kis"] == 2007
    assert np.isfinite(a["p"][m]).all() and np.array_equal(a["p"][m], b["p"][m])
    assert a["kat"][2010]["kayma"].mean() == pytest.approx(2, abs=.15)    # kayma bulunur
    e, y2 = ((a["p"] - a["y"])[a["m"]] ** 2).sum(), (a["y"][a["m"]] ** 2).sum()
    assert e < .6 * y2


def test_birlestirme_katsayisi_yalniz_onceki_kislardan():
    rng, K = np.random.default_rng(4), np.repeat(np.arange(2000, 2010), 12)
    Z, y = rng.standard_normal((len(K), 5, 2, 30)), rng.standard_normal((len(K), 5, 30))
    G, h = np.einsum("npik,npjk->npij", Z, Z), np.einsum("npik,npk->npi", Z, y)
    G2, h2 = G.copy(), h.copy()
    G2[K >= 2006], h2[K >= 2006] = 1, 99
    a, b = s.katli_fit(G, h, K, [0, 1]), s.katli_fit(G2, h2, K, [0, 1])
    assert np.array_equal(a[K <= 2006], b[K <= 2006], equal_nan=True) and not np.array_equal(a[K == 2008], b[K == 2008])
    assert np.isnan(a[K < 2003]).all()


def test_kapi_blok_ve_alan_basina():
    E = {"ao": {"uzun": {"z500": [.01, -.001, .02], "t850": [.01, 0.0, .02]}}, "nao": {"uzun": {"z500": [.01, -.002, .02], "t850": [.005, .0011, .008], "msl": [.01, -.001, .02]}}}
    ec = {b: {"uzun": {"z500": [.001, -.01, .01], "t850": [.001, -.01, .01]}} for b in E}
    assert s.kapi(E, ("ao", "nao"), ec) == {"z500": (), "t850": ("nao",), "msl": ()}
    assert s.kapi(E, ("ao", "nao"), ec | {"nao": {"uzun": {"t850": [-.001, -.01, .01]}}})["t850"] == ()
    ks = [("dog", "yalniz_ao"), ("dog", "yalniz_nao")]
    assert s.sutunlar(ks, s.kapi(E, ("ao", "nao"), ec), "t850") == [0, 2] and s.sutunlar(ks, {}, "msl") == [0]


def test_kapali_blok_acigin_katsayisini_degistirmez():
    """Yeniden öğrenme yalnız açık bloklarladır: kapalı bloğun sayıları ne olursa olsun açık bloğun katsayısı aynıdır."""
    rng, K = np.random.default_rng(11), np.repeat(np.arange(2000, 2010), 12)
    Z, y = rng.standard_normal((len(K), len(s.PEN), 3, 30)), rng.standard_normal((len(K), len(s.PEN), 30))
    G, h = np.einsum("npik,npjk->npij", Z, Z), np.einsum("npik,npk->npi", Z, y)
    G2, h2 = G.copy(), h.copy()
    G2[:, :, 1], h2[:, :, 1] = 7, 99
    G2[:, :, :, 1] = 7
    a, b = s.katli_fit(G, h, K, [0, 2]), s.katli_fit(G2, h2, K, [0, 2])
    assert np.array_equal(a, b, equal_nan=True) and not np.nan_to_num(a[..., 1]).any()


# --- parçalar ----------------------------------------------------------------------------------------------

def test_kis_ve_pencere():
    assert u.kis(np.array(["2015-10-01", "2016-04-30"], "M8[D]")).tolist() == [2016, 2016]
    A = np.arange(35.0)[None, :, None, None] * np.ones((2, 1, 25, 89))
    assert u.pencere(A, "h5")[0, 0, 0] == pytest.approx(np.mean(range(28, 35)))      # 29–35. gün
    assert np.isnan(u.pencere(A[:, 1:], "h5")).all() and np.isfinite(u.pencere(A[:, 1:], "s28")).all()
    assert u.pencere(A[:, 1:], "h5", 1)[0, 0, 0] == pytest.approx(np.mean(range(29, 35))) and np.isnan(u.pencere(A[:, 2:], "h5", 1)).all()
    assert u.PENCERE["h4"] == u.PENCERE["s22"] and u.PENCERE["h5"] == u.PENCERE["s29"]
    A[0, 20] = np.nan
    assert np.isnan(u.pencere(A, "h3")[0]).all() and np.isfinite(u.pencere(A, "h3")[1]).all()


def test_benzer_secimi():
    g = np.array(["2001-12-29", "2001-12-30", "2003-01-10", "2005-02-15", "2010-01-05", "2010-12-25", "2012-01-01"], "M8[D]")
    d = np.array([.5, .4, .3, .01, .02, .03, .2])
    i, e = u.benzer_sec(d, "2010-01-03", g, 9)
    assert i.tolist() == [5, 6, 2, 1]                                     # aynı kış (4) ve ±30 gün dışı (3) yok; kış başına bir (0 değil 1); yılbaşı sınırı aşılır
    assert (np.diff(e) >= 0).all()
    assert u.benzer_sec(d, "2010-01-03", g, 9, kis_ustu=2010)[0].tolist() == [2, 1]
    w = u.benzer_agirlik(e, .5)
    assert w.sum() == pytest.approx(1) and (np.diff(w) <= 0).all()


def test_ongoru_uzayi_uzakligi_ongoru_farkidir():
    rng = np.random.default_rng(5)
    X, B = rng.standard_normal((400, 6)), rng.standard_normal((6, 1, 1, 4))
    B[3:] = 0                                                             # sonrasını etkilemeyen yordayıcılar
    W, _ = u.ongoru_uzayi(B, X, 4)
    assert np.abs(W[3:]).max() < 1e-6 * np.abs(W).max()
    P, Q = X @ B[:, 0, 0], X @ W
    a, b = ((P[:200] - P[200:]) ** 2).sum(1), ((Q[:200] - Q[200:]) ** 2).sum(1)
    assert np.corrcoef(a, b)[0, 1] > .999 and (Q ** 2).sum(1).mean() == pytest.approx(1)


def test_sirt_isareti_bulur_gurultuyu_soner():
    rng = np.random.default_rng(6)
    X, K = rng.standard_normal((300, 5)), np.repeat(np.arange(30), 10)
    Y = np.stack([X[:, 0] * .8 + rng.standard_normal(300) * .3, rng.standard_normal(300)], 1)
    B, c = u.sirt(X, Y, K, np.array([0, 1]))
    assert B[0, 0] == pytest.approx(.8, abs=.08) and np.abs(B[:, 1]).max() < .1 and c[1] > c[0]


def test_sonum_sinirlari_ve_uye_sayisi():
    C, V, S2 = np.array([1.0, .5, -.2]), np.array([1.0, 1.0, 1.0]), np.array([0.0, 2.0, 2.0])
    a, b = u.sonum(C, V, S2, 11, 11), u.sonum(C, V, S2, 11, 93)
    assert a.tolist() == pytest.approx([1, .5, 0]) and b[1] > a[1] and b[2] == 0 and (b <= 1).all()


def test_artilar():
    G, h = np.eye(3) * 10, np.array([9.0, 5.0, -4.0])
    a = u.artilar(G, h, 0)
    assert a.tolist() == pytest.approx([.9, .5, 0], abs=1e-3)
    assert u.artilar(G, h, 1.0)[0] == pytest.approx(.9, abs=1e-3) and u.artilar(G, h, 1.0)[1] < .3
    assert u.artilar(np.diag([10.0, 1e-3, 1.0]), h, .1)[1] == u.EN_COK


def test_kalabalik_topluluk_durum_payini_azaltir():
    """Model 10 üyeyle gürültülüyse durum kaynağı onun eksiğini kapatır; 50 üyede bu pay küçülmelidir."""
    q = {"C": np.full((1, 3), .3), "V": np.full((1, 3), .6), "S2": np.full((1, 3), 3.0), "ceza": np.zeros(1)}
    G, h = np.array([[[1.0, .4], [.4, 1.0]]]), np.array([[.9, .6]])
    a = u.artilar(G[0], h[0], 0)
    b = u.artilar(*(x[0] for x in u.uye_duzelt(G, h, q, 10, 50)), 0)
    assert b[1] < a[1] and G[0, 0, 0] == 1


def test_kayma_gurultuyu_sifira_ceker():
    rng, K = np.random.default_rng(7), np.repeat(np.arange(12), 8)
    x = rng.standard_normal((96, 35, 4))
    x[..., 0] += 1.5
    d = s.kayma(x, K)
    assert d[:, 0].mean() == pytest.approx(1.5, abs=.15) and np.abs(d[:, 1:]).mean() < np.abs(x.mean(0)[:, 1:]).mean() / 2


def test_uye_carpani_yayilimi_hataya_oturtur():
    rng = np.random.default_rng(8)
    x = rng.standard_normal((4000, 11)) * 2
    m = u.uye_carpani(np.array([9.0]), np.array([4.0]), 11)
    assert (((x - x.mean(1, keepdims=True)) * m) ** 2).mean() == pytest.approx(9, rel=.05)


def test_komsu_agirliklari():
    assert np.allclose(s.KOMSU.sum(1), 1)
    i = {p: k for k, p in enumerate(s.PEN)}
    assert np.array_equal(s.KOMSU[i["h4"]], s.KOMSU[i["s22"]]) and np.array_equal(s.KOMSU[i["h5"]], s.KOMSU[i["s29"]])


def test_ag_ve_saat_yok():
    k = (KOK / "havadrm/analysis/ufuk7i.py").read_text(encoding="utf-8")
    assert not re.search(r"httpx|urllib|requests|numcodecs|time\.time|\.now\(|today\(", k)


# --- öğrenilmiş dosya ----------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def L():
    if not u.VERI.exists():
        pytest.skip("öğrenilmiş dosya yok")
    return u.yukle()


def test_dosya(L):
    assert u.VERI.stat().st_size < 6e6
    for a in u.ALAN:
        g = L.normal(a, ["2027-01-15"])
        assert g.shape == (1, 25, 89) and np.isfinite(g).all() and np.abs(g - L.gosterim(a, ["2027-01-15"])).max() < {"z500": 40, "t850": 3, "msl": 5}[a]
        c, k = L._bilesen(a, np.random.default_rng(0).standard_normal((2, 25, 89)))
        assert np.abs(L._bilesen(a, k.reshape(2, 25, 89))[0]).max() < 1e-2        # kalan, bileşenlere diktir
    assert (L.V["katsayi"] >= 0).all()


def _uyeler(L, a, n=20):
    rng = np.random.default_rng(9)
    c = rng.standard_normal((n, u.HEDEF)) * np.sqrt(np.maximum(L.V[f"S2_gefs_{a}"][u._pen["h3"], :u.HEDEF], 0))
    return (c @ L.V[f"phi_{a}"]).reshape(n, 25, 89) + 1.0


def test_birlestir(L):
    X = _uyeler(L, "z500")
    X[3, 0, 0] = np.nan
    R = L.birlestir("z500", "h3", {"gefs": X, "ifs": None})
    U, w = R["uye"]["gefs"], R["agirlik"]["gefs"]
    assert w.sum() == pytest.approx(1) and w[3] == 0 and np.isnan(U[3]).all() and len(U) == len(X)
    m = np.arange(len(X)) != 3
    assert np.allclose(np.tensordot(w[m], U[m], 1), R["orta"], atol=.05)
    sd = np.sqrt(np.tensordot(w[m], (U[m] - R["orta"]) ** 2, 1))
    assert .6 < sd.mean() / R["sd"].mean() < 1.4
    assert np.abs(R["orta"]).mean() < np.abs(np.nanmean(X, 0)).mean()     # uzun vadede normale çekilir
    assert L.birlestir("z500", "h3", {"gefs": X * np.nan}) is None
    g = np.where(np.arange(len(X)) < 10, 1.0, 0.0)
    assert L.birlestir("z500", "h3", {"gefs": X}, agirlik={"gefs": g})["agirlik"]["gefs"][10:].sum() == 0


def test_katsayi_uye_sayisiyla_degisir(L):
    i = u._pen["h4"]
    for a in range(3):
        for j, N in enumerate(u.UYE_SAY):
            assert np.allclose(L.katsayi(a, i, N, True), L.V["katsayi"][j, i, a])
        assert np.allclose(L.katsayi(a, i, 500, True), L.V["katsayi"][-1, i, a]) and not L.katsayi(a, i, 40, False)[1:].any()


def test_ifs_aifs_tek_kurum(L):
    X = _uyeler(L, "t850")
    iki, uc = (L.birlestir("t850", "o11", {k: X for k in q}) for q in (("gefs", "ifs"), ("gefs", "ifs", "aifs")))
    assert iki["agirlik"]["gefs"].sum() == pytest.approx(uc["agirlik"]["gefs"].sum())
    assert uc["agirlik"]["ifs"].sum() == pytest.approx(uc["agirlik"]["aifs"].sum())


def test_kaniti_olmayan_durum_kaynagi_ortalamaya_girmez(L):
    p, S = dict.fromkeys(L.bloklar), L.puan["secilen_durum"]
    assert L.kaynaklar == S["bloklar"]
    for i, a in enumerate(u.ALAN):
        for j, b in enumerate(L.kaynaklar):
            assert b in S["acik"][a] or not L.V["katsayi"][:, :, i, 1 + j].any()
        assert np.isfinite(L.dogrusal(p, a, "h4")).all()
    kisa = [k for q, k in u._pen.items() if q[0] == "g" or q in ("o11", "s8")]
    assert not L.V["katsayi"][:, kisa][..., 1:].any()


def test_acik_bloklar_kapi_kuraliyla_ayni(L):
    """Blok ancak o alanda canlı modelin yeniden tahminlerinde aralığı sıfırın üstündeyse açıktır; gerçek zamanlı denetim yazılır, "neden" onu olduğundan iyi göstermez."""
    P = L.puan
    assert {a: list(x) for a, x in s.kapi(P["ekleme"]["gefsr"], tuple(P["secilen_durum"]["aday"]), P["denetim"]["ec"]["blok"]).items()} == P["secilen_durum"]["acik"]
    for k in P["kullanim"]["bloklar"]:
        assert k["canlida"] == [a for a in u.ALAN if k["blok"] in P["secilen_durum"]["acik"][a]]
        assert all(k["modelin_ustune"]["gefs"][a][1] > 0 for a in k["canlida"])
        if k["canlida"]:
            for ad, t in (("ecmwf", "ECMWF"), ("gefs", "GEFS")):
                parca = next(q for q in k["neden"].split("; ") if f"gerçek zamanlı {t}" in q)
                v = [k["gercek_zamanli"][ad].get(a) for a in k["canlida"]]
                assert ("ekledi" in parca) == any(q and q[1] > 0 for q in v) and ("kötüleştirdi" in parca) == any(q and q[2] < 0 for q in v)
                assert ("doğrulanamadı" in parca) == any(q and q[1] <= 0 <= q[2] for q in v)


def test_benzer_canli_ve_eksik_blok(L):
    p = {b: np.zeros(int(n)) for b, n in zip(L.bloklar, L.V["blok_boy"])} | {"mjo": None}
    B = L.benzer(p, "2027-01-03", 12)
    K = [int(u.kis(b["gun"])) for b in B]
    assert len(B) == 12 and len(set(K)) == 12 and "mjo" not in B[0]["neden"]
    assert all(min(abs(int(u.yilgun(b["gun"])) - 2), 365 - abs(int(u.yilgun(b["gun"])) - 2)) <= 31 for b in B)
    assert all(k < 2000 for k in (int(u.kis(b["gun"])) for b in L.benzer(p, "2027-01-03", 12, kis_ustu=2000)))


def test_puan_dosyasi_ile_beceri(L):
    for a in u.ALAN:
        b = L.beceri(a, "h5")
        assert b["harita"].shape == (25, 89) and 0 <= b["maske"].min() and b["maske"].max() <= 1
        assert (b["durum"] == "gösterilemedi") == (b["aralik"]["mse"][0] <= 0)
        assert L.beceri(a, "g3")["durum"] == "kanıtlı"
    k = [float(L.gecikme_agirligi("h4", g)) for g in (0, 1, 2)]
    assert k[0] == 1 and 0 < k[2] < k[1] < 1


def test_durum_eksik_gunler(L):
    """Yavaş alan (deniz, kar) bir günle yetinir ve boş günler sıfır sayılmaz; hızlı alan en az dört gün ister."""
    g = np.arange(np.datetime64("2026-12-22"), np.datetime64("2026-12-29"))
    S = {"gun": g, **{a: np.full((7, 29, 144), v, "f4") for a, v in (("z500", 5400.0), ("t850", -5.0), ("msl", 1012.0), ("u250", 15.0), ("z50", 20000.0), ("kar", .02))}, "sst": np.full((7, 27, 72), 17.0, "f4"), "nao": np.arange(7.0)}
    a = L.durum(S)
    B = {k: v.copy() for k, v in S.items()}
    B["sst"][1:], B["kar"][1:], B["u250"][:4], B["nao"][5:] = np.nan, np.nan, np.nan, np.nan
    b = L.durum(B)
    assert np.allclose(a["sst"], b["sst"], atol=.15 * np.abs(a["sst"]).max()) and b["kar"] is not None
    assert b["jet"] is None and b["nao"][0] < a["nao"][0] and a["qbo"] is None and np.isfinite(b["z500"]).all()
