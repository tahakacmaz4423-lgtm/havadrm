"""7I/B öğrenme arşivi: GEFSv12 yeniden tahminleri (NOAA, s3 noaa-gefs-retrospective), çarşamba 00 UTC, 11 üye, 35 gün. Elle çalışır, kaldığı yerden sürer.

  python -m araclar.arsiv7i_gefs olc GÜN [GÜN ...]     koşuları indirir, bayt ve süreyi yazar
  python -m araclar.arsiv7i_gefs hepsi [SÜREÇ]         2000–2019 kışlarının (1 Kasım–28/29 Şubat) bütün çarşambaları
  python -m araclar.arsiv7i_gefs ozet                  arşivin dökümü: koşu, eksik ileti, bayt
  python -m araclar.arsiv7i_gefs dogrula [ADET]        saklanan değerleri bütün iletinin eccodes çözümüyle karşılaştırır

Dosya `.cache/7i_ufuk/gefsr/YYYYAAGG.npz`: z500 (m), t850 (°C), msl (hPa) [11, 35, 25, 89] int16 (`sinama7g.CARPAN`), d = 1..35, D+d 00 UTC anı, `fizik7g.LA/LO`;
yagis [3, 25, 25, 89] int16 (0,01 mm): d = 11..35, D+d 00 UTC'de biten 24 saatin toplamı, düğümün çevresindeki 2,5°'lik kutunun ortalaması. İnmeyen ileti eksik (−32768) kalır; 2, 4 ve 6. gün istenmez.
1–10. günün 850 hPa sıcaklığı ve yer basıncı kaynakta 0,25°, geri kalanı 0,5°'dir; düğüm değeri iki durumda da kaynağın o düğümdeki kendi değeridir.
2016-02-24'ün 8. üyesinde kaynak dosya 114. saatte biter: z500'ün 5–10. günleri eksiktir.
İletinin yalnız kuzey başı iner (`kismi`); koşu, saat, üye, alan ve düzey iletinin kendi başlığından denetlenir.
"""
from __future__ import annotations

import json
import os
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np

from araclar.sinama7g import CARPAN
from havadrm.analysis import fizik7g as f
from havadrm.sources import arsiv, ek7g, kismi
from havadrm.sources.ek7i import B_NOKTA as NOKTA, KUTU, KUTU_NOKTA, birikim_kimlik, kutu

KOK = Path(__file__).resolve().parents[1] / ".cache" / "7i_ufuk" / "gefsr"
URL = "https://noaa-gefs-retrospective.s3.amazonaws.com/GEFSv12/reforecast"
UYE = tuple(range(11))
GUN = tuple(range(1, 36))
ATLA = (2, 4, 6)                                                          # inmeyen günler: iki koşunun ölçümüne göre bütün arşiv 69 GB tutuyordu, sınır 60 GB'dı (inen 56,8 GB); 1–10. gün iletileri 0,25° olduğundan en pahalı olanlardır. Dizide yerleri eksik kalır
YAGIS_UYE, YAGIS_GUN = tuple(range(3)), tuple(range(11, 36))
ALAN = ("z500", "t850", "msl")
# alan → ((1–10. günün dosyası, 20° kuzeye yeten pay), (10–35. günün dosyası, pay), (değişken, düzey)); paylar 2 koşuda ölçüldü, yetmezse iletinin devamı iner
DOSYA = {"z500": (("hgt_pres_abv700mb", .475), ("hgt_pres", .475), ("HGT", "500 mb")), "t850": (("tmp_pres", .51), ("tmp_pres", .50), ("TMP", "850 mb")),
         "msl": (("pres_msl", .49), ("pres_msl", .48), ("PRES", "mean sea level")), "yagis": ((None, 0), ("apcp_sfc", .50), ("APCP", "surface"))}
IS = 24                                                                   # süreç başına eşzamanlı istek


@lru_cache(1)
def _istemci():
    import httpx
    return httpx.Client(timeout=60, headers={"User-Agent": "python-httpx"}, limits=httpx.Limits(max_connections=IS + 4, max_keepalive_connections=IS + 4))


def _al(url: str, a: int | None = None, b: int | None = None) -> bytes | None:
    """Dosya yoksa None; geçici hatada altı deneme, sonra hata: eksik diye yazılmaz."""
    import httpx
    for k in range(6):
        try:
            r = _istemci().get(url, headers={} if a is None else {"Range": f"bytes={a}-{b - 1}"})
            if r.status_code == 404:
                return None
            if r.status_code in (200, 206) and (a is None or len(r.content) == b - a):
                return r.content
        except httpx.HTTPError:
            pass
        time.sleep(.4 * 2 ** k)
    raise RuntimeError(url)


def adres(run: datetime, uye: int, dosya: str, uzak: bool) -> str:
    k, m = f"{run:%Y%m%d%H}", "c00" if uye == 0 else f"p{uye:02d}"
    return f"{URL}/{k[:4]}/{k}/{m}/Days%3A{'10-35' if uzak else '1-10'}/{dosya}_{k}_{m}.grib2"


_C = """
#include <stdint.h>
#include <stdlib.h>
static uint64_t al(const uint8_t *b, long bit, int w) {            /* w <= 32 */
    uint64_t x = 0; long k = bit >> 3; int s = bit & 7, n = (s + w + 7) >> 3;
    for (int i = 0; i < n; i++) x = (x << 8) | b[k + i];
    return (x >> (8 * n - s - w)) & ((1ULL << w) - 1);
}
static int64_t isaret(uint64_t x, int bit) { uint64_t s = 1ULL << (bit - 1); return x & s ? -(int64_t)(x & (s - 1)) : (int64_t)x; }
#define U(o, k) ((long)al(b + p5 + (o) - 1, 0, 8 * (k)))
/* 0 tamam, 1 parca kisa, 2 taninmayan */
int coz53(const uint8_t *b, long len, long p5, long p7, long n, int64_t *out) {
    if (U(22, 1) != 1 || U(23, 1) != 0) return 2;
    int bit = U(20, 1), w0 = U(36, 1), wb = U(37, 1), li = U(42, 1), lb = U(47, 1), der = U(48, 1), ek = U(49, 1);
    long ng = U(32, 4), l0 = U(38, 4), ls = U(43, 4), p = p7 + 5, L = len * 8;
    if (der < 1 || der > 2 || ek < 1 || ek > 4 || bit > 32 || wb > 32 || lb > 32) return 2;
    if (len < p + ek * (der + 1)) return 1;
    int64_t E[3]; for (int i = 0; i <= der; i++) E[i] = isaret(al(b + p + i * ek, 0, 8 * ek), 8 * ek);
    long qt = 8 * (p + ek * (der + 1)), qw = (qt + ng * bit + 7) / 8 * 8, ql = (qw + ng * wb + 7) / 8 * 8, q = (ql + ng * lb + 7) / 8 * 8, i = 0;
    if (q > L) return 1;
    for (long g = 0; g < ng && i < n; g++) {
        int64_t t = (bit ? al(b, qt + g * bit, bit) : 0) + E[der]; int w = (wb ? al(b, qw + g * wb, wb) : 0) + w0;
        long m = g == ng - 1 ? ls : (long)(lb ? al(b, ql + g * lb, lb) : 0) * li + l0;
        if (w > 32) return 2;
        if (q + m * w > L) return 1;
        for (long k = 0; k < m && i < n; k++, i++) out[i] = t + (w ? (int64_t)al(b, q + k * w, w) : 0);
        q += m * w;
    }
    if (i < n) return 2;
    if (der == 1) { out[0] = E[0]; for (long k = 1; k < n; k++) out[k] += out[k - 1]; }
    else { out[0] = E[0]; out[1] = E[1]; int64_t d = E[1] - E[0]; for (long k = 2; k < n; k++) { d += out[k]; out[k] = out[k - 1] + d; } }
    return 0;
}
"""


@lru_cache(1)
def _derle():
    """Paketleme 5.3'ün C karşılığı: derleyici varsa `.cache`e bir kez derlenir (`kismi`den on kat az işlemci), yoksa None ve `kismi` çözer."""
    import ctypes
    import hashlib
    import subprocess
    k = KOK.parent / f"coz53_{hashlib.sha256(_C.encode()).hexdigest()[:12]}.so"
    try:
        if not k.exists():
            y = k.with_name(f"yarim_{os.getpid()}.so")
            k.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-x", "c", "-", "-o", str(y)], input=_C.encode(), check=True, capture_output=True)
            os.replace(y, k)
        f_ = ctypes.CDLL(str(k)).coz53
        f_.argtypes = [ctypes.c_char_p, *[ctypes.c_long] * 4, ctypes.c_void_p]
        return f_
    except (OSError, subprocess.CalledProcessError, AttributeError):
        return None


def coz(b: bytes, nokta: tuple, beklenen: dict | None = None) -> np.ndarray:
    """`kismi.coz` ile aynı değer, aynı denetim (sınaması `tests/test_ek7i.py`)."""
    if _derle() is None:
        return kismi.coz(b, nokta, beklenen)
    S = kismi._bolumler(b)
    if beklenen and (f_ := {a: x for a, x in kismi.kimlik(b).items() if a in beklenen and x != beklenen[a]}):
        raise ValueError(f"istenen ileti değil: {f_}")
    ni, nj, la0, lo0, d = kismi._izgara(b, S[3][0])
    p5, p7 = S[5][0], S[7][0]
    u = lambda o, k: b[p5 + o - 1:p5 + o - 1 + k]
    if b[S[6][0] + 5] != 255 or u(10, 2) != b"\0\3" or int.from_bytes(u(6, 4), "big") != ni * nj:
        raise kismi.Tam("paketleme")
    ix = arsiv._flat(ni, nj, la0, lo0, d, nokta)
    x = np.empty((int(ix.max()) // ni + 1) * ni, "i8")
    if h := _derle()(b, len(b), p5, p7, len(x), x.ctypes.data):
        raise (kismi.Kisa if h == 1 else kismi.Tam)("coz53")
    R, E, D = struct.unpack(">f", u(12, 4))[0], *(kismi._isaretli(int.from_bytes(u(o, 2), "big"), 16) for o in (16, 18))
    return ((x[ix] * 2.0 ** E + R) * 10.0 ** -D).astype("f4")


def _dizin(gorev) -> tuple[list, int]:
    """(koşu, alan, üye, uzak) → [(url, baş, boy, pay, alan, üye, saat)], dizinin baytı. Son iletinin sonu dizinde yazmaz: dosyanın boyu sorulur."""
    run, alan, uye, uzak = gorev
    ad, pay = DOSYA[alan][uzak]
    url = adres(run, uye, ad, uzak)
    b = _al(url + ".idx")
    if b is None:
        return [], 0
    X = [x.split(":") for x in b.decode().splitlines() if x]
    if alan == "yagis":
        istek = {f"{s - 6}-{s} hour acc fcst": s for d in YAGIS_GUN for s in range(24 * d - 18, 24 * d + 1, 6)}
    else:
        istek = {f"{24 * d} hour fcst": 24 * d for d in GUN if (d > 10) == uzak and d not in ATLA}
    out = []
    for i, x in enumerate(X):
        if (x[3], x[4]) == DOSYA[alan][2] and (s := istek.get(x[5])):
            if x[2] != f"d={run:%Y%m%d%H}":
                raise ValueError(f"başka koşunun dizini: {url} {x}")
            son = int(X[i + 1][1]) if i + 1 < len(X) else int(_istemci().head(url).headers["content-length"])
            out.append((url, int(x[1]), son - int(x[1]), pay, alan, uye, s))
    return out, len(b)


def _ileti(run: datetime, t) -> tuple:
    """→ (alan, üye, saat, değer | None, istek, bayt, bütün ileti baytı)"""
    url, a, n, pay, alan, uye, s = t
    w, x, ist = min(n, int(n * pay) + 200), b"", 0
    while True:
        q = _al(url, a + len(x), a + w)
        ist += 1
        if q is None:
            return alan, uye, s, None, ist, len(x), n
        x += q
        try:
            if alan == "yagis":
                k = birikim_kimlik(x)
                if k != {"kosu": run, "saat": s, "uye": uye, "alan": (0, 1, 8), "sure": 6}:
                    raise ValueError(f"istenen birikim değil: {k}")
                v = kutu(coz(x, KUTU_NOKTA))
            else:
                par, duzey = ek7g.KIMLIK[alan]
                v = coz(x, NOKTA, {"kosu": run, "saat": s, "uye": uye, "alan": par, "duzey": duzey}).reshape(len(f.LA), len(f.LO))
            return alan, uye, s, v, ist, len(x), n
        except kismi.Kisa:
            if len(x) >= n:
                return alan, uye, s, None, ist, len(x), n
            w = n if ist > 1 else min(n, w + int(.06 * n) + 200)
        except (kismi.Tam, ValueError) as e:
            print("kullanılmadı", alan, uye, s, f"{run:%Y%m%d}", e, flush=True)
            return alan, uye, s, None, ist, len(x), n


def paketle(x: np.ndarray, alan: str) -> np.ndarray:
    """Birimli dizi → int16; eksik −32768 (`arsiv7g.sikistir` ile aynı)."""
    y = np.rint((x - 1000 if alan == "msl" else x) * (100 if alan == "yagis" else CARPAN[alan]))
    return np.where(np.isfinite(y), np.clip(y, -32767, 32767), -32768).astype("i2")


def ac(z, alan: str) -> np.ndarray:
    x = z[alan]
    y = x.astype("f4") / (100 if alan == "yagis" else CARPAN[alan])
    y[x == -32768] = np.nan
    return y + 1000 if alan == "msl" else y


def kosu(run: datetime, ex: ThreadPoolExecutor) -> dict:
    t0 = time.time()
    X = {a: np.full((len(UYE), len(GUN), len(f.LA), len(f.LO)), np.nan, "f4") for a in ALAN}
    R6 = np.full((len(YAGIS_UYE), len(YAGIS_GUN), 4, len(f.LA), len(f.LO)), np.nan, "f4")
    I = [(run, a, m, u) for a in ALAN for m in UYE for u in (False, True)] + [(run, "yagis", m, True) for m in YAGIS_UYE]
    D = list(ex.map(_dizin, I))
    ist = bay = tam = n = 0
    pay: dict[str, float] = {}
    for a, m, s, v, i, b, q in ex.map(lambda t: _ileti(run, t), [t for L, _ in D for t in L]):
        ist, bay, tam = ist + i, bay + b, tam + q
        if v is None:
            continue
        n += 1
        if a == "yagis":
            R6[m, (s - 1) // 24 + 1 - YAGIS_GUN[0], (s % 24) // 6 - 1 if s % 24 else 3] = v
        else:
            X[a][m, s // 24 - 1] = v
    beklenen = 3 * len(UYE) * (len(GUN) - len(ATLA)) + 4 * len(YAGIS_UYE) * len(YAGIS_GUN)
    o = {"kosu": f"{run:%Y-%m-%d}", "sn": round(time.time() - t0, 1), "istek": ist + len(I), "bayt": bay + sum(b for _, b in D), "tam_bayt": tam, "ileti": n, "eksik": beklenen - n}
    if n < .5 * beklenen:
        print("yazılmadı", o, flush=True)
        return o
    # birim: K → °C, Pa → hPa; altı saatliklerden biri eksikse gün eksiktir
    g = KOK / f"yarim_{os.getpid()}_{run:%Y%m%d}"
    with open(g, "wb") as h:
        np.savez_compressed(h, z500=paketle(X["z500"], "z500"), t850=paketle(X["t850"] - 273.15, "t850"), msl=paketle(X["msl"] / 100, "msl"), yagis=paketle(R6.sum(2), "yagis"), olcum=json.dumps(o))
    os.replace(g, KOK / f"{run:%Y%m%d}.npz")
    return o


def kosular() -> list[datetime]:
    """2000–2019, 1 Kasım–şubat sonu çarşambaları. Önce bütün yılların birer atlayan haftaları, sonra araları; ikisi de yeniden eskiye: yarım arşiv de her kışı kapsar."""
    t, out = datetime(2000, 1, 5, tzinfo=timezone.utc), []
    while t.year < 2020:
        if t.month in (11, 12, 1, 2):
            out.append(t)
        t += timedelta(days=7)
    return out[::-2] + out[-2::-2]


def _surec(L: list[datetime]) -> None:
    with ThreadPoolExecutor(IS) as ex:
        for run in L:
            if not (KOK / f"{run:%Y%m%d}.npz").exists():
                try:
                    print(json.dumps(kosu(run, ex), ensure_ascii=False), flush=True)
                except Exception as e:  # noqa: BLE001  koşu yazılmaz, yeniden çalıştırınca denenir
                    print("hata", f"{run:%Y%m%d}", repr(e), flush=True)


def ozet() -> dict:
    L, P = [], sorted(KOK.glob("????????.npz"))
    for p in P:
        with np.load(p) as z:
            L.append(json.loads(str(z["olcum"])))
    return {"kosu": len(P), "beklenen": len(kosular()), "ilk": P[0].stem if P else None, "son": P[-1].stem if P else None, "disk_bayt": sum(p.stat().st_size for p in P), "indirilen_bayt": sum(o["bayt"] for o in L),
            "istek": sum(o["istek"] for o in L), "eksik_ileti": {o["kosu"]: o["eksik"] for o in L if o["eksik"]}, "sn_toplam": round(sum(o["sn"] for o in L))}


def dogrula(adet: int = 60, tohum: int = 7) -> dict:
    """Rastgele koşu/üye/gün: bütün ileti yeniden iner, eccodes ile çözülür; saklanan değerle en büyük fark (paketleme yuvarlaması beklenir)."""
    import eccodes as ec
    r, P = np.random.default_rng(tohum), sorted(KOK.glob("????????.npz"))
    out = {a: [0, 0.0] for a in (*ALAN, "yagis")}
    for k in range(adet):
        p, a = P[r.integers(len(P))], (*ALAN, "yagis")[k % 4]
        run = datetime.strptime(p.stem, "%Y%m%d").replace(tzinfo=timezone.utc)
        m, d = int(r.integers(3 if a == "yagis" else 11)), int(r.integers(11 if a == "yagis" else 7, 36))
        T = [t for t in _dizin((run, a, m, d > 10))[0] if 24 * (d - 1) < t[-1] <= 24 * d]
        y = 0
        for t in T:
            h = ec.codes_new_from_message(_al(t[0], t[1], t[1] + t[2]))
            g = lambda x: ec.codes_get(h, x)
            assert (g("dataDate"), g("endStep"), g("number")) == (int(p.stem), t[-1], m), "başlık"
            la, lo, v = (ec.codes_get_array(h, x) for x in ("latitudes", "longitudes", "values"))
            ec.codes_release(h)
            ni = 1440 if len(v) > 300000 else 720
            la, lo, v = la.reshape(-1, ni), lo.reshape(-1, ni)[0], v.reshape(-1, ni)
            j = lambda q: np.abs(la[:, 0][:, None] - q).argmin(0)
            i = lambda q: np.abs(lo[:, None] - q % 360).argmin(0)
            if a == "yagis":
                y = y + np.stack([np.stack([np.average(v[np.ix_(j(A + np.array(KUTU)), i(O + np.array(KUTU)))].mean(1), weights=np.cos(np.radians(A + np.array(KUTU)))) for O in f.LO]) for A in f.LA])
            else:
                y = v[np.ix_(j(f.LA), i(f.LO))]
        y = y - 273.15 if a == "t850" else y / 100 if a == "msl" else y
        with np.load(p) as z:
            x = ac(z, a)[m, d - (11 if a == "yagis" else 1)]
        if np.isfinite(x).all() and T:
            out[a] = [out[a][0] + x.size, max(out[a][1], float(np.abs(x - y).max()))]
    return out


if __name__ == "__main__":
    KOK.mkdir(parents=True, exist_ok=True)
    is_, ek = sys.argv[1], sys.argv[2:]
    if is_ == "olc":
        _surec([datetime.strptime(x, "%Y-%m-%d").replace(tzinfo=timezone.utc) for x in ek])
    elif is_ == "hepsi":
        from multiprocessing import get_context
        n, L = int(ek[0]) if ek else 2, [r for r in kosular() if not (KOK / f"{r:%Y%m%d}.npz").exists()]
        S = [get_context("spawn").Process(target=_surec, args=(L[i::n],)) for i in range(n)]
        for s in S:
            s.start()
        for s in S:
            s.join()
        print("bitti", json.dumps(ozet(), ensure_ascii=False), flush=True)
    else:
        print(json.dumps(ozet() if is_ == "ozet" else dogrula(*map(int, ek)), ensure_ascii=False, indent=1))
