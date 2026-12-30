"""7K sistem senaryoları: soğuğun hangi bölgeye yöneldiği, yolları birbirinden ayıran atmosfer koşulları ve rüzgâra dayalı güzergâhın ne kadar güvenilir olduğu. Ağ, saat, dosya yok; kapalıdır, üretim çağırmaz. Arşivlere ve
canlı koşulara uygulayan: `araclar/yol7k.py`. Olaylar `olay7k`nindir (donmuş tanım); buradaki tanımlar ve sınırlar sonuçlar görülmeden `.cache/7k/yol_kilit.json`a yazıldı.

TANIMLAR
  yön        beş ana bölge (`YON`): Batı Avrupa, İtalya, Balkanlar, Türkiye, Kafkasya. Yalnız "asil" soğuk olayları (en az 48 saat ya da kuvvetli) sayılır
  akın       ilk soğuyan bölgeden sonraki `ZINCIR` (5) gün içinde ya da bir önceki soğuyandan en çok `ARDISIK` (3) gün sonra soğuması BAŞLAYAN bölgeler tek akındır; daha geç başlayan bölge yeni akın açar
  yük        bölgenin kendi başlangıcından sonraki `YUK_GUN` (10) günde, olay günlerinde (10 − yüzdelik)/10 toplamı: süre ile şiddet birlikte, bölgeler arasında karşılaştırılabilir
  birincil yön   akında yükü en büyük bölge (eşitlikte önce soğuyan). Bir akının tek birincil yönü vardır; ulaştığı öbür bölgeler "birlikte" yazılır
  sıra       bölgelerin soğuma sırası. "batıdan doğuya": sonra soğuyanlar daha doğuda (sıra bağıntısı > 0), "doğudan batıya": tersi, "aynı anda": hepsi bir gün içinde
  dönemin üyesi   birincil bölgesinin soğuması dönem içinde başlayan akın; bir üyede birden çoksa yükü en büyük olan. Dönem başlarken zaten sürmekte olan soğuk ayrıca sayılır ("suruyor")
  ulaşan     birincil olsun olmasın, bölgesinde dönem içinde asil soğuk başlayan üye. Bir üye birden çok bölgeye ulaşabilir: bu paylar toplanmaz
  koşullar   `KOSUL`: olaydan L gün önce BİTEN üç günün ortalamasında adlandırılmış ölçüler (L = `ONCE`). Sapmalar iki yıllık dalga + doğrusal ısınma normaline göredir
  ayırma     büzülmüş doğrusal ayırıcı (`Lda`), beş yön eşit önsel; başarı kışlar bütün hâlde dışarıda bırakılarak, dengeli doğruluk (şans %20)
  güzergâh   bölgeye varış günü ve ertesi gün, 850 hPa'da kutunun beş noktasından `GERI` saat geriye izlenen havanın geldiği dilim (`DILIM`); parçaların en az üçte ikisi aynı dilimde değilse ya da yol `EN_AZ_KM`den kısaysa "belirsiz".
             Türkiye için ayrıca kapı: varış günü ve önceki gün, dört kapının hangisinden daha çok soğuk indiği (kuzeyli rüzgâr × soğuk sapma), biri ikincinin 1,5 katı değilse "belirsiz"
  SINIR      türetilmiş rüzgârla bulunan güzergâh ancak gerçek rüzgârla bulunanla en az `UYUM` (%80), Cohen kappa ≥ `KAPPA` (0,60) ve uyumun %90 alt sınırı ≥ `UYUM_ALT` (%75) ise "türetilmiş rüzgârla eğilim" diye yazılır; tutmazsa
             "belirlenemedi". Hiçbir durumda kesin denmez. 15. günden sonrası için güzergâh, rüzgâr gerçek olsa bile, olgu olarak yazılmaz: `durum` "belirlenemedi"dir, üyelerin kendi içindeki dağılım ayrıca verilir
Üye payı olasılık değildir.
"""
from __future__ import annotations

import numpy as np

from . import fizik7g as f, olay7k as o, rejim7j as r, senaryo7j as s7
from .fizik7g import LA, LO

YON = ("batiavrupa", "italya", "balkanlar", "turkiye", "kafkasya")
AD = {k: o.BOLGE_AD[k] for k in YON}
IYI = {"batiavrupa": "Batı Avrupa'ya", "italya": "İtalya'ya", "balkanlar": "Balkanlar'a", "turkiye": "Türkiye'ye", "kafkasya": "Kafkasya'ya"}
ZINCIR, ARDISIK, YUK_GUN = 5, 3, 10
ONCE = (0, 3, 5, 7, 10)
GELISIM = tuple(range(-10, 4))                                           # bileşik gelişimin günleri, olaya göre
GERI, EN_AZ_KM = 48, 300.0
DILIM = {"batı-kuzeybatı": (240, 330), "kuzey": (330, 30), "kuzeydoğu-doğu": (30, 120), "güney": (120, 240)}
UYUM, KAPPA, UYUM_ALT = 80.0, .60, 75.0
SON_GERCEK = 15                                                          # gün: bundan sonra güzergâh olgu diye yazılmaz
EN_AZ_UYE = 5                                                            # bundan az üyenin bileşiği yorumlanmaz

# --- koşullar: ad → (tür, kutu, metin) --------------------------------------------------------------------------
KUT = {
    "z_gron": ("z500", ((60, 75), (-60, -20)), "Grönland'da 500 hPa sapması"), "z_atl": ("z500", ((45, 62.5), (-45, -15)), "Kuzey Atlantik'te 500 hPa sapması"), "z_bati": ("z500", ((45, 57.5), (-10, 10)), "Batı Avrupa'da 500 hPa sapması"),
    "z_isk": ("z500", ((57.5, 70), (5, 35)), "İskandinavya'da 500 hPa sapması"), "z_ural": ("z500", ((55, 70), (45, 75)), "Ural'da 500 hPa sapması"), "z_rus": ("z500", ((47.5, 57.5), (30, 50)), "Rusya'nın batısında 500 hPa sapması"),
    "z_ita": ("z500", ((37.5, 45), (7.5, 17.5)), "İtalya'da 500 hPa sapması"), "z_bal": ("z500", ((37.5, 47.5), (20, 27.5)), "Balkanlar'da 500 hPa sapması"), "z_tur": ("z500", ((32.5, 42.5), (30, 45)), "Türkiye'de 500 hPa sapması"),
    "z_haz": ("z500", ((37.5, 50), (47.5, 60)), "Hazar çevresinde 500 hPa sapması"),
    "p_sib": ("msl", ((40, 60), (80, 120)), "Sibirya yükseğinin gücü"), "p_isk": ("msl", ((55, 70), (10, 40)), "İskandinavya'da yer basıncı sapması"), "p_rus": ("msl", ((45, 55), (30, 50)), "Rusya'nın batısında yer basıncı sapması"),
    "p_akd": ("msl", ((35, 45), (5, 20)), "Orta Akdeniz'de yer basıncı sapması"), "p_dak": ("msl", ((32.5, 40), (25, 37.5)), "Doğu Akdeniz'de yer basıncı sapması"), "p_atl": ("msl", ((45, 62.5), (-40, -10)), "Kuzey Atlantik'te yer basıncı sapması"),
    "t_isk": ("t850", ((57.5, 70), (10, 30)), "İskandinavya'da 850 hPa sıcaklık sapması"), "t_krus": ("t850", ((57.5, 70), (35, 60)), "Rusya'nın kuzeyinde 850 hPa sıcaklık sapması"), "t_rus": ("t850", ((47.5, 57.5), (30, 50)), "Rusya'nın batısında 850 hPa sıcaklık sapması"),
    "t_orta": ("t850", ((47.5, 55), (10, 25)), "Orta Avrupa'da 850 hPa sıcaklık sapması"),
    "v_orta": ("v850", ((45, 55), (0, 25)), "Orta Avrupa'da kuzey–güney rüzgârı"), "v_dogu": ("v850", ((47.5, 60), (25, 50)), "Doğu Avrupa'da kuzey–güney rüzgârı"), "u_dogu": ("u850", ((47.5, 60), (25, 50)), "Doğu Avrupa'da batı–doğu rüzgârı"),
    "v_kar": ("v850", ((42.5, 45), (30, 37.5)), "Karadeniz'de kuzey–güney rüzgârı"),
}
ALANDAN = {"sirt_lo": "500 hPa sırtının boylamı", "sirt_la": "500 hPa sırtının enlemi", "sirt_guc": "500 hPa sırtının gücü", "sirt_egim": "sırtın eğimi (artı: kuzeydoğuya yatık)", "oluk_lo": "500 hPa oluğunun boylamı", "oluk_guc": "oluğun derinliği",
           "oluk_egim": "oluğun eğimi (artı: kuzeydoğu–güneybatı uzanım)", "blok_gron": "Grönland blokajı", "blok_isk": "İskandinavya blokajı", "blok_ural": "Ural blokajı", "jet_atl_la": "Atlantik jetinin enlemi", "jet_atl_hiz": "Atlantik jetinin hızı",
           "jet_avr_la": "Avrupa jetinin enlemi", "jet_avr_hiz": "Avrupa jetinin hızı"}
KOSUL = [*KUT, *ALANDAN]
KOSUL_AD = {k: v[2] for k, v in KUT.items()} | ALANDAN
BIRIM = {"z": "m", "p": "hPa", "t": "°C", "v": "m/s", "u": "m/s"}
KOSUL_BIRIM = {k: BIRIM[k[0]] for k in KUT} | {"sirt_lo": "°", "sirt_la": "°", "sirt_guc": "m", "sirt_egim": "°/°", "oluk_lo": "°", "oluk_guc": "m", "oluk_egim": "°/°", "blok_gron": "pay", "blok_isk": "pay", "blok_ural": "pay", "jet_atl_la": "°", "jet_atl_hiz": "m/s",
                                              "jet_avr_la": "°", "jet_avr_hiz": "m/s"}
BASINC = [k for k in KUT if KUT[k][0] == "msl"]
RUZGAR = [k for k in KUT if KUT[k][0] in ("u850", "v850")]
TEMEL = [k for k in KOSUL if k not in BASINC and k not in RUZGAR]        # yer basıncı ve rüzgâr istemeyenler
SEY_LA, SEY_LO = np.arange(2, 23, 2), np.arange(2, 87, 2)                 # seyreltilmiş ızgara (5°): bütün alanla ayırma


# --- akınlar -------------------------------------------------------------------------------------------------------

def akinlar(dizi: np.ndarray, bolge: np.ndarray, ilk: np.ndarray, son: np.ndarray, acik: np.ndarray, P: np.ndarray) -> dict[str, np.ndarray]:
    """Asil olaylar (bölge numarası `YON` sırası; dizi, gün sırası) ve soğuk yüzdeliği P [dizi, gün, 5] → akın tablosu: dizi, bas (ilk soğuyan bölgenin günü), yon (birincil), gun (onun ilk günü), acik (birincilin başı görülmedi), ilk, son [n, 5] (yoksa −1), yuk [n, 5]."""
    i = np.lexsort((bolge, ilk, dizi))
    d, b, a, s, q = (np.asarray(x)[i] for x in (dizi, bolge, ilk, son, acik))
    L, n = [], P.shape[1]
    k = 0
    while k < len(d):
        e = k
        while e < len(d) and d[e] == d[k] and (a[e] - a[k] <= ZINCIR or a[e] - a[e - 1] <= ARDISIK):
            e += 1
        y, i1, i2, ac = np.zeros(5), np.full(5, -1), np.full(5, -1), np.zeros(5, bool)
        for j in range(k, e):
            if i1[b[j]] < 0:
                i1[b[j]], ac[b[j]] = a[j], q[j]
            x = P[d[j], a[j]:min(s[j] + 1, i1[b[j]] + YUK_GUN, n), b[j]]
            y[b[j]] += np.nansum(np.clip(o.SOGUK_Y - x, 0, None)) / o.SOGUK_Y
            i2[b[j]] = max(i2[b[j]], s[j])
        v = np.flatnonzero(i1 >= 0)
        m = min(v, key=lambda c: (-round(y[c], 6), i1[c], c))
        L.append((d[k], a[k], m, i1[m], ac[m], i1, i2, y))
        k = e
    ad = ("dizi", "bas", "yon", "gun", "acik", "ilk", "son", "yuk")
    if not L:
        return {c: np.zeros((0, 5) if c in ("ilk", "son", "yuk") else 0, "f8" if c == "yuk" else bool if c == "acik" else int) for c in ad}
    return {c: np.array([x[j] for x in L]) for j, c in enumerate(ad)}


def sira_adi(ilk: np.ndarray) -> tuple[str, str]:
    """Akının [5] ilk günleri → (soğuma sırası "balkanlar>turkiye", gidiş)."""
    v = np.flatnonzero(ilk >= 0)
    v = v[np.argsort(ilk[v], kind="stable")]
    s = ">".join(YON[c] for c in v)
    if len(v) < 2:
        return s, "tek bölge"
    if np.ptp(ilk[v]) <= 1:
        return s, "aynı anda"
    c = float(((v - v.mean()) * (ilk[v] - ilk[v].mean())).sum())
    return s, "batıdan doğuya" if c > 0 else "doğudan batıya" if c < 0 else "karışık"


def donem_uyeleri(A: dict[str, np.ndarray], n: int, a, b, B: np.ndarray, O: dict | None = None) -> dict[str, np.ndarray]:
    """Akın tablosu A, dizi sayısı n, dönem a..b (gün sırası, dizi başına [n] olabilir), B [n, gün, 5] asil başlangıçlar → {"akin" [n] dönemin birincil akını (yoksa −1), "yon" [n] (yoksa −1), "gun" [n], "ulasan" [n, 5] bool, "akin_sayisi" [n]}."""
    a, b = np.broadcast_to(a, n), np.broadcast_to(b, n)
    k, say = np.full(n, -1), np.zeros(n, int)
    for j in range(len(A["dizi"])):
        d = A["dizi"][j]
        if a[d] <= A["gun"][j] <= b[d] and not A["acik"][j]:
            say[d] += 1
            if k[d] < 0 or A["yuk"][j].max() > A["yuk"][k[d]].max():
                k[d] = j
    g = np.arange(B.shape[1])
    ic = (g >= a[:, None]) & (g <= b[:, None])
    v = k >= 0
    al = lambda x: np.where(v, x[np.maximum(k, 0)], -1) if len(x) else np.full(n, -1)
    return {"akin": k, "yon": al(A["yon"]), "gun": al(A["gun"]), "ulasan": (B & ic[..., None]).any(1), "akin_sayisi": say}


def pay_hatasi(uye_yon: np.ndarray, n_uye: int) -> tuple[np.ndarray, np.ndarray]:
    """Başvuru koşularının üye yönleri [koşu, üye] → (olağan pay p [5] 0–1, koşular arası gerçek değişinti s² [5]): koşu payının değişintisinden üye örneklemesinin payı çıkarılmış."""
    q = np.stack([(uye_yon == c).mean(1) for c in range(5)], 1)
    p = q.mean(0)
    return p, np.maximum(q.var(0, ddof=1) - p * (1 - p) / n_uye, 0)


def fark_z(pay: np.ndarray, p: np.ndarray, s2: np.ndarray, N: int) -> np.ndarray:
    """Havuz payının olağandan farkı, standart hata cinsinden. Ardışık koşular tek koşu sayılır (tam bağımlı): se² = s² + p(1 − p)/N. Temkinlidir."""
    return (pay - p) / np.sqrt(np.maximum(s2 + p * (1 - p) / max(N, 1), 1e-9))


# --- koşullar -------------------------------------------------------------------------------------------------------

def _iz(q: np.ndarray, kutu, satir: tuple[float, float]) -> tuple[np.ndarray, ...]:
    """q [n, 25, 89] içinde kutudaki en büyük değer ve oradan kuzeye ve güneye satır satır (±7,5°) izlenen uç → (değer, enlem, boylam, eğim ° boylam/° enlem)."""
    n = np.arange(len(q))
    x = np.where(np.isfinite(q), q, -1e9)
    j0, j1, i0, i1 = r._S(kutu[0][1]), r._S(kutu[0][0]) + 1, r._B(kutu[1][0]), r._B(kutu[1][1]) + 1
    k = x[:, j0:j1, i0:i1].reshape(len(q), -1).argmax(1)
    J, I = j0 + k // (i1 - i0), i0 + k % (i1 - i0)
    ust, alt = r._S(satir[1]), r._S(satir[0])
    X = np.full((len(q), len(LA)), np.nan)
    X[n, J] = LO[I]
    for yon in (-1, 1):
        i = I.copy()
        for a in range(1, 5):
            j = J + yon * a
            ic = (j >= ust) & (j <= alt)
            c = np.clip(i[:, None] + np.arange(-3, 4), 0, len(LO) - 1)
            i = np.where(ic, c[n, x[n[:, None], np.clip(j, 0, len(LA) - 1)[:, None], c].argmax(1)], i)
            X[n[ic], j[ic]] = LO[i[ic]]
    v = np.isfinite(X)
    m = v.sum(1)
    y, z = np.where(v, LA, 0), np.where(v, X, 0)
    my, mz = y.sum(1) / m, z.sum(1) / m
    dy = np.where(v, LA - my[:, None], 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        e = (dy * np.where(v, X - mz[:, None], 0)).sum(1) / (dy ** 2).sum(1)
    return x[n, J, I], LA[J], LO[I], np.where(m >= 3, e, 0.0)


def kosullar(S: dict[str, np.ndarray], z: np.ndarray) -> np.ndarray:
    """S: üç gün ortalaması sapmalar {"z500", "t850", ["msl"], ["u850", "v850" mutlak]} [n, 25, 89]; z: mutlak 500 hPa [n, 25, 89] → [n, `KOSUL`]; girdisi olmayan ölçü NaN."""
    out = np.full((len(z), len(KOSUL)), np.nan, "f4")
    if not len(z):
        return out
    for k, (a, kt, _) in KUT.items():
        if a in S:
            out[:, KOSUL.index(k)] = s7.kutu(S[a], tuple(tuple(map(float, q)) for q in kt))
    h = r.duz(S["z500"], 1, 3)
    al = {}
    al["sirt_guc"], al["sirt_la"], al["sirt_lo"], al["sirt_egim"] = _iz(h, ((50, 67.5), (-60, 70)), (45, 75))
    g, _, al["oluk_lo"], al["oluk_egim"] = _iz(-h, ((35, 50), (-10, 60)), (30, 57.5))
    al["oluk_guc"] = g
    A = r.duz(S["z500"])
    c1, c2 = r.ters_akis(z, A)
    for k, C, t in (("blok_gron", c1, "gron_blok"), ("blok_isk", c2, "isk_blok"), ("blok_ural", c2, "ural_blok")):
        al[k] = r._blok(C, A, r.TUR[t][1])[0].astype("f4")
    ug = s7.jeostrofik(z)[0]
    for k, (a, b) in (("atl", (-60, 0)), ("avr", (0, 40))):
        al[f"jet_{k}_la"], al[f"jet_{k}_hiz"] = r.jet_yeri(ug[..., r._B(a):r._B(b) + 1].mean(-1), LA)
    var = np.isfinite(z).all((1, 2))
    for k, x in al.items():
        out[:, KOSUL.index(k)] = np.where(var, x, np.nan)
    return out


def seyrelt(X: np.ndarray) -> np.ndarray:
    """[..., 25, 89] → [..., 11, 43]: 3 × 3 ortalamanın 5°'lik düğümleri."""
    return sum(X[..., SEY_LA[:, None] + a, SEY_LO + b] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9


# --- ayırıcı --------------------------------------------------------------------------------------------------------

GAMMA = (.05, .2, .5, .8)


class Lda:
    """Büzülmüş doğrusal ayırıcı: standartlaştırılmış yordayıcı, ortak grup içi eş değişinti (1 − γ)S + γ·ort(köşegen)·I, eşit önsel."""

    def __init__(self, X: np.ndarray, y: np.ndarray, gama: float, n: int = 5):
        self.m, self.s = X.mean(0), np.maximum(X.std(0), 1e-6)
        Z = (X - self.m) / self.s
        M = np.stack([Z[y == c].mean(0) if (y == c).any() else np.zeros(Z.shape[1]) for c in range(n)])
        E = Z - M[y]
        S = E.T @ E / max(len(Z) - n, 1)
        S = (1 - gama) * S + gama * np.trace(S) / len(S) * np.eye(len(S))
        self.W = np.linalg.solve(S, M.T)
        self.b = -.5 * (M.T * self.W).sum(0)
        self.b[[not (y == c).any() for c in range(n)]] = -1e9

    def puan(self, X: np.ndarray) -> np.ndarray:
        return (X - self.m) / self.s @ self.W + self.b


def dengeli(y: np.ndarray, t: np.ndarray, n: int = 5) -> float:
    """Dengeli doğruluk, %: sınıf başına isabetin ortalaması (şans 100/n)."""
    return float(100 * np.mean([(t[y == c] == c).mean() for c in range(n) if (y == c).any()]))


def oruntu(g: np.ndarray, kat: int) -> np.ndarray:
    """Kışlar → kat numarası: ardışık kış öbekleri bütün hâlde aynı kattadır."""
    w = np.unique(g)
    return np.minimum(np.arange(len(w)) * kat // len(w), kat - 1)[np.searchsorted(w, g)]


def gama_sec(X: np.ndarray, y: np.ndarray, g: np.ndarray, n: int = 5, kat: int = 5) -> float:
    K, B = oruntu(g, kat), np.zeros(len(GAMMA))
    for i, a in enumerate(GAMMA):
        t = np.full(len(y), -1)
        for k in range(kat):
            m = K == k
            if m.any() and (~m).any():
                t[m] = Lda(X[~m], y[~m], a, n).puan(X[m]).argmax(1)
        B[i] = dengeli(y, t, n)
    return GAMMA[int(B.argmax())]


def capraz(X, y: np.ndarray, g: np.ndarray, n: int = 5, kat: int = 10) -> np.ndarray:
    """Kış öbekleri dışarıda bırakılarak [örnek, n] puan. X dizi ya da kat → (öğrenme, sınama) yordayıcı çifti veren işlev (temel bileşenler katın içinde öğrenilir)."""
    K, P = oruntu(g, kat), np.full((len(y), n), np.nan)
    for k in range(kat):
        m = K == k
        if not m.any():
            continue
        A, B = X(k, ~m, m) if callable(X) else (X[~m], X[m])
        P[m] = Lda(A, y[~m], gama_sec(A, y[~m], g[~m], n), n).puan(B)
    return P


def temel_bilesen(F: np.ndarray, m: np.ndarray, n: int = 20) -> tuple[np.ndarray, np.ndarray]:
    """F [örnek, nokta] (ağırlıklı) → (ortalama, [n, nokta]) yalnız m satırlarından."""
    o_ = F[m].mean(0)
    A = F[m] - o_
    w, V = np.linalg.eigh(A @ A.T) if len(A) < A.shape[1] else np.linalg.eigh(A.T @ A)
    V = V[:, ::-1][:, :n]
    if len(A) < A.shape[1]:
        V = A.T @ V
        V = V / np.linalg.norm(V, axis=0)
    return o_, V.T


def auc(x: np.ndarray, y: np.ndarray) -> float:
    """Puanın y=1'i y=0'dan ayırma alanı."""
    if not y.any() or y.all():
        return np.nan
    k = np.argsort(np.argsort(x, kind="stable"), kind="stable") + 1.0
    n1, n0 = y.sum(), (~y).sum()
    return float((k[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def kume_fark(x: np.ndarray, a: np.ndarray, b: np.ndarray, g: np.ndarray) -> tuple[float, float, float]:
    """a ile b grubunun ortalama farkı (ortak sapmaya bölünmüş), kış kümeli standart hatayla p değeri ve ham fark."""
    v = np.isfinite(x)
    a, b = a & v, b & v
    if a.sum() < 10 or b.sum() < 10:
        return np.nan, np.nan, np.nan
    ma, mb = x[a].mean(), x[b].mean()
    sd = np.sqrt((x[a].var() * a.sum() + x[b].var() * b.sum()) / (a.sum() + b.sum()))
    e = np.where(a, (x - ma) / a.sum(), np.where(b, -(x - mb) / b.sum(), 0))
    w, i = np.unique(g, return_inverse=True)
    T = np.bincount(i, np.nan_to_num(e), len(w))
    k = len(w)
    se = np.sqrt((T ** 2).sum() * k / max(k - 1, 1))
    from scipy.stats import t as st
    return float((ma - mb) / max(sd, 1e-9)), float(2 * st.sf(abs(ma - mb) / max(se, 1e-12), max(k - 1, 1))), float(ma - mb)


# --- güzergâh ---------------------------------------------------------------------------------------------------------

def noktalar(bolge: str) -> list[tuple[float, float]]:
    (a, b), (c, d) = o.BOLGE[bolge]
    y, x, h, w = (a + b) / 2, (c + d) / 2, (b - a) / 4, (d - c) / 4
    return [(y, x), (y + h, x - w), (y + h, x + w), (y - h, x - w), (y - h, x + w)]


def dilim(la0, lo0, la1, lo1) -> tuple[np.ndarray, np.ndarray]:
    """Varış noktası (la0, lo0), geldiği yer (la1, lo1) → (dilim sırası `DILIM`, uzaklık km)."""
    dy, dx = la1 - la0, (lo1 - lo0) * np.cos(np.radians((la0 + la1) / 2))
    y = np.degrees(np.arctan2(dx, dy)) % 360
    k = np.full(np.shape(y), 3)
    for i, (a, b) in enumerate(DILIM.values()):
        k = np.where((y >= a) & (y < b) if a < b else (y >= a) | (y < b), i, k)
    return k, f.KM * np.hypot(dy, dx)


def yorunge_yonu(U: np.ndarray, V: np.ndarray, uye: np.ndarray, gun: np.ndarray, bolge: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """U, V 850 hPa [üye, gün, 25, 89]; varışlar (üye, ilk soğuk gün, `YON` numarası) → (yön [n]: `DILIM` sırası, 4 belirsiz, −1 izlenemedi; parçaların 48 saat önceki ortalama yeri [n, 2])."""
    n = len(uye)
    out, yer = np.full(n, -1), np.full((n, 2), np.nan)
    for c in np.unique(bolge):
        q = np.flatnonzero(bolge == c)
        N0 = noktalar(YON[c])
        la0, lo0 = np.array(N0).T
        Q = []
        for ek in (0, 1):
            g = np.minimum(gun[q] + ek, U.shape[1] - 1)
            Q.append(f.yorunge(U, V, g, uye[q], N0, (GERI,))[:, :, 0])
        z = np.concatenate(Q, 1)                                          # [q, 10, 2]
        k, km = dilim(np.tile(la0, 2), np.tile(lo0, 2), z[..., 0], z[..., 1])
        v = np.isfinite(z).all(-1)
        say = np.stack([((k == i) & v & (km >= EN_AZ_KM)).sum(1) for i in range(4)], 1)
        m = v.sum(1)
        en = say.argmax(1)
        out[q] = np.where(m < 5, -1, np.where(say.max(1) * 3 >= 2 * m, en, 4))
        with np.errstate(invalid="ignore", divide="ignore"):
            yer[q] = np.where(v[..., None], z, 0).sum(1) / m[:, None]
    return out, yer


def kapi(S: np.ndarray, V: np.ndarray, uye: np.ndarray, gun: np.ndarray) -> np.ndarray:
    """Türkiye varışları: 850 hPa sapması S ve kuzey rüzgârı V [üye, gün, 25, 89] → `fizik7g.KAPI` sırası, 4 belirsiz, −1 veri yok."""
    X = np.stack([np.mean([np.maximum(-f.kutu(V[uye, np.maximum(gun - e, 0)], q), 0) * np.maximum(-f.kutu(S[uye, np.maximum(gun - e, 0)], q), 0) for e in (0, 1)], 0) for q in f.KAPI.values()], 1)
    v = np.isfinite(X).all(1) & (gun >= 1)
    Y = np.sort(np.nan_to_num(X), 1)
    return np.where(~v, -1, np.where((Y[:, -1] >= f.SD) & (Y[:, -1] >= 1.5 * Y[:, -2]), np.nan_to_num(X).argmax(1), 4))


def uyum(a: np.ndarray, b: np.ndarray, g: np.ndarray, tekrar: int = 1000, tohum: int = 7) -> dict:
    """İki sınıflamanın uyumu: % ve küme (kış ya da koşu) yeniden örneklemeli %90 aralığı, Cohen kappa; gerçekte belirli olan varışlarda ayrıca."""
    v = (a >= 0) & (b >= 0)
    a, b, g = a[v], b[v], g[v]
    if len(a) < 20:
        return {"n": int(len(a))}
    e = (a == b).astype(float)
    n = int(max(a.max(), b.max())) + 1
    pa, pb = np.bincount(a, minlength=n) / len(a), np.bincount(b, minlength=n) / len(b)
    c = float((pa * pb).sum())
    w, i = np.unique(g, return_inverse=True)
    T, N = np.bincount(i, e, len(w)), np.bincount(i, None, len(w))
    k = np.random.default_rng(tohum).integers(0, len(w), (tekrar, len(w)))
    h = 100 * T[k].sum(1) / N[k].sum(1)
    y = a < 4
    return {"n": int(len(a)), "kume": int(len(w)), "uyum": round(100 * float(e.mean()), 1), "aralik": [round(float(q), 1) for q in np.percentile(h, (5, 95))], "sans": round(100 * c, 1), "kappa": round((float(e.mean()) - c) / max(1 - c, 1e-9), 2),
            "belirli_n": int(y.sum()), "belirli_uyum": round(100 * float(e[y].mean()), 1) if y.any() else None, "ters": round(100 * float(((a != b) & (a < 4) & (b < 4)).mean()), 1)}


def yeter(u: dict) -> bool:
    """Önceden konan sınır."""
    return bool("uyum" in u and u["uyum"] >= UYUM and u["kappa"] >= KAPPA and u["aralik"][0] >= UYUM_ALT)


def durum(vade: int, gercek: bool, gecti: bool) -> str:
    """Güzergâhın yazılabilecek durumu. 15. günden sonrası hiçbir rüzgârla olgu değildir."""
    return "belirlenemedi" if vade > SON_GERCEK else "gerçek rüzgârla" if gercek else "türetilmiş rüzgârla eğilim" if gecti else "belirlenemedi"


def msl_z1000(z1000: np.ndarray, t1000: np.ndarray) -> np.ndarray:
    """1000 hPa yüksekliği (m) ve sıcaklığından (°C) yer basıncı, hPa (6,5 °C/km)."""
    T = t1000 + 273.15
    return 1000 * ((T + s7.GAMMA * z1000) / T) ** (s7.G0 / (s7.RD * s7.GAMMA))


# --- bileşik --------------------------------------------------------------------------------------------------------------

def hizala(X: np.ndarray, uye: np.ndarray, gun: np.ndarray, goreli=GELISIM) -> np.ndarray:
    """X [üye, gün, 25, 89] → [seçilen, göreli gün, 25, 89]; dizi dışındaki gün NaN."""
    k = gun[:, None] + np.array(goreli)
    v = (k >= 0) & (k < X.shape[1])
    Y = X[uye[:, None], np.where(v, k, 0)].astype("f4")
    Y[~v] = np.nan
    return Y


def bilesik(Y: np.ndarray, F: np.ndarray, en_az: int = EN_AZ_UYE) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Y hizalanmış sapmalar, F hizalanmış koşu içi farklar (üye − aynı koşunun aynı gündeki ortalaması) → (ortalama, fark, fark geçti mi (Benjamini–Hochberg %10, 30–80° K), üye sayısı [gün])."""
    from scipy.stats import t as st
    v = np.isfinite(Y[..., 10, 40])
    n = v.sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        o_, d = np.where(v[..., None, None], Y, 0).sum(0) / n[:, None, None], np.where(v[..., None, None], F, 0).sum(0) / n[:, None, None]
        sd = np.sqrt((np.where(v[..., None, None], F - d, 0) ** 2).sum(0) / (n[:, None, None] - 1))
        p = 2 * st.sf(np.abs(d) / (sd / np.sqrt(n[:, None, None])), np.maximum(n[:, None, None] - 1, 1))
    G = np.zeros(p.shape, bool)
    for k in range(len(n)):
        if n[k] >= en_az:
            G[k, s7.BOL] = r.bh(p[k, s7.BOL].ravel(), .1).reshape(-1, len(LO))
    return o_, d, G, n


def sogugun_izi(D: np.ndarray) -> list[dict | None]:
    """Bileşik 850 hPa sapması [gün, 25, 89] → gün gün en soğuk yerin izi: 7,5° düzgün alanda 30–75° K, 30° B – 75° D."""
    out = []
    j0, j1, i0, i1 = r._S(75), r._S(30) + 1, r._B(-30), r._B(75) + 1
    for x in D:
        q = r.duz(x, 1, 1)[j0:j1, i0:i1]
        if not np.isfinite(q).all():
            out.append(None)
            continue
        a, b = np.unravel_index(q.argmin(), q.shape)
        out.append({"la": float(LA[j0 + a]), "lo": float(LO[i0 + b]), "ad": s7.yer(LA[j0 + a], LO[i0 + b]), "sapma": round(float(q[a, b]), 1)})
    return out


def benzerlik(A: np.ndarray, B: np.ndarray) -> float:
    """İki alanın alan ağırlıklı, ortalaması çıkarılmış desen bağıntısı."""
    w = np.broadcast_to(np.cos(np.radians(LA[SEY_LA])).reshape(-1, 1), A.shape[-2:]).ravel()
    a, b = A.reshape(-1, w.size), B.reshape(-1, w.size)
    a, b = a - (a * w).sum(1, keepdims=True) / w.sum(), b - (b * w).sum(1, keepdims=True) / w.sum()
    a, b = a / np.sqrt((a ** 2 * w).sum(1, keepdims=True)), b / np.sqrt((b ** 2 * w).sum(1, keepdims=True))
    return float((a * b * w).sum(1).mean())
