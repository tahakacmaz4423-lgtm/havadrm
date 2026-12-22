"""Termodinamik yardımcılar."""
from __future__ import annotations

import numpy as np


def rh_from_dewpoint(t: np.ndarray, td: np.ndarray) -> np.ndarray:
    """Magnus formülüyle bağıl nem (%)."""
    a, b = 17.625, 243.04
    es = np.exp(a * t / (b + t))
    e = np.exp(a * td / (b + td))
    return np.clip(100.0 * e / es, 1.0, 100.0)


def wet_bulb_stull(t: np.ndarray, rh: np.ndarray) -> np.ndarray:
    """Stull (2011) ıslak termometre yaklaşımı (°C). Deniz seviyesine yakın basınç için geçerli."""
    t = np.asarray(t, dtype=float)
    rh = np.clip(np.asarray(rh, dtype=float), 5.0, 99.0)
    return (
        t * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
        + np.arctan(t + rh)
        - np.arctan(rh - 1.676331)
        + 0.00391838 * rh ** 1.5 * np.arctan(0.023101 * rh)
        - 4.686035
    )


def wet_bulb(t: np.ndarray, td: np.ndarray) -> np.ndarray:
    return wet_bulb_stull(t, rh_from_dewpoint(t, td))


def zonal_wind(speed: np.ndarray, direction_deg: np.ndarray) -> np.ndarray:
    """Meteorolojik yön (rüzgarın geldiği yön) ve hızdan u bileşeni (batıdan esen +)."""
    return -np.asarray(speed) * np.sin(np.deg2rad(direction_deg))


def meridional_wind(speed: np.ndarray, direction_deg: np.ndarray) -> np.ndarray:
    return -np.asarray(speed) * np.cos(np.deg2rad(direction_deg))


def in_sector(direction_deg: np.ndarray, sector: tuple[float, float]) -> np.ndarray:
    """Yön, saat yönünde lo→hi sektöründe mi (360 geçişini destekler)."""
    lo, hi = sector
    d = np.mod(direction_deg, 360.0)
    if lo <= hi:
        return (d >= lo) & (d <= hi)
    return (d >= lo) | (d <= hi)


def vector_mean_direction(direction_deg: np.ndarray, axis: int = -1) -> np.ndarray:
    r = np.deg2rad(direction_deg)
    s = np.nanmean(np.sin(r), axis=axis)
    c = np.nanmean(np.cos(r), axis=axis)
    return np.mod(np.rad2deg(np.arctan2(s, c)), 360.0)


_COMPASS = ["K", "KKD", "KD", "DKD", "D", "DGD", "GD", "GGD", "G", "GGB", "GB", "BGB", "B", "BKB", "KB", "KKB"]


def compass_tr(direction_deg: float) -> str:
    """Türkçe pusula (K=kuzey, D=doğu, G=güney, B=batı)."""
    i = int((float(direction_deg) % 360) / 22.5 + 0.5) % 16
    return _COMPASS[i]


_UZUN = {"K": "kuzey", "D": "doğu", "G": "güney", "B": "batı", "KD": "kuzeydoğu", "GD": "güneydoğu", "GB": "güneybatı",
         "KB": "kuzeybatı"}


def compass_uzun(direction_deg: float) -> str:
    """Sekiz yönün açık adı (cümle içinde kullanmak için)."""
    i = int((float(direction_deg) % 360) / 45 + 0.5) % 8
    return _UZUN[("K", "KD", "D", "GD", "G", "GB", "B", "KB")[i]]
