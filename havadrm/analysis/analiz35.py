"""Önümüzdeki 35 günün tek analizi (deneme, 7A): küresel, kıtasal, bölgesel ve yerel bulgular aynı olayın çevresinde toplanır.

Girdi `gunluk35.girdi` çıktısıdır; burada ağ, saat ve disk kullanılmaz: aynı girdi hep aynı sonucu verir. JSON ile telefon metni aynı sonuçtan yazılır.
Bu modül hiçbir kararı değiştirmez. Kar olasılığı, erken takip puanı, model oyu ve bildirim mevcut hesaptan okunur. Her bulguda `rol` yazar:
  karar   mevcut formülün gerçekten kullandığı değer (`karar_yeri`: hangi formül)
  bağlam  raporda açıklama olarak duran değer; hiçbir formüle girmez
Geçiş, −8 °C, yağış, kar ve yerde birikim ayrı göstergelerdir; kar hesabı geçişi ya da −8 °C'yi şart koşmaz. Hiçbiri haber üretmez.

Üye saymanın üç kuralı:
  1. İki model yalnız aynı geçerli günde karşılaştırılır. Ayrı günlerdeki iki en yüksek değer aynı tarihe destek sayılmaz.
  2. "Dönemde en az bir gün" yalnız üye kimliklerinden sayılır (`uyeler`); her üye bir kez. Günü eksik olan ve göstermeyen üye "bilinmiyor"dur.
     Üye kimliği başka modelde ya da başka koşuda aynı üye değildir: dönem iki koşuya bölünüyorsa hepsini veren tek koşu okunur, o da yoksa toplam verilmez.
  3. Kapıdaki geçiş bu döneme ancak aynı üyede 6–48 saat sonra İstanbul'da soğuma görülürse bağlanır.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ..config import T2M_ACCUM, T850_COLD, T850_SNOW, TZ, WETBULB_SNOW
from . import aile, hareket, sistem_takip, tasinim, uyari
from .climatology import SNOW_EVENT_CM
from .commentary import _aralik, _tarih
from .hareket import AD as ISARET, _say

SEMA = "gunluk35/2"
OKUNAN = ("gunluk35/1", SEMA)       # 1: üye kimliği, koşu kökeni ve takip pencereleri yok; onlara dayanan sonuç "hesaplanamadı" yazılır
UFUK = 35
DILIM = ((11, 17), (18, 24), (25, 31), (32, 35))
GORUNUR = .25                      # üye payı: altı "zayıf". Soğuk geçişi olaylarının (`outbreak.events`) mevcut sınırı; yeni eşik değil, yalnız etiket
FARK = .10                         # dünden bugüne üye payı bundan az oynadıysa "benzer" yazılır; yalnız anlatım
SESSIZ = 20                        # gün: buradan sonrası sessiz izleme
ONCE = 2                           # gün: kapı geçişi İstanbul'daki soğumadan 6–48 saat önce aranır

g = date.fromisoformat
# ürün → raporun içindeki model adı, kaynak listesindeki adı, kısa adı
URUN = {"gefs16": ("NCEP GEFS", "GEFS topluluğu", "GEFS"), "ifs_ens": ("ECMWF IFS ENS", "ECMWF topluluğu (IFS ENS)", "ECMWF IFS"),
        "aifs": ("ECMWF AIFS ENS", "ECMWF yapay zekâ topluluğu (AIFS)", "ECMWF AIFS"), "gem": ("GEM GEPS", "Kanada topluluğu (GEM)", "GEM")}
KAYNAK = {k: v[1] for k, v in URUN.items()} | {
    "gefs35": "35 günlük GEFS koşusu", "ec46": "ECMWF 46 günlük tahmin (EC46)", "destek_ifs_ens": "ECMWF topluluğu, erken sistem desteği",
    "destek_gem": "Kanada topluluğu, erken sistem desteği", "ao": "AO", "nao": "NAO", "mjo": "MJO (RMM)", "vorteks": "Kutup rüzgarı (GFS 10 hPa)",
    "ssw": "SSW senaryoları (GEFS 10 hPa)", "jet": "Jet ve Ege örneği (GEFS)", "profil": "İstanbul dikey profili (GFS)", "sst": "Karadeniz su sıcaklığı",
    "ivt": "İstanbul · Nem taşınımı"}
KODU = {v: k for k, v in KAYNAK.items()}
UFUK_SAAT = {"aifs": 360, "gem": 384}      # kaynağı gün başına koşu bildirmeyen modeller: son koşunun uzandığı saat
KARARDA = {"gefs16": "günlük kar olasılığı", "ifs_ens": "günlük kar olasılığı", "aifs": "günlük kar olasılığı", "gem": "günlük kar olasılığı", "gefs35": "erken takip puanı",
           "ec46": "hafta çarpanı ve ECMWF ailesinin oyu", "destek_ifs_ens": "ECMWF ailesinin oyu", "destek_gem": "GEM ailesinin oyu"}
OY_KAYNAK = {"gefs35": "gefs35", "ec46": "ec46", "ifs_ens": "destek_ifs_ens", "gem": "destek_gem"}          # aile oyunu veren kaynak → kaynak listesi
ANA = ("gefs16", "gefs35")         # bunlar yoksa rapor tam sayılmaz

KAPI = "Balkanlar–Kırım"
IST = "İstanbul"
KAR_YERI = "günlük kar olasılığı"
# konu → (ölçek, ad, bölge, karar yeri ya da None)
KONU = {
    "oluk": ("kıtasal", "Türkiye–Balkan üzerinde 500 hPa oluğu", "Türkiye–Balkanlar", None),
    "blok": ("kıtasal", "10–60° doğu boylamları arasında blokaj", "Kuzey Avrupa–Batı Rusya", None),
    "sirt": ("kıtasal", "Britanya–Norveç sırtı", "Kuzey Atlantik–Avrupa", None),
    "balkan_kapi": ("bölgesel", "Balkan kapısından soğuk geçiş", "Balkanlar", None),
    "kirim_kapi": ("bölgesel", "Kırım kapısından soğuk geçiş", "Kırım", None),
    "gecis": ("bölgesel", "Balkan ya da Kırım kapısından soğuk geçiş", KAPI, None),
    "sira": ("bölgesel", "Geçiş gününe göre, sonraki 48 saatte İstanbul'da soğuma", KAPI, None),
    "soguma": ("yerel", "İstanbul'da 850 hPa sıcaklığının −8 °C'ye inmesi", IST, None),
    "yagis": ("yerel", "İstanbul'da en az 1 mm yağış", IST, None),
    "birlikte": ("yerel", "Aynı üyede ve aynı saatlerde soğuk ile yağış", IST, None),
    "kuzeyli": ("yerel", "İstanbul'da 850 hPa rüzgârının deniz etkisi yönünde olması", IST, None),
    "deniz": ("yerel", "Karadeniz üzerinden kar bandına uygun koşul", IST, None),
    "kar": ("yerel", "İstanbul'un dört noktasından birinde en az 1 cm kar yağışı", IST, KAR_YERI),
    "birikme": ("yerel", "En az 1 cm karın yerde tutunması (model hesabı)", IST, None),
}
GOSTERGE = ("gecis", "soguma", "yagis", "birlikte", "kar", "birikme")
_d = lambda x: f"{x:g}".replace("-", "−").replace(".", ",")
# gösterge → (nokta, saatler, değişken, ölçüt): sayıların tam tanımı. Eşikler hesabın kendi sabitlerinden okunur
OLCUT = {
    "gecis": ("Balkan 44,5°K 26°D ya da Kırım 46°K 34°D", "günün 03, 09, 15, 21 anları", "850 hPa sıcaklık, yön ve hız; aynı üye, nokta ve anda",
              f"Balkan ≤ {_d(tasinim.NW_T850)} °C ve {_d(tasinim.NW_SECTOR[0])}–{_d(tasinim.NW_SECTOR[1])}°; Kırım ≤ {_d(tasinim.NE_T850)} °C ve {_d(tasinim.NE_SECTOR[0])}–{_d(tasinim.NE_SECTOR[1])}°; en az {_d(tasinim.MIN_RUZGAR)} m/s"),
    "soguma": ("İstanbul merkez", "00–23 saatleri", "günün en düşük 850 hPa sıcaklığı, °C", f"≤ {_d(T850_COLD)} °C"),
    "yagis": ("İstanbul merkez", "01–24 damgalı saatlerin toplamı", "yağış, mm", "≥ 1 mm"),
    "birlikte": ("İstanbul merkez", "yalnız 850 hPa ≤ −8 °C olan saatlerin toplamı", "yağış, mm; aynı üye ve saatte", "≥ 1 mm"),
    "kar": ("merkez, Çatalca, Şile, Sancaktepe; en karlı nokta", "01–24 damgalı saatlerin toplamı",
            f"kar, cm: modelin kendi karı ile yağış saatinde 850 hPa ≤ {_d(T850_SNOW)} °C ve ıslak termometre ≤ {_d(WETBULB_SNOW)} °C koşulunun ortalaması", f"≥ {_d(SNOW_EVENT_CM)} cm"),
    "birikme": ("aynı dört nokta; en yüksek nokta", "yalnız 2 m sıcaklığı ≤ " + _d(T2M_ACCUM) + " °C olan saatler", "aynı kar, cm", f"≥ {_d(SNOW_EVENT_CM)} cm"),
}
IZLENEN = ("oluk", "blok", "gecis", "sira", "soguma", "yagis", "birlikte", "kar", "birikme")             # dünle karşılaştırılan
KISA_KONU = {"oluk": "Türkiye–Balkan oluğu", "blok": "blokaj", "gecis": "soğuk geçiş", "sira": "geçiş gününe göre soğuma", "soguma": "İstanbul'da −8 °C", "yagis": "yağış",
             "birlikte": "soğuk ve yağış aynı saatte", "kar": "kar", "birikme": "yerde tutunma"}
ISARET_OLCEK = {"balkan": ("bölgesel", "Balkanlar"), "rusya": ("bölgesel", "Batı Rusya"), "ncp": ("kıtasal", "Kuzey Denizi–Hazar"), "oluk": ("kıtasal", "Türkiye"),
                "blok": ("kıtasal", "İskandinavya"), "ural": ("kıtasal", "Urallar"), "sirt": ("kıtasal", "Britanya–Norveç"), "gronland": ("kıtasal", "Grönland")}


# --- sayı ve tarih -----------------------------------------------------------------------------------

_BIR = {1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}
_ON = {10: "u", 20: "si", 30: "u", 40: "ı", 50: "si", 60: "ı", 70: "i", 80: "i", 90: "ı", 0: "ü"}


def uye(x: list | None) -> str:
    """[12, 30] → geçerli 30 üyeden 12'si"""
    if not x:
        return "üye sayısı yok"
    k, n = x
    return f"geçerli {n} üyenin hiçbiri" if not k else f"geçerli {n} üyenin tamamı" if k == n else f"geçerli {n} üyeden {k}'{_BIR[k % 10] if k % 10 else _ON[k % 100]}"


pay = lambda x: x[0] / x[1]
eksi = lambda s: s.replace("-", "−").replace(".", ",")
der = lambda x: eksi(f"{x:.0f}") if round(x) else "0"
OZEL = ("İ", "Balkan", "Britanya", "Türkiye", "Kırım", "Karadeniz")
kucuk = lambda s: s if s.startswith(OZEL) else s[:1].lower() + s[1:]
buyuk = lambda s: {"i": "İ", "ı": "I"}.get(s[:1], s[:1].upper()) + s[1:]
gunler = lambda a, b: [str(g(a) + timedelta(i)) for i in range((g(b) - g(a)).days + 1)]
ortak = lambda a, b, c, d: max(0, (min(g(b), g(d)) - max(g(a), g(c))).days + 1)
an = lambda s: None if not s or "T" not in s else datetime.fromisoformat(s)
kaydir = lambda s, n: str(g(s) + timedelta(n))


def dilimler(bugun: str) -> list[dict]:
    """Bugün, 1–10 tek tek, sonra dört dönem. 36 günün her biri tam bir dilimdedir."""
    tek = [("bugün", 0, 0)] + [(str(i), i, i) for i in range(1, 11)] + [(f"{a}–{b}", a, b) for a, b in DILIM]
    return [{"k": k, "ilk": kaydir(bugun, a), "son": kaydir(bugun, b), "gun": b - a + 1} for k, a, b in tek]


# --- kaynağın zamanı ---------------------------------------------------------------------------------

def erisim(r: dict | None, kesim: str) -> tuple[str, str]:
    """Bu girdi veri kesim anında elde miydi? → (kanıtlı | kesimden sonra | kanıtlanamıyor | yok, açıklama)"""
    if not r:
        return "kanıtlanamıyor", "kaynak kaydı yok"
    if r["durum"] == "eksik":
        return "yok", r.get("not") or "alınamadı"
    k, y, i = an(kesim), an(r.get("yayin")), an(r.get("indirme"))
    if y and y > k:
        return "kesimden sonra", f"{y:%d.%m %H.%M} UTC'de yayımlandı, veri kesiminden sonra"
    if y or i and i <= k:
        return "kanıtlı", "yayımlanma saati kesimden önce" if y else "kesimden önce indirildi; yayımlanma saatini kaynak bildirmiyor"
    return "kanıtlanamıyor", "yayımlanma saati bilinmiyor, indirme kesimden sonra" if i else "yayımlanma ve indirme saati bilinmiyor"


def kaynak_hali(r: dict, G: dict) -> dict:
    """Birbirine karıştırılmayan dört soru: dosya ne zaman alındı, o gün erişilebilir miydi, hangi koşu olduğu doğrulandı mı, karara girebilir mi."""
    kod, k, i = KODU.get(r["ad"]), an(G["kesim"]), an(r.get("indirme"))
    var = r["durum"] != "eksik"
    e, enot = erisim(r, G["kesim"])
    tahmin = var and (bool(r["baslangic"]) or "kaynak bildirmiyor" in r.get("not", ""))
    dosya = {"alindi": var, "indirme": r.get("indirme"), "nasil": "alınamadı" if not var else r.get("indirme_not") or "indirme saati bilinmiyor" if not i else
             "arşivden sonradan indirildi" if i > k else "kesimden önce indirildi"}
    kosu = {"dogrulandi": bool(r["baslangic"]) if tahmin else None, "baslangic": r["baslangic"],
            "not": "" if not var else "ölçüm ya da analiz; model koşusu yok" if not tahmin else "koşu başlangıcı biliniyor" if r["baslangic"] else "koşu başlangıcını kaynak bildirmiyor"}
    yas = aile.yas_hali(r["baslangic"], g(G["bugun"])) if kod in KARARDA and var else None
    if not var or e == "kesimden sonra":
        karar = {"hal": "kullanılmadı", "neden": enot}
    elif kod in KARARDA:
        karar = {"hal": "uygun değil" if yas else "karar hesabında", "neden": yas or KARARDA[kod]}
    else:
        karar = {"hal": "yalnız bağlam", "neden": "hiçbir karar formülüne girmiyor" + ("" if kosu["dogrulandi"] is not False else "; koşusu doğrulanmadığı için güncel destek de sayılmaz")}
    P = (G.get("koken") or {}).get(kod, {}).get("parca")
    a, b = r["gecerli"][0], an(r["baslangic"])
    once = bool(b and a and (an(a) or datetime.combine(g(a), datetime.min.time(), timezone.utc)) < b)
    koken = P or ([] if not once else None)
    knot = ("" if P or not once else "Koşudan önceki günler ölçüm arşivinden, sonrası tahmin." if kod == "vorteks" else "Koşudan önceki saatlerin hangi koşudan geldiğini kaynak bildirmiyor." if kod in UFUK_SAAT else
            "Koşudan önceki parçanın kökeni bu girdide kayıtlı değil.")
    return {"erisim": e, "erisim_not": enot, "dosya": dosya, "kosu": kosu, "karar": karar, "koken": koken, "koken_not": knot, "gecis_kosusu": gecis_kosusu(G, kod)}


def gecis_kosusu(G: dict, kod: str) -> dict[str, str]:
    """Geçiş ve kapı sayıları günün öteki değerlerinden başka koşudan gelen günler → o koşu. Geçiş ile sonraki 48 saat tek koşudan okunduğu için olur."""
    K = (G.get("uyeler") or {}).get(kod, {}).get("kapi", {})
    return {d: r["kosu"] for d, r in K.items() if d >= G["bugun"] and r.get("kosu") and (x := _kosular(G, kod, d)) and x != [r["kosu"]]}


class Kaynaklar:
    def __init__(self, G: dict):
        self.L, self.kesim = {r["ad"]: r for r in G["kaynaklar"]}, G["kesim"]
        self.bugun = g(G["bugun"])

    def bak(self, kod: str) -> dict:
        ad = KAYNAK.get(kod, kod)
        r = self.L.get(ad)
        hal, not_ = erisim(r, self.kesim)
        return {"kaynak": ad, "erisim": hal, "erisim_not": not_, "baslangic": (r or {}).get("baslangic"), "yayin": (r or {}).get("yayin"),
                "indirme": (r or {}).get("indirme"), "durum": (r or {}).get("durum", "kayıt yok")}

    def kullanilir(self, kod: str) -> bool:
        return self.bak(kod)["erisim"] not in ("kesimden sonra", "yok")

    def eski(self, kod: str) -> str | None:
        """Model koşusu güncel destek olamıyorsa nedeni; erken takipteki yaş kuralı."""
        return aile.yas_hali(self.bak(kod)["baslangic"], self.bugun)


# --- bulgular ----------------------------------------------------------------------------------------

class Defter:
    """Bulgular sırayla numara alır; metindeki her önemli söz bu numarayı taşır."""

    def __init__(self, G: dict):
        self.G, self.K, self.L, self._var = G, Kaynaklar(G), [], {}

    def ekle(self, olcek, konu, ad, kod, bolge, gecerli, *, deger=None, birim="", uye=None, gun=None, seri=None, tur="tahmin", karar=None, bulgu="", eksik=None, ek=None, kapsam=None) -> str:
        imza = (konu, kod, bolge, tuple(gecerli), str(ek))
        if imza in self._var:
            return self._var[imza]
        k = self.K.bak(kod)
        A = aile.KOKEN.get(kod if kod in aile.KOKEN else {"ao": "cpc_endeks", "nao": "cpc_endeks", "jet": "gefs_jet", "ssw": "gefs_ssw", "vorteks": "gfs", "profil": "gfs",
                                                         "ivt": "gfs"}.get(kod, "endeks_olcum"))
        if k["erisim"] in ("kesimden sonra", "yok"):
            deger = uye = gun = seri = None
            eksik = k["erisim_not"]
        r = {"id": f"K{len(self.L) + 1:02d}", "olcek": olcek, "konu": konu, "ad": ad, "deger": deger, "birim": birim, "uye": uye, "gun": gun, "seri": seri,
             "aile": aile.GOZLEM if tur == "ölçüm" else A[0], "urun": kod, "kaynak": k["kaynak"], "baslangic": k["baslangic"], "erisim": k["erisim"], "bolge": bolge,
             "gecerli": list(gecerli), "kapsam": kapsam, "tur": tur, "rol": "karar" if karar and not eksik else "bağlam", "karar_yeri": karar if not eksik else None,
             "bulgu": "" if eksik else bulgu, "eksik": eksik, "guncel": not eksik and (tur == "ölçüm" or not self.K.eski(kod)),
             "eski_not": None if eksik or tur == "ölçüm" else self.K.eski(kod), "celisen": []}
        self.L.append(r)
        self._var[imza] = r["id"]
        return r["id"]


def _kosular(G: dict, kod: str, gun: str) -> list[str]:
    """O günün değerlerinin geldiği koşular. Tek elemanlı değilse o günün üyesi tek bir üye değildir."""
    X = (G.get("koken") or {}).get(kod, {}).get("gun")
    if X:
        return X.get(gun, [])
    r = next((r for r in G["kaynaklar"] if r["ad"] == KAYNAK[kod]), None)
    if kod in UFUK_SAAT and r and (b := an(r["baslangic"])):       # kaynak gün başına köken bildirmiyor: gün, bildirilen son koşunun ufkundaysa o koşudandır
        a = datetime.combine(g(gun), datetime.min.time(), ZoneInfo(TZ))
        if b <= a and a + timedelta(1) <= b + timedelta(hours=UFUK_SAAT[kod]):
            return [r["baslangic"]]
    return []


bit = lambda h: int(h, 16)


def numara_yaz(no: list[int]) -> str:
    """Kaynak üye numaraları, satırdaki sırayla: [0, 1, 2, 7] → "0-2,7". Sıra korunur; [2, 1] → "2,1"."""
    P: list[list[int]] = []
    for x in map(int, no):
        if P and x == P[-1][1] + 1:
            P[-1][1] = x
        else:
            P.append([x, x])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in P)


def numaralar(r: dict) -> list[int] | None:
    """Satırın üye numaraları, bit sırasıyla. Yazılmamışsa, sayısı tutmuyorsa ya da yinelenen numara varsa None: numara uydurulmaz."""
    try:
        L = [x for p in r["no"].split(",") for a, _, b in [p.partition("-")] for x in range(int(a), int(b or a) + 1)]
    except (KeyError, ValueError, AttributeError):
        return None
    return L if len(L) == r["n"] and len(set(L)) == len(L) else None


def _cevir(r: dict) -> tuple[frozenset, callable]:
    """(satırın üyeleri, bit dizisini o üyelerin kümesine çeviren işlev). Numara yoksa üye satırdaki sırasıdır; o sıra yalnız kendi serisinde geçerlidir."""
    no = numaralar(r) or range(r["n"])
    return frozenset(no), lambda h: frozenset(x for i, x in enumerate(no) if bit(h) >> i & 1)


def seriler(G: dict, kod: str, tur: str, GN: list[str]) -> tuple[dict, list[tuple[dict, str]], tuple[list[str], str]]:
    """GN günlerinin tek koşudan okunabildiği diziler: (ana kayıtlar, [(kayıtlar, koşu)], (koşular, neden)). Önce ana dizi, sonra ek diziler (`ek`) denenir."""
    X = (G.get("uyeler") or {}).get(kod, {})
    kosu = lambda r, d: ([r["kosu"]] if r["kosu"] else []) if "kosu" in r else _kosular(G, kod, d)
    ana = {d: X.get(tur, {})[d] for d in GN if d in X.get(tur, {})}
    out, ilk = [], None
    for S in (X, *X.get("ek", [])):
        T = S.get(tur) or {}
        if not ana or any(d not in T for d in ana):
            continue
        L = [kosu(T[d], d) for d in ana]
        K = sorted({k for x in L for k in x})
        if len(K) == 1 and all(len(x) == 1 for x in L):
            out.append(({d: T[d] for d in ana}, K[0]))
        ilk = ilk or (K, "günler farklı koşulardan geliyor; başka koşunun üyesi aynı üye sayılmadı" if len(K) > 1 else "günlerin hangi koşudan geldiği bilinmiyor")
    return ana, out, ilk or ([], "")


def _seri(G: dict, kod: str, tur: str, GN: list[str]) -> tuple[dict, list[str], str]:
    """(GN günlerinin kayıtları, geldiği koşular, neden). Hiçbir dizi günleri tek koşudan vermiyorsa neden dolar."""
    ana, L, yok = seriler(G, kod, tur, GN)
    return (L[0][0], [L[0][1]], "") if L else (ana, *yok)


def _ayni_uyeler(L: list[dict]) -> str:
    """Satırlar aynı üyeleri mi taşıyor? Taşımıyorsa nedeni. Sıraları ayrı olabilir; numara varsa üye numarasıyla, yoksa satırdaki yeriyle izlenir."""
    if len({r["n"] for r in L}) != 1:
        return "günlerin üye sayısı farklı"
    if len({numaralar(r) is None for r in L}) != 1:
        return "üye numarası yalnız bazı günlerde kayıtlı"
    return "" if len({_cevir(r)[0] for r in L}) == 1 else "günlerin üye numaraları farklı"


def uye_gunleri(I: dict, GN: list[str]) -> dict:
    """Tek koşunun İstanbul satırları → {evren: üyeler, tam: bütün günleri 24 saat ve geçerli olanlar, gun: {gün: {konu: o gün gösteren geçerli üyeler}}}.

    Saati eksik ya da hiç olmayan günde göstermeyen üye için söz söylenmez; o yüzden `tam` dışında kalır."""
    evren = _cevir(next(iter(I.values())))[0]
    tam, gun = evren if len(I) == len(GN) else frozenset(), {}
    for d, r in I.items():
        f = _cevir(r)[1]
        ok = f(r["gecerli"])
        gun[d] = {k: f(r[k]) & ok for k in ("kar", "birikme", "soguma", "yagis", "birlikte", "faz") if k in r}
        tam = tam & ok if r["saat"] >= 24 else frozenset()
    return {"evren": evren, "tam": tam, "gun": gun}


def donem(G: dict, kod: str, konu: str, a: str, b: str) -> dict:
    """a–b arasında göstergeyi en az bir gün gösteren üyeler; her üye bir kez.

    → {uye, gosteren, gostermeyen, bilinmiyor, gun: ölçülen gün, gunler, kosu, neden}. Sayılamıyorsa gosteren None ve neden dolu."""
    GN = gunler(a, b)
    I, K, neden = _seri(G, kod, "ist", GN)
    var = [d for d in GN if d in I]
    bos = {"uye": None, "gosteren": None, "gostermeyen": None, "bilinmiyor": None, "gun": len(var), "gunler": len(GN), "kosu": None}
    if not var:
        return bos | {"neden": "bu dönem için veri yok" if (G.get("uyeler") or {}).get(kod, {}).get("ist") else "üye kimlikleri bu girdide yok"}
    if neden := neden or _ayni_uyeler(list(I.values())):
        return bos | {"kosu": K, "neden": neden}
    M = uye_gunleri(I, GN)
    e = frozenset().union(*(x[konu] for x in M["gun"].values()))
    n, y = len(M["evren"]), len(M["tam"] - e)
    return {"uye": n, "gosteren": len(e), "gostermeyen": y, "bilinmiyor": n - len(e) - y, "gun": len(var), "gunler": len(GN), "kosu": K, "neden": "",
            "kismi_gun": {d: I[d]["saat"] for d in var if I[d]["saat"] < 24}}


def gecis_bagi(G: dict, kod: str, a: str, b: str) -> dict:
    """Kapı geçişlerinin bu döneme bağlanması: aynı üyede, geçiş anından 6–48 saat sonra, a–b günlerinden birinde İstanbul'da 850 hPa ≤ −8 °C.

    oncu: dönemden önceki iki gün; icinde: dönemin günleri. Bir geçiş bağlanmadıysa o döneme sayılmaz."""
    GN, ON = gunler(a, b), gunler(kaydir(a, -ONCE), kaydir(a, -1))
    K, kosu, neden = _seri(G, kod, "kapi", ON + GN)
    gec = {d: [(bit(K[d]["nw"]) | bit(K[d]["ne"])).bit_count(), bit(K[d]["gecerli"]).bit_count()] for d in ON + GN if d in K}
    if not gec:
        S = G["urunler"].get(kod, {}).get("gun", {})
        return {"uye": None, "oncu_gun": {d: S[d]["gecis"] for d in ON if S.get(d, {}).get("gecis")}, "toplam": None, "neden": "geçişin hangi güne bağlandığı bu girdide yok"}
    fark_ = _ayni_uyeler([K[d] for d in gec])
    n = None if fark_ else K[next(iter(gec))]["n"]
    r = {"uye": n, "oncu_gun": {d: gec[d] for d in ON if d in gec}, "oncu": None, "icinde": None, "toplam": None, "bilinmiyor": None, "hedef": {}, "gun": len(gec), "gunler": len(ON + GN), "neden": ""}
    if n is None:
        return r | {"neden": fark_}
    if neden and any("kosu" in K[d] for d in gec):
        return r | {"kosu": kosu, "neden": neden}
    evren = _cevir(K[next(iter(gec))])[0]
    X, bil, farkli = {"oncu": frozenset(), "icinde": frozenset()}, evren if len(gec) == len(ON + GN) else frozenset(), set()
    for d in gec:
        f = _cevir(K[d])[1]
        bil &= f(K[d]["gecerli"])
        for h in [h for h in gunler(d, kaydir(d, 2)) if a <= h <= b]:
            bil &= f(K[d]["hedef_tam"].get(h, "0")) if "hedef_tam" in K[d] else _cevir(K[h])[1](K[h]["ist_tam"]) if h in K else frozenset()
        for h, x in K[d]["hedef"].items():
            if not a <= h <= b:
                continue
            if "kosu" not in K[d] and _kosular(G, kod, d) != _kosular(G, kod, h) or "kosu" not in K[d] and len(_kosular(G, kod, d)) != 1:      # eski biçimli girdi
                farkli.add(d)
                bil = frozenset()
                continue
            m = f(x["nw"]) | f(x["ne"])
            X["oncu" if d < a else "icinde"] |= m
            y = r["hedef"].setdefault(d, {})
            y[h] = len(m)
    if farkli:
        r["neden"] = "geçiş ve soğuma günleri farklı koşulardan geliyor; başka koşunun üyesi aynı üye sayılmadı"
        return r
    T = X["oncu"] | X["icinde"]
    return r | {"oncu": len(X["oncu"]), "icinde": len(X["icinde"]), "toplam": len(T), "bilinmiyor": len(evren - bil - T)}


def urun_kanit(D: Defter, konu: str, a: str, b: str) -> list[str]:
    """Bir konuda her modelin a–b arasındaki en yüksek günlük üye payı. Dönemi kapsamayan model "yok" diye geçer, sıfır sayılmaz."""
    olcek, ad, bolge, karar = KONU[konu]
    out = []
    for kod, u in D.G["urunler"].items():
        X = {d: r[konu] for d in gunler(a, b) if (r := u["gun"].get(d)) and r.get(konu) is not None}
        eksik = None if X else "bu dönem için veri yok" if u.get("alan", {}).get(konu) else "bu modelden bu bilgi okunmuyor"
        if X:
            d = max(X, key=lambda d: (pay(X[d]), -g(d).toordinal()))
            N = len(gunler(a, b))
            out.append(D.ekle(olcek, konu, ad, kod, bolge, (min(X), max(X)), deger=round(pay(X[d]), 3), birim="günlük üye payı", uye=X[d], gun=d, seri=X, karar=karar,
                              bulgu=f"{URUN[kod][2]} {X[d][0]}/{X[d][1]} ({_tarih(d)}" + ("" if len(X) == N else f"; {N} günün yalnız {len(X)} günü ölçüldü, dönem sonucu değil") + ")", kapsam=[len(X), N]))
        else:
            out.append(D.ekle(olcek, konu, ad, kod, bolge, (a, b), eksik=eksik))
    return out


def kuresel(D: Defter, a: str, b: str) -> list[str]:
    G, out = D.G, []
    for k in ("ao", "nao"):
        E = G["endeks"].get(k) or {}
        X = {d: v for d, v in (E.get("tahmin") or {}).items() if a <= d <= b}
        if X:
            o = sum(X.values()) / len(X)
            out.append(D.ekle("küresel", k, k.upper(), k, "Kuzey yarımküre" if k == "ao" else "Kuzey Atlantik", (min(X), max(X)), deger=round(o, 2), birim="σ",
                              bulgu=f"{k.upper()} tahmini {_aralik(min(X), max(X))} ortalaması {eksi(f'{o:+.1f}')}"))
        else:
            son = max(E.get("tahmin") or {}, default=None)
            out.append(D.ekle("küresel", k, k.upper(), k, "Kuzey yarımküre", (a, b), eksik=f"tahmin {_tarih(son)} günü bitiyor" if son else "tahmin yok"))
    m = G.get("mjo")
    out.append(D.ekle("küresel", "mjo", "MJO", "mjo", "Tropik kuşak", (m["gun"], m["gun"]) if m else (a, b), deger=m and m["genlik"], birim="genlik", tur="ölçüm",
                      bulgu=m and f"MJO {_tarih(m['gun'])} ölçümü: faz {m['faz']}, genlik {eksi(format(m['genlik'], '.1f'))}", eksik=None if m else "ölçüm yok"))
    v = G.get("vorteks")
    out.append(D.ekle("küresel", "vorteks", "Kutup girdabı, 10 hPa 60° kuzey rüzgârı", "vorteks", "Kuzey Kutbu", (v["gun"], v["gun"]) if v else (a, b), deger=v and v["u"], birim="m/s",
                      tur="ölçüm", bulgu=v and f"Kutup girdabı {_tarih(v['gun'])} günü {v['u']:.0f} m/s, normali {v['normal']:.0f} m/s", eksik=None if v else "ölçüm yok"))
    S = [s for s in G.get("ssw") or [] if ortak(s["start"], s["end"], a, b)]
    for s in S:
        out.append(D.ekle("küresel", "ssw", "Ani stratosfer ısınması (SSW)", "ssw", "Kuzey Kutbu", (s["start"], s["end"]), deger=s["pay"], birim="dönem üye payı",
                          bulgu=f"SSW, {_aralik(s['start'], s['end'])}: " + (f"GEFS üyelerinin %{100 * s['pay']:.0f} kadarı gösteriyor" if s["pay"] else "gösteren GEFS üyesi yok")))
    if not S:
        out.append(D.ekle("küresel", "ssw", "Ani stratosfer ısınması (SSW)", "ssw", "Kuzey Kutbu", (a, b), eksik="bu dönem için senaryo yok"))
    for c in G.get("aylik") or []:
        ims = c["key"] == "ims"
        out.append(D.ekle("bölgesel" if ims else "küresel", c["key"], c["name"], c["name"], "Balkanlar–Karadeniz kuzeyi–Batı Rusya" if ims else "yarımküre ölçeği", (c["valid"] or b, c["valid"] or b),
                          deger=c.get("value"), birim=c.get("unit") or "", tur="ölçüm", bulgu=f"{c['name']}: {c['text'].rstrip('.')}", eksik=c.get("eksik")))
    return out


def kitasal(D: Defter, a: str, b: str) -> list[str]:
    G, out = D.G, [i for k in ("oluk", "blok", "sirt") for i in urun_kanit(D, k, a, b)]
    H = [w for w in (G.get("hareket") or {}).get("haftalar", []) if ortak(w["start"], w["end"], a, b)]
    for w in H:
        for i in w["isaret"]:
            ol, bo = ISARET_OLCEK[i["k"]]
            out.append(D.ekle(ol, "isaret_" + i["k"], ISARET[i["k"]][0], "gefs35", bo, (w["start"], w["end"]), deger=i["p"], birim="haftalık üye payı", karar="erken takip puanı",
                              bulgu=f"35 günlük GEFS, {w['ad']} haftası: {ISARET[i['k']][0]}, üyelerin %{100 * i['p']:.0f} kadarı (olağanı %{100 * i['hep']:.0f})"))
    if not H:
        var = (G.get("hareket") or {}).get("haftalar")
        out.append(D.ekle("kıtasal", "isaret", "35 günlük GEFS işaretleri", "gefs35", "Avrupa–Türkiye", (a, b), eksik="bu dönem haftalık takibin dışında" if var else "35 günlük koşu alınamadı"))
    E = [w for w in G.get("ec46") or [] if w.get("z") and ortak(w["start"], w["end"], a, b)]
    for w in E:
        z = w["z"]
        n = ortak(w["start"], w["end"], a, b)
        out.append(D.ekle("kıtasal", "ec46_desen", "EC46 haftalık desen", "ec46", "Avrupa–Türkiye", (w["start"], w["end"]), deger=z, birim="σ", karar="günlük olasılığın hafta çarpanı ve ECMWF ailesinin oyu",
                          bulgu=f"EC46, {_aralik(w['start'], w['end'])} haftası (dönemle {n} gün ortak): Balkan soğuğu {eksi(format(z['balkan'], '+.1f'))} σ, kuzeyli akış {eksi(format(z['ncp'], '+.1f'))} σ"))
    if not E:
        out.append(D.ekle("kıtasal", "ec46_desen", "EC46 haftalık desen", "ec46", "Avrupa–Türkiye", (a, b), eksik="bu dönemle örtüşen EC46 haftası yok"))
    J = [w for w in G.get("jet") or [] if ortak(w["start"], w["end"], a, b)]
    for j in J:
        out.append(D.ekle("kıtasal", "jet", "300 hPa jet örneği, 25° doğu", "jet", "Doğu Akdeniz", (j["start"], j["end"]), deger=j["south"], birim="haftalık üye payı",
                          bulgu=f"Jet, {_aralik(j['start'], j['end'])} haftası: güneyde güçlü rüzgâr gösteren GEFS üyeleri %{100 * j['south']:.0f}, kuzeyde %{100 * j['north']:.0f}"))
    if not J:
        out.append(D.ekle("kıtasal", "jet", "300 hPa jet örneği, 25° doğu", "jet", "Doğu Akdeniz", (a, b), eksik="bu haftalar için jet örneği yok"))
    return out


def bolgesel(D: Defter, a: str, b: str) -> list[str]:
    out = [i for k in ("balkan_kapi", "kirim_kapi", "gecis") for i in urun_kanit(D, k, a, b)]
    for kod, u in D.G["urunler"].items():
        if not u.get("alan", {}).get("gecis"):
            continue
        r = gecis_bagi(D.G, kod, a, b)
        t = r.get("toplam")
        out.append(D.ekle("bölgesel", "bagli", "Geçişten 6–48 saat sonra, dönemin günlerinde İstanbul'da 850 hPa ≤ −8 °C (aynı üye)", kod, KAPI, (kaydir(a, -ONCE), b), deger=None if t is None else round(t / r["uye"], 3),
                          birim="dönem üye payı", uye=None if t is None else [t, r["uye"]], seri={}, kapsam=[r.get("gun"), r.get("gunler")],
                          bulgu="" if t is None else f"{URUN[kod][2]} {t}/{r['uye']}" + (f", {r['bilinmiyor']} üye bilinmiyor" if r["bilinmiyor"] else ""), eksik=r["neden"] or None))
    if not D.G.get("uyeler"):
        out += urun_kanit(D, "sira", a, b)
    for kod, u in D.G["urunler"].items():
        X = {d: r for d in gunler(a, b) if (r := u["gun"].get(d)) and r.get("balkan_t") is not None}
        if X:
            for alan, bo in (("balkan_t", "Balkanlar"), ("kirim_t", "Kırım")):
                d = min(X, key=lambda d: X[d][alan])
                out.append(D.ekle("bölgesel", alan, f"{bo} 850 hPa sıcaklığı", kod, bo, (min(X), max(X)), deger=X[d][alan], birim="°C", gun=d,
                                  bulgu=f"{URUN[kod][2]}: {bo} 850 hPa ortancası en düşük {der(X[d][alan])} °C ({_tarih(d)})"))
    i = D.G.get("ivt") or {}
    B = [x for x in i.get("blok", []) if ortak(x["start"][:10], x["end"][:10], a, b)]
    out.append(D.ekle("bölgesel", "ivt", "Nem taşınımı (IVT)", "ivt", IST, (B[0]["start"][:10], B[-1]["end"][:10]) if B else (a, b), deger=max((x["value"] for x in B), default=None),
                      birim="kg m⁻¹ s⁻¹", bulgu=B and f"Nem taşınımı en çok {max(x['value'] for x in B):.0f} kg m⁻¹ s⁻¹",
                      eksik=None if B else f"nem taşınımı verisi {_tarih(i['blok'][-1]['end'][:10])} günü bitiyor" if i.get("blok") else i.get("eksik") or "nem taşınımı verisi yok"))
    return out


def yerel(D: Defter, a: str, b: str) -> list[str]:
    G = D.G
    out = [i for k in ("soguma", "yagis", "birlikte", "kuzeyli", "deniz", "kar", "birikme") for i in urun_kanit(D, k, a, b)]
    P = [p for p in G.get("profil") or [] if a <= p["t"][:10] <= b]
    son = max((p["t"][:10] for p in G.get("profil") or []), default=None)
    out.append(D.ekle("yerel", "profil", "Dikey sıcaklık ve nem profili", "profil", IST, (P[0]["t"][:10], P[-1]["t"][:10]) if P else (a, b), deger=len(P) or None, birim="profil",
                      bulgu=" ".join(p["ad"] + ": " + p["text"] for p in P[:1]), eksik=None if P else f"profil {_tarih(son)} günü bitiyor" if son else "profil alınamadı"))
    s = G.get("sst")
    out.append(D.ekle("yerel", "sst", "Karadeniz su sıcaklığı", "sst", "Güneybatı Karadeniz", (G["bugun"], G["bugun"]), deger=s and round(s["sst"], 1), birim="°C", tur="ölçüm",
                      bulgu=s and f"Karadeniz suyu {eksi(format(s['sst'], '.1f'))} °C ({s['source']})", eksik=None if s and not s.get("yedek") else "ölçüm yok; hesaplarda takvim ortalaması kullanıldı"))
    out.append(D.ekle("yerel", "yuzey", "Zemin sıcaklığı ve yerdeki kar", "yüzey", IST, (a, b), eksik="veri akışında zemin sıcaklığı ve İstanbul'da yerdeki kar ölçümü yok"))
    return out


# --- göstergeler -------------------------------------------------------------------------------------

def gostergeler(D: Defter, K: list[dict], a: str, b: str) -> list[dict]:
    """Her gösterge kendi bölgesinden ve a–b günlerinden okunur; hiçbiri ötekinin ön şartı değildir. Aynı ailenin modelleri tek görüştür (aynı gündeki paylarının ortalaması).

    hal   aynı gün   en az iki aile aynı geçerli günde ölçütü (%25) geçiyor
          ayrı gün   en az iki aile geçiyor ama ortak günleri yok
          eşik       bir aile geçiyor, başka ailede daha zayıf sinyal var
          tek aile   bir aile geçiyor, dönemi bütünüyle ölçen öteki ailelerde hiçbir üye göstermiyor
          tek veri   bir aile geçiyor, karşılaştırılacak başka aile yok ya da dönemi yarım ölçüyor
          zayıf      hiçbir aile geçmiyor ama gösteren üye var
          yok        dönemi bütünüyle ölçen en az bir aile var, hiçbir üye göstermiyor
          belirsiz   ölçülemedi ya da yalnız bir bölümü ölçüldü ve gösteren yok"""
    out, GN = [], gunler(a, b)
    for konu in GOSTERGE:
        _, ad, bolge, _ = KONU[konu]
        A, disarda = {}, []
        for k in K:
            if k["konu"] != konu or k["bolge"] != bolge:
                continue
            X = {d: x for d, x in (k["seri"] or {}).items() if a <= d <= b}
            if not X or not k["guncel"]:
                disarda.append({"kaynak": k["kaynak"], "aile": k["aile"], "neden": k["eksik"] or k["eski_not"] or "bu dönemi kapsamıyor"})
                continue
            d = max(X, key=lambda d: (pay(X[d]), -g(d).toordinal()))
            A.setdefault(k["aile"], {"urun": []})["urun"].append({"urun": k["urun"], "uye": X[d], "gun": d, "kanit": k["id"], "olculen_gun": len(X), "gunler": len(GN), "seri": X,
                                                                  "donem": donem(D.G, k["urun"], konu, a, b) if konu in ("soguma", "yagis", "birlikte", "kar", "birikme") else None})
        P = {}
        for x, r in A.items():
            P[x] = {d: sum(L) / len(L) for d in GN if (L := [pay(u["seri"][d]) for u in r["urun"] if d in u["seri"]])}
            z = max(P[x], key=lambda d: (P[x][d], -g(d).toordinal()))
            r |= {"pay": round(P[x][z], 3), "gun": z, "tam": len(P[x]) == len(GN), "hal": "geçiyor" if P[x][z] >= GORUNUR else "zayıf" if P[x][z] else "görmüyor" if len(P[x]) == len(GN) else "yarım ölçüldü"}
        L = {h: [x for x in A if A[x]["hal"] == h] for h in ("geçiyor", "zayıf", "görmüyor", "yarım ölçüldü")}
        gec = L["geçiyor"]
        ortak_ = [d for d in GN if sum(P[x].get(d, 0) >= GORUNUR for x in gec) >= 2]
        hal = ("aynı gün" if ortak_ else "ayrı gün" if len(gec) >= 2 else "eşik" if gec and L["zayıf"] else "tek aile" if gec and L["görmüyor"] and not L["yarım ölçüldü"] else "tek veri" if gec else
               "zayıf" if L["zayıf"] else "yok" if L["görmüyor"] else "belirsiz")
        # karşılaştırma günü: en çok ailenin ölçtüğü günler içinde aile paylarının ortalaması en yüksek olan
        n = max((sum(d in p for p in P.values()) for d in GN), default=0)
        t = max((d for d in GN if n and sum(d in p for p in P.values()) == n), key=lambda d: (round(sum(p[d] for p in P.values() if d in p), 6), -g(d).toordinal()), default=None)
        out.append({"k": konu, "ad": ad, "bolge": bolge, "gecerli": [a, b], "hal": hal, "ortak_gunler": ortak_, "aileler": A, "disarda": disarda,
                    "ayni_gun": t and {"gun": t, "uye": {u["urun"]: u["seri"][t] for r in A.values() for u in r["urun"] if t in u["seri"]}},
                    "neden": "" if hal != "belirsiz" else (disarda[0]["neden"] if disarda and not A else "dönemin yalnız bir bölümü ölçüldü" if A else "veri yok")})
        for r in A.values():
            for u in r["urun"]:
                u.pop("seri")                                  # gün gün seri kanıtta duruyor
    return out


def sonuc(Z: list[dict]) -> dict:
    """Kar yağışı ve yerde birikim ayrı yazılır. Yağış, soğuma ya da kar verisi yoksa kar sonucu belirsiz kalır; geçiş tek başına sonuç vermez.
    birlikte: göstergelerin hepsinin aynı üyede, aynı noktada ve bağlı saatlerde gerçekleştiği sayılamaz, çünkü ayrı noktalarda ve saatlerde ölçülürler."""
    H = {z["k"]: z for z in Z}
    ad = {"soguma": "soğuma", "yagis": "yağış", "kar": "kar"}
    yok = [ad[k] for k in ad if H[k]["hal"] == "belirsiz"]
    if yok:
        gec = " Kapıda geçiş görülmesi bu eksiği kapatmaz." if H["gecis"]["hal"] not in ("belirsiz", "yok") else ""
        kar = {"hal": "belirsiz", "neden": f"İstanbul için {_say(yok)} verisi {'dönemin tümünü kapsamıyor' if any(H[k]['aileler'] for k in ad if H[k]['hal'] == 'belirsiz') else 'yok'}; kar yağıp yağmayacağı çıkarılamadı.{gec}"}
    else:
        kar = {"hal": H["kar"]["hal"], "neden": ""}
    bir = ({"hal": "belirsiz", "neden": "Kar yağışı belirsizken birikim söylenemez."} if yok else
           {"hal": "belirsiz", "neden": "Birikim hesabı yok."} if H["birikme"]["hal"] == "belirsiz" else
           {"hal": H["birikme"]["hal"], "neden": "Yalnız model hesabı; zemin sıcaklığı ölçülmüyor."})
    return {"kar": kar, "birikme": bir, "birlikte": {"deger": None, "neden": "Geçiş kapıda ve 6 saatlik anlarda, soğuma ile yağış İstanbul merkezde, kar ise dört noktanın en karlısında ölçülüyor; hepsi aynı üye, nokta ve saate bağlanmadı."}}


def celiski(K: list[dict]) -> None:
    """Aynı konuda, ortak günlerde biri gören biri hiç görmeyen iki ailenin bulguları birbirine bağlanır."""
    for x in K:
        if x["uye"] and x["guncel"]:
            x["celisen"] = [y["id"] for y in K if y["konu"] == x["konu"] and y["uye"] and y["guncel"] and y["aile"] != x["aile"] and set(x["seri"]) & set(y["seri"])
                            and (pay(x["uye"]) >= GORUNUR and not y["uye"][0] or pay(y["uye"]) >= GORUNUR and not x["uye"][0])]


def kalan(bugun: date, a: str, b: str) -> dict:
    """İstanbul takvimine göre dönemin başına ve sonuna kalan gün. Orta gün ayrı ve etiketli durur."""
    x, y = (g(a) - bugun).days, (g(b) - bugun).days
    orta = g(a) + timedelta((g(b) - g(a)).days // 2)
    s = f"{x}–{y} gün" if x > 0 else "bugün başlıyor" + (f", {y} gün sonra bitiyor" if y else " ve bitiyor") if x == 0 else f"{-x} gün önce başladı, " + (f"{y} gün sonra bitiyor" if y > 0 else "bugün bitiyor" if y == 0 else f"{-y} gün önce bitti")
    return {"baslangic": x, "bitis": y, "orta": str(orta), "orta_gun": (orta - bugun).days, "metin": s}


def incele(D: Defter, a: str, b: str) -> dict:
    ids = {"küresel": kuresel(D, a, b), "kıtasal": kitasal(D, a, b), "bölgesel": bolgesel(D, a, b), "yerel": yerel(D, a, b)}
    T = {k["id"]: k for k in D.L}
    ids = {o: [i for L in ids.values() for i in L if T[i]["olcek"] == o] for o in ids}
    Z = gostergeler(D, [T[i] for L in ids.values() for i in L], a, b)
    return {"start": a, "end": b, "ad": _aralik(a, b), "kalan": kalan(D.K.bugun, a, b), "olcekler": ids, "gostergeler": Z, "gecis": {k: gecis_bagi(D.G, k, a, b) for k, u in D.G["urunler"].items()
            if u.get("alan", {}).get("gecis") and D.K.kullanilir(k)}, "sonuc": sonuc(Z), "dilimler": [x["k"] for x in dilimler(D.G["bugun"]) if ortak(x["ilk"], x["son"], a, b)],
            "sessiz": (g(a) - D.K.bugun).days >= SESSIZ}


# --- olaylar -----------------------------------------------------------------------------------------

def eslesme(o: dict, W: dict | None) -> dict:
    """Takip kaydının son koşudaki yeri. Üç şey ayrı durur: kaydın gerçekten eşleştiği son pencerenin puanı, kaydın eski tarihlerinin bugünkü puanı ve eşleşme durumu.

    Eşleşme kaybı fiziksel zayıflama değildir: aynı tarihlerin puanı artmış, düşmüş ya da yakındaki pencere başka kayda yazılmış olabilir. W: `gunluk35.pencereler`."""
    (iz, kars), kac, sahip = uyari.izler(o), o.get("kacan", 0) or int(bool(o.get("devir"))), o.get("sahip", "gefs35")
    son, simdi_ = iz[-1], kars[-1] if kac and kars else iz[-1]
    tur = "önceki kayıt" if kac else "başka kaynağın kaydı" if sahip != "gefs35" else "güncel"
    r = {"tur": tur, "sahip": KAYNAK[OY_KAYNAK.get(sahip, sahip)], "eslesmeyen_kosu": kac, "son_eslesen": {"kosu": son[0], "puan": son[1], "orta": son[2]},
         "ayni_tarihler": {"kosu": simdi_[0], "puan": simdi_[1], "orta": simdi_[2]}, "yakin": None}
    if W and W["kosu"] == simdi_[0]:
        L = []
        for w in W["aday"]:
            f = (g(w["c"]) - g(o["orta"])).days
            if abs(f) > 7:
                continue
            uy = sistem_takip._uyar(o, {"c": g(w["c"]), "z": w["z"]}) is not None
            L.append({"orta": w["c"], "puan": w["puan"], "gun_farki": f, "desen": round(aile.iliski(o["z"], w["z"]), 2), "uyar": uy})
        r["yakin"] = L
    return r


def yon(o: dict, k: dict, e: dict) -> str:
    """Sistemin yönü. Eşleşme yoksa yön söylenmez; varsa takibin kendi eğilim kuralı okunur."""
    if e["eslesmeyen_kosu"]:
        return "belirsiz"
    iz = uyari.izler(o)[0]
    return "güçleniyor" if uyari.GUCLU in k["haller"] else "zayıflıyor" if uyari.ZAYIF in k["haller"] else "henüz tek koşu" if len({x[0] for x in iz}) < 2 else "belirgin değişim yok"


def gerekce(o: dict, k: dict) -> list[str]:
    """Haber kararının dayandığı değerler, `uyari.karar` sırasıyla. Karar yeniden verilmez; sonuç o işlevden okunur (`bildirim_karari`)."""
    h, gor, iz = o.get("hafta") or {}, {}, uyari.izler(o)[0]
    for x in iz:
        if x[1] >= aile.ESIK:
            gor[x[0]] = x[1]
    p = [x[1] for x in iz if (g(iz[-1][0]) - g(x[0])).days <= 7]
    var = k["eslesme"]["durum"] == "güncel"
    e = uyari.egilim(iz) if var else None
    return [f"Aileler: destek {_say([aile.KISA[a] for a in k['destek']]) if k['destek'] else 'yok'}; karşı {_say([aile.KISA[a] for a in k['karsi']]) if k['karsi'] else 'yok'} (gereken en az {uyari.EN_AZ} destek, karşı yok).",
            f"Dönemin takvim haftası: {h.get('duzey', 'bilinmiyor')}; kar getirebilen işaretlerin puanı {h.get('kar', 'bilinmiyor')} (gereken “hareketli” ve en az {uyari.KAR_PAYI})." if h else "Dönemin takvim haftası: kayıtta yok.",
            f"Süreklilik: eşleştiği ve puanının {aile.ESIK} ve üstü olduğu ayrı koşular " + (", ".join(f"{_tarih(d)} ({v})" for d, v in gor.items()) or "yok") + " (gereken en az iki koşu; puanın artması gerekmez).",
            f"Son koşuda eşleşme: {'var' if var else 'yok'}. " + (f"{'Son' if var else 'Son eşleşmeye kadarki'} yedi günün puanı {' → '.join(map(str, p))}; " if len(p) > 1 else "Eğilim: tek eşleşme var; ") +
            ("eşleşme olmadığı için yön söylenmiyor." if not var else f"takip bunu “{e.lower()}” sayıyor." if e else "takip bunu güçlenme ya da zayıflama saymıyor." if len(p) > 1 else "karşılaştırılamıyor.")]


def olaylar(D: Defter) -> list[dict]:
    """Erken takibin açık kayıtları. Kimlik, durum, oy ve bildirim günü oradan okunur; burada olay açılmaz ve kapatılmaz."""
    out, bugun = [], D.K.bugun
    for o in (D.G.get("takip") or {}).get("olay", []):
        a, b = kaydir(o["orta"], -3), kaydir(o["orta"], 3)
        if o["durum"] == "kapandı" or g(b) < bugun:
            continue
        k = uyari.karar(o, bugun)
        A = {}
        for ad, t in (o.get("aileler") or {}).items():
            L = [OY_KAYNAK[x] for x in t.get("kaynaklar", [t["kaynak"]]) if x in OY_KAYNAK]
            gec = [x for x in L if D.K.bak(x)["erisim"] == "kesimden sonra"]
            oy = "eksik" if ad in k["eksik"] or L and len(gec) == len(L) else t["oy"]
            A[ad] = {"oy": oy, "kaynak": [KAYNAK[x] for x in L], "baslangic": t.get("baslangic"),
                     "neden": "veri kesiminden sonra yayımlandı" if L and len(gec) == len(L) else t.get("neden", "")}
        e = eslesme(o, D.G.get("pencereler"))
        out.append({"id": o["id"], "durum": o["durum"], "orta": o["orta"], "yon": yon(o, k, e), "eslesme": e, "puan": e["son_eslesen"]["puan"], "ayni_tarih_puani": e["ayni_tarihler"]["puan"],
                    "teshis": {"makine_durumu": k["hal"], "haller": k["haller"], "haber": k["haber"], "neden": k["neden"], "kacan": o.get("kacan", 0), "eslesme": k["eslesme"], **dict(zip(("iz", "kars"), uyari.izler(o)))}, "gerekce": gerekce(o, k),
                    "iz": uyari.izler(o)[0], "isaretler": o["p"], "desen": o["z"], "aileler": A,
                    "destek": [x for x in A if A[x]["oy"] == "destek"], "karsi": [x for x in A if A[x]["oy"] == "karşı"], "eksik": [x for x in A if A[x]["oy"] == "eksik"],
                    "bildirim_karari": {"haber": k["haber"], "neden": k["neden"], "verildi": o.get("haber")},
                    "takvim": {"ilk_sinyal_kosu": o["iz"][0][0], "ilk_gorulen_gun": o.get("gor"), "iki_aile": o.get("onay"), "bildirim": o.get("haber")}} | incele(D, a, b))
    sahibi = {o["orta"]: o["id"] for o in out if o["eslesme"]["tur"] == "güncel"}
    for o in out:
        for w in o["eslesme"]["yakin"] or []:
            w["kayit"] = sahibi.get(w["orta"])
    # özet, ana soru ve metin en öndeki kaydı anlatır: son koşuda eşleşen kayıt önce, sonra mevcut durum sırası, destekleyen aile, puan, yakınlık
    return sorted(out, key=lambda o: (bool(o["eslesme"]["eslesmeyen_kosu"]), -uyari.ONEM[o["teshis"]["makine_durumu"]], -len(o["destek"]), -o["puan"], o["start"]) if o["takvim"]["bildirim"] is None else (False, -99, 0, 0, o["start"]))


def iliskiler(OL: list[dict]) -> list[dict]:
    """Tarihi örtüşen kayıtlar neden ayrı duruyor: tarih tek başına birleştirme gerekçesi değildir. Kayıtlar birleştirilmez, yalnız gösterilir."""
    out = []
    for i, x in enumerate(OL):
        for y in OL[i + 1:]:
            n = ortak(x["start"], x["end"], y["start"], y["end"])
            if not n:
                continue
            x_, y_ = sorted((x, y), key=lambda o: o["id"])
            r = aile.iliski(x["desen"], y["desen"])
            neden = []
            for o, z in ((x_, y_), (y_, x_)):
                if o["eslesme"]["tur"] == "önceki kayıt":
                    neden.append(f"{o['id']} son koşuda eşleşmedi" + (f"; yakınındaki {_tarih(z['orta'])} ortalı pencere {z['id']} numaraya yazıldı" if z["eslesme"]["tur"] == "güncel" else ""))
                elif o["eslesme"]["tur"] == "başka kaynağın kaydı":
                    neden.append(f"{o['id']} başka kaynaktan açıldı ({o['eslesme']['sahip']})")
            out.append({"kayit": [x_["id"], y_["id"]], "ortak_gun": n, "desen": round(r, 2), "benzer": r >= aile.BENZER, "neden": neden or ["ikisi de son koşuda ayrı pencereyle eşleşti"]})
    return sorted(out, key=lambda r: r["kayit"])


# --- gün ve dönem ------------------------------------------------------------------------------------

def takvim(D: Defter, OL: list[dict]) -> list[dict]:
    G, out = D.G, []
    U = {k: u for k, u in G["urunler"].items() if D.K.kullanilir(k)}
    for x in dilimler(G["bugun"]):
        GN = gunler(x["ilk"], x["son"])
        M = {}
        for kod, u in U.items():
            X = [u["gun"][d] for d in GN if d in u["gun"]]
            if not X:
                continue
            en = lambda k: max((r[k] for r in X if r.get(k)), key=pay, default=None)
            T = [r["t850"] for r in X if r.get("t850") is not None]
            M[kod] = {"gun": len(X), "t850": [min(T), max(T)] if T else None, "yagis": en("yagis"), "kar": en("kar"), "gecis": en("gecis")}
        r = x | {"modeller": M, "veri_gun": sum(any(d in u["gun"] for u in U.values()) for d in GN), "olaylar": [o["id"] for o in OL if ortak(o["start"], o["end"], x["ilk"], x["son"])]}
        if x["gun"] > 1:
            r["ec46"] = [{"start": w["start"], "end": w["end"], "ortak_gun": ortak(w["start"], w["end"], x["ilk"], x["son"]), "hafta_p": w["p"], "hafta_normal": w["base"], "t_anom": w.get("t_anom")}
                         for w in G.get("ec46") or [] if D.K.kullanilir("ec46") and ortak(w["start"], w["end"], x["ilk"], x["son"])]
            r["hareket"] = [{"start": w["start"], "end": w["end"], "ortak_gun": ortak(w["start"], w["end"], x["ilk"], x["son"]), "puan": w["puan"], "duzey": w["duzey"]}
                            for w in (G.get("hareket") or {}).get("haftalar", []) if D.K.kullanilir("gefs35") and ortak(w["start"], w["end"], x["ilk"], x["son"])]
        out.append(r)
    return out


# --- dünden fark -------------------------------------------------------------------------------------

def satir(G: dict, A: dict) -> dict:
    """Deneysel geçmişin o güne ait satırı: ertesi günün karşılaştırması yalnız buna bakar."""
    K = Kaynaklar(G)
    return {"gun": A["gun"], "sema": SEMA, "kesim": A["kesim"], "tam": A["tam"], "yeniden_kurulan": A["yeniden_kurulan"],
            "olaylar": [{k: o[k] for k in ("id", "start", "end", "orta", "yon", "puan", "ayni_tarih_puani", "isaretler", "takvim")} | {"makine_durumu": o["teshis"]["makine_durumu"], "eslesti": not o["eslesme"]["eslesmeyen_kosu"], "oy": {a: t["oy"] for a, t in o["aileler"].items()}} for o in A["olaylar"]],
            "pencere": A["inceleme"] and [A["inceleme"]["start"], A["inceleme"]["end"]],
            "urunler": {k: {"kosu": K.bak(k)["baslangic"], "gun": {d: {x: r[x] for x in (*IZLENEN, "t850") if r.get(x) is not None} for d, r in u["gun"].items()}}
                        for k, u in G["urunler"].items() if K.kullanilir(k) and u["gun"]},
            "kaynaklar": {r["ad"]: r["durum"] if erisim(r, G["kesim"])[0] not in ("kesimden sonra", "yok") else "eksik" for r in G["kaynaklar"]}}


def gun_kosusu(R: dict, kod: str, konu: str, gun: str) -> str | None:
    """O günkü değerin gerçekten okunduğu koşu. Satırın ürün koşusu modelin son koşusudur; günler başka koşudan gelmiş olabilir. Üye dilimi yoksa ürün koşusu döner."""
    G = R.get("revizyon35")
    if not isinstance(G, dict) or not G.get("koken"):
        return (R["urunler"].get(kod) or {}).get("kosu")
    try:
        if konu in ("gecis", "sira") and gun in (K := gecis_kosusu(G, kod)):
            return K[gun]
        L = _kosular(G, kod, gun)
        return L[0] if len(L) == 1 else None
    except (AttributeError, KeyError, TypeError, ValueError):       # taşınan dünkü kayıt beklenen biçimde değil
        return None


def fiziksel(dun: dict, S: dict, a: str, b: str) -> tuple[list[dict], list[str]]:
    """Aynı model, aynı bölge ve iki günde de verisi olan aynı geçerli günler. Modelin biri eksikse o model karşılaştırılmaz.

    dun, bugun: dönemin en yüksek günlük üye sayısı. İki zirve ayrı günlerdeyse bu bir tarih kaymasıdır, fark verilmez; `ayni_gun` iki günün her birini kendi içinde karşılaştırır.
    Koşu yeni değilse ya da üye sayısı değiştiyse yön söylenmez."""
    out, notlar = [], []
    for kod in URUN:
        x, y = (r["urunler"].get(kod) for r in (dun, S))
        ad = URUN[kod][2]
        vx, vy = (bool(u and any(a <= d <= b for d in u["gun"])) for u in (x, y))
        if vx != vy:
            notlar.append(f"{ad} bu dönem için {'bugün yok' if vx else 'dün yoktu'}; bu model karşılaştırılmadı" + (", zayıflama sayılmadı." if vx else ", güçlenme sayılmadı."))
        if not (vx and vy):
            continue
        ayni = x["kosu"] is not None and x["kosu"] == y["kosu"]
        for konu in IZLENEN:
            O = [d for d in gunler(a, b) if konu in x["gun"].get(d, {}) and konu in y["gun"].get(d, {})]
            if not O:
                continue
            en = lambda u: max(O, key=lambda d: (pay(u["gun"][d][konu]), -g(d).toordinal()))
            dp, dq = en(x), en(y)
            p, q = x["gun"][dp][konu], y["gun"][dq][konu]
            T = [(gun_kosusu(dun, kod, konu, d), gun_kosusu(S, kod, konu, d)) for d in dict.fromkeys((dp, dq))]
            belli = all(u and v for u, v in T)
            yeni = belli and all(an(v) > an(u) for u, v in T)
            f = round(pay(q) - pay(p), 3) if yeni and p[1] == q[1] and dp == dq else None
            out.append({"konu": konu, "ad": KONU[konu][1], "bolge": KONU[konu][2], "urun": kod, "aile": aile.KOKEN[kod][0], "gunler": [O[0], O[-1]], "dun": p, "bugun": q, "zirve_gunu": [dp, dq], "fark": f,
                        "yon": "koşu bilinmiyor" if not belli else "yeni koşu yok" if not yeni else "üye sayısı değişti" if p[1] != q[1] else "zirve günü değişti" if dp != dq else "arttı" if f >= FARK else "azaldı" if f <= -FARK else "benzer", "ayni_kosu": ayni,
                        "kosular": [gun_kosusu(dun, kod, konu, dp), gun_kosusu(S, kod, konu, dq)],
                        "ayni_gun": [{"gun": d, "dun": x["gun"][d][konu], "bugun": y["gun"][d][konu], "kosu": list(t)} for d, t in zip(dict.fromkeys((dp, dq)), T)]})
    return out, notlar


def oy_farki(x: dict, y: dict) -> list[str]:
    out = []
    for a in aile.AD:
        p, q = x.get(a), y.get(a)
        if p == q or p is None and q is None:
            continue
        k = aile.KISA[a]
        out.append(f"{k} verisi bugün yok; desteğini çekmiş sayılmadı." if q in (None, "eksik") and p == "destek" else f"{k} verisi bugün yok." if q in (None, "eksik") else
                   f"{k} dün yoktu, bugün oyu: {q}." if p in (None, "eksik") else f"{k} dün {p}, bugün {q}.")
    return out


def fark(dun: dict | None, S: dict) -> dict:
    """Dünkü satır yoksa karşılaştırma yapılmaz; daha eski rapor dün yerine geçmez."""
    if not dun or dun["gun"] != kaydir(S["gun"], -1):
        return {"var": False, "neden": f"{_tarih(kaydir(S['gun'], -1))} raporu yok; dünle karşılaştırma yapılamadı.", "olaylar": [], "inceleme": None, "kaynak": {}}
    if dun["sema"] != S["sema"]:
        return {"var": False, "neden": "Dünkü rapor başka sürümle yazılmış; karşılaştırma yapılamadı.", "olaylar": [], "inceleme": None, "kaynak": {}}
    X, Y, L = {o["id"]: o for o in dun["olaylar"]}, {o["id"]: o for o in S["olaylar"]}, []
    for i, y in Y.items():
        x = X.get(i)
        F, notlar = fiziksel(dun, S, y["start"], y["end"])
        k = (g(y["orta"]) - g(x["orta"])).days if x else None
        L.append({"id": i, "yeni": x is None, "kayma_gun": k, "yon": y["yon"] if x is None or x["eslesti"] else "belirsiz", "eslesti": y["eslesti"], "dun_eslesti": x and x["eslesti"], "puan": [x and x["puan"], y["puan"]], "ayni_tarih_puani": [x and x["ayni_tarih_puani"], y["ayni_tarih_puani"]], "oy": oy_farki(x["oy"], y["oy"]) if x else [], "fiziksel": F,
                  "notlar": notlar, "isaret": sorted(set(y["isaretler"]) - set(x["isaretler"])) if x else [], "giden_isaret": sorted(set(x["isaretler"]) - set(y["isaretler"])) if x else []})
    I = None
    if S["pencere"]:
        F, notlar = fiziksel(dun, S, *S["pencere"])
        I = {"pencere": S["pencere"], "dunku_pencere": dun["pencere"], "fiziksel": F, "notlar": notlar}
    a, b = dun["kaynaklar"], S["kaynaklar"]
    var = lambda s: s not in (None, "eksik")
    return {"var": True, "neden": "", "dun": dun["gun"], "olaylar": L, "kapanan": [i for i in X if i not in Y], "inceleme": I,
            "kaynak": {"eksilen": sorted(k for k in a if var(a[k]) and not var(b.get(k))), "gelen": sorted(k for k in b if var(b[k]) and not var(a.get(k)))}}


# --- rapor -------------------------------------------------------------------------------------------

KAPIDA = "Kapı geçişi, −8 °C ve yerde birikim ayrı göstergelerdir; kar hesabının ön şartı değildir."


def ana_soru(D: Defter, H: dict | None, OL: list[dict]) -> dict:
    """Üç alt soru: hangi düzen, hangi yol, kar için hesap ne arıyor."""
    kosul = (f"Kar hesabı aynı üyede, aynı noktada ve yağışın düştüğü saatte 850 hPa ≤ {_d(T850_SNOW)} °C ve ıslak termometre ≤ {_d(WETBULB_SNOW)} °C arar; sonucu modelin kendi karıyla ortalar. " + KAPIDA)
    if not H:
        return {"duzen": "İncelenecek dönem yok; düzen için söz söylenemiyor.", "yol": "Geçiş verisi bir döneme bağlanamadı.", "kosul": kosul}
    T = {k["id"]: k for k in D.L}
    I = [T[i] for L in H["olcekler"].values() for i in L if T[i]["konu"].startswith("isaret_") and not T[i]["eksik"]]
    O = [T[i] for i in H["olcekler"]["kıtasal"] if T[i]["konu"] in ("oluk", "blok") and T[i]["uye"]]
    parca = [f"{k['bulgu']} [{k['id']}]." for k in sorted(I, key=lambda k: -k["deger"])[:2]] or [f"35 günlük GEFS'te {H['ad']} dönemi için öne çıkan işaret yok."]
    for konu, ad in (("oluk", "Türkiye–Balkan oluğu"), ("blok", "Kuzeyde blokaj")):
        L = [k for k in O if k["konu"] == konu]
        if L:
            parca.append(f"{ad}, her modelin kendi en yüksek günü: " + "; ".join(f"{k['bulgu']} [{k['id']}]" for k in L) + ".")
    B, K, S = ({T[i]["urun"]: T[i] for i in H["olcekler"]["bölgesel"] if T[i]["konu"] == k and T[i]["uye"]} for k in ("balkan_kapi", "kirim_kapi", "bagli"))
    if not B and not K:
        yol = "Kapı geçişi verisi bu dönem için yok; yol söylenemiyor."
    else:
        U = [k for k in B if k in K]
        f = {k: pay(B[k]["uye"]) - pay(K[k]["uye"]) for k in U}
        y = {k: "Balkanlar" if v >= .05 else "Kırım" if v <= -.05 else None for k, v in f.items()}
        secim = ("İki kapıda da geçiş gösteren üye yok." if U and not any(B[k]["uye"][0] or K[k]["uye"][0] for k in U) else
                 f"Dönem günlerinde {'bütün modellerde' if len(U) > 1 else URUN[U[0]][2] + ' üyelerinde'} daha sık görülen kapı {y[U[0]]}." if U and len(set(y.values())) == 1 and y[U[0]] else
                 "Dönem günlerinde modeller tek bir kapıda buluşmuyor." if U else "İki kapı aynı modelde karşılaştırılamadı.")
        yol = (secim + " Balkan: " + ("; ".join(f"{x['bulgu']} [{x['id']}]" for x in B.values()) or "veri yok") + ". Kırım: " + ("; ".join(f"{x['bulgu']} [{x['id']}]" for x in K.values()) or "veri yok") + "." +
               (" Geçişi 6–48 saat içinde bu dönemde İstanbul'daki −8 °C'ye bağlanan üyeler: " + "; ".join(f"{x['bulgu']} [{x['id']}]" for x in S.values()) + "." if S else " Geçişin bu dönemdeki soğumaya bağlandığı gösterilemedi.") +
               " Bu bir zaman sırasıdır; hava kütlesinin rotası izlenmedi.")
    return {"duzen": " ".join(parca), "yol": yol, "kosul": kosul}


YERI = {aile.NCEP: "GEFS'te", aile.ECMWF: "ECMWF'de", aile.ECCC: "GEM'de"}
_uyeler = lambda X: ", ".join(f"{URUN[u][2]} {a}/{b}" for u, (a, b) in X.items())
_gos = lambda H, k: next(z for z in H["gostergeler"] if z["k"] == k)


def _hal(z: dict) -> str:
    """Göstergenin tek cümlelik durumu; "yalnız" sözü ancak öteki aileler dönemi bütünüyle ölçüp hiç göstermiyorsa kullanılır."""
    A = z["aileler"]
    L = {h: [a for a in A if A[a]["hal"] == h] for h in ("geçiyor", "zayıf", "görmüyor", "yarım ölçüldü")}
    y = lambda X: _say([YERI[a] for a in X]) if X else ""
    ek = (f"; {y(L['görmüyor'])} hiçbir üye göstermiyor" if L["görmüyor"] else "") + (f"; {y(L['yarım ölçüldü'])} dönemin yalnız bir bölümü ölçüldü" if L["yarım ölçüldü"] else "")
    return {"aynı gün": f"{y(L['geçiyor'])} aynı günde belirgin" + (f"; {y(L['zayıf'])} daha zayıf" if L["zayıf"] else "") + ek, "ayrı gün": f"{y(L['geçiyor'])} belirgin ama farklı günlerde" + (f"; {y(L['zayıf'])} daha zayıf" if L["zayıf"] else "") + ek,
            "eşik": f"{y(L['geçiyor'])} belirgin, {y(L['zayıf'])} daha zayıf" + ek, "tek aile": f"yalnız {y(L['geçiyor'])} görünüyor" + ek, "tek veri": f"{y(L['geçiyor'])} belirgin; bütün dönemi ölçen başka aile yok",
            "zayıf": "hiçbir ailede belirgin değil; gösteren üye var", "yok": "hiçbir üye göstermiyor" + (f"; {y(L['yarım ölçüldü'])} dönemin yalnız bir bölümü ölçüldü" if L["yarım ölçüldü"] else ""), "belirsiz": "belirsiz"}[z["hal"]]


def _kar_sozu(H: dict) -> str:
    z, s = _gos(H, "kar"), H["sonuc"]["kar"]
    if s["hal"] == "belirsiz":
        return s["neden"].split(";")[0] + "; kar sonucu belirsiz."
    if z["hal"] == "yok":
        return "yerel kar için hiçbir üye 1 cm göstermiyor."
    return f"yerel kar için en güçlü gün {_tarih(z['ayni_gun']['gun'])}, {_uyeler(z['ayni_gun']['uye'])} üye."


def pencere_sayimi(G: dict, w: dict) -> dict:
    """Mevcut karar bölümünün verdiği dönem toplamını üye kimliklerinden yeniden sayar. Tutmuyorsa ya da sayılamıyorsa toplam raporda kullanılmaz."""
    M = {k: donem(G, k, "kar", w["start"], w["end"]) for k in w["modeller"]}
    r = {"verilen": w["uye"], "modeller": M, "formul": "her modelde, dönemin en az bir gününde dört noktadan birinde ≥ 1 cm kar gösteren üye bir kez sayılır; modellerin sayıları toplanır. Olasılık ya da bağımsız oy sayısı değildir.",
         "gunluk_zirve": {k: max((x["kar"] for d, x in G["urunler"].get(k, {}).get("gun", {}).items() if w["start"] <= d <= w["end"] and x.get("kar")), key=pay, default=None) for k in w["modeller"]}}
    if not M or not w["uye"] or any(x["gosteren"] is None for x in M.values()):
        neden = next((f"{URUN[k][2]}: {x['neden']}" for k, x in M.items() if x["gosteren"] is None), "dönem toplamı verilmedi")
        return r | {"sayilan": None, "dogrulandi": False, "neden": f"Dönem toplamı doğrulanamadı ({neden}); kullanılmadı."}
    t = [sum(x["gosteren"] for x in M.values()), sum(x["uye"] for x in M.values())]
    ok = t == list(w["uye"])
    return r | {"sayilan": t, "bilinmiyor": sum(x["bilinmiyor"] for x in M.values()), "dogrulandi": ok, "neden": "" if ok else f"Verilen toplam {w['uye'][0]}/{w['uye'][1]}, üyelerden sayılan {t[0]}/{t[1]}; toplam kullanılmadı."}


def ozet(G: dict, K: Kaynaklar, OL: list[dict], I: dict | None) -> list[str]:
    """En çok üç kısa cümle: ne bekleniyor, ne zaman, asıl belirsizlik. Atmosfer düzenine destek ile yerel kar aynı cümlede birleştirilmez."""
    if not K.kullanilir("gefs35") or not G.get("hareket"):
        ilk = "35 günlük izleme verisi alınamadı; uzakta aday olup olmadığı söylenemiyor."
    elif not OL:
        ilk = "Önümüzdeki 35 günde izlemeye alınmış aktif aday yok."
    else:
        o = OL[0]
        kim = f"atmosfer düzenini {_say([aile.KISA[a] for a in o['destek']])} destekliyor" if o["destek"] else "atmosfer düzenini destekleyen güncel aile yok"
        return [f"{o['ad']} için hava hareketi izleniyor; {kim}" + (f", {_say([aile.KISA[a] for a in o['karsi']])} karşı" if o["karsi"] else "") + ("; sistemin yönü belirsiz" if o["yon"] == "belirsiz" else "; sinyal zayıflıyor" if o["yon"] == "zayıflıyor" else "") +
                (f"; {len(OL)} takip kaydı var." if len(OL) > 1 else "."), buyuk(_kar_sozu(o)), _belirsizlik(o)]
    if not I:
        return [ilk, "Yakın dönem için de öne çıkan bir tarih seçilemedi."]
    s = I["sayim"]
    if s["dogrulandi"] and I["sonuc"]["kar"]["hal"] != "belirsiz":
        a, n, b = *s["sayilan"], s["bilinmiyor"]
        return [ilk, f"En yakın incelenen dönem {I['ad']}; en az bir gününde kar gösteren üye {a}/{n}" + (f" ({a} gösteriyor, {n - a - b} göstermiyor, {b} bilinmiyor)" if b else "") + ": " + ", ".join(f"{URUN[k][2]} {x['gosteren']}/{x['uye']}" for k, x in s["modeller"].items()) + ".", _belirsizlik(I)]
    return [ilk, f"En yakın incelenen dönem {I['ad']}; {_kar_sozu(I)}", _belirsizlik(I)]


def _belirsizlik(H: dict) -> str:
    Z = {z["k"]: z for z in H["gostergeler"]}
    if H["sonuc"]["kar"]["hal"] == "belirsiz":
        return "Temel belirsizlik: İstanbul verisi eksik."
    ad = {"kar": "yerel kar", "yagis": "yağış", "gecis": "soğuk geçiş", "soguma": "İstanbul'da −8 °C", "birikme": "yerde birikim"}
    for k in ad:
        if Z[k]["hal"] in ("tek aile", "eşik", "ayrı gün", "tek veri"):
            return f"Temel belirsizlik: {ad[k]} {_hal(Z[k])}."
    zayif = [k for k in ad if Z[k]["hal"] in ("zayıf", "yok")]
    if zayif:
        return f"Temel belirsizlik: {ad[zayif[0]]} hiçbir ailede belirgin değil."
    return "Temel belirsizlik: tarih ve yağış miktarı."


def analiz(G: dict, dun: dict | None = None, gecmis_gun: int = 0) -> dict:
    """G: `gunluk35.girdi`; dun: önceki günün satırı."""
    D = Defter(G)
    K = D.K
    gec = lambda kod: K.bak(kod)["erisim"] == "kesimden sonra"
    OL = [] if gec("gefs35") else olaylar(D)                      # kesimden sonra yayımlanan koşudan ne aday ne dönem okunur
    w = G.get("pencere")
    if w and any(gec(k) for k in w.get("modeller") or []):
        w = None
    I = incele(D, w["start"], w["end"]) | {"secim": "Olay değildir. 15 günlük tahminde en çok üyenin kar gösterdiği dönem; mevcut karar bölümünden okundu.", "uye": w.get("uye"), "modeller": w.get("modeller") or [], "sayim": pencere_sayimi(G, {"uye": None, "modeller": []} | w)} if w and not OL else None
    celiski(D.L)
    H = OL[0] if OL else I
    KL = [r | kaynak_hali(r, G) for r in G["kaynaklar"]]
    uygunsuz = [r["ad"] for r in KL if r["erisim"] in ("kanıtlanamıyor", "kesimden sonra")]
    tam = not G["eksik_rapor"] and all(K.kullanilir(k) for k in ANA) and bool(G["urunler"].get("gefs16", {}).get("gun"))
    A = {"sema": SEMA, "gun": G["bugun"], "kesim": G["kesim"], "uretim": G["uretim"], "sabah_saati": G["sabah_saati"], "yer": IST, "ufuk": [kaydir(G["bugun"], 1), kaydir(G["bugun"], UFUK)],
         "tam": tam, "yeniden_kurulan": G.get("yeniden_kurulan"), "deneysel": True, "bildirim_uretir": False,
         "aktif_aday": len(OL) if K.kullanilir("gefs35") and G.get("hareket") else None, "ozet": ozet(G, K, OL, I), "ana_soru": ana_soru(D, H, OL), "olaylar": OL, "kayit_iliskileri": iliskiler(OL), "inceleme": I,
         "olcutler": {k: dict(zip(("nokta", "saat", "degisken", "olcut"), v)) for k, v in OLCUT.items()},
         "olasilik": {"deger": None, "gerekce": f"Bu raporun dönemleri için doğrulanmış geçmiş yok ({'sonradan kurulan' if G.get('yeniden_kurulan') else 'canlı deneysel'} kayıt: {gecmis_gun} gün). Üye sayısı gerçekleşme yüzdesi değildir."},
         "takvim": takvim(D, OL), "kanitlar": D.L, "kaynaklar": KL,
         "gecmis_sinavi": {"uygun": not uygunsuz and not G.get("yeniden_kurulan"), "disarida": uygunsuz,
                           "neden": "Rapor sonradan kuruldu." if G.get("yeniden_kurulan") else "Bu girdilerin kesim anında elde olduğu kanıtlanamıyor ya da sonradan yayımlandılar." if uygunsuz else ""},
         "eksikler": [{"kaynak": r["ad"], "neden": r["erisim_not"]} for r in KL if r["erisim"] in ("yok", "kesimden sonra")] +
                     [{"kaynak": r["ad"], "neden": f"{r['durum']}: {r['not']}"} for r in KL if r["durum"] in ("eski", "yedek", "kısmi") and r["erisim"] not in ("yok", "kesimden sonra")]}
    from . import gelisim                                     # bu modülü okur; karara ve özete geri dönmez
    A["gelisim"] = gelisim.analiz(G, D, OL, I, A["ozet"])
    A["satir"] = satir(G, A)
    from . import revizyon35
    S = A["satir"] | {"revizyon35": revizyon35.sakla(G)}       # yalnız karşılaştırma için; raporun satırı büyümez
    A["fark"] = fark(dun, S)
    if A["gelisim"]:
        A["gelisim"]["revizyon35"] = revizyon35.hesap(dun, S, A["gelisim"])
        from . import sentez35
        A["gelisim"]["sentez35"] = Z = sentez35.analiz(G, A)
        A["gelisim"]["ozet"] = sentez35.ozet(A["gelisim"], Z)
    return A


# --- telefon metni -----------------------------------------------------------------------------------

def _geciste(H: dict) -> list[str]:
    """Dönem içindeki geçiş, öncü günler ve aynı üyede bu döneme bağlanan geçişler üç ayrı satırdır."""
    X = H["gecis"]
    if not X:
        return []
    out, ON = [], sorted({d for r in X.values() for d in r["oncu_gun"]})
    if ON:
        out.append("   Öncü günler, dönemin geçişi sayılmaz: " + "; ".join(f"{_tarih(d)} {_uyeler({k: r['oncu_gun'][d] for k, r in X.items() if d in r['oncu_gun']})}" for d in ON) + ".")
    for k, r in X.items():
        if r.get("toplam") is None:
            out.append(f"   {URUN[k][2]}: geçiş bu döneme bağlanamadı; {r['neden']}.")
            continue
        hedef = {}
        for d, h in r["hedef"].items():
            for t, n in h.items():
                hedef.setdefault(d, []).append(f"{_tarih(t)} {n}")
        out.append(f"   {URUN[k][2]}: {r['toplam']}/{r['uye']} üyede geçişten 6–48 saat sonra bu dönemde İstanbul'da −8 °C var (öncü günlerden {r['oncu']}, dönem içinden {r['icinde']}; bir üye ikisinde de olabilir)" +
                   (f"; {r['bilinmiyor']} üye bilinmiyor" if r["bilinmiyor"] else "") + f". Ölçülen geçiş günü {r['gun']}/{r['gunler']}." +
                   (" Öncü geçişten bağlanan günler: " + "; ".join(f"{_tarih(d)} → {', '.join(hedef[d])} üye" for d in sorted(hedef) if d < H["start"]) + "." if any(d < H["start"] for d in hedef) else ""))
    return out


def _gosterge(H: dict) -> list[str]:
    out = []
    for i, z in enumerate(H["gostergeler"], 1):
        out.append(f"{i}. {z['ad']}: {_hal(z)}." + (f" Neden: {z['neden']}." if z["hal"] == "belirsiz" else ""))
        t = z["ayni_gun"]
        if t:
            out.append(f"   Aynı gün, {_tarih(t['gun'])}: {_uyeler(t['uye'])}.")
        P = [f"{URUN[x['urun']][2]} {x['uye'][0]}/{x['uye'][1]}, {_tarih(x['gun'])}" + (f" ({x['gunler']} günün {x['olculen_gun']} günü ölçüldü)" if x["olculen_gun"] < x["gunler"] else "") + f" [{x['kanit']}]" for r in z["aileler"].values() for x in r["urun"]]
        if P:
            out.append("   Her modelin kendi en yüksek günü: " + "; ".join(P) + ".")
        G = [aile.KISA[a] + (f" ({_tarih(r['gun'])}, %{100 * r['pay']:.0f})") for a, r in z["aileler"].items() if r["hal"] == "geçiyor"]
        if t:
            out.append(f"   Günlük %{100 * GORUNUR:.0f} ölçütünü geçen aile: {', '.join(G) or 'yok'}.")
        if z["k"] == "gecis":
            out += _geciste(H)
    out.append("Birlikte gerçekleşme hesaplanamadı. " + H["sonuc"]["birlikte"]["neden"])
    return out


def _uye_hesabi(H: dict) -> list[str]:
    """Model başına: günlük en yüksek ile dönemde en az bir gün gösteren üye ayrı sayılardır."""
    out = ["ÜYE HESABI · yerel kar, " + H["ad"], "Bir üye dönemde kaç gün gösterirse göstersin bir kez sayılır. Sayılar gerçekleşme yüzdesi ya da bağımsız oy değildir; ECMWF IFS ile AIFS aynı ailedir."]
    for r in _gos(H, "kar")["aileler"].values():
        for x in r["urun"]:
            d = x["donem"]
            out.append(f"• {URUN[x['urun']][2]}: bir günde en çok {x['uye'][0]}/{x['uye'][1]} ({_tarih(x['gun'])}); " + (f"dönemde en az bir gün hesaplanamadı, {d['neden']}." if d["gosteren"] is None else
                       f"en az bir gün {d['gosteren']}/{d['uye']}, hiçbir gün {d['gostermeyen']}, bilinmiyor {d['bilinmiyor']}." + (" " + ", ".join(f"{_tarih(q)} {n} saatle hesaplandı" for q, n in d["kismi_gun"].items()) + "; o gün göstermeyen üye için sonuç söylenmedi." if d["kismi_gun"] else "") +
                       (f" Ölçülen gün {d['gun']}/{d['gunler']}." if d["gun"] < d["gunler"] else "")))
    if s := H.get("sayim"):
        if s["dogrulandi"]:
            z = sum(v[0] for v in s["gunluk_zirve"].values() if v)
            out.append(f"Toplam {s['sayilan'][0]}/{s['sayilan'][1]}: {' + '.join(str(x['gosteren']) for x in s['modeller'].values())}." +
                       (f" Hiçbir gün göstermeyen {s['sayilan'][1] - s['sayilan'][0] - s['bilinmiyor']}, bilinmeyen {s['bilinmiyor']}." if s["bilinmiyor"] else "") + f" Günlük en yüksek değerlerin toplamı {z}; bu ayrı bir ölçüdür, çünkü aynı üye her gün göstermez.")
        else:
            out.append(s["neden"])
    return out


def _eslesme(H: dict) -> list[str]:
    e, L = H["eslesme"], []
    s, t = e["son_eslesen"], e["ayni_tarihler"]
    if e["eslesmeyen_kosu"]:
        ay = "değişmedi" if s["puan"] == t["puan"] else f"{s['puan']} → {t['puan']}, {'arttı' if t['puan'] > s['puan'] else 'azaldı'}"
        L.append(f"Bu koşuda ayrı eşleşme yok. Aynı tarihlerdeki puan {ay}; son eşleşme {_tarih(s['kosu'])} koşusu. Sistemin yönü belirsiz.")
        for w in e["yakin"] or []:
            if abs(w["gun_farki"]) <= 5:
                L.append(f"   Yakındaki pencere: {_tarih(w['orta'])} ortalı, puan {w['puan']}, {abs(w['gun_farki'])} gün uzakta, desen benzerliği {eksi(format(w['desen'], '.2f'))}; " +
                         ("ölçüleri tutuyor" if w["uyar"] else "ölçüleri tutmuyor") + (f", {w['kayit']} numaralı kayda yazıldı." if w.get("kayit") else "."))
    else:
        P = [x for x in H["iz"][-2:]]
        L.append(f"Son koşuda eşleşti ({e['sahip']}); " + (f"orta gün {_tarih(P[0][2])} → {_tarih(P[1][2])}, puan {P[0][1]} → {P[1][1]}." if len(P) > 1 else f"ilk kaydı, puan {s['puan']}.") + (f" Yön: {H['yon']}." if len(P) > 1 else ""))
    return L


_ok = lambda x: f"{x['dun'][0]}/{x['dun'][1]}"


def _kayan(x: dict) -> str:
    """Zirvesi başka güne geçen gösterge: tarih kayması ve her iki günün kendi değişimi. İki zirvenin farkı yazılmaz."""
    a, b = x["zirve_gunu"]
    k = (g(b) - g(a)).days
    return f"{KISA_KONU[x['konu']]} en yüksek günü {_tarih(a)} → {_tarih(b)}, {abs(k)} gün {'ileri' if k > 0 else 'geri'} (aynı günler: " + ", ".join(f"{_tarih(d['gun'])} {_ok(d)} → {d['bugun'][0]}/{d['bugun'][1]}" for d in x["ayni_gun"]) + ")"


def _fark(F: dict, ad: str) -> list[str]:
    out = []
    for kod in dict.fromkeys(x["urun"] for x in F["fiziksel"]):
        X = [x for x in F["fiziksel"] if x["urun"] == kod]
        oynadi = lambda x: any(abs(pay(d["bugun"]) - pay(d["dun"])) >= FARK for d in x["ayni_gun"])
        deg = [x for x in X if x["yon"] in ("arttı", "azaldı") or x["yon"] == "zirve günü değişti" and oynadi(x)]
        yok = {y: [KISA_KONU[x["konu"]] for x in X if x["yon"] == y] for y in ("koşu bilinmiyor", "yeni koşu yok", "üye sayısı değişti")}
        a, b = min(x["gunler"][0] for x in X), max(x["gunler"][1] for x in X)
        P = [f"{KISA_KONU[x['konu']]} {_ok(x)} ({_tarih(x['zirve_gunu'][0])}) → {x['bugun'][0]}/{x['bugun'][1]} ({_tarih(x['zirve_gunu'][1])})" if x["yon"] != "zirve günü değişti" else _kayan(x) for x in deg]
        P += [f"yeni koşu yok, yön söylenmedi ({', '.join(yok['yeni koşu yok'])})"] if yok["yeni koşu yok"] and not X[0]["ayni_kosu"] else []
        P += [f"günün koşusu bilinmiyor, yön söylenmedi ({', '.join(yok['koşu bilinmiyor'])})"] if yok["koşu bilinmiyor"] else []
        P += [f"üye sayısı değişti, yön söylenmedi ({', '.join(yok['üye sayısı değişti'])})"] if yok["üye sayısı değişti"] else []
        P += ["öteki göstergeler dünle benzer" if P else "üye payları dünle benzer"] if any(x["yon"] == "benzer" or x["yon"] == "zirve günü değişti" and x not in deg for x in X) else []
        out.append(f"{ad}, {URUN[kod][2]}, {_aralik(a, b)}: " + "; ".join([*P, *(["dünkü koşunun aynısı, yeni bilgi değil"] if X[0]["ayni_kosu"] else [])]) + ".")
    if not F["fiziksel"]:
        out.append(f"{ad}: iki günde de verisi olan model yok; fiziksel fark söylenemiyor.")
    return out + ["  " + n for n in F["notlar"]]


def _kaynak(r: dict, A: dict) -> list[str]:
    z = lambda s: "bilinmiyor" if not s else f"{an(s):%d.%m %H.%M}" if "T" in s else f"{g(s):%d.%m}" + ("" if s[:4] in (A["gun"][:4], A["ufuk"][1][:4]) else "." + s[:4])
    d, k = r["dosya"], r["kosu"]
    L = [f"• {r['ad']}. Dosya: " + (f"{z(d['indirme'])}, {d['nasil']}" if d["indirme"] else d["nasil"]) + f". Yayın: {z(r['yayin'])}" + ("" if r["erisim"] == "kanıtlı" else f" ({r['erisim_not']})" if r["yayin"] else "") +
         ". Koşu: " + (f"{z(k['baslangic'])}, doğrulandı" if k["dogrulandi"] else k["not"]) + f". Karar: {r['karar']['hal']}" + (f" ({r['karar']['neden']})" if r["karar"]["hal"] != "yalnız bağlam" or k["dogrulandi"] is False else "") +
         f". Geçerli {z(r['gecerli'][0])} – {z(r['gecerli'][1])}."]
    if r["durum"] in ("eski", "yedek", "kısmi"):
        L[0] += f" Durum: {r['durum']}."
    if r["koken"] and len(r["koken"]) > 1:
        L.append("   Parçalar: " + "; ".join(f"{z(p['ilk'])} – {z(p['son'])} arası {z(p['kosu'])} koşusu" for p in r["koken"]) + ".")
    elif r["koken_not"]:
        L.append("   " + r["koken_not"])
    for k in sorted(set((r.get("gecis_kosusu") or {}).values())):
        L.append(f"   Soğuk geçiş ve kapı sayıları {', '.join(_tarih(d) for d, x in r['gecis_kosusu'].items() if x == k)} için {z(k)} koşusundan; geçiş ile sonraki 48 saat aynı koşuda kalsın diye.")
    return L


def metin(A: dict) -> str:
    """Telefonda okunacak Türkçe metin. Bütün sayılar analizden gelir; köşeli parantez JSON'daki `kanitlar` numarasıdır."""
    from . import gelisim, sentez35
    T, Y = {k["id"]: k for k in A["kanitlar"]}, A.get("gelisim")          # gelisim: 7B.1'den önce yazılmış raporda yoktur, metni değişmez
    ist = an(A["uretim"])
    L = [f"İSTANBUL 35 GÜN · {_tarih(A['gun'])} {A['gun'][:4]}", f"Deneme raporu. Hazırlanma {ist:%H.%M} (İstanbul), veri kesimi {an(A['kesim']):%d.%m.%Y %H.%M} UTC."]
    if A["yeniden_kurulan"]:
        L.append("YENİDEN KURULDU: " + A["yeniden_kurulan"])
    if not A["tam"]:
        L.append("EKSİK RAPOR: ana kaynakların bir bölümü yok. Eksiklik sakin hava demek değildir.")
    yeni = Y and "ayrinti" in Y                                 # 7B.1 raporunda özet ayrı bölümdü; kayıtlı raporun metni değişmez
    L += ["", "KISA ÖZET", *(Y["ozet"] if yeni else A["ozet"]), *(["", "İSTANBUL'DA NASIL SONUÇLANABİLİR?", *Y["ozet"]] if Y and not yeni else []), *(sentez35.metin(Y) if Y else []), "", "ANA SORU", "Hangi düzen? " + A["ana_soru"]["duzen"], "Hangi yoldan? " + A["ana_soru"]["yol"], "Kar için ne aranıyor? " + A["ana_soru"]["kosul"]]
    if len(A["olaylar"]) > 1:
        L += ["", "TAKİP KAYITLARI", f"{len(A['olaylar'])} takip kaydı var; kaç ayrı sistem oldukları bilinmiyor. Tarih örtüşmesi tek başına birleştirme gerekçesi sayılmadı."]
        L += [f"• {x['kayit'][0]} ile {x['kayit'][1]}: {x['ortak_gun']} gün örtüşüyor, desen benzerliği {eksi(format(x['desen'], '.2f'))} (aynı sayılmak için en az {eksi(format(aile.BENZER, '.1f'))}). {buyuk('; '.join(x['neden']))}." for x in A["kayit_iliskileri"]]
    for sira, H in enumerate(A["olaylar"] or ([A["inceleme"]] if A["inceleme"] else [])):
        L.append("")
        if "id" in H:
            t = H["takvim"]
            gy = lambda s, y: _tarih(s) if s else y
            L += [f"KAYIT {H['id']} · {H['ad']}", f"Kalan süre: {H['kalan']['metin']} (orta gün {_tarih(H['kalan']['orta'])}: {H['kalan']['orta_gun']} gün)." + (" Sessiz izleme: 20 günden uzak." if H["sessiz"] else ""),
                  "Atmosfer düzeni: " + "; ".join(f"{aile.KISA[a]} {r['oy']}" + (f" ({r['neden']})" if r["neden"] else "") for a, r in H["aileler"].items()) + ". Kar oyu değildir.",
                  "Takip: " + _eslesme(H)[0], *_eslesme(H)[1:],
                  f"İlk sinyal {_tarih(t['ilk_sinyal_kosu'])} koşusu. İki aile desteği: {gy(t['iki_aile'], 'henüz yok')}. Bildirim: {gy(t['bildirim'], 'verilmedi')}{' (sınavda; gönderilmedi)' if t['bildirim'] and A['yeniden_kurulan'] else ''}."]
            if t["bildirim"]:
                L += ["Haber kararının dayanağı (mevcut kural, raporda değiştirilmedi):", *("   " + x for x in H["gerekce"])]
            else:
                L.append(f"Haber yok: {H['bildirim_karari']['neden'] or 'koşullar tamam, bu rapor haber üretmez'}. {H['gerekce'][1]}" + (" Eşleşme kaybı zayıflama sayılmadı; kayıt sessizce izleniyor." if H["eslesme"]["eslesmeyen_kosu"] else ""))
        else:
            L += [f"İNCELENEN DÖNEM · {H['ad']}", H["secim"], f"Kalan süre: {H['kalan']['metin']}."]
        L += [f"Yerel kar: {_hal(_gos(H, 'kar'))}. {H['sonuc']['kar']['neden']}".strip(), f"Yerde birikim: {_hal(_gos(H, 'birikme')) if H['sonuc']['birikme']['hal'] != 'belirsiz' else 'belirsiz'}. {H['sonuc']['birikme']['neden']}".strip()]
        if sira:
            L.append("Öteki göstergeler: " + "; ".join(f"{KISA_KONU[z['k']]}, {_hal(z)}" for z in H["gostergeler"] if z["k"] not in ("kar", "birikme")) + ". Sayıları JSON dosyasında.")
    H = (A["olaylar"] or [A["inceleme"]])[0]
    if H:
        L += ["", f"AYRI GÖSTERGELER · {H['ad']}", KAPIDA, *_gosterge(H), "", *_uye_hesabi(H)]
        L += ["", "ÖLÇÜTLER"] + [f"• {buyuk(KISA_KONU[k])}: {v['olcut']}. {v['degisken']}. {buyuk(v['nokta'])}; {v['saat']}." for k, v in A["olcutler"].items()] + ["Günler İstanbul günüdür. Yağış 6 saatlik toplamdan saatlere eşit bölünür, sıcaklık 6 ya da 12 saatlik anlardan ara değerdir."]
        L += ["", "DÖRT ÖLÇEK"]
        zincirde = {x["kanit"] for z in H["gostergeler"] for r in z["aileler"].values() for x in r["urun"]}
        for o, ids in H["olcekler"].items():
            L.append(o.replace("i", "İ").replace("ı", "I").upper())
            KN: dict[str, list] = {}
            for i in ids:
                KN.setdefault(T[i]["konu"] if T[i]["konu"] in KONU or T[i]["konu"] == "bagli" else i, []).append(T[i])
            for konu, X in KN.items():
                P = [f"{k['bulgu']} [{k['id']}, {k['rol']}]" + (f"; dosyası alındı ama güncel destek sayılmadı: {k['eski_not']}" if k["eski_not"] else "") + (f"; karşı bulgu {', '.join(k['celisen'])}" if k["celisen"] else "")
                     for k in X if not k["eksik"] and k["id"] not in zincirde]
                if P:
                    L.append("• " + (X[0]["ad"] + ": " if konu in KONU or konu == "bagli" else "") + "; ".join(P))
            yok: dict[tuple, list] = {}
            for k in (T[i] for i in ids if T[i]["eksik"]):
                yok.setdefault((URUN[k["urun"]][2] if k["urun"] in URUN else "", k["eksik"]), []).append(kucuk(k["ad"]) if k["urun"] in URUN else k["ad"])
            grup: dict[tuple, list] = {}
            for (u, neden), X in yok.items():
                grup.setdefault((neden, tuple(X)), []).append(u)
            for (neden, X), U in grup.items():
                L.append(f"• Çıkarılamayan{', ' + _say(U) if U[0] else ''}: {', '.join(X)}. Neden: {neden}.")
        L.append("12/30: geçerli 30 üyeden 12'si, parantezdeki günde. “Karar” yazan bulgu mevcut hesapta kullanılıyor; “bağlam” yazan yalnız açıklama. Endeksten İstanbul yağışı çıkarılmadı.")
    if Y:
        L += ["", *gelisim.teknik(Y)]
    L += ["", "GÜNLER"]
    for x in A["takvim"]:
        ad = "Bugün" if x["k"] == "bugün" else f"{x['k']}. gün" if x["gun"] == 1 else f"{x['k']}. günler"
        L.append(f"{ad} · {_aralik(x['ilk'], x['son'])}: " + _gun(x) + (gelisim.bugun_sozu(Y) if Y and x["k"] == "bugün" else ""))
    if Y and "revizyon35" in Y:
        from . import revizyon35
        L += revizyon35.metin(Y["revizyon35"])
    L += ["", "DÜNDEN FARK"]
    F = A["fark"]
    if F["var"]:
        if Y and Y.get("revizyon35", {}).get("pencereler"):
            L.append("Aşağıdaki zirveler farklı günlere denk gelebilir. Bunlar aynı günün değişimini veya sistemin yönünü göstermez.")
        L.append("Aynı geçerli günler, aynı bölge ve aynı model; dönem içindeki en yüksek günlük üye sayısı, parantezde günü, dün → bugün. Payı 10 puandan az değişen gösterge yazılmadı.")
    if not F["var"]:
        L.append(F["neden"])
    else:
        for o in F["olaylar"]:
            ad = f"Kayıt {o['id']}"
            if o["yeni"]:
                L.append(f"{ad}: dünkü raporda yoktu.")
            elif not o["eslesti"]:
                L.append(f"{ad}: bu koşuda ayrı eşleşme yok; aynı tarihlerdeki puan {o['ayni_tarih_puani'][0]} → {o['ayni_tarih_puani'][1]}. Yönü belirsiz.")
            else:
                L.append(f"{ad}: " + ("tarih aynı" if not o["kayma_gun"] else f"{abs(o['kayma_gun'])} gün {'ileri' if o['kayma_gun'] > 0 else 'geri'} kaydı") + f"; puan {o['puan'][0]} → {o['puan'][1]}; yön: {o['yon']}" + ("" if o.get("dun_eslesti") in (None, True) else ", dün bu kayıt eşleşmemişti") + ".")
            if not o["yeni"]:
                L += ["  " + n for n in o["oy"]]
            L += _fark(o, ad)
        L += [f"Kayıt {i} artık açık değil." for i in F["kapanan"]]
        if F["inceleme"]:
            L += _fark(F["inceleme"], "İncelenen dönem")
        if not F["olaylar"] and not F["inceleme"] and not F["kapanan"]:
            L.append("İki günde de karşılaştırılacak dönem yok.")
        if F["kaynak"]["eksilen"]:
            L.append("Bugün gelmeyen kaynak: " + ", ".join(F["kaynak"]["eksilen"]) + ". Bu bir zayıflama değildir.")
        if F["kaynak"]["gelen"]:
            L.append("Dün yoktu, bugün geldi: " + ", ".join(F["kaynak"]["gelen"]) + ".")
    L += ["", "GERÇEKLEŞME YÜZDESİ", "Boş. " + A["olasilik"]["gerekce"], "", "VERİ", "Dosyanın alınması, koşunun doğrulanması ve karara uygunluk ayrı bilgilerdir. Saatler UTC."]
    kullanilan, baglam = {k["kaynak"] for k in A["kanitlar"] if not k["eksik"]}, []
    for r in sorted(A["kaynaklar"], key=lambda r: (r["baslangic"] is None, r["ad"])):
        if r["erisim"] == "kesimden sonra" or r["ad"] in kullanilan and (r["karar"]["hal"] != "yalnız bağlam" or r["kosu"]["dogrulandi"] is False):
            L += _kaynak(r, A)
        elif r["ad"] in kullanilan:
            baglam.append(r["ad"])
    if baglam:
        L.append("• Yalnız bağlam için okunanlar: " + ", ".join(baglam) + ". Karar hesabına girmezler; zamanları JSON dosyasında.")
    L.append("Kullanılmayan kaynakların zamanları JSON dosyasında.")
    if A["eksikler"]:
        L += ["Eksik ya da sorunlu:", *(f"• {e['kaynak']}: {e['neden']}" for e in A["eksikler"])]
    if not A["gecmis_sinavi"]["uygun"]:
        L.append("Doğrulanmış geçmiş sınavına girmez. " + A["gecmis_sinavi"]["neden"] + (" Zamanı kanıtlanamayan ya da geç gelen: " + ", ".join(A["gecmis_sinavi"]["disarida"]) + "." if A["gecmis_sinavi"]["disarida"] else ""))
    return "\n".join(L) + "\n"


def _gun(x: dict) -> str:
    M = x["modeller"]
    if not M:
        s = "günlük model verisi yok."
    else:
        T = [t for m in M.values() if m["t850"] for t in m["t850"]]
        def say(k):
            X = {u: m[k] for u, m in M.items() if m[k]}
            n = sum(v[1] for v in X.values())
            return "" if not X else f"0/{n} üye" if not any(v[0] for v in X.values()) else f"{n}/{n} üye" if all(v[0] == v[1] for v in X.values()) else ", ".join(f"{URUN[u][2]} {a}/{b}" for u, (a, b) in X.items())

        a, b = (der(min(T)), der(max(T))) if T else ("", "")
        s = (f"850 hPa {a} °C" if a == b else f"850 hPa {a} ile {b} °C arası") if T else "850 hPa verisi yok"
        if x["gun"] == 1:
            s += f"; yağış {say('yagis') or 'verisi yok'}; kar {say('kar') or 'verisi yok'}."
        else:
            s += f"; {x['gun']} günün {x['veri_gun']} tanesinde günlük veri var; bir günde kar gösteren üye en çok {say('kar') or 'veri yok'}."
    for w in x.get("ec46", []):
        s += f" EC46 haftası {_aralik(w['start'], w['end'])} ({w['ortak_gun']} gün ortak)" + (f": sıcaklık farkı {eksi(format(w['t_anom'], '+.1f'))} °C." if w.get("t_anom") is not None else ".")
    for w in x.get("hareket", []):
        s += f" Hareket puanı {_aralik(w['start'], w['end'])}: {w['puan']}/16 ({w['ortak_gun']} gün ortak)."
    if x["olaylar"]:
        s += " Kayıt " + ", ".join(map(str, x["olaylar"])) + "."
    return s
