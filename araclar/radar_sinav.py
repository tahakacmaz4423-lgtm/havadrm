"""Radar simülasyonunun sınavı ve kalibrasyonu: `radar_topla.py`nin biriktirdiği bütün radarlarda, geçmiş karelerden tahmin edip gerçekleşenle kıyaslar.

Her radarda 40–250 km arasındaki ızgara noktalarına bakılır: "bu noktanın 3 km çevresinde yağış olacak mı?"
Kullanım: python3 -W ignore araclar/radar_sinav.py [yaz]   (yaz: katsayıları havadrm/data/radar_model.json'a yazar)
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar.radar_topla import D  # noqa: E402
from havadrm.analysis import nowcast as N  # noqa: E402
from havadrm.sources.mgm_radar import RANGE, SIZE  # noqa: E402

LEAD = (12, 24, 36, 48, 60, 90, 120, 150, 180)
COK = 12000                                                      # bundan az örnekle katsayı hesaplanmaz
GRUP = {k: "batı" for k in ("ist", "blk", "brs", "izm")}         # birbirini gören radarlar aynı yağışı sayar: birlikte dışarıda bırakılır
GY, GX = (a.ravel() for a in np.mgrid[24:SIZE:14, 24:SIZE:14])
_q = (RANGE[GY, GX] > 40) & (RANGE[GY, GX] < 250)
GY, GX = GY[_q], GX[_q]


def oku(k):
    return {datetime.strptime(p.stem, "%Y%m%dT%H%M"): p for p in sorted((D / k).glob("*.npz"))}


def is_(a):
    """Bir radarın bir başlangıç anı → satırlar [vade, özellikler…, gerçekleşen var/yok, gerçekleşen mm/sa, mm/sa tahmin]"""
    k, t, adim = a
    F = oku(k)
    al = lambda s: np.load(F[s])["z"].astype(np.float32) if s in F else None
    S = [al(t - timedelta(minutes=6 * i)) for i in range(6, -1, -1)]
    if any(s is None for s in S) or (S[-1] > 0).sum() < 1500:
        return None
    S = np.stack(S)
    mv = N.motion(S)
    if mv["source"] != "radar":
        return None
    out = []
    for m in LEAD:
        o = al(t + timedelta(minutes=m))
        if o is None:
            continue
        ob = N.kesir(N.rain_rate(o), 3)[GY, GX]
        X = N.ozellik(S, mv, m)
        out.append(np.column_stack([np.full(len(GY), m), *[x[GY, GX] for x in X], ob > 0.3, N.kesir(N.rain_rate(o), 3, False)[GY, GX]]))
    return (k, t, np.concatenate(out)) if out else None


def veri(adim=1):
    J = [(k.name, t, 0) for k in sorted(D.iterdir()) if k.is_dir() for t in list(oku(k.name))[6::adim]]
    with ProcessPoolExecutor(4) as ex:
        R = [r for r in ex.map(is_, J, chunksize=2) if r]
    print(len(J), "başlangıç,", len(R), "yağışlı;", {k: sum(r[0] == k for r in R) for k in sorted({r[0] for r in R})})
    g = np.concatenate([np.full(len(r[2]), GRUP.get(r[0], r[0])) for r in R])
    return np.concatenate([r[2] for r in R]), g


if __name__ == "__main__":
    A, g = veri()
    m, y = A[:, 0], A[:, -2]
    X = A[:, 1:-2]
    k, T = {}, {}
    print("vade  n     sıklık | yerinde  şimdiki  yeni (o bölge dışarıda) | beceri: 1 kusursuz, 0 hep ortalamayı söylemek")
    for v in LEAD:
        q = m == v
        if q.sum() < 3000 or y[q].sum() < 200:
            continue
        P = np.full(q.sum(), np.nan)
        z = q if q.sum() >= COK else m == max(k)             # az örnekli uzun süre, son güvenilir sürenin katsayılarıyla sınanır
        for b in np.unique(g[q]):
            tr = z & (g != b)
            w = N.lojistik(N.logitler(X[tr]), y[tr])
            P[g[q] == b] = N.sig(N.logitler(X[q][g[q] == b]) @ w)
        B = lambda p: 1 - np.mean((p - y[q]) ** 2) / np.var(y[q])
        if q.sum() >= COK:
            k[v] = np.round(N.lojistik(N.logitler(X[q]), y[q]), 4).tolist()
        T[v] = [round(float(B(p)), 3) for p in (X[q][:, 2], X[q][:, 0], P)]
        d = [f"{P[z].mean():.2f}→{y[q][z].mean():.2f}" for a, b in ((0, .1), (.1, .3), (.3, .5), (.5, .7), (.7, 1.01)) if (z := (P >= a) & (P < b)).sum() > 30]
        print(f"{v:4d} {q.sum():6d} {y[q].mean():.3f} | {T[v][0]:6.2f} {T[v][1]:7.2f} {T[v][2]:7.2f} | {' '.join(d)} | {k.get(v, 'son katsayılar')}")
    if "yaz" in sys.argv:
        N.YOL.write_text(json.dumps({"w": k, "sinama": T, "n": len(y)}))
