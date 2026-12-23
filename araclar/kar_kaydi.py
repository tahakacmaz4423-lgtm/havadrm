"""ERA5 İstanbul kar günü kaydını karneyle aynı açık arşivden kurar (1950 – bugün) ve "normal"in tarifini sınar.

  python -W ignore araclar/kar_kaydi.py           # indir, ≈ 40 sn → .cache/kar_kaydi.json {gün: 4 noktanın en yükseği, cm}
  python -W ignore araclar/kar_kaydi.py sina      # sonraki kışı hangi tarif daha iyi biliyor (1981–2026, yalnız geçmişe bakarak)
  python -W ignore araclar/kar_kaydi.py yaz       # → havadrm/data/era5_istanbul_snow.json; ardından desen_egitim, iklim_uret,
                                                  #   hareket_olcum yaz, hareket_sinav yaz yeniden koşulur
Tanım karneyle aynıdır: yerel gün, 1 mm su = 0,7 cm kar. Yıllık dosyası olmayan yıllar parça dosyalardan okunur.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.analysis import karne  # noqa: E402
from havadrm.config import POINTS, TZ  # noqa: E402
from havadrm.sources import om  # noqa: E402

F = Path(".cache/kar_kaydi.json")


def yil(y: int) -> np.ndarray:
    """[saat] × 4 nokta, UTC; h: önceki saatin toplamı (mm su)"""
    la0, lo0, da, do, *_ = om.GRID["copernicus_era5"]
    r = om._guard(lambda: om._open(f"data/copernicus_era5/snowfall_water_equivalent/year_{y}.om"))
    n = 24 * (366 if y % 4 == 0 else 365)
    return np.stack([np.array(r[round((q.lat - la0) / da), round((q.lon - lo0) / do), 0:n]).ravel() for q in POINTS], 1)


def main():
    tz, per = ZoneInfo(TZ), {}
    Y = list(range(1950, 2022))
    with ThreadPoolExecutor(8) as ex:
        for y, a in zip(Y, ex.map(yil, Y)):
            t0 = datetime(y, 1, 1, tzinfo=timezone.utc)
            for i in np.flatnonzero(np.nan_to_num(a).max(1) > 0):
                d = (t0 + timedelta(hours=int(i) - 1)).astimezone(tz).date()
                per[d] = per.get(d, 0) + a[i]
    out = {str(d): round(float(np.nanmax(v) * .7), 1) for d, v in sorted(per.items())}
    for y in range(2022, date.today().year + 2):
        for son in (date(y, 1, 10), date(y, 4, 30), date(y, 12, 31)):
            if son <= date.today() - timedelta(8):
                out |= {k: v for k, v in karne._archive(son)["days"].items() if k >= "2021-12-31"}
    F.write_text(json.dumps(out))
    print(len(out), max(out))


def yaz():
    """1991'den son tamamlanan kışın sonuna kadar."""
    K = json.loads(F.read_text())
    son = date.today().year - (date.today().month < 7)
    g = [k for k, v in sorted(K.items()) if v >= 1 and "1991-01-01" <= k <= f"{son}-06-30"]
    (Path(__file__).resolve().parents[1] / "havadrm/data/era5_istanbul_snow.json").write_text(json.dumps(
        {"source": "ERA5 (Open-Meteo açık arşivi, karneyle aynı kaynak), günlük kar >= 1 cm, İstanbul 4 noktadan herhangi biri",
         "start": "1991-01-01", "end": f"{son}-06-30", "snow_days": g}, ensure_ascii=False))
    print(len(g), g[0], g[-1])


def sina():
    """Her kış için normal yalnız önceki kışlardan kurulur; ölçüt o kışın günlük Brier puanı (son 30 kışa göre fark)."""
    K = json.loads(F.read_text())
    Y = np.arange(1951, date.today().year + (date.today().month > 6))
    A = np.array([[K.get(str(date(y - 1, 11, 1) + timedelta(i)), 0) >= 1 for i in range(151)] for y in Y], float)

    def egri(a, w):
        x = (a * w[:, None]).sum(0) / w.sum()
        return np.convolve(np.pad(x, 15, mode="edge"), np.ones(31) / 31, "valid")

    def egilim(j):
        n = A[j - 30:j].sum(1)
        return egri(A[j - 30:j], np.ones(30)) * max(.2, np.polyval(np.polyfit(np.arange(30), n, 1), 30) / n.mean())
    T = {f"son {n} kış": lambda j, n=n: egri(A[j - n:j], np.ones(n)) for n in (30, 5, 10, 15, 20)}
    T |= {"bütün kışlar": lambda j: egri(A[:j], np.ones(j)), "30 kışın eğilimi uzatılmış": egilim}
    J, rng, ref = np.where(Y >= 1981)[0], np.random.default_rng(1), None
    print("on yıl başına kar günü:", {int(a): round(float(A[(Y >= a) & (Y < a + 10)].sum(1).mean()), 1) for a in range(1951, 2027, 10)})
    for k, f in T.items():
        P = np.array([f(j) for j in J])
        b, e = ((P - A[J]) ** 2).mean(1) * 1e5, P.sum(1) - A[J].sum(1)
        ref = b if ref is None else ref
        bs = [(b - ref)[rng.integers(0, len(J), len(J))].mean() for _ in range(2000)]
        print(f"{k:28s} Brier farkı {np.mean(b - ref):+6.1f}e-5 [{np.percentile(bs, 5):+.0f}, {np.percentile(bs, 95):+.0f}]  "
              f"kış toplamında hata {np.sqrt((e ** 2).mean()):.2f} gün  bugünkü değer {f(len(Y)).sum():.1f} gün")


if __name__ == "__main__":
    {"yaz": yaz, "sina": sina}.get(sys.argv[1] if len(sys.argv) > 1 else "", main)()
