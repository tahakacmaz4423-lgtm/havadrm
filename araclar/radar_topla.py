"""MGM radarlarının son 84 dakikasını biriktirir: simülasyonun sınavı için (MGM geçmişi saklamaz).

Kullanım: python3 araclar/radar_topla.py [tur sayısı] [turlar arası dakika]   → .cache/radar/<kod>/<UTC zaman>.npz
"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.net import FetchError  # noqa: E402
from havadrm.sources import mgm_radar as R  # noqa: E402

KOD = ("ist", "blk", "brs", "izm", "zng", "afy", "ank", "ant", "mgl", "smn", "svs", "trb", "krm", "hty", "gzt", "srf", "erz", "mob")
D = Path(__file__).resolve().parents[1] / ".cache/radar"


def tur() -> str:
    ozet = []
    for k in KOD:
        try:
            F = R.load(kod=k)
        except FetchError as e:
            ozet.append(f"{k}:yok({str(e)[-25:]})")
            continue
        (D / k).mkdir(parents=True, exist_ok=True)
        for f in F:
            p = D / k / f"{f.time:%Y%m%dT%H%M}.npz"
            if not p.exists():
                np.savez_compressed(p, z=np.round(f.dbz).astype(np.uint8))
        ozet.append(f"{k}:{int((F[-1].dbz > 0).sum())}")
    return " ".join(ozet)


if __name__ == "__main__":
    n, ara = (int(x) for x in (sys.argv[1:] + ["1", "75"])[:2]) if len(sys.argv) > 2 else (int((sys.argv + ["1"])[1]), 75)
    for i in range(n):
        if i:
            time.sleep(ara * 60)
        print(time.strftime("%H:%M"), tur(), flush=True)
