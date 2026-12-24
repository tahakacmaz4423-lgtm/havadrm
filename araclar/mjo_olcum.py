"""MJO, haftalar sonraki kıpırdanmayı haber veriyor mu? Kar günü değil, sekiz büyük ölçekli düzenin kurulması sınanır.

  python -m araclar.mjo_olcum          (< 1 dk; veri: .cache/ncep_{z,t}_YIL.npy, BoM RMM)
1. Bileşim: MJO bir faz çiftindeyken (genlik ≥ 1) 1–5 hafta sonra her düzenin haftalık sapması. Rastlantı ölçüsü: aynı takvim günlerine
   başka yılların MJO'su konur (bütün kaydırmalar); düzenler ve gecikmeler arasındaki çoklu bakış, kaydırmalardaki en büyük sapmayla düzeltilir.
2. Hareketli hafta (puan ≥ 4) kaç kat sık geliyor?
3. Sınav: her kış, öteki kışlardan öğrenilen katsayıyla tahmin edilir; takvime göre beceri.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from havadrm.sources import mjo

T = json.load(open("havadrm/data/hareket.json"))["isaret"]
YIL = range(1990, 2026)
GEC = (7, 14, 21, 28, 35)
FAZ = {"1–2": (1, 2), "3–4": (3, 4), "5–6": (5, 6), "7–8": (7, 8)}
ij = lambda a, o: (int((80 - a) / 5), int((o % 360) / 10))


def seri() -> tuple[list[date], dict[str, np.ndarray]]:
    """Günlük, 7 günlük ortalamalı, mevsimi ve doğrusal eğilimi çıkarılmış sapma (sd)"""
    G, Z = [], {k: [] for k in T}
    for y in YIL:
        A = {f: np.load(f".cache/ncep_{f}_{y}.npy").astype(float) for f in "zt"}
        n = min(len(A["z"]), len(A["t"]))
        G += [date(y, 1, 1) + timedelta(i) for i in range(n)]
        for k, s in T.items():
            Z[k].append(sum(w * np.mean([A[s["alan"]][:n, ij(a, o)[0], ij(a, o)[1]] for a, o in p], axis=0) for w, p in s["terim"]))
    doy = np.array([min(d.timetuple().tm_yday, 365) - 1 for d in G])
    kis = np.array([d.month in (12, 1, 2, 3) for d in G])
    for k in T:
        x = np.convolve(np.concatenate(Z[k]), np.ones(7) / 7, "same")
        nrm = np.array([x[doy == i].mean() for i in range(365)])
        x = x - np.convolve(np.r_[nrm[-15:], nrm, nrm[:15]], np.ones(31) / 31, "valid")[doy]
        x -= np.polyval(np.polyfit(np.arange(len(x))[kis], x[kis], 1), np.arange(len(x)))
        Z[k] = x / x[kis].std()
    return G, Z


def main():
    G, Z = seri()
    ix = {d: i for i, d in enumerate(G)}
    R = {r["date"]: r for r in mjo.load()}
    K = list(T)
    X = np.stack([Z[k] for k in K], 1)                                                     # [gün, düzen]
    X = np.c_[X, ((X >= .84) + (X >= 1.28).astype(int)).sum(1)]                            # sonuncusu: uygulamadaki gibi hareket puanı
    ad = K + ["PUAN"]
    snow = set(json.load(open("havadrm/data/era5_istanbul_snow.json"))["snow_days"])
    kar = np.array([any((d + timedelta(i)).isoformat() in snow for i in range(-3, 4)) for d in G], float)
    faz = np.full(len(G), -1)
    for i, d in enumerate(G):
        r = R.get(d)
        if r:
            faz[i] = 0 if r["amp"] < 1 else 1 + (r["phase"] - 1) // 2
    H = np.array([i for i, d in enumerate(G) if d.month in (12, 1, 2) and faz[i] >= -1])   # hedef haftanın ortası
    kis = np.array([G[i].year + (G[i].month == 12) for i in H])
    W = np.unique(kis)
    doy = np.array([(G[i] - date(k - 1, 12, 1)).days for i, k in zip(H, kis)])
    print(f"{len(W)} kış, {len(H)} hedef gün; faz payları", {a: f"%{100 * np.mean(faz[H] == j):.0f}" for j, a in enumerate(["zayıf", *FAZ])})
    # faz tablosu [kış, gün, gecikme]: kaydırma testi için
    F = np.full((len(W), 90, len(GEC)), -1)
    for a, w in enumerate(W):
        for g in range(90):
            for l, L in enumerate(GEC):
                j = ix.get(date(w - 1, 12, 1) + timedelta(g - L))
                F[a, g, l] = faz[j] if j is not None else -1
    Y = np.full((len(W), 90, len(ad) + 1), np.nan)
    a = np.searchsorted(W, kis)
    ok = doy < 90
    Y[a[ok], doy[ok], :-1], Y[a[ok], doy[ok], -1] = X[H][ok], kar[H][ok]
    ad = ad + ["KAR"]
    Y = Y - np.nanmean(Y, axis=0)                                                           # günün kendi normali
    M = np.nan_to_num(Y)

    def bilesim(F, s=slice(None)):
        return np.array([[[M[s][F[s][..., l] == j].mean(0) for l in range(len(GEC))] for j in range(1, 5)]])[0]       # [faz, gecikme, ad]
    B, B1, B2 = bilesim(F), bilesim(F, slice(0, len(W) // 2)), bilesim(F, slice(len(W) // 2, None))
    N = np.stack([bilesim(np.roll(F, k, axis=0)) for k in range(1, len(W))])                # başka yılın MJO'su
    sd = N.std(0)
    z = B / sd
    enb = np.abs(N / sd).reshape(len(N), -1, len(ad))
    print("\nPuan ve kar: MJO fazından sonra normalden fark (parantezde rastlantı ölçüsüyle kaç sd)")
    for n in ("PUAN", "KAR"):
        q = ad.index(n)
        for j, f in enumerate(FAZ):
            print(f"  {n:5} faz {f}: " + "  ".join(f"{L} g {B[j, l, q]:+.2f} ({z[j, l, q]:+.1f})" for l, L in enumerate(GEC)))
    sinir = np.quantile(np.abs(N / sd)[..., :len(K)].reshape(len(N), -1).max(1), .9)
    print(f"\nTek tek düzenler: en az 2 sd ve iki yarıda aynı yönde olanlar (160 bakışın rastgele en büyüğünün %90'lığı {sinir:.1f} sd)")
    say = lambda B, z, B1, B2: (np.abs(z[..., :len(K)]) >= 2) & (np.sign(B1) == np.sign(B2))[..., :len(K)]
    m = say(B, z, B1, B2)
    for j, l, q in zip(*np.where(m)):
        o = np.array([Y[..., q][(F[..., l] == j + 1)]])
        print(f"  faz {list(FAZ)[j]}, {GEC[l]:>2} gün sonra {ad[q]:9} {B[j, l, q]:+.2f} sd ({z[j, l, q]:+.1f}){'  *' if abs(z[j, l, q]) > sinir else ''}  yarılar {B1[j, l, q]:+.2f}/{B2[j, l, q]:+.2f}")
    r = [int(say(n, n / sd, bilesim(np.roll(F, k, 0), slice(0, len(W) // 2)), bilesim(np.roll(F, k, 0), slice(len(W) // 2, None))).sum()) for k, n in enumerate(N, 1)]
    print(f"  sayısı {int(m.sum())}; başka yılların MJO'suyla ortalama {np.mean(r):.1f}, %90'ı ≤ {np.quantile(r, .9):.0f}")

    # --- hareketli hafta (puan ≥ 4) ve karlı hafta kaç kat sık ---
    D = {}
    for n, v in (("hareketli", (X[H][:, -1] >= 4).astype(float)), ("oluk", (X[H][:, K.index("oluk")] >= .84).astype(float)), ("gronland", (X[H][:, K.index("gronland")] >= .84).astype(float)),
                 ("soğuk", (X[H][:, K.index("balkan")] >= .84).astype(float)), ("kar", kar[H])):
        g = np.full((len(W), 90), np.nan)
        g[a[ok], doy[ok]] = v[ok]
        D[n] = g
    print("\nHafta kaç kat sık (gözlenen / o takvim gününün normali; köşeli: rastgele %90 aralığı; sonda iki yarı)")
    grup = {"1–2": (1,), "3–4": (2,), "5–6": (3,), "7–8": (4,), "5–8": (3, 4)}

    def kat(F, g, l, j, s=slice(None)):
        nrm = np.broadcast_to(np.nanmean(g, axis=0), g.shape)
        m = np.isin(F[s][..., l], j) & np.isfinite(g[s])
        return g[s][m].sum() / nrm[s][m].sum() if m.any() else np.nan
    y = len(W) // 2
    for n, g in D.items():
        print(f" {n} (normali %{100 * np.nanmean(g):.0f})")
        for f, j in grup.items():
            s = f"   faz {f}: "
            for l, L in enumerate(GEC):
                x, r = kat(F, g, l, j), np.array([kat(np.roll(F, k, 0), g, l, j) for k in range(1, len(W))])
                q = np.quantile(r, (.05, .95))
                s += f"{L}g {x:.2f}{'!' if not q[0] <= x <= q[1] else ' '}[{q[0]:.2f}–{q[1]:.2f}] {kat(F, g, l, j, slice(0, y)):.2f}/{kat(F, g, l, j, slice(y, None)):.2f}  "
            print(s)
    # --- uygulamadaki kural (analysis/mjo_uyari.py): haftanın ortasından 14 ve 21 gün önceki MJO'nun kolu (faz 1–4: −, 5–8: +, zayıf: 0) toplanır
    k = lambda F, l: np.where(F[..., l] >= 3, 1, np.where(F[..., l] >= 1, -1, 0))
    kural = {"14 ve 21 gün önce": lambda F: np.sign(k(F, 1) + k(F, 2)), "yalnız 21 gün önce": lambda F: k(F, 2)}
    print("\nUygulamanın kuralı: kaç kat sık [rastgele %90] iki yarı, (gün payı)")
    for ad_, kr in kural.items():
        for n in ("oluk", "hareketli", "soğuk", "kar"):
            g = D[n]
            nrm = np.broadcast_to(np.nanmean(g, axis=0), g.shape)

            def kt(Q, i, s=slice(None)):
                m = (Q[s] == i) & np.isfinite(g[s])
                return g[s][m].sum() / nrm[s][m].sum()
            t = f"  {ad_}, {n:9} (normali %{100 * np.nanmean(g):.0f}): "
            for i, et in ((-1, "MJO aleyhte"), (0, "belirsiz"), (1, "MJO lehte")):
                r = [kt(kr(np.roll(F, q, 0)), i) for q in range(1, len(W))]
                t += f"{et} {kt(kr(F), i):.2f} [{np.quantile(r, .05):.2f}–{np.quantile(r, .95):.2f}] {kt(kr(F), i, slice(0, y)):.2f}/{kt(kr(F), i, slice(y, None)):.2f} (%{100 * np.mean(kr(F) == i):.0f})   "
            print(t)
    # --- sınav: 2. ve 3. haftada faz 3–4 sakin, 5–8 hareketli der miydi? Yön öteki kışlardan öğrenilir, normal de.
    print("\nSınav (kış dışarıda, normal de öteki kışlardan): hareketli hafta tahmininde Brier becerisi ve rastgele %90 aralığı")

    def beceri(F, g, l, buz=60):
        A, B0 = 0.0, 0.0
        for w in range(len(W)):
            e = np.arange(len(W)) != w
            nr = np.convolve(np.r_[np.nanmean(g[e], 0)[:7][::-1], np.nanmean(g[e], 0), np.nanmean(g[e], 0)[-7:][::-1]], np.ones(15) / 15, "valid")
            P = nr.copy()
            for j in range(5):
                m = (F[e][..., l] == j) & np.isfinite(g[e])
                bek = np.broadcast_to(nr, g[e].shape)[m].sum()
                P[F[w, :, l] == j] *= (g[e][m].sum() + buz) / (bek + buz)
            f = np.isfinite(g[w])
            A += ((P[f] - g[w][f]) ** 2).sum()
            B0 += ((nr[f] - g[w][f]) ** 2).sum()
        return 1 - A / B0
    for n in ("hareketli", "oluk", "kar"):
        for l, L in enumerate(GEC):
            r = [beceri(np.roll(F, k, 0), D[n], l) for k in range(1, len(W))]
            x = beceri(F, D[n], l)
            print(f"  {n:9} {L:>2} gün: {x:+.4f}  [{np.quantile(r, .05):+.4f} … {np.quantile(r, .95):+.4f}]  rastgeleden iyi olma payı %{100 * np.mean(x > np.array(r)):.0f}")


if __name__ == "__main__":
    sys.exit(main())
