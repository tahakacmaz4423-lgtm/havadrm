"""Kar bir ara kuvvetlenir mi? Gün içinde orta ya da yoğun kar (METAR) olasılığının öğrenilmesi ve sınanması.

Öğrenme: 2005–2022 kışları, ERA5 atmosferi, her kış dışarıda. Sınama: 2023/24'ten bu yana gerçek model tahminleri (o kışlar öğrenmede yok).
Ayrıca saatlik kar ve yağmur simgesinin ne sıklıkta söylendiğini gerçekle kıyaslar.
Kullanım: python3 -W ignore araclar/siddet_olcum.py      (≈ 15 sn; veri: araclar/model_indir.py, araclar/era5_indir.py)
"""
import csv
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar.model_egitim import D, HAVA, KISLAR, MODEL, ST, alanlar, eski_kislar, gozlem, lojistik, saatler, siddet  # noqa: E402
from havadrm.analysis import kendi  # noqa: E402
from havadrm.sources import marine  # noqa: E402

lg = lambda x: np.log(np.clip(x, 1e-3, .999) / (1 - np.clip(x, 1e-3, .999)))


def eski_yer():
    """eski_kislar'ın satırlarının istasyonu, saati ve şiddeti (aynı sırayla)"""
    S = {}
    for s, k in enumerate(ST):
        for y in range(2005, 2023):
            f = D / f"g_{k}_{y}.csv"
            for r in csv.reader(f.open()) if f.exists() else ():
                if (r[1] != "yok" or HAVA[s]) and r[5]:
                    q = (s, (int(r[0]) - 1) // 60)
                    S[q] = max(S.get(q, 0), siddet(r))
    K = sorted(S)
    return np.array([k[0] for k in K]), np.array([k[1] for k in K]), np.array([S[k] for k in K])


def gunler(s, t, T, tur, sid, kis, ok, olay):
    """Kar beklenen (istasyon, gün)ler → [kış, birleşik olasılık, gerçekten kuvvetlendi mi]"""
    G = defaultdict(list)
    for i in np.flatnonzero(ok):
        G[(s[i], (t[i] + 3) // 24)].append(i)
    R = []
    for I in map(np.array, G.values()):
        c = I[(T["karma"][I] >= .5) & (T["kar"][I] >= .5) & (T["yagis"][I] >= .4)]
        if len(c):
            R.append((kis[I[0]], 1 - np.prod(1 - np.clip(T[olay][c], 0, .99)), ((sid[I] >= (2 if olay == "orta_kar" else 3)) & (tur[I] >= 2)).any()))
    return np.array(R, float)


def yaz(ad, p, y):
    d = " ".join(f"{p[q].mean():.2f}→{y[q].mean():.2f}({q.sum()})" for a, b in ((0, .2), (.2, .4), (.4, .6), (.6, 1.01)) if (q := (p >= a) & (p < b)).sum() > 4)
    print(f"  {ad:22s} gün {len(y)}, kuvvetlenen {int(y.sum())}, beklenen {p.sum():.1f}, beceri {1 - np.mean((p - y) ** 2) / np.var(y):.2f} | dediği→olan {d}")


if __name__ == "__main__":
    X, HD, a = eski_kislar()
    s, t, sid = eski_yer()
    T = {o: np.full(len(t), np.nan) for o in kendi.OLAY}
    for w in np.unique(a["kis"]):
        for o, g in kendi.OLAY.items():
            y, v = HD[o]
            q = (a["kis"] != w) & v & np.isfinite(X[g]).all(-1)
            m = a["kis"] == w
            T[o][m] = kendi.sig(X[g][m] @ lojistik(X[g][q], y[q].astype(float)))
    H, KIS = saatler()
    sst = np.array([marine.climatology(datetime.fromtimestamp(h * 3600, timezone.utc).date()) for h in H])
    tur, si2, _ = gozlem(H)
    Y = {o: v.ravel() for o, v in kendi.birlestir([kendi.puan(alanlar(m, H, sst)) for m in MODEL]).items()}
    ss, tt = (x.ravel() for x in np.meshgrid(np.arange(len(ST)), H, indexing="ij"))
    tur, si2, ok = tur.ravel(), si2.ravel(), np.repeat(HAVA, len(H)) & (tur.ravel() >= 0)
    for o in ("orta_kar", "yogun_kar"):
        R = gunler(s, t, T, a["tur"], sid, a["kis"], HAVA[s], o)
        Z, y = np.column_stack([np.ones(len(R)), lg(R[:, 1])]), R[:, 2]
        P = np.concatenate([kendi.sig(Z[R[:, 0] == w] @ lojistik(Z[R[:, 0] != w], y[R[:, 0] != w], lam=1.0)) for w in np.unique(R[:, 0])])
        w = lojistik(Z, y, lam=1.0)
        print(o, "katsayı", np.round(w, 3))
        yaz("18 kış (ERA5)", P, np.concatenate([y[R[:, 0] == k] for k in np.unique(R[:, 0])]))
        R = gunler(ss, tt, Y, tur, si2, np.tile(KIS, len(ST)), ok, o)
        yaz("4 kış, gerçek tahmin", kendi.sig(w[0] + w[1] * lg(R[:, 1])), R[:, 2])
    e = kendi.katsayi()["esik"]
    y0 = ok & (Y["yagis"] >= e["yagis"])
    kar, yag = y0 & (Y["karma"] >= .5) & (Y["kar"] >= .5), y0 & (Y["karma"] < .5)
    print("saatlik simge, 4 kış (yakın: ±3 saat içinde)")
    for ad, sec, o, tr, q in (("kar yağışı ve üstü", kar, "orta_kar", tur >= 2, 2), ("yoğun kar ve üstü", kar, "yogun_kar", tur >= 2, 3),
                              ("yağmur ve üstü", yag, "orta_yagmur", tur == 1, 2), ("şiddetli yağmur", yag, "yogun_yagmur", tur == 1, 3)):
        g = (tr & (si2 >= q)).reshape(len(ST), -1)
        yak = np.max([np.roll(g, k, 1) for k in range(-3, 4)], 0).ravel()
        d = sec & (Y[o] >= e[o])
        print(f"  {ad:20s} dendi {d.sum()}, gerçekte {(g.ravel() & sec).sum()}, tam saatinde {g.ravel()[d].mean() if d.any() else 0:.2f}, yakınında {yak[d].mean() if d.any() else 0:.2f} (rastgele {yak[sec].mean():.2f})")
