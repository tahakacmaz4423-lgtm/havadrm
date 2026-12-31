"""7H: 7G raporundan uygulama ekranının yapılı belgesi. Ağ, saat ve yeni hesap eşiği yok; sayılar 7G kaydından, cümleler 7G ve 7F raporundandır.

  ekran(A, A7, G, K, H, H2, iz_kar) → {durum, degerlendirme, neden, gunluk, haftalar, kartlar, model, degisim, istanbul, belirsizlik, kaynak, bilim}

Ekran bu belgeyi çizer, kendisi hüküm vermez. Üye payı olasılık diye yazılmaz; olasılık yalnız sınanmış vadede ve geçmiş karşılığıyla birlikte verilir. Verinin göstermediği alan boş kalır ve öyle yazılır.
"""
from __future__ import annotations

import re

import numpy as np

from . import alan7g as al, analiz35 as a, fizik7g as f, senaryo7g as sn

SEMA = 1
GUN = 35


def _tarihli(s: str, bugun: str) -> str:
    """"4–10. gün ortalaması" → takvim günleri: ekranda gün numarası sayılmasın."""
    def yaz(m):
        return _ara(*(a.kaydir(bugun, int(m[i])) for i in (1, 2))) + (" günlerinde" if m[3] == "lerde" else " günlerinin" if m[3] == "lerin" else "")
    return sade(re.sub(r"(\d+)–(\d+)\. gün(lerde|lerin)?\b", yaz, s))


SADE = (("hiçbir ailede", "hiçbir model ailesinde"), ("iki ailede de", "iki model ailesinde de"), ("iki aileye", "iki model ailesine"), ("850 hPa sıcaklığı", "1.500 metre sıcaklığı"), ("850 hPa sapması", "1.500 metrede sıcaklık sapması"), ("Ural yükseği şu an Türkiye", "Ural yükseği bu dönemde Türkiye"))


def sade(s: str) -> str:
    """Ana ekranda kısaltma yerine günlük söz; bilimsel bölümde metin olduğu gibi kalır."""
    for x, y in SADE:
        s = s.replace(x, y)
    return s


def _ara(x: str, y: str) -> str:
    """"4–10 Ocak", "30 Kasım – 11 Aralık"."""
    p, q = a._tarih(x), a._tarih(y)
    return p if p == q else f"{p.split()[0]}–{q}" if p.split()[1] == q.split()[1] else f"{p} – {q}"


def _bolum7f(A7: dict | None, bas: str) -> list[dict]:
    return next((b["satirlar"] for b in (A7 or {}).get("bolumler", []) if b["ad"].startswith(bas)), [])


def _cikarim(A7: dict | None, bas: str, bugun: str) -> list[str]:
    return [_tarihli(x["s"], bugun) for x in _bolum7f(A7, bas) if x["tur"] == "çıkarım"]


def parcala(L: list[str]) -> dict[str, list[str]]:
    """7G sistem bölümünün satırları → {alt başlık: satırlar}."""
    out, k = {}, ""
    for x in L:
        if x.startswith("— "):
            k = x[2:]
        else:
            out.setdefault(k, []).append(x)
    return out


def gunluk(K: dict) -> dict:
    """{"ilk": yarın, "duzen"/"soguk": {ürün: [35 gün: üye payı (yüzde) | None]}}: o gün gösteren üyeler. Üyelerin yarısından azının ölçüldüğü ya da koşunun kapsamadığı gün None."""
    bugun = K["bilgi"]["gun"]
    out: dict = {"ilk": a.kaydir(bugun, 1), "duzen": {}, "soguk": {}}
    for ad, u in K["bilgi"]["urun"].items():
        I, s = f.gosterge({k: K[f"{ad}.{k}"] for k in f.GOS_SD})
        ist = K[f"{ad}.ist"]
        ix = {g: i for i, g in enumerate(u["gun"])}
        for k, v, ok in (("duzen", s, np.isfinite(I["oluk"])), ("soguk", ist <= -f.SD, np.isfinite(ist))):
            out[k][ad] = [round(100 * float(v[ok[:, i], i].mean())) if (i := ix.get(a.kaydir(bugun, d))) is not None and ok[:, i].mean() >= .5 else None for d in range(1, GUN + 1)]
    return out


def beceri() -> dict[str, list[int]]:
    """{"duzen", "soguk", "kar": 35 gün için takvime göre kazanç (yüzde)}; azalmayı gösterir, sınır çizmez, eksi değer sıfırdır.

    Düzen ve soğuk: yedi günlük kayan pencerelerin iki arşivdeki ortalaması, pencerenin orta gününe yazılır, arası doğrusal. Kar yalnız haftalık dilimle sınandı (METAR): dilimin değeri bütün günlerine; gösterilemeyen dilim sıfırdır."""
    from . import motor7g as m
    S, out = m.sinama(), {}
    for h, v in S["kayan"].items():
        X: dict = {}
        for L in v.values():
            for i, q, *_ in L:
                X.setdefault(i + 3, []).append(q)
        g = sorted(X)
        out[h] = [max(0, round(100 * float(x))) for x in np.interp(range(1, GUN + 1), g, [np.mean(X[i]) for i in g])]
    out["kar"] = []
    for b in m.BANT:
        k = f"{b[0]}-{b[1]}"
        q, r = (S["kar"][f"{x}/{k}"]["takvime"]["alan"] for x in ("ec/metar", "ecr/era5"))
        out["kar"] += [max(0, round(100 * q[0])) if q[1] > 0 and r[1] > 0 else 0] * 7
    return out


def yakin(K: dict) -> str | None:
    """Önümüzdeki üç günün ölçüsü: genel durum cümleleri 4–10. gün ortalamasıdır, şimdiki hava ondan ayrı söylenir."""
    b, L = K["bilgi"]["gun"], []
    G = a.gunler(a.kaydir(b, 1), a.kaydir(b, 3))
    for ad, u in K["bilgi"]["urun"].items():
        if set(G) <= set(u["gun"]):
            x = K[f"{ad}.ist"][:, [u["gun"].index(g) for g in G]].astype("float64")
            if np.isfinite(x).any(1).mean() >= .5:
                v = round(float(np.nanmean(x)), 1)
                L.append(f"{al.KISA[ad]} {('+' if v > 0 else '−' if v < 0 else '') + f'{abs(v):.1f}'.replace('.', ',')}")
    return f"{_ara(G[0], G[-1])} günlerinde İstanbul'un 1.500 metre üstü, üyelerin ortalamasında, mevsim normalinden {', '.join(L)} °C farklı." if L else None


def _hafta(h: dict) -> dict:
    from . import motor7g as m
    b = tuple(h["bant"])
    o = {}
    for k, p in h["olasilik"].items():
        if p is not None:
            q = m.gecmis_karsilik(k, b, p)
            o[k] = {"soz": m.olasilik_soz(p), "p": round(p, 2), "gecmis": q and [q[1], q[2]], "aralik": q and m.karsilik_araligi(q[0]), "siklik": m.sinama()["kalibre"][f"{k}/{b[0]}-{b[1]}"]["siklik"]}
    return {"ilk": h["gun"][0], "son": h["gun"][1], "bant": list(b), "duzen": h["duzen"], "soguk": h["soguk"], "olculen": h["olculen"], "olasilik": o, "gem": h.get("gem")}


def _hukum(p: float, q: float, b: bool) -> str:
    return "belirgin değişmedi" if not b else "güçlendi" if q > p else "zayıfladı"


def _kart(K: dict, s: dict, satir: list[str], kar: dict, L: list[dict], aile: dict | None) -> dict:
    """Bir sistemin ya da izlenen haftanın kartı."""
    from . import motor7g as m
    P = parcala(satir)
    tur = "izlenen" if s.get("izlenen") else "isaret" if not s["yol"] else "tek" if s.get("tek") else "sistem"
    gosteren = sorted(k for k, v in (aile or {}).items() if v["hal"] == "gösteriyor")
    out = {"id": s.get("id"), "tur": tur, "ilk": s["ilk"], "son": s["son"], "vade": s["vade"], "kurum": gosteren, "tek": s["tek"]["ad"] if s.get("tek") else None, "oteki": s["tek"]["oteki"] if s.get("tek") else None}
    if not s["yol"]:
        return out | {"baslik": "Uzak işaret", "soz": [f"Düzen işareti var, ancak {s['neden']}."] + ([f"Yalnız {' ve '.join(m.al.KISA.get(k, k) for k in gosteren)} gösteriyor; sessizce izliyorum."] if len(gosteren) == 1 else [])}
    Y = s["yol"]
    al_ = lambda x: P.get(x, [])
    ana = next((x for x in Y["L"] if x["tur"] == Y["ana"]), None)
    guc = al_("Güçlendirecek ve bozacak gelişmeler")
    art, boz = m._etki(s)
    return out | {
        "baslik": ana["ad"] if ana else "Tek bir ana senaryo yok",
        "neden": "" if ana else Y["neden"],
        "duzen": s["duzen"], "ulasan": Y["ulasan"], "ulasan_pay": Y["ulasan_pay"], "varis": {p: v["aralik"] for p, v in s["varis"].items()},
        "kar": {p: {"k": (v["donem"] or v["en"])[0], "n": (v["donem"] or v["en"])[1], "merkez": v["donem"][2] if v["donem"] else v["en"][3], "gun": v["en"][2], "gun_k": v["en"][0], "donem": bool(v["donem"])} for p, v in kar.items()},
        "kar_not": m._kar_kosu(K, kar).strip() if kar else "",
        "senaryo": [{"tur": x["tur"], "ad": x["ad"], "ana": x["tur"] == Y["ana"], "uye": x["uye"], "pay": x["pay"]} for x in Y["L"]],
        "senaryo_not": [x for x in al_("Ana senaryo ve alternatifler") if x.startswith(("Senaryo sayılmayacak", "Fiziksel olarak", "Bu dönemi kapsamayan"))],
        "kanit": [x for x in al_("Ana senaryo ve alternatifler") if "kanıt" in x and not x.startswith(("Ana senaryo", "Alternatif", "Senaryo sayılmayacak"))],
        "ayrisma": [sade(x) for x in al_("Modeller ve üyeler nerede ayrışıyor")], "mekanizma": al_("Eşlik eden atmosferik mekanizma"),
        "guclendiren": art, "bozan": boz, "gecmis_etki": [x for x in guc if x.startswith(("Geçmişte", "Bu koşunun"))],
        "seri": [[x["gun"], x["duzen"], x["ulasan"], x["kar"]] for x in L[-7:]], "degisim": al_("Önceki günlerden bugüne"), "izle": [sade(x) for x in al_("Sonraki koşuda izlenecekler")],
        "turkiye": {t: round(sn.denk(K, {p: v[t][0] / max(v[t][1], 1) for p, v in s["turkiye"].items()}), 2) for t in ("Batı", "İç Anadolu", "Doğu", "Güney")},
        "gem": s.get("gem"), "sinama": al_("Geçmiş sınama bu vade için ne diyor")}


def _istanbul(G: dict | None, bugun: str) -> list[dict]:
    """[{gun, kar/yagis: {ürün: [k, n]}, t850/islak: {ürün: °C}}], ilk 15 gün; sabah raporunun İstanbul satırları."""
    out = []
    for d in range(1, 16):
        g, r = a.kaydir(bugun, d), {"kar": {}, "yagis": {}, "t850": {}, "islak": {}}
        for kod, u in (G or {}).get("urunler", {}).items():
            q = u["gun"].get(g) or {}
            for k in r:
                if q.get(k) is not None:
                    r[k][a.URUN[kod][2]] = q[k] if isinstance(q[k], list) else round(float(q[k]), 1)
        if any(r.values()):
            out.append({"gun": g} | r)
    return out


def _neden(A7: dict | None, kart: list[dict], K: dict) -> list[str]:
    """Sistem yokken: ölçüt, ona en yakın işaret, buna eşlik eden atmosfer ve izlenen haftada üyeleri ayıran koşul. Hepsi ölçülmüş cümlelerdir."""
    b = K["bilgi"]["gun"]
    if T := [k for k in kart if k["tur"] == "tek"]:
        L = [f"{_ara(k['ilk'], k['son'])} işaretini yalnız {k['tek']} gösteriyor; {k['oteki']}. İki model ailesi birden göstermeden etkin sistem demiyorum." for k in T]
    else:
        L = [_tarihli(x["s"], b) for x in _bolum7f(A7, "İZLENEN SİSTEMLER") if x["tur"] == "veri"]
        if len(L) > 1:
            L.append("Bu sayılar sistemi arayan ayrı taramadandır; tek güne ve başka bir iklim normaline bakar, çizelgedeki paylarla karşılaştırılmaz.")
    L += _cikarim(A7, "ATMOSFERİN GENEL DURUMU", b)[:4]
    for k in kart:
        if k["tur"] in ("izlenen", "tek") and k["guclendiren"]:
            L.append(f"{_ara(k['ilk'], k['son'])}: {', '.join(k['guclendiren'])} soğuğun ulaşmasına, {', '.join(k['bozan'])} ulaşmamasına eşlik ediyor. Neden kanıtı değildir.")
    return L


def _durum(kart: list[dict]) -> dict:
    from . import motor7g as m
    S, T, I, Z = ([k for k in kart if k["tur"] == t] for t in ("sistem", "tek", "izlenen", "isaret"))
    d = lambda k: _ara(k["ilk"], k["son"])
    yok = {k["tek"] for k in T if k.get("oteki") == m.AILE_YOK}             # öbür aile bu sabah hiç yoksa "yalnız" denmez
    soz = lambda i, ad, g: f"{ad} {g} için işaret veriyor; {'GEFS' if ad == 'ECMWF' else 'ECMWF'} bu analizde yok, karşılaştırılamadı" if ad in yok else f"{'Yalnız' if i == 0 else 'yalnız'} {ad} bir işaret gösteriyor: {g}"
    if S:
        return {"tip": "sistem", "baslik": f"{len(S)} sistem izleniyor" if len(S) > 1 else "Bir soğuk hava sistemi izleniyor", "alt": "; ".join(map(d, S))}
    if T:
        return {"tip": "izleme", "baslik": "Etkin sistem yok", "alt": "; ".join(soz(i, ad, ", ".join(d(k) for k in T if k["tek"] == ad)) for i, ad in enumerate(dict.fromkeys(k["tek"] for k in T)))}
    if I:
        return {"tip": "izleme", "baslik": "Etkin sistem yok", "alt": f"{d(I[0])} haftası yakından izleniyor"}
    return {"tip": "sakin", "baslik": "Etkin sistem yok", "alt": "Uzak günlerde sınırlı bir işaret var, sessizce izleniyor" if Z else "Yakından izlenen bir hafta da yok"}


def _istanbul_soz(A7: dict | None, kart: list[dict], b: str) -> list[str]:
    L = [x for x in _bolum7f(A7, "TÜRKİYE VE İSTANBUL")]
    if S := [k for k in kart if k["tur"] in ("sistem", "tek")]:
        ana = {x["tur"] for k in S for x in k["senaryo"] if x["ana"]}
        yol = {"karadeniz": "Karadeniz üzerinden", "balkan": "Balkan"}
        out = [re.sub(r"^S(\d+), (giriş|devam): ", lambda m: "Giriş günlerinde: " if m[2] == "giriş" else "Sonraki günlerde: ", x["s"]) for x in L if x["tur"] == "çıkarım" and any(yol[t] in x["s"] for t in ana & set(yol))]
        return out + ["Soğuğun gelmesi tek başına kar demek değildir; yağışın soğuk saatlere denk gelmesi gerekir."]
    return [_tarihli(x["s"], b) for t in ("çıkarım", "veri") for x in L if x["tur"] == t and not x["s"].startswith("İstanbul'da kar eşiğinin")]


def ekran(A: dict, A7: dict | None, G: dict | None, K: dict, H: dict | None, H2: dict, iz_kar: dict | None = None) -> dict:
    from . import motor7g as m
    b, U = K["bilgi"]["gun"], K["bilgi"]["urun"]
    D = m.hafta_degisimi(H, K)
    aile = {s["id"]: s.get("aileler") for s in (A7 or {}).get("sistemler", [])}
    S = [*A["sistemler"], *([A["izlenen"]] if A["izlenen"] else [])]
    kart = [_kart(K, s, B["satir"], (iz_kar if s.get("izlenen") else A["kar"].get(str(s["id"]))) or {}, H2["sistem"].get(str(s["id"]), []), aile.get(s.get("id"))) for s, B in zip(S, A["bolum"])]
    kart.sort(key=lambda k: ("sistem", "tek", "izlenen", "isaret").index(k["tur"]))      # öne çıkan, iki ailenin gösterdiğidir
    dur = _durum(kart)
    baglam = {x for B in A["bolum"] if B["ad"] == "BÜYÜK ÖLÇEKLİ BAĞLAM" for x in B["satir"]}      # orada yazılan satır burada yinelenmez
    genel = _cikarim(A7, "ATMOSFERİN GENEL DURUMU", b)
    satir = []
    for x in (D or {}).get("L", []):
        v = (a.g(x["ilk"]) - a.g(b)).days
        satir.append({"ilk": x["ilk"], "son": x["son"], "urun": x["urun"], "duzen": x["duzen"], "soguk": x["soguk"],
                      "soz": f"düzen {_hukum(*x['duzen'])}, soğuk {_hukum(*x['soguk'])}", "vade": [v, v + 6]})
    son = max(u["gun"][-1] for u in U.values())
    bos = [a.kaydir(son, 1), a.kaydir(b, GUN)] if son < a.kaydir(b, GUN) else None
    bel = ["Üye payı olasılık değildir. " + m.BECERI,
           "AIFS ile IFS tek kurum sayılır (ikisi de ECMWF). GEM yalnız destekleyici sayıdır; paylara girmez.",
           "Haftalık olasılığın ayarı ECMWF'in geçmişinden öğrenildi; GEFS ve AIFS için ayrıca kanıtlanmadı."]
    if bos:
        bel.append(f"Bu ayrıntılı analiz {a._tarih(son)} gününde biter; sonraki günler burada boş bırakıldı.")
    kurum = {al.AILE[ad]: max(x["gun"][-1] for y, x in U.items() if al.AILE[y] == al.AILE[ad]) for ad in U}
    ortak = min(kurum.values())
    if tek := [ad for ad, u in U.items() if u["gun"][-1] > ortak]:
        bel.append(f"{a._tarih(ortak)} gününden sonrasını yalnız {' ve '.join(al.KISA[x] for x in tek)} görüyor; o günlerde kurumlar karşılaştırılamaz.")
    if eksik := [al.KISA[x] for x in ("gefs", "ifs", "aifs") if x not in U]:
        bel.append(f"Bu analizde kullanılamayan model: {', '.join(eksik)} (koşusu yarımdı ya da gelmedi). Karşı oy sayılmadı.")
    if G and G.get("yeniden_kurulan"):
        bel.append("Bu rapor o sabah canlı üretilmedi; o gün yayımlanmış verilerden sonradan kuruldu.")
    ist = _istanbul(G, b)
    if ist and (yok := [a.URUN[x][2] for x in ("gefs16", "ifs_ens", "aifs", "gem") if not any(a.URUN[x][2] in r["kar"] for r in ist)]):
        bel.append(f"İstanbul satırı bulunmayan model: {', '.join(yok)}.")
    soru = next((x for x in reversed((A7 or {}).get("ozet", [])) if x.startswith("Sonraki analiz")), None)
    return {"sema": SEMA, "gun": b, "kesim": K["bilgi"]["kesim"], "durum": dur, "degerlendirme": A["ozet"][:-1], "atmosfer": genel, "atmosfer_donem": _ara(a.kaydir(b, 4), a.kaydir(b, 10)), "yakin": yakin(K), "soru": sade(soru) if soru and dur["tip"] == "sistem" else None,
            "neden": _neden(A7, kart, K) if dur["tip"] != "sistem" else [], "gunluk": gunluk(K), "beceri": beceri(), "bos": bos, "ad": {ad: al.KISA[ad] for ad in U}, "kurum": {ad: al.AILE[ad] for ad in U},
            "haftalar": [_hafta(h) for h in A["haftalar"]], "kartlar": kart,
            "degisim": {"gun": D and D["gun"], "ayni_kosu": bool(D and D["ayni_kosu"]), "L": satir, "soz": [_tarihli(x["s"], b) for x in _bolum7f(A7, "DÜNDEN DEĞİŞENLER") if x["tur"] == "veri"]},
            "istanbul": {"soz": _istanbul_soz(A7, kart, b), "gun": ist}, "belirsizlik": bel,
            "kaynak": [{"ad": al.KISA[ad], "kosu": u["kosu"], "uye": len(u["uye"]), "ilk": u["gun"][0], "son": u["gun"][-1], "eksik": u.get("eksik") or [], "ruzgar": u["ruzgar"]} for ad, u in U.items()],
            "bilim": [{"ad": "ATMOSFERİN GENEL DURUMU", "satir": ["Önümüzdeki iki haftada Avrupa ve Türkiye çevresindeki akış: önce ölçüler, sonra bunlardan çıkarılanlar."] + [("" if x["tur"] == "veri" else "Çıkarım: " if x["tur"] == "çıkarım" else "Sınır: ") + x["s"] for x in _bolum7f(A7, "ATMOSFERİN GENEL DURUMU") if x["s"] not in baglam and not x["s"].startswith("AO, NAO")]}] if A7 else []}
