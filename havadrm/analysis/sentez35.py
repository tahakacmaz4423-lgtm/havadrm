"""7B.4. Deneysel, açıklanabilir değerlendirme. Yeni tahmin, aile oyu veya bildirim üretmez.

Her gün, dönem ve olay penceresi için tek yapı (`yorumla`): en iyi desteklenen açıklama, karşı senaryo, ikisini ayıran ölçüm, sonraki ölçüm, eksik veri.
Açıklama bir üye grubudur (`SONUC`): her üye dönemde tam bir gruptadır. Aile başına tek ürün konuşur (`TEMSIL`); IFS ile AIFS iki oy olmaz.
Bir grup, bilinmeyen üyeler ne gösterirse göstersin o modelin en kalabalık grubundan 10 puandan (`analiz35.FARK`) az geri kalıyorsa öndedir. Sonuç bilinmeyen üyelere
bağlıysa aile söz almaz. Ayıran ölçümler senaryo çiftine göre baştan bellidir (`AYIRAN`); en büyük fark seçilmez. Bütün sınırlar yalnız anlatım içindir, sınanmadı.

Fizik: kar hesabı yağış saatinde 850 hPa ≤ −3 °C ve ıslak termometre ≤ 1 °C arar (`faz`). 850 hPa ≤ −8 °C ne gerekli ne yeterlidir, yalnız soğuk havanın işaretidir.
Uzak göstergeler (AO, NAO, MJO, stratosfer, aylık endeksler) burada hiçbir açıklamanın dayanağı olamaz; yalnız `olcekler` içinde bağlam olarak durur."""
from . import analiz35 as a, gelisim as g, aile
from ..config import POINTS, T850_COLD, T850_SNOW, WETBULB_SNOW

NOKTA = {p.key:p.name for p in POINTS}
URUN = ("gefs16", "ifs_ens")
IZGARA = {"gefs16": .5, "ifs_ens": .25}                        # derece: noktanın okunduğu model hücresi
TEMSIL = {"NCEP": ("gefs16",), "ECMWF": ("ifs_ens", "aifs"), "ECCC": ("gem",)}          # ailenin sözünü söyleyen ürün; ikincisi yalnız ilki ölçülmediyse
KOSUL = f"850 hPa ≤ {a._d(T850_SNOW)} °C ve ıslak termometre ≤ {a._d(WETBULB_SNOW)} °C"
SOGUK = f"850 hPa ≤ {a._d(T850_COLD)} °C"
# her üyenin dönemdeki yerel sonucu: (kısa ad, cümle)
SONUC = {
    "kar": ("kar eşiği", "dört noktanın en az birinde kar eşiği aşılıyor"),
    "yagis": ("karsız yağış", "yağış var, hiçbir noktada kar eşiği aşılmıyor"),
    "soguk_kuru": ("yağışsız soğuma", "850 hPa −8 °C'ye iniyor, merkezde yağış eşiği aşılmıyor"),
    "yagissiz": ("yağışsız", "merkezde yağış eşiği de −8 °C de görülmüyor"),
}
OLCU = {"yagis": "merkezde günde en az 1 mm yağış", "faz": f"merkezde kar koşullarına ({KOSUL}) denk gelen en az 1 mm yağış", "soguma": f"merkezde {SOGUK}", "birlikte": f"merkezde {SOGUK} saatlerinde en az 1 mm yağış"}
# senaryo çifti → bakılacak ölçüler, sırayla
AYIRAN = {frozenset(("kar", "yagis")): ("faz", "soguma"), frozenset(("kar", "soguk_kuru")): ("yagis",), frozenset(("kar", "yagissiz")): ("yagis", "soguma"),
          frozenset(("yagis", "soguk_kuru")): ("yagis",), frozenset(("yagis", "yagissiz")): ("yagis",), frozenset(("soguk_kuru", "yagissiz")): ("soguma",)}
YEREL = ("kar", "merkez", "yagis", "soguma")                   # `_yerel` bu ölçüleri okur
AZ_UYE = 5                                                     # grupta bundan az üye varsa pay yazılır ama "ayırıyor" denmez
HATA_KAT = 2                                                   # iki modelde ortak fark sözü için fark en az bu kadar standart hata olmalı; kalibre edilmedi
UZAK = ("ao", "nao", "mjo", "vorteks", "ssw", "roni", "qbo30", "qbo50", "scand", "eawr", "ea")


ALTINDA = "Nokta hesabı anlatım sınırının altında."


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


def fark_yonu(p: list[int], q: list[int]) -> int:
    """[gösteren, üye, bilinmeyen] çiftinde q − p: ±1 ya da 0. Bilinmeyenler nereye giderse gitsin fark hem raporun anlatım sınırına (`analiz35.FARK`) hem de az üyeden
    doğan oynamanın `HATA_KAT` katına ulaşmalı. Üyeler bağımsız sayıldığı için kaba bir süzgeçtir; olasılık ya da anlamlılık sınaması değildir."""
    def gecer(az, cok):
        x, n, y, k = az[0] + az[2], az[1], cok[0], cok[1]
        o = (x + y) / (n + k)
        return y / k - x / n >= max(a.FARK, HATA_KAT * (o * (1 - o) * (1 / n + 1 / k)) ** .5)
    return 1 if gecer(p, q) else -1 if gecer(q, p) else 0


def _yerel(G, kod, d, kosu):
    """Bir günün İstanbul sonucu, yalnız aynı koşu ve doğrulanmış üye numarasıyla: ({"kar"|"merkez"|"yagis"|"soguma": (gösteren üyeler, göstermeyen üyeler)}, eksik nedeni ya da None)."""
    x = G.get("uyeler",{}).get(kod) or {}
    rows = [(s.get("ist") or {}).get(d) for s in [x, *x.get("ek",[])]]
    rows = [r for r in rows if r and r.get("kosu") == kosu]
    if not rows:
        return {}, "aynı koşunun İstanbul satırı yok"
    r = rows[0]
    if any(q != r for q in rows[1:]):
        return {}, "aynı koşuda çelişkili İstanbul kayıtları"
    if not r.get("n") or not a.numaralar(r):
        return {}, "yerel üye numarası doğrulanamadı"
    no, f = a._cevir(r)
    def oku(h):
        try:
            return f(h) if 0 <= a.bit(h) < 1 << len(no) else None
        except (ValueError, TypeError):
            return None
    ok = oku(r.get("gecerli"))
    if ok is None or type(r.get("saat")) is not int or not 0 < r["saat"] <= 24:
        return {}, "geçerlilik veya saat sayısı eksik"
    son = {}
    for k in YEREL:
        h = (r.get("kar_yer") or {}).get(k) if k == "merkez" else r.get(k)
        v = oku(h)
        if v is not None:
            son[k] = (v & ok, ok - v if r["saat"] == 24 else set())
    if "merkez" in son and "kar" in son and son["merkez"][0] - son["kar"][0]:
        return {}, "merkez ve toplam kar kayıtları çelişiyor"
    return son, None if r["saat"] == 24 else "saat eksik, yalnız görülenler sayıldı"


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
        return {"gun":d,"neden":ALTINDA}
    etki = {q:fark(q) for q in NOKTA}
    # Analiz35'in mevcut anlatım sınırı. İstatistiksel anlamlılık veya kar olasılığı değil.
    degisen = [q for q,f in etki.items() if abs(ham) >= a.FARK and (abs(f) < a.FARK or f*ham < 0)]
    return {"gun":d,"neden":"","urunler":V,"ifs_eksi_gefs_puan":round(100*ham,2),
            "haric_puan":{q:round(100*f,2) for q,f in etki.items()},"duyarli":degisen} | hucre_denetimi(G,V,d,ham) | fizik_farki(V,ham)


def hucreler(k):
    """Dört noktanın okunduğu model hücresi. 0,5 derecelik GEFS'te İstanbul merkez ile Sancaktepe aynı hücreye düşer."""
    from ..sources.arsiv import SNAP                           # yalnız sabit; ağ kullanılmaz
    ad, h = {"gefs16":"gfs05","ifs_ens":"ecmwf_ifs025"}[k], IZGARA[k]
    return {p.key: [round(h*round(x/h),2) for x in SNAP.get((ad,p.lat,p.lon),(p.lat,p.lon))] for p in POINTS}


def hucre_denetimi(G, V, d, ham):
    """Aynı hücreden okunan noktalar birlikte çıkarılınca fark sürüyor mu? Tek nokta çıkarmak orada bağımsız bir sınav değildir.

    Hücreler yalnız GRIB arşivinden okunan modellerde bilinir (`koken`); öteki kaynak hücreyi kendi seçer."""
    if any(k not in (G.get("koken") or {}) for k in URUN):
        return {"hucre":None,"ortak_hucre":[]}
    H, L = {k:hucreler(k) for k in URUN}, []
    for k in URUN:
        T = {}
        for q,h in H[k].items():
            T.setdefault(tuple(h),[]).append(q)
        for Q in T.values():
            if len(Q) > 1 and Q not in [x["nokta"] for x in L]:
                say = {}
                for u in URUN:
                    x = 0
                    for q,v in G["uyeler"][u]["ist"][d]["kar_yer"].items():
                        if q not in Q:
                            x |= int(v,16)
                    say[u] = x.bit_count()
                f = say["ifs_ens"]/V["ifs_ens"]["n"] - say["gefs16"]/V["gefs16"]["n"]
                L.append({"model":k,"nokta":Q,"haric":say,"puan":round(100*f,2),"duyarli":abs(f) < a.FARK or f*ham < 0})
    return {"hucre":{k:{"adim_derece":IZGARA[k],"yer":H[k]} for k in URUN},"ortak_hucre":L}


def fizik_farki(V, ham):
    """Merkezde kar farkıyla aynı yönde değişen koşullar. Birlikte değişim gösterir, neden göstermez. Ölçüler ayrı ayrı sayılır; aynı saat iddiası yoktur."""
    F = {k:V[k]["merkez_fizik"] for k in URUN}
    if not all(F.values()):
        return {"fizik_puan":None,"birlikte_degisen":[],"degismeyen":[],"ters_degisen":[]}
    P = {q:F["ifs_ens"][q]/V["ifs_ens"]["n"] - F["gefs16"][q]/V["gefs16"]["n"] for q in ("yagis","soguk_yagis","faz")}
    return {"fizik_puan":{q:round(100*x,2) for q,x in P.items()},
            "birlikte_degisen":[q for q,x in P.items() if abs(x) >= a.FARK and x*ham > 0],
            "degismeyen":[q for q,x in P.items() if abs(x) < a.FARK],
            "ters_degisen":[q for q,x in P.items() if abs(x) >= a.FARK and x*ham < 0]}


def nokta_gunleri(G, K):
    """Hassasiyet denetimi, GEFS ile IFS'in ikisinin de kaydı olan bütün günlerde. Eksik nokta ya da saat olan gün atlanır ve nedeniyle yazılır."""
    U = G.get("uyeler") or {}
    ist = [set((U.get(k) or {}).get("ist") or {}) for k in URUN]
    X = [hassasiyet(G,K,d) for d in sorted(ist[0] & ist[1])]
    return {"gunler":[x for x in X if not x["neden"]], "atlanan":[x for x in X if x["neden"] and x["neden"] != ALTINDA],
            "farksiz":[x["gun"] for x in X if x["neden"] == ALTINDA]}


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


def uye_ayrimi(G, kod, s, e):
    """Bir modelin üyeleri dört yerel sonuca ayrılır; grup içinde işareti gösterenler yalnız bütün günleri tam üyelerden sayılır."""
    GN = a.gunler(s,e)
    M = a.uye_gunleri(a._seri(G,kod,"ist",GN)[0],GN)
    Y = g._gruplar(M)
    T = g._isaret_kumeleri(M)
    kuru = Y["iki_esik_de_alti"]
    S = {"kar":frozenset().union(*(Y[k] for k in g.KARLI)),"yagis":Y["kar_esigi_alti_merkez_yagisli"],"soguk_kuru":kuru & T["soguma"],"yagissiz":kuru - T["soguma"]}
    tam = M["tam"]
    return {"n":len(M["evren"]),"sayi":{k:len(v) for k,v in S.items()},"bilinmiyor":len(Y["kar_belirsiz"]),
            "isaret":{k:{"tam":len(v & tam)} | {q:len(v & tam & t) for q,t in T.items()} for k,v in S.items() if v},
            "tum":{q:[len(t),len(M["evren"] - tam - t)] for q,t in T.items()}}


def onde(X):
    """Modelin önde olan sonuçları; bilinmeyen üyeler sonucu değiştirebiliyorsa None."""
    n,u,S = X["n"],X["bilinmiyor"],X["sayi"]
    en = lambda q: max(v for p,v in S.items() if p != q)
    kesin = [q for q,v in S.items() if v and en(q) + u - v < a.FARK*n]
    olasi = [q for q,v in S.items() if v + u and en(q) - v - u < a.FARK*n]
    return kesin if kesin and kesin == olasi else None


def _ayiran(X, U, x, y):
    """İki sonucu ayıran ölçüler: aynı modelin iki grubunda işareti gösteren üyeler. Farklı günlerdeki işaretler aynı saat ya da neden sayılmaz."""
    out = []
    for q in AYIRAN[frozenset((x,y))]:
        S = {}
        for k in U:
            I = X[k]["isaret"]
            if x in I and y in I and q in I[x] and I[x]["tam"] and I[y]["tam"]:
                S[k] = {x:[I[x][q],I[x]["tam"]],y:[I[y][q],I[y]["tam"]]}
        yon = lambda r: 0 if abs(a.pay(r[x])-a.pay(r[y])) < a.FARK else 1 if a.pay(r[x]) > a.pay(r[y]) else -1
        cok = {k:r for k,r in S.items() if min(r[x][1],r[y][1]) >= AZ_UYE}
        Y = {yon(r) for r in cok.values()}
        # yağış ve −8 °C kar dışındaki grupların tanımındadır; `faz` kar hesabının girdisidir. Bunlar bağımsız kanıt değildir.
        tanim = q == "faz" or q == "yagis" or "kar" not in (x,y)
        out.append({"k":q,"tanimin_parcasi":tanim,"urun":S,"sonuc":"ölçülemedi" if not S else "az üye" if not cok else "ayırıyor" if Y <= {1} or Y <= {-1} else "ayırmıyor" if Y == {0} else "modeller uyuşmuyor"})
    return out


def nokta_ozeti(X, N, s, e):
    """Dönemin içindeki GEFS–IFS kar farkları: tek noktanın taşıdığı günler, dönem farkıyla aynı yönde sağlam kalanlar ve ters yöndekiler.

    Dönem farkını tek nokta taşıyor denmesi için dönem farkı 10 puanı geçmeli ve onunla aynı yönde sağlam gün bulunmamalıdır."""
    I = [x for x in N["gunler"] if s <= x["gun"] <= e]
    zayif = lambda x: x["duyarli"] or sorted({q for h in x["ortak_hucre"] if h["duyarli"] for q in h["nokta"]})
    f = X["ifs_ens"]["sayi"]["kar"]/X["ifs_ens"]["n"] - X["gefs16"]["sayi"]["kar"]/X["gefs16"]["n"] if set(URUN) <= set(X) else None
    D = {x["gun"]:zayif(x) for x in I if zayif(x)}
    S = {x["gun"]:x["ifs_eksi_gefs_puan"] for x in I if not zayif(x)}
    ayni = [d for d,v in S.items() if f is not None and v*f > 0]
    return {"duyarli":D,"saglam":list(S),"ayni_yonde":ayni,"ters":[d for d in S if f is not None and d not in ayni],
            "tasiyan":bool(D and not ayni and f is not None and abs(f) >= a.FARK)}


def yorumla(G, p, N):
    """Pencerenin tek değerlendirmesi. Veri yetersizse ya da iki sonuç dengedeyse açıklama seçilmez; aileler ayrılıyorsa ayrılık yazılır, kazanan seçilmez."""
    X = {k:uye_ayrimi(G,k,p["start"],p["end"]) for k in p["yerel"]}
    O = {k:onde(x) for k,x in X.items()}
    F = {f:next((k for k in L if O.get(k)),None) for f,L in TEMSIL.items()}
    F = {f:k for f,k in F.items() if k}
    U = list(F.values())
    eksik = [{"urun":k,"neden":r["neden"],"gunler":r["gunler"]} for k,r in p["eksik"].items()]
    eksik += [{"urun":k,"neden":f"{x['bilinmiyor']} üyenin kar sonucu bilinmiyor","gunler":[]} for k,x in X.items() if x["bilinmiyor"]]
    eksik += [{"urun":k,"neden":"girdisi yok","gunler":[]} for k in a.URUN if k not in p["yerel"] and k not in p["eksik"]]
    pay = lambda k,q: X[k]["sayi"][q]/X[k]["n"]
    r = {"hal":"yetersiz","aciklama":None,"karsi":None,"dengede":[],"aileler":F,"uyeler":{k:{"n":x["n"],"bilinmiyor":x["bilinmiyor"],**x["sayi"]} for k,x in X.items()},
         "onde":{k:v for k,v in O.items() if v},"ayiran":[],"kosul":{k:X[k]["tum"] for k in U},"nokta":nokta_ozeti(X,N,p["start"],p["end"])}
    # AIFS, IFS ile aynı ailededir: ayrı oy değil, yalnız ailenin içindeki ayrılık
    r["aile_ici_ayrilik"] = bool(O.get("ifs_ens") and O.get("aifs") and not set(O["ifs_ens"]) & set(O["aifs"]))
    if not F:
        return r | {"sonraki":{"k":"eksik","simdi":{}},"eksik":eksik}
    ORT = [q for q in SONUC if all(q in O[k] for k in U)]
    if not ORT:
        r["hal"] = "ayrisma"
        r["aciklama"] = {"k":"ayrisma","onde":{k:O[k] for k in U}}
        r["karsi"] = {"k":"nokta" if r["nokta"]["tasiyan"] else "yakinsama"}
        k = "kar" if any("kar" in O[u] for u in U) else "yagis"
        r["sonraki"] = {"k":"faz" if k == "kar" else "yagis"}
    elif len(ORT) > 1:
        r |= {"hal":"dengede","dengede":ORT,"ayiran":_ayiran(X,U,*ORT[:2])}
        r["sonraki"] = {"k":AYIRAN[frozenset(ORT[:2])][0]}
    else:
        q = ORT[0]
        r |= {"hal":"ortak" if len(F) > 1 else "tek_aile","aciklama":{"k":q}}
        en = {x:max(pay(k,x) for k in U) for x in SONUC if x != q}
        # Önce bir modelde açıklamayla başa baş giden sonuç (kar öncelikli), sonra üye payı 10 puana ulaşan kar, yoksa en kalabalık ikinci sonuç.
        basa = [x for x in en if any(x in O[u] for u in U)]
        k = ("kar" if "kar" in basa else max(basa,key=en.get)) if basa else "kar" if en.get("kar",0) >= a.FARK else max(en,key=en.get)
        r["karsi"] = {"k":k,"zayif":en[k] < a.FARK,"yakin":[u for u in U if k in O[u]]}
        r["ayiran"] = [] if en[k] < a.FARK else _ayiran(X,U,q,k)
        r["sonraki"] = {"k":AYIRAN[frozenset((q,k))][0]}
    s = r["sonraki"]
    s |= {"simdi":{k:[X[k]["tum"][s["k"]][0],X[k]["n"],X[k]["tum"][s["k"]][1]] for k in U if s["k"] in X[k]["tum"]},"ikinci_aile":len(F) < 2}
    return r | {"eksik":eksik}


def kapsam(G, K, s, e):
    """Yalnız belirli günleri kapsayan yakın ölçümler. Kapsamadığı pencereye taşınmaz; hiçbiri açıklamanın dayanağı değildir."""
    ort = lambda x,y: a.ortak(x,y,s,e)
    ivt = [{"start":w["start"],"end":w["end"],"kg_m_s":w["value"]} for w in (G.get("ivt") or {}).get("blok") or [] if K.kullanilir("ivt") and ort(w["start"][:10],w["end"][:10])]
    pro = [x["t"] for x in G.get("profil") or [] if K.kullanilir("profil") and ort(x["t"][:10],x["t"][:10])]
    jet = [{"start":w["start"],"end":w["end"],"ortak_gun":ort(w["start"],w["end"])} for w in G.get("jet") or [] if w.get("start") and K.kullanilir("jet") and ort(w["start"],w["end"])]
    den = {k:n for k in a.URUN if (n := sum(1 for d in a.gunler(s,e) if ((G["urunler"].get(k) or {}).get("gun") or {}).get(d,{}).get("deniz")))}
    return {"ivt":ivt,"profil":pro,"jet":jet and {"hafta":jet,"guncel":not K.eski("jet")} or None,"deniz_gun":den}


def olcekler(A, p):
    """Kanıt kimlikleri, ölçek ölçek. Tarih, bölge, birim, kaynak ve koşu `kanitlar` satırındadır. Uzak gösterge tek başına gerekçe olmaz."""
    H = next((h for h in A["olaylar"] + [A["inceleme"]] if h and [h["start"],h["end"]] == [p["start"],p["end"]] and (p["tur"] != "aday" or h.get("id") == p["k"])),None)
    if not H:
        return None
    T = {k["id"]:k for k in A["kanitlar"]}
    n = len(a.gunler(p["start"],p["end"]))
    def satir(i):
        k = T[i]
        o = a.ortak(*k["gecerli"],p["start"],p["end"])
        tur = "uzak bağlam" if k["konu"] in UZAK else "aynı günlerin ölçümü" if o == n and k["guncel"] and k["uye"] else "bağlam"
        return {"kanit":i,"kullanim":tur,"ortak_gun":o} | ({} if k["guncel"] else {"guncel":False})
    return {o:[satir(i) for i in L if not T[i]["eksik"]] for o,L in H["olcekler"].items()}


def oncul(X, K):
    """Geçişten önceki iki gün, geçiş günü ve geçişi olmayan üyelerin dönem ortalaması ayrı durur. Tek işaret baştan seçilidir: Batı Rusya 850 hPa sıcaklığı."""
    U = {}
    for k in URUN:
        b = (X["bag"].get(k) or {})
        z = b.get("buyuk") or {}
        if b.get("neden") or z.get("neden") or "gruplar" not in z or not temiz(K,k,b.get("kosu")):
            continue
        q = lambda grup,zaman: (z["gruplar"].get(grup) or {}).get(zaman,{}).get("rusya")
        U[k] = {"ornekleme":z["kaynak"],"kosu":b["kosu"],"once":q("bagli","once"),"gecis_gunu":q("bagli","gecis_gunu"),"gecissiz_donem_ort":q("gecis_yok","donem")}
    O = {k:u["once"] for k,u in U.items() if u["once"] and u["once"]["fark"] is not None}
    neden = ("iki modelde birlikte ölçülemedi" if set(O) != set(URUN) else
             "iki modelin değerleri farklı örnekleniyor" if len({U[k]["ornekleme"] for k in URUN}) > 1 else
             "bazı üyelerin öncü günü ölçülmedi" if any(x["olculen"][0] != x["olculen"][1] for x in O.values()) else
             "fark iki modelde ters yönde" if O["gefs16"]["fark"]*O["ifs_ens"]["fark"] <= 0 else
             "fark belirsizliğinden yeterince büyük değil" if any(not x["hata"] or abs(x["fark"]) < HATA_KAT*x["hata"] for x in O.values()) else
             "öncü günler örtüşmüyor" if not a.ortak(*O["gefs16"]["gunler"],*O["ifs_ens"]["gunler"]) else "")
    return {"isaret":"rusya","birim":"°C","urun":U,"ortak":not neden,"neden":neden} if U else None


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
        "hafta_baglam":X.get("hafta",[]), "sessiz":X["sessiz"], "oncul":oncul(X,K)}


def analiz(G,A):
    K = a.Kaynaklar(G)
    Y = A["gelisim"]
    w = Y.get("gun_farki")
    h = hassasiyet(G,K,w["gun"]) if w and w.get("ayrisiyor") else None
    N = nokta_gunleri(G,K)
    X = [pencere(x,K) for x in Y["ana"] + Y["dilimler"]]
    for p in X:
        p["yorum"] = yorumla(G,p,N)
        p["kapsam"] = kapsam(G,K,p["start"],p["end"])
        if (o := olcekler(A,p) if p["tur"] in ("aday","inceleme") else None):
            p["olcekler"] = o
        o = next((o for o in A["olaylar"] if p["tur"]=="aday" and o["id"] == p["k"]),None)
        if o:
            p["duzen"] = {q:o[q] for q in ("destek","karsi")}
            p["ayri_eslesme"] = not o["eslesme"]["eslesmeyen_kosu"]
    return {"gun_farki":h, "pencereler":X, "nokta_gunleri":N, "esik_puan":100*a.FARK, "sonuclar":{k:v[1] for k,v in SONUC.items()}, "olculer":OLCU,
            "aciklama":"Dört nokta İstanbul'un yüzölçümünü temsil etmez. Geçiş bağı zaman sırasını, aile listesi en az bir üyesinde bağ görülen kaynakları gösterir. Aile desteği yalnız mevcut düzen kararından gelir."}


# --- metin ------------------------------------------------------------------------------------------------
# Sayılar yukarıdaki yapıdan okunur; dünden gelen bilgi yalnız `revizyon35`ten.

_uye = lambda r, q: f"{r[q]}/{r['n']}"
_say = lambda r, q, U: ", ".join(f"{g.kisa(k)} {_uye(r['uyeler'][k],q)}" for k in U)
_ve = lambda L: L[0] if len(L) == 1 else ", ".join(L[:-1]) + " ve " + L[-1]


def _tasiyan(Z, y):
    """Dönem farkını tek nokta taşıyorsa farkın en büyük olduğu gün: (gün, nokta kodu, denetim kaydı)."""
    X = [x for x in Z["nokta_gunleri"]["gunler"] if x["gun"] in y["nokta"]["duyarli"] and x["duyarli"]] if y["nokta"]["tasiyan"] else []
    x = max(X,key=lambda x: abs(x["ifs_eksi_gefs_puan"]),default=None)
    return x and (x["gun"],x["duyarli"][0],x)


def _aciklama(y):
    U = list(y["aileler"].values())
    if y["hal"] == "yetersiz":
        return "seçilmedi; ölçülen üyeler bir sonucu ötekinden ayırmaya yetmiyor."
    if y["hal"] == "ayrisma":
        return "tek sonuç seçilmedi, aileler ayrılıyor. " + "; ".join(f"{g.kisa(k)} içinde önde olan {' ve '.join(SONUC[q][0] + ' ' + _uye(y['uyeler'][k],q) for q in y['aciklama']['onde'][k])}" for k in U) + ". Hangisinin daha iyi bildiğini gösteren doğrulanmış geçmiş yok."
    if y["hal"] == "dengede":
        return "seçilmedi, üyeler dengede. " + "; ".join(f"{SONUC[q][0]} {_say(y,q,U)}" for q in y["dengede"]) + "."
    q = y["aciklama"]["k"]
    return (f"yalnız {g.kisa(U[0])} ölçülebiliyor. Onun içinde " if y["hal"] == "tek_aile" else "") + f"{SONUC[q][1]} ({_say(y,q,U)})."


def _karsi(y):
    k, U = y["karsi"], list(y["aileler"].values())
    if not k:
        return "kurulmadı."
    if k["k"] == "nokta":
        return "ayrılık İstanbul genelini değil, tek bir noktayı yansıtıyor olabilir."
    if k["k"] == "yakinsama":
        return "sonraki koşularda ailelerden biri ötekinin sonucuna yaklaşabilir."
    if k["zayif"]:
        return f"belirgin değil; en yakını {SONUC[k['k']][0]} ({_say(y,k['k'],U)})."
    return f"{SONUC[k['k']][1]} ({_say(y,k['k'],U)})." + (f" {_ve([g.kisa(u) for u in k['yakin']])} içinde iki senaryo birbirine yakın." if k["yakin"] else "")


def _ayiran_sozu(y):
    """Önce tanımdan bağımsız ölçü, sonra tanımın parçası olan."""
    out, (ana,kar) = [], (y["aciklama"]["k"] if y["aciklama"] else y["dengede"][0], y["karsi"]["k"] if y["karsi"] else y["dengede"][1])
    for z in sorted(y["ayiran"],key=lambda z: z["tanimin_parcasi"]):
        if not z["urun"]:
            continue
        son = {"ayırıyor":"İki senaryoyu ayırıyor","ayırmıyor":"İki senaryoyu ayırmıyor","modeller uyuşmuyor":"Modeller aynı yönü göstermiyor","az üye":f"Bir grupta {AZ_UYE} üyeden az var, ayırdığı söylenemez"}[z["sonuc"]]
        ek = "kar hesabının girdisidir, ayrı kanıt sayılmaz" if z["k"] == "faz" else "senaryonun tanımındadır, ayrı kanıt sayılmaz" if z["tanimin_parcasi"] else "kar için ne gerekli ne yeterlidir" if z["k"] == "soguma" else ""
        if out:                                                # ikinci ölçünün üye sayıları JSON'da
            out.append(f"{ {'faz':'Kar koşullarına denk gelen yağış','yagis':'Merkezdeki yağış eşiği'}[z['k']] }: {a.kucuk(son) if son[0] != 'İ' else 'i' + son[1:]}; {ek}.")
            continue
        D = "; ".join(f"{SONUC[q][0]} üyelerinde " + ", ".join(f"{g.kisa(k)} {r[q][0]}/{r[q][1]}" for k,r in z["urun"].items()) for q in (kar,ana))
        out.append(f"{OLCU[z['k']]}. {a.buyuk(D)}. {son}" + (f"; {ek}." if ek else "."))
    z = next((z for z in y["ayiran"] if z["k"] == "soguma" and z["sonuc"] == "ayırıyor"),None)
    if {ana,kar} == {"kar","yagis"} and z:                     # −8 °C'nin şart olmadığını aynı kayıttan gösteren karşı örnek
        E = [f"{g.kisa(k)} {r['kar'][1]-r['kar'][0]}/{r['kar'][1]}" for k,r in z["urun"].items() if r["kar"][1] > r["kar"][0]]
        out.append("Soğuma kar gösteren üyelerde daha sık" + (f", ama şu kadarı −8 °C'ye inmeden kar gösteriyor: {', '.join(E)}." if E else "."))
    return out


def _sonraki(y, tasiyan=None):
    s = y["sonraki"]
    if s["k"] == "eksik":
        return "eksik günlerin ya da üyelerin tamamlanması."
    P = ", ".join(f"{g.kisa(k)} {v[0]}/{v[1]}" + (f" ({v[2]} belirsiz)" if v[2] else "") for k,v in s["simdi"].items())
    return OLCU[s["k"]] + (f"; şimdi {P}" if P else "") + (f". Önce {NOKTA[tasiyan[1]]} dışındaki noktalarda kar eşiğine bakılacak" if tasiyan else "") + (". İkinci bir ailenin de bu günleri ölçmesi gerekiyor" if s["ikinci_aile"] else "") + "."


def _eksik(p):
    y, T = p["yorum"], {}
    for x in y["eksik"]:
        T.setdefault((x["neden"],tuple(x["gunler"])),[]).append(g.kisa(x["urun"]))
    L = [f"{_ve(U)}: {n}" + (f" ({g._gunler(list(d))} yok)" if d else "") for (n,d),U in T.items()]
    yok = [ad for q,ad in (("ivt","nem taşınımı"),("profil","dikey sıcaklık ve nem profili")) if not p["kapsam"][q]]
    return "; ".join(L + ([_ve(yok) + " bu günleri kapsamıyor"] if yok else []))


def yer_sozu(h, esik):
    """Bir günde GEFS ile IFS'in kar farkı: önce nokta denetimi, tek noktaya bağlı değilse merkezdeki koşullar."""
    if not h or h["neden"]:
        return []
    x,y = [h["urunler"][k] for k in URUN]
    ikili = lambda p,q: f"GEFS {p}/{x['n']}, ECMWF IFS {q}/{y['n']}"
    L = [f"{a._tarih(h['gun'])}, dört noktadan en az birinde kar eşiği: {ikili(x['kar'],y['kar'])}."]
    for q in h["duyarli"]:
        L.append(f"{NOKTA[q]} çıkarılınca {ikili(x['haric'][q],y['haric'][q])}. Farkı bu nokta taşıyor; İstanbul geneline yaymıyorum. GEFS 0,5°, IFS 0,25° aralıklı ızgaradan okunur, daha küçük ayrıntı burada görünmez.")
    if h["duyarli"]:
        return L
    L.append(f"Hangi nokta çıkarılırsa çıkarılsın fark aynı yönde ve en az {esik:g} puan kalıyor.")
    for c in h.get("ortak_hucre") or []:
        L.append(f"{_ve([NOKTA[q] for q in c['nokta']])} {g.kisa(c['model'])} için aynı hücredir; ikisi birlikte çıkarılınca fark " + ("sürmüyor." if c["duyarli"] else "yine sürüyor."))
    if h.get("fizik_puan"):
        m,n = x["merkez_fizik"],y["merkez_fizik"]
        AD = {"yagis":"günlük yağış ≥ 1 mm","faz":"kar koşullarına denk gelen yağış ≥ 1 mm","soguk_yagis":f"{SOGUK} saatlerinde yağış ≥ 1 mm"}
        L.append("Merkezde " + "; ".join(f"{AD[q]} {ikili(m[q],n[q])}" for q in ("yagis","faz","soguk_yagis")) + ".")
        B = h["birlikte_degisen"]
        if "faz" in B and "yagis" in h["degismeyen"]:
            L.append("Yağışlı üyelerin payı yakın; kar farkıyla birlikte değişen, yağışın kar koşullarına denk gelmesi. Neden kanıtı değildir.")
        elif B:
            L.append(f"Kar farkıyla birlikte değişen: {_ve([AD[q] for q in ('yagis','faz','soguk_yagis') if q in B])}. Neden kanıtı değildir.")
        else:
            L.append("Merkezdeki bu ölçülerin hiçbiri kar farkıyla birlikte değişmiyor; farkın kaynağı bu kayıttan söylenemiyor.")
    return L


def _oncul_sozu(p):
    o = p.get("oncul")
    if not o or not o["ortak"]:
        return []
    d = lambda r: a.eksi(f"{r['fark']:+.1f}") + " °C"
    U = o["urun"]
    s = "Geçişten önceki iki günde Batı Rusya'da 850 hPa sıcaklığı, geçişi İstanbul'da soğumaya bağlanan üyelerde ötekilere göre " + ", ".join(f"{g.kisa(k)} {d(U[k]['once'])} ({U[k]['once']['ters']}/{U[k]['once']['olculen'][0]} üye ters yönde)" for k in URUN) + "."
    if all(U[k]["gecis_gunu"] and U[k]["gecis_gunu"]["fark"] is not None for k in URUN):
        s += " Geçiş gününde " + ", ".join(f"{g.kisa(k)} {d(U[k]['gecis_gunu'])}" for k in URUN) + "; bu gün öncü sayılmaz."
    return [s + " Model içi farktır, tahmin gücü ölçülmedi."]


def _donem_eki(p, R):
    """GEFS'te geçişe bağlanan soğuma ve aynı gün kar; dünkü sayı varsa yalnız revizyon35'ten."""
    b = p["bag"].get("gefs16")
    if set(p["bag"]) != {"gefs16"} or not b["bagli"]:
        return ""
    t = next((u for u in R.get("pencereler") or [] if u["tur"]=="dönem" and [u["start"],u["end"]] == [p["start"],p["end"]]),{})
    U = t.get("urunler",{}).get("gefs16",{})
    x,y = U.get("gecis",{}), U.get("kar",{})
    if x.get("soz") in ("arttı","azaldı") and y.get("soz")=="benzer" and x.get("kosu")==y.get("kosu") and not b["ayri_kosu"] and x.get("ayni_gun_kar"):
        say = lambda q: f"{q[0]}/{q[1]}" + (f" ({q[2]} belirsiz)" if q[2] else "")
        m,n = x["ayni_gun_kar"]
        return (f" Dünden bugüne geçişe bağlanan soğuma {say(x['dun'])} → {say(x['bugun'])}, soğuma gününde kar eşiği {m} → {n} üye; dönemin tamamında kar eşiği ise {say(y['dun'])} → {say(y['bugun'])}." +
                " Dönem toplamı az değişirken karın soğuma gününe denk geldiği üye sayısı değişti.")
    u = b["ayni_gun_kar_belirsiz"]
    return f" Geçişe bağlanan soğuma {b['bagli']} üyede; {b['ayni_gun_kar']} tanesinde aynı gün kar eşiği de aşılıyor" + (f", {u} üyede kar belirsiz." if u else ".")


def _tek_satir(p, R, ad):
    y = p["yorum"]
    if y["hal"] == "yetersiz":
        D = sorted({d for x in p["eksik"].values() for d in x["gunler"]})
        return ad + ": açıklama seçilmedi, tam ölçüm yok" + (f"; eksik günler {g._gunler(D)}" if D else "") + ". Bu, sakin hava demek değildir."
    U = list(y["aileler"].values())
    if y["hal"] in ("ortak","tek_aile"):
        s = f"{ad}: " + (f"yalnız {g.kisa(U[0])} ölçülebiliyor; " if y["hal"] == "tek_aile" else "") + f"{SONUC[y['aciklama']['k']][0]}, {_say(y,y['aciklama']['k'],U)}."
        if not y["karsi"]["zayif"]:
            s += f" Karşı senaryo {SONUC[y['karsi']['k']][0]}, {_say(y,y['karsi']['k'],U)}."
    elif y["hal"] == "ayrisma":
        s = f"{ad}: aileler ayrılıyor; " + ", ".join(f"{g.kisa(k)} {' ile '.join(SONUC[q][0] + ' ' + _uye(y['uyeler'][k],q) for q in y['aciklama']['onde'][k])}" for k in U) + "."
    else:
        s = f"{ad}: {_aciklama(y)}"
    if p["tur"] != "dönem":
        T = {}
        for d,Q in y["nokta"]["duyarli"].items():
            T.setdefault(tuple(Q),[]).append(d)
        for Q,D in T.items():
            s += (f" {g._gunler(D)} için kar" if p["tur"] != "gün" else " Kar") + f" farkını yalnız {_ve([NOKTA[q] for q in Q])} taşıyor."
    return s + (_donem_eki(p,R) if p["tur"] == "dönem" else "") + (" Sessiz izleniyor." if y["hal"] == "tek_aile" and p["sessiz"] else "")


def ozet(Y, Z):
    """Telefon özeti: sonuç, gerekçe, yorumu değiştirecek ölçüm. Dünden gelen bilgi kullanılmaz."""
    H = next((p for p in Z["pencereler"] if p["tur"] in ("aday","inceleme")),None)
    if not H:
        return Y["ozet"]
    y, U = H["yorum"], list(H["yorum"]["aileler"].values())
    t = _tasiyan(Z,y)
    uc = lambda K: "; ".join(f"{g.kisa(k)} {x['kar']} gösteriyor, {x['n']-x['kar']-x['bilinmiyor']} göstermiyor" + (f" ({x['bilinmiyor']} bilinmiyor)" if x["bilinmiyor"] else "") for k,x in ((k,y["uyeler"][k]) for k in K))
    kar = "" if not U else uc(U) if any(y["uyeler"][k]["bilinmiyor"] for k in U) else _say(y,"kar",U)          # bilinmeyen üye "göstermiyor" gibi okunmasın
    if y["hal"] == "yetersiz":
        say = uc([k for k in URUN if k in y["uyeler"]])
        ikinci, ucuncu = "Açıklama seçilmedi; " + (f"kar eşiği {say}." if say else "bu dönemin tam ölçümü yok ve eksik veri sakin hava demek değil."), "Yorumu değiştirecek ölçüm eksik günlerin ya da üyelerin tamamlanması."
        return [Y["ozet"][0],ikinci,ucuncu]
    if y["hal"] == "ayrisma":
        ikinci = f"en az bir noktada kar eşiği {kar}" + (f"; {a._tarih(t[0])} günündeki farkı {NOKTA[t[1]]} taşıyor" if t else "; aileler ayrılıyor, kazanan seçilmedi")
    elif y["hal"] == "dengede":
        ikinci = f"üyeler {SONUC[y['dengede'][0]][0]} ile {SONUC[y['dengede'][1]][0]} arasında dengede; en az bir noktada kar eşiği {kar}"
    else:
        q = y["aciklama"]["k"]
        ikinci = (f"yalnız {g.kisa(U[0])} ölçülebiliyor, " if y["hal"] == "tek_aile" else "ölçülen ailelerde ") + f"öne çıkan sonuç {SONUC[q][0]}; en az bir noktada kar eşiği {kar}"
        if y["karsi"] and y["karsi"].get("yakin") and not any(y["uyeler"][k]["bilinmiyor"] for k in U):
            ikinci += f"; {_ve([g.kisa(u) for u in y['karsi']['yakin']])} içinde {SONUC[y['karsi']['k']][0]} buna yakın"
    s = y["sonraki"]
    kisa = {"faz":"merkezde kar koşullarına denk gelen yağış","yagis":"merkezde yağış eşiği","soguma":f"merkezde {SOGUK}"}[s["k"]]
    if t:
        x = t[2]["urunler"]
        ucuncu = f"{NOKTA[t[1]]} dışındaki noktalarda kar eşiği; {a._tarih(t[0])} için şimdi " + ", ".join(f"{g.kisa(k)} {x[k]['haric'][t[1]]}/{x[k]['n']}" for k in URUN)
    else:
        P = ", ".join(f"{g.kisa(k)} {v[0]}/{v[1]}" + (f" ({v[2]} belirsiz)" if v[2] else "") for k,v in s["simdi"].items())
        ucuncu = kisa + (f"; şimdi {P}" if P else "; henüz ölçülemiyor")
    return [Y["ozet"][0],f"Gerekçe: {ikinci}.",f"Yorumu değiştirecek ölçüm: {ucuncu}."]


def metin(Y):
    Z = Y.get("sentez35")
    if not Z:
        return []
    from . import revizyon35
    L, R = ["","METEOROLOJİK DEĞERLENDİRME"], Y.get("revizyon35") or {}
    ANA = [p for p in Z["pencereler"] if p["tur"] in ("aday","inceleme")]
    if ANA:
        H = ANA[0]
        y, t = H["yorum"], _tasiyan(Z,H["yorum"])
        if H["tur"] == "inceleme":
            L.append(f"{H['ad']} bir inceleme aralığı. Aktif aday yok.")
        elif not H["ayri_eslesme"]:
            L.append(f"{H['ad']} kaydı bu koşuda ayrı eşleşmedi. Sistemin yönü belirsiz.")
        elif len(H["duzen"]["destek"]) >= 2 and not H["duzen"]["karsi"]:
            L.append(f"{H['ad']} için {_ve([aile.KISA[x] for x in H['duzen']['destek']])} genel düzeni destekliyor. Bu, İstanbul'da kar desteği değildir.")
        else:
            L.append(f"{H['ad']} takip kaydı. Genel düzen desteği: {_ve([aile.KISA[x] for x in H['duzen']['destek']] or ['yok'])}" + (f"; karşı: {_ve([aile.KISA[x] for x in H['duzen']['karsi']])}" if H["duzen"]["karsi"] else "") + ".")
        L.append("• En iyi desteklenen açıklama: " + _aciklama(y))
        L.append("• Karşı senaryo: " + _karsi(y))
        # Ayrılık varsa delil nokta denetimidir; yoksa senaryo gruplarının farkı.
        h = t[2] if t else Z["gun_farki"]
        icinde = lambda x: bool(x) and H["start"] <= x["gun"] <= H["end"]
        if not (icinde(h) and not h["neden"]):                  # ana ayrışma günü seçilmediyse pencerenin en büyük farkı; susmak "fark yok" gibi okunur
            h = max((x for x in Z["nokta_gunleri"]["gunler"] if icinde(x)),key=lambda x: abs(x["ifs_eksi_gefs_puan"]),default=None)
        A = yer_sozu(h,Z["esik_puan"])
        B = _ayiran_sozu(y) if y["ayiran"] else []
        if B:
            L.append("• İki senaryoyu ayıran ölçü, " + " ".join(B[:1]))
            L += ["  " + x for x in B[1:]]
        if A:
            L.append("• Model farkı: " + " ".join(A))
        diger = {d:Q for d,Q in y["nokta"]["duyarli"].items() if not h or d != h["gun"]}
        if diger:
            L.append("  Aynı denetimde " + "; ".join(f"{a._tarih(d)} farkını yalnız {_ve([NOKTA[q] for q in Q])} taşıyor" for d,Q in diger.items()) + ".")
        if y["nokta"]["ters"]:
            L.append(f"  {g._gunler(y['nokta']['ters'])} günündeki fark ise dönemin farkıyla ters yönde ve tek noktaya bağlı değil.")
        L += ["• " + x for x in _oncul_sozu(H)]
        if (x := revizyon35.one_cikar(Y)):
            L.append("• " + x)
        L.append("• Yorumu değiştirecek ölçüm: " + _sonraki(y,t))
        if (e := _eksik(H)):
            L.append("• Eksik veri: " + e + ".")
        if y["aile_ici_ayrilik"]:
            L.append("  ECMWF IFS ile AIFS farklı sonuç gösteriyor. Aynı ailedir; iki ayrı görüş sayılmadı.")
        if len(ANA) > 1:
            L.append("Öteki takip kayıtları. Günleri örtüşenlerin sayıları toplanmaz:")
            L += ["• " + _tek_satir(p,R,p["ad"]) for p in ANA[1:]]
    L.append("Günler ve dönemler, önde olan sonuç ve onu gösteren üyeler:")
    L += ["• " + _tek_satir(p,R,p["ad"]) for p in Z["pencereler"] if p["tur"] in ("gün","dönem")]
    if Z["nokta_gunleri"]["atlanan"]:
        L.append("Nokta denetimi yapılamayan günler: " + g._gunler([x["gun"] for x in Z["nokta_gunleri"]["atlanan"]]) + ". Bu günlerde iki modelin dört noktası tam ölçülmedi.")
    L.append("Sayılar model üyesidir, olasılık değildir. Aynı gün görülen soğuma, yağış ve kar aynı saat ya da aynı nokta demek değildir. Karsız yağış, dört noktada kar eşiğinin aşılmadığını söyler; yağmur olduğunu söylemez. AO, NAO, MJO ve stratosfer hiçbir açıklamanın dayanağı yapılmadı.")
    return L
