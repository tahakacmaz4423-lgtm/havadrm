"""7K olaylarının arşivlere ve canlı koşulara uygulanması. Ağ yok; `.cache/7g`, `.cache/7i_ufuk`, `.cache/7j` okunur, `.cache/7k` yazılır. Tanımlar: `havadrm/analysis/olay7k.py`, donmuş hâli `.cache/7k/tanim_kilit.json`.

    python -m araclar.olay7k cikar [era e00 gefsr ge ecr ec]    alanlardan bölge bölge günlük ölçüler → seri_<arşiv>.npz (~5 dk)
    python -m araclar.olay7k canli_seri                         canlı koşular → seri_canli.npz (~1 dk)
    python -m araclar.olay7k era                                ERA5 yüzdelikleri ve olayları → olay_era.npz (~1 dk)
    python -m araclar.olay7k kilit                              tanımları dondurur (bir kez, tahmin olaylarından önce); sonra yalnız kodun aynı olup olmadığını yazar
    python -m araclar.olay7k model [gefsr ecr ge ec]            üye olayları → olay_<arşiv>.npz (~6 dk)
    python -m araclar.olay7k canli                              her canlı koşu ayrı → olay_canli_<kaynak>_<YYYYAAGGSS>.npz (~15 sn)
    python -m araclar.olay7k gercek [GÜN]                       olmuş canlı günler → olay_gercek_<GÜN>.npz (yalnız doğrulama)
    python -m araclar.olay7k denetle                            sıklık, haftada kaybolma, bilinen olaylar → havadrm/analysis/olay7k.json; canlı sayılar → havadrm/data/olay7k.npz (~15 sn)

BAŞVURU KIŞLARI (`ref_kis`)   2000–2013 koşularında model dağılımı ve olağan pay bu aralığın ÖBÜR kışlarından; 2014 ve sonrasında yalnız önceki kışlardan. Kilitli kış geliştirme kışlarına hiç girmez. Canlıda bütün yeniden tahmin kışları.
KAYNAĞIN BAŞVURUSU            gefsr → gefsr; ecr → ecr; ec → ecr (2019/20 sürümü); ge → gefsr (gerçek rüzgâr: ge'nin öbür kışları); canlı gefs → gefsr (gerçek rüzgâr: ge); canlı ifs → ecr (2026 sürümü sınanmadı); canlı aifs → ERA5'in kendi dağılımı, `sinandi` = False

MODEL DOSYASI  olay_{gefsr,ecr,ec,ge,canli_*,gercek_*}.npz; R koşu (canlıda 1), U üye, n = 36 vade (0. sıra koşunun 00 UTC anı; d. sıra D+d 00 UTC; 12/18 UTC koşusunda 0. gün ertesi 00 UTC), B = 8 bölge, T = 9 tür, C = 14 sınıf
  kosu [R] M8[D] (0. gün), kis [R], vade [36], bolge [8], tur [9], sinif [14], blok_tur [3]
  p_soguk, p_hafta, sapma [R, U, 36, 8] int16, 0,01'lik, eksik −32768: soğuk yüzdeliği (0–100), o gün BAŞLAYAN 7 günün yüzdeliği, kayması düzeltilmiş 850 hPa sapması (°C; `Era.C`nin ısınmayı izleyen normaline göre, 1991–2020'ye göre değil)
  bayrak [R, U, 36, 8] uint16: i. bit `tur[i]`, 9. bit kuvvetli soğuk (yüzdelik ≤ 5). Bitin 0 olması "yok ya da eksik" demektir; eksik için p_soguk'a ya da pencere −1'e bakılır
  pencere [R, U, 36, 8, 14] int8: 1 = sınıfın olayı d−2..d+2'de başlıyor, 0 = başlamıyor, −1 = pencerenin bir günü görülemiyor (olay açık uçluysa başlangıç sayılmaz)
  pay, olagan [R, 36, 8, 14] %: üye payı ve modelin aynı mevsim ve vadedeki olağan payı (takvimde ±30 gün koşular, ±2 gün vade)
  blok [R, U, 36, 3] int8 (1 en az beş günlük blokajın içinde, 0 değil, −1 alan yok); blok_pay, blok_olagan [R, 36, 3, 2] % ([..., 0] kuruluş, [..., 1] çözülme, aynı 5 günlük pencere)
  o_* olay dökümü (satır başına bir olay): kosu_no, uye (sıra), ve `olay7k.olaylar`ın sütunları; ilk/tepe/son vade sırasıdır
  canlıda ayrıca: kaynak, kosu_ad, sinandi, olagan_kaynak, sabah_son (kesimde yayımlanmış son vade; araştırma günlerinde D günü 12 UTC varsayıldı; sonrasını o gün bilinmiş saymayın)
  gefsr'de 0, 2, 4, 6. günler yoktur: soğuk ve pencere ancak 10. günden (pencere için) güvenle okunur; 24 ve 48 saatlik düşüşler 9. günden

ERA5 DOSYASI  olay_era.npz; önek `u_`: 1960–2023 günlük ortalamalardan 00 UTC'ye çevrilmiş uzun kayıt; `a_`: 2000–Ocak 2023 gerçek 00 UTC anları (TAHMİNLERİN GERÇEĞİ BUDUR)
  <önek>gun, kis [gün]; t850, sapma, hafta, p_<ölçü>, m_<ham ölçü> [gün, 8] (float32); bayrak [gün, 8]; pencere [gün, 8, 14]; a_blok, a_blok_kur, a_blok_coz [gün, 3]
  <önek>o_*: olaylar (ilk_t, tepe_t, son_t tarih; kis, kis_ici: kasım–mart); <önek>s_*: asil soğuk SİSTEMLERİ (bolge, kis, ilk_t, tepe_t, son_t, olay, uzun, yuzde, siddet, kuvvetli, kaybolur, takvimde_kaybolur, kis_ici)
  normal_kis [K], normal [K, 6, 8]: `olay7k.normal(normal[i], gun, normal_kis[i])` o kışın normali, °C
havadrm/data/olay7k.npz  normal [6, 8] (kış 2027), gun ve esik, esik_hafta [gün, 2, 8] (°C sapma; sıra: %5, %10), olagan_kosu, olagan [koşu günü, 36, 8, 14], ERA5 sistem tabloları (`u_s_*`, `a_s_*`)
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import NamedTuple

import numpy as np

from araclar import canli7i as cn, sinama7g as s7g, sinama7i as s7i
from havadrm.analysis import durum7i as d7, olay7k as o, rejim7j as r, ufuk7i as u

KOK = Path(".cache/7k")
UFUK = Path(".cache/7i_ufuk")
G1 = np.timedelta64(1, "D")
N = 36                                                                   # vade ekseni 0..35
LOO = (2000, 2013)                                                       # geliştirme kışları: model dağılımı bu aralığın öbür kışlarından


class Sabah(NamedTuple):
    """Tek sabahın bağlamı (`havadrm.sabah35.takip` kurar): yalnız o günün koşuları okunur, çıktı o günün klasörüne yazılır, kesimden sonra yayımlanan vade görülmez."""
    gun: str
    kesim: str
    yer: Path
    kosu: tuple                                                          # (kaynak, "YYYYAAGGSS", 0. gün, kesimde yayımlanmış son vade)


SABAH: Sabah | None = None                                               # None: araştırma günleri, bütün canlı koşular `.cache/7k` altında


def yer() -> Path:
    return SABAH.yer if SABAH else KOK


def olay_dosya(k: str, t: str) -> Path:
    return yer() / f"olay_canli_{k}_{t}.npz"




def gun_(p) -> np.datetime64:
    a = Path(p).name[:8]
    return np.datetime64(f"{a[:4]}-{a[4:6]}-{a[6:]}")


def ref_kis(w: int, W: np.ndarray) -> np.ndarray:
    """Kış w'nin model dağılımına girebilen satırlar: geliştirmede LOO aralığının öbür kışları, sonrasında yalnız önceki kışlar. Kilitli kış geliştirmeye hiç girmez."""
    return (W >= LOO[0]) & (W <= LOO[1]) & (W != w) if w <= LOO[1] else W < w


# --- blokaj için 500 hPa kayması ---------------------------------------------------------------------------

def blok_kayma(ars: str) -> dict[int, np.ndarray]:
    """{kış: [35, 25, 89]} yeniden tahmin ortalamasının ERA5'ten farkı (250 katsayılık düzgün taban), `ref_kis` kışlarından; anahtar 0: bütün kışlar."""
    from araclar.denetim7j import alana
    L = [np.load(p) for p in sorted((UFUK / "ogren" / ars).glob("*.npz"))]
    D, F = np.concatenate([q["kosu"] for q in L]), np.concatenate([q["z500"].mean(1) for q in L])
    with np.load(UFUK / "ogren/e00.npz") as z:
        j = np.searchsorted(z["gun"], D[:, None] + np.arange(1, 36))
        F = s7i.ara_gun(F - z["z500"][j], 1)
    ok, W = np.isfinite(F).all((1, 2)), u.kis(D)
    F, W = F[ok], W[ok]
    return {w: alana(s7i.kayma(F[m], W[m])) for w in [*range(2000, 2024), 0] for m in [ref_kis(w, W) if w else W > 0]}


_G = {}


def _hazir() -> dict:
    if not _G:
        V = r.yukle()
        kl = dict(np.load(".cache/7j/rejim_klim.npz"))
        _G.update(oro=V.oro, V=V, nz={int(w): kl["n_z500"][i] for i, w in enumerate(kl["kis"])}, kay=dict(np.load(KOK / "blok_kayma.npz")))
    return _G


def _blok(z: np.ndarray, D: np.datetime64, ref: str | None, canli: bool = False) -> np.ndarray:
    """z [üye, 36, 25, 89] ham; ref: kaymanın arşivi ya da None."""
    G, w = _hazir(), int(u.kis(D))
    g = D + np.arange(N)
    n = np.tensordot(u.harmonik(g), G["nz"][w if w in G["nz"] else max(G["nz"])], 1).astype("f4")
    if ref:
        k = G["kay"][f"{ref}_{0 if canli else w}"]
        z = z - np.concatenate([k[:1] * 0, k])
    return o.bloklar(z.astype("f4"), n)


# --- arşivlerden günlük ölçüler ------------------------------------------------------------------------------

def _era(p: Path) -> dict:
    E = d7.oku(p, ("gun", "z500", "t850", "msl", "tp"))
    X = {a: u.b_kes(E[a]) for a in ("z500", "t850", "msl")}
    y = E["tp"].astype("f4")
    X["yagis"] = np.concatenate([np.full_like(y[:1], np.nan), y[:-1]])   # G'nin yağışı G+1 00 UTC'de biter
    return {"gun": np.asarray(E["gun"], "M8[D]")} | o.olc(X, _hazir()["oro"])


def _e00(p: Path) -> dict:
    with np.load(p) as z:
        X = {a: s7g.ac(z, a) for a in ("z500", "t850", "msl", "u850", "v850")}
        return {"gun": z["gun"].astype("M8[D]")} | o.olc(X, _hazir()["oro"])


def _gefsr(p: Path) -> dict:
    with np.load(p) as z:
        X = {a: s7g.ac(z, a) for a in ("z500", "t850", "msl")}
        y = z["yagis"].astype("f4") / 100
        y[z["yagis"] == -32768] = np.nan
    Y = np.full((11, 35, 25, 89), np.nan, "f4")
    Y[:3, 10:] = y
    X = {a: np.concatenate([np.full_like(x[:, :1], np.nan), x], 1) for a, x in (X | {"yagis": Y}).items()}
    q = o.olc(X, _hazir()["oro"])
    return {"kosu": np.array([gun_(p)])} | {a: x[None] for a, x in q.items()}


def _ecm(p: Path) -> dict:
    """ec, ge (tek koşu) ve ecr (20 koşu)."""
    ars, L = p.parent.name, []
    ref = {"ec": "ecr", "ecr": "ecr", "ge": "gefsr"}[ars]
    with np.load(p) as z:
        X = {a: s7g.ac(z, a) for a in ("z500", "t850", "u850", "v850")}
        D = z["kosu"].astype("M8[D]") if "kosu" in z.files else np.array([gun_(p)])
    if ars != "ecr":
        X = {a: x[None] for a, x in X.items()}
    for i, d in enumerate(D):
        Q = {a: x[i] for a, x in X.items()}
        L.append(o.olc(Q, _hazir()["oro"]) | {"blok": _blok(Q["z500"], d, ref)})
    return {"kosu": D} | {a: np.stack([q[a] for q in L]) for a in L[0]}


def cikar(*ars: str) -> None:
    """Alanlardan günlük ölçüler → `.cache/7k/seri_<arşiv>.npz`."""
    KOK.mkdir(exist_ok=True)
    if not (KOK / "blok_kayma.npz").exists():
        np.savez(KOK / "blok_kayma.npz", **{f"{a}_{w}": x for a in ("gefsr", "ecr") for w, x in blok_kayma(a).items()})
    K7 = s7g.KOK
    IS = {"era": (_era, sorted((UFUK / "era").glob("*.npz"))), "e00": (_e00, sorted((K7 / "era").glob("[es]*.npz"))), "gefsr": (_gefsr, sorted((UFUK / "gefsr").glob("*.npz"))),
          **{a: (_ecm, sorted((K7 / a).glob("*.npz"))) for a in ("ge", "ecr", "ec")}}
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        for a in ars or IS:
            L = list(ex.map(*IS[a]))
            X = {k: np.concatenate([q[k] for q in L]) for k in L[0]}
            if a == "gefsr":
                with np.load(".cache/7j/rejim_gefsr.npz") as z:          # blokaj 7J'de hesaplandı
                    assert (z["kosu"] == X["kosu"]).all()
                    t = [list(z["tur"]).index(b) for b in o.BLOK]
                    v = z["suren"][..., t].astype("i1")
                    v[~np.isfinite(z["s"][..., t])] = -1
                X["blok"] = np.concatenate([np.full_like(v[:, :, :1], -1), v], 2)
            if a == "e00":
                with np.load(".cache/7j/rejim_era00.npz") as z:
                    i = np.minimum(np.searchsorted(z["gun"], X["gun"]), len(z["gun"]) - 1)
                    X["blok"] = np.where((z["gun"][i] == X["gun"])[:, None], z["suren"][i][:, [list(z["tur"]).index(b) for b in o.BLOK]], -1).astype("i1")
            np.savez(KOK / f"seri_{a}.npz", **X)
            print(a, {k: x.shape for k, x in X.items()}, flush=True)



# --- canlı koşular --------------------------------------------------------------------------------------------

def canli_kosular() -> list[tuple[str, str, np.datetime64]]:
    """[(kaynak, koşu "YYYYAAGGSS", 0. gün)]: arşivdeki bütün canlı koşular, sabah adımında yalnız o günün koşuları. 12 ve 18 UTC koşularında 0. gün ertesi 00 UTC'dir."""
    if SABAH:
        return [q[:3] for q in SABAH.kosu]
    ad = {p.name.split(".")[0] for p in (s7g.KOK / "canli").glob("*.npz")} | {f"{p.stem}00" for p in (UFUK / "canli").glob("*/gefs_*.npz")}
    out = []
    for a in sorted(ad):
        k, t = a.split("_")
        d = gun_(t) + (G1 if t[8:] in ("12", "18") else 0 * G1)
        out.append((k, t, d))
    return out


def gefs_dosyalari(t: str) -> list[Path]:
    """Bir GEFS koşusunun gün klasörlerindeki kayıtları. Sabah adımında yalnız o günün klasörü: başka günün klasöründe aynı koşunun kesimden sonra gelmiş günleri olabilir."""
    return sorted((UFUK / "canli").glob(f"{SABAH.gun if SABAH else '*'}/gefs_{t[:8]}.npz"))


def canli_oku(k: str, t: str) -> dict[str, np.ndarray]:
    """Bir canlı koşunun ham alanları [üye, 36, 25, 89], °C, hPa, m, m/s, mm; olmayan gün NaN."""
    X, p = {}, s7g.KOK / "canli" / f"{k}_{t}.npz"
    for q in (p, p.with_suffix(".msl.npz")):
        if q.exists():
            with np.load(q) as z:
                X |= {a: z[a] for a in z.files if a in ("z500", "t850", "msl", "u850", "v850")}
    if X:
        X["t850"] = X["t850"] - 273.15
        if "msl" in X:
            X["msl"] = X["msl"] / 100
    c = gefs_dosyalari(t) if k == "gefs" else []
    if c:                                                                # aynı koşu iki klasördeyse yenisi daha çok gün taşır
        Z = max((cn.oku(q) for q in c), key=lambda z: np.isfinite(z["t850"]).all((0, 2, 3)).sum())
        ek = lambda x: np.concatenate([np.full_like(x[:, :1], np.nan), x], 1)
        X = {a: ek(Z[a]) for a in ("z500", "t850", "msl")} | {a: x for a, x in X.items() if np.isfinite(x[:, 1:]).any()} | {"yagis": ek(Z["yagis"])}
    n = X["t850"].shape[1]
    X = {a: np.concatenate([x, np.full((len(x), N - n, *x.shape[2:]), np.nan, "f4")], 1).astype("f4") for a, x in X.items()}
    if SABAH:
        son = next(q[3] for q in SABAH.kosu if q[:2] == (k, t))
        for x in X.values():
            x[:, son + 1:] = np.nan
    return X


def canli_olc(k: str, t: str, d: np.datetime64) -> dict[str, np.ndarray]:
    X = canli_oku(k, t)
    return o.olc(X, _hazir()["oro"]) | {"blok": _blok(X["z500"], d, {"gefs": "gefsr", "ifs": "ecr", "aifs": None}[k], True)}


def canli_seri() -> None:
    """Canlı koşuların günlük ölçüleri → `.cache/7k/seri_canli.npz` (anahtar "<kaynak>_<koşu>/<ölçü>")."""
    out = {}
    for k, t, d in canli_kosular():
        q = canli_olc(k, t, d)
        out |= {f"{k}_{t}/{a}": x for a, x in q.items()}
        print(k, t, d, {a: int(np.isfinite(x).all((0, 2)).sum()) for a, x in q.items() if a != "blok"}, flush=True)
    np.savez(KOK / "seri_canli.npz", **out)


# --- yüzdelikler -----------------------------------------------------------------------------------------------

AN_REF = ("dusus24", "dusus48", "oluk", "siklon", "siklon500", "kuzey", "kuzey_t")      # dağılımı 00 UTC anlarından okunan ölçüler: günlük ortalama bunları düzleştirir
OLCU = (*[t for t in o.TU if t != "yagis_soguk"], "yagis", "hafta")


class Era:
    """ERA5: 00 UTC'ye çevrilmiş uzun kayıt (1960–2022, `u_`) ve 00 UTC anları (2000–Ocak 2023, `a_`); kış başına normal."""

    def __init__(self):
        self.E, self.A = dict(np.load(KOK / "seri_era.npz")), dict(np.load(KOK / "seri_e00.npz"))
        self.T = o.an_benzet(self.E["gun"], self.E["t850"], self.A["gun"], self.A["t850"]).astype("f8")
        self.g, self.K = self.E["gun"], u.kis(self.E["gun"])
        i = np.minimum(np.searchsorted(self.g, self.A["gun"]), len(self.g) - 1)
        self.A["yagis"] = np.where((self.g[i] == self.A["gun"])[:, None], self.E["yagis"][i], np.nan).astype("f4")      # 00 UTC kaydında yağış yok; günlük toplam zaten 00 UTC'den 00 UTC'yedir
        self.C = {w: o.normal_kur(self.g, self.T, w) for w in range(self.K.min(), 2028)}

    def sapma(self, T: np.ndarray, gun: np.ndarray, w: int) -> np.ndarray:
        """T [..., gün, bölge]; gun [gün] (ya da [koşu, gün], T [koşu, üye, gün, bölge])."""
        n = o.normal(self.C[w], gun, w)
        return (T - (n[:, None] if np.ndim(gun) == 2 else n)).astype("f4")


def _diz(M: dict, A: np.ndarray, gun: np.ndarray | None = None) -> dict:
    """`tersine`; kesintisiz olmayan gün ekseninde (kışlar art arda) farklar ve haftalar kesintiyi aşmaz."""
    if gun is None:
        return o.tersine(M, A)
    P = np.split(np.arange(len(gun)), np.flatnonzero(np.diff(gun).astype(int) != 1) + 1)
    L = [o.tersine({a: M[a][i] for a in ("oluk", "siklon", "siklon500", "vk", "vt", "yagis")}, A[i]) if len(i) > 7 else {t: np.full((len(i), A.shape[1]), np.nan) for t in OLCU} for i in P]
    return {t: np.concatenate([q[t] for q in L]) for t in L[0]}


def era_yuzde(E: Era, an: bool) -> tuple[dict, np.ndarray]:
    """Gün gün yüzdelikler {ölçü: [gün, bölge]} ve sapma. Dağılım takvimde ±`YARI_ERA` gün: uzun kayıtta önceki 30 kış (baştaki 30 kış kendi aralarında, o kış dışarıda); 00 UTC anlarında sıcaklık uzun kayıttan, öbür ölçüler `ref_kis` kışlarının anlarından."""
    M = E.A if an else E.E
    g, T = M["gun"], (E.A["t850"] if an else E.T)
    K = u.kis(g)
    P, S = {t: np.full((len(g), len(o.BA)), np.nan, "f4") for t in OLCU}, np.full((len(g), len(o.BA)), np.nan, "f4")
    for w in np.unique(K):
        q = np.flatnonzero(K == w)
        X = _diz({a: M[a][q] for a in o.HAM}, E.sapma(T[q], g[q], w), g[q])
        S[q] = X["soguk"]
        son = min(max(w - 1, E.K.min() + o.NORMAL_KIS - 1), E.K.max())
        m = (E.K > son - o.NORMAL_KIS) & (E.K <= son) & (E.K != w)
        R = _diz({a: E.E[a][m] for a in o.HAM}, E.sapma(E.T[m], E.g[m], w), E.g[m])
        RA, ma = None, ref_kis(w, K) if an else None
        if an:
            RA = _diz({a: M[a][ma] for a in o.HAM}, E.sapma(T[ma], g[ma], w), g[ma])
        for t in OLCU:
            Y, gy = (RA[t], g[ma]) if an and t in AN_REF else (R[t], E.g[m])
            if not np.isfinite(Y).any():
                continue
            for i, d in enumerate(q):
                c = o.takvim(gy, g[d:d + 1]) <= o.YARI_ERA
                for b in range(len(o.BA)):
                    P[t][d, b] = o.sira(X[t][i, b:b + 1], Y[c, b])[0]
    return P, S


KOY = 1e6


def _toplu_sira(x: np.ndarray, S: np.ndarray) -> np.ndarray:
    """x [n, bölge], S [m, bölge] → yüzdelik; bölgeler tek sıralı dizide aranır (`olay7k.sira` ile aynı sonuç)."""
    S = np.sort(S.astype("f8"), 0)
    nb = S.shape[1]
    k = np.isfinite(S).sum(0)
    if k.max() < 100:
        return np.full(x.shape, np.nan, "f4")
    kay = np.arange(nb) * KOY
    duz = np.concatenate([S[:k[b], b] + kay[b] for b in range(nb)])
    bas = np.concatenate([[0], np.cumsum(k)[:-1]])
    y = np.where(np.isfinite(x), x, 0).astype("f8") + kay
    p = 50 * (np.searchsorted(duz, y, "left") + np.searchsorted(duz, y, "right") - 2 * bas) / np.maximum(k, 1)
    return np.where(np.isfinite(x) & (k >= 100), p, np.nan).astype("f4")


def model_yuzde(E: Era, Q: dict, D: np.ndarray, R: dict, DR: np.ndarray, canli: bool = False, olcu=OLCU) -> tuple[dict, np.ndarray]:
    """Q ölçüleri [koşu, üye, 36, 8], D koşu günleri; R, DR modelin yeniden tahminleri (aynı biçim) → {ölçü: yüzdelik}, kayması düzeltilmiş sapma. canli: bütün kışlar başvurudur."""
    W, WR, g, gr = u.kis(D), u.kis(DR), D[:, None] + np.arange(N), DR[:, None] + np.arange(N)
    P, S = {t: np.full(Q["t850"].shape, np.nan, "f4") for t in OLCU}, np.full(Q["t850"].shape, np.nan, "f4")
    for w in np.unique(W):
        q = np.flatnonzero(W == w)
        m = np.flatnonzero(WR != w if canli else ref_kis(w, WR))
        X = o.tersine({a: Q[a][q] for a in o.HAM}, E.sapma(Q["t850"][q], g[q], w))
        Y = o.tersine({a: R[a][m] for a in o.HAM}, E.sapma(R["t850"][m], gr[m], w))
        for i, r_ in enumerate(q):
            c = o.takvim(DR[m], D[r_:r_ + 1]) <= o.YARI_MODEL
            for t in olcu:
                y = Y[t][c]
                if not np.isfinite(y).any() or not np.isfinite(X[t][i]).any():
                    continue
                for d in range(N):
                    x = X[t][i][:, d]
                    if np.isfinite(x).any():
                        h = y[:, :, max(0, d - o.YARI_VADE):d + o.YARI_VADE + 1].reshape(-1, len(o.BA))
                        P[t][r_][:, d] = _toplu_sira(x, h)
                        if t == "soguk":
                            S[r_][:, d] = x - np.nanmean(h, 0)
    return P, S


def _oku(a: str) -> dict:
    return dict(np.load(KOK / f"seri_{a}.npz"))


# --- olay dosyaları ----------------------------------------------------------------------------------------------

def _dok(P: dict, M: dict, S: np.ndarray, g: np.ndarray) -> tuple[dict, np.ndarray, np.ndarray]:
    """[koşu, üye, gün, bölge] → (olay dökümü: dizi yerine kosu_no ve uye, kayan [koşu, üye, gün, bölge, sınıf], günlük bayraklar [koşu, üye, gün, bölge] uint16)."""
    R_, U = S.shape[:2]
    duz = lambda x: x.reshape(-1, *x.shape[2:])
    P, M = {a: duz(x) for a, x in P.items()}, {a: duz(M[a]) for a in o.HAM}
    Sd = duz(S)
    pzt = np.repeat((g.astype(int) + 3) % 7 == 0, U, 0)
    H = o.tersine(M, Sd)["hafta"]
    O = o.olaylar(P, M, Sd, H, pzt)
    B = o.baslangic(O, len(Sd), S.shape[2])
    K = o.kayan(B, o.bakilir(P, M)).reshape(R_, U, *B.shape[1:])
    O = {"kosu_no": (O["dizi"] // U).astype("i2"), "uye": (O["dizi"] % U).astype("i2")} | {k: v for k, v in O.items() if k != "dizi"}
    V, _ = o.bayrak(P, M)
    bit = sum((V[..., i].astype("u2") << i) for i in range(len(o.TU))) + ((P["soguk"] <= o.KUVVETLI_Y).astype("u2") << len(o.TU))
    return O, K, bit.astype("u2").reshape(R_, U, *bit.shape[1:])


def olagan(D: np.ndarray, DR: np.ndarray, pay: np.ndarray, canli: bool = False, ayni: bool = False) -> np.ndarray:
    """Modelin olağan payı [koşu, 36, ...]: `ref_kis` kışlarının takvimde ±30 gün içindeki koşularında aynı vadenin (±2 gün) ortalama payı."""
    W, WR = u.kis(D), u.kis(DR)
    out = np.full((len(D), *pay.shape[1:]), np.nan, "f4")
    for i, d in enumerate(D):
        m = (o.takvim(DR, D[i:i + 1]) <= o.YARI_MODEL) & ((WR != W[i]) if canli else ref_kis(W[i], WR))
        if not m.any():
            continue
        x = pay[m]
        for k in range(N):
            y = x[:, max(0, k - o.YARI_VADE):k + o.YARI_VADE + 1]
            n = np.isfinite(y).sum((0, 1))
            with np.errstate(invalid="ignore", divide="ignore"):
                out[i, k] = np.where(n > 0, np.nansum(y, (0, 1)) / n, np.nan)
    return out


ORTAK = {"bolge": np.array(o.BA), "tur": np.array(o.TU), "sinif": np.array(o.SINIF), "blok_tur": np.array(o.BLOK), "vade": np.arange(N)}


def _i2(x: np.ndarray) -> np.ndarray:
    """0,01'lik int16; eksik −32768."""
    return np.where(np.isfinite(x), np.clip(np.rint(np.nan_to_num(x) * 100), -32767, 32767), -32768).astype("i2")


def _yaz(ad: str, D: np.ndarray, P: dict, S: np.ndarray, M: dict, blok: np.ndarray, ref: tuple | None, ek: dict | None = None, canli: bool = False) -> tuple:
    g = D[:, None] + np.arange(N)
    O, K, bit = _dok(P, M, S, g)
    pay = np.stack([o.pencere_pay(k) for k in K])
    b = blok.reshape(-1, *blok.shape[2:])
    kur, coz = o.blok_gecis(b)
    gor = (b >= 0) & np.concatenate([np.zeros_like(b[:, :1], bool), b[:, :-1] >= 0], 1)
    bp = np.stack([np.stack([o.pencere_pay(k) for k in o.kayan(x, gor).reshape(*blok.shape)]) for x in (kur, coz)], -1)
    # olağan: bu arşivin kendisi başvuruysa kendi payları
    DR, rp, rb = (D, pay, bp) if ref is None else ref
    ol, bo = olagan(D, DR, rp, canli), olagan(D, DR, rb, canli)
    np.savez(yer() / f"olay_{ad}.npz", kosu=D, kis=u.kis(D), p_soguk=_i2(P["soguk"]), sapma=_i2(S), p_hafta=_i2(P["hafta"]), bayrak=bit, pencere=np.where(np.isfinite(K), K, -1).astype("i1"), pay=pay, olagan=ol, blok=blok, blok_pay=bp, blok_olagan=bo,
             **ORTAK, **(ek or {}), **{f"o_{k}": v for k, v in O.items()})
    print(ad, "koşu", len(D), "olay", len(O["ilk"]), flush=True)
    return D, pay, bp


def kod_ozeti() -> str:
    """Olay tanımlarını taşıyan çekirdeğin özeti (açıklamalar ve boşluklar dışında)."""
    import ast
    import hashlib
    t = ast.parse(Path(o.__file__).read_text())
    for n in ast.walk(t):
        if isinstance(n, (ast.FunctionDef, ast.Module)) and ast.get_docstring(n) is not None:
            n.body = n.body[1:] or [ast.Pass()]
    return hashlib.sha256(ast.dump(t).encode()).hexdigest()


def kilit() -> None:
    """Tanımları dondurur: `.cache/7k/tanim_kilit.json`. Yalnız ERA5 sıklıkları görülmüştür; tahmin dosyaları daha yazılmamış olmalıdır. Varsa üzerine yazmaz."""
    from datetime import datetime, timezone
    h = KOK / "tanim_kilit.json"
    if h.exists():
        q = json.loads(h.read_text())
        print("kilit var:", q["zaman"], "kod aynı" if q["kod"] == kod_ozeti() else "KOD DEĞİŞMİŞ")
        return
    if any((KOK / f"olay_{a}.npz").exists() for a in ("gefsr", "ecr", "ec", "ge")):
        raise SystemExit("tahmin olayları kilitten önce yazılmış")
    ayar = {k: getattr(o, k) for k in ("SOGUK_Y", "KUVVETLI_Y", "YAGIS_Y", "BOSLUK", "SISTEM_ARA", "YARI_PENCERE", "NORMAL_KIS", "YARI_ERA", "YARI_MODEL", "YARI_VADE", "KIS_AY", "KAPALI", "KM_SIKLON", "YUKSEK")}
    h.write_text(json.dumps({"zaman": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kod": kod_ozeti(), "gorulen": "yalnız ERA5 olay sıklıkları (1960–2022 ve 2000–2023); hiçbir tahminin becerisi, hiçbir üyenin olay payı görülmedi",
                             "ayar": ayar, "bolge": o.BOLGE, "tur": o.TUR, "sinif": o.SINIF, "tanim": o.__doc__, "isinma_secimi": "Kış başına normal için yedi biçim yalnız ERA5'te kıyaslandı (20/30/40 önceki kış, ısınma eğimiyle ve eğimsiz); 30 kış + doğrusal eğim soğuk gün payını 2001–2022'de %10'a en yakın verdi"}, ensure_ascii=False, indent=1))
    print(h.read_text()[:300])


def _is_model(ad: str) -> None:
    E = Era()
    Q = _oku(ad)
    D = Q["kosu"].astype("M8[D]")
    i = np.argsort(D)
    Q, D = {a: x[i] for a, x in Q.items()}, D[i]
    if ad in ("gefsr", "ecr"):
        P, S = model_yuzde(E, Q, D, Q, D)
    else:
        R = _oku({"ec": "ecr", "ge": "gefsr"}[ad])
        P, S = model_yuzde(E, Q, D, R, R["kosu"].astype("M8[D]"))
        if ad == "ge":                                                   # yeniden tahminde rüzgâr yok: gerçek rüzgârın dağılımı işletme koşularının öbür kışlarından
            P["kuzey"] = model_yuzde(E, Q, D, Q, D, True, ("kuzey",))[0]["kuzey"]
    ref = None
    if ad in ("ec", "ge"):
        with np.load(KOK / f"olay_{ {'ec': 'ecr', 'ge': 'gefsr'}[ad] }.npz") as z:
            ref = z["kosu"], z["pay"], z["blok_pay"]
    _yaz(ad, D, P, S, Q, Q["blok"], ref)


def model(*ad: str) -> None:
    """gefsr ve ecr birlikte, sonra ec ve ge (olağan paylarını onlardan alırlar)."""
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        for grup in (("gefsr", "ecr"), ("ge", "ec")):
            list(ex.map(_is_model, [a for a in grup if not ad or a in ad]))


def era() -> None:
    """ERA5 olayları → `.cache/7k/olay_era.npz`; önekler `u_` (uzun kayıt) ve `a_` (00 UTC anları)."""
    E, Z = Era(), {}
    for on, an in (("u_", False), ("a_", True)):
        M = E.A if an else E.E
        g = M["gun"]
        P, S = era_yuzde(E, an)
        kes = np.split(np.arange(len(g)), np.flatnonzero(np.diff(g).astype(int) != 1) + 1)
        n = max(len(i) for i in kes)                                     # kışlar ayrı dizilerdir; kısa kış NaN ile uzatılır
        yay = lambda x: np.stack([np.concatenate([x[i], np.full((n - len(i), *x.shape[1:]), np.nan, "f4")]) for i in kes])
        gg = np.stack([g[i[0]] + np.arange(n) for i in kes])
        Pd, Md, Sd = {a: yay(x) for a, x in P.items()}, {a: yay(M[a]) for a in o.HAM}, yay(S)
        pzt = (gg.astype(int) + 3) % 7 == 0
        H = o.tersine(Md, Sd)["hafta"]
        O = o.olaylar(Pd, Md, Sd, H, pzt)
        for k in ("ilk", "tepe", "son"):
            O[f"{k}_t"] = gg[O["dizi"], O[k]]
        O["kis"] = u.kis(O["ilk_t"])
        ay = O["ilk_t"].astype("M8[M]").astype(int) % 12 + 1
        O["kis_ici"] = np.isin(ay, o.KIS_AY)
        Z |= {f"{on}o_{k}": v for k, v in O.items() if k not in ("ilk", "tepe", "son", "dizi")}
        Z |= {f"{on}s_{k}": v for k, v in sistem_tablo(O).items()}
        B = o.baslangic(O, len(kes), n)
        K = o.kayan(B, o.bakilir(Pd, Md))
        sec = np.concatenate([np.full(len(i), j) for j, i in enumerate(kes)]), np.concatenate([np.arange(len(i)) for i in kes])
        V, _ = o.bayrak(P, M)
        bit = sum((V[..., i].astype("u2") << i) for i in range(len(o.TU))) + ((P["soguk"] <= o.KUVVETLI_Y).astype("u2") << len(o.TU))
        Z |= {f"{on}gun": g, f"{on}kis": u.kis(g), f"{on}p_soguk": P["soguk"], f"{on}sapma": S, f"{on}p_hafta": P["hafta"], f"{on}hafta": H[sec], f"{on}bayrak": bit.astype("u2"), f"{on}pencere": np.where(np.isfinite(K[sec]), K[sec], -1).astype("i1")}
        Z |= {f"{on}p_{t}": P[t] for t in OLCU if t not in ("soguk", "hafta")} | {f"{on}m_{a}": M[a] for a in o.HAM if a != "t850"} | {f"{on}t850": (E.A["t850"] if an else E.T).astype("f4")}
        if an:
            Z["a_blok"] = M["blok"]
            kur, coz = o.blok_gecis(M["blok"][None])
            Z["a_blok_kur"], Z["a_blok_coz"] = kur[0], coz[0]
        print(on, len(g), "gün", len(O["ilk"]), "olay", len(Z[f"{on}s_bolge"]), "sistem", flush=True)
    np.savez(KOK / "olay_era.npz", normal_kis=np.array(list(E.C)), normal=np.stack(list(E.C.values())).astype("f8"), **{k: v for k, v in ORTAK.items() if k != "vade"}, **Z)


def sistem_tablo(O: dict) -> dict:
    """Asil soğuk olaylardan bağımsız sistemler: bolge, kis, ilk_t, tepe_t, son_t, olay (sayısı), uzun, yuzde, siddet, kuvvetli, kaybolur (bütün asil olayları haftalıkta kayboluyor), takvimde_kaybolur, kis_ici."""
    m = np.flatnonzero(O["asil"])
    anah = np.stack([O["bolge"][m].astype(int), O["dizi"][m].astype(int), O["sistem"][m].astype(int)], 1)
    _, i, t = np.unique(anah, axis=0, return_index=True, return_inverse=True)
    t, n = t.ravel(), len(i)
    ek = lambda f_, x, ilk: (lambda a: (f_.at(a, t, x), a)[1])(np.full(n, ilk, x.dtype))
    son = lambda x: ek(np.maximum, x, x.min())
    bas = lambda x: ek(np.minimum, x, x.max())
    y = bas(O["yuzde"][m])
    sd = bas(O["siddet"][m])
    tepe = np.full(n, np.datetime64("NaT"), "M8[D]")
    es = O["siddet"][m] == sd[t]
    tepe[t[es]] = O["tepe_t"][m][es]
    return {"bolge": O["bolge"][m][i], "kis": O["kis"][m][i], "ilk_t": bas(O["ilk_t"][m]), "tepe_t": tepe, "son_t": son(O["son_t"][m]), "olay": np.bincount(t, minlength=n), "uzun": son(O["uzun"][m]), "yuzde": y, "siddet": sd,
            "kuvvetli": y <= o.KUVVETLI_Y, "kaybolur": bas(O["kaybolur"][m]), "takvimde_kaybolur": bas(O["takvimde_kaybolur"][m]), "kis_ici": O["kis_ici"][m][i]}


def canli() -> None:
    """Canlı koşular → `olay_canli_<kaynak>_<koşu>.npz`; her koşu ayrı. GEFS bütün GEFS yeniden tahminlerine, IFS ECMWF yeniden tahminlerine (2019/20 sürümü), AIFS ERA5'in kendi dağılımına göre okunur (yeniden tahmini yoktur: sınanmamış)."""
    E, L = Era(), canli_kosular()
    Q = {f"{k}_{t}/{a}": x for k, t, d in L for a, x in canli_olc(k, t, d).items()} if SABAH else dict(np.load(KOK / "seri_canli.npz"))
    R = {k: _oku(a) for k, a in (("gefs", "gefsr"), ("ifs", "ecr"), ("ge", "ge")) if (KOK / f"seri_{a}.npz").exists()}      # ge yalnız gerçek rüzgârın yüzdeliği içindir; takip onu göstermez, tohumda yoktur
    ref = {}
    for k, a in (("gefs", "gefsr"), ("ifs", "ecr")):
        with np.load(KOK / f"olay_{a}.npz") as z:
            ref[k] = z["kosu"], z["pay"], z["blok_pay"]
    for k, t, d in L:
        X = {a: Q[f"{k}_{t}/{a}"][None] for a in (*o.HAM, "blok")}
        D = np.array([d])
        if k == "aifs":
            P, S = era_dagilimi(E, X, D)
        else:
            P, S = model_yuzde(E, X, D, R[k], R[k]["kosu"].astype("M8[D]"), True)
            if k == "gefs" and "ge" in R and np.isfinite(X["vk"]).any():
                P["kuzey"] = model_yuzde(E, X, D, R["ge"], R["ge"]["kosu"].astype("M8[D]"), True, ("kuzey",))[0]["kuzey"]
        son = next(q[3] for q in SABAH.kosu if q[:2] == (k, t)) if SABAH else 16 if k == "gefs" else 15
        _yaz(f"canli_{k}_{t}", D, P, S, X, X["blok"], ref.get(k, ref["ifs"]), {"kaynak": np.array(k), "kosu_ad": np.array(t), "sinandi": np.array(k == "gefs"), "olagan_kaynak": np.array("gefsr" if k == "gefs" else "ecr"), "sabah_son": np.array(son)}, True)


def era_dagilimi(E: Era, X: dict, D: np.ndarray) -> tuple[dict, np.ndarray]:
    """Yeniden tahmini olmayan model: yüzdelikler ERA5 00 UTC dağılımından, kayma düzeltmesi yok."""
    g, w = D[:, None] + np.arange(N), int(u.kis(D)[0])
    Y = o.tersine({a: X[a] for a in o.HAM}, E.sapma(X["t850"], g, w))
    m = E.K > E.K.max() - o.NORMAL_KIS
    RT = _diz({a: E.E[a][m] for a in o.HAM}, E.sapma(E.T[m], E.g[m], w), E.g[m])
    RA = _diz({a: E.A[a] for a in o.HAM}, E.sapma(E.A["t850"], E.A["gun"], w), E.A["gun"])
    P = {t: np.full(X["t850"].shape, np.nan, "f4") for t in OLCU}
    for t in OLCU:
        R, gr = (RA, E.A["gun"]) if t in AN_REF else (RT, E.g[m])
        for d in range(N):
            x = Y[t][0, :, d]
            if np.isfinite(x).any():
                P[t][0][:, d] = _toplu_sira(x, R[t][o.takvim(gr, g[0, d:d + 1]) <= o.YARI_ERA])
    return P, Y["soguk"].astype("f4")


# --- 26 Kasım 2026 örneği: olmuş günler -----------------------------------------------------------------------------

def gercek(gun: str = "2026-11-26") -> None:
    """Olmuş canlı günlerin ERA5/ERA5T olayları → `.cache/7k/olay_gercek_<GÜN>.npz` (yalnız doğrulama)."""
    Z = cn.oku(UFUK / "canli" / gun / "gercek.npz")
    g = Z["gecerli"].astype("M8[D]")
    X = {a: np.concatenate([Z[a], np.full((N - len(g), 25, 89), np.nan, "f4")])[None] for a in ("z500", "t850", "msl")}
    q = {a: x[None] for a, x in (o.olc(X, _hazir()["oro"]) | {"blok": _blok(X["z500"], g[0], None)}).items()}
    E = Era()
    P, S = era_dagilimi(E, q, g[:1])
    with np.load(KOK / "olay_gefsr.npz") as z:
        ref = z["kosu"], z["pay"], z["blok_pay"]
    _yaz(f"gercek_{gun}", g[:1], P, S, q, q["blok"], ref, {"kaynak": np.array("era5"), "t850": q["t850"]}, True)


# --- denetim ve özet ------------------------------------------------------------------------------------------------

DILIM = {"8–10": (8, 10), "11–17": (11, 17), "18–24": (18, 24), "25–31": (25, 31)}


def _kis_fark(a: np.ndarray, b: np.ndarray, K: np.ndarray, tekrar: int = 2000) -> list[float]:
    """a, b [koşu, ...] eşli; ortalama a, ortalama b, fark ve kış öbekli %90 aralığı."""
    ok = np.isfinite(a) & np.isfinite(b)
    W = np.unique(K)
    T = np.array([[(x[K == w][ok[K == w]]).sum() for w in W] for x in (a, b)] + [[ok[K == w].sum() for w in W]], float)
    i = np.random.default_rng(7).integers(0, len(W), (tekrar, len(W)))
    s = T[:, i].sum(-1)
    f_ = (s[0] - s[1]) / np.maximum(s[2], 1)
    t = T.sum(1)
    return [round(float(x), 1) for x in (t[0] / t[2], t[1] / t[2], (t[0] - t[1]) / t[2], *np.percentile(f_, (5, 95)))]


def siklik(ars: str, Z: dict) -> dict:
    """Üyelerin olay sıklığı ile aynı günlerde ERA5'inki: {küme: {sınıf: {bölge: {vade: [üye %, ERA5 %, fark, alt, üst]}}}}. Beceri değildir: koşu koşu eşleşmeye bakılmaz, yalnız ortalamalar."""
    with np.load(KOK / f"olay_{ars}.npz") as Q:
        D, K, pay, p = Q["kosu"], Q["kis"], Q["pay"], Q["p_soguk"].astype("f4")
    V = D[:, None] + np.arange(N)
    i = np.minimum(np.searchsorted(Z["a_gun"], V), len(Z["a_gun"]) - 1)
    ok = Z["a_gun"][i] == V
    pe = np.where(Z["a_pencere"] < 0, np.nan, 100.0 * Z["a_pencere"])
    G = np.where(ok[..., None, None], pe[i], np.nan)
    p[p == -32768] = np.nan
    gp = np.where(np.isfinite(p).any(1), 100 * (p <= 1000).sum(1) / np.maximum(np.isfinite(p).sum(1), 1), np.nan)
    gg = np.where(ok[..., None] & np.isfinite(Z["a_p_soguk"][i]), 100.0 * (Z["a_p_soguk"][i] <= 10), np.nan)
    out = {}
    for ad, (a, b) in {"2000–2013": (2000, 2013), "2014–2020": (2014, 2020), "2021–2023": (2021, 2023), "hepsi": (2000, 2023)}.items():
        m = (K >= a) & (K <= b)
        if len(np.unique(K[m])) < 2:
            continue
        dil = lambda x, y: {v: _kis_fark(x[m][:, q0:q1 + 1], y[m][:, q0:q1 + 1], K[m]) for v, (q0, q1) in DILIM.items() if np.isfinite(x[m][:, q0:q1 + 1]).any() and np.isfinite(y[m][:, q0:q1 + 1]).any()}
        out[ad] = {"kosu": int(m.sum()), "kis": int(len(np.unique(K[m]))), "soguk_gun": {o.BA[k]: dil(gp[..., k], gg[..., k]) for k in range(8)}}
        out[ad] |= {c: {o.BA[k]: dil(pay[..., k, j], G[..., k, j]) for k in range(5)} for j, c in enumerate(o.SINIF)}
    return out


def era_ozet(Z: dict) -> dict:
    """Kış başına olay ve sistem sayıları, süre dağılımı, haftalık ortalamada kaybolanlar; Kasım–Mart."""
    out = {}
    for on, a, b in (("u_", 1961, 2022), ("a_", 2001, 2022)):
        O = {k[4:]: Z[k] for k in Z if k.startswith(on + "o_")}
        S = {k[4:]: Z[k] for k in Z if k.startswith(on + "s_")}
        n = b - a + 1
        m = (O["kis"] >= a) & (O["kis"] <= b) & O["kis_ici"]
        ms = (S["kis"] >= a) & (S["kis"] <= b) & S["kis_ici"]
        q = {"kis": [a, b], "olay": {}, "sistem": {}, "sure": {}, "kaybolan_sure": {}, "guclu48": {}}
        for k, bo in enumerate(o.BA):
            B = m & (O["bolge"] == k)
            q["olay"][bo] = {t: [round(float((B & (O["tur"] == i)).sum() / n), 1), round(float((B & (O["tur"] == i) & O["kuvvetli"]).sum() / n), 1)] for i, t in enumerate(o.TU)}
            c, s_ = B & (O["tur"] == 0), ms & (S["bolge"] == k)
            q["sistem"][bo] = {"kis_basina": round(float(s_.sum() / n), 2), "toplam": int(s_.sum()), "kaybolan": int((s_ & (S["kaybolur"] == 1)).sum()), "kaybolan_kis_basina": round(float((s_ & (S["kaybolur"] == 1)).sum() / n), 2),
                               "takvimde_kaybolan": int((s_ & (S["takvimde_kaybolur"] == 1)).sum()), "takvimde_kis_basina": round(float((s_ & (S["takvimde_kaybolur"] == 1)).sum() / n), 2),
                               "kaybolan_kuvvetli": int((s_ & (S["kaybolur"] == 1) & S["kuvvetli"]).sum())}
            for L in range(1, 6):
                e = c & ((O["uzun"] == L) if L < 5 else (O["uzun"] >= 5))
                q["sure"].setdefault(bo, {})[f"{24 * L}{'+' if L == 5 else ''} sa"] = [int(e.sum()), round(float(e.sum() / n), 2), int((e & O["kuvvetli"]).sum())]
                w = e & O["asil"]
                q["kaybolan_sure"].setdefault(bo, {})[f"{24 * L}{'+' if L == 5 else ''} sa"] = [int(w.sum()), int((w & (O["kaybolur"] == 1)).sum()), int((w & (O["takvimde_kaybolur"] == 1)).sum())]
            e = c & (O["uzun"] == 2) & O["kuvvetli"]
            yz = lambda x: [round(float(v), 1) for v in np.nanpercentile(x, (50, 10, 90))]
            q["guclu48"][bo] = {"n": int(e.sum()), "en_soguk_gun": yz(O["siddet"][e]), "haftalik_ortalama": yz(O["hafta_ort"][e]), "haftalik_yuzdelik": yz(O["hafta_y"][e])}
        q["turkiye_kis_kis"] = {int(w): [int((ms & (S["bolge"] == 3) & (S["kis"] == w)).sum()), int((ms & (S["bolge"] == 3) & (S["kis"] == w) & (S["kaybolur"] == 1)).sum())] for w in range(a, b + 1)}
        out[on] = q
    return out


# yayımlanmış kaynaklı olaylar (`araclar/rejim7j.py` VAKA listesinden, Türkiye'yi ya da komşusunu etkileyenler); öbürleri verinin kendisinden sıralanır
VAKA = (("Ocak–Şubat 2012", "2012-01-25", "2012-02-12", ("turkiye", "balkanlar"), "Demirtaş 2017; Luo ve ark. 2014"), ("Ocak 2017 Balkanlar ve Türkiye", "2017-01-05", "2017-01-12", ("turkiye", "balkanlar"), "Anagnostopoulou ve ark. 2017"),
        ("Ocak 2006 Doğu Avrupa", "2006-01-15", "2006-01-30", ("balkanlar", "turkiye"), "Croci-Maspoli ve Davies 2009"), ("Şubat–Mart 2018 Avrupa", "2018-02-22", "2018-03-03", ("batiavrupa", "italya"), "Kautz ve ark. 2020"), ("Şubat 2021", "2021-02-01", "2021-02-14", ("batiavrupa", "turkiye"), "Lu ve ark. 2021"))


def dogrula(Z: dict) -> dict:
    S = {k[4:]: Z[k] for k in Z if k.startswith("a_s_")}
    sis = lambda i, S=S: {"bolge": o.BA[S["bolge"][i]], "ilk": str(S["ilk_t"][i]), "tepe": str(S["tepe_t"][i]), "son": str(S["son_t"][i]), "uzun": int(S["uzun"][i]), "siddet": round(float(S["siddet"][i]), 1), "yuzde": round(float(S["yuzde"][i]), 1)}
    V = []
    for ad, a, b, bol, kay in VAKA:
        L = [sis(i) for x in bol for i in np.flatnonzero((S["bolge"] == o.BA.index(x)) & (S["ilk_t"] <= np.datetime64(b)) & (S["son_t"] >= np.datetime64(a)))]
        V.append({"ad": ad, "ilk": a, "son": b, "kaynak": kay, "aranan": list(bol), "bulunan": L})
    U = {k[4:]: Z[k] for k in Z if k.startswith("u_s_")}
    t = np.flatnonzero((U["bolge"] == 3) & U["kis_ici"])
    en = [sis(i, U) for i in t[np.argsort(U["siddet"][t])[:12]]]
    # İstanbul'da kar günleri (ERA5, ≥ 1 cm) ile Türkiye'nin batısındaki asil soğuk sistemler: karın kaçı bir sistemin içinde (±1 gün), rastgele günlerin kaçı
    q = json.loads(Path("havadrm/data/era5_istanbul_snow.json").read_text())
    kar = np.array(q["snow_days"], "M8[D]")
    g = Z["a_gun"]
    ic = np.zeros(len(g), bool)
    for i in np.flatnonzero(S["bolge"] == o.BA.index("tr_bati")):
        ic |= (g >= S["ilk_t"][i] - G1) & (g <= S["son_t"][i] + G1)
    ay = g.astype("M8[M]").astype(int) % 12 + 1
    m = np.isin(ay, (12, 1, 2)) & np.isfinite(Z["a_p_soguk"][:, 3])
    k = np.isin(g, kar)
    return {"kaynakli": V, "turkiye_en_soguk_1960_2022": en, "istanbul_kar": {"kar_gunu": int((k & m).sum()), "sistem_icinde": round(float(100 * ic[k & m].mean())), "butun_gunler": round(float(100 * ic[m].mean())), "not": "aralık–şubat, 2000–Ocak 2023, ±1 gün"}}


def ornek_26(gun: str = "2026-11-26") -> dict:
    """26 Kasım örneği: gerçek Türkiye olayları ve her koşuda, gerçek başlangıca ortalı 5 günlük pencerede olayı başlayan üye payı ile olağanı."""
    with np.load(KOK / f"olay_gercek_{gun}.npz") as z:
        G = {k[2:]: z[k] for k in z.files if k.startswith("o_")}
        g0, sap, p = z["kosu"][0], z["sapma"][0, 0], z["p_soguk"][0, 0]
    out = {"olay": [], "kosu": []}
    for i in np.flatnonzero((G["tur"] == 0) & np.isin(G["bolge"], (2, 3, 4))):
        out["olay"].append({"bolge": o.BA[G["bolge"][i]], "ilk": str(g0 + int(G["ilk"][i])), "tepe": str(g0 + int(G["tepe"][i])), "son": str(g0 + int(G["son"][i])), "uzun": int(G["uzun"][i]), "siddet": round(float(G["siddet"][i]), 1), "yuzde": round(float(G["yuzde"][i]), 1),
                            "asil": bool(G["asil"][i]), "kaybolur": int(G["kaybolur"][i]), "takvimde_kaybolur": int(G["takvimde_kaybolur"][i])})
    out["turkiye_sapma"] = {str(g0 + d): [round(float(sap[d, 3]) / 100, 1), round(float(p[d, 3]) / 100, 1)] for d in range(28)}
    A = [e for e in out["olay"] if e["bolge"] == "turkiye" and e["asil"]]
    j = o.SINIF.index("asil")
    for k, t, d in canli_kosular():
        if d > np.datetime64(gun):
            continue
        with np.load(KOK / f"olay_canli_{k}_{t}.npz") as z:
            for e in A:
                v = int((np.datetime64(e["ilk"]) - d).astype(int))
                if 0 < v < N and np.isfinite(z["pay"][0, v, 3, j]):
                    K = z["pencere"][0, :, v, 3, j]
                    out["kosu"].append({"kaynak": k, "kosu": t, "olay": e["ilk"], "vade": v, "uye": int((K == 1).sum()), "toplam": int((K >= 0).sum()), "pay": round(float(z["pay"][0, v, 3, j]), 1), "olagan": round(float(z["olagan"][0, v, 3, j]), 1)})
    return out


def ornek_29(ilk: str = "2027-01-15", son: str = "2027-02-02") -> dict:
    """15 Ocak–2 Şubat: her aralık koşusunda, bu günlere ortalı pencerelerin ortalama üye payı ve olağanı; en yüksek tek pencere ayrıca. Yalnız döküm: sınanmış bir işaret değildir."""
    G = np.arange(np.datetime64(ilk), np.datetime64(son) + G1)
    out = {}
    for k, t, d in canli_kosular():
        v = (G - d).astype(int)
        if k != "gefs" or d < np.datetime64("2026-12-20") or v[0] > 33:
            continue
        with np.load(KOK / f"olay_canli_{k}_{t}.npz") as z:
            v = v[v < N]
            q = {}
            for c in ("asil", "kuvvetli"):
                p, n = z["pay"][0, v, :5, o.SINIF.index(c)], z["olagan"][0, v, :5, o.SINIF.index(c)]
                gor = np.isfinite(p[:, 0])
                if gor.any():
                    q[c] = {b: {"ortalama": round(float(p[gor, i].mean()), 1), "olagan": round(float(n[gor, i].mean()), 1), "en_yuksek": round(float(p[gor, i].max()), 1), "gunu": str(G[: len(v)][gor][p[gor, i].argmax()])} for i, b in enumerate(o.BA[:5])}
            out[t] = {"gorulen_pencere": int(gor.sum()), "sinif": q}
    return out


def yanlilik_canli() -> dict:
    """AIFS'e IFS düzeltmesi yakışır mı: 26 Kasım koşularında (gerçeği bilinen günler) ham 850 hPa sapmasının ERA5'ten farkı ve ECMWF yeniden tahminlerinin aynı mevsimdeki kayması; Türkiye."""
    E, Q, R = Era(), dict(np.load(KOK / "seri_canli.npz")), _oku("ecr")
    with np.load(KOK / "olay_gercek_2026-11-26.npz") as z:
        g0, T = z["kosu"][0], z["t850"][0, 0]
    out = {}
    for k in ("ifs", "aifs"):
        L = []
        for a, t, d in canli_kosular():
            if a == k and d <= g0:
                f_ = np.nanmean(Q[f"{a}_{t}/t850"], 0)
                i = d + np.arange(N) - g0
                m = (i.astype(int) >= 0) & (i.astype(int) < 28) & np.isfinite(f_).all(1) & (np.arange(N) >= 1)
                L.append(np.stack([np.concatenate([np.arange(N)[m, None], f_[m][:, :5] - T[i.astype(int)[m]][:, :5]], 1)]).reshape(-1, 6))
        X = np.concatenate(L)
        out[k] = {v: {b: [round(float(X[(X[:, 0] >= a0) & (X[:, 0] <= a1), 1 + i].mean()), 2), int(((X[:, 0] >= a0) & (X[:, 0] <= a1)).sum())] for i, b in enumerate(o.BA[:5])} for v, (a0, a1) in {"1–7": (1, 7), "8–14": (8, 14)}.items()}
    D = R["kosu"].astype("M8[D]")
    V = D[:, None] + np.arange(N)
    i = np.minimum(np.searchsorted(E.A["gun"], V), len(E.A["gun"]) - 1)
    F = np.nanmean(R["t850"], 1) - np.where((E.A["gun"][i] == V)[..., None], E.A["t850"][i], np.nan)
    m = o.takvim(D, np.array(["2026-11-25"], "M8[D]")) <= 30
    out["ecr_kayma"] = {v: {b: round(float(np.nanmean(F[m][:, a0:a1 + 1, k])), 2) for k, b in enumerate(o.BA[:5])} for v, (a0, a1) in {"1–7": (1, 7), "8–14": (8, 14)}.items()}
    # aynı günlerde iki modelin soğuk gün payı: AIFS ERA5 dağılımıyla, IFS kendi dağılımıyla ve AIFS IFS'in düzeltmesiyle
    pay = {}
    for a, t, d in canli_kosular():
        if a == "aifs":
            X = {b: Q[f"{a}_{t}/{b}"][None] for b in o.HAM}
            P = model_yuzde(E, X, np.array([d]), R, D, True, ("soguk",))[0]["soguk"][0, :, 1:15]
            with np.load(KOK / f"olay_canli_aifs_{t}.npz") as z:
                p = z["p_soguk"][0, :, 1:15] / 100
            pay[t] = [[round(float(100 * (y[..., k] <= 10).mean()), 1) for k in range(5)] for y in (p, P)]
    return out | {"aifs_soguk_gun_payi": pay, "aciklama": "aifs_soguk_gun_payi: koşu → [ERA5 dağılımıyla, IFS yeniden tahmininin dağılımıyla] × beş bölge, %, 1–14. gün"}


def isinma_etkisi(E: Era) -> dict:
    """Isınma çıkarılmasaydı: önceki 30 kışın düz normaliyle 2001–2022 ve 2014–2022 kışlarında soğuk gün payı; canlı kışta eşiğin kaç °C kayacağı."""
    out = {"egim_2027": {b: round(float(E.C[2027][-1, k]), 3) for k, b in enumerate(o.BA)}}
    ay = E.g.astype("M8[M]").astype(int) % 12 + 1
    for ad, egimli in (("egimli", True), ("egimsiz", False)):
        F = {}
        for w in range(2001, 2023):
            m = (E.K < w) & (E.K >= w - 30) & np.isfinite(E.T).all(1)
            q = np.flatnonzero((E.K == w) & np.isin(ay, o.KIS_AY))
            if egimli:
                A, B = E.sapma(E.T[q], E.g[q], w), E.sapma(E.T[m], E.g[m], w)
            else:
                H = np.linalg.lstsq(u.harmonik(E.g[m]), E.T[m], rcond=None)[0]
                A, B = E.T[q] - u.harmonik(E.g[q]) @ H, E.T[m] - u.harmonik(E.g[m]) @ H
            F[w] = np.mean([[np.mean(B[c, k] < A[j, k]) <= .10 for k in range(5)] for j, d in enumerate(q) for c in [o.takvim(E.g[m], E.g[d:d + 1]) <= o.YARI_ERA]], 0)
        out[ad] = {v: {b: round(float(100 * np.mean([F[w][k] for w in F if w >= a])), 1) for k, b in enumerate(o.BA[:5])} for v, a in (("2001–2022", 2001), ("2014–2022", 2014))}
    return out


def blok_siklik(ars: str, Z: dict) -> dict:
    """Blokajlı gün payı ve 5 günlük pencerede kuruluş/çözülme payı: üye ile aynı günlerde ERA5, 8–31. gün: {tür: {"gun"|"kurulus"|"cozulme": [üye, ERA5, fark, alt, üst]}}."""
    with np.load(KOK / f"olay_{ars}.npz") as Q:
        D, K, bl, bp = Q["kosu"], Q["kis"], Q["blok"], Q["blok_pay"]
    V = D[:, None] + np.arange(N)
    i = np.minimum(np.searchsorted(Z["a_gun"], V), len(Z["a_gun"]) - 1)
    ok = Z["a_gun"][i] == V
    g = Z["a_blok"].astype("f4")
    g[g < 0] = np.nan
    kes = np.split(np.arange(len(g)), np.flatnonzero(np.diff(Z["a_gun"]).astype(int) != 1) + 1)
    kc = [np.concatenate([o.kayan(Z[a][j][None], None)[0] for j in kes]) for a in ("a_blok_kur", "a_blok_coz")]
    b = np.where(bl < 0, np.nan, bl).astype("f4")
    out = {}
    for k, t in enumerate(o.BLOK):
        u_ = {"gun": (100 * np.nanmean(b[..., k], 1), np.where(ok, 100 * g[i][..., k], np.nan))} | {ad: (bp[..., k, j], np.where(ok & np.isfinite(g[i][..., k]), 100 * kc[j][i][..., k], np.nan)) for j, ad in enumerate(("kurulus", "cozulme"))}
        out[t] = {ad: _kis_fark(x[:, 8:32], y[:, 8:32], K) for ad, (x, y) in u_.items()}
    return out


def ruzgar_uyum(Z: dict) -> dict:
    """ERA5 anlarında (kasım–mart) gerçek ve türetilmiş rüzgârla bulunan kuvvetli kuzeyli günler ne kadar aynı: [gerçek günlerin türetilmişte de bulunan payı, tersinin payı, bağıntı]."""
    m = np.isin(Z["a_gun"].astype("M8[M]").astype(int) % 12 + 1, o.KIS_AY) & np.isfinite(Z["a_p_kuzey"]).all(1) & np.isfinite(Z["a_p_kuzey_t"]).all(1)
    a, b = ((Z["a_bayrak"][m] >> o.TU.index(t)) & 1 for t in ("kuzey", "kuzey_t"))
    return {x: [round(float(100 * (a[:, k] & b[:, k]).sum() / a[:, k].sum())), round(float(100 * (a[:, k] & b[:, k]).sum() / b[:, k].sum())), round(float(np.corrcoef(Z["a_m_vk"][m][:, k], Z["a_m_vt"][m][:, k])[0, 1]), 2)] for k, x in enumerate(o.BA)}


CIKTI = Path(__file__).resolve().parents[1] / "havadrm"


def denetle() -> None:
    """Sıklık, haftada kaybolma, bilinen olaylar, 26 Kasım, ısınma → `havadrm/analysis/olay7k.json`; canlıda gereken sayılar → `havadrm/data/olay7k.npz`."""
    with np.load(KOK / "olay_era.npz") as z:
        Z = {k: z[k] for k in z.files}
    E = Era()
    J = {"kilit": {k: v for k, v in json.loads((KOK / "tanim_kilit.json").read_text()).items() if k in ("zaman", "kod", "gorulen", "ayar", "isinma_secimi")}, "kod_ayni": json.loads((KOK / "tanim_kilit.json").read_text())["kod"] == kod_ozeti(),
         "bolge": o.BOLGE_AD, "tur": o.TUR, "era5": era_ozet(Z), "siklik": {a: siklik(a, Z) for a in ("gefsr", "ecr", "ec", "ge")}, "blokaj": {a: blok_siklik(a, Z) for a in ("gefsr", "ecr", "ec")}, "kuzeyli_ruzgar": ruzgar_uyum(Z), "dogrulama": dogrula(Z), "ornek_26_kasim": ornek_26(), "ornek_29_aralik": ornek_29(), "canli_kayma": yanlilik_canli(), "isinma": isinma_etkisi(E)}
    (CIKTI / "analysis/olay7k.json").write_text(json.dumps(J, ensure_ascii=False, indent=1))
    # 1 Ekim'den gün gün: canlı kışın normali ve eşikleri (°C sapma), GEFS'in olağan payları
    g = np.arange(np.datetime64("2026-10-01"), np.datetime64("2027-05-01"))
    m = E.K > E.K.max() - o.NORMAL_KIS
    X = _diz({a: E.E[a][m] for a in o.HAM}, E.sapma(E.T[m], E.g[m], 2027), E.g[m])
    es = {a: np.stack([np.nanpercentile(X[t][o.takvim(E.g[m], g[i:i + 1]) <= o.YARI_ERA], (o.KUVVETLI_Y, o.SOGUK_Y), axis=0) for i in range(len(g))]).astype("f4") for a, t in (("esik", "soguk"), ("esik_hafta", "hafta"))}
    with np.load(KOK / "olay_gefsr.npz") as z:
        kg = np.arange(np.datetime64("2026-11-01"), np.datetime64("2027-03-02"), 5)
        ol = olagan(kg, z["kosu"], z["pay"], True)
    np.savez_compressed(CIKTI / "data/olay7k.npz", **{k: v for k, v in ORTAK.items()}, normal=E.C[2027], normal_kis=2027, gun=g, **es, olagan_kosu=kg, olagan=ol, **{k: Z[k] for k in Z if k[:4] in ("u_s_", "a_s_")})
    print((CIKTI / "data/olay7k.npz").stat().st_size)


if __name__ == "__main__":
    {"cikar": cikar, "canli_seri": canli_seri, "era": era, "kilit": kilit, "model": model, "canli": canli, "gercek": gercek, "denetle": denetle}[sys.argv[1]](*sys.argv[2:])
