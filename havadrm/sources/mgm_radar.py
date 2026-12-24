"""MGM İstanbul (Çatalca) radarı: PPI görüntülerini indirir ve dBZ alanına çevirir.

Yalnız radar gözlemi için kullanılır; hiçbir MGM tahmini kullanılmaz. Görüntü 880×720 piksel, harita kısmı
720×720 piksel ve radarı merkez alan azimutal eşit uzaklık izdüşümüdür (yarıçap 370 km → ≈1.03 km/piksel).
Klasörde son 15 kare vardır (istppi1 en eski, istppi15 en yeni), aralık 6 dakikadır.
"""
from __future__ import annotations

import io
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from functools import lru_cache

import httpx
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from .. import net
from ..config import simdi
from ..net import FetchError

URL = "https://www.mgm.gov.tr/FTPDATA/uzal/radar/{kod}/{kod}{urun}{i}.jpg"
PAGE = "https://www.mgm.gov.tr/sondurum/radar.aspx?rG=anm&rR=34C"
N_FRAMES = 15
STEP_MIN = 6
SIZE = 720
KM_PER_PX = 740.0 / SIZE
LAT0, LON0 = 41.341, 28.357          # Çatalca radarı
MAX_AGE_MIN = 45

# Renk çubuğundan okunan (R, G, B) → dBZ. Çubuk y=376 (72 dBZ) … y=616 (2 dBZ); etiketler eşit aralıklıdır.
_EDGES = [2, 7, 12, 18, 21, 23, 28, 34, 37, 39, 44, 50, 53, 55, 60, 66, 72]
_BAR = [
    (0, 77, 230), (2, 111, 238), (0, 147, 220), (3, 184, 203), (0, 195, 197), (1, 187, 186), (0, 178, 182), (0, 168, 172),
    (2, 158, 155), (2, 150, 135), (2, 139, 113), (0, 131, 97), (2, 134, 84), (0, 141, 74), (0, 146, 61), (0, 153, 55),
    (0, 165, 49), (1, 176, 47), (0, 187, 39), (1, 197, 35), (0, 209, 26), (1, 219, 20), (1, 230, 13), (8, 236, 17),
    (17, 243, 22), (27, 251, 30), (39, 255, 32), (95, 255, 36), (153, 255, 31), (212, 254, 32), (255, 253, 28), (254, 247, 21),
    (255, 241, 12), (255, 233, 2), (255, 224, 0), (254, 213, 0), (255, 201, 1), (255, 190, 0), (255, 180, 0), (255, 173, 0),
    (255, 162, 1), (255, 153, 0), (254, 138, 2), (253, 123, 1), (255, 107, 4), (255, 92, 1), (251, 69, 3), (246, 48, 0),
    (243, 29, 5), (235, 12, 6), (224, 9, 25), (206, 5, 39), (194, 2, 51), (200, 0, 94), (215, 1, 145), (235, 0, 196),
    (253, 0, 245), (255, 0, 253), (255, 0, 255)]
_BG = [(148, 201, 255), (255, 255, 222), (179, 179, 153), (104, 141, 179), (0, 0, 0), (255, 255, 255), (90, 90, 78)]


def _bar_dbz() -> np.ndarray:
    """Çubuğun her örnek noktasının dBZ değeri (örnekler y=614'ten y=382'ye 4 piksel arayla)."""
    frac = (616 - (614 - 4 * np.arange(len(_BAR)))) / 240.0 * (len(_EDGES) - 1)
    return np.interp(frac, np.arange(len(_EDGES)), _EDGES)


_PAL = np.array(_BAR + _BG, dtype=float)
_PAL_DBZ = np.concatenate([_bar_dbz(), np.full(len(_BG), np.nan)])
# 5 bit/kanal arama tablosu: piksel başına mesafe hesabından çok daha hızlı
_g = (np.arange(32) * 8 + 4).astype(float)
_cube = np.stack(np.meshgrid(_g, _g, _g, indexing="ij"), axis=-1).reshape(-1, 3)
_d = np.sqrt(((_cube[:, None, :] - _PAL[None]) ** 2).sum(-1))
_near = _d.argmin(1)
_LUT = np.where((_d.min(1) < 55) & (_near < len(_BAR)), _PAL_DBZ[_near], np.nan).reshape(32, 32, 32)
_dark = (_cube.max(1) < 70).reshape(32, 32, 32)      # siyah çizgi ve yazılar

_yy, _xx = np.mgrid[0:SIZE, 0:SIZE]
_dx = (_xx - 360) * KM_PER_PX
_dy = (360 - _yy) * KM_PER_PX
RANGE = np.hypot(_dx, _dy)
AZ = np.mod(np.rad2deg(np.arctan2(_dx, _dy)), 360.0)
IN_RANGE = RANGE <= 368


@dataclass
class Frame:
    time: datetime               # UTC
    dbz: np.ndarray              # [720, 720], yankı yoksa 0


def to_xy(lat: float, lon: float) -> tuple[float, float]:
    """Enlem/boylam → piksel (x, y), azimutal eşit uzaklık."""
    p0, p, dl = math.radians(LAT0), math.radians(lat), math.radians(lon - LON0)
    c = math.acos(min(1.0, math.sin(p0) * math.sin(p) + math.cos(p0) * math.cos(p) * math.cos(dl)))
    k = 6371.0 * (c / math.sin(c) if c > 1e-9 else 1.0)
    x = k * math.cos(p) * math.sin(dl)
    y = k * (math.cos(p0) * math.sin(p) - math.sin(p0) * math.cos(p) * math.cos(dl))
    return 360 + x / KM_PER_PX, 360 - y / KM_PER_PX


def decode(rgb: np.ndarray) -> np.ndarray:
    """[720, 880, 3] uint8 → temizlenmemiş dBZ alanı (yankı yoksa 0)."""
    q = rgb[:SIZE, :SIZE] >> 3
    v = _LUT[q[..., 0], q[..., 1], q[..., 2]]
    z = np.nan_to_num(v)
    # Kıyı çizgisi, halka ve şehir adlarının altındaki yankıyı komşulardan doldur
    dark = _dark[q[..., 0], q[..., 1], q[..., 2]]
    m = (z > 0).astype(np.float32)
    cov = ndi.uniform_filter(m, 5)
    mean = ndi.uniform_filter(z.astype(np.float32), 5) / np.maximum(cov, 1e-6)
    z = np.where(dark & (cov >= 0.4), mean, z)
    z[~IN_RANGE] = 0
    z[655:, :45] = 0                                  # kurum amblemi
    return z.astype(np.float32)


def interference(stack: np.ndarray) -> np.ndarray:
    """Radyal parazit (dar açıda, yüzlerce km uzanan, karelerde kalıcı çizgi) maskesi."""
    n_az = 180
    band = (RANGE > 60) & IN_RANGE
    az_bin = (AZ / (360 / n_az)).astype(int) % n_az
    r_bin = np.clip(((RANGE - 60) / 20).astype(int), 0, 15)
    key = (az_bin * 16 + r_bin)[band]
    cnt = np.bincount(key, minlength=n_az * 16).reshape(n_az, 16)
    hits = np.zeros((len(stack), n_az))
    for i, z in enumerate(stack):
        e = np.bincount(key, weights=(z[band] > 0), minlength=n_az * 16).reshape(n_az, 16) / np.maximum(cnt, 1)
        cov = (e > 0.06).mean(1)                      # menzil dilimlerinin kaçında yankı var
        side = np.stack([np.roll(cov, s) for s in (-6, -5, -4, 4, 5, 6)])
        hits[i] = (cov >= 0.55) & (np.median(side, 0) < 0.55 * cov)
    bad = hits.mean(0) >= 0.5
    bad = bad | np.roll(bad, 1) | np.roll(bad, -1) if bad.any() else bad
    return bad[az_bin] & (RANGE > 40)


def clean(stack: np.ndarray) -> np.ndarray:
    bad = interference(stack)
    out = []
    for z in stack:
        z = np.where(bad, 0, z)
        m = z > 0
        dens = ndi.uniform_filter(m.astype(np.float32), 5)
        m &= dens >= 0.36                              # tek tük benekler
        lab, n = ndi.label(m, structure=np.ones((3, 3)))
        if n:
            size = np.bincount(lab.ravel())
            m &= size[lab] >= 12
        out.append(np.where(m, z, 0))
    return np.stack(out)


def _frame_times(modified: list[datetime]) -> list[datetime]:
    """Kare zamanı: dosya, taramadan ≈5 dakika sonra yayınlanır; taramalar 6 dakikanın katlarındadır."""
    last = max(modified) - timedelta(minutes=3)
    last = last.replace(second=0, microsecond=0)
    last -= timedelta(minutes=last.minute % STEP_MIN)
    return [last - timedelta(minutes=STEP_MIN * (N_FRAMES - 1 - i)) for i in range(N_FRAMES)]


def _get(i: int, kod: str = "ist", urun: str = "ppi") -> tuple[bytes, datetime]:
    err: Exception | None = None
    for _ in range(3):
        try:
            r = httpx.get(URL.format(i=i, kod=kod, urun=urun), timeout=30, headers={"User-Agent": net._UA})
            r.raise_for_status()
            if not r.headers.get("content-type", "").startswith("image"):
                raise ValueError("görüntü değil")
            return r.content, parsedate_to_datetime(r.headers["last-modified"])
        except Exception as e:  # noqa: BLE001
            err = e
    raise FetchError(f"www.mgm.gov.tr radar karesi {kod}{urun}{i}: {type(err).__name__}")


def load(now: datetime | None = None, kod: str = "ist") -> list[Frame]:
    """Son 15 kareyi (≈84 dakika) temizlenmiş dBZ alanı olarak döner; radar bayatsa hata verir."""
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda i: _get(i, kod), range(1, N_FRAMES + 1)))
    times = _frame_times([m for _, m in got])
    now = now or simdi()
    age = (now - times[-1]).total_seconds() / 60
    if age > MAX_AGE_MIN:
        raise FetchError(f"MGM radarı güncel değil (son kare {age:.0f} dakika önce)")
    if age < -STEP_MIN:
        raise FetchError(f"MGM radarının saati ileride ({-age:.0f} dakika)")
    ayni = sum(a[0] == b[0] for a, b in zip(got, got[1:]))
    if ayni > 2:                                       # yinelenen kareler hareketi durmuş gösterir, kare saatleri de tutmaz
        raise FetchError(f"MGM radarı aynı kareyi yineliyor ({ayni} kez)")
    raw = np.stack([decode(np.asarray(Image.open(io.BytesIO(b)).convert("RGB"))) for b, _ in got])
    return [Frame(t, z) for t, z in zip(times, clean(raw))]


# ---------------------------------------------------------------------------
# İkinci radar (Balıkesir) ve bulut tepesi (MAX ürünü)

BLK = (39.74, 27.62)                 # Balıkesir radarı: kıyı çizgisi İstanbul görüntüsüyle %99 örtüşecek biçimde bulundu


BRS = (40.54, 29.898)                # Bursa radarı: aynı yolla, %99,8 örtüşme


@lru_cache
def _izgara(yer: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """İstanbul ızgarasının her pikseli, `yer`deki radarın görüntüsünde nereye düşer (y, x)"""
    p0, dx, dy = math.radians(LAT0), _dx / 6371.0, _dy / 6371.0
    c = np.hypot(dx, dy) + 1e-12
    la = np.arcsin(np.cos(c) * math.sin(p0) + dy * np.sin(c) * math.cos(p0) / c)
    lo = math.radians(LON0) + np.arctan2(dx * np.sin(c), c * math.cos(p0) * np.cos(c) - dy * math.sin(p0) * np.sin(c))
    q0, dl = math.radians(yer[0]), lo - math.radians(yer[1])
    c = np.arccos(np.clip(math.sin(q0) * np.sin(la) + math.cos(q0) * np.cos(la) * np.cos(dl), -1, 1)) + 1e-12
    k = 6371.0 * c / np.sin(c)
    return (360 - k * (math.cos(q0) * np.sin(la) - math.sin(q0) * np.cos(la) * np.cos(dl)) / KM_PER_PX,
            360 + k * np.cos(la) * np.sin(dl) / KM_PER_PX)


def birlestir(ist: list[Frame], blk: list[Frame]) -> int:
    """Balıkesir'e daha yakın yerlerde iki radarın güçlü olanını kullanır (uzakta ışın yerden yükselir, alçak yağışı kaçırır). → eşleşen kare sayısı"""
    y, x = _izgara(BLK)
    uzak = np.hypot(x - 360, y - 360) * KM_PER_PX
    yakin, n = uzak < RANGE, 0
    for f in ist:
        g = min(blk, key=lambda b: abs((b.time - f.time).total_seconds()))
        if abs((g.time - f.time).total_seconds()) > STEP_MIN * 60:
            continue
        z = ndi.map_coordinates(g.dbz, [y, x], order=0, mode="constant", cval=0.0)
        f.dbz = np.where(yakin, np.maximum(f.dbz, z), f.dbz).astype(np.float32)
        n += 1
    return n


PANEL, HARITA, KM_MAX = 60, 660, 500.0 / 660           # MAX görüntüsü: üstte ve sağda 60 piksellik düşey kesit, 250 km menzil
KM_DUSEY = 5.1 / 20                                    # kesitte 20 piksel = 5,1 km


UST = {"ist": (LAT0, LON0), "blk": BLK, "brs": BRS}
UST_ESIK, UST_BOY = 7.0, 60                            # dBZ; bundan zayıfı ve küçüğü (piksel) çoğunlukla yer yankısı


def ust_coz(rgb: np.ndarray, yer: tuple[float, float]) -> np.ndarray:
    """MAX görüntüsünün harita kısmı → İstanbul ızgarasında, her noktanın bütün yüksekliklerdeki en güçlü yankısı (dBZ); 250 km dışında 0"""
    q = rgb[PANEL:PANEL + HARITA, :HARITA] >> 3
    z = np.nan_to_num(_LUT[q[..., 0], q[..., 1], q[..., 2]]).astype(np.float32)
    cov = ndi.uniform_filter((z > 0).astype(np.float32), 5)
    z = np.where(_dark[q[..., 0], q[..., 1], q[..., 2]] & (cov >= 0.4), ndi.uniform_filter(z, 5) / np.maximum(cov, 1e-6), z)
    y, x = _izgara(yer)
    o = KM_PER_PX / KM_MAX
    z = ndi.map_coordinates(z, [(y - 360) * o + HARITA / 2, (x - 360) * o + HARITA / 2], order=0, mode="constant", cval=0.0)
    return np.where(np.hypot(y - 360, x - 360) * KM_PER_PX <= 248, z, 0)


def _boylu(m: np.ndarray) -> np.ndarray:
    lab, n = ndi.label(m, np.ones((3, 3)))
    return m & (np.bincount(lab.ravel())[lab] >= UST_BOY) if n else m


def ust_maske(ust: np.ndarray, yer: np.ndarray) -> np.ndarray:
    """Yukarıda yankı olup alçak taramada (5 km çevresinde bile) olmayan yerler. Pay: iki görüntü birkaç dakika arayla alınır."""
    return _boylu((ust > 0) & ~ndi.maximum_filter(yer > 0, 11))


def yukari(frames: list[Frame]) -> tuple[np.ndarray, list[str]]:
    """[15, y, x] bütün yüksekliklerdeki en güçlü yankı (dBZ; alçak tarama dahil) ve okunabilen radarlar. `frames`: `load`un döndürdüğü 15 kare."""
    Z = np.stack([np.zeros((SIZE, SIZE), np.float32)] * N_FRAMES)
    acik = []
    for kod, yer in UST.items():
        try:
            with ThreadPoolExecutor(8) as ex:
                got = list(ex.map(lambda i: _get(i + 1, kod, "max"), range(N_FRAMES)))
                if abs((_frame_times([m for _, m in got])[-1] - frames[-1].time).total_seconds()) > 15 * 60:
                    continue                           # bu radar bayat: eski yağışı şimdi varmış gibi gösterir
                R = list(ex.map(lambda g: ust_coz(np.asarray(Image.open(io.BytesIO(g[0])).convert("RGB")), yer), got))
        except (FetchError, OSError, ValueError, IndexError):
            continue
        Z = np.maximum(Z, np.stack(R))
        acik.append(kod)
    if not acik:
        raise FetchError("MGM radarının yükseklik görüntüleri alınamadı")

    def temiz(i):
        z = ndi.median_filter(Z[i], 3)
        return np.maximum(np.where(_boylu(z >= UST_ESIK), z, 0), frames[i].dbz)
    with ThreadPoolExecutor(4) as ex:
        return np.stack(list(ex.map(temiz, range(N_FRAMES)))).astype(np.float32), acik


def tepe_coz(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """MAX görüntüsü → (her sütunun, her satırın yankı tepesi km; yankı yoksa 0). Tepe: en az 10 dBZ, yerden kesintisiz yükselen kısım."""
    q = rgb >> 3
    z = np.nan_to_num(_LUT[q[..., 0], q[..., 1], q[..., 2]])

    def tepe(p):                                       # p: [konum, yükseklik] (0 = yer)
        out = np.zeros(len(p))
        for i, s in enumerate(p >= 10):
            k = np.flatnonzero(s)
            if len(k) < 2:
                continue
            kop = np.flatnonzero(np.diff(k) > 3)       # kesit çizgisi 1–2 piksel boşluk bırakır; daha büyüğü ayrı, gürültü olabilir
            out[i] = (k[kop[0]] if len(kop) else k[-1]) + 1
        return ndi.median_filter(out, 5) * KM_DUSEY
    return tepe(z[:PANEL, :HARITA][::-1].T), tepe(z[PANEL:PANEL + HARITA, HARITA:HARITA + PANEL])


def bulut_tepesi(son: Frame, x: float, y: float, yaricap: float = 25.0) -> float | None:
    """(x, y) çevresindeki yağışın bulut tepesi, km (üst sınır tahmini): doğu–batı ve kuzey–güney kesitlerinin küçüğü. Yankı yoksa None."""
    b, _ = _get(N_FRAMES, urun="max")
    tx, ty = tepe_coz(np.asarray(Image.open(io.BytesIO(b)).convert("RGB")))
    m = (np.hypot(_xx - x, _yy - y) * KM_PER_PX <= yaricap) & (son.dbz >= 10) & (RANGE < 240)
    if m.sum() < 15:
        return None
    o = KM_PER_PX / KM_MAX
    i = np.clip(((_xx[m] - 360) * o + HARITA / 2).astype(int), 0, HARITA - 1)
    j = np.clip(((_yy[m] - 360) * o + HARITA / 2).astype(int), 0, HARITA - 1)
    h = np.minimum(tx[i], ty[j])
    h = h[h > 0]
    return round(float(np.percentile(h, 75)), 1) if len(h) >= 10 else None
