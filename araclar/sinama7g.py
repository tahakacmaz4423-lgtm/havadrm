"""7G geçmiş tahmin sınaması. Ağ yok: `araclar/arsiv7g.py`nin `.cache/7g` altına indirdiği alanları okur.

    python -m araclar.sinama7g ozet          alanlardan üye–gün ölçüleri (`.cache/7g/ozet`), kaldığı yerden sürer
    python -m araclar.sinama7g puan          ölçülerden sonuçlar (`havadrm/analysis/sinama7g.json`)

Tahmin   ec   ECMWF'in o gün yayımladığı uzatılmış tahminler, 50 üye, 2016–2022 (gerçek geçmiş tahmin)
         ge   NOAA GEFS işletme koşuları, 31 üye, 2020/21–2022/23 (gerçek geçmiş tahmin). Daha eski GEFS kışı yok; sapması ve ayarı öbür kışlardan (sınanan kış dışarıda) öğrenilir
         ecr  ECMWF'in 2019/20 kışındaki modelle önceki 20 yıl için yaptığı yeniden tahminler, 10 üye. O gün yayımlanmış tahmin değildir; eğitim ve geniş örnek içindir
Gerçek   ERA5 (yeniden analiz) ve METAR gözlemi ayrı ayrı; model başlangıç analizi doğrulamada kullanılmaz
Ölçüler canlı motorla aynı işlevlerden gelir (`fizik7g`).
"""
from __future__ import annotations

import sys
import warnings
from datetime import date
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from havadrm.analysis import fizik7g as f

KOK = Path(".cache/7g")
CARPAN = {"z500": 1, "t850": 100, "z1000": 10, "t1000": 100, "u300": 100, "v300": 100, "u850": 100, "v850": 100, "msl": 50}
NOKTA = {"balkan": ("t850", ((45, 20), (45, 30))), "oluk": ("z500", ((40, 20), (40, 30)))}      # `systems` günlük göstergelerinin noktaları (ham, işareti sonra çevrilir)


def ac(z, ad: str) -> np.ndarray:
    x = z[ad]
    y = x.astype("f4") / CARPAN[ad]
    y[x == -32768] = np.nan
    return y + 1000 if ad == "msl" else y


def olc(X: dict) -> dict[str, np.ndarray]:
    """[üye, gün] ham ölçüler; sıcaklıklar gerçek °C, sapma sonra çıkarılır. Hepsi alanda doğrusal ya da normalden bağımsızdır."""
    M = f.olcumler(X, X["t850"])
    for k, (a, P) in NOKTA.items():
        M[k] = np.mean([f.nokta(X[a], *p) for p in P], 0)
    n, d = X["t850"].shape[:2]
    m, g = np.meshgrid(np.arange(n), np.arange(d), indexing="ij")
    M["iz"] = f.yorunge(X["u850"], X["v850"], g.ravel(), m.ravel(), saat=(24, 48)).reshape(n, d, len(f.BASLA), 2, 2)
    M["tm"] = f.bloklu(X["z500"])
    for t in ("oluk", "sirt"):
        for k, v in f.eksen(X["z500"], t).items():
            M[f"{t}_{k}"] = v
    for k, v in f.jet(X["u300"], X["v300"]).items():
        M[f"jet_{k}"] = v
    return {k: v if v.dtype == bool else v.astype("f4") for k, v in M.items()}


def _ozet(p: Path) -> str:
    h = KOK / "ozet" / f"{p.parent.name}_{p.stem}.npz"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with np.load(p, allow_pickle=False) as z:
            if p.parent.name == "era":
                if p.stem.startswith("normal"):
                    X = {a: ac(z, a)[None] for a in ("t850", "u850", "v850")}
                    out = {k: v[0] for k, v in f.olcumler(X, X["t850"]).items() if k == "ist" or k.endswith("_t")}
                    out |= {k: np.mean([f.nokta(ac(z, a), *q) for q in P], 0) for k, (a, P) in NOKTA.items()}
                    out["z500"] = np.stack([f.nokta(ac(z, "z500"), la, lo) for la, lo in ((55, -10), (60, 0), (65, 20), (65, 30))], -1)
                else:
                    out = {k: v[0] for k, v in olc({a: ac(z, a)[None] for a in ("z500", "t850", "u850", "v850", "u300", "v300")}).items()}
                out["gun"] = z["gun"]
            elif p.parent.name == "ecr":
                A = {a: ac(z, a) for a in ("z500", "t850", "u850", "v850", "u300", "v300")}
                L = [olc({a: x[y] for a, x in A.items()}) for y in range(20)]
                out = {k: np.stack([q[k] for q in L]) for k in L[0]} | {"kosu": z["kosu"]}
            else:
                out = olc({a: ac(z, a) for a in ("z500", "t850", "u850", "v850", "u300", "v300")}) | {"kosu": np.array([f"{p.stem[:4]}-{p.stem[4:6]}-{p.stem[6:]}"])}
                if "u10" in z.files:
                    out["u10"] = z["u10"]
    g = h.with_suffix(".yarim.npz")
    np.savez(g, **out)
    g.rename(h)
    return h.name


def ozet(is_: int = 2) -> None:
    (KOK / "ozet").mkdir(parents=True, exist_ok=True)
    P = [p for k in ("era", "ec", "ecr", "ge") for p in sorted((KOK / k).glob("*.npz")) if ".y" not in p.name and not (KOK / "ozet" / f"{k}_{p.stem}.npz").exists()]
    with ProcessPoolExecutor(is_) as ex:
        for n in ex.map(_ozet, P):
            print(n, flush=True)


# --- puanlama --------------------------------------------------------------------------------------------

BANT = ((1, 7), (8, 14), (15, 21), (22, 28), (29, 35))
SAPAN = ("ist", "balkan", "oluk", *(f"{k}_t" for k in f.KAPI))
SIKLIK = {"balkan": .184, "oluk": .178}
KISLAR_ECR = range(2005, 2019)                                            # önceki en az altı kış yalnız eğitim
kis = lambda d: int((d.astype("M8[M]") + np.timedelta64(3, "M")).astype(str)[:4]) - 1      # ekim–mayıs → başladığı yıl
_doy = lambda d: (d - d.astype("M8[Y]")).astype(int)
_har = lambda d: np.stack([np.ones(len(d))] + [g(2 * np.pi * k * _doy(d) / 365.25) for k in (1, 2) for g in (np.cos, np.sin)], 1)


def era() -> tuple[dict, dict]:
    """(sürekli kışlar {kış: ölçüler [gün]}, bütün günler {ölçü: dizi}) yeniden analizden."""
    W, A = {}, {k: [] for k in (*SAPAN, "gun")}
    for p in sorted((KOK / "ozet").glob("era_*.npz")):
        z = {k: v for k, v in np.load(p).items()}
        z["gun"] = z["gun"].astype("M8[D]")
        if "normal" not in p.name:
            W[kis(z["gun"][0])] = z
        for k in A:
            A[k].append(z[k])
    return W, {k: np.concatenate(v) for k, v in A.items()}


class Normal:
    """Kış w için normal: yalnız w'den önceki 20 kışın yeniden analizinden. Tahminin düzey farkı: yalnız w'den önceki kışlarda doğrulanan yeniden tahminlerden, vade vade."""

    def __init__(self, A):
        self.A, self.w = A, np.array([kis(d) for d in A["gun"]])
        self.C, self.D = {}, {}

    def __call__(self, ad, w, gun):
        if (ad, w) not in self.C:
            m = (self.w < w) & (self.w >= w - 20)
            self.C[ad, w] = np.linalg.lstsq(_har(self.A["gun"][m]), self.A[ad][m], rcond=None)[0]
        return _har(gun) @ self.C[ad, w]


def hazirla(M: dict, gun: np.ndarray, w: int, N: Normal, kay: dict | None) -> dict:
    """Ham ölçüler [üye, gün] → sapmalar ve gösterge (üç gün ortalama, soğuk/alçak artı, sd)."""
    Q = {k: v for k, v in M.items() if k not in ("gun", "kosu")}
    for k in SAPAN:
        Q[k] = M[k] - N(k, w, gun) - (kay[k] if kay else 0)
    I, Q["sis"] = f.gosterge(Q)
    Q |= {f"i_{k}": v for k, v in I.items()}
    Q["soguk"] = Q["ist"] <= -f.SD
    Q["varis"] = f.varislar(Q["ist"], Q["adv"])
    return Q


def rotalar(Q: dict) -> dict[tuple[int, int], str]:
    n = Q["ist"].shape[1]
    return {(m, k): f.rota(f.kanitlar(Q, m, k, Q["iz"][m])) for m, k in zip(*np.nonzero(Q["varis"])) if 1 <= k < n}
ARA: set[str] = set()                                                    # perşembe dışındaki dosyalardan gelen yeniden tahminler: olay sayan sınamalara (sistem, yol) girmez; olasılık sınamasına girer (aralığı kış kış örneklenir)


def kosular(tur: str) -> list[tuple[str, dict]]:
    """[(koşu günü, ham ölçüler [üye, gün])]"""
    out = []
    for p in sorted((KOK / "ozet").glob(f"{tur}_*.npz")):
        z = {k: v for k, v in np.load(p).items()}
        K = [str(k) for k in np.atleast_1d(z.pop("kosu"))]
        ara = date.fromisoformat(f"{p.stem[-8:-4]}-{p.stem[-4:-2]}-{p.stem[-2:]}").weekday() != 3
        if ara and tur == "ec":                                           # yalnız perşembeler: aynı sistem üç gün arayla iki kez sayılmasın
            continue
        if ara and tur == "ecr":
            ARA.update(K)
        out += [(K[0], z)] if tur in ("ec", "ge") else [(g, {k: v[i] for k, v in z.items()}) for i, g in enumerate(K)]
    return out


def topla(tur: str, W: dict, N: Normal, fark: dict) -> list[dict]:
    """Koşu başına bir kayıt: tahmin ve gerçek yan yana. fark: {kış: [(ölçü farkları [gün])]} yeniden tahminlerden birikir; kış w yalnız w'den öncekileri kullanır. GEFS'te (ge) kış w dışarıda bırakılır."""
    H = [(g, z) for g, z in kosular(tur)]
    out = []
    if tur in ("ecr", "ge"):
        for g, z in H:
            d = np.datetime64(g) + np.arange(36)
            w = kis(d[0])
            if (e := gercek(W, d)) is not None:
                fark.setdefault(w, []).append({k: z[k].mean(0) - e[k] for k in SAPAN})
    for g, z in H:
        d = np.datetime64(g) + np.arange(36)
        w = kis(d[0])
        e = gercek(W, d)
        if e is None:
            continue
        L = [x for y, v in fark.items() if (y != w if tur == "ge" else y < max(w, KISLAR_ECR[0])) for x in v]
        if not L:                                                         # başka kış yoksa sapma öğrenilemez; koşu puanlanmaz
            continue
        kay = {k: np.convolve(np.pad(np.mean([x[k] for x in L], 0), 3, mode="edge"), np.ones(7) / 7, "valid") for k in SAPAN}
        E = {k: v[None] for k, v in e.items() if k != "gun"}
        Q, G = hazirla(z, d, w, N, kay), W[w]["Q"]
        i = int((d[0] - W[w]["gun"][0]).astype(int))
        out.append({"kosu": g, "kis": w, "gun": d, "Q": Q, "R": rotalar(Q), "G": {k: v[0, i:i + 36] for k, v in G.items()}, "GR": {k - i: r for (_, k), r in W[w]["R"].items() if 0 <= k - i < 36}})
        del E
    return out


def gercek(W: dict, d: np.ndarray) -> dict | None:
    w = kis(d[0])
    if w not in W:
        return None
    i = int((d[0] - W[w]["gun"][0]).astype(int))
    if i < 0 or i + 36 > len(W[w]["gun"]) or (W[w]["gun"][i:i + 36] != d).any():
        return None
    return {k: W[w][k][i:i + 36] for k in SAPAN}


def yukle() -> tuple[dict, list, list, list]:
    warnings.simplefilter("ignore")
    W, A = era()
    N = Normal(A)
    for w, z in W.items():
        z["Q"] = hazirla({k: v[None] for k, v in z.items() if k != "gun"}, z["gun"], w, N, None)
        z["R"] = rotalar(z["Q"])
    fark: dict = {}
    r = topla("ecr", W, N, fark)
    return W, r, topla("ec", W, N, fark), topla("ge", W, N, {})


# haftalık olasılık sınaması
MODEL = {"takvim": (), "iki": ("x1", "x2"), "alan": ("p",), "ikisi": ("x1", "x2", "p")}


def satirlar(R: list[dict], b: tuple[int, int]) -> list[dict]:
    out = []
    for r in R:
        s = slice(b[0], b[1] + 1)
        Q, G = r["Q"], r["G"]
        t = (r["gun"][sum(b) // 2] - np.datetime64(f"{r['kis'] + 1}-01-15")).astype(int) / 45
        n = len(Q["ist"])
        lj = lambda k: float(np.log((k + .5) / (n - k + .5)))
        out.append({"kis": r["kis"], "kosu": r["kosu"], "t": t, "x1": float(Q["i_balkan"][:, s].mean()), "x2": float(Q["i_oluk"][:, s].mean()),
                    **{f"p_{h}": lj(int(Q[a][:, s].any(1).sum())) for h, a in (("duzen", "sis"), ("soguk", "soguk"))},
                    "duzen": int(G["sis"][s].any()), "soguk": int(G["soguk"][s].any())})
    return out


def tahminler(egitim: list[dict], sinama: list[dict], hedef: str, disarida: bool = False) -> dict[str, np.ndarray]:
    """Her kış yalnız kendinden önceki kışların satırlarıyla eğitilir; `disarida`: sınanan kış dışında kalan bütün kışlarla (yalnız GEFS)."""
    from araclar.endeks_katki import olasilik
    X = lambda L, m: np.array([[r["t"], r["t"] ** 2] + [r[f"p_{hedef}" if k == "p" else k] for k in MODEL[m]] for r in L], float)
    out = {m: np.full(len(sinama), np.nan) for m in MODEL}
    for w in sorted({r["kis"] for r in sinama}):
        E, I = [r for r in egitim if (r["kis"] != w if disarida else r["kis"] < w)], [i for i, r in enumerate(sinama) if r["kis"] == w]
        for m in MODEL:
            out[m][I] = olasilik(X(E, m), np.array([r[hedef] for r in E], float), X([sinama[i] for i in I], m))
    return out


def brier(P: dict, y: np.ndarray, k: np.ndarray, taban: str, m: str, tekrar: int = 2000) -> list[float]:
    """[beceri, %5, %95]: 1 − Brier(m)/Brier(taban); aralık kışların yeniden örneklenmesinden."""
    A, B = (P[taban] - y) ** 2, (P[m] - y) ** 2
    K = np.unique(k)
    S = np.array([[A[k == w].sum(), B[k == w].sum()] for w in K])
    r = np.random.default_rng(7).integers(0, len(K), (tekrar, len(K)))
    q = S[r].sum(1)
    return [round(float(x), 3) for x in (1 - S[:, 1].sum() / S[:, 0].sum(), *np.percentile(1 - q[:, 1] / q[:, 0], (5, 95)))]


def olasilik_sinama(ecr: list, ec: list, ge: list) -> dict:
    out = {}
    for ad, T in (("ecr", [r for r in ecr if r["kis"] in KISLAR_ECR]), ("ec", ec), *([("ge", ge)] if len({r["kis"] for r in ge}) > 1 else [])):
        for hedef in ("duzen", "soguk"):
            for b in BANT:
                E, S = satirlar(ge if ad == "ge" else ecr, b), satirlar(T, b)
                P, y, k = tahminler(E, S, hedef, ad == "ge"), np.array([r[hedef] for r in S]), np.array([r["kis"] for r in S])
                out[f"{ad}/{hedef}/{b[0]}-{b[1]}"] = {"n": len(S), "olay": int(y.sum()), "kis": len(set(k)), "brier": {m: round(float(((p - y) ** 2).mean()), 4) for m, p in P.items()},
                                                    "takvime": {m: brier(P, y, k, "takvim", m) for m in ("iki", "alan", "ikisi")}, "ikiye": {m: brier(P, y, k, "iki", m) for m in ("alan", "ikisi")}}
    return out


# sistem, rota, değişim

def donem(v: np.ndarray, ara: int = 1) -> list[tuple[int, int]]:
    """Günlük bool → en az iki gün süren dönemler; `ara` günlük kesinti bölmez (motorun kuralı)."""
    out = []
    for i in np.flatnonzero(v):
        if out and i - out[-1][1] <= ara + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return [(int(a), int(b)) for a, b in out if b > a]


def ilan(Q: dict, esik: float | None = None) -> np.ndarray:
    """Motorun sistem ölçütü [gün] bool: bir göstergede üye payı, uzun dönem sıklığını iki standart hatadan çok aşıyor (`senaryo7f.sinir`); esik verilirse pay ≥ esik."""
    n = len(Q["ist"])
    V = []
    for k, q in SIKLIK.items():
        x = (Q[f"i_{k}"] >= 1).mean(0) >= (esik or q + 2 * (q * (1 - q) / n) ** .5)
        y = np.pad(x, 1)
        V.append(x & (y[:-2] | y[2:]))
    return np.any(V, 0)


def _eslesme(P: list[tuple], G: np.ndarray, pay: int = 2) -> tuple[list, list]:
    """(gerçek dönem yakalandı mı [(ilk gün, bool)], ilan doğru muydu [(ilk gün, bool)]); yer değiştirme payı ±2 gün."""
    E = donem(G)
    a = [(e[0], any(p[0] <= e[0] + pay and p[1] >= e[0] - pay for p in P)) for e in E]
    b = [(p[0], any(e[0] <= p[1] + pay and e[1] >= p[0] - pay for e in E)) for p in P]
    return a, b


def sistem_sinama(T: list, W: dict, esik=None) -> dict:
    """Vade dilimine göre yakalama ve yanlış ilan; "rastgele": aynı ilanlar başka kışların aynı takvim günlerindeki gerçeğe karşı sayılınca çıkan oranlar."""
    say = {b: np.zeros((2, 4)) for b in BANT}
    for r in T:
        if r["kosu"] in ARA:                                              # haftanın ikinci koşusu: aynı sistem iki kez sayılmasın
            continue
        P = donem(ilan(r["Q"], esik))
        P = [p for p in P if p[1] >= 1]
        diger = []
        for w in W:
            if w != r["kis"]:
                try:
                    d = r["gun"].astype("M8[D]") + (np.datetime64(f"{w}-10-01") - np.datetime64(f"{r['kis']}-10-01")).astype(int)
                    i = int((d[0] - W[w]["gun"][0]).astype(int))
                    if 0 <= i and i + 36 <= len(W[w]["gun"]):
                        diger.append(W[w]["Q"]["sis"][0, i:i + 36])
                except ValueError:
                    continue
        for j, L in ((0, [r["G"]["sis"]]), (1, diger)):
            for g in L:
                a, b = _eslesme(P, g)
                for q, k in ((a, 0), (b, 2)):
                    for i, v in q:
                        for x in BANT:
                            if x[0] <= i <= x[1]:
                                say[x][j, k] += 1
                                say[x][j, k + 1] += v
    return {f"{b[0]}-{b[1]}": {"gercek": int(s[0, 0]), "yakalanan": int(s[0, 1]), "ilan": int(s[0, 2]), "yanlis": int(s[0, 2] - s[0, 3]), "rastgele_yakalama": round(s[1, 1] / max(s[1, 0], 1), 2),
                               "rastgele_yanlis": round(1 - s[1, 3] / s[1, 2], 2) if s[1, 2] else None} for b, s in say.items()}


def erken(T: list, esik=None) -> dict:
    """Her gerçek dönem için: ondan önceki koşular en yeniden geriye doğru kesintisiz kaç gün önceye kadar sistemi ilan etmişti."""
    D: dict = {}
    for r in T:
        P = [p for p in donem(ilan(r["Q"], esik)) if p[1] >= 1]
        for e in donem(r["G"]["sis"]):
            if e[0] >= 1:
                D.setdefault(str(r["gun"][e[0]]), []).append((e[0], any(p[0] <= e[0] + 2 and p[1] >= e[0] - 2 for p in P)))
    out = []
    for g, L in D.items():
        L.sort()
        if L[0][0] > 7 or L[-1][0] < 28:                                  # hem yakın hem uzak koşusu olan dönemler
            continue
        n = next((i for i, x in enumerate(L) if not x[1]), len(L))
        out.append(L[n - 1][0] if n else 0)
    q = np.array(out)
    return {"donem": len(q), "ortanca": float(np.median(q)) if len(q) else None, "hic": int((q == 0).sum()), "en_az_8": int((q >= 8).sum()), "en_az_15": int((q >= 15).sum())}


def rota_sinama(T: list) -> dict:
    """Gerçek varışların (yeniden analiz) rotası ile o varışın ±2 gününde soğuğu getiren üyelerin en kalabalık rotası. Yalnız Balkanlar/Karadeniz diye ayrılabilen gerçek varışlar puanlanır."""
    out = {}
    for b in BANT:
        S = []
        for r in T:
            if r["kosu"] in ARA:                                          # haftanın ikinci koşusu: aynı varış iki kez sayılmasın
                continue
            for k, g in r["GR"].items():
                if not b[0] <= k <= b[1]:
                    continue
                U: dict = {}
                for (m, q), y in r["R"].items():
                    if abs(q - k) <= 2:
                        U.setdefault(m, (abs(q - k), y))
                        U[m] = min(U[m], (abs(q - k), y))
                c = {y: sum(v[1] == y for v in U.values()) for y in ("balkan", "karadeniz", "karma", "belirsiz")}
                n = len(r["Q"]["ist"])
                on = None if sum(c.values()) < max(3, .1 * n) or c["balkan"] == c["karadeniz"] else "balkan" if c["balkan"] > c["karadeniz"] else "karadeniz"
                S.append((r["kis"], g, on, sum(c.values()) / n, c))
        A = [s for s in S if s[1] in f.YOL]
        P = [s for s in A if s[2]]
        out[f"{b[0]}-{b[1]}"] = {"varis": len(S), "gercek": {y: sum(s[1] == y for s in S) for y in ("balkan", "karadeniz", "karma", "belirsiz")}, "varan_uye": round(float(np.mean([s[3] for s in S])), 2) if S else None,
                                 "puanlanan": len(P), "dogru": sum(s[1] == s[2] for s in P), "hep_karadeniz": sum(s[1] == "karadeniz" for s in P),
                                 "uye_payi": [round(float(np.mean([s[4][s[1]] / max(s[4]["balkan"] + s[4]["karadeniz"], 1) for s in P])), 2) if P else None]}
    return out


def degisim_sinama(ecr: list, T: list, hedef: str = "soguk") -> dict:
    """Aynı geçerli hafta için bir hafta arayla iki koşu: üye payı en az 10 puan arttı/azaldı dendiğinde ne oldu? "yeni": yeni koşunun kendi payından öğrenilmiş olasılık (önceki kışlardan)."""
    from araclar.endeks_katki import olasilik
    alan = {"soguk": "soguk", "duzen": "sis"}[hedef]
    out = {}
    pay = lambda r, b: float(r["Q"][alan][:, b[0]:b[1] + 1].any(1).mean())
    lj = lambda p, n: float(np.log((p * n + .5) / (n - p * n + .5)))

    def cift(R, b, b2):
        X = {r["kosu"]: r for r in R}
        L = []
        for r in R:
            e = X.get(str(np.datetime64(r["kosu"]) - 7))
            if e:
                n = len(r["Q"]["ist"])
                p, q = pay(r, b), pay(e, b2)
                L.append((r["kis"], p, q, lj(p, n), lj(q, n), int(r["G"][alan][b[0]:b[1] + 1].any())))
        return L
    for b, b2 in zip(BANT[:4], BANT[1:]):
        E, S = cift(ecr, b, b2), cift(T, b, b2)
        p1, p2, y, d, k = [], [], [], [], []
        for w in sorted({s[0] for s in S}):
            e, s = np.array([x for x in E if x[0] < w]), np.array([x for x in S if x[0] == w])
            p1 += list(olasilik(e[:, [3]], e[:, 5], s[:, [3]]))
            p2 += list(olasilik(e[:, [3, 4]], e[:, 5], s[:, [3, 4]]))
            y, d, k = y + list(s[:, 5]), d + list(s[:, 1] - s[:, 2]), k + [w] * len(s)
        p1, p2, y, d, k = map(np.array, (p1, p2, y, d, k))
        z = lambda m: {"n": int(m.sum()), "oldu": round(float(y[m].mean()), 2), "beklenen": round(float(p1[m].mean()), 2)} if m.any() else {"n": 0}
        out[f"{b[0]}-{b[1]}"] = {"guclendi": z(d >= .1), "ayni": z(abs(d) < .1), "zayifladi": z(d <= -.1), "eski_kosu_katkisi": brier({"a": p1, "b": p2}, y, k, "a", "b")}
    return out


def kar_etiketi(ad: str) -> dict:
    import csv
    import json
    if ad == "era5":
        return {"var": set(json.loads(Path("havadrm/data/era5_istanbul_snow.json").read_text())["snow_days"]), "gun": None}
    R = list(csv.DictReader(Path("ornek/sinama7g/kar_metar.csv").open()))
    return {"var": {r["tarih"] for r in R if max(int(r["saat_LTBA"] or 0), int(r["saat_LTFJ"] or 0)) >= 3}, "gun": {r["tarih"] for r in R if r["belirgin"] != ""}}


def kar_sinama(ecr: list, ec: list) -> dict:
    """İstanbul'da kar: gözlem (METAR, en az 3 saat) yalnız yayımlanmış tahminlerde; geniş örnekte yeniden analiz etiketi (≥ 1 cm). Tahmin değişkeni bölgesel düzen ve İstanbul üstündeki soğuğun üye payıdır."""
    out = {}
    H, O = kar_etiketi("era5"), kar_etiketi("metar")
    for ad, T, K in (("ecr/era5", [r for r in ecr if r["kis"] in KISLAR_ECR], H), ("ec/era5", ec, H), ("ec/metar", ec, O)):
        for b in BANT:
            def etiket(R, K):
                L = satirlar(R, b)
                for r, s in zip(R, L):
                    G = [str(x) for x in r["gun"][b[0]:b[1] + 1]]
                    s["p_kar"], s["kar"] = s["p_soguk"], int(any(g in K["var"] for g in G))
                    s["ok"] = K["gun"] is None or all(g in K["gun"] for g in G)
                return L
            E, S = etiket(ecr, H), [s for s in etiket(T, K) if s["ok"]]
            P, y, k = tahminler(E, S, "kar"), np.array([s["kar"] for s in S]), np.array([s["kis"] for s in S])
            out[f"{ad}/{b[0]}-{b[1]}"] = {"n": len(S), "olay": int(y.sum()), "takvime": {m: brier(P, y, k, "takvim", m) for m in ("iki", "alan", "ikisi")}}
    return out


# güzergâhları ayıran atmosfer koşulları

SINIF = ("karadeniz", "balkan", "karma", "italya", "dogu")
MEK = {"sirt_yer": None, "sirt_guc": None, "sirt_egim": None, "oluk_yer": None, "oluk_guc": None, "oluk_egim": None, "oluk_degisim": None, "jet_kuzey": 1, "jet_guney": 1, "jet_turkiye": 0}


def _ornekler(Q: dict, R: dict, ilk: int = 4, son: int = 99) -> list[tuple]:
    """[(sınıf, öncü ölçüler)]: varış gününden (ulaşmayanlarda kapının ilk soğuduğu günden) önceki üç gün ve o günün ortalaması."""
    from havadrm.analysis import alan7g as al
    n, d = Q["ist"].shape
    A = [(m, k, y) for (m, k), y in R.items() if y != "belirsiz"]
    var = np.zeros((n, d + 8), bool)
    for m, k in zip(*np.nonzero(Q["soguk"])):
        var[m, max(k - 4, 0):k + 5] = True
    for kapi, ad in (("italya", "italya"), ("kafkasya", "dogu")):
        s = (Q[f"{kapi}_t"] <= -f.SD) & (Q[f"{kapi}_v"] < 0) & (Q[f"{kapi}_adv"] < 0)
        for m in range(n):
            en = -99
            for k in np.flatnonzero(s[m]):
                if k - en > 7 and not var[m, k]:
                    A.append((m, int(k), ad))
                en = k
    out = []
    for m, k, y in A:
        if ilk <= k <= son:
            g = slice(k - 3, k + 1)
            with np.errstate(all="ignore"):
                v = [float(np.nanmean(Q[a][m, g] if j is None else Q[a][m, g, j])) for a, j in MEK.items()]
            v += [float((Q["tm"][m, g][:, (f.LO >= x) & (f.LO <= z)]).any(1).mean()) for x, z in al.KUSAK.values()]
            out.append((y, v))
    return out


def mekanizma(ecr: list, W: dict) -> dict:
    """Her güzergâhın öncü ölçülerde öbür güzergâhlardan farkı (ortak oynamaya bölünmüş): yeniden tahmin üyelerinde ve bağımsız olarak yeniden analizde. "tutarli": iki kaynakta aynı işaret,
    tahminde |fark| ≥ 0,25 ve yeniden analizde |fark| ≥ iki standart hata. Eşlik eden koşuldur, neden kanıtı değildir."""
    from havadrm.analysis import alan7g as al
    AD = [*MEK, *(f"blok_{b}" for b in al.KUSAK)]
    X = [_ for r in ecr for _ in _ornekler(r["Q"], r["R"], 4, 21)]
    Y = [_ for w, z in W.items() for _ in _ornekler(z["Q"], z["R"])]
    out = {"n": {s: [sum(x[0] == s for x in X), sum(y[0] == s for y in Y)] for s in SINIF}, "fark": {}}
    for s in SINIF:
        L = {}
        for i, a in enumerate(AD):
            D = []
            for Z in (X, Y):
                v, m = np.array([z[1][i] for z in Z]), np.array([z[0] == s for z in Z])
                ok = np.isfinite(v)
                v, m = v[ok], m[ok]
                D += [(v[m].mean() - v[~m].mean()) / v.std(), (1 / m.sum() + 1 / (~m).sum()) ** .5, float(v[m].mean()), float(v[~m].mean())]
            if np.sign(D[0]) == np.sign(D[4]) and abs(D[0]) >= .25 and abs(D[4]) >= 2 * D[5]:
                L[a] = {"tahmin": round(float(D[0]), 2), "analiz": round(float(D[4]), 2), "ortalama": [round(D[6], 2), round(D[7], 2)]}
        out["fark"][s] = dict(sorted(L.items(), key=lambda q: -abs(q[1]["analiz"])))
    return out


# canlı raporun kullandığı özet

def kalibre(ecr: list) -> dict:
    """{hedef/vade: {"b", "m", "s"}}: mevsim, iki bölgesel gösterge ve üye payından haftalık olasılığa geçiş ("ikisi" modeli); bütün yeniden tahmin kışlarından. Becerisi sınanmamış vade için rapor bunu kullanmaz."""
    from scipy.optimize import minimize
    out = {}
    for h in ("duzen", "soguk"):
        for b in BANT:
            L = satirlar(ecr, b)
            X, y = np.array([[r["t"], r["t"] ** 2, r["x1"], r["x2"], r[f"p_{h}"]] for r in L]), np.array([r[h] for r in L], float)
            m, s = X.mean(0), X.std(0)
            Z = np.c_[np.ones(len(X)), (X - m) / s]
            g = lambda w: np.logaddexp(0, Z @ w).sum() - y @ (Z @ w) + 2.5 * (w[1:] ** 2).sum()
            w = minimize(g, np.zeros(6), method="BFGS").x
            out[f"{h}/{b[0]}-{b[1]}"] = {"b": [round(float(x), 4) for x in w], "m": [round(float(x), 4) for x in m], "s": [round(float(x), 4) for x in s], "siklik": round(float(y.mean()), 3)}
    return out


def karsilik(T: list) -> dict:
    """{hedef/vade: [[payın alt sınırı, üst sınırı, hafta, gerçekleşen]]}: yayımlanmış tahminde verilen üye payı ve sonrasında olan."""
    out = {}
    for h, k in (("duzen", "sis"), ("soguk", "soguk")):
        for b in BANT[:3]:
            P = np.array([[r["Q"][k][:, b[0]:b[1] + 1].any(1).mean(), r["G"][k][b[0]:b[1] + 1].any()] for r in T])
            out[f"{h}/{b[0]}-{b[1]}"] = [[lo, hi, int(m.sum()), int(P[m, 1].sum())] for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)) if (m := (P[:, 0] >= lo) & (P[:, 0] < hi)).any()]
    return out


def guvenirlik(ecr: list, ec: list) -> dict:
    """{hedef/vade: [[söylenen olasılık (yüzde), hafta, gerçekleşen, %5, %95]]}: "%40" denen haftaların kaçında oldu. Tahminler kış dışıdır; satır, söylenenin 10 puan altı ve üstüdür, uçtaki iki sözün haftaları ortadakilere girmez
    (ilk satır %5'ten az, son satır %95'ten çok). Yayımlanmış tahmin ile, onunla aynı olayları paylaşmasın diye ondan 2019/20 öncesi çıkarılan örnek: 2005/06–2018/19 yeniden tahmin, sonrası yayımlanmış. Aralık kışların yeniden örneklenmesindendir."""
    out = {}
    T = [r for r in ecr if r["kis"] in KISLAR_ECR] + [r for r in ec if r["kis"] > KISLAR_ECR[-1]]
    for h in ("duzen", "soguk"):
        for b in BANT[:2]:
            S = satirlar(T, b)
            p, y, k = tahminler(satirlar(ecr, b), S, h)["ikisi"], np.array([r[h] for r in S]), np.array([r["kis"] for r in S])
            K, L = np.unique(k), []
            for c in range(0, 101, 5):
                m = p < .05 if c == 0 else p > .95 if c == 100 else (p >= max(.05, c / 100 - .1)) & (p <= min(.95, c / 100 + .1))
                if m.sum() < 10:
                    continue
                q = np.array([[m[k == w].sum(), y[m & (k == w)].sum()] for w in K])[np.random.default_rng(7).integers(0, len(K), (2000, len(K)))].sum(1)
                q = q[q[:, 0] > 0]
                L.append([c, int(m.sum()), int(y[m].sum()), *(round(float(x), 2) for x in np.percentile(q[:, 1] / q[:, 0], (5, 95)))])
            out[f"{h}/{b[0]}-{b[1]}"] = L
    return out


def kayan(ecr: list, ec: list) -> dict:
    """{hedef: {arşiv: [[pencerenin ilk günü, kazanç, %5, %95]]}}: yedi günlük pencere gün gün kaydırılınca takvime göre kazanç. Becerinin hangi gün bittiğini değil, nasıl azaldığını gösterir."""
    out: dict = {}
    for h in ("duzen", "soguk"):
        for ad, T in (("ecr", [r for r in ecr if r["kis"] in KISLAR_ECR]), ("ec", ec)):
            for i in range(1, 30, 2):
                S = satirlar(T, (i, i + 6))
                P = tahminler(satirlar(ecr, (i, i + 6)), S, h)
                out.setdefault(h, {}).setdefault(ad, []).append([i, *brier(P, np.array([r[h] for r in S]), np.array([r["kis"] for r in S]), "takvim", "ikisi")])
    return out


def denetim(T: list) -> dict:
    """Tablonun paydaları: satırlardaki sistemlerin ayrı sayısı, 35. günde kesilenler ve başlangıcı da tutan ilanlar (bire bir eşleme, sistemin başlangıcı ilanın ±2 gününde)."""
    ayri, yak, kesik, S = set(), set(), 0, {f"{b[0]}-{b[1]}": [0, 0] for b in BANT}
    bant = lambda i: next((f"{b[0]}-{b[1]}" for b in BANT if b[0] <= i <= b[1]), None)
    for r in T:
        if r["kosu"] in ARA:
            continue
        P, E = [p for p in donem(ilan(r["Q"])) if p[1] >= 1], donem(r["G"]["sis"])
        kesik += bool(r["G"]["sis"][35] and not r["G"]["sis"][33:35].any())
        bos = [e for e in E if e[0] >= 1]
        for (i, v), e in zip(_eslesme(P, r["G"]["sis"])[0], E):
            if bant(i):
                ayri.add(str(r["gun"][e[0]]))
                yak |= {str(r["gun"][e[0]])} if v else set()
        bos = list(E)
        for p in P:
            e = next((e for e in bos if p[0] - 2 <= e[0] <= p[1] + 2), None)
            if e:
                bos.remove(e)
            if bant(p[0]):
                S[bant(p[0])][0] += 1
                S[bant(p[0])][1] += e is None
    return {"ayri_sistem": len(ayri), "ayri_yakalanan": len(yak), "gun35_kesilen": kesik, "baslangici_tutmayan": S}


def puan() -> None:
    W, r, c, g = yukle()
    print(len(W), len(r), len(c), len(g), {w: sum(x["kis"] == w for x in c) for w in W})
    import json
    S = {"olasilik": olasilik_sinama(r, c, g), "kar": kar_sinama(r, c)}
    e = [x for x in r if x["kis"] in KISLAR_ECR]
    for ad, T in (("ecr", e), ("ec", c), *([("ge", g)] if g else [])):
        S |= {f"karsilik_{ad}": karsilik(T), f"sistem_{ad}": sistem_sinama(T, W), f"sistem50_{ad}": sistem_sinama(T, W, .5), f"erken_{ad}": erken(T), f"erken50_{ad}": erken(T, .5), f"rota_{ad}": rota_sinama(T), **({} if ad == "ge" else {f"degisim_{ad}": degisim_sinama(r, T)})}
    S |= {"mekanizma": mekanizma(r, W), "kalibre": kalibre(r), "guvenirlik": guvenirlik(r, c), "kayan": kayan(r, c), "denetim": {"ec": denetim(c)}}
    for a, v in S.items():
        print("==", a)
        for k, x in v.items():
            print("  ", k, x)
    say = lambda T: {"kosu": len(T), "kis": f"{min(x['kis'] for x in T)}/{(min(x['kis'] for x in T) + 1) % 100:02d}–{max(x['kis'] for x in T)}/{(max(x['kis'] for x in T) + 1) % 100:02d}", "ilk": min(x["kosu"] for x in T), "son": max(x["kosu"] for x in T)}
    N = Normal(era()[1])                                                    # canlı ölçülerin normali: sınamayla aynı tanım, son 20 kış
    for k in (*SAPAN,):
        N(k, 2022, np.array(["2022-01-01"], "M8[D]"))
    S["normal"] = {"kis": [2002, 2021], "kat": {k: [round(float(x), 4) for x in N.C[k, 2022]] for k in SAPAN}}
    S["bilgi"] = {"ecr": say(e), "ec": say(c), **({"ge": say(g)} if g else {}), "gercek": "ERA5 (yeniden analiz), METAR (gözlem)", "esik": {"soguk": f.SD, "gun_payi": 2}}
    (Path("havadrm/analysis") / "sinama7g.json").write_text(json.dumps(S, ensure_ascii=False, indent=1, default=float) + "\n")


if __name__ == "__main__":
    {"ozet": ozet, "puan": puan}[sys.argv[1]](*map(int, sys.argv[2:]))
