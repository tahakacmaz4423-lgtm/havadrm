"""Atmosferik senaryoların özeti (7C.1, deneme). Yalnız yerel girdiyi okur; ağ, rapor, takip ve bildirim yok.

  python -m araclar.senaryo35 GİRDİ [--dun DÜNÜN_GİRDİSİ] [--telefon | --json] [--cikti DOSYA]
"""
import argparse
import json
from pathlib import Path

from havadrm.analysis.senaryo35 import analiz, metin


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("girdi", type=Path)
    p.add_argument("--dun", type=Path, help="bir önceki sabahın girdisi")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--telefon", action="store_true", help="yalnız en çok üç cümlelik örnek")
    g.add_argument("--json", action="store_true")
    p.add_argument("--cikti", type=Path)
    v = p.parse_args()
    oku = lambda f: f and json.loads(f.read_text(encoding="utf-8"))
    R = analiz(oku(v.girdi), oku(v.dun))
    s = json.dumps(R, ensure_ascii=False, allow_nan=False, separators=(",", ":")) if v.json else "\n".join(R["telefon"]) if v.telefon else metin(R)
    if v.cikti:
        v.cikti.write_text(s + "\n", encoding="utf-8")
    else:
        print(s)


if __name__ == "__main__":
    main()
