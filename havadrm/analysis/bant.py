"""Karadeniz bandı: radarda denizden karaya uzanan ince, uzun yağış şeridini bulur ve Florya'ya göre yerini söyler.

Deniz etkisi bandını cepheden ayıran şey doğrultusudur: bant rüzgar BOYUNCA uzanır, cephe yağışı hareketine DİK uzanır.
Koşullar: en az 50 km uzun, en çok 45 km geniş, boyu eninin en az 3 katı, en az dörtte biri Karadeniz üzerinde ya da kıyısında başlıyor,
doğrultusu alçak seviye rüzgarına 35°'den yakın.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from ..sources.mgm_radar import IN_RANGE, KM_PER_PX, SIZE, STEP_MIN, to_xy
from .nowcast import _saat, motion
from .thermo import compass_uzun

EN_KISA, EN_GENIS, ORAN, DENIZ, ACI = 50.0, 45.0, 3.0, 0.25, 35.0
_Y, _X = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)


@lru_cache
def karadeniz() -> np.ndarray:
    return np.asarray(Image.open(Path(__file__).resolve().parents[1] / "data/karadeniz.png").convert("1"))


def _aci_farki(a: float, b: float) -> float:
    """İki doğrultu (yönsüz çizgi) arasındaki açı, 0–90"""
    d = abs(a - b) % 180
    return min(d, 180 - d)


def seritler(dbz: np.ndarray, ruzgar: float) -> list[dict]:
    """Bant koşullarını sağlayan yankı kümeleri. ruzgar: alçak seviye rüzgarının estiği yön (derece)."""
    z = ndi.gaussian_filter(np.where(IN_RANGE, dbz, 0), 1.5)
    e = ndi.binary_closing(z >= 5, iterations=3)
    lab, n = ndi.label(e, structure=np.ones((3, 3)))
    deniz, out = karadeniz(), []
    for i, s in enumerate(ndi.find_objects(lab), 1):
        m = lab[s] == i
        alan = m.sum() * KM_PER_PX ** 2
        if alan < 250:
            continue
        y, x = _Y[s][m], _X[s][m]
        w = np.maximum(z[s][m], 1)
        cy, cx = np.average(y, weights=w), np.average(x, weights=w)
        c = np.cov(np.stack([x - cx, cy - y]), aweights=w)      # x doğu, y kuzey
        d, v = np.linalg.eigh(c)
        bx, by = v[:, 1]
        boyuna = (x - cx) * bx + (cy - y) * by
        a0, a1 = np.percentile(boyuna, [3, 97])
        boy = (a1 - a0) * KM_PER_PX
        en = alan / max(boy, 1)
        yon = math.degrees(math.atan2(bx, by)) % 180            # bandın doğrultusu, pusula açısı
        pay = float(deniz[s][m].mean())
        if boy >= EN_KISA and en <= EN_GENIS and boy / en >= ORAN and pay >= DENIZ and _aci_farki(yon, ruzgar) <= ACI:
            out.append({"boy": boy, "en": en, "yon": yon, "deniz": pay, "cx": cx, "cy": cy, "bx": bx, "by": by, "a0": a0, "a1": a1,
                        "dbz": float(np.percentile(dbz[s][m], 95))})
    return out


def _kesit(dbz: np.ndarray, b: dict, a: float, yarim: float = 60.0) -> np.ndarray:
    """Banda dik kesit: eksenden −80…80 km uzaklıkta ortalama yankı; bandın hedefe yakın kısmında"""
    k = yarim / KM_PER_PX
    u, s = np.meshgrid(np.arange(max(b["a0"], a - k), min(b["a1"], a + k) + 1, 2), np.arange(-80, 81) / KM_PER_PX)
    # dik yön: bandın solu (kuzey bileşeni artı olacak biçimde)
    nx, ny = (-b["by"], b["bx"]) if b["bx"] >= 0 else (b["by"], -b["bx"])
    x, y = b["cx"] + u * b["bx"] + s * nx, b["cy"] - (u * b["by"] + s * ny)
    return ndi.map_coordinates(dbz, [y, x], order=1, mode="constant").mean(1)


def kayma(stack: np.ndarray, b: dict, a: float) -> float | None:
    """Bandın yana kayma hızı, km/sa (artı: dik yönün artı tarafına). Son yarım saatin kesitleri eşlenir."""
    P = [ndi.gaussian_filter1d(_kesit(z, b, a), 3) for z in stack[-7:]]
    hiz = []
    for g in (3, 4, 5, 6):
        if len(P) <= g:
            continue
        p, q = P[-1 - g], P[-1]
        if p.max() < 1 or q.max() < 1:
            continue
        kay = range(-25, 26)
        r = [float(np.corrcoef(p[30:-30], q[30 + k:len(q) - 30 + k])[0, 1]) for k in kay]
        k = int(np.nanargmax(r))
        if r[k] >= 0.6 and abs(kay[k]) < 25:
            hiz.append(kay[k] / (g * STEP_MIN / 60))
    return float(np.median(hiz)) if len(hiz) >= 2 else None


def denizden(ruzgar: float | None) -> bool:
    return ruzgar is not None and abs((ruzgar - 25 + 180) % 360 - 180) <= 80


def hareket(stack: np.ndarray, steer=None, ruzgar: float | None = None) -> dict:
    """Radar hareketi; bant varsa çevresi (60 km, 110 km'de sönerek) bandın yana kaymasıyla taşınır.

    Hücreler bant boyunca akar ama bant kaynağında (denizde) yenilenir: gövdesi yalnız yana kayar. Hücre hızıyla taşınırsa bant yanlışlıkla akıp gider."""
    mv = motion(stack, steer)
    if not denizden(ruzgar):
        return mv
    for b in seritler(stack[-1], ruzgar):
        v = kayma(stack, b, 0.0)
        if v is None:
            continue
        nx, ny = (-b["by"], b["bx"]) if b["bx"] >= 0 else (b["by"], -b["bx"])
        x, y = _X - b["cx"], b["cy"] - _Y
        u = x * b["bx"] + y * b["by"]
        d = np.hypot(np.maximum(np.maximum(b["a0"] - u, u - b["a1"]), 0), np.maximum(np.abs(x * nx + y * ny) - b["en"] / 2 / KM_PER_PX, 0)) * KM_PER_PX
        w = np.clip((110 - d) / 50, 0, 1)
        mv = mv | {"u": mv["u"] * (1 - w) + v * nx * w, "v": mv["v"] * (1 - w) + v * ny * w, "source": "radar"}
    return mv


def bul(stack: np.ndarray, hedef: tuple[float, float], ad: str, ruzgar: float | None, fark: float | None, tur: str | None, t0) -> dict:
    """stack: [kare, y, x] dBZ. fark: deniz suyu − 1500 m sıcaklığı. tur: "kar", "sulu kar", "yağmur" (hedefteki tür tahmini).

    t0: son karenin zamanı. → {var, metin[], …}; bant yoksa {var: False}"""
    if not denizden(ruzgar):
        return {"var": False}
    B = seritler(stack[-1], ruzgar)
    if not B:
        return {"var": False}
    hx, hy = to_xy(*hedef)
    for b in B:
        u, w = hx - b["cx"], b["cy"] - hy
        b["a"] = u * b["bx"] + w * b["by"]
        nx, ny = (-b["by"], b["bx"]) if b["bx"] >= 0 else (b["by"], -b["bx"])
        b["n"] = (nx, ny)
        b["s"] = (u * nx + w * ny) * KM_PER_PX                  # hedefin eksene dik uzaklığı (artı: dik yönün artı tarafında)
        disi = max(b["a0"] - b["a"], b["a"] - b["a1"], 0) * KM_PER_PX
        b["uzak"] = max(abs(b["s"]) - b["en"] / 2, 0) + disi
        b["disi"] = disi
    b = min(B, key=lambda q: q["uzak"])
    v = kayma(stack, b, float(np.clip(b["a"], b["a0"], b["a1"])))
    tam = lambda k: compass_uzun(math.degrees(math.atan2(b["n"][0] * k, b["n"][1] * k)) % 360)
    gercek = bool(fark is not None and fark >= 13)
    isim = {"kar": "kar bandı", "sulu kar": "sulu kar bandı", "yağmur": "yağmur bandı"}.get(tur or "", "yağış bandı")
    L = [f"Karadeniz'den gelen bir {isim} var: yaklaşık {round(b['boy'], -1):.0f} km uzun, {b['en']:.0f} km geniş."]
    icinde, gelis = bool(b["uzak"] < 1), None
    if icinde:
        L.append(f"{ad} bandın içinde.")
    elif b["disi"] > 15:
        L.append(f"Bant {ad} hizasına uzanmıyor; ucu {b['disi']:.0f} km uzakta.")
    else:
        L.append(f"Bant {ad}'nın {max(1, b['uzak']):.0f} km {tam(-1 if b['s'] > 0 else 1)} tarafında.")
    if v is None:
        L.append("Yana kayması henüz ölçülemiyor.")
    elif abs(v) < 4:
        L.append("Yerinde duruyor: altında kalan yerde yağış birikir.")
    else:
        L.append(f"{tam(1 if v > 0 else -1).capitalize()} yönüne saatte {abs(v):.0f} km kayıyor.")
        yaklas = v * b["s"] > 0
        if icinde:
            gelis = -max(b["en"] / 2 + b["s"] * (1 if v > 0 else -1), 1) / abs(v) * 60      # eksi: çıkışa kalan süre
            L.append(f"Bu hızla {ad}'dan saat {_saat(t0, -gelis)} civarında çıkar.")
        elif yaklas and b["disi"] <= 15:
            gelis = b["uzak"] / abs(v) * 60
            L.append(f"Bu hızla {ad}'ya saat {_saat(t0, gelis)} civarında ulaşır." if gelis <= 240 else f"Bu hızla {ad}'ya 4 saatten önce ulaşmaz.")
        elif not yaklas:
            L.append(f"{ad}'dan uzaklaşıyor.")
    if not gercek and fark is not None:
        L.append(f"Deniz ile 1500 metre arasındaki fark {fark:.0f}°; kendi kendini besleyen deniz etkisi için en az 13° gerekir, bant kısa ömürlü olabilir.")
    uc = [[round(float(b["cx"] + a * b["bx"]), 1), round(float(b["cy"] - a * b["by"]), 1)] for a in (b["a0"], b["a1"])]
    return {"var": True, "metin": L, "boy": round(b["boy"]), "en": round(b["en"]), "yon": round(b["yon"]), "uzak": round(b["uzak"]), "icinde": icinde,
            "kayma": None if v is None else round(v, 1), "gelis": None if gelis is None else round(gelis), "dbz": round(b["dbz"]), "tur": tur,
            "deniz_etkisi": gercek, "uc": uc, "sayi": len(B)}

