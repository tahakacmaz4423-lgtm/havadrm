"""Soğuğun yolu, AIFS'in payı, sessize alma, deniz hattı ve METAR yedeği."""
import json
from datetime import date, datetime, timedelta, timezone

import httpx
import numpy as np
import pytest

from havadrm.analysis import hareket, karne, senaryo, snow, tasinim, yollar
from havadrm.config import AVRUPA
from havadrm.sources import marine, metar

T = date(2027, 1, 5)


def _m(u=5, g=16):
    """tasinim.anlar biçiminde boş takvim: [üye, 6 saatlik an]; an = 4 × gün + sıra."""
    bos = lambda x=False: np.full((u, 4 * g), x)
    return {"times": [datetime(T.year, T.month, T.day, 3) + timedelta(hours=6 * i) for i in range(4 * g)],
            "tam": bos(True), "tam_ist": bos(True), **{k: bos() for k in ("ne", "nw", "ist", "ank")}}


def test_her_uye_tek_yola_girer():
    a = _m()
    a["ne"][[0, 3], 16] = True                          # üye 0 ve 3: Kırım kapısı, 4. gün
    a["ist"][0, 20] = True                              # üye 0 ertesi gün İstanbul'da
    a["nw"][1, 28] = a["ist"][1, 32] = True
    a["ist"][2, 36] = True                              # üye 2: kapı görünmeden
    a["ank"][3, 20] = True                              # üye 3: doğuya kaçtı
    U = yollar.uyeler(a, T)
    assert [x[0] for x in U] == ["kirim", "balkan", "diger", "kacti", "yok"] and U[0][2] == T + timedelta(5) and U[3][1] == "doğu"
    o = yollar.ozet({"A": U, "B": [("yok", None, None)] * 50})
    assert abs(sum(g["pay"] for g in o["grup"]) - 1) < .03 and "55 üyeden 3" in o["b"]
    assert next(g for g in o["grup"] if g["k"] == "kirim")["pay"] == .1                 # modeller eşit ağırlıklı, üye sayısı değil


def test_kimsede_soguk_yoksa_acikca_soylenir():
    assert yollar.ozet({"A": yollar.uyeler(_m(), T)})["b"] == "Hiçbir üyede İstanbul'a kar soğuğu inmiyor"


@pytest.mark.parametrize("kapi,inis,yol", [(23, 32, "diger"), (24, 32, "kirim"), (31, 32, "kirim"), (32, 32, "diger"), (None, 5, "belirsiz")])
def test_yol_inisten_6_48_saat_once_acilan_kapidir(kapi, inis, yol):
    a = _m(1)
    a["ist"][0, inis] = True
    if kapi is not None:
        a["ne"][0, kapi] = True
    assert yollar.uyeler(a, T)[0][0] == yol               # 54 saat: çok önce; 48 ve 6 saat: sayılır; aynı an: varış değil; başta: bilinmez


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
         "isaret": [{"k": k, "ad": hareket.AD[k][0], "g": 2, "kar": 2.0, "ec": "+"} for k in ("balkan", "ncp", "rusya")], "puan": 6}
    return {"kosu": "2027-01-05", "ec_kosu": "2027-01-04", "haftalar": [w]}, [{"date": "2027-01-04", "kosu": "2027-01-04", "hareket": {"2027-01-18": [6]}}]


@pytest.mark.parametrize("s,e,gelir", [(None, None, True), ("2027-01-19", "2027-01-25", False), ("2027-01-10", "2027-01-20", True)])
def test_sessize_alinan_donemin_haberi_gelmez(tmp_path, s, e, gelir):
    f = tmp_path / "h.txt"
    f.write_text("bozuk satır\n" + json.dumps({"id": "sessiz", "data": {"L": [{"s": s, "e": e}] if s else []}}) + "\n")
    y, g = _hafta()
    assert bool(hareket.haber(y, g, karne.read_sessiz(str(f)), bugun=date(2027, 1, 5))) is gelir
    assert karne.read_history(str(f)) == []                                          # ayar belgesi rapor sanılmaz


def test_deniz_hatti_yalniz_bilgi(monkeypatch):
    from havadrm.config import SEA_POINT, SEA_YOL, today_local
    t = [f"{today_local() - timedelta(3 - g)}T{s:02d}:00" for g in range(4) for s in range(24)]
    N = (SEA_POINT, *SEA_YOL)
    k = lambda p, v: {"latitude": p[0], "longitude": p[1], "utc_offset_seconds": 10800, "hourly_units": {"sea_surface_temperature": "°C"},
                      "hourly": {"time": t, "sea_surface_temperature": [v] * len(t)}}
    monkeypatch.setattr(marine, "fetch_json", lambda *a, **b: [k(p, v) for p, v in zip(N, (9.4, 10.0, None, 10.4, 10.2))])
    r = marine.load()
    assert r["sst"] == pytest.approx(9.4) and r["yol"] == pytest.approx(10.2)          # ortalama, saatin kaç olduğuna göre son basamakta oynar
    monkeypatch.setattr(marine, "fetch_json", lambda *a, **b: [k(p, 9.4 if p == SEA_POINT else None) for p in N])
    assert marine.load()["sst"] == pytest.approx(9.4) and marine.load()["yol"] is None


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
    a = _m()
    a["tam"][0] = False
    assert len(yollar.uyeler(a, T)) == a["ist"].shape[0] - 1
    ts = [t for t in a["times"] if (t.date() - T).days not in (4, 5)]         # iki gün listede yok: sırada komşu anlar takvimde uzak → hiç hesaplanmaz
    p = {k: {"times": ts, "data": {v: np.zeros((2, len(ts))) for v in (tasinim.T, tasinim.YON, tasinim.HIZ)}} for k in ("istanbul", "balkan", "kirim")}
    assert tasinim.anlar(p) is None and tasinim.scan(p) == {}
