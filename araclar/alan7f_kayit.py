"""7F'nin gerçek alan kaydı: seçilen sabahın kesim anına kadar yayımlanmış GEFS ve ECMWF IFS üyelerini 2,5° ızgarada okur, `havadrm.analysis.alan7f` ile küçük kayda indirir.

  python -m araclar.alan7f_kayit KLASÖR GÜN [GÜN ...]        # GÜN: 2026-11-26 (kesim 05.41 UTC, sabah raporunun saati) ya da 2026-12-27T12:40

Elle çalışır; hiçbir görev çağırmaz. İstekler yalnız iki açık ham model arşivine gider ve dizinden seçilen alanların bayt aralıklarıdır: 500 hPa yüksekliği, deniz seviyesi
basıncı, 850 hPa sıcaklığı ve stratosfer yüksekliği (GEFS 50 hPa, IFS 10 hPa), günde bir an (00 UTC). Sabah çalışması bu alanları zaten indiriyor ama günlük dünya
ızgarasını saklamıyor; canlıya bağlanırken ikinci indirme yerine oradan alınması gerekir. Ham alan `.cache/7f` altında durur, depoya yalnız küçük kayıt girer.
Kesimden sonra yayımlanmış dosya o sabah yoktu ve kullanılmaz. İstekte proje adı ve kişisel bilgi yoktur.
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from havadrm import net
from havadrm.analysis import alan7f, anomali
from havadrm.sources import arsiv

SAAT = "05:41"
HAM = Path(__file__).resolve().parents[1] / ".cache" / "7f"
AJAN = "python-httpx"
URUN = {"gefs": ("gfs05", 24, range(31), 35, "z50"), "ifs": ("ecmwf_ifs025", 12, range(1, 51), 15, "z10")}      # ürün → (arşiv adı, koşu aralığı, üyeler, gün, stratosfer alanı)


def _basla() -> None:
    net._UA = AJAN
    arsiv._client = None


def _url(ad: str, run: datetime, step: int, m: int = 0) -> str:
    return arsiv._ge_url(run, step, m) if ad == "gefs" else arsiv._ec_url(run, step)


def kosu(ad: str, kesim: datetime) -> tuple[datetime, str]:
    """Kesimden önce son adımı da yayımlanmış en yeni koşu ve yayın anı."""
    _, ara, uye, gun, _ = URUN[ad]
    t = kesim.replace(hour=kesim.hour - kesim.hour % ara, minute=0, second=0, microsecond=0)
    for _ in range(6):
        R = [arsiv._get(_url(ad, t, 24 * gun, m) + (".idx" if ad == "gefs" else ".index"), head=True) for m in ((0, 15, 30) if ad == "gefs" else (0,))]
        Y = [net._zaman(r) for r in R if r is not None]
        if len(Y) == len(R) and all(Y) and max(map(datetime.fromisoformat, Y)) <= kesim:
            return t, max(Y)
        t -= timedelta(hours=ara)
    raise SystemExit(f"{ad}: kesimden önce tamamlanmış koşu yok")


def ham(ad: str, run: datetime, ex) -> tuple[list[int], list[str], dict[str, np.ndarray]]:
    """(üyeler, günler, {alan: [üye, gün, enlem, boylam]}); günler koşunun 00 UTC anları. Eksik alan NaN."""
    p = HAM / f"{ad}_{run:%Y%m%d%H}.npz"
    _, _, uye, son, st = URUN[ad]
    F, uye = ("z500", "msl", "t850", st), list(uye)
    ilk = (24 - run.hour) % 24
    adim = list(range(ilk, 24 * son + 1, 24))
    gun = [str((run + timedelta(hours=s)).date()) for s in adim]
    if p.exists():
        with np.load(p) as z:
            return uye, gun, {f: z[f].astype("float32") for f in F}
    idx = [("ge", _url(ad, run, s, m), set(F), (m, s)) for s in adim for m in uye] if ad == "gefs" else [("ec", _url(ad, run, s), set(F), (s,)) for s in adim]
    if ad == "gefs":
        idx = [(k, u, w, (m, run, s)) for k, u, w, (m, s) in idx]
    T = arsiv._parallel(ex, arsiv._index_one, idx)
    P = anomali.points()
    A = {f: np.full((len(uye), len(adim), *anomali.SHAPE), np.nan, "float32") for f in F}
    for key, v in arsiv._parallel(ex, arsiv._fetch_one, sorted(T, key=lambda t: (t[0], t[1])), P):
        f, m, s = key[0], key[1], key[-1]
        if m in uye and s in adim:
            A[f][uye.index(m), adim.index(s)] = v.reshape(anomali.SHAPE)
    HAM.mkdir(parents=True, exist_ok=True)
    np.savez(p, **{f: a.astype("float32") for f, a in A.items()})
    return uye, gun, A


def main() -> None:
    k, gunler = Path(sys.argv[1]), sys.argv[2:]
    k.mkdir(parents=True, exist_ok=True)
    _basla()
    with ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn"), initializer=_basla) as ex:
        for g in gunler:
            kesim = datetime.fromisoformat(g if "T" in g else f"{g}T{SAAT}").replace(tzinfo=timezone.utc)
            g = g[:10]
            U = {}
            for ad in URUN:
                run, yayin = kosu(ad, kesim)
                uye, gun, A = ham(ad, run, ex)
                print(g, ad, run, "yayın", yayin, "eksik alan", {f: int(np.isnan(a).any((2, 3)).sum()) for f, a in A.items()}, flush=True)
                U[ad] = {"kosu": run.isoformat(timespec="minutes"), "yayin": yayin, "uye": uye, "gun": gun, "alan": A}
            alan7f.kaydet(k / f"{g}.alan.npz", alan7f.kayit(U, g, kesim.isoformat(timespec="minutes"), lambda f, L: ex.map(f, L, chunksize=2)))


if __name__ == "__main__":
    main()
