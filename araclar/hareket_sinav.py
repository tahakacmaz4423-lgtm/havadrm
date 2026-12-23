"""Hareketlilik takibinin bağımsız sınavı: 2020–2026 kışları, GEFS'in o gün yayımlanan 31 üyeli 35 günlük koşuları.

  python -W ignore araclar/hareket_sinav.py indir   # ≈ 10 dk; .cache/hareket_sinav.npz
  python -W ignore araclar/hareket_sinav.py         # sınama, < 1 dk
Eşikler 2000–2019'dan (data/hareket.json) donmuş gelir; bu kışlar o ölçüme girmedi.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from havadrm.analysis import hareket as H  # noqa: E402

GUN = [9, 11, 13, 16, 18, 20, 23, 25, 27, 30, 32, 34]
F = Path(".cache/hareket_sinav.npz")
CIKIS = [d for y in range(2020, 2026) for d in (date(y, 12, 1) + timedelta(7 * i) for i in range(13))]


def indir():
    R, K = [], list(H.tablo()["isaret"])
    with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as ex:
        for d in CIKIS:
            try:
                r = H.kosu(datetime(d.year, d.month, d.day, tzinfo=timezone.utc), [24 * g for g in GUN], ex)
                R.append(np.stack([r[k] for k in K]))
            except Exception as e:  # noqa: BLE001
                print(d, e)
                R.append(np.full((len(K), H.UYE, len(GUN)), np.nan))
            print(d, flush=True)
    np.savez_compressed(F, a=np.stack(R), s=[str(d) for d in CIKIS])


def gozlem():
    """{alan: {gün: 13×36}} NCEP ve {gün: kar cm} ERA5; Kasım 2020 – Mart 2026."""
    import re

    import httpx

    from desen_egitim import BASE, FIELDS, download
    from havadrm.analysis import karne
    from havadrm.config import POINTS
    from havadrm.sources import om
    N = {k: {} for k in "zt"}
    for k in "zt":
        for y in range(2020, 2027):
            if y < 2026:
                a = download((y, k))
            else:                                       # arşivde yalnız ilk 76 gün var
                f = Path(f".cache/ncep_{k}_2026_ilk.npy")
                if not f.exists():
                    path, var, lev = FIELDS[k]
                    t = httpx.get(f"{BASE}{path}.2026.nc.ascii?{var}.{var}[0:1:75]{lev}[4:2:28][0:4:143]", timeout=90).text
                    rows = re.findall(r"^\[\d+\](?:\[\d+\])+, (.*)$", t, re.M)
                    np.save(f, np.array([[float(v) for v in r.split(",")] for r in rows], "f4").reshape(76, 13, 36))
                a = np.load(f)
            a = a - (273.15 if k == "t" and a.mean() > 100 else 0)
            N[k] |= {date(y, 1, 1) + timedelta(i): a[i] for i in range(len(a))}
    f = Path(".cache/hareket_kar.json")
    if not f.exists():
        out = {}
        kayit = set(json.loads((H.Path(H.__file__).resolve().parents[1] / "data/era5_istanbul_snow.json").read_text())["snow_days"])
        out = {str(d): float(str(d) in kayit) for d in (date(2020, 12, 1) + timedelta(i) for i in range(31))}   # açık arşiv 2021'de başlıyor
        la0, lo0, da, do, *_ = om.GRID["copernicus_era5"]
        r = om._open("data/copernicus_era5/snowfall_water_equivalent/year_2021.om")
        v = np.stack([np.array(r[round((q.lat - la0) / da), round((q.lon - lo0) / do), 0:365 * 24]).ravel() for q in POINTS])
        gunluk = np.nansum(v[:, 1:1 + 24 * 364].reshape(len(POINTS), 364, 24), axis=2).max(0) * .7                  # saat h: önceki saatin toplamı (UTC günü)
        out |= {str(date(2021, 1, 1) + timedelta(i)): round(float(x), 1) for i, x in enumerate(gunluk)}
        for son in [x for y in range(2022, 2027) for x in (date(y, 1, 10), date(y, 4, 15))]:
            out |= karne._archive(son)["days"]
        f.write_text(json.dumps(out))
    return N, json.loads(f.read_text())


def sina():
    Z = np.load(F)
    A, S, T = Z["a"], [date.fromisoformat(s) for s in Z["s"]], H.tablo()
    N, O = gozlem()
    ij = lambda a, o: (int((80 - a) / 5), int((o % 360) / 10))
    ham = lambda k, d: sum(w * np.mean([N[T["isaret"][k]["alan"]][d][ij(a, o)] for a, o in p]) for w, p in T["isaret"][k]["terim"])
    snow = json.loads((Path(__file__).resolve().parents[1] / "havadrm/data/era5_istanbul_snow.json").read_text())["snow_days"]
    snow = set(snow)
    normal = lambda d: np.mean([any(str(date(y, 1, 1) + timedelta(H._doy(d) + j + k)) in snow for k in range(-3, 4)) for y in range(1997, 2027) if y != d.year for j in (-6, 0, 6)])
    r = {}
    for i, s in enumerate(S):
        if np.isnan(A[i]).mean() > .1:
            continue
        for h, ix in enumerate(np.array(range(12)).reshape(4, 3)):
            m = T["hafta"][h]
            z = H.sapma({k: A[i, j][:, ix] for j, k in enumerate(T["isaret"])}, [s + timedelta(GUN[q]) for q in ix], m)
            g = [s + timedelta(m + k) for k in range(-3, 4)]
            if any(d not in N["z"] or d not in N["t"] or str(d) not in O for d in g):
                continue
            obs = {k: (np.mean([ham(k, d) - x["nrm"][H._doy(d)] for d in g])) / x["sd"] >= 1 for k, x in T["isaret"].items()}
            r.setdefault(h, []).append((s, H.puanla(z, m), z, obs, any(O.get(str(d), 0) >= 1 for d in g), normal(g[3])))
    p100 = lambda v: f"%{100 * np.mean(v):.0f}" if len(v) else "-"
    for h, L in r.items():
        lead = T["hafta"][h]
        print(f"\n{lead - 3}–{lead + 3}. gün, {len(L)} tahmin; hep: ≥3 düzen {p100([sum(x[3].values()) >= 3 for x in L])}, kar {p100([x[4] for x in L])} (takvim {p100([x[5] for x in L])})")
        for lo, hi in ((0, 0), (1, 3), (4, 5), (6, 99)):
            q = [x for x in L if lo <= sum(x[1].values()) <= hi]
            print(f"  puan {lo}–{hi}: n={len(q):2d}  ≥3 düzen kuruldu {p100([sum(x[3].values()) >= 3 for x in q])}  kar {p100([x[4] for x in q])} (takvim {p100([x[5] for x in q])})")
        print("  işaret verilince kuruldu / hep:", ", ".join(f"{k} {p100([x[3][k] for x in L if x[1][k]])}/{p100([x[3][k] for x in L])} (n={sum(x[1][k] > 0 for x in L)}, r={np.corrcoef([x[2][k] for x in L], [x[3][k] for x in L])[0, 1]:+.2f})" for k in T["isaret"]))
    # iki ölçümün birleşik sıklıkları uygulamaya gider (eşikler değişmez)
    ilk = T.get("ilk") or {"isaret": {k: {a: x[a] for a in ("p80", "p90", "hep")} for k, x in T["isaret"].items()}, "puan": T["puan"], "n": 257}
    T["ilk"], n0 = ilk, ilk["n"]
    for k, x in T["isaret"].items():
        for j, h in enumerate(r):
            L = r[h]
            for a, e, w0 in (("p80", 1, .2 * n0), ("p90", 2, .1 * n0), ("hep", 0, n0)):
                q = [y[3][k] for y in L if y[1][k] >= e]
                x[a][j] = round(float((ilk["isaret"][k][a][j] * w0 + sum(q)) / (w0 + len(q))), 2)
    T["puan"] = []
    for j, h in enumerate(r):
        for g in ilk["puan"][4 * j:4 * j + 4]:
            q = [y for y in r[h] if g["lo"] <= sum(y[1].values()) <= g["hi"]]
            n = g["n"] + len(q)
            b = lambda a, v: round(float((g[a] * g["n"] + sum(v)) / n), 3)
            T["puan"].append({**g, "n": n, "kar": b("kar", [y[4] for y in q]), "nrm": b("nrm", [y[5] for y in q]), "duzen": b("duzen", [sum(y[3].values()) >= 3 for y in q])})
    print("\nbirleşik:", *T["puan"], sep="\n ")
    print({k: (x["p80"], x["hep"]) for k, x in T["isaret"].items()})
    if "yaz" in sys.argv:
        (Path(H.__file__).resolve().parents[1] / "data/hareket.json").write_text(json.dumps(T, ensure_ascii=False, separators=(",", ":")))
    print("\nPuanı ≥4 olan 8–14. gün haftaları:", ", ".join(f"{x[0]}→{x[0] + timedelta(11)} {sum(x[1].values())}{' KAR' if x[4] else ''}" for x in r[0] if sum(x[1].values()) >= 4))


if __name__ == "__main__":
    if "indir" in sys.argv:
        indir()
    else:
        sina()
