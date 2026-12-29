"""7I 35 günlük ürün: senaryo hesabının kuralları, yapay alanlarla. Ağ ve arşiv gerekmez; üretilen klasör varsa ayrıca denetlenir."""
import numpy as np
import pytest

from havadrm.analysis import fizik7g as f, harita_senaryo as hs, ufuk7i as u, ufuk7i_senaryo as s

B = (len(f.LA), len(f.LO))
LA, LO = np.meshgrid(f.LA, f.LO, indexing="ij")


def tepe(la, lo, en=12.0):
    return np.exp(-((LA - la) ** 2 + ((LO - lo) * np.cos(np.radians(la))) ** 2) / (2 * en ** 2)).astype("f4")


def havuz(n=60, tohum=1):
    r = np.random.default_rng(tohum)
    g = np.arange(n) % 3 > 0                                             # paylar 2/3 ve 1/3
    y = [tepe(a, b, 6) for a, b in zip(r.uniform(32, 74, 30), r.uniform(-58, 58, 30))]
    G = 30 * np.tensordot(r.standard_normal((n, 30)), np.stack(y), 1)
    G = G + np.where(g, 1, -2)[:, None, None] * 120 * tepe(60, 10)
    return {"z500": G.astype("f4"), "t850": (G / 25).astype("f4"), "msl": (G / 8).astype("f4")}, g


def test_ayri_obekler_bulunur_ve_uyeler_karismaz():
    X, g = havuz()
    w = np.full(60, 1 / 60)
    k, b, _ = s.obekle(X, w)
    n = b["k"]
    assert n >= 2 and b["ayrik"] and b["yinelenme"][n] >= s.KARAR
    assert all(len(set(g[k == q])) == 1 for q in range(n))               # karşıt iki düzen hiçbir öbekte karışmaz (kural ikiden çok bölebilir)
    M = [np.tensordot(w[k == q] / w[k == q].sum(), X["z500"][k == q], 1) for q in range(n)]
    pay = [w[k == q].sum() for q in range(n)]
    assert sum(pay) == pytest.approx(1) and pay == sorted(pay, reverse=True) and min(pay) >= s.EN_AZ_PAY
    assert np.allclose(sum(p * m for p, m in zip(pay, M)), np.tensordot(w, X["z500"], 1), atol=1e-3)
    assert min(abs(m[8, 40]) for m in M) > 60                            # 60° K, 10° D: ortalamaya katılmış karşıtı olsa sıfıra yaklaşırdı


def test_yinelenmeyen_obek_yazilmaz():
    r = np.random.default_rng(3)
    G = np.stack([sum(a * tepe(la, lo, 5) for a, la, lo in zip(r.standard_normal(40), r.uniform(32, 74, 40), r.uniform(-58, 58, 40))) for _ in range(40)]).astype("f4")
    k, b, _ = s.obekle({"z500": G, "t850": G[::-1]}, np.full(40, 1 / 40))
    assert k is None and b["k"] == 1 and all(v < s.KARAR for v in b["yinelenme"].values())


def test_pencere_eksik_gun_kurali():
    A = np.ones((5, 35, *B), "f4") * np.arange(1, 36)[None, :, None, None]
    A[1, 34:], A[2, 33:], A[3, 32:], A[4, 30] = np.nan, np.nan, np.nan, np.nan
    P = s.pencere(A, "h5")[:, 0, 0]
    assert P[0] == 32 and P[1] == 31.5 and P[2] == 31 and np.isnan(P[3:]).all()      # en çok iki gün, yalnız sondan
    assert list(s.eksik_gun(A, "h5")) == [0, 1, 2, 3, 1]
    A[0, 14] = np.nan
    assert np.isnan(s.pencere(A, "o11")[0]).all() and np.isfinite(s.pencere(A, "g14")[0]).all()


def test_takvim_haftalari():
    D = np.datetime64("2026-12-29")
    h = {k: [str(D + np.timedelta64(d, "D")) for d in u.PENCERE[k]] for k in ("s17", "s24", "h3", "h4", "h5")}
    assert h["s17"] == ["2027-01-15", "2027-01-21"] and h["s24"] == ["2027-01-22", "2027-01-28"]
    assert h["h3"] == ["2027-01-14", "2027-01-19"] and h["h4"] == ["2027-01-20", "2027-01-26"] and h["h5"] == ["2027-01-27", "2027-02-02"]


def test_izgara_gidis_donus_ve_ince_ayrinti():
    x = LA * 2.0 + LO * .5
    y = s.bire(x)
    v = np.isfinite(y)
    la, lo = np.meshgrid(hs.LA, hs.LO, indexing="ij")
    assert v.any() and np.allclose(y[v], (la * 2 + lo * .5)[v], atol=1e-3)
    assert np.isnan(y[hs.LA < 20]).all()
    assert np.allclose(s.ikibucuga(y), x[:, s.IZ_LO], atol=1e-3)
    d = s.ince(y)
    assert np.nanmax(np.abs(d)) < 1e-3                                   # 2,5°'nin taşıdığı alanda ince ayrıntı yoktur


def test_pay_bolgesi_olagan_payi_gecmeli():
    N = np.full(B, 20.0)
    P = N + 40 * tepe(55, 20, 8)
    L = s.pay_bolgeleri(P, N, 50)
    assert len(L) == 1 and (L[0]["la"], L[0]["lo"]) == (55.0, 20.0) and L[0]["pay"] == 60 and L[0]["normal"] == 20
    assert s.pay_bolgeleri(N + 5, N, 50) == [] and s.pay_bolgeleri(P, None, 50) == []


def test_yagis_orani_modelin_kendi_normaline():
    N = np.stack([np.full(B, 2.0), np.full(B, 4.0)])
    P = N * 1.5
    P[:, 0, 0], N[:, 0, 0] = .1, .1
    y = s.yagis_orani(P, np.array([.5, .5]), N)
    assert np.isnan(y[0, 0]) and np.allclose(y[1:], 150)
    P[1] = np.nan
    assert np.allclose(s.yagis_orani(P, np.array([.5, .5]), N)[1:], 150)


def test_uzun_vadede_yol_yalniz_ayirt_edilirse():
    n, gun = 30, list(range(16, 22))
    r = np.random.default_rng(5)
    sd = np.full((6, *B), 4.0)
    X = np.stack([[-9 * tepe(60, 50 - 6 * d, 6) + .5 * r.standard_normal() for d in range(6)] for _ in range(n)]).astype("f4")
    y, neden = s.bilesik_yol(X, np.full(n, 1 / n), sd, gun)
    assert y and neden == "" and y["p"][0][2] > y["p"][1][2] + 10 and y["km"] > y["belirsizlik_km"]
    y, neden = s.bilesik_yol(X / 5, np.full(n, 1 / n), sd, gun)
    assert y is None and "ayırt edilmiyor" in neden
    y, neden = s.bilesik_yol(np.repeat(X[:, :1], 6, 1), np.full(n, 1 / n), sd, gun)
    assert y is None and neden


def test_orta_yol_dagilinca_biter():
    P = np.full((10, 3, 2), 50.0)
    P[:, 1, 1] += np.arange(10)
    P[:, 2] = [[50 + (-1) ** i * 20, 60 * (-1) ** i] for i in range(10)]
    y = s.orta_yol(P, np.full(10, .1))
    assert [q[0] for q in y] == [0, 1]
    P[:7, 0] = np.nan
    assert s.orta_yol(P, np.full(10, .1)) == []


def test_adlar_sayidan_cikar():
    r = np.random.default_rng(2)
    X = {a: q * r.standard_normal((40, 1, 1)) * np.ones((40, *B)) for a, q in (("msl", 5.0), ("t850", 3.0))}
    sd = s.kutu_sd(X, np.full(40, 1 / 40))
    A = {"msl": 12 * tepe(63, 22, 8), "t850": -5 * tepe(42, 28, 8)}
    C = {"msl": -12 * tepe(63, 22, 8), "t850": 5 * tepe(42, 28, 8)}
    Z = {"msl": np.zeros(B), "t850": np.zeros(B)}
    ad = s.adlandir([s.ad_olculeri(m, sd) for m in (A, C, Z)])
    assert ad == ["Kuzeyde yüksek basınç, Balkanlar ve Türkiye soğuk", "Kuzeyde alçak basınç, Balkanlar ve Türkiye ılıman", "Normale yakın"]
    ad = s.adlandir([s.ad_olculeri(A, sd)] * 2)
    assert len(set(ad)) == 2                                             # aynı ad iki senaryoya verilmez


def test_gecis_yalniz_ortak_uyelerle():
    w = np.full(6, 1 / 6)
    G = s.gecis({0: 0, 1: 0, 2: 1, 3: 1, 4: 1}, {0: 0, 1: 1, 2: 1, 3: 1, 5: 0}, w, ["a", "b"], ["c", "d"])
    p = {(x["den"], x["e"]): x["pay"] for x in G}
    assert p == {("a", "c"): .5, ("a", "d"): .5, ("b", "c"): 0, ("b", "d"): 1}


def test_bagint_ve_rms():
    x = tepe(50, 10)
    assert s.bagint(x, 3 * x) == pytest.approx(1) and s.bagint(x, -x) == pytest.approx(-1) and s.rms(np.full(B, 2.0)) == pytest.approx(2)


def test_sinanmamis_gun_zayif_komsudan():
    from araclar import ufuk7i as t
    L = u.yukle()
    b = t.beceri(L, "g14")
    x, y = L.beceri("z500", "g12"), L.beceri("z500", "g15")
    assert b["z500"]["ara"] and y["acc"] < b["z500"]["acc"] < x["acc"] and "ara" not in t.beceri(L, "g15")["z500"]
    assert t.en_zayif(t.beceri(L, "h5")) == "gösterilemedi"


def test_tarih_araligi():
    from araclar import ufuk7i as t
    assert t.tarih("2027-01-15", "2027-01-21") == "15–21 Ocak" and t.tarih("2027-01-27", "2027-02-02") == "27 Ocak–2 Şubat" and t.tarih("2027-01-15", "2027-01-15") == "15 Ocak"
