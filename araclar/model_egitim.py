"""Kendi saatlik modelimizi eğitir ve hiç görmediği kışlarda sınar.  → havadrm/data/kendi_model.json

  python araclar/model_indir.py && python araclar/model_egitim.py        # < 1 dk
Hedef: her saat içinde havalimanı/istasyon gözlemindeki en ciddi yağış (METAR kodu). Her kış dışarıda bırakılarak sınanır;
kıyas, uygulamanın önceki sürümünün kuralıdır.
"""
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar.model_indir import D, IEM, KISLAR, MODEL  # noqa: E402
from havadrm.analysis import kendi  # noqa: E402
from havadrm.sources import marine, metar  # noqa: E402

TUR = {"yok": 0, "yağmur": 1, "sulu kar": 2, "kar": 3, "dolu": 1}
ST = list(metar.ISTASYON)
AYLAR = (11, 12, 1, 2, 3)      # üst seviye alanı bu aylarda gözleme bakılmadan, kesintisiz indirildi (era5_indir.py)
HAVA = np.array([k in IEM for k in ST])                         # havalimanları


def saatler():
    out = []
    for y in KISLAR:
        a, b = datetime(y - 1, 11, 1, tzinfo=timezone.utc), datetime(y, 4, 1, tzinfo=timezone.utc)
        out.append(np.arange(a.timestamp() // 3600, b.timestamp() // 3600).astype(int))
    return np.concatenate(out), np.concatenate([np.full(len(x), KISLAR[0] + i) for i, x in enumerate(out)])


def siddet(r):
    """METAR şiddeti 1–3; 4 = "çok yoğun kar": kodda + ve görüş 500 m ya da altında."""
    q = int(r[2])
    return 4 if q == 3 and r[1] == "kar" and r[7] and float(r[7]) <= 500 else q


def gozlem(H):
    """[istasyon, saat]: tür, şiddet, sıcaklık (−1/NaN: gözlem yok). Saat h = (h, h+1] içindeki gözlemler."""
    tur, sid, tmp = np.full((len(ST), len(H)), -1), np.zeros((len(ST), len(H)), int), np.full((len(ST), len(H)), np.nan)
    yer = {int(h): i for i, h in enumerate(H)}
    for s, k in enumerate(ST):
        G = defaultdict(list)
        for y in range(KISLAR[0] - 1, KISLAR[-1] + 1):
            f = D / f"g_{k}_{y}.csv"
            if not f.exists():
                continue
            for r in csv.reader(f.open()):
                i = yer.get((int(r[0]) - 1) // 60)
                if i is None:
                    continue
                G[i].append((r[1], siddet(r)))
                if r[5]:
                    tmp[s, i] = float(r[5])
        for i, R in G.items():
            t, sid[s, i] = metar.ozetle(R)
            tur[s, i] = TUR[t]
    return tur, sid, tmp


def alanlar(ad, H, sst):
    """Bir modelin ham alanları, saatlere getirilmiş: {ad: [istasyon, saat]}"""
    def oku(v):
        f = D / f"a_{ad}_{v}.npz"
        z = np.load(f)
        return z["t"], z["v"]

    def an(v, c=4):                                          # saatin ortası; 3 saatlik alanlarda ara değer
        t, x = oku(v)
        return np.stack([_ara(H + 0.5, t, x[s, c]) for s in range(len(ST))])

    def yag(f):
        t, x = oku("precipitation")
        dt = int(np.median(np.diff(t)))
        x = f(x) / dt
        j = np.searchsorted(t, H + 1)
        ok = (j < len(t)) & (np.abs(t[np.minimum(j, len(t) - 1)] - H - 1) < dt)
        return np.where(ok, x[:, np.minimum(j, len(t) - 1)], np.nan)
    a = {"mm": yag(lambda x: x[:, 4]), "t": an("temperature_2m"), "rh": an("relative_humidity_2m"),
         "t850": an("temperature_850hPa")}
    u, v = an("wind_u_component_850hPa"), an("wind_v_component_850hPa")
    a["ws850"], a["wd850"] = np.hypot(u, v), np.degrees(np.arctan2(-u, -v)) % 360
    a["once"], a["sonra"] = np.roll(a["mm"], 1, 1), np.roll(a["mm"], -1, 1)
    a["sst"] = np.broadcast_to(sst, a["t"].shape)
    return a


def _ara(h, t, x):
    ok = np.isfinite(x)
    if ok.sum() < 2:
        return np.full(len(h), np.nan)
    y = np.interp(h, t[ok], x[ok], left=np.nan, right=np.nan)
    j = np.clip(np.searchsorted(t[ok], h), 1, ok.sum() - 1)
    return np.where(t[ok][j] - t[ok][j - 1] <= 4, y, np.nan)


def lojistik(X, y, w=None, lam=1.0, it=25):
    b = np.zeros(X.shape[1])
    w = np.ones(len(y)) if w is None else w
    R = lam * np.eye(X.shape[1])
    R[0, 0] = 1e-6
    for _ in range(it):
        p = kendi.sig(X @ b)
        g = X.T @ (w * (y - p)) - R @ b
        d = np.linalg.solve((X * (w * p * (1 - p) + 1e-9)[:, None]).T @ X + R, g)
        b += d
        if np.abs(d).max() < 1e-6:
            break
    return b


def hedef(tur, sid, alan):
    """{olay: (0/1 hedef, geçerli mi)}. alan: havalimanı mı? Yağış var/yok yalnız oradan öğrenilir (yarım saatte bir gözlem; ötekiler anlık)."""
    var = tur >= 0
    yas, kar = tur >= 1, tur == 3
    return {"yagis": (yas, var & alan), "kar": (kar, yas & var), "karma": (tur >= 2, yas & var), "orta_kar": (sid >= 2, tur >= 2), "yogun_kar": (sid >= 3, tur >= 2), "cok_yogun_kar": (sid >= 4, tur >= 2),
            "orta_yagmur": (sid >= 2, tur == 1), "yogun_yagmur": (sid >= 3, tur == 1)}


def eski_kislar():
    """2005–2022'nin yağışlı soğuk saatleri: ({özellik kümesi}, {olay: (hedef, geçerli)}). Yalnız tür ve şiddet için."""
    z = np.load(D / "era5.npz")
    h, U = z["h"], z["ust"]
    dizi = {v: {int(k.rsplit("_", 1)[1]): z[k] for k in z.files if k.startswith(v)} for v in ("temperature_2m", "dew_point_2m", "precipitation")}
    sat = defaultdict(list)
    for s, k in enumerate(ST):
        for y in range(2005, 2023):
            f = D / f"g_{k}_{y}.csv"
            for r in csv.reader(f.open()) if f.exists() else ():
                if (r[1] != "yok" or HAVA[s]) and r[5] and datetime.fromtimestamp(int(r[0]) * 60, timezone.utc).month in AYLAR:
                    sat[s, (int(r[0]) - 1) // 60].append((r[1], siddet(r)))
    sat = {k: (TUR[t], q) for k, R in sat.items() for t, q in [metar.ozetle(R)]}
    K = sorted(sat)
    s, t = np.array([k[0] for k in K]), np.array([k[1] for k in K])
    Z = [datetime.fromtimestamp(int(x) * 3600, timezone.utc) for x in t]
    yil = np.array([x.year for x in Z])
    bas = {y: int(datetime(y, 1, 1, tzinfo=timezone.utc).timestamp() // 3600) for y in range(2005, 2024)}

    def yer(v, k):
        o = np.full(len(K), np.nan)
        for y in range(2005, 2023):
            a = dizi[v].get(bas[y])
            q = np.where((yil == y) & (t + k - bas[y] >= 0) & (t + k - bas[y] < (a.shape[1] if a is not None else 0)))[0]
            if a is not None:
                o[q] = a[s[q], t[q] + k - bas[y]]
        return o
    j = np.clip(np.searchsorted(h, t, "right"), 1, len(h) - 1)
    w = np.clip((t + .5 - h[j - 1]) / 6, 0, 1)
    ust = np.where((h[j] - h[j - 1] == 6)[:, None], U[j - 1] * (1 - w)[:, None] + U[j] * w[:, None], np.nan)
    T, td = yer("temperature_2m", 0), yer("dew_point_2m", 0)
    es = lambda x: np.exp(17.625 * x / (243.04 + x))
    a = {"t": T, "rh": 100 * es(td) / es(T), "mm": yer("precipitation", 1), "once": yer("precipitation", 0), "sonra": yer("precipitation", 2),
         "t850": ust[:, 0] - 273.15, "ws850": np.hypot(ust[:, 2], ust[:, 3]),
         "wd850": np.degrees(np.arctan2(-ust[:, 2], -ust[:, 3])) % 360,
         "sst": np.array([marine.climatology(x.date()) for x in Z])}
    tur, sid = np.array([sat[k][0] for k in K]), np.array([sat[k][1] for k in K])
    print("eski kışlar", len(K), "saat; kar", int((tur == 3).sum()), "sulu kar", int((tur == 2).sum()), "kar şiddeti", [int(((tur == 3) & (sid == q)).sum()) for q in (1, 2, 3)])
    a["kis"] = np.array([x.year + (x.month > 6) for x in Z])
    a["tur"], a["ay"] = tur, np.array([x.month for x in Z])
    return kendi.ozellik(a), hedef(tur, sid, HAVA[s]), a


def eski_kural(a):
    """Uygulamanın önceki sürümü: (yağış olasılığı, kar payı)"""
    tw = kendi.wet_bulb_stull(a["t"], np.clip(a["rh"], 5, 100))
    ch = np.where(np.isfinite(a["mm"]), np.where(a["mm"] <= .01, .05, np.minimum(.9, .4 + .5 * a["mm"])), np.nan)
    return ch, np.clip((1.7 - tw) / 1.4, 0, 1) * np.where(a["t850"] > -3, np.clip(1 - (a["t850"] + 3) / 3, 0, 1), 1)


def beceri(ad, y, yeni, eski, ok, kis):
    B = lambda p, q: float(np.mean((p[q] - y[q]) ** 2))
    n = np.full(y.shape, y[ok].mean())
    W = [w for w in np.unique(kis[ok]) if y[ok & (kis == w)].sum() >= 20]
    r = [round(1 - B(p, ok) / B(n, ok), 3) for p in (yeni, eski)]
    iyi = sum(B(yeni, ok & (kis == w)) < B(eski, ok & (kis == w)) for w in W)
    print(f"  {ad:20s} beceri yeni {r[0]:.3f} eski {r[1]:.3f} | {len(W)} kışın {iyi}'inde yeni iyi | dediği→gerçek", end=" ")
    for a, b in ((.02, .1), (.1, .3), (.3, .5), (.5, .7), (.7, 1.01)):
        q = ok & (yeni >= a) & (yeni < b)
        print(f"{yeni[q].mean():.2f}→{y[q].mean():.2f}({q.sum()})" if q.sum() > 20 else "-", end=" ")
    print()
    return r


def egit(A, HD, sec, eski=None, esec=slice(None)):
    """sec: [istasyon, saat] eğitimde kullanılacak anlar"""
    X = {m: kendi.ozellik(a) for m, a in A.items()}
    k = {"w": {}, "ortak": {}}
    for o, (y, v) in HD.items():
        g = kendi.OLAY[o]
        xs, ys, ws = [], [], []
        for m in A:
            q = sec & v & np.isfinite(X[m][g]).all(-1)
            xs.append(X[m][g][q])
            ys.append(y[q])
            ws.append(np.ones(int(q.sum())))
        if eski:
            q = np.zeros(len(eski[2]["kis"]), bool)
            q[esec] = True
            q &= eski[1][o][1] & np.isfinite(eski[0][g]).all(-1)
            xs.append(eski[0][g][q])
            ys.append(eski[1][o][0][q])
            ws.append(np.full(int(q.sum()), .1 if A and o == "yagis" else 1.0))      # yağış anı: ERA5 gerçekleşeni bilir, tahmin modeli bilmez; ağırlığı düşük
        k["w"][o] = lojistik(np.concatenate(xs), np.concatenate(ys).astype(float), np.concatenate(ws)).tolist()
    P = [kendi.puan(a, k) for a in A.values()]
    if not P:
        k["ortak"] = {o: [0.0, 1.0] for o in HD}
        return k
    for o, (y, v) in HD.items():
        x = np.stack([p[o] for p in P])
        n = np.isfinite(x).sum(0)
        q = sec & v & (n >= 3)
        S = [np.ones(q.sum()), np.nansum(x, 0)[q] / n[q]]
        if o == "yagis":
            S.append((np.nansum(np.where(np.isfinite(x), np.stack([p["kuru"] for p in P]), 0), 0) / np.maximum(n, 1))[q])
        k["ortak"][o] = lojistik(np.stack(S, -1), y[q].astype(float), lam=.1).tolist()
    return k


if __name__ == "__main__":
    H, KIS = saatler()
    gun = [datetime.fromtimestamp(h * 3600, timezone.utc).date() for h in H]
    sst = np.array([marine.climatology(d) for d in gun])
    tur, sid, tmp = gozlem(H)
    A = {m: alanlar(m, H, sst) for m in MODEL}
    for m, a in A.items():
        q = np.isfinite(a["mm"]) & np.isfinite(tmp)
        print(m, "alan var %", [round(100 * np.isfinite(sum(a[k] for k in a))[:, KIS == y].mean()) for y in KISLAR],
              "T sapması", np.round([np.nanmean((a["t"] - tmp)[s][q[s]]) for s in range(len(ST))], 1))
    print("gözlem saati", {ST[s]: [int((tur[s] == k).sum()) for k in (-1, 0, 1, 2, 3)] for s in range(len(ST))}, "yok/yağmur/sulu/kar")
    print("kar şiddeti", [int(((tur == 3) & (sid == k)).sum()) for k in (1, 2, 3)], "yağmur", [int(((tur == 1) & (sid == k)).sum()) for k in (1, 2, 3)])
    HD, ESKI = hedef(tur, sid, HAVA[:, None]), eski_kislar()
    # 1. sınama: eski kışlar (ERA5 atmosferi), her kış dışarıda
    a = ESKI[2]
    T = {o: np.full(len(a["kis"]), np.nan) for o in kendi.OLAY}
    for w in np.unique(a["kis"]):
        k = egit({}, HD, None, ESKI, a["kis"] != w)
        p = kendi.birlestir([{o: x[a["kis"] == w] for o, x in kendi.puan(a, k).items()}], k)
        for o in T:
            T[o][a["kis"] == w] = p[o]
    ch, fr = eski_kural(a)
    ok = ESKI[1]["yagis"][1] & np.isfinite(T["yagis"]) & np.isfinite(ch * fr)
    t, sonuc = a["tur"], {}
    print("1) eski kışlar, havalimanları, saat sayısı", int(ok.sum()), "kar saati", int((t == 3)[ok].sum()))
    sonuc["yagis"] = beceri("yağış", (t >= 1) * 1., T["yagis"], ch, ok, a["kis"])
    sonuc["kar"] = beceri("kar", (t == 3) * 1., T["yagis"] * T["kar"], ch * fr, ok & np.isfinite(T["kar"]), a["kis"])
    q = ESKI[1]["kar"][1] & np.isfinite(T["kar"] * fr) & (a["t"] < 5) & (t != 2)
    d = [(p >= .5) == (t == 3) for p in (T["kar"], fr)]
    sonuc["tur"] = [round(float(x[q].mean()), 3) for x in d]
    print("  5° altında yağarken yağmur/kar ayrımı doğru: yeni, eski", sonuc["tur"], "| karı kaçırma", [round(1 - float(x[q & (t == 3)].mean()), 3) for x in d], "| yağmura kar deme", [round(1 - float(x[q & (t == 1)].mean()), 3) for x in d])
    esik = {}
    for o in ("yagis", "orta_kar", "yogun_kar", "cok_yogun_kar", "orta_yagmur", "yogun_yagmur"):
        y, v = ESKI[1][o]
        q = v & np.isfinite(T[o])
        esik[o] = round(float(np.quantile(T[o][q], 1 - y[q].mean())), 3)
        s = T[o] >= esik[o]
        sonuc[o + "_sinif"] = [int(q.sum()), int(y[q].sum()), round(float(y[q & s].mean()), 2), round(float(y[q].mean()), 3)]
        print(f"  {o:14s} n={q.sum()} olay={int(y[q].sum())} oran {y[q].mean():.3f} beceri {1 - np.mean((T[o][q] - y[q]) ** 2) / np.var(y[q] * 1.):.3f} eşik {esik[o]} | sınıf söylenince tuttu {y[q & s].mean():.2f}")
    # 2. sınama: gerçek model tahminleri, 2023/24'ten bu yana; o kış eğitimde yok
    def gormeden(disi, kis):
        """`kis` kışının olasılıkları; model `disi` kışlarının hiçbirini görmez"""
        k = egit(A, HD, np.broadcast_to(~np.isin(KIS, disi), tur.shape), ESKI)
        P = kendi.birlestir([kendi.puan({o: v[:, KIS == kis] for o, v in x.items()}, k) for x in A.values()], k)
        return {o: P[o] for o in kendi.OLAY}
    T = {o: np.full(tur.shape, np.nan) for o in kendi.OLAY}
    for y in KISLAR:
        for o, v in gormeden([y], y).items():
            T[o][:, KIS == y] = v
    ch, fr = (np.nanmean(x, 0) for x in zip(*[eski_kural(x) for x in A.values()]))
    ok = HD["yagis"][1] & np.isfinite(T["yagis"]) & np.isfinite(ch * fr)
    KK, KK_ = np.broadcast_to(KIS, tur.shape), lambda q: np.broadcast_to(q, tur.shape)
    print("2) gerçek model tahminleri, havalimanları, saat", int(ok.sum()), "kar saati", int((tur == 3)[ok].sum()))
    sonuc["yagis_model"] = beceri("yağış", (tur >= 1) * 1., T["yagis"], ch, ok, KK)
    sonuc["kar_model"] = beceri("kar", (tur == 3) * 1., T["yagis"] * T["kar"], ch * fr, ok & np.isfinite(T["kar"]), KK)
    kes = lambda p, y: round(float(np.quantile(p, 1 - y.mean())), 3)
    # sınanan kışın eşiği de öteki kışlardan: onların, hem kendileri hem sınanan kış eğitimde yokken bulunan olasılıklarından
    yagan, sik = np.nanmean([x["mm"] for x in A.values()], 0) >= .05, np.zeros(tur.shape)
    for y in KISLAR:
        I = [(gormeden([y, z], z)["yagis"], z) for z in KISLAR if z != y]
        sik[:, KIS == y] = kes(np.concatenate([p[ok[:, KIS == z]] for p, z in I]), np.concatenate([tur[:, KIS == z][ok[:, KIS == z]] >= 1 for _, z in I]))
    print("  o kışı görmeden seçilen yağış eşikleri", {y: float(sik[0, KIS == y][0]) for y in KISLAR})
    esik["yagis"] = kes(T["yagis"][ok], tur[ok] >= 1)
    s = ok & (T["yagis"] >= sik) & (yagan | (T["yagis"] >= np.maximum(.5, sik)))          # canlı simgenin kuralıyla aynı (hourly.build)
    yg = s & (T["karma"] < .5)                              # yağmur şiddeti de gerçek tahminlerdeki sıklığa göre: ERA5 eşiği "şiddetli yağmur"u 7 kat fazla söyletiyordu
    for o, q in (("orta_yagmur", 2), ("yogun_yagmur", 3)):
        esik[o] = round(float(np.quantile(T[o][yg], 1 - ((tur == 1) & (sid >= q))[yg].mean())), 3)
    ks = s & (T["karma"] >= .5) & (T["kar"] >= .5)
    sonuc["saat"] = {"yagis": [int(s.sum()), int((tur[s] >= 1).sum()), int((tur[ok] >= 1).sum()), int((tur[s] >= 1).sum())],
                     "kar": [int(ks.sum()), int((tur[ks] >= 2).sum()), int((tur[ok] == 3).sum()), int((tur[ks] == 3).sum())]}
    sonuc["donem"] = {str(y): [str(gun[np.flatnonzero(ok.any(0) & (KIS == y))[-1]]), int((ok & KK_(KIS == y)).sum())] for y in KISLAR}
    print("  saatlik ikon: dediği, tuttu, gerçekte, yakaladı", sonuc["saat"], "| kış: son gözlem, saat", sonuc["donem"])
    np.save(D / "sinama.npy", {"T": T, "esik": sik, "tur": tur, "sid": sid, "ok": ok, "mm": np.nanmean([x["mm"] for x in A.values()], 0)}, allow_pickle=True)
    k = egit(A, HD, np.ones(tur.shape, bool), ESKI)
    k |= {"esik": esik, "sinama": sonuc}
    print({o: np.round(w, 2).tolist() for o, w in k["w"].items()}, k["ortak"])
    k["vade"] = json.loads(kendi.YOL.read_text()).get("vade")       # onceki_olcum.py yeniden öğrenir; "sinama.vade" de onunla yenilenir
    kendi.YOL.write_text(json.dumps(k))
