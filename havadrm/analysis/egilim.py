"""Uzak haftanın dört haritası tek ölçütle: üyelerde o hava olağandan sık mı?

Bir üyede yer, haftalık sapması doğal oynamanın 0,75 katını geçerse belirgin (soğuk/ılık, alçak/yüksek) sayılır. Pay, modelin kendi
eski tahminlerindeki olağan payına bölünür; 1,3 katı ve üstü, en az 5 üyeyle ve öteki yanı %15 geçerse boyanır (son koşul uygulama/anomali.js'de). Aynı ölçüt soguk_yon.py'dedir, bu yüzden "Normalden farkı"
haritasındaki mavi ile "Soğuğun yönü" haritasındaki mavi aynı yerdir. Sabitler ve geçmiş sınaması: araclar/egilim_olcum.py.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[1] / "data" / "egilim.npz"
LA, LO = np.arange(80, 19, -5), np.arange(0, 360, 10)
KES, SIK = 0.75, 1.3
# bizim için okunan göstergeler: (alan, [(işaret, (güney, kuzey, batı, doğu))])
YER = {"biz_t": ("t850", [(1, (40, 45, 20, 30))]), "biz_z": ("z500", [(1, (35, 45, 20, 30))]),
       "avrupa": ("msl", [(1, (45, 55, 0, 30))])}      # alçakken bize güneybatının ılığı, yüksekken kuzeyin soğuğu gelir


def ortalama(a: np.ndarray, yer) -> np.ndarray:
    """a: [..., enlem, boylam] (LA × LO) → göstergenin değeri [...]"""
    x, out = (LO + 180) % 360 - 180, 0.0
    for s, (g, k, b, d) in yer[1]:
        w = ((LA >= g) & (LA <= k))[:, None] * ((x >= b) & (x <= d))[None, :] * np.cos(np.radians(LA))[:, None]
        out = out + s * np.einsum("...ij,ij->...", a, w) / w.sum()
    return out


@lru_cache
def _sabit() -> dict:
    with np.load(DATA) as z:
        return {k: z[k].astype(float) for k in z.files}


def olagan(ad: str, model: str, vade: float) -> np.ndarray:
    """Olağan pay: yakında 1991–2020 iklimi, GEFS'te vadeyle kendi eski tahminlerindeki paya geçer."""
    c = _sabit()
    if model != "gfs05":
        return c[f"iklim_{ad}"]
    v, t = np.concatenate([[7], c["vade"]]), np.concatenate([c[f"iklim_{ad}"][None], c[f"gefs_{ad}"]])
    k = int(np.clip(np.searchsorted(v, vade) - 1, 0, len(v) - 2))
    u = float(np.clip((vade - v[k]) / (v[k + 1] - v[k]), 0, 1))
    return (1 - u) * t[k] + u * t[k + 1]


def hafta(an: dict, i: int, vade: float) -> dict:
    """an[alan][i]: {model: üyelerin haftalık sapması [üye, enlem, boylam]} → alanların olağanın katı ızgaraları (80–20K 5° × 5°) ve bizim göstergeler.

    850 hPa'nın soğuk yanı soguk_yon.hafta'dadır ("yon"). biz: {gösterge: [alt üye, alt kat, üst üye, üst kat]}"""
    from . import soguk_yon as sy
    c, j, k = _sabit(), ((90 - LA) / 2.5).astype(int), (sy.IZ_LO / 2.5).astype(int)
    X = {f: {m: a[:, j][:, :, k] for m, a in an[f][i].items()} for f in ("t850", "z500", "msl")}
    ref = lambda f, ad: np.mean([olagan(ad, m, vade) for m in X[f]], axis=0)      # payda, o alanı gerçekten veren modellerindir
    out = {}
    for f, yanlar in (("t850", ("ust",)), ("z500", ("alt", "ust")), ("msl", ("alt", "ust"))):
        out[f] = {y: sy.b64(sy.kat_alani({m: a if y == "ust" else -a for m, a in X[f].items()}, c[f"sd_{f}"], ref(f, f"{f}_{y}"))) for y in yanlar}
    biz = {}
    for ad, yer in YER.items():
        v, r = {m: ortalama(a[:, :, ::2], yer) for m, a in X[yer[0]].items()}, []
        for s, y in ((-1, "alt"), (1, "ust")):
            b = {m: s * a >= KES * c[f"sd_{ad}"] for m, a in v.items()}
            r += [int(sum(x.sum() for x in b.values())), float(sy.yuvarla(np.mean([x.mean() for x in b.values()]) / max(ref(yer[0], f"{ad}_{y}"), 0.08))) / 100]
        biz[ad] = r
    return {**out, "biz": biz}
