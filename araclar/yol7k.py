"""7K sistem senaryoları: soğuğun yöneldiği bölgelere göre üyeler, yolları ayıran koşulların geçmişten öğrenilip sınanması, türetilmiş rüzgârla güzergâhın sınaması. Ağ yok; `.cache/7g`, `.cache/7i_ufuk`, `.cache/7k/olay_*` okunur,
`.cache/7k/yol_*` yazılır. Tanımlar: `havadrm/analysis/yol7k.py`.

    python -m araclar.yol7k kilit                      tanım, sınır ve sınama düzenini dondurur (bir kez; sonuçlardan önce)
    python -m araclar.yol7k cikar [era e00 gefsr ecr]  geçmiş akınlar ve olaydan 0, 3, 5, 7, 10 gün önceki koşullar → yol_ornek_<arşiv>.npz; ERA5 bileşik gelişimi → yol_gecmis.npz
    python -m araclar.yol7k ruzgar                     gerçek ve türetilmiş rüzgârla bulunan güzergâhın uyumu → yol_ruzgar.json
    python -m araclar.yol7k ogren                      ayırma başarısı, ayıran koşullar, yön payının geçmiş başarısı → yol_ogren.json, canlıda kullanılan ayırıcılar → yol_ayirici.npz
    python -m araclar.yol7k canli [GÜN ...]            GÜN'ün dönemleri → yol_<GÜN>.json ve .npz
    python -m araclar.yol7k aday GÜN BÖLGE İLK SON     tek aday (tarihler YYYY-AA-GG) → yol_<GÜN>_<bölge>_<ilk>.json ve .npz; başka araç doğrudan `Canli(GÜN).pencere(...)` çağırabilir
    python -m araclar.yol7k ozetle                     yol_*.json'lardan havadrm/analysis/yol7k.json

yol_<GÜN>.json     {gun, ana: [önce gösterilecek dönem adları], donem: {ad: {ilk, son, vade: [ilk, son gün], kosu: [{kaynak, kosu, uye, vade, son_gun, kapsam %, havuzda, gercek_ruzgar}], uye, akinsiz, cok_akinli, gidis, kosul_uyumu, metin: [cümle], npz: önek,
                   gercek: yalnız olmuş günde, yon: {bölge: {ad, uye, toplam, pay, olagan, z, belirgin, ulasan, kosular: koşu koşu pay, tarih, birlikte, sira, gidis, guzergah: {durum, kesin: daima false, dilim, kapi, metin},
                   gelisim: {gun: [{gun: olaya göre, uye, eksen, merkez, blokaj, jet, soguk, ayri_alan}]}, ayrisma_gunu, kosullar, metin}}}}. Pay üye payıdır, olasılık değildir. `EN_AZ_UYE`den az üyede gelisim yoktur
yol_<GÜN>.npz      ortak: la, lo, gun (−10 … 3, olaya göre), alan, olcek, yon. Dönem ve bölge başına `<önek>/<bölge>_<alan>` (sapma) ve `…_mutlak` int16 [14, 25, 89]: değer / olcek; −32768 veri yok; msl_mutlak ayrıca + 1000. `…_gecti`:
                   np.unpackbits(x)[:14·25·89].reshape(14, 25, 89), öbür üyelerden ayrı yerler. `<bölge>_uye` [n, 3]: koşu sırası (`kosu` listesinde havuzda olanlar), üye sırası, olay vadesi (gün). Aday dosyasında önek yoktur
Takvim günü haritası gerekirse: `Canli.takvim_bilesik`.
"""
from __future__ import annotations

import ast
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from araclar import olay7k as ao, sinama7g as s7g
from havadrm.analysis import durum7i as d7, fizik7g as f, olay7k as o, rejim7j as r, senaryo7j as s7, ufuk7i as u, yol7k as y
from havadrm.analysis.fizik7g import LA, LO

KOK = Path(".cache/7k")
UFUK = Path(".cache/7i_ufuk")
CIKTI = Path("havadrm/analysis/yol7k.json")
G1 = np.timedelta64(1, "D")
ALAN = ("z500", "t850", "msl")
YIL0 = 2000.0
KARIS = 200                                                              # karıştırma sayısı
VADE = {"8–14": (8, 14), "11–17": (11, 17), "18–24": (18, 24), "25–31": (25, 31)}
W5 = np.sqrt(np.cos(np.radians(LA[y.SEY_LA])))[:, None]


def yaz(ad: str, q, sik: bool = False) -> None:
    (KOK / ad).write_text(json.dumps(q, ensure_ascii=False, indent=None if sik else 1, separators=(",", ":") if sik else None, default=lambda x: x.item() if hasattr(x, "item") else str(x)))


def kod_ozeti() -> str:
    t = ast.parse(Path(y.__file__).read_text())
    for n in ast.walk(t):
        if isinstance(n, (ast.FunctionDef, ast.Module, ast.ClassDef)) and ast.get_docstring(n) is not None:
            n.body = n.body[1:] or [ast.Pass()]
    return hashlib.sha256(ast.dump(t).encode()).hexdigest()


def kilit() -> None:
    h = KOK / "yol_kilit.json"
    if h.exists():
        q = json.loads(h.read_text())
        print("kilit var:", q["zaman"], "kod aynı" if q["kod"] == kod_ozeti() else "KOD DEĞİŞMİŞ")
        return
    q = {"zaman": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kod": kod_ozeti(), "gorulen": "B'nin olay sıklıkları ve canlı üye paylarının B raporundaki dökümü; yön, koşul, ayırma ve güzergâh sonuçlarının hiçbiri görülmedi",
         "ayar": {k: getattr(y, k) for k in ("YON", "ZINCIR", "ARDISIK", "YUK_GUN", "ONCE", "GERI", "EN_AZ_KM", "DILIM", "UYUM", "KAPPA", "UYUM_ALT", "SON_GERCEK", "EN_AZ_UYE", "GAMMA")}, "tanim": y.__doc__,
         "degisiklik": "İlk kilit 2026-12-30T09:19:46Z. Yalnız akın dökümü görüldükten sonra, ayırma ve güzergâh sonuçlarından önce akın kuralına ARDISIK eklendi ve yük bölgenin kendi başlangıcından sayıldı: Mart 2022'de batıdan doğuya yürüyen tek soğuk ikiye bölünüyordu",
         "sinama": {
             "ayirma": "Asıl: ERA5 1960–2022, adlandırılmış ölçülerle ve bütün alanla (20 temel bileşen) ayırıcı, 5 öncelik × 2 biçim = 10 sınama; 10 katlı kış öbekli çapraz doğrulama, dengeli doğruluk, 200 karıştırma, Holm %5. "
                       "Ayrıca zamanca ayrı: 1960–1999 öğrenir, 2000–2022 sınanır. Yeniden tahmin üyelerinde (ecr gerçek rüzgârla, gefsr) aynı ölçü; anlamlılık kış kümeli %90 aralık",
             "kosul": "yön – öbür dört yön ve Türkiye – öbür yönler, kış kümeli t, Benjamini–Hochberg %10 bütün tabloda birlikte; ERA5'te geçen ve bir yeniden tahmin arşivinde aynı işarette p<0,05 olan 'iki kaynakta doğrulandı' diye yazılır",
             "yon_payi": "adil Brier becerisi, dört vade dilimi, geliştirme 2001–2013 ve kilitli 2014–2020 ayrı; ayar yok, bir kez",
             "ruzgar": f"uyum ≥ %{y.UYUM:.0f}, kappa ≥ {y.KAPPA}, %90 alt sınır ≥ %{y.UYUM_ALT:.0f}; hem ERA5'te hem bir tahmin arşivinde tutmalı"}}
    yaz("yol_kilit.json", q)
    print(q["zaman"], q["kod"][:12])


# --- normal ---------------------------------------------------------------------------------------------------------

def normal_kur() -> dict[str, np.ndarray]:
    """ERA5 1960–2022'den düğüm düğüm iki yıllık dalga + doğrusal eğim [6, 25, 89] (00 UTC'ye çevrilmiş günlük ortalama); u250 1991–2020. Yön etiketleri kullanılmaz."""
    h = KOK / "yol_normal.npz"
    if h.exists():
        return dict(np.load(h))
    g, X, _ = era_alan(("z500", "t850", "msl", "u250"))
    A = np.c_[u.harmonik(g), u.kis(g) - YIL0]
    N = {}
    for a, x in X.items():
        m = np.isfinite(x[:, 10, 40])
        if a == "u250":
            m &= (u.kis(g) >= 1991) & (u.kis(g) <= 2020)
        N[a] = np.linalg.lstsq(A[m], x[m].reshape(m.sum(), -1).astype("f8"), rcond=None)[0].reshape(6, 25, 89).astype("f4")
    np.savez(h, **N)
    return N


def normal(N: np.ndarray, gun: np.ndarray) -> np.ndarray:
    g = np.asarray(gun, "M8[D]")
    return np.tensordot(np.c_[u.harmonik(g.ravel()), u.kis(g.ravel()) - YIL0], N, 1).reshape(*g.shape, 25, 89).astype("f4")


def era_alan(adlar=ALAN) -> tuple[np.ndarray, dict, np.ndarray]:
    """(gün, {alan: [gün, 25, 89]} 00 UTC'ye ortalanmış, kışın dizi numarası)."""
    G, X = [], {a: [] for a in adlar}
    for p in sorted((UFUK / "era").glob("*.npz")):
        E = d7.oku(p, ("gun", *adlar))
        G.append(np.asarray(E["gun"], "M8[D]"))
        for a in adlar:
            x = u.b_kes(E[a]).astype("f4")
            q = np.full_like(x, np.nan)
            q[1:] = (x[1:] + x[:-1]) / 2
            X[a].append(q)
    return np.concatenate(G), {a: np.concatenate(x) for a, x in X.items()}, np.concatenate([np.full(len(g), i) for i, g in enumerate(G)])


# --- geçmiş örnekler ---------------------------------------------------------------------------------------------------

def _uc(X: np.ndarray, m: np.ndarray, t: np.ndarray, L: int, ilk: int = 0) -> np.ndarray:
    """X [dizi, gün, ...]'den t−L−2 .. t−L ortalaması; `ilk`ten önceye taşan örnek NaN."""
    v = t - L - 2 >= ilk
    q = np.full((len(t), *X.shape[2:]), np.nan, "f4")
    if v.any():
        q[v] = sum(X[m[v], t[v] - L - e] for e in range(3)) / 3
    return q


def ornekle(S: dict, Z: np.ndarray, m: np.ndarray, t: np.ndarray, ilk: int = 0, turet: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """S sapmalar (ve "u850", "v850" mutlak) [dizi, gün, 25, 89], Z mutlak z500; akınlar (m, t) → (koşullar [n, 5 önce, `KOSUL`], seyrek alanlar [n, 5, 3 alan, 11, 43]). turet: rüzgâr "P", "T" (mutlak msl, t850) alanlarından."""
    K, F = np.full((len(m), 5, len(y.KOSUL)), np.nan, "f4"), np.full((len(m), 5, 3, len(y.SEY_LA), len(y.SEY_LO)), np.nan, "f4")
    for i, L in enumerate(y.ONCE):
        Q = {a: _uc(x, m, t, L, ilk) for a, x in S.items()}
        if turet:
            Q["u850"], Q["v850"] = s7.ruzgar850(Q.pop("P"), Q.pop("T"))
        K[:, i] = y.kosullar(Q, _uc(Z, m, t, L, ilk))
        for j, a in enumerate(ALAN):
            if a in Q:
                F[:, i, j] = y.seyrelt(Q[a])
    return K, F


def model_akin(ad: str, sec: np.ndarray | None = None) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray]:
    """olay_<ad>.npz → (akınlar; dizi = koşu × üye sayısı + üye, koşu günleri, asil başlangıç [dizi, 36, 5], yüzdelik [dizi, 36, 5])."""
    with np.load(KOK / f"olay_{ad}.npz") as z:
        P = z["p_soguk"][..., :5].astype("f4")
        P = np.where(P == -32768, np.nan, P / 100)
        D, U = z["kosu"].astype("M8[D]"), P.shape[1]
        O = {k: z[f"o_{k}"] for k in ("kosu_no", "uye", "bolge", "tur", "ilk", "son", "asil", "acik_bas")}
    m = (O["tur"] == 0) & O["asil"] & (O["bolge"] < 5)
    O = {k: v[m] for k, v in O.items()}
    dz = O["kosu_no"].astype(int) * U + O["uye"]
    P = P.reshape(-1, 36, 5)
    B = np.zeros((*P.shape[:2], 5), bool)
    k = ~O["acik_bas"]
    B[dz[k], O["ilk"][k], O["bolge"][k]] = True
    return y.akinlar(dz, O["bolge"], O["ilk"], O["son"], O["acik_bas"], P), D, B, P


def era_akin(on: str) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray]:
    """ERA5 (`u_` ya da `a_`) → (akınlar; dizi = kış sırası, gün = dizinin gün sırası, G [kış, gün] tarih, başlangıç, yüzdelik)."""
    with np.load(KOK / "olay_era.npz") as z:
        g, P = z[f"{on}gun"].astype("M8[D]"), z[f"{on}p_soguk"][:, :5]
        O = {k: z[f"{on}o_{k}"] for k in ("bolge", "tur", "ilk_t", "son_t", "asil", "acik_bas")}
    K = u.kis(g)
    ks = np.unique(K)
    bas = np.array([g[K == w].min() for w in ks])
    n = int(max((g[K == w].max() - g[K == w].min()).astype(int) for w in ks)) + 1
    G = bas[:, None] + np.arange(n)
    Q = np.full((len(ks), n, 5), np.nan, "f4")
    i = np.searchsorted(ks, K)
    Q[i, (g - bas[i]).astype(int)] = P
    m = (O["tur"] == 0) & O["asil"] & (O["bolge"] < 5)
    a, b = O["ilk_t"][m].astype("M8[D]"), O["son_t"][m].astype("M8[D]")
    d = np.searchsorted(ks, u.kis(a))
    a, b = (a - bas[d]).astype(int), (b - bas[d]).astype(int)
    B = np.zeros((len(ks), n, 5), bool)
    k = ~O["acik_bas"][m]
    B[d[k], a[k], O["bolge"][m][k]] = True
    return y.akinlar(d, O["bolge"][m], a, b, O["acik_bas"][m], Q), G, B, Q


def kis_ici(g: np.ndarray) -> np.ndarray:
    return np.isin(g.astype("M8[M]").astype(int) % 12 + 1, o.KIS_AY)


def _sakla(ad: str, A: dict, g: np.ndarray, K: np.ndarray, F: np.ndarray, **ek) -> None:
    np.savez(KOK / f"yol_ornek_{ad}.npz", yon=A["yon"], tarih=g, kis=u.kis(g), ilk=A["ilk"] - A["gun"][:, None] * (A["ilk"] >= 0) - 99 * (A["ilk"] < 0), yuk=A["yuk"].astype("f4"), kosul=K, alan=F, **ek)
    print(ad, len(g), "akın", dict(zip(y.YON, np.bincount(A["yon"], minlength=5).tolist())), "kosul NaN", [int(np.isnan(K[:, i, 0]).sum()) for i in range(5)], flush=True)


def _al(A: dict, m: np.ndarray) -> dict:
    return {k: v[m] for k, v in A.items()}


def cikar_era() -> None:
    N = normal_kur()
    A, G, _, _ = era_akin("u_")
    g, X, kn = era_alan()
    n = G.shape[1]
    def diz(x):
        Q = np.full((len(G), n, 25, 89), np.nan, "f4")
        Q[kn, (g - G[kn, 0]).astype(int)] = x
        return Q
    n0 = {a: normal(N[a], g) for a in ALAN}
    S = {a: diz(X[a] - n0[a]) for a in ALAN}
    del n0
    M = {a: diz(X[a]) for a in ALAN}
    del X
    t = G[A["dizi"], A["gun"]]
    A = _al(A, kis_ici(t) & ~A["acik"] & (A["gun"] >= 12) & (A["gun"] < n - 4))
    m, d = A["dizi"], A["gun"]
    K, F = ornekle(S | {"P": M["msl"], "T": M["t850"]}, M["z500"], m, d, turet=True)
    _sakla("era", A, G[m, d], K, F)
    # bileşik gelişim: yön × gün × alan
    C, Ma, say = np.zeros((5, len(y.GELISIM), 3, 25, 89), "f4"), np.zeros((5, len(y.GELISIM), 3, 25, 89), "f4"), np.bincount(A["yon"], minlength=5)
    for c in range(5):
        q = A["yon"] == c
        for j, a in enumerate(ALAN):
            C[c, :, j] = np.nanmean(y.hizala(S[a], m[q], d[q]), 0)
            Ma[c, :, j] = np.nanmean(y.hizala(M[a], m[q], d[q]), 0)
    np.savez_compressed(KOK / "yol_gecmis.npz", yon=np.array(y.YON), gun=np.array(y.GELISIM), alan=np.array(ALAN), la=LA, lo=LO, akin=say, sapma=C, mutlak=Ma)


def _e00() -> tuple[np.ndarray, dict]:
    L = []
    for p in sorted((s7g.KOK / "era").glob("[es]*.npz")):
        with np.load(p) as z:
            L.append((z["gun"].astype("M8[D]"), {a: s7g.ac(z, a) for a in (*ALAN, "u850", "v850")}))
    return np.concatenate([q[0] for q in L]), {a: np.concatenate([q[1][a] for q in L]) for a in L[0][1]}


def e00_dizi() -> tuple:
    """Gerçek 00 UTC alanları ve rüzgâr, 2000–Ocak 2023: (akınlar, G, sapmalar, mutlaklar) kış dizileri hâlinde."""
    N = normal_kur()
    A, G, B, P = era_akin("a_")
    g, X = _e00()
    k = np.searchsorted(u.kis(G[:, 40]), u.kis(g))
    def diz(x):
        Q = np.full((*G.shape, 25, 89), np.nan, "f4")
        Q[k, (g - G[k, 0]).astype(int)] = x
        return Q
    S = {a: diz(X[a] - normal(N[a], g)) for a in ALAN}
    return A, G, S, {a: diz(x) for a, x in X.items()}, B, P


def cikar_e00() -> None:
    A, G, S, M, _, _ = e00_dizi()
    t = G[A["dizi"], A["gun"]]
    A = _al(A, kis_ici(t) & ~A["acik"] & (A["gun"] >= 12) & (A["gun"] < G.shape[1] - 4))
    K, F = ornekle(S | {"u850": M["u850"], "v850": M["v850"]}, M["z500"], A["dizi"], A["gun"])
    _sakla("e00", A, G[A["dizi"], A["gun"]], K, F)


_G = {}


def _hazir(ad: str) -> tuple:
    if ad not in _G:
        _G[ad] = model_akin(ad)
    if "N" not in _G:
        _G["N"] = normal_kur()
    return (*_G[ad], _G["N"])


EN_ERKEN = 12                                                            # yeniden tahminde olay en erken bu vadede: önceki on günün koşulları tahmindir, başlangıç durumu değil


def _ecr(p: Path) -> tuple:
    A, D, _, _, N = _hazir("ecr")
    with np.load(p) as z:
        g = z["kosu"].astype("M8[D]")
        X = {a: s7g.ac(z, a) for a in ("z500", "t850", "u850", "v850")}
    T = g[:, None] + np.arange(36)
    S, Z = {}, None
    for a in ("z500", "t850"):
        n = normal(N[a], T)[:, None]
        s = X.pop(a) - n
        s -= s.mean((0, 1))                                               # modelin bu başlangıç gününde vadeye bağlı kayması (20 yıl × 10 üye)
        S[a] = s.astype("f4").reshape(-1, 36, 25, 89)
        if a == "z500":
            Z = (s + n).astype("f4").reshape(-1, 36, 25, 89)
        del s
    S |= {a: x.reshape(-1, 36, 25, 89) for a, x in X.items()}
    R = np.searchsorted(D, g)
    q = np.isin(A["dizi"] // 10, R) & ~A["acik"] & (A["gun"] >= EN_ERKEN)
    A = _al(A, q)
    sr = {int(x): i for i, x in enumerate(R)}
    m = np.array([sr[int(k // 10)] * 10 + k % 10 for k in A["dizi"]])
    tt = D[A["dizi"] // 10] + A["gun"]
    v = kis_ici(tt)
    A, m, tt = _al(A, v), m[v], tt[v]
    return (A, tt, D[A["dizi"] // 10], *ornekle(S, Z, m, A["gun"]))


def _gefsr(p: Path) -> tuple:
    A, D, _, _, N = _hazir("gefsr")
    if "kay" not in _G:
        L = u.yukle()
        _G["kay"] = {a: L.V[f"kayma_{a}"][:35].reshape(35, 25, 89).astype("f4") for a in ALAN}
    g = ao.gun_(p)
    k = int(np.searchsorted(D, g))
    A = _al(A, (A["dizi"] // 11 == k) & ~A["acik"] & (A["gun"] >= EN_ERKEN))
    tt = g + A["gun"]
    A, tt = _al(A, kis_ici(tt)), tt[kis_ici(tt)]
    ek = lambda x: np.concatenate([np.full_like(x[:, :1], np.nan), x], 1)
    with np.load(p) as z:
        M = {a: ek(s7g.ac(z, a) - _G["kay"][a]) for a in ALAN}
    S = {a: x - normal(N[a], g + np.arange(36)) for a, x in M.items()}
    return (A, tt, np.full(len(tt), g), *ornekle(S | {"P": M["msl"], "T": M["t850"]}, M["z500"], A["dizi"] % 11, A["gun"], 7, True))


def cikar(*ad: str) -> None:
    normal_kur()
    if not ad or "era" in ad:
        cikar_era()
    if not ad or "e00" in ad:
        cikar_e00()
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        for a, is_, L in (("gefsr", _gefsr, sorted((UFUK / "gefsr").glob("*.npz"))), ("ecr", _ecr, sorted((s7g.KOK / "ecr").glob("*.npz")))):
            if ad and a not in ad:
                continue
            Q = list(ex.map(is_, L))
            A = {k: np.concatenate([q[0][k] for q in Q]) for k in Q[0][0]}
            _sakla(a, A, np.concatenate([q[1] for q in Q]), np.concatenate([q[3] for q in Q]), np.concatenate([q[4] for q in Q]), kosu=np.concatenate([q[2] for q in Q]), vade=A["gun"])


# --- güzergâh: gerçek ve türetilmiş rüzgâr ------------------------------------------------------------------------------

def _varis(ad: str) -> dict:
    """olay_<ad>.npz'deki bütün asil varışlar (birincil olsun olmasın)."""
    with np.load(KOK / f"olay_{ad}.npz") as z:
        O = {k: z[f"o_{k}"] for k in ("kosu_no", "uye", "bolge", "tur", "ilk", "asil", "acik_bas")} | {"kosu": z["kosu"].astype("M8[D]")}
    m = (O["tur"] == 0) & O["asil"] & (O["bolge"] < 5) & ~O["acik_bas"] & (O["ilk"] >= 3)
    return {k: v[m] if k != "kosu" else v for k, v in O.items()}


def _yollar(T, P, U, V, S, m, t, c) -> dict:
    """Aynı varışların iki rüzgârla güzergâhı."""
    ut, vt = s7.ruzgar850(P, T)
    a, ya = y.yorunge_yonu(U, V, m, t, c)
    b, yb = y.yorunge_yonu(ut, vt, m, t, c)
    k = c == 3
    ka, kb = np.full(len(m), -1), np.full(len(m), -1)
    ka[k], kb[k] = y.kapi(S, V, m[k], t[k]), y.kapi(S, vt, m[k], t[k])
    km = f.KM * np.hypot(ya[:, 0] - yb[:, 0], (ya[:, 1] - yb[:, 1]) * np.cos(np.radians(ya[:, 0])))
    return {"gercek": a, "turet": b, "km": km, "kapi_g": ka, "kapi_t": kb, "bolge": c, "vade": t}


def _ec_yol(p: Path) -> dict:
    N = _G.setdefault("N", None) or normal_kur()
    _G["N"] = N
    O = _G.get("ecv") or _varis("ec")
    _G["ecv"] = O
    g = ao.gun_(p)
    k = int(np.searchsorted(O["kosu"], g))
    U = np.arange(0, 50, 3)
    q = (O["kosu_no"] == k) & np.isin(O["uye"], U)
    with np.load(p) as z:
        if "z1000" not in z.files:
            return {}
        X = {a: s7g.ac({a: z[a][U]}, a) for a in ("z1000", "t1000", "t850", "u850", "v850")}
    T = X["t850"]
    return _yollar(T, y.msl_z1000(X["z1000"], X["t1000"]), X["u850"], X["v850"], T - normal(N["t850"], g + np.arange(36)), O["uye"][q].astype(int) // 3, O["ilk"][q].astype(int), O["bolge"][q].astype(int)) | {"kume": np.full(q.sum(), k)}


def ruzgar() -> None:
    """ERA5 00 UTC anları; ECMWF arşivi (1000 hPa yüksekliği bulunan 93 koşu, 2016–2019, her üçüncü üye; yer basıncı oradan); canlı GEFS'in rüzgârı arşivlenmiş sekiz koşusu. ECMWF yeniden tahminlerinde yer basıncı da 1000 hPa da yoktur: orada türetilmiş rüzgâr kurulamaz."""
    N, D = normal_kur(), {}
    _, G, S, M, _, _ = e00_dizi()
    with np.load(KOK / "olay_era.npz") as z:
        q = (z["a_o_tur"] == 0) & z["a_o_asil"] & (z["a_o_bolge"] < 5) & ~z["a_o_acik_bas"] & z["a_o_kis_ici"]
        a, c = z["a_o_ilk_t"][q].astype("M8[D]"), z["a_o_bolge"][q].astype(int)
    k = np.searchsorted(u.kis(G[:, 40]), u.kis(a))
    D["ERA5 2000–2022"] = _yollar(M["t850"], M["msl"], M["u850"], M["v850"], S["t850"], k, (a - G[k, 0]).astype(int), c) | {"kume": k, "vade": np.zeros(len(k), int)}
    del S, M
    print("era", len(k), flush=True)
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        L = [q for q in ex.map(_ec_yol, sorted((s7g.KOK / "ec").glob("*.npz"))) if q]
    D["ECMWF 2016–2019"] = {a: np.concatenate([q[a] for q in L]) for a in L[0]}
    print("ec", len(D["ECMWF 2016–2019"]["km"]), flush=True)
    L = []
    for i, (kay, t, d) in enumerate(ao.canli_kosular()):
        if kay != "gefs":
            continue
        X = ao.canli_oku(kay, t)
        if "v850" not in X:
            continue
        O = _varis(f"canli_{kay}_{t}")
        L.append(_yollar(X["t850"], X["msl"], X["u850"], X["v850"], X["t850"] - normal(N["t850"], d + np.arange(36)), O["uye"].astype(int), O["ilk"].astype(int), O["bolge"].astype(int)) | {"kume": np.full(len(O["uye"]), i)})
    D["GEFS canlı 2026"] = {a: np.concatenate([q[a] for q in L]) for a in L[0]}
    out = {"sinir": {"uyum": y.UYUM, "kappa": y.KAPPA, "alt": y.UYUM_ALT}, "dilim": [*y.DILIM, "belirsiz"], "kapi": [*f.KAPI, "belirsiz"], "kaynak": {}}
    for ad, q in D.items():
        w = {}
        for c, b in enumerate((*y.YON, "hepsi")):
            m = q["bolge"] == c if c < 5 else np.ones(len(q["bolge"]), bool)
            z = y.uyum(q["gercek"][m], q["turet"][m], q["kume"][m])
            v = np.isfinite(q["km"][m])
            w[b] = z | {"km_ortanca": round(float(np.median(q["km"][m][v]))), "km_90": round(float(np.percentile(q["km"][m][v], 90))), "gecti": y.yeter(z)} if v.sum() >= 20 else z | {"gecti": False}
            if "uyum" in z:
                w[b]["dagilim_gercek"] = np.bincount(q["gercek"][m][q["gercek"][m] >= 0], minlength=5).tolist()
                w[b]["dagilim_turet"] = np.bincount(q["turet"][m][q["turet"][m] >= 0], minlength=5).tolist()
        z = y.uyum(q["kapi_g"], q["kapi_t"], q["kume"])
        w["turkiye_kapi"] = z | {"gecti": y.yeter(z), "dagilim_gercek": np.bincount(q["kapi_g"][q["kapi_g"] >= 0], minlength=5).tolist(), "dagilim_turet": np.bincount(q["kapi_t"][q["kapi_t"] >= 0], minlength=5).tolist()}
        if ad.startswith("ECMWF"):
            w["turkiye_vade"] = {f"{a}–{b}": y.uyum(q["gercek"][m], q["turet"][m], q["kume"][m]) for a, b in ((3, 7), (8, 15), (16, 35)) for m in [(q["bolge"] == 3) & (q["vade"] >= a) & (q["vade"] <= b)]}
        out["kaynak"][ad] = w
    era = out["kaynak"]["ERA5 2000–2022"]
    out["gecti"] = {b: bool(era[b]["gecti"] and out["kaynak"]["ECMWF 2016–2019"][b]["gecti"]) for b in (*y.YON, "turkiye_kapi")}
    yaz("yol_ruzgar.json", out)
    for ad, w in out["kaynak"].items():
        print(ad)
        for b, z in w.items():
            print("  ", b, z)
    print("GEÇTİ:", out["gecti"])


# --- öğrenme ve sınama -----------------------------------------------------------------------------------------------------

def _ornek(ad: str) -> dict:
    return dict(np.load(KOK / f"yol_ornek_{ad}.npz"))


def _pc(F: np.ndarray, m: np.ndarray, n: int = 20):
    """[örnek, alan, 11, 43] → alan başına toplam değişintisi 1 olan, enlem ağırlıklı dizi; yalnız m'den ölçek ve bileşen."""
    X = (F * W5).reshape(len(F), F.shape[1], -1)
    s = np.sqrt((X[m] - X[m].mean(0)).var(0).sum(-1))
    X = (X / s[None, :, None]).reshape(len(F), -1)
    o_, V = y.temel_bilesen(X, m, n)
    return s, o_, V, (X - o_) @ V.T


def _aralik(yy: np.ndarray, t: np.ndarray, g: np.ndarray, tekrar: int = 1000) -> list[float]:
    """Kışlar yeniden örneklenerek dengeli doğruluğun %90 aralığı."""
    w, i = np.unique(g, return_inverse=True)
    H, N = np.zeros((len(w), 5)), np.zeros((len(w), 5))
    np.add.at(H, (i, yy), t == yy)
    np.add.at(N, (i, yy), 1)
    k = np.random.default_rng(7).integers(0, len(w), (tekrar, len(w)))
    with np.errstate(invalid="ignore", divide="ignore"):
        q = 100 * np.nanmean(H[k].sum(1) / N[k].sum(1), 1)
    return [round(float(x), 1) for x in np.percentile(q, (5, 95))]


def _basari(P: np.ndarray, yy: np.ndarray, g: np.ndarray) -> dict:
    t = P.argmax(1)
    return {"n": int(len(yy)), "kis": int(len(np.unique(g))), "dogruluk": round(y.dengeli(yy, t), 1), "aralik": _aralik(yy, t, g), "yon": {b: round(100 * float((t[yy == c] == c).mean())) for c, b in enumerate(y.YON)},
            "auc": {b: round(y.auc(P[:, c] - np.delete(P, c, 1).max(1), yy == c), 2) for c, b in enumerate(y.YON)}, "komsu": round(100 * float((np.abs(t - yy) <= 1).mean())), "karisiklik": [np.bincount(t[yy == c], minlength=5).tolist() for c in range(5)]}


def _is_era(a: tuple) -> tuple:
    """Tek (öncelik, biçim): çapraz doğrulama, karıştırma, zamanca ayrı sınama."""
    i, bicim = a
    Q = _ornek("era")
    yy, g = Q["yon"], Q["kis"]
    if bicim == "ölçü":
        X = Q["kosul"][:, i].astype("f8")
        v = np.isfinite(X).all(1)
        X, yy, g = X[v], yy[v], g[v]
        al = X
        A2 = lambda m: X
    else:
        F = Q["alan"][:, i].astype("f8")
        v = np.isfinite(F).all((1, 2, 3))
        F, yy, g = F[v], yy[v], g[v]
        K = y.oruntu(g, 10)
        E = {k: _pc(F, K != k)[3] for k in range(10)}
        al = lambda k, a_, b_: (E[k][a_], E[k][b_])
        A2 = lambda m: _pc(F, m)[3]
    P = y.capraz(al, yy, g)
    s = _basari(P, yy, g)
    rs, h = np.random.default_rng(7 + i), []
    for _ in range(KARIS):                                                # yön etiketleri karıştırılır; γ seçimi dahil bütün işlem yinelenir
        h.append(y.dengeli(*(lambda q: (q, y.capraz(al, q, g).argmax(1)))(rs.permutation(yy))))
    s |= {"sans": round(float(np.mean(h)), 1), "sans95": round(float(np.percentile(h, 95)), 1), "p": round((1 + sum(x >= s["dogruluk"] for x in h)) / (KARIS + 1), 4)}
    m = g < 2000
    B = A2(m)
    L = y.Lda(B[m], yy[m], y.gama_sec(B[m], yy[m], g[m]))
    s["zamanca_ayri"] = _basari(L.puan(B[~m]), yy[~m], g[~m])
    return i, bicim, s


def holm(p: np.ndarray, a: float = .05) -> np.ndarray:
    k, ok = np.argsort(p), np.zeros(len(p), bool)
    for i, j in enumerate(k):
        if p[j] > a / (len(p) - i):
            break
        ok[j] = True
    return ok


def ayirma() -> dict:
    out = {"ERA5 1960–2022": {}}
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        L = list(ex.map(_is_era, [(i, b) for i in range(5) for b in ("ölçü", "alan")]))
    ok = holm(np.array([q[2]["p"] for q in L]))
    for (i, b, s), h in zip(L, ok):
        out["ERA5 1960–2022"].setdefault(b, {})[y.ONCE[i]] = s | {"holm": bool(h)}
        print("ERA5", b, y.ONCE[i], s["dogruluk"], s["aralik"], "şans", s["sans"], s["sans95"], "p", s["p"], bool(h), "ayrı", s["zamanca_ayri"]["dogruluk"], s["zamanca_ayri"]["aralik"], flush=True)
    KS = {"ecr": {"rüzgârsız": y.TEMEL, "gerçek rüzgârla": y.TEMEL + y.RUZGAR}, "gefsr": {"yer basıncı ve türetilmiş rüzgârla": y.KOSUL}, "e00": {"türetilmiş rüzgâr yerine gerçek": y.KOSUL}}
    for ad, B in KS.items():
        Q = _ornek(ad)
        for b, ks in B.items():
            j = [y.KOSUL.index(k) for k in ks]
            for i, L_ in enumerate(y.ONCE):
                X = Q["kosul"][:, i][:, j].astype("f8")
                v = np.isfinite(X).all(1)
                if v.sum() < 100:
                    continue
                s = _basari(y.capraz(X[v], Q["yon"][v], Q["kis"][v]), Q["yon"][v], Q["kis"][v])
                out.setdefault(ad, {}).setdefault(b, {})[L_] = s
                print(ad, b, L_, s["n"], s["dogruluk"], s["aralik"], s["yon"], flush=True)
    # ERA5'te öğrenilen, yeniden tahmin üyelerinde sınanan
    E = _ornek("era")
    for ad, ks in (("gefsr", y.KOSUL), ("ecr", y.TEMEL)):
        Q, j = _ornek(ad), [y.KOSUL.index(k) for k in ks]
        for i, L_ in enumerate(y.ONCE):
            A, X = E["kosul"][:, i][:, j].astype("f8"), Q["kosul"][:, i][:, j].astype("f8")
            a, v = np.isfinite(A).all(1), np.isfinite(X).all(1)
            P = y.Lda(A[a], E["yon"][a], y.gama_sec(A[a], E["yon"][a], E["kis"][a])).puan(X[v])
            s = _basari(P, Q["yon"][v], Q["kis"][v])
            out.setdefault("ERA5'ten üyelere", {}).setdefault(ad, {})[L_] = s
            print("ERA5 →", ad, L_, s["dogruluk"], s["aralik"], flush=True)
    return out


def kosul_sinamasi() -> dict:
    """Yön – öbür dördü ve Türkiye – tek tek öbür yönler: ERA5'te kış kümeli fark, bütün tabloda birlikte Benjamini–Hochberg; yeniden tahmin üyelerinde doğrulama."""
    Q = {a: _ornek(a) for a in ("era", "e00", "gefsr", "ecr")}
    C = [(b, None) for b in y.YON] + [("turkiye", b) for b in y.YON if b != "turkiye"]
    def olc(q, a, b, i, k):
        s = q["yon"] == y.YON.index(a)
        return y.kume_fark(q["kosul"][:, i, k].astype("f8"), s, ~s if b is None else q["yon"] == y.YON.index(b), q["kis"])
    L = [(a, b, i, k, *olc(Q["era"], a, b, i, k)) for a, b in C for i in range(5) for k in range(len(y.KOSUL))]
    ok = r.bh(np.array([q[5] for q in L]), .1)
    out, say = {}, {}
    for q, g in zip(L, ok):
        a, b, i, k, d, p, ham = q
        ad = a if b is None else f"{a}–{b}"
        if b is None or a == "turkiye":
            say.setdefault(ad, {}).setdefault(y.ONCE[i], [0, 0])
        if not g:
            continue
        T = {n: olc(Q[n], a, b, i, k) for n in ("gefsr", "ecr")}
        dogru = [n for n, t in T.items() if np.isfinite(t[0]) and np.sign(t[0]) == np.sign(d) and t[1] < .05]
        ters = [n for n, t in T.items() if np.isfinite(t[0]) and np.sign(t[0]) != np.sign(d) and t[1] < .05]
        x = {"kosul": y.KOSUL[k], "ad": y.KOSUL_AD[y.KOSUL[k]], "fark": round(d, 2), "ham": round(ham, 2), "birim": y.KOSUL_BIRIM[y.KOSUL[k]], "p": round(p, 5), "uye": {n: round(t[0], 2) for n, t in T.items() if np.isfinite(t[0])}, "dogrulandi": bool(dogru) and not ters}
        if y.KOSUL[k] in y.RUZGAR:
            x["gercek_ruzgarla"] = round(olc(Q["e00"], a, b, i, k)[0], 2)
        out.setdefault(ad, {}).setdefault(y.ONCE[i], []).append(x)
        say[ad][y.ONCE[i]][0] += 1
        say[ad][y.ONCE[i]][1] += x["dogrulandi"]
    for v in out.values():
        for z in v.values():
            z.sort(key=lambda x: -abs(x["fark"]))
    return {"sinanan": len(L), "gecen": int(ok.sum()), "dogrulanan": int(sum(x[1] for v in say.values() for x in v.values())), "say": say, "tablo": out,
            "ortalama": {b: {y.ONCE[i]: {k: round(float(np.nanmean(Q["era"]["kosul"][Q["era"]["yon"] == c, i, j])), 1) for j, k in enumerate(y.KOSUL)} for i in range(5)} for c, b in enumerate(y.YON)}}


def yon_becerisi() -> dict:
    """Birincil yön payının geçmiş başarısı: koşunun üye payı (gefsr 11, ecr 10, ec 50 üye) ile gerçekte dönemin birincil yönü. Adil Brier becerisi olağan paya göre; bir kez, ayarsız."""
    A, G, B, _ = era_akin("a_")
    ks = u.kis(G[:, 40])
    out = {}
    for ad in ("gefsr", "ecr", "ec"):
        M, D, BM, _ = model_akin(ad)
        nk = len(D)
        U = len(BM) // nk
        W = u.kis(D)
        ref = ("ecr", D, W) if ad == "ec" else (ad, D, W)
        for v, (a, b) in VADE.items():
            Y = y.donem_uyeleri(M, len(BM), a, b, BM)["yon"].reshape(nk, U)
            pay = np.stack([(Y == c).mean(1) for c in range(5)], 1)
            out.setdefault("_pay", {})[ad, v] = (D, W, pay)
            DR, WR, PR = out["_pay"][("ecr" if ad == "ec" else ad, v)]
            ol = np.full((nk, 5), np.nan)
            for i in range(nk):
                m = (o.takvim(DR, D[i:i + 1]) <= o.YARI_MODEL) & ao.ref_kis(W[i], WR)
                if m.any():
                    ol[i] = PR[m].mean(0)
            # gerçek
            ger = np.full(nk, -2)
            for i in range(nk):
                k = np.flatnonzero(ks == W[i])
                if len(k):
                    s = int((D[i] - G[k[0], 0]).astype(int))
                    if s + a >= 1 and s + b < G.shape[1] - 1 and D[i] + b * G1 <= np.datetime64("2023-01-05"):
                        j = [(A["yuk"][n].max(), A["yon"][n]) for n in np.flatnonzero(A["dizi"] == k[0]) if s + a <= A["gun"][n] <= s + b and not A["acik"][n]]
                        ger[i] = max(j)[1] if j else -1
            y1 = np.stack([ger == c for c in range(5)], 1).astype(float)
            ok = (ger > -2) & np.isfinite(ol).all(1)
            br = (pay - y1) ** 2 - pay * (1 - pay) / (U - 1)
            bo = (ol - y1) ** 2
            for don, (w0, w1) in {"2001–2013": (2001, 2013), "2014–2020": (2014, 2020), **({"2016–2023": (2016, 2023)} if ad == "ec" else {})}.items():
                m = ok & (W >= w0) & (W <= w1)
                if m.sum() < 20:
                    continue
                w, i = np.unique(W[m], return_inverse=True)
                T = np.stack([np.stack([np.bincount(i, z[m][:, c], len(w)) for c in range(5)], 1) for z in (br, bo)])      # [2, kış, yön]
                k = np.random.default_rng(7).integers(0, len(w), (2000, len(w)))
                bc = lambda c: (lambda t, h: [round(float(100 * (1 - t[0] / t[1])), 1), *[round(float(q), 1) for q in np.percentile(100 * (1 - h[0] / h[1]), (5, 95))]])(T[:, :, c].sum((1, 2)), T[:, :, c][:, k].sum((2, 3)))
                out.setdefault(ad, {}).setdefault(v, {})[don] = {"kosu": int(m.sum()), "akin": int((ger[m] >= 0).sum()), "beceri": bc(slice(0, 5)), "turkiye": bc(slice(3, 4)), "auc_turkiye": round(y.auc(pay[m][:, 3] - ol[m][:, 3], ger[m] == 3), 2),
                                                                   "olagan": {b_: round(100 * float(ol[m][:, c].mean()), 1) for c, b_ in enumerate(y.YON)}, "gercek": {b_: round(100 * float((ger[m] == c).mean()), 1) for c, b_ in enumerate(y.YON)}}
                print(ad, v, don, out[ad][v][don], flush=True)
    del out["_pay"]
    return out


def z_denetimi() -> dict:
    """`fark_z` sınamasının kendi yanılma payı: bağımsız ECMWF arşivinin (50 üye) dönem payları yeniden tahmin olağanına göre ne sıklıkta "belirgin" çıkıyor? 15 günden sonraki yedi günlük dönemler; beklenen koşuların %10'undan az."""
    from scipy.stats import norm
    MR, DR, BR, _ = model_akin("ecr")
    ME, DE, BE, _ = model_akin("ec")
    out = {}
    for v in ("18–24", "25–31"):
        yr, ye = y.donem_uyeleri(MR, len(BR), *VADE[v], BR)["yon"].reshape(-1, 10), y.donem_uyeleri(ME, len(BE), *VADE[v], BE)["yon"].reshape(-1, 50)
        z = np.stack([y.fark_z(np.array([(q == c).mean() for c in range(5)]), *y.pay_hatasi(yr[o.takvim(DR, DE[i:i + 1]) <= o.YARI_MODEL], 10), 50) for i, q in enumerate(ye)])
        out[v] = {"kosu": len(z), "z_ort": round(float(z.mean()), 2), "z_sd": round(float(z.std()), 2), "z_buyuk_1_645": round(100 * float((np.abs(z) > 1.645).mean()), 1), "belirgin_kosu": round(100 * float(np.mean([r.bh(2 * norm.sf(np.abs(q)), .1).any() for q in z])), 1)}
    print("z:", out)
    return out


def ayirici_yaz() -> None:
    """Canlıda koşullara uyumu ölçen ayırıcılar: gefsr üyelerinden (GEFS için) ve ERA5'ten, bütün kışlar."""
    Z = {"kosul": np.array(y.KOSUL), "once": np.array(y.ONCE)}
    for ad in ("era", "gefsr"):
        Q = _ornek(ad)
        for i, L_ in enumerate(y.ONCE):
            X = Q["kosul"][:, i].astype("f8")
            v = np.isfinite(X).all(1)
            L = y.Lda(X[v], Q["yon"][v], y.gama_sec(X[v], Q["yon"][v], Q["kis"][v]))
            Z |= {f"{ad}_{L_}_{k}": getattr(L, k) for k in ("m", "s", "W", "b")}
        Z[f"{ad}_alan"] = np.stack([np.nanmean(Q["alan"][Q["yon"] == c], 0) for c in range(5)])      # [yön, önce, alan, 11, 43]
    np.savez(KOK / "yol_ayirici.npz", **Z)


def ogren() -> None:
    q = {"ayirma": ayirma()}
    q["kosul"] = kosul_sinamasi()
    q["yon_payi"] = yon_becerisi()
    q["z_denetimi"] = z_denetimi()
    ayirici_yaz()
    yaz("yol_ogren.json", q)
    k = q["kosul"]
    print("koşul:", k["sinanan"], k["gecen"], k["dogrulanan"], k["say"])


# --- canlı ------------------------------------------------------------------------------------------------------------------------

AYRI = 5                                                                 # %: 30–80° K'de alanın en az bu kadarı ayrıysa o gün "ayrı" sayılır (yanlış bulgu oranı %10)
HAVUZ, KAPSAM = 3, .6                                                    # dönemin en az %60'ını gören en yeni üç GEFS koşusu; IFS ve AIFS'in en yeni koşusu
OLCEK = {"z500": 2, "t850": 100, "msl": 50}
DONEM = {"2026-12-29": [("15 Ocak–2 Şubat", "2027-01-15", "2027-02-02")], "2026-12-27": [("15 Ocak–2 Şubat", "2027-01-15", "2027-02-02")], "2026-11-26": [("3–9 Aralık", "2026-12-03", "2026-12-09"), ("13–31 Aralık", "2026-12-13", "2026-12-31")]}
KULLANICI = ("2027-01-15", "2027-02-02")                                  # kullanıcının sorduğu dönem: bütünüyle 35 günün içindeyken ana dönem odur
UZAK = (17, 35)                                                          # yoksa üç haftalık son bölüm, D'ye göre
ADIM = ((3, 7), (8, 12), (13, 17), (18, 22), (23, 27), (28, 32))         # her gün için ayrıca beş günlük dönemler (vade)


def tarih(g) -> str:
    return r.tarih_adi(str(np.datetime64(g, "D")))


def donem_adi(a, b) -> str:
    x, z = tarih(a), tarih(b)
    return f"{x.split()[0]}–{z}" if x.split()[1] == z.split()[1] else f"{x}–{z}"


def kod_adi(a, b) -> str:
    return f"{str(a)[2:].replace('-', '')}_{str(b)[2:].replace('-', '')}"


def ana_donem(gun: str) -> list[tuple[str, str, str]]:
    """Günün ana dönemleri [(ad, ilk, son)]: araştırma günlerinde `DONEM`, sabah adımında tarihten türetilir."""
    if not ao.SABAH:
        return list(DONEM.get(gun, []))
    D = np.datetime64(gun, "D")
    a, b = (np.datetime64(x) for x in KULLANICI)
    if not D + G1 <= a <= b <= D + 35 * G1:
        a, b = (D + v * G1 for v in UZAK)
    return [(donem_adi(a, b), str(a), str(b))]


class Kosu:
    """Bir canlı koşu: ham alanlar, sapmalar, olaylar ve akınlar; o gün yayımlanmamış vadeler NaN."""

    def __init__(self, kay: str, t: str, d: np.datetime64, D: np.datetime64, N: dict, kayma: dict):
        self.kay, self.ad, self.d = kay, t, d
        X = ao.canli_oku(kay, t)
        with np.load(ao.olay_dosya(kay, t)) as z:
            self.son = int(z["sabah_son"]) if d == D or ao.SABAH else 35
            P = z["p_soguk"][0, ..., :5].astype("f4")
            O = {k: z[f"o_{k}"] for k in ("uye", "bolge", "tur", "ilk", "son", "asil", "acik_bas")}
            self.blok = z["blok"][0].astype("f4")
        self.blok[self.blok < 0] = np.nan
        self.blok[:, self.son + 1:] = np.nan
        P = np.where(P == -32768, np.nan, P / 100)
        P[:, self.son + 1:] = np.nan
        self.g = d + np.arange(36)
        self.S, self.M = {}, {}
        for a in ALAN:
            x = X[a]
            x[:, self.son + 1:] = np.nan
            if kay == "gefs":
                x[:, 1:] -= kayma[a]
            self.M[a], self.S[a] = x, x - normal(N[a], self.g)
        self.gercek = "v850" in X
        self.U, self.V = (X["u850"], X["v850"]) if self.gercek else s7.ruzgar850(self.M["msl"], self.M["t850"])
        for x in (self.U, self.V):
            x[:, self.son + 1:] = np.nan
        self.u250 = np.full_like(self.M["z500"], np.nan)
        if kay == "gefs":
            for q in ao.gefs_dosyalari(t)[-1:]:
                self.u250[:, 1:] = ao.cn.oku(q)["u250"]
        else:
            with np.load(s7g.KOK / "canli" / f"{kay}_{t}.npz") as z:
                self.u250[:, :z["u250"].shape[1]] = z["u250"]
        self.u250[~np.isfinite(self.M["z500"][:, :, 10, 40])] = np.nan
        self.n = len(P)
        self.gorulen = np.isfinite(P).all((0, 2)) if kay == "gefs" else np.isfinite(P).any((0, 2))
        m = (O["tur"] == 0) & O["asil"] & (O["bolge"] < 5) & (O["ilk"] <= self.son)
        O = {k: v[m] for k, v in O.items()}
        self.B = np.zeros((self.n, 36, 5), bool)
        k = ~O["acik_bas"]
        self.B[O["uye"][k], O["ilk"][k], O["bolge"][k]] = True
        self.surer = [(int(q), int(b), int(i), int(s)) for q, b, i, s in zip(O["uye"], O["bolge"], O["ilk"], O["son"])]
        self.A = y.akinlar(O["uye"], O["bolge"], O["ilk"], np.minimum(O["son"], self.son), O["acik_bas"], P)
        with np.errstate(invalid="ignore"):
            self.F = {a: x - np.nanmean(x, 0) for a, x in self.S.items()}


class Canli:
    """GÜN'de bilinen koşular. `pencere(ad, ilk, son)` dönemin yön senaryoları; `takvim_bilesik` aynı üyelerin takvim günlerine göre alanları."""

    def __init__(self, gun: str):
        import warnings
        warnings.filterwarnings("ignore", "Mean of empty slice")
        self.gun, self.D, self.N = gun, np.datetime64(gun, "D"), normal_kur()
        L = u.yukle()
        kay = {a: L.V[f"kayma_{a}"][:35].reshape(35, 25, 89).astype("f4") for a in ALAN}
        T = [q for q in ao.canli_kosular() if self.D - 5 * G1 <= q[2] <= self.D]
        yeni = {k: max((q for q in T if q[0] == k), key=lambda q: q[2], default=None) for k in ("ifs", "aifs")}
        self.K = [Kosu(*q, self.D, self.N, kay) for q in T if q[0] == "gefs" or q in yeni.values()]
        self.ref = {}
        self.rz = json.loads((KOK / "yol_ruzgar.json").read_text())
        self.og = json.loads((KOK / "yol_ogren.json").read_text())
        self.ay = dict(np.load(KOK / "yol_ayirici.npz"))
        self.oro = r.yukle().oro

    def olagan(self, k: Kosu, a: int, b: int) -> dict:
        """Aynı mevsim ve vadede modelin olağan payları; gefsr'nin ilk günleri eksik olduğundan 8. günden erken dönem aynı uzunlukta 8. günden başlatılır."""
        ad = "gefsr" if k.kay == "gefs" else "ecr"
        if ad not in self.ref:
            self.ref[ad] = model_akin(ad)
        kay = max(8 - a, 0)
        a, b = a + kay, min(b + kay, 35)
        A, D, B, _ = self.ref[ad]
        U = len(B) // len(D)
        R = np.flatnonzero(o.takvim(D, np.array([k.d])) <= o.YARI_MODEL)
        ic = np.isin(A["dizi"] // U, R)
        q = y.donem_uyeleri(_al(A, ic), len(B), a, b, B)
        ix = (R[:, None] * U + np.arange(U))
        yon = q["yon"][ix]
        p, s2 = y.pay_hatasi(yon, U)
        ul = q["ulasan"][ix]
        pu = ul.mean((0, 1))
        su = np.maximum(ul.mean(1).var(0, ddof=1) - pu * (1 - pu) / U, 0)
        sec = q["akin"][ix][yon >= 0]
        gid = [y.sira_adi(A_)[1] for A_ in _al(A, ic)["ilk"][sec]]
        return {"p": p, "s2": s2, "pu": pu, "su": su, "yok": float((yon < 0).mean()), "gidis": {x: gid.count(x) / len(gid) for x in sorted(set(gid))}, "kosu": len(R)}

    def havuz(self, a: np.datetime64, b: np.datetime64) -> tuple[list, list]:
        """(havuza giren koşular, dökümde kalanlar) ve gördükleri vade aralığı."""
        L = []
        for k in self.K:
            i, j = max(int((a - k.d).astype(int)), 1), min(int((b - k.d).astype(int)), int(np.flatnonzero(k.gorulen).max()))
            L.append((k, i, j, max(j - i + 1, 0) / (int((b - a).astype(int)) + 1)))
        G = sorted((q for q in L if q[0].kay == "gefs" and q[3] >= KAPSAM), key=lambda q: q[0].d)[-HAVUZ:]
        E = [q for q in L if q[0].kay != "gefs" and q[3] >= KAPSAM]
        return G + E, [q for q in L if q[0] not in [x[0] for x in G + E]]

    def uyeler(self, H: list) -> dict[str, np.ndarray]:
        """Havuzdaki bütün üyeler: h (havuz sırası), uye, yon, gun (vade), akin, ulasan, akin_sayisi."""
        L = []
        for h, (k, a, b, _) in enumerate(H):
            q = y.donem_uyeleri(k.A, k.n, a, b, k.B)
            L.append({"h": np.full(k.n, h), "uye": np.arange(k.n)} | q)
        return {c: np.concatenate([q[c] for q in L]) for c in L[0]}

    def _al(self, H: list, h, m, t, al) -> np.ndarray:
        """Üyelerin olaya hizalanmış alanları."""
        Y = np.full((len(h), len(y.GELISIM), 25, 89), np.nan, "f4")
        for i, (k, *_) in enumerate(H):
            q = h == i
            if q.any():
                Y[q] = y.hizala(al(k), m[q], t[q])
        return Y

    def gelisim(self, H: list, h, m, t) -> tuple[dict, dict]:
        """Yalnız bu üyelerin olaydan 10 gün önceden 3 gün sonraya gelişimi."""
        Z, gun = {}, []
        for a in ALAN:
            Y, F = self._al(H, h, m, t, lambda k: k.S[a]), self._al(H, h, m, t, lambda k: k.F[a])
            Z[a], d, Z[f"{a}_gecti"], n = y.bilesik(Y, F)
            Z[f"{a}_mutlak"] = np.nanmean(self._al(H, h, m, t, lambda k: k.M[a]), 0)
        U = self._al(H, h, m, t, lambda k: k.u250)
        un = np.full(U.shape, np.nan, "f4")
        for i, (k, *_) in enumerate(H):
            q = h == i
            if q.any():
                un[q] = y.hizala(np.broadcast_to(normal(self.N["u250"], k.g), k.u250.shape), m[q], t[q])
        un[~np.isfinite(U)] = np.nan
        ub, unb = np.nanmean(U, 0), np.nanmean(un, 0)
        bl = np.full((len(h), len(y.GELISIM), 3, 2), np.nan)
        for i, (k, *_) in enumerate(H):
            for j in np.flatnonzero(h == i):
                g = t[j] + np.array(y.GELISIM)
                v = (g >= 0) & (g < 36)
                bl[j, v, :, 0] = k.blok[m[j], g[v]]
                bl[j, v, :, 1] = np.nanmean(k.blok[:, g[v]], 0)
        bo = np.nanmean(bl, 0)                                             # [gün, blokaj, (bu üyeler, aynı koşuların bütün üyeleri)]
        iz = y.sogugun_izi(Z["t850"])
        J, JN = f.jet(ub, np.zeros_like(ub)), f.jet(unb, np.zeros_like(unb))
        al = lambda q, i: [round(float(x), 1) for x in q[i]] if np.isfinite(q[i]).all() else None
        for i, g in enumerate(y.GELISIM):
            if n[i] < 1:
                gun.append({"gun": g, "uye": 0})
                continue
            E = s7.eksenler(Z["z500_mutlak"][i], 4)
            C = [{c: x.get(c) for c in ("tur", "la", "lo", "ad", "hpa", "yuksek_yer")} | ({"sibirya": True} if x.get("sibirya") else {}) for x in s7.merkezler(Z["msl_mutlak"][i], self.oro)]
            w = np.cos(np.radians(LA))[y.r._S(80):y.r._S(30) + 1, None] * np.ones(len(LO))
            gun.append({"gun": g, "uye": int(n[i]), "eksen": [{c: e[c] for c in ("tur", "lo", "la", "egim", "guc", "iz")} for e in E], "merkez": C, "soguk": iz[i], "blokaj": {b: [round(100 * float(x)) for x in bo[i, c]] for c, b in enumerate(o.BLOK) if np.isfinite(bo[i, c]).all()},
                        "jet": {c: {"yer_hiz": al(J[c], i), "normal": al(JN[c], i)} for c in J}, "ayri_alan": {a: round(100 * float((Z[f"{a}_gecti"][i, s7.BOL] * w[:len(LA[s7.BOL])]).sum() / w[:len(LA[s7.BOL])].sum())) for a in ALAN}})
        return {"gun": gun}, Z

    def kosul_uyumu(self, H: list, h, m, t) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Üyelerin olaydan L gün önceki koşulları [n, 5, `KOSUL`], seyrek alanları ve iki ayırıcının seçtiği yön [2, n, 5] (−1 yok)."""
        n = len(h)
        K, F = np.full((n, 5, len(y.KOSUL)), np.nan, "f4"), np.full((n, 5, 3, len(y.SEY_LA), len(y.SEY_LO)), np.nan, "f4")
        for i, (k, *_) in enumerate(H):
            q = h == i
            if q.any():
                K[q], F[q] = ornekle(k.S | {"P": k.M["msl"], "T": k.M["t850"]}, k.M["z500"], m[q], t[q], 1, True)
        T = np.full((2, n, 5), -1)
        for a, ad in enumerate(("era", "gefsr")):
            for i, L in enumerate(y.ONCE):
                v = np.isfinite(K[:, i]).all(1)
                if v.any():
                    q = {c: self.ay[f"{ad}_{L}_{c}"] for c in "msWb"}
                    T[a, v, i] = ((K[v, i] - q["m"]) / q["s"] @ q["W"] + q["b"]).argmax(1)
        return K, F, T

    def guzergah(self, H: list, h, m, t, c: np.ndarray, vade: int) -> dict:
        """Üyelerin kendi rüzgârıyla geliş dilimi ve (Türkiye'de) kapı; `durum` neyin yazılabileceğidir."""
        yon, kp, ger = np.full(len(h), -1), np.full(len(h), -1), np.zeros(len(h), bool)
        for i, (k, *_) in enumerate(H):
            q = h == i
            if q.any():
                yon[q] = y.yorunge_yonu(k.U, k.V, m[q], t[q], c[q])[0]
                kp[q] = np.where(c[q] == 3, y.kapi(k.S["t850"], k.V, m[q], t[q]), -1)
                ger[q] = k.gercek
        b = y.YON[int(c[0])]
        v, kv = (yon >= 0) & (ger | self.rz["gecti"][b]), (kp >= 0) & (ger | self.rz["gecti"]["turkiye_kapi"])
        d = y.durum(vade, bool(ger.sum() >= y.EN_AZ_UYE), self.rz["gecti"][b])      # yalnız gerçek rüzgârı olan üyeler sayılır; türetilmiş rüzgâr sınırı geçmediyse o üyeler dışarıda
        dag = lambda x, m_, ad: {a: int((x[m_] == i).sum()) for i, a in enumerate([*ad, "belirsiz"])}
        o_ = {"durum": d, "kesin": False, "gercek_ruzgarli_uye": int(ger.sum()), "uye": int(len(h)), "dilim": dag(yon, v, y.DILIM), "dilim_uye": int(v.sum())}
        if b == "turkiye":
            o_ |= {"kapi": dag(kp, kv, f.KAPI), "kapi_uye": int(kv.sum())}
        E = self.rz["kaynak"]["ECMWF 2016–2019"][b]["dagilim_gercek"]
        o_["dilim_olagan"] = {a: round(100 * x / sum(E)) for a, x in zip([*y.DILIM, "belirsiz"], E)}
        en = max(y.DILIM, key=lambda a: o_["dilim"][a])
        kim = "gerçek rüzgârı arşivde bulunan" if ger.any() else "türetilmiş rüzgârla"
        o_["metin"] = (f"Güzergâh belirlenemedi: dönem 15. günden sonradır. Model rüzgârıyla {v.sum()} üye izlendi: {o_['dilim'][en]} üyede hava {en} yönünden geliyor, {o_['dilim']['belirsiz']} üyede belirgin yön yok." if vade > y.SON_GERCEK else
                       f"Güzergâh {d}: {kim} {v.sum()} üye izlendi, {o_['dilim'][en]} üyede hava {en} yönünden geliyor, {o_['dilim']['belirsiz']} üyede belirgin yön yok." if d != "belirlenemedi" else "Güzergâh belirlenemedi: türetilmiş rüzgâr geçmişte gerçek rüzgârla yeterince uyuşmadı.")
        return o_

    def takvim_bilesik(self, H: list, h, m, gunler) -> dict[str, np.ndarray]:
        """Seçilen üyelerin takvim günlerindeki ortalaması {alan: [gün, 25, 89] sapma, alan_mutlak, "uye": [gün]}."""
        g = np.asarray(gunler, "M8[D]")
        out = {}
        for a in ALAN:
            for ek, al in (("", lambda k: k.S[a]), ("_mutlak", lambda k: k.M[a])):
                Y = np.full((len(h), len(g), 25, 89), np.nan, "f4")
                for i, (k, *_) in enumerate(H):
                    j = (g - k.d).astype(int)
                    v = (j >= 0) & (j < 36)
                    q = np.flatnonzero(h == i)
                    if len(q) and v.any():
                        Y[np.ix_(q, np.flatnonzero(v))] = al(k)[np.ix_(m[q], j[v])]
                out[a + ek] = np.nanmean(Y, 0)
        out["uye"] = np.isfinite(Y[:, :, 10, 40]).sum(0)
        return out

    def pencere(self, ad: str, ilk, son, bolge: str | None = None, alanlar: bool = True) -> tuple[dict, dict]:
        """Dönemin yön senaryoları. bolge verilirse (tek aday) yalnız o bölge ve üyeleri, birincil olsun olmasın, o bölgeye ulaşanlardır. → (json sözlüğü, npz alanları)"""
        a, b = np.datetime64(ilk, "D"), np.datetime64(son, "D")
        H, dis = self.havuz(a, b)
        vade = [int((a - self.D).astype(int)), int((b - self.D).astype(int))]
        ko = lambda q, ic: {"kaynak": q[0].kay, "kosu": q[0].ad, "uye": q[0].n, "vade": [q[1], q[2]], "son_gun": str(q[0].d + q[2] * G1), "kapsam": round(100 * q[3]), "havuzda": ic, "gercek_ruzgar": q[0].gercek}
        O = {"ad": ad, "ilk": str(a), "son": str(b), "vade": vade, "kosu": [ko(q, True) for q in H] + [ko(q, False) for q in dis if q[3] > 0], "yon": {}}
        if not H:
            return O | {"metin": ["Bu dönemi yeterince gören koşu yok."]}, {}
        Q = self.uyeler(H)
        n, Z = len(Q["h"]), {}
        R = [self.olagan(k, i, j) for k, i, j, _ in H]
        w = np.array([k.n for k, *_ in H]) / n
        ort = lambda c: sum(x * q[c] for x, q in zip(w, R))
        p, s2, pu, su = ort("p"), ort("s2"), ort("pu"), ort("su")
        pay, ul = np.array([(Q["yon"] == c).mean() for c in range(5)]), Q["ulasan"].mean(0)
        z1, z2 = y.fark_z(pay, p, s2, n), y.fark_z(ul, pu, su, n)
        from scipy.stats import norm
        g1, g2 = r.bh(2 * norm.sf(np.abs(z1)), .1), r.bh(2 * norm.sf(np.abs(z2)), .1)
        O |= {"uye": n, "akinsiz": {"uye": int((Q["yon"] < 0).sum()), "pay": round(100 * float((Q["yon"] < 0).mean()), 1), "olagan": round(100 * ort("yok"), 1)}, "cok_akinli": int((Q["akin_sayisi"] > 1).sum())}
        def kosu_pay(c: int) -> list[dict]:
            e = Q["ulasan"][:, c] if bolge else Q["yon"] == c
            return [{"kosu": k.ad, "kaynak": k.kay, "uye": int(e[Q["h"] == i].sum()), "toplam": k.n, "pay": round(100 * float(e[Q["h"] == i].mean()), 1), "olagan": round(100 * float(R[i]["pu" if bolge else "p"][c]), 1)} for i, (k, *_) in enumerate(H)]
        gd = [y.sira_adi(H[i][0].A["ilk"][k])[1] for i, k in zip(Q["h"], Q["akin"]) if k >= 0]
        O["gidis"] = {a_: {"uye": gd.count(a_), "pay": round(100 * gd.count(a_) / max(len(gd), 1)), "olagan": round(100 * sum(x * q["gidis"].get(a_, 0) for x, q in zip(w, R)))} for a_ in ("tek bölge", "aynı anda", "batıdan doğuya", "doğudan batıya", "karışık")}
        v = Q["yon"] >= 0
        K, F, T = self.kosul_uyumu(H, Q["h"][v], Q["uye"][v], Q["gun"][v])
        yy = Q["yon"][v]
        O["kosul_uyumu"] = {adi: {L: {"uye": int((T[i, :, j] >= 0).sum()), "dogruluk": round(y.dengeli(yy[T[i, :, j] >= 0], T[i, T[i, :, j] >= 0, j]), 1)} for j, L in enumerate(y.ONCE) if (T[i, :, j] >= 0).sum() >= 20} for i, adi in enumerate(("ERA5", "GEFS yeniden tahmin"))}
        dogru = self.og["kosul"]["tablo"]
        for c, x in enumerate(y.YON):
            if bolge and x != bolge:
                continue
            m = Q["ulasan"][:, c] if bolge else Q["yon"] == c
            h, uye = Q["h"][m], Q["uye"][m]
            if bolge:                                                     # adayda olay günü bölgenin kendi başlangıcı
                gun = np.array([next(int(q) for q in np.flatnonzero(H[i][0].B[j, :, c]) if H[i][1] <= q <= H[i][2]) for i, j in zip(h, uye)], int)
            else:
                gun = Q["gun"][m]
            q = {"ad": y.AD[x], "uye": int(m.sum()), "toplam": n, "pay": round(100 * float(m.mean()), 1), "olagan": round(100 * float((pu if bolge else p)[c]), 1), "z": round(float((z2 if bolge else z1)[c]), 1), "belirgin": bool((g2 if bolge else g1)[c]),
                 "ulasan": {"uye": int(Q["ulasan"][:, c].sum()), "pay": round(100 * float(ul[c]), 1), "olagan": round(100 * float(pu[c]), 1), "z": round(float(z2[c]), 1), "belirgin": bool(g2[c])}, "kosular": kosu_pay(c)}
            if m.sum():
                I = np.array([H[i][0].A["ilk"][k] if k >= 0 else np.full(5, -1) for i, k in zip(h, Q["akin"][m])])
                gc = [y.sira_adi(k) for k in I]
                t0 = np.array([H[i][0].d for i in h]) + gun
                yuk = np.array([H[i][0].A["yuk"][k].max() if k >= 0 else np.nan for i, k in zip(h, Q["akin"][m])])
                say = lambda L: dict(sorted(((k, L.count(k)) for k in set(L)), key=lambda e: (-e[1], e[0])))
                q |= {"tarih": {"ilk": str(t0.min()), "ortanca": str(np.sort(t0)[len(t0) // 2]), "son": str(t0.max())}, "birlikte": {b_: int((I[:, k] >= 0).sum()) for k, b_ in enumerate(y.YON) if k != c and (I[:, k] >= 0).any()}, "sira": say([k[0] for k in gc if k[0]]), "gidis": say([k[1] for k in gc if k[0]]),
                      "ilk_soguyan": say([k[0].split(">")[0] for k in gc if k[0]]), "yuk_ortanca": round(float(np.nanmedian(yuk)), 1), "guzergah": self.guzergah(H, h, uye, gun, np.full(len(h), c), vade[1])}
                Z[f"{x}_uye"] = np.stack([h, uye, gun], 1).astype("i2")
            if m.sum() >= y.EN_AZ_UYE:
                q["gelisim"], G = self.gelisim(H, h, uye, gun)
                d = [e["gun"] for e in q["gelisim"]["gun"] if e["uye"] >= y.EN_AZ_UYE and e["gun"] <= 0 and e["ayri_alan"]["z500"] >= AYRI]
                art, e = None, 0
                while e in d:
                    art, e = e, e - 1
                q["ayrisma_gunu"] = art                                   # geriye doğru kesintisiz: 500 hPa'da alanın en az %5'inde aynı koşunun öbür üyelerinden ayrı
                if alanlar:
                    for al in ALAN:
                        k = lambda s: np.where(np.isfinite(s), np.clip(np.rint(s * OLCEK[al]), -32767, 32767), -32768).astype("i2")
                        Z[f"{x}_{al}"], Z[f"{x}_{al}_mutlak"], Z[f"{x}_{al}_gecti"] = k(G[al]), k(G[f"{al}_mutlak"] - (1000 if al == "msl" else 0)), np.packbits(G[f"{al}_gecti"])
            if m.sum() >= y.EN_AZ_UYE and not bolge:
                k = yy == c
                S = {}
                for j, L in enumerate(y.ONCE):
                    fv = np.isfinite(F[k, j]).all((1, 2, 3))
                    if fv.sum() < y.EN_AZ_UYE:
                        continue
                    X = F[k, j][fv].mean(0)
                    ben = {adi: [round(y.benzerlik(X, self.ay[f"{s}_alan"][q_, j]), 2) for q_ in range(5)] for s, adi in (("era", "ERA5"), ("gefsr", "GEFS"))}
                    S[L] = {"uye": int(fv.sum()), "desen": {adi: {"kendi": e[c], "en_yakin": y.YON[int(np.argmax(e))]} for adi, e in ben.items()},
                            "kosul": [{"ad": e["ad"], "gecmis_fark": e["fark"], "canli_fark": round(float((np.nanmean(K[k, j, i_]) - np.nanmean(K[~k, j, i_])) / max(np.nanstd(K[:, j, i_]), 1e-6)), 2)} for e in dogru.get(x, {}).get(str(L), []) if e["dogrulandi"] for i_ in [y.KOSUL.index(e["kosul"])]][:6]}
                    for e in S[L]["kosul"]:
                        e["uyuyor"] = bool(np.sign(e["gecmis_fark"]) == np.sign(e["canli_fark"]))
                q["kosullar"] = S
            q["metin"] = self.metin(x, q, bool(bolge))
            O["yon"][x] = q
        O["metin"] = O["yon"][bolge]["metin"] if bolge else self.ozet(O)
        g = KOK / f"olay_gercek_{self.gun}.npz"
        if g.exists() and not bolge and not ao.SABAH:
            O["gercek"] = self.gercek(g, a, b)
        return O, Z

    def gercek(self, yol: Path, a, b) -> dict | None:
        """Olmuş gün: dönemde gerçekte ne oldu. Yalnız sonradan doğrulama; hesaba girmez."""
        with np.load(yol) as z:
            P = z["p_soguk"][0, ..., :5].astype("f4")
            O = {k: z[f"o_{k}"] for k in ("uye", "bolge", "tur", "ilk", "son", "asil", "acik_bas")}
            d = z["kosu"].astype("M8[D]")[0]
        P = np.where(P == -32768, np.nan, P / 100)
        i, j, n = int((a - d).astype(int)), int((b - d).astype(int)), int(np.flatnonzero(np.isfinite(P[0, :, 3])).max())
        if j > n:
            return {"son_bilinen": str(d + n * G1), "not": "dönem bitmedi"} if i <= n else None
        m = (O["tur"] == 0) & O["asil"] & (O["bolge"] < 5)
        A = y.akinlar(*(O[k][m] for k in ("uye", "bolge", "ilk", "son", "acik_bas")), P)
        L = [{"yon": y.YON[c], "gun": str(d + int(t) * G1), "yuk": round(float(k.max()), 1), "sira": y.sira_adi(q)[0], "gidis": y.sira_adi(q)[1]} for c, t, k, q in zip(A["yon"], A["gun"], A["yuk"], A["ilk"]) if i <= t <= j]
        return {"akin": sorted(L, key=lambda q: -q["yuk"]), "not": "sonradan bilinen, hesaba girmez"}

    def metin(self, x: str, q: dict, tek: bool = False) -> list[str]:
        S = s7.sayi
        L = [f"{q['toplam']} üye içinde {q['uye']} üyede (%{S(q['pay'], 0)}, olağan %{S(q['olagan'], 0)}) " + (f"soğuk {y.IYI[x]} ulaşıyor. " if tek else f"soğuk en çok {y.IYI[x]} yöneliyor. ") + ("Pay olağandan belirgin biçimde ayrı." if q["belirgin"] else "Fark, geçmiş koşulardaki olağan oynamanın içinde.")]
        if q["uye"] == 0:
            return L
        if q.get("birlikte"):
            e = max(q["birlikte"], key=q["birlikte"].get)
            L.append(f"Bunlardan {q['birlikte'][e]} üyede aynı soğuk {y.IYI[e]} {'de' if e == 'turkiye' else 'da'} ulaşıyor. Gidiş: " + ", ".join(f"{k} {v} üye" for k, v in q["gidis"].items()) + ".")
        if q["uye"] < y.EN_AZ_UYE:
            return L + ["Üye az: ortak gelişim yorumlanmaz."]
        G = {e["gun"]: e for e in q["gelisim"]["gun"] if e["uye"] >= y.EN_AZ_UYE}
        for g in (-10, -7, -5, -3, 0):
            if g not in G or G[g]["ayri_alan"]["z500"] < AYRI:            # öbür üyelerden ayrılmayan günün ortalaması bu yöne özgü değildir, yazılmaz
                continue
            e, yer = G[g], []
            for t in ("sırt", "oluk"):
                for k in [k for k in e["eksen"] if k["tur"] == t and -60 <= k["lo"] <= 70][:1]:
                    yer.append(f"en belirgin {t} {S(abs(k['lo']), 0)}° {'doğu' if k['lo'] >= 0 else 'batı'} boylamında")
            if e["soguk"] and e["ayri_alan"]["t850"] >= AYRI:
                yer.append(f"en soğuk sapma {e['soguk']['ad'].removesuffix(' çevresi')} çevresinde ({S(e['soguk']['sapma'])} °C)")
            L.append((f"Olaydan {-g} gün önce: " if g else "Olay günü: ") + ", ".join(yer) + ".")
        a = q["ayrisma_gunu"]
        L.append("500 hPa'da bu üyeler aynı koşunun öbür üyelerinden " + (f"ancak olaydan {-a} gün önce ayrılmaya başlıyor; daha öncesinde ortak bir oluşum görülmüyor." if a and a > y.GELISIM[0] else "on gün öncesinden beri ayrı." if a else "yalnız olay günü ayrılıyor; öncesinde ortak bir oluşum görülmüyor." if a == 0 else "ayırt edilemiyor: ortak bir oluşum görülmüyor."))
        return L + [q["guzergah"]["metin"]]

    def ozet(self, O: dict) -> list[str]:
        S = s7.sayi
        sir = sorted(O["yon"], key=lambda x: -O["yon"][x]["pay"])
        bel = [x for x in sir if O["yon"][x]["belirgin"]]
        L = [f"{O['uye']} üyede soğuğun birincil yönü: " + ", ".join(f"{y.AD[x]} %{S(O['yon'][x]['pay'], 0)} (olağan %{S(O['yon'][x]['olagan'], 0)})" for x in sir) + f"; hiçbir bölgeye asil soğuk inmeyen %{S(O['akinsiz']['pay'], 0)} (olağan %{S(O['akinsiz']['olagan'], 0)})."]
        L.append("Olağandan belirgin ayrılan yön: " + ", ".join(f"{y.AD[x]} ({'çok' if O['yon'][x]['z'] > 0 else 'az'})" for x in bel) + "." if bel else "Hiçbir yönün payı, geçmiş koşularda görülen olağan oynamanın dışına çıkmıyor: üyeler bir yolu öne çıkarmıyor.")
        if O["vade"][1] > y.SON_GERCEK:
            L.append("Dönem 15. günden sonradır: yön payları senaryodur, güzergâh kesin değildir.")
        return L


def _sozluk(x):
    return {str(k): _sozluk(v) for k, v in x.items()} if isinstance(x, dict) else [_sozluk(v) for v in x] if isinstance(x, (list, tuple)) else x


ORTAK = {"la": LA, "lo": LO, "gun": np.array(y.GELISIM), "alan": np.array(ALAN), "olcek": np.array([OLCEK[a] for a in ALAN]), "yon": np.array(y.YON)}


def canli(*gunler: str) -> None:
    for gun in gunler or tuple(DONEM):
        C = Canli(gun)
        A = ana_donem(gun)
        P = A + [(donem_adi(C.D + a * G1, C.D + b * G1), str(C.D + a * G1), str(C.D + b * G1)) for a, b in ADIM]
        O, Z = {"sema": 1, "gun": gun, "ana": [p[0] for p in A], "donem": {}}, dict(ORTAK)
        for ad, a, b in P:
            q, z = C.pencere(ad, a, b)
            q["npz"] = kod_adi(a, b)
            O["donem"][ad] = q
            Z |= {f"{q['npz']}/{k}": v for k, v in z.items()}
            print(gun, ad, q["metin"], flush=True)
        yaz(ao.yer().resolve() / f"yol_{gun}.json", _sozluk(O), True)
        np.savez_compressed(ao.yer() / f"yol_{gun}.npz", **Z)


def aday(gun: str, bolge: str, ilk: str, son: str) -> None:
    C = Canli(gun)
    q, z = C.pencere(donem_adi(ilk, son), ilk, son, bolge)
    ad = f"yol_{gun}_{bolge}_{kod_adi(ilk, son)}"
    yaz(f"{ad}.json", _sozluk({"sema": 1, "gun": gun, "aday": bolge} | q), True)
    np.savez_compressed(KOK / f"{ad}.npz", **ORTAK, **z)
    print(json.dumps(_sozluk({k: v for k, v in q["yon"][bolge].items() if k not in ("gelisim", "kosular")}), ensure_ascii=False, indent=1))


def ozetle() -> None:
    """Geçmiş sınamalar ve üç günün ana dönemleri → `havadrm/analysis/yol7k.json`."""
    R, G = (json.loads((KOK / f"yol_{a}.json").read_text()) for a in ("ruzgar", "ogren"))
    k = G["kosul"]
    k["tablo"] = {a: {L: [x for x in v if x["dogrulandi"]][:8] for L, v in q.items()} for a, q in k["tablo"].items()}
    E, sr = _ornek("era"), {}
    for c, b in enumerate(y.YON):                                         # gerçekte soğuma sırası, ERA5 1960–2022
        g = [y.sira_adi(np.where(q > -99, q + 1000, -1)) for q in E["ilk"][E["yon"] == c].astype(int)]
        L = [k[0].split(">") for k in g]
        sr[b] = {"akin": len(g), "gidis": {a: round(100 * sum(k[1] == a for k in g) / len(g)) for a in ("tek bölge", "aynı anda", "batıdan doğuya", "doğudan batıya", "karışık")}, "once": {a: round(100 * sum(a in k[:k.index(b)] for k in L) / len(L)) for a in y.YON if a != b}, "birlikte": {a: round(100 * sum(a in k for k in L) / len(L)) for a in y.YON if a != b}}
    out = {"sema": 1, "kilit": {a: v for a, v in json.loads((KOK / "yol_kilit.json").read_text()).items() if a in ("zaman", "kod", "degisiklik", "sinama")}, "kod_ayni": json.loads((KOK / "yol_kilit.json").read_text())["kod"] == kod_ozeti(),
           "yon": y.AD, "akin": {a: np.bincount(_ornek(a)["yon"], minlength=5).tolist() for a in ("era", "e00", "gefsr", "ecr")}, "sira": sr, "ayirma": G["ayirma"], "kosul": {a: v for a, v in k.items() if a != "ortalama"}, "yon_payi": G["yon_payi"], "z_denetimi": G["z_denetimi"], "ruzgar": R, "canli": {}}
    for gun in DONEM:
        q = json.loads((KOK / f"yol_{gun}.json").read_text())
        out["canli"][gun] = {ad: {a: v for a, v in d.items() if a != "yon"} | {"yon": {b: {a: v for a, v in x.items() if a != "gelisim"} for b, x in d["yon"].items()}} for ad, d in q["donem"].items() if ad in q["ana"]}
    CIKTI.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(CIKTI, CIKTI.stat().st_size)


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
