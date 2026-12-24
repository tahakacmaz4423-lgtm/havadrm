"""Fırtınanın yerdeki en yüksek kalınlığı: haritanın söylediği ile ölçülen. Söylenen aralık buradan gelir (`kar_harita.aralik`).

  python araclar/tutma_firtina.py        # ≈ 15 sn. Örnek: hesaplanan en yüksek örtü ≥ 1 cm olan her olay, ölçülen kar olsun olmasın.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar import erime_olcum as eo, tutma_olcum as to  # noqa: E402
from havadrm.analysis import hourly, kar_harita  # noqa: E402


def olaylar():
    """[(kış, istasyon, hesap cm, ölçülen cm, taze cm, 4 model dönemi mi)]"""
    _, SERI = eo.ciftler()
    L = []
    for y, k, h, mm, w, T, kal, var in SERI:
        T_ = np.nan_to_num(T, nan=9.0)
        i = np.flatnonzero(w >= .02)
        if not len(i):
            continue
        for G in np.split(i, np.flatnonzero(np.diff(i) > 12) + 1):
            a, b = G[0], min(len(w), G[-1] + 25)
            s = slice(a, b)
            d = to.ortu(to.UYG, w[None, s], np.clip(mm - w, 0, None)[None, s], T_[None, s])[0]
            t = [int(x) for x in h[s] + 1 if x % 24 == 6 and int(x) in var]
            if d.max() < .5 or not t:
                continue
            # kıyas aynı anlarda: 06 UTC'ler
            j = [x - 1 - int(h[a]) for x in t]
            m = [kal.get(x, 0) for x in t]
            m = [x if x < 90 else 0 for x in m]
            L.append((y, k, max(d[j]), max(m), 1.18 * w[s].sum(), y >= 2024, float((1.18 * w[s] / (1 + np.exp((T_[s] - 1.02) / .44))).sum())))
    return L


if __name__ == "__main__":
    L = olaylar()
    y, h, g, f, son = (np.array([x[i] for x in L], float) for i in (0, 2, 3, 4, 5))
    print("olay", len(L), "| ölçülen 4 cm+", int((g >= 4).sum()), "| dört modelli dönem", int(son.sum()))
    for a, b in ((.5, 1.5), (1.5, 3), (3, 6), (6, 10), (10, 60)):
        q = (h >= a) & (h < b)
        if q.sum():
            print(f"  hesap {a}–{b}: {q.sum()} olay, hesap ort {h[q].mean():.1f}; ölçülen %10/%25/%50/%75/%90 {np.round(np.quantile(g[q], [.1, .25, .5, .75, .9]), 1)}; ort {g[q].mean():.1f} | taze ort {f[q].mean():.1f}")
    s = np.array([x[6] for x in L])
    q = s >= 1
    for ad, fn in (("saatlik tahminin aralığı", hourly.aralik), ("haritanın aralığı", kar_harita.aralik)):
        A = np.array([fn(x) for x in s])
        for t, m in (("1 cm+", q), ("5 cm+", s >= 5)):
            print(f"  {ad:24s} {t}: {m.sum()} olay, içinde %{100 * np.mean((g >= A[:, 0]) & (g <= A[:, 1]), where=m):.0f}, altında %{100 * np.mean(g < A[:, 0], where=m):.0f}, üstünde %{100 * np.mean(g > A[:, 1], where=m):.0f}, genişlik {np.mean(A[:, 1] - A[:, 0], where=m):.0f} cm")
    U, rng = np.unique(y), np.random.default_rng(0)
    print("\nmerkez değer (kış dışarıda, hesap ya da toplam ≥ 1 cm)")
    q = np.maximum(h, s) >= 1
    A = {"örtü": h, "erimesiz toplam": s, "taze x 0,6": .6 * f}
    for ad, x in list(A.items()):
        d = np.zeros(len(x))
        for w in U:
            e = q & (y != w)
            C = np.arange(.6, 2.6, .05)
            d[y == w] = x[y == w] * C[np.argmin([np.abs(np.sqrt(c * x[e]) - np.sqrt(g[e])).mean() for c in C])]
        A[ad + ", çarpanlı"] = d
    for ad, x in A.items():
        B = [np.concatenate([(np.abs(x - g) - np.abs(h - g))[q & (y == w)] for w in rng.choice(U, len(U))]).mean() for _ in range(1000)]
        print(f"  {ad:26s} hata {np.abs(x - g)[q].mean():.2f}, yanlılık {(x - g)[q].mean():+.2f}, ilişki {np.corrcoef(x[q], g[q])[0, 1]:.2f}; 5 cm+ dedi {(x[q] >= 5).sum()}, tuttu {((x >= 5) & (g >= 5))[q].sum()}, oldu {(g[q] >= 5).sum()}; örtüye göre hata farkı %90 [{np.quantile(B, .05):+.2f}, {np.quantile(B, .95):+.2f}]")
    print("dört modelli olaylar", [(int(a), k, round(float(b), 1), int(c)) for (a, k, b, c, *_ ), s in zip(L, son) if s and (b >= 1 or c >= 3)])
