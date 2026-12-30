"""7K erken sistem takibinin geçmiş sınaması ve canlı koşuların sırayla yeniden yaşatılması. Ağ yok; girdi `.cache/7k/olay_*.npz` (`araclar/olay7k.py`), kurallar `havadrm/analysis/erken7k.py`.

  python -m araclar.sinama7k mevcut            7J motorunun haftalık en iyi tahmini, bölge ortalaması → .cache/7k/mevcut_<arşiv>.npz (2 dk)
  python -m araclar.sinama7k gelistir          2001–2013'te bütün denemeler → gelistirme_7k.json
  python -m araclar.sinama7k kilitle           ayar, eşikler ve kod özeti dondurulur → kilit.json (varsa yazmaz, kodu karşılaştırır)
  python -m araclar.sinama7k kilitli           2014–2020, bir kez → kilitli_sinama7k.json (ikinci kez koşmaz)
  python -m araclar.sinama7k ek                kilitten sonra: sıradan oynaklık, aday kuralının geçmişi, 2021–2023 bağımsız denetim, üye sayısı → ek_sinama7k.json
  python -m araclar.sinama7k kirilim           kilitten sonra: aday geçmişinin uzaklığa, kışlara ve haftalık tahmine göre dökümü, kapsam dışı sistemler → kirilim_sinama7k.json
  python -m araclar.sinama7k canli [DEFTER]    23–26 Kasım ve 24–29 Aralık 2026 → .cache/7k/defter.jsonl (yalnız eklenir), aday_<GÜN>.json
                                               tek sabah için `gun_ekle`; durumu dosyada değil çağırandadır (`havadrm.sabah35.takip`)
  python -m araclar.sinama7k yaz               havadrm/analysis/erken7k.json ve havadrm/data/erken7k.npz

YÖNTEMLER (`yontemler`): m1 haftalık en iyi tahmin, m2 haftası soğuk üye payı, m3 dönemde soğuk günü olan üye payı; yeni: yalin olay payı, karma, secilen (geliştirmede en iyi: m1 + başlangıçta blokaj).
"dilim" sayıları: her yöntem kış başına `erken7k.KISB` işaret verir. Sayım tanımları `erken7k` başlığındadır.
"""
from __future__ import annotations

import base64
import json
import sys
import zlib
from pathlib import Path

import numpy as np

from araclar import olay7k as ao
from havadrm.analysis import erken7k as e, olay7k as o, ufuk7i as u

KOK = Path(".cache/7k")
KILIT = KOK / "kilit.json"
GEL, KIL = tuple(range(2001, 2014)), tuple(range(2014, 2021))
EK = (2021, 2022, 2023)
KISLAR = {"gefsr": (tuple(range(2007, 2014)), KIL), "ecr": (tuple(range(2007, 2014)), tuple(range(2014, 2020)))}      # eski motorun tahmini 2007'de başlar: eşli geliştirme kıyası 2007–2013
N = 36
SOGUK7J = -4.3                                                           # 7J'nin soğuk günü (`senaryo7j.SOGUK`), °C
J = {c: i for i, c in enumerate(o.SINIF)}


class Kilitli(RuntimeError):
    """Kilitli kışlar donmuş ayar olmadan istendi."""


def kilit_denetle(kislar) -> None:
    if any(w > GEL[-1] for w in kislar) and not KILIT.exists():
        raise Kilitli("2014 ve sonrası: önce ayar dondurulup .cache/7k/kilit.json yazılmalı")


def nan(x: np.ndarray, eksik: int = -32768, bol: float = 100) -> np.ndarray:
    return np.where(x == eksik, np.nan, x / np.float32(bol)).astype("f4")


def ort(x: np.ndarray, m: int = 1) -> np.ndarray:
    n = np.isfinite(x).sum(m)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, np.nansum(x, m) / n, np.nan)


def kay(P: np.ndarray, g: int) -> np.ndarray:
    """[koşu, 36] g gün ileri vadedeki değer, bugünkü hedef sırasına çekilmiş."""
    q = np.full_like(P, np.nan)
    if g < P.shape[1]:
        q[:, :P.shape[1] - g] = P[:, g:]
    return q


class Arsiv:
    """Bir tahmin arşivinin yalnız istenen kışları. uye: üye sıraları (yoksa hepsi)."""

    def __init__(self, ad: str, kislar, uye=None):
        kilit_denetle(kislar)
        with np.load(KOK / f"olay_{ad}.npz") as z:
            m = np.isin(z["kis"], list(kislar))
            i = np.flatnonzero(m)[np.argsort(z["kosu"][m])]
            self.D, self.K = z["kosu"][i].astype("M8[D]"), z["kis"][i].astype(int)
            s = slice(None) if uye is None else np.asarray(uye)
            self.X = {k: z[k][i][:, s] for k in ("p_soguk", "p_hafta", "sapma", "pencere", "bayrak")}
            self.ol = z["olagan"][i]
        self.ad, self.U = ad, self.X["pencere"].shape[1]
        h = KOK / f"mevcut_{ad}.npz"
        self.M = None
        if h.exists():
            with np.load(h) as z:
                j = {d: k for k, d in enumerate(z["kosu"].astype("M8[D]"))}
                self.M = {k: np.stack([z[k][j[d]] if d in j else np.full(z[k].shape[1:], np.nan, "f4") for d in self.D]) for k in ("eski", "yeni")}      # [koşu, s8..s29, bölge]

    def kapsam(self, dilim) -> dict[int, set]:
        a, b = dilim
        g = self.gor()
        return {int(w): {int(x) for i in np.flatnonzero(self.K == w) for v in range(a, b + 1) if g[i, v] for x in [(self.D[i] + v * e.G1).astype(int)]} for w in np.unique(self.K)}

    def gor(self) -> np.ndarray:
        """[koşu, 36] hedef penceresi görülebiliyor mu"""
        return (self.X["pencere"][:, :, :, 3, J["asil"]] >= 0).any(1)

    def pay(self, c: str, b: int) -> np.ndarray:
        """[koşu, 36] olayı o hedef penceresinde başlayan üye oranı (0–1)."""
        x = self.X["pencere"][:, :, :, b, J[c]]
        return ort(np.where(x < 0, np.nan, x))

    def say(self, c: str, b: int) -> np.ndarray:
        x = self.X["pencere"][:, :, :, b, J[c]]
        return np.where((x >= 0).any(1), (x == 1).sum(1), -1)

    def olagan(self, c: str, b: int) -> np.ndarray:
        return self.ol[:, :, b, J[c]] / 100

    def m1(self, b: int, hangi: str) -> np.ndarray:
        """[koşu, 36]: s. gün başlayan haftanın en iyi tahmini, işareti ters (soğuk artı)."""
        q = np.full((len(self.D), N), np.nan)
        q[:, 8:30] = -self.M[hangi][:, :, b]
        return q

    def m2(self, b: int) -> np.ndarray:
        p = nan(self.X["p_hafta"][..., b])
        return ort(np.where(np.isfinite(p), p <= 10, np.nan))

    def m3(self, b: int) -> np.ndarray:
        s = nan(self.X["sapma"][..., b])
        w = np.full(s.shape, np.nan)
        w[..., :-6] = np.lib.stride_tricks.sliding_window_view(s, 7, axis=-1).min(-1)
        return ort(np.where(np.isfinite(w), w <= SOGUK7J, np.nan))


def onceki(A: Arsiv, P: np.ndarray, en: int = 7) -> np.ndarray:
    """Bir önceki koşunun (en çok `en` gün eski) aynı tarihe verdiği puan, bugünkü hedef sırasında."""
    d, q = A.D.astype(int), np.full(P.shape, np.nan)
    for i in range(1, len(d)):
        g = d[i] - d[i - 1]
        if g <= en:
            q[i, :N - g] = P[i - 1, g:]
    return q


def hafta_hedef(P: np.ndarray, k: int, ilk: int = 8, son: int = 29) -> np.ndarray:
    """Haftanın ilk gününe göre puan → hedefe göre: hedef = haftanın k. günü; uçlarda en yakın hafta."""
    return P[:, np.clip(np.arange(N) - k, ilk, son)]


class Gercek:
    def __init__(self):
        with np.load(KOK / "olay_era.npz") as z:
            self.S = {k[4:]: z[k] for k in z.files if k.startswith("a_s_")}

    def sistem(self, b: int, kislar) -> dict[str, np.ndarray]:
        m = (self.S["bolge"] == b) & np.isin(self.S["kis"], list(kislar))
        q = {k: v[m] for k, v in self.S.items()}
        return {"ilk": q["ilk_t"], "son": q["son_t"], "kis": q["kis"].astype(int), "ic": q["kis_ici"].astype(bool), "kaybolur": q["kaybolur"], "takvimde": q["takvimde_kaybolur"], "yuzde": q["yuzde"], "uzun": q["uzun"], "siddet": q["siddet"]}

    def hedefte(self, A: Arsiv, b: int, yakin: int = e.YAKIN) -> np.ndarray:
        """[koşu, 36] bool: hedefin `yakin` gününde bir sistem başlıyor mu"""
        ilk = self.sistem(b, np.unique(A.K))["ilk"].astype("M8[D]").astype(int)
        h = A.D.astype(int)[:, None] + np.arange(N)
        return (np.abs(h[..., None] - ilk) <= yakin).any(-1)


# --- puanlar -------------------------------------------------------------------------------------------------------

def bir(x: np.ndarray, s: float | None = None) -> np.ndarray:
    return x / (np.nanstd(x) if s is None else s)


BLOKAJ = ("gron_blok", "isk_blok", "ural_blok")


def blokta(D: np.ndarray) -> np.ndarray:
    """[koşu] D−3..D−1 günlerinin en az ikisinde Grönland, İskandinavya ya da Ural blokajı (ERA5; `sinama7j.rejim_basi`)."""
    from araclar import sinama7j as sj
    v, ad = sj.rejim_basi(D)
    return v[:, [ad.index(x) for x in BLOKAJ]].any(1)


def temel(A: Arsiv, b: int) -> dict[str, np.ndarray]:
    """Bir bölgenin yalın puanları [koşu, 36]: olay sınıflarında üye payı − olağan pay; ens: üye ortalaması sapması, işareti ters (°C)."""
    F = {c: A.pay(c, b) - A.olagan(c, b) for c in ("asil", "soguk", "s48", "s72", "kuvvetli")}
    x = F["asil"]
    yan = lambda g: np.concatenate([x[:, g:], np.repeat(x[:, -1:], g, 1)], 1) if g > 0 else np.concatenate([np.repeat(x[:, :1], -g, 1), x[:, :g]], 1)
    F["genis"] = np.where(np.isfinite(x), np.nanmean([x, yan(2), yan(-2)], 0), np.nan)
    F["ens"] = -ort(nan(A.X["sapma"][..., b]))
    F["ens3"] = np.where(np.isfinite(F["ens"]), np.nanmean([F["ens"], kay(F["ens"], 1), kay(F["ens"], 2)], 0), np.nan)
    return F


def yontemler(A: Arsiv, b: int, ay: dict) -> dict[str, np.ndarray]:
    """Donmuş yöntemlerin puanları. ay: `kilit.json` "ayar" (hafta kayması k, ölçekler, tabanlar)."""
    F, s = temel(A, b), ay["olcek"][{"ec": "ecr", "ge": "gefsr"}.get(A.ad, A.ad)]
    m1 = hafta_hedef(A.m1(b, ay["m1"][0]), ay["m1"][1])
    asil = F["asil"]
    out = {"m1": m1, "m2": hafta_hedef(A.m2(b), ay["m2"]) - s["m2"], "m3": hafta_hedef(A.m3(b), ay["m3"]) - s["m3"], "yalin": asil,
           "karma": bir(m1, s["m1"]) + .25 * bir(asil, s["asil"]) + .25 * np.nan_to_num(bir(onceki(A, asil), s["asil"])), "secilen": bir(m1, s["m1"]) + .5 * blokta(A.D)[:, None], "iklim": A.olagan("asil", b)}
    g = A.gor()
    return {k: np.where(g, v, np.nan) for k, v in out.items()}


AD = {"m1": "haftalık en iyi tahmin", "m2": "haftası soğuk üye payı", "m3": "dönemde soğuk günü olan üye payı", "yalin": "üye olay payı (yalın yeni yöntem)", "karma": "haftalık tahmin + olay payı + önceki koşunun olay payı",
      "secilen": "haftalık tahmin + başlangıçta blokaj (geliştirmede seçilen)", "iklim": "olağan sıklık (basit başvuru)"}
YENI, ESKI = ("secilen", "karma", "yalin"), ("m1", "m2", "m3")


# --- sayım -----------------------------------------------------------------------------------------------------------

def isaretler(A: Arsiv, P: np.ndarray, dilim) -> tuple[dict, np.ndarray]:
    I = e.seyrelt(e.tepeler(P, A.D, dilim))
    return I, A.K[I["kosu"]]


def ilk_n(I: dict, n: int) -> dict:
    return {k: v[:n] for k, v in I.items()}


def egri(A: Arsiv, P: np.ndarray, S: dict, dilim, kislar, tekrar: int = 0, kisb=e.KISB_EGRI) -> list[dict]:
    """Kış başına 1..12 işarette sayım."""
    I, IK = isaretler(A, P, dilim)
    kp = A.kapsam(dilim)
    return [e.say(ilk_n(I, n * len(kislar)), IK[:n * len(kislar)], S, np.array(kislar), kp, tekrar) for n in kisb]


# --- geliştirme -------------------------------------------------------------------------------------------------------

def denemeler(As: dict[str, Arsiv], b: int = 3) -> dict[str, dict[str, np.ndarray]]:
    """{arşiv: {ad: [koşu, 36]}}: geliştirmede denenen bütün puanlar. "E " eski motorun biçimleri, "Y " yeni aday."""
    Q, W = {}, KISLAR["gefsr"][0]
    G = Gercek()
    TB = {ad: {i: temel(A, i) for i in range(5)} for ad, A in As.items()}
    M = {ad: {i: hafta_hedef(A.m1(i, "yeni"), 1) for i in range(5)} for ad, A in As.items()}
    with np.load("havadrm/data/olay7k.npz") as z:
        eg, es = z["gun"].astype("M8[D]"), z["esik"][:, :, b]
    for ad, A in As.items():
        F, m = TB[ad][b], M[ad][b]
        P = {f"E M1 {h}, haftanın {k + 1}. günü": hafta_hedef(A.m1(b, h), k) for h in ("yeni", "eski") for k in range(5)}
        P |= {f"E M2, haftanın {k + 1}. günü": hafta_hedef(A.m2(b), k) for k in range(5)} | {f"E M3, haftanın {k + 1}. günü": hafta_hedef(A.m3(b), k) for k in range(5)}
        P |= {f"Y {k}": v for k, v in F.items()} | {f"Y önceki koşu {k}": onceki(A, F[k]) for k in ("asil", "ens3")}
        P |= {f"Y M1 + {w}·{k}": bir(m) + w * bir(F[k]) for k in ("asil", "s72", "soguk", "genis", "ens3") for w in (.25, .5)}
        h = A.D[:, None] + np.arange(N) * e.G1
        E = es[np.abs((u.yilgun(h.ravel())[:, None] - u.yilgun(eg)[None] + 183) % 365 - 183).argmin(1)].reshape(*h.shape, 2)
        P |= {"Y M1 / soğuk eşiği": m / -E[..., 1], "Y M1 − soğuk eşiği": m + E[..., 1]}
        s = nan(A.X["sapma"][..., b])
        x = -hafta_hedef(A.m1(b, "yeni"), 3)[:, None] + s - np.nanmean(s, 1, keepdims=True)      # üyeler eski motorun haftasına yeniden ortalanır
        c, g5 = x <= E[:, None, :, 1], x <= E[:, None, :, 0]
        ileri = lambda v: np.concatenate([v[..., 1:], np.zeros_like(v[..., :1])], -1)
        bs = c & ~np.concatenate([np.zeros_like(c[..., :1]), c[..., :-1]], -1) & (ileri(c) | g5 | ileri(g5))
        q = np.full(m.shape, np.nan)
        q[:, 2:-2] = np.lib.stride_tricks.sliding_window_view(bs, 5, axis=-1).any(-1).mean(1)
        P |= {"Y yeniden ortalanmış üyelerde olay": q, "Y M1 + yeniden ortalanmış": bir(q) + bir(m)}
        om, oa = onceki(A, m), onceki(A, F["asil"])
        P |= {"Y M1, iki koşunun ortalaması": np.where(np.isfinite(om), (m + .5 * om) / 1.5, m), "Y M1, iki koşunun zayıfı": np.where(np.isfinite(om), np.minimum(m, om + .5), m), "Y M1 + olay + önceki koşunun olayı": bir(m) + .25 * bir(F["asil"]) + .25 * np.nan_to_num(bir(oa)),
              "Y M1 + hafta içi eğim": m + .5 * (hafta_hedef(A.m1(b, "yeni"), 0) - hafta_hedef(A.m1(b, "yeni"), 5))}
        bl = blokta(A.D)[:, None]
        P |= {"Y M1 + başlangıçta blokaj": bir(m) + .5 * bl, "Y M1 + olay, yalnız blokajda": bir(m) + .5 * bl * bir(F["asil"])}
        B = As["ecr" if ad == "gefsr" else "gefsr"]                      # öbür modelin en çok 6 gün eski koşusu
        def obur(x):
            q, od = np.full(m.shape, np.nan), B.D.astype(int)
            for i, d in enumerate(A.D.astype(int)):
                j = np.flatnonzero((od <= d) & (od >= d - 6))
                if len(j):
                    k = d - od[j[-1]]
                    q[i, :N - k] = x[j[-1], k:]
            return q
        qm, qa = obur(M[B.ad][b]), obur(TB[B.ad][b]["asil"])
        im, ia = np.where(np.isfinite(qm), (m + qm) / 2 * 1.1, m), np.where(np.isfinite(qa), (F["asil"] + qa) / 2, F["asil"])
        P |= {"Y iki model M1": im, "Y iki model olay": ia, "Y iki model M1 + olay": bir(im) + .25 * bir(ia)}
        g = A.gor()
        Y = {i: G.hedefte(A, i) for i in range(5)}
        for ks in (["ens3"], ["m1"], ["m1", "asil"], ["m1", "soguk"], ["m1", "genis"], ["m1", "ens3"], ["m1", "ens"], ["m1", "ens3", "asil"], ["ens3", "asil"], ["m1", "önceki ens3"], ["m1", "asil", "önceki asil"]):
            al = lambda i, k: M[ad][i] if k == "m1" else onceki(A, TB[ad][i][k[7:]]) if k[:3] == "önc" else TB[ad][i][k]
            for bol, soz in (((b,), "tek bölge"), (range(5), "beş bölge")):
                X = {i: np.nan_to_num(np.stack([al(i, k) for k in ks], -1)) for i in {b, *bol}}
                q = np.full(m.shape, np.nan)
                for a0, b0 in e.DILIM.values():
                    d = slice(a0, b0 + 1)
                    for w in W:
                        r = A.K != w
                        v = np.concatenate([g[r][:, d].ravel()] * len(bol))
                        K = e.lojistik(np.concatenate([X[i][r][:, d].reshape(-1, len(ks)) for i in bol])[v], np.concatenate([Y[i][r][:, d].ravel() for i in bol])[v].astype(float), 5.0)
                        q[~r, d] = e.lojit(K, X[b][~r][:, d].reshape(-1, len(ks))).reshape(-1, b0 - a0 + 1)
                P[f"Y lojistik {' + '.join(ks)}, {soz}"] = q
        Q[ad] = {k: np.where(g, v, np.nan) for k, v in P.items()}
    return Q


KARAR_DILIM = ("11–17", "18–24", "25–31")


def gelistir() -> None:
    """Yalnız 2007–2013. Seçim ölçüsü: üç dilimde ve iki arşivde kış başına 2..8 işarette yakalanan sistemlerin ortalaması, toplanarak."""
    G, W = Gercek(), KISLAR["gefsr"][0]
    As = {ad: Arsiv(ad, W) for ad in KISLAR}
    S, L = G.sistem(3, W), {}
    for ad, P in denemeler(As).items():
        Y = G.hedefte(As[ad], 3)
        for k, p in P.items():
            for d, (a, b) in e.DILIM.items():
                c = [q["yakalanan"] for q in egri(As[ad], p, S, (a, b), W, kisb=range(2, 9))]
                L.setdefault(k, {}).setdefault(ad, {})[d] = [round(float(np.mean(c)), 2), c[2], round(e.alan(p[:, a:b + 1].ravel(), Y[:, a:b + 1].ravel()), 3)]
    for k, q in L.items():
        q["toplam"] = round(sum(q[ad][d][0] for ad in KISLAR for d in KARAR_DILIM), 2)
        q["alan"] = round(float(np.mean([q[ad][d][2] for ad in KISLAR for d in KARAR_DILIM])), 3)
    s = sorted(L, key=lambda k: -L[k]["toplam"])
    out = {"kis": [W[0], W[-1]], "olcu": gelistir.__doc__, "denenen_yeni": sum(k[0] == "Y" for k in L), "denenen_eski": sum(k[0] == "E" for k in L), "sira": s, "tablo": L}
    (KOK / "gelistirme_7k.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out["denenen_yeni"], out["denenen_eski"])
    for k in s:
        print(f"{L[k]['toplam']:6.1f} {L[k]['alan']:.3f}  {k}")


# --- dondurma --------------------------------------------------------------------------------------------------------

KURAL = ["Asıl örneklem GEFS yeniden tahminleri (haftada bir, 11 üye), 2014–2020; ikinci örneklem ECMWF yeniden tahminleri (10 üye), 2014–2019, ayrı yazılır. 8–10. gün diliminde GEFS arşivinde yalnız 10. gün vardır; o dilimin kararı ECMWF'dendir.",
         f"Karar: Türkiye'nin asil soğuk sistemleri (kasım–mart), eşit işaret sayısı: kış başına {e.KISB} işaret, her yöntemin o dönemdeki en güçlü işaretleri; hedefi {e.YAKIN} gün yakınındaki işaretler tek sayılır.",
         "Geçer: seçilen yeni yöntem eski üç motorun HER BİRİNDEN çok sistem yakalar, en çok yakalayanla farkının kış öbekli %90 alt sınırı sıfırın üstündedir ve boşa çıkanı onunkinden çok değildir. Vade dilimi başına ayrı.",
         "Haftada kaybolan sistemler (7 günlük kayan ve takvim haftası) için aynı kural ayrıca. Yalın ve karma yöntemler, donmuş eşikle sayım, eğri, Brier becerisi, beş bölge toplamı ek bilgidir; düzey açmaz.",
         "Güvenilir destek: geliştirmede en az 8 işaretin en az yarısı tutan en düşük puan; kilitli kışlarda o puanın üstündeki en az 4 işaretin en az yarısı tutmalı.",
         "Zayıf aday: dilimin kuvvetli soğuk gösteren en kalabalık hedefinde en az 2 üye, aynı koşunun olay payı donmuş işaret eşiğinin altında."]


def kod_ozeti() -> str:
    import hashlib
    import inspect
    f_ = [e.tepeler, e.seyrelt, e.eslestir, e.karistir, e.kaydir, e.say, e.gorulen, e.sans, e.lojistik, e.lojit, e.isaret_tablosu, e.ilk_isaret, e.ilk_isaretler, e.ardisik, Arsiv, Gercek, onceki, hafta_hedef, bir, blokta, temel, yontemler, isaretler, egri, degerlendir]
    return hashlib.sha256(("".join(map(inspect.getsource, f_)) + json.dumps([KURAL, e.DILIM, e.YAKIN, e.KISB], ensure_ascii=False)).encode()).hexdigest()


def ayar_kur() -> dict:
    """Geliştirme kışlarından ölçekler, eşikler, güvenilirlik sınırları, puan → sıklık eğrileri."""
    G, ay = Gercek(), {"m1": ["yeni", 1], "m2": 1, "m3": 0, "olcek": {}, "esik": {}, "guven": {}, "lojit": {}, "zayif_uye": 2}
    for ad, (W, _) in KISLAR.items():
        A = Arsiv(ad, W)
        orta = slice(11, 32)
        m1, asil = hafta_hedef(A.m1(3, "yeni"), 1), temel(A, 3)["asil"]
        ay["olcek"][ad] = {"m1": float(np.nanstd(np.where(A.gor(), m1, np.nan))), "asil": float(np.nanstd(asil)), "m2": float(np.nanmean(hafta_hedef(A.m2(3), 1)[:, orta])), "m3": float(np.nanmean(hafta_hedef(A.m3(3), 0)[:, orta]))}
        S, Y, g = G.sistem(3, W), G.hedefte(A, 3), A.gor()
        for k, p in yontemler(A, 3, ay).items():
            for d, (a, b) in e.DILIM.items():
                I, IK = isaretler(A, p, (a, b))
                n = min(e.KISB * len(W), len(IK)) - 1
                ay["esik"].setdefault(ad, {}).setdefault(k, {})[d] = float(I["puan"][n])
                t = np.array([(np.abs(h - S["ilk"].astype("M8[D]").astype(int)) <= e.YAKIN).any() for h in I["hedef"].astype(int)])
                j = np.flatnonzero((np.cumsum(t) >= .5 * np.arange(1, len(t) + 1)) & (np.arange(len(t)) >= 7))
                ay["guven"].setdefault(ad, {}).setdefault(k, {})[d] = {"esik": float(I["puan"][j[-1]]), "isaret": int(j[-1] + 1), "tutan": int(t[:j[-1] + 1].sum())} if len(j) else None
                x, y, v = p[:, a:b + 1].ravel(), Y[:, a:b + 1].ravel(), g[:, a:b + 1].ravel()
                ay["lojit"].setdefault(ad, {}).setdefault(k, {})[d] = [*e.lojistik(np.nan_to_num(x[v])[:, None], y[v].astype(float), 1.0).tolist(), float(y[v].mean())]
    return ay


def kilitle() -> None:
    from datetime import datetime, timezone
    if KILIT.exists():
        q = json.loads(KILIT.read_text(encoding="utf-8"))
        print("kilit var:", q["zaman"], "kod aynı" if q["kod"] == kod_ozeti() else "KOD DEĞİŞMİŞ")
        return
    G = json.loads((KOK / "gelistirme_7k.json").read_text(encoding="utf-8"))
    q = {"zaman": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kod": kod_ozeti(), "denenen_yeni": G["denenen_yeni"], "denenen_eski": G["denenen_eski"], "secilen": "Y M1 + başlangıçta blokaj", "kural": KURAL, "ayar": ayar_kur(),
         "gorulen": "2014–2020 kışlarının gerçek sistemleri (B'nin dökümü) ve bu kışlar 7J'de başka bir soruda görüldü; bu yöntemlerin 2014 ve sonrasındaki hiçbir sonucu görülmedi",
         "not": "Eski motorun tahmini 2007'de başladığı için eşli geliştirme 2007–2013'tür; 2001–2006 yalnız eski motor istemeyen yöntemlerde ek bilgidir"}
    KILIT.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    print(q["zaman"], q["kod"][:12])


# --- değerlendirme ----------------------------------------------------------------------------------------------------

def aralik(x: np.ndarray, hane: int = 1) -> list[float]:
    """[kış] farklar → [toplam, %5, %95]; en çok yedi kışta bütün örneklemeler."""
    from araclar import denetim7j as dj
    x = np.asarray(x, float)
    lo = dj.tam_aralik(x[:, None], np.arange(len(x)), lambda T: T[..., 0]) if len(x) <= 7 else e.kis_aralik(x)[1:]
    return [round(float(v), hane) + 0.0 for v in (x.sum(), *lo)]


def kisalt(q: dict) -> dict:
    """`say` çıktısının json'a giren kısmı."""
    s = q.get("sans")
    return {k: q[k] for k in ("isaret", "isabetli", "sistem", "yakalanan", "bosa", "gec", "kis")} | {"kacan": q["sistem"] - q["yakalanan"]} | ({"sans": {"yakalanan": [round(v, 1) for v in s["yakalanan"]], "bosa": round(s["bosa"], 1), "p": round(s["p"], 4)}} if s else {})


def alt_kume(S: dict, m: np.ndarray) -> dict:
    """Yalnız m sistemleri sayıma girer; boşa çıkan hesabında bütün sistemler durur."""
    return S | {"ic": S["ic"] & m}


def degerlendir(A: Arsiv, kislar, ay: dict, G: Gercek, b: int = 3, tekrar: int = 1000, yontem=None, vade0: int = 8) -> dict:
    W, S, P = np.array(kislar), G.sistem(b, kislar), yontemler(A, b, ay)
    ref = {"ec": "ecr", "ge": "gefsr"}.get(A.ad, A.ad)
    es, gv, lj = ay["esik"][ref], ay["guven"][ref], ay["lojit"][ref]
    Y, g, out = G.hedefte(A, b), A.gor(), {"arsiv": A.ad, "bolge": o.BA[b], "kis": [int(W[0]), int(W[-1])], "kosu": len(A.D), "uye": A.U, "dilim": {}}
    yontem, N0 = yontem or list(P), e.KISB * len(W)
    for d, dl in e.DILIM.items():
        kp, R, ham = A.kapsam(dl), {}, {}
        for k in yontem:
            I, IK = isaretler(A, P[k], dl)
            q = ham[k] = e.say(ilk_n(I, N0), IK[:N0], S, W, kp, tekrar)
            n = int((I["puan"] >= es[k][d]).sum())
            r = {"esit": kisalt(q), "donmus": kisalt(e.say(ilk_n(I, n), IK[:n], S, W, kp, tekrar)) if n else {"isaret": 0}}
            r["egri"] = [[n_, c["yakalanan"], c["bosa"]] for n_, c in zip(e.KISB_EGRI, egri(A, P[k], S, dl, kislar))]
            for ad, m in (("kaybolur", S["kaybolur"] == 1), ("takvimde", S["takvimde"] == 1)):
                x = ham[k, ad] = e.say(ilk_n(I, N0), IK[:N0], alt_kume(S, m), W, kp, tekrar)
                r[ad] = {"sistem": x["sistem"], "yakalanan": x["yakalanan"], "sans": [round(v, 1) for v in x["sans"]["yakalanan"]], "p": round(x["sans"]["p"], 4)}
            if gv[k][d]:
                n = int((I["puan"] >= gv[k][d]["esik"]).sum())
                x = e.say(ilk_n(I, n), IK[:n], S, W, kp, 0) if n else {"isaret": 0, "isabetli": 0}
                r["guven"] = {"gelistirme": gv[k][d], "isaret": x["isaret"], "tutan": x["isabetli"], "tuttu": bool(x["isaret"] >= 4 and 2 * x["isabetli"] >= x["isaret"])}
            a, c = dl
            pr = 1 / (1 + np.exp(-e.lojit(np.array(lj[k][d][:-1]), np.nan_to_num(P[k][:, a:c + 1]).reshape(-1, 1)).reshape(-1, c - a + 1)))
            v = g[:, a:c + 1]
            T = np.array([[((pr - Y[:, a:c + 1]) ** 2)[v & (A.K == w)[:, None]].sum(), ((lj[k][d][-1] - Y[:, a:c + 1]) ** 2)[v & (A.K == w)[:, None]].sum()] for w in W])
            from araclar import denetim7j as dj
            r["brier"] = [round(float(z), 1) for z in dj.ucle(T, np.arange(len(W)), lambda q_: 100 * (1 - q_[..., 0] / q_[..., 1]))]
            r["alan"] = round(e.alan(P[k][:, a:c + 1].ravel(), Y[:, a:c + 1].ravel()), 3)
            R[k] = r
        F = {}
        for y in [k for k in YENI if k in R]:
            for ad in (None, "kaybolur", "takvimde"):
                al = lambda k: ham[k] if ad is None else ham[k, ad]
                en = max(ESKI, key=lambda k: (al(k)["yakalanan"], -al(k)["bosa"]))
                f_ = {k: aralik([al(y)["kis"][int(w)][2] - al(k)["kis"][int(w)][2] for w in W]) for k in ESKI}
                fb = aralik([al(y)["kis"][int(w)][3] - al(en)["kis"][int(w)][3] for w in W])
                F.setdefault(y, {})[ad or "hepsi"] = {"en_iyi_eski": en, "fark": f_, "bosa_fark": fb, "gecti": bool(all(f_[k][0] > 0 for k in ESKI) and f_[en][1] > 0 and fb[0] <= 0)}
        out["dilim"][d] = {"yontem": R, "fark": F}
    out["ilk"] = oncelik(A, P, es, gv, S, W, yontem, tekrar, vade0)
    out["ardisik"] = {k: kalicilik(A, P[k], es[k], S) for k in yontem if k != "iklim"}
    out["zayif"] = zayiflar(A, b, P["yalin"], es["yalin"], S, W, ay["zayif_uye"], tekrar)
    return out


def oncelik(A: Arsiv, P: dict, es: dict, gv: dict, S: dict, W: np.ndarray, yontem, tekrar: int, vade0: int) -> dict:
    """Sistem başına ilk kalıcı işaretin vadesi, güvenilir desteğin vadesi ve yöntemlerin eşli kıyası; şans: başka kışların gerçeği."""
    n, i = len(W), np.arange(len(W))
    PR, out, L = e.karistir(W, tekrar), {"yontem": {}, "fark": {}}, {}
    for k in yontem:
        if k == "iklim":
            continue
        T = L[k] = e.ilk_isaretler(P[k], e.isaret_tablosu(P[k], A.D, es[k]), A.D, A.K, S, W, enaz=vade0)
        x = np.concatenate([T[j, j] for j in i])
        x = x[x[:, 2] > 0]
        say_ = np.array([[np.isfinite(T[a, c][:, 0]).sum() for c in i] for a in i])
        orta = [np.nanmedian(np.concatenate([T[a, p[a]][:, 0] for a in i])) for p in PR[:300]]
        q = out["yontem"][k] = {"sistem": len(x), "kalici": int(np.isfinite(x[:, 0]).sum()), "herhangi": int(np.isfinite(x[:, 1]).sum()), "kaybolup_donen": int((np.isfinite(x[:, 1]) & ~(x[:, 0] == x[:, 1])).sum()),
                                "ortanca": _yuv(np.nanmedian(x[:, 0])), "aralik": [_yuv(v) for v in np.nanpercentile(x[:, 0], (10, 90))] if np.isfinite(x[:, 0]).any() else None,
                                "sans": {"kalici": [round(float(v), 1) for v in (lambda s: (s.mean(), *np.percentile(s, (5, 95))))(say_[i, PR].sum(1))], "p": round(float(((say_[i, PR].sum(1) >= np.trace(say_)).sum() + 1) / (tekrar + 1)), 4), "ortanca": _yuv(np.nanmedian(orta))}}
        ge = {d: gv[k][d]["esik"] for d in e.DILIM if gv[k][d]}
        if ge:
            T2 = e.ilk_isaretler(P[k], e.isaret_tablosu(P[k], A.D, ge), A.D, A.K, S, W, enaz=vade0)
            v = np.concatenate([T2[j, j][:, 0] for j in i])
            q["guven"] = {"sistem": int(np.isfinite(v).sum()), "ortanca": _yuv(np.nanmedian(v)) if np.isfinite(v).any() else None}
    for y in [k for k in YENI if k in L]:
        for es_ in ESKI:
            def kiyas(a, c):
                p, q = L[y][a, c], L[es_][a, c]
                m = (p[:, 2] > 0) & (q[:, 2] > 0)
                p, q = np.nan_to_num(p[m, 0], nan=-1), np.nan_to_num(q[m, 0], nan=-1)
                return np.array([(p > q).sum(), (p < q).sum(), ((p == q) & (p > 0)).sum(), ((p > 0) & (q < 0)).sum(), ((p < 0) & (q > 0)).sum()])
            Q = np.array([[kiyas(a, c) for c in i] for a in i])
            s = Q[i, PR].sum(1)
            out["fark"].setdefault(y, {})[es_] = dict(zip(("once", "sonra", "ayni", "yalniz_yeni", "yalniz_eski"), Q[i, i].sum(0).tolist())) | {"sans_once_sonra": [round(float(v), 1) for v in s[:, :2].mean(0)], "fark": aralik(Q[i, i, 0] - Q[i, i, 1])}
    return out


def _yuv(x) -> float | None:
    return round(float(x), 1) if np.isfinite(x) else None


def kalicilik(A: Arsiv, P: np.ndarray, es: dict, S: dict) -> dict:
    """11–17. gün işaretleri: aynı günlere art arda kaç koşunun işaret verdiğine göre tutma sıklığı; {sayı: [işaret, tutan, puan ortalaması]}."""
    Q = e.ardisik(P, e.isaret_tablosu(P, A.D, es), A.D, A.K, es, e.DILIM["11–17"])
    t = (np.abs(Q["hedef"][:, None] - S["ilk"].astype("M8[D]").astype(int)[None]) <= e.YAKIN).any(1)
    return {str(n): [int(m.sum()), int(t[m].sum()), round(float(Q["puan"][m].mean()), 2)] for n in (1, 2, 3, 4) for m in [Q["sayi"] == n if n < 4 else Q["sayi"] >= 4] if m.any()}


def zayiflar(A: Arsiv, b: int, P: np.ndarray, es: dict, S: dict, W: np.ndarray, enaz: int, tekrar: int) -> dict:
    """Zayıf aday (az üyeli, kuvvetli) gerçek sisteme dönüştü mü, sonraki koşuda büyüdü mü; aynı dilimin zayıf adaysız koşuları (en çok 1 kuvvetli üye) ve başka kışların gerçeğiyle."""
    s, gun, ilk = np.where(A.gor(), A.say("kuvvetli", b), np.nan), A.D.astype(int), S["ilk"].astype("M8[D]").astype(int)
    out = {}
    for d, dl in e.DILIM.items():
        T = e.tepeler(s, A.D, dl)
        h, K, n, i = T["hedef"].astype(int), A.K[T["kosu"]], T["puan"], T["kosu"]
        isr = e.isaret_tablosu(P, A.D, {d: es[d]})[i].any(1)
        tut = (np.abs(h[:, None] - ilk[None]) <= e.YAKIN).any(1)
        buy = np.full(len(i), np.nan)
        for q, (r, v) in enumerate(zip(i, T["vade"])):                   # aynı günlere bakan bir sonraki koşu (en çok 7 gün sonra)
            if r + 1 < len(gun) and gun[r + 1] - gun[r] <= 7 and (L := v - (gun[r + 1] - gun[r])) >= 8:
                x = P[r + 1, max(L - 3, 0):L + 4]
                if np.isfinite(x).any():
                    buy[q] = np.nanmax(x) >= es[e._dilim(int(L)) or d]
        R = {}
        for ad, m in (("zayif", (n >= enaz) & ~isr), ("bos", n <= 1), ("isaretli", isr)):
            c = m & np.isfinite(buy)
            t = [np.array([(m & (K == w)).sum() for w in W], float), np.array([(m & (K == w) & tut).sum() for w in W], float)]
            R[ad] = {"kosu": int(m.sum()), "tuttu": int((m & tut).sum()), "pay": _yuv(100 * tut[m].mean()) if m.any() else None, "buyume_bakilan": int(c.sum()), "buyudu": int(buy[c].sum()), "_t": t}
            if m.any() and len(W) > 1:
                PR = e.karistir(W, tekrar)
                Z = np.array([[(np.abs(h[m & (K == w)][:, None] - e.kaydir(S["ilk"][S["kis"] == v], np.full((S["kis"] == v).sum(), v), np.full((S["kis"] == v).sum(), w))[None]) <= e.YAKIN).any(1).sum() for v in W] for w in W])
                z = Z[np.arange(len(W)), PR].sum(1)
                R[ad]["sans"] = [round(float(100 * v / m.sum()), 1) for v in (z.mean(), *np.percentile(z, (5, 95)))]
                R[ad]["p"] = round(float(((z >= (m & tut).sum()).sum() + 1) / (tekrar + 1)), 4)
        x, y = R["zayif"]["_t"], R["bos"]["_t"]
        r = np.random.default_rng(7).integers(0, len(W), (4000, len(W)))
        with np.errstate(invalid="ignore", divide="ignore"):
            fr = 100 * (x[1][r].sum(1) / x[0][r].sum(1) - y[1][r].sum(1) / y[0][r].sum(1))
            f0 = 100 * (x[1].sum() / x[0].sum() - y[1].sum() / y[0].sum())
        R["fark"] = [_yuv(v) for v in (f0, *np.nanpercentile(fr, (5, 95)))] if np.isfinite(fr).any() else None
        for q in R.values():
            if isinstance(q, dict):
                q.pop("_t")
        out[d] = R
    return out


def bes_bolge(A: Arsiv, kislar, ay: dict, G: Gercek, tekrar: int = 1000) -> dict:
    """Beş ana bölgenin toplamı: her bölgede kış başına eşit işaret. Ek bilgi."""
    W, out = np.array(kislar), {}
    PS = {b: yontemler(A, b, ay) for b in range(5)}
    for d, dl in e.DILIM.items():
        R = {}
        kp = A.kapsam(dl)
        for k in PS[0]:
            Q = []
            for b in range(5):
                I, IK = isaretler(A, PS[b][k], dl)
                Q.append(e.say(ilk_n(I, e.KISB * len(W)), IK[:e.KISB * len(W)], G.sistem(b, kislar), W, kp, tekrar))
            R[k] = {"isaret": sum(q["isaret"] for q in Q), "sistem": sum(q["sistem"] for q in Q), "yakalanan": sum(q["yakalanan"] for q in Q), "bosa": sum(q["bosa"] for q in Q), "sans": round(sum(q["sans"]["yakalanan"][0] for q in Q), 1), "_k": np.array([sum(q["kis"][int(w)][2] for q in Q) for w in W])}
        en = max(ESKI, key=lambda k: R[k]["yakalanan"])
        out[d] = {"en_iyi_eski": en, "fark": {y: aralik(R[y]["_k"] - R[en]["_k"]) for y in YENI}, "yontem": {k: {a: v for a, v in q.items() if a != "_k"} for k, q in R.items()}}
    return out


def yazdir(R: dict) -> None:
    print("==", R["arsiv"], R["bolge"], R["kis"], "koşu", R["kosu"], "üye", R["uye"])
    for d, q in R["dilim"].items():
        print(" ", d)
        for k, r in q["yontem"].items():
            x, z = r["esit"], r["donmus"]
            print(f"    {k:8s} eşit {x['yakalanan']:2d}/{x['sistem']} boşa {x['bosa']:2d}/{x['isaret']} şans {x['sans']['yakalanan']} p={x['sans']['p']:.3f} | donmuş {z.get('yakalanan', 0)} ({z['isaret']} işaret, boşa {z.get('bosa', 0)}) | kaybolur {r['kaybolur']['yakalanan']}/{r['kaybolur']['sistem']} ş{r['kaybolur']['sans'][0]} takvimde {r['takvimde']['yakalanan']}/{r['takvimde']['sistem']} ş{r['takvimde']['sans'][0]} | Brier {r['brier']} alan {r['alan']} | güven {r.get('guven')}")
        for y, f_ in q["fark"].items():
            print("     ", y, {a: (v["en_iyi_eski"], v["fark"][v["en_iyi_eski"]], "boşa", v["bosa_fark"][0], v["gecti"]) for a, v in f_.items()})
    for k, q in R["ilk"]["yontem"].items():
        print("  ilk", k, q)
    for k, q in R["ilk"]["fark"].items():
        print("  fark", k, q)
    print("  ardışık", R["ardisik"])
    for d, q in R["zayif"].items():
        print("  zayıf", d, q)


def gelistirme_ozeti() -> None:
    """Donmuş ayarla geliştirme kışlarının dökümü (ayar bu kışlarda kuruldu: iyimserdir)."""
    ay, G = json.loads(KILIT.read_text(encoding="utf-8"))["ayar"] if KILIT.exists() else ayar_kur(), Gercek()
    out = {ad: degerlendir(Arsiv(ad, W), W, ay, G) for ad, (W, _) in KISLAR.items()}
    out["bes"] = {ad: bes_bolge(Arsiv(ad, W), W, ay, G) for ad, (W, _) in KISLAR.items()}
    out["uzun"] = uzun_gelistirme(ay, G)
    print(json.dumps(out["uzun"], ensure_ascii=False))
    (KOK / "gelistirme_ozet_7k.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for ad in KISLAR:
        yazdir(out[ad])
        for d, q in out["bes"][ad].items():
            print("  beş bölge", d, q["en_iyi_eski"], q["fark"], {k: (v["yakalanan"], v["sistem"], v["bosa"], v["sans"]) for k, v in q["yontem"].items()})



def uzun_gelistirme(ay: dict, G: Gercek) -> dict:
    """Eski motorun tahmini gerekmeyen yöntemler 2001–2013'ün bütününde: {arşiv: {dilim: {yöntem: [yakalanan, sistem, boşa, şans, alan]}}}."""
    out = {}
    for ad in KISLAR:
        A = Arsiv(ad, GEL)
        P, S, Y = yontemler(A, 3, ay), G.sistem(3, GEL), G.hedefte(A, 3)
        P = {k: P[k] for k in ("yalin", "m2", "m3", "iklim")} | {"ens": np.where(A.gor(), temel(A, 3)["ens"], np.nan)}
        for d, (a, b) in e.DILIM.items():
            for k, p in P.items():
                q = egri(A, p, S, (a, b), GEL, 1000, (e.KISB,))[0]
                out.setdefault(ad, {}).setdefault(d, {})[k] = [q["yakalanan"], q["sistem"], q["bosa"], round(q["sans"]["yakalanan"][0], 1), round(e.alan(p[:, a:b + 1].ravel(), Y[:, a:b + 1].ravel()), 3)]
    return out


def kilitli() -> None:
    """2014–2020 BİR KEZ, donmuş ayarla → `.cache/7k/kilitli_sinama7k.json`."""
    from datetime import datetime, timezone
    q, h = json.loads(KILIT.read_text(encoding="utf-8")), KOK / "kilitli_sinama7k.json"
    if q["kod"] != kod_ozeti():
        raise SystemExit("kod kilitten sonra değişmiş")
    if h.exists():
        raise SystemExit("kilitli sınama daha önce koşuldu")
    G, ay = Gercek(), q["ayar"]
    out = {"zaman": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kilit": q["zaman"]} | {ad: degerlendir(Arsiv(ad, W), W, ay, G) for ad, (_, W) in KISLAR.items()}
    out["bes"] = {ad: bes_bolge(Arsiv(ad, W), W, ay, G) for ad, (_, W) in KISLAR.items()}
    h.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for ad in KISLAR:
        yazdir(out[ad])
        for d, x in out["bes"][ad].items():
            print("  beş bölge", d, x["en_iyi_eski"], x["fark"], {k: (v["yakalanan"], v["sistem"], v["bosa"], v["sans"]) for k, v in x["yontem"].items()})



# --- kilitliden sonra: oynaklık, üye sayısı, bağımsız denetim --------------------------------------------------------------

BOY = {"3–7": (3, 7)} | e.DILIM
OYN_SINIF = ("asil", "kuvvetli", "soguk", "oluk", "siklon", "kuzey_t", "dusus48", "yagis_soguk")


def _sayilar(A: Arsiv, c: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.stack([A.X["pencere"][:, :, :, b, J[c]] for b in range(5)])
    return (x == 1).sum(2), (x >= 0).sum(2), np.stack([A.olagan(c, b) for b in range(5)])


def oynaklik(out: dict | None = None) -> dict:
    """Olay türü ve vade dilimi başına sıradan oynaklık (beş bölge birlikte), sınamanın yanlış bulgu oranı ve sınamadan geçenlerin gerçekleşme sıklığı."""
    G, out = Gercek(), {}
    As = {ad: Arsiv(ad, range(2000, 2021)) for ad in ("gefsr", "ecr")}
    for c in OYN_SINIF:
        for ad, A in As.items():
            K, n, p = _sayilar(A, c)
            for d, v in BOY.items():
                if n[:, :, v[0]:v[1] + 1].max() >= 2:
                    out.setdefault("olcum", {}).setdefault(c, {}).setdefault(ad, {})[d] = e.oynaklik_olc(K, n, p, A.D, v)
    L = [q for c in ("asil", "kuvvetli", "soguk") for d, q in out["olcum"][c]["ecr"].items() if d in ("8–10", "11–17") and {"3.5", "7"} <= set(q["r"])]
    out["us_olculen"] = round(float(np.median([np.log((1 - q["r"]["7"]) / max(1 - q["r"]["3.5"], 1e-3)) / np.log(2) for q in L])), 2)
    out["us"] = US                                                       # 1–3 gün araya uzatma: denetim7k'nin üssü ölçülenden büyüktür, koşuları daha bağımlı sayar (temkinli)
    T = out["tablo"] = {}
    for c, q in out["olcum"].items():
        for d in BOY:
            s = [q[ad][d] for ad in q if d in q[ad]]
            if s:
                r7 = float(np.mean([x["r"]["7"] for x in s if "7" in x["r"]]))
                ic = float(np.mean([x["ic"] for x in s]))
                T.setdefault(c, {})[d] = {"ic": round(max(ic, .005), 3), "r7": round(r7 if ic >= .05 else float(np.clip(r7, .5, .9)), 3)}      # işaret çok zayıfken r ölçülemez: en az 0,5 sayılır
    for ad, A in As.items():
        K, n, p = _sayilar(A, "asil")
        Q = np.full(K.shape, np.nan)
        bek = np.full(K.shape, np.nan)
        for d, (a0, b0) in e.DILIM.items():
            for ix in zip(*np.nonzero(n[:, :, a0:b0 + 1] >= 2)):
                ix = (ix[0], ix[1], ix[2] + a0)
                Q[ix], bek[ix] = _tek_p(int(K[ix]), int(n[ix]), round(float(p[ix]), 2), T["asil"][d])
        Y = np.stack([G.hedefte(A, b) for b in range(5)])
        for d, (a0, b0) in e.DILIM.items():
            s_ = slice(a0, b0 + 1)
            q, y = Q[:, :, s_], Y[:, :, s_]
            v = np.isfinite(q)
            R = out.setdefault("sinama", {}).setdefault(ad, {})[d] = {"gecen": round(100 * float((q[v] < .05).mean()), 1), "beklenen": round(100 * float(bek[:, :, s_][v].mean()), 1), "hedef": int(v.sum())}
            for et, bl in (("bes", range(5)), ("turkiye", [3])):
                for do, (x0, x1) in {"hepsi": (2001, 2020), "gelistirme": GEL[::12], "kilitli": KIL[::6]}.items():
                    km = (A.K >= x0) & (A.K <= x1)
                    R[f"{et}/{do}"] = _tutma(q[bl][:, km], y[bl][:, km], A.K[km])
        out.setdefault("kalicilik", {})[ad] = _art_arda(A, Q, Y)
    return out


US = .7


def _tutma(q: np.ndarray, y: np.ndarray, K: np.ndarray) -> dict:
    """p aralığı başına [hedef sayısı, gerçekleşme %]; "fark": p<0,05 olanların bütün hedeflere göre fazlası, kış öbekli %90 aralık."""
    out, W = {}, np.unique(K)
    for ad, (a, b) in {"p<0,05": (0, .05), "0,05–0,2": (.05, .2), "p≥0,2": (.2, 1.01)}.items():
        m = (q >= a) & (q < b)
        out[ad] = [int(m.sum()), round(100 * float(y[m].mean()), 1) if m.any() else None]
    m, v = q < .05, np.isfinite(q)
    Z = np.array([[(m & k).sum(), (m & k & y).sum(), (v & k).sum(), (v & k & y).sum()] for w in W for k in [(K == w)[None, :, None]]], float)
    f_ = lambda z: 100 * (z[..., 1] / z[..., 0] - z[..., 3] / z[..., 2])
    with np.errstate(invalid="ignore", divide="ignore"):
        out["fark"] = [_yuv(x) for x in (f_(Z.sum(0)), *np.nanpercentile(f_(Z[np.random.default_rng(7).integers(0, len(W), (4000, len(W)))].sum(1)), (5, 95)))]
    out["hepsi"] = [int(v.sum()), round(100 * float(y[v].mean()), 1)]
    return out


def _art_arda(A: Arsiv, Q: np.ndarray, Y: np.ndarray, sinir: float = .2) -> dict:
    """Aynı güne art arda kaç koşu (en çok 7 gün arayla) olağandan fazla üye gösterdi (p < `sinir`)? {dilim: {sayı: [hedef, gerçekleşme %, %5, %95, üye payının p ortancası]}}; "kesildi": önceki koşu gösterdi, bu koşu göstermiyor. Beş bölge."""
    var = Q < sinir
    n = var.astype(int)
    kes = np.zeros_like(var)
    d = A.D.astype(int)
    for i in range(1, len(d)):
        g = d[i] - d[i - 1]
        if g <= 7:
            on = np.zeros_like(n[:, i])
            on[:, :N - g] = n[:, i - 1, g:]
            kes[:, i] = (on > 0) & np.isfinite(Q[:, i]) & ~var[:, i]
            n[:, i] = np.where(var[:, i], on + 1, 0)
    out, W = {}, np.unique(A.K)
    for dl, (a, b) in e.DILIM.items():
        s = slice(a, b + 1)
        for ad, m in {"1": n[:, :, s] == 1, "2": n[:, :, s] == 2, "3+": n[:, :, s] >= 3, "kesildi": kes[:, :, s]}.items():
            if m.sum() < 10:
                continue
            Z = np.array([[(m & k).sum(), (m & k & Y[:, :, s]).sum()] for w in W for k in [(A.K == w)[None, :, None]]], float)
            z = Z[np.random.default_rng(7).integers(0, len(W), (4000, len(W)))].sum(1)
            with np.errstate(invalid="ignore", divide="ignore"):
                out.setdefault(dl, {})[ad] = [int(m.sum()), *[_yuv(100 * x) for x in (Z[:, 1].sum() / Z[:, 0].sum(), *np.nanpercentile(z[:, 1] / z[:, 0], (5, 95)))], round(float(np.median(Q[:, :, s][m])), 3)]
    return out


_P = {}


def _tek_p(k: int, n: int, p0: float, t: dict) -> tuple[float, float]:
    """(tek koşuda k/n payının sıradan günlerde aşılma sıklığı, p<0,05'in sıradan günlerdeki sıklığı)"""
    a = (n, p0, t["ic"])
    if a not in _P:
        S = e.siradan([n], [max(p0, .005)], [0], t["ic"], 1, 1)
        q = np.array([e.ust_p(S, x / n) for x in range(n + 1)])
        _P[a] = q, float((q[np.rint(S * n).astype(int)] < .05).mean())
    return _P[a][0][k], _P[a][1]


def bilinen(A: Arsiv, son: str = "2023-01-07") -> Arsiv:
    """Gerçeği olmayan hedefler görülmemiş sayılır."""
    h = A.D[:, None] + np.arange(N) * e.G1 > np.datetime64(son)
    A.X["pencere"] = np.where(h[:, None, :, None, None], -1, A.X["pencere"]).astype("i1")
    return A


def _olc(A: Arsiv, P: np.ndarray, S: dict, Y: np.ndarray, W: np.ndarray) -> dict:
    """Eşit işaret sayısında yakalama, ROC alanı, ilk kalıcı işaret."""
    es, out = {}, {}
    for d, (a, b) in e.DILIM.items():
        q = egri(A, P, S, (a, b), W, 0, (e.KISB,))[0]
        es[d] = isaretler(A, P, (a, b))[0]["puan"][:e.KISB * len(W)].min()
        out[d] = [q["yakalanan"], q["bosa"], e.alan(P[:, a:b + 1].ravel(), Y[:, a:b + 1].ravel()), q["sistem"]]
    T = e.ilk_isaretler(P, e.isaret_tablosu(P, A.D, es), A.D, A.K, S, W)
    x, z = (np.concatenate([T[i, j] for i in range(len(W)) for j in range(len(W)) if (i == j) == q]) for q in (True, False))
    f_ = lambda q: ((np.isfinite(q[:, 0]).sum(), (q[:, 0] >= 18).sum()) / np.maximum((q[:, 2] > 0).sum(), 1)) * (x[:, 2] > 0).sum()
    out["ilk"] = [int(np.isfinite(x[:, 0]).sum()), float(np.nanmedian(x[:, 0])), int((x[:, 0] >= 18).sum()), *f_(z).tolist()]
    return out


def _ortala(L: list[dict]) -> dict:
    return {k: [round(float(np.mean([q[k][i] for q in L])), 3) for i in range(len(L[0][k]))] for k in L[0]}


def uye_deneyi() -> dict:
    """10, 11, 31, 50 üye (ec 2016–2023) ve gecikmeli birleşimler (ecr 3–4 gün arayla, ec 7 gün arayla). {düzen: {bölge: {dilim: [yakalanan, boşa, alan, sistem], "ilk": [kalıcı ilk işareti olan sistem, ortanca vade, 18 gün ve daha önceden olanlar, şansla beklenen iki sayı]}}}"""
    G, out = Gercek(), {}
    W = np.arange(2016, 2024)
    A = bilinen(Arsiv("ec", W))
    r = np.random.default_rng(7)
    TAM, sap = A.X["pencere"], A.X["sapma"]
    CE = {n: [r.choice(50, n, False) for _ in range(20)] if n < 50 else [np.arange(50)] for n in (10, 11, 31, 50)}
    for b in range(5):
        S, Y = G.sistem(b, W), G.hedefte(A, b)
        for n, L in CE.items():
            Q = {"olay": [], "ortalama": []}
            for u_ in L:
                A.X["pencere"], A.X["sapma"] = TAM[:, u_], sap[:, u_]
                g = A.gor()
                p = A.pay("asil", b) - A.olagan("asil", b)
                Q["olay"].append(_olc(A, p, S, Y, W))
                Q["ortalama"].append(_olc(A, np.where(g, -ort(nan(A.X["sapma"][..., b])), np.nan), S, Y, W))
            for k, v in Q.items():
                out.setdefault(f"ec {n} üye, {k}", {})[o.BA[b]] = _ortala(v)
        A.X["pencere"], A.X["sapma"] = TAM, sap
        p = A.pay("asil", b) - A.olagan("asil", b)
        out.setdefault("ec 50+50 üye (7 gün eski koşuyla), olay", {})[o.BA[b]] = _ortala([_olc(A, np.nanmean([p, onceki(A, p)], 0), S, Y, W)])
    V = np.arange(2001, 2020)
    B = Arsiv("ecr", V)
    d = B.D.astype(int)
    g1 = np.r_[99, np.diff(d)]
    g2 = np.r_[99, 99, d[2:] - d[:-2]]
    m = (g1 <= 4) & (g2 <= 8)                                            # yalnız haftada iki koşulan dönem; üç düzen aynı koşularda
    for b in range(5):
        S, Y = G.sistem(b, V), G.hedefte(B, b)
        p = B.pay("asil", b) - B.olagan("asil", b)
        p1 = onceki(B, p)
        p2 = onceki(B, p1)
        for ad, q in {"ecr 10 üye, olay": p, "ecr 10+10 üye (3–4 gün), olay": np.nanmean([p, p1], 0), "ecr 10+10+10 üye (7 güne kadar), olay": np.nanmean([p, p1, p2], 0)}.items():
            C = object.__new__(Arsiv)
            C.__dict__ = B.__dict__ | {"D": B.D[m], "K": B.K[m], "X": {k: v[m] for k, v in B.X.items()}}
            out.setdefault(ad, {})[o.BA[b]] = _ortala([_olc(C, np.where(B.gor(), q, np.nan)[m], S, Y[m], V)])
    for ad, q in out.items():
        q["bes"] = {k: [round(float(v), 3) for v in (np.sum if k != "ilk" else np.sum)([q[o.BA[b]][k] for b in range(5)], 0)] for k in q["turkiye"]}
        for k in e.DILIM:
            q["bes"][k][2] = round(q["bes"][k][2] / 5, 3)
        q["bes"]["ilk"][1] = round(float(np.mean([q[o.BA[b]]["ilk"][1] for b in range(5)])), 1)
    return out


def _aday_kaydi(ad: str, W, T: dict, G: Gercek) -> tuple[Arsiv, np.ndarray]:
    """Canlıdaki aday kuralı bir arşivin her koşusunda. Satır: kış, bölge, ayrık mı, dilim, tuttu mu, aynı bölge–kış–dilimin rastgele hedefle tutma sıklığı, tutan sistemin ilk günü (−1 yok), koşu sırası, vade, hedef günü, önem (p küçükse büyük)."""
    A = Arsiv(ad, W)
    A = bilinen(A) if ad == "ec" else A
    K, n, p = _sayilar(A, "asil")
    Kk, _, pk = _sayilar(A, "kuvvetli")
    R = []
    for b in range(5):
        Y, ilk = G.hedefte(A, b), G.sistem(b, W)["ilk"].astype("M8[D]").astype(int)
        for i in range(len(A.D)):
            g0 = int(A.D[i].astype(int))
            Z = [{"gun": g0 + v, "vade": v, "pay": K[b, i, v] / n[b, i, v], "olagan": p[b, i, v], "p": _tek_p(int(K[b, i, v]), int(n[b, i, v]), round(float(p[b, i, v]), 2), T["asil"][_dilimi(v)])[0], "kuvvetli": int(Kk[b, i, v]), "kuvvetli_pay": Kk[b, i, v] / n[b, i, v], "kuvvetli_olagan": pk[b, i, v]}
                 for v in range(8, 32) if n[b, i, v] >= 2 and np.isfinite(p[b, i, v])]
            for z in e.adaylar(Z):
                dl = _dilimi(z["vade"])
                a_, b_ = e.DILIM[dl]
                g = (n[b, A.K == A.K[i]][:, a_:b_ + 1] >= 2)
                s = np.flatnonzero(np.abs(ilk - z["gun"]) <= e.YAKIN)
                R.append((A.K[i], b, z["sinif"] == "ayrik", list(e.DILIM).index(dl), bool(len(s)), Y[A.K == A.K[i]][:, a_:b_ + 1][g].mean(), ilk[s[0]] if len(s) else -1, i, z["vade"], z["gun"], 1 - z["p"]))
    return A, np.array(R, float)


def _fark(Z: np.ndarray) -> list[float]:
    """Z [kış, (aday, tutan, şans)] → [puan farkı, %5, %95], kış öbekli."""
    z = Z[np.random.default_rng(7).integers(0, len(Z), (4000, len(Z)))].sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return [_yuv(x) for x in (100 * (Z[:, 1].sum() - Z[:, 2].sum()) / Z[:, 0].sum(), *np.nanpercentile(100 * (z[:, 1] - z[:, 2]) / z[:, 0], (5, 95)))]


def aday_gecmisi(T: dict) -> dict:
    """Canlıdaki aday kuralının aynısı geçmiş koşulara tek tek uygulanır. {arşiv: {"dilim": {dilim: {ayrik|zayif: {"aday", "tuttu", "sans" (aynı bölge, kış ve vadede rastgele hedefle beklenen), "fark" [puan, %5, %95], "sistem"}}}, "aile": koşu başına ayrık sayısı}}"""
    G, out = Gercek(), {}
    for ad, W in (("gefsr", range(2001, 2021)), ("ecr", range(2001, 2020)), ("ec", range(2016, 2024))):
        A, R = _aday_kaydi(ad, W, T, G)
        say_, KW = np.bincount(R[R[:, 2] == 1, 7].astype(int), minlength=len(A.D)), np.unique(A.K)
        q = out[ad] = {"dilim": {}, "aile": {"kosu": len(A.D), "ortalama": round(float(say_.mean()), 2), "en_az_bir": round(100 * float((say_ > 0).mean()), 1)}}
        for j, dl in enumerate(e.DILIM):
            for a_, c in ((1, "ayrik"), (0, "zayif")):
                for et, m in (("bes", R[:, 1] >= 0), ("turkiye", R[:, 1] == 3)):
                    r = R[m & (R[:, 3] == j) & (R[:, 2] == a_)]
                    if len(r):
                        q["dilim"].setdefault(dl, {}).setdefault(c, {})[et] = {"aday": len(r), "tuttu": int(r[:, 4].sum()), "sans": round(float(r[:, 5].sum()), 1), "fark": _fark(np.array([[len(x), x[:, 4].sum(), x[:, 5].sum()] for w in KW for x in [r[r[:, 0] == w]]])), "sistem": len({(x[1], x[6]) for x in r if x[4]})}
    return out


PARCA = {"11–13": (11, 13), "14–15": (14, 15), "16–17": (16, 17), "14–17": (14, 17), "11–17": (11, 17), "18–24": (18, 24), "25–31": (25, 31)}


def kirilim() -> None:
    """Kilitten SONRA, sonradan bakış (karar vermez): ayrık adayların üstünlüğü hangi uzaklıktan geliyor, son kışlarda ve Türkiye'de sürüyor mu, aynı sayıda haftalık tahmin işareti ne yapardı, kaç sistem kapsam dışı kaldı → `kirilim_sinama7k.json`."""
    G, T = Gercek(), json.loads((KOK / "ek_sinama7k.json").read_text(encoding="utf-8"))["oynaklik"]["tablo"]
    Q = {ad: _aday_kaydi(ad, W, T, G) for ad, W in (("gefsr", range(2001, 2021)), ("ecr", range(2001, 2020)))}
    KW, ayr, zay = np.arange(2001, 2021), *({ad: R[R[:, 2] == q] for ad, (_, R) in Q.items()} for q in (1, 0))

    def ozet_(L: list[np.ndarray], W=KW) -> dict:
        r = np.concatenate(L)
        r = r[np.isin(r[:, 0], W)]
        Z = np.array([[len(x), x[:, 4].sum(), x[:, 5].sum()] for w in W for x in [r[r[:, 0] == w]]])
        return {"aday": len(r), "tuttu": int(r[:, 4].sum()), "sans": round(float(r[:, 5].sum()), 1), "fark": _fark(Z), "sistem": len({(x[1], x[6]) for x in r if x[4]})}

    def tekil(r: np.ndarray) -> np.ndarray:                              # aynı bölgede hedefleri en çok 3 gün uzaktaki adayların yalnız en belirgini
        al = []
        for x in r[np.argsort(-r[:, 10], kind="stable")]:
            if not any(x[1] == y[1] and abs(x[9] - y[9]) <= e.YAKIN for y in al):
                al.append(x)
        return np.array(al).reshape(-1, r.shape[1])
    kes = lambda r, d, b=None: r[(r[:, 8] >= PARCA[d][0]) & (r[:, 8] <= PARCA[d][1]) & (True if b is None else r[:, 1] == b)]
    out = {"uzaklik": {d: {"bes": ozet_([kes(r, d) for r in ayr.values()]), "turkiye": ozet_([kes(r, d, 3) for r in ayr.values()])} for d in PARCA}, "uzaklik_zayif": {d: ozet_([kes(r, d) for r in zay.values()]) for d in PARCA},
           "kislar": {ad: {"bes": ozet_([kes(r, "11–17") for r in ayr.values()], np.array(W)), "turkiye": ozet_([kes(r, "11–17", 3) for r in ayr.values()], np.array(W))} for ad, W in (("2001–2013", GEL), ("2014–2020", KIL))},
           "tekil": ozet_([tekil(np.concatenate([kes(r, "11–17") for r in ayr.values()]))])}
    # aynı sayıda haftalık tahmin işareti: iki yanda da aynı kural (koşu başına 11–17. günün en belirgin hedefi, bölge ve arşiv başına ayrık adaylar kadar işaret, en güçlüden)
    W7, X, H = np.arange(2007, 2021), {}, {}
    for ad, (A, R) in Q.items():
        g, (K, n, p0), a_, b_ = A.gor(), _sayilar(A, "asil"), *PARCA["11–17"]
        for b in range(5):
            Y, ilk, P = G.hedefte(A, b), G.sistem(b, W7)["ilk"].astype("M8[D]").astype(int), np.full(g.shape, np.nan)
            for i, v in zip(*np.nonzero((n[b] >= 2) & np.isfinite(p0[b]))):
                if a_ <= v <= b_:
                    P[i, v] = -_tek_p(int(K[b, i, v]), int(n[b, i, v]), round(float(p0[b, i, v]), 2), T["asil"]["11–17"])[0]
            kac = int((np.isin(R[:, 0], W7) & (R[:, 1] == b) & (R[:, 2] == 1) & (R[:, 8] >= a_) & (R[:, 8] <= b_)).sum())
            for Z, S_ in ((X, P), (H, np.where(np.isfinite(P), hafta_hedef(A.m1(b, "yeni"), 1), np.nan))):
                t = e.tepeler(np.where(np.isin(A.K, W7)[:, None], S_, np.nan), A.D, (a_, b_))
                for j in np.argsort(-t["puan"], kind="stable")[:kac]:
                    i, h = t["kosu"][j], int(t["hedef"][j].astype(int))
                    m, s = A.K == A.K[i], np.flatnonzero(np.abs(ilk - h) <= e.YAKIN)
                    Z.setdefault(ad, []).append((A.K[i], b, 1, 1, bool(len(s)), Y[m][:, a_:b_ + 1][g[m][:, a_:b_ + 1]].mean(), ilk[s[0]] if len(s) else -1, i, t["vade"][j], h, t["puan"][j]))
    for et, b in (("bes", None), ("turkiye", 3)):
        for ka, W in (("2007–2020", W7), ("2007–2013", np.arange(2007, 2014)), ("2014–2020", np.arange(2014, 2021))):
            x, y = (np.concatenate([kes(np.array(r, float), "11–17", b) for r in L.values()]) for L in (X, H))
            Z = np.array([[(x[:, 0] == w).sum(), x[x[:, 0] == w, 4].sum(), (y[:, 0] == w).sum(), y[y[:, 0] == w, 4].sum()] for w in W], float)
            z = Z[np.random.default_rng(7).integers(0, len(Z), (4000, len(Z)))].sum(1)
            f_ = lambda q: 100 * (q[..., 1] / q[..., 0] - q[..., 3] / q[..., 2])
            with np.errstate(invalid="ignore", divide="ignore"):
                out.setdefault("haftalik", {}).setdefault(et, {})[ka] = {"aday": ozet_([x], W), "haftalik": ozet_([y], W), "fark": [_yuv(v) for v in (f_(Z.sum(0)), *np.nanpercentile(f_(z), (5, 95)))]}
    out["kapsam"] = {}
    for ad, (_, W) in KISLAR.items():
        A, S = Arsiv(ad, W), G.sistem(3, W)
        out["kapsam"][ad] = {"kis": [W[0], W[-1]], "sistem": int(S["ic"].sum()), "sayilan": {d: int(e.gorulen(S, A.kapsam(v)).sum()) for d, v in e.DILIM.items()}}
        x = {d: e.gorulen(S, A.kapsam(e.DILIM[d])) for d in KARAR_DILIM}
        out["kapsam"][ad]["kaybolan_ayri"] = int((np.any(list(x.values()), 0) & (S["kaybolur"] == 1)).sum())
        ay = json.loads(KILIT.read_text(encoding="utf-8"))["ayar"]
        P = yontemler(A, 3, ay)                                          # donmuş ayar, yayımlanan sayımın aynısı; yalnız ayrı sistemler sayılır
        for k in ("secilen", "m1", "yalin"):
            tut = np.zeros(len(S["ic"]), bool)
            for d in KARAR_DILIM:
                I, IK = isaretler(A, P[k], e.DILIM[d])
                q = e.say(ilk_n(I, e.KISB * len(W)), IK[:e.KISB * len(W)], S, np.array(W), A.kapsam(e.DILIM[d]), 0)
                tut[q["hangi"]] = True
            out["kapsam"][ad].setdefault("kaybolan_yakalanan", {})[k] = int((tut & (S["kaybolur"] == 1)).sum())
    (KOK / "kirilim_sinama7k.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def ek() -> None:
    """Kilitli sınamadan sonra; karar vermez → `.cache/7k/ek_sinama7k.json`."""
    if not (KOK / "kilitli_sinama7k.json").exists():
        raise SystemExit("önce kilitli sınama")
    G, ay = Gercek(), json.loads(KILIT.read_text(encoding="utf-8"))["ayar"]
    out = {"oynaklik": oynaklik()}
    out["aday"] = aday_gecmisi(out["oynaklik"]["tablo"])
    for ad, q in out["aday"].items():
        print(ad, q["aile"], *[f"\n   {d} {c} {x}" for d, v in q["dilim"].items() for c, x in v.items()])
    print(json.dumps(out["oynaklik"]["tablo"], ensure_ascii=False), out["oynaklik"]["us"])
    for ad in ("ec", "ge"):
        A = bilinen(Arsiv(ad, EK))
        out[ad] = degerlendir(A, EK, ay, G)
        yazdir(out[ad])
        out[f"bes_{ad}"] = bes_bolge(A, EK, ay, G)
        for d, x in out[f"bes_{ad}"].items():
            print("  beş bölge", d, x["en_iyi_eski"], x["fark"], {k: (v["yakalanan"], v["sistem"], v["bosa"], v["sans"]) for k, v in x["yontem"].items()})
    out["uye"] = uye_deneyi()
    for k, v in out["uye"].items():
        print(k, "TR", v["turkiye"], "\n     beş", v["bes"])
    (KOK / "ek_sinama7k.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


def mevcut(cikti: str = str(KOK)) -> None:
    """Mevcut motorun (7I "eski", 7J "yeni") s8..s29 haftalık 850 hPa sapması, `olay7k.BOLGE` kutularında; her kış yalnız önceki kışlardan öğrenilmiş ağırlıkla. 7J'nin kilit kaydına satır ekler."""
    from araclar import denetim7j as dj, sinama7i as s7i, sinama7j as sj
    from havadrm.analysis import senaryo7j as sn
    W = [f"s{i}" for i in range(8, 30)]
    JP = [sj.PEN.index(p) for p in W]
    kutula = lambda c: (lambda X: np.stack([sn.kutu(X, k) for k in o.BOLGE.values()], -1).astype("f4"))(dj.alana(c))
    yaz_ = lambda ad, D, K, eski, yeni: np.savez(Path(cikti) / f"mevcut_{ad}.npz", kosu=D, kis=K, pencere=np.array(W), bolge=np.array(o.BA), eski=kutula(eski), yeni=kutula(yeni))
    L7 = json.loads(u.PUAN.read_text(encoding="utf-8"))["secilen_durum"]
    ks, acik = [("dog", f"yalniz_{b}") for b in L7["bloklar"]], {a: tuple(v) for a, v in L7["acik"].items()}
    Lp, A = dj.canli_nao(s7i.durum_oku(), ks), sj.era(2023)
    for egt, ca in (("gefsr", "ge"), ("ecr", "ec")):
        T = sj.kosular(egt, 2020)
        B = s7i.birlesik(T["H"], T["O"], Lp, ks, s7i.CEZA, acik)["t850"]
        E = sj.kaynaklar(T, A, None, True)
        P, _ = sj.birlestir(E["S"]["t850"][:, :, sj.KUL], E["Y"]["t850"], E["K"])
        D, K = T["D"][B["m"]], T["K"][B["m"]]
        i = np.array([np.flatnonzero(E["D"] == d)[0] for d in D])
        c = np.empty((len(K), len(JP), 250), "f4")
        for w in np.unique(K):
            c[K == w] = B["p"][K == w][:, sj._J][:, JP] @ T["O"]["t850"]["V"][int(w)]
        yaz_(egt, D, K, c, P[i][:, JP])
        R = sj.kosular(ca, 2023, T)                                      # canlı biçimli koşular: ağırlık yeniden tahminlerden, üye sayısı farkı düzeltilmiş
        Q, a = sj.kaynaklar(R, A, R["n"]), "t850"
        es = s7i.gercek_birlesik(R["H"], R["O"][a], a, B, Lp, ks, acik)
        G, h = sj.toplamlar(E["S"][a], E["Y"][a])
        G = G - (1 / T["n"] - 1 / R["n"]) * E["C"][a]
        y, K = np.zeros((len(Q["K"]), len(sj.PEN), 250), "f4"), Q["K"]
        c = np.empty((len(K), len(JP), 250), "f4")
        for w in np.unique(K):
            o_, s = E["K"] < w, K == w
            q = sj.kat(G[o_].sum(0)[:, sj.KUL][:, :, sj.KUL], h[o_].sum(0)[:, sj.KUL])
            y[s] = np.einsum("wi,nwir->nwr", q, Q["S"][a][s][:, :, sj.KUL])
            c[s] = es["p"][s][:, sj._J][:, JP] @ R["O"][a]["V"][int(w)]
        yaz_(ca, Q["D"], K, c, y[:, JP])
        print(egt, len(D), ca, len(K), flush=True)
        del T, B, E, R, Q


# --- canlı koşular: günler sırayla yeniden yaşatılır --------------------------------------------------------------------

DONEM = {"kasim": ("2026-11-23", "2026-11-26"), "aralik": ("2026-12-24", "2026-12-29")}
GERI = 3                                                                 # o günün koşusu ve en çok üç gün eskisi
DEFTER = KOK / "defter.jsonl"
ES = ("oluk", "siklon", "kuzey_t", "dusus48", "yagis_soguk", "s72")
_tar = lambda n: np.datetime64(int(n), "D")


def _dilimi(v: float) -> str:
    return next((k for k, (a, b) in BOY.items() if v <= b + .5), "25–31")


def canli_kosu(kay: str, ad: str, son: int = N - 1) -> dict | None:
    """Bir canlı koşunun yalnız `son` vadeye kadarı. K, n [sınıf][36, bölge]; O: bölge başına üye olayları."""
    h = ao.olay_dosya(kay, ad)
    if not h.exists():
        return None
    with np.load(h) as z:
        P, S, W = nan(z["p_soguk"][0]), nan(z["sapma"][0]), z["pencere"][0].copy()
        q = {"kay": kay, "ad": ad, "D": int(z["kosu"][0].astype("M8[D]").astype(int)), "son": son, "ol": z["olagan"][0] / 100, "O": [e.uye_olaylari(P[..., i], S[..., i], son) for i in range(5)]}
        m = (z["o_tur"] == 0) & (z["o_kaybolur"] == 1)
        q["kaybolur"] = {(int(u_), int(i), int(b)) for u_, i, b in zip(z["o_uye"][m], z["o_ilk"][m], z["o_bolge"][m])}
    q["n"] = np.stack([e.bakilan(P[..., i], son) for i in range(5)], -1)
    q["K"] = {c: np.stack([e.hedefte_uye(O, c, N) for O in q["O"]], -1) for c in ("asil", "kuvvetli")}
    W[:, :, :5][:, q["n"] == 0] = -1                                     # başka türler de yalnız aynı günlerde sayılır
    q["W"] = W
    return q


def bilinenler(G: str) -> tuple[list[dict], list[dict]]:
    """G sabahı eldekiler, GEFS yeniden eskiye. Sabah adımında kesimde yayımlanmış olanlar; araştırma günlerinde GEFS'in G koşusu 16. güne kadar, önceki üç günün koşuları tam, ECMWF kurumunun G 00'a kadarki son koşuları (15 gün)."""
    if ao.SABAH:
        L = [canli_kosu(k, t, son) for k, t, _, son in ao.SABAH.kosu]
        return sorted((q for q in L if q["kay"] == "gefs"), key=lambda q: -q["D"]), [q for q in L if q["kay"] != "gefs"]
    g = np.datetime64(G)
    ge = [canli_kosu("gefs", str(g - k * e.G1).replace("-", "") + "00", 16 if k == 0 else N - 1) for k in range(GERI + 1)]
    son = np.datetime64(G + "T00")
    ec = []
    for kay in ("ifs", "aifs"):
        L = sorted((np.datetime64(f"{a[:4]}-{a[4:6]}-{a[6:8]}T{a[8:]}"), a) for h in KOK.glob(f"olay_canli_{kay}_*.npz") for a in [h.stem.split("_")[-1]])
        L = [x for x in L if son - np.timedelta64(24 * GERI, "h") <= x[0] <= son]
        ec += [canli_kosu(kay, L[-1][1], 15)] if L else []
    return [k for k in ge if k], ec


def satirlar(H: list[dict], b: int, bilgi: int, T: dict, us: float) -> list[dict]:
    """Bir bölgede her hedef gün için birleşik üye payı ve sıradan oynaklık."""
    out = []
    for g in range(bilgi + 3, bilgi + N - 2):
        L = [(k, g - k["D"]) for k in H if 0 <= g - k["D"] < N and k["n"][g - k["D"], b] >= 2 and np.isfinite(k["ol"][g - k["D"], b, J["asil"]])]      # olağan sıklığı bilinmeyen vade kullanılmaz
        z = {"gun": g, "vade": g - bilgi, "pay": None}
        if L:
            n, K, Kk = (np.array([x[v, b] for x, v in q]) for q in ([(k["n"], v) for k, v in L], [(k["K"]["asil"], v) for k, v in L], [(k["K"]["kuvvetli"], v) for k, v in L]))
            p0, pk = (np.array([k["ol"][v, b, J[c]] for k, v in L]) for c in ("asil", "kuvvetli"))
            t = T["asil"][_dilimi(float(np.average([v for _, v in L], weights=n)))]
            S = e.siradan(n, p0, np.array([bilgi - k["D"] for k, _ in L]), t["ic"], t["r7"], us, 8000)
            pay, et, w = K.sum() / n.sum(), e.esdeger(S), 1.645 ** 2
            y = 1.645 * np.sqrt(pay * (1 - pay) / et + w / (4 * et * et))
            z |= {"uye": int(K.sum()), "toplam": int(n.sum()), "pay": round(pay, 3), "olagan": round(float((n * p0).sum() / n.sum()), 3), "alt": round(max((pay + w / (2 * et) - y) / (1 + w / et), 0), 3), "ust": round((pay + w / (2 * et) + y) / (1 + w / et), 3),
                  "siradan": [round(float(x), 3) for x in np.percentile(S, (5, 95))], "etkin": round(et, 1), "p": round(e.ust_p(S, pay), 3), "kuvvetli": int(Kk.sum()), "kuvvetli_pay": round(Kk.sum() / n.sum(), 3), "kuvvetli_olagan": round(float((n * pk).sum() / n.sum()), 3),
                  "kosular": [{"kosu": k["ad"], "vade": int(v), "uye": int(x), "toplam": int(m), "olagan": round(float(q), 3)} for (k, v), x, m, q in zip(L, K, n, p0)]}
        out.append(z)
    return out


def ayrinti(H: list[dict], E: list[dict], b: int, g: int) -> dict:
    """Hedefte olayı başlayan üyelerin şiddeti, süresi, başlangıcı; başka türler, başka bölgeler, ECMWF kurumu (sınanmamış, yalnız bilgi)."""
    s, y, u_, i_, kb, tam = [], [], [], [], 0, 0
    for k in H:
        v = g - k["D"]
        if 0 <= v < N and k["n"][v, b] >= 2:
            O = k["O"][b]
            m = O["asil"] & (np.abs(O["ilk"] - v) <= o.YARI_PENCERE)
            s, y, u_, i_ = s + list(O["siddet"][m]), y + list(O["yuzde"][m]), u_ + list(O["uzun"][m]), i_ + list(O["ilk"][m] + k["D"])
            if k["son"] == N - 1:
                tam += int(m.sum())
                kb += sum((int(q), int(r), b) in k["kaybolur"] for q, r in zip(O["uye"][m], O["ilk"][m]))
    def pay(L, c, bb):
        x = [(k["W"][:, g - k["D"], bb, J[c]], k["ol"][g - k["D"], bb, J[c]]) for k in L if 0 <= g - k["D"] < N]
        n = sum(int((q >= 0).sum()) for q, _ in x)
        return {"uye": sum(int((q == 1).sum()) for q, _ in x), "toplam": n, "olagan": round(float(sum((q >= 0).sum() * r for q, r in x if (q >= 0).any()) / n), 3)} if n else None
    out = {"eslik": {c: q for c in ES if (q := pay(H, c, b))}, "bolge_pay": {o.BA[j]: q for j in range(5) if (q := pay(H, "asil", j))}, "ecmwf": pay(E, "asil", b)}
    if s:
        out |= {"siddet": {"t850n": [round(float(x), 1) for x in (np.mean(s), *np.percentile(s, (10, 90)))], "yuzdelik": round(float(np.median(y)), 1)}, "sure": {"gun": [int((np.minimum(u_, 4) == q).sum()) for q in range(1, 5)], "ortanca": float(np.median(u_))},
                "baslangic": [str(_tar(q)) for q in np.percentile(i_, (10, 50, 90)).round()], "haftada_kaybolur": [kb, tam]}
    return out


def gun_hesap(bilgi: int, acik: dict, gec: dict, X: dict) -> tuple[list[dict], dict]:
    """Bir sabahın aday satırları ve `aday_<GÜN>.json` belgesi. acik ve gec (kimlik → geçmiş satırlar) yerinde ilerler."""
    G = str(_tar(bilgi))
    H, E = bilinenler(G)
    R, zaman = [], {}
    for b in range(5):
        Z = satirlar(H, b, bilgi, X["tablo"], X["us"])
        for z in Z:
            zaman.setdefault(str(_tar(z["gun"])), {})[o.BA[b]] = {k: z[k] for k in ("pay", "olagan", "alt", "ust", "siradan", "p")} if z["pay"] is not None else None
        for r in e.izle(acik, o.BA[b], Z, bilgi, _tar):
            g = r.pop("gun")
            q = {"bilgi": G, "bolge": o.BA[b], "tur": "soguk", "hedef": {"merkez": str(_tar(g)), "ilk": str(_tar(g - 2)), "son": str(_tar(g + 2))}, "duzey": e.duzey(False, ["gefs"], len(H), r["durum"] == "var"), "kaynak": ["gefs"]} | r
            q["yeni_kosu_goruyor"] = any(k["D"] == bilgi and g - bilgi < N and k["n"][g - bilgi, b] >= 2 for k in H)      # değilse o günün koşusu bu hedefe yetişmiyor
            x = X["aday"]["gefsr"]["dilim"].get(_dilimi(r["vade"]), {}).get({"var": "ayrik", "zayıf": "zayif"}.get(r["durum"]))
            q["gecmis_basari"] = {"vade": _dilimi(r["vade"]), "benzer_isaret": x["bes"]["aday"], "tuttu": x["bes"]["tuttu"], "sans": x["bes"]["sans"], "fark": x["bes"]["fark"]} if x else None
            R.append(q | (ayrinti(H, E, b, g) if r["pay"] is not None else {}))
    for r in R:
        gec.setdefault(r["kimlik"], []).append({k: r.get(k) for k in ("bilgi", "vade", "uye", "toplam", "pay", "olagan", "alt", "ust", "p", "durum", "yeni_kosu_goruyor")} | {"merkez": r["hedef"]["merkez"], "siddet": r.get("siddet")})
    return R, {"sema": 1, "gun": G, "kosular": [k["kay"] + " " + k["ad"] for k in H + E], "aday": [r | {"gecmis": list(gec[r["kimlik"]])} for r in R], "zaman": [{"tarih": k, "bolge": v} for k, v in zaman.items()]}


def oynaklik() -> dict:
    X = json.loads((KOK / "ek_sinama7k.json").read_text(encoding="utf-8"))
    return X["oynaklik"] | {"aday": X["aday"]}


def canli(defter: str = str(DEFTER)) -> None:
    """Günler sırayla; her satır yalnız o sabah bilineni içerir → defter (yalnız eklenir) ve `.cache/7k/aday_<GÜN>.json`."""
    X = oynaklik()
    for ilk, son in DONEM.values():
        acik, gec = {}, {}
        for bilgi in range(np.datetime64(ilk).astype(int), np.datetime64(son).astype(int) + 1):
            R, q = gun_hesap(bilgi, acik, gec, X)
            G = q["gun"]
            e.defter_ekle(Path(defter), R)
            if Path(defter) == DEFTER:
                (KOK / f"aday_{G}.json").write_text(json.dumps(q, ensure_ascii=False), encoding="utf-8")
            print(G, " ".join(q["kosular"]), {d: sum(r["durum"] == d for r in R) for d in ("var", "zayıf", "yok", "yetişmiyor")}, "yeni", sum(r["yeni"] for r in R))


# --- tek sabah: durum dünden gelir, yarına gider ------------------------------------------------------------------------

ENB_DURUM = 60_000                                                       # bayt
GEC = ("bilgi", "vade", "uye", "toplam", "pay", "olagan", "p", "durum", "yeni_kosu_goruyor", "merkez")
GERIDE = 2                                                               # bugün inmeyen en çok iki eski koşunun sayıları durumda taşınır


def zincirle(on: str, R: list[dict]) -> tuple[list[str], str]:
    """Defter satırları (`erken7k.defter_ekle` ile aynı biçim) ve son özet."""
    L = []
    for r in R:
        L.append(json.dumps(r | {"onceki": on}, ensure_ascii=False))
        on = e._oz(L[-1])
    return L, on


def zincir_denetle(on: str, L: list[str]) -> str:
    """Bir günün satırları kendinden önceki özete bağlı mı; değişmiş satır hatadır. → son özet"""
    for i, s in enumerate(L):
        if json.loads(s)["onceki"] != on:
            raise ValueError(f"defter bozulmuş: günün {i + 1}. satırı")
        on = e._oz(s)
    return on


def kosu_ozeti(k: dict) -> dict:
    """Koşu yarın inmeyebilir: yalnız sayıları (bakılan ve gösteren üye, olağan sıklık, ortalama şiddet) taşınır."""
    S = np.full((N, 5), np.nan)
    for b, O in enumerate(k["O"]):
        for v in range(N):
            m = O["asil"] & (np.abs(O["ilk"] - v) <= o.YARI_PENCERE)
            if m.any():
                S[v, b] = round(float(O["siddet"][m].mean()), 1)
    X = k["n"].astype("u1").tobytes() + k["K"]["asil"].astype("u1").tobytes() + k["ol"][:, :5, J["asil"]].astype("<f4").tobytes() + S.astype("<f4").tobytes()
    return {"ad": k["ad"], "D": str(_tar(k["D"])), "son": k["son"], "uye": k["W"].shape[0], "z": base64.b85encode(zlib.compress(X, 9)).decode()}


def kosu_ac(q: dict) -> dict:
    """`canli_kosu` biçiminde, üye olayları olmadan; "siddet" [36, 5]."""
    X, m = zlib.decompress(base64.b85decode(q["z"])), N * 5
    al = lambda i, tip, boy: np.frombuffer(X[i:i + boy * m], tip).reshape(N, 5)
    ol = np.full((N, 5, len(o.SINIF)), np.nan)
    ol[..., J["asil"]] = al(2 * m, "<f4", 4)
    K = al(m, "u1", 1).astype(int)
    return {"kay": "gefs", "ad": q["ad"], "D": int(np.datetime64(q["D"]).astype(int)), "son": q["son"], "uye": q["uye"], "n": al(0, "u1", 1).astype(int), "K": {"asil": K, "kuvvetli": np.zeros_like(K)}, "ol": ol, "siddet": al(6 * m, "<f4", 4)}


def _defteri(acik: dict, gec: dict) -> dict:
    return {"acik": {k: [a["bolge"], str(_tar(a["gun"])), str(_tar(a["ilk"]))] for k, a in acik.items()}, "gec": {k: [[w[c] for c in GEC] for w in gec.get(k, [])] for k in acik}}


def _defterden(q: dict) -> tuple[dict, dict]:
    g = lambda s: int(np.datetime64(s).astype(int))
    return {k: {"bolge": b, "gun": g(m), "ilk": g(i)} for k, (b, m, i) in q["acik"].items()}, {k: [dict(zip(GEC, w)) | dict.fromkeys(("alt", "ust", "siddet")) for w in L] for k, L in q["gec"].items()}


def gun_ekle(G: str, onceki: dict | None = None) -> dict:
    """Bir sabahı deftere ekler; dosya yazmaz.

    onceki: son sabahın "durum"u (yoksa kayıt bugün başlar). Aynı sabahın ikinci çalışması o sabahtan ÖNCEKİ hâlden yeniden hesaplar ve deftere satır eklemez; girdi değişmişse ilk kayıt kalır.
    → {"aday": `aday_<GÜN>.json` belgesi, "satir": deftere eklenecek satırlar (metin; ikinci çalışmada boş), "ekleme": "yeni" | "aynı" | "farklı", "onceki_gun", "durum": yarına taşınan}"""
    bilgi = int(np.datetime64(G).astype(int))
    P = onceki or {"gun": None, "acik": {}, "gec": {}, "oz": "", "satir": 0, "kosu": []}
    if P["gun"] and P["gun"] > G:
        raise ValueError(f"defterin son günü {P['gun']}: eski güne satır eklenmez")
    tekrar = P["gun"] == G
    bas = P["once"] if tekrar else P
    acik, gec = _defterden({"acik": {k: a for k, a in bas["acik"].items() if a[1] > G}, "gec": P["gec"]})      # günü geçen aday kapanır: satırları defterde durur
    gec = {k: [w for w in gec[k] if w["bilgi"] < G] for k in acik}
    R, q = gun_hesap(bilgi, acik, gec, oynaklik())
    L, oz = zincirle(bas["oz"], R)
    K = {k["ad"]: kosu_ozeti(k) for k in bilinenler(G)[0]}
    en = str(_tar(bilgi - GERI - GERIDE))
    q["eski_kosu"] = [x for x in P["kosu"] if x["ad"] not in K and x["D"] >= en]
    if tekrar:
        return {"aday": q, "satir": [], "ekleme": "aynı" if P["oz"] == oz else "farklı", "onceki_gun": bas["gun"], "durum": P}
    D = {"sema": 1, "gun": G, "ilk_gun": P.get("ilk_gun") or G, "yeniden": P.get("yeniden"), "oz": oz, "satir": P["satir"] + len(L), "son_gunler": [*P.get("son_gunler", []), [G, len(L), oz]][-14:], **_defteri(acik, gec), "kosu": [*K.values(), *q["eski_kosu"]],
         "once": {k: P[k] for k in ("gun", "acik", "oz", "satir")}}
    return {"aday": q, "satir": L, "ekleme": "yeni", "onceki_gun": P["gun"], "durum": sigdir(D)}


def sigdir(D: dict, enb: int = ENB_DURUM) -> dict:
    """Durum sınırı aşarsa en uzun geçmişli adayın ilk satırından sonraki en eski satırı düşer (defterde durur)."""
    while (n := len(json.dumps(D, ensure_ascii=False, separators=(",", ":")).encode())) > enb:
        L = max(D["gec"].values(), key=len, default=[])
        if len(L) < 4:
            raise ValueError(f"7K durumu {n} bayttan küçülmüyor")
        del L[1]
    return D


# --- gerçekle karşılaştırma ve ürün -------------------------------------------------------------------------------------

def kasim(defter: str = str(DEFTER)) -> dict:
    """23–26 Kasım defteri, sonradan olanla (ERA5). Yalnız bir örnektir: beceri ölçüsü değildir."""
    with np.load(KOK / "olay_gercek_2026-11-26.npz") as z:
        m = (z["o_tur"] == 0) & z["o_asil"] & ~z["o_acik_bas"]
        g0 = int(z["kosu"][0].astype("M8[D]").astype(int))
        ol = [(int(b), g0 + int(i), int(u_), round(float(y), 1), round(float(s), 1)) for b, i, u_, y, s in zip(z["o_bolge"][m], z["o_ilk"][m], z["o_uzun"][m], z["o_yuzde"][m], z["o_siddet"][m]) if b < 5]
        son = g0 + int(np.flatnonzero((z["p_soguk"][0, 0] != -32768).all(-1)).max())
    L, gn = [r for r in e.defter_oku(Path(defter)) if r["bilgi"] <= DONEM["kasim"][1]], lambda s: int(np.datetime64(s).astype(int))
    aday, sis = [], []
    for k in dict.fromkeys(r["kimlik"] for r in L):
        R = [r for r in L if r["kimlik"] == k]
        b, V = o.BA.index(R[0]["bolge"]), [r for r in R if r["durum"] == "var"]
        x = V[0] if V else R[0]
        h = gn(x["hedef"]["merkez"])
        if h > son - e.YAKIN or h < g0:
            continue
        q = [abs(h - s[1]) for s in ol if s[0] == b]
        aday.append({"kimlik": k, "bolge": R[0]["bolge"], "ilk_gorulme": R[0]["bilgi"], "ayrildi": V[0]["bilgi"] if V else None, "hedef": x["hedef"]["merkez"], "vade": x["vade"], "uye": x["uye"], "toplam": x["toplam"], "olagan": x["olagan"], "p": x["p"], "son_hedef": R[-1]["hedef"]["merkez"], "son_durum": R[-1]["durum"], "tuttu": bool(q and min(q) <= e.YAKIN)})
    for b, i, u_, y, s in ol:
        z = [a for a in aday if a["bolge"] == o.BA[b] and abs(gn(a["hedef"]) - i) <= e.YAKIN]
        v = [a for a in z if a["ayrildi"]]
        sis.append({"bolge": o.BA[b], "ilk": str(_tar(i)), "gun": u_, "yuzdelik": y, "t850n": s, "aday": [a["kimlik"] for a in z], "ilk_gorulme_once": max((i - gn(a["ilk_gorulme"]) for a in z), default=None), "ayrilma_once": max((i - gn(a["ayrildi"]) for a in v), default=None)})
    gun = np.arange(g0 + 5, son - e.YAKIN + 1)
    sans = {o.BA[b]: float(np.mean([any(s[0] == b and abs(g - s[1]) <= e.YAKIN for s in ol) for g in gun])) for b in range(5)}
    olay = lambda q: len({(s["bolge"], s["ilk"]) for s in sis for a in q if a["kimlik"] in s["aday"]})
    ozet_ = {ad: {"aday": len(q), "tuttu": sum(a["tuttu"] for a in q), "ayri_olay": olay(q), "sans": round(sum(sans[a["bolge"]] for a in q), 1)} for ad, q in (("ayrik", [a for a in aday if a["ayrildi"]]), ("zayif", [a for a in aday if not a["ayrildi"]]))}
    return {"gercek_ilk": str(_tar(g0)), "gercek_son": str(_tar(son)), "ozet": ozet_, "sistem": sis, "aday": aday, "not": "Tuttu: gerçek soğuk, adayın ortasına en çok 3 gün uzakta başladı; adayın beş günlük penceresinde başlamış olması gerekmez. Tek örnektir, beceri ölçüsü değildir."}


def _sinama_blok(R: dict, G: Gercek, b: int = 3) -> dict:
    """ye.json "sinama" biçimi: bir arşivin kilitli sonucu."""
    W = range(R["kis"][0], R["kis"][1] + 1)
    say_ = lambda q: {"yakalanan": q["esit"]["yakalanan"], "kacan": q["esit"]["kacan"], "bosa": q["esit"]["bosa"], "isaret": q["esit"]["isaret"], "sans": round(q["esit"]["sans"]["yakalanan"][0], 1)}
    dl = [{"vade": d, "sistem": q["yontem"]["secilen"]["esit"]["sistem"], "yeni": say_(q["yontem"]["secilen"])} | {k: say_(q["yontem"][k]) for k in ("m1", "m2", "m3", "yalin", "karma", "iklim")}
           | {"en_iyi_eski": q["fark"]["secilen"]["hepsi"]["en_iyi_eski"], "fark": q["fark"]["secilen"]["hepsi"]["fark"][q["fark"]["secilen"]["hepsi"]["en_iyi_eski"]], "bosa_fark": q["fark"]["secilen"]["hepsi"]["bosa_fark"], "fark_m1": q["fark"]["secilen"]["hepsi"]["fark"]["m1"], "gecti": q["fark"]["secilen"]["hepsi"]["gecti"]} for d, q in R["dilim"].items()]
    top = lambda k, ad: [sum(R["dilim"][d]["yontem"][k][ad][x] if x != "sans" else R["dilim"][d]["yontem"][k][ad]["sans"][0] for d in KARAR_DILIM) for x in ("sistem", "yakalanan", "sans")]
    kay_ = {ad: {"toplam": top("secilen", ad)[0], "yeni": top("secilen", ad)[1], "eski": top("m1", ad)[1], "sans": round(top("secilen", ad)[2], 1), "yontem": {k: top(k, ad)[1] for k in ("m1", "m2", "m3", "yalin", "karma", "secilen")}, "not": "üç vade diliminin toplamı: aynı sistem en çok üç kez geçer"} for ad in ("kaybolur", "takvimde")}
    I = R["ilk"]
    S = G.sistem(b, W)
    return {"arsiv": R["arsiv"], "kis": R["kis"], "kosu": R["kosu"], "uye": R["uye"], "sistem": I["yontem"]["secilen"]["sistem"], "dilim": dl, "daha_erken": I["fark"]["secilen"]["m1"], "kaybolan": kay_["kaybolur"], "takvim_haftasinda_kaybolan": kay_["takvimde"], "ilk_sinyal": {k: I["yontem"][k] for k in ("secilen", "m1", "m2", "m3", "yalin", "karma")},
            "kis_kis": [{"kis": int(w), "sistem": [str(x)[:10] for x in S["ilk"][(S["kis"] == w) & S["ic"]].astype("M8[D]")], "dilim": {d: {k: [int(v) for v in q["yontem"][k]["esit"]["kis"][str(w)]] for k in ("secilen", "m1", "m2", "m3", "yalin")} for d, q in R["dilim"].items()}} for w in W], "zayif": R["zayif"], "ardisik": R["ardisik"]}


def yaz() -> None:
    from havadrm.analysis.rapor7j import yuzde
    oku = lambda ad: json.loads((KOK / ad).read_text(encoding="utf-8"))
    kl, ki, ek_, kr, gl, go, G = oku("kilitli_sinama7k.json"), oku("kilit.json"), oku("ek_sinama7k.json"), oku("kirilim_sinama7k.json"), oku("gelistirme_7k.json"), oku("gelistirme_ozet_7k.json"), Gercek()
    if ki["kod"] != kod_ozeti():
        raise SystemExit("kod kilitten sonra değişmiş")
    an, ik = _sinama_blok(kl["gefsr"], G), _sinama_blok(kl["ecr"], G)
    X = json.loads((KOK / "aday_2026-12-29.json").read_text(encoding="utf-8"))
    v = lambda x, h=1: f"{x:.{h}f}".replace(".", ",").replace("-", "eksi ") if h or x % 1 else str(int(x))
    d18, d11 = an["dilim"][2], an["dilim"][1]
    ag = ek_["aday"]
    top = lambda d, c: [sum(ag[a]["dilim"][d][c]["bes"][k] for a in ("gefsr", "ecr")) for k in ("aday", "tuttu", "sans")]
    q11, q18, q25 = (top(d, "ayrik") for d in KARAR_DILIM)
    yz = lambda q: (v(100 * q[1] / q[0], 0), v(100 * q[2] / q[0], 0))
    oran = lambda q: f"{yuzde(100 * q['tuttu'] / q['aday'], 'e')} karşı {yuzde(100 * q['sans'] / q['aday'])}"
    ky, hf, ht = (lambda d: oran(kr["uzaklik"][d]["bes"])), kr["haftalik"]["bes"]["2007–2020"], kr["haftalik"]["turkiye"]["2007–2020"]
    kg, ke = kr["kapsam"]["gefsr"], kr["kapsam"]["ecr"]
    metin = ["Yeni yöntem eski haftalık tahmini geçemedi: hiçbir vade diliminde fark, kışlar arası oynaklığın dışına çıkmadı. Bu yüzden bütün adaylar sessiz izlemede kalır.",
             f"2014–2020 kışlarında, eşit sayıda işaretle, 18–24 gün önceden Türkiye'deki {d18['sistem']} sistemden {d18['yeni']['yakalanan']} tanesi yakalandı; eski haftalık tahmin {d18['m1']['yakalanan']} yakaladı, şansla {v(d18['yeni']['sans'])} beklenirdi. İkinci arşivde fark aynı yönde ama yine kesin değil.",
             f"11–17 gün önceden yeni yöntem {d11['sistem']} sistemden {d11['yeni']['yakalanan']}, eski yöntemlerin en iyisi {d11[d11['en_iyi_eski']]['yakalanan']} yakaladı. 25–31 gün önceden GEFS arşivinde hiçbir yöntem şanstan ayrılmadı.",
             f"Her sabah kullanılan aday kuralı iki arşivin bütün kışlarına, beş bölgeye birden uygulandı. Sıradan oynaklığı aşan adaylardan 11–17 gün önceden %{yz(q11)[0]} tuttu, rastgele günlerde %{yz(q11)[1]} beklenirdi. Bu üstünlük, rastgele günlerin payıyla karşılaştırınca, esas olarak 11–13. günlerdedir ({ky('11–13')}), 14–15. günlerde zayıflar ({ky('14–15')}), 16. günden sonra görülmez ({ky('16–17')}; 18–24. günlerde {ky('18–24')}).",
             f"Üstünlük {kr['kislar']['2014–2020']['bes']['aday']} adaylı son yedi kışta da sürüyor: {oran(kr['kislar']['2014–2020']['bes'])}. Aynı sayıda haftalık tahmin işareti ise 2007–2020 kışlarında {hf['haftalik']['aday']} işaretten {hf['haftalik']['tuttu']} tanesini tutturdu, adaylar {hf['aday']['tuttu']} tanesini: fark {v(hf['fark'][0])} puan (%90 aralık {v(hf['fark'][1])}–{v(hf['fark'][2])}). Türkiye'de iki yöntem arasında fark yok: {ht['aday']['aday']} işaretten adaylar {ht['aday']['tuttu']}, haftalık tahmin {ht['haftalik']['tuttu']} tanesini tutturdu. Bu kıyas ve uzaklık dökümü kilitten sonra yapıldı, karar için kullanılmadı.",
             "Güvenilir destek hiçbir vadede oluşmadı: geliştirme kışlarında yarı yarıya tutan eşik, sınama kışlarında tutmadı."]
    guv = {"ortanca": None, "metin": "Hiçbir vadede güvenilir destek oluşmadı.", "ayrinti": {ad: {d: {k: q["guven"] for k, q in r["yontem"].items() if "guven" in q} for d, r in kl[ad]["dilim"].items()} for ad in KISLAR}}
    sinir = ["Sistem sayısı az: dilim başına 13–17. Küçük bir üstünlük varsa bu sınama onu göremez.", "2014–2020 kışları daha önce başka bir soru için görülmüştü; bütünüyle el değmemiş değildir.", "GEFS yeniden tahminleri haftada bir koşudur ve 11 üyelidir; her sabah ise ardışık günlerin koşuları birleşir ve üye sayısı en çok 93'e çıkar, bu sayım geçmişte aynen denenemedi. Ardışık günlerin bağımlılığı 3–7 gün aralıktan uzatılmıştır.",
             "GEFS arşivinde hedef penceresi 10. günden önce görülmez; 8–10. gün için karar ECMWF arşivindendir.", f"{kg['kis'][0]}–{kg['kis'][1]} kışlarında Türkiye'de {kg['sistem']} ayrı sistem var. GEFS arşivinde uzaklığa göre bunların ancak {min(x for x in kg['sayilan'].values() if x)}–{max(kg['sayilan'].values())} tanesi sayılabildi; kalanının günlerini gören koşu yok ve hiçbir yöntem için sayılmadı.",
             "Üye payı gerçekleşme sıklığı değildir.", f"Aday kuralının geçmiş sıklıkları bütün kışlardandır ve karar için kullanılmamıştır. İki arşiv aynı kışları paylaşır: tutan {kr['uzaklik']['11–17']['bes']['tuttu']} aday, {kr['uzaklik']['11–17']['bes']['sistem']} ayrı sisteme karşılık gelir.",
             "Sıradan oynaklığın büyüklüğü ve ERA5'in günlük değerden 00 UTC değerine çevrilmesi sınama kışlarını da içeren bütün kışlardan ölçüldü.", "Her gün beş bölgede çok sayıda hedefe bakılır: geçmiş koşuların üçte ikisinde en az bir aday sıradan oynaklığı aştı."]
    don = {}
    for b in o.BA[:5]:
        Z = [(z["tarih"], z["bolge"][b]) for z in X["zaman"] if "2027-01-15" <= z["tarih"] <= "2027-02-02" and z["bolge"][b]]
        h, z = max(Z, key=lambda q: (q[1]["pay"] - q[1]["olagan"], q[0]))
        don[b] = {"en_yuksek": {"merkez": h} | z, "bakilan_gun": len(Z), "son_hedef": Z[-1][0], "ayrilan_gun": sum(q["p"] < e.P_ADAY for _, q in Z), "aday": [r["kimlik"] for r in X["aday"] if r["bolge"] == b and "2027-01-13" <= r["hedef"]["merkez"] <= "2027-02-04"]}
    out = {"sema": 1, "uretim": kl["zaman"], "kilit": {k: ki[k] for k in ("zaman", "kod", "denenen_yeni", "denenen_eski", "secilen", "kural")}, "yontem_ad": AD, "gecti": any(q["gecti"] for b in (an, ik) for q in b["dilim"]), "duzey": "sessiz",
           "sinama": an | {"guvenilir": guv, "metin": metin, "sinir": sinir}, "ikinci": ik, "tam": {k: kl[k] for k in ("gefsr", "ecr", "bes")}, "bagimsiz_2021_2023": {k: ek_[k] for k in ("ec", "ge", "bes_ec", "bes_ge")},
           "oynaklik": ek_["oynaklik"], "aday_gecmisi": ag, "kirilim": kr, "uye_sayisi": ek_["uye"], "gelistirme": {"deneme": gl, "ozet": {k: go[k] for k in ("bes", "uzun")}}, "kasim": kasim(), "ocak15_subat2": don,
           "aralik_29": [{k: r.get(k) for k in ("kimlik", "bolge", "hedef", "vade", "ilk_gorulme", "uye", "toplam", "pay", "olagan", "siradan", "p", "durum", "duzey", "yeni_kosu_goruyor")} | {"gecmis": [[g["bilgi"], g["uye"], g["toplam"], g["pay"], g["p"]] for g in r["gecmis"]]} for r in X["aday"]]}
    Path("havadrm/analysis/erken7k.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    T, sn, dn = ek_["oynaklik"]["tablo"], list(OYN_SINIF), list(BOY)
    al = lambda k: np.array([[T.get(c, {}).get(d, {}).get(k, np.nan) for d in dn] for c in sn], "f4")
    np.savez_compressed("havadrm/data/erken7k.npz", sinif=np.array(sn), dilim=np.array(dn), sinir=np.array([BOY[d] for d in dn]), ic=al("ic"), r7=al("r7"), us=np.float32(US), p_aday=np.float32(e.P_ADAY), yakin=e.YAKIN,
                        aday=np.array([[[ag["gefsr"]["dilim"].get(d, {}).get(c, {}).get("bes", {}).get(k, np.nan) for k in ("aday", "tuttu", "sans")] for c in ("ayrik", "zayif")] for d in dn], "f4"), gecti=np.zeros(len(dn), bool), guvenilir=np.zeros(len(dn), bool))
    for s in metin:
        print("-", s)
    print("Kasım", out["kasim"]["ozet"])
    for b, q in don.items():
        print("15 Ocak–2 Şubat", b, q)



if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore", "Mean of empty slice|Degrees of freedom|All-NaN")
    k = sys.argv[1:] or ["ozet"]
    globals()[k[0]](*k[1:])
