"""Yağış olasılığının vadeye göre düzeltilmesi (kendi.vadele)."""
import math
from datetime import datetime, timedelta, timezone

import pytest

from havadrm.analysis import hourly, karne, kendi

K = {"vade": [[.2, .95], [.23, .9]]}


def test_simdi_ve_uclar_degismez():
    assert kendi.vadele(.3, 0, K) == .3 and kendi.vadele(0.0, 48, K) == 0.0 and kendi.vadele(1.0, 48, K) == 1.0
    assert kendi.vadele(.3, 48, {}) == .3
    x = kendi.vadele(float("nan"), 48, K)
    assert x != x


def test_vade_uzadikca_ortaya_yaklasir_ve_sira_bozulmaz():
    a = [kendi.vadele(.18, s, K) for s in (0, 12, 24, 36, 48, 71)]
    assert a == sorted(a) and a[-1] == a[-2] and a[0] < a[2] < .32
    assert kendi.vadele(.97, 48, K) < .97
    p = [kendi.vadele(x / 100, 48, K) for x in range(1, 100)]
    assert p == sorted(p)


def test_saatlik_tahmine_uygulanir(monkeypatch):
    now = datetime(2026, 12, 24, tzinfo=timezone.utc)
    r = {"mm": .1, "t": 8.0, "td": 6.0, "t850": 0.0, "wd850": 230.0, "ws850": 8.0, "ws": 3.0, "wd": 230.0, "cc": 90.0}
    m = {n: {now + timedelta(hours=h): r for h in range(-1, 74)} for n in ("ECMWF", "GFS", "ARPEGE")}
    var = [x["p"] for x in hourly.build(m, now, None, None)]
    monkeypatch.setattr(kendi, "vadele", lambda p, s, k=None: p)
    yok = [x["p"] for x in hourly.build(m, now, None, None)]
    assert var[0] == yok[0] and len(set(yok[2:])) == 1
    assert var[48] == pytest.approx(kendi.sig(kendi.katsayi()["vade"][1][0] + kendi.katsayi()["vade"][1][1] * math.log(yok[48] / (1 - yok[48]))), abs=.015)


def test_karne_vadeyi_soyler():
    assert "1 ve 2 gün önceden" in karne.sinama() and "bilinmiyor" not in karne.sinama()
