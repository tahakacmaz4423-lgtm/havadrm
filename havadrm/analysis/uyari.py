"""Erken sistem kararı: ekran, rapor ve telefon haberi aynı işlevin (`karar`) sonucunu okur.

Bir sistemin durumu iki ayrı sorudan çıkar: aynı model onu koşudan koşuya görmeyi sürdürüyor mu (süreklilik) ve başka aileler de görüyor mu (destek).
Haber için ikisi birden gerekir. Hareketlilik kar demek değildir; kar beklentisi ayrı satırdır ve haberi tek başına başlatmaz.

Haber koşulları, hepsi birden:
  1. en az iki güncel aile aynı dönemi (±3 gün), aynı bölgeyi ve aynı düzeni destekliyor (`aile.tutum`), hiçbiri karşı değil;
  2. dönemin düştüğü takvim haftası "hareketli" düzeyinde ve kar yağdıran düzenlerin payı en az 3 (önceki eşikler, değişmedi; eşikler takvim
     haftasıyla ölçüldüğü için kayan pencerenin en yüksek puanı onların yerine geçmez);
  3. sistem son koşuda ayrı bir pencereyle eşleşti, daha önceki, ayrı bir koşuda da izleme eşiğindeydi ve zayıflamıyor;
  4. bu sistem ya da 5 günden yakın bir dönem için daha önce haber verilmedi, kullanıcı dönemi susturmadı.
Eksik, eski ya da başlangıcı bilinmeyen kaynak ne destek ne karşı oydur.

Eğilim ve süreklilik yalnız gerçek eşleşmelerden (`iz`) okunur. Kaydın eşleşmediği koşuda aynı tarihlerin aldığı puan (`kars`) ayrı tutulur: o puan başka bir
kaydın penceresine ait olabilir, sistem kaymış olabilir. Eşleşme yoksa yön söylenmez, haber verilmez; nedeni `eslesme` alanında ve kararın nedeninde yazar.
"""
from __future__ import annotations

from datetime import date, timedelta

from . import aile, hareket
from .commentary import _aralik, _tarih

ILK, IZLEME, TEKRAR, DESTEK, GUCLU, ZAYIF, AYRI, SON = ("İlk işaret", "İzlemede", "Tekrarlanan sinyal", "Bağımsız modellerle destekleniyor", "Güçleniyor", "Zayıflıyor",
                                                        "Modeller ayrışıyor", "Sona erdi")
HALLER = (ILK, IZLEME, TEKRAR, DESTEK, GUCLU, ZAYIF, AYRI, SON)
ONEM = {SON: 0, ILK: 1, IZLEME: 2, ZAYIF: 2, AYRI: 3, TEKRAR: 4, GUCLU: 5, DESTEK: 6}      # hangi hafta öne çıkar
TEKRAR_GUN = 3                     # gün: art arda günlük koşular birbirine çok benzer; süreklilik en az bu kadar arayla görülmeli
EN_AZ = 2                          # haber için gereken güncel ve bağımsız aile sayısı
AYNI_DONEM = 5                     # gün: haberi verilmiş dönemin ortasına bu kadar yakın kayıt aynı dönem sayılır (takipteki toplam kayma sınırı)
KAR_PAYI = 3                       # kar yağdıran düzenlerden gelen en az puan
g = date.fromisoformat


kar_payi = lambda p: sum(v for k, v in p.items() if hareket.tablo()["isaret"][k]["kar"] >= 1.5)


def egilim(iz: list[list]) -> str | None:
    """Son haftadaki puan değişimi: hareket raporundaki kuralın aynısı. iz: [[koşu, puan, orta], …] eskiden yeniye"""
    son = [x for x in iz if (g(iz[-1][0]) - g(x[0])).days <= 7]
    y = hareket._yon([x[1] for x in son])
    return {"güçleniyor": GUCLU, "zayıflıyor": ZAYIF}.get(y)


def izler(o: dict) -> tuple[list[list], list[list]]:
    """(gerçek eşleşmeler, eşleşmeyen koşularda aynı tarihlerin puanı); ikisi de [[koşu, puan, orta], …]. İlk ayrı bir eşleşmedir, hiç silinmez.

    7A.2'den önceki kayıtta ikisi tek dizideydi: son `kacan` satırın eşleşme olmadığı bilinir. Daha eskideki kayıpların yeri o kayıttan çıkarılamaz, oldukları gibi kalır."""
    iz = list(o["iz"])
    if "kars" in o:
        return iz, list(o["kars"])
    n = min(o.get("kacan", 0), len(iz) - 1)
    return iz[:len(iz) - n], iz[len(iz) - n:]


def eslesme(o: dict) -> dict:
    """Kaydın son koşuda ayrı bir pencereyle eşleşip eşleşmediği: {durum: "güncel" | "belirsiz", neden}. Durum adlarından ayrıdır ve fiziksel zayıflama demek değildir."""
    if not (o.get("kacan") or o.get("devir")):
        return {"durum": "güncel", "neden": ""}
    iz, kars = izler(o)
    s, k = iz[-1], kars[-1] if kars else None
    return {"durum": "belirsiz", "neden": "son koşuda ayrı eşleşme yok" + (f" (son eşleşme {_tarih(s[0])} koşusu, puan {s[1]}; aynı tarihlerin şimdiki puanı {k[1]})" if k else "") + ", sistemin yönü belirsiz"}


def guncel(A: dict | None, bugun: date) -> dict[str, dict]:
    """Kayıttaki görüşler bugüne göre yeniden yaşlandırılır: dün güncel olan destek, koşusu eskidiyse artık sayılmaz."""
    return {a: t if t["oy"] == "eksik" or not (n := aile.yas_hali(t.get("baslangic"), bugun)) else t | {"oy": "eksik", "neden": n} for a, t in (A or {}).items()}


def karar(o: dict, bugun: date) -> dict:
    """o: {orta, p, iz, kacan, durum, aileler: {aile: tutum}} → {hal, haller, haber: bool, neden, destek, karsi, eksik, lead, eslesme}"""
    A = guncel(o.get("aileler"), bugun)
    destek = [a for a, t in A.items() if t["oy"] == "destek"]
    karsi = [a for a, t in A.items() if t["oy"] == "karşı"]
    eksik = [a for a, t in A.items() if t["oy"] == "eksik"]
    (iz, _), c, e = izler(o), g(o["orta"]), eslesme(o)
    lead, puan = (c - bugun).days, iz[-1][1]
    gor = [g(x[0]) for x in iz if x[1] >= aile.ESIK]
    tekrar = len(set(gor)) > 1 and puan >= aile.ESIK
    y = egilim(iz) if e["durum"] == "güncel" else None              # eşleşmeyen koşunun yönü bilinmez
    zayif = e["durum"] == "güncel" and (puan < aile.ESIK or y == ZAYIF)
    if o.get("durum") == "kapandı" or c + timedelta(3) < bugun:
        haller = [SON]
    elif o.get("durum") == "yaklaştı" and o.get("haller"):          # 15 günlük tahmine devredildi: son durumu dönem geçene kadar korunur
        haller = [o["haller"][-1][1]]
    else:
        haller = [h for h, var in (
            (AYRI, bool(destek and karsi)), (ZAYIF, zayif), (DESTEK, len(destek) >= EN_AZ and not karsi), (GUCLU, y == GUCLU and not zayif),
            (TEKRAR, tekrar and (gor[-1] - gor[0]).days >= TEKRAR_GUN), (IZLEME, len({x[0] for x in iz}) > 1), (ILK, True)) if var]
    h = o.get("hafta") or {"duzey": hareket.duzey(o["p"], (c - g(iz[-1][0])).days), "kar": kar_payi(o["p"])}
    neden = ("sona erdi" if haller[0] == SON else
             "15 günlük tahmine devredildi" if o.get("durum") == "yaklaştı" else
             e["neden"] if e["durum"] != "güncel" else
             "modeller ayrışıyor: " + _kim(karsi) + " aynı düzeni görmüyor" if AYRI in haller else
             "sinyal zayıflıyor" if ZAYIF in haller else
             (f"yalnız {_kim(destek)} destekliyor" if len(destek) == 1 else "güncel destek yok") + "".join(f"; {aile.KISA[a]}: {A[a]['neden']}" for a in A if a not in destek) if len(destek) < EN_AZ else
             "ilk kez görülüyor, ayrı bir koşuda tekrarlanması bekleniyor" if not tekrar else
             "hareket puanı haber eşiğinin altında" if h["duzey"] != "hareketli" else
             "kar yağdıran düzenler zayıf" if h["kar"] < KAR_PAYI else "")
    return {"hal": haller[0], "haller": haller, "haber": not neden, "neden": neden, "destek": destek, "karsi": karsi, "eksik": eksik, "lead": lead, "eslesme": e}


_kim = lambda L: hareket._say([aile.KISA[a] for a in L]) if L else ""


def destek_metni(k: dict, A: dict) -> str:
    """Kartta ve hafta ayrıntısında: kim görüyor, kim görmüyor, kimin verisi eksik."""
    kos = lambda a: f"{aile.KISA[a]}" + (f" ({_tarih(A[a]['baslangic'])} koşusu)" if A[a].get("baslangic") else "")
    kararsiz = [a for a, t in A.items() if t["oy"] == "kararsız"]
    out = []
    if len(k["destek"]) >= 2:
        out.append(f"{hareket._say([kos(a) for a in k['destek']])} aynı dönemi ve düzeni gösteriyor.")
    elif k["destek"]:
        out.append(f"Yalnız {kos(k['destek'][0])} gösteriyor.")
    if k["karsi"]:
        out.append(f"{hareket._say([kos(a) for a in k['karsi']])} aynı düzeni görmüyor.")
    if kararsiz:
        out.append(f"{hareket._say([kos(a) for a in kararsiz])} kararsız.")
    if n := k["eslesme"]["neden"]:
        out.append(f"{n[0].upper()}{n[1:]}.")
    out += [f"{aile.KISA[a]} sayılmadı: {A[a]['neden']}." for a in k["eksik"]]
    return " ".join(out)


# --- haber ------------------------------------------------------------------------------------------

def sessizde(o: dict, sessiz: list[dict]) -> bool:
    """Uygulamadaki `susar` ile aynı kural: aynı sistem ya da dönemin en az 4 günü."""
    a, b = g(o["orta"]) - timedelta(3), g(o["orta"]) + timedelta(3)
    return any((min(b, g(x["e"])) - max(a, g(x["s"]))).days + 1 >= 4 or x.get("id") is not None and x["id"] in (o.get("id"), o.get("onceki")) and abs((g(x["s"]) - a).days) <= 14 for x in sessiz)


def metin(o: dict, k: dict) -> str:
    c = g(o["orta"])
    ad = _aralik(str(c - timedelta(3)), str(c + timedelta(3)))
    ne = hareket._say([hareket.AD[x][0] for x in sorted(o["p"], key=lambda x: -o["p"][x]) if o["p"][x]][:3])
    return f"Uzakta hareket var: {ad}. {ne}. {_kim(k['destek'])} aynı dönemi gösteriyor. Kar beklentisi ayrı: henüz belli değil." + {"−": " MJO ise aleyhte."}.get(o.get("mjo"), "")


def haber(S: dict | None, bugun: date, sessiz: list[dict] = ()) -> str | None:
    """Sistem kaydından en çok bir haber. Haber verilen sistem kayda işlenir, bir daha verilmez.

    Uzun süren tek bir soğuk dönem birkaç ayrı kayda bölünebilir; haberi verilmiş dönemin yakınındaki kayıt ikinci haber sayılmaz."""
    verilen = [g(o["haber_orta"]) for o in (S or {}).get("olay", []) if o.get("haber_orta")] + [g(o["orta"]) for o in (S or {}).get("olay", []) if o.get("haber")]
    L = [(o, k) for o in (S or {}).get("olay", []) if not o.get("haber") and all(abs((g(o["orta"]) - c).days) > AYNI_DONEM for c in verilen) and (k := karar(o, bugun))["haber"] and not sessizde(o, sessiz)]
    if not L:
        return None
    o, k = min(L, key=lambda x: (-x[0]["iz"][-1][1], x[1]["lead"]))
    o["haber"], o["haber_orta"] = str(bugun), o["orta"]
    return metin(o, k)


def hafta_olayi(w: dict, h: dict, bugun: date, gecmis: list[dict] = ()) -> dict:
    """Sistem kaydı yokken hareket raporunun haftası aynı karara bu biçimde girer. h: hareket belgesi {kosu, ec_kosu}; EC46'nın başlangıcı yazmıyorsa sayılmaz."""
    c = g(w["start"]) + timedelta(3)
    iz = [[r, p, str(c)] for r, p in w.get("iz") or []]
    var = {x[0] for x in iz}
    iz += [[x["kosu"], x["hareket"][w["start"]][0], str(c)] for x in gecmis if x.get("kosu") and x["kosu"] < h.get("kosu", "") and x["kosu"] not in var and w["start"] in (x.get("hareket") or {})]
    ad = {v[0]: k for k, v in hareket.AD.items()}
    kod = lambda i: i.get("k") or ad[i["ad"]]
    p = {kod(i): i["g"] for i in w["isaret"]}
    A = {}
    for a, kosu, t in ((aile.NCEP, h.get("kosu"), {"oy": "destek" if sum(p.values()) >= aile.ESIK else "kararsız", "neden": ""}),
                       (aile.ECMWF, h.get("ec_kosu"), aile.isaret_tutumu({kod(i): i.get("ec") for i in w["isaret"]}))):
        n = aile.yas_hali(kosu, bugun)
        A[a] = {"aile": a, "kaynak": "gefs35" if a == aile.NCEP else "ec46", "baslangic": kosu} | (t if t["oy"] == "eksik" or not n else {"oy": "eksik", "neden": n})
    if h.get("kosu") and h["kosu"] not in var:
        iz.append([h["kosu"], sum(p.values()), str(c)])
    return {"orta": str(c), "p": p, "iz": sorted({x[0]: x for x in iz}.values()) or [[str(date.min), 0, str(c)]], "durum": "açık", "aileler": A, "hafta": {"duzey": w["duzey"], "kar": kar_payi(p)}, "mjo": w.get("mjo"),
            "haber": next((x["date"] for x in gecmis if len((x.get("hareket") or {}).get(w["start"], [])) > 1 and x["hareket"][w["start"]][1]), None)}


# --- 15 günlük kar haberinde aileler --------------------------------------------------------------------

def kar_destegi(h: dict, gun: str) -> tuple[list[str], list[str]]:
    """(destekleyen aileler, verisi eksik/eski aileler): modellerin kendi kar payı o günün çevresinde (±1 gün) normalin 1,3 katını geçiyor mu.

    h: history belgesi (mod: {model: {gün: pay}}, kosu_an: {model: başlangıç}). Olasılık hesabına dokunmaz; yalnız haberin tek modele dayanıp dayanmadığına bakar."""
    d, n = g(gun), (h.get("base") or {}).get(gun)
    destek, eksik = set(), set()
    for m, P in (h.get("mod") or {}).items():
        a = aile.KOKEN[aile.MODEL[m]][0] if m in aile.MODEL else None
        if a is None:
            continue
        v = [P[k] for i in (-1, 0, 1) if (k := str(d + timedelta(i))) in P and P[k] is not None]
        if not v or aile.yas_hali((h.get("kosu_an") or {}).get(m), g(h["date"])):
            eksik.add(a)
        elif n is not None and max(v) >= 1.3 * n:
            destek.add(a)
    return sorted(destek), sorted(eksik - destek)


# --- ekran: haftalar sistemin kararını okur ---------------------------------------------------------------

def sistem(S: dict | None, start: str, bugun: date) -> dict | None:
    """Haftanın en az 4 gününü paylaşan açık sistemlerden kararı en önde olanı; son koşuda eşleşen kayıt eşleşmeyenden önce gelir."""
    c = g(start) + timedelta(3)
    L = [(o, karar(o, bugun)) for o in (S or {}).get("olay", []) if o["durum"] != "kapandı" and abs((g(o["orta"]) - c).days) <= aile.KAYMA]
    x = max(L, key=lambda x: (x[1]["eslesme"]["durum"] == "güncel", ONEM[x[1]["hal"]], -abs((g(x[0]["orta"]) - c).days)), default=None)
    return None if x is None else x[1] | {"id": x[0].get("id"), "metin": destek_metni(x[1], guncel(x[0].get("aileler"), bugun))}


def uygula(snow: dict, S: dict | None, bugun: date) -> None:
    """Hareket haftaları, erken takip ve üst başlık, sistem kaydının kararıyla aynı sözü söyler."""
    H = (snow.get("hareket") or {}).get("haftalar") or []
    for w in H:
        w["karar"] = sistem(S, w["start"], bugun)
    if snow.get("hareket"):
        eski = snow["hareket"].get("ozet")
        snow["hareket"]["ozet"] = hareket.ozet(H)
        hareket.basliga(snow.get("karar"), snow["hareket"], eski)
    from . import erken                                            # erken bu modülü kullanır
    erken.duzeyle(snow.get("erken"), H, (snow.get("hareket") or {}).get("kosu"), bugun)
