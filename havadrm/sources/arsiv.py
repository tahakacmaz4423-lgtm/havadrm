"""Ham model arşivleri (istek sınırı yok): ECMWF IFS ENS ve NCEP GEFS üyeleri doğrudan GRIB dosyalarından.

Open-Meteo'nun ücretsiz API'si günlük kotalıdır ve üye sayısı kadar kota yer; tek kar raporu kotanın yarısını
bulabiliyordu. Aynı modeller ECMWF'nin (Google Cloud) ve NOAA'nın (AWS) açık arşivlerinde sınırsızdır. Dosyalar çok
büyük olduğu için dizinden (.index/.idx) yalnız gereken alanların bayt aralıkları indirilir, bütün analizlerin
noktaları tek seferde çıkarılır ve CACHE_DIR'de saklanır. Çıktı Open-Meteo ile aynı biçimdedir (`ensemble.load`).

Bir İstanbul gününün bütün saatleri tek koşudan okunur: o günü baştan sona kapsayan en yeni koşu. Üye numarası yalnız kendi koşusunda kimliktir;
iki koşunun 14. üyesi aynı üye değildir, bu yüzden aralarında ara değer alınmaz ve toplamları birleştirilmez. Koşunun değiştiği günün iki yanı için
aynı koşudan ek günler de indirilir (`kollar`): geçişten sonraki 48 saat ya da birkaç günlük dönem orada tek koşudan okunabilir.
Her saatin (`kosu`) ve her birikimin (`kosu_b`) hangi koşudan geldiği veriyle birlikte verilir.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path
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
# yalnız deneysel motor (7G) ister; plana girmez, bu yüzden sabah isteğini değiştirmez
EC_EK = {"u250": ("u", "250"), "v250": ("v", "250")}
GE_EK = {"u250": ("UGRD", "250 mb"), "v250": ("VGRD", "250 mb")}
BIRIM |= {"u250": "m s**-1", "v250": "m s**-1"}
DUNYA: Path | None = None        # klasör verilirse günlük (00 UTC) dünya alanları orada saklanır; kapalı gelir
DUNYA_ALAN = ("z500", "msl", "t850", "u850", "v850", "z10", "z50")
MODELS = {"ecmwf_ifs025": (EC_FIELD, EC_STEP, 15), "gfs05": (GE_FIELD, GE_STEP, 35)}
SNAP = {("ecmwf_ifs025", 41.17, 29.61): (41.0, 29.5)}   # Şile'nin en yakın hücresi denizdir; kara hücresi kullanılır
GLOBAL = ("z500", "msl", "t850")   # haftalık dünya haritası için bütün ızgarası da okunan alanlar
HAFTALIK = GLOBAL + ("tmin",)       # saklananlar; tmin: haftanın en soğuk gününün 850 hPa sıcaklığı
ACCUM = ("tp", "sf", "cs")          # dönem değeri: (önceki an, an] aralığına aittir
UZAK_GERI = 8                       # gün: uzak koşu, devraldığı günden bu kadar geriye de indirilir (haftalık dönem ve senaryonun öncü günleri)
BAG_GUN = 2                         # gün: ilk günün eski koşusu en az bu kadar ileriye de indirilir (geçişten sonraki 48 saat)
BAG_ALAN = ("t850", "u850", "v850", "msl", "z500")      # o ileri günlerde indirilen alanlar


def all_points() -> list[Point]:
    from ..analysis import blocking, outbreak, polar, systems   # döngüsel içe aktarmayı önler
    seen = {}
    for p in [*config.POINTS, *blocking.GRID, *systems.grid(), *polar.GRID, *outbreak.PTS]:
        seen.setdefault((p.lat, p.lon), p)
    return list(seen.values())


# --- indirme (alt süreçlerde) ----------------------------------------------------------

_client: httpx.Client | None = None
_sessiz: dict[str, float] = {}       # {sunucu: art arda yanıtsız kalan isteklerin ilk anı}
SESSIZ = 75                          # sn: `bitis` verilmişken bu kadar süredir hiç yanıt vermeyen sunucuya istek başına tek deneme


def _get(url: str, rng: tuple[int, int] | None = None, head: bool = False, bitis: float | None = None) -> httpx.Response | None:
    """bitis (`time.time`): süresi sınırlı çağıran içindir. O ana kadar kısa kesintinin geçmesi beklenir, sonrasında ne yeni deneme ne açık bekleme kalır; verilmezse beş deneme."""
    global _client
    if _client is None:
        _client = httpx.Client(timeout=60, limits=httpx.Limits(max_connections=THREADS * 3, max_keepalive_connections=THREADS * 3),
                               headers={"User-Agent": net._UA})
    u, k, yanit = url.split("/")[2], 0, 0
    while (k if bitis is None else yanit) < 5:
        kalan = 60 if bitis is None else min(30, bitis - time.time())
        if kalan <= 0:
            break
        sessiz = False
        try:
            r = _client.request("HEAD" if head else "GET", url, headers={"Range": f"bytes={rng[0]}-{rng[1] - 1}"} if rng else None, timeout=max(kalan, 1))
            _sessiz.pop(u, None)
            yanit += 1
            if r.status_code == 404 or r.status_code == 403:
                return None
            if r.status_code in (200, 206) and (rng is None or len(r.content) == rng[1] - rng[0]):
                return r
        except httpx.HTTPError:
            sessiz = time.time() - _sessiz.setdefault(u, time.time()) > SESSIZ
        time.sleep(0.4 * 2 ** k if bitis is None else max(0, min(3 if sessiz else 0.4 * 2 ** min(k, 3), bitis - time.time())))
        k += 1
        if bitis is not None and sessiz:
            break
    return None


@lru_cache(8)
def _flat(ni: int, nj: int, la0: float, lo0: float, d: float, pts: tuple) -> np.ndarray:
    la, lo = np.array(pts).T
    j = np.clip(np.rint((la0 - la) / d).astype(int), 0, nj - 1)
    i = np.rint(((lo - lo0) % 360) / d).astype(int) % ni
    return j * ni + i


def _decode(msg: bytes, pts: tuple, birim: str | None = None, kimlik: dict | None = None) -> np.ndarray:
    import eccodes as ec
    h = ec.codes_new_from_message(msg)
    try:
        g = lambda k: ec.codes_get(h, k)
        if birim and g("units") not in (birim, "unknown"):
            raise ValueError(f"birim {g('units')}, beklenen {birim}")
        if kimlik and (f"{kimlik['kosu']:%Y%m%d%H}" != f"{g('dataDate')}{g('dataTime') // 100:02d}" or kimlik["saat"] != g("endStep") or kimlik["uye"] != g("number")):
            raise ValueError("istenen koşu, an ya da üye değil")
        if kimlik and "alan" in kimlik and ((g("discipline"), g("parameterCategory"), g("parameterNumber")) != kimlik["alan"] or ec.codes_get_long(h, "typeOfFirstFixedSurface") != (100 if kimlik["duzey"] else 101) or kimlik["duzey"] and round(g("scaledValueOfFirstFixedSurface") * 10.0 ** -g("scaleFactorOfFirstFixedSurface")) != kimlik["duzey"]):
            raise ValueError("istenen alan ya da düzey değil")
        ix = _flat(g("Ni"), g("Nj"), g("latitudeOfFirstGridPointInDegrees"), g("longitudeOfFirstGridPointInDegrees"),
                   g("iDirectionIncrementInDegrees"), pts)
        v = ec.codes_get_values(h)[ix].astype("float32")
        v[v == np.float32(g("missingValue"))] = np.nan
        return v
    finally:
        ec.codes_release(h)


def _fetch_one(task, pts, globe=None, ek=()):
    """globe: haftalık haritası çizilen alanlarda analiz noktalarının ardına eklenen dünya ızgarası."""
    url, a, b, parts = task
    birim = BIRIM | BIRIM_MODEL["ge" if url.startswith(GE) else "ec"]
    r = _get(url, (a, b))
    if r is None:
        return []
    out = []
    for off, n, key in parts:
        try:
            out.append((key, _decode(r.content[off:off + n], pts + globe if globe and (key[0] in GLOBAL or key[0] in ek and _gece00(key)) else pts, birim.get(key[0]))))
        except Exception:  # noqa: BLE001  bozuk alan eksik sayılır
            continue
    return out


_gece00 = lambda key: (key[-2].hour + key[-1]) % 24 == 0          # (…, koşu, adım): geçerlilik anı 00 UTC


def dizin_dosyasi(klasor, url: str) -> Path:
    return Path(klasor) / f"dizin_{hashlib.sha1(url.encode()).hexdigest()}.txt"


def _dizin_sakla(klasor: str, url: str, metin: str, ec: bool) -> None:
    """Deneysel motor aynı dosyanın dizinini yeniden istemesin; ECMWF'de yalnız okunabilecek alanların satırları. Yarım kalan dosya asıl adını almaz."""
    p = dizin_dosyasi(klasor, url)
    y = p.with_suffix(f".{os.getpid()}")
    try:
        A = {json.dumps(p) for p, _ in (EC_FIELD | EC_EK).values()}
        y.write_text("\n".join(x for x in metin.splitlines() if not ec or any(f'"param": {a}' in x or f'"param":{a}' in x for a in A)), encoding="utf-8")
        os.replace(y, p)
    except OSError:
        y.unlink(missing_ok=True)


def _index_one(task, klasor: str | None = None):
    """(tür, url, {alan: [anahtar bilgisi]}) → indirme görevleri. klasor verilirse 00 UTC anlarının dizini orada saklanır."""
    kind, url, want, meta = task
    r = _get(url + (".idx" if kind == "ge" else ".index"))
    if r is None:
        return []
    if klasor and _gece00(meta):
        _dizin_sakla(klasor, url, r.text, kind != "ge")
    found = []
    if kind != "ge":
        inv = {v: k for k, v in (EC_FIELD | EC_EK).items()}
        for line in r.text.splitlines():
            x = json.loads(line)
            f = inv.get((x["param"], x.get("levelist")))
            if f in want and x.get("type") in (("fc",) if kind == "ec_fc" else ("pf", "cf")) and x.get("levtype") in ("sfc", "pl"):
                found.append((x["_offset"], x["_length"], (f, int(x.get("number", 0)), *meta)))
        url += ".grib2"
    else:
        L = [x.split(":") for x in r.text.splitlines() if x]
        inv = {v: k for k, v in (GE_FIELD | GE_EK).items()}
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


_gece = lambda g: datetime.combine(g, datetime.min.time(), ZoneInfo(config.TZ)).astimezone(timezone.utc)
_taban = lambda t, h: t - timedelta(hours=t.hour % h, minutes=t.minute)
_tavan = lambda t, h: -((-(t - datetime(1970, 1, 1, tzinfo=timezone.utc))) // timedelta(hours=h)) * timedelta(hours=h) + datetime(1970, 1, 1, tzinfo=timezone.utc)
_saat = lambda t: t.timestamp() / 3600


def parcalar(model: str, rs: list[tuple[datetime, int]], start: datetime, end: datetime) -> list[tuple[datetime, int, datetime, datetime]]:
    """[(koşu, son adım, ilk an, son an)]: her İstanbul günü, onu baştan sona kapsayan en yeni koşuya verilir. Hiçbiri bitiremiyorsa günün başını veren ve
    en uzağa giden koşu kullanılır; ufkun ötesi boş kalır, başka koşuyla doldurulmaz."""
    out, g = [], start.astimezone(ZoneInfo(config.TZ)).date()
    while (lo := max(start, _gece(g))) < end:
        hi, g = min(end, _gece(g + timedelta(1))), g + timedelta(1)
        bas = [x for x in rs if x[0] <= _taban(lo, 6)] or sorted((x for x in rs if x[0] < hi), key=lambda x: x[0])[:1]
        uc = lambda x: x[0] + timedelta(hours=x[1])
        x = next((x for x in bas if uc(x) >= _tavan(hi, 6)), None) or max(bas, key=uc, default=None)
        if x is None or uc(x) <= lo:
            continue
        if out and out[-1][0] == x[0] and out[-1][3] == lo:
            out[-1] = (*out[-1][:3], hi)
        else:
            out.append((*x, lo, hi))
    return out


def uzantilar(P: list[tuple], start: datetime, hafta_sonu: datetime | None = None, ilk: datetime | None = None) -> dict[datetime, tuple[datetime, datetime, bool]]:
    """{koşu: (ilk an, son an, bütün alanlar mı)}: koşu değişen yerde, eski koşunun aynı üyelerle okunabilecek ek günleri. ilk: bugünün başı."""
    out = {}
    for i, (r, mx, lo, hi) in enumerate(P):
        if i and r < P[i - 1][0]:                                  # uzak koşu geriye
            g = max(start, lo - timedelta(UZAK_GERI), r + timedelta(hours=3))
            g0 = _gece(g.astimezone(ZoneInfo(config.TZ)).date())
            g = g if g in (g0, start) else g0 + timedelta(1)       # yalnız başı tam olan günler
            if g < lo:
                out[r] = (g, hi, True)
        elif i + 1 < len(P) and r < P[i + 1][0] and hi > (ilk or start):      # ilk günün koşusu ileriye
            son = max(hi + timedelta(BAG_GUN), hafta_sonu or hi)
            while son > hi and r + timedelta(hours=mx) < _tavan(son, 6):
                son -= timedelta(1)
            if son > hi:
                out[r] = (lo, son, False)
    return out


def plan(model: str, rs: list[tuple[datetime, int]], start: datetime, end: datetime, hafta_sonu: datetime | None = None, ilk: datetime | None = None) -> dict[str, list]:
    """Alan başına [(geçerlilik anı, koşu, adım, dönem saati)]; koşu koşu, zamana göre sıralı. Aynı an iki koşudan da istenebilir."""
    fields, step, _ = MODELS[model]
    P = parcalar(model, rs, start, end)
    U = uzantilar(P, start, hafta_sonu, ilk)
    out = {}
    for f in fields:
        rows = []
        for r, mx, lo, hi in P:
            if r in U and (U[r][2] or f in BAG_ALAN):
                lo, hi = min(lo, U[r][0]), max(hi, U[r][1])
            T = []
            t = _taban(lo, 24) - timedelta(1)
            while t <= hi + timedelta(2):
                dt = step[f][0] if t - start <= timedelta(days=16) else step[f][1]
                if t.hour % dt == 0:
                    T.append((t, dt))
                t += timedelta(hours=6)
            if f in ACCUM:
                T = [(t, dt) for t, dt in T if t > lo and t - timedelta(hours=dt) < hi and r <= t - timedelta(hours=dt)]
            else:
                a, b = max((t for t, _ in T if t <= lo), default=lo), min(t for t, _ in T if t >= hi)
                T = sorted({max(t, r): dt for t, dt in T if a <= t <= b}.items())      # koşu, ilk andan sonra başladıysa kendi başlangıç anı kullanılır
            rows += [(t, r, int((t - r) / H), dt) for t, dt in T if (t - r) / H <= mx]
        out[f] = rows
    return out


# --- küp ------------------------------------------------------------------------------

def koken(model: str) -> dict | None:
    """Kurulan küpün hangi koşulardan birleştiği: {"parca": [{kosu, ilk, son}], "gun": {İstanbul günü: [koşu]}, "ek": [{kosu, ilk, son}]}. Yalnız okur, istek göndermez.

    parca: günlerin dağılımı, bir gün tek koşudadır. ek: aynı koşudan ayrıca indirilen günler (`kollar`)."""
    c = _parca.get(model)
    if c is None:
        return None
    an = lambda h: datetime.fromtimestamp(h * 3600, timezone.utc)
    satir = lambda r, lo, hi: {"kosu": kaynak.iso(an(r)), "ilk": kaynak.iso(an(lo)), "son": kaynak.iso(an(hi))}
    gun = {}
    for r, lo, hi in c["parca"]:
        g = an(lo).astimezone(ZoneInfo(config.TZ)).date()
        while _saat(_gece(g)) < hi:
            gun[g.isoformat()] = [kaynak.iso(an(r))]
            g += timedelta(1)
    return {"parca": [satir(*x) for x in c["parca"]], "gun": gun, "ek": [satir(*x[:3]) for x in c["uc"]]}


def _window(days: int, tz: str) -> tuple[datetime, datetime]:
    a = datetime.combine(simdi().astimezone(ZoneInfo(tz)).date(), datetime.min.time(), ZoneInfo(tz))
    return a.astimezone(timezone.utc), (a + timedelta(days=days)).astimezone(timezone.utc)


_cube: dict[str, tuple] = {}
_bilgi: dict[str, dict] = {}         # model → son kurulan küpün koşusu ve anları
_parca: dict[str, dict] = {}         # model → hangi günler hangi koşudan geldi (küpün "parca" ve "uc" dizileri)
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
    """{alan: (anlar[epoch saat], dönem[saat], dizi[üye, an, nokta], koşu[epoch saat])}, tüm analiz noktaları için.

    parca: [[koşu, ilk an, son an]] günlerin dağılımı; uc: [[koşu, ilk an, son an, bütün alanlar mı]] ek günlerle birlikte; uye: üye numaraları."""
    if model not in MODELS:
        raise FetchError(f"arşivde yok: {model}")
    at, val = _cube.get(model, (0.0, None))
    if time.time() - at > 3 * 3600:                    # uzun süre açık kalan sunucu yeni koşuyu alsın
        try:
            val = _build(model)
        except Exception as e:  # noqa: BLE001
            val = e if isinstance(e, FetchError) else FetchError(f"{model} arşivi: {type(e).__name__}: {e}")
        _cube[model] = (time.time(), val)
        _parca.pop(model, None)
        if isinstance(val, dict) and "parca" in val:
            _parca[model] = val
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


def dunya_yaz(k: Path, model: str, got: dict, uye: list[int], n: int) -> None:
    """İnen dünya alanlarının 00 UTC anları, koşu koşu ve alan alan: MODEL_KOŞU_ALAN.npy [üye, adım, nokta] + MODEL_KOŞU.json. Eksik alan NaN; koşular birleştirilmez."""
    k.mkdir(parents=True, exist_ok=True)
    for p in k.glob("dizin_*"):
        if time.time() - p.stat().st_mtime > 2 * 86400:
            p.unlink()
    for p in k.glob("*.np[yz]"):                                          # yarım kalanlar ve iki günden eski koşular birikmesin
        if p.name.startswith("yarim_") or time.time() - p.stat().st_mtime > 2 * 86400:
            p.unlink()
            p.with_name("_".join(p.stem.split("_")[:-1]) + ".json").unlink(missing_ok=True)
    for R in {x[2] for x in got}:
        A = sorted({x[3] for x in got if x[2] == R and x[0] in DUNYA_ALAN and _gece00(x)})
        ad = f"{model}_{R:%Y%m%d%H}"
        F = [f for f in DUNYA_ALAN if any(x[0] == f and x[2] == R and _gece00(x) for x in got)]
        for f in F:
            a = np.empty((len(uye), len(A), len(got[next(x for x in got if x[0] == f and x[2] == R and _gece00(x))]) - n), "float32")
            for i, m in enumerate(uye):
                for j, s in enumerate(A):
                    v = got.get((f, m, R, s))
                    a[i, j] = np.nan if v is None else v[n:]
            np.save(k / f"yarim_{ad}_{f}.npy", a)                         # bellek eşlemesi değil: disk dolarsa yakalanabilir hata verir
            os.replace(k / f"yarim_{ad}_{f}.npy", k / f"{ad}_{f}.npy")
        if A:
            (k / f"{ad}.json").write_text(json.dumps({"kosu": R.isoformat(), "uye": uye, "adim": A, "alan": F}))


def _build(model: str) -> dict:
    from ..analysis import anomali
    fields, _, days = MODELS[model]
    now = simdi()
    ilk, end = _window(days, config.TZ)
    start = min(ilk, _window(days, "UTC")[0])          # UTC gününü kullanan vorteks için de yeter
    rs = runs(model, now, start)
    if not rs:
        raise FetchError(f"{model} arşivi: tamamlanmış koşu yok")
    today = config.today_local()
    wk = anomali.weeks(today)                          # iki modelde aynı haftalar; kapsanmayan hafta None
    hafta_sonu = _gece(wk[0][1] + timedelta(1)) if wk and wk[0][0] == today else None          # ilk hafta bugünü içeriyorsa haftalık ortalama da tek koşudan
    P = parcalar(model, rs, start, end)
    U = uzantilar(P, start, hafta_sonu, ilk)
    pl = plan(model, rs, start, end, hafta_sonu, ilk)
    parca = np.array([[_saat(r), _saat(lo), _saat(hi)] for r, _, lo, hi in P])
    uc = np.array([[_saat(r), _saat(lo), _saat(hi), hep] for r, (lo, hi, hep) in U.items()]).reshape(-1, 4)
    pts = tuple(SNAP.get((model, p.lat, p.lon), (p.lat, p.lon)) for p in all_points())
    tag = f"{model}_{rs[0][0]:%Y%m%d%H}_{next((r for r, m in rs if m == 840), rs[0][0]):%Y%m%d%H}_{start:%Y%m%d}"
    globe = anomali.points()
    path = net.CACHE_DIR / f"arsiv_{tag}_{len(pts)}k.npz"
    ilk = _get(_ec_url(rs[0][0], rs[0][1]) + ".index" if model == "ecmwf_ifs025" else _ge_url(rs[0][0], rs[0][1], 0) + ".idx", head=True)
    _bilgi[model] = {"baslangic": rs[0][0], "yayin": net._zaman(ilk) if ilk is not None else None, "indirme": simdi(), "gecerli": (start, end),
                     "not_": "En yeni koşunun başlangıcı. Bir gün tek koşudan okunur: en yeni koşudan önce başlayan gün ve onun ufkunu aşan günler önceki koşulardan gelir. Yağış 6 saatlik toplamdır, saatlere eşit bölünür."}
    if path.exists():
        _bilgi[model]["indirme"] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        try:
            with np.load(path) as z:
                out = {f: (z[f + "_t"], z[f + "_d"], z[f], z[f + "_r"]) for f in fields} | {k: z[k] for k in ("parca", "uc", "uye")}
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
        if DUNYA:
            DUNYA.mkdir(parents=True, exist_ok=True)
        tasks = _parallel(ex, _index_one, idx, *((str(DUNYA),) if DUNYA else ()))
        tasks.sort(key=lambda t: (t[0], t[1]))
        for key, v in _parallel(ex, _fetch_one, tasks, pts, globe, DUNYA_ALAN if DUNYA else ()):
            got[key] = v
    members = sorted({k[1] for k in got})
    if len(members) < 20:
        raise FetchError(f"{model} arşivi: yalnız {len(members)} üye indi")
    out, miss, total = {"parca": parca, "uc": uc, "uye": np.array(members)}, 0, 0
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
        out[f] = (np.array([_saat(t) for t, *_ in rows]), np.array([x[3] for x in rows]), a, np.array([_saat(x[1]) for x in rows]))
    if miss > MAX_MISSING * total:
        raise FetchError(f"{model} arşivi: alanların %{100 * miss / total:.0f}'i inmedi")
    void = np.full(len(globe), np.nan, "float32")

    def snap(f, j):
        _, r, s, _ = pl[f][j]
        return np.stack([got.get((f, m, r, s), np.concatenate([nan, void]))[len(pts):] for m in members])
    def haftalar(k, en_az):
        """Hafta tek koşudan: önce haftayı en çok günüyle, eşitse en yeni olan. Üyenin haftalık ortalaması iki koşudan birleştirilmez."""
        t, r = out[k][0], out[k][3]
        X = []
        for R in sorted(set(r), reverse=True):
            lo, hi = min(x[1] for x in (*parca, *uc) if x[0] == R), max(x[2] for x in (*parca, *uc) if x[0] == R)
            ix = np.flatnonzero((r == R) & (t >= lo) & (t < hi))
            X.append(anomali.member_weeks(t[ix], lambda j, ix=ix: snap(k, ix[j]), wk, en_az))
        return [max((x[i] for x in X if x[i]), key=lambda x: len(x[0]), default=None) for i in range(len(wk))]
    hafta = {f: haftalar("t850" if f == "tmin" else f, f == "tmin") for f in HAFTALIK}
    ortak_uyeler(hafta)
    net.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for old in net.CACHE_DIR.glob(f"arsiv_{model}_*.npz"):
        old.unlink()
    yarim = path.with_name("yarim_" + path.name)               # yazarken kesilirse eksik dosya önbellek sanılmasın
    np.savez_compressed(yarim, parca=parca, uc=uc, uye=out["uye"], **{f + ek: out[f][i] for f in fields for i, ek in enumerate(("_t", "_d", "", "_r"))},
                        **{f"h_{f}_{i}": x[1] for f in HAFTALIK for i, x in enumerate(hafta[f]) if x},
                        **{f"h_{f}_{i}_g": [d.isoformat() for d in x[0]] for f in HAFTALIK for i, x in enumerate(hafta[f]) if x})
    os.replace(yarim, path)
    out[WEEKS] = (wk, hafta)
    if DUNYA:
        try:
            dunya_yaz(DUNYA, model, got, members, len(pts))
        except Exception as e:  # noqa: BLE001  deneysel kayıt sabah raporunu düşürmesin
            logging.getLogger(__name__).warning("dünya alanları saklanamadı: %s", e)
    return out


def weekly(model: str) -> tuple[list, dict]:
    """(haftalar, {alan: [(günler, dizi[üye, ızgara noktası]) ya da None]}) — `analysis/anomali.py` için."""
    return cube(model)[WEEKS]


# --- Open-Meteo biçimi ----------------------------------------------------------------

# İstanbul noktaları için model hücresi − gerçek yükseklik (m): 2 m sıcaklığı 6,5 °C/km ile gerçek yüksekliğe getirilir.
# Open-Meteo yanıtıyla (22.12.2026 00Z, üye üye) sınandı: düzeltme sonrası ortalama fark ≤ 0,05 °C.
ELEV = {"ecmwf_ifs025": {"merkez": 14, "catalca": -22, "sile": 146, "anadolu": 34},
        "gfs05": {"merkez": 20, "catalca": -62, "sile": 106, "anadolu": -65}}


def _satir(c: dict, f: str, R: float | None) -> np.ndarray:
    """Alanın bir koşudan gelen satırları; köken taşımayan küpte (sınama) hepsi."""
    return np.arange(len(c[f][0])) if R is None or len(c[f]) < 4 else np.flatnonzero(c[f][3] == R)


def _kosular(kos: np.ndarray | None, n: int) -> list[tuple[float | None, np.ndarray]]:
    return [(None, np.ones(n, bool))] if kos is None else [(R, kos == R) for R in np.unique(kos[np.isfinite(kos)])]


def _state(c: dict, f: str, k: int, hrs: np.ndarray, kos: np.ndarray | None = None) -> np.ndarray:
    """[üye, saat]: anlık alanın doğrusal ara değerleri; kapsam dışı NaN. kos: her saatin koşusu; iki uç da o koşudandır."""
    out = np.full((c[f][2].shape[0], len(hrs)), np.nan)
    for R, h in _kosular(kos, len(hrs)):
        ix = _satir(c, f, R)
        if len(ix) < 2:
            continue
        t, a, x = c[f][0][ix], c[f][2][:, ix, k], hrs[h]
        j = np.clip(np.searchsorted(t, x, "right") - 1, 0, len(t) - 2)
        w = (x - t[j]) / (t[j + 1] - t[j])
        v = np.where(w == 0, a[:, j], np.where(w == 1, a[:, j + 1], a[:, j] * (1 - w) + a[:, j + 1] * w))
        out[:, h] = np.where((w >= 0) & (w <= 1), v, np.nan)
    return out


def _amount(c: dict, f: str, k: int, hrs: np.ndarray, width: int, kos=None) -> np.ndarray:
    """[üye, saat]: önceki `width` saatin toplamı; dönem toplamı saatlere eşit dağıtılır. kos(h): (h−1, h] saatinin koşusu; saatleri ayrı koşulara düşen toplam NaN kalır."""
    d, tot = c[f][1], np.zeros((c[f][2].shape[0], len(hrs)))
    son = None if kos is None else kos(hrs)
    for b in range(width):
        h = hrs - b                                  # (h−1, h] saati
        v = np.full_like(tot, np.nan)
        for R, s in _kosular(son, len(hrs)):
            ix = _satir(c, f, R)
            if not len(ix):
                continue
            t, x = c[f][0][ix], h[s]
            j = np.searchsorted(t, x, "left")
            ok = j < len(t)
            jj = np.minimum(j, len(t) - 1)
            ok &= x > t[jj] - d[ix][jj]
            if R is not None:
                ok &= kos(x) == R
            v[:, s] = np.where(ok, c[f][2][:, ix[jj], k] / d[ix][jj], np.nan)
        tot += v
    return tot


def _kosu(parca: np.ndarray, h: np.ndarray, birikim: bool) -> np.ndarray:
    """Her saatin koşusu. Anlık değer [ilk, son) gününündür; birikim damgadan önceki saate aittir, gece yarısı damgası biten günde kalır."""
    out = np.full(len(h), np.nan)
    for i, (r, lo, hi) in enumerate(parca):
        x = (h > lo) & (h <= hi) | (h == lo) & (i == 0) if birikim else (h >= lo) & (h < hi) | (h == hi) & (i == len(parca) - 1)
        out[x] = r
    return out


def dew_point(t: np.ndarray, rh: np.ndarray) -> np.ndarray:
    g = np.log(np.clip(rh, 1, 100) / 100) + 17.625 * t / (243.04 + t)
    return 243.04 * g / (17.625 - g)


def _alan(c: dict, model: str, x: str, p: Point, k: int, hrs: np.ndarray, step: int, kos, kos_b) -> np.ndarray:
    """Open-Meteo adıyla bir değişken, [üye, saat]."""
    dz = ELEV[model].get(p.key, 0.0)
    S = lambda f: _state(c, f, k, hrs, kos)
    if x == "temperature_850hPa":
        return S("t850") - 273.15
    if x == "wind_speed_850hPa":
        return np.hypot(S("u850"), S("v850"))
    if x == "wind_direction_850hPa":
        return np.degrees(np.arctan2(-S("u850"), -S("v850"))) % 360
    if x.startswith("geopotential_height_"):
        return S("z" + x[len("geopotential_height_"):-3])
    if x == "pressure_msl":
        return S("msl") / 100
    if x == "temperature_2m":
        return S("t2") - 273.15 + 0.0065 * dz
    if x == "dew_point_2m":
        return S("td") - 273.15 + 0.0065 * dz if "td" in c else dew_point(S("t2") - 273.15 + 0.0065 * dz, S("rh"))
    if x == "precipitation":
        return _amount(c, "tp", k, hrs, step, kos_b) * (1000 if model == "ecmwf_ifs025" else 1)
    if x == "snowfall":                               # cm; Open-Meteo gibi 1 mm su = 0,7 cm kar
        if "sf" in c:
            return _amount(c, "sf", k, hrs, step, kos_b) * 700
        t, w, tp, *r = c["tp"]
        return _amount({"s": (t, w, tp * np.clip(c["cs"][2], 0, 1), *r)}, "s", k, hrs, step, kos_b) * 0.7
    raise FetchError(f"arşiv: bilinmeyen değişken {x}")


BIRIKIM = ("precipitation", "snowfall")


def load(model: str, points: list[Point], forecast_days: int, variables: list[str], six_hourly: bool, tz: str, uc=None) -> dict:
    """{nokta: {times, data, member_ids, kosu, kosu_b, dikis}}.

    kosu, kosu_b: her damganın anlık değerinin ve o damgada biten saatin birikiminin koşusu. Günün birikimi 01–24 damgalarındadır: koşu o ana uzanıyorsa son günün
    gece yarısı damgası da verilir, ondan yeni bir gün doğmaz. dikis: koşu değişen gece yarısının sırası → {"biten": o andaki anlık değerler, biten günün koşusundan; "baslayan": o an ve önceki iki saat, başlayan günün koşusundan}.
    uc: küpün "uc" satırı verilirse yalnız o koşunun günleri okunur (`kollar`)."""
    c = cube(model)
    where = {(p.lat, p.lon): i for i, p in enumerate(all_points())}
    if any((p.lat, p.lon) not in where for p in points):
        raise FetchError("arşiv: bilinmeyen nokta")
    a, b = _window(forecast_days, tz)
    parca = c.get("parca")
    if uc is not None:
        parca = np.array([uc[:3]])
        a, b = max(a, datetime.fromtimestamp(uc[1] * 3600, timezone.utc)), min(b, datetime.fromtimestamp(uc[2] * 3600, timezone.utc))
    step = 6 if six_hourly else 1
    if six_hourly:                                    # Open-Meteo gibi UTC 00/06/12/18
        a += timedelta(hours=-a.hour % 6)
    n = int((b - a) / H) // step + (int((b - a) / H) % step > 0)
    if not six_hourly and set(variables) & set(BIRIKIM):
        R = None if parca is None else _kosu(parca, np.array([_saat(b)]), True)[0]
        ix = _satir(c, "tp", R)
        n += bool(len(ix) and c["tp"][0][ix].max() >= _saat(b))
    if n < 1:
        raise FetchError("arşiv: bu koşudan okunacak gün yok")
    when = [a + timedelta(hours=step * i) for i in range(n)]
    hrs = np.array([_saat(t) for t in when])
    times = [t.astimezone(ZoneInfo(tz)).replace(tzinfo=None) for t in when]
    ki, kb = (None, None) if parca is None else (_kosu(parca, hrs, False), _kosu(parca, hrs, True))
    kos_b = None if parca is None else (lambda h: _kosu(parca, h, True))
    ad = lambda K: [None] * n if K is None else [None if x != x else kaynak.iso(datetime.fromtimestamp(x * 3600, timezone.utc)) for x in K]
    ortak = {"times": times, "kosu": ad(ki), "kosu_b": ad(kb)} | ({"member_ids": [int(x) for x in c["uye"]]} if "uye" in c else {})
    dik = [] if parca is None or six_hourly else [int(i) for i in np.flatnonzero(np.isfinite(ki) & np.isfinite(kb) & (ki != kb)) if i >= 2]
    out = {}
    for p in points:
        k = where[(p.lat, p.lon)]
        d = {x: _alan(c, model, x, p, k, hrs, step, ki, kos_b) for x in variables}
        e = {}
        for i in dik:
            R = ki[i]
            e[i] = {"biten": {x: _alan(c, model, x, p, k, hrs[[i]], step, kb[[i]], kos_b)[:, 0] for x in variables if x not in BIRIKIM},
                    "baslayan": {x: _alan(c, model, x, p, k, hrs[i - 2:i + 1], step, np.full(3, R), lambda h, R=R: np.full(len(h), R)) for x in variables}}
        out[p.key] = ortak | {"data": d, "dikis": e}
    return out


def kollar(model: str, points: list[Point], forecast_days: int, variables: list[str], six_hourly: bool, tz: str) -> list[dict]:
    """Koşu değişen yerde aynı üyelerle okunabilen ek günler: `load` biçiminde, her biri tek koşudan. Küp kurulmadıysa boş; yeni istek göndermez."""
    c = _parca.get(model)
    out = []
    for u in () if c is None else c["uc"]:
        if u[3] or all(x in ("temperature_850hPa", "wind_speed_850hPa", "wind_direction_850hPa", "pressure_msl", "geopotential_height_500hPa") for x in variables):
            try:
                out.append(load(model, points, forecast_days, variables, six_hourly, tz, u))
            except FetchError:
                continue
    return out
