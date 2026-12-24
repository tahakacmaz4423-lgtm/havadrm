"""SSW (ani stratosfer ısınması) sonrasında İstanbul'da ne oldu? ERA5, 1959–2026 kışları.  → havadrm/data/ssw.json

  python -m araclar.ssw_olcum      # veri: araclar/ssw_indir.py; < 1 dk
Olay: Charlton ve Polvani (2007). 10 hPa, 60K kuşak ortalama rüzgar Kasım–Mart'ta batılıdan doğuluya döner; rüzgar en az 20 gün
batılı kalmadan yeni olay sayılmaz; Nisan sonuna dek en az 10 gün batılıya dönmeyen, kışın son ısınmasıdır ve sayılmaz.
Tür: uygulamanın vorteks momentleriyle (analysis/polar.py). Sapmalar, eğilimi çıkarılmış günlük normaldendir.
Rastlantı sınaması: aynı takvim günleri, rastgele başka kışlardan 5000 kez çekilir.
"""
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from araclar.ssw_indir import KJ, KLA, KLO, S13, yukle
from havadrm.analysis import polar
from havadrm.analysis.ssw import BLOK, ETKI_PEN, ILK

PEN = [(0, 9), (10, 29), (30, 44), (45, 60)]
R = np.random.default_rng(7)


def sapma(x, gun, kis):
    """Günlük normal (±15 gün yumuşak) ve kışlar arası doğrusal eğilim çıkarılır"""
    dn = np.array([(d - date(d.year - (d.month < 7), 10, 1)).days for d in gun])
    dn = np.minimum(dn, 211)
    s = x.reshape(len(x), -1).astype(float)
    ok = np.isfinite(s).all(1)
    c = np.stack([s[ok & (np.abs(dn - k) <= 10)].mean(0) for k in range(212)])
    c = np.stack([c[max(0, k - 5):k + 6].mean(0) for k in range(212)])
    a = s - c[dn]
    t = (kis - kis.mean()) / 10
    w = ok[:, None] * np.ones((1, a.shape[1]))
    e = (np.nan_to_num(a) * t[:, None] * w).sum(0) / ((t ** 2)[:, None] * w).sum(0)
    return (a - t[:, None] * e).reshape(x.shape), e.reshape(x.shape[1:]), c


def olaylar(u, gun, kis):
    E, son = [], []
    for y in np.unique(kis):
        i = np.where(kis == y)[0]
        v = u[i]
        k = next((j for j, q in enumerate(i) if gun[q].month == 11), 0)
        while k < len(i):
            if v[k] < 0 and k and v[k - 1] >= 0 and gun[i[k]].month in (11, 12, 1, 2, 3):
                bat = v[k:] >= 0                                          # sonrası: en az 10 gün kesintisiz batılı mı
                uz = max((len(s) for s in "".join("1" if b else "0" for b in bat).split("0")), default=0)
                (E if uz >= 10 else son).append(int(i[k]))
                if uz < 10:
                    break
                n = 0
                while k < len(i) and n < 20:
                    n = n + 1 if v[k] >= 0 else 0
                    k += 1
                continue
            k += 1
    return E, son


def tur(z10, i):
    m = polar.moments(z10[max(0, i - 10):i + 11].astype(float))
    ar = np.nan_to_num(m["ar"])
    return "bölünme" if (ar > polar.SPLIT_AR).sum() >= 3 else "kayma", float(ar.max()), float(np.nanmin(m["clat"])), float(m["clon"][min(10, len(ar) - 1)])


def nokta(x, la, lo):
    """kaba ızgarada çift doğrusal ara değer"""
    j, i = (la - KLA[KJ[0]]) / (KLA[1] - KLA[0]), (lo % 360) / 5.625
    a, b = int(j), int(i)
    f, g = j - a, i - b
    b2 = (b + 1) % 64
    return (1 - f) * ((1 - g) * x[..., a, b] + g * x[..., a, b2]) + f * ((1 - g) * x[..., a + 1, b] + g * x[..., a + 1, b2])


def kutu(x, g, k, b, d):
    la, lo = KLA[KJ], (KLO + 180) % 360 - 180
    w = ((la >= g) & (la <= k))[:, None] * ((lo >= b) & (lo <= d))[None] * np.cos(np.radians(la))[:, None]
    return (x * w).sum((-2, -1)) / w.sum()


def hazirla():
    D = yukle()
    gun = D["gun"]
    kis = np.array([d.year + (d.month > 6) for d in gun])
    S = {"u10": sapma(D["u10"], gun, kis)[0], "kutup": sapma(D["kutup"], gun, kis)[0]}
    for f in ("z500", "t850", "msl"):
        S[f], S[f + "_e"], _ = sapma(D[f], gun, kis)
    kar = json.load(open(".cache/kar_kaydi.json"))
    S["kar"] = np.array([kar.get(d.isoformat(), 0) >= 1 for d in gun], float)
    S["ist"], S["tr"] = nokta(S["t850"], 41, 29), kutu(S["t850"], 36, 43, 25, 40)
    S["avr"], S["isk"] = kutu(S["t850"], 47, 56, 0, 30), kutu(S["t850"], 58, 70, 5, 35)
    return D, gun, kis, S


def pencere(x, i, a, b, ilk):
    """i. günden a…b gün sonrasının ortalaması; kışın sonunu aşarsa NaN (en az yarısı olmalı)"""
    q = np.arange(i + a, i + b + 1)
    q = q[(q < len(x)) & (q >= 0)]
    q = q[ilk[q] == ilk[i]]
    return np.nanmean(x[q]) if 2 * len(q) > b - a else np.nan


def bilesim(S, gun, kis, I, ad=("ist", "tr", "avr", "isk", "kar"), n=3000):
    """{alan: [(pencere ortalaması, rastlantı p'si, olay sayısı)]}; karşılaştırma aynı takvim günlerinin öteki kışları"""
    yer = {d: j for j, d in enumerate(gun)}
    Y = np.unique(kis)

    def kaydir(i, y):
        d = gun[i]
        return yer.get(date(int(y) - (d.month > 6), d.month, min(d.day, 28)))
    out = {}
    for f in ad:
        r = []
        for a, b in PEN:
            g = np.array([pencere(S[f], i, a, b, kis) for i in I])
            tum = [np.array([v for y in Y if y != kis[i] and (j := kaydir(i, y)) is not None and np.isfinite(v := pencere(S[f], j, a, b, kis))]) for i in I]
            ok = [k for k in range(len(I)) if np.isfinite(g[k])]
            ort = np.mean([tum[k].mean() for k in ok])
            rs = np.mean([R.choice(tum[k], n) for k in ok], axis=0)
            m = g[ok].mean()
            r.append((float(m), float(ort), float((np.abs(rs - ort) >= abs(m - ort)).mean()), len(ok)))
        out[f] = r
    return out


def takvim(S, gun, kis, E, n=5000):
    """Etki ne zaman yere iner ve o dönemlerde İstanbul'da kar yağdı mı.

    yer: kutup üstünde yer basıncının (1000 hPa yüksekliği, 65–90K) sapması [sd, rastlantı p'si], ETKI_PEN dönemlerinde.
    kar: 1 Ekim'den gün sayısına göre, o günden başlayan dönemde en az bir karlı gün görülen kışların payı (SSW olsun olmasın, ±10 gün)."""
    z = S["kutup"][:, S13.index(1000)] / np.nanstd(S["kutup"][:, S13.index(1000)])
    yer, Y, r = {d: j for j, d in enumerate(gun)}, np.unique(kis), np.random.default_rng(1)
    kay = lambda i, y: yer.get(date(int(y) - (gun[i].month > 6), gun[i].month, min(gun[i].day, 28)))
    Z = []
    for a, b in ETKI_PEN:
        f = lambda i: np.nan if i is None else pencere(z, i, a, b, kis)
        g = np.array([f(i) for i in E])
        tum = [np.array([v for y in Y if y != kis[i] and np.isfinite(v := f(kay(i, y)))]) for i in E]
        ok = np.where(np.isfinite(g))[0]
        rs, o = np.mean([r.choice(tum[j], n) for j in ok], axis=0), np.mean([tum[j].mean() for j in ok])
        Z.append([round(float(g[ok].mean() - o), 2), round(float((np.abs(rs - o) >= abs(g[ok].mean() - o)).mean()), 3)])
    dn = np.array([(d - date(d.year - (d.month < 7), 10, 1)).days for d in gun])
    K = []
    for a, b in ETKI_PEN + [ILK]:
        v = np.array([np.nan if i + b >= len(kis) or kis[i + b] != kis[i] else float(np.nansum(S["kar"][i + a:i + b + 1]) > 0) for i in range(len(kis))])
        K.append([None if not np.isfinite(q := v[np.abs(dn - k) <= 10]).any() else round(float(np.nanmean(q)), 2) for k in range(212)])
    print("kutupta yer basıncı", Z)
    return {"pen": [list(x) for x in ETKI_PEN], "ilk": list(ILK), "yer": Z, "kar": K}


def bloklar(S, gun, kis, E, n=2000):
    """SSW'den sonraki 5–45. günlerde yedi günlük blok yerine göre İstanbul. Aralıklar kışları yeniden örnekleyerek (%80)."""
    h = lambda x: np.array([pencere(x, i, -3, 3, kis) for i in range(len(x))])
    T, z = h(S["ist"]), {k: h(kutu(S["z500"], *b)) for k, b in BLOK.items()}
    ay = np.array([d.month in (11, 12, 1, 2, 3) for d in gun])
    kisay = np.array([d.month in (12, 1, 2) for d in gun])
    son = np.zeros(len(gun), bool)
    for i in E:
        q = np.arange(i + 5, min(i + 46, len(gun)))
        son[q[kis[q] == kis[i]]] = True
    kar = np.array([np.nanmax(S["kar"][max(0, i - 3):i + 4]) for i in range(len(gun))])
    sd, st = {k: float(np.nanstd(v[ay])) for k, v in z.items()}, T[ay].std()
    g, k = (z[a] >= .75 * sd[a] for a in ("gronland", "isk"))
    Y, out = np.unique(kis), {"sd": {a: round(v, 1) for a, v in sd.items()}}
    for ad, m in (("ssw", son & ay), ("diger", ~son & ay)):
        m = m & np.isfinite(T)
        for grup, q in (("gronland", g & ~k), ("isk", k & ~g), ("ikisi", g & k), ("yok", ~g & ~k)):
            q = q & m
            yer = {y: np.where(q & (kis == y))[0] for y in Y}
            v = lambda j: (T[j].mean(), (T[j] <= -.75 * st).mean(), (T[j] >= .75 * st).mean(), kar[j[kisay[j]]].mean() if kisay[j].any() else np.nan)
            B = np.array([v(j) for _ in range(n if ad == "ssw" else 0) if len(j := np.concatenate([yer[y] for y in R.choice(Y, len(Y))]))])
            a = [round(float(x), 2) for x in v(np.where(q)[0])]
            out[f"{ad}_{grup}"] = {"gun": round(float(q.sum() / m.sum()), 2), "kis": sum(len(x) > 0 for x in yer.values()), "t": a[0], "soguk": a[1], "ilik": a[2], "kar": a[3]}
            if len(B):
                out[f"{ad}_{grup}"]["aralik"] = {x: [round(float(np.nanpercentile(B[:, i], q_)), 2) for q_ in (10, 90)] for i, x in ((0, "t"), (1, "soguk"), (3, "kar"))}
            print(ad, grup, out[f"{ad}_{grup}"])
    return out


def yaz(ad, B):
    print(f"\n== {ad} (n={B['ist'][0][3]})   pencere: " + "  ".join(f"{a}–{b}. gün" for a, b in PEN))
    for f, r in B.items():
        print(f"  {f:4s}", "  ".join((f"{m / max(o, 1e-9):5.2f} kat" if f == "kar" else f"{m - o:+5.1f}°   ") + f" p={p:.2f}" for m, o, p, n in r))


def main():
    D, gun, kis, S = hazirla()
    E, son = olaylar(D["u10"], gun, kis)
    i150, i1000 = S13.index(150), S13.index(1000)
    sd = {k: np.nanstd(S["kutup"][:, k]) for k in (i150, i1000)}
    K = {}
    for i in E:
        t = tur(D["z10"], i)
        al = lambda k, a, b: pencere(S["kutup"][:, k], i, a, b, kis) / sd[k]
        K[i] = {"tur": t[0], "ar": t[1], "enlem": t[2], "once": al(i150, -20, -1), "erken": al(i150, 3, 12), "alt": al(i150, 8, 40), "yer": al(i1000, 8, 40)}
        w = lambda a, b: pencere(S["ist"], i, a, b, kis)
        n = lambda a, b: int(np.nansum(S["kar"][i + a:i + b + 1]))
        print(gun[i], f"{t[0]:8s} oran {t[1]:.1f} enlem {t[2]:.0f} | 150 hPa: önce {K[i]['once']:+.1f} 3–12 {K[i]['erken']:+.1f} 8–40 {K[i]['alt']:+.1f} | yer {K[i]['yer']:+.1f} | İst 0–9 {w(0, 9):+.1f} 10–19 {w(10, 19):+.1f} 20–29 {w(20, 29):+.1f} 30–44 {w(30, 44):+.1f} 45–60 {w(45, 60):+.1f} | kar günü 0–30: {n(0, 30)} 31–60: {n(31, 60)}")
    G = {"hepsi": E, "bölünme": [i for i in E if K[i]["tur"] == "bölünme"], "kayma": [i for i in E if K[i]["tur"] == "kayma"],
         "indi (150 hPa 3–12. gün ≥ +0,5 sd)": [i for i in E if K[i]["erken"] >= .5], "inmedi": [i for i in E if K[i]["erken"] < .5],
         "Kasım–Ocak": [i for i in E if gun[i].month in (11, 12, 1)], "Şubat–Mart": [i for i in E if gun[i].month in (2, 3)],
         "1959–1990": [i for i in E if kis[i] <= 1990], "1991–2026": [i for i in E if kis[i] > 1990]}
    B = {ad: bilesim(S, gun, kis, I) for ad, I in G.items()}
    for ad, x in B.items():
        yaz(ad, x)
    BL, TK = bloklar(S, gun, kis, E), takvim(S, gun, kis, E)
    # uygulamanın bugünkü değeri ölçeceği normaller: 1 Ekim'den gün sayısıyla, eğilim 2027'ye taşınmış
    _, e, c = sapma(D["u10"][:, None], gun, kis)
    _, ek, ck = sapma(D["kutup"], gun, kis)
    t27 = (2027 - kis.mean()) / 10
    baz = {}
    for ay in (11, 12, 1, 2, 3):
        g = [j for j, d in enumerate(gun) if d.month == ay and np.all(D["u10"][max(0, j - 20):j + 1] > 0)]
        baz[ay] = [round(float(np.mean([any(j < i <= j + n for i in E) for j in g])), 2) for n in (15, 35)]
    m = polar.moments(D["z10"].astype(float))["u60"] - D["u10"]
    al = np.abs(D["u10"]) < 15
    p = lambda ad, f: [[round(m_ / max(o, 1e-9) if f == "kar" else m_ - o, 2), round(q, 2)] for m_, o, q, _ in B[ad][f]]
    doc = {"kaynak": "ERA5, Ekim 1959 – Nisan 2026 (araclar/ssw_olcum.py)", "kis": int(len(np.unique(kis))),
           "normal": {"u10": [round(float(x), 1) for x in c[:, 0] + e[0] * t27], "z150": [round(float(x)) for x in ck[:, i150] + ek[i150] * t27], "z150sd": round(float(sd[i150]))},
           "geo": round(float(m[al].mean()), 1), "baz": baz, "pencere": [list(x) for x in PEN], "blok": BL, "takvim": TK,
           "sonra": {ad: {"n": len(G[ad]), **{f: p(ad, f) for f in ("ist", "tr", "kar")}} for ad in G},
           "olay": [{"d": gun[i].isoformat(), "tur": K[i]["tur"], "enaz": round(float(D["u10"][i:i + 20].min())), "indi": bool(K[i]["erken"] >= .5),
                     "t": [None if not np.isfinite(v := pencere(S["ist"], i, a_, b_, kis)) else round(float(v), 1) for a_, b_ in PEN],
                     "kar": [int(np.nansum(S["kar"][i + a_:i + b_ + 1])) for a_, b_ in ((0, 30), (31, 60))],
                     "karli": [int(k) for k in range(63) if i + k < len(kis) and kis[i + k] == kis[i] and S["kar"][i + k] > 0]} for i in E]}
    f = Path("havadrm/data/ssw.json")
    eski = json.loads(f.read_text()) if f.exists() else {}
    doc["tahmin"] = eski.get("tahmin")                                                  # araclar/ssw_tahmin.py yazar
    f.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    print("\nbaz", baz, "geo", doc["geo"], "z150sd", doc["normal"]["z150sd"], f.stat().st_size, "bayt")


if __name__ == "__main__":
    main()
