"""Bildirim kararının geçmiş sınavı için veri: aynı gün başlayan iki bağımsız ailenin 500 hPa ve 850 hPa topluluk ortalamaları.

  python araclar/uyari_indir.py gefs | ecmwf | ec46 | gozlem      # ≈ 5–10 dk; .cache/uyari_*.npz
GEFS: NOAA AWS, geavg (31 üyenin ortalaması), 5.–35. gün. ECMWF IFS ENS: Google Cloud, em (50 üyenin ortalaması), 5.–15. gün; açık arşiv Temmuz 2023'te başlar.
EC46: Open-Meteo açık arşivi, koşular 24 Eylül 2026'dan beri saklı. Gözlem: GEFS'in 0. saat çözümlemesi ve ERA5 karı.
Her koşuda 00 UTC başlangıcı ve 24 saatte bir an kullanılır; uygulamadaki `hareket.kosu` ile aynı.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from multiprocessing import get_context
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from havadrm.analysis import destek, hareket as H, systems  # noqa: E402
from havadrm.sources import arsiv, om  # noqa: E402

C = Path(".cache")
BUGUN = date(2026, 12, 27)
gunler = lambda a, b: [a + timedelta(i) for i in range((b - a).days + 1)]
KIS = [d for y in (2023, 2024, 2025) for d in gunler(date(y, 11, 1), date(y + 1, 2, 28))]
CIKIS = KIS + gunler(date(2026, 9, 24), BUGUN)
GUN = {"gefs": list(range(5, 36)), "ecmwf": list(range(5, 16))}
F = ("z500", "t850")


def _gefs(d: date) -> list:
    L = [("ge", f"{arsiv.GE}/gefs.{d:%Y%m%d}/00/atmos/pgrb2ap5/geavg.t00z.pgrb2a.0p50.f{24 * g:03d}", F, (g,)) for g in GUN["gefs"]]
    return arsiv._batch((arsiv._index_one, L, ()))


def _is(job):
    kim, d = job
    P = H.noktalar()
    A = np.full((2, len(GUN[kim]), len(P)), np.nan, "f4")
    try:
        for (f, g), v in arsiv._batch((arsiv._fetch_one, (_gefs if kim == "gefs" else destek.ecmwf_dizin)(d), (P,))):
            A[F.index(f), GUN[kim].index(g)] = v - (273.15 if f == "t850" else 0)
    except Exception as e:  # noqa: BLE001
        print(kim, d, type(e).__name__, e, flush=True)
    return A


def indir(kim: str) -> None:
    f = C / f"uyari_{kim}.npz"
    var = dict(zip(*(np.load(f)[k] for k in ("s", "a")))) if f.exists() else {}
    L = [d for d in CIKIS if np.isnan(var.get(str(d), np.array(np.nan))).any()]
    with ProcessPoolExecutor(3, mp_context=get_context("spawn")) as ex:
        for i, (d, a) in enumerate(zip(L, ex.map(_is, [(kim, d) for d in L])), 1):
            var[str(d)] = a
            if i % 40 == 0 or i == len(L):
                S = sorted(var)
                np.savez_compressed(f, s=S, a=np.stack([var[s] for s in S]))
                print(kim, i, len(L), d, f"eksik koşu {sum(np.isnan(x).any() for x in var.values())}", flush=True)


def ec46() -> None:
    """Her koşunun haftalık göstergeleri (systems.weekly'nin z değerleri); haberde kullanılan yolla aynı."""
    from concurrent.futures import ThreadPoolExecutor
    pts = systems.week_grid()
    c = systems.coefficients()["weekly"]

    def biri(d):
        p = f"data_run/ecmwf_ec46_weekly/{d:%Y/%m/%d}/0000Z"
        try:
            meta = json.loads(om._fs().cat_file(f"{om.BUCKET}/{p}/meta.json"))
            W = [x[:10] for x in meta["valid_times"]]
            v = {}
            for k, ad in systems.WEEK_VAR.items():
                r = om._open(f"{p}/{ad}.om")
                om._o320_mi(r, len(W))
                v[k] = om._birim(ad, np.stack([np.array(r[0, om.o320_index(q.lat, q.lon), 0:len(W)]).ravel() for q in pts]))
            ix = {q.key: i for i, q in enumerate(pts)}
            z = {k: sum(s * np.mean([v[sp["field"]][ix[systems._key(a, o)]] for a, o in P], axis=0) for s, P in sp["terms"]) / sp["sd"] for k, sp in c["index"].items() if sp["field"] in v}
            return str(d), {"init": meta["reference_time"], "yayin": meta.get("created_at"), "w": {s: {k: round(float(x[i]), 3) for k, x in z.items()} for i, s in enumerate(W)}}
        except Exception as e:  # noqa: BLE001
            print("ec46", d, type(e).__name__, e)
            return str(d), None
    with ThreadPoolExecutor(6) as ex:
        out = {k: v for k, v in ex.map(biri, gunler(date(2026, 9, 24), BUGUN)) if v}
    (C / "uyari_ec46.json").write_text(json.dumps(out))
    print("ec46", len(out), "koşu")


def _cozum(d: date) -> np.ndarray:
    P = H.noktalar()
    A = np.full((2, len(P)), np.nan, "f4")
    t = [("ge", f"{arsiv.GE}/gefs.{d:%Y%m%d}/00/atmos/pgrb2ap5/geavg.t00z.pgrb2a.0p50.f000", F, (0,))]
    for (f, _), v in arsiv._batch((arsiv._fetch_one, arsiv._batch((arsiv._index_one, t, ())), (P,))):
        A[F.index(f)] = v - (273.15 if f == "t850" else 0)
    return A


def gozlem() -> None:
    """Koşu günlerinin 35 gün sonrasına kadar her günün 00 UTC çözümlemesi (GEFS 0. saat) ve ERA5 karı. Çözümleme tahmin değildir: ölçümlerle düzeltilmiş durumdur."""
    G = sorted({d + timedelta(i) for d in CIKIS for i in range(36) if d + timedelta(i) <= BUGUN})
    with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as ex:
        A = np.stack(list(ex.map(_cozum, G, chunksize=8)))
    np.savez_compressed(C / "uyari_gozlem.npz", s=[str(d) for d in G], a=A)
    print("gözlem", A.shape, "eksik gün", [str(d) for d, x in zip(G, A) if np.isnan(x).any()], flush=True)
    from havadrm.analysis import karne
    kar = {}
    for son in [date(y, m, 10) for y in (2023, 2024, 2025, 2026) for m in (4, 12)] + [BUGUN]:
        try:
            kar |= karne._archive(son)["days"]
        except Exception as e:  # noqa: BLE001
            print("kar", son, e)
    (C / "uyari_kar.json").write_text(json.dumps(kar))
    print("kar", len(kar), min(kar), max(kar), [d for d, v in sorted(kar.items()) if v >= 1])


if __name__ == "__main__":
    k = sys.argv[1]
    {"ec46": ec46, "gozlem": gozlem}.get(k, lambda: indir(k))()
