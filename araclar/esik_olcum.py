"""1500 metre (850 hPa) sıcaklığına göre İstanbul'da yağış ne olarak düşüyor?  python araclar/esik_olcum.py   (≈ 10 sn)

Gözlem: havalimanlarının saatlik yağış türü (Kasım–Mart 2005–2022). Sıcaklık: ERA5, 41K 29D, 6 saatlik analizler arasında doğrusal.
Veri: model_indir.py ve era5_indir.py. İkinci tablo günlük: ERA5 günlük ortalaması ve karneyle aynı kar kaydı (≥ 1 cm).
"""
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

D = Path(__file__).resolve().parents[1] / ".cache/egitim"
AD = {"170600": "Florya (Atatürk)", "170630": "Sabiha Gökçen", "LTFM": "İstanbul Hav."}
SINIR = [-99, -12, -10, -9, -8, -7, -6, -5, -4, -3, -2, 0]


def main():
    z = np.load(D / "era5.npz")
    h, t = z["h"], z["ust"][:, list(z["ad"]).index("t850")]
    t = t - (273.15 if np.nanmean(t) > 100 else 0)
    ok = np.isfinite(t)
    h, t = h[ok], t[ok]
    S = {}
    for f in sorted(D.glob("g_*.csv")):
        k = f.stem.split("_")[1]
        for r in csv.reader(f.open()):
            s = int(r[0]) / 60
            i = np.searchsorted(h, s)
            if r[1] in ("yok", "") or not 0 < i < len(h) or h[i] - h[i - 1] > 6:
                continue
            w = (s - h[i - 1]) / (h[i] - h[i - 1])
            S.setdefault(k, {}).setdefault(int(s), []).append((r[1], (1 - w) * t[i - 1] + w * t[i]))
    print({k: (len(v), sorted({x[0] for q in v.values() for x in q})) for k, v in S.items()})
    for k in (*S, "hepsi"):
        L = [q for a, v in S.items() if k in (a, "hepsi") for q in v.values()]
        T = np.array([np.mean([x[1] for x in q]) for q in L])
        tur = np.array([(lambda a: "kar" if a == {"kar"} else "yağmur" if a == {"yağmur"} else "karışık")({x[0] for x in q}) for q in L])
        print(f"\n{AD.get(k, k)}: yağışlı saat {len(L)}")
        for a, b in zip(SINIR, SINIR[1:]):
            m = (T > a) & (T <= b)
            if m.sum() >= 10:
                print(f"  {a if a > -99 else '':>4} … {b:>3}°  n={m.sum():4d}  kar %{100 * (tur[m] == 'kar').mean():3.0f}  karışık %{100 * (tur[m] == 'karışık').mean():3.0f}  yağmur %{100 * (tur[m] == 'yağmur').mean():3.0f}")
    f = Path(".cache/kar_kaydi.json")
    if f.exists():
        K, G = json.loads(f.read_text()), {}
        for a, b in zip(h, t):
            G.setdefault(datetime.fromtimestamp((int(a) + 3) * 3600, timezone.utc).date(), []).append(b)
        yag = {datetime.fromtimestamp((s + 3) * 3600, timezone.utc).date() for v in S.values() for s in v}
        x = np.array([(np.mean(v), np.min(v), K.get(str(d), 0) >= 1, d in yag) for d, v in G.items() if len(v) >= 4 and d.month in (11, 12, 1, 2, 3)], float)
        for j, ad in ((0, "günlük ortalama"), (1, "günün en düşüğü")):
            print(f"\n{ad} (yağışlı gün): ≥ 1 cm kar")
            for a, b in zip(SINIR, SINIR[1:]):
                m = (x[:, j] > a) & (x[:, j] <= b) & (x[:, 3] > 0)
                if m.sum() >= 8:
                    print(f"  {a if a > -99 else '':>4} … {b:>3}°  n={m.sum():3d}  %{100 * x[m, 2].mean():.0f}")


if __name__ == "__main__":
    sys.exit(main())
