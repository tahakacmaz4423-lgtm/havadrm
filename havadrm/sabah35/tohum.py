"""Tohum dosyaları: araçların okuduğu araştırma kayıtlarının küçültülmüşleri `havadrm/data/sabah35/` içinde depoda durur; boş makinede aynı ad ve anahtarlarla `.cache` altına açılır.

  python -m havadrm.sabah35.tohum ac                 eksik dosyaları açar; tam araştırma dosyası varsa ona dokunmaz
  python -m havadrm.sabah35.tohum yap [hedef parçası]  tam dosyalardan paketleri yeniden üretir (yalnız geliştirme makinesinde)

Hangi dosyaların açıldığını `tohum7j.DOSYA`, `tohum7k.DOSYA` listeleri söyler; burası yalnız dolaşır.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Callable, NamedTuple

KOK = Path(__file__).resolve().parents[2]
ONB, PAKET, KAYIT = KOK / ".cache", KOK / "havadrm/data/sabah35", ".cache/7l/tohum.json"
MODUL = ("tohum7j", "tohum7k")


class Tohum(NamedTuple):
    dosya: str                                                            # havadrm/data/sabah35 altındaki ad
    hedef: str                                                            # .cache altındaki yol
    yaz: Callable[[Path, Path], None]                                     # (.cache klasörü, paket yolu): tam dosyalardan paketi yazar
    ac: Callable[[Path, Path], None]                                      # (paket yolu, yazılacak yol): araçların okuduğu dosyayı yazar


def liste() -> list[Tohum]:
    out = []
    for m in MODUL:
        if importlib.util.find_spec(f"havadrm.sabah35.{m}"):
            out += importlib.import_module(f"havadrm.sabah35.{m}").DOSYA
    if len({t.hedef for t in out}) != len(out):
        raise ValueError("iki tohum aynı hedefe açılıyor")
    return out


def ac(kok: Path = KOK) -> dict[str, str]:
    """{hedef: "açıldı" | "var" | "paket yok"}. Açılan dosyanın paket özeti yazılır; paket değişince yeniden açılır. Kaydı olmayan dosya araştırma dosyasıdır, üstüne yazılmaz."""
    kayit = Path(kok) / KAYIT
    K, out = json.loads(kayit.read_text(encoding="utf-8")) if kayit.exists() else {}, {}
    for t in liste():
        p, h = PAKET / t.dosya, Path(kok) / ".cache" / t.hedef
        if not p.exists():
            out[t.hedef] = "var" if h.exists() else "paket yok"
            continue
        oz = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        if h.exists() and K.get(t.hedef, oz) == oz:
            out[t.hedef] = "var"
            continue
        h.parent.mkdir(parents=True, exist_ok=True)
        g = h.with_name(f"yarim_{os.getpid()}_{h.name}")
        t.ac(p, g)
        os.replace(g, h)
        K[t.hedef], out[t.hedef] = oz, "açıldı"
        kayit.parent.mkdir(parents=True, exist_ok=True)
        kayit.write_text(json.dumps(K, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def yap(parca: str = "") -> dict[str, int]:
    """{paket adı: bayt}. Tam dosyası olmayan makinede çalıştırılmaz."""
    PAKET.mkdir(parents=True, exist_ok=True)
    out = {}
    for t in liste():
        if parca in t.hedef:
            g = PAKET / f"yarim_{t.dosya}"
            t.yaz(ONB, g)
            os.replace(g, PAKET / t.dosya)
            out[t.dosya] = (PAKET / t.dosya).stat().st_size
    return out


if __name__ == "__main__":
    print(json.dumps(ac() if sys.argv[1] == "ac" else yap(*sys.argv[2:3]), ensure_ascii=False, indent=1))
