"""7K tohumlarının dayanağı: yeniden yaşatılmış defterin son durumu ve küçültmenin denetimi. Yalnız geliştirme makinesinde, tam `.cache/7k` ile çalışır.

  python -m araclar.canli_tohum7k ilk                  .cache/7k/defter.jsonl (113 satır) → havadrm/data/sabah35/y7k_ilk.json; satırlar yeniden hesaplanır, özet zinciri dosyadakiyle aynı çıkmalıdır
  python -m araclar.canli_tohum7k kiyas TAM TOHUM      iki ye.json'un (ya da y7k.json'un) farklı yaprakları: sayısı, en büyük sayı farkı, metin farkları
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from araclar import sinama7k as c
from havadrm.analysis import erken7k as e
from havadrm.sabah35.takip import ILK


def ilk() -> None:
    L = Path(c.DEFTER).read_text(encoding="utf-8").splitlines()
    e.defter_oku(c.DEFTER)
    ilk_, son = c.DONEM["aralik"]
    n = sum(json.loads(s)["bilgi"] < ilk_ for s in L)
    D = {"gun": None, "acik": {}, "gec": {}, "oz": e._oz(L[n - 1]), "satir": n, "kosu": [], "ilk_gun": ilk_, "yeniden": [ilk_, son]}
    out = []
    for g in np.arange(np.datetime64(ilk_), np.datetime64(son) + e.G1):
        q = c.gun_ekle(str(g), D)
        D, out = q["durum"], out + q["satir"]
    if out != L[n:]:
        raise SystemExit("yeniden hesaplanan satırlar defterdekiyle aynı değil")
    D["not"] = "24–29 Aralık 2026 sonradan yeniden yaşatıldı; her gün 12.00 UTC'ye kadar yayımlanan koşularla. Canlı kayıt değildir. Zincir 23–26 Kasım örneğinin satırlarıyla başlar."
    ILK.parent.mkdir(parents=True, exist_ok=True)
    ILK.write_text(json.dumps(D, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(len(out), "satır aynı;", ILK, ILK.stat().st_size, "bayt; açık aday", len(D["acik"]))


def yaprak(x, yol: str = "") -> dict:
    if isinstance(x, dict):
        return {k: v for a, q in x.items() for k, v in yaprak(q, f"{yol}/{a}").items()}
    if isinstance(x, list):
        return {k: v for i, q in enumerate(x) for k, v in yaprak(q, f"{yol}/{i}").items()}
    return {yol: x}


def kiyas(a: str, b: str, yaz: bool = True) -> dict:
    A, B = (yaprak({k: v for k, v in json.loads(Path(p).read_text(encoding="utf-8")).items() if k not in ("uretim", "adim")}) for p in (a, b))
    sayi = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    F = [(k, A.get(k, "yok"), B.get(k, "yok")) for k in dict.fromkeys([*A, *B]) if A.get(k, "yok") != B.get(k, "yok")]
    S = [(k, x, y) for k, x, y in F if sayi(x) and sayi(y)]
    out = {"yaprak": len(A), "farkli": len(F), "sayi": len(S), "en_buyuk": max(S, key=lambda q: abs(q[1] - q[2]), default=None), "obur": [q for q in F if q not in S]}
    if yaz:
        print({k: v for k, v in out.items() if k != "obur"})
        for q in S[:40] + out["obur"][:40]:
            print(" ", *q, sep="\n    " if any(isinstance(v, str) and len(v) > 40 for v in q[1:]) else " ")
    return out


if __name__ == "__main__":
    {"ilk": ilk, "kiyas": kiyas}[sys.argv[1]](*sys.argv[2:])
