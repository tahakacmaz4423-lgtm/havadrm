"""HAVADRM'ın kendi saatlik modeli: ham atmosfer alanlarından yağış olasılığı, türü ve şiddeti.

Hazır tahmin (hava kodu, kar tahmini, olasılık) okunmaz. Girdiler sıcaklık, nem, rüzgar, yağış akısı ve üst seviye alanlarıdır; bunların
İstanbul'da neye dönüştüğü Atatürk, Sabiha Gökçen, Sarıyer ve Kartal gözlemlerinden öğrenilmiştir (`araclar/model_egitim.py`).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .thermo import wet_bulb_stull

YOL = Path(__file__).resolve().parents[1] / "data/kendi_model.json"
# olay → (özellik kümesi, açıklama)
OLAY = {"yagis": "yagis", "kar": "tur", "karma": "tur", "orta_kar": "siddet", "yogun_kar": "siddet", "cok_yogun_kar": "siddet",
        "orta_yagmur": "siddet", "yogun_yagmur": "siddet"}


# Ortak görüş düzeltmesi bunlara uygulanmaz: son 4 kışta yalnız 7 yoğun kar saati var, onlardan öğrenilen düzeltme şiddeti sıfıra bastırıyordu
KAR_SIDDET = ("orta_kar", "yogun_kar", "cok_yogun_kar")


def fetch(wd: np.ndarray) -> np.ndarray:
    """Rüzgarın Karadeniz'den gelme derecesi (0–1): 25° yönünde 1, 25°±75° dışında 0."""
    return np.clip(np.cos(np.radians(wd - 25.0) * 90 / 75), 0, None) * (np.abs((wd - 25 + 180) % 360 - 180) < 75)


def deniz(sst, t850, wd, ws) -> np.ndarray:
    """Deniz etkisi gücü: (deniz − 850 hPa farkının 10°'yi aşan kısmı) × yön × rüzgar (0–1 arası doygun)."""
    return np.clip(sst - t850 - 10.0, 0, 15) / 5 * fetch(wd) * np.clip(ws / 8.0, 0, 1.5)


def ozellik(a: dict) -> dict[str, np.ndarray]:
    """Ham alanlar → özellik matrisleri [..., k]. a: mm (o saat), once, sonra (komşu saatler), t, rh, t850, wd850, ws850, sst"""
    t, rh = a["t"], np.clip(a["rh"], 5, 100)
    tw = wet_bulb_stull(t, rh)
    L = lambda x: np.log1p(10 * np.clip(x, 0, None))
    w = a["wd850"], a["ws850"]
    d = np.where(np.isfinite(w[0]) & np.isfinite(w[1]), deniz(a["sst"], a["t850"], *(np.nan_to_num(x) for x in w)), 0.0)   # rüzgarı olmayan üye: etkisiz say
    bir, m, k = np.ones_like(t), L(a["mm"]), L((a["once"] + a["sonra"]) / 2)
    n = (rh - 80) / 10
    isl = 1 - np.exp(-np.maximum(np.maximum(a["mm"], a["once"]), a["sonra"]).clip(0) / .05)      # model bu üç saatte hiç yağış görüyor mu (0–1)
    e = np.minimum(d, 2.0)
    return {
        "yagis": np.stack([bir, m, k, np.minimum(m, k), n, np.clip(n, 0, None) ** 2, isl, e, e * isl, e * k], -1),
        "tur": np.stack([bir, np.clip(tw, -4, 8), np.clip(t, -4, 10), np.clip(a["t850"] + 5, -8, 10)], -1),
        "siddet": np.stack([bir, m, k, n, np.clip(t, -8, 15) / 5, d], -1),
    }


def sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


@lru_cache
def katsayi() -> dict:
    return json.loads(YOL.read_text())


def puan(a: dict, k: dict | None = None) -> dict[str, np.ndarray]:
    """Bir modelin alanlarından her olay için logit."""
    k = k or katsayi()
    X = ozellik(a)
    P = {o: X[g] @ np.array(k["w"][o]) for o, g in OLAY.items()}
    P["kuru"] = (1 - X["yagis"][..., 6]) * X["yagis"][..., 7]      # bant koşulu var ama model kuru
    return P


def birlestir(P: list[dict], k: dict | None = None) -> dict[str, np.ndarray]:
    """Birkaç modelin logitleri → olasılıklar. Eksik model (NaN) atlanır; ortak görüşün keskinliği eğitimde ölçülmüştür."""
    k = k or katsayi()
    out = {}
    for o in OLAY:
        x = np.stack([p[o] for p in P])
        n = np.isfinite(x).sum(0)
        if o in KAR_SIDDET:
            out[o] = np.where(n > 0, np.nansum(sig(x), 0) / np.maximum(n, 1), np.nan)
            continue
        m = np.where(n > 0, np.nansum(x, 0) / np.maximum(n, 1), np.nan)
        a, b, *c = k["ortak"][o]
        f = np.clip((n - 1) / 2, 0, 1)                       # tek modelde düzeltme yok, üç ve fazlasında tam
        z = f * a + (1 + f * (b - 1)) * m
        if c:                                                # deniz bandı koşulu varken bütün modeller kuruysa yalancı alarm: ceza da ölçülmüştür
            q = np.stack([p["kuru"] for p in P])
            z = z + f * c[0] * np.where(n > 0, np.nansum(np.where(np.isfinite(x), q, 0), 0) / np.maximum(n, 1), 0)
        out[o] = sig(z)
    return out


def vadele(p: float, saat: float, k: dict | None = None) -> float:
    """Yağış olasılığını kaç saat sonrası için söylendiğine göre düzeltir.

    Katsayılar 0,2 dolayındaki olasılıkların uzak saatlerde fazla düşük, 0,9 dolayındakilerin fazla yüksek kaldığını gösterdi. 24 ve 48 saat önceden
    verilmiş tahminlerden öğrenildi (`araclar/onceki_olcum.py`); aradaki saatlere doğrusal geçilir, 48 saatten sonrası 48 saat gibidir."""
    v = (katsayi() if k is None else k).get("vade")
    if not v or not np.isfinite(p) or saat <= 0 or p <= 0 or p >= 1:
        return p
    a, b = (np.interp(saat, [0, 24, 48], [x0, v[0][i], v[1][i]]) for i, x0 in ((0, 0.0), (1, 1.0)))
    return float(sig(a + b * np.log(p / (1 - p))))


def kuvvetlenme(p: list[float]) -> float:
    """Kar beklenen günde en az bir saatin orta ya da yoğun (havalimanı ölçüsü) geçme olasılığı; önce hafif yağması şart değildir.

    p: kar beklenen saatlerin orta_kar olasılıkları. Saatini söylemek zordur, gününü söylemek daha kolaydır: 18 kışta (ERA5) öğrenildi ve
    dışarıda bırakılan kışlarda sınandı (beceri 0,41). Gerçek tahminlerde yalnız 7 fırtına var (beceri 0,13; aralığı sıfırı içerir), yani
    orada henüz kanıtlanmadı (`araclar/siddet_olcum.py`)."""
    q = float(np.clip(1 - np.prod(1 - np.clip(np.nan_to_num(np.asarray(p, float)), 0, .99)), 1e-3, .999)) if len(p) else 0.0
    return float(sig(-0.803 + 0.711 * np.log(q / (1 - q)))) if q else 0.0


KAR = ("hafif kar", "kar", "yoğun kar", "çok yoğun kar")
YAGMUR = ("hafif yağmur", "yağmur", "şiddetli yağmur")


def sinif(P: dict[str, float], esik: dict | None = None) -> str:
    """Bir saatin olasılıkları → ikon kodu: "" (yağış yok), y1–y3, s (sulu kar), k1–k4. Eşikler, her sınıf gözlemdeki sıklığıyla çıksın diye seçilmiştir."""
    e = esik or katsayi()["esik"]
    if not P["yagis"] >= e["yagis"]:
        return ""
    if not P["karma"] >= .5:
        return "y3" if P["yogun_yagmur"] >= e["yogun_yagmur"] else "y2" if P["orta_yagmur"] >= e["orta_yagmur"] else "y1"
    if P["kar"] < .5:
        return "s"
    return next((f"k{n}" for n, o in ((4, "cok_yogun_kar"), (3, "yogun_kar"), (2, "orta_kar")) if P[o] >= e[o]), "k1")
