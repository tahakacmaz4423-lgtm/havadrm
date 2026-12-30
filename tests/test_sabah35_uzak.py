"""16–35. gün zinciri: günün kaydından gelen ayarlar, yarına taşınan durum, adım sırası, dönem özeti. Ağ ve `.cache` gerekmez."""
import json
import sys
import types

import numpy as np
import pytest

from araclar import denetim7j as dj, rejim7j as rj, ufuk7j as a
from havadrm.sabah35 import gun as gn, uzak


# --- günün ayarları ---------------------------------------------------------------------------------------

def test_her_gunun_takvimi_kayittan(tmp_path, monkeypatch):
    monkeypatch.setattr(gn, "YER", tmp_path)
    assert dj.gun_ayari("2026-11-26") == (dj.GUN["2026-11-26"], dj.TAKVIM["2026-11-26"])
    for g, beklenen in (("2026-12-30", ("s16", "s23")), ("2027-02-09", ("s13", "s20", "s27"))):
        gn.Gun(g, f"{g}T05:41Z").kaydet()
        assert dj.gun_ayari(g) == (f"{g}T05:41Z", beklenen)
    for g in dj.GUN:                                                      # genel kural, araştırma günlerinin elle yazılmış takvimini içerir (oraya 12. gün yazılmamıştı)
        eski = dj.TAKVIM[g]
        gn.Gun(g, f"{g}T05:41Z").kaydet()
        assert dj.gun_ayari(g)[1] == (eski if eski[0] in ("s12", "s17") else ("s12", *eski))


# --- rejim serisi -----------------------------------------------------------------------------------------

def _seri(ilk: str, n: int, tohum: int = 0):
    r, T = np.random.default_rng(tohum), len(rj.TT)
    g = np.datetime64(ilk) + np.arange(n)
    return g, {"var": r.random((n, T)) < .3} | {k: r.normal(size=(n, T)).astype("f4") for k in ("s", "z", "la", "lo")}


def test_rejim_serisi_gidis_donus_ve_baglanma():
    g, D = _seri("2026-11-01", 60)
    x = json.loads(json.dumps(rj.seri_yaz(g, D)))
    y = rj.seri_oku(x)
    assert len(y["gun"]) == rj.SERI_GUN and y["gun"][-1] == g[-1] and all(np.array_equal(y[k], D[k][-rj.SERI_GUN:]) for k in D)
    g2, D2 = _seri("2026-12-25", 7, 1)
    R = {t: {k: D2[k][:, i] for k in D2} for i, t in enumerate(rj.TT)}
    gb, B = rj.seri_ekle(g2, R, x)
    assert (np.diff(gb).astype(int) == 1).all() and gb[-1] == g2[-1] and np.array_equal(B[rj.TT[0]]["var"][-7:], D2["var"][:, 0])      # ortak günlerde bugünün hesabı
    g3 = g2 + np.timedelta64(20, "D")                                                          # arada gün eksik: seri bugünden başlar
    assert len(rj.seri_ekle(g3, R, x)[0]) == 7 and len(rj.seri_ekle(g2, R, None)[0]) == 7


# --- önceki analizin küçük durumu -------------------------------------------------------------------------

def test_yuvarlama_soguk_esigini_asirmaz():
    x = np.array([-4.3, -4.3001, -4.2999, -4.29951, np.nan, 7.0])
    y = a._deger(a._tam(x, .002, -4.3), .002)
    assert np.array_equal(y <= -4.3, x <= -4.3) and np.nanmax(np.abs(y - x)) < .003 and np.isnan(y[4])
    q = np.random.default_rng(0).integers(-32768, 32768, (6, 40)).astype("i2")
    assert np.array_equal(a._ac(a._sik(q), q.shape), q)


def _rapor(gun="2026-12-29"):
    r, n = np.random.default_rng(3), 124
    kosu = np.repeat(np.array([f"2026-12-{29 - k}T00:00Z" for k in range(4)]), 31)
    C = (np.cumsum(r.normal(0, 2, (n, 35, 4)), 1) * .5).astype("f4")
    C[:31, 16:] = np.nan
    H = types.SimpleNamespace(C=np.concatenate([C, C[:5]]), kaynak=np.array(["gefs"] * n + ["ifs"] * 5), kosu=np.r_[kosu, kosu[:5]], tur=["atl_sirt", "gron_blok"], var=r.random((n + 5, 35, 2)) < .3, alan=np.ones((n + 5, 35), bool),
                              J={"simdi": [{"tur": "atl_sirt", "var": True}, {"tur": "gron_blok", "var": False}]})
    M = {al: np.cumsum(r.normal(0, .1, (25, 89)), 1).astype("f4") for al in a.ALAN}
    C_ = types.SimpleNamespace(tahmin=lambda ad, al: {"eski": M[al], "yeni": M[al] + 1, "aday": None, "acik": al == "z500"})
    return types.SimpleNamespace(gun=gun, H=H, C=C_, bant={"g2": 0, "h3": 0, "s17": 0, "s24": 0}), M


def test_onceki_analiz_kucuk_durumdan(tmp_path, monkeypatch):
    R, M = _rapor()
    x = json.loads(json.dumps(a.y7j_yaz(R)))
    assert len(json.dumps(x)) < 200_000
    E = a.Onceki(x)
    m = R.H.kaynak == "gefs"
    assert np.array_equal(np.isnan(E.C), np.isnan(R.H.C[m])) and np.nanmax(np.abs(E.C - R.H.C[m])) <= .003 and np.array_equal(E.C <= a.sj.SOGUK, R.H.C[m] <= a.sj.SOGUK)
    assert np.array_equal(E.var, R.H.var[m]) and list(E.kosu) == list(R.H.kosu[m]) and E.kosular(20, 30) == ["2026-12-28T00:00Z", "2026-12-27T00:00Z", "2026-12-26T00:00Z"]
    for al in a.ALAN:
        t = E.tahmin("s17", al)
        assert t["acik"] == (al == "z500") and np.abs(t["eski"] - M[al]).max() < .02 and np.abs(t["yeni"] - M[al] - t["acik"]).max() < .02
    monkeypatch.setattr(rj, "KOK", tmp_path)
    rj.onceki_yolu("2026-12-30").write_text(json.dumps({"y7j": x}))
    rj.onceki_yolu("2026-12-29").write_text(json.dumps({"y7j": x}))
    assert a.onceki_oku("2026-12-30").gun == "2026-12-29" and a.onceki_oku("2026-12-29") is None and a.onceki_oku("2026-12-31") is None


def test_onceki_kaydi_yerine_konur(tmp_path, monkeypatch):
    monkeypatch.setattr(uzak, "ONB", tmp_path)
    p = tmp_path / "o.json"
    R, _ = _rapor("2026-12-28")
    D = {"y7j": a.y7j_yaz(R), "rejim": rj.seri_yaz(*_seri("2026-12-20", 8)), "y7k": {"n": 1}}
    for y in (D, {"sema": 1, "durum": D}):
        p.write_text(json.dumps(y))
        assert set(uzak.onceki_koy("2026-12-30", p)) == {"y7j", "rejim"}
    assert set(uzak.onceki_koy("2026-12-28", p)) == {"rejim"}             # aynı günün kendi kaydı karşılaştırmaya girmez
    p.write_text(json.dumps({"y7j": D["y7j"] | {"kutu": "x"}, "rejim": D["rejim"]}))
    assert set(uzak.onceki_koy("2026-12-30", p)) == {"rejim"}             # yarım kayıt yalnız kendi bölümünü düşürür
    p.write_text("bozuk")
    assert uzak.onceki_koy("2026-12-30", p) == uzak.onceki_koy("2026-12-30", None) == {}
    assert json.loads((tmp_path / "7j/onceki_2026-12-30.json").read_text()) == {}


# --- adımlar ----------------------------------------------------------------------------------------------

def test_dusen_adim_yalniz_bagli_olanlari_dusurur(tmp_path, monkeypatch):
    (tmp_path / "adim_x.py").write_text("import sys, time\ntime.sleep(.2)\nprint('neden budur')\nsys.exit(int(sys.argv[1] == 'kotu'))\n")
    monkeypatch.setattr(uzak, "ONB", tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    A = {"a": (("adim_x", "iyi"), ()), "b": (("adim_x", "kotu"), ()), "c": (("adim_x", "iyi"), ("a",)), "d": (("adim_x", "iyi"), ("a", "b")), "e": (("adim_x", "iyi"), ("d",))}
    r = {x["ad"]: x for x in uzak.zincir("2026-12-30", tmp_path, 2, A)}
    assert [r[k]["durum"] for k in "abcde"] == ["tamam", "hata", "tamam", "yok", "yok"] and r["b"]["neden"] == "neden budur" and "b" in r["d"]["neden"] and r["a"]["bellek_mb"] > 0


def test_uzun_adim_kesilir(tmp_path, monkeypatch):
    (tmp_path / "adim_y.py").write_text("import time\ntime.sleep(30)\n")
    monkeypatch.setattr(uzak, "ONB", tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    x = uzak.zincir("2026-12-30", tmp_path, 1, {"a": (("adim_y",), ())}, 1)[0]
    assert x["durum"] == "hata" and "saniyede bitmedi" in x["neden"]


def test_girdisi_olmayan_gun(tmp_path, monkeypatch):
    monkeypatch.setattr(uzak, "ONB", tmp_path)
    monkeypatch.setattr(gn, "YER", tmp_path / "gun")
    J = uzak.sabah("2026-12-30", tmp_path / "h")
    assert J["adim"]["durum"] == "yok" and J["adim"]["neden"] == "Günün koşu kaydı yok." and J["durum"] is None and J["donem"] == []
    gn.Gun("2026-12-30", "2026-12-30T05:41Z").kaydet()
    assert "GEFS" in uzak.sabah("2026-12-30", tmp_path / "h")["adim"]["neden"]
    assert json.loads((tmp_path / "h/2026-12-30/y7j.json").read_text())["kesim"] == "2026-12-30T05:41Z"


def test_donem_ozeti():
    g = {"turkiye": {"pay": 23, "normal": 17}}
    d = {"vade": [16, 21], "ilk": "2027-01-15", "son": "2027-01-20", "ad": "15–20 Ocak", "saat": 384, "urun_yeni": "yj", "rapor": [{"cevap": "Gidiş."}, {"cevap": ""}, {"cevap": "Ana senaryo."}], "butun": {"guzergah": g}, "yeni": {"istanbul": {}},
         "senaryo": [{"ad": "Kuzeyde yüksek basınç", "pay": .5712, "ana": True, "urun": "yz-h3-1", "guzergah": g}, {"ad": "Öbür", "pay": .4288, "urun": "yz-h3-2", "guzergah": g, "ana": False}]}
    J = {"donem": {"h3": d, "s16": d | {"senaryo": []}}}
    x, = uzak.donemler(J)
    assert x["ad"] == "16–21" and x["ana"] == 0 and x["kume"][0]["metin"] == "Üyelerin %57'si. Bu üyelerde Türkiye'ye soğuk ulaşma payı %23, modelin olağanı %17." and x["harita"] == {"urun": "yj", "alan": "z500", "saat": 384} and x["kume"][1]["harita"]["urun"] == "yz-h3-2"
    h, = uzak.donemler(J, True)
    assert h["ana"] is None and h["kume"] == [] and "—" not in json.dumps([x, h], ensure_ascii=False)


def test_tek_kosunun_kapsadigi_donem():
    from havadrm.analysis import rapor7j as y
    G = {"ilk": "2027-01-28", "son": "2027-02-03", "duyarlilik": {"capraz": {"r": None, "p": .002, "r_ogrenme": None, "uye": 31}, "gecti": False}, "ayrisma": {}}
    s = y._s7(G)
    assert s["cevap"].startswith("İlk 72 saatin bu dönemin Türkiye sonucuna etkisi sınanamadı: dönemi yalnız 31 üye kapsıyor.") and s["kanit"] == []


def test_mevsim_disi_ve_eksik_kosu(tmp_path, monkeypatch):
    monkeypatch.setattr(uzak, "ONB", tmp_path)
    monkeypatch.setattr(gn, "YER", tmp_path / "gun")
    (tmp_path / "7j").mkdir()
    np.savez(tmp_path / "7j/senaryo_ref.npz", kosu=np.arange("2010-11-01", "2011-02-28", dtype="M8[D]").astype(str))
    for g, n in (("2026-12-30", 60), ("2027-04-20", 0)):
        gn.Gun(g, f"{g}T05:41Z").kaydet()
        c = tmp_path / "7i_ufuk/canli" / g
        c.mkdir(parents=True)
        (c / f"gefs_{g.replace('-', '')}.npz").touch(), (c / "durum.npz").touch()
        assert uzak.eksik_girdi(g) == "Bu sabah 35 güne uzanan GEFS koşusu inmedi."      # yalnız o sabahın yarım koşusu var
        (c / "gefs_20261229.npz").touch()
        x = uzak.eksik_girdi(g)
        assert (x is None) == (n > 0) and uzak.gecmis_kosu(g) >= n and (x is None or "ekim–mart" in x)
