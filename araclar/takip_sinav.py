"""Uzak haftayı önden seçmenin hangi yolu işe yarıyor? Aynı sayıda haftaya odaklanan yöntemler yarışır.

  python araclar/vade_olcum.py && python araclar/vade_olcum.py uye11 && python -W ignore araclar/takip_sinav.py        # ≈ 1 dk
2000–2019 kışlarının 257 haftalık GEFS tahmini (geliştirme, her kış dışarıda) ve 2020–2026'nın 78 gerçek tahmini (yalnız sınav; hareket_sinav.py indir).
  takvim      o haftanın olağan kar sıklığı                        A puan      uygulamanın bugünkü hareket puanı
  B süreklilik puan + bir hafta önceki koşunun aynı sisteme verdiği puan (merkez en çok `tol` gün kaymış, desen ilişkisi ≥ 0,5)
  C benzer    aynı vadede, öteki kışların en benzer 10 tahmini (kış başına en çok 2) sonrasında kar yağan hafta payı − o haftaların normali
Hedef: 7 günlük pencerede İstanbul'da kar (ERA5, ≥ 1 cm; vekil ölçüm). Arşiv haftalıktır: günlük koşularla süreklilik sınanamaz, yapay koşu üretilmez.
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from havadrm.analysis import hareket as H, uyari  # noqa: E402
from vade_olcum import CACHE, DATA, DAY  # noqa: E402

GUN = [9, 11, 13, 16, 18, 20, 23, 25, 27, 30, 32, 34]
PEN = [(i, i + 1, i + 2) for i in range(10)]                    # kayan pencereler; ortaları 11, 13, 16, 18, 20, 23, …
ORT = np.array([round(np.mean([GUN[j] for j in p])) for p in PEN])
KARLI = ("balkan", "oluk", "ncp", "rusya", "sirt")
ij = lambda a, o: (int((80 - a) / 5), int((o % 360) / 10))
kis = lambda d: d.year + (d.month > 8)
T = H.tablo()
K = list(T["isaret"])
SNOW = set(json.loads((DATA / "era5_istanbul_snow.json").read_text())["snow_days"])


def karli(d, n=3):
    return any((d + timedelta(k)).isoformat() in SNOW for k in range(-n, n + 1))


def normal(d):
    """Öteki yıllarda bu haftanın kar sıklığı."""
    return np.mean([karli(date(y, 1, 1) + timedelta(H._doy(d) + j)) for y in range(1997, 2027) if abs(y - d.year) > 0 for j in (-6, 0, 6)])


def pencere(x):
    """[çıkış, işaret, üye, gün] → üye ortalaması [çıkış, pencere, işaret]"""
    return np.stack([np.nanmean(x[..., list(p)], axis=(2, 3)) for p in PEN], 1)


def gelistirme(uye):
    """2000–2019: standart sapma cinsinden göstergeler ve benzerlik için alanlar."""
    Z = np.load(CACHE)
    A, S = Z["a"], [date.fromisoformat(s) for s in Z["s"]]
    ek = Path(".cache/gefs_yeniden_ek.npz")
    if uye > 5:
        A = np.concatenate([A, np.load(ek)["a"]], 2)
    A = A[:, :, :uye][:, :, :, [DAY.index(g) for g in GUN]].astype(float)      # [çıkış, alan, üye, gün, enlem, boylam]
    A[:, 1] -= 273.15 if np.nanmean(A[:, 1]) > 100 else 0
    x = np.stack([sum(w * np.mean([A[:, 0 if s["alan"] == "z" else 1][..., ij(a, o)[0], ij(a, o)[1]] for a, o in p], axis=0) for w, p in s["terim"]) for s in T["isaret"].values()], 1)
    return S, anomali(x, S), A


def anomali(x, S):
    n = np.array([[[s["nrm"][H._doy(d + timedelta(g))] for g in GUN] for s in T["isaret"].values()] for d in S])
    return pencere((x - n[:, :, None]) / np.array([s["sd"] for s in T["isaret"].values()])[None, :, None, None])


def puan(z, W, ref=None, rw=None):
    """[çıkış, pencere, işaret] → 0–2 puanlar; eşikler (üst %20 ve %10) öteki kışlardan"""
    ref, rw = (z, W) if ref is None else (ref, rw)
    p = np.zeros(z.shape, int)
    for w in np.unique(W):
        q = np.nanquantile(ref[rw != w], [.8, .9], axis=0)
        p[W == w] = (z[W == w] >= q[0]).astype(int) + (z[W == w] >= q[1])
    return p


def onceki(z, P, S, tol, ben=.5):
    """Bir hafta önceki koşunun aynı sisteme verdiği toplam puan: merkez en çok tol gün kaymış, işaret deseni ilişkili."""
    yer, t = {s: i for i, s in enumerate(S)}, P.sum(2)
    out = np.full(t.shape, np.nan)
    m = np.nanmean(z, axis=0)
    for s, i in yer.items():
        j = yer.get(s - timedelta(7))
        if j is None:
            continue
        for a, c in enumerate(ORT):
            L = [b for b, d in enumerate(ORT) if abs(d - 7 - c) <= tol]
            if L:
                r = [np.corrcoef(z[i, a] - m[a], z[j, b] - m[b])[0, 1] for b in L]
                out[i, a] = max([t[j, b] for b, x in zip(L, r) if x >= ben], default=0)
    return out


def benzer(V, S, W, Y, B, V0=None, S0=None, W0=None, Y0=None, B0=None, n=10, kb=2):
    """V: [çıkış, pencere, özellik]; geçmiş tahminlerin (0'lı diziler) en benzerleri, aynı pencere ve ±45 gün mevsim"""
    V0, S0, W0, Y0, B0 = (V, S, W, Y, B) if V0 is None else (V0, S0, W0, Y0, B0)
    d0, d = (np.array([(H._doy(s) + 184) % 365 for s in x]) for x in (S0, S))
    out = np.full(Y.shape, np.nan)
    for a in range(V.shape[1]):
        for i in range(len(S)):
            u = np.where((W0 != W[i]) & (abs(d0 - d[i]) <= 45))[0]
            u = u[np.argsort(np.nanmean((V0[u, a] - V[i, a]) ** 2, axis=1))]
            say, sec = {}, []
            for j in u:
                if say.get(W0[j], 0) < kb:
                    say[W0[j]] = say.get(W0[j], 0) + 1
                    sec.append(j)
                if len(sec) == n:
                    break
            out[i, a] = np.mean(Y0[sec, a] - B0[sec, a])
    return out


def alan(A, S, W):
    """Benzerlik özellikleri: Avrupa–Atlantik 500 hPa ve 850 hPa, vadenin kendi dağılımına göre ölçekli."""
    la, lo = slice(ij(70, 0)[0], ij(30, 0)[0] + 1), [int((o % 360) / 10) for o in range(-40, 61, 10)]
    x = np.stack([np.nanmean(A[:, :, :, list(p)], axis=(2, 3))[:, :, la][..., lo] for p in PEN], 1)
    return ((x - x.mean(0)) / x.std(0)).reshape(len(S), len(PEN), -1)


def yaris(ad, skor, Y, B, W, S, pay=.2, n=2000, sec=(11, 18, 25, 32)):
    """Her vadede haftaların `pay` kadarını seç: seçilenlerde kar, normali; bütün karlı haftaların yakalanan payı"""
    rng = np.random.default_rng(0)
    out = {}
    for c in sec:
        a = int(np.argmin(abs(ORT - c)))
        s = skor[:, a] + 1e-3 * B[:, a]                          # eşitlikte takvim
        ok = np.isfinite(s)
        if ok.sum() < 20:                                      # önceki koşusu olmayan vade
            continue
        k = int(round(pay * ok.sum()))
        m = np.zeros(len(s), bool)
        m[np.where(ok)[0][np.argsort(-s[ok], kind="stable")[:k]]] = True
        u = np.unique(W[ok])
        f = []
        for _ in range(n):
            i = np.concatenate([np.where(ok & (W == w))[0] for w in rng.choice(u, len(u))])
            if m[i].any():
                f.append((Y[i, a] - B[i, a])[m[i]].mean())
        out[c] = (Y[m, a].mean(), B[m, a].mean(), Y[m, a].sum() / Y[ok, a].sum(), *np.quantile(f, [.05, .95]), int(m.sum()))
    print(f"  {ad:26s}", " | ".join(f"{c}g: kar %{100 * x[0]:.0f} (normali %{100 * x[1]:.0f}, fark %90 {100 * x[3]:+.0f}…{100 * x[4]:+.0f}) yakalanan %{100 * x[2]:.0f}" for c, x in out.items()))
    return out


if __name__ == "__main__":
    ek = Path(".cache/gefs_yeniden_ek.npz").exists()
    for uye in (5, 11) if ek else (5,):
        S, Z, A = gelistirme(uye)
        W = np.array([kis(s) for s in S])
        Y = np.array([[float(karli(s + timedelta(int(c)))) for c in ORT] for s in S])
        if uye == 5:
            B = np.array([[normal(s + timedelta(int(c))) for c in ORT] for s in S])
        P = puan(Z, W)
        t = P.sum(2).astype(float)
        kr = P[:, :, [K.index(k) for k in KARLI]].sum(2).astype(float)
        print(f"\n2000–2019, {uye} üye, {len(S)} tahmin; hep kar %{100 * Y[:, 0].mean():.0f}. Her yöntem haftaların %20'sini seçer")
        yaris("takvim", B, Y, B, W, S)
        yaris("A puan", t, Y, B, W, S)
        yaris("A' yalnız kar düzenleri", kr, Y, B, W, S)
        for tol in (1, 3, 5):
            yaris(f"B süreklilik, ±{tol} gün", t + onceki(Z, P, S, tol), Y, B, W, S)
        o3 = onceki(Z, P, S, 3)
        var = np.isfinite(o3)
        yaris("  A, aynı haftalarda", np.where(var, t, np.nan), Y, B, W, S)
        ce = benzer(alan(A, S, W), S, W, Y, B)
        cz = benzer(Z / Z.std(0), S, W, Y, B)
        yaris("C benzer (haritadan)", ce, Y, B, W, S)
        yaris("C benzer (8 göstergeden)", cz, Y, B, W, S)
        print("  bildirim kuralı, 8–14. gün:")
        a = 0
        o = np.nan_to_num(o3[:, a])
        for ad, m in (("puan ≥6", t[:, a] >= 6), ("≥6 ve kar düzenleri ≥3", (t[:, a] >= 6) & (kr[:, a] >= 3)), ("…ve önceki koşu ≥4 (bugünkü)", (t[:, a] >= 6) & (kr[:, a] >= 3) & (o >= 4)),
                      ("…ve önceki koşu ≥6 (sıkı)", (t[:, a] >= 6) & (kr[:, a] >= 3) & (o >= 6))):
            m = m & var[:, a]
            print(f"    {ad:32s} {m.sum():3d} haber, tutan {int(Y[m, a].sum()):2d} (%{100 * Y[m, a].mean():.0f}, normali %{100 * B[m, a].mean():.0f}), karlı haftaların yakalanan payı %{100 * Y[m, a].sum() / Y[var[:, a], a].sum():.0f}")
    F = Path(".cache/hareket_sinav.npz")
    if F.exists():
        q = np.load(F)
        S1 = [date.fromisoformat(s) for s in q["s"]]
        ok = np.array([np.isnan(a).mean() < .1 for a in q["a"]])
        S1, Z1 = [s for s, x in zip(S1, ok) if x], anomali(q["a"][ok], [s for s, x in zip(S1, ok) if x])
        W1 = np.array([kis(s) for s in S1])
        Y1 = np.array([[float(karli(s + timedelta(int(c)))) for c in ORT] for s in S1])
        B1 = np.array([[normal(s + timedelta(int(c))) for c in ORT] for s in S1])
        P1 = puan(Z1, W1, Z, W)
        # uygulamanın donmuş eşikleri (31 üyeye uyarlanmış)
        P1 = np.array([[[H.puanla({k: Z1[i, a, j] - np.interp(ORT[a], T["hafta"], T["isaret"][k]["kayma"]) for j, k in enumerate(K)}, ORT[a])[k] for k in K] for a in range(len(PEN))] for i in range(len(S1))])
        t1 = P1.sum(2).astype(float)
        print(f"\nSINAV 2020–2026, 31 üye, {len(S1)} tahmin; hep kar %{100 * Y1[:, 0].mean():.0f}")
        yaris("takvim", B1, Y1, B1, W1, S1)
        yaris("A puan", t1, Y1, B1, W1, S1)
        for tol in (1, 3, 5):
            yaris(f"B süreklilik, ±{tol} gün", t1 + onceki(Z1, P1, S1, tol), Y1, B1, W1, S1)
        kay = lambda z: z - z.mean(0)
        yaris("C benzer (8 göstergeden)", benzer(kay(Z1) / Z.std(0), S1, W1, Y1, B1, kay(Z) / Z.std(0), S, W, Y, B), Y1, B1, W1, S1)
    # uygulamanın kendi takip işlevi (sistem_takip.guncelle) haftalık koşularla baştan oynatılır
    from havadrm.analysis import sistem_takip as st

    def oynat(ad, S, Z, P, W):
        ko = [st.K.index(k) for k in K]
        O, seri = [], {}
        for i, s in enumerate(S):                                  # her kış boş kayıtla başlar
            w = W[i]
            pen = [{"c": s + timedelta(int(c)), "lead": int(c), "p": {k: int(P[i, a, j]) for j, k in enumerate(K)}, "z": [float(Z[i, a, K.index(k)]) for k in st.K]} for a, c in enumerate(ORT)]
            seri[w] = st.guncelle(seri.get(w), s, pen)
            O = [o for o in O if (o[0], o[1]) not in {(w, x["id"]) for x in seri[w]["olay"]}] + [(w, x["id"], x) for x in seri[w]["olay"]]
        L = [o for *_, o in O]
        print(f"\nTAKİP {ad}: {len(L)} sistem, kış başına {len(L) / len(set(W)):.1f}")
        for lo, hi, m in ((15, 21, "ilk işaret 15–21 gün kala"), (22, 32, "ilk işaret 22–32 gün kala"), (8, 14, "ilk işaret 8–14 gün kala")):
            q = [o for o in L if lo <= (date.fromisoformat(o["ilk"]) - date.fromisoformat(o["iz"][0][0])).days <= hi]
            ikinci = lambda o: (sorted(sum(uyari.izler(o), [])) + [None, None])[1]          # ilk göründüğünden sonraki koşu: eşleşme ya da aynı tarihlerin puanı
            iki = [o for o in q if ikinci(o)]
            sur = [o for o in iki if ikinci(o)[1] >= 4]
            f = lambda L: f"n={len(L)} kar %{100 * np.mean([karli(date.fromisoformat(o['orta'])) for o in L]):.0f} (normali %{100 * np.mean([normal(date.fromisoformat(o['orta'])) for o in L]):.0f})" if L else "yok"
            kay = [abs((date.fromisoformat(o["orta"]) - date.fromisoformat(o["ilk"])).days) for o in sur]
            print(f"  {m}: {f(q)} | bir hafta sonra süren %{100 * len(sur) / max(len(iki), 1):.0f}: {f(sur)} | sönen: {f([o for o in iki if ikinci(o)[1] < 4])} | sürenlerde kayma ort. {np.mean(kay) if kay else 0:.1f} gün")
        return L
    oynat("2000–2019", S, Z, P, W)
    if F.exists():
        oynat("2020–2026 (sınav)", S1, Z1, P1, W1)
