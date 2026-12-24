"""Uzak haftanın "kar soğuğu nereye iner" haritası (anomali.kar_sogugu): model kaymasını çıkarır, ihtimallerin tuttuğunu ölçer.

  python -m araclar.eksi8_olcum <klasör>    # uye.npy (araclar/soguk_yon_olcum.py) ve .cache/ssw (araclar/ssw_indir.py) gerekir; ~20 sn
2020–2025 kışlarının 66 GEFS tahmini, 31 üye; gerçek ERA5. Haftadan ikişer gün arayla 4 gün örneklenir, iki yanda da aynı günler.
Kayma her kış, o kış dışarıda bırakılarak sınanır; uygulamaya hepsinin ortalaması yazılır (data/eksi8.npz).
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.special import ndtr

from araclar import ssw_olcum as so
from araclar.harita_olcum import KIS
from araclar.soguk_yon_olcum import GUN, VADE
from araclar.ssw_indir import yukle
from havadrm.analysis import soguk_yon as sy

YUM = 1.5                       # °C: 31 üyenin basamaklı payını yumuşatır (anomali.kar_sogugu ile aynı)


def main(yol):
    A, D = np.load(Path(yol) / "uye.npy"), yukle()
    G, t, la = {d: i for i, d in enumerate(D["gun"])}, D["t850"], np.array(so.KLA)[so.KJ]
    lo, o, sakli = np.append(np.arange(64) * 5.625, 360.), np.argsort(la), {}

    def obs(d):
        if d not in sakli:
            x = t[G[d]].astype(float) - 273.15 if t[0].mean() > 150 else t[G[d]].astype(float)
            y = np.array([np.interp(sy.LO % 360, lo, r) for r in np.column_stack([x, x[:, 0]])])
            sakli[d] = np.array([np.interp(sy.LA, la[o], y[o, k]) for k in range(36)]).T
        return sakli[d]

    def oteki(gs):                                              # öteki kışların aynı günleri: olağan sıklık
        L = []
        for y in range(2000, 2027):
            q = [date(y - (g.month > 6), g.month, min(g.day, 28)) for g in gs]
            if y != gs[-1].year and all(x in G for x in q):
                L.append(np.min([obs(x) for x in q], 0))
        return np.array(L)
    B = np.ix_(np.where((sy.LA >= 35) & (sy.LA <= 65))[0], np.where((sy.LO % 360 <= 50) | (sy.LO % 360 >= 340))[0])
    kay = []
    for w, v in enumerate(VADE):
        ix = [4 * w + j for j in range(4)]
        T, O, K, Y = [], [], [], []
        for i, d in enumerate(KIS):
            gs = [d + timedelta(GUN[j]) for j in ix]
            if all(g in G for g in gs):
                T.append(np.nanmin(A[i, ix], 0)), O.append(np.min([obs(g) for g in gs], 0)), K.append((oteki(gs) <= -8).mean(0)), Y.append(d.year)
        T, O, K, Y = (np.array(x) for x in (T, O, K, Y))
        yum = lambda x: gaussian_filter(x, .8, mode=("nearest", "wrap"))
        P = np.empty_like(K)
        for y in np.unique(Y):
            k = yum((T.mean(1) - O)[Y != y].mean(0))
            P[Y == y] = ndtr((-8 - (T[Y == y] - k)) / YUM).mean(1)
        kay.append(yum((T.mean(1) - O).mean(0)))
        p, g, k = (np.stack([x[i][B] for i in range(len(Y))]).ravel() for x in (P, (O <= -8).astype(float), K))
        s = f"{v}. gün:"
        for a, b in ((0, .1), (.1, .25), (.25, .5), (.5, .75), (.75, 1.01)):
            m = (p >= a) & (p < b)
            s += f" %{100 * a:.0f}–{min(100, 100 * b):.0f}: oldu %{100 * g[m].mean():.0f}"
        bs = lambda q: np.mean((q - g) ** 2)
        s += f" | Brier becerisi (olağana göre) {1 - bs(p) / bs(k):+.2f}"
        for w_ in (.25, .5, .75):
            s += f", {w_:.2f} karışım {1 - bs(w_ * p + (1 - w_) * k) / bs(k):+.2f}"
        print(s, f"| kayma Avrupa {kay[-1][B].mean():+.1f}° en çok {np.abs(kay[-1][B]).max():.1f}°")
    np.savez_compressed("havadrm/data/eksi8.npz", kayma=np.rint(np.array(kay) * 10).astype("int8"), vade=np.array(VADE))


if __name__ == "__main__":
    main(sys.argv[1])
