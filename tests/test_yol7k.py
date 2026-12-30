"""7K yön senaryoları: akın ve birincil yön, dönem üyesi, ayırıcı (rastgelede şans, işaretlide yüksek), yapay rüzgârda güzergâh, uyum sınırı, güzergâhın hiçbir zaman kesin yazılmaması. Arşivli sınamalar yalnız `.cache/7k` varsa."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import fizik7g as f, yol7k as y

KOK = Path(__file__).parents[1]
A7 = KOK / ".cache/7k"
arsivli = pytest.mark.skipif(not (A7 / "yol_2026-12-29.json").exists(), reason="7K arşivi yok")


def akin(L, n=40, d=1):
    """L: (dizi, bölge, ilk, son, yüzdelik[, açık]) → akın tablosu."""
    P = np.full((d, n, 5), 50.0)
    for q in L:
        P[q[0], q[2]:q[3] + 1, q[1]] = q[4]
    X = np.array([(*q[:4], q[5] if len(q) > 5 else 0) for q in L])
    return y.akinlar(X[:, 0], X[:, 1], X[:, 2], X[:, 3], X[:, 4].astype(bool), P)


def test_akin_zinciri_ve_birincil_yon():
    A = akin([(0, 2, 5, 7, 5), (0, 3, 7, 12, 2), (0, 4, 9, 10, 5)])
    assert len(A["dizi"]) == 1 and A["yon"][0] == 3 and A["bas"][0] == 5 and A["gun"][0] == 7
    assert A["ilk"][0].tolist() == [-1, -1, 5, 7, 9] and A["yuk"][0, 3] == pytest.approx(6 * .8)
    assert len(akin([(0, 0, 5, 6, 5), (0, 3, 15, 16, 5)])["dizi"]) == 2   # on gün sonra başlayan yeni akındır
    assert len(akin([(0, 0, 5, 6, 5), (0, 1, 8, 9, 5), (0, 2, 11, 12, 5)])["dizi"]) == 1  # ardışık başlangıçlar zinciri sürdürür
    assert len(akin([(0, 0, 5, 6, 5), (1, 0, 5, 6, 5)], d=2)["dizi"]) == 2  # üyeler karışmaz
    assert len(y.akinlar(*[np.zeros(0, int)] * 4, np.zeros(0, bool), np.zeros((1, 5, 5)))["dizi"]) == 0


def test_uzun_soguk_yuku_on_gunle_sinirli():
    assert akin([(0, 0, 5, 30, 0)])["yuk"][0, 0] == pytest.approx(y.YUK_GUN)


def test_sira_ve_gidis():
    g = lambda *a: y.sira_adi(np.array(a))
    assert g(-1, -1, 3, 6, 8) == ("balkanlar>turkiye>kafkasya", "batıdan doğuya")
    assert g(9, 6, 3, -1, -1)[1] == "doğudan batıya" and g(-1, -1, 3, 4, -1)[1] == "aynı anda"
    assert g(-1, -1, -1, 4, -1) == ("turkiye", "tek bölge")


def test_donem_uyesi_en_buyuk_akin_ve_acik_bas():
    A = akin([(0, 0, 5, 6, 5), (0, 3, 20, 25, 1), (1, 1, 6, 9, 1, 1)], d=3)
    B = np.zeros((3, 40, 5), bool)
    B[0, 5, 0] = B[0, 20, 3] = True
    q = y.donem_uyeleri(A, 3, 0, 30, B)
    assert q["yon"].tolist() == [3, -1, -1] and q["akin_sayisi"].tolist() == [2, 0, 0]   # başı görülmeyen ve hiç olmayan üye sayılmaz
    assert q["ulasan"][0].tolist() == [True, False, False, True, False]
    assert y.donem_uyeleri(A, 3, 0, 10, B)["yon"][0] == 0


def test_pay_hatasi_ornekleme_payini_cikarir():
    R = np.random.default_rng(1).choice(5, (400, 10), p=[.3, .2, .2, .2, .1])
    p, s2 = y.pay_hatasi(R, 10)
    assert abs(p[0] - .3) < .03 and s2.max() < .004
    assert abs(y.fark_z(np.full(5, .3), np.full(5, .2), np.zeros(5), 100)[0] - .1 / .04) < 1e-9


def test_ayirici_sans_ve_isaret():
    g = np.repeat(np.arange(60), 5)
    R = np.random.default_rng(3)
    t = R.integers(0, 5, 300)
    X = R.normal(size=(300, 8))
    assert abs(y.dengeli(t, y.capraz(X, t, g).argmax(1)) - 20) < 8
    X[np.arange(300), t] += 3
    assert y.dengeli(t, y.capraz(X, t, g).argmax(1)) > 75
    K = y.oruntu(g, 10)
    assert all(len(np.unique(K[g == k])) == 1 for k in range(60)) and (np.diff(K) >= 0).all()   # bir kış iki kata bölünmez


def test_kis_etkisi_sizmaz():
    """Yalnız kışa özgü bir imza, kış dışarıda bırakılınca başarı getirmez."""
    R = np.random.default_rng(5)
    g = np.repeat(np.arange(50), 8)
    t = np.repeat(R.integers(0, 5, 50), 8)
    X = R.normal(size=(50, 12))[g] + .1 * R.normal(size=(400, 12))
    assert y.dengeli(t, y.capraz(X, t, g).argmax(1)) < 38


def test_kume_fark_kisi_birim_sayar():
    R = np.random.default_rng(0)
    g = np.repeat(np.arange(40), 20)
    x = R.normal(size=40)[g] + .1 * R.normal(size=800)
    p = [y.kume_fark(R.normal(size=40)[g], h[g], ~h[g], g)[1] for h in (R.random(40) < .5 for _ in range(200))]
    assert np.mean(np.array(p) < .05) < .12
    assert y.kume_fark(x + 5 * (g < 20), g < 20, g >= 20, g)[1] < 1e-6


def test_dilim_yonleri():
    k, km = y.dilim(np.full(4, 40.0), np.full(4, 30.0), np.array([50, 40, 40, 30.0]), np.array([30, 10, 50, 30.0]))
    ad = list(y.DILIM)
    assert [ad[i] for i in k] == ["kuzey", "batı-kuzeybatı", "kuzeydoğu-doğu", "güney"] and km[0] == pytest.approx(10 * f.KM, rel=1e-3)


@pytest.mark.parametrize("u,v,ad", [(0, -10, "kuzey"), (10, 0, "batı-kuzeybatı"), (-10, 0, "kuzeydoğu-doğu"), (0, 0, "belirsiz")])
def test_duzgun_ruzgarda_guzergah(u, v, ad):
    U = np.full((2, 8, 25, 89), float(u), "f4")
    k, _ = y.yorunge_yonu(U, np.full_like(U, v), np.array([0, 1]), np.array([5, 5]), np.array([3, 2]))
    assert k.tolist() == [[*y.DILIM, "belirsiz"].index(ad)] * 2


def test_guzergah_verisiz_izlenmez():
    U = np.full((1, 8, 25, 89), np.nan, "f4")
    assert y.yorunge_yonu(U, U, np.array([0]), np.array([5]), np.array([3]))[0][0] == -1
    assert y.kapi(U, U, np.array([0]), np.array([5]))[0] == -1


def test_kapi_tek_ve_belirsiz():
    S, V = np.zeros((1, 8, 25, 89), "f4"), np.zeros((1, 8, 25, 89), "f4")
    (a, b), (c, d) = list(f.KAPI.values())[2]
    m = (f.LA[:, None] >= a) & (f.LA[:, None] <= b) & (f.LO >= c) & (f.LO <= d)
    S[..., m], V[..., m] = -8, -10
    assert y.kapi(S, V, np.array([0]), np.array([5]))[0] == 2
    assert y.kapi(np.full_like(S, -8), np.full_like(V, -10), np.array([0]), np.array([5]))[0] == 4


def test_uyum_ve_sinir():
    R = np.random.default_rng(2)
    a, g = R.integers(0, 4, 600), np.repeat(np.arange(60), 10)
    b = np.where(R.random(600) < .5, a, R.integers(0, 4, 600))
    u, k = y.uyum(a, a, g), y.uyum(a, b, g)
    assert u["uyum"] == 100 and u["kappa"] == 1 and y.yeter(u) and not y.yeter(k) and .4 < k["kappa"] < .6
    assert not y.yeter({"n": 5}) and not y.yeter({"uyum": 81, "kappa": .7, "aralik": [73, 88]})   # alt sınır da gerekir


def test_guzergah_hicbir_zaman_kesin_degil():
    assert {y.durum(v, a, b) for v in range(1, 36) for a in (0, 1) for b in (0, 1)} == {"belirlenemedi", "gerçek rüzgârla", "türetilmiş rüzgârla eğilim"}
    assert {y.durum(v, a, b) for v in range(16, 36) for a in (0, 1) for b in (0, 1)} == {"belirlenemedi"}
    assert y.durum(10, False, False) == "belirlenemedi"


def test_kosullar_bicim_ve_eksik():
    z = np.broadcast_to(5800 - 12 * (f.LA[:, None] - 20), (3, 25, 89)).astype("f4").copy()
    s = np.zeros((3, 25, 89), "f4")
    s[:, (f.LA >= 45) & (f.LA <= 57.5)] = 0
    s[0][np.ix_((f.LA >= 45) & (f.LA <= 57.5), (f.LO >= -10) & (f.LO <= 10))] = 100
    K = y.kosullar({"z500": s, "t850": s}, z + s)
    assert K.shape == (3, len(y.KOSUL)) and K[0, y.KOSUL.index("z_bati")] == pytest.approx(100, abs=1)
    assert np.isnan(K[:, [y.KOSUL.index(k) for k in y.BASINC + y.RUZGAR]]).all()    # girdi yoksa doldurulmaz
    assert abs(K[0, y.KOSUL.index("sirt_lo")]) <= 10
    assert y.kosullar({"z500": s[:0], "t850": s[:0]}, z[:0]).shape == (0, len(y.KOSUL))


def test_hizala_disari_tasmaz():
    X = np.arange(10, dtype="f4")[None, :, None, None] * np.ones((1, 10, 25, 89), "f4")
    q = y.hizala(X, np.array([0]), np.array([4]), (-5, -1, 0, 6))[0, :, 0, 0]
    assert np.isnan(q[[0, 3]]).all() and q[1:3].tolist() == [3, 4]


def test_bilesik_rastgelede_gecmez():
    R = np.random.default_rng(4)
    Y = np.repeat(np.repeat(R.normal(size=(12, 2, 5, 18)), 5, 2), 5, 3)[:, :, :25, :89]
    assert y.bilesik(Y, Y)[2].mean() < .1 and y.bilesik(Y + 3, Y + 3)[2][:, 2:20].any()
    assert not y.bilesik(Y[:3] + 9, Y[:3] + 9)[2].any()                   # üye az


def test_yer_basinci():
    assert y.msl_z1000(np.zeros(1), np.zeros(1))[0] == pytest.approx(1000) and y.msl_z1000(np.array([100.0]), np.array([5.0]))[0] == pytest.approx(1012.3, abs=.3)


# --- arşivli ----------------------------------------------------------------------------------------------------------

@arsivli
def test_kilitten_sonra_kod_degismedi():
    from araclar import yol7k as a
    assert json.loads((A7 / "yol_kilit.json").read_text())["kod"] == a.kod_ozeti()


@arsivli
@pytest.mark.parametrize("gun", ["2026-12-29", "2026-12-27", "2026-11-26"])
def test_gun_dosyalari(gun):
    q = json.loads((A7 / f"yol_{gun}.json").read_text())
    with np.load(A7 / f"yol_{gun}.npz") as z:
        for d in (q["donem"][a] for a in q["donem"]):
            if not d["yon"]:
                continue
            assert sum(x["uye"] for x in d["yon"].values()) + d["akinsiz"]["uye"] == d["uye"] == sum(k["uye"] for k in d["kosu"] if k["havuzda"])
            for b, x in d["yon"].items():
                assert x["ulasan"]["uye"] >= x["uye"] and sum(k["uye"] for k in x["kosular"]) == x["uye"]
                if x["uye"]:
                    assert x["guzergah"]["kesin"] is False and (d["vade"][1] <= y.SON_GERCEK or x["guzergah"]["durum"] == "belirlenemedi")
                    assert len(z[f"{d['npz']}/{b}_uye"]) == x["uye"]
                assert ("gelisim" in x) == (x["uye"] >= y.EN_AZ_UYE)
                if "gelisim" in x:
                    k = f"{d['npz']}/{b}_"
                    assert z[k + "z500"].shape == (14, 25, 89) and np.unpackbits(z[k + "z500_gecti"])[:14 * 25 * 89].size == 14 * 25 * 89
                    m = z[k + "msl_mutlak"][10] / 50 + 1000
                    assert 940 < m.min() < m.max() < 1080


@arsivli
def test_metinler():
    s = (A7 / "yol_2026-12-29.json").read_text() + (A7 / "yol_2026-11-26.json").read_text() + (A7 / "yol_2026-12-27.json").read_text()
    L = [t for q in re.findall(r'"metin":(\[.*?\]|".*?")', s) for t in (json.loads(q) if q[0] == "[" else [json.loads(q)])]
    assert len(L) > 200
    for t in L:
        assert not re.search(r"olasılı|uyarı|alarm|—|\bnan\b", t, re.I) and not re.search(r"\d\.\d", t), t


def test_ozet_dosyasi():
    q = json.loads((KOK / "havadrm/analysis/yol7k.json").read_text())
    assert q["kod_ayni"] and set(q["canli"]) == {"2026-12-29", "2026-12-27", "2026-11-26"}
    assert all(q["ruzgar"]["gecti"][b] is False for b in y.YON)
    d = q["canli"]["2026-12-29"]["15 Ocak–2 Şubat"]
    assert not any(x["belirgin"] for x in d["yon"].values()) and all(x["guzergah"]["durum"] == "belirlenemedi" for x in d["yon"].values())
