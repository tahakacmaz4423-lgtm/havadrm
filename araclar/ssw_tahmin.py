"""Model SSW'yi kaç gün önceden biliyor? 2000–2019 kışlarının çarşamba GEFSv12 eski tahminleri (11 üye, 35 gün), ERA5 ile.

  python -m araclar.ssw_tahmin indir   # ≈ 15 dk, ≈ 10 GB okur → .cache/ssw/tahmin.npy (yarıda kalırsa sürer)
  python -m araclar.ssw_tahmin         # sınar
Her üyenin 10 hPa 60K kuşak ortalama rüzgarı 2 günde bir okunur; "üye SSW görüyor": bugün batılı olan rüzgar pencere içinde sıfırın altına iniyor.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

C = Path(".cache/ssw")
B = "https://noaa-gefs-retrospective.s3.amazonaws.com/GEFSv12/reforecast"
UYE = ["c00", *(f"p{k:02d}" for k in range(1, 11))]
GUN = np.arange(1, 36, 2)
S = [d for y in range(2000, 2020) for d in (date(y, 1, 1) + timedelta(i) for i in range(365)) if d.weekday() == 2 and (d.month in (1, 2, 11, 12) or (d.month == 3 and d.day <= 10))]


def bir(is_):
    import eccodes as ec
    import httpx
    d, m = is_
    f = C / "gefs" / f"{d:%Y%m%d}_{m}.npy"
    if f.exists():
        return
    out = np.full(len(GUN), np.nan)
    with httpx.Client(timeout=40) as c, ThreadPoolExecutor(9) as ex:
        def al(u, **k):
            for _ in range(4):
                try:
                    r = c.get(u, **k)
                    if r.status_code in (200, 206):
                        return r
                    if r.status_code == 404:
                        return None
                except httpx.HTTPError:
                    pass
            return None
        idx = {}
        for g, ad in (("Days%3A1-10", "ugrd_pres_abv700mb"), ("Days%3A10-35", "ugrd_pres")):
            u = f"{B}/{d.year}/{d:%Y%m%d}00/{m}/{g}/{ad}_{d:%Y%m%d}00_{m}.grib2"
            r = al(u + ".idx")
            L = r.text.splitlines() if r else []
            for i, x in enumerate(L):
                p = x.split(":")
                if p[4] == "10 mb" and p[5].endswith("hour fcst"):
                    idx.setdefault(int(p[5].split()[0]), (u, int(p[1]), int(L[i + 1].split(":")[1]) - 1 if i + 1 < len(L) else ""))

        def u60(k):
            q = idx.get(24 * int(GUN[k]))
            r = q and al(q[0], headers={"Range": f"bytes={q[1]}-{q[2]}"})
            return r.content if r else None
        for k, b in enumerate(ex.map(u60, range(len(GUN)))):
            if b:
                h = ec.codes_new_from_message(b)
                nj, ni = ec.codes_get(h, "Nj"), ec.codes_get(h, "Ni")
                out[k] = ec.codes_get_values(h).reshape(nj, ni)[round(30 / (180 / (nj - 1)))].mean()
                ec.codes_release(h)
    f.parent.mkdir(exist_ok=True)
    np.save(f, out)


def _grup(L):
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(bir, L))


def indir():
    J = [(d, m) for d in S for m in UYE]
    with ProcessPoolExecutor(4) as ex:
        for i, _ in enumerate(ex.map(_grup, [J[k:k + 44] for k in range(0, len(J), 44)])):
            if i % 10 == 9:
                print((i + 1) * 44, "/", len(J), flush=True)
    np.save(C / "tahmin.npy", np.stack([[np.load(C / "gefs" / f"{d:%Y%m%d}_{m}.npy") for m in UYE] for d in S]))


def yukle():
    """(çıkış günleri, u [çıkış, üye, GUN])"""
    return S, np.load(C / "tahmin.npy")


def sina():
    """Üye payı → gerçekleşme. Yalnız bugün batılı olan ve son 20 günde ters dönmemiş çıkışlar; belirsizlik kış kış yeniden örneklenerek."""
    from araclar.ssw_indir import yukle as era
    D = era()
    U = dict(zip(D["gun"], D["u10"]))
    S_, X = yukle()
    r, out = np.random.default_rng(3), {}
    kis = np.array([d.year + (d.month > 6) for d in S_])
    ok = np.array([d in U and all(U.get(d - timedelta(k), 1) > 0 for k in range(20)) and np.isfinite(X[i]).mean() > .9 for i, d in enumerate(S_)])
    print("kullanılan çıkış", ok.sum(), "/", len(S_))
    for a, b in ((1, 15), (16, 25), (26, 35), (1, 35)):
        g = (GUN >= a) & (GUN <= b)
        ters = (np.where(np.isfinite(X), X, 99)[:, :, g] < 0).any(2)
        p = ters.mean(1)
        y = np.array([min([U.get(d + timedelta(int(k)), 99) for k in range(a, b + 1)]) < 0 for d in S_])
        q = ok & (np.array([(d + timedelta(b)).month in (11, 12, 1, 2, 3) for d in S_]))
        baz = y[q].mean()
        kova = []
        s = f"{a}–{b}. gün: olağanı %{100 * baz:.0f} (n={q.sum()}, {y[q].sum()} kez) |"
        for lo, hi in ((0, .001), (.001, .2), (.2, .8), (.8, 1.01)):
            m = q & (p >= lo) & (p < hi)
            if m.any():
                bt = [y[j[m[j]]].mean() for _ in range(400) if m[j := np.concatenate([np.where(kis == w)[0] for w in r.choice(np.unique(kis), len(np.unique(kis)))])].any()]
                kova.append([lo, int(m.sum()), round(float(y[m].mean()), 2), round(float(np.percentile(bt, 10)), 2), round(float(np.percentile(bt, 90)), 2)])
                s += f" pay %{100 * lo:.0f}–{min(100, 100 * hi):.0f}: n={m.sum()} oldu %{100 * y[m].mean():.0f} [{100 * np.percentile(bt, 10):.0f}–{100 * np.percentile(bt, 90):.0f}] |"
        bs, bs0 = np.mean((p[q] - y[q]) ** 2), np.mean((baz - y[q]) ** 2)
        print(s, f"Brier becerisi {1 - bs / bs0:+.2f}")
        out[f"{a}-{b}"] = {"n": int(q.sum()), "olay": int(y[q].sum()), "baz": round(float(baz), 2), "beceri": round(float(1 - bs / bs0), 2), "kova": kova}
    for k in range(0, len(GUN), 2):
        o = np.array([U.get(d + timedelta(int(GUN[k])), np.nan) for d in S_])
        f = np.nanmean(X[:, :, k], 1)
        m = np.isfinite(o) & np.isfinite(f)
        print(f"{GUN[k]:2d}. gün rüzgar: r {np.corrcoef(o[m], f[m])[0, 1]:.2f} kayma {np.mean(f[m] - o[m]):+.1f} m/s hata {np.abs(f[m] - o[m]).mean():.1f}")
    f = Path("havadrm/data/ssw.json")
    d = json.loads(f.read_text())
    d["tahmin"] = out
    f.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    indir() if sys.argv[1:] == ["indir"] else sina()
