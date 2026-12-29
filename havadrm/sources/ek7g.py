"""7G'nin ek alanları: GEFS, ECMWF IFS ve ECMWF AIFS üyelerinin 2,5° sektör alanları, ham açık arşivlerden bayt aralığıyla; GEM'in yalnız beş noktası. Kapalı deneysel motor dışında kimse çağırmaz.

Sabah çalışmasının indirip `arsiv.DUNYA` klasöründe sakladığı alan yeniden istenmez (`sakli`); yalnız eksik olan iner. Günde bir an (00 UTC), koşunun kendi günleri.
İstekler `arsiv` ile aynı istemciden geçer, bitişik mesajlar birleşir, birimi beklenenden farklı mesaj eksik sayılır. AIFS dosyasında 500 hPa jeopotansiyeldir (m² s⁻²), 9,80665'e bölünür.
"""
from __future__ import annotations

import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from ..analysis import alan7g, fizik7g as f
from . import arsiv

G = 9.80665
KOSU = {"gefs": (24, tuple(range(31)), 35), "ifs": (12, tuple(range(1, 51)), 15), "aifs": (6, tuple(range(51)), 15)}      # ürün → (koşu aralığı saat, üyeler, gün)
ALAN = ("z500", "t850", "msl", "u850", "v850", "u250", "v250")
MODEL = {"gefs": "gfs05", "ifs": "ecmwf_ifs025"}
_EC = {"z500": ("gh", "500"), "msl": ("msl", None)} | {f"{k}{l}": (k, l) for k in "tuv" for l in ("850", "250")}
_AI = _EC | {"z500": ("z", "500")}
_GE = {"z500": ("HGT", "500 mb"), "msl": ("PRMSL", "mean sea level")} | {f"{a}{l}": (b, f"{l} mb") for a, b in (("t", "TMP"), ("u", "UGRD"), ("v", "VGRD")) for l in ("850", "250")}
BIRIM = {"z500": "gpm", "msl": "Pa", "t850": "K"} | {f"{a}{l}": "m s**-1" for a in "uv" for l in ("850", "250")}
NOKTA = tuple((float(la), float(lo)) for la in f.LA for lo in f.LO)


def adres(ad: str, run: datetime, step: int, uye: int = 0) -> list[str]:
    if ad == "gefs":
        return [arsiv._ge_url(run, step, uye)]
    if ad == "ifs":
        return [arsiv._ec_url(run, step)]
    b = f"{arsiv.EC}/{run:%Y%m%d}/{run:%H}z/aifs-ens/0p25/enfo/{run:%Y%m%d%H}0000-{step}h-enfo-"
    return [b + "pf", b + "cf"]


def dizin(gorev) -> list[tuple]:
    """(ürün, url, alanlar, üye, adım) → [(ürün, url, a, b, [(kayma, boy, (alan, üye, adım))])]"""
    ad, url, want, m, s = gorev
    r = arsiv._get(url + (".idx" if ad == "gefs" else ".index"))
    if r is None:
        return []
    L = []
    if ad == "gefs":
        inv = {_GE[a]: a for a in want}
        X = [x.split(":") for x in r.text.splitlines() if x]
        for i, x in enumerate(X):
            if a := inv.get((x[3], x[4])):
                if i + 1 < len(X):
                    son = int(X[i + 1][1])
                elif (h := arsiv._get(url, head=True)) is not None:
                    son = int(h.headers["content-length"])
                else:
                    continue
                L.append((int(x[1]), son - int(x[1]), (a, m, s)))
    else:
        inv = {(_AI if ad == "aifs" else _EC)[a]: a for a in want}
        for y in map(json.loads, r.text.splitlines()):
            if (a := inv.get((y["param"], y.get("levelist")))) and y["type"] in ("pf", "cf"):
                L.append((y["_offset"], y["_length"], (a, int(y.get("number", 0)), s)))
        url += ".grib2"
    out: list = []
    for o, n, k in sorted(L):
        if out and out[-1][3] == o and o + n - out[-1][2] < 6_000_000:
            out[-1][4].append((o - out[-1][2], n, k))
            out[-1][3] = o + n
        else:
            out.append([ad, url, o, o + n, [(0, n, k)]])
    return [tuple(x) for x in out]


def getir(gorev, _=None) -> list[tuple]:
    ad, url, a, b, P = gorev
    r = arsiv._get(url, (a, b))
    out = []
    for o, n, k in P if r is not None else ():
        try:
            jeo = ad == "aifs" and k[0] == "z500"
            v = arsiv._decode(r.content[o:o + n], NOKTA, "m**2 s**-2" if jeo else BIRIM[k[0]])
            out.append((k, (v / G if jeo else v).astype("float32").reshape(len(f.LA), len(f.LO))))
        except Exception:  # noqa: BLE001  bozuk mesaj eksik kalır
            continue
    return out


def adimlar(ad: str, run: datetime) -> tuple[list[int], list[str]]:
    A = [s for s in range((24 - run.hour) % 24, 24 * KOSU[ad][2] + 1, 24)]
    return A, [str((run + timedelta(hours=s)).date()) for s in A]


def indir(ad: str, run: datetime, alan, ex, adim: list[int] | None = None) -> tuple[dict[str, np.ndarray], dict]:
    """({alan: [üye, gün, enlem, boylam] ham birim}, ölçüm). adim verilirse yalnız o adımlar iner; dizi yine bütün günleri taşır, inmeyen NaN."""
    t0, uye = time.time(), KOSU[ad][1]
    A, _ = adimlar(ad, run)
    ist = [s for s in A if adim is None or s in adim]
    I = [(ad, u, tuple(alan), m, s) for s in ist for m in (uye if ad == "gefs" else (0,)) for u in adres(ad, run, s, m)]
    T = sorted(arsiv._parallel(ex, dizin, I), key=lambda t: t[1:3])
    out = {a: np.full((len(uye), len(A), len(f.LA), len(f.LO)), np.nan, "float32") for a in alan}
    n = 0
    for (a, m, s), v in arsiv._parallel(ex, getir, T):
        if m in uye:
            out[a][uye.index(m), A.index(s)] = v
            n += 1
    return out, {"dizin": len(I), "istek": len(T), "bayt": sum(t[3] - t[2] for t in T), "alan": n, "beklenen": len(uye) * len(ist) * len(alan), "sn": round(time.time() - t0, 1)}


def sakli(ad: str, klasor: Path, run: datetime) -> tuple[dict[str, np.ndarray], dict[str, list[int]]]:
    """Sabah çalışmasının aynı koşudan sakladığı dünya alanları → sektör. ({alan: dizi}, {alan: bulunan adımlar}); yoksa boş."""
    k = f"{MODEL.get(ad)}_{run:%Y%m%d%H}"
    j = Path(klasor) / f"{k}.json"
    if ad not in MODEL or not j.exists():
        return {}, {}
    B, uye = json.loads(j.read_text()), KOSU[ad][1]
    A, _ = adimlar(ad, run)
    out, var = {}, {}
    for a in B["alan"]:
        if a not in ALAN:
            continue
        x = np.load(Path(klasor) / f"{k}_{a}.npy", mmap_mode="r")
        y = np.full((len(uye), len(A), len(f.LA), len(f.LO)), np.nan, "float32")
        for i, m in enumerate(B["uye"]):
            for q, s in enumerate(B["adim"]):
                if m in uye and s in A:
                    y[uye.index(m), A.index(s)] = alan7g.sektor(np.asarray(x[i, q]).reshape(61, 144))
        out[a], var[a] = y, [s for q, s in enumerate(A) if np.isfinite(y[:, q]).all((1, 2)).sum() >= .9 * len(uye)]
    return out, var


GEM_NOKTA = ((41.0, 29.0), (45.0, 20.0), (45.0, 30.0), (40.0, 20.0), (40.0, 30.0))
GEM_GUN = 15                                                              # 16. günden sonrası başka (pazartesi/perşembe) koşudur; üyeler oraya bağlanmaz


def gem(bugun: str) -> dict:
    """Kanada GEPS'in açık olan üst seviye üye değerleri: 500 hPa yüksekliği ve 850 hPa sıcaklığı, beş noktada, 00 UTC. Rüzgârı açık değildir; yol ölçülmez. Tek istek, yaklaşık 25 birim.

    {"uye": 21, "gun", "nokta", "z500": [üye, gün, nokta], "t850"}; servis hangi koşuyu verdiğini söylemez."""
    from .ensemble import ENS_URL
    from ..net import fetch_json
    ad = {"z500": "geopotential_height_500hPa", "t850": "temperature_850hPa"}
    d = date.fromisoformat(bugun)
    J = fetch_json(ENS_URL, {"latitude": ",".join(str(p[0]) for p in GEM_NOKTA), "longitude": ",".join(str(p[1]) for p in GEM_NOKTA), "hourly": ",".join(ad.values()), "models": "gem_global",
                           "start_date": bugun, "end_date": str(d + timedelta(days=GEM_GUN - 1)), "cell_selection": "nearest", "elevation": ",".join(["nan"] * len(GEM_NOKTA))}, timeout=30)
    G = [str(d + timedelta(days=i)) for i in range(GEM_GUN)]
    out = {a: np.full((21, GEM_GUN, len(GEM_NOKTA)), np.nan) for a in ad}
    for p, x in enumerate(J if isinstance(J, list) else [J]):
        T = x["hourly"]["time"]
        for a, k in ad.items():
            for m in range(21):
                y = x["hourly"].get(k if m == 0 else f"{k}_member{m:02d}")
                for i, g in enumerate(G):
                    if y and f"{g}T00:00" in T and (v := y[T.index(f"{g}T00:00")]) is not None:
                        out[a][m, i, p] = v
    return {"uye": 21, "gun": G, "nokta": GEM_NOKTA} | out


def birim(X: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Ham birim → `alan7g.olculer` girdisi: °C, hPa, m, m/s."""
    c = {"t850": lambda x: x - 273.15, "msl": lambda x: x / 100}
    ad = {"u250": "uj", "v250": "vj"}
    return {ad.get(a, a): c.get(a, lambda x: x)(x) for a, x in X.items()}
