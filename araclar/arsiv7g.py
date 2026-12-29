"""7G sınama arşivi: geçmiş tahminler ve yeniden analiz, 2,5° sektöre (`fizik7g.LA/LO`) indirilip int16 saklanır. Elle çalışır, kaldığı yerden sürer.

  python -m araclar.arsiv7g ec [hepsi]      ECMWF'in 2016–2022'de yayımladığı uzatılmış tahminler: 50 üye, 0–35. gün, 00 UTC (perşembeler; "hepsi": pazartesiler de)
  python -m araclar.arsiv7g ecr [hepsi]     2019/20 kışının koşu günleri × önceki 20 yıl × 10 üye, yeniden tahmin
  python -m araclar.arsiv7g era             ERA5: ekim–mayıs 1999–2023-01 her gün, 1979–1999 dört günde iki gün (yalnız normal için)
  python -m araclar.arsiv7g gefs            NOAA GEFS işletme koşuları: 31 üye, 35 gün, perşembe 00 UTC, 2020/21–2022/23 kışları

İlk üçü WeatherBench 2 (Google Cloud, anonim, zarr) deposundandır ve `numcodecs` ister; proje bağımlılığı değildir. GEFS `ek7g` ile iner. Hedef: `.cache/7g/{ec,ecr,era,ge}`.
Bellek: WB2 parçaları büyüktür; `MALLOC_ARENA_MAX=2` ile çalıştırın.
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np

from araclar.sinama7g import CARPAN, KOK
from havadrm.analysis import fizik7g as f

WB = "https://storage.googleapis.com/weatherbench2/datasets/"
EC, ECR = (f"{WB}ifs_extended_range/raw/ifs-ext-{x}pressure-levels-inst-24h.zarr/" for x in ("", "reforecast-"))
ERA = WB + "era5/1959-2023_01_10-6h-240x121_equiangular_with_poles_conservative.zarr/"
DUZEY = {EC: (10, 50, 100, 200, 300, 500, 700, 850, 925, 1000), ERA: (50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 850, 925, 1000)}
DUZEY[ECR] = DUZEY[EC]
_AD = {"z": ("geopotential", 1 / 9.80665, 0), "t": ("temperature", 1, -273.15), "u": ("u_component_of_wind", 1, 0), "v": ("v_component_of_wind", 1, 0)}
ALAN = ("z500", "t850", "u850", "v850", "u300", "v300")
_kilit = threading.Semaphore(3)                                           # aynı anda açılan parça: bellek sınırı


@lru_cache(1)
def _istemci():
    import httpx
    return httpx.Client(timeout=120, headers={"User-Agent": "python-httpx"}, limits=httpx.Limits(max_connections=24))


def al(url: str) -> bytes | None:
    import httpx
    for i in range(6):
        try:
            r = _istemci().get(url)
            if r.status_code in (200, 404):
                return r.content if r.status_code == 200 else None
        except httpx.HTTPError:
            pass
        time.sleep(.5 * 2 ** i)
    raise RuntimeError(url)


def ac(b: bytes, tur: str = "<f4") -> np.ndarray:
    from numcodecs import Blosc
    return np.frombuffer(Blosc().decode(b), tur)


def ara(a: np.ndarray) -> np.ndarray:
    """1,5° küresel ızgara (enlem −90→90) → sektör, iki doğrusal."""
    j, i = (f.LA + 90) / 1.5, (f.LO % 360) / 1.5
    j0, i0 = np.minimum(np.floor(j + 1e-9).astype(int), 119), np.floor(i + 1e-9).astype(int)
    wj, wi = (j - j0).astype("f4")[:, None], (i - i0).astype("f4")
    r = a[..., j0, :] * (1 - wj) + a[..., j0 + 1, :] * wj
    return r[..., i0 % 240] * (1 - wi) + r[..., (i0 + 1) % 240] * wi


def sikistir(x: np.ndarray, ad: str) -> np.ndarray:
    y = np.rint((x - 1000 if ad == "msl" else x) * CARPAN[ad])
    return np.where(np.isfinite(y), np.clip(y, -32767, 32767), -32768).astype("i2")


def _parca(kok: str, anahtar: str, ad: str, sekil: tuple) -> np.ndarray | None:
    v, c, o = _AD[ad[0]]
    b = al(f"{kok}{v}/{anahtar}.{DUZEY[kok].index(int(ad[1:]))}.0.0")
    if b is None:
        return None
    with _kilit:
        return sikistir(ara(ac(b).reshape(*sekil, 121, 240)) * c + o, ad)


def _yaz(p: Path, **X) -> None:
    g = p.with_suffix(".yarim")
    with open(g, "wb") as h:
        np.savez_compressed(h, **X)
    g.rename(p)


def ec(hepsi: bool, yeniden: bool = False) -> None:
    b0 = np.datetime64("2016-01-04")
    T = b0 + ac(al(EC + "time/0"), "<i8")
    kis = lambda t: str(t)[5:7] in ("11", "12", "01", "02", "03") or str(t)[5:] >= "10-20" and str(t)[5:7] == "10"
    R = [r for r, t in enumerate(T) if (np.datetime64("2019-10-30") <= t <= np.datetime64("2020-03-31") if yeniden else kis(t))]
    p = [r for r in R if (T[r] - b0).astype(int) % 7 == 3]
    kok, yil, uye = (ECR, range(20), 10) if yeniden else (EC, (None,), 50)
    G = np.datetime64("1996-01-04") + ac(al(ECR + "time/0.0"), "<i8").reshape(730, 20) if yeniden else None
    with cf.ThreadPoolExecutor(8) as ex:
        for r in p + [r for r in R if r not in p] * hepsi:
            h = KOK / ("ecr" if yeniden else "ec") / f"{str(T[r]).replace('-', '')}.npz"
            if h.exists():
                continue
            t0, X = time.time(), {a: np.full((len(yil), uye, 36, len(f.LA), len(f.LO)), -32768, "i2") for a in ALAN}
            J = {ex.submit(_parca, kok, f"{r}.0.{k}" if y is None else f"{r}.0.{y}.{k}", a, (uye, 23)): (a, i, k) for a in ALAN for i, y in enumerate(yil) for k in (0, 1)}
            for q in cf.as_completed(J):
                a, i, k = J[q]
                if (x := q.result()) is not None:
                    X[a][i, :, k * 23:(k + 1) * 23] = x[:, :36 - 23 * k]
            _yaz(h, **(X | {"kosu": G[r].astype(str)} if yeniden else {a: x[0] for a, x in X.items()}))
            print(h.name, round(time.time() - t0), "sn", flush=True)


def _era_gun(k: int) -> dict | None:
    out = {}
    for v, L in (("geopotential", ("z500", "z50")), ("temperature", ("t850",)), ("u_component_of_wind", ("u850", "u300")), ("v_component_of_wind", ("v850", "v300")), ("mean_sea_level_pressure", ("msl",))):
        b = al(f"{ERA}{v}/{k}.0.0" + ("" if L == ("msl",) else ".0"))
        if b is None:
            return None
        a = ac(b).reshape((8, 240, 121) if L == ("msl",) else (8, 13, 240, 121))[[0, 4]]                      # 6 saatlik parçanın iki 00 UTC anı
        for ad in L:
            if ad == "msl":
                out[ad] = sikistir(ara(a.swapaxes(-1, -2)) / 100, ad)
            elif ad != "z50":
                _, c, o = _AD[ad[0]]
                out[ad] = sikistir(ara(a[:, DUZEY[ERA].index(int(ad[1:]))].swapaxes(-1, -2)) * c + o, ad)
    return out


def era() -> None:
    gun = lambda k: np.datetime64("1959-01-01") + 2 * k
    G: dict[str, list[int]] = {}
    for k in range(93544 // 8):
        g = str(gun(k))
        if not "1979" <= g <= "2023-01-10" or 5 < int(g[5:7]) < 10:
            continue
        if g < "1999-10":
            if (k + int(g[:4])) % 4 == 0:
                G.setdefault(f"normal_{g[:4]}", []).append(k)
        else:
            w = str(gun(k) + np.timedelta64(92, "D"))[:4]
            G.setdefault(f"{'egitim' if w < '2016' else 'sinama'}_{w}", []).append(k)
    with cf.ThreadPoolExecutor(8) as ex:
        for ad, L in G.items():
            h = KOK / "era" / f"{ad}.npz"
            if not h.exists():
                R = [(k, r) for k, r in zip(L, ex.map(_era_gun, L)) if r]
                _yaz(h, gun=np.array([str(gun(k) + i) for k, _ in R for i in (0, 1)]), **{a: np.concatenate([r[a] for _, r in R]) for a in R[0][1]})
                print(h.name, flush=True)


def gefs(ilk: str = "2020-10-22", son: str = "2022-12-01", ara_gun: str = "7") -> None:
    """Son koşu, 35 günü ERA5'in bittiği 2023-01-10'dan önce tamamlanandır. Jet 250 hPa (öbür arşivler 300 hPa); `u300` adıyla saklanır."""
    from multiprocessing import get_context
    from havadrm.sources import arsiv, ek7g
    t = datetime.fromisoformat(ilk).replace(tzinfo=timezone.utc)
    with cf.ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn")) as ex:
        while str(t.date()) <= son:
            h = KOK / "ge" / f"{t:%Y%m%d}.npz"
            if (t.month >= 11 or t.month <= 3 or (t.month, t.day) >= (10, 20)) and not h.exists():
                D, o = ek7g.indir("gefs", t, {s: dict.fromkeys(ek7g.ALAN, "sektor") for s in ek7g.adimlar("gefs", t)[0]}, ex, sakla=False)
                X = ek7g.dizi("gefs", t, D, ek7g.ALAN)
                U = ek7g.birim(X)
                _yaz(h, **{{"uj": "u300", "vj": "v300"}.get(a, a): sikistir(x, {"uj": "u300", "vj": "v300"}.get(a, a)) for a, x in U.items()})
                print(h.name, o, flush=True)
            t += timedelta(days=int(ara_gun))


if __name__ == "__main__":
    for k in ("ec", "ecr", "era", "ge"):
        (KOK / k).mkdir(parents=True, exist_ok=True)
    is_, ek = sys.argv[1], sys.argv[2:]
    if is_ in ("ec", "ecr"):
        ec("hepsi" in ek, is_ == "ecr")
    else:
        {"era": era, "gefs": gefs}[is_](*ek)
