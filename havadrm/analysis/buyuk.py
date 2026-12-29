"""Büyük ölçekli düzen ile üye gruplarının bağı (deneme, 7B.2). Yalnız 35 günlük raporda çalışır; ağ, saat ve disk kullanmaz, karara girmez.

Soru: geçişi İstanbul'da soğumaya bağlanan üyelerde, geçişten önce ve geçiş gününde büyük ölçekli düzen öteki üyelerden farklı mıydı?

Kaynak iki yerdir ve ikisi de zaten okunan üye değerleridir (yeni istek yok): 35 günlük GEFS 00 UTC koşusunun `hareket.kosu` dizisi (günde bir an, 00 UTC) ve
`systems` ızgarasının günlük ortalaması (GEFS ve ECMWF IFS). Bir pencerede yalnız biri okunur, aynı işaret iki kez sayılmaz. Değerler geçiş kümesine ancak aynı
ürün, aynı koşu ve aynı kaynak üye numarasıyla bağlanır. Toplu gösterge (haftalık ortalama, üye payı) üyeye bağlanamaz; `baglam`da ayrı durur.

Karşılaştırma: her üyenin değeri, kendi geçiş gününe göre seçilen günlerde, aynı takvim günlerinde gruptaki olmayan geçerli üyelerin ortalamasından çıkarılır.
"önce" geçişten önceki iki gündür (`analiz35.ONCE`), geçiş günü ve sonrası hiç katılmaz; "gecis_gunu" o günün kendisidir, öncü değildir. Geçişi olmayan üyelerde
böyle bir gün yoktur: dönemin ortalaması karşılaştırılır ve yalnız bağlamdır. Fark ölçülür, neden gösterilmez; büyüklüğe eşik konmaz.
"""
from __future__ import annotations

from statistics import fmean, variance

from . import analiz35 as a35

# işaret → (ad, birim, bölge, ham göstergenin işareti: −1 ise gösterge "derin oluk/soğuk artıdır" diye ters yazılmıştır, burada doğal yönüne çevrilir)
ISARET = {
    "oluk": ("Türkiye–Balkan 500 hPa yüksekliği", "m", "40°K, 20–30°D", -1),
    "blok": ("İskandinavya 500 hPa yüksekliği", "m", "60–65°K, 20–30°D", 1),
    "ural": ("Ural 500 hPa yüksekliği", "m", "55–65°K, 60°D", 1),
    "sirt": ("Britanya–Norveç 500 hPa yüksekliği", "m", "55°K 10°B ile 60°K 0°", 1),
    "gronland": ("Grönland 500 hPa yüksekliği", "m", "65–70°K, 40–60°B", 1),
    "ncp": ("Kuzey Denizi–Hazar 500 hPa farkı", "m", "55°K 0–10°D eksi 45°K 50–60°D", 1),
    "rusya": ("Batı Rusya 850 hPa sıcaklığı", "°C", "50°K 40°D ile 55°K 30°D", -1),
    "balkan": ("Balkanlar 850 hPa sıcaklığı", "°C", "45°K, 20–30°D", -1),
    "poyraz": ("Ukrayna–Türkiye deniz seviyesi basınç farkı", "hPa", "50°K 30°D eksi 40°K 30°D", 1),
    "tm": ("Avrupa–Batı Rusya bloklaması", "üye payı", "40–80°K, 10–60°D", 1),
}
KAPIYA_YAKIN = ("balkan",)                    # Balkan kapısının sıcaklık ölçüsüyle aynı yer: ayrı kanıt değildir
ZAMAN = {"hareket": "00 UTC anı, günde bir", "desen": "İstanbul gününün dört saatinin ortalaması", "tm": "günlük ortalama 500 hPa"}
ORAN = {"once": "geçişten önceki iki gün", "gecis_gunu": "geçiş günü", "donem": "dönemin ortalaması, öncü değil"}
GRUPLAR = ("bagli", "yalniz_balkan", "yalniz_kirim", "iki_kapi", "baglanmadi", "gecis_yok")
KAPILAR = {"yalniz_balkan": "yalnız Balkan", "yalniz_kirim": "yalnız Kırım", "iki_kapi": "iki kapı"}
YOK = "üye değerleri bu girdide kayıtlı değil"


def yaz(k: str, x: float | None) -> float | int | None:
    """Girdiye yazılan değer: metre tam sayı, °C ve hPa onda bir; eksik üye None, sıfır değil."""
    return None if x is None or x != x else int(round(x)) if ISARET[k][1] == "m" else round(x, 1)


# --- okuma -----------------------------------------------------------------------------------------------

def seri(G: dict, kod: str, kosu: str) -> tuple[str | None, dict[str, dict[str, dict[int, float]]]]:
    """(kaynak, {işaret: {gün: {üye numarası: değer}}}); yalnız verilen koşunun satırları. Numarası olmayan ya da tutarsız satır okunmaz."""
    B = (G.get("buyuk") or {}).get(kod) or {}
    out: dict[str, dict] = {}
    h = B.get("hareket") or {}
    if h.get("kosu") == kosu and kosu:
        ad, S = "hareket", {d: {"no": h.get("no"), "n": h.get("n"), "d": x} for d, x in (h.get("gun") or {}).items()}
    else:
        ad, S = "desen", {d: r for d, r in (B.get("desen") or {}).items() if r.get("kosu") == kosu and kosu}
    for d, r in S.items():
        no = a35.numaralar(r)
        for k, v in r["d"].items():
            if no and len(v) == len(no):
                out.setdefault(k, {})[d] = {m: x for m, x in zip(no, v) if x is not None}
    for d, r in (B.get("tm") or {}).items():
        if r.get("kosu") == kosu and kosu and a35.numaralar(r):
            f = a35._cevir(r)[1]
            var, blk = f(r["gecerli"]), f(r["blok"])
            out.setdefault("tm", {})[d] = {m: float(m in blk) for m in var}
    return (ad if out else None), out


# --- karşılaştırma -----------------------------------------------------------------------------------------

def _fark(X: dict[str, dict[int, float]], grup: frozenset, diger: frozenset, gunler) -> dict:
    """gunler(üye) → o üyenin karşılaştırma günleri. Bütün günleri ölçülmüş üye katılır; eksik gün doldurulmaz, eksik üye karşı kanıt olmaz."""
    D, V, tar = [], [], set()
    for m in sorted(grup):
        g = gunler(m)
        if not g or any(m not in X.get(d, {}) for d in g):
            continue
        O = [[X[d][j] for j in diger if j in X[d]] for d in g]
        if any(len(o) < 2 for o in O):
            continue
        D.append(fmean(X[d][m] for d in g) - fmean(fmean(o) for o in O))
        V.append(fmean(variance(o) / len(o) for o in O))
        tar.update(g)
    r = {"olculen": [len(D), len(grup)], "diger": len(diger)}
    if not D:
        return r | {"fark": None, "neden": "grupta üye yok" if not grup else "karşılaştırılacak öteki üye yok" if len(diger) < 2 else "bu günler aynı koşuda ölçülmedi"}
    f = fmean(D)
    yon = sum(x * f > 0 for x in D)
    return r | {"fark": round(f, 2), "hata": round((variance(D) / len(D) + fmean(V)) ** .5, 2) if len(D) > 1 else None, "ayni_yon": yon, "ters": sum(x * f < 0 for x in D),
                "gunler": [min(tar), max(tar)]}


def karsilastir(G: dict, kod: str, kosu: str, a: str, b: str, gruplar: dict[str, frozenset], olay: dict[int, str], evren: frozenset) -> dict:
    """gruplar: üye numaraları; olay: üye → geçiş günü (bağlananda bağlanan ilk geçiş, bağlanmayanda ilk geçiş). evren: geçiş durumu ölçülebilen üyeler."""
    ad, S = seri(G, kod, kosu)
    if not S:
        return {"neden": YOK if not (G.get("buyuk") or {}).get(kod) else "büyük ölçekli değerler geçişle aynı koşudan değil", "kaynak": None}
    GN = a35.gunler(a, b)
    once = lambda m: a35.gunler(a35.kaydir(olay[m], -a35.ONCE), a35.kaydir(olay[m], -1)) if m in olay else []
    gun = lambda m: [olay[m]] if m in olay else []
    out = {"neden": "", "kaynak": ad, "kosu": kosu, "gruplar": {}}
    for g, U in gruplar.items():
        if not U:
            continue
        Z = {"donem": lambda m: GN} if g == "gecis_yok" else {"once": once, "gecis_gunu": gun}
        out["gruplar"][g] = {"n": len(U)} | {z: {k: _fark(S[k], U, evren - U, f) for k in ISARET if k in S} for z, f in Z.items()}
    out["olculemeyen"] = [k for k in ISARET if k not in S]
    return out


def one_cikan(X: dict, kac: int = 3) -> list[tuple[str, dict]]:
    """Belirsizliğine göre en büyük farklar, yalnız sıralama için; eşik değildir. Kapının kendi ölçüsü ve tek üyelik gruplar sıralanmaz."""
    L = [(k, r) for k, r in X.items() if k not in KAPIYA_YAKIN and r["fark"] is not None and r.get("hata")]
    return sorted(L, key=lambda x: -abs(x[1]["fark"]) / x[1]["hata"])[:kac]


# --- bağlam: üyeye bağlanamayan göstergeler ---------------------------------------------------------------

def baglam(G: dict, K, a: str, b: str) -> list[dict]:
    """Toplu ya da koşusu bilinmeyen göstergeler: hangi bölge, hangi tarihler, dönemle kaç gün örtüşüyor, neden üyeye bağlanamıyor."""
    out = []

    def ekle(kod, ad, bolge, s, e, deger, neden):
        if s and e and (n := a35.ortak(s, e, a, b)) and K.kullanilir(kod):
            out.append({"ad": ad, "bolge": bolge, "donem": [s, e], "ortak_gun": n, "gun": len(a35.gunler(a, b)), "deger": deger, "baslangic": K.bak(kod)["baslangic"], "neden": neden})
    for w in ((G.get("hareket") or {}).get("haftalar") or []):
        if w["isaret"]:
            ekle("gefs35", "35 günlük GEFS haftalık işaretleri", "işarete göre", w["start"], w["end"], [i["k"] for i in w["isaret"]], "haftanın topluluk ortalaması; üyeye inmez")
    for w in G.get("jet") or []:
        ekle("jet", "300 hPa rüzgârı ve Ege'de alçak basınç", "34–43°K, 25°D", w.get("start"), w.get("end"), {k: w.get(k) for k in ("south", "north", "low")},
             "yalnız haftalık üye payı kayıtlı ve kaynak koşu başlangıcını bildirmiyor")
    for w in G.get("ec46") or []:
        ekle("ec46", "EC46 haftalık ortalaması", "işarete göre", w["start"], w["end"], {"t_anom": w.get("t_anom")}, "haftalık topluluk ortalaması; günlük hava ya da belirli bir kapı için kanıt değil")
    for w in (G.get("ivt") or {}).get("blok") or []:
        ekle("ivt", "Nem akısı", "İstanbul çevresi", w["start"][:10], w["end"][:10], w.get("value"), "tek tahmin; topluluk üyesi değil")
    return out


# --- metin -------------------------------------------------------------------------------------------------

def _sayi(k: str, x: float, isaretli: bool = True) -> str:
    b = ISARET[k][1]
    s = format(100 * x, "+.0f" if isaretli else ".0f") if k == "tm" else format(x, ("+" if isaretli else "") + (".0f" if b == "m" else ".1f"))
    return a35.eksi(s) + (" puan" if k == "tm" else f" {b}")


def soz(X: dict, zaman: str) -> str:
    """Bir grubun öne çıkan farkları; her sayının yanında belirsizliği, aynı yöndeki ve ters üyeler."""
    L = one_cikan(X)
    P = [f"{ISARET[k][0]} {_sayi(k, r['fark'])} (± {_sayi(k, r['hata'], False)}; {r['ayni_yon']} üye aynı yönde, {r['ters']} ters" + ("; belirsizliğinden büyük değil" if abs(r["fark"]) <= r["hata"] else "") + (f", {r['olculen'][1] - r['olculen'][0]} ölçülemedi" if r["olculen"][0] < r["olculen"][1] else "") + ")" for k, r in L]
    if P:
        return f"{ORAN[zaman]}: " + "; ".join(P)
    neden = {r["neden"] for r in X.values() if r["fark"] is None}
    tek = any(r["fark"] is not None for r in X.values())
    return f"{ORAN[zaman]}: " + ("tek üye ölçülebildi, belirsizliği hesaplanamıyor; sayılar JSON dosyasında" if tek else "fark ölçülemedi, " + "; ".join(sorted(neden)))


NOT = ("± yaklaşık standart hatadır, üyeler bağımsız sayılır; birkaç üyelik grupta kendisi de güvenilir değildir. Çok sayıda işaret ve grup karşılaştırıldı; bir bölümü rastlantıyla farklı çıkar. Fark neden değildir, eşik uygulanmadı. "
       "İşaretler aynı modelin aynı alanlarından gelir ve birbirine bağlıdır; ayrı oy sayılmaz. Balkanlar 850 hPa sıcaklığı kapının kendi ölçüsüne yakın olduğu için burada yazılmadı.")

