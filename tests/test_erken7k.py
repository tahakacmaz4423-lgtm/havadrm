"""7K erken sistem takibi: işaret sayımı, şans, ilk kalıcı işaret, sıradan oynaklık, aday kimliği, yalnız eklenen defter, o gün bilinen, düzey, kilit, ürün tutarlılığı. Yapay veri; arşiv varsa canlı koşular."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import erken7k as e, olay7k as o

KOK = Path(__file__).parents[1]
A7 = KOK / ".cache/7k"
G = np.datetime64("2010-01-01")
arsivli = pytest.mark.skipif(not (A7 / "defter.jsonl").exists(), reason="7K arşivi yok")


@pytest.fixture
def s7(monkeypatch):
    from araclar import sinama7k
    monkeypatch.chdir(KOK)
    return sinama7k


def sistem(*L, kis=2010):
    g = np.array([G + a * e.G1 for a, _ in L])
    return {"ilk": g, "son": g + np.array([b - 1 for _, b in L]) * e.G1, "kis": np.full(len(L), kis), "ic": np.ones(len(L), bool)}


def test_tepe_ve_seyreltme():
    P = np.full((3, 36), np.nan)
    P[0, 11:18], P[1, 11:18] = 0, 0
    P[0, 13], P[1, 12], P[1, 17] = 2, 3, 1
    D = G + np.array([0, 1, 2]) * e.G1
    T = e.tepeler(P, D, (11, 17))
    assert T["kosu"].tolist() == [0, 1] and T["vade"].tolist() == [13, 12]   # görmeyen koşu işaret vermez
    assert e.seyrelt(T)["puan"].tolist() == [3]                          # aynı günü gösteren iki koşu tek işarettir
    assert e.tepeler(np.zeros((1, 36)), D[:1], (11, 17))["vade"][0] == 14


def test_sayim_yakalanan_bosa_ve_gec():
    S = sistem((10, 6), (40, 2))
    I = {"hedef": np.array([G + k * e.G1 for k in (8, 11, 15, 70)]), "puan": np.array([4., 3, 2, 1])}
    q = e.say(I, np.full(4, 2010), S, np.array([2010]), None, 0)
    assert (q["yakalanan"], q["sistem"], q["isabetli"], q["bosa"], q["gec"]) == (1, 2, 2, 1, 1)      # sistem bir kez; sürerken verilen işaret ne yakalama ne boşa
    q = e.say(I, np.full(4, 2010), S, np.array([2010]), {2010: {int((G + 10 * e.G1).astype(int))}}, 0)
    assert q["sistem"] == 1                                              # hiçbir koşunun görmediği sistem kaçmış sayılmaz


def test_sans_baska_kislarin_gercegidir():
    P = e.karistir(np.arange(7), 50)
    assert P.shape == (50, 7) and (P != np.arange(7)).all() and (np.sort(P) == np.arange(7)).all()
    g = e.kaydir(np.array([np.datetime64("2010-01-05")]), np.array([2010]), np.array([2012]))[0]
    assert abs(g - np.datetime64("2012-01-05").astype(int)) <= 1
    r = np.random.default_rng(1)
    K = np.repeat(np.arange(2001, 2008), 4)
    g = np.array([np.datetime64(f"{k}-01-01") + int(x) * e.G1 for k, x in zip(K, r.integers(0, 80, 28))])
    S = {"ilk": g, "son": g + e.G1, "kis": K, "ic": np.ones(28, bool)}
    q = e.say({"hedef": g, "puan": np.ones(28)}, K, S, np.arange(2001, 2008), None, 300)
    assert q["yakalanan"] == 28 and q["sans"]["yakalanan"][0] < 14 and q["sans"]["p"] < .01


def test_ilk_isaret_kalici_ve_donen():
    gun, P, I = np.array([0, 7, 14]), np.full((3, 36), -1.), np.zeros((3, 36), bool)
    for i, v in ((0, 25), (1, 18), (2, 11)):
        P[i, v] = 1
    I[0, 25] = I[2, 11] = True
    assert e.ilk_isaret(P, I, gun, 25) == (25, 25, 3)                    # aradaki koşu olağanın üstünde kaldı
    P[1, 18] = -1
    assert e.ilk_isaret(P, I, gun, 25) == (11, 25, 3)                    # kayboldu, geri geldi: kalıcı olan ikincisidir
    I[:] = False
    assert np.isnan(e.ilk_isaret(P, I, gun, 25)[:2]).all()


def test_lojistik_ve_alan():
    r = np.random.default_rng(0)
    x = r.standard_normal((4000, 1))
    y = r.random(4000) < 1 / (1 + np.exp(1 - 1.5 * x[:, 0]))
    b = e.lojistik(x, y)
    assert b[0] == pytest.approx(-1, abs=.15) and b[1] / b[2] == pytest.approx(1.5, abs=.2)
    assert e.alan(e.lojit(b, x), y) > .7 and e.alan(np.zeros(4), np.array([0, 1, 0, 1])) == .5


def test_siradan_oynaklik():
    S = e.siradan([31, 31, 31], [.1] * 3, [1, 2, 3], .16, .24, .7)
    assert S.mean() == pytest.approx(.1, abs=.005) and 12 < e.esdeger(S) < 22      # 93 üye bu vadede 93 bağımsız üye değildir
    B = e.siradan([93], [.1], [0], 1e-6, 1, 1)
    assert e.esdeger(B) == pytest.approx(93, rel=.1)
    assert e.ust_p(S, .28) > 5 * e.ust_p(B, .28) and 0 < e.ust_p(S, 1.1) < .001
    p = np.array([e.ust_p(S, x) for x in S[::50]])
    assert (p < .05).mean() < .055                                       # sıradan günlerde yanlış ayrılma en çok %5
    M = e.bagi(np.array([1, 2, 3]), .24, .7)
    assert M[0, 0] == 1 and M[0, 1] > M[0, 2] > .24


def test_oynaklik_olcumu_bilineni_bulur():
    from scipy.stats import norm
    r, ic, p = np.random.default_rng(3), .25, .1
    n, m = 1500, 11
    z = r.standard_normal((n, 1))
    K = (np.sqrt(ic) * z[..., None] + np.sqrt(1 - ic) * r.standard_normal((n, 1, m)) < norm.ppf(p)).sum(-1)[None]
    q = e.oynaklik_olc(np.tile(K, (1, 1, 1)), np.full((1, n, 1), m), np.full((1, n, 1), p), G + np.arange(n) * 30 * e.G1, (0, 0))
    assert q["ic"] == pytest.approx(ic, abs=.05) and q["r"] == {}


def test_uye_olaylari_yalniz_bilinenden():
    p, s = np.full((3, 36), 50.), np.zeros((3, 36))
    p[0, 10:13], s[0, 10:13] = [8, 4, 9], [-4, -7, -5]                   # kuvvetli, üç gün
    p[1, 10] = 8                                                         # bir günlük, zayıf: asıl olay değil
    p[2, 14:18] = 8
    O = e.uye_olaylari(p, s, 35)
    assert O["asil"].tolist() == [True, False, True] and O["kuvvetli"].tolist() == [True, False, False] and O["siddet"][0] == -7 and O["uzun"].tolist() == [3, 1, 4]
    assert e.hedefte_uye(O, "asil", 36)[[7, 8, 12, 13, 16, 17]].tolist() == [0, 1, 2, 1, 1, 0]
    O = e.uye_olaylari(p, s, 14)
    assert O["uzun"].tolist() == [3, 1, 1] and not O["asil"][2]          # sonraki günler bilinmiyor
    n = e.bakilan(p, 14)
    assert n[11] == 3 and n[12:].max() == 0
    p[1, 20] = np.nan
    assert e.bakilan(p, 35)[20] == 2 and e.bakilan(p, 35)[15] == 3       # eksik gün doldurulmaz, üye sayılmaz


def satir(gun, bilgi, pay=.1, p=.5, kuv=0):
    return {"gun": gun, "vade": gun - bilgi, "pay": pay, "olagan": .1, "p": p, "kuvvetli": kuv, "kuvvetli_pay": kuv / 31, "kuvvetli_olagan": .05}


def test_aday_kimligi_kosudan_kosuya():
    tar = lambda n: G + int(n) * e.G1
    gunluk = lambda b, t, **k: [satir(g, b, **(k if g == t else {})) for g in range(b + 3, b + 34)]
    ac = {}
    R = e.izle(ac, "turkiye", gunluk(0, 20, pay=.4, p=.01, kuv=9), 0, tar)
    assert len(R) == 1 and R[0]["yeni"] and R[0]["durum"] == "var" and R[0]["kimlik"] == "tr-2101a"
    R = e.izle(ac, "turkiye", gunluk(1, 22, pay=.2, p=.2, kuv=4), 1, tar)
    assert [r["kimlik"] for r in R] == ["tr-2101a"] and not R[0]["yeni"] and R[0]["durum"] == "zayıf" and ac["tr-2101a"]["gun"] == 22
    R = e.izle(ac, "turkiye", gunluk(2, 26, pay=.4, p=.01, kuv=9), 2, tar)      # dört gün kaydı: başka aday; eskisi kaybolmuş diye yazılır
    assert {r["kimlik"]: r["durum"] for r in R} == {"tr-2101a": "yok", "tr-2701a": "var"} and R[1]["ilk_gorulme"] == str(G)
    Z = [satir(g, 3) | ({"pay": None} if g > 15 else {}) for g in range(6, 37)]
    assert {r["durum"] for r in e.izle(ac, "turkiye", Z, 3, tar)} == {"yetişmiyor"}
    assert e.izle(ac, "italya", gunluk(3, 26, pay=.4, p=.01), 3, tar)[0]["kimlik"].startswith("it-")
    assert e.adaylar(gunluk(0, 20, pay=.13, p=.4, kuv=1)) == []          # tek kuvvetli üye zayıf aday bile değil
    assert e.adaylar(gunluk(0, 5, pay=.6, p=.001, kuv=9)) == []          # sekiz günden yakını erken aday değildir


def test_defter_yalniz_eklenir(tmp_path):
    y = tmp_path / "d.jsonl"
    r = lambda g, k: {"bilgi": g, "kimlik": k, "pay": .1}
    assert e.defter_ekle(y, [r("2026-12-24", "a"), r("2026-12-24", "b")]) == 2
    ilk = y.read_bytes()
    assert e.defter_ekle(y, [r("2026-12-25", "a")]) == 1 and y.read_bytes().startswith(ilk)
    for g in ("2026-12-25", "2026-12-24"):
        with pytest.raises(ValueError, match="kapanmış"):
            e.defter_ekle(y, [r(g, "c")])
    with pytest.raises(ValueError, match="tek gün"):
        e.defter_ekle(y, [r("2026-12-26", "c"), r("2026-12-27", "c")])
    assert len(e.defter_oku(y)) == 3 and e.defter_ekle(y, []) == 0
    y.write_text(y.read_text().replace('"pay": 0.1', '"pay": 0.9', 1))
    with pytest.raises(ValueError, match="bozulmuş"):
        e.defter_oku(y)


def test_duzey():
    assert e.duzey(False, ["gefs", "ifs"], 4, True, True) == "sessiz"    # geçmişte geçmeyen vade ne kadar destekli olursa olsun sessizdir
    assert e.duzey(True, ["ifs", "aifs"], 4, True) == "sessiz"           # IFS ve AIFS tek kurum
    assert e.duzey(True, ["gefs", "ifs"], 1, True) == "sessiz" and e.duzey(True, ["gefs", "ifs"], 2, False) == "sessiz"
    assert e.duzey(True, ["gefs", "ifs"], 2, True) == "ayrisan" and e.duzey(True, ["gefs", "ifs"], 2, True, True) == "guvenilir"


def test_kilit(s7, tmp_path, monkeypatch):
    monkeypatch.setattr(s7, "KILIT", tmp_path / "yok.json")
    s7.kilit_denetle(range(2001, 2014))
    with pytest.raises(s7.Kilitli):
        s7.Arsiv("gefsr", [2014])


def test_urun_kilitle_ayni_ve_sessiz(s7):
    q = json.loads((KOK / "havadrm/analysis/erken7k.json").read_text(encoding="utf-8"))
    assert q["kilit"]["kod"] == s7.kod_ozeti() and q["kilit"]["zaman"] < q["uretim"]      # sınama kodu kilitten sonra değişmedi
    assert not q["gecti"] and q["duzey"] == "sessiz" and all(a["duzey"] == "sessiz" for a in q["aralik_29"])
    for b in (q["sinama"], q["ikinci"]):
        for d in b["dilim"]:
            en = d["en_iyi_eski"]
            assert d["yeni"]["isaret"] == d[en]["isaret"] and d["yeni"]["yakalanan"] + d["yeni"]["kacan"] == d["sistem"] and d["fark"][0] == d["yeni"]["yakalanan"] - d[en]["yakalanan"]
            assert sum(k["dilim"][d["vade"]]["secilen"][2] for k in b["kis_kis"]) == d["yeni"]["yakalanan"]
        assert [k["kis"] for k in b["kis_kis"]] == list(range(b["kis"][0], b["kis"][1] + 1))      # bütün kışlar
    m = " ".join(q["sinama"]["metin"] + q["sinama"]["sinir"])
    assert not re.search(r"olasılık|uyarı|alarm|—|–\s", m, re.I)
    with np.load(KOK / "havadrm/data/erken7k.npz") as z:
        assert not z["gecti"].any() and not z["guvenilir"].any() and np.isfinite(z["ic"][0]).all()


@arsivli
def test_defter_o_gun_bilineni_icerir(s7):
    L = e.defter_oku(A7 / "defter.jsonl")
    ilk = {}
    for r in L:
        b = np.datetime64(r["bilgi"])
        assert r["duzey"] == "sessiz" and r["ilk_gorulme"] <= r["bilgi"] and ilk.setdefault(r["kimlik"], r["ilk_gorulme"]) == r["ilk_gorulme"]
        for k in r.get("kosular", []):
            g = np.datetime64(f"{k['kosu'][:4]}-{k['kosu'][4:6]}-{k['kosu'][6:8]}")
            assert g <= b and (b - g).astype(int) <= 3 and g + k["vade"] * e.G1 == np.datetime64(r.get("olculen", r["hedef"]["merkez"]))
            assert g < b or k["vade"] <= 13                              # o günün koşusu yalnız 16. güne kadar
    assert not any(r["yeni_kosu_goruyor"] for r in L if r["bilgi"] == "2026-12-29" and r["hedef"]["merkez"] >= "2027-01-15")


@arsivli
def test_defter_yeniden_uretilir(s7, tmp_path, capsys):
    s7.canli(str(tmp_path / "d.jsonl"))
    assert (tmp_path / "d.jsonl").read_bytes() == (A7 / "defter.jsonl").read_bytes()


@arsivli
def test_canli_sayim_arsivle_ayni(s7):
    q = s7.canli_kosu("gefs", "2026122800")
    with np.load(A7 / "olay_canli_gefs_2026122800.npz") as z:
        w = z["pencere"][0][:, :, :5, s7.J["asil"]]
    g = q["n"] > 0
    assert g.sum() == 150 and ((w == 1).sum(0)[g] == q["K"]["asil"][g]).all() and ((w >= 0).sum(0)[g] == q["n"][g]).all()
    assert o.BA[3] == "turkiye"
