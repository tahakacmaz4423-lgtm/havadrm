"""7I/B canlı girdileri: bir analiz gününün (D, 00 UTC) `.cache/7i_ufuk/canli/D/` dosyalarının biçimi, durum günleri, ECMWF 46 gün ve denetim. Üye alanlarını `havadrm.sabah35.indir` indirir.

  python -m araclar.canli7i indir GÜN [parça ...]     parça: ec46 durum gercek (verilmezse hepsi); bitmiş dosya yeniden inmez
  python -m araclar.canli7i ozet GÜN
  python -m araclar.canli7i dogrula GÜN               rastgele GEFS/IFS/AIFS iletileri bütün inip eccodes ile çözülür, saklananla karşılaştırılır

  gefs_YYYYAAGG.npz   D, D−1, D−2, D−3 koşuları (00 UTC): z500 (m), t850 (°C), msl (hPa), u250 (m/s), yagis (mm, D+d 00 UTC'de biten 24 saat, kutu ortalaması) [31, 35, 25, 89]; d koşuya göredir
  gefs1_D.npz         D koşusu, 1° (`harita_senaryo.LA/LO`): z500, t850, msl [31, 35, 71, 166]; 20° K'nin güneyi eksiktir
  ifs.npz, aifs.npz   1°: z500, t850, msl [üye, gün, 71, 166]; `gun` geçerlilik günleri (00 UTC)
  durum.npz           D−7 … D−1 günlük durumu, `durum7i` tanımıyla; sst ve kar yalnız ERA5T'nin D sabahı yetişmiş son gününde
  ec46.npz            ECMWF 46 günlük tahminin haftalık sapmaları (D sabahında yayımlanmış son koşu)
  gercek.npz          olmuş günlerin ERA5/ERA5T 00 UTC alanları, `b` düğümlerinde; yalnız gösterim ve sınama içindir, öğrenmeye girmez

Bütün alanlar int16'dır (`oku` açar). `bilgi` (JSON): koşu, yayın anları, ölçüm. GEFS `sabah_son_gun`: kesimde bütün üyeleriyle yayımlanmış son vade; 35 günün tamamı ertesi gün 03 UTC'de çıkar. `ilk_yagis`: yağışı istenen ilk gün (eski koşularda yakın günlerin yağışı inmez).
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from havadrm.analysis import fizik7g as f
from havadrm.sources import arsiv, ek7g, ek7i

ONB = Path(__file__).resolve().parents[1] / ".cache"
KOK = ONB / "7i_ufuk" / "canli"
UTC = timezone.utc
CARPAN = {"z500": 1, "t850": 100, "msl": 50, "u250": 100, "yagis": 100, "t2m": 100, "msl_p": 100, "t2m_p": 100, "yagis_p": 100}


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


# --- durum -----------------------------------------------------------------------------------------------

DENIZ_GERI = 3                                                            # gün: deniz sıcaklığı normali bu sürede en çok ~0,2 °C kayar
LA05, LO05, LA025, LO025 = 90 - .5 * np.arange(361), .5 * np.arange(720), 90 - .25 * np.arange(721), .25 * np.arange(1440)
_ARCO = {"z500": ("geopotential", 500), "z50": ("geopotential", 50), "t850": ("temperature", 850), "msl": ("mean_sea_level_pressure", None), "u250": ("u_component_of_wind", 250), "u50": ("u_component_of_wind", 50),
         "sst": ("sea_surface_temperature", None), "kar": ("snow_depth", None)}


def era_an(ad: str, an: datetime, kesim: datetime | None = None) -> np.ndarray | None:
    x = ek7i.arco(_ARCO[ad][0], an, _ARCO[ad][1], kesim)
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


def durum(gun: str, kaynak: str = "gfs", kesim: datetime | None = None) -> None:
    """D−7 … D−1: hava alanları GFS çözümlemesinden (yağış dört koşunun 0–6 saatlik tahmini), sst ve kar ERA5T'nin D sabahında bilinen son tam gününden (D−7). kaynak "era": aynı günler ERA5T'den, yalnız farkı ölçmek için.
    ERA5T gecikmişse D−7'den en çok `DENIZ_GERI` gün eski sst ve kar D−7 satırına konur; ölçümün gerçek günü `bilgi.son_deniz_kar`dadır (hiç yoksa None).

    kesim verilirse sonra yayımlanmış dosya okunmaz; bir anı bile eksik gün NaN kalır ve `bilgi.eksik`te sayılır."""
    from havadrm.analysis import durum7i as du
    p = KOK / gun / ("durum.npz" if kaynak == "gfs" else "durum_era.npz")
    if p.exists():
        return
    D = date.fromisoformat(gun)
    G, t0, X, deniz = du.bilinen(D), time.time(), {}, str(D - timedelta(days=7))
    era = lambda ad, t: era_an(ad, t, kesim)
    with ThreadPoolExecutor(6) as ex:
        for a in ("z500", "z50", "t850", "msl", "u250", "u50"):
            X |= _gunluk(*((lambda ad, t: ek7i.gfs_ileti(t, ad, kesim)), a, G, LA05, LO05, ex) if kaynak == "gfs" else (era, a, G, LA025, LO025, ex))
        if kaynak == "gfs":
            an = [datetime(g.year, g.month, g.day, 6 * k, tzinfo=UTC) for g in G for k in range(4)]
            T = [x if x is not None else np.full((361, 720), np.nan, "f4") for x in ex.map(lambda t: ek7i.gfs_ileti(t, "tp", kesim), an)]
            X |= du.durum({"tp": (np.stack(T).reshape(7, 4, 361, 720).sum(1), LA05, LO05)})
            for deniz in (D - timedelta(days=7 + k) for k in range(DENIZ_GERI + 1)):
                Y = _gunluk(era, "sst", [deniz], LA025, LO025, ex)
                if np.isfinite(Y["sst"]).any():
                    break
            Y |= _gunluk(era, "kar", [deniz], LA025, LO025, ex)
            deniz = str(deniz) if np.isfinite(Y["sst"]).any() else None
            for a, x in Y.items():
                X[a] = np.concatenate([x, np.full((6, *x.shape[1:]), np.nan, "f4")])
                X[a + "_son"] = x[-1]
    X["gun"] = np.array([str(g) for g in G])
    b = {"gun": gun, "kaynak": {"hava": "GFS çözümlemesi 0,5°" if kaynak == "gfs" else "ERA5T", "tp": "GFS 0–6 saat, dört koşu", "sst": "ERA5T", "kar": "ERA5T"}, "son_deniz_kar": deniz, "sn": round(time.time() - t0, 1)}
    if bos := {a: int((~np.isfinite(x.reshape(7, -1)).any(1)).sum()) for a, x in X.items() if a in ("z500", "z50", "t850", "msl", "u250", "u50_60", "tp") and not np.isfinite(x.reshape(7, -1)).any(1).all()}:
        b["eksik"] = bos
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
                s = 24 * int(r.integers((b.get("ilk_yagis") or 1) if a == "yagis" else 1, b["son_gun"] + 1)) if ad == "gefs" else int(r.choice(ek7g.adimlar(ad, run)[0]))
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


PARCA = {"ec46": lambda g: ec46(g), "durum": lambda g: durum(g), "gercek": lambda g: gercek(g)}

if __name__ == "__main__":
    is_, gun, *ek = sys.argv[1:]
    if is_ == "indir":
        for k in ek or PARCA:
            PARCA[k](gun)
    else:
        print(json.dumps({"ozet": ozet, "dogrula": dogrula}[is_](gun), ensure_ascii=False, indent=1))
