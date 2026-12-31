"""Harita paketlerinin (7I) ham alanları: ECMWF IFS ve AIFS tek koşusu, GFS, ECMWF topluluk ortalaması ile yayılımı, GEFS ortalaması ile yayılımı.

Her alan açık arşivdeki GRIB2 iletisinden okunur; ileti dizinden bulunur, kendi başlığından denetlenir (başlangıç, geçerlilik anı, parametre, düzey, topluluk türü) ve yayın anı
kesimden sonraysa kullanılmaz. Kuzey yarımküreye yeten baş bölümü yeterliyse yalnız o iner (`kismi`); bit haritalı ve özel paketli alanlar bütün iner.
Saklanan dizi iletinin kendi birimindedir ve kaynağın kendi düğümleridir: bölge "N" 86–14° K, 91° B–76° D 0,25°; bölge "S" aynı alanın 0,5° düğümleri.
Disk: .cache/harita7i/<ürün>_<koşu>/<alan>.<adım>.<bölge>.npy. Eksiksiz bir klasör yeniden istek yapmadan okunur.
"""
from __future__ import annotations

import json
import os
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .. import net
from . import arsiv, kismi

GF = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
SAK = net.CACHE_DIR / "harita7i"
KUZEY, GUNEY, BATI, DOGU = 86.0, 14.0, -91.0, 76.0
ENLEM = {"N": KUZEY - .25 * np.arange(289), "S": KUZEY - .5 * np.arange(145)}
BOYLAM = {"N": BATI + .25 * np.arange(669), "S": BATI + .5 * np.arange(335)}
G0 = 9.80665
# ürün → (koşu aralığı saat, koşunun kesimden önce yayımlanmış olması gereken son adımı)
KOSU = {"ifs": (12, 360), "aifs": (6, 360), "gfs": (6, 384), "ecort": (12, 360), "geort": (24, 840)}

# alan → (disiplin, kategori, parametre), (yüzey türü, değer | None)
_DUZEYLI = {"t": (0, 0, 0), "z": (0, 3, 5), "u": (0, 2, 2), "v": (0, 2, 3), "w": (0, 2, 8), "q": (0, 1, 0), "r": (0, 1, 1), "ws": (0, 2, 1)}
_EC_AD = {"t": "t", "z": "gh", "u": "u", "v": "v", "w": "w", "q": "q", "r": "r", "ws": "ws"}
_GF_AD = {"t": "TMP", "z": "HGT", "u": "UGRD", "v": "VGRD", "w": "VVEL", "q": "SPFH", "r": "RH"}
_EC_YER = {"msl": "msl", "t2": "2t", "td2": "2d", "u10": "10u", "v10": "10v", "tp": "tp", "sf": "sf", "sp": "sp", "skt": "skt", "sd": "sd", "rsn": "rsn", "tcw": "tcwv", "cape": "mucape", "buz": "sithick", "lsm": "lsm", "oro": "z"}
_GF_YER = {"msl": ("PRMSL", "mean sea level"), "t2": ("TMP", "2 m above ground"), "td2": ("DPT", "2 m above ground"), "u10": ("UGRD", "10 m above ground"), "v10": ("VGRD", "10 m above ground"),
           "sp": ("PRES", "surface"), "skt": ("TMP", "surface"), "kar": ("SNOD", "surface"), "cape": ("CAPE", "255-0 mb above ground"), "cin": ("CIN", "255-0 mb above ground"),
           "sifir": ("HGT", "0C isotherm"), "sifir_ust": ("HGT", "highest tropospheric freezing level"), "tcw": ("PWAT", "entire atmosphere (considered as a single layer)"), "buz": ("ICEC", "surface"),
           "lsm": ("LAND", "surface"), "oro": ("HGT", "surface"), "pvp": ("PRES", "PV=2e-06 (Km^2/kg/s) surface"), "tp": ("APCP", "surface"), "tp6": ("APCP", "surface"), "cs": ("CSNOW", "surface"), "toprak": ("SOTYP", "surface")}
_YER_KIM = {"msl": ((0, 3, 0), (0, 3, 1)), "t2": ((0, 0, 0),), "td2": ((0, 0, 6),), "u10": ((0, 2, 2),), "v10": ((0, 2, 3),), "sp": ((0, 3, 0),), "skt": ((0, 0, 17), (0, 0, 0)), "kar": ((0, 1, 11),),
            "tp": ((0, 1, 193), (0, 1, 8), (0, 1, 52)), "tp6": ((0, 1, 8),), "cs": ((0, 1, 195),), "toprak": ((2, 3, 0),), "cape": ((0, 7, 6),), "cin": ((0, 7, 7),), "sifir": ((0, 3, 5),), "sifir_ust": ((0, 3, 5),), "pvp": ((0, 3, 0),),
            "lsm": ((2, 0, 0),), "oro": ((0, 3, 4), (0, 3, 5))}
_YUKSEKLIK = {"t2": 2, "td2": 2, "u10": 10, "v10": 10}
TAM = {"buz", "kar", "pvp", "sd", "rsn", "lsm", "oro", "toprak"}                                        # bit haritalı ya da eksik değerli paket: bütün ileti gerekir
# 14° K'e kadar gereken baytın iletiye oranı (12, 120 ve 240. saatte ölçülen en büyük değer + pay); az gelirse ileti bütün istenir
PAY = {"t": .54, "z": .59, "u": .56, "v": .65, "w": .52, "q": .62, "r": .60, "ws": .56, "msl": .50, "t2": .55, "td2": .55, "u10": .50, "v10": .50, "sf": .75, "tp": .52, "tp6": .52, "cs": .90}


class Gec(ValueError):
    """Dosya kesimden sonra yayımlanmış."""


def _ayir(alan: str) -> tuple[str, int | None]:
    if alan[1:] == "010":                                                  # 10 hPa rüzgârı; u10, v10 10 m rüzgârıdır
        return alan[0], 10
    i = next((i for i, c in enumerate(alan) if c.isdigit()), None)
    return (alan, None) if i is None or alan in _EC_YER or alan in _GF_YER else (alan[:i], int(alan[i:].rstrip("s")))


def yayilim(alan: str) -> bool:
    return alan.endswith("s") and (alan == "msls" or alan[-2].isdigit())


# --- adresler ve koşu --------------------------------------------------------------------------------------

def dosya(urun: str, kosu: datetime, adim: int, bolge: str = "N", sapma: bool = False) -> tuple[str, str]:
    """(ileti dosyası, dizin dosyası). GFS'te 0,25° yalnız ayrıntı gereken alanlar içindir; öbürleri aynı koşunun 0,5° dosyasından okunur."""
    g, h = f"{kosu:%Y%m%d}", f"{kosu:%H}"
    if urun in ("ifs", "aifs"):
        u = f"{arsiv.EC}/{g}/{h}z/{'ifs' if urun == 'ifs' else 'aifs-single'}/0p25/oper/{g}{h}0000-{adim}h-oper-fc"
        return u + ".grib2", u + ".index"
    if urun == "ecort":
        u = f"{arsiv.EC}/{g}/{h}z/ifs/0p25/enfo/{g}{h}0000-{240 if adim <= 240 else 360}h-enfo-ep"
        return u + ".grib2", u + ".index"
    if urun == "gfs":
        u = f"{GF}/gfs.{g}/{h}/atmos/gfs.t{h}z.pgrb2.{'0p25' if bolge == 'N' else '0p50'}.f{adim:03d}"
    else:
        u = f"{arsiv.GE}/gefs.{g}/{h}/atmos/pgrb2ap5/{'gespr' if sapma else 'geavg'}.t{h}z.pgrb2a.0p50.f{adim:03d}"
    return u, u + ".idx"


def kosu_sec(urun: str, gun: datetime, kesim: datetime, bitis: float | None = None) -> tuple[datetime, str] | None:
    """Kesimden önce son gereken adımı da yayımlanmış, gün başını (00 UTC) da kapsayan en yeni koşu ve yayın anı."""
    ara, son = KOSU[urun]
    t = gun
    for _ in range(8):
        adim = son
        r = arsiv._get(dosya(urun, t, adim)[0], head=True, bitis=bitis)
        y = net._zaman(r) if r is not None else None
        if y and datetime.fromisoformat(y) <= kesim:
            return t, y
        t -= timedelta(hours=ara)
    return None


# --- ileti başlığı -----------------------------------------------------------------------------------------

def kimlik(b: bytes) -> dict:
    """İletinin kendi söylediği: kosu, saat (dönemin sonu), donem (saat; tek an 0), alan (disiplin, kategori, parametre), yuzey (tür, değer), turev (topluluk türü kodu ya da None)."""
    S = kismi._bolumler(b)
    p, q = S[1][0], S[4][0]
    u = lambda o, n: int.from_bytes(b[q + o - 1:q + o - 1 + n], "big")
    s = u(8, 2)
    if s not in (0, 2, 8, 12):
        raise ValueError(f"ürün şablonu 4.{s}")
    birim = {0: 1 / 60, 1: 1, 10: 3, 11: 6, 12: 12, 2: 24}
    kosu = datetime(int.from_bytes(b[p + 12:p + 14], "big"), *b[p + 14:p + 19], tzinfo=timezone.utc)
    saat, donem = u(19, 4) * birim[u(18, 1)], 0
    if s in (8, 12):
        o = 35 if s == 8 else 37                                          # dönemin bitiş anı
        son = datetime(u(o, 2), *b[q + o + 1:q + o + 6], tzinfo=timezone.utc)
        bas, saat = saat, (son - kosu).total_seconds() / 3600
        donem = saat - bas
    tur, kat = u(23, 1), kismi._isaretli(u(24, 1), 8)
    return {"kosu": kosu, "saat": saat, "donem": donem, "alan": (b[6], u(10, 1), u(11, 1)), "yuzey": (tur, None if u(25, 4) == 0xFFFFFFFF else round(u(25, 4) * 10.0 ** -kat, 9)), "turev": u(35, 1) if s in (2, 12) else None}


def denetle(b: bytes, urun: str, alan: str, kosu: datetime, adim: int) -> None:
    """Başlık istenen ileti değilse ValueError."""
    k = kimlik(b)
    ad, duz = _ayir(alan)
    s = yayilim(alan)
    ad = "msl" if ad == "msls" else ad
    sorun = []
    if k["kosu"] != kosu or abs(k["saat"] - adim) > 1e-6:
        sorun.append(("an", k["kosu"], k["saat"]))
    if duz is not None:
        if k["alan"] != _DUZEYLI[ad] or k["yuzey"] != (100, duz * 100):
            sorun.append(("alan", k["alan"], k["yuzey"]))
    else:
        if ad in _YER_KIM and k["alan"] not in _YER_KIM[ad]:
            sorun.append(("alan", k["alan"]))
        if ad in _YUKSEKLIK and k["yuzey"] != (103, _YUKSEKLIK[ad]):
            sorun.append(("yüzey", k["yuzey"]))
        if ad == "msl" and k["yuzey"][0] != 101:
            sorun.append(("yüzey", k["yuzey"]))
        if ad in ("sp", "skt", "kar", "lsm", "tp6", "cs") and k["yuzey"][0] != 1:
            sorun.append(("yüzey", k["yuzey"]))
        if ad in ("tp", "sf") and adim and k["donem"] != adim or ad in ("tp6", "cs") and k["donem"] != (adim % 6 or 6):
            sorun.append(("dönem", k["donem"]))
    if urun in ("ecort", "geort"):
        if k["turev"] not in ((2, 4) if s else (0, 1)):
            sorun.append(("topluluk türü", k["turev"]))
    elif k["turev"] is not None:
        sorun.append(("topluluk türü", k["turev"]))
    if sorun:
        raise ValueError(f"{urun} {alan} +{adim}: istenen ileti değil {sorun}")


# --- çözme -------------------------------------------------------------------------------------------------

def _kes(a: np.ndarray, lo0: float, d: float, bolge: str) -> np.ndarray:
    """90° K'den başlayan satırlardan bölge; ızgara adımı bölgeninkinin tam katı değilse hata."""
    la, lo = ENLEM[bolge], BOYLAM[bolge]
    j, i = (90 - la) / d, ((lo - lo0) % 360) / d
    if np.abs(j - np.rint(j)).max() > 1e-6 or np.abs(i - np.rint(i)).max() > 1e-6:
        raise ValueError("bölge kaynağın düğümlerinde değil")
    return a[np.rint(j).astype(int)][:, np.rint(i).astype(int) % a.shape[1]]


def bas_coz(b: bytes, bolge: str) -> np.ndarray:
    """İletinin baş bölümünden bölge (float32). `kismi.Kisa`: bayt yetmedi; `kismi.Tam`: baş bölümle okunamayan paket."""
    S = kismi._bolumler(b)
    if b[S[6][0] + 5] != 255:
        raise kismi.Tam("bit haritası")
    ni, nj, la0, lo0, d = kismi._izgara(b, S[3][0])
    p5, p7 = S[5][0], S[7][0]
    if la0 != 90 or int.from_bytes(b[p5 + 5:p5 + 9], "big") != ni * nj:
        raise kismi.Tam("ızgara")
    n = (int(round((90 - GUNEY) / d)) + 1) * ni
    s = int.from_bytes(b[p5 + 9:p5 + 11], "big")
    if s not in (3, 42):
        raise kismi.Tam(f"paketleme 5.{s}")
    x = (kismi._ccsds if s == 42 else kismi._fark)(b, p5, p7, n)
    R, E, D = struct.unpack(">f", b[p5 + 11:p5 + 15])[0], *(kismi._isaretli(int.from_bytes(b[p5 + o:p5 + o + 2], "big"), 16) for o in (15, 17))
    return _kes((x[:n].reshape(-1, ni) * 2.0 ** E + R) * 10.0 ** -D, lo0, d, bolge).astype("float32")


def tam_coz(b: bytes, bolge: str | None) -> np.ndarray:
    """Bütün iletiden eccodes ile bölge (float32), eksik NaN. bolge None: (bütün dizi, enlem0, boylam0, adım)."""
    import eccodes as ec
    h = ec.codes_new_from_message(b)
    try:
        g = lambda k: ec.codes_get(h, k)
        ec.codes_set(h, "missingValue", 1e20)
        v = ec.codes_get_values(h)
        a = np.where(np.abs(v) >= 9e19, np.nan, v).reshape(g("Nj"), g("Ni"))
        la0, lo0, d = g("latitudeOfFirstGridPointInDegrees"), g("longitudeOfFirstGridPointInDegrees"), g("iDirectionIncrementInDegrees")
    finally:
        ec.codes_release(h)
    if la0 != 90:
        raise ValueError("ızgara 90° K'den başlamıyor")
    return a if bolge is None else _kes(a, lo0, d, bolge).astype("float32")


# --- dizin -------------------------------------------------------------------------------------------------

def _dizin(url: str) -> list[str] | None:
    r = arsiv._get(url)
    return None if r is None else r.text.splitlines()


def bul(urun: str, satirlar: list[str], alanlar: set[str], adim: int, son=lambda: 0) -> dict[str, tuple[int, int]]:
    """Dizinden {alan: (başlangıç, uzunluk)}. son: dosyanın boyu (yalnız son satır için sorulur)."""
    out = {}
    if urun in ("ifs", "aifs", "ecort"):
        istek = {}
        for a in alanlar:
            s, y = yayilim(a), a
            ad, duz = _ayir(a)
            ad = "msl" if ad == "msls" else ad
            par = _EC_AD[ad] if duz else "tcw" if ad == "tcw" and urun == "aifs" else _EC_YER.get(ad)
            istek[par, str(duz) if duz else None, ("es" if s else "em") if urun == "ecort" else "fc", str(adim)] = y
        for x in map(json.loads, satirlar):
            a = istek.get((x["param"], x.get("levelist"), x.get("type"), str(x.get("step"))))
            if a and x.get("levtype") in ("sfc", "pl"):
                out[a] = (x["_offset"], x["_length"])
        return out
    L = [x.split(":") for x in satirlar if x]
    istek = {}
    for a in alanlar:
        ad, duz = _ayir(a[:-1] if yayilim(a) else a)
        istek.setdefault((_GF_AD[ad], f"{duz} mb") if duz else _GF_YER[ad], []).append(a)
    for i, x in enumerate(L):
        for a in istek.get((x[3], x[4]), ()):
            z = x[5]
            if a in ("tp", "tp6", "cs"):
                if " acc " not in z and " ave " not in z:                  # CSNOW'un anlık kaydı istenmez
                    continue
                bas = int(z.split("-")[0])
                if a == "tp" and bas or a != "tp" and "day" in z or a != "tp" and bas != (adim - 1) // 6 * 6:
                    continue
            if a not in out:
                out[a] = (int(x[1]), (int(L[i + 1][1]) if i + 1 < len(L) else son()) - int(x[1]))
    return out


# --- indirme (alt süreçlerde) ------------------------------------------------------------------------------

def yol(urun: str, kosu: datetime, alan: str, adim: int, bolge: str) -> Path:
    return SAK / f"{urun}_{kosu:%Y%m%d%H}" / f"{alan}.{adim}.{bolge}.npy"


def basla() -> None:
    """Araçların istekleri tanıtıcı bilgi taşımaz."""
    net._UA = "python-httpx"
    arsiv._client = None


def ileti(url: str, off: int, n: int, kesim: datetime, sayac: dict) -> bytes:
    r = arsiv._get(url, (off, off + n))
    sayac["istek"] += 1
    if r is None:
        raise ValueError("inmedi")
    sayac["bayt"] += len(r.content)
    y = net._zaman(r)
    if y is None or datetime.fromisoformat(y) > kesim:
        raise Gec(f"yayın anı {y}")
    return r.content


def _bir(gorev, kesim: datetime, sayac: dict) -> None:
    urun, kosu, adim, bolge, url, alan, off, n = gorev
    ad = "msl" if alan == "msls" else _ayir(alan)[0]
    pay = 1 if ad in TAM or urun == "geort" or urun == "gfs" and bolge == "S" else PAY.get(ad, .62)      # 0,5° dosyalarda bütün ileti ucuzdur
    v = None
    if pay < 1:
        b = ileti(url, off, min(n, int(n * pay) + 600), kesim, sayac)
        denetle(b, urun, alan, kosu, adim)
        try:
            v = bas_coz(b, bolge)
        except kismi.Kisa:
            sayac["kisa"] += 1
        except kismi.Tam:
            sayac["tam"] += 1
    if v is None:
        b = ileti(url, off, n, kesim, sayac)
        denetle(b, urun, alan, kosu, adim)
        v = tam_coz(b, bolge)
    p = yol(urun, kosu, alan, adim, bolge)
    y = p.with_name(f".{p.name}.{os.getpid()}.npy")
    np.save(y, v)
    os.replace(y, p)


def _dosya_isle(gorevler: list, kesim: datetime) -> tuple[dict, list]:
    """gorevler: [(ürün, koşu, adım, bölge, sapma, alanlar)] → (sayaç, [(ürün, alan, adım, neden)])."""
    t0, sayac, eksik = time.time(), {"istek": 0, "bayt": 0, "kisa": 0, "tam": 0}, []
    with ThreadPoolExecutor(arsiv.THREADS) as ex:
        IX = sorted({dosya(*g[:5])[1] for g in gorevler})                  # ECMWF ortalamasında birçok adım aynı dizindedir
        IX = dict(zip(IX, ex.map(_dizin, IX)))
        sayac["istek"] += len(IX)
        sayac["bayt"] += sum(len(x) + 1 for L in IX.values() for x in L or ())

        def dizin(g):
            urun, kosu, adim, bolge, sapma, alanlar = g
            url, ix = dosya(urun, kosu, adim, bolge, sapma)
            L = IX[ix]
            if L is None:
                return [], [(urun, a, adim, "dizin yok") for a in alanlar]

            def boy():
                r = arsiv._get(url, head=True)
                sayac["istek"] += 1
                return int(r.headers["content-length"])
            B = bul(urun, L, set(alanlar), adim, boy)
            return [(urun, kosu, adim, bolge, url, a, *B[a]) for a in B], [(urun, a, adim, "kaynakta yok") for a in alanlar if a not in B]
        J = []
        for a, b in ex.map(dizin, gorevler):
            J += a
            eksik += b
        def tek(j):
            y = dict.fromkeys(("istek", "bayt", "kisa", "tam"), 0)
            try:
                _bir(j, kesim, y)
            except Exception as e:  # noqa: BLE001  okunamayan alan eksik sayılır ve nedeni yazılır
                return y, (j[0], j[5], j[2], f"{type(e).__name__}: {e}")
            return y, None
        for y, x in ex.map(tek, J):
            eksik += [x] if x else []
            for k in y:
                sayac[k] += y[k]
    sayac["sn"] = time.time() - t0
    return sayac, eksik


def indir(urun: str, kosu: datetime, kesim: datetime, istek: dict[tuple[str, str], list[int]], ex, surec: int = 4) -> tuple[dict, list]:
    """istek: {(alan, bölge): adımlar}. Diskte olmayanları indirir → (sayaç, eksikler)."""
    D = {}
    for (a, b), adimlar in istek.items():
        for s in adimlar:
            if not yol(urun, kosu, a, s, b).exists():
                D.setdefault((s, b, urun == "geort" and yayilim(a)), []).append(a)
    (SAK / f"{urun}_{kosu:%Y%m%d%H}").mkdir(parents=True, exist_ok=True)
    t0, G = time.time(), sorted((urun, kosu, s, b, y, tuple(sorted(L))) for (s, b, y), L in D.items())
    if urun == "ecort":                                                    # bütün adımlar tek dizinde
        G = sorted(G, key=lambda g: (g[2] > 240, g[2]))
    n = max(1, min(surec if urun == "ecort" else 4 * surec, len(G)))
    top, eksik = {"istek": 0, "bayt": 0, "kisa": 0, "tam": 0, "sn": 0.0}, []
    for s, e in ex.map(_dosya_isle, [G[i::n] for i in range(n)] if G else [], [kesim] * n):
        for k in ("istek", "bayt", "kisa", "tam"):
            top[k] += s[k]
        eksik += e
    top["sn"] = round(time.time() - t0, 1)
    return top, eksik


def al(urun: str, kosu: datetime, alan: str, adim: int, bolge: str) -> np.ndarray | None:
    """Saklanan dizi (iletinin birimi); "S" yoksa "N"in 0,5° düğümleri. Yoksa None."""
    for b in (bolge, "N") if bolge == "S" else (bolge,):
        try:
            a = np.load(yol(urun, kosu, alan, adim, b))
            return a if b == bolge else a[::2, ::2]
        except (OSError, ValueError, EOFError):
            continue
    return None
