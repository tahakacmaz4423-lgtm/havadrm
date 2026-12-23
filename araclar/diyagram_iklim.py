"""İstanbul üzerinde 850 hPa günlük ortalama sıcaklığının 1991–2020 iklimi (diyagramların normal çizgisi ve olağan oranlar).

  python araclar/desen_egitim.py    # önce: .cache/ncep_t_YYYY.npy
  python araclar/diyagram_iklim.py  → havadrm/data/t850_istanbul.json
NCEP/NCAR 5°×10° noktalarından 41K 29D'ye çift doğrusal ara değer; her takvim günü için ±10 günlük pencere.
"""
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np

v, doy = [], []
for y in range(1991, 2021):
    a = np.load(f".cache/ncep_t_{y}.npy")
    a = a - 273.15 if a.mean() > 100 else a
    row = lambda la: 0.1 * a[:, int((80 - la) / 5), 2] + 0.9 * a[:, int((80 - la) / 5), 3]
    v.append(0.8 * row(40) + 0.2 * row(45))
    doy += [min((date(y, 1, 1) + timedelta(i)).timetuple().tm_yday, 365) - 1 for i in range(len(a))]
v, doy = np.concatenate(v), np.array(doy)
near = [v[np.abs((doy - k + 182) % 365 - 182) <= 10] for k in range(365)]
out = {"kaynak": "NCEP/NCAR yeniden analizi 1991–2020", "ort": [round(float(x.mean()), 1) for x in near],
       "p10": [round(float(np.percentile(x, 10)), 1) for x in near], "p90": [round(float(np.percentile(x, 90)), 1) for x in near],
       "f5": [round(float((x <= -5).mean()), 3) for x in near], "f8": [round(float((x <= -8).mean()), 3) for x in near]}
(Path(__file__).resolve().parents[1] / "havadrm" / "data" / "t850_istanbul.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
for k in (0, 20, 45, 75, 340, 357):
    print(k + 1, {n: out[n][k] for n in ("ort", "p10", "p90", "f5", "f8")})
