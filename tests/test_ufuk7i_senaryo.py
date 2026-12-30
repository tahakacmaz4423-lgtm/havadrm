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


def test_ters_isaretli_turkiye_ve_balkanlar_ikisi_de_yazilir():
    """Güçlü olan önde: Balkanlar'ın daha güçlü soğuğu Türkiye'nin ılımanlığının arkasında kaybolmaz."""
    p = [(.8, "p", "rusya", 4.0, .8)]
    L = lambda b, t: sorted([*p, (abs(b), "t", "balkan", 3 * b, b), (abs(t), "t", "turkiye", 2 * t, t)], reverse=True)
    ad, kutu = s.adlar([L(-.62, .59), L(-.4, .7), L(.5, .6)])
    assert ad == ["Rusya'da yüksek basınç, Balkanlar soğuk, Türkiye ılıman", "Rusya'da yüksek basınç, Türkiye ılıman, Balkanlar soğuk", "Rusya'da yüksek basınç, Balkanlar ve Türkiye ılıman"]
    assert set(kutu[0]) == {("p", "rusya"), ("t", "balkan"), ("t", "turkiye")}


def test_donem_icinde_isaret_degisimi():
    assert s.donus_notu([2.8, 2.2, 1.2, .1, -.6]) == "Türkiye önce ılıman, dönemin sonunda soğuyor."
    assert s.donus_notu([-2, 0, 1, 1, 1]) == "Türkiye önce soğuk, dönemin sonunda ılıyor."
    assert s.donus_notu([2, 1, 1, .5, .1]) is None and s.donus_notu([.2, 0, 0, 0, -.9]) is None


def test_senaryo_sayisi_siniri():
    pay = {4: .15, 3: .2, 2: .4}
    assert s.sayi_sec({4: .62, 3: .6999, 2: .9}, pay) == 2                # yuvarlanıp 0,70 sayılmaz
    assert s.sayi_sec({4: .75, 3: .5, 2: .9}, pay | {4: .05}) == 2 and s.sayi_sec({4: .1, 3: .1, 2: .1}, pay) == 1


def test_senaryo_sayisi_tohuma_bagli_degil(monkeypatch):
    """Sınırda olmayan havuzda iki ayrı tohum aynı sayıyı verir; ölçü eşiğe yakınsa "sinirda" yazılır, seçim yine ortalamanındır."""
    X, _ = havuz()
    w = np.full(60, 1 / 60)
    a, b = (s.obekle(X, w, t)[1] for t in (7, 11))
    assert s.YARI >= 1000 and a["yari"] == s.YARI
    assert "sinirda" in a or "sinirda" in b or a["k"] == b["k"]
    assert all(abs(a["yinelenme"][k] - b["yinelenme"][k]) < s.SINIRDA for k in (2, 3, 4))
    monkeypatch.setattr(s, "yinelenme", lambda Y, w, C, r: {4: .2, 3: .69, 2: .95}[len(C)])
    c = s.obekle(X, w)[1]
    assert c["k"] == 2 and c["sinirda"] is True and c["sinir_k"] == [2, 3]
    monkeypatch.setattr(s, "yinelenme", lambda Y, w, C, r: {4: .2, 3: .5, 2: .95}[len(C)])
    assert "sinirda" not in s.obekle(X, w)[1]


def test_temsil_adla_celismez():
    """Haritaya en yakın üye adı kuran kutuda ters işaretliyse seçilmez; hiçbiri uymuyorsa eleme yapılamadığı söylenir."""
    sic = tepe(39, 34, 6)
    M = {"z500": 80 * tepe(60, -20), "t850": 1.0 * sic, "msl": 6 * tepe(60, -20)}
    uy = lambda k, t, e: {"z500": k * M["z500"], "t850": t * sic, "msl": k * M["msl"] + e * tepe(45, 0)}
    U = [uy(1.0, -.1, 0), uy(.4, 2.4, 1), uy(-1, 2.0, 0)]
    X = {a: np.stack([q[a] for q in U]) for a in M}
    n, b = s.temsil_sec(X, M, np.full(3, 1 / 3), [], np.zeros(3, int))
    assert n == 0
    n, b = s.temsil_sec(X, M, np.full(3, 1 / 3), [("t", "turkiye"), ("p", "gronland")], np.zeros(3, int))
    assert n == 1 and b["elendi"] and b["bagint"] > .9
    n, b = s.temsil_sec({a: x[2:] for a, x in X.items()}, M, np.ones(1), [("p", "gronland")], np.zeros(1, int))
    assert n == 0 and not b["elendi"] and 0 <= b["bagint"] < .5
    assert s.temsil_sec(X, M, np.full(3, 1 / 3), [], np.array([1, 0, 0]))[0] == 1      # önce dönemi en az eksikle kapsayan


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


# --- araç: girdi, kaynak payı, ızgara ------------------------------------------------------------------------

def test_kesimde_yetisen_vade_kesintisizdir():
    from araclar import ufuk7i as t
    Y = ["2026-11-26T05:20Z", "2026-11-26T05:39Z", "2026-11-26T05:48Z", "2026-11-26T05:40Z", None]
    assert t.yetisen({"yayin": Y}, "2026-11-26T05:41Z") == 2 and t.yetisen({"yayin": Y}, "2026-11-26T06:00Z") == 4 and t.yetisen({"yayin": Y}, "2026-11-26T01:00Z") == 0


def _uretim(n=6, d=12):
    """Yapay havuz: iki üyede 1° ayrıntı var, birinde o gün yok."""
    from araclar import ufuk7i as t
    r, ad = np.random.default_rng(4), f"g{d}"
    H, U = object.__new__(t.Hazne), object.__new__(t.Uretim)
    H.n, H.gun, H.detay, H._ni = n, "2026-12-29", {}, {}
    H.goster = {a: np.zeros((35, *B), "f4") + q for a, q in (("z500", 5500), ("t850", -3), ("msl", 1015))}
    H.fk = {a: .1 * r.standard_normal((35, *B)) for a in u.ALAN}
    uye, wa = {a: r.normal(size=(n, *B)).astype("f4") for a in u.ALAN}, {}
    for a in u.ALAN:
        uye[a][5] = np.nan
        I = np.full((n, len(hs.LA), len(hs.LO)), np.nan, "f4")
        I[:2] = r.normal(size=(2, *I.shape[1:]))
        H.detay[a, d], H._ni[a, d] = I, r.normal(size=I.shape[1:]).astype("f4")
        w = r.uniform(1, 2, n)
        w[5] = 0
        wa[a] = w / w.sum()
    U.H, U.R = H, {ad: {"uye": uye, "wa": wa, "w": np.mean(list(wa.values()), 0), "orta": {a: np.tensordot(wa[a][:5], uye[a][:5], 1) for a in u.ALAN}}}
    return t, U, ad


def test_istanbul_degeri_haritanin_degeridir():
    """1–15. gün: "deger" 1° haritanın İstanbul düğümüdür (en iyi tahminde de senaryoda da) ve yüzdelikler aynı ızgaradadır."""
    t, U, ad = _uretim()
    G, R, v = U.goster(ad), U.tahmin(ad), np.array([.3, 0, .2, .1, 0, 0])
    for W in (None, v):
        D = U.istanbul(ad, W)
        for a in u.ALAN:
            w = R["wa"][a] if W is None else W
            _, S = U.H.gunluk1(a, 12, U.orta(ad)[a] if W is None else np.tensordot(w[:5] / w.sum(), G[a][:5], 1), w)
            x = D[f"{a}n"]
            assert x["deger"] == pytest.approx(float(S[t.IST1]), abs=.051) and x["p10"] - .051 <= S[t.IST1] <= x["p90"] + .051
    assert (hs.LA[t.IST1[0]], hs.LO[t.IST1[1]]) == f.IST


def test_uzun_donemde_istanbul_iki_bucuk_derecededir():
    t, U, ad = _uretim()
    U.R["h3"] = U.R[ad]
    X, _ = U.uye_ist("h3")
    assert np.allclose(X["t850"][:5], f.nokta(U.goster("h3")["t850"][:5], *f.IST))


def test_kaynak_payi_alan_alan():
    from araclar import ufuk7i as t
    S = t.kaynak_satir({"z500": {"gefs": .6, "ifs": .4}, "t850": {"gefs": .5, "ifs": .3, "durum:nao": .2}, "msl": {"gefs": .7, "ifs": .3}})
    assert [x["kimlik"] for x in S] == ["gefs", "ifs", "durum:nao"]
    n = S[-1]
    assert n["alan"] == ["t850"] and n["agirlik"] == .2 and S[0]["agirlik"] == pytest.approx(.6) and "alan" not in S[0]
    assert all(sum(x["alan_pay"].get(a, 0) for x in S) == pytest.approx(1) for a in u.ALAN)


def test_ecmwfsiz_gun_soylenir():
    from araclar import ufuk7i as t
    G = [{"d": d, "uye": {"gefs": 30, "ifs": 5 * (d < 15), "aifs": 0}} for d in range(11, 16)]
    assert t.ecmwfsiz(G).startswith("15. günde ECMWF üyesi yok") and t.ecmwfsiz(G[:4]) is None and t.ecmwfsiz(G[4:]) is None


def test_yagis_yalniz_onceki_kislarla_sinanir(monkeypatch):
    """Sonraki kışların yağışı bozulunca önceki kışların puanı değişmez."""
    from araclar import ufuk7i as t
    gun = np.array([f"{y - 1}-12-{g:02d}" for y in range(2004, 2011) for g in (5, 12, 19, 26)], "M8[D]")
    def oku(p, _):
        k = int(p.stem)
        g = np.arange(np.datetime64(f"{k - 1}-11-01"), np.datetime64(f"{k}-04-01"))
        return {"gun": g, "tp": np.random.default_rng(k).gamma(2, 1, (len(g), *B)).astype("f4")}
    monkeypatch.setattr(t.d7, "oku", oku)
    Y = np.random.default_rng(1).gamma(2, 1, (len(gun), 3, 25, *B)).astype("f4")
    Z, K = Y.copy(), u.kis(gun)
    Z[K > 2008] *= 40
    m = K <= 2008
    a, b = t.yagis_sina(gun[m], Y[m]), t.yagis_sina(gun, Z)
    assert a["h3"]["n"] == 8 and (a["h3"]["ilk_kis"], a["h3"]["son_kis"], a["h3"]["kis"]) == (2007, 2008, 2) and b["h3"]["n"] == 16
    kayit = []
    monkeypatch.setattr(t.u, "aralik", lambda T, K, o: kayit.append(T[K <= 2008]) or [0, 0])
    t.yagis_sina(gun[m], Y[m]), t.yagis_sina(gun, Z)
    assert all(np.array_equal(p, q) for p, q in zip(kayit[:4], kayit[4:]))


def test_canli_denetim_cumlesi():
    from araclar import ufuk7i as t
    P = {"denetim": {"ec": {"n": 161}, "ge": {"n": 28}}}
    k = {"canlida": ["t850"], "gercek_zamanli": {"ecmwf": {"t850": [.17, -.16, .47]}, "gefs": {"t850": [-.07, -.34, .17]}}}
    assert t.canli_not(P, k) == "Gerçek zamanlı koşularda (161 ECMWF, 28 GEFS) denetlendi: 850 hPa sıcaklığında ikisinde de katkısı doğrulanamadı."
    k["gercek_zamanli"]["gefs"]["t850"] = [-.3, -.5, -.1]
    assert t.canli_not(P, k).endswith("ECMWF'te katkısı doğrulanamadı, GEFS'te tahmini kötüleştirdi.") and t.canli_not(P, {"gercek_zamanli": None}) is None


def test_eksik_metninde_komut_yok():
    from types import SimpleNamespace
    from araclar import ufuk7i as t
    U = SimpleNamespace(gun="2026-12-29", D=np.datetime64("2026-12-29"), H=SimpleNamespace(kosu=[{"kaynak": "gefs", "gecikme_gun": 0, "son_gun": 16}], dolgu=[]))
    E = t.eksikler(U, [])
    assert not any(q in " ".join((x["ne"], x["neden"], x["nasil"])) for x in E for q in ("`", "python", "araclar")) and E[0]["komut"].startswith("python -m havadrm.sabah35.indir --gun 2026-12-29")
