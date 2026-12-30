"""7K denetimi: bağımlı koşuların etkin üye sayısı, payın sınaması, o sabah bilinen günler, kayıtlı denetim sonuçları. Arşiv isteyen sınamalar arşiv yoksa atlanır."""
import json
import re

import numpy as np
import pytest

from araclar import denetim7k as d, sinama7j as s
from havadrm.analysis import ufuk7i as u, ufuk7j as y

J = json.loads(d.CIKTI.read_text(encoding="utf-8"))


# --- etkin üye ------------------------------------------------------------------------------------------

def test_tek_kosu():
    e = d.etkin_uye("s17", (0,), 31)
    assert e["sayi"] == 31 and np.isclose(e["esit"], 31) and np.isclose(e["hata"], 31) and np.isclose(e["katsayi"], 31) and 1 < e["pay"] < 31      # aynı koşunun üyeleri de sıradan oynaklığı paylaşır


@pytest.mark.parametrize("alan,tur", d.ANAHTAR)
def test_bagimli_kosular_bagimsiz_uyeden_azdir(alan, tur):
    for p in ("h3", "s17", "s19", "h4", "s24", "h5"):
        e = d.etkin_uye(p, (0, 1, 2), 31, None, alan, tur)
        assert e["sayi"] == 93 and np.isclose(e["esit"], 93) and 31 < e["hata"] < 93 and e["pay"] < e["hata"]
        assert e["pay"] > d.etkin_uye(p, (0,), 31, None, alan, tur)["pay"]
        ro = np.array(e["ro"])
        assert np.allclose(ro, ro.T) and np.allclose(np.diag(ro), 1) and (np.linalg.eigvalsh(ro) > -1e-3).all() and ro[0, 1] >= ro[0, 2]


def test_uzak_vadede_uyeler_daha_bagimsizdir():
    N = [d.etkin_uye(p)["pay"] for p in ("s12", "s17", "h4", "s26")]
    assert N == sorted(N)


def test_agirlik_ve_eksik_kosu():
    a = d.etkin_uye("s17", (0, 1, 2), 31, (1, 1, 0))
    b = d.etkin_uye("s17", (0, 1), 31)
    assert {k: a[k] for k in ("sayi", "hata", "pay")} == {k: b[k] for k in ("sayi", "hata", "pay")}
    assert np.isclose(d.etkin_uye("s17", (1, 2), 31)["hata"], d.etkin_uye("s17", (0, 1), 31)["hata"])      # vade en yeni koşununkidir
    with pytest.raises(ValueError, match="üye yok"):
        d.etkin_uye("s17", (0, 1), 0)
    json.dumps(d.etkin_uye("h5"), allow_nan=False)


# --- payın sınaması ------------------------------------------------------------------------------------------

def test_pay_sinamasi_bagimliligi_sayar():
    a = d.pay_sinamasi([9, 8, 8], 31, (0, 1, 2), "s17", .1)
    assert np.isclose(a["pay"], 25 / 93) and a["p"] > a["p_bagimsiz"] and 0 < a["p_bagimsiz"] < .001 and a["alt"] <= .1 <= a["ust"]
    assert a == d.pay_sinamasi([9, 8, 8], 31, (0, 1, 2), "s17", .1)       # tohum sabit
    assert d.pay_sinamasi([31, 31, 31], 31, (0, 1, 2), "s17", .1)["p"] > 0 and d.pay_sinamasi([0, 0, 0], 31, (0, 1, 2), "s17", .1)["p"] == 1
    assert d.pay_sinamasi([3, 3, 3], 31, (0, 1, 2), "s17", .1)["p"] > .2  # olağan pay ayrılmaz


def test_pay_dagiliminin_ortasi_olagandir():
    A, B = d.olagan_dagilim(31, (0, 1, 2), "s19", .1)
    assert abs(A.mean() - .1) < .005 and abs(B.mean() - .1) < .005 and A.std() > 1.5 * B.std()
    assert np.isclose(d.ust_pay(A, A[-1]), 2 / (len(A) + 1), atol=5e-4)


def test_yanlis_bulgu_payi_kayitta():
    """Sıradan koşularda p < 0,05 payı beklenenin 0,02'sinden uzağa düşmez; bağımsız sayım 8–12. günde en az iki kat yanılır."""
    for q in J["bagimlilik"]["sinama"]:
        assert abs(q["p05"] - q["beklenen"]) < .02
        if q["ilk_gun"][0] == 8:
            assert q["bagimsiz_p05"] > 2 * q["p05"]


# --- o sabah bilinen günler -----------------------------------------------------------------------------------

def test_bilinen_gunler():
    n, k = 40, np.arange(40, dtype="f4")
    A = {x: k[:, None] * np.ones((1, 2), "f4") if x.startswith("n_") else k.copy() for x in (*d.BILINEN, "n_z50")}
    T = {"i": np.array([20, 30]), "S": {x: np.zeros(2) for x in A}}
    S = d.bilinen(A, T)
    assert np.allclose(S["nao"], [15.5, 25.5]) and np.allclose(S["n_sst"], [[13, 13], [23, 23]])      # D−7..D−2; yalnız D−7
    assert S["n_z50"] is T["S"]["n_z50"] and n == 40
    i = 20
    assert all(b <= -1 for _, b in d.BILINEN.values()) and A["nao"][i - 1] not in A["nao"][i + np.arange(*d.BILINEN["nao"])]


def test_nao_denetimi_kayitta():
    N = J["nao"]
    assert N["yeniden_uretim"] and N["secilen"]["once"] == N["secilen"]["sonra"] and N["endeks_rejim"]["yeniden_uretim"]
    assert len(N["tablo"]) == sum(q["satir"] for q in N["ozet"].values()) and {q["durum"] for q in N["onceki"]} <= {"temiz", "tahmin değil"}
    if (d.OZ / "yedii_eski.json").exists():
        P = json.loads(u.PUAN.read_text(encoding="utf-8"))
        q = next(q for q in N["tablo"] if (q["sonuc"], q["kaynak"], q["pencere"], q["alan"]) == ("7I ekleme, GEFS yeniden tahmini", "nao", "uzun", "t850"))
        assert np.allclose(q["once"], 100 * np.array(P["ekleme"]["gefsr"]["nao"]["uzun"]["t850"]), atol=.006)


@pytest.mark.skipif(not (d.DURUM / "durum/2010.pkl").exists(), reason="arşiv yok")
def test_yeni_durum_yalniz_bilinen_gunu_degistirir():
    import pickle
    a, b = (pickle.loads((k / "durum/2010.pkl").read_bytes()) for k in (s.s7.OZ, d.DURUM))
    for k in ("yalniz_nao", "yalniz_ao", "yalniz_mjo", "yalniz_sst", "yalniz_kar"):
        assert not np.allclose(a["dog"][k], b["dog"][k])
    for k in ("dolasim", "yalniz_vorteks", "yalniz_jet", "yalniz_qbo"):
        assert np.allclose(a["dog"][k], b["dog"][k], atol=1e-4)
    assert np.allclose(a["B"]["yalniz_nao"], b["B"]["yalniz_nao"]) and np.allclose(b["dog"]["yalniz_nao"], d.dj.nao_kaynagi(a), atol=1e-3)      # katsayılar aynı, girdi 7J düzeltmesindekiyle aynı


# --- kayıt ------------------------------------------------------------------------------------------------------

def test_kayit_dili_ve_canli_uye():
    m = d.CIKTI.read_text(encoding="utf-8")
    assert "—" not in m and not re.search(r"NaN|Infinity", m) and len(m) < 600_000
    G = J["canli_uye"]["2026-12-29"]
    assert [q["son_gun"] for q in G["kosu"][:4]] == [16, 34, 33, 32]
    for p in ("s17", "h4", "s24"):
        q = G["pencere"][p]
        assert q["gecikme"] == [1, 2, 3] and q["uye"] == 93 and 85 < q["alan"]["z500/alan"]["N_gefs_esit"] <= 93 and q["alan"]["z500/alan"]["N_hata"] < 70 and q["agirlik"][0] == 1 >= q["agirlik"][1] >= q["agirlik"][2]
    assert set(J["ozet"]) == {"uye", "etkin", "nao", "deniz"} and all(isinstance(t, str) and t for k in ("uye", "nao", "deniz") for t in J["ozet"][k])
    assert y.DENETIM == d.CIKTI
