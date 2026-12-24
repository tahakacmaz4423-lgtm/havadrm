"""Haftalık haritanın geçmişte ne kadar tuttuğu: 2020–2025 kışlarının GEFS üye ortalaması, aynı modelin çözümlemesiyle karşılaştırılır.

Çalıştırma: python -m araclar.harita_olcum <klasör>   (ilk seferde ~2 GB okur, ~400 MB saklar)
"""
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import eccodes as ec
import httpx
import numpy as np

from havadrm.analysis import anomali as an

GE = "https://noaa-gefs-pds.s3.amazonaws.com"
ALAN = (":HGT:500 mb:", ":TMP:850 mb:", ":PRMSL:mean sea level:")
AD = ("z500", "t850", "msl")
KIS = [date(y, 12, 1) + timedelta(days=7 * k) for y in range(2020, 2026) for k in range(11)]
ARALIK = ((4, 10), (8, 14), (11, 17), (14, 20), (18, 24), (25, 31))


def _bir(c, kod, d, s):
    u = f"{GE}/gefs.{d:%Y%m%d}/00/atmos/pgrb2ap5/{kod}.t00z.pgrb2a.0p50.f{s:03d}"
    for _ in range(3):
        try:
            r = c.get(u + ".idx")
            if r.status_code != 200:
                return None
            sat, out = r.text.splitlines(), []
            for a in ALAN:
                i = next(k for k, x in enumerate(sat) if a in x)
                son = int(sat[i + 1].split(":")[1]) - 1 if i + 1 < len(sat) else ""      # son kaydın bitişi yazmaz
                h = ec.codes_new_from_message(c.get(u, headers={"Range": f"bytes={sat[i].split(':')[1]}-{son}"}).content)
                out.append(ec.codes_get_values(h).reshape(361, 720)[::5, ::5][:len(an.LATS)].astype("float32"))
                ec.codes_release(h)
            return np.stack(out)
        except httpx.HTTPError:
            time.sleep(1)
    return None


def _grup(isler):
    with httpx.Client(timeout=30) as c, ThreadPoolExecutor(20) as ex:
        return list(ex.map(lambda t: (t, _bir(c, *t)), isler))


def indir(yol: Path):
    gun = sorted({d + timedelta(days=s) for d in KIS for s in range(1, 36)})
    isler = [("geavg", d, 24 * s) for d in KIS for s in range(1, 36)] + [("gec00", d, 0) for d in gun]
    with ProcessPoolExecutor(4) as ex:
        got = {k: v for r in ex.map(_grup, [isler[i::24] for i in range(24)]) for k, v in r}
    bos = np.full((3, *an.SHAPE), np.nan, "float32")
    al = lambda k: bos if got.get(k) is None else got[k]
    np.savez(yol, F=np.stack([[al(("geavg", d, 24 * s)) for s in range(1, 36)] for d in KIS]),
             G=np.stack([al(("gec00", d, 0)) for d in gun]), gun=[d.isoformat() for d in gun])


def main(klasor: str):
    yol = Path(klasor) / "harita_olcum.npz"
    if not yol.exists():
        indir(yol)
    with np.load(yol) as z:
        F, G, sira = z["F"].astype(float), z["G"].astype(float), {x: i for i, x in enumerate(z["gun"])}
    for a in (F, G):
        a[..., 1, :, :] -= 273.15
        a[..., 2, :, :] /= 100
    c = an._const()
    fark = np.stack([c[f"fark_gfs05_{f}"] for f in AD])
    w = an.box_weight(an.LATS, an.LONS, (30, 75, -60, 60))
    w = w / w.sum()
    ort = lambda x: (x * w).sum((-1, -2), keepdims=True)

    def uyum(a, b):
        a, b = a - ort(a), b - ort(b)
        return (a * b * w).sum((-1, -2)) / np.sqrt((a * a * w).sum((-1, -2)) * (b * b * w).sum((-1, -2)))
    print("gün aralığı | alan | desen uyumu | ters çıkan | güçlü sinyalde yön tutan (alan payı)")
    for a, b in ARALIK:
        x, y = [], []
        for i, d in enumerate(KIS):
            g = [d + timedelta(days=s) for s in range(a, b + 1)]
            n = np.stack([an.normal(f, g).mean(0) for f in AD]) + fark          # iki taraf da aynı tabandan ölçülür
            x.append(F[i, a - 1:b].mean(0) - n)
            y.append(G[[sira[q.isoformat()] for q in g]].mean(0) - n)
        x, y = np.array(x), np.array(y)
        for v, ad in enumerate(AD):
            k, r = np.isfinite(x[:, v] + y[:, v]).all((-1, -2)), 1.0 if ad == "z500" else ~c["dag"]
            f, t = x[k, v], y[k, v]
            u, m = uyum(f, t), np.abs(f) >= 0.67 * t.std(0)                     # ≈ üyelerin dörtte üçü aynı yönde
            W = np.broadcast_to(w * r, f.shape)
            print(f"{a}–{b} | {ad} | {u.mean():.2f} | %{100 * np.mean(u < 0):.0f} | "
                  f"%{100 * (W * m * (np.sign(f) == np.sign(t))).sum() / (W * m).sum():.0f} (%{100 * (W * m).sum() / W.sum():.0f})")


if __name__ == "__main__":
    main(sys.argv[1])
