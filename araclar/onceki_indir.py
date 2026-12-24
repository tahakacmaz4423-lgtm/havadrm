"""Bir ve iki gün önceden verilmiş saatlik tahminler (Open-Meteo Previous Runs), beş gözlem noktasında.  → .cache/onceki

  python araclar/onceki_indir.py        # sunucuya göre 1–10 dk; inen kışlar yeniden indirilmez
Arşiv 2024 başında başlar ve yalnız yer seviyesini içerir: 850 hPa alanlarının eski tahminleri bu kaynakta yoktur.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.sources import metar  # noqa: E402

D = Path(__file__).resolve().parents[1] / ".cache/onceki"
URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
ALAN = ["precipitation", "temperature_2m", "relative_humidity_2m"]
MODEL = {"GFS": "gfs_seamless", "ICON": "icon_eu", "ARPEGE": "arpege_europe", "ECMWF": "ecmwf_ifs025"}
VADE = (1, 2)


def parca(j):
    import httpx
    m, a, b = j
    f = D / f"{m}_{a}.json"
    if f.exists():
        return f.name, 200, ""
    P = list(metar.ISTASYON.values())
    q = {"latitude": ",".join(str(p.lat) for p in P), "longitude": ",".join(str(p.lon) for p in P), "models": MODEL[m], "hourly": ",".join(f"{v}_previous_day{k}" for v in ALAN for k in VADE), "start_date": a, "end_date": b, "timezone": "UTC"}
    for n in range(4):
        try:
            r = httpx.get(URL, params=q, timeout=60)
        except httpx.HTTPError as e:
            if n == 3:
                return f.name, 0, type(e).__name__
            continue
        if r.status_code != 429 or "Daily" in r.text:      # günlük hak dolduysa beklemek işe yaramaz
            break
        time.sleep(5 * (n + 1))
    if r.status_code == 200:
        f.write_text(r.text)
    return f.name, r.status_code, "" if r.status_code == 200 else r.text[:200]


if __name__ == "__main__":
    D.mkdir(parents=True, exist_ok=True)
    J, son = [], date.today() - timedelta(1)
    for y in range(2024, 2028):
        for a, b in ((date(y - 1, 11, 1), date(y, 1, 15)), (date(y, 1, 16), date(y, 3, 31))):
            if date(2024, 1, 1) < a < son:
                J += [(m, a.isoformat(), min(b, son).isoformat()) for m in MODEL]
    if len(sys.argv) > 1:
        J = J[:int(sys.argv[1])]
    with ThreadPoolExecutor(2) as ex:
        for r in ex.map(parca, J):
            print(*r, flush=True)
