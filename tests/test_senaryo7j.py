"""7J fiziksel senaryo çözümlemesi: yanıtı bilinen yapay alanlar; ayrıştırmanın koşular arası farkı üye farkı sanmaması; yanlış alarm oranı."""
import json
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import fizik7g as f, senaryo7j as d, ufuk7i_senaryo as s

KOK = Path(__file__).resolve().parents[1] / ".cache/7j"
OLCU = pytest.mark.skipif(not all((KOK / a).exists() for a in ("senaryo_ref.npz", "rejim_gefsr.npz")), reason="GEFS yeniden tahmin ölçüleri yok")
LA2, LO2 = np.meshgrid(f.LA, f.LO, indexing="ij")
ORO = np.zeros((25, 89))


def tumsek(la, lo, g, en=8.0, boy=10.0):
    return g * np.exp(-((LA2 - la) / en) ** 2 - ((LO2 - lo) / boy) ** 2)


def test_donem_ve_onceki():
    assert d.onceki(17, 23) == (10, 16) and d.onceki(16, 21) == (10, 15) and d.onceki(11, 15) == (6, 10)
    X = np.ones((3, 35, 25, 89)) * np.arange(1, 36)[None, :, None, None]
    X[1, 21:] = np.nan
    X[2, 19:] = np.nan
    P = d.donem(X, 17, 23)
    assert P[0, 0, 0] == 20 and P[1, 0, 0] == 19 and np.isnan(P[2]).all()      # iki eksik gün olur, dört olmaz


def test_turetilmis_ruzgar_jeostrofiktir():
    """850 hPa'da düzgün batı akışı veren basınç alanı: 6,5 °C/km ile yükseklik ve rüzgâr elle hesapla aynı."""
    z = d.z850(np.array([850.0, 1013.25]), np.array([0.0, 0.0]))
    assert z[0] == 0 and 1390 < z[1] < 1470
    fc = 2 * 7.292e-5 * np.sin(np.radians(f.LA))
    y = np.cumsum(10 * fc / 9.80665 * 2.5 * 111195)                       # güneye doğru artan yükseklik: 10 m/s batılı
    u, v = d.jeostrofik(np.repeat(y[:, None], 89, 1))
    assert np.allclose(u[2:-2], 10, atol=.6) and np.allclose(v, 0, atol=1e-6)
    H = d.ruzgar_olc(*(np.random.default_rng(1).normal(size=(4, 40, 25, 89)) * np.array([5, 3, 1, 1])[:, None, None, None] + np.array([1013, 0, 0, 0])[:, None, None, None]), ORO)
    assert not any(x["yeter"] for x in H.values())                       # ilgisiz rüzgâr ölçütü geçmez


def test_merkezler_ve_degisimi():
    p = 1013 + tumsek(50, 10, 20) - tumsek(65, -25, 25)
    q = 1013 + tumsek(50, 20, 14) - tumsek(65, -25, 25)
    M = d.merkez_eslestir(d.merkezler(p, ORO), d.merkezler(q, ORO))
    Y = next(x for x in M if x["tur"] == "Y")
    assert (Y["la"], Y["lo"]) == (50, 10) and Y["degisim_hpa"] == pytest.approx(6, abs=.5) and Y["kayma_yon"] == "batı" and 650 < Y["kayma_km"] < 780
    A = next(x for x in M if x["tur"] == "A" and x["la"] == 65)
    assert A["kayma_km"] == 0 and A["hpa"] == pytest.approx(988, abs=.5)
    U = np.stack([p, p, q, np.full_like(p, 1013.0)])
    assert d.merkez_payi(U, np.array([.25] * 4), Y) == 75 and d.merkez_payi(U, np.array([.5, .5, 0, 0]), Y) == 100
    yuk = np.where((LA2 == 65) & (LO2 == -25), 2000, 0)
    assert not any(x["tur"] == "A" and x["la"] == 65 for x in d.merkezler(p, yuk))


def test_dag_yanindaki_yuksek_isaretlenir_ve_eslesmez():
    p = 1013 + tumsek(50, 10, 20)
    dag = np.where((LA2 == 47.5) & (LO2 == 12.5), 1600, 0)
    assert next(x for x in d.merkezler(p, dag) if x["tur"] == "Y")["yuksek_yer"] and not next(x for x in d.merkezler(p, dag * .8) if x["tur"] == "Y")["yuksek_yer"]
    assert any(x["tur"] == "A" and not x["yuksek_yer"] for x in d.merkezler(2026 - p, dag))      # alçakta yalnız kendi yüksekliği sayılır


def test_yer_adlari():
    assert [d.yer(a, o) for a, o in ((40, 100), (30, 112.5), (52.5, 95), (47.5, 90), (45, 87.5), (72.5, 100), (55, 75))] == ["Çin'in kuzeybatısı", "Çin", "Güney Sibirya", "Moğolistan", "Çin'in kuzeybatısı", "Taymır çevresi", "Sibirya'nın batısı"]
    M = d.adsiz()
    assert M[0, 85] and not M[(LA2 >= 35) & (LA2 <= 70) & (LO2 >= -10) & (LO2 <= 60)].any()
    R = {"fark": np.full((1, 25, 89), 40.0), "gecti": np.ones((1, 25, 89), bool), "t": np.where(M, 9.0, 3.0)[None]}
    assert all(not M[int((80 - x["la"]) / 2.5), int((x["lo"] + 90) / 2.5)] for x in d.guclu_yerler(R, ("z500",)))
    y = {"fark": np.full((1, 25, 89), 5.0), "gecti": R["gecti"], "t": np.where((LA2 == 45) & (LO2 == 55), 9.0, 3.0)[None]}
    assert (lambda q: (q["la"], q["lo"]))(d.guclu_yerler(y, ("t850",))[0]) == (45, 55) != (lambda q: (q["la"], q["lo"]))(d.guclu_yerler(y, ("t850",), haric_t850=((27.5, 52.5), (0, 65)))[0])


def test_tasinim_gercek_ruzgari_izler():
    q = {"deger": .3, "normal": .6, "gercek": -.4}
    assert d.tasinim_soz(q, 80) == "günde 0,4 °C soğutan yönde (olağandan 0,3 °C daha soğutan)" and d.tasinim_soz(q, 40).startswith("günde 0,3 °C ısıtan") and d.tasinim_soz({"deger": .02, "normal": .0, "gercek": None}, 80) == "sıfıra yakın (olağan düzeyde)"


@pytest.mark.skipif(not (KOK / "senaryo_isinma.npz").exists(), reason="arşiv yok")
def test_olagan_pay_isinmaya_tasinir():
    e = d.isinma(np.datetime64("2026-12-29"))
    R = d.Ref(np.datetime64("2026-12-29"))
    with np.load(KOK / "senaryo_ref.npz") as z:
        ham = z["C"][np.isin(z["kosu"].astype("M8[D]"), R.kosu)]
    assert e.shape == (8,) and (0 < e).all() and (e < .15).all() and np.nanmin(R.C - ham) > 0
    assert R.guzergah(24, 30)["turkiye"]["pay"] < 100 * (ham[:, :, 23:30, 2] <= d.SOGUK).any(2).mean() - 5


def test_eksenler_kayma():
    dalga = lambda k: 5500 + 80 * np.cos(np.radians(6 * (LO2 - k)))
    E = d.eksen_eslestir(d.eksenler(dalga(10)), d.eksenler(dalga(0)))
    S = min((x for x in E if x["tur"] == "sırt"), key=lambda x: abs(x["lo"] - 10))
    assert S["lo"] == 10 and S["kayma"] == 10 and len(S["iz"]) >= 14 and abs(S["guc_degisim"]) <= 1
    assert min(abs(x["lo"] - 40) for x in E if x["tur"] == "oluk") <= 2.5
    assert d.eksenler(np.full((25, 89), 5500.0)) == []


def test_rezerv_ve_esicaklik():
    T = np.repeat((-5 - (f.LA - 50))[:, None], 89, 1)                     # −5 °C tam 50° K'de
    S = tumsek(55, 40, -8)
    R = d.rezerv(S, T + S, np.stack([S, S * .2]), np.array([.5, .5]))
    assert (R["la"], R["lo"]) == (55, 40) and R["pay"] == 50 and R["sapma"] < -6
    assert d.esicaklik(T) == pytest.approx(50)


def test_guzergah_girisleri():
    C = np.full((3, 35, 4), 1.0)
    C[0, 17:19, 2] = -6
    C[0, 21, 2] = -5                                                      # aynı üyenin ikinci girişi
    C[1, 15:18, 2] = -6                                                   # dönem başlamadan girmiş, dönemde sürüyor
    G = d.guzergah(C, np.ones(3) / 3, 17, 23, {k: {"pay": 10, "gun_pay": 5} for k in d.GUZERGAH})
    assert G["turkiye"]["pay"] == 67 and G["turkiye"]["cok_giris"] == 33 and G["turkiye"]["giris"] == pytest.approx(.67) and G["italya"]["pay"] == 0
    assert d.girisler(C[0, :, 2], 17, 23) == [18, 22] and d.girisler(C[1, :, 2], 17, 23) == []
    K = np.full((3, 35, 4), 0.0)
    K[0, 15:21, 1] = -9
    q = d.gelis_kapisi(K, C[..., 2], np.ones(3), 17, 23)
    assert q["balkan"] == 100 and q["giris"] == 2
    assert d.SOGUK == s.SOGUK and list(d.GUZERGAH) == ["italya", "balkanlar", "turkiye", "kafkasya"]


def test_tabakali_kosu_farkini_uye_farki_sanmaz():
    """Koşuların ortalaması ayrı, ulaşan üyeler bir koşuda yoğun: koşu içi fark sıfırdır; düz fark değildir."""
    r = np.random.default_rng(0)
    t, g = np.repeat([0, 1], 40), np.zeros(80)
    g[:20], g[40:44] = 1, 1
    X = r.normal(size=(80, 500)) + np.where(t == 0, 5, 0)[:, None]
    D, T, sd = d.tabakali(X, g[None], t)
    assert abs(D.mean()) < .1 and abs(T.std() - 1) < .1 and sd == 77
    assert X[g == 1].mean() - X[g == 0].mean() > 2
    E = d.etiketler(g, t, 50, r)
    assert (E[:, t == 0].sum(1) == 20).all() and (E[:, t == 1].sum(1) == 4).all()


def _uye(n=60, gun=35, tohum=0):
    r = np.random.default_rng(tohum)
    k = r.normal(size=(n, gun, 1, 7, 12))
    return np.repeat(np.repeat(k, 4, 3), 8, 4)[:, :, 0, :25, :89].astype("f4")


def test_ayrisma_gununu_ve_yerini_bulur():
    X, t, g = _uye(), np.repeat([0, 1, 2], 20), np.arange(60) % 4 == 0
    X *= 10
    X[g, 9:] += tumsek(60, 60, 60).astype("f4")                            # fark 10. günden başlar, Ural'da
    A = d.ayrisma({"z500": X}, g, np.ones(60, bool), t, 17, 23, 200)
    assert A["bas"] == 20 and A["d"] == 10 and A["p"][20][0] < .02
    y = d.guclu_yerler({q: A[q][9] for q in ("fark", "gecti", "t")}, ("z500",))[0]
    assert abs(y["la"] - 60) <= 7.5 and abs(y["lo"] - 60) <= 12.5 and y["fark"] > 40


def test_ayrisma_yanlis_alarm():
    t = np.repeat([0, 1, 2], 20)
    n = sum(d.ayrisma({"z500": _uye(tohum=k)[:, :23]}, np.random.default_rng(k).random(60) < .25, np.ones(60, bool), t, 17, 23, 100)["d"] is not None for k in range(40))
    assert n <= 6                                                         # beklenen 2; %5 sınamada 40 denemede 7 ve üstü binde beşin altındadır
    A = d.ayrisma({"z500": _uye()}, np.arange(60) < 3, np.ones(60, bool), t, 17, 23, 20)
    assert A["d"] is None and A["p"] == {}                                # üç üyeyle karşılaştırma yapılmaz


def test_duyarlilik_gercek_isareti_bulur_gurultuyu_gecirmez():
    X, t = _uye(90, 3, 5), np.repeat([0, 1, 2], 30)
    r = np.random.default_rng(1)
    y = X[:, 1, 8, 20] * 2 + r.normal(size=90) + 10 * t
    q = d.duyarlilik({"z500": X}, y, t, n=100)
    assert q["gecti"] and q["capraz"]["r"] > .3
    o = q["ozellik"][0]
    assert o["gun"] == 2 and abs(o["la"] - f.LA[8]) <= 10 and o["ust_sonuc"] > o["alt_sonuc"]
    G = [d.duyarlilik({"z500": _uye(90, 3, 50 + k)}, r.normal(size=90), t, n=60) for k in range(12)]
    assert sum(x["gecti"] for x in G) <= 3 and all(not x["ozellik"] for x in G if not x["gecti"])


def test_yakinlik():
    D, M = tumsek(60, 0, 10), tumsek(40, 40, 3)
    assert d.yakinlik(D, M, M + D) == pytest.approx(1) and d.yakinlik(D, M, M) == pytest.approx(0)


def test_yon_ve_yazim():
    assert d.yon({"la": 50, "lo": 10}, {"la": 50, "lo": 30}) == "doğu" and d.yon({"la": 50, "lo": 10}, {"la": 50, "lo": 10}) is None
    assert d.yon_adi(10, 0) == "batı" and d.yon_adi(-5, -5) == "kuzeydoğu"
    assert d.sayi(-0.04) == "0,0" and d.sayi(-2.25, 1) == "−2,3" and d.sayi(1.15) == "1,2" and d.sayi(3, 1, True) == "+3,0"
    assert d.belirgin(60, 20, 30) == 1 and d.belirgin(22, 20, 30) == 0 and d.belirgin(1, 40, 30) == -1


@pytest.mark.parametrize("gun", ["2026-12-29", "2026-12-27", "2026-11-26"])
def test_canli_dosya(gun):
    p = d.canli_dosya(gun)
    if not p.exists():
        pytest.skip("canlı çözümleme yok")
    y = json.loads(p.read_text())
    m = p.read_text()
    assert "nan" not in m.lower().split() and "—" not in m
    for ad, o in y["donem"].items():
        a, b = o["vade"]
        P = [x["pay"] for x in o["senaryo"]]
        assert not P or (abs(sum(P) - 1) < .02 and o["senaryo"][0]["ana"] and P == sorted(P, reverse=True))
        for x in [o["havuz"], *o["senaryo"]]:
            assert [q["baslik"] for q in x["satir"]] == ["Basınç merkezleri", "Sırt ve oluk", "Soğuk hava rezervi", "Sıcaklık taşınımı", "Jet akımının yönlendirmesi", "Blokajın sürekliliği", "Akdeniz ve Karadeniz", "Soğuğun güzergâhları"]
            assert set(x["guzergah"]) == set(d.GUZERGAH) and all(0 <= q["pay"] <= 100 for q in x["guzergah"].values())
            if p.parent.name == "7k":                                     # hiçbir pay, üye sayısıyla sınanmış gibi durmaz
                assert all(2 <= q["etkin"] < 45 for q in [*x["guzergah"].values(), *x["blokaj"].values()]) and all(q["p"] <= .05 if q["belirgin"] else q["p"] >= .05 for q in x["guzergah"].values())
        for k in ("esik", "ceyrek"):
            q = o["ayrisma"][k]
            if q.get("d"):
                assert q["d"] <= (a + b) // 2 and all(q["p"][str(g)][0] <= d.ALFA for g in range(q["d"], (a + b) // 2 + 1)) and (q["d"] == 1 or q["p"][str(q["d"] - 1)][0] > d.ALFA)
        assert o["duyarlilik"]["gecti"] or not [q for q in y["izle"]["liste"] if q["donem"] == ad]


def kosular(n=31, g=(1., 2., 3.)):
    return np.full(n * len(g), 1.0), np.repeat(np.arange(len(g)), n), np.repeat(np.array(g), n)


def sahte(ic, r7):
    O = d.Oynaklik.__new__(d.Oynaklik)
    O.tur, O.olcum = ["gron_blok"], lambda tur, a, L: {"ic": np.array([ic]), "r7": r7, "sd": np.array([40.])}
    return O


def test_bagimsiz_uye_karsiligi():
    """Koşular tam bağımlıysa 1/ic'ye, bağımsızsa üye sayısına gider; bağıntı büyüdükçe azalır."""
    K = d.kosulara(*kosular())
    assert K["n"].tolist() == [31, 31, 31] and K["P"] == pytest.approx([1 / 3] * 3) and K["g"].tolist() == [1, 2, 3]
    N = lambda ic, r7: float(sahte(ic, r7).etkin("gun", 17, 23, K)[0])
    assert N(1e-9, 1) == pytest.approx(93, abs=.01) and N(.1, 1) == pytest.approx(1 / (.1 + .9 / 93)) and N(.05, .7) > N(.1, .7) > N(.1, 1) > N(.3, 1)
    v = kosular()[0]
    v[:62] = 0
    assert d.kosulara(v, *kosular()[1:])["n"].tolist() == [31]            # ağırlığı olmayan koşu sayılmaz


def test_soguk_payi_bagimli_kosularda_sinanir():
    v, t, g = kosular()
    x = np.zeros(93, bool); x[:8] = x[31:39] = x[62:71] = True            # %27, olağan %18: bağımsız 93 üyede belirgin, bağımlı koşularda değil
    y, z = sahte(.005, 1).soguk(x, v, t, g, 17, 23, 18.), sahte(.12, .8).soguk(x, v, t, g, 17, 23, 18.)
    assert y["belirgin"] == 1 and y["etkin"] > 60 and z["belirgin"] == 0 and z["etkin"] < 25 and z["p"] > .1
    assert sahte(.12, .8).soguk(np.ones(93, bool), v, t, g, 17, 23, 18.)["belirgin"] == 1 and sahte(.12, .8).soguk(~np.ones(93, bool), v, t, g, 17, 23, 40.)["belirgin"] == -1


def test_iki_gunun_farkinda_ortak_kosu_dusurulur():
    """İki havuz aynı koşulardan oluşuyorsa fark yoktur; ayrı koşu sayısı arttıkça sıradan fark büyür."""
    v, t, g = kosular()
    A, B, C = d.kosulara(v, t, g), d.kosulara(v, t + 1, g + 1), d.kosulara(v, t + 3, g + 3)
    O = sahte(.1, .6)
    s = [float(O.fark_sd("gun", A, X, 17, 23)[0]) for X in (A, B, C)]
    assert s[0] < 1e-3 and s[0] < s[1] < s[2] and O.fark_z(20., 20., A, B, 17, 23) == 0 and O.fark_z(10., 30., A, C, 17, 23) > 0 > O.fark_z(30., 10., A, C, 17, 23)


@OLCU
def test_oynaklik_siradan_kosularda_olculuye_uyar():
    """Arşivin kendi koşuları: 'belirgin' denenlerin oranı her yanda %5'i anlamlı aşmaz; üyeler bağımsız sayılsaydı aşardı."""
    O = d.Oynaklik(np.datetime64("2026-12-29"))
    for a, b in ((12, 18), (17, 23)):
        x, n = O.olay("soguk", a, b)
        ok = np.isfinite(n[:, 0])
        k = {"t": [0], "g": np.zeros(1), "n": np.array([11]), "P": np.ones(1)}
        N, sd = O.etkin("gun", a, b, k), O.olcum("gun", a, b - a + 1)["sd"]
        y, m = O.olay("gun", a, b)
        q = np.isfinite(m[:, 0])
        z = 100 * (y[q].mean(1) - m[q]) / (sd / np.sqrt(N))
        assert (z >= 1.645).mean() < .075 and (z <= -1.645).mean() < .075 and .8 < z.std() < 1.1 and (100 * (y[q].mean(1) - m[q]) / (sd / np.sqrt(11)) >= 1.645).mean() > .08
        S = {p: d._cekilis(p, O.bagi("soguk", a, b, k["g"], d.US_PAY)[0][:, 0], np.ones((1, 1)), k["n"], np.ones(1) / 11, 4000) for p in np.unique(n[ok].round(2))}
        P, R = x[ok].mean(1).ravel(), n[ok].round(2).ravel()
        assert np.mean([(S[r] >= p - 1e-9).mean() <= .05 for p, r in zip(P, R)]) < .065 and np.mean([(S[r] <= p + 1e-9).mean() <= .05 for p, r in zip(P, R)]) < .065
    K = d.kosulara(*kosular())
    assert 12 < O.soguk(np.arange(93) % 5 == 0, *kosular(), 17, 23, 20.)["etkin"] < 26 and all(4 < e < 70 for e in O.etkin("gun", 17, 23, K))
