"""7J denetimi: 7I motorunun ("eski motor") geçmiş kıyası, canlı tahmininin parçalara ayrılması, girdi çıkarma deneyleri; yeni motor adayları için ortak sınama işlevleri. Ağ yok, elle çalışır, üretim çağırmaz.

    python -m araclar.denetim7j kiyas            dört başvuru tahmini → `.cache/7j/kiyas.npz`, İstanbul üyeleri → `.cache/7j/kiyas_ist.npz` (~3 dk)
    python -m araclar.denetim7j sinama           beceri tabloları   → `havadrm/analysis/denetim7j.json` "kiyas", "istanbul_uclu", "cikarma"
    python -m araclar.denetim7j canli [GÜN ...]  ağırlığın hesabı, ayrışma, girdi çıkarma → `.cache/7j/denetim_GÜN.json`; araştırma günlerinde aynı dosyada "canli" (~1 dk/gün)
    python -m araclar.denetim7j ozet

ADAY TAHMİN SINAMAK (yeni motor buradan geçer; ölçüler ve satırlar başvurularla birebir aynıdır)
  Q = kiyas_oku()                         yalnız GELİŞTİRME kışları (2007–2013); kiyas_oku(TUM) kilit dosyası yoksa `Kilitli` hatası verir
      Q["D"] [koşu] M8[D]   Q["kis"] [koşu]   Q["pencere"] [ad]   Q["tahmin"][motor][alan] [koşu, pencere, 250]   Q["gercek"][alan] aynı biçim
      motor: "ham" (GEFS 11 üye ortalaması, ERA5'in önceki 20 kış normaline göre), "duzeltilmis" (vadeye bağlı kayması çıkarılmış), "sonumlu" (normale çekilmiş, endekssiz), "eski" (7I'nın bütünü; NAO canlıdaki gibi D−7..D−2'den okunur, bkz. `nao_kaynagi`), "eski_7i" (7I'nın yayımladığı sınama: NAO D−1 ile, yalnız yeniden üretim denetimi için), "eski_kaymasiz" (eski motordan yalnız kayma düzeltmesi çıkarılmış),
             "tek_katsayi" (düzeltilmiş × pencere ve alan başına tek sayı; önceki kışlardan en küçük kareler. Bileşen bileşen sönümün buna üstünlüğü motorun asıl öğrendiğidir)
      Klimatoloji her yerde sıfır alandır. Bütün öğrenme (normal, kayma, bileşen, sönüm, endeks) yalnız sınanan kıştan önceki kışlardandır.
  degerlendir({"aday": {"t850": X, ...}}, D, pencereler, kislar=GELISTIRME, bolgeler=("harita", "avrupa", "istanbul"), tekrar=2000)
      X [koşu, pencere, 25, 89] sapma alanı (ERA5'in önceki 20 kış normaline göre, `sinama7i.hizala` ile aynı) ya da [koşu, pencere, 250] taban katsayısı (`kata`/`alana` çevirir)
      D X'in satır günleri; başvuruda olmayan günler atılır, istenen kışların başvuruda olup adayda olmayan günü varsa hata verir (seçmeli puan olmasın diye); eksik=True ile yalnız ortak günler puanlanır ve kayda yazılır
      → [kayıt]: {"aday", "alan", "pencere", "vade": [ilk, son], "bolge", "kis": [ilk, son], "kosu", "etkin_kosu", "kis_sayisi",
                  "mse": [v, %5, %95]  klimatolojiye göre kareli hata azalması, %      "acc": [v, %5, %95] merkezli bağıntı      "acc0" merkezsiz bağıntı
                  "fark": {"klim"|"ham"|"duzeltilmis"|"eski": [v, %5, %95]}  adayın kazancı, klimatoloji hatasının yüzdesi (artı: aday iyi), aynı koşularda eşli
                  "acc_farki": {"duzeltilmis"|"eski": [v, %5, %95]}  adayın bağıntısı eksi onunki, eşli
                  "kis_farki": {kış: eskiye göre kazanç, %}, "rms": {"aday", "klim", "ham", "duzeltilmis", "eski"}}
  uclu_degerlendir({"aday": P}, D, pencereler, kislar)   P [koşu, pencere, 3] İstanbul 850 hPa alt/orta/üst üçte bir olasılığı → aynı biçimde "rpss"
  etkin(D, pencere) penceresi örtüşmeyen koşu sayısı

KİLİT: 2014–2020 kışları (KILITLI) `.cache/7j/kilit.json` olmadan puanlanmaz; dosyada "zaman" anahtarı olmalıdır. Kilitli kışlarda yapılan her çağrı `.cache/7j/kilit_kayit.jsonl`a yazılır. Aynı kural `kiyas_oku` için de geçerlidir.
Yalnız bu dosyanın kendi başvuru tabloları (yeni aday içermez, 7I'da zaten görülmüş sayılardır) kilitsiz hesaplanır.

ÖLÇÜLER
  bölge        "harita" 20–80° K, 90° B–130° D; "avrupa" 30–60° K, 10° B–60° D; "istanbul" 41° K 29° D (dört düğümden doğrusal ara değer)
  mse          100·(1 − Σ(p−y)²/Σy²), alan ağırlıklı, bölgedeki bütün koşular toplanarak
  acc          alanlarda her haritanın bölge ortalaması çıkarılır; İstanbul'da koşular boyunca ortalama çıkarılır
  aralık       kışlar yeniden örneklenerek %90; en çok yedi kışta bütün örneklemeler sayılır (`tam_aralik`), daha çoğunda 2000 çekiliş (`ufuk7i.aralik`); yedi kışla aralık olduğundan biraz dar çıkar
  taban        alanlar 250 katsayılı sabit tabandadır (`sinama7i.taban`, veriden bağımsız); aday, başvuru ve gerçek aynı tabandan geçer
"""
from __future__ import annotations

import itertools
import json
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np

from araclar import sinama7i as s7
from havadrm.analysis import fizik7g as f, ufuk7i as u, ufuk7i_senaryo as s
from havadrm.sabah35 import gun as gn

KOK = Path(__file__).resolve().parents[1]
OZ = KOK / ".cache/7j"
KIYAS, IST_DOSYA, KILIT, KAYIT = OZ / "kiyas.npz", OZ / "kiyas_ist.npz", OZ / "kilit.json", OZ / "kilit_kayit.jsonl"
CIKTI = KOK / "havadrm/analysis/denetim7j.json"
ALAN = u.ALAN
GELISTIRME, KILITLI = tuple(range(2007, 2014)), tuple(range(2014, 2021))
TUM = GELISTIRME + KILITLI
PEN = [p for p in u.PENCERE if p[0] in "soh"]                             # o11, h3, h4, h5, s8..s29
SINAMA = ("s15", "h3", "s17", "h4", "s24", "h5")
MOTOR = ("ham", "duzeltilmis", "sonumlu", "eski", "eski_7i", "eski_kaymasiz", "tek_katsayi")
BASVURU = ("klim", "ham", "duzeltilmis", "eski")
BOLGE = {"harita": ((20.0, 80.0), (-90.0, 130.0)), "avrupa": ((30.0, 60.0), (-10.0, 60.0))}
BOLGELER = (*BOLGE, "istanbul")
BIRIM = {"z500": "m", "t850": "°C", "msl": "hPa"}


class Kilitli(RuntimeError):
    """Kilitli sınama kışlarına kilit dosyası olmadan bakılmak istendi."""


def kilit_denetle(kislar, not_: dict | None = None) -> None:
    """Kilitli kış istenmişse `kilit.json` ister; çağrıyı kaydeder."""
    x = sorted({int(k) for k in kislar} & set(KILITLI))
    if not x:
        return
    if not KILIT.exists():
        raise Kilitli(f"{x[0]}–{x[-1]} kışları kilitli: önce adaylar dondurulup {KILIT} yazılmalı")
    ham = KILIT.read_text(encoding="utf-8")
    z = json.loads(ham).get("zaman")
    if not z:
        raise Kilitli(f"{KILIT} içinde 'zaman' yok")
    with open(KAYIT, "a", encoding="utf-8") as h:
        h.write(json.dumps({"an": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kilit": z, "kis": x} | (not_ or {}), ensure_ascii=False) + "\n")


# --- taban ve bölgeler -----------------------------------------------------------------------------------

def kata(X: np.ndarray) -> np.ndarray:
    """[..., 25, 89] sapma alanı → [..., 250] katsayı."""
    return s7.indir(np.asarray(X, "f4"), *s7.taban("b"))


def alana(c: np.ndarray) -> np.ndarray:
    """[..., 250] → [..., 25, 89]"""
    return (c @ s7.geri()).reshape(*c.shape[:-1], len(f.LA), len(f.LO)).astype("f4")


def bolge_agirligi(ad: str) -> np.ndarray:
    """[2225] toplamı 1 olan alan ağırlığı; İstanbul'da dört düğümün ara değer ağırlığı."""
    if ad == "istanbul":
        return f.nokta(np.eye(len(f.LA) * len(f.LO)).reshape(-1, len(f.LA), len(f.LO)), *f.IST)
    w = np.zeros((len(f.LA), len(f.LO)))
    j = s.kesik(BOLGE[ad])
    w[j] = np.broadcast_to(np.cos(np.radians(f.LA))[j[0]], w[j].shape)
    return (w / w.sum()).ravel()


def terimler(p: np.ndarray, y: np.ndarray, bolge: str, G: np.ndarray) -> np.ndarray:
    """p, y [koşu, r] → [koşu, 7]: e², y², py, p² (merkezsiz) ve bağıntı için üç terim. Alanda bölge ortalaması çıkarılmış py, p², y²; noktada p, y, 1."""
    w = bolge_agirligi(bolge)
    if bolge == "istanbul":
        g = G @ w
        a, b = p @ g, y @ g
        return np.stack([(a - b) ** 2, b * b, a * b, a * a, a, b, np.ones(len(a))], 1).astype("f8")
    j = w > 0
    a, b, w = p @ G[:, j], y @ G[:, j], w[j]
    t = lambda q, r: ((q * r) @ w).astype("f8")
    am, bm = a - (a @ w)[:, None], b - (b @ w)[:, None]
    return np.stack([t(a - b, a - b), t(b, b), t(a, b), t(a, a), t(am, bm), t(am, am), t(bm, bm)], 1)


def _acc(nokta: bool):
    if nokta:
        return lambda T: (T[..., 2] - T[..., 4] * T[..., 5] / T[..., 6]) / np.sqrt(np.maximum((T[..., 3] - T[..., 4] ** 2 / T[..., 6]) * (T[..., 1] - T[..., 5] ** 2 / T[..., 6]), 1e-12))
    return lambda T: T[..., 4] / np.sqrt(np.maximum(T[..., 5] * T[..., 6], 1e-12))


@lru_cache(maxsize=None)
def ornekler(k: int) -> tuple[np.ndarray, np.ndarray]:
    """k kışın yerine koyarak k'lık bütün örneklemeleri: ([bileşim, k] her kışın kaç kez geçtiği, [bileşim] o bileşimin kaç ayrı sırayla çıktığı; toplamı k^k)."""
    S = np.array([q for q in itertools.product(range(k + 1), repeat=k - 1) if sum(q) <= k], int).reshape(-1, k - 1)
    S = np.concatenate([S, k - S.sum(1, keepdims=True)], 1)
    f_ = np.array([math.factorial(i) for i in range(k + 1)])
    return S, math.factorial(k) // np.prod(f_[S], 1)


def tam_aralik(T: np.ndarray, K: np.ndarray, olc) -> list[float]:
    """%90 aralık, bütün örneklemelerden (yedi kışta 7⁷ = 823.543): rastgelelik ve tohum yoktur. `np.nanpercentile` ile aynı ara değer."""
    S, n = ornekler(len(np.unique(K)))
    x = np.asarray(olc(S @ np.stack([T[K == k].sum(0) for k in np.unique(K)])), "f8")
    i = np.argsort(x)
    i = i[np.isfinite(x[i])]
    if not len(i):
        return [np.nan, np.nan]
    c, x = np.cumsum(n[i]), x[i]
    out = []
    for p in (.05, .95):
        q = p * (c[-1] - 1)
        a, b = (x[np.searchsorted(c, w, side="right")] for w in (math.floor(q), math.ceil(q)))
        out.append(float(a + (b - a) * (q % 1)))
    return out


def ucle(T: np.ndarray, K: np.ndarray, olc, tekrar: int = 2000, hane: int = 2) -> list[float]:
    """[değer, %5, %95]; en çok yedi kışta aralık tamdır (`tam_aralik`), daha çoğunda `tekrar` örneklemedendir."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return [round(float(x), hane) + 0.0 for x in (olc(T.sum(0)), *(tam_aralik(T, K, olc) if len(np.unique(K)) <= 7 else u.aralik(T, K, olc, tekrar)))]


def acc_farki(A: np.ndarray, B: np.ndarray, K: np.ndarray, nokta: bool, tekrar: int = 2000) -> list[float]:
    """İki tahminin (`terimler`) bağıntı farkı A − B, aynı kış örneklemeleriyle."""
    o = _acc(nokta)
    return ucle(np.concatenate([A, B], 1), K, lambda q: o(q[..., :7]) - o(q[..., 7:]), tekrar, 3)


def fark(e_aday: np.ndarray, e_taban: np.ndarray, y2: np.ndarray, K: np.ndarray, tekrar: int = 2000) -> list[float]:
    """Eşli kazanç: 100·(Σe_taban² − Σe_aday²)/Σy²"""
    return ucle(np.stack([e_taban - e_aday, y2], 1), K, lambda q: 100 * q[..., 0] / q[..., 1], tekrar)


def etkin(D: np.ndarray, pencere: str) -> int:
    """Penceresi bir öncekiyle örtüşmeyen koşu sayısı."""
    a, b = u.PENCERE[pencere]
    n, son = 0, None
    for d in np.sort(np.asarray(D, "M8[D]")):
        if son is None or (d - son).astype(int) >= b - a + 1:
            n, son = n + 1, d
    return n


def bagimsiz(Y: np.ndarray, D: np.ndarray, K: np.ndarray) -> int:
    """Ardışık haftaların gerçek düzenleri birbirine benzer: n·(1−r)/(1+r); r, aynı kışta bir hafta arayla koşuların gerçekleşen haritalarının bağıntısı."""
    i = np.nonzero((np.diff(D).astype(int) == 7) & (np.diff(K) == 0))[0]
    r = max(float((Y[i] * Y[i + 1]).sum() / np.sqrt((Y[i] ** 2).sum() * (Y[i + 1] ** 2).sum())), 0)
    return int(round(len(D) * (1 - r) / (1 + r)))


# --- NAO kaynağı: canlıda bilinen günlerle ------------------------------------------------------------------

@lru_cache(maxsize=1)
def _nao_sapma() -> tuple[np.ndarray, np.ndarray]:
    """(gün, NAO'nun o kıştan önceki 20 kışın normalinden sapması), `sinama7i.sapmalar` ile aynı hesap."""
    g = np.concatenate([np.load(p)["gun"] for p in sorted((s7.OZ / "era").glob("*.npz"))]).astype("M8[D]")
    with np.load(s7.KOK / "endeks.npz") as z:
        x = z["nao"][(g - z["gun"].astype("M8[D]")[0]).astype(int)]
    K = u.kis(g)
    return g, s7.sapmala(x, g, K, s7.onceki_normal(x, g, K))


def nao_kaynagi(r: dict, geri: int = 2) -> np.ndarray:
    """Bir kışın (`ogren/durum/<kış>.pkl`) NAO'dan tahmini [koşu, pencere, alan, 40], girdi D−7..D−`geri` ortalaması.

    7I'nın sınaması D−1'i de kullanmıştı; o gün sabah henüz yayımlanmamış olur ve canlı hesap onu almaz (`ufuk7i.durum`). Katsayılar canlıdaki gibi aynen kalır, yalnız girdi canlıdaki günlere iner. geri=1 7I'nın kaydını verir."""
    g, x = _nao_sapma()
    i = np.searchsorted(g, np.asarray(r["D"], "M8[D]"))
    with np.errstate(invalid="ignore"):
        q = np.nanmean(x[i[:, None] + np.arange(-7, 1 - geri)], 1)
    return (np.nan_to_num(q[:, None] * r["yuk"]["nao"][0][1]) @ r["B"]["yalniz_nao"]).reshape(r["dog"]["yalniz_nao"].shape).astype("f4")


def canli_nao(L: dict[int, dict], ks: list[tuple]) -> dict[int, dict]:
    """`sinama7i.durum_oku` kaydından `birlesik`in okuduğu kadarı; NAO kaynağı canlıda bilinen günlerden."""
    return {w: {"D": r["D"], "dog": {k: nao_kaynagi(r) if k == "yalniz_nao" else r["dog"][k] for _, k in ks}} for w, r in L.items()}


# --- başvuru tahminleri ----------------------------------------------------------------------------------

def _sonum_kat(o: dict, w: int, n: int) -> np.ndarray:
    q = o["kat"][int(w)]
    return u.sonum(q["C"], q["V"], q["S2"], q["uye"], n, q["ceza"][:, None])


def kiyas_kur() -> None:
    """7I'nın sınama zinciri olduğu gibi yeniden çalıştırılır (`sinama7i.hizala` → `dinamik` → `birlesik`); ara ürünler sabit tabana geri döndürülüp saklanır."""
    t0 = time.time()
    P = json.loads(u.PUAN.read_text(encoding="utf-8"))
    acik = {a: tuple(v) for a, v in P["secilen_durum"]["acik"].items()}
    ks = [("dog", f"yalniz_{b}") for b in P["secilen_durum"]["bloklar"]]
    E0 = dict(np.load(s7.OZ / "e00.npz"))
    K0 = u.kis(E0["gun"])
    N0 = {a: s7.onceki_normal(E0[a], E0["gun"], K0) for a in ALAN}
    Lp = s7.durum_oku()
    V, L1, Lp = {w: r["V"] for w, r in Lp.items()}, {w: {"D": r["D"], "dog": {k[1]: r["dog"][k[1]] for k in ks}} for w, r in Lp.items()}, canli_nao(Lp, ks)
    H = s7.hizala(s7.tahmin_oku("gefsr"), E0, N0)
    print("koşular", len(H["D"]), round(time.time() - t0), flush=True)
    O = s7.dinamik(H, V, ham=True)
    B, B1 = (s7.birlesik(H, O, x, ks, s7.CEZA, acik) for x in (Lp, L1))
    OR = s7.oranlar(O, B, H)
    print("motor", round(time.time() - t0), flush=True)
    m = B["z500"]["m"]
    if any(not np.array_equal(m, b["m"]) for b in B.values()):
        raise ValueError("alanların satırları farklı")
    D, K, j = H["D"][m], H["kis"][m], [s7.PEN.index(p) for p in PEN]
    out = {"D": D.astype(str), "kis": K, "pencere": np.array(PEN)}
    for a, b in B.items():
        n, S = H["A"][a].shape[1], np.zeros_like(b["p"])
        for w in np.unique(K):
            S[K == w] = _sonum_kat(O[a], w, n)
        o, tek = O[a], np.zeros((len(K), len(s7.PEN)))
        t, py, p2 = o["m"], (o["x"] * o["y"]).sum(-1, dtype="f8"), (o["x"] ** 2).sum(-1, dtype="f8")
        for w in np.unique(K):
            e = t & u.egitim_maskesi(H["kis"], w)
            tek[K == w] = np.clip(py[e].sum(0) / p2[e].sum(0), 0, 1)
        X = {"ham": b["h"], "tek_katsayi": b["x"] * tek[..., None].astype("f4"), "duzeltilmis": b["x"], "sonumlu": b["p0"], "eski": b["p"], "eski_7i": B1[a]["p"], "eski_kaymasiz": b["p"] + b["A"][..., :1] * S * (b["h"] - b["x"]), "gercek": b["y"]}
        for k, x in X.items():
            c = np.empty((len(K), len(j), s7.R), "f4")
            for w in np.unique(K):
                c[K == w] = x[K == w][:, j] @ O[a]["V"][int(w)]
            out[f"{k}_{a}"] = c
    OZ.mkdir(parents=True, exist_ok=True)
    s7._yaz(KIYAS, **out)
    s7._yaz(IST_DOSYA, **_ist_uye("t850", H, O, B, OR, E0, K0, N0, m, D, K))
    print(KIYAS, f"{KIYAS.stat().st_size / 1e6:.0f} MB", round(time.time() - t0), flush=True)


def _ist_uye(a: str, H, O, B, OR, E0, K0, N0, m, D, K) -> dict:
    """İstanbul: 11 üyenin pencere ortalamaları (ham, kayması çıkarılmış, eski motorun ayarlı üyeleri), gerçek ve önceki 20 kışın aynı takvim ±15 gününden üçte bir sınırları."""
    g, b, n = s7.geri() @ bolge_agirligi("istanbul"), B[a], H["A"][a].shape[1]
    X = np.stack([H["A"][a][m][:, :, x - 1:y].mean(2) for x, y in (u.PENCERE[p] for p in PEN)], 1)      # [koşu, pencere, üye, r]
    out = {"ham": (X @ g).astype("f4"), "duzeltilmis": np.zeros(X.shape[:3], "f4"), "eski": np.zeros(X.shape[:3], "f4"), "gercek": np.zeros(X.shape[:2], "f4"), "esik": np.zeros((*X.shape[:2], 2), "f4")}
    j = [s7.PEN.index(p) for p in PEN]
    gun0, yg = E0["gun"], u.yilgun(E0["gun"])
    for w in np.unique(K):
        t, q, Vw = np.nonzero(K == w)[0], O[a]["kat"][int(w)], O[a]["V"][int(w)]
        kay = np.array([q["kayma"][x - 1:y].mean(0) @ g for x, y in (u.PENCERE[p] for p in PEN)])
        out["duzeltilmis"][t] = out["ham"][t] - kay[:, None]
        E = u.beklenen_hata(q, _sonum_kat(O[a], w, n), q["uye"], n) * OR[a][int(w)][:, None]
        c = u.uye_carpani(E, q["S2"], n)[j]                              # [pencere, r]
        sap = ((X[t] - X[t].mean(2, keepdims=True)) @ Vw.T) * c[:, None]
        out["eski"][t] = (b["p"][t][:, j] @ (Vw @ g))[..., None] + sap @ (Vw @ g)
        out["gercek"][t] = b["y"][t][:, j] @ (Vw @ g)
        e = (E0[a] @ g) - u.harmonik(gun0) @ (N0[a][int(w)] @ g)          # hepsi sınanan kışın kendi normaline göre
        for r in t:
            aday = np.nonzero((K0 < w) & (K0 >= w - u.NORMAL_KIS) & (np.abs((yg - u.yilgun(D[r:r + 1])[0] + 183) % 365.25 - 183) <= 15))[0]
            aday = aday[aday + 35 < len(gun0)]
            aday = aday[(gun0[np.minimum(aday + 35, len(gun0) - 1)] - gun0[aday]).astype(int) == 35]
            for i, (x, y) in enumerate(u.PENCERE[p] for p in PEN):
                out["esik"][r, i] = np.quantile(np.mean([e[aday + d] for d in range(x, y + 1)], 0), (1 / 3, 2 / 3))
    return {"D": D.astype(str), "kis": K, "pencere": np.array(PEN)} | out


def _ham_oku(kislar) -> dict:
    with np.load(KIYAS, allow_pickle=False) as z:
        m = np.isin(z["kis"], list(kislar))
        return {"D": z["D"][m].astype("M8[D]"), "kis": z["kis"][m], "pencere": [str(p) for p in z["pencere"]],
                "tahmin": {k: {a: z[f"{k}_{a}"][m] for a in ALAN} for k in MOTOR}, "gercek": {a: z[f"gercek_{a}"][m] for a in ALAN}}


def kiyas_oku(kislar=GELISTIRME) -> dict:
    kilit_denetle(kislar, {"is": "kiyas_oku"})
    return _ham_oku(kislar)


# --- sınama ----------------------------------------------------------------------------------------------

def _esle(D, ref: np.ndarray, eksik: bool) -> tuple[np.ndarray, np.ndarray]:
    """(adayın satırları, başvurunun satırları)"""
    D = np.asarray(D, "M8[D]")
    if len(np.unique(D)) != len(D):
        raise ValueError("aday günleri tekrarlı")
    _, i, j = np.intersect1d(D, ref, return_indices=True)
    if len(j) < len(ref) and not eksik:
        raise ValueError(f"adayda {len(ref) - len(j)} başvuru koşusu yok (ilk {np.setdiff1d(ref, D)[0]}); eksik=True ortak günlerle sınırlar")
    return i, j


def _degerlendir(adaylar: dict, D, pencereler, kislar, bolgeler, tekrar: int, eksik: bool, Q: dict) -> list[dict]:
    i, j = _esle(D, Q["D"], eksik)
    K, Dj, G, out = Q["kis"][j], Q["D"][j], s7.geri(), []
    for ad, alanlar in adaylar.items():
        for a, X in alanlar.items():
            X = np.asarray(X)
            if X.shape[1] != len(pencereler) or X.shape[0] != len(D):
                raise ValueError(f"{ad}/{a}: biçim {X.shape}, beklenen [{len(D)}, {len(pencereler)}, 25, 89] ya da [.., {s7.R}]")
            X = X[i]
            if not np.isfinite(X).all():
                raise ValueError(f"{ad}/{a}: eksik değer var")
            X = kata(X) if X.ndim == 4 else X
            for q, p in enumerate(pencereler):
                r = Q["pencere"].index(p)
                y = Q["gercek"][a][j, r]
                for b in bolgeler:
                    n = b == "istanbul"
                    T = terimler(X[:, q], y, b, G)
                    E = {k: terimler(Q["tahmin"][k][a][j, r], y, b, G) for k in BASVURU[1:]}
                    e = {k: v[:, 0] for k, v in E.items()} | {"klim": T[:, 1]}
                    kf = {int(w): round(100 * float((e["eski"] - T[:, 0])[K == w].sum() / T[K == w, 1].sum()), 2) for w in np.unique(K)}
                    out.append({"aday": ad, "alan": a, "pencere": p, "vade": list(u.PENCERE[p]), "bolge": b, "kis": [int(K.min()), int(K.max())], "kosu": len(K), "etkin_kosu": etkin(Dj, p), "bagimsiz_kosu": bagimsiz(y, Dj, K), "kis_sayisi": len(np.unique(K)),
                                "mse": ucle(T, K, lambda t: 100 * (1 - t[..., 0] / t[..., 1]), tekrar), "acc": ucle(T, K, _acc(n), tekrar, 3),
                                "acc0": ucle(T, K, lambda t: t[..., 2] / np.sqrt(np.maximum(t[..., 3] * t[..., 1], 1e-12)), tekrar, 3),
                                "fark": {k: fark(T[:, 0], e[k], T[:, 1], K, tekrar) for k in BASVURU}, "acc_farki": {k: acc_farki(T, E[k], K, n, tekrar) for k in ("duzeltilmis", "eski")}, "kis_farki": kf,
                                "rms": {k: round(float(np.sqrt(v.mean())), 3) for k, v in ({"aday": T[:, 0]} | e).items()}} | ({"eksik": len(Q["D"]) - len(j)} if len(j) < len(Q["D"]) else {}))
    return out


def degerlendir(adaylar: dict, D, pencereler, kislar=GELISTIRME, bolgeler=BOLGELER, tekrar: int = 2000, eksik: bool = False) -> list[dict]:
    """Aday tahminlerin dört başvuruya göre tabloları; biçim modül başlığında."""
    kilit_denetle(kislar, {"is": "degerlendir", "aday": list(adaylar), "pencere": list(pencereler)})
    return _degerlendir(adaylar, D, pencereler, kislar, bolgeler, tekrar, eksik, _ham_oku(kislar))


def tablo(L: list[dict], bolge: str = "harita") -> str:
    """Okunur özet: aday, alan, pencere; mse, acc, eskiye ve düzeltilmişe göre kazanç."""
    y = lambda v, h=1: f"{v[0]:+.{h}f} [{v[1]:+.{h}f}, {v[2]:+.{h}f}]"
    return "\n".join(f"{q['aday']:14s} {q['alan']:5s} {q['pencere']:4s} {q['kis'][0]}–{q['kis'][1]} n={q['kosu']:3d}  mse {y(q['mse'])}  acc {y(q['acc'], 2)}  −eski {y(q['fark']['eski'], 2)}  −düz {y(q['fark']['duzeltilmis'], 2)}" for q in L if q["bolge"] == bolge)


# üçte bir olasılıkları (İstanbul, 850 hPa)

def _ist_oku(kislar) -> dict:
    with np.load(IST_DOSYA, allow_pickle=False) as z:
        m = np.isin(z["kis"], list(kislar))
        return {"pencere": [str(p) for p in z["pencere"]], "D": z["D"][m].astype("M8[D]")} | {k: z[k][m] for k in ("kis", "ham", "duzeltilmis", "eski", "gercek", "esik")}


def uclu(x: np.ndarray, esik: np.ndarray) -> np.ndarray:
    """[..., üye] ve [..., 2] → [..., 3] üye payları"""
    a, b = (x < esik[..., :1]).mean(-1), (x > esik[..., 1:]).mean(-1)
    return np.stack([a, 1 - a - b, b], -1)


def rps(P: np.ndarray, y: np.ndarray, esik: np.ndarray, uye: int | None = None) -> np.ndarray:
    """Sıralı olasılık puanı [...]. `uye` verilirse az üyenin cezası düşülür (adil RPS): iki tahmin farklı üye sayısındaysa ancak böyle karşılaştırılır."""
    o = np.stack([y < esik[..., 0], y <= esik[..., 1]], -1).astype(float)
    F = np.stack([P[..., 0], P[..., 0] + P[..., 1]], -1)
    return ((F - o) ** 2 - (F * (1 - F) / (uye - 1) if uye else 0)).sum(-1)


def _uclu(Olas: dict, Q: dict, pencereler, uye: dict, tekrar: int, i=slice(None), j=slice(None)) -> list[dict]:
    out, K = [], Q["kis"][j]
    klim = np.full((len(K), 3), 1 / 3)
    for q, p in enumerate(pencereler):
        r = Q["pencere"].index(p)
        y, e = Q["gercek"][j, r], Q["esik"][j, r]
        k0, eski = rps(klim, y, e), rps(uclu(Q["eski"][j, r], e), y, e, Q["eski"].shape[-1])
        for ad, P in Olas.items():
            x = rps(P[i, q], y, e, uye.get(ad))
            out.append({"aday": ad, "alan": "t850", "pencere": p, "vade": list(u.PENCERE[p]), "bolge": "istanbul", "kis": [int(K.min()), int(K.max())], "kosu": len(K), "etkin_kosu": etkin(Q["D"][j], p), "kis_sayisi": len(np.unique(K)),
                        "rpss": ucle(np.stack([x, k0], 1), K, lambda t: 100 * (1 - t[..., 0] / t[..., 1]), tekrar), "eskiye_gore": fark(x, eski, k0, K, tekrar), "adil": ad in uye})
    return out


def uclu_degerlendir(adaylar: dict, D, pencereler, kislar=GELISTIRME, uye: dict | None = None, tekrar: int = 2000, eksik: bool = False) -> list[dict]:
    """{ad: [koşu, pencere, 3]} İstanbul 850 hPa üçte bir olasılıkları. `uye` {ad: üye sayısı}: olasılık ham üye payıysa adil puan. Başvuru: eski motorun ayarlı 11 üyesi (adil), klimatoloji 1/3."""
    kilit_denetle(kislar, {"is": "uclu", "aday": list(adaylar), "pencere": list(pencereler)})
    Q = _ist_oku(kislar)
    return _uclu({k: np.asarray(v) for k, v in adaylar.items()}, Q, pencereler, uye or {}, tekrar, *_esle(D, Q["D"], eksik))


# --- eski motorun geçmiş tablosu ----------------------------------------------------------------------------

ADIM = {"kayma": ("duzeltilmis", "ham"), "sonum": ("sonumlu", "duzeltilmis"), "endeks": ("eski", "sonumlu"), "bilesenli": ("sonumlu", "tek_katsayi"), "ogrenme": ("eski", "duzeltilmis"), "hepsi": ("eski", "ham")}      # katkı = ilki − ikincisi


def sinama() -> dict:
    """Başvuruların birbirine göre tabloları. Yeni aday yoktur; bu yüzden kilitli kışlar da yazılır (7I bu sayıları 2007–2020'nin tümünde görmüştü)."""
    out, uc, cik, G = [], [], [], s7.geri()
    for kislar in (GELISTIRME, KILITLI, TUM):
        Q = _ham_oku(kislar)
        K = Q["kis"]
        for a in ALAN:
            for p in SINAMA:
                r = Q["pencere"].index(p)
                y = Q["gercek"][a][:, r]
                for b in BOLGELER:
                    T = {k: terimler(Q["tahmin"][k][a][:, r], y, b, G) for k in MOTOR}
                    y2 = T["ham"][:, 1]
                    e = {k: v[:, 0] for k, v in T.items()}
                    acc = _acc(b == "istanbul")
                    m = {k: {"mse": ucle(T[k], K, lambda t: 100 * (1 - t[..., 0] / t[..., 1])), "acc": ucle(T[k], K, acc, hane=3), "acc0": ucle(T[k], K, lambda t: t[..., 2] / np.sqrt(t[..., 3] * t[..., 1]), hane=3), "rms": round(float(np.sqrt(e[k].mean())), 3)}
                         for k in ("ham", "duzeltilmis", "tek_katsayi", "sonumlu", "eski", "eski_7i")}
                    kos = {"pencere": p, "vade": list(u.PENCERE[p]), "alan": a, "bolge": b, "kis": [int(K.min()), int(K.max())], "kosu": len(K), "etkin_kosu": etkin(Q["D"], p), "bagimsiz_kosu": bagimsiz(y, Q["D"], K), "kis_sayisi": len(np.unique(K))}
                    out.append(kos | {"klim": {"mse": 0, "rms": round(float(np.sqrt(y2.mean())), 3)}} | m | {"katki": {k: fark(e[x], e[t], y2, K) for k, (x, t) in ADIM.items()}, "acc_farki": acc_farki(T["eski"], T["duzeltilmis"], K, b == "istanbul")})
                    cikar = {"kayma": e["eski_kaymasiz"], "sonum": terimler((Q["tahmin"]["duzeltilmis"][a] + Q["tahmin"]["eski"][a] - Q["tahmin"]["sonumlu"][a])[:, r], y, b, G)[:, 0], "endeks": e["sonumlu"]}
                    cik.append(kos | {"kazanc": {k: fark(e["eski"], x, y2, K) for k, x in cikar.items()}})
        Q = _ist_oku(kislar)
        P = {k: np.stack([uclu(Q[k][:, Q["pencere"].index(p)], Q["esik"][:, Q["pencere"].index(p)]) for p in SINAMA], 1) for k in ("ham", "duzeltilmis", "eski")}
        uc += _uclu(P, Q, SINAMA, dict.fromkeys(P, 11), 2000)
    return {"kiyas": out, "istanbul_uclu": uc, "cikarma": cik, "girdi_kazanci": gecmis_kazanc(cik)}


# --- canlı tahminin ayrışması --------------------------------------------------------------------------------

GUN = {"2026-12-29": "2026-12-29T14:00Z", "2026-12-27": "2026-12-27T12:40Z", "2026-11-26": "2026-11-26T05:41Z"}      # veri kesimleri: yayımlanan haritalarınkiler
TAKVIM = {"2026-12-29": ("s17", "s24"), "2026-12-27": ("s19", "s26"), "2026-11-26": ("s12", "s19", "s26")}      # 15–21 ve 22–28 Ocak; kasım koşusunda 8–14, 15–21, 22–28 Aralık
UZUN = ("h3", "h4", "h5", "s17", "s24")
KISA = ("g3", "g7", "g10", "g15", "o11")


def gun_ayari(gun: str) -> tuple[str, tuple[str, ...]]:
    """(veri kesimi, 11. günden sonra başlayan takvim haftaları). Günün kaydı yoksa araştırma günlerinin sabitleri."""
    G = gn.oku(gun)
    return (G.kesim, tuple(f"s{k}" for k in range(11, 30) if (G.d + timedelta(days=k)).day in (1, 8, 15, 22))) if G else (GUN[gun], TAKVIM[gun])


KESIT = (0, 3, 8, 15, 25, 40)
BIC = (len(f.LA), len(f.LO))


class Canli:
    """Bir günün girdileri; `ufuk7i.Ogrenilen.birlestir` ile aynı hesap, adım adım."""

    def __init__(self, gun: str):
        from araclar import ufuk7i as au
        self.gun, self.L = gun, u.yukle()
        self.H = au.Hazne(gun, self.L, gun_ayari(gun)[0])
        self.p, _ = au.durum(gun, self.L)
        g = np.arange(35)
        self.ham = {}
        for a in ALAN:                                                    # kayma, koşunun kendi vadesine göre geri eklenir
            k, X = self.L.V[f"kayma_{a}"].reshape(35, *BIC).astype("f4"), self.H.X[a].copy()
            for m, b in enumerate(self.H.bilgi):
                if b["kaynak"] == "gefs":
                    n = 35 - b["gecikme"]
                    X[m, :n] += k[g[:n] + b["gecikme"]]
            self.ham[a] = X

    def hesap(self, ad: str, a: str, eksi: tuple = (), kaymasiz: bool = False, sonumsuz: bool = False, durumsuz: bool = False, p: dict | None = None, L=None) -> dict | None:
        """`Hazne.tahmin`in bir alanı; `eksi` ("gefs0".."gefs3", "ifs", "aifs") çıkarılan girdiler."""
        H, L = self.H, L or self.L
        P = s.pencere(self.ham[a] if kaymasiz else H.X[a], ad)
        g0 = min((g for g in range(4) if f"gefs{g}" not in eksi and np.isfinite(P[31 * g, 0, 0])), default=0)
        dyn, ag = {}, {}
        for k, q in H.dilim.items():
            if k in eksi:
                continue
            dyn[k] = P[q]
            if k == "gefs":
                ag[k] = np.array([0.0 if f"gefs{g}" in eksi else L.gecikme_agirligi(ad, max(g - g0, 0)) for g in H.g[q]])
        if sonumsuz:
            L = _sonumsuz(L)
        return L.birlestir(a, ad, dyn, durum=None if durumsuz else (p or self.p), agirlik=ag)

    def iklim(self, a: str, ad: str) -> np.ndarray:
        return self.H.pen(self.H.fk[a], ad)

    def ayristir(self, ad: str, a: str) -> dict:
        """Haritanın parçaları [25, 89], toplamları gösterilen sapmadır: "ham" + "kayma" + "sonum" + "endeks" + "iklim" = "harita". Ayrıca katsayılar."""
        R = self.hesap(ad, a)
        N = {k: 1 / (w[w > 0] ** 2).sum() * w.sum() ** 2 for k, w in R["agirlik"].items()}
        P, Q = s.pencere(self.H.X[a], ad), s.pencere(self.ham[a], ad)
        T = {k: sum(np.tensordot(w[w > 0], x[self.H.dilim[k]][w > 0], 1) for k, w in R["agirlik"].items()) for k, x in (("duz", P), ("ham", Q))}
        n = N["gefs"] if "gefs" in N else max(N.values())
        A = self.L.katsayi(ALAN.index(a), u._pen[ad], n, True)
        en = self.L.dogrusal(self.p, a, ad, n)
        x = {"ham": T["ham"], "kayma": T["duz"] - T["ham"], "sonum": R["orta"] - en - T["duz"], "endeks": en, "iklim": self.iklim(a, ad)}
        return {"parca": x, "harita": R["orta"] + self.iklim(a, ad), "duz": T["duz"], "orta": R["orta"], "model": R["orta"] - en, "A": A, "N": N, "R": R}

    def sonum_katsayisi(self, ad: str, a: str, N: float) -> np.ndarray:
        """[41] GEFS bileşenlerinin sönümü (son eleman: 40 bileşenin dışında kalan ayrıntı)."""
        V, i = self.L.V, u._pen[ad]
        q = {k: V[f"{k}_gefs_{a}"][i].astype(float) for k in ("C", "V", "S2")}
        return u.sonum(q["C"], q["V"], q["S2"], int(V[f"uye_gefs_{a}"]), N, float(V[f"ceza_gefs_{a}"][i]))


def _sonumsuz(L):
    """Normale çekme ve ölçek katsayısı kapalı motor: sönüm 1, model katsayısı 1; durum katkısı ve kurum payları (toplamı 1'e bölünmüş) kalır."""
    V = dict(L.V)
    for k in list(V):
        if k[:2] == "C_":
            V[k] = np.full_like(V[k], 1e9)
    V["katsayi"], V["katsayi_model"] = V["katsayi"].copy(), np.ones_like(V["katsayi_model"])
    V["katsayi"][..., 0] = 1
    V["kaynak_pay"] = V["kaynak_pay"] / V["kaynak_pay"].sum(-1, keepdims=True)
    M = object.__new__(u.Ogrenilen)
    M.__dict__.update(L.__dict__)
    M.V = V
    return M


def rms(x: np.ndarray, bolge: str = "harita") -> float:
    return float(np.sqrt((bolge_agirligi(bolge) * x.ravel() ** 2).sum()))


def ic(x, y, bolge: str = "harita") -> float:
    return float((bolge_agirligi(bolge) * x.ravel() * y.ravel()).sum())


yv = lambda x, h=2: round(float(x), h) + 0.0


def ayrisma_kaydi(C: Canli, ad: str, a: str) -> list[dict]:
    """Üç yer için satırlar: İstanbul (nokta), Avrupa–Türkiye ve harita (bölge ortalaması ve her adımın bölge rms'i). Toplam bire birdir; yuvarlama artığı en büyük parçaya yazılmaz, ayrıca verilir."""
    x = C.ayristir(ad, a)
    A = {"ham": "Ham GEFS" if not (set(x["N"]) - {"gefs"}) else "Ham modeller", "kayma": "Yanlılık düzeltmesi", "sonum": "Normale çekme", "endeks": "NAO", "iklim": "2004–2023 kışları ile 1991–2020 farkı"}
    out = []
    for b, yer in (("istanbul", "İstanbul"), ("avrupa", "Avrupa–Türkiye ortalaması"), ("harita", "Harita ortalaması")):
        w = bolge_agirligi(b)
        v = {k: float(w @ q.ravel()) for k, q in x["parca"].items()}
        o = {"pencere": ad, "vade": list(u.PENCERE[ad]), "alan": a, "birim": BIRIM[a], "yer": yer, "bolge": b, "satir": [{"kimlik": k, "ad": A[k], "deger": yv(q, 3)} for k, q in v.items()], "toplam": yv(w @ x["harita"].ravel(), 3)}
        if abs(sum(v.values()) - o["toplam"]) > 1e-3:
            raise ValueError("ayrışma toplanmıyor")
        if b != "istanbul":
            t = ic(x["harita"], x["harita"], b)
            for q in o["satir"]:
                z = x["parca"][q["kimlik"]]
                q["rms"], q["haritadaki_pay"] = yv(rms(z, b), 3), yv(ic(z, x["harita"], b) / t, 3)      # paylar toplamı 1: parçanın son haritaya izdüşümü
            o["rms"] = yv(rms(x["harita"], b), 3)
        out.append(o)
    return out


tr = lambda x, h=2: f"{x:.{h}f}".replace(".", ",")


def adimlar(o: dict) -> list[str]:
    """`agirlik_kaydi`nin sayılarından, ekranda gösterilecek sıralı açıklama."""
    a, b = o["vade"]
    say = lambda k: {q["gecikme_gun"]: q for q in o["gefs_kosulari"]}[k]
    gir = [q for q in o["gefs_kosulari"] if q["giren_uye"]]
    gun = lambda q: f"{int(q['kosu'][8:10])} {('Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık')[int(q['kosu'][5:7]) - 1]}"
    z, t = o["alan"]["z500"], o["alan"]["t850"]
    L = []
    if o["ecmwf"]:
        L.append(f"Dönem {a}–{b}. günlerdir. ECMWF IFS ve AIFS en çok {max(q['son_gun'] for q in o['ecmwf'].values())}. güne ulaşır; bu döneme hiç üyesi girmez.")
    if not say(0)["giren_uye"]:
        L.append(f"Kesim anında {gun(say(0))} GEFS koşusu {say(0)['son_gun']}. güne kadar yayımlanmıştı; o da giremez." if say(0)["son_gun"] else f"{gun(say(0))} GEFS koşusu kesim anında yoktu.")
    L.append(f"Geriye {', '.join(gun(q) for q in gir)} GEFS koşularının {sum(q['giren_uye'] for q in gir)} üyesi kalır. Üye başına ağırlıkları {', '.join(tr(q['uye_basina_goreli_agirlik']) for q in gir)}; toplam payları {', '.join('%' + tr(100 * q['toplam_pay'], 0) for q in gir)}. Etkin üye sayısı {tr(t['etkin_uye'], 0)}.")
    if t["nao_katsayisi"] > 0:
        L.append(f"Öğrenilen tek ek girdi NAO'dur ve yalnız 850 hPa sıcaklığına girer. Haritadaki genliği {tr(t['pay_rms']['nao'], 3)} °C, modelinki {tr(t['pay_rms']['model'], 3)} °C; payı {tr(t['pay_rms']['nao'], 3)} / ({tr(t['pay_rms']['nao'], 3)} + {tr(t['pay_rms']['model'], 3)}) = {tr(t['pay'].get('durum:nao', 0), 3)}.")
    L.append(f"Üç alanın GEFS payı ortalanır: {o['hesap']}. Ekrandaki sayı budur.")
    L.append(f"Bu, ham GEFS'in haritada kalan oranı değildir. Öğrenilen katsayılar uygulanınca sapmanın genliği, yanlılığı düzeltilmiş GEFS'e göre 500 hPa'da %{tr(100 * z['kalan_genlik'], 0)}, 850 hPa sıcaklığında %{tr(100 * t['kalan_genlik'], 0)}, yer basıncında %{tr(100 * o['alan']['msl']['kalan_genlik'], 0)} olur.")
    return L


def agirlik_kaydi(C: Canli, ad: str) -> dict:
    """%98'in hesabı: alan alan katsayılar, üye ağırlıkları, sönüm, payın formülü."""
    from araclar import ufuk7i as au
    H, L = C.H, C.L
    R = H.tahmin(ad, C.p)
    pay = H.durum_payi(ad, C.p, R)
    i, K = u._pen[ad], u.HEDEF
    kosu = []
    for g in range(4):
        q = slice(31 * g, 31 * g + 31)
        v = np.isfinite(s.pencere(H.X["z500"][q], ad)[:, 0, 0]).sum()
        kosu.append({"kosu": H.kosu[g]["kosu"], "gecikme_gun": g, "son_gun": H.kosu[g]["son_gun"], "giren_uye": int(v), "uye_basina_goreli_agirlik": yv(R["wa"]["z500"][q].max() / max(R["wa"]["z500"][:124].max(), 1e-12), 3), "toplam_pay": yv(R["wa"]["z500"][q].sum(), 3)})
    out = {"pencere": ad, "vade": list(u.PENCERE[ad]), "gefs_kosulari": kosu, "ecmwf": {k: {"son_gun": next(q["son_gun"] for q in H.kosu if q["kaynak"] == k), "gereken_ilk_gun": u.PENCERE[ad][0], "giren_uye": int((R["wa"]["z500"][H.dilim[k]] > 0).sum())} for k in ("ifs", "aifs") if k in H.dilim},
           "alan": {}, "gosterilen": au.kaynak_satir(pay)}
    for a in ALAN:
        x = C.ayristir(ad, a)
        N = x["N"].get("gefs", 0)
        k = C.sonum_katsayisi(ad, a, N)
        c, kalan = L._bilesen(a, x["duz"])                                # yalnız GEFS'li pencerede anlamlı
        phi = L.V[f"phi_{a}"]
        v2 = np.r_[c ** 2 * ((phi ** 2) @ bolge_agirligi("harita")), rms(kalan) ** 2]      # bileşenin haritadaki kareli payı (bileşenler ağırlıklı alanda diktir)
        s2 = k * x["A"][0]
        dil = []
        for p, q in [*zip(KESIT[:-1], KESIT[1:]), (K, K + 1)]:
            t = v2[p:q].sum()
            dil.append({"bilesen": f"{p + 1}–{q}" if p < K else "kalan ayrıntı", "katsayi": yv((v2[p:q] * s2[p:q]).sum() / t, 3), "ham_varyans_payi": yv(t / v2.sum(), 3), "kalan_varyans": yv((v2[p:q] * s2[p:q] ** 2).sum() / t, 3)})
        nao, top = x["parca"]["endeks"], x["model"]
        wi = bolge_agirligi("istanbul")
        onc = np.r_[c * (phi @ wi), wi @ kalan]
        sir = np.argsort(-np.abs(onc[:K]))[:6]
        ist = [{"bilesen": int(j) + 1, "once": yv(onc[j], 3), "katsayi": yv(s2[j], 3), "sonra": yv(onc[j] * s2[j], 3)} for j in sir]
        ob = np.setdiff1d(np.arange(K), sir)
        ist += [{"bilesen": "öbür 34", "once": yv(onc[ob].sum(), 3), "sonra": yv((onc[ob] * s2[ob]).sum(), 3)}, {"bilesen": "kalan ayrıntı", "once": yv(onc[K], 3), "katsayi": yv(s2[K], 3), "sonra": yv(onc[K] * s2[K], 3)},
                {"bilesen": "toplam", "once": yv(onc.sum(), 3), "sonra": yv((onc * s2).sum(), 3)}]
        if set(x["N"]) == {"gefs"} and abs((onc * s2).sum() - wi @ top.ravel()) > 2e-3 * max(1, abs(onc).sum()):
            raise ValueError(f"{ad}/{a}: formül motorla tutmuyor")
        rk = (s.rms(nao), s.rms(top))
        ks = C.sonum_katsayisi(ad, a, 1e9)
        o = {"etkin_uye": yv(N, 1), "ogrenme_uyesi": int(L.V[f"uye_gefs_{a}"]), "model_katsayisi": yv(x["A"][0], 4), "nao_katsayisi": yv(x["A"][1], 4), "ceza": yv(L.V[f"ceza_gefs_{a}"][i], 2),
             "ilk_bes_bilesen": [{"C": yv(L.V[f"C_gefs_{a}"][i, j], 4), "V": yv(L.V[f"V_gefs_{a}"][i, j], 4), "S2": yv(L.V[f"S2_gefs_{a}"][i, j], 4), "sonum": yv(k[j], 3)} for j in range(5)], "dilim": dil, "istanbul_bilesen": ist, "kalan_sonum": yv(k[K], 3),
             "duzeltilmis_rms": yv(rms(x["duz"]), 3), "ham_rms": yv(rms(x["parca"]["ham"]), 3), "sonumlu_rms": yv(rms(x["model"]), 3), "endeks_rms": yv(rms(nao), 3), "harita_rms": yv(rms(x["harita"]), 3),
             "kalan_genlik": yv(rms(x["model"]) / rms(x["duz"]), 3), "kalan_varyans": yv((rms(x["model"]) / rms(x["duz"])) ** 2, 3), "izdusum": yv(ic(x["model"], x["duz"]) / ic(x["duz"], x["duz"]), 3),
             "ham_genlikten_kalan": yv(rms(x["model"]) / rms(x["parca"]["ham"]), 3), "ham_varyanstan_kalan": yv((rms(x["model"]) / rms(x["parca"]["ham"])) ** 2, 3), "izdusum_ham": yv(ic(x["model"], x["parca"]["ham"]) / ic(x["parca"]["ham"], x["parca"]["ham"]), 3),
             "sonsuz_uyeyle_kalan_genlik": yv(np.sqrt((v2 * (ks * x["A"][0]) ** 2).sum() / v2.sum()), 3),
             "pay_rms": {"nao": yv(rk[0], 4), "model": yv(rk[1], 4)}, "pay": {q: yv(z, 4) for q, z in pay[a].items()}}
        out["alan"][a] = o
    r = {a: out["alan"][a]["pay"].get("durum:nao", 0) for a in ALAN}
    ort = np.mean([pay[a].get("gefs", 0) for a in ALAN])
    out["gefs_pay"] = yv(ort, 4)
    yok = [k for k in ("ifs", "aifs") if k in H.dilim and not (R["wa"]["z500"][H.dilim[k]] > 0).any()]
    if len(yok) == sum(k in H.dilim for k in ("ifs", "aifs")):
        out["hesap"] = f"({' + '.join(tr(1 - v, 3) for v in r.values())}) / 3 = {tr(ort, 3)}"
        out["adim"] = adimlar(out)
    else:                                                                 # döneme ECMWF üyeleri de giriyor
        out["adim"] = [f"Dönem {out['vade'][0]}–{out['vade'][1]}. günlerdir; ECMWF üyelerinin bir bölümü bu döneme ulaşır.", "Üç alanın ortalama payları: " + ", ".join(f"{q['ad']} %{tr(100 * q['agirlik'], 0)}" for q in out["gosterilen"]) + "."]
    return out


def girdi_kaydi(C: Canli, pencereler) -> list[dict]:
    """Her girdi tek tek çıkarılır, tahmin yeniden kurulur: haritanın değişimi (rms; İstanbul'da işaretli fark: girdisiz − bütün). None: o girdisiz tahmin kurulamıyor."""
    H, L = C.H, C.L
    dilim = [str(b) for b in L.bloklar]
    ben = object.__new__(u.Ogrenilen)
    ben.__dict__.update(L.__dict__)
    ben.V = {k: (np.zeros_like(v) if k.startswith("ben_") and v.dtype.kind in "fi" else v) for k, v in L.V.items()}
    D = [(f"gefs{g}", f"GEFS {H.kosu[g]['kosu'][:10]} koşusu", {"eksi": (f"gefs{g}",)}) for g in range(4)]
    D += [("gecikmeli", "GEFS'in önceki koşuları (en yeni yetişen dışında)", None), ("ifs", "ECMWF IFS", {"eksi": ("ifs",)}), ("aifs", "ECMWF AIFS", {"eksi": ("aifs",)}), ("ecmwf", "ECMWF IFS ve AIFS birlikte", {"eksi": ("ifs", "aifs")}), ("gefs", "GEFS'in bütünü", {"eksi": ("gefs",)}),
          ("kayma", "Yanlılık düzeltmesi", {"kaymasiz": True}), ("sonum", "Normale çekme", {"sonumsuz": True}), ("nao", "NAO", {"durumsuz": True})]
    D += [(b, s7.AD[b], {"p": C.p | {b: None}}) for b in dilim if b != "nao"]
    D += [("benzerler", "Geçmiş benzerler", {"L": ben})]
    out, tam = [], {(ad, a): C.hesap(ad, a)["orta"] for ad in pencereler for a in ALAN}
    for k, isim, ayar in D:
        q = {"kimlik": k, "ad": isim, "harita_degisimi": {}}
        for ad in pencereler:
            if k == "gecikmeli":
                g0 = min((g for g in range(4) if np.isfinite(s.pencere(H.X["z500"][31 * g:31 * g + 1], ad)[0, 0, 0])), default=0)
                ay = {"eksi": tuple(f"gefs{g}" for g in range(4) if g != g0)}
            else:
                ay = ayar
            for a in ALAN:
                R = C.hesap(ad, a, **ay)
                d = None if R is None else R["orta"] - tam[ad, a]
                q["harita_degisimi"].setdefault(ad, {})[a] = None if d is None else {"harita": yv(rms(d), 3), "avrupa": yv(rms(d, "avrupa"), 3), "istanbul": yv(f.nokta(d, *f.IST), 3), "oran": yv(rms(d) / rms(tam[ad, a]), 3)}
        out.append(q)
    fk = {"kimlik": "iklim", "ad": "2004–2023 kışları ile 1991–2020 farkı (gösterim)", "harita_degisimi": {ad: {a: {"harita": yv(rms(z := -C.iklim(a, ad)), 3), "avrupa": yv(rms(z, "avrupa"), 3), "istanbul": yv(f.nokta(z, *f.IST), 3), "oran": yv(rms(z) / rms(tam[ad, a]), 3)} for a in ALAN} for ad in pencereler}}
    yok = [{"kimlik": k, "ad": n, "harita_degisimi": {}, "yapisal": True, "not": t} for k, n, t in (("ec46", "ECMWF 46 günlük tahmin", "Yalnız yayımlanan haritayla bağıntısı yazılır; hesaba girmez."), ("gefs_u250", "GEFS 250 hPa rüzgârı", "İner, tahmin hesabında okunmaz."), ("gefs_yagis", "GEFS yağışı", "Yalnız yağış haritasına girer; basınç ve sıcaklığı değiştirmez."), ("dil", "Dil modeli", "Sayısal alanlara girmez."))]
    for q in out + [fk]:
        q["kullaniliyor"] = any(v is None or v["harita"] > 0 for r in q["harita_degisimi"].values() for v in r.values())
        if q["kimlik"] in dilim and q["kimlik"] != "nao":
            q["not"] = "Yalnız geçmiş benzerlerin seçiminde kullanılır; haritayı değiştirmez."
        if q["kimlik"] == "benzerler":
            q["not"] = "Ayrı gösterilir; ortalamaya girmez."
    for q in out:                                                         # her pencerede her alanda tam sıfır: {} yazılır
        q["harita_degisimi"] = q["harita_degisimi"] if q["kullaniliyor"] else {}
    return out + [fk] + [q | {"kullaniliyor": False} for q in yok]


def gecmis_kazanc(cik: list[dict]) -> dict:
    """{girdi: {"kaynak", "kazanc": {kışlar: {pencere: {alan: [v, %5, %95]}}}}} Girdinin bütün motora geçmişte kattığı hata azalması, %. Kayma, sönüm ve NAO burada yeniden ölçülmüştür; öbürleri 7I'nın ölçümüdür (kendi pencereleri dışında yazılmaz)."""
    P, out = json.loads(u.PUAN.read_text(encoding="utf-8")), {}
    y = lambda v: [round(100 * x, 2) + 0.0 for x in v]
    for k, ad in (("kayma", "kayma"), ("sonum", "sonum"), ("endeks", "nao")):
        o = out[ad] = {"kaynak": "GEFS yeniden tahminleri: bütün motor eksi yalnız bu adımı çıkarılmış motor, harita bölgesi", "kazanc": {}}
        for q in cik:
            if q["bolge"] == "harita":
                o["kazanc"].setdefault(f"{q['kis'][0]}–{q['kis'][1]}", {}).setdefault(q["pencere"], {})[q["alan"]] = q["kazanc"][k]
    kis = f"{P['kis'][0]}–{P['kis'][1]}"
    for b, v in P["ekleme"]["gefsr"].items():
        if b in s7.BLOK and b != "nao" or b == "benzerler":
            out[b] = {"kaynak": "7I: GEFS yeniden tahminlerinde sönümlü modelin üstüne tek başına eklenince", "kazanc": {kis: {p: {a: y(x) for a, x in v[p].items()} for p in ("h3", "h4", "h5")}}}
    out["gecikmeli"] = {"kaynak": f"7I: GEFS'te ölçülemedi (koşular haftalık). ECMWF yeniden tahmininde 3–4 gün eski koşunun eklenmesi, {P['gecikme']['z500']['h3']['n']} koşu", "kazanc": {"ECMWF": {p: {a: y(P["gecikme"][a][p]["kazanc"]) for a in P["gecikme"]} for p in ("o11", "h3", "s22", "s24")}}}
    out["ecmwf"] = {"kaynak": f"7I: aynı gün başlayan GEFS ve ECMWF yeniden tahminleri ({P['cift']['z500']['n']} koşu); ECMWF'nin GEFS'e eklenmesi. AIFS'in geçmiş tahmini yok, ayrı ölçülemedi", "kazanc": {"çift": {p: {a: y(v["kazanc"][p]["gefse_gore"]) for a, v in P["cift"].items()} for p in ("g3", "g7", "g10", "o11")}}}
    return out


FORMUL = {"harita": "harita = A0·Σₖ sₖ·cₖ·φₖ + A0·s_kalan·kalan + A1·NAO deseni + (2004–2023 kışları normali − 1991–2020 normali); cₖ: kayması çıkarılmış GEFS üyelerinin ağırlıklı ortalamasının k. bileşeni",
          "sonum": "sₖ = Cₖ / [(Vₖ − S2ₖ/n + S2ₖ/N)·(1 + ceza)], 0 ile 1 arasında; Cₖ: geçmişte tahmin ile gerçeğin eş değişintisi, Vₖ: tahminin değişintisi, S2ₖ: üye yayılımı, n = 11 geçmiş üye, N etkin üye",
          "etkin_uye": "N = (Σw)² / Σw²; w: gecikmeye göre üye ağırlığı",
          "pay": "alan payı: GEFS = 1 − rms(NAO parçası) / [rms(NAO parçası) + rms(sönümlü GEFS)]; gösterilen sayı üç alanın düz ortalaması",
          "anlam": "Pay, tahmine giren kaynakların bölüşümüdür. Ham GEFS'in haritada kalan oranı değildir: o oranı normale çekme katsayıları belirler."}


def gunluk_dosya(gun: str) -> Path:
    return OZ / f"denetim_{gun}.json"


def canli_oku(gun: str) -> dict:
    """Günün `canli` kaydı: günün kendi dosyası, yoksa araştırma günlerinin depodaki kaydı."""
    h = gunluk_dosya(gun)
    return json.loads(h.read_text(encoding="utf-8")) if h.exists() else json.loads(CIKTI.read_text(encoding="utf-8"))["canli"][gun]


def canli(*gunler: str) -> dict:
    out = {}
    for g in gunler or GUN:
        t, C, (kesim, takvim) = time.time(), Canli(g), gun_ayari(g)
        P = tuple(dict.fromkeys((*(UZUN if g in GUN else UZUN[:3]), *takvim)))
        out[g] = {"kesim": kesim, "agirlik": {p: agirlik_kaydi(C, p) for p in P}, "ayrisma": [q for p in P for a in ALAN for q in ayrisma_kaydi(C, p, a)], "girdi": girdi_kaydi(C, (*KISA, *P))}
        print(g, f"{time.time() - t:.0f} sn", flush=True)
    return out


# --- dosya -----------------------------------------------------------------------------------------------

def yaz(**X) -> dict:
    J = json.loads(CIKTI.read_text(encoding="utf-8")) if CIKTI.exists() else {"sema": 1}
    if "canli" in X:
        X["canli"] = J.get("canli", {}) | X["canli"]
    J |= X | {"formul": FORMUL, "tanim": {"mse": "Klimatolojiye göre kareli hata azalması, yüzde; klimatoloji önceki 20 kışın normalidir", "acc": "Merkezli bağıntı", "katki": "Kazanç, klimatoloji hatasının yüzdesi: kayma = düzeltilmiş − ham, sonum = normale çekme, endeks = NAO, ogrenme = eski motor − düzeltilmiş GEFS, bilesenli = bileşen bileşen sönümün tek katsayılı sönüme üstünlüğü", "acc_farki": "Bağıntı farkı: eski motor − düzeltilmiş GEFS", "aralik": "[değer, %5, %95], kışlar yeniden örneklenerek",
                                         "etkin_kosu": "Penceresi örtüşmeyen koşu", "bagimsiz_kosu": "Ardışık haftaların benzerliğine göre düzeltilmiş koşu sayısı", "bolge": {k: [list(x) for x in v] for k, v in BOLGE.items()} | {"istanbul": list(f.IST)}, "gelistirme": [2007, 2013], "kilitli": [2014, 2020],
                                         "sinir": "7I'nın NAO kararı ve ceza ayarı 2007–2020'nin tümüne bakılarak verilmişti: eski motorun bu kışlardaki sayıları bağımsız sınama değildir. Geçmiş tahminler tek koşunun 11 üyesidir; canlıda birkaç koşunun 31'er üyesi vardır."}}
    CIKTI.write_text(json.dumps(J, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(CIKTI, f"{CIKTI.stat().st_size / 1e3:.0f} KB")
    return J


def ozet() -> None:
    J = json.loads(CIKTI.read_text(encoding="utf-8"))
    y = lambda v, h=1: f"{v[0]:+.{h}f} [{v[1]:+.{h}f},{v[2]:+.{h}f}]"
    for q in J.get("kiyas", []):
        print(f"{q['bolge']:8s} {q['kis'][0]}–{q['kis'][1]} {q['alan']:5s} {q['pencere']:4s} n={q['kosu']} ({q['bagimsiz_kosu']})", *(f"{k[:3]} {y(q[k]['mse'])} r{q[k]['acc'][0]:.2f}" for k in ("ham", "duzeltilmis", "eski")), "| katkı", *(f"{k} {y(v, 2)}" for k, v in q["katki"].items()))
    for q in J.get("istanbul_uclu", []):
        print("üçte bir", q["kis"], q["pencere"], q["aday"], y(q["rpss"]))
    for g, c in J.get("canli", {}).items():
        for p, w in c["agirlik"].items():
            print(g, p, w["gefs_pay"], w["hesap"])
        for q in c["ayrisma"]:
            print(g, q["pencere"], q["alan"], q["yer"], *(f"{x['kimlik']} {x['deger']:+.2f}" for x in q["satir"]), "=", q["toplam"])


if __name__ == "__main__":
    is_, ek = sys.argv[1], sys.argv[2:]
    if is_ == "kiyas":
        kiyas_kur()
    elif is_ == "sinama":
        yaz(**sinama())
    elif is_ == "canli":
        C = canli(*ek)
        for g in [g for g in C if gn.oku(g)]:                             # günün kendi dosyası; depodaki tablolar değişmez
            gunluk_dosya(g).write_text(json.dumps(C.pop(g), ensure_ascii=False, allow_nan=False), encoding="utf-8")
        if C:
            yaz(canli=C)
    else:
        ozet()
