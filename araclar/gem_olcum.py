"""GEM İstanbul'da ne kadar tutuyor? Son ~95 günün GEM, GFS ve ECMWF ana koşuları, 850 hPa sıcaklığı, 0–10 gün vade.

  python araclar/gem_olcum.py      # Open-Meteo açık arşivi (data_run, istek sınırı yok), ≈ 1 dk; sonuç ekrana
Doğrulama: üç modelin 0. saat analizlerinin ortalaması (hiçbir model kendi analiziyle kayırılmaz).
Belirsizlik: 8 günlük bloklarla eşli önyükleme. Sınır: ana koşular ölçülür, topluluk üyeleri ya da kar değil; tek mevsim.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.sources import om

M = {"GEM": ("cmc_gem_gdps_15km_upper_level", 0.15), "GFS": ("ncep_gfs025", 0.25), "ECMWF": ("ecmwf_ifs025", 0.25)}
PTS = [(41.0, 29.0), (43.5, 25.5), (43.5, 33.0), (39.0, 33.0), (39.0, 25.5)]     # İstanbul, Balkanlar, Karadeniz, İç Anadolu, Ege
LEAD = np.arange(0, 241, 12)
CACHE = Path(".cache") / "gem_olcum.npz"


def run(job):
    ad, t0 = job
    m, d = M[ad]
    p = f"data_run/{m}/{t0:%Y/%m/%d}/{t0:%H}00Z"
    out = np.full((len(LEAD), len(PTS)), np.nan)
    for _ in range(3):
        try:
            v = [datetime.fromisoformat(x.replace("Z", "+00:00")) for x in json.loads(om._fs().cat_file(f"{om.BUCKET}/{p}/meta.json"))["valid_times"]]
            ix = {round((x - t0).total_seconds() / 3600): i for i, x in enumerate(v)}
            r = om._open(f"{p}/temperature_850hPa.om")
            a = np.stack([np.asarray(r[round((y + 90) / d), round((x + 180) / d), 0:r.shape[2]]).ravel() for y, x in PTS])
            for k, h in enumerate(LEAD):
                if h in ix and ix[h] < a.shape[1]:
                    out[k] = a[:, ix[h]]
            return out
        except FileNotFoundError:
            return out
        except Exception as e:  # noqa: BLE001
            err = e
    print("okunamadı", job, type(err).__name__, err)
    return out


def grup(js):
    with ThreadPoolExecutor(12) as ex:
        return list(ex.map(run, js))


def indir():
    son = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    T = [son - timedelta(hours=12 * i) for i in range(2 * 94)][::-1]
    J = [(m, t) for m in M for t in T]
    n = 24
    R = [None] * len(J)
    with ProcessPoolExecutor(4) as ex:                                # dosya başına ≈ 2 sn bekleme; 4 süreç × 12 okuma
        for i, g in enumerate(ex.map(grup, [J[i::n] for i in range(n)])):
            R[i::n] = g
            print(f"{i + 1}/{n}", end=" ", flush=True)
    R = np.stack(R).reshape(len(M), len(T), len(LEAD), len(PTS))
    CACHE.parent.mkdir(exist_ok=True)
    np.savez_compressed(CACHE, r=R, t=np.array([t.timestamp() / 3600 for t in T]))


def boot(a, b, n=2000, blok=16):
    """a − b ortalama farkının %90 aralığı; 16 koşu = 8 günlük bloklar."""
    d, g = a - b, np.random.default_rng(1)
    k = len(d)
    s = g.integers(0, k, (n, int(np.ceil(k / blok))))
    i = ((s[:, :, None] + np.arange(blok)) % k).reshape(n, -1)[:, :k]
    return np.nanpercentile(np.nanmean(d[i], axis=1), [5, 95])


if __name__ == "__main__":
    if not CACHE.exists():
        indir()
    z = np.load(CACHE)
    R, T = z["r"], z["t"]
    print("eksiksiz koşu:", {m: int(np.isfinite(R[i]).all(axis=(1, 2)).sum()) for i, m in enumerate(M)}, "/", len(T))
    an = R[:, :, 0].mean(axis=0)                                      # [koşu, nokta]
    print("analizler arası fark (İstanbul, ort. mutlak):", {m: round(float(np.nanmean(abs(R[i, :, 0, 0] - an[:, 0]))), 2) for i, m in enumerate(M)})
    for ad, pt in (("İSTANBUL", [0]), ("ÇEVRE (4 nokta)", list(range(1, len(PTS))))):
        print(f"\n{ad}: ortalama mutlak hata °C\ngün    n   GEM   GFS ECMWF | E+GFS  üçü | üçü−(E+GFS) %90 | GEM−GFS %90 | yanlılık GEM GFS ECMWF | en iyi GEM ağırlığı")
        for g in range(1, 11):
            k = 2 * g
            F, O = R[:, :len(T) - k, k][..., pt], an[k:][:, pt]
            ok = np.isfinite(F).all(axis=(0, 2)) & np.isfinite(O).all(axis=1)
            F, O = F[:, ok], O[ok]
            e = {m: abs(F[i] - O).mean(axis=1) for i, m in enumerate(M)}
            iki, uc = (F[1] + F[2]) / 2, F.mean(axis=0)
            e2, e3 = abs(iki - O).mean(axis=1), abs(uc - O).mean(axis=1)
            x, y = (F[0] - F[0].mean(0)) - (iki - iki.mean(0)), (O - O.mean(0)) - (iki - iki.mean(0))
            w = float((x * y).sum() / (x * x).sum())                  # iki + w(GEM − iki)
            b3, bg = boot(e3, e2), boot(e["GEM"], e["GFS"])
            print(f"{g:3} {ok.sum():4} " + " ".join(f"{e[m].mean():5.2f}" for m in M) + f" | {e2.mean():5.2f} {e3.mean():5.2f} | {b3[0]:+.2f} … {b3[1]:+.2f}   | {bg[0]:+.2f} … {bg[1]:+.2f} | "
                  + " ".join(f"{(F[i] - O).mean():+5.2f}" for i in range(3)) + f" | {w:.2f}")
    # soğuk dönem uyarısı: bölgenin kendi mevsim gidişine göre ≥4° soğuk günler
    print("\nSoğuk hamle (İstanbul, 21 günlük ortalamadan ≥4° soğuk): yakalanan / olan, yanlış alarm")
    o = an[:, 0]
    ort = np.array([np.nanmean(o[max(0, i - 21):i + 22]) for i in range(len(o))])
    for g in (3, 5, 7, 9):
        k = 2 * g
        O, C = o[k:], ort[k:]
        s = []
        for ad2, f in (*((m, R[i, :len(T) - k, k, 0]) for i, m in enumerate(M)), ("üçü", R[:, :len(T) - k, k, 0].mean(0))):
            ok = np.isfinite(f) & np.isfinite(O)
            a, b = f[ok] - C[ok] <= -4, O[ok] - C[ok] <= -4
            s.append(f"{ad2} {(a & b).sum()}/{b.sum()} yanlış {(a & ~b).sum()}")
        print(f"{g}. gün:", " | ".join(s))
