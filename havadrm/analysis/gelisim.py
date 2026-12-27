"""Aynı sistem İstanbul'da nasıl farklı sonuçlanabilir (deneme, 7B.1 ve 7B.2): üyelerin yerel sonucu, ona giden geçiş ve o geçişin görüldüğü büyük ölçekli düzen.

Yalnız 35 günlük raporun içinde çalışır; ağ, saat ve disk kullanmaz. Hiçbir karar, olasılık, puan ya da bildirim buradan okunmaz. Günlerin koşusu, eksik saat ve
geçerli üye kuralları `analiz35`tekiyle aynı işlevlerden gelir (`seriler`, `uye_gunleri`); ikinci bir sayım yoktur.

Yerel sonuç: her üye dönemde altı gruptan tam birine girer (`GRUP`). Kar göstergesi dört noktanın en az birinde ve en az bir günde ≥ 1 cm, birikim aynı kuralla
model birikimi, yağış merkezde günde ≥ 1 mm'dir. Sayılar üye sayısıdır; gerçekleşme yüzdesi ya da aile oyu değildir.

Gelişim: Balkan ya da Kırım geçişi → aynı üyede 6–48 saat sonra İstanbul'da 850 hPa ≤ −8 °C → aynı üyenin yerel sonucu. Geçiş ile yerel sonuç iki ayrı kümedir ve
yalnız ürün, koşu ve kaynağın üye numarası aynıysa birleştirilir (`bag`). Numara yoksa iki küme ayrı ayrı özetlenir. Bağ bir zaman sırasıdır; hava kütlesinin
rotası izlenmez, aynı gün aynı saat demek değildir ve geçişin olmaması karı dışlamaz.
"""
from __future__ import annotations

from zoneinfo import ZoneInfo

from ..config import POINTS, T2M_ACCUM, T850_SNOW, TZ, WETBULB_SNOW
from . import aile, analiz35 as a35, buyuk
from .commentary import _aralik, _tarih

# grup → (kısa ad, tam ad)
GRUP = {
    "kar_ve_birikim": ("kar ve birikim", "Kar ve model birikimi eşikleri karşılandı"),
    "kar_birikim_esigi_alti": ("kar, birikim eşiğinin altında", "Kar eşiği görüldü, tam veride birikim eşiği görülmedi"),
    "kar_birikim_belirsiz": ("kar, birikim belirsiz", "Kar eşiği görüldü, birikim eksik veri yüzünden belirsiz"),
    "kar_esigi_alti_merkez_yagisli": ("yalnız yağış eşiği", "Kar eşiği görülmedi, merkezde yağış eşiği görüldü"),
    "iki_esik_de_alti": ("iki eşik de yok", "Kar eşiği de merkezde yağış eşiği de görülmedi"),
    "kar_belirsiz": ("kar belirsiz", "Kar eşiğinin aşılıp aşılmadığı belirlenemiyor"),
}
SENARYO = ("kar_ve_birikim", "kar_birikim_esigi_alti", "kar_esigi_alti_merkez_yagisli", "iki_esik_de_alti")          # belirsiz iki grup senaryo değil, eksik veridir
KARLI = ("kar_ve_birikim", "kar_birikim_esigi_alti", "kar_birikim_belirsiz")
# geçiş durumu: her üye tam birinde
GECIS = {
    "bagli": "geçişten 6–48 saat sonra bu dönemde İstanbul'da −8 °C var",
    "baglanti_bilinmiyor": "geçiş var, sonraki 48 saatin verisi eksik; bağlantı bilinmiyor",
    "donem_disina": "geçiş var, −8 °C yalnız dönemin dışındaki bir günde",
    "baglanmadi": "geçiş var, 48 saat içinde İstanbul'da −8 °C yok",
    "gecis_yok": "iki kapıda da geçiş yok",
    "gecis_olculemedi": "geçişin olup olmadığı bilinmiyor",
}
# geçiş ve bağlantıya göre ayrık gruplar: her üye tam birinde
AYRIK = {"yalniz_balkan": "yalnız Balkan", "yalniz_kirim": "yalnız Kırım", "iki_kapi": "iki kapı", "baglanmadi": "geçip bağlanmayan", "donem_disina": "yalnız dönem dışına bağlanan",
         "baglanti_bilinmiyor": "süresi yetmeyen", "gecis_yok": "geçiş gözlenmeyen", "gecis_olculemedi": "ölçülemeyen"}
ALTERNATIF = {"bagli": "Geçiş var, ardından İstanbul'da soğuma var", "baglanmadi": "Geçiş var, İstanbul'da 48 saat içinde soğuma yok", "gecis_yok": "İki kapıda da geçiş yok"}
ISARET = {"yagis": "merkezde yağış ≥ 1 mm", "soguma": "İstanbul'da −8 °C", "birlikte": "−8 °C'de yağış ≥ 1 mm", "faz": "kar koşullarında yağış ≥ 1 mm", "bagli": "geçişe bağlanan soğuma"}
# o senaryoda işaretin görülmesi mi (True) görülmemesi mi (False) sonuçla aynı yönde
YONU = {"kar_ve_birikim": {"yagis": True, "faz": True, "soguma": True, "bagli": True}, "kar_birikim_esigi_alti": {"yagis": True, "faz": True, "soguma": True, "bagli": True},
        "kar_esigi_alti_merkez_yagisli": {"faz": False, "soguma": False, "bagli": False}, "iki_esik_de_alti": {"soguma": False, "bagli": False}}
_d = lambda x: f"{x:g}".replace("-", "−").replace(".", ",")
BELIRSIZ = {
    "kar_ve_birikim": "birikim yalnız model hesabıdır; zemin sıcaklığı ve yerdeki kar ölçülmüyor",
    "kar_birikim_esigi_alti": f"birikim hesabı 2 m sıcaklığında {_d(T2M_ACCUM)} °C'yi arar; üyelerin bu sınıra ne kadar yakın olduğu bu kayıtta yok",
    "kar_esigi_alti_merkez_yagisli": f"kar hesabı yağış saatinde 850 hPa ≤ {_d(T850_SNOW)} °C ve ıslak termometre ≤ {_d(WETBULB_SNOW)} °C arar; üyelerin bu sınırlara ne kadar yakın olduğu bu kayıtta yok, yağış türü buradan söylenemez",
    "iki_esik_de_alti": "yağış yalnız merkezden sayılır; öteki üç noktada ya da 1 mm'nin altında yağış olabilir",
}
OLCUM = {"kar_ve_birikim": "birikme", "kar_birikim_esigi_alti": "birikme", "kar_esigi_alti_merkez_yagisli": "faz", "iki_esik_de_alti": "yagis"}          # sonraki raporda bakılacak sayı
OLCUM_AD = {"birikme": "birikim eşiğini geçen üye", "faz": "yağışı kar koşullarında gösteren üye", "yagis": "merkezde yağış eşiğini geçen üye"}
kisa = lambda k: a35.URUN[k][2]
YER = {p.key: p.name for p in POINTS}
de = lambda k: kisa(k) + ("'de" if k == "gem" else "'te")


# --- yerel sonuç ----------------------------------------------------------------------------------------

def _gruplar(M: dict) -> dict[str, frozenset] | str:
    """`analiz35.uye_gunleri` çıktısı → altı ayrık küme; veri kendi içinde tutarsızsa nedeni."""
    T = {k: frozenset().union(*(x.get(k, frozenset()) for x in M["gun"].values())) for k in ("kar", "birikme", "yagis")}
    if any(x["birikme"] - x["kar"] for x in M["gun"].values()):
        return "birikim gösteren üye kar göstermiyor; veri tutarsız"
    kar, bir, yag, tam, evren = T["kar"], T["birikme"], T["yagis"], M["tam"], M["evren"]
    return {"kar_ve_birikim": bir, "kar_birikim_esigi_alti": (kar - bir) & tam, "kar_birikim_belirsiz": kar - bir - tam,
            "kar_esigi_alti_merkez_yagisli": (tam - kar) & yag, "iki_esik_de_alti": tam - kar - yag, "kar_belirsiz": evren - tam - kar}


def _isaret_kumeleri(M: dict) -> dict[str, frozenset]:
    """Dönemin en az bir gününde işareti gösteren üyeler; satırlarda kayıtlı olmayan işaret (eski girdide `faz`) hiç yer almaz."""
    return {k: frozenset().union(*(x[k] for x in M["gun"].values())) for k in ("yagis", "faz", "soguma", "birlikte") if all(k in x for x in M["gun"].values())}


def _kosu_gec(kosu: str | None, kesim: str) -> bool:
    k = a35.an(kosu)
    return bool(k and k.tzinfo and k > a35.an(kesim))


def noktalar(I: dict) -> dict | None:
    """{nokta: [dönemde o noktada kar eşiğine ulaşan üye, bunlardan başka hiçbir noktada ulaşmayan]}. Noktaların üyeleri örtüşür, toplanmaz. Nokta satırı yoksa None."""
    if not I or not all(r.get("kar_yer") for r in I.values()):
        return None
    Y: dict[str, frozenset] = {}
    for r in I.values():
        f = a35._cevir(r)[1]
        for q, h in r["kar_yer"].items():
            Y[q] = Y.get(q, frozenset()) | (f(h) & f(r["gecerli"]))
    return {q: [len(u), len(u - frozenset().union(*(v for p, v in Y.items() if p != q)))] for q, u in Y.items()}


def yerel(G: dict, kod: str, a: str, b: str) -> dict:
    """Bir modelin a–b dönemindeki altı grubu. Bütün günler tek ve bilinen koşudan gelmiyorsa grup kurulmaz: {"eksik": neden, "olculen": [gün, gün sayısı], "gosteren"}."""
    GN = a35.gunler(a, b)
    I, K, neden = a35._seri(G, kod, "ist", GN)
    if not I:
        return {"eksik": "bu dönem için yerel üye verisi yok", "olculen": [0, len(GN)], "gosteren": None}
    neden = neden or a35._ayni_uyeler(list(I.values())) or ("koşu veri kesiminden sonra başlıyor" if _kosu_gec(K[0], G["kesim"]) else "")
    if neden:
        return {"eksik": neden, "olculen": [len(I), len(GN)], "gosteren": None}
    M = a35.uye_gunleri(I, GN)
    if len(I) < len(GN):                                       # ölçülmeyen günü olan dönemde grup kurulmaz; görülen kar yalnız alt sınır olarak yazılır
        return {"eksik": f"dönemin {len(GN)} gününden {len(I)} günü ölçüldü", "olculen": [len(I), len(GN)], "olculmeyen": [d for d in GN if d not in I], "kosu": K[0],
                "gosteren": [len(frozenset().union(*(x["kar"] for x in M["gun"].values()))), len(M["evren"])]}
    X = _gruplar(M)
    if isinstance(X, str):
        return {"eksik": X, "olculen": [len(I), len(GN)], "gosteren": None}
    kismi = {d: r["saat"] for d, r in I.items() if r["saat"] < 24}
    return {"kosu": K[0], "n": len(M["evren"]), "kar": sum(len(X[k]) for k in KARLI), "kar_esigi_alti": len(X["kar_esigi_alti_merkez_yagisli"]) + len(X["iki_esik_de_alti"]),
            **{k: len(v) for k, v in X.items()}} | ({"kismi_gun": kismi} if kismi else {}) | ({"nokta": N} if (N := noktalar(I)) else {})


# --- gelişim: geçiş → soğuma → yerel sonuç ---------------------------------------------------------------

def _gecis_durumu(K: dict, GN: list[str], a: str, b: str) -> tuple[dict[str, frozenset], dict[str, dict[str, frozenset]], dict[str, frozenset]]:
    """(geçiş durumu kümeleri, {soğuma günü: {kapı: üyeler}}, {geçiş günü: üyeler}). GN: öncü günler ve dönem. Hedef gün geçişin aynı üyede bağlandığı gündür."""
    evren = a35._cevir(next(iter(K.values())))[0]
    kapida, ici, disi, acik, olculen = {}, {}, frozenset(), frozenset(), evren if len(K) == len(GN) else frozenset()
    for d, r in K.items():
        f = a35._cevir(r)[1]
        ok = f(r["gecerli"])
        kapida[d] = (f(r["nw"]) | f(r["ne"])) & ok
        olculen &= ok
        for h, x in r["hedef"].items():
            for k in ("nw", "ne"):
                m = f(x[k]) & ok
                if a <= h <= b:
                    ici.setdefault(h, {"nw": frozenset(), "ne": frozenset()})[k] |= m
                else:
                    disi |= m
        tam = ok
        for h in a35.gunler(d, a35.kaydir(d, 2)):
            tam &= f(r.get("hedef_tam", {}).get(h, "0"))
        acik |= kapida[d] - tam
    gecen = frozenset().union(*kapida.values())
    bagli = frozenset().union(*(x[k] for x in ici.values() for k in x))
    kalan = gecen - bagli
    bil = kalan & acik
    D = {"bagli": bagli, "baglanti_bilinmiyor": bil, "donem_disina": (kalan - bil) & disi, "baglanmadi": kalan - bil - disi, "gecis_yok": (evren & olculen) - gecen}
    return D | {"gecis_olculemedi": evren - gecen - olculen}, ici, kapida


def _yollar(kapi, ici, M, ortak):
    """Aynı üyede geçişten sonra soğuma görülen günleri yerel sonuçlarla çaprazla.
    İki kapı aynı dönemde farklı günlerde de görülebilir. Yörünge veya nedensellik çıkarılmaz."""
    b, k = kapi["balkan"], kapi["kirim"]
    gruplar = {"balkan": b-k, "kirim": k-b, "iki_kapi": b&k}
    out = {}
    for ad, uyeler in gruplar.items():
        hedef = {d: (r["nw"] | r["ne"]) & uyeler & ortak for d, r in ici.items()}
        kar, bir, eksik = set(), set(), set()
        for d, no in hedef.items():
            kar.update(no & M["gun"][d]["kar"])
            bir.update(no & M["gun"][d]["birikme"])
            eksik.update(no - M["gun"][d]["tam_hedef"])
        out[ad] = {"n": len(uyeler), "ayni_gun_kar": len(kar),
                   "ayni_gun_birikim": len(bir), "kar_belirsiz": len(eksik - kar),
                   "kar_esigi_alti": len(uyeler - kar - eksik),
                   "birikim_belirsiz": len(eksik - bir),
                   "hedef_gunleri": {d: len(v) for d,v in sorted(hedef.items()) if v}}
    return out


def _olay_gunu(K: dict, kapida: dict, a: str, b: str) -> dict[int, str]:
    """Üye → karşılaştırmanın geçiş günü: geçişi döneme bağlananda bağlanan ilk geçiş, ötekilerde görülen ilk geçiş."""
    out: dict[int, str] = {}
    for d in sorted(K):
        f = a35._cevir(K[d])[1]
        for h, x in K[d]["hedef"].items():
            if a <= h <= b:
                for m in (f(x["nw"]) | f(x["ne"])) & kapida[d]:
                    out.setdefault(m, d)
    for d in sorted(kapida):
        for m in kapida[d]:
            out.setdefault(m, d)
    return out


def bag(G: dict, kod: str, a: str, b: str, derin: bool = False) -> dict:
    """Aynı üyenin geçişi, 6–48 saat sonraki soğuması ve yerel sonucu.

    Geçiş ve İstanbul kümeleri aynı koşudan ve aynı üye numarasıyla okunabiliyorsa bağlanır; yoksa `neden` dolar ve yalnız ayrı özetler kalır.
    derin: geçiş gruplarının büyük ölçekli düzeni de karşılaştırılır (`buyuk`).
    `kosu` yerel sonucun ana koşusundan ayrı olabilir (`ayri_kosu`): geçiş ile sonrası koşu sınırını aşıyorsa ikisini de kapsayan eski koşu okunur."""
    GN = a35.gunler(a, b)
    ON = a35.gunler(a35.kaydir(a, -a35.ONCE), a35.kaydir(a, -1))
    X = (G.get("uyeler") or {}).get(kod, {})
    if not X.get("kapi"):
        return {"neden": "geçiş bu modelden okunmuyor", "eslesen": 0}
    Iana, IL, Iyok = a35.seriler(G, kod, "ist", GN)
    Kana, KL, Kyok = a35.seriler(G, kod, "kapi", ON + GN)
    IL, KL = [x for x in IL if len(x[0]) == len(GN)], [x for x in KL if all(d in x[0] for d in GN)]
    if not IL or not KL:
        return {"neden": "birlikte ölçülemedi: " + (Iyok[1] if not IL and len(Iana) == len(GN) and Iyok[1] else Kyok[1] if IL and Kyok[1] and all(d in Kana for d in GN) else "dönemin bütün günlerinde iki küme birlikte yok"), "eslesen": 0}
    num = lambda R: all(a35.numaralar(r) for r in R.values())
    if not any(num(I) for I, _ in IL) or not any(num(K) for K, _ in KL):
        return {"neden": "birlikte ölçülemedi: kaynak üye numarası bu girdide kayıtlı değil", "eslesen": 0}
    es = next(((I, K, k) for I, k in IL for K, k2 in KL if k == k2 and num(I) and num(K) and not _kosu_gec(k, G["kesim"])), None)
    if not es:
        return {"neden": "birlikte ölçülemedi: geçiş ile yerel sonuç aynı koşudan okunamıyor", "eslesen": 0}
    I, K, kosu = es
    if fark := a35._ayni_uyeler(list(I.values())) or a35._ayni_uyeler(list(K.values())):
        return {"neden": f"birlikte ölçülemedi: {fark}", "eslesen": 0}
    M = a35.uye_gunleri(I, GN)
    Y = _gruplar(M)
    if isinstance(Y, str):
        return {"neden": f"birlikte ölçülemedi: {Y}", "eslesen": 0}
    for d, r in I.items():
        M["gun"][d]["tam_hedef"] = a35._cevir(r)[1](r["gecerli"]) if r["saat"] >= 24 else frozenset()
    D, ici, kapida = _gecis_durumu(K, ON + GN, a, b)
    ortak = M["evren"] & frozenset().union(*D.values())
    if not ortak:
        return {"neden": "birlikte ölçülemedi: iki kümede ortak üye numarası yok", "eslesen": 0}
    D = {k: v & ortak for k, v in D.items()}
    kar_gun = {d: x["kar"] for d, x in M["gun"].items()}
    kar = frozenset().union(*kar_gun.values()) & ortak
    hedefte = {h: x["nw"] | x["ne"] for h, x in ici.items()}
    ayni = frozenset().union(*(hedefte[h] & kar_gun[h] for h in hedefte)) & ortak
    sonra = frozenset().union(*(hedefte[h] & kar_gun[d] for h in hedefte for d in kar_gun if d > h)) & ortak - ayni
    saatli = frozenset().union(*(hedefte[h] & M["gun"][h]["birlikte"] for h in hedefte)) & ortak
    kapi = {k: frozenset().union(*(x[y] for x in ici.values())) & ortak for k, y in (("balkan", "nw"), ("kirim", "ne"))}
    no = lambda s: a35.numara_yaz(sorted(s))
    Q = {"yalniz_balkan": kapi["balkan"] - kapi["kirim"], "yalniz_kirim": kapi["kirim"] - kapi["balkan"], "iki_kapi": kapi["balkan"] & kapi["kirim"]} | {k: D[k] for k in AYRIK if k in D}
    ek = {"buyuk": buyuk.karsilastir(G, kod, kosu, a, b, {k: {"bagli": D["bagli"]}.get(k, Q.get(k, frozenset())) for k in buyuk.GRUPLAR}, _olay_gunu(K, kapida, a, b), ortak - D["gecis_olculemedi"])} if derin else {}
    T = _isaret_kumeleri(M) | {"bagli": D["bagli"]}
    return {"neden": "", "kosu": kosu, "ayri_kosu": IL[0][1] != kosu, "eslesen": len(ortak), "yerel_n": len(M["evren"]), "gecis_n": next(iter(K.values()))["n"],
            "oncu_gun": {d: len(kapida[d] & ortak) if d in kapida else None for d in ON},
            "gecis": {k: len(v) for k, v in D.items()}, "kapi": {"yalniz_balkan": len(kapi["balkan"] - kapi["kirim"]), "yalniz_kirim": len(kapi["kirim"] - kapi["balkan"]), "ikisi": len(kapi["balkan"] & kapi["kirim"])},
            "ayrik": {k: len(Q[k]) for k in AYRIK}, **ek,
            "gecis_yollari": _yollar(kapi, ici, M, ortak),
            "capraz": {k: {g: len(v & Y[g]) for g in GRUP} for k, v in D.items()},
            "bagli_kar": {"ayni_gun": len(ayni), "sonraki_gun": len(sonra), "onceki_gun": len(kar & D["bagli"] - ayni - sonra), "yok_ya_da_belirsiz": len(D["bagli"] - kar)},
            "bagli_ayni_saatte_yagis": len(saatli), "kar": len(kar), "kar_gecissiz": len(kar & D["gecis_yok"]),
            "isaret": {g: {k: len(v & Y[g] & ortak) for k, v in T.items()} for g in GRUP},
            "uye_no": {"bagli": no(D["bagli"]), "kar": no(kar), "bagli_ve_ayni_gun_kar": no(ayni)}}


def isaretler(G: dict, kod: str, a: str, b: str) -> dict[str, dict[str, int]]:
    """Her gruptaki üyelerin kaçında yağış, −8 °C ve aynı saatte soğuk–yağış var. Yalnız İstanbul kümesi; geçiş `bag`dan gelir."""
    GN = a35.gunler(a, b)
    M = a35.uye_gunleri(a35._seri(G, kod, "ist", GN)[0], GN)
    Y = _gruplar(M)
    T = _isaret_kumeleri(M) | {"birikme": frozenset().union(*(x["birikme"] for x in M["gun"].values()))}
    return {g: {k: len(v & Y[g]) for k, v in T.items()} for g in GRUP}


# --- dönem -----------------------------------------------------------------------------------------------

def incele(G: dict, K, a: str, b: str, derin: bool = False) -> dict:
    """Bir gün ya da dönem: model model altı grup, geçiş bağı ve bütün modeller ölçtüyse ham toplam."""
    M = {k: yerel(G, k, a, b) for k in a35.URUN if (G.get("uyeler") or {}).get(k, {}).get("ist") and K.kullanilir(k)}
    var = [k for k, r in M.items() if "eksik" not in r]
    F = {a35.aile.KOKEN[k][0] for k in var}
    top = lambda q: sum(M[k][q] for k in var)
    return {"start": a, "end": b, "ad": _aralik(a, b), "modeller": M, "bag": {k: bag(G, k, a, b, derin) for k in var if G["uyeler"][k].get("kapi")},
            "toplam": {"n": top("n"), "kar": top("kar"), "kar_esigi_alti": top("kar_esigi_alti"), **{g: top(g) for g in GRUP}, "modeller": var} if var else None,
            "aile": sorted(F), "sessiz": len(F) < 2 or (a35.g(a) - K.bugun).days >= a35.SESSIZ,
            "hafta": [{"start": w["start"], "end": w["end"], "ortak_gun": n, "t_anom": w.get("t_anom")} for w in G.get("ec46") or [] if K.kullanilir("ec46") and (n := a35.ortak(w["start"], w["end"], a, b))]}


def _bilinmeyen(G, kod, a, b):
    GN = a35.gunler(a, b)
    M = a35.uye_gunleri(a35._seri(G, kod, "ist", GN)[0], GN)
    Y = _gruplar(M)
    eksik = M["evren"] - M["tam"]
    T = _isaret_kumeleri(M) | {"birikme": Y["kar_ve_birikim"]}
    return {g: {k: len((eksik - v) & Y[g]) for k,v in T.items()} for g in GRUP}


def senaryolar(G: dict, D: dict) -> list[dict]:
    """Ana dönemin dört yerel senaryosu; her biri kendi üyelerinden: gelişim, aynı yöndeki ve ters işaretler, belirsizlik, sonraki raporda bakılacak sayı.

    Her iki yönde de mutlak çoğunluk aranır; sayı hep verilir."""
    a, b, M = D["start"], D["end"], {k: r for k, r in D["modeller"].items() if "eksik" not in r}
    IS = {k: isaretler(G, k, a, b) for k in M}
    E = {k: _bilinmeyen(G, k, a, b) for k in M}
    out = []
    for g in SENARYO:
        U = {k: r[g] for k, r in M.items()}
        lehte, aleyhte, gelis, kararsiz = [], [], {}, []
        for k, n in U.items():
            if not n:
                continue
            B = D["bag"].get(k)
            ayni_kosu = B and not B["neden"] and not B["ayri_kosu"] and B["eslesen"] == M[k]["n"]          # ayrı koşunun bağı bu üyelere yazılmaz
            if ayni_kosu:
                gelis[k] = {x: B["capraz"][x][g] for x in GECIS}
            X = IS[k][g] | ({"bagli": gelis[k]["bagli"]} if ayni_kosu else {})
            for q, yon in YONU[g].items():
                if q in X:
                    eksik = (gelis[k]["baglanti_bilinmiyor"] + gelis[k]["gecis_olculemedi"]
                             if q == "bagli" else E[k][g][q])
                    v = X[q] if yon else n - eksik - X[q]
                    taraf = lehte if 2*v > n else aleyhte if 2*(n-eksik-v) > n else kararsiz
                    taraf.append({"urun": k, "isaret": q, "var": X[q], "n": n, "beklenen": yon, "bilinmiyor": eksik})
        q = OLCUM[g]
        out.append({"k": g, "ad": GRUP[g][1], "uye": U, "gelisim": gelis, "destekleyen": lehte, "ters": aleyhte, "kararsiz": kararsiz, "belirsizlik": BELIRSIZ[g],
                    "sonraki_olcum": {"olcum": q, "ad": OLCUM_AD[q], "bilinmiyor": {k: sum(E[k][x][q] for x in GRUP) for k in M if q in IS[k][g]},
                                          "simdi": {k: [sum(IS[k][x][q] for x in GRUP), M[k]["n"]] for k in M if q in IS[k][g]}}})
    return out


def gun_farki(G: dict, H: dict) -> dict | None:
    """GEFS ile IFS'in yerel karda en çok karşılaştırılan ortak gününde öteki göstergeler. Yalnız birlikte değişeni gösterir, neden göstermez."""
    t = next(z for z in H["gostergeler"] if z["k"] == "kar")["ayni_gun"]
    if not t or not {"gefs16", "ifs_ens"} <= set(t["uye"]):
        return None
    d, S = t["gun"], {k: G["urunler"][k]["gun"][t["gun"]] for k in ("gefs16", "ifs_ens")}
    A, B = S["gefs16"], S["ifs_ens"]
    f = lambda q: a35.pay(L[q][1]) - a35.pay(L[q][0])
    L = {"kar": [A["kar"], B["kar"]]} | {q: [A[q], B[q]] for q in ("yagis", "birlikte", "soguma", "kuzeyli", "deniz", "gecis") if A.get(q) and B.get(q)}
    kar = f("kar")
    L.pop("kar")
    r = {"gun": d, "kar": [A["kar"], B["kar"]], "gostergeler": L, "t850": [A.get("t850"), B.get("t850")], "islak": [A.get("islak"), B.get("islak")], "nokta": [A.get("kar_nokta"), B.get("kar_nokta")], "ayrisiyor": abs(kar) >= a35.FARK}
    r |= {"birlikte_degisen": [], "ters_degisen": [], "nokta_yalniz": {k: noktalar({d: I}) for k in S if (I := (G.get("uyeler") or {}).get(k, {}).get("ist", {}).get(d)) and I.get("kar_yer")}}
    for k in ("gefs16", "ifs_ens"):                            # kar gösteren üyelerin kaçında aynı gün merkez yağışı ve −8 °C var
        I = (G.get("uyeler") or {}).get(k, {}).get("ist", {}).get(d)
        if I:
            x = a35.uye_gunleri({d: I}, [d])["gun"][d]
            r.setdefault("karli_uyede", {})[k] = {"kar": len(x["kar"]), "yagis": len(x["kar"] & x["yagis"]), "soguma": len(x["kar"] & x["soguma"]), "yagisli": len(x["yagis"])}
            if "faz" in x:
                L.setdefault("faz", []).append([len(x["faz"]), S[k]["yagis"][1] if S[k].get("yagis") else I["n"]])
    if len(L.get("faz", ())) != 2:
        L.pop("faz", None)
    if r["ayrisiyor"]:
        r["birlikte_degisen"] = [q for q in L if abs(f(q)) >= a35.FARK and f(q) * kar > 0]
        r["ters_degisen"] = [q for q in L if abs(f(q)) >= a35.FARK and f(q) * kar < 0]
    return r


def bugunun_kosusu(G: dict) -> dict[str, dict]:
    """Bugünün tam gününü hangi koşu veriyor; kaynağın son koşusundan eskiyse `son` ayrıca yazılır."""
    K, out = a35.Kaynaklar(G), {}
    for k in a35.URUN:
        x = (G.get("uyeler") or {}).get(k, {}).get("ist", {}).get(G["bugun"])
        kosu = (x.get("kosu") if x and "kosu" in x else None) or (L[0] if len(L := a35._kosular(G, k, G["bugun"])) == 1 else None)
        if x and kosu and a35.an(kosu):
            out[k] = {"kosu": kosu, "son": K.bak(k)["baslangic"], "onceki_gunden": str(a35.an(kosu).astimezone(ZoneInfo(TZ)).date()) < G["bugun"]}
    return out


def alternatifler(X: dict) -> list[dict]:
    """Dönemin üç gelişimi, yerel gruplardan ayrı: hangi üyeler, yerelde ne oluyor, büyük ölçekte neyi farklı, ne bilinmiyor, yarın ne ölçülecek.

    Süresi yetmeyen ve ölçülemeyen üye hiçbir gelişimin kanıtı değildir; ayrı durur."""
    out = []
    B = {k: r for k, r in X["bag"].items() if not r["neden"]}
    for g, ad in ALTERNATIF.items():
        L = {}
        for k, r in B.items():
            c, b = r["capraz"][g], (r.get("buyuk") or {})
            S = (b.get("gruplar") or {}).get(g, {})
            z = "donem" if g == "gecis_yok" else "once"
            one = buyuk.one_cikan(S.get(z, {}), 1)
            L[k] = {"uye": [r["gecis"][g], r["eslesen"]], "kosu": r["kosu"], "kar": sum(c[q] for q in KARLI), "birikim": c["kar_ve_birikim"], "birikim_belirsiz": c["kar_birikim_belirsiz"], "kar_belirsiz": c["kar_belirsiz"],
                    "belirsiz_uye": {q: r["gecis"][q] for q in ("baglanti_bilinmiyor", "gecis_olculemedi")},
                    "yarin": {"isaret": one[0][0], "zaman": z, "fark": one[0][1]["fark"], "hata": one[0][1]["hata"]} if one else {"isaret": None, "neden": b.get("neden") or "bu grupta karşılaştırma yapılamadı"}}
        out.append({"k": g, "ad": ad, "modeller": L})
    return out


def analiz(G: dict, D, OL: list[dict], I: dict | None, ozet35: list[str] = ()) -> dict | None:
    """D: `analiz35.Defter`. ozet35: raporun mevcut özeti; telefon özetinin ilk cümlesi (dönem ve destek) oradan alınır. Üye satırları hiç yoksa None: eski girdide bölüm açılmaz."""
    if not any((x or {}).get("ist") for x in (G.get("uyeler") or {}).values()):
        return None
    DL = [incele(G, D.K, x["ilk"], x["son"], x["gun"] > 1) | {"tur": "gün" if x["gun"] == 1 else "dönem", "k": x["k"]} for x in a35.dilimler(G["bugun"])]
    ANA = [incele(G, D.K, o["start"], o["end"], True) | {"tur": "aday", "k": o["id"]} for o in OL] or ([incele(G, D.K, I["start"], I["end"], True) | {"tur": "inceleme", "k": None}] if I else [])
    for x in ANA:
        for k, r in x["modeller"].items():
            if "eksik" not in r:
                r["kanit"] = _kanit(D, x, k, r["kosu"], "yerel_grup", "Dönemin yerel sonuç grupları", [r["kar"], r["n"]], f"{kisa(k)}: " + ", ".join(f"{GRUP[g][0]} {r[g]}" for g in GRUP))
        for k, r in x["bag"].items():
            if not r["neden"]:
                r["kanit"] = _kanit(D, x, k, r["kosu"], "gelisim_bagi", "Aynı üyede geçiş, soğuma ve yerel kar", [r["bagli_kar"]["ayni_gun"], r["eslesen"]],
                                    f"{kisa(k)}: geçişe bağlanan soğuma {r['gecis']['bagli']}, aynı üyede aynı gün kar {r['bagli_kar']['ayni_gun']}")
    H = (OL or [I])[0]
    A = {"tanim": {"kar": "dört İstanbul noktasının en az birinde, dönemin en az bir gününde ≥ 1 cm", "birikim": "aynı tanımda model birikimi", "yagis": "merkezde günde ≥ 1 mm",
                   "sayi": "Model üyesi sayısı; gerçekleşme yüzdesi ya da aile oyu değildir."},
         "gruplar": {k: v[1] for k, v in GRUP.items()}, "gecis_durumlari": GECIS, "ana": ANA, "dilimler": DL, "senaryolar": senaryolar(G, ANA[0]) if ANA else [],
         "gun_farki": gun_farki(G, H) if H else None, "destek": H.get("destek") if H else None, "bugun_kosusu": bugunun_kosusu(G)}
    for x in ANA:
        x["alternatifler"] = alternatifler(x)
        x["baglam"] = buyuk.baglam(G, D.K, x["start"], x["end"])
    A["isaretler"] = {k: {"ad": v[0], "birim": v[1], "bolge": v[2]} for k, v in buyuk.ISARET.items()}
    A["takip_ozeti"], A["ayrinti"], A["ozet"] = list(ozet35), ayrinti(A), ozet(A, list(ozet35))
    return A


def _kanit(D, x: dict, kod: str, kosu: str, konu: str, ad: str, uye: list, bulgu: str) -> str:
    i = D.ekle("yerel", konu, ad, kod, a35.IST, (x["start"], x["end"]), deger=round(a35.pay(uye), 3), birim="dönem üye payı", uye=uye, seri={}, bulgu=bulgu, ek=("7B.1", x["tur"], x["k"]))
    next(k for k in D.L if k["id"] == i)["baslangic"] = kosu          # dönemin gerçekten okunduğu koşu; kaynağın son koşusu olmayabilir
    return i


# --- metin -----------------------------------------------------------------------------------------------

_z = lambda s: f"{a35.an(s):%d.%m %H.%M}"
_say = lambda M, f: ", ".join(f"{kisa(k)} {f(r)}" for k, r in M.items())


def _model_sozu(k: str, r: dict) -> str:
    """Bir modelin yerel sonucu tek cümlede; sıfır olan grup yazılmaz."""
    if "eksik" in r:
        return f"{kisa(k)}: grup kurulamadı, {r['eksik']}" + (f"; ölçülen günlerde en az {r['gosteren'][0]}/{r['gosteren'][1]} üyede kar göstergesi var" if r.get("gosteren") else "") + "."
    P = []
    if r["kar"]:
        alt = [f"{r[g]} {ad}" for g, ad in (("kar_ve_birikim", "birikim eşiğini de geçiyor"), ("kar_birikim_esigi_alti", "birikim eşiğinin altında"), ("kar_birikim_belirsiz", "birikimi belirsiz")) if r[g]]
        P.append(f"{r['kar']} üyede kar göstergesi ({', '.join(alt)})")
    if r["kar_esigi_alti_merkez_yagisli"]:
        P.append(f"{r['kar_esigi_alti_merkez_yagisli']} üyede yalnız yağış eşiği")
    if r["iki_esik_de_alti"]:
        P.append(f"{r['iki_esik_de_alti']} üyede iki eşik de yok")
    if r["kar_belirsiz"]:
        P.append(f"{r['kar_belirsiz']} üyede kar belirsiz")
    return f"{kisa(k)}, {r['n']} üye: " + "; ".join(P) + "."


def ozet(A: dict, ozet35: list[str]) -> list[str]:
    """Telefon özeti, en çok üç kısa cümle: dönem ve destek, geçişten yerel sonuca bağ, en önemli belirsizlik."""
    ilk = ozet35[:1]
    if not A["ana"]:
        return [*ilk, "Aktif aday ya da incelenen dönem yok; yerel senaryo kurulmadı."]
    X = A["ana"][0]
    if X["tur"] == "inceleme":
        ilk = [(ilk[0].rstrip(".") + "; " if ilk else "") + f"{X['ad']} yalnız inceleme penceresi."]
    B = {k: r for k, r in X["bag"].items() if not r["neden"]}
    if B:
        say = lambda f: ", ".join(f(k, r) for k, r in B.items())
        ilk.append("Geçişten 6–48 saat sonra İstanbul'da soğuma " + say(lambda k, r: f"{kisa(k)} {r['gecis']['bagli']}/{r['eslesen']}") + " üyede; aynı gün kar da gösteren " + say(lambda k, r: f"{kisa(k)} {r['bagli_kar']['ayni_gun']}") + ".")
    else:
        ilk += ozet35[1:2] or ["Bu dönemde geçiş ile yerel sonuç aynı üyelerde ölçülemedi."]
    M = {k: r for k, r in X["modeller"].items() if "eksik" not in r}
    b = {k: _grup_eksik("kar_ve_birikim", r) for k, r in M.items() if _grup_eksik("kar_ve_birikim", r)}
    if b:
        return [*ilk, "En önemli belirsizlik eksik veri: birikimde " + ", ".join(f"{kisa(k)} tüm üyeler belirsiz ({n})" if n == M[k]["n"] else f"{kisa(k)} {n} üye belirsiz" for k, n in b.items()) + "."]
    return [*ilk, "En önemli belirsizlik: " + _belirsiz(A, X)]


def ayrinti(A: dict) -> list[str]:
    """Teknik bölümün girişi: yerel sonuç, ona giden gelişim, asıl belirsizlik, sonraki raporda bakılacak sayı."""
    if not A["ana"]:
        return ["Aktif aday ya da incelenen dönem yok; yerel senaryo kurulmadı. Gün gün sayılar aşağıda."]
    X = A["ana"][0]
    M, t = X["modeller"], X["toplam"]
    out = [f"{X['ad']} · " + ("inceleme penceresi; olay ya da aday değildir." if X["tur"] == "inceleme" else f"takipteki {X['k']} numaralı kaydın dönemi.")]
    out += [_model_sozu(k, r) for k, r in M.items()]
    if t and len(t["modeller"]) > 1:
        out.append(f"Ham toplam {t['n']} üye: {t['kar']} kar gösteren, {t['kar_esigi_alti']} kar eşiğinin altında, {t['kar_belirsiz']} belirsiz. Bu toplam aile oyu ya da olasılık değildir" +
                   ("; IFS ile AIFS aynı ailedir." if {"ifs_ens", "aifs"} <= set(t["modeller"]) else "."))
    kisa_ = {k: r["kismi_gun"] for k, r in M.items() if r.get("kismi_gun")}
    if kisa_:
        out.append("Kapsamı ötekilerden kısa: " + "; ".join(f"{kisa(k)} ({', '.join(f'{_tarih(d)} {n} saat' for d, n in v.items())})" for k, v in kisa_.items()) + ".")
    if X["sessiz"]:
        out.append("Yalnız bir ailenin üye verisi var ya da dönem 20 günden uzak: sessiz izleniyor." if t else "Yerel üye verisi yok; yalnız hafta bilgisi var.")
    out += _gelisim_sozu(X)
    f = A["gun_farki"]
    if A["destek"] and len(A["destek"]) > 1 and f and f["ayrisiyor"]:
        out.append(f"Düzen ile yerel kar ayrı: {' ve '.join(aile.KISA[a] for a in A['destek'])} genel düzeni destekliyor, ama {_tarih(f['gun'])} günü kar göstergesi GEFS'te {f['kar'][0][0]}/{f['kar'][0][1]}, ECMWF IFS'te {f['kar'][1][0]}/{f['kar'][1][1]} üyede." + _nokta_sozu(f))
    out.append("En önemli belirsizlik: " + _belirsiz(A, X))
    s = next((s for s in A["senaryolar"] if s["k"] == ("kar_ve_birikim" if t and t["kar"] else "iki_esik_de_alti")), None)
    if s and s["sonraki_olcum"]["simdi"]:
        out.append(f"Sonraki raporda bakılacak: {s['sonraki_olcum']['ad']} (şimdi {_olcum(s)}).")
    return out


def _nokta_sozu(f: dict) -> str:
    """Karı daha çok üyede gösteren modelde kar hangi noktada toplanıyor; merkez ayrıca yazılır."""
    i = int(a35.pay(f["kar"][1]) > a35.pay(f["kar"][0]))
    N = f["nokta"][i]
    if not N:
        return ""
    q = max(N, key=lambda k: a35.pay(N[k]))
    m = N[POINTS[0].key]
    return f" {('GEFS', 'ECMWF IFS')[i]}'te en çok {YER[q]} noktasında ({N[q][0]}/{N[q][1]})" + (f"; merkezde {m[0]}/{m[1]}." if q != POINTS[0].key else ".")


def _oran(S, eksik=None):
    def say(k, x, n):
        e = (eksik or {}).get(k, 0)
        if e == n:
            return f"{kisa(k)} tüm üyeler belirsiz ({n})"
        # yarım ölçülen günde yalnız "gösteriyor" bilinebilir; bilinenlere bölmek her zaman tama yakın çıkar, pay verilmez
        return f"{kisa(k)} {n} üyenin {x} tanesinde var, {n - e - x} tanesinde yok, {e} belirsiz" if e else f"{kisa(k)} {x}/{n}"
    return ", ".join(say(k, x, n) for k, (x, n) in S.items()) or "ölçülemedi"


def _olcum(s):
    r = s["sonraki_olcum"]
    return _oran(r["simdi"], r.get("bilinmiyor"))


def _grup_eksik(k, r):
    e = r["kar_belirsiz"]
    if k in KARLI:
        e += r["kar_birikim_belirsiz"]
    return e


def _gelisim_sozu(X: dict) -> list[str]:
    out = []
    for k, r in X["bag"].items():
        if r["neden"]:
            out.append(f"{de(k)} geçiş ile yerel sonuç eşleştirilemedi: {r['neden'].removeprefix('birlikte ölçülemedi: ')}.")
            continue
        g, y = r["gecis"], r["bagli_kar"]
        kos = f" ({_z(r['kosu'])} UTC koşusunda; yukarıdaki sayılar {_z(X['modeller'][k]['kosu'])} koşusundan)" if r["ayri_kosu"] else ""
        out.append(f"{de(k)} gelişim{kos}: {g['bagli']}/{r['eslesen']} üyede Balkan ya da Kırım geçişinden 6–48 saat sonra İstanbul −8 °C'ye iniyor" +
                   (f"; bunların {y['ayni_gun']} tanesinde soğumanın olduğu gün kar göstergesi de var" if g["bagli"] else "") +
                   f". Geçiş olup bağlanmayan {g['baglanmadi'] + g['donem_disina']}" + (f", bağlantısı bilinmeyen {g['baglanti_bilinmiyor']}" if g["baglanti_bilinmiyor"] else "") +
                   (f". Kar gösteren {r['kar']} üyenin {r['kar_gecissiz']} tanesinde bu iki kapıdan geçiş yok." if r["kar_gecissiz"] else "."))
    return out


def _belirsiz(A: dict, X: dict) -> str:
    """Sıra: ölçülemeyen üye, iki ailenin aynı gündeki farkı, bilinmeyen bağlantı, tek aile."""
    M = X["modeller"]
    if not X["toplam"]:
        return "yerel üye verisi yok."
    b = {k: r["kar_belirsiz"] for k, r in M.items() if r.get("kar_belirsiz")}
    if b:
        return "eksik veri; " + ", ".join(f"{de(k)} {n} üyenin kar sonucu bilinmiyor" for k, n in b.items()) + "."
    f = A["gun_farki"]
    if f and f["ayrisiyor"]:
        (x, n), (y, m) = f["kar"]
        return f"GEFS ile ECMWF IFS {_tarih(f['gun'])} gününde yerel karda ayrışıyor ({x}/{n} ve {y}/{m} üye)."
    u = {k: r["gecis"]["baglanti_bilinmiyor"] for k, r in X["bag"].items() if not r["neden"] and r["gecis"]["baglanti_bilinmiyor"]}
    if u:
        return "geçişin İstanbul'a bağlanıp bağlanmadığı " + ", ".join(f"{de(k)} {n} üyede" for k, n in u.items()) + " bilinmiyor."
    return "dönemi ölçen tek aile var." if len(X["aile"]) < 2 else "kar gösteren üyelerin hangi yerel sonuca gideceği; iki eşik arasındaki ayrım model hesabına bağlı."


def _isaret_sozu(L: list[dict]) -> str:
    G: dict[str, list] = {}
    for x in L:
        G.setdefault(x["isaret"], []).append(x)
    return "; ".join(f"{ISARET[q]} " + ("" if X[0]["beklenen"] else "görülmeyen ") + ", ".join(f"{kisa(x['urun'])} {x['var'] if x['beklenen'] else x['n'] - x.get('bilinmiyor',0) - x['var']}/{x['n']}" + (f" ({x['bilinmiyor']} belirsiz)" if x.get("bilinmiyor") else "") for x in X) for q, X in G.items()) or "yok"


def _satir(r: dict) -> str:
    return " / ".join(str(r[g]) for g in GRUP)


def _alternatif_sozu(X: dict) -> list[str]:
    """Dönemin üç gelişimi: üyeler, yerel karşılık, büyük ölçekli fark, bilinmeyen, yarın."""
    L = ["", f"GELİŞİM ALTERNATİFLERİ · {X['ad']}"]
    B = {k: r for k, r in X["bag"].items() if not r["neden"]}
    if not B:
        return [*L, "Geçiş ile yerel sonuç aynı üyelerde ölçülemedi; alternatif kurulmadı."]
    L.append("Üyeler geçişe ve İstanbul'daki soğumaya göre ayrılır; yerel kar ve birikim ayrı sayılır. İki kapının geçişi farklı günlerde olabilir. Hava kütlesinin izlediği yol kanıtlanmadı.")
    for i, s in enumerate(X["alternatifler"], 1):
        L.append(f"{i}. {s['ad']}: " + "; ".join(f"{kisa(k)} {r['uye'][0]}/{r['uye'][1]} üye, dönemde kar gösteren {r['kar']}, birikim gösteren {r['birikim']}" + (f", karı belirsiz {r['kar_belirsiz']}" if r["kar_belirsiz"] else "") +
                                                  (f", birikimi belirsiz {r['birikim_belirsiz']}" if r["birikim_belirsiz"] else "") for k, r in s["modeller"].items()) + ".")
        for k, r in s["modeller"].items():
            S = ((B[k].get("buyuk") or {}).get("gruplar") or {}).get(s["k"])
            if S:
                L += [f"   {kisa(k)}, {buyuk.soz(S[z], z)}." for z in buyuk.ORAN if z in S]
            if S and s["k"] == "bagli":
                Q = B[k]["buyuk"]["gruplar"]
                L += [f"     {ad} {Q[q]['n']} üye, {buyuk.soz(Q[q]['once'], 'once')}." for q, ad in buyuk.KAPILAR.items() if q in Q]
    u = [f"{kisa(k)} {r['gecis']['baglanti_bilinmiyor']} üyede süre yetmiyor, {r['gecis']['donem_disina']} üye yalnız dönem dışına bağlanıyor, {r['gecis']['gecis_olculemedi']} üye ölçülemedi" for k, r in B.items()]
    L.append("Hiçbirine yazılmayanlar: " + "; ".join(u) + ".")
    if y := [f"{kisa(k)} ({X['bag'][k]['neden'] if k in X['bag'] else 'geçiş ölçüsü kayıtlı değil'})" for k in X["modeller"] if k not in B]:
        L.append("Geçişi ölçülemeyen ürünler, karşı kanıt değildir: " + "; ".join(y) + ".")
    for k, r in B.items():
        b = r.get("buyuk") or {}
        L.append(f"Büyük ölçek, {kisa(k)}: " + (f"üyelerle ilişkilendirilemedi, {b['neden']}." if b.get("neden") else
                                                f"{buyuk.ZAMAN[b['kaynak']]}, {_z(b['kosu'])} UTC koşusu" + (f"; bu kaynakta olmayan: {', '.join(buyuk.ISARET[q][0] for q in b['olculemeyen'])}" if b["olculemeyen"] else "") + "."))
    if any(not (r.get("buyuk") or {"neden": 1})["neden"] for r in B.values()):
        L.append(buyuk.NOT)
    y = [f"{kisa(k)} {buyuk.ISARET[r['yarin']['isaret']][0]}, “{ALTERNATIF[s['k']]}” grubu, {buyuk.ORAN[r['yarin']['zaman']]} (şimdi {buyuk._sayi(r['yarin']['isaret'], r['yarin']['fark'])})" for s in X["alternatifler"][:2] for k, r in s["modeller"].items() if r["yarin"]["isaret"]]
    if y:
        L.append("Yarın yeniden ölçülecek fark: " + "; ".join(y) + ". Üye numarası koşular arasında taşınmaz; gruplar yeni koşuda yeniden kurulur.")
    if X["baglam"]:
        L.append("Yalnız bağlam, üyelere bağlanamaz: " + "; ".join(f"{c['ad']} {_aralik(*c['donem'])}, dönemin {c['gun']} gününün {c['ortak_gun']} günüyle örtüşüyor ({c['neden']})" for c in X["baglam"]) + ".")
    return L


def _nokta_satiri(N: dict, n: int) -> str:
    return ", ".join(f"{YER[q]} {x}/{n} (yalnız orada {y})" for q, (x, y) in N.items())


def _gunler(L: list[str]) -> str:
    """Tarihler; ardışık günler tek aralık olarak."""
    P: list[list[str]] = []
    for d in L:
        if P and a35.kaydir(P[-1][1], 1) == d:
            P[-1][1] = d
        else:
            P.append([d, d])
    return ", ".join(_aralik(*p) for p in P)


def teknik(A: dict) -> list[str]:
    """Kanıtlı bölüm: tanımlar, model model gruplar, gelişim alternatifleri, senaryolar, geçiş bağı, gün gün çizelge."""
    L = ["YEREL SONUÇLAR · TEKNİK", *(["Takip özeti: " + " ".join(A["takip_ozeti"])] if A.get("takip_ozeti") else []), *A.get("ayrinti", []), f"Kar göstergesi: {A['tanim']['kar']}. Birikim: {A['tanim']['birikim']}. Yağış: {A['tanim']['yagis']}. Her üye bir dönemde tek gruptadır. {A['tanim']['sayi']}",
         "Grup sırası: " + " / ".join(v[0] for v in GRUP.values()) + "."]
    for X in A["ana"]:
        L.append(("İnceleme penceresi" if X["tur"] == "inceleme" else f"Kayıt {X['k']}") + f", {X['ad']}:")
        for k, r in X["modeller"].items():
            L.append(f"• {kisa(k)}: " + (f"{_satir(r)}; {r['n']} üye, {_z(r['kosu'])} UTC koşusu [{r['kanit']}]." if "eksik" not in r else _model_sozu(k, r).split(": ", 1)[1]))
        for k, r in X["modeller"].items():
            if r.get("nokta"):
                L.append(f"   {kisa(k)}, kar eşiği nokta nokta, dönem boyunca: {_nokta_satiri(r['nokta'], r['n'])}. Noktaların üyeleri örtüşür, toplanmaz.")
        if X["toplam"] and len(X["toplam"]["modeller"]) > 1:
            L.append(f"• Ham toplam: {_satir(X['toplam'])}; {X['toplam']['n']} üye.")
        for k, r in X["bag"].items():
            if r["neden"]:
                L.append(f"   {kisa(k)}, geçiş ve yerel sonuç: {r['neden']}. İki küme ayrı ayrı özetlendi.")
                continue
            L.append(f"   {kisa(k)}, üye numarasıyla eşleşen {r['eslesen']}/{r['yerel_n']} [{r['kanit']}], {_z(r['kosu'])} UTC koşusu{'; yerel gruplar ayrı koşudan' if r['ayri_kosu'] else ''}: " +
                     "; ".join(f"{GECIS[q]} {n}" for q, n in r["gecis"].items() if n) + ".")
            y = r["bagli_kar"]
            if r["gecis"]["bagli"]:
                L.append(f"   Bağlanan {r['gecis']['bagli']} üye: kar soğumayla aynı gün {y['ayni_gun']}, aynı gün olmayıp daha sonraki bir gün {y['sonraki_gun']}, yalnız daha önceki günlerde {y['onceki_gun']}, kar yok ya da belirsiz {y['yok_ya_da_belirsiz']}. " +
                         f"Aynı gün aynı saat demek değildir; o gün 850 hPa sıcaklığının −8 °C veya altında olduğu saatlerde toplam yağış {r['bagli_ayni_saatte_yagis']} üyede ≥ 1 mm. Kapı: yalnız Balkan {r['kapi']['yalniz_balkan']}, yalnız Kırım {r['kapi']['yalniz_kirim']}, ikisi {r['kapi']['ikisi']}.")
                for ad, y in r.get("gecis_yollari", {}).items():
                    if not y["n"]:
                        continue
                    isim = {"balkan":"Balkan", "kirim":"Kırım", "iki_kapi":"Her iki kapı"}[ad]
                    L.append(f"     {isim} bağlantısı olan {y['n']} üye içinde soğuma gününde kar eşiğine ulaşan {y['ayni_gun_kar']}, altında kalan {y['kar_esigi_alti']}, belirsiz {y['kar_belirsiz']}.")
    if A["ana"]:
        X = A["ana"][0]
        if "alternatifler" in X:
            L += _alternatif_sozu(X)
            if len(A["ana"]) > 1:
                L.append("Öteki kayıtların aynı karşılaştırması JSON dosyasında.")
        L += ["", f"SENARYOLAR · {X['ad']}", "İşaretin yanındaki sayı, o gruptaki üyelerin kaçında bulunduğudur; bir yönde çoğunluk yoksa işaret belirsiz kalır. Bağ bir zaman sırasıdır, hava kütlesinin rotası izlenmedi."]
        for i, s in enumerate(A["senaryolar"], 1):
            L.append(f"{i}. {s['ad']}: " + _oran({k: (n, X["modeller"][k]["n"]) for k, n in s["uye"].items()}, {k: _grup_eksik(s["k"], X["modeller"][k]) for k in s["uye"]}) + ".")
            if not any(s["uye"].values()):
                continue
            ge = "; ".join(f"{kisa(k)} {sum(x.values())} üyenin {x['bagli']} tanesinde geçişe bağlanan soğuma, {x['baglanmadi'] + x['donem_disina']} tanesinde bağlanmayan geçiş" + (f", {x['baglanti_bilinmiyor']} tanesinde bilinmeyen bağlantı" if x["baglanti_bilinmiyor"] else "") +
                           f", {x['gecis_yok']} tanesinde geçiş yok" + (f", {x['gecis_olculemedi']} tanesinde geçiş ölçülemedi" if x["gecis_olculemedi"] else "") for k, x in s["gelisim"].items())
            ayri = [kisa(k) for k, r in X["bag"].items() if not r["neden"] and r["ayri_kosu"] and s["uye"].get(k)]
            L.append("   Gelişim: " + (ge + "." if ge else "geçiş bu üyelerle eşleştirilemedi.") + (f" {', '.join(ayri)} geçişi başka koşudan okunduğu için bu üyelere yazılmadı." if ayri else ""))
            L.append(f"   Destekleyen: {_isaret_sozu(s['destekleyen'])}.")
            L.append(f"   Ters düşen: {_isaret_sozu(s['ters'])}.")
            if s.get("kararsiz"):
                L.append("   Yön belirsiz: " + _isaret_sozu(s["kararsiz"]) + ".")
            L.append(f"   Belirsizlik: {s['belirsizlik']}.")
            L.append(f"   Yorumu değiştirecek ölçüm: {s['sonraki_olcum']['ad']}; şimdi {_olcum(s)}.")
        h = {k: r["kar_gecissiz"] for k, r in X["bag"].items() if not r["neden"] and r["kar_gecissiz"]}
        if h:
            L.append("Hipotez, kanıtlanmadı: " + ", ".join(f"{de(k)} {n}" for k, n in h.items()) + " karlı üyede iki kapıdan da geçiş ölçülmedi. Soğuk başka yoldan ya da dönemden daha önce gelmiş olabilir; bu kayıt bunu ayırt etmiyor.")
        L += _fark_sozu(A["gun_farki"])
    L += ["", "YEREL SONUÇ, GÜN GÜN VE DÖNEM DÖNEM", "Grup sırası yukarıdakiyle aynı. Bütün gruplardaki üyeler toplanınca modelin üye sayısını verir.",
          "Geçiş grupları, sırayla: " + " / ".join(AYRIK.values()) + ". Dönemden önceki iki günün geçişleri de sayılır; o günlerin verisi yoksa üye ölçülemeyen sırasındadır. Farklı haftaların sayıları aynı sistemin güçlendiğini göstermez."]
    for x in A["dilimler"]:
        ad = "Bugün" if x["k"] == "bugün" else f"{x['k']}. gün" if x["tur"] == "gün" else f"{x['k']}. günler"
        var = {k: r for k, r in x["modeller"].items() if "eksik" not in r}
        yok = {k: r for k, r in x["modeller"].items() if "eksik" in r and r["olculen"][0]}
        s = "; ".join(f"{kisa(k)} {_satir(r)}" for k, r in var.items())
        if yok:
            s += ("; " if s else "") + "; ".join(f"{kisa(k)} grup yok, {r['eksik']}" + (f", ölçülmeyen {_gunler(r['olculmeyen'])}" if r.get("olculmeyen") else "") + (f" (en az {r['gosteren'][0]}/{r['gosteren'][1]} kar)" if r.get("gosteren") else "") for k, r in yok.items())
        if not var:
            s = (s + "; " if s else "") + "yerel grup kurulamadı" + ("; yalnız hafta bilgisi: " + ", ".join(f"EC46 {_aralik(w['start'], w['end'])}" + (f" sıcaklık farkı {a35.eksi(format(w['t_anom'], '+.1f'))} °C" if w["t_anom"] is not None else "") for w in x["hafta"]) if x["hafta"] else "")
        elif x["sessiz"]:
            s += "; tek aile ya da uzak vade, sessiz izleniyor"
        L.append(f"{ad} · {_aralik(x['start'], x['end'])}: {s}.")
        B = {k: r for k, r in x["bag"].items() if not r["neden"] and "ayrik" in r}
        N = {k: r["neden"] for k, r in x["bag"].items() if r["neden"]}
        if B:
            L.append("   Geçiş grupları: " + "; ".join(f"{kisa(k)} {' / '.join(str(r['ayrik'][q]) for q in AYRIK)}" + (f" ({_z(r['kosu'])} UTC koşusu, yerel gruplar ayrı koşudan)" if r["ayri_kosu"] else "") for k, r in B.items()) + "".join(f"; {kisa(k)} kurulamadı, {n}" for k, n in N.items()) + ".")
        else:
            L.append("   Geçiş grupları kurulamadı: " + ("; ".join(f"{kisa(k)} {n}" for k, n in N.items()) or "dönemin bütün günlerini ölçen model yok") + ".")
        if x["tur"] == "dönem":
            for k, r in B.items():
                S = ((r.get("buyuk") or {}).get("gruplar") or {}).get("bagli")
                if S:
                    L.append(f"   {kisa(k)}, bağlanan {S['n']} üye, {buyuk.soz(S['once'], 'once')}.")
            if var and x["hafta"]:
                L.append("   EC46 haftalık ortalaması, yalnız bağlam: " + "; ".join(f"{_aralik(w['start'], w['end'])}, {w['ortak_gun']} ortak gün" for w in x["hafta"]) + ".")
    return L


def _fark_sozu(f: dict | None) -> list[str]:
    if not f:
        return []
    ad, n = a35.KISA_KONU | {"faz": "kar koşullarında yağış", "kuzeyli": "deniz etkisi yönünde rüzgâr", "deniz": "kar bandına uygun koşul"}, lambda x: f"{x[0]}/{x[1]}"
    L = [f"AYNI GÜN, İKİ MODEL · {_tarih(f['gun'])}", f"Kar göstergesi: GEFS {n(f['kar'][0])}, ECMWF IFS {n(f['kar'][1])}." + ("" if f["ayrisiyor"] else " Paylar 10 puandan az farklı; açıklanacak bir ayrışma yok.")]
    if f["ayrisiyor"]:
        cift = lambda K: "; ".join(f"{ad[q]} {n(f['gostergeler'][q][0])} – {n(f['gostergeler'][q][1])}" for q in K) or "yok"
        L.append(f"Karla aynı yönde değişen göstergeler (GEFS – IFS): {cift(f['birlikte_degisen'])}. Ters yönde değişen: {cift(f['ters_degisen'])}." +
                 (f" 850 hPa ortancası {a35.eksi(format(f['t850'][0], '.1f'))} ve {a35.eksi(format(f['t850'][1], '.1f'))} °C." if None not in f["t850"] else ""))
        if None not in f["nokta"]:
            L.append("Kar göstergesi nokta nokta: " + "; ".join(f"{k} " + ", ".join(f"{YER[q]} {n(x)}" for q, x in N.items()) for k, N in zip(("GEFS", "ECMWF IFS"), f["nokta"])) + ". Bir üye birden çok noktada sayılabilir.")
        for k, N in (f.get("nokta_yalniz") or {}).items():
            q = max(N, key=lambda k: N[k][0])
            kal = f["kar"][0 if k == "gefs16" else 1][0]
            if kal:
                L.append(f"{kisa(k)}: kar gösteren {kal} üyenin {N[q][1]} tanesi yalnız {YER[q]} noktasında eşiğe ulaşıyor; {kal - N[q][1]} üye öteki noktaların en az birinde de ulaşıyor. Bu sayı bütün şehre genellenemez.")
        if None not in f["islak"]:
            x, y = f["islak"]
            cok = "ECMWF IFS" if a35.pay(f["kar"][1]) > a35.pay(f["kar"][0]) else "GEFS"
            hal = "aynı" if x == y else "daha düşük" if (y < x) == (cok == "ECMWF IFS") else "daha yüksek"
            L.append(f"Merkezde günün en düşük ıslak termometresi, üye ortalaması: GEFS {a35.eksi(format(x, '.1f'))}, ECMWF IFS {a35.eksi(format(y, '.1f'))} °C; karı daha çok üyede gösteren {cok}'te {hal}.")
        if K := f.get("karli_uyede"):
            L.append("Kar gösteren üyelerde aynı gün: " + "; ".join(f"{kisa(k)} {r['kar']} üyenin {r['yagis']} tanesinde merkez yağışı, {r['soguma']} tanesinde −8 °C" for k, r in K.items()) + ".")
        L.append(("Bu göstergeler karla birlikte değişiyor; nedeni gösterdikleri söylenemez." if f["birlikte_degisen"] else "Üye sayısıyla ölçülen göstergelerden hiçbiri farkla aynı yönde değişmiyor.") +
                 " Sıcaklık farkı yalnız eşlik ediyor, neden olduğu kanıtlanmadı. Yağış saatindeki 850 hPa ve ıslak termometre üye değerleri kayıtta yok; farkı hangi sınırın yaptığı bu raporda ayrılamadı.")
    return ["", *L]


def bugun_sozu(A: dict) -> str:
    """Bugünün satırına: tam günü veren koşular. Son koşu bugün başladıysa bugünün sayıları ondan değildir."""
    X = {k: r for k, r in A["bugun_kosusu"].items() if r["onceki_gunden"]}
    return " Bugünün tam günü önceki günün koşularından: " + ", ".join(f"{kisa(k)} {_z(r['kosu'])}" for k, r in X.items()) + " UTC." if X else ""
