"""7C.3. Öncü iki günün çevrimdışı karşılaştırması: örnekleme ve GEFS kaymasının vadesi, ayrı ayrı (deneme).

  python -m araclar.oncu35 --kup ARŞİV.npz --model gfs05 --bugun YYYY-AA-GG [--json] [--cikti DOSYA]
  python -m araclar.oncu35 --girdi GİRDİ.json [--json] [--cikti DOSYA]

--kup: `arsiv` küpünün kayıtlı hâli (`arsiv_*.npz`). Örnekleme yalnız buradan ölçülür; günlük belgedeki tek ortalamadan anlar geri çıkarılamaz.
--girdi: günlük belge. Yalnız vade sayımının etkisi ölçülür.

Örneklemeler (hedef gün D, öncü günler D-2 ve D-1; bütün anlar aynı ürün, koşu ve üyeden):
  dort   7C.1 ile aynı: 00, 06, 12, 18 UTC ortalaması. Z500'ün 06 ve 18 UTC değeri ara hesaptır; D-1'in 18 UTC'si D'nin 00 UTC anından pay alır.
  iki_z  yalnız Z500 değişir: arşivde kendisi bulunan 00 ve 12 UTC anları.
  iki    iki alan da yalnız 00 ve 12 UTC anlarından. İki anlık ortalamadır, tam gün ortalaması değildir; normal tablosu ise günlük ortalamadandır.
Kayma yalnız duyarlılıktır, tablonun ölçtüğü vade aralığının dışına uzatılmaz ve IFS'e uygulanmaz.
Ağ, rapor, takip, bildirim yok; 7C.1 ve 7C.2 çıktılarını değiştirmez, `havadrm/` bu dosyayı çağırmaz.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from havadrm.analysis import analiz35 as a, buyuk, dallar35, hareket, senaryo35, systems
from havadrm.sources import arsiv

SEMA = 1
ALAN = {"balkan": "t850", "oluk": "z500"}
SAAT = {"dort": (0, 6, 12, 18), "iki": (0, 12)}
SECIM = {"dort": ("dort", "dort"), "iki_z": ("dort", "iki"), "iki": ("iki", "iki")}      # (Balkan T850, Türkiye–Balkan Z500)
AILE = {"gfs05": "NCEP", "ecmwf_ifs025": "ECMWF"}
KOSU_SAATI = {"gfs05": (0, 6, 12, 18), "ecmwf_ifs025": (0, 12)}
SINIR = {"t850": (200, 330), "z500": (4000, 6500)}                                       # K, gpm: birimi başka olan dizi okunmaz
KARSILASTIRMA = {                                                                        # ad: ((örnekleme, kayma), (örnekleme, kayma)); her satırda tek şey değişir, sonuncusu dışında
    "ornekleme_z500": (("dort", "yok"), ("iki_z", "yok")),
    "ornekleme_iki_alan": (("dort", "yok"), ("iki", "yok")),
    "kayma_rapor_vadesi": (("dort", "yok"), ("dort", "rapor")),
    "kayma_kosu_vadesi": (("dort", "yok"), ("dort", "kosu")),
    "vade_sayimi": (("dort", "rapor"), ("dort", "kosu")),
    "vade_sayimi_iki_an": (("iki", "rapor"), ("iki", "kosu")),
    "ikisi_birlikte": (("dort", "rapor"), ("iki", "kosu")),
}

_an = lambda h: datetime.fromtimestamp(h * 3600, timezone.utc)
_iso = lambda h: _an(h).isoformat(timespec="minutes")
_saat = lambda g, s=0: datetime.combine(date.fromisoformat(g), datetime.min.time(), timezone.utc).timestamp() / 3600 + s


# --- küp ------------------------------------------------------------------------------------------------------

def kup_oku(yol: Path) -> dict:
    """`arsiv._build` dosyasından yalnız gereken diziler, `arsiv.cube` biçiminde."""
    with np.load(yol) as z:
        if yok := [k for k in ("parca", "uye", *(f + e for f in ALAN.values() for e in ("", "_t", "_d", "_r"))) if k not in z]:
            raise ValueError("arşiv dosyasında eksik dizi: " + ", ".join(yok))
        return {f: (z[f + "_t"], z[f + "_d"], z[f], z[f + "_r"]) for f in ALAN.values()} | {k: z[k] for k in ("parca", "uye")}


def denetle(c: dict, model: str) -> None:
    n, u = len(arsiv.all_points()), c["uye"]
    if len(set(u.tolist())) != len(u) or not len(u):
        raise ValueError("üye numaraları eksik ya da yinelenmiş")
    for f in ALAN.values():
        t, _, x, r = c[f]
        if x.shape != (len(u), len(t), n) or len(r) != len(t):
            raise ValueError(f"{f}: üye, an ve nokta sayısı uyuşmuyor")
        if (v := x[np.isfinite(x)]).size and not SINIR[f][0] <= v.min() <= v.max() <= SINIR[f][1]:
            raise ValueError(f"{f}: değerler beklenen birimde değil")
    if any(_an(r).hour not in KOSU_SAATI[model] or r != int(r) for f in ALAN.values() for r in set(c[f][3].tolist())):
        raise ValueError("koşu başlangıcı bu modelin saatlerinde değil")


def ham_an(c: dict, model: str, f: str, kosu: float, t: float) -> tuple[int | None, str]:
    """Arşivde kendisi bulunan anın satırı ya da neden kullanılamadığı. Adım, geçerlilik − koşudur; `_d` dizisi adım değil dönem uzunluğudur."""
    T, _, _, R = c[f]
    ix = np.flatnonzero((T == t) & (R == kosu))
    if not len(ix):
        return None, f"{f} {_an(t):%H} UTC anı arşivde yok"
    if len(ix) > 1:
        return None, f"{f} aynı an ve koşu iki kez yazılı"
    adim = t - kosu
    if adim < 0 or adim % 6 or adim > {"gfs05": 840, "ecmwf_ifs025": 360}[model]:
        return None, f"{f} adımı geçersiz"
    return int(ix[0]), ""


def _noktalar(k: str) -> list[tuple[int, list[int]]]:
    yer = {(p.lat, p.lon): i for i, p in enumerate(arsiv.all_points())}
    return [(s, [yer[(float(la), float(lo))] for la, lo in P]) for s, P in systems.coefficients()["daily"]["index"][k]["terms"]]


def _sapma(k: str, g: str, oku) -> list:
    """oku(nokta) → [üye] ortalama, ham birimle. Dönen: doğal yönde (eksi serin, alçak) normalden sapma, günlük belgedeki yuvarlamayla; eksik üye None."""
    x = sum(s * np.mean([oku(i) for i in P], axis=0) for s, P in _noktalar(k)) - systems.coefficients()["daily"]["index"][k]["clim"][senaryo35._doy(g)]
    return [buyuk.yaz(k, buyuk.ISARET[k][3] * float(v)) for v in x]


def gun_kosusu(c: dict, g: str) -> float | None:
    """7C.1'in okuduğu koşu: günün dört saatinin hepsi aynı koşudansa o, değilse None."""
    R = set(arsiv._kosu(c["parca"], np.array([_saat(g, s) for s in SAAT["dort"]]), False).tolist())
    r = R.pop()
    return r if not R and r == r else None


def ornek(c: dict, model: str, k: str, g: str, kosu: float, tur: str) -> tuple[list | None, str]:
    """Bir alanın bir UTC günündeki örneği. dort: `arsiv` ara değerleriyle. iki: yalnız kendisi bulunan anlar; biri yoksa gün yazılmaz, ara hesapla doldurulmaz."""
    f, sifir = ALAN[k], 273.15 if k == "balkan" else 0
    if tur == "dort":
        h = np.array([_saat(g, s) for s in SAAT["dort"]])
        return _sapma(k, g, lambda i: arsiv._state(c, f, i, h, np.full(4, kosu)).mean(1) - sifir), ""
    ix = []
    for s in SAAT["iki"]:
        i, neden = ham_an(c, model, f, kosu, _saat(g, s))
        if i is None:
            return None, neden
        ix.append(i)
    return _sapma(k, g, lambda i: c[f][2][:, ix, i].astype(float).mean(1) - sifir), ""


def hedef_payi(c: dict, f: str, kosu: float, d: str) -> float | None:
    """`dort` örneklemesinde D-1 ortalamasının ne kadarı hedef günün (00 UTC ve sonrası) anlarından geliyor?"""
    T = np.sort(c[f][0][c[f][3] == kosu])
    sinir, p = _saat(d), 0.0
    for s in SAAT["dort"]:
        h = _saat(d, s - 24)
        j = np.searchsorted(T, h)
        if j == len(T) or T[j] != h and j == 0:
            return None
        if T[j] >= sinir:
            p += (h - T[j - 1]) / (T[j] - T[j - 1]) / 4
    return p


# --- kayma ----------------------------------------------------------------------------------------------------

def kayma(tur: str, vade: list[float]) -> dict[str, list[float]] | None:
    """Doğal yönde eklenecek düzeltme; vadelerden biri tablonun dışındaysa None (uç katsayı uzatılmaz)."""
    H = hareket.tablo()
    V = systems.DRIFT_LEAD if tur == "desen" else H["hafta"]
    if min(vade) < V[0] or max(vade) > V[-1]:
        return None
    D = systems.coefficients()["daily"]["index"]
    tablo = {k: (systems.DRIFT["gfs05"][k], D[k]["sd"]) if tur == "desen" else (H["isaret"][k]["kayma"], H["isaret"][k]["sd"]) for k in ALAN}
    return {k: [float(x) for x in np.interp(vade, V, y) * sd] for k, (y, sd) in tablo.items()}


def vadeler(bugun: str, kosu: float, g: list[str], orta: float) -> dict[str, list[float]]:
    """rapor: 7C.1'deki tam gün farkı. kosu: koşu başlangıcından örneğin ortasına (orta: UTC saati) geçen süre, gün."""
    return {"rapor": [float((a.g(t) - a.g(bugun)).days) for t in g], "kosu": [(_saat(t, orta) - kosu) / 24 for t in g]}


def _grup(V: dict[str, list[list]], ek: dict | None, n: int) -> list[str]:
    """V: {alan: [gün][üye]} → üyelerin grubu."""
    al = lambda k, i: [None if v[i] is None else v[i] + (ek[k][j] if ek else 0) for j, v in enumerate(V[k])]
    return [dallar35.dal(al("balkan", i), al("oluk", i)) for i in range(n)]


# --- karşılaştırma --------------------------------------------------------------------------------------------

def _gun(c: dict, model: str, bugun: str, d: str) -> dict:
    g = [a.kaydir(d, -2), a.kaydir(d, -1)]
    x = {"hedef": d, "oncu": g}
    R = {gun_kosusu(c, t) for t in (*g, d)}
    if len(R) > 1 or None in R:
        return x | {"neden": "öncü günler ve hedef gün tek koşuyla kapsanmıyor"}
    r = R.pop()
    O = {}
    for tur in SAAT:
        for k in ALAN:
            S = [ornek(c, model, k, t, r, tur) for t in g]
            if neden := next((n for v, n in S if v is None), ""):
                return x | {"kosu": _iso(r), "neden": neden}
            O[tur, k] = [v for v, _ in S]
    n = len(c["uye"])
    tam = [i for i in range(n) if all(v[i] is not None for S in O.values() for v in S)]
    if not tam:
        return x | {"kosu": _iso(r), "neden": "bütün anları tam üye yok"}
    V = {o: {"balkan": O[t, "balkan"], "oluk": O[z, "oluk"]} for o, (t, z) in SECIM.items()}
    L = {o: vadeler(bugun, r, g, np.mean(SAAT["iki" if o == "iki" else "dort"])) for o in SECIM}
    G = {}
    for o in SECIM:
        G[o, "yok"] = _grup(V[o], None, n)
        for ad, v in L[o].items():
            if AILE[model] == "NCEP" and (ek := kayma("desen", v)):
                G[o, ad] = _grup(V[o], ek, n)
    say = lambda Y: {q: m for q in dallar35.DALLAR if (m := sum(Y[i] == q for i in tam))}
    return x | {"kosu": _iso(r), "n": len(tam), "eksik_uye": [int(c["uye"][i]) for i in range(n) if i not in tam],
                "adim": [[int(_saat(t, s) - r) for s in SAAT["iki"]] for t in g], "vade": {o: L[o] for o in ("dort", "iki")},
                "hedef_payi": {f: hedef_payi(c, f, r, d) for f in ALAN.values()},
                "gruplar": {f"{o}/{q}": say(Y) for (o, q), Y in G.items()},
                "degisen": {ad: sum(G[p][i] != G[q][i] for i in tam) if p in G and q in G else None for ad, (p, q) in KARSILASTIRMA.items()}}


def kup_analiz(c: dict, model: str, bugun: str) -> dict:
    """Bütün hedef günler (1–35). Ölçülemeyen gün nedeniyle kalır; hiçbir gün başka koşu ya da ara hesapla doldurulmaz."""
    denetle(c, model)
    D = {d: _gun(c, model, bugun, d) for d in a.gunler(a.kaydir(bugun, 1), a.kaydir(bugun, 35))}
    ol = [x for x in D.values() if "neden" not in x]
    son = lambda f, r: max((int(t - r) for t, q in zip(c[f][0], c[f][3]) if q == r and _an(t).hour == 12), default=None)
    return {"sema": SEMA, "tur": "kup", "model": model, "aile": AILE[model], "bugun": bugun, "gunler": D,
            "son_12utc_adimi": {_iso(r): {f: son(f, r) for f in ALAN.values()} for r in sorted(set(c["z500"][3].tolist()))},
            "toplam": {ad: {"uye_gun": sum(x["n"] for x in L), "degisen": sum(x["degisen"][ad] for x in L)} for ad in KARSILASTIRMA
                       for L in [[x for x in ol if x["degisen"][ad] is not None]]},
            "olculemeyen": dict(Counter(x["neden"] for x in D.values() if "neden" in x))}


def girdi_analiz(G: dict) -> dict:
    """Kayıtlı günlük belgelerde yalnız vade sayımı. Üyeler ve gruplar 7C.1'dekiyle aynıdır; iki sayımın ikisi de tablonun içindeyse karşılaştırılır."""
    X, out = dallar35.analiz(G)["gunler"], {}
    for ad in ("gefs16", "gefs35"):
        tur = dallar35.KAYNAK[ad][1]
        r = {"kosu": set(), "vade_farki": set(), "uye_gun": 0, "kayma_rapor_vadesi": 0, "kayma_kosu_vadesi": 0, "vade_sayimi": 0, "tablo_disi_uye_gun": 0}
        for x in (Y[ad] for Y in X.values()):
            if "neden" in x:
                continue
            kosu = a.an(x["kosu"]).timestamp() / 3600
            L = vadeler(G["bugun"], kosu, x["oncu"], np.mean(SAAT["dort"]) if tur == "desen" else 0)
            V = senaryo35._degerler(G, ad, x["oncu"])
            E = [kayma(tur, L[q]) for q in ("rapor", "kosu")]
            if None in E:
                r["tablo_disi_uye_gun"] += len(V)
                continue
            V = {k: [[v[k][j] for v in V.values()] for j in (0, 1)] for k in ALAN}
            n = len(V["balkan"][0])
            ham, p, q = (_grup(V, e, n) for e in (None, *E))
            fark = lambda s, t: sum(y != z for y, z in zip(s, t))
            r["uye_gun"] += n
            r["kayma_rapor_vadesi"] += fark(ham, p)
            r["kayma_kosu_vadesi"] += fark(ham, q)
            r["vade_sayimi"] += fark(p, q)
            r["kosu"].add(x["kosu"])
            r["vade_farki"].add(L["kosu"][0] - L["rapor"][0])
        out[ad] = r | {"kosu": sorted(r["kosu"]), "vade_farki": sorted(r["vade_farki"])}
    return {"sema": SEMA, "tur": "girdi", "bugun": G["bugun"], "kesim": G["kesim"], "yeniden_kurulan": bool(G.get("yeniden_kurulan")), "ornekleme": None, "urunler": out}


# --- metin ----------------------------------------------------------------------------------------------------

AD = {"ornekleme_z500": "Örnekleme, yalnız Z500", "ornekleme_iki_alan": "Örnekleme, iki alan", "kayma_rapor_vadesi": "Kayma, rapor gününden sayılan vade",
      "kayma_kosu_vadesi": "Kayma, koşu başlangıcından sayılan vade", "vade_sayimi": "Yalnız vade sayımı", "vade_sayimi_iki_an": "Yalnız vade sayımı, iki anlık örnekte",
      "ikisi_birlikte": "Örnekleme ve vade birlikte"}
_ond = lambda x: f"{x:g}".replace(".", ",")


def metin(R: dict) -> str:
    not_ = "Sayılar grubu değişen üye-gündür; olasılık ya da tahmin başarısı değildir. Kayma yalnız duyarlılık denemesidir."
    if R["tur"] == "girdi":
        L = [f"{R['bugun']} · öncü gün karşılaştırması · " + ("girdi sonradan kuruldu" if R["yeniden_kurulan"] else "kayıtlı girdi"),
             "Örnekleme etkisi ölçülemedi: günlük belgede 00 ve 12 UTC anları ayrı yazılı değil."]
        for k, r in R["urunler"].items():
            if not r["uye_gun"]:
                L.append(f"{senaryo35.AD[k]}: vade ölçülemedi.")
                continue
            L.append(f"{senaryo35.AD[k]}: {r['uye_gun']} üye-gün, koşu vadesi eksi rapor vadesi {' ve '.join(map(_ond, r['vade_farki']))} gün. " + "; ".join(f"{AD[q]}: {r[q]}" for q in ("kayma_rapor_vadesi", "kayma_kosu_vadesi", "vade_sayimi"))
                     + f". Tablo dışında kalan: {r['tablo_disi_uye_gun']}.")
        return "\n".join([*L, not_])
    L = [f"{R['bugun']} · öncü gün karşılaştırması · {arsiv.AD[R['model']]}", "İki anlık örnek 00 ve 12 UTC ortalamasıdır, tam gün ortalaması değildir."]
    for ad, r in R["toplam"].items():
        L.append(f"{AD[ad]}: " + (f"{r['uye_gun']} üye-günde {r['degisen']}" if r["uye_gun"] else "ölçülemedi"))
    for k, s in R["son_12utc_adimi"].items():
        L.append(f"Koşu {k}, arşivdeki son 12 UTC adımı: " + ", ".join(f"{f} {'yok' if n is None else f'{n}. saat'}" for f, n in s.items()))
    L += [f"Ölçülemeyen {n} hedef gün: {neden}" for neden, n in R["olculemeyen"].items()]
    return "\n".join([*L, not_])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--kup", type=Path, help="kayıtlı arşiv küpü (.npz)")
    g.add_argument("--girdi", type=Path, help="günlük belge (.json)")
    p.add_argument("--model", choices=AILE, help="--kup ile gerekli")
    p.add_argument("--bugun", type=lambda s: date.fromisoformat(s).isoformat(), help="rapor günü, --kup ile gerekli")
    p.add_argument("--json", action="store_true")
    p.add_argument("--cikti", type=Path)
    v = p.parse_args()
    if v.kup and not (v.model and v.bugun):
        p.error("--kup için --model ve --bugun gerekli")
    R = kup_analiz(kup_oku(v.kup), v.model, v.bugun) if v.kup else girdi_analiz(json.loads(v.girdi.read_text(encoding="utf-8")))
    s = json.dumps(R, ensure_ascii=False, allow_nan=False, separators=(",", ":")) if v.json else metin(R)
    if v.cikti:
        v.cikti.write_text(s + "\n", encoding="utf-8")
    else:
        print(s)


if __name__ == "__main__":
    main()
