"""7J rejim motorunun arşive uygulanması, doğrulanması ve GEFS'in rejime bağlı hataları. Ağ yok; `.cache/7i_ufuk` ve `.cache/7g/era` okunur, `.cache/7j/` yazılır. Tanımlar: `havadrm/analysis/rejim7j.py`.

    python -m araclar.rejim7j klim      kış başına normal ve ölçek: yalnız önceki 20 kış (1960–1979 ortak ilk ölçeği kullanır, hiçbir zaman sınanmaz) → rejim_klim.npz, rejim_era.npz, rejim_era00.npz, data/rejim7j.npz
    python -m araclar.rejim7j gefsr     343 yeniden tahmin × 11 üye × 35 gün → rejim_gefsr.npz
    python -m araclar.rejim7j canli [GÜN ...]   canlı durum ve üyeler → rejim_canli_GÜN.npz
    python -m araclar.rejim7j hata      GEFS'in rejime bağlı hataları → rejim_hata.npz ve özet
    python -m araclar.rejim7j ozet      iklim, yaşam döngüsü, geçişler, doğrulama → havadrm/analysis/rejim7j.json

DOSYALAR (.cache/7j)
  rejim_era.npz     1960–2023 kışları (ekim–15 mayıs), günlük ortalamalar. gun, kis [gün]; tur [T] (sektör türleri + vort_kay, vort_bol); var, suren [gün, T] bool; s, z, yuz, la, lo [gün, T] (z: sd, yuz: 0–100, vorteks türlerinde NaN);
                    ek [E] adları ve ek_v [gün, E]; dalga [gün, 8] (1–8 dalga sayısı genliği, m); siklon [gün, 3, 5] (enlem, boylam, hPa, derinlik, Karadeniz mi); vort_* [gün]; kat_* olay döküm sütunları (tarihler, −1/NaN: yok);
                    iz_ilk [n], iz [n, 8]: izlenen kapalı alçaklar (gün, en çok derinlik, en düşük hPa, ilk enlem, ilk boylam, son enlem, son boylam, Karadeniz payı);
                    siklik_kis [K], siklik_once, siklik_suren_once [K, 227, T]: o kıştan ÖNCEKİ kışların (en çok 30) takvim günü sıklığı, ±10 gün; 227 gün 1 ekimden başlar
  rejim_era00.npz   aynı ölçüler ERA5 00 UTC anlarında (2000–2023, `b` ızgarası): tahminlerin karşılaştırıldığı gerçek. gun, kis, tur, var, suren, s, z, la, lo, ek, ek_v, siklon
  rejim_gefsr.npz   kosu [343], kis; tur; var, suren [koşu, üye, 35, T]; s, z, la, lo [koşu, üye, 35, T]; ek, ek_v; ham_var [koşu, üye, 35, T] (kayması düzeltilmemiş alandan); eksik günler NaN / False, `gecerli` [35] bool.
                    Kayma düzeltmesi sızıntısızdır: 2007 ve sonrasında yalnız önceki kışlar; 2000–2006 koşuları ortak 2000–2006 kaymasını kullanır (bu kışlar sınanmaz, yalnız öğrenmeye girer).
                    g_var, g_suren, g_s, g_z, g_la, g_lo [koşu, 35, T]: gerçek; b_var, b_suren, b_z [koşu, T]: başlangıç (D−3..D−1 günlük ortalamalarında en az iki gün var; z ortalaması), D 00 UTC'de bilinir
  rejim_canli_GÜN.npz  `canli` işlevinin açıklamasında
  rejim_hata.npz    "<küme>/<sütun>": küme "hepsi" (2000–2020) ya da "2000_2013" (öğrenmede yalnız bu kullanılabilir). Sütunlar satır başına: tablo, rejim, pencere, alan, bolge, sapma, alt, ust (%90, kış öbekli), p, n_kosu, n_olay, n_kis,
                    anlamli (Benjamini–Hochberg %10, kümenin bütün tabloları birlikte). tablo: baslangic, tahmin (alan hatası: kayması çıkarılmış üye ortalaması − ERA5 00 UTC), siklik, siklik_ham (üye gün payı − gerçek, yüzde puan; düzeltilmiş ve
                    ham alan), sureklilik (başlangıçta var olan rejimin sonraki payı − gerçek). <küme>/egri/<tür>/{tahmin,gercek,tahmin_yok,gercek_yok} [35], <küme>/omur/<tür>/{deger [5], aralik [2, 5], n [2]}
"""
from __future__ import annotations

import base64
import json
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from araclar import sinama7g as s7g, sinama7i as s7i
from havadrm.analysis import durum7i as d7, fizik7g as f, rejim7j as r, ufuk7i as u
from havadrm.sabah35 import gun as gn

KAY = Path(__file__).resolve().parents[1]
KOK, UFUK = KAY / ".cache/7j", KAY / ".cache/7i_ufuk"
ILK, SON = 1960, 2023
CANLI = 2027                                                              # canlı kışın ölçeği: arşivin son 20 kışı (2004–2023)
TT = r.SEKTOR + list(r.VORTEKS)
NT = len(r.SEKTOR)
G1 = np.timedelta64(1, "D")


# --- arşiv ve ölçek ----------------------------------------------------------------------------------------

def era_b() -> dict[str, np.ndarray]:
    """Bütün kışların günlük z500 ve msl'si `b` ızgarasında; z50 ve z500 `n` ızgarasında okunurken tüketilir."""
    L = [d7.oku(UFUK / "era" / f"{w}.npz", ("gun", "z500", "msl", "t850", "z50")) for w in range(ILK, SON + 1)]
    g = np.concatenate([q["gun"] for q in L]).astype("M8[D]")
    return {"gun": g, "kis": u.kis(g), "zn500": np.concatenate([q["z500"] for q in L]), "z50": np.concatenate([q["z50"] for q in L])} | {a: np.concatenate([u.b_kes(q[a]) for q in L]) for a in ("z500", "msl", "t850")}


def era00_b() -> dict[str, np.ndarray]:
    L = []
    for p in sorted((s7g.KOK / "era").glob("[es]*.npz")):
        with np.load(p) as z:
            L.append({"gun": z["gun"].astype("M8[D]")} | {a: s7g.ac(z, a) for a in u.ALAN})
    return {a: np.concatenate([q[a] for q in L]) for a in ("gun", *u.ALAN)}


def oro_b() -> np.ndarray:
    """Model arazisi (GFS, 0,25°) `b` hücrelerine ortalanır; 75° D'nin doğusu ve 80°'ye değen satırlar kapsam dışında NaN olabilir (siklon taraması oraya bakmaz)."""
    from havadrm.sources import harita_kaynak as hk
    a = np.load(sorted(Path(".cache/harita7i").glob("gfs_*/oro.0.N.npy"))[-1])
    la, lo = hk.ENLEM["N"], hk.BOYLAM["N"]
    out = np.full((len(f.LA), len(f.LO)), np.nan, "f4")
    for j, q in enumerate(f.LA):
        for i, w in enumerate(f.LO):
            m = a[np.abs(la - q) <= 1.25][:, np.abs(lo - w) <= 1.25]
            if m.size > 50:
                out[j, i] = np.nanmean(m)
    return out


def egitim(w: int) -> tuple[int, int]:
    """Kış w'nin normalini ve ölçeğini veren kışlar [ilk, son]."""
    b = min(max(w, ILK + r.NORMAL_KIS), SON + 1)
    return b - r.NORMAL_KIS, b - 1


_E = {}


def _harmonik_normal(x: np.ndarray, gun: np.ndarray) -> np.ndarray:
    B = u.harmonik(gun)
    return np.tensordot(np.linalg.pinv(B), x, 1).astype("f4")


def _kis_isi(w: int) -> dict:
    """Bir kışın normali, ölçeği ve (arşivdeyse) günlük ölçüleri."""
    if not _E:
        _E.update(era_b())
        _E["e00"] = era00_b()
        _E["oro"] = np.nan_to_num(oro_b())
    E, (a, b) = _E, egitim(w)
    m = (E["kis"] >= a) & (E["kis"] <= b)
    g = E["gun"][m]
    C = {al: _harmonik_normal(E[al][m], g) for al in ("z500", "msl", "t850", "zn500")}
    N = lambda gun: {al: np.tensordot(u.harmonik(gun), C[al], 1).astype("f4") for al in ("z500", "msl")}
    H = r.ham({"z500": E["z500"][m], "msl": E["msl"][m]}, N(g), E["oro"])
    K = {t: r.klim_kur(H[t]["s"], g) for t in r.SEKTOR}
    ay = (g - g.astype("M8[Y]")).astype(int)
    kisgun = (ay < 90) | (ay >= 334)
    j60 = int(np.flatnonzero(d7.NLA == 60)[0])
    kenar = float(E["z50"][m][kisgun, j60].mean())
    V = r.vorteks(E["z50"][m][kisgun], kenar)
    esik = {"la": float(np.nanpercentile(V["la"], 5)), "ar": float(np.nanpercentile(V["ar"], 95))}
    out = {"w": w, "C": C, "K": K, "kenar": kenar, "esik": esik}
    for ad, X, sec in (("era", E, E["kis"] == w), ("e00", E["e00"], u.kis(E["e00"]["gun"]) == w)):
        if not sec.any():
            continue
        gun = X["gun"][sec]
        out[ad] = {"gun": gun, "H": r.ham({"z500": X["z500"][sec], "msl": X["msl"][sec]}, N(gun), E["oro"])}
        out[ad]["R"] = r.degerlendir(out[ad]["H"], K, gun)
        out[ad]["siklon"] = r.siklonlar(X["msl"][sec], E["oro"])
    s = E["kis"] == w
    if s.any():
        v = r.vorteks(E["z50"][s], kenar)
        out["V"] = v | {"parca": r.parca_sayisi(E["z50"][s], kenar)}
        out["era"]["R"] |= r.vorteks_degerlendir(out["V"], esik, E["gun"][s])
        out["dalga"] = r.dalga_sayilari(E["zn500"][s] - np.tensordot(u.harmonik(E["gun"][s]), C["zn500"], 1).astype("f4"))
    return out


def dizile(H: dict, R: dict, turler=TT) -> dict[str, np.ndarray]:
    """Sözlükler → [..., gün, T] diziler."""
    q = lambda k: np.stack([np.asarray(R[t].get(k, np.full(R[t]["s"].shape, np.nan)), bool if k == "var" else "f4") for t in turler], -1)
    return {k: q(k) for k in ("var", "s", "z", "la", "lo")} | {"ek_v": np.stack([np.asarray(H[e], "f4") for e in r.EK], -1)}


def surdur(D: dict, turler=TT) -> np.ndarray:
    """var [..., gün, T] → suren, dizi dizi."""
    v = D["var"]
    out = np.zeros_like(v)
    for ix in np.ndindex(v.shape[:-2]):
        for k, t in enumerate(turler):
            if v[ix][:, k].any():
                out[ix][:, k] = r.suren(v[ix][:, k], D["s"][ix][:, k], D["la"][ix][:, k], D["lo"][ix][:, k], t)
    return out


def _gun_no(gun: np.ndarray) -> np.ndarray:
    """1 ekimden başlayan sıra, 0..226 (29 şubat sonrası bir gün kayar, önemsizdir)."""
    k = u.kis(gun)
    return np.minimum((gun - (np.array([f"{x - 1}-10-01" for x in k], "M8[D]"))).astype(int), 226)


def siklik_kur(v: np.ndarray, gun: np.ndarray, sec: np.ndarray, yari: int = 10) -> np.ndarray:
    """Seçilen günlerden [227, T] takvim sıklığı, ±yari gün."""
    n = _gun_no(gun[sec])
    A, B = np.zeros((227, v.shape[1])), np.zeros(227)
    np.add.at(A, n, v[sec].astype(float))
    np.add.at(B, n, 1.0)
    k = np.ones(2 * yari + 1)
    return (np.stack([np.convolve(a, k, "same") for a in A.T], 1) / np.maximum(np.convolve(B, k, "same"), 1)[:, None]).astype("f4")


ALAN_KAT = ("ilk", "tepe", "son", "dogus")


def katalog(R: dict, K: dict, gun: np.ndarray, w: int, turler=TT) -> list[dict]:
    return [e | {"tur": t, "kis": w} for t in turler for e in r.olaylar(R[t], t, K if t in K else None, gun)]


def klim() -> None:
    KOK.mkdir(exist_ok=True)
    W = list(range(ILK + r.NORMAL_KIS, SON + 1)) + [CANLI] + list(range(ILK, ILK + r.NORMAL_KIS))
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        L = sorted(ex.map(_kis_isi, W), key=lambda q: q["w"])
    kl = {"kis": np.array([q["w"] for q in L]), "tur": np.array(r.SEKTOR), "kenar": np.array([q["kenar"] for q in L]), "esik_la": np.array([q["esik"]["la"] for q in L]), "esik_ar": np.array([q["esik"]["ar"] for q in L])}
    kl |= {f"n_{a}": np.stack([q["C"][a] for q in L]) for a in ("z500", "msl", "t850")}
    kl |= {f"k_{x}": np.stack([np.stack([q["K"][t][x] for t in r.SEKTOR]) for q in L]) for x in ("m", "v", "t", "q")}
    np.savez(KOK / "rejim_klim.npz", **kl)
    for ad, dosya, turler in (("era", "rejim_era.npz", TT), ("e00", "rejim_era00.npz", r.SEKTOR)):
        P = [q for q in L if ad in q]
        D = [dizile(q[ad]["H"], q[ad]["R"], turler) for q in P]
        for d in D:
            d["suren"] = surdur(d, turler)
        gun = np.concatenate([q[ad]["gun"] for q in P])
        Z = {k: np.concatenate([d[k] for d in D]) for k in D[0]} | {"gun": gun, "kis": u.kis(gun), "tur": np.array(turler), "ek": np.array(r.EK), "siklon": np.concatenate([q[ad]["siklon"] for q in P]).astype("f4")}
        Z["yuz"] = np.concatenate([np.stack([r.yuzdelik(d["z"][:, i], q["K"][t]) if t in q["K"] else np.full(len(d["z"]), np.nan) for i, t in enumerate(turler)], 1) for q, d in zip(P, D)]).astype("f4")
        KT = [e for q in P for e in katalog(q[ad]["R"], q["K"], q[ad]["gun"], q["w"], turler)]
        Z |= katalog_dizi(KT)
        if ad == "era":
            iz = [(q["era"]["gun"][i[0][0]], len(i), max(x[4] for x in i), min(x[3] for x in i), i[0][1], i[0][2], i[-1][1], i[-1][2], np.mean([x[5] for x in i])) for q in P for i in r.izle(q["era"]["siklon"])]
            Z["iz_ilk"] = np.array([x[0] for x in iz])
            Z["iz"] = np.array([x[1:] for x in iz], "f4")
            Z["dalga"] = np.concatenate([q["dalga"] for q in P]).astype("f4")
            Z |= {f"vort_{k}": np.concatenate([q["V"][k] for q in P]) for k in P[0]["V"]}
            ks = np.arange(ILK + 5, SON + 2)
            Z["siklik_kis"] = ks
            for h, v in (("siklik_once", Z["var"]), ("siklik_suren_once", Z["suren"])):
                Z[h] = np.stack([siklik_kur(v, gun, (Z["kis"] < w) & (Z["kis"] >= w - 30)) for w in ks])
        else:
            c = Z["kis"] >= SON - r.NORMAL_KIS + 1
            sik = siklik_kur(Z["var"], gun, c), siklik_kur(Z["suren"], gun, c)
        np.savez(KOK / dosya, **Z)
        print(dosya, len(gun), "gün", len(KT), "olay")
    q = L[-1]
    veri = {f"n_{a}": q["C"][a] for a in ("z500", "msl", "zn500")} | {f"k_{t}_{x}": np.asarray(q["K"][t][x], "f4") for t in r.SEKTOR for x in ("m", "v", "t", "q")}
    veri |= {"oro": np.nan_to_num(oro_b()).round().astype("i2"), "vort_la": q["esik"]["la"], "vort_ar": q["esik"]["ar"], "vort_kenar": q["kenar"], "siklik": sik[0], "siklik_suren": sik[1], "kislar": np.array(egitim(CANLI)), "tur": np.array(r.SEKTOR)}
    np.savez_compressed(r.VERI, **veri)


def katalog_dizi(L: list[dict]) -> dict[str, np.ndarray]:
    sayi = lambda k: np.array([np.nan if e.get(k) is None else e[k] for e in L], "f4")
    Z = {"kat_tur": np.array([e["tur"] for e in L]), "kat_kis": np.array([e["kis"] for e in L])}
    Z |= {f"kat_{k}": np.array([e[f"{k}_t"] for e in L], "M8[D]") for k in ALAN_KAT}
    Z |= {f"kat_{k}": sayi(k) for k in ("gun", "siddet", "yuzdelik", "la", "lo", "la0", "lo0", "la1", "lo1", "buyume", "sonum", "acik_bas", "acik_son")}
    Z |= {f"kat_{k}": np.array([(e["hareket"] or {}).get(k, np.nan) for e in L], "f4") for k in ("km_gun", "derece")}
    return Z


# --- GEFS yeniden tahminleri -------------------------------------------------------------------------------

ATLA = np.array([d - 1 for d in s7i.ATLA])
BIRLIK = 2006                                                             # bu kışa kadarki koşular tek kaymayı paylaşır (yalnız öğrenme)
PEN = {"s15": (15, 21), "h4": (22, 28), "h5": (29, 35), "s17": (17, 23), "s24": (24, 30)}


def kosu_fark() -> dict:
    """Koşu başına üye ortalaması − ERA5 00 UTC, bütün alanlar: {alan: [koşu, 35, 2225]}, kosu, kis; inmeyen günler komşu ortalamasıdır (yalnız kayma için)."""
    E = era00_b()
    P = sorted((UFUK / "ogren" / "gefsr").glob("*.npz"))
    D = np.array([f"{p.stem[:4]}-{p.stem[4:6]}-{p.stem[6:]}" for p in P], "M8[D]")
    j = np.searchsorted(E["gun"], D[:, None] + np.arange(1, 36))
    assert (E["gun"][j] == D[:, None] + np.arange(1, 36)).all()
    out = {"kosu": D, "kis": u.kis(D)}
    for a in u.ALAN:
        F = np.empty((len(P), 35, 2225), "f4")
        for i, p in enumerate(P):
            with np.load(p) as z:
                F[i] = z[f"o_{a}"]
        F[F == -32768] = np.nan
        out[a] = s7i.ara_gun(F / s7g.CARPAN[a] + (1000 if a == "msl" else 0) - E[a].reshape(len(E["gun"]), -1)[j], 1)
    return out


def ortak_kayma(F: np.ndarray, K: np.ndarray) -> np.ndarray:
    ok = np.isfinite(F).all((1, 2))
    return s7i.kayma(F[ok], K[ok]).astype("f4")


_G = {}


def _gefsr_kis(is_: tuple) -> dict:
    w, D, kay = is_
    if not _G:
        _G["kl"] = dict(np.load(KOK / "rejim_klim.npz"))
        _G["oro"] = np.nan_to_num(oro_b())
    kl, i = _G["kl"], int(np.flatnonzero(_G["kl"]["kis"] == w)[0])
    K = {t: {x: kl[f"k_{x}"][i][k] for x in ("m", "v", "t", "q")} for k, t in enumerate(r.SEKTOR)}
    L = []
    for d in D:
        with np.load(UFUK / "gefsr" / f"{str(d).replace('-', '')}.npz") as z:
            X = {a: s7g.ac(z, a) for a in ("z500", "msl")}
        gun = d + np.arange(1, 36)
        N = {a: np.tensordot(u.harmonik(gun), kl[f"n_{a}"][i], 1).astype("f4") for a in X}
        Hh = r.ham(X, N, _G["oro"])
        hv = dizile(Hh, r.degerlendir(Hh, K, gun), r.SEKTOR)["var"]
        H = r.ham({a: x - kay[a].reshape(35, 25, 89) for a, x in X.items()}, N, _G["oro"])
        q = dizile(H, r.degerlendir(H, K, gun), r.SEKTOR)
        L.append(q | {"suren": surdur(q, r.SEKTOR), "ham_var": hv})
    return {k: np.stack([q[k] for q in L]) for k in L[0]}


def gefsr() -> None:
    F = kosu_fark()
    D, K = F["kosu"], F["kis"]
    W = np.unique(K)
    KAYMA = {w: {a: ortak_kayma(F[a][m], K[m]) for a in ("z500", "msl")} for w in W for m in [(K < w) if w > BIRLIK else (K <= BIRLIK)]}
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        L = list(ex.map(_gefsr_kis, [(w, D[K == w], KAYMA[w]) for w in W]))
    Z = {k: np.concatenate([q[k] for q in L]) for k in L[0]}
    O, E = dict(np.load(KOK / "rejim_era00.npz")), dict(np.load(KOK / "rejim_era.npz"))
    j = np.searchsorted(O["gun"], D[:, None] + np.arange(1, 36))
    Z |= {f"g_{k}": O[k][j] for k in ("var", "suren", "s", "z", "la", "lo", "ek_v")}
    j = np.searchsorted(E["gun"], D[:, None] - np.arange(3, 0, -1))
    v = E["var"][j]
    Z |= {"b_var": v.sum(1) >= 2, "b_suren": E["suren"][j].sum(1) >= 2, "b_z": E["z"][j].mean(1), "b_tur": E["tur"]}
    ge = np.ones(35, bool)
    ge[ATLA] = False
    np.savez(KOK / "rejim_gefsr.npz", kosu=D, kis=K, tur=np.array(r.SEKTOR), ek=np.array(r.EK), gecerli=ge, **Z)
    print({k: v.shape for k, v in Z.items()})


# --- GEFS'in rejime bağlı hataları ---------------------------------------------------------------------------

BOLGE = {"gronland": ("Grönland", ((60, 80), (-70, -20))), "k_atlantik": ("Kuzey Atlantik", ((45, 62.5), (-45, -10))), "iskandinavya": ("İskandinavya", ((55, 70), (5, 35))), "orta_avrupa": ("Orta Avrupa", ((45, 55), (5, 25))),
         "balkanlar": ("Balkanlar", ((40, 47.5), (17.5, 27.5))), "turkiye": ("Türkiye", ((35, 42.5), (25, 45))), "ural": ("Ural", ((50, 67.5), (45, 70))), "sibirya": ("Sibirya", ((47.5, 62.5), (80, 120)))}
EN_OLAY, EN_KIS = 8, 6                                                    # bundan az bağımsız olay ya da kış varsa hücre sınanmaz
KUME = {"hepsi": (2000, 2020), "2000_2013": (2000, 2013)}


def _oran(pay: np.ndarray, say: np.ndarray, K: np.ndarray, r_: np.ndarray | None = None) -> tuple[np.ndarray, ...]:
    """Kış öbekli oran tahmini: Σpay / Σsay. pay [koşu, hücre], say [koşu, hücre] ya da [koşu, 1] → (değer, %5, %95, p). p: kış toplamlarından öbek dayanıklı t sınaması, serbestlik kış − 1."""
    from scipy.stats import t as T
    W = np.unique(K)
    S, n = (np.stack([x[K == w].sum(0) for w in W]).astype(float) for x in (pay, say))
    n = np.broadcast_to(n, S.shape)
    with np.errstate(invalid="ignore", divide="ignore"):
        v = S.sum(0) / n.sum(0)
        dolu = (n > 0).sum(0)
        se = np.sqrt(dolu / np.maximum(dolu - 1, 1) * ((S - v * n) ** 2).sum(0)) / n.sum(0)
        p = np.where((dolu >= EN_KIS) & (se > 0), 2 * T.sf(np.abs(v) / se, np.maximum(dolu - 1, 1)), np.nan)
        i = np.random.default_rng(7).integers(0, len(W), (2000, len(W)))
        c = np.zeros((2000, len(W)), "f4")
        np.add.at(c, (np.arange(2000)[:, None], i), 1)
        b = (c @ S.astype("f4")) / (c @ n.astype("f4"))
        a, u_ = np.nanpercentile(b, (5, 95), axis=0) if len(b) else (v, v)
    return v, a, u_, p


def _baslangic_olay(E: dict, D: np.ndarray) -> np.ndarray:
    """[koşu, T]: koşunun başlangıcında var olan rejimin arşivdeki olay numarası (aynı olay en çok 5 gün aralı), yoksa −1. Koşular arası aynı olay aynı numarayı alır."""
    j = np.searchsorted(E["gun"], D[:, None] - np.arange(3, 0, -1))
    out = np.full((len(D), len(E["tur"])), -1)
    for k in range(len(E["tur"])):
        o = r.ayri_olay(E["gun"], E["var"][:, k])[j]
        out[:, k] = np.where((E["var"][j, k]).sum(1) >= 2, o.max(1), -1)
    return out


def hata_kume(ad: str, F: dict, R: dict, E: dict) -> dict:
    """Bir kış kümesinin bütün tabloları. Kümenin dışındaki hiçbir kış hiçbir sayıya girmez: kayma, eşik, pay ve anlamlılık yalnız kümenin kışlarındandır."""
    a, b = KUME[ad]
    s = (F["kis"] >= a) & (F["kis"] <= b)
    K, D = F["kis"][s], F["kosu"][s]
    pn, bn = list(PEN), list(BOLGE)
    X = np.empty((s.sum(), len(pn), len(u.ALAN), len(bn)), "f4")          # kayması kış dışarıda bırakılarak çıkarılmış ortalamanın bölge hatası
    for ia, al in enumerate(u.ALAN):
        x = F[al][s]
        y = x.copy()
        for w in np.unique(K):
            y[K == w] -= ortak_kayma(x[K != w], K[K != w])
        for ip, (g0, g1) in enumerate(PEN.values()):
            q = y[:, g0 - 1:g1].mean(1).reshape(-1, 25, 89)
            X[:, ip, ia] = np.stack([f.kutu(q, k) for _, k in BOLGE.values()], 1)
    tam = np.isfinite(X).all((1, 2, 3))
    var, hv, gv = (R[k][s] for k in ("var", "ham_var", "g_var"))
    pp = np.stack([var[:, :, g0 - 1:g1].mean((1, 2)) for g0, g1 in PEN.values()], 1)      # [koşu, pencere, T] üyelerin gün payı
    ph = np.stack([hv[:, :, g0 - 1:g1].mean((1, 2)) for g0, g1 in PEN.values()], 1)
    pg = np.stack([gv[:, g0 - 1:g1].mean(1) for g0, g1 in PEN.values()], 1)
    Bo = _baslangic_olay(E, D)
    satir = []

    def ekle(tablo, bayrak, olay, deger, kim, birim=1.0):
        """bayrak [koşu] bool; deger [koşu, hücre]"""
        n_o, n_k = len(np.unique(olay[bayrak & (olay >= 0)])), len(np.unique(K[bayrak]))
        if n_o < EN_OLAY or n_k < EN_KIS:
            return
        v, lo, hi, p = _oran(np.where(bayrak[:, None], deger, 0) * birim, bayrak[:, None].astype(float), K)
        for c, x in enumerate(kim):
            satir.append({"tablo": tablo, **x, "sapma": v[c], "alt": lo[c], "ust": hi[c], "p": p[c], "n_kosu": int(bayrak.sum()), "n_olay": n_o, "n_kis": n_k})

    hucre = [{"pencere": p, "alan": al, "bolge": q} for p in pn for al in u.ALAN for q in bn]
    Xd = np.where(tam[:, None], X.reshape(len(X), -1), 0)
    for k, t in enumerate(R["b_tur"]):
        ekle("baslangic", tam & (Bo[:, k] >= 0), Bo[:, k], Xd, [h | {"rejim": str(t)} for h in hucre])
    n1 = len(u.ALAN) * len(bn)
    for k, t in enumerate(r.SEKTOR):
        for ip, p in enumerate(pn):
            q = pp[:, ip, k]
            bay = tam & (q > np.quantile(q, .8))
            orta = D + (sum(PEN[p]) // 2) * G1
            ekle("tahmin", bay, r.ayri_olay(orta, bay, 12), Xd[:, ip * n1:(ip + 1) * n1], [h | {"rejim": t} for h in hucre[ip * n1:(ip + 1) * n1]])
    hepsi = np.ones(len(D), bool)
    kos = np.arange(len(D))
    for ip, p in enumerate(pn):
        for tab, q in (("siklik", pp), ("siklik_ham", ph)):
            ekle(tab, hepsi, kos, q[:, ip] - pg[:, ip], [{"rejim": t, "pencere": p} for t in r.SEKTOR], 100)
    for k, t in enumerate(r.SEKTOR):                                      # başlangıçta var olan rejimin sonraki sıklığı: tahmin − gerçek
        kb = list(R["b_tur"]).index(t)
        ekle("sureklilik", Bo[:, kb] >= 0, Bo[:, kb], pp[:, :, k] - pg[:, :, k], [{"rejim": t, "pencere": p} for p in pn], 100)
    p = np.array([x["p"] for x in satir])
    an = r.bh(p, .1)
    for x, q in zip(satir, an):
        x["anlamli"] = bool(q)
    # sönüm eğrileri: başlangıçta var olan rejimin gün gün payı, tahmin ve gerçek; ve sıfırdan oluşma
    ge = R["gecerli"]
    egri = {}
    for k, t in enumerate(r.SEKTOR):
        kb = list(R["b_tur"]).index(t)
        m = Bo[:, kb] >= 0
        egri[t] = {"n_kosu": int(m.sum()), "n_olay": len(np.unique(Bo[m, kb])), "tahmin": np.where(ge, 100 * var[m][:, :, :, k].mean((0, 1)), np.nan), "gercek": 100 * gv[m][:, :, k].mean(0),
                   "tahmin_yok": np.where(ge, 100 * var[~m][:, :, :, k].mean((0, 1)), np.nan), "gercek_yok": 100 * gv[~m][:, :, k].mean(0)}
    return {"satir": satir, "egri": egri, "n_test": int(np.isfinite(p).sum()), "n_anlamli": int(an.sum()), "p_sinir": float(np.nanmax(np.where(an, p, np.nan))) if an.any() else None, "kosu": int(s.sum()), "kis": [a, b]}


def omur_kiyas(R: dict, s: np.ndarray, tohum: int = 7) -> dict:
    """Blokajların ömrü: tahminin 7. gününden sonra başlayan olayların süresi, üyelerde ve gerçekte aynı pencerede (7–35. gün; ucu kesilenler dahil, iki yanda aynı kesilme)."""
    out = {}
    K = R["kis"][s]
    for k, t in enumerate(r.SEKTOR):
        def sure(v, sid, la, lo):
            T = []
            for ix in np.ndindex(v.shape[:-1]):
                T += [(ix[0], p[-1] - p[0] + 1) for p in r._parcalar(v[ix][6:], ~np.isfinite(sid[ix][6:]), la[ix][6:], lo[ix][6:], r.BOSLUK.get(t, 1)) if p[0] > 0]
            return np.array(T).reshape(-1, 2)
        A = sure(*(R[q][s][..., k] for q in ("var", "s", "la", "lo")))
        B = sure(*(R[f"g_{q}"][s][..., k] for q in ("var", "s", "la", "lo")))
        W = np.unique(K)
        top = lambda T: np.stack([[np.sum(T[K[T[:, 0]] == w, 1]), np.sum(K[T[:, 0]] == w), np.sum(T[K[T[:, 0]] == w, 1] >= 5)] for w in W]).astype(float)
        a, b = top(A), top(B)
        i = np.random.default_rng(tohum).integers(0, len(W), (2000, len(W)))
        q = lambda a, b: np.stack([a[..., 0] / a[..., 1], b[..., 0] / b[..., 1], a[..., 0] / a[..., 1] - b[..., 0] / b[..., 1], 100 * a[..., 2] / a[..., 1], 100 * b[..., 2] / b[..., 1]], -1)
        out[t] = {"deger": q(a.sum(0), b.sum(0)), "aralik": np.nanpercentile(q(a[i].sum(1), b[i].sum(1)), (5, 95), axis=0), "n": [len(A), len(B)]}
    return out


def hata() -> None:
    F, E = kosu_fark(), dict(np.load(KOK / "rejim_era.npz"))
    R = dict(np.load(KOK / "rejim_gefsr.npz"))
    assert (R["kosu"] == F["kosu"]).all()
    Z = {}
    for ad in KUME:
        q = hata_kume(ad, F, R, E)
        S = q["satir"]
        for k in ("tablo", "rejim", "pencere", "alan", "bolge"):
            Z[f"{ad}/{k}"] = np.array([x.get(k, "") for x in S])
        for k in ("sapma", "alt", "ust", "p"):
            Z[f"{ad}/{k}"] = np.array([x[k] for x in S], "f4")
        for k in ("n_kosu", "n_olay", "n_kis", "anlamli"):
            Z[f"{ad}/{k}"] = np.array([x[k] for x in S])
        for t, x in q["egri"].items():
            for k, v in x.items():
                Z[f"{ad}/egri/{t}/{k}"] = np.asarray(v)
        for t, x in omur_kiyas(R, (F["kis"] >= KUME[ad][0]) & (F["kis"] <= KUME[ad][1])).items():
            for k, v in x.items():
                Z[f"{ad}/omur/{t}/{k}"] = np.asarray(v)
        Z[f"{ad}/olcum"] = np.array(json.dumps({k: q[k] for k in ("n_test", "n_anlamli", "p_sinir", "kosu", "kis")}))
        print(ad, Z[f"{ad}/olcum"])
    np.savez_compressed(KOK / "rejim_hata.npz", **Z)


# --- canlı -----------------------------------------------------------------------------------------------

CANLI_KOK = UFUK / "canli"


def durum_gunleri(D: np.datetime64) -> dict[str, np.ndarray]:
    """D−1'e kadar kesintisiz durum günleri: D'nin `durum.npz`si ile eldeki önceki analiz günlerininkinden; aynı gün için D'ye en yakın analiz günününki."""
    G = {}
    for p in sorted(CANLI_KOK.glob("20*/durum.npz")):
        if np.datetime64(p.parent.name) <= D:
            z = d7.oku(p, ("gun", "z500", "msl", "z50", "u250", "u50_60"))
            for i, g in enumerate(z["gun"]):
                G[np.datetime64(str(g))] = {k: z[k][i] for k in z if k != "gun"}
    L, g = [], D - G1
    while g in G:
        L.append(g)
        g -= G1
    L = L[::-1]
    return {"gun": np.array(L, "M8[D]")} | {k: np.stack([G[x][k] for x in L]) for k in G[L[0]]}


SERI_GUN = 45                                                            # yarına taşınan günlük rejim serisi


def onceki_yolu(gun: str) -> Path:
    """Önceki analizden taşınan durum ({"y7j", "rejim"}); `sabah35.uzak` koyar."""
    return KOK / f"onceki_{gun}.json"


def seri_yaz(gun: np.ndarray, D: dict[str, np.ndarray], n: int = SERI_GUN) -> dict:
    """Durum günlerinin rejimleri, son n gün → JSON'a yazılabilir küçük kayıt. D: `dizile` biçiminde {"var", "s", "z", "la", "lo"} [gün, `TT`]."""
    return {"sema": 1, "gun": [str(gun[-n:][0]), str(gun[-1])], "tur": list(TT), "var": kodla(np.packbits(D["var"][-n:])), **{k: kodla(D[k][-n:].astype("f4")) for k in ("s", "z", "la", "lo")}}


def seri_oku(x: dict) -> dict:
    """→ {"gun" [n], "var", "s", "z", "la", "lo" [n, T]}"""
    g = np.arange(np.datetime64(x["gun"][0]), np.datetime64(x["gun"][1]) + G1)
    if x["sema"] != 1 or tuple(x["tur"]) != tuple(TT):
        raise ValueError("rejim serisi: bilinmeyen biçim")
    b = (len(g), len(TT))
    return {"gun": g, "var": np.unpackbits(coz(x["var"], "u1"), count=b[0] * b[1]).reshape(b).astype(bool)} | {k: coz(x[k], "f4").reshape(b) for k in ("s", "z", "la", "lo")}


def kodla(a: np.ndarray) -> str:
    return base64.b85encode(zlib.compress(np.ascontiguousarray(a).tobytes(), 9)).decode()


def coz(t: str, tip: str) -> np.ndarray:
    return np.frombuffer(zlib.decompress(base64.b85decode(t)), tip)


def seri_ekle(gun: np.ndarray, R: dict, x: dict | None) -> tuple[np.ndarray, dict]:
    """Günün kendi durum günlerinin önüne, taşınan serinin onlara kesintisiz bağlanan günleri konur; ortak günlerde günün kendi hesabı geçerlidir."""
    if not x:
        return gun, R
    E = seri_oku(x)
    m = E["gun"] < gun[0]
    if not m.any() or E["gun"][m][-1] != gun[0] - G1:                     # arada gün eksikse seri bugünden başlar
        return gun, R
    return np.concatenate([E["gun"][m], gun]), {t: {k: np.concatenate([E[k][m, i], np.asarray(R[t].get(k, np.full(len(gun), np.nan)), bool if k == "var" else "f4")]) for k in ("var", "s", "z", "la", "lo")} for i, t in enumerate(TT)}


def durum_rejim(S: dict, V: r.Olcek) -> tuple[dict, dict]:
    """→ (H, R): sektör türleri + vorteks türleri; H'de ayrıca "dalga" ve "vort"."""
    g = S["gun"]
    H = r.ham({k: S[k] for k in ("z500", "msl", "u250")}, {a: V.normal(a, g) for a in ("z500", "msl")}, V.oro)
    R = r.degerlendir(H, V.K, g)
    v = r.vorteks(S["z50"], V.kenar) | {"parca": r.parca_sayisi(S["z50"], V.kenar)}
    H["vort"], H["dalga"] = v, r.dalga_sayilari(S["z500"] - V.normal("zn500", g))
    return H, R | r.vorteks_degerlendir(v, V.esik, g)


def uye_rejim(A: dict[str, np.ndarray], L: u.Ogrenilen, D: np.datetime64, V: r.Olcek) -> dict[str, np.ndarray]:
    """A: `araclar.ufuk7i.Hazne(...).X` biçiminde kayması düzeltilmiş sapmalar {z500, msl: [üye, 35, 25, 89]}, çalışma normaline göre → var, suren, s, z, la, lo [üye, 35, T], ek_v, alan [üye, 35] (gün var mı).

    Mutlak alan = sapma + `L.normal`; rejim normali ve ölçekleri `V`dedir. Senaryo öbeklerinin rejim payı için aynı işlev ya da `var`ın üye altkümesi kullanılır."""
    g = np.datetime64(D, "D") + np.arange(1, 36)
    X = {a: A[a] + L.normal(a, g) for a in ("z500", "msl")}
    N = {a: V.normal(a, g) for a in X}
    P = []
    for i in range(0, len(X["z500"]), 32):
        H = r.ham({a: x[i:i + 32] for a, x in X.items()}, N, V.oro)
        q = dizile(H, r.degerlendir(H, V.K, g), r.SEKTOR)
        P.append(q | {"suren": surdur(q, r.SEKTOR)})
    Z = {k: np.concatenate([q[k] for q in P]) for k in P[0]}
    return Z | {"alan": np.isfinite(Z["s"][..., r.SEKTOR.index("zonal")])}


def olay_sonu(Rd: dict, Z: dict, n_durum: int) -> dict:
    """D−1'de süren her rejim için üye üye: aynı olay kaçıncı güne kadar sürüyor (D günü alansızdır, boşluk sayılmaz) → {tür: {"ortanca", "p25", "p75", "suren7", "suren14": üye payı %, "n"}}. Dizinin sonunda süren üye son gününü alır."""
    out = {}
    for k, t in enumerate(r.SEKTOR):
        if not Rd[t]["var"][-1]:
            continue
        T = []
        for m in range(len(Z["var"])):
            son = np.flatnonzero(Z["alan"][m])
            if not len(son):
                continue
            ek = lambda a, x, bos: np.concatenate([a, [bos], x[m, :son[-1] + 1, k]])
            v, s, la, lo = ek(Rd[t]["var"], Z["var"], False), ek(Rd[t]["s"], Z["s"], np.nan), ek(Rd[t]["la"], Z["la"], np.nan), ek(Rd[t]["lo"], Z["lo"], np.nan)
            T.append(next(p[-1] for p in r._parcalar(v, ~np.isfinite(s), la, lo, r.BOSLUK.get(t, 1)) if p[0] <= n_durum - 1 <= p[-1]) - n_durum)
        T = np.maximum(np.array(T), 0)
        out[t] = {"ortanca": int(np.median(T)), "p25": int(np.percentile(T, 25)), "p75": int(np.percentile(T, 75)), "suren7": round(100 * float((T >= 7).mean())), "suren14": round(100 * float((T >= 14).mean())), "n": len(T)}
    return out


def canli(*gunler: str) -> None:
    """Canlı günler → `.cache/7j/rejim_canli_GÜN.npz`:
    günün kaydı (`sabah35.gun`) varsa: durum günleri günün kendi `durum.npz`si, daha eskisi `onceki_GÜN.json`daki taşınmış seri; kesim kayıttandır ve d_ yalnız d_{var,suren,s,z,la,lo}dır
    d_gun [n], d_tur [16], d_{var,suren,s,z,la,lo} [n, 16], ek adları, d_ek_v [n, E], d_jet250 [n, 4] (`rejim7j.EK250`), d_dalga [n, 8], d_vort_{la,lo,ar,alan,guc,parca}, d_u50_60: durum günleri (GFS çözümlemesi, günlük ortalama)
    u_kaynak, u_kosu, u_uye [üye] (Hazne sırası), u_{var,suren,s,z,la,lo} [üye, 35, 14], u_ek_v, u_alan [üye, 35]
    pay_gefs, pay_ec, normal [35, 14] (%), json: {"simdi": [...], "gidis": [...] (GEFS üyeleriyle), "omur": {...}, "kesim"}"""
    from araclar import ufuk7i as au
    V, L = r.yukle(), u.yukle()
    for gun in gunler or ("2026-12-29", "2026-12-27", "2026-11-26"):
        D, G = np.datetime64(gun, "D"), gn.oku(gun)
        S = d7.oku(CANLI_KOK / gun / "durum.npz", ("gun", "z500", "msl", "z50", "u250", "u50_60")) if G else durum_gunleri(D)
        S["gun"] = np.asarray(S["gun"], "M8[D]")
        H, R = durum_rejim(S, V)
        dg, kesim = S["gun"], G.kesim if G else f"{gun}T12:00Z"
        if G:
            e = onceki_yolu(gun)
            dg, R = seri_ekle(dg, R, json.loads(e.read_text(encoding="utf-8")).get("rejim") if e.exists() else None)
        Hz = au.Hazne(gun, L, kesim)
        Z = uye_rejim(Hz.X, L, D, V)
        g = D + np.arange(1, 36)
        ka = np.array([b["kaynak"] for b in Hz.bilgi])
        N = 100 * np.stack([V.siklik(t, g) for t in r.SEKTOR], 1)
        P = {k: r.pay(Z["var"][m], Z["alan"][m]) for k, m in (("gefs", ka == "gefs"), ("ec", ka != "gefs"))}
        n = len(dg)
        sd = r.simdi(R, V.K, dg)
        ge = {k: x[ka == "gefs"] for k, x in Z.items()}
        om = olay_sonu(R, ge, n)
        gd = r.gidis(P["gefs"], N, g, sd, om)
        if G:
            Dz, ek = {k: np.stack([np.asarray(R[t].get(k, np.full(n, np.nan)), bool if k == "var" else "f4") for t in TT], -1) for k in ("var", "s", "z", "la", "lo")}, {}
        else:
            Dz, ek = dizile(H, R), {"d_jet250": np.stack([H[e] for e in r.EK250], 1).astype("f4"), "d_dalga": H["dalga"], "d_u50_60": S["u50_60"]} | {f"d_vort_{k}": x for k, x in H["vort"].items()}
        Dz["suren"] = surdur(Dz)
        np.savez_compressed(KOK / f"rejim_canli_{gun}.npz", d_gun=dg, d_tur=np.array(TT), tur=np.array(r.SEKTOR), ek=np.array(r.EK), **ek, **{f"d_{k}": x for k, x in Dz.items()}, u_kaynak=ka, u_kosu=np.array([str(b["kosu"]) for b in Hz.bilgi]), u_uye=np.array([b["uye"] for b in Hz.bilgi]),
                            **{f"u_{k}": x for k, x in Z.items()}, pay_gefs=P["gefs"].astype("f4"), pay_ec=P["ec"].astype("f4"), normal=N.astype("f4"), json=json.dumps({"simdi": sd, "gidis": gd, "omur": om, "kesim": kesim}, ensure_ascii=False))
        print("==", gun, dg[0], "..", dg[-1])
        for x in sd:
            print("  ", x["cumle"], "" if x["var"] else x["siddet"])
        for x in gd:
            print("  >", x["cumle"], om.get(x["tur"], ""))


# --- iklim, geçişler, doğrulama ------------------------------------------------------------------------------

VAKA_ESIK = (.5, 2.0)                                                     # isabet: pencerenin en az yarısında var ve normal sıklığın en az iki katı
# (ad, ilk, son, türlerden biri, beklenen var mı, kaynak): beklentiler sonuçlara bakılmadan yazıldı
VAKA = (
    ("1962–63 kışı, eksi NAO ve Grönland sırtı", "1963-01-01", "1963-02-05", ("gron_blok",), True, "Hirschi ve Sinha 2007"),
    ("Ocak 1969 Sibirya yükseği", "1969-01-10", "1969-02-05", ("sib_yuk",), True, "Panagiotopoulos ve ark. 2005"),
    ("1995–96 kışı, eksi NAO", "1995-12-20", "1996-01-20", ("gron_blok",), True, "Halpert ve Bell 1997"),
    ("Ocak 2006 Doğu Avrupa soğuğu", "2006-01-15", "2006-01-30", ("isk_blok", "ural_blok", "sib_yuk"), True, "Croci-Maspoli ve Davies 2009"),
    ("Aralık 2009 – Ocak 2010 eksi NAO", "2009-12-15", "2010-01-10", ("gron_blok",), True, "Cattiaux ve ark. 2010"),
    ("Şubat 2010 eksi NAO", "2010-02-01", "2010-02-25", ("gron_blok",), True, "Seager ve ark. 2010"),
    ("Aralık 2010 eksi NAO", "2010-11-25", "2010-12-27", ("gron_blok",), True, "Maidens ve ark. 2013"),
    ("Ocak–Şubat 2012 soğuğu: Rusya blokajı", "2012-01-25", "2012-02-12", ("isk_blok", "ural_blok"), True, "Demirtaş 2017; Luo ve ark. 2014"),
    ("Ocak–Şubat 2012 soğuğu: Sibirya yükseği", "2012-01-25", "2012-02-12", ("sib_yuk",), True, "Demirtaş 2017"),
    ("Mart 2013 eksi NAO", "2013-03-08", "2013-03-31", ("gron_blok",), True, "Slingo 2013"),
    ("2013–14 kışı, kesintisiz batı akışı", "2013-12-15", "2014-02-15", ("zonal",), True, "Huntingford ve ark. 2014"),
    ("Ocak 2017 Balkanlar ve Türkiye soğuğu: Avrupa oluğu", "2017-01-05", "2017-01-12", ("avr_oluk",), True, "Anagnostopoulou ve ark. 2017"),
    ("Şubat–Mart 2018: İskandinav blokajı", "2018-02-22", "2018-03-03", ("isk_blok",), True, "Kautz ve ark. 2020"),
    ("Mart 2018: Grönland blokajı", "2018-02-26", "2018-03-10", ("gron_blok",), True, "Kautz ve ark. 2020"),
    ("Ocak–Şubat 2020 güçlü batı akışı", "2020-01-01", "2020-02-29", ("zonal",), True, "Lawrence ve ark. 2020"),
    ("Ocak–Şubat 2020 zayıf Sibirya yükseği", "2020-01-01", "2020-02-29", ("sib_yuk",), False, "Lawrence ve ark. 2020"),
    ("Şubat 2021 soğuğu: blokaj", "2021-02-01", "2021-02-14", ("isk_blok", "gron_blok"), True, "Lu ve ark. 2021"),
)
SIKLON_VAKA = (("Venedik su baskını", "1966-11-04"), ("Ege fırtınası", "2004-01-22"), ("Doğu Akdeniz fırtınası", "2010-12-11"), ("Vaia", "2018-10-29"), ("Venedik su baskını", "2019-11-12"), ("Filomena", "2021-01-09"), ("Medea", "2021-02-15"))


def vakalar(Z: dict) -> tuple[list, list]:
    T, g, w = list(Z["tur"]), Z["gun"], Z["kis"]
    A, B = [], []
    for ad, a, b, tur, bek, kay in VAKA:
        m = (g >= np.datetime64(a)) & (g <= np.datetime64(b))
        k = [T.index(t) for t in tur]
        x = Z["var"][:, k].any(1)
        n = _gun_no(g[m])
        takvim = np.isin(_gun_no(g), n) & (w != w[m][0])
        p, nor = float(x[m].mean()), float(x[takvim].mean())
        var = p >= VAKA_ESIK[0] and p >= VAKA_ESIK[1] * nor
        A.append({"ad": ad, "ilk": a, "son": b, "tur": list(tur), "beklenen": bek, "pay": round(100 * p), "normal": round(100 * nor), "normalin_ustunde": bool(p > nor), "bulundu": bool(var), "isabet": bool(var == bek if bek else p < nor), "kaynak": kay})
    k = T.index("akd_siklon")
    for ad, t in SIKLON_VAKA:
        i = int(np.searchsorted(g, np.datetime64(t)))
        s = Z["siklon"][i - 1:i + 2]
        ak = np.nan_to_num(s[..., 3]).max()
        B.append({"ad": ad, "gun": t, "isabet": bool(Z["var"][i - 1:i + 2, k].any()), "derinlik": round(float(ak), 1), "yer": [[float(q) for q in x[:3]] for x in s[1] if np.isfinite(x[0])]})
    return A, B


def _kis_ort_ar(x: np.ndarray, m: np.ndarray, K: np.ndarray, olcek: float = 1.0) -> list[float]:
    """Σ x[m] / Σ m, kış öbekli %90 aralıkla."""
    v, a, b, _ = _oran(np.where(m, x, 0)[:, None] * olcek, m[:, None].astype(float), K)
    return [round(float(q[0]), 2) for q in (v, a, b)]


def iklim(Z: dict) -> dict:
    g, w, T = Z["gun"], Z["kis"], list(Z["tur"])
    ay = g.astype("M8[M]").astype(int) % 12 + 1
    djf = np.isin(ay, (12, 1, 2))
    W, out = len(np.unique(w)), {}
    from scipy.stats import t as Tt
    for k, t in enumerate(T):
        q = (Z["kat_tur"] == t)
        tam = q & (Z["kat_acik_bas"] == 0) & (Z["kat_acik_son"] == 0)
        d = Z["kat_gun"][tam]
        v = Z["var"][:, k]
        yil = np.array([[y, v[djf & (w == y)].mean()] for y in np.unique(w)])
        x = yil[:, 0] - yil[:, 0].mean()
        b = (x * yil[:, 1]).sum() / (x ** 2).sum()
        e = yil[:, 1] - yil[:, 1].mean() - b * x
        se = np.sqrt((e ** 2).sum() / (len(x) - 2) / (x ** 2).sum())
        gu = lambda n: (Z[f"kat_{n}"][tam] - Z["kat_ilk"][tam]).astype(int)
        # yaşam eğrisi: tepe gününe göre şiddet (sd), olay günlerinde
        i0 = np.searchsorted(g, Z["kat_tepe"][tam])
        i0 = i0[(i0 >= 10) & (i0 < len(g) - 10)]
        ayni = (w[i0 - 10] == w[i0]) & (w[i0 + 10] == w[i0])
        s = Z["z"] if k < NT else Z["s"]
        with np.errstate(invalid="ignore"):
            eg = np.nanmean(s[i0[ayni][:, None] + np.arange(-10, 11), k], 0) if ayni.any() else np.full(21, np.nan)
        km = Z["kat_km_gun"][tam]
        dr = np.radians(Z["kat_derece"][tam])
        ok = np.isfinite(km)
        out[t] = {"ad": r.AD[t], "djf_gun": _kis_ort_ar(v, djf, w, 100), "djf_suren": _kis_ort_ar(Z["suren"][:, k], djf, w, 100), "ay": {str(m): round(100 * float(v[ay == m].mean()), 1) for m in (10, 11, 12, 1, 2, 3, 4)},
                  "egilim_10yil": [round(1000 * float(b), 2), round(1000 * float(b - Tt.ppf(.95, len(x) - 2) * se), 2), round(1000 * float(b + Tt.ppf(.95, len(x) - 2) * se), 2)],
                  "olay": int(q.sum()), "olay_kis": round(q.sum() / W, 1), "sure": {"ort": round(float(d.mean()), 1), "ortanca": float(np.median(d)), "p75": float(np.percentile(d, 75)), "p90": float(np.percentile(d, 90)), "en_uzun": int(Z["kat_gun"][q].max())} if len(d) else None,
                  "buyume_gun": round(float((gu("tepe") - gu("dogus")).mean()), 1), "ilkten_tepeye": round(float(gu("tepe").mean()), 1), "tepeden_sona": round(float((gu("son") - gu("tepe")).mean()), 1),
                  "hareket": {"ortanca_km_gun": round(float(np.median(km[ok]))), "ort_dogu_km_gun": round(float((km[ok] * np.sin(dr[ok])).mean())), "ort_kuzey_km_gun": round(float((km[ok] * np.cos(dr[ok])).mean())), "doguya": round(100 * float((np.sin(dr[ok]) > 0).mean()))} if ok.any() else None,
                  "yasam_egrisi": {"gun": list(range(-10, 11)), "sd": [None if not np.isfinite(q_) else round(float(q_), 2) for q_ in eg]}}
        # bugünkü yaşına göre sürme olasılığı: P(en az h gün daha | olay a gündür sürüyor)
        if len(d):
            out[t]["surme"] = {str(a): {str(h): round(100 * float((d >= a + h).sum() / max((d >= a).sum(), 1))) for h in (1, 3, 5, 7, 10)} | {"n": int((d >= a).sum())} for a in (1, 3, 5, 7, 10, 14) if a >= r.EN_AZ[t] and (d >= a).sum() >= 15}
    return out


GEC = ((1, 5), (6, 10), (11, 15), (16, 20))


def gecisler(Z: dict) -> dict:
    """A rejiminin başladığı günden sonraki dilimlerde B'nin sıklığı eksi o takvim günlerinin (bütün kışlar) normali; kasım–mart, kış öbekli, bütün tabloda yanlış bulgu denetimi."""
    g, w, T = Z["gun"], Z["kis"], list(Z["tur"])
    N = siklik_kur(Z["var"], g, np.ones(len(g), bool))[_gun_no(g)]
    X = Z["var"] - N
    S = []
    for a in T:
        q = Z["kat_tur"] == a
        b0 = Z["kat_ilk"][q]
        ay = b0.astype("M8[M]").astype(int) % 12 + 1
        i = np.searchsorted(g, b0[(ay >= 11) | (ay <= 3)])
        i = i[(i + 20 < len(g))]
        i = i[w[np.minimum(i + 20, len(g) - 1)] == w[i]]
        if len(i) < 40:                                                   # az olayda "hiç görülmedi" sahte anlamlılık verir
            continue
        for ga, gb in GEC:
            D = X[i[:, None] + np.arange(ga, gb + 1)].mean(1)
            M = N[i[:, None] + np.arange(ga, gb + 1)].mean((0, 1))
            v, lo, hi, p = _oran(D * 100, np.ones((len(i), 1)), w[i])
            S += [{"a": a, "b": b, "gun": [ga, gb], "fark": v[k], "alt": lo[k], "ust": hi[k], "p": p[k], "normal": 100 * M[k], "n": len(i)} for k, b in enumerate(T)]
    p = np.array([x["p"] for x in S])
    an = r.bh(p, .1)
    y = [x | {"kendi": x["a"] == x["b"]} for x, q in zip(S, an) if q]
    ko = lambda x: {k: (round(float(q), 5 if k == "p" else 1) if isinstance(q, (float, np.floating)) else q) for k, q in x.items()}
    baska = sorted((x for x in y if not x["kendi"] and not (x["a"][:4] == x["b"][:4])), key=lambda x: x["p"])
    return {"n_sinama": len(p), "n_anlamli": int(an.sum()), "n_anlamli_baska_rejime": len(baska), "liste": [ko(x) for x in baska if x["gun"][0] >= 6][:60], "ilk_bes_gun": [ko(x) for x in baska if x["gun"][0] == 1][:40]}


def kumeler(E: dict, Z: dict, kl: dict) -> dict:
    """Bağımsız tanım: z500 sapmasının Atlantik–Avrupa kesiminde dört küme (Michelangeli ve ark. 1995 yolu, 14 bileşen, k-ortalama, kasım–mart). Kurallı türler kümelerle örtüşüyor mu?"""
    ay = E["gun"].astype("M8[M]").astype(int) % 12 + 1
    m = np.flatnonzero((ay >= 11) | (ay <= 3))
    i = np.searchsorted(kl["kis"], E["kis"][m])
    B = u.harmonik(E["gun"][m])
    j, l = np.flatnonzero((f.LA >= 25)), np.flatnonzero(f.LO <= 35)
    A = np.empty((len(m), len(j), len(l)), "f4")
    for w in np.unique(i):
        q = i == w
        A[q] = (E["z500"][m[q]] - np.tensordot(B[q], kl["n_z500"][w], 1))[:, j][:, :, l]
    X = (A * np.sqrt(np.cos(np.radians(f.LA[j])))[:, None]).reshape(len(m), -1)
    X = X - X.mean(0)
    _, U = np.linalg.eigh(X.T @ X)
    P = X @ U[:, ::-1][:, :14]
    C = s7i.kumele(P, 4)
    et = ((P[:, None] - C) ** 2).sum(-1).argmin(1)
    M = np.stack([A[et == c].mean(0) for c in range(4)])
    la, lo = f.LA[j], f.LO[l]
    ku = lambda x, k: x[..., (la >= k[0][0]) & (la <= k[0][1]), :][..., (lo >= k[1][0]) & (lo <= k[1][1])].mean((-2, -1))
    ad = {}
    olc = {"atlantik_sirti": ku(M, ((47.5, 62.5), (-45, -10))) - ku(M, ((50, 65), (0, 30))), "gronland_blokaji": ku(M, ((62.5, 80), (-60, -20))), "avrupa_blokaji": ku(M, ((50, 67.5), (0, 30)))}
    bos = list(range(4))
    for k, v in olc.items():
        c = max(bos, key=lambda q: v[q])
        ad[k] = c
        bos.remove(c)
    ad["zonal"] = bos[0]
    v = Z["var"][m]
    T = list(Z["tur"])
    out = {"pay": {k: round(100 * float((et == c).mean())) for k, c in ad.items()}, "siklik": {}}
    for t, k in (("atl_sirt", "atlantik_sirti"), ("gron_blok", "gronland_blokaji"), ("isk_blok", "avrupa_blokaji"), ("zonal", "zonal")):
        x = v[:, T.index(t)]
        out["siklik"][t] = {k2: round(100 * float(x[et == c].mean())) for k2, c in ad.items()} | {"beklenen": k}
    return out


def denetimler(E: dict, Z: dict, kl: dict) -> dict:
    g, w, T = Z["gun"], Z["kis"], list(Z["tur"])
    ay = g.astype("M8[M]").astype(int) % 12 + 1
    m = np.isin(ay, (12, 1, 2))
    V = lambda t: Z["var"][:, T.index(t)]
    S = lambda t, e="s": Z[e][:, T.index(t)]
    out = {}
    kap = lambda a, b: {"ikisi": round(100 * float((a & b).mean()), 1), "yalniz_bu": round(100 * float((a & ~b).mean()), 1), "yalniz_denetim": round(100 * float((b & ~a).mean()), 1), "denetimin_yakalanani": round(100 * float((a & b).sum() / max(b.sum(), 1))), "kappa": round(float(((a == b).mean() - (a.mean() * b.mean() + (~a).mean() * (~b).mean())) / (1 - (a.mean() * b.mean() + (~a).mean() * (~b).mean()))), 2)}
    # 1. NAO ve Grönland blokaj indeksi (Hanna ve ark. 2016: 60–80° K, 20–80° B ortalaması; burada 60–80° K, 20–80° B, takvim normaline göre)
    en = np.load(UFUK / "endeks.npz")
    j = (g - en["gun"].astype("M8[D]")[0]).astype(int)
    for ad in ("nao", "ao"):
        x = en[ad][j]
        ok = m & np.isfinite(x)
        out[ad] = {t: {"var": _kis_ort_ar(x, ok & V(t), w), "yok": _kis_ort_ar(x, ok & ~V(t), w)} for t in ("gron_blok", "atl_sirt", "isk_blok", "ural_blok", "zonal", "meridyonal")}
    i = np.searchsorted(kl["kis"], w)
    N = np.empty_like(E["z500"])
    for q in np.unique(i):
        N[i == q] = np.tensordot(u.harmonik(g[i == q]), kl["n_z500"][q], 1)
    gbi = f.kutu(E["z500"] - N, ((60, 80), (-80, -20)))
    out["gbi"] = {"bagint": round(float(np.corrcoef(gbi[m], S("gron_blok")[m])[0, 1]), 2), "var": _kis_ort_ar(gbi, m & V("gron_blok"), w), "yok": _kis_ort_ar(gbi, m & ~V("gron_blok"), w)}
    # 2. bir boyutlu Tibaldi–Molteni ve deponun harita ölçütü, aynı bölgede en az 15° (bağımsız kod)
    from havadrm.analysis import harita_alan as ha
    z = E["zn500"]
    tm = u.bloklu_n(z)
    lo = (d7.NLO + 180) % 360 - 180
    s = np.argsort(lo)
    tm, lo = tm[:, s], lo[s]
    H = ha.blok_an(E["z500"][m], f.LA, 2.5)
    for t in ("isk_blok", "ural_blok"):
        a, b = r.TUR[t][1][1]
        L, M = r.kosular(tm)
        x = ((L >= r.EN) & (-180 + 2.5 * M >= a) & (-180 + 2.5 * M < b)).any(1)
        out[f"{t}_tibaldi_molteni"] = kap(V(t)[m], x[m])
        y = H[:, (f.LA >= 50) & (f.LA <= 65)][..., (f.LO >= a) & (f.LO < b)].any((-2, -1))
        out[f"{t}_harita_alan"] = kap(V(t)[m], y)
    # 3. Grönland: Davini ve ark. 2012'nin tam ölçütü, 90°'ye uzanan yarıküre alanında (tahminde uygulanamaz)
    n = {la: int(round((90 - la) / 2.5)) for la in np.arange(20, 90.1, 2.5)}
    C = np.zeros((len(z), 144), bool)
    for la in np.arange(57.5, 72.6, 2.5):
        q = n[la]
        C |= (z[:, q] - z[:, q + 6] > 0) & (z[:, q - 6] - z[:, q] < -150)
    C = C[:, s]
    L, M = r.kosular(C)
    x = ((L >= r.EN) & (-180 + 2.5 * M >= -70) & (-180 + 2.5 * M < -20)).any(1)
    out["gron_blok_davini"] = kap(V("gron_blok")[m], x[m])
    # 4. 250 hPa gerçek jeti ile z500 jeostrofik jeti
    W = np.concatenate([d7.oku(UFUK / "era" / f"{k}.npz", ("u250",))["u250"] for k in range(ILK, SON + 1)])
    ub = u.b_kes(W)
    for ad, (a, b) in (("atl", (-60, 0)), ("avr", (0, 50))):
        la, hz = r.jet_yeri(ub[..., r._B(a):r._B(b) + 1].mean(-1), f.LA)
        e = list(Z["ek"])
        l5, h5 = Z["ek_v"][:, e.index(f"jet_la_{ad}")], Z["ek_v"][:, e.index(f"jet_hiz_{ad}")]
        out[f"jet_{ad}"] = {"enlem_bagint": round(float(np.corrcoef(la[m], l5[m])[0, 1]), 2), "enlem_farki_5_ici": round(100 * float((np.abs(la - l5)[m] <= 5).mean())), "hiz_bagint": round(float(np.corrcoef(hz[m], h5[m])[0, 1]), 2)}
    # 5. dalga paketi: 6. dalga çevresinde yarıküre zarfı (Zimin ve ark. 2003, Hilbert, k = 4–9)
    q = np.flatnonzero(m)[::3]
    dz = z[q] - np.concatenate([np.tensordot(u.harmonik(g[[k]]), _ZN[int(w[k])], 1) for k in q])
    jj = (d7.NLA >= 40) & (d7.NLA <= 60)
    c = np.cos(np.radians(d7.NLA[jj]))
    v = (np.roll(dz, -1, -1) - np.roll(dz, 1, -1))[:, jj] / (5 * f.KM * 1000 * c[:, None]) * (r.G0 / r._f(d7.NLA[jj]))[:, None]
    F = np.fft.fft((v * c[:, None]).sum(1) / c.sum(), axis=-1)
    k = np.arange(144)
    F[:, (k < 4) | (k > 9)] = 0
    zr = np.abs(2 * np.fft.ifft(F, axis=-1))[:, s]
    ic = (lo >= -47.5) & (lo <= 87.5)
    tep = lo[ic][zr[:, ic].argmax(1)]
    e = np.abs(tep - S("rossby", "lo")[q])
    out["dalga_zarfi"] = {"genlik_bagint": round(float(np.corrcoef(zr[:, ic].max(1), S("rossby")[q])[0, 1]), 2), "yer_10_ici": round(100 * float((e <= 10).mean())), "yer_20_ici": round(100 * float((e <= 20).mean()))}
    # 6. Akdeniz siklonu sayıları
    ak = Z["iz"][:, 7] < .5
    ga = Z["iz_ilk"].astype("M8[M]").astype(int) % 12 + 1
    q = ak & np.isin(ga, (12, 1, 2))
    out["siklon"] = {"iz_kis_djf": round(float(q.sum() / 64), 1), "iki_gun_ve_uzun_djf": round(float((q & (Z["iz"][:, 0] >= 2)).sum() / 64), 1), "ortalama_gun": round(float(Z["iz"][q, 0].mean()), 2)}
    return out


_ZN = {}


def vorteks_denetimi(Z: dict) -> dict:
    S = [e for e in json.loads((KAY / "havadrm/data/ssw.json").read_text(encoding="utf-8"))["olay"] if e["d"] < "2023-04"]
    L = []
    for e in S:
        d = np.datetime64(e["d"])
        q = np.isin(Z["kat_tur"], ("vort_bol", "vort_kay")) & (Z["kat_ilk"] <= d + 25 * G1) & (Z["kat_son"] >= d - 10 * G1)
        L.append({"gun": e["d"], "tur_10hpa": e["tur"], "bulunan": sorted({str(t) for t in Z["kat_tur"][q]})})
    say = lambda t, b: sum(b in x["bulunan"] for x in L if x["tur_10hpa"] == t)
    n = {t: sum(x["tur_10hpa"] == t for x in L) for t in ("bölünme", "kayma")}
    yak = lambda t: sum(any(a <= np.datetime64(e["d"]) + 25 * G1 and b >= np.datetime64(e["d"]) - 10 * G1 for e in S) for a, b in zip(Z["kat_ilk"][Z["kat_tur"] == t], Z["kat_son"][Z["kat_tur"] == t]))
    # denetim: 50 hPa 60° K rüzgârı olay günlerinde
    return {"n": n, "bolunme": {"isabet": say("bölünme", "vort_bol"), "yerine_kayma": say("bölünme", "vort_kay"), "hicbiri": sum(not x["bulunan"] for x in L if x["tur_10hpa"] == "bölünme")},
            "kayma": {"isabet": say("kayma", "vort_kay"), "yerine_bolunme": say("kayma", "vort_bol"), "hicbiri": sum(not x["bulunan"] for x in L if x["tur_10hpa"] == "kayma")},
            "olay": {t: {"toplam": int((Z["kat_tur"] == t).sum()), "ani_isinma_yakininda": yak(t)} for t in r.VORTEKS}, "liste": L}


def hata_ozeti() -> dict:
    Z = np.load(KOK / "rejim_hata.npz")
    out = {}
    yv = lambda x, n=1: None if not np.isfinite(x) else round(float(x), n)
    for ad in KUME:
        q = {k: Z[f"{ad}/{k}"] for k in ("tablo", "rejim", "pencere", "alan", "bolge", "sapma", "alt", "ust", "p", "n_kosu", "n_olay", "n_kis", "anlamli")}
        satir = lambda i: {k: (str(v[i]) if v.dtype.kind == "U" else bool(v[i]) if v.dtype.kind == "b" else int(v[i]) if v.dtype.kind == "i" else yv(v[i], 5) if k == "p" else yv(v[i], 2)) for k, v in q.items() if str(v[i]) != ""}
        ko, sonuc = np.argsort(np.where(np.isfinite(q["p"]), q["p"], 9)), {}
        for t in ("baslangic", "tahmin"):
            m = (q["tablo"] == t) & np.isfinite(q["p"])
            sonuc[t] = {"hucre": int(m.sum()), "p05_payi": yv(100 * (q["p"][m] < .05).mean()), "p01_payi": yv(100 * (q["p"][m] < .01).mean()), "anlamli": int(q["anlamli"][m].sum()), "aralik_yari_genisligi": {a: yv(np.median((q["ust"] - q["alt"])[m & (q["alan"] == a)] / 2)) for a in u.ALAN}, "en_guclu": [satir(i) for i in ko if m[i]][:20]}
        for t in ("siklik", "siklik_ham", "sureklilik"):
            sonuc[t] = [satir(i) for i in np.flatnonzero(q["tablo"] == t)]
        sonuc["egri"] = {t: {k: (int(Z[f"{ad}/egri/{t}/{k}"]) if k[0] == "n" else [yv(x) for x in Z[f"{ad}/egri/{t}/{k}"]]) for k in ("n_kosu", "n_olay", "tahmin", "gercek", "tahmin_yok", "gercek_yok")} for t in r.SEKTOR}
        sonuc["omur"] = {}
        for t in r.SEKTOR:
            d, a = Z[f"{ad}/omur/{t}/deger"], Z[f"{ad}/omur/{t}/aralik"]
            sonuc["omur"][t] = {k: [yv(d[i], 2), yv(a[0, i], 2), yv(a[1, i], 2)] for i, k in enumerate(("tahmin_gun", "gercek_gun", "fark_gun", "tahmin_bes_gun_payi", "gercek_bes_gun_payi"))} | {"n": [int(x) for x in Z[f"{ad}/omur/{t}/n"]]}
        out[ad] = json.loads(str(Z[f"{ad}/olcum"])) | sonuc
    return out


def ozet() -> None:
    E = era_b()
    Z = dict(np.load(KOK / "rejim_era.npz"))
    kl = dict(np.load(KOK / "rejim_klim.npz"))
    for w in np.unique(E["kis"]):
        a, b = egitim(int(w))
        if (a, b) not in _ZN:
            m = (E["kis"] >= a) & (E["kis"] <= b)
            _ZN[a, b] = _harmonik_normal(E["zn500"][m], E["gun"][m])
        _ZN[int(w)] = _ZN[a, b]
    va, si = vakalar(Z)
    O = np.load(KOK / "rejim_era00.npz")
    m0 = np.isin(O["gun"].astype("M8[M]").astype(int) % 12 + 1, (12, 1, 2))
    m1 = np.isin(Z["gun"].astype("M8[M]").astype(int) % 12 + 1, (12, 1, 2)) & np.isin(Z["gun"], O["gun"])
    out = {"sema": 1, "kis": [ILK, SON], "gun": len(Z["gun"]), "tur": {t: {"ad": r.AD[t], "en_az_gun": r.EN_AZ[t]} for t in TT}, "iklim": iklim(Z), "gecis": gecisler(Z),
           "olcum_ani": {t: [round(100 * float(Z["var"][m1, k].mean()), 1), round(100 * float(O["var"][m0, k].mean()), 1)] for k, t in enumerate(r.SEKTOR)},
           "dogrulama": {"vaka_kurali": "pencerenin en az yarısında var ve normal sıklığın en az iki katı; beklentiler sonuçlardan önce yazıldı", "vaka": va, "isabet": [sum(x["isabet"] for x in va), len(va)], "siklon": si, "vorteks": vorteks_denetimi(Z), "kume": kumeler(E, Z, kl), "denetim": denetimler(E, Z, kl)},
           "hata": hata_ozeti()}
    (KAY / "havadrm/analysis/rejim7j.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("isabet", out["dogrulama"]["isabet"], [(x["ad"], x["pay"], x["normal"]) for x in va if not x["isabet"]])


ALAN_AD = {"z500": ("500 hPa yüksekliğini", "m", "düşük", "yüksek"), "t850": ("850 hPa sıcaklığını", "°C", "soğuk", "sıcak"), "msl": ("yer basıncını", "hPa", "düşük", "yüksek")}


def hata_sec(rejimler: list[str], pencereler: list[str], tablo: str = "baslangic", kume: str = "hepsi", n: int = 5, bolgeler: list[str] | None = None) -> list[dict]:
    """`rejim_hata.npz`den sözleşmedeki `rejim.hata` satırları, p'ye göre sıralı. tablo: "baslangic" (koşu başlarken var olan rejim) ya da "tahmin" (üyelerin pencerede en çok gösterdiği beşte birlik koşular).
    Ek anahtarlar: tablo, p, n_kosu, n_kis. `anlamli` bütün tablonun (binlerce hücre) yanlış bulgu denetiminden geçmiş demektir; değilse sayı yalnız "en güçlü işaret"tir, kanıt değildir."""
    with np.load(KOK / "rejim_hata.npz") as Z:
        q = {k: Z[f"{kume}/{k}"] for k in ("tablo", "rejim", "pencere", "alan", "bolge", "sapma", "alt", "ust", "p", "n_kosu", "n_olay", "n_kis", "anlamli")}
    m = (q["tablo"] == tablo) & np.isin(q["rejim"], rejimler) & np.isin(q["pencere"], pencereler) & np.isfinite(q["p"]) & (np.isin(q["bolge"], bolgeler) if bolgeler else True)
    out = []
    for i in sorted(np.flatnonzero(m), key=lambda k: q["p"][k])[:n]:
        ad, birim, eksi, arti = ALAN_AD[str(q["alan"][i])]
        v, a, b = (round(float(q[k][i]), 1) for k in ("sapma", "alt", "ust"))
        g = PEN[str(q["pencere"][i])]
        t = lambda x: f"{x:+.1f}".replace(".", ",").replace("-", "−")
        kim = f"Koşu başlarken {r.AD[str(q['rejim'][i])].lower() if not str(q['rejim'][i]).startswith(('atl', 'gron', 'isk', 'ural', 'avr', 'akd')) else r.AD[str(q['rejim'][i])]} varken" if tablo == "baslangic" else f"Üyeler en çok {r.AD[str(q['rejim'][i])]} gösterdiğinde"
        out.append({"rejim": str(q["rejim"][i]), "bolge": str(q["bolge"][i]), "pencere": str(q["pencere"][i]), "alan": str(q["alan"][i]), "sapma": [v, a, b], "n_olay": int(q["n_olay"][i]), "anlamli": bool(q["anlamli"][i]), "tablo": tablo, "p": float(q["p"][i]),
                    "n_kosu": int(q["n_kosu"][i]), "n_kis": int(q["n_kis"][i]),
                    "cumle": f"{kim} GEFS {g[0]}–{g[1]}. günlerde {ad} ortalama {t(abs(v))[1:]} {birim} {arti if v > 0 else eksi} verdi (bölge {BOLGE[str(q['bolge'][i])][0]}; %90 aralık {t(a)} … {t(b)}; {int(q['n_olay'][i])} ayrı olay)."
                    + ("" if q["anlamli"][i] else " Binlerce hücre birlikte sınandığı için kanıt sayılmaz.")})
    return out


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
