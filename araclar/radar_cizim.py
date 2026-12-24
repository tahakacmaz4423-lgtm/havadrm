"""Haritada çizilen simülasyon karelerinin sınavı: yağışın yeri, alanı ve dokusu gerçeğe benziyor mu?

`radar_topla.py`nin biriktirdiği radarlarda; örtüşme (5 km toleranslı), 40 km ölçeğinde benzerlik (FSS), alan oranı ve kenar/alan oranı
(1: gerçek kadar dokulu, 0: tek parça düz leke). Kullanım: python3 -W ignore araclar/radar_cizim.py [her kaç başlangıçtan biri]
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar.radar_sinav import D, oku  # noqa: E402
from havadrm.analysis import nowcast as N  # noqa: E402

LEAD = (12, 30, 60, 90, 120)
R = N.IN_RANGE
var = lambda a: (a >= N.RAIN_MIN) & R


def fss(a, b, n=41):
    A, B = (ndi.uniform_filter(var(x).astype(np.float32), n)[R] for x in (a, b))
    d = (A * A).mean() + (B * B).mean()
    return 1 - ((A - B) ** 2).mean() / d if d else np.nan


def kenar(a):
    m = var(a)
    return (m & ~ndi.binary_erosion(m)).sum() / max(m.sum(), 1)


def is_(a):
    k, t = a
    F = oku(k)
    al = lambda s: np.load(F[s])["z"].astype(np.float32) if s in F else None
    S = [al(t - timedelta(minutes=6 * i)) for i in range(6, -1, -1)]
    O = {m: al(t + timedelta(minutes=m)) for m in LEAD}
    if any(s is None for s in S) or (S[-1] > 0).sum() < 1500 or O[30] is None:
        return []
    S = np.stack(S)
    mv = N.motion(S)
    E, P = N.simulate(S, mv, list(LEAD))
    K, r, out = N.kareler(S, mv, P, E=E), N.rain_rate(S[-1]), []
    for m, o in O.items():
        if o is None:
            continue
        o = N.rain_rate(o)
        for ad, f in (("eşik 0,4", np.where(P[m] >= N.ESIK, 1.0, 0)), ("beklenen", E[m]), ("kareler", K[m]), ("düz taşıma", N.advect(r, mv, m)), ("yerinde", r)):
            out.append((m, ad, N.csi(f, o) or 0.0, fss(f, o), var(f).sum() / max(var(o).sum(), 1), kenar(f) / kenar(o)))
    return out


if __name__ == "__main__":
    adim = int((sys.argv + ["3"])[1])
    J = [(k.name, t) for k in sorted(D.iterdir()) if k.is_dir() for t in list(oku(k.name))[6::adim]]
    with ProcessPoolExecutor(4) as ex:
        L = [x for r in ex.map(is_, J, chunksize=2) for x in r]
    print("dakika yöntem       n | örtüşme  FSS | alan oranı: ortanca, kötü %10, %90 | kenar oranı")
    for m in LEAD:
        for ad in dict.fromkeys(x[1] for x in L):
            q = np.array([x[2:] for x in L if x[:2] == (m, ad)])
            if len(q):
                print(f"{m:4d} {ad:12s} {len(q):3d} | {q[:, 0].mean():.2f}  {q[:, 1].mean():.2f} | {' '.join(f'{v:.2f}' for v in np.percentile(q[:, 2], [50, 10, 90]))} | {np.median(q[:, 3]):.2f}")
