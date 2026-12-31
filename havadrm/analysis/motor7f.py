"""7F: 35 günlük deneysel analiz motoru. Kapalıdır: yalnız `araclar/motor7f.py` çağırır; ağ, saat ve disk kullanmaz, hiçbir karar, olasılık, takip kaydı ya da bildirim okuyup değiştirmez.

Girdi üç parçadır: sabahın alan kaydı (`alan7f`), varsa aynı sabahın 35 günlük deneme raporu girdisi (`gunluk35.girdi`), varsa dünkü hafıza (`hafiza7f`). Hesaplar başka yerdedir:
yerel sayılar, kaynak zamanı ve küresel göstergeler `analiz35`, sistem ve senaryo `senaryo7f`, düzen ölçüleri `duzen7f`. Burada yalnız bunlar anlatılır.

Her satırın türü yazılıdır: `veri` ölçülen ya da modelin verdiği sayı, `çıkarım` o sayılardan fiziksel yorum, `sınır` söylenemeyen. Köşeli parantezdeki numara `kanitlar`daki
kayıttır: değer, birim, üye, aile, koşu, bölge ve geçerlilik günü orada durur.

Bağlayıcı ölçümler (7D, 7E): AO, NAO, PNA, MJO İstanbul karına da bölgesel soğuğa da takvimden fazlasını katmadı, bu yüzden çarpan değildir. GEFS'in geçmiş tahminlerinde bölgesel
850 hPa soğuğu ile alçak 500 hPa yüksekliği 1–14. günlerde işe yaradı, 15–35. günlerde güvenilir beceri göstermedi; İstanbul karında hiçbir vadede güvenilir kazanç yoktu.
"""
from __future__ import annotations

import re

import numpy as np

from ..config import SEA_EFFECT_DT, WETBULB_SNOW
from . import aile, akis, alan7f as al, analiz35 as a, duzen7f as dz, hafiza7f as hf, senaryo7f as sn, sentez35
from .commentary import _aralik, _tarih

SEMA = "motor7f/1"
KISA = sn.KISA
KOD = {"gefs": "gefs16", "ifs": "ifs_ens"}
_e = a.eksi
_s = lambda x, n=1: _e(f"{x:+.{n}f}")
_n = lambda x, n=1: _e(f"{x:.{n}f}")
_yuz = lambda x: f"%{100 * x:.0f}"
_ve = lambda L: " ve ".join([", ".join(L[:-1]), L[-1]] if len(L) > 1 else L)
_boylam = lambda x: f"{abs(x):.0f}°{'D' if x >= 0 else 'B'}"
_yer = lambda q: f"{q[0]:.0f}°K {_boylam(q[1])}"
_oran = lambda q: f"{q[0]}/{q[1]}"

# senaryoyu durduracak koşul: fiziksel çıkarım; ölçülen ayırıcılar ayrıca yazılır
ENGEL = {
    "karadeniz": "Kuzeydeki yüksek basınç zayıflar ya da doğuya kayarsa Karadeniz üzerindeki kuzeyli akış kesilir; soğuk Balkanlar'da kalır ya da doğumuzdan geçer.",
    "balkan": "Oluk batıda durur ve İtalya üzerinde kapanırsa Marmara oluğun ön tarafında, ılık güneybatılı akışta kalır.",
    "bati": "Batıdaki sırt güçlenip oluğu doğuya iterse soğuk İtalya yerine Balkanlar'a ve Marmara'ya yönelir.",
    "dogu": "Oluk ekseni 30° doğunun batısında kurulursa soğuk Kafkasya yerine Marmara'ya iner.",
    "yuksek": "Türkiye üzerindeki sırt çözülürse kuzeydeki soğuğun önü açılır.",
    "kuzeyde": "Balkanlar'daki soğuğun arkasında kuzeyli akış güçlenirse soğuk Marmara'ya ulaşır.",
    "zonal": "Atlantik'te sırt yükselip batılı akışı keserse soğuk hava güneye inmeye başlar.",
    "diger": "Bu grup tek bir düzene uymuyor; durduracak ortak koşul söylenemez."}
ETKI = {
    "karadeniz": "Kuzeyli akış havayı Karadeniz üzerinden Marmara'ya getirir: ılık deniz havayı alttan ısıtıp nemlendirir, yağış kıyıda ve kuzeye bakan yüksek kesimlerde yoğunlaşır. Kar mı yağmur mu olacağını alt katmanın sıcaklığı belirler.",
    "balkan": "Soğuk karadan gelir ve daha kurudur; yağış için Marmara, Ege ya da Karadeniz'den nem gerekir. Trakya önce soğur.",
    "bati": "Soğuk batıda kalır; Türkiye oluğun ön tarafında güneyli, ılık ve yağışa açık akışta olur. Batı ve güney kıyıları önce etkilenir.",
    "dogu": "Soğuk Kafkasya ve Doğu Anadolu'ya yönelir; Marmara kenarda kalır, etki kısa bir kuzeyli rüzgârla sınırlı olabilir.",
    "yuksek": "Alçalan hava bulutu ve yağışı bastırır; gece soğuğu ve sis olabilir, yaygın yağış beklenmez.",
    "kuzeyde": "Soğuk Trakya'nın kuzeyinde durur; Marmara'da sıcaklık düşüşü sınırlı kalır.",
    "zonal": "Atlantik kökenli ılık hava gelir; yağış olursa Marmara'da yağmur olur.",
    "diger": "Ortak bir etki söylenemez."}
kok = lambda t: t.removesuffix("_siklon")


class Defter(a.Defter):
    """`analiz35.Defter`; alan kaydının iki kaynağı kaynak listesine eklenir ve ailesi yazılır."""

    def __init__(self, G: dict, K: dict):
        self.ad = {}
        L = []
        for ad, u in K["bilgi"]["urun"].items():
            self.ad[ad] = f"{KISA[ad]} üye alanları (2,5°, 00 UTC)"
            L.append({"ad": self.ad[ad], "durum": "güncel", "baslangic": u["kosu"], "yayin": u["yayin"], "indirme": None, "gecerli": [u["gun"][0], u["gun"][-1]], "not": ""})
        super().__init__(G | {"kaynaklar": [*G["kaynaklar"], *L]})

    def alan(self, ad: str, konu: str, soz: str, gecerli, *, deger=None, birim="", uye=None, bolge="", tur="tahmin", ek=None) -> str:
        i = self.ekle("kıtasal", konu, soz, self.ad[ad], bolge, gecerli, deger=deger, birim=birim, uye=uye, tur=tur, bulgu=soz, ek=ek if ek is not None else soz)
        r = next(r for r in self.L if r["id"] == i)
        r |= {"aile": al.AILE[ad], "urun": f"alan_{ad}"}
        return i


class Bolum:
    def __init__(self, ad: str):
        self.ad, self.L = ad, []

    def _ekle(self, tur, s, k, bas):
        self.L.append({"tur": tur, "s": s, "k": [x for x in dict.fromkeys(k) if x], "bas": bas})

    veri = lambda self, s, *k, bas=False: self._ekle("veri", s, k, bas)
    cikarim = lambda self, s, *k: self._ekle("çıkarım", s, k, False)
    sinir = lambda self, s, *k: self._ekle("sınır", s, k, False)
    baslik = lambda self, s: self._ekle("başlık", s, (), True)


def _bos_girdi(K: dict) -> dict:
    b = K["bilgi"]
    return {"sema": a.SEMA, "bugun": b["gun"], "kesim": b["kesim"], "kaynaklar": [], "urunler": {}, "uyeler": {}, "buyuk": {}, "endeks": {}, "aylik": [], "ssw": [], "ec46": [], "jet": [], "profil": [], "_yok": True}


def _uygun(G: dict | None, K: dict) -> dict:
    """Girdi yoksa boş girdi; günü tutmuyor ya da kesimi alan kaydından önceyse hata: iki ayrı an birleştirilmez."""
    if G is None:
        return _bos_girdi(K)
    if G["bugun"] != K["bilgi"]["gun"] or a.an(G["kesim"]) < a.an(K["bilgi"]["kesim"]):
        raise ValueError("rapor girdisi ile alan kaydının günü ya da veri kesimi uyuşmuyor")
    return G


# --- 1. atmosferin genel durumu ------------------------------------------------------------------------

def _hareket(p, q) -> str:
    """İki dönem arasında merkezin yer değişimi; ızgara aralığı kadarı hareket sayılmaz."""
    dy, dx = q[0] - p[0], q[1] - p[1]
    Y = [("kuzeye" if dy > 0 else "güneye")] if abs(dy) > 2.5 else []
    X = [("doğuya" if dx > 0 else "batıya")] if abs(dx) * np.cos(np.radians(p[0])) > 5 else []
    return _ve(Y + X) + " kayıyor" if Y or X else "yerinde kalıyor"


def _parca(L: list[tuple], yaz) -> str:
    """Boylam dizisi: aynı merkezin hareketi okla, merkez değişimi “sonra” ile."""
    return "; sonra ".join(f"{yaz(q[0][1])} ({_tarih(q[0][0])})" + (f" → {yaz(q[-1][1])} ({_tarih(q[-1][0])})" if len(q) > 1 and yaz(q[0][1]) != yaz(q[-1][1]) else f", {_tarih(q[-1][0])} gününe kadar yerinde" if len(q) > 2 else "") for q in dz.parcala(L))


def genel(D: Defter, G: dict, K: dict) -> Bolum:
    B, AD, bugun = Bolum("ATMOSFERİN GENEL DURUMU"), sn.aileler(K), G["bugun"]
    YAKIN = [x for x in dz.BANT[:3]]
    bad = lambda ad, x: dz.vade_soz(K, ad, x)
    ailede = "iki ailede de" if len(AD) > 1 else f"{''.join(KISA[ad] for ad in AD)} üyelerinde"
    # basınç merkezleri
    for i, m in enumerate(al.MERKEZ):
        P, ids, son = [], [], {}
        for ad in AD:
            R = [(x, r[m]) for x in YAKIN if (g := dz.gunleri(K, ad, x)) and (r := dz.merkezler(K, ad, g))[m]]
            y = [(x, r) for x, r in R if r["yer"]]
            for x, r in R:
                g = dz.gunleri(K, ad, x)
                ids.append(D.alan(ad, "merkez", f"{KISA[ad]} {m}, {bad(ad, x)}: " + (f"{_yer(r['yer'])}, {r['p']} hPa" if r["yer"] else "yer verilmedi") + f"; kapalı merkez üye-günlerin {_yuz(r['pay'])} kadarında", (g[0], g[-1]), deger=r["yer"], birim="enlem, boylam", bolge=m))
            if len(y) >= 2:
                son[ad] = (y[0], y[-1])
                P.append({"gefs": "GEFS'te", "ifs": "ECMWF'de"}[ad] + f" {bad(ad, y[0][0])} {_yer(y[0][1]['yer'])}, {y[0][1]['p']} hPa; {bad(ad, y[-1][0])} {_yer(y[-1][1]['yer'])}, {y[-1][1]['p']} hPa ({_hareket(y[0][1]['yer'], y[-1][1]['yer'])})")
            elif y:
                P.append(f"{KISA[ad]} yalnız {bad(ad, y[0][0])}: {_yer(y[0][1]['yer'])}, {y[0][1]['p']} hPa")
        B.veri(f"{m}: " + ("; ".join(P) + "." if P else "üyelerin çoğunda kapalı merkez yok; yer verilmedi."), *ids, bas=i == 0)
    # blokaj
    T = {ad: {x: dz.blokaj(K, ad, dz.gunleri(K, ad, x)) for x in YAKIN} for ad in AD}
    ids = [D.alan(ad, "blokaj", f"{KISA[ad]} blokaj, {bad(ad, x)}: " + ", ".join(f"{k} {_yuz(v)}" for k, v in r.items()), tuple(dz.gunleri(K, ad, x)[q] for q in (0, -1)), deger=r, birim="üye-gün payı", bolge="Atlantik 60–10°B, Avrupa 10°B–40°D, Ural 40–90°D")
           for ad in AD for x, r in T[ad].items() if r]
    say = lambda k: "; ".join(f"{KISA[ad]} " + ", ".join(f"{bad(ad, x)} {_yuz(r[k])}" for x, r in T[ad].items() if r) for ad in AD)
    B.veri(f"Blokaj, Avrupa kuşağında (10° batı–40° doğu; İskandinavya bloğu buradadır), üye-gün payı: {say('avrupa')}. Ural kuşağında: {say('ural')}. Atlantik kuşağında: {say('atlantik')}.", *ids, bas=True)
    N = {k: {ad: dz.isaret(K, ad, k, dz.gunleri(K, ad, (4, 10))) for ad in AD} for k in ("blok", "gronland", "ural", "sirt", "rusya", "balkan", "oluk", "azor", "izlanda", "sibirya", "ncp", "pna")}
    nid = {}
    ACIK = {k: v[0] for k, v in sn.ONCU.items()} | {"balkan": "Balkanlar'da 850 hPa sıcaklığı", "oluk": "Türkiye–Balkan 500 hPa yüksekliği", "ncp": "Kuzey Denizi–Hazar 500 hPa farkı", "pna": "PNA'nın dört noktası (Wallace–Gutzler), alandan; resmî endeks değil"}
    BIR = {k: v[1] for k, v in sn.ONCU.items()} | {"balkan": "°C", "oluk": "m", "ncp": "m", "pna": "m"}
    for k, R in N.items():
        nid[k] = [D.alan(ad, k, f"{KISA[ad]} {ACIK[k]}, 4–10. gün, normalden sapma {_s(r['ort'])} {BIR[k]} (±{_n(r['hata'])})", tuple(dz.gunleri(K, ad, (4, 10))[q] for q in (0, -1)), deger=r["ort"], birim=BIR[k], uye=[r["n"], r["n"]], bolge=ACIK[k]) for ad, r in R.items() if r]
    yaz = lambda k: f"{ACIK[k]} " + ", ".join(f"{KISA[ad]} {_s(r['ort'], 0 if BIR[k] == 'm' else 1)}" for ad, r in N[k].items() if r) + f" {BIR[k]}"
    ortak = lambda k, yon: all(r and r["belirgin"] and r["ort"] * yon > 0 for r in N[k].values())
    B.veri("Normalden sapma, 4–10. gün ortalaması: " + "; ".join(yaz(k) for k in ("sirt", "blok", "gronland", "ural")) + ".", *[i for k in ("sirt", "blok", "gronland", "ural") for i in nid[k]])
    # oluk ve sırt
    E = {ad: dz.eksen_izi(K, ad, a.gunler(a.kaydir(bugun, 1), a.kaydir(bugun, 10))) for ad in AD}
    P, ids = [], []
    for ad in AD:
        L = [(r["gun"], r["oluk"][0]) for r in E[ad] if r["oluk"]]
        if len(L) >= 2:
            P.append(f"{KISA[ad]} " + _parca(L, _boylam))
            ids.append(D.alan(ad, "eksen", f"{KISA[ad]} 42,5° kuzeyde oluk ve sırt ekseni, 1–10. gün", (E[ad][0]["gun"], E[ad][-1]["gun"]), deger={r["gun"]: [r["oluk"] and r["oluk"][0], r["sirt"] and r["sirt"][0]] for r in E[ad]}, birim="boylam", bolge="20°B–70°D"))
    if P:
        B.veri(f"500 hPa oluğu, 42,5° kuzeyde ortanca boylam: {'; '.join(P)}. Ok aynı oluğun hareketidir; “sonra” başka bir oluğun öne geçtiğini gösterir.", *ids, bas=True)
    J = {ad: [(x, q) for x in YAKIN if (g := dz.gunleri(K, ad, x)) and (q := dz.jet(K, ad, g))] for ad in AD}
    ids = [D.alan(ad, "jet", f"{KISA[ad]} jet vekili, {bad(ad, x)}: güney kol {_yuz(q['guney'])}, kuzey kol {_yuz(q['kuzey'])}, {q['hiz']} m/s", tuple(dz.gunleri(K, ad, x)[i] for i in (0, -1)), deger=q, birim="üye-gün payı, m/s", bolge="10°B–40°D, 500 hPa") for ad in AD for x, q in J[ad]]
    B.veri("En güçlü batı rüzgârının yeri (500 hPa, 10° batı–40° doğu; jet akımının yaklaşık yeri), üye-gün payı: " + "; ".join(f"{KISA[ad]} " + ", ".join(f"{bad(ad, x)} güney kol (40°K ve güneyi) {_yuz(q['guney'])}, kuzey kol (50°K ve kuzeyi) {_yuz(q['kuzey'])}" if x == J[ad][0][0] and ad == AD[0] else f"{bad(ad, x)} güney {_yuz(q['guney'])}, kuzey {_yuz(q['kuzey'])}" for x, q in J[ad]) for ad in AD) + ".", *ids)
    if W := G.get("jet"):
        B.veri("300 hPa'da 34–43° kuzey, 25° doğuda jet (GEFS haftalık üye payı): " + "; ".join(f"{_aralik(w['start'], w['end'])} güney kol {_yuz(w['south'])}, kuzey kol {_yuz(w['north'])}, Ege'de alçak basınç {_yuz(w['low'])}" for w in W) + ".",
               *[D.ekle("kıtasal", "jet", "300 hPa jeti ve Ege'de alçak basınç", "jet", "25°D", (w["start"], w["end"]), deger=w["south"], birim="üye payı", bulgu="haftalık üye payı") for w in W])
    # soğuk rezerv, siklon
    B.veri("Soğuk rezerv, 4–10. gün: " + "; ".join(yaz(k) for k in ("rusya", "balkan")) + f"; {yaz('oluk')}.", *[i for k in ("rusya", "balkan", "oluk") for i in nid[k]], bas=True)
    P, ids = [], []
    for ad in AD:
        for x in YAKIN[:2]:
            g = dz.gunleri(K, ad, x)
            if g and (s := dz.siklon(K, ad, g)):
                P.append(f"{KISA[ad]} {bad(ad, x)} Akdeniz {_yuz(s['akdeniz'])}" + (f" ({_yer(s['akdeniz_yer'])})" if s["akdeniz_yer"] else "") + f", Karadeniz {_yuz(s['karadeniz'])}")
                ids.append(D.alan(ad, "siklon", P[-1], (g[0], g[-1]), deger=s, birim="üye-gün payı", bolge="30–47°K, 5°B–45°D"))
    if P:
        B.veri(f"Belirgin alçak merkezi (çevresinden en az {sn.SIKLON_AYRIK:.0f} hPa düşük) bulunan üye-günler: " + "; ".join(P) + ". Yerler ortancadır.", *ids)
    # ilişkiler: ölçülen bağ ve çıkarım
    for b in dz.baglar(K):
        i = [D.alan(ad, "bag", f"{KISA[ad]}: {b['soz']}; r {_s(r, 2)}, {n} üye", (dz.gunleri(K, ad, (4, 10))[0], dz.gunleri(K, ad, (4, 10))[-1]), deger=r, birim="r", uye=[n, n], ek=b["oncu"] + b["sonuc"]) for ad, (r, n) in b["r"].items()]
        B.veri(f"Olayların bağı: {b['soz']} (üyeler arası ilişki " + ", ".join(f"{KISA[ad]} {_s(r, 2)}" for ad, (r, _) in b["r"].items()) + "). Birlikte değişmedir, neden kanıtı değildir.", *i)
    blk = [T[ad][(4, 10)].get("avrupa", 0) for ad in AD if T[ad][(4, 10)]]
    if ortak("balkan", -1) and (ortak("sirt", 1) or ortak("blok", 1)):
        B.cikarim("Kuzeybatı ve kuzey Avrupa'daki yüksek basınç batılı Atlantik akışını kesiyor; doğu ve güney kenarındaki kuzeyli–doğulu akış soğuğu Balkanlar'a taşıyor. Atlantik'in ılık havası bu yüzden doğuya ilerleyemiyor.", *nid["sirt"], *nid["blok"], *nid["balkan"])
    elif ortak("balkan", -1):
        B.cikarim(f"Balkanlar {ailede} belirgin soğuk, ama kuzeybatıda bunu besleyen güçlü bir sırt {'iki ailede birden' if len(AD) > 1 else 'aynı üyelerde'} görünmüyor; soğuğun süreceği söylenemez.", *nid["balkan"], *nid["sirt"])
    elif ortak("balkan", 1):
        B.cikarim(f"Balkanlar {ailede} belirgin ılık: akış Atlantik ya da Akdeniz kökenli havayı doğuya taşıyor, kuzeydeki soğuk Türkiye'ye açılan bir yol bulmuyor.", *nid["balkan"], *nid["sirt"])
    else:
        B.cikarim("Balkanlar'da " + ("iki ailenin birlikte gösterdiği " if len(AD) > 1 else "") + "belirgin bir soğuk ya da ılık sapma yok; akışın yönü günden güne değişiyor.", *nid["balkan"])
    if ortak("rusya", -1) and not ortak("balkan", -1):
        B.cikarim("Batı Rusya'da soğuk birikiyor ama Balkanlar'a taşınmıyor; rezerv var, yol yok.", *nid["rusya"], *nid["balkan"])
    if ortak("sirt", -1):
        B.cikarim("Britanya–Norveç üzerinde yükseklik normalin altında: batılı Atlantik akışı kesilmiyor, soğuğu güneye indirecek sırt kurulmamış.", *nid["sirt"])
    if ortak("ural", 1) and ortak("rusya", 1):
        B.cikarim("Ural üzerindeki sırt güçlü, ama Batı Rusya sırtın batı kenarındaki güneyli akışta kalıyor ve ısınıyor; bu yüzden Ural yükseği şu an Türkiye için soğuk kaynağı değil.", *nid["ural"], *nid["rusya"])
    elif ortak("ural", 1) and ortak("rusya", -1):
        B.cikarim("Ural sırtının güney kenarındaki doğulu akış Sibirya soğuğunu Batı Rusya'ya taşıyor; rezerv bu yüzden doluyor.", *nid["ural"], *nid["rusya"])
    if ortak("rusya", 1):
        B.cikarim("Batı Rusya normalinden ılık: kuzeydoğudan esecek rüzgârın getireceği hava da olağandan az soğuk olur.", *nid["rusya"])
    kuresel(B, D, G, K, N, nid, yaz)
    return B


def kuresel(B: Bolum, D: Defter, G: dict, K: dict, N: dict, nid: dict, yaz) -> None:
    """Stratosfer ve endeksler: yalnız durum. Ölçüm ile tahmin ayrı, hiçbiri senaryonun ağırlığı değildir."""
    bugun = G["bugun"]
    U = {ad: u for ad in sn.aileler(K) if (u := dz.girdap(K, ad))}
    i = [D.alan(ad, "u60", f"{KISA[ad]} {u['hpa']} hPa 60° kuzey rüzgârı", (u["ilk"][0], u["son"][0]), deger=[u["ilk"][1], u["son"][1]], birim="m/s", uye=u["ters"], bolge="60°K") for ad, u in U.items()]
    kid = a.kuresel(D, bugun, a.kaydir(bugun, a.UFUK)) if not G.get("_yok") else []
    R = {r["id"]: r for r in D.L if r["id"] in kid}
    v = next((r for r in R.values() if r["konu"] == "vorteks"), None)
    B.veri(("Polar vorteks, 60° kuzey rüzgârının ortancası: " if U else "Polar vorteks alanı bu sabah inmedi.") + "; ".join(f"{KISA[ad]} {u['hpa']} hPa'da {u['ilk'][1]} m/s ({_tarih(u['ilk'][0])}) → {u['son'][1]} m/s ({_tarih(u['son'][0])}), ters dönen üye {_oran(u['ters'])}" for ad, u in U.items())
           + (". Düzeyler ayrı, birbirine karşılaştırılmaz." if U else "") + (f" {v['bulgu']} (10 hPa, ölçüm)." if v and v["bulgu"] else ""), *i, v and v["id"], bas=True)
    if S := [r for r in R.values() if r["konu"] == "ssw" and r["bulgu"]]:
        B.veri("Ani stratosfer ısınması: " + "; ".join(r["bulgu"].removeprefix("SSW, ") for r in S) + ".", *[r["id"] for r in S])
    ters = [u for u in U.values() if u["ters"][1] and u["ters"][0] / u["ters"][1] >= a.GORUNUR]
    if ters or any((r["deger"] or 0) >= a.GORUNUR for r in S):
        B.cikarim("Üyelerin görünür bir bölümünde girdap zayıflıyor. Bunun yere inip inmeyeceği ve Türkiye'yi etkileyip etkilemeyeceği bu veriden söylenemez.", *i, *[r["id"] for r in S])
    else:
        B.cikarim("Bu ufukta girdabın bozulduğuna dair yaygın bir işaret yok; stratosferden soğuk beklentisi çıkarılmadı.", *i)
    var, yok = [], []
    for k, ad in (("ao", "AO"), ("nao", "NAO"), ("mjo", "MJO"), ("roni", "ENSO"), ("qbo30", "QBO"), ("qbo50", None), ("scand", None), ("ims", None)):
        r = next((r for r in R.values() if r["konu"] == k), None)
        if r and r["bulgu"]:
            var.append(r)
        elif ad:
            yok.append(ad)
    pna = [f"{KISA[ad]} {_s(r['ort'], 0)} m" for ad, r in N["pna"].items() if r]
    t = "; ".join(r["bulgu"].rstrip(".") for r in var)
    B.veri((f"Endeksler: {t}. " if t else "") + (f"PNA deseninin 4–10. gün alan değeri {', '.join(pna)} (resmî endeks değil)." if pna else ""), *[r["id"] for r in var], *nid["pna"])
    if yok:
        B.sinir(f"Bu girdide {_ve(yok)} yok: " + ("o sabahki hâli kanıtlanamadığı için alınmadı." if G.get("yeniden_kurulan") else "kaynak okunamadı.") + " Yerine değer konmadı.")
    B.sinir("AO, NAO, PNA ve MJO, geçmiş yıllarla yapılan sınamada ne İstanbul karına ne bölgesel soğuğa takvimden fazlasını kattı; ENSO ve QBO için sınama yok. Senaryoların payını değiştirmezler.")


# --- 2. sistemler ve senaryolar --------------------------------------------------------------------------

def sistem_adi(s: dict) -> str:
    return f"S{s['id']} · {_aralik(s['ilk'], s['son'])}"


def hazirla(G: dict, K: dict, P: dict) -> list[dict]:
    """Sistemler, dönemleri, grupları, senaryoları; hafıza bunları okur, metin sonra yazılır."""
    S = sn.sistemler(K, P)
    for s in S:
        s["desen"], s["destek"] = sn.desen(K, s["ilk"], s["son"]), hf.destek(P, s["ilk"], s["son"])
        s["donem"] = []
        for d in sn.donemler(K, s):
            R = sn.gruplar(K, d["ilk"], d["son"])
            L, kucuk, hal = sn.senaryolar(R)
            s["donem"].append(d | {"R": R, "senaryo": L, "kucuk": kucuk, "hal": hal, "kume": sn.kumeler(K, d["ilk"], d["son"])})
        i = next((d for d in s["donem"] if d["senaryo"]), None)
        s["senaryo"] = i and {"ana": i["senaryo"][0]["tur"] if i["hal"] in ("önde", "tek senaryo") else None, "pay": {q["tur"]: {ad: x[:2] for ad, x in q["uye"].items()} for q in i["senaryo"]}}
    return S


def _aile_soz(s: dict) -> str:
    A = s["aileler"]
    var, yok, olc = ([ad for ad, r in A.items() if r["hal"] == h] for h in ("gösteriyor", "göstermiyor", "ölçemiyor"))
    t = f"gösteren {_ve([KISA[x] for x in var])}"
    return t + (f", göstermeyen {_ve([KISA[x] for x in yok])}" if yok else "") + (f", bu günleri ölçemeyen {_ve([KISA[x] for x in olc])}" if olc else "")


def sistem_bolumu(D: Defter, G: dict, K: dict, S: list[dict], P: dict, H: dict) -> Bolum:
    B = Bolum("İZLENEN SİSTEMLER VE TARİHLERİ")
    f = {k: v["freq"] for k, v in sn.systems.coefficients()["daily"]["index"].items() if k in sn.GOSTERGE}
    if not S:
        B.veri(f"Ölçütü geçen sistem yok: hiçbir ailede art arda iki gün, Balkanlar'da soğuk ya da Türkiye–Balkan üzerinde alçak yükseklik gösteren üyelerin payı doğal sıklığını (yaklaşık {_yuz(f['balkan'])}) belirgin aşmıyor.",
               *[D.alan(ad, "tarama", f"{KISA[ad]} sistem taraması, üye payları", (min(X), max(X)), deger={g: {k: r[k][:2] for k in sn.GOSTERGE} for g, r in X.items()}, birim="üye") for ad, X in P.items()], bas=True)
        for ad, X in P.items():
            g, k = max(((g, k) for g in X for k in sn.GOSTERGE), key=lambda q: X[q[0]][q[1]][0] / X[q[0]][q[1]][1])
            r = X[g][k]
            B.veri(f"{KISA[ad]}'de ölçütün altında kalan en yüksek işaret: {_tarih(g)}, {sn.GOSTERGE[k]}, {_oran((r[0], r[1]))} üye. Tek başına sistem sayılmadı.".replace("GEFS'de", "GEFS'te"),
                   D.alan(ad, k, f"{KISA[ad]} {sn.GOSTERGE[k]}, {_tarih(g)}", (g, g), deger=r[0] / r[1], birim="üye payı", uye=[r[0], r[1]], bolge="40–45°K, 20–30°D"))
        B.sinir("Sistem bulunmaması 35 gün boyunca hava olayı olmayacağı anlamına gelmez; 16. günden sonrasını yalnız GEFS görüyor ve o vadede sınanmış beceri yok.")
        return B
    kay = {o["id"]: o for o in H["sistem"]}
    for s in S:
        o = kay.get(s["id"]) or {}
        ids = []
        for ad, r in s["destek"].items():
            ids.append(D.alan(ad, "sistem", f"{KISA[ad]} S{s['id']} üye payı, {_aralik(*r['gun'])}", tuple(r["gun"]), deger=r["pay"], birim="günlük üye payının ortalaması", uye=None, bolge="Balkanlar, Türkiye–Balkan"))
        s["_k"] = ids
        z = "; ".join(f"{KISA[ad]} " + ", ".join(f"{'soğuk' if k == 'balkan' else 'alçak yükseklik'} {_oran((P[ad][s['zirve']][k][0], P[ad][s['zirve']][k][1]))}" for k in s["gosterge"]) for ad in P if s["zirve"] in P[ad])
        B.veri(f"{sistem_adi(s)} ({s['vade'][0]}–{s['vade'][1]}. gün). Gösterge: {_ve([sn.GOSTERGE[k] for k in s['gosterge']])}. Aileler: {_aile_soz(s)}. En belirgin gün {_tarih(s['zirve'])}: {z} üye.", *ids, bas=True)
        if not o:                                              # aynı gün ikinci çalıştırmada çıkan yeni sistem: hafıza günde bir kez ilerler
            B.sinir("Bugünün hafızası bu dönem görülmeden yazıldı; geçmişi yarın sabahtan başlar.")
        if y := o.get("ayrilan"):
            B.veri(f"S{y['id']} döneminden ayrıldı; o dönem {_tarih(y['gorulme'])} sabahından beri izleniyordu.")
        if y := o.get("birlesen"):
            B.veri("İçine katılan dönem: " + "; ".join(f"S{q['id']} (ilk görülme {_tarih(q['gorulme'])})" for q in y) + ".")
        if o:
            B.veri(f"İlk görülme {_tarih(o['gorulme'])}, başlangıcına {o['onde']} gün kala; o gün {_aralik(*o['ilk_tarih'])} için görünmüştü. Kayıtta {len(o['iz'])} sabah var." if len(o["iz"]) > 1 else f"İlk kez bu sabah kaydedildi, başlangıcına {o['onde']} gün var.")
        if T := [x for x in (G.get("takip") or {}).get("olay", []) if x.get("durum") == "açık" and a.ortak(a.kaydir(x["orta"], -3), a.kaydir(x["orta"], 3), s["ilk"], s["son"])]:
            B.veri(f"Mevcut erken takipte bu tarihlerle örtüşen açık kayıt: {', '.join('no ' + str(x['id']) + ' (' + _aralik(a.kaydir(x['orta'], -3), a.kaydir(x['orta'], 3)) + ')' for x in T)}. Oradaki kayıt değiştirilmedi.")
        if len(s["aileler"]) > 1 and sum(r["hal"] == "gösteriyor" for r in s["aileler"].values()) == 1:
            B.sinir("Yalnız bir model ailesinde görülüyor: sessiz izlenir, iki ailenin desteği sayılmaz.")
        if s["vade"][0] > sn.SENARYO_UFUK:
            B.sinir("Dönem 17. günden sonra başlıyor: yalnız olası bir değişim penceresidir, üyelerden senaryo kurulmadı.")
        elif s["vade"][1] > 14:
            B.sinir(f"{_tarih(a.kaydir(G['bugun'], 14))} sonrasında kalan bölüm için bölgesel soğukta sınanmış beceri yok; bitiş tarihi kesin değildir.")
    return B


def _iz_cumlesi(q: dict, bas: str, son: str) -> str:
    """Bir ailede grubun soğuk çekirdeğinin yolu: yer adı değiştikçe."""
    L = dz.parcala([(r["gun"], r["cekirdek"][1], r["yer"], r["cekirdek"][2]) for r in q["gun"] if bas <= r["gun"] <= son])
    out = []
    for y in L:
        p = [y[0]]
        for r in y[1:]:
            if r[2] != p[-1][2]:
                p.append(r)
        out.append(" → ".join(f"{r[2]} ({_tarih(r[0])}, {_s(r[3])} °C)" for r in p))
    return "; ayrı bir soğuk: ".join(out)


def _akis_yolu(R: dict, tur: str) -> str:
    """Varış gününde İstanbul'a gelen akış çizgisinin 800 ve 400 km gerideki ortanca yeri; bu iki noktayı okuyabilen en az üç üyeden."""
    P = []
    for ad, r in R.items():
        U = [] if "neden" in r else [r["uye"][m] for m in r["tur"].get(tur, [])]
        U = [u for u in U if u.get("iz") and u.get("iz800")]
        if len(U) >= sn.EN_AZ:
            u, y = (np.median([x[k] for x in U], 0) for k in ("iz800", "iz"))
            P.append(f"{KISA[ad]} {_yer(u)} ({akis.yer(*u)}) → {_yer(y)} ({akis.yer(*y)}) → İstanbul")
    return "; ".join(P)


def _varis(R: dict, tur: str, ilk: str) -> dict:
    out = {}
    for ad, r in R.items():
        if "neden" in r:
            continue
        v = sorted(r["uye"][m]["varis"] for m in r["tur"].get(tur, []) if r["uye"][m]["varis"] is not None)
        if v:
            q = lambda p: a.kaydir(ilk, int(v[min(len(v) - 1, int(p * len(v)))]))
            out[ad] = [q(.1), q(.5), q(.9), len(v)]
    return out


def _oncu_soz(k: str, X: dict) -> str:
    ad, b = sn.ONCU[k]
    yaz = lambda v: f"{_yuz(v['grup'])} / {_yuz(v['oteki'])}" if b == "üye payı" else f"{_s(v['grup'], 0 if b == 'm' else 1)} / {_s(v['oteki'], 0 if b == 'm' else 1)} {b}"
    return f"{ad} (grup / ötekiler) " + ", ".join(f"{KISA[q]} {yaz(v)}" for q, v in X.items() if q != "_iki")


def senaryo_bolumu(D: Defter, G: dict, K: dict, S: list[dict]) -> Bolum:
    B = Bolum("ANA VE ALTERNATİF SENARYOLAR")
    if not any(s["donem"] for s in S):
        B.sinir("Üyelerden senaryo kurulacak sistem yok; zorla senaryo üretilmedi." if not S else "İzlenen dönemler 17. günden sonra başlıyor; senaryo kurulmadı.")
        return B
    B.sinir("Üye sayısı, modelin kendi içinde o yolu izleyen üye sayısıdır; gerçekleşme olasılığı değildir. Aileler ayrı sayılır, üyeler toplanmaz. Bölgesel soğuk da İstanbul karı demek değildir: karda hiçbir vadede sınanmış güvenilir kazanç yok, aşağıdaki kar sayıları model sonucudur.")
    for s in S:
        for d in s["donem"]:
            ad_ = f"S{s['id']}, {d['k']} ({_aralik(d['ilk'], d['son'])})"
            R, L = d["R"], d["senaryo"]
            yok = [f"{KISA[x]}: {r['neden']}" for x, r in R.items() if "neden" in r]
            B.baslik(ad_)
            B.veri({"önde": "Bir senaryo öne geçiyor.", "tek senaryo": "Üyeler tek senaryoda birleşiyor; senaryo sayılacak büyüklükte alternatif yok.", "yakın": "İlk iki senaryo birbirine yakın; ana senaryo seçilmedi, sıra yalnız üye payıdır.",
                    "ayrı": "İki ailede öne geçen senaryo farklı; ana senaryo seçilmedi."}.get(d["hal"], "Senaryo kurulamadı: " + d["hal"] + ".")
                   + (f" Ölçemeyen: {'; '.join(yok)}." if yok else "") + (f" {_aralik(*d['kalan'])} için ECMWF verisi yok; bu bölüm senaryoya katılmadı." if d.get("kalan") else ""))
            q = d["kume"]
            if not q["neden"]:
                B.sinir(("Üyeler rastgele bir dağılımdan ayırt edilebilen kümelere ayrılıyor." if q["ayri"] else "Üyeler kendiliğinden ayrı kümeler oluşturmuyor; senaryolar sürekli bir dağılımın bölümleridir, aralarındaki sınır keskin değildir.")
                        + " Gruplama soğuğun ölçülen yoluna göredir.")
            for i, x in enumerate(L[:3]):
                _senaryo(B, D, G, K, s, d, x, i, L)
            if len(L) > 3 or d["kucuk"]:
                B.veri("Ayrıca: " + "; ".join([f"{x['ad']} " + ", ".join(f"{KISA[q]} {_oran(v)}" for q, v in x["uye"].items()) for x in L[3:]] + [f"{sn.TUR[t]} " + ", ".join(f"{KISA[q]} {n}" for q, n in v.items()) + " üye" for t, v in d["kucuk"].items()])
                       + ". Senaryo sayılacak büyüklükte olmayanlar burada bırakıldı." * bool(d["kucuk"]))
    return B


def _senaryo(B: Bolum, D: Defter, G: dict, K: dict, s: dict, d: dict, x: dict, i: int, L: list[dict]) -> None:
    R, t, ilk, son = d["R"], x["tur"], d["ilk"], d["son"]
    ana = i == 0 and d["hal"] in ("önde", "tek senaryo")
    k0 = [D.alan(ad, "senaryo", f"{KISA[ad]} {x['ad']}, {_aralik(ilk, son)}", (ilk, son), deger=v[0] / v[1], birim="üye payı", uye=v[:2], bolge="Avrupa–Türkiye", ek=(t, ilk)) for ad, v in x["uye"].items()]
    B.veri(f"{'Ana senaryo' if ana else f'Senaryo {i + 1}' if d['hal'] in ('yakın', 'ayrı') else f'Alternatif {i}'}: {x['ad']}. " + ", ".join(f"{KISA[ad]} {_oran(v)}" for ad, v in x["uye"].items()) + " üye.", *k0, bas=True)
    g = {ad: q for ad, q in sn.gelisim(K, R, t, ilk, son).items() if q["n"] >= sn.EN_AZ}
    kg = {ad: D.alan(ad, "gelisim", f"{KISA[ad]} {x['ad']}: gün gün oluk, soğuk çekirdek, siklon, bölgesel sıcaklık", (ilk, son), deger=q["gun"], birim="sapma °C, boylam", uye=[q["n"], R[ad]["n"]], bolge="0–60°D, 40–50°K", ek=(t, ilk, "g")) for ad, q in g.items()}
    v = _varis(R, t, ilk)
    hazir = {ad: (sum(r["uye"][m]["varis"] == 0 for m in r["tur"].get(t, [])), len(r["tur"].get(t, []))) for ad, r in R.items() if "neden" not in r and r["tur"].get(t)}
    if v and d["k"] == "devam":
        B.veri(f"Başlangıç: yeni giriş değil, süren soğuk. {_tarih(ilk)} günü İstanbul üzerinde 850 hPa zaten soğuk olan üye: " + ", ".join(f"{KISA[ad]} {_oran(q)}" for ad, q in hazir.items()) + "; ötekilerde soğuk dönem içinde yenileniyor.", *k0)
    elif v:
        B.veri("Başlangıç: soğuğun İstanbul üzerinde 850 hPa'ya ulaştığı ilk gün, ortanca (üyelerin çoğu): " + "; ".join(f"{KISA[ad]} {_tarih(q[1])}" + (f" ({_aralik(q[0], q[2])})" if q[0] != q[2] else "") for ad, q in v.items()) + ".", *kg.values())
    else:
        B.veri("Başlangıç: bu grupta soğuk, dönem içinde İstanbul üzerine ulaşmıyor.", *k0)
    B.veri("Gelişim, grup ortalamasında 40–50° kuzeyin en soğuk yeri: " + "; ".join(f"{KISA[ad]} {_iz_cumlesi(q, ilk, son)}" for ad, q in g.items()) + ".", *kg.values())
    if y := _akis_yolu(R, t):
        B.veri(f"Olası güzergâh, varış günü İstanbul'a gelen 850 hPa akış çizgisi (800 km → 400 km geriden, ortanca): {y}.", *kg.values())
    O = [f"{KISA[ad]} " + _parca(L1, _boylam) for ad, q in g.items() if len(L1 := [(r["gun"], r["oluk"]) for r in q["gun"] if r["oluk"] is not None and r["oluk_n"] >= q["n"] / 2]) > 1]
    if O:
        B.veri("Oluk ekseni: " + " | ".join(O) + ".", *kg.values())
    if az := [f"{KISA[ad]} {v[0]}" for ad, v in x["uye"].items() if 0 < v[0] < sn.EN_AZ]:
        B.sinir(f"{', '.join(az)} üye ayrıca anlatılmadı: bu kadar az üyeden yol çıkarılmaz.")
    en = {ad: min(q["gun"], key=lambda r: r["t"]["Marmara"]) for ad, q in g.items()}
    B.veri("Türkiye, Marmara'nın en soğuk gününde 850 hPa sapması: " + "; ".join(f"{KISA[ad]} {_tarih(r['gun'])} " + ", ".join(f"{b} {_s(y)}" for b, y in r["t"].items()) + " °C" for ad, r in en.items()) + ".", *kg.values())
    B.cikarim("Olası etki: " + ETKI[kok(t)] + (" Akdeniz'deki alçak nemi kuzeye taşırsa yağış, soğuğun kuru kaldığı duruma göre daha yaygın olur." if t.endswith("_siklon") else ""), *kg.values())
    Y = sn.yerel(G, K, R, t, ilk, son)
    P = []
    for ad, r in Y.items():
        if "neden" in r:
            P.append(f"{KISA[ad]}: {r['neden']}")
        elif "kar" in r:
            P.append(f"{KISA[ad]}: dört noktanın birinde en az 1 cm kar {_oran((r['kar'][0], sum(r['kar'])))}" + (f", merkezde {_oran((r['merkez'][0], sum(r['merkez'])))}" if "merkez" in r else "") + (f", en az 1 mm yağış {_oran((r['yagis'][0], sum(r['yagis'])))}" if "yagis" in r else "")
                     + (f" ({r['kar'][2]} üye bilinmiyor)" if r["kar"][2] else ""))
    if P:
        ids = [D.ekle("yerel", "kar", "Senaryo üyelerinde İstanbul sonucu", KOD[ad], "İstanbul", (ilk, son), deger=r["kar"][0] / max(1, sum(r["kar"])), birim="grup içi üye payı", uye=[r["kar"][0], sum(r["kar"])], bulgu=f"{KISA[ad]} {x['ad']}: kar eşiği {r['kar'][0]}/{sum(r['kar'])}", ek=(t, ilk)) for ad, r in Y.items() if "kar" in r]
        B.veri("İstanbul'da bu gruptaki üyelerin model sonucu, dönemin en az bir gününde: " + "; ".join(P) + ".", *ids)
    Q = sn.gerekce(K, R, t, ilk)
    ids = {k: [D.alan(ad, k, f"{KISA[ad]} {sn.ONCU[k][0]}, {x['ad']} grubu ile öteki üyeler", (a.kaydir(ilk, -1), a.kaydir(ilk, 1)), deger=v["fark"], birim=sn.ONCU[k][1], uye=v["n"], ek=(t, ilk, k)) for ad, v in X.items() if ad != "_iki"] for k, X in Q.items()}
    art, eks = dz.uyum(K, R, t, ilk)
    soz = lambda X: "; ".join(f"{sn.ONCU[k][0]} {', '.join(f'{KISA[ad]} {_s(z, 0 if sn.ONCU[k][1] == chr(109) else 1)}' for ad, z in y.items())} {sn.ONCU[k][1]}" for k, y in X.items())
    B.veri("Destekleyen: " + (f"dönemin başında bu yolun beklediği düzen ölçülüyor ({soz(art)}); " if art else "") + "; ".join([f"{_ve([KISA[ad] for ad, v in x['uye'].items() if v[0] >= max(sn.EN_AZ, a.FARK * v[1])])} içinde senaryo büyüklüğünde"]
                                       + [_oncu_soz(k, X) + (", iki ailede aynı yönde" if X["_iki"] else ", yalnız bir ailede") for k, X in list(Q.items())[:2]]) + ".", *k0, *[z for k in list(Q)[:2] for z in ids[k]])
    karsi = []
    if len(x["uye"]) == 2:
        p, q = x["uye"]["gefs"], x["uye"]["ifs"]
        if y := sentez35.fark_yonu(p, q):
            karsi.append(f"aileler payda ayrılıyor, {'GEFS' if y > 0 else 'ECMWF'} daha az üyede gösteriyor")
    else:
        karsi.append("yalnız bir aile ölçebiliyor")
    disi = {ad: v[1] - v[0] for ad, v in x["uye"].items()}
    if any(disi.values()):
        karsi.append("bu yolu izlemeyen üye " + ", ".join(f"{KISA[ad]} {_oran((n, x['uye'][ad][1]))}" for ad, n in disi.items()))
    if t in sn.GIREN and (Z := [f"{KISA[ad]} {_oran((r['kar'][1], sum(r['kar'])))}" for ad, r in Y.items() if r.get("kar") and r["kar"][1]]):
        karsi.append("soğuk ulaştığı hâlde kar eşiği geçilmeyen üye " + ", ".join(Z))
    if eks:
        karsi.append(f"bu yolun beklediğinin tersi yönde düzen ({soz(eks)})")
    B.veri("Karşı çıkan: " + ("; ".join(karsi) if karsi else "ölçülen karşı bulgu yok") + ".", *k0)
    B.cikarim("Gerçekleşmesini engelleyecek koşul: " + ENGEL[kok(t)], *k0)
    if o := next((y for y in L if kok(y["tur"]) != kok(t) and y["tur"] != "diger"), None):
        F = sn.ayiran(K, R, t, o["tur"], ilk)
        if F:
            k, X = next(iter(F.items()))
            B.veri(f"“{o['ad']}” senaryosundan en çok ayıran ölçü, dönemin başında: " + _oncu_soz(k, X).replace("(grup / ötekiler)", "(bu senaryo / öteki)") + ".", *k0)


# --- 3. vadeye göre ------------------------------------------------------------------------------------

def _yerel_gun(D: Defter, G: dict, g: str) -> tuple[str, list[str], str]:
    """1–3. günün yerel fiziği: (veri sözü, kanıtlar, çıkarım)."""
    P, ids, islak, kar, yag, deniz, t = [], [], [], [], [], [], []
    for kod, u in G["urunler"].items():
        r = u["gun"].get(g)
        if not r or not r.get("yagis"):
            continue
        s = f"{a.URUN[kod][2]} yağış {_oran(r['yagis'])}"
        if r.get("kar"):
            s += f", kar {_oran(r['kar'])}"
            kar.append(a.pay(r["kar"]))
        if r.get("t850") is not None:
            s += f", 850 hPa {_n(r['t850'])} °C"
            t.append(r["t850"])
        if r.get("islak") is not None:
            s += f", ıslak termometre {_n(r['islak'])} °C"
            islak.append(r["islak"])
        if r.get("deniz"):
            deniz.append(a.pay(r["deniz"]))
        yag.append(a.pay(r["yagis"]))
        P.append(s)
        ids.append(D.ekle("yerel", "yerel_fizik", "Günlük yağış, sıcaklık ve ıslak termometre", kod, "İstanbul merkez", (g, g), deger=r.get("t850"), birim="°C", uye=r["yagis"], bulgu=s))
    if not P:
        return "", [], ""
    C = []
    if max(yag) < a.GORUNUR:
        C.append("yağış az üyede; belirgin olay yok")
    elif islak:
        w = min(islak)
        if w > WETBULB_SNOW:
            C.append(f"yağış düşerse merkezde yağmur olur: ıslak termometre her modelde {_n(WETBULB_SNOW, 0)} °C'nin üstünde; kar sınırı kabaca {50 * round((w - WETBULB_SNOW) / 6.5 * 20):.0f} m ya da daha yukarıda (6,5 °C/km varsayımı)")
        else:
            C.append("ıslak termometre kar eşiğinde: yağış türünü alt katman ve rakım belirler; yüksek kesim merkezden önce döner")
    if G.get("sst") and t:
        f = G["sst"]["sst"] - min(t)
        C.append(f"deniz ile 850 hPa farkı en çok {_n(f)} °C, " + ("deniz etkisi için aranan" if f >= SEA_EFFECT_DT else "deniz etkisi için aranan") + f" {_n(SEA_EFFECT_DT, 0)} °C'" + ("yi geçiyor" if f >= SEA_EFFECT_DT else "ye ulaşmıyor"))
    elif deniz:
        C.append("deniz etkisi koşulu " + ("en az bir modelde görünür payda" if max(deniz) >= a.GORUNUR else "üyelerin çok azında var"))
    return "; ".join(P), ids, "; ".join(C)


def vade_bolumu(D: Defter, G: dict, K: dict, S: list[dict], P: dict) -> Bolum:
    B, AD, bugun = Bolum("VADEYE GÖRE GÖRÜNÜM"), sn.aileler(K), G["bugun"]
    # 1–3
    B.baslik("1–3. gün: yerel fizik")
    var = False
    for n in range(1, 4):
        g = a.kaydir(bugun, n)
        v, ids, c = _yerel_gun(D, G, g)
        if v:
            var = True
            B.veri(f"{_tarih(g)}: {v}.", *ids)
            B.cikarim(a.buyuk(c) + ".", *ids)
    if not var:
        B.sinir("Bu sabahın İstanbul yerel girdisi yok; 1–3. gün yerel fiziği yazılmadı.")
    else:
        if W := [w for w in G.get("profil") or []]:
            B.veri("Dikey profil (tek GFS koşusu): " + " ".join(f"{w['ad']}: {w['text']}" for w in W[:3]), *[D.ekle("yerel", "profil", "Dikey profil", "profil", "İstanbul", (w["t"], w["t"]), deger=None, bulgu=w["text"], ek=w["t"]) for w in W[:3]])
        else:
            B.sinir("Dikey profil bu girdide yok; inversiyon ya da ılık katman olup olmadığı söylenemez.")
        if (G.get("ivt") or {}).get("blok"):
            B.veri("Nem taşınımı (tek GFS koşusu): " + "; ".join(f"{_aralik(b['start'][:10], b['end'][:10])} en çok {b['value']:.0f} kg/m/s" for b in G["ivt"]["blok"]) + ".")
        if not G.get("sst"):
            B.sinir("Karadeniz su sıcaklığı bu girdide yok; deniz ile üst hava farkı hesaplanmadı.")
        B.sinir("Rakım farkı yalnız dört nokta ve 6,5 °C/km varsayımıyla okunur; mahalle ölçeği çözülmez.")
    # 4–10
    B.baslik("4–10. gün: gün gün sinoptik gelişim")
    E = {ad: {r["gun"]: r for r in dz.eksen_izi(K, ad, dz.gunleri(K, ad, (3, 10)))} for ad in AD}
    onceki = None
    for n in range(4, 11):
        g = a.kaydir(bugun, n)
        X = {ad: P[ad][g] for ad in AD if g in P[ad]}
        if not X:
            B.sinir(f"{_tarih(g)}: iki koşu da kapsamıyor.")
            continue
        c = {ad: r["balkan"][0] / r["balkan"][1] for ad, r in X.items()}
        m = float(np.mean(list(c.values())))
        durum = ("soğuk iki ailede de belirgin" if all(r["var"] for r in X.values()) and len(X) > 1 else f"işaret yalnız {_ve([KISA[ad] for ad, r in X.items() if r['var']])} üyelerinde belirgin" if any(r["var"] for r in X.values()) else "Balkanlar'da belirgin soğuk yok")
        yon = "" if onceki is None else "; soğuk gösteren üye artıyor" if m - onceki >= a.FARK else "; soğuk gösteren üye azalıyor" if onceki - m >= a.FARK else ""
        O = [f"{KISA[ad]} {_boylam(E[ad][g]['oluk'][0])}" for ad in AD if E[ad].get(g) and E[ad][g]["oluk"]]
        T = [f"{KISA[ad]} {_yuz(dz.blokaj(K, ad, [g])['avrupa'])}" for ad in X]
        s = f"{_tarih(g)}: {durum}{yon}. Balkan soğuğu " + ", ".join(f"{KISA[ad]} {_oran((r['balkan'][0], r['balkan'][1]))}" for ad, r in X.items()) + (f"; oluk {', '.join(O)}" if O else "") + f"; Avrupa blokajı {', '.join(T)}"
        ids = [D.alan(ad, "gunluk", f"{KISA[ad]} {_tarih(g)}: Balkan soğuğu ve alçak yükseklik gösteren üyeler", (g, g), deger={k: r[k][:2] for k in sn.GOSTERGE}, birim="üye", uye=[r["balkan"][0], r["balkan"][1]], bolge="Balkanlar") for ad, r in X.items()]
        Y = [(kod, u["gun"][g]) for kod, u in G["urunler"].items() if (u["gun"].get(g) or {}).get("kar")]
        if Y:
            s += "; İstanbul'da yağış " + ", ".join(f"{a.URUN[kod][2]} {_oran(r['yagis'])}" for kod, r in Y if r.get("yagis")) + ", kar " + ", ".join(f"{a.URUN[kod][2]} {_oran(r['kar'])}" for kod, r in Y)
            ids += [D.ekle("yerel", "kar", a.KONU["kar"][1], kod, "İstanbul", (g, g), deger=a.pay(r["kar"]), birim="günlük üye payı", uye=r["kar"], gun=g, bulgu=f"{a.URUN[kod][2]} {_oran(r['kar'])}", ek="gun") for kod, r in Y]
        B.veri(s + ".", *ids)
        onceki = m
    # 11–17
    B.baslik("11–17. gün: bölgesel senaryolar ve model ayrışması")
    son = K["bilgi"]["urun"]["ifs"]["gun"][-1] if "ifs" in AD else None
    x = (11, 17)
    G17 = dz.gunleri(K, "gefs", x) if "gefs" in AD else []
    if G17:
        R = {k: dz.isaret(K, "gefs", k, G17) for k in ("balkan", "oluk", "sirt", "rusya")}
        soz = lambda k, r: f"{ {'balkan': 'Balkan 850 hPa sıcaklığı', 'oluk': 'Türkiye–Balkan 500 hPa yüksekliği', 'sirt': 'Britanya–Norveç yüksekliği', 'rusya': 'Batı Rusya 850 hPa sıcaklığı'}[k]} {_s(r['ort'], 0 if k in ('oluk', 'sirt') else 1)} {'m' if k in ('oluk', 'sirt') else '°C'}" + (" (belirgin)" if r["belirgin"] else "")
        ids = [D.alan("gefs", k, "GEFS " + soz(k, r), (G17[0], G17[-1]), deger=r["ort"], birim="m ya da °C", uye=[r["n"], r["n"]], ek="11-17") for k, r in R.items() if r]
        B.veri("GEFS ortalaması, normalden sapma: " + "; ".join(soz(k, r) for k, r in R.items() if r) + ".", *ids)
        ic = [s for s in S if a.ortak(s["ilk"], s["son"], a.kaydir(bugun, 11), a.kaydir(bugun, 17))]
        B.cikarim((f"Bu aralığa giren sistem: {_ve(['S' + str(s['id']) for s in ic])}; senaryoları yukarıda." if ic else "Üyelerde ölçütü geçen ortak bir dönem yok; ayrı üyelerdeki soğuklar aynı tarihte toplanmıyor.") , *ids)
    if son:
        B.sinir(f"ECMWF üyeleri {_tarih(son)} gününde bitiyor; sonrası için iki aile karşılaştırılamaz. Sınanmış bölgesel beceri 14. günde bitiyor.")
    # 18–31 ve 32–35
    Z = dz.degisim_pencereleri(K)
    H = {w["start"]: w for w in (G.get("hareket") or {}).get("haftalar", [])}
    ADI = {k: v[0] for k, v in sn.ONCU.items()} | {"balkan": "Balkanlar'da 850 hPa sıcaklığı", "oluk": "Türkiye–Balkan 500 hPa yüksekliği", "ncp": "Kuzey Denizi–Hazar 500 hPa farkı"}
    BIR = lambda k: {"balkan": "°C", "rusya": "°C", "azor": "hPa", "izlanda": "hPa", "sibirya": "hPa"}.get(k, "m")
    for x, z in zip(dz.BANT[3:], Z):
        B.baslik({18: "18–24. gün: büyük ölçekli düzen", 25: "25–31. gün: büyük ölçekli düzen", 32: "32–35. gün: yalnız öncü işaret"}[x[0]])
        g = z["sonra"]
        if z["olcu"]:
            i = [D.alan("gefs", k, f"GEFS {ADI[k]}, önceki döneme göre {_s(v[0])} {BIR(k)} (±{_n(v[1])})", tuple(g), deger=v[0], birim=BIR(k), uye=v[2:], ek="pencere") for k, v in z["olcu"].items()]
            B.veri(f"Önceki döneme göre belirgin değişen ölçüler (GEFS, {_aralik(*g)}): " + "; ".join(f"{ADI[k]} {_s(v[0], 0 if BIR(k) == 'm' else 1)} {BIR(k)}, {_oran(v[2:])} üye aynı yönde" for k, v in z["olcu"].items()) + ".", *i)
            B.cikarim("Olası bir düzen değişimi penceresi; tarihi ve İstanbul'a etkisi söylenemez.", *i)
        else:
            B.veri(f"GEFS'te {_aralik(*g)} için önceki döneme göre belirgin değişen büyük ölçekli ölçü yok.")
        if x[0] < 32:
            for w in H.values():
                if any(i["p"] - i["hep"] >= a.FARK for i in w["isaret"]) and a.ortak(w["start"], w["end"], *g) >= 4:
                    B.veri(f"35 günlük GEFS'in mevcut haftalık işaretleri, {w['ad']}: " + ", ".join(f"{a.ISARET[i['k']][0]} üyelerin {_yuz(i['p'])} kadarında (olağanı {_yuz(i['hep'])})" for i in w["isaret"] if i["p"] - i["hep"] >= a.FARK) + ".",
                           *[D.ekle("kıtasal", "hareket_" + i["k"], a.ISARET[i["k"]][0], "gefs35", a.ISARET_OLCEK[i["k"]][1], (w["start"], w["end"]), deger=i["p"], birim="üye payı", bulgu=f"olağanı {_yuz(i['hep'])}") for i in w["isaret"] if i["p"] - i["hep"] >= a.FARK])
        if z["eksik"]:
            B.sinir(f"Kapsanmayan gün: GEFS koşusu {_tarih(g[-1])} gününde bitiyor; {_aralik(a.kaydir(g[-1], 1), a.kaydir(bugun, x[1]))} için veri yok.")
    B.sinir("15–35. günler için sınanmış bölgesel beceri yok; buradaki işaretlerden kesin hava tahmini çıkarılmaz.")
    if W := [w for w in G.get("ec46") or [] if w.get("t_anom") is not None]:
        B.veri("EC46 haftalık ortalaması, İstanbul'da 2 m sıcaklığın sapması: " + "; ".join(f"{_aralik(w['start'], w['end'])} {_s(w['t_anom'])} °C" for w in W) + ".", *[D.ekle("yerel", "ec46", "EC46 2 m sıcaklık sapması", "ec46", "İstanbul", (w["start"], w["end"]), deger=round(w["t_anom"], 1), birim="°C", bulgu="haftalık topluluk ortalaması") for w in W])
        B.sinir("EC46 satırı yer sıcaklığının haftalık ortalamasıdır; 850 hPa ya da 500 hPa göstergeleriyle eş sayılmadı, senaryolara oy vermedi. EC46 ile ECMWF üyeleri aynı ailedir.")
    return B


# --- 4. ayrışma, değişim, etki, izleme, sınırlar --------------------------------------------------------

def _olcu_soz(k: str, x, y, adlar) -> str:
    ad, b = (hf.OLCU | {"balkan": ("Balkanlar'da 850 hPa sıcaklığı", "°C"), "oluk": ("Türkiye–Balkan 500 hPa yüksekliği", "m")})[k]
    f = lambda v: _yuz(v) if b == "üye payı" else f"{_boylam(v)}" if k == "eksen" else f"{_s(v, 0 if b == 'm' else 1)} {b}"
    return f"{ad} {adlar[0]} {f(x)}, {adlar[1]} {f(y)}"


FARK_ANLAM = {"tm_avrupa": "blokajı daha sık kuran aile kuzeyli akışı daha uzun sürdürür", "sirt": "kuzeybatıdaki sırt ne kadar güçlüyse soğuk o kadar güneye iner", "blok": "İskandinavya'daki yükseklik soğuğun doğulu mu kuzeyli mi geleceğini değiştirir",
              "eksen": "oluğun boylamı soğuğun İtalya'ya, Marmara'ya ya da Kafkasya'ya yönelmesini ayırır", "jet": "jetin hangi kolda olduğu Atlantik havasının ne kadar güneyden geçeceğini belirler", "rusya": "rezerv ne kadar soğuksa kuzeydoğulu akış o kadar etkili olur",
              "balkan": "soğuğun Balkanlar'a ne kadar indiği doğrudan ayrılıyor", "oluk": "oluğun derinliği yağış ve soğuk ilerlemesini etkiler", "gronland": "Grönland'daki yükseklik Atlantik akışının kolunu değiştirir", "ural": "Ural'daki sırt soğuğu batıya yönlendirir",
              "izlanda": "İzlanda çevresindeki basınç Atlantik batılılarının gücünü değiştirir", "azor": "Azor yükseğinin gücü batılı akışı ve sırtın yerini etkiler", "sibirya": "Sibirya yükseğinin gücü doğudaki soğuk rezervi etkiler"}


def ayrisma_bolumu(D: Defter, G: dict, K: dict, S: list[dict]) -> Bolum:
    B, bugun = Bolum("MODELLERİN ANLAŞMAZLIK NEDENLERİ"), G["bugun"]
    if len(sn.aileler(K)) < 2:
        B.sinir("Tek aile ölçülebildi; model karşılaştırması yapılmadı.")
        return B
    T = [(f"S{s['id']}, {d['k']} ({_aralik(d['ilk'], d['son'])})", d["ilk"], d["son"]) for s in S for d in s["donem"]] or [(f"4–10. gün ({_aralik(a.kaydir(bugun, 4), a.kaydir(bugun, 10))})", a.kaydir(bugun, 4), a.kaydir(bugun, 10)), (f"11. gün ile ECMWF'in son günü arası", a.kaydir(bugun, 11), a.kaydir(bugun, 15))]
    for ad, x, y in T:
        F = dz.aile_farki(K, x, y)
        if not F:
            B.veri(f"{ad}: iki aile büyük ölçekli ölçülerde belirgin ayrılmıyor.")
            continue
        L = list(F.items())[:3]
        i = [D.alan(q, k, f"{KISA[q]} {k}, {ad}", (x, y), deger=v[j], birim="ölçünün kendi birimi", ek=("fark", x, k)) for k, v in L for j, q in enumerate(("gefs", "ifs"))]
        B.veri(f"{ad}: " + "; ".join(_olcu_soz(k, v[0], v[1], ("GEFS", "ECMWF")) for k, v in L) + ".", *i)
        B.cikarim("Neden önemli: " + "; ".join(FARK_ANLAM[k] for k, _ in L[:2]) + ".", *i)
    for s in S:
        g, k = None, 0
        for h in a.gunler(max(s["ilk"], bugun), s["son"]):
            p, q = (((G["urunler"].get(m) or {}).get("gun", {}).get(h) or {}).get("kar") for m in ("gefs16", "ifs_ens"))
            if p and q and abs(a.pay(p) - a.pay(q)) > k:
                g, k = h, abs(a.pay(p) - a.pay(q))
        if g and k >= a.FARK:
            u = {m: G["urunler"][m]["gun"][g] for m in ("gefs16", "ifs_ens")}
            N = "; ".join(f"{a.URUN[m][2]} {_oran(r['kar'])}" + (f" ({', '.join(f'{sentez35.NOKTA[n]} {v[0]}' for n, v in r['kar_nokta'].items() if v)})" if r.get("kar_nokta") else "") for m, r in u.items())
            B.veri(f"S{s['id']} içinde İstanbul kar eşiğinin en çok ayrıldığı gün {_tarih(g)}: {N}. GEFS 0,5°, ECMWF 0,25° hücre okur; tek noktadan gelen fark şehir geneline yayılmaz.",
                   *[D.ekle("yerel", "kar", a.KONU["kar"][1], m, "İstanbul", (g, g), deger=a.pay(r["kar"]), birim="günlük üye payı", uye=r["kar"], gun=g, bulgu=f"{a.URUN[m][2]} {_oran(r['kar'])}", ek="gun") for m, r in u.items()])
    B.sinir("GEFS koşusu 00 UTC'de, ECMWF daha sonra başlıyor; farkın bir bölümü başlangıç saatinden gelebilir. Yayılım ve yöntem de ayrıdır. Burada yalnız ölçülen ayrılık yazıldı.")
    return B


def _yonu(k: str, R: dict) -> str:
    y = {v[1] > v[0] for v in R.values()}
    return "iki ailede ters yönde değişti" if len(y) > 1 else {"eksen": ("doğuya kaydı", "batıya kaydı")}.get(k, ("arttı", "azaldı"))[0 if y == {True} else 1]


HAL = {"yeni": "ilk kez görüldü", "görüldü": "sürüyor", "ölçülemedi": "bugün ölçülemedi; zayıflama sayılmadı", "görülmedi": "aynı günler ölçüldü ama ölçüt geçilmedi; bir sabah daha görülmezse kapanır", "kapandı": "iki sabah üst üste görülmedi, kapandı",
       "birleşti": "bugünkü daha uzun bir sistemin içinde kaldı", "geçti": "dönemi geride kaldı", "son günü": "son günü; ölçüt art arda iki gün istediği için yeniden sınanamadı, zayıflama sayılmadı", "yeniden ortaya çıktı": "kapandıktan sonra aynı tarih ve desenle geri geldi; aynı kimlikle sürüyor"}


def degisim_bolumu(D: Defter, G: dict, K: dict, H0: dict | None, satir: list[dict]) -> Bolum:
    B = Bolum("DÜNDEN DEĞİŞENLER")
    if not H0 or not H0.get("gun"):
        B.sinir("Önceki sabahın kaydı yok; bu ilk kayıttır, karşılaştırma yapılmadı.")
        return B
    if a.kaydir(H0["gun"], 1) != G["bugun"]:
        B.sinir(f"Son kayıt {_tarih(H0['gun'])} sabahına ait, dün değil; karşılaştırma o sabahladır.")
    if not satir:
        B.veri("İki sabahta da ölçütü geçen sistem yok.")
    for x in satir:
        s = f"S{x['id']} ({_aralik(x['ilk'], x['son'])}): {HAL[x['hal']]}"
        if x["hal"] == "görüldü":
            k = x["kayma"]
            t = [f"{n} {abs(v)} gün {'ileri' if v > 0 else 'geri'} kaydı" for n, v in zip(("başlangıç", "bitiş", "en belirgin gün"), k) if v]
            s += "; " + (_ve(t) if t else "tarihleri değişmedi")
        if x["hal"] == "yeni" and x.get("yakin"):
            s += f"; tarihi {_ve(['S' + str(i) for i in x['yakin']])} ile örtüşüyor ama deseni ya da tarihi eşleşmedi, süreklilik yazılmadı"
        if y := x.get("ayrilan"):
            s += f"; dün S{y['id']} içinde tek dönemdi, araya ölçütü geçmeyen günler girdi, oradan ayrıldı"
        if x["hal"] == "birleşti":
            s += f" (S{x['bag']})"
        if x["hal"] == "ölçülemedi":
            s += " (" + "; ".join(f"{KISA[q]} {n}" for q, n in x["eksik"].items()) + ")"
        B.veri(s + ".", bas=True)
        C = x.get("degisim") or {}
        P, yon = [], set()
        for q, r in C.items():
            if "neden" in r:
                P.append(f"{KISA[q]} karşılaştırılamadı ({r['neden']})")
                continue
            P.append(f"{KISA[q]} Balkan soğuğu {_yuz(r['balkan'][0])} → {_yuz(r['balkan'][1])} ({r['balkan'][2]}), alçak yükseklik {_yuz(r['oluk'][0])} → {_yuz(r['oluk'][1])} ({r['oluk'][2]})")
            yon |= {r[k][2] for k in sn.GOSTERGE} - {"benzer"}
        if P:
            B.veri("Aynı günlerde günlük üye payının ortalaması, dün → bugün: " + "; ".join(P) + ".",
                   *[D.alan(q, "revizyon", f"{KISA[q]} S{x['id']} dünden bugüne", tuple(r["gun"]), deger={k: r[k][:2] for k in sn.GOSTERGE}, birim="üye payı", ek=("rev", x["id"])) for q, r in C.items() if "neden" not in r])
        if x.get("gecis"):
            B.veri(f"Öne geçen senaryo değişti: {x['gecis']}.")
        N = x.get("neden") or {}
        if N:
            L = sorted(N.items(), key=lambda z: (-len(z[1]), -max(abs(v[1] - v[0]) / v[2] for v in z[1].values())))[:3]
            B.veri("Aynı günlerde birlikte değişen düzen ölçüleri, dün → bugün: " + "; ".join(", ".join(f"{KISA[q]} " + _olcu_soz(k, v[0], v[1], ("dün", "bugün")) for q, v in R.items()) for k, R in L) + ".")
            if yon and x["hal"] in ("görüldü", "görülmedi", "kapandı"):
                w = "güçlenme" if yon == {"arttı"} else "zayıflama" if yon == {"azaldı"} else None
                if w:
                    B.cikarim(f"Bu {w} şu değişimlerle birlikte geliyor: " + "; ".join(f"{hf.OLCU[k][0]} {_yonu(k, R)} ({FARK_ANLAM[k]})" for k, R in L[:2]) + ". Birlikte değişme neden kanıtı değildir.")
        elif yon and C:
            B.sinir("Destek değişti ama öncü ölçülerde hatasını aşan bir değişim yok; meteorolojik nedeni söylenemedi.")
    B.sinir("Üyeler koşular arasında eşleştirilmez; yalnız aynı geçerli günlerin payı karşılaştırılır.")
    return B


def kar_zirve(G: dict) -> list[tuple]:
    """Her modelde İstanbul kar eşiğinin en yüksek günlük üye payı: (söz, kod, gün, [k, n])."""
    return [(f"{a.URUN[kod][2]} {_oran(r)} ({_tarih(h)})", kod, h, r) for kod, u in G["urunler"].items() if (L := [(h, q["kar"]) for h, q in u["gun"].items() if q.get("kar") and h > G["bugun"]]) for h, r in [max(L, key=lambda q: a.pay(q[1]))]]


def etki_bolumu(D: Defter, G: dict, K: dict, S: list[dict]) -> Bolum:
    B, bugun = Bolum("TÜRKİYE VE İSTANBUL'A OLASI ETKİLER"), G["bugun"]
    for s in S:
        for d in s["donem"]:
            if not d["senaryo"]:
                continue
            x = d["senaryo"][0]
            g = sn.gelisim(K, d["R"], x["tur"], d["ilk"], d["son"])
            t = {b: float(np.mean([min(r["t"][b] for r in q["gun"]) for q in g.values()])) for b in sn.BOLGELER}
            sira = sorted(t, key=t.get)
            B.cikarim(f"S{s['id']}, {d['k']}: {'ana' if d['hal'] in ('önde', 'tek senaryo') else 'üye payı en büyük'} senaryoda soğuk en çok {_ve([f'{b} ({_s(t[b])} °C)' for b in sira[:2]])} üzerinde, en az {sira[-1]} ({_s(t[sira[-1]])} °C) üzerinde. " + ETKI[kok(x["tur"])], *s.get("_k", []))
        Y = []
        for kod, u in G["urunler"].items():
            L = [(h, r) for h in a.gunler(max(s["ilk"], bugun), s["son"]) if (r := (u["gun"].get(h) or {}).get("kar"))]
            if L:
                h, r = max(L, key=lambda q: a.pay(q[1]))
                Y.append((f"{a.URUN[kod][2]} {_oran(r)} ({_tarih(h)})" if r[0] else f"{a.URUN[kod][2]} hiçbir gün yok",
                          D.ekle("yerel", "kar_zirve", a.KONU["kar"][1], kod, "İstanbul", (L[0][0], L[-1][0]), deger=a.pay(r), birim="günlük üye payı", uye=r, gun=h, bulgu=f"{a.URUN[kod][2]} {_oran(r)}", ek=s["id"])))
        if Y:
            B.veri(f"S{s['id']} günlerinde İstanbul'un dört noktasından birinde 1 cm kar, her modelin kendi en yüksek günü: " + "; ".join(y for y, _ in Y) + ".", *[i for _, i in Y])
    if S:
        B.sinir("Kar sayıları model sonucudur, doğrulanmış olasılık değildir; soğuğun gelmesi tek başına kar demek değildir, yağışın soğuk saatlere denk gelmesi gerekir.")
        return B
    t = {}
    for ad in sn.aileler(K):
        ix = [sn._ix(K, ad)[g] for g in dz.gunleri(K, ad, (4, 10))]
        T = sn.bolge(K, ad, "t")[:, ix].mean((0, 1))
        for b, q in sn.BOLGELER.items():
            t.setdefault(b, {})[ad] = float(sn.yerde(T, *q))
    i = [D.alan(ad, "bolge_t", f"{KISA[ad]} bölgelerde 850 hPa sapması, 4–10. gün", (a.kaydir(bugun, 4), a.kaydir(bugun, 10)), deger={b: round(v[ad], 1) for b, v in t.items()}, birim="°C", bolge="Türkiye") for ad in sn.aileler(K)]
    B.veri("4–10. gün 850 hPa sapması: " + "; ".join(f"{b} " + ", ".join(f"{KISA[ad]} {_s(x)}" for ad, x in v.items()) + " °C" for b, v in t.items()) + ".", *i)
    o = np.mean([x for v in t.values() for x in v.values()])
    B.cikarim("4–10. günlerde Türkiye genelinde üst hava " + ("mevsim normalinden ılık" if o >= 1 else "mevsim normalinden serin" if o <= -1 else "mevsim normaline yakın") + "; bu düzende yaygın kar için gereken soğuk hava kütlesi görünmüyor. Olağan kış yağışı olabilir.", *i)
    Y = kar_zirve(G)
    if Y:
        B.veri("İstanbul'da kar eşiğinin en yüksek günlük üye payı: " + "; ".join(y[0] for y in Y) + ". Ortak bir sisteme bağlanmadı.", *[D.ekle("yerel", "kar", a.KONU["kar"][1], kod, "İstanbul", (h, h), deger=a.pay(r), birim="günlük üye payı", uye=r, gun=h, bulgu=f"{_oran(r)}", ek="gun") for _, kod, h, r in Y])
        if any(a.pay(r) >= a.GORUNUR for *_, r in Y):
            B.sinir("Bu kar işareti bölgesel ölçütü geçen bir soğuğa bağlanamadı; görmezden gelinmedi, sonraki analizde izlenecek.")
    return B


def izleme_bolumu(D: Defter, G: dict, K: dict, S: list[dict], P: dict) -> tuple[Bolum, str]:
    """(bölüm, özetin son cümlesi için tek satır)."""
    B, bugun, kisa = Bolum("BİR SONRAKİ ANALİZDE İZLENECEKLER"), G["bugun"], ""
    yarin = K["bilgi"]["urun"]["ifs"]["gun"][-1] if "ifs" in sn.aileler(K) else None
    for s in S:
        A = s["aileler"]
        if yarin and (yok := [q for q, r in A.items() if q == "ifs" and r["hal"] == "ölçemiyor"]) or yarin and s["son"] > yarin:
            g = max(s["ilk"], a.kaydir(yarin, 1))
            t = f"S{s['id']}: ECMWF {_tarih(g)} ve sonrasını henüz görmüyor. Ufku her gün bir gün uzuyor; o günler girdikçe GEFS'in gösterdiği devam desteklenecek mi?"
            B.veri(t, *s.get("_k", []))
        if tek := [q for q, r in A.items() if r["hal"] == "göstermiyor"]:
            t = f"S{s['id']}: {_ve([KISA[q] for q in tek])} aynı günlerde işareti kuracak mı, yoksa gösteren aile de bırakacak mı?"
            B.veri(t, *s.get("_k", []))
            kisa = kisa or t
        for d in s["donem"]:
            L = d["senaryo"]
            if len(L) > 1:
                o = next((y for y in L[1:] if kok(y["tur"]) != kok(L[0]["tur"]) and y["tur"] != "diger"), L[1])
                F = sn.ayiran(K, d["R"], L[0]["tur"], o["tur"], d["ilk"])
                k = next(iter(F), None)
                t = f"S{s['id']}, {d['k']}: “{L[0]['ad']}” ile “{o['ad']}” arasında üyeler hangi yana kayacak?" + (f" Ayıran ölçü: {sn.ONCU[k][0]}, {_aralik(a.kaydir(d['ilk'], -1), a.kaydir(d['ilk'], 1))} günlerinde." if k else " Bu iki grubu dönemin başında ayıran bir ölçü bulunmadı.")
                B.veri(t, *s.get("_k", []))
                kisa = kisa or t
            elif L:
                Q = _varis(d["R"], L[0]["tur"], d["ilk"])
                t = f"S{s['id']}, {d['k']}: soğuğun varış günü " + (_ve(sorted({_tarih(q[1]) for q in Q.values()})) if Q else "") + " olarak kalacak mı ve İstanbul'da yağış soğuk saatlere denk gelecek mi?"
                B.veri(t, *s.get("_k", []))
                kisa = kisa or t
    if not S:
        ad, g, k = max(((ad, g, k) for ad, X in P.items() for g in X for k in sn.GOSTERGE if (a.g(g) - a.g(bugun)).days <= sn.SENARYO_UFUK), key=lambda q: P[q[0]][q[1]][q[2]][0] / P[q[0]][q[1]][q[2]][1])
        r = P[ad][g][k]
        kisa = f"{_tarih(g)} çevresinde {KISA[ad]} üyelerinin {_oran((r[0], r[1]))} kadarında görülen {'Balkan soğuğu' if k == 'balkan' else 'alçak yükseklik'} iki aileye yayılacak mı?"
        Y = [y for y in kar_zirve(G) if a.pay(y[3]) >= a.GORUNUR]
        B.veri(kisa)
        if Y:
            B.veri("İstanbul kar işareti ayrı bir koşuda da sürecek mi: " + "; ".join(y[0] for y in Y) + "?")
        B.veri("Britanya–Norveç üzerinde sırt yükselip batılı akışı kesecek mi? Kesmezse ılık düzen sürer.")
    if W := [x for x in dz.degisim_pencereleri(K) if x["olcu"]]:
        B.veri(f"{_aralik(*W[0]['sonra'])} dönemindeki büyük ölçekli değişim yarınki GEFS koşusunda aynı ölçülerde ve aynı yönde kalacak mı?")
    return B, kisa


def sinir_bolumu(D: Defter, G: dict, K: dict) -> Bolum:
    B, bugun = Bolum("BELİRSİZLİK VE VERİ EKSİKLERİ"), G["bugun"]
    for ad in al.AILE:
        u = K["bilgi"]["urun"].get(ad)
        if not u:
            B.sinir(f"{KISA[ad]} üye alanları bu sabah yok.")
            continue
        g = K[f"{ad}_gecerli"]
        B.veri(f"{KISA[ad]}: {a.an(u['kosu']):%d.%m %H.%M} UTC koşusu, {len(u['uye'])} üye, {_aralik(max(u['gun'][0], bugun), u['gun'][-1])}, günde bir an (00 UTC); eksik üye-gün {int((~g).sum())}.")
    son = max(u["gun"][-1] for u in K["bilgi"]["urun"].values())
    if son < a.kaydir(bugun, a.UFUK):
        B.sinir(f"Hiçbir kaynağın kapsamadığı günler: {_aralik(a.kaydir(son, 1), a.kaydir(bugun, a.UFUK))}.")
    yok = [v[2] for k, v in a.URUN.items() if k not in G["urunler"]]
    if G.get("_yok"):
        B.sinir("Bu sabahın 35 günlük rapor girdisi yok: yerel fizik, endeksler ve İstanbul sonuçları yazılmadı.")
    elif yok:
        B.sinir(f"İstanbul sonuçları bulunmayan model: {_ve(yok)}.")
    if G.get("yeniden_kurulan"):
        B.sinir("Rapor girdisi o sabah canlı alınmadı, kesim anına kadar yayımlanmış dosyalardan sonradan kuruldu.")
    B.sinir("GEM ve AIFS'in büyük ölçekli alanları okunmuyor; iki aile dışında düzen görüşü yok. AIFS, EC46 ve ECMWF üyeleri tek aile sayılır.")
    B.sinir("2,5° ızgara küçük Akdeniz siklonlarını ve Boğaz ölçeğini göstermez. Jet 500 hPa'dan okunan vekildir. Akış çizgisi anlık alandandır, hava parçasının gerçek yolu değildir.")
    B.sinir("Ölçütler (−1 sd, iki standart hata, onda bir üye, 5 hPa siklon ayrıklığı) anlatım sınırıdır; bu motorun geçmiş başarısı sınanmadı. Hiçbir senaryoya yüzde verilmedi.")
    return B


# --- özet ----------------------------------------------------------------------------------------------

def ozet(G: dict, K: dict, S: list[dict], P: dict, satir: list[dict], izle: str) -> list[str]:
    yakin = [s for s in S if s["donem"] and s["donem"][0]["senaryo"]]
    if not yakin:
        r = {ad: dz.isaret(K, ad, "balkan", dz.gunleri(K, ad, (4, 10))) for ad in sn.aileler(K)}
        m = [x["ort"] for x in r.values() if x]
        nasil = "normalinden ılık" if m and min(m) >= 1 else "normalinden soğuk" if m and max(m) <= -1 else "normaline yakın"
        kay = next((x for x in satir if x["hal"] in ("görülmedi", "kapandı")), None)
        Y = kar_zirve(G)
        var, az = ([y for y in Y if (a.pay(y[3]) >= a.GORUNUR) == q] for q in (True, False))
        L = ["Önümüzdeki 17 günde hiçbir model ailesinde bölgesel soğuk ya da alçak yükseklik ölçütünü geçen bir sistem yok" + (f"; ancak İstanbul'da kar eşiği {_ve([y[0] for y in var])} üyede geçiliyor" + (f", {_ve([a.URUN[y[1]][2] for y in az])} aynı ölçüde göstermiyor" if az else "") if var else "") + (f"; uzakta {_ve([_aralik(s['ilk'], s['son']) for s in S])} yalnız değişim penceresi olarak izleniyor." if S else "."),
             f"Balkanlar'da üst hava 4–10. günlerde {nasil} ve kuzeydeki soğuğu Türkiye'ye indirecek bir akış kurulmuyor" + (f"; dün izlenen {_aralik(kay['ilk'], kay['son'])} işareti bugün ölçütü geçmedi." if kay else ".")]
    else:
        s = yakin[0]
        d = s["donem"][0]
        x = d["senaryo"][0]
        A = [KISA[q] for q, r in s["aileler"].items() if r["hal"] == "gösteriyor"]
        L = [f"{_aralik(s['ilk'], s['son'])} arasında Balkanlar ve Türkiye'yi ilgilendiren bir {'soğuk' if 'balkan' in s['gosterge'] else 'alçak yükseklik'} dönemi izleniyor; {_ve(A)} {'gösteriyor' if len(A) == 1 else 'birlikte gösteriyor'}.",
             (f"Ana senaryo “{x['ad']}”: " if d["hal"] in ("önde", "tek senaryo") else f"Ana senaryo seçilmedi; en çok üyede “{x['ad']}” var: ") + ", ".join(f"{KISA[q]} {_oran(v)}" for q, v in x["uye"].items()) + " üye; soğuğun gelmesi İstanbul'da kar yağacağı anlamına gelmez."]
    soru = re.sub(r"^S\d+(, \w+)?: ", "", izle)
    return [*L, "Sonraki analizin yanıtlaması gereken soru: " + (soru or "aynı işaret sürüyor mu?")]


def analiz(G: dict | None, K: dict, H: dict | None = None) -> tuple[dict, dict]:
    """(rapor, yarına taşınacak hafıza). Aynı girdi hep aynı sonucu verir; G ve H değişmez."""
    G = _uygun(G, K)
    D, P = Defter(G, K), sn.paylar(K)
    S = hazirla(G, K, P)
    H2, satir = hf.ilerlet(H, K, S, P)
    kimlik = {(o["iz"][-1]["ilk"], o["iz"][-1]["son"]): o["id"] for o in H2["sistem"] if o["iz"] and o["iz"][-1]["gun"] == G["bugun"]}
    for s in S:                                                # aynı gün ikinci kez kurulan raporda kimlik kayıttan okunur
        s.setdefault("id", kimlik.get((s["ilk"], s["son"])))
    for s in S:                                                # dönemi ikinci çalıştırmada kaydıysa bugünkü kayıtla örtüşen sistemdir
        if s["id"] is None:
            s["id"] = next((o["id"] for (b, e), i in kimlik.items() for o in H2["sistem"] if o["id"] == i and i not in {x["id"] for x in S} and a.ortak(b, e, s["ilk"], s["son"])), None)
    for i, s in enumerate([s for s in S if s["id"] is None]):  # dönemi değişmişse geçici numara: kayda yazılmaz
        s["id"] = H2["sira"] + 1 + i
    gen = genel(D, G, K)
    sis = sistem_bolumu(D, G, K, S, P, H2)
    izl, kisa = izleme_bolumu(D, G, K, S, P)
    H0 = H if H and H.get("gun") and H["gun"] < G["bugun"] else None
    BL = [gen, sis, senaryo_bolumu(D, G, K, S), vade_bolumu(D, G, K, S, P), ayrisma_bolumu(D, G, K, S), degisim_bolumu(D, G, K, H0, satir), etki_bolumu(D, G, K, S), izl, sinir_bolumu(D, G, K)]
    soy = lambda s: {k: v for k, v in s.items() if k not in ("donem", "desen", "_k")} | {"donem": [{k: v for k, v in d.items() if k != "R"} | {"uyeler": {ad: r.get("tur") or {"neden": r["neden"]} for ad, r in d["R"].items()}} for d in s["donem"]]}
    A = {"sema": SEMA, "gun": G["bugun"], "kesim": G["kesim"], "alan_kesim": K["bilgi"]["kesim"], "yeniden_kurulan": G.get("yeniden_kurulan"), "ozet": ozet(G, K, S, P, satir, kisa), "sistemler": [soy(s) for s in S], "degisim": satir,
         "bolumler": [{"ad": b.ad, "satirlar": b.L} for b in BL], "kanitlar": D.L}
    return A, H2


IM = {"veri": "•", "çıkarım": "↳ Çıkarım:", "sınır": "◦ Sınır:", "başlık": "—"}


def metin(A: dict, kanit: bool = True) -> str:
    L = [f"35 GÜN ATMOSFER ANALİZİ · {_tarih(A['gun'])} {A['gun'][:4]}", f"Deneme (7F). Veri kesimi {a.an(A['alan_kesim']):%d.%m.%Y %H.%M} UTC. • ölçü ya da model verisi, ↳ fiziksel çıkarım, ◦ söylenemeyen. Köşeli parantez kaynak numarasıdır. °K kuzey, °D doğu, °B batı.", "", "ÖZET", *A["ozet"]]
    for b in A["bolumler"]:
        L += ["", b["ad"]]
        for r in b["satirlar"]:
            k = f" [{', '.join(r['k'][:6])}{' …' if len(r['k']) > 6 else ''}]" if r["k"] else ""
            L.append(f"{IM[r['tur']]} {r['s']}{k}")
    if kanit:
        L += ["", "KAYNAK NUMARALARI"]
        for r in A["kanitlar"]:
            g = r["gecerli"]
            u = f"; {r['uye'][0]}/{r['uye'][1]} üye" if r["uye"] else ""
            z = f"koşu {a.an(r['baslangic']):%d.%m %H} UTC" if r["baslangic"] and "T" in r["baslangic"] else "koşu bildirilmiyor" if r["tur"] != "ölçüm" else "ölçüm"
            L.append(f"{r['id']} {r['bulgu'] or r['ad']}" + (f" (eksik: {r['eksik']})" if r["eksik"] else "") + f" | {r['aile']} | {r['kaynak']}, {z} | {g[0][:10]}" + (f" – {g[1][:10]}" if g[1][:10] != g[0][:10] else "") + u)
    return "\n".join(L)
