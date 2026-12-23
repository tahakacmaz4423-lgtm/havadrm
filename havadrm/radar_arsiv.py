"""Yağışlı radar karelerinin arşivi: MGM yalnız son 84 dakikayı saklar; simülasyonu gerçek karda sınayabilmek için yağış varken kareler tutulur.

Kareler `ekle` ile bellekte toplanır (kar nöbetinde saatlerce), `paketle` ile yağışlı olanlar belge dosyalarına yazılır.
Belgeleri `araclar/radar_arsiv_ac.py` sınavın okuduğu biçime çevirir.
"""
from __future__ import annotations

import base64
import json
import lzma
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .sources.mgm_radar import RANGE, SIZE, Frame

YAKIN = RANGE < 250
EN_AZ = 1500                          # bu kadar yağışlı piksel (≈ 1600 km²) yoksa saklanmaz; radar_sinav'ın ölçüsüyle aynı
DILIM = 42                            # dakika; sabit saat dilimi: aynı kareler yeniden indirilince aynı belgeye düşer, veritabanı şişmez
LIMIT = 230_000                       # belge başına bayt; aşarsa ikiye bölünür
_kare: dict[tuple[str, datetime], np.ndarray] = {}


def ekle(kod: str, frames: list[Frame]) -> None:
    for f in frames:
        _kare[(kod, f.time)] = np.round(np.nan_to_num(f.dbz)).clip(0, 255).astype(np.uint8)


def _dilim(t: datetime) -> datetime:
    return datetime.fromtimestamp(t.timestamp() // (DILIM * 60) * DILIM * 60, timezone.utc)


def _belge(kod: str, T: list[datetime], fs: float | None) -> list[dict]:
    z = np.stack([_kare[(kod, t)] for t in T])
    d = {"kod": kod, "t": [t.strftime("%Y%m%dT%H%M") for t in T], "n": SIZE, "fs": fs, "z": base64.b64encode(lzma.compress(z.tobytes(), preset=6)).decode()}
    if len(d["z"]) > LIMIT and len(T) > 1:
        k = len(T) // 2
        return _belge(kod, T[:k], fs) + _belge(kod, T[k:], fs)
    return [d]


def paketle(dst: Path, fs: float | None = None) -> list[dict]:
    """Toplanan karelerin yağışlı ve tamamlanmış dilimleri → [{path, file_path, bytes}]; bellek boşalır. fs: o andaki kar payı (0 yağmur, 1 kar)."""
    out = []
    try:
        for kod in sorted({k for k, _ in _kare}):
            T = sorted(t for k, t in _kare if k == kod)
            for b in sorted({_dilim(t) for t in T}):
                s = b + timedelta(minutes=DILIM)
                if T[0] >= b + timedelta(minutes=6) or T[-1] < s - timedelta(minutes=6):
                    continue                                 # başı ya da sonu eksik; tamamı bir önceki ya da sonraki tazelemede saklanır
                P = [t for t in T if b <= t < s]
                if max(int(((_kare[(kod, t)] > 0) & YAKIN).sum()) for t in P) < EN_AZ:
                    continue
                for j, d in enumerate(_belge(kod, P, fs)):
                    ad = f"{b:%Y%m%dT%H%M}-{kod}" + (f"-{j}" if j else "")
                    f = dst / f"radar_arsiv_{ad}.json"
                    f.write_text(json.dumps(d, separators=(",", ":")))
                    out.append({"path": f"radar_arsiv/{ad}", "file_path": str(f.resolve()), "bytes": f.stat().st_size})
    finally:
        _kare.clear()
    return out


def ac(d: dict) -> dict[str, np.ndarray]:
    """Belge → {zaman: dBZ alanı}"""
    z = np.frombuffer(lzma.decompress(base64.b64decode(d["z"])), np.uint8).reshape(len(d["t"]), d["n"], d["n"])
    return dict(zip(d["t"], z))
