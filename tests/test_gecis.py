"""Soğuk hava geçişi ve blokaj: aynı üye, aynı yer, aynı saat; eksik veri oy değildir."""
import warnings
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from havadrm.analysis import blocking, candidate, commentary, erken, explain, outbreak, tasinim, uzman, watch

D = date(2026, 12, 27)
T, YON, HIZ, MSL = tasinim.T, tasinim.YON, tasinim.HIZ, tasinim.MSL


def _pts(gun=3, uye=10):
    """Ilık, güneyli, 8 m/s. Anlar 03, 09, 15, 21 yerel."""
    ts = [datetime(2026, 12, 27, 3) + timedelta(hours=6 * i) for i in range(4 * gun)]
    f = lambda v: np.full((uye, len(ts)), float(v))
    return {p.key: {"times": ts, "data": {T: f(1), YON: f(180), HIZ: f(8), MSL: f(1005)}} for p in outbreak.PTS}


def _ac(p, nokta, i, uye=slice(None), t=-12.0, yon=0.0, hiz=8.0):
    for k, v in ((T, t), (YON, yon), (HIZ, hiz)):
        p[nokta]["data"][k][uye, i] = v


# --- aynı üye, aynı yer, aynı saat --------------------------------------------------------

def test_soguk_ve_ruzgar_ayri_saatlerdeyse_gecis_yok():
    p = _pts()
    p["balkan"]["data"][T][:, 0] = -12                   # denetimdeki örnek: 03'te soğuk ve güneyli, sonra ılık ve kuzeyli
    p["balkan"]["data"][YON][:, 1:4] = 0
    p["istanbul"]["data"][T][:] = -9
    assert outbreak.analyse(p)[D]["p_gate"] == 0 == tasinim.scan(p)[D]["gate"]
    p["balkan"]["data"][YON][:, 0] = 0                   # olumlu denetim: aynı saatte
    r = outbreak.analyse(p)[D]
    assert r["p_gate"] == r["p_nw"] == r["p_reach_ist"] == r["p_reach_ist_nw"] == 1 and r["p_ne"] == r["p_reach_ist_ne"] == 0


def test_soguk_bir_uyede_ruzgar_otekinde_ise_gecis_yok():
    p = _pts()
    _ac(p, "kirim", 1, slice(0, 5), yon=180)
    _ac(p, "kirim", 1, slice(5, 10), t=1)
    assert tasinim.scan(p)[D]["gate"] == 0


def test_soguk_balkanda_ruzgar_kirimda_ise_gecis_yok():
    p = _pts()
    _ac(p, "balkan", 1, yon=180)
    _ac(p, "kirim", 1, t=1)
    assert tasinim.scan(p)[D]["gate"] == 0


@pytest.mark.parametrize("nokta,t,yon,hiz,acik", [
    ("balkan", -8, 290, 5, True), ("balkan", -7.9, 290, 5, False), ("balkan", -8, 41, 5, False), ("balkan", -8, 0, 4.9, False),
    ("kirim", -10, 100, 5, True), ("kirim", -9.9, 100, 5, False), ("kirim", -10, 329, 5, False), ("kirim", -10, 45, 4.9, False)])
def test_esikler_degismedi(nokta, t, yon, hiz, acik):
    p = _pts()
    _ac(p, nokta, 2, t=t, yon=yon, hiz=hiz)
    r = tasinim.scan(p)[D]
    assert r["gate"] == float(acik) and r["ne" if nokta == "kirim" else "nw"] == float(acik)


def test_iki_kapi_ayri_sayilir():
    p = _pts()
    _ac(p, "balkan", 0, slice(0, 4))
    _ac(p, "kirim", 3, slice(3, 5))
    r = tasinim.scan(p)[D]
    assert (r["nw"], r["ne"], r["gate"]) == (.4, .2, .5)


# --- 6–48 saat ----------------------------------------------------------------------------

@pytest.mark.parametrize("adim,ulasti", [(0, 0), (1, 1), (8, 1), (9, 0)])
def test_ulasma_yalniz_6_48_saat_sonra(adim, ulasti):
    p = _pts(4)
    _ac(p, "kirim", 1)
    p["istanbul"]["data"][T][:, 1 + adim] = -8
    r = tasinim.scan(p)[D]
    assert r["gate"] == 1 and r["both"] == r["ne_ist"] == ulasti and r["nw_ist"] == 0


def test_soguk_baska_uyede_ulastiysa_sayilmaz():
    p = _pts()
    _ac(p, "kirim", 1, slice(0, 5))
    p["istanbul"]["data"][T][5:, 4] = -12
    assert tasinim.scan(p)[D]["both"] == 0


def test_eksik_pencere_ne_basari_ne_basarisizlik():
    p = _pts(3)
    _ac(p, "kirim", 5)                                    # ikinci gün: 48 saati tahminin sonunu aşıyor
    p["istanbul"]["data"][T][:, 6] = -12
    r = outbreak.analyse(p)[D + timedelta(1)]
    assert r["p_gate"] == 1 and r["p_reach_ist"] is None and r["p_reach"] is None
    assert "ölçülemiyor" in explain.outbreak_reasons(r)[0]["t"]


def test_ankaranin_sogugu_istanbula_ulasma_degil():
    p = _pts()
    _ac(p, "kirim", 0)
    p["ankara"]["data"][T][:, 3] = -13
    r = outbreak.analyse(p)[D]
    assert r["p_reach"] == 1 and r["p_reach_ist"] == 0


# --- eksik veri ---------------------------------------------------------------------------

@pytest.mark.parametrize("nokta,alan", [("balkan", T), ("balkan", YON), ("kirim", HIZ)])
def test_eksik_uye_gecise_karsi_oy_degil(nokta, alan):
    p = _pts()
    _ac(p, "kirim", 1)
    p[nokta]["data"][alan][-1, 2] = np.nan
    r = tasinim.scan(p)[D]
    assert (r["gate"], r["n"], r["uye"]) == (1, 9, 10)
    p[nokta]["data"][alan][-3:, 2] = np.nan               # 10 üyeden 7'si: yetersiz kapsam, "%0" değil
    assert D not in tasinim.scan(p) and D not in outbreak.analyse(p)


def test_modellerden_biri_ulasmayi_olcemediyse_ortalama_verilmez():
    uzun, kisa = _pts(4), _pts(2)
    for p in (uzun, kisa):
        _ac(p, "kirim", 0)
        p["istanbul"]["data"][T][:, 2] = -9
    r = outbreak.combine({"A": outbreak.analyse(uzun), "B": outbreak.analyse(kisa)})[D]
    assert r["p_gate"] == 1 and r["p_reach_ist"] is None and r["kapsam"] == {"A": [10, 10, 10], "B": [10, 0, 10]}


def _blok(uye=10, z=(5400.0, 5500.0, 5100.0)):
    ts = [datetime(2026, 12, 27) + timedelta(hours=i) for i in range(24)]
    return {p.key: {"times": ts, "data": {blocking.VAR: np.full((uye, 24), dict(zip(blocking.LATS, z))[p.lat])}} for p in blocking.GRID}


def _gun(b):
    with warnings.catch_warnings():
        warnings.simplefilter("error")                    # boş dilim ortalaması uyarısı da hata sayılır
        return blocking.daily_blocking(b).get(D)


def test_blokajda_eksik_uye_karsi_oy_degil():
    b = _blok()
    assert (_gun(b)["p_block"], _gun(b)["members"]) == (1, 10)
    for r in b.values():
        r["data"][blocking.VAR][-1] = np.nan
    r = _gun(b)
    assert (r["p_block"], r["members"], r["uye"], set(r["p_lon"].values())) == (1, 9, 10, {1.0})
    for r in b.values():
        r["data"][blocking.VAR][-3:] = np.nan
    assert _gun(b) is None


def test_blokajda_enlem_boylam_ve_saat_ayri_degerlendirilir():
    b = _blok()
    b["60_30"]["data"][blocking.VAR][0] = np.nan          # tek üye, tek enlem, tek boylam
    r = _gun(b)
    assert r["members"] == 9 and r["p_block"] == 1 and r["p_lon"][30] == 1
    b = _blok()
    b["80_50"]["data"][blocking.VAR][0, :4] = np.nan      # 24 saatin 20'si var: geçerli
    assert _gun(b)["members"] == 10
    b["80_50"]["data"][blocking.VAR][0, :5] = np.nan      # 19'u var: geçersiz
    assert _gun(b)["members"] == 9
    b = _blok(z=(5600.0, 5400.0, 5200.0))                 # olumsuz denetim: blok yok, bir üye eksik
    b["40_10"]["data"][blocking.VAR][0] = np.nan
    assert _gun(b)["p_block"] == 0


def test_blokaj_karti_eksik_uyeyi_yazar():
    b = _blok()
    b["60_30"]["data"][blocking.VAR][0] = np.nan
    t = explain.blocking_card(blocking.combine({"ECMWF": blocking.daily_blocking(b)}), D)["text"]
    assert "10 üyeden verisi tam 9 üyede" in t


# --- ekranlar aynı sayıyı söyler ----------------------------------------------------------

def _rapor():
    """7 gün; 3. gün kapı %40 (Kırım %30, Balkan %10), İstanbul'a ulaşma %20."""
    p = _pts(9)
    _ac(p, "kirim", 13, slice(0, 3))
    _ac(p, "balkan", 14, slice(3, 4))
    p["istanbul"]["data"][T][0:2, 17] = -9
    ob = outbreak.combine({"A": outbreak.analyse(p)})
    days = [{"date": str(D + timedelta(i)), "lead": i, "p": .1, "base": .1, "ens": {"t850_min_mean": -4.0, "p_cold": .2}, "block": None,
             "outbreak": ob[D + timedelta(i)]} for i in range(7)]
    return {"days": days, "signals": []}, ob


def test_gunluk_haftalik_ve_erken_takip_ayni_sayi():
    rep, ob = _rapor()
    d, g = rep["days"], D + timedelta(3)
    assert (ob[g]["p_gate"], ob[g]["p_ne"], ob[g]["p_nw"], ob[g]["p_reach_ist"]) == (.4, .3, .1, .2)
    metin = {
        "gün": explain.outbreak_reasons(ob[g])[0]["t"],
        "kart": explain.outbreak_card(ob, outbreak.events(ob), D)["text"],
        "dönem": commentary._period_text("x", d),
        "hafta": candidate._pattern(list(range(7)), d)[0]["t"] + commentary.pct(candidate._pattern(list(range(7)), d)[0]["p"]),
        "erken": " ".join(erken.regional(rep, D, ob)),
        "uzman": next(m["simdi"] for m in uzman.malzeme(d, 0, 6, None) if "kapısından" in m["ad"]),
    }
    for ad, t in metin.items():
        assert "%40" in t and "%20" in t, (ad, t)
    A = {s["key"]: s["now"] for s in watch.build(rep)["steps"]}
    assert "%30" in A["kirim"] and "%10" in A["balkan"]


def test_veri_yoksa_blok_ya_da_gecis_yok_denmez():
    rep, _ = _rapor()
    for d in rep["days"]:
        d["outbreak"] = None
    t = " ".join([*commentary._watch(rep["days"], [], []), *(x["t"] for x in uzman._kisa(rep, 6)), *uzman._neden(rep, None, 6)])
    assert "blok yok" not in t and "kapalı" not in t and "alınamadı" in t
