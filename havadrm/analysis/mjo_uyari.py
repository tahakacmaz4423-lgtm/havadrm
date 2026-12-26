"""MJO'nun önden haberi: 2–3 hafta sonra Türkiye üzerinde üst seviye oluğu oluşması kolaylaşıyor mu, zorlaşıyor mu?

Kar gününü söylemez; o ayrıca sınandı ve MJO takvimi geçemedi. Büyük düzene ise izi var (`araclar/mjo_olcum.py`, 1990–2025'in 36 kışı):
bir haftanın ortasından 14 ve 21 gün önce MJO 1–4. fazda ve güçlüyken (genlik ≥ 1) o hafta oluk normalin 0,51 katı sıklıkta kuruldu
(rastlantı aralığı 0,79–1,21; iki yarıda 0,45 ve 0,59). 5–8. fazda 1,26 kat; bu rastlantı aralığının sınırındadır ve ikinci yarıda zayıftır (1,14).
2000–2020'nin 257 GEFS tahmininde de modelin kendi oluk tahminine 8–21. günlerde ek bilgi kattı. Hareket puanına ve kar yüzdesine girmez.
"""
from __future__ import annotations

from datetime import date, timedelta

from .commentary import _aralik, _tarih

GEC = (14, 21)
# normalin kaç katı sıklıkta kuruldu (oluk / Balkan soğuğu): fren 0,51/0,67, yalnız 21 gün öncesi biliniyorsa 0,65/0,76; destek 1,26/1,09, yalnız 21 gün öncesiyle 1,20/1,02
KIS = (12, 1, 2)                                              # ölçüm yalnız bu ayların haftalarını kapsar
EN_AZ = 4                                                     # gün; daha kısa parçalar dönem sayılmaz


def _kol(r: dict | None) -> int | None:
    return None if r is None else 0 if r["amp"] < 1 else -1 if r["phase"] <= 4 else 1


def gun(M: dict[date, dict], c: date) -> tuple[str, bool] | None:
    """Ortası c olan haftanın (kol, iki gözlem de var mı) değeri; 21 gün öncesi henüz gözlenmediyse None."""
    a, b = (_kol(M.get(c - timedelta(k))) for k in GEC)
    if b is None:
        return None
    t = b + (a or 0)
    return "+" if t > 0 else "−" if t < 0 else "·", a is not None


def _metin(d: str, tam: bool) -> str:
    if d == "−":
        return ("MJO fren yapıyor: geçmişte böyle dönemlerde Türkiye üzerinde üst seviye oluğu, normalin " + ("yarısı" if tam else "üçte ikisi")
                + " kadar sık geldi. Balkanlar'a soğuk inmesi de seyrekti.")
    if d == "+":
        return "MJO biraz lehte: geçmişte böyle dönemlerde Türkiye üzerinde üst seviye oluğu normalden biraz sık geldi (yaklaşık 1,2 kat). Etki küçük ve kesin değil; tek başına kar demek değil."
    return "MJO bu dönem için yön göstermiyor."


def build(rmm: list[dict], bugun: date) -> dict | None:
    """{b, t, simdi, donem: [{ad, start, end, d, t}], gun: {tarih: kol}, son}"""
    if not rmm:
        return None
    M = {r["date"]: r for r in rmm}
    son = rmm[-1]
    G = [(c, x) for i in range(0, 36) if (c := bugun + timedelta(i)).month in KIS and (x := gun(M, c))]
    if not G:
        return None
    L: list[dict] = []
    for c, (d, tam) in G:
        if L and L[-1]["d"] == d and (c - L[-1]["b"]).days == 1:
            L[-1]["b"] = c
            L[-1]["tam"] += tam
        else:
            L.append({"d": d, "a": c, "b": c, "tam": int(tam)})
    n = lambda x: (x["b"] - x["a"]).days + 1
    D = [{"ad": _aralik(str(x["a"]), str(x["b"])), "start": str(x["a"]), "end": str(x["b"]), "d": x["d"], "t": _metin(x["d"], 2 * x["tam"] >= n(x))}
         for x in L if x["d"] != "·" and n(x) >= EN_AZ]
    uzak = G[-1][0]
    simdi = (f"Son ölçüm {_tarih(str(son['date']))}: " + (f"{son['phase']}. faz, genlik {son['amp']:.1f}".replace(".", ",").replace(",", ".", 1) if son["amp"] >= 1 else
             f"MJO zayıf (genlik {son['amp']:.1f})".replace(".", ",")) + f". Bu ölçümle en çok {_tarih(str(uzak))} gününe kadarını söyleyebilirim.")
    if not D:
        b, t = "MJO şu an yön göstermiyor", "Önümüzdeki üç hafta için ne hareketlenme ne sakinlik işareti veriyor."
    elif D[0]["d"] == "−":
        b = f"MJO {_tarih(D[0]['end'])} gününe kadar fren yapıyor" if D[0]["start"] <= str(bugun + timedelta(3)) else f"MJO fren yapacak: {D[0]['ad']}"
        arti = next((x for x in D[1:] if x["d"] == "+"), None)
        t = (f"Sonrasında biraz lehe dönüyor: {arti['ad']}." if arti else "Sonrasında fren kalkıyor; hareketlenme işaretini o tarihten sonra ara." if date.fromisoformat(D[0]["end"]) < uzak else
             "Frenin ne zaman kalkacağı yeni ölçümlerle belli olacak.")
    else:
        b, t = f"MJO hareketlenme için biraz lehte: {D[0]['ad']}", "Kar için ayrıca soğuk gerekir; yukarıdaki sistemlere ve soğuğun yoluna birlikte bak."
    return {"b": b, "t": t, "simdi": simdi, "donem": D, "gun": {str(c): x[0] for c, x in G}, "son": str(son["date"])}


def kisa(m: dict | None, c: date) -> str | None:
    """Takip kartındaki tek satır: ortası c olan dönem için MJO'nun sözü."""
    if not m or c.month not in KIS:
        return None
    d = m["gun"].get(str(c))
    if d is None:
        return f"Henüz söyleyemez; {_tarih(str(c - timedelta(21)))} gününün ölçümü gelince belli olur."
    return {"−": "Aleyhte: böyle dönemlerde Türkiye üzerinde üst seviye oluğu normalden seyrek geldi.", "+": "Biraz lehte: böyle dönemlerde üst seviye oluğu normalden biraz sık geldi.",
            "·": "Yön göstermiyor."}[d]
