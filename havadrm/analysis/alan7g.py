"""7G alan kaydı: üyelerin gerçek alanlarından `fizik7g` ölçüleri. Ağ, saat, karar yok; indirme `araclar/alan7g_kayit.py`de ya da sabah çalışmasının sakladığı alanlardadır.

Girdi ürün başına 2,5° sektör alanlarıdır (20–80° kuzey, 90° batı–130° doğu), günde bir an (00 UTC), koşunun kendi günleri: eksik gün eklenmez, koşular birleştirilmez.
  gefs  NCEP GEFS, 31 üye, 35 gün        ifs   ECMWF IFS ENS, 50 üye, 15 gün
  aifs  ECMWF AIFS ENS, 51 üye, 15 gün: IFS ile aynı kurum ve aynı başlangıç bozulmaları; ayrı bir oy değil, aynı ailenin ikinci dinamiğidir
GEM topluluğunun üst seviye rüzgârı ve alanları açık değildir; yalnız beş noktadaki değerleri okunur (`gem_olcu`) ve ayrı gösterilir, kayda ve paylara girmez.
Jet düzeyi ürünün verdiği gerçek düzeydir (`jet_hpa`); rüzgârı olmayan üründe jet, taşınım ve yörünge ölçülmez, sıcaklıktan türetilmez.
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import anomali, fizik7g as f, systems

SEMA = "alan7g/1"
AILE = {"gefs": "NCEP", "ifs": "ECMWF", "aifs": "ECMWF", "gem": "CMC"}
KISA = {"gefs": "GEFS", "ifs": "ECMWF IFS", "aifs": "ECMWF AIFS", "gem": "GEM"}
FARK = {"gefs": "gfs05", "ifs": "ecmwf_ifs025", "aifs": "ecmwf_ifs025"}          # normalle arasındaki ölçülmüş düzey farkı; GEM'inki ölçülmedi, sıfır alınır ve yazılır
HARITA = (np.arange(75, 29.9, -5.0), np.arange(-60, 75.1, 5.0))                   # ayrışma bölgesi ve öncü düzen için saklanan sapma alanları
HARITA_GUN = 18
KUSAK = {"atlantik": (-60, -10), "avrupa": (-10, 40), "ural": (40, 90)}
_dunya = (np.ix_([int(round((90 - x) / 2.5)) for x in f.LA], [int(round((x % 360) / 2.5)) for x in f.LO]))


def sektor(x: np.ndarray) -> np.ndarray:
    """[..., 61 enlem 90..−60, 144 boylam 0..357,5] → sektör."""
    return x[..., _dunya[0], _dunya[1]]


def _normal(ad: str, alan: str, gun: list[date]) -> np.ndarray:
    n = anomali.normal(alan, gun)
    if ad in FARK:
        n = n + anomali._const()[f"fark_{FARK[ad]}_{alan}"]
    return sektor(n)


def _int(x, k):
    return np.where(np.isfinite(x), np.clip(np.rint(np.nan_to_num(x) * k), -32767, 32767), -32768).astype("int16")


@lru_cache(1)
def _normal20() -> dict:
    return json.loads((Path(__file__).parent / "sinama7g.json").read_text(encoding="utf-8"))["normal"]


def _nokta_normal(k: str, F: dict[str, np.ndarray]) -> np.ndarray:
    """Ölçünün alandaki değeri: F normal alanıysa ölçünün normali [gün]."""
    if k == "ist":
        return f.nokta(F["t850"], *f.IST)
    if k == "balkan":
        return np.mean([f.nokta(F["t850"], 45, x) for x in (20, 30)], 0)
    if k == "oluk":
        return np.mean([f.nokta(F["z500"], 40, x) for x in (20, 30)], 0)
    return f.kutu(F["t850"], f.KAPI[k[:-2]])


def duzelt(ad: str, M: dict[str, np.ndarray], gun: list[str], bugun: str) -> dict[str, np.ndarray]:
    """Eşikle karşılaştırılan ölçüleri geçmiş sınamanın tanımına getirir (yerinde değiştirir).

    1. Normal: NCEP 1991–2020 yerine ERA5'in son 20 kışı; ürünün iki normal arasındaki düzey farkı ECMWF'inkiyle ERA5'e bağlanır (GEM'inki ölçülmediği için bağlanmaz).
    2. GEFS'in vade kayması (`systems.DRIFT`; İstanbul için Balkanlar'ınki kullanılır). ECMWF ve AIFS'in bugünkü sürümde kayması ölçülmedi, düzeltilmez."""
    G, C = [date.fromisoformat(g) for g in gun], _normal20()["kat"]
    F = {a: _normal("gem" if ad == "gem" else "ifs", a, G) for a in ("t850", "z500")}
    w = 2 * np.pi * np.array([g.timetuple().tm_yday - 1 for g in G]) / 365.25
    H = np.stack([np.ones(len(G)), np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w)], 1)
    vade = [(g - date.fromisoformat(bugun)).days for g in G]
    for k, c in C.items():
        if k in M:
            M[k] = M[k] + (_nokta_normal(k, F) - H @ np.array(c)).astype("float32")
            if ad == "gefs" and k in ("ist", "balkan", "oluk"):
                q = "oluk" if k == "oluk" else "balkan"
                M[k] = M[k] + (np.interp(vade, systems.DRIFT_LEAD, systems.DRIFT["gfs05"][q]) * f.GOS_SD[q]).astype("float32")
    return M


def olculer(ad: str, X: dict[str, np.ndarray], gun: list[str]) -> dict[str, np.ndarray]:
    """X: z500 (m), t850 (°C), msl (hPa), varsa u850/v850/uj/vj (m/s), hepsi [üye, gün, LA, LO] → ölçüler [üye, gün]."""
    G = [date.fromisoformat(g) for g in gun]
    S = {a: X[a] - _normal(ad, a, G)[None] for a in ("z500", "t850", "msl") if a in X}
    n, d = X["t850"].shape[:2]
    ruz = "u850" in X
    M: dict[str, np.ndarray] = {}
    if ruz:
        M |= f.olcumler(X, S["t850"])
        m, g = np.meshgrid(np.arange(n), np.arange(d), indexing="ij")
        M["iz"] = f.yorunge(X["u850"], X["v850"], g.ravel(), m.ravel()).reshape(n, d, len(f.BASLA), len(f.GERI_SAAT), 2)
    else:
        M |= {"ist": f.nokta(S["t850"], *f.IST)} | {f"{k}_t": f.kutu(S["t850"], q) for k, q in f.KAPI.items()}
    M["balkan"] = np.mean([f.nokta(S["t850"], 45, x) for x in (20, 30)], 0)
    M["oluk"] = np.mean([f.nokta(S["z500"], 40, x) for x in (20, 30)], 0)
    for k, q in TURKIYE.items():
        M[f"tr_{k}"] = f.nokta(S["t850"], *q)
    M["z_tr"], M["p_tr"] = f.nokta(S["z500"], *f.IST), f.nokta(S["msl"], *f.IST) if "msl" in S else np.full((n, d), np.nan)
    M["tm"] = f.bloklu(X["z500"])
    for t in ("oluk", "sirt"):
        M |= {f"{t}_{k}": v for k, v in f.eksen(X["z500"], t).items()}
    if "uj" in X:
        M |= {f"jet_{k}": v for k, v in f.jet(X["uj"], X["vj"]).items()}
    j, i = [int(round((80 - x) / 2.5)) for x in HARITA[0]], [int(round((x + 90) / 2.5)) for x in HARITA[1]]
    k = min(d, HARITA_GUN)
    M["h_z"], M["h_t"] = _int(S["z500"][:, :k][:, :, j][..., i], 1), _int(S["t850"][:, :k][:, :, j][..., i], 10)
    return {k: v if v.dtype in (bool, np.int16) else v.astype("float32") for k, v in M.items()}


TURKIYE = {"bati": (39.5, 28.0), "ic": (39.5, 34.0), "dogu": (39.5, 41.0), "guney": (36.75, 32.0)}


def kayit(U: dict, gun: str, kesim: str) -> dict:
    """U: {ürün: {kosu, yayin, uye, gun, jet_hpa, alan: {...}}} → {"bilgi", "ÜRÜN.ölçü": dizi}. Alan sözlüğü ürün ürün üreteç olabilir (bellek)."""
    out, B = {}, {"sema": SEMA, "gun": gun, "kesim": kesim, "urun": {}}
    for ad, u in U.items():
        M = duzelt(ad, olculer(ad, u["alan"], u["gun"]), u["gun"], gun)
        out |= {f"{ad}.{k}": v for k, v in M.items()}
        B["urun"][ad] = {k: u.get(k) for k in ("kosu", "yayin", "uye", "gun", "jet_hpa")} | {"ruzgar": "u850" in u["alan"], "duzey_farki": ad in FARK, "eksik": sorted({u["gun"][d] for d in range(len(u["gun"])) if not np.isfinite(M["ist"][:, d]).any()})}
    return out | {"bilgi": B}


def kaydet(p: Path, K: dict) -> None:
    np.savez_compressed(p, bilgi=np.array(json.dumps(K["bilgi"], ensure_ascii=False)), **{k: v.astype("float16") if v.dtype == np.float32 else v for k, v in K.items() if k != "bilgi"})


def oku(p: Path) -> dict:
    with np.load(p, allow_pickle=False) as z:
        K = {k: z[k].astype("float32") if z[k].dtype == np.float16 else z[k] for k in z.files if k != "bilgi"} | {"bilgi": json.loads(str(z["bilgi"]))}
    if K["bilgi"].get("sema") != SEMA:
        raise ValueError(f"alan kaydının sürümü farklı: {K['bilgi'].get('sema')}")
    return K


def gem_olcu(X: dict, bugun: str) -> dict:
    """`ek7g.gem` → {"uye", "gun", "ist", "balkan", "oluk"} normalden sapma [üye, gün]. GEM'in düzey farkı ölçülmemiştir (GEFS'ten 0,3–1 °C ılık okur), düzeltilmez."""
    G = [date.fromisoformat(g) for g in X["gun"]]
    N = {a: _normal("gem", a, G) for a in ("z500", "t850")}
    s = lambda a, i: X[a][:, :, i] - f.nokta(N[a], *X["nokta"][i])[None]
    return {"uye": X["uye"], "gun": X["gun"]} | duzelt("gem", {"ist": s("t850", 0), "balkan": (s("t850", 1) + s("t850", 2)) / 2, "oluk": (s("z500", 3) + s("z500", 4)) / 2}, X["gun"], bugun)


def urun(K: dict, ad: str) -> dict:
    """Bir ürünün ölçüleri, ön eksiz."""
    return {k.split(".", 1)[1]: v for k, v in K.items() if k.startswith(ad + ".")}
