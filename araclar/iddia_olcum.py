"""Tek tarihe oynasak ne kadar tutar? Üyelerin en çok kar gösterdiği pencere, 2000–2016 kışlarının eski tahminlerinde sınanır.

  python araclar/iddia_olcum.py [.cache/subx]   # veri: gem_kar_olcum.py indirir; < 1 dk
Pencere seçimi: kar gösteren üye payı ile takvim normalinin log-olasılık karışımı (w = üyelerin ağırlığı). İsabet: pencerede ERA5'te en az bir kar günü.
Kıyas: aynı aralıkta yalnız takvime bakıp en karlı pencereyi seçmek ve aynı pencerenin öteki kışlardaki sıklığı.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import gem_kar_olcum as G  # noqa: E402

snow = G.load_era5_snow()
clim = G.Climatology(snow)
lg = lambda p: np.log(np.clip(p, .02, .98) / (1 - np.clip(p, .02, .98)))
ARALIK = [(1, 5), (4, 9), (8, 15), (16, 33)]


def kayit(d, model):
    out = []
    for s, (t, p) in sorted(G.oku(d, *G.MODEL[model]).items()):
        kar = (t <= 2.0) & (p >= 1.0)
        ok = np.isfinite(t).all(1)
        if ok.sum() >= 4:
            out.append((s, kar[ok]))
    return out


def taban(v, n, haric):
    """Aynı takvim penceresinin öteki kışlarda kar görme sıklığı (±7 gün kaydırmalarla)."""
    h = [any(snow.get(date(y + v.year - haric, v.month, min(v.day, 28)) + timedelta(k + i), False) for i in range(n))
         for y in range(1992, 2021) if y != haric for k in (-7, -3, 0, 3, 7)]
    return float(np.mean(h))


if __name__ == "__main__":
    d = Path(sys.argv[1] if len(sys.argv) > 1 else ".cache/subx")
    g, g0 = np.random.default_rng(0), np.random.default_rng(1)
    for model in ("GEFS", "GEM"):
        R = kayit(d, model)
        print(f"\n{model}: {len(R)} rapor; üyelerin kar günü sıklığı {np.mean([k[:, :30].mean() for _, k in R]):.3f}")
        cache = {}
        for a, b in ARALIK:
            for n in (3, 5, 7):
                if b - a + 1 < n + 1:
                    continue
                res = {w: [] for w in (0, .3, .6, 1)}
                for s, k in R:
                    if k.shape[1] <= b:
                        continue
                    kis = s.year + (s.month > 7)
                    V = [i for i in range(a, b - n + 2) if (s + timedelta(i)) in snow and (s + timedelta(i + n)) in snow and (s + timedelta(i)).month in (12, 1, 2)]
                    if len(V) < 2:
                        continue
                    T = [cache.setdefault((s + timedelta(i), n), None) or cache.__setitem__((s + timedelta(i), n), taban(s + timedelta(i), n, kis)) or cache[(s + timedelta(i), n)] for i in V]
                    P = [(k[:, i:i + n].any(1).sum() + .5) / (len(k) + 1) for i in V]
                    for w in res:
                        j = int(np.argmax(w * lg(np.array(P)) + (1 - w) * lg(np.array(T))))
                        hit = any(snow[s + timedelta(V[j] + i)] for i in range(n))
                        yak = any(snow.get(s + timedelta(V[j] + i), False) for i in range(-2, n + 2))
                        res[w].append((kis, hit, T[j], P[j], yak))
                s = f"  {a:2}–{b:2}. gün, {n} günlük pencere (n={len(res[1])}): "
                for w, r in res.items():
                    r = np.array(r, float)
                    s += f" w={w}: tuttu %{100 * r[:, 1].mean():.0f} (normali %{100 * r[:, 2].mean():.0f})"
                r = np.array(res[1], float)
                K = np.unique(r[:, 0])
                bt = [np.mean([x for q in g.choice(K, len(K)) for x in (r[r[:, 0] == q, 1] - r[r[:, 0] == q, 2])]) for _ in range(500)]
                s += f" | w=1 kazanç %90 [{100 * np.percentile(bt, 5):+.0f},{100 * np.percentile(bt, 95):+.0f}] ±2 gün %{100 * r[:, 4].mean():.0f} | "
                for lo, hi in ((0, .3), (.3, .6), (.6, 1.01)):
                    m = (r[:, 3] >= lo) & (r[:, 3] < hi)
                    if m.sum() >= 8:
                        s += f" üye %{100 * lo:.0f}–{100 * min(hi, 1):.0f}: {int(r[m, 1].sum())}/{m.sum()} (nrm %{100 * r[m, 2].mean():.0f})"
                print(s)
    # ters iddia: hiçbir pencerede üyelerin %30'u buluşmuyorsa o dönem gerçekten karsız mı?
    print()
    for model in ("GEFS", "GEM"):
        R = kayit(d, model)
        for a, b in ((1, 5), (1, 9), (1, 15)):
            n = kar = 0
            for s, k in R:
                g = [s + timedelta(i) for i in range(a, b + 1)]
                if g[0].month in (12, 1, 2) and all(x in snow for x in g) and max(k[:, i:i + 3].any(1).mean() for i in range(a, b - 1)) < .3:
                    n, kar = n + 1, kar + any(snow[x] for x in g)
            print(f"{model} {a}–{b}. gün 'kar yok' iddiası: {n} rapor, {n - kar} tanesi doğru (%{100 * (n - kar) / max(n, 1):.0f})")
    # uygulamadaki dönemlerle aynı: her dönemin kendi en karlı 3 günü (senaryo.kademe); iki modelin raporları birlikte
    print("\ndönem | en çok üye payı | rapor | dönemde kar yağmadı | takvim tek başına (öteki kışlar)")
    R = [(s, k) for model in ("GEFS", "GEM") for s, k in kayit(d, model)]
    for a, b in ((1, 5), (6, 9), (10, 15)):
        S = []
        for s, k in R:
            g = [s + timedelta(i) for i in range(a, b + 1)]
            if s.month in (12, 1, 2) and k.shape[1] > b and all(x in snow for x in g):
                S.append((max(k[:, i:i + 3].any(1).mean() for i in range(a, b - 1)), not any(snow[x] for x in g), 1 - taban(g[0], b - a + 1, s.year + (s.month > 7)), s.year + (s.month > 7)))
        S = np.array(S, float)
        for lo, hi in ((0, .15), (.15, .3), (.3, .6), (.6, 1.01)):
            q = (S[:, 0] >= lo) & (S[:, 0] < hi)
            if q.sum() >= 8:
                K = np.unique(S[q, 3])
                B = [np.concatenate([S[q & (S[:, 3] == y), 1] for y in g0.choice(K, len(K))]).mean() for _ in range(500)]
                print(f"  {a:2}–{b:2} | %{100 * lo:.0f}–{100 * min(hi, 1):.0f} | {q.sum():3d} | %{100 * S[q, 1].mean():.0f} [%90: {100 * np.quantile(B, .05):.0f}–{100 * np.quantile(B, .95):.0f}] | %{100 * S[q, 2].mean():.0f}")
