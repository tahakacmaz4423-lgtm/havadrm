"""Arşivlenen tahminlerin sonradan doğrulanması, yalnız veritabanındaki arşiv belgelerinden; ağ yok.

    python -m havadrm.sabah35.dogrula35 DÖKÜM [--bugun GÜN]      DÖKÜM: `gunluk35/arsiv/gun` koleksiyonu, satır başına {"id", "data"}

Zincir: her belgenin özeti kendi içeriğini, "onceki"si önceki belgeyi tutmalıdır. Aradaki günlerin atlanması hata değildir, sayısı yazılır.
Gerçek: bir günün çözümlemesi, o günün arşivindeki 00 UTC sahnesi; yoksa en çok yedi gün sonraki arşivin günlük ortalaması. Tahminler 00 UTC'dir, günlük ortalama biraz farklıdır; kaç günün böyle geldiği yazılır.
Sızıntı: G gününün tahmini yalnız G'den sonraki günlerle, yalnız `--bugun`e kadar yazılmış arşivlerle eşleşir; "en az bir gün" olayı ancak dönemin bütün günleri bilinince puanlanır
(görülen olayı erken saymak, görülmeyeni bekletmek puanı kaydırırdı).
Puan: Brier (küçük iyidir) ve aynı eşleşmelerde karşılaştırma tahmininin Brier puanı (7G: geçmiş sıklık; 7J ve 7K: modelin olağan payı; kümeler: eşit pay). Ardışık sabahlar aynı günlere baktığı için
bağımsız örnek sayısı, birbiriyle örtüşmeyen hedef dönemlerin sayısıdır (günlük paylarda haftada bir); `EN_AZ`dan azsa sonuç "henüz yetersiz örnek"tir, yöntemi değerlendirmez.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from . import arsiv as ar

EN_AZ = 30
BANT = ((1, 7), (8, 14), (15, 21), (22, 28), (29, 35))
_g = date.fromisoformat
gunler = lambda a, b: [str(_g(a) + timedelta(days=i)) for i in range((_g(b) - _g(a)).days + 1)]
kay = lambda g, n: str(_g(g) + timedelta(days=n))


def oku(yol) -> dict[str, dict]:
    """{gün: arşiv belgesi}, gün sırasıyla. Gün adı içeriğinden farklı ya da okunamayan satır hatadır."""
    out = {}
    for i, x in enumerate(Path(yol).read_text(encoding="utf-8").splitlines(), 1):
        if x.strip():
            r = json.loads(x)
            d = r["data"]
            if r["id"].rsplit("/", 1)[-1] != d["gun"] or d.get("sema") != ar.SEMA or d["gun"] in out:
                raise ValueError(f"{i}. satır arşiv belgesi değil ya da yineleniyor: {r.get('id')}")
            out[d["gun"]] = d
    return dict(sorted(out.items()))


def zincir(A: dict[str, dict]) -> dict:
    """{"hata": [metin], "yeniden": [zincirin nedeni yazılarak yeniden başladığı gün], "atlanan": gün sayısı, "k7": {"hata", "satir", "kopuk"}}"""
    from ..analysis import erken7k as e
    hata, yeniden, once, atlanan, k7, ks = [], [], None, 0, {"hata": [], "satir": 0, "kopuk": 0}, None
    for g, b in A.items():
        if ar.oz(b) != b.get("oz"):
            hata.append(f"{g}: belge yazıldıktan sonra değişmiş")
        o = b.get("onceki")
        if not o and b.get("yeniden"):
            yeniden.append(g)
        elif once and (not o or o["gun"] != once["gun"] or o["oz"] != once["oz"]):
            hata.append(f"{g}: önceki belge {o['gun'] if o else 'yok'} diye yazılmış, dökümde {once['gun']} var" if not o or o["gun"] != once["gun"] else f"{g}: önceki belgenin özeti tutmuyor")
        elif not once and o:
            hata.append(f"{g}: önceki belge ({o['gun']}) dökümde yok")
        if any(s["gun"] > g for s in ([(b.get("sahne") or {}).get("an")] if (b.get("sahne") or {}).get("an") else []) + (b.get("sahne") or {}).get("gunluk", [])):
            hata.append(f"{g}: sahne kendi gününden sonrasını içeriyor")
        atlanan += (_g(g) - _g(once["gun"])).days - 1 if once else 0
        once = b
        try:
            if L := ar.satirlar(b):
                on = b["k7"]["onceki_oz"]
                k7["kopuk"] += ks is not None and ks != on               # arada yalnız defteri yazılan, arşivi yazılamayan sabah olabilir
                for s in L:
                    if json.loads(s)["onceki"] != on:
                        raise ValueError("satır zinciri kopuk")
                    on = e._oz(s)
                if on != b["k7"]["oz"]:
                    raise ValueError("defterin son özeti tutmuyor")
                k7["satir"], ks = k7["satir"] + len(L), on
        except (ValueError, KeyError) as x:
            k7["hata"].append(f"{g}: {x}")
    return {"hata": hata, "yeniden": yeniden, "atlanan": atlanan, "k7": k7}


def gercek(A: dict[str, dict]) -> dict[str, dict]:
    """{gün: sahne kaydı | {"yaklasik": True}}: 00 UTC varsa o, yoksa sonraki ilk arşivin günlük ortalaması."""
    an, ort = {}, {}
    for g, b in A.items():
        s = b.get("sahne") or {}
        if s.get("an") and s["an"]["gun"] == g:
            an[g] = s["an"]
        for x in s.get("gunluk", []):
            if x["gun"] < g:
                ort.setdefault(x["gun"], x | {"yaklasik": True})
    return dict(sorted((ort | an).items()))


def _var(O: dict, G: list[str], f) -> bool | None:
    """Olay günlerden en az birinde oldu mu; günlerden biri bilinmiyorsa None. f(gün) → bool | None"""
    L = [f(g) if g in O else None for g in G]
    return None if None in L else any(L)


def _duzen(O: dict):
    """7G'nin düzen göstergesi, gözlenen gün dizisinde: {gün: bool}; üç günlük ortalamadır, önceki ya da sonraki günü bilinmeyen gün yoktur."""
    from ..analysis import fizik7g as f
    if not O:
        return {}
    G = gunler(min(O), max(O))
    S = {k: np.array([[O[g]["g7"][k] if g in O else np.nan for g in G]]) for k in f.GOS_SD}
    s = f.gosterge(S)[1][0]
    return {g: bool(s[i]) for i, g in enumerate(G) if all(kay(g, d) in O for d in (-1, 0, 1))}


def _asil(O: dict, bolge: int) -> tuple[dict, dict]:
    """7K'nın "asil" soğuk olayları, gözlenen günlerde → ({başlangıç günü: True}, bakılan günler). Yüzdelik eşikleri ERA5'in, gözlem GFS çözümlemesidir."""
    from ..analysis import olay7k as o
    G = gunler(min(O), max(O)) if O else []
    T = np.array([O[g]["k7"]["sapma"][bolge] if g in O and "k7" in O[g] else np.nan for g in G])
    E = np.array([[O[g]["k7"]["esik"][i][bolge] if g in O and "k7" in O[g] else np.nan for i in (0, 1)] for g in G]).reshape(-1, 2)
    if not G:
        return {}, {}
    with np.errstate(invalid="ignore"):
        Q = o.parcala((T <= E[:, 1])[None], ~np.isfinite(T)[None])
        kuv = T <= E[:, 0]
    B = {G[i]: True for n, (i, u) in enumerate(zip(Q["ilk"], Q["uzun"])) if u >= 2 or kuv[Q["t"][Q["no"] == n]].any()}
    return B, {g: True for g, t in zip(G, T) if np.isfinite(t)}


def _donem_say(L: list[tuple[str, str]]) -> int:
    """Örtüşmeyen en çok dönem sayısı."""
    n, son = 0, ""
    for a, b in sorted(set(L), key=lambda x: x[1]):
        if a > son:
            n, son = n + 1, b
    return n


def _ozet(L: list[tuple]) -> dict:
    """L: [(olasılık, oldu, karşılaştırma, ilk, son)]"""
    p, o, k = (np.array([float(x[i]) for x in L]) for i in range(3))
    n = _donem_say([x[3:5] for x in L])
    B, R = float(((p - o) ** 2).mean()), float(((k - o) ** 2).mean())
    return {"eslesme": len(L), "bagimsiz": n, "olan": int(o.sum()), "ortalama_tahmin": round(float(p.mean()), 3), "gerceklesme": round(float(o.mean()), 3), "brier": round(B, 4), "karsilastirma": round(R, 4), "kazanc": round(1 - B / R, 3) if R else None,
            "yorum": "henüz yetersiz örnek" if n < EN_AZ else "karşılaştırmadan iyi" if B < R else "karşılaştırmadan iyi değil"}


def _bant(G: str, ilk: str) -> str:
    v = (_g(ilk) - _g(G)).days
    a, b = next((x for x in BANT if x[0] <= v <= x[1]), (36, 99))
    return f"{a}-{b}. gün"


def esle(A: dict[str, dict], O: dict[str, dict]) -> tuple[dict, dict]:
    """→ ({ad: [(olasılık, oldu, karşılaştırma, ilk, son)]}, {ad: ek ölçü satırları}); vadesi gelmemiş ya da gözlemi eksik tahmin girmez."""
    from ..analysis import fizik7g as f, olay7k as ok
    P: dict[str, list] = {}
    K: list[dict] = []
    aralik: list[bool] = []
    Du = _duzen(O)
    soguk = lambda g: O[g]["g7"]["ist"] <= -f.SD
    tr = lambda g: O[g]["tr"] <= -4.3
    asil = {b: _asil(O, i) for i, b in enumerate(ok.BA)}
    ekle = lambda ad, *x: P.setdefault(ad, []).append(x)
    for G, b in A.items():
        for h in (b.get("g7") or {}).get("hafta", []):
            W = gunler(h["ilk"], h["son"])
            for t, x in h["p"].items():
                v = _var(O, W, soguk if t == "soguk" else Du.get)
                if v is not None and h["ilk"] > G:
                    ekle(f"7G {t} olasılığı, {_bant(G, h['ilk'])}", x["p"], v, x["siklik"], h["ilk"], h["son"])
        d = (b.get("g7") or {}).get("gunluk")
        for t in ("duzen", "soguk") if d else ():
            for ad, L in d[t].items():
                for i, y in enumerate(L):
                    g = kay(d["ilk"], i)
                    if y is not None and g in O and g > G and (v := soguk(g) if t == "soguk" else Du.get(g)) is not None:
                        sik = next((h["p"][t]["siklik"] for h in b["g7"]["hafta"] if t in h["p"]), None)
                        ekle(f"7G günlük {t} payı, {ad}, {_bant(G, g)}", y / 100, v, .5 if sik is None else 1 - (1 - sik) ** (1 / 7), g, kay(g, 6))      # ardışık günlerin havası da bağımsız değildir: haftada bir sayılır
        for x in b.get("j7") or []:
            if x["ilk"] <= G:
                continue
            W = gunler(x["ilk"], x["son"])
            if (v := _var(O, W, tr)) is not None and x["soguk"]["normal"] is not None:
                ekle(f"7J Türkiye'ye soğuk payı, {_bant(G, x['ilk'])}", x["soguk"]["pay"] / 100, v, x["soguk"]["normal"] / 100, x["ilk"], x["son"])
            if not all(g in O for g in W):
                continue
            ist = {a: float(np.mean([O[g]["ist"][a] for g in W])) for a in x["istanbul"]}
            aralik += [q["p10"] <= ist[a] <= q["p90"] for a, q in x["istanbul"].items() if q.get("p10") is not None]
            C = [c for c in x["kume"] if "izgara" in c]
            if len(C) > 1 and len(C) == len(x["kume"]) and all("izgara" in O[g] for g in W):
                uz = lambda c: sum(float(np.mean((np.array(c["izgara"][f"{a}n"]) - np.mean([O[g]["izgara"][f"{a}n"] for g in W], 0)) ** 2)) / s ** 2 for a, s in (("z500", 100), ("t850", 5), ("msl", 8)))
                U = [uz(c) for c in C]
                q, p = int(np.argmin(U)), np.array([c["pay"] for c in C])
                e = np.eye(len(C))[q]
                K.append({"gun": G, "donem": x["kimlik"], "ilk": x["ilk"], "son": x["son"], "kume": len(C), "en_yakin": q, "pay": float(p[q]), "sira": int((p > p[q]).sum()) + 1, "brier": float(((p / p.sum() - e) ** 2).sum()), "esit": float(((1 / len(C) - e) ** 2).sum())})
        for s in ar.satirlar(b):
            s = json.loads(s)
            H = s.get("hedef")
            if s.get("tur") != "soguk" or not H or s.get("pay") is None or s.get("bolge") not in asil or H["ilk"] <= G:
                continue
            B, bak = asil[s["bolge"]]
            W = gunler(H["ilk"], H["son"])
            if all(g in bak for g in gunler(kay(H["ilk"], -ok.BOSLUK), kay(H["son"], 1))):      # başlangıç ve ikinci gün ancak çevre günler bilinirse bellidir
                ekle(f"7K soğuk olayı payı, {_bant(G, H['ilk'])}", s["pay"], any(g in B for g in W), s["olagan"], H["ilk"], H["son"])
    ek: dict = {}
    if K:
        n = _donem_say([(k["ilk"], k["son"]) for k in K])
        ek["7J kümeleri"] = {"eslesme": len(K), "bagimsiz": n, "one_cikan_dogru": sum(k["sira"] == 1 for k in K), "gerceklesen_kumenin_ortalama_payi": round(float(np.mean([k["pay"] for k in K])), 3), "brier": round(float(np.mean([k["brier"] for k in K])), 4),
                             "esit_pay_brier": round(float(np.mean([k["esit"] for k in K])), 4), "yorum": "henüz yetersiz örnek" if n < EN_AZ else "eşit paydan iyi" if np.mean([k["brier"] - k["esit"] for k in K]) < 0 else "eşit paydan iyi değil", "satir": K}
    if aralik:
        ek["7J İstanbul aralığı"] = {"eslesme": len(aralik), "aralikta": round(float(np.mean(aralik)), 3), "beklenen": .8}
    return P, ek


def dogrula(A: dict[str, dict], bugun: str | None = None) -> dict:
    A = {g: b for g, b in A.items() if not bugun or g <= bugun}
    if not A:
        return {"gun": 0, "durum": "arşiv boş"}
    Z, O = zincir(A), gercek(A)
    P, ek = esle(A, O)
    en = max((v["bagimsiz"] for v in (_ozet(L) for L in P.values())), default=0)
    G = [g for g in O if g > min(A)]
    return {"gun": len(A), "ilk": min(A), "son": max(A), "zincir": Z, "gozlem": {"gun": len(O), "ilk_tahminden_sonra": len(G), "gunluk_ortalamadan": sum("yaklasik" in O[g] for g in G)},
            "eslesen_gun": len({g for g, b in A.items() if any(q > g for q in O)}), "puan": {ad: _ozet(L) for ad, L in sorted(P.items())}, **({"ek": ek} if ek else {}),
            "durum": "zincir bozuk" if Z["hata"] or Z["k7"]["hata"] else "vadesi gelen tahmin yok" if not P else "henüz yetersiz örnek" if en < EN_AZ else "puanlandı"}


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog="python -m havadrm.sabah35.dogrula35", description=__doc__.splitlines()[0])
    a.add_argument("dokum")
    a.add_argument("--bugun", help="bu günden sonra yazılan arşiv okunmaz")
    x = a.parse_args(argv)
    S = dogrula(oku(x.dokum), x.bugun)
    print(json.dumps(S, ensure_ascii=False, indent=1))
    return int(S["durum"] == "zincir bozuk")


if __name__ == "__main__":
    sys.exit(main())
