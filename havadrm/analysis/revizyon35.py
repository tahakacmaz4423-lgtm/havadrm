"""7B.3. Dünden bugüne ne değişti? İki ayrı soru:

`pencereler`: sabit tarihlerde model üyelerinin dağılımı. Aynı tarih aralığı iki günün girdisinde baştan sayılır.
`sistemler`: aynı kimlikle izlenen kaydın dönemi ve atmosfer desteği. Yalnız iki gün de eşleşen kaydın yönü okunur.
`izleme`: dün "yarın yeniden ölçülecek" denen büyük ölçekli işaret bugün ne oldu. `uzak`: 20. güne ulaşan sessiz dönemlerin kaydı.

Yalnız deneysel rapora açıklama ekler; aday, puan, oy, eşik ya da bildirim üretmez. Koşular arasında tekil üye eşleştirilmez.
"""
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from . import analiz35 as a, buyuk, gelisim as g

log = logging.getLogger(__name__)
KAPILAR = {"yalniz_balkan": "yalnız Balkan", "yalniz_kirim": "yalnız Kırım", "ikisi": "iki kapı"}

SURUM = 1


def sakla(G):
    # Yalnız ertesi gün aynı tarihleri aynı yöntemle yeniden gruplamak için.
    alan = ("bugun", "kesim", "sema", "uyeler", "koken", "buyuk")
    return {k: G[k] for k in alan if k in G} | {
        "surum": SURUM, "yeniden": bool(G.get("yeniden_kurulan")),
        "kaynaklar": [{k: r.get(k) for k in ("ad", "baslangic", "indirme", "yayin", "durum")}
                      for r in G["kaynaklar"] if r["ad"] in {a.KAYNAK[x] for x in (*a.URUN, "gefs35")}]}


def sayi(r, konu):
    if not r or r.get("eksik") or r.get("neden"):
        return None
    if konu == "gecis":
        x = r["gecis"]
        return [x["bagli"], r["eslesen"], x["gecis_olculemedi"] + x["baglanti_bilinmiyor"]]
    if konu == "kar":
        return [r["kar"], r["n"], r["kar_belirsiz"]]
    return [r["kar_ve_birikim"], r["n"], r["kar_belirsiz"] + r["kar_birikim_belirsiz"]]


def yon(p, q):
    """[gösteren, toplam, bilinmeyen]. Eksikler hangi yöne giderse gitsin kalan değişim."""
    x, n, e = p
    y, m, f = q
    if not (n == m > 0 and min(x, e, y, f) >= 0 and x+e <= n and y+f <= n):
        return "kapsam değişti"
    if y > x + e:
        return "arttı"
    if x > y + f:
        return "azaldı"
    return "belirsiz" if e or f else "aynı"


def zaman(s):
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else None
    except (ValueError, TypeError):
        return None


def engel(dun, simdi, kod, kosu):
    """İki koşunun karşılaştırılamama nedeni; yoksa boş."""
    for K, s in zip((dun, simdi), kosu):
        t = zaman(s)
        if K.bak(kod)["erisim"] != "kanıtlı" or not t or t > zaman(K.kesim):
            return "koşu veya veriye zamanında erişim doğrulanamadı"
        if neden := a.aile.yas_hali(s, K.bugun):
            return neden
    return "aynı veya daha eski koşu" if zaman(kosu[1]) <= zaman(kosu[0]) else ""


def soz(p, q):
    """Yönün metindeki adı. 10 puandan küçük fark (`analiz35.FARK`, raporun mevcut anlatım sınırı) yön diye yazılmaz."""
    y = yon(p, q)
    return "yönü belirsiz" if y == "belirsiz" else "benzer" if y in ("arttı", "azaldı") and abs(a.pay(q) - a.pay(p)) < a.FARK else y


def _kapida(R, kod, kosu, gunler):
    """Bağın okunduğu koşunun kapı satırları."""
    for K, k in a.seriler(R, kod, "kapi", gunler)[1]:
        if k == kosu:
            return K
    return {}


def kapi_sinir(R, kod, bas, son, kosu):
    """{kapı grubu: [en az, en çok]}: eksik geçiş ya da eksik 48 saat hangi yöne giderse gitsin gruptaki üye. Bağlı görünen üyenin öteki kapısı da bilinmiyor olabilir."""
    GN = a.gunler(a.kaydir(bas, -a.ONCE), son)
    K = _kapida(R, kod, kosu, GN)
    if not K:
        return None
    evren = a._cevir(next(iter(K.values())))[0]
    var, bos = {}, {}
    for y in ("nw", "ne"):
        v, e = frozenset(), frozenset()
        for d in GN:
            if d not in K:
                e = evren
                continue
            f = a._cevir(K[d])[1]
            ok = tam = f(K[d]["gecerli"])
            for h in a.gunler(d, a.kaydir(d, 2)):
                tam &= f(K[d].get("hedef_tam", {}).get(h, "0"))
            e |= (evren - ok) | (f(K[d][y]) & ok - tam)
            v |= frozenset().union(*(f(x[y]) & ok for h, x in K[d]["hedef"].items() if bas <= h <= son))
        var[y], bos[y] = v, e - v
    b, k, ub, uk = var["nw"], var["ne"], bos["nw"], bos["ne"]
    sinir = lambda kesin, olasi: [len(kesin), len(kesin | olasi)]
    return {"yalniz_balkan": sinir(b - k - uk, (b | ub) - k), "yalniz_kirim": sinir(k - b - ub, (k | uk) - b), "ikisi": sinir(b & k, (b | ub) & (k | uk))}


def bilesim(X, Y, sinirlar, toplam):
    """Kapı gruplarının her biri kendi içinde. Toplam aynı kalırken bileşim değişebilir; ikisi ayrı yazılır."""
    if None in sinirlar:
        return {"neden": "kapı satırları yeniden okunamadı"}
    out = {}
    for k in KAPILAR:
        (p, P), (q, Q) = (s[k] for s in sinirlar)
        out[k] = {"dun": X["kapi"][k], "bugun": Y["kapi"][k], "sinir": [[p, P], [q, Q]],
                  "yon": "arttı" if q > P else "azaldı" if p > Q else "aynı" if p == P == q == Q else "belirsiz"}
    D = {r["yon"] for r in out.values()}
    ne = "bileşimin yönü belirsiz" if D <= {"aynı", "belirsiz"} and "belirsiz" in D else "bileşim aynı" if D == {"aynı"} else "toplam aynı, bileşim değişti" if toplam == "aynı" else "bileşim değişti"
    return {"neden": "", "gruplar": out, "sonuc": ne}


def kapsam(X, Y, konu):
    """Karşılaştırmayı etkileyen veri farkları, iki rapor için ayrı."""
    L = []
    for ad, r in (("dün", X), ("bugün", Y)):
        L += [f"{ad} {a._tarih(d)} {n} saat ölçüldü; göstermeyen üyeler belirsiz sayıldı" for d, n in ((r or {}).get("kismi_gun") or {}).items()]
        if e := (sayi(r, konu) or [0, 0, 0])[2]:
            L.append(f"{ad} {e} üye belirsiz")
    if X is None or Y is None:
        L.append("model bugün yok; azalma sayılmadı" if Y is None else "model dün yoktu; artış sayılmadı")
    return L


def kiyas(X, Y, konu, dun, simdi, kod):
    p, q = sayi(X, konu), sayi(Y, konu)
    kosu = [(r or {}).get("kosu") for r in (X, Y)]
    out = {"dun": p, "bugun": q, "kosu": kosu, "yon": None, "kapsam": kapsam(X, Y, konu)}
    if p is None or q is None:
        return out | {"neden": " / ".join(
            ad + " " + ((r or {}).get("eksik") or (r or {}).get("neden") or "veri yok")
            for ad, r, v in (("dün", X, p), ("bugün", Y, q)) if v is None)}
    if neden := engel(dun, simdi, kod, kosu):
        return out | {"neden": neden}
    if konu == "gecis" and any(r["gecis_n"] != r["eslesen"] or r["yerel_n"] != r["eslesen"]
                               or None in r["oncu_gun"].values() for r in (X, Y)):
        return out | {"neden": "öncü gün veya ortak üye eksik"}
    if p[1] != q[1]:
        return out | {"neden": "üye sayısı değişti"}
    out.update(yon=yon(p, q), soz=soz(p, q), neden="")
    if konu == "gecis":
        out["kapilar"] = [X["kapi"], Y["kapi"]]
        out["ayni_gun_kar"] = [r["bagli_kar"]["ayni_gun"] for r in (X, Y)]
        # Aynı büyük ölçekli değişken, kaynak ve örnekleme. Üye grubu her gün yeniden oluşur.
        b, c = [r.get("buyuk") or {} for r in (X, Y)]
        out["oncu"] = {}
        if b.get("kaynak") and b["kaynak"] == c.get("kaynak"):
            for k, u in b["gruplar"].get("bagli", {}).get("once", {}).items():
                v = c["gruplar"].get("bagli", {}).get("once", {}).get(k)
                if k == "balkan" or not v or not all(
                        h.get("hata") and h["olculen"][0] == h["olculen"][1] for h in (u, v)):
                    continue
                out["oncu"][k] = {"kaynak": b["kaynak"], "dun": u, "bugun": v} | degisim(u, v)
        elif b.get("kaynak") and c.get("kaynak"):
            out["kapsam"].append("büyük ölçek iki koşuda ayrı örneklenmiş (" + " / ".join(buyuk.ZAMAN[x["kaynak"]] for x in (b, c)) + "); karşılaştırılmadı")
        if not out["oncu"]:
            out["oncu_not"] = "İki koşuda karşılaştırılabilir öncü farkı yok."
    return out


def degisim(u, v):
    """İki koşunun aynı işareti: yönü korundu mu, ± aralıkları örtüşüyor mu? Betimlemedir, sınama değildir."""
    return {"yon_ayni": u["fark"] * v["fark"] > 0, "aralik_ortusuyor": abs(v["fark"] - u["fark"]) <= u["hata"] + v["hata"]} if u.get("hata") and v.get("hata") else {}


# --- aynı kimlikle izlenen sistem --------------------------------------------------------------------------

def sistemler(dun, simdi, kd, ks):
    X, Y = ({o["id"]: o for o in R["olaylar"]} for R in (dun, simdi))
    kosu = [K.bak("gefs35")["baslangic"] for K in (kd, ks)]
    ayni = bool(all(map(zaman, kosu))) and zaman(kosu[1]) <= zaman(kosu[0])
    L = []
    for i in [*Y, *(i for i in X if i not in Y)]:
        x, y = X.get(i), Y.get(i)
        r = {"id": i, "onceki": x and [x["start"], x["end"]], "yeni": y and [y["start"], y["end"]], "puan": [x and x["puan"], y and y["puan"]], "kosu": kosu, "yon": None}
        if y is None:
            r["hal"] = "dönemi geçti" if x["end"] < simdi["gun"] else "bugün açık değil"
        elif x is None:
            ilk = y["takvim"].get("ilk_gorulen_gun")
            r["hal"] = "geri gelen" if ilk and ilk < simdi["gun"] else "yeni"
        else:
            r["hal"] = "eşleşti" if x["eslesti"] and y["eslesti"] else "yeniden eşleşti" if y["eslesti"] else "belirsiz"
        if x and y:
            u, v = (set(a.gunler(o["start"], o["end"])) for o in (x, y))
            r |= {"kayma_gun": (a.g(y["orta"]) - a.g(x["orta"])).days, "ortak": sorted(u & v), "gelen_gun": sorted(v - u), "giden_gun": sorted(u - v)}
        if r["hal"] == "eşleşti":
            r |= {"oy": {k: [x["oy"].get(k), y["oy"].get(k)] for k in a.aile.AD if k in x["oy"] or k in y["oy"]}, "gelen_isaret": sorted(set(y["isaretler"]) - set(x["isaretler"])), "giden_isaret": sorted(set(x["isaretler"]) - set(y["isaretler"]))}
            r["yon"] = None if ayni else y["yon"]                                # takibin kendi eğilim kuralı; burada yön hesaplanmaz
        r["neden"] = "yeni koşu yok" if ayni and r["hal"] == "eşleşti" else "" if r["hal"] == "eşleşti" else "iki gün de eşleşen kayıt değil"
        L.append(r)
    return L


def kesisen(simdi):
    """Aynı günleri paylaşan kayıtlar: üye sayıları toplanmaz."""
    O = simdi["olaylar"]
    return [{"kayit": [x["id"], y["id"]], "gun": sorted(o)} for i, x in enumerate(O) for y in O[i + 1:] if (o := set(a.gunler(x["start"], x["end"])) & set(a.gunler(y["start"], y["end"])))]


# --- dün izlenecek denen işaret ------------------------------------------------------------------------------

def _deger(r):
    return r and {k: r.get(k) for k in ("fark", "hata", "olculen", "ayni_yon", "ters", "gunler")}


def izleme(dun, D, S, kd, ks):
    """Dünkü raporun her penceresinde ve üye grubunda "yarın yeniden ölçülecek" denen işaretin aynı tarihlerdeki bugünkü değeri; bugün sıralamaya giren yeni işaret ayrıca.

    Yalnız iki koşu da ölçtüyse ve büyük ölçek aynı kaynaktan, aynı örneklemeyle okunduysa karşılaştırılır."""
    P = [(o["id"], o["start"], o["end"]) for o in dun["olaylar"]] or ([(None, *dun["pencere"])] if dun["pencere"] else [])
    L = []
    for kim, bas, son in P:
        if son < S["bugun"]:
            continue
        x, y = (g.incele(R, K, bas, son, True) for R, K in ((D, kd), (S, ks)))
        ay = {s["k"]: s["modeller"] for s in g.alternatifler(y)}
        for s in g.alternatifler(x):
            for kod, m in s["modeller"].items():
                k, z = m["yarin"]["isaret"], m["yarin"].get("zaman")
                if not k:
                    continue
                X, Y = x["bag"][kod], y["bag"].get(kod) or {"neden": "bugün bu dönemi bütünüyle ölçmüyor"}
                r = {"kayit": kim, "start": bas, "end": son, "urun": kod, "grup": s["k"], "zaman": z, "isaret": k, "kosu": [X["kosu"], Y.get("kosu")], "kaynak": [X["buyuk"]["kaynak"], (Y.get("buyuk") or {}).get("kaynak")],
                     "dun": _deger(X["buyuk"]["gruplar"][s["k"]][z][k]), "bugun": None, "sira": None, "yeni": None}
                L.append(r)
                b = Y.get("buyuk") or {}
                if neden := Y["neden"] or engel(kd, ks, kod, r["kosu"]) or b.get("neden") or ("büyük ölçek iki koşuda ayrı örneklenmiş" if r["kaynak"][0] != r["kaynak"][1] else ""):
                    r["neden"] = neden
                    continue
                Z = b["gruplar"].get(s["k"], {}).get(z)
                v = (Z or {}).get(k)
                if not v or v["fark"] is None:
                    r["neden"] = "bugün bu grupta üye yok" if not Z else v["neden"] if v else "işaret bugünkü kaynakta yok"
                    continue
                sira = [q for q, _ in buyuk.one_cikan(Z, len(Z))]
                r |= {"neden": "", "bugun": _deger(v), "sira": sira.index(k) + 1 if k in sira else None, "sayi": len(sira)} | degisim(r["dun"], v)
                n = ay.get(s["k"], {}).get(kod, {}).get("yarin", {}).get("isaret")
                if n and n != k:
                    r["yeni"] = {"isaret": n, "bugun": _deger(Z[n]), "dun": _deger(X["buyuk"]["gruplar"][s["k"]][z].get(n))}
        dunku = {(s["k"], kod) for s in g.alternatifler(x) for kod, m in s["modeller"].items() if m["yarin"]["isaret"]}
        for k, M in ay.items():
            for kod, m in M.items():
                if (n := m["yarin"]["isaret"]) and (k, kod) not in dunku:
                    z, Y = m["yarin"].get("zaman"), y["bag"][kod]
                    L.append({"kayit": kim, "start": bas, "end": son, "urun": kod, "grup": k, "zaman": z, "isaret": None, "kosu": [None, Y["kosu"]], "kaynak": [None, Y["buyuk"]["kaynak"]], "dun": None, "bugun": None, "sira": None,
                              "neden": "dün bu grupta izlenecek işaret yoktu", "yeni": {"isaret": n, "bugun": _deger(Y["buyuk"]["gruplar"][k][z][n]), "dun": None}})
    return L


# --- 20–35. günler ---------------------------------------------------------------------------------------

def uzak(A, L, bugun):
    """Zayıf uzak sinyal aday açmadan burada kalır: sayılar, eksik günler ve örtüşen EC46 haftaları."""
    out = []
    for r in A["dilimler"]:
        if r["tur"] != "dönem" or not r["sessiz"] or r["end"] < a.kaydir(bugun, 20):
            continue
        w = next(x for x in L if x["tur"] == "dönem" and x["start"] == r["start"])
        out.append({"start": r["start"], "end": r["end"], "aday": False, "bildirim": False, "aileler": r["aile"], "urunler": w["urunler"],
                    "eksik_gun": {k: m["olculmeyen"] for k, m in r["modeller"].items() if m.get("olculmeyen")}, "ec46": r["hafta"]})
    return out


def hesap(dun, simdi, A):
    """Eski ya da beklenmeyen biçimdeki dünkü kayıt raporu durdurmaz: karşılaştırma nedeniyle birlikte boş kalır."""
    try:
        return _hesap(dun, simdi, A)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, StopIteration) as e:
        log.warning("dünle karşılaştırma kurulamadı: %s", e, exc_info=True)
        return {"neden": "Dünün üye kaydı okunamadı."}


def _hesap(dun, simdi, A):
    D, S = (dun or {}).get("revizyon35"), simdi["revizyon35"]
    if not D or D.get("surum") != SURUM or D.get("sema") != S["sema"]:
        return {"neden": "Dünün uyumlu üye kaydı yok."}
    if D["bugun"] != a.kaydir(S["bugun"], -1) or D["yeniden"] != S["yeniden"]:
        return {"neden": "Ardışık ve aynı türde iki rapor yok."}
    for R in (D, S):
        t = zaman(R["kesim"])
        if not t or str(t.astimezone(ZoneInfo(a.TZ)).date()) != R["bugun"]:
            return {"neden": "Kesim tarihi uyuşmuyor."}
    if D["kesim"] != dun["kesim"] or D["bugun"] != dun["gun"]:
        return {"neden": "Geçmiş kaydı uyuşmuyor."}
    kd, ks = a.Kaynaklar(D), a.Kaynaklar(S)
    eski = {x["id"]: x for x in dun["olaylar"]}
    yeni = {x["id"]: x for x in simdi["olaylar"]}
    L = []
    for r in A["ana"] + A["dilimler"]:
        bas, son, kim = r["start"], r["end"], r["k"]
        x = g.incele(D, kd, bas, son, bas != son or r["tur"] != "gün")
        z = {"tur": r["tur"], "k": kim, "start": bas, "end": son, "ad": r["ad"], "urunler": {}}
        if r["tur"] == "aday":
            o = eski.get(kim)
            z["eslesme"] = ("yeni" if not o else "eşleşti" if o["eslesti"] and yeni[kim]["eslesti"] else "belirsiz")
            z["onceki_pencere"] = [o["start"], o["end"]] if o else None
        for kod in sorted(set(x["modeller"]) | set(r["modeller"])):
            U = {}
            for konu, alan in (("kar","modeller"), ("birikim","modeller"), ("gecis","bag")):
                U[konu] = kiyas(x[alan].get(kod), r[alan].get(kod), konu, kd, ks, kod)
            if U["gecis"]["yon"]:
                X, Y = x["bag"][kod], r["bag"][kod]
                U["gecis"]["bilesim"] = bilesim(X, Y, [kapi_sinir(R, kod, bas, son, q["kosu"]) for R, q in ((D, X), (S, Y))], U["gecis"]["yon"])
            z["urunler"][kod] = U
        L.append(z)
    return {"neden": "", "kesimler": [D["kesim"], S["kesim"]], "pencereler": L, "sistemler": sistemler(dun, simdi, kd, ks), "kesisen": kesisen(simdi),
            "izleme": izleme(dun, D, S, kd, ks), "uzak": uzak(A, L, simdi["gun"]),
            "tanim": "Gösteren, toplam, belirsiz. Yön yalnız aynı tarihlerin model üye sayısına aittir. Öncü farkları her koşunun kendi geçiş günlerine göre hesaplanır."}


# --- metin -----------------------------------------------------------------------------------------------

KONU = {"gecis": "soğuma bağlantısı", "kar": "kar eşiği", "birikim": "birikim eşiği"}
HAL = {"yeni": "bugün yeni; dünle karşılaştırılmadı", "geri gelen": "dünkü raporda yoktu, daha önce görülmüştü; güçlenme sayılmadı", "yeniden eşleşti": "dün eşleşmemişti; güçlenme sayılmadı",
       "belirsiz": "bu koşuda ayrı eşleşmesi yok; yön söylenmedi", "dönemi geçti": "dönemi geçti", "bugün açık değil": "bugün açık değil; bunun bir zayıflama olduğu gösterilmedi"}
_t = lambda t: f"{t[0]}/{t[1]}" + (f" ({t[2]} belirsiz)" if t[2] else "")
_z = lambda s: f"{a.an(s):%d.%m %H.%M}" if s else "bilinmiyor"


def _olculer(U, konular=("gecis", "kar", "birikim")):
    return [f"{KONU[q]} {_t(U[q]['dun'])} → {_t(U[q]['bugun'])}, {U[q]['soz']}" for q in konular if U[q]["yon"] and (q != "birikim" or U[q]["dun"][0] or U[q]["bugun"][0])]


def _pencere(x):
    ad = x["ad"] + (f" · kayıt {x['k']} ({x['eslesme']})" if x["tur"] == "aday" else " · inceleme" if x["tur"] == "inceleme" else "")
    L, yok = [ad + ":"], []
    for k, U in x["urunler"].items():
        if M := _olculer(U):
            b = U["gecis"].get("bilesim") or {}
            L.append(f"   {g.kisa(k)}, {'; '.join(M)}." + (" Kapılar: " + ", ".join(f"{ad} {b['gruplar'][q]['dun']} → {b['gruplar'][q]['bugun']}" for q, ad in KAPILAR.items()) + f"; {b['sonuc']}." if b.get("gruplar") and U["gecis"]["dun"][0] + U["gecis"]["bugun"][0] else ""))
        for q in ("gecis", "kar"):
            if not U[q]["yon"] and U[q]["neden"] and (U[q]["dun"] or U[q]["bugun"]):
                yok.append(f"{g.kisa(k)} {KONU[q]} ({U[q]['neden']})")
    if yok:
        L.append("   Karşılaştırılmadı: " + "; ".join(yok) + ".")
    return L if len(L) > 1 else [ad + ": karşılaştırılabilir güncel koşu yok."]


def _gunluk(L):
    """1–10. günlerden yalnız bir ölçüsü anlatım sınırını aşanlar; bugün ayrı."""
    out = []
    for x in L:
        if x["tur"] == "gün" and x["k"] != "bugün":
            P = [f"{g.kisa(k)} {KONU[q]} {_t(h['dun'])} → {_t(h['bugun'])}" for k, U in x["urunler"].items() for q, h in U.items() if h["yon"] and h["soz"] in ("arttı", "azaldı")]
            if P:
                out.append(f"{x['ad']} {', '.join(P)}")
    b = next((x for x in L if x["tur"] == "gün" and x["k"] == "bugün"), None)
    ne = sorted({h["neden"] for U in b["urunler"].values() for h in U.values() if h["neden"]}) if b else []
    olc = [f"{g.kisa(k)} {'; '.join(M)}" for k, U in b["urunler"].items() if (M := _olculer(U, ("kar",)))] if b else []
    return ([f"Bugün · {b['ad']}: " + ("; ".join(olc) if olc else "karşılaştırılmadı, " + "; ".join(ne)) + "."] if b else []) + ["1–10. günlerde aynı günün değişimi: " + ("; ".join(out) if out else "10 puanı geçen değişim yok") + "."]


def _sistem(r):
    ad = f"Kayıt {r['id']} ({r['hal']}): "
    if r["hal"] != "eşleşti":
        return ad + (f"{a._aralik(*r['yeni'] or r['onceki'])}; " + HAL[r["hal"]]) + "."
    k = r["kayma_gun"]
    oy = [f"{a.aile.KISA[q]} {p or 'yok'}" if p == s else f"{a.aile.KISA[q]} {p or 'yok'} → {s or 'yok'}" for q, (p, s) in r["oy"].items()]
    kay = f"{a._aralik(*r['onceki'])} → {a._aralik(*r['yeni'])}, {abs(k)} gün {'ileri' if k > 0 else 'geri'}; ortak {len(r['ortak'])} gün" + (f", eklenen {g._gunler(r['gelen_gun'])}, çıkan {g._gunler(r['giden_gun'])}" if r["gelen_gun"] else "") if k else f"{a._aralik(*r['yeni'])}, dönemi aynı"
    return ad + kay + ". Atmosfer desteği: " + ", ".join(oy) + f". 35 günlük GEFS puanı {r['puan'][0]} → {r['puan'][1]} ({_z(r['kosu'][0])} → {_z(r['kosu'][1])} UTC koşusu). " + (f"Takibin son yedi güne bakan yönü: {r['yon']}." if r["yon"] else "Yön söylenmedi, yeni koşu yok.")


def _isaret(k, r):
    if not r or r["fark"] is None:
        return "ölçülemedi"
    return f"{buyuk._sayi(k, r['fark'])} (" + (f"± {buyuk._sayi(k, r['hata'], False)}; " if r.get("hata") else "belirsizliği hesaplanamıyor; ") + f"{r['olculen'][0]}/{r['olculen'][1]} üye, {r['ayni_yon']} aynı yönde, {r['ters']} ters; {a._aralik(*r['gunler'])})"


def _izle(r):
    ad = f"   {g.kisa(r['urun'])}, “{g.ALTERNATIF[r['grup']]}” grubu, {buyuk.ORAN[r['zaman']]}: "
    if not r["isaret"]:
        n = r["yeni"]
        return ad + f"{r['neden']}. Bugün öne çıkan: {buyuk.ISARET[n['isaret']][0]} {_isaret(n['isaret'], n['bugun'])}."
    ad += buyuk.ISARET[r["isaret"]][0] + " "
    if r["neden"]:
        return ad + f"dün {_isaret(r['isaret'], r['dun'])}; bugün karşılaştırılamadı, {r['neden']}."
    s = ad + f"{_isaret(r['isaret'], r['dun'])} → {_isaret(r['isaret'], r['bugun'])}"
    if "yon_ayni" in r:
        s += "; işaretin yönü " + ("aynı" if r["yon_ayni"] else "ters döndü") + ", ± aralıkları " + ("örtüşüyor" if r["aralik_ortusuyor"] else "örtüşmüyor")
    s += f"; bugün {r['sayi']} işaret içinde {r['sira']}. sırada." if r["sira"] else "; bugün sıralanamıyor."
    if n := r["yeni"]:
        s += f" Bugün öne geçen: {buyuk.ISARET[n['isaret']][0]} {_isaret(n['isaret'], n['bugun'])}; dün {_isaret(n['isaret'], n['dun'])}."
    return s


def metin(R):
    if not R or R.get("neden"):
        return []
    L = ["", "AYNI TARİHLERDE NE DEĞİŞTİ?", "Dünkü ve bugünkü koşularda aynı dönem tek tek sayıldı. Bu sayılar olayın gerçekleşme olasılığını göstermez.",
         "Kar eşiği, dört noktadan en az birinde ulaşan üyedir; İstanbul geneli için söylenmez. Belirsiz üyeler sonucu çevirebiliyorsa yön söylenmez. 10 puandan küçük fark “benzer” yazılır."]
    if R["kesisen"]:
        L.append("Günleri kesişen kayıtlar toplanmaz: " + "; ".join(f"{x['kayit'][0]} ile {x['kayit'][1]} ({g._gunler(x['gun'])})" for x in R["kesisen"]) + ".")
    L += _gunluk(R["pencereler"])
    uzak = {(x["start"], x["end"]): x for x in R["uzak"]}
    for x in R["pencereler"]:
        if x["tur"] != "gün" and (x["tur"] != "dönem" or (x["start"], x["end"]) not in uzak):
            L += _pencere(x)
    L += ["", "İZLENEN SİSTEM NE OLDU?"]
    L += [_sistem(r) for r in R["sistemler"]] or ["İki günde de açık takip kaydı yok. İnceleme penceresi olay sayılmaz."]
    L += ["", "DÜN İZLENECEK DENEN İŞARETLER"]
    W = R["izleme"]
    if not any(r["isaret"] for r in W):
        L.append("Dünkü kayıtta büyük ölçekli üye değeri ya da ölçülebilen işaret yok; dünden bugüne öncü takibi yapılamadı.")
    if W:
        ilk = (W[0]["start"], W[0]["end"])
        L.append(f"{a._aralik(*ilk)}, dünkü raporun ilk dönemi. Her koşunun geçiş günleri ve üye grubu yeniden kurulur; değişimin nedeni gösterilmez.")
        L += [_izle(r) for r in W if (r["start"], r["end"]) == ilk]
        if any((r["start"], r["end"]) != ilk for r in W):
            L.append("Öteki dönemlerin işaretleri JSON dosyasında.")
    if R["uzak"]:
        L += ["", "20. GÜN VE SONRASI, SESSİZ İZLEME", "Aday açılmadı, bildirim yok. Bu dönemleri üye üye yalnız GEFS ölçüyor; tek ailenin sayısı kendi başına haber değildir."]
        for w in R["pencereler"]:
            if w["tur"] == "dönem" and (x := uzak.get((w["start"], w["end"]))):
                L += _pencere(w)
                if d := x["eksik_gun"].get("gefs16"):
                    L.append(f"   GEFS'in ölçmediği gün: {g._gunler(d)}.")
                if x["ec46"]:
                    L.append("   EC46 yalnız örtüşen haftalık bağlam: " + ", ".join(f"{a._aralik(e['start'], e['end'])} ({e['ortak_gun']} ortak gün)" for e in x["ec46"]) + ".")
    L.append("Her ölçünün koşu saati ayrı kaydedildi. Eksik veriler, günlük ayrıntılar ve karşılaştırma gerekçeleri JSON dosyasında.")
    return L


def one_cikar(A):
    """Telefon özetinin ikinci cümlesi: ilk dönemin aynı tarihlerdeki ana değişimi, varsa. Eksik üyeler ne gösterirse göstersin 10 puanı (`analiz35.FARK`) geçen fark aranır.

    Yerinden çıkan cümlenin sayıları teknik bölümde zaten durur. Özet üç cümleyi geçmez."""
    R = A["revizyon35"]
    X = next((x for x in R.get("pencereler") or [] if x["tur"] in ("aday", "inceleme")), None)
    if not X or len(A["ozet"]) != 3:
        return
    P = []
    for k, U in X["urunler"].items():
        M = []
        for q, ad in (("gecis", "soğuma bağlantısı"), ("kar", "en az bir noktada kar eşiği")):
            h = U[q]
            if h["yon"] in ("arttı", "azaldı"):
                (x, n, e), (y, _, f) = h["dun"], h["bugun"]
                if max(y - x - e, x - y - f) / n >= a.FARK:
                    M.append(f"{ad} {_t(h['dun'])} → {_t(h['bugun'])}")
        if M:
            P.append(f"{g.kisa(k)} " + ", ".join(M))
    if P:
        A["ozet"] = [A["ozet"][0], f"Dünden bugüne, aynı tarihlerde ({X['ad']}): " + "; ".join(P) + ".", A["ozet"][2]]
