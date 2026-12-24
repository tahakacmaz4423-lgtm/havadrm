"""Haftanın en soğuk gününün olağanı → havadrm/data/soguk_gun.npz (1991–2020, NCEP/NCAR günlük 850 hPa; desen_egitim.py önbelleği)

  fark  [gün sayısı 3–7, ay, enlem 80–20K 5°, boylam 10°]  dönemin en soğuk gününün ortancası − dönemin günlük normali (0,1 °C)
  pay   [gün sayısı 3–7, ay]  İstanbul'da en az bir günü ≤ −8 °C olan dönemlerin payı
Çalıştırma: python araclar/soguk_gun_uret.py
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).parent)]
from desen_egitim import download  # noqa: E402

from havadrm.analysis import anomali as an, soguk_yon as sy  # noqa: E402

if __name__ == "__main__":
    with ThreadPoolExecutor(6) as ex:
        t = np.concatenate(list(ex.map(download, [(y, "t") for y in range(1991, 2021)])))
    t = t - 273.15 if t.mean() > 150 else t
    g = [date(1991, 1, 1) + timedelta(days=i) for i in range(len(t))]
    j, i = ((90 - sy.LA) / 2.5).astype(int), (sy.LO / 2.5).astype(int)
    n = np.stack([an.normal("t850", [date(2021, 1, 1) + timedelta(days=k)])[0][np.ix_(j, i)] for k in range(365)])
    n = n[[min(d.timetuple().tm_yday, 365) - 1 for d in g]]
    ist = lambda a: 0.8 * (0.9 * a[:, 8, 3] + 0.1 * a[:, 8, 2]) + 0.2 * (0.9 * a[:, 7, 3] + 0.1 * a[:, 7, 2])      # 41K 29D
    ti, fark, pay = ist(t), np.zeros((5, 12, 13, 36)), np.zeros((5, 12))
    for a, k in enumerate(range(3, 8)):
        w = np.lib.stride_tricks.sliding_window_view(t, k, axis=0).min(-1) - np.lib.stride_tricks.sliding_window_view(n, k, axis=0).mean(-1)
        wi = np.lib.stride_tricks.sliding_window_view(ti, k).min(-1)
        ay = np.array([g[q + k // 2].month for q in range(len(w))])
        for m in range(12):
            fark[a, m], pay[a, m] = np.median(w[ay == m + 1], axis=0), (wi[ay == m + 1] <= an.T850_COLD).mean()
    np.savez_compressed(an.SOGUK_GUN, fark=np.rint(fark * 10).astype("int8"), pay=pay.astype("float32"))
    print("7 gün", dict(zip(range(1, 13), pay[4].round(3).tolist())), "\n4 gün", pay[1].round(3).tolist(), "\nİstanbul farkı Ocak", fark[:, 0, 8, 3].round(1).tolist())
