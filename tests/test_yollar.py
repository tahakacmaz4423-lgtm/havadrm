"""Soğuğun yolu, AIFS'in payı, sessize alma, deniz hattı ve METAR yedeği."""
import json
from datetime import date, datetime, timedelta, timezone

import httpx
import numpy as np
import pytest

from havadrm.analysis import hareket, karne, outbreak, senaryo, snow, yollar
from havadrm.config import AVRUPA
from havadrm.sources import marine, metar

T = date(2027, 1, 5)


def _m(u=5, g=16):
    ilik = lambda: {"tmin": np.full((g, u), 2.0), "wdir": np.full((g, u), 220.0), "mslp": np.full((g, u), 1015.0)}
    return [T + timedelta(i) for i in range(g)], {p.key: ilik() for p in outbreak.PTS}


def test_her_uye_tek_yola_girer():
    days, m = _m()
    m["kirim"]["tmin"][4, [0, 3]], m["kirim"]["wdir"][4, [0, 3]] = -14, 30        # üye 0 ve 3: Kırım kapısı
    m["istanbul"]["tmin"][5, 0] = -10                                            # üye 0 ertesi gün İstanbul'da
    m["balkan"]["tmin"][7, 1], m["balkan"]["wdir"][7, 1], m["istanbul"]["tmin"][8, 1] = -10, 340, -9
    m["istanbul"]["tmin"][9, 2] = -9                                             # üye 2: kapı görünmeden
    m["ankara"]["tmin"][5, 3] = -15                                              # üye 3: doğuya kaçtı
    U = yollar.uyeler(days, m, T)
    assert [x[0] for x in U] == ["kirim", "balkan", "diger", "kacti", "yok"] and U[0][2] == T + timedelta(5) and U[3][1] == "doğu"
    o = yollar.ozet({"A": U, "B": [("yok", None, None)] * 50})
    assert abs(sum(g["pay"] for g in o["grup"]) - 1) < .03 and "55 üyeden 3" in o["b"]
    assert next(g for g in o["grup"] if g["k"] == "kirim")["pay"] == .1                 # modeller eşit ağırlıklı, üye sayısı değil


def test_kimsede_soguk_yoksa_acikca_soylenir():
    assert yollar.ozet({"A": yollar.uyeler(*_m(), T)})["b"] == "Hiçbir üyede İstanbul'a kar soğuğu inmiyor"


def test_kapi_inisten_cok_onceyse_yol_sayilmaz():
    days, m = _m(1)
    m["kirim"]["tmin"][1, 0], m["kirim"]["wdir"][1, 0], m["istanbul"]["tmin"][8, 0] = -14, 30, -10
    assert yollar.uyeler(days, m, T)[0][0] == "diger"


def test_aifs_avrupanin_payini_paylasir():
    E, A = AVRUPA
    assert snow.agirlik([E, A, "G", "K"], AVRUPA) == {E: .25, A: .25, "G": .25, "K": .25}
    assert snow.agirlik([E, A, "G"], AVRUPA) == {E: .25, A: .25, "G": .5}
    assert snow.agirlik([E, "G", "K"], AVRUPA) == {E: .5, "G": .25, "K": .25}            # AIFS alınamazsa eski düzen
    assert snow.agirlik([A], AVRUPA) == {A: 1.0} and snow.agirlik(["G", "K"]) == {"G": .5, "K": .5}
    assert abs(senaryo.ortak({"ecmwf": .4, "aifs": .0, "gfs": .1}) - .15) < 1e-9
    M = dict.fromkeys(("ecmwf", "aifs", "gfs", "gem"), {})
    f = lambda i: set(senaryo.modeller(M, T, [T + timedelta(i)]))
    assert "aifs" not in f(2) and "aifs" in f(3) and f(16) == {"gfs"}


def _hafta():
    w = {"start": "2027-01-18", "end": "2027-01-24", "ad": "18–24 Ocak", "duzey": "hareketli", "avrupa": "aynı", "kar": {"p": .4, "n": .25},
         "isaret": [{"ad": "Ural bloğu", "g": 3, "kar": 2.0}], "puan": 7}
    return {"kosu": "2027-01-05", "haftalar": [w]}, [{"date": "2027-01-04", "kosu": "2027-01-04", "hareket": {"2027-01-18": [6]}}]


@pytest.mark.parametrize("s,e,gelir", [(None, None, True), ("2027-01-19", "2027-01-25", False), ("2027-01-10", "2027-01-20", True)])
def test_sessize_alinan_donemin_haberi_gelmez(tmp_path, s, e, gelir):
    f = tmp_path / "h.txt"
    f.write_text("bozuk satır\n" + json.dumps({"id": "sessiz", "data": {"L": [{"s": s, "e": e}] if s else []}}) + "\n")
    y, g = _hafta()
    assert bool(hareket.haber(y, g, karne.read_sessiz(str(f)))) is gelir
    assert karne.read_history(str(f)) == []                                          # ayar belgesi rapor sanılmaz


def test_deniz_hatti_yalniz_bilgi(monkeypatch):
    k = lambda v: {"hourly": {"time": ["2020-01-01T00:00"], "sea_surface_temperature": [v]}}
    monkeypatch.setattr(marine, "fetch_json", lambda *a, **b: [k(9.4), k(10.0), k(None), k(10.4), k(10.2)])
    r = marine.load()
    assert r["sst"] == 9.4 and r["yol"] == 10.2
    monkeypatch.setattr(marine, "fetch_json", lambda *a, **b: k(9.4))
    assert marine.load()["yol"] is None


def test_metar_yedegi_yalniz_iem_dusunce(monkeypatch):
    t = datetime(2027, 1, 5, 10, 20, tzinfo=timezone.utc)
    J = [{"obsTime": int(t.timestamp()), "rawOb": "METAR LTFM 051020Z 03015KT 2000 -SN BKN010 M01/M02 Q1020"}]

    def get(url, **k):
        if url == metar.IEM:
            raise httpx.ConnectError("kapalı")
        return httpx.Response(200, json=J, request=httpx.Request("GET", url))
    monkeypatch.setattr(metar.httpx, "get", get)
    monkeypatch.setattr(metar, "BEKLE", (0, 0))
    s = metar.son(3)
    assert metar.YEDEK == set(metar.HAVALIMANI)
    assert s["LTFM"] == {int(t.timestamp()) // 3600: ("kar", 1)}


@pytest.mark.parametrize("yedek", [True, False])
def test_yedekte_karnenin_eski_gunleri_silinmez(monkeypatch, yedek):
    t = int(datetime(2027, 1, 3, 21, tzinfo=timezone.utc).timestamp()) // 3600                       # 4 Ocak'ın ilk saati
    monkeypatch.setattr(metar, "son", lambda g: {"LTFM": {t + i: ("yok", 0) for i in range(24)}})
    monkeypatch.setattr(metar, "YEDEK", {"LTFM"} if yedek else set())
    eski = [{"generated": "2027-01-03", "hava": {"2026-12-20": {"LTFM": [3, 2]}, "2027-01-04": {"LTFM": [9, 3], "LTBA": [1, 1]}}}]
    h = karne.havalimani(T, eski)["hava"]
    assert h["2027-01-04"]["LTFM"] == [0, 0] and ("2026-12-20" in h) is yedek                         # taze gözlem saklanandan önce gelir


def test_anlik_kesintide_yedege_dusulmez(monkeypatch):
    n = []

    def iem(*a):
        n.append(1)
        if len(n) == 1:
            raise metar.FetchError("anlık")
        return []
    monkeypatch.setattr(metar, "iem", iem)
    monkeypatch.setattr(metar, "awc", lambda k: pytest.fail("yedek çağrılmamalıydı"))
    monkeypatch.setattr(metar, "BEKLE", (0, 0))
    metar.son(3)
    assert not metar.YEDEK


def test_eksik_uye_kapali_sayilmaz_ve_eksik_gun_yolu_uzatmaz():
    days, m = _m()
    m["kirim"]["tmin"][:, 0] = np.nan
    assert len(yollar.uyeler(days, m, T)) == m["kirim"]["tmin"].shape[1] - 1
    days, m = _m()
    m["kirim"]["tmin"][3], m["kirim"]["wdir"][3], m["istanbul"]["tmin"][6] = -15, 30, -12
    kes = [i for i in range(len(days)) if i not in (4, 5)]                    # iki gün listede yok: kapı ile iniş sırada komşu, takvimde üç gün uzak
    k = {a: {b: v[kes] for b, v in x.items()} for a, x in m.items()}
    assert {x[0] for x in yollar.uyeler([days[i] for i in kes], k, T)} == {"diger"}
