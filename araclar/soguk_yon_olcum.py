"""Soğuğun yönü (havadrm/analysis/soguk_yon.py): sabitleri çıkarır ve geçmişte tutup tutmadığını ölçer.

2020–2025 kışlarının 66 GEFS tahmini, 31 üye. Çalıştırma: python -m araclar.soguk_yon_olcum <klasör>
Klasörde harita_olcum.npz olmalı (araclar/harita_olcum.py). Üyeler ilk seferde iner (~4 GB okunur, ~150 MB saklanır, ~2 dk).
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
from havadrm.analysis import anomali as an
from havadrm.analysis import soguk_yon as sy

GUN = (11, 13, 15, 17, 18, 20, 22, 24, 25, 27, 29, 31)           # 11–17, 18–24, 25–31. günlerin ikişer gün arayla örneği
VADE = (14, 21, 28)
J, I = ((90 - sy.LA) / 2.5).astype(int), (sy.LO / 2.5).astype(int)


def _bir(c, m, d, s):
    kod = "gec00" if m == 0 else f"gep{m:02d}"
    u = f"{GE}/gefs.{d:%Y%m%d}/00/atmos/pgrb2ap5/{kod}.t00z.pgrb2a.0p50.f{24 * s:03d}"
    for _ in range(3):
        try:
            r = c.get(u + ".idx")
            if r.status_code != 200:
                return None
            sat = r.text.splitlines()
            i = next(k for k, x in enumerate(sat) if ":TMP:850 mb:" in x)
            h = ec.codes_new_from_message(c.get(u, headers={"Range": f"bytes={sat[i].split(':')[1]}-{int(sat[i + 1].split(':')[1]) - 1}"}).content)
            v = ec.codes_get_values(h).reshape(361, 720)[20:141:10, ::20] - 273.15
            ec.codes_release(h)
            return v.astype("float32")
        except httpx.HTTPError:
            time.sleep(1)
    return None


def _grup(isler):
    with httpx.Client(timeout=30) as c, ThreadPoolExecutor(28) as ex:
        return list(ex.map(lambda t: (t, _bir(c, *t)), isler))


def uyeler(yol: Path) -> np.ndarray:
    if not yol.exists():
        isler = [(m, d, s) for d in KIS for s in GUN for m in range(31)]
        a = np.full((len(KIS), len(GUN), 31, 13, 36), np.nan, "float32")
        with ProcessPoolExecutor(4) as ex:
            for r in ex.map(_grup, [isler[k::48] for k in range(48)]):
                for (m, d, s), v in r:
                    if v is not None:
                        a[KIS.index(d), GUN.index(s), m] = v
        np.save(yol, a)
    return np.load(yol)


def normal(gunler):
    return np.stack([an.normal("t850", [d])[0][np.ix_(J, I)] for d in gunler])


def iklim():
    """1991–2020 Aralık–Şubat: haftalık sapmanın oynaması ve soğuk haftaların payı (NCEP/NCAR; desen_egitim.py önbelleği)."""
    sys.path.insert(0, str(Path(__file__).parent))
    from desen_egitim import download
    with ThreadPoolExecutor(6) as ex:
        t = np.concatenate(list(ex.map(download, [(y, "t") for y in range(1991, 2021)])))
    t = t - 273.15 if t.mean() > 150 else t
    g = [date(1991, 1, 1) + timedelta(days=i) for i in range(len(t))]
    n = normal([date(2021, 1, 1) + timedelta(days=i) for i in range(365)])
    x = t - n[[min(d.timetuple().tm_yday, 365) - 1 for d in g]]
    h = np.cumsum(np.concatenate([np.zeros((1, 13, 36)), x]), axis=0)
    h, ay = (h[7:] - h[:-7]) / 7, np.array([d.month in (12, 1, 2) for d in g[3:-3]])
    h = h[ay]
    b = np.einsum("nij,rij->nr", h, sy.agirlik())
    sa, sb = h.std(0), b.std(0)
    return sa, sb, (h <= -sy.KES * sa).mean(0), (b <= -sy.KES * sb).mean(0)


def main(klasor: str):
    k = Path(klasor)
    F = uyeler(k / "uye.npy")
    with np.load(k / "harita_olcum.npz") as z:
        G, sira = z["G"][:, 1][:, J][:, :, I] - 273.15, {x: i for i, x in enumerate(z["gun"])}
    sa, sb, ia, ib = iklim()
    fark, w = an._const()["fark_gfs05_t850"][np.ix_(J, I)].astype(float), sy.agirlik()
    kis, ga, gb = np.array([d.year if d.month > 6 else d.year - 1 for d in KIS]), [], []
    for v, ad in enumerate(("11–17", "18–24", "25–31")):
        sl = slice(4 * v, 4 * v + 4)
        P, Y, A = [], [], []
        for i, d in enumerate(KIS):
            tam = [d + timedelta(days=s) for s in range(GUN[sl][0], GUN[sl][-1] + 1)]
            f = np.nanmean(F[i, sl] - normal([d + timedelta(days=s) for s in GUN[sl]])[:, None], axis=0) - fark
            y = np.mean(G[[sira[q.isoformat()] for q in tam]] - normal(tam), axis=0) - fark
            A.append((f <= -sy.KES * sa).mean(0))
            P.append((np.einsum("mij,rij->mr", f, w) <= -sy.KES * sb).mean(0))
            Y.append((w * y).sum((1, 2)) <= -sy.KES * sb)
        P, Y = np.array(P), np.array(Y, float)
        ga.append(np.mean(A, 0))
        gb.append(P.mean(0))
        # kış dışarıda: modelin olağan payı ve o bölgenin gerçek soğuma sıklığı öteki kışlardan
        disi = lambda x: np.stack([x[kis != q].mean(0) for q in kis])
        R, o, n = P / np.maximum(disi(P), 0.08), disi(Y), np.arange(len(P))
        print(ad, " ".join(f"| kat {a}–{b}: {Y[s].mean() / o[s].mean():.2f} (n={s.sum()})" for a, b in ((0, .6), (.6, 1), (1, 1.3), (1.3, 99))
                           if (s := (R >= a) & (R < b)).any()),
              f"| en çok gösterilen bölge soğudu %{100 * Y[n, R.argmax(1)].mean():.0f}, olağanı %{100 * o[n, R.argmax(1)].mean():.0f}")
    np.savez_compressed(sy.DATA, vade=np.array(VADE), sd_alan=sa.astype("float32"), sd_bolge=sb.astype("float32"), iklim_alan=ia.astype("float32"),
                        iklim_bolge=ib.astype("float32"), gefs_alan=np.array(ga, "float32"), gefs_bolge=np.array(gb, "float32"))


if __name__ == "__main__":
    main(sys.argv[1])
