"""7B.2: geçiş grupları ile büyük ölçekli düzenin aynı üyede bağlanması.

`GERÇEK` testleri depodaki kayıtlı girdileri okur: 27 Aralık 12.40 UTC o anın verisidir, 26 Kasım sonradan ham arşivden kurulmuştur. Elle kurulan ya da değiştirilen veri YAPAY'dır."""
import copy
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from havadrm import gunluk35 as g35
from havadrm.analysis import analiz35 as a35, blocking, buyuk, gelisim, hareket, systems

KOK = Path(__file__).parents[1] / "ornek"
KASIM, ARALIK = "2026-11-26_0541Z", "2026-12-27_1240Z"
YENI = {"buyuk", "kar_yer"}


def oku(ad, k="gunluk35_buyuk"):
    return json.loads((KOK / k / f"{ad}.girdi.json").read_text(encoding="utf8"))


@pytest.fixture(scope="module")
def ornek():
    G = {ad: oku(ad) for ad in (KASIM, ARALIK)}
    return {ad: (g, a35.analiz(copy.deepcopy(g))["gelisim"]) for ad, g in G.items()}


def sil(x):
    return {k: sil(v) for k, v in x.items() if k not in YENI} if isinstance(x, dict) else [sil(v) for v in x] if isinstance(x, list) else x


def dilim(A, a):
    return next(x for x in A["dilimler"] if x["start"] == a)


# --- GERÇEK: kontrol sayıları ---------------------------------------------------------------------------

@pytest.mark.parametrize("yeni,eski", [(KASIM, "gunluk35/kasim"), (ARALIK, "gunluk35/bugun")])
def test_yeni_girdi_eskisinden_yalniz_iki_alanla_ayrilir(yeni, eski):
    assert sil(oku(yeni)) == oku(yeni, eski)


def test_kontrol_kasim(ornek):
    A = ornek[KASIM][1]
    f = A["gun_farki"]
    assert f["gun"] == "2026-12-02" and f["kar"] == [[3, 31], [21, 50]]
    N = f["nokta_yalniz"]["ifs_ens"]
    assert {q: x for q, (x, _) in N.items()} == {"merkez": 3, "catalca": 20, "sile": 5, "anadolu": 7}
    assert N["catalca"][1] == 14 and 21 - N["catalca"][1] == 7                     # öteki üç noktanın birleşimi
    B = A["ana"][0]["bag"]
    y = lambda r: [(r["gecis_yollari"][q]["n"], r["gecis_yollari"][q]["ayni_gun_kar"]) for q in ("balkan", "kirim", "iki_kapi")]
    assert y(B["gefs16"]) == [(5, 3), (2, 0), (7, 6)] and y(B["ifs_ens"]) == [(2, 1), (1, 0), (11, 10)]


def test_kontrol_aralik(ornek):
    A = ornek[ARALIK][1]
    X = A["ana"][0]
    y = lambda r: [(r["gecis_yollari"][q]["n"], r["gecis_yollari"][q]["ayni_gun_kar"]) for q in ("balkan", "kirim", "iki_kapi")]
    assert (X["toplam"]["kar"], X["toplam"]["kar_esigi_alti"], X["toplam"]["kar_belirsiz"]) == (32, 77, 44)
    assert y(X["bag"]["gefs16"]) == [(3, 2), (0, 0), (2, 2)] and y(X["bag"]["ifs_ens"]) == [(1, 1), (1, 1), (0, 0)]
    uzak = {a: [n for n, _ in y(dilim(A, a)["bag"]["gefs16"])] for a in ("2027-01-07", "2027-01-14", "2027-01-21")}
    assert uzak == {"2027-01-07": [5, 1, 2], "2027-01-14": [2, 1, 3], "2027-01-21": [5, 3, 5]}
    assert sum(k for _, k in y(dilim(A, "2027-01-21")["bag"]["gefs16"])) == 7


def test_her_pencerede_her_uye_tek_grupta(ornek):
    say = 0
    for G, A in ornek.values():
        for x in A["ana"] + A["dilimler"]:
            for r in x["bag"].values():
                if not r["neden"]:
                    say += 1
                    q = r["ayrik"]
                    assert set(q) == set(gelisim.AYRIK) and sum(q.values()) == r["eslesen"]
                    assert q["yalniz_balkan"] + q["yalniz_kirim"] + q["iki_kapi"] == r["gecis"]["bagli"]
    assert say > 30


def test_gecissiz_karli_uye_gorunur(ornek):
    x = ornek[KASIM][1]["ana"][0]
    s = next(s for s in x["alternatifler"] if s["k"] == "gecis_yok")
    assert s["modeller"]["ifs_ens"]["kar"] == 1 and s["modeller"]["ifs_ens"]["uye"] == [12, 50]


@pytest.mark.parametrize("ad,eksik", [(KASIM, ["2026-12-30", "2026-12-31"]), (ARALIK, ["2027-01-30", "2027-01-31"])])
def test_son_dort_gun_doldurulmaz(ornek, ad, eksik):
    G, A = ornek[ad]
    x = A["dilimler"][-1]
    r = x["modeller"]["gefs16"]
    assert "grup" not in r and "eksik" in r and r["olculmeyen"] == eksik and r["olculen"] == [2, 4]
    assert all(b["neden"] for b in x["bag"].values())
    t = a35.metin(a35.analiz(copy.deepcopy(G)))
    assert "ölçülmeyen " + ("30–31 Aralık" if ad == KASIM else "30–31 Ocak") in t and "Geçiş grupları kurulamadı" in t


# --- GERÇEK: kimlik ve zaman ------------------------------------------------------------------------------

def bagla(G, a="2026-12-02", b="2026-12-08", k="gefs16"):
    return gelisim.bag(G, k, a, b, True)


def test_iki_kaynak_ayri_okunur_ve_kosu_ayni_olmali(ornek):
    """2–8 Aralık geçişi 18 UTC koşusundadır, 35 günlük dizi 00 UTC: yalnız aynı koşunun günlük ızgarası bağlanır. 9–15 Aralık'ta geçiş 00 UTC'dir, dizi bağlanır."""
    G = ornek[KASIM][0]
    r, u = bagla(G), bagla(G, "2026-12-09", "2026-12-15")
    assert r["buyuk"]["kaynak"] == "desen" and r["buyuk"]["kosu"] == r["kosu"] != G["buyuk"]["gefs16"]["hareket"]["kosu"]
    assert u["buyuk"]["kaynak"] == "hareket" and u["buyuk"]["kosu"] == u["kosu"] == G["buyuk"]["gefs16"]["hareket"]["kosu"]


def test_baska_kosu_baglanmaz_YAPAY(ornek):
    G = copy.deepcopy(ornek[KASIM][0])
    B = G["buyuk"]["gefs16"]
    B["hareket"]["kosu"] = "2026-11-24T00:00+00:00"
    for q in ("desen", "tm"):
        for r in B[q].values():
            r["kosu"] = "2026-11-24T00:00+00:00"
    r, u = bagla(G), bagla(ornek[KASIM][0])
    assert r["buyuk"]["neden"] == "büyük ölçekli değerler geçişle aynı koşudan değil" and "gruplar" not in r["buyuk"]
    assert {k: v for k, v in r.items() if k != "buyuk"} == {k: v for k, v in u.items() if k != "buyuk"}   # geçiş sayıları etkilenmez


def karistir(r, alan, sira):
    """Üye sırasını kaynak numarasıyla birlikte değiştirir."""
    no = a35.numaralar(r)
    return r | {"no": a35.numara_yaz([no[i] for i in sira])} | {alan: {k: [v[i] for i in sira] for k, v in r[alan].items()}}


@pytest.mark.parametrize("a,b", [("2026-12-02", "2026-12-08"), ("2026-12-09", "2026-12-15")])
def test_uye_sirasi_degisse_de_sonuc_ayni_YAPAY(ornek, a, b):
    G = copy.deepcopy(ornek[KASIM][0])
    B = G["buyuk"]["gefs16"]
    sira = list(np.random.default_rng(3).permutation(31))
    B["desen"] = {d: karistir(r, "d", sira) for d, r in B["desen"].items()}
    h = B["hareket"]
    G2 = {d: karistir({"no": h["no"], "n": 31, "d": x}, "d", sira) for d, x in h["gun"].items()}
    B["hareket"] = h | {"no": next(iter(G2.values()))["no"], "gun": {d: r["d"] for d, r in G2.items()}}
    A, E = bagla(G, a, b)["buyuk"], bagla(ornek[KASIM][0], a, b)["buyuk"]
    assert A == E
    B["hareket"]["no"] = h["no"]                                                       # yalnız değerler karışsaydı sonuç değişirdi
    if a == "2026-12-09":
        assert bagla(G, a, b)["buyuk"] != E


def test_numarasiz_satir_okunmaz_YAPAY(ornek):
    """Dizi sırası kimlik değildir."""
    G = copy.deepcopy(ornek[KASIM][0])
    B = G["buyuk"]["gefs16"]
    B.pop("tm")
    for r in [B["hareket"], *B["desen"].values()]:
        r.pop("no")
    assert buyuk.seri(G, "gefs16", bagla(ornek[KASIM][0])["kosu"]) == (None, {}) and bagla(G)["buyuk"]["neden"]


def test_sonraki_gunler_oncu_sayilmaz_YAPAY(ornek):
    """Döneme ait son geçişten sonraki günler bozulsa da 'önce' ve 'geçiş günü' değişmez."""
    G = copy.deepcopy(ornek[KASIM][0])
    for d, r in G["buyuk"]["gefs16"]["desen"].items():
        if d > "2026-12-08":
            r["d"] = {k: [9999 if x is not None else None for x in v] for k, v in r["d"].items()}
    A, E = bagla(G)["buyuk"]["gruplar"], bagla(ornek[KASIM][0])["buyuk"]["gruplar"]
    assert A == E
    olay, once = A["bagli"]["gecis_gunu"]["blok"]["gunler"], A["bagli"]["once"]["blok"]["gunler"]
    assert once[0] == a35.kaydir(olay[0], -2) and once[1] == a35.kaydir(olay[1], -1)


def test_gecissiz_grup_oncu_almaz(ornek):
    for _, A in ornek.values():
        for x in A["ana"]:
            for r in x["bag"].values():
                g = (r.get("buyuk") or {}).get("gruplar", {}).get("gecis_yok")
                assert g is None or set(g) == {"n", "donem"}


# --- eksik ve toplu bilgi -----------------------------------------------------------------------------------

def test_eski_girdide_bag_kurulmaz():
    """GERÇEK 7B.1 girdisinde üye değeri yoktur."""
    A = a35.analiz(oku(KASIM, "gunluk35/kasim"))
    for x in A["gelisim"]["ana"]:
        for r in x["bag"].values():
            assert r["neden"] or (r["buyuk"]["neden"] == buyuk.YOK and "gruplar" not in r["buyuk"])
    assert "üyelerle ilişkilendirilemedi, " + buyuk.YOK in a35.metin(A)


def test_toplu_gosterge_uyeye_baglanmaz_YAPAY(ornek):
    """Haftalık ortalama, jet payı ve EC46 dursa da üye değerleri çıkarılınca bağ kurulamaz; göstergeler yalnız bağlamda, nedenleriyle kalır."""
    G = copy.deepcopy(ornek[ARALIK][0])
    G.pop("buyuk")
    assert G["hareket"]["haftalar"] and G["ec46"] and G["jet"]
    x = a35.analiz(G)["gelisim"]["ana"][0]
    assert all(r["neden"] or r["buyuk"]["neden"] for r in x["bag"].values())
    assert {"35 günlük GEFS haftalık işaretleri", "EC46 haftalık ortalaması"} <= {c["ad"] for c in x["baglam"]}
    assert all(c["neden"] and 0 < c["ortak_gun"] <= c["gun"] for c in x["baglam"])
    assert all(r["yarin"]["isaret"] is None for s in x["alternatifler"] for r in s["modeller"].values())


def test_eksik_deger_karsi_kanit_olmaz_YAPAY(ornek):
    G = copy.deepcopy(ornek[KASIM][0])
    E = bagla(G)["buyuk"]["gruplar"]["bagli"]["once"]["blok"]
    for r in G["buyuk"]["gefs16"]["desen"].values():
        r["d"]["blok"][0:16] = [None] * 16
    r = bagla(G)["buyuk"]["gruplar"]["bagli"]["once"]["blok"]
    assert r["olculen"][1] == E["olculen"][1] == 14 and r["olculen"][0] < 14 and r["ayni_yon"] + r["ters"] <= r["olculen"][0]
    for x in G["buyuk"]["gefs16"]["desen"].values():
        x["d"]["blok"] = [None] * 31
    X = bagla(G)["buyuk"]
    assert "blok" in X["olculemeyen"] or X["gruplar"]["bagli"]["once"]["blok"]["fark"] is None


# --- YAPAY: ölçünün kendisi ---------------------------------------------------------------------------------

GUN = [f"2026-12-{d:02d}" for d in range(1, 9)]
KOSU = "2026-11-30T00:00+00:00"


def yapay(f, k="blok", n=10):
    return {"buyuk": {"gefs16": {"hareket": {"kosu": KOSU, "n": n, "no": f"0-{n - 1}", "gun": {d: {k: [f(m, d) for m in range(n)]} for d in GUN}}}}}


def kars(G, U, olay, n=10):
    return buyuk.karsilastir(G, "gefs16", KOSU, GUN[3], GUN[6], {"bagli": frozenset(U)}, olay, frozenset(range(n)))


def test_ekilen_fark_bulunur_YAPAY():
    """Yalnız geçişten önce yüksek olan üyeler: 'önce' farkı bulunur, geçiş günü bulunmaz. Mevsim eğilimi (herkeste aynı) farka karışmaz."""
    olay = {1: GUN[4], 2: GUN[5]}
    f = lambda m, d: 10 * GUN.index(d) + m % 2 + (100 if m in olay and a35.kaydir(olay[m], -2) <= d < olay[m] else 0)
    r = kars(yapay(f), {1, 2}, olay)["gruplar"]["bagli"]
    assert 99 < r["once"]["blok"]["fark"] < 101 and r["once"]["blok"]["ayni_yon"] == 2 and r["once"]["blok"]["ters"] == 0
    assert abs(r["gecis_gunu"]["blok"]["fark"]) < 1


def test_fark_yoksa_soylenir_YAPAY():
    olay = {1: GUN[4], 2: GUN[4], 3: GUN[4]}
    r = kars(yapay(lambda m, d: (m * 7) % 5), {1, 2, 3}, olay)["gruplar"]["bagli"]["once"]
    assert abs(r["blok"]["fark"]) <= r["blok"]["hata"] and "belirsizliğinden büyük değil" in buyuk.soz(r, "once")
    tek = kars(yapay(lambda m, d: m), {1}, olay)["gruplar"]["bagli"]["once"]
    assert tek["blok"]["hata"] is None and "belirsizliği hesaplanamıyor" in buyuk.soz(tek, "once") and buyuk.one_cikan(tek) == []
    erken = kars(yapay(lambda m, d: m), {1, 2}, {1: GUN[0], 2: GUN[0]})["gruplar"]["bagli"]["once"]
    assert erken["blok"]["fark"] is None and "ölçülemedi" in buyuk.soz(erken, "once")


def test_kapinin_kendi_olcusu_one_cikmaz_YAPAY():
    r = kars(yapay(lambda m, d: -9.0 if m < 3 else 0.1 * m, "balkan"), {0, 1, 2}, dict.fromkeys(range(3), GUN[4]))["gruplar"]["bagli"]["once"]
    assert r["balkan"]["fark"] < -9 and buyuk.one_cikan(r) == []


def test_nokta_sayimi_YAPAY():
    r = lambda **k: {"n": 4, "no": "0-3", "gecerli": "f", "kar_yer": k}
    N = gelisim.noktalar({"d1": r(a="3", b="1"), "d2": r(a="0", b="4")})
    assert N == {"a": [2, 1], "b": [2, 1]}                                          # 0. üye iki noktada, 1. yalnız a, 2. yalnız b
    assert gelisim.noktalar({"d1": r(a="1"), "d2": {"n": 4}}) is None


def test_telefon_ozeti_kisa(ornek):
    for _, A in ornek.values():
        assert 1 <= len(A["ozet"]) <= 3 and A["ayrinti"]
        for s in A["ozet"]:
            assert len(s) <= 160 and s.endswith(".") and not re.search(r"\. [A-ZÇĞİÖŞÜ]", s), s
        assert re.search(r"\d+–\d+ (Aralık|Ocak)", A["ozet"][0]) and A["ozet"][-1].startswith("Yorumu değiştirecek ölçüm: ")          # 7B.4: sonuç, gerekçe, sonraki ölçüm


# --- YAPAY: üye değerlerinin toplandığı yer --------------------------------------------------------------------

def izgara(noktalar, alan, n=5, gun=6, saat=6, no=None, tohum=0):
    r = np.random.default_rng(tohum)
    T = [datetime(2026, 12, 1) + timedelta(hours=saat * i) for i in range(gun * 24 // saat)]
    return {p.key: {"times": T, "member_ids": no or list(range(n)), "kosu": [KOSU] * len(T), "kosu_b": [KOSU] * len(T),
                    "data": {v: b + s * r.standard_normal((n, len(T))) for v, (b, s) in alan.items()}} for p in noktalar}


SY = {"geopotential_height_500hPa": (5500, 60), "temperature_850hPa": (-2, 4), "pressure_msl": (1015, 8)}


def test_sistem_uye_degerleri_YAPAY():
    P = izgara(systems.grid(), {v: SY.get(v, (0, 1)) for v in systems.FIELD_VAR.values()}, no=[4, 0, 2, 1, 3])
    U = systems.uye_sapmalari(P)
    assert len(U) == 6 and all(r["no"] == [4, 0, 2, 1, 3] and r["kosu"] == KOSU and "blok" in r["d"] for r in U.values())
    s = systems.coefficients()["daily"]["index"]["oluk"]
    d = date(2026, 12, 3)
    el = -np.mean([P[f"d{la}_{lo}"]["data"]["geopotential_height_500hPa"][:, 8:12].mean(1) for la, lo in s["terms"][0][1]], axis=0) - s["clim"][systems._doy(d)]
    assert np.allclose(U[d]["d"]["oluk"], el)
    bir = next(iter(P.values()))
    bir["data"]["geopotential_height_500hPa"][1, 9] = np.nan                       # bir saati eksik üye NaN, öteki üyeler durur
    ek = systems.uye_sapmalari(P)[d]["d"]
    assert any(np.isnan(v[1]) for v in ek.values()) and all(np.isfinite(np.delete(v, 1)).all() for v in ek.values())
    bir["member_ids"] = [0, 1, 2, 3, 4]
    assert systems.uye_sapmalari(P) == {}


def test_kosu_degisen_gun_yazilmaz_YAPAY():
    P = izgara(systems.grid(), {v: SY.get(v, (0, 1)) for v in systems.FIELD_VAR.values()})
    for r in P.values():
        r["kosu"][9:] = ["2026-11-30T06:00+00:00"] * (len(r["kosu"]) - 9)
    U = systems.uye_sapmalari(P)
    assert date(2026, 12, 3) not in U and len({r["kosu"] for r in U.values()}) == 2


def test_blokaj_uye_kaydi_sonucu_degistirmez_YAPAY():
    P = izgara(blocking.GRID, {blocking.VAR: (5400, 2500)}, n=50, saat=1)          # blokaj günü en az 20 saat ister
    U = {}
    A, B = blocking.daily_blocking(P), blocking.daily_blocking(P, U)
    assert A == B and len(A) == 6 and set(U) == set(A) and any(0 < r["p_block"] < 1 for r in A.values())
    m = int(np.argmax(np.sum([r["blok"] for r in U.values()], axis=0)))            # en çok gün blokaj gösteren üye
    P[blocking.GRID[-1].key]["data"][blocking.VAR][m] = np.nan                     # tek noktası eksik üye blokaj göstermiş sayılmaz
    V = {}
    blocking.daily_blocking(P, V)
    assert len(V) == 6 and all(not r["gecerli"][m] and not r["blok"][m] for r in V.values()) and any(r["blok"][m] for r in U.values())
    assert all(abs(U[d]["blok"].sum() / U[d]["gecerli"].sum() - A[d]["p_block"]) < 1e-9 for d in A)


def test_hareket_uye_ekseni_ortalamaya_esit_YAPAY():
    """Saklanan üye değerlerinin ortalaması, haftalık hesabın kullandığı ortalamadır; numara dizinin sırasından değil dosya numarasından gelir."""
    T = hareket.tablo()["isaret"]
    G = [date(2026, 12, 7) + timedelta(days=i) for i in range(7)]
    ham = {k: np.random.default_rng(1).normal(size=(31, 7)) * 50 for k in T}
    U = hareket.uye_sapmalari(ham, datetime(2026, 12, 1, tzinfo=timezone.utc), G)
    assert U["no"] == list(range(31)) and U["kosu"] == "2026-12-01T00:00+00:00" and set(U["gun"]) == set(G)
    for k in T:
        assert np.allclose(U["gun"][G[2]][k].mean(), ham[k][:, 2].mean() - T[k]["nrm"][hareket._doy(G[2])])


def test_girdiye_yazim_YAPAY(monkeypatch):
    monkeypatch.setattr(g35.arsiv, "koken", lambda m: {"parca": []} if m == "gfs05" else None)
    d = date(2026, 12, 5)
    ham = {"hareket_uye": {"kosu": KOSU, "no": [0, 1, 2], "gun": {d: {"oluk": np.array([30.4, np.nan, -2])}}},
           "desen_uye": {"gfs05": {d: {"no": [0, 1, 2], "kosu": KOSU, "d": {"oluk": np.zeros(3)}}, d + timedelta(1): {"no": [0, 1, 2], "kosu": "x", "d": {"rusya": np.array([1.26, 0, 0])}}},
                         "ecmwf_ifs025": {d: {"no": [0], "kosu": KOSU, "d": {}}}},
           "blok_uye": {"gfs05": {d: {"no": [0, 1, 2], "kosu": KOSU, "gecerli": np.array([1, 1, 0], bool), "blok": np.array([0, 1, 0], bool)}}}}
    B = g35.buyuk_olcek(ham, date(2026, 12, 1))
    assert set(B) == {"gefs16"}                                                    # koşusu bilinmeyen kaynak yazılmaz
    assert B["gefs16"]["hareket"]["gun"] == {"2026-12-05": {"oluk": [-30, None, 2]}}   # doğal yön: derin oluk eksidir; eksik üye None
    assert list(B["gefs16"]["desen"]) == ["2026-12-06"] and B["gefs16"]["desen"]["2026-12-06"]["d"]["rusya"][0] == -1.3   # aynı koşu iki kez yazılmaz
    assert B["gefs16"]["tm"]["2026-12-05"] | {"no": ""} == {"n": 3, "no": "", "kosu": KOSU, "gecerli": "3", "blok": "2"}
    assert g35.buyuk_olcek({}, date(2026, 12, 1)) == {}


# --- GERÇEK: saklanan üyeler raporun kendi sayılarını veriyor ------------------------------------------------------

@pytest.mark.parametrize("ad", [KASIM, ARALIK])
def test_ornek_ayni_metni_verir(tmp_path, ad):
    g35.uret(tmp_path, oku(ad))
    assert (tmp_path / "yeniden/rapor" / f"{ad[:10]}.txt").read_text(encoding="utf8") == (KOK / "gunluk35_buyuk" / f"{ad}.txt").read_text(encoding="utf8")


@pytest.mark.parametrize("ad", [KASIM, ARALIK])
def test_nokta_uyeleri_rapordaki_sayiyi_verir(ornek, ad):
    G, say = ornek[ad][0], 0
    for k, u in G["uyeler"].items():
        for d, r in u["ist"].items():
            f = a35._cevir(r)[1]
            assert frozenset().union(*map(f, r["kar_yer"].values())) & f(r["gecerli"]) == f(r["kar"]) & f(r["gecerli"]), (k, d)
            say += 1
    assert say > 40
