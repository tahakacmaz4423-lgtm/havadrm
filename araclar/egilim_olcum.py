"""Uzak haftanın dört haritası (havadrm/analysis/egilim.py): ortak ölçütün sabitleri ve geçmişte ne kadar tuttuğu.

2020–2025 kışlarının 66 GEFS tahmini, 31 üye; 500 hPa ve yer basıncı burada iner, 850 hPa araclar/soguk_yon_olcum.py'den gelir.
Çalıştırma: python -m araclar.egilim_olcum <klasör>   (klasörde harita_olcum.npz ve uye.npy olmalı; ilk seferde ~5 dk, ~300 MB)
"""
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import eccodes as ec
import httpx
import numpy as np

from araclar.harita_olcum import GE, KIS
from araclar.soguk_yon_olcum import GUN, I, J, VADE
from havadrm.analysis import anomali as an
from havadrm.analysis import egilim as eg

ALAN = {"z500": ":HGT:500 mb:", "msl": ":PRMSL:mean sea level:"}


def _bir(c, m, d, s):
    kod = "gec00" if m == 0 else f"gep{m:02d}"
    u = f"{GE}/gefs.{d:%Y%m%d}/00/atmos/pgrb2ap5/{kod}.t00z.pgrb2a.0p50.f{24 * s:03d}"
    for _ in range(3):
        try:
            r = c.get(u + ".idx")
            if r.status_code != 200:
                return None
            sat, out = r.text.splitlines(), []
            for f, a in ALAN.items():
                i = next(k for k, x in enumerate(sat) if a in x)
                son = int(sat[i + 1].split(":")[1]) - 1 if i + 1 < len(sat) else ""
                h = ec.codes_new_from_message(c.get(u, headers={"Range": f"bytes={sat[i].split(':')[1]}-{son}"}).content)
                out.append(an.to_unit(f, ec.codes_get_values(h).reshape(361, 720)[20:141:10, ::20]))
                ec.codes_release(h)
            return np.stack(out).astype("float32")
        except httpx.HTTPError:
            time.sleep(1)
    return None


def _grup(isler):
    with httpx.Client(timeout=30) as c, ThreadPoolExecutor(28) as ex:
        return list(ex.map(lambda t: (t, _bir(c, *t)), isler))


def uyeler(yol: Path) -> np.ndarray:
    if not yol.exists():
        isler = [(m, d, s) for d in KIS for s in GUN for m in range(31)]
        a = np.full((len(KIS), len(GUN), 31, 2, 13, 36), np.nan, "float32")
        with ProcessPoolExecutor(4) as ex:
            for r in ex.map(_grup, [isler[k::48] for k in range(48)]):
                for (m, d, s), v in r:
                    if v is not None:
                        a[KIS.index(d), GUN.index(s), m] = v
        np.save(yol, a)
    return np.load(yol)


def normal(f, gunler):
    return np.stack([an.normal(f, [d])[0][np.ix_(J, I)] for d in gunler])


def iklim(f):
    """1991–2020 Aralık–Şubat haftalık sapmaları (NCEP/NCAR): [hafta, enlem, boylam]"""
    sys.path.insert(0, str(Path(__file__).parent))
    from desen_egitim import download
    with ThreadPoolExecutor(6) as ex:
        t = np.concatenate(list(ex.map(download, [(y, {"z500": "z", "msl": "p", "t850": "t"}[f]) for y in range(1991, 2021)])))
    t = t - 273.15 if f == "t850" and t.mean() > 150 else t / 100 if f == "msl" and t.mean() > 5000 else t
    g = [date(1991, 1, 1) + timedelta(days=i) for i in range(len(t))]
    n = normal(f, [date(2021, 1, 1) + timedelta(days=i) for i in range(365)])
    x = t - n[[min(d.timetuple().tm_yday, 365) - 1 for d in g]]
    h = np.cumsum(np.concatenate([np.zeros((1, 13, 36)), x]), axis=0)
    return ((h[7:] - h[:-7]) / 7)[[d.month in (12, 1, 2) for d in g[3:-3]]]


def boyali(p, oteki, disi):
    """Ekrandaki kural: olağanın 1,3 katı, öteki yandan %15 çok ve en az 5 üye. Olağan pay, sınanan kışın dışındaki kışlardandır."""
    k, ko = p / np.maximum(disi(p), .08), oteki / np.maximum(disi(oteki), .08)
    return (k >= eg.SIK) & (k > 1.15 * ko) & (p * 31 >= 4.5)


def main(klasor: str):
    k = Path(klasor)
    F = dict(zip(ALAN, np.moveaxis(uyeler(k / "uye_zp.npy"), 3, 0)))
    F["t850"] = np.load(k / "uye.npy")
    with np.load(k / "harita_olcum.npz") as z:
        G0, sira = z["G"], {x: i for i, x in enumerate(z["gun"])}
    kis = np.array([d.year if d.month > 6 else d.year - 1 for d in KIS])
    disi = lambda x: np.stack([x[kis != q].mean(0) for q in kis])
    la, lo = an.LATS[J], (an.LONS[I] + 180) % 360 - 180
    av = (((la >= 30) & (la <= 75))[:, None] & ((lo >= -40) & (lo <= 60))[None, :])
    w = np.broadcast_to(np.cos(np.radians(la))[:, None] * av, (len(KIS), 13, 36))
    out = {"vade": np.array(VADE)}
    for f in ("t850", "z500", "msl"):
        G = an.to_unit(f, G0[:, ("z500", "t850", "msl").index(f)][:, J][:, :, I])
        fark, c = an._const()[f"fark_gfs05_{f}"][np.ix_(J, I)].astype(float), iklim(f)
        sd = out[f"sd_{f}"] = c.std(0)
        yer = {a: b for a, b in eg.YER.items() if b[0] == f}
        for a, b in yer.items():
            out[f"sd_{a}"] = eg.ortalama(c, b).std()
        for s, ad in ((-1, "alt"), (1, "ust")):
            out[f"iklim_{f}_{ad}"] = (s * c >= eg.KES * sd).mean(0)
            for a, b in yer.items():
                out[f"iklim_{a}_{ad}"] = (s * eg.ortalama(c, b) >= eg.KES * out[f"sd_{a}"]).mean()
        for v, vad in enumerate(("11–17", "18–24", "25–31")):
            sl = slice(4 * v, 4 * v + 4)
            X = np.stack([np.nanmean(F[f][i, sl] - normal(f, [d + timedelta(days=q) for q in GUN[sl]])[:, None], axis=0) - fark for i, d in enumerate(KIS)])
            tam = [[d + timedelta(days=q) for q in range(GUN[sl][0], GUN[sl][-1] + 1)] for d in KIS]
            Y = np.stack([np.mean(G[[sira[q.isoformat()] for q in L]] - normal(f, L), axis=0) - fark for L in tam])
            for s, ad in ((-1, "alt"), (1, "ust")):
                P, y, oteki = (s * X >= eg.KES * sd).mean(1), (s * Y >= eg.KES * sd).astype(float), (-s * X >= eg.KES * sd).mean(1)
                out.setdefault(f"gefs_{f}_{ad}", []).append(P.mean(0))
                m = boyali(P, oteki, disi)
                o = disi(y)
                print(f, vad, ad, f"boyalı yer %{100 * np.average(m, weights=w):.0f} | o yönde belirgin %{100 * np.average(y[m], weights=w[m]):.0f} (olağanı %{100 * np.average(o[m], weights=w[m]):.0f})"
                      f" = {np.average(y[m], weights=w[m]) / np.average(o[m], weights=w[m]):.2f} kat | işaret doğru %{100 * np.average((s * Y > 0)[m], weights=w[m]):.0f} (hep %{100 * np.average(s * Y > 0, weights=w):.0f})", end="")
                for a, b in yer.items():
                    p, yb = (s * eg.ortalama(X, b) >= eg.KES * out[f"sd_{a}"]).mean(1), (s * eg.ortalama(Y, b) >= eg.KES * out[f"sd_{a}"]).astype(float)
                    po = (-s * eg.ortalama(X, b) >= eg.KES * out[f"sd_{a}"]).mean(1)
                    out.setdefault(f"gefs_{a}_{ad}", []).append(p.mean())
                    q, yo = boyali(p, po, disi), disi(yb)
                    print(f" | {a}: n={q.sum()} %{100 * yb[q].mean():.0f} (olağanı %{100 * yo[q].mean():.0f})", end="")
                print()
    b, t = (eg.ortalama(iklim(eg.YER[a][0]), eg.YER[a]) for a in ("avrupa", "biz_t"))        # kartın sözü: Avrupa'da basınç böyleyken bizde sıcaklık
    for ad, m in (("alçak", b <= -eg.KES * b.std()), ("yüksek", b >= eg.KES * b.std())):
        print(f"Avrupa {ad}: bizde soğuk %{100 * (t <= -eg.KES * t.std())[m].mean():.0f}, ılık %{100 * (t >= eg.KES * t.std())[m].mean():.0f} | r {np.corrcoef(b, t)[0, 1]:.2f}")
    np.savez_compressed(eg.DATA, **{a: np.asarray(b, "float32") for a, b in out.items()})


if __name__ == "__main__":
    main(sys.argv[1])
