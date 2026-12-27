"""7C.3: öncü gün örneklemesi hedef günü görmez; kayma vadesi model başlangıcından sayılır.

Küpler YAPAY'dır: satırları gerçek indirme planından (`arsiv.plan`), değerleri sayı üretecinden. `KAYITLI` testleri depodaki işlenmiş girdileri okur. Ham saatli Z500 kaydı depoda yok."""
import ast
import copy
import json
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from araclar import ornekleme35 as o
from havadrm import gunluk35
from havadrm.analysis import analiz35 as a, dallar35 as m, hareket, senaryo35 as s, systems
from havadrm.sources import arsiv

O = Path("ornek")
YOL = {"aksam": O / "gunluk35_canli/2026-12-27_1848Z.girdi.json", "a27": O / "gunluk35_cift/aralik/2026-12-27_0541Z.girdi.json"}
oku = lambda k: json.loads(YOL[k].read_text(encoding="utf-8"))
UTC = timezone.utc
BUGUN, D = "2026-12-27", "2027-01-03"
G2 = ["2027-01-01", "2027-01-02"]
YENI = datetime(2026, 12, 26, 18, tzinfo=UTC)
N = 12


def kup(model="gfs05", kosular=((YENI, 384), (datetime(2026, 12, 26, tzinfo=UTC), 840)), gun=16, tohum=1):
    """YAPAY değerler, gerçek plan. Üye değerleri normalin iki yanında dolaşır; 24 saatlik değişim büyüktür."""
    bas = datetime(2026, 12, 26, 21, tzinfo=UTC)
    son = bas + timedelta(gun)
    P, pl = arsiv.parcalar(model, list(kosular), bas, son), arsiv.plan(model, list(kosular), bas, son)
    r, n = np.random.default_rng(tohum), len(arsiv.all_points())
    I = systems.coefficients()["daily"]["index"]
    out = {"parca": np.array([[arsiv._saat(x) for x in (k, lo, hi)] for k, _, lo, hi in P]), "uc": np.empty((0, 4)), "uye": np.arange(N)}
    for f, (k, g) in {"t850": ("balkan", 3), "z500": ("oluk", 40), "msl": ("poyraz", 0)}.items():
        t = np.array([arsiv._saat(x[0]) for x in pl[f]])
        taban = np.full(len(t), 101500.) if f == "msl" else np.array([-I[k]["clim"][systems._doy(x[0].date())] for x in pl[f]]) + (273.15 if f == "t850" else 0)
        v = taban[None, :, None] + g * (r.normal(size=(N, 1, 1)) + r.normal(size=(N, len(t), 1))) + r.normal(size=(1, 1, n)) * (f != "msl")
        out[f] = (t, np.array([x[3] for x in pl[f]]), v.astype("float32"), np.array([arsiv._saat(x[1]) for x in pl[f]]))
    return out


def degis(c, f, sec, ek):
    c = copy.deepcopy(c)
    c[f][2][:, sec(c[f][0], c[f][3])] += ek
    return c


def cikar(c, f, an):
    c = dict(c)
    q = c[f][0] != an
    c[f] = (c[f][0][q], c[f][1][q], c[f][2][:, q], c[f][3][q])
    return c


@pytest.fixture(scope="module")
def C():
    return kup()


# --- eski hesap ve sızma ------------------------------------------------------------------------------------

def uretim(c, monkeypatch, model="gfs05"):
    """Üretim zinciri: arsiv.load → uye_sapmalari → buyuk_olcek."""
    monkeypatch.setattr(arsiv, "cube", lambda _: c)
    monkeypatch.setattr(arsiv, "_window", lambda n, tz: (datetime(2026, 12, 26, 21, tzinfo=UTC), datetime(2026, 12, 26, 21, tzinfo=UTC) + timedelta(n)))
    monkeypatch.setattr(gunluk35.arsiv, "koken", lambda _: {"x": 1})
    U = systems.uye_sapmalari(arsiv.load(model, systems.grid(), 16, list(systems.FIELD_VAR.values()), True, "Europe/Istanbul"))
    return gunluk35.buyuk_olcek({"desen_uye": {model: U}}, date.fromisoformat(BUGUN))


def test_eski_uretim_zinciriyle_ayni(C, monkeypatch):
    B = uretim(C, monkeypatch)["gefs16"]["desen"]
    R = o.ornekleme(C, "gfs05", BUGUN)["gunler"]
    n = 0
    for d, x in R.items():
        if "neden" in x:
            continue
        for u in range(N):
            v = [[B[g]["d"][k][u] for g in x["oncu"]] for k in ("balkan", "oluk")]
            assert x["uyeler"]["eski"][u] == m.dal(*v)
            n += 1
    assert n >= 10 * N


def test_hedef_gun_yeni_ornekleri_degistiremez(C):
    """Asıl kabul testi. Hedef günün 00 UTC'sinden sonraki her değer bozulur: eski grup değişir, kayıtlı anlarla kurulan grup değişmez."""
    X = degis(degis(C, "z500", lambda t, r: t >= o._saat(D), 900), "t850", lambda t, r: t >= o._saat(D), 40)
    p, q = o._hedef(C, "gfs05", BUGUN, D), o._hedef(X, "gfs05", BUGUN, D)
    assert p["uyeler"]["z_iki"] == q["uyeler"]["z_iki"] and p["uyeler"]["iki"] == q["uyeler"]["iki"]
    assert p["uyeler"]["eski"] != q["uyeler"]["eski"]
    assert p["gruplar"]["iki"] == q["gruplar"]["iki"]          # kayma uygulanmış gruplar da
    T = degis(C, "t850", lambda t, r: t >= o._saat(D), 40)     # GEFS'in ilk 16 gününde T850 altı saatlik kayıtlıdır, sızma yalnız Z500'dedir
    assert o._hedef(T, "gfs05", BUGUN, D)["uyeler"] == p["uyeler"]


def test_oncu_an_yeni_ornekleri_degistirir(C):
    X = degis(C, "z500", lambda t, r: t == o._saat(G2[1], 12), 900)
    assert o._hedef(X, "gfs05", BUGUN, D)["uyeler"]["iki"] != o._hedef(C, "gfs05", BUGUN, D)["uyeler"]["iki"]


def test_fark_sekizde_bir(C):
    R, g = o._saat("2026-12-26", 18), G2[1]
    z = lambda t: C["z500"][2][:, o.an(C, "gfs05", "z500", R, t)[0]].astype(float)
    yer = [i for i, p in enumerate(arsiv.all_points()) if (p.lat, p.lon) in ((40, 20), (40, 30))]
    bek = (z(o._saat(D)) - z(o._saat(g)))[:, yer].mean(1) / 8
    fark = np.array(o.sapma(C, "gfs05", R, g, "oluk", o.DORT)) - np.array(o.sapma(C, "gfs05", R, g, "oluk", o.IKI))
    assert len(yer) == 2 and np.abs(bek).max() > 5 and np.abs(fark - bek).max() <= 1.01           # iki değer de 1 m'ye yuvarlı


# --- anların doğrulanması ---------------------------------------------------------------------------------------

def test_an_kosu_adim_gecerlilik(C):
    x = o._hedef(C, "gfs05", BUGUN, D)
    assert x["kosu"] == "2026-12-26T18:00+00:00"
    for f in ("t850", "z500"):
        assert [(q["gecerli"][:13], q["adim"]) for q in x["anlar"][f]] == [("2027-01-01T00", 126), ("2027-01-01T12", 138), ("2027-01-02T00", 150), ("2027-01-02T12", 162)]
    assert set(C["z500"][1]) == {12, 24}                       # `_d` dönem uzunluğudur, adım değildir


def test_eksik_an_doldurulmaz(C):
    X = cikar(C, "z500", o._saat(G2[1], 12))
    x = o._hedef(X, "gfs05", BUGUN, D)
    assert "2027-01-02T12:00" in x["neden"] and "gruplar" not in x
    assert None not in o.sapma(X, "gfs05", o._saat("2026-12-26", 18), G2[1], "oluk", o.DORT)      # eski hesap aynı boşluğu ara değerle kapatıyor


def test_baska_kosunun_ani_kullanilmaz(C):
    R = o._saat("2026-12-26", 18)
    X = copy.deepcopy(C)
    X["z500"][3][(X["z500"][0] == o._saat(G2[0])) & (X["z500"][3] == R)] = R - 18
    assert "kaydında yok" in o._hedef(X, "gfs05", BUGUN, D)["neden"]
    Y = copy.deepcopy(C)
    Y["parca"] = np.array([[R - 18, o._saat("2026-12-26", 21), o._saat(G2[0], 21)], [R, o._saat(G2[0], 21), o._saat("2027-01-11", 21)]])
    assert "aynı koşudan değil" in o._hedef(Y, "gfs05", BUGUN, D)["neden"]


def test_yinelenen_ve_uyusmayan_an(C):
    R, t = o._saat("2026-12-26", 18), o._saat(G2[0])
    X = dict(C, z500=tuple(np.concatenate([v, v], axis=i == 2 and 1 or 0) for i, v in enumerate(C["z500"])))
    with pytest.raises(o.Yok, match="birden çok"):
        o.an(X, "gfs05", "z500", R, t)
    for kosu, model in ((t + 6, "gfs05"), (t - 390, "gfs05"), (t - 3, "gfs05"), (t - 6, "ecmwf_ifs025")):     # gelecek koşu, ufuk dışı, saat dışı, IFS'te olmayan koşu
        Y = dict(C, z500=(np.array([t]), np.array([12]), C["z500"][2][:, :1], np.array([kosu])))
        with pytest.raises(o.Yok, match="uyuşmuyor"):
            o.an(Y, model, "z500", kosu, t)


def test_uzun_seride_son_12_utc_396():
    """Sınır projenin indirme planından gelir; kaynakta 12 UTC olup olmadığını göstermez."""
    k = datetime(2026, 12, 26, tzinfo=UTC)
    c = kup(kosular=((k, 840),), gun=20)
    t, R = c["z500"][0], o._saat("2026-12-26")
    assert max(x for x in t if x % 24 == 12) - R == o.Z12_SON
    assert o.an(c, "gfs05", "z500", R, R + 396)[1] == 396
    with pytest.raises(o.Yok, match="yok"):
        o.an(c, "gfs05", "z500", R, R + 420)
    assert "gruplar" in o._hedef(c, "gfs05", BUGUN, "2027-01-12") and "neden" in o._hedef(c, "gfs05", BUGUN, "2027-01-13")


def test_eksik_uye_degisti_sayilmaz(C):
    X = copy.deepcopy(C)
    X["z500"][2][4, X["z500"][0] == o._saat(G2[1], 12)] = np.nan
    x = o._hedef(X, "gfs05", BUGUN, D)
    assert x["uyeler"]["iki"][4] == "eksik" and x["degisen"]["ornekleme eski→iki"][1] == N - 1
    assert o._degisen({1: "eksik", 2: "karisik"}, {1: "karisik", 2: "serin_dusuk"}) == [1, 1]


def test_uye_ekseni(C):
    assert "neden" in o.ornekleme(dict(C, uye=np.array([0] * N)), "gfs05", BUGUN)
    assert "neden" in o.ornekleme(dict(C, uye=np.arange(N - 1)), "gfs05", BUGUN)


# --- kayma vadesi -----------------------------------------------------------------------------------------------

def test_vade_model_baslangicindan():
    R = o._saat("2026-12-26", 18)
    x, y, sd = systems.DRIFT_LEAD, systems.DRIFT["gfs05"]["balkan"], systems.coefficients()["daily"]["index"]["balkan"]["sd"]
    E = o.ekler("desen", R, G2, o.ORNEKLEME["iki"])["balkan"]
    assert E == pytest.approx([np.mean([np.interp(v, x, y) for v in L]) * sd for L in ((5.25, 5.75), (6.25, 6.75))])
    T = o.ekler("desen", R, G2, o.ORNEKLEME["iki"], takvim=True)["balkan"]
    assert T == pytest.approx([np.interp(v, x, y) * sd for v in (6, 7)])
    assert s._ekler("desen", "NCEP", BUGUN, G2)["kaymasiz"]["balkan"] == pytest.approx([np.interp(v, x, y) * sd for v in (5, 6)])       # 7C.1: rapor günü


def test_tablo_disi_uzatilmaz():
    assert o.kayma("desen", "oluk", [1.75, 2.25]) is None and o.kayma("desen", "oluk", [2, 2.5]) > 0 and o.kayma("desen", "oluk", [32.25]) is None
    assert o.kayma("hareket", "oluk", [10.9]) is None and o.kayma("hareket", "oluk", [32.1]) is None
    T = hareket.tablo()["isaret"]["oluk"]
    assert o.kayma("hareket", "oluk", [11]) == pytest.approx(T["kayma"][0] * T["sd"])


def test_iki_etki_ayri(C):
    """Kayma örnekleme satırlarını, örnekleme de kaymanın vadesini değiştirmez; IFS'e kayma uygulanmaz."""
    x = o._hedef(C, "gfs05", BUGUN, D)
    y = o._hedef(C, "gfs05", "2026-12-26", D)                  # yalnız rapor günü değişti: koşu vadesi ve ham gruplar aynı kalır
    assert x["uyeler"] == y["uyeler"] and all(x["gruplar"][k]["saat"] == y["gruplar"][k]["saat"] for k in x["gruplar"])
    c = kup("ecmwf_ifs025", ((datetime(2026, 12, 27, tzinfo=UTC), 360), (datetime(2026, 12, 26, 12, tzinfo=UTC), 360)), 15)
    r = o.ornekleme(c, "ecmwf_ifs025", BUGUN)
    assert set(r["toplam"]) == {"ornekleme eski→z_iki", "ornekleme eski→iki"} and r["toplam"]["ornekleme eski→iki"][1] > 8 * N


def test_kayitli_vade_7c2_ile_tutarli():
    """KAYITLI. 7C.2'nin sayımı tablo dışı günleri içeriyordu: ayrı yazılan iki parça onu verir."""
    r = o.vade(oku("aksam"))
    x, y = r["gefs35"], r["gefs16"]
    assert x["toplam"]["ham→rapor"][0] + x["tablo_disi"]["degisen"][0] == 117 and x["toplam"]["ham→rapor"][1] + x["tablo_disi"]["degisen"][1] == 775
    assert x["toplam"]["takvim→saat"] == [0, 651] and x["toplam"]["rapor→saat"] == [2, 651]        # 00 UTC koşu ve an: iki sayım aynı
    assert y["toplam"]["ham→rapor"][0] + y["tablo_disi"]["degisen"][0] == 44
    z = o.vade(oku("a27"))["gefs16"]
    assert z["kosu"] == ["2026-12-26T18:00+00:00"] and [z["toplam"][k][0] for k in ("ham→rapor", "ham→takvim", "ham→saat", "rapor→saat")] == [40, 49, 46, 7]


# --- girdi, yalıtım, araç ------------------------------------------------------------------------------------------

def kaydet(c, yol):
    np.savez(yol, parca=c["parca"], uye=c["uye"], cs=np.zeros(1), **{f + e: c[f][i] for f in ("t850", "z500") for i, e in enumerate(("_t", "_d", "", "_r"))})
    return yol


def test_kup_girdiye_ait_olmali(C, monkeypatch, tmp_path):
    G = oku("aksam")
    assert "bu girdiye ait değil" in o.analiz(G, kaydet(C, tmp_path / "k.npz"))["ornekleme"]["neden"]
    G["buyuk"]["gefs16"]["desen"] = uretim(C, monkeypatch)["gefs16"]["desen"]
    r = o.analiz(G, tmp_path / "k.npz")
    assert r["ornekleme"]["kayitla_eslesen_gun"] >= 14 and r["ornekleme"]["toplam"]["ornekleme eski→iki"][1] and "eski→z_iki" in o.metin(r)
    X = degis(C, "z500", lambda t, _: t == o._saat(G2[0]), 60)                                    # koşu ve üyeler aynı, tek anın değeri başka
    assert "oluk değerleri farklı" in o.analiz(G, kaydet(X, tmp_path / "x.npz"))["ornekleme"]["neden"]
    assert "ham saatli küp değil" in o.analiz(G, O / "gunluk35/ham/2026-12-27_1240Z.npz")["ornekleme"]["neden"]


def test_girdi_degismez_ve_agsiz(monkeypatch):
    def yok(*_, **__):
        raise AssertionError("ağ kullanıldı")
    monkeypatch.setattr(socket, "socket", yok)
    monkeypatch.setattr(socket, "create_connection", yok)
    G = oku("aksam")
    E = copy.deepcopy(G)
    t = o.metin(o.analiz(G))
    assert G == E and "Ölçülemedi" in t and "EC46 okunmadı" in t
    G["ec46"] = None
    assert o.metin(o.analiz(G)) == t


def test_kimse_cagirmaz():
    for f in [*Path("havadrm").rglob("*.py"), *Path("araclar").glob("*.py")]:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                assert not any("ornekleme35" in x for x in [*(q.name for q in n.names), getattr(n, "module", "") or ""]), f


@pytest.mark.parametrize("ad,k", [("aralik_2026-12-27_sabah", "a27"), ("aralik_2026-12-27_aksam", "aksam")])
def test_arac_ve_ornek_metin(ad, k):
    x = subprocess.run([sys.executable, "-m", "araclar.ornekleme35", str(YOL[k])], capture_output=True, text=True, check=True)
    assert x.stdout == (O / "ornekleme35" / f"{ad}.txt").read_text(encoding="utf-8")
