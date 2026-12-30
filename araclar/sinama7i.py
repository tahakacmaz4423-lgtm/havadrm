"""7I 35 gün çekirdeğinin öğrenmesi ve geçmiş sınaması. Ağ yok: `.cache/7i_ufuk` (E1/E2 arşivleri) ve `.cache/7g` okunur; elle çalışır, kaldığı yerden sürer.

    python -m araclar.sinama7i indirge [era|e00|gefsr|ecr|ec|ge ...]   alanlar → sabit tabanda katsayılar (`.cache/7i_ufuk/ogren`)
    python -m araclar.sinama7i durum        yalnız atmosfer durumundan tahmin: bloklar, benzerler (ERA5, 1986–2022 kışları)
    python -m araclar.sinama7i ogren        model + durum birleşimi, puanlar, öğrenilen dosyalar

Sızıntı: sınanan kış w'nin normali, sapması, bileşenleri, benzer havuzu ve bütün katsayıları yalnız w'den önce biten kışlardandır (`ufuk7i.egitim_maskesi`).
Alanların indirgendiği taban veriden değil geometridendir (uzaklıkla azalan bir eş değişinti işlevinin öz vektörleri); hiçbir kışı bilmez.
Gerçek: tahminler için ERA5 00 UTC anları (`.cache/7g/era`), durum ve benzerler için ERA5 günlük ortalamaları (ardışık iki günün ortalaması 00 UTC'ye ortalanır).
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from araclar import sinama7g as s7g
from havadrm.analysis import durum7i as d7, fizik7g as f, ufuk7i as u

KOK = Path(".cache/7i_ufuk")
OZ = KOK / "ogren"
R = 250                                                                   # taban boyu: günlük değişintinin z500 %99,5, t850 %95,7, msl %98,8'i (2004 ve 2010 kışları)
KM = 6371.0


# --- veriden bağımsız taban ------------------------------------------------------------------------------

def _yon(la, lo) -> np.ndarray:
    a, o = np.radians(la), np.radians(lo)
    return np.stack([np.cos(a) * np.cos(o), np.cos(a) * np.sin(o), np.sin(a)], -1)


def _izgara(tur: str) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    if tur == "b":
        la, lo, m = f.LA, f.LO, None
    elif tur == "sst":
        la, lo, m = d7.SLA, d7.SLO, np.load(OZ / "sst_maske.npy")
    else:
        la, lo, m = d7.NLA, d7.NLO, d7.kara() & (d7.NLA >= 25)[:, None] & (d7.NLO <= 180) if tur == "kar" else None
    A, O = (q.ravel() for q in np.meshgrid(la, lo, indexing="ij"))
    m = np.ones(len(A), bool) if m is None else m.ravel()
    k = np.sqrt(np.maximum(np.cos(np.radians(A)), 1e-3))
    return _yon(A, O)[m], (k / np.sqrt((k[m] ** 2).mean()))[m], m


BOY = {"b": (400, R), "n": (600, R), "sst": (1000, 120), "kar": (500, 100)}


def taban(tur: str) -> tuple[np.ndarray, np.ndarray]:
    """→ (T [r, nokta] ağırlıklı alandan katsayıya, nokta maskesi). Katsayı = (alan[maske]) @ T.T; T ağırlığı içerir."""
    h = OZ / f"taban_{tur}.npz"
    if not h.exists():
        OZ.mkdir(parents=True, exist_ok=True)
        p, k, m = _izgara(tur)
        L, r = BOY[tur]
        d = 2 * KM * np.arcsin(np.clip(np.sqrt(np.maximum(2 - 2 * p @ p.T, 0)) / 2, 0, 1))
        from scipy.linalg import eigh
        n = len(k)
        _, v = eigh(np.exp(-(d / L) ** 2 / 2) * k[:, None] * k[None], subset_by_index=(n - r, n - 1))
        np.savez(h, v=v[:, ::-1].T.astype("f4"), k=k.astype("f4"), m=m)
    z = np.load(h)
    return z["v"] * z["k"], z["m"]


def indir(x: np.ndarray, T: np.ndarray, m: np.ndarray) -> np.ndarray:
    return x.reshape(*x.shape[:-2], -1)[..., m] @ T.T


# --- indirgeme -------------------------------------------------------------------------------------------

def _yaz(h: Path, **X) -> None:
    g = h.with_suffix(".yarim")
    with open(g, "wb") as q:
        np.savez(q, **X)
    g.rename(h)


def _era(s: int) -> str:
    z = d7.oku(KOK / "era" / f"{s}.npz")
    out = {"gun": z["gun"].astype("M8[D]")}
    Tb, Tn = taban("b"), taban("n")
    il, io = np.searchsorted(-d7.NLA, -f.LA), np.searchsorted(d7.NLO, f.LO % 360)
    for a in u.ALAN:
        out[f"c_{a}"] = indir(z[a][:, il][:, :, io], *Tb)
    for a in d7.N_ALAN:
        out[f"n_{a}"] = indir(z[a], *Tn)
    for a in ("sst", "kar"):
        x = z[a]
        out[f"n_{a}"] = indir(np.nan_to_num(np.sqrt(np.maximum(x, 0)) if a == "kar" else x), *taban(a))
    out |= {k: v for k, v in u.seriler(z).items()} | {k: z[k] for k in d7.SERI}
    _yaz(OZ / "era" / f"{s}.npz", **out)
    return f"era {s}"


def _e00(p: Path) -> dict:
    T = taban("b")
    with np.load(p) as z:
        return {"gun": z["gun"].astype("M8[D]")} | {a: indir(s7g.ac(z, a), *T) for a in u.ALAN}


def _tahmin(p: Path) -> str:
    tur, T = p.parent.name, taban("b")
    with np.load(p) as z:
        X = {a: s7g.ac(z, a) for a in u.ALAN if a in z.files}
        kosu = z["kosu"].astype("M8[D]") if tur == "ecr" else np.array([f"{p.stem[:4]}-{p.stem[4:6]}-{p.stem[6:]}"], "M8[D]")
    if tur != "gefsr":
        X = {a: x[..., 1:, :, :] for a, x in X.items()}                   # öbür arşivler 0. günden başlar
    ek = {}
    if tur == "gefsr":
        for a, x in X.items():
            y = np.rint((x.mean(0).reshape(35, -1) - (1000 if a == "msl" else 0)) * s7g.CARPAN[a])
            ek[f"o_{a}"] = np.where(np.isfinite(y), y, -32768).astype("i2")
    _yaz(OZ / tur / f"{p.stem}.npz", kosu=kosu, **ek, **{a: indir(x if tur == "ecr" else x[None], *T).astype("f4") for a, x in X.items()})
    return f"{tur} {p.stem}"


def indirge(*tur: str, surec: int = 2) -> None:
    OZ.mkdir(parents=True, exist_ok=True)
    if not (OZ / "sst_maske.npy").exists() and "era" in tur:
        P = sorted((KOK / "era").glob("*.npz"))
        np.save(OZ / "sst_maske.npy", np.all([np.isfinite(d7.oku(p, ["sst"])["sst"]).all(0) for p in P[::6]], 0))
    for t in {"b", "n", "sst", "kar"} if "era" in tur else {"b"}:
        taban(t)
    with ProcessPoolExecutor(surec) as ex:
        for t in tur:
            (OZ / t).mkdir(exist_ok=True)
            if t == "e00":
                L = list(ex.map(_e00, sorted((s7g.KOK / "era").glob("*.npz"))))
                i = np.argsort(np.concatenate([q["gun"] for q in L]), kind="stable")
                _yaz(OZ / "e00.npz", **{a: np.concatenate([q[a] for q in L])[i] for a in L[0]})
                continue
            P = [p for p in sorted(((KOK if t in ("era", "gefsr") else s7g.KOK) / t).glob("[12]*.npz")) if ".y" not in p.name and not (OZ / t / p.name).exists()]
            for i, r in enumerate(ex.map(_era if t == "era" else _tahmin, [int(p.stem) for p in P] if t == "era" else P)):
                if i % 20 == 0:
                    print(r, flush=True)


# --- durum satırları -------------------------------------------------------------------------------------

ILK_SINAMA = 1986
HEDEF_K = u.HEDEF                                                              # hedef bileşen sayısı; kalanı "kalan" dilimi
PEN = list(u.PENCERE)
ENDEKS = {"ao": ("ao",), "nao": ("nao",), "pna": ("pna",), "mjo": ("rmm1", "rmm2"), "enso": ("nino34",), "qbo": ("u50eq",)}
# blok: (alan katsayıları → bileşen sayısı, seriler)
BLOK = {"z500": ({"n_z500": 15}, ()), "yakin": ({"c_z500": 15}, ()), "t850": ({"n_t850": 10}, ()), "msl": ({"n_msl": 10}, ()),
        "vorteks": ({"n_z50": 6}, ("u50_60",)), "jet": ({"n_u250": 10}, ()), "blokaj": ({}, tuple(f"blok_{k}" for k in u.BLOK_DILIM)), "basinc": ({}, tuple(f"kutu_{k}" for k in u.KUTU)),
        "sst": ({"n_sst": 8}, ()), "kar": ({"n_kar": 6}, ()), **{k: ({}, v) for k, v in ENDEKS.items()}}
AD = {"z500": "500 hPa (yarıküre)", "yakin": "500 hPa (Atlantik–Avrupa)", "t850": "850 hPa sıcaklık", "msl": "yer basıncı", "vorteks": "polar vorteks", "jet": "250 hPa jet", "blokaj": "blokaj sürekliliği",
      "basinc": "Atlantik–Avrupa–Sibirya basınç kutuları", "sst": "deniz sıcaklığı", "kar": "Avrasya karı", "ao": "AO", "nao": "NAO", "pna": "PNA", "mjo": "MJO", "enso": "ENSO", "qbo": "QBO"}


def era_oku() -> dict[str, np.ndarray]:
    """Bütün kışlar art arda; endeksler gün eksenine oturtulur. Mevsim içinde günler ardışıktır."""
    L = [dict(np.load(p)) for p in sorted((OZ / "era").glob("*.npz"))]
    E = {k: np.concatenate([q[k] for q in L]) for k in L[0]}
    z = np.load(KOK / "endeks.npz")
    g = z["gun"].astype("M8[D]")
    i = (E["gun"] - g[0]).astype(int)
    for k in ("ao", "nao", "pna", "rmm1", "rmm2"):
        E[k] = z[k][i]
    E["kis"] = u.kis(E["gun"])
    return E


def onceki_normal(c: np.ndarray, gun: np.ndarray, kislar: np.ndarray, n: int = u.NORMAL_KIS) -> dict[int, np.ndarray]:
    """{kış: harmonik katsayılar} her kış için yalnız ondan önceki n kıştan. İlk n kış ortak ilk normali kullanır; onlar hiçbir zaman sınanmaz."""
    K = np.unique(kislar)
    out = {}
    for s in (*K, K[-1] + 1):
        a = max(s, K[0] + n)
        m = (kislar < a) & (kislar >= a - n) & np.isfinite(c.reshape(len(c), -1)).all(1)
        out[int(s)] = np.linalg.lstsq(u.harmonik(gun[m]), c[m], rcond=None)[0] if m.sum() > 200 else np.full((5, *c.shape[1:]), np.nan)
    return out


def sapmala(c, gun, kislar, N) -> np.ndarray:
    H, out = u.harmonik(gun), np.empty_like(c, "f4")
    for s in np.unique(kislar):
        m = kislar == s
        out[m] = c[m] - H[m] @ N[int(s)]
    return out


def sapmalar(E: dict) -> dict:
    g, K = E["gun"], E["kis"]
    return {"gun": g, "kis": K} | {k: sapmala(v, g, K, onceki_normal(v, g, K)) if k not in ("rmm1", "rmm2") else v for k, v in E.items() if k not in ("gun", "kis")}


def gelisim(A: dict, i: np.ndarray, alan: str) -> np.ndarray:
    """Dizindeki D'lerin (herhangi bir biçimde i) sonraki 38 günü: D+d 00 UTC'ye ortalanmış sapma, d = 1..38."""
    c = A[f"c_{alan}"]
    return (c[i[..., None] + np.arange(1, 39)] + c[i[..., None] + np.arange(0, 38)]) / 2


def satirlar(A: dict, adim: int = 5, ilk: str = "11-01", son: str = "02-28", yalniz=None, hedef: bool = True) -> dict:
    """Koşu günü D başına bir satır: durum (D−7..D−1 ortalama sapması) ve hedefler (`gelisim`)."""
    g, K = A["gun"], A["kis"]
    I = []
    for s in np.unique(K):
        j = np.nonzero(K == s)[0]
        a = np.datetime64(f"{s - 1}-{ilk}")
        for x in j if yalniz is None else j[np.isin(g[j], yalniz)]:
            d = (g[x] - a).astype(int)
            if x - 7 >= j[0] and x + 38 <= j[-1] and (yalniz is not None or d >= 0 and d % adim == 0 and g[x] <= np.datetime64(f"{s}-{son}")):
                I.append(x)
    I = np.array(I)
    with np.errstate(invalid="ignore"):
        S = {k: v[I[:, None] + np.arange(-7, 0)].mean(1) for k, v in A.items() if k not in ("gun", "kis", "c_t850", "c_msl")}
    return {"D": g[I], "kis": K[I], "S": S, "i": I} | ({"Y": {a: pencerele(gelisim(A, I, a)) for a in u.ALAN}} if hedef else {})


def pencerele(Y: np.ndarray) -> np.ndarray:
    """[satır, gün 1.., r] → [satır, pencere, r]"""
    return np.stack([Y[:, a - 1:b].mean(1) for a, b in u.PENCERE.values()], 1)


def bloklar(S: dict, egitim: np.ndarray) -> tuple[dict[str, np.ndarray], dict]:
    """Blok katsayıları [satır, n], toplam değişintisi 1. Bileşenler ve ölçekler yalnız `egitim` satırlarından. Eksik seri 0 (bilgi yok) sayılır.

    → (bloklar, canlıda gereken {blok: [(ad, V, ölçek)]})"""
    P, L = {}, {}
    for b, (al, se) in BLOK.items():
        X, q = [], []
        for a, n in al.items():
            x = S[a]
            w, v = u.eof(np.cov(x[egitim].T.astype("f8")), n)
            X.append(x @ v.T / np.sqrt(w.sum()))
            q.append((a, v / np.sqrt(w.sum())))
        if se:
            x = np.stack([S[k] for k in se], 1)
            sd = np.sqrt(np.nanmean(x[egitim] ** 2, 0))
            X.append(np.nan_to_num(x / sd) / np.sqrt(len(se)))
            q.append((se, 1 / sd / np.sqrt(len(se))))
        X = np.concatenate(X, 1)
        P[b] = X / np.sqrt(len(q))
        L[b] = q
    return P, L


def bol(P: dict, i) -> dict:
    return {k: v[i] for k, v in P.items()}


def hedef_bilesen(Y: np.ndarray, egitim: np.ndarray) -> np.ndarray:
    """Hedef bileşenler: yedi günlük pencerelerin (s8..s29) öğrenme satırlarındaki eş değişintisinden; bütün taban döndürülür [r, r], değişintiye göre sıralı."""
    j = [i for i, p in enumerate(PEN) if p[0] == "s"][::3]
    X = Y[egitim][:, j].reshape(-1, Y.shape[-1]).astype("f8")
    return u.eof(X.T @ X / len(X), Y.shape[-1])[1].astype("f4")


def beceri(e2: np.ndarray, y2: np.ndarray, kislar: np.ndarray) -> list[float]:
    """[1 − Σe²/Σy², %5, %95]"""
    T = np.stack([e2, y2], 1)
    o = lambda q: 1 - q[..., 0] / q[..., 1]
    return [round(float(x), 4) for x in (o(T.sum(0)), *u.aralik(T, kislar, o))]


def kazanc(e2: np.ndarray, t2: np.ndarray, y2: np.ndarray, kislar: np.ndarray) -> list[float]:
    """Tabana göre MSE becerisi kazancı [(Σt² − Σe²)/Σy², %5, %95]"""
    T = np.stack([e2, t2, y2], 1)
    o = lambda q: (q[..., 1] - q[..., 0]) / q[..., 2]
    return [round(float(x), 4) for x in (o(T.sum(0)), *u.aralik(T, kislar, o))]


# --- yalnız durumdan tahmin: doğrusal ve benzerler ---------------------------------------------------------

DOLASIM = ("z500", "yakin", "t850", "msl")
OLCUT = ("o11", "h3", "h4", "h5")                                         # uzaklık ağırlıkları bu bantların sonucundan öğrenilir
KUME = {"dolasim": DOLASIM, "hepsi": tuple(BLOK)} | {f"yalniz_{b}": (b,) for b in BLOK if b not in DOLASIM} | {f"arti_{b}": (*DOLASIM, b) for b in BLOK if b not in DOLASIM} | {f"eksi_{b}": tuple(q for q in BLOK if q != b) for b in BLOK if b not in DOLASIM}
# (uzaklık, benzer sayısı, ağırlığın uzaklık ölçeği). "ongoru": bloklar, doğrusal tahminde sonrasını ne kadar etkiliyorsa o kadar sayılır (iki günün 11–35. gün öngörüleri arasındaki fark)
AYAR_B = [("dolasim", 30, 1.0), ("esit", 30, 1.0), ("ogrenilen", 10, 1.0), ("ogrenilen", 30, 1.0), ("ogrenilen", 30, 1e9), ("ongoru", 10, 1.0), ("ongoru", 30, 1.0), ("ongoru", 30, .5), ("ongoru", 30, 1e9)]
TAM = ("dolasim", "hepsi", "yalniz_nao", "yalniz_ao", "yalniz_mjo", "yalniz_vorteks")                                                # bütün pencerelerde hesaplanan kümeler; öbürleri yalnız KISA pencerelerde
KISA = ("s8", "o11", "h3", "h4", "h5")


def uzaklik_agirligi(P: dict, Y: np.ndarray, D: np.ndarray, K: np.ndarray, j: np.ndarray) -> np.ndarray:
    """Blok ağırlıkları (≥0, toplamı 1): iki geçmiş günün sonraki gelişimleri arasındaki farkı, durumları arasındaki blok uzaklıkları ne kadar açıklıyor? Yalnız öğrenme satırları (j)."""
    from scipy.optimize import nnls
    X = u.blok_uzaklik(bol(P, j), bol(P, j)).reshape(len(P), -1)
    y = sum(((q[:, None] - q[None]) ** 2).sum(-1) / ((q ** 2).sum(-1).mean() * 2) for q in np.moveaxis(Y[j], 1, 0)).ravel() / Y.shape[1]
    d = u.yilgun(D[j])
    m = ((np.abs((d[:, None] - d[None] + 183) % 365.25 - 183) <= u.KOMSU_GUN) & (K[j][:, None] < K[j][None])).ravel()
    A = np.concatenate([X[:, m], np.ones((1, m.sum()), "f4")]).astype("f8")
    o = nnls(A @ A.T, A @ y[m], maxiter=1000)[0][:-1]
    return o / o.sum() if o.sum() > 0 else np.ones(len(P)) / len(P)


GUNLER = (7, 14, 21, 28, 35)                                              # benzerlerin tek başına sınandığı günler: tek gün ve o güne ortalı yedi gün


def gunle(Y: np.ndarray) -> np.ndarray:
    """[..., 38 gün, r] → [..., 10, r]: 7/14/21/28/35. gün, sonra aynı günlere ortalı 7 günlük ortalamalar."""
    return np.stack([Y[..., d - 1, :] for d in GUNLER] + [Y[..., d - 4:d + 3, :].mean(-2) for d in GUNLER], -2)


def _durum_kis(w: int, A: dict, T: dict, H: dict, Q: dict | None = None, kumeler: dict = KUME) -> dict:
    """Bir kışın sınaması; öğrenmenin tamamı w'den önceki kışlardan. T: 5 günde bir satır (öğrenme ve sınama), Q: arşiv koşularının günleri (yalnız tahmin), H: benzer havuzu."""
    X = [T, H] if Q is None else [T, Q, H]
    n, nh = len(T["D"]), sum(len(q["D"]) for q in X[:-1])
    K = np.concatenate([q["kis"] for q in X])
    D = np.concatenate([q["D"] for q in X])
    eg = u.egitim_maskesi(T["kis"], w)
    te = np.nonzero((K == w) & (np.arange(len(K)) < nh))[0]
    P, yuk = bloklar({k: np.concatenate([q["S"][k] for q in X]) for k in T["S"]}, np.concatenate([eg, np.zeros(len(K) - n, bool)]))
    V = np.stack([hedef_bilesen(T["Y"][a], eg) for a in u.ALAN])
    VK = V[:, :HEDEF_K]
    Z = np.stack([T["Y"][a] @ VK[i].T for i, a in enumerate(u.ALAN)], 2)  # [satır, pencere, alan, bileşen]
    kisa = [PEN.index(b) for b in KISA]
    out = {"w": w, "D": D[te], "kendi": te < n, "V": V, "dog": {}, "ben": {}, "ben_gun": {}, "yuk": yuk}
    for ad, B in kumeler.items():
        x = np.concatenate([P[b] for b in B], 1).astype("f8")
        z = Z if ad in TAM else Z[:, kisa]
        b, c = u.sirt(x[:n][eg], z[eg].reshape(eg.sum(), -1), T["kis"][eg], np.repeat(np.arange(z.shape[1] * 3), HEDEF_K))
        out["dog"][ad] = (x[te] @ b).reshape(len(te), *z.shape[1:]).astype("f4")
        if ad in TAM:
            out.setdefault("B", {})[ad] = b.astype("f4")
    jb = [PEN.index(b) for b in OLCUT]
    og = uzaklik_agirligi(bol(P, slice(0, n)), Z[:, jb][..., :15].reshape(n, 3 * len(jb), 15), T["D"], T["kis"], np.nonzero(eg)[0][::2])
    O = {"dolasim": np.array([b in DOLASIM for b in P]) / 4, "esit": np.ones(len(P)) / len(P), "ogrenilen": og}
    out["omega"] = og
    dd = u.blok_uzaklik(bol(P, te), bol(P, slice(nh, None)))
    O = {o: np.tensordot(om, dd, 1) for o, om in O.items()}
    x = np.concatenate(list(P.values()), 1).astype("f8")
    W, olc = u.ongoru_uzayi(out["B"]["hepsi"].reshape(-1, len(PEN), 3, HEDEF_K)[:, jb], x[:n][eg])
    out["ongoru"] = (W, olc)
    O["ongoru"] = u.blok_uzaklik({"o": x[te] @ W}, {"o": x[nh:] @ W})[0]
    for o, uz in O.items():
        sec = [u.benzer_sec(uz[q], D[t], H["D"], 30, w) for q, t in enumerate(te)]
        for i, ad in enumerate(u.ALAN):
            G = [gelisim(A, H["i"][k], ad) @ VK[i].T for k, _ in sec]
            for oo, m, h in AYAR_B:
                if oo == o:
                    for ne, f_, nb in (("ben", pencerele, len(PEN)), ("ben_gun", gunle, 10)):
                        q = out[ne].setdefault((o, m, h), np.zeros((len(te), nb, 3, HEDEF_K), "f4"))
                        for r, (g, (_, d)) in enumerate(zip(G, sec)):
                            q[r, :, i] = np.tensordot(u.benzer_agirlik(d[:m], h), f_(g[:m]), 1)
        out.setdefault("sec", {})[o] = [(H["D"][k], d) for k, d in sec]
    I = np.concatenate([q["i"] for q in X[:-1]])[te]
    Y = {a: gelisim(A, I, a) for a in u.ALAN}
    for ad, f_ in (("", pencerele), ("_gun", gunle)):
        y = [f_(Y[a]) for a in u.ALAN]
        out[f"z{ad}"], out[f"y2{ad}"] = np.stack([q @ VK[i].T for i, q in enumerate(y)], 2).astype("f4"), np.stack([(q ** 2).sum(-1) for q in y], 2)
    return out


_G: dict = {}


def _durum_is(w: int) -> str:
    import pickle
    h = OZ / "durum" / f"{w}.pkl"
    if h.exists():
        return f"{w} var"
    t = time.time()
    r = _durum_kis(w, **_G)
    h.with_suffix(".yarim").write_bytes(pickle.dumps(r))
    h.with_suffix(".yarim").rename(h)
    return f"{w} {len(r['D'])} koşu {time.time() - t:.0f} sn {dict(zip(BLOK, np.round(r['omega'], 2).tolist()))}"


def arsiv_gunleri() -> np.ndarray:
    P = [np.load(p)["kosu"] for t in ("ecr", "ec", "ge") for p in sorted((OZ / t).glob("*.npz"))]
    c = np.arange(np.datetime64("2000-01-05"), np.datetime64("2020-03-01"), 7)      # GEFS yeniden tahminleri: her çarşamba
    return np.unique(np.concatenate([*P, c]))


def durum(ilk: int = ILK_SINAMA, surec: int = 2) -> None:
    (OZ / "durum").mkdir(exist_ok=True)
    A = sapmalar(era_oku())
    _G.update(A=A, T=satirlar(A), H=satirlar(A, 1, "10-20", "03-10", hedef=False), Q=satirlar(A, yalniz=arsiv_gunleri(), hedef=False))
    print({k: len(_G[k]["D"]) for k in "THQ"}, flush=True)
    with ProcessPoolExecutor(surec) as ex:                                # fork: diziler kopyalanmaz
        for r in ex.map(_durum_is, [int(w) for w in np.unique(A["kis"]) if w >= ilk]):
            print(r, flush=True)



# --- uzun kayıt puanları (yalnız durum) --------------------------------------------------------------------

def durum_oku() -> dict[int, dict]:
    import pickle
    return {int(p.stem): pickle.loads(p.read_bytes()) for p in sorted((OZ / "durum").glob("*.pkl"))}


def sonumlu(py: np.ndarray, p2: np.ndarray, K: np.ndarray, ceza: float = .2, enaz: int = 5) -> np.ndarray:
    """Satır başına sönüm: yalnız önceki sınanmış kışlardan, Σpy / (Σp²(1+ceza)), 0–1. En az `enaz` kış yoksa NaN (puanlanmaz)."""
    out = np.full(len(K), np.nan)
    for w in np.unique(K):
        m = u.egitim_maskesi(K, w)
        if len(np.unique(K[m])) >= enaz:
            out[K == w] = np.clip(py[m].sum() / max(p2[m].sum() * (1 + ceza), 1e-9), 0, 1)
    return out


def durum_puan(L: dict[int, dict]) -> dict:
    """Uzun kayıt (yalnız 5 günde bir satırlar): küme başına beceri, blok katkıları, benzerlerin 7–35. gün becerisi. Karşılaştırmalar sönümden sonradır."""
    W = [w for w in L]
    K = np.concatenate([np.full(L[w]["kendi"].sum(), w) for w in W])
    al = lambda g: np.concatenate([g(L[w])[L[w]["kendi"]] for w in W])
    Z, Y2 = al(lambda r: r["z"]), al(lambda r: r["y2"])
    kisa = [PEN.index(b) for b in KISA]
    out: dict = {"kis": [int(K.min()) + 5, int(K.max())], "n": int((K >= K.min() + 5).sum()), "kume": {}, "arti": {}, "eksi": {}, "benzer": {}, "benzer_gun": {}}
    def e2(P, z, y2):                                                     # → sönümlü hata, [satır]
        py, p2 = (P * z).sum(-1), (P ** 2).sum(-1)
        c = sonumlu(py, p2, K)
        return y2 - 2 * c * py + c ** 2 * p2, c
    E: dict = {}
    for ad in KUME:
        P = al(lambda r: r["dog"][ad])
        for i, b in enumerate(KISA):
            for a, alan in enumerate(u.ALAN):
                j = kisa[i]
                E[ad, b, alan], c = e2(P[:, j if ad in TAM else i, a], Z[:, j, a], Y2[:, j, a])
                m = np.isfinite(c)
                out["kume"].setdefault(ad, {}).setdefault(b, {})[alan] = beceri(E[ad, b, alan][m], Y2[m, j, a], K[m])
    for tur, taban_ in (("arti", "dolasim"), ("eksi", "hepsi")):
        for bl in BLOK:
            if bl in DOLASIM:
                continue
            for i, b in enumerate(KISA):
                for a, alan in enumerate(u.ALAN):
                    x, t = E[f"{tur}_{bl}", b, alan], E[taban_, b, alan]
                    if tur == "eksi":
                        x, t = t, x                                       # bloğun katkısı = hepsi − bloksuz
                    m = np.isfinite(x)
                    out[tur].setdefault(bl, {}).setdefault(b, {})[alan] = kazanc(x[m], t[m], Y2[m, kisa[i], a], K[m])
    Zg, Yg = al(lambda r: r["z_gun"]), al(lambda r: r["y2_gun"])
    for ay in AYAR_B:
        k = f"{ay[0]}/{ay[1]}/{'esit' if ay[2] > 1e6 else ay[2]}"
        P, G = al(lambda r: r["ben"][ay]), al(lambda r: r["ben_gun"][ay])
        for a, alan in enumerate(u.ALAN):
            for i, b in enumerate(KISA):
                e, c = e2(P[:, kisa[i], a], Z[:, kisa[i], a], Y2[:, kisa[i], a])
                m = np.isfinite(c)
                out["benzer"].setdefault(k, {}).setdefault(b, {})[alan] = beceri(e[m], Y2[m, kisa[i], a], K[m])
            for q, d in enumerate([f"g{d}" for d in GUNLER] + [f"h{d}" for d in GUNLER]):
                e, c = e2(G[:, q, a], Zg[:, q, a], Yg[:, q, a])
                m = np.isfinite(c)
                py, p2 = (G[:, q, a] * Zg[:, q, a]).sum(-1), (G[:, q, a] ** 2).sum(-1)
                T_ = np.stack([py, p2, Yg[:, q, a]], 1)[m]
                o = lambda x: x[..., 0] / np.sqrt(x[..., 1] * x[..., 2])
                out["benzer_gun"].setdefault(k, {}).setdefault(d, {})[alan] = {"mse": beceri(e[m], Yg[m, q, a], K[m]), "acc": [round(float(x), 3) for x in (o(T_.sum(0)), *u.aralik(T_, K[m], o))]}
    return out



# --- dinamik tahminler -----------------------------------------------------------------------------------

def _komsu() -> np.ndarray:
    """[pencere, pencere] vade boyunca birleştirme ağırlığı: katsayılar vadeyle düzgün değişir, bantlar kendi vadesindeki kayan pencerelerle aynı katsayıyı alır."""
    n = len(PEN)
    W = np.zeros((n, n))
    g, k = [i for i, p in enumerate(PEN) if p[0] == "g"], [i for i, p in enumerate(PEN) if p[0] == "s"]
    for L, en in ((g, 2.0), (k, 4.0)):
        v = np.array([int(PEN[i][1:]) for i in L])
        W[np.ix_(L, L)] = np.maximum(1 - np.abs(v[:, None] - v[None]) / en, 0)
    for b, L in (("o11", ("o11", "s9", "s10", "s11")), ("h3", ("h3", "s14", "s15", "s16", "s17"))):
        W[PEN.index(b), [PEN.index(q) for q in L]] = 1
    for b, q in (("h4", "s22"), ("h5", "s29")):
        W[PEN.index(b)] = W[PEN.index(q)]
    return W / W.sum(1, keepdims=True)


KOMSU = _komsu()


def tahmin_oku(tur: str) -> dict:
    L = [dict(np.load(p)) for p in sorted((OZ / tur).glob("*.npz"))]
    D = np.concatenate([q["kosu"] for q in L])
    i = np.argsort(D, kind="stable")
    return {"D": D[i], "X": {a: np.concatenate([q[a] for q in L])[i] for a in u.ALAN if a in L[0]}}


ATLA = (2, 4, 6)                                                          # GEFS yeniden tahmininde inmeyen günler


def ara_gun(x: np.ndarray, eksen: int) -> np.ndarray:
    """İnmeyen 2., 4., 6. günün yerine iki komşu günün ortalaması. Yalnız o günlerin kayma ve sönüm katsayısını komşularından almak içindir; o günler puanlanmaz ve canlıda günün kendi alanı kullanılır."""
    x = np.moveaxis(x, eksen, 0)
    for d in ATLA:
        x[d - 1] = (x[d - 2] + x[d]) / 2
    return np.moveaxis(x, 0, eksen)


def hizala(F: dict, E0: dict, N: dict, ayikla: bool = True) -> dict:
    """Koşular → pencere sapmaları: A[alan] [koşu, üye, gün 1..35, r] ve Y[alan] [koşu, gün, r] (ERA5 00 UTC). 35 günü doğrulanamayan koşu düşer."""
    g = F["D"][:, None] + np.arange(1, 36)
    j = np.searchsorted(E0["gun"], g)
    ok = (E0["gun"][np.minimum(j, len(E0["gun"]) - 1)] == g).all(1)
    K = u.kis(F["D"])
    ok &= np.isin(K, [k for k in N["z500"] if np.isfinite(N["z500"][k]).all()])
    out = {"D": F["D"][ok], "kis": K[ok], "A": {}, "Y": {}}
    H = u.harmonik(g[ok].ravel()).reshape(ok.sum(), 35, 5)
    for a, x in F["X"].items():
        n = np.stack([h @ N[a][k] for h, k in zip(H, K[ok])]).astype("f4")
        out["Y"][a] = E0[a][j[ok]] - n
        out["A"][a] = x[ok] - n[:, None]
        if np.isnan(out["A"][a][:, :, [d - 1 for d in ATLA]]).all():      # iki yanda da aynı işlem: karşılaştırma tutarlı kalır
            out["A"][a], out["Y"][a] = ara_gun(out["A"][a], 2), ara_gun(out["Y"][a], 1)
        if ayikla:                                                        # eksik iletili koşu hiç kullanılmaz (doldurulmaz)
            out.setdefault("tam", np.ones(ok.sum(), bool))
            out["tam"] &= np.isfinite(out["A"][a]).all((1, 2, 3))
    if ayikla and not out["tam"].all():
        m = out["tam"]
        print("eksik iletili koşu düştü:", [str(d) for d in out["D"][~m]])
        out = {"D": out["D"][m], "kis": out["kis"][m], "A": bol(out["A"], m), "Y": bol(out["Y"], m)}
    return out


def kayma(fark: np.ndarray, K: np.ndarray, t: np.ndarray | None = None) -> np.ndarray:
    """Vadeye bağlı kayma [gün, r] (tahmin ortalaması − gerçek): kış ortalamalarının ortalaması, komşu vadelerle yumuşatılmış, örnek gürültüsü kadar sıfıra çekilmiş (artı-parça James–Stein)."""
    S = np.stack([fark[K == k].mean(0) for k in np.unique(K)])
    v = np.arange(35.0)
    S = np.stack([u.yumusat(x, v, 4.0) for x in S])
    m, se2 = S.mean(0), S.var(0, ddof=1) / len(S)
    m2, s2 = u.yumusat(m ** 2, v, 6.0), u.yumusat(se2, v, 6.0)
    return m * np.maximum(1 - s2 / np.maximum(m2, 1e-9), 0)


def uye_esdegisinti(A: np.ndarray, K: np.ndarray) -> dict[int, np.ndarray]:
    """{kış: [pencere, r, r]} üyelerin kendi ortalamalarından sapmalarının (yansız) eş değişintisi, koşular toplamı."""
    out = {}
    for k in np.unique(K):
        e = pencerele((A[K == k] - A[K == k].mean(1, keepdims=True)).reshape(-1, 35, R)).swapaxes(0, 1)
        out[int(k)] = e.swapaxes(1, 2) @ e / (A.shape[1] - 1)
    return out


UZUN = np.array([PEN[i][0] == "h" or PEN[i][0] == "s" and int(PEN[i][1:]) >= 14 for i in range(len(PEN))])      # sönüm ayarı kısa ve uzun vadede ayrı seçilir


def ogren_sonum(C, V, S2, uye: int) -> tuple[dict, dict]:
    """Kış başına toplamlardan [kış, pencere, bileşen] sönüm katsayılarının ham maddesi. Bileşenin kendi katsayısı ile diliminin ortak katsayısı arasındaki pay ve ek ceza, kış dışarıda bırakılarak seçilir.

    → ({"C","V","S2"} vadede yumuşatılmış ve dilime çekilmiş, {"kendi_pay", "ceza"} [pencere])"""
    b = u.dilimle(HEDEF_K, C.shape[-1])
    M = (b[:, None] == b[None]) / np.bincount(b)[b][:, None]
    ks = lambda c, v, p: KOMSU @ (c * p + (c @ M.T) * (1 - p) * v / np.maximum(v @ M.T, 1e-9))      # dilimin ortak oranı bileşenin değişintisiyle ölçeklenir
    TC, TV = C.sum(0), V.sum(0)
    PC = [(p, c) for p in (0.0, .3, .6, 1.0) for c in (0.0, .1, .25, .5, 1.0)]
    h = np.zeros((len(PC), len(PEN)))
    for i in range(len(C)):
        kv = KOMSU @ (TV - V[i])
        for j, (p, c) in enumerate(PC):
            a = np.clip(ks(TC - C[i], TV - V[i], p) / np.maximum(kv * (1 + c), 1e-9), 0, 1)
            h[j] += (a ** 2 * V[i] - 2 * a * C[i]).sum(-1)
    p, c = np.empty(len(PEN)), np.empty(len(PEN))
    for m in (UZUN, ~UZUN):
        p[m], c[m] = PC[int(h[:, m].sum(1).argmin())]
    return {"C": ks(TC, TV, p[:, None]), "V": KOMSU @ TV, "S2": KOMSU @ S2.sum(0)}, {"kendi_pay": p, "ceza": c}


def dinamik(H: dict, V: dict[int, np.ndarray], egitim: dict | None = None, enaz: int = 4, N: int | None = None, ham: bool = False) -> dict:
    """Genişleyen pencereyle sönümlü ortalama. V: {kış: [alan, r, r]} hedef bileşenleri (o kıştan öncesinden). `egitim` verilirse katsayılar o arşivin önceki kışlarından öğrenilir, H yalnız sınanır.

    → {alan: {"p" [koşu, pencere, r] (o kışın bileşenlerinde), "y", "m" (puanlanan satırlar), "kat" {kış: katsayılar}, "x" (yalnız kayması çıkarılmış), "h" (ham)}}"""
    T = egitim or H
    out, K, KT = {}, H["kis"], T["kis"]
    for a in [a for a in H["A"] if a in T["A"]]:
        ia, n = u.ALAN.index(a), T["A"][a].shape[1]
        Y, X = T["Y"][a], T["A"][a].mean(1)
        pX, pY, tX, tY = pencerele(X), pencerele(Y), pencerele(H["A"][a].mean(1)), pencerele(H["Y"][a])
        es = uye_esdegisinti(T["A"][a], KT)
        P = np.full(tX.shape, np.nan, "f4")
        o = {"p": P, "y": np.full_like(P, np.nan), "kat": {}} | ({"x": np.full_like(P, np.nan), "h": np.full_like(P, np.nan)} if ham else {})
        for w in np.unique(K):
            tr = u.egitim_maskesi(KT, w)
            if len(np.unique(KT[tr])) < enaz or int(w) not in V:
                continue
            Vw, te = V[int(w)][ia], K == w
            q = dinamik_ogren(X[tr], Y[tr], pX[tr], pY[tr], KT[tr], es, n, Vw)
            k = u.sonum(q["C"], q["V"], q["S2"], n, N or H["A"][a].shape[1], q["ceza"][:, None])
            z = (tX[te] - pencerele(q["kayma"][None])) @ Vw.T
            P[te], o["y"][te] = z * k, tY[te] @ Vw.T
            if ham:
                o["x"][te], o["h"][te] = z, tX[te] @ Vw.T
            o["kat"][int(w)] = q
        out[a] = o | {"m": np.isfinite(P[:, 0, 0]), "V": {w: q[ia] for w, q in V.items()}}
    return out


def dinamik_ogren(X, Y, pX, pY, K, es, n, Vw) -> dict:
    """Verilen satırlardan (hepsi öğrenme): kayma [35, r] tabanda; C, V, S2 (vadede yumuşatılmış, koşu başına), Vy: gerçeğin değişintisi."""
    d = kayma(X - Y, K)
    x, y = (pX - pencerele(d[None])) @ Vw.T, pY @ Vw.T
    sv = np.stack([np.einsum("ki,pij,kj->pk", Vw, es[int(k)], Vw, optimize=True) for k in np.unique(K)])
    G = lambda q: np.stack([q[K == k].sum(0) for k in np.unique(K)]).astype("f8")
    q, sec = ogren_sonum(G(x * y), G(x * x), sv, n)
    return {k: v / len(K) for k, v in q.items()} | sec | {"kayma": d, "Vy": KOMSU @ (y ** 2).mean(0, dtype="f8"), "uye": n, "kosu": len(K)}


# --- birleştirme: modelin üstüne ne eklenebiliyor ------------------------------------------------------------

def aday_tahminleri(L: dict[int, dict], D: np.ndarray, K: np.ndarray, ad: tuple) -> tuple[np.ndarray, np.ndarray]:
    """Durumdan gelen dürüst (o kıştan önce öğrenilmiş) tahmin: ("dog", küme) ya da ("ben", ayar) → [koşu, pencere, alan, 40], bulunan satırlar."""
    out, var = None, np.zeros(len(D), bool)
    for w in np.unique(K):
        if int(w) not in L:
            continue
        r = L[int(w)]
        yer = {d: i for i, d in enumerate(r["D"])}
        for q in np.nonzero(K == w)[0]:
            if D[q] in yer:
                x = r[ad[0]][ad[1]][yer[D[q]]]
                out = np.zeros((len(D), *x.shape), "f4") if out is None else out
                out[q], var[q] = x, True
    return out, var


def carpimlar(o: dict, ia: int, X: list[np.ndarray], kisa: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Satır başına iç çarpımlar: G [koşu, pencere, m, m], h [koşu, pencere, m], yy. İlk yordayıcı sönümlü modeldir (bütün bileşenler), öbürleri ilk 40 bileşendir."""
    j = [PEN.index(b) for b in KISA] if kisa else slice(None)
    p, y = o["p"][:, j], o["y"][:, j]
    Z = [p[..., :HEDEF_K]] + [x[:, :, ia] if x.shape[1] == p.shape[1] else x[:, j, ia] for x in X]
    G = np.stack([np.stack([(a * b).sum(-1) for b in Z], -1) for a in Z], -2)
    h = np.stack([(a * y[..., :HEDEF_K]).sum(-1) for a in Z], -1)
    G[..., 0, 0] = (p ** 2).sum(-1)
    h[..., 0] = (p * y).sum(-1)
    return G.astype("f8"), h.astype("f8"), (y ** 2).sum(-1).astype("f8")


def katli_fit(G: np.ndarray, h: np.ndarray, K: np.ndarray, sutun: list[int], ceza: float = .1, enaz: int = 3) -> np.ndarray:
    """[koşu, pencere, m] katsayılar (≥0): kış w için yalnız önceki kışların toplamlarından, vadede yumuşatılmış."""
    A = np.full((len(K), G.shape[1], G.shape[2]), np.nan)
    for w in np.unique(K):
        m = u.egitim_maskesi(K, w)
        if len(np.unique(K[m])) >= enaz:
            A[K == w] = katsayi(G[m].sum(0), h[m].sum(0), sutun, ceza)
    return A


def katsayi(g: np.ndarray, q: np.ndarray, sutun: list[int], ceza: float = .1) -> np.ndarray:
    if len(g) == len(PEN):
        g, q = np.tensordot(KOMSU, g, 1), KOMSU @ q
    a = np.zeros(q.shape)
    for p in range(len(g)):
        a[p, sutun] = u.artilar(g[p][np.ix_(sutun, sutun)], q[p][sutun], ceza)
    return a


def hata(G, h, yy, A) -> np.ndarray:
    return yy - 2 * (A * h).sum(-1) + np.einsum("npi,npij,npj->np", A, G, A)


def son_hata(H: dict, O: dict) -> tuple[np.ndarray, np.ndarray]:
    """"Son tahminin hatası": aynı kışta koşudan 7–14 gün önce başlayan en yeni koşunun, o gün artık bilinen ilk yedi günündeki ortalama hatasının tersi (gerçek − kayması çıkarılmış tahmin) → `aday_tahminleri` biçimi."""
    D, K = H["D"], H["kis"]
    X, var = np.zeros((len(D), len(PEN), 3, HEDEF_K), "f4"), np.zeros(len(D), bool)
    for q in range(len(D)):
        g = (D[q] - D).astype(int)
        j = np.nonzero((g >= 7) & (g <= 14) & (K == K[q]))[0]
        if len(j) and all(int(K[q]) in O[a]["kat"] for a in O):
            j, var[q] = j[g[j].argmin()], True
            for a, o in O.items():
                e = (H["Y"][a][j, :7] - H["A"][a][j, :, :7].mean(0) + o["kat"][int(K[q])]["kayma"][:7]).mean(0)
                X[q, :, u.ALAN.index(a)] = o["V"][int(K[q])][:HEDEF_K] @ e
    return X, var


def gecikme(H: dict, O: dict, en_cok: int = 4) -> dict:
    """Üç dört gün önceki koşu yenisinin yanında ne kadar sayılmalı? Aynı geçerlilik günlerine bakan iki sönümlü ortalamanın payları (≥0) ve eskinin eklediği kazanç; ikisi de aynı üye sayısındadır."""
    D, K, out = H["D"], H["kis"], {}
    cift_ = [(i, i - 1, int((D[i] - D[i - 1]).astype(int))) for i in range(1, len(D)) if K[i] == K[i - 1] and (D[i] - D[i - 1]).astype(int) <= en_cok]
    if len(cift_) < 60:
        return {}
    for a, o in O.items():
        L = [(i, j, g) for i, j, g in cift_ if o["m"][i]]
        w = [k for k, (s_, e) in enumerate(u.PENCERE.values()) if e + en_cok <= 35 and PEN[k] in ("s8", "o11", "s14", "s18", "s22", "s24", "h3")]
        G, h, yy, KK = np.zeros((len(L), len(w), 2, 2)), np.zeros((len(L), len(w), 2)), np.zeros((len(L), len(w))), K[[i for i, _, _ in L]]
        for n, (i, j, g) in enumerate(L):
            q, V = o["kat"][int(K[i])], o["V"][int(K[i])]
            k = u.sonum(q["C"], q["V"], q["S2"], q["uye"], H["A"][a].shape[1], q["ceza"][:, None])
            x = H["A"][a][j].mean(0) - q["kayma"]
            for m, p in enumerate(w):
                s_, e = list(u.PENCERE.values())[p]
                Z = np.stack([o["p"][i, p], (V @ x[s_ - 1 + g:e + g].mean(0)) * k[p]])
                G[n, m], h[n, m], yy[n, m] = Z @ Z.T, Z @ o["y"][i, p], (o["y"][i, p] ** 2).sum()
        A0, A1 = np.full((len(L), len(w), 2), np.nan), np.full((len(L), len(w), 2), np.nan)
        kats = lambda g_, h_, c: np.stack([u.artilar(g_[m][np.ix_(c, c)], h_[m][c], 0) if len(c) == 2 else np.r_[u.artilar(g_[m][:1, :1], h_[m][:1], 0), 0] for m in range(len(w))])
        for y in np.unique(KK):
            e = u.egitim_maskesi(KK, y)
            if len(np.unique(KK[e])) >= 3:
                A0[KK == y], A1[KK == y] = kats(G[e].sum(0), h[e].sum(0), [0]), kats(G[e].sum(0), h[e].sum(0), [0, 1])
        e0, e1 = hata(G, h, yy, A0), hata(G, h, yy, A1)
        t, son = np.isfinite(e0[:, 0]), kats(G.sum(0), h.sum(0), [0, 1])
        out[a] = {PEN[p]: {"pay_yeni_eski": np.round(son[m], 2).tolist(), "kazanc": kazanc(e1[t, m], e0[t, m], yy[t, m], KK[t]), "n": int(t.sum())} for m, p in enumerate(w)}
    return out


def eksik_gun(H: dict, O: dict) -> dict:
    """29–35. gün ortalaması yerine tahminde yalnız 29–34 (ya da 29–33) varsa beceri ne olur? Gerçek hep 29–35."""
    out, i = {}, PEN.index("h5")
    for a, o in O.items():
        m = o["m"]
        for n in (0, 1, 2):
            P = np.zeros_like(o["p"][:, i])
            for w in np.unique(H["kis"][m]):
                q, t = o["kat"][int(w)], H["kis"] == w
                k = u.sonum(q["C"], q["V"], q["S2"], q["uye"], H["A"][a].shape[1], q["ceza"][:, None])[i]
                P[t] = ((H["A"][a][t].mean(1) - q["kayma"])[:, 28:35 - n].mean(1) @ o["V"][int(w)].T) * k
            out.setdefault(a, {})[str(n)] = beceri(((P[m] - o["y"][m][:, i]) ** 2).sum(-1), (o["y"][m][:, i] ** 2).sum(-1), H["kis"][m])
    return out


def ekleme(H: dict, O: dict, L: dict, kumeler: dict[str, list[tuple]], ceza: float = .1) -> dict:
    """Her küme (aday listesi) modelin üstüne: kazanç [değer, %5, %95] (KISA pencereler). Katsayılar yalnız önceki kışların dürüst tahminlerinden."""
    out, bel = {}, {}
    for ad, ks in kumeler.items():
        for k in ks:
            if k not in bel:
                bel[k] = son_hata(H, O) if k == "son_hata" else aday_tahminleri(L, H["D"], H["kis"], k)
        for a, o in O.items():
            m = o["m"] & np.all([bel[k][1] for k in ks], 0)
            if len(np.unique(H["kis"][m])) < 6:
                continue
            G, h, yy = carpimlar({"p": o["p"][m], "y": o["y"][m]}, u.ALAN.index(a), [bel[k][0][m] for k in ks], True)
            K = H["kis"][m]
            A0, A1 = katli_fit(G, h, K, [0]), katli_fit(G, h, K, list(range(len(ks) + 1)), ceza)
            e0, e1 = hata(G, h, yy, A0), hata(G, h, yy, A1)
            t = np.isfinite(e0[:, 0])
            for i, b in enumerate(KISA):
                out.setdefault(ad, {}).setdefault(b, {})[a] = kazanc(e1[t, i], e0[t, i], yy[t, i], K[t])
            b = [KISA.index(q) for q in ("h3", "h4", "h5")]
            out[ad].setdefault("uzun", {})[a] = kazanc(e1[t][:, b].sum(1), e0[t][:, b].sum(1), yy[t][:, b].sum(1), K[t])
    return out



# --- puanlama ve öğrenilen dosya -----------------------------------------------------------------------------

def geri(ters: bool = True) -> np.ndarray:
    """Katsayı → alan matrisi [r, 2225]"""
    z = np.load(OZ / "taban_b.npz")
    return z["v"] / z["k"]


def puanla(p: np.ndarray, y: np.ndarray, K: np.ndarray, fazla: np.ndarray | None = None) -> dict:
    """{pencere: {"mse": [beceri, %5, %95], "acc": [...]}}; p, y [koşu, pencere, bileşen]."""
    out = {}
    T = np.stack([(p * y).sum(-1), (p ** 2).sum(-1), (y ** 2).sum(-1)], -1).astype("f8")
    mse, acc = lambda q: (2 * q[..., 0] - q[..., 1]) / q[..., 2], lambda q: q[..., 0] / np.sqrt(np.maximum(q[..., 1] * q[..., 2], 1e-12))
    for i, b in enumerate(PEN):
        t = T[:, i]
        out[b] = {k: [round(float(x), 4) for x in (o(t.sum(0)), *u.aralik(t, K, o))] for k, o in (("mse", mse), ("acc", acc))}
    return out


def harita(p: np.ndarray, y: np.ndarray, K: np.ndarray, VK: dict, tekrar: int = 500) -> dict[str, np.ndarray]:
    """Izgara noktasında MSE becerisi ve kış öbekli yeniden örneklemede becerinin 0'dan büyük çıkma payı: {"mse", "acc", "pay"} [pencere, 2225]."""
    S = np.zeros((len(np.unique(K)), len(PEN), 2225, 3))
    G = geri()
    for i, w in enumerate(np.unique(K)):
        B = VK[int(w)] @ G
        a, b = p[K == w] @ B, y[K == w] @ B
        S[i] = np.stack([(a * b).sum(0), (a * a).sum(0), (b * b).sum(0)], -1)
    r = np.random.default_rng(7).integers(0, len(S), (tekrar, len(S)))
    T, o = S.sum(0), lambda q: (2 * q[..., 0] - q[..., 1]) / q[..., 2]
    pay = np.zeros(T.shape[:2])
    for x in r:
        pay += o(np.tensordot(np.bincount(x, minlength=len(S)).astype(float), S, 1)) > 0
    return {"mse": o(T).astype("f4"), "acc": (T[..., 0] / np.sqrt(T[..., 1] * T[..., 2])).astype("f4"), "pay": (pay / tekrar).astype("f4")}


def sutunlar(ks: list[tuple], acik: dict[str, tuple], a: str) -> list[int]:
    """Alanın katsayı sütunları: model (0) ve yalnız o alanda açık blokların durum kaynakları."""
    return [0] + [i + 1 for i, k in enumerate(ks) if k[1].removeprefix("yalniz_") in acik.get(a, ())]


def birlesik(H: dict, O: dict, L: dict, ks: list[tuple], ceza: float, acik: dict[str, tuple]) -> dict:
    """{alan: {"p","y","K","m" (satırlar), "p0" (yalnız ölçeklenmiş model), "A"}} Durum kaynakları yalnız UZUN pencerelerde ve o alanda `acik` ise katılır; kapalı blok katsayıların öğrenilmesine de girmez."""
    out, bel = {}, [aday_tahminleri(L, H["D"], H["kis"], k) for k in ks]
    for a, o in O.items():
        ia, m = u.ALAN.index(a), o["m"] & np.all([b[1] for b in bel], 0) if bel else o["m"]
        K, q = H["kis"][m], {"p": o["p"][m], "y": o["y"][m]}
        X = []
        for k, (x, _) in zip(ks, bel):
            x = x[m]
            if x.shape[1] != len(PEN):                                    # küme yalnız KISA pencerelerde hesaplandıysa vadede ara değer
                raise ValueError(k)
            X.append(x)
        G, h, _ = carpimlar(q, ia, X, False)
        A0, A = katli_fit(G, h, K, [0]), katli_fit(G, h, K, sutunlar(ks, acik, a), ceza)
        A = np.where(UZUN[None, :, None], A, A0)
        p = q["p"] * A[..., :1]
        for i, x in enumerate(X):
            p[..., :HEDEF_K] += A[..., i + 1, None] * x[:, :, ia]
        t = np.isfinite(A[:, 0, 0])
        out[a] = {"p": p[t], "p0": (q["p"] * A0[..., :1])[t], "x": o["x"][m][t], "h": o["h"][m][t], "y": q["y"][t], "K": K[t], "m": np.nonzero(m)[0][t], "A": A[t], "G": G, "hh": h, "KK": K,
                  "X": [x[t][:, :, ia] for x in X]}
    return out



OLAY = {"turkiye_soguk": ("t850", ((35, 42.5), (25, 45)), -1), "turkiye_sicak": ("t850", ((35, 42.5), (25, 45)), 1),
        "iskandinavya_sirt": ("z500", ((55, 70), (0, 40)), 1), "gronland_sirt": ("z500", ((60, 75), (-60, -20)), 1)}      # pencere ortalaması, önceki kışların alt/üst üçte biri


def kumele(X: np.ndarray, k: int, tekrar: int = 20, tohum: int = 7) -> np.ndarray:
    """k-ortalama merkezleri; en düşük iç değişintili başlangıç."""
    r, en, C0 = np.random.default_rng(tohum), np.inf, None
    for _ in range(tekrar):
        C = X[r.choice(len(X), k, replace=False)]
        for _ in range(50):
            e = ((X[:, None] - C[None]) ** 2).sum(-1)
            a = e.argmin(1)
            Y = np.stack([X[a == i].mean(0) if (a == i).any() else C[i] for i in range(k)])
            if np.allclose(Y, C):
                break
            C = Y
        if e.min(1).sum() < en:
            en, C0 = e.min(1).sum(), C
    return C0


def oranlar(O: dict, B: dict, H: dict) -> dict[str, dict[int, np.ndarray]]:
    """{alan: {kış: [pencere]}} gerçekleşen hata / beklenen hata; kış w için yalnız önceki sınanmış kışlardan (en az 3), yoksa 1. Anahtar 0: hepsi (canlı)."""
    out = {}
    for a, b in B.items():
        S = {}
        for w in np.unique(b["K"]):
            q, m = O[a]["kat"][int(w)], b["K"] == w
            k = u.sonum(q["C"], q["V"], q["S2"], q["uye"], H["A"][a].shape[1], q["ceza"][:, None])
            S[int(w)] = (((b["p"][m] - b["y"][m]) ** 2).sum((0, 2)), u.beklenen_hata(q, k, q["uye"], H["A"][a].shape[1]).sum(1) * m.sum())
        out[a] = {}
        for w in (*S, 0):
            L = [S[x] for x in S if x < w or w == 0]
            out[a][w] = (KOMSU @ sum(x[0] for x in L)) / (KOMSU @ sum(x[1] for x in L)) if len(L) >= 3 else np.ones(len(PEN))
    return out


def paylar(H: dict, O: dict, B: dict, OR: dict, T: dict) -> dict:
    """Ayarlı üyelerin yayılımı ve üye paylarının tutarlılığı: üçte birlik olaylar ve dört düzen. Eşikler ve merkezler yalnız önceki kışlardan."""
    kisa, G = [PEN.index(b) for b in KISA], geri()
    out: dict = {"yayilim": {}, "olay": {}, "duzen": {}}
    KA, kayit = {}, {}
    LA, LO = np.meshgrid(f.LA, f.LO, indexing="ij")
    for a, b in B.items():
        n = H["A"][a].shape[1]
        C = np.zeros((len(b["K"]), n, len(KISA), R), "f4")
        for w in np.unique(b["K"]):
            m, q, Vw = b["K"] == w, O[a]["kat"][int(w)], O[a]["V"][int(w)]
            x = np.stack([H["A"][a][b["m"][m]][:, :, s_ - 1:e].mean(2) for s_, e in (u.PENCERE[k] for k in KISA)], 2) @ Vw.T
            k = u.sonum(q["C"], q["V"], q["S2"], q["uye"], n, q["ceza"][:, None])
            E = u.beklenen_hata(q, k, q["uye"], n) * OR[a][int(w)][:, None]
            C[m] = b["p"][m][:, None][:, :, kisa] + (x - x.mean(1, keepdims=True)) * u.uye_carpani(E, q["S2"], n)[kisa]
        KA[a] = C
        for i, p in enumerate(KISA):
            t = np.stack([((b["p"][:, kisa[i]] - b["y"][:, kisa[i]]) ** 2).sum(-1), ((C[:, :, i] - b["p"][:, None, kisa[i]]) ** 2).mean(1).sum(-1)], 1).astype("f8")
            o = lambda q: np.sqrt(q[..., 1] / q[..., 0])
            out["yayilim"].setdefault(p, {})[a] = [round(float(v), 3) for v in (o(t.sum(0)), *u.aralik(t, b["K"], o))]
    def brier(P, y, tab, K):                                              # P, y [koşu, sınıf]
        t = np.stack([((P - y) ** 2).sum(-1), ((tab - y) ** 2).sum(-1)], 1)
        return beceri(t[:, 0], t[:, 1], K)
    for ad, (a, kut, yon) in OLAY.items():
        if a not in B:
            continue
        b, g = B[a], (((LA >= kut[0][0]) & (LA <= kut[0][1]) & (LO >= kut[1][0]) & (LO <= kut[1][1])) * np.cos(np.radians(LA))).ravel()
        g = G @ (g / g.sum())
        for i, p in enumerate(KISA):
            P, y, tb = (np.zeros(len(b["K"])) for _ in range(3))
            for w in np.unique(b["K"]):
                m, Vg = b["K"] == w, O[a]["V"][int(w)] @ g
                e = np.quantile(yon * (T["Y"][a][u.egitim_maskesi(T["kis"], w), kisa[i]] @ g), 2 / 3)
                P[m], y[m], tb[m] = (yon * (KA[a][m][:, :, i] @ Vg) > e).mean(1), yon * (b["y"][m][:, kisa[i]] @ Vg) > e, 1 / 3
            out["olay"].setdefault(ad, {})[p] = {"brier": brier(P[:, None], y[:, None], tb[:, None], b["K"]), "kuculme": pay_kuculme(P[:, None], y[:, None], tb[:, None], b["K"]), "olay": int(y.sum()), "n": len(y)}
            kayit.setdefault(p, []).append((P, y))
    a = "z500"
    for i, p in enumerate(KISA):
        b = B[a]
        P, y, tb = (np.zeros((len(b["K"]), 4)) for _ in range(3))
        for w in np.unique(b["K"]):
            m, eg, Vw = b["K"] == w, u.egitim_maskesi(T["kis"], w), O[a]["V"][int(w)][:10]
            X = T["Y"][a][eg, kisa[i]] @ Vw.T
            C = kumele(X, 4)
            sinif = lambda q: np.eye(4)[((q[..., None, :] - C) ** 2).sum(-1).argmin(-1)]
            P[m], y[m], tb[m] = sinif(KA[a][m][:, :, i, :10]).mean(1), sinif(b["y"][m][:, kisa[i], :10]), sinif(X).mean(0)
        out["duzen"][p] = {"brier": brier(P, y, tb, b["K"]), "kuculme": pay_kuculme(P, y, tb, b["K"]), "n": len(y)}
        kayit[p].append((P.ravel(), y.ravel()))
    out["tutarlilik"] = {}
    for p, L in kayit.items():                                            # pay dilimi → gerçekleşme sıklığı
        P, y = (np.concatenate([q[k] for q in L]) for k in (0, 1))
        d = np.digitize(P, (.1, .25, .4, .55, .7))
        out["tutarlilik"][p] = [{"pay": round(float(P[d == k].mean()), 2), "siklik": round(float(y[d == k].mean()), 2), "n": int((d == k).sum())} for k in range(6) if (d == k).sum() >= 20]
    return out



def pay_kuculme(P: np.ndarray, y: np.ndarray, tab: np.ndarray, K: np.ndarray) -> list[float]:
    """Üye payının sıklığa doğru en iyi küçültme katsayısı λ: olasılık ≈ sıklık + λ(pay − sıklık); [λ, %5, %95]"""
    T = np.stack([((P - tab) * (y - tab)).sum(-1), ((P - tab) ** 2).sum(-1)], 1)
    o = lambda q: q[..., 0] / np.maximum(q[..., 1], 1e-9)
    return [round(float(x), 2) for x in (o(T.sum(0)), *u.aralik(T, K, o))]


# --- son öğrenme: canlı dosya ---------------------------------------------------------------------------------

CAG = (1980, 1986, 1992, 1998, 2004, 2010, 2016, 2024)                    # geçmiş günlerin normali bu kışlar için saklanır, araları doğrusaldır
CEZA = .5                                                                 # durum kaynaklarının ek cezası; ECMWF yeniden tahminlerinde seçildi


def izgara_normal(P: list[Path], ac_, yil: dict[str, tuple[int, int]], alanlar=u.ALAN) -> dict[str, dict]:
    """Bütün ızgarada harmonik normaller: {etiket: {alan: [5, 2225]}}; etiket → (ilk, son) kış."""
    XX, XY = {}, {}
    for p in P:
        z = ac_(p)
        g = z["gun"].astype("M8[D]")
        for k in np.unique(u.kis(g)):
            m = u.kis(g) == k
            H = u.harmonik(g[m])
            XX[k] = XX.get(k, 0) + H.T @ H
            for a in alanlar:
                XY[k, a] = XY.get((k, a), 0) + H.T @ z[a][m].reshape(m.sum(), -1).astype("f8")
    return {e: {a: np.linalg.solve(sum(XX[k] for k in XX if i <= k <= j), sum(XY[k, a] for k in XX if i <= k <= j)).astype("f4") for a in alanlar} for e, (i, j) in yil.items()}


def _era_b(p: Path) -> dict:
    z = d7.oku(p, ("gun", *u.ALAN))
    return {"gun": z["gun"]} | {a: u.b_kes(z[a]) for a in u.ALAN}


def _e00_b(p: Path) -> dict:
    with np.load(p) as z:
        return {"gun": z["gun"]} | {a: s7g.ac(z, a) for a in u.ALAN}


def izgara_kayma() -> dict[str, np.ndarray]:
    """GEFS kayması bütün ızgarada [35, 2225]: saklanan üye ortalamaları − ERA5 00 UTC, `kayma` ile."""
    Z = [_e00_b(p) for p in sorted((s7g.KOK / "era").glob("[es]*.npz"))]
    g = np.concatenate([z["gun"].astype("M8[D]") for z in Z])
    i = np.argsort(g)
    P = [p for p in sorted((OZ / "gefsr").glob("*.npz"))]
    out = {}
    for a in u.ALAN:
        E = np.concatenate([z[a].reshape(len(z["gun"]), -1) for z in Z])[i]
        F, D = [], []
        for p in P:
            with np.load(p) as z:
                j = np.searchsorted(g[i], z["kosu"][0] + np.arange(1, 36))
                if j[-1] < len(g) and (g[i][j] == z["kosu"][0] + np.arange(1, 36)).all():
                    x = z[f"o_{a}"].astype("f4")
                    x[x == -32768] = np.nan
                    F.append(x / s7g.CARPAN[a] + (1000 if a == "msl" else 0) - E[j])
                    D.append(z["kosu"][0])
        F = ara_gun(np.stack(F), 1)
        m = np.isfinite(F).all((1, 2))
        out[a] = kayma(F[m], u.kis(np.array(D)[m])).astype("f4")
    return out


def durum_son(A: dict, T: dict, H: dict, kaynak: tuple) -> dict:
    """Bütün kışlarla son öğrenme: bileşenler, durum yükleri, benzer havuzu, doğrusal katsayılar."""
    n = len(T["D"])
    P, yuk = bloklar({k: np.concatenate([T["S"][k], H["S"][k]]) for k in T["S"]}, np.r_[np.ones(n, bool), np.zeros(len(H["D"]), bool)])
    V = np.stack([hedef_bilesen(T["Y"][a], np.ones(n, bool)) for a in u.ALAN])
    Z = np.stack([T["Y"][a] @ V[i, :HEDEF_K].T for i, a in enumerate(u.ALAN)], 2)
    grup = np.repeat(np.arange(len(PEN) * 3), HEDEF_K)
    B = {k: u.sirt(np.concatenate([P[b][:n] for b in KUME[k]], 1).astype("f8"), Z.reshape(n, -1), T["kis"], grup)[0].reshape(-1, len(PEN), 3, HEDEF_K) for k in ("hepsi", *(f"yalniz_{b}" for b in kaynak))}
    X = np.concatenate([P[b] for b in BLOK], 1).astype("f8")
    W, _ = u.ongoru_uzayi(B["hepsi"][:, [PEN.index(b) for b in OLCUT]], X[:n])
    boy = [P[b].shape[1] for b in BLOK]
    k = np.r_[0, np.cumsum(boy)]
    C = X[:n].T @ X[:n] / n
    pay = np.array([np.trace(W[k[i]:k[i + 1]].T @ C[k[i]:k[i + 1], k[i]:k[i + 1]] @ W[k[i]:k[i + 1]]) for i in range(len(boy))])
    ol = np.abs(X[n:]).max(0) / 32000
    out = {"blok_ad": np.array(list(BLOK)), "blok_boy": np.array(boy), "durum_kaynak": np.array(kaynak, "U16"), "ben_gun": H["D"].astype(str), "ben_x": np.rint(X[n:] / ol).astype("i2"), "ben_olcek": ol.astype("f4"),
           "ben_w": W.astype("f4"), "ben_h": np.array(1.0), "ben_pay": (pay / pay.sum()).astype("f4")}
    out |= {f"dog_{b}": B[f"yalniz_{b}"].astype("f4") for b in kaynak}
    s = int(A["kis"].max()) + 1
    N = {q: onceki_normal(E, A["gun"], A["kis"])[s] for q, E in _ham_seri().items()}
    for b, L in yuk.items():
        ad = []
        for q, v, *_ in L:
            if isinstance(q, tuple):
                ad.append("seri")
                out[f"yuk_{b}_seri"], out[f"yuk_{b}_seri_ad"] = (v / np.sqrt(len(L))).astype("f4"), np.array(q)
                out[f"yuk_{b}_seri_n"] = np.stack([np.zeros(5) if k in ("rmm1", "rmm2") else N[k] for k in q], 1).astype("f4")
            else:
                ad.append(q)
                M = v / np.sqrt(len(L))
                Tb = taban({"c_": "b"}.get(q[:2]) or (q[2:] if q[2:] in ("sst", "kar") else "n"))[0]
                out[f"yuk_{b}_{q}"], out[f"yuk_{b}_{q}_n"] = (Tb.T @ M.T).astype("f4"), (N[q] @ M.T).astype("f4")
        out[f"yuk_{b}_ad"] = np.array(";".join(ad))
    out["maske_sst"], out["maske_kar"] = taban("sst")[1], taban("kar")[1]
    return {"dosya": out, "V": V, "P": P, "yuk": yuk}


def _ham_seri() -> dict:
    E = era_oku()
    return {k: v for k, v in E.items() if k not in ("gun", "kis", "c_t850", "c_msl")}



def cift(Hg: dict, Og: dict, He: dict, Oe: dict) -> dict:
    """Aynı gün başlayan GEFS ve ECMWF yeniden tahminleri: iki sönümlü ortalamanın birleşim payları (≥0), kazanç ve hata oranı. Bileşenler iki yanda aynıdır (kış başına tek V)."""
    out = {}
    D, i, j = np.intersect1d(Hg["D"], He["D"], return_indices=True)
    for a in Oe:
        m = Og[a]["m"][i] & Oe[a]["m"][j]
        g, e, y, K = Og[a]["p"][i[m]], Oe[a]["p"][j[m]], Og[a]["y"][i[m]], Hg["kis"][i[m]]
        Z = (g, e)
        G = np.stack([np.stack([(p * q).sum(-1) for q in Z], -1) for p in Z], -2).astype("f8")
        h, yy = np.stack([(p * y).sum(-1) for p in Z], -1).astype("f8"), (y ** 2).sum(-1).astype("f8")
        A0, A1, A2 = katli_fit(G, h, K, [0]), katli_fit(G, h, K, [0, 1], 0), katli_fit(G, h, K, [1])
        e0, e1, e2 = hata(G, h, yy, A0), hata(G, h, yy, A1), hata(G, h, yy, A2)
        t = np.isfinite(e0[:, 0])
        son = katsayi(G.sum(0), h.sum(0), [0, 1], 0)
        out[a] = {"pay": son, "oran": (KOMSU @ e1[t].sum(0)) / (KOMSU @ np.minimum(e0[t].sum(0), e2[t].sum(0))), "n": int(t.sum()), "kis": len(np.unique(K[t])),
                  "kazanc": {b: {"gefse_gore": kazanc(e1[t, q], e0[t, q], yy[t, q], K[t]), "ecmwfe_gore": kazanc(e1[t, q], e2[t, q], yy[t, q], K[t]), "pay": np.round(son[q], 2).tolist()} for q, b in enumerate(PEN) if b in KISA or b in ("g3", "g5", "g7", "g10", "g12", "g15")}}
    return out


def taban_tahminler(H: dict, O: dict, B: dict, E0: dict, N0: dict, T: dict, Lp: dict) -> dict:
    """Aynı satırlarda karşılaştırma tahminleri, her biri kendi geçmiş sönümüyle: süreklilik (koşu gününün 00 UTC sapması), iklim kayması (son 10 kışın ortalama sapması), durumdan doğrusal, benzerler."""
    out = {}
    for a, b in B.items():
        ia, V, y, K, D = u.ALAN.index(a), O[a]["V"], b["y"], b["K"], H["D"][b["m"]]
        def koy(P):                                                       # P [koşu, pencere, r]; sönüm pencere başına, kış öbekli
            t = np.stack([(P * y).sum(-1), (P ** 2).sum(-1)], -1).astype("f8")
            A = np.stack([sonumlu(t[:, i, 0], t[:, i, 1], K, enaz=3) for i in range(len(PEN))], 1)
            m = np.isfinite(A[:, 0])
            return puanla(P[m] * A[m][..., None], y[m], K[m])
        c0 = E0[a][np.searchsorted(E0["gun"], D)] - np.stack([u.harmonik([g])[0] @ N0[a][int(k)] for g, k in zip(D, K)])
        s0 = np.stack([c @ V[int(k)].T for c, k in zip(c0, K)]).astype("f4")
        ik = {int(w): T["Y"][a][(T["kis"] < w) & (T["kis"] >= w - 10)].mean(0) @ V[int(w)].T for w in np.unique(K)}
        out.setdefault("sureklilik", {})[a] = koy(np.repeat(s0[:, None], len(PEN), 1))
        out.setdefault("iklim_kaymasi", {})[a] = koy(np.stack([ik[int(k)] for k in K]).astype("f4"))
        for ad, k in (("durum", ("dog", "hepsi")), ("benzer", ("ben", AYAR_SEC))):
            x, var = aday_tahminleri(Lp, D, K, k)
            P = np.zeros_like(y)
            P[..., :HEDEF_K] = x[:, :, ia]
            out.setdefault(ad, {})[a] = koy(P)
    return out


AYAR_SEC = ("ongoru", 30, 1.0)
ALTI = [p for p in PEN if p[0] != "g" or int(p[1:]) in (1, 3, 5, 7, 10, 12, 15)]


def ogren() -> None:
    warnings.simplefilter("ignore")
    t0 = time.time()
    E0 = dict(np.load(OZ / "e00.npz"))
    N0 = {a: onceki_normal(E0[a], E0["gun"], u.kis(E0["gun"])) for a in u.ALAN}
    A = sapmalar(era_oku())
    T, Hv = satirlar(A), satirlar(A, 1, "10-20", "03-10", hedef=False)
    Lp = durum_oku()
    V = {w: r["V"] for w, r in Lp.items()}
    P: dict = {"sema": 1, "bant": {k: list(v) for k, v in u.BANT.items()}, "uzun_kayit": durum_puan(Lp)}
    H, O, B, OR = {}, {}, {}, {}
    for t in ("ecr", "gefsr"):
        H[t] = hizala(tahmin_oku(t), E0, N0)
        O[t] = dinamik(H[t], V, ham=True)
        print(t, len(H[t]["D"]), round(time.time() - t0), flush=True)
    tek = {b: [("dog", f"yalniz_{b}")] for b in BLOK if b not in DOLASIM} | {"dolasim": [("dog", "dolasim")], "hepsi": [("dog", "hepsi")], "benzerler": [("ben", AYAR_SEC)], "son_tahmin_hatasi": ["son_hata"], "butun_tekler": [("dog", f"yalniz_{b}") for b in BLOK if b not in DOLASIM]}
    P["ekleme"] = {t: ekleme(H[t], O[t], Lp, tek, CEZA) for t in O}
    # aday bloklar yalnız ECMWF yeniden tahminlerinde seçilir: 16–35. günde iki alanda da modelin üstüne ekleyen (aralığı sıfırın üstünde)
    aday = tuple(b for b in BLOK if b not in DOLASIM and f"yalniz_{b}" in TAM and all(P["ekleme"]["ecr"][b]["uzun"][a][1] > 0 for a in ("z500", "t850")))
    GZ = {}
    for t, e in (("ec", "ecr"), ("ge", "gefsr")):
        h = hizala(tahmin_oku(t), E0, N0)
        GZ[t] = (e, h, dinamik(h, V, H[e], ham=True))
    P["denetim"] = denetim(H, O, Lp, GZ, aday)
    acik = kapi(P["ekleme"]["gefsr"], aday, P["denetim"]["ec"]["blok"])
    sec = tuple(b for b in aday if any(b in x for x in acik.values()))
    ks = [("dog", f"yalniz_{b}") for b in sec]
    P["secilen_durum"] = {"aday": list(aday), "bloklar": list(sec), "acik": {a: list(x) for a, x in acik.items()}, "canlida": {a: bool(x) for a, x in acik.items()},
                          "kazanc": {t: {a: {p: q[a] for p, q in ekleme(H[t], O[t], Lp, {"s": [("dog", f"yalniz_{b}") for b in acik[a]]}, CEZA)["s"].items()} for a in O[t] if acik[a]} for t in O}}
    print("aday", aday, "açık", acik, round(time.time() - t0), flush=True)
    P["arsiv"], P["bagimsiz"] = {}, {}
    for t in ("ecr", "gefsr"):
        puan_ogrenme(P, H, O, B, OR, Lp, E0, N0, T, ks, t, acik)
    for t in GZ:
        puan_bagimsiz(P, B, OR, Lp, T, ks, t, *GZ[t], acik)
    print("puanlar", round(time.time() - t0), flush=True)
    C = cift(H["gefsr"], O["gefsr"], H["ecr"], O["ecr"])
    P["cift"] = {a: {k: v for k, v in r.items() if k not in ("pay", "oran")} for a, r in C.items()}
    P["gecikme"] = gecikme(H["ecr"], O["ecr"])
    P["eksik_gun"] = {t: eksik_gun(H[t], O[t]) for t in O}
    P["kullanim"] = dokum(P, aday, acik)
    kaydet(P, H, O, B, OR, C, A, T, Hv, sec, acik)
    print("bitti", round(time.time() - t0), flush=True)


def kapi(E: dict, aday: tuple, ec: dict) -> dict[str, tuple]:
    """{alan: açık bloklar}. Karar blok başına ve alan başınadır: blok, canlı modelin (GEFS) yeniden tahminlerinde o alanın 16–35. gün kazancının %90 aralığı sıfırın üstündeyse ve gerçek zamanlı ECMWF koşularındaki (8 kış) kazancı eksi değilse açılır. E: `ekleme` çıktısı, ec: `denetim`in ECMWF blokları.

    Gerçek zamanlı GEFS karara girmez: üç kıştır. Sonuçları yazılır, arayüz söyler."""
    return {a: tuple(b for b in aday if E[b]["uzun"].get(a, (0, 0, 0))[1] > 0 and ec[b]["uzun"].get(a, (0,))[0] >= 0) for a in u.ALAN}


UZUN_BANT = {**{k: [PEN.index(k)] for k in ("h3", "h4", "h5")}, "uzun": [PEN.index(k) for k in ("h3", "h4", "h5")]}


def durum_kazanci(q: dict) -> dict:
    """{dönem: durum kaynaklarının yalnız modele göre kazancı}; q: `gercek_birlesik` çıktısı."""
    return {b: kazanc(*(((q[k][:, i] - q["y"][:, i]) ** 2).sum((-1, -2)) for k in ("p", "p0")), (q["y"][:, i] ** 2).sum((-1, -2)), q["K"]) for b, i in UZUN_BANT.items()}


def denetim(H: dict, O: dict, Lp: dict, GZ: dict, aday: tuple) -> dict:
    """Aday blokların tek tek gerçek zamanlı denetimi: {arşiv: {"n", "kis", "blok": {blok: {dönem: {alan: kazanç}}}}}. Açık kapalı ayrımı gözetilmez; yer basıncı gerçek zamanlı arşivlerde yoktur."""
    out = {}
    for t, (e, h, o) in GZ.items():
        x = out[t] = {"n": len(h["D"]), "kis": sorted({int(k) for k in h["kis"]}), "blok": {}}
        for b in aday:
            ks, ac = [("dog", f"yalniz_{b}")], dict.fromkeys(u.ALAN, (b,))
            B = birlesik(H[e], {a: O[e][a] for a in o}, Lp, ks, CEZA, ac)
            K = {a: durum_kazanci(gercek_birlesik(h, o[a], a, B[a], Lp, ks, ac)) for a in o}
            x["blok"][b] = {p: {a: K[a][p] for a in K} for p in UZUN_BANT}
    return out


ALAN_DE = {"z500": "500 hPa yüksekliğinde", "t850": "850 hPa sıcaklığında", "msl": "yer basıncında"}


def yargi(v: list[float] | None) -> str:
    return "ölçülemedi" if v is None else "ekledi" if v[1] > 0 else "kötüleştirdi" if v[2] < 0 else "doğrulanamadı"


def neden(b: str, g: dict, c: list[str], aday: tuple, Z: dict) -> str:
    """Bir bloğun neden açık ya da kapalı olduğu, yalnız kendi aralıklarından."""
    ve = lambda L: " ve ".join(ALAN_DE[a] for a in L)
    if b not in aday:
        return "modelin üstüne eklediği gösterilemedi"
    if not c:
        return "ECMWF yeniden tahminlerinde (10 üye) ekledi, her gün kullanılan modelin yeniden tahminlerinde doğrulanmadı"
    parca = [f"her gün kullanılan modelin yeniden tahminlerinde {ve(c)} ekledi"]
    for t, ad in (("ec", "ECMWF"), ("ge", "GEFS")):
        z = {a: yargi(Z[t]["blok"][b]["uzun"].get(a)) for a in c}
        parca.append(f"gerçek zamanlı {ad} koşularında ({Z[t]['n']} koşu, {len(Z[t]['kis'])} kış) " + ", ".join(f"{ve([a for a in c if z[a] == q])} {q}" for q in dict.fromkeys(z.values())))
    kalan = [a for a, v in g.items() if a not in c and v[1] > 0]
    if kalan:
        parca.append(f"{ve(kalan)} yeniden tahminlerde ekledi ama gerçek zamanlı ECMWF'te kazancı eksi çıktı, kullanılmadı")
    return "; ".join(parca)


def dokum(P: dict, aday: tuple, acik: dict) -> dict:
    """Ne kullanıldı, ne kullanılmadı, neden; hepsi yukarıdaki puanlardan. Yüzde: iklime göre MSE becerisi puanı, 16–35. gün birlikte."""
    y = lambda v: [round(100 * x, 2) for x in v[:3]]
    L, Z = [], P["denetim"]
    for b in (*(b for b in BLOK if b not in DOLASIM), "dolasim", "hepsi", "benzerler", "son_tahmin_hatasi"):
        g, e = (P["ekleme"][t].get(b, {}).get("uzun", {}) for t in ("gefsr", "ecr"))
        c = [a for a in u.ALAN if b in acik[a]]
        t = P["uzun_kayit"]["kume"].get(b if b in ("dolasim", "hepsi") else f"yalniz_{b}")
        L.append({"blok": b, "ad": AD.get(b, b), "canlida": c, "neden": neden(b, g, c, aday, Z), "modelin_ustune": {"gefs": {a: y(v) for a, v in g.items()}, "ecmwf": {a: y(v) for a, v in e.items()}},
                  "gercek_zamanli": {ad: {a: y(v) for a, v in Z[t_]["blok"][b]["uzun"].items()} for t_, ad in (("ec", "ecmwf"), ("ge", "gefs"))} if b in aday else None,
                  "tek_basina": {p: {a: y(v) for a, v in q.items()} for p, q in t.items()} if t else None})
    return {"model": "GEFSv12 üyeleri: kayma düzeltmesi ve sönüm yeniden tahminlerden; ≤ 15. gün IFS/AIFS ile pay (IFS 2019/20 sürümünün yeniden tahmininden)", "bloklar": L,
            "kapi": "Blok ve alan başına: her gün kullanılan modelin yeniden tahminlerinde 16–35. gün kazancının %90 aralığı sıfırın üstünde ve gerçek zamanlı ECMWF koşularındaki kazanç eksi değilse açık. Gerçek zamanlı GEFS (3 kış) karara girmez, denetim olarak yazılır.",
            "sinirlar": ["Açık bloğun kazancı, açılmasına karar verilen koşularda ölçülmüştür: olduğundan iyi görünebilir; bağımsız ölçü gerçek zamanlı koşulardır",
                         "GEFS yeniden tahmini 11 üyelidir, canlı 31 üye × 3 koşudur: sönüm üye sayısına göre hesapla düzeltilir; ayrıca GEFS'in 28, ECMWF'in 161 gerçek zamanlı koşusunda sınandı",
                         "GEFS'in 2, 4 ve 6. günü arşivde yok: katsayıları komşu günlerdendir, puanları yoktur",
                         "ECMWF arşivlerinde yer basıncı yok: yer basıncının IFS payı 500 hPa'nınkidir",
                         "AIFS'in geçmiş tahmini yok: IFS'in katsayıları kullanılır, ölçülmemiştir",
                         "ERA5 arşivi 2023-01-10'da biter: normaller 2004–2023 kışlarındandır, sonrasının iklim kayması yoktur",
                         "RMM 1974'ten önce yok: o yılların MJO'su bilgi yok sayılır",
                         "Arşivlerin kışları örtüşür (2007–2020): iki modelin sonuçları birbirinden bağımsız hava değildir"]}


def puan_ogrenme(P, H, O, B, OR, Lp, E0, N0, T, ks, t: str, acik: dict) -> None:
    """Yeniden tahmin arşivi: her kış yalnız öncekilerden öğrenilmiş katsayılarla."""
    B[t] = birlesik(H[t], O[t], Lp, ks, CEZA, acik)
    OR[t] = oranlar(O[t], B[t], H[t])
    q = next(iter(B[t].values()))
    kz = lambda b, x, y_: {p: kazanc(((b[x][:, i] - b["y"][:, i]) ** 2).sum(-1), ((b[y_][:, i] - b["y"][:, i]) ** 2).sum(-1), (b["y"][:, i] ** 2).sum(-1), b["K"]) for i, p in enumerate(PEN) if p in KISA}
    P["arsiv"][t] = {"n": len(q["K"]), "kis": [int(q["K"].min()), int(q["K"].max())], "kis_sayisi": len(np.unique(q["K"])), "ogrenmede_kosu": len(H[t]["D"]),
                     **{ad: {a: {p: r for p, r in puanla(b[k], b["y"], b["K"]).items() if p in ALTI} for a, b in B[t].items()} for ad, k in (("ham", "h"), ("kaymasiz", "x"), ("model", "p0"), ("birlesim", "p"))},
                     **{ad: {a: {p: r for p, r in q.items() if p in ALTI} for a, q in L.items()} for ad, L in taban_tahminler(H[t], O[t], B[t], E0, N0, T, Lp).items()},
                     "kayma_kazanci": {a: kz(b, "x", "h") for a, b in B[t].items()}, "sonum_kazanci": {a: kz(b, "p0", "x") for a, b in B[t].items()},
                     **paylar(H[t], O[t], B[t], OR[t], T)}


def puan_bagimsiz(P, B, OR, Lp, T, ks, t: str, e: str, h: dict, o: dict, acik: dict) -> None:
    """Gerçek zamanlı arşiv t (h, o): katsayılar, e yeniden tahminlerinin sınanan kıştan önceki kışlarından."""
    x = {a: gercek_birlesik(h, o[a], a, B[e][a], Lp, ks, acik) for a in o}
    al = lambda q: {p: r for p, r in puanla(*q).items() if p in ALTI}
    dk = {a: durum_kazanci(q) for a, q in x.items()}
    P["bagimsiz"][t] = {"n": len(h["D"]), "kis": sorted({int(k) for k in h["kis"]}), "uye": h["A"]["z500"].shape[1], "ogrenme": e,
                        "ham": {a: al((q["h"][q["m"]], q["y"][q["m"]], h["kis"][q["m"]])) for a, q in o.items()}, "model": {a: al((q["p0"], q["y"], q["K"])) for a, q in x.items()},
                        "durumla": {a: al((q["p"], q["y"], q["K"])) for a, q in x.items()},
                        "durum_kazanci": {b: {a: dk[a][b] for a in dk} for b in UZUN_BANT},
                        **paylar(h, o, {a: q | {"p": q["p0"]} for a, q in x.items()}, {a: {int(w): OR[e][a].get(int(w), OR[e][a][0] if t == "ge" else np.ones(len(PEN))) for w in np.unique(h["kis"])} for a in x}, T)}


def gercek_birlesik(h: dict, o: dict, a: str, b: dict, Lp: dict, ks: list, acik: dict) -> dict:
    """Gerçek zamanlı koşulara, öğrenme arşivinin yalnız önceki kışlarının birleştirme katsayılarıyla (üye sayısı farkı düzeltilerek)."""
    ia, bel = u.ALAN.index(a), [aday_tahminleri(Lp, h["D"], h["kis"], k) for k in ks]
    m = o["m"] & np.all([q[1] for q in bel] or [o["m"]], 0)
    p, K = o["p"][m].copy(), h["kis"][m]
    p0 = p.copy()
    for w in np.unique(K):
        e = u.egitim_maskesi(b["KK"], w)
        k = o["kat"][int(w)]
        g, q = u.uye_duzelt(b["G"][e].sum(0), b["hh"][e].sum(0), k, k["uye"], h["A"][a].shape[1])
        A = katsayi(g, q, [0])
        t = K == w
        p0[t] *= A[None, :, :1]
        if ks:
            A[UZUN] = katsayi(g, q, sutunlar(ks, acik, a), CEZA)[UZUN]
        p[t] *= A[None, :, :1]
        for i, (x, _) in enumerate(bel):
            p[t, :, :HEDEF_K] += A[None, :, i + 1, None] * x[m][t][:, :, ia]
    return {"p": p, "p0": p0, "y": o["y"][m], "K": K, "m": np.nonzero(m)[0]}


def kaydet(P, H, O, B, OR, C, A, T, Hv, sec, acik) -> None:
    """Bütün kışlarla son katsayılar → `havadrm/data/ufuk7i.npz`, puanlar → `ufuk7i.json`."""
    S = durum_son(A, T, Hv, sec)
    X, G, z = S["dosya"], geri(), np.load(OZ / "taban_b.npz")
    kalan = lambda x: np.concatenate([x[:, :HEDEF_K], x[:, HEDEF_K:].sum(1, keepdims=True)], 1).astype("f4")
    n00 = izgara_normal(sorted((s7g.KOK / "era").glob("*.npz")), _e00_b, {"normal": (2004, 2023), "gosterim": (1991, 2020)})
    gun = izgara_normal(sorted((KOK / "era").glob("*.npz")), _era_b, {str(c): (c - 20, c - 1) for c in CAG})
    kay = izgara_kayma()
    kat, katm, son = np.zeros((len(u.UYE_SAY), len(PEN), 3, len(sec) + 1)), np.zeros((len(u.UYE_SAY), len(PEN), 3)), {}
    for a in u.ALAN:
        i = u.ALAN.index(a)
        Vf = S["V"][i]
        X[f"psi_{a}"] = (Vf[:HEDEF_K] @ (z["v"] * z["k"])).astype("f4")
        X[f"normal_{a}"], X[f"gosterim_{a}"], X[f"kayma_{a}"] = n00["normal"][a], n00["gosterim"][a], kay[a].astype("f2")
        X[f"cag_{a}"] = np.stack([gun[str(c)][a] for c in CAG])
        for t, ad in (("gefsr", "gefs"), ("ecr", "ifs")):
            if a not in H[t]["A"]:
                continue
            AA, Y, K = H[t]["A"][a], H[t]["Y"][a], H[t]["kis"]
            q = son[ad] = dinamik_ogren(AA.mean(1), Y, pencerele(AA.mean(1)), pencerele(Y), K, uye_esdegisinti(AA, K), AA.shape[1], Vf)
            for k in ("C", "V", "S2", "Vy"):
                X[f"{k}_{ad}_{a}"] = kalan(q[k])
            X[f"uye_{ad}_{a}"], X[f"ceza_{ad}_{a}"], X[f"oran_{ad}_{a}"] = np.array(q["uye"]), q["ceza"].astype("f4"), OR[t][a][0].astype("f4")
        r = (T["Y"][a][:, PEN.index("h4")] @ Vf[HEDEF_K:].T).var(0)
        X[f"kalan_{a}"] = (r[:, None] * (Vf[HEDEF_K:] @ G) ** 2).sum(0).astype("f4") / r.sum()
        b = B["gefsr"][a]
        for j, N in enumerate(u.UYE_SAY):                                 # 11 üyeyle ölçülen katsayılar canlının etkin üye sayısına taşınır (`uye_duzelt`)
            g, h = u.uye_duzelt(b["G"].sum(0), b["hh"].sum(0), son["gefs"], son["gefs"]["uye"], N)
            katm[j, :, i] = katsayi(g, h, [0])[:, 0]
            kat[j, :, i] = katsayi(g, h, [0])
            kat[j, UZUN, i] = katsayi(g, h, sutunlar([("dog", f"yalniz_{q}") for q in sec], acik, a), CEZA)[UZUN]
        M = harita(b["p"], b["y"], b["K"], {w: q[i] for w, q in {w: np.stack([O["gefsr"][k]["V"][w] for k in u.ALAN]) for w in np.unique(b["K"])}.items()})
        X[f"becmse_{a}"], X[f"becpay_{a}"] = np.rint(np.clip(M["mse"], -1, 1) * 100).astype("i1"), np.rint(M["pay"] * 100).astype("i1")
        P.setdefault("harita", {})[a] = {p: {"beceri_ortanca": round(float(np.median(M["mse"][k])), 3), "guvenli_pay": round(float((M["pay"][k] >= .95).mean()), 3)} for k, p in enumerate(PEN) if p in ALTI}
    X["cag"], X["katsayi"], X["katsayi_model"] = np.array(CAG), kat.astype("f4"), katm.astype("f4")
    kp, kh = np.zeros((len(PEN), 3, 2)), np.ones((len(PEN), 3))
    for i, a in enumerate(u.ALAN):
        q = C.get(a) or C["z500"]                                         # ECMWF yeniden tahminlerinde yer basıncı yok: 500 hPa'nın payları kullanılır
        kp[:, i], kh[:, i] = q["pay"], np.minimum(q["oran"], 1)
    X["kaynak_pay"], X["kaynak_hata"] = kp.astype("f4"), kh.astype("f4")
    # gecikme: eski/yeni koşu payı oranı, iki alanın ortalaması; pencereler arasında vadenin ortasına göre doğrusal
    g = {p: np.mean([min(q[p]["pay_yeni_eski"][1] / max(q[p]["pay_yeni_eski"][0], .1), 1) for q in P["gecikme"].values()]) for p in ("s8", "s14", "s18", "s22", "s24")}
    orta = lambda p: sum(u.PENCERE[p]) / 2
    X["gecikme"] = np.interp([orta(p) for p in PEN], [0, *map(orta, g)], [0.02, *g.values()]).astype("f4")
    # benzerlerin tek başına çarpanı: uzun kayıttan
    L = durum_oku()
    al = lambda k: np.concatenate([(r[k] if k != "b" else r["ben"][AYAR_SEC])[r["kendi"]] for r in L.values()])
    b, y = al("b"), al("z")
    X["ben_sonum"] = np.clip((KOMSU @ (b * y).sum((0, 3))) / (KOMSU @ (b ** 2).sum((0, 3)) * 1.2), 0, 1).astype("f4")
    P["ben_sonum"] = {p: np.round(X["ben_sonum"][PEN.index(p)], 2).tolist() for p in KISA}
    P["katsayi"] = {p: {a: np.round(kat[-1, PEN.index(p), i], 2).tolist() for i, a in enumerate(u.ALAN)} for p in KISA}
    P["kaynak_pay"] = {p: {a: np.round(kp[PEN.index(p), i], 2).tolist() for i, a in enumerate(u.ALAN)} for p in ALTI}
    P["birlesim"] = {a: P["arsiv"]["gefsr"]["birlesim"][a] for a in u.ALAN}
    P["n"], P["kis"] = P["arsiv"]["gefsr"]["n"], P["arsiv"]["gefsr"]["kis"]
    P["benzer_ayar"] = list(AYAR_SEC)
    P["blok_payi"] = dict(zip(BLOK, np.round(X["ben_pay"], 3).tolist()))
    with open(u.VERI.with_suffix(".yarim"), "wb") as h:
        np.savez_compressed(h, **X)
    u.VERI.with_suffix(".yarim").rename(u.VERI)
    P["dosya_bayt"] = u.VERI.stat().st_size
    u.PUAN.write_text(json.dumps(P, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(u.VERI, P["dosya_bayt"], u.PUAN.stat().st_size, flush=True)


if __name__ == "__main__":
    is_, ek = sys.argv[1], sys.argv[2:]
    {"indirge": indirge, "durum": durum, "ogren": ogren}[is_](*(int(x) if x.isdigit() else x for x in ek))
