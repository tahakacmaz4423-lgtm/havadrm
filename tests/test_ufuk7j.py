"""7J yeni motoru: sızıntısızlık, köprünün işlevleri, birleştirme, benzerler, karar kuralı, öğrenilmiş dosya. Alanlar yapaydır; arşiv isteyen sınamalar arşiv yoksa atlanır."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from araclar import denetim7j as dj, sinama7i as s7, sinama7j as s
from havadrm.analysis import ufuk7i as u, ufuk7j as y

KOK = Path(__file__).parents[1]
r_ = 45                                                                   # yapay taban boyu


# --- sızıntı ----------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def yapay():
    """ERA5 sapmaları ve 5 üyeli koşular, 2000–2010 kışları; `s7.R` 45'e iner, NAO kaynağı koşu gününe bağlı sabit sayılardır."""
    m, rng = pytest.MonkeyPatch(), np.random.default_rng(3)
    m.setattr(s7, "R", r_)
    g = np.concatenate([np.arange(np.datetime64(f"{w - 1}-10-01"), np.datetime64(f"{w}-05-16")) for w in range(2000, 2011)])
    A, ol = {"gun": g, "kis": u.kis(g)}, np.linspace(3, .5, r_, dtype="f4")
    for k in ("c_z500", "c_t850", "c_msl", "n_z50", "n_sst"):
        e = rng.standard_normal((len(g), r_)).astype("f4") * ol
        for i in range(1, len(g)):
            e[i] = .9 * e[i - 1] + .436 * e[i]
        A[k] = e
    D = np.concatenate([np.datetime64(f"{w - 1}-12-03") + np.arange(0, 56, 7).astype("m8[D]") for w in range(2000, 2011)])
    j = np.searchsorted(g, D)[:, None] + np.arange(1, 36)
    Y = {a: A[f"c_{a}"][j] for a in u.ALAN}
    F = {a: (.6 * v[:, None] + (rng.standard_normal((len(D), 5, 35, r_)) * ol).astype("f4")).astype("f4") for a, v in Y.items()}
    V = {w: np.stack([np.linalg.qr(rng.standard_normal((r_, r_)))[0].T] * 3).astype("f4") for w in range(2000, 2011)}
    nao = {w: rng.standard_normal((len(D), len(s7.PEN), 3, s7.HEDEF_K)).astype("f4") for w in range(2000, 2011)}
    m.setattr(s, "_dog", lambda w, b: (D, nao[int(w)]))
    yield {"A": A, "H": {"D": D, "kis": u.kis(D), "A": F, "Y": Y}, "V": V}
    m.undo()


def _calistir(q, gurultu=False):
    H = q["H"]
    R = {"D": H["D"], "K": H["kis"], "n": 5, "H": H, "O": s7.dinamik(H, q["V"], ham=True), "V": q["V"]}
    S = s.kaynaklar(R, q["A"], gurultu=gurultu)
    return S, {a: s.birlestir(S["S"][a][:, :, s.KUL], S["Y"][a], S["K"]) for a in u.ALAN}


def _boz(q, w):
    """Sonraki kışların her şeyi; sınanan kışta son koşunun gününden sonraki gözlemler ve bütün gerçekler değişir."""
    son = q["H"]["D"][q["H"]["kis"] == w].max()
    A = {k: v.copy() for k, v in q["A"].items()}
    for k in A:
        if k not in ("gun", "kis"):
            A[k][A["gun"] >= son] = A[k][A["gun"] >= son] * -7 + 40
    H = {"D": q["H"]["D"], "kis": q["H"]["kis"], "A": {a: v.copy() for a, v in q["H"]["A"].items()}, "Y": {a: v.copy() for a, v in q["H"]["Y"].items()}}
    for a in u.ALAN:
        H["A"][a][H["kis"] > w] *= -5
        H["Y"][a][H["kis"] >= w] = 30
    return {"A": A, "H": H, "V": q["V"]}


def test_sonraki_kislar_ve_gunler_tahmini_degistiremez(yapay):
    w = 2008
    (a, Pa), (b, Pb) = _calistir(yapay), _calistir(_boz(yapay, w))
    t = a["D"] == a["D"][a["K"] == w].max()
    assert t.sum() == 1
    for k in u.ALAN:
        assert np.isfinite(Pa[k][0][t]).all() and np.array_equal(Pa[k][0][t], Pb[k][0][t]), k
        assert np.array_equal(Pa[k][1][t], Pb[k][1][t]) and np.array_equal(a["S"][k][t], b["S"][k][t])
        assert not np.array_equal(a["Y"][k][t], b["Y"][k][t])             # bozma gerçekten hedefi değiştirdi


def test_onceki_kis_degistirir(yapay):
    """Karşı sınama: önceki kışın gözlemi köprüyü, koşunun kendi günleri başlangıç durumunu değiştirir."""
    w, q = 2008, {**yapay, "A": {k: v.copy() for k, v in yapay["A"].items()}}
    q["A"]["n_z50"][yapay["A"]["kis"] == 2005] *= -3
    a, b = _calistir(yapay)[0], _calistir(q)[0]
    t = a["K"] == w
    assert not np.array_equal(a["S"]["z500"][t, :, 3], b["S"]["z500"][t, :, 3]) and np.array_equal(a["S"]["z500"][t, :, :3], b["S"]["z500"][t, :, :3])


def test_kosu_gununun_gozlemi_kullanilmaz(yapay):
    """Köprünün başlangıcı D−5..D−1; deniz sıcaklığı D−11..D−7 (o günlerden yenisi canlıda da yoktur)."""
    H = yapay["H"]
    d = H["D"][H["kis"] == 2008][-1]
    t = np.nonzero(H["D"] == d)[0][0]
    taban = _calistir(yapay)[0]["S"]["z500"]
    n0 = len(H["D"]) - len(taban)
    for k, gun, etki in (("n_z50", 0, False), ("n_z50", -1, True), ("n_z50", -6, False), ("n_sst", -6, False), ("n_sst", -7, True), ("n_sst", -12, False)):
        q = {**yapay, "A": {x: v.copy() for x, v in yapay["A"].items()}}
        q["A"][k][yapay["A"]["gun"] == d + gun * s.G1] += 50
        fark = not np.array_equal(_calistir(q)[0]["S"]["z500"][t - n0, :, 3], taban[t - n0, :, 3])
        assert fark == etki, (k, gun)


def test_kaynaklarin_parcalari(yapay):
    S, _ = _calistir(yapay, True)
    x = S["S"]["t850"]
    assert x[:, s.PEN.index("s8"), 3].any()
    G, h = s.toplamlar(x, S["Y"]["t850"])
    assert np.allclose(G, G.swapaxes(-1, -2)) and np.allclose(G[3, 5, 1, 1], (x[3, 5, 1] ** 2).sum(), rtol=1e-5)
    C = S["C"]["t850"]
    assert (np.linalg.eigvalsh(C.reshape(-1, 5, 5)) > -1e-4).all() and not C[..., 4, :].any()      # NAO'nun üye gürültüsü yok


# --- köprü ve birleştirme -----------------------------------------------------------------------------------

def test_gecis_ve_kuvvetleri():
    rng = np.random.default_rng(0)
    G = np.array([[.8, .2, 0], [-.2, .8, 0], [.1, 0, .4]])
    x = rng.standard_normal((20000, 3))
    z = x @ G.T + .1 * rng.standard_normal(x.shape)
    assert np.allclose(y.gecis(x, z, 1e-6), G, atol=.01)
    assert np.allclose(y.ust(G, 0), np.eye(3), atol=1e-9) and np.allclose(y.ust(G, 7), G) and np.allclose(y.ust(G, 14), G @ G)
    assert np.allclose(y.ust(G, 3.5) @ y.ust(G, 3.5), G)
    assert np.abs(np.linalg.eigvals(y.ust(np.diag([1.3, .5]), 70))).max() <= .98 ** 10 + 1e-9      # büyüyen kip yok
    assert np.allclose(y.tasi(G, x[:5], "s8"), x[:5]) and np.allclose(y.tasi(G, x[:5], "s15"), x[:5] @ G.T)
    z0, zd = rng.standard_normal((4, 3)), rng.standard_normal((4, 2))
    q = y.ara_durum(G, z0, zd)
    assert np.array_equal(q[:, :2], zd) and np.allclose(q[:, 2], (z0 @ y.ust(G, 13.5).T)[:, 2])


def test_yuk_toplam_degisintiyi_bire_getirir():
    x = np.random.default_rng(1).standard_normal((500, 12)) * np.linspace(5, 1, 12)
    z = x @ y.yuk(x, 4)
    assert z.shape == (500, 4) and np.isclose(np.var(z, 0, ddof=1).sum(), 1) and np.allclose(np.corrcoef(z.T), np.eye(4), atol=1e-6)


def test_katsayi_artilidir_ve_sinirlidir():
    rng = np.random.default_rng(2)
    X = rng.standard_normal((400, 4))
    a = np.array([2.5, .4, .7, .3])
    k = y.katsayi(X.T @ X, X.T @ (X @ a))
    assert np.allclose(k, a, atol=1e-4)                                   # ilk kaynak sınırlanmaz
    k = y.katsayi(X.T @ X, X.T @ (X @ np.array([1, -.8, 3.0, 0])))
    assert (k >= 0).all() and k[1] == 0 and k[2] == y.AYAR["en_cok"]


def test_birlestir_yeterli_kis_yoksa_bos():
    rng = np.random.default_rng(4)
    K, S = np.repeat(np.arange(2000, 2006), 4), rng.standard_normal((24, len(s.PEN), 2, 6)).astype("f4")
    P, Q = s.birlestir(S, .5 * S[:, :, 0], K)
    assert np.isnan(P[K < 2003]).all() and np.isfinite(P[K >= 2003]).all() and np.allclose(Q[K >= 2003][..., 0], .5, atol=1e-3)


# --- öğrenilen aralık ----------------------------------------------------------------------------------------

def test_sinir_ogrenme_gunlerini_degistirmez_ve_uzagi_keser():
    rng = np.random.default_rng(8)
    x = rng.standard_normal((300, 5)) * [2, 1, .5, 3, .2]
    S, boy = y.sinir_ogren(x, [3, 2]), [3, 2]
    q, o = y.sinirla(x, S, boy)
    assert np.allclose(q, x, atol=1e-9) and np.allclose(o, 1)
    z = np.zeros((2, 5))
    z[0, :3], z[1, 3] = [6, 3, 1.5], -100                                 # ilki kutunun köşesi (hiçbir gün üç uçta birden değildi), ikincisi tek bileşende uç
    q, o = y.sinirla(z, S, boy)
    assert o[0, 1] == 1 == o[1, 0] and o[0, 0] < 1 and 0 < o[1, 1] < .2 and np.array_equal(q[0, 3:], z[0, 3:])
    assert (q <= x.max(0) + 1e-9).all() and (q >= x.min(0) - 1e-9).all()
    for j, b in ((slice(0, 3), 0), (slice(3, 5), 1)):                     # blok, en uzak öğrenme gününden uzak olamaz
        assert (np.sqrt(np.einsum("ni,ij,nj->n", q[:, j], S["ters"][j, j], q[:, j])) <= S["uzak"][b] * (1 + 1e-9)).all()
    assert np.allclose(y.sinirla(z[:, :3], S, boy)[0], q[:, :3]) and np.allclose(y.sinirla(q, S, boy)[0], q)      # yalnız baştaki blok da verilebilir; ikinci kez uygulamak değiştirmez
    kucuk = .5 * x[:3]
    assert np.array_equal(y.sinirla(kucuk, S, boy)[0], kucuk)


def test_sinir_gecmis_sinamada_yalniz_onceki_kislardan(yapay):
    """Uç bir başlangıç durumu köprüyü ancak öğrenilen aralığın kenarına kadar değiştirir; sınır kapatılınca doğrusal büyür."""
    H, A = yapay["H"], yapay["A"]
    d = H["D"][H["kis"] == 2008][-1]
    t = np.nonzero(H["D"] == d)[0][0]

    def kopru(kat):
        q = {**yapay, "A": {k: v.copy() for k, v in A.items()}}
        m = (A["gun"] >= d - 11 * s.G1) & (A["gun"] <= d - 7 * s.G1)
        q["A"]["n_sst"][m] *= kat
        S = _calistir(q)[0]
        return S["S"]["z500"][t - (len(H["D"]) - len(S["D"])), s.PEN.index("h3"), 3]
    a, b = kopru(50), kopru(5000)
    assert np.allclose(a, b, atol=1e-4 * np.abs(a).max())
    s.SINIRLI = False
    try:
        c, e = kopru(50), kopru(5000)
    finally:
        s.SINIRLI = True
    assert np.abs(e - c).max() > 50 * np.abs(a - c).max() > 0


# --- benzerler ------------------------------------------------------------------------------------------------

def test_benzer_gelisim_yonune_bakar():
    """Haritası aynı iki geçmiş günden, önceki haftası aynı yönde gelişen öne geçer; yalnız harita ikisini ayıramaz."""
    rng = np.random.default_rng(5)
    gun = np.array([f"{w}-12-{d:02d}" for w in range(1980, 1995) for d in (10, 20)], "M8[D]")
    P, P1 = rng.standard_normal((30, 8)), rng.standard_normal((30, 8))
    q, q1 = rng.standard_normal(8), rng.standard_normal(8)
    P[4], P1[4] = q, q + (q - q1)                                         # ters yönden gelmiş
    P[9], P1[9] = q, q1
    b = y.benzerler(q, q1, P, P1, "2026-12-29", gun, 30)
    assert b[0]["i"] == 9 and b[0]["uzaklik"] == 0 and b[0]["gidis"] == 1
    t = next(x for x in b if x["i"] == 4)
    assert t["harita"] == 0 and t["gidis"] == -1 and t["uzaklik"] > 0
    m = y.benzerler(q, q1, P, P1, "2026-12-29", gun, 30, 0.0)
    assert {m[0]["i"], m[1]["i"]} == {4, 9}
    assert len({x["gun"][:4] for x in b}) == len(b) == 15                 # kış başına bir gün
    assert not y.benzerler(q, q1, P, P1, "2026-07-01", gun, 30)           # takvimde uzak gün alınmaz
    assert all(x["gun"] < "1989" for x in y.benzerler(q, q1, P, P1, "1988-12-29", gun, 30, kis_ustu=1989))


# --- karar kuralı ------------------------------------------------------------------------------------------------

def _puan(f, avrupa=(1, 0, 2), d93=(.5, 0, 1)):
    P = [{"alan": a, "pencere": p, "bolge": b, "fark": {"eski": list(f if b == "harita" else avrupa)}} for a in s.ALAN for p in s.SINAV for b in ("harita", "avrupa")]
    return {"puan": P, "set": {"93": {a: {"x1, x2 + köprü + NAO": {p: list(d93) for p in s.SINAV}} for a in s.ALAN}}}


@pytest.mark.parametrize("g,k,ek,acik", [((1, -.5, 2), (1, .1, 2), {}, True), ((-.1, -1, 1), (1, .1, 2), {}, False), ((1, .5, 2), (1, 0, 2), {}, False), ((1, .5, 2), (1, .1, 2), {"avrupa": (-2, -3, -.1)}, False), ((1, .5, 2), (1, .1, 2), {"d93": (-.1, -1, 1)}, False)])
def test_karar_kurali(g, k, ek, acik):
    L = s.karar(_puan(g), _puan(k, **ek))
    assert len(L) == 27 and all(q["acik"] == acik and bool(q["neden"]) != acik for q in L)


def test_yanlis_bulgu_duzeltmesi():
    assert s.bh(np.array([.001, .02, .5, .9])).tolist() == [True, True, False, False] and not s.bh(np.array([.2, .6, .9])).any()


# --- öğrenilmiş dosya ----------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def L():
    return y.yukle()


def test_dosya_ve_puan(L):
    assert y.VERI.stat().st_size < 5e6 and L.pencere == list(y.PEN) and L.V["katsayi"].shape == (4, len(y.PEN), 3, 4)
    assert (L.V["katsayi"] >= 0).all() and all(np.isfinite(v).all() for v in L.V.values() if v.dtype.kind == "f")
    P = L.puan
    assert len(P["karar"]) == 27 and P["denenen"] == sum(q["denenen"] for q in P["aile"])
    for q in P["karar"]:                                                  # karar satırdaki sayılardan yeniden çıkar
        assert q["acik"] == (q["gelistirme"][0] > 0 and q["kilitli"][1] > 0 and min(q["gelistirme_93"][0], q["kilitli_93"][0]) > 0 and q["kilitli_avrupa"][2] >= 0) == L.acik(q["alan"], q["pencere"])
        assert q["vade"] == list(u.PENCERE[q["pencere"]])
    assert not L.acik("z500", "s8") and P["kilit"]["zaman"] < P["kilit"]["sinama"]
    m = json.dumps(P, ensure_ascii=False) + s.hukum(P["karar"])
    assert "—" not in m and P["hukum"] == s.hukum(P["karar"]) and "11 üyeyle ölçüldü" in P["hukum"] and "93 üyeye göre yeniden hesaplanınca 500 hPa için hiçbir dönemde kanıtlı değildir" in P["hukum"]


def test_deniz_ucu(L):
    n = sum(L.boy.values())
    b = list(L.boy)
    z = np.zeros(n)
    z[sum(L.boy[k] for k in b[:b.index("n_sst")])] = 3                    # yalnız deniz bileşenleri sayılır
    assert L.deniz_ucu(z)[0] == 3 and L.deniz_ucu(np.zeros(n))[0] == 0 and 2 < L.deniz_ucu(z)[1] < 3
    h2 = {a: np.zeros(y.BIC, "f4") for a in u.ALAN}
    B = L.sinir_bilgi(z, h2, {"nao": np.array([99.0])})                   # öğrenmede görülmemiş deniz ve NAO aralığa iner, haber verilir
    assert [(q["girdi"], q["blok"]) for q in B] == [("bugün", "n_sst"), ("NAO", "nao")] and all(0 < q["kalan"] < 1 for q in B)
    assert not L.sinir_bilgi(np.zeros(n), h2, {"nao": np.array([.3])}) and not L.sinir_bilgi(np.zeros(n))
    assert np.allclose(L.kopru_durumu(h2, z * 10), L.kopru_durumu(h2, z * 20), atol=.02) and not np.allclose(L.kopru_durumu(h2, z, False), L.kopru_durumu(h2, z))


def test_parcalar_toplanir(L):
    rng = np.random.default_rng(6)
    z = L.kopru_durumu({a: rng.standard_normal(y.BIC).astype("f4") for a in u.ALAN}, rng.standard_normal(sum(L.boy.values())))
    D = (rng.standard_normal(y.BIC) * 3).astype("f4")
    for a in u.ALAN:
        for ad in ("s12", "s17", "s24", "h5"):
            o = L.yeni(a, ad, D, 60, z, {"nao": np.array([1.2])})
            assert set(o["parca"]) == {"x1", "x2", "dolasim", "vorteks", "deniz", "nao"} and np.allclose(sum(o["parca"].values()), o["orta"], atol=1e-4)
            assert np.allclose(sum(L.kopru(z, a, ad).values()).ravel(), y.ust(L.V["G"].astype("f8"), sum(u.PENCERE[ad]) / 2 - 11) @ z @ L.V[f"desen_{a}"], atol=1e-3)
    k = [L.katsayi("z500", "s24", n) for n in (11, 20, 31, 500)]
    assert np.allclose(k[0], L.V["katsayi"][0, L.pencere.index("s24"), 0]) and np.allclose(k[3], L.V["katsayi"][-1, L.pencere.index("s24"), 0]) and k[0][0] <= k[1][0] <= k[2][0]


def test_durum_eksik_gunu_atlar(L):
    rng = np.random.default_rng(7)
    g = np.datetime64("2026-12-22") + np.arange(7).astype("m8[D]")
    S = {"gun": g} | {k: rng.standard_normal((7, 29, 144)).astype("f4") for k in ("z500", "t850", "msl", "z50")} | {"sst": np.full((7, *s.d7.SLA.shape, *s.d7.SLO.shape), np.nan, "f4")}
    with pytest.raises(ValueError, match="n_sst"):
        L.bugun(S)
    S["sst"][0] = 5                                                       # canlıda yalnız haftanın ilk günü gelmiştir
    a = L.bugun(S)
    S["z50"][0] += 99                                                     # dolaşım ve vorteks son 5 gündendir
    assert np.isfinite(a).all() and np.array_equal(a, L.bugun(S))
    assert L.benzer_durumu(S).shape == L.benzer_durumu(S, 4).shape == (40,)
    with pytest.raises(ValueError, match="kısa"):
        L.benzer_durumu(S, 5)


# --- arşivle ---------------------------------------------------------------------------------------------------------

arsiv = pytest.mark.skipif(not dj.KILIT.exists() or not s.KILITLI.exists(), reason="arşiv yok")


@arsiv
def test_kilit_ve_tek_kosu(L):
    """`yapay` düzeneği `_dog`u değiştirir; özet gerçek kaynaktan alınsın diye ayrı süreçte hesaplanır."""
    K, D = json.loads(dj.KILIT.read_text(encoding="utf-8")), json.loads(s.DUZ_KAYIT.read_text(encoding="utf-8"))
    oz = subprocess.run([sys.executable, "-c", "from araclar import sinama7j as s; print(s.kod_ozeti())"], cwd=KOK, capture_output=True, text=True).stdout.strip()
    D7 = json.loads(s.SON_KAYIT.read_text(encoding="utf-8"))
    k = L.puan["kilit"]                                                   # kod yalnız gerekçesi yazılı düzeltmeyle değişti; ilk özet ve ilk sonuç da duruyor
    assert K["ozet"] == k["ozet"] == D["ilk_ozet"] and oz == D7["ozet"] == k["duzeltme_7k"]["ozet"] and D7["onceki_ozet"] == D["ozet"] == k["duzeltme"]["ozet"] and D7["neden"] == k["duzeltme_7k"]["neden"] == s.DUZELTME_7K and D["neden"] == k["duzeltme"]["neden"] == s.DUZELTME and K["ayar"]["kume"] == y.AYAR["kume"]
    with pytest.raises(SystemExit, match="bir kez"):
        s.kilitli()
    with pytest.raises(SystemExit):
        s.kilitle()
    q, e, q7 = (json.loads(h.read_text(encoding="utf-8")) for h in (s.DUZ_SONUC, s.KILITLI, s.SON_SONUC))
    once, son = ([z["acik"] for z in s.karar(x["gelistirme"], x["kilitli"])] for x in (q, q7))
    assert K["zaman"] < e["zaman"] < q["zaman"] < q7["zaman"] and [a and b for a, b in zip(once, son)] == [z["acik"] for z in L.puan["karar"]]
    assert len(D7["fark"]) == 27 and [z["once"]["acik"] for z in D7["fark"]] == once      # önceki sayılar yanında durur
    ilk = {(z["alan"], z["pencere"]): z for z in s.karar(e["gelistirme"], e["kilitli"])}
    F = k["duzeltme"]["fark"]
    assert len(F) == 27 and all(z["ilk"] == ilk[z["alan"], z["pencere"]]["kilitli"] and z["ilk_acik"] == ilk[z["alan"], z["pencere"]]["acik"] for z in F)
    assert not [z for z in F if z["acik"] and not z["ilk_acik"]]          # düzeltme yeni bir dönem açmadı


@arsiv
def test_canli_gun(L):
    if not (KOK / ".cache/7i_ufuk/canli/2026-12-29").exists():
        pytest.skip("canlı kayıt yok")
    C = s.Canli("2026-12-29")
    for ad, a in (("s17", "t850"), ("s24", "z500"), ("s8", "z500")):
        o = C.tahmin(ad, a)
        assert np.allclose(sum(o["parca"].values()), o["yeni"], atol=2e-3) and (o["acik"] or np.array_equal(o["yeni"], o["eski"]))
        X, w = C.uyeler(ad, a)
        m = w > 0
        assert np.isclose(w.sum(), 1) and np.allclose(np.tensordot(w[m], X[m], 1), o["yeni"], atol=.02 * max(1, np.abs(o["yeni"]).max() / 10))
        if ad != "s8":
            assert np.allclose(sum(o["ic"].values()), o["aday"], atol=2e-3) and np.allclose(sum(o["parca_aday"].values()), o["aday"], atol=2e-3)
            assert len(C.ayrisma(ad, a, "aday")) == len(C.ayrisma(ad, a)) == 3
    assert C.tahmin("s8", "z500")["aday"] is None and not C.tahmin("s17", "t850")["acik"]


def test_ekrana_giden_sozlerde_motor_ve_canli_yok():
    """Belgelere giren hazır cümleler: "eski/yeni motor" yerine temel ve geliştirilen tahmin, "canlıda" yerine her sabah."""
    from pathlib import Path
    oku = lambda ad: json.loads((Path(s.__file__).parents[1] / "havadrm/analysis" / f"{ad}.json").read_text(encoding="utf-8"))
    P, E, D, K = (oku(a) for a in ("ufuk7j", "erken7k", "denetim7k", "ufuk7i"))
    L = [P["hukum"], *P["sinir"], *E["sinama"]["metin"], *E["sinama"]["sinir"], *D["ozet"]["uye"], K["kullanim"]["kapi"], *(q["neden"] for q in K["kullanim"]["bloklar"] if q["neden"]), *s.SATIR.values()]
    assert P["sinir"] == s.SINIR
    for x in L:
        k = x.lower()
        assert "motor" not in k and "canlı" not in k and "—" not in k, x


def test_uye_cumlesi_bugunun_kosularindan():
    from araclar import ufuk7j as a
    bul = lambda orta, uzun: next(x for x in a.sinirlar(s.SINIR, orta, uzun) if "16–28. günleri" in x)
    x = bul((3, 93), "yalnız iki koşu, 62 üye yetişir")
    assert x.startswith("16–28. günleri gören 93 üye üç ayrı günün koşusudur") and "50 ile 65" in x and "29–35. güne yalnız iki koşu, 62 üye yetişir." in x
    x = bul((2, 62), "yalnız bir koşu, 31 üye yetişir")
    assert "62 üye iki ayrı günün koşusudur" in x and "93" not in x and "50 ile 65" not in x and "yalnız bir koşu, 31 üye" in x
    assert "31 üye görüyor" in bul((1, 31), "hiçbir koşu yetişmez") and "gören koşu yok" in bul((0, 0), "hiçbir koşu yetişmez")
    assert len(a.sinirlar(s.SINIR, (3, 93), "")) == len(s.SINIR)
