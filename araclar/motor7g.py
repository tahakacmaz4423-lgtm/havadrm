"""7G, 35 günlük deneysel analiz motoru (kapalı). Yalnız yerel dosya okur; ağ, takip, bildirim ve yayın yok.

  python -m araclar.motor7g GÜN.alan7g.npz --alan7f GÜN.alan.npz [--girdi GİRDİ.json] [--hafiza7f H.json] [--hafiza H7G.json] [--klasor KLASÖR]

7F sistemi bulur ve izler (kimlik ve geçmiş ondan gelir), 7G yolunu ve ayrışmasını ölçer. --klasor: GÜN.txt, GÜN.json (rapor) ve GÜN.belge.json (uygulama biçimi) yazılır."""
import argparse
import json
from pathlib import Path

from araclar.motor7f import bir as bir7f, duz, yaz
from havadrm.analysis import alan7g, motor7g


def bir(alan: Path, alan7f: Path | None, girdi: Path | None = None, h7f: dict | None = None, h7g: dict | None = None) -> tuple[dict, dict, dict | None]:
    """(7G raporu, 7G hafızası, 7F hafızası)"""
    A7, H7 = bir7f(alan7f, girdi, h7f) if alan7f else (None, h7f)
    A, H = motor7g.analiz(A7, girdi and json.loads(Path(girdi).read_text(encoding="utf-8")), alan7g.oku(alan), h7g)
    return duz(A), duz(H), H7


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("alan", type=Path)
    for x in ("--alan7f", "--girdi", "--hafiza7f", "--hafiza", "--klasor"):
        p.add_argument(x, type=Path)
    v = p.parse_args()
    oku = lambda q: json.loads(q.read_text(encoding="utf-8")) if q and q.exists() else None
    A, H, H7 = bir(v.alan, v.alan7f, v.girdi, oku(v.hafiza7f), oku(v.hafiza))
    m = motor7g.metin(A)
    if v.klasor:
        for ek, s in ((".txt", m + "\n"), (".json", json.dumps(A, ensure_ascii=False, indent=1, allow_nan=False)), (".belge.json", json.dumps(motor7g.belge(A, A["kesim"]), ensure_ascii=False, allow_nan=False))):
            yaz(v.klasor / f"{A['gun']}{ek}", s)
    else:
        print(m)
    for q, h in ((v.hafiza, H), (v.hafiza7f, H7)):
        if q:
            yaz(q, json.dumps(h, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
