"""Radar: Karadeniz bandı, birleşik radar, simülasyonun kalibrasyonu"""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
from scipy import ndimage as ndi

from havadrm.analysis import bant, nowcast
from havadrm.sources import mgm_radar as R
from havadrm.sources.mgm_radar import KM_PER_PX, SIZE, to_xy

FLORYA = (40.976, 28.787)
T0 = datetime(2027, 1, 20, 9, 0, tzinfo=timezone.utc)


def _bant(uzak_km, hiz=0.0, yon=25.0, boy=170, en=14, kare=15, tohum=0, dik=False, akis=40.0):
    """Florya'nın hizasından geçen bant: ekseni son karede Florya'dan uzak_km doğuda (dik uzaklık), hiz km/sa ile doğuya (+) kayar; hücreler bant boyunca
    güneye akis km/sa ile akar."""
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    fx, fy = to_xy(*FLORYA)
    a = np.radians(yon + (90 if dik else 0))
    u, v = (x - fx) * KM_PER_PX, (fy - y) * KM_PER_PX
    boyuna, dikine = u * np.sin(a) + v * np.cos(a), u * np.cos(a) - v * np.sin(a)
    r, out = np.random.default_rng(tohum), []
    doku = ndi.gaussian_filter(r.normal(size=(SIZE, SIZE)), 4, mode="wrap")
    doku /= doku.std()
    ex, ey = np.sin(np.radians(yon)), np.cos(np.radians(yon))
    for k in range(kare):
        s = uzak_km - hiz * (kare - 1 - k) * 0.1
        g = (kare - 1 - k) * 0.1 / KM_PER_PX
        ax, ay = (-akis * ex + hiz * ey) * g, (-akis * ey - hiz * ex) * g            # bugünden geriye: doğu, kuzey (piksel)
        d = ndi.shift(doku, (ay, -ax), order=1, mode="grid-wrap")
        z = (24 + 5 * d) * np.exp(-((dikine - s) / (en / 2)) ** 2) * ((boyuna > -30) & (boyuna < boy - 30))
        out.append(np.where(z > 6, z, 0))
    return np.stack(out).astype(np.float32)


def test_karadeniz_maskesi():
    k = bant.karadeniz()
    f = lambda a, b: bool(k[tuple(int(round(v)) for v in to_xy(a, b)[::-1])])
    assert f(42.0, 29.5) and f(41.4, 29.0) and not f(40.8, 28.5) and not f(41.0, 28.9) and not f(41.7, 27.0)


def test_bant_yeri_kaymasi_ve_varisi():
    b = bant.bul(_bant(30, hiz=-12), FLORYA, "Florya", 25, 18, "kar", T0)
    assert b["var"] and 130 < b["boy"] < 190 and 8 < b["en"] < 22 and abs(b["yon"] - 25) < 6
    assert 18 < b["uzak"] < 28 and 9 < b["kayma"] < 15 and 90 < b["gelis"] < 150
    json.dumps(b)                                                                    # belgeye yazılabilir
    m = " ".join(b["metin"])
    assert "kar bandı" in m and "doğu" in b["metin"][1] and "ulaşır" in m and b["deniz_etkisi"]
    i = bant.bul(_bant(3, hiz=10), FLORYA, "Florya", 25, 18, "kar", T0)
    assert i["icinde"] and 10 < -i["gelis"] < 90 and "çıkar" in " ".join(i["metin"])
    d = bant.bul(_bant(2), FLORYA, "Florya", 25, 18, "kar", T0)
    assert abs(d["kayma"]) < 4 and "birikir" in " ".join(d["metin"])
    assert "uzaklaşıyor" in " ".join(bant.bul(_bant(30, hiz=12), FLORYA, "Florya", 25, 18, "kar", T0)["metin"])


def test_bant_simulasyonda_yana_kayar():
    st = _bant(25, hiz=-20)
    y, x = (int(round(v)) for v in to_xy(*FLORYA)[::-1])
    P = nowcast.simulate(st, bant.hareket(st, None, 25), [10, 60, 80])[1]
    assert max(P[60][y, x], P[80][y, x]) > .3 > .1 > P[10][y, x]                                  # gerçek varış ≈ 54. dakika
    assert bant.hareket(st, (10, 0), 200)["u"].shape == (SIZE, SIZE)


def test_cephe_ve_dagink_yagis_bant_sayilmaz():
    assert not bant.bul(_bant(0, dik=True, boy=260), FLORYA, "Florya", 25, 18, "kar", T0)["var"]        # rüzgara dik uzanan cephe
    assert not bant.bul(_bant(0, en=110), FLORYA, "Florya", 25, 18, "kar", T0)["var"]                   # geniş yağış alanı
    assert not bant.bul(_bant(0), FLORYA, "Florya", 200, 18, "kar", T0)["var"]                          # rüzgar güneyden
    assert not bant.bul(np.zeros((15, SIZE, SIZE), np.float32), FLORYA, "Florya", 25, 18, "kar", T0)["var"]
    assert not bant.bul(_bant(0), FLORYA, "Florya", None, None, None, T0)["var"]


def test_simulasyon_buyuyen_yagisi_ve_olasiligi_verir():
    st = _bant(20, hiz=-20)
    mv = {"u": np.full((SIZE, SIZE), -20.0), "v": np.zeros((SIZE, SIZE)), "source": "radar"}
    S, P = nowcast.simulate(st, mv, [30, 180])
    assert all(((p >= 0) & (p <= 1)).all() for p in P.values()) and P[30].max() > .6 > .02 > P[30][600, 100]
    assert ((S[30] > 0) == (P[30] >= nowcast.ESIK)).all() and S[30][S[30] > 0].min() >= nowcast.RAIN_MIN
    guc = lambda k: np.stack([np.where(ndi.uniform_filter((z > 0).astype(float), 5) > t, z, 0) for z, t in zip(st[-7:], np.linspace(.9, .1, 7) if k else [.5] * 7)])
    b = lambda k: float(nowcast.buyume(guc(k), {"u": mv["u"], "v": mv["v"]})[st[-1] > 10].mean())
    assert b(1) > b(0) + .01
    m = nowcast.model()
    assert all(v[2] >= max(v[1] - .02, v[0]) for v in m["sinama"].values())         # hiç görmediği bölgede taşımadan kötü değil


def test_florya_yorumu():
    sat = [{"t": (T0 + timedelta(hours=i)).isoformat(), "sf": "y1" if i == 0 else "k1", "fs": .1 if i == 0 else .9} for i in range(5)]
    seri = [{"m": m, "r": 1.0 if 40 <= m <= 90 else 0.0, "p": .8 if 40 <= m <= 90 and m != 60 else .1} for m in range(0, 181, 10)]
    o = nowcast.nokta_yorumu("Florya", seri, T0, T0 + timedelta(minutes=10), sat, 3.0)
    assert o["gelis"] == 30 and o["sure"] == 60 and o["tur"] == "yağmur" and "12:40" in o["metin"][0] and "kar türüne" in " ".join(o["metin"])
    k = nowcast.nokta_yorumu("Florya", [r | {"p": .05} for r in seri], T0, T0, sat)
    assert k["gelis"] is None and "görünmüyor" in k["metin"][0]
    b = nowcast.nokta_yorumu("Florya", [r | {"p": .3 if r["m"] == 90 else .05} for r in seri], T0, T0, sat)
    assert b["gelis"] is None and "13:30" in b["metin"][0] and "%30" in b["metin"][0]
    assert nowcast.nokta_yorumu("Florya", seri, T0, T0 + timedelta(hours=5), sat) == {}
    assert nowcast.kar_siddeti(1.0) < .5 and nowcast.intensity(1.5) == "hafif" and nowcast.intensity(1.5, True) == "orta"


def test_iki_radar_birlesimi():
    y, x = R._blk_izgara()
    fx, fy = (int(round(v)) for v in R.to_xy(*R.BLK))
    assert abs(y[fy, fx] - 360) < 1.5 and abs(x[fy, fx] - 360) < 1.5                 # Balıkesir kendi görüntüsünün ortasında
    z = np.zeros((SIZE, SIZE), np.float32)
    b = z.copy()
    b[340:380, 340:380] = 30
    f, g = R.Frame(T0, z.copy()), R.Frame(T0 + timedelta(minutes=2), b)
    assert R.birlestir([f], [g]) == 1 and f.dbz[fy, fx] == 30 and f.dbz[360, 360] == 0
    e = R.Frame(T0 - timedelta(hours=1), z.copy())
    assert R.birlestir([e], [g]) == 0 and e.dbz.max() == 0


def test_bulut_tepesi_kesitten_okunur():
    rgb = np.full((720, 880, 3), 255, np.uint8)
    rgb[:, :, 2] = 222
    rgb[60 - 16:60, 300:360] = (0, 187, 39)                                          # 16 piksel ≈ 4 km
    rgb[60 - 50:60 - 45, 300:360] = (0, 187, 39)                                     # kopuk gürültü sayılmaz
    tx, _ = R.tepe_coz(rgb)
    assert abs(tx[330] - 4.1) < .4 and tx[100] == 0
