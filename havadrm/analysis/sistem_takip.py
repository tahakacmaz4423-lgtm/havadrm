"""Sistem takibi: uzaktaki her hareketli döneme kalıcı bir kimlik verir; tarihi kaysa da ilk işareti, gidişi ve sonucu aynı kayıtta kalır.

GEFS'in 35 günlük koşusu 7 günlük kayan pencerelerle taranır (`hareket.py` puanı). Puanı 4 ve üstü olan dönem aday olur; sonraki koşuda
ortası en çok 3 gün kaymış, işaretleri benzeyen aday aynı kimlikte kalır. İki ayrı koşuda eşleşmeyen (puanı düşen, işaretleri değişen ya da tarihi çok kayan) kapanır; nedeni yazılır, kaydı silinmez.
Eşleşmeler `iz`de, eşleşmeyen koşularda aynı tarihlerin aldığı puan `kars`ta durur: ikincisi eğilim ya da süreklilik kanıtı değildir (`uyari.karar`).
Aynı koşu ikinci kez işlenmez: raporu tekrar almak süreklilik kanıtı sayılmaz. Kayıt `history` belgelerinde taşınır.

Yalnız bir ailede görünen sistem de silinmez: sahibi o kaynaktır (`sahip`), sessizce izlenir. Öteki ailelerin aynı döneme bakışı `degerlendir` ile
her raporda kayda eklenir; durum ve haber kararı `uyari.karar`'dan gelir. Kapanan sistem kısa sürede geri gelirse aynı kimlikle sürer.

Takip bir hafıza aracıdır, kar olasılığını artırmaz: `araclar/takip_sinav.py` ile 2000–2026'da sınandı; "iki koşuda da görünsün" şartı
aynı sayıda haftada tek koşunun puanından daha isabetli çıkmadı.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from . import aile, hareket, mjo_uyari, uyari
from .commentary import _aralik, _tarih

ESIK = aile.ESIK                   # aday olma puanı (16 üzerinden)
KAYMA, TOPLAM = aile.KAYMA, 5      # bir koşudan ötekine ve ilk tarihe göre en çok kayma (gün)
BENZER = aile.BENZER               # işaret desenlerinin en az ilişkisi
KACAN = 2                          # kaç ayrı koşuda 4'ün altında kalınca kapanır
YAKIN = 8                          # ortası bundan yakınsa artık 15 günlük tahminin işidir
SAKLA = 60                         # kapanan kayıt kaç gün taşınır
ANA = "gefs35"                     # kaydın asıl sahibi: 35 güne uzanan tek günlük koşu
GERI = 14                          # kapanan sistem bu kadar gün içinde geri gelirse yeni olay açılmaz
K = tuple(hareket.AD)
g = date.fromisoformat


def pencereler(ham: dict, run: date, gunler: list[date], kayma: bool = True) -> list[dict]:
    """Koşunun 7 günlük kayan pencereleri: [{c: orta gün, lead, p: {işaret: puan}, z: [işaret sapması]}]; eksik günlü pencere atlanır."""
    out = []
    for lead in range(YAKIN, 33):
        c = run + timedelta(lead)
        ix = [i for i, d in enumerate(gunler) if abs((d - c).days) <= 3]
        if len(ix) < 7:
            continue
        z = hareket.sapma({k: v[:, ix] for k, v in ham.items()}, [gunler[i] for i in ix], lead, kayma)
        if not np.isfinite(list(z.values())).all():                # eksik alan sinyal kaybı sayılmaz
            continue
        out.append({"c": c, "lead": lead, "p": hareket.puanla(z, lead), "z": [z[k] for k in K]})
    return out


toplam = aile.toplam


def ec46_pencereler(haftalar: list[dict], run: date) -> list[dict]:
    """EC46'nın takvim haftaları aynı biçimde; karşılığı olmayan dört işaret None. Yalnız EC46'nın gördüğü dönem de sessizce izlenebilsin."""
    out = []
    for w in haftalar:
        c = g(w["start"]) + timedelta(3)
        lead, z = (c - run).days, {k: (w.get("z") or {}).get(hareket.EC.get(k)) for k in K}
        if YAKIN <= lead <= 32 and all(z[k] is not None for k in hareket.EC):
            out.append({"c": c, "lead": lead, "p": hareket.puanla({k: -9.0 if v is None else v for k, v in z.items()}, lead), "z": list(z.values())})
    return out


def adaylar(P: list[dict]) -> list[dict]:
    """Puanı yeten, birbiriyle 4 ve daha çok günü örtüşmeyen pencereler; en güçlüsünden başlanır, eşitlikte sapması büyük olan."""
    out = []
    for w in sorted((w for w in P if toplam(w) >= ESIK), key=lambda w: (-toplam(w), -sum(x or 0 for x in w["z"]), w["lead"])):
        if all(abs((w["c"] - x["c"]).days) > 3 for x in out):
            out.append(w)
    return sorted(out, key=lambda w: w["c"])


_iliski = aile.iliski


def _uyar(o: dict, w: dict) -> float | None:
    """Pencere bu sistemin devamı olabilir mi: ortası ve deseni yakınsa ilişki, değilse None."""
    if abs((w["c"] - g(o["orta"])).days) <= KAYMA and abs((w["c"] - g(o["ilk"])).days) <= TOPLAM and (r := _iliski(o["z"], w["z"])) >= BENZER:
        return r
    return None


_yuvarla = lambda z: [None if x is None else round(x, 1) for x in z]


def _yaz(o: dict, run: date, w: dict) -> None:
    """Gerçek eşleşme: kayıt pencerenin tarihini, desenini ve puanını alır."""
    o.pop("devir", None)
    o |= {"orta": str(w["c"]), "z": _yuvarla(w["z"]), "p": {k: v for k, v in w["p"].items() if v}, "kacan": 0}
    o["iz"].append([str(run), toplam(w), str(w["c"])])


def guncelle(kayit: dict | None, run: date, P: list[dict], sahip: str = ANA, baska: dict[str, list[dict]] | None = None) -> dict:
    """Kaydı bir kaynağın yeni koşusuyla ilerletir. Daha önce işlenmiş ya da ondan eski koşu hiçbir şeyi değiştirmez.

    Yalnız o kaynağın sahibi olduğu sistemler ilerler. baska: {kaynak: pencereler}; kaybolan sistemi başkası hâlâ görüyorsa kayıt kapanmaz, sahibi değişir."""
    S = {"kosu": None, "sira": 0, "olay": []} | (kayit or {})
    once = S["kosu"] if sahip == ANA else (S.get("kosular") or {}).get(sahip)
    if once and run <= g(once):
        return S
    tum = [dict(o, **dict(zip(("iz", "kars"), uyari.izler(o)))) for o in S["olay"]]          # eski biçimli kayıt burada ayrılır
    olay = [o for o in tum if o.get("sahip", ANA) == sahip]
    for o in olay:
        if o["durum"] == "açık" and (g(o["orta"]) - run).days < YAKIN:
            o["durum"], o["bitti"] = "yaklaştı", str(run)
    A, acik = adaylar(P), [o for o in olay if o["durum"] == "açık"]
    es = []
    for i, o in enumerate(acik):
        for j, w in enumerate(A):
            if (r := _uyar(o, w)) is not None:
                es.append((r, -abs((w["c"] - g(o["orta"])).days), i, j))
    ei, ej = {}, set()
    for _, _, i, j in sorted(es, reverse=True):
        if i not in ei and j not in ej:
            ei[i] = j
            ej.add(j)
    for i, o in enumerate(acik):
        if i in ei:
            _yaz(o, run, A[ei[i]])
        else:                                                      # kaybolduysa yerindeki pencerenin puanı ayrı yazılır: gizlenmez, ama kaydın eşleşmesi de sayılmaz
            w = min(P, key=lambda w: abs((w["c"] - g(o["orta"])).days), default=None)
            if w is None or abs((w["c"] - g(o["orta"])).days) > 1:
                continue                                           # o günler bu koşuda yok: ne destek ne kayıp
            o["kars"].append([str(run), toplam(w), o["orta"]])
            o["kacan"] += 1
            if o["kacan"] >= KACAN and (y := next(((a, x) for a, Q in (baska or {}).items() for x in adaylar(Q) if _uyar(o, x) is not None), None)):
                o |= {"sahip": y[0], "kacan": 0, "devir": True}    # sahibi kaybetti ama başkası görüyor: aynı kayıt onunla sürer; o kaynakla eşleşene kadar eşleşme belirsizdir
            elif o["kacan"] >= KACAN:
                o["durum"], o["bitti"] = "kapandı", str(run)
                yakin = [w for w in A if abs((w["c"] - g(o["orta"])).days) <= KAYMA]
                o["neden"] = ("puan" if not yakin else "tarih" if any(_iliski(o["z"], w["z"]) >= BENZER for w in yakin) else "desen")
    n = S["sira"]
    for j, w in enumerate(A):
        if j in ej or any(o["durum"] == "açık" and o.get("sahip", ANA) != sahip and _uyar(o, w) is not None for o in tum):
            continue                                               # başka kaynağın kaydındaki aynı sistem ikinci kez açılmaz; orada destek olarak görünür
        eski = [o for o in tum if o["durum"] == "kapandı" and (run - g(o["bitti"])).days <= GERI]
        geri = max((o for o in eski if _uyar(o, w) is not None), key=lambda o: o["bitti"], default=None)
        if geri:
            geri |= {"durum": "açık", "sahip": sahip, "geri": str(run)}
            for k in ("bitti", "neden", "kar", "kar_ilk", "kar_gun", "ortak"):
                geri.pop(k, None)
            _yaz(geri, run, w)
            continue
        n += 1
        o = {"id": n, "durum": "açık", "ilk": str(w["c"]), "orta": str(w["c"]), "z": _yuvarla(w["z"]),
             "p": {k: v for k, v in w["p"].items() if v}, "iz": [[str(run), toplam(w), str(w["c"])]], "kars": [], "kacan": 0, "sahip": sahip}
        # tarihi çok kaydığı için kapanan sistemin devamı: kayıt ayrıdır ama haberi ikinci kez verilmez
        if x := next((x for x in tum if (x.get("neden") == "tarih" and (run - g(x["bitti"])).days <= GERI or x["durum"] == "açık" and x["kacan"])
                      and abs((w["c"] - g(x["orta"])).days) <= KAYMA + TOPLAM and _iliski(x["z"], w["z"]) >= BENZER), None):
            o |= {"onceki": x["id"]} | ({"haber": x["haber"]} if x.get("haber") else {})
        tum.append(o)
    tum = [o for o in tum if o["durum"] == "açık" or (run - g(o["bitti"])).days <= SAKLA]
    return S | {"sira": n, "olay": tum} | ({"kosu": str(run)} if sahip == ANA else {"kosular": (S.get("kosular") or {}) | {sahip: str(run)}})


def ilerlet(S: dict | None, kosular: list[tuple[date, list[dict]]], baska: dict, bugun: date, mjo: dict | None = None, haftalar: list[dict] = ()) -> dict:
    """Bir raporun bütün işi: GEFS koşuları (eskiden yeniye), öteki kaynakların tek koşusu, sonra her sistemin durumu."""
    P = {k: (g(v["kosu"]), v["P"] if "P" in v else ec46_pencereler(v["hafta"], g(v["kosu"]))) for k, v in baska.items() if v.get("kosu") and not aile.yas_hali(v["kosu"], bugun)}
    for i, (r, x) in enumerate(kosular):
        S = guncelle(S, r, x, baska={k: v for k, (_, v) in P.items()} if i == len(kosular) - 1 else None)
    for k, (r, x) in P.items():
        S = guncelle(S, r, x, k, {ANA: kosular[-1][1]} | {j: v for j, (_, v) in P.items() if j != k})
    return degerlendir(S, {ANA: {"kosu": str(kosular[-1][0]), "P": kosular[-1][1]}} | baska, bugun, mjo, haftalar)


def degerlendir(S: dict, kaynak: dict, bugun: date, mjo: dict | None = None, haftalar: list[dict] = ()) -> dict:
    """Açık sistemlere her ailenin bugünkü görüşünü ve durumunu yazar; değişen durum geçmişe eklenir.

    kaynak: {"gefs35" | "ifs_ens" | "gem": {"kosu": gün, "P": pencereler} ya da {"neden": metin}, "ec46": {"kosu": gün, "hafta": [...]} ya da {"neden": metin}}
    haftalar: hareket raporunun takvim haftaları; her sistemin ortası tam bir haftaya düşer ve haber eşiği o haftada aranır."""
    for o in S["olay"]:
        o.setdefault("sahip", ANA)
        if o["durum"] == "açık":
            x, T = {"orta": g(o["orta"]), "p": o["p"], "z": o["z"]}, []
            for k, v in kaynak.items():
                if "neden" in v:
                    T.append({"kaynak": k, "aile": aile.KOKEN[k][0], "baslangic": None, "oy": "eksik", "neden": v["neden"]})
                else:
                    T.append(aile.tutum_ec46(x, v["hafta"], v["kosu"], bugun) if k == "ec46" else aile.tutum(x, v["P"], v["kosu"], bugun, k))
            o["aileler"] = aile.birlestir(T)
            if haftalar:
                w = next((w for w in haftalar if w["start"] <= o["orta"] <= w["end"]), None)
                o["hafta"] = {"duzey": w["duzey"], "kar": uyari.kar_payi({i["k"]: i["g"] for i in w["isaret"]})} if w else {"duzey": "izlemede", "kar": 0}
            if mjo:
                o["mjo"] = (mjo.get("gun") or {}).get(o["orta"])
        k = uyari.karar(o, bugun)
        if len(k["destek"]) >= 2 and not k["karsi"] and o["durum"] == "açık":
            o.setdefault("onay", str(bugun))                       # ilk bağımsız doğrulama
        L = o.setdefault("haller", [])
        if not L or L[-1][1] != k["hal"]:
            L.append([str(bugun), k["hal"]])
        if o["durum"] == "açık":
            oy = "".join(aile.OY[o["aileler"][a]["oy"]] if a in o["aileler"] else " " for a in aile.AD)
            O = o.setdefault("oylar", [])                          # her raporda [gün, NCEP ECMWF ECCC oyları]
            O[:] = [x for x in O if x[0] != str(bugun)] + [[str(bugun), oy]]
    return S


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
    """Son değişim ve ilk kayda göre durum birlikte söylenir; aradaki düşüş ve eşleşmeyen koşu gizlenmez."""
    iz, kars = uyari.izler(o)
    p = [x[1] for x in iz]
    if uyari.eslesme(o)["durum"] != "güncel":
        return f"Son koşuda ayrı eşleşme yok; aynı tarihlerin puanı {kars[-1][1]}, son eşleşmede {p[-1]} idi. Yönü belirsiz." if kars else "Son koşuda ayrı eşleşme yok. Yönü belirsiz."
    not_ = f" {_tarih(kars[-1][0])} koşusunda ayrı eşleşme yoktu, aynı tarihlerin puanı {kars[-1][1]} idi." if kars and (g(iz[-1][0]) - g(kars[-1][0])).days <= 7 else ""
    return _degisim(p) + not_


def _degisim(p: list[int], ne: str = "Son koşuda") -> str:
    if len(p) < 2:
        return "Yeni göründü."
    son, ilk = p[-1] - p[-2], p[-1] - p[0]
    a = f"{ne} puanı {p[-2]}'{_den(p[-2])} {p[-1]}'{_e(p[-1])} {'çıktı' if son > 0 else 'indi'}" if son else f"{ne} puanı {p[-1]}'{_de(p[-1])} kaldı"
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


KOSU = {ANA: "", "ifs_ens": "ECMWF ", "ec46": "EC46 ", "gem": "GEM "}
KAPANIS = {"puan": "Kapandı: iki koşuda da puanı 4'ün altında kaldı (en son {}).",
           "desen": "Kapandı: o günlerde hâlâ hareket var (puan {}) ama işaretleri başka; ayrı kayıtla izleniyor.",
           "tarih": "Kapandı: ilk söylediğim tarihten 5 günden çok uzaklaştı (puan {}); ayrı kayıtla izleniyor."}
ASAMA = ((14, "yakın takip"), (21, "izleme"), (99, "tarama"))


def belge(S: dict, ec: list[dict], bugun: date, mjo: dict | None = None) -> dict:
    """{kosu, acik: [...], biten: [...], ozet}. acik: önce yakın aşama, sonra puan."""
    acik, biten = [], []
    for o in S["olay"]:
        k = uyari.karar(o, bugun)
        c, (iz, kars) = g(o["orta"]), uyari.izler(o)
        kay = (c - g(o["ilk"])).days
        x = {"id": o["id"], "ad": _ad(o["orta"]), "start": str(c - timedelta(3)), "end": str(c + timedelta(3)), "puan": iz[-1][1], "iz": [i[:2] for i in iz][-8:], "kars": [i[:2] for i in kars][-8:], "hal": k["hal"], "eslesme": k["eslesme"], "haller": o.get("haller", [])[-6:], "onceki": o.get("onceki"),
             "ilk": f"İlk işaret {_tarih(iz[0][0])} {KOSU[o.get('sahip', ANA) if len(iz) < 2 else ANA]}koşusunda, dönemin ilk gününe {(g(o['ilk']) - g(iz[0][0])).days - 3} gün kala" + (f"; o zaman {_ad(o['ilk'])} görünüyordu." if kay else ".")
             + (f" Uygulama bunu {_tarih(o['gor'])} günü eski koşulardan tamamladı." if o.get("gor") and (g(o["gor"]) - g(iz[0][0])).days > 2 else ""),
             "kayma": f"{abs(kay)} gün {'gecikti' if kay > 0 else 'öne geldi'}" if kay else ""}
        if o["durum"] == "açık" and c > bugun:
            lead = (c - bugun).days
            x |= {"asama": next(a for n, a in ASAMA if lead <= n), "gidis": _gidis(o), "isaret": [hareket.AD[k][0] for k in sorted(o["p"], key=lambda k: -o["p"][k])],
                  "avrupa": _avrupa(o, ec, lead), "risk": _risk(o["p"]), "sirada": _sirada(c, bugun), "mjo": mjo_uyari.kisa(mjo, c), "zayif": k["hal"] in (uyari.ZAYIF, uyari.AYRI),
                  "destek": uyari.destek_metni(k, uyari.guncel(o.get("aileler"), bugun)),
                  "onay": f"İlk bağımsız doğrulama {_tarih(o['onay'])}, dönemin ilk gününe {(c - g(o['onay'])).days - 3} gün kala." if o.get("onay") else "Henüz bağımsız doğrulama yok.",
                  "haber": f"{_tarih(o['haber'])} günü verildi." if o.get("haber") else "Koşullar tamam." if k["haber"] else f"Verilmedi: {k['neden']}."}
            acik.append(x)
        else:
            x["son"] = {"kapandı": KAPANIS.get(o.get("neden"), "Kapandı.").format((kars or iz)[-1][1]) + (f" {_degisim([i[1] for i in iz], 'Son eşleşmede')}" if len(iz) > 2 else ""), "yaklaştı": "Yaklaştı: artık 15 günlük tahminin içinde."}.get(o["durum"], "Dönemi geçti.")
            if "kar" in o:
                x["son"] += " O dönemde İstanbul'da " + ("kar yağdı." if o["kar"] else "kar yağmadı.") + ("" if o["kar"] == o["kar_ilk"] else " İlk söylediğim aralıkta ise " + ("yağdı." if o["kar_ilk"] else "yağmadı."))
                if o.get("ortak"):
                    x["son"] += f" Bu kar {o['ortak']} dönemine de düşüyor; tek kar sayılır."
            biten.append(x | {"_": o.get("bitti", S["kosu"])})
    sira = {a: i for i, (_, a) in enumerate(ASAMA)}
    acik.sort(key=lambda x: (sira[x["asama"]], x["eslesme"]["durum"] != "güncel", x["zayif"], -x["puan"]))
    biten.sort(key=lambda x: (x.pop("_"), x["id"]), reverse=True)
    one = [x for x in acik if x["asama"] != "tarama" and not x["zayif"] and x["eslesme"]["durum"] == "güncel"]
    if one:
        b, t = f"İzlediğim dönem: {one[0]['ad']}", one[0]["gidis"]
    elif acik:
        b, t = "İzlemeye değer belirgin bir dönem yok", "Aşağıdakiler zayıflıyor, son koşuda eşleşmedi ya da çok uzakta; yalnız kaydını tutuyorum."
    else:
        b, t = "İzlemeye değer belirgin bir dönem yok", "Önümüzdeki haftalarda hiçbir dönemin puanı 4'ü bulmuyor."
    return {"kosu": S["kosu"], "acik": acik, "biten": biten[:6], "ozet": {"b": b, "t": t}}
