"""Open-Meteo'nun açık arşivi (AWS, istek sınırı yok): nokta serileri ve 46 günlük tahminin haftalık sapmaları.

Topluluk üyeleri burada yoktur (onlar için `arsiv.py`). Dosyalardan yalnız gereken noktalar okunur.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from functools import lru_cache

import numpy as np

from ..config import Point
from ..net import FetchError

BUCKET = "openmeteo"
# ızgara: (ilk enlem, ilk boylam, enlem aralığı, boylam aralığı, saat aralığı, dosyadaki an sayısı)
GRID = {
    "ecmwf_ifs025": (-90.0, -180.0, 0.25, 0.25, 3, 104),
    "ncep_gfs025": (-90.0, -180.0, 0.25, 0.25, 1, 481),
    "ncep_gfs013": (-89.912125, -180.0, 179.82425 / 1535, 0.1171875, 1, 481),
    "meteofrance_arpege_europe": (20.0, -32.0, 0.1, 0.1, 1, 186),
    "dwd_icon_eu": (29.5, -23.5, 0.0625, 0.0625, 1, 193),
    "copernicus_era5": (-90.0, -180.0, 0.25, 0.25, 1, 504),
}


@lru_cache
def _fs():
    import s3fs
    return s3fs.S3FileSystem(anon=True, config_kwargs={"retries": {"max_attempts": 5}, "read_timeout": 40, "connect_timeout": 15})


def _open(path: str):
    import omfiles
    return omfiles.OmFileReader.from_fsspec(_fs(), f"{BUCKET}/{path}")


def _guard(fn, *a):
    """Arşivle ilgili her hata, çağıranların beklediği FetchError olur."""
    for k in range(3):
        try:
            return fn(*a)
        except FileNotFoundError as e:
            raise FetchError(f"Open-Meteo arşivi: dosya yok ({e})") from e
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(k + 0.5)
    raise FetchError(f"Open-Meteo arşivi: {type(err).__name__}: {err}")


def series(jobs: list[tuple[str, str]], points: list[Point], start: datetime, end: datetime) -> dict:
    """{(model, değişken): (UTC epoch saatleri, dizi[nokta, an])}"""
    parts = []
    for m, v in jobs:
        *_, dt, n = GRID[m]
        a, b = (int(x.timestamp() // 3600) // dt for x in (start, end))
        parts += [(m, v, c) for c in range(a // n, b // n + 1)]

    def read(p):
        m, v, c = p
        la0, lo0, da, do, dt, n = GRID[m]

        def go():
            r = _open(f"data/{m}/{v}/chunk_{c}.om")
            return np.stack([np.array(r[round((q.lat - la0) / da), round((q.lon - lo0) / do), 0:n]).ravel() for q in points])
        try:
            return p, _guard(go)
        except FetchError:
            return p, np.full((len(points), n), np.nan)
    with ThreadPoolExecutor(16) as ex:
        got = dict(ex.map(read, parts))
    out = {}
    lo, hi = start.timestamp() / 3600, end.timestamp() / 3600
    for m, v in jobs:
        *_, dt, n = GRID[m]
        cs = [c for mm, vv, c in parts if (mm, vv) == (m, v)]
        t = np.concatenate([(np.arange(n) + c * n) * dt for c in cs])
        a = np.concatenate([got[(m, v, c)] for c in cs], axis=1)
        ok = (t >= lo - dt) & (t <= hi + dt)
        out[(m, v)] = (t[ok], a[:, ok])
    if not any(np.isfinite(a).any() for _, a in out.values()):
        raise FetchError("Open-Meteo arşivi: veri yok")
    return out


def yuzey(model: str, points: list[Point]) -> list[float]:
    """Modelin o noktalardaki zemin yüksekliği (m); deniz ya da okunamayan hücre 0."""
    la0, lo0, da, do, *_ = GRID[model]

    def go():
        r = _open(f"data/{model}/static/HSURF.om")
        return [float(np.array(r[round((q.lat - la0) / da), round((q.lon - lo0) / do)]).ravel()[0]) for q in points]
    try:
        return [h if np.isfinite(h) and h > 0 else 0.0 for h in _guard(go)]
    except FetchError:
        return [0.0] * len(points)


# --- 46 günlük tahmin (ECMWF EC46), haftalık; O320 indirgenmiş Gauss ızgarası -----------------

@lru_cache
def _o320() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    lat = -np.degrees(np.arcsin(np.polynomial.legendre.leggauss(640)[0]))      # kuzeyden güneye
    north = 20 + 4 * np.arange(320)
    nlon = np.concatenate([north, north[::-1]])
    return lat, nlon, np.concatenate([[0], np.cumsum(nlon)[:-1]])


def o320_index(lat: float, lon: float) -> int:
    la, n, first = _o320()
    j = int(np.argmin(np.abs(la - lat)))
    return int(first[j] + round((lon % 360) / 360 * n[j]) % n[j])


def _ec46_run(today: date) -> tuple[str, list[date]]:
    """En yeni EC46 klasörü ve haftalarının ilk günleri (Pazartesi)."""
    def run():
        for k in range(4):
            p = f"data_run/ecmwf_ec46_weekly/{today - timedelta(days=k):%Y/%m/%d}/0000Z"
            if _fs().exists(f"{BUCKET}/{p}/meta.json"):
                return p
        raise FileNotFoundError("son 4 günde EC46 yok")
    p = _guard(run)
    meta = _guard(lambda: json.loads(_fs().cat_file(f"{BUCKET}/{p}/meta.json")))
    return p, [date.fromisoformat(x[:10]) for x in meta["valid_times"]]


def weekly_field(name: str, pts, today: date) -> tuple[list[date], np.ndarray]:
    """(haftalar, dizi[nokta, hafta]): bütün dünya için bir EC46 sapma alanı."""
    p, weeks = _ec46_run(today)

    def go():
        r = _open(f"{p}/{name}.om")
        return np.array(r[0:1, 0:r.shape[1], 0:r.shape[2]]).reshape(r.shape[1], r.shape[2])
    a = _guard(go)
    return weeks, a[[o320_index(la, lo) for la, lo in pts]]


def weekly(names: dict[str, tuple[str, float]], points: list[Point], today: date) -> dict:
    """names: {çıktı adı: (dosya adı, çarpan)} → {"weeks": [...], "data": {nokta: {ad: [hafta]}}}"""
    p, weeks = _ec46_run(today)

    def read(item):
        name, (f, mul) = item

        def go():
            r = _open(f"{p}/{f}.om")                 # boyutlar: [1, ızgara noktası, hafta]
            return name, np.stack([np.array(r[0, o320_index(q.lat, q.lon), 0:r.shape[2]]).ravel() for q in points]) * mul
        return _guard(go)
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(read, names.items()))
    val = lambda x: None if not np.isfinite(x) else float(x)
    return {"weeks": weeks, "data": {q.key: {n: [val(x) for x in a[i]] for n, a in res} for i, q in enumerate(points)}}

