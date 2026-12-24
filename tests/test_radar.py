"""Radar: Karadeniz bandı, birleşik radar, simülasyonun kalibrasyonu"""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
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
    e = P[30][S[30] > 0].min()
    assert nowcast.EN_AZ <= e <= nowcast.ESIK + .01 and P[30][S[30] == 0].max() < e and S[30][S[30] > 0].min() >= nowcast.RAIN_MIN
    guc = lambda k: np.stack([np.where(ndi.uniform_filter((z > 0).astype(float), 5) > t, z, 0) for z, t in zip(st[-7:], np.linspace(.9, .1, 7) if k else [.5] * 7)])
    b = lambda k: float(nowcast.buyume(guc(k), {"u": mv["u"], "v": mv["v"]})[st[-1] > 10].mean())
    assert b(1) > b(0) + .01
    m = nowcast.model()
    assert all(v[2] >= max(v[1] - .02, v[0]) for v in m["sinama"].values())         # hiç görmediği bölgede taşımadan kötü değil


def _dagink(tohum=3, hiz=30.0):
    """Doğuya `hiz` km/sa ilerleyen küçük, dağınık sağanaklar; [15 kare]"""
    a = np.random.default_rng(tohum).standard_normal((SIZE, SIZE))
    f = ndi.gaussian_filter(a, 5)
    f = np.where((R.RANGE < 200) & (f > 1.6 * f.std()), 12 + 12 * f / f.max(), 0)
    return np.stack([ndi.shift(f, (0, hiz * .1 * (i - 14) / KM_PER_PX), order=1) for i in range(15)]).astype(np.float32)


def test_simulasyon_kareleri_silinmez_donmaz_ve_ilerler():
    st = _dagink()
    mv = {"u": np.full((SIZE, SIZE), 30.0), "v": np.zeros((SIZE, SIZE)), "source": "radar"}
    P = nowcast.simulate(st, mv, [10, 60, 120, 180])[1]
    K = nowcast.kareler(st, mv, P, 5)
    r = nowcast.rain_rate(st[-1])
    alan = (r >= .1).sum()
    assert all(.7 < (k >= .1).sum() / alan < 1.3 for k in K.values())                              # sabit eşikte 3. saatte hepsi silinirdi
    assert (P[180] >= nowcast.ESIK).sum() < .1 * alan
    ort = lambda k: float(np.nonzero(k >= .1)[1].mean())
    assert abs((ort(K[120]) - ort(r)) * KM_PER_PX - 60) < 15                                       # 2 saatte 60 km doğuya
    es = lambda m: nowcast.csi(K[m], nowcast.advect(r, mv, m), 1)
    assert es(10) > .8 > es(60) > es(180) > .1                                                     # şekil zamanla değişir, büyük düzen kalır
    kenar = lambda k: (k & ~ndi.binary_erosion(k)).sum() / k.sum()
    assert kenar(K[120] >= .1) > .5 * kenar(r >= .1)                                               # tek parça leke değil
    assert all(k.max() <= r.max() for k in K.values())
    assert all((K[m] == k).all() for m, k in nowcast.kareler(st, mv, P, 5).items())
    bos = np.zeros_like(st)
    assert not any(k.any() for k in nowcast.kareler(bos, mv, nowcast.simulate(bos, mv, [10])[1]).values())


def test_ilce_satirinda_yagis_karari():
    seri = [{"m": m, "r": .5, "p": .3, "y": int(m >= 60)} for m in range(0, 181, 10)]
    o = nowcast.nokta_yorumu("Florya", seri, T0, T0, [])
    assert o["gelis"] == 60 and o["sure"] is None and o["olas"] == .3 and "yakınında" not in o["metin"][1]
    o = nowcast.nokta_yorumu("Florya", [r | {"e": 5.0} for r in seri], T0, T0, [])
    assert o["metin"][1].endswith("en güçlü anında hafif, yakınında orta.")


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
    y, x = R._izgara(R.BLK)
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


def _max_resmi(kutu=None):
    """880×720 MAX görüntüsü: açık zemin, istenirse harita kısmında 21 dBZ civarı bir kutu (x0, x1, y0, y1)"""
    import io
    from PIL import Image
    a = np.full((720, 880, 3), (255, 255, 222), np.uint8)
    if kutu:
        a[R.PANEL + kutu[2]:R.PANEL + kutu[3], kutu[0]:kutu[1]] = (0, 165, 49)
    b = io.BytesIO()
    Image.fromarray(a).save(b, "PNG")
    return b.getvalue()


def test_yukaridaki_yagis(monkeypatch):
    """Üstte olup alçak taramada olmayan yağış ayrılır; okunamayan ya da bayat radar ötekileri durdurmaz."""
    son = T0 + timedelta(minutes=5)
    ust = _max_resmi((300, 420, 300, 360))                                   # radarın 0–23 km batısı ve doğusu, kuzeyde

    def al(i, kod="ist", urun="ppi"):
        assert urun == "max"
        if kod == "blk":
            raise R.FetchError("yok")
        return (ust, son) if kod == "ist" else (_max_resmi((0, 660, 0, 660)), son - timedelta(hours=3))      # Bursa bayat
    monkeypatch.setattr(R, "_get", al)
    z = np.zeros((SIZE, SIZE), np.float32)
    z[300:420, 380:460] = 25                                                 # alçak tarama doğu yarısını görüyor
    F = [R.Frame(T0 - timedelta(minutes=6 * (14 - i)), z) for i in range(15)]
    U, acik = R.yukari(F)
    assert acik == ["ist"] and U.shape == (15, SIZE, SIZE) and (U[-1] >= z).all() and U[-1][300, 460 - 1] == 25
    m = R.ust_maske(U[-1], z)
    assert m[350, 345] and not m[350, 376:].any() and not (m & (z > 0)).any() and 400 < m.sum() < 4000
    monkeypatch.setattr(R, "_get", lambda *a: (_ for _ in ()).throw(R.FetchError("yok")))
    with pytest.raises(R.FetchError):
        R.yukari(F)


def test_yukaridaki_yagis_yorumu():
    c, yer = (41.05, 28.98), ("Florya", 40.98, 28.79)
    x, y = (int(v) for v in R.to_xy(*c))
    bos = np.zeros((SIZE, SIZE), bool)

    def kutu(dy, dx=0, b=12):
        m = bos.copy()
        m[y + dy - b:y + dy + b, x + dx - b:x + dx + b] = True
        return m
    seri = lambda *L: [(T0 + timedelta(minutes=12 * i), m) for i, m in enumerate(L)]
    s = " ".join(nowcast.yukari_yorum(seri(kutu(150), kutu(130), kutu(110), kutu(90)), c, yer))
    assert "güney yönünde" in s and "36 dakika önce" in s and "yaklaşıyor" in s and "kesin bir işaret değil" in s
    assert "uzaklaşıyor" in " ".join(nowcast.yukari_yorum(seri(kutu(90), kutu(110), kutu(130), kutu(150)), c, yer))
    s = " ".join(nowcast.yukari_yorum(seri(*[kutu(0, 0, 25)] * 4), c, yer))
    assert "Florya üzerinde" in s and "İstanbul çevresinin (40 km) %" in s
    assert nowcast.yukari_yorum(seri(bos), c, yer) == ["Şu an yalnız yukarıda kalan bir yağış görünmüyor."]


def test_ulasmaz_cumlesi_ilce_tablosuyla_celismez():
    U, ad = nowcast.ULASMAZ, {"sile": "Şile", "fatih": "Fatih / Eminönü"}
    yok, var, gec = ([{"m": m, "r": 1.0, "p": .8, "y": y}] for m, y in ((60, 0), (60, 1), (150, 1)))
    assert nowcast.ilcelerle(["a", U], {"sile": yok, "fatih": gec}, ad) == ["a", U]
    s = nowcast.ilcelerle(["a", U], {"sile": var, "fatih": yok}, ad)
    assert s[0] == "a" and s[1].endswith("yağış görünen yer: Şile.") and "merkezine ulaşmaz" in s[1]
    assert nowcast.ilcelerle([U], {"sile": var, "fatih": var}, ad)[0].endswith("yerler: Şile ve Fatih.")


def test_yukaridaki_yagis_belgesi(monkeypatch):
    """Alçak taramada olan yer 0, yalnız yukarıda olan 1–7, alçak yağıştan uzaksa 8–14; belge sınıra sığmazsa küçülür, hiç sığmazsa yazılmaz."""
    import base64
    import io
    from PIL import Image
    from havadrm import app_data as A
    oku = lambda b: np.asarray(Image.open(io.BytesIO(base64.b64decode(b))))
    ust, yer = np.zeros((SIZE, SIZE)), np.zeros((SIZE, SIZE))
    ust[200:300, 200:300], yer[200:300, 200:240] = 100.0, 1.0
    q = oku(A._ust_png(ust, yer, 100, 100, 1))
    assert q.shape == (504, 504) and q[150, 120] == 0 and q[150, 142] == 7 and q[150, 180] == 14 and q[10, 10] == 0
    assert oku(A._ust_png(ust, yer, 100, 100, 2)).shape == (252, 252)
    L = []
    ham = lambda a, b: (L.append((a, b)), {"frames": ["x" * (900 // a)], "sim": ["y" * (900 // b)]})[1]
    monkeypatch.setattr(A, "LIMIT", 1500)
    A._sigdir(d := {"a": {}, "radar_ust": {"generated": "g", "ham": ham}})
    assert L == [(1, 1), (1, 2)] and "ham" not in d["radar_ust"] and d["radar_ust"]["generated"] == "g"
    monkeypatch.setattr(A, "LIMIT", 500)
    A._sigdir(d := {"a": {}, "radar_ust": {"generated": "g", "ham": ham}})
    assert d == {"a": {}}
