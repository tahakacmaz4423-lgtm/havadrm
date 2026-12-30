"""7K olayları: yapay dizilerde bilinen cevaplar (kopan soğuk, sistem, açık uç, kayan pencere, haftada kaybolma, derinleşme, blokaj geçişi), yüzdelik ve ısınma, sızıntısızlık. Arşivli sınamalar yalnız `.cache/7k` varsa."""
import json
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import fizik7g as f, olay7k as o, ufuk7i as u

KOK = Path(__file__).parents[1]
NB = len(o.BA)
TR = o.BA.index("turkiye")
C = {c: i for i, c in enumerate(o.SINIF)}


def bos(n, d=1):
    M = {a: np.full((d, n, NB), np.nan, "f4") for a in o.HAM}
    return M, np.zeros((d, n, NB), "f4")


def yuzde(M, A):
    """Basit ölçek: sapma −4 → %10, −6 → %5 (soğuk); öbür ölçüler görülmez."""
    X = o.tersine(M, A)
    P = {t: np.full(A.shape, np.nan, "f4") for t in X}
    P["soguk"] = np.where(np.isfinite(A), np.interp(A, (-20, -6, -4, 20), (0, 5, 10, 100)), np.nan).astype("f4")
    P["hafta"] = np.where(np.isfinite(X["hafta"]), np.interp(X["hafta"], (-20, -3, 20), (0, 10, 100)), np.nan).astype("f4")
    return P, X["hafta"]


def dok(A, pzt=None):
    M, _ = bos(A.shape[1], A.shape[0])
    P, H = yuzde(M, A)
    O = o.olaylar(P, M, A, H, pzt)
    return P, M, O


def test_parcala_bosluk_uzun_acik():
    v = np.zeros((2, 20), bool)
    v[0, [3, 4, 7, 12]] = True                                           # 4 → 7 arası iki boş gün: tek olay; 7 → 12 dört boş gün: ayrı
    v[1, [0, 1, 2, 19]] = True
    e = np.zeros_like(v)
    Q = o.parcala(v, e)
    assert Q["dizi"].tolist() == [0, 0, 1, 1] and Q["ilk"].tolist() == [3, 12, 0, 19] and Q["son"].tolist() == [7, 12, 2, 19]
    assert Q["gun"].tolist() == [3, 1, 3, 1] and Q["uzun"].tolist() == [2, 1, 3, 1]
    assert Q["acik_bas"].tolist() == [False, False, True, False] and Q["acik_son"].tolist() == [False, False, False, True]
    e[0, 9:11] = True                                                    # eksik gün boşluk sayılmaz ama soğuk da sayılmaz
    Q = o.parcala(v, e)
    assert Q["ilk"].tolist()[:1] == [3] and Q["son"].tolist()[:1] == [12] and Q["gun"][0] == 4 and Q["uzun"][0] == 2
    assert len(o.parcala(np.zeros((1, 5), bool), np.zeros((1, 5), bool))["ilk"]) == 0


def test_sistem():
    d, a, b = np.zeros(4, int), np.array([1, 9, 16, 30]), np.array([3, 10, 18, 31])
    assert o.sistemle(d, a, b, np.ones(4, bool)).tolist() == [0, 0, 0, 1]          # 5 gün ara aynı sistem, 11 gün ara ayrı
    assert o.sistemle(d, a, b, np.array([1, 0, 1, 1], bool)).tolist() == [0, -1, 1, 2]      # zayıf olay köprü kurmaz
    assert o.sistemle(np.array([0, 1]), np.array([1, 2]), np.array([1, 2]), np.ones(2, bool)).tolist() == [0, 0]


def test_soguk_olaylari_ve_haftada_kaybolma():
    A = np.full((1, 40, NB), 1.0, "f4")
    A[0, 10:12, TR] = -7                                                 # 48 saatlik kuvvetli, haftalık ortalaması −1,3: kaybolur
    A[0, 25:31, TR] = -6.5                                               # altı günlük: kaybolmaz
    P, M, O = dok(A)
    s = (O["tur"] == 0) & (O["bolge"] == TR)
    assert O["ilk"][s].tolist() == [10, 25] and O["uzun"][s].tolist() == [2, 6] and O["asil"][s].all() and O["kuvvetli"][s].all()
    assert O["kaybolur"][s].tolist() == [1, 0] and O["sistem"][s].tolist() == [0, 1]
    assert O["hafta_ort"][s][0] == pytest.approx((2 * -7 + 5) / 7, abs=1e-4) and O["giris"][s][0] == pytest.approx(8)
    assert (O["kuzeyli"][s] == -1).all() and (O["yagisli"][s] == -1).all()         # rüzgâr ve yağış yoksa "veri yok", sıfır değil
    A[0, 2:4, TR] = -7
    O = dok(A)[2]
    assert O["kaybolur"][(O["bolge"] == TR) & (O["ilk"] == 2)].tolist() == [-1]    # haftaların bir kısmı kayıt dışında: hüküm yok


def test_kayan_pencere_ve_pay():
    A = np.full((2, 36, NB), 1.0, "f4")
    A[:, 0] = np.nan
    A[0, 15:17, TR] = -5
    A[1, 1:4, TR] = -5                                                   # koşunun ilk gününde soğuk: başlangıcı bilinmiyor
    P, M, O = dok(A)
    B = o.baslangic(O, 2, 36)
    K = o.kayan(B, o.bakilir(P, M))
    k = K[0, :, TR, C["asil"]]
    assert np.flatnonzero(k == 1).tolist() == [13, 14, 15, 16, 17]
    assert not np.isfinite(k[:4]).any() and not np.isfinite(k[34:]).any()          # penceresi bütün görülmeyen gün NaN
    assert not (K[1, :, TR, C["asil"]] == 1).any()
    p = o.pencere_pay(K)
    assert p[15, TR, C["asil"]] == 50 and p[15, TR, C["s72"]] == 0 and np.isnan(p[15, TR, C["kuzey"]])


def test_yuzdelik_ve_isinma():
    S = np.arange(1000.0)
    assert o.sira(np.array([100.0, np.nan]), S)[0] == pytest.approx(10, abs=.1) and np.isnan(o.sira(np.array([1.0]), S[:50])[0])
    assert o.sira(np.array([5.0]), np.full(200, 5.0))[0] == 50           # eşitler ortadan
    g = np.concatenate([np.arange(np.datetime64(f"{y}-10-01"), np.datetime64(f"{y + 1}-05-01")) for y in range(1959, 2000)])
    rng = np.random.default_rng(1)
    T = np.repeat((.06 * (u.kis(g) - 1960) + 5 * np.cos(2 * np.pi * u.yilgun(g) / 365.25) + rng.normal(0, 3, len(g)))[:, None], NB, 1)
    w, q = 1999, u.kis(g) == 1999
    n = o.normal(o.normal_kur(g, T, w), g[q], w)
    gercek = .06 * (w - 1960) + 5 * np.cos(2 * np.pi * u.yilgun(g[q]) / 365.25)
    assert abs((n[:, 0] - gercek).mean()) < .35                          # eğimsiz normal 0,93 °C soğuk kalırdı
    T2 = T.copy()
    T2[q] -= 50                                                          # kışın kendisi normaline girmez
    assert np.array_equal(o.normal_kur(g, T2, w), o.normal_kur(g, T, w))


def test_derinlesme():
    LAT, LON = np.meshgrid(f.LA, f.LO, indexing="ij")
    cuk = lambda la, lo, d: d * np.exp(-((LAT - la) / 5) ** 2 / 2 - ((LON - lo) / 6) ** 2 / 2)
    x = np.stack([1015 - cuk(37.5, 22.5, 8), 1015 - cuk(37.5, 30, 26), 1015 - 0 * LAT]).astype("f4")[None]
    D = o.derinlesme(x, "msl", np.zeros((25, 89)))
    assert np.isnan(D[0, 0]).all() and (D[0, 2] == o.YOK).all()
    en = x[0, 0][o._uz()[np.flatnonzero(f.LA == 37.5)[0] * 89 + np.flatnonzero(f.LO == 30)[0]].reshape(25, 89)].min()
    assert D[0, 1, TR] == pytest.approx((en - x[0, 1].min()) * np.sin(np.radians(60)) / np.sin(np.radians(37.5)), rel=1e-3)
    assert D[0, 1, o.BA.index("batiavrupa")] == o.YOK
    x[0, 0] = np.nan
    assert np.isnan(o.derinlesme(x, "msl", np.zeros((25, 89)))[0, 1]).all()        # önceki gün yoksa hüküm yok
    assert (o.derinlesme(x, "msl", np.full((25, 89), 1500.0))[0, 2] == o.YOK).all()


def test_blok_gecis():
    B = np.zeros((1, 12, 3), "i1")
    B[0, 3:9, 0], B[0, 0:6, 1], B[0, :2, 2] = 1, 1, -1
    kur, coz = o.blok_gecis(B)
    assert np.flatnonzero(kur[0, :, 0]).tolist() == [3] and np.flatnonzero(coz[0, :, 0]).tolist() == [9]
    assert not kur[0, :, 1].any() and np.flatnonzero(coz[0, :, 1]).tolist() == [6] and not kur[0, :, 2].any()


def test_model_dagilimi_sizintisiz():
    """Kilitli kış kendinden sonrakini ve kendini, geliştirme kışı kendini ve kilitli kışları görmez; toplu sıralama tek tek sıralamayla aynıdır."""
    from araclar import olay7k as a
    W = np.arange(2000, 2021)
    assert W[a.ref_kis(2016, W)].tolist() == list(range(2000, 2016))
    assert W[a.ref_kis(2008, W)].tolist() == [w for w in range(2000, 2014) if w != 2008]
    rng = np.random.default_rng(3)
    S, x = rng.normal(0, 3, (700, NB)).round(1), rng.normal(0, 3, (11, NB)).round(1)
    S[:40, 2], x[3, 1] = np.nan, np.nan
    y = a._toplu_sira(x, S)
    z = np.stack([o.sira(x[:, b], S[:, b]) for b in range(NB)], 1)
    assert np.allclose(y, z, atol=1e-3, equal_nan=True)


# --- arşivli -------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def era():
    h = KOK / ".cache/7k/olay_era.npz"
    if not h.exists():
        pytest.skip("arşiv yok")
    with np.load(h) as z:
        return {k: z[k] for k in z.files}


def test_kilit_kodla_ayni(era):
    from araclar import olay7k as a
    assert json.loads((KOK / ".cache/7k/tanim_kilit.json").read_text())["kod"] == a.kod_ozeti()


def test_era_soguk_gun_payi(era):
    """Bütün kışlarda birlikte soğuk gün payı %10 çevresindedir: tanım hiçbir dönemi kayırmaz."""
    m = np.isin(era["a_gun"].astype("M8[M]").astype(int) % 12 + 1, o.KIS_AY)
    p = 100 * np.nanmean(era["a_p_soguk"][m] <= 10, 0)
    assert (np.abs(p - 10) < 1.2).all()


def test_bilinen_sistemler(era):
    """Kaynaklı soğuklar (Demirtaş 2017; Anagnostopoulou ve ark. 2017; Kautz ve ark. 2020) bağımsız sistem olarak bulunur."""
    S = {k[4:]: v for k, v in era.items() if k.startswith("a_s_")}
    for b, i, s in (("turkiye", "2012-01-25", "2012-02-12"), ("turkiye", "2017-01-05", "2017-01-12"), ("balkanlar", "2017-01-05", "2017-01-12"), ("batiavrupa", "2018-02-22", "2018-03-03")):
        assert ((S["bolge"] == o.BA.index(b)) & (S["ilk_t"] <= np.datetime64(s)) & (S["son_t"] >= np.datetime64(i))).any(), (b, i)


@pytest.mark.parametrize("ad", ["gefsr", "ecr", "ec", "ge"])
def test_model_dosyasi(era, ad):
    """Pay, pencerelerin ortalamasıdır; olay dökümü bayraklarla uyuşur; olağan pay kendi kışını görmez."""
    h = KOK / f".cache/7k/olay_{ad}.npz"
    if not h.exists():
        pytest.skip("arşiv yok")
    with np.load(h) as z:
        r_, W = 3, z["kis"]
        P, pay, ol, bit, p = z["pencere"][r_].astype("f4"), z["pay"], z["olagan"], z["bayrak"][r_], z["p_soguk"][r_]
        O = {k[2:]: z[k][z["o_kosu_no"] == r_] for k in z.files if k.startswith("o_")}
        D = z["kosu"]
    P[P < 0] = np.nan
    assert np.allclose(o.pencere_pay(P), pay[r_], equal_nan=True, atol=1e-3)
    e = np.flatnonzero((O["tur"] == 0))
    assert (bit[O["uye"][e], O["tepe"][e], O["bolge"][e]] & 1).all() and (p[O["uye"][e], O["tepe"][e], O["bolge"][e]] <= 1000).all()
    from araclar import olay7k as a
    if ad in ("gefsr", "ecr"):
        i = int(np.flatnonzero(W == 2016)[4])
        q = pay.copy()
        q[W >= 2016] = np.nan                                            # 2016 ve sonrası silinse de 2016'nın olağanı değişmez
        assert np.allclose(a.olagan(D[i:i + 1], D, q)[0], ol[i], equal_nan=True, atol=1e-3)
        s = slice(11, 32)
        assert abs(np.nanmean(pay[:, s, TR, C["asil"]]) - np.nanmean(ol[:, s, TR, C["asil"]])) < 1


def test_json_ve_veri():
    h = KOK / "havadrm/analysis/olay7k.json"
    J = json.loads(h.read_text())
    assert J["kod_ayni"] and set(J["siklik"]) == {"gefsr", "ecr", "ec", "ge"}
    v = KOK / "havadrm/data/olay7k.npz"
    assert v.stat().st_size < 4e6
    with np.load(v) as z:
        assert z["esik"].shape[1:] == (2, NB) and (z["esik"][:, 0] < z["esik"][:, 1]).all() and np.isfinite(z["olagan"][:, 12:31, TR, C["asil"]]).all()
