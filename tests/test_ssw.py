"""SSW yorumu: olay tanımı, sınanmış ihtimal, aşamalar ve İstanbul için söylenen."""
from datetime import date, timedelta

import numpy as np
import pytest

from havadrm import net
from havadrm.analysis import ssw
from havadrm.sources import stratosphere as st

BUGUN = date(2027, 1, 20)


def _ruzgar(son: date = BUGUN, n: int = 80, **ters) -> list:
    """Mevsim normalinde esen rüzgar; ters: {'g10': -8} → 10 gün önceki değer."""
    R = {son - timedelta(k): ssw.normal(son - timedelta(k)) - 3 for k in range(n)}
    return sorted((R | {son - timedelta(int(k[1:])): v for k, v in ters.items()}).items())


def _uye(pay: float, a: int = 26, n: int = 30, run: date = BUGUN) -> tuple:
    u = np.full((n, len(st.GUNLER)), 30.0)
    u[:round(pay * n), [i for i, g in enumerate(st.GUNLER) if g >= a]] = -5
    return run, u


def test_olay_tanimi():
    g = lambda d, v: (date(2027, 1, 1) + timedelta(d), v)
    seri = dict([g(k, 20.0) for k in range(60)] + [g(5, -1.0), g(6, -2.0), g(12, -1.0), g(40, -3.0)])
    assert ssw.olaylar(seri) == [date(2027, 1, 6), date(2027, 2, 10)]         # 6 gün sonraki ikinci dönüş ayrı olay sayılmaz
    assert ssw.olaylar({date(2026, 10, 20): -1.0, date(2026, 10, 21): 5.0}) == []      # ekim: vorteks daha kuruluyor


def test_ihtimal_ham_pay_degil():
    """Senaryoların yarısı dönüş görüyorsa %50 yazılmaz; eski tahminlerdeki gerçekleşme yazılır."""
    i = ssw.ihtimaller(*_uye(.5), st.GUNLER)[2]
    assert i["pay"] == .5 and i["p"] != .5 and i["lo"] <= i["p"] <= i["hi"] and i["p"] > i["baz"]
    for a, b in ssw.PENCERE:                                                    # pay büyüdükçe ihtimal küçülmez
        p = [ssw.oran(x, a, b)["p"] for x in (0, .1, .5, .9)]
        assert p == sorted(p)


def test_asamalar():
    b = lambda r, u: ssw.build(BUGUN, r, u, st.GUNLER)
    assert b(_ruzgar(), _uye(0))["asama"] == "sakin"
    x = b(_ruzgar(), _uye(.5))
    assert x["asama"] == "bekleniyor" and "15–24 Şubat" in x["b"] and x["olay"] is None
    x = b(_ruzgar(g12=-6, g11=-14, g10=-9), _uye(0))
    assert x["asama"] == "oldu" and x["olay"]["d"] == "2027-01-08" and x["olay"]["enaz"] == -14
    assert not x["ihtimal"]                                                     # yeni dönmüş vorteks için sınanmış oran yok
    assert [p["simdi"] for p in x["takvim"]["satir"]] == [False, True, False, False] and x["takvim"]["satir"][0]["gecti"]
    assert b(_ruzgar(), None)["asama"] == "eksik"


def test_toparlanan_olay_etkin_sayilmaz():
    r = dict(_ruzgar(g50=-3))
    for k in range(20):
        r[BUGUN - timedelta(k)] = ssw.normal(BUGUN - timedelta(k)) + 10
    x = ssw.build(BUGUN, sorted(r.items()), _uye(0), st.GUNLER)
    assert x["asama"] == "sakin" and x["olay"] is None and any("artık bir etki beklemiyorum" in t for t in x["t"])


def test_mevsim_disi_ihtimal_yazilmaz():
    x = ssw.build(date(2027, 4, 5), _ruzgar(date(2027, 4, 5)), _uye(.9, run=date(2027, 4, 5)), st.GUNLER)
    assert x["asama"] == "mevsim" and not x["ihtimal"]


def test_asagi_inis():
    def z(sapma):
        return {BUGUN - timedelta(k): ssw.normal(BUGUN - timedelta(k), "z150") + sapma * ssw.tablo()["normal"]["z150sd"] for k in range(60)}
    r = _ruzgar(g16=-6, g15=-9)
    ad = lambda s: ssw.build(BUGUN, r, _uye(0), st.GUNLER, z(s))["adim"][2]["d"]
    assert ad(1.5) == "oldu" and ad(-1) == "yok"


def test_istanbul_kaniti():
    """SSW kar diye satılmaz: ortalama ılıklık ve blok yerinin iki yönü birlikte yazılır."""
    T, i = ssw.tablo(), ssw.istanbul()
    assert T["sonra"]["hepsi"]["n"] == len(T["olay"]) == 47
    assert "tek başına İstanbul'a kar demek değil" in i["t"]
    assert T["blok"]["ssw_isk"]["soguk"] > .4 > .1 > T["blok"]["ssw_gronland"]["soguk"]


def test_kaynak_eksikse_yorum_surer(monkeypatch):
    def yok(*_):
        raise net.FetchError("yok")
    monkeypatch.setattr(st, "uyeler", yok)
    monkeypatch.setattr(st, "kutup", yok)
    e = []
    x = ssw.topla(BUGUN, _ruzgar(), None, None, e)
    assert x["asama"] == "eksik" and len(e) == 2 and x["seri"]["u"]
    with pytest.raises(net.FetchError):
        ssw.topla(BUGUN, [], None, None, e)


def test_etki_takvimi_tarih_soyler():
    """SSW bekleniyorsa etkinin tarihleri yazılır; beklenmiyorsa gün sayısı kalır, tarih uydurulmaz."""
    x = ssw.build(BUGUN, _ruzgar(), _uye(.5, a=27), st.GUNLER)["takvim"]
    assert x["d"] == "2027-02-16" and not x["kesin"]
    assert [r["ad"] for r in x["satir"]] == ["16–23 Şubat", "24 Şubat – 1 Mart", "2–30 Mart", "31 Mart – 17 Nisan"]
    assert "24 Şubat" in x["ozet"] and "2–30 Mart" in x["ozet"]
    y = ssw.build(BUGUN, _ruzgar(), _uye(0), st.GUNLER)["takvim"]
    assert y["d"] is None and y["satir"][1]["ad"] == "8–13. gün" and y["kar"] is None


def test_etki_aylar_sonraya_atilmaz():
    """Ocak ortası SSW'sinin etkisi haftalar içinde başlar; benzer olaylarda kar beklenirken mart ilk tarih gibi söylenmez."""
    x = ssw.takvim(date(2027, 1, 19), date(2026, 12, 24))
    assert "27 Ocak civarında başlayabilir" in x["ozet"] and "2 Şubat – 2 Mart" in x["ozet"] and "en erken" not in x["ozet"]
    y = ssw.tablo()["takvim"]["yer"]
    assert y[2][1] < .01 < y[0][1] and y[2][0] > y[0][0]      # yere iniş: ilk hafta belirgin değil, 14–42. günlerde belirgin
    X = ssw._benzer(date(2027, 1, 19))
    assert len(X) >= 15 and all(e["d"][5:7] in ("12", "01", "02") for e in X)
    ilk = [k for e in X if (k := next((q for q in e["karli"] if q <= 45), None)) is not None]
    assert np.median(ilk) < 28 and "garanti etmez" in x["kar"]


def test_uzman_ssw_bolumuyle_celismez():
    """SSW bölümü ihtimal artışı söylerken uzman "yukarıdan bozulma beklemiyorum" demez; normale yakın rüzgara "güçlü" denmez."""
    from havadrm.analysis import uzman
    r = {"days": [{"date": "2026-12-24"}]}
    n = ssw.normal(date(2026, 12, 24))
    assert uzman._vorteks(r, n + 8) == "normale yakın" and uzman._vorteks(r, n + 12) == "normalden güçlü"
