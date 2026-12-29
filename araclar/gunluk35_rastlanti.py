"""Geçişi soğumaya bağlanan üyelerin büyük ölçekli farkı rastgele seçilen üyelerde de çıkar mıydı? Kayıtlı girdiden okur; ağa çıkmaz, rapora ve karara girmez.

    python araclar/gunluk35_rastlanti.py ornek/gunluk35_buyuk/2026-11-26_0541Z.girdi.json gefs16 2026-12-02 2026-12-08

Aynı büyüklükte rastgele üye grupları (YAPAY) gerçek grubun geçiş günlerini alır. Yazılan sayı: işaretlerin en büyük |fark| / belirsizliği gerçek gruptakine ulaşan rastgele grup."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from havadrm.analysis import buyuk, gelisim  # noqa: E402

TUR = 300


def main(dosya: str, kod: str, a: str, b: str) -> None:
    G, yakalanan, asil = json.loads(Path(dosya).read_text(encoding="utf8")), [], buyuk.karsilastir
    buyuk.karsilastir = lambda *x: yakalanan.append(x) or asil(*x)
    try:
        gelisim.bag(G, kod, a, b, True)
    finally:
        buyuk.karsilastir = asil
    if not yakalanan:
        sys.exit("bu dönemde geçiş ile yerel sonuç birlikte ölçülemedi")
    kosu, gruplar, olay, evren = yakalanan[0][2], *yakalanan[0][5:]
    U = sorted(gruplar["bagli"])

    def enb(uyeler, gunler):
        r = asil(G, kod, kosu, a, b, {"bagli": frozenset(uyeler)}, dict(zip(uyeler, gunler)), evren).get("gruplar", {}).get("bagli", {})
        return {z: max((abs(x["fark"]) / x["hata"] for _, x in buyuk.one_cikan(r[z], 1)), default=None) for z in ("once", "gecis_gunu") if z in r}
    G0 = [olay[m] for m in U]
    E, say, rast = enb(U, G0), dict.fromkeys(("once", "gecis_gunu"), 0), random.Random(1)
    E = {z: x for z, x in E.items() if x is not None}
    if not E:
        print(f"{kod} {a} – {b}, bağlanan {len(U)} üye. Karşılaştırma ölçülemedi. En az iki üye ve hesaplanabilir, pozitif standart hata gerekir.")
        return
    gecerli = dict.fromkeys(E, 0)
    for _ in range(TUR):
        for z, x in enb(rast.sample(sorted(evren), len(U)), G0).items():
            if z in E and x is not None:
                gecerli[z] += 1
                say[z] += x >= E[z]
    print(f"{kod} {a} – {b}, bağlanan {len(U)} üye. " + " | ".join(
        f"{buyuk.ORAN[z]} {E[z]:.1f}, rastgele grupların {say[z]}/{gecerli[z]} kadarı ulaşıyor ({TUR-gecerli[z]} ölçülemedi)"
        if gecerli[z] else f"{buyuk.ORAN[z]} için geçerli rastgele grup yok" for z in E))


if __name__ == "__main__":
    main(*sys.argv[1:])
