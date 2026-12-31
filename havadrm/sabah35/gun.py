"""Analiz günü: hangi gün, hangi ana kadar bilinen veri, hangi koşular. Bütün adımlar bunu okur; hiçbir araç kendi koşusunu, kesimini ya da "dün"ünü seçmez.

Dosya `.cache/7l/gun/<GÜN>.json`; indirme adımı yazar. Koşu alanı None ise kaynak o sabah yoktur ve yerine başka koşu konmaz.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
YER = KOK / ".cache" / "7l" / "gun"
SEMA = 1


def an(s: str) -> datetime:
    """ISO metni → UTC an."""
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def yaz(t: datetime) -> str:
    return f"{t.astimezone(timezone.utc):%Y-%m-%dT%H:%MZ}"


@dataclass(frozen=True)
class Gun:
    gun: str                                                              # D, İstanbul günü, YYYY-AA-GG
    kesim: str                                                            # bu andan sonra yayımlanan dosya kullanılmaz
    kosu: dict = field(default_factory=dict)                              # {"gefs_d", "gefs", "gefs2", "gefs3", "ifs", "aifs", "gfs", "hres", "aifs_tek", ...: "2026-12-30T12:00Z" ya da None}
    yayin: dict = field(default_factory=dict)                             # koşunun kullanılan son dosyasının yayım anı
    son_gun: dict = field(default_factory=dict)                           # koşunun kesimde uzandığı son gün, D'ye göre
    onceki: str | None = None                                             # durumu geri yüklenen son analiz günü (dün olmak zorunda değil)
    tam: bool = True                                                      # indirme bitti mi; yarıda kesildiyse yazılmamış koşular None'dır
    sema: int = SEMA

    @property
    def d(self) -> date:
        return date.fromisoformat(self.gun)

    @property
    def an(self) -> datetime:
        return an(self.kesim)

    def run(self, ad: str) -> datetime | None:
        return an(self.kosu[ad]) if self.kosu.get(ad) else None

    def yas(self, ad: str) -> float | None:
        """Koşunun kesimdeki yaşı, saat."""
        r = self.run(ad)
        return None if r is None else round((self.an - r) / timedelta(hours=1), 1)

    def kaydet(self) -> Path:
        YER.mkdir(parents=True, exist_ok=True)
        p = YER / f"{self.gun}.json"
        q = p.with_suffix(".yarim")
        q.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(q, p)
        return p


def oku(gun: str) -> Gun | None:
    """Günün kaydı; yoksa None. Araçlar o zaman eski araştırma günlerinin kendi sabitlerini kullanır."""
    p = YER / f"{gun}.json"
    if not p.exists():
        return None
    x = json.loads(p.read_text(encoding="utf-8"))
    if x.get("sema") != SEMA:
        raise ValueError(f"{p}: bilinmeyen biçim")
    return Gun(**x)
