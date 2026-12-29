"""7C.1. Atmosferik grupların 35 günlük özeti (deneme). Yalnız `araclar/senaryo35.py` çağırır; rapora, takibe, bildirime ve hiçbir karara bağlı değildir.

Gruplar `dallar35` içinde, yerel sonuç okunmadan kurulur; burada yalnız özetlenir:
`gunler`: her hedef günde ürünlerin grupları, tek noktaya duyarlılık, karşı örnekler ve iki modelin nerede ayrıldığı. `bloklar`: 1–10 tek tek, sonra dört dönem; hangi gün
ölçüldü, hangisi neden ölçülemedi. `donemler`: takipteki açık adaylar ile inceleme aralığı, ayrı ayrı. `dunden`: art arda iki sabahın aynı tarihi, yalnız grup büyüklüğü.

Ürünler eşdeğer değildir. "desen" İstanbul gününün 00, 06, 12, 18 UTC ortalaması, normali data/desen.json; "hareket" günde bir an (00 UTC), normali data/hareket.json.
Bu yüzden iki model yalnız "desen" ile, aynı tarihte karşılaştırılır. GEFS'in vadeyle büyüyen soğuk kayması değerlerden çıkarılmamıştır; kayma çıkarılınca ve öteki
normal kullanılınca grubun ne kadar değiştiği `duyarlilik` içinde gösterilir, grubu değiştirmez. IFS'in kayması ölçülmedi.

Günler arasında üye sayısı toplanmaz, günlerin en yükseği aranmaz. Sapmalar blokaj, soğuk taşınımı, kar ya da neden göstermez.
"""
from __future__ import annotations

from datetime import date

import numpy as np

from . import analiz35 as a, dallar35 as m, hareket, revizyon35 as rv, sentez35, systems

SEMA = 1
IKILI = ("gefs16", "ifs_ens")                                  # iki ailenin aynı örneklemeli ürünü; başka çift karşılaştırılmaz
AD = {"gefs16": "GEFS günlük", "ifs_ens": "IFS günlük", "gefs35": "GEFS 00 UTC"}
KISA = {"gefs16": "GEFS", "ifs_ens": "IFS"}
ORNEKLEME = {"desen": "İstanbul gününün 00, 06, 12, 18 UTC ortalaması; 500 hPa'nın 06 ve 18 UTC değeri komşu 12 saatlik anlardan ara hesap",
             "hareket": "günde bir an, 00 UTC (İstanbul 03.00)"}
IKLIM = {"desen": "NCEP/NCAR 1991–2020 günlük ortalama, 21 günlük pencere (desen.json)", "hareket": "NCEP/NCAR 1991–2020, yedi günlük ortalamadan (hareket.json)"}
GRUP = {"serin_dusuk": "serin ve düşük", "serin_yuksek": "serin ve yüksek", "ilik_dusuk": "ılık ve düşük", "ilik_yuksek": "ılık ve yüksek",
        "karisik": "işareti değişen ya da sıfır", "eksik": "öncü verisi eksik"}
ODAK = "serin_dusuk"                                           # karşı örneklerin sorulduğu grup; sonuca bakılmadan baştan seçildi
ALAN = {"balkan": ("Balkanlar'da 850 hPa sıcaklığı", "°C", "serin", "ılık"), "oluk": ("Türkiye–Balkan 500 hPa yüksekliği", "m", "düşük", "yüksek")}
TELEFON = {"balkan": ("Balkan sıcaklığı", "Balkanlar'ı"), "oluk": ("Türkiye–Balkan üzerindeki 500 hPa yüksekliği", "bu yüksekliği")}
KAYMA_ILK = {"desen": 2, "hareket": 8}                         # kaymanın ölçüldüğü en yakın vade (gün); öncesi için sayı uydurulmaz


# --- duyarlılık ------------------------------------------------------------------------------------------

def _degerler(G: dict, kaynak: str, g: list[str]) -> dict[int, dict[str, list]]:
    """{üye: {alan: [iki öncü günün sapması]}}; `dallar35` ile aynı satırlar."""
    kod, tur, _ = m.KAYNAK[kaynak]
    B = G["buyuk"][kod][tur]
    R = [{"n": B["n"], "no": B["no"], "d": B["gun"][t]} if tur == "hareket" else B[t] for t in g]
    X = {k: [m._alan(r, k, a.numaralar(r)) for r in R] for k in ALAN}
    return {u: {k: [y.get(u) for y in v] for k, v in X.items()} for u in sorted({u for v in X.values() for y in v for u in y})}


def _doy(t: str) -> int:
    return systems._doy(date.fromisoformat(t))


def _ekler(tur: str, aile: str, bugun: str, g: list[str]) -> dict[str, dict | None]:
    """Sapmaya eklenecek düzeltmeler: {"oteki_normal": {alan: [2 gün]}, "kaymasiz": aynı ya da ölçülmediyse None}. Göstergeler ters yazılıdır (soğuk ve alçak artı);
    doğal yönde normal −nrm, kayması çıkarılmış sapma x + kayma olur."""
    D, H = systems.coefficients()["daily"]["index"], hareket.tablo()
    N = {k: ([-H["isaret"][k]["nrm"][_doy(t)] for t in g], [-D[k]["clim"][_doy(t)] for t in g]) for k in ALAN}       # (hareket, desen)
    kendi = int(tur == "desen")
    vade = [(a.g(t) - a.g(bugun)).days for t in g]
    if aile != "NCEP" or min(vade) < KAYMA_ILK[tur]:
        kay = None
    elif tur == "desen":
        kay = {k: np.interp(vade, systems.DRIFT_LEAD, systems.DRIFT["gfs05"][k]) * D[k]["sd"] for k in ALAN}
    else:
        kay = {k: np.interp(vade, H["hafta"], H["isaret"][k]["kayma"]) * H["isaret"][k]["sd"] for k in ALAN}
    return {"oteki_normal": {k: [x - y for x, y in zip(v[kendi], v[1 - kendi])] for k, v in N.items()},
            "kaymasiz": kay and {k: [float(x) for x in v] for k, v in kay.items()}}


def _kaydir(V: dict, ek: dict) -> dict:
    return {u: {k: [None if x is None else x + e for x, e in zip(v, ek[k])] for k, v in r.items()} for u, r in V.items()}


def _yon(v: list) -> str:
    return "eksik" if not all(m._sayi(x) for x in v) else "alt" if max(v) < 0 else "ust" if min(v) > 0 else "degisken"


def _say(L) -> dict[str, int]:
    L = list(L)
    return {k: L.count(k) for k in dict.fromkeys(L)}


def duyarlilik(G: dict, kaynak: str, x: dict) -> dict:
    """Normal ya da kayma başka türlü alınsaydı kaç üye grup değiştirirdi? Yalnız gösterilir."""
    _, tur, aile = m.KAYNAK[kaynak]
    V = _degerler(G, kaynak, x["oncu"])
    grup = lambda V: {u: m.dal(v["balkan"], v["oluk"]) for u, v in V.items()}
    ilk = {u: k for k, r in x["gruplar"].items() for u in r["no"]}
    out = {}
    for ad, ek in _ekler(tur, aile, G["bugun"], x["oncu"]).items():
        if ek is None:
            out[ad] = {"neden": "bu modelin kayması ölçülmedi" if aile != "NCEP" else "kayma bu kadar yakın vadede ölçülmedi"}
            continue
        Y = grup(_kaydir(V, ek))
        out[ad] = {"degisen": sum(ilk[u] != k for u, k in Y.items()), "gruplar": {k: n for k, n in _say(Y.values()).items()},
                   "ek": {k: [round(float(e), 2) for e in v] for k, v in ek.items()}}
    return out


# --- yerel sonuç -----------------------------------------------------------------------------------------

def noktalar(G: dict, kaynak: str, x: dict) -> dict:
    """Grup içinde kar eşiğini geçen üyeler nokta nokta; bir nokta (ve aynı model hücresini paylaşanlar birlikte) çıkarılınca kaç üye kalıyor?

    Yalnız aynı koşunun 24 saati, dört noktası ve bütün üyeleri tam satırında (`sentez35.nokta`). Eksikse sonuç bilinmiyor kalır."""
    kod = m.KAYNAK[kaynak][0]
    U = (G.get("uyeler") or {}).get(kod) or {}
    r = next((r for s in [U, *U.get("ek", [])] if (r := (s.get("ist") or {}).get(x["hedef"])) and r.get("kosu") == x["kosu"]), None)
    if x["yerel_not"] or not r or not sentez35.nokta(r):
        return {"neden": x["yerel_not"] or "dört noktanın tam kaydı yok"}
    f = a._cevir(r)[1]
    Y = {q: f(h) for q, h in r["kar_yer"].items()}
    H = {}
    if kod in (G.get("koken") or {}):                          # hücre yalnız GRIB arşivinden okunan modelde bilinir
        for q, h in sentez35.hucreler(kod).items():
            H.setdefault(tuple(h), []).append(q)
    ortak = [Q for Q in H.values() if len(Q) > 1]
    kalan = lambda S, Q: len(S & frozenset().union(*(v for q, v in Y.items() if q not in Q)))
    out = {}
    for k, z in x["gruplar"].items():
        S = frozenset(z["no"])
        if S:
            out[k] = {"nokta": {q: len(S & v) for q, v in Y.items()}, "haric": {q: kalan(S, [q]) for q in Y}, "ortak_hucre_haric": [{"nokta": Q, "kalan": kalan(S, Q)} for Q in ortak]}
    return {"neden": "", "hucre_adimi": sentez35.IZGARA[kod] if H else None, "gruplar": out}


def karsi(x: dict) -> dict:
    """Karşı örnekler: odak grubunda kar eşiğini geçmeyenler ve grubun dışında geçenler. İkisi de varsa grup karı ne gerektirir ne dışlar."""
    Y = {k: r["yerel"]["kar"] for k, r in x["gruplar"].items() if r["n"]}
    bilinen = any(v[0] + v[1] for v in Y.values())
    o = Y.get(ODAK)
    return {"olculdu": bilinen, "grupta_karsiz": o[1] if o and bilinen else None, "grup_disi_kar": {k: v[0] for k, v in Y.items() if k != ODAK and v[0]} if bilinen else None}


# --- iki model -------------------------------------------------------------------------------------------

def _yon_sayimi(G: dict, kaynak: str, x: dict, kaymasiz: bool = False) -> dict | None:
    V = _degerler(G, kaynak, x["oncu"])
    if kaymasiz:
        _, tur, aile = m.KAYNAK[kaynak]
        ek = _ekler(tur, aile, G["bugun"], x["oncu"])["kaymasiz"]
        if ek is None:
            return None
        V = _kaydir(V, ek)
    evren = {u for r in x["gruplar"].values() for u in r["no"]}
    return {k: {y: 0 for y in ("alt", "ust", "degisken", "eksik")} | _say(_yon(V[u][k]) if u in V else "eksik" for u in evren) | {"n": len(evren)} for k in ALAN}


def fark_yonu(p: list[int], q: list[int]) -> int:
    """[gösteren, üye, bilinmeyen] çiftinde q − p: ±1 ya da 0. Bilinmeyenler nereye giderse gitsin fark hem raporun anlatım sınırına (`analiz35.FARK`) hem de az üyeden
    doğan oynamanın `sentez35.HATA_KAT` katına ulaşmalı. Üyeler bağımsız sayıldığı için kaba bir süzgeçtir; olasılık ya da anlamlılık sınaması değildir."""
    def gecer(az, cok):
        x, n, y, k = az[0] + az[2], az[1], cok[0], cok[1]
        o = (x + y) / (n + k)
        return y / k - x / n >= max(a.FARK, sentez35.HATA_KAT * (o * (1 - o) * (1 / n + 1 / k)) ** .5)
    return 1 if gecer(p, q) else -1 if gecer(q, p) else 0


def ayrisma(G: dict, X: dict) -> dict:
    """GEFS ile IFS aynı hedef günde nerede ayrılıyor: sıcaklıkta mı, yükseklikte mi? Yön alan alan sayılır; iki alanın ikisi de her zaman yazılır, en büyük fark seçilmez."""
    if yok := [k for k in IKILI if "neden" in X[k]]:
        return {"neden": "; ".join(f"{KISA[k]}: {X[k]['neden']}" for k in yok)}
    S = {k: _yon_sayimi(G, k, X[k]) for k in IKILI}
    D = _yon_sayimi(G, "gefs16", X["gefs16"], True)
    out = {"neden": "", "alanlar": {}}
    for f in ALAN:
        yonler = lambda p, q: {y: fark_yonu(*([z[y], z["n"], z["eksik"]] for z in (p, q))) for y in ("alt", "ust")}
        r = yonler(S["gefs16"][f], S["ifs_ens"][f])
        k = D and yonler(D[f], S["ifs_ens"][f])
        out["alanlar"][f] = {"sayim": {u: S[u][f] for u in IKILI}, "ayrilan_yon": [y for y in r if r[y]], "ifs_eksi_gefs": r,
                             "gefs_kaymasiz": D and D[f], "kaymaya_duyarli": None if k is None else k != r,
                             "kaymasiz_ayrilan_yon": None if k is None else [y for y in k if k[y]]}
    out["ayrilan"] = [f for f, r in out["alanlar"].items() if r["ayrilan_yon"]]
    return out


# --- gün, blok, dönem ------------------------------------------------------------------------------------

def _urun(G: dict, k: str, x: dict) -> dict:
    if "neden" in x:
        return x
    try:
        return x | {"duyarlilik": duyarlilik(G, k, x), "noktalar": noktalar(G, k, x), "karsi": karsi(x)}
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
        return {"kaynak": k, "hedef": x["hedef"], "neden": f"ayrıntı hesaplanamadı ({type(e).__name__})"}


def _aileler(X: dict) -> list[str]:
    return sorted({m.KAYNAK[k][2] for k, x in X.items() if "neden" not in x})


def _kapsam(D: dict, ilk: str, son: str) -> dict:
    """Aralığın günleri: ürün ürün ölçülen ve neden ölçülemeyen. Sayı toplanmaz."""
    GN = a.gunler(ilk, son)
    ic = [d for d in GN if d in D]
    ol, ek = {}, {}
    for k in m.KAYNAK:
        ol[k] = [d for d in ic if "neden" not in D[d]["urunler"][k]]
        ek[k] = {}
        for d in GN:
            if d not in ol[k]:
                ek[k].setdefault(D[d]["urunler"][k]["neden"] if d in D else "gün 1–35 aralığının dışında", []).append(d)
    return {"gun": len(GN), "olculen": ol, "eksik": ek, "iki_aile": [d for d in ic if D[d]["ikisi"]], "tek_aile": [d for d in ic if len(D[d]["aileler"]) == 1],
            "olculmeyen": [d for d in GN if d not in D or not D[d]["aileler"]]}


def donemler(G: dict, D: dict) -> dict:
    """Kayıtlı açık adaylar ile inceleme aralığı ayrı durur. Kapanmış kayıt yalnız sayılır; burada aday açılmaz, kapatılmaz, puanlanmaz."""
    L = (G.get("takip") or {}).get("olay") or []
    okunur = [o for o in L if o.get("orta") and o.get("durum") and o.get("id") is not None]
    acik = [o for o in okunur if o["durum"] != "kapandı" and a.kaydir(o["orta"], 3) >= G["bugun"]]
    aday = [{"id": o["id"], "durum": o["durum"], "ilk": a.kaydir(o["orta"], -3), "son": a.kaydir(o["orta"], 3)} for o in acik]
    W = G.get("pencere")
    return {"aday": [x | {"kapsam": _kapsam(D, x["ilk"], x["son"])} for x in sorted(aday, key=lambda x: (x["ilk"], x["id"]))], "kapanan_kayit": len(okunur) - len(acik), "okunamayan_kayit": len(L) - len(okunur),
            "inceleme": W and {"ilk": W["start"], "son": W["end"], "kapsam": _kapsam(D, W["start"], W["end"])}}


# --- dünden fark -----------------------------------------------------------------------------------------

def _soz(p: list[int], q: list[int]) -> str:
    y = rv.yon(p, q)
    return "yönü belirsiz" if y == "belirsiz" else "benzer" if y in ("arttı", "azaldı") and not fark_yonu(p, q) else y


def dunden(dun: dict | None, G: dict, D: dict, DD: dict | None) -> dict:
    """Art arda iki sabahta aynı hedef günün grup büyüklüğü. Üyeler eşleştirilmez: ayrı koşuların aynı numarası aynı üye değildir. Eksik kapsam azalma sayılmaz."""
    if not dun:
        return {"var": False, "neden": "dünün girdisi verilmedi"}
    if DD is None:
        return {"var": False, "neden": "verilen girdi bir önceki günün değil"}
    if dun.get("sema") != G.get("sema"):
        return {"var": False, "neden": "iki girdinin biçimi farklı"}
    K = a.Kaynaklar(dun), a.Kaynaklar(G)
    out = {}
    for d in D:
        if d not in DD:
            continue
        R = {}
        for k in m.KAYNAK:
            x, y = DD[d]["urunler"][k], D[d]["urunler"][k]
            if n := [f"{ad}: {z['neden']}" for ad, z in (("dün", x), ("bugün", y)) if "neden" in z]:
                R[k] = {"neden": "; ".join(n)}
            elif not (D[d]["ikisi"] and DD[d]["ikisi"]):
                R[k] = {"neden": "ikinci aile yok; tek aileyle yön söylenmez"}
            elif neden := rv.engel(*K, k, (x["kosu"], y["kosu"])):
                R[k] = {"neden": neden, "kosu": [x["kosu"], y["kosu"]]}
            elif x["n"] != y["n"]:
                R[k] = {"neden": "üye sayısı değişti", "kosu": [x["kosu"], y["kosu"]]}
            else:
                P = {g: [[z["gruplar"][g]["n"], z["n"], z["gruplar"]["eksik"]["n"]] for z in (x, y)] for g in m.DALLAR[:5]}
                R[k] = {"neden": "", "kosu": [x["kosu"], y["kosu"]], "gruplar": {g: {"dun": p, "bugun": q, "soz": _soz(p, q)} for g, (p, q) in P.items()}}
        out[d] = R
    return {"var": True, "neden": "", "dun": dun["bugun"], "yeniden_kurulan": [bool(dun.get("yeniden_kurulan")), bool(G.get("yeniden_kurulan"))], "gunler": out}


# --- toplu -----------------------------------------------------------------------------------------------

def _gunler(G: dict) -> dict:
    out = {}
    for d, X in m.analiz(G)["gunler"].items():
        X = {k: _urun(G, k, x) for k, x in X.items()}
        A = _aileler(X)
        out[d] = {"urunler": X, "aileler": A, "ikisi": all("neden" not in X[k] for k in IKILI), "ayrisma": ayrisma(G, X)}
    return out


def analiz(G: dict, dun: dict | None = None) -> dict:
    D = _gunler(G)
    DD = _gunler(dun) if dun and dun.get("bugun") == a.kaydir(G["bugun"], -1) else None
    B = [{"k": b["k"], "ilk": b["ilk"], "son": b["son"], "kapsam": _kapsam(D, b["ilk"], b["son"])} for b in a.dilimler(G["bugun"])[1:]]
    R = {"sema": SEMA, "bugun": G["bugun"], "kesim": G["kesim"], "yeniden_kurulan": G.get("yeniden_kurulan"),
         "urunler": {k: {"ad": AD[k], "aile": f, "ornekleme": ORNEKLEME[t], "normal": IKLIM[t]} for k, (_, t, f) in m.KAYNAK.items()},
         "gunler": D, "bloklar": B, "donemler": donemler(G, D), "dunden": dunden(dun, G, D, DD)}
    return R | {"telefon": telefon(R)}


# --- metin -----------------------------------------------------------------------------------------------

_iki = lambda g: a._aralik(*g)
_uye = lambda k, n: a.uye([k, n]).removeprefix("geçerli ")
_liste = lambda L: ", ".join(L[:-1]) + " ve " + L[-1] if len(L) > 1 else "".join(L)
_an = lambda s: f"{s[8:10]}.{s[5:7]} {s[11:13]}.{s[14:16]} UTC"


def _gunleri(L: list[str]) -> str:
    """Ardışık günler tek aralık: 2–5 Ocak, 8 Ocak."""
    P: list[list[str]] = []
    for d in L:
        if P and a.kaydir(P[-1][1], 1) == d:
            P[-1][1] = d
        else:
            P.append([d, d])
    return ", ".join(a._tarih(x) if x == y else a._aralik(x, y) for x, y in P)


def telefon_gunu(R: dict) -> tuple[str | None, str, dict | None]:
    """Hangi gün anlatılır? Sonuca bakılmaz: önce inceleme aralığı, yoksa en yakın açık aday; içinde iki modelin birlikte ölçüldüğü ilk gün."""
    Z = R["donemler"]
    L = ([("inceleme aralığı", Z["inceleme"])] if Z["inceleme"] else []) + [("takipteki aday dönem", x) for x in Z["aday"]]
    for ad, x in L:
        if x["kapsam"]["iki_aile"]:
            return x["kapsam"]["iki_aile"][0], ad, x
    return None, L[0][0] if L else "", L[0][1] if L else None


def telefon(R: dict) -> list[str]:
    """En çok üç cümle: tarih, iki modelin ayrıldığı yer, yorumu değiştirebilecek sonraki ölçüm. Yüzde, olasılık, neden ya da uyarı yazılmaz."""
    d, ad, x = telefon_gunu(R)
    if x is None:
        return ["Kayıtlı aday dönem ya da inceleme aralığı yok; anlatılacak bir tarih seçilmedi."]
    if d is None:
        return [f"{_iki((x['ilk'], x['son']))} {ad} için GEFS ve IFS aynı günde birlikte ölçülemedi; modellerin ayrılıp ayrılmadığı bilinmiyor."]
    A, on, gun = R["gunler"][d]["ayrisma"], _iki(R["gunler"][d]["urunler"]["gefs16"]["oncu"]), a._tarih(d)
    son = f"Tarih {_iki((x['ilk'], x['son']))} " + ("inceleme aralığından" if ad == "inceleme aralığı" else "takipteki aday dönemden") + " alındı; bu bir kar tahmini değildir"
    if not A["ayrilan"]:
        return [f"{gun} için bakılan {on} günlerinde GEFS ile IFS, Balkan sıcaklığı ve 500 hPa yüksekliğinde belirgin biçimde ayrılmıyor.",
                "Sonraki koşuda bu iki günün değerleri yeniden ölçülecek; modeller ayrılırsa yorum değişir.", son + "."]
    P = []
    for f in A["ayrilan"]:
        r = A["alanlar"][f]
        y = r["ayrilan_yon"][0]
        say = lambda u: _uye(r["sayim"][u][y], r["sayim"][u]["n"]) if r["sayim"][u][y] else f"{r['sayim'][u]['n']} üyeden 0'ı"
        P.append(f"GEFS'te {say('gefs16')}, IFS'te {say('ifs_ens')} {on} boyunca {TELEFON[f][1]} normalden {ALAN[f][2 if y == 'alt' else 3]} gösteriyor")
    ne = " ve ".join(TELEFON[f][0] for f in A["ayrilan"])
    L = [(A["alanlar"][f]["kaymasiz_ayrilan_yon"], A["alanlar"][f]["ayrilan_yon"][0]) for f in A["ayrilan"]]
    kay = " ve GEFS'in bilinen kayması çıkarılınca ayrılık sınırın altına iniyor" if any(k is not None and y not in k for k, y in L) else ""
    return [f"{gun} için GEFS ve IFS {ne} konusunda ayrılıyor: " + "; ".join(P) + ".", f"Sonraki koşuda {on} için {ne} yeniden ölçülünce fark kapanırsa yorum değişir.", son + kay + "."]


def _yerel(v: list[int]) -> str:
    e, h, b = v
    return "bilinmiyor" if not e + h else f"{e} üye geçiyor, {h} geçmiyor" + (f", {b} bilinmiyor" if b else "")


def _nokta(r: dict, z: dict) -> str:
    T = [f"{sentez35.NOKTA[q]} {n}" for q, n in r["nokta"].items()]
    H = [f"{sentez35.NOKTA[q]} çıkınca {n}" for q, n in r["haric"].items() if n < z["yerel"]["kar"][0]]
    O = [f"aynı hücredeki {_liste([sentez35.NOKTA[q] for q in h['nokta']])} birlikte çıkınca {h['kalan']}" for h in r["ortak_hucre_haric"] if h["kalan"] < z["yerel"]["kar"][0]]
    return "nokta nokta " + ", ".join(T) + ("; kalan üye: " + ", ".join(H + O) if H + O else "; tek nokta çıkınca sayı değişmiyor")


def urun_metni(k: str, x: dict) -> list[str]:
    if "neden" in x:
        return [f"  {AD[k]}: ölçülemedi, {x['neden']}."]
    L = [f"  {AD[k]}, koşu {_an(x['kosu'])}, {x['n']} üye, öncü {_iki(x['oncu'])}" + (f"; {x['yerel_not']}" if x["yerel_not"] else "")]
    N = x["noktalar"].get("gruplar") or {}
    kar = any(z["yerel"]["kar"][0] for z in x["gruplar"].values())
    bos = not kar and x["karsi"]["olculdu"] and not any(z["yerel"]["kar"][2] for z in x["gruplar"].values())
    for g, z in x["gruplar"].items():
        if not z["n"]:
            continue
        s = f"    {a.buyuk(GRUP[g])}: {z['n']} üye"
        if z["duyarlilikta_kalan"] is not None:
            s += f", dar sınırda {z['duyarlilikta_kalan']}"
        L.append(s + ("." if bos else f". Kar eşiği, herhangi bir nokta: {_yerel(z['yerel']['kar'])}. Merkez: {_yerel(z['yerel']['merkez'])}."))
        if z["yerel"]["kar"][0] and g in N:
            L.append(f"      Kar eşiği {_nokta(N[g], z)}.")
    if bos:
        L.append("    Kar eşiğini hiçbir grupta geçen üye yok.")
    D = x["duyarlilik"]
    kay = D["kaymasiz"]
    L.append(f"    Öteki normal tablosuyla {D['oteki_normal']['degisen']} üye grup değiştirirdi. " + (f"GEFS'in bilinen kayması çıkarılsa {kay['degisen']} üye değiştirirdi; {GRUP[ODAK]} grubu {kay['gruplar'].get(ODAK, 0)} üye olurdu." if "degisen" in kay else a.buyuk(kay["neden"]) + "."))
    c = x["karsi"]
    if kar:
        L.append("    Karşı örnek: " + "; ".join([f"{GRUP[ODAK]} olup kar eşiğini geçmeyen {c['grupta_karsiz']}"] * bool(c["grupta_karsiz"])
                                              + [f"bu grubun dışında geçen {sum(c['grup_disi_kar'].values())} ({', '.join(f'{GRUP[g]} {n}' for g, n in c['grup_disi_kar'].items())})"] * bool(c["grup_disi_kar"])) + ".")
    return L


def ayrisma_metni(A: dict) -> list[str]:
    if A["neden"]:
        return []
    L = []
    for f, r in A["alanlar"].items():
        ad, _, alt, ust = ALAN[f]
        say = lambda q: f"{alt} {q['alt']}, {ust} {q['ust']}, değişken {q['degisken']}" + (f", eksik {q['eksik']}" if q["eksik"] else "") + f" ({q['n']} üye)"
        L.append(f"  {ad}: GEFS {say(r['sayim']['gefs16'])}; IFS {say(r['sayim']['ifs_ens'])}. " + ("Ayrılıyorlar" if r["ayrilan_yon"] else "Belirgin ayrılık yok")
                 + (", ama GEFS kayması çıkarılınca bu sonuç değişiyor." if r["kaymaya_duyarli"] else "."))
    return L


def _kapsam_metni(K: dict) -> list[str]:
    L = []
    for k in m.KAYNAK:
        s = f"  {AD[k]}: " + (f"ölçülen {_gunleri(K['olculen'][k])}" if K["olculen"][k] else "ölçülen gün yok")
        L.append(s + "".join(f"; {_gunleri(g)} eksik ({n})" for n, g in K["eksik"][k].items()) + ".")
    return L


def metin(R: dict) -> str:
    """Teknik ek. Tek aileyle ölçülen günlerde grup anlatılmaz, yalnız kapsam yazılır."""
    L = [f"Atmosferik senaryolar, deneme. {a._tarih(R['bugun'])}, veri kesimi {_an(R['kesim'])}."]
    if R["yeniden_kurulan"]:
        L.append("Bu girdi o sabah canlı alınmadı, arşivden sonradan kuruldu.")
    L += ["", "TELEFON İÇİN ÖRNEK", *R["telefon"], "", "TEKNİK EK", "Grup, hedef günden önceki iki günde iki sapmanın da aynı yönde kalmasıdır. Üye sayısı olasılık değildir; günler toplanmaz.",
          "İki model, ancak fark 10 puana ve az üyeden doğan oynamanın iki katına ulaşırsa “ayrılıyor” diye yazılır. Bu sınır sınanmadı.",
          "Dar sınır (1 °C ve 20 m) yalnız duyarlılık denemesidir. Bir noktanın eşiği geçmesi bütün şehir için kar demek değildir."]
    L += [f"{r['ad']} ({r['aile']}): {r['ornekleme']}. Normal: {r['normal']}." for r in R["urunler"].values()]
    L += ["İki GEFS satırı aynı ailedendir ve örneklemeleri ayrıdır; birleştirilmez, tek görüş sayılır."]
    Z = R["donemler"]
    L += ["", "KAYITLI DÖNEMLER"]
    L += ["Takipte açık aday yok." + (f" Kapanmış kayıt {Z['kapanan_kayit']}; olay diye anlatılmadı." if Z["kapanan_kayit"] else "")] if not Z["aday"] else []
    for x in Z["aday"]:
        L += [f"Aday {x['id']}, {_iki((x['ilk'], x['son']))} (takip kaydı, burada değerlendirilmedi):", *_kapsam_metni(x["kapsam"])]
    L += [f"İnceleme aralığı {_iki((Z['inceleme']['ilk'], Z['inceleme']['son']))}; aday değildir:", *_kapsam_metni(Z["inceleme"]["kapsam"])] if Z["inceleme"] else ["İnceleme aralığı yok."]
    L += ["", "BLOKLAR"]
    for b in R["bloklar"]:
        L += ["", f"{b['k']}. gün, {_gunleri(a.gunler(b['ilk'], b['son']))}"]
        K = b["kapsam"]
        if b["ilk"] != b["son"]:
            L += _kapsam_metni(K)
        if t := K["tek_aile"]:
            L.append(f"  {_gunleri(t)}: yalnız bir aile ölçülebildi; senaryo anlatılmadı.")
        if K["olculmeyen"] and b["ilk"] == b["son"]:
            L += _kapsam_metni(K)
        for d in a.gunler(b["ilk"], b["son"]):
            X = R["gunler"][d]
            if len(X["aileler"]) < 2:
                continue
            if b["ilk"] != b["son"]:
                L.append(f"  {a._tarih(d)}")
            L += [s for k in m.KAYNAK for s in urun_metni(k, X["urunler"][k])] + ayrisma_metni(X["ayrisma"])
    F = R["dunden"]
    L += ["", "DÜNDEN FARK (aynı hedef gün, yalnız grup büyüklüğü; üyeler eşleştirilmez)"]
    if not F["var"]:
        L.append(a.buyuk(F["neden"]) + ".")
    else:
        if any(F["yeniden_kurulan"]):
            L.append("Karşılaştırılan girdilerden en az biri sonradan kuruldu.")
        sus = []
        for d, X in F["gunler"].items():
            S = [f"  {AD[k]}: " + ", ".join(f"{GRUP[g]} {q['dun'][0]} → {q['bugun'][0]} {q['soz']}" for g, q in r["gruplar"].items() if q["dun"][0] or q["bugun"][0]) + f" ({r['gruplar'][ODAK]['bugun'][1]} üye)."
                 for k, r in X.items() if not r["neden"]]
            L += [a._tarih(d), *S] if S else []
            sus += [] if S else [d]
        if sus:
            L.append(f"Karşılaştırılmayan günler: {_gunleri(sus)}. Eksik kapsam azalma sayılmadı.")
    L += ["", "Birlikte görülme neden göstermez. Hava gözlemiyle karşılaştırma yapılmadı; tahmin başarısı bilinmiyor. Bildirim üretilmez."]
    return "\n".join(L)
