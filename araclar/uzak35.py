"""python -m araclar.uzak35 BUGUN [--dun DUN] [--json]"""
import argparse
import json
from pathlib import Path
from havadrm.analysis.uzak35 import analiz, metin


def oku(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("girdi")
    p.add_argument("--dun")
    p.add_argument("--json",action="store_true")
    x=p.parse_args()
    R=analiz(oku(x.girdi),oku(x.dun) if x.dun else None)
    print(json.dumps(R,ensure_ascii=False,allow_nan=False,indent=2) if x.json else metin(R))
