"""Kar kalınlığı ölçümü: saatlik modelin "yerde kaç cm tutar" hesabı, dört istasyonun ölçülmüş kar kalınlığıyla kıyaslanır.

  python araclar/model_indir.py && python araclar/kalinlik_olcum.py        # ilk seferinde ≈ 2 dk; girdiler .cache/egitim
Gözlem: NOAA Global Hourly, 06 UTC kar kalınlığı (AJ1); hedef, 24 saatte yerdeki örtünün net artışı (yağan karın toplamı değil). Günün iki ucunda da
kalınlık bildirilmiş olmalı; bildirilmemiş kalınlık sıfır sayılmaz (açıkça bildirilen sıfır sayılır). Atmosfer: 2010–2022 ERA5, 2023/24'ten sonra dört
modelin ortalaması. Kar olasılıkları da katsayılar (`hourly.tutma`) da sınanan kışı görmemiş modelden gelir.
"""
import csv
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar import model_egitim as me  # noqa: E402
from araclar.model_indir import ISD  # noqa: E402
from havadrm.analysis import hourly, kendi  # noqa: E402
from havadrm.sources import marine  # noqa: E402

D = me.D.parent / "kalinlik"
IST = [k for k in me.ST if k != "LTFM"]                       # yeni havalimanı kar kalınlığı bildirmiyor
UTC = timezone.utc
saat = lambda *a: int(datetime(*a, tzinfo=UTC).timestamp() // 3600)


def indir(job):
    k, y = job
    f = D / f"{k}_{y}.csv"
    if not f.exists():
        import httpx
        r = httpx.get(f"{ISD}/{y}/{k}99999.csv", timeout=90)
        f.write_text(r.text if r.status_code == 200 else "DATE\n")
    kal, var = {}, set()                                      # var: yağış ya da kalınlık bildirimi olan saatler (yalnız dışlananları saymak için)
    for r in csv.DictReader(io.StringIO(f.read_text())):
        t = datetime.fromisoformat(r["DATE"]).replace(tzinfo=UTC)
        a = (r.get("AJ1") or "").split(",")
        if t.minute == 0 and (len(a) > 2 or r.get("AA1")):
            h = int(t.timestamp() // 3600)
            var.add(h)
            if len(a) > 2 and a[0] not in ("", "9999") and a[2] in "01459":
                kal[h] = int(a[0])
    return k, kal, var


def era5(s, h):
    """ERA5'ten bir istasyonun saatlik alanları."""
    z = np.load(me.D / "era5.npz")
    def yer(v, k):
        o = np.full(len(h), np.nan)
        for y in range(2009, 2023):
            b = saat(y, 1, 1)
            if f"{v}_{b}" in z.files:
                a = z[f"{v}_{b}"][s]
                q = (h + k >= b) & (h + k < b + len(a))
                o[q] = a[h[q] + k - b]
        return o
    U = np.stack([np.interp(h + .5, z["h"], z["ust"][:, c]) for c in range(4)], 1)
    es = lambda x: np.exp(17.625 * x / (243.04 + x))
    T, td = yer("temperature_2m", 0), yer("dew_point_2m", 0)
    return {"t": T, "rh": 100 * es(td) / es(T), "mm": yer("precipitation", 1), "once": yer("precipitation", 0), "sonra": yer("precipitation", 2),
            "t850": U[:, 0] - 273.15, "ws850": np.hypot(U[:, 2], U[:, 3]), "wd850": np.degrees(np.arctan2(-U[:, 2], -U[:, 3])) % 360, "sst": sst(h)}


def sst(h):
    return np.array([marine.climatology(datetime.fromtimestamp(int(x) * 3600, UTC).date()) for x in h])


def su(mm, P):
    """Saatlik kar suyu: uygulamadaki gibi, tür kararına göre."""
    s = [kendi.sinif({o: x[i] for o, x in P.items()})[:1] if np.isfinite(P["yagis"][i]) else "" for i in range(len(mm))]
    return mm * np.array([{"k": P["kar"][i], "s": .5 * P["karma"][i]}.get(c, 0.0) for i, c in enumerate(s)])


def ornekler(ek=None):
    """[(kış, artan cm, saatlik kar suyu[24], sıcaklık[24], istasyon, gün sonu)]; ek: {ad: (olasılıklar, mm, sıcaklık)} verilirse
    aynı günlerin örnekleri onlardan da kurulur (ör. bir ve iki gün önceki tahminler) → (liste, {ad: liste})"""
    D.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as ex:
        G = {k: ({}, set()) for k in IST}
        for k, kal, var in ex.map(indir, [(k, y) for k in IST for y in range(2009, 2026)]):
            G[k][0].update(kal)
            G[k][1].update(var)
    out, dis, ekout = [], [], {}

    def ekle(k, y, h, w, T, out=out, hep=False):
        kal, var = G[k]
        for i in range(24, len(h) + 1):
            t = int(h[i - 1]) + 1                             # gün: [t−24, t), t = 06 UTC
            if t % 24 != 6 or t not in var or not np.isfinite(w[i - 24:i] + T[i - 24:i]).all():
                continue
            if t not in kal or t - 24 not in kal:
                x = kal.get(t, 0) - kal.get(t - 24, 0)
                dis.append((w[i - 24:i].sum() >= .05, x))
                continue
            a, b = kal[t], kal[t - 24]
            if max(a, b) < 90 and (hep or w[i - 24:i].sum() >= .05 or a > b):         # 90 cm üstü hatalı kayıt
                out.append((y, max(a - b, 0), w[i - 24:i], T[i - 24:i], k, t))
    ESKI = me.eski_kislar()
    for y in range(2010, 2023):
        m = me.egit({}, ESKI[1], None, ESKI, ESKI[2]["kis"] != y)
        for k in IST:
            h = np.arange(saat(y - 1, 11, 1, 6), saat(y, 4, 5, 6))
            a = era5(me.ST.index(k), h)
            ekle(k, y, h, su(a["mm"], kendi.birlestir([kendi.puan(a, m)], m)), a["t"])
    H, K = me.saatler()
    A = [me.alanlar(m, H, sst(H)) for m in me.MODEL]
    P = np.load(me.D / "sinama.npy", allow_pickle=True).item()["T"]
    mm, T = (np.nanmean([a[c] for a in A], 0) for c in ("mm", "t"))
    for k in IST:
        s = me.ST.index(k)
        for y in np.unique(K):
            q = np.where(K == y)[0]
            ekle(k, int(y), H[q], su(mm[s][q], {o: x[s][q] for o, x in P.items()}), T[s][q])
            n = len(dis)
            for ad, (pe, me_, te) in (ek or {}).items():
                ekle(k, int(y), H[q], su(me_[s][q], {o: x[s][q] for o, x in pe.items()}), te[s][q], ekout.setdefault(ad, []), True)
            del dis[n:]
    dis = np.array(dis, float)
    print("kalınlığın iki ucundan biri bildirilmediği için dışlanan gün", len(dis), "| kar beklenen", int(dis[:, 0].sum()), "| eksik sıfır sayılsa 5 cm ve üstü artış olacak", int((dis[:, 1] >= 5).sum()))
    return (out, ekout) if ek else out


if __name__ == "__main__":
    L = ornekler()
    kis, g = np.array([x[0] for x in L]), np.array([float(x[1]) for x in L])
    W, T = np.stack([x[2] for x in L]), np.stack([x[3] for x in L])
    f = lambda b, q: b[0] * (W[q] / (1 + np.exp((T[q] - b[1]) / max(b[2], .15)))).sum(1)
    kayip = lambda p, o: np.mean((p ** .75 - o ** .75) ** 2)

    def egit(q):
        return min((minimize(lambda b: kayip(np.maximum(f(b, q), 0), g[q]), b0, method="Nelder-Mead", options={"maxiter": 500})
                    for b0 in ([1., 1., .5], [1.5, .5, .8])), key=lambda r: r.fun).x
    yeni = np.zeros(len(g))
    for y in np.unique(kis):
        yeni[kis == y] = f(egit(kis != y), kis == y)
    eski = (W * (.7 + .4 * np.clip(-T / 5, 0, 1))).sum(1)      # önceki sürüm: sıcaklığa neredeyse bakmayan oran
    print("gün", len(g), "| 5 cm ve üstü", int((g >= 5).sum()), "| katsayılar", np.round(egit(g >= 0), 2), "| uygulamadaki", [round(hourly.tutma(t), 2) for t in (0, 1, 2)])
    for ad, p in (("önceki", eski), ("yeni", yeni)):
        print(f"{ad:7s} ortalama hata {np.mean(abs(p - g)):.2f} cm | ilişki {np.corrcoef(p, g)[0, 1]:.2f} | 5 cm dedi, oldu {np.mean(g[p >= 5] >= 5):.2f} | 5 cm oldu, demişti {np.mean(p[g >= 5] >= 5):.2f}")
    rng, dd = np.random.default_rng(0), abs(eski - g) - abs(yeni - g)
    u = np.unique(kis)
    B = [np.concatenate([dd[kis == y] for y in rng.choice(u, len(u))]).mean() for _ in range(2000)]
    print("kazanç", round(dd.mean(), 2), "cm, %90 aralığı (kışlar yeniden örneklenerek)", np.round(np.quantile(B, [.05, .95]), 2), "| kazanan kış", sum(dd[kis == y].mean() > 0 for y in u), "/", len(u))
    A = np.array([hourly.aralik(x) for x in yeni])
    q = yeni >= .5
    print("ölçülen, söylenen aralığın içinde", round(float(((g >= A[:, 0]) & (g <= A[:, 1]))[q].mean()), 2), "| gün", int(q.sum()))
