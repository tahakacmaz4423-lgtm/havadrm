"""Harita motorunun (7I) iklim karşılığı: ERA5 1990–2019, WeatherBench2'nin açık saatlik iklim özeti → havadrm/data/harita_iklim.npz

  python -m araclar.harita_iklim [ÇIKTI]        # bir kez çalışır; numcodecs ister (çalışma zamanında gerekmez)

Atmosfer 1,5° (00/06/12/18 UTC, 366 gün), deniz yüzeyi 0,25° (18 UTC). Her düğümde günlük ortalama yıllık ortalama + HARM harmonikle, saatin günlük ortalamadan sapması yıllık ortalama + SAAT_HARM
harmonikle saklanır. Uydurma hatası özgün değerlere göre ölçülür, yazdırılır ve dosyaya konur. 30 ve 10 hPa bu kaynakta yoktur. ERA5: Copernicus Climate Change Service.

  python -m araclar.harita_iklim donem GÜN_KLASÖRÜ [GÜN_KLASÖRÜ …]        # 7J: normal paketlerinde referans dönemini eşitler; harita7i'den sonra çalışır, ağ istemez

`donem`: 500 hPa yüksekliği, 850 hPa sıcaklığı ve yer basıncının normali (iklim/ ve iklimh/) 1991–2020'ye taşınır; 35 günlük motorun haritaları o döneme göredir. Yeni normal = 1990–2019 eğrisi + dönem farkı.
Dönem farkı .cache/7i_ufuk/era'nın 2,5° günlük ortalamalarından, iki dönem için aynı yolla (iki yıllık harmonik, ekim–15 mayıs) bulunur, düğümler arasında doğrusal taşınır; 20° K'in güneyinde arşiv yoktur, 20° K'teki
fark kullanılır. 1991–2020, motorun tanımıdır: 1991–2020 arasında biten 30 kış. Fark günlük ortalamadan gelir, günün dört saatine aynı eklenir. Paket her çalışmada npz'den baştan kurulur, yani komut kaç kez
çalışırsa çalışsın sonuç aynıdır. Öbür alanlar 1990–2019'da kalır; her kaydın dönemi katalogda "donem" anahtarındadır. Ekim–15 mayıs dışına taşan gün için işlem yapılmaz.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np

B = "https://storage.googleapis.com/weatherbench2/datasets/era5-hourly-climatology/"
ATM, DEN = B + "1990-2019_6h_240x121_equiangular_with_poles_conservative.zarr/", B + "1990-2019_6h_1440x721.zarr/sea_surface_temperature/"
DUZEY = [50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 850, 925, 1000]
AL = [1000, 925, 850, 700, 500, 300, 250, 200, 100, 50]
HARM, SAAT_HARM, DENIZ_HARM = 9, 2, 6
ADIM = {"t": .01, "z": .1, "msl": .01, "t2": .01, "sst": .01}
GUN = np.arange(1, 367)


def taban(gun: np.ndarray, k: int) -> np.ndarray:
    """[gün, 2k+1]: 1, cos, sin …"""
    w = 2 * np.pi * np.asarray(gun, float)[:, None] * np.arange(1, k + 1) / 366
    return np.concatenate([np.ones((len(w), 1)), np.stack([np.cos(w), np.sin(w)], -1).reshape(len(w), -1)], 1)


# --- referans dönemi (7J) --------------------------------------------------------------------------------

ESIT = ("z500", "t850", "msl")
ESKI, YENI = "1990–2019", "1991–2020"
ERA = Path(__file__).resolve().parents[1] / ".cache" / "7i_ufuk" / "era"


def donem_farki(era: Path = ERA) -> dict[str, np.ndarray]:
    """{alan: [5, 29, 144] harmonik katsayı}: 1991–2020 kışlarının normali eksi 1990–2019 takvim yıllarının normali; `durum7i` n ızgarası. Arşivi olmayan makinede hazır kaydından (`sabah35.tohum7j`)."""
    from havadrm.analysis import durum7i as d7
    k = era.with_name("canli_iklim.npz")
    if not (era / "2020.npz").exists() and k.exists():
        with np.load(k) as z:
            return {a: z[f"donem_{a}"].astype("f8") for a in ESIT}
    XX, XY = {k: 0. for k in "ab"}, {(k, a): 0. for k in "ab" for a in ESIT}
    kis = {k: set() for k in "ab"}
    for y in range(1990, 2021):                                               # dosya adı kışın bittiği yıldır
        z = d7.oku(era / f"{y}.npz", ("gun", *ESIT))
        g = z["gun"].astype("M8[D]")
        yil = g.astype("M8[Y]").astype(int) + 1970
        for k, m in (("a", (yil >= 1990) & (yil <= 2019)), ("b", np.full(len(g), y >= 1991))):
            if not m.any():
                continue
            kis[k].add(y)
            H = d7._temel(g[m], 2)
            XX[k] = XX[k] + H.T @ H
            for a in ESIT:
                x = z[a][m].reshape(m.sum(), -1).astype("f8")
                if not np.isfinite(x).all():
                    raise SystemExit(f"{y} {a}: eksik değer")
                XY[k, a] = XY[k, a] + H.T @ x
    if len(kis["b"]) != 30:
        raise SystemExit("1991–2020 kışları tam değil")
    return {a: (np.linalg.solve(XX["b"], XY["b", a]) - np.linalg.solve(XX["a"], XY["a", a])).reshape(5, len(d7.NLA), len(d7.NLO)) for a in ESIT}


def mevsimde(gun) -> bool:
    """Dönem farkı yalnız ekim–15 mayıs için bilinir."""
    a = np.datetime64(gun, "D").astype(object)
    return a.month >= 10 or (a.month, a.day) <= (5, 15)


def fark_al(F: dict[str, np.ndarray], ad: str, gun, la, lo) -> np.ndarray:
    """Dönem farkı o günde, verilen düğümlerde. Kayıt mevsimi dışı hatadır."""
    from havadrm.analysis import durum7i as d7
    g = np.datetime64(gun, "D")
    if not mevsimde(g):
        raise SystemExit(f"{g}: dönem farkı yalnız ekim–15 mayıs için bilinir")
    x = np.tensordot(d7._temel(np.array([g]), 2)[0], F[ad], 1)
    return d7.ara(x, d7.NLA, d7.NLO, np.clip(la, d7.NLA[-1], d7.NLA[0]), np.asarray(lo) % 360)


def donem(klasor, F: dict[str, np.ndarray] | None = None) -> dict:
    """Bir günün iklim ve iklimh paketlerinde üç alanı 1991–2020'ye taşır, dönemleri kataloga yazar → {ürün/alan: [en küçük, en büyük fark]}. Günlerden biri kayıt mevsiminin dışındaysa hiçbir paket yazılmaz, normal 1990–2019'da kalır ve {} döner."""
    from datetime import datetime, timedelta

    from havadrm.analysis import harita_alan as ha
    from havadrm.analysis import harita_paket as hp
    klasor = Path(klasor)
    K = hp.katalog_oku(klasor)
    D, (la, lo), A, out = datetime.fromisoformat(K["gun"]), hp.dugum("c"), {}, {}
    S = {u: max((max(x["c"]["saat"]) for a in ESIT if (x := K["alan"].get(f"{u}/{a}"))), default=-1) for u in ("iklim", "iklimh")}
    son = max(S["iklim"] // 24, 7 * S["iklimh"] + 7)                          # ilk paket yazılmadan önce bakılır: yarım kalan iş paket ile katalogu ayırır
    if not all(mevsimde((D + timedelta(days=i)).date()) for i in range(son + 1)):
        print(f"normal {ESKI} olarak kaldı: {K['gun']} ile {(D + timedelta(days=son)).date()} arası ekim–15 mayıs dışına çıkıyor", flush=True)
        return {}
    F = F or donem_farki()

    def kare(ad, s):
        t = D + timedelta(hours=s)
        d = fark_al(F, ad, t.date(), la, lo)
        r = out.setdefault(ad, [np.inf, -np.inf])
        r[:] = min(r[0], float(d.min())), max(r[1], float(d.max()))
        return ha.iklim(ad, t) + d
    for ad in ESIT:
        for urun in ("iklim", "iklimh"):
            x = K["alan"].get(f"{urun}/{ad}")
            if not x:
                continue
            S = x["c"]["saat"]
            if urun == "iklim":
                V, kay = [kare(ad, s) for s in S], "türetilmiş: ERA5 1990–2019 günlük normalinin yıllık eğrisi + 1991–2020 farkı (2,5° günlük ortalamalardan)"
            else:                                                             # `uret_hafta` ile aynı kareler: haftanın koşuda olan günleri, 00 ve 12 UTC
                n = K["urun"]["iklimh"]["gun_sayisi"]
                V, kay = [np.mean([kare(ad, 24 * (7 * h + 1 + i) + q) for i in range(n[h]) for q in (0, 12)], 0) for h in S], "türetilmiş: haftanın 00 ve 12 UTC karelerinin ortalaması; normal 1991–2020"
            A[f"{urun}/{ad}"] = hp.yaz(klasor, urun, ad, {"c": (S, np.stack(V))}, kay, .1 if ad == "t850" else None) | {"donem": YENI}
    A |= {ad: x | {"donem": ESKI} for ad, x in K["alan"].items() if ad.split("/")[0] in ("iklim", "iklimh") and ad not in A}
    soz = "Normalin dönemi alana göre değişir: 500 hPa yüksekliği, 850 hPa sıcaklığı ve yer basıncı 1991–2020, öbür alanlar 1990–2019."
    U = {u: K["urun"][u] | {"ad": ad, "not": soz} for u, ad in (("iklim", "ERA5 normali"), ("iklimh", "ERA5 normali, haftalık")) if u in K["urun"]}
    hp.ekle(klasor, U, A)
    return out


def main() -> None:
    if sys.argv[1:2] == ["donem"]:
        F = donem_farki()
        for k in sys.argv[2:]:
            print(k, {a: [round(x, 2) for x in r] for a, r in donem(k, F).items()}, flush=True)
        return
    from numcodecs import Blosc
    cik = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "havadrm" / "data" / "harita_iklim.npz"
    ist = httpx.Client(timeout=120, headers={"User-Agent": "python-httpx"})
    say = [0, 0]

    def parca(u: str) -> bytes:
        for k in range(5):
            try:
                r = ist.get(u)
                if r.status_code == 200:
                    say[0] += 1
                    say[1] += len(r.content)
                    return Blosc().decode(r.content)
            except httpx.HTTPError:
                pass
            time.sleep(1 + k)
        raise SystemExit(f"inmedi: {u}")

    t0 = time.time()
    J, I = np.rint((np.arange(85.5, 14.9, -1.5) + 90) / 1.5).astype(int), np.rint((np.arange(-90, 75.1, 1.5) % 360) / 1.5).astype(int)
    out, hata = {}, {}

    def yil(ad: str, l: int | None) -> np.ndarray:
        """[saat 4, gün 366, (düzey 3,) enlem, boylam]"""
        def bir(d):
            a = np.frombuffer(parca(ATM + f"{ad}/0.{d}." + (f"{l}." if l is not None else "") + "0.0"), "<f4").reshape((4, 30) + ((3,) if l is not None else ()) + (240, 121))
            return a[..., I, :][..., J].swapaxes(-1, -2)
        with ThreadPoolExecutor(6) as ex:
            return np.concatenate(list(ex.map(bir, range(13))), 1)[:, :366]

    X, Y = taban(GUN, HARM), taban(GUN, SAAT_HARM)
    Xp, Yp = np.linalg.pinv(X), np.linalg.pinv(Y)

    def uydur(ad: str, a: np.ndarray) -> None:
        """a: [saat, gün, enlem, boylam], kullanılan birimde."""
        if not np.isfinite(a).all():
            raise SystemExit(f"{ad}: eksik değer")
        q = ADIM[ad if ad in ADIM else ad[0]]
        m, s = a.mean(0, dtype="float64"), a.shape[2:]
        k = Xp @ m.reshape(366, -1)
        h = np.stack([Yp @ (a[i] - m).reshape(366, -1) for i in range(3)])      # 18 UTC öbür üçünün eksi toplamıdır
        k0, ks, hs = k[0].astype("float32"), np.rint(k[1:] / q), np.rint(h / q)
        if max(np.abs(ks).max(), np.abs(hs).max()) > 32000:
            raise SystemExit(f"{ad}: katsayı sığmıyor")
        out[f"{ad}_ort"], out[f"{ad}_yil"], out[f"{ad}_saat"] = k0.reshape(s), ks.astype("int16").reshape(-1, *s), hs.astype("int16").reshape(3, -1, *s)
        g, sa = k0 + X[:, 1:] @ (ks * q), np.stack([Y @ (x * q) for x in hs])
        sa = np.concatenate([sa, -sa.sum(0, keepdims=True)])
        e = np.abs((g + sa).reshape(a.shape) - a)
        hata[ad] = [round(float(np.sqrt((e ** 2).mean())), 3), round(float(np.quantile(e, .999)), 3), round(float(e.max()), 3)]
        print(ad, "karekök ortalama hata, binde 999, en büyük:", hata[ad], flush=True)

    for ad, v, b in (("t", "temperature", lambda x: x - 273.15), ("z", "geopotential", lambda x: x / 9.80665)):
        for l in sorted({DUZEY.index(d) // 3 for d in AL}):
            a = yil(v, l)
            for d in AL:
                if DUZEY.index(d) // 3 == l:
                    uydur(f"{ad}{d}", b(a[:, :, DUZEY.index(d) % 3].astype("float64")))
    uydur("msl", yil("mean_sea_level_pressure", None).astype("float64") / 100)
    uydur("t2", yil("2m_temperature", None).astype("float64") - 273.15)

    # deniz: g ızgarasının 0,5° ve y ızgarasının 0,25° düğümleri
    sec = {"g": (np.arange(20, 301, 2), np.arange(-360, 301, 2) % 1440), "y": (np.arange(160, 241), np.arange(40, 201))}

    def den(c):
        a = np.frombuffer(parca(DEN + f"1.{c}.0.0"), "<f4").reshape(-1, 3, 721, 1440)[0]
        return {k: a[:, j][:, :, i] - 273.15 for k, (j, i) in sec.items()}
    with ThreadPoolExecutor(4) as ex:
        L = list(ex.map(den, range(122)))
    Xd = taban(GUN, DENIZ_HARM)
    for k in sec:
        a = np.concatenate([x[k] for x in L])[:366].astype("float64")
        var = np.isfinite(a).all(0)
        c = np.zeros((Xd.shape[1], *var.shape))
        c[:, var] = np.linalg.pinv(Xd) @ a[:, var]
        n = np.rint(c / ADIM["sst"])
        n[0][~var] = -32768
        out[f"sst_{k}"] = n.astype("int16")
        e = np.abs(Xd @ (n[:, var] * ADIM["sst"]) - a[:, var])
        hata[f"sst_{k}"] = [round(float(np.sqrt((e ** 2).mean())), 3), round(float(np.quantile(e, .999)), 3), round(float(e.max()), 3)]
        print("sst", k, "deniz düğümü", int(var.sum()), "bazı günler eksik", int((np.isfinite(a).any(0) & ~var).sum()), hata[f"sst_{k}"], flush=True)
    bilgi = {"kaynak": "ERA5 1990–2019 (Copernicus), WeatherBench2 iklim özeti", "adim": ADIM, "harmonik": [HARM, SAAT_HARM, DENIZ_HARM], "duzey": AL, "hata": hata, "eksik": [30, 10], "istek": say[0], "bayt": say[1]}
    np.savez_compressed(cik, bilgi=json.dumps(bilgi, ensure_ascii=False), **out)
    print(cik, cik.stat().st_size, "bayt;", say[0], "istek", say[1] // 10 ** 6, "MB", round(time.time() - t0), "sn")


if __name__ == "__main__":
    main()
