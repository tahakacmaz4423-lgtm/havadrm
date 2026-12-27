"""Ham model arşivleri (istek sınırı yok): ECMWF IFS ENS ve NCEP GEFS üyeleri doğrudan GRIB dosyalarından.

Open-Meteo'nun ücretsiz API'si günlük kotalıdır ve üye sayısı kadar kota yer; tek kar raporu kotanın yarısını
bulabiliyordu. Aynı modeller ECMWF'nin (Google Cloud) ve NOAA'nın (AWS) açık arşivlerinde sınırsızdır. Dosyalar çok
büyük olduğu için dizinden (.index/.idx) yalnız gereken alanların bayt aralıkları indirilir, bütün analizlerin
noktaları tek seferde çıkarılır ve CACHE_DIR'de saklanır. Çıktı Open-Meteo ile aynı biçimdedir (`ensemble.load`).

Her geçerlilik anı için o ana uzanan en yeni koşu kullanılır; günün başı bu yüzden önceki koşudan gelebilir.
"""
from __future__ import annotations

import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from multiprocessing import get_context
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

import httpx
import numpy as np

from .. import config, kaynak, net
from ..config import Point, simdi
from ..net import FetchError

EC = "https://storage.googleapis.com/ecmwf-open-data"
GE = "https://noaa-gefs-pds.s3.amazonaws.com"
PROCS, THREADS = 4, 24
H = timedelta(hours=1)
WEEKS = "hafta"                    # küpte haftalık dünya alanlarının anahtarı
MAX_MISSING = 0.03                 # alanların bundan fazlası inmezse arşiv kullanılmaz

# alan → (ECMWF param, düzey), (GEFS ad, düzey)
EC_FIELD = {"t850": ("t", "850"), "u850": ("u", "850"), "v850": ("v", "850"), "z500": ("gh", "500"), "z10": ("gh", "10"),
            "msl": ("msl", None), "t2": ("2t", None), "td": ("2d", None), "tp": ("tp", None), "sf": ("sf", None)}
GE_FIELD = {"t850": ("TMP", "850 mb"), "u850": ("UGRD", "850 mb"), "v850": ("VGRD", "850 mb"), "z500": ("HGT", "500 mb"),
            "z50": ("HGT", "50 mb"), "msl": ("PRMSL", "mean sea level"), "t2": ("TMP", "2 m above ground"),
            "rh": ("RH", "2 m above ground"), "tp": ("APCP", "surface"), "cs": ("CSNOW", "surface")}
# alanın saat aralığı: (ilk 16 gün, sonrası). Yağış 6 saatlik birikimdir; günlük ortalaması kullanılan alanlar seyrektir.
EC_STEP = {"t850": (6, 6), "t2": (6, 6), "tp": (6, 6), "td": (12, 12), "sf": (12, 12), "u850": (12, 12), "v850": (12, 12),
           "z500": (12, 12), "msl": (12, 12), "z10": (24, 24)}
GE_STEP = {"t850": (6, 12), "t2": (6, 12), "rh": (6, 12), "tp": (6, 6), "cs": (6, 6), "u850": (12, 12), "v850": (12, 12),
           "z500": (12, 24), "msl": (12, 24), "z50": (24, 24)}
# GRIB mesajındaki birim: farklıysa alan eksik sayılır, dönüştürülmüş sanılmaz
BIRIM = {"t850": "K", "t2": "K", "td": "K", "u850": "m s**-1", "v850": "m s**-1", "z500": "gpm", "z10": "gpm", "z50": "gpm", "msl": "Pa", "rh": "%"}
BIRIM_MODEL = {"ec": {"tp": "m", "sf": "m of water equivalent"}, "ge": {"tp": "kg m**-2"}}
MODELS = {"ecmwf_ifs025": (EC_FIELD, EC_STEP, 15), "gfs05": (GE_FIELD, GE_STEP, 35)}
SNAP = {("ecmwf_ifs025", 41.17, 29.61): (41.0, 29.5)}   # Şile'nin en yakın hücresi denizdir; kara hücresi kullanılır
GLOBAL = ("z500", "msl", "t850")   # haftalık dünya haritası için bütün ızgarası da okunan alanlar
HAFTALIK = GLOBAL + ("tmin",)       # saklananlar; tmin: haftanın en soğuk gününün 850 hPa sıcaklığı
ACCUM = ("tp", "sf", "cs")          # dönem değeri: (önceki an, an] aralığına aittir


def all_points() -> list[Point]:
    from ..analysis import blocking, outbreak, polar, systems   # döngüsel içe aktarmayı önler
    seen = {}
    for p in [*config.POINTS, *blocking.GRID, *systems.grid(), *polar.GRID, *outbreak.PTS]:
        seen.setdefault((p.lat, p.lon), p)
    return list(seen.values())


# --- indirme (alt süreçlerde) ----------------------------------------------------------

_client: httpx.Client | None = None


def _get(url: str, rng: tuple[int, int] | None = None, head: bool = False) -> httpx.Response | None:
    global _client
    if _client is None:
        _client = httpx.Client(timeout=60, limits=httpx.Limits(max_connections=THREADS * 3, max_keepalive_connections=THREADS * 3),
                               headers={"User-Agent": net._UA})
    for k in range(5):
        try:
            r = _client.request("HEAD" if head else "GET", url, headers={"Range": f"bytes={rng[0]}-{rng[1] - 1}"} if rng else None)
            if r.status_code == 404 or r.status_code == 403:
                return None
            if r.status_code in (200, 206) and (rng is None or len(r.content) == rng[1] - rng[0]):
                return r
        except httpx.HTTPError:
            pass
        time.sleep(0.4 * 2 ** k)
    return None


@lru_cache(8)
def _flat(ni: int, nj: int, la0: float, lo0: float, d: float, pts: tuple) -> np.ndarray:
    la, lo = np.array(pts).T
    j = np.clip(np.rint((la0 - la) / d).astype(int), 0, nj - 1)
    i = np.rint(((lo - lo0) % 360) / d).astype(int) % ni
    return j * ni + i


def _decode(msg: bytes, pts: tuple, birim: str | None = None) -> np.ndarray:
    import eccodes as ec
    h = ec.codes_new_from_message(msg)
    try:
        g = lambda k: ec.codes_get(h, k)
        if birim and g("units") not in (birim, "unknown"):
            raise ValueError(f"birim {g('units')}, beklenen {birim}")
        ix = _flat(g("Ni"), g("Nj"), g("latitudeOfFirstGridPointInDegrees"), g("longitudeOfFirstGridPointInDegrees"),
                   g("iDirectionIncrementInDegrees"), pts)
        v = ec.codes_get_values(h)[ix].astype("float32")
        v[v == np.float32(g("missingValue"))] = np.nan
        return v
    finally:
        ec.codes_release(h)


def _fetch_one(task, pts, globe=None):
    """globe: haftalık haritası çizilen alanlarda analiz noktalarının ardına eklenen dünya ızgarası."""
    url, a, b, parts = task
    birim = BIRIM | BIRIM_MODEL["ge" if url.startswith(GE) else "ec"]
    r = _get(url, (a, b))
    if r is None:
        return []
    out = []
    for off, n, key in parts:
        try:
            out.append((key, _decode(r.content[off:off + n], pts + globe if globe and key[0] in GLOBAL else pts, birim.get(key[0]))))
        except Exception:  # noqa: BLE001  bozuk alan eksik sayılır
            continue
    return out


def _index_one(task):
    """(tür, url, {alan: [anahtar bilgisi]}) → indirme görevleri."""
    kind, url, want, meta = task
    r = _get(url + (".idx" if kind == "ge" else ".index"))
    if r is None:
        return []
    found = []
    if kind != "ge":
        inv = {v: k for k, v in EC_FIELD.items()}
        for line in r.text.splitlines():
            x = json.loads(line)
            f = inv.get((x["param"], x.get("levelist")))
            if f in want and x.get("type") in (("fc",) if kind == "ec_fc" else ("pf", "cf")) and x.get("levtype") in ("sfc", "pl"):
                found.append((x["_offset"], x["_length"], (f, int(x.get("number", 0)), *meta)))
        url += ".grib2"
    else:
        L = [x.split(":") for x in r.text.splitlines() if x]
        inv = {v: k for k, v in GE_FIELD.items()}
        for i, x in enumerate(L[:-1]):         # son alan (PRMSL) için dosya boyu gerekir
            f = inv.get((x[3], x[4]))
            if f in want:
                found.append((int(x[1]), int(L[i + 1][1]) - int(x[1]), (f, *meta)))
        f = inv.get((L[-1][3], L[-1][4]))
        if f in want:
            h = _get(url, head=True)
            if h is not None:
                found.append((int(L[-1][1]), int(h.headers["content-length"]) - int(L[-1][1]), (f, *meta)))
    found.sort()
    out = []
    for off, n, key in found:                   # bitişik alanlar tek istekte
        if out and out[-1][2] == off and off + n - out[-1][1] < 6_000_000:
            out[-1][3].append((off - out[-1][1], n, key))
            out[-1][2] = off + n
        else:
            out.append([url, off, off + n, [(0, n, key)]])
    return [tuple(x) for x in out]


def _batch(args):
    fn, items, extra = args
    with ThreadPoolExecutor(THREADS) as ex:
        return [y for part in ex.map(lambda t: fn(t, *extra), items) for y in part]


def _parallel(ex, fn, items, *extra) -> list:
    size = max(1, min(400, len(items) // PROCS + 1))
    chunks = [items[i::max(1, -(-len(items) // size))] for i in range(max(1, -(-len(items) // size)))]
    return [y for part in ex.map(_batch, [(fn, c, extra) for c in chunks]) for y in part]


# --- değişmeyen koşuların saklanması ----------------------------------------------------

def _sakli(ad: str):
    return net.CACHE_DIR / f"kosu_{ad}.npy"


def sakla(ad: str, indir) -> np.ndarray:
    """Yayımlanmış koşu değişmez: `indir()` sonucu eksiksizse diske yazılır, sonraki raporda yeniden inmez."""
    p = _sakli(ad)
    try:
        return np.load(p)
    except (OSError, ValueError, EOFError):
        a = indir()
    if np.isfinite(a).all():
        net.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        for old in net.CACHE_DIR.glob("kosu_*.npy"):
            if time.time() - old.stat().st_mtime > 20 * 86400:
                old.unlink(missing_ok=True)
        yarim = p.with_name(f"yarim_{os.getpid()}_{p.name}")
        np.save(yarim, a)
        os.replace(yarim, p)
    return a


def saklanma(ad: str) -> datetime | None:
    """Saklanan dizinin indirildiği an; diske yazılmadıysa bu çalıştırmada inmiştir."""
    try:
        return datetime.fromtimestamp(_sakli(ad).stat().st_mtime, timezone.utc)
    except OSError:
        return simdi()


# --- koşu seçimi ---------------------------------------------------------------------

def _ec_url(run: datetime, step: int) -> str:
    return f"{EC}/{run:%Y%m%d}/{run:%H}z/ifs/0p25/enfo/{run:%Y%m%d%H}0000-{step}h-enfo-ef"


def _ge_url(run: datetime, step: int, m: int) -> str:
    who = "gec00" if m == 0 else f"gep{m:02d}"
    return f"{GE}/gefs.{run:%Y%m%d}/{run:%H}/atmos/pgrb2ap5/{who}.t{run:%H}z.pgrb2a.0p50.f{step:03d}"


def runs(model: str, now: datetime, start: datetime) -> list[tuple[datetime, int]]:
    """Tam yüklenmiş koşular, yeniden eskiye: [(başlangıç, son adım)]."""
    every = 12 if model == "ecmwf_ifs025" else 6
    t = now.replace(minute=0, second=0, microsecond=0)
    t -= timedelta(hours=t.hour % every)
    cand = []
    while t > start - timedelta(hours=36):
        cand.append(t)
        t -= timedelta(hours=every)

    def ok(r: datetime) -> tuple[datetime, int]:
        if model == "ecmwf_ifs025":
            return r, 360 if _get(_ec_url(r, 360) + ".index", head=True) is not None else 0
        full = lambda s: all(_get(_ge_url(r, s, m) + ".idx", head=True) is not None for m in (30, 0, 7, 15, 22))
        return r, (840 if r.hour == 0 and full(840) else 384 if full(384) else 0)
    with ThreadPoolExecutor(8) as ex:
        return [x for x in ex.map(ok, cand) if x[1]]


def plan(model: str, rs: list[tuple[datetime, int]], start: datetime, end: datetime) -> dict[str, list]:
    """Alan başına [(geçerlilik anı, koşu, adım, dönem saati)]; zamana göre sıralı."""
    fields, step, _ = MODELS[model]
    out = {}
    for f in fields:
        rows, t = [], start - timedelta(hours=(start.hour % step[f][0]))
        if f in ACCUM:
            t += timedelta(hours=step[f][0])
        while True:
            dt = step[f][0] if t - start <= timedelta(days=16) else step[f][1]
            if (t.hour % dt):
                t += timedelta(hours=6)
                continue
            lag = timedelta(hours=dt if f in ACCUM else 0)
            run = next(((r, int((t - r) / H)) for r, mx in rs if r + lag <= t and (t - r) / H <= mx), None)
            if run:
                rows.append((t, *run, dt))
            if t >= end:
                break
            t += timedelta(hours=dt)
        out[f] = rows
    return out


# --- küp ------------------------------------------------------------------------------

def koken(model: str) -> dict | None:
    """Kurulan küpün hangi koşulardan birleştiği: {"parca": [{kosu, ilk, son}], "gun": {İstanbul günü: [koşular]}}. Yalnız okur, istek göndermez.

    Bir günün hesabına giren her değer sayılır: anlık alanlarda günün iki yanındaki anlar (ara değer onlardan), birikimlerde günle kesişen dönemler."""
    pl = _plan.get(model)
    if not pl:
        return None
    R, tz = [], ZoneInfo(config.TZ)
    ana: dict[datetime, datetime] = {t: r for t, r, *_ in pl["t850"]}
    for t in sorted(ana):
        if R and R[-1]["kosu"] == ana[t]:
            R[-1]["son"] = t
        else:
            R.append({"kosu": ana[t], "ilk": t, "son": t})
    gun = {}
    a, b = min(ana).astimezone(tz).date(), max(ana).astimezone(tz).date()
    while a <= b:
        lo = datetime.combine(a, datetime.min.time(), tz)
        hi = lo + timedelta(days=1)
        K = set()
        for f in ("t850", "t2", "td", "rh", "tp", "sf", "cs", "u850", "v850"):
            L = pl.get(f) or []
            if f in ACCUM:
                K |= {r for t, r, _, dt in L if t > lo and t - timedelta(hours=dt) < hi}
            else:
                K |= {r for i, (t, r, *_) in enumerate(L) if (i + 1 == len(L) or L[i + 1][0] > lo) and (i == 0 and t < hi or i and L[i - 1][0] < hi - H)}
        gun[a.isoformat()] = sorted(kaynak.iso(r) for r in K)
        a += timedelta(days=1)
    return {"parca": [{k: kaynak.iso(v) for k, v in p.items()} for p in R], "gun": gun}


def _window(days: int, tz: str) -> tuple[datetime, datetime]:
    a = datetime.combine(simdi().astimezone(ZoneInfo(tz)).date(), datetime.min.time(), ZoneInfo(tz))
    return a.astimezone(timezone.utc), (a + timedelta(days=days)).astimezone(timezone.utc)


_cube: dict[str, tuple] = {}
_bilgi: dict[str, dict] = {}         # model → son kurulan küpün koşusu ve anları
_plan: dict[str, dict] = {}          # model → alan başına hangi an hangi koşudan geldi
AD = {"ecmwf_ifs025": "ECMWF topluluğu (IFS ENS)", "gfs05": "GEFS topluluğu"}


def _durum(model: str, hata: Exception | None = None) -> None:
    """Küpün kaynağını kaynak listesine yazar."""
    ad, yer = AD.get(model, model), "ECMWF açık veri (Google Cloud)" if model == "ecmwf_ifs025" else "NOAA AWS arşivi"
    b = _bilgi.get(model)
    if hata or not b:
        if hata:
            kaynak.eksik(ad, yer, hata)
        return
    yas = simdi() - b["baslangic"]
    kaynak.yaz(ad, "güncel" if yas <= timedelta(hours=30) else "eski", yer=yer, **b)


def cube(model: str) -> dict:
    """{alan: (anlar[epoch saat], dönem[saat], dizi[üye, an, nokta])}, tüm analiz noktaları için."""
    if model not in MODELS:
        raise FetchError(f"arşivde yok: {model}")
    at, val = _cube.get(model, (0.0, None))
    if time.time() - at > 3 * 3600:                    # uzun süre açık kalan sunucu yeni koşuyu alsın
        try:
            val = _build(model)
        except Exception as e:  # noqa: BLE001
            val = e if isinstance(e, FetchError) else FetchError(f"{model} arşivi: {type(e).__name__}: {e}")
        _cube[model] = (time.time(), val)
    if isinstance(val, Exception):
        _durum(model, val)
        raise val
    _durum(model)
    return val

AZ_UYE = 10                      # haftalık alanda bundan az tam üye kalırsa hafta o modelden okunmaz


def ortak_uyeler(hafta: dict[str, list]) -> None:
    """Haftalık alanlarda yalnız bütün alanları tam olan üyeler kalır (yerinde): katmanlar üyeleri sırayla eşler, tek alanı eksik üye sırayı kaydırmasın."""
    for i in range(len(next(iter(hafta.values())))):
        X = {f: h[i] for f, h in hafta.items() if h[i]}
        if not X:
            continue
        tam = np.logical_and.reduce([np.isfinite(a).all(axis=1) for _, a in X.values()])
        for f, (d, a) in X.items():
            hafta[f][i] = (d, a[tam].astype("float32")) if tam.sum() >= AZ_UYE else None


def _build(model: str) -> dict:
    from ..analysis import anomali
    fields, _, days = MODELS[model]
    now = simdi()
    start, _ = _window(days, config.TZ)
    start = min(start, start.replace(hour=0))          # UTC gününü kullanan vorteks için de yeter
    _, end = _window(days, config.TZ)
    rs = runs(model, now, start)
    if not rs:
        raise FetchError(f"{model} arşivi: tamamlanmış koşu yok")
    _plan[model] = pl = plan(model, rs, start, end)
    pts = tuple(SNAP.get((model, p.lat, p.lon), (p.lat, p.lon)) for p in all_points())
    tag = f"{model}_{rs[0][0]:%Y%m%d%H}_{next((r for r, m in rs if m == 840), rs[0][0]):%Y%m%d%H}_{start:%Y%m%d}"
    globe = anomali.points()
    today = config.today_local()
    wk = anomali.weeks(today)                          # iki modelde aynı haftalar; kapsanmayan hafta None
    path = net.CACHE_DIR / f"arsiv_{tag}_{len(pts)}s.npz"
    ilk = _get(_ec_url(rs[0][0], rs[0][1]) + ".index" if model == "ecmwf_ifs025" else _ge_url(rs[0][0], rs[0][1], 0) + ".idx", head=True)
    _bilgi[model] = {"baslangic": rs[0][0], "yayin": net._zaman(ilk) if ilk is not None else None, "indirme": simdi(), "gecerli": (start, end),
                     "not_": "En yeni koşunun başlangıcı; günün geçmiş saatleri ve uzak günler önceki koşulardan gelir. Yağış 6 saatlik toplamdır, saatlere eşit bölünür."}
    if path.exists():
        _bilgi[model]["indirme"] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        try:
            with np.load(path) as z:
                out = {f: (z[f + "_t"], z[f + "_d"], z[f]) for f in fields}
                out[WEEKS] = (wk, {f: [([date.fromisoformat(x) for x in z[f"h_{f}_{i}_g"]], z[f"h_{f}_{i}"]) if f"h_{f}_{i}" in z else None
                                       for i in range(len(wk))] for f in HAFTALIK})
            return out
        except (BadZipFile, EOFError, OSError, KeyError, ValueError):      # yarım kalmış dosya: sil, yeniden indir
            path.unlink(missing_ok=True)

    # (koşu, adım) → alanlar. ECMWF birikimleri koşu başından olduğu için dönem başı da gerekir.
    need: dict[tuple[datetime, int], set] = {}
    for f, rows in pl.items():
        for _, r, s, dt in rows:
            need.setdefault((r, s), set()).add(f)
            if model == "ecmwf_ifs025" and f in ACCUM and s > dt:
                need.setdefault((r, s - dt), set()).add(f)
    if model == "ecmwf_ifs025":
        idx = [("ec", _ec_url(r, s), fs, (r, s)) for (r, s), fs in need.items()]
    else:
        idx = [("ge", _ge_url(r, s, m), fs, (m, r, s)) for (r, s), fs in need.items() for m in range(31)]
    got = {}
    with ProcessPoolExecutor(PROCS, mp_context=get_context("spawn")) as ex:
        tasks = _parallel(ex, _index_one, idx)
        tasks.sort(key=lambda t: (t[0], t[1]))
        for key, v in _parallel(ex, _fetch_one, tasks, pts, globe):
            got[key] = v
    members = sorted({k[1] for k in got})
    if len(members) < 20:
        raise FetchError(f"{model} arşivi: yalnız {len(members)} üye indi")
    out, miss, total = {}, 0, 0
    nan = np.full(len(pts), np.nan, "float32")
    for f, rows in pl.items():
        a = np.empty((len(members), len(rows), len(pts)), "float32")
        for i, m in enumerate(members):
            for j, (_, r, s, dt) in enumerate(rows):
                v = got.get((f, m, r, s), nan)
                if model == "ecmwf_ifs025" and f in ACCUM and s > dt:
                    v = np.maximum(v - got.get((f, m, r, s - dt), nan), 0)
                a[i, j] = v[:len(pts)]
                miss += v is nan or bool(np.isnan(v).all())
                total += 1
        out[f] = (np.array([t.timestamp() / 3600 for t, *_ in rows]), np.array([x[3] for x in rows]), a)
    if miss > MAX_MISSING * total:
        raise FetchError(f"{model} arşivi: alanların %{100 * miss / total:.0f}'i inmedi")
    void = np.full(len(globe), np.nan, "float32")

    def snap(f, j):
        _, r, s, _ = pl[f][j]
        return np.stack([got.get((f, m, r, s), np.concatenate([nan, void]))[len(pts):] for m in members])
    hafta = {}
    for f in HAFTALIK:
        k = "t850" if f == "tmin" else f
        rows = anomali.member_weeks(out[k][0], lambda j, k=k: snap(k, j), wk, f == "tmin")
        hafta[f] = [x or None for x in rows]
    ortak_uyeler(hafta)
    net.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for old in net.CACHE_DIR.glob(f"arsiv_{model}_*.npz"):
        old.unlink()
    yarim = path.with_name("yarim_" + path.name)               # yazarken kesilirse eksik dosya önbellek sanılmasın
    np.savez_compressed(yarim, **{f: x[2] for f, x in out.items()}, **{f + "_t": x[0] for f, x in out.items()},
                        **{f + "_d": x[1] for f, x in out.items()},
                        **{f"h_{f}_{i}": x[1] for f in HAFTALIK for i, x in enumerate(hafta[f]) if x},
                        **{f"h_{f}_{i}_g": [d.isoformat() for d in x[0]] for f in HAFTALIK for i, x in enumerate(hafta[f]) if x})
    os.replace(yarim, path)
    out[WEEKS] = (wk, hafta)
    return out


def weekly(model: str) -> tuple[list, dict]:
    """(haftalar, {alan: [(günler, dizi[üye, ızgara noktası]) ya da None]}) — `analysis/anomali.py` için."""
    return cube(model)[WEEKS]


# --- Open-Meteo biçimi ----------------------------------------------------------------

# İstanbul noktaları için model hücresi − gerçek yükseklik (m): 2 m sıcaklığı 6,5 °C/km ile gerçek yüksekliğe getirilir.
# Open-Meteo yanıtıyla (22.12.2026 00Z, üye üye) sınandı: düzeltme sonrası ortalama fark ≤ 0,05 °C.
ELEV = {"ecmwf_ifs025": {"merkez": 14, "catalca": -22, "sile": 146, "anadolu": 34},
        "gfs05": {"merkez": 20, "catalca": -62, "sile": 106, "anadolu": -65}}


def _state(c: dict, f: str, k: int, hrs: np.ndarray) -> np.ndarray:
    """[üye, saat]: anlık alanın doğrusal ara değerleri; kapsam dışı NaN."""
    t, _, a = c[f]
    a = a[:, :, k]
    j = np.clip(np.searchsorted(t, hrs, "right") - 1, 0, len(t) - 2)
    w = (hrs - t[j]) / (t[j + 1] - t[j])
    v = np.where(w == 0, a[:, j], np.where(w == 1, a[:, j + 1], a[:, j] * (1 - w) + a[:, j + 1] * w))
    return np.where((w >= 0) & (w <= 1), v, np.nan)


def _amount(c: dict, f: str, k: int, hrs: np.ndarray, width: int) -> np.ndarray:
    """[üye, saat]: önceki `width` saatin toplamı; dönem toplamı saatlere eşit dağıtılır."""
    t, d, a = c[f]
    tot = np.zeros((a.shape[0], len(hrs)))
    for b in range(width):
        h = hrs - b                                  # (h−1, h] saati
        j = np.searchsorted(t, h, "left")
        ok = j < len(t)
        jj = np.minimum(j, len(t) - 1)
        ok &= h > t[jj] - d[jj]
        tot += np.where(ok, a[:, jj, k] / d[jj], np.nan)
    return tot


def dew_point(t: np.ndarray, rh: np.ndarray) -> np.ndarray:
    g = np.log(np.clip(rh, 1, 100) / 100) + 17.625 * t / (243.04 + t)
    return 243.04 * g / (17.625 - g)


def load(model: str, points: list[Point], forecast_days: int, variables: list[str], six_hourly: bool, tz: str) -> dict:
    c = cube(model)
    where = {(p.lat, p.lon): i for i, p in enumerate(all_points())}
    if any((p.lat, p.lon) not in where for p in points):
        raise FetchError("arşiv: bilinmeyen nokta")
    a, b = _window(forecast_days, tz)
    step = 6 if six_hourly else 1
    if six_hourly:                                    # Open-Meteo gibi UTC 00/06/12/18
        a += timedelta(hours=-a.hour % 6)
    n = int((b - a) / H) // step + (int((b - a) / H) % step > 0)
    when = [a + timedelta(hours=step * i) for i in range(n)]
    hrs = np.array([t.timestamp() / 3600 for t in when])
    times = [t.astimezone(ZoneInfo(tz)).replace(tzinfo=None) for t in when]
    out = {}
    for p in points:
        k, d = where[(p.lat, p.lon)], {}
        dz = ELEV[model].get(p.key, 0.0)
        u = v = None
        if any("850hPa" in x and "wind" in x for x in variables):
            u, v = _state(c, "u850", k, hrs), _state(c, "v850", k, hrs)
        for x in variables:
            if x == "temperature_850hPa":
                d[x] = _state(c, "t850", k, hrs) - 273.15
            elif x == "wind_speed_850hPa":
                d[x] = np.hypot(u, v)
            elif x == "wind_direction_850hPa":
                d[x] = np.degrees(np.arctan2(-u, -v)) % 360
            elif x.startswith("geopotential_height_"):
                d[x] = _state(c, "z" + x[len("geopotential_height_"):-3], k, hrs)
            elif x == "pressure_msl":
                d[x] = _state(c, "msl", k, hrs) / 100
            elif x == "temperature_2m":
                d[x] = _state(c, "t2", k, hrs) - 273.15 + 0.0065 * dz
            elif x == "dew_point_2m":
                if "td" in c:
                    d[x] = _state(c, "td", k, hrs) - 273.15 + 0.0065 * dz
                else:
                    d[x] = dew_point(_state(c, "t2", k, hrs) - 273.15 + 0.0065 * dz, _state(c, "rh", k, hrs))
            elif x == "precipitation":
                d[x] = _amount(c, "tp", k, hrs, step) * (1000 if model == "ecmwf_ifs025" else 1)
            elif x == "snowfall":                     # cm; Open-Meteo gibi 1 mm su = 0,7 cm kar
                if "sf" in c:
                    d[x] = _amount(c, "sf", k, hrs, step) * 700
                else:
                    t, w, tp = c["tp"]
                    d[x] = _amount({"s": (t, w, tp * np.clip(c["cs"][2], 0, 1))}, "s", k, hrs, step) * 0.7
            else:
                raise FetchError(f"arşiv: bilinmeyen değişken {x}")
        out[p.key] = {"times": times, "data": d}
    return out
