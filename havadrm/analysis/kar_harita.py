"""Kar haritası: yağan kar, yerde biriken kar ve ne kadarının tuttuğu; ilçe ilçe ve saat saat.

Dört atmosfer hesabının ham alanları 31 noktadan 2 km'lik ızgaraya taşınır; sıcaklık her hücrenin yüksekliğine göre düzeltilir ve yağışın türü
ile kar suyu, saatlik tahminin aynı modeliyle (`kendi.py`) hücre hücre yeniden hesaplanır. Yağış miktarı yükseklikle artırılmaz.

Yerdeki kar her hücrede kesintisiz yürür: o hücreye kar yağan saatte `hourly.tutma` kadar birikir, yağmayan saatte oturur ve erir; başka bir ilçede
karın sürmesi erimeyi durdurmaz, yeni yağış eski karın üstüne eklenir. Hesap beş gün öncesinden başlar, daha eski kar bilinmez. Erime sabitleri
(`araclar/erime_olcum.py`) ve aralık (`araclar/tutma_firtina.py`) dört istasyonun kalınlık ölçümüyle sınandı; ilçe ilçe sınanmadı. Hesap büyük karlarda
çoğunlukla az söyler. Yol, çatı ve güneş alan yamaç ayrımı yoktur; açık, düz zemin içindir.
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
ARA = 12                                                     # saat; kar en az bu kadar kesilirse ayrı olaydır
SONRA = 24                                                   # kar bittikten (yerde kar duruyorsa şu andan) sonra gösterilen saat
GERI = 119                                                   # yerdeki karın hesabı bu kadar saat önceden başlar
UZAK = 40.0                                                  # km; bundan yakında verisi olan nokta yoksa hücre boş kalır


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


def _tasi(W: np.ndarray, U: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Noktalar → hücreler. O saatte verisi olmayan noktanın payı en yakın verili noktalara geçer; UZAK km içinde veri yoksa hücre boş (NaN) kalır."""
    x = np.isfinite(v)
    if x.all():
        return W @ v
    out = np.full((len(W), v.shape[1]), np.nan)
    for d in np.unique(x, axis=1).T:                              # aynı noktaları eksik olan saatler birlikte
        s = (x == d[:, None]).all(0)
        if d.any():
            A = W[:, d] + (1 - W[:, d].sum(1, keepdims=True)) * (y := U[:, d] ** -2.0) / y.sum(1, keepdims=True)
            out[:, s] = np.where(U[:, d].min(1, keepdims=True) <= UZAK, A @ v[d][:, s], np.nan)
    return out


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
        hy = np.array([say(q.get(m) if isinstance(q := yuksek.get(p.key), dict) else q) for p in N])      # bilinmeyen yükseklik 0 m sayılmaz: noktanın sıcaklığı kullanılmaz
        if np.isfinite(hy).sum() < 12:
            continue
        rh = rh_from_dewpoint(f["t"], np.where(np.isfinite(f["td"]), f["td"], f["t"] - 2))
        a = np.radians(f["wd850"])
        G = {"mm": np.clip(f["mm"], 0, None), "t": f["t"] + KATLI * hy[:, None], "rh": rh, "t850": f["t850"], "u": -f["ws850"] * np.sin(a), "v": -f["ws850"] * np.cos(a)}
        W = _agirlik(N)
        U = np.maximum(np.hypot(z["lat"][:, None] - [p.lat for p in N], (z["lon"][:, None] - [p.lon for p in N]) * np.cos(np.radians(41.1))) * 111, 1)
        c = {k: _tasi(W, U, v) for k, v in G.items()}
        mm = np.clip(c["mm"], 0, None)
        q = {"mm": mm[:, 1:-1], "once": np.where(np.isfinite(mm[:, :-2]), mm[:, :-2], mm[:, 1:-1]), "sonra": np.where(np.isfinite(mm[:, 2:]), mm[:, 2:], mm[:, 1:-1])}
        c = {k: v[:, 1:-1] for k, v in c.items()}
        out[m] = q | {"t": c["t"] - KATLI * z["h"][:, None], "rh": np.clip(c["rh"], 1, 100), "t850": c["t850"], "ws850": np.hypot(c["u"], c["v"]),
                      "wd850": np.degrees(np.arctan2(-c["u"], -c["v"])) % 360, "sst": np.full(c["t"].shape, float(sst))}
    return out


def kar_suyu(F: list[dict], saat: np.ndarray) -> tuple[np.ndarray, ...]:
    """(kar suyu mm, yağmur mm, sıcaklık, saatlik kar olasılığı) [hücre, saat]; `hourly.build` ile aynı karar kuralı, veri yoksa NaN"""
    P = kendi.birlestir([kendi.puan(f) for f in F])
    py = _vadele(P["yagis"], saat)
    def ort(k):
        x = np.stack([f[k] for f in F])
        n = np.isfinite(x).sum(0)
        return np.where(n, np.nansum(x, 0) / np.maximum(n, 1), np.nan)

    mm, t, e = ort("mm"), ort("t"), kendi.katsayi()["esik"]["yagis"]
    yok = ~(np.isfinite(mm) & np.isfinite(P["yagis"]) & np.isfinite(P["karma"]))      # hiçbir modelin verisi yok: kuru hava sayılmaz
    yagar = ((mm >= .05) | (py >= max(.5, e))) & (py >= e)
    k = np.where(~yagar | ~(P["karma"] >= .5), 0.0, np.where(P["kar"] < .5, .5 * P["karma"], P["kar"]))
    mm = np.where(yagar, np.maximum(mm, .1), mm)
    w = np.where(yok, np.nan, mm * np.nan_to_num(k))
    return w, mm - w, np.where(yok, np.nan, t), np.where(yok, np.nan, py * P["kar"])


def aralik(cm: float) -> list[int]:
    """Bir kar olayının yerdeki en yüksek kalınlığı cm denince ölçülenin genelde kaldığı aralık (`araclar/tutma_firtina.py`)."""
    return [max(0, round(.6 * cm - 2)), round(6 + 1.5 * cm)]


def ortu(w: np.ndarray, yagmur: np.ndarray, t: np.ndarray, otur: float = OTURMA, erit: float = ERIME, yg: float = YAGMUR) -> np.ndarray:
    """Yerdeki kar (cm), saatlerin sonunda [hücre, saat]. Verisi olmayan saatte kar olduğu gibi kalır: ne birikir ne erir."""
    var = np.isfinite(t) & np.isfinite(w)
    w, yagmur, t = np.nan_to_num(w), np.nan_to_num(yagmur), np.nan_to_num(t)
    ek = np.where(var, TAZE * w / (1 + np.exp((t - 1.02) / .44)), 0)
    er = np.where(var, erit * np.clip(t, 0, None) + yg * yagmur, 0)
    kar = w >= ESIK
    d, out = np.zeros(len(w)), np.zeros(w.shape)
    for i in range(w.shape[1]):
        d = np.where(kar[:, i], d + ek[:, i], np.clip(d * (1 - otur * var[:, i]) - er[:, i], 0, None))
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


def gerekli(models: dict) -> bool:
    """Kaba eleme: son beş günde ya da önümüzdeki saatlerde kar olabilecek kadar soğukta yağış var mı? (yüksek hücreler noktadan 3° soğuk olabilir)"""
    return any((h.get("mm") or 0) >= .05 and h.get("t") is not None and h["t"] <= 5 for v in models.values() for r in v.values() for h in r.values())


def _yukseklik(yer: np.ndarray, a: np.ndarray, h: np.ndarray) -> dict:
    """İlçenin alçak ve yüksek üçte birindeki kar; arada 100 m yoksa ayrım yapılmaz. a: hücrelerin ilçedeki payı"""
    j = np.flatnonzero(a > 0)
    j = j[np.argsort(h[j])]
    p = np.cumsum(a[j]) / a[j].sum()
    A, U = j[p <= max(1 / 3, p[0])], j[p > 2 / 3]
    ort = lambda x, q: float(np.average(x[q], weights=a[q]))
    if ort(h, U) - ort(h, A) < 100:
        return {}
    return {"alt": round(ort(yer, A), 1), "ust": round(ort(yer, U), 1), "mt": [round(ort(h, A), -1), round(ort(h, U), -1)]}


def build(models: dict, yuksek: dict, sst: float, now: datetime, ufuk: int = 96) -> dict:
    """Haritanın belgesi. Yağan, gelen ya da yerde duran kar yoksa {"var": False}."""
    h0 = now.replace(minute=0, second=0, microsecond=0)
    T = sorted({t for v in models.values() for r in v.values() for t in r if h0 - timedelta(hours=GERI) <= t <= h0 + timedelta(hours=ufuk)})
    if len(T) < 12:
        raise ValueError("kar haritası için saatlik alan yok")
    H = [T[0] + timedelta(hours=i) for i in range(int((T[-1] - T[0]).total_seconds() // 3600))]
    F = alanlar(models, yuksek, H, sst)
    if not F:
        raise ValueError("kar haritası için yeterli nokta yok")
    z = izgara()
    pay = z["A"].sum(0) / z["A"].sum()                            # hücrenin il yüzölçümündeki payı
    saat = np.array([(t - h0).total_seconds() / 3600 for t in H])
    w, yag, t, pk = kar_suyu(list(F.values()), saat)
    dolu = pay @ (np.isfinite(w) & np.isfinite(t)) >= .9          # saatin verisi ilin en az %90'ında var
    if not dolu.any():
        raise ValueError("kar haritası için saatlik alan eksik")
    n = int(np.flatnonzero(dolu)[-1]) + 1                         # sondaki boş saatler "kar yok" sayılmaz, hiç gösterilmez
    H, saat, w, yag, t, pk, dolu = H[:n], saat[:n], w[:, :n], yag[:, :n], t[:, :n], pk[:, :n], dolu[:n]
    if saat[-1] < 0:
        raise ValueError("kar haritası için ileri saatlerin verisi yok")
    yer = ortu(w, yag, t)
    simdi = int(np.flatnonzero(saat <= 0)[-1]) if saat[0] <= 0 else 0
    yerde = pay @ (yer[:, simdi] >= 1) >= .01
    L = [o for o in olaylar(pay @ (np.nan_to_num(w) >= ESIK) >= .01) if saat[o[1]] >= -SONRA or yerde]
    if not L:
        return {"var": False}
    n = next((i for i, o in enumerate(L) if saat[o[1]] >= 0), len(L) - 1)            # süren ya da gelen kar; yoksa yeni biten
    a, b = L[n]
    son = min(len(H) - 1, max(b, simdi) + SONRA)
    ort = lambda x: (z["A"] @ x) / z["A"].sum(1, keepdims=True)
    w0 = np.where((np.arange(len(H)) >= a) & (np.arange(len(H)) <= b), np.nan_to_num(w), 0.0)      # "yağan" yalnız bu olayın karıdır
    taze = TAZE * np.cumsum(w0, 1)
    Y, C, SU, PK = ort(yer), ort(taze), ort(w0), ort(np.nan_to_num(pk))
    once = a > 0 and float(Y[:, a - 1].max()) >= .5               # bu olay başlarken yerde eski kar vardı
    kal = ortu(np.where(np.isfinite(w), w0, np.nan), yag, t) if once else yer         # yalnız yeni karın yerde kalan kısmı (tutma payı bundan)
    K = ort(kal)
    bas0 = min(a, simdi) if once else a
    adim = 3 if son - bas0 <= 96 else 6
    S = sorted({min(i, son) for i in range(bas0 + adim - 1, son + adim, adim)})
    M, yarim = {}, []
    for m, f in F.items():                                        # her model kendi başına, kendi saatlerinde
        x = kar_suyu([{k: v[:, :len(H)] for k, v in f.items()}], saat)
        if (pay @ np.isfinite(x[0][:, a:b + 1])).mean() < .8:
            yarim.append(m)
        else:
            M[m] = ort(ortu(*x[:3]))[:, max(0, a - ARA):son + 1].max(1)
    ilce = {}
    for i, ad in enumerate(z["ad"]):
        ep = a + int(Y[i, a:son + 1].argmax())
        ku = np.flatnonzero(SU[i] >= ESIK)
        biter = next((j for j in range(ep, len(H)) if Y[i, j] < 1), None) if Y[i, ep] >= 1 else None
        sat = lambda x: [round(float(x[i, s]), 1) for s in S]
        ilce[ad] = {"y": sat(Y), "t": sat(C), "f": round(float(C[i, b]), 1), "mx": round(float(Y[i, ep]), 1), "en": (H[ep] + timedelta(hours=1)).isoformat(),
                    "ar": aralik(float(Y[i, ep])), "mod": {m: round(float(v[i]), 1) for m, v in M.items()}, "p": round(float(PK[i, a:b + 1].max()), 2),
                    "bas": H[ku[0]].isoformat() if len(ku) else None, "son": (H[ku[-1]] + timedelta(hours=1)).isoformat() if len(ku) else None,
                    "git": (H[biter] + timedelta(hours=1)).isoformat() if biter is not None else None,
                    **({"k": sat(K), "eski": round(float(Y[i, a - 1]), 1)} if once else {}), **_yukseklik(yer[:, ep], z["A"][i], z["h"])}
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
    return {"var": True, "baslik": bs, "bas": bas.isoformat(), "son": bit.isoformat(), "acik": bool(acik), "adim": adim, "an": [(H[s] + timedelta(hours=1)).isoformat() for s in S],
            "taze": [kodla(taze[:, s]) for s in S], "yer": [kodla(yer[:, s]) for s in S], **({"kal": [kodla(kal[:, s]) for s in S]} if once else {}),
            "ilce": ilce, "enc": en, "model": list(M), "yarim": yarim, "bos": int((~dolu[a:son + 1]).sum()), "once": bool(once),
            "sonra": H[L[n + 1][0]].isoformat() if len(L) > n + 1 else None}


def ozet(k: dict | None, t: str) -> dict:
    """Her güncellemede saklanan kısa kayıt. durum: "kar", "yok" (hesap çalıştı, kar yok) ya da "hata" (hesap yapılamadı; kar yok demek değildir)"""
    if not k:
        return {"t": t, "durum": "hata"}
    if not k["var"]:
        return {"t": t, "durum": "yok"}
    return {"t": t, "durum": "kar", "bas": k["bas"], "son": k["son"], "model": k["model"], "i": {ad: [x["mx"], x["f"]] for ad, x in k["ilce"].items()}}
