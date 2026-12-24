"""AIFS ENS ile IFS ENS geçen kışın arşivinde yan yana: 1500 m sıcaklığı ve günlük yağış.

  python3 -m araclar.aifs_sinav        (ilk çalıştırma ~10 GB okur, yalnız noktaları saklar)
Aralık 2025–Şubat 2026'nın gün aşırı 00Z koşuları, modellerin ilk 12 bozulmuş üyesi, 9 nokta. Ölçüt: adil CRPS (küçük iyi),
topluluk ortalamasının hatası, "soğuk ve yağışlı gün" Brier puanı. Gerçek: 1500 m için IFS çözümlemesi, yağış için ERA5.
Fark aralıkları 10 günlük blokların yeniden örneklenmesiyle. Tek kıştır: yarış sonucu değil, kabul sınavıdır.
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from havadrm.net import fetch_json
from havadrm.sources import arsiv

YOL = Path(".cache/aifs_sinav.npz")
P = {"İstanbul": (41.0, 29.0), "Kırklareli": (41.75, 27.25), "Sofya": (42.75, 23.25), "Bükreş": (44.5, 26.0), "Kırım": (45.0, 34.0),
     "Samsun": (41.25, 36.25), "Ankara": (40.0, 32.75), "İzmir": (38.5, 27.25), "Selanik": (40.75, 23.0)}
KOSU = [datetime(2025, 12, 1) + timedelta(2 * i) for i in range(41)]
GUN, UYE = (3, 5, 7, 10, 14), range(1, 13)
MODEL = {"ifs": ("ifs", "ef"), "aifs": ("aifs-ens", "pf")}


def adres(m, r, s):
    k, f = MODEL[m]
    return f"{arsiv.EC}/{r:%Y%m%d}/00z/{k}/0p25/enfo/{r:%Y%m%d}000000-{s}h-enfo-{f}"


def bir(is_):
    """(model, koşu no, adım, istenen alanlar) → [((model, koşu no, adım, alan, üye), değerler)]"""
    m, i, s, alan = is_
    u = adres(m, KOSU[i], s) if m != "coz" else f"{arsiv.EC}/{i:%Y%m%d}/12z/ifs/0p25/oper/{i:%Y%m%d}120000-0h-oper-fc"
    r = arsiv._get(u + ".index")
    if r is None:
        return []
    out = []
    for x in map(json.loads, r.text.splitlines()):
        a = "t" if (x["param"], x.get("levelist")) == ("t", "850") else "tp" if x["param"] == "tp" else None
        n = int(x.get("number", 0))
        if a not in alan or (m != "coz" and n not in UYE):
            continue
        g = arsiv._get(u + ".grib2", (x["_offset"], x["_offset"] + x["_length"]))
        if g is not None:
            v = arsiv._decode(g.content, tuple(P.values()))
            out.append(((m, i, s, a, n), v - 273.15 if a == "t" else v * (1000 if m == "ifs" else 1)))
    return out


def grup(L):
    with ThreadPoolExecutor(20) as ex:
        return [y for x in ex.map(bir, L) for y in x]


def indir():
    if YOL.exists():
        z = np.load(YOL)
        return {k: z[k] for k in z}
    J = [(m, i, 24 * g + d, ("t",) if d == 12 else ("tp",)) for m in MODEL for i in range(len(KOSU)) for g in GUN for d in (0, 12, 24)]
    gunler = sorted({r + timedelta(g) for r in KOSU for g in GUN})
    J += [("coz", d, 0, ("t",)) for d in gunler]
    H = {}
    with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as ex:
        for part in ex.map(grup, [J[k::16] for k in range(16)]):
            H.update(part)
    bos = np.full(len(P), np.nan)
    al = lambda *k: H.get(k, bos)
    out = {}
    for m in MODEL:
        out[m + "_t"] = np.array([[[al(m, i, 24 * g + 12, "t", n) for n in UYE] for g in GUN] for i in range(len(KOSU))])
        out[m + "_p"] = np.array([[[np.maximum(al(m, i, 24 * g + 24, "tp", n) - al(m, i, 24 * g, "tp", n), 0) for n in UYE] for g in GUN]
                                  for i in range(len(KOSU))])
    out["t"] = np.array([[al("coz", r + timedelta(g), 0, "t", 0) for g in GUN] for r in KOSU])
    e = fetch_json("https://archive-api.open-meteo.com/v1/archive", params={
        "latitude": ",".join(str(a) for a, _ in P.values()), "longitude": ",".join(str(b) for _, b in P.values()), "models": "era5",
        "daily": "precipitation_sum", "timezone": "GMT", "start_date": f"{gunler[0]:%Y-%m-%d}", "end_date": f"{gunler[-1]:%Y-%m-%d}"}, ttl=30 * 86400)
    D = [dict(zip(x["daily"]["time"], x["daily"]["precipitation_sum"])) for x in e]
    out["p"] = np.array([[[x.get(f"{r + timedelta(g):%Y-%m-%d}") for x in D] for g in GUN] for r in KOSU], float)
    np.savez_compressed(YOL, **out)
    return out


def crps(X, y):
    """X[koşu, üye, nokta], y[koşu, nokta] → adil CRPS[koşu, nokta]"""
    n = X.shape[1]
    return np.abs(X - y[:, None]).mean(1) - np.abs(X[:, :, None] - X[:, None]).sum((1, 2)) / (2 * n * (n - 1))


def aralik(d, B=2000, blok=5):
    """d[koşu]: farkın ortalaması ve %90 aralığı (blok = 5 koşu = 10 gün)"""
    r, n = np.random.default_rng(0), len(d)
    i = (r.integers(0, n, (B, -(-n // blok)))[:, :, None] + np.arange(blok)).reshape(B, -1)[:, :n] % n
    return np.nanmean(d), *np.nanpercentile(np.nanmean(d[i], 1), (5, 95))


def main():
    z = indir()
    print("eksik:", {k: f"%{100 * np.isnan(v).mean():.1f}" for k, v in z.items()})
    olay = lambda t, p: ((t <= -8) & (p >= 1)).astype(float)
    print("soğuk+yağışlı nokta-gün:", int(olay(z["t"], z["p"]).sum()), "/", z["t"].size, "| İstanbul:", int(olay(z["t"], z["p"])[..., 0].sum()))
    print(f"{'':22}{'IFS':>7}{'AIFS':>7}{'ikisi':>7}   AIFS−IFS [%90]            ikisi−IFS [%90]")
    for j, g in enumerate(GUN):
        for ad, f in (("1500 m CRPS", "t"), ("yağış CRPS", "p")):
            A, B, y = z["ifs_" + f][:, j], z["aifs_" + f][:, j], z[f][:, j]
            for yer, s in (("9 nokta", slice(None)), ("İstanbul", slice(0, 1))):
                a, b, c = (crps(X[..., s], y[..., s]).mean(1) for X in (A, B, np.concatenate([A, B], 1)))
                print(f"{g:>2}. gün {ad:12}{yer[:3]:4}{np.nanmean(a):6.2f}{np.nanmean(b):7.2f}{np.nanmean(c):7.2f}   "
                      + "   ".join("{:+.2f} [{:+.2f} … {:+.2f}]".format(*aralik(q - a)) for q in (b, c)))
        y = olay(z["t"][:, j], z["p"][:, j])
        q = {m: olay(z[m + "_t"][:, j], z[m + "_p"][:, j]).mean(1) for m in MODEL}
        q["iki"] = (q["ifs"] + q["aifs"]) / 2
        b = {k: ((v - y) ** 2).mean(1) for k, v in q.items()}
        print(f"{g:>2}. gün kar havası Brier×100 {100 * b['ifs'].mean():.2f} {100 * b['aifs'].mean():.2f} {100 * b['iki'].mean():.2f} takvim {100 * (y.mean() * (1 - y.mean())):.2f}"
              "   AIFS−IFS {:+.2f} [{:+.2f} … {:+.2f}]".format(*(100 * x for x in aralik(b["aifs"] - b["ifs"])))
              + f"   ortalama hata {np.sqrt(np.nanmean((z['ifs_t'][:, j].mean(1) - z['t'][:, j]) ** 2)):.2f}/{np.sqrt(np.nanmean((z['aifs_t'][:, j].mean(1) - z['t'][:, j]) ** 2)):.2f}°")


if __name__ == "__main__":
    main()
