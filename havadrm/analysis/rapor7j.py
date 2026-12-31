"""7J dönem raporu: ölçülmüş sayılardan Türkçe cümle kuran kurallar. Hesap `araclar/ufuk7j.py`dedir; burada veri okunmaz, sayı üretilmez.

Kurallar
  Her iddia bir sayıya, yere ya da güne dayanır; dayanağı olmayan cümle kurulmaz, kanıt yetmiyorsa bu bir cümleyle yazılır.
  Pay, üyelerin (ya da üye günlerinin) payıdır; olasılık denmez. "Olağan" modelin aynı vadede, yılın aynı günlerinde geçmiş koşularda gösterdiği paydır.
  Genel meteoroloji bilgisi yazılmaz; bir gerekçe ancak ölçülen işaret onu gösterdiğinde söylenir.

    sorular(G) → [{"soru", "cevap", "kanit"}] sekiz soru, sabit sıra. G: `araclar.ufuk7j.donem_girdisi`
    izle_satir(...) → sözleşmedeki "izle" satırları
    motor_metni(M) → [cümle] temel ve geliştirilen tahminin bu dönemdeki farkı, kaynağı ve sınaması
"""
from __future__ import annotations

import re

from .senaryo7j import ALAN_AD, ALFA3, BIRIM, YONDEN, buyukluk, sayi as _sayi, tasinim_soz, yer
from .ufuk7i_senaryo import BASINC

SORU = ("Atmosfer şu anda hangi düzene doğru ilerliyor?", "Bunun fiziksel gerekçesi nedir?", "Ana senaryo hangisi?", "Alternatif senaryolar neler?", "Türkiye'ye sistem gelmesi için ne değişmeli?",
        "Sistemi batıya veya doğuya kaçırabilecek etkenler neler?", "Önümüzdeki 24–72 saatte hangi gelişmeleri izlemeliyiz?", "Önceki analizden ne değişti?")
AY = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
AD_K = {"sib_yuk": "güçlü Sibirya yükseği", "zonal": "zonal dolaşım", "meridyonal": "meridyonal dolaşım", "jet_kirilma": "jet akımı kırılması", "rossby": "belirgin Rossby dalga paketi", "vort_kay": "polar vorteks yer değiştirmesi", "vort_bol": "polar vorteks bölünmesi"}
ACIK = {"zonal dolaşım": "batıdan doğuya düz akış", "meridyonal dolaşım": "kuzeye ve güneye geniş salınan akış", "Rossby dalga paketi": "art arda belirgin sırt ve oluklar"}
YON = {"kuzey": "kuzeye", "kuzeydoğu": "kuzeydoğuya", "doğu": "doğuya", "güneydoğu": "güneydoğuya", "güney": "güneye", "güneybatı": "güneybatıya", "batı": "batıya", "kuzeybatı": "kuzeybatıya"}


# --- dil --------------------------------------------------------------------------------------------------

def sayi(x: float, n: int = 1, arti: bool = False) -> str:
    """`senaryo7j.sayi`; sıfıra yuvarlanan sayı işaretsiz yazılır."""
    return _sayi(x, n, arti and round(float(x), n) != 0)


_BIR = ("ı", "i", "si", "ü", "ü", "i", "sı", "si", "i", "u")               # yüzde 0..9: sıfırı, biri, ikisi ...
_ON = (None, "u", "si", "u", "ı", "si", "ı", "i", "i", "ı")
_BIR_AYR = ("dan", "den", "den", "ten", "ten", "ten", "dan", "den", "den", "dan")
_ON_AYR = (None, "dan", "den", "dan", "tan", "den", "tan", "ten", "den", "dan")
_BIR_YON = ("a", "e", "ye", "e", "e", "e", "ya", "ye", "e", "a")
_ON_YON = (None, "a", "ye", "a", "a", "ye", "a", "e", "e", "a")


def yuzde(p: float, hal: str = "") -> str:
    """%15; hal: "i" (%15'i), "inde" (%15'inde), "den" (%15'ten), "e" (%15'e). Ek, sayının okunuşuna uyar."""
    n = int(round(float(p), 6) + .5)                                     # yarım yukarı: ekrandaki yuvarlamayla aynı
    if not hal:
        return f"%{n}"
    b, o = n % 10, n // 10 % 10
    L = {"i": (_BIR, _ON, "ü"), "inde": (_BIR, _ON, "ü"), "den": (_BIR_AYR, _ON_AYR, "den"), "e": (_BIR_YON, _ON_YON, "e")}[hal]
    ek = L[0][b] if b or n == 0 else L[1][o] if o else L[2]
    return f"%{n}'{ek}" + ({"ı": "nda", "i": "nde", "u": "nda", "ü": "nde"}[ek[-1]] if hal == "inde" else "")


def _unlu(k: str) -> str:
    return next(c for c in reversed(k.lower().replace("i̇", "i")) if c in "aeıioöuüâ")


def yerde(ad: str) -> str:
    """Yer adının bulunma hali: Grönland'da, Baltık'ta, Kuzey Denizi'nde, İzlanda çevresinde, Rusya'nın batısında."""
    if ad.endswith(")"):                                                  # Kara Denizi (Sibirya)
        a, b = ad.split(" (", 1)
        return f"{yerde(a)} ({b}"
    son = ad.split()[-1]
    kal = _unlu(son) in "aıou"
    if son[0].islower():
        return ad + ("nda" if kal else "nde")
    if son in ("Denizi", "Yarımadası", "Dağları", "Adaları"):
        return ad + ("'nda" if kal else "'nde")
    return f"{ad}'{'t' if son[-1] in 'fstkçşhp' else 'd'}{'a' if kal else 'e'}"


def gun(g: str, hal: str = "") -> str:
    """"2027-01-12" → "12 Ocak"; hal "de": "12 Ocak'ta", "e": "12 Ocak'a"."""
    a = AY[int(g[5:7]) - 1]
    if hal == "e":
        return f"{int(g[8:10])} {a}'{'a' if _unlu(a) in 'aıou' else 'e'}"
    return f"{int(g[8:10])} {a}" + ("'" + ("t" if a[-1] in "fstkçşhp" else "d") + ("a" if _unlu(a) in "aıou" else "e") if hal else "")


def aralik(a: str, b: str) -> str:
    """"15–21 Ocak", "27 Ocak–2 Şubat" """
    return gun(a) if a == b else f"{int(a[8:10])}–{gun(b)}" if a[5:7] == b[5:7] else f"{gun(a)}–{gun(b)}"


def buyuk(t: str) -> str:
    return t[:1].replace("i", "İ").upper() + t[1:]


def ve(L: list[str]) -> str:
    return L[0] if len(L) == 1 else ", ".join(L[:-1]) + " ve " + L[-1] if L else ""


def rejim_adi(tur: str, ad: str) -> str:
    return AD_K.get(tur, ad)


def tamlayan(ad: str) -> str:
    """Ural blokajının, Akdeniz siklonunun, zonal dolaşımın."""
    u = {"a": "ı", "e": "i", "o": "u", "ö": "ü", "â": "ı"}.get(_unlu(ad), _unlu(ad))
    return ad + ("n" if ad[-1] in "aeıioöuü" else "") + u + "n"


def normalden(x: float, alan: str) -> str:
    """"normalin 73 m altında" """
    return "normal düzeyde" if round(abs(x), 0 if alan == "z500" else 1) == 0 else f"normalin {buyukluk(x, alan)} {'üstünde' if x > 0 else 'altında'}"


def pay_soz(p: float, n: float) -> str:
    return f"{yuzde(p)} (modelin olağanı {yuzde(n)})"


def boylam(lo: float) -> str:
    return "sıfır boylamında" if abs(lo) < .5 else f"{sayi(abs(lo), 0)}° {'batıda' if lo < 0 else 'doğuda'}"


def aralikli(d: dict, alan: str = "t850", n: int | None = None) -> str:
    """{"deger", "p10", "p90"} → "+0,9 °C (on gidişten sekizi −3,0 ile +5,1 °C arasında)" """
    n = (0 if alan == "z500" else 1) if n is None else n
    return f"{sayi(d['deger'], n, True)} {BIRIM[alan]} (on gidişten sekizi {sayi(d['p10'], n, True)} ile {sayi(d['p90'], n, True)} {BIRIM[alan]} arasında)"


def acikla(t: str) -> str:
    """Metindeki ilk geçişinde terimin yanına ayraç içinde açıklaması yazılır."""
    for k, a in ACIK.items():
        t = re.sub(rf"({k[0]}|{buyuk(k[0])}){re.escape(k[1:])}(?!\w)", lambda m: f"{m.group(0)} ({a})", t, count=1)
    return t


# --- sekiz soru -------------------------------------------------------------------------------------------

def _s1(G: dict) -> dict:
    R = G["rejim"]
    cok, az = ([x for x in R if x["ayrik"] and (x["pay"] > x["normal"]) == u] for u in (True, False))
    cok, az = sorted(cok, key=lambda x: -x["z"]), sorted(az, key=lambda x: x["z"])
    liste = lambda L: "; ".join(f"{rejim_adi(x['tur'], x['ad'])} {yuzde(x['pay'])}, olağanı {yuzde(x['normal'])}" for x in L)
    D = sorted((x for x in R if x.get("once") is not None and abs(round(x["pay"]) - round(x["once"])) >= 10), key=lambda x: -abs(x["pay"] - x["once"]))
    ok = lambda x: f"{G['onceki_ad']} günlerine göre {yuzde(x['once'], 'den')} {yuzde(x['pay'], 'e')} {'çıkıyor' if x['pay'] > x['once'] else 'iniyor'}"
    L, son = [], D[0] if D else None
    if cok:
        L.append(f"{buyuk(ve([rejim_adi(x['tur'], x['ad']) for x in cok]))} öne çıkıyor: üye günlerindeki pay {'; '.join(pay_soz(x['pay'], x['normal']) for x in cok)}, modelin olağan oynaklığını aşıyor.")
        if az:
            L.append(f"Olağandan seyrek: {liste(az)}.")
    elif az:
        L.append(f"Belirgin bir düzen kurulmuyor. Üye günlerinde olağandan seyrek görülenler: {liste(az)}.")
    elif son and son["pay"] > son["once"] and son["pay"] - son["normal"] >= 5:
        L.append(f"{buyuk(rejim_adi(son['tur'], son['ad']))} yönünde zayıf bir eğilim var: payı {ok(son)}, olağanı {yuzde(son['normal'])}. Fark olağan oynaklık içinde; izlenen {len(R)} düzenin hiçbiri olağandan güvenle ayrılmıyor.")
        son = None
    else:
        L.append(f"Üyeler belirgin bir düzende birleşmiyor; izlenen {len(R)} düzenin hiçbirinin payı modelin olağanından ayırt edilemiyor.")
    if son:
        y = "" if son["ayrik"] else "; olağan düzeyin içinde" if abs(son["pay"] - son["normal"]) < 8 else f"; olağanı {yuzde(son['normal'])}, fark olağan oynaklık içinde"
        L.append(f"En çok değişen {rejim_adi(son['tur'], son['ad'])}: {ok(son)}{y}.")
    g = sorted(R, key=lambda x: -x["pay"])[:4]
    K = [f"En sık görülen düzenler (üye günlerinin payı): {', '.join(rejim_adi(x['tur'], x['ad']) + ' ' + pay_soz(x['pay'], x['normal']) for x in g)}."]
    K.append(f"{G['uye']} üye sayıldı; {len(R)} düzen birlikte sınandı, ayırt edilen farklarda yanlış bulgu payı en çok %10.")
    if G.get("istanbul"):
        K.append(f"İstanbul'da 850 hPa sıcaklığının normalden farkı {aralikli(G['istanbul']['t850n'])}.")
    return {"cevap": acikla(" ".join(L)), "kanit": K}


def _eksen(h: dict) -> dict | None:
    E = [e for e in h["eksen"] if -60 <= e["lo"] <= 60]
    return max(E, key=lambda e: e["guc"]) if E else None


def _hpa(m: dict) -> float:
    """Merkezin haritada okunan basıncı; haritada karşılığı yoksa üyelerin ham bileşiğindeki."""
    return (m.get("harita") or m)["hpa"]


ZAYIF = 1013                                                             # hPa: kapalı alçağın merkezi bunun üstündeyse yalnız çevresinden düşüktür


def _merkez_soz(m: dict) -> str:
    """"alçak basınç 985 hPa"; 1013 hPa üstündeki alçak için "çevresinden biraz düşük basınç (1017 hPa)"."""
    h = sayi(_hpa(m), 0)
    return f"yüksek basınç {h} hPa" if m["tur"] == "Y" else f"alçak basınç {h} hPa" if _hpa(m) < ZAYIF else f"çevresinden biraz düşük basınç ({h} hPa)"


def _s2(G: dict) -> dict:
    h, L, K = G["fizik"], [], []
    e, j, z = _eksen(h), h["jet"], h["rezerv"]
    gf = j["guneyli_fark"]
    if e:
        t = "sırtının" if e["tur"] == "sırt" else "oluğunun"
        k, dg = e.get("kayma"), e.get("guc_degisim")
        har = [] if k is None else [f"{sayi(abs(k), 0)}° {'batıya' if k < 0 else 'doğuya'} kaydı" if abs(k) >= 2.5 else "yerinde kaldı"]
        har += [f"{abs(dg)} m {'güçlendi' if dg > 0 else 'zayıfladı'}"] if dg and abs(dg) >= 5 else []
        L.append(f"500 hPa {t} ekseni {boylam(e['lo'])}, {'Atlantik üstünde' if e['lo'] <= -12 else yerde(yer(e['la'], e['lo']))}" + (f"; {G['onceki_ad']} günlerine göre {ve(har)}" if har else "") + ".")
        bati = e["tur"] == "sırt" and -35 <= e["lo"] <= 20 or e["tur"] == "oluk" and 25 <= e["lo"] <= 60
        if gf <= -1:
            L.append(f"Balkanlar ile Türkiye'nin kuzeyinde akış olağandan {sayi(-gf, 1)} m/s daha kuzeyli" + (f": {'sırtın doğu' if e['tur'] == 'sırt' else 'oluğun batı'} yanı bu bölgeye düşüyor." if bati else "."))
        elif gf >= 1:
            L.append(f"Balkanlar ile Türkiye'nin kuzeyinde akış olağandan {sayi(gf, 1)} m/s daha güneyli; soğuk havanın güneye inmesini desteklemiyor.")
        else:
            L.append(f"Bu, havayı kuzeyden Türkiye'ye yöneltmeye yetmiyor: Balkanlar ile Türkiye'nin kuzeyinde akış olağandan yalnız {sayi(abs(gf), 1)} m/s daha {'kuzeyli' if gf < 0 else 'güneyli'}." if abs(gf) >= .05 else "Balkanlar ile Türkiye'nin kuzeyinde akışın kuzeyli bileşeni olağan düzeyde; soğuk hava Türkiye'ye yöneltilmiyor.")
    d = z["eksi5_enlem"] - z["eksi5_normal"] if z.get("eksi5_enlem") is not None else None
    if d is not None:
        c = f"850 hPa'daki −5 °C sınırı 20–45° doğuda {sayi(z['eksi5_enlem'], 1)}° kuzeyde, olağan yeri {sayi(z['eksi5_normal'], 1)}°"
        L.append(f"{c}: soğuk hava olağan yerinden {sayi(abs(d), 1)}° {'kuzeyde kalıyor' if d > 0 else 'güneye iniyor'}." if abs(d) >= 1.5 else f"{c}: soğuk havanın sınırı olağan yerinde.")
    K.append(f"Balkanlar ile Türkiye'nin kuzeyinde 500 hPa akışı {YONDEN[j['yon']]}, {sayi(j['hiz'], 0)} m/s; olağanı {YONDEN[j['yon_normal']]}, {sayi(j['hiz_normal'], 0)} m/s.")
    M = [m for m in h["merkez"] if m["pay"] >= 50 and not m["yuksek_yer"] and m.get("degisim_hpa") is not None and -45 <= m["lo"] <= 70]
    if M:
        m = max(M, key=lambda m: abs(m["degisim_hpa"]))
        if abs(m["degisim_hpa"]) >= 2:
            K.append(f"{yerde(m['ad'])} {_merkez_soz(m)}; {G['onceki_ad']} günlerine göre {sayi(abs(m['degisim_hpa']), 1)} hPa {'yükseldi' if m['degisim_hpa'] > 0 else 'düştü'}, merkez üyelerin {yuzde(m['pay'], 'inde')} var.")
    K.append(f"En soğuk sapma {yerde(z['ad'])}, {sayi(z['sapma'], 1, True)} °C; burada soğuk rezervi üyelerin {yuzde(z['pay'], 'i')} gösteriyor." if z["sapma"] <= -1 else f"Üyelerin ortalamasında normalden 1 °C soğuk bir bölge bile yok (en düşüğü {sayi(z['sapma'], 1)} °C, {yerde(z['ad'])}): üyeler soğuk havanın yerinde anlaşmıyor.")
    t = h["tasinim"]
    K.append(f"Türkiye'de 850 hPa taşınımı {tasinim_soz(t['turkiye'], t.get('gercek_pay'))}; Balkanlar'da güçlü soğuk taşınımı üye günlerinin {yuzde(t['balkan']['soguk_gun'], 'inde')}, olağanı {yuzde(t['balkan']['soguk_normal'])}.")
    dz = h["deniz"]
    K.append(f"Akdeniz'de kapalı alçak üye günlerinin {yuzde(dz['siklon_gun'], 'inde')}, olağanı {yuzde(dz['siklon_normal'])}; Karadeniz'in denizden beslenen yağışa uygun olduğu üye günleri {yuzde(dz['deniz_etkisi'])}, olağanı {yuzde(dz['deniz_etkisi_normal'])}." if dz.get("deniz_etkisi") is not None else f"Akdeniz'de kapalı alçak üye günlerinin {yuzde(dz['siklon_gun'], 'inde')}, olağanı {yuzde(dz['siklon_normal'])}.")
    return {"cevap": " ".join(L), "kanit": K}


OLAGANDAN = 3                                                            # puan: soğuk payı olağanı bundan az aşıyorsa Türkiye'ye "soğuk" denmez


def gorunen_ad(ad: str, t: dict) -> str:
    """Senaryonun ekrandaki adı. Donmuş ad kuralı küme ortalamasına bakar; ad Türkiye'ye soğuk derken üyelerde soğuk ulaşma payı olağan kalıyorsa bu yalnız serinliktir. t: `guzergah.turkiye` {pay, normal}."""
    if t["pay"] >= t["normal"] + OLAGANDAN:
        return ad
    return re.sub(r"(Balkanlar ve )?Türkiye soğuk", lambda m: ("Balkanlar soğuk, " if m[1] else "") + "Türkiye normalden biraz serin", ad)


def turkiye_soz(x: dict) -> str:
    g = x["guzergah"]["turkiye"]
    return f"Türkiye'ye soğuk ulaşan üye payı {pay_soz(g['pay'], g['normal'])}" + {1: ", olağandan çok", -1: ", olağandan az", 0: ""}[g["belirgin"]]


def _s3(G: dict) -> dict:
    S = G["senaryo"]
    if not S:
        c = "Üyeler ayrı senaryolara bölünmüyor; bu dönem için ana senaryo yazılamaz."
        if G.get("istanbul"):
            c += f" Bütün üyelerle İstanbul'da 850 hPa sıcaklığının normalden farkı {aralikli(G['istanbul']['t850n'])}."
        return {"cevap": c + f" {turkiye_soz(G['fizik'])}.", "kanit": ([f"Kümeleme yeniden örneklemede tutmadı: en iyi bölünmenin yinelenmesi {sayi(max(G['obek']['yinelenme'].values()), 2)}, aranan en az {sayi(G['obek']['sinir'], 1)}."] if G.get("obek") else []) if not G.get("obek") or max(G["obek"]["yinelenme"].values()) < G["obek"]["sinir"] else ["İki parçaya bölünme sınırda kaldı; tek küme seçildi."]}
    a = S[0]
    yakin = len(S) > 1 and round(100 * a["pay"]) - round(100 * S[1]["pay"]) < 10
    c = f"“{a['ad']}”, üyelerin {yuzde(100 * a['pay'], 'i')}. {turkiye_soz(a)}."
    if a.get("istanbul"):
        c += f" İstanbul'da 850 hPa sıcaklığının normalden farkı {aralikli(a['istanbul']['t850n'])}."
    ort = a["guzergah"]["turkiye"].get("ortalama")
    if ort is not None and ("Türkiye" not in a["ad"] or "serin" in a["ad"]):
        c += f" Türkiye ortalamasında bu fark {sayi(ort, 1, True)} °C" + (", normale yakın." if abs(ort) < 1 else ".")
    if yakin:
        c += f" İkinci senaryo {yuzde(100 * S[1]['pay'])} ile çok yakın; bu yüzden açık bir önde giden yok."
    K = [ozellik(a, G["onceki_ad"])]
    o = G.get("obek") or {}
    if o.get("ayrik") is False and o.get("p") is not None:
        K.append(f"Üyeler kesin çizgilerle ayrılmıyor: bu kadar bölünme rastlantıyla da çıkabilirdi (p = {sayi(o['p'], 2)}). Senaryolar, sürekli bir yayılımın farklı yönleridir.")
    if o.get("sinirda"):
        K.append(f"Senaryo sayısı kesin değil; {' ya da '.join(str(k) for k in o['sinir_k'])} olabilir.")
    K.append(f"En iyi tahmin haritası tek senaryonun değil, bütün üyelerin haritasıdır; ana senaryo {a['uye_sayisi']} üyeden oluşuyor.")
    return {"cevap": c, "kanit": [k for k in K if k]}


def ozellik(x: dict, once: str) -> str:
    """Bir senaryonun adını veren basınç sapması, en belirgin merkezi, ekseni ve akışı; hepsi kendi üyelerinin bileşiğinden."""
    P = []
    for q in BASINC:                                                      # ad normalden farkı anlatır; sayısı da öyle yazılır
        o = next((o for o in x.get("olcu") or [] if o["tur"] == "yer basıncı" and o["kutu"] == q[0]), None)
        soz = q[2 if o["sapma"] > 0 else 3] if o else ""
        if o and soz.lower() in x["ad"].lower():
            P.append(f"{soz.rsplit(' ', 2)[0]} basınç normalden {sayi(abs(o['sapma']), 1)} hPa {'yüksek' if o['sapma'] > 0 else 'düşük'}")
    M = [m for m in x["merkez"] if m["pay"] >= 50 and not m["yuksek_yer"] and m["lo"] <= 70 and m.get("belirgin")]
    for t in "YA":
        Q = [m for m in M if m["tur"] == t]
        if Q:
            m = max(Q, key=lambda m: m["belirgin"])
            P.append(f"{yerde(m['ad'])} {_merkez_soz(m)}")
    e = _eksen(x)
    if e:
        P.append(f"{boylam(e['lo'])} {'sırt' if e['tur'] == 'sırt' else 'oluk'}")
    j = x["jet"]
    P.append(f"Balkanlar'ın kuzeyinde {YONDEN[j['yon']]} akış" + (f" (olağandan {sayi(abs(j['guneyli_fark']), 1)} m/s daha {'kuzeyli' if j['guneyli_fark'] < 0 else 'güneyli'})" if abs(j["guneyli_fark"]) >= 1 else ""))
    return f"“{x['ad']}”: {', '.join(P)}."


def _s4(G: dict) -> dict:
    S = G["senaryo"]
    if len(S) < 2:
        g = G["fizik"]["guzergah"]
        p = {"italya": "İtalya", "balkanlar": "Balkanlar", "kafkasya": "Kafkasya"}
        return {"cevap": f"Ayrı bir alternatif senaryo çıkmadı. Belirsizlik üyelerin yayılımında: soğuk, üyelerin {yuzde(g['turkiye']['pay'], 'inde')} Türkiye'ye, " + ", ".join(f"{yuzde(g[k]['pay'], 'inde')} {ad if k != 'balkanlar' else ad}'{'ya' if k != 'balkanlar' else 'a'}" for k, ad in p.items()) + " ulaşıyor.",
                "kanit": [f"Olağan paylar: Türkiye {yuzde(g['turkiye']['normal'])}, " + ", ".join(f"{ad} {yuzde(g[k]['normal'])}" for k, ad in p.items()) + "."]}
    L = []
    for x in S[1:]:
        g = x["guzergah"]["turkiye"]
        L.append(f"“{x['ad']}” ({yuzde(100 * x['pay'])}): Türkiye'ye soğuk ulaşan pay {yuzde(g['pay'])}" + (f", İstanbul'da 850 hPa {sayi(x['istanbul']['t850n']['deger'], 1, True)} °C ({sayi(x['istanbul']['t850n']['p10'], 1, True)} … {sayi(x['istanbul']['t850n']['p90'], 1, True)})" if x.get("istanbul") else "") + ".")
    en = max(S, key=lambda x: x["guzergah"]["turkiye"]["pay"])
    t = sorted(x["guzergah"]["turkiye"]["pay"] for x in S)
    ist = [x["istanbul"]["t850n"]["deger"] for x in S if x.get("istanbul")]
    if t[-1] - t[0] >= 15:
        es = [x for x in S if x is en or t[-1] - x["guzergah"]["turkiye"]["pay"] < 5]
        L.append(f"Türkiye'ye soğuğun en çok ulaştığı {'seçenekler' if len(es) > 1 else 'seçenek'} {ve([f'“{x['ad']}”' for x in es])}.")
    elif t[-1] - t[0] >= 5:
        L.append(f"Türkiye'ye soğuk ulaşma payı senaryolarda {yuzde(t[0])} ile {yuzde(t[-1])} arasında; bu kadar üyeyle fark kesin değil.")
    elif ist and max(ist) - min(ist) >= 1:
        L.append(f"Türkiye'ye soğuk ulaşma payı senaryolarda birbirine yakın; İstanbul'da 850 hPa sıcaklığının normalden farkı ise {sayi(min(ist), 1, True)} ile {sayi(max(ist), 1, True)} °C arasında.")
    else:
        L.append("Türkiye'ye soğuk ulaşma payı bakımından senaryolar birbirine yakın.")
    return {"cevap": " ".join(L), "kanit": [ozellik(x, G["onceki_ad"]) for x in S[1:]]}


def _degismeli(y: dict) -> str:
    """Gereken değişimin yönü: "Batı Rusya'da 850 hPa seviyesi soğumalı" """
    art = y["bu"] > y["obur"]
    return f"{yerde(y['ad'])} " + (f"850 hPa seviyesi {'ısınmalı' if art else 'soğumalı'}" if y["alan"] == "t850" else f"{ALAN_AD[y['alan']]} {'artmalı' if art else 'düşmeli'}")


G5 = ("ulaşan ve ulaşmayan üyelerin", "Türkiye'nin en soğuk kaldığı üyelerle öbür üyelerin")


def _s5(G: dict) -> dict:
    q, g = G["gerekli"], G["fizik"]["guzergah"]["turkiye"]
    ceyrek = q.get("tanim") == "ceyrek"                                      # ulaşan üye az: Türkiye'nin en soğuk kaldığı çeyrek karşılaştırılır
    pay = f"Şu anda üyelerin {yuzde(g['pay'], 'inde')} soğuk Türkiye'ye ulaşıyor, modelin olağanı {yuzde(g['normal'])}."
    if q.get("neden") or not q.get("anlamli") or not q.get("yer"):
        return {"cevap": f"{pay} Hangi değişikliğin gerektiği söylenemiyor: " + ("iki grubun haritaları bütün olarak ayrılıyor, ama tek başına güvenle gösterilebilen bir yer yok." if q.get("anlamli") else f"{G5[ceyrek]} haritaları şansla açıklanabilecek kadar benzer." if not q.get("neden") or q.get("p") else f"{q['neden'][0].lower() + q['neden'][1:]}"), "kanit": ["Karşılaştırılan üyeler: " + (f"Türkiye'nin en soğuk kaldığı {q['n'][0]}, öbür {q['n'][1]}" if ceyrek else f"{q['n'][0]} ulaşan, {q['n'][1]} ulaşmayan") + f" (p = {sayi(q['p'], 3)}; aranan en çok {sayi(ALFA3, 3)})."] if q.get("p") is not None else []}
    y = q["yer"][0]
    bu = f"Türkiye'nin en soğuk kaldığı {q['n'][0]} üyede" if ceyrek else f"soğuğun ulaştığı {q['n'][0]} üyede"
    ob = f"ana senaryonun {'öbür' if ceyrek else 'ulaşmayan'} {q['n'][1]} üyesinde" if G["senaryo"] else f"öbür {q['n'][1]} üyede"
    c = f"{_degismeli(y)}: orası, dönemden hemen önceki {aralik(*q['gunler'])} günlerinde, {bu} {normalden(y['bu'], y['alan'])}, {ob} {normalden(y['obur'], y['alan'])}. {pay}"
    K = [f"{_degismeli(z)} ({normalden(z['bu'], z['alan'])}; öbür grupta {normalden(z['obur'], z['alan'])})." for z in q["yer"][1:]]
    return {"cevap": c, "kanit": K + [f"İki grubun haritaları rastgele ayrılmış gruplardan farklı (p = {sayi(q['p'], 3)}). Birlikte görülen farktır; neden olduğu ayrıca sınanmadı."]}


def _s6(G: dict) -> dict:
    k, L, K = G["kacis"], [], []
    u = k["uye"]
    for yon, ad, soz, nere in (("bati", "Batıya", "İtalya ya da Balkanlar'da", "batıda"), ("dogu", "Doğuya", "Kafkasya'da", "Kafkasya'da")):
        q = k[yon]
        if q.get("anlamli") and q.get("yer"):
            y = q["yer"][0]
            gn = f", dönemden hemen önceki {aralik(*q['gunler'])} günlerinde," if q.get("gunler") else ""
            L.append(f"Soğuk {nere} kaldığında birlikte görülen: {yerde(y['ad'])} {ALAN_AD[y['alan']]}{gn} soğuğun yalnız {soz} kaldığı {q['n'][0]} üyede {normalden(y['bu'], y['alan'])}, Türkiye'ye ulaşan {q['n'][1]} üyede {normalden(y['obur'], y['alan'])}.")
            K += [f"Soğuk {nere} kaldığında ikinci işaret: {yerde(z['ad'])} {ALAN_AD[z['alan']]}, {normalden(z['bu'], z['alan'])}; ulaşan üyelerde {normalden(z['obur'], z['alan'])}." for z in q["yer"][1:]]
            K.append(f"İki grubun haritaları rastgele ayrılmış gruplardan farklı (p = {sayi(q['p'], 3)}; aranan en çok {sayi(ALFA3, 3)}). Birlikte görülen farktır; neden olduğu ayrıca sınanmadı.")
        elif q.get("anlamli"):
            L.append(f"{ad} kaçış için tek bir yer gösterilemiyor: soğuğun yalnız {soz} kaldığı {q['n'][0]} üyenin haritası ulaşan üyelerinkinden bütün olarak ayrılıyor (p = {sayi(q['p'], 3)}), ama güvenle gösterilebilen bir yer yok.")
        elif q.get("p") is not None:
            L.append(f"{ad} kaçış için yer gösterilemiyor: soğuğun yalnız {soz} kaldığı {q['n'][0]} üyenin haritası, ulaşan üyelerinkinden güvenle ayrılmıyor (p = {sayi(q['p'], 3)}; aranan en çok {sayi(ALFA3, 3)}).")
        else:
            L.append(f"{ad} kaçış karşılaştırılamadı: gruplarda {u[yon]} ve {u['turkiye']} üye var, en az 8 gerekiyor.")
    K.append(f"Üyelerin dağılımı: soğuk Türkiye'ye ulaşıyor {u['turkiye']}, yalnız batıda kalıyor {u['bati']}, yalnız Kafkasya'da kalıyor {u['dogu']}, " + (f"Türkiye'ye uğramadan iki yana da iniyor {u['ikisi']}, " if u.get("ikisi") else "") + f"dört bölgeye de inmiyor {u['hicbiri']}; toplam {sum(u.values())} üye.")
    return {"cevap": " ".join(L), "kanit": K}


def _s7(G: dict) -> dict:
    d, a = G["duyarlilik"], G["ayrisma"]
    sinandi = d["capraz"]["r"] is not None                                # dönemi tek koşu kapsıyorsa dışarıda bırakılacak koşu yoktur
    r = f"bağıntı {sayi(d['capraz']['r'], 2)}" if sinandi else ""
    if not sinandi:
        c = f"İlk 72 saatin bu dönemin Türkiye sonucuna etkisi sınanamadı: dönemi yalnız {d['capraz']['uye']} üye kapsıyor."
    elif d["gecti"]:
        c = f"İlk üç günde bu dönemin Türkiye sonucunu ayıran yerler var ({r}); haritadaki işaretlere bakılmalı."
    else:
        c = f"İlk 72 saatte bu dönemin Türkiye sonucunu ayıran bir yer bulunamadı ({r}); kısa vadeli bir gelişmeye bakıp {aralik(G['ilk'], G['son'])} için sonuç çıkarılmamalı."
    if a.get("d"):                                                        # yer yalnız dönemden önceki ve Türkiye dışındaki farkta söylenir
        yer_ = a.get("bolge") and a["tarih"] < G["ilk"] and not (30 <= a.get("la", 60) <= 47.5 and 20 <= a.get("lo", 0) <= 50)
        c += f" Üye grupları tahminde ancak {'dönemin içinde, ' if a['tarih'] >= G['ilk'] else ''}{gun(a['tarih'], 'de')} ({a['d']}. gün) birbirinden ayrılıyor" + (f"; o günkü en güçlü fark {yerde(a['bolge'])}" if yer_ else "") + ". Bu, bugün izlenecek bir işaret değildir."
    else:
        c += " Üye grupları daha sonra da güvenle ayrılmıyor."
    return {"cevap": c, "kanit": ([] if not sinandi else [f"{d['capraz']['uye']} üyede çapraz sınama: ilk üç günün alanlarından kurulan kestirim, üyelerin dönem sonucunu {'şanstan iyi tuttu' if d['gecti'] else 'tutmadı'} (p = {sayi(d['capraz']['p'], 2)}; öğrenilen üyelerde bağıntı {sayi(d['capraz']['r_ogrenme'], 2)} görünüyordu)."]) + ([f"İlk 72 saatte beklenenler: {ve(G['erken'])}."] if G.get("erken") else [])}


def _yon_soz(q: dict, ad: str) -> str:
    return f"{ad} {yuzde(q['eski'], 'den')} {yuzde(q['yeni'], 'e')} {'çıktı' if q['yeni'] > q['eski'] else 'indi'}"


def _s8(G: dict) -> dict:
    o = G["onceki"]
    if o.get("neden"):
        return {"cevap": o["neden"], "kanit": []}
    L = [f"{o['eski_ad']} analizinde aynı günler {o['vade'][0]}–{o['vade'][1]}. güne düşüyordu." if o["tur"] == "gun" else f"Daha eski bir analiz kaydı yok; yerine bu analizin içindeki {o['yeni_ad']} ve {o['eski_ad']} GEFS koşuları karşılaştırıldı ({o['n'][0]} ve {o['n'][1]} üye)."]
    t = o["guzergah"]["turkiye"]
    ay = lambda q: abs(q["z"]) >= 1.96
    kim = "Türkiye'ye soğuk ulaşan üye payı" + ("" if o["tur"] == "kosu" or round(t["yeni"]) == G["fizik"]["guzergah"]["turkiye"]["pay"] else " yalnız GEFS üyeleriyle")
    if round(t["yeni"]) == round(t["eski"]):
        L.append(f"{kim} {yuzde(t['yeni'])}, değişmedi.")
    else:
        L.append(f"{_yon_soz(t, kim)}; " + ("fark olağan oynaklığı aşıyor." if ay(t) else "fark olağan oynaklık içinde."))
    q = o["ortalama"]
    sic = f"Türkiye üstünde 850 hPa sıcaklığının normalden farkı {sayi(q['eski'], 1, True)} °C'den {sayi(q['yeni'], 1, True)} °C'ye {'yükseldi' if q['yeni'] > q['eski'] else 'indi'}" if round(q["yeni"], 1) != round(q["eski"], 1) else f"Türkiye üstünde 850 hPa sıcaklığının normalden farkı {sayi(q['yeni'], 1, True)} °C, değişmedi"
    if ay(q):
        L.append(f"{sic}; bu, olağan oynaklığı aşıyor.")
    R = [x for x in o["rejim"] if x["ayrik"]]
    B = {"italya": "İtalya", "balkanlar": "Balkanlar", "kafkasya": "Kafkasya"}
    Y = [_yon_soz(o["guzergah"][k], ad) for k, ad in B.items() if ay(o["guzergah"][k]) and round(o["guzergah"][k]["yeni"]) != round(o["guzergah"][k]["eski"])]
    if R:
        L.append(f"Düzenlerde belirgin değişim: {'; '.join(_yon_soz(x, rejim_adi(x['tur'], x['ad'])) for x in R[:3])}.")
    if Y:
        L.append(f"Soğuk ulaşan pay: {'; '.join(Y)}.")
    if not R and not Y:
        L.append("Düzenlerde ve öbür güzergâhlarda güvenle söylenebilecek bir değişim yok.")
    K = [] if ay(q) else [f"{sic} (üye ortalaması; olağan oynaklık içinde)."]
    if not all(ay(x) for x in o["guzergah"].values()):
        K.append(f"Öbür güzergâhlar, eskiden yeniye: {', '.join(ad + ' ' + yuzde(o['guzergah'][k]['eski']) + ' → ' + yuzde(o['guzergah'][k]['yeni']) for k, ad in B.items())}.")
    if o.get("harita"):
        K += [f"{buyuk(ALAN_AD[a])} haritası iki analiz arasında ortalama {buyukluk(x['rms'], a)} değişti; İstanbul'da normalden fark {sayi(x['istanbul'][0], 0 if a == 'z500' else 1, True)} {BIRIM[a]} iken {sayi(x['istanbul'][1], 0 if a == 'z500' else 1, True)} {BIRIM[a]} oldu (iki günde de {'temel' if x.get('motor') == 'eski' else 'geliştirilen'} tahmin)." for a, x in o["harita"].items() if a != "msl"]
    if o.get("not"):
        K.append(o["not"])
    return {"cevap": " ".join(L), "kanit": K}


def sorular(G: dict) -> list[dict]:
    return [{"soru": s} | f(G) for s, f in zip(SORU, (_s1, _s2, _s3, _s4, _s5, _s6, _s7, _s8))]


def izle_satir(gidis: list[dict], simdi: list[dict], konum: dict, gelisme: list[dict], gun0, n: int = 4) -> list[dict]:
    """İlk üç günün izlenecekleri: kurulması ya da çözülmesi beklenen düzenler, sonra üyelerin birleştiği en büyük değişimler. konum {tur: (la, lo)}; gun0(d) → tarih."""
    out, var = [], {x["tur"]: x["var"] for x in simdi}
    for g in gidis:
        for k, soz in (("olusum", "kurulması"), ("cozulme", "çözülmesi")):
            q = g.get(k)
            if not q or q["d"] > 3 or bool(var.get(g["tur"])) == (k == "olusum"):
                continue
            G = [x for x in g["gun"] if x["d"] <= 3]
            x = (max if k == "olusum" else min)(G, key=lambda x: x["pay"])
            once = next((y.get("once") for y in simdi if y["tur"] == g["tur"]), None)
            is_ = f"{tamlayan(rejim_adi(g['tur'], g['ad']))} {'yeniden ' if once and k == 'olusum' else ''}{soz}"
            ort = x["pay"] if k == "olusum" else 100 - x["pay"]
            y = {"tur": g["tur"], "ne": buyuk(is_), "kisa": f"{is_} ({gun(x['tarih'], 'de')} üyelerin {yuzde(x['pay'], 'inde')} var)" if x["pay"] >= .5 else f"{is_} ({gun(x['tarih'], 'de')} hiçbir üyede yok)", "gun": sorted((q["d"], x["d"])),
                 "esik": f"{gun(x['tarih'], 'de')} " + (f"üyelerin {yuzde(x['pay'], 'i')} gösteriyor" if x["pay"] >= .5 else "hiçbir üye göstermiyor") + f", olağan pay {yuzde(x['normal'])}.",
                 "cogunluk": ort >= 50,
                 "anlam": ("Görülmezse" if k == "olusum" else "Sürerse") + " tahminin ortak ilk adımı tutmamış olur." if ort >= 70 else f"{gun(x['tarih'], 'de')} olağandan sık, ama üyelerin çoğunda yok." if ort < 50 and k == "olusum" else "Üyeler bölünmüş; ölçülen hava hangi üyelerin gidişi tuttuğunu gösterir."}
            if g["tur"] in konum:
                y |= {"la": konum[g["tur"]][0], "lo": konum[g["tur"]][1]}
            out.append(y)
    for x in gelisme[:n]:
        d = max(x["gun"], key=lambda k: abs(x["gun"][k] - x["bugun"]))
        f = x["gun"][d] - x["bugun"]
        out.append({"ne": f"{yerde(x['ad'])} {ALAN_AD[x['alan']]} {'artıyor' if f > 0 else 'düşüyor'}", "la": x["la"], "lo": x["lo"], "gun": [int(d), int(d)], "alan": x["alan"],
                    "esik": f"{gun(gun0(-1), 'de')} {sayi(x['bugun'], 0)} {BIRIM[x['alan']]}, {gun(gun0(int(d)), 'de')} {sayi(x['gun'][d], 0)} {BIRIM[x['alan']]} bekleniyor.", "anlam": f"Üyelerin {'tamamı' if x['ayni_yon'] >= 99.5 else yuzde(x['ayni_yon'], 'i')} aynı yönü gösteriyor."})
    return out


# --- temel ve geliştirilen tahmin -----------------------------------------------------------------------------------

def uclu_soz(v: list[float], n: int = 1) -> str:
    """Hata azalması (iklim hatasının yüzdesi): "1,5 puan az (%90 aralık +0,3 … +2,7)" """
    return f"{sayi(abs(v[0]), n)} puan {'az' if v[0] >= 0 else 'çok'} (%90 aralık {sayi(v[1], n if abs(v[1]) >= .05 else 2, True)} … {sayi(v[2], n if abs(v[2]) >= .05 else 2, True)})"


def _kanit(v: list[float]) -> str:
    return "kanıtlı" if v[1] > 0 else "kötüleşme kanıtlı" if v[2] < 0 else "kanıtlı değil"


def motor_metni(M: dict) -> list[str]:
    """M: {"vade", "acik": [alan], "sinandi": bool, "alan": {alan: {"rms", "avrupa", "istanbul": [eski, yeni], "aday", "parca": {..}, "karar", "klim"}}, "deniz": [bugün, geçmişin en ucu], "uye": bugün dönemi gören üye sayısı} → cümleler."""
    if not M["sinandi"]:
        return [f"Geliştirilen tahmin bu dönemde ({M['vade'][0]}–{M['vade'][1]}. gün) sınanmadı; harita ve sayılar temel tahminindir."]
    out, uye = [], M.get("uye")
    for a in M["acik"]:
        x, n = M["alan"][a], 0 if a == "z500" else 1
        p, k = x["parca"], x["karar"]
        q = sorted(((v, ad) for ad, v in p.items()), key=lambda t: -abs(t[0]))
        sf = lambda v: sayi(v, 1 if a == "z500" else 2, True)
        out.append(f"{buyuk(ALAN_AD[a])}: iki harita arasında ortalama {sayi(x['rms'], 1 if a == 'z500' else 2)} {BIRIM[a]} fark var. İstanbul'da {sf(x['istanbul'][0])} {BIRIM[a]} yerine {sf(x['istanbul'][1])} {BIRIM[a]}. Farkın kaynağı: {'; '.join(f'{ad} {sf(v)}' for v, ad in q)} {BIRIM[a]}.")
        out.append(f"2014–2020 kışlarında, aynı vadede hata temel tahminden {uclu_soz(k['kilitli'])}: {_kanit(k['kilitli'])}. {'Bugünkü gibi 93 üyeye' if uye == 93 else '93 üyeye'} taşınınca {uclu_soz(k['kilitli_93'])}: {_kanit(k['kilitli_93'])}. Yalnız Avrupa ve Türkiye'de {uclu_soz(k['kilitli_avrupa'])}: {_kanit(k['kilitli_avrupa'])}."
                   + (f" Bugün bu dönemi {uye} üye görüyor; kazanç bu sayı için ayrıca hesaplanmadı." if uye and uye != 93 else "")
                   + (" Gerçek zamanlı küçük GEFS arşivinde ise temel tahminden kötü çıktı." if "ge" in k.get("celiski", ()) else ""))
        out.append(f"Aynı kışlarda hata iklim ortalamasından {uclu_soz(x['klim'])}: üstünlük {_kanit(x['klim'])}.")
    if M["acik"] and M.get("deniz") and M["deniz"][0] > M["deniz"][1]:
        out.append(f"Deniz sıcaklığının bugünkü durumu, yöntemin öğrendiği 1960–2023 kışlarının hepsinden uçta (normalden uzaklık ölçüsü {sayi(M['deniz'][0], 1)}, o kışlarda en çok {sayi(M['deniz'][1], 1)}). " + (f"Bu yüzden girdi, öğrenilen aralığın kenarına indirildi; {yuzde(100 * M['deniz_kalan'], 'i')} kullanıldı. İndirmenin tahmini iyileştirdiği kanıtlanmadı, yalnız sınanmamış bir büyümeyi önler." if M.get("deniz_kalan") else "Deniz sıcaklığından gelen pay bu yüzden sınanmış aralığın dışında."))
    kap = [a for a in ALAN_AD if a not in M["acik"]]
    if kap:
        ad = "; ".join(f"{ALAN_AD[a]} {sayi(M['alan'][a]['aday'], 1, True)} {BIRIM[a]} (haritada {sayi(M['alan'][a]['istanbul'][0], 1, True)})" for a in kap)
        out.append(f"{buyuk(ve([ALAN_AD[a] for a in kap]))} için geliştirilen tahmin sınamayı geçmedi; {'bu haritalar' if len(kap) > 1 else 'bu harita'} temel tahminle aynıdır. Kapalı tutulan aday İstanbul'da şunu verirdi: {ad}.")
    return out
