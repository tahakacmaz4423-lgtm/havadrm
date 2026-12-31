"""7G'nin ek alanları: GEFS, ECMWF IFS ve ECMWF AIFS üyelerinin 2,5° sektör alanları, ham açık arşivlerden bayt aralığıyla; GEM'in yalnız beş noktası. Kapalı deneysel motor dışında kimse çağırmaz.

Sabah çalışmasının indirip `arsiv.DUNYA` klasöründe sakladığı alan ve dizin yeniden istenmez; yalnız eksik olan iner. Günde bir an (00 UTC), koşunun kendi günleri.
İleti bütün dünyayı taşır, satırları kuzeyden güneyedir: yalnız ölçülerin okuduğu enleme kadar olan başı iner (`kismi`), çözülen değer bütün iletidekiyle aynıdır. Her iletinin kendi koşusu, saati, üyesi ve
alanı denetlenir. AIFS dosyasında 500 hPa jeopotansiyeldir (m² s⁻²), 9,80665'e bölünür.
Bir ileti birkaç ızgarada birden istenebilir (ızgara adı yerine demet): bir kez iner, her ızgara ayrı saklanır. `sabah35.indir` bunu kullanır; sonraki adımlar kendi ızgarasını önbellekte bulur.
"""
from __future__ import annotations

import json
import os
import time
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from .. import net
from ..analysis import fizik7g as f
from . import arsiv, kismi

G = 9.80665
KOSU = {"gefs": (24, tuple(range(31)), 35), "ifs": (12, tuple(range(1, 51)), 15), "aifs": (6, tuple(range(51)), 15)}      # ürün → (koşu aralığı saat, üyeler, gün)
ALAN = ("z500", "t850", "u850", "v850", "u250", "v250")                   # 7G'nin okuduğu alanlar; yer basıncını yalnız 7F okur
MODEL = {"gefs": "gfs05", "ifs": "ecmwf_ifs025"}
_EC = {"z500": ("gh", "500"), "z10": ("gh", "10"), "msl": ("msl", None)} | {f"{k}{l}": (k, l) for k in "tuv" for l in ("850", "250")}
_AI = _EC | {"z500": ("z", "500")}
_GE = {"z500": ("HGT", "500 mb"), "z50": ("HGT", "50 mb"), "msl": ("PRMSL", "mean sea level")} | {f"{a}{l}": (b, f"{l} mb") for a, b in (("t", "TMP"), ("u", "UGRD"), ("v", "VGRD")) for l in ("850", "250")} | {"yagis": ("APCP", "surface")}
BIRIM = {"z500": "gpm", "z10": "gpm", "z50": "gpm", "msl": "Pa", "t850": "K"} | {f"{a}{l}": "m s**-1" for a in "uv" for l in ("850", "250")}
# iletinin kendi kimliği: (disiplin, kategori, parametre), basınç düzeyi (Pa). Yükseklik AIFS'te jeopotansiyeldir (0, 3, 4); yer basıncı GEFS'te indirgeme türüyle yazılır (0, 3, 1)
KIMLIK = {"z500": ((0, 3, 5), 50000), "z10": ((0, 3, 5), 1000), "z50": ((0, 3, 5), 5000), "msl": ((0, 3, 0), 0), "t850": ((0, 0, 0), 85000)} | {f"{a}{l}": ((0, 2, k), int(l) * 100) for a, k in (("u", 2), ("v", 3)) for l in ("850", "250")}
# Ölçülerin okuduğu en güney enlem; ızgaranın daha güneyi inmez ve NaN kalır. Dünya ızgarasında yer basıncı bütündür: basınç merkezleri güney yarıküreyle birlikte seçilir
GUNEY = {"sektor": {"z500": 30.0, "t850": 30.0, "msl": 20.0, "u850": 20.0, "v850": 20.0, "u250": 20.0, "v250": 20.0}, "dunya": {"z500": 15.0, "t850": 15.0, "z10": 55.0, "z50": 55.0, "msl": -60.0},
         "harita": {"z500": 20.0, "t850": 20.0, "msl": 20.0}, "b": {"z500": 20.0, "t850": 20.0, "msl": 20.0}, "kutu": {"yagis": 20.0}}
# (ürün ailesi, alan, güney) → iletinin o enleme yeten payı: 29 Aralık 2026'da beş vade × beş üyede ölçülen en büyük pay ve biraz fazlası. Yetmezse iletinin kalanı ayrıca iner
PAY = {"ec": {("t850", 30.0): .347, ("t850", 15.0): .446, ("z500", 30.0): .408, ("z500", 15.0): .490, ("u850", 20.0): .398, ("v850", 20.0): .401, ("u250", 20.0): .392, ("v250", 20.0): .393, ("z10", 55.0): .305,
              ("z500", 20.0): .476, ("t850", 20.0): .415, ("msl", 20.0): .441},
       "ge": {("t850", 30.0): .435, ("t850", 15.0): .521, ("z500", 30.0): .404, ("z500", 15.0): .490, ("u850", 20.0): .475, ("v850", 20.0): .480, ("u250", 20.0): .450, ("v250", 20.0): .447, ("z50", 55.0): .240,
              ("z500", 20.0): .464, ("t850", 20.0): .492, ("msl", 20.0): .477, ("yagis", 20.0): .52}}
BITISIK = 16_000                                                          # bayt: iki parçanın arası bundan kısaysa tek istektir
# "harita": senaryo haritalarının 1° düğümleri (85–15° kuzey, 90° batı–75° doğu); 20° kuzeyin güneyi inmez. "b": sektörün düğümleri, bütün alanlarda 20° kuzeye kadar. "kutu": GEFS'in altı saatlik yağışı, sektör düğümlerinin 2,5°'lik kutu ortalaması (mm)
_NOKTA = {"sektor": tuple((float(la), float(lo)) for la in f.LA for lo in f.LO), "dunya": tuple((90 - 2.5 * j, 2.5 * i) for j in range(61) for i in range(144)), "harita": tuple((85.0 - j, i - 90.0) for j in range(71) for i in range(166))}
_NOKTA |= dict.fromkeys(("b", "kutu"), _NOKTA["sektor"])
BICIM = {"dunya": (61, 144), "harita": (71, 166)} | dict.fromkeys(("sektor", "b", "kutu"), (len(f.LA), len(f.LO)))


def adres(ad: str, run: datetime, step: int, uye: int = 0) -> list[str]:
    if ad == "gefs":
        return [arsiv._ge_url(run, step, uye)]
    if ad == "ifs":
        return [arsiv._ec_url(run, step)]
    b = f"{arsiv.EC}/{run:%Y%m%d}/{run:%H}z/aifs-ens/0p25/enfo/{run:%Y%m%d%H}0000-{step}h-enfo-"
    return [b + "pf", b + "cf"]


def _demet(z) -> tuple:
    return z if isinstance(z, tuple) else (z,)


@lru_cache(64)
def _nokta(izgara: str, guney: float) -> tuple:
    return tuple(p for p in _NOKTA[izgara] if p[0] >= guney)              # noktalar kuzeyden güneye dizilidir: kısaltılan parça dizinin sonudur


@lru_cache(64)
def _birlesik(alan: str, Z: tuple) -> tuple:
    return tuple(p for z in Z for p in _nokta(z, GUNEY[z][alan]))


def _an(r) -> str | None:
    """Dosyanın yayın anı, yanıtın kendi başlığından."""
    return net._zaman(r) if r is not None else None


def dizin(gorev, klasor: str | None = None, kesim: datetime | None = None, bitis: float | None = None) -> list[tuple]:
    """(ürün, koşu, url, {alan: ızgara ya da ızgaralar demeti}, üye, adım) → [(url, baş, son, [(kayma, inen boy, bütün boy, (alan, ızgara, üye, adım))], ürün, koşu)] ve ölçüm için ("#", dizin isteği, bayt).

    klasor: sabah çalışmasının sakladığı dizinler (`arsiv.dizin_dosyasi`); bulunan yeniden istenmez. kesim: sonra yayımlanmış dosyadan hiçbir şey istenmez; dosyanın yayın anı ("@", adım, üye, an) ile döner.
    bitis (`time.time`): bu andan sonra istek gönderilmez."""
    if bitis and time.time() > bitis:
        return [("#", 0, 0)]
    ad, run, url, want, m, s = gorev
    yay: list = []
    p = arsiv.dizin_dosyasi(klasor, url) if klasor else None
    metin, say = (p.read_text(encoding="utf-8"), ("#", 0, 0)) if p and p.exists() else (None, None)
    if metin is None:
        r = arsiv._get(url + (".idx" if ad == "gefs" else ".index"), bitis=bitis)
        if r is None:
            return [("#", 1, 0)] + ([("@", s, m, None)] if kesim else [])
        metin, say = r.text, ("#", 1, len(r.content))
        if kesim:
            yay = [("@", s, m, _an(r))]
            if yay[0][3] is None or datetime.fromisoformat(yay[0][3]) > kesim:
                return [say, *yay]
    L = []
    if ad == "gefs":
        inv = {_GE[a]: a for a in want}
        X = [x.split(":") for x in metin.splitlines() if x]
        for i, x in enumerate(X):
            if (a := inv.get((x[3], x[4]))) and (a != "yagis" or x[5] == f"{s - 6}-{s} hour acc fcst"):
                if i + 1 < len(X):
                    son = int(X[i + 1][1])
                elif (h := arsiv._get(url, head=True, bitis=bitis)) is not None:       # son alanın sonu dizinde yazmaz
                    son, say = int(h.headers["content-length"]), ("#", say[1] + 1, say[2])
                else:
                    continue
                L.append((int(x[1]), son - int(x[1]), (a, want[a], m, s)))
    else:
        inv = {(_AI if ad == "aifs" else _EC)[a]: a for a in want}
        for y in map(json.loads, metin.splitlines()):
            if (a := inv.get((y["param"], y.get("levelist")))) and y["type"] in ("pf", "cf"):
                L.append((y["_offset"], y["_length"], (a, want[a], int(y.get("number", 0)), s)))
        url += ".grib2"
    out: list = []
    for o, n, k in sorted(L):
        w = PAY["ge" if ad == "gefs" else "ec"].get((k[0], min(GUNEY[z][k[0]] for z in _demet(k[1]))))
        w = n if w is None else min(n, int(n * w) + 300)
        if out and o - out[-1][2] <= BITISIK and o + w - out[-1][1] < 6_000_000:
            out[-1][3].append((o - out[-1][1], w, n, k))
            out[-1][2] = o + w
        else:
            out.append([url, o, o + w, [(0, w, n, k)]])
    return [say, *yay] + [(*x, ad, run) for x in out]


def getir(gorev, kesim: datetime | None = None, bitis: float | None = None) -> list[tuple]:
    """[((alan, ızgara, üye, adım), noktalar)] ve ölçüm için ("#", istek, bayt, bütün iletilerin baytı). İletinin kendi koşusu, saati, üyesi ve alanı istenenle karşılaştırılır; tutmayan eksik kalır."""
    url, a, b, P, ad, run = gorev
    if bitis and time.time() > bitis:
        return []
    r = arsiv._get(url, (a, b), bitis=bitis)
    out, ist, bay = [], 1, b - a
    if kesim and r is not None:
        y = _an(r)
        out = [("@", s, m, y) for m, s in {k[2:] for *_, k in P}]
        if y is None or datetime.fromisoformat(y) > kesim:
            return out + [("#", ist, bay, 0)]
    for o, w, n, k in P if r is not None else ():
        alan, izgara, m, s = k
        x = r.content[o:o + w]
        if alan == "yagis":
            from . import ek7i
            coz = tam = lambda b: ek7i.kutu(ek7i.yagis_coz(b, run, s, m)).ravel()
        else:
            nokta = _birlesik(alan, _demet(izgara))
            jeo = ad == "aifs" and alan == "z500"
            par, duzey = KIMLIK[alan]
            kim = {"kosu": run, "saat": s, "uye": m, "alan": (0, 3, 4) if jeo else (0, 3, 1) if ad == "gefs" and alan == "msl" else par, "duzey": duzey}
            coz, tam = (lambda b: kismi.coz(b, nokta, kim)), (lambda b: arsiv._decode(b, nokta, "m**2 s**-2" if jeo else BIRIM[alan], kim))
        try:
            try:
                v = coz(x)
            except (kismi.Kisa, kismi.Tam):                               # parça yetmedi ya da paketleme tanınmadı: iletinin kalanı da iner, eccodes çözer
                if w < n:
                    q = arsiv._get(url, (a + o + w, a + o + n), bitis=bitis)
                    ist, bay = ist + 1, bay + n - w
                    if q is None:
                        continue
                    x += q.content
                v = tam(x)
        except Exception:  # noqa: BLE001  bozuk ya da başka koşuya ait ileti eksik kalır
            continue
        v = (v / G if ad == "aifs" and alan == "z500" else v).astype("float32")
        i = 0
        for z in _demet(izgara):
            j = i + len(_nokta(z, GUNEY[z][alan]))
            out.append(((alan, z, m, s), v[i:j]))
            i = j
    return out + [("#", ist, bay, sum(p[2] for p in P))]


def adimlar(ad: str, run: datetime) -> tuple[list[int], list[str]]:
    A = [s for s in range((24 - run.hour) % 24, 24 * KOSU[ad][2] + 1, 24)]
    return A, [str((run + timedelta(hours=s)).date()) for s in A]


def _onbellek(ad: str, run: datetime) -> Path:
    return net.CACHE_DIR / "ek7g" / f"{ad}_{run:%Y%m%d%H}"


def _temizle() -> None:
    """İki günden eski koşuların önbelleği kalkar; yalnız bu modülün klasörü."""
    for p in (net.CACHE_DIR / "ek7g").glob("*_??????????"):
        try:
            if p.is_dir() and time.time() - p.stat().st_mtime > 2 * 86400:
                for q in p.glob("*.npy"):
                    q.unlink(missing_ok=True)
                p.rmdir()
        except OSError:                                                   # başka süreç de temizliyor olabilir
            continue


def indir(ad: str, run: datetime, istek: dict[int, dict[str, str | tuple]], ex, klasor: Path | None = None, sakla: bool = True, kesim: datetime | None = None, bitis: float | None = None) -> tuple[dict, dict]:
    """istek: {adım: {alan: "sektor" | "dunya" | "harita" | "b" | "kutu"}} → ({(alan, adım): [üye, enlem, boylam] ham birim}, ölçüm). Izgara yerine demet verilirse ileti bir kez iner, anahtar (alan, ızgara, adım) olur.

    Bir alanın bir adımı bütün üyeleriyle indiyse koşu adıyla diske yazılır; aynı koşu yeniden istenirse oradan okunur. Yarım kalan saklanmaz. sakla=False: diske yazılmaz (çok koşu gezen araçlar).
    kesim: sonra yayımlanmış dosya kullanılmaz; ölçümde "yayin" {adım: bütün üyelerin son yayın anı, biri yoksa None}. bitis: bu andan sonra yeni istek gönderilmez, kalanı eksiktir."""
    t0, uye, k = time.time(), KOSU[ad][1], _onbellek(ad, run)
    _temizle()
    out, var, kalan = {}, 0, {}
    yol = lambda a, z, s: k / f"{a}_{z}{GUNEY[z][a]:g}_{s}.npy"
    ay = {(a, s) for s, w in istek.items() for a, z in w.items() if isinstance(z, tuple)}
    ank = lambda a, z, s: (a, z, s) if (a, s) in ay else (a, s)
    for s, w in istek.items():
        for a, Z in w.items():
            yok = []
            for z in _demet(Z):
                try:
                    x = np.load(yol(a, z, s))
                    if x.shape != (len(uye), *BICIM[z]):
                        raise ValueError
                    out[ank(a, z, s)], var = x, var + len(uye)
                except (OSError, ValueError, EOFError):
                    yok.append(z)
            if yok:
                kalan.setdefault(s, {})[a] = tuple(yok) if isinstance(Z, tuple) else Z
    yay: dict[int, dict] = {}

    def ayir(L):
        for _, s, m, y in (x for x in L if x[0] == "@"):
            q = yay.setdefault(s, {})
            q[m] = max(q[m], y, key=datetime.fromisoformat) if y and q.get(m) else y
        return [x for x in L if x[0] not in ("#", "@")], [x[1:] for x in L if x[0] == "#"]
    I = [(ad, run, u, w, m, s) for s, w in kalan.items() for m in (uye if ad == "gefs" else (0,)) for u in adres(ad, run, s, m)]
    T, D = ayir(arsiv._parallel(ex, dizin, I, str(klasor) if klasor else None, kesim, bitis)) if I else ([], [])
    T.sort(key=lambda t: t[:2])
    R, C = ayir(arsiv._parallel(ex, getir, T, kesim, bitis)) if T else ([], [])
    for (a, z, m, s), v in R:
        if m in uye:
            if (k_ := ank(a, z, s)) not in out:
                out[k_] = np.full((len(uye), int(np.prod(BICIM[z]))), np.nan, "float32")
            out[k_][uye.index(m), :len(v)] = v
    n = {}
    for (a, z, m, s), _ in R:
        if m in uye:
            n[a, z, s] = n.get((a, z, s), 0) + 1
    for (a, z, s), q in n.items():
        k_ = ank(a, z, s)
        out[k_] = out[k_].reshape(len(uye), *BICIM[z])
        if sakla and q == len(uye):
            y = k / f"yarim_{os.getpid()}.npy"                            # aynı koşuyu iki süreç birden yazabilir
            try:
                k.mkdir(parents=True, exist_ok=True)
                np.save(y, out[k_])
                os.replace(y, yol(a, z, s))
            except OSError:                                               # disk doluysa önbelleksiz sürer
                y.unlink(missing_ok=True)
    tur: dict[str, int] = {}
    for t in T:
        for _, w, _, q in t[3]:
            tur[q[0]] = tur.get(q[0], 0) + w
    ek = {"yayin": {s: max((q[m] for m in q), key=datetime.fromisoformat) if q and all(q.values()) and (ad != "gefs" or len(q) == len(uye)) else None for s, q in ((s, yay.get(s, {})) for s in istek)}} if kesim else {}
    return out, ek | {"dizin": sum(x[0] for x in D), "dizin_bayt": sum(x[1] for x in D), "istek": sum(x[0] for x in C), "bayt": sum(x[1] for x in C), "tam_bayt": sum(x[2] for x in C), "alan": sum(n.values()), "onbellek": var,
                 "beklenen": len(uye) * sum(len(_demet(z)) for w in istek.values() for z in w.values()), "alan_bayt": tur, "sn": round(time.time() - t0, 1)}


def dizi(ad: str, run: datetime, D: dict, alan, izgara: str = "sektor") -> dict[str, np.ndarray]:
    """`indir` sonucu → {alan: [üye, gün, enlem, boylam]}; inmeyen gün NaN."""
    A, uye = adimlar(ad, run)[0], KOSU[ad][1]
    out = {a: np.full((len(uye), len(A), *BICIM[izgara]), np.nan, "float32") for a in alan}
    for (a, s), x in D.items():
        if a in out and s in A:
            out[a][:, A.index(s)] = x
    return out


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
