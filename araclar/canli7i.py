"""7I/B canlı girdileri: bir analiz gününün (D, 00 UTC) motor girdilerini `.cache/7i_ufuk/canli/D/` altına indirir. Elle çalışır, kaldığı yerden sürer; bitmiş dosya yeniden inmez.

  python -m araclar.canli7i indir GÜN [parça ...]     parça: ec46 gefs ec durum gercek (verilmezse hepsi)
  python -m araclar.canli7i yayin GÜN                 inmiş GEFS koşularının yayın anlarını bütün üyelerden yeniden okur; alanlara dokunmaz
  python -m araclar.canli7i ozet GÜN
  python -m araclar.canli7i dogrula GÜN               rastgele GEFS/IFS/AIFS iletileri bütün inip eccodes ile çözülür, saklananla karşılaştırılır

  gefs_YYYYAAGG.npz   D, D−1, D−2, D−3 koşuları (00 UTC): z500 (m), t850 (°C), msl (hPa), u250 (m/s), yagis (mm, D+d 00 UTC'de biten 24 saat, kutu ortalaması) [31, 35, 25, 89]; d koşuya göredir
  gefs1_D.npz         D koşusu, 1° (`harita_senaryo.LA/LO`): z500, t850, msl [31, 35, 71, 166]; 20° K'nin güneyi eksiktir
  ifs.npz, aifs.npz   1°: z500, t850, msl [üye, gün, 71, 166]; `gun` geçerlilik günleri (00 UTC)
  durum.npz           D−7 … D−1 günlük durumu, `durum7i` tanımıyla; sst ve kar yalnız ERA5T'nin D sabahı yetişmiş son gününde
  ec46.npz            ECMWF 46 günlük tahminin haftalık sapmaları (D sabahında yayımlanmış son koşu)
  gercek.npz          olmuş günlerin ERA5/ERA5T 00 UTC alanları, `b` düğümlerinde; yalnız gösterim ve sınama içindir, öğrenmeye girmez

Bütün alanlar int16'dır (`oku` açar). `bilgi` (JSON): koşu, yayın anları, ölçüm. GEFS `sabah_son_gun`: D günü 12 UTC'de yayımlanmış son vade; D koşusunda 16'dır, 35 günün tamamı ertesi gün 03 UTC'de çıkar.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from havadrm.analysis import fizik7g as f
from havadrm.sources import arsiv, ek7g, ek7i

ONB = Path(__file__).resolve().parents[1] / ".cache"
KOK = ONB / "7i_ufuk" / "canli"
UTC = timezone.utc
# IFS ve AIFS koşuları: iki eski günde 7G'nin o sabah kullandıkları
KOSU = {"2026-12-29": {"ifs": "2026122900", "aifs": "2026122900"}, "2026-12-27": {"ifs": "2026122700", "aifs": "2026122700"}, "2026-11-26": {"ifs": "2026112512", "aifs": "2026112518"}}
CARPAN = {"z500": 1, "t850": 100, "msl": 50, "u250": 100, "yagis": 100, "t2m": 100, "msl_p": 100, "t2m_p": 100, "yagis_p": 100}
GERI = 4                                                                  # GEFS koşusu: D … D−3; D'nin 35 günü ertesi sabah tamamlanır, dördüncü koşu onun yerini tutar


def paketle(x: np.ndarray, ad: str, sapma: bool = False) -> np.ndarray:
    y = np.rint((x - 1000 if ad == "msl" and not sapma else x) * CARPAN[ad])
    return np.where(np.isfinite(y), np.clip(y, -32767, 32767), -32768).astype("i2")


def oku(p) -> dict:
    """Bu klasörün dosyaları → {alan: float32, "bilgi": sözlük, öbürleri olduğu gibi}. `durum.npz` için `durum7i.oku` da aynı sonucu verir."""
    with np.load(p, allow_pickle=False) as z:
        b = json.loads(str(z["bilgi"]))
        out = {}
        for a in z.files:
            x = z[a]
            if a in CARPAN and x.dtype == np.int16:
                y = x.astype("f4") / CARPAN[a]
                y[x == -32768] = np.nan
                x = y + 1000 if a == "msl" and not b.get("sapma") else y
            out[a] = x
    return out | {"bilgi": b}


def yaz(p: Path, bilgi: dict, X: dict, sapma: bool = False) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    g = p.with_name(f"yarim_{os.getpid()}_{p.stem}")
    with open(g, "wb") as h:
        np.savez_compressed(h, **{a: paketle(x, a, sapma) if a in CARPAN else x for a, x in X.items()}, bilgi=json.dumps(bilgi | ({"sapma": True} if sapma else {}), ensure_ascii=False))
    os.replace(g, p)


def _havuz():
    return ProcessPoolExecutor(2, mp_context=get_context("spawn"))


# --- GEFS ------------------------------------------------------------------------------------------------

def _onbellekten(run: datetime) -> dict[str, np.ndarray]:
    """7F (dünya 2,5°) ve 7G (sektör) klasörlerinde duran bütün alanlar, `b` ızgarasında ham birim; bütün üyeleri ve 35 günü tam olan alınır."""
    out = {}
    j, i = np.rint((90 - f.LA) / 2.5).astype(int), np.rint((f.LO % 360) / 2.5).astype(int)
    for p, L in ((ONB / "7f" / f"gefs_{run:%Y%m%d%H}.npz", ("z500", "t850", "msl")), (ONB / "7g" / "canli" / f"gefs_{run:%Y%m%d%H}.npz", ("u250",))):
        if p.exists():
            with np.load(p) as z:
                for a in L:
                    x = z[a][:, 1:]
                    x = x[:, :, j][..., i] if x.shape[-1] == 144 else x
                    if x.shape == (31, 35, 25, 89) and np.isfinite(x).all():
                        out[a] = x - 273.15 if a == "t850" else x / 100 if a == "msl" else x
    return out


def gefs(gun: str, geri: int) -> None:
    D = datetime.fromisoformat(gun).replace(tzinfo=UTC)
    run = D - timedelta(days=geri)
    p, p1 = KOK / gun / f"gefs_{run:%Y%m%d}.npz", KOK / gun / "gefs1_D.npz"
    ince = geri == 0
    yayin = None
    if p.exists() and (not ince or p1.exists()):
        with np.load(p) as z:
            son = json.loads(str(z["bilgi"]))["son_gun"]
        yayin = ek7i.gefs_yayin(run) if son < 35 else None
        if yayin is None or max([d for d, y in zip(ek7i.GUN, yayin) if y], default=0) <= son:
            return                                                        # yarım yayımlanmış koşu, yeni vadeleri çıkınca yeniden iner
    esik = f"{D + timedelta(hours=12):%Y-%m-%dT%H:%MZ}"
    es = next((q for q in KOK.glob(f"*/gefs_{run:%Y%m%d}.npz") if q != p), None)
    if es and not ince:                                                   # aynı koşu başka günün klasöründe
        X = oku(es)
        b = X.pop("bilgi")
        if b["son_gun"] == 35:
            yaz(p, b | {"gun": gun, "sabah_son_gun": max([d for d, y in zip(ek7i.GUN, b["yayin"]) if y and y <= esik], default=0)}, X)
            return
    X = {} if ince else _onbellekten(run)
    yayin = yayin or ek7i.gefs_yayin(run)
    var = [d for d, y in zip(ek7i.GUN, yayin) if y]
    alan = tuple(a for a in (*ek7i.ALAN, "yagis") if a not in X)
    t0 = time.time()
    with _havuz() as ex:
        Y, o = ek7i.gefs(run, ex, alan, ince, var)
    X |= Y
    b = {"gun": gun, "kosu": f"{run:%Y-%m-%dT%H:%MZ}", "uye": list(ek7i.UYE), "d": list(ek7i.GUN), "gecerli": [f"{run + timedelta(days=d):%Y-%m-%d}" for d in ek7i.GUN], "yayin": yayin, "son_gun": max(var, default=0),
         "sabah_son_gun": max([d for d, y in zip(ek7i.GUN, yayin) if y and y <= esik], default=0), "olcum": o | {"sn": round(time.time() - t0, 1), "onbellekten": [a for a in ek7i.ALAN if a not in alan]}}
    ic = [v - 1 for v in var]
    b["eksik_alan_gun"] = {a: int((~np.isfinite(x[:, ic][..., :66, :] if a.startswith("h_") else x[:, ic]).all((-2, -1))).sum()) for a, x in X.items()}
    if ince:
        yaz(p1, b, {a[2:]: X.pop(a) for a in list(X) if a.startswith("h_")})
    yaz(p, b, X)
    print(p.name, json.dumps(b["olcum"]), "eksik", b["eksik_alan_gun"], "son gün", b["son_gun"], "sabah", b["sabah_son_gun"], flush=True)


def yayin(gun: str) -> dict:
    """`bilgi.yayin` ve `sabah_son_gun` yenilenir (`ek7i.gefs_yayin`: vadenin son yazılan üyesi). İnmemiş vadeler None kalır, sayısal alanlar bayt bayt aynıdır. → {koşu: değişen vadeler {d: [eski, yeni]}}"""
    esik, out = f"{gun}T12:00Z", {}
    for p in sorted((KOK / gun).glob("gefs_*.npz")):
        for q in [p] + ([KOK / gun / "gefs1_D.npz"] if p.stem[5:] == gun.replace("-", "") else []):
            with np.load(q, allow_pickle=False) as z:
                X = {a: z[a] for a in z.files}
            b = json.loads(str(X.pop("bilgi")))
            if q == p:
                Y = ek7i.gefs_yayin(datetime.fromisoformat(f"{b['kosu'][:10]}T{b['kosu'][11:13]}:00+00:00"), range(1, b["son_gun"] + 1))
            out[q.stem] = {d: [x, y] for d, x, y in zip(ek7i.GUN, b["yayin"], Y) if x != y}
            b |= {"yayin": Y, "sabah_son_gun": max([d for d, y in zip(ek7i.GUN, Y) if y and y <= esik], default=0)}
            g = q.with_name(f"yarim_{os.getpid()}_{q.stem}")
            with open(g, "wb") as h:
                np.savez_compressed(h, **X, bilgi=json.dumps(b, ensure_ascii=False))
            os.replace(g, q)
    return out


# --- ECMWF -----------------------------------------------------------------------------------------------

def ecmwf(gun: str, ad: str) -> None:
    p = KOK / gun / f"{ad}.npz"
    if p.exists():
        return
    run = datetime.strptime(KOSU[gun][ad], "%Y%m%d%H").replace(tzinfo=UTC)
    A, G = ek7g.adimlar(ad, run)
    with _havuz() as ex:
        D, o = ek7g.indir(ad, run, {s: dict.fromkeys(("z500", "t850", "msl"), "harita") for s in A}, ex, sakla=False)
    X = ek7g.birim(ek7g.dizi(ad, run, D, ("z500", "t850", "msl"), "harita"))
    r = arsiv._get(ek7g.adres(ad, run, A[-1])[0] + ".index", head=True)
    from email.utils import parsedate_to_datetime
    b = {"gun": gun, "kosu": f"{run:%Y-%m-%dT%H:%MZ}", "yayin": parsedate_to_datetime(r.headers["last-modified"]).strftime("%Y-%m-%dT%H:%MZ") if r is not None else None, "uye": list(ek7g.KOSU[ad][1]),
         "olcum": o, "eksik_alan_gun": {a: int((~np.isfinite(x[..., :66, :]).all((-2, -1))).sum()) for a, x in X.items()}}
    yaz(p, b, X | {"gecerli": np.array(G)})
    print(p, json.dumps(b["olcum"]), "eksik", b["eksik_alan_gun"], flush=True)


# --- durum -----------------------------------------------------------------------------------------------

LA05, LO05, LA025, LO025 = 90 - .5 * np.arange(361), .5 * np.arange(720), 90 - .25 * np.arange(721), .25 * np.arange(1440)
_ARCO = {"z500": ("geopotential", 500), "z50": ("geopotential", 50), "t850": ("temperature", 850), "msl": ("mean_sea_level_pressure", None), "u250": ("u_component_of_wind", 250), "u50": ("u_component_of_wind", 50),
         "sst": ("sea_surface_temperature", None), "kar": ("snow_depth", None)}


def era_an(ad: str, an: datetime) -> np.ndarray | None:
    x = ek7i.arco(_ARCO[ad][0], an, _ARCO[ad][1])
    return None if x is None else x / ek7g.G if ad[0] == "z" else x - 273.15 if ad in ("t850", "sst") else x / 100 if ad == "msl" else x


def _gunluk(al, ad: str, G: list[date], la, lo, ex) -> dict:
    """Günlerin 00–24 UTC ortalaması (altı saatte bir, yamuk kuralı), `durum7i.durum` girdisi olarak indirgenir; bir an eksikse gün NaN."""
    from havadrm.analysis import durum7i as du
    an = sorted({datetime(g.year, g.month, g.day, tzinfo=UTC) + timedelta(hours=6 * k) for g in G for k in range(5)})
    V = dict(zip(an, ex.map(lambda t: al(ad, t), an)))
    out = []
    for g in G:
        t0 = datetime(g.year, g.month, g.day, tzinfo=UTC)
        L = [V[t0 + timedelta(hours=6 * k)] for k in range(5)]
        out.append(du.gun_ort(np.stack(L)) if all(x is not None for x in L) else np.full((len(la), len(lo)), np.nan, "f4"))
    return du.durum({ad: (np.stack(out), la, lo)})


def durum(gun: str, kaynak: str = "gfs") -> None:
    """D−7 … D−1: hava alanları GFS çözümlemesinden (yağış dört koşunun 0–6 saatlik tahmini), sst ve kar ERA5T'nin D sabahında bilinen son tam gününden (D−7). kaynak "era": aynı günler ERA5T'den, yalnız farkı ölçmek için."""
    from havadrm.analysis import durum7i as du
    p = KOK / gun / ("durum.npz" if kaynak == "gfs" else "durum_era.npz")
    if p.exists():
        return
    D = date.fromisoformat(gun)
    G, t0, X = du.bilinen(D), time.time(), {}
    with ThreadPoolExecutor(6) as ex:
        for a in ("z500", "z50", "t850", "msl", "u250", "u50"):
            X |= _gunluk(*((lambda ad, t: ek7i.gfs_ileti(t, ad)), a, G, LA05, LO05, ex) if kaynak == "gfs" else (era_an, a, G, LA025, LO025, ex))
        if kaynak == "gfs":
            an = [datetime(g.year, g.month, g.day, 6 * k, tzinfo=UTC) for g in G for k in range(4)]
            T = [x if x is not None else np.full((361, 720), np.nan, "f4") for x in ex.map(lambda t: ek7i.gfs_ileti(t, "tp"), an)]
            X |= du.durum({"tp": (np.stack(T).reshape(7, 4, 361, 720).sum(1), LA05, LO05)})
            E = [g for g in G if g <= D - timedelta(days=7)]
            Y = {}
            for a in ("sst", "kar"):
                Y |= _gunluk(era_an, a, E, LA025, LO025, ex)
            for a, x in Y.items():
                X[a] = np.concatenate([x, np.full((7 - len(E), *x.shape[1:]), np.nan, "f4")])
                X[a + "_son"] = x[-1]
    X["gun"] = np.array([str(g) for g in G])
    b = {"gun": gun, "kaynak": {"hava": "GFS çözümlemesi 0,5°" if kaynak == "gfs" else "ERA5T", "tp": "GFS 0–6 saat, dört koşu", "sst": "ERA5T", "kar": "ERA5T"}, "son_deniz_kar": str(D - timedelta(days=7)), "sn": round(time.time() - t0, 1)}
    g = p.with_name(f"yarim_{os.getpid()}")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(g, "wb") as h:
        np.savez_compressed(h, **{a: du.paketle(a, x) for a, x in X.items()}, bilgi=json.dumps(b, ensure_ascii=False))
    os.replace(g, p)
    print(p, {a: (x.shape, int(np.isfinite(x).sum())) for a, x in X.items() if a != "gun"}, b["sn"], "sn", flush=True)


# --- EC46 ve gerçekleşen ------------------------------------------------------------------------------------

def ec46(gun: str) -> None:
    p = KOK / gun / "ec46.npz"
    if not p.exists():
        X = ek7i.ec46(date.fromisoformat(gun))
        b = {"gun": gun, "kosu": X.pop("kosu"), "yayin": X.pop("yayin"), "birim": {"msl": "hPa", "t2m": "°C", "yagis": "mm/hafta", "_p": "sapması sıfırdan büyük üye payı, %"}, "hafta": "pazartesi 00 UTC'de başlayan yedi gün", "kaynak": "Open-Meteo açık arşivi, ecmwf_ec46_weekly"}
        yaz(p, b, X, sapma=True)
        print(p, b["kosu"], b["yayin"], list(X["hafta"]), flush=True)


def gercek(gun: str, son: str | None = None) -> None:
    """D … son (verilmezse deponun son günü) 00 UTC; düğümün kendi 0,25° değeri."""
    p = KOK / gun / "gercek.npz"
    if p.exists():
        return
    D = datetime.fromisoformat(gun).replace(tzinfo=UTC)
    son = son or json.loads(arsiv._get(ek7i.ARCO + "/.zattrs").text)["valid_time_stop_era5t"]
    G = [D + timedelta(days=k) for k in range(36) if f"{D + timedelta(days=k):%Y-%m-%d}" <= son]
    j, i = np.rint((90 - f.LA) / .25).astype(int), np.rint((f.LO % 360) / .25).astype(int)
    with ThreadPoolExecutor(6) as ex:
        X = {a: np.stack([np.full((25, 89), np.nan) if x is None else x[np.ix_(j, i)] for x in ex.map(lambda t: era_an(a, t), G)]) for a in ("z500", "t850", "msl")} if G else {}
    if G:
        yaz(p, {"gun": gun, "kaynak": "ERA5/ERA5T (ARCO), 00 UTC", "son": son, "eksik": {a: int((~np.isfinite(x)).any((1, 2)).sum()) for a, x in X.items()}}, X | {"gecerli": np.array([f"{t:%Y-%m-%d}" for t in G])})
        print(p, len(G), "gün, son", son, flush=True)


# --- denetim ---------------------------------------------------------------------------------------------

def dogrula(gun: str, adet: int = 40, tohum: int = 3) -> dict:
    """Rastgele ileti bütün iner, eccodes çözer; saklanan değerle en büyük fark. Paketlemenin yarısı kadar fark beklenir."""
    import eccodes as ec
    r, k, out = np.random.default_rng(tohum), KOK / gun, {}
    from havadrm.analysis import harita_senaryo as hs
    for p in [*sorted(k.glob("gefs_*.npz")), k / "gefs1_D.npz", k / "ifs.npz", k / "aifs.npz"]:
        if not p.exists():
            continue
        X = oku(p)
        b, ad = X["bilgi"], "gefs" if p.name.startswith("gefs") else p.stem
        run = datetime.strptime(b["kosu"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)
        LA, LO = (f.LA, f.LO) if p.name.startswith("gefs_") else (hs.LA[:66], hs.LO)
        for a in [a for a in ("z500", "t850", "msl", "u250", "yagis") if a in X]:
            for _ in range(max(1, adet // 20)):
                mi = int(r.integers(X[a].shape[0]))
                s = 24 * int(r.integers(1, b["son_gun"] + 1)) if ad == "gefs" else int(r.choice(ek7g.adimlar(ad, run)[0]))
                di, top = s // 24 - 1 if ad == "gefs" else ek7g.adimlar(ad, run)[0].index(s), 0
                for s1 in range(s - 18, s + 1, 6) if a == "yagis" else (s,):
                    url = ek7g.adres(ad, run, s1, b["uye"][mi])[0]
                    if ad == "gefs":
                        L = [x.split(":") for x in arsiv._get(url + ".idx").text.splitlines()]
                        n = next(n for n, x in enumerate(L) if ((x[3], x[4]) == ek7g._GE.get(a)) or a == "yagis" and x[3] == "APCP" and x[5].startswith(f"{s1 - 6}-{s1} "))
                        o = (int(L[n][1]), int(L[n + 1][1]) if n + 1 < len(L) else int(arsiv._get(url, head=True).headers["content-length"]))
                    else:
                        url = ek7g.adres(ad, run, s1)[1 if ad == "aifs" and b["uye"][mi] == 0 else 0]
                        q = next(y for y in map(json.loads, arsiv._get(url + ".index").text.splitlines()) if (y["param"], y.get("levelist")) == (ek7g._AI if ad == "aifs" else ek7g._EC)[a] and int(y.get("number", 0)) == b["uye"][mi])
                        o, url = (q["_offset"], q["_offset"] + q["_length"]), url + ".grib2"
                    h = ec.codes_new_from_message(arsiv._get(url, o).content)
                    g = lambda x: ec.codes_get(h, x)
                    assert (g("dataDate"), g("dataTime") // 100, g("endStep"), g("number") if b["uye"][mi] else 0) == (int(f"{run:%Y%m%d}"), run.hour, s1, b["uye"][mi]), "başlık"
                    v, ni, d0, lo0 = ec.codes_get_values(h).reshape(g("Nj"), g("Ni")), g("Ni"), g("iDirectionIncrementInDegrees"), g("longitudeOfFirstGridPointInDegrees")
                    ec.codes_release(h)
                    al = lambda A, O: v[np.ix_(np.rint((90 - np.asarray(A)) / d0).astype(int), np.rint(((np.asarray(O) - lo0) % 360) / d0).astype(int) % ni)]
                    if a == "yagis":
                        w = np.cos(np.radians(LA[:, None] + np.array(ek7i.KUTU)))
                        top = top + sum((w[:, y] / w.sum(1))[:, None] * np.mean([al(LA + dy, LO + dx) for dx in ek7i.KUTU], 0) for y, dy in enumerate(ek7i.KUTU))
                    else:
                        top = al(LA, LO) / (ek7g.G if ad == "aifs" and a == "z500" else 1)
                y = top - 273.15 if a == "t850" else top / 100 if a == "msl" else top
                x = X[a][mi, di][:len(LA)]
                z = out.setdefault(f"{p.stem}/{a}", [0, 0.0])
                z[0], z[1] = z[0] + x.size, max(z[1], round(float(np.abs(x - y).max()), 4))
    return out


def ozet(gun: str) -> dict:
    out = {}
    for p in sorted((KOK / gun).glob("*.npz")):
        with np.load(p) as z:
            b = json.loads(str(z["bilgi"]))
            out[p.name] = {"bayt": p.stat().st_size, "kosu": b.get("kosu"), "son_gun": b.get("son_gun"), "sabah_son_gun": b.get("sabah_son_gun"), "eksik": b.get("eksik_alan_gun"), "olcum": b.get("olcum"), "dizi": {a: list(z[a].shape) for a in z.files if a != "bilgi"}}
    return out


PARCA = {"ec46": lambda g: ec46(g), "gefs": lambda g: [gefs(g, k) for k in range(GERI)], "ec": lambda g: [ecmwf(g, a) for a in ("ifs", "aifs")], "durum": lambda g: durum(g), "gercek": lambda g: gercek(g)}

if __name__ == "__main__":
    is_, gun, *ek = sys.argv[1:]
    if is_ == "indir":
        for k in ek or PARCA:
            PARCA[k](gun)
    else:
        print(json.dumps({"ozet": ozet, "dogrula": dogrula, "yayin": yayin}[is_](gun), ensure_ascii=False, indent=1))
