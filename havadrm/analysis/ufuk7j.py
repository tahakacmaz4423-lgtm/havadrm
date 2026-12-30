"""7J yeni motoru: GEFS'in ikinci haftasından ERA5'te öğrenilmiş atmosfer gelişimiyle ileriye giden "köprü" ve onu hedef haftanın kendi tahminiyle birleştiren az katsayılı motor. Ağ, saat, dosya taraması yok; kapalıdır, üretim çağırmaz.

Öğrenme ve sınama `araclar/sinama7j.py`dedir; buradaki işlevler sınamada ve canlıda aynen kullanılır. Öğrenilen sayılar `havadrm/data/ufuk7j.npz`, puanlar ve kararlar `ufuk7j.json`.

MOTOR (alan ve pencere başına dört katsayı, hepsi ≥ 0; GEFS yeniden tahminlerinin yalnız önceki kışlarından, komşu vadelerle yumuşatılmış)
  yeni = a1·x1 + a2·x2 + b·köprü + c·NAO
    x1, x2   hedef haftanın yanlılığı düzeltilmiş GEFS ortalaması: ilk 25 hedef bileşeni ve kalan ince ayrıntı (eski motorda 41 ayrı sönüm katsayısı vardı)
    köprü    8–14. günün en iyi tahmini (eski motorun aynı pencere tahmini) sektör bileşenlerine indirilir; 50 hPa vorteksi D−5..D−1, deniz sıcaklığı
             (gözlemi geç geldiği için) D−11..D−7 gözleminden alınır.
             Bu 58 sayılık durum, ERA5 1960+ günlerinde öğrenilen haftalık geçiş işleciyle (doğrusal ters model, Penland ve Sardeshmukh 1995) hedef haftaya taşınır.
    NAO      eski motorun NAO kaynağı: son haftanın NAO'sundan doğrusal tahmin (eskide yalnız t850'de)
  SINIR     doğrusal işleç yalnız öğrendiği aralıkta sınanmıştır. Durumun her bloğu (dolaşım, vorteks, deniz) ve NAO, işlecin öğrendiği kışlarda görülmüş aralığa indirilir (`sinirla`): önce her bileşen en küçük
             ve en büyük değerine, sonra blok, ortak değişintiye göre en uzak öğrenme gününün uzaklığına. Öğrenme günleri değişmez. Geçmiş sınamada da canlıda da aynı işlevdir; çalıştığı yerde `sinir_bilgi` söyler.
  Neden işe yarar: GEFS 8–14. günü 22–28. günden çok daha iyi bilir; o haftadan sonrasının ortalama gelişimi 60 yılı aşkın gözlemden, modelin kendi uzak vadesinden daha az gürültüyle okunur.

BENZERLER  geçmiş günler yalnız harita benzerliğiyle değil, önceki haftanın değişim yönüyle birlikte seçilir (`benzerler`). Tahmine girmezler: ölçülen becerileri köprününkinin çok altındadır.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import fizik7g as f, ufuk7i as u

ALAN = u.ALAN
VERI = Path(__file__).resolve().parents[1] / "data" / "ufuk7j.npz"
PUAN = Path(__file__).with_name("ufuk7j.json")
PEN = tuple(p for p in u.PENCERE if p[0] in "soh")                        # o11, h3, h4, h5, s8..s29
YENI = tuple(p for p in PEN if p[0] == "h" or p[0] == "s" and int(p[1:]) >= 12)      # yeni motorun hesaplandığı pencereler; öncesinde yeni = eski
# donmuş ayarlar (`.cache/7j/kilit.json`): hepsi 2007–2013 geliştirme kışlarında seçildi
AYAR = {"kaynak": "s8", "kume": {"c_z500": 20, "c_t850": 15, "c_msl": 15, "n_z50": 3, "n_sst": 5}, "sirt": .3, "tavan": .98, "adim": 7, "geri": 5, "oncu": 25, "en_cok": 1.5}
KAYNAK = ("x1", "x2", "kopru", "nao")
MERKEZ, BAS = sum(u.PENCERE["s8"]) / 2, -2.5                             # 8–14. günün ortası; D−5..D−1 günlük ortalamalarının ortası
YAVAS = {"n_sst": 6}                                                     # deniz sıcaklığı bu kadar gün geriden okunur: ERA5 5–7 gün gecikir, sınamada da öyledir
BENZER = {"kume": {"n_z500": 15, "n_t850": 10, "n_msl": 10, "n_z50": 5}, "geri": 3, "onceki": 4, "gidis": .5, "en": 1.0}


# --- köprü: durum, geçiş, ileri taşıma ------------------------------------------------------------------------

def yuk(x: np.ndarray, n: int) -> np.ndarray:
    """[r, n] yük: x @ yük = toplam değişintisi 1'e ölçeklenmiş ilk n bileşen."""
    q, v = u.eof(np.cov(np.asarray(x, "f8").T), n)
    return v.T / np.sqrt(q.sum())


def gecis(x0: np.ndarray, x7: np.ndarray, sirt: float = AYAR["sirt"]) -> np.ndarray:
    """[m, m] haftalık geçiş işleci: x(t+7) ≈ G x(t). Sırt cezası ortalama değişintinin `sirt` katı."""
    C = x0.T @ x0
    return np.linalg.solve(C + sirt * np.trace(C) / len(C) * np.eye(len(C)), x0.T @ x7).T


def ust(G: np.ndarray, gun: float, tavan: float = AYAR["tavan"]) -> np.ndarray:
    """G'nin gun/7'inci kuvveti; büyüyen kip olamaz (|öz değer| ≤ tavan). 0. gün birim matristir."""
    q, v = np.linalg.eig(G)
    b = np.abs(q)
    q = np.where(b > tavan, q / np.maximum(b, 1e-12) * tavan, q)
    return ((v * q.astype(complex) ** (gun / AYAR["adim"])) @ np.linalg.inv(v)).real


def desen(x0: np.ndarray, Y: np.ndarray, sirt: float = AYAR["sirt"]) -> np.ndarray:
    """[m, r]: durumdan aynı haftanın alanına bağlanım."""
    C = x0.T @ x0
    return np.linalg.solve(C + sirt * np.trace(C) / len(C) * np.eye(len(C)), x0.T @ Y)


def ara_durum(G: np.ndarray, z0: np.ndarray, zd: np.ndarray) -> np.ndarray:
    """11. günün durumu [.., m]: dolaşım bileşenleri (ilk zd.shape[-1] sütun) tahminden, vorteks ve deniz bugünkü durumun G ile taşınmış hâlinden."""
    z = z0 @ ust(G, MERKEZ - BAS).T
    z[..., :zd.shape[-1]] = zd
    return z


def tasi(G: np.ndarray, z: np.ndarray, pencere: str) -> np.ndarray:
    """11. günün durumu → hedef pencerenin ortasındaki durum."""
    return z @ ust(G, sum(u.PENCERE[pencere]) / 2 - MERKEZ).T


# --- öğrenilen aralık -----------------------------------------------------------------------------------------------

def sinir_ogren(x0: np.ndarray, boy) -> dict[str, np.ndarray]:
    """Öğrenme satırlarının [n, m] aralığı: bileşenlerin en küçüğü ve en büyüğü, blokların (boy: ardışık sütun sayıları) ters eş değişintisi ve en uzak satırın uzaklığı."""
    M, r, j = np.zeros((x0.shape[1],) * 2), [], 0
    for n in boy:
        x = np.asarray(x0[:, j:j + n], "f8")
        M[j:j + n, j:j + n] = np.linalg.inv(np.atleast_2d(np.cov(x.T)) + 1e-9 * np.eye(n))
        r.append(np.sqrt(np.einsum("ni,ij,nj->n", x, M[j:j + n, j:j + n], x).max()))
        j += n
    return {"alt": x0.min(0), "ust": x0.max(0), "ters": M, "uzak": np.array(r)}


def sinirla(z: np.ndarray, S: dict[str, np.ndarray], boy, bas: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """[.., m] durum → (aralığa indirilmiş durum, [.., blok] kalan boy / ilk boy; 1: dokunulmadı). bas: ilk blokun sırası (yalnız baştaki bloklar da verilebilir)."""
    z = np.asarray(z, "f8")
    o, P, j = [], [], int(sum(boy[:bas]))
    i = 0
    for b, n in enumerate(boy[bas:], bas):
        if i >= z.shape[-1]:
            break
        x, c = z[..., i:i + n], slice(j, j + n)
        q = np.clip(x, S["alt"][c], S["ust"][c])
        d = np.sqrt(np.einsum("...i,ij,...j->...", q, S["ters"][c, c], q))
        q = q * np.minimum(1, S["uzak"][b] / np.maximum(d, 1e-12))[..., None]
        P.append(q)
        o.append(np.where((q == x).all(-1), 1.0, np.sqrt((q ** 2).sum(-1) / np.maximum((x ** 2).sum(-1), 1e-24))))
        i, j = i + n, j + n
    return np.concatenate(P, -1), np.stack(o, -1)


# --- birleştirme -------------------------------------------------------------------------------------------------

def katsayi(G: np.ndarray, h: np.ndarray, en_cok: float = AYAR["en_cok"]) -> np.ndarray:
    """min ½aᵀGa − hᵀa, a ≥ 0; ilk kaynak dışındakiler en çok `en_cok`."""
    from scipy.optimize import nnls
    o = 1 / np.sqrt(np.maximum(np.diag(G), 1e-9))
    U = np.linalg.cholesky(G * o * o[:, None] + 1e-6 * np.eye(len(h))).T
    a = nnls(U, np.linalg.solve(U.T, h * o))[0] * o
    return np.r_[a[:1], np.minimum(a[1:], en_cok)]


# --- benzerler ------------------------------------------------------------------------------------------------------

def _uz(q: np.ndarray, P: np.ndarray) -> np.ndarray:
    return ((P - q) ** 2).sum(1) / (P ** 2).sum(1).mean()


def benzerler(q: np.ndarray, q1: np.ndarray, P: np.ndarray, P1: np.ndarray, D, gunler: np.ndarray, n: int = 30, gidis: float = BENZER["gidis"], kis_ustu: int | None = None) -> list[dict]:
    """q, P: bugünün ve havuz günlerinin durumu (son 3 gün); q1, P1: 4 gün öncekiler. Uzaklık = (harita + gidis·değişim) / (1 + gidis); rastgele iki gün 2'dir. Takvimde ±30 gün, kış başına en yakın tek gün.

    → [{"i", "gun", "uzaklik", "harita", "gidis" (son bir haftanın değişimlerinin bağıntısı, −1..1), "agirlik"}] yakından uzağa"""
    a, b = _uz(q, P), _uz(q - q1, P - P1)
    i, d = u.benzer_sec((a + gidis * b) / (1 + gidis), D, gunler, n, kis_ustu)
    w = u.benzer_agirlik(d, BENZER["en"])
    t, T = q - q1, P[i] - P1[i]
    r = (T @ t) / np.maximum(np.sqrt((T ** 2).sum(1) * (t @ t)), 1e-12)
    return [{"i": int(k), "gun": str(gunler[k]), "uzaklik": round(float(x), 3), "harita": round(float(a[k]), 3), "gidis": round(float(y), 2), "agirlik": round(float(z), 4)} for k, x, y, z in zip(i, d, r, w)]


# --- bağımlı üyeler --------------------------------------------------------------------------------------------------

DENETIM = Path(__file__).with_name("denetim7k.json")


@lru_cache(maxsize=1)
def _bag() -> dict:
    """`araclar.denetim7k bagimlilik` tablosu: vade ve pencere boyu başına s = I/σ² (koşu ortalamasındaki gerçek işaretin üye yayılımına oranı), s2 = σ² (son vadeninkine bölünmüş), d7 = D(7 gün)/σ² ve gecikme üssü."""
    return json.loads(DENETIM.read_text(encoding="utf-8"))["bagimlilik"]["tablo"]


def _vade(pencere) -> tuple[float, float]:
    """(orta, boy)"""
    a, b = u.PENCERE[pencere] if isinstance(pencere, str) else (pencere, pencere) if np.isscalar(pencere) else pencere
    return (a + b) / 2, float(b - a + 1)


def _isaret(orta: float, boy: float, alan: str, tur: str, hangi: str) -> float:
    """Tablodan s, s2 ya da d7: vadede logaritmik, pencere boyunda doğrusal ara değer."""
    B = (1, 5, 7)
    v = [np.exp(np.interp(orta, _bag()[f"{alan}/{tur}/{b}"]["orta"], np.log(_bag()[f"{alan}/{tur}/{b}"][hangi]))) for b in B]
    return float(np.interp(boy, B, v))


def kosu_bagi(pencere, gecikme, alan: str = "t850", tur: str = "kutu") -> dict:
    """Koşuların ortak işaretleri, EN YENİ koşunun σ²'si biriminde: "I" [koşu, koşu] işaretlerin eş değişintisi, "D" [koşu, koşu] farklarının karesi, "v" [koşu] üye yayılımı; "s" [koşu] işaretin KENDİ yayılımına oranı, "ro" işaretlerin bağıntısı."""
    o, b = _vade(pencere)
    g = np.asarray(gecikme, float)
    T = _bag()[f"{alan}/{tur}/7"]
    s, v = (np.array([_isaret(o + x, b, alan, tur, k) for x in g]) for k in ("s", "s2"))
    v = v / v[int(np.argmin(g))]
    D = np.zeros((len(g), len(g)))
    for i in range(len(g)):
        for j in range(i):
            k = i if g[i] < g[j] else j                                   # farkın vadesi: ikisinin yenisi
            D[i, j] = D[j, i] = _isaret(o + g[k], b, alan, tur, "d7") * v[k] * (abs(g[i] - g[j]) / 7) ** T["us"]
    q = s * v
    I = np.clip((q[:, None] + q[None] - D) / 2, 0, np.sqrt(q[:, None] * q[None]))
    I[np.diag_indices(len(g))] = q
    return {"I": I, "D": D, "s": s, "v": v, "ro": I / np.sqrt(q[:, None] * q[None]), "orta": o, "olculen_son": T["olculen_son"]}


def etkin_uye(pencere, gecikme=(0, 1, 2), uye=31, agirlik=None, alan: str = "t850", tur: str = "kutu") -> dict:
    """Farklı günlerde başlayan koşuların havuzunda etkin üye sayıları; tanımlar `araclar/denetim7k.py` başlığında.

    "pay" üye payının arkasındaki sürekli (gizli) değişkenindir: 16–28. günlerde 9–14. Sayılan payın kendisi (eşiği aştı / aşmadı) daha az birlikte oynar; onun karşılığı `senaryo7j.Oynaklik`tadır (üç canlı günde 18–24) ve ekranda o yazılır."""
    g = np.asarray(gecikme, float)
    n = np.broadcast_to(np.asarray(uye, float), g.shape)
    w = np.ones(len(g)) if agirlik is None else np.asarray(agirlik, float)
    if not (n * w > 0).any():
        raise ValueError("üye yok")
    m = n * w > 0
    g, n, w = g[m] - g[m].min(), n[m], w[m]
    K = kosu_bagi(pencere, g, alan, tur)
    P, i0 = n * w / (n * w).sum(), int(np.argmin(g))                      # koşu payları; en yeni koşu
    ic, gurultu = K["s"] / (1 + K["s"]), float((P ** 2 * K["v"] / n).sum())
    d = K["D"][i0]
    fark = float(P @ ((d[:, None] + d[None] - K["D"]) / 2) @ P)           # bileşik işaretin en yeni koşununkinden uzaklığı
    q, C = K["I"][i0, i0], float(P @ np.diag(K["I"]))
    kat = q * (float(P @ K["I"] @ P) + gurultu) / C - q
    c = P * np.sqrt(ic)
    return {"sayi": int(n.sum()), "esit": 1 / float((P ** 2 / n).sum()), "hata": 1 / (gurultu + max(fark, 0)), "pay": 1 / (float((P ** 2 * (1 - ic) / n).sum()) + float(c @ K["ro"] @ c)), "katsayi": float(1 / kat) if kat > 1e-4 else 1e4, "ic": float(ic[i0]), "ro": np.round(K["ro"], 3).tolist(),
            "durum": "uzatma" if K["orta"] > K["olculen_son"] else "ölçüldü" if set(np.diff(np.sort(g))) <= {7.0} else "ara değer"}


def olagan_dagilim(uye, gecikme, pencere, olagan, agirlik=None, alan: str = "t850", tur: str = "kutu", tekrar: int = 20000) -> tuple[np.ndarray, np.ndarray]:
    """Sıradan bir günde payın dağılımı, sıralı: (koşu bağımlılığıyla, üyeler bağımsız sayılırsa) [tekrar]."""
    from scipy.stats import norm
    g = np.asarray(gecikme, float)
    n = np.broadcast_to(np.asarray(uye, int), g.shape)
    p0 = np.clip(np.broadcast_to(np.asarray(olagan, float), g.shape), 1e-6, 1 - 1e-6)
    w = np.ones(len(g)) if agirlik is None else np.asarray(agirlik, float)
    K = kosu_bagi(pencere, g - g.min(), alan, tur)
    ic, ro = K["s"] / (1 + K["s"]), K["ro"]
    q, v = np.linalg.eigh(ro)
    r = np.random.default_rng(7)
    z = r.standard_normal((tekrar, len(g))) @ (v * np.sqrt(np.maximum(q, 0))).T
    pay = lambda o: np.sort((r.binomial(n, o) * w).sum(1) / (n * w).sum())
    return pay(norm.cdf((norm.ppf(p0) - np.sqrt(ic) * z) / np.sqrt(1 - ic))), pay(np.broadcast_to(p0, (tekrar, len(g))))


def ust_pay(S: np.ndarray, P) -> np.ndarray:
    """Sıralı S'nin P'ye eşit ya da daha büyük payı: tek yanlı p, hiçbir zaman 0 değildir."""
    return (len(S) - np.searchsorted(S, np.asarray(P) - 1e-9) + 1) / (len(S) + 1)


def pay_sinamasi(say, uye, gecikme, pencere, olagan, agirlik=None, alan: str = "t850", tur: str = "kutu", tekrar: int = 20000) -> dict:
    """Payın olağan oynaklıktan ayrılıp ayrılmadığı; tanım `araclar/denetim7k.py` başlığında."""
    g = np.asarray(gecikme, float)
    n, x, p0 = (np.broadcast_to(np.asarray(q, float), g.shape) for q in (uye, say, olagan))
    w = np.ones(len(g)) if agirlik is None else np.asarray(agirlik, float)
    a, b = olagan_dagilim(uye, gecikme, pencere, olagan, agirlik, alan, tur, tekrar)
    P, o = (float((q * w).sum() / (n * w).sum()) for q in (x, p0 * n))
    return {"pay": P, "olagan": o, "p": float(ust_pay(a, P)), "p_bagimsiz": float(ust_pay(b, P)), "p_eksi": float(ust_pay(np.sort(-a), -P)), "alt": float(np.quantile(a, .05)), "ust": float(np.quantile(a, .95)), "etkin": etkin_uye(pencere, g, n, w, alan, tur)["pay"]}


# --- öğrenilmiş dosya -------------------------------------------------------------------------------------------------

BIC = (len(f.LA), len(f.LO))


class Ogrenilen:
    """`ufuk7j.npz` üstünde canlı hesap. L7: `ufuk7i.yukle()` (normaller, hedef bileşenleri, NAO kaynağı, eski motor)."""

    def __init__(self, V: dict[str, np.ndarray], L7: u.Ogrenilen, puan: dict | None = None):
        self.V, self.L7, self.puan = V, L7, puan or {}
        self.pencere = [str(p) for p in V["pencere"]]
        self.boy = {str(k): int(n) for k, n in zip(V["durum_ad"], V["durum_boy"])}
        self.sinir = {k[6:]: V[k].astype("f8") for k in V if k.startswith("sinir_")}

    def acik(self, alan: str, ad: str) -> bool:
        """Yeni motor bu alan ve pencerede kabul edildi mi (geliştirmede artı ve kilitli sınamada alt sınır sıfırın üstünde)?"""
        return ad in self.puan.get("acik", {}).get(alan, ())

    def _durum(self, ad: str, x: np.ndarray, gunler, tur: str) -> np.ndarray:
        """Günlük alanlar [gün, ..] → yüklere izdüşen sapma ortalaması; tam olmayan gün atlanır, hiç yoksa hata."""
        x = np.asarray(x, "f4").reshape(len(x), -1)
        if f"maske_{ad}" in self.V:
            x = x[:, self.V[f"maske_{ad}"].astype(bool)]
        m = np.isfinite(x).all(1)
        if not m.any():
            raise ValueError(f"{ad}: durum alanı yok")
        return (x[m] @ self.V[f"{tur}_{ad}"] - u.harmonik(np.asarray(gunler)[m]) @ self.V[f"{tur}n_{ad}"]).mean(0)

    def bugun(self, S: dict) -> np.ndarray:
        """[m] bugünkü durum: S `durum7i.oku` biçiminde son 7 gün ("gun", z500, t850, msl, z50 [gün, 29, 144], sst); dolaşım ve vorteks son 5 günden, deniz sıcaklığı haftanın gelmiş günlerinden."""
        P = []
        for k in self.boy:
            j = slice(None) if k in YAVAS else slice(-AYAR["geri"], None)
            x = S[k[2:]][j]
            P.append(self._durum(k, u.b_kes(x) if k[0] == "c" else x, np.asarray(S["gun"], "M8[D]")[j], "yuk"))
        return np.concatenate(P)

    def deniz_ucu(self, z0: np.ndarray) -> list[float]:
        """[bugünkü deniz sıcaklığı durumunun boyu, 1960–2023 kasım–şubat günlerinin en büyüğü]: ilki büyükse doğrusal işleç öğrenildiği aralığın dışındadır ve `kopru_durumu` girdiyi aralığa indirir."""
        k = list(self.boy)
        j = sum(self.boy[x] for x in k[:k.index("n_sst")])
        return [float(np.sqrt((z0[j:j + self.boy["n_sst"]] ** 2).sum())), float(self.V["deniz_enb"])]

    def _hafta2(self, hafta2: dict[str, np.ndarray]) -> np.ndarray:
        return np.concatenate([hafta2[k[2:]].ravel() @ self.V[f"yuk_{k}"] for k in self.boy if k[0] == "c"])

    def kopru_durumu(self, hafta2: dict[str, np.ndarray], z0: np.ndarray, sinirli: bool = True) -> np.ndarray:
        """hafta2 {alan: [25, 89]}: 8–14. gün ortalamasının en iyi tahmin sapması (çalışma normaline göre). Durum öğrenilen aralığa indirilir; sinirli=False yalnız karşılaştırma içindir."""
        zd, z0, n = self._hafta2(hafta2), np.asarray(z0, "f8"), list(self.boy.values())
        if sinirli:
            z0, zd = sinirla(z0, self.sinir, n)[0], sinirla(zd, self.sinir, n)[0]
        return ara_durum(self.V["G"].astype("f8"), z0[None], zd[None])[0]

    def sinir_bilgi(self, z0: np.ndarray, hafta2: dict[str, np.ndarray] | None = None, p: dict | None = None) -> list[dict]:
        """Aralık dışına çıkan girdiler: {"girdi": "bugün" | "8–14. gün" | "NAO", "blok", "boy" (ham), "kalan" (0–1, kullanılan pay)}; boş liste: hiçbirine dokunulmadı."""
        n, out = list(self.boy.values()), []
        for ad, x in (("bugün", z0), ("8–14. gün", None if hafta2 is None else self._hafta2(hafta2))):
            if x is None:
                continue
            j = 0
            for k, m, o in zip(self.boy, n, sinirla(x, self.sinir, n)[1]):
                if o < 1:
                    out.append({"girdi": ad, "blok": k, "boy": round(float(np.sqrt((x[j:j + m] ** 2).sum())), 2), "kalan": round(float(o), 3)})
                j += m
        if p is not None and (o := self._nao(p)[1]) < 1:
            out.append({"girdi": "NAO", "blok": "nao", "boy": round(float(np.abs(self.L7._vektor(p, "nao")).max()), 2), "kalan": round(o, 3)})
        return out

    def _nao(self, p: dict) -> tuple[np.ndarray, float]:
        """(öğrenilen aralığa indirilmiş NAO girdisi, kalan pay)"""
        x = self.L7._vektor(p, "nao")
        q = np.clip(x, *self.V["nao_sinir"])
        return q, 1.0 if (q == x).all() else float(np.abs(q).max() / np.abs(x).max())

    def kopru(self, z: np.ndarray, alan: str, ad: str) -> dict[str, np.ndarray]:
        """Köprünün parçaları [25, 89], toplamı köprüdür: "dolasim" (8–14. gün), "vorteks" (50 hPa, bugün), "deniz" (deniz sıcaklığı, bugün)."""
        U, out, j = ust(self.V["G"].astype("f8"), sum(u.PENCERE[ad]) / 2 - MERKEZ), {}, 0
        for k, n in self.boy.items():
            t, q = {"c": "dolasim"}.get(k[0]) or {"n_z50": "vorteks", "n_sst": "deniz"}[k], np.zeros_like(z)
            q[j:j + n] = z[j:j + n]
            out[t], j = out.get(t, 0) + ((U @ q) @ self.V[f"desen_{alan}"]).reshape(BIC), j + n
        return out

    def katsayi(self, alan: str, ad: str, N: float) -> np.ndarray:
        """[4] katsayı, N etkin üye için (1/N'de doğrusal ara değer)."""
        K = self.V["katsayi"][::-1, self.pencere.index(ad), ALAN.index(alan)]
        return np.array([np.interp(1 / N, 1 / self.V["uye_say"][::-1].astype(float), K[:, j]) for j in range(K.shape[1])])

    def yeni(self, alan: str, ad: str, duz: np.ndarray, N: float, z: np.ndarray, p: dict) -> dict:
        """duz [25, 89]: hedef haftanın yanlılığı düzeltilmiş GEFS ortalaması (üye ağırlıklarıyla), N etkin üye sayısı, z: `kopru_durumu`, p: `L7.durum` blokları.

        → {"orta", "parca": {x1, x2, dolasim, vorteks, deniz, nao}, "katsayi"}; parçaların toplamı ortadır."""
        a, n = self.katsayi(alan, ad, N), AYAR["oncu"]
        c = duz.ravel() @ self.L7.V[f"psi_{alan}"][:n].T
        x1 = (c @ self.L7.V[f"phi_{alan}"][:n]).reshape(BIC)
        nao = (self._nao(p)[0] @ self.L7.V["dog_nao"][:, u._pen[ad], ALAN.index(alan)] @ self.L7.V[f"phi_{alan}"]).reshape(BIC)
        P = {"x1": a[0] * x1, "x2": a[1] * (duz - x1)} | {k: a[2] * v for k, v in self.kopru(z, alan, ad).items()} | {"nao": a[3] * nao}
        return {"orta": sum(P.values()).astype("f4"), "parca": P, "katsayi": dict(zip(KAYNAK, (round(float(v), 3) for v in a)))}

    def yayilim(self, alan: str, ad: str) -> float:
        """Eski motorun üye sapmalarının çarpanı: yeni ortalamanın hatası / eskisinin hatası (kök), önceki sınanmış kışlardan."""
        return float(self.V["yayilim"][self.pencere.index(ad), ALAN.index(alan)])

    # benzerler
    def benzer_durumu(self, S: dict, onceki: int = 0) -> np.ndarray:
        """[40] benzer uzayındaki durum: 3 günlük ortalama, `onceki` gün önce biten."""
        j = slice(-BENZER["geri"] - onceki, -onceki or None)
        if len(S["gun"]) < BENZER["geri"] + onceki:
            raise ValueError("durum dizisi kısa")
        return np.concatenate([self._durum(k, S[k[2:]][j], np.asarray(S["gun"], "M8[D]")[j], "ben") for k in BENZER["kume"]])

    def benzer(self, S: dict, D, n: int = 30, gidis: float = BENZER["gidis"], kis_ustu: int | None = None) -> list[dict]:
        """Canlı durumun geçmiş benzerleri (`benzerler`)."""
        X, k = self.V["ben_x"].astype("f4") * self.V["ben_olcek"], BENZER["onceki"]
        return benzerler(self.benzer_durumu(S), self.benzer_durumu(S, k), X[self.V["ben_i"]], X[self.V["ben_i"] - k], D, self.V["ben_gun"].astype("M8[D]")[self.V["ben_i"]], n, gidis, kis_ustu)


def yukle(veri: Path = VERI, puan: Path = PUAN, L7: u.Ogrenilen | None = None) -> Ogrenilen:
    with np.load(veri, allow_pickle=False) as z:
        V = {k: z[k] for k in z.files}
    return Ogrenilen(V, L7 or u.yukle(), json.loads(Path(puan).read_text(encoding="utf-8")) if Path(puan).exists() else {})
