"""7C.2. 15–35. günlerin sessiz izlemesi (deneme). Yalnız `araclar/izlem35.py` çağırır; rapora, takibe, bildirime ve hiçbir karara bağlı değildir.

Gruplar `uzak35` içinde kurulur ve burada değişmez: GEFS 00 UTC koşusunun aynı üyesinde iki önceki anda Batı Rusya, üç hedef anda Balkanlar ve Türkiye–Balkan.
Üstüne eklenenler: diziyi bozan an ve değerler, yuvarlanmış sıfırlar, blok içi ve sınır aşan pencereler, dünle tarih tarih karşılaştırma, ayrı EC46 bağlamı, kısa metin.

Değerler günde tek andır (00 UTC, İstanbul 03.00), gün ortalaması değildir. Tek aile vardır: yalnız sayılır, oy ya da destek çıkmaz. Pencereler tarih sırasıyla yazılır,
sayıya göre seçilmez ve sıralanmaz. Uzunluğu ayrı bloklar birbiriyle kıyaslanmaz. Koşulların art arda görülmesi taşınım yolu ya da neden göstermez.
"""
from __future__ import annotations

from collections import Counter

from . import aile, analiz35 as a, dallar35, hareket, senaryo35, systems, uzak35 as u

SEMA = 1
GRUP = {"111": "üç koşul da var", "011": "yalnız Batı Rusya koşulu yok", "101": "yalnız Balkan koşulu yok", "110": "yalnız yükseklik koşulu yok"}
KISA = {"rusya": "Batı Rusya", "balkan": "Balkan", "oluk": "yükseklik"}
YER = {"rusya": (0, 1), "balkan": (2, 3, 4), "oluk": (2, 3, 4)}                  # alanın okunduğu günler: beş tarihin sıraları
BLOK = ((15, 17), (18, 24), (25, 31), (32, 35))
TABLO_AY = (12, 1, 2)                                          # kayma tablosu bu aylarda başlayan eski koşulardan (araclar/vade_olcum.py)
EC_ALAN = {"s": ("2 m sıcaklığı", "°C"), "p": ("deniz seviyesi basıncı", "hPa")}
EC_YER = {"balkan": "Balkanlar", "rusya": "Batı Rusya"}


# --- diziyi bozan değerler ---------------------------------------------------------------------------------

def _degerler(gun: dict, no: list[int], D: list[str]) -> dict[int, dict[tuple[str, str], float | None]]:
    """{üye: {(alan, tarih): sapma}}; `uzak35` ile aynı sekiz değer."""
    S = {(k, D[i]): u._oku(gun, D[i], k, len(no)) for k, L in YER.items() for i in L}
    return {m: {q: v[j] for q, v in S.items()} for j, m in enumerate(no)}


def _grup(v: dict, D: list[str]) -> str:
    return u._grup([[v[k, D[i]] for i in L] for k, L in YER.items()])


def bozanlar(gun: dict, no: list[int], D: list[str]) -> dict:
    """111 olmayan üyelerde diziyi hangi tarihteki hangi model değeri bozuyor? Eksik değerli üye ayrı durur; eksiklik koşulun sağlanmadığı anlamına gelmez.

    Dosyada T850 0,1 °C, Z500 1 m adımla yazılıdır. Sıfır görünen değer eksi de olabilirdi: `sifir_eksi_olsa` böyle üyeler 111'e geçseydi kaç olacağını verir."""
    V = _degerler(gun, no, D)
    tam = {m: v for m, v in V.items() if None not in v.values()}
    S = [{"alan": k, "gun": D[i], "uye": sum(v[k, D[i]] >= 0 for v in tam.values()), "sifir": sum(v[k, D[i]] == 0 for v in tam.values())} for k, L in YER.items() for i in L]
    K = {m: [(q, x) for q, x in v.items() if x >= 0] for m, v in tam.items()}
    tek = [{"uye": m, "alan": q[0], "gun": q[1], "deger": x + 0.0} for m, L in K.items() if len(L) == 1 for q, x in L]
    return {"uye": len(tam), "eksik_uye": len(V) - len(tam), "anlar": S, "tek_deger": tek, "sifir_deger": sum(x["sifir"] for x in S),
            "sifir_eksi_olsa": sum(all(x <= 0 for x in v.values()) for v in tam.values())}


# --- bloklar -----------------------------------------------------------------------------------------------

def _blok_adi(bugun: str, hedef: list[str]) -> str | None:
    """Üç hedef günün tamamının içinde kaldığı blok; sınır aşan pencerede None."""
    x, y = ((a.g(d) - a.g(bugun)).days for d in (hedef[0], hedef[-1]))
    return next((f"{p}–{q}" for p, q in BLOK if p <= x and y <= q), None)


def _blok_say(gun: dict, no: list[int], P: list[str]) -> list[int]:
    """[en az bir 111 penceresi olan üye, üye, bilinmeyen]. Her üye bir kez; bir penceresi bile eksik ve başka 111'i olmayan üye bilinmiyor."""
    X = {}
    for d in P:
        D = [a.kaydir(d, i) for i in range(-2, 3)]
        for m, v in _degerler(gun, no, D).items():
            X.setdefault(m, []).append(_grup(v, D))
    var = sum("111" in L for L in X.values())
    return [var, len(no), sum("111" not in L and "eksik" in L for L in X.values())]


# --- dünle karşılaştırma ------------------------------------------------------------------------------------

def dunden(R: dict, G: dict, dun: dict | None) -> dict:
    """Aynı beş tarih, aynı ürün ve örnekleme, iki ayrı doğrulanmış koşu. Üye eşleştirilmez, yalnız grup büyüklüğü. Bir gün ya da üye eksikse yön yazılmaz.

    `soz` üye oynamasının kaba süzgecidir (`senaryo35._soz`). Örtüşen pencereler çok olduğundan birkaçı rastlantıyla da süzgeci aşar; doğrulanmış değişim değildir."""
    if "onceki" not in R:
        return {"var": False, "neden": "dünün girdisi verilmedi" if not dun else R.get("fark_yok") or R.get("neden") or "karşılaştırılamadı"}
    P = {}
    for d, x in R["pencereler"].items():
        if "fark" not in x:
            P[d] = {"neden": x.get("neden") or x["fark_yok"]}
            continue
        S = {k: [n - x["fark"]["ham"][k], n] for k, n in x["ham"].items() if k != "eksik"}
        P[d] = {"neden": "", "gruplar": S, "soz": senaryo35._soz(*([n, x["gecerli"], 0] for n in S["111"]))}
    (g0, n0, _), (g1, n1, _) = u._veri(dun), u._veri(G)
    B = []
    for b in R["bloklar"]:
        T = a.gunler(b["ilk"], a.kaydir(b["son"], -2))         # bugünün bloğu; dün de aynı takvim günlerinden sayılır
        x, y = _blok_say(g0, n0, T), _blok_say(g1, n1, T)
        tam = not x[2] and not y[2]
        B.append({"ilk": b["ilk"], "son": b["son"], "dun": x, "bugun": y, "soz": senaryo35._soz(x, y) if tam else None, "neden": "" if tam else "blokta eksik gün ya da üye var"})
    return {"var": True, "neden": "", "dun": R["onceki"], "pencereler": P, "bloklar": B}


# --- EC46: ayrı bağlam ---------------------------------------------------------------------------------------

def ec46(G: dict) -> dict:
    """EC46'nın kendi takvim haftaları. Haftalık topluluk ortalaması, 2 m sıcaklığı ve deniz seviyesi basıncı: GEFS'in 00 UTC T850 ve Z500 değerleriyle aynı değişken değildir.
    Bu yüzden oy, karşı oy ya da teyit üretmez. İşaret ters yazılıdır: Balkan ve Batı Rusya'da artı z normalden soğuk demektir; `sapma` doğal yöndedir (−z × sd)."""
    k = a.Kaynaklar(G).bak("ec46")
    r = {"kaynak": k["kaynak"], "kosu": k["baslangic"], "oy": None, "not": "Haftalık ortalama, 2 m sıcaklığı. GEFS'in 850 hPa anlarıyla karşılaştırılmadı ve onları desteklemiş ya da yalanlamış sayılmadı."}
    if k["durum"] != "güncel" or k["erisim"] != "kanıtlı":
        return r | {"neden": f"kaynak kullanılamıyor: {k['durum'] if k['durum'] != 'güncel' else k['erisim_not']}", "haftalar": []}
    try:
        t = u._an(k["baslangic"])
        if t > u._an(G["kesim"]):
            raise ValueError
    except (AttributeError, TypeError, ValueError):
        return r | {"neden": "model başlangıcı bilinmiyor ya da veri kesiminden sonra", "haftalar": []}
    if neden := aile.yas_hali(k["baslangic"], a.g(G["bugun"])):
        return r | {"neden": neden, "haftalar": []}
    S = systems.coefficients()["weekly"]["index"]
    ilk, son = a.kaydir(G["bugun"], 15), a.kaydir(G["bugun"], 35)
    gec = (a.Kaynaklar(G).L[k["kaynak"]].get("gecerli") or [None, None])
    L, bozuk = [], 0
    for w in G.get("ec46") or []:
        try:
            n = a.ortak(w["start"], w["end"], ilk, son)
        except (KeyError, TypeError, ValueError):
            bozuk += 1
            continue
        if not n:
            continue
        x = {"ilk": w["start"], "son": w["end"], "izlenen_gun": n, "vade": [(a.g(w[q]) - t.date()).days for q in ("start", "end")]}
        if a.g(w["start"]).weekday() or a.kaydir(w["start"], 6) != w["end"]:
            L.append(x | {"neden": "takvim haftası değil"})
        elif not all(gec) or w["start"] < gec[0] or w["end"] > gec[1]:
            L.append(x | {"neden": "kaynağın bildirdiği sürenin dışında"})
        elif not all(dallar35._sayi((w.get("z") or {}).get(q)) for q in EC_YER):
            L.append(x | {"neden": "Balkan ya da Batı Rusya değeri eksik"})
        else:
            L.append(x | {"neden": "", "sapma": {q: round(-w["z"][q] * S[q]["sd"], 1) for q in EC_YER}, "alan": {q: EC_ALAN[S[q]["field"]][0] for q in EC_YER},
                          "istanbul_2m": round(w["t_anom"], 1) if dallar35._sayi(w.get("t_anom")) else None})
    kapsanan = {d for x in L if not x["neden"] for d in a.gunler(x["ilk"], x["son"])}
    return r | {"neden": "" if L else "15–35. günlere düşen hafta yok", "haftalar": L, "okunamayan_hafta": bozuk, "eksik_gun": [d for d in a.gunler(ilk, son) if d not in kapsanan]}


# --- vade farkı ------------------------------------------------------------------------------------------------

def vade_olcumu(G: dict) -> dict:
    """7C.1 kaymayı rapor gününden, kayma tablosu ise model koşusunun başından sayar. Aynı üye değerlerinde iki sayımın farkı ve tablonun kapsamadığı vadeler. 7C.1'in çıktısı değişmez."""
    X = dallar35.analiz(G)["gunler"]
    out = {}
    for ad in ("gefs35", "gefs16"):
        r = {"uye_gun": 0, "iki_sayim_farkli": 0, "rapor_vadesiyle_degisen": 0, "kosu_vadesiyle_degisen": 0, "tablo_disi_uye_gun": 0, "tablo_disi_degisen": 0, "gun_farki": set()}
        tur = dallar35.KAYNAK[ad][1]
        for d, Y in X.items():
            x = Y[ad]
            if "neden" in x:
                continue
            fark = (a.g(G["bugun"]) - a.an(x["kosu"]).date()).days               # koşunun başladığı UTC günü
            e = [senaryo35._ekler(tur, "NCEP", b, x["oncu"])["kaymasiz"] for b in (G["bugun"], a.kaydir(G["bugun"], -fark))]
            if None in e:
                continue
            V = senaryo35._degerler(G, ad, x["oncu"])
            g = lambda V: {m: dallar35.dal(v["balkan"], v["oluk"]) for m, v in V.items()}
            ham, p, q = g(V), *(g(senaryo35._kaydir(V, y)) for y in e)
            r["uye_gun"] += len(V)
            r["iki_sayim_farkli"] += sum(p[m] != q[m] for m in V)
            r["rapor_vadesiyle_degisen"] += sum(p[m] != ham[m] for m in V)
            r["kosu_vadesiyle_degisen"] += sum(q[m] != ham[m] for m in V)
            r["gun_farki"].add(fark)
            T = hareket.tablo()["hafta"] if tur == "hareket" else systems.DRIFT_LEAD
            v = [(a.g(t) - a.g(G["bugun"])).days + fark for t in x["oncu"]]
            if min(v) < T[0] or max(v) > T[-1]:                 # 7C.1 burada tablonun uç katsayısını kullanmıştı
                r["tablo_disi_uye_gun"] += len(V)
                r["tablo_disi_degisen"] += sum(p[m] != ham[m] for m in V)
        out[ad] = r | {"gun_farki": sorted(r["gun_farki"])}
    return out


# --- toplu --------------------------------------------------------------------------------------------------------

def analiz(G: dict, dun: dict | None = None) -> dict:
    try:
        R = u.analiz(G, dun)
    except (KeyError, TypeError, ValueError, AttributeError):  # yalnız dünkü girdi bozuk olabilir; bugünün sayımı durmaz
        R = u.analiz(G) | {"fark_yok": "dünkü girdi okunamadı"}
    out = {"sema": SEMA, "gun": R["gun"], "kesim": R["kesim"], "sonradan": R["sonradan"], "kosu": R.get("kosu"), "aile": R["aile"],
           "an": "00 UTC (İstanbul 03.00), günde bir an; gün ortalaması değil", "ec46": ec46(G)}
    if "neden" in R:
        out |= {"neden": R["neden"], "dunden": {"var": False, "neden": R["neden"]}}
        return out | {"telefon": telefon(out)}
    gun, no, t = u._veri(G)
    P = {}
    for d, x in R["pencereler"].items():
        D = x["once"] + x["hedef"]
        P[d] = x | {"blok": _blok_adi(G["bugun"], x["hedef"])} | ({} if x["eksik_gun"] or "vade" not in x else {"bozan": bozanlar(gun, no, D)})
    out |= {"neden": "", "pencereler": P, "bloklar": R["bloklar"], "eksik_gun": R["eksik_hedef_gunleri"], "dunden": dunden(R, G, dun),
            "sinir_asan": [d for d, x in P.items() if x["blok"] is None], "kayma_mevsim_disi": t.month not in TABLO_AY}
    return out | {"telefon": telefon(out)}


# --- metin ----------------------------------------------------------------------------------------------------------

_ar = lambda x, y: a._aralik(x, y)
_t = a._tarih
_gunleri = senaryo35._gunleri
_utc = lambda s: f"{u._an(s):%d.%m %H.%M} UTC"


def _uye(k: int, n: int) -> str:
    return a.uye([k, n]).removeprefix("geçerli ") if k else f"{n} üyeden 0'ı"


def telefon_blogu(R: dict) -> dict | None:
    """Baştan belli kural: 18–24. günler; orada bilinmeyen üye varsa tarih sırasıyla ilk tam blok. Sayıya bakılmaz."""
    L = [R["bloklar"][1], *R["bloklar"]]
    return next((b for b in L if not b["ham"]["bilinmiyor"]), None)


def telefon(R: dict) -> list[str]:
    """En çok üç cümle: görülen dağılım, karşı örnek ve duyarlılık, eksik veri ve sonraki kontrol."""
    if R["neden"]:
        return [f"15–35. günler izlenemedi: {R['neden']}.", "Bu, hava değişmiyor demek değildir."]
    b = telefon_blogu(R)
    if not b:
        return ["15–35. günlerde bütün üyeleri tam bir dönem yok; dağılım yazılmadı.", "Bu, hava değişmiyor demek değildir."]
    h, k = b["ham"], b["duyarlilik"]
    n = h["var"] + h["yok"]
    ek = f"; bilinen model kaymasını çıkarma denemesinde sayı {h['var']} yerine {k['var']} oluyor" if not k["bilinmiyor"] else "; model kayması bu günlerde denenemedi"
    eksik = f"{_gunleri(R['eksik_gun'])} ölçülemedi; öteki tarihlere" if R["eksik_gun"] else "Bu tarihlere"
    return [f"GEFS'te {_uye(h['var'], n)}, {_ar(b['ilk'], b['son'])} içinde en az bir kez üç gün üst üste Balkanlar'ı, onlardan önceki iki gün de Batı Rusya'yı normalden serin gösteriyor; o üç günde Balkan–Türkiye hava yüksekliği de düşük.",
            f"{h['yok']} üyede bu sıra yok{ek}.",
            f"{eksik} yalnız GEFS bakıyor ve sayım sonraki koşuda yinelenecek; bu bir kar tahmini değildir."]


def _bozan_metni(b: dict) -> list[str]:
    L = ["    Koşulu bozan üye sayısı: " + "; ".join(f"{KISA[k]} " + ", ".join(f"{_t(x['gun'])} {x['uye']}" + (f" ({x['sifir']} sıfır)" if x["sifir"] else "") for x in b["anlar"] if x["alan"] == k) for k in YER) + "."]
    if b["tek_deger"]:
        C = Counter((x["alan"], x["gun"]) for x in b["tek_deger"])
        L.append(f"    Tek değer yüzünden dışarıda kalan {len(b['tek_deger'])} üye: " + ", ".join(f"{KISA[k]} {_t(d)} {n}" for (k, d), n in sorted(C.items(), key=lambda x: (x[0][1], x[0][0]))) + ".")
    return L


def _pencere_metni(R: dict, d: str, x: dict) -> list[str]:
    bas = f"  Hedef {_ar(x['hedef'][0], x['hedef'][-1])}, önceki iki gün {_ar(*x['once'])}" + (" [blok sınırını aşıyor]" if x["blok"] is None else "")
    if "neden" in x:
        return [bas + f": ölçülemedi, {x['neden']}" + (f" ({_gunleri(x['eksik_gun'])})" if x["eksik_gun"] else "") + "."]
    h, k, b = x["ham"], x["duyarlilik"], x["bozan"]
    diger = x["gecerli"] - sum(h[g] for g in GRUP)
    L = [bas + f", koşudan {x['vade'][0]}–{x['vade'][-1]} gün ileri", "    " + ", ".join(f"{g}: {h[g]}" for g in GRUP) + f", öteki gruplar: {diger} (tam {x['gecerli']} üye" + (f", eksik {h['eksik']}" if h["eksik"] else "") + ")."]
    L.append("    Kayma denemesi: " + (", ".join(f"{g}: {k[g]}" for g in GRUP) + f"; {x['degisen']} üye grup değiştiriyor." if k else "yapılamadı, tablo bu vadeyi kapsamıyor."))
    L += _bozan_metni(b)
    if b["sifir_deger"]:
        L.append(f"    Sıfıra yuvarlanmış {b['sifir_deger']} değer var; hepsi eksi olsaydı 111 en çok {b['sifir_eksi_olsa']} olurdu.")
    F = R["dunden"]
    if F["var"]:
        f = F["pencereler"][d]
        L.append("    Dünkü koşu, aynı beş tarih: " + (f"kıyaslanamadı, {f['neden']}." if f["neden"] else ", ".join(f"{g}: {f['gruplar'][g][0]} → {f['gruplar'][g][1]}" for g in GRUP) + f"; 111 {f['soz']}."))
    return L


def _ec_metni(E: dict) -> list[str]:
    L = ["", "EC46 HAFTALARI (ayrı bağlam)", E["not"]]
    if E["neden"]:
        return L + [a.buyuk(E["neden"]) + "."]
    s = lambda v: a.eksi(f"{v + 0.0:+.1f}") + " °C"
    L.append(f"Koşu {_utc(E['kosu'])}. Değerler 2 m sıcaklığının haftalık ortalama sapmasıdır; eksi normalden soğuk demektir.")
    for x in E["haftalar"]:
        bas = f"  {_ar(x['ilk'], x['son'])} (izlenen {x['izlenen_gun']} gün): "
        L.append(bas + (x["neden"] + "." if x["neden"] else ", ".join(f"{EC_YER[k]} {s(v)}" for k, v in x["sapma"].items()) + (f", İstanbul {s(x['istanbul_2m'])}" if x["istanbul_2m"] is not None else "") + "."))
    return L + ([f"  Hafta bilgisi olmayan günler: {_gunleri(E['eksik_gun'])}."] if E["eksik_gun"] else [])


def metin(R: dict) -> str:
    L = [f"15–35. günlerin sessiz izlemesi, deneme. {_t(R['gun'])}, veri kesimi {_utc(R['kesim'])}.",
         "Bu girdi o sabah canlı alınmadı, arşivden sonradan kuruldu." if R["sonradan"] else "Girdi o anda alınan model verisidir.", "", "KISA ÖRNEK", *R["telefon"], "", "TEKNİK EK"]
    if R["neden"]:
        return "\n".join(L + [f"GEFS dizisi kurulamadı: {R['neden']}."] + _ec_metni(R["ec46"]))
    L += [f"GEFS 00 UTC koşusu {_utc(R['kosu'])}. Her tarih günün tek anıdır: 00 UTC, İstanbul 03.00. Gün ortalaması değildir. Tek aile olduğu için yalnız sayılır.",
          "Üç basamak: önceki iki günün ikisinde de Batı Rusya 850 hPa sıcaklığı normalin altında; üç hedef günün üçünde de Balkan 850 hPa sıcaklığı normalin altında; aynı üç günde Türkiye–Balkan 500 hPa yüksekliği normalin altında.",
          "; ".join(f"{k}: {v}" for k, v in GRUP.items()) + ". 0, o koşulun en az bir günde sağlanmadığını söyler; örneğin yüksekliğin hep yüksek olduğunu göstermez.",
          "Üye sayısı olasılık değildir. Sıra, havanın izlediği yolu ya da nedeni göstermez.",
          "Kayma denemesi haftalık tablodan, model koşusunun başından sayılan vadeyle yapıldı; tek günlere uygulanması sınanmadı."
          + (" Tablo Aralık–Şubat koşularından, bu koşu o ayların dışında." if R["kayma_mevsim_disi"] else ""),
          "", "BLOKLAR", "Her üye bir kez sayılır. Blokların uzunluğu ayrıdır, sayıları birbiriyle kıyaslanmaz. Blok sınırını aşan pencereler burada yok, aşağıda işaretli."]
    F = R["dunden"]
    for i, ((p, q), b) in enumerate(zip(BLOK, R["bloklar"])):
        h, k = b["ham"], b["duyarlilik"]
        s = f"  {p}–{q}. gün, {_ar(b['ilk'], b['son'])}, {b['pencere']} pencere: 111 görülen {h['var']}, görülmeyen {h['yok']}" + (f", bilinmeyen {h['bilinmiyor']}" if h["bilinmiyor"] else "") + "."
        s += f" Kayma denemesinde görülen {k['var']}" + (f", bilinmeyen {k['bilinmiyor']}." if k["bilinmiyor"] else ".") if k["var"] + k["yok"] else " Kayma denemesi yapılamadı."
        if F["var"]:
            f = F["bloklar"][i]
            s += f" Dünkü koşuda aynı tarihlerde {f['dun'][0]}: {f['soz']}." if not f["neden"] else " Dünle yön yazılmadı: " + f["neden"] + "."
        L.append(s)
    L += [f"  Ölçülemeyen hedef gün: {_gunleri(R['eksik_gun'])}."] if R["eksik_gun"] else []
    L += ["", "ÜÇ GÜNLÜK PENCERELER (tarih sırasıyla; örtüşürler, toplanmaz)"]
    L += [f"Dünkü koşu {_utc(F['dun']['kosu'])}{', sonradan kurulan girdiden' if F['dun']['sonradan'] else ''}. Üyeler iki koşu arasında eşleştirilmedi. “Arttı” ve “azaldı” kaba bir süzgeçtir; çok sayıda örtüşen pencerede rastlantıyla da çıkar, güçlenme kanıtı değildir."] if F["var"] \
        else [f"Dünle karşılaştırma yok: {F['neden']}."]
    for d, x in R["pencereler"].items():
        L += _pencere_metni(R, d, x)
    L += _ec_metni(R["ec46"])
    return "\n".join(L + ["", "Hava gözlemiyle karşılaştırma yapılmadı; bu sayımın kar ya da soğuk için başarısı bilinmiyor. Kış dışında ve başka yıllarda denenmedi. Aday, puan ya da bildirim üretilmez."])
