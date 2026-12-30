"""7J yeni motorunun öğrenmesi, geliştirme denemeleri, dondurulması ve kilitli sınaması; canlı günler için eski ve yeni tahmin. Ağ yok; `.cache/7i_ufuk`, `.cache/7g`, `.cache/7j` okunur. Motor: `havadrm/analysis/ufuk7j.py`.

    python -m araclar.sinama7j gelistir    yalnız 2007–2013 kışları: aday aileleri, endeks × rejim sınaması, benzerlerin becerisi → `.cache/7j/gelistirme.json`
    python -m araclar.sinama7j kilitle     donmuş ayar, zaman ve kod özeti → `.cache/7j/kilit.json` (varsa üzerine yazmaz)
    python -m araclar.sinama7j kilitli     2014–2020 kışları BİR KEZ, `denetim7j.degerlendir` ile → `.cache/7j/kilitli.json`
    python -m araclar.sinama7j duzelt      aynı donmuş aday, giderilmiş NAO sızıntısı ve tam aralıkla (`DUZELTME`) → `.cache/7j/kilitli_duzeltme.json`; ilk koşu silinmez
    python -m araclar.sinama7j ekler       kilitliden sonra: ECMWF yeniden tahminleri, köprüye ECMWF'nin ikinci haftası, gerçek zamanlı GEFS ve ECMWF arşivleri → `.cache/7k/ekler_7k.json` (karar vermez; 7J'nin kaydı `.cache/7j/ekler.json`)
    python -m araclar.sinama7j duzelt7k    aynı donmuş aday, öğrenilen aralığın dışına çıkan girdiler aralığa indirilerek (`DUZELTME_7K`) → `.cache/7k/{kilitli,duzeltme}_7k.json`; önceki sonuçlar durur, kural yalnız kapatabilir
    python -m araclar.sinama7j ogren       bütün kışlarla son katsayılar → `havadrm/data/ufuk7j.npz`, `havadrm/analysis/ufuk7j.json`
    python -m araclar.sinama7j canli [GÜN ...]   özet; `.cache/7j/benzer_GÜN.json`

SIZINTI  sınanan kış w için her şey (normaller, kayma, bileşenler, geçiş işleci, birleştirme katsayıları, yayılım çarpanı) yalnız w'den önceki kışlardan. 2014 ve sonrasının koşuları `kilit.json` olmadan yüklenmez bile (`kosular`).

CANLI (sonraki adımlar buradan okur)
  C = Canli(gun)                       günü tanımlı (`sabah35.gun`) her gün; araştırma günleri 2026-12-29, 2026-12-27, 2026-11-26
  C.tahmin(ad, alan)                   ad: `ufuk7i.PENCERE` adı ("s17"), alan: "z500" | "t850" | "msl" → {"eski", "aday", "yeni" [25, 89] GÖSTERİLEN sapma (1991–2020'ye göre), "acik": bool, "sd_eski", "sd_yeni",
                                       "parca": {ham, kayma, sonum, endeks, motor, iklim} toplamı "yeni"ye, "parca_aday" (motor = aday − eski) toplamı "aday"a eşit,
                                       "ic": adayın kendi iç parçaları {x1, x2, dolasim, vorteks, deniz, nao, iklim}, toplamı "aday"a eşit; "katsayi", "N"}. s8–s11, o11, g*: yeni = eski, "aday" None
  C.uyeler(ad, alan, hangi="yeni")     (üyeler [üye, 25, 89] gösterilen sapma, ağırlık [üye]); hangi: "eski" | "aday" | "yeni"
  C.ayrisma(ad, alan)                  sözleşmedeki `motor.ayrisma` satırları (İstanbul, Avrupa–Türkiye, harita)
  C.sinir                              öğrenilen aralığın dışına çıkıp aralığa indirilen girdiler (`ufuk7j.Ogrenilen.sinir_bilgi`); boşsa yok. C.kosu_uye(ad, alan): havuzun etkin üye sayıları
  benzer_tablo(gun, n=10)              sözleşmedeki `benzer`: liste, dönem özeti, beceri
"""
from __future__ import annotations

import hashlib
import inspect
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from araclar import denetim7j as dj, sinama7i as s7
from havadrm.analysis import durum7i as d7, fizik7g as f, ufuk7i as u, ufuk7j as y

KOK = Path(__file__).resolve().parents[1]
OZ, OZ7K = KOK / ".cache/7j", KOK / ".cache/7k"
ALAN, PEN = u.ALAN, list(y.PEN)
GEL, KIL = dj.GELISTIRME, dj.KILITLI
SINAMA = ("s15", "h3", "s17", "h4", "s24", "h5")                         # karar pencereleri
TAKVIM = ("s12", "s19", "s26")                                            # canlı günlerin takvim haftaları; onlar da kendi sayılarıyla karara bağlanır
_J = [s7.PEN.index(p) for p in PEN]
KOMSU = s7.KOMSU[np.ix_(_J, _J)]
G1 = np.timedelta64(1, "D")
SINIRLI = True                                                           # öğrenilen aralık dışındaki girdiler aralığa indirilir (`DUZELTME_7K`)
KAY = ("p", "x1", "x2", "kopru", "nao")                                 # p: eski motorun sönümlü GEFS'i; x1, x2: sönümsüz, ilk 25 bileşen ve kalanı


# --- ERA5 günleri -------------------------------------------------------------------------------------------------

def gunler(A: dict, adim: int = 3, ilk: str = "10-25", son: str = "02-28", yalniz=None, geri: int = 30, ileri: int = 38) -> np.ndarray:
    """A'nın gün ekseninde sıralar: öncesi ve sonrası aynı kışın içinde kalan günler."""
    g, K, I = A["gun"], A["kis"], []
    for s in np.unique(K):
        j = np.nonzero(K == s)[0]
        a = np.datetime64(f"{s - 1}-{ilk}")
        for x in j if yalniz is None else j[np.isin(g[j], yalniz)]:
            d = (g[x] - a).astype(int)
            if x - geri >= j[0] and x + ileri <= j[-1] and (yalniz is not None or d >= 0 and d % adim == 0 and g[x] <= np.datetime64(f"{s}-{son}")):
                I.append(x)
    return np.array(I, int)


class Gunler:
    """Seçilmiş günlerin durumu: D(ad, kay) = A[ad]'ın [ara[0]+kay, ara[1]+kay) günlerindeki ortalaması."""

    def __init__(self, A: dict, I: np.ndarray, ara: tuple[int, int]):
        self.A, self.I, self.K, self.ara, self._c = A, I, A["kis"][I], ara, {}

    def __call__(self, ad: str, kay: int = 0) -> np.ndarray:
        if (ad, kay) not in self._c:
            j = self.I[:, None] + np.arange(self.ara[0] + kay, self.ara[1] + kay)
            self._c[ad, kay] = np.nan_to_num(self.A[ad][j].mean(1).reshape(len(self.I), -1))
        return self._c[ad, kay]


def era(son: int) -> dict:
    """1960..son kışlarının ERA5 sapmaları (her kışın normali önceki 20 kıştan)."""
    E = s7.era_oku()
    m = E["kis"] <= son
    return s7.sapmalar({k: v[m] for k, v in E.items()})


class Islec:
    """Bir sınama kışının köprüsü: yükler, haftalık geçiş, alan desenleri; yalnız kis < w günlerinden."""

    def __init__(self, T: Gunler, w: int, kume: dict = y.AYAR["kume"], sirt: float = y.AYAR["sirt"]):
        tr = T.K < w
        self.yuk = {k: y.yuk(T(k)[tr], n) for k, n in kume.items()}
        self.nd = sum(n for k, n in kume.items() if k[0] == "c")
        x0, x7 = (np.concatenate([T(k, g)[tr] @ v for k, v in self.yuk.items()], 1).astype("f8") for g in (0, y.AYAR["adim"]))
        self.G, self.boy = y.gecis(x0, x7, sirt), list(kume.values())
        self.sinir = y.sinir_ogren(x0, self.boy)                          # yalnız w'den önceki kışların gördüğü aralık
        self.M = {a: y.desen(x0, T(f"c_{a}")[tr], sirt) for a in ALAN}

    def bugun(self, B: Gunler, te) -> np.ndarray:
        return np.concatenate([B(k, -y.YAVAS.get(k, 0))[te] @ v for k, v in self.yuk.items()], 1)

    def dolasim(self, p: dict[str, np.ndarray]) -> np.ndarray:
        """{alan: [.., r]} 8–14. gün → [.., nd]"""
        return np.concatenate([p[k[2:]] @ v for k, v in self.yuk.items() if k[0] == "c"], -1)

    def sinirla(self, z: np.ndarray) -> np.ndarray:
        """Durum (bütün bloklar ya da yalnız dolaşım) öğrenilen aralıkta; `SINIRLI` kapalıysa aynen (yalnız eski sayıların yeniden üretimi)."""
        return y.sinirla(z, self.sinir, self.boy)[0] if SINIRLI else z

    def kopru(self, z: np.ndarray, alanlar) -> dict[str, np.ndarray]:
        """[n, m] 11. gün durumu → {alan: [n, pencere, r]}; 11. günden önce ortalanan pencere 0."""
        out = {a: np.zeros((len(z), len(PEN), s7.R), "f4") for a in alanlar}
        for i, p in enumerate(PEN):
            if sum(u.PENCERE[p]) / 2 >= y.MERKEZ:
                q = y.tasi(self.G, z, p)
                for a in alanlar:
                    out[a][:, i] = q @ self.M[a]
        return out


# --- koşular ve kaynaklar --------------------------------------------------------------------------------------------

def hedef_tabani(kislar) -> dict[int, np.ndarray]:
    import pickle
    return {int(w): pickle.loads((s7.OZ / "durum" / f"{int(w)}.pkl").read_bytes())["V"] for w in kislar}


def _e00(son: int) -> tuple[dict, dict]:
    E = dict(np.load(s7.OZ / "e00.npz"))
    m = u.kis(E["gun"]) <= son
    E = {k: v[m] for k, v in E.items()}
    return E, {a: s7.onceki_normal(E[a], E["gun"], u.kis(E["gun"])) for a in ALAN}


def kosular(tur: str, son: int, egitim: dict | None = None) -> dict:
    """Bir tahmin arşivinin son'a kadarki kışları ve eski zincirin ara ürünleri. son > 2013 kilit ister.

    → {"D", "K", "n", "H", "O", "V", "tur"}; O[alan]: "x" düzeltilmiş, "p" sönümlü, "y" gerçek [koşu, s7.PEN, r] (o kışın hedef bileşenlerinde)"""
    dj.kilit_denetle(range(1960, son + 1), {"is": "kosular", "tur": tur})
    E0, N0 = _e00(son)
    F = s7.tahmin_oku(tur)
    m = u.kis(F["D"]) <= son
    H = s7.hizala({"D": F["D"][m], "X": {a: x[m] for a, x in F["X"].items()}}, E0, N0)
    V = hedef_tabani(np.unique(H["kis"]))
    O = s7.dinamik(H, V, egitim["H"] if egitim else None, ham=True)
    return {"D": H["D"], "K": H["kis"], "n": next(iter(H["A"].values())).shape[1], "H": H, "O": O, "V": V, "tur": tur, "E0": E0, "N0": N0}


def _dog(w: int, blok: str) -> tuple[np.ndarray, np.ndarray]:
    import pickle
    r = pickle.loads((s7.OZ / "durum" / f"{int(w)}.pkl").read_bytes())
    if blok != "nao":
        return r["D"], r["dog"][f"yalniz_{blok}"]
    X = dj.nao_kaynagi(r)                                                 # NAO canlıdaki gibi D−2'ye kadar (`DUZELTME`)
    return r["D"], X * nao_payi(r["D"], int(w))[:, None, None, None] if SINIRLI else X


def _nao_ort(D: np.ndarray) -> np.ndarray:
    """NAO'nun D−7..D−2 ortalaması (sapma)"""
    g, x = dj._nao_sapma()
    with np.errstate(invalid="ignore"):
        return np.nanmean(x[np.searchsorted(g, np.asarray(D, "M8[D]"))[:, None] + np.arange(-7, -1)], 1)


def nao_siniri(w: int) -> tuple[float, float]:
    """w'den önceki kışların 25 ekim – 28 şubat günlerinde NAO girdisinin en küçüğü ve en büyüğü."""
    q = _nao_ort(np.concatenate([np.arange(np.datetime64(f"{k - 1}-10-25"), np.datetime64(f"{k}-03-01")) for k in range(1960, int(w))]))
    return float(np.nanmin(q)), float(np.nanmax(q))


def nao_payi(D: np.ndarray, w: int) -> np.ndarray:
    """[koşu] NAO kaynağının çarpanı: girdi öğrenilen aralıktaysa 1, değilse aralığın kenarı / girdi (kaynak girdide doğrusaldır)."""
    q = np.nan_to_num(_nao_ort(D))
    return np.where(q == 0, 1, np.clip(q, *nao_siniri(w)) / np.where(q == 0, 1, q)).astype("f4")


def kaynaklar(R: dict, A: dict, N: int | None = None, gurultu: bool = False, hafta2=None, islec: dict | None = None, kume: dict | None = None) -> dict:
    """Kaynaklar (`KAY` sırasında), sabit tabanda: {"S"[alan] [koşu, pencere, 5, r], "Y"[alan] [koşu, pencere, r], "K", "D", "m" (H satırları), "C"[alan] [koşu, pencere, 5, 5] üye gürültüsü (istenirse)}.

    N: sönüm kaç üyeli ortalamaya göre (yoksa arşivinki). hafta2(R, w, te) {alan: [koşu, r]} verilirse köprünün girdisi odur."""
    O, K, n = R["O"], R["K"], R["n"]
    al = list(O)
    m = np.all([O[a]["m"] for a in al], 0)
    kume = kume or {k: v for k, v in y.AYAR["kume"].items() if k[0] == "n" or k[2:] in al}
    T, B = Gunler(A, gunler(A), (-7, 0)), Gunler(A, np.searchsorted(A["gun"], R["D"]), (-y.AYAR["geri"], 0))
    if not (A["gun"][B.I] == R["D"]).all():
        raise ValueError("koşu günü ERA5 durumunda yok")
    islec = {} if islec is None else islec
    S = {a: np.zeros((len(K), len(PEN), len(KAY), s7.R), "f4") for a in al}
    Y = {a: np.zeros((len(K), len(PEN), s7.R), "f4") for a in al}
    C = {a: np.zeros((len(K), len(PEN), len(KAY), len(KAY))) for a in al}
    j2, r1 = s7.PEN.index(y.AYAR["kaynak"]), slice(*(q - 1 if i == 0 else q for i, q in enumerate(u.PENCERE[y.AYAR["kaynak"]])))
    for w in np.unique(K[m]):
        te = np.nonzero((K == w) & m)[0]
        q = islec.setdefault(int(w), Islec(T, int(w), kume))
        V = {a: O[a]["V"][int(w)] for a in al}
        P1 = {a: V[a][:y.AYAR["oncu"]].T @ V[a][:y.AYAR["oncu"]] for a in al}
        s2 = {}
        for a in al:
            k = O[a]["kat"][int(w)]
            s2[a] = u.sonum(k["C"], k["V"], k["S2"], k["uye"], N or n, k["ceza"][:, None])
        sn = lambda a, x: ((x @ V[a].T) * s2[a][j2]) @ V[a]
        h2 = {a: sn(a, O[a]["x"][te, j2] @ V[a]) for a in al}
        if hafta2:
            h2 = hafta2(R, int(w), te, h2)
        z = y.ara_durum(q.G, q.sinirla(q.bugun(B, te).astype("f8")), q.sinirla(q.dolasim(h2)))
        kp = q.kopru(z, al)
        gd, gx = _dog(w, "nao")
        gi = np.array([np.nonzero(gd == d)[0][0] for d in R["D"][te]])
        for a in al:
            x = O[a]["x"][te][:, _J] @ V[a]
            S[a][te, :, 0] = (O[a]["x"][te][:, _J] * s2[a][_J]) @ V[a]
            S[a][te, :, 1] = x @ P1[a]
            S[a][te, :, 2] = x - S[a][te, :, 1]
            S[a][te, :, 3] = kp[a]
            S[a][te, :, 4] = gx[gi][:, _J, ALAN.index(a)] @ V[a][:s7.HEDEF_K]
            Y[a][te] = O[a]["y"][te][:, _J] @ V[a]
        if gurultu:
            e = {a: R["H"]["A"][a][te] - R["H"]["A"][a][te].mean(1, keepdims=True) for a in al}
            z2 = np.zeros((len(te) * n, sum(kume.values())))
            z2[:, :q.nd] = q.dolasim({a: sn(a, e[a][:, :, r1].mean(2).reshape(-1, s7.R)) for a in al})
            ek = q.kopru(z2, al)
            for a in al:
                for i, p in enumerate(PEN):
                    s_, b = u.PENCERE[p]
                    x = e[a][:, :, s_ - 1:b].mean(2)
                    x1 = x @ P1[a]
                    E = np.stack([((x @ V[a].T) * s2[a][_J[i]]) @ V[a], x1, x - x1, ek[a][:, i].reshape(len(te), n, -1), np.zeros_like(x)], 2)
                    C[a][te, i] = np.einsum("tmik,tmjk->tij", E, E, optimize=True) / (n - 1)
    return {"S": {a: v[m] for a, v in S.items()}, "Y": {a: v[m] for a, v in Y.items()}, "K": K[m], "D": R["D"][m], "m": np.nonzero(m)[0], "n": n} | ({"C": {a: v[m] for a, v in C.items()}} if gurultu else {})


def toplamlar(S: np.ndarray, Y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """[koşu, pencere, k, r], [koşu, pencere, r] → G [koşu, pencere, k, k], h [koşu, pencere, k]"""
    return np.einsum("nwir,nwjr->nwij", S, S, dtype="f8", optimize=True), np.einsum("nwir,nwr->nwi", S, Y, dtype="f8", optimize=True)


def kat(G: np.ndarray, h: np.ndarray) -> np.ndarray:
    """Koşu toplamlarından [pencere, k] katsayılar: vadede yumuşatılıp çözülür."""
    g, q = np.tensordot(KOMSU, G, 1), KOMSU @ h
    return np.stack([y.katsayi(g[i], q[i]) for i in range(len(g))])


def birlestir(S: np.ndarray, Y: np.ndarray, K: np.ndarray, enaz: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """Genişleyen pencere: kış w'nin katsayıları yalnız önceki kışlardan → (tahmin [koşu, pencere, r], katsayı [koşu, pencere, k]); yeterli kış yoksa NaN."""
    G, h = toplamlar(S, Y)
    Q = np.full(h.shape, np.nan)
    for w in np.unique(K):
        e = u.egitim_maskesi(K, w)
        if len(np.unique(K[e])) >= enaz:
            Q[K == w] = kat(G[e].sum(0), h[e].sum(0))
    return np.einsum("nwi,nwir->nwr", Q, S).astype("f4"), Q


# --- geliştirme: aday aileleri -----------------------------------------------------------------------------------------

SET = {"eski motorun yapısı": None, "eski + köprü": (0, 3), "eski + NAO": (0, 4), "eski + köprü + NAO": (0, 3, 4), "x1, x2": (1, 2), "x1, x2 + köprü": (1, 2, 3), "x1, x2 + NAO": (1, 2, 4), "x1, x2 + köprü + NAO": (1, 2, 3, 4)}
TAM_SET, PARCA = "x1, x2 + köprü + NAO", {"köprünün eklediği": "x1, x2 + NAO", "NAO'nun eklediği": "x1, x2 + köprü"}
KUL = [1, 2, 3, 4]                                                        # donmuş motorun kaynakları: `KAY` içindeki sıraları
_eski_set = lambda a: [0, 4] if a == "t850" else [0]


def beklenen(Q: dict, a: str, N: int, setler: dict = SET) -> dict[str, np.ndarray]:
    """{ad: [koşu, pencere] beklenen kareli hata} N üyeli ortalamayla; üye gürültüsü `C` ile düzeltilmiş çarpım toplamlarından, katsayılar yalnız önceki kışlardan. Ayrıca "yy"."""
    K, n = Q["K"], Q["n"]
    G, h = toplamlar(Q["S"][a], Q["Y"][a])
    G = G - (1 / n - 1 / N) * Q["C"][a]
    yy = (Q["Y"][a].astype("f8") ** 2).sum(-1)
    out = {"yy": yy}
    for ad, j in setler.items():
        j = list(j or _eski_set(a))
        g, q, e2 = G[..., j, :][..., :, j], h[..., j], np.full(yy.shape, np.nan)
        for w in np.unique(K):
            e, t = u.egitim_maskesi(K, w), K == w
            if len(np.unique(K[e])) >= 3:
                k = kat(g[e].sum(0), q[e].sum(0))
                e2[t] = yy[t] - 2 * np.einsum("wi,nwi->nw", k, q[t]) + np.einsum("wi,nwij,wj->nw", k, g[t], k)
        out[ad] = e2
    return out


def set_tablosu(Q: dict, N: int, kislar, setler: dict = SET) -> dict:
    """{alan: {ad: {pencere: eski yapıya göre kazanç [değer, %5, %95]}}}"""
    m, out = np.isin(Q["K"], list(kislar)), {}
    for a in Q["S"]:
        E = beklenen(Q, a, N, setler)
        ark = lambda ad, tb: {p: dj.fark(E[ad][m, PEN.index(p)], E[tb][m, PEN.index(p)], E["yy"][m, PEN.index(p)], Q["K"][m]) for p in SINAMA + TAKVIM}
        out[a] = {ad: ark(ad, "eski motorun yapısı") for ad in setler if ad != "eski motorun yapısı"}
        if TAM_SET in E:                                                  # parçanın yeni motorun içindeki payı: bütünü eksi onsuz kurulanı
            out[a] |= {ad: ark(TAM_SET, tb) for ad, tb in PARCA.items()}
    return out


def ekli(S: np.ndarray, Y: np.ndarray, K: np.ndarray, ek: list[np.ndarray], ceza: float, enaz: int = 3) -> np.ndarray:
    """Ana kaynakların (artı katsayılı) yanına işaretsiz ve cezalı düzeltme sütunları: koşullu düzeltmelerin sınandığı biçim."""
    from scipy.optimize import nnls
    T = np.concatenate([S] + [e[:, :, None] for e in ek], 2)
    G, h = toplamlar(T, Y)
    n0, nt, P = S.shape[2], T.shape[2], np.full(Y.shape, np.nan, "f4")
    J, sg = np.r_[np.arange(nt), np.arange(n0, nt)], np.r_[np.ones(nt), -np.ones(nt - n0)]
    for w in np.unique(K):
        e = u.egitim_maskesi(K, w)
        if len(np.unique(K[e])) < enaz:
            continue
        g, q, A = np.tensordot(KOMSU, G[e].sum(0), 1), KOMSU @ h[e].sum(0), np.zeros((len(PEN), nt))
        for i in range(len(g)):
            o = 1 / np.sqrt(np.maximum(np.diag(g[i]), 1e-9))
            B = g[i] * o * o[:, None] + np.diag(np.r_[np.full(n0, 1e-6), np.full(nt - n0, ceza)])
            U = np.linalg.cholesky(B[np.ix_(J, J)] * sg * sg[:, None] + 1e-7 * np.eye(len(J))).T
            c = nnls(U, np.linalg.solve(U.T, (q[i] * o)[J] * sg))[0] * sg
            np.add.at(A[i], J, c)
            A[i] *= o
            A[i, 1:n0] = np.minimum(A[i, 1:n0], y.AYAR["en_cok"])
        P[K == w] = np.einsum("wi,nwir->nwr", A, T[K == w])
    return P


REJIM = ("atl_sirt", "gron_blok", "isk_blok", "ural_blok", "sib_yuk", "avr_oluk", "zonal", "meridyonal", "jet_kirilma", "rossby", "vort_bol")


def rejim_basi(D: np.ndarray) -> tuple[np.ndarray, list[str]]:
    """[koşu, REJIM] bool: rejim D−3..D−1 günlerinin en az ikisinde var (D sabahı bilinir)."""
    with np.load(OZ / "rejim_era.npz", allow_pickle=False) as z:
        g, t, v = z["gun"].astype("M8[D]"), [str(x) for x in z["tur"]], z["var"]
    i = np.searchsorted(g, D)
    return v[i[:, None] + np.arange(-3, 0)].sum(1)[:, [t.index(r) for r in REJIM]] >= 2, list(REJIM)


def kosullu_adaylar(R: dict, Q: dict) -> dict:
    """(c) rejime bağlı sönüm ve kayma, (e) yayılım, koşular arası tutarlılık, bir hafta önceki koşu: donmuş kaynakların üstüne kazanç; ortalama ve pencere başına, 2007–2013."""
    K, D, m = Q["K"], Q["D"], np.isin(Q["K"], GEL)
    v, ad = rejim_basi(D)
    f4 = lambda x: x.astype("f4")

    def olcek(q):
        o = np.zeros_like(q)
        for w in np.unique(K):
            e = K < w
            if len(np.unique(K[e])) >= 2:
                o[K == w] = np.clip((q[K == w] - q[e].mean(0)) / np.maximum(q[e].std(0), 1e-9), -2.5, 2.5)
        return o
    out = {}
    for a in Q["S"]:
        S, Y = Q["S"][a][:, :, KUL], Q["Y"][a]
        t0, _ = birlestir(S, Y, K)
        A = R["H"]["A"][a][Q["m"]]
        yay = olcek(np.stack([np.log(A[:, :, s - 1:b].mean(2).var(1).sum(-1)) for s, b in (u.PENCERE[p] for p in PEN)], 1))
        on = np.zeros(Y.shape, "f4")
        for i, d in enumerate(D):
            j = np.nonzero((D == d - 7 * G1) & (K == K[i]))[0]
            if len(j):
                x = A[j[0]].mean(0) - R["O"][a]["kat"][int(K[i])]["kayma"]
                for q, (s, b) in enumerate(u.PENCERE[p] for p in PEN):
                    if b + 7 <= 35:
                        on[i, q] = x[s + 6:b + 7].mean(0)
        r = (on * S[:, :, 0]).sum(-1) / np.maximum(np.sqrt((on ** 2).sum(-1) * (S[:, :, 0] ** 2).sum(-1)), 1e-9)
        ay = {"yayılıma bağlı sönüm": [f4(yay[..., None]) * S[:, :, 0]], "önceki koşuyla tutarlılığa bağlı sönüm": [f4(np.where(r != 0, r - .25, 0)[..., None] * 3) * S[:, :, 0]], "bir hafta önceki koşunun aynı hedef haftası": [on]}
        dolu = S[:, :, 0] + S[:, :, 2]
        ay |= {f"sönüm: {k}": [f4(v[:, i] - .2)[:, None, None] * dolu] for i, k in enumerate(ad)}
        art = np.nan_to_num(Y - Q["S"][a][:, :, 0])
        for i, k in enumerate(ad):
            c = np.zeros_like(Y)
            for w in np.unique(K):
                e = (K < w) & v[:, i]
                if e.sum() >= 8:
                    c[(K == w) & v[:, i]] = (art[e].mean(0) - art[K < w].mean(0)) * e.sum() / (e.sum() + 30)
            ay[f"kayma: {k}"] = [c]
        for k, ek in ay.items():
            P = ekli(S, Y, K, ek, .5 if k[:2] not in ("sö", "ka") else .3)
            out.setdefault(k, {})[a] = {p: dj.fark(((P - Y)[m, PEN.index(p)] ** 2).sum(-1), ((t0 - Y)[m, PEN.index(p)] ** 2).sum(-1), (Y[m, PEN.index(p)] ** 2).sum(-1), K[m]) for p in SINAMA}
    return out


# --- endekslerin rejime bağlı katkısı --------------------------------------------------------------------------------------

ENDEKS = {"nao": "NAO", "ao": "AO", "pna": "PNA", "mjo": "MJO (iki bileşen, evreyi içerir)", "enso": "ENSO", "qbo": "QBO", "vorteks": "Polar vorteks"}


def _kisli_p(x: np.ndarray, yy: np.ndarray, K: np.ndarray, tekrar: int = 4000) -> tuple[list[float], float]:
    """Σx/Σyy yüzde, %90 aralık ve iki yanlı p (kış öbekli yeniden örneklemede sıfırın öbür yanı)."""
    k = np.unique(K)
    a, b = (np.array([q[K == w].sum() for w in k]) for q in (x, yy))
    r = np.random.default_rng(11).integers(0, len(k), (tekrar, len(k)))
    o = 100 * a[r].sum(1) / b[r].sum(1)
    p = 2 * min(((o <= 0).sum() + 1) / (tekrar + 1), ((o >= 0).sum() + 1) / (tekrar + 1))
    return [round(float(q), 2) + 0.0 for q in (100 * a.sum() / b.sum(), *np.percentile(o, (5, 95)))], round(float(min(p, 1)), 4)


def bh(p: np.ndarray, q: float = .1) -> np.ndarray:
    """Benjamini–Hochberg: yanlış bulgu payı q."""
    i = np.argsort(p)
    k = np.nonzero(p[i] <= q * np.arange(1, len(p) + 1) / len(p))[0]
    o = np.zeros(len(p), bool)
    o[i[:k.max() + 1 if len(k) else 0]] = True
    return o


def endeks_sina(Q: dict, son: int = 2013, ilk: int = 1986, ilk_gefs: int = 2007) -> list[dict]:
    """Her endeksin doğrusal katkısı (o kıştan önce öğrenilmiş) bütün günlerde ve her rejimin içinde: "era5" tek başına (ilk–son, 5 günde bir), "gefs" modelin ve köprünün üstüne (ilk_gefs–son koşuları).

    kazanc: katkı eklenince hata azalması, iklim hatasının yüzdesi. kosullu: rejim içindeki kazanç eksi dışındaki. anlamli: bütün satırlar birlikte Benjamini–Hochberg %10. En az 5 kış ve 20 satır yoksa yazılmaz."""
    import pickle
    L, pen = [], ("h3", "h4", "h5")
    P = {a: birlestir(Q["S"][a][:, :, [1, 2, 3]], Q["Y"][a], Q["K"])[0] for a in Q["S"]}
    X = {("era5", b): [] for b in ENDEKS} | {("gefs", b): [] for b in ENDEKS}
    VR = {"era5": [], "gefs": []}
    for w in range(ilk, son + 1):
        r = pickle.loads((s7.OZ / "durum" / f"{w}.pkl").read_bytes())
        k = r["kendi"]
        VR["era5"].append((r["D"][k], np.full(k.sum(), w)))
        j = np.nonzero((Q["K"] == w) & (w >= ilk_gefs))[0]
        gi = [np.nonzero(r["D"] == d)[0][0] for d in Q["D"][j]]
        VR["gefs"].append((Q["D"][j], np.full(len(j), w)))
        for b in ENDEKS:
            d = r["dog"][f"yalniz_{b}"]
            ip = [s7.PEN.index(p) for p in pen] if d.shape[1] == len(s7.PEN) else [s7.KISA.index(p) for p in pen]
            z, y2 = r["z"][k][:, [s7.PEN.index(p) for p in pen]], r["y2"][k][:, [s7.PEN.index(p) for p in pen]]
            q = d[k][:, ip]
            X["era5", b].append(((2 * q * z - q ** 2).sum(-1), y2))
            if len(j):
                g, yy = np.zeros((len(j), 3, 3)), np.zeros((len(j), 3, 3))
                for ia, a in enumerate(ALAN):
                    e = (Q["Y"][a][j] - P[a][j])[:, [PEN.index(p) for p in pen]]
                    c = d[gi][:, ip, ia] @ r["V"][ia, :s7.HEDEF_K]
                    g[:, :, ia], yy[:, :, ia] = (2 * e * c - c ** 2).sum(-1), (Q["Y"][a][j][:, [PEN.index(p) for p in pen]] ** 2).sum(-1)
                X["gefs", b].append((g, yy))
    for kay in ("era5", "gefs"):
        D, K = (np.concatenate([q[i] for q in VR[kay]]) for i in (0, 1))
        v, ad = rejim_basi(D)
        for b in ENDEKS:
            g, yy = (np.concatenate([q[i] for q in X[kay, b]]) for i in (0, 1))
            for ip, p in enumerate(pen):
                for ia, a in enumerate(ALAN):
                    x, t = g[:, ip, ia], yy[:, ip, ia]
                    s, pv = _kisli_p(x, t, K)
                    kos = {"kaynak": kay, "endeks": b, "ad": ENDEKS[b], "pencere": p, "vade": list(u.PENCERE[p]), "alan": a, "kis": [int(K.min()), int(K.max())]}
                    L.append(kos | {"rejim": "hepsi", "n": len(K), "kazanc": s, "p": pv})
                    for ir, r in enumerate(ad):
                        m = v[:, ir]
                        if m.sum() < 20 or len(np.unique(K[m])) < 5:
                            continue
                        s, _ = _kisli_p(x[m], t[m], K[m])
                        ko = x / t.mean() * 100                           # koşullu fark: iki ortalamanın kış öbekli farkı
                        kk = np.unique(K)
                        A = np.array([[ko[m & (K == w)].sum(), (m & (K == w)).sum(), ko[~m & (K == w)].sum(), (~m & (K == w)).sum()] for w in kk], float)
                        o_ = lambda B: B[..., 0] / np.maximum(B[..., 1], 1) - B[..., 2] / np.maximum(B[..., 3], 1)
                        o = o_(A[np.random.default_rng(11).integers(0, len(kk), (4000, len(kk)))].sum(1))
                        pv = 2 * min(((o <= 0).sum() + 1) / 4001, ((o >= 0).sum() + 1) / 4001)
                        L.append(kos | {"rejim": r, "n": int(m.sum()), "kazanc": s, "kosullu": [round(float(q), 2) + 0.0 for q in (o_(A.sum(0)), *np.percentile(o, (5, 95)))], "p": round(float(min(pv, 1)), 4)})
    for q, z in zip(L, bh(np.array([q["p"] for q in L]))):
        q["anlamli"] = bool(z)
    return L


# --- geçmiş benzerlerin becerisi --------------------------------------------------------------------------------------------

BGUN = (7, 14, 21, 28, 35)


def benzer_beceri(A: dict, son: int = 2013, ayarlar=((0.0, "yalnız harita"), (.5, "harita ve gelişim yönü"), (1.0, "gelişim yönü eşit ağırlıkta"))) -> dict:
    """Benzerlerin (30 benzer, kış başına bir) ağırlıklı ortalaması tahmin sayılırsa 7/14/21/28/35. güne ortalı haftada hata azalması (önceki kışlardan sönümle); karşılaştırma: köprünün işleci yalnız gözlemden. 1991–son."""
    Is, Ih, It = gunler(A, 5, "11-01", "02-28"), gunler(A, 1, "10-20", "03-10", ileri=38), gunler(A)
    g, B0 = A["gun"], y.BENZER
    H, S, T = Gunler(A, Ih, (-B0["geri"], 0)), Gunler(A, Is, (-B0["geri"], 0)), Gunler(A, It, (-B0["geri"], 0))
    hed = lambda I, a: np.stack([(A[f"c_{a}"][I[:, None] + np.arange(d - 3, d + 4)].mean(1) + A[f"c_{a}"][I[:, None] + np.arange(d - 4, d + 3)].mean(1)) / 2 for d in BGUN], 1).astype("f4")
    YH, YS = {a: hed(Ih, a) for a in ALAN}, {a: hed(Is, a) for a in ALAN}
    P = {ad: {a: np.zeros_like(YS[a]) for a in ALAN} for _, ad in ayarlar} | {"köprü işleci (gözlemden)": {a: np.zeros_like(YS[a]) for a in ALAN}}
    T7, B5 = Gunler(A, It, (-7, 0)), Gunler(A, Is, (-y.AYAR["geri"], 0))
    for w in range(1986, son + 1):
        te, po, tr = np.nonzero(S.K == w)[0], np.nonzero(H.K < w)[0], T.K < w
        L = {k: y.yuk(T(k)[tr], n) for k, n in B0["kume"].items()}
        z = lambda G, i, kay=0: np.concatenate([G(k, kay)[i] @ v for k, v in L.items()], 1)
        q, q1, X, X1, gp = z(S, te), z(S, te, -B0["onceki"]), z(H, po), z(H, po, -B0["onceki"]), g[Ih[po]]
        for gd, ad in ayarlar:
            for j, t in enumerate(te):
                b = y.benzerler(q[j], q1[j], X, X1, g[Is[t]], gp, 30, gd)
                i, wg = po[[r["i"] for r in b]], np.array([r["agirlik"] for r in b], "f4")
                for a in ALAN:
                    P[ad][a][t] = np.tensordot(wg / wg.sum(), YH[a][i], 1)
        I = Islec(T7, w)
        z0 = I.bugun(B5, te).astype("f8")
        for i, d in enumerate(BGUN):
            x = z0 @ y.ust(I.G, d - y.BAS).T
            for a in ALAN:
                P["köprü işleci (gözlemden)"][a][te, i] = x @ I.M[a]
    out, E = {}, {}
    for ad, p in P.items():
        for a in ALAN:
            for i, d in enumerate(BGUN):
                py, p2, yy = (p[a][:, i] * YS[a][:, i]).sum(-1), (p[a][:, i] ** 2).sum(-1), (YS[a][:, i] ** 2).sum(-1)
                c = s7.sonumlu(py.astype("f8"), p2.astype("f8"), S.K, 0.0)
                m = np.isfinite(c)
                E[ad, a, d] = (yy - 2 * c * py + c ** 2 * p2)[m]
                out.setdefault(ad, {}).setdefault(a, {})[str(d)] = dj.fark(E[ad, a, d], yy[m], yy[m], S.K[m])
                if ad == "harita ve gelişim yönü":
                    out.setdefault("gelişim yönünün eklediği", {}).setdefault(a, {})[str(d)] = dj.fark(E[ad, a, d], E["yalnız harita", a, d], yy[m], S.K[m])
    return {"kis": [1991, son], "n": int(np.isfinite(c).sum()), "tablo": out}


AILE = [
    {"aile": "a", "ad": "Geçmiş benzerler: harita, gelişim yönü, rejim uzayı, öngörü uzayı; GEFS'in 8–14. gününün benzerleri", "denenen": 28, "sonuc": "Elendi: 14. günden sonra tek başına hata azalması yüzde 1'in altında, köprünün üstüne eklediği sıfır ya da eksi."},
    {"aile": "b", "ad": "Doğrusal ters model: bileşen sayıları, sırt, zaman adımı, durum günleri, ek bloklar; GEFS'in 2. ya da 3. haftasından başlatılan köprü", "denenen": 112, "sonuc": "Köprü seçildi. Yalnız gözlemden başlatılan ters model köprünün yanında bir şey eklemedi."},
    {"aile": "c", "ad": "Rejime bağlı sönüm ve rejime bağlı kayma düzeltmesi", "denenen": 24, "sonuc": "Elendi: 11 rejimin hiçbirinde iki modelde birden kazanç yok, çoğu kötüleştirdi."},
    {"aile": "d", "ad": "Endeks kaynakları (NAO, AO, MJO, vorteks) ve durumun içine eklenen endeksler", "denenen": 20, "sonuc": "Yalnız NAO üç alanda da ekledi ve alındı."},
    {"aile": "e", "ad": "Yayılıma, genliğe, koşular arası tutarlılığa bağlı ağırlık; bir hafta önceki koşu", "denenen": 8, "sonuc": "Yayılım ve genlik kötüleştirdi. Bir hafta önceki koşu biraz ekledi (0,1–0,5 puan); canlıda zaten son günlerin koşuları birlikte kullanıldığı için alınmadı."},
    {"aile": "f", "ad": "Az katsayılı büzme: tek sayı, iki, üç dilim; eski sönümle birlikte; iklim normalinin güncellenmesi", "denenen": 43, "sonuc": "İki dilim (ilk 25 bileşen ve kalanı) seçildi. Güncellenmiş normalin kazancı kanıtlanmadı."},
]


def gelistir() -> None:
    t0, A = time.time(), era(2013)
    out = {"kis": [GEL[0], GEL[-1]], "denenen": sum(q["denenen"] for q in AILE), "aile": AILE, "set": {}, "kosullu": {}}
    for t in ("gefsr", "ecr"):
        R = kosular(t, 2013)
        for N in (R["n"], 93):
            Q = kaynaklar(R, A, N, True)
            out["set"].setdefault(t, {})[str(N)] = set_tablosu(Q, N, GEL)
            if N == R["n"]:
                out["kosullu"][t] = kosullu_adaylar(R, Q)
                if t == "gefsr":
                    out["endeks"] = endeks_sina(Q)
                    P = {a: birlestir(Q["S"][a][:, :, KUL], Q["Y"][a], Q["K"])[0] for a in ALAN}
                    m = Q["K"] >= GEL[0]
                    W = SINAMA + TAKVIM
                    out["aday"] = dj.degerlendir({"aday": {a: P[a][m][:, [PEN.index(p) for p in W]] for a in ALAN}}, Q["D"][m], W)
        print(t, round(time.time() - t0), flush=True)
    out["benzer"] = benzer_beceri(A)
    (OZ / "gelistirme.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("bitti", round(time.time() - t0), flush=True)


# --- dondurma ---------------------------------------------------------------------------------------------------------

KILITLI, SINAV = OZ / "kilitli.json", SINAMA + TAKVIM
DUZ_KAYIT, DUZ_SONUC = OZ / "duzeltme.json", OZ / "kilitli_duzeltme.json"
DUZELTME = ["NAO kaynağı sınamada koşu gününden bir gün önceki değeri (D−1) de kullanmıştı. O değer sabah yayımlanmamış olur, canlı hesap onu almaz. Sınama canlıdaki gibi D−7..D−2'ye indirildi; eski motorun 850 hPa'daki NAO kaynağı da aynı biçimde düzeltildi.",
            "Yedi kışlık aralıklar 2000 rastgele çekiliş yerine bütün örneklemelerden (7⁷ = 823.543) hesaplandı; alt sınır artık tohuma bağlı değil."]
SON_SONUC, SON_KAYIT, EKLER = OZ7K / "kilitli_7k.json", OZ7K / "duzeltme_7k.json", OZ7K / "ekler_7k.json"
DUZELTME_7K = ["Köprünün doğrusal işleci, öğrendiği kışlarda hiç görülmemiş durumlarda da aynı oranla büyüyordu: 29 Aralık 2026'da deniz sıcaklığı durumunun boyu 1960–2023'ün en uç gününün üstündeydi. Artık durumun her bloğu ve NAO girdisi, işlecin öğrendiği kışlarda görülen aralığa indirilir (`ufuk7j.sinirla`); geçmiş sınamada da canlıda da aynı işlevle.",
               "Sınırın biçimi canlı güne bakılarak seçilmedi: her bileşende öğrenmenin en küçük ve en büyük değeri, blokta en uzak öğrenme gününün uzaklığı; ayarlanan sayı yoktur ve öğrenme günlerini değiştirmez.",
               "Karar yalnız kapatabilir: önce kapalı olan dönem bu yeniden hesapla açılmaz."]
BAGIMLI = 50                                                             # canlıdaki 93 üyenin (D−1, D−2, D−3 koşuları) 17–28. günlerde hata bakımından yaklaşık karşılığı (`ufuk7j.etkin_uye`): ek bilgi satırı, karar vermez
KURAL = ["Karar yeri: harita (20–80° K, 90° B–130° D), alan ağırlıklı kareli hata, iklim hatasının yüzdesi. Pencereler: " + ", ".join(SINAV) + "; üç alan; toplam 27 karar.",
         "Açık: geliştirmede (2007–2013) eski motora göre kazanç artı VE kilitli kışlarda (2014–2020) kazancın kış öbekli %90 alt sınırı sıfırın üstünde.",
         "Ek şartlar (yalnız kapatabilir): iki dönemde de 93 üyeye taşınmış kazanç artı olmalı (canlıda etkin üye sayısı 11'den büyüktür); kilitli kışlarda Avrupa–Türkiye kazancının %95'i sıfırın altında olmamalı.",
         "Kilitli kışlar bir kez koşulur. Köprünün girdisi yalnız GEFS'in 8–14. günüdür. ECMWF yeniden tahminleri, gerçek zamanlı ge ve ec arşivleri ve kaynakların tek tek payı ek bilgidir, karar vermez.",
         "Şart sağlanmazsa o alan ve pencerede yeni motor eski motora eşittir; aday deneysel olarak ayrıca saklanır."]


def kod_ozeti() -> str:
    """Donmuş hesabın kaynak metni ve ayarları; değişirse kilitli sınama çalışmaz."""
    K = [y.yuk, y.gecis, y.ust, y.desen, y.ara_durum, y.tasi, y.katsayi, gunler, Gunler, era, Islec, kosular, _dog, kaynaklar, toplamlar, kat, birlestir, beklenen, y.sinir_ogren, y.sinirla, _nao_ort, nao_siniri, nao_payi]
    return hashlib.sha256("".join(map(inspect.getsource, K)).encode() + json.dumps([y.AYAR, y.YAVAS, y.MERKEZ, y.BAS, KUL, SINAV, KURAL, SINIRLI], ensure_ascii=False).encode()).hexdigest()


def kod_denetle() -> dict:
    """Kod ya dondurulduğu gibi ya da gerekçesiyle kayıtlı düzeltmelerin sonuncusundaki hâliyle aynıdır → kilit kaydı."""
    E = json.loads(dj.KILIT.read_text(encoding="utf-8"))
    D, D7 = (json.loads(h.read_text(encoding="utf-8")) if h.exists() else {} for h in (DUZ_KAYIT, SON_KAYIT))
    if kod_ozeti() not in (E["ozet"], D.get("ozet"), D7.get("ozet")):
        raise SystemExit("kod dondurulduktan sonra değişmiş")
    return E | ({"duzeltme": D} if D else {}) | ({"duzeltme_7k": D7} if D7 else {})


def duzelt7k() -> None:
    """Donmuş adayın öğrenilen aralığa indirilmiş girdilerle (`DUZELTME_7K`) yeniden hesabı. Aday, ayar ve kural aynıdır; önceki karar yanında durur ve kapalı dönem açılmaz."""
    E, I, D = (json.loads(h.read_text(encoding="utf-8")) for h in (dj.KILIT, DUZ_SONUC, DUZ_KAYIT))
    if E["ayar"] != json.loads(json.dumps(y.AYAR | {"kaynaklar": list(y.KAYNAK), "yavas": y.YAVAS})) or E["kural"] != KURAL or not SINIRLI:
        raise SystemExit("ayar ya da kural değişmiş")
    G, L = puan(GEL), puan(KIL)
    K, once = karar(G, L), {(q["alan"], q["pencere"]): q for q in I["karar"]}
    for q in K:
        if q["acik"] and not once[q["alan"], q["pencere"]]["acik"]:
            q |= {"acik": False, "neden": ["önceki hesapta kapalıydı; düzeltme dönem açamaz"]}
    z = datetime.now(timezone.utc).isoformat(timespec="seconds")
    SON_SONUC.write_text(json.dumps({"zaman": z, "kilit": E["zaman"], "ozet": kod_ozeti(), "gelistirme": G, "kilitli": L, "karar": K}, ensure_ascii=False), encoding="utf-8")
    al = lambda q: {k: q[k] for k in ("acik", "gelistirme", "kilitli", "gelistirme_93", "kilitli_93")}
    F = [{"alan": q["alan"], "pencere": q["pencere"], "once": al(once[q["alan"], q["pencere"]]), "yeni": al(q)} for q in K]
    SON_KAYIT.write_text(json.dumps({"zaman": z, "neden": DUZELTME_7K, "onceki_ozet": D["ozet"], "ozet": kod_ozeti(), "degisen_islev": ["Islec", "_dog", "kaynaklar"], "yeni_islev": ["ufuk7j.sinir_ogren", "ufuk7j.sinirla", "nao_payi"], "onceki_sinama": I["zaman"], "fark": F}, ensure_ascii=False, indent=1), encoding="utf-8")
    for q in F:
        print(q["alan"], q["pencere"], q["once"]["acik"], "→", q["yeni"]["acik"], "gel", q["once"]["gelistirme"], "→", q["yeni"]["gelistirme"], "kilitli", q["once"]["kilitli"], "→", q["yeni"]["kilitli"], "93:", q["once"]["kilitli_93"], "→", q["yeni"]["kilitli_93"], flush=True)


def duzelt() -> None:
    """Donmuş adayın giderilmiş hatayla (`DUZELTME`) yeniden hesabı. Aday, ayar ve kural aynıdır, seçim yapılmaz; ilk koşu `kilitli.json`da durur ve iki karar yan yana yazılır."""
    E, I = (json.loads(h.read_text(encoding="utf-8")) for h in (dj.KILIT, KILITLI))
    if E["ayar"] != json.loads(json.dumps(y.AYAR | {"kaynaklar": list(y.KAYNAK), "yavas": y.YAVAS})) or E["kural"] != KURAL:
        raise SystemExit("ayar ya da kural değişmiş")
    G, L = puan(GEL), puan(KIL)
    K, ilk = karar(G, L), {(q["alan"], q["pencere"]): q for q in I["karar"]}
    z = datetime.now(timezone.utc).isoformat(timespec="seconds")
    DUZ_SONUC.write_text(json.dumps({"zaman": z, "kilit": E["zaman"], "ozet": kod_ozeti(), "gelistirme": G, "kilitli": L, "karar": K}, ensure_ascii=False), encoding="utf-8")
    DUZ_KAYIT.write_text(json.dumps({"zaman": z, "neden": DUZELTME, "ilk_ozet": E["ozet"], "ozet": kod_ozeti(), "degisen_islev": ["_dog"], "ilk_sinama": I["zaman"],
                                     "fark": [{"alan": q["alan"], "pencere": q["pencere"], "ilk": ilk[q["alan"], q["pencere"]]["kilitli"], "yeni": q["kilitli"], "ilk_acik": ilk[q["alan"], q["pencere"]]["acik"], "acik": q["acik"]} for q in K]}, ensure_ascii=False, indent=1), encoding="utf-8")
    for q in K:
        o = ilk[q["alan"], q["pencere"]]
        print(q["alan"], q["pencere"], "AÇIK " if q["acik"] else "kapalı", "" if q["acik"] == o["acik"] else "<<< DEĞİŞTİ", "gel", o["gelistirme"], "→", q["gelistirme"], "kilitli", o["kilitli"], "→", q["kilitli"], "avrupa", q["kilitli_avrupa"], "93:", q["gelistirme_93"], o["kilitli_93"], "→", q["kilitli_93"], q["neden"])


def kilitle() -> None:
    if dj.KILIT.exists():
        raise SystemExit("kilit.json zaten var")
    G = json.loads((OZ / "gelistirme.json").read_text(encoding="utf-8"))
    al = lambda q: {"alan": q["alan"], "pencere": q["pencere"], "bolge": q["bolge"], "kazanc": q["fark"]["eski"]}
    dj.KILIT.write_text(json.dumps({"zaman": datetime.now(timezone.utc).isoformat(timespec="seconds"), "aday": "x1, x2 + köprü + NAO", "ayar": y.AYAR | {"kaynaklar": list(y.KAYNAK), "yavas": y.YAVAS}, "ozet": kod_ozeti(), "kural": KURAL,
                                    "denenen": sum(q["denenen"] for q in AILE), "gelistirme": [al(q) for q in G["aday"]], "gelistirme_93": G["set"]["gefsr"]["93"] and {a: v["x1, x2 + köprü + NAO"] for a, v in G["set"]["gefsr"]["93"].items()},
                                    "sinir": "7I'nın seçimleri 2007–2020'nin tamamını görmüştü (NAO'nun yalnız t850'de açılması dahil); 7J adayı 2014 ve sonrasına bakılmadan seçildi."}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(dj.KILIT, kod_ozeti()[:16])


# --- sınama (geliştirme ve kilitli kışlarda aynı işlev) ---------------------------------------------------------------------

def yayilim_orani(P: dict, S: dict, D0: np.ndarray, kislar) -> dict[str, np.ndarray]:
    """{alan: [koşu, pencere]} üye sapmalarının çarpanı: önceki sınanmış kışlarda yeni / eski kök hata, vadede yumuşatılmış, en çok 1. Önce sınanmış en az üç kış yoksa 1."""
    out = {}
    with np.load(dj.KIYAS, allow_pickle=False) as z:
        g, k = z["D"].astype("M8[D]"), z["kis"]
        i = np.nonzero(k <= max(kislar))[0]
        i = i[np.isin(g[i], S["D"])]
        for a in P:
            j = np.searchsorted(S["D"], g[i])
            ey, ee = (((x - z[f"gercek_{a}"][i]) ** 2).sum(-1, dtype="f8") for x in (P[a][j], z[f"eski_{a}"][i]))
            o = np.ones((len(D0), len(PEN)))
            for w in np.unique(u.kis(D0)):
                e = (k[i] < w) & np.isfinite(ey[:, 0])
                if len(np.unique(k[i][e])) >= 3:
                    o[u.kis(D0) == w] = np.minimum(np.sqrt((KOMSU @ ey[e].sum(0)) / (KOMSU @ ee[e].sum(0))), 1)
            out[a] = o
    return out


def istanbul(P: dict, S: dict, kislar) -> tuple[list[dict], list[dict]]:
    """İstanbul 850 hPa: (üçte bir olasılıkları, 10–90 aralığının tutması). Yeni üyeler = eski motorun ayarlı 11 üyesi, ortalaması yeniye taşınmış ve sapmaları `yayilim_orani` ile çarpılmış.

    tutma: ortalama ± t(.9, 10)·s·√(1 + 1/11) aralığına düşen koşu payı (üyeler ve gerçek aynı dağılımdansa beklenen %80); sira: gerçeğin 11 üyenin içinde kalma payı (beklenen %83,3)."""
    Q = dj._ist_oku(kislar)
    j, g = np.searchsorted(S["D"], Q["D"]), s7.geri() @ dj.bolge_agirligi("istanbul")
    if not np.array_equal(S["D"][j], Q["D"]):
        raise ValueError("İstanbul günleri tutmuyor")
    c = yayilim_orani({"t850": P["t850"]}, S, Q["D"], kislar)["t850"]
    X0 = Q["eski"]
    X1 = (P["t850"][j] @ g)[..., None] + (X0 - X0.mean(-1, keepdims=True)) * c[..., None]
    ip = [PEN.index(p) for p in SINAV]
    U = dj.uclu_degerlendir({"yeni": dj.uclu(X1, Q["esik"][:, :])[:, ip]}, Q["D"], SINAV, kislar, uye={"yeni": 11})
    T, K = [], Q["kis"]
    for p, i in zip(SINAV, ip):
        for ad, X in (("eski", X0), ("yeni", X1)):
            m, s_ = X[:, i].mean(-1), X[:, i].std(-1, ddof=1)
            ic_ = (np.abs(Q["gercek"][:, i] - m) <= 1.3722 * s_ * np.sqrt(12 / 11)).astype("f8")
            ar = ((Q["gercek"][:, i] >= X[:, i].min(-1)) & (Q["gercek"][:, i] <= X[:, i].max(-1))).astype("f8")
            o = lambda x: dj.ucle(np.stack([x, np.ones(len(x))], 1), K, lambda q: 100 * q[..., 0] / q[..., 1], hane=1)
            T.append({"motor": ad, "pencere": p, "kis": [int(K.min()), int(K.max())], "n": len(K), "tutma": o(ic_), "beklenen": 80.0, "sira": o(ar), "genislik": round(float((2 * 1.3722 * s_ * np.sqrt(12 / 11)).mean()), 2), "hata": round(float(np.sqrt(((Q["gercek"][:, i] - m) ** 2).mean())), 2)})
    return U, T


def puan(kislar) -> dict:
    """Donmuş motorun verilen kışlardaki bütün puanları (GEFS yeniden tahminleri); kilitli kışlar kilit ister."""
    A, R = era(max(kislar)), kosular("gefsr", max(kislar))
    out, S = {"kis": [min(kislar), max(kislar)]}, None
    for N in (R["n"], 93, BAGIMLI):
        Q = kaynaklar(R, A, N, True)
        m = np.isin(Q["K"], list(kislar))
        out.setdefault("set", {})[str(N)] = set_tablosu(Q, N, kislar)
        if N == R["n"]:
            P, KT = {}, {}
            for a in ALAN:
                P[a], q = birlestir(Q["S"][a][:, :, KUL], Q["Y"][a], Q["K"])
                KT[a] = {int(w): {p: np.round(q[Q["K"] == w][0, PEN.index(p)], 2).tolist() for p in SINAV} for w in np.unique(Q["K"][m])}
            ip = [PEN.index(p) for p in SINAV]
            out["puan"] = dj.degerlendir({"yeni": {a: P[a][m][:, ip] for a in ALAN}}, Q["D"][m], SINAV, kislar)
            out["uclu"], out["yayilim"] = istanbul(P, Q, kislar)
            out["katsayi"], S = KT, Q
    return out


def karar(G: dict, K: dict) -> list[dict]:
    """Önceden yazılmış kural (`KURAL`): 27 satır, "acik" ve kapanma nedeni."""
    al = lambda L, a, p, b: next(q for q in L if (q["alan"], q["pencere"], q["bolge"]) == (a, p, b))["fark"]["eski"]
    d93 = lambda q, a, p: q["set"]["93"][a]["x1, x2 + köprü + NAO"][p]
    out = []
    for a in ALAN:
        for p in SINAV:
            g, k, e = al(G["puan"], a, p, "harita"), al(K["puan"], a, p, "harita"), al(K["puan"], a, p, "avrupa")
            g9, k9 = d93(G, a, p), d93(K, a, p)
            n = [t for t, y_ in (("geliştirmede kazanç yok", g[0] <= 0), ("kilitli sınamada alt sınır sıfırın üstünde değil", k[1] <= 0), ("93 üyeye taşınınca kazanç yok", min(g9[0], k9[0]) <= 0), ("Avrupa–Türkiye'de kötüleştiriyor", e[2] < 0)) if y_]
            out.append({"alan": a, "pencere": p, "vade": list(u.PENCERE[p]), "acik": not n, "neden": n, "gelistirme": g, "kilitli": k, "kilitli_avrupa": e, "gelistirme_93": g9, "kilitli_93": k9})
    return out


def kilitli() -> None:
    K = json.loads(dj.KILIT.read_text(encoding="utf-8"))
    if KILITLI.exists():
        raise SystemExit("kilitli sınama bir kez yapılır; sonuç " + str(KILITLI))
    if K["ozet"] != kod_ozeti():
        raise SystemExit("kod dondurulduktan sonra değişmiş")
    G, L = puan(GEL), puan(KIL)
    KILITLI.write_text(json.dumps({"zaman": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kilit": K["zaman"], "ozet": K["ozet"], "gelistirme": G, "kilitli": L, "karar": karar(G, L)}, ensure_ascii=False), encoding="utf-8")
    for q in karar(G, L):
        print(q["alan"], q["pencere"], "AÇIK " if q["acik"] else "kapalı", "gel", q["gelistirme"], "kilitli", q["kilitli"], "avrupa", q["kilitli_avrupa"], "93:", q["gelistirme_93"], q["kilitli_93"], q["neden"])


# --- ek denetimler (karar vermez) --------------------------------------------------------------------------------------------

def gercek_zamanli(tur: str, egitim: str) -> list[dict]:
    """Gerçek zamanlı arşiv (ge: GEFS 31 üye; ec: ECMWF 50 üye), katsayılar yeniden tahminlerin yalnız önceki kışlarından; eski motor `sinama7i.gercek_birlesik`. Yer basıncı bu arşivlerde yok."""
    L7, A, T = json.loads(u.PUAN.read_text(encoding="utf-8")), era(2023), kosular(egitim, 2020)
    ks, acik = [("dog", f"yalniz_{b}") for b in L7["secilen_durum"]["bloklar"]], {a: tuple(v) for a, v in L7["secilen_durum"]["acik"].items()}
    Lp = dj.canli_nao(s7.durum_oku(), ks)
    B = s7.birlesik(T["H"], T["O"], Lp, ks, s7.CEZA, acik)
    R = kosular(tur, 2023, T)
    n, islec, out = R["n"], {}, []
    Q, E = kaynaklar(R, A, n, islec=islec), kaynaklar(T, A, n, True)
    for a in Q["S"]:
        es = s7.gercek_birlesik(R["H"], R["O"][a], a, B[a], Lp, ks, acik)
        if not np.array_equal(es["m"], Q["m"]):
            raise ValueError("satırlar farklı")
        G, h = toplamlar(E["S"][a], E["Y"][a])
        G = G - (1 / T["n"] - 1 / n) * E["C"][a]
        ey, K = np.zeros((len(Q["K"]), len(PEN))), Q["K"]
        for w in np.unique(K):
            e, t = E["K"] < w, K == w
            q = kat(G[e].sum(0)[:, KUL][:, :, KUL], h[e].sum(0)[:, KUL])
            ey[t] = ((np.einsum("wi,nwir->nwr", q, Q["S"][a][t][:, :, KUL]) - Q["Y"][a][t]) ** 2).sum(-1)
        ee, yy = ((es["p"] - es["y"]) ** 2).sum(-1)[:, _J], (Q["Y"][a].astype("f8") ** 2).sum(-1)
        for p in SINAV:
            i = PEN.index(p)
            out.append({"arsiv": tur, "alan": a, "pencere": p, "vade": list(u.PENCERE[p]), "kis": [int(K.min()), int(K.max())], "kis_sayisi": len(np.unique(K)), "kosu": len(K), "etkin_kosu": dj.etkin(Q["D"], p),
                        "yeni": dj.fark(ey[:, i], yy[:, i], yy[:, i], K), "eski": dj.fark(ee[:, i], yy[:, i], yy[:, i], K), "fark": dj.fark(ey[:, i], ee[:, i], yy[:, i], K)})
    return out


def ortak_hafta2(E: dict):
    """Köprünün girdisi .45·GEFS + .65·ECMWF (yeniden tahminde en çok 3 gün eski koşu, aynı günlere hizalı): paylar geliştirmede denendi. Eşleşmeyen koşuda yalnız GEFS."""
    def ver(R, w, te, h2):
        h2 = {a: x.copy() for a, x in h2.items()}
        for a in ("z500", "t850"):
            o = E["O"][a]
            if w not in o["kat"]:
                continue
            k, V = o["kat"][w], E["V"][w][ALAN.index(a)]
            sn = u.sonum(k["C"], k["V"], k["S2"], k["uye"], E["n"], k["ceza"][:, None])
            for i, d in enumerate(R["D"][te]):
                g = (d - E["D"]).astype(int)
                j = np.nonzero((g >= 0) & (g <= 3) & (E["K"] == w))[0]
                if len(j):
                    j = j[g[j].argmin()]
                    q = s7.PEN.index(f"s{8 + g[j]}")
                    h2[a][i] = .45 * h2[a][i] + .65 * (o["x"][j, q] * sn[q]) @ V
        return h2
    return ver


def ekler() -> None:
    """Kilitli sınama bittikten sonra: ECMWF yeniden tahminleri, köprüye ECMWF'nin ikinci haftası, gerçek zamanlı arşivler → `.cache/7j/ekler.json`."""
    if not KILITLI.exists():
        raise SystemExit("önce kilitli sınama")
    kod_denetle()
    t0, out = time.time(), {}
    A = era(2020)
    R = kosular("gefsr", 2020)
    out["endeks"] = endeks_sina(kaynaklar(R, A), 2020, KIL[0], KIL[0])     # geliştirmede iki kayıtta birden anlamlı çıkanlar kilitli kışlarda tutuyor mu
    print("endeks", round(time.time() - t0), flush=True)
    E = kosular("ecr", 2020)
    kis = sorted(set(np.unique(E["K"]).tolist()) & set(KIL))
    for N in (E["n"], 93):
        Q = kaynaklar(E, A, N, True)
        out.setdefault("ecr", {})[str(N)] = {"kis": kis, "kosu": int(np.isin(Q["K"], kis).sum()), "set": set_tablosu(Q, N, kis)}
        out.setdefault("ecr_gelistirme", {})[str(N)] = set_tablosu(Q, N, GEL)
    print("ecr", round(time.time() - t0), flush=True)
    Q0, Q1 = kaynaklar(R, A), kaynaklar(R, A, hafta2=ortak_hafta2(E))
    del E
    for ad, kis in (("gelistirme", GEL), ("kilitli", KIL)):
        m = np.isin(Q0["K"], kis)
        for a in ALAN:
            P0, P1 = (birlestir(q["S"][a][:, :, KUL], q["Y"][a], q["K"])[0][m] for q in (Q0, Q1))
            Y = Q0["Y"][a][m]
            e = lambda P, i: ((P[:, i] - Y[:, i]) ** 2).sum(-1)
            out.setdefault("ortak_hafta2", {}).setdefault(ad, {})[a] = {p: dj.fark(e(P1, PEN.index(p)), e(P0, PEN.index(p)), (Y[:, PEN.index(p)] ** 2).sum(-1), Q0["K"][m]) for p in SINAV}
    print("ortak hafta", round(time.time() - t0), flush=True)
    del R, Q0, Q1
    out["gercek_zamanli"] = gercek_zamanli("ge", "gefsr")
    print("ge", round(time.time() - t0), flush=True)
    out["gercek_zamanli"] += gercek_zamanli("ec", "ecr")
    EKLER.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("bitti", round(time.time() - t0), flush=True)


# --- son öğrenme ------------------------------------------------------------------------------------------------------------

SINIR = ["Karar 7 geliştirme ve 7 kilitli kışa dayanır; yedi kışla kurulan aralık olduğundan biraz dar çıkar. 27 karar birlikte alındı: hiçbir kazanç olmasa da bir iki alan ve pencerenin rastlantıyla açılması beklenirdi.",
         "7I'nın seçimleri 2007–2020'nin tamamını görmüştü; 2014–2020 yalnız 7J'nin yeni parçaları için el değmemiş sayılır.",
         "Kazanç 11 üyeli yeniden tahminde ölçüldü. 93 üyeye taşınınca küçülür ve hiçbir 500 hPa penceresinde tek başına kanıtlı kalmaz: köprünün işinin çoğu az üyenin gürültüsünü bastırmaktır.",
         "Temel tahminden iyi olmak iklim ortalamasından iyi olmak değildir: 500 hPa'da 24., 850 hPa'da 26. günden başlayan dönemlerde iki tahminin de kilitli kışlarda iklim ortalamasına üstünlüğü kanıtlanmadı.",
         "Gerçek zamanlı küçük GEFS arşivinde (28 koşu, 3 kış) 500 hPa'nın 26–32 ve 29–35. gününde geliştirilen tahmin temel tahminden kötü çıktı; ECMWF arşivinde (161 koşu) 500 hPa'da fark sıfırdı. Kural gereği bunlar kararı değiştirmedi.",
         "NAO sınamada önce koşu gününden bir gün önceki değeri de görmüştü; sabah o değer henüz yayımlanmamış olur. Sınama yalnız sabah bilinen günlerle ve aralığın tam hesabıyla yinelendi: 500 hPa'nın 24–30. günündeki kazancın alt sınırı +0,02'den −0,15 puana indi ve bu dönem kapatıldı. Öbür kararlar değişmedi. Aday 2007–2013'te bu fazladan günle seçilmişti; seçim yinelenmedi.",
         "850 hPa'nın 26–32. günündeki kazancın alt sınırı sıfıra çok yakındır; bu dönem sınırda sayılmalıdır.",
         "Deniz sıcaklığı bu yıl öğrenmedeki kışların hepsinden uçta olabilir; öyleyse dönem metninde yazılır ve köprü girdiyi öğrenilen aralığın kenarına indirir. 2007–2020 koşularının hiçbirinde deniz bu aralığın dışına çıkmadı: indirmenin tahmini iyileştirdiği kanıtlanmadı, yalnız sınanmamış büyümeyi önler.",
         "Üç ayrı günün koşusundan gelen 93 üye, 93 bağımsız üye değildir: 16–28. günlerde ortalamanın hatası yaklaşık 50 ile 65 bağımsız üyeninki kadardır, bir payın sıradan oynaklıktan ayrılıp ayrılmadığı ise daha az üye varmış gibi sınanmalıdır: Türkiye'ye soğuk ulaşan üye payının kendisi üç örnek günde, 16. günden sonra, 18 ile 24 bağımsız üyeninki kadar oynar (`senaryo7j`), payın arkasındaki sürekli değişken 9 ile 14 üyeninki kadar (`denetim7k.json`).",
         "Temel tahminin 2014–2020'deki parça tablosu kilitten önce hesaplanmıştı; az katsayılı büzmenin o kışlarda daha iyi olduğu orada görülebiliyordu. Seçim yalnız 2007–2013 sayılarıyla yapıldı.",
         "Ardışık haftalar birbirine benzer: 110 kilitli koşu yaklaşık 50 bağımsız örneğe denktir. Aralıklar bu yüzden koşulardan değil kışlardan kurulur.",
         "Her sabah köprünün girdisi 8–14. günün GEFS ve ECMWF karması en iyi tahminidir; öğrenmede yalnız GEFS vardı. Geliştirmede ECMWF'li girdi biraz ekledi, kilitli kışlarda fark sıfırdı."]
_puan_kisa = lambda L: [{k: q[k] for k in ("alan", "pencere", "vade", "bolge", "kis", "kosu", "etkin_kosu", "bagimsiz_kosu", "mse", "acc", "fark")} for q in L]


def hukum(K: list[dict]) -> str:
    AD = {"z500": "500 hPa yüksekliği", "t850": "850 hPa sıcaklığı", "msl": "yer basıncı"}
    say, bas = lambda x: f"{x:.1f}".replace(".", ","), lambda t: ("İ" if t[0] == "i" else t[0].upper()) + t[1:]
    P, bos, g = [], [], [q["kilitli"][0] for q in K if q["acik"]]
    for a in ALAN:
        v, n = sorted((q for q in K if q["alan"] == a and q["acik"]), key=lambda q: q["vade"]), sum(q["alan"] == a for q in K)
        if v:
            P.append(f"{AD[a]} haritasında sınanan {n} dönemin " + ("tamamında" if len(v) == n else f"{len(v)} tanesinde ({', '.join('{}–{}'.format(*q['vade']) for q in v)}. gün)"))
        else:
            bos.append(AD[a])
    # canlı üye sayısında ne kaldığı: 93 üyeye taşınmış kazancın alt sınırı
    KISA, S = {"z500": "500 hPa", "t850": "850 hPa", "msl": "yer basıncı"}, []
    for a in ALAN:
        v = sorted((q for q in K if q["alan"] == a and q["acik"]), key=lambda q: q["vade"])
        k = ["{}–{}".format(*q["vade"]) for q in v if q["kilitli_93"][1] > 0]
        if v:
            S.append(f"{KISA[a]} için " + ("bütün bu dönemlerde kanıtlıdır" if len(k) == len(v) else f"yalnız {' ve '.join(k)}. günlerde kanıtlıdır" if k else "hiçbir dönemde kanıtlı değildir"))
    c = [f"Geliştirilen tahmin 2014–2020 kışlarında {', '.join(P)} temel tahminden iyi çıktı. Kazanç küçüktür: ortalama hata, iklim ortalamasının hatasına oranla {say(min(g))} ile {say(max(g))} puan arasında azaldı. Bu kazanç 11 üyeyle ölçüldü. 93 üyeye göre yeniden hesaplanınca {', '.join(S)}. Bu hesap bütün dönemler için 93 üyeyledir; her sabah 29–35. güne daha az üye yetişir."] if P else ["Geliştirilen tahminin temel tahmine üstünlüğü hiçbir dönemde kanıtlanamadı; temel tahmin sürüyor."]
    return " ".join(c + ([f"{bas(' ve '.join(bos))} için kazanç kanıtlanamadı; orada temel tahmin sürüyor."] if bos and P else []))


def _endeks_ozet(L: list[dict], K: list[dict]) -> dict:
    """Bütün sınamalar sütunlu; "tekrar": aynı endeks, rejim, pencere ve alan hem uzun kayıtta hem GEFS'in üstünde anlamlı ve artı mı? K: kilitli kışlardaki satırlar."""
    k = lambda q: (q["endeks"], q["rejim"], q["pencere"], q["alan"])
    olc = lambda q: q.get("kosullu", q["kazanc"])[0] > 0 and q["kazanc"][0] > 0
    iyi = {t: {k(q) for q in L if q["kaynak"] == t and q["anlamli"] and olc(q)} for t in ("era5", "gefs")}
    ort = iyi["era5"] & iyi["gefs"]
    S = ["kaynak", "endeks", "rejim", "pencere", "alan", "n", "kazanc", "alt", "ust", "kosullu", "kosullu_alt", "kosullu_ust", "p", "anlamli", "tekrar"]
    return {"sinama": len(L), "anlamli": sum(q["anlamli"] for q in L), "tekrarlanan": [dict(zip(("endeks", "rejim", "pencere", "alan"), q)) | {"kilitli": {t: next(({"n": z["n"], "kazanc": z["kazanc"], "p": z["p"]} for z in K if z["kaynak"] == t and k(z) == q), None) for t in ("era5", "gefs")}} for q in sorted(ort)], "tekrarlanan_kosullu": sum(q[1] != "hepsi" for q in ort),
            "sutun": S, "satir": [[q["kaynak"], q["endeks"], q["rejim"], q["pencere"], q["alan"], q["n"], *q["kazanc"], *q.get("kosullu", [None] * 3), q["p"], int(q["anlamli"]), int(k(q) in ort)] for q in L],
            "aciklama": "era5: endeksin tek başına katkısı, 1986–2013, 672 gün. gefs: GEFS ve köprünün üstüne katkısı, 2007–2013, 121 koşu. kazanc: iklim hatasının yüzdesi. kosullu: rejim içindeki kazanç eksi dışındaki. anlamli: Benjamini–Hochberg %10, bütün satırlar birlikte. Az kışlı satırlarda (5–7 kış) p olduğundan küçük çıkar; iki kaydın kışları da örtüşür. Bu yüzden tek kayıtta anlamlı olan hiçbir koşullu katkı kullanılmadı. kilitli: tekrarlananların 2014–2020'deki kazancı."}


def ogren() -> None:
    t0 = time.time()
    E = kod_denetle()
    K, G, X = (json.loads(h.read_text(encoding="utf-8")) for h in (SON_SONUC if "duzeltme_7k" in E else DUZ_SONUC if "duzeltme" in E else KILITLI, OZ / "gelistirme.json", EKLER if EKLER.exists() else OZ / "ekler.json"))
    R0 = s7.era_oku()
    A = s7.sapmalar(R0)
    N0 = lambda k: s7.onceki_normal(R0[k], R0["gun"], R0["kis"])[2024]       # 2004–2023 kışları: canlı hesabın çalışma normaliyle aynı
    son = Islec(Gunler(A, gunler(A), (-7, 0)), 2024)
    V = {"pencere": np.array(PEN), "durum_ad": np.array(list(y.AYAR["kume"])), "durum_boy": np.array(list(y.AYAR["kume"].values())), "uye_say": np.array(u.UYE_SAY), "G": son.G.astype("f4")}
    Tb = {t: s7.taban(t) for t in ("b", "n", "sst")}
    tab = lambda k: Tb["b" if k[0] == "c" else "sst" if k == "n_sst" else "n"]
    V |= {f"sinir_{k}": np.asarray(v, "f8") for k, v in son.sinir.items()} | {"nao_sinir": np.array(nao_siniri(2024)) * float(u.yukle().V["yuk_nao_seri"][0])}      # canlıda da aynı aralık
    for k, v in son.yuk.items():
        V[f"yuk_{k}"], V[f"yukn_{k}"] = (tab(k)[0].T @ v).astype("f4"), (N0(k) @ v).astype("f4")
    V["maske_n_sst"] = Tb["sst"][1]
    ay = A["gun"].astype("M8[M]").astype(int) % 12 + 1
    V["deniz_enb"] = np.float32(np.nanmax(np.sqrt(((A["n_sst"][np.isin(ay, (11, 12, 1, 2))] @ son.yuk["n_sst"]) ** 2).sum(1))))      # 1960–2023 kasım–şubat günlerinin en uç deniz durumu
    g = s7.geri()
    for a in ALAN:
        V[f"desen_{a}"] = (son.M[a] @ g).astype("f4")
    # birleştirme katsayıları: bütün sınanmış koşular
    R = kosular("gefsr", 2020)
    V["katsayi"] = np.zeros((len(u.UYE_SAY), len(PEN), 3, len(KUL)), "f4")
    islec = {}
    for j, N in enumerate(u.UYE_SAY):
        Q = kaynaklar(R, A, N, True, islec=islec)
        for i, a in enumerate(ALAN):
            S = Q["S"][a][:, :, KUL]
            q, h = toplamlar(S, Q["Y"][a])
            q = q - (1 / Q["n"] - 1 / N) * Q["C"][a][:, :, KUL][:, :, :, KUL]
            V["katsayi"][j, :, i] = kat(q.sum(0), h.sum(0))
        if N == Q["n"]:
            P = {a: birlestir(Q["S"][a][:, :, KUL], Q["Y"][a], Q["K"])[0] for a in ALAN}
            o = yayilim_orani(P, Q, np.array(["2027-01-01"], "M8[D]"), dj.TUM)
            V["yayilim"] = np.stack([o[a][0] for a in ALAN], 1).astype("f4")
        print("katsayı", N, round(time.time() - t0), flush=True)
    del R, Q
    # benzerler: her günün son 3 günlük durumu
    I, tum = gunler(A, 1, "10-20", "03-10"), np.arange(len(A["gun"]))
    T, n = Gunler(A, gunler(A), (-y.BENZER["geri"], 0)), y.BENZER["geri"]
    B = []
    for k, m in y.BENZER["kume"].items():
        v = y.yuk(T(k), m)
        V[f"ben_{k}"], V[f"benn_{k}"] = (tab(k)[0].T @ v).astype("f4"), (N0(k) @ v).astype("f4")
        z = np.nan_to_num(A[k]) @ v
        c = np.concatenate([np.zeros((1, m)), np.cumsum(z, 0, dtype="f8")])
        B.append((c[tum] - c[np.maximum(tum - n, 0)]) / n)                # t'nin durumu t−3..t−1 ortalaması
    B = np.concatenate(B, 1)
    kul = np.unique(np.concatenate([I, I - y.BENZER["onceki"]]))
    if (A["gun"][I] - A["gun"][I - y.BENZER["onceki"] - n] != (y.BENZER["onceki"] + n) * G1).any():
        raise ValueError("benzer günlerinin öncesi eksik")
    B = np.where(np.isin(tum, kul)[:, None], B, 0)
    ol = np.abs(B).max(0) / 32000
    V |= {"ben_x": np.rint(B / ol).astype("i2"), "ben_olcek": ol.astype("f4"), "ben_i": I.astype("i4"), "ben_gun": A["gun"].astype("M8[D]").astype("i4")}
    g_ = y.VERI.with_suffix(".yarim")
    with open(g_, "wb") as h:
        np.savez_compressed(h, **V)
    g_.rename(y.VERI)
    # puanlar ve kararlar
    D = K["karar"]
    ek = {(q["arsiv"], q["alan"], q["pencere"]): q for q in X["gercek_zamanli"]}
    for q in D:
        q["gercek_zamanli"] = {t: ek[t, q["alan"], q["pencere"]]["fark"] for t in ("ge", "ec") if (t, q["alan"], q["pencere"]) in ek}
        q["celiski"] = [t for t, v in q["gercek_zamanli"].items() if v[2] < 0]      # ek denetimde kötüleştirdiği arşivler: karar değiştirmez, gösterilir
    ad = "x1, x2 + köprü + NAO"
    out = {"sema": 1, "acik": {a: [q["pencere"] for q in D if q["alan"] == a and q["acik"]] for a in ALAN}, "hukum": hukum(D), "karar": D, "kural": KURAL, "sinir": SINIR, "kilit": {"zaman": E["zaman"], "ozet": E["ozet"], "sinama": E.get("duzeltme", {}).get("ilk_sinama", K["zaman"])} | {k: E[k] for k in ("duzeltme", "duzeltme_7k") if k in E},
           "ayar": y.AYAR, "kaynak": list(y.KAYNAK), "denenen": sum(q["denenen"] for q in AILE), "aile": AILE,
           "puan": {t: _puan_kisa(K[t]["puan"]) for t in ("gelistirme", "kilitli")}, "istanbul_uclu": {t: K[t]["uclu"] for t in ("gelistirme", "kilitli")}, "istanbul_aralik": {t: K[t]["yayilim"] for t in ("gelistirme", "kilitli")},
           "parca": {t: K[t]["set"] for t in ("gelistirme", "kilitli")}, "ecmwf_yeniden": {"gelistirme": {n: {a: v[ad] for a, v in q.items()} for n, q in X["ecr_gelistirme"].items()}, "kilitli": {n: {"kis": q["kis"], "kosu": q["kosu"]} | {a: v[ad] for a, v in q["set"].items()} for n, q in X["ecr"].items()}},
           "ortak_hafta2": X["ortak_hafta2"], "gercek_zamanli": X["gercek_zamanli"], "katsayi": {str(N): {a: {p: np.round(V["katsayi"][j, PEN.index(p), i].astype(float), 2).tolist() for p in SINAV} for i, a in enumerate(ALAN)} for j, N in enumerate(u.UYE_SAY)},
           "yayilim": {a: {p: round(float(V["yayilim"][PEN.index(p), i]), 3) for p in SINAV} for i, a in enumerate(ALAN)}, "kosullu": G["kosullu"], "endeks": _endeks_ozet(G["endeks"], X["endeks"]), "benzer": G["benzer"]}
    y.PUAN.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), default=float), encoding="utf-8")
    print(y.VERI, y.VERI.stat().st_size, y.PUAN.stat().st_size, round(time.time() - t0), flush=True)
    print(out["hukum"])


# --- canlı --------------------------------------------------------------------------------------------------------------------

SATIR = {"ham": "Ham GEFS", "kayma": "Yanlılık düzeltmesi", "sonum": "Normale çekme", "endeks": "NAO", "motor": "Geliştirilen tahmin", "iklim": "2004–2023 kışları ile 1991–2020 farkı"}


class Canli:
    """Bir günün eski ve yeni tahmini; biçim modül başlığında."""

    def __init__(self, gun: str, L: y.Ogrenilen | None = None):
        from araclar import ufuk7i as au
        self.gun, self.C = gun, dj.Canli(gun)
        self.H, self.p, self.L = self.C.H, self.C.p, L or y.yukle(L7=self.C.L)
        self.S = au.durum(gun, self.C.L)[1]
        self.z0, self.hafta2 = self.L.bugun(self.S), {a: self.C.hesap(y.AYAR["kaynak"], a)["orta"] for a in ALAN}
        self.z = self.L.kopru_durumu(self.hafta2, self.z0)
        self.sinir = self.L.sinir_bilgi(self.z0, self.hafta2, self.p)
        self._c = {}

    def tahmin(self, ad: str, alan: str) -> dict:
        if (ad, alan) in self._c:
            return self._c[ad, alan]
        x = self.C.ayristir(ad, alan)
        ik, pa = x["parca"]["iklim"], {k: v.astype("f8") for k, v in x["parca"].items()}
        o = {"pencere": ad, "alan": alan, "vade": list(u.PENCERE[ad]), "eski": x["harita"], "aday": None, "yeni": x["harita"], "acik": False, "sd_eski": x["R"]["sd"], "sd_yeni": x["R"]["sd"], "sd_aday": None, "N": x["N"], "parca": pa | {"motor": np.zeros(y.BIC)}, "parca_aday": None, "ic": None, "katsayi": None, "_R": x["R"], "_iklim": ik}
        if ad in y.YENI:
            N = x["N"].get("gefs") or max(x["N"].values())
            q = self.L.yeni(alan, ad, x["duz"], N, self.z, self.p)
            c = self.L.yayilim(alan, ad)
            o |= {"aday": q["orta"] + ik, "parca_aday": pa | {"motor": q["orta"].astype("f8") - x["orta"]}, "ic": q["parca"] | {"iklim": ik}, "katsayi": q["katsayi"], "sd_aday": x["R"]["sd"] * c, "yayilim": c}
            if self.L.acik(alan, ad):
                o |= {"acik": True, "yeni": o["aday"], "parca": o["parca_aday"], "sd_yeni": o["sd_aday"]}
        self._c[ad, alan] = o
        return o

    def kosu_uye(self, ad: str, alan: str = "t850", tur: str = "kutu") -> dict:
        """GEFS havuzunun etkin üye sayıları (`ufuk7j.etkin_uye`): canlı ağırlıklar, yetişen koşular ve her koşunun kendi vadesiyle."""
        w = self.tahmin(ad, alan)["_R"]["agirlik"]["gefs"][::31]
        g = np.nonzero(w > 0)[0]
        a, b = u.PENCERE[ad]
        return y.etkin_uye((a + g[0], b + g[0]), g - g[0], 31, w[g] / w[g[0]], alan, tur) | {"gecikme": g.tolist()}

    def uyeler(self, ad: str, alan: str, hangi: str = "yeni") -> tuple[np.ndarray, np.ndarray]:
        """Üyeler `Hazne` sırasında ([225] = 124 GEFS, IFS, AIFS); pencereye yetişmeyen üye NaN ve ağırlığı 0. Yeni üyeler: eski üyelerin ortalamadan farkı × yayılım çarpanı + yeni ortalama."""
        o, X, w = self.tahmin(ad, alan), np.full((self.H.n, *y.BIC), np.nan, "f4"), np.zeros(self.H.n)
        for k, v in o["_R"]["uye"].items():
            X[self.H.dilim[k]], w[self.H.dilim[k]] = v, o["_R"]["agirlik"][k]
        if hangi == "eski" or hangi == "yeni" and not o["acik"]:
            return X + o["_iklim"], w
        if o["aday"] is None:
            raise ValueError(f"{ad}: aday yok")
        return (X - o["_R"]["orta"]) * o["yayilim"] + o["aday"], w

    def ayrisma(self, ad: str, alan: str, hangi: str = "yeni") -> list[dict]:
        """hangi: "yeni" (kapalıysa Yeni motor satırı 0) ya da "aday". Üç yer; satırların toplamı haritadaki sayıdır."""
        o, out = self.tahmin(ad, alan), []
        P, X = (o["parca"], o["yeni"]) if hangi == "yeni" else (o["parca_aday"], o["aday"])
        A = dict(SATIR) if set(o["N"]) == {"gefs"} else SATIR | {"ham": "Ham modeller"}
        for b, yer in (("istanbul", "İstanbul"), ("avrupa", "Avrupa–Türkiye ortalaması"), ("harita", "Harita ortalaması")):
            w = dj.bolge_agirligi(b)
            q = {"pencere": ad, "vade": o["vade"], "alan": alan, "birim": dj.BIRIM[alan], "yer": yer, "bolge": b, "acik": o["acik"], "hangi": hangi, "satir": [{"kimlik": k, "ad": A[k], "deger": dj.yv(w @ P[k].ravel(), 3)} | ({"rms": dj.yv(dj.rms(P[k], b), 3)} if b != "istanbul" else {}) for k in A], "toplam": dj.yv(w @ X.ravel(), 3)}
            if abs(sum(float(w @ P[k].ravel()) for k in A) - float(w @ X.ravel().astype("f8"))) > 2e-3:
                raise ValueError("ayrışma toplanmıyor")
            out.append(q)
        return out

    def nokta(self, ad: str, alan: str, hangi: str = "yeni", la: float = f.IST[0], lo: float = f.IST[1]) -> dict:
        """Noktada ortalama ve üyelerin ağırlıklı 10–90 aralığı."""
        X, w = self.uyeler(ad, alan, hangi)
        m = w > 0
        v = f.nokta(X[m], la, lo)
        i = np.argsort(v)
        c = (np.cumsum(w[m][i]) - w[m][i] / 2) / w[m].sum()
        o = self.tahmin(ad, alan)
        return {"deger": round(float(f.nokta(o["yeni" if hangi == "yeni" else hangi][None], la, lo)[0]), 2), "p10": round(float(np.interp(.1, c, v[i])), 2), "p90": round(float(np.interp(.9, c, v[i])), 2)}


def tahmin(gun: str, pencere: str, alan: str) -> dict:
    return Canli(gun).tahmin(pencere, alan)


def ist_seri(A: dict | None = None) -> dict:
    """{"gun", alan: arşiv günlerinin İstanbul sapması}; A verilmezse küçük kayıttan (`sabah35.tohum7j`), o yoksa bütün arşivden."""
    k = OZ / "benzer_ist.npz"
    if A is None and k.exists():
        return dict(np.load(k))
    A, gi = A or era(2023), s7.geri() @ dj.bolge_agirligi("istanbul")
    return {"gun": A["gun"]} | {a: A[f"c_{a}"] @ gi for a in ALAN}


def benzer_tablo(gun: str, n: int = 10, C: Canli | None = None, A: dict | None = None) -> dict:
    """Canlı günün geçmiş benzerleri: harita ve önceki haftanın gelişim yönü birlikte. 30 benzerin (her biri ayrı kıştan) özeti ve en yakın n'i.

    liste: {"gun", "uzaklik", "harita", "gidis_benzerligi" (−1..1), "agirlik", "rejim": [o gün etkin rejimler], "sonra": {"7": cümle}, "sonra_sayi": {"7": {"ilk", "son", "istanbul": {z500n, t850n, msln}, "rejim": [..]}}}; d. gün ortalı 7 günlük hafta.
    donem: her vadede 30 benzerin ağırlıklı ortalaması ve payları ile aynı takvimin bütün yıllardaki payı: {"7": {"istanbul": {"t850n": [ort, p10, p90]}, "rejim": [{"tur", "ad", "pay", "normal"}]}}. Bu paylar tahmin değildir: `beceri` 14. günden sonra sıfıra yakındır."""
    from havadrm.analysis import rejim7j as r7
    C, ist = C or Canli(gun), ist_seri(A)
    B, g = C.L.benzer(C.S, gun, 30), ist["gun"].astype("M8[D]")
    with np.load(OZ / "rejim_era.npz", allow_pickle=False) as z:
        rg, tur, var, rk = z["gun"].astype("M8[D]"), [str(t) for t in z["tur"]], z["var"], z["kis"]
    tj = [j for j, t in enumerate(tur) if t not in ("gron_sirt", "isk_sirt", "ural_sirt")]      # aynı bölgenin blokajıyla çakışan sırtlar yazılmaz
    w = np.array([b["agirlik"] for b in B])
    w, L, S, RV = w / w.sum(), [], {d: {a: [] for a in ALAN} for d in BGUN}, {d: [] for d in BGUN}
    for b in B:
        t = np.datetime64(b["gun"], "D")
        i, j = int(np.searchsorted(g, t)), int(np.searchsorted(rg, t))
        q = {"gun": b["gun"], "uzaklik": b["uzaklik"], "harita": b["harita"], "gidis_benzerligi": b["gidis"], "agirlik": b["agirlik"], "rejim": [r7.AD[tur[k]] for k in tj if var[j - 3:j, k].sum() >= 2], "sonra": {}, "sonra_sayi": {}}
        for d in BGUN:
            e, h = slice(i + d - 3, i + d + 4), var[j + d - 3:j + d + 4]
            v = {f"{a}n": round(float(ist[a][e].mean()), 1) + 0.0 for a in ALAN}
            rj = [r7.AD[tur[k]] for k in tj if h[:, k].sum() >= 4]
            for a in ALAN:
                S[d][a].append(v[f"{a}n"])
            RV[d].append(h.mean(0))
            q["sonra_sayi"][str(d)] = {"ilk": str(t + (d - 3) * G1), "son": str(t + (d + 3) * G1), "istanbul": v, "rejim": rj}
            q["sonra"][str(d)] = ("İstanbul'da 850 hPa sıcaklığı normale yakın" if abs(v["t850n"]) < .5 else f"İstanbul'da 850 hPa sıcaklığı normalden {abs(v['t850n']):.1f} °C {'soğuk' if v['t850n'] < 0 else 'sıcak'}".replace(".", ",")) + (f"; {', '.join(rj)}" if rj else "")
        L.append(q)
    D, ozet = np.datetime64(gun, "D"), {}
    yg = u.yilgun(rg)
    for d in BGUN:
        yk = np.abs((yg - u.yilgun(np.array([D + d * G1]))[0] + 183) % 365.25 - 183) <= 13
        nor, pay = 100 * var[yk].mean(0), 100 * (w @ np.array(RV[d]))
        def ar(a):
            x = np.array(S[d][a])
            i = np.argsort(x)
            c = np.cumsum(w[i]) - w[i] / 2
            return [round(float(q), 1) + 0.0 for q in (w @ x, np.interp(.1, c, x[i]), np.interp(.9, c, x[i]))]
        ozet[str(d)] = {"ilk": str(D + (d - 3) * G1), "son": str(D + (d + 3) * G1), "istanbul": {f"{a}n": ar(a) for a in ALAN}, "soguk_pay": round(100 * float(w @ (np.array(S[d]["t850"]) <= -2))), "rejim": [{"tur": tur[k], "ad": r7.AD[tur[k]], "pay": round(float(pay[k])), "normal": round(float(nor[k]))} for k in tj]}
    P = C.L.puan.get("benzer", {}).get("tablo", {})
    return {"gun": gun, "yontem": "Benzerlik iki ölçüyle bulundu: son 3 günün haritası (500 hPa, 850 hPa sıcaklığı, yer basıncı, 50 hPa) ve önceki haftadan bu yana değişim yönü. 1960–2023 kışları tarandı, her kıştan en çok bir gün alındı.", "n": len(B), "etkin": round(1 / float((w ** 2).sum()), 1), "liste": L[:n], "donem": ozet,
            "beceri": {k: P.get(k) for k in ("yalnız harita", "harita ve gelişim yönü", "gelişim yönünün eklediği", "köprü işleci (gözlemden)")}, "not": "Benzerler tahmine girmez. 1991–2013 kışlarında benzerlerin ortalaması 14. güne ortalı haftada hatayı yüzde yarımdan az azalttı, 21. günden itibaren kazanç kanıtlanmadı. Gelişim yönünü eklemek hiçbir vadede ölçülebilir kazanç getirmedi."}


def canli(*G: str) -> None:
    """Özet: açık pencerelerde ve takvim haftalarında İstanbul ve harita değişimi."""
    for gun in G or tuple(dj.GUN):
        C = Canli(gun)
        for ad in dict.fromkeys((*dj.gun_ayari(gun)[1], "h3", "h4", "h5")):
            for a in ALAN:
                o = C.tahmin(ad, a)
                if o["aday"] is None:                                     # sınanmamış pencere: yalnız eski motor
                    continue
                e = o["aday"] - o["eski"]
                print(gun, ad, a, "AÇIK  " if o["acik"] else "kapalı", "eski", C.nokta(ad, a, "eski"), "aday", C.nokta(ad, a, "aday"), "| harita rms eski", round(dj.rms(o["eski"]), 2), "aday", round(dj.rms(o["aday"]), 2), "fark", round(dj.rms(e), 2), "bağıntı", round(dj.ic(o["eski"], o["aday"]) / dj.rms(o["eski"]) / dj.rms(o["aday"]), 2), o["katsayi"])
        T = benzer_tablo(gun, C=C)
        (OZ / f"benzer_{gun}.json").write_text(json.dumps(T, ensure_ascii=False), encoding="utf-8")
        print(gun, T["etkin"], [(q["gun"], q["uzaklik"], q["gidis_benzerligi"]) for q in T["liste"][:5]], {d: q["istanbul"]["t850n"] for d, q in T["donem"].items()}, flush=True)


if __name__ == "__main__":
    is_, ek = sys.argv[1], sys.argv[2:]
    globals()[{"gelistir": "gelistir", "kilitle": "kilitle", "kilitli": "kilitli", "duzelt": "duzelt", "duzelt7k": "duzelt7k", "ekler": "ekler", "ogren": "ogren", "canli": "canli"}[is_]](*ek)
