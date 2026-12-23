"""Geçmiş kar provası: uygulamayı eski bir günde, o günün ham tahminleriyle baştan sona çalıştırır.

  python -W ignore araclar/prova.py kos [N]      # N paralel süreç; sonuçlar .cache/prova/<gün>.json
  python -W ignore araclar/prova.py ozet         # gerçekleşenle (ERA5) karşılaştırma

Arşivde olmayan kaynaklar (GEM, istasyon indeksleri, MJO, 10 hPa rüzgarı, deniz sıcaklığı) o gün alınamamış sayılır; deniz sıcaklığı
için ay normali kullanılır, GEFS 16 günle sınırlanır. ECMWF'nin 0,25° üyeleri Şubat 2024'ten beri var; daha eski olaylarda yalnız GEFS çalışır.
Bugünün verisi geçmişe sızmasın diye canlı kaynakların hepsi kapatılır.
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
D = KOK / ".cache/prova"
# (ad, ilk kar günü, son kar günü); ERA5'te 4 noktanın en yükseği ≥ 1 cm
OLAY = [("Ocak 2022", "2022-01-21", "2022-01-26"), ("Mart 2022", "2022-03-10", "2022-03-13"), ("Şubat 2023", "2023-02-05", "2023-02-08"),
        ("Şubat 2025", "2025-02-20", "2025-02-23"), ("Yılbaşı 2026", "2026-01-01", "2026-01-01"), ("Ocak 2026", "2026-01-18", "2026-01-19")]
ONCE = (10, 7, 5, 3, 1)
# kar yağmayan dönemler: yanlış alarm sınaması
BOS = ["2022-12-20", "2023-12-15", "2024-01-05", "2024-01-20", "2024-02-10", "2024-12-15", "2025-01-10", "2026-01-28"]


def gunler():
    return sorted({*(str(date.fromisoformat(a) - timedelta(k)) for _, a, _ in OLAY for k in ONCE), *BOS})


def bir(gun: str) -> None:
    """Alt süreç: o günün sabah raporu (05:41 UTC = 08:41 İstanbul)."""
    os.environ["HAVADRM_SIMDI"] = f"{gun}T05:41:00+00:00"
    sys.path.insert(0, str(KOK))
    from havadrm import app_data, net
    from havadrm.net import FetchError
    from havadrm.sources import mjo, seasonal, stratosphere, teleconnections

    def kapali(*a, **k):
        raise FetchError("provada kapalı")
    import havadrm.analysis.climatology as clim
    import havadrm.sources.ensemble as ens
    import havadrm.sources.marine as marine
    for m in (ens, marine, clim):
        for ad in ("fetch_json", "fetch_text"):
            if hasattr(m, ad):
                setattr(m, ad, kapali)
    seasonal.fetch_json = kapali
    from havadrm.analysis import anomali
    from havadrm.analysis.snow import MM_CM
    from havadrm.analysis.thermo import wet_bulb
    from havadrm.sources import arsiv
    arsiv.GLOBAL, anomali.points = (), lambda: ()                 # haftalık dünya haritası provada gerekmez
    var = arsiv._get(arsiv._ec_url(datetime.fromisoformat(gun + "T00:00:00+00:00") - timedelta(1), 24) + ".index")
    var = {(x["param"], x.get("levelist")) for x in map(json.loads, var.text.splitlines())} if var else set()
    eksik = [k for k, v in arsiv.EC_FIELD.items() if v not in var] if var else []
    arsiv.MODELS["gfs05"] = (*arsiv.MODELS["gfs05"][:2], 16)         # hız: uzak hedef ayrıca sınandı (iddia_olcum.py)
    arsiv.GE_FIELD.pop("z50")
    for k in eksik:
        arsiv.EC_FIELD.pop(k)
    yukle = arsiv.load

    def load(model, points, days, variables, *a):                 # Mart 2025'ten önce ECMWF üyelerinin kar alanı yok: faz tanısı kullanılır
        if model != "ecmwf_ifs025" or "sf" not in eksik or "snowfall" not in variables:
            return yukle(model, points, days, variables, *a)
        out = yukle(model, points, days, [v for v in variables if v != "snowfall"], *a)
        for r in out.values():
            d = r["data"]
            d["snowfall"] = np.where((d["temperature_850hPa"] <= -3) & (wet_bulb(d["temperature_2m"], d["dew_point_2m"]) <= 1), MM_CM * d["precipitation"], 0.0)
        return out
    arsiv.load = load
    teleconnections.load_all = mjo.load = stratosphere.load = kapali
    net.CACHE_DIR = D / "onbellek" / gun
    from havadrm.report import _nan_to_none, build_report
    t = time.time()
    rep = _nan_to_none(build_report())
    doc = app_data.kar_belgesi(rep)
    (D / f"{gun}.json").write_text(json.dumps({"rep": {k: rep[k] for k in ("days", "karar", "gunluk", "weeks", "errors", "commentary", "sst")}, "hist": doc["history"], "snow": doc["snow"]}, ensure_ascii=False))
    print(gun, round(time.time() - t), "sn", rep["errors"], flush=True)


def kos(n: int) -> None:
    D.mkdir(parents=True, exist_ok=True)
    G = [g for g in gunler() if not (D / f"{g}.json").exists()]
    run = lambda g: subprocess.run([sys.executable, "-W", "ignore", __file__, "bir", g], cwd=KOK)
    with ThreadPoolExecutor(n) as ex:
        list(ex.map(run, G))


def gercek() -> dict[str, float]:
    """ERA5: gün → 4 noktanın en yüksek günlük karı (cm); karnenin kullandığı tanım."""
    f = D / "era5.json"
    if not f.exists():
        sys.path.insert(0, str(KOK))
        from havadrm.analysis import karne
        G, out = [date.fromisoformat(g) for g in gunler()], {}
        for y in sorted({g.year for g in G}):
            for son in {date(y, 5, 1), date(y + 1, 1, 10)}:
                if any(son - timedelta(karne.DAYS) <= g + timedelta(k) < son for g in G for k in (0, 15)):
                    out |= karne._archive(son)["days"]
        f.write_text(json.dumps(out))
    return json.loads(f.read_text())


def ozet() -> None:
    """Her olay için kaç gün önce ne denmiş; kar yağmayan dönemlerde yanlış alarm; bildirim çıkar mıydı."""
    sys.path.insert(0, str(KOK))
    from havadrm.analysis import karne
    O, R = gercek(), {f.stem: json.loads(f.read_text()) for f in sorted(D.glob("20*.json"))}
    kar = lambda a, b: [str(d) for k in range((b - a).days + 1) if O[str(d := a + timedelta(k))] >= 1]          # gerçeği bilinmeyen gün "kar yok" sayılmaz: hata verir

    def satir(g, onceki):
        r = R[g]["rep"]
        k, t = r["karar"] or {}, date.fromisoformat(g)
        y = k.get("yakin")
        m = f"{100 * y['pay']:3.0f}% (normal {100 * y['base']:2.0f}%) {y['start'][5:]}…{y['end'][5:]}" if y else "-"
        tuttu = bool(y and kar(date.fromisoformat(y["start"]), date.fromisoformat(y["end"])))
        en = max((d for d in r["days"] if 1 <= d["lead"] <= 15), key=lambda d: d["p"])
        return (f"  {g}  {k.get('baslik', '-'):<42} pencere {m} {'KAR' if tuttu else 'yok'} | en yüksek gün {en['date'][5:]} %{100 * en['p']:.0f} | "
                f"bildirim: {karne.alert(R[g]['hist'], onceki) or '-'}")
    for ad, a, b in OLAY:
        print(f"\n{ad}: gerçek kar {', '.join(f'{g[5:]} {O[g]} cm' for g in kar(date.fromisoformat(a) - timedelta(2), date.fromisoformat(b) + timedelta(2)))}")
        once = []
        for n in ONCE:
            g = str(date.fromisoformat(a) - timedelta(n))
            if g in R:
                P = {d["date"]: d["p"] for d in R[g]["rep"]["days"]}
                print(f"{n:>3} gün önce", satir(g, once), "| olay günleri", " ".join(f"%{100 * P[x]:.0f}" for x in kar(date.fromisoformat(a), date.fromisoformat(b)) if x in P))
                once.append(R[g]["hist"])
    print("\nKar yağmayan dönemler (15 gün)")
    for g in BOS:
        if g in R:
            print(satir(g, []), "| 15 günde kar:", kar(date.fromisoformat(g), date.fromisoformat(g) + timedelta(15)) or "yok")


if __name__ == "__main__":
    if sys.argv[1] == "bir":
        bir(sys.argv[2])
    elif sys.argv[1] == "kos":
        kos(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    else:
        ozet()
