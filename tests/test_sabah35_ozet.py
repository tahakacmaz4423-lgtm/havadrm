"""Günün özeti: her cümledeki her sayı girdide var mı, eksik ve bozuk girdi, ilk gün, rastlantı sınırı, ekranın beklediği biçim. Çevrimdışı, `.cache` istemez."""
import copy
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from havadrm.sabah35 import gun as gn, ozet as o

KOK = Path(__file__).parents[1]
ORNEK = KOK / "ornek/motor7g"
GUN = "2026-12-29"
motor = lambda g: json.loads((ORNEK / f"{g}.belge.json").read_text(encoding="utf-8"))
SABIT = {"1.500", "4,3", "850", "500", "46", "35", "15", "7", "0"}         # ölçü tanımı, düzey ve ad; ölçüm değil
kay = lambda n, g=GUN: str(date.fromisoformat(g) + timedelta(days=n))


def donem(kim, ad, a, b, pay, uye=None, ana=0, soguk=(17, 23), yakin=False):
    K = [{"ad": f"Düzen {'ABC'[i]}", "pay": p, "metin": f"Üyelerin %{round(100 * p)}'si. Bu üyelerde Türkiye'ye soğuk ulaşma payı %{61 + i}, modelin olağanı %{soguk[1]}.", "harita": {"urun": f"yz-{kim}-{i + 1}", "alan": "msl", "saat": 408}} for i, p in enumerate(pay)]
    return {"ad": ad, "kimlik": kim, "ilk": kay(a), "son": kay(b), "tarih": "", "ana": ana if pay else None, "kume": K, "metin": "İkinci senaryo %47 ile çok yakın; bu yüzden açık bir önde giden yok." if yakin else "Metin.", "gidis": "Gidiş 71 üyede.",
            "harita": {"urun": f"yz-{kim}"}, "soguk": {"pay": soguk[0], "normal": soguk[1]}, "istanbul": {"t850n": {"deger": 1.73, "p10": -3.38, "p90": 6.61}}}


@pytest.fixture
def g():
    D = [donem("g2", "11–15", 11, 15, (.531, .469), yakin=True), donem("h3", "16–21", 16, 21, (.437, .312, .251)), donem("h5", "29–35", 29, 35, ())]
    H = [donem("s16", "hafta", 16, 22, (.62, .38))]
    yj = {"gun": GUN, "donem": {"g2": {"butun": {"uye_sayisi": 187}, "senaryo": [{"uye_sayisi": 103}, {"uye_sayisi": 84}]}, "h3": {"butun": {"uye_sayisi": 89}, "senaryo": [{"uye_sayisi": n} for n in (39, 28, 22)]}, "h5": {"butun": {"uye_sayisi": 59}, "senaryo": []}}}
    y7j = {"sema": 1, "gun": GUN, "kesim": f"{GUN}T05:41Z", "adim": {"durum": "tamam", "neden": None}, "donem": D, "hafta": H,
           "degisim": {"onceki": "2026-12-27", "satir": ["Yeni kurulan düzenler: Akdeniz siklonu.", "15–21 Ocak: Türkiye'ye soğuk ulaşan üye payı %13 → %18 (olağan oynaklık içinde); İstanbul'da 850 hPa normalden fark +0,9 → +0,8 °C.", "22–28 Ocak: Türkiye'ye soğuk ulaşan üye payı %9 → %31 (olağan oynaklığı aşıyor)."]}}
    snow = {"generated": f"{GUN}T06:10:00Z", "commentary": {"verdict": "En yüksek değer 8 Ocak civarında %7; o tarihin normali %8."}, "weeks": [{"start": kay(16), "end": kay(22), "p": .214, "t_anom": .4}]}
    G = gn.Gun(GUN, f"{GUN}T05:41Z", {"gefs_d": f"{GUN}T00:00Z", "gefs": "2026-12-28T00:00Z", "ifs": "2026-12-28T12:00Z", "aifs": None}, {"gefs": f"{GUN}T03:19Z"}, {"gefs_d": 11, "gefs": 34, "ifs": 14}, "2026-12-27")
    M = motor(GUN)
    return {"gun": G, "motor": M | {"kesim": f"{GUN}T05:41+00:00"}, "motor_onceki": motor("2026-12-27"), "y7j": y7j, "yj": yj, "y7k": {"gun": GUN, "adim": {"durum": "tamam", "eksik": [{"ad": "geçen ayın verisi", "neden": "Henüz yayımlanmadı."}]}}, "rapor": {"gun": GUN, "ozet": ["Sakin; 3 kayıt var."]}, "snow": snow,
            "indirme": {"blok": {"gefs_d": {"eksik": {"yagis": 2}}, "ec46": {"durum": "tamam", "kosu": "2026-12-28T00:00Z"}}, "bayt": 4_987_000_000, "sn": 281.4, "bellek_mb": [1107, 640]}, "katalog": {"a": 1}, "adim": {"harita7i": {"durum": "hata", "neden": "Süre yetmedi."}}, "olcum": {"sure_sn": 1900}}


# --- sayı denetimi: her sayı kendi türüyle aranır (üye çifti, yüzde, tarih, ondalık, düz sayı); tek havuz 0–100 arasının tamamını kapsar ve hiçbir şeyi yakalamazdı ---

AY = "Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık".split("|")
_ay = "|".join(AY)
CIFT = re.compile(r"(\d+) üye(?:nin|si|de)? (\d+|hiçbiri|tamamı)")
TARIH = re.compile(rf"(\d+)(?:–(\d+))? ({_ay})")


def ayikla(t):
    """Metin → {(tür, değer)}."""
    out = set()
    def al(kalip, f):
        nonlocal t
        for m in re.finditer(kalip, t):
            out.update(f(m))
        t = re.sub(kalip, " ", t)
    al(CIFT, lambda m: [("çift", (0 if m[2] == "hiçbiri" else int(m[1]) if m[2] == "tamamı" else int(m[2]), int(m[1])))])
    al(TARIH, lambda m: [("tarih", (int(v), AY.index(m[3]) + 1)) for v in (m[1], m[2]) if v])
    al(r"%(\d+(?:,\d+)?)", lambda m: [("yüzde", m[1])])
    al(r"\d+(?:\.\d{3})*(?:,\d+)?", lambda m: [("sayı", m[0])])
    return out


def yuzdeler(x):
    return {("yüzde", str(int(100 * x + .5 + 1e-9))), ("yüzde", str(5 * int(20 * x + .5 + 1e-9)))}


def havuz(x, out, ad=""):
    """Belgedeki sayılar türleriyle. [k, n] ve {"k", "n"} üye çiftidir; 0–1 arası kesirler ile `soguk`un payı yüzdedir."""
    if isinstance(x, dict):
        if all(isinstance(x.get(v), int) for v in "kn"):
            out.add(("çift", (x["k"], x["n"])))
        for k, v in x.items():
            havuz(v, out, k)
    elif isinstance(x, (list, tuple)):
        if len(x) == 2 and all(isinstance(v, int) for v in x):
            out.add(("çift", tuple(x)))
        for v in x:
            havuz(v, out, ad)
    elif isinstance(x, str):
        out |= {("tarih", (int(d), int(a))) for a, d in re.findall(r"\d{4}-(\d\d)-(\d\d)", x)} | ayikla(x)
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        if isinstance(x, float) and 0 <= x <= 1:
            out |= yuzdeler(x)
        if ad in ("pay", "normal"):
            out.add(("yüzde", str(int(x + .5))))
        out |= {("sayı", f"{abs(x):.{n}f}".replace(".", ",")) for n in ((0,) if isinstance(x, int) else (0, 1))}
    return out


sayilar = lambda t: re.findall(r"\d+(?:\.\d{3})*(?:,\d+)?", t)


def metinler(B):
    yield "baslik", B["ozet"]["baslik"]
    for x in B["ozet"]["satir"]:
        yield "ozet", x
    for x in B["degisim"]["satir"]:
        for k in ("konu", "once", "simdi", "metin"):
            yield f"degisim.{k}", x[k] or ""
    for d in B["donem"] + B["hafta"]:
        yield "donem", d["metin"]
        for k in d["kume"]:
            yield "kume", k["metin"]
    for x in B["kaynak"]:
        yield "kaynak", x["not"]
    for x in B["eksik"]:
        yield "eksik", x["neden"]


def denetle(B, girdi):
    """Girdide karşılığı olmayan (tür, sayı) çiftleri."""
    G = girdi.get("gun")
    H = havuz([v for k, v in girdi.items() if k not in ("gun", "yj")] + ([G.gun, G.kosu, G.son_gun, G.onceki] if G else []), set()) | {("sayı", x) for x in SABIT}
    for d in ((girdi.get("yj") or {}).get("donem") or {}).values():
        n = d["butun"]["uye_sayisi"]
        H |= {("çift", (x["uye_sayisi"], n)) for x in d["senaryo"]} | {("sayı", str(n))}
    out = []
    for ad, t in metinler(B):
        # dönem kayması ve farkı girdide yazılı değildir, iki sayıdan çıkar; vade günleri haftanın ilk gününden sayılır
        out += [(ad, *x) for x in ayikla(re.sub(r"\d+ gün (?:ileri|geri)|en büyük fark \d+ puan|\d+ haftada|\d+ alanı", "", t)) if x not in H]
    return out


def kucult(g):
    """Sayı havuzu gevşek kalmasın: motorun metin üretmeyen büyük dizileri dışarıda."""
    g = {k: v for k, v in g.items() if k != "harita_girdi"}
    for k in ("motor", "motor_onceki"):
        if g.get(k):
            E = g[k]["ekran"]
            g[k] = {"gun": g[k]["gun"], "ekran": {a: E[a] for a in ("durum", "yakin", "haftalar", "kaynak", "degisim", "belirsizlik", "degerlendirme") if a in E} | {"kartlar": [{a: k_[a] for a in ("ilk", "son", "vade", "kurum", "ulasan", "ulasan_pay", "duzen", "kar", "senaryo", "ayrisma") if a in k_} for k_ in E["kartlar"]]}}
    return g


def test_her_sayi_girdide(g):
    B = o.kur(g)
    assert len(list(metinler(B))) > 30 and not B["eksik"][0]["neden"].startswith("Bu bölüm hazırlanamadı")
    assert denetle(B, kucult(g)) == []


def test_denetim_uydurma_sayiyi_yakalar(g):
    B = o.kur(g)
    B["ozet"]["satir"][0] += " GEFS'te 31 üyenin 973'ü."
    B["ozet"]["satir"][1] += " Olasılık %83, 17 Mart, 5,9 °C."
    assert {x[1:] for x in denetle(B, kucult(g))} == {("çift", (973, 31)), ("yüzde", "83"), ("tarih", (17, 3)), ("sayı", "5,9")}


def test_ozet_sayilari_belgeyi_izler(g):
    """Özetteki üye sayıları yerine göre doğru: belge değişince yalnız o sayı değişir."""
    k = next(k for k in g["motor"]["ekran"]["kartlar"] if k["tur"] == "sistem")
    a = o.kur(g)["ozet"]["satir"]
    assert f"GEFS'te 31 üyenin {o.tanesi(k['ulasan']['gefs'][0], 'nde')}, ECMWF IFS'te 50 üyenin {o.tanesi(k['ulasan']['ifs'][0], 'nde')}, ECMWF AIFS'te 51 üyenin {o.tanesi(k['ulasan']['aifs'][0], 'nde')} ulaşıyor" in a[1]
    assert "89 üyenin 39'u" in a[2] and "%17" in a[2] and "olağanı %23" in a[2] and "olasılık değildir" in a[2]
    k["ulasan"]["gefs"][0] = 23
    b = o.kur(g)["ozet"]["satir"]
    assert "31 üyenin 23'ünde" in b[1] and a[0] == b[0] and a[2:] == b[2:]


def test_ilk_paragraf_kisa_ve_gem_soylenir(g):
    k = kart(g)
    L = o.kur(g)["ozet"]["satir"]
    assert len(L[0]) <= 260 and not re.search(r"\d+ üye|4,3", L[0]) and "İstanbul'un üstüne" in L[0] and "kar yağmasını" in L[0]
    k["ulasan_pay"], k["gem"] = .2, {"soguk": [12, 21]}
    assert "Hesaba katılmayan GEM'de 21 üyenin 12'sinde soğuk var; bu, öbür modellerden belirgin çok." in o.kur(g)["ozet"]["satir"][1]
    k["gem"] = {"soguk": [5, 21]}
    assert "GEM'de 21 üyenin 5'inde soğuk var." in o.kur(g)["ozet"]["satir"][1]


def test_gelmeyen_aile_gostermiyor_sayilmaz(g):
    k = kart(g)
    k |= {"tur": "tek", "tek": "ECMWF", "oteki": o.m.AILE_YOK}
    g["motor"]["ekran"]["kurum"] = {"ifs": "ECMWF", "aifs": "ECMWF"}
    L = o.kur(g)["ozet"]["satir"]
    assert "GEFS bu ölçüye girmedi; ECMWF ile karşılaştırılamadı." in L[0] and "yalnız ECMWF veriyor" not in str(L) and any("yalnız ECMWF üyelerinden hesaplandı" in x for x in L)
    k["oteki"] = "öbür model ailesi göstermiyor"
    assert "Bu işareti yalnız ECMWF veriyor; öbür model ailesi göstermiyor." in o.kur(g)["ozet"]["satir"][0]


def test_haftalik_olasiligin_yaninda_kar_olasiligi(g):
    h = hafta2(g)
    g["snow"]["weeks"].append({"start": h["ilk"], "end": h["son"], "p": .186})
    x = next(x for x in o.kur(g)["ozet"]["satir"] if "olağan sıklığı" in x)
    assert f"ana raporda {o.aralik(h['ilk'], h['son'])} haftasının kar olasılığı %19." in x and "daha fazladır" in x


kart = lambda g: next(k for k in g["motor"]["ekran"]["kartlar"] if k["tur"] == "sistem")
hafta2 = lambda g: next(h for h in g["motor"]["ekran"]["haftalar"] if h["bant"] == [8, 14])


@pytest.mark.parametrize("yaz, yer, beklenen", [
    (lambda g: kart(g)["kar"]["ECMWF IFS"].update(k=37), "ozet", "ECMWF IFS'te 50 üyenin 37'si"),
    (lambda g: kart(g)["ayrisma"].__setitem__(0, "Üye yayılımına göre en belirgin ayrılık İtalya çevresinde: 3 Ocak günü 7,7 °C."), "ozet", "İtalya çevresinde ayrılıyor: 3 Ocak günü 7,7 °C."),
    (lambda g: g["motor"]["ekran"].update(yakin="GEFS −8,8, ECMWF IFS −9,9 °C farklı."), "ozet", "normalinden soğuk. GEFS −8,8, ECMWF IFS −9,9 °C"),
    (lambda g: hafta2(g)["olasilik"]["soguk"].update(soz="yaklaşık %85"), "ozet", "olasılığı yaklaşık %85"),
    (lambda g: hafta2(g)["olasilik"]["soguk"].update(siklik=.31), "ozet", "olağan sıklığı yaklaşık %30"),
    (lambda g: g["snow"]["commentary"].update(verdict="En yüksek değer %66."), "ozet", "“En yüksek değer %66.”"),
    (lambda g: g["y7j"]["donem"][1]["soguk"].update(pay=66, normal=77), "ozet", "payı %66, modelin bu günlerdeki olağanı %77"),
    (lambda g: g["yj"]["donem"]["h3"]["senaryo"][0].update(uye_sayisi=44), "ozet", "89 üyenin 44'ü"),
    (lambda g: g["y7j"]["donem"][1]["istanbul"].update(t850n={"deger": -7.77, "p10": -9.99, "p90": 8.88}), "donem", "farkı −7,8 °C; on gidişten sekizi −10,0 ile +8,9 °C"),
    (lambda g: g["motor"]["ekran"]["kartlar"][0].update(ulasan_pay=.77), "degisim", "%77"),
])
def test_sayi_yerinden_gelir(g, yaz, yer, beklenen):
    """Havuz denetimi sayının var olduğunu gösterir; burada her sayının doğru alandan okunduğu, alan değiştirilerek sınanır."""
    assert beklenen not in json.dumps(o.kur(copy.deepcopy(g))[yer], ensure_ascii=False)
    yaz(g)
    if yer == "degisim":                                                  # payın görünmesi için önceki sabahta aynı sistem gerekir
        g |= {"motor_onceki": None, "analiz_onceki": {"karsi": cekirdek("2026-12-28", .3)}}
    assert beklenen in json.dumps(o.kur(g)[yer], ensure_ascii=False)


@pytest.mark.parametrize("gun", ["2026-11-26", "2026-12-27", "2026-12-29"])
def test_gercek_gunler(gun):
    x = {"motor": motor(gun)}
    B = o.kur(x)
    assert denetle(B, kucult(x)) == [] and 3 <= len(B["ozet"]["satir"]) <= 7
    assert B["degisim"] == {"onceki": None, "satir": [{"konu": "", "once": None, "simdi": None, "metin": "Karşılaştırılacak önceki kayıt yok; değişim bugünden itibaren izlenecek."}]}
    assert not re.search(r"None|nan|—|[a-z]_[a-z]", json.dumps([t for _, t in metinler(B)], ensure_ascii=False))


# --- eksik ve bozuk girdi ---

ANAHTAR = ["gun", "motor", "motor_onceki", "y7j", "yj", "y7k", "rapor", "snow", "indirme", "katalog", "adim", "olcum"]


@pytest.mark.parametrize("ad", ANAHTAR)
def test_tek_girdi_eksik(g, ad):
    for v in (None, "bozuk", {}):
        B = o.kur(g | {ad: v if ad != "gun" else None})
        assert B["gun"] == GUN and B["surum"] == "20261229-0541" and B["guvenilirlik"] and B["ozet"]["baslik"]
        assert not [x for x in B["eksik"] if "hazırlanamadı; girdisi" in x["neden"]], (ad, v, B["eksik"])


def test_hicbiri_yok():
    B = o.kur({})
    assert B["sema"] == 1 and B["ozet"]["satir"] == [] and B["donem"] == [] and {"Ayrıntılı analiz", "15. günden sonrası", "Sabah raporu"} <= {x["ad"] for x in B["eksik"]}


@pytest.mark.parametrize("boz, ad, bolum", [(lambda g: g["y7j"]["donem"][0].pop("soguk"), "15. günden sonrası", "donem"), (lambda g: g["motor"]["ekran"].update(yakin=5), "Günün özeti", "ozet"), (lambda g: g["indirme"]["blok"].update(gefs=3, ec46=5), "Kaynak listesi", "kaynak")])
def test_bozuk_bolum_belgeyi_dusurmez(g, boz, ad, bolum, capsys):
    saglam = o.kur(copy.deepcopy(g))
    boz(g)
    B = o.kur(g)
    assert ad in {x["ad"] for x in B["eksik"]} and not (B[bolum]["satir"] if bolum == "ozet" else B[bolum])
    assert all(B[k] == saglam[k] for k in ("guvenilirlik", "olcum", "gun", "surum", "kesim")) and ad in capsys.readouterr().err


def test_baska_gunun_belgesi_kullanilmaz(g):
    B = o.kur(g | {"y7j": g["y7j"] | {"gun": "2026-12-28"}, "snow": g["snow"] | {"generated": "2026-12-28T06:10:00Z"}})
    assert B["donem"] == [] and "8 Ocak civarında" not in str(B["ozet"]) and {x["ad"]: x["neden"] for x in B["eksik"]}["15. günden sonrası"].startswith("Bu sabaha ait değil")


# --- dünden bugüne ---

def cekirdek(gun, ulasan, ilk=7, son=11, n=31, p=.2):
    return {"gun": gun, "kosu": {"GEFS": gun}, "sistem": [{"ilk": kay(ilk), "son": kay(son), "tur": "sistem", "duzen": .4, "ulasan": ulasan, "n": n, "ana": "A"}], "hafta": [], "kar": [[kay(13), kay(19), p]]}


def fark(x, y):
    return o.degisim({"analiz_onceki": {"karsi": x}}, GUN, y, None, None)


def test_kucuk_oynama_degisiklik_sayilmaz():
    D = fark(cekirdek("2026-12-28", .30), cekirdek(GUN, .16, p=.23))
    assert D["onceki"] == "2026-12-28" and "belirgin değişiklik yok" in D["satir"][0]["metin"] and "Belirgin değişiklik yok" in D["satir"][1]["metin"] and "en büyük fark 3 puan" in D["satir"][2]["metin"]


def test_buyuk_fark_ve_kayma():
    D = fark(cekirdek("2026-12-28", .10), cekirdek(GUN, .80, ilk=9, son=13, p=.45))
    m = D["satir"][0]
    assert m["once"] == "5–9 Ocak, %10" and m["simdi"] == "7–11 Ocak, %80" and "başlangıcı 2 gün ileri" in m["metin"] and "karşılaştırılmaz" in m["metin"] and "aşıyor" not in m["metin"]
    assert D["satir"][1]["once"] == "%20" and D["satir"][1]["simdi"] == "%45" and not any(x["konu"] == "Genel" for x in D["satir"])


def test_gunleri_degisen_sistemde_motorun_ayni_gun_payi():
    """5 günlük pay 7 günlük payla karşılaştırılmaz; önceki günlerin bugünkü payı motorun kartından okunur."""
    x, y = cekirdek("2026-12-28", .20, ilk=7, son=11), cekirdek(GUN, .56, ilk=7, son=13)
    K = [{"ilk": kay(7), "son": kay(13), "degisim": ["Sıra.", "28 Aralık gününe göre (aynı dönemde, 5 Ocak – 9 Ocak) düzen belirgin değişmedi (%42 → %49), soğuğun ulaşması belirgin değişmedi (%16 → %32)."]}]
    L, var = o._sistem_farki(x, y, K)
    assert var and "Önceki sabahın günlerinde (5–9 Ocak) pay %16 iken bugün %32; bu, belirgin bir değişiklik değil." in L[0]["metin"] and "aşıyor" not in L[0]["metin"]
    K[0]["degisim"][1] = K[0]["degisim"][1].replace("ulaşması belirgin değişmedi", "ulaşması güçlendi")
    assert "bu fark, üye sayısından gelen oynamayı aşıyor" in o._sistem_farki(x, y, K)[0][0]["metin"]


def test_sistem_yeni_kaybolan_gecen():
    bos = cekirdek(GUN, .3) | {"sistem": []}
    assert "Yeni" in fark(cekirdek("2026-12-28", .3) | {"sistem": []}, cekirdek(GUN, .3))["satir"][0]["metin"]
    assert "ölçütü geçmiyor" in fark(cekirdek("2026-12-28", .3), bos)["satir"][0]["metin"]
    assert "geride kaldı" in str(fark(cekirdek("2026-12-28", .3, ilk=-4, son=-1), bos)["satir"])


def test_eksik_model_payi_degistirmis_gibi_yazilmaz():
    """GEFS bu sabah yoksa düşen ya da artan pay modelin değil takımın farkı olabilir; yalnız ortak modeller karşılaştırılır."""
    x, y = cekirdek("2026-12-28", .13), cekirdek(GUN, .30)
    x["sistem"][0]["urun"], y["sistem"][0]["urun"] = {"gefs": [0, 31], "ifs": [15, 50], "aifs": [15, 51]}, {"ifs": [16, 50], "aifs": [15, 51]}
    m = fark(x, y)["satir"][1]
    assert m["once"].endswith("%30") and m["simdi"].endswith("%31") and "yalnız ikisinde de olan ECMWF IFS ve ECMWF AIFS" in m["metin"] and "Belirgin değişiklik yok" in m["metin"]
    y["sistem"][0]["urun"] = {"gefs": [9, 31]}
    x["sistem"][0]["urun"].pop("gefs")
    m = fark(x, y)["satir"][1]["metin"]
    assert "karşılaştırılamaz" in m and "Belirgin değişiklik" not in m


def test_gecikmis_deniz_olcumu_ve_yarim_gefs_soylenir(g):
    from dataclasses import replace
    G = g["gun"]
    I = {"blok": {"durum": {"durum": "tamam", "son_deniz_kar": kay(-9)}}}
    B = o.kur(g | {"indirme": I, "gun": replace(G, son_gun=G.son_gun | {"gefs": 15})})
    assert any(x["ad"].startswith("Deniz sıcaklığı") and o.tarih(kay(-9)) in x["neden"] for x in B["eksik"])
    assert "yarımdı" in next(x["not"] for x in B["kaynak"] if x["ad"] == "GEFS")
    B = o.kur(g | {"indirme": I, "gun": replace(G, kosu=G.kosu | {"gefs_d": None}, son_gun=G.son_gun | {"gefs": 15})})
    assert [x["ad"] for x in B["eksik"] if x["ad"].startswith("GEFS")] == ["GEFS, en yeni koşu"]      # aynı koşu için iki ayrı söz yok
    I["blok"]["durum"]["son_deniz_kar"] = kay(-7)
    assert not any(x["ad"].startswith("Deniz sıcaklığı") for x in o.kur(g | {"indirme": I})["eksik"])



def test_ayni_kosu_ve_ayni_gun():
    x = cekirdek("2026-12-28", .3)
    assert "yeni koşu yok" in str(fark(x, cekirdek(GUN, .9) | {"kosu": x["kosu"]}))
    assert fark(cekirdek(GUN, .3), cekirdek(GUN, .9))["onceki"] is None      # aynı sabahın ikinci çalışması kendiyle karşılaştırılmaz


def test_iki_onceki_gun_karismaz(g):
    """Önceki analiz iki gün, önceki motor bir gün eskiyse yalnız yeni olan kullanılır."""
    eski = {"karsi": cekirdek("2026-12-20", .9)}
    D = o.kur(g | {"analiz_onceki": eski})["degisim"]
    assert D["onceki"] == "2026-12-27" and "20 Aralık" not in str(D)


def test_yarinin_karsilastirmasi_belgede_tasinir(g):
    dun = o.kur(g | {"y7j": None})
    assert dun["karsi"]["sistem"] and dun["karsi"]["kar"]
    D = o.degisim({"analiz_onceki": json.loads(json.dumps(dun))}, kay(1), cekirdek(kay(1), .5), None, None)
    assert D["onceki"] == GUN and "29 Aralık" in str(D)


def test_uzak_donem_satirlari(g):
    L = o.kur(g)["degisim"]["satir"]
    ic, asan = (next(x for x in L if x["konu"].startswith(k)) for k in ("15–21 Ocak", "22–28 Ocak"))
    assert (ic["once"], ic["simdi"]) == ("%13", "%18") and "değişiklik yok" in ic["metin"] and (asan["once"], asan["simdi"]) == ("%9", "%31") and "aşıyor" in asan["metin"]


# --- öbür bölümler ---

def test_donem_bicimi(g):
    a, b, c = o.kur(g)["donem"]
    assert a["harita"] == {"tur": "yz", "b": "g2"} and b["kume"][1]["harita"] == {"tur": "yz", "b": "h3", "s": "h3-2"}
    assert b["kume"][0]["metin"].startswith("89 üyenin 39'u. Bu üyelerde") and b["kume"][0]["pay"] == .437 and "çok yakın" in a["metin"] and "çok yakın" not in b["metin"]
    assert c["ana"] is None and c["kume"] == [] and "59 üye ayrı gruplara bölünmüyor" in c["metin"]
    assert "850 hPa" in b["metin"] and "4,3" in b["metin"]
    s = o.kur(g | {"yj": None})["donem"][1]                                # üye sayısı bilinmiyorsa pay yazılır, sayı uydurulmaz
    assert s["kume"][0]["metin"].startswith("Üyelerin %44") and "uye" not in s["kume"][0]


@pytest.mark.parametrize("t, var", [(-1.2, True), (-.3, False), (1.2, False)])
def test_ec46_celiskisi_tek_satir(g, t, var):
    g["snow"]["weeks"][0]["t_anom"] = t
    L = [x for x in o.kur(g)["ozet"]["satir"] if "başka bir modele dayanır" in x]
    assert len(L) == var and (not var or ("−1,2" in L[0] and "+1,7" in L[0]))


def test_kaynak(g):
    B = o.kur(g)
    K = {x["ad"]: x for x in B["kaynak"]}
    assert "ECMWF AIFS" not in K and {"ad": "ECMWF AIFS", "neden": "Bu sabah yok; yerine başka koşu konmadı."} in B["eksik"]
    assert all(x["kosu"] for x in B["kaynak"]) and K["GEFS"]["yas_saat"] == 29.7 and K["GEFS"]["son_gun"] == kay(34) and "2 alanı inmedi" in K["GEFS, bu sabahın koşusu"]["not"]
    assert B["kurum"]["n"] == 2 and "tek kurum" in B["kurum"]["metin"]
    assert {"Model haritaları": "Süre yetmedi.", "Erken sistem takibi: geçen ayın verisi": "Henüz yayımlanmadı."}.items() <= {x["ad"]: x["neden"] for x in B["eksik"]}.items()
    assert B["olcum"] == {"indirme_mb": 4987, "sure_sn": 1900, "bellek_mb": 1107}


def test_guvenilirlik_sayilari_sinama_dosyalarindan(monkeypatch):
    s, u, j, e = (copy.deepcopy(o._veri(ad)) for ad in ("sinama7g", "ufuk7i", "ufuk7j", "erken7k"))
    say = lambda b: (s["sistem_ec"][b]["gercek"], s["sistem_ec"][b]["yakalanan"], s["sistem_ec"][b]["ilan"], s["sistem_ec"][b]["yanlis"])
    d = next(x for x in e["sinama"]["dilim"] if x["vade"] == "18–24")

    def bak():
        L = o.guvenilirlik()
        assert [x["aralik"] for x in L] == ["1–5. günler", "6–10. günler", "11–14. günler", "15–21. günler", "22–35. günler", "Erken sistem takibi"]
        for i, b in ((0, "1-7"), (2, "8-14")):
            a, k, n, y = say(b)
            assert f"{a} soğuk sistemin {o.tanesi(k)} yakalandı" in L[i]["metin"] and f"{n} ilanın {o.tanesi(y)} boşa çıktı" in L[i]["metin"]
        assert all(f"{say(b)[0]} soğuk sistemin {o.tanesi(say(b)[1])} yakalandı" in L[i]["metin"] for i, b in ((3, "15-21"), (4, "22-28")))
        assert f"%{100 * s['olasilik']['ec/soguk/1-7']['takvime']['ikisi'][0]:.0f}" in L[0]["metin"] and f"%{100 * u['birlesim']['z500']['h3']['mse'][0]:.0f}" in L[3]["metin"]
        q = next(x["mse"] for x in j["puan"]["kilitli"] if (x["alan"], x["pencere"], x["bolge"]) == ("z500", "h4", "harita"))
        assert f"%{q[0]:.1f}".replace(".", ",") in L[4]["metin"]
        assert "sessiz" in L[5]["metin"] and "kanıtlanamadı" in L[5]["metin"] and f"{d['sistem']} soğuk sistemin {o.tanesi(d['yeni']['yakalanan'])} yakalandı, {d['yeni']['isaret']} işaretin {o.tanesi(d['yeni']['bosa'])} boşa çıktı" in L[5]["metin"]
        assert all(x["kaynak"] for x in L)
        return L
    ilk = bak()
    s["sistem_ec"]["1-7"].update(gercek=91, yakalanan=83)                  # sayı metinde sabit değil, dosyadan
    d["yeni"]["yakalanan"] = 12
    monkeypatch.setattr(o.m, "sinama", lambda: s)
    monkeypatch.setattr(o, "_veri", lambda ad: {"ufuk7i": u, "ufuk7j": j, "erken7k": e}[ad])
    assert [a != b for a, b in zip(ilk, bak())] == [True, False, False, False, False, True]


def test_boy_ve_dil(g):
    B = o.kur(g)
    assert o._boy(B) < 40_000 and "—" not in json.dumps(B, ensure_ascii=False)
    for d in g["y7j"]["hafta"]:
        d["kume"][0]["metin"] += "x" * 230_000
    b = o.kur(g)
    assert o._boy(b) <= o.SINIR and b["hafta"] == [] and b["donem"] and "sınırına" in str(b["eksik"])

