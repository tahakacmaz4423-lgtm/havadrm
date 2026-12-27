"""7B.4. Deneysel, açıklanabilir değerlendirme. Yeni tahmin, aile oyu veya bildirim üretmez."""
from . import analiz35 as a, gelisim as g, aile
from ..config import POINTS

NOKTA = {p.key:p.name for p in POINTS}
URUN = ("gefs16", "ifs_ens")


def temiz(K, kod, kosu):
    try:
        t = a.an(kosu)
    except (TypeError, ValueError):
        return False
    return bool(t and t.tzinfo and t <= a.an(K.kesim)
                and K.bak(kod)["erisim"] == "kanıtlı" and not aile.yas_hali(kosu, K.bugun))


def nokta(r):
    """Dört noktadan birini her seferinde çıkar. Aynı üye kalan üç noktada bir kez sayılır."""
    if (not r or not a.numaralar(r) or r.get("saat") != 24
            or set(r.get("kar_yer") or {}) != set(NOKTA)):
        return None
    n = r["n"]
    tum = (1 << n)-1
    if n <= 0 or int(r["gecerli"],16) != tum:
        return None
    bit = {k:int(v,16) for k,v in r["kar_yer"].items()}
    def birlesim(haric):
        x = 0
        for k,v in bit.items():
            if k != haric:
                x |= v
        return x
    kar = birlesim(None)
    if kar > tum or kar != int(r["kar"],16):
        return None
    birlikte = int(r["birlikte"],16) if "birlikte" in r else None
    faz = int(r["faz"],16) if "faz" in r else None
    yagis = int(r["yagis"],16) if "yagis" in r else None
    fizik = None
    if (None not in (yagis, birlikte, faz) and 0 <= yagis <= tum and min(faz,birlikte) >= 0
            and not ((faz | birlikte) & ~yagis)):
        fizik = {"yagis":yagis.bit_count(),"soguk_yagis":birlikte.bit_count(),"faz":faz.bit_count(),
                 "merkez_kar_ve_faz":(bit["merkez"] & faz).bit_count()}
    return {"merkez_fizik":fizik,"n":n,"kar":kar.bit_count(),"kosu":r["kosu"],
            "merkez":bit["merkez"].bit_count(),
            "haric":{k:birlesim(k).bit_count() for k in NOKTA}}


def hassasiyet(G, K, d):
    V = {}
    for k in URUN:
        r = (G.get("uyeler",{}).get(k) or {}).get("ist",{}).get(d)
        if not r or not temiz(K,k,r.get("kosu")) or not (v := nokta(r)):
            return {"gun":d,"neden":"İki modelde tam ve doğrulanmış dört nokta yok."}
        if G["urunler"].get(k,{}).get("gun",{}).get(d,{}).get("kar") != [v["kar"],v["n"]]:
            return {"gun":d,"neden":"Nokta toplamı günlük sayımla uyuşmuyor."}
        V[k] = v
    def fark(q):
        def pay(k):
            r = V[k]
            return (r["kar"] if not q else r["haric"][q]) / r["n"]
        return pay("ifs_ens") - pay("gefs16")
    ham = fark(None)
    if abs(ham) < a.FARK:
        return {"gun":d,"neden":"Nokta hesabı anlatım sınırının altında."}
    etki = {q:fark(q) for q in NOKTA}
    # Analiz35'in mevcut anlatım sınırı. İstatistiksel anlamlılık veya kar olasılığı değil.
    degisen = [q for q,f in etki.items() if abs(ham) >= a.FARK and (abs(f) < a.FARK or f*ham < 0)]
    return {"gun":d,"neden":"","urunler":V,"ifs_eksi_gefs_puan":round(100*ham,2),
            "haric_puan":{q:round(100*f,2) for q,f in etki.items()},"duyarli":degisen}


def bag_ozeti(r):
    """Aynı koşuda geçiş bağlantısı olanlar ile o gün dört noktadan birinde karı say."""
    y = r["gecis_yollari"].values()
    x = r["gecis"]
    return {"kosu":r["kosu"],"n":r["eslesen"],"bagli":x["bagli"],
            "eksik":x["gecis_olculemedi"] + x["baglanti_bilinmiyor"],
            "ayni_gun_kar":sum(z["ayni_gun_kar"] for z in y),
            "ayni_gun_kar_belirsiz":sum(z["kar_belirsiz"] for z in y),
            "ayni_gun_birikim":sum(z["ayni_gun_birikim"] for z in y),
            "ayni_gun_birikim_belirsiz":sum(z["birikim_belirsiz"] for z in y),
            "gecissiz_kar":r["kar_gecissiz"],"ayri_kosu":r["ayri_kosu"]}


def pencere(X, K):
    P, B, R, eksik = {}, {}, {}, {}
    for k,r in X["modeller"].items():
        if r.get("eksik") or not temiz(K,k,r.get("kosu")):
            eksik[k] = {"neden":r.get("eksik") or "Koşu uygun değil.", "gunler":r.get("olculmeyen",[])}
            continue
        P[k] = {q:r[q] for q in ("kosu","n","kar","kar_belirsiz","kar_ve_birikim","kar_birikim_belirsiz")}
        b = X["bag"].get(k)
        if not b or b["neden"] or not temiz(K,k,b["kosu"]):
            continue
        B[k] = bag_ozeti(b)
        # Önceden belirlenen tek karşılaştırma. En büyük farkı seçip ortak sinyal diye sunma.
        u = (b.get("buyuk") or {}).get("gruplar",{}).get("bagli",{}).get("once",{}).get("rusya")
        if u and u.get("hata") and u["olculen"][0] == u["olculen"][1]:
            R[k] = {"kaynak":b["buyuk"]["kaynak"],"kosu":b["kosu"], **u}
    return {q:X[q] for q in ("tur","k","start","end","ad")} | {
        "yerel":P,"bag":B,"rusya":R,"eksik":eksik,
        "bag_aileleri":sorted({aile.KOKEN[k][0] for k,v in B.items() if v["bagli"]}),
        "hafta_baglam":X.get("hafta",[]), "sessiz":X["sessiz"]}


def analiz(G,A):
    K = a.Kaynaklar(G)
    Y = A["gelisim"]
    w = Y.get("gun_farki")
    h = hassasiyet(G,K,w["gun"]) if w and w.get("ayrisiyor") else None
    X = [pencere(x,K) for x in Y["ana"] + Y["dilimler"]]
    for p in X:
        o = next((o for o in A["olaylar"] if p["tur"]=="aday" and o["id"] == p["k"]),None)
        if o:
            p["duzen"] = {q:o[q] for q in ("destek","karsi")}
            p["ayri_eslesme"] = not o["eslesme"]["eslesmeyen_kosu"]
    return {"gun_farki":h, "pencereler":X, "esik_puan":100*a.FARK,
            "aciklama":"Dört nokta İstanbul'un yüzölçümünü temsil etmez. Geçiş bağı zaman sırasını, aile listesi en az bir üyesinde bağ görülen kaynakları gösterir. Aile desteği yalnız mevcut düzen kararından gelir."}


def yer_sozu(h, esik):
    if not h or h["neden"]:
        return []
    d = a._tarih(h["gun"])
    x,y = [h["urunler"][k] for k in URUN]
    ilk = f"{d} için dört noktadan en az birinde kar eşiğine GEFS’te {x['kar']}/{x['n']}, IFS’te {y['kar']}/{y['n']} üye ulaşıyor."
    L = [ilk]
    for q in h["duyarli"]:
        L.append(f"{NOKTA[q]} noktası çıkarılınca sayılar {x['haric'][q]}/{x['n']} ve {y['haric'][q]}/{y['n']} oluyor. Bu yüzden model ayrışmasını İstanbul geneline yaymıyorum.")
    if not h["duyarli"]:
        L.append(f"Dört noktadan hangisini tek başına çıkarırsak çıkaralım, fark aynı yönde ve en az {esik:g} puan kalıyor.")
    L.append(f"Merkezde sayılar GEFS’te {x['merkez']}/{x['n']}, IFS’te {y['merkez']}/{y['n']}.")
    if x["merkez_fizik"] and y["merkez_fizik"]:
        m,n = x["merkez_fizik"],y["merkez_fizik"]
        L.append(f"Merkezde günlük yağışı en az 1 mm olan üye sayıları sırasıyla {m['yagis']}/{x['n']} ve {n['yagis']}/{y['n']}. Yalnız 850 hPa sıcaklığının −8 °C veya altında olduğu saatlerin yağışı toplandığında bu sayılar {m['soguk_yagis']}/{x['n']} ve {n['soguk_yagis']}/{y['n']} oluyor. Bu eşik tek başına yağış türünü belirlemez.")
    return L


def metin(Y):
    Z = Y.get("sentez35")
    if not Z:
        return []
    L = ["","METEOROLOJİK DEĞERLENDİRME"]
    H = next((p for p in Z["pencereler"] if p["tur"] in ("aday","inceleme")),None)
    if H:
        if H["tur"] == "inceleme":
            L.append(f"{H['ad']} bir inceleme aralığı. Aktif aday yok.")
        elif not H["ayri_eslesme"]:
            L.append(f"{H['ad']} kaydı bu koşuda ayrı eşleşmedi. Sistemin yönü belirsiz.")
        elif len(H["duzen"]["destek"]) >= 2 and not H["duzen"]["karsi"]:
            L.append(f"{H['ad']} için iki veya daha fazla model ailesi genel düzeni destekliyor. Yerel kar için ayrıca sıcaklık ve yağışın nerede buluştuğuna bakıyorum.")
        r = H["rusya"]
        if all(k in r and r[k]["fark"] < 0 for k in URUN):
            v = [str(round(-r[k]["fark"],1)).replace(".",",") for k in URUN]
            L.append(f"İstanbul’da soğumayla eşleşen geçişlerden önceki iki günde Batı Rusya’da 850 hPa sıcaklığı diğer üyelere göre GEFS’te {v[0]} °C, IFS’te {v[1]} °C daha düşük. Bu model içi farkın tahmin gücü henüz ölçülmedi.")
        L.extend(yer_sozu(Z["gun_farki"],Z["esik_puan"]))
    R = Y.get("revizyon35") or {}
    for p in Z["pencereler"]:
        if p["tur"] != "dönem":
            continue
        if not p["yerel"]:
            D = sorted({d for x in p["eksik"].values() for d in x["gunler"]})
            L.append(p["ad"] + " için tam dönem hesabı yok." + (" Eksik günler " + g._gunler(D) + "." if D else ""))
            continue
        if set(p["bag"]) != {"gefs16"}:
            continue
        b = p["bag"]["gefs16"]
        if not b["bagli"]:
            continue
        t = next((u for u in R.get("pencereler",[]) if u["tur"]=="dönem" and u["start"]==p["start"] and u["end"]==p["end"]),{})
        U = t.get("urunler",{}).get("gefs16",{})
        x,y = U.get("gecis",{}), U.get("kar",{})
        if (x.get("soz") in ("arttı","azaldı") and y.get("soz")=="benzer" and x.get("kosu")==y.get("kosu")
                and not b["ayri_kosu"] and x.get("ayni_gun_kar")):
            def say(q):
                return f"{q[0]}/{q[1]}" + (f" ({q[2]} belirsiz)" if q[2] else "")
            L.append(f"{p['ad']} için GEFS’te geçişten sonra soğuma gösteren üye sayısı {say(x['dun'])} → {say(x['bugun'])}. Dönem içinde kar eşiğini geçenlerin sayısı ise {say(y['dun'])} → {say(y['bugun'])}.")
            d,s = x["ayni_gun_kar"]
            L.append(f"Soğuma günü kar eşiğine de ulaşan üye sayısı {d} → {s}. Bu bağlantı yalnız GEFS’te ölçülebildi. İkinci bir aileden doğrulama bekleniyor.")
            continue
        u = b["ayni_gun_kar_belirsiz"]
        L.append(f"{p['ad']} için geçiş bağlantısını yalnız GEFS’te inceleyebiliyorum. Bağlantı görülen {b['bagli']} üyenin {b['ayni_gun_kar']} tanesinde soğuma gününde en az bir noktada kar eşiği de aşılıyor" + (f", {u} üyede kar belirsiz." if u else "."))
    if H and Z["gun_farki"] and not Z["gun_farki"]["neden"]:
        L.append("Sonraki kontrolde aynı gün için merkezdeki yağış ve sıcaklık farkının sürüp sürmediğine bakılacak.")
    return L if len(L)>2 else []
