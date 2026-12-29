"""7G alan kaydı: seçilen sabahın kesim anına kadar yayımlanmış GEFS, ECMWF IFS ve ECMWF AIFS üyelerinden `havadrm.analysis.alan7g` kaydı.

  python -m araclar.alan7g_kayit KLASÖR GÜN [GÜN ...]        # GÜN: 2026-11-26 (kesim 05.41 UTC) ya da 2026-12-27T12:40

Elle çalışır; hiçbir görev çağırmaz. 7F'nin indirdiği alanlar (`.cache/7f`) yeniden istenmez, yalnız rüzgârlar ve AIFS iner; inen her koşu `.cache/7g/canli` altında durur.
GEM üyelerinin üst seviye alanları açık arşivde ham olarak yoktur; GEM bu kayda girmez."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from araclar import alan7f_kayit as eski
from havadrm import net
from havadrm.analysis import alan7g
from havadrm.sources import arsiv, ek7g

SAKLA = Path(__file__).resolve().parents[1] / ".cache" / "7g" / "canli"


def kosu(ad: str, kesim: datetime) -> tuple[datetime, str]:
    ara, uye, gun = ek7g.KOSU[ad]
    t = kesim.replace(hour=kesim.hour - kesim.hour % ara, minute=0, second=0, microsecond=0)
    for _ in range(8):
        R = [arsiv._get(u + (".idx" if ad == "gefs" else ".index"), head=True) for m in ((0, 15, 30) if ad == "gefs" else (0,)) for u in ek7g.adres(ad, t, 24 * gun, m)]
        Y = [net._zaman(r) for r in R if r is not None]
        if len(Y) == len(R) and all(Y) and max(map(datetime.fromisoformat, Y)) <= kesim:
            return t, max(Y)
        t -= timedelta(hours=ara)
    raise SystemExit(f"{ad}: kesimden önce tamamlanmış koşu yok")


def alanlar(ad: str, run: datetime, ex) -> tuple[dict, dict]:
    p = SAKLA / f"{ad}_{run:%Y%m%d%H}.npz"
    if p.exists():
        with np.load(p) as z:
            return {a: z[a] for a in z.files}, {"istek": 0}
    X = {}
    q = eski.HAM / f"{ad}_{run:%Y%m%d%H}.npz"
    if q.exists():
        with np.load(q) as z:
            X = {a: alan7g.sektor(z[a]).astype("float32") for a in ("z500", "t850")}
    al = [a for a in ek7g.ALAN if a not in X]
    D, o = ek7g.indir(ad, run, {s: dict.fromkeys(al, "sektor") for s in ek7g.adimlar(ad, run)[0]}, ex)
    X |= ek7g.dizi(ad, run, D, al)
    SAKLA.mkdir(parents=True, exist_ok=True)
    np.savez(p.with_suffix(".yarim.npz"), **X)
    p.with_suffix(".yarim.npz").rename(p)
    return X, o


def main() -> None:
    k, gunler = Path(sys.argv[1]), sys.argv[2:]
    k.mkdir(parents=True, exist_ok=True)
    eski._basla()
    with ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn"), initializer=eski._basla) as ex:
        for g in gunler:
            kesim = datetime.fromisoformat(g if "T" in g else f"{g}T{eski.SAAT}").replace(tzinfo=timezone.utc)
            U, O = {}, {}
            for ad in ek7g.KOSU:
                run, yayin = kosu(ad, kesim)
                X, O[ad] = alanlar(ad, run, ex)
                U[ad] = {"kosu": run.isoformat(timespec="minutes"), "yayin": yayin, "uye": list(ek7g.KOSU[ad][1]), "gun": ek7g.adimlar(ad, run)[1], "jet_hpa": 250, "alan": ek7g.birim(X)}
                print(g, ad, run, "yayın", yayin, O[ad], "eksik", {a: int(np.isnan(x).any((2, 3)).sum()) for a, x in X.items() if np.isnan(x).any()}, flush=True)
            K = alan7g.kayit(U, g[:10], kesim.isoformat(timespec="minutes"))
            K["bilgi"]["indirme"] = O
            alan7g.kaydet(k / f"{g[:10]}.alan7g.npz", K)
            print(json.dumps(K["bilgi"], ensure_ascii=False)[:300])


if __name__ == "__main__":
    main()
