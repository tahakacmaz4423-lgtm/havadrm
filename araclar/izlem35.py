"""15–35. günlerin sessiz izlemesi (7C.2, deneme). Yalnız yerel girdiyi okur; ağ, rapor, takip ve bildirim yok.

  python -m araclar.izlem35 GİRDİ [--dun DÜNÜN_GİRDİSİ] [--telefon | --json | --vade-olcumu] [--cikti DOSYA]
"""
import argparse
import json
from pathlib import Path

from havadrm.analysis.izlem35 import analiz, metin, vade_olcumu


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("girdi", type=Path)
    p.add_argument("--dun", type=Path, help="bir önceki sabahın girdisi")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--telefon", action="store_true", help="yalnız kısa örnek")
    g.add_argument("--json", action="store_true")
    g.add_argument("--vade-olcumu", action="store_true", help="kaymada rapor günü ile koşu günü farkı (7C.1 grupları)")
    p.add_argument("--cikti", type=Path)
    v = p.parse_args()
    oku = lambda f: f and json.loads(f.read_text(encoding="utf-8"))
    G = oku(v.girdi)
    R = vade_olcumu(G) if v.vade_olcumu else analiz(G, oku(v.dun))
    s = json.dumps(R, ensure_ascii=False, allow_nan=False, separators=(",", ":")) if v.json or v.vade_olcumu else "\n".join(R["telefon"]) if v.telefon else metin(R)
    if v.cikti:
        v.cikti.write_text(s + "\n", encoding="utf-8")
    else:
        print(s)


if __name__ == "__main__":
    main()
