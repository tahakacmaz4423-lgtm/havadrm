"""7J rejim motoru: sektör ile yarıkürenin aynı sonucu, yapay alanlarda bilinen cevaplar, yaşam döngüsü, sızıntısızlık, saklanan ölçekler. Ağ ve arşiv gerekmez (arşivli sınama yalnız `.cache` varsa)."""
import json
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import durum7i as d7, fizik7g as f, rejim7j as r

KOK = Path(__file__).parents[1]
GUN = np.arange(np.datetime64("2010-01-01"), np.datetime64("2010-01-13"))
LAT, LON = np.meshgrid(d7.NLA, (d7.NLO + 180) % 360 - 180, indexing="ij")


def taban():
    """Batı akışlı düzgün yükseklik ve basınç, yarıküre."""
    z = 5700 - 9 * (LAT - 35)
    return np.broadcast_to(z, (len(GUN), *z.shape)).astype("f4").copy(), np.broadcast_to(1015 - 0 * LAT, (len(GUN), *z.shape)).astype("f4").copy()


def tepe(la, lo, en_la=10., en_lo=18.):
    return np.exp(-((LAT - la) / en_la) ** 2 / 2 - (((LON - lo + 180) % 360 - 180) / en_lo) ** 2 / 2)


def normal():
    z, p = taban()
    return {"z500": r.b_al(z), "msl": r.b_al(p)}


def ham(z, p):
    return r.ham({"z500": z, "msl": p}, normal())


def test_sektor_ve_yarikure_ayni():
    """360° alandan ve yalnız sektörden aynı ölçüler çıkar; sektörün dışındaki değerler hiçbir ölçüyü değiştirmez."""
    rng = np.random.default_rng(2)
    z, p = taban()
    for _ in range(12):
        la, lo, t = rng.uniform(35, 75), rng.uniform(-180, 180), rng.integers(0, len(GUN))
        z[t:] += (rng.normal(0, 260) * tepe(la, lo)).astype("f4")
        p[t:] += (rng.normal(0, 14) * tepe(la, lo, 6, 9)).astype("f4")
    A = ham(z, p)
    B = r.ham({"z500": r.b_al(z), "msl": r.b_al(p)}, normal())
    z2, p2 = z.copy(), p.copy()
    dis = (LON < -90) | (LON > 130)
    z2[:, dis], p2[:, dis] = 9999, 900
    z2[:, d7.NLA > 80], p2[:, d7.NLA > 80] = np.nan, np.nan
    C = ham(z2, p2)
    for X in (B, C):
        for k, v in A.items():
            for a, b in (((v[q], X[k][q]) for q in v) if isinstance(v, dict) else ((v, X[k]),)):
                np.testing.assert_array_equal(a, b, err_msg=k)
    assert any(A[k]["on"].any() for k in r.BLOKAJ)


@pytest.mark.parametrize("tur,la,lo", [("gron_blok", 67, -45), ("isk_blok", 60, 20), ("ural_blok", 60, 60)])
def test_blokaj_yerinde_bulunur(tur, la, lo):
    z, p = taban()
    z += (450 * tepe(la, lo) - 250 * tepe(la - 20, lo)).astype("f4")
    H = ham(z, p)
    assert H[tur]["on"].all() and not any(H[k]["on"].any() for k in r.BLOKAJ if k != tur)
    assert np.abs(H[tur]["lo"] - lo).max() <= 5 and np.abs(H[tur]["la"] - la).max() <= 7.5
    assert not H[tur.replace("blok", "sirt")]["on"].any()                 # blokaj varken sırt ayrıca sayılmaz


def test_duz_akista_blokaj_yok_sirt_ayri():
    z, p = taban()
    assert not any(ham(z, p)[k]["on"].any() for k in r.BLOKAJ)
    H = ham(z + (150 * tepe(57.5, 20, 14, 15)).astype("f4"), p)
    assert not H["isk_blok"]["on"].any() and H["isk_sirt"]["on"].all()


def test_blokaj_sinirda_tek_bolgeye_yazilir():
    """40° doğuya oturan blokaj iki bölgeye birden yazılmaz, kaybolmaz da."""
    z, p = taban()
    z += (450 * tepe(60, 38) - 250 * tepe(40, 38)).astype("f4")
    H = ham(z, p)
    assert (H["isk_blok"]["on"].astype(int) + H["ural_blok"]["on"]).tolist() == [1] * len(GUN)


def test_kosular():
    L, M = r.kosular(np.array([[1, 1, 0, 1, 1, 1], [0, 0, 0, 0, 0, 0]], bool))
    assert L.tolist() == [[0, 2, 0, 0, 0, 3], [0] * 6] and M[0, 1] == .5 and M[0, 5] == 4


def test_zonal_ve_dolambac():
    z, _ = taban()
    b = r.b_al(z)
    d0 = r.dolambac(b)[0]
    dal = b + (120 * np.cos(np.radians(6 * f.LO))).astype("f4")
    assert r.dolambac(dal)[0] > d0 * 1.2
    assert np.isclose(r.zonal_indeks(b)[0], 9.80665 / (2 * 7.292e-5 * np.sin(np.radians(45))) * 9 / 111195, rtol=1e-3)


def test_esyukselti_boyu():
    """Düz ve eğik doğruların bilinen boyu."""
    la, lo = np.arange(60, 39.9, -2.5), np.arange(0, 40.1, 2.5)
    y = np.broadcast_to(la[:, None], (len(la), len(lo))) + 0.0
    assert np.isclose(r.boy(y, np.array(51.), la, lo), 40 * f.KM * np.cos(np.radians(51.25)), rtol=1e-6)
    x = np.broadcast_to(lo, y.shape) + 0.0
    assert np.isclose(r.boy(x, np.array(11.), la, lo), 20 * f.KM, rtol=1e-6)


@pytest.mark.parametrize("k,c", [(5, 6.0), (6, -4.0), (7, 9.0)])
def test_dalga_sayisi_ve_faz_hizi(k, c):
    t = np.arange(8)[:, None, None]
    A = np.broadcast_to(100 * np.cos(np.radians(k * (f.LO - c * t))), (8, 25, 89)).astype("f4")
    D = r.dalga(A)
    assert np.allclose(D["k"], k, atol=.25) and np.allclose(D["c"], c, atol=.4)
    v = 100 * k * 9.80665 / r._f(50) / (6371000 * np.cos(np.radians(50)))
    assert np.allclose(D["s"], v, rtol=.35)                               # süzgeç 6. dalgada 1, komşularında biraz az geçirir


def test_paket_yeri():
    A = np.broadcast_to(np.cos(np.radians(6 * f.LO)) * np.exp(-((f.LO - 30) / 20) ** 2 / 2) * 100, (3, 25, 89)).astype("f4")
    assert np.abs(r.dalga(A)["lo"] - 30).max() <= 10


def test_siklon_ve_iz():
    p = np.full((4, 25, 89), 1015., "f4")
    la, lo = np.meshgrid(f.LA, f.LO, indexing="ij")
    for t in range(4):
        p[t] -= 12 * np.exp(-((la - 37.5) / 4) ** 2 / 2 - ((lo - (15 + 5 * t)) / 5) ** 2 / 2).astype("f4")
    S = r.siklonlar(p)
    assert np.allclose(S[:, 0, 0], 37.5) and np.allclose(S[:, 0, 1], [15, 20, 25, 30]) and np.isnan(S[:, 1]).all()
    iz = r.izle(S)
    assert len(iz) == 1 and len(iz[0]) == 4
    assert np.isnan(r.siklonlar(p, np.full((25, 89), 2000.))).all()        # yüksek arazide sayılmaz
    assert np.isnan(r.siklonlar(np.full((1, 25, 89), 1010., "f4"))).all()


def test_vorteks_momentleri():
    zs = lambda q: 20000 + 900 * (1 - q)
    daire = lambda la, lo, en: np.exp(-(np.degrees(np.arccos(np.clip(np.sin(np.radians(LAT)) * np.sin(np.radians(la)) + np.cos(np.radians(LAT)) * np.cos(np.radians(la)) * np.cos(np.radians(LON - lo)), -1, 1))) / en) ** 2)
    V = r.vorteks(np.stack([zs(daire(90, 0, 20)), zs(daire(65, 40, 18)), zs(np.maximum(daire(62, 30, 13), daire(62, -150, 13)))]), 20600.)
    assert V["la"][0] > 89 and V["ar"][0] < 1.05
    assert abs(V["la"][1] - 65) < 3 and abs(V["lo"][1] - 40) < 4
    assert V["ar"][2] > 2.4
    P = r.parca_sayisi(np.stack([zs(daire(90, 0, 20)), zs(daire(65, 180, 18)), zs(np.maximum(daire(62, 30, 13), daire(62, -150, 13)))]), 20600.)
    assert P.tolist() == [1, 1, 2]


# --- yaşam döngüsü ----------------------------------------------------------------------------------------

def dizi(v, s=None, la=None, lo=None):
    v = np.array(v, bool)
    n = len(v)
    return {"var": v, "s": np.where(v, 5., 1.) if s is None else np.array(s, float), "la": np.full(n, 60.) if la is None else np.array(la, float), "lo": np.full(n, 10.) if lo is None else np.array(lo, float)}


def test_yasam_dongusu():
    s = [0, 1, 0, 2, 4, 6, 8, 6, 4, 1, 0, 0]
    v = [x >= 4 for x in s]
    e, = r.olaylar(dizi(v, s, lo=[0, 0, 0, 0, 10, 15, 20, 25, 30, 0, 0, 0]), "isk_blok", gun=GUN)
    assert (e["dogus"], e["ilk"], e["tepe"], e["son"], e["gun"]) == (2, 4, 6, 8, 5)
    assert e["buyume"] == 2 and e["sonum"] == 2 and not e["acik_bas"] and not e["acik_son"]
    assert e["hareket"]["yon"] == "doğu" and abs(e["hareket"]["km_gun"] - 5 * f.KM * .5) < 5
    assert e["ilk_t"] == "2010-01-05"


def test_bosluk_eksik_ve_sicrama():
    ol = lambda v, **k: [(e["ilk"], e["son"]) for e in r.olaylar(dizi(v, **k), "isk_blok")]
    assert ol([1, 1, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0]) == [(0, 4)]            # bir gün köprülenir, iki gün köprülenmez; kısa olay sayılmaz
    s = np.where([1, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0], 5., np.nan)
    s[6:] = 1
    v = np.isfinite(s) & (s > 3)
    assert ol(v, s=s) == [(0, 5)]                                          # eksik gün ne var ne yok
    assert ol([1] * 10, lo=[0] * 5 + [38] * 5) == [(0, 4), (5, 9)]          # merkez bir günde 2000 km sıçrarsa yeni olay
    assert r.olaylar(dizi([1] * 12), "isk_blok")[0]["acik_bas"]


def test_suren_olaylarla_ayni():
    rng = np.random.default_rng(4)
    for _ in range(50):
        d = dizi(rng.random(35) < .6)
        x = np.zeros(35, bool)
        for e in r.olaylar(d, "sib_yuk"):
            x[e["ilk"]:e["son"] + 1] = True
        assert (x == r.suren(d["var"], d["s"], d["la"], d["lo"], "sib_yuk")).all()


def test_ayri_olay():
    g = np.array(["2010-01-01", "2010-01-07", "2010-01-20", "2010-01-07", "2010-01-03"], "M8[D]")
    assert r.ayri_olay(g, np.array([1, 1, 1, 1, 0], bool)).tolist() == [0, 0, 1, 0, -1]


def test_bh():
    p = np.array([.001, .02, .2, np.nan, .9])
    assert r.bh(p, .1).tolist() == [True, True, False, False, False]
    assert not r.bh(np.array([.5, .9])).any()


def test_klim_yalniz_verilenden():
    g = np.concatenate([np.arange(np.datetime64(f"{y}-10-01"), np.datetime64(f"{y + 1}-05-16")) for y in range(1990, 2000)])
    s = 10 + 3 * np.cos(2 * np.pi * (g - g.astype("M8[Y]")).astype(int) / 365.25) + np.random.default_rng(1).normal(0, 2, len(g))
    z = r.olcekle(s, r.klim_kur(s, g), g)
    assert abs(z.mean()) < .02 and abs(z.std() - 1) < .03
    assert abs(r.yuzdelik(0., r.klim_kur(s, g)) - 50) < 4


def test_pay_ve_gidis():
    v = np.zeros((40, 35, len(r.SEKTOR)), bool)
    k = r.SEKTOR.index("ural_blok")
    v[:30, 9:16, k] = True
    var = np.ones((40, 35), bool)
    var[:, 34] = False
    P = r.pay(v, var)
    assert P[10, k] == 75 and np.isnan(P[34, k])
    g = np.datetime64("2026-12-30") + np.arange(35)
    S = [{"tur": t, "var": False, "once": None} for t in r.SEKTOR]
    G = {x["tur"]: x for x in r.gidis(P, np.full((35, len(r.SEKTOR)), 15.), g, S)}
    assert G["ural_blok"]["olusum"] == {"d": 10, "tarih": "2027-01-08"} and G["isk_blok"]["olusum"] is None
    assert len(G["ural_blok"]["gun"]) == 34
    S[k]["var"] = True
    P[:9, k] = 90
    assert {x["tur"]: x for x in r.gidis(P, np.full((35, len(r.SEKTOR)), 15.), g, S)}["ural_blok"]["cozulme"]["d"] == 17
    P[:, r.SEKTOR.index("zonal")], P[:8, r.SEKTOR.index("zonal")] = 1, 15
    z = next(x for x in r.gidis(P, np.full((35, len(r.SEKTOR)), 15.), g, S) if x["tur"] == "zonal")
    assert z["alt"]["d"] == 9 and "9. günden sonra çoğu gün normalin altında" in z["cumle"] and z["olusum"] is None


# --- saklananlar --------------------------------------------------------------------------------------------

def test_saklanan_olcek():
    V = r.yukle()
    assert r.VERI.stat().st_size < 3e6 and V.V["kislar"].tolist() == [2004, 2023]
    assert V.normal("z500", GUN).shape == (len(GUN), 25, 89) and V.normal("zn500", GUN).shape == (len(GUN), 29, 144)
    s = V.siklik("gron_blok", GUN)
    assert ((s > 0) & (s < 1)).all()
    H = r.ham({"z500": V.normal("z500", GUN), "msl": V.normal("msl", GUN)}, {a: V.normal(a, GUN) for a in ("z500", "msl")}, V.oro)
    R = r.degerlendir(H, V.K, GUN)
    assert not any(R[t]["var"].any() for t in (*r.BLOKAJ, "atl_sirt", "jet_kirilma", "rossby"))      # normalin kendisi hiçbir rejim değildir
    json.dumps(r.simdi(R, V.K, GUN), ensure_ascii=False)


def test_son_gunu_olculmeyen_duzen_bitti_sayilmaz():
    """Son günün ölçümü yoksa düzen ne "sürüyor" ne "bitti"dir; kurulduğu da söylenmez."""
    V = r.yukle()
    H = r.ham({"z500": V.normal("z500", GUN), "msl": V.normal("msl", GUN)}, {a: V.normal(a, GUN) for a in ("z500", "msl")}, V.oro)
    R = r.degerlendir(H, V.K, GUN)
    u = {k: np.array(v) for k, v in R["ural_blok"].items()}
    u["var"][-6:-1], u["s"][-6:-1], u["la"][-6:-1], u["lo"][-6:-1] = True, 9.0, 60.0, 60.0
    al = lambda q: next(x for x in r.simdi(R | {"ural_blok": q}, V.K, GUN) if x["tur"] == "ural_blok")
    a = al(u)
    assert a["var"] is False and a["once"]["son"] == str(GUN[-2])          # ölçüm var ve düzen yok: gerçekten bitti
    u["s"][-1] = np.nan
    b = al(u)
    assert b["var"] is None and b["once"] is None and b["siddet"] is None and b["cumle"] == ""
    P = np.full((35, len(r.SEKTOR)), 80.0)
    gun = GUN[-1] + np.arange(1, 36).astype("m8[D]")
    ol = lambda x: next(q for q in r.gidis(P, np.full((35, len(r.SEKTOR)), 15.0), gun, [{"tur": t, "var": False, "once": None} for t in r.SEKTOR if t != "ural_blok"] + [x]) if q["tur"] == "ural_blok")["olusum"]
    assert ol(a) and ol(b) is None


def test_puan_dosyasi_ayrimi():
    """2000–2013 tablosu yalnız o kışlardandır; sınanan hücre sayısı ve anlamlı sayısı yazılıdır."""
    j = json.loads((KOK / "havadrm/analysis/rejim7j.json").read_text(encoding="utf-8"))
    a, b = j["hata"]["hepsi"], j["hata"]["2000_2013"]
    assert b["kis"] == [2000, 2013] and b["kosu"] < a["kosu"] == 343 and a["n_test"] > 1000
    assert len(j["dogrulama"]["vaka"]) == j["dogrulama"]["isabet"][1]


def test_2013_tablosu_sonraki_kislari_gormez():
    """Sonraki kışların tahmin ve gerçeği bozulunca 2000–2013 tablosu ve önceki kışların ölçeği değişmez."""
    a7 = pytest.importorskip("araclar.rejim7j")
    rng = np.random.default_rng(3)
    K = np.repeat(np.arange(2000, 2021), 8)
    D = np.concatenate([np.datetime64(f"{y}-01-01") + 7 * np.arange(8) for y in range(2000, 2021)])
    n = len(D)
    F = {"kosu": D, "kis": K} | {a: rng.normal(0, 1, (n, 35, 2225)).astype("f4") for a in ("z500", "t850", "msl")}
    T = len(r.SEKTOR)
    R = {"var": rng.random((n, 3, 35, T)) < .3, "ham_var": rng.random((n, 3, 35, T)) < .3, "g_var": rng.random((n, 35, T)) < .3, "b_tur": np.array(a7.TT), "gecerli": np.ones(35, bool)}
    g = np.concatenate([np.arange(np.datetime64(f"{y - 1}-10-01"), np.datetime64(f"{y}-05-16")) for y in range(2000, 2021)])
    E = {"gun": g, "tur": np.array(a7.TT), "var": rng.random((len(g), len(a7.TT))) < .2}
    x = a7.hata_kume("2000_2013", F, R, E)["satir"]
    m = K > 2013
    for a in ("z500", "t850", "msl"):
        F[a][m] = 1e3
    for a in ("var", "ham_var", "g_var"):
        R[a][m] = True
    E["var"][g > np.datetime64("2013-09-01")] = True
    assert a7.hata_kume("2000_2013", F, R, E)["satir"] == x and len(x) > 100
    assert a7.egitim(2007) == (1987, 2006) and a7.egitim(a7.CANLI) == (2004, 2023) and a7.egitim(1965) == (1960, 1979)


@pytest.mark.skipif(not (KOK / ".cache/7j/rejim_era.npz").exists(), reason="arşiv yok")
def test_arsivde_bilinen_kislar():
    Z = np.load(KOK / ".cache/7j/rejim_era.npz")
    k = list(Z["tur"]).index("gron_blok")
    ay = Z["gun"].astype("M8[M]").astype(int) % 12 + 1
    m = np.isin(ay, (12, 1, 2))
    p = {w: Z["var"][m & (Z["kis"] == w), k].mean() for w in (2010, 2011, 1989, 1990, 2020)}
    assert min(p[2010], p[2011]) > .4 and max(p[1989], p[1990], p[2020]) < .2
    i = list(Z["siklik_kis"]).index(1990)
    from araclar import rejim7j as a7
    v = Z["var"].copy()
    v[Z["kis"] >= 1990] = True
    assert np.allclose(a7.siklik_kur(v, Z["gun"], (Z["kis"] < 1990) & (Z["kis"] >= 1960)), Z["siklik_once"][i])      # sıklık yalnız önceki kışlardan
