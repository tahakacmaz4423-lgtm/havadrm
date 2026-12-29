"""Gözüm bu haftada: uzak haftalardan takibe en değer olanı, nedenleri, eksikleri, ne zaman neye bakılacağı ve gidişi.

Gerçek işaret yoksa bunu açıkça söyler ve yalnız en yatkın haftayı gösterir; her haftayı önemliymiş gibi sunmaz.
Kaynak: hazır kar raporu (hareket puanları + haftaların kendi analizi); yeni veri indirmez.
"""
from __future__ import annotations

from datetime import date, timedelta

from .candidate import izlenecek
from .commentary import _aralik, _tarih, pct

DUZEY = {3: "kritik", 2: "kıpırdanma", 1: "erken işaret", 0: "sakin"}
ESIK = 6                             # 8–14 gün kala karın belirgin arttığı hareket puanı (hareket.py; bağımsız sınavda yalnız 4 hafta)


def _duzey(h: dict | None, w: dict | None) -> int:
    d = (h or {}).get("duzey")
    if d in ("hareketli", "kıpırdanma"):                          # "kritik" için bağımsız bir model de görmeli; karar bildirimle aynıdır
        k = (h or {}).get("karar") or {}
        return 3 if d == "hareketli" and len(k.get("destek", [])) >= 2 and not k["karsi"] else 2
    return 1 if w and w["hbase"] > .005 and w["hp"] >= 1.2 * w["hbase"] else 0


def _nedenler(h: dict | None, w: dict | None) -> tuple[list[dict], list[str]]:
    var, yok = [], []
    for i in (h or {}).get("isaret", []):
        ek = {"+": " Avrupa modeli de görüyor.", "−": " Avrupa modeli görmüyor."}.get(i.get("ec"), "")
        var.append({"d": "+" if i["kar"] >= 1.5 else "·", "t": f"{i['ad']}{', belirgin' if i['g'] > 1 else ''}: {i['ne']}.{ek}"})
    if h and h.get("avrupa") == "karşı" and not any(i.get("ec") == "−" for i in h["isaret"]):
        yok.append("Avrupa modeli bu hareketi görmüyor.")
    if w:
        takvim = [t for t in w["why"] if t.startswith("Takvim")]
        var += [{"d": "+", "t": t} for t in w["why"] if t not in takvim and not t.startswith("Şimdilik")]
        var += [{"d": "+", "t": f"{x['ad']}: model üyelerinde {pct(x['p'])}" + (f", olağanı {pct(x['n'])}" if x["n"] is not None else "") + f" ({x['t']})."} for x in w["desen"] if x["d"] == "+"]
        var += [{"d": "·", "t": t} for t in takvim]
        yok += w["missing"]
        yok += [f"{x['ad']}: model üyelerinde {pct(x['p'])}, olağanı {pct(x['n'])} ({x['t']})." for x in w["desen"] if x["d"] == "−" and x["n"] is not None]
    return sorted(var, key=lambda x: x["d"] != "+")[:4], yok[:3]


def _gidis(start: str, h: dict | None, w: dict | None, bugun: str, gecmis: list[dict]) -> dict | None:
    """Önceki raporlara göre güçleniyor mu: {d: +/−/·, t}"""
    out, d = [], "·"
    if h and len(h["iz"]) > 1:
        d = {"güçleniyor": "+", "zayıflıyor": "−"}.get(h["yon"], "·")
        out.append(f"Hareket puanı {' → '.join(str(p) for _, p in h['iz'])} ({_tarih(h['iz'][0][0])} – {_tarih(h['iz'][-1][0])} koşuları)" + ("." if d != "·" else ", belirgin değişim yok."))
    P = sorted(((g["date"], g["hafta"][start][0]) for g in gecmis if g["date"] < bugun and (g.get("hafta") or {}).get(start)), reverse=True)
    if w and P:
        f = w["hp"] - P[0][1]
        out.append(f"Haftanın kar olasılığı {_tarih(P[0][0])} raporunda {pct(P[0][1])}, şimdi {pct(w['hp'])}.")
        if d == "·" and abs(f) >= .05:
            d = "+" if f > 0 else "−"
    n = 0
    for g in sorted((g for g in gecmis if g["date"] < bugun), key=lambda g: g["date"], reverse=True):
        if (g.get("gozum") or [None])[0] != start:
            break
        n += 1
    if n:
        out.append(f"Önceki {n} raporda da gözüm bu haftadaydı." if n > 1 else "Önceki raporda da gözüm bu haftadaydı.")
    return {"d": d, "t": " ".join(out)} if out else None


def build(snow: dict, gecmis: list[dict] = ()) -> dict | None:
    """snow: uygulamanın kar belgesi → {start, end, ad, kala, duzey, baslik, alt, neden, eksik, izle, gidis, guven}"""
    bugun = snow["generated"][:10]
    H = {w["start"]: w for w in (snow.get("hareket") or {}).get("haftalar") or [] if w["start"] > bugun}
    W = {w["start"]: w for w in (snow.get("commentary") or {}).get("haftalar") or [] if w["start"] > bugun}
    if not H and not W:
        return None
    oran = lambda s: W[s]["hp"] / max(W[s]["hbase"], .005) if s in W else 0
    s = max({**H, **W}, key=lambda s: (_duzey(H.get(s), W.get(s)), H.get(s, {}).get("yon") == "güçleniyor", H.get(s, {}).get("puan", 0), oran(s)))
    n = _duzey(H.get(s), W.get(s))
    if not n and W:                                             # işaret yok: raporun en yatkın bulduğu hafta
        s = next((k for k, w in W.items() if w["one_cikan"]), max(W, key=oran))
    h, w = H.get(s), W.get(s)
    pzt, g = date.fromisoformat(s), date.fromisoformat(bugun)
    son = (pzt + timedelta(6)).isoformat()
    ad, kala = _aralik(s, son), (pzt - g).days
    var, yok = _nedenler(h, w)
    baslik = {3: f"{ad} haftası kritik", 2: f"{ad} haftasında kıpırdanma var", 1: f"{ad} haftası için erken bir işaret var", 0: "Şu an kritik hafta yok"}[n]
    yalniz = not any(x["d"] == "+" for x in var)
    alt = {3: f"{kala} gün kaldı. Hava düzeni bu haftada olağanından belirgin ayrılıyor; bu mesafede böyle işaretler eski tahminlerde karı artırdı, ama bağımsız sınavda yalnız 4 örneği var.",
           2: f"{kala} gün kaldı. " + ("Hava düzeni olağanından belirgin ayrılıyor ama bunu bağımsız bir model doğrulamadı." if (h or {}).get("duzey") == "hareketli" else "Düzen hareketleniyor ama kar için henüz yeterli değil."),
           1: f"{kala} gün kaldı. Avrupa modeli karı normalin üstünde görüyor; bu kadar uzakta bu işaret sık sık boşa çıkar.",
           0: f"En yatkını {ad}, {kala} gün sonra. " + ("Onu öne çıkaran takvim; havada destekleyen bir işaret yok." if yalniz else "Lehine zayıf işaretler var ama kar beklentisine yetmiyor.")}[n]
    izle = izlenecek(pzt, g)
    a, b = pzt + timedelta(3 - 14), pzt + timedelta(3 - 8)
    if n < 3 and (h or {}).get("duzey") != "hareketli" and b >= g:
        izle.append({"t": _aralik(max(a, g).isoformat(), b.isoformat()), "ne": f"Hareket puanı {ESIK} olmalı" + (f" (şimdi {h['puan']})" if h else "") + ". Eski tahminlerde kar bu eşikten sonra belirgin arttı.", "_": max(a, g)})
    izle.sort(key=lambda x: x["_"])
    return {"start": s, "end": son, "ad": ad, "kala": kala, "duzey": DUZEY[n], "baslik": baslik, "alt": alt, "neden": var, "eksik": yok,
            "izle": [{"t": x["t"], "ne": x["ne"]} for x in izle], "gidis": _gidis(s, h, w, bugun, list(gecmis)),
            "guven": (h or {}).get("guven") or "yalnız izleme", "uzunu": bool(h)}
