"""Üye kimliği = model + koşu başlangıcı + üye numarası (7A.2). Değerler YAPAYDIR, ağ kullanılmaz; plan, küp kurulumu, önbellek ve yükleyici gerçektir."""
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from havadrm import config, net
from havadrm.analysis import anomali, diyagram, gunluk, outbreak, senaryo, snow, systems, tasinim, yollar, yorum
from havadrm.sources import arsiv, ensemble, om

T, YON, HIZ, MSL = tasinim.T, tasinim.YON, tasinim.HIZ, tasinim.MSL
U = lambda ay, g, s, y=2026: datetime(y, ay, g, s, tzinfo=timezone.utc)
SIMDI = U(12, 27, 13)
YENI, ILK, UZAK = U(12, 27, 6), U(12, 26, 18), U(12, 26, 0)          # en yeni; bugünün başını veren; 35 güne uzanan
KOSULAR = [(U(12, 27, 6), 384), (U(12, 27, 0), 384), (ILK, 384), (U(12, 26, 12), 384), (U(12, 26, 6), 384), (UZAK, 840), (U(12, 25, 18), 384)]
DIKIS = date(2027, 1, 12)                                             # yeni koşu 12 Ocak 06Z'de biter: o gün uzak koşudan


def kur(monkeypatch, tmp_path, deger, model="gfs05", kosular=KOSULAR, simdi=SIMDI):
    """`arsiv._build` gerçek hâliyle çalışır; yalnız indirme yerine deger(alan, koşu, üye, geçerlilik anı, dönem) konur."""
    monkeypatch.setenv("HAVADRM_SIMDI", simdi.isoformat())
    monkeypatch.setattr(net, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(arsiv, "_cube", {}), monkeypatch.setattr(arsiv, "_parca", {}), monkeypatch.setattr(arsiv, "_bilgi", {})
    monkeypatch.setattr(arsiv, "runs", lambda *a: list(kosular)), monkeypatch.setattr(arsiv, "_get", lambda *a, **k: None)
    monkeypatch.setattr(arsiv, "GLOBAL", ()), monkeypatch.setattr(anomali, "points", lambda: ())
    n, ec = len(arsiv.all_points()), model == "ecmwf_ifs025"

    def paralel(ex, fn, items, *a):
        if fn is arsiv._index_one:
            return [("u", i, 0, [(0, 0, key)]) for i, (_, _, alanlar, meta) in enumerate(items) for f in alanlar for key in ([(f, m, *meta) for m in range(20)] if ec else [(f, *meta)])]
        out = []
        for *_, ((_, _, key),) in items:
            f, m, r, s = key
            v = deger(f, r, m, r + timedelta(hours=s), 6)
            out.append((key, np.broadcast_to(np.asarray(v, "float32"), n).copy()))
        return out
    monkeypatch.setattr(arsiv, "_parallel", paralel)
    return arsiv.cube(model)


KOD = {r: i + 1 for i, (r, _) in enumerate(KOSULAR)}
iso = lambda r: r.strftime("%Y-%m-%dT%H:%M+00:00")
KELVIN = 273.15


def kod_deger(f, r, m, t, dt):
    """Her alan koşunun numarasını taşır: iki koşu karışırsa değer tam sayı çıkmaz."""
    return {"t850": KELVIN + KOD[r], "t2": KELVIN + KOD[r], "tp": 6.0 * KOD[r], "cs": 1.0}.get(f, 50.0)


# --- plan, ara değer ve toplam -------------------------------------------------------------------------

def test_her_istanbul_gunu_tek_kosudan(monkeypatch, tmp_path):
    kur(monkeypatch, tmp_path, kod_deger)
    P = ensemble.load("gfs05", forecast_days=35)["sile"]
    ad = {iso(r): k for r, k in KOD.items()}
    dz = arsiv.ELEV["gfs05"]["sile"] * .0065
    son = (UZAK + timedelta(hours=840 + 3)).replace(tzinfo=None)       # uzak koşu burada biter; sonrası boş kalır
    assert np.isnan(P["data"][T][0, [i for i, t in enumerate(P["times"]) if t > son]]).all()
    for i, t in enumerate(P["times"][:P["times"].index(son) + 1]):     # saat düzeyinde: değer hangi koşudansa etiketi de odur, ara değer iki koşudan alınmaz
        assert abs(P["data"][T][0, i] - ad[P["kosu"][i]]) < 1e-3 and abs(P["data"]["temperature_2m"][0, i] - dz - ad[P["kosu"][i]]) < 1e-3, t
        assert abs(P["data"]["precipitation"][0, i] - ad[P["kosu_b"][i]]) < 1e-3, t
    G = ensemble.gun_kosulari(P)
    assert G[date(2026, 12, 27)] == iso(ILK) and G[date(2026, 12, 28)] == iso(YENI) == G[DIKIS - timedelta(1)] and G[DIKIS] == iso(UZAK) == G[date(2027, 1, 30)]
    assert None not in G.values() and arsiv.koken("gfs05")["gun"][str(DIKIS)] == [iso(UZAK)]
    # gece yarısı: anlık değer başlayan günün, birikim biten günün
    i = P["times"].index(datetime(2027, 1, 12))
    assert (P["kosu"][i], P["kosu_b"][i]) == (iso(UZAK), iso(YENI)) and abs(P["dikis"][i]["biten"][T][0] - KOD[YENI]) < 1e-3 and np.allclose(P["dikis"][i]["baslayan"]["precipitation"][0], KOD[UZAK])


def test_onbellekten_okunan_kup_ayni_kokeni_tasir(monkeypatch, tmp_path):
    a = kur(monkeypatch, tmp_path, kod_deger)
    ilk, kok = ensemble.load("gfs05", forecast_days=35)["merkez"], arsiv.koken("gfs05")
    monkeypatch.setattr(arsiv, "_cube", {}), monkeypatch.setattr(arsiv, "_parca", {})
    monkeypatch.setattr(arsiv, "_parallel", lambda *a: pytest.fail("önbellek varken indirildi"))
    son = ensemble.load("gfs05", forecast_days=35)["merkez"]
    assert son["kosu"] == ilk["kosu"] and son["kosu_b"] == ilk["kosu_b"] and son["member_ids"] == list(range(31)) and arsiv.koken("gfs05") == kok and np.array_equal(ilk["data"][T], son["data"][T], equal_nan=True)
    assert len(a["parca"]) == 3


def test_kosu_siniri_sabit_bir_gune_bagli_degil():
    """Dikiş, en yeni koşunun ufkundan çıkar; yeni koşu 35 güne kendisi uzanıyorsa hiç yoktur."""
    son = lambda P: [x[0] for x in P]
    a, b = U(12, 26, 21), U(1, 30, 21, 2027)
    P = arsiv.parcalar("gfs05", KOSULAR, a, b)
    assert son(P) == [ILK, YENI, UZAK] and P[2][2] == U(1, 11, 21, 2027)
    P = arsiv.parcalar("gfs05", [(ILK, 384), *KOSULAR[3:]], a, b)              # 18Z koşusu bir gün önce biter
    assert son(P) == [ILK, UZAK] and P[1][2] == U(1, 10, 21, 2027)
    P = arsiv.parcalar("gfs05", [(U(12, 26, 0), 840), (U(12, 25, 18), 384)], a, b)
    assert son(P) == [UZAK]


def test_kosu_yoksa_ufkun_otesi_baska_kosuyla_doldurulmaz(monkeypatch, tmp_path):
    R = [(U(12, 26, 12), 360), (U(12, 26, 0), 360)]
    kur(monkeypatch, tmp_path, lambda f, r, m, t, dt: 280.0 if f in ("t850", "t2", "td") else 0.0, "ecmwf_ifs025", R)
    P = ensemble.load("ecmwf_ifs025", forecast_days=15)["merkez"]
    v = P["data"][T][0]
    son = max(t for t, x in zip(P["times"], v) if np.isfinite(x))
    assert son == datetime(2027, 1, 10, 15)                                  # 26 Aralık 12Z + 360 saat; İstanbul saatiyle 15.00


# --- geçiş zinciri ----------------------------------------------------------------------------------------

def zincir(gecis: datetime, soguk: datetime, kosu, n=40, uye=10, gecen=3):
    """gecis anında `gecen` numaralı üyede Balkan kapısı açık, soguk anında aynı numaralı üyede İstanbul ≤ −8 °C. 6 saatlik anlar."""
    ts = [datetime(2027, 1, 5, 3) + timedelta(hours=6 * i) for i in range(n)]
    bos = lambda x: np.full((uye, n), float(x))
    P = {p.key: {"times": ts, "kosu": [kosu(t) for t in ts], "data": {T: bos(2), YON: bos(180), HIZ: bos(8), MSL: bos(1010)}} for p in outbreak.PTS}
    i, j = ts.index(gecis), ts.index(soguk)
    P["balkan"]["data"][T][gecen, i], P["balkan"]["data"][YON][gecen, i] = -9, 340
    P["istanbul"]["data"][T][gecen, j] = -9
    return P


GECIS = datetime(2027, 1, 7, 9)


@pytest.mark.parametrize("saat,bagli", [(6, .1), (48, .1), (54, 0.0), (0, 0.0)])
def test_ayni_kosuda_6_ve_48_saat_baglanir(saat, bagli):
    P = zincir(GECIS, GECIS + timedelta(hours=saat), lambda t: "A")
    r = tasinim.scan(P)[GECIS.date()]
    assert r["gate"] == .1 and r["both"] == pytest.approx(bagli) and r["neden"] == ""
    h = tasinim.baglanti(P)[GECIS.date()]["hedef"]
    assert bool(h) == bool(bagli) and (not h or [int(i) for x in h.values() for i in np.flatnonzero(x["nw"])] == [3])


@pytest.mark.parametrize("sinir_saat", [6, 24, 48])
def test_gecis_bir_kosuda_soguma_sonraki_kosuda_eslesmez(sinir_saat):
    """Aynı numaralı üye: geçiş A koşusunda, İstanbul'un soğuması yalnız B koşusunda."""
    s = GECIS + timedelta(hours=sinir_saat)
    P = zincir(GECIS, s, lambda t: "A" if t < s else "B")
    r = tasinim.scan(P)[GECIS.date()]
    assert r["gate"] == .1 and r["both"] is None and r["nw_ist"] is None and r["neden"] == "geçiş ile sonraki 48 saat ayrı koşulardan"      # geçiş ölçümü silinmez
    b = tasinim.baglanti(P)[GECIS.date()]
    assert b["hedef"] == {} and s.date() not in b["hedef_tam"] and b["nw"].sum() == 1
    o = outbreak.analyse(P)[GECIS.date()]
    assert o["p_gate"] == .1 and o["p_reach_ist"] is None and o["p_reach_given_gate"] is None and "ayrı koşulardan" in o["ulasma_neden"]


def test_baslangic_bilinmiyorsa_baglanmaz():
    P = zincir(GECIS, GECIS + timedelta(hours=24), lambda t: None)
    r = tasinim.scan(P)[GECIS.date()]
    assert r["gate"] == .1 and r["both"] is None and r["neden"] == "koşu başlangıcı bilinmiyor" and tasinim.baglanti(P)[GECIS.date()]["hedef"] == {}


def test_yolu_iki_kosudan_birlestirmez():
    """Geçiş bugünün eski koşusunda, varış yeni koşuda: üyenin yolu "Balkanlar" diye yazılmaz."""
    s = datetime(2027, 1, 8, 3)
    f = lambda k: yollar.uyeler(tasinim.anlar(zincir(GECIS, s, k)), date(2027, 1, 7))[3][0]
    assert f(lambda t: "A") == "balkan" and f(lambda t: "A" if t.day < 8 else "B") == "belirsiz"
    assert yollar.uyeler(tasinim.anlar(zincir(GECIS, s, lambda t: None)), date(2027, 1, 7)) == []


def _sinir_deger(gecis, soguk_yeni=None, soguk_uzak=None):
    """Üye 3: yeni koşuda `gecis` anında Balkan kapısı açık; İstanbul verilen anlarda, verilen koşuda soğuk. Kapılar noktaya göre ayrılır."""
    A = arsiv.all_points()
    bal = next(i for i, p in enumerate(A) if (p.lat, p.lon) == (44.5, 26.0))
    ist = next(i for i, p in enumerate(A) if (p.lat, p.lon) == (41.01, 28.98))

    def deger(f, r, m, t, dt):
        v = np.full(len(A), {"t850": 275.0, "u850": 0.0, "v850": 8.0, "msl": 101000.0}.get(f, 0.0))
        if m == 3 and r == YENI and gecis <= t <= gecis + timedelta(hours=12):
            if f == "t850":
                v[bal] = 263.0
            elif f == "v850":
                v[bal] = -8.0                                        # güneye esen: kuzeyli rüzgâr
        if m == 3 and f == "t850" and (r == YENI and t == soguk_yeni or r == UZAK and t == soguk_uzak):
            v[ist] = 263.0
        return v
    return deger


def test_gercek_yukleyicide_kosu_sinirini_asan_bag_kurulmaz(monkeypatch, tmp_path):
    """11 Ocak geçişi yeni koşuda, İstanbul 12 Ocak'ta yalnız uzak koşuda soğuk (aynı numara). Eski motor bunu 1/31 sayıyordu."""
    gun = date(2027, 1, 11)
    kur(monkeypatch, tmp_path, _sinir_deger(U(1, 11, 0, 2027), soguk_uzak=U(1, 12, 6, 2027)))
    ham = outbreak.analyse(ensemble.load("gfs05", points=outbreak.PTS, forecast_days=35, variables=outbreak.VARS, six_hourly=True), True)
    assert ham[gun]["p_gate"] == pytest.approx(1 / 31) and ham[gun]["p_reach_ist"] is None and "ayrı koşulardan" in ham[gun]["ulasma_neden"] and ham[gun]["_uye"]["hedef"] == {}
    r = outbreak.load("gfs05", 35, True)[gun]                                # geçişi de sonraki 48 saati de veren tek koşu var: gün ondan okunur
    assert r["kosu"] == iso(UZAK) and r["p_gate"] == 0 and r["p_reach_ist"] == 0
    assert ham[date(2027, 1, 9)]["p_reach_ist"] == 0 and ham[date(2027, 1, 9)]["kosu"] == iso(YENI)


def test_gercek_yukleyicide_ayni_kosudaki_bag_durur(monkeypatch, tmp_path):
    kur(monkeypatch, tmp_path, _sinir_deger(U(1, 8, 0, 2027), soguk_yeni=U(1, 9, 6, 2027)))
    r = outbreak.load("gfs05", 35, True)[date(2027, 1, 8)]
    assert r["p_reach_ist"] == pytest.approx(1 / 31) and r["kosu"] == iso(YENI) and np.flatnonzero(r["_uye"]["hedef"][date(2027, 1, 9)]["nw"]).tolist() == [3]


# --- günlük, dönem ve rapor tüketicileri ----------------------------------------------------------------------

def test_desen_yumusatmasi_kosu_sinirinda_durur():
    a = np.array([[0.0], [0], [0], [9], [9], [9]])
    assert systems._smooth(a, 3)[2, 0] == 3 and systems._smooth(a, 3, list("AAABBB"))[:, 0].tolist() == [0, 0, 0, 9, 9, 9]
    assert systems._smooth(a, 3, [None] * 6)[:, 0].tolist() == a[:, 0].tolist()


def _kar(gun_kar, kosu):
    """{gün: kayıt}: gun_kar[i] = o gün kar gösteren üyeler."""
    kar = lambda L: np.array([2.0 if u in L else 0.0 for u in range(10)])
    return {date(2027, 1, 8) + timedelta(i): {"kar": kar(L), "nokta": kar(L)[None], "t": np.full(10, -5.0), "tort": np.full(10, -4.0), "mm": kar(L), "yon": None, "deniz": None, "kosu": kosu[i], "no": list(range(10))}
            for i, L in enumerate(gun_kar)}


def test_donem_payi_farkli_kosularin_uyelerini_birlestirmez():
    G = [date(2027, 1, 8) + timedelta(i) for i in range(3)]
    m = lambda k: senaryo.Uyeler(_kar([{0, 1}, {1, 2}, set()], k))
    assert senaryo.pay({"gfs": m("AAA")}, G) == {"gfs": .3}
    assert senaryo.pay({"gfs": m("AAB")}, G) == {} == senaryo.pay({"gfs": m([None] * 3)}, G) and senaryo.pay({"gfs": m("AAB")}, G[:2]) == {"gfs": .3}
    assert senaryo.pay({"gfs": m([None] * 3)}, G[:1]) == {"gfs": .2}              # tek gün kimlik bağı istemez
    x = m("AAB")
    x.ek = [_kar([{5}, set(), {5}], "BBB")]                                        # dönemin tümünü veren tek koşu
    assert senaryo.pay({"gfs": x}, G) == {"gfs": .1}


def test_oncu_ve_harita_ayni_kosunun_ayni_numarali_uyesinden():
    G = [date(2027, 1, 8)]
    L = [_kar([{0, 1}], "A")[G[0]]]
    A = lambda k: {r: {G[0]: np.arange(12.0)} for r in senaryo.BOLGE} | {"_kosu": {G[0]: k}, "_no": [11, *range(11)]}
    assert senaryo._ayni_uye(A("A"), "ural", G, L).tolist() == list(range(1, 11)) and senaryo._ayni_uye(A("B"), "ural", G, L) is None
    assert senaryo._ayni_uye(A("B") | {"_ek": [A("A")]}, "ural", G, L).tolist() == list(range(1, 11))


def test_haftalik_uye_yolu_iki_kosudan_kurulmaz():
    gunler = [{"date": str(date(2027, 1, 4) + timedelta(i)), "hours": 24, "models": ["NCEP GEFS"]} for i in range(7)]
    havuz = lambda k: {"NCEP GEFS": {date(2027, 1, 4) + timedelta(i): {"_rows": (np.arange(5), np.eye(7, 5, dtype=bool)[i], np.ones(5, bool)), "kosu": k(i)} for i in range(7)}}
    assert yorum.paths(gunler, havuz(lambda i: "A"))["any"] == 1 and yorum.paths(gunler, havuz(lambda i: "A" if i < 5 else "B")) == {} == yorum.paths(gunler, havuz(lambda i: None))


def test_alti_saatlik_toplam_kosu_sinirini_asmaz(monkeypatch, tmp_path):
    """Diyagramın 21–03 dilimi gece yarısını aşar: altı saatin hepsi başlayan günün koşusundan toplanır."""
    kur(monkeypatch, tmp_path, kod_deger)
    r = ensemble.load("gfs05", forecast_days=35)["merkez"]
    ts, _, p = diyagram.six_hourly(r)
    assert p[0, ts.index(datetime(2027, 1, 12, 3))] == pytest.approx(6 * KOD[UZAK], abs=1e-2) and p[0, ts.index(datetime(2027, 1, 11, 21))] == pytest.approx(6 * KOD[YENI], abs=1e-2)
    k = diyagram.uye_kosulari(r, "gfs05", 35, date(2026, 12, 27))
    assert k["kosug"]["2027-01-11"] != k["kosug"]["2027-01-12"] and any("2027-01-11" in x["gun"] and "2027-01-12" in x["gun"] for x in k["kargek"])


def test_gece_yarisi_fazi_birikimin_kosusundan(monkeypatch, tmp_path):
    """Yeni koşu soğuk, uzak koşu ılık: 11 Ocak'ın son saatindeki yağışın fazı ılık koşunun gece yarısı değerinden okunmaz."""
    def deger(f, r, m, t, dt):
        soguk = r == YENI
        return {"t850": 263.0 if soguk else 283.0, "t2": 271.0 if soguk else 288.0, "tp": 12.0, "cs": 0.0}.get(f, 95.0)
    kur(monkeypatch, tmp_path, deger)
    P = ensemble.load("gfs05", forecast_days=35)
    r = snow.model_daily(P, 10)
    assert r[date(2027, 1, 11)]["snow_mean_point"]["merkez"] == pytest.approx(24 * 2 * .7 / 2, rel=1e-3) and r[date(2027, 1, 12)]["p_snow"] == 0
    g = gunluk.uyeler(P, lambda d: 10)
    assert g[date(2027, 1, 12)]["cm"].max() == 0


# --- API yolu -------------------------------------------------------------------------------------------------

def test_api_kokeni_yalniz_son_kosunun_kapsadigi_saatte_bilinir():
    t = [datetime(2026, 12, 27) + timedelta(hours=i) for i in range(24 * 16 + 1)]
    k = ensemble._api_kosusu(t, "Europe/Istanbul", U(12, 27, 0), 360)
    G = ensemble.gun_kosulari({"times": t, **k})
    assert k["kosu"][2] is None and k["kosu"][3] == iso(U(12, 27, 0)) and k["kosu_b"][3] is None and k["kosu_b"][4] is not None
    assert G[date(2026, 12, 27)] is None and G[date(2026, 12, 28)] == G[date(2027, 1, 10)] == iso(U(12, 27, 0)) and G[date(2027, 1, 11)] is None
    assert set(ensemble.gun_kosulari({"times": t, **ensemble._api_kosusu(t, "Europe/Istanbul", None, 360)}).values()) == {None}


def test_elenen_uyenin_numarasi_ve_dikisi_birlikte_suzulur():
    d = {v: np.arange(4.0)[:, None] * np.ones((4, 30)) for v in ensemble.ZORUNLU}
    d["precipitation"][1, :] = np.nan
    r = ensemble.tam_uyeler({"a": {"times": [], "data": d, "member_ids": [0, 5, 6, 9], "dikis": {24: {"biten": {T: np.arange(4.0)}, "baslayan": {T: np.arange(4.0)[:, None]}}}}})["a"]
    assert r["member_ids"] == [0, 6, 9] and r["dikis"][24]["biten"][T].tolist() == [0, 2, 3] == r["data"][T][:, 0].tolist()


def test_gecisin_kosusu_gununkinden_ayriysa_raporda_yazar():
    """26 Kasım gerçek girdisi: 9 ve 10 Aralık'ın öteki değerleri 18Z'den, geçiş ve kapı sayıları sonraki 48 saatle birlikte 00Z'den."""
    import json
    from pathlib import Path

    from havadrm.analysis import analiz35
    G = json.loads((Path(__file__).parents[1] / "ornek/gunluk35/kasim/2026-11-26_0541Z.girdi.json").read_text())
    assert analiz35.gecis_kosusu(G, "gefs16") == {"2026-12-09": "2026-11-25T00:00+00:00", "2026-12-10": "2026-11-25T00:00+00:00"} and analiz35.gecis_kosusu(G, "ifs_ens") == analiz35.gecis_kosusu(G, "gem") == {}
    assert "Soğuk geçiş ve kapı sayıları 9 Aralık, 10 Aralık için 25.11 00.00 koşusundan" in analiz35.metin(analiz35.analiz(G))
