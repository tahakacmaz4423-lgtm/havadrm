"""Diyagramın kar kuralı: 850 hPa ve ıslak termometre sınırları gözleme göre nerede olmalı?

  python -W ignore araclar/diyagram_kural.py saat      # ERA5 + havalimanı gözlemi, 2005–2022'nin yağışlı saatleri (≈ 20 sn)
  python -W ignore araclar/diyagram_kural.py model     # GFS ve ECMWF ana koşusu, 0–2 gün önceden, 2024–2026 (≈ 20 sn)
  python -W ignore araclar/diyagram_kural.py uye       # provanın 38 eski gününün bütün GEFS ve ECMWF üyeleri (≈ 1 dk)
Girdi: model_indir.py, era5_indir.py, onceki_indir.py, prova.py kos. Gerçek: havalimanında kar yağdığı görülen saat/gün.
Kural seçimi her zaman ölçülen kış (ya da dönem) dışarıda bırakılarak yapılır.
"""
import json
import os
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
T8 = (-10, -9, -8, -7, -6, -5, -4, -3, 0, 99)
TW = (0, .5, 1, 1.5, 2, 2.5, 3, 99)
KURAL = [(a, b) for a in T8 for b in TW if (a, b) != (99, 99)]
GOSTER = [(-8, 99), (-8, 1.5), (-7, 1.5), (-6, 1.5), (-6, 1), (-3, 1), (99, 1.5), (-3, 2), (0, 2), (0, 2.5), (0, 3)]
AD = lambda k: f"T850≤{k[0] if k[0] < 99 else '—':>3} Tw≤{k[1] if k[1] < 99 else '—':>3}"
SINYAL = 0.1


def csi(p, y, w=None):
    w = np.ones(len(y)) if w is None else w
    return (w * (p & y)).sum() / max((w * (p | y)).sum(), 1)


def disarida(P, y, g):
    """Her grup (kış) dışarıda: öteki gruplarda en iyi kural seçilir, bu grupta kullanılır."""
    out, sec = np.zeros(len(y), bool), {}
    for k in np.unique(g):
        e = g != k
        sec[k] = max(KURAL, key=lambda r: csi(P[r][e], y[e]))
        out[~e] = P[sec[k]][~e]
    return out, sec


def yaz(P, y, g, n=400):
    U, i = np.unique(g, return_inverse=True)
    rng = np.random.default_rng(0)
    W = [np.bincount(rng.integers(0, len(U), len(U)), minlength=len(U))[i] for _ in range(n)]
    es = np.array([csi(P[-8, 1.5], y, w) for w in W])
    en, sec = disarida(P, y, g)
    for ad, p in [(AD(k), P[k]) for k in GOSTER] + [("dışarıda seçilen", en)]:
        f = np.array([csi(p, y, w) for w in W]) - es
        print(f"   {ad:20s} isabet {csi(p, y):.2f} | yakaladı %{100 * p[y].mean():3.0f} | kar deyip yanıldı %{100 * (~y[p]).mean():3.0f} | "
              f"−8/1,5'e fark {csi(p, y) - csi(P[-8, 1.5], y):+.3f} [{np.percentile(f, 5):+.3f}, {np.percentile(f, 95):+.3f}]")
    s = list(sec.values())
    print("   seçilenler:", {AD(k): s.count(k) for k in sorted(set(s), key=s.count, reverse=True)[:5]}, "| tümünde en iyi 5:", [AD(k) for k in sorted(KURAL, key=lambda r: -csi(P[r], y))[:5]])


def saat():
    from araclar import model_egitim as me
    from havadrm.analysis.thermo import wet_bulb_stull
    _, _, a = me.eski_kislar()
    tw = wet_bulb_stull(a["t"], np.clip(a["rh"], 5, 100))
    q = (a["tur"] >= 1) & np.isfinite(tw) & np.isfinite(a["t850"])
    P = {(x, w): (a["t850"][q] <= x) & (tw[q] <= w) for x, w in KURAL}
    for ad, y in (("kar", a["tur"][q] == 3), ("kar ya da karla karışık", a["tur"][q] >= 2)):
        print(f"\nYağışlı saat {q.sum()}, {ad} {y.sum()}, kış {len(np.unique(a['kis'][q]))}")
        yaz(P, y, a["kis"][q])


def gunluk_gozlem(H, tur):
    """{gün: [istasyon] o gün kar görülen saat sayısı; gözlemi 18 saatten az istasyon −1}, ikinci: karla karışık dahil"""
    g = (H + 3) // 24
    return {date.fromordinal(date(1970, 1, 1).toordinal() + int(d)): [np.where((tur[:, g == d] >= 0).sum(1) >= 18, (tur[:, g == d] >= e).sum(1), -1) for e in (3, 2)] for d in np.unique(g)}


def model():
    from araclar import model_egitim as me, onceki_olcum as oo
    from havadrm.analysis.thermo import wet_bulb_stull
    H, KIS = me.saatler()
    tur, _, _ = me.gozlem(H)
    tur[~me.HAVA] = -1
    G = gunluk_gozlem(H, tur)
    sst = np.zeros(len(H))
    gun = np.array([date.fromordinal(date(1970, 1, 1).toordinal() + int(d)) for d in (H + 3) // 24])
    B = {m: me.alanlar(m, H, sst) for m in ("GFS", "ECMWF")}
    for m, a0 in B.items():
        for k in (0, 1, 2):
            a = a0 | (oo.onceki(m, H, k) if k else {})
            tw, L = wet_bulb_stull(a["t"], np.clip(a["rh"], 5, 100)), []
            for d, (kar, karma) in G.items():
                w = gun == d
                for s in np.flatnonzero(kar >= 0):
                    mm = a["mm"][s, w]
                    if np.isfinite(mm + tw[s, w] + a["t850"][s, w]).mean() < .9:
                        continue
                    mm = np.nan_to_num(mm)
                    L.append([kar[s] >= 1, karma[s] >= 1, KIS[w][0] * 100 + d.toordinal() // 10 % 100, *[(mm * ((a["t850"][s, w] <= x) & (tw[s, w] <= y))).sum() >= SINYAL for x, y in KURAL]])
            L = np.array(L)
            for j, had in ((0, "kar"), (1, "kar ya da karla karışık")):
                print(f"\n{m}, {k} gün önceden: istasyon-gün {len(L)}, {had} {int(L[:, j].sum())}")
                yaz({r: L[:, 3 + i].astype(bool) for i, r in enumerate(KURAL)}, L[:, j].astype(bool), L[:, 2])


def uye_bir(gun, cikti):
    """Alt süreç: o günün önbellekteki üyeleri → {model: {gün: [kural] kar yağdıran üye payı}}"""
    from havadrm.analysis.diyagram import KAR
    from havadrm.analysis.thermo import wet_bulb
    from havadrm.config import MAIN_POINT
    from havadrm.sources import arsiv

    def kup(m):                                               # prova dosyaları arşivin eski biçiminde: doğrudan okunur, internete çıkılmaz
        f = next((KOK / ".cache/prova/onbellek" / gun).glob(f"arsiv_{m}_*.npz"))
        with np.load(f) as z:
            return {x: (z[x + "_t"], z[x + "_d"], z[x]) for x in z.files if x + "_t" in z.files}
    arsiv.cube = kup
    out = {}
    for m, n in (("gfs05", 16), ("ecmwf_ifs025", 15)):
        try:
            r = arsiv.load(m, [MAIN_POINT], n, ["temperature_2m", "dew_point_2m", "precipitation", "temperature_850hPa"], False, "Europe/Istanbul")[MAIN_POINT.key]
        except StopIteration:
            continue
        d = r["data"]
        tw, t8, mm = wet_bulb(d["temperature_2m"], d["dew_point_2m"]), d["temperature_850hPa"], np.nan_to_num(d["precipitation"])
        g = np.array([(t - timedelta(hours=1)).date().toordinal() for t in r["times"]])
        out[m] = {}
        for x in np.unique(g):
            w = g == x
            if w.sum() >= 22 and np.isfinite(t8[:, w]).mean() > .9:
                out[m][date.fromordinal(int(x)).isoformat()] = [round(float(((mm[:, w] * ((t8[:, w] <= a) & (tw[:, w] <= b))).sum(1) >= KAR).mean()), 4) for a, b in KURAL]
        out[m + "_n"] = len(mm)
    Path(cikti).write_text(json.dumps(out))


def uye():
    import csv
    from concurrent.futures import ThreadPoolExecutor
    from araclar import model_egitim as me
    D = KOK / ".cache/diyagram_kural"
    D.mkdir(exist_ok=True)
    G = sorted(p.name for p in (KOK / ".cache/prova/onbellek").iterdir())
    is_ = lambda g: (D / f"{g}.json").exists() or subprocess.run([sys.executable, "-W", "ignore", __file__, "bir", g, str(D / f"{g}.json")], cwd=KOK, env=os.environ | {"HAVADRM_SIMDI": f"{g}T05:41:00+00:00"})
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(is_, G))
    O = defaultdict(lambda: defaultdict(list))                 # gün → istasyon → saatlerin türü
    for s, k in enumerate(me.ST):
        if me.HAVA[s]:
            for y in range(2021, 2027):
                f = me.D / f"g_{k}_{y}.csv"
                for r in csv.reader(f.open()) if f.exists() else ():
                    t = datetime.fromtimestamp(int(r[0]) * 60, timezone.utc) + timedelta(hours=3)
                    O[t.date().isoformat()][k].append((t.hour, me.TUR[r[1]]))
    y = {d: [np.mean(z) for z in zip(*[(len({h for h, t in v if t == 3}) >= 1, len({h for h, t in v if t >= 2}) >= 1) for v in x.values() if len({h for h, _ in v}) >= 18])] for d, x in O.items()}
    R = []
    for g in G:
        f = D / f"{g}.json"
        X = json.loads(f.read_text()) if f.exists() else {}
        for m in ("gfs05", "ecmwf_ifs025"):
            for d, p in X.get(m, {}).items():
                n = (date.fromisoformat(d) - date.fromisoformat(g)).days
                if y.get(d) and 1 <= n <= 15:
                    R.append([m == "ecmwf_ifs025", n, date.fromisoformat(d).toordinal() // 10, *y[d], *p])
    R = np.array(R)
    print("başlangıç", len(G), "satır", len(R))
    rng = np.random.default_rng(0)
    for mod, ad in ((0, "GEFS"), (1, "ECMWF")):
        for lo, hi in ((1, 3), (4, 7), (8, 11), (12, 15)):
            Z = R[(R[:, 0] == mod) & (R[:, 1] >= lo) & (R[:, 1] <= hi)]
            if not len(Z):
                continue
            U, i = np.unique(Z[:, 2], return_inverse=True)
            P = {r: Z[:, 5 + j] for j, r in enumerate(KURAL)}
            for h, had in ((3, "kar"), (4, "kar/karışık")):
                o = Z[:, h]
                b = lambda p: (p - o) ** 2 - o * o + o                       # istasyon payı o: noktasal 0/1 Brier'in ortalaması
                e = {r: b(P[r]) for r in KURAL}
                W = [np.bincount(rng.integers(0, len(U), len(U)), minlength=len(U))[i] for _ in range(400)]
                top = sorted(KURAL, key=lambda r: e[r].mean())[:4]
                print(f"\n{ad} {lo}–{hi}. gün, {had}: n={len(Z)}, dönem {len(U)}, gerçekleşen %{100 * o.mean():.0f} | en iyi: {[AD(r) for r in top]}")
                for r in GOSTER:
                    f = [(w * (e[r] - e[-8, 1.5])).sum() / w.sum() for w in W]
                    az = P[r] < .1
                    print(f"   {AD(r)} Brier {e[r].mean():.3f} fark {(e[r] - e[-8, 1.5]).mean():+.4f} [{np.percentile(f, 5):+.4f}, {np.percentile(f, 95):+.4f}] | ort. pay %{100 * P[r].mean():3.0f} | "
                          f"karlı günün payı <%10 kaldığı %{100 * az[o >= .5].mean():3.0f} | karsız günde pay ≥%50 %{100 * (P[r][o == 0] >= .5).mean():3.0f}")


if __name__ == "__main__":
    uye_bir(*sys.argv[2:]) if sys.argv[1] == "bir" else {"saat": saat, "model": model, "uye": uye}[sys.argv[1]]()
