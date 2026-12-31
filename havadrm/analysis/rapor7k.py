"""7K erken sistem takibi: ölçülmüş sayılardan Türkçe cümle kuran kurallar. Hesap `araclar/takip7k.py`dedir; burada dosya okunmaz, sayı üretilmez.

Kurallar
  Her iddia sayısını, yerini ve gününü taşır; dayanağı olmayan cümle kurulmaz. Olumsuz sonuç da açıkça yazılır.
  Pay, üyelerin payıdır. "Olağan" modelin aynı vadede, yılın aynı günlerinde geçmiş koşularda gösterdiği paydır.
  Aday metninde gerçekleşme sıklığı ya da tehlike çağrıştıran söz geçmez; `YASAK` bunu denetler. Geçmişte tutmayanlar yalnız "boşa çıkan işaret"tir.

    aday_yaz(a, gun, E, N)   aday sözlüğüne metin, izle, oynaklık, güzergâh ve geçmiş sözlerini ekler (yerinde)
    hukum(A, D, E)           ekranın ilk cümleleri: dönemde ne var, yöntem geçti mi
    donem_metin(G, era), donem_tablo(G)     15 Ocak–2 Şubat gibi ana dönemin bölge bölge dökümü
    yol_kosul(b, x, T), yol_metin(ad, Q), ayiran(T, olcu)     soğuğun beş yönü
    sinama(E, kaybolan), motor(m, gun, etkin)                 geçmiş sınama ve motor bölümleri
"""
from __future__ import annotations

import re

import numpy as np

from .fizik7g import LA, LO
from .rapor7j import aralik as ad_aralik, buyuk, gun, sayi, ve, yerde, yuzde
from .senaryo7j import yer
from .yol7k import IYI, ONCE

YASAK = re.compile(r"olasılı|uyarı(?!nca)|alarm", re.I)
AD = {"batiavrupa": "Batı Avrupa", "italya": "İtalya", "balkanlar": "Balkanlar", "turkiye": "Türkiye", "kafkasya": "Kafkasya"}
YERDE = {"batiavrupa": "Batı Avrupa'da", "italya": "İtalya'da", "balkanlar": "Balkanlar'da", "turkiye": "Türkiye'de", "kafkasya": "Kafkasya'da"}
ESLIK = {"oluk": "derin oluk", "siklon": "siklon gelişimi", "dusus48": "48 saatte ani sıcaklık düşüşü", "kuzey_t": "kuvvetli kuzeyli taşınım (türetilmiş rüzgârla)", "yagis_soguk": "yağış ile soğuğun çakışması", "s72": "en az 72 saatlik soğuk"}
TANE = ("", "'i", "'si", "'ü", "'ü", "'i", "'sı", "'si", "'i", "'u")
ON = {10: "'u", 20: "'si", 30: "'u", 40: "'ı", 50: "'si", 60: "'ı", 70: "'i", 80: "'i", 90: "'ı", 0: "'ü"}


def tanesi(n: int, hal: str = "") -> str:
    """13 → "13'ü"; hal "nde": "13'ünde" """
    ek = (TANE[n % 10] if n % 10 else ON[n % 100]) if n else "'ı"
    return f"{n}{ek}" + ({"ı": "nda", "i": "nde", "u": "nda", "ü": "nde"}[ek[-1]] if hal else "")


HAL = {"i": ("ı", "i", "yi", "ü", "ü", "i", "yı", "yi", "i", "u"), "e": ("a", "e", "ye", "e", "e", "e", "ya", "ye", "e", "a"), "den": ("dan", "den", "den", "ten", "ten", "ten", "dan", "den", "den", "dan")}
HAL_ON = {"i": (None, "u", "yi", "u", "ı", "yi", "ı", "i", "i", "ı"), "e": (None, "a", "ye", "a", "a", "ye", "a", "e", "e", "a"), "den": (None, "dan", "den", "dan", "tan", "den", "tan", "ten", "den", "dan")}


def ekli(t, hal: str) -> str:
    """Sayının sonuna okunuşuna uyan ek: ("%27,4", "i") → "%27,4'ü" (belirtme), (5, "e") → "5'e", (3, "den") → "3'ten"."""
    t = str(t)
    n = int(re.search(r"\d+$", t)[0])
    b, o_ = n % 10, n // 10 % 10
    return f"{t}'{HAL[hal][b] if b or n == 0 else HAL_ON[hal][o_] if o_ else {'i': 'ü', 'e': 'e', 'den': 'den'}[hal]}"


def dahi(t: str) -> str:
    """"30'u" → "30'u da", "13'ü" → "13'ü de": son ünlüye uyar."""
    return f"{t} {'da' if next(c for c in reversed(t) if c in 'aıoueiöü') in 'aıou' else 'de'}"


def gunler(L: list[str]) -> str:
    """["2026-12-28", "2026-12-27"] → "28 ve 27 Aralık"; ay değişirse ayrı yazılır."""
    return " ve ".join(f"{ve([str(int(g[8:10])) for g in q[:-1]] + [gun(q[-1])])}" for q in ([g for g in L if g[5:7] == a] for a in dict.fromkeys(g[5:7] for g in L)))


def yz(p: float, hal: str = "") -> str:
    return yuzde(100 * p, hal)


def ikili(p: float, q: float) -> tuple[str, str]:
    """Yan yana yazılacak iki pay: farkları bir puandan azsa ondalıkla."""
    f = (lambda x: f"%{sayi(100 * x, 1)}") if yz(p) == yz(q) or abs(p - q) < .01 else yz
    return f(p), f(q)


def der(x: float, n: int = 1) -> str:
    return f"{sayi(x, n, True)}"


def uclar(Z: dict[str, np.ndarray]) -> dict:
    """Bir günün alanları [25, 89] → haritadaki yorumla aynı kutuda (50° B – 60° D, 30–76° K) en soğuk 850 hPa ve en düşük 500 hPa sapması."""
    i, j = (LA >= 30) & (LA <= 76), (LO >= -50) & (LO <= 60)
    out = {}
    for ad, a in (("soguk", "t850n"), ("alcak", "z500n"), ("yuksek", "z500n")):
        x = np.asarray(Z[a], float)[np.ix_(i, j)] * (-1 if ad == "yuksek" else 1)
        p, q = np.unravel_index(int(np.nanargmin(x)), x.shape)
        la, lo = float(LA[i][p]), float(LO[j][q])
        out[ad] = {"la": la, "lo": lo, "ad": yer(la, lo), "deger": round(float(x[p, q]) * (-1 if ad == "yuksek" else 1), 1 if a == "t850n" else 0)}
    return out


def cevre(ad: str) -> str:
    return ad if ad.endswith("çevresi") else f"{ad} çevresi"


# --- aday ---------------------------------------------------------------------------------------------------------

def gidis(G: list[dict]) -> str:
    """Koşu sırasındaki üye sayılarının gidişi, olduğu gibi. Üye sayısı farklı koşularda da kesirle yazılır."""
    x, kac = [g["uye"] / g["toplam"] for g in G], lambda g: f"{g['uye']}/{g['toplam']}"
    if len(G) < 3:
        return ""
    if max(x) == min(x):
        return " Sayı koşudan koşuya değişmedi."
    bas = next(i for i, q in enumerate(x) if q)
    artan, azalan = all(q <= r for q, r in zip(x, x[1:])), all(q >= r for q, r in zip(x, x[1:]))
    if bas >= 2:
        return f" İlk {bas} koşuda hiç yoktu; sonra " + (f"{gun(G[-1]['kosu'])} koşusunda {G[-1]['uye']} üye gösterdi." if bas == len(x) - 1 else f"sırayla {ve([str(g['uye']) for g in G[bas:]])} üye gösterdi.")
    if artan or azalan:
        p = (x[0] + x[-1]) / 2
        buyuk_ = abs(x[-1] - x[0]) > 1.96 * np.sqrt(p * (1 - p) * (1 / G[0]["toplam"] + 1 / G[-1]["toplam"]))
        return f" Gösteren üye koşudan koşuya {'azalmadan' if artan else 'artmadan'} {ekli(G[0]['uye'], 'den')} {ekli(G[-1]['uye'], 'e')} {'çıktı' if artan else 'indi'}; " + ("fark tek koşu için büyük, ama tek başına işaret sayılmaz." if buyuk_ else "fark küçük, işaret sayılmaz.")
    i = len(x) - 1 - int(np.argmax(x[::-1]))
    son = G[i + 1:]
    if i == len(x) - 1 and max(x[:-1]) < x[-1]:
        return f" En yüksek sayı son koşuda ({gun(G[i]['kosu'])}, {kac(G[i])}); tek koşuluk artış henüz bir şey göstermez." if x[0] <= x[-1] / 2 else f" Koşular arasında {ekli(min(g['uye'] for g in G), 'den')} {ekli(max(g['uye'] for g in G), 'e')} kadar oynuyor, belirgin bir gidiş yok."
    if x[-1] <= x[i] / 2:
        return f" En yüksek sayı {gun(G[i]['kosu'])} koşusundaydı ({kac(G[i])}); " + (f"{gunler([g['kosu'] for g in son])} {'koşusunda' if len(son) == 1 else 'koşularında'} {ve([kac(g) for g in son])} oldu." if len(son) <= 3 else f"{gun(G[-1]['kosu'])} koşusunda {kac(G[-1])}.")
    return f" Koşular arasında {ekli(min(g['uye'] for g in G), 'den')} {ekli(max(g['uye'] for g in G), 'e')} kadar oynuyor, belirgin bir gidiş yok."


def degisim(a: dict) -> str:
    """Tek tek koşularda aynı hedef: "24 Aralık 9/31, …"; sonunda gidişin adı. Günü gören her koşu yazılır, paya girmeyen de."""
    G = [g for g in a["gecmis"] if g["uye"] is not None]
    yok, say = ([g for g in a["gecmis"] if g["durum"] == q] for q in ("yetişmiyor", "sayılmadı"))
    if not G:
        return ""
    t = "Aynı günler tek tek koşularda: " + ", ".join(f"{gun(g['kosu'])} {g['uye']}/{g['toplam']}" for g in G) + "." + gidis(G)
    if say:
        n = round(a["destek"]["toplam"] / G[0]["toplam"])
        t += (f" Bu {'koşu' if len(say) == 1 else f'{len(say)} koşu'}" if t.endswith(" oldu.") and t.count(gunler([g["kosu"] for g in say])) else f" {gunler([g['kosu'] for g in say])} {'koşusu' if len(say) == 1 else 'koşuları'},") + f" bu yakınlıkta olağan sıklık arşivde ölçülmediği için paya girmedi" + (f"; {yz(a['destek']['pay'])} bu yüzden {'ondan' if len(say) == 1 else 'onlardan'} önceki {n} koşuyu gösterir." if a["destek"]["pay"] is not None else ".")
    kis = [g for g in yok if g.get("son") and g["son"] >= a["hedef"]["ilk"]]
    tam = [g for g in yok if g not in kis]
    if len(kis) == 1:
        g, h = kis[0], a["hedef"]
        t += f" {gun(g['kosu'])} koşusu {gun(g['son'], 'de')} bitiyor; " + (f"{ad_aralik(h['ilk'], h['son'])} günlerinin hepsini görmediği için sayılmadı." if g["son"] < h["son"] else "son günlerde başlayan soğuğun süresini göremediği için sayılmadı.")
    elif kis:
        t += f" {gunler([g['kosu'] for g in kis])} koşuları bu günlerin hepsini görmediği için sayılmadı."
    if tam:
        t += f" {gunler([g['kosu'] for g in tam])} {'koşusu' if len(tam) == 1 else 'koşuları'} bu günlere yetişmiyor."
    return t


def gelisim(a: dict) -> list[str]:
    g = a.get("gelisim")
    if not g:
        return ["Bugün bu günlerde soğuğu gösteren üye payı olağanı aşmıyor; aday kayıtta duruyor, haritası yok."]
    h, n, r = g["hedef"], g["uye"], g["ayrilma"]
    s, z = g["bolge"]
    L = [f"{gun(a['hedef']['merkez'], 'de')} bu {n} üyenin ortalamasında {a['bolge_ad']} 850 hPa'da normalden {sayi(abs(s))} °C {'soğuk' if s < 0 else 'sıcak'}; 500 hPa yüksekliği normalden {sayi(abs(z), 0)} m {'alçak' if z < 0 else 'yüksek'}." + (
        f" En alçak yer {cevre(h['alcak']['ad'])} ({der(h['alcak']['deger'], 0)} m), en yüksek yer {cevre(h['yuksek']['ad'])} ({der(h['yuksek']['deger'], 0)} m)." if r is not None else "")]
    if n < 5:
        return L + ["Üye çok az: ortalamanın ayrıntısı rastlantı olabilir."]
    L.append("Bu üyelerin 500 hPa haritası aynı koşuların öbür üyelerinden hedef gününde bile ayrılmıyor: bu üyelere özgü bir oluşum görülmüyor." if r is None else
             "Bu üyeler aynı koşuların öbür üyelerinden 500 hPa'da yalnız hedef gününde ayrılıyor; önceki günlerde bu üyelere özgü bir oluşum görülmüyor." if r == 0 else
             f"Bu üyeler aynı koşuların öbür üyelerinden 500 hPa'da hedeften {r} gün önce ayrılmaya başlıyor{'; daha öncesinde bu üyelere özgü bir oluşum görülmüyor' if r < 10 else ''}.")
    return L


def eslik(a: dict) -> str:
    E = [(ESLIK[k], x) for k, x in a["eslik"].items() if k in ESLIK and x and x["toplam"] and x["olagan"] is not None]
    return f"Aynı beş günde {YERDE[a['bolge']]} bütün üyelerde: " + ", ".join(f"{ad} {x['uye']}/{x['toplam']}" + f" (olağanı {yz(x['olagan'])})" for ad, x in E) + "." if E else ""


def aday_yaz(a: dict, gun_: str, E: dict, N: dict) -> None:
    d, h, b = a["destek"], a["hedef"], a["bolge"]
    M = gelisim(a)
    if a.get("eski_merkez"):
        M.append(f"Bu aday önceki günlerde {gun(a['eski_merkez'], 'de')} izleniyordu; bugün oradaki tepe kalmadı, en yakın yüksek pay {gun(h['merkez'], 'de')}.")
    M += [degisim(a), eslik(a)]
    if any(g["uye"] and g["kosu"] < a.get("ilk_kosu", "") for g in a["gecmis"]):
        M.append(f"Daha eski koşularda da bu günleri soğuk gösteren üye vardı; aday olma ölçütleri ilk kez {gun(a['ilk_gorulme'])} sabahı birlikte sağlandı, kaydı o gün başladı." if a["ilk_gorulme"] > a.get("kayit_basi", "") else f"Daha eski koşularda da bu günleri soğuk gösteren üye vardı; aday kaydı {gun(a['ilk_gorulme'])} sabahı başladı.")
    for q in a.get("ortusen") or []:
        M.append(f"{ad_aralik(q['ilk'], q['son'])} adayıyla örtüşüyor: bu adayın {d['uye']} üyesinden {tanesi(q['ortak'])} onu da gösteriyor. İkisi ayrı iki soğuk sayılmaz.")
    q = {k: v for k, v in a["birlikte"].items() if v}
    if q and d["uye"]:
        M.append(f"Soğuğu gösteren {d['uye']} üyeden, en çok 3 gün arayla başka bölgede de soğuk başlayanlar: " + ", ".join(f"{AD[k]} {v}" for k, v in sorted(q.items(), key=lambda x: -x[1])) + ".")
    if a["haftada"] and a["haftada"][1]:
        k, n = a["haftada"]
        bas = f"Bu soğuk {n} üye" if n == d["uye"] else f"Haftası bütünüyle görülebilen {n} üye"
        M.append(f"{bas}den {tanesi(k, 'nde')} haftalık ortalamada kayboluyor." if k else f"{bas}nin hiçbirinde haftalık ortalamada kaybolmuyor.")
    if a["siddet"] and abs(N[b]) >= .3:
        M.append(f"Şiddet, her üyenin kendi en soğuk gününden alınır; harita ise bütün üyelerin aynı günkü ortalamasıdır, bu yüzden daha ılık görünür. Normal de aynı değil: şiddetinki ısınmayı izler, haritanınki 1991–2020'dir; bu, {YERDE[b]} haritayı yaklaşık {sayi(abs(N[b]))} °C daha {'ılık' if N[b] > 0 else 'soğuk'} gösterir.")
    x = a["ecmwf"]
    if x and x["toplam"]:
        a["kaynak_metin"] = f"GEFS üyelerinden. ECMWF kurumunun {x['toplam']} üyesinden {dahi(tanesi(x['uye']))} bu günlerde soğuk gösteriyor ({yz(x['uye'] / x['toplam'])}, olağanı {yz(x['olagan'])}); bu ölçü geçmişte sınanmadı, düzeyi değiştirmez." if x["uye"] else f"GEFS üyelerinden. ECMWF kurumunun {x['toplam']} üyesinin hiçbiri bu günlerde soğuk göstermiyor."
    else:
        a["kaynak_metin"] = "Yalnız GEFS üyelerinden; ECMWF'nin 15 günlük koşuları bu günleri bütünüyle görmüyor."
    a["metin"] = [t for t in M if t]
    p = a["oynaklik"]["p"]
    a["oynaklik"]["metin"] = (f"Sıradan model oynamasını aşıyor: sıradan günlerde bu kadar ya da daha büyük pay {yz(p)} sıklıkla görülür. Ama her gün beş bölgede çok sayıda güne bakılır; geçmiş koşuların {yuzde(E['aday_gecmisi']['gefsr']['aile']['en_az_bir'], 'inde')} en az bir aday bu sınırı aştı, çoğu tutmadı."
                              if a["oynaklik"]["anlamli"] else f"Sıradan model oynamasından ayrılmıyor: sıradan günlerde bu kadar ya da daha büyük pay {yz(p)} sıklıkla görülür.")
    g = a["gecmis_basari"]
    if g:
        f = g["fark"]
        g["metin"] = f"{g['vade']} gün önceden bu adaya benzeyen {g['benzer_isaret']} geçmiş adayın {tanesi(g['tuttu'])} tuttu ({yz(g['tuttu'] / g['benzer_isaret'])}); rastgele günlerde {sayi(g['sans'], 0)} beklenirdi ({yz(g['sans'] / g['benzer_isaret'])}). " + (
            "Fark rastlantıdan ayrılmıyor." if f[1] <= 0 <= f[2] else f"Fark {'küçük ama ' if f[0] < 8 else ''}rastlantıdan büyük: {sayi(f[0], 0)} puan ({sayi(f[1])}–{sayi(f[2])}).")
        if g["vade"] == "11–17" and a["vade"] >= 14 and f[1] > 0:
            g["metin"] += " " + yakin_uzak(E, a["vade"], a["durum"] == "var")
    if a["guzergah"]["metin"] and x:
        a["guzergah"]["metin"] += " İzlenenler GEFS ve ECMWF üyeleridir."
    a["guzergah"]["metin"] = a["guzergah"]["metin"] or (f"Güzergâh belirlenemedi: hedef günler 15. günden sonradır." if a["vade"] + 2 > 15 else "Güzergâh belirlenemedi.")
    a["izle"] = izle(a, gun_)


def yakin_uzak(E: dict, vade: int, ayrik: bool = True) -> str:
    """11–17 gün diliminin üstünlüğü esas olarak 11–13. günlerden gelir; daha uzak adaya kendi uzaklığının sayısı yazılır (iki arşiv birlikte)."""
    k, K = "14–15" if vade <= 15 else "16–17", E["kirilim"]
    x = K["uzaklik"][k]["bes"] if ayrik else K["uzaklik_zayif"][k]
    return f"Bu üstünlük esas olarak 11–13. günlerden gelir; {k} gün önceden iki arşivdeki {x['aday']} adayın {tanesi(x['tuttu'])} tuttu, rastgele günlerde {sayi(x['sans'], 0)} beklenirdi" + (": fark görülmüyor." if x["fark"][1] <= 0 else ": fark zayıf.")


def _kay(g: str, n: int) -> str:
    return str(np.datetime64(g, "D") + np.timedelta64(n, "D"))


def izle(a: dict, gun_: str) -> list[str]:
    d, h, L = a["destek"], a["hedef"], []
    if d["pay"] is not None:
        p, q = ikili(d["pay"], d["aralik"][1])
        L.append(f"Birleşik üye payı bugün {p}, sıradan oynamanın sınırı {q}. " + (f"{ekli(q, 'i')} aşmadıkça sıradan oynamadan ayrılmış sayılmaz." if not a["oynaklik"]["anlamli"] else f"{ekli(q, 'i')} aşmayı sonraki koşularda da sürdürmeli."))
    if a["gecmis"] and a["gecmis"][-1]["kosu"] == gun_ and a["gecmis"][-1]["durum"] == "yetişmiyor" and a["vade"] <= 33:
        son = int((np.datetime64(a["gecmis"][-1]["son"]) - np.datetime64(gun_)).astype(int))
        L.append(f"{gun(gun_)} koşusunun {son}. günden sonrası henüz elde değil. Gelince bu günlerin hepsini bir koşu daha görecek; destek orada da sürüyor mu?")
    g = _kay(h["son"], -15)
    if g > gun_:
        L.append(f"ECMWF'nin 15 günlük koşuları {ad_aralik(h['ilk'], h['son'])} günlerinin hepsini ilk kez {gun(g)} koşusunda görecek. İkinci bir kurum aynı şeyi göstermeden aday sessiz izlemeden çıkmaz.")
    elif a["ecmwf"]:
        L.append("GEFS ile ECMWF'nin payları sonraki koşularda birbirine yaklaşıyor mu?")
    return L


# --- ilk cümleler -------------------------------------------------------------------------------------------------

def _tepe(D: dict) -> dict | None:
    L = [b for b in D["bolge"] if b["en_yuksek"]]
    return min(L, key=lambda b: b["en_yuksek"]["p"]) if L else None


def hukum(A: list[dict], D: list[dict], E: dict) -> str:
    """D'nin son öğesi günün asıl dönemidir. İlk cümle ekranda büyük yazılır."""
    G, var, n = D[-1], [a for a in A if a["durum"] == "var"], len(A)
    t, ay, L = _tepe(G), [b for b in G["bolge"] if b["ayrilan"]], []
    pay = lambda x: f"{x['toplam']} üyenin {tanesi(x['uye'], 'nde')} soğuk başlıyor, {yz(x['pay'])}, olağanı {yz(x['olagan'])}"
    if var:
        L.append(f"Sıradan model oynamasını aşan {len(var)} soğuk adayı var; {'hiçbiri henüz' if len(var) > 1 else 'bu henüz'} güvenilir bir işaret değil. " + "; ".join(f"{a['bolge_ad']} {ad_aralik(a['hedef']['ilk'], a['hedef']['son'])} ({pay(a['destek'])})" for a in var) + ".")
        q, uz = E["aday_gecmisi"]["gefsr"]["dilim"], [a["vade"] for a in var if 14 <= a["vade"] <= 17]
        ort = [b for b in AD if any(x["bolge"] == b and y["bolge"] == b and x is not y and x["hedef"]["ilk"] <= y["hedef"]["son"] and y["hedef"]["ilk"] <= x["hedef"]["son"] for x in var for y in var)]
        if ort:
            L.append(f"{ve([YERDE[b] for b in ort])} iki adayın günleri örtüşüyor; ayrı iki soğuk sayılmaz.")
        L.append("Geçmişte böyle adaylardan: " + "; ".join(f"{k} gün önceden {x['aday']} adayın {tanesi(x['tuttu'])} tuttu, rastgele günlerde {sayi(x['sans'], 0)} beklenirdi" for k in q if any(int(k.split("–")[0]) <= a["vade"] <= int(k.split("–")[1]) for a in var) for x in [q[k]["ayrik"]["bes"]]) + ".")
        if uz:
            L.append(yakin_uzak(E, max(uz)))
        L.append(f"Her gün beş bölgede çok sayıda güne bakılır: geçmiş koşuların {yuzde(E['aday_gecmisi']['gefsr']['aile']['en_az_bir'], 'inde')} en az bir aday bu sınırı aştı, çoğu tutmadı.")
    if t is None:
        L.append(f"{G['ad']} dönemini gören koşu yok.")
    elif not ay:
        L.append(f"{G['ad']} için sıradan model oynamasından ayrılan bir soğuk işareti yok. Beş bölgede, ortası {ad_aralik(t['ilk_pencere'], t['son_pencere'])} günlerine düşen bütün beş günlük pencerelere bakıldı. Sıradan oynamanın sınırına en çok yaklaşan, {YERDE[t['bolge']]} {ad_aralik(t['en_yuksek']['ilk'], t['en_yuksek']['son'])} penceresi: {pay(t['en_yuksek'])}.")
    else:
        bos = [b["ad"] for b in G["bolge"] if not b["ayrilan"]]
        k = [b for b in ay if not any(a["bolge"] == b["bolge"] and a["hedef"]["son"] >= b["en_yuksek"]["ilk"] and a["hedef"]["ilk"] <= b["en_yuksek"]["son"] for a in var)]
        L += [f"{b['ad']} {ad_aralik(b['en_yuksek']['ilk'], b['en_yuksek']['son'])} penceresi de sıradan oynamayı aşıyor ({pay(b['en_yuksek'])})." for b in k]
        if bos:
            L.append(f"{G['ad']} döneminde {ve(bos)} için sıradan oynamayı aşan pencere yok.")
    if t is not None:
        L.append("Burada soğuğun o beş günde başlaması sayılır; bu yüzden olağanı, bir gün soğuk görülmesinin yettiği dönem raporundakinden küçüktür.")
    son = G["bolge"][0]["son_pencere"]
    if son and son < G["son"]:
        L.append(f"Ortası {ad_aralik(_kay(son, 1), G['son'])} günlerine düşen pencereleri bütünüyle gören koşu henüz yok.")
    k, sonuk = E["sinama"]["kis"], sum(a["durum"] == "yok" for a in A)
    dis = [a for a in A if a["durum"] != "yok" and a["hedef"]["merkez"] < G["ilk"]]
    say = f"{n - sonuk} aday {'yalnız sessizce ' if not E['gecti'] else ''}izleniyor" + (f" ({tanesi(len(dis))} {gun(G['ilk'], 'de')}n önceki günlerde)" if dis else "") + (f"; {sonuk} adayın desteği olağanın altına indi, yalnız kaydı duruyor" if sonuk else "")
    L.append(f"Yeni yöntem {k[0]}–{k[1]} kışlarında eski haftalık tahmini geçemedi, bu yüzden {say}." if not E["gecti"] else f"{say}.")
    return " ".join(L)


# --- ana dönem ----------------------------------------------------------------------------------------------------

def donem_tablo(G: dict) -> dict:
    R = []
    for b in G["bolge"]:
        x = b["en_yuksek"]
        R.append([b["ad"], ad_aralik(x["ilk"], x["son"]) if x else "yok", yz(x["pay"]) if x else "yok", f"{yz(x['olagan'])} ({yz(x['siradan'][0])}–{yz(x['siradan'][1])})" if x else "yok", f"{b['soguk_uye']}/{b['toplam']}", f"{b['kaybolan'][0]}/{b['kaybolan'][1]}"])
    return {"bas": ["Bölge", "En belirgin pencere", "Üye payı", "Olağan (aralık)", "Dönemde soğuk", "Haftada kaybolan"], "satir": R}


def bolge_metin(b: dict) -> list[str]:
    x = b["en_yuksek"]
    if not x:
        return ["Bu dönemi gören koşu yok."]
    ust = x["pay"] > x["olagan"]
    L = [f"{'Olağanı en belirgin aşan' if ust else 'Hiçbir pencerede pay olağanı aşmıyor; ona en yakın'} pencere {ad_aralik(x['ilk'], x['son'])}: {x['toplam']} üyenin {tanesi(x['uye'], 'nde')} soğuk başlıyor ({yz(x['pay'])}, olağanı {yz(x['olagan'])}). " + (f"Bakılan {b['bakilan']} pencerenin hiçbiri sıradan oynamayı aşmıyor." if not b["ayrilan"] else f"Bakılan {b['bakilan']} pencereden {tanesi(b['ayrilan'])} sıradan oynamayı aşıyor.")]
    if b["olay"]:
        s = b["sure"]
        p, q = b["soguk_uye"] / b["toplam"], b["ulasan_olagan"]
        gor = b.get("gorulen")
        L.append(f"{f'Koşuların görebildiği günlerde ({ad_aralik(*gor)}; son günleri daha az üye görüyor)' if gor and b.get('kisa') else 'Dönemde'} {b['toplam']} üyenin {tanesi(b['soguk_uye'], 'nde')} en az bir soğuk girişi var ({yz(p)}{f', olağanı {yz(q)}' if q is not None else ''})." + ("" if q is None or p >= q - .1 else " Soğuk giriş gösteren üye olağandan az; bunun rastlantıdan ayrıldığı sınanmadı.") + f" Toplam {b['olay']} girişin süresi: 24 saat {s[0]}, 48 saat {s[1]}, 72 saat {s[2]}, 96 saat ve üstü {s[3]}.")
        L.append(f"Ortalama şiddet {der(b['siddet'][0])} °C, çoğu {der(b['siddet'][1])} ile {der(b['siddet'][2])} °C arasında (850 hPa'da normalden fark).")
    if b["kaybolan"][1]:
        L.append(f"Haftası bütünüyle görülebilen {b['kaybolan'][1]} girişten {tanesi(b['kaybolan'][0])} haftalık ortalamada kayboluyor." if b["kaybolan"][0] else f"Haftası bütünüyle görülebilen {b['kaybolan'][1]} girişin hiçbiri haftalık ortalamada kaybolmuyor.")
    if len(b["kosu"]) > 1:
        L.append("Koşudan koşuya ortalama pay: " + ", ".join(f"{gun(k['kosu'])} {yz(k['pay'])}" for k in b["kosu"]) + f" (ortası {ad_aralik(*b['ortak'])} günlerine düşen pencereler; olağanı {yz(np.mean([k['olagan'] for k in b['kosu']]))}).")
    return L


def donem_metin(G: dict, era: dict) -> list[str]:
    L = []
    B = [b for b in G["bolge"] if b["en_yuksek"]]
    if G["kosu"]:
        L.append(f"Dönemi yeterince gören GEFS koşuları: {gunler(G['kosu'])}." + (f" Ortası {ad_aralik(_kay(B[0]['son_pencere'], 1), G['son'])} günlerine düşen pencereler bütünüyle görülmüyor; oraya değer yazılmadı." if B and B[0]["son_pencere"] < G["son"] else ""))
    cok, az = max((b["en_yuksek"]["toplam"] for b in B), default=0), max((b["toplam"] for b in B), default=0) if G["kosu"] else 0
    if cok > az > 0:
        L.append(f"Pencerelerde en çok {cok} üye sayılır. Dönem toplamları ise yalnız dönemi yeterince gören {len(G['kosu'])} koşuyladır ({az} üye); bu {az} üye için dönemin olağan payı ayrıca ölçülmedi.")
    k, n = sum(b["kaybolan"][0] for b in B), sum(b["kaybolan"][1] for b in B)
    s = era["sistem"]["turkiye"]
    if n:
        L.append(f"Haftalık ortalamada kaybolan: haftası bütünüyle görülebilen {n} soğuk girişinden {k} tanesi ({yz(k / n)}, beş bölgenin üye girişleri). Karşılaştırma için: {era['kis'][0]}–{era['kis'][1]} kışlarında Türkiye'de gerçekleşen {s['toplam']} soğuk sistemden {tanesi(s['kaybolan'])} haftalık ortalamada kaybolmuştu ({yz(s['kaybolan'] / s['toplam'])}). İki sayı aynı ölçü değildir.")
    if G["haftalik"]:
        L.append("Haftalık analizin sonucu: İstanbul'da 850 hPa sıcaklığının normalden farkı " + ", ".join(f"{h['ad']} {der(h['t850n'][0])} °C" for h in G["haftalik"]) + ".")
        if u := [h for h in G["haftalik"] if h.get("pay") is not None]:
            L.append("Aynı analizde Türkiye'ye soğuk ulaşan üye payı: " + ", ".join(f"{h['ad']} %{h['pay']} (olağanı %{h['normal']})" for h in u) + ". Bu başka bir ölçüdür: haftada tek bir günün bölge ortalamasında normalden 4,3 °C soğuk olması yeter; bu bölümde ise soğuğun en az 48 saat sürmesi ya da çok kuvvetli olması aranır.")
        t = [h["t850n"][0] for h in G["haftalik"]]
        L.append((f"Ortak yan: iki bakış da dönemde Türkiye'ye yönelmiş belirgin bir soğuk göstermiyor. " if min(t) > -1 and not next(b for b in G["bolge"] if b["bolge"] == "turkiye")["ayrilan"] else "") + "İkisi aynı üyelerden hesaplandığı için birbirini doğrulayan iki ayrı kanıt sayılmaz. Ayrılan yan: haftalık ortalama tek sayı verir, günlük bakış ise azınlıktaki kısa soğukları gününü ve süresini vererek ayırır.")
    return [t for t in L if t.strip()]


# --- soğuğun yönleri ----------------------------------------------------------------------------------------------

def miktar(k: dict) -> str:
    """Geçmişte bu yönün öbürlerinden farkı, ölçüldüğü birimle."""
    h, b = k["ham"], k["birim"]
    k = k | {"ad": k["ad"].replace(" sapması", "").replace("İskandinavya blokajı", "İskandinav blokajı")}
    if k["kosul"].endswith("_lo"):
        return f"{k['ad']} {sayi(abs(h), 0)}° daha {'doğuda' if h > 0 else 'batıda'}"
    if k["kosul"].endswith("_la"):
        return f"{k['ad']} {sayi(abs(h), 0)}° daha {'kuzeyde' if h > 0 else 'güneyde'}"
    if b == "pay":
        return f"{k['ad']} {sayi(100 * abs(h), 0)} puan daha {'sık' if h > 0 else 'seyrek'}"
    if k["kosul"].startswith("v_"):
        return f"{k['ad']} {sayi(abs(h))} m/s daha {'güneyli' if h > 0 else 'kuzeyli'}"
    return f"{k['ad']} {sayi(abs(h), 0 if b == 'm' else 1)} {b} daha {'yüksek' if h > 0 else 'düşük'}"


def yol_kosul(b: str, x: dict, T: dict) -> list[str]:
    """x: `yol7k` dönem kaydının bir yönü, T: o yönün geçmişte doğrulanmış koşulları {"0": […], "3": […]}."""
    n, u = x["uye"], x["ulasan"]
    L = [f"{x['toplam']} üyenin {tanesi(n, 'nde')} dönemin en kuvvetli soğuğu {IYI[b]} gidiyor ({yuzde(x['pay'])}, olağanı {yuzde(x['olagan'])}). " + ("Pay olağandan belirgin ayrı." if x["belirgin"] else "Fark olağan oynamanın içinde.") + f" Başka yönü daha kuvvetli olanlar da sayılınca soğuk {u['uye']} üyede bu bölgeye ulaşıyor ({yuzde(u['pay'])}, olağanı {yuzde(u['olagan'])})."]
    if not n:
        return L
    t = x["tarih"]
    if t["ilk"] != t["son"]:
        L.append(f"Üyelerde soğuk {gun(t['ilk'])} ile {gun(t['son'])} arasında farklı günlerde geliyor (ortası {gun(t['ortanca'])}). Harita takvim günlerine göre ortalama olduğu için gerçek bir günkü kadar keskin değildir.")
    if n >= 5:
        Y = [m for m in x["metin"] if m.startswith(("Olay günü", "Olaydan 3", "500 hPa"))]
        L += Y + (["Her günün en belirgin sırtı ve oluğu yazıldı; iki gündekiler aynı oluk olmayabilir."] if sum("oluk" in m or "sırt" in m for m in Y if m.startswith("Olay")) > 1 else [])
    S = x.get("kosullar") or {}
    for g, bas in (("0", "Geçmişte bu yönü öbürlerinden ayıran, olay günü"), ("3", "Üç gün önce")):
        K = T.get(g, [])[:3]
        if K:
            can = {k["ad"]: k["uyuyor"] for k in S.get(g, {}).get("kosul", [])}
            uy = [can[k["ad"]] for k in K if k["ad"] in can]
            L.append(f"{bas}: " + "; ".join(miktar(k) for k in K) + "." + (" Bugünkü üyelerde bu işaret aynı yönde." if uy == [True] else f" Bugünkü üyelerde bu {len(uy)} işaretin {tanesi(sum(uy))} aynı yönde." if uy and sum(uy) else " Bugünkü üyelerde aynı yönde değil." if uy else ""))
    return L


def yol_metin(ad: str, Q: dict) -> str:
    bel = [AD[b] for b, x in Q["yon"].items() if x["belirgin"]]
    a, cok = Q["akinsiz"], [b for b, x in Q["yon"].items() if x["ulasan"]["pay"] > x["ulasan"]["olagan"] + 4]
    K = [k for k in Q.get("kosu", []) if k["havuzda"]]
    G, E = (sum(k["uye"] for k in K if (k["kaynak"] == "gefs") == q) for q in (True, False))
    t = f"{ad}: {Q['uye']} üye{f' ({G} GEFS, {E} ECMWF)' if G and E else ''}, her biri dönemdeki en kuvvetli soğuğunun yönüyle bir kez sayıldı; olay günü, soğuğun o bölgede başladığı gündür. Üyeler soğuğun yerine göre seçildiği için geçmişteki işaretlere uymaları beklenen bir şeydir, ayrı kanıt sayılmaz. " + (f"Payı olağandan belirgin ayrılan yön: {ve(bel)}." if bel else "Hiçbir yönün payı olağan oynamanın dışına çıkmıyor; üyeler bir yolu öne çıkarmıyor.")
    if len(cok) >= 3 and not bel:
        t += f" Oysa soğuk {'beş bölgenin hepsinde' if len(cok) == 5 else ve([YERDE[b] for b in cok])} olağandan sık: üyeler soğukta birleşiyor, en kuvvetlisinin nereye gideceğinde ayrışmıyor. Aday kartları her bölgeyi ayrı sayar; bu yüzden orada olağanı aşan bölgeler burada öne çıkmaz."
    return t + f" {yuzde(a['pay'])} üyede beş bölgenin hiçbirine kuvvetli ya da 48 saatlik soğuk inmiyor (olağanı {yuzde(a['olagan'])})." + (" Dönem 15. günden sonrasını da kapsıyor: güzergâh kesinleştirilmedi." if Q["vade"][1] > 15 else "")


def ayiran(T: dict, O: dict) -> list[str]:
    """Türkiye'yi öbür dört yönden ayıranlar ve ayrımın ne kadar önceden yapılabildiği (ERA5, dışarıda bırakılan kışlarda)."""
    L = []
    for b in ("batiavrupa", "italya", "balkanlar", "kafkasya"):
        q = T.get(f"turkiye–{b}", {})
        if q.get("0"):
            L.append(f"Türkiye'ye gelen soğuk, {IYI[b]} gidenden olay günü şöyle ayrılıyor: " + "; ".join(miktar(k) for k in q["0"][:2]) + "." + (f" Üç gün önce: {miktar(q['3'][0])}." if q.get("3") else ""))
    if O:
        L.append("Beş yönü doğru ayırma oranı, geçmişte: " + ", ".join(f"{'olay günü' if g == '0' else f'{g} gün önce'} {yuzde(O[g]['dogruluk'])}" for g in map(str, ONCE) if g in O) + ". Rastlantıyla %20 beklenir; beş gün ve daha öncesinde ayrım güvenilir değildir.")
    return L


# --- geçmiş sınama ------------------------------------------------------------------------------------------------

def sinama(E: dict, kaybolan: int) -> dict:
    S, I = E["sinama"], E["ikinci"]
    al = lambda q: {k: q[k] for k in ("yakalanan", "kacan", "bosa", "sans")}
    dilim = lambda q, ad=None: {"vade": ad or q["vade"], "sistem": q["sistem"], **{k: al(q[k]) for k in ("yeni", "m1", "m2", "m3", "yalin")}, "fark": q["fark"], "gecti": q["gecti"]}
    gn = lambda x: sayi(x, 0 if x == int(x) else 1)
    d8 = next(q for q in I["dilim"] if q["vade"] == "8–10")
    DL = [q for q in S["dilim"] if q["vade"] != "8–10"]
    KK = [{"kis": w["kis"], "vade": q["vade"], "sistem": w["dilim"][q["vade"]]["secilen"][1], "yeni": {"yakalanan": w["dilim"][q["vade"]]["secilen"][2], "bosa": w["dilim"][q["vade"]]["secilen"][3]}, "eski": {"yakalanan": w["dilim"][q["vade"]]["m1"][2], "bosa": w["dilim"][q["vade"]]["m1"][3]}} for q in DL for w in S["kis_kis"]]
    e, i, k, i2 = S["daha_erken"], S["ilk_sinyal"], S["kaybolan"], I["daha_erken"]
    top = lambda m, x: sum(q[m][x] for q in DL)
    ya, kp = E["tam"]["gefsr"]["ilk"]["fark"]["yalin"]["m1"], E["kirilim"]["kapsam"]
    kay = lambda q: f"{ekli(q['kaybolan_ayri'], 'den')} {tanesi(q['kaybolan_yakalanan']['secilen'])}, eski yöntem {tanesi(q['kaybolan_yakalanan']['m1'])}"
    sade = lambda s: s.replace("vade diliminde", "uzaklıkta").replace("dilim başına", "uzaklık başına").replace("vadede", "uzaklıkta")
    M = [sade(s) for s in S["metin"]] + [f"Seçilen yöntemde boşa çıkan işaret artmadı: üç uzaklıkta toplam {top('yeni', 'bosa')}, eski haftalık tahminde {top('m1', 'bosa')}. Yalnız olay sayımında ise {top('yalin', 'bosa')}. Bu farklar kanıtlanmış değildir.",
                            f"Tabloda \"yeni yöntem\", geliştirme kışlarında denenen {E['kilit']['denenen_yeni']} biçimden seçilendir: haftalık tahmine koşu başındaki blokajı ekler. \"Yalnız olay sayımı\" üyelerdeki kısa ve kuvvetli soğukları sayar, aday listesi de bu sayıma dayanır; geliştirme kışlarında öne geçmediği için seçilmemişti."]
    return {"kis": S["kis"], "sistem": S["sistem"], "dilim": [dilim(d8, "ECMWF arşivinde 8–10")] + [dilim(q) for q in DL], "daha_erken": e["once"],
            "daha_erken_metin": f"İki yöntemin de yakaladığı {e['once'] + e['sonra'] + e['ayni']} sistemden {e['ayni']} tanesinde ilk işaret aynı gün, {e['sonra']} tanesinde eski yöntem önce. ECMWF arşivinde yeni yöntem {i2['once']} sistemde önce, {i2['sonra']} sistemde sonra, {i2['ayni']} sistemde aynı gün. Yalnız olay sayımı {ya['once']} sistemde önde ({ya['yalniz_yeni']} tanesini yalnız o yakaladı), {ya['sonra']} sistemde geride ({ya['yalniz_eski']} tanesini yalnız eski yöntem yakaladı), {ya['ayni']} sistemde aynı gün: erkenlikte fark yok.",
            "kaybolan": {x: k[x] for x in ("toplam", "yeni", "eski", "sans")} | {"metin": f"Üç uzaklık ayrı ayrı sayıldı; aynı kışlarda Türkiye'de haftalık ortalamada kaybolan ayrı sistem {kaybolan} tanedir. GEFS arşivinde yeni yöntem bunların sayılabilen {kay(kp['gefsr'])} en az bir uzaklıkta buldu; ECMWF arşivinde {kay(kp['ecr'])}. Bu kadar az sistemle fark sayılmaz."},
            "ilk_sinyal": {"ortanca": i["secilen"]["ortanca"], "aralik": i["secilen"]["aralik"], "metin": f"{i['secilen']['sistem']} sistemin {tanesi(i['secilen']['kalici'], 'nde')} kaybolmayan bir ilk işaret oldu. Yeni yöntemde orta değer {sayi(i['secilen']['ortanca'], 0)} gün (rastlantıyla {gn(i['secilen']['sans']['ortanca'])}), eski haftalık tahminde {gn(i['m1']['ortanca'])} gün (rastlantıyla {gn(i['m1']['sans']['ortanca'])}). Yalnız {i['secilen']['kalici']} sistem var; fark anlamlı sayılmaz."},
            "guvenilir": {"ortanca": S["guvenilir"]["ortanca"], "metin": sade(S["guvenilir"]["metin"])}, "kis_kis": KK, "metin": M, "sinir": [sade(s) for s in S["sinir"]] + [f"Tablodaki 8–10. gün satırı ECMWF arşivindendir ({I['kis'][0]}–{I['kis'][1]} kışları); öbür satırlar GEFS arşivindendir."]}


# --- motor --------------------------------------------------------------------------------------------------------

def duz(t: str) -> str:
    """Kaynak cümlelerdeki "yüzde 80" ve "-0,03" yazımı ekranın yazımına çevrilir."""
    return re.sub(r"(?<![\w–])-(?=\d)", "−", re.sub(r"yüzde (\d+)", r"%\1", t))


def asama(t: str) -> str:
    """Belgedeki aşama adları okuyucuya bir şey söylemez."""
    return t.replace("7I tablolarındaki", "Önceki sınama tablolarındaki").replace("7D–7G aşamalarının sınamaları", "Daha eski aşamaların sınamaları")


def deniz(z: dict, gun_: str, son: str) -> list[str]:
    """O günün deniz sıcaklığı girdisi. son: 2007–2020 koşularının sonucu (`denetim7k.json` özeti)."""
    b, e, kal = z["deniz"]["boy"], z["deniz"]["en_buyuk"], next((q["kalan"] for q in z["girdi"] if q["blok"] == "n_sst"), 1)
    if b <= e:
        return [f"{gun(gun_, 'de')} deniz sıcaklığı düzeni 1960–2023 kışlarında görülen aralığın içindedir ({sayi(b)}; en büyüğü {sayi(e)})." + (f" Bir bileşeni yine de aralığın dışındadır; girdiden kalan pay {yz(kal)}." if kal < 1 else " Girdi olduğu gibi kullanılır."), son]
    fr = max(q["fark_rms"] for q in z["satir"] if q["alan"] == "z500")
    return [f"{gun(gun_, 'de')} deniz sıcaklığı düzeni, 1960–2023 kışlarında görülenlerin hepsinden uçtadır ({sayi(b)}; en büyüğü {sayi(e)}). Köprü artık bu girdiyi öğrendiği aralığın kenarına indirir; girdiden kalan pay {yz(kal)}.", f"Bunun haritadaki etkisi küçüktür: 500 hPa yüksekliğinde en çok ortalama {sayi(fr)} metre.", son]


def motor(m: dict, gun_: str, etkin: list[int], saat: dict | None = None, oynar: dict | None = None) -> dict:
    """m: `denetim7k.json`; "canli_uye" ve "deniz_canli" bu günün denetimidir, yoksa o cümleler yazılmaz ve "eksik" neyin olmadığını söyler. Öbür cümleler belgenin özetindendir.
    saat: {"gefs", "ecmwf", "sayfa": yayın ve kesim zamanları, "son": bugünkü koşunun kullanılan son günü (0: koşu yok)}. oynar: {dönem: Türkiye'ye soğuk ulaşan üye payının bağımsız üye karşılığı} (`senaryo7j`; haftalık raporla aynı sayı); verilmezse tablo yazılmaz."""
    O, C, z = m["ozet"], m["canli_uye"].get(gun_), m["deniz_canli"].get(gun_)
    st, t, U, q = lambda g: g[11:16], "", [], []
    if saat and (n := saat.get("son", 16)):
        t = f"{gun(gun_)} koşusu bu bölümde {n}. güne kadar kullanılır ({st(saat['gefs'])} UTC'de yayımlandı); sonrası {'ertesi gün geldi' if n >= 16 else 'kesimde daha yayımlanmamıştı'}, bu yüzden bu dönemlere girmez."
    elif saat:
        t = f"{gun(gun_)} koşusu kesimde daha yayımlanmamıştı, kullanılmadı."
    if C:
        k = [x for x in C["kosu"] if x["ad"] == "NOAA GEFS"]
        h3, h5 = [x for x in k if x["son_gun"] >= 28], C["pencere"].get("h5")
        N = [C["pencere"].get(p, {}).get("alan", {}).get(a, {}).get("N_hata") for p, a in (("h3", "z500/alan"), ("h4", "t850/kutu"))]
        if saat and saat["gefs"] > saat["sayfa"]:
            t += f" Sayfanın öbür haritaları {st(saat['sayfa'])} UTC kesimlidir; o saatte koşu {k[0]['son_gun']}. gündeydi."
        if saat and saat.get("ecmwf", "")[:10] == gun_:
            t += f" Yakın günlere eklenen ECMWF koşusu {st(saat['ecmwf'])} UTC'de yayımlandı."
        kos = f"{len(h3)} GEFS koşusunun 31'er üyesi" if len(h3) > 1 and all(x["uye"] == 31 for x in h3) else "GEFS koşusunun üyeleri"
        U.append((f"16. günden sonraki dönemler {sum(x['uye'] for x in h3)} üyeden kurulur: {gunler([x['kosu'][:10] for x in h3])} {'günlerinde' if len(h3) > 1 else 'günü'} başlayan {kos}.{' ' + t if t else ''}" if h3 else f"16. günden sonraki bütün günleri gören GEFS koşusu yok.{' ' + t if t else ''}")
                 + (f" 29–35. günlere { {1: 'yalnız bir', 2: 'yalnız iki'}.get(len(h5['gecikme']), len(h5['gecikme']))} koşu yetişir, {h5['uye']} üye." if h5 else ""))
        if all(N):
            q.append(f"16–28. günlerde bu üyelerin ortalaması yaklaşık {N[0]} ile {N[1]} bağımsız üyenin ortalaması kadar isabetlidir. Bir olayı gösteren üye payı ise koşudan koşuya daha çok oynar.")
    elif t:
        U.append(t)
    yk, uz = ([v for w, v in (oynar or {}).items() if (w in ("g1", "g2") or w[0] == "s" and int(w[1:]) < 16) == x] for x in (True, False))
    if uz:
        q.append(f"Haftalık analizde Türkiye'ye soğuk ulaşan üye payı 16. günden sonra {min(uz)}–{max(uz)} bağımsız üyeninki kadar oynar{f', daha yakın dönemlerde {min(yk)}–{max(yk)}' if len(set(yk)) > 1 else f', daha yakın dönemde {yk[0]}' if yk else ''} (aşağıdaki tablo).")
    if etkin:
        q.append(f"Beş günlük pencerede başlayan soğuğu sayan bu bölümde karşılığı 18 günden uzak hedeflerde {min(etkin)}–{max(etkin)} üyedir; yakın günlerde bunun çok altına iner, her adayın kartında yazılıdır.")
    ge = [x["gecikme_gun"] for x in h3] if C else []
    U += [*([O["uye"][1]] if ge == [1, 2, 3] else ["Bu koşular aynı tarihe değişik uzaklıklardan bakar ve birbirinden bağımsız değildir. Eski koşunun üyesi daha az sayılır."] if len(ge) > 1 or not C else []), *([" ".join(q)] if q else []), O["uye"][3]]
    eksik = [ad for ad, x in (("üye denetimi", C), ("deniz denetimi", z)) if not x]
    return {"uye": [duz(x) for x in U], "etkin": oynar or {}, "nao": [duz(asama(x)) for x in O["nao"]], "deniz": [duz(x) for x in deniz(z, gun_, O["deniz"][2])] if z else []} | ({"eksik": eksik} if eksik else {})


# --- kayıt --------------------------------------------------------------------------------------------------------

def yakinlasan(a: dict) -> dict:
    """Günü, payın sayılabildiği uzaklığın içine girmiş ya da hiçbir koşunun görmediği aday: kartı yoktur, neden olmadığı yazılır."""
    h = a["hedef"]
    return {"kimlik": a["kimlik"], "bolge": a["bolge"], "bolge_ad": AD[a["bolge"]], "hedef": h, "ilk_gorulme": a["ilk_gorulme"], "vade": a["vade"],
            "metin": f"{AD[a['bolge']]} {ad_aralik(h['ilk'], h['son'])} adayı artık sayılmıyor: " + ("günleri yaklaştı, bu yakınlıkta olağan sıklık geçmiş koşularda ölçülmedi. Yakın günler kısa vadeli tahminden izlenir." if a["vade"] < 12 else "bugün elde olan koşuların hiçbiri bu günlerin hepsini görmüyor.") + f" Kaydı {gun(a['ilk_gorulme'], 'de')}n beri duruyor."}


def kayit(D: dict, onceki: str | None, gun_: str) -> dict:
    """Defterin kısa künyesi. D: `sinama7k.gun_ekle` durumu; onceki: bugünden önceki son kayıt günü."""
    y, ara = D.get("yeniden"), int((np.datetime64(gun_) - np.datetime64(onceki)).astype(int)) if onceki else 0
    L = [f"Kayıt bugün başladı; adayların ilk görülmesi bu yüzden {gun(gun_)} yazılır." if not onceki else f"Önceki kayıt {gun(onceki)} günündendir." + (f" Aradaki {ara - 1} gün çalışılmadı." if ara > 1 else "")]
    if y:
        L.append(f"{ad_aralik(*y)} kayıtları o sabahlarda yazılmadı; o günlerin koşularıyla sonradan yeniden hesaplandı.")
    return {"onceki_gun": onceki, "ilk_gun": D["ilk_gun"], "atlanan": max(ara - 1, 0), "yeniden": y, "satir": D["satir"], "metin": L}


def yasak(J: dict) -> list[str]:
    """Aday ve yol metinlerinde yasak söz geçen cümleler."""
    L = [t for a in J["aday"] for t in [*a["metin"], *a["izle"], a["oynaklik"]["metin"], a["guzergah"]["metin"], a["kaynak_metin"], (a["gecmis_basari"] or {}).get("metin", "")]]
    Y = J["yollar"]
    L += [Y["metin"], *Y["ayiran"], *(t for k, R in Y.items() if isinstance(R, list) and k != "ayiran" for x in R for t in x["kosul"])] + [t for d in J.get("donem", []) for t in [*d["metin"], *(s for b in d["bolge"] for s in b["metin"])]]
    return [t for t in L if YASAK.search(t)]
