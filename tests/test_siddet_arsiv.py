"""Kar/yağmur şiddeti ve radar arşivi"""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from araclar import radar_arsiv_ac
from havadrm import radar_arsiv
from havadrm.analysis import kendi, yaklasan
from havadrm.sources.mgm_radar import SIZE, Frame

T0 = datetime(2027, 1, 20, 9, 6, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _bos_bellek():
    radar_arsiv._kare.clear()                                                          # başka testlerin indirdiği kareler karışmasın


def _alan(mm, t=-2.0):
    n = lambda v: np.array([float(v)])
    return {"mm": n(mm), "once": n(mm), "sonra": n(mm), "t": n(t), "rh": n(95), "t850": n(-11), "wd850": n(20), "ws850": n(12), "sst": n(9)}


def test_kar_siddeti_bastirilmaz():
    """Üç model de kuvvetli kar görüyorsa simge "hafif kar"da kalmaz; önceki düzeltme hep hafif dedirtiyordu."""
    guc = {o: float(v[0]) for o, v in kendi.birlestir([kendi.puan(_alan(3.0))] * 3).items()}
    hafif = {o: float(v[0]) for o, v in kendi.birlestir([kendi.puan(_alan(.1, -.5))] * 3).items()}
    tek = {o: float(v[0]) for o, v in kendi.birlestir([kendi.puan(_alan(3.0))]).items()}
    assert kendi.sinif(guc) in ("k3", "k4") and kendi.sinif(hafif) == "k1"
    assert all(abs(guc[o] - tek[o]) < 1e-9 for o in kendi.KAR_SIDDET)
    e = kendi.katsayi()["esik"]
    assert e["orta_yagmur"] > .2 and e["yogun_yagmur"] > .05                          # gerçek tahminlerdeki sıklığa göre


def test_kuvvetlenme_olasiligi():
    k = kendi.kuvvetlenme
    assert k([]) == 0 and k([.1]) < k([.1] * 6) < k([.4] * 6) < 1 and .05 < k([.05]) < .2 and .75 < k([.35] * 8) < .95
    sat = lambda i, sf, po=None: {"t": (T0 + timedelta(hours=i)).isoformat(), "sf": sf, "snow": .5, "pk": .8} | ({"po": po} if po is not None else {})
    x = yaklasan.build({"sile": {"name": "Şile", "rows": [sat(0, "s"), sat(1, "k1", .3), sat(2, "k2", .5)]}, "adalar": {"name": "Adalar", "rows": [sat(0, "s")]}}, {}, 10.0, T0)["ilce"]
    r = {q["k"]: q["kuv"] for q in x}
    assert r["adalar"] is None and abs(r["sile"] - k([.3, .5])) < .01


def test_radar_arsivi_yagisi_saklar_kuruyu_atar(tmp_path):
    rng = np.random.default_rng(1)
    z = np.zeros((SIZE, SIZE), np.float32)
    z[300:400, 300:400] = rng.integers(5, 40, (100, 100))
    K = [Frame(T0 + timedelta(minutes=6 * i), np.roll(z, i, 1)) for i in range(20)]
    radar_arsiv.ekle("ist", K[:15])
    radar_arsiv.ekle("ist", K[5:])                                                     # nöbette kareler çakışır, bir kez saklanır
    radar_arsiv.ekle("blk", [Frame(k.time, z * 0) for k in K])
    B = [t for t in range(20) if radar_arsiv._dilim(K[t].time) == K[t].time][:2]             # tam dilimlerin başı
    M = radar_arsiv.paketle(tmp_path, 1.0)
    assert [m["path"] for m in M] == [f"radar_arsiv/{K[b].time:%Y%m%dT%H%M}-ist" for b in B] and len(M) == 2 and all(m["bytes"] < 250_000 for m in M)
    assert radar_arsiv.paketle(tmp_path) == []
    sat = [json.dumps({"id": "x", "data": json.loads(open(m["file_path"]).read()), "version": 1}) for m in M] + ["uyarı"]
    assert radar_arsiv_ac.yaz(sat, tmp_path / "r") == 14 and radar_arsiv_ac.yaz(sat, tmp_path / "r") == 0
    assert (np.load(tmp_path / f"r/ist/{K[B[0]].time:%Y%m%dT%H%M}.npz")["z"] == np.round(K[B[0]].dbz)).all()
    radar_arsiv.ekle("ist", K[1:16])                                                   # sonraki tazeleme: aynı dilim aynı belge adına düşer
    assert {m["path"] for m in radar_arsiv.paketle(tmp_path, 1.0)} <= {m["path"] for m in M}


def test_radar_arsivi_buyuk_belgeyi_boler(tmp_path):
    rng = np.random.default_rng(2)
    b = radar_arsiv._dilim(T0)
    radar_arsiv.ekle("ist", [Frame(b + timedelta(minutes=6 * i), rng.integers(0, 60, (SIZE, SIZE)).astype(np.float32) * (rng.random((SIZE, SIZE)) < .1)) for i in range(7)])
    M = radar_arsiv.paketle(tmp_path)
    assert len(M) >= 2 and all(m["bytes"] < 250_000 for m in M) and sum(len(json.loads(open(m["file_path"]).read())["t"]) for m in M) == 7
