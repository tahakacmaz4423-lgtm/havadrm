"""Uzak haftanın "kar soğuğu nereye iner" haritası (anomali.kar_sogugu): model kaymasını ölçer, ihtimallerin tuttuğunu sınar.

  python -m araclar.eksi8_olcum <klasör>    # uye.npy (araclar/soguk_yon_olcum.py) ve harita_olcum.npz (araclar/harita_olcum.py) gerekir; ~20 sn
2020–2025'in altı kışından 66 GEFS tahmini, 31 üye; gerçek: GEFS'in kendi analizi, aynı ızgarada. Haftadan ikişer gün arayla 4 gün örneklenir.
Her iki yandan da modelin NCEP'e göre seviye farkı (iklim.npz) çıkarılır: haritada çizilen değerle ve "olağan"la aynı ölçek.
Gerçek için 5,6°'lik ERA5 kullanılmaz: ızgara farkı kayma gibi görünür ve soğuğu olduğundan uzak gösterir (ilk sürümün hatası).
Kayma her kış, o kış dışarıda bırakılarak sınanır; uygulamaya hepsinin ortalaması yazılır (data/eksi8.npz).
"""
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.special import ndtr

from araclar.harita_olcum import KIS
from araclar.soguk_yon_olcum import GUN, I, J, VADE
from havadrm.analysis import anomali as an, soguk_yon as sy

YUM = an.YUMUSAK


def main(yol):
    A, z = np.load(Path(yol) / "uye.npy"), np.load(Path(yol) / "harita_olcum.npz")
    G, sira = z["G"][:, 1][:, J][:, :, I] - 273.15, {x: i for i, x in enumerate(z["gun"])}
    fark = an._const()["fark_gfs05_t850"][np.ix_(J, I)]
    B = np.ix_(np.where((sy.LA >= 35) & (sy.LA <= 65))[0], np.where((sy.LO % 360 <= 50) | (sy.LO % 360 >= 340))[0])
    kis = np.array([d.year + (d.month > 6) for d in KIS])
    yum = lambda x: gaussian_filter(x, .8, mode=("nearest", "wrap"))
    ist = lambda a: .8 * (.1 * a[..., 8, 2] + .9 * a[..., 8, 3]) + .2 * (.1 * a[..., 7, 2] + .9 * a[..., 7, 3])      # 41K 29D
    la = np.arange(35, 75.1, .25)
    ilk = lambda x, e: 111 * np.array([(lambda w: w[0] if len(w) else 75.)(la[np.interp(la, sy.LA[::-1], x[::-1, j]) >= e]) for j in (2, 3, 4)])
    kay = []
    for w, v in enumerate(VADE):
        ix = [4 * w + j for j in range(4)]
        T = np.nanmin(A[:, ix], 1) - fark
        O = np.array([np.min([G[sira[(d + timedelta(GUN[j])).isoformat()]] for j in ix], 0) for d in KIS]) - fark
        N, no = zip(*(an.en_soguk([d + timedelta(GUN[ix[0]] + k) for k in range(4)]) for d in KIS))      # 4 örnek günün olağanı
        N, no = np.array([n[np.ix_(J, I)] for n in N]), np.array(no)
        P, K = np.empty_like(O), np.empty_like(O)
        for y in np.unique(kis):
            m = kis == y
            P[m] = ndtr((-8 - (T[m] - yum((T.mean(1) - O)[~m].mean(0)))) / YUM).mean(1)
            K[m] = ndtr((-8 - N[m] - (O - N)[~m].mean(0)) / (O - N)[~m].std(0))                                 # takvimin verdiği pay
        kay.append(yum((T.mean(1) - O).mean(0)))
        g = O <= -8
        p, o, k = (np.stack([x[i][B] for i in range(len(kis))]) for x in (P, g.astype(float), K))
        s = f"{v}. gün:"
        for a, b in ((0, .1), (.1, .25), (.25, .5), (.5, .75), (.75, 1.01)):
            m = (p >= a) & (p < b)
            s += f" %{100 * a:.0f}–{min(100, 100 * b):.0f}: oldu %{100 * o[m].mean():.0f}"
        bs = lambda q: ((q - o) ** 2).mean((1, 2))
        r = np.random.default_rng(1)
        Y = np.unique(kis)
        bb = [1 - bs(p)[q].mean() / bs(k)[q].mean() for _ in range(500) if len(q := np.concatenate([np.where(kis == y)[0] for y in r.choice(Y, len(Y))]))]
        s += f" | Brier becerisi (takvime göre) {1 - bs(p).mean() / bs(k).mean():+.2f} [{np.percentile(bb, 5):+.2f}, {np.percentile(bb, 95):+.2f}]"
        H, R = np.array([ilk(x, .5) for x in P]), np.array([ilk(-x, 8) for x in O])
        KL, NL = np.array([ilk(x, .5) for x in K]), np.array([ilk(-x, 8) for x in N])
        yh, yr = (H - KL).mean(1), (R - KL).mean(1)
        print(s, f"\n   sınır hatası {np.abs(H - R).mean():.0f} km, takvimin yeri {np.abs(KL - R).mean():.0f} km | yön tuttu %{100 * (np.sign(yh) == np.sign(yr))[np.abs(yh) >= 100].mean():.0f} (n={(np.abs(yh) >= 100).sum()})"
              f" | çizilen olağana göre ortalama: tahmin {(H - NL).mean():+.0f} km, gerçek {(R - NL).mean():+.0f} km, takvim {(KL - NL).mean():+.0f} km"
              f" | İstanbul: pay {ist(P).mean():.2f}, olan {(ist(O) <= -8).mean():.2f}, olağan {no.mean():.2f}; kayma Avrupa {kay[-1][B].mean():+.1f}°, İstanbul {ist(kay[-1]):+.1f}°")
    np.savez_compressed("havadrm/data/eksi8.npz", kayma=np.rint(np.array(kay) * 10).astype("int8"), vade=np.array(VADE))


if __name__ == "__main__":
    main(sys.argv[1])
