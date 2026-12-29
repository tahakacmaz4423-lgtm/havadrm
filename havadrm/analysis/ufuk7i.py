"""7I öğrenen 35 gün çekirdeği: sapma düzeltmesi, geçmiş benzerler, doğrusal tahmin, birleştirme, ayar. Ağ, saat ve dosya taraması yok; kapalıdır, üretim çağırmaz.

Öğrenme ve sınama `araclar/sinama7i.py`dedir; buradaki işlevler hem sınamada hem canlıda aynen kullanılır. Öğrenilen: `havadrm/data/ufuk7i.npz` (sayılar), `ufuk7i.json` (puanlar).

CANLI KULLANIM (hepsi 2,5° `b` ızgarası, `fizik7g.LA × LO` = 25 × 89; alan: "z500" m, "t850" °C, "msl" hPa)
  L = yukle()                       → `Ogrenilen`
  L.normal(alan, gunler)            [gün, 25, 89]  çalışma normali (son 20 kış, 00 UTC; yalnız ekim–mayıs). HESAP hep buna göredir
  L.gosterim(alan, gunler)          [gün, 25, 89]  gösterim normali (1991–2020). mutlak = normal + hesap sapması; GÖSTERİLEN sapma = mutlak − gosterim.
                                    Bu yüzden bilgi bittiğinde gösterilen sapma sıfıra değil, son 20 kışın 1991–2020'den farkına (küçük, çoğunlukla sıcak) gider: bu iklim kaymasıdır, tahmin değildir
  L.sapma(kaynak, alan, X, D)       X [üye, d=1..n, 25, 89] mutlak alan, D koşunun günü → vadeye bağlı kayması çıkarılmış sapma. Kayma yalnız "gefs" için öğrenildi;
                                    "ifs"/"aifs"te yalnız normal çıkarılır (`L.kaymali(kaynak)`). Gecikmeli koşu KENDİ D'siyle verilir, sonra gün ekseni kaydırılır (D−1 koşusunda A[:, 1:])
  pencere(A, ad, eksik=0)           [üye, 25, 89]  A [üye, d=1.., 25, 89]. Pencerenin bir günü yoksa bütünü NaN. D−1 koşusu h5'in son gününe yetmez: eksik=1 verilirse eldeki 6 günün ortalaması alınır
                                    (h5'te bunun bedeli ölçüldü: `puan["eksik_gun"]`); kullanılırsa çıktıda söylenmelidir
  PENCERE                           {ad: (ilk, son)}: g1..g15 günlük, o11 (11–15), h3 (16–21), h4 (22–28), h5 (29–35), s8..s29 yedi günlük kayan pencereler
  p = L.durum(S)                    S: `durum7i.oku` çıktısı gibi: "gun" ve son 7 tam günün (D−7..D−1) z500, z50, t850, msl, u250 [7, 29, 144], sst, kar, u50eq, u50_60, nino34 alan ve serileri,
                                    ayrıca `endeks.npz`den ao, nao, pna, rmm1, rmm2 [7]. → {blok: katsayılar | None}; eksik blok bilgi yok sayılır, doldurulmaz
  L.endeksler(p)                    {blok: {"deger" (standart sapma), "yuzdelik"}}
  B = L.benzer(p, D, n=30)          [{"gun", "uzaklik", "agirlik", "neden": {blok: katkı}}] kış başına en çok bir geçmiş gün, takvimde ±30 gün. d. gün `gun + d`dir
  L.gecmis_sapma(alan, X, gun)      X [36, 25, 89]: era arşivinden gun..gun+35 günlük ortalamaları (`b_kes` ile b ızgarasına kesilmiş) → [35, 25, 89] sapma, d = 1..35
  L.benzer_sonum(alan, ad)          benzerlerin ağırlıklı ortalamasının geçmişte en iyi çarpanı (0–1; uzun vadede küçüktür)
  R = L.birlestir(alan, ad, {"gefs": A, "ifs": ..., "aifs": ...}, durum=p, agirlik={"gefs": w})
                                    A = pencere(sapma) [üye, 25, 89]; D, D−1, D−2 GEFS koşularının üyeleri np.concatenate ile tek "gefs" olur, w onların `L.gecikme_agirligi(ad, 0|1|2)` ağırlıklarıdır (verilmezse eşit)
        R["orta"]    [25, 89] en iyi tahmin sapması (çalışma normaline göre; öğrenilmiş sönümle normale çekilmiş)
        R["uye"]     {kaynak: [üye, 25, 89]} ayarlı gerçek üyeler, verilen sırada: ortalamaları `orta`, yayılımları geçmişte ölçülen hata kadardır. Kümeleme ve paylar bunlarla
        R["agirlik"] {kaynak: [üye] ağırlık}, bütün kaynak ve üyelerde toplamı 1; eksik (NaN) üyenin ağırlığı 0'dır, "uye"de yeri NaN kalır
        R["sd"]      [25, 89] beklenen hata; R["kaynak"] [{"ad", "agirlik"}] ("durum:nao" gibi adlar yalnız ortalamayı kaydıran durum kaynaklarıdır, üyeleri yoktur)
        Üye sayısı katsayıya girer (az üyeyle ölçülen sönüm çok üyeye göre düzeltilir).
  L.dogrusal(p, alan, ad, N=62)     [25, 89] `birlestir`e giren durum katkısı tek başına (N etkin üye sayısı). Şu an yalnız t850'de, 14. günden sonra, küçük: `puan["kullanim"]`
  L.beceri(alan, ad)                {"harita": MSE becerisi, "pay": becerinin 0'dan büyük çıkma payı, "maske": 0–1 (pay 0,80 → 0, 0,95 → 1), "acc", "mse", "aralik", "n", "kis", "durum"}
                                    durum: "kanıtlı" (MSE becerisinin %90 aralığı sıfırın üstünde ve acc ≥ 0,30), "zayıf" (aralık sıfırın üstünde, acc < 0,30), "gösterilemedi". Puanlar 11 üyeli yeniden tahminlerdendir
  L.puan                            `ufuk7i.json`
1° haritada d ≤ 15 için: b ızgarasındaki `orta` ile ham ortalamanın farkı 1°'ye ara değerlenip 1° ham ortalamaya eklenir; ince ayrıntı ayrıca sınanmamıştır.
Benzerler ortalamaya girmez: modelin üstüne ölçülebilir bir şey eklemediler (`puan["ekleme"]`); bağlam ve gerçek geçmiş gelişim olarak gösterilir.
"en iyi tahmin" bir ortalamadır, tek başına olacak hava değildir. Uzun vadede sıfıra yakın sapma "normal beklenir" değil "bilgi yok" demektir; `beceri` ile birlikte okunur.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import durum7i as d7, fizik7g as f

ALAN = ("z500", "t850", "msl")
VERI = Path(__file__).parents[1] / "data" / "ufuk7i.npz"
PUAN = Path(__file__).with_name("ufuk7i.json")
NLA, NLO = d7.NLA, d7.NLO                                                # `n`: durum ızgarası
BANT = {"o11": (11, 15), "h3": (16, 21), "h4": (22, 28), "h5": (29, 35)}
PENCERE = {f"g{d}": (d, d) for d in range(1, 16)} | BANT | {f"s{s}": (s, s + 6) for s in range(8, 30)}
UYE_SAY = (11, 31, 62, 93)                                               # birleştirme katsayılarının hesaplandığı etkin üye sayıları; arası 1/n'de doğrusal
HEDEF = 40                                                               # ayrı ayrı söndürülen hedef bileşen sayısı
NORMAL_KIS = 20                                                          # çalışma normali: önceki 20 kış
KOMSU_GUN = 30                                                           # benzer aranırken takvimde en çok bu kadar uzak
_kok = np.sqrt(np.cos(np.radians(f.LA)))[:, None] * np.ones(len(f.LO))   # alan ağırlığının karekökü
KOK_B = (_kok / np.sqrt((_kok ** 2).mean())).ravel()


def kis(gun) -> np.ndarray:
    """Kışın bittiği yıl: Ekim 2015–Mayıs 2016 → 2016."""
    g = np.asarray(gun, "M8[D]")
    return (g.astype("M8[M]") + np.timedelta64(3, "M")).astype("M8[Y]").astype(int) + 1970


def yilgun(gun) -> np.ndarray:
    g = np.asarray(gun, "M8[D]")
    return (g - g.astype("M8[Y]")).astype(int)


def harmonik(gun) -> np.ndarray:
    a = 2 * np.pi * np.atleast_1d(yilgun(gun)) / 365.25
    return np.stack([np.ones(len(a))] + [g(k * a) for k in (1, 2) for g in (np.cos, np.sin)], 1)


def pencere(A: np.ndarray, ad: str, eksik: int = 0) -> np.ndarray:
    a, b = PENCERE[ad]
    return A[:, a - 1:b].mean(1) if A.shape[1] >= b - eksik and A.shape[1] >= a else np.full((A.shape[0], *A.shape[2:]), np.nan, "f4")


# --- temel bileşenler ------------------------------------------------------------------------------------

def eof(C: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Eş değişinti matrisi → (n en büyük öz değer, satırları dik birim öz vektörler)."""
    w, v = np.linalg.eigh(C)
    v = v[:, ::-1][:, :n].T
    return np.maximum(w[::-1][:n], 0), v * np.sign(v[np.arange(len(v)), np.abs(v).argmax(1)])[:, None]


def egitim_maskesi(kislar: np.ndarray, w: int) -> np.ndarray:
    """Sınanan kış w için öğrenmeye girebilen satırlar: yalnız w'den önce BİTEN kışlar. Bütün öğrenme buradan geçer."""
    return np.asarray(kislar) < w


# --- durum: günlük alanlardan seriler ---------------------------------------------------------------------

BLOK_DILIM = {"atlantik": (300, 360), "avrupa": (0, 45), "ural": (45, 100), "pasifik": (130, 230)}
KUTU = {"izlanda": ((60, 70), (320, 350)), "azor": ((33, 43), (320, 350)), "avrupa": ((45, 60), (0, 40)), "sibirya": ((40, 60), (80, 120)), "ural": ((55, 70), (45, 75))}      # yer basıncı kutuları


def bloklu_n(z: np.ndarray) -> np.ndarray:
    """z500 [..., 29, 144] (`n` ızgarası, m) → boylam başına Tibaldi–Molteni ters gradyanı (0/1)."""
    s = lambda la: z[..., int(round((90 - la) / 2.5)), :]
    r = np.zeros((*z.shape[:-2], z.shape[-1]), bool)
    for d in (-5, 0, 5):
        r |= ((s(60 + d) - s(40 + d)) / 20 > 0) & ((s(80 + d) - s(60 + d)) / 20 < f.GHGN)
    return r


def seriler(S: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Günlük durum alanlarından [gün] blokaj payları (0–1) ve yer basıncı kutuları (hPa)."""
    b = bloklu_n(S["z500"]).astype("f4")
    out = {f"blok_{k}": b[..., (NLO >= a) & (NLO < c)].mean(-1) for k, (a, c) in BLOK_DILIM.items()}
    return out | {f"kutu_{k}": d7.kutu(S["msl"], q).astype("f4") for k, q in KUTU.items()}


# --- doğrusal tahmin -------------------------------------------------------------------------------------

SIRT = (.003, .01, .03, .1, .3, 1., 3., 10., 100.)


def sirt(X: np.ndarray, Y: np.ndarray, kislar: np.ndarray, grup: np.ndarray, kat: int = 5, ceza=SIRT) -> tuple[np.ndarray, np.ndarray]:
    """Sırt bağlanımı. Ceza, ardışık kış öbekleri dışarıda bırakılarak, sütun öbeği (`grup`: pencere × alan) başına seçilir. Sabit terim yok: iki yan da sapmadır.

    → (B [yordayıcı, hedef], öbek başına seçilen ceza)."""
    K = np.unique(kislar)
    F = np.searchsorted(np.linspace(0, len(K), kat + 1)[1:-1], np.searchsorted(K, kislar), side="right")
    n = len(X)
    XX, XY = np.stack([X[F == i].T @ X[F == i] for i in range(kat)]), np.stack([X[F == i].T @ Y[F == i] for i in range(kat)])
    G, H, iz = XX.sum(0), XY.sum(0), np.trace(XX.sum(0)) / X.shape[1]
    birim, ug = np.eye(X.shape[1]), np.unique(grup)
    hata = np.zeros((len(ceza), len(ug)))
    for i in range(kat):
        if not (F == i).any():
            continue
        for j, c in enumerate(ceza):
            e = ((Y[F == i] - X[F == i] @ np.linalg.solve(G - XX[i] + c * iz * birim, H - XY[i])) ** 2).sum(0)
            hata[j] += np.bincount(np.searchsorted(ug, grup), e, len(ug))
    sec = hata.argmin(0)
    B = np.zeros((X.shape[1], Y.shape[1]), "f8")
    for j in np.unique(sec):
        m = np.isin(grup, ug[sec == j])
        B[:, m] = np.linalg.solve(G + ceza[j] * iz * birim, H[:, m])
    return B, np.array(ceza)[sec]


# --- geçmiş benzerler ------------------------------------------------------------------------------------

def blok_uzaklik(P: dict[str, np.ndarray], Q: dict[str, np.ndarray]) -> np.ndarray:
    """[blok, sorgu, aday]: blok başına kareli uzaklık. Bloklar toplam değişintisi 1 olacak biçimde ölçeklidir; iki rastgele günün beklenen uzaklığı 2'dir."""
    return np.stack([np.maximum((P[b] ** 2).sum(-1)[:, None] + (Q[b] ** 2).sum(-1)[None] - 2 * P[b] @ Q[b].T, 0) for b in P])


def benzer_sec(D: np.ndarray, gun, aday_gun, n: int, kis_ustu: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Bir sorgu günü için: takvimde ±30 gün, başka kış (ve `kis_ustu` verilirse yalnız ondan önceki kışlar), kış başına en yakın tek gün → (aday sıraları, uzaklıklar), yakından uzağa."""
    g, a = np.datetime64(gun, "D"), np.asarray(aday_gun, "M8[D]")
    ka, kg = kis(a), int(kis(g))
    fark = np.abs((yilgun(a) - yilgun(g) + 183) % 365.25 - 183)
    uy = (fark <= KOMSU_GUN) & (ka != kg) & np.isfinite(D)
    if kis_ustu is not None:
        uy &= egitim_maskesi(ka, kis_ustu)
    i = np.nonzero(uy)[0]
    i = i[np.argsort(D[i], kind="stable")]
    i = i[np.sort(np.unique(ka[i], return_index=True)[1])][:n]
    return i, D[i]


def ongoru_uzayi(B: np.ndarray, X: np.ndarray, n: int = 12) -> tuple[np.ndarray, float]:
    """Doğrusal tahminin katsayılarından [yordayıcı, pencere, alan, bileşen] benzerlik uzayı: iki durumun uzaklığı, sonraki 11–35 gün için verdikleri öngörülerin farkıdır.

    Her (pencere, alan) kendi öngörü değişintisiyle eşitlenir. → (W [yordayıcı, n], toplam değişinti = 1 olacak ölçek). X yalnız öğrenme satırları."""
    Q = [B[:, i, j] for i in range(B.shape[1]) for j in range(B.shape[2])]
    Q = np.concatenate([q / np.sqrt(max(((X @ q) ** 2).sum(-1).mean(), 1e-12)) for q in Q], 1).astype("f8")
    C = X.T @ X / len(X)
    kC = np.linalg.cholesky(C + 1e-9 * np.trace(C) / len(C) * np.eye(len(C)))
    w, v = eof(kC.T @ Q @ Q.T @ kC, n)                                    # öngörülerin değişintisini en çok taşıyan n yön
    W = np.linalg.solve(kC.T, v.T) * np.sqrt(w)
    s = float(np.sqrt(((X @ W) ** 2).sum(-1).mean()))
    return W / s, s


def benzer_agirlik(d: np.ndarray, h: float) -> np.ndarray:
    """Uzaklıktan ağırlık: exp(−(d − en yakın)/h), toplamı 1."""
    w = np.exp(-(d - d.min()) / h) if len(d) else d
    return w / w.sum() if len(d) else w


# --- dinamik tahminin sönümü -----------------------------------------------------------------------------

DILIM = (0, 3, 8, 15, 25, 40)                                            # bileşen dilimleri; sonuncudan sonrası "kalan"


def dilimle(n: int, r: int) -> np.ndarray:
    """r bileşenin dilim sırası; n. bileşenden sonrası tek dilimdir."""
    return np.searchsorted(np.array(DILIM[1:]), np.minimum(np.arange(r), n), side="right")


def yumusat(x: np.ndarray, vade: np.ndarray, en: float) -> np.ndarray:
    """İlk eksen boyunca (vade) üçgen çekirdekle komşu pencerelerin birleştirilmesi."""
    w = np.maximum(1 - np.abs(vade[:, None] - vade[None]) / en, 0)
    return np.tensordot(w / w.sum(1, keepdims=True), x, 1)


def sonum(C: np.ndarray, V: np.ndarray, S2: np.ndarray, uye: int, N: float, ceza: float = 0.0) -> np.ndarray:
    """n üyeyle ölçülen eş değişintiden, N üyeli ortalama için sönüm katsayısı (0–1).

    V = İ + σ²/n (İ: ortalamanın öngörülebilir değişintisi). Az üyeyle ölçülen katsayı çok üyeli ortalamayı gereğinden çok söndürür; İ ayrılıp yeniden hesaplanır."""
    I = np.maximum(V - S2 / uye, .1 * V)
    return np.clip(np.maximum(C, 0) / np.maximum((I + S2 / N) * (1 + ceza), 1e-12), 0, 1)


def beklenen_hata(k: dict, a: np.ndarray, uye: int, N: float) -> np.ndarray:
    """Sönümlü ortalamanın bileşen başına beklenen kareli hatası: Vy − 2aC + a²V(N). k: C, V, S2, Vy (koşu başına)."""
    V = np.maximum(k["V"] - k["S2"] / uye, .1 * k["V"]) + k["S2"] / N
    return np.maximum(k["Vy"] - 2 * a * np.maximum(k["C"], 0) + a ** 2 * V, .02 * k["Vy"])


def uye_carpani(E: np.ndarray, S2: np.ndarray, n: float) -> np.ndarray:
    """Üyelerin ortalamadan sapmasını, havuzun yayılımı beklenen hataya eşit olacak biçimde ölçekleyen çarpan (0,5–2). Örnek ortalamasına göre sapma küçüktür: n/(n−1)."""
    return np.clip(np.sqrt(E / np.maximum(S2, 1e-12) * n / max(n - 1, 1)), .5, 2)


# --- birleştirme -----------------------------------------------------------------------------------------

def artilar(G: np.ndarray, h: np.ndarray, ceza: float) -> np.ndarray:
    """min ½aᵀGa − hᵀa, a ≥ 0. `ceza` ilk yordayıcı (sönümlü model) dışındakilerin köşegenini büyütür: kanıt azsa katkıları sıfıra çekilir."""
    from scipy.optimize import nnls
    k = np.full(len(h), ceza)
    k[0] = 0
    o = 1 / np.sqrt(np.maximum(np.diag(G), 1e-12))                        # ölçekler eşitlenir
    U = np.linalg.cholesky(G * o * o[:, None] + np.diag(k + 1e-6)).T
    a = nnls(U, np.linalg.solve(U.T, h * o))[0] * o
    return np.r_[a[:1], np.minimum(a[1:], EN_COK)]


EN_COK = 1.5                                                             # durum tahmini zaten sırtla küçültülmüştür; onu bundan çok büyüten katsayı örnek gürültüsüdür


def uye_duzelt(G: np.ndarray, h: np.ndarray, q: dict, n: int, N: float) -> tuple[np.ndarray, np.ndarray]:
    """n üyeli modelle ölçülmüş çarpım toplamlarını N üyeli ortalamaya taşır [pencere, m, m], [pencere, m]. Kalabalık ortalamanın gürültüsü azdır: durum kaynaklarına kalan pay da azalır."""
    a0, a1 = (sonum(q["C"], q["V"], q["S2"], n, k, q["ceza"][:, None]) for k in (n, N))
    I = np.maximum(q["V"] - q["S2"] / n, .1 * q["V"])
    C, k = np.maximum(q["C"], 0), lambda x: np.maximum(x.sum(1), 1e-12)
    f1, f2 = k(a1 * C) / k(a0 * C), k(a1 ** 2 * (I + q["S2"] / N)) / k(a0 ** 2 * (I + q["S2"] / n))
    G, h = G.copy(), h.copy()
    G[:, 0, 1:] *= f1[:, None]
    G[:, 1:, 0] *= f1[:, None]
    G[:, 0, 0] *= f2
    h[:, 0] *= f1
    return G, h


# --- puanlar ---------------------------------------------------------------------------------------------

def aralik(T: np.ndarray, kislar: np.ndarray, olc, tekrar: int = 2000, tohum: int = 7) -> list[float]:
    """Kış öbekleri yeniden örneklenerek %90 aralık. T: [koşu, toplanabilir terim]; olc(toplamlar [..., terim]) → puan."""
    K = np.unique(kislar)
    S = np.stack([T[kislar == k].sum(0) for k in K])
    r = np.random.default_rng(tohum).integers(0, len(K), (tekrar, len(K)))
    return [float(x) for x in np.nanpercentile(olc(S[r].sum(1)), (5, 95))]


# --- öğrenilmiş dosya ------------------------------------------------------------------------------------

KURUM = {"gefs": "gefs", "ifs": "ecmwf", "aifs": "ecmwf"}                # IFS ve AIFS tek kurumdur
OGRENILMIS = {"gefs": "gefs", "ifs": "ifs", "aifs": "ifs"}               # AIFS'in yeniden tahmini yok: IFS'in katsayıları kullanılır (ölçülmemiş varsayım)
KISIT, YAVAS = 4, ("sst", "kar", "nino34")                               # durum haftasında en az bu kadar tam gün olmalı; yavaş değişenlerde (ERA5T gecikir) bir gün yeter
_pen = {p: i for i, p in enumerate(PENCERE)}


class Ogrenilen:
    """`ufuk7i.npz` üstünde canlı kullanım; işlevler modül başlığında."""

    def __init__(self, V: dict[str, np.ndarray], puan: dict | None = None):
        self.V, self.puan = V | {f"phi_{a}": V[f"psi_{a}"] / (KOK_B ** 2).astype("f4") for a in ALAN}, puan or {}
        V = self.V
        self.bloklar = [str(b) for b in V["blok_ad"]]
        self.kaynaklar = [str(b) for b in V["durum_kaynak"]]             # modelin üstüne eklenen durum tahminleri (blok adları)
        self.benzer_gun = V["ben_gun"].astype("M8[D]")

    # normaller ve sapma
    def _harm(self, ad: str, gunler) -> np.ndarray:
        return (harmonik(gunler) @ self.V[ad]).reshape(-1, len(f.LA), len(f.LO)).astype("f4")

    def normal(self, alan: str, gunler) -> np.ndarray:
        return self._harm(f"normal_{alan}", gunler)

    def gosterim(self, alan: str, gunler) -> np.ndarray:
        return self._harm(f"gosterim_{alan}", gunler)

    def kaymali(self, kaynak: str) -> bool:
        return kaynak == "gefs"

    def sapma(self, kaynak: str, alan: str, X: np.ndarray, D) -> np.ndarray:
        n = X.shape[1]
        g = np.datetime64(D, "D") + np.arange(1, n + 1).astype("m8[D]")
        A = X - self.normal(alan, g)
        return A - self.V[f"kayma_{alan}"][:n].reshape(n, len(f.LA), len(f.LO)).astype("f4") if self.kaymali(kaynak) else A

    def gecmis_sapma(self, alan: str, X: np.ndarray, gun) -> np.ndarray:
        """X [n+1, 25, 89]: geçmiş günün kendisinden (gun) başlayan günlük ortalamalar → [n, 25, 89] gun+1.. 00 UTC'ye ortalanmış, o yılın kendi (önceki 20 kış) normalinden sapma."""
        g = np.datetime64(gun, "D") + np.arange(len(X)).astype("m8[D]")
        y, E = float(np.clip(kis(g[0]), self.V["cag"][0], self.V["cag"][-1])), self.V["cag"].astype(float)
        j = min(int(np.searchsorted(E, y, side="right")) - 1, len(E) - 2)
        w = (y - E[j]) / (E[j + 1] - E[j])
        N = self.V[f"cag_{alan}"]
        a = X - (harmonik(g) @ (N[j] * (1 - w) + N[j + 1] * w)).reshape(X.shape)
        return ((a[1:] + a[:-1]) / 2).astype("f4")

    # durum
    def durum(self, S: dict[str, np.ndarray]) -> dict[str, np.ndarray | None]:
        """S: `durum7i` adlarıyla son 7 gün ("gun" ile). Bloğun bir parçası yoksa blok None."""
        S = {**S, **(seriler(S) if "z500" in S and "msl" in S else {})}
        H, out = harmonik(np.asarray(S["gun"], "M8[D]")), {}
        def ort(x, N, ad):                                                # [gün, n] → tam günlerin sapma ortalaması; normal aynı günlerindir
            m = np.isfinite(x).all(1)
            return (x[m] - H[m] @ N).mean(0) if m.sum() >= (1 if ad in YAVAS else KISIT) else None
        for b in self.bloklar:
            P = []
            for q in str(self.V[f"yuk_{b}_ad"]).split(";"):
                L, N = self.V[f"yuk_{b}_{q}"], self.V[f"yuk_{b}_{q}_n"]
                if q == "seri":
                    for i, ad in enumerate(str(k) for k in self.V[f"yuk_{b}_seri_ad"]):
                        o = ort(np.asarray(S[ad], float)[:, None], N[:, i:i + 1], ad) if ad in S else None
                        P.append(None if o is None else o * L[i])
                    continue
                a = {"c_z500": "z500"}.get(q, q[2:])
                if a not in S:
                    P.append(None)
                    continue
                x = np.asarray(S[a], "f4")
                x = b_kes(x) if q[0] == "c" else np.sqrt(np.maximum(x, 0)) if a == "kar" else x
                m = self.V[f"maske_{a}"].astype(bool) if a in ("sst", "kar") else slice(None)
                P.append(ort(x.reshape(len(x), -1)[:, m] @ L, N, a))
            out[b] = None if any(q is None for q in P) else np.concatenate(P)
        return out

    def _vektor(self, p: dict, blok: str) -> np.ndarray:
        """Eksik blok 0 (bilgi yok) sayılır; öğrenmede de böyledir."""
        return np.zeros(int(self.V["blok_boy"][self.bloklar.index(blok)])) if p.get(blok) is None else p[blok]

    def endeksler(self, p: dict) -> dict[str, dict]:
        """Tek serili bloklar: değer (kendi geçmiş standart sapması cinsinden) ve benzer havuzunun (aynı mevsim, 1960'tan beri) içindeki yüzdeliği."""
        out, k = {}, np.concatenate([[0], np.cumsum(self.V["blok_boy"])])
        for i, b in enumerate(self.bloklar):
            if self.V["blok_boy"][i] == 1 and p.get(b) is not None:
                h = self.V["ben_x"][:, k[i]] * self.V["ben_olcek"][k[i]]
                out[b] = {"deger": round(float(p[b][0]), 2), "yuzdelik": round(float((h[h != 0] < p[b][0]).mean() * 100))}
        return out

    # benzerler
    def benzer(self, p: dict, D, n: int = 30, kis_ustu: int | None = None) -> list[dict]:
        """Uzaklık, iki durumun sonraki 11–35 gün için verdiği öngörülerin farkıdır (`ongoru_uzayi`); rastgele iki gün 2'dir. `neden`: blok ağırlığı × (1 − blok uzaklığı/2); artı o blok benziyor demektir."""
        X = self.V["ben_x"].astype("f4") * self.V["ben_olcek"]
        q, W, k = np.concatenate([self._vektor(p, b) for b in self.bloklar]), self.V["ben_w"], np.concatenate([[0], np.cumsum(self.V["blok_boy"])])
        i, d = benzer_sec((((X - q) @ W) ** 2).sum(1), D, self.benzer_gun, n, kis_ustu)
        w, pay = benzer_agirlik(d, float(self.V["ben_h"])), self.V["ben_pay"]
        return [{"gun": str(self.benzer_gun[j]), "uzaklik": round(float(e), 3), "agirlik": round(float(a), 4),
                 "neden": {b: round(float(pay[m] * (1 - ((X[j, k[m]:k[m + 1]] - q[k[m]:k[m + 1]]) ** 2).sum() / 2)), 3) for m, b in enumerate(self.bloklar) if p.get(b) is not None}} for j, e, a in zip(i, d, w)]

    def benzer_sonum(self, alan: str, ad: str) -> float:
        """Benzerlerin ağırlıklı ortalamasının çarpanı (geçmişte en iyi sonucu veren küçültme)."""
        return float(self.V["ben_sonum"][_pen[ad], ALAN.index(alan)])

    # tahmin
    def _bilesen(self, alan: str, A: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """[..., 25, 89] → (ilk 40 bileşenin katsayıları, kalan alan)"""
        x = A.reshape(*A.shape[:-2], -1)
        c = x @ self.V[f"psi_{alan}"].T
        return c, x - c @ self.V[f"phi_{alan}"]

    def durum_tahmin(self, p: dict, alan: str, ad: str) -> dict[str, np.ndarray]:
        """{kaynak: [40] bileşen} durumdan doğrusal tahminler (ağırlıksız)."""
        return {b: self._vektor(p, b) @ self.V[f"dog_{b}"][:, _pen[ad], ALAN.index(alan)] for b in self.kaynaklar}

    def dogrusal(self, p: dict, alan: str, ad: str, N: float = 62) -> np.ndarray:
        """Durum kaynaklarının ağırlıklı katkısı (alan); `birlestir`in `durum` ile eklediği budur. Ağırlık 0 ise sıfır alandır."""
        A = self.katsayi(ALAN.index(alan), _pen[ad], N, True)[1:]
        return (sum(a * x for a, x in zip(A, self.durum_tahmin(p, alan, ad).values())) @ self.V[f"phi_{alan}"]).reshape(len(f.LA), len(f.LO)) if len(A) else np.zeros((len(f.LA), len(f.LO)))

    def gecikme_agirligi(self, ad: str, gun: float) -> float:
        """`gun` gün önceki koşunun bir üyesinin, en yeni koşunun üyesine göre ağırlığı (0–1). 3–4 gün gecikmeyle ölçüldü (ECMWF yeniden tahmini); daha kısa gecikme bundan üstel aradeğerdir, ayrıca sınanmadı."""
        return float(self.V["gecikme"][_pen[ad]] ** (gun / 3.5))

    def katsayi(self, a: int, i: int, N: float, durumlu: bool) -> np.ndarray:
        """[1 + durum kaynağı] birleştirme katsayıları, N etkin üye için."""
        x = 1 / np.array(UYE_SAY[::-1], float)
        K = self.V["katsayi"][::-1, i, a] if durumlu else np.pad(self.V["katsayi_model"][::-1, i, a, None], ((0, 0), (0, len(self.kaynaklar))))
        return np.array([np.interp(1 / N, x, K[:, j]) for j in range(K.shape[1])])

    def birlestir(self, alan: str, ad: str, dinamik: dict[str, np.ndarray], durum: dict | None = None, agirlik: dict[str, np.ndarray] | None = None) -> dict | None:
        """dinamik: {kaynak: [üye, 25, 89] pencere sapması}. NaN'lı üyenin ağırlığı 0'dır ve "uye"de NaN kalır; kaynağın iki geçerli üyesi yoksa kaynak düşer, hiç kaynak kalmazsa None."""
        i, a, V, K = _pen[ad], ALAN.index(alan), self.V, HEDEF
        D, W, tam = {}, {}, {}
        for k, x in dinamik.items():
            if x is None:
                continue
            w = np.ones(len(x)) if agirlik is None or k not in agirlik else np.asarray(agirlik[k], float).copy()
            m = np.isfinite(x).all((1, 2)) & (w > 0)
            if m.sum() > 1:
                D[k], W[k], tam[k] = x[m], w[m] / w[m].sum(), m
        if not D:
            return None
        T, kurum = {}, {}
        for k, x in D.items():
            o = f"{OGRENILMIS[k]}_{alan}" if f"C_{OGRENILMIS[k]}_{alan}" in V else f"gefs_{alan}"
            q = {n: V[f"{n}_{o}"][i].astype(float) for n in ("C", "V", "S2", "Vy")}
            n0, w = int(V[f"uye_{o}"]), W[k]
            N = 1 / (w ** 2).sum()                                        # etkin üye sayısı
            s = sonum(q["C"], q["V"], q["S2"], n0, N, float(V[f"ceza_{o}"][i]))
            c, kalan = self._bilesen(alan, x)
            oc, ok = w @ c, w @ kalan
            T[k] = {"c": c - oc, "kalan": kalan - ok, "N": N, "tahmin": (s[:K] * oc, s[K] * ok), "E": beklenen_hata(q, s, n0, N) * float(V[f"oran_{o}"][i]), "S2": q["S2"]}
            kurum.setdefault(KURUM[k], []).append(k)
        g = {"gefs": 1.0, "ecmwf": 1.0} if len(kurum) < 2 else dict(zip(("gefs", "ecmwf"), V["kaynak_pay"][i, a].astype(float)))
        pay = {k: g[m] / len(L) for m, L in kurum.items() for k in L}
        A = self.katsayi(a, i, T["gefs"]["N"] if "gefs" in T else max(q["N"] for q in T.values()), durum is not None)
        c = A[0] * sum(pay[k] * T[k]["tahmin"][0] for k in T)
        r = A[0] * sum(pay[k] * T[k]["tahmin"][1] for k in T)
        if durum is not None and A[1:].any():
            c = c + sum(w * x for w, x in zip(A[1:], self.durum_tahmin(durum, alan, ad).values()))
        phi, bic = V[f"phi_{alan}"], (len(f.LA), len(f.LO))
        E = np.min([q["E"] for q in T.values()], 0) * (float(V["kaynak_hata"][i, a]) if len(kurum) > 1 else 1)
        uye = {}
        for k, q in T.items():
            m = uye_carpani(E, q["S2"], q["N"])
            uye[k] = np.full((len(tam[k]), *bic), np.nan, "f4")
            uye[k][tam[k]] = ((c + q["c"] * m[:K]) @ phi + r + q["kalan"] * m[K]).reshape(-1, *bic)
        top = sum(pay.values())
        pay_ = {k: pay[k] / top if top > 0 else 1 / len(T) for k in T}
        uw = {k: np.zeros(len(tam[k])) for k in T}
        for k in T:
            uw[k][tam[k]] = pay_[k] * W[k]
        kay = [{"ad": k, "agirlik": round(float(A[0] * pay[k]), 3)} for k in T] + [{"ad": f"durum:{b}", "agirlik": round(float(w), 3)} for b, w in zip(self.kaynaklar, A[1:]) if w > 0]
        return {"orta": (c @ phi + r).reshape(bic).astype("f4"), "uye": uye, "agirlik": uw,
                "sd": np.sqrt(np.clip(E[:K] @ phi ** 2 + E[K] * V[f"kalan_{alan}"], 0, None)).reshape(bic).astype("f4"), "kaynak": kay}

    def beceri(self, alan: str, ad: str) -> dict:
        i, bic = _pen[ad], (len(f.LA), len(f.LO))
        P = self.puan.get("birlesim", {}).get(alan, {}).get(ad)
        pay = self.V[f"becpay_{alan}"][i].reshape(bic).astype("f4") / 100
        o = {"harita": self.V[f"becmse_{alan}"][i].reshape(bic).astype("f4") / 100, "pay": pay, "maske": np.clip((pay - .8) / .15, 0, 1), "acc": None, "mse": None, "aralik": None, "n": None, "durum": "gösterilemedi"}
        if P:
            z = P["mse"][1] > 0
            o |= {"acc": P["acc"][0], "mse": P["mse"][0], "aralik": {"acc": P["acc"][1:], "mse": P["mse"][1:]}, "n": self.puan.get("n"), "kis": self.puan.get("kis"),
                  "durum": "kanıtlı" if z and P["acc"][0] >= .3 else "zayıf" if z else "gösterilemedi"}
        return o


def b_kes(x: np.ndarray) -> np.ndarray:
    """`n` ızgarası [..., 29, 144] → `b` ızgarası [..., 25, 89]; aynı düğümlerdir, ara değer yoktur."""
    return x[..., np.searchsorted(-NLA, -f.LA)[:, None], np.searchsorted(NLO, f.LO % 360)]


def yukle(veri: Path = VERI, puan: Path = PUAN) -> Ogrenilen:
    with np.load(veri, allow_pickle=False) as z:
        V = {k: z[k] for k in z.files}
    return Ogrenilen(V, json.loads(Path(puan).read_text(encoding="utf-8")) if Path(puan).exists() else {})
