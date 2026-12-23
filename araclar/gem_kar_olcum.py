"""GEM topluluğu (GEPS8) İstanbul karını eski kışlarda ne kadar bildi? NOAA GEFS ile yan yana, 2001–2016.

  python araclar/gem_kar_olcum.py KLASÖR   # KLASÖR yoksa/eksikse önce indirir (IRI SubX arşivi, 6 paralel istek, ≈ 10 dk), sonra sınar (< 1 dk)
Tahmin: 41K 29D günlük sıcaklık ve yağış. Gerçek: ERA5 kar günleri (data/era5_istanbul_snow.json). Her vade ve model için
aynı lojistik formül; her kış dışarıda bırakılarak sınanır. Beceri: takvim normaline göre Brier kazancı (0 = normalden iyi değil).
Sınır: eski tahminlerde GEM 4 üye (bugün 21), GEFS bugünkünden eski sürüm; ECMWF bu sınamada yok.
"""
import re
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.analysis.climatology import Climatology, load_era5_snow  # noqa: E402

B = "https://iridl.ldeo.columbia.edu/SOURCES/.Models/.SubX"
MODEL = {"GEM": ("ECCC_GEPS8", 2001, 2020), "GEFS": ("EMC_GEFS", 1999, 2016)}
AY = ("1 Jan|31 Jan", "1 Feb|28 Feb", "20 Nov|30 Nov", "1 Dec|31 Dec")
BANT = [(1, 3), (4, 6), (7, 9), (10, 12), (13, 15), (16, 20), (21, 28)]
KIS = range(2001, 2017)                                    # iki modelin ortak kışları (yıl = Ocak'ın yılı)


def indir(job, tur="hindcast"):
    f, m, v, y, ay = job
    if f.exists():
        return
    import httpx
    a, b = (f"({x.replace(' ', '%20')}%20{y})" for x in ay.split("|"))
    u = f"{B}/.{m.replace('_', '/.')}/.{tur}/.{v}/X/29/VALUE/Y/41/VALUE/S/{a}/{b}/RANGEEDGES/dods.dods"
    for k in range(4):
        try:
            r = httpx.get(u, timeout=170, follow_redirects=True)
            r.raise_for_status()
            b = r.content
            i = b.index(b"Data:")
            break
        except (httpx.HTTPError, ValueError) as e:
            err = e
            time.sleep(3 + 5 * k)
    else:
        print("alınamadı", f.name, err)
        return
    dds, i, out = b[:i].decode(), b.index(b"\n", i) + 1, {}
    for ty, n, dim in re.findall(r"(Float32|Int32) (\w+)((?:\[\w+ = \d+\])+);", dds):
        s = [int(x) for x in re.findall(r"= (\d+)", dim)]
        out[n] = np.frombuffer(b, ">f4" if ty == "Float32" else ">i4", int(np.prod(s)), i + 8).reshape(s).astype("f4")
        i += 8 + 4 * int(np.prod(s))
        if len(s) > 1:
            out["boyut"] = np.array(re.findall(r"\[(\w+) =", dim))
    np.savez_compressed(f, **out)


def isler(d: Path):
    return [(d / f"{m}_{v}_{y}_{k}.npz", m, v, y, ay) for m, a, b in MODEL.values() for y in range(a, b + 1) for v in ("tas", "pr") for k, ay in enumerate(AY)]


def oku(d: Path, m, a, b):
    """({başlangıç: (sıcaklık °C[üye, gün], yağış mm/gün[üye, gün])})"""
    out = {}
    for y in range(a, b + 1):
        for k in range(len(AY)):
            z = []
            for v in ("tas", "pr"):
                f = d / f"{m}_{v}_{y}_{k}.npz"
                if not f.exists():
                    break
                q = np.load(f)
                x = np.moveaxis(q[v], [list(q["boyut"]).index(i) for i in "SMLYX"], range(5))[..., 0, 0].astype(float)
                x[np.abs(x) > 1e5] = np.nan
                z.append((q["S"], x))
            if len(z) < 2:
                continue
            for s, t in zip(*z[0]):
                j = np.where(z[1][0] == s)[0]
                if len(j) and np.isfinite(t).any():
                    out[date(1960, 1, 1) + timedelta(int(round(float(s))))] = (t - 273.15, z[1][1][j[0]] * 86400)
    return out


sg = lambda x: 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def ozellik(t, p):
    """[başlangıç, üye] → üyelerin ortalama sıcaklığı, yağışı ve kar yağdırabilecek üye payı (yumuşak eşik)."""
    kar = sg((3.0 - t) / 1.0) * sg((np.log1p(p) - np.log1p(1.0)) * 4)
    return np.stack([t.mean(1), np.log1p(p).mean(1), kar.mean(1)], 1)


def lojistik(X, lo, y, l2=3.0):
    A = np.c_[np.ones(len(X)), X]
    w, R = np.zeros(A.shape[1]), np.diag([0.01] + [l2] * X.shape[1])
    for _ in range(30):
        p = sg(A @ w + lo)
        w += np.linalg.solve((A * (p * (1 - p))[:, None]).T @ A + R, A.T @ (y - p) - R @ w)
    return w


def capraz(X, lo, y, win):
    q = np.empty(len(y))
    for w in np.unique(win):
        m = win != w
        mu, sd = X[m].mean(0), X[m].std(0) + 1e-9
        k = lojistik((X[m] - mu) / sd, lo[m], y[m])
        q[~m] = sg(np.c_[np.ones((~m).sum()), (X[~m] - mu) / sd] @ k + lo[~m])
    return q


def auc(p, y):
    r = np.argsort(np.argsort(p)) + 1
    n = y.sum()
    return (r[y > 0].sum() - n * (n + 1) / 2) / (n * (len(y) - n))


def sina(d: Path):
    snow = load_era5_snow()
    clim = Climatology(snow)
    D = {k: oku(d, *v) for k, v in MODEL.items()}
    for k, v in D.items():
        print(k, len(v), "başlangıç", min(v), max(v), next(iter(v.values()))[0].shape)
    kis = lambda x: x.year + (x.month > 7)

    def tablo(S, n):
        """S: [(gerçek başlangıç, {model: başlangıç})]; vade gerçek başlangıca göre."""
        out = []
        for a, b in BANT:
            rows = {k: [] for k in next(iter(S))[1]}
            Y, L, W, son = [], [], [], []
            for s, M in S:
                for g in range(a, b + 1):
                    v = s + timedelta(g)
                    if v not in snow or v.month not in (12, 1, 2, 3) or kis(v) not in KIS:
                        continue
                    x = {k: [D[k][q][j][:n[k], (v - q).days] for j in (0, 1)] for k, q in M.items()}
                    if not all(np.isfinite(c).all() for q in x.values() for c in q):
                        continue
                    for k in x:
                        rows[k].append(x[k])
                    r = min(max(clim.base_rate(v), 0.002), 0.9)
                    Y.append(float(snow[v])), L.append(r), W.append(kis(v))
            Y, L, W = map(np.array, (Y, L, W))
            X = {k: ozellik(np.array([r[0] for r in v]), np.array([r[1] for r in v])) for k, v in rows.items()}
            if len(X) > 1:
                X["ikisi"] = np.concatenate(list(X.values()), axis=1)
            son = {k: capraz(x, np.log(L / (1 - L)), Y, W) for k, x in X.items()}
            if len(son) > 1:
                son["ortalama"] = np.mean([son[k] for k in M], axis=0)
            out.append((a, b, Y, L, W, son))
        return out

    g = np.random.default_rng(0)

    def bss(p, Y, L, i=slice(None)):
        return 1 - ((p[i] - Y[i]) ** 2).sum() / ((L[i] - Y[i]) ** 2).sum()

    def yaz(T, fark=()):
        for a, b, Y, L, W, son in T:
            wi = {w: np.where(W == w)[0] for w in np.unique(W)}
            bi = [np.concatenate([wi[w] for w in g.choice(list(wi), len(wi))]) for _ in range(600)]
            s = f"  {a:2}–{b:2}. gün n={len(Y):5} kar {int(Y.sum()):4} | " + " | ".join(
                f"{k} {bss(p, Y, L):+.3f} [{np.percentile([bss(p, Y, L, i) for i in bi], 5):+.2f},{np.percentile([bss(p, Y, L, i) for i in bi], 95):+.2f}] auc {auc(p, Y):.2f}" for k, p in son.items())
            for x, y in fark:
                q = [bss(son[x], Y, L, i) - bss(son[y], Y, L, i) for i in bi]
                s += f" | {x}−{y} %90 [{np.percentile(q, 5):+.3f},{np.percentile(q, 95):+.3f}]"
            print(s)

    print("\nHer model kendi başlangıçlarıyla (4'er üye)")
    for k in D:
        print(k)
        yaz(tablo([(s, {k: s}) for s in sorted(D[k])], {k: 4}))
    # aynı günler: GEFS başlangıcı ile aynı gün ya da bir gün önce başlayan GEM (GEM'e avantaj verilmez)
    E = [(s, {"GEFS": s, "GEM": q}) for s in sorted(D["GEFS"]) for q in [next((x for x in (s, s - timedelta(1)) if x in D["GEM"]), None)] if q]
    print(f"\nAynı günler, yan yana ({len(E)} başlangıç; GEM'in {sum(q['GEM'] < s for s, q in E)} tanesi bir gün daha eski)")
    for n in ({"GEFS": 4, "GEM": 4}, {"GEFS": 11, "GEM": 4}):
        print("üye:", n)
        yaz(tablo(E, n), [("GEM", "GEFS"), ("ortalama", "GEFS")])


if __name__ == "__main__":
    k = Path(sys.argv[1] if len(sys.argv) > 1 else ".cache/subx")
    k.mkdir(parents=True, exist_ok=True)
    J = [j for j in isler(k) if not j[0].exists()]
    if J:
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(indir, J))
    sina(k)
