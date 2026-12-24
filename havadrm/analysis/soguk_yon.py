"""Soğuk hava nereye sokuluyor? Haftalık üyelerin kaçında hangi bölge belirgin soğuk ve hava oraya hangi yoldan geliyor.

Bir üyede bölge, haftalık 850 hPa sapması doğal oynamanın 0,75 katından soğuksa "soğuk giriyor" sayılır. Pay, modelin kendi
olağan payına bölünür: GEFS uzak vadede bazı bölgeleri hep fazla soğuk gösterir. Sabitler ve geçmiş sınaması araclar/soguk_yon_olcum.py.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import akis

DATA = Path(__file__).resolve().parents[1] / "data" / "soguk_yon.npz"
LA, LO = np.arange(80, 19, -5), np.arange(0, 360, 10)            # sabitlerin ızgarası
IZ_LO = np.arange(0, 360, 5)                                     # uygulamaya giden alan 5° × 5°
KES = 0.75
YONELIYOR, COK, UZAK = 1.3, 1.7, 0.6                             # olağanın katı
AZ_UYE = 5
OK_VADESI = 17       # gün; bundan sonra soğuğun doğuda mı batıda mı olacağı geçmişte yazı tura tuttu, yol çizilmez
# ad, yönelme hali, enlemler, boylamlar, etiketin yeri
BOLGE = (("Balkanlar ve Marmara", "Balkanlar ve Marmara'ya", (40, 45), (20, 30), (42.5, 24)),
         ("Ukrayna", "Ukrayna'ya", (50,), (30, 40), (50, 34)),
         ("Hazar çevresi", "Hazar çevresine", (40, 45, 50), (50,), (46, 50)),
         ("Doğu Akdeniz", "Doğu Akdeniz'e", (30, 35), (30, 40), (34, 34)),
         ("Orta Avrupa", "Orta Avrupa'ya", (45, 50, 55), (10, 20), (50, 15)),
         ("İtalya", "İtalya'ya", (40, 45), (10,), (42.5, 12)),
         ("Batı Avrupa", "Batı Avrupa'ya", (45, 50, 55), (350, 0), (49, 0)),
         ("İspanya", "İspanya'ya", (40,), (350, 0), (40, -4)),
         ("İskandinavya", "İskandinavya'ya", (60, 65, 70), (10, 20, 30), (64, 18)))


def agirlik() -> np.ndarray:
    w = np.zeros((len(BOLGE), len(LA), len(LO)))
    for r, (_, _, a, o, _) in enumerate(BOLGE):
        w[r] = np.isin(LA, a)[:, None] * np.isin(LO, o)[None, :] * np.cos(np.radians(LA))[:, None]
        w[r] /= w[r].sum()
    return w


@lru_cache
def _sabit() -> dict:
    with np.load(DATA) as z:
        return {k: z[k].astype(float) for k in z.files}


def _olagan(ad: str, model: str, vade: float) -> np.ndarray:
    """Olağan pay: yakında 1991–2020 iklimi, GEFS'te vadeyle kendi eski tahminlerindeki paya geçer."""
    c = _sabit()
    if model != "gfs05":
        return c[f"iklim_{ad}"]
    v, t = np.concatenate([[7], c["vade"]]), np.concatenate([c[f"iklim_{ad}"][None], c[f"gefs_{ad}"]])
    k = int(np.clip(np.searchsorted(v, vade) - 1, 0, len(v) - 2))
    u = float(np.clip((vade - v[k]) / (v[k + 1] - v[k]), 0, 1))
    return (1 - u) * t[k] + u * t[k + 1]


def _boylam(a: np.ndarray) -> np.ndarray:
    """10° boylam ızgarası → 5°"""
    b = np.empty((a.shape[0], len(IZ_LO)))
    b[:, ::2], b[:, 1::2] = a, (a + np.roll(a, -1, axis=1)) / 2
    return b


def yuvarla(kat, adim: int = 100) -> np.ndarray:
    """Olağanın katı × adım, tam sayı. Yuvarlama kararı değiştirmez: 1,292 kat 1,30 olup boyanmaz, 0,604 kat 0,60 olup "uzak" sayılmaz."""
    q = np.rint(np.asarray(kat, float) * adim)
    for e in (YONELIYOR, COK):
        q = np.where((kat < e) & (q >= round(e * adim)), round(e * adim) - 1, q)
    return np.where((kat > UZAK) & (q <= round(UZAK * adim)), round(UZAK * adim) + 1, q)


def b64(kat: np.ndarray) -> str:
    """Olağanın katı → uint8, 1/50 adım"""
    return base64.b64encode(np.clip(yuvarla(kat, 50), 0, 255).astype("uint8").tobytes()).decode()


def kat_alani(sapma: dict[str, np.ndarray], sd: np.ndarray, olagan: np.ndarray) -> np.ndarray:
    """{model: [üye, LA, IZ_LO]} → her yerde "sapma ≥ 0,75 sd" payının olağan paya oranı. sd, olagan: LA × LO. Beşten az üyeyle hiçbir yer boyanmaz."""
    v = {m: a >= KES * _boylam(sd) for m, a in sapma.items()}
    k = np.mean([x.mean(axis=0) for x in v.values()], axis=0) / np.maximum(_boylam(olagan), 0.08)
    return np.where(sum(x.sum(axis=0) for x in v.values()) < AZ_UYE, np.minimum(k, YONELIYOR - 0.02), k)


def hafta(t850: dict[str, np.ndarray], msl: dict[str, np.ndarray], n_t: np.ndarray, n_msl: np.ndarray, vade: float) -> dict:
    """t850, msl: {model: üyelerin haftalık sapması [üye, enlem, boylam]}; n_*: haftanın normali; vade: hafta ortasına kalan gün."""
    c, w = _sabit(), agirlik()
    j, i, i5 = ((90 - LA) / 2.5).astype(int), (LO / 2.5).astype(int), (IZ_LO / 2.5).astype(int)
    soguk = {m: np.einsum("mij,rij->mr", a[:, j][:, :, i], w) <= -KES * c["sd_bolge"] for m, a in t850.items()}
    pay = np.mean([s.mean(axis=0) for s in soguk.values()], axis=0)
    kat = pay / np.maximum(np.mean([_olagan("bolge", m, vade) for m in t850], axis=0), 0.08)
    kat = yuvarla(kat) / 100
    alan = kat_alani({m: -a[:, j][:, :, i5] for m, a in t850.items()}, c["sd_alan"], np.mean([_olagan("alan", m, vade) for m in t850], axis=0))
    N, bolge, ok = sum(len(s) for s in soguk.values()), [], []
    for r, b in enumerate(BOLGE):
        n = int(sum(s[:, r].sum() for s in soguk.values()))
        bolge.append([n, round(float(pay[r]), 2), round(float(kat[r]), 2)])
        if kat[r] < YONELIYOR or n < AZ_UYE:
            continue
        if vade > OK_VADESI:
            ok.append([r, []])
            continue
        # soğuğun girdiği üyelerin ortak havası: yol, onların ortalama akışından geriye izlenir
        T = n_t + np.concatenate([t850[m][s[:, r]] for m, s in soguk.items()]).mean(axis=0)
        P = n_msl + np.concatenate([msl[m][s[:, r]] for m, s in soguk.items()]).mean(axis=0)
        p = akis.iz(*akis.ruzgar(P, T), *b[4], 1800, -1)
        soguktan = len(p) >= 6 and float(akis.at(T, *p[-1]) - akis.at(T, *p[0])) <= -1.5     # yol daha soğuk yerden gelmiyorsa ok çizilmez, yalnız ad yazılır
        ok.append([r, akis._nokta(p[::-1]) if soguktan else []])
    return {"n": N, "b": bolge, "ok": ok, "d": b64(alan)}
