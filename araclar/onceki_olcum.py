"""Saatlik modelin 1 ve 2 gün önceden verilen tahminlerdeki becerisi: yağış, kar, olasılıkların tutması ve yerdeki kar kalınlığı.

  python araclar/onceki_indir.py && python araclar/onceki_olcum.py        # ≈ 1 dk; önce model_egitim.py çalışmış olmalı
Yağış olasılığının vadeye göre düzeltmesini de öğrenir ve yazar (havadrm/data/kendi_model.json, "vade"); sınanan kış hiçbir aşamada yoktur. Yağış, sıcaklık ve nem gerçekten o kadar önce verilmiş tahminlerdir. 850 hPa alanlarının eski tahminleri arşivde yok:
taze alana, o vadenin olağan hatası kadar (`HATA`) 12 saat süren rastgele sapma eklenir; hatasız haliyle de ayrıca sınanır.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar import kalinlik_olcum as ko, model_egitim as me  # noqa: E402
from araclar.onceki_indir import D as DO  # noqa: E402
from havadrm.analysis import hourly, kendi  # noqa: E402

HATA = {1: (1.0, 2.0), 2: (1.5, 3.0)}      # 850 hPa sıcaklığı (°C) ve rüzgar bileşeni (m/s): kısa vadeli tahminlerde olağan hata düzeyi (varsayım)
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))


def onceki(m, H, k):
    """m modelinin k gün önceki yağış, sıcaklık, nemi: {ad: [istasyon, saat]}; H saatleri (h, h+1]"""
    X = {v: np.full((len(me.ST), len(H) + 1), np.nan) for v in ("precipitation", "temperature_2m", "relative_humidity_2m")}
    U = np.concatenate([H, [H[-1] + 1]])
    for f in sorted(DO.glob(f"{m}_*.json")):
        for s, x in enumerate(json.loads(f.read_text())):
            t = np.array([datetime.fromisoformat(z).replace(tzinfo=timezone.utc).timestamp() // 3600 for z in x["hourly"]["time"]]).astype(int)
            for v, d in X.items():
                y = np.array(x["hourly"][f"{v}_previous_day{k}"], float)
                j = np.clip(np.searchsorted(U, t), 0, len(U) - 1)
                q = U[j] == t
                d[s, j[q]] = y[q]
    ard = np.append(np.diff(H) == 1, True)                    # kış sınırında komşu saat yoktur
    son = lambda d: np.where(ard, d[:, 1:], np.nan)
    a = {"mm": son(X["precipitation"]), "t": (X["temperature_2m"][:, :-1] + son(X["temperature_2m"])) / 2,
         "rh": (X["relative_humidity_2m"][:, :-1] + son(X["relative_humidity_2m"])) / 2}
    a["once"], a["sonra"] = np.roll(a["mm"], 1, 1), np.roll(a["mm"], -1, 1)
    return a


def gurultu(rng, sekil, sig, r=np.exp(-1 / 12)):
    e = rng.normal(size=sekil) * np.sqrt(1 - r * r)
    o = np.empty(sekil)
    o[:, 0] = rng.normal(size=sekil[0])
    for i in range(1, sekil[1]):
        o[:, i] = r * o[:, i - 1] + e[:, i]
    return sig * o


def boz(a, k, rng):
    """850 hPa alanlarına vadenin olağan hatasını ekler; hata bütün istasyonlarda ortaktır."""
    n = lambda s: gurultu(rng, (1, a["t"].shape[1]), s)
    st, sw = HATA[k]
    r = np.radians(a["wd850"])
    u, v = -a["ws850"] * np.sin(r) + n(sw), -a["ws850"] * np.cos(r) + n(sw)
    return a | {"t850": a["t850"] + n(st), "ws850": np.hypot(u, v), "wd850": np.degrees(np.arctan2(-u, -v)) % 360}


if __name__ == "__main__":
    H, KIS = me.saatler()
    gun = [datetime.fromtimestamp(h * 3600, timezone.utc).date() for h in H]
    sst = np.array([me.marine.climatology(d) for d in gun])
    tur, sid, _ = me.gozlem(H)
    HD, ESKI = me.hedef(tur, sid, me.HAVA[:, None]), me.eski_kislar()
    A = {m: me.alanlar(m, H, sst) for m in me.MODEL}
    S = np.load(me.D / "sinama.npy", allow_pickle=True).item()
    rng = np.random.default_rng(0)
    V, MM, TT = {}, {}, {}
    AK = {}
    for k in (1, 2):
        T = {m: a | onceki(m, H, k) for m, a in A.items()}
        for m, a in T.items():
            q = np.isfinite(a["mm"]) & np.isfinite(A[m]["mm"])
            print(f"{k} gün önce {m:7s} dolu %{100 * q.mean():.0f} | tazeyle yağış ilişkisi {np.corrcoef(a['mm'][q], A[m]['mm'][q])[0, 1]:.2f}, toplam oranı {a['mm'][q].sum() / A[m]['mm'][q].sum():.2f} | sıcaklık farkı {np.nanmean((a['t'] - A[m]['t'])[q]):+.2f} ± {np.nanstd((a['t'] - A[m]['t'])[q]):.2f}")
        AK[k, "bozuk"], AK[k, "taze"] = {m: boz(a, k, rng) for m, a in T.items()}, T
    AK[0, ""] = A
    for k in (1, 2):                                          # canlıda ICON gelmediğinde kalan üç model
        AK[k, "üçlü"] = {m: a for m, a in AK[k, "bozuk"].items() if m != "ICON"}
    dolu = np.all([sum(np.isfinite(a["mm"] + a["t"]) for a in x.values()) >= len(x) - (len(x) > 3) for x in AK.values()], 0)
    for v, x in AK.items():
        V[v] = {o: np.full(tur.shape, np.nan) for o in kendi.OLAY}
        MM[v], TT[v] = (np.nanmean([a[c] for a in x.values()], 0) for c in ("mm", "t"))
    for y in me.KISLAR:
        w = KIS == y
        m = me.egit(A, HD, np.broadcast_to(~w, tur.shape), ESKI)
        for v, x in AK.items():
            p = kendi.birlestir([kendi.puan({o: z[:, w] for o, z in a.items()}, m) for a in x.values()], m)
            for o in kendi.OLAY:
                V[v][o][:, w] = p[o]
    ok = HD["yagis"][1] & dolu & np.all([np.isfinite(p["yagis"] * p["kar"]) for p in V.values()], 0)
    KK = np.broadcast_to(KIS, tur.shape)
    GG = np.broadcast_to(H // 24, tur.shape)
    B = lambda p, y: float(np.mean((p - y) ** 2))
    print("ortak saat", int(ok.sum()), {y: int((ok & (KK == y)).sum()) for y in me.KISLAR}, "| yağışlı", int((tur[ok] >= 1).sum()), "kar", int((tur[ok] == 3).sum()),
          "karlı gün", len(np.unique(GG[ok & (tur == 3)])))

    def aralik(d, g, n=1000):
        """Günler 3'erlik kümelerle yeniden örneklenir: ortalamanın %90 aralığı"""
        u, i = np.unique(g // 3, return_inverse=True)
        t, c = np.bincount(i, d), np.bincount(i)
        z = rng.integers(0, len(u), (n, len(u)))
        return np.quantile(t[z].sum(1) / c[z].sum(1), [.05, .95])
    DUZ = {}
    for ad, y, f in (("yağış", (tur >= 1) * 1., lambda p: p["yagis"]), ("kar", (tur == 3) * 1., lambda p: p["yagis"] * p["kar"])):
        n = B(y[ok].mean(), y[ok])
        for v, P in V.items():
            p = f(P)
            q = [(a, b) for a, b in ((.02, .1), (.1, .3), (.3, .5), (.5, .7), (.7, 1.01))]
            print(f"{ad:6s} {v[0]} gün {v[1]:6s} beceri {1 - B(p[ok], y[ok]) / n:.3f} | dediği→gerçek", *(f"{p[z].mean():.2f}→{y[z].mean():.2f}({z.sum()})" for a, b in q for z in [ok & (p >= a) & (p < b)] if z.sum() > 20))
            if v[0]:                                            # vadeye göre düzeltme işe yarıyor mu: logit(p) → a + b·logit(p), öteki kışlardan
                d = np.full(p.shape, np.nan)
                kats = []
                for w in me.KISLAR:
                    e, t = ok & (KK != w), ok & (KK == w)
                    c = me.lojistik(np.stack([np.ones(e.sum()), lg(p[e])], -1), y[e], lam=.1)
                    kats.append(np.round(c, 2).tolist())
                    d[t] = kendi.sig(c[0] + c[1] * lg(p[t]))
                kz = (p - y) ** 2 - (d - y) ** 2
                g = aralik(kz[ok], GG[ok]) / n
                if ad == "yağış":
                    DUZ[v] = d
                print(f"         düzeltilirse beceri {1 - B(d[ok], y[ok]) / n:.3f}, kazancın %90 aralığı {g[0]:+.3f} … {g[1]:+.3f}, kazanan kış", sum(kz[ok & (KK == w)].mean() > 0 for w in me.KISLAR), "/ 4", kats)
    for v, d in DUZ.items():
        V[v[0], v[1] + "+düz"] = V[v] | {"yagis": d}
        MM[v[0], v[1] + "+düz"], TT[v[0], v[1] + "+düz"] = MM[v], TT[v]
        kz = (V[v]["yagis"] * V[v]["kar"] - (tur == 3)) ** 2 - (d * V[v]["kar"] - (tur == 3)) ** 2
        print("yağış düzeltmesinin kar becerisine etkisi", v, np.round(aralik(kz[ok], GG[ok]) / B((tur[ok] == 3).mean(), tur[ok] == 3), 3))
    son = {}
    for v, P in V.items():
        s = ok & (P["yagis"] >= S["esik"]) & ((MM[v] >= .05) | (P["yagis"] >= np.maximum(.5, S["esik"])))
        ks = s & (P["karma"] >= .5) & (P["kar"] >= .5)
        z = ok & (tur >= 1)
        son[v] = {"yagis": [int(s.sum()), int((tur[s] >= 1).sum()), int(z.sum())], "kar": [int(ks.sum()), int((tur[ks] >= 2).sum()), int((tur[ok] == 3).sum()), int((tur[ks] == 3).sum())]}
        print(f"{v[0]} gün {v[1]:6s} yağış dedi {s.sum()}, tuttu %{100 * (tur[s] >= 1).mean():.0f}, yakaladı %{100 * s[z].mean():.0f} | kar dedi {ks.sum()}, kar/sulu kar çıktı %{100 * (tur[ks] >= 2).mean():.0f}, kar saatinin yakalananı %{100 * ks[ok & (tur == 3)].mean():.0f}",
              "| kar günü (en az 1 saat): dedi, tuttu, gerçekte", len(a := np.unique(GG[ks])), len(np.intersect1d(a, np.unique(GG[ok & (tur >= 2)]))), len(np.unique(GG[ok & (tur == 3)])))
    # kalınlık: tutma katsayıları da sınanan kış olmadan
    L, E = ko.ornekler({v: (V[v], MM[v], TT[v]) for v in AK})
    k_, g_ = np.array([x[0] for x in L]), np.array([float(x[1]) for x in L])
    W, T = np.stack([x[2] for x in L]), np.stack([x[3] for x in L])
    f = lambda b, W, T: b[0] * (W / (1 + np.exp((T - b[1]) / max(b[2], .15)))).sum(1)

    def egit(q):
        return min((ko.minimize(lambda b: np.mean((np.maximum(f(b, W[q], T[q]), 0) ** .75 - g_[q] ** .75) ** 2), b0, method="Nelder-Mead", options={"maxiter": 500})
                    for b0 in ([1., 1., .5], [1.5, .5, .8])), key=lambda r: r.fun).x
    K = {y: egit(k_ != y) for y in me.KISLAR}
    ort = set.intersection(*({(x[4], x[5]) for x in e} for e in E.values()))
    R = {v: {(x[4], x[5]): (x[0], x[1], float(f(K[x[0]], x[2][None], x[3][None])[0])) for x in e if (x[4], x[5]) in ort} for v, e in E.items()}
    sec = sorted(a for a in ort if any(r[a][2] >= .5 or r[a][1] > 0 for r in R.values()))
    print("kalınlık: kar beklenen ya da kar artan istasyon-gün", len(sec), "| farklı gün", len({a[1] for a in sec}), "| 5 cm ve üstü", sum(R[0, ""][a][1] >= 5 for a in sec))
    for v, r in R.items():
        g, p = (np.array([r[a][i] for a in sec], float) for i in (1, 2))
        ar = np.array([hourly.aralik(x) for x in p])
        z = p >= .5
        print(f"{v[0]} gün {v[1]:6s} hata {np.mean(abs(p - g)):.2f} cm (hep 0 deseydi {g.mean():.2f}) | sapma {np.mean(p - g):+.2f} | 5 cm dedi {int((p >= 5).sum())}, oldu {int((g[p >= 5] >= 5).sum())}, gerçekte {int((g >= 5).sum())}"
              f" | aralık tuttu %{100 * ((g >= ar[:, 0]) & (g <= ar[:, 1]))[z].mean():.0f} ({z.sum()} gün)")
    k = json.loads(kendi.YOL.read_text())
    k["vade"] = [np.round(me.lojistik(np.stack([np.ones(ok.sum()), lg(V[g, "bozuk"]["yagis"][ok])], -1), tur[ok] >= 1., lam=.1), 3).tolist() for g in (1, 2)]
    k["sinama"]["vade"] = [son[g, "bozuk+düz"] for g in (1, 2)]
    kendi.YOL.write_text(json.dumps(k))
    print("yazıldı", k["vade"], k["sinama"]["vade"])
