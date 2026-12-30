"""7K erken sistem takibi: kayan hedef pencerelerinde aday arama, geçmiş sınamanın sayımı, sıradan model oynaklığı, koşudan koşuya aday kimliği ve yalnız eklenen defter. Ağ ve saat yok, dosya olarak yalnız verilen defter; kapalıdır, üretim çağırmaz.
Olay tanımları `olay7k`, arşivlere ve canlı koşulara uygulayan `araclar/sinama7k.py`.

BİRİMLER
  hedef d     D koşusundan sonraki d. gün, 00 UTC. Kayan pencere d−2..d+2: "olay bu beş günde BAŞLIYOR"
  puan        [koşu, 36] bir bölge için her hedefe verilen sayı; büyük olan daha çok işaret. NaN: koşu o hedefi görmüyor
  işaret      bir koşunun bir vade diliminde puanı en yüksek hedefi; aynı kışta hedefi en çok `YAKIN` gün arayla kalan işaretlerden yalnız en güçlüsü sayılır (mükerrer sayılmaz)
  yakalama    işaretin hedefi gerçek SİSTEMin ilk gününe en çok `YAKIN` gün. Sistem bir kez sayılır
  boşa çıkan  hedefin `YAKIN` gün yakınında hiçbir gerçek sistem (başı, içi, sonu) yok. İkisi de değilse "geç": sistem sürerken verilmiş işaret; ne yakalama ne boşa çıkan
  şans        aynı işaretler başka kışların gerçekleriyle eşlenir (`karistir`); takvim ve işaret sayısı aynı kalır
Üye payı olasılık değildir.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from havadrm.analysis import olay7k as o

DILIM = {"8–10": (8, 10), "11–17": (11, 17), "18–24": (18, 24), "25–31": (25, 31)}
YAKIN = 3                                                                # gün: yakalama, işaret seyreltme ve aday kimliği
KISB = 4                                                                 # asıl kıyasta kış başına işaret
KISB_EGRI = tuple(range(1, 13))
G1 = np.timedelta64(1, "D")


# --- işaretler ve sayım ---------------------------------------------------------------------------------------

def tepeler(P: np.ndarray, D: np.ndarray, dilim: tuple[int, int]) -> dict[str, np.ndarray]:
    """P [koşu, 36] → koşu başına dilimin en yüksek puanlı hedefi: kosu (sıra), vade, hedef (tarih), puan. Eşitlikte dilimin ortasına yakın olan."""
    a, b = dilim
    x = np.where(np.isfinite(P[:, a:b + 1]), P[:, a:b + 1].astype("f8"), -np.inf)
    v = np.arange(a, b + 1)
    j = (x - 1e-9 * np.abs(v - (a + b) / 2)).argmax(1)
    i = np.flatnonzero(np.isfinite(x[np.arange(len(x)), j]))
    return {"kosu": i, "vade": v[j[i]], "hedef": D[i] + v[j[i]] * G1, "puan": x[i, j[i]]}


def seyrelt(T: dict[str, np.ndarray], yakin: int = YAKIN) -> dict[str, np.ndarray]:
    """Güçlüden zayıfa; hedefi kabul edilmiş bir işarete en çok `yakin` gün olan atılır. Çıktı güçlüden zayıfa sıralıdır: ilk N satır N işaretlik listedir."""
    s = np.lexsort((T["hedef"].astype(int), -T["puan"]))
    h, al = T["hedef"].astype(int), []
    for i in s:
        if all(abs(h[i] - h[j]) > yakin for j in al):
            al.append(i)
    return {k: v[al] for k, v in T.items()}


def eslestir(h: np.ndarray, ilk: np.ndarray, son: np.ndarray, yakin: int = YAKIN) -> tuple[np.ndarray, np.ndarray]:
    """h [işaret] hedef günleri (tam sayı), sistemlerin ilk ve son günleri → (yakalar [işaret, sistem] bool, bosa [işaret] bool)."""
    a = np.abs(h[:, None] - ilk[None]) <= yakin
    ic = (h[:, None] >= ilk[None] - yakin) & (h[:, None] <= son[None] + yakin)
    return a, ~ic.any(1)


def karistir(kislar: np.ndarray, tekrar: int = 1000, tohum: int = 7) -> np.ndarray:
    """[tekrar, kış] her kışa başka bir kışın sırası (hiçbiri kendisi değil)."""
    r, n, L = np.random.default_rng(tohum), len(kislar), []
    while len(L) < tekrar:
        p = r.permutation(n)
        if (p != np.arange(n)).all():
            L.append(p)
    return np.array(L)


def kaydir(gun: np.ndarray, kis: np.ndarray, hedef_kis: np.ndarray) -> np.ndarray:
    """Tarihleri başka kışın aynı takvim gününe taşır (tam sayı gün)."""
    return gun.astype("M8[D]").astype(int) + np.rint((hedef_kis - kis) * 365.25).astype(int)


def say(I: dict[str, np.ndarray], IK: np.ndarray, S: dict[str, np.ndarray], kislar: np.ndarray, kapsam: dict | None = None, tekrar: int = 1000) -> dict:
    """I işaretler (`seyrelt`), IK kışları; S {"ilk", "son", "kis", "ic": sayıma giren sistem mi} bir bölgenin sistemleri. kapsam {kış: sıralı görülebilen hedef günleri}: hiçbir koşunun o dilimde görmediği sistem kaçmış sayılmaz.

    → {"isaret", "isabetli" (yakalayan işaret; aynı sistemi iki işaret yakalayabilir), "sistem", "yakalanan", "bosa", "gec", "kis": {kış: [işaret, sistem, yakalanan, boşa]}, "sans": {"yakalanan": [ort, %5, %95], "bosa": ort, "p"}, "hangi": yakalanan sistemlerin S sıraları}"""
    h, ilk, son = I["hedef"].astype(int), S["ilk"].astype("M8[D]").astype(int), S["son"].astype("M8[D]").astype(int)
    gor = gorulen(S, kapsam)
    a, bosa = eslestir(h, ilk, son)
    a &= (IK[:, None] == S["kis"][None])
    ya, gec = (a.any(0) & gor), ~a.any(1) & ~bosa
    K = {int(w): [int((IK == w).sum()), int((gor & (S["kis"] == w)).sum()), int((ya & (S["kis"] == w)).sum()), int((bosa & (IK == w)).sum())] for w in kislar}
    out = {"isaret": len(h), "isabetli": int(a.any(1).sum()), "sistem": int(gor.sum()), "yakalanan": int(ya.sum()), "bosa": int(bosa.sum()), "gec": int(gec.sum()), "kis": K, "hangi": np.flatnonzero(ya)}
    if tekrar and len(kislar) > 1:
        Y, B = sans(h, IK, S, gor, kislar, tekrar)
        out["sans"] = {"yakalanan": [float(Y.mean()), *np.percentile(Y, (5, 95)).tolist()], "bosa": float(B.mean()), "p": float(((Y >= ya.sum()).sum() + 1) / (len(Y) + 1))}
    return out


def gorulen(S: dict, kapsam: dict | None) -> np.ndarray:
    """Sayıma giren sistemler: kasım–mart içinde başlayan ve ilk günü bu dilimde en az bir koşunun hedefi olan."""
    g = S["ic"].copy()
    if kapsam is not None:
        ilk = S["ilk"].astype("M8[D]").astype(int)
        g &= np.array([int(x) in kapsam.get(int(w), ()) for x, w in zip(ilk, S["kis"])], bool)
    return g


def sans(h: np.ndarray, IK: np.ndarray, S: dict, gor: np.ndarray, kislar: np.ndarray, tekrar: int = 1000) -> tuple[np.ndarray, np.ndarray]:
    """Başka kışların gerçeğiyle [tekrar] yakalanan ve boşa çıkan. Kapsam dışı sistemler burada da sayılmaz."""
    P = karistir(kislar, tekrar)
    n = len(kislar)
    Y, B = np.zeros((n, n)), np.zeros((n, n))
    for i, w in enumerate(kislar):
        for j, v in enumerate(kislar):
            m = S["kis"] == v
            a, b = eslestir(h[IK == w], *(kaydir(S[k][m], np.full(m.sum(), v), np.full(m.sum(), w)) for k in ("ilk", "son")))
            Y[i, j], B[i, j] = (a.any(0) & gor[m]).sum(), b.sum()
    i = np.arange(n)
    return Y[i, P].sum(1), B[i, P].sum(1)


def kis_aralik(x: np.ndarray, tekrar: int = 4000, tohum: int = 7) -> list[float]:
    """[kış] toplamının kış öbekli %90 aralığı: [toplam, alt, üst]."""
    x = np.asarray(x, float)
    i = np.random.default_rng(tohum).integers(0, len(x), (tekrar, len(x)))
    return [float(x.sum()), *np.percentile(x[i].sum(1), (5, 95)).tolist()]


def alan(p: np.ndarray, y: np.ndarray) -> float:
    """ROC alanı (eşitlerin yarısı): 0,5 ayırt etmiyor."""
    from scipy.stats import rankdata
    m = np.isfinite(p)
    p, y = p[m], y[m].astype(bool)
    n1, n0 = y.sum(), (~y).sum()
    return float((rankdata(p)[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else np.nan


# --- birleşik puan ------------------------------------------------------------------------------------------------

def lojistik(X: np.ndarray, y: np.ndarray, ceza: float = 1.0) -> np.ndarray:
    """[n, k] ölçüler, y 0/1 → [1 + 2k]: sabit, katsayılar, ölçekler; ölçekli katsayılarda kare ceza. Ölçülerin ortalaması çıkarılmaz (sıfır "işaret yok"tur)."""
    s = np.sqrt((X ** 2).mean(0)) + 1e-9
    Z, b = np.c_[np.ones(len(X)), X / s], np.zeros(X.shape[1] + 1)
    b[0] = np.log(max(y.mean(), 1e-3) / max(1 - y.mean(), 1e-3))
    R = np.diag(np.r_[1e-6, np.full(X.shape[1], ceza)])
    for _ in range(50):
        p = 1 / (1 + np.exp(-np.clip(Z @ b, -30, 30)))
        d = np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + R, Z.T @ (y - p) - R @ b)
        b += d
        if np.abs(d).max() < 1e-7:
            break
    return np.r_[b, s]


def lojit(b: np.ndarray, X: np.ndarray) -> np.ndarray:
    k = (len(b) - 1) // 2
    return b[0] + (X / b[k + 1:]) @ b[1:k + 1]


# --- ilk işaret ve kalıcılık --------------------------------------------------------------------------------------

def _dilim(d: int) -> str | None:
    return next((k for k, (a, b) in DILIM.items() if a <= d <= b), None)


def isaret_tablosu(P: np.ndarray, D: np.ndarray, esik: dict[str, float]) -> np.ndarray:
    """[koşu, 36] bool: koşunun o dilimdeki en yüksek puanlı hedefi ve puanı eşiğin üstünde."""
    out = np.zeros(P.shape, bool)
    for k, t in esik.items():
        T = tepeler(P, D, DILIM[k])
        m = T["puan"] >= t
        out[T["kosu"][m], T["vade"][m]] = True
    return out


def ilk_isaret(P: np.ndarray, I: np.ndarray, gun: np.ndarray, ilk: int, enaz: int = 8, encok: int = 31, yakin: int = YAKIN) -> tuple[float, float, int]:
    """Bir sistem (ilk günü tam sayı) için: (kalıcı ilk işaretin vadesi, herhangi ilk işaretin vadesi, gören koşu sayısı). gun: koşu günleri (artan, tam sayı, aynı kış).

    Kalıcı: ondan sonraki koşuların hiçbirinde sistemin günlerindeki (±`yakin`) en yüksek puan sıfıra (olağana) inmez. İşaret yoksa NaN."""
    L = ilk - gun
    kal = her = np.nan
    acik, n = True, 0
    for i in np.flatnonzero((L >= enaz) & (L <= encok))[::-1]:           # sisteme en yakın koşudan geriye
        s = slice(max(L[i] - yakin, 0), L[i] + yakin + 1)
        if not np.isfinite(P[i, s]).any():
            continue
        n += 1
        if I[i, s].any():
            her = float(L[i])
            if acik:
                kal = her
        if np.nanmax(P[i, s]) <= 0:
            acik = False
    return kal, her, n


def ilk_isaretler(P: np.ndarray, I: np.ndarray, D: np.ndarray, K: np.ndarray, S: dict, kislar: np.ndarray, **ek) -> np.ndarray:
    """[kış w (tahmin), kış v (gerçek)] nesne dizisi: v'nin sayıma giren sistemleri w'nin takvimine taşınmış, her biri (kalıcı, herhangi, gören). Köşegen gerçek eşleşmedir; öbürleri şans."""
    n, g = len(kislar), D.astype(int)
    out = np.empty((n, n), object)
    for i, w in enumerate(kislar):
        m = K == w
        for j, v in enumerate(kislar):
            s = (S["kis"] == v) & S["ic"]
            h = kaydir(S["ilk"][s], np.full(s.sum(), v), np.full(s.sum(), w))
            out[i, j] = np.array([ilk_isaret(P[m], I[m], g[m], x, **ek) for x in h], float).reshape(-1, 3)
    return out


def ardisik(P: np.ndarray, I: np.ndarray, D: np.ndarray, K: np.ndarray, esik: dict[str, float], dilim: tuple[int, int], enb: int = 7, yakin: int = YAKIN) -> dict[str, np.ndarray]:
    """Dilimdeki her işaret için aynı günlere art arda kaç koşunun eşik üstü puan verdiği (kendisi dahil): hedef, kis, sayi, puan."""
    d, e = D.astype(int), np.full(P.shape[1], np.inf)
    for k, t in esik.items():
        e[DILIM[k][0]:DILIM[k][1] + 1] = t
    var, R = P >= e, []
    for i, v in zip(*np.nonzero(I)):
        if not dilim[0] <= v <= dilim[1]:
            continue
        n, q = 1, i
        while q > 0 and K[q - 1] == K[i] and d[q] - d[q - 1] <= enb:
            q -= 1
            L = v + d[i] - d[q]
            if L - yakin > 31 or not var[q, max(L - yakin, 0):L + yakin + 1].any():
                break
            n += 1
        R.append((d[i] + v, K[i], n, P[i, v]))
    R = np.array(R, float).reshape(-1, 4)
    return {"hedef": R[:, 0].astype(int), "kis": R[:, 1].astype(int), "sayi": R[:, 2].astype(int), "puan": R[:, 3]}


# --- sıradan model oynaklığı ----------------------------------------------------------------------------------------
# Eşik modeli: koşunun ortak durumu z_k, üyenin gizli değeri sqrt(ic)·z_k + sqrt(1−ic)·e; olay, gizli değer olağan sıklığın eşiğini aşınca olur. ic: aynı koşunun iki üyesinin gizli bağıntısı, r(g): aynı tarihe bakan g gün
# arayla iki koşunun z bağıntısı. İkisi de olayların KENDİSİNDEN, iki üyenin birlikte olay gösterme sıklığından ölçülür.

def cift_bul(ortak: float, p: np.ndarray, q: np.ndarray, w: np.ndarray) -> float:
    """Gizli bağıntı: Σw·P(iki olay) = Σw·ortak. p, q iki yanın olağan sıklıkları."""
    from scipy.optimize import brentq
    from scipy.stats import norm
    a, b = norm.ppf(np.clip(p, 1e-4, .5)), norm.ppf(np.clip(q, 1e-4, .5))
    x, g = np.polynomial.hermite_e.hermegauss(40)
    g = g / g.sum()
    def f(r):
        s, o_ = np.sqrt(abs(r)), np.sqrt(max(1 - abs(r), 1e-9))
        return float((w[:, None] * norm.cdf((a[:, None] - s * x) / o_) * norm.cdf((b[:, None] - s * x) / o_) * g).sum() / w.sum() - ortak)
    return 0.0 if f(0.0) >= 0 else brentq(f, 0, .98) if f(.98) > 0 else .98


def oynaklik_olc(K: np.ndarray, n: np.ndarray, p: np.ndarray, D: np.ndarray, vade: tuple[int, int], araliklar=((3, 4), (7, 7))) -> dict:
    """K, n, p [seri, koşu, 36]: olay gösteren üye, bakılan üye, olağan sıklık (0–1); seri: bölgeler. → {"ic", "n", "r": {gün arası: bağıntı}, "cift": {..: çift sayısı}}"""
    s = slice(vade[0], vade[1] + 1)
    k, m, o_ = K[:, :, s].ravel().astype(float), n[:, :, s].ravel().astype(float), p[:, :, s].ravel()
    v = (m >= 2) & np.isfinite(o_) & (o_ > .005)
    w = m[v] * (m[v] - 1)
    # olağan sıklık örneklemin kendi ortalamasına ölçeklenir: ortalama farkı bağıntı sanılmasın
    c = (k[v].sum() / m[v].sum()) / (o_[v] * m[v]).sum() * m[v].sum()
    ic = cift_bul((k[v] * (k[v] - 1)).sum() / w.sum(), c * o_[v], c * o_[v], w)
    out, d = {"ic": round(ic, 3), "n": int(v.sum()), "r": {}, "cift": {}}, D.astype(int)
    for a, b in araliklar:
        A, B, P, Q = [], [], [], []
        for i in range(1, len(d)):
            for j in range(i - 1, -1, -1):
                g = d[i] - d[j]
                if g > b:
                    break
                if g >= a:
                    e1 = min(vade[1], K.shape[2] - 1 - g)
                    t = np.arange(vade[0], e1 + 1)
                    q = (n[:, i, t] >= 2) & (n[:, j, t + g] >= 2) & np.isfinite(p[:, i, t]) & np.isfinite(p[:, j, t + g])
                    A.append((K[:, i, t] / np.maximum(n[:, i, t], 1))[q]), B.append((K[:, j, t + g] / np.maximum(n[:, j, t + g], 1))[q]), P.append(p[:, i, t][q]), Q.append(p[:, j, t + g][q])
        if not A:
            continue
        A, B, P, Q = (np.concatenate(x) for x in (A, B, P, Q))
        r = cift_bul(float((A * B).mean()), np.clip(P * A.mean() / P.mean(), 1e-4, .5), np.clip(Q * B.mean() / Q.mean(), 1e-4, .5), np.ones(len(A)))
        out["r"][f"{(a + b) / 2:g}"], out["cift"][f"{(a + b) / 2:g}"] = round(min(r / max(ic, 1e-3), 1.0), 3), len(A)
    return out


def bagi(gecikme: np.ndarray, r7: float, us: float) -> np.ndarray:
    """[koşu, koşu] ortak durumların bağıntısı: 1 − (1 − r7)·(gün arası / 7)^us"""
    g = np.abs(np.subtract.outer(gecikme, gecikme)).astype(float)
    return np.clip(1 - (1 - r7) * (g / 7) ** us, 0, 1)


def siradan(n: np.ndarray, p0: np.ndarray, gecikme: np.ndarray, ic: float, r7: float, us: float, tekrar: int = 20000, tohum: int = 7) -> np.ndarray:
    """Sıradan günlerde birleşik üye payının dağılımı, sıralı [tekrar]. n, p0, gecikme [koşu]."""
    from scipy.stats import norm
    n, p0 = np.asarray(n, int), np.clip(np.asarray(p0, float), 1e-6, .999)
    q, v = np.linalg.eigh(bagi(np.asarray(gecikme, float), r7, us))
    r = np.random.default_rng(tohum)
    z = r.standard_normal((tekrar, len(n))) @ (v * np.sqrt(np.maximum(q, 0))).T
    return np.sort(r.binomial(n, norm.cdf((norm.ppf(p0) - np.sqrt(ic) * z) / np.sqrt(1 - ic))).sum(1) / n.sum())


def ust_p(S: np.ndarray, pay: float) -> float:
    """Sıradan payın buna eşit ya da büyük olma sıklığı; hiçbir zaman 0 değil."""
    return float((len(S) - np.searchsorted(S, pay - 1e-9) + 1) / (len(S) + 1))


def esdeger(S: np.ndarray) -> float:
    """Aynı oynaklığı verecek bağımsız üye sayısı."""
    return float(S.mean() * (1 - S.mean()) / max(S.var(), 1e-9))


# --- bir koşunun olayları (o gün bilinen son vadeye kadar) ----------------------------------------------------------------

def uye_olaylari(p: np.ndarray, s: np.ndarray, son: int) -> dict[str, np.ndarray]:
    """p soğuk yüzdeliği, s sapma [üye, 36] (bir bölge; eksik NaN), son: bilinen son vade. Olaylar `olay7k` tanımıyla, yalnız bilinen günlerden: uye, ilk, uzun, yuzde, siddet, asil, kuvvetli."""
    p, s = p[:, :son + 1], s[:, :son + 1]
    Q = o.parcala(p <= o.SOGUK_Y, ~np.isfinite(p))
    m = len(Q["dizi"])
    y, c = np.full(m, np.inf), np.full(m, np.inf)
    np.minimum.at(y, Q["no"], p[Q["d"], Q["t"]])
    np.minimum.at(c, Q["no"], s[Q["d"], Q["t"]])
    k = y <= o.KUVVETLI_Y
    q = {"uye": Q["dizi"], "ilk": Q["ilk"], "uzun": Q["uzun"], "yuzde": y, "siddet": c, "asil": (Q["uzun"] >= 2) | k, "kuvvetli": k}
    return {a: v[~Q["acik_bas"]] for a, v in q.items()}


def bakilan(p: np.ndarray, son: int, yari: int = o.YARI_PENCERE) -> np.ndarray:
    """[36] hedef penceresini gören üye sayısı. Son günde başlayan olayın süresi bilinemez: pencerenin son günü en çok son − 1."""
    v = np.isfinite(p)
    v[:, son + 1:] = False
    g = v & np.concatenate([np.zeros_like(v[:, :1]), v[:, :-1]], 1) & np.concatenate([v[:, 1:], np.zeros_like(v[:, :1])], 1)
    n = np.zeros(p.shape[1], int)
    w = np.lib.stride_tricks.sliding_window_view(g, 2 * yari + 1, axis=1).all(-1)
    n[yari:p.shape[1] - yari] = w.sum(0)
    return n


def hedefte_uye(O: dict, sinif: str, n: int, yari: int = o.YARI_PENCERE) -> np.ndarray:
    """[36] olayı o pencerede başlayan ayrı üye sayısı."""
    m = O[sinif]
    B = np.zeros((int(O["uye"].max(initial=-1)) + 1, n + 2 * yari), bool)
    B[O["uye"][m], O["ilk"][m] + yari] = True
    return np.lib.stride_tricks.sliding_window_view(B, 2 * yari + 1, axis=1).any(-1).sum(0)


# --- adaylar -----------------------------------------------------------------------------------------------------------

P_ADAY = .05
ARA = 5                                                                  # aynı koşu gününde iki adayın hedefi bundan yakın olamaz (pencere boyu)
KISA = {"batiavrupa": "ba", "italya": "it", "balkanlar": "bk", "turkiye": "tr", "kafkasya": "kf"}


def adaylar(Z: list[dict], ilk_vade: int = 8) -> list[dict]:
    """Bir bölgenin hedef satırlarından (tarih, vade, pay, olagan, p, kuvvetli, kuvvetli_olagan, uye …) aday tepeleri. "ayrik": p < `P_ADAY`; "zayif": payı olağandan çok, kuvvetli soğuk gösteren en az iki üye ve kuvvetli payı da
    olağandan çok, ama sıradan oynaklıktan ayrılmıyor. Önce ayrıklar; aralarında en az `ARA` + 1 gün."""
    al = []
    for ayrik in (True, False):
        L = [z for z in Z if z["pay"] is not None and z["vade"] >= ilk_vade and z["pay"] > z["olagan"] and (z["p"] < P_ADAY) == ayrik and (ayrik or z["kuvvetli"] >= 2 and z["kuvvetli_pay"] > z["kuvvetli_olagan"])]
        for z in sorted(L, key=lambda z: (z["p"], -(z["pay"] - z["olagan"]))):
            if all(abs(z["gun"] - q["gun"]) > ARA for q in al) and (ayrik or all(z["pay"] >= q["pay"] for q in L if abs(q["gun"] - z["gun"]) <= 2)):
                al.append(z | {"sinif": "ayrik" if ayrik else "zayif"})
    return al


def durum(z: dict | None) -> str:
    """Bir günde adayın hali: "var" sıradan oynaklığın üstünde, "zayıf" olağandan çok, "yok" değil, "yetişmiyor" gören koşu yok."""
    return "yetişmiyor" if z is None or z["pay"] is None else "var" if z["p"] < P_ADAY else "zayıf" if z["pay"] > z["olagan"] else "yok"


def izle(acik: dict[str, dict], bolge: str, Z: list[dict], bilgi: int, tarih) -> list[dict]:
    """O günün satırları. acik: süren adaylar {kimlik: {"gun": son hedef merkezi (tam sayı), "ilk": ilk görülme}} yerinde güncellenir. Kimlik: aynı bölge, hedef merkezi son merkezden en çok `YAKIN` gün; bir tepe tek kimliğe, en yakına.

    Bugün tepesi olmayan adayın satırı eski merkezin ±`YAKIN` günündeki en yüksek payla yazılır ("olculen": o gün; vade de onundur): kaybolduğu da kayda geçer."""
    T, R = adaylar(Z), []
    cift = sorted((abs(z["gun"] - a["gun"]), k, i) for i, z in enumerate(T) for k, a in acik.items() if a["bolge"] == bolge and abs(z["gun"] - a["gun"]) <= YAKIN)
    kim, dolu = {}, set()
    for _, k, i in cift:
        if k not in dolu and i not in kim:
            kim[i] = k
            dolu.add(k)
    for i, z in enumerate(T):
        k = kim.get(i)
        if k is None:
            g = str(tarih(z["gun"]))
            k = next(q for h in "abcdefgh" if (q := f"{KISA[bolge]}-{g[8:10]}{g[5:7]}{h}") not in acik)
            acik[k] = {"bolge": bolge, "ilk": bilgi}
        acik[k]["gun"] = z["gun"]
        R.append({"kimlik": k, "yeni": acik[k]["ilk"] == bilgi, "ilk_gorulme": str(tarih(acik[k]["ilk"])), "durum": durum(z)} | z)
    for k, a in acik.items():
        if a["bolge"] == bolge and k not in dolu and a["ilk"] != bilgi and a["gun"] > bilgi:
            baska = [q["gun"] for j, q in acik.items() if j != k and q["bolge"] == bolge]
            L = [z for z in Z if z["pay"] is not None and abs(z["gun"] - a["gun"]) <= YAKIN and all(abs(z["gun"] - a["gun"]) <= abs(z["gun"] - g) for g in baska)]      # komşu adayın günleri bu adaya yazılmaz
            z = max(L, key=lambda z: (z["pay"] - z["olagan"], -abs(z["gun"] - a["gun"]))) if L else {"gun": a["gun"], "vade": a["gun"] - bilgi, "pay": None}
            R.append({"kimlik": k, "yeni": False, "ilk_gorulme": str(tarih(a["ilk"])), "durum": durum(z), "sinif": "tepe yok", "olculen": str(tarih(z["gun"]))} | z | {"gun": a["gun"]})
    return R


def duzey(vade_gecti: bool, kaynak: list[str], kosu_sayisi: int, ayrik: bool, guvenilir: bool = False) -> str:
    """Sözleşme sırası: tek kurum, tek koşu ya da geçmiş sınamayı geçmemiş ölçü sessizdir. IFS ve AIFS tek kurumdur."""
    kurum = {"ecmwf" if k in ("ifs", "aifs") else k for k in kaynak}
    if not vade_gecti or not ayrik or len(kurum) < 2 or kosu_sayisi < 2:
        return "sessiz"
    return "guvenilir" if guvenilir else "ayrisan"


# --- defter: yalnız eklenir ---------------------------------------------------------------------------------------------

def _oz(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def defter_oku(yol: Path) -> list[dict]:
    """Satırlar; zincir bozuksa (bir satır sonradan değişmişse) hata."""
    if not Path(yol).exists():
        return []
    out, on = [], ""
    for s in Path(yol).read_text(encoding="utf-8").splitlines():
        q = json.loads(s)
        if q["onceki"] != on:
            raise ValueError(f"defter bozulmuş: {len(out) + 1}. satır")
        on = _oz(s)
        out.append(q)
    return out


def defter_ekle(yol: Path, R: list[dict]) -> int:
    """Yeni günün satırlarını ekler; var olan bir güne ya da ondan eskiye satır eklenmez. → eklenen satır sayısı"""
    L = defter_oku(yol)
    if not R:
        return 0
    if len({r["bilgi"] for r in R}) != 1:
        raise ValueError("bir çağrıda tek gün eklenir")
    if L and R[0]["bilgi"] <= L[-1]["bilgi"]:
        raise ValueError(f"{R[0]['bilgi']} kapanmış: defterin son günü {L[-1]['bilgi']}")
    on = _oz(json.dumps(L[-1], ensure_ascii=False)) if L else ""
    with open(yol, "a", encoding="utf-8") as h:
        for r in R:
            s = json.dumps(r | {"onceki": on}, ensure_ascii=False)
            h.write(s + "\n")
            on = _oz(s)
    return len(R)
