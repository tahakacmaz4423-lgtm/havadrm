"""Günün özeti: sabahın belgelerinden `gunluk35/analiz` belgesi. Tahmin üretmez; her sayı girdideki bir belgeden gelir, dayanağı olmayan cümle kurulmaz.

    kur(girdi) → belge                     girdi: {"gun": Gun, "motor", "motor_onceki", "harita_girdi", "y7j", "yj", "y7k", "rapor", "rapor_onceki", "analiz_onceki", "snow", "indirme", "katalog", "adim", "olcum"}; hepsi eksik olabilir
    kucuk(gun, motor, y7j, snow) → dict    yarınki karşılaştırmanın sayıları; belgenin "karsi" anahtarında taşınır

Bölümler ayrı kurulur: biri hata verirse yalnız o bölüm boş kalır ve nedeni `eksik`te yazar.
Yüzde olasılık yalnız 7G'nin sınanmış haftalarından ve ana raporun sözünden gelir; gerisi üye sayısıdır. 7J'nin üye sayıları `yj` (yj.json) verilirse "93 üyenin 40'ı", verilmezse "üyelerin %43'ü" diye yazılır.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta, timezone

from ..analysis import motor7g as m
from ..analysis.rapor7j import aralik, buyuk, gun as tarih, sayi, yuzde
from ..analysis.rapor7k import tanesi
from . import gun as gn

SEMA = 1
SINIR = 224_000                                                           # belge üst sınırı, bayt
PUAN = .05                                                                # olasılıkta bundan küçük fark değişiklik sayılmaz
URUN = {"gefs": ("GEFS", "GEFS'te"), "ifs": ("ECMWF IFS", "ECMWF IFS'te"), "aifs": ("ECMWF AIFS", "ECMWF AIFS'te"), "gem": ("GEM", "GEM'de")}
YERDE = {ad: yerde for ad, yerde in URUN.values()}
SOGUK = "1.500 metrede normalin en az 4,3 °C altı"
TEK = "AIFS ile IFS aynı kurumundur, tek kurum sayılır."
HARITA = "Tek tahmin; yalnız haritalarda."
# koşu adı → (görünen ad, kurum, üye sayısı, not); üye sayısı motor belgesinde varsa oradan okunur
KAYNAK = {
    "gefs_d": ("GEFS, bu sabahın koşusu", "NCEP", 31, "Uzun günleri kesim saatinde henüz yayımlanmamıştı."),
    "gefs": ("GEFS", "NCEP", 31, ""), "gefs2": ("GEFS, bir önceki koşu", "NCEP", 31, ""), "gefs3": ("GEFS, iki önceki koşu", "NCEP", 31, ""),
    "ifs": ("ECMWF IFS", "ECMWF", 50, ""), "aifs": ("ECMWF AIFS", "ECMWF", 51, TEK), "ec46": ("ECMWF 46 günlük", "ECMWF", None, "Yalnız haftalık haritalarda ve ana ekranda; bu analizde oyu yok."),
    "gfs": ("GFS", "NCEP", None, HARITA), "hres": ("ECMWF IFS, tek tahmin", "ECMWF", None, HARITA), "aifs_tek": ("ECMWF AIFS, tek tahmin", "ECMWF", None, HARITA),
    "ecort": ("ECMWF IFS üye ortalaması", "ECMWF", None, "Yalnız haritalarda."), "geort": ("GEFS üye ortalaması", "NCEP", None, "Yalnız haritalarda."),
}
TOPLULUK = ("gefs_d", "gefs", "gefs2", "gefs3", "ifs", "aifs", "ec46")
ADIM = {"tohum": "Geçmiş kayıtlar", "indir": "Model verileri", "motor7g": "Ayrıntılı analiz", "y7j": "15. günden sonrası", "uzak": "15. günden sonrası", "yz": "15. günden sonrası", "y7k": "Erken sistem takibi", "takip": "Erken sistem takibi", "erken": "Erken sistem takibi",
        "harita7i": "Model haritaları", "harita_iklim": "Harita normalleri", "harita_senaryo": "Sistem haritaları", "paket": "Haritaların hazırlanması", "ana": "Sabah raporu", "rapor": "Sabah raporu"}
IC = {"ozet", "isaret", "yazma", "plan"}                                  # kullanıcıya ayrıca söylenmeyen adımlar


def _veri(ad: str) -> dict:
    return json.loads((gn.KOK / "havadrm" / "analysis" / f"{ad}.json").read_text(encoding="utf-8"))


def _kay(g: str, n: int) -> str:
    return str(date.fromisoformat(g) + timedelta(days=n))


def _fark(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _say(U: dict, ek: str = "") -> str:
    """{"gefs": [4, 31], ...} → "GEFS'te 31 üyenin 4'ü, ECMWF IFS'te 50 üyenin 10'u"; ek "nde": "4'ünde"."""
    return ", ".join(f"{URUN[k][1] if k in URUN else YERDE.get(k, k)} {_oran(x, n, ek)}" for k, (x, n) in U.items() if n)


def _oran(x: int, n: int, ek: str = "") -> str:
    return f"{n} üyenin {('hiçbirinde' if ek else 'hiçbiri') if not x else ('tamamında' if ek else 'tamamı') if x == n else tanesi(x, ek)}"


def _gosterir(p: float) -> str:
    """"üyelerin çoğu gösteriyor", "neredeyse hiçbir üye göstermiyor" """
    return f"{(d := m._duzey(p))} {'göstermiyor' if 'hiçbir' in d else 'gösteriyor'}"


def _ortak(a: str, b: str, c: str, d: str) -> int:
    """İki dönemin ortak gün sayısı."""
    return max(0, _fark(max(a, c), min(b, d)) + 1)


# --- karşılaştırma çekirdeği ----------------------------------------------------------------------------------

def kucuk(gun: str, motor: dict | None = None, y7j: dict | None = None, snow: dict | None = None) -> dict:
    """{"gun", "sistem": [{ilk, son, tur, duzen, ulasan, n, urun: {ürün: [k, n]}, ana}], "kosu", "hafta": [{ilk, son, soguk}], "kar": [[ilk, son, p]], "donem": [[ilk, son, soğuk payı, olağanı]]}"""
    out: dict = {"gun": gun}
    if E := (motor or {}).get("ekran"):
        out["kosu"] = {k["ad"]: k["kosu"] for k in E.get("kaynak") or []}
        out["sistem"] = [{"ilk": k["ilk"], "son": k["son"], "tur": k["tur"], "duzen": s[-1][1] if (s := k.get("seri")) and s[-1][0] == motor["gun"] else None, "ulasan": k["ulasan_pay"], "n": min((n for _, n in k["ulasan"].values()), default=0), "urun": k["ulasan"], "ana": k["baslik"]}
                         for k in E.get("kartlar") or [] if k.get("ulasan_pay") is not None and k["tur"] in ("sistem", "tek")]
        out["hafta"] = [{"ilk": h["ilk"], "son": h["son"], "soguk": o["p"]} for h in E.get("haftalar") or [] if (o := (h.get("olasilik") or {}).get("soguk"))]
    if y7j and y7j.get("donem"):
        out["donem"] = [[d["ilk"], d["son"], d["soguk"]["pay"], d["soguk"]["normal"]] for d in y7j["donem"]]
    if snow and snow.get("weeks"):
        out["kar"] = [[w["start"], w["end"], round(w["p"], 3)] for w in snow["weeks"] if w.get("p") is not None]
    return out


# --- günün özeti ----------------------------------------------------------------------------------------------

def _ana_kart(E: dict) -> dict | None:
    return next((k for t in ("sistem", "tek", "izlenen") for k in E.get("kartlar") or [] if k["tur"] == t), None)


def _baslik(E: dict) -> str:
    k = _ana_kart(E)
    if k and k["tur"] == "sistem" and k.get("ulasan_pay") is not None:
        return f"{aralik(k['ilk'], k['son'])}: soğuk hava izleniyor, İstanbul'a ulaşmasını {_gosterir(k['ulasan_pay'])}"
    d = E["durum"]
    return f"{d['baslik']}. {buyuk(d['alt'])}" if d.get("alt") else d["baslik"]


def _tek_soz(k: dict) -> str:
    """İşareti tek model ailesi veriyorsa öbürünün hâli."""
    return f"Bu işareti yalnız {k['tek']} veriyor; {k['oteki']}." if k["oteki"] != m.AILE_YOK else f"{'GEFS' if k['tek'] == 'ECMWF' else 'ECMWF'} bu ölçüye girmedi; {k['tek']} ile karşılaştırılamadı."


def _olay(E: dict, D: list[str]) -> list[str]:
    """Önümüzdeki iki haftanın asıl olayı: önce telefonda dört beş satır tutan kısa söz (ne zaman, İstanbul'a ulaşıyor mu, kar), sonra üye sayıları."""
    k = _ana_kart(E)
    if not k or not k.get("ulasan"):
        return [" ".join(D[:2])]
    A = aralik(k["ilk"], k["son"])
    p, d = k["ulasan_pay"], k["seri"][-1][1] if k.get("seri") else None
    L = [(v["k"], v["n"]) for v in (k.get("kar") or {}).values() if v["n"]]
    kar = _gosterir(sum(x for x, _ in L) / sum(n for _, n in L)) if L else ""
    ulas = _gosterir(p)
    s = f"Önümüzdeki iki haftada ölçütü geçen bir soğuk hava sistemi yok. Yakından izlenen günler {A}." if k["tur"] == "izlenen" else f"Önümüzdeki iki haftanın asıl konusu {A}."
    s += f" Soğuğun İstanbul'un üstüne ulaşmasını {ulas}." if kar != ulas else f" Hem soğuğun İstanbul'un üstüne ulaşmasını hem kentin bir yerinde kar yağmasını {ulas}."
    if kar and kar != ulas:
        s += f" Aynı günlerde kentin bir yerinde kar yağmasını {kar}."
    if k["tur"] == "tek":
        s += " " + _tek_soz(k)
    z = f"Üye sayıları: soğuk ({SOGUK}) İstanbul'un üstüne {_say(k['ulasan'], 'nde')} ulaşıyor."
    if (g := (k.get("gem") or {}).get("soguk")) and g[1]:
        z += f" Hesaba katılmayan GEM'de {_oran(*g, 'nde')} soğuk var" + (f"; bu, öbür modellerden belirgin {'çok' if g[0] / g[1] > p else 'az'}." if abs(g[0] / g[1] - p) >= .2 else ".")
    if k["tur"] != "izlenen" and d is not None and m._duzey(d) != m._duzey(p):
        z += f" Balkanlar ve Türkiye çevresinde soğuk hava düzenini {_gosterir(d)}."
    S = k.get("senaryo") or []
    if any(x["ana"] for x in S):
        x = next(x for x in S if x["ana"])
        z += f" Önde giden senaryo “{x['ad']}”; bunu {_gosterir(x['pay'])}."
    elif k.get("neden"):                                                  # nedeni kartta yazılıdır
        z += " Önde giden tek bir senaryo yok."
    return [s, z]


def _uzak(donem: list[dict], gun: str) -> str | None:
    """15. günden sonrası: en yakın dönemin en kalabalık grubu. `donem`, `donemler`in çıktısıdır."""
    L = [d for d in donem if _fark(gun, d["ilk"]) >= 15]
    if not L:
        return None
    d = next((d for d in L if d["kume"] and d["ana"] is not None), None)
    if not d:
        return "15. günden sonrası için üyeler ayrı gidişlere bölünmüyor; öne çıkan bir senaryo yazılamıyor."
    k, s = d["kume"][d["ana"]], d["soguk"]
    say = f"{d['uye']} üyenin {tanesi(k['uye'])}" if k.get("uye") else f"üyelerin {yuzde(100 * k['pay'], 'i')}"
    return (f"15. günden sonrası {'henüz açık değil' if d['yakin'] or 'birleşmiyor' in (d.get('gidis') or '') else 'için yalnız eğilim görülebiliyor'}. {aralik(d['ilk'], d['son'])} döneminde en kalabalık grup, {say}, “{k['ad']}” gidişini gösteriyor."
            + (" İkinci grup ona çok yakın." if d["yakin"] else "") + f" Bütün üyelerde Türkiye'ye soğuk ulaşma payı {yuzde(s['pay'])}, modelin bu günlerdeki olağanı {yuzde(s['normal'])}. Burada ölçü İstanbul değil Türkiye ortalamasıdır: bir gün normalin en az 4,3 °C altı. Pay, olasılık değildir.")


def _belirsizlik(E: dict) -> str | None:
    k = _ana_kart(E)
    S = [x["tur"] for x in (k or {}).get("senaryo") or []][:2]
    ad = None
    if len(S) == 2:
        ul = [t in m.sn.ULASAN for t in S]
        ad = "soğuğun İstanbul'a ulaşıp ulaşmayacağı" if ul[0] != ul[1] else "soğuğun hangi yoldan geleceği" if all(ul) else "soğuğun Balkanlar ve İtalya çevresine inip inmeyeceği" if "yok" in S else "soğuğun nereye ineceği"
    f = next(iter((k or {}).get("ayrisma") or []), "").split(m.HARITA_AYRI)[0]
    f = re.sub(r"^Üye yayılımına göre en belirgin ayrılık (.+?) çevresinde: ", r"Modeller en çok \1 çevresinde ayrılıyor: ", f)
    if ad or f:
        return (f"En önemli belirsizlik, {ad}. " if ad else "En önemli belirsizlik, modeller arasındaki fark. ") + f
    f = next((x for x in E.get("belirsizlik") or [] if "yalnız" in x and "görüyor" in x), None)
    return f"En önemli belirsizlik: {f}" if f else None


def _yakin(E: dict) -> str | None:
    """Önümüzdeki üç gün; ılık ya da soğuk sözü ancak bütün modeller aynı yönde en az 1 °C ayrılıyorsa yazılır."""
    if not (s := E.get("yakin")):
        return None
    v = [float(x.replace("−", "-").replace(",", ".")) for x in re.findall(r"[+−]\d+,\d", s)]
    bas = "Önümüzdeki üç gün mevsim normalinden ılık. " if v and min(v) >= 1 else "Önümüzdeki üç gün mevsim normalinden soğuk. " if v and max(v) <= -1 else ""
    return bas + s


def _gec(E: dict, h: dict) -> str:
    """Haftanın olasılığı izlenen dönemin payından yüksek görünüyorsa nedeni: soğuk, günlük paylara göre dönem bittikten sonra artıyor."""
    k, G = _ana_kart(E), E.get("gunluk") or {}
    if not k or k.get("ulasan_pay") is None or not G.get("soguk") or not k["ilk"] <= h["ilk"] <= k["son"] < h["son"]:
        return ""
    en = lambda a, b: [max((x for x in v[_fark(G["ilk"], a):_fark(G["ilk"], b) + 1] if x is not None), default=None) for v in G["soguk"].values()]
    ic, son = en(k["ilk"], k["son"]), en(_kay(k["son"], 1), h["son"])
    if None in ic + son or not ic or sum(son) - sum(ic) < 100 * PUAN * len(ic):
        return ""
    return f" {aralik(k['ilk'], k['son'])} için yazılan paydan ayrı okunmalı: üyelerde soğuk, {tarih(k['son'])} sonrasında daha sık görülüyor."


def _hafta(E: dict, snow: dict | None = None) -> str | None:
    """İkinci haftanın sınanmış olasılığı; yanında ana raporun aynı günlerdeki kar olasılığı."""
    h = next((h for h in E.get("haftalar") or [] if h["bant"] == [8, 14]), None)
    o = ((h or {}).get("olasilik") or {}).get("soguk")
    if not o:
        return None
    K = set((E.get("kurum") or {}).values())
    tek = " Bu sabah yalnız ECMWF üyelerinden hesaplandı." if K == {"ECMWF"} else " Bu sabah yalnız GEFS üyelerinden hesaplandı." if K == {"NCEP"} else ""
    w = next((w for w in (snow or {}).get("weeks") or [] if w.get("p") is not None and _ortak(h["ilk"], h["son"], w["start"], w["end"]) >= 4), None)
    kar = "Bu, kar olasılığı değildir; kar için gereken soğuk bundan daha fazladır" + (f": ana raporda {aralik(w['start'], w['end'])} haftasının kar olasılığı {yuzde(100 * w['p'])}." if w else ".")
    return f"{aralik(h['ilk'], h['son'])} haftasında İstanbul'un üstünde en az bir gün belirgin soğuk ({SOGUK}) görülme olasılığı {o['soz']}. Kış haftalarında bunun olağan sıklığı {m.olasilik_soz(o['siklik'])}.{tek} {kar}" + _gec(E, h)


def _kar(E: dict | None, snow: dict | None) -> str | None:
    k = _ana_kart(E) if E else None
    s = ""
    if k and k.get("kar"):
        donem = all(v["donem"] for v in k["kar"].values())
        s = f"İstanbul'da kar: {aralik(k['ilk'], k['son'])} {'döneminin en az bir gününde' if donem else 'döneminin en kalabalık gününde'} kentin bir yerinde kar gösteren üyeler, {_say({a: (v['k'], v['n']) for a, v in k['kar'].items()})}."
    v = ((snow or {}).get("commentary") or {}).get("verdict")
    if v and len(v) <= 300:
        s += f"{' ' if s else ''}Ana raporun kar sözü: “{v.strip()}”" + (" Buradaki yüzde üç günün ortalamasıdır." if "civarında %" in v else "")
    return s or None


def _ec46(donem: list[dict], snow: dict | None, gun: str) -> str | None:
    """Ana ekranın haftalık görünümü (EC46) ile 7J zıt yöndeyse tek satır. İki ölçü birleştirilmez; en az 4 ortak gün ve iki yanda da en az yarım derece aranır."""
    for d in donem:
        if _fark(gun, d["ilk"]) < 15:
            continue
        b = ((d.get("istanbul") or {}).get("t850n") or {}).get("deger")
        for w in (snow or {}).get("weeks") or []:
            a = w.get("t_anom")
            if a is not None and b is not None and a * b < 0 and min(abs(a), abs(b)) >= .5 and _ortak(d["ilk"], d["son"], w["start"], w["end"]) >= 4:
                return f"Ana ekrandaki haftalık görünüm başka bir modele dayanır ve farklı söylüyor: {aralik(w['start'], w['end'])} haftasında yer sıcaklığını normalden {sayi(a, 1, True)} °C, bu analiz {aralik(d['ilk'], d['son'])} için 850 hPa sıcaklığını {sayi(b, 1, True)} °C farklı gösteriyor."
    return None


def ozetle(M: dict | None, donem: list[dict], rapor: dict | None, snow: dict | None, gun: str) -> dict:
    E = (M or {}).get("ekran")
    if E:
        D = E.get("degerlendirme") or M.get("ozet") or []
        L = [*_olay(E, D), _uzak(donem, gun), _belirsizlik(E), _yakin(E), _hafta(E, snow)]
        b = _baslik(E)
    else:
        L = [*[f"Sabah raporu: {x}" for x in ((rapor or {}).get("ozet") or [])[:1]], _uzak(donem, gun)]
        b = "Ayrıntılı analiz bu sabah yok"
    L += [_kar(E, snow), _ec46(donem, snow, gun)]
    return {"baslik": b, "satir": [x for x in L if x]}


# --- 15. günden sonrası ---------------------------------------------------------------------------------------

def donemler(L: list[dict] | None, yj: dict | None = None) -> list[dict]:
    """7J dönemleri ekranın biçiminde. Üye sayısı yj.json'dan; yoksa pay yazılır."""
    out, agir = [], False
    for d in L or []:
        q = ((yj or {}).get("donem") or {}).get(d["kimlik"]) or {}
        n = d.get("uye") or (q.get("butun") or {}).get("uye_sayisi")
        U = [k.get("uye") for k in d["kume"]] if d.get("uye") else [s.get("uye_sayisi") for s in q.get("senaryo") or []]
        U = U if n and len(U) == len(d["kume"]) else [None] * len(d["kume"])
        yakin = "çok yakın" in d["metin"]
        K = []
        for k, u in zip(d["kume"], U):
            x = {"ad": k["ad"], "pay": k["pay"], "metin": re.sub(r"^Üyelerin %\d+'[^\s.]+", _oran(u, n), k["metin"]) if u else k["metin"], "harita": {"tur": "yz", "b": d["kimlik"], "s": k["harita"]["urun"].removeprefix("yz-")}}
            K.append(x | ({"uye": u} if u else {}))
        a, s = d.get("ana"), d["soguk"]
        T = []
        if a is not None and K:
            T.append(f"En kalabalık grup “{K[a]['ad']}”: {_oran(U[a], n) if U[a] else 'üyelerin ' + yuzde(100 * K[a]['pay'], 'i')}." + (" İkinci grup çok yakın; açık bir önde giden yok." if yakin else ""))
        elif not K:
            T.append(f"{f'{n} üye' if n else 'Üyeler'} ayrı gruplara bölünmüyor; bu dönem için ana senaryo yazılamaz.")
        T.append(f"Bütün üyelerde Türkiye'ye soğuk (850 hPa sıcaklığı bölge ortalamasında en az bir gün normalin 4,3 °C altında) ulaşma payı {yuzde(s['pay'])}, modelin olağanı {yuzde(s['normal'])}.")
        if t := (d.get("istanbul") or {}).get("t850n"):
            T.append(f"İstanbul'da 850 hPa sıcaklığının normalden farkı {sayi(t['deger'], 1, True)} °C; on gidişten sekizi {sayi(t['p10'], 1, True)} ile {sayi(t['p90'], 1, True)} °C arasında.")
        if not agir and any(u and n and abs(100 * u / n - 100 * k["pay"]) >= .5 for u, k in zip(U, K)):
            agir = True
            T.append("Yüzdelerde yeni koşular biraz daha ağır basar, bu yüzden üye sayısının verdiği orandan birkaç puan ayrılabilir.")
        out.append({k: d[k] for k in ("ad", "kimlik", "ilk", "son", "tarih")} | {"ana": a, "yakin": yakin, "uye": n, "kume": K, "metin": " ".join(filter(None, T)), "gidis": d.get("gidis"), "harita": {"tur": "yz", "b": d["kimlik"]}, "soguk": s, "istanbul": d.get("istanbul")})
    return out


# --- önceki kayıttan bugüne -----------------------------------------------------------------------------------

def _satir(konu: str, metin: str, once=None, simdi=None) -> dict:
    return {"konu": konu, "once": once, "simdi": simdi, "metin": metin}


def _ortak_pay(x: dict, s: dict) -> tuple[float, float, int, list[str]] | None:
    """Model takımı iki sabahta aynı değilse yalnız ortak modellerden (önce, bugün, en az üye, modeller), kurumlar eşit ağırlıklı; aynıysa None. Ortak model yoksa liste boştur."""
    U, V = x.get("urun") or {}, s.get("urun") or {}
    if not U or not V or set(U) == set(V):
        return None
    L = [k for k in KAYNAK if k in U and k in V and U[k][1] and V[k][1]]
    A = [[k for k in L if KAYNAK[k][1] == a] for a in dict.fromkeys(KAYNAK[k][1] for k in L)]
    pay = lambda W: sum(sum(W[k][0] / W[k][1] for k in a) / len(a) for a in A) / len(A) if A else 0.0
    return pay(U), pay(V), min((W[k][1] for W in (U, V) for k in L), default=0), [URUN[k][0] for k in L]


def _ayni_gunler(kart: list[dict], s: dict, gun: str) -> str:
    """Motorun, önceki sabahın günlerinde bugün yeniden ölçtüğü pay (`motor7g.degisim`); yoksa boş."""
    k = next((k for k in kart if (k["ilk"], k["son"]) == (s["ilk"], s["son"])), {})
    for t in k.get("degisim") or []:
        if q := re.match(rf"{tarih(gun)} gününe göre \(aynı dönemde, (.+?)\) .*soğuğun ulaşması (.+?) \((%\d+) → (%\d+)\)", t):
            return f" Önceki sabahın günlerinde ({re.sub(r'^(\d+) (\w+) – (\d+) \2$', r'\1–\3 \2', q[1])}) pay {q[3]} iken bugün {q[4]}; " + ("bu, belirgin bir değişiklik değil." if "değişmedi" in q[2] else "bu fark, üye sayısından gelen oynamayı aşıyor.")
    return ""


def _sistem_farki(X: dict, Y: dict, kart: list[dict]) -> tuple[list[dict], bool]:
    """7G sistemleri: tarih, soğuğun ulaştığı üye payı, ana senaryo. Payda fark, üye sayısından gelen oynamanın iki katını aşmıyorsa değişiklik sayılmaz; günleri değişen sistemin iki payı karşılaştırılmaz (uzun dönemde pay kendiliğinden artar)."""
    out, var, kalan, g = [], False, list(X.get("sistem") or []), tarih(X["gun"], "de")
    for s in Y.get("sistem") or []:
        A = aralik(s["ilk"], s["son"])
        x = max(kalan, key=lambda q: _ortak(q["ilk"], q["son"], s["ilk"], s["son"]), default=None)
        if not x or not _ortak(x["ilk"], x["son"], s["ilk"], s["son"]):
            out.append(_satir(f"{A} sistemi", f"Yeni. {g} bu günler için sistem yoktu."))
            var = True
            continue
        kalan.remove(x)
        A0, p, q = aralik(x["ilk"], x["son"]), x["ulasan"], s["ulasan"]
        kay = [f"{ad} {abs(n)} gün {'ileri' if n > 0 else 'geri'}" for ad, n in (("başlangıcı", _fark(x["ilk"], s["ilk"])), ("bitişi", _fark(x["son"], s["son"]))) if n]
        o = _ortak_pay(x, s)
        p, q, n = o[:3] if o and o[3] and not kay else (p, q, min(x["n"], s["n"]))
        b = not kay and (not o or bool(o[3])) and m.belirgin(p, q, n)
        if kay:
            eksik = sorted({KAYNAK[k][1] for k in x.get("urun") or {} if k in KAYNAK} - {KAYNAK[k][1] for k in s.get("urun") or {} if k in KAYNAK})
            T = [f"Tarihi değişti: {' ve '.join(kay)} kaydı. Günler aynı olmadığı için iki pay karşılaştırılmaz." + _ayni_gunler(kart, s, X["gun"]) + (" Önceki sabahın payında GEFS de vardı, bugünkünde yok." if eksik == ["NCEP"] else "")]
        else:
            T = ["Tarihi değişmedi.",
                 f"Soğuğun İstanbul'un üstüne ulaştığı üye payı {g} {yuzde(100 * p)}, bugün {yuzde(100 * q)}. " + ("" if o and not o[3] else f"{'Artış' if q > p else 'Düşüş'}, üye sayısından gelen oynamayı aşıyor." if b else "Belirgin değişiklik yok; fark, üye sayısından gelen oynamanın içinde.")]
        if o and not kay:
            T.append(f"İki sabahın modelleri aynı değil; paylar yalnız ikisinde de olan {' ve '.join(o[3])} üyelerindendir." if o[3] else "İki sabahta ortak model yok; paylar karşılaştırılamaz.")
        if x.get("ana") != s.get("ana"):
            T.append(f"Önde giden senaryo “{x['ana']}” iken “{s['ana']}” oldu.")
        var |= b or bool(kay) or x.get("ana") != s.get("ana")
        out.append(_satir(f"{A} sistemi", " ".join(filter(None, T)), f"{A0}, {yuzde(100 * p)}", f"{A}, {yuzde(100 * q)}"))
    for x in kalan:
        gecti = x["son"] < Y["gun"]
        out.append(_satir(f"{aralik(x['ilk'], x['son'])} sistemi", "Günleri geride kaldı." if gecti else f"{g} izleniyordu, bugün ölçütü geçmiyor."))
        var |= not gecti
    return out, var


def _hafta_farki(E: dict, X: dict, Y: dict) -> tuple[list[dict], bool]:
    """Aynı takvim haftasının soğuk olasılığı iki sabahta da varsa; yoksa yalnız 7G'nin belirgin bulduğu hafta kayması."""
    out, var = [], False
    eski = {(h["ilk"], h["son"]): h["soguk"] for h in X.get("hafta") or []}
    for h in Y.get("hafta") or []:
        p = eski.get((h["ilk"], h["son"]))
        if p is not None:
            b = abs(h["soguk"] - p) > PUAN + 1e-9
            var |= b
            out.append(_satir(f"{aralik(h['ilk'], h['son'])}, soğuk olasılığı", "İstanbul'un üstünde en az bir gün belirgin soğuk." + ("" if b else " Belirgin değişiklik yok."), yuzde(100 * p), yuzde(100 * h["soguk"])))
    D = E.get("degisim") or {}
    if D.get("gun") == X["gun"] and not D.get("ayni_kosu"):
        for x in D.get("L") or []:
            if x["soguk"][2]:
                var = True
                out.append(_satir(f"{aralik(x['ilk'], x['son'])}, soğuk", "İstanbul'un üstüne soğuk ulaşan üye payı " + ("arttı" if x["soguk"][1] > x["soguk"][0] else "azaldı") + "; fark, üye sayısından gelen oynamayı aşıyor.", *(yuzde(100 * v) for v in x["soguk"][:2])))
    return out, var


def _uzak_farki(D: dict | None, onceki: str | None) -> tuple[list[dict], bool]:
    """7J'nin değişim satırları (`araclar.ufuk7j`), ekran biçiminde."""
    if not D or not D.get("onceki"):
        return [], False
    out, var = [], False
    ek = "" if D["onceki"] == onceki else f" ({tarih(D['onceki'])} analizine göre)"
    for t in D.get("satir") or []:
        if q := re.match(r"(\d[^:]*): Türkiye'ye soğuk ulaşan üye payı (%\d+) → (%\d+) \((.+?)\)(?:; (.+)|\.)?$", t):
            asti = "aşıyor" in q[4]
            var |= asti
            T = f"{q[1]} için fark olağan oynaklığı aşıyor{ek}." if asti else f"{q[1]} için belirgin değişiklik yok; fark olağan oynaklık içinde{ek}."
            out.append(_satir(f"{q[1]}, Türkiye'ye soğuk ulaşan üye payı", T + (f" {buyuk(q[5])}" if q[5] else ""), q[2], q[3]))
        else:
            out.append(_satir("Büyük ölçekli düzen", t + ek))
    return out, var


def _kar_farki(X: dict, Y: dict) -> tuple[list[dict], bool]:
    eski = {(a, b): p for a, b, p in X.get("kar") or []}
    L = [(abs(p - eski[a, b]), a, b, eski[a, b], p) for a, b, p in Y.get("kar") or [] if (a, b) in eski]
    if not L:
        return [], False
    buyukler = [x for x in sorted(L, key=lambda x: x[1]) if x[0] > PUAN + 1e-9]
    if not buyukler:
        return [_satir("Ana rapor, haftalık kar olasılığı", f"Belirgin değişiklik yok; {len(L)} haftada en büyük fark {sayi(100 * max(L)[0], 0)} puan.")], False
    return [_satir(f"Ana rapor, {aralik(a, b)} haftasında kar olasılığı", "Haftada en az bir kar günü olasılığı.", yuzde(100 * p), yuzde(100 * q)) for _, a, b, p, q in buyukler], True


def _rapor_farki(R0: dict | None, R: dict | None) -> list[dict]:
    """Sabah raporunun (7A) baş cümlesindeki dönem değiştiyse."""
    p, q = (((r or {}).get("ozet") or [""])[0].split(";")[0].rstrip(".") for r in (R0, R))
    return [_satir("Sabah raporunun baş cümlesi", f"Önce “{p}”, bugün “{q}”.")] if p and q and p != q else []


def degisim(g: dict, gun: str, karsi: dict, M: dict | None, y7j: dict | None) -> dict:
    A, M0, R0 = (g.get(k) or {} for k in ("analiz_onceki", "motor_onceki", "rapor_onceki"))
    D7 = (y7j or {}).get("degisim") or {}
    L = [x for x in (A.get("karsi") or {}, kucuk(M0["gun"], M0) if M0.get("ekran") else {}) if gun and x.get("gun") and x["gun"] < gun]
    son = max((x["gun"] for x in L), default=None)
    X = {k: v for x in L if x["gun"] == son for k, v in x.items()}        # iki ayrı günün kaydı karıştırılmaz
    onceki = X.get("gun") or D7.get("onceki")
    if not onceki:
        return {"onceki": None, "satir": [_satir("", "Karşılaştırılacak önceki kayıt yok; değişim bugünden itibaren izlenecek.")]}
    L, var = [], False
    if X and "sistem" in X and "sistem" in karsi:
        if X.get("kosu") and X["kosu"] == karsi.get("kosu"):
            L.append(_satir("İlk iki hafta", "Önceki kayıttan beri yeni koşu yok; değişim değerlendirilmedi."))
        else:
            for s, v in (_sistem_farki(X, karsi, ((M or {}).get("ekran") or {}).get("kartlar") or []), _hafta_farki((M or {}).get("ekran") or {}, X, karsi)):
                L, var = L + s, var or v
            if not X["sistem"] and not karsi["sistem"]:
                L.insert(0, _satir("İlk iki hafta", "İki sabahta da ölçütü geçen bir soğuk hava sistemi yok."))
    for s, v in (_uzak_farki(D7, onceki), _kar_farki(X, karsi)):
        L, var = L + s, var or v
    if R0.get("gun", gun) < gun:
        L += _rapor_farki(R0, g.get("rapor"))
    if L and not var:
        L.insert(0, _satir("Genel", f"{tarih(onceki)} kaydına göre belirgin değişiklik yok. Aşağıdaki sayı farkları olağan oynamanın içinde."))
    return {"onceki": onceki, "satir": L or [_satir("", f"Önceki kayıt {tarih(onceki)} gününden, ama karşılaştırılabilecek bir sayı yok.")]}


# --- kaynaklar ------------------------------------------------------------------------------------------------

def kaynaklar(G, M: dict | None, I: dict | None) -> tuple[list[dict], list[dict], dict]:
    """→ (kaynak satırları, bu sabah olmayanlar, bağımsız kurumlar). Üye ve eksik gün motor belgesinden okunur."""
    E, blok = {k["ad"]: k for k in ((M or {}).get("ekran") or {}).get("kaynak") or []}, (I or {}).get("blok") or {}
    kosu, yayin, son = (dict(getattr(G, k, None) or {}) for k in ("kosu", "yayin", "son_gun"))
    if not kosu:                                                          # koşu kaydı yoksa motorun kendi kaynakları
        kosu = {k: E[ad]["kosu"] for k, (ad, *_) in KAYNAK.items() if ad in E}
    if e := blok.get("ec46"):
        kosu["ec46"], yayin["ec46"] = e.get("kosu") if e.get("durum") == "tamam" else None, e.get("yayin")
    kesim = gn.an(G.kesim if G else M["kesim"]) if G or M else None
    L, yok = [], []
    for k, (ad, kurum, uye, not_) in KAYNAK.items():
        if k not in kosu:
            continue
        if not kosu[k]:
            if not (k == "gefs_d" and son.get("gefs", 34) < 34):          # yarım kalan koşu aşağıda tek satırda söylenir
                yok.append({"ad": ad, "neden": "Bu sabah yok; yerine başka koşu konmadı."})
            continue
        t, b = gn.an(kosu[k]), blok.get(k) or {}
        q = E.get(ad) if E.get(ad) and gn.an(E[ad]["kosu"]) == t else None
        N = [not_] if k != "gefs_d" or son.get(k, 0) < 34 else []
        if k == "gefs" and son.get(k, 34) < 34:                           # `motor7g_sabah.gun_kosusu` 35 günü bütün olmayan GEFS'i almaz
            N.append("Koşu kesim saatinde yarımdı; ilk iki haftanın ayrıntılı analizinde kullanılmadı.")
            yok.append({"ad": "GEFS, en yeni koşu", "neden": "Kesim saatinde yarımdı; ilk iki haftanın ayrıntılı analizinde kullanılmadı. Sonraki günler önceki koşularla yazıldı."})
        if x := b.get("eksik"):
            N.append(f"{sum(x.values()) if all(isinstance(v, int) for v in x.values()) else len(x)} alanı inmedi.")
        L.append({"ad": ad, "kurum": kurum, "kosu": gn.yaz(t), "yayin": yayin.get(k), "yas_saat": round((kesim - t) / timedelta(hours=1), 1) if kesim else None, "uye": (q or {}).get("uye", uye), "son_gun": _kay(G.gun, son[k]) if G and k in son else (q or {}).get("son"), "eksik_gun": len(q["eksik"]) if q else None, "not": " ".join(filter(None, N))})
    A = sorted({KAYNAK[k][1] for k in TOPLULUK if kosu.get(k)}, key=("NCEP", "ECMWF").index)
    return L, yok, {"n": len(A), "ad": A, "metin": (f"Bağımsız kurum sayısı {len(A)}: {' ve '.join(A)}. " if A else "") + "IFS ile AIFS ikisi de ECMWF'nindir ve tek kurum sayılır; aynı modelin ardışık koşuları da ayrı kurum değildir."}


# --- güvenilirlik ---------------------------------------------------------------------------------------------

def guvenilirlik() -> list[dict]:
    """Beş uzaklık ve erken takip: depodaki sınama sonuçlarından. Sayılar burada yazılmaz, dosyadan okunur."""
    S, U, J, K = m.sinama(), _veri("ufuk7i")["birlesim"], _veri("ufuk7j")["puan"]["kilitli"], _veri("erken7k")
    s, kis = S["sistem_ec"], S["bilgi"]["ec"]
    pen = lambda h, i: "%{}–{}".format(*sorted(int(100 * next(x[1] for x in S["kayan"][h][t] if x[0] == i) + .5) for t in ("ec", "ecr")))
    kaz = lambda h, b: yuzde(100 * S["olasilik"][f"ec/{h}/{b}"]["takvime"]["ikisi"][0])
    yak = lambda b: f"{s[b]['gercek']} soğuk sistemin {tanesi(s[b]['yakalanan'])} yakalandı"
    bos = lambda b: f"{s[b]['ilan']} ilanın {tanesi(s[b]['yanlis'])} boşa çıktı"
    har = lambda a, p: yuzde(100 * U[a][p]["mse"][0])
    j = {q["pencere"]: q["mse"] for q in J if q["bolge"] == "harita" and q["alan"] == "z500"}
    ara = lambda q: f"%{sayi(q[0])} (%90 aralık {sayi(q[1])} ile {sayi(q[2])})"
    e = next(d for d in K["sinama"]["dilim"] if d["vade"] == "18–24")
    y = K["sinama"]["kis"]
    ec, i7 = f"{kis['kosu']} ECMWF tahmini, {kis['kis']} kışları", "GEFS'in geçmiş tahminleri, 2007–2020 kışları"
    return [
        {"aralik": "1–5. günler", "metin": f"En güvenilir bölüm. 1–7. günlerde geçmişte {yak('1-7')}, {bos('1-7')}. Takvim bilgisine göre hata, soğuk hava düzeninde {kaz('duzen', '1-7')}, İstanbul'un üstüne soğuk ulaşmasında {kaz('soguk', '1-7')} azaldı.", "kaynak": ec},
        {"aralik": "6–10. günler", "metin": f"İşe yarar ama güven her gün azalır. 5–11. günlerde hata, düzende {pen('duzen', 5)}, soğuğun ulaşmasında {pen('soguk', 5)} azaldı. Gün ve yer hâlâ kayabilir.", "kaynak": f"{ec}; {S['bilgi']['ecr']['kosu']} yeniden tahmin"},
        {"aralik": "11–14. günler", "metin": f"Beceri küçük. 9–15. günlerde hata, düzende {pen('duzen', 9)} azaldı. 8–14. günlerde {yak('8-14')} ({yuzde(100 * s['8-14']['rastgele_yakalama'])} kadarı rastgele de yakalanırdı), {bos('8-14')}. Olasılık yazılan son dilim budur.", "kaynak": ec},
        {"aralik": "15–21. günler", "metin": f"Olasılık yazılmaz; {yak('15-21')} ve takvimden iyi olduğu iki ayrı arşivde birden gösterilemedi. Hava haritalarında küçük bir kazanç var: 16–21. gün ortalamasında hata, 500 hPa'da {har('z500', 'h3')}, 850 hPa sıcaklığında {har('t850', 'h3')} azaldı.", "kaynak": f"{ec}; {i7}"},
        {"aralik": "22–35. günler", "metin": f"Yalnız eğilim izlenir. 22–28. günlerde {yak('22-28')}, 29–35. günlerde {s['29-35']['gercek']} sistemin {'hiçbiri yakalanamadı' if not s['29-35']['yakalanan'] else tanesi(s['29-35']['yakalanan']) + ' yakalandı'}. 500 hPa haritasında hata azalması 22–28. günlerde {ara(j['h4'])}, 29–35. günlerde {ara(j['h5'])}; sonuncusu kanıtlı değil.", "kaynak": f"{ec}; GEFS'in geçmiş tahminleri, 2014–2020 kışları"},
        {"aralik": "Erken sistem takibi", "metin": f"Deneysel ve sessizdir: uyarı, olasılık ve bildirim üretmez, ana tahmini değiştirmez. Türkiye'de 18–24 gün önceden {e['sistem']} soğuk sistemin {tanesi(e['yeni']['yakalanan'])} yakalandı, {e['yeni']['isaret']} işaretin {tanesi(e['yeni']['bosa'])} boşa çıktı. Haftalık yönteme üstünlüğü {'kanıtlandı' if K['gecti'] else 'kanıtlanamadı'}.", "kaynak": f"{K['sinama']['kosu']} GEFS yeniden tahmini, {y[0]}–{y[1]} kışları"},
    ]


# --- belge ----------------------------------------------------------------------------------------------------

def _eksikler(g: dict, M: dict | None, yok: list[dict]) -> list[dict]:
    L = list(yok)
    ekle = lambda ad, neden: L.append({"ad": ad, "neden": neden}) if ad not in {x["ad"] for x in L} else None
    for k, x in (g.get("adim") or {}).items():
        if k not in IC and isinstance(x, dict) and x.get("durum") not in ("tamam", None):
            ekle(ADIM.get(k, k), x.get("neden") or "Bu sabah tamamlanamadı.")
    for ad, k in (("15. günden sonrası", "y7j"), ("Erken sistem takibi", "y7k")):
        x = (g.get(k) or {}).get("adim") or {}
        if x.get("durum") not in ("tamam", None) or not g.get(k):
            ekle(ad, x.get("neden") or "Bu sabah hazırlanamadı.")
        for q in x.get("eksik") or []:
            if yok and q["ad"].split()[0] in ("GEFS", "IFS", "AIFS"):          # koşunun yokluğu kaynak satırında yazılı
                continue
            ekle(f"{ad}: {q['ad']}", q.get("neden") or "Bu sabah yok.")
    if "son_deniz_kar" in (x := (((g.get("indirme") or {}).get("blok") or {}).get("durum") or {})) and g.get("gun") and (x["son_deniz_kar"] or "") < _kay(g["gun"].gun, -7):
        ekle("Deniz sıcaklığı ve kar örtüsü", f"Ölçümler gecikti; {tarih(x['son_deniz_kar'])} değerleri kullanıldı." if x["son_deniz_kar"] else "Son on günün ölçümü yayımlanmamış.")
    if not M:
        ekle("Ayrıntılı analiz", "Bu sabah hazırlanamadı" + ("; yerine sabah raporu geçerli." if g.get("rapor") else "."))
    if not g.get("rapor"):
        ekle("Sabah raporu", "Bu sabah okunamadı.")
    if not g.get("snow"):
        ekle("Ana raporun kar bölümü", "Bu sabah okunamadı; kar olasılığı burada yazılmadı.")
    if not g.get("katalog"):
        ekle("Model haritaları", "Bu sabah hazırlanamadı.")
    return L


def _olcum(I: dict | None, O: dict | None) -> dict:
    I = I or {}
    b = I.get("bellek_mb")
    x = {"indirme_mb": round(I["bayt"] / 1e6) if I.get("bayt") is not None else None, "sure_sn": round(I["sn"]) if I.get("sn") is not None else None, "bellek_mb": max(b) if isinstance(b, list) else b}
    return x | {k: v for k, v in (O or {}).items() if v is not None}


def _boy(b: dict) -> int:
    return len(json.dumps(b, ensure_ascii=False, separators=(",", ":")).encode())


def kur(girdi: dict) -> dict:
    """`gunluk35/analiz` belgesi. Hata vermez; kurulamayan bölüm boş kalır."""
    g, G, hata = dict(girdi or {}), (girdi or {}).get("gun"), []

    def dene(ad, f, bos):
        try:
            return f()
        except Exception as e:                                            # bir bölümün bozuk girdisi belgeyi düşürmez
            print(f"ozet: {ad}: {type(e).__name__}: {e}", file=sys.stderr)
            hata.append({"ad": ad, "neden": "Bu bölüm hazırlanamadı; girdisi eksik ya da bozuk."})
            return bos

    sozluk = {k: v for k, v in g.items() if isinstance(v, dict)}
    gun = G.gun if G else next((sozluk[k]["gun"] for k in ("motor", "y7j", "rapor") if sozluk.get(k, {}).get("gun")), None)
    g = {k: (v if k == "gun" or isinstance(v, dict) else None) for k, v in g.items()}
    for k, ad in (("motor", "Ayrıntılı analiz"), ("y7j", "15. günden sonrası"), ("yj", None), ("y7k", "Erken sistem takibi"), ("rapor", "Sabah raporu")):      # başka günün belgesi bugünkü gibi gösterilmez
        if g.get(k) and g[k].get("gun") != gun:
            if ad:
                hata.append({"ad": ad, "neden": "Bu sabaha ait değil; kullanılmadı."})
            g[k] = None
    if g.get("snow") and gun and str(g["snow"].get("generated", ""))[:10] != gun:
        g["snow"] = None
        hata.append({"ad": "Ana raporun kar bölümü", "neden": "Bu sabaha ait değil; kullanılmadı."})
    M, y7j, snow = g.get("motor"), g.get("y7j"), g.get("snow")
    kesim = (M or {}).get("kesim") or (G.kesim if G else (y7j or {}).get("kesim"))
    B = {"sema": SEMA, "gun": gun, "surum": f"{gn.an(G.kesim if G else kesim):%Y%m%d-%H%M}" if G or kesim else None, "kesim": kesim, "uretim": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}"}
    donem = dene("15. günden sonrası", lambda: donemler((y7j or {}).get("donem"), g.get("yj")), [])
    karsi = dene("Yarınki karşılaştırmanın kaydı", lambda: kucuk(gun, M, y7j, snow), {"gun": gun})
    kaynak, yok, kurum = dene("Kaynak listesi", lambda: kaynaklar(G, M, g.get("indirme")), ([], [], None))
    B["ozet"] = dene("Günün özeti", lambda: ozetle(M, donem, g.get("rapor"), snow, gun), {"baslik": "", "satir": []})
    B["degisim"] = dene("Dünden bugüne", lambda: degisim(g, gun, karsi, M, y7j), {"onceki": None, "satir": []})
    B |= {"donem": donem, "hafta": dene("Takvim haftaları", lambda: donemler((y7j or {}).get("hafta"), g.get("yj")), []), "kaynak": kaynak, "kurum": kurum, "guvenilirlik": dene("Güvenilirlik", guvenilirlik, [])}
    E = dene("Eksikler", lambda: _eksikler(g, M, hata + yok), hata + yok)
    B |= {"eksik": list({x["ad"]: x for x in [*hata, *E]}.values()), "olcum": dene("Ölçümler", lambda: _olcum(g.get("indirme"), g.get("olcum")), {}), "karsi": karsi}
    for k in ("hafta", "karsi", "donem", "degisim"):                      # beklenmez: günlük boy ~25 KB
        if _boy(B) <= SINIR:
            break
        B[k] = {"onceki": None, "satir": []} if k == "degisim" else {"gun": gun} if k == "karsi" else []
        B["eksik"].append({"ad": k, "neden": "Belge sınırına sığmadı."})
    return B
