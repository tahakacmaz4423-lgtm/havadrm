"""Harita motorunun (7I) iklim karşılığı: ERA5 1990–2019, WeatherBench2'nin açık saatlik iklim özeti → havadrm/data/harita_iklim.npz

  python -m araclar.harita_iklim [ÇIKTI]        # bir kez çalışır; numcodecs ister (çalışma zamanında gerekmez)

Atmosfer 1,5° (00/06/12/18 UTC, 366 gün), deniz yüzeyi 0,25° (18 UTC). Her düğümde günlük ortalama yıllık ortalama + HARM harmonikle, saatin günlük ortalamadan sapması yıllık ortalama + SAAT_HARM
harmonikle saklanır. Uydurma hatası özgün değerlere göre ölçülür, yazdırılır ve dosyaya konur. 30 ve 10 hPa bu kaynakta yoktur. ERA5: Copernicus Climate Change Service.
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


def main() -> None:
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
