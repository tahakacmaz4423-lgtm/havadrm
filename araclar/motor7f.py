"""7F, 35 günlük deneysel analiz motoru (kapalı). Yalnız yerel dosya okur; ağ, rapor, takip, bildirim ve yayın yok.

  python -m araclar.motor7f ALAN.npz [--girdi GİRDİ.json] [--hafiza HAFIZA.json] [--klasor KLASÖR] [--kaynaksiz]

--girdi: aynı sabahın 35 günlük deneme raporu girdisi; yoksa yerel fizik ve endeksler "yok" yazılır. --hafiza: okunur ve yarın için güncellenir; aynı gün ikinci kez işlenmez.
--klasor: GÜN.json ve GÜN.txt yazılır; verilmezse metin ekrana basılır."""
import argparse
import json
import os
from pathlib import Path

import numpy as np

from havadrm.analysis import alan7f, hafiza7f, motor7f


def duz(x):
    if isinstance(x, dict):
        return {str(k): duz(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [duz(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    return None if isinstance(x, float) and x != x else x


def yaz(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(p.name + ".yarim")
    t.write_text(s, encoding="utf-8")
    os.replace(t, p)


def bir(alan: Path, girdi: Path | None = None, hafiza: dict | None = None) -> tuple[dict, dict]:
    A, H = motor7f.analiz(girdi and json.loads(girdi.read_text(encoding="utf-8")), alan7f.oku(alan), hafiza)
    return duz(A), duz(H)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("alan", type=Path)
    p.add_argument("--girdi", type=Path)
    p.add_argument("--hafiza", type=Path)
    p.add_argument("--klasor", type=Path)
    p.add_argument("--kaynaksiz", action="store_true", help="metnin sonundaki kaynak listesini yazma")
    v = p.parse_args()
    H = None
    if v.hafiza and v.hafiza.exists():
        H = json.loads(v.hafiza.read_text(encoding="utf-8"))
        if H.get("sema") != hafiza7f.SEMA:
            raise SystemExit("hafıza dosyasının sürümü farklı; üzerine yazılmadı")
    A, H = bir(v.alan, v.girdi, H)
    m = motor7f.metin(A, not v.kaynaksiz)
    if v.klasor:
        yaz(v.klasor / f"{A['gun']}.json", json.dumps(A, ensure_ascii=False, indent=1, allow_nan=False))
        yaz(v.klasor / f"{A['gun']}.txt", m + "\n")
        print(v.klasor / f"{A['gun']}.txt")
    else:
        print(m)
    if v.hafiza:
        yaz(v.hafiza, json.dumps(H, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
