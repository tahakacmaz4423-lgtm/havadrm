"""Yerdeki kar kaç saatte gider? Kar yağmayan günlerde ölçülmüş kalınlık azalması, artı derece-saatlerle kıyaslanır.

  python araclar/erime_olcum.py        # < 1 dk; girdiler kalinlik_olcum.py ile aynı (.cache/egitim, .cache/kalinlik)
Çift: 06 UTC kalınlığı b > 0 olan gün ile 24 saat sonrası. Kalınlık bildirilmediyse iki uç: hiç sayma / sıfır say (istasyonlar kar bitince çoğunlukla yazmıyor).
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from araclar import kalinlik_olcum as ko, model_egitim as me  # noqa: E402
from havadrm.analysis import kendi  # noqa: E402


def ciftler():
    """[(kış, istasyon, b, a ya da nan, artı derece-saat, yağmur mm, kar suyu, sıcaklık[24])]"""
    G = {k: ({}, set()) for k in ko.IST}
    with ThreadPoolExecutor(6) as ex:
        for k, kal, var in ex.map(ko.indir, [(k, y) for k in ko.IST for y in range(2009, 2026)]):
            G[k][0].update(kal)
            G[k][1].update(var)
    out, SERI = [], []

    def ekle(k, y, h, mm, w, T):
        kal, var = G[k]
        SERI.append((y, k, h, np.nan_to_num(mm), np.nan_to_num(w), T, kal, var))
        for i in range(24, len(h) + 1):
            t = int(h[i - 1]) + 1
            if t % 24 != 6 or not 0 < kal.get(t - 24, 0) < 90 or t not in var or not np.isfinite(T[i - 24:i] + w[i - 24:i]).all():
                continue
            q = slice(i - 24, i)
            out.append((y, k, kal[t - 24], kal.get(t, np.nan), np.clip(T[q], 0, None).sum(), np.nansum(mm[q] - w[q]), w[q].sum(), T[q]))
    for y in range(2010, 2023):
        for k in ko.IST:
            h = np.arange(ko.saat(y - 1, 11, 1, 6), ko.saat(y, 4, 5, 6))
            a = ko.era5(me.ST.index(k), h)
            ekle(k, y, h, a["mm"], ko.su(a["mm"], kendi.birlestir([kendi.puan(a)])), a["t"])
    H, K = me.saatler()
    A = [me.alanlar(m, H, ko.sst(H)) for m in me.MODEL]
    P = np.load(me.D / "sinama.npy", allow_pickle=True).item()["T"]
    mm, T = (np.nanmean([a[c] for a in A], 0) for c in ("mm", "t"))
    for k in ko.IST:
        s = me.ST.index(k)
        for y in np.unique(K):
            q = np.where(K == y)[0]
            ekle(k, int(y), H[q], mm[s][q], ko.su(mm[s][q], {o: x[s][q] for o, x in P.items()}), T[s][q])
    return out, SERI


if __name__ == "__main__":
    L, SERI = ciftler()
    kis, b, a, D, yag, w = (np.array([x[i] for x in L], float) for i in (0, 2, 3, 4, 5, 6))
    kuru = w < .3
    print("çift", len(L), "| yeni kar yok", kuru.sum(), "| sonu bildirilmemiş", np.isnan(a[kuru]).sum())
    for ad, son in (("bildirilen", a), ("eksik = 0", np.nan_to_num(a))):
        q = kuru & np.isfinite(son)
        print(ad, "gün", q.sum())
        for lo, hi in ((0, 6), (6, 24), (24, 48), (48, 96), (96, 400)):
            m = q & (D >= lo) & (D < hi)
            if m.sum() > 3:
                print(f"  artı derece-saat {lo}–{hi}: gün {m.sum():3d}, önce {b[m].mean():.1f} cm, sonra {son[m].mean():.1f} cm, kalan pay %{100 * son[m].sum() / b[m].sum():.0f}, hepsi gitti %{100 * np.mean(son[m] == 0):.0f}")
        best = []
        for sab in np.arange(0, .11, .01):                    # saatte oransal oturma
            for m1 in np.arange(0, .31, .01):                 # cm / artı derece-saat
                for m2 in (0, .1, .2, .4):                    # cm / mm yağmur
                    p = np.clip(b * np.exp(-24 * sab) - m1 * D - m2 * yag, 0, None)
                    best.append((np.abs(p - son)[q].mean(), sab, m1, m2))
        best.sort()
        print("  en iyi (ort. hata, oturma/saat, cm/°C·saat, cm/mm yağmur)", [tuple(round(float(v), 3) for v in x) for x in best[:4]], "| hiç erimez dese", round(np.abs(b - son)[q].mean(), 2), "| hepsi gider dese", round(son[q].mean(), 2))
        B = best[0]
        # kış dışarıda
        H = np.zeros(len(b))
        for y in np.unique(kis):
            e = q & (kis != y)
            z = min((np.abs(np.clip(b * np.exp(-24 * s) - m1 * D - m2 * yag, 0, None) - son)[e].mean(), s, m1, m2) for s in np.arange(0, .11, .02) for m1 in np.arange(0, .31, .02) for m2 in (0, .2))
            H[kis == y] = np.clip(b * np.exp(-24 * z[1]) - z[2] * D - z[3] * yag, 0, None)[kis == y]
        print("  kış dışarıda ort. hata", round(np.abs(H - son)[q].mean(), 2))

    # --- bütün kış boyunca yürüyen örtü: 06 UTC'de yerde ne kadar var? Gözlem listesi hesaba bakılmadan, bir kez seçilir; bütün seçenekler aynı satırlarda
    from havadrm.analysis import kar_harita as kh
    PAR = {"uygulama": (kh.OTURMA, kh.ERIME, kh.YAGMUR), "erime yok": (0, 0, 0), "0,04/oturma 0": (0, .04, .2), "0,02": (.01, .02, .2), "0,02/oturma 0": (0, .02, .2), "0,03/oturma 0,005": (.005, .03, .2), "0,08": (.01, .08, .4)}
    C = {ad: [kh.ortu(w[None], np.clip(mm - w, 0, None)[None], np.nan_to_num(T, nan=9.0)[None], *par)[0] for y, k, h, mm, w, T, kal, var in SERI] for ad, par in PAR.items()}
    print("\nYürüyen örtü (iki gün içinde 4 cm ölçülen dönemler; küçük kayıtlar güvenilmez: istasyonlar mayısta bile 1–2 cm yazmış)")
    for ad0, eksik in (("yalnız bildirilen", False), ("yazılmayan = 0", True)):
        I = []
        for n, (y, k, h, mm, w, T, kal, var) in enumerate(SERI):
            for i, t in enumerate(int(x) + 1 for x in h):
                o = kal.get(t, 0 if eksik and t in var else 99)
                if t % 24 == 6 and o < 90 and max(v if (v := kal.get(t + d, 0)) < 90 else 0 for d in (-48, -24, 0, 24, 48)) >= 4 and np.isfinite(T[max(0, i - 48):i + 1]).all():
                    I.append((n, i, o, y))
        o, Y = np.array([x[2] for x in I], float), np.array([x[3] for x in I])
        P = {ad: np.array([c[n][i] for n, i, *_ in I]) for ad, c in C.items()}
        U, rng = np.unique(Y), np.random.default_rng(0)
        print(f"  {ad0}: gün {len(o)}, ölçülen ort. {o.mean():.1f} cm")
        for ad, p in P.items():
            e = abs(p - o) - abs(P["uygulama"] - o)
            B = [np.concatenate([e[Y == u] for u in rng.choice(U, len(U))]).mean() for _ in range(1000)]
            print(f"    {ad:18s} hata {abs(p - o).mean():.2f}, yanlılık {(p - o).mean():+.2f}, ilişki {np.corrcoef(p, o)[0, 1]:.2f}; uygulamaya göre hata farkı %90 [{np.quantile(B, .05):+.2f}, {np.quantile(B, .95):+.2f}]")
