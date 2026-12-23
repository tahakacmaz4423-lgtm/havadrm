"""ECMWF topluluğu İstanbul karını eski kışlarda ne kadar bildi? 2016–2024 (WeatherBench 2 açık arşivi, 50 üyeden 20'si).

  python araclar/ecmwf_kar_olcum.py KLASÖR [indir]     # indirme ≈ 5–10 dk (≈ 15 GB; dosyalardan yalnız İstanbul blokları), sınama < 1 dk
Tahmin: 41K 29D noktasında günlük (UTC) yağış ve gün ortası (12 UTC) 850 hPa sıcaklığı.
"""
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

U = "https://storage.googleapis.com/weatherbench2/datasets/ifs_ens/2016-2024-1440x721.zarr"
NY, NX = 721, 1440
UYE = sorted({*range(0, 50, 5), *range(2, 50, 5)})                     # 20 üye
GUN = (1, 3, 5, 7, 9, 12, 14)                                          # vade: başlangıçtan sonraki gün
IY, IX = round((41.0 + 90) / 0.25), round(29.0 / 0.25)
KIS = range(2016, 2025)
GE = (("EMC_GEFS", 2018, 2020), ("EMC_GEFSv12", 2021, 2022))


def tarihler():
    out = []
    for y in KIS:
        a, b = date(y - 1, 12, 1), date(y, 3, 12)
        out += [a + timedelta(k) for k in range(0, (b - a).days, 4) if a + timedelta(k) >= date(2016, 1, 1)]
    return out


def bloklar(istemci, u, yerler):
    """Sıkıştırılmış dosyanın (blosc) yalnız gereken bloklarını indirip istenen float32 değerleri döndürür."""
    import numcodecs.blosc as nb

    def rg(a, n):
        for k in range(5):
            try:
                r = istemci.get(u, headers={"Range": f"bytes={a}-{a + n - 1}"})
                if r.status_code == 206:
                    return r.content
                if r.status_code == 404:
                    raise FileNotFoundError(u)
            except FileNotFoundError:
                raise
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1 + 2 * k)
        raise OSError(u)
    h = rg(0, 16 + 4 * 1300)
    nby, bs, cb = struct.unpack("<III", h[4:16])
    n = -(-nby // bs)
    st = np.frombuffer(h, "<i4", n, 16)
    sira = np.sort(st)
    son = {int(a): int(b) for a, b in zip(sira, [*sira[1:], cb])}
    ist = {}
    for y in yerler:
        ist.setdefault(4 * y // bs, []).append(y)

    def blok(k):
        a = int(st[k])
        ham = rg(a, son[a] - a)
        boy = min(bs, nby - k * bs)
        tek = h[:4] + struct.pack("<III", boy, bs if boy == bs else boy, 20 + len(ham)) + struct.pack("<i", 20) + ham
        v = np.frombuffer(nb.decompress(tek), "<f4")
        return {y: float(v[y - k * bs // 4]) for y in ist[k]}
    out = {}
    for d in istemci.havuz.map(blok, ist):
        out.update(d)
    return [out[y] for y in yerler]


def bir(job):
    import httpx
    d, klasor = job
    f = Path(klasor) / f"{d}.npy"
    if f.exists():
        return 0
    i = (d - date(2016, 1, 1)).days * 2
    c = httpx.Client(timeout=60, limits=httpx.Limits(max_connections=24))
    c.havuz = ThreadPoolExecutor(20)
    out = np.full((len(GUN), 2, len(UYE)), np.nan)
    for g, k in enumerate(GUN):
        s = 4 * (k + 1)                                                # 24 saatlik yağış: gün sonunda biten dönem
        try:
            out[g, 0] = bloklar(c, f"{U}/total_precipitation_24hr/{i}.0.{s}.0.0", [(m * NY + IY) * NX + IX for m in UYE])
            out[g, 1] = bloklar(c, f"{U}/temperature/{i}.0.{s - 2}.0.0.0", [((m * 3 + 2) * NY + IY) * NX + IX for m in UYE])
        except FileNotFoundError:                                      # arşivde eksik alan: o vade boş kalır
            pass
    np.save(f, out)
    return 1


def indir(klasor, T=None, n_is=4):
    T, t0 = T or tarihler(), time.time()
    with ProcessPoolExecutor(n_is) as ex:
        for n, _ in enumerate(ex.map(bir, [(d, klasor) for d in T]), 1):
            if n % 8 == 0:
                print(n, "/", len(T), round(time.time() - t0), "sn", flush=True)


def sina(klasor):
    """Her kış dışarıda: ortak lojistik formül (GEM/GEFS sınamasıyla aynı) ve üyelerin ham payı."""
    from araclar.gem_kar_olcum import auc, capraz, sg
    from havadrm.analysis.climatology import Climatology, load_era5_snow
    clim = Climatology({d: v for d, v in load_era5_snow().items() if d.year < 2016})
    F = {date.fromisoformat(f.stem): np.load(f) for f in sorted(Path(klasor).glob("*.npy"))}
    print("başlangıç", len(F), "dolu alan %", round(100 * np.mean([np.isfinite(a).all() for x in F.values() for a in x])))
    for ad, y in gercek().items():
        print(f"\n{ad}")
        for g, k in enumerate(GUN):
            R = [(d, a[g, 0] * 1000, a[g, 1] - 273.15) for d, a in F.items() if d + timedelta(k) in y and np.isfinite(a[g]).all()]
            pr, tc = (np.array([r[i] for r in R]) for i in (1, 2))
            z = np.array([y[r[0] + timedelta(k)] for r in R], float)
            win = np.array([r[0].year + (r[0].month > 6) for r in R])
            b = np.array([clim.base_rate(r[0] + timedelta(k)) for r in R])
            uye = sg((-4.5 - tc) / 1.0) * sg((np.log1p(pr) - np.log1p(1.0)) * 4)          # karı mümkün kılan üyelerin payı
            P = capraz(np.stack([tc.mean(1), np.log1p(pr).mean(1), uye.mean(1)], 1), np.log(b / (1 - b)), z, win)
            nor = np.array([z[win != w].mean() for w in win])
            bec = lambda p: 1 - np.mean((p - z) ** 2) / np.mean((nor - z) ** 2)
            rng = np.random.default_rng(0)
            W, bo = np.unique(win), []
            for _ in range(400):                                      # belirsizlik: kışları yeniden örnekle
                q = np.concatenate([np.where(win == w)[0] for w in rng.choice(W, len(W))])
                bo.append(1 - np.mean((P[q] - z[q]) ** 2) / np.mean((nor[q] - z[q]) ** 2))
            lo, hi = np.percentile(bo, [10, 90])
            h = P >= .5
            print(f"  {k:2d}. gün n={len(R)} kar={int(z.sum()):2d} beceri {bec(P):+.2f} ({lo:+.2f}…{hi:+.2f}) AUC {auc(P, z):.2f} | %50+ dediği {int(h.sum()):2d},"
                  f" tuttu {z[h].mean() if h.any() else 0:.2f}; karların yakaladığı {h[z > 0].mean():.2f}")


def gefs(klasor, indirilsin=False):
    """Aynı günlerin GEFS'i (IRI SubX günlük tahminleri): {başlangıç: (sıcaklık °C[üye, gün], yağış mm[üye, gün])}"""
    from araclar.gem_kar_olcum import AY, indir as subx, oku
    d = Path(klasor) / "gefs"
    d.mkdir(exist_ok=True)
    if indirilsin:
        J = [(d / f"{m}_{v}_{y}_{k}.npz", m, v, y, ay) for m, a, b in GE for y in range(a, b + 1) for v in ("tas", "pr") for k, ay in enumerate(AY)]
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(lambda j: subx(j, "forecast"), J))
    out = {}
    for m, a, b in GE:
        out |= oku(d, m, a, b)
    return out


def yanyana(klasor):
    """ECMWF ile GEFS'in ortak başlangıçları: beceri ve ikisinin karışımı."""
    from araclar.gem_kar_olcum import capraz, ozellik, sg
    from havadrm.analysis.climatology import Climatology, load_era5_snow
    clim = Climatology({d: v for d, v in load_era5_snow().items() if d.year < 2016})
    E, G = {date.fromisoformat(f.stem): np.load(f) for f in Path(klasor).glob("*.npy")}, gefs(klasor)
    print("\nortak başlangıç", len(E.keys() & G.keys()), min(G), max(G))
    for ad, y in gercek().items():
        print(ad)
        for a, b in ((1, 5), (7, 9), (12, 14)):
            R = [(d + timedelta(k), k, E[d][g, 0] * 1000, E[d][g, 1] - 273.15, G[d][0][:, k], G[d][1][:, k]) for d in sorted(E.keys() & G.keys())
                 for g, k in enumerate(GUN) if a <= k <= b and d + timedelta(k) in y and np.isfinite(E[d][g]).all() and np.isfinite(G[d][0][:, k]).all() and np.isfinite(G[d][1][:, k]).all()]
            z, k = np.array([y[r[0]] for r in R], float), np.array([[float(r[1])] for r in R])
            win = np.array([r[0].year + (r[0].month > 6) for r in R])
            bz = np.array([clim.base_rate(r[0]) for r in R])
            lo = np.log(bz / (1 - bz))
            pr, tc = (np.stack([r[i] for r in R]) for i in (2, 3))
            u = sg((-4.5 - tc) / 1.0) * sg((np.log1p(pr) - np.log1p(1.0)) * 4)
            pe = capraz(np.stack([tc.mean(1), np.log1p(pr).mean(1), u.mean(1)], 1), lo, z, win)
            pg = capraz(np.concatenate([ozellik(r[4][None], r[5][None]) for r in R]), lo, z, win)
            nor = np.array([z[win != w].mean() for w in win])
            print(f"  {a}–{b}. gün n={len(R)} kar={int(z.sum())}", {f"ECMWF payı {w}": round(1 - float(np.mean((w * pe + (1 - w) * pg - z) ** 2) / np.mean((nor - z) ** 2)), 2)
                                                          for w in (0, .25, .5, .75, 1)})


def gercek():
    """{ad: {gün: 0/1}}: ERA5 kar günü ve havalimanı/istasyon gözlemlerinde kar (en az 2 saat)"""
    import csv
    from datetime import datetime, timezone
    from havadrm.config import POINTS
    from havadrm.sources import om
    era = {}
    for y in range(2015, 2025):                                       # uygulamanın kar günü tanımı: 4 noktanın en çoğu ≥ 1 cm
        with_ = Path(f".cache/egitim/kar_{y}.npy")
        if not with_.exists():
            a, b = (datetime(q, 1, 1, tzinfo=timezone.utc) for q in (y, y + 1))
            v = []
            try:
                r = om._open(f"data/copernicus_era5/snowfall_water_equivalent/year_{y}.om")
                v = np.stack([np.array(r[round((p.lat + 90) * 4), round((p.lon + 180) * 4), 0:r.shape[2]]).ravel() for p in POINTS])
            except FileNotFoundError:
                k = ("copernicus_era5", "snowfall_water_equivalent")
                t, w = om.series([k], POINTS, a, b)[k]
                v = w[:, (t >= a.timestamp() / 3600) & (t < b.timestamp() / 3600)]
            np.save(with_, v[:, :v.shape[1] // 24 * 24].reshape(4, -1, 24).sum(2).max(0) * .7)
        era |= {date(y, 1, 1) + timedelta(i): float(x >= 1) for i, x in enumerate(np.load(with_)) if np.isfinite(x)}
    say, var = {}, {}
    for f in Path(".cache/egitim").glob("g_*.csv"):
        for r in csv.reader(f.open()):
            h = int(r[0]) // 60
            d = datetime.fromtimestamp(h * 3600, timezone.utc).date()
            var.setdefault(d, set()).add((f.stem[2:8], h))
            if r[1] in ("kar", "sulu kar") and int(r[2]):
                say.setdefault(d, set()).add(h)
    return {"ERA5": era, "Gözlem": {d: float(len(say.get(d, ())) >= 2) for d, x in var.items() if len(x) >= 30}}


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    k = sys.argv[1]
    Path(k).mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 2:
        indir(k)
        indir(k, sorted(gefs(k, True)))
    sina(k)
    yanyana(k)
