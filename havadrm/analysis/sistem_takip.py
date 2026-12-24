"""Sistem takibi: uzaktaki her hareketli döneme kalıcı bir kimlik verir; tarihi kaysa da ilk işareti, gidişi ve sonucu aynı kayıtta kalır.

GEFS'in 35 günlük koşusu 7 günlük kayan pencerelerle taranır (`hareket.py` puanı). Puanı 4 ve üstü olan dönem aday olur; sonraki koşuda
ortası en çok 3 gün kaymış, işaretleri benzeyen aday aynı kimlikte kalır. İki ayrı koşuda eşleşmeyen (puanı düşen, işaretleri değişen ya da tarihi çok kayan) kapanır; nedeni yazılır, kaydı silinmez.
Aynı koşu ikinci kez işlenmez: raporu tekrar almak süreklilik kanıtı sayılmaz. Kayıt `history` belgelerinde taşınır.

Takip bir hafıza aracıdır, kar olasılığını artırmaz: `araclar/takip_sinav.py` ile 2000–2026'da sınandı; "iki koşuda da görünsün" şartı
aynı sayıda haftada tek koşunun puanından daha isabetli çıkmadı.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from . import hareket, mjo_uyari
from .commentary import _aralik, _tarih

ESIK = 4                           # aday olma puanı (16 üzerinden)
KAYMA, TOPLAM = 3, 5               # bir koşudan ötekine ve ilk tarihe göre en çok kayma (gün)
BENZER = .5                        # işaret desenlerinin en az ilişkisi
KACAN = 2                          # kaç ayrı koşuda 4'ün altında kalınca kapanır
YAKIN = 8                          # ortası bundan yakınsa artık 15 günlük tahminin işidir
SAKLA = 60                         # kapanan kayıt kaç gün taşınır
K = tuple(hareket.AD)
g = date.fromisoformat


def pencereler(ham: dict, run: date, gunler: list[date]) -> list[dict]:
    """Koşunun 7 günlük kayan pencereleri: [{c: orta gün, lead, p: {işaret: puan}, z: [işaret sapması]}]; eksik günlü pencere atlanır."""
    out = []
    for lead in range(YAKIN, 33):
        c = run + timedelta(lead)
        ix = [i for i, d in enumerate(gunler) if abs((d - c).days) <= 3]
        if len(ix) < 7:
            continue
        z = hareket.sapma({k: v[:, ix] for k, v in ham.items()}, [gunler[i] for i in ix], lead)
        if not np.isfinite(list(z.values())).all():                # eksik alan sinyal kaybı sayılmaz
            continue
        out.append({"c": c, "lead": lead, "p": hareket.puanla(z, lead), "z": [z[k] for k in K]})
    return out


toplam = lambda w: sum(w["p"].values())


def adaylar(P: list[dict]) -> list[dict]:
    """Puanı yeten, birbiriyle 4 ve daha çok günü örtüşmeyen pencereler; en güçlüsünden başlanır, eşitlikte sapması büyük olan."""
    out = []
    for w in sorted((w for w in P if toplam(w) >= ESIK), key=lambda w: (-toplam(w), -sum(w["z"]), w["lead"])):
        if all(abs((w["c"] - x["c"]).days) > 3 for x in out):
            out.append(w)
    return sorted(out, key=lambda w: w["c"])


def _iliski(a, b) -> float:
    a, b = np.array(a, float), np.array(b, float)
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0


def guncelle(kayit: dict | None, run: date, P: list[dict]) -> dict:
    """Kaydı yeni koşuyla ilerletir. Daha önce işlenmiş ya da ondan eski koşu hiçbir şeyi değiştirmez."""
    S = {"kosu": None, "sira": 0, "olay": []} | (kayit or {})
    if S["kosu"] and run <= g(S["kosu"]):
        return S
    olay = [dict(o, iz=list(o["iz"])) for o in S["olay"]]
    for o in olay:
        if o["durum"] == "açık" and (g(o["orta"]) - run).days < YAKIN:
            o["durum"], o["bitti"] = "yaklaştı", str(run)
    A, acik = adaylar(P), [o for o in olay if o["durum"] == "açık"]
    es = []
    for i, o in enumerate(acik):
        for j, w in enumerate(A):
            if abs((w["c"] - g(o["orta"])).days) <= KAYMA and abs((w["c"] - g(o["ilk"])).days) <= TOPLAM and (r := _iliski(o["z"], w["z"])) >= BENZER:
                es.append((r, -abs((w["c"] - g(o["orta"])).days), i, j))
    ei, ej = {}, set()
    for _, _, i, j in sorted(es, reverse=True):
        if i not in ei and j not in ej:
            ei[i] = j
            ej.add(j)
    for i, o in enumerate(acik):
        if i in ei:
            w = A[ei[i]]
            o |= {"orta": str(w["c"]), "z": [round(x, 1) for x in w["z"]], "p": {k: v for k, v in w["p"].items() if v}, "kacan": 0}
            o["iz"].append([str(run), toplam(w), str(w["c"])])
        else:                                                      # kaybolduysa yerindeki pencerenin puanı yazılır, gizlenmez
            w = min(P, key=lambda w: abs((w["c"] - g(o["orta"])).days), default=None)
            if w is None or abs((w["c"] - g(o["orta"])).days) > 1:
                continue                                           # o günler bu koşuda yok: ne destek ne kayıp
            o["iz"].append([str(run), toplam(w), o["orta"]])
            o["p"] = {k: v for k, v in w["p"].items() if v}
            o["kacan"] += 1
            if o["kacan"] >= KACAN:
                o["durum"], o["bitti"] = "kapandı", str(run)
                yakin = [w for w in A if abs((w["c"] - g(o["orta"])).days) <= KAYMA]
                o["neden"] = ("puan" if not yakin else "tarih" if any(_iliski(o["z"], w["z"]) >= BENZER for w in yakin) else "desen")
    n = S["sira"]
    for j, w in enumerate(A):
        if j not in ej:
            n += 1
            olay.append({"id": n, "durum": "açık", "ilk": str(w["c"]), "orta": str(w["c"]), "z": [round(x, 1) for x in w["z"]],
                         "p": {k: v for k, v in w["p"].items() if v}, "iz": [[str(run), toplam(w), str(w["c"])]], "kacan": 0})
    olay = [o for o in olay if o["durum"] == "açık" or (run - g(o["bitti"])).days <= SAKLA]
    return {"kosu": str(run), "sira": n, "olay": olay}


def sonucla(S: dict, kar: dict[str, float]) -> dict:
    """Dönemi geçmiş sistemlere gerçekleşen karı yazar. Son aralık ve ilk söylenen aralık ayrı puanlanır; kar görülmediyse eksik gözlemde sonuç yazılmaz.
    kar: {gün: cm}; bir havalimanında en az 3 saat kar yağan gün de 1 sayılır (`app_data`)."""
    gunler = lambda c: [str(g(c) + timedelta(i)) for i in range(-3, 4)]

    def bak(c):
        G = gunler(c)
        if any((kar.get(d) or 0) >= 1 for d in G):                     # olumlu kanıt tek başına yeter
            return True
        return None if any(kar.get(d) is None for d in G) else False
    for o in S["olay"]:
        if o["durum"] != "açık" and "kar" not in o and (x := bak(o["orta"])) is not None and (y := bak(o["ilk"])) is not None:
            o["kar"], o["kar_ilk"] = x, y
            if x:                                                      # komşu iki dönem aynı kar gününü paylaşıyorsa olay bir kez sayılır
                o["kar_gun"] = [d for d in gunler(o["orta"]) if (kar.get(d) or 0) >= 1]
    T = [o for o in S["olay"] if o.get("kar_gun")]
    for o in T:
        es = [x for x in T if x is not o and set(x["kar_gun"]) & set(o["kar_gun"])]
        uz = lambda x: (min(abs((g(d) - g(x["orta"])).days) for d in x["kar_gun"]), x["id"])
        if es and uz(y := min(es, key=uz)) < uz(o):
            o["ortak"] = _ad(y["orta"])
    return S


# --- uygulamanın okuduğu belge ------------------------------------------------------------------

def _ad(c: str) -> str:
    return _aralik(str(g(c) - timedelta(3)), str(g(c) + timedelta(3)))


def _gidis(o: dict) -> str:
    """Son değişim ve ilk kayda göre durum birlikte söylenir; aradaki düşüş gizlenmez."""
    p = [x[1] for x in o["iz"]]
    if len(p) < 2:
        return "Yeni göründü."
    son, ilk = p[-1] - p[-2], p[-1] - p[0]
    a = f"Son koşuda puanı {p[-2]}'{_den(p[-2])} {p[-1]}'{_e(p[-1])} {'çıktı' if son > 0 else 'indi'}" if son else f"Son koşuda puanı {p[-1]}'{_de(p[-1])} kaldı"
    if len(p) < 3:
        return a + "."
    b = f"ilk göründüğünden {abs(ilk)} puan {'yüksek' if ilk > 0 else 'düşük'}" if ilk else "ilk göründüğü düzeyde"
    dip = min(p[1:-1])
    return f"{a}; {b}" + (f", arada {dip}'{_e(dip)} kadar inmişti." if dip < min(p[0], p[-1]) else ".")


_EK = {0: "dan", 1: "den", 2: "den", 3: "ten", 4: "ten", 5: "ten", 6: "dan", 7: "den", 8: "den", 9: "dan", 10: "dan", 11: "den", 12: "den", 13: "ten", 14: "ten", 15: "ten", 16: "dan"}
_den = lambda n: _EK[n]
_de = lambda n: _EK[n][:-1]
_e = lambda n: {0: "a", 1: "e", 2: "ye", 3: "e", 4: "e", 5: "e", 6: "ya", 7: "ye", 8: "e", 9: "a", 10: "a", 11: "e", 12: "ye", 13: "e", 14: "e", 15: "e", 16: "ya"}[n]


def _avrupa(o: dict, ec: list[dict], lead: float) -> dict:
    """Avrupa modelinin 46 günlük haftalarıyla karşılaştırma: kaç işaretin karşılığı var, kaçını görüyor."""
    w = next((w for w in ec if w["start"] <= o["orta"] <= w["end"]), None)
    T = hareket.tablo()
    R = {k: hareket._avrupa(k, w, float(np.interp(lead, T["hafta"], T["isaret"][k]["e80"]))) for k in o["p"]}
    var = {k: v for k, v in R.items() if v}
    if not var:
        t = "Avrupa modeliyle karşılaştıramadım: " + ("o haftanın verisi yok." if not w or not w.get("z") else "bu işaretlerin onda karşılığı yok.")
    else:
        ad = lambda s: hareket._say([kucuk(hareket.AD[k][0]) for k, v in var.items() if v == s])
        t = f"Avrupa modeliyle {len(R)} işaretten {len(var)} tanesini karşılaştırabildim. " + " ".join(
            f"{x} {ad(s)}." for s, x in (("+", "Gördüğü:"), ("·", "Kararsız olduğu:"), ("−", "Görmediği:")) if s in var.values())
    return {"t": t, "d": "·" if not var else "+" if list(var.values()).count("+") > list(var.values()).count("−") else "−" if "−" in var.values() and "+" not in var.values() else "·"}


kucuk = lambda s: s if s.startswith(("İsk", "Ural", "Brit", "Türk", "Grö", "Balk", "Batı")) else s[0].lower() + s[1:]


def _risk(p: dict) -> str:
    if not p.get("balkan") and not p.get("rusya"):
        return "Balkanlar'da ve Batı Rusya'da belirgin soğuk görünmüyor; soğuk kaynağı olmadan kar olmaz."
    if not p.get("balkan"):
        return "Soğuk Rusya'da birikiyor ama Balkanlar'a indiği görünmüyor; doğumuzdan geçebilir."
    if not p.get("oluk"):
        return "Soğuk var ama Türkiye'ye yağış getirecek oluk belirgin değil; kuru soğuk olabilir."
    return "Soğuk ile yağışın aynı saatlere denk gelip gelmeyeceği bu mesafeden görülmez."


def _sirada(c: date, bugun: date) -> str:
    lead = (c - bugun).days
    if lead > 21:
        return f"{_tarih(str(c - timedelta(21)))} gününe kadar puanı 4'ün üstünde kalıyor mu? Bu kadar uzakta puan karı takvimden iyi bilemedi."
    if lead > 14:
        return f"{_tarih(str(c - timedelta(14)))} gününden sonra puanı 6'yı buluyor mu? Eski tahminlerde kar o eşikten sonra arttı."
    return "15 günlük tahminde soğuk ve yağış aynı saatlere denk geliyor mu? Takvim ve Diyagram bölümüne bak."


KAPANIS = {"puan": "Kapandı: iki koşuda da puanı 4'ün altında kaldı (en son {}).",
           "desen": "Kapandı: o günlerde hâlâ hareket var (puan {}) ama işaretleri başka; ayrı kayıtla izleniyor.",
           "tarih": "Kapandı: ilk söylediğim tarihten 5 günden çok uzaklaştı (puan {}); ayrı kayıtla izleniyor."}
ASAMA = ((14, "yakın takip"), (21, "izleme"), (99, "tarama"))


def belge(S: dict, ec: list[dict], bugun: date, mjo: dict | None = None) -> dict:
    """{kosu, acik: [...], biten: [...], ozet}. acik: önce yakın aşama, sonra puan."""
    acik, biten = [], []
    for o in S["olay"]:
        c, iz = g(o["orta"]), o["iz"]
        kay = (c - g(o["ilk"])).days
        x = {"id": o["id"], "ad": _ad(o["orta"]), "start": str(c - timedelta(3)), "end": str(c + timedelta(3)), "puan": iz[-1][1], "iz": [i[:2] for i in iz][-8:],
             "ilk": f"İlk işaret {_tarih(iz[0][0])} koşusunda, dönemin ilk gününe {(g(o['ilk']) - g(iz[0][0])).days - 3} gün kala" + (f"; o zaman {_ad(o['ilk'])} görünüyordu." if kay else ".")
             + (f" Uygulama bunu {_tarih(o['gor'])} günü eski koşulardan tamamladı." if o.get("gor") and (g(o["gor"]) - g(iz[0][0])).days > 2 else ""),
             "kayma": f"{abs(kay)} gün {'gecikti' if kay > 0 else 'öne geldi'}" if kay else ""}
        if o["durum"] == "açık" and c > bugun:
            lead = (c - bugun).days
            x |= {"asama": next(a for n, a in ASAMA if lead <= n), "gidis": _gidis(o), "isaret": [hareket.AD[k][0] for k in sorted(o["p"], key=lambda k: -o["p"][k])],
                  "avrupa": _avrupa(o, ec, lead), "risk": _risk(o["p"]), "sirada": _sirada(c, bugun), "mjo": mjo_uyari.kisa(mjo, c), "zayif": o["kacan"] > 0}
            acik.append(x)
        else:
            x["son"] = {"kapandı": KAPANIS.get(o.get("neden"), "Kapandı.").format(iz[-1][1]) + (f" {_gidis(o)}" if len(iz) > 2 else ""), "yaklaştı": "Yaklaştı: artık 15 günlük tahminin içinde."}.get(o["durum"], "Dönemi geçti.")
            if "kar" in o:
                x["son"] += " O dönemde İstanbul'da " + ("kar yağdı." if o["kar"] else "kar yağmadı.") + ("" if o["kar"] == o["kar_ilk"] else " İlk söylediğim aralıkta ise " + ("yağdı." if o["kar_ilk"] else "yağmadı."))
                if o.get("ortak"):
                    x["son"] += f" Bu kar {o['ortak']} dönemine de düşüyor; tek kar sayılır."
            biten.append(x | {"_": o.get("bitti", S["kosu"])})
    sira = {a: i for i, (_, a) in enumerate(ASAMA)}
    acik.sort(key=lambda x: (sira[x["asama"]], x["zayif"], -x["puan"]))
    biten.sort(key=lambda x: (x.pop("_"), x["id"]), reverse=True)
    one = [x for x in acik if x["asama"] != "tarama" and not x["zayif"]]
    if one:
        b, t = f"İzlediğim dönem: {one[0]['ad']}", one[0]["gidis"]
    elif acik:
        b, t = "İzlemeye değer belirgin bir dönem yok", "Aşağıdakiler zayıflıyor ya da çok uzakta; yalnız kaydını tutuyorum."
    else:
        b, t = "İzlemeye değer belirgin bir dönem yok", "Önümüzdeki haftalarda hiçbir dönemin puanı 4'ü bulmuyor."
    return {"kosu": S["kosu"], "acik": acik, "biten": biten[:6], "ozet": {"b": b, "t": t}}
