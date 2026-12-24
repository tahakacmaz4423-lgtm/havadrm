"""Radar yorumlama ve kısa vadeli simülasyon (nowcast, 0–3 saat).

1) Hareket: ardışık kareler (12 dk arayla) pencere pencere çapraz korelasyonla eşlenir (TREC yöntemi);
   yankı yoksa modelin 700 hPa rüzgarı kullanılır.
2) Taşıma: son alan, hareket vektörüyle geriye izlenerek ileri taşınır (yarı-Lagrangian).
3) Olasılık: taşınan alan, yerinde kalan alan ve yağışın son yarım saatteki büyümesi/sönmesi birlikte tartılır.
   Ağırlıklar MGM'nin yağış gören radarlarında gerçekleşenle kalibre edildi (araclar/radar_sinav.py → data/radar_model.json).
4) Kareler: haritada çizilen alan. Yağış taşınırken küçük parçalar zamanla değişir, büyük kütle korunur (`kareler`; sınavı araclar/radar_cizim.py).
5) Doğrulama: aynı yöntem 30 ve 60 dakika önceki karelerle çalıştırılıp son kareyle karşılaştırılır.
Hiç yankı olmayan yerde yeni doğacak yağışı göremez.
"""
from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import fft, ndimage as ndi
from scipy.signal import fftconvolve
from scipy.special import ndtri

from ..sources.mgm_radar import IN_RANGE, KM_PER_PX, SIZE, STEP_MIN, Frame, to_xy
from ..sources.hourly import local
from .thermo import compass_tr, compass_uzun

LEADS = list(range(10, 181, 10))   # dakika
SINANAN = 120                      # dakika; ötesi gözlemle sınanmadı (araclar/radar_sinav.py): saat söylenmez
RAIN_MIN = 0.1                     # mm/sa
ESIK = 0.4                         # bu olasılığın üstü yağış sayılır; süre uzayıp olasılıklar düştükçe EN_AZ'a kadar iner
EN_AZ = 0.25
YOL = Path(__file__).resolve().parents[1] / "data/radar_model.json"
_YY, _XX = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)


def rain_rate(dbz: np.ndarray, snow: bool = False) -> np.ndarray:
    """dBZ → mm/saat (su eşdeğeri). Yağmur: Z=200R^1.6 (Marshall–Palmer); kar: Z=1780R^2.21 (Sekhon–Srivastava)."""
    z = np.power(10.0, np.asarray(dbz, dtype=float) / 10.0)
    r = (z / 1780.0) ** (1 / 2.21) if snow else (z / 200.0) ** (1 / 1.6)
    return np.where(np.asarray(dbz) > 0, r, 0.0)


# ---------------------------------------------------------------------------
# Hareket alanı

def _match(a: np.ndarray, b: np.ndarray, cy: int, cx: int, half: int, reach: int):
    """a içindeki pencerenin b'deki en iyi yer değiştirmesi (dy, dx, korelasyon)."""
    y0, x0 = max(0, cy - half), max(0, cx - half)
    t = a[y0:cy + half, x0:cx + half]
    if (t > 0).sum() < 60:
        return None
    pad = np.pad(b, reach)
    s = pad[y0:y0 + t.shape[0] + 2 * reach, x0:x0 + t.shape[1] + 2 * reach]
    num = fftconvolve(s, t[::-1, ::-1], mode="valid")
    en = fftconvolve(s * s, np.ones_like(t), mode="valid")
    c = num / np.sqrt(np.maximum(en, 1e-3) * (t * t).sum())
    k = np.unravel_index(np.argmax(c), c.shape)
    return k[0] - reach, k[1] - reach, float(c[k])


PENCERE, ADIM = 60, 60             # eşleme penceresinin yarısı ve aralığı, piksel (≈ km)
KOMSU, KOPUK = 150, 30             # bu yakınlıktaki ölçümlerin ortancasından bu kadar (km/sa) sapan eşleşme hatalı sayılır
YAYILIM = 60.0                     # hareketin çevreye yayıldığı uzaklık, piksel


def motion(stack: np.ndarray, steer: tuple[float, float] | None = None) -> dict:
    """Hareket alanı: u (doğu +), v (kuzey +), km/saat. stack: [kare, y, x] dBZ, 6 dakika arayla.

    Hatalı eşleşme komşularına bakılarak ayıklanır. Bütün haritanın ortancasına bakmak, büyük ve yavaş bir kütlenin yanındaki
    hızlı bandı hata sayıp atıyordu (24 Aralık 2026: bant 80 km/sa giderken 25 km/sa taşındı, ucu bir saatte 49 km geride kaldı)."""
    f = [ndi.gaussian_filter(np.where(IN_RANGE, z, 0), 2.0) for z in stack]
    lag = 2
    reach = int(140 * (lag * STEP_MIN / 60) / KM_PER_PX)     # en çok 140 km/sa
    k = KM_PER_PX / (lag * STEP_MIN / 60)
    is_ = [(i, cy, cx) for i in range(max(lag, len(f) - 5), len(f)) for cy in range(60, SIZE, ADIM) for cx in range(60, SIZE, ADIM)]
    with ThreadPoolExecutor(4) as ex:
        M = list(ex.map(lambda a: _match(f[a[0] - lag], f[a[0]], a[1], a[2], PENCERE, reach), is_))
    L = np.array([(cy, cx, m[1] * k, -m[0] * k, m[2]) for (_, cy, cx), m in zip(is_, M) if m and m[2] >= 0.6 and max(abs(m[0]), abs(m[1])) < reach])
    if len(L) >= 4:
        P, V, W = L[:, :2], L[:, 2:4], L[:, 4] ** 2
        yakin = np.hypot(P[:, None, 0] - P[:, 0], P[:, None, 1] - P[:, 1]) <= KOMSU
        ok = np.hypot(*(V - np.array([np.median(V[q], axis=0) for q in yakin])).T) <= KOPUK
        P, V, W = P[ok], V[ok], W[ok]
        if len(V) >= 3:
            g = np.arange(0, SIZE + 1, 45, dtype=float)
            gy, gx = np.meshgrid(g, g, indexing="ij")
            d2 = (gy[..., None] - P[:, 0]) ** 2 + (gx[..., None] - P[:, 1]) ** 2
            w = W * np.exp(-d2 / (2 * YAYILIM ** 2)) + 0.002 * W   # yankıdan uzakta genel ortalamaya yaklaş
            u, v = ((w * V[:, j]).sum(-1) / w.sum(-1) for j in (0, 1))
            co = [_YY / 45.0, _XX / 45.0]
            return {"u": ndi.map_coordinates(u, co, order=1), "v": ndi.map_coordinates(v, co, order=1),
                    "source": "radar", "n": int(len(V))}
    if steer is not None:
        return {"u": np.full((SIZE, SIZE), steer[0]), "v": np.full((SIZE, SIZE), steer[1]),
                "source": "model 700 hPa rüzgarı", "n": 0}
    return {"u": np.zeros((SIZE, SIZE)), "v": np.zeros((SIZE, SIZE)), "source": "yok", "n": 0}


def yollar(mv: dict, leads) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """{dakika: her piksele o kadar süre sonra varacak havanın şu anki yeri (y, x)}; bir sonraki süre, öncekinin yolundan sürer"""
    y, x, once, out = _YY.copy(), _XX.copy(), 0.0, {}
    for m in sorted(leads):
        n = max(1, int(round((m - once) / 20)))
        dt = (m - once) / 60 / n / KM_PER_PX
        for _ in range(n):
            u, v = (ndi.map_coordinates(mv[k], [y, x], order=1, mode="nearest") for k in "uv")
            x, y = (x - u * dt).astype(np.float32), (y + v * dt).astype(np.float32)
        out[m], once = (y, x), m
    return out


def advect(field: np.ndarray, mv: dict, minutes: float, yol=None) -> np.ndarray:
    """Alanı hareketle `minutes` dakika ileri taşır (yarı-Lagrangian, sabit hareket alanı)."""
    return ndi.map_coordinates(field, yollar(mv, [minutes])[minutes] if yol is None else yol, order=1, mode="constant", cval=0.0)


# ---------------------------------------------------------------------------
# Olasılık: taşınan alan + yerinde kalma + büyüme/sönme, yağış gören MGM radarlarında kalibre edilmiş (araclar/radar_sinav.py)

def kesir(r: np.ndarray, yaricap: float, oran: bool = True) -> np.ndarray:
    """Her pikselin `yaricap` km çevresinde yağışlı alan payı (oran=False: ortalama şiddet)"""
    f = (r >= RAIN_MIN).astype(np.float32) if oran else np.asarray(r, np.float32)
    n = max(1, int(round(yaricap / KM_PER_PX)))
    return ndi.gaussian_filter(f, n * 0.5, truncate=2.0) if n < 3 else ndi.uniform_filter(ndi.uniform_filter(f, n), n)


def buyume(stack: np.ndarray, mv: dict, geri: int = 4) -> np.ndarray:
    """Yağış alanı hareketle birlikte izlenince büyüyor mu (+) sönüyor mu (−): 40 km çevrede yağışlı payın yarım saatlik farkı"""
    once = advect(rain_rate(stack[-1 - geri]), mv, geri * STEP_MIN)
    a, b = kesir(once, 40), kesir(rain_rate(stack[-1]), 40)
    return (b - a) / np.maximum(a + b, 0.05)


def ozellik(stack: np.ndarray, mv: dict, m: int, g: np.ndarray | None = None, yol=None) -> list[np.ndarray]:
    """[taşınan dar çevre, taşınan geniş çevre, yerinde dar, yerinde geniş, büyüme] alanları"""
    r = rain_rate(stack[-1])
    t = advect(r, mv, m, yol)
    g = buyume(stack, mv) if g is None else g
    genis = 8 + m / 4
    return [kesir(t, 3 + m / 20), kesir(t, genis), kesir(r, 3), kesir(r, genis), advect(g, mv, m, yol)]


def sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def logitler(X: np.ndarray) -> np.ndarray:
    """[…, 5] özellik → tasarım matrisi"""
    l = lambda p: np.log((p + 0.02) / (1.02 - p))
    a, b, c, d, g = (X[..., i] for i in range(5))
    return np.stack([np.ones_like(a), l(a), l(b), l(c), l(d), g, g * b], -1)


def lojistik(X: np.ndarray, y: np.ndarray, lam: float = 3.0) -> np.ndarray:
    w, R = np.zeros(X.shape[1]), lam * np.eye(X.shape[1])
    R[0, 0] = 1e-6
    for _ in range(25):
        p = sig(X @ w)
        d = np.linalg.solve((X * (p * (1 - p) + 1e-9)[:, None]).T @ X + R, X.T @ (y - p) - R @ w)
        w += d
        if np.abs(d).max() < 1e-6:
            break
    return w


@lru_cache
def model() -> dict:
    return json.loads(YOL.read_text())


def agirlik(m: float) -> np.ndarray:
    """m dakika sonrası için ağırlıklar; sınanan süreler arasında doğrusal geçiş, son süreden sonra sonuncusu"""
    w = {int(k): np.array(v) for k, v in model()["w"].items()}
    k = sorted(w)
    return np.array([np.interp(m, k, [w[i][j] for i in k]) for j in range(len(w[k[0]]))])


def beceri(m: float) -> float:
    """Simülasyonun m dakika sonrası için ölçülmüş becerisi (0–1); 0. dakika gözlem, sınanan sürelerin ötesinde süreyle ters orantılı azalır"""
    T = {0: 0.9} | {int(k): v[2] for k, v in model()["sinama"].items()}
    k = sorted(T)
    return float(np.interp(m, k, [T[i] for i in k])) * min(1.0, k[-1] / max(m, 1))


def simulate(stack: np.ndarray, mv: dict, leads: list[int] = LEADS) -> tuple[dict[int, np.ndarray], dict[int, np.ndarray]]:
    """({dakika: yağış şiddeti mm/sa}, {dakika: 3 km çevrede yağış olasılığı}). Şiddet yalnız yağış beklenen yerde sıfırdan büyüktür.

    Süre uzadıkça olasılıklar yağış dineceği için değil, yeri belirsizleştiği için düşer. Eşik sabit kalsa yağış haritadan silinirdi;
    bu yüzden taşınan yağışın alanını koruyacak kadar, en çok EN_AZ'a kadar indirilir."""
    r = np.minimum(rain_rate(stack[-1]), 100.0)
    g = buyume(stack, mv)
    orta = float(np.median(r[r >= RAIN_MIN])) if (r >= RAIN_MIN).any() else 0.0
    Y, var = yollar(mv, leads), (r >= RAIN_MIN).astype(np.float32)

    def an(m):
        X = ozellik(stack, mv, m, g, Y[m])
        p = sig(logitler(np.stack(X, -1)) @ agirlik(m))
        p = np.where(np.maximum(X[1], X[3]) > 0, p, 0.0)          # çevrede hiç yankı yoksa radarın söyleyeceği yok
        genis = 8 + m / 4
        t = advect(r, mv, m, Y[m])
        pay = kesir(t, 3 + m / 20) + 0.15 * kesir(t, genis) + 0.02
        siddet = (kesir(t, 3 + m / 20, False) + 0.15 * kesir(t, genis, False) + 0.02 * orta) / pay
        s = np.where(p >= esik(p, _yagisli(advect(var, mv, m, Y[m]))), np.maximum(siddet, RAIN_MIN), 0.0)
        return s.astype(np.float32), p.astype(np.float32)
    with ThreadPoolExecutor(4) as ex:
        C = dict(zip(leads, ex.map(an, leads)))
    S, P = ({m: c[i] for m, c in C.items()} for i in (0, 1))
    return S, P


def _yagisli(t: np.ndarray) -> int:
    """Taşınan var/yok alanının menzil içinde kapladığı piksel sayısı (ara değerler toplanır: ince parçalar kaybolmaz)"""
    return int(round(float(t[IN_RANGE].sum())))


def esik(p: np.ndarray, alan: int) -> float:
    """Yağışlı alanı `alan` piksel yapan olasılık, EN_AZ ile ESIK arasında"""
    if alan <= 0:
        return ESIK
    q = p[IN_RANGE]
    return float(np.clip(np.partition(q, -min(alan, q.size))[-min(alan, q.size)], EN_AZ, ESIK))


# ---------------------------------------------------------------------------
# Haritada çizilen kareler

_BOY = (2, 4, 8, 16, 32, 64)                     # bantları ayıran Gauss genişlikleri, piksel (≈ km)
_ORTA = (1.5, 3, 6, 12, 24, 48)                  # her bandın tipik boyu
_YENI = (0.5, 0.8, 1, 1, 1, 1)                   # yeni dokunun bantlardaki payı: en incede az, yoksa benek benek görünür
_YER = 0.9                                      # kuvvetli yağışın yerinde beklenen şiddetin payı (araclar/radar_cizim.py)
_OMUR = 60.0                                     # 4 km'lik parçanın ömrü, dakika; boyla birlikte uzar


@lru_cache
def _suzgec() -> tuple[np.ndarray, ...]:
    f2 = (np.fft.fftfreq(SIZE)[:, None] ** 2 + np.fft.rfftfreq(SIZE)[None] ** 2).astype(np.float32)
    g = [np.ones_like(f2)] + [np.exp(-2 * np.pi ** 2 * f2 * b * b) for b in _BOY]
    return tuple(a - b for a, b in zip(g, g[1:]))


def _bantlar(x: np.ndarray, olcekle: bool = False) -> list[np.ndarray]:
    """Alanı boylarına göre altı banda ayırır (olcekle: her bandın değişintisi 1)"""
    F = fft.rfft2(x.astype(np.float32), workers=2)
    L = [fft.irfft2(F * b, s=x.shape, workers=2) for b in _suzgec()]
    return [l / l.std() for l in L] if olcekle else L


def kareler(stack: np.ndarray, mv: dict, P: dict[int, np.ndarray], tohum: int = 0, E: dict[int, np.ndarray] | None = None) -> dict[int, np.ndarray]:
    """{dakika: haritada çizilecek yağış şiddeti, mm/sa}.

    Son görüntü boylarına göre bantlara ayrılır ve taşınır. Her bant kendi ömrüyle yerini aynı bölgenin dokusunu taşıyan yeni parçalara
    bırakır (küçükler dakikalar, büyükler saatler içinde). Yağışlı alanın büyüklüğü taşınan yağışınki, yeri olasılığın en yüksek olduğu yer,
    şiddet dağılımı son görüntününkidir. Küçük parçaların yeri temsilidir; sayılar bu karelerden değil P'den okunur."""
    r = np.minimum(rain_rate(stack[-1]), 100.0).astype(np.float32)
    var = r >= RAIN_MIN
    siddet = np.sort(r[var & IN_RANGE])
    if not len(siddet):
        return {m: np.zeros_like(r) for m in P}
    rng = np.random.default_rng(tohum)
    L = _bantlar(np.where(var, 10 * np.log10(np.maximum(r, RAIN_MIN)), -15.0))
    std = [np.sqrt(np.maximum(ndi.gaussian_filter(l * l, 3 * s, truncate=2.0), 0)) for l, s in zip(L, _ORTA)]
    omur = [_OMUR * (s / 4) ** 0.8 for s in _ORTA]
    G, once, out, Y = _bantlar(rng.standard_normal(r.shape), True), 0, {}, yollar(mv, P)
    for m in sorted(P):
        yeni = _bantlar(rng.standard_normal(r.shape), True)
        alan, d2 = np.zeros_like(r), np.ones_like(r)
        for j, (l, s, t, k) in enumerate(zip(L, std, omur, _YENI)):
            a = math.exp(-(m - once) / (1.5 * t))                 # yeni doku da kareden kareye sürer
            G[j] = a * G[j] + math.sqrt(1 - a * a) * yeni[j]
            q = math.exp(-m / t)
            e = k * math.sqrt(1 - q * q)
            alan += q * l + e * s * G[j]
            d2 += (q * q + e * e) * s * s
        once = m
        yol = Y[m]
        T = [ndi.map_coordinates(a, yol, order=1, mode="nearest") for a in (alan, alan / np.sqrt(d2))]
        p = P[m]
        gorulen = (yol[0] >= 0) & (yol[0] <= SIZE - 1) & (yol[1] >= 0) & (yol[1] <= SIZE - 1)   # haritanın dışından gelen havada ne var bilinmiyor
        puan = np.where((p > 0.02) & IN_RANGE & gorulen, m / (m + 15) * ndtri(np.clip(p, 1e-4, 1 - 1e-4)) + T[1], -99.0)
        n = min(int(1.08 * _yagisli(ndi.map_coordinates(var.astype(np.float32), yol, order=1, mode="constant"))), int((puan > -99).sum()))      # %8: aşağıda atılan beneklerin karşılığı
        f = np.zeros_like(r)
        if n:
            w = puan >= np.partition(puan.ravel(), -n)[-n]
            w &= ndi.uniform_filter(w.astype(np.float32), 5) >= 0.3                 # gözlemdeki gibi tek tük benekler atılır
            i = np.flatnonzero(w)
            sira = lambda a: np.argsort(np.argsort(a.ravel()[i])) / len(i)
            k = sira(T[0] + 3 * m / (m + 60) * puan)
            if E is not None:                                                        # kuvvetli yağışın yeri: beklenen şiddet; doku yalnız pay katar
                k = _YER * sira(E[m]) + (1 - _YER) * k
            i = i[np.argsort(k)]
            f.ravel()[i] = siddet[np.arange(len(i)) * len(siddet) // max(len(i), 1)]
        out[m] = f
    return out


# ---------------------------------------------------------------------------
# Nokta değerleri ve doğrulama

def at_point(rate: np.ndarray, x: float, y: float, radius: float) -> tuple[float, float]:
    """(ortalama mm/sa, yağış olasılığı): yarıçap (piksel) içindeki komşuluktan."""
    r = int(math.ceil(radius))
    iy, ix = int(round(y)), int(round(x))
    w = rate[max(0, iy - r):iy + r + 1, max(0, ix - r):ix + r + 1]
    yy, xx = np.mgrid[max(0, iy - r):iy - r + w.shape[0] if iy >= r else w.shape[0],
                      max(0, ix - r):ix - r + w.shape[1] if ix >= r else w.shape[1]]
    m = np.hypot(yy - y, xx - x) <= radius
    return float(w[m].mean()), float((w[m] >= RAIN_MIN).mean())


def csi(fc: np.ndarray, ob: np.ndarray, tol_px: int = 5) -> float | None:
    """Yağış var/yok başarısı (5 km toleranslı kritik başarı indeksi, 0–1). İkisi de kuruysa None; yalnız biri kuruysa puan sıfıra yakındır."""
    f, o = (fc >= RAIN_MIN) & IN_RANGE, (ob >= RAIN_MIN) & IN_RANGE
    if max(o.sum(), f.sum()) < 150:
        return None
    disk = np.hypot(*np.mgrid[-tol_px:tol_px + 1, -tol_px:tol_px + 1]) <= tol_px
    fd, od = ndi.binary_dilation(f, disk), ndi.binary_dilation(o, disk)
    hits, miss, fa = (o & fd).sum(), (o & ~fd).sum(), (f & ~od).sum()
    return float(hits / max(1, hits + miss + fa))


def hindcast(stack: np.ndarray, steer=None, hareket=motion) -> list[dict]:
    """30 ve 60 dakika önce yapılmış olsaydı simülasyon ne kadar tutardı? (hareketsiz varsayımla kıyaslı)"""
    ob = rain_rate(stack[-1])
    out = []
    for back in (30, 60):
        k = back // STEP_MIN
        past = stack[:-k]
        if len(past) < 5:
            continue
        mv = hareket(past, steer)
        s = csi((lambda E, P: kareler(past, mv, P, E=E))(*simulate(past, mv, [back]))[back], ob)
        p = csi(rain_rate(past[-1]), ob)
        if s is not None and p is not None:
            out.append({"lead": back, "csi": round(s, 2), "persistence": round(p, 2)})
    return out


def kutleler(e: np.ndarray, dist: np.ndarray, mv: dict, cx: float, cy: float) -> list[str]:
    """Belirgin biçimde farklı hareket eden iki büyük yağış kütlesi varsa her birinin yönü ve hızı; tek hız söylemek ikisi için de yanlış olurdu"""
    q = e & (dist <= 300)
    lab, _ = ndi.label(ndi.binary_dilation(q, iterations=4))
    lab = np.where(q, lab, 0)
    boy = np.bincount(lab.ravel())
    boy[0] = 0
    L = []
    for b in np.argsort(-boy)[:3]:
        if boy[b] >= 2500:
            m = lab == b
            k = np.unravel_index(np.argmin(np.where(m, dist, 1e9)), m.shape)
            y, x = np.nonzero(m)
            L.append((float(dist[k]), math.degrees(math.atan2(x.mean() - cx, cy - y.mean())) % 360, float(np.median(mv["u"][m])), float(np.median(mv["v"][m]))))
    if len(L) < 2 or max(math.hypot(a[2] - b[2], a[3] - b[3]) for a in L for b in L) < 25:
        return []
    out = []
    for _, brg, u, v in sorted(L):
        h = math.hypot(u, v)
        out.append(f"{compass_uzun(brg)} yönündeki " + (f"{compass_uzun(math.degrees(math.atan2(u, v)) % 360)} yönüne saatte yaklaşık {round(h / 5) * 5} km" if h >= 8 else "neredeyse yerinde duruyor"))
    return out


ULASMAZ = "Simülasyona göre önümüzdeki 2 saatte radardaki yağışlar İstanbul'a ulaşmaz."


def ilcelerle(lines: list[str], series: dict, adlar: dict[str, str]) -> list[str]:
    """`interpret` şehrin merkezine bakar; kenardaki bir ilçeye yağış geliyorsa "ulaşmaz" demek ilçe tablosuyla çelişirdi"""
    var = lambda r: r["m"] <= SINANAN and r["r"] >= RAIN_MIN and (r["y"] == 1 if r.get("y") is not None else r["p"] >= 0.3)
    L = [adlar[k].split(" / ")[0] for k, R in series.items() if k in adlar and any(map(var, R))]
    if not L:
        return lines
    ad = L[0] if len(L) == 1 else ", ".join(L[:-1]) + " ve " + L[-1] if len(L) <= 4 else f"{len(L)} ilçe noktası"
    yeni = f"Simülasyona göre önümüzdeki 2 saatte yağış şehrin merkezine ulaşmaz; yağış görünen {'yerler' if len(L) > 1 else 'yer'}: {ad}."
    return [yeni if s == ULASMAZ else s for s in lines]


def yukari_yorum(M: list[tuple[datetime, np.ndarray]], centre: tuple[float, float], yer: tuple[str, float, float]) -> list[str]:
    """Yalnız yukarıda görünen yağış: nerede, yaklaşıyor mu, ne demek. yer: (ad, enlem, boylam)"""
    m = M[-1][1]
    cx, cy = to_xy(*centre)
    d = np.hypot(_XX - cx, _YY - cy) * KM_PER_PX
    if not (m & (d <= 250)).any():
        return ["Şu an yalnız yukarıda kalan bir yağış görünmüyor."]
    fx, fy = to_xy(*yer[1:])
    ustunde, pay = bool((m & (np.hypot(_XX - fx, _YY - fy) * KM_PER_PX <= 4)).any()), m[d <= 40].mean()
    uzak = lambda a: float(d[a].min()) if a.any() else None
    L = []
    if ustunde:
        L.append(f"Şu an {yer[0]} üzerinde havada yağış var ama yere inmiyor görünüyor.")
    if pay >= 0.01:
        L.append(f"İstanbul çevresinin (40 km) %{100 * pay:.0f} kadarında havada yağış var ama yere inmiyor görünüyor.")
    elif not ustunde:
        k = np.unravel_index(np.argmin(np.where(m, d, 1e9)), m.shape)
        L.append(f"Yere inmeyen en yakın yağış {uzak(m):.0f} km uzakta, {compass_uzun(math.degrees(math.atan2(k[1] - cx, cy - k[0])) % 360)} yönünde.")
    if len(M) > 3 and not ustunde and pay < 0.01 and (eski := uzak(M[-4][1])) is not None and abs(eski - uzak(m)) >= 10:
        dk = round((M[-1][0] - M[-4][0]).total_seconds() / 60)
        L.append(f"{dk} dakika önce {eski:.0f} km uzaktaydı: " + ("yaklaşıyor." if eski > uzak(m) else "uzaklaşıyor."))
    return L + ["Bu yağış büyük olasılıkla alttaki kuru havada buharlaşıyor. Hava nemlenirse yere inebilir, ama tek başına kesin bir işaret değil."]


def interpret(frames: list[Frame], mv: dict, sim: dict[int, np.ndarray], checks: list[dict],
              centre: tuple[float, float], snow_now: bool = False) -> dict:
    """Radarın sözel yorumu: nerede yağış var, nereye gidiyor, İstanbul'a ne zaman ulaşır. sim: `simulate`nin olasılıktan gelen alanları;
    haritadaki temsilî kareler (`kareler`) burada kullanılmaz, yoksa varış saati rastgele dokuya bağlı olurdu."""
    last = frames[-1].dbz
    cx, cy = to_xy(*centre)
    dist = np.hypot(_XX - cx, _YY - cy) * KM_PER_PX
    e = last > 0
    near = e & (dist <= 40)
    a_now = float((e & (dist <= 150)).sum() * KM_PER_PX ** 2)
    a_old = float(((frames[-6].dbz > 0) & (dist <= 150)).sum() * KM_PER_PX ** 2)
    if e.any():                                                # yağışın kendi hızı, İstanbul'a yakın olan ağır basar
        w = np.exp(-(dist[e] - dist[e].min()) / 60)
        u, v = (float((w * mv[c][e]).sum() / w.sum()) for c in "uv")
    else:
        iy, ix = int(round(cy)), int(round(cx))
        u, v = float(mv["u"][iy, ix]), float(mv["v"][iy, ix])
    speed = math.hypot(u, v)
    toward = (math.degrees(math.atan2(u, v)) % 360) if speed > 3 else None
    lines = []
    if near.any():
        mx = float(last[near].max())
        lines.append(f"Şu anda İstanbul çevresinde (40 km) yağış var; alanın %{max(1, round(100 * near.sum() / (dist <= 40).sum()))} "
                     f"kadarını kaplıyor, en güçlü yeri {intensity(float(rain_rate(mx, snow_now)), snow_now)} ({mx:.0f} dBZ).")
    elif e.any():
        d = np.where(e, dist, 1e9)
        k = np.unravel_index(np.argmin(d), d.shape)
        brg = math.degrees(math.atan2(k[1] - cx, cy - k[0])) % 360
        lines.append(f"İstanbul çevresinde yağış yok. En yakın yağış {d[k]:.0f} km uzakta, {compass_uzun(brg)} yönünde.")
        lab, n = ndi.label(e, np.ones((3, 3)))                 # en yakın yağış küçük bir hücre olabilir; asıl kütle başka yöndeyse o da söylenir
        boy = np.bincount(lab.ravel())[1:]
        b = int(np.argmax(boy)) + 1
        if b != lab[k] and boy[b - 1] >= 5 * boy[lab[k] - 1]:
            d2 = np.where(lab == b, dist, 1e9)
            q = np.unravel_index(np.argmin(d2), d2.shape)
            b2 = math.degrees(math.atan2(q[1] - cx, cy - q[0])) % 360
            if abs((b2 - brg + 180) % 360 - 180) >= 45:
                lines.append(f"O küçük bir alan; asıl geniş yağış {compass_uzun(b2)} yönünde, {d2[q]:.0f} km uzakta.")
    else:
        lines.append("Radar menzilinde (370 km) yağış yok.")
    K = kutleler(e, dist, mv, cx, cy) if mv["source"] == "radar" else []
    if K:
        lines.append("Yağışlar farklı hızlarda ilerliyor: " + "; ".join(K) + ".")
    elif e.any() and toward is not None:
        lines.append(f"Yağış sistemleri {compass_uzun(toward + 180)} yönünden {compass_uzun(toward)} yönüne "
                     f"saatte yaklaşık {speed:.0f} km hızla ilerliyor"
                     + (" (radar izinden)." if mv["source"] == "radar" else " (radar izi yetersiz, model rüzgarından)."))
    elif e.any():
        lines.append("Yağış sistemleri belirgin biçimde ilerlemiyor.")
    disk = dist <= 25
    eta = next((m for m in sorted(sim) if (sim[m][disk] >= RAIN_MIN).mean() >= 0.15), None)
    wet_now = (rain_rate(last)[disk] >= RAIN_MIN).mean() >= 0.15
    if wet_now:
        end = next((m for m in sorted(sim) if (sim[m][disk] >= RAIN_MIN).mean() < 0.08), None)
        lines.append(f"Simülasyona göre yağış saat {_saat(frames[-1].time, end)} civarında İstanbul'dan uzaklaşır." if end and end <= SINANAN
                     else "Simülasyona göre yağış en az iki saat daha sürer." if end
                     else "Simülasyona göre yağış önümüzdeki 3 saat boyunca aralıklı sürer.")
    elif eta:
        what = "daha yaygın yağış" if near.any() else "yağış"
        lines.append(f"Simülasyona göre {what} saat {_saat(frames[-1].time, eta)} civarında İstanbul'a ulaşır." if eta <= SINANAN else
                     f"İki saatten sonra {what} İstanbul'a yaklaşabilir; bu kadar ilerisi sınanmadığı için saat vermiyorum.")
    elif e.any():
        lines.append(ULASMAZ)
    if a_old > 300 or a_now > 300:
        ch = (a_now - a_old) / max(a_old, 100)
        if abs(ch) >= 0.25:
            lines.append("150 km çevrede yağış alanı son yarım saatte " + (f"yaklaşık {1 + ch:.0f} katına çıktı: sistem güçleniyor." if ch >= 1.5 else
                         f"%{abs(ch) * 100:.0f} genişledi: sistem güçleniyor." if ch > 0 else f"%{abs(ch) * 100:.0f} daraldı: sistem zayıflıyor."))
    # Yağışın geleceği yön; uzaklık yalnız gerçekten gelecek bir yağış varsa söylenir
    up = None
    if toward is not None:
        up = {"bearing": (toward + 180) % 360, "dir": compass_tr((toward + 180) % 360), "km": round(speed * eta / 60) if eta and eta <= SINANAN and not wet_now else None}
    return {"lines": lines, "speed": round(speed), "toward": toward, "upstream": up, "eta": 0 if wet_now else eta,
            "motion_source": mv["source"], "checks": checks}


def intensity(r: float, kar: bool = False) -> str:
    """mm/sa (su eşdeğeri) → sözcük; karda aynı su çok daha fazla birikir, sınırlar düşüktür"""
    if kar:
        return "hafif" if r < 1 else "orta" if r < 2.5 else "kuvvetli" if r < 5 else "çok kuvvetli"
    return "çok hafif" if r < 0.5 else "hafif" if r < 2.5 else "orta" if r < 7.5 else "kuvvetli" if r < 25 else "çok kuvvetli"


def kar_siddeti(r: float) -> float:
    """Yağmur bağıntısıyla bulunan şiddetin kar bağıntısındaki karşılığı (aynı yankı, su eşdeğeri mm/sa)"""
    return (200.0 * r ** 1.6 / 1780.0) ** (1 / 2.21) if r > 0 else 0.0


def _cevre(rate: np.ndarray, x: float, y: float, km: float = 8.0) -> float:
    k, i, j = int(km / KM_PER_PX), int(round(y)), int(round(x))
    w = rate[max(0, i - k):i + k + 1, max(0, j - k):j + k + 1]
    return float(np.percentile(w, 90)) if w.size else 0.0


def district_series(points: list, frames: list[Frame], sim: dict[int, np.ndarray], P: dict[int, np.ndarray], kar=None,
                    kare: dict[int, np.ndarray] | None = None) -> dict[str, list[dict]]:
    """{ilçe: [{m(dakika), r, p, y}]}: şimdiden +180 dakikaya. r: yağarsa beklenen şiddet × yağış payı; y: yağış bekleniyor (1/0);
    e: haritadaki karede 8 km çevrenin en kuvvetli onda biri. kar(ilçe anahtarı, dakika): o yerde o an yağış kar mı (yankı–şiddet bağıntısı değişir)"""
    now = rain_rate(frames[-1].dbz)
    out = {}
    for p in points:
        x, y = to_xy(p.lat, p.lon)
        rows = []
        for m in [0] + sorted(sim):
            r, pr = at_point(now if m == 0 else sim[m], x, y, 3.0 + m / 20.0)
            if m:
                pr = at_point(P[m], x, y, 2.0)[0]
            e = _cevre(now if m == 0 else (kare or sim)[m], x, y)
            if kar and kar(p.key, m):
                r, e = kar_siddeti(r), kar_siddeti(e)
            rows.append({"m": m, "r": round(r, 2), "p": round(pr, 2), "y": int(r > 0 and (pr >= ESIK or m > 0 and at_point(sim[m], x, y, 2.0)[1] >= 0.5)), "e": round(e, 1)})
        out[p.key] = rows
    return out


TUR = {"y": "yağmur", "s": "sulu kar", "k": "kar"}


def _ek(ad: str, ek: str) -> str:
    """Yer adına yönelme ("e") ya da bulunma ("de") eki: Florya'ya, Şile'de, Beşiktaş'ta."""
    s = ad.replace("İ", "i").replace("I", "ı").lower()
    v = next((c for c in reversed(s) if c in "aıoueiöü"), "a")
    kalin, unlu = v in "aıou", s[-1] in "aıoueiöü"
    if ek == "e":
        return f"{ad}'{'y' if unlu else ''}{'a' if kalin else 'e'}"
    return f"{ad}'{'t' if s[-1] in 'fstkçşhp' else 'd'}{'a' if kalin else 'e'}"


def nokta_yorumu(ad: str, seri: list[dict], t0, now, satirlar: list[dict], tepe: float | None = None) -> dict:
    """Tek nokta için: yağış ne zaman gelir, ne kadar sürer, türü ne? satirlar: o noktanın saatlik satırları (tür için)."""
    gec = (now - t0).total_seconds() / 60
    R = [r for r in seri if r["m"] + 10 > gec]
    if not R:
        return {}
    isl = [bool(r.get("y", r["p"] >= ESIK)) for r in R]
    olas = max(r["p"] for r in R)
    dk = lambda r: max(0, r["m"] - gec)

    def tur(m):
        t = t0 + timedelta(minutes=m)
        s = next((x for x in satirlar if 0 <= (t - datetime.fromisoformat(x["t"])).total_seconds() < 3600), None)
        if s is None:
            return None
        if s["sf"]:
            return TUR[s["sf"][0]]
        return "kar" if s["fs"] >= .6 else "sulu kar" if s["fs"] >= .3 else "yağmur"      # model o saati kuru görmüş: türü sıcaklık söyler
    out = {"ad": ad, "olas": round(olas, 2), "simdi": isl[0], "gelis": None, "sure": None, "tur": None, "tepe": tepe}
    if not any(isl) and olas >= .2:
        u = max(R, key=lambda r: r["p"])
        if u["m"] > SINANAN:
            out["metin"] = [f"{_ek(ad, 'e')} iki saatten sonra {tur(u['m']) or 'yağış'} uğrayabilir; olasılığı %{round(100 * olas)}. Bu kadar ilerisi sınanmadı, saat vermiyorum."]
            return out
        out["metin"] = [f"{_ek(ad, 'e')} saat {_saat(t0, u['m'])} civarında {tur(u['m']) or 'yağış'} uğrayabilir; olasılığı %{round(100 * olas)}."]
        return out
    if not any(isl):
        out["metin"] = [f"{_ek(ad, 'de')} saat {_saat(t0, min(R[-1]['m'], SINANAN))} öncesinde yağış görünmüyor."]
        return out
    i = isl.index(True)
    # kısa kesintiler aynı yağış sayılır: 20 dakikadan uzun ara bitirir
    j = i
    for k in range(i, len(R)):
        if isl[k]:
            j = k
        elif R[k]["m"] - R[j]["m"] > 20:
            break
    acik = j >= len(R) - 1
    sure = R[j]["m"] + 10 - max(R[i]["m"], gec)
    ust = max(R[i:j + 1], key=lambda r: r["r"])
    out |= {"gelis": round(dk(R[i])), "sure": None if acik else round(sure), "tur": tur(R[i]["m"]), "siddet": intensity(ust["r"], tur(ust["m"]) == "kar")}
    ne = out["tur"] or "yağış"
    e = max(R[i:j + 1], key=lambda r: r.get("e", 0))              # çevrede daha kuvvetli çekirdek varsa söylenir: haritayla yazı ayrışmasın
    guc = intensity(e.get("e", 0), tur(e["m"]) == "kar")
    yakin = f", yakınında {guc}" if e.get("e", 0) > ust["r"] and guc != out["siddet"] else ""
    L = [f"{_ek(ad, 'de')} şu an {ne} var." if isl[0] else f"{_ek(ad, 'e')} saat {_saat(t0, R[i]['m'])} civarında {ne} ulaşır." if R[i]["m"] <= SINANAN else
         f"{_ek(ad, 'e')} iki saatten sonra {ne} ulaşabilir; bu kadar ilerisi sınanmadı, saat vermiyorum."]
    L.append(f"{'En az ' + _saatlik(sure) if acik else 'Yaklaşık ' + _saatlik(sure)} sürer; en güçlü anında {out['siddet']}{yakin}.")
    son = tur(R[j]["m"])
    if son and out["tur"] and son != out["tur"]:
        L.append(f"Yağış sürerken {son} türüne dönebilir.")
    if tepe is not None:
        L.append(f"Bulut tepesi yaklaşık {tepe:.0f} km: " + ("sığ bulut, yağış zayıf kalır." if tepe < 2.5 else "orta yükseklikte bulut." if tepe < 5 else "yüksek bulut, kısa süreli kuvvetli yağış getirebilir."))
    out["metin"] = L
    return out


def _saat(t0, dk: float) -> str:
    return f"{local(t0 + timedelta(minutes=dk)):%H:%M}"


def _saatlik(dk: float) -> str:
    dk = max(10, int(round(dk / 10) * 10))
    s, d = divmod(dk, 60)
    return f"{d} dakika" if not s else f"{s} saat" + (f" {d} dakika" if d else "")
