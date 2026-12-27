"""MJO: Wheeler–Hendon RMM indeksi (Avustralya BoM) ve basit yayılım ekstrapolasyonu."""
from __future__ import annotations

import math
from datetime import date, timedelta

from .. import kaynak, net
from ..config import simdi
from ..net import FetchError, fetch_text

RMM_URL = "https://www.bom.gov.au/clim_data/IDCKGEM000/rmm.74toRealtime.txt"


def parse_rmm(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        p = line.split()
        if len(p) < 7 or not p[0].isdigit():
            continue
        try:
            d = date(int(p[0]), int(p[1]), int(p[2]))
            r1, r2 = float(p[3]), float(p[4])
            phase, amp = int(float(p[5])), float(p[6])
        except (ValueError, OverflowError):
            continue
        if not all(map(math.isfinite, (r1,r2,amp))) or not 0 <= amp <= 50 or abs(r1) > 50 or abs(r2) > 50 or not 1 <= phase <= 8:
            continue
        out.append({"date": d, "rmm1": r1, "rmm2": r2, "phase": phase, "amp": amp})
    return out


def phase_from_rmm(r1: float, r2: float) -> int:
    """RMM1/RMM2 uzayında faz (1–8). Faz 1: açı 180–225°, saat yönünün tersine ilerler."""
    ang = math.degrees(math.atan2(r2, r1)) % 360
    return int(((ang - 180) % 360) // 45) + 1


def extrapolate(last: dict, days: int, period_days: float = 45.0, efold_days: float = 25.0) -> list[dict]:
    """MJO'yu tipik doğuya yayılım hızıyla (≈45 günlük döngü) ve genlik sönümüyle ileri taşır.

    Dinamik model tahmini değildir; büyük ölçek rejim çarpanı için kaba bir yönlendirmedir.
    """
    r1, r2 = last["rmm1"], last["rmm2"]
    amp0 = math.hypot(r1, r2)
    ang0 = math.atan2(r2, r1)
    omega = 2 * math.pi / period_days  # RMM uzayında saat yönünün tersine
    out = []
    for k in range(1, days + 1):
        amp = amp0 * math.exp(-k / efold_days)
        ang = ang0 + omega * k
        x, y = amp * math.cos(ang), amp * math.sin(ang)
        out.append({
            "date": last["date"] + timedelta(days=k),
            "rmm1": x, "rmm2": y, "amp": amp, "phase": phase_from_rmm(x, y),
            "extrapolated": True,
        })
    return out


OLCUM_GUN = 4                  # son ölçüm bundan eskiyse ekranda "eski" yazılır


def _kontrol(text: str) -> None:
    if not parse_rmm(text):
        raise ValueError("RMM satırı yok")


def load() -> list[dict]:
    """Günlük ölçümler, tarih sırasıyla; bugünün UTC tarihinden sonraki satır ölçüm olamaz, atılır."""
    try:
        text = fetch_text(RMM_URL, ttl=6 * 3600, kontrol=_kontrol)
    except FetchError as e:
        kaynak.eksik("MJO (RMM)", "Avustralya BoM", e)
        raise
    bugun = simdi().date()
    out = sorted({r["date"]: r for r in parse_rmm(text) if r["date"] <= bugun}.values(), key=lambda r: r["date"])
    if out:
        son = out[-1]["date"]
        kaynak.yaz("MJO (RMM)", "güncel" if (bugun - son).days <= OLCUM_GUN else "eski", yer="Avustralya BoM", **net.bilgi(RMM_URL),
                   gecerli=(out[0]["date"], son), not_=f"Ölçüm; son gün {son:%d.%m.%Y}. Günlük ölçüm olduğu için model başlangıcı yok.")
    return out
