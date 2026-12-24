"""SSW ölçümünün verisi: ERA5, 1959–2026 kışları (Ekim–Nisan), günlük.  → .cache/ssw/{kış}.npz

  python -m araclar.ssw_indir      # ≈ 15 dk, ≈ 25 GB okur, ≈ 100 MB yazar; yarıda kalırsa kaldığı kıştan sürer
Kaynak: 10 Ocak 2023'e kadar WeatherBench 2, sonrası ARCO ERA5 (ikisi de Google'ın açık deposu; Copernicus lisansı).
Alanlar: u10 60K kuşak ortalama rüzgar; z10 polar.py'nin ızgarası; kutup 60K kuzeyinin ortalama yüksekliği (13 seviye; ARCO'da yalnız KUT);
z500, t850, msl kaba ızgarada (5,6°, 20K kuzeyi).
"""
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numcodecs.blosc as nb
import numpy as np

C = Path(".cache/ssw")
W = "https://storage.googleapis.com/weatherbench2/datasets/era5/"
INCE, KABA = W + "1959-2023_01_10-full_37-1h-512x256_equiangular_conservative.zarr/", W + "1959-2023_01_10-6h-64x32_equiangular_conservative.zarr/"
ARCO = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3/"
S37 = [1, 2, 3, 5, 7, 10, 20, 30, 50, 70, 100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 775, 800, 825, 850, 875, 900, 925, 950, 975, 1000]
S13 = [50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 850, 925, 1000]
KUT = [50, 100, 150, 500, 1000]
SINIR = date(2023, 1, 9)
G = 9.80665
VLA, VLO = np.arange(40, 86, 5), np.arange(-180, 180, 20)               # polar.LATS, polar.LONS
KLA, KLO = -90 + 180 / 32 * (np.arange(32) + .5), 360 / 64 * np.arange(64)   # kaba ızgara
KJ = np.where(KLA > 19)[0]


def oku(c, u, dilimler):
    """blosc dosyasından [(ilk, son)] float32 dilimleri; yalnız gereken bloklar iner"""
    def rg(a, n):
        for k in range(6):
            try:
                r = c.get(u, headers={"Range": f"bytes={a}-{a + n - 1}"})
                if r.status_code == 206:
                    return r.content
                if r.status_code == 404:
                    raise FileNotFoundError(u)
            except FileNotFoundError:
                raise
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1 + 2 * k)
        raise OSError(u)
    h = rg(0, 16 + 4 * 300)
    nby, bs, cb = struct.unpack("<III", h[4:16])
    st = np.frombuffer(h, "<i4", -(-nby // bs), 16)
    sira = np.sort(st)
    son = dict(zip(sira.tolist(), [*sira[1:].tolist(), cb]))
    ist = sorted({k for a, b in dilimler for k in range(4 * a // bs, (4 * b - 1) // bs + 1)})

    def blok(k):
        a, boy = int(st[k]), min(bs, nby - k * bs)
        ham = rg(a, son[a] - a)
        return k, np.frombuffer(nb.decompress(h[:4] + struct.pack("<III", boy, boy, 20 + len(ham)) + struct.pack("<i", 20) + ham), "<f4")
    B = dict(c.havuz.map(blok, ist))
    out = []
    for a, b in dilimler:
        k0, k1 = 4 * a // bs, (4 * b - 1) // bs
        x = np.concatenate([B[k] for k in range(k0, k1 + 1)])
        out.append(x[a - k0 * bs // 4:b - k0 * bs // 4])
    return out


def butun(c, u):
    for k in range(6):
        try:
            r = c.get(u)
            if r.status_code == 200:
                return np.frombuffer(nb.decompress(r.content), "<f4")
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1 + 2 * k)
    raise OSError(u)


def _kutup(z, la):                                                       # [..., enlem, boylam] → 60K kuzeyi, alan ağırlıklı
    m = la > 60
    w = np.cos(np.radians(la[m]))
    return (z[..., m, :].mean(-1) * w).sum(-1) / w.sum()


def ince(c, gunler):
    """{gün: (u10, z10)} 12 UTC"""
    P = {}
    for d in gunler:
        h = (d - date(1959, 1, 1)).days * 24 + 12
        P.setdefault(h // 48, []).append((d, h % 48))
    la, n = -90 + 180 / 256 * (np.arange(256) + .5), 512 * 256

    def bir(it):
        k, L = it
        D = [(x * n, (x + 1) * n) for _, x in L]
        z = oku(c, f"{INCE}geopotential/{k}.5.0.0", D)
        u = oku(c, f"{INCE}u_component_of_wind/{k}.5.0.0", D)
        o = {}
        for (d, _), a, b in zip(L, z, u):
            a, b = a.reshape(512, 256).T / G, b.reshape(512, 256).T
            i = np.argsort(np.abs(la - 60))[:2]
            j, jl = [np.argsort(np.abs(la - x))[:2] for x in VLA], np.round((VLO % 360) / (360 / 512)).astype(int) % 512
            o[d] = (float(b[i].mean()), np.stack([a[q].mean(0)[jl] for q in j]))
        return o
    out = {}
    for o in c.dis.map(bir, P.items()):
        out |= o
    return out


def kaba(c, gunler):
    """{gün: (kutup13, z500, t850, msl)} günün dört analizinin ortalaması"""
    P = {}
    for d in gunler:
        n = (d - date(1959, 1, 1)).days * 4
        for q in range(4):
            P.setdefault((n + q) // 100, []).append((d, (n + q) % 100))

    def bir(it):
        k, L = it
        z = butun(c, f"{KABA}geopotential/{k}.0.0.0").reshape(100, 13, 64, 32).swapaxes(2, 3) / G
        t = butun(c, f"{KABA}temperature/{k}.0.0.0").reshape(100, 13, 64, 32).swapaxes(2, 3)[:, 10]
        p = butun(c, f"{KABA}mean_sea_level_pressure/{k}.0.0").reshape(100, 64, 32).swapaxes(1, 2) / 100
        return [(d, _kutup(z[x], KLA), z[x, 7][KJ], t[x][KJ] - 273.15, p[x][KJ]) for d, x in L]
    top = {}
    for L in c.dis.map(bir, P.items()):
        for d, *a in L:
            top.setdefault(d, []).append(a)
    return {d: tuple(np.mean([x[i] for x in v], axis=0) for i in range(4)) for d, v in top.items() if len(v) == 4}


def _topla(a, la, lo):                                                   # 0,25° → kaba ızgara (kutu ortalaması)
    j, i = np.floor((la + 90) / (180 / 32)).astype(int).clip(0, 31), np.round(lo / (360 / 64)).astype(int) % 64
    w = np.cos(np.radians(la))[:, None] * np.ones(len(lo))
    k = (j[:, None] * 64 + i[None]).ravel()
    s = np.bincount(k, (a * w).ravel(), 2048) / np.maximum(np.bincount(k, w.ravel(), 2048), 1e-9)
    return s.reshape(32, 64)[KJ]


def arco(c, gunler):
    """{gün: (u10, z10, kutup13, z500, t850, msl)}: 12 UTC, t850 00 ve 12 ortalaması"""
    la, lo, n = 90 - .25 * np.arange(300), .25 * np.arange(1440), 721 * 1440

    def bir(d):
        h = (d - date(1900, 1, 1)).days * 24 + 12
        al = lambda v, sv, m, t=h: [x.reshape(m, 1440) for x in oku(c, f"{ARCO}{v}/{t}.0.0.0", [(S37.index(s) * n, S37.index(s) * n + m * 1440) for s in sv])]
        z = dict(zip([10, *KUT], al("geopotential", [10, *KUT], 281)))
        u = oku(c, f"{ARCO}u_component_of_wind/{h}.0.0.0", [(5 * n + 119 * 1440, 5 * n + 122 * 1440)])[0].mean()
        t = np.mean([al("temperature", [850], 281, x)[0] for x in (h - 12, h)], axis=0) - 273.15
        p = oku(c, f"{ARCO}mean_sea_level_pressure/{h}.0.0", [(0, 281 * 1440)])[0].reshape(281, 1440) / 100
        ku = np.full(13, np.nan)
        for s in KUT:
            ku[S13.index(s)] = _kutup(z[s] / G, la[:281])
        z10 = np.stack([z[10][int((90 - x) * 4)][((VLO % 360) * 4).astype(int)] for x in VLA]) / G
        return d, (float(u), z10, ku, _topla(z[500] / G, la[:281], lo), _topla(t, la[:281], lo), _topla(p, la[:281], lo))
    return dict(c.dis.map(bir, gunler))


def kis(y):
    """y: kışın bittiği yıl"""
    f = C / f"{y}.npz"
    if f.exists():
        return y, 0.0
    import httpx
    t0 = time.time()
    c = httpx.Client(timeout=60, limits=httpx.Limits(max_connections=60))
    c.havuz, c.dis = ThreadPoolExecutor(40), ThreadPoolExecutor(12)
    a, b = max(date(y - 1, 10, 1), date(1959, 1, 1)), date(y, 4, 30)
    H = [a + timedelta(i) for i in range((b - a).days + 1)]
    A, B = [d for d in H if d <= SINIR], [d for d in H if d > SINIR]
    R = {}
    if A:
        x, k = ince(c, A), kaba(c, A)
        R = {d: (*x[d], *k[d]) for d in A}
    if B:
        R |= arco(c, B)
    np.savez_compressed(f, gun=np.array([d.isoformat() for d in H]), **{ad: np.stack([R[d][i] for d in H]).astype("float32") for i, ad in enumerate(("u10", "z10", "kutup", "z500", "t850", "msl"))})
    return y, time.time() - t0


def main(yillar):
    C.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as ex:
        for y, s in ex.map(kis, yillar):
            print(y, f"{s:.0f} s", flush=True)


def yukle() -> dict:
    """{alan: dizi[gün, ...], "gun": [date]}; kışlar art arda"""
    L = [np.load(f) for f in sorted(C.glob("[12]*.npz"))]
    return {"gun": [date.fromisoformat(x) for z in L for x in z["gun"]], **{k: np.concatenate([z[k] for z in L]) for k in L[0].files if k != "gun"}}


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]] or range(1959, 2027))
