"""Soğuk hava geçişinin tanımı gerçek kışlarda: günlük değerlerle (eski) ve aynı saatte (tasinim.py), ERA5 2005–2023.  → .cache/gecis

  python araclar/gecis_olcum.py        # ilk seferde ≈ 7 dk iner, sonra birkaç saniye; WeatherBench 2 arşivi 10 Ocak 2023'te biter
Kar günü: havadrm/data/era5_istanbul_snow.json. Eşikler burada seçilmez, yalnız sınanır.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
from araclar.ecmwf_kar_olcum import bloklar  # noqa: E402
from araclar.era5_indir import NX, NY, T0, W  # noqa: E402
from havadrm.analysis import outbreak as ob, tasinim as ta  # noqa: E402
from havadrm.analysis.thermo import in_sector, vector_mean_direction  # noqa: E402

D = KOK / ".cache/gecis"
KISLAR = range(2005, 2023)


def indir(y: int) -> None:
    """Kasım–Mart, 6 saatte bir: [an, (T850, u850, v850, basınç), nokta]"""
    import httpx
    f = D / f"era5_{y}.npz"
    if f.exists():
        return
    saat = lambda *a: int(datetime(*a, tzinfo=timezone.utc).timestamp() // 3600)
    H = range(saat(y, 10, 30), min(saat(y + 1, 4, 3), saat(2023, 1, 10)) + 1, 6)
    P = [round((90 - p.lat) / .25) * NX + round(p.lon / .25) for p in ob.PTS]
    c = httpx.Client(timeout=60, limits=httpx.Limits(max_connections=60))
    c.havuz = ThreadPoolExecutor(30)

    def bir(h):
        n = (h - T0) // 6
        a = [bloklar(c, f"{W}/{v}/{n}.0.0.0", [10 * NY * NX + i for i in P]) for v in ("temperature", "u_component_of_wind", "v_component_of_wind")]
        return [*a, bloklar(c, f"{W}/mean_sea_level_pressure/{n}.0.0", P)]
    with ThreadPoolExecutor(12) as ex:
        np.savez(f, h=np.array(H), pts=np.array(list(ex.map(bir, H))))


def noktalar(y: int) -> dict:
    """ERA5, tek üyeli model biçiminde; saatler UTC+3."""
    z = np.load(D / f"era5_{y}.npz")
    t, u, v, p = z["pts"].transpose(1, 2, 0)
    ts = [datetime(1970, 1, 1) + timedelta(hours=int(h) + 3) for h in z["h"]]
    return {k.key: {"times": ts, "data": {ta.T: t[i][None] - 273.15, ta.HIZ: np.hypot(u[i], v[i])[None], ta.MSL: p[i][None] / 100,
                                          ta.YON: (np.degrees(np.arctan2(-u[i], -v[i])) % 360)[None]}} for i, k in enumerate(ob.PTS)}


def eski(p: dict) -> dict[date, tuple[bool, bool]]:
    """8792711'e kadarki tanım: günün en düşük sıcaklığı + günün ortalama yönü; hız yok, ulaşma aynı günü de sayar."""
    G = {}
    for i, t in enumerate(p["istanbul"]["times"]):
        G.setdefault(t.date(), []).append(i)
    G = {d: ix for d, ix in G.items() if len(ix) >= 3}
    al = lambda k, a, ix: p[k]["data"][a][0, ix]
    kapi = {d: any(al(k, ta.T, ix).min() <= s and in_sector(vector_mean_direction(al(k, ta.YON, ix)), y) for k, s, y in ta.KAPI.values()) for d, ix in G.items()}
    ist = {d: al("istanbul", ta.T, ix).min() <= ta.IST_T850 for d, ix in G.items()}
    return {d: (kapi[d], kapi[d] and any(ist.get(d + timedelta(k)) for k in range(3))) for d in G}


if __name__ == "__main__":
    D.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as ex:
        list(ex.map(indir, KISLAR))
    K = {date.fromisoformat(x) for x in json.loads((KOK / "havadrm/data/era5_istanbul_snow.json").read_text())["snow_days"]}
    E, Y = {}, {}
    for y in KISLAR:
        p = noktalar(y)
        yeni = {d: r for d, r in ta.scan(p).items() if d.month in (11, 12, 1, 2, 3) and r["both"] is not None}
        e = eski(p)
        Y |= {d: (r["gate"] > 0, r["both"] > 0) for d, r in yeni.items()}
        E |= {d: e[d] for d in yeni}
    kar = lambda d: any(d + timedelta(k) in K for k in range(3))
    oran = lambda S: f"{len(S):4d} gün, 0–2 günde kar {np.mean([kar(d) for d in S]):.2f}" if S else "   0 gün"
    print(len(Y), "gün;", oran(list(Y)))
    for j, ad in enumerate(("geçiş", "geçiş ve İstanbul'a ulaşma")):
        a, b = ({d for d in R if R[d][j]} for R in (E, Y))
        print(f"{ad}\n  eski  {oran(sorted(a))}\n  yeni  {oran(sorted(b))}\n  silinen  {oran(sorted(a - b))}\n  eklenen  {oran(sorted(b - a))}")
    for ad, R in (("eski", E), ("yeni", Y)):
        k = [d for d in R if d in K]
        print(ad, "kar gününden önceki 0–2 günde geçiş görülen pay", round(np.mean([any(R.get(d - timedelta(i), (0,))[0] for i in range(3)) for d in k]), 3), "/", len(k),
              "| ulaşmayan geçiş", oran([d for d in R if R[d][0] and not R[d][1]]))
