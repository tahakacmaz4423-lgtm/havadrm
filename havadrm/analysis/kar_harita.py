"""Kar haritası: yağan kar, yerde biriken kar ve ne kadarının tuttuğu; ilçe ilçe ve saat saat.

Dört atmosfer hesabının ham alanları 31 noktadan 2 km'lik ızgaraya taşınır; sıcaklık her hücrenin yüksekliğine göre düzeltilir ve yağışın türü
ile kar suyu, saatlik tahminin aynı modeliyle (`kendi.py`) hücre hücre yeniden hesaplanır. Yağış miktarı yükseklikle artırılmaz.

Yerdeki kar: olay sürerken saatlik tahmindeki gibi `hourly.tutma` kadar birikir, olay bitince oturur ve erir. Erime sabitleri dört istasyonun 15 kışlık
kalınlık ölçümüyle seçildi (`araclar/erime_olcum.py`), aralık 62 kar olayıyla ölçüldü (`araclar/tutma_firtina.py`): hesap çoğunlukla az söyler, 62 olayın
üçte birinde ölçülen, saatlik tahminin aralığını da aştı; haritanın aralığı bu yüzden daha geniş. Yol, çatı ve güneş alan yamaç ayrımı yoktur; hesap açık, düz zemin içindir.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..config import Point
from ..sources.hourly import DISTRICTS, local
from . import kendi
from .thermo import rh_from_dewpoint
from .yaklasan import _an

IZGARA = Path(__file__).resolve().parents[1] / "data/kar_izgara.json"
# ilçe noktalarının boş bıraktığı yerler ve il sınırının dışı: ara değer kenarda uydurulmasın
EK = [Point(f"x{i}", "", a, b) for i, (a, b) in enumerate([
    (41.10, 27.95), (41.28, 28.12), (41.45, 28.10), (41.48, 28.33), (41.30, 28.40), (41.30, 28.66), (41.22, 28.90), (41.09, 28.85), (40.98, 28.20),
    (41.13, 29.33), (41.03, 29.45), (41.12, 29.88), (40.98, 29.75), (40.92, 29.42), (40.80, 29.40), (40.95, 29.13)])]
NOKTA = DISTRICTS + EK
KATLI = 6.5e-3                                               # °C/m
TAZE = 1.18                                                  # 1 mm kar suyu, hepsi tutarsa kaç cm (`hourly.tutma` ile aynı üst sınır)
OTURMA, ERIME, YAGMUR = .01, .04, .2                         # saatte oransal oturma; cm / (°C·saat); cm / mm yağmur
ESIK = .02                                                   # mm kar suyu / saat: bunun altı kar saati sayılmaz
ARA = 12                                                     # saat; bundan uzun kesinti ayrı kar olayıdır
SONRA = 24                                                   # kar bittikten sonra gösterilen saat
OLASI = .10                                                  # ilçe noktalarında saatlik kar olasılığı bunu geçince harita hesaplanır


@lru_cache
def izgara() -> dict:
    z = json.loads(IZGARA.read_text())
    a = {k: np.array(z[k], float) for k in ("lat", "lon", "h")}
    A = np.zeros((len(z["ilce"]), len(a["h"])))
    for i, v in enumerate(z["ilce"].values()):
        for j, n in v:
            A[i, j] = n
    return a | {"ad": list(z["ilce"]), "A": A}


def _agirlik(N: list[Point]) -> np.ndarray:
    """Noktalardan hücrelere doğrusal taşıma (hücre × nokta); üçgenler içinde düz geçiş, dışında en yakın üç noktanın ağırlığı."""
    from scipy.spatial import Delaunay
    z = izgara()
    P = np.array([[p.lon * .7524, p.lat] for p in N])
    C = np.stack([z["lon"] * .7524, z["lat"]], 1)
    D = Delaunay(P)
    s = D.find_simplex(C)
    W = np.zeros((len(C), len(P)))
    for i, k in enumerate(s):
        if k >= 0:
            b = D.transform[k, :2] @ (C[i] - D.transform[k, 2])
            W[i, D.simplices[k]] = [*b, 1 - b.sum()]
        else:
            d = np.hypot(*(P - C[i]).T)
            j = np.argsort(d)[:3]
            W[i, j] = 1 / np.maximum(d[j], 1e-3) ** 2 / (1 / np.maximum(d[j], 1e-3) ** 2).sum()
    return W


def _vadele(p: np.ndarray, saat: np.ndarray) -> np.ndarray:
    """`kendi.vadele`nin dizi biçimi: p [hücre, saat]"""
    v = kendi.katsayi().get("vade")
    if not v:
        return p
    a, b = (np.interp(np.clip(saat, 0, None), [0, 24, 48], [x0, v[0][i], v[1][i]]) for i, x0 in ((0, 0.0), (1, 1.0)))
    q = np.clip(p, 1e-6, 1 - 1e-6)
    return np.where(saat > 0, kendi.sig(a + b * np.log(q / (1 - q))), p)


def alanlar(models: dict, yuksek: dict, H: list[datetime], sst: float) -> dict[str, dict]:
    """{model: hücrelere taşınmış ham alanlar [hücre, saat]}"""
    z = izgara()
    say = lambda x: np.nan if x is None else float(x)
    out = {}
    for m in sorted({m for v in models.values() for m in v}):
        N = [p for p in NOKTA if m in models.get(p.key, {})]
        if len(N) < 12:
            continue
        f = {k: np.array([[say(models[p.key][m].get(t, {}).get(k)) for t in [H[0] - timedelta(hours=1), *H, H[-1] + timedelta(hours=1)]] for p in N]) for k in ("mm", "t", "td", "t850", "wd850", "ws850")}
        hy = np.array([(q.get(m) if isinstance(q := yuksek.get(p.key), dict) else q) or 0.0 for p in N])
        rh = rh_from_dewpoint(f["t"], np.where(np.isfinite(f["td"]), f["td"], f["t"] - 2))
        a = np.radians(f["wd850"])
        G = {"mm": np.clip(f["mm"], 0, None), "t": f["t"] + KATLI * hy[:, None], "rh": rh, "t850": f["t850"], "u": -f["ws850"] * np.sin(a), "v": -f["ws850"] * np.cos(a)}
        W = _agirlik(N)
        c = {k: W @ v for k, v in G.items()}                       # eksik saat bütün hücrelerde eksik kalır
        mm = np.clip(c["mm"], 0, None)
        q = {"mm": mm[:, 1:-1], "once": np.where(np.isfinite(mm[:, :-2]), mm[:, :-2], mm[:, 1:-1]), "sonra": np.where(np.isfinite(mm[:, 2:]), mm[:, 2:], mm[:, 1:-1])}
        c = {k: v[:, 1:-1] for k, v in c.items()}
        out[m] = q | {"t": c["t"] - KATLI * z["h"][:, None], "rh": np.clip(c["rh"], 1, 100), "t850": c["t850"], "ws850": np.hypot(c["u"], c["v"]),
                      "wd850": np.degrees(np.arctan2(-c["u"], -c["v"])) % 360, "sst": np.full(c["t"].shape, float(sst))}
    return out


def kar_suyu(F: list[dict], saat: np.ndarray) -> tuple[np.ndarray, ...]:
    """(kar suyu mm, yağmur mm, sıcaklık, saatlik kar olasılığı) [hücre, saat]; `hourly.build` ile aynı karar kuralı"""
    P = kendi.birlestir([kendi.puan(f) for f in F])
    py = _vadele(P["yagis"], saat)
    ort = lambda k: np.nanmean(np.stack([f[k] for f in F]), 0)
    mm, t, e = ort("mm"), ort("t"), kendi.katsayi()["esik"]["yagis"]
    yagar = ((mm >= .05) | (py >= max(.5, e))) & (py >= e)
    k = np.where(~yagar | ~(P["karma"] >= .5), 0.0, np.where(P["kar"] < .5, .5 * P["karma"], P["kar"]))
    mm = np.where(yagar, np.maximum(mm, .1), mm)
    w = np.nan_to_num(mm * k)
    return w, np.nan_to_num(mm) - w, t, np.nan_to_num(py * P["kar"])


def aralik(cm: float) -> list[int]:
    """Bir kar olayının yerdeki en yüksek kalınlığı cm denince ölçülenin genelde kaldığı aralık (`araclar/tutma_firtina.py`)."""
    return [max(0, round(.6 * cm - 2)), round(6 + 1.5 * cm)]


def ortu(w: np.ndarray, yagmur: np.ndarray, t: np.ndarray, b: int) -> np.ndarray:
    """Yerdeki kar (cm), saatlerin sonunda [hücre, saat]; b: olayın son kar saati, erime ondan sonra başlar"""
    ek = TAZE * w / (1 + np.exp((np.nan_to_num(t, nan=9.0) - 1.02) / .44))
    d, out = np.zeros(len(w)), np.zeros(w.shape)
    for i in range(w.shape[1]):
        d = d + ek[:, i] if i <= b else np.clip(d * (1 - OTURMA) - ERIME * np.clip(np.nan_to_num(t[:, i], nan=9.0), 0, None) - YAGMUR * yagmur[:, i], 0, None)
        out[:, i] = d
    return out


KOD = "".join(chr(c) for c in range(35, 127) if chr(c) not in "\\<&")


def kodla(cm: np.ndarray) -> str:
    """cm → hücre başına bir harf: 20 cm'ye kadar yarım cm, sonrası 1 cm adımla"""
    q = np.where(cm < 20, np.round(cm * 2), 40 + np.round(cm - 20)).astype(int)
    return "".join(KOD[i] for i in np.clip(q, 0, len(KOD) - 1))


def olaylar(var: np.ndarray) -> list[tuple[int, int]]:
    """Kar olan saatler → (ilk, son) dilimleri"""
    L: list[list[int]] = []
    for i in np.flatnonzero(var):
        if L and i - L[-1][1] <= ARA:
            L[-1][1] = int(i)
        else:
            L.append([int(i), int(i)])
    return [tuple(x) for x in L]


def gerekli(ilceler: dict[str, dict]) -> bool:
    """İlçe noktalarının saatlik tahmininde kar ihtimali var mı?"""
    return any(r["sf"][:1] in ("k", "s") or (r.get("pk") or 0) >= OLASI for x in ilceler.values() for r in x["rows"])


def build(models: dict, yuksek: dict, sst: float, now: datetime, ufuk: int = 96) -> dict:
    """Haritanın belgesi. Kar yoksa {"var": False}."""
    h0 = now.replace(minute=0, second=0, microsecond=0)
    T = sorted({t for v in models.values() for r in v.values() for t in r if h0 - timedelta(hours=47) <= t <= h0 + timedelta(hours=ufuk)})
    if len(T) < 12:
        raise ValueError("kar haritası için saatlik alan yok")
    H = [T[0] + timedelta(hours=i) for i in range(int((T[-1] - T[0]).total_seconds() // 3600))]
    saat = np.array([(t - h0).total_seconds() / 3600 for t in H])
    F = alanlar(models, yuksek, H, sst)
    if not F:
        raise ValueError("kar haritası için yeterli nokta yok")
    z = izgara()
    ic = z["A"].sum(0) > 0
    w, yag, t, pk = kar_suyu(list(F.values()), saat)
    var = (w[ic] >= ESIK).mean(0) >= .02                          # ilin en az %2'sinde kar
    L = [o for o in olaylar(var) if saat[o[1]] >= -SONRA]
    if not L:
        return {"var": False}
    n = next((i for i, o in enumerate(L) if saat[o[1]] >= 0), len(L) - 1)            # süren ya da gelen kar; yoksa yeni biten
    a, b = L[n]
    son = min(len(H) - 1, b + SONRA)
    icinde = (np.arange(len(H)) >= a) & (np.arange(len(H)) <= b)                     # yalnız bu olayın karı
    w0 = np.where(icinde, w, 0.0)
    yer = ortu(w0, yag, t, b)
    taze = TAZE * np.cumsum(w0, 1)
    adim = 3 if son - a <= 96 else 6
    S = sorted({min(i, son) for i in range(a + adim - 1, son + adim, adim)})
    ort = lambda x: (z["A"] @ x) / z["A"].sum(1, keepdims=True)
    Y, C, SU = ort(yer), ort(taze), ort(w0)
    M = [ort(ortu(np.where(icinde, x[0], 0.0), x[1], x[2], b)).max(1) for x in (kar_suyu([f], saat) for f in F.values())]
    ilce, PK = {}, ort(pk)
    for i, ad in enumerate(z["ad"]):
        hc = z["A"][i] > 0
        ep = int(Y[i].argmax())
        ku = np.flatnonzero(SU[i] >= ESIK)
        biter = next((j for j in range(ep, len(H)) if Y[i, j] < 1), None) if Y[i, ep] >= 1 else None
        ilce[ad] = {"y": [round(float(Y[i, s]), 1) for s in S], "t": [round(float(C[i, s]), 1) for s in S], "f": round(float(C[i, b]), 1), "mx": round(float(Y[i, ep]), 1), "en": (H[ep] + timedelta(hours=1)).isoformat(),
                    "alt": round(float(np.quantile(yer[hc][:, ep], .1)), 1), "ust": round(float(np.quantile(yer[hc][:, ep], .9)), 1), "ar": aralik(float(Y[i, ep])),
                    "mod": [round(float(f(Y[i, ep], *(m[i] for m in M))), 1) for f in (min, max)], "p": round(float(PK[i, a:b + 1].max()), 2),
                    "bas": H[ku[0]].isoformat() if len(ku) else None, "son": (H[ku[-1]] + timedelta(hours=1)).isoformat() if len(ku) else None,
                    "git": (H[biter] + timedelta(hours=1)).isoformat() if biter is not None else None}
    en = max(ilce, key=lambda k: ilce[k]["mx"])
    x, bas, bit = ilce[en], H[a], H[b] + timedelta(hours=1)
    acik = saat[b] >= saat[-1] - 3                                # tahminin sonunda hâlâ kar var: bitişi bilinmiyor
    if bit <= now:
        bs = f"Kar {_an(bit)} civarı bitti"
    elif bas <= now:
        bs = "Kar sürüyor" + ("" if acik else f", {_an(bit)} civarı bitiyor")
    else:
        bs = f"Kar {_an(bas)} civarı başlıyor"
    bs += f". Yerde en çok {en} tarafında birikir: {x['mx']:.0f} cm civarı, {x['ar'][0]}–{x['ar'][1]} cm olabilir." if x["mx"] >= 1 else ". Yerde tutacak miktar görünmüyor."
    if acik:
        bs += " Karın sonu bu tahminde görünmüyor, miktar artabilir."
    return {"var": True, "baslik": bs, "bas": bas.isoformat(), "son": bit.isoformat(), "acik": bool(acik), "an": [(H[s] + timedelta(hours=1)).isoformat() for s in S],
            "taze": [kodla(taze[:, s]) for s in S], "yer": [kodla(yer[:, s]) for s in S], "ilce": ilce, "enc": en, "model": list(F),
            "once": n > 0, "sonra": H[L[n + 1][0]].isoformat() if len(L) > n + 1 else None}


def ozet(k: dict, t: str) -> dict:
    """Güncellemeden güncellemeye kıyas için saklanan kısa kayıt"""
    return {"t": t, "bas": k["bas"], "son": k["son"], "i": {ad: [x["mx"], x["f"]] for ad, x in k["ilce"].items()}}
