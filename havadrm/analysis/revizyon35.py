"""7B.3. Aynı tarih aralığı iki ayrı günün girdisinde baştan sayılır.
Yalnız deneysel rapora açıklama ekler. Koşular arasında tekil üye eşleştirilmez.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from . import analiz35 as a, gelisim as g

SURUM = 1


def sakla(G):
    # Yalnız ertesi gün aynı tarihleri aynı yöntemle yeniden gruplamak için.
    alan = ("bugun", "kesim", "sema", "uyeler", "koken", "buyuk")
    return {k: G[k] for k in alan if k in G} | {
        "surum": SURUM, "yeniden": bool(G.get("yeniden_kurulan")),
        "kaynaklar": [{k: r.get(k) for k in ("ad", "baslangic", "indirme", "yayin", "durum")}
                      for r in G["kaynaklar"] if r["ad"] in {a.KAYNAK[x] for x in a.URUN}]}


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


def kiyas(X, Y, konu, dun, simdi, kod):
    p, q = sayi(X, konu), sayi(Y, konu)
    kosu = [(r or {}).get("kosu") for r in (X, Y)]
    out = {"dun": p, "bugun": q, "kosu": kosu, "yon": None}
    if p is None or q is None:
        return out | {"neden": " / ".join(
            ad + " " + ((r or {}).get("eksik") or (r or {}).get("neden") or "veri yok")
            for ad, r, v in (("dün", X, p), ("bugün", Y, q)) if v is None)}
    for K, s in zip((dun, simdi), kosu):
        t = zaman(s)
        if K.bak(kod)["erisim"] != "kanıtlı" or not t or t > zaman(K.kesim):
            return out | {"neden": "koşu veya veriye zamanında erişim doğrulanamadı"}
        if neden := a.aile.yas_hali(s, K.bugun):
            return out | {"neden": neden}
    if zaman(kosu[1]) <= zaman(kosu[0]):
        return out | {"neden": "aynı veya daha eski koşu"}
    if konu == "gecis" and any(r["gecis_n"] != r["eslesen"] or r["yerel_n"] != r["eslesen"]
                               or None in r["oncu_gun"].values() for r in (X, Y)):
        return out | {"neden": "öncü gün veya ortak üye eksik"}
    if p[1] != q[1]:
        return out | {"neden": "üye sayısı değişti"}
    out.update(yon=yon(p, q), neden="")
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
                out["oncu"][k] = {"kaynak": b["kaynak"], "dun": u, "bugun": v}
        if not out["oncu"]:
            out["oncu_not"] = "İki koşuda karşılaştırılabilir öncü farkı yok."
    return out


def hesap(dun, simdi, A):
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
            z["urunler"][kod] = U
        L.append(z)
    return {"neden": "", "kesimler": [D["kesim"], S["kesim"]], "pencereler": L,
            "tanim": "Gösteren, toplam, belirsiz. Yön yalnız aynı tarihlerin model üye sayısına aittir. Öncü farkları her koşunun kendi geçiş günlerine göre hesaplanır."}


def metin(R):
    if not R or R.get("neden"):
        return []
    L = ["", "AYNI TARİHLERDE NE DEĞİŞTİ?", "Dünkü ve bugünkü koşularda aynı dönem tek tek sayıldı. Bu sayılar olayın gerçekleşme olasılığını göstermez."]
    def yaz(t):
        return f"{t[0]}/{t[1]}" + (f" ({t[2]} belirsiz)" if t[2] else "")
    for x in R["pencereler"]:
        if x["tur"] == "gün":
            continue
        ad = x["ad"]
        if x["tur"] == "aday":
            ad += f" · kayıt {x['k']} ({x['eslesme']})"
        elif x["tur"] == "inceleme":
            ad += " · inceleme"
        M = []
        for k, r in x["urunler"].items():
            t = []
            for q, isim in (("gecis","soğuma bağlantısı"), ("kar","kar eşiği")):
                h = r[q]
                if h["yon"]:
                    t.append(f"{isim} {yaz(h['dun'])} → {yaz(h['bugun'])}")
            if t:
                M.append(g.kisa(k) + " " + ", ".join(t))
        L.append(ad + " · " + (" / ".join(M) if M else "Karşılaştırılabilir güncel koşu yok."))
    L.append("Her ölçünün koşu saati ayrı kaydedildi. Eksik veriler, günlük ayrıntılar ve karşılaştırma gerekçeleri JSON dosyasında.")
    return L
