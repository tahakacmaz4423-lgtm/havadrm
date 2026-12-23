"""Kar beklenen günde, en az bir saat orta ya da yoğun kar (METAR) olur mu? Olasılığın öğrenilmesi ve sınanması.

Öğrenme: 2005–2022 kışları, ERA5 atmosferi, her kış dışarıda. Sınama: 2023/24'ten bu yana gerçek model tahminleri; saatlik olasılıklar da o kışı
görmemiş modelden gelir (model_egitim.py → sinama.npy). Aynı fırtına birkaç havalimanında ayrı satırdır: belirsizlik fırtınalar yeniden örneklenerek ölçülür.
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
from araclar.model_egitim import D, HAVA, KISLAR, ST, AYLAR, eski_kislar, lojistik, saatler, siddet  # noqa: E402
from havadrm.analysis import kendi  # noqa: E402
from havadrm.sources import metar  # noqa: E402

lg = lambda x: np.log(np.clip(x, 1e-3, .999) / (1 - np.clip(x, 1e-3, .999)))


def eski_yer():
    """eski_kislar'ın satırlarının istasyonu, saati ve şiddeti (aynı sırayla)"""
    S = defaultdict(list)
    for s, k in enumerate(ST):
        for y in range(2005, 2023):
            f = D / f"g_{k}_{y}.csv"
            for r in csv.reader(f.open()) if f.exists() else ():
                if (r[1] != "yok" or HAVA[s]) and r[5] and datetime.fromtimestamp(int(r[0]) * 60, timezone.utc).month in AYLAR:
                    S[s, (int(r[0]) - 1) // 60].append((r[1], siddet(r)))
    K = sorted(S)
    return np.array([k[0] for k in K]), np.array([k[1] for k in K]), np.array([metar.ozetle(S[k])[1] for k in K])


def gunler(s, t, T, tur, sid, kis, ok, olay, esik):
    """Kar beklenen (istasyon, gün)ler → [kış, birleşik olasılık, en az bir saat orta/yoğun oldu mu, gün numarası, önce hafif sonra orta/yoğun mu]"""
    G = defaultdict(list)
    for i in np.flatnonzero(ok):
        G[(s[i], (t[i] + 3) // 24)].append(i)
    R = []
    for I in map(np.array, G.values()):
        c = I[(T["karma"][I] >= .5) & (T["kar"][I] >= .5) & (T["yagis"][I] >= esik[I])]
        if len(c):
            I = I[np.argsort(t[I])]
            k, h = np.flatnonzero((sid[I] >= (2 if olay == "orta_kar" else 3)) & (tur[I] >= 2)), np.flatnonzero((sid[I] == 1) & (tur[I] >= 2))
            R.append((kis[I[0]], 1 - np.prod(1 - np.clip(T[olay][c], 0, .99)), len(k) > 0, (t[I[0]] + 3) // 24, len(k) > 0 and len(h) > 0 and h[0] < k[-1]))
    return np.array(R, float)


def firtina(gun):
    """Ardışık günler tek fırtına: istasyon ayırmadan gün numarasından fırtına numarası"""
    u = np.unique(gun)
    return np.cumsum(np.r_[0, np.diff(u) > 1])[np.searchsorted(u, gun)]


def yaz(ad, p, y, gun):
    d = " ".join(f"{p[q].mean():.2f}→{y[q].mean():.2f}({q.sum()})" for a, b in ((0, .2), (.2, .4), (.4, .6), (.6, 1.01)) if (q := (p >= a) & (p < b)).sum() > 4)
    f, g = firtina(gun), np.random.default_rng(0)
    U = [np.flatnonzero(f == k) for k in np.unique(f)]
    be = lambda q: 1 - np.mean((p[q] - y[q]) ** 2) / max(np.var(y[q]), 1e-9)
    B = [be(np.concatenate([U[k] for k in g.integers(0, len(U), len(U))])) for _ in range(1000)]
    print(f"  {ad:22s} istasyon günü {len(y)}, fırtına {len(U)}, orta/yoğun olan {int(y.sum())}, beklenen {p.sum():.1f}, beceri {be(slice(None)):.2f} [%90: {np.quantile(B, .05):.2f}…{np.quantile(B, .95):.2f}] | dediği→olan {d}")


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
    Z4 = np.load(D / "sinama.npy", allow_pickle=True).item()              # her kışın olasılığı ve eşiği, o kışı görmeden
    tur, si2, esk4 = Z4["tur"], Z4["sid"], Z4["esik"].ravel()
    Y = {o: v.ravel() for o, v in Z4["T"].items()}
    ss, tt = (x.ravel() for x in np.meshgrid(np.arange(len(ST)), H, indexing="ij"))
    tur, si2, ok = tur.ravel(), si2.ravel(), np.repeat(HAVA, len(H)) & (tur.ravel() >= 0)
    for o in ("orta_kar", "yogun_kar"):
        R = gunler(s, t, T, a["tur"], sid, a["kis"], HAVA[s], o, np.full(len(t), .4))
        Z, y = np.column_stack([np.ones(len(R)), lg(R[:, 1])]), R[:, 2]
        P = np.concatenate([kendi.sig(Z[R[:, 0] == w] @ lojistik(Z[R[:, 0] != w], y[R[:, 0] != w], lam=1.0)) for w in np.unique(R[:, 0])])
        w = lojistik(Z, y, lam=1.0)
        print(o, "katsayı", np.round(w, 3))
        q = np.concatenate([np.flatnonzero(R[:, 0] == k) for k in np.unique(R[:, 0])])
        yaz("18 kış (ERA5)", P, y[q], R[q, 3])
        R = gunler(ss, tt, Y, tur, si2, np.tile(KIS, len(ST)), ok, o, esk4)
        p = kendi.sig(w[0] + w[1] * lg(R[:, 1]))
        yaz("gerçek tahmin", p, R[:, 2], R[:, 3])
        yaz("  önce hafif, sonra", p, R[:, 4], R[:, 3])
    e = kendi.katsayi()["esik"]
    y0 = ok & (Y["yagis"] >= esk4)
    kar, yag = y0 & (Y["karma"] >= .5) & (Y["kar"] >= .5), y0 & (Y["karma"] < .5)
    print("saatlik simge, gerçek tahmin (yakın: ±3 saat içinde)")
    for ad, sec, o, tr, q in (("kar yağışı ve üstü", kar, "orta_kar", tur >= 2, 2), ("yoğun kar ve üstü", kar, "yogun_kar", tur >= 2, 3),
                              ("yağmur ve üstü", yag, "orta_yagmur", tur == 1, 2), ("şiddetli yağmur", yag, "yogun_yagmur", tur == 1, 3)):
        g = (tr & (si2 >= q)).reshape(len(ST), -1)
        yak = np.zeros(g.shape, bool)
        for i, j in zip(*np.nonzero(g)):
            yak[i, np.abs(H - H[j]) <= 3] = True                          # gerçek saat farkı: kış sınırından taşmaz
        yak = yak.ravel()
        d = sec & (Y[o] >= e[o])
        print(f"  {ad:20s} dendi {d.sum()}, gerçekte {(g.ravel() & sec).sum()}, tam saatinde {g.ravel()[d].mean() if d.any() else 0:.2f}, yakınında {yak[d].mean() if d.any() else 0:.2f} (rastgele {yak[sec].mean():.2f})")
