"""İkinci ECMWF geçişi: aynı sabah ana raporun (main) indirdiği üye küpünü `gunluk35-yayin`in kendi küpüne çevirir.

İki küp aynı koşulardan, aynı 209 noktadan, aynı iletilerden kurulur; farkları hangi anın hangi koşudan okunduğudur. Sabah 05.41 UTC'de bu motorun istediği her (alan, koşu, adım) ana küpte vardır,
yalnız ilk günün 10 hPa yüksekliği (tek adım) ayrıca iner. Değer hesaplanmaz, satır satır taşınır. Tek satır, hafta ya da üye bile tutmazsa hiçbir şey yazılmaz ve küp eskisi gibi indirilir.
GEFS küpünün tamamı çevrilemez: ana rapor yakın günleri başka koşudan okur, haftalık dünya alanları bu yüzden farklıdır.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .. import config, net
from ..analysis import anomali
from ..sources import arsiv, ek7g

MODEL, UYE = "ecmwf_ifs025", list(ek7g.KOSU["ifs"][1])                      # üye numaraları; ana küp yalnız sayısını saklar
H = timedelta(hours=1)


def ana_plan(rs: list[tuple[datetime, int]], start: datetime, end: datetime) -> dict[str, list]:
    """main'in planı: alan başına [(geçerlilik anı, koşu, adım, dönem saati)]; her an, ona uzanan en yeni koşudan."""
    fields, step, _ = arsiv.MODELS[MODEL]
    out = {}
    for f in fields:
        rows, t = [], start - timedelta(hours=(start.hour % step[f][0]))
        if f in arsiv.ACCUM:
            t += timedelta(hours=step[f][0])
        while True:
            dt = step[f][0] if t - start <= timedelta(days=16) else step[f][1]
            if t.hour % dt:
                t += timedelta(hours=6)
                continue
            lag = timedelta(hours=dt if f in arsiv.ACCUM else 0)
            run = next(((r, int((t - r) / H)) for r, mx in rs if r + lag <= t and (t - r) / H <= mx), None)
            if run:
                rows.append((t, *run, dt))
            if t >= end:
                break
            t += timedelta(hours=dt)
        out[f] = rows
    return out


def _haftalar(P: dict, U: dict, pl: dict, wk: list, k: str) -> list[tuple | None]:
    """Hafta başına okunan satırlar [(an, koşu, adım)]: `arsiv._build`in seçimiyle."""
    X = []
    for R in sorted({x[1] for x in pl[k]}, reverse=True):
        S = [x[2:4] for x in P if x[0] == R] + ([U[R][:2]] if R in U else [])
        lo, hi = min(s[0] for s in S), max(s[1] for s in S)
        X.append(_gunler([x for x in pl[k] if x[1] == R and lo <= x[0] < hi], wk))
    return [max((x[i] for x in X if x[i]), key=lambda x: len({t.date() for t, *_ in x}), default=None) for i in range(len(wk))]


def _gunler(rows: list, wk: list) -> list[tuple | None]:
    out = []
    for a, b in wk:
        S = tuple(x[:3] for x in rows if a <= x[0].date() <= b)
        out.append(S if len({t.date() for t, *_ in S}) >= min(5, (b - a).days + 1) else None)
    return out


def _indir(L: list[tuple[str, datetime, int]], pts: tuple) -> dict:
    """{(alan, üye, koşu, adım): [nokta]}; yalnız ana küpte olmayan birkaç satır."""
    T = [t for f, r, s in L for t in arsiv._index_one(("ec", arsiv._ec_url(r, s), {f}, (r, s)))]
    with ThreadPoolExecutor(arsiv.THREADS) as ex:
        return {k: v for part in ex.map(lambda t: arsiv._fetch_one(t, pts), T) for k, v in part}


def cevir(ana: Path) -> str:
    """ana: main'in önbellek klasörü. Küpü `arsiv`in kendi önbelleğine yazar; sonucu (ya da neden yazmadığını) döner."""
    fields, _, days = arsiv.MODELS[MODEL]
    ilk, end = arsiv._window(days, config.TZ)
    start = min(ilk, arsiv._window(days, "UTC")[0])
    rs = arsiv.runs(MODEL, arsiv.simdi(), start)
    if not rs:
        return "tamamlanmış koşu yok"
    today = config.today_local()
    wk = anomali.weeks(today)
    hafta_sonu = arsiv._gece(wk[0][1] + timedelta(1)) if wk and wk[0][0] == today else None
    P = arsiv.parcalar(MODEL, rs, start, end)
    U, pl = arsiv.uzantilar(P, start, hafta_sonu, ilk), arsiv.plan(MODEL, rs, start, end, hafta_sonu, ilk)
    pts = tuple(arsiv.SNAP.get((MODEL, p.lat, p.lon), (p.lat, p.lon)) for p in arsiv.all_points())
    tag = f"{MODEL}_{rs[0][0]:%Y%m%d%H}_{rs[0][0]:%Y%m%d%H}_{start:%Y%m%d}"
    a0 = min(ilk, ilk.replace(hour=0))
    kaynak = Path(ana) / f"arsiv_{MODEL}_{rs[0][0]:%Y%m%d%H}_{rs[0][0]:%Y%m%d%H}_{a0:%Y%m%d}_{len(pts)}s.npz"
    hedef = net.CACHE_DIR / f"arsiv_{tag}_{len(pts)}k.npz"
    if hedef.exists():
        return "küp zaten var"
    if not kaynak.exists():
        return f"ana küp yok: {kaynak.name}"
    A = ana_plan(rs, a0, end)
    yer = {f: {x: j for j, x in enumerate(A[f])} for f in fields}
    yok = [(f, *x[1:3]) for f in fields for x in pl[f] if x not in yer[f]]
    if len(yok) > 2 or any(f in arsiv.ACCUM for f, *_ in yok):
        return f"ana küpte olmayan {len(yok)} satır var"
    for f in arsiv.HAFTALIK:
        k = "t850" if f == "tmin" else f
        if _haftalar(P, U, pl, wk, k) != _gunler(A[k], wk):
            return f"haftalık {k} başka anlardan"
    with np.load(kaynak) as z:
        if any([arsiv._saat(x[0]) for x in A[f]] != z[f + "_t"].tolist() or [x[3] for x in A[f]] != z[f + "_d"].tolist() or not np.isfinite(z[f]).all() for f in fields):
            return "ana küp eksik ya da planı başka"
        uye, n = UYE, z["t850"].shape[0]
        ek = _indir(yok, pts) if yok else {}
        if n != len(uye) or any((f, m, r, s) not in ek or not np.isfinite(ek[f, m, r, s]).all() for f, r, s in yok for m in uye):
            return f"üye ya da ek satır eksik ({n} üye)"
        O = {"parca": np.array([[arsiv._saat(r), arsiv._saat(lo), arsiv._saat(hi)] for r, _, lo, hi in P]), "uc": np.array([[arsiv._saat(r), arsiv._saat(lo), arsiv._saat(hi), hep] for r, (lo, hi, hep) in U.items()]).reshape(-1, 4), "uye": np.array(uye)}
        for f in fields:
            x = z[f]
            O[f] = np.stack([x[:, yer[f][q]] if q in yer[f] else np.stack([ek[f, m, q[1], q[2]] for m in uye]) for q in pl[f]], 1)
            O |= {f + "_t": np.array([arsiv._saat(q[0]) for q in pl[f]]), f + "_d": np.array([q[3] for q in pl[f]]), f + "_r": np.array([arsiv._saat(q[1]) for q in pl[f]])}
        O |= {k: z[k] for k in z.files if k.startswith("h_")}
    net.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    y = hedef.with_name(f"yarim_{os.getpid()}_{hedef.name}")
    np.savez(y, **O)
    os.replace(y, hedef)
    os.utime(hedef, (t := kaynak.stat().st_mtime, t))                      # verinin indiği an ana küpünkidir
    return "ana küpten"
