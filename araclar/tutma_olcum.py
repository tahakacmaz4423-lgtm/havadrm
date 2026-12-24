"""Yerdeki kar hesabının ayarı ve sınavı: yağan karın ne kadarı birikir, sonra ne hızla azalır? (`analysis/kar_harita.py`)

  python araclar/tutma_olcum.py        # ≈ 1 dk; girdiler erime_olcum.py ile aynı
Örnek: 06 UTC kalınlığı, yalnız ölçümün iki gün içinde 4 cm'yi bulduğu dönemler (daha küçük kayıtlar güvenilmez: istasyonlar mayısta bile 1–2 cm
yazmış). Hesap kış boyunca saat saat yürür. Sınav: her kış, sabitleri o kışı görmeden seçilmiş hesapla söylenir.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
AD = ("ölçek", "yarı sıcaklık", "genişlik", "oturma", "erime", "yağmur", "şiddet")
UYG = [1.18, 1.02, .44, .01, .04, .2, 0]


def veri():
    from araclar import erime_olcum as eo
    _, SERI = eo.ciftler()
    L = []
    for y, k, h, mm, w, T, kal, var in SERI:
        t = h + 1
        o = np.array([kal.get(int(x), np.nan) if x % 24 == 6 else np.nan for x in t], float)
        bil = np.array([x % 24 == 6 and int(x) in var for x in t])
        o = np.where(bil & np.isnan(o), 0, o)                              # yağış bildirip kalınlık yazmayan gün: sıfır
        gun = [i for i in np.flatnonzero(np.isfinite(o)) if max(kal.get(int(t[i]) + d, 0) if kal.get(int(t[i]) + d, 0) < 90 else 0 for d in (-48, -24, 0, 24)) >= 4 and o[i] < 90]
        if not gun:
            continue
        # dönemlere böl: aradaki boş haftalar hesaba girmesin
        bas = [gun[0]]
        for a, b in zip(gun, gun[1:]):
            if b - a > 120:
                bas.append(b)
        for j, b in enumerate(bas):
            G = [i for i in gun if i >= b and (j + 1 == len(bas) or i < bas[j + 1])]
            s = slice(max(0, b - 96), G[-1] + 1)
            m = np.full(len(t), np.nan)
            m[G] = o[G]
            L.append((y, k, np.nan_to_num(w[s]), np.nan_to_num(np.clip(mm[s] - w[s], 0, None)), np.nan_to_num(T[s], nan=9.0), m[s]))
    n = max(len(x[2]) for x in L)
    dol = lambda i, b: np.stack([np.r_[x[i], np.full(n - len(x[i]), b)] for x in L])
    return np.array([x[0] for x in L]), [x[1] for x in L], dol(2, 0.0), dol(3, 0.0), dol(4, 9.0), dol(5, np.nan)


def ortu(p, w, yag, T):
    olc, t50, gen, otur, erit, yg, sid = p
    ek = olc * w / (1 + np.exp((T - t50 - sid * np.log(np.clip(w, .05, None) / .5)) / max(gen, .1)))
    d, out = np.zeros(len(w)), np.zeros(w.shape)
    for i in range(w.shape[1]):
        er = np.clip(d * (1 - otur) - erit * np.clip(T[:, i], 0, None) - yg * yag[:, i], 0, None)
        d = np.where(w[:, i] >= .02, d + ek[:, i], er)
        out[:, i] = d
    return out


def egit(a):
    V, q, sid = a
    _, _, w, yag, T, o = V
    w, yag, T, o = (x[q] for x in (w, yag, T, o))
    v = np.isfinite(o)

    def f(p):
        if min(p[0], p[2], p[3], p[4], p[5]) < 0 or p[3] > .05 or p[0] > 2 or not sid and p[6]:
            return 1e3
        return np.mean((np.sqrt(ortu(p, w, yag, T)[v]) - np.sqrt(o[v])) ** 2)
    if sid:
        return minimize(f, [1.2, 1.4, .5, .004, .03, .1, .1], method="Nelder-Mead", options={"maxiter": 260, "initial_simplex": None}).x
    g = lambda p: f([*p, 0])
    return np.r_[minimize(g, [1.2, 1.4, .5, .004, .03, .1], method="Nelder-Mead", options={"maxiter": 220}).x, 0]


if __name__ == "__main__":
    V = veri()
    kis, ist, w, yag, T, o = V
    v, U = np.isfinite(o), np.unique(kis)
    print("dönem", len(kis), "| kış", len(U), "| gün", int(v.sum()), "| ölçülen ortalama", round(o[v].mean(), 1), "| 10 cm ve üstü gün", int((o[v] >= 10).sum()))
    J = [(V, np.ones(len(kis), bool), s) for s in (0, 1)] + [(V, kis != y, s) for s in (0, 1) for y in U]
    with ProcessPoolExecutor() as ex:
        R = list(ex.map(egit, J))
    K = np.broadcast_to(kis[:, None], o.shape)[v]
    H = {"ilk hesap": ortu(UYG, w, yag, T)[v]}
    for s, ad in ((0, "yeni"), (1, "yeni + şiddet")):
        print(ad, {a: round(float(x), 3) for a, x in zip(AD, R[s])})
        h = np.zeros(o.shape)
        for y, p in zip(U, R[2 + s * len(U):]):
            h[kis == y] = ortu(p, w[kis == y], yag[kis == y], T[kis == y])
        H[ad] = h[v]
    g = o[v]
    rng = np.random.default_rng(0)
    for ad, h in H.items():
        e = abs(H["ilk hesap"] - g) - abs(h - g)
        B = [np.concatenate([e[K == y] for y in rng.choice(U, len(U))]).mean() for _ in range(1000)]
        d = lambda n: f"{n} cm+: dedi {(h >= n).sum()}, tuttu {((h >= n) & (g >= n)).sum()}, oldu {(g >= n).sum()}"
        print(f"{ad:14s} ort. {h.mean():.1f}, hata {abs(h - g).mean():.2f}, ilişki {np.corrcoef(h, g)[0, 1]:.2f} | {d(1)} | {d(5)} | {d(10)} | kazanç %90 [{np.quantile(B, .05):+.2f}, {np.quantile(B, .95):+.2f}]")
    h = H["yeni"]
    print("ölçülen / hesaplanan dilimleri (hesap ≥ 1 cm)", np.round(np.quantile((g / np.maximum(h, .1))[h >= 1], [.1, .25, .5, .75, .9]), 2))
    for a, b in ((0, .5), (.5, 2), (2, 5), (5, 10), (10, 99)):
        q = (h >= a) & (h < b)
        if q.any():
            print(f"  hesap {a}–{b}: {q.sum()} gün, ölçülen %10/%50/%90", np.round(np.quantile(g[q], [.1, .5, .9]), 1))
