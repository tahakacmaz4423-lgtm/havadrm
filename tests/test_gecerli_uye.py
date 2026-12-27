"""Geçerli üye kuralı (7A.2): günlük hesap, dönem payı, pencere seçimi, senaryo metni ve özet aynı üç sonucu kullanır (1 kar var, 0 yok, −1 bilinmiyor). Değerler YAPAYDIR."""
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from havadrm import config, gunluk35
from havadrm.analysis import analiz35, senaryo, snow

G0 = date(2027, 1, 9)
GUN = [G0 + timedelta(i) for i in range(3)]
SAAT = 73


def nokta(kar=(), eksik=(), uye=10, saat=SAAT, kosu=None):
    """kar, eksik: (gün, üye). Kar o günün 12.00 saatinde; eksik üyede o günün 05.00 yağışı yoktur. Dört nokta aynıdır."""
    d = {k: np.full((uye, SAAT), float(v)) for k, v in dict(temperature_2m=-2, dew_point_2m=-3, temperature_850hPa=-9, precipitation=0, snowfall=0).items()}
    for g, u in kar:
        d["precipitation"][u, 24 * g + 12], d["snowfall"][u, 24 * g + 12] = 2, 1.4
    for g, u in eksik:
        d["precipitation"][u, 24 * g + 5] = np.nan
    T = [datetime(2027, 1, 9) + timedelta(hours=i) for i in range(saat)]
    ek = {} if kosu is None else {"kosu": [kosu(t) for t in T], "kosu_b": [kosu(t - timedelta(hours=1)) for t in T]}
    return {p.key: {"times": T, "data": {k: v[:, :saat].copy() for k, v in d.items()}, "member_ids": list(range(uye)), **ek} for p in config.POINTS}


def uc_yol(P, gunler=GUN):
    """Aynı veriden: senaryonun sonucu ve payı, 35 günlük raporun dönem sayımı."""
    m = senaryo.uyeler(P, 10)
    s = senaryo.sonuc([m[d] for d in gunler]).tolist() if all(d in m for d in gunler) else None
    R = snow.model_daily(P, 10, True)
    d = analiz35.donem({"uyeler": gunluk35.uyeler({"kar": {"NCEP GEFS": R}}, G0), "kaynaklar": [], "koken": {"gefs16": {"gun": {str(g): ["A"] for g in GUN}}}}, "gefs16", "kar", str(gunler[0]), str(gunler[-1]))
    return s, senaryo.pay({"gfs": m}, gunler).get("gfs"), d


@pytest.mark.parametrize("eksik,pay", [((), .1), ((9,), 1 / 9), ((8, 9), 1 / 8), ((7, 8, 9), None), (tuple(range(10)), None)])
def test_tek_gun_iki_hesap_ayni(eksik, pay):
    """10/10, 9/10, 8/10 kapsamda pay geçerli üyelerdendir; 7/10'da ve bütün üyeler eksikken pay yoktur."""
    P = nokta(kar=[(0, 0)], eksik=[(0, u) for u in eksik])
    r = snow.model_daily(P, 10).get(G0, {})
    s = senaryo.pay({"gfs": senaryo.uyeler(P, 10)}, [G0]).get("gfs")
    assert r.get("p_snow") == s == (pay and pytest.approx(pay))


def test_gecersiz_uyenin_kari_oy_degildir():
    P = nokta(kar=[(0, 0), (0, 1)], eksik=[(0, 0)])
    s, p, _ = uc_yol(P, GUN[:1])
    assert s == [-1, 1] + [0] * 8 and p == pytest.approx(1 / 9) == snow.model_daily(P, 10)[G0]["p_snow"]


def test_tek_noktasi_eksik_uye_gecersizdir():
    P = nokta(kar=[(0, 0)])
    P["sile"]["data"]["dew_point_2m"][0, 7] = np.nan
    assert uc_yol(P, GUN[:1])[0] == [-1] + [0] * 9


def test_donemde_gecerli_satirlar_degisse_de_uye_kimligi_kaymaz():
    """1. gün 2 numara, 2. gün 1 numara eksik. Eksik satırlar silinip yeniden numaralansaydı 3 numaranın iki günlük karı iki ayrı üye sayılırdı."""
    P = nokta(kar=[(0, 3), (1, 3), (1, 5), (2, 5), (0, 1)], eksik=[(0, 2), (1, 1)])
    s, p, d = uc_yol(P)
    assert s == [0, 1, -1, 1, 0, 1, 0, 0, 0, 0]          # 1: geçerli günde kar var, öteki günü eksik; 2: hiçbir geçerli günde yok, bir günü eksik
    assert p == pytest.approx(3 / 9) and (d["gosteren"], d["gostermeyen"], d["bilinmiyor"]) == (3, 6, 1)


def test_eksik_gundeki_kar_donemi_gostermez():
    s, _, d = uc_yol(nokta(kar=[(1, 4)], eksik=[(1, 4)]))
    assert s[4] == -1 and (d["gosteren"], d["bilinmiyor"]) == (0, 1)


def test_donemde_bilinenler_asgari_kapsamin_altindaysa_pay_yok():
    P = nokta(kar=[(0, 0)], eksik=[(0, 9), (1, 8), (2, 7)])       # her gün 9/10 geçerli, dönemde yalnız 7 üye biliniyor
    s, p, d = uc_yol(P)
    assert s.count(-1) == 3 and p is None and (d["gosteren"], d["gostermeyen"], d["bilinmiyor"]) == (1, 6, 3)


def test_saati_eksik_gunde_pay_yok_gosteren_sayilir():
    s, p, d = uc_yol(nokta(kar=[(2, 0), (0, 1)], saat=72))
    assert s == [1, 1] + [-1] * 8 and p is None and (d["gosteren"], d["gostermeyen"], d["bilinmiyor"]) == (2, 0, 8)


def test_kimlik_bagi_yoksa_donem_toplami_yok():
    A, B = "2026-12-27T00:00+00:00", "2026-12-26T00:00+00:00"
    m = senaryo.uyeler(nokta(kar=[(0, 0)], kosu=lambda t: A if t.date() < GUN[2] else B), 10)
    assert senaryo.pay({"gfs": m}, GUN) == {} and senaryo.pay({"gfs": m}, GUN[:2]) == {"gfs": .1}


def _M(kesik=False):
    """Bütün modellerde yarın–öbür gün kar; AIFS'in son günü 23 saat olabilir."""
    bugun = GUN[0] - timedelta(9)
    kar = [(1, u) for u in range(5)]
    g = lambda **k: senaryo.uyeler(nokta(kar=kar, **k), 10)
    return bugun, {"gfs": g(eksik=[(0, 9)]), "ecmwf": g(), "aifs": g(saat=72 if kesik else SAAT)}


@pytest.mark.parametrize("kesik", [False, True])
def test_pencere_tarif_ve_metin_ayni_siniflandirma(kesik):
    bugun, M = _M(kesik)
    w = senaryo.sec(M, bugun, lambda d: .1, 9, 11, 3, 1.0)
    assert w["g"] == GUN and w["p"] == senaryo.pay(M, GUN) and ("aifs" in w["p"]) is not kesik and w["p"]["gfs"] == pytest.approx(5 / 9)
    r = senaryo.tarif(M, {}, w, bugun)
    bil = 1 + 5 * kesik
    assert r["uye"] == [15, 30] and r["sayim"] == [15, 15 - bil, bil] and r["bilinmiyor"] == {"gfs": 1} | ({"aifs": 5} if kesik else {})
    t = senaryo.metin(r, False)
    assert f"30 üyenin 15 tanesi bu 3 günde kar yağdırıyor" in t[0]["t"] and f"{15 - bil} tanesi yağdırmıyor, verisi eksik {bil} üye için sonuç bilinmiyor" in t[0]["t"]
    assert any(f"Öteki {15 - bil} üyede" in x["t"] for x in t)
    assert senaryo.eksik_uye({"sayim": [3, 7, 0]}) == ""


def test_bilinmeyen_uye_oncu_gruplarina_girmez():
    bugun = GUN[0] - timedelta(9)
    k = np.array([1] * 5 + [0] * 5 + [-1] * 5)
    v = np.concatenate([np.linspace(90, 110, 5), np.linspace(-110, -90, 5), np.full(5, 5000.0)])
    A = {"gfs": {r: {bugun + timedelta(i): v for i in range(1, 9)} for r in senaryo.BOLGE}}
    o = senaryo.oncu(A, {"gfs": k}, GUN[0], bugun)
    assert o and o[0]["kar"] == 1 and o[0]["diger"] == 0 and abs(o[0]["esik"]) <= 10
    h = senaryo.harita(A, {"gfs": k}, [bugun + timedelta(3)])
    assert h and h[0]["m"] == 100
