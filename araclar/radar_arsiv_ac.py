"""Uygulamada biriken radar arşivini sınavın okuduğu biçime çevirir: .cache/radar/<kod>/<UTC zaman>.npz

Kullanım: python3 araclar/radar_arsiv_ac.py <db_list çıktısı…>   (radar_arsiv koleksiyonu; satır başına bir belge)
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.radar_arsiv import ac  # noqa: E402

D = Path(__file__).resolve().parents[1] / ".cache/radar"


def yaz(satirlar, hedef: Path = D) -> int:
    n = 0
    for s in satirlar:
        try:
            d = json.loads(s)
            d = d.get("data", d)
            K = ac(d)
        except (ValueError, KeyError, AttributeError):
            continue                                         # başlık ya da uyarı satırı
        (hedef / d["kod"]).mkdir(parents=True, exist_ok=True)
        for t, z in K.items():
            p = hedef / d["kod"] / f"{t}.npz"
            if not p.exists():
                np.savez_compressed(p, z=z)
                n += 1
    return n


if __name__ == "__main__":
    print(sum(yaz(Path(f).open()) for f in sys.argv[1:]), "yeni kare")
