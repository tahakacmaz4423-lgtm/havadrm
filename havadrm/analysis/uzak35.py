"""7C.2. GEFS 00 UTC üyelerinde 2+3 gün. Yalnız çevrimdışı, betimleyici.

İlk iki tarihte Batı Rusya T850, sonraki üç tarihte Balkan T850 ve
Türkiye–Balkan Z500 sapmaları. Tekrarlanan anlar gün ortalaması değildir.
"""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from collections import Counter
from . import hareket, analiz35 as a, sentez35

GRUP = tuple(f"{i:03b}" for i in range(8)) + ("eksik",)
ALAN = ("rusya", "balkan", "oluk")
TANIM = ("Batı Rusya T850, önceki iki an", "Balkan T850, sonraki üç an",
         "Türkiye–Balkan Z500, sonraki üç an")


def _an(t):
    x = datetime.fromisoformat(t)
    if x.tzinfo is None:
        raise ValueError("saat dilimi yok")
    return x.astimezone(timezone.utc)


def _veri(G):
    h = G["buyuk"]["gefs16"]["hareket"]
    t = _an(h["kosu"])
    K = a.Kaynaklar(G)
    meta = K.bak("gefs35")
    kesim = _an(G["kesim"])
    if kesim.astimezone(timezone(timedelta(hours=3))).date().isoformat() != G["bugun"]:
        raise ValueError("İstanbul günü uyuşmuyor")
    if (t.time() != datetime.min.time() or meta["durum"] != "güncel"
            or not sentez35.temiz(K, "gefs35", h["kosu"]) or _an(meta["baslangic"]) != t):
        raise ValueError("GEFS 00 UTC koşusu doğrulanamadı")
    kanit = _an(meta["yayin"] or meta["indirme"])
    if not t <= kanit <= kesim:
        raise ValueError("kaynak zamanı uyuşmuyor")
    no = a.numaralar(h)
    if not no or set(no) != set(hareket.NO) or not isinstance(h["gun"],dict):
        raise ValueError("GEFS üye listesi doğrulanamadı")
    return h["gun"], no, t


def ek(k, vade):
    """Sadece duyarlılık. Haftalık kayma günlük değere taşınıyor. Dışa uzatma yok."""
    t = hareket.tablo()
    w, s = t["hafta"], t["isaret"][k]
    for i, (alt, ust) in enumerate(zip(w, w[1:])):
        if alt <= vade <= ust:
            f = (vade-alt)/(ust-alt)
            return s["sd"] * ((1-f)*s["kayma"][i] + f*s["kayma"][i+1])
    return None


def _grup(v):
    # Sıfır, eksi koşulunu sağlamaz. Bir alan bile eksikse sınıf bilinmiyor.
    if any(x is None for L in v for x in L):
        return "eksik"
    return "".join("1" if max(L) < 0 else "0" for L in v)


def _oku(gun,d,k,n):
    r = gun.get(d)
    v = r.get(k) if isinstance(r,dict) else None
    if not isinstance(v,list) or len(v) != n:
        return [None]*n
    return [x if type(x) in (int,float) and isfinite(x) else None for x in v]


def _say(L):
    c = Counter(L)
    return {k:c[k] for k in GRUP}


def _pencere(gun, no, t, bas, iz):
    D = [a.kaydir(bas,i) for i in range(-2,3)]
    r = {"once":D[:2], "hedef":D[2:], "eksik_gun":[d for d in D if d not in gun]}
    if r["eksik_gun"]:
        return r | {"neden":"gün eksik"}
    vade = [(date.fromisoformat(d)-t.date()).days for d in D]
    if min(vade)<0 or max(vade)>35:
        return r | {"neden":"koşu ufku dışında"}
    r["vade"] = vade
    sira = [(k,range(2) if k=="rusya" else range(2,5)) for k in ALAN]
    V = [[_oku(gun,D[i],k,len(no)) for i in ix] for k,ix in sira]
    E = [[ek(k,vade[i]) for i in ix] for k,ix in sira]
    ic = all(q is not None for L in E for q in L)
    ham, duyar = {}, {}
    for j,m in enumerate(no):
        v = [[l[j] for l in grup] for grup in V]
        ham[m] = _grup(v)
        if ic:
            duyar[m] = _grup([[None if x is None else x+y for x,y in zip(l,e)] for l,e in zip(v,E)])
    iz[bas] = (ham, duyar)
    r["ham"] = _say(ham.values())
    r["gecerli"] = len(no) - r["ham"]["eksik"]
    if not r["gecerli"]:
        return r | {"neden":"tam üye yok"}
    r["duyarlilik"] = _say(duyar.values()) if ic else None
    r["degisen"] = sum(ham[m]!=duyar[m] for m in no) if ic else None
    r["gecis"] = dict(sorted(Counter(ham[m]+">"+duyar[m] for m in no).items())) if ic else None
    return r


def _blok(ilk, son, iz, no):
    # Üç hedef günün tamamı blokta. Önceki iki gün blok dışında kalabilir.
    gun = a.gunler(ilk, a.kaydir(son,-2))
    def say(i):
        satir = [iz.get(d, ({},{}))[i] for d in gun]
        var = {m for m in no if any(q.get(m)=="111" for q in satir)}
        yok = {m for m in no if all(q.get(m,"eksik") not in ("111","eksik") for q in satir)}
        return {"var":len(var),"yok":len(yok),"bilinmiyor":len(no)-len(var)-len(yok),
                "tam_pencere":sum(bool(q) and "eksik" not in q.values() for q in satir)}
    return {"ilk":ilk,"son":son,"pencere":len(gun),"ham":say(0),"duyarlilik":say(1)}


def _tek(G):
    r = {"gun":G["bugun"],"kesim":G["kesim"],"sonradan":bool(G.get("yeniden_kurulan")),
         "pencereler":{}, "kaynak":"GEFS 00 UTC", "aile":"NCEP"}
    try:
        gun, no, t = _veri(G)
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError) as err:
        return r | {"neden":str(err) if isinstance(err,ValueError) else "GEFS günlük üye kaydı yok veya biçimi bozuk"}
    r["kosu"] = t.isoformat()
    r["eksik_hedef_gunleri"] = [d for i in range(15,36) if (d:=a.kaydir(G["bugun"],i)) not in gun]
    iz = {}
    for i in range(15,34):
        d = a.kaydir(G["bugun"],i)
        r["pencereler"][d] = _pencere(gun,no,t,d,iz)
    r["bloklar"] = [_blok(a.kaydir(G["bugun"],i), a.kaydir(G["bugun"],j),iz,no)
                    for i,j in ((15,17),(18,24),(25,31),(32,35))]
    return r


def analiz(G, dun=None):
    r = _tek(G)
    r["sema"] = 1
    r["tanim"] = TANIM
    if not dun or "neden" in r:
        return r
    e = _tek(dun)
    if ("neden" in e or a.kaydir(e["gun"],1)!=r["gun"] or _an(e["kosu"]) >= _an(r["kosu"])
            or _an(e["kesim"]) >= _an(r["kesim"])):
        return r | {"fark_yok":"dünkü girdi veya yeni koşu doğrulanamadı"}
    r["onceki"] = {k:e[k] for k in ("gun","kesim","kosu","sonradan")}
    for d,x in r["pencereler"].items():
        y = e["pencereler"].get(d)
        if not y or "neden" in x or "neden" in y or x["ham"]["eksik"] or y["ham"]["eksik"]:
            x["fark_yok"] = "iki koşuda aynı beş gün ve tam üyeler gerekli"
            continue
        x["fark"] = {z:{k:x[z][k]-y[z][k] for k in GRUP[:8]} if x[z] and y[z] else None
                     for z in ("ham","duyarlilik")}
    return r


def metin(R):
    L = [R["gun"]+" · 15–35. günler · yalnız GEFS, sessiz izleme",
         "Girdi "+("sonradan kuruldu" if R["sonradan"] else "kayıtlı model verisi")+".",
         "Batı Rusya’da ilk iki tarihte 850 hPa sıcaklığı, sonraki üç tarihte Balkanlar’da 850 hPa sıcaklığı ve Türkiye–Balkan bölgesinde 500 hPa yüksekliği normalin altında mı?",
         "Her gün yalnız 00 UTC anı kullanıldı. Aynı üye beş tarihte de koşulları sağlıyorsa bir kez sayıldı.",
         "Bu sıralama hava kütlesinin izlediği yolu veya İstanbul’da karı göstermez. Sayılar olasılık değildir."]
    if "neden" in R:
        return "\n".join(L + [R["neden"]])
    L.extend(["Koşu "+R["kosu"], "Her satır son üç tarihi verir. Örtüşen satırlar toplanmaz.",
              "Kayma denemesi haftalık katsayılarla yapıldı. Bu bir duyarlılık kontrolüdür."])
    L.append("Blok içinde üç hedef günü de sığan en az bir eşleşme. Her üye bir kez, bloklar farklı uzunluktadır.")
    for w in R["bloklar"]:
        def durum(q):
            return f"{q['var']} var, {q['yok']} yok, {q['bilinmiyor']} belirsiz" if q["var"]+q["yok"] else "karar verilemiyor"
        L.append(f"{w['ilk']} – {w['son']}  "+durum(w["ham"])+" · kayma denemesi "+durum(w["duyarlilik"]))
    L.append("Üç günlük aralıklar")
    if "onceki" in R:
        L.append("Önceki koşu "+R["onceki"]["kosu"]+(" (sonradan kuruldu)" if R["onceki"]["sonradan"] else ""))
    if R.get("fark_yok"): L.append(R["fark_yok"])
    for x in R["pencereler"].values():
        s=x["hedef"][0]+" – "+x["hedef"][-1]+"  "
        if "neden" in x:
            L.append(s+x["neden"]+" "+", ".join(x["eksik_gun"]))
            continue
        h,b = x["ham"],x["duyarlilik"]
        s+=f"{h['111']}/{x['gecerli']} üye"
        if h["eksik"]: s+=f", {h['eksik']} eksik"
        s+=f" · kayma denemesinde {b['111']}/{x['gecerli']}" if b else " · kayma tablosu kapsamıyor"
        if "fark" in x:
            s+=f" · dün aynı tarihlerde {h['111']-x['fark']['ham']['111']}/{x['gecerli']}"
        elif "onceki" in R:
            s+=" · dünkü veriyle kıyaslanamadı"
        L.append(s)
    return "\n".join(L)
