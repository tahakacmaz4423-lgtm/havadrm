"""Hangi veri kimden geliyor? Aynı model ailesinden çıkan bilgiler tek görüş sayılır.

Aile, birbirinden bağımsız hata yapabilecek en küçük birimdir. Aynı koşudan türetilen her gösterge (blokaj, jet, soğuk geçişi, AO/NAO tahmini)
o koşunun görüşüdür; ikinci kanıt değildir. Aynı modelin sonraki koşusu bağımsız görüş değil sürekliliktir.

ECMWF ailesi: EC46, IFS'nin uzatılmış koşusudur (aynı model). AIFS ayrı bir yapay zekâ modelidir ama IFS çözümlemesinden başlar ve ECMWF'nin
yeniden analiziyle eğitilmiştir; başlangıç hatasını IFS ile paylaşır. Bu yüzden üçü birlikte tek oy verir.
NCEP (GEFS, GFS), ECMWF ve Kanada (GEM) ayrı veri çözümlemesi, ayrı model ve ayrı üye üretimi kullanır. Gözlemleri ortaktır: tam bağımsız değil,
"yeterince bağımsız" sayılırlar.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import numpy as np

from . import hareket

NCEP, ECMWF, ECCC, GOZLEM = "NCEP", "ECMWF", "ECCC", "gözlem"
AD = {NCEP: "Amerikan modeli (GEFS)", ECMWF: "Avrupa modeli (ECMWF)", ECCC: "Kanada modeli (GEM)"}
KISA = {NCEP: "GEFS", ECMWF: "ECMWF", ECCC: "GEM"}
# kaynak → (aile, kök koşu, ilişkisi). Kök koşusu aynı olan iki kaynak aynı tahminin iki görünüşüdür.
KOKEN = {
    "gefs35": (NCEP, "GEFS", "35 günlük koşu; hareket puanı ve sistem takibi"),
    "gefs16": (NCEP, "GEFS", "15 günlük kar olasılığı, blokaj, soğuk geçişi, vorteks"),
    "gefs_jet": (NCEP, "GEFS", "300 hPa jet ve Ege basıncı"),
    "gefs_ssw": (NCEP, "GEFS", "10 hPa SSW senaryoları"),
    "cpc_endeks": (NCEP, "GEFS", "AO, NAO, PNA tahmini"),
    "gfs": (NCEP, "GFS", "tek üyeli koşu, 10 hPa rüzgarı, dikey profil, nem taşınımı; GEFS ile aynı model ve çözümleme"),
    "ifs_ens": (ECMWF, "IFS ENS", "15 günlük topluluk"),
    "ec46": (ECMWF, "IFS ENS uzatılmış", "46 günlük haftalık sapmalar; IFS ile aynı model"),
    "ifs": (ECMWF, "IFS", "tek üyeli koşu"),
    "aifs": (ECMWF, "AIFS ENS", "yapay zekâ; IFS çözümlemesinden başlar"),
    "gem": (ECCC, "GEPS", "Kanada topluluğu, 16 gün"),
    "icon": ("DWD", "ICON-EU", "yalnız saatlik tahmin"), "arpege": ("Météo-France", "ARPEGE", "yalnız saatlik tahmin"),
    "endeks_olcum": (GOZLEM, "-", "AO, NAO, PNA, MJO, SST, RONI, QBO, SCAND, EA, EA/WR, kar örtüsü ölçümleri; geleceği söylemez, oy vermez"),
}
MODEL = {"ECMWF IFS ENS": "ifs_ens", "ECMWF AIFS ENS": "aifs", "NCEP GEFS": "gefs16", "GEM GEPS": "gem"}      # kar yüzdesindeki model adı → kaynak

YAS = 2                            # gün: başlangıcı bundan eski koşu güncel destek sayılmaz (erken takipteki sınırın aynısı)
KAYMA = 3                          # gün: iki pencerenin ortaları en çok bu kadar ayrıysa 7 günün en az 4'ü ortaktır
BENZER = .5                        # işaret desenlerinin en az ilişkisi
ESIK = 4                           # bir dönemin izlenmeye başladığı hareket puanı
K = tuple(hareket.AD)
BOLGE = ("balkan", "oluk", "ncp")  # Balkanlar ve Türkiye üzerindeki işaretler: iki model en az birinde buluşmalı
OY = {"destek": "+", "karşı": "−", "kararsız": "·", "eksik": "?"}

gun = lambda x: None if x is None else (x.astimezone(timezone.utc).date() if x.tzinfo else x.date()) if isinstance(x, datetime) else x if isinstance(x, date) else gun(datetime.fromisoformat(x)) if "T" in x else date.fromisoformat(x)


def yas_hali(baslangic, bugun: date) -> str | None:
    """Koşu güncel destek olabilir mi? Olamıyorsa nedeni; başlangıcı bilinmeyen ya da gelecekte görünen koşu güncel sayılmaz."""
    b = gun(baslangic)
    if b is None:
        return "model başlangıcı bilinmiyor"
    if b > bugun:
        return "model başlangıcı gelecekte görünüyor"
    return f"koşu eski ({b:%d.%m})" if (bugun - b).days > YAS else None


# --- bir ailenin bir dönem hakkındaki görüşü -------------------------------------------------------

toplam = lambda w: sum(w["p"].values())


def iliski(a: list, b: list) -> float:
    """İki dönem aynı mekanizma mı: işaret sapmalarının desen ilişkisi. EC46'da sekiz işaretin dördü var; yalnız ikisinde de olanlar karşılaştırılır."""
    c = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(c) < 4:
        return 0.0
    x, y = np.array(c, float).T
    return float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else 0.0


def ortak_isaret(p: dict, q: dict) -> list[str]:
    return [k for k in BOLGE if p.get(k) and q.get(k)]


def isaret_oyu(k: str, z: float | None, lead: float) -> str | None:
    """Tek işarette + / · / − ; hareket raporundaki Avrupa karşılaştırmasının ölçüsü."""
    if z is None or not np.isfinite(z):
        return None
    T = hareket.tablo()
    e = float(np.interp(lead, T["hafta"], T["isaret"][k]["e80"]))
    return "+" if z >= max(.2, .6 * e) else "−" if z <= 0 else "·"


def _cogunluk(oy: list[str]) -> str:
    a, b = oy.count("+"), oy.count("−")
    return "destek" if a > b else "karşı" if b > a else "kararsız"


def tutum(olay: dict, P: list[dict], baslangic, bugun: date, kaynak: str) -> dict:
    """Sekiz işareti de taşıyan bir koşunun (`sistem_takip.pencereler`) olaya bakışı.

    olay: {orta: gün, p: {işaret: puan}, z: [işaret sapması]}. Destek için aynı dönemde (±3 gün) kendi puanı da eşiği geçmeli, deseni benzemeli
    ve Balkan/Türkiye işaretlerinden en az biri iki modelde de kurulmalı. Dönemi kapsamayan ya da güncel olmayan koşu "eksik"tir, karşı oy değildir."""
    r = {"kaynak": kaynak, "aile": KOKEN[kaynak][0], "baslangic": None if gun(baslangic) is None else str(gun(baslangic))}
    if neden := yas_hali(baslangic, bugun):
        return r | {"oy": "eksik", "neden": neden}
    c = olay["orta"]
    yakin = [w for w in P if abs((w["c"] - c).days) <= KAYMA]
    ayni = min(yakin, key=lambda w: abs((w["c"] - c).days), default=None)
    if ayni is None or abs((ayni["c"] - c).days) > 1:
        return r | {"oy": "eksik", "neden": "bu dönemi kapsamıyor"}
    iyi = [w for w in yakin if toplam(w) >= ESIK and iliski(olay["z"], w["z"]) >= BENZER and ortak_isaret(olay["p"], w["p"])]
    if iyi:
        w = max(iyi, key=lambda w: (toplam(w), -abs((w["c"] - c).days)))
        return r | {"oy": "destek", "neden": "", "puan": toplam(w), "orta": str(w["c"]), "ortak": ortak_isaret(olay["p"], w["p"])}
    var = [x for k in K if olay["p"].get(k) and (x := isaret_oyu(k, ayni["z"][K.index(k)], ayni["lead"]))]
    o = _cogunluk(var) if var else "kararsız"
    # işaretler aynı yönde ama puan, desen ya da bölge tutmuyorsa bu destek değildir
    return r | {"oy": "karşı" if o == "karşı" else "kararsız", "neden": "aynı düzeni görmüyor" if o == "karşı" else "işaretler zayıf ya da desen farklı",
                "puan": toplam(ayni), "orta": str(ayni["c"])}


def tutum_ec46(olay: dict, haftalar: list[dict], baslangic, bugun: date) -> dict:
    """EC46'nın takvim haftası: dönemle en az 4 günü ortak olan hafta, karşılığı olan en fazla dört işarette karşılaştırılır.

    En az iki işaret karşılaştırılabilmeli ve Balkan soğuğu ya da kuzeyli akış görülmeli; tek işaretle "destekliyor" denmez."""
    r = {"kaynak": "ec46", "aile": ECMWF, "baslangic": None if gun(baslangic) is None else str(gun(baslangic))}
    if neden := yas_hali(baslangic, bugun):
        return r | {"oy": "eksik", "neden": neden}
    c = olay["orta"]
    w = next((w for w in haftalar if abs((date.fromisoformat(w["start"]) + timedelta(3) - c).days) <= KAYMA and w.get("z")), None)
    if w is None:
        return r | {"oy": "eksik", "neden": "o haftanın verisi yok"}
    lead = (c - bugun).days
    R = {k: isaret_oyu(k, w["z"].get(hareket.EC[k]), lead) for k in olay["p"] if olay["p"][k] and k in hareket.EC}
    return r | {"orta": str(date.fromisoformat(w["start"]) + timedelta(3))} | isaret_tutumu(R)


def isaret_tutumu(R: dict[str, str | None]) -> dict:
    """{işaret: + / − / ·} → {oy, neden, isaret}"""
    R = {k: v for k, v in R.items() if v}
    r = {"isaret": R}
    if len(R) < 2:
        return r | {"oy": "kararsız" if R else "eksik", "neden": "yalnız bir işaret karşılaştırılabiliyor" if R else "bu işaretlerin onda karşılığı yok"}
    o = _cogunluk(list(R.values()))
    ortak = [k for k in BOLGE if R.get(k) == "+"]
    if o == "destek" and not ortak:
        return r | {"oy": "kararsız", "neden": "Balkan soğuğu ya da kuzeyli akış görünmüyor"}
    return r | {"oy": o, "neden": {"destek": "", "karşı": "aynı düzeni görmüyor", "kararsız": "işaretler bölünüyor"}[o], "ortak": ortak}


def birlestir(tutumlar: list[dict]) -> dict[str, dict]:
    """Aile başına tek oy. Aynı ailenin iki kaynağı ters düşerse o aile kararsızdır; biri eksikse öteki konuşur."""
    out = {}
    for a in (NCEP, ECMWF, ECCC):
        L = [t for t in tutumlar if t["aile"] == a]
        if not L:
            continue
        var = [t for t in L if t["oy"] != "eksik"]
        if not var:
            out[a] = L[0] | {"kaynaklar": [t["kaynak"] for t in L]}
            continue
        oy = {t["oy"] for t in var}
        s = "kararsız" if {"destek", "karşı"} <= oy else "destek" if "destek" in oy else "karşı" if "karşı" in oy else "kararsız"
        t = next((t for t in var if t["oy"] == s), var[0])
        out[a] = t | {"oy": s, "kaynaklar": [t["kaynak"] for t in var]} | ({"neden": "aynı ailenin iki tahmini ayrışıyor"} if len(oy) > 1 and {"destek", "karşı"} <= oy else {})
    return out
