"""Radar yorumlama ve kısa vadeli simülasyon (nowcast, 0–3 saat).

1) Hareket: ardışık kareler (12 dk arayla) pencere pencere çapraz korelasyonla eşlenir (TREC yöntemi);
   yankı yoksa modelin 700 hPa rüzgarı kullanılır.
2) Simülasyon: son alan, hareket vektörüyle geriye izlenerek ileri taşınır (yarı-Lagrangian). Küçük ölçekli
   ayrıntı hızla öngörülemez olduğundan alan, öngörü süresiyle giderek yumuşatılır.
3) Doğrulama: aynı yöntem 30 ve 60 dakika önceki karelerle çalıştırılıp son kareyle karşılaştırılır.
Varsayım: yağış sistemleri simülasyon boyunca oluşmaz/dağılmaz, yalnız taşınır.
"""
from __future__ import annotations

import math
from datetime import timedelta

import numpy as np
from scipy import ndimage as ndi
from scipy.signal import fftconvolve

from ..sources.mgm_radar import IN_RANGE, KM_PER_PX, SIZE, STEP_MIN, Frame, to_xy
from .thermo import compass_tr, compass_uzun

LEADS = list(range(10, 181, 10))   # dakika
RAIN_MIN = 0.1                     # mm/sa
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


def motion(stack: np.ndarray, steer: tuple[float, float] | None = None) -> dict:
    """Hareket alanı: u (doğu +), v (kuzey +), km/saat. stack: [kare, y, x] dBZ, 6 dakika arayla."""
    f = [ndi.gaussian_filter(np.where(IN_RANGE, z, 0), 2.0) for z in stack]
    lag = 2
    reach = int(140 * (lag * STEP_MIN / 60) / KM_PER_PX)     # en çok 140 km/sa
    pts, vec, wgt = [], [], []
    for i in range(max(lag, len(f) - 5), len(f)):
        for cy in range(60, SIZE, 100):
            for cx in range(60, SIZE, 100):
                m = _match(f[i - lag], f[i], cy, cx, 90, reach)
                if m and m[2] >= 0.45 and max(abs(m[0]), abs(m[1])) < reach:
                    k = KM_PER_PX / (lag * STEP_MIN / 60)
                    pts.append((cy, cx)); vec.append((m[1] * k, -m[0] * k)); wgt.append(m[2] ** 2)
    if len(vec) >= 4:
        P, V, W = np.array(pts, float), np.array(vec), np.array(wgt)
        med = np.array([np.median(V[:, 0]), np.median(V[:, 1])])
        ok = np.hypot(*(V - med).T) <= 30              # genel akıştan kopan eşleşmeleri at
        P, V, W = P[ok], V[ok], W[ok]
        if len(V) >= 3:
            g = np.arange(0, SIZE + 1, 90, dtype=float)
            gy, gx = np.meshgrid(g, g, indexing="ij")
            d2 = (gy[..., None] - P[:, 0]) ** 2 + (gx[..., None] - P[:, 1]) ** 2
            w = W * np.exp(-d2 / (2 * 130.0 ** 2)) + 0.02 * W   # uzakta genel ortalamaya yaklaş
            u = (w * V[:, 0]).sum(-1) / w.sum(-1)
            v = (w * V[:, 1]).sum(-1) / w.sum(-1)
            z = SIZE / u.shape[0]
            co = [_YY / 90.0, _XX / 90.0]
            return {"u": ndi.map_coordinates(u, co, order=1), "v": ndi.map_coordinates(v, co, order=1),
                    "source": "radar", "n": int(len(V))}
    if steer is not None:
        return {"u": np.full((SIZE, SIZE), steer[0]), "v": np.full((SIZE, SIZE), steer[1]),
                "source": "model 700 hPa rüzgarı", "n": 0}
    return {"u": np.zeros((SIZE, SIZE)), "v": np.zeros((SIZE, SIZE)), "source": "yok", "n": 0}


def advect(field: np.ndarray, mv: dict, minutes: float) -> np.ndarray:
    """Alanı hareketle `minutes` dakika ileri taşır (yarı-Lagrangian, sabit hareket alanı)."""
    n = max(1, int(round(minutes / 20)))
    dt = minutes / 60 / n / KM_PER_PX
    y, x = _YY.copy(), _XX.copy()
    for _ in range(n):
        u = ndi.map_coordinates(mv["u"], [y, x], order=1, mode="nearest")
        v = ndi.map_coordinates(mv["v"], [y, x], order=1, mode="nearest")
        x -= u * dt
        y += v * dt
    return ndi.map_coordinates(field, [y, x], order=1, mode="constant", cval=0.0)


def simulate(dbz: np.ndarray, mv: dict, leads: list[int] = LEADS) -> dict[int, np.ndarray]:
    """{dakika: yağış şiddeti mm/sa}: süreyle artan yumuşatma ile."""
    r = np.minimum(rain_rate(dbz), 100.0)
    out = {}
    for m in leads:
        g = advect(r, mv, m)
        out[m] = ndi.gaussian_filter(g, 0.6 + m / 45.0).astype(np.float32)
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
    """Yağış var/yok başarısı (5 km toleranslı kritik başarı indeksi, 0–1)."""
    f, o = (fc >= RAIN_MIN) & IN_RANGE, (ob >= RAIN_MIN) & IN_RANGE
    if o.sum() < 150 or f.sum() < 150:
        return None
    disk = np.hypot(*np.mgrid[-tol_px:tol_px + 1, -tol_px:tol_px + 1]) <= tol_px
    fd, od = ndi.binary_dilation(f, disk), ndi.binary_dilation(o, disk)
    hits, miss, fa = (o & fd).sum(), (o & ~fd).sum(), (f & ~od).sum()
    return float(hits / max(1, hits + miss + fa))


def hindcast(stack: np.ndarray, steer=None) -> list[dict]:
    """30 ve 60 dakika önce yapılmış olsaydı simülasyon ne kadar tutardı? (hareketsiz varsayımla kıyaslı)"""
    ob = rain_rate(stack[-1])
    out = []
    for back in (30, 60):
        k = back // STEP_MIN
        past = stack[:-k]
        if len(past) < 4:
            continue
        mv = motion(past, steer)
        s = csi(advect(rain_rate(past[-1]), mv, back), ob)
        p = csi(rain_rate(past[-1]), ob)
        if s is not None and p is not None:
            out.append({"lead": back, "csi": round(s, 2), "persistence": round(p, 2)})
    return out


def interpret(frames: list[Frame], mv: dict, sim: dict[int, np.ndarray], checks: list[dict],
              centre: tuple[float, float], snow_now: bool = False) -> dict:
    """Radarın sözel yorumu: nerede yağış var, nereye gidiyor, İstanbul'a ne zaman ulaşır."""
    last = frames[-1].dbz
    cx, cy = to_xy(*centre)
    dist = np.hypot(_XX - cx, _YY - cy) * KM_PER_PX
    e = last > 0
    near = e & (dist <= 40)
    a_now = float((e & (dist <= 150)).sum() * KM_PER_PX ** 2)
    a_old = float(((frames[-6].dbz > 0) & (dist <= 150)).sum() * KM_PER_PX ** 2)
    iy, ix = int(round(cy)), int(round(cx))
    u, v = float(mv["u"][iy, ix]), float(mv["v"][iy, ix])
    speed = math.hypot(u, v)
    toward = (math.degrees(math.atan2(u, v)) % 360) if speed > 3 else None
    lines = []
    if near.any():
        mx = float(last[near].max())
        lines.append(f"Şu anda İstanbul çevresinde (40 km) yağış var; alanın %{max(1, round(100 * near.sum() / (dist <= 40).sum()))} "
                     f"kadarını kaplıyor, en güçlü yeri {intensity(float(rain_rate(mx, snow_now)))} ({mx:.0f} dBZ).")
    elif e.any():
        d = np.where(e, dist, 1e9)
        k = np.unravel_index(np.argmin(d), d.shape)
        brg = math.degrees(math.atan2(k[1] - cx, cy - k[0])) % 360
        lines.append(f"İstanbul çevresinde yağış yok. En yakın yağış {d[k]:.0f} km uzakta, {compass_uzun(brg)} yönünde.")
    else:
        lines.append("Radar menzilinde (370 km) yağış yok.")
    if e.any() and toward is not None:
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
        lines.append(f"Simülasyona göre yağış yaklaşık {end} dakika içinde İstanbul'dan uzaklaşır." if end
                     else "Simülasyona göre yağış önümüzdeki 3 saat boyunca aralıklı sürer.")
    elif eta:
        what = "daha yaygın yağış" if near.any() else "yağış"
        lines.append(f"Simülasyona göre {what} yaklaşık {eta} dakika sonra İstanbul'a ulaşır.")
    elif e.any():
        lines.append("Simülasyona göre önümüzdeki 3 saatte radardaki yağışlar İstanbul'a ulaşmaz.")
    if a_old > 300 or a_now > 300:
        ch = (a_now - a_old) / max(a_old, 100)
        if abs(ch) >= 0.25:
            lines.append(f"150 km çevrede yağış alanı son yarım saatte %{abs(ch) * 100:.0f} "
                         + ("genişledi: sistem güçleniyor." if ch > 0 else "daraldı: sistem zayıflıyor."))
    # Yağışın geleceği yön: İstanbul'dan geriye 2 saatlik yol
    up = None
    if toward is not None:
        up = {"bearing": (toward + 180) % 360, "dir": compass_tr((toward + 180) % 360), "km": round(2 * speed)}
    return {"lines": lines, "speed": round(speed), "toward": toward, "upstream": up, "eta": 0 if wet_now else eta,
            "motion_source": mv["source"], "checks": checks}


def intensity(r: float) -> str:
    return "çok hafif" if r < 0.5 else "hafif" if r < 2.5 else "orta" if r < 7.5 else "kuvvetli" if r < 25 else "çok kuvvetli"


def district_series(points: list, frames: list[Frame], sim: dict[int, np.ndarray]) -> dict[str, list[dict]]:
    """{ilçe: [{t(dakika), rate, p}]}: şimdiden +180 dakikaya."""
    now = rain_rate(frames[-1].dbz)
    out = {}
    for p in points:
        x, y = to_xy(p.lat, p.lon)
        rows = []
        for m in [0] + sorted(sim):
            r, pr = at_point(now if m == 0 else sim[m], x, y, 3.0 + m / 20.0)
            rows.append({"m": m, "r": round(r, 2), "p": round(pr, 2)})
        out[p.key] = rows
    return out
