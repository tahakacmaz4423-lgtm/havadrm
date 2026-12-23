"""Uzak haftadaki hareket kaç gün önceden görülür? 2000–2019 kışlarının 257 eski GEFS tahmini (5 üye) gözlemle kıyaslanır.

  python araclar/hareket_olcum.py    # veri: vade_olcum.py indirir (.cache/gefs_yeniden.npz) + .cache/ncep_*; < 1 dk
Her işaret için haftalık ortalama sapma alınır (kaymalar ve ölçekler öteki kışlardan). "Kıpırdanma": topluluk ortalamasının
sapması kendi dağılımının üst kısmında. Sorular: o düzen o hafta gerçekten kuruldu mu, o hafta İstanbul'a kar yağdı mı,
bir hafta önceki tahmin de aynı şeyi diyorsa (süreklilik) isabet artıyor mu?
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from vade_olcum import CACHE, DATA, DAY  # noqa: E402

HAFTA = {"8-14": [3, 4, 5], "15-21": [6, 7, 8], "22-28": [9, 10, 11], "29-35": [12, 13, 14]}
ORTA = {"8-14": 11, "15-21": 18, "22-28": 25, "29-35": 32}
c = json.load(open(DATA / "desen.json"))
IDX = {k: (s["field"], s["terms"]) for k, s in c["daily"]["index"].items() if s["field"] in "zt"}
IDX["blok"] = ("z", c["isk"]["terms"])
IDX["ural"] = ("z", [(1, [(60, 60), (65, 60), (55, 60)])])
IDX["gronland"] = ("z", [(1, [(65, -40), (70, -40), (65, -60)])])
IDX["turkiye_soguk"] = ("t", [(-1, [(40, 30)])])


def yukle():
    Z = np.load(CACHE)
    A, S = Z["a"].astype(float), [date.fromisoformat(s) for s in Z["s"]]
    if np.nanmean(A[:, 1]) > 100:
        A[:, 1] -= 273.15
    O = {k: {y: np.load(f".cache/ncep_{k}_{y}.npy").astype(float) for y in range(1990, 2021)} for k in "zt"}
    if np.mean(O["t"][2005]) > 100:
        for y in O["t"]:
            O["t"][y] -= 273.15
    return A, S, O


ij = lambda a, o: (int((80 - a) / 5), int((o % 360) / 10))
dy = lambda d: min(d.timetuple().tm_yday, 365) - 1
yuksel = lambda p: 100 * p


def main():
    A, S, O = yukle()
    win = np.array([s.year + (s.month > 8) for s in S])
    W = np.unique(win)
    snow = set(json.load(open(DATA / "era5_istanbul_snow.json"))["snow_days"])
    kar = lambda d0, n=7: any((d0 + timedelta(i)).isoformat() in snow for i in range(n))
    rng = np.random.default_rng(0)
    F, G, Y, B, KAY, SD, NRM = {}, {}, {}, {}, {}, {}, {}
    for h, ix in HAFTA.items():
        m = ORTA[h]
        Y[h] = np.array([kar(s + timedelta(m - 3)) for s in S], float)
        B[h] = np.array([np.mean([kar(date(y, 1, 1) + timedelta(dy(s + timedelta(m)) - 3 + k)) for y in range(1992, 2020) if abs(y - (s + timedelta(m)).year) > 0 for k in (-6, 0, 6)]) for s in S])
    for k, (f, terms) in IDX.items():
        g = lambda X: sum(w * np.mean([X[..., ij(a, o)[0], ij(a, o)[1]] for a, o in p], axis=0) for w, p in terms)
        gun = {y: g(O[f][y]) for y in O[f]}                                       # [gün] ham gösterge
        gun[2021] = gun[2020][-7:]                                                # yıl sınırında haftalık ortalama bozulmasın
        yil = np.array([np.convolve(np.r_[gun[y - 1][-3:], gun[y][:365], gun[y + 1][:3] if len(gun[y]) == 365 else gun[y][365:366].repeat(3)], np.ones(7) / 7, "valid") for y in range(1991, 2021)])
        nrm = yil.mean(0)
        nrm = np.convolve(np.r_[nrm[-15:], nrm, nrm[:15]], np.ones(31) / 31, "valid")
        NRM[k] = nrm
        kis = np.r_[0:75, 335:365]
        sd = (yil - nrm)[:, kis].std()
        fc = g(A[:, 0 if f == "z" else 1])                                        # [çıkış, üye, vade]
        for h, ix in HAFTA.items():
            x = np.nanmean(fc[:, :, ix], axis=2) - np.mean([[nrm[dy(s + timedelta(DAY[i]))] for i in ix] for s in S], axis=1)[:, None]
            o = np.array([yil[(s + timedelta(ORTA[h])).year - 1991, dy(s + timedelta(ORTA[h]))] - nrm[dy(s + timedelta(ORTA[h]))] for s in S]) / sd
            x = x / sd
            y = x.copy()
            KAY[k, h], SD[k] = np.nanmean(x.mean(1) - o), sd
            for w in W:
                y[win == w] -= np.nanmean(x[win != w].mean(1) - o[win != w])      # kayma öteki kışlardan
            F[k, h], G[k, h] = y, o
    ESIK = 1.0
    # bileşik: İstanbul'a kar getiren düzenin tamamı (desen.json katsayılarıyla) ve hareketlilik (herhangi bir yönde büyük sapma)
    AG = {"balkan": 1.43, "oluk": .74, "ncp": .46, "sirt": -.38}
    for h in HAFTA:
        for D_ in (F, G):
            D_["bilesik", h] = sum(w * D_[k, h] for k, w in AG.items()) / 1.6
    print("işaret      hafta   r     | ort. sapma ≥ q ise düzen kuruldu (gözlem ≥ 1 sd) | o hafta kar: öyle iken / normali")
    for k in [*IDX, "bilesik"]:
        for h in HAFTA:
            x, o = F[k, h].mean(1), G[k, h]
            r = np.corrcoef(x, o)[0, 1]
            s = f"{k:14s}{h:6s} r={r:+.2f} |"
            for q in (.8, .9):
                m = np.zeros(len(x), bool)
                for w in W:
                    m[win == w] = x[win == w] >= np.quantile(x[win != w], q)
                bt = []
                for _ in range(300):
                    i = np.concatenate([np.where(win == w)[0] for w in rng.choice(W, len(W))])
                    if m[i].any():
                        bt.append((o[i][m[i]] >= ESIK).mean() - (o[i] >= ESIK).mean())
                s += f" q{q}: esik {np.quantile(x, q):+.2f} kuruldu %{yuksel((o[m] >= ESIK).mean()):.0f} (hep %{yuksel((o >= ESIK).mean()):.0f}, fark %90 [{yuksel(np.percentile(bt, 5)):+.0f},{yuksel(np.percentile(bt, 95)):+.0f}]) kar %{yuksel(Y[h][m].mean()):.0f}/{yuksel(B[h][m].mean()):.0f} |"
            print(s)
    # süreklilik: aynı hedef haftayı bir hafta ve iki hafta önceki çıkış da öyle görüyor mu
    H = list(HAFTA)
    yer = {s: i for i, s in enumerate(S)}
    print("\nsüreklilik (üst %25): yalnız bu tahmin | önceki hafta da | önceki iki hafta da   → düzen kuruldu, kar/normal")
    for k in [*IDX, "bilesik"]:
        for a in range(0, 3):
            grup = {1: [], 2: [], 3: []}
            esik = [np.quantile(F[k, h].mean(1), .75) for h in H]
            for s, i in yer.items():
                ust = []
                for b in range(a, min(a + 3, 4)):
                    j = yer.get(s - timedelta(7 * (b - a)))
                    ust.append(None if j is None else F[k, H[b]][j].mean() >= esik[b])
                if len(ust) < 2 or not ust[0] or ust[1] is None:
                    continue
                n = 1 if not ust[1] else 3 if len(ust) > 2 and ust[2] else 2
                grup[n].append((G[k, H[a]][i] >= ESIK, Y[H[a]][i], B[H[a]][i]))
            print(f"{k:14s}{H[a]:6s}", " | ".join(f"n={len(v):3d} %{yuksel(np.mean([q[0] for q in v])):3.0f} kar %{yuksel(np.mean([q[1] for q in v])):.0f}/{yuksel(np.mean([q[2] for q in v])):.0f}" if v else "n=  0" for v in grup.values()))

    # --- uygulamanın kullandığı biçim: 31 üyeye uyarlanmış eşikler, puan ve düzey ----------------------------------
    KUL = ["balkan", "oluk", "ncp", "rusya", "blok", "ural", "sirt", "gronland"]
    ilk = win <= 2009
    print("\niki yarı (q80, kurulma/hep, 2000–2009 | 2010–2020) ve gözlenen kurulunca o hafta kar")
    tab = {"hafta": [ORTA[h] for h in H], "isaret": {}}
    puan = {h: np.zeros(len(S)) for h in H}
    for k in KUL:
        r_ = {"kayma": [], "e80": [], "e90": [], "p80": [], "p90": [], "hep": []}
        s = f"{k:9s}"
        for h in H:
            x, o = F[k, h].mean(1), G[k, h] >= ESIK
            wi = F[k, h].var(1, ddof=1).mean()
            v = x.var()
            ol = np.sqrt(max(v - wi / 5 + wi / 31, .2 * v) / v)                    # 31 üyenin ortalaması daha az oynar
            q8, q9 = np.quantile(x, .8), np.quantile(x, .9)
            a, b = x >= q8, x >= q9
            puan[h] += a.astype(int) + b
            s += f" | {h}: " + " ".join(f"%{yuksel(o[a & m].mean()):.0f}/{yuksel(o[m].mean()):.0f}" for m in (ilk, ~ilk))
            r_["e80"].append(round(float(x.mean() + (q8 - x.mean()) * ol), 2)), r_["e90"].append(round(float(x.mean() + (q9 - x.mean()) * ol), 2))
            r_["p80"].append(round(float(o[a].mean()), 2)), r_["p90"].append(round(float(o[b].mean()), 2)), r_["hep"].append(round(float(o.mean()), 2))
            r_["kayma"].append(round(float(KAY[k, h]), 2))
        o = np.concatenate([G[k, h] >= ESIK for h in H]); y = np.concatenate([Y[h] for h in H]); b = np.concatenate([B[h] for h in H])
        r_["kar"], r_["sd"] = round(float(y[o].mean() / b[o].mean()), 2), round(float(SD[k]), 2)
        r_ |= {"alan": IDX[k][0], "terim": IDX[k][1], "nrm": [round(float(v), 1 if IDX[k][0] == "z" else 2) for v in NRM[k]]}
        tab["isaret"][k] = r_
        print(s, f" || kurulunca kar normalin {y[o].mean() / b[o].mean():.2f} katı")
    print("\nPuan (q80=1, q90=2; toplam) → gözlenen kurulu düzen sayısı, ≥3 düzen kurulan hafta oranı, kar/normal; r")
    for h in H:
        n = sum((G[k, h] >= ESIK).astype(int) for k in KUL)
        print(f" {h}: r={np.corrcoef(puan[h], n)[0, 1]:+.2f} çeyrekler {np.quantile(puan[h], [.5, .7, .8, .9])} hep: ort {n.mean():.2f} ≥3 %{yuksel((n >= 3).mean()):.0f}", end="")
        for lo, hi in ((0, 0), (1, 3), (4, 5), (6, 99)):
            m = (puan[h] >= lo) & (puan[h] <= hi)
            tab.setdefault("puan", []).append({"m": ORTA[h], "lo": lo, "hi": hi, "n": int(m.sum()), "kar": round(float(Y[h][m].mean()), 3), "nrm": round(float(B[h][m].mean()), 3), "duzen": round(float((n[m] >= 3).mean()), 3)})
            print(f" | {lo}–{hi}: n={m.sum()} ort {n[m].mean():.2f} ≥3 %{yuksel((n[m] >= 3).mean()):.0f} kar %{yuksel(Y[h][m].mean()):.0f}/{yuksel(B[h][m].mean()):.0f}", end="")
        print()
    KARLI = ["balkan", "oluk", "ncp", "rusya", "sirt"]
    kp = {h: sum((F[k, h].mean(1) >= np.quantile(F[k, h].mean(1), .8)).astype(int) + (F[k, h].mean(1) >= np.quantile(F[k, h].mean(1), .9)) for k in KARLI) for h in H}
    for h in H[:2]:
        print(f" yalnız kar düzenleri {h}:", " | ".join(f"{lo}–{hi}: n={m.sum()} kar %{yuksel(Y[h][m].mean()):.0f}/{yuksel(B[h][m].mean()):.0f}" for lo, hi in ((0, 0), (1, 2), (3, 4), (5, 99)) for m in [(kp[h] >= lo) & (kp[h] <= hi)]))
    a, b = [], []
    for s, i in yer.items():
        j = yer.get(s - timedelta(7))
        if j is not None and puan["8-14"][i] >= 4:
            (a if puan["15-21"][j] >= 4 else b).append((Y["8-14"][i], B["8-14"][i], sum(G[k, "8-14"][i] >= ESIK for k in KUL)))
    print(" 8–14'te puan ≥4; bir hafta önce de ≥4 | değil (kar, normal, kurulan düzen):", len(a), np.round(np.mean(a, 0), 2), "|", len(b), np.round(np.mean(b, 0), 2))
    if "yaz" in sys.argv:
        (DATA / "hareket.json").write_text(json.dumps(tab, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
