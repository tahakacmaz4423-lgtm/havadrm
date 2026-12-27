"""7C.3: öncü iki günün örneklemesi ve kaymanın vadesi. Küpler YAPAYDIR; anları projenin kendi indirme planından (`arsiv.plan`) gelir, ağ kullanılmaz."""
import ast
import json
import socket
import subprocess
import sys
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from araclar import oncu35 as o
from havadrm import gunluk35
from havadrm.analysis import dallar35, izlem35, systems
from havadrm.sources import arsiv

UTC = timezone.utc
BUGUN = "2026-12-27"
R18, R00 = datetime(2026, 12, 26, 18, tzinfo=UTC), datetime(2026, 12, 26, tzinfo=UTC)
BAS = datetime(2026, 12, 26, 21, tzinfo=UTC)                    # İstanbul'da 27 Aralık 00.00
D = "2027-01-04"
GIRDI = {"a27": "gunluk35_cift/aralik/2026-12-27_0541Z", "aksam": "gunluk35_canli/2026-12-27_1848Z", "k26": "gunluk35_cift/kasim/2026-11-26_0541Z"}
oku = lambda k: json.loads(Path("ornek", GIRDI[k] + ".girdi.json").read_text(encoding="utf-8"))
h = lambda g, s=0: o._saat(g, s)


def kup(model="gfs05", rs=((R18, 384), (R00, 840)), n=6, tohum=1):
    son = BAS + timedelta(days=arsiv.MODELS[model][2])
    pl, rng, N = arsiv.plan(model, list(rs), BAS, son), np.random.default_rng(tohum), len(arsiv.all_points())
    C = systems.coefficients()["daily"]["index"]
    c = {"parca": np.array([[arsiv._saat(r), arsiv._saat(lo), arsiv._saat(hi)] for r, _, lo, hi in arsiv.parcalar(model, list(rs), BAS, son)]), "uye": np.arange(n)}
    for k, f in o.ALAN.items():
        t, r = (np.array([arsiv._saat(x[i]) for x in pl[f]]) for i in (0, 1))
        nrm = np.array([-C[k]["clim"][systems._doy(o._an(x).date())] for x in t]) + (273.15 if k == "balkan" else 0)
        x = nrm[None, :, None] + rng.normal(0, 3 if k == "balkan" else 40, (n, len(t), 1)) + np.zeros(N)
        c[f] = (t, np.array([x[3] for x in pl[f]]), x.astype("float32"), r)
    return c


def degistir(c, f, sec, ek):
    """Seçilen satırlara ek konmuş yeni küp."""
    t, d, x, r = c[f]
    x = x.copy()
    x[:, sec(t, r)] += ek
    return c | {f: (t, d, x, r)}


def sil(c, f, sec):
    t, d, x, r = c[f]
    k = ~sec(t, r)
    return c | {f: (t[k], d[k], x[:, k], r[k])}


def deger(c, tur, g, k="oluk", model="gfs05"):
    return o.ornek(c, model, k, g, o.gun_kosusu(c, g), tur)


# --- hedef gün sızması -----------------------------------------------------------------------------------

def test_hedef_gun_degisince_onceki_grup_degismez():
    """Hedef günün 00 UTC'si ve sonrası değişir: iki anlık örnek aynı kalır, 7C.1'in Z500 ortalaması sekizde bir oynar."""
    c = kup()
    y = degistir(c, "z500", lambda t, r: t >= h(D), 400)
    y = degistir(y, "t850", lambda t, r: t >= h(D), 20)
    p, q = (o._gun(x, "gfs05", BUGUN, D) for x in (c, y))
    assert p["gruplar"]["iki/yok"] == q["gruplar"]["iki/yok"] and p["gruplar"]["iki_z/yok"] == q["gruplar"]["iki_z/yok"]
    d1 = "2027-01-03"
    for k in o.ALAN:
        assert deger(c, "iki", d1, k) == deger(y, "iki", d1, k)
    assert np.allclose(np.subtract(deger(y, "dort", d1)[0], deger(c, "dort", d1)[0]), 50, atol=1)      # 400 / 8
    assert deger(c, "dort", d1, "balkan") == deger(y, "dort", d1, "balkan")                            # T850 altı saatte bir; ara hesap yok
    assert deger(c, "dort", "2027-01-02") == deger(y, "dort", "2027-01-02")                            # D-2 hiç etkilenmez


def test_sizma_grubu_degistirebilir():
    """YAPAY: iki öncü günün kendi anları hep alçak; yalnız hedef günün 00 UTC'si çok yüksek. 7C.1 örneği grubu değiştirir, iki anlık örnek değiştirmez."""
    c = kup()
    for k, f in o.ALAN.items():
        t, d, x, r = c[f]
        nrm = np.array([-systems.coefficients()["daily"]["index"][k]["clim"][systems._doy(o._an(q).date())] for q in t]) + (273.15 if k == "balkan" else 0)
        x = np.repeat((nrm - (2 if k == "balkan" else 30))[None, :, None], len(c["uye"]), 0) + np.zeros(x.shape[2])
        c[f] = (t, d, x, r)
    y = degistir(c, "z500", lambda t, r: t == h(D), 400)
    assert o._gun(c, "gfs05", BUGUN, D)["gruplar"]["dort/yok"] == {"serin_dusuk": 6}
    x = o._gun(y, "gfs05", BUGUN, D)
    assert x["gruplar"]["dort/yok"] == {"karisik": 6} and x["gruplar"]["iki_z/yok"] == x["gruplar"]["iki/yok"] == {"serin_dusuk": 6}
    assert x["degisen"]["ornekleme_z500"] == 6 and x["degisen"]["vade_sayimi"] == 0


def test_hedef_payi():
    c = kup()
    assert o.hedef_payi(c, "z500", arsiv._saat(R18), D) == pytest.approx(1 / 8)
    assert o.hedef_payi(c, "t850", arsiv._saat(R18), D) == 0
    assert o.hedef_payi(c, "z500", arsiv._saat(R00), "2027-01-20") == pytest.approx(3 / 8)            # 24 saatlik aralıkta 06, 12 ve 18 UTC


# --- 7C.1 ile aynı zincir --------------------------------------------------------------------------------

@pytest.mark.parametrize("model,rs", [("gfs05", ((R18, 384), (R00, 840))), ("ecmwf_ifs025", ((datetime(2026, 12, 26, 12, tzinfo=UTC), 360),))])
def test_dort_uretim_zinciriyle_ayni(monkeypatch, model, rs):
    """`dort`, `arsiv.load` → `uye_sapmalari` → `buyuk_olcek` yolunun yazdığı değerdir."""
    c = kup(model, rs)
    monkeypatch.setattr(arsiv, "cube", lambda _: c)
    monkeypatch.setattr(arsiv, "simdi", lambda: datetime(2026, 12, 27, 5, 41, tzinfo=UTC))
    monkeypatch.setattr(gunluk35.arsiv, "koken", lambda _: {"parca": [], "gun": {}})
    c |= {"msl": c["z500"]}                                     # poyraz bu karşılaştırmada kullanılmaz
    U = systems.uye_sapmalari(arsiv.load(model, systems.grid(), 14, list(systems.FIELD_VAR.values()), True, "Europe/Istanbul"))
    kod = {v: k for k, v in gunluk35.ARSIV.items()}[model]
    B = gunluk35.buyuk_olcek({"desen_uye": {model: U}}, date.fromisoformat(BUGUN))[kod]["desen"]
    assert len(B) > 10
    for g, r in B.items():
        assert datetime.fromisoformat(r["kosu"]) == o._an(o.gun_kosusu(c, g))
        for k in o.ALAN:
            assert deger(c, "dort", g, k, model)[0] == r["d"][k], (g, k)


# --- koşu, adım, geçerlilik ------------------------------------------------------------------------------

def test_iki_anin_kendisi():
    """Örnek iki satırın ortalamasıdır; adım geçerlilik eksi koşudur."""
    c, r, g = kup(), arsiv._saat(R18), "2027-01-03"
    ix = [o.ham_an(c, "gfs05", "z500", r, h(g, s))[0] for s in (0, 12)]
    assert [c["z500"][0][i] - c["z500"][3][i] for i in ix] == [174, 186] == o._gun(c, "gfs05", BUGUN, D)["adim"][1]
    nrm = -systems.coefficients()["daily"]["index"]["oluk"]["clim"][systems._doy(date.fromisoformat(g))]
    assert deger(c, "iki", g)[0] == [int(round(v)) for v in c["z500"][2][:, ix, 0].astype(float).mean(1) - nrm]


def test_adim_dizisi_donem_uzunlugudur():
    c = kup()
    assert set(c["z500"][1][c["z500"][3] == arsiv._saat(R18)].tolist()) <= {12, 24}


def test_baska_kosu_doldurmaz():
    """12 UTC anı yalnız öteki koşuda varsa gün ölçülemez; dört saatlik hesap da aynı anı ara değerle doldurduğu için iki anlık örnekte kullanılmaz."""
    c = kup()
    y = sil(c, "z500", lambda t, r: (t == h("2027-01-03", 12)) & (r == arsiv._saat(R18)))
    ek = lambda a, v, eksen=0: np.concatenate([a, v], eksen)
    t, d, x, r = y["z500"]
    y["z500"] = (ek(t, [h("2027-01-03", 12)]), ek(d, [12]), ek(x, x[:, :1], 1), ek(r, [arsiv._saat(R00)]))
    assert o._gun(y, "gfs05", BUGUN, D)["neden"] == "z500 12 UTC anı arşivde yok"
    assert "neden" not in o._gun(y, "gfs05", BUGUN, "2027-01-01")


def test_kosu_degisen_gun_olculmez():
    c = kup()
    x = {d: o._gun(c, "gfs05", BUGUN, d) for d in ("2027-01-10", "2027-01-12")}
    assert o.gun_kosusu(c, "2027-01-10") == arsiv._saat(R18) and o.gun_kosusu(c, "2027-01-12") == arsiv._saat(R00)
    assert x["2027-01-12"]["neden"] == "öncü günler ve hedef gün tek koşuyla kapsanmıyor"


@pytest.mark.parametrize("bozan", ["yinelenen_an", "yarim_adim", "birim", "uye", "kosu_saati"])
def test_bozuk_kup_reddedilir(bozan):
    c = kup()
    t, d, x, r = c["z500"]
    s = h("2027-01-03", 12)
    if bozan == "yinelenen_an":
        i = np.flatnonzero((t == s) & (r == arsiv._saat(R18)))
        c["z500"] = (np.append(t, t[i]), np.append(d, d[i]), np.concatenate([x, x[:, i]], 1), np.append(r, r[i]))
        assert "iki kez" in o._gun(c, "gfs05", BUGUN, D)["neden"]
        return
    if bozan == "yarim_adim":
        assert o.ham_an(c | {"z500": (t + 1, d, x, r)}, "gfs05", "z500", arsiv._saat(R18), s + 1)[0] is None
        return
    c |= {"birim": {"z500": (t, d, x * 9.80665, r)}, "uye": {"uye": np.zeros(6, int)}, "kosu_saati": {"z500": (t, d, x, r + 1)}}[bozan]
    with pytest.raises(ValueError):
        o.kup_analiz(c, "gfs05", BUGUN)


def test_eksik_uye_her_ornekten_cikar():
    c = kup()
    t, d, x, r = c["z500"]
    x = x.copy()
    x[2, (t == h("2027-01-03", 12)) & (r == arsiv._saat(R18))] = np.nan
    y = o._gun(c | {"z500": (t, d, x, r)}, "gfs05", BUGUN, D)
    assert y["n"] == 5 and y["eksik_uye"] == [2] and all(sum(v.values()) == 5 for v in y["gruplar"].values())


# --- 396. saat --------------------------------------------------------------------------------------------

def test_uzun_gefs_396_sonrasi_doldurulmaz():
    """Bugünkü indirme planında 26 Aralık 00 UTC koşusunun son 12 UTC Z500 adımı 396 (11 Ocak). Sonraki günler ölçülemez; T850'nin 12 UTC'si sürse de."""
    R = o.kup_analiz(kup(rs=((R00, 840),)), "gfs05", BUGUN)
    son = R["son_12utc_adimi"]["2026-12-26T00:00+00:00"]
    assert son["z500"] == 396 and son["t850"] > 396
    assert "neden" not in R["gunler"]["2027-01-12"] and R["gunler"]["2027-01-12"]["adim"][1] == [384, 396]
    for d, x in R["gunler"].items():
        if d > "2027-01-12":
            assert "neden" in x, d
    assert R["olculemeyen"]["z500 12 UTC anı arşivde yok"] == 18     # 13–30 Ocak


# --- kayma ------------------------------------------------------------------------------------------------

def test_kosu_vadesi_elle():
    """18 UTC koşusunda 3 Ocak'ın 00+12 örneğinin ortası (06 UTC) koşudan 180 saat ileridedir; rapor günü 7 sayar."""
    v = o.vadeler(BUGUN, arsiv._saat(R18), ["2027-01-02", "2027-01-03"], 6)
    assert v == {"rapor": [6, 7], "kosu": [6.5, 7.5]}
    assert o.vadeler(BUGUN, arsiv._saat(R00), ["2027-01-03"], 0)["kosu"] == [8]


def test_kayma_yonu_ve_siniri():
    e = o.kayma("desen", [6, 11])
    assert e["balkan"] == pytest.approx([.10 * 4.289, .18 * 4.289]) and e["oluk"] == pytest.approx([.07 * 80.75, .11 * 80.75])
    assert o.kayma("desen", [1.9, 3]) is None and o.kayma("desen", [31.5, 32.5]) is None
    assert o.kayma("hareket", [10, 12]) is None and o.kayma("hareket", [11, 12])


def test_rapor_gunu_yalniz_rapor_vadesini_oynatir():
    c = kup()
    p, q = (o._gun(c, "gfs05", b, D) for b in (BUGUN, "2026-12-26"))
    for k in p["gruplar"]:
        assert k.endswith("/rapor") or p["gruplar"][k] == q["gruplar"][k]
    assert p["vade"]["iki"]["kosu"] == q["vade"]["iki"]["kosu"] and p["vade"]["iki"]["rapor"] != q["vade"]["iki"]["rapor"]


def test_ifs_kaymasi_uydurulmaz():
    R = o.kup_analiz(kup("ecmwf_ifs025", ((datetime(2026, 12, 26, 12, tzinfo=UTC), 360),)), "ecmwf_ifs025", BUGUN)
    assert R["toplam"]["ornekleme_z500"]["uye_gun"] > 0
    assert all(R["toplam"][k]["uye_gun"] == 0 for k in o.KARSILASTIRMA if not k.startswith("ornekleme"))


def test_etkiler_ayri():
    """Her satır, adı geçen iki üye dizisinin farkıdır; örnekleme satırlarında kayma, vade satırlarında örnekleme değişmez."""
    for ad, ((s, k), (t, m)) in o.KARSILASTIRMA.items():
        assert ad == "ikisi_birlikte" or (s == t) != (k == m), ad
    R = o.kup_analiz(kup(n=31), "gfs05", BUGUN)["toplam"]
    assert R["ornekleme_z500"]["degisen"] > 0 and R["ornekleme_iki_alan"]["uye_gun"] == R["ornekleme_z500"]["uye_gun"]


# --- kayıtlı girdiler ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("k", list(GIRDI))
def test_kayitli_girdide_yalniz_vade(k):
    G = oku(k)
    ilk = deepcopy(G)
    R = o.girdi_analiz(G)
    assert G == ilk and R["ornekleme"] is None and "Örnekleme etkisi ölçülemedi" in o.metin(R)
    X = dallar35.analiz(G)["gunler"]
    for u, r in R["urunler"].items():
        assert r["uye_gun"] + r["tablo_disi_uye_gun"] == sum(d[u]["n"] for d in X.values() if "neden" not in d[u])


def test_kayitli_sayilar():
    A = {k: {u: (r["uye_gun"], r["kayma_rapor_vadesi"], r["kayma_kosu_vadesi"], r["vade_sayimi"], r["vade_farki"]) for u, r in o.girdi_analiz(oku(k))["urunler"].items()} for k in ("a27", "aksam")}
    assert A == {"a27": {"gefs16": (341, 40, 46, 7, [0.625]), "gefs35": (620, 96, 94, 2, [1])},
                 "aksam": {"gefs16": (341, 43, 43, 1, [-0.125]), "gefs35": (620, 96, 94, 2, [1])}}
    assert izlem35.vade_olcumu(oku("aksam"))["gefs35"]["iki_sayim_farkli"] == 2         # 00 UTC serisinde 7C.2'nin gün sayımıyla aynı


# --- araç ve yalıtım -----------------------------------------------------------------------------------------

def test_kup_dosyasi_ve_arac(tmp_path):
    c = kup()
    np.savez_compressed(tmp_path / "k.npz", parca=c["parca"], uye=c["uye"], **{f + e: c[f][i] for f in o.ALAN.values() for i, e in enumerate(("_t", "_d", "", "_r"))})
    x = subprocess.run([sys.executable, "-m", "araclar.oncu35", "--kup", str(tmp_path / "k.npz"), "--model", "gfs05", "--bugun", BUGUN, "--json"], capture_output=True, text=True, check=True)
    assert json.loads(x.stdout) == json.loads(json.dumps(o.kup_analiz(c, "gfs05", BUGUN)))
    m = o.metin(o.kup_analiz(c, "gfs05", BUGUN))
    assert "tam gün ortalaması değildir" in m and "olasılık ya da tahmin başarısı değildir" in m
    np.savez(tmp_path / "b.npz", uye=c["uye"])
    with pytest.raises(ValueError, match="z500_t"):
        o.kup_oku(tmp_path / "b.npz")


def test_agsiz(monkeypatch):
    def yok(*_, **__):
        raise AssertionError("ağ kullanıldı")
    monkeypatch.setattr(socket, "socket", yok)
    monkeypatch.setattr(socket, "create_connection", yok)
    o.metin(o.girdi_analiz(oku("aksam")))
    o.kup_analiz(kup(), "gfs05", BUGUN)


def test_hicbir_dosya_baglamaz():
    for f in [*Path("havadrm").rglob("*.py"), *Path("araclar").glob("*.py")]:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            ad = [x.name for x in n.names] + [getattr(n, "module", "") or ""] if isinstance(n, (ast.Import, ast.ImportFrom)) else []
            assert not any("oncu35" in x for x in ad), f
