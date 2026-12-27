"""Open-Meteo'nun açık arşivi (AWS, istek sınırı yok): nokta serileri ve 46 günlük tahminin haftalık sapmaları.

Topluluk üyeleri burada yoktur (onlar için `arsiv.py`). Dosyalardan yalnız gereken noktalar okunur.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

import numpy as np

from ..config import Point
from ..net import FetchError, fetch_json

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
# dosyadaki (enlem, boylam) hücre sayısı: ızgara değişirse sıra numarası başka yeri gösterir
SEKIL = {"ecmwf_ifs025": (721, 1440), "ncep_gfs025": (721, 1440), "ncep_gfs013": (1536, 3072), "meteofrance_arpege_europe": (521, 741),
         "dwd_icon_eu": (657, 1097), "copernicus_era5": (721, 1440)}
# değişken → beklenen birimde olabilecek değerler. Dosyada birim yazmaz; K, °F ya da Pa gelirse bu aralığın dışına düşer.
ARALIK = {"temperature": (-100, 60), "relative_humidity": (0, 110), "wind_u": (-150, 150), "wind_v": (-150, 150), "precipitation": (0, 500),
          "snowfall_water_equivalent": (0, 500), "pressure_msl": (850, 1100), "cloud_cover": (0, 101),
          "geopotential_height_10hPa": (26000, 34000), "geopotential_height_150hPa": (11500, 15500),
          "pressure_msl_anomaly": (-60, 60), "temperature_2m_anomaly": (-40, 40), "precipitation_anomaly": (-500, 500), "snowfall_water_equivalent_anomaly": (-500, 500)}
META = "https://openmeteo.s3.amazonaws.com/data/{}/static/meta.json"


def _birim(v: str, a: np.ndarray) -> np.ndarray:
    """Birim denetimi: değerlerin %1'inden çoğu olabilecek aralığın dışındaysa alan başka birimdedir; tek tük bozuk değer eksik sayılır."""
    k = max((k for k in ARALIK if v.startswith(k)), key=len, default=None)
    if k is None:
        return a
    lo, hi = ARALIK[k]
    kotu = np.isfinite(a) & ((a < lo) | (a > hi))
    if kotu.sum() > .01 * max(np.isfinite(a).sum(), 1):
        raise FetchError(f"Open-Meteo arşivi: {v} beklenen birimde değil")
    return np.where(kotu, np.nan, a)


def kosu(model: str) -> dict:
    """Modelin arşivdeki son koşusu: {baslangic, yayin} (UTC an). Okunamazsa ikisi de None; tahmin edilmez."""
    try:
        m = fetch_json(META.format(model), ttl=900, timeout=20, max_stale=0)
        an = lambda k: datetime.fromtimestamp(m[k], timezone.utc) if m.get(k) else None
        return {"baslangic": an("last_run_initialisation_time"), "yayin": an("last_run_availability_time")}
    except (FetchError, KeyError, TypeError, ValueError, AttributeError, OSError):
        return {"baslangic": None, "yayin": None}


API_KOSU = {"ecmwf_aifs025_ensemble": "ecmwf_aifs025_ensemble", "gem_global": "cmc_gem_geps", "ecmwf_ifs025": "ecmwf_ifs025_ensemble", "gfs05": "ncep_gefs05"}      # API'deki ad → arşivdeki ad


def api_kosu(model: str, indirme) -> dict:
    """API yanıtının koşusu. Yanıt başlangıcı söylemez; arşivin son koşusu yanıt indirilmeden önce yayımlandıysa yanıt odur, değilse bilinmez."""
    ind = datetime.fromisoformat(indirme) if isinstance(indirme, str) else indirme
    m = kosu(API_KOSU[model]) if model in API_KOSU and ind else {"baslangic": None, "yayin": None}
    return m if m["baslangic"] and m["yayin"] and m["yayin"] <= ind else {"baslangic": None, "yayin": None}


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
            if tuple(r.shape[:2]) != SEKIL[m]:
                raise FileNotFoundError(f"{m} ızgarası değişmiş: {tuple(r.shape[:2])}")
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
        a = _birim(v, np.concatenate([got[(m, v, c)] for c in cs], axis=1))
        ok = (t >= lo - dt) & (t <= hi + dt)
        out[(m, v)] = (t[ok], a[:, ok])
    if not any(np.isfinite(a).any() for _, a in out.values()):
        raise FetchError("Open-Meteo arşivi: veri yok")
    return out


def yuzey(model: str, points: list[Point]) -> list[float | None]:
    """Modelin o noktalardaki zemin yüksekliği (m); deniz hücresi 0, dosya okunamazsa None (0 m sayılmaz)."""
    la0, lo0, da, do, *_ = GRID[model]

    def go():
        r = _open(f"data/{model}/static/HSURF.om")
        return [float(np.array(r[round((q.lat - la0) / da), round((q.lon - lo0) / do)]).ravel()[0]) for q in points]
    try:
        return [h if np.isfinite(h) and h > 0 else 0.0 for h in _guard(go)]
    except FetchError:
        return [None] * len(points)


# --- 46 günlük tahmin (ECMWF EC46), haftalık; O320 indirgenmiş Gauss ızgarası -----------------

@lru_cache
def _o320() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    lat = -np.degrees(np.arcsin(np.polynomial.legendre.leggauss(640)[0]))      # kuzeyden güneye
    north = 20 + 4 * np.arange(320)
    nlon = np.concatenate([north, north[::-1]])
    return lat, nlon, np.concatenate([[0], np.cumsum(nlon)[:-1]])


def _o320_mi(r, hafta: int) -> None:
    if r.shape[1] != int(_o320()[1].sum()) or r.shape[2] != hafta:
        raise FileNotFoundError(f"EC46 ızgarası ya da hafta sayısı değişmiş: {tuple(r.shape)}")


def o320_index(lat: float, lon: float) -> int:
    la, n, first = _o320()
    j = int(np.argmin(np.abs(la - lat)))
    return int(first[j] + round((lon % 360) / 360 * n[j]) % n[j])


EC46: dict = {}                # son okunan koşunun anları: {baslangic, yayin}
_ec46: dict[date, tuple] = {}


def _ec46_run(today: date) -> tuple[str, list[date]]:
    """En yeni EC46 klasörü ve haftalarının ilk günleri (Pazartesi). Bir saat içinde yeniden sorulmaz."""
    at, x = _ec46.get(today, (0.0, None))
    if x is None or time.time() - at > 3600:
        x = _ec46_oku(today)
        _ec46.clear()
        _ec46[today] = time.time(), x
    return x


def _ec46_oku(today: date) -> tuple[str, list[date]]:
    def run():
        for k in range(4):
            p = f"data_run/ecmwf_ec46_weekly/{today - timedelta(days=k):%Y/%m/%d}/0000Z"
            if _fs().exists(f"{BUCKET}/{p}/meta.json"):
                return p
        raise FileNotFoundError("son 4 günde EC46 yok")
    p = _guard(run)
    meta = _guard(lambda: json.loads(_fs().cat_file(f"{BUCKET}/{p}/meta.json")))
    weeks = [date.fromisoformat(x[:10]) for x in meta["valid_times"]]
    haftalar(weeks, today)
    an = lambda k: datetime.fromisoformat(meta[k].replace("Z", "+00:00")) if meta.get(k) else None
    EC46.update(baslangic=an("reference_time"), yayin=an("created_at"))
    return p, weeks


def haftalar(w: list[date], today: date) -> None:
    """EC46 haftaları Pazartesi başlar, art arda gelir ve bugünün haftasından ya da sonrakinden başlar; kaymış tarih kabul edilmez."""
    bu = today - timedelta(days=today.weekday())
    if not w or any(d.weekday() for d in w) or any((b - a).days != 7 for a, b in zip(w, w[1:])) or not -7 <= (w[0] - bu).days <= 7:
        raise FetchError(f"EC46: hafta tarihleri beklenenden farklı ({w[0] if w else 'boş'})")


def weekly_field(name: str, pts, today: date) -> tuple[list[date], np.ndarray]:
    """(haftalar, dizi[nokta, hafta]): bütün dünya için bir EC46 sapma alanı."""
    p, weeks = _ec46_run(today)

    def go():
        r = _open(f"{p}/{name}.om")
        _o320_mi(r, len(weeks))
        return np.array(r[0:1, 0:r.shape[1], 0:r.shape[2]]).reshape(r.shape[1], r.shape[2])
    a = _birim(name, _guard(go))
    return weeks, a[[o320_index(la, lo) for la, lo in pts]]


def weekly(names: dict[str, tuple[str, float]], points: list[Point], today: date) -> dict:
    """names: {çıktı adı: (dosya adı, çarpan)} → {"weeks": [...], "data": {nokta: {ad: [hafta]}}}"""
    p, weeks = _ec46_run(today)

    def read(item):
        name, (f, mul) = item

        def go():
            r = _open(f"{p}/{f}.om")                 # boyutlar: [1, ızgara noktası, hafta]
            _o320_mi(r, len(weeks))
            return name, np.stack([np.array(r[0, o320_index(q.lat, q.lon), 0:r.shape[2]]).ravel() for q in points]) * mul
        return _guard(go)
    with ThreadPoolExecutor(6) as ex:
        res = [(n, _birim(names[n][0], a)) for n, a in ex.map(read, names.items())]
    val = lambda x: None if not np.isfinite(x) else float(x)
    return {"weeks": weeks, "data": {q.key: {n: [val(x) for x in a[i]] for n, a in res} for i, q in enumerate(points)}}

