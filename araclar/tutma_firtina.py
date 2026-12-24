"""Fırtınanın yerdeki en yüksek kalınlığı: haritanın söylediği ile ölçülen. Söylenen aralık (`kar_harita.aralik`) burada sınanır.

  python araclar/tutma_firtina.py        # ≈ 20 sn
Hesap uygulamanın kendi `kar_harita.ortu` işlevidir ve kış boyunca kesintisiz yürür. Kıyas aynı anlarda, 06 UTC'lerde yapılır; olayın penceresi bir
sonraki olay başlayınca biter. İstasyon yağış bildirip kalınlık yazmadıysa iki uç ayrı gösterilir: sayma / sıfır say. Dört istasyonun aynı fırtınası
dört bağımsız kanıt değildir; ayrı fırtına sayısı da yazılır.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar import erime_olcum as eo  # noqa: E402
from havadrm.analysis import kar_harita as kh  # noqa: E402

A_, B_, C_, D_ = (0, .2, .4, .6, .8), (0, 1, 2, 3), (.8, 1, 1.2, 1.4, 1.6, 1.8, 2, 2.4), (2, 3, 4, 5, 6, 8, 10, 12, 14)


def olaylar(SERI):
    """Dizi [olay]: kış, başlangıç saati, sabahların hesabı cm, ölçülen cm (yazılmadıysa nan)"""
    R = []
    for y, k, h, mm, w, T, kal, var in SERI:
        T_ = np.nan_to_num(T, nan=9.0)
        c = kh.ortu(w[None], np.clip(mm - w, 0, None)[None], T_[None])[0]
        G = kh.olaylar(w >= kh.ESIK)
        for n, (a, b) in enumerate(G):
            son = min(len(w), b + 25, G[n + 1][0] if n + 1 < len(G) else len(w))
            t = [int(x) for x in h[a:son] + 1 if x % 24 == 6 and int(x) in var and kal.get(int(x), 0) < 90]
            if t:
                m = [kal[x] for x in t if x in kal]
                R.append((y, h[a], max(c[x - 1 - int(h[0])] for x in t), max(m) if m else np.nan))
    return np.array(R, float).T


def puan(l, u, g):
    """%80 aralığın puanı: genişlik + aralık dışında kalan her cm için 10; küçük olan iyi"""
    return (u - l + 10 * np.clip(l - g, 0, None) + 10 * np.clip(g - u, 0, None)).mean()


def sec(x, g):
    alt = min(((10 * np.clip(l - g, 0, None) - l).mean(), -a, b) for a in A_ for b in B_ for l in [np.maximum(0, a * x - b)])
    ust = min(((u + 10 * np.clip(g - u, 0, None)).mean(), c, d) for c in C_ for d in D_ for u in [c * x + d])
    return -alt[1], alt[2], ust[1], ust[2]


if __name__ == "__main__":
    kis, t0, H, O = olaylar(eo.ciftler()[1])
    for ad, o in (("yalnız bildirilen", O), ("yazılmayan = 0", np.nan_to_num(O))):
        q = (H >= 1) & np.isfinite(o)
        y, x, g = kis[q], H[q], o[q]
        yaz = lambda n, l, u: print(f"  {n:22s} içinde %{100 * np.mean((g >= l) & (g <= u)):.0f}, altında %{100 * np.mean(g < l):.0f}, üstünde %{100 * np.mean(g > u):.0f}, genişlik {np.mean(u - l):.0f} cm, puan {puan(l, u, g):.1f}")
        print(f"{ad}: istasyon-olay {q.sum()}, ayrı fırtına {len(np.unique(np.round(t0[q] / 72)))}, kış {len(np.unique(y))}; hesap ölçülenden ortalama {(x - g).mean():+.1f} cm, ort. hata {abs(x - g).mean():.1f} cm")
        for a, b in ((1, 2), (2, 4), (4, 8), (8, 14), (14, 99)):
            z = (x >= a) & (x < b)
            if z.any():
                print(f"    hesap {a}–{b}: {z.sum()} olay, ölçülen %10/%50/%90", np.round(np.quantile(g[z], [.1, .5, .9]), 1))
        ar = np.array([kh.aralik(v) for v in x], float)
        yaz("haritanın aralığı", ar[:, 0], ar[:, 1])
        l, u = np.zeros(len(x)), np.zeros(len(x))
        for w in np.unique(y):                                    # her kış, sabitleri o kışı görmeden seçilmiş aralıkla
            a, b, c, d = sec(x[y != w], g[y != w])
            l[y == w], u[y == w] = np.maximum(0, a * x[y == w] - b), c * x[y == w] + d
        yaz("kış dışarıda seçilen", l, u)
    q = (O >= 4)
    print(f"ölçülen 4 cm ve üstü {q.sum()} olay; hesap bunların {(q & (H < 1)).sum()} tanesinde 1 cm'yi bulmadı")
