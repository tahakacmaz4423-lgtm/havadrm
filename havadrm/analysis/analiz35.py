"""Önümüzdeki 35 günün tek analizi (deneme, 7A): küresel, kıtasal, bölgesel ve yerel bulgular aynı olayın çevresinde toplanır.

Girdi `gunluk35.girdi` çıktısıdır; burada ağ, saat ve disk kullanılmaz: aynı girdi hep aynı sonucu verir. JSON ile telefon metni aynı sonuçtan yazılır.
Bu modül hiçbir kararı değiştirmez. Kar olasılığı, erken takip puanı, model oyu ve bildirim mevcut hesaptan okunur. Her bulguda `rol` yazar:
  karar   mevcut formülün gerçekten kullandığı değer (`karar_yeri`: hangi formül)
  bağlam  raporda açıklama olarak duran değer; hiçbir formüle girmez
Koşul zinciri (geçiş → İstanbul'da soğuma → yağış → ikisi aynı saatte → kar → yerde tutunma) yalnız anlatım içindir, haber üretmez.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import aile, uyari
from .commentary import _aralik, _tarih
from .hareket import AD as ISARET, _say

SEMA = "gunluk35/1"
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
    "sira": ("bölgesel", "Geçişten sonraki 48 saatte İstanbul'da soğuma", KAPI, None),
    "soguma": ("yerel", "İstanbul'da 850 hPa sıcaklığının −8 °C'ye inmesi", IST, None),
    "yagis": ("yerel", "İstanbul'da en az 1 mm yağış", IST, None),
    "birlikte": ("yerel", "Aynı üyede ve aynı saatlerde soğuk ile yağış", IST, None),
    "kuzeyli": ("yerel", "İstanbul'da 850 hPa rüzgârının deniz etkisi yönünde olması", IST, None),
    "deniz": ("yerel", "Karadeniz üzerinden kar bandına uygun koşul", IST, None),
    "kar": ("yerel", "İstanbul'un dört noktasından birinde en az 1 cm kar yağışı", IST, KAR_YERI),
    "birikme": ("yerel", "En az 1 cm karın yerde tutunması (model hesabı)", IST, None),
}
ZINCIR = ("gecis", "soguma", "yagis", "birlikte", "kar", "birikme")
IZLENEN = ("oluk", "blok", "gecis", "sira", "soguma", "yagis", "birlikte", "kar", "birikme")             # dünle karşılaştırılan
KISA_KONU = {"oluk": "Türkiye–Balkan oluğu", "blok": "blokaj", "gecis": "soğuk geçiş", "sira": "geçişten sonra soğuma", "soguma": "İstanbul'da −8 °C", "yagis": "yağış",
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

    def ekle(self, olcek, konu, ad, kod, bolge, gecerli, *, deger=None, birim="", uye=None, gun=None, seri=None, tur="tahmin", karar=None, bulgu="", eksik=None, ek=None) -> str:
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
             "gecerli": list(gecerli), "tur": tur, "rol": "karar" if karar and not eksik else "bağlam", "karar_yeri": karar if not eksik else None,
             "bulgu": "" if eksik else bulgu, "eksik": eksik, "guncel": not eksik and (tur == "ölçüm" or not self.K.eski(kod)),
             "eski_not": None if eksik or tur == "ölçüm" else self.K.eski(kod), "celisen": []}
        self.L.append(r)
        self._var[imza] = r["id"]
        return r["id"]


def urun_kanit(D: Defter, konu: str, a: str, b: str) -> list[str]:
    """Bir konuda her modelin a–b arasındaki en yüksek günlük üye payı. Dönemi kapsamayan model "yok" diye geçer, sıfır sayılmaz."""
    olcek, ad, bolge, karar = KONU[konu]
    out = []
    for kod, u in D.G["urunler"].items():
        X = {d: r[konu] for d in gunler(a, b) if (r := u["gun"].get(d)) and r.get(konu) is not None}
        eksik = None if X else "bu dönem için veri yok" if u.get("alan", {}).get(konu) else "bu modelden bu bilgi okunmuyor"
        if X:
            d = max(X, key=lambda d: (pay(X[d]), -g(d).toordinal()))
            k = f"{len(X)}/{len(gunler(a, b))} gün"
            out.append(D.ekle(olcek, konu, ad, kod, bolge, (min(X), max(X)), deger=round(pay(X[d]), 3), birim="günlük üye payı", uye=X[d], gun=d, seri=X, karar=karar,
                              bulgu=f"{URUN[kod][2]} {X[d][0]}/{X[d][1]} ({_tarih(d)}{'' if len(X) == len(gunler(a, b)) else '; ' + k})"))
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
    out = [i for k in ("balkan_kapi", "kirim_kapi", "gecis") for i in urun_kanit(D, k, kaydir(a, -ONCE), b)]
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


# --- koşul zinciri -----------------------------------------------------------------------------------

def zincir(K: list[dict], a: str, b: str) -> list[dict]:
    """Koşulların her biri yalnız kendi bölgesinin ve a–b aralığının bulgularından okunur. Aynı ailenin modelleri tek görüş olur (paylarının ortalaması)."""
    out = []
    for konu in ZINCIR:
        _, ad, bolge, _ = KONU[konu]
        a0 = kaydir(a, -ONCE) if konu == "gecis" else a
        A: dict[str, dict] = {}
        disarda = []
        for k in K:
            if k["konu"] != konu or k["bolge"] != bolge:
                continue
            X = {d: x for d, x in (k["seri"] or {}).items() if a0 <= d <= b}
            if not X or not k["guncel"]:
                disarda.append({"kaynak": k["kaynak"], "neden": k["eksik"] or k["eski_not"] or "bu dönemi kapsamıyor"})
                continue
            d = max(X, key=lambda d: (pay(X[d]), -g(d).toordinal()))
            A.setdefault(k["aile"], {"urun": []})["urun"].append({"urun": k["urun"], "uye": X[d], "gun": d, "kanit": k["id"]})
        for r in A.values():
            r["pay"] = round(sum(pay(x["uye"]) for x in r["urun"]) / len(r["urun"]), 3)
            r["hal"] = "görüyor" if r["pay"] >= GORUNUR else "zayıf" if r["pay"] else "görmüyor"
        gor, yok = [x for x in A if A[x]["hal"] == "görüyor"], [x for x in A if A[x]["hal"] == "görmüyor"]
        hal = ("belirsiz" if not A else "çelişkili" if gor and yok else "destekli" if len(gor) >= 2 else "tek aile" if gor else "yok" if len(yok) == len(A) else "zayıf")
        out.append({"k": konu, "ad": ad, "bolge": bolge, "gecerli": [a0, b], "hal": hal, "aileler": A, "disarda": disarda,
                    "neden": "" if A else (disarda[0]["neden"] if disarda else "veri yok")})
    return out


def sonuc(Z: list[dict]) -> dict:
    """Kar yağışı ve yerde tutunma ayrı yazılır. Soğuma, yağış ya da kar verisinden biri yoksa kar sonucu belirsiz kalır; geçiş tek başına sonuç vermez."""
    H = {z["k"]: z for z in Z}
    ad = {"soguma": "soğuma", "yagis": "yağış", "kar": "kar"}
    yok = [ad[k] for k in ad if H[k]["hal"] == "belirsiz"]
    if yok:
        gec = " Kapıda geçiş görülmesi bu eksiği kapatmaz." if H["gecis"]["hal"] not in ("belirsiz", "yok") else ""
        kar = {"hal": "belirsiz", "neden": f"İstanbul için {_say(yok)} verisi yok; kar yağıp yağmayacağı çıkarılamadı.{gec}"}
    else:
        kar = {"hal": H["kar"]["hal"], "neden": ""}
    bir = ({"hal": "belirsiz", "neden": "Kar yağışı belirsizken tutunma söylenemez."} if yok else
           {"hal": "belirsiz", "neden": "Tutunma hesabı yok."} if H["birikme"]["hal"] == "belirsiz" else
           {"hal": H["birikme"]["hal"], "neden": "Yalnız model hesabı; zemin sıcaklığı ölçülmüyor."})
    return {"kar": kar, "birikme": bir}


def celiski(K: list[dict]) -> None:
    """Aynı konuda, ortak günlerde biri gören biri hiç görmeyen iki ailenin bulguları birbirine bağlanır."""
    for x in K:
        if x["uye"] and x["guncel"]:
            x["celisen"] = [y["id"] for y in K if y["konu"] == x["konu"] and y["uye"] and y["guncel"] and y["aile"] != x["aile"] and set(x["seri"]) & set(y["seri"])
                            and (pay(x["uye"]) >= GORUNUR and not y["uye"][0] or pay(y["uye"]) >= GORUNUR and not x["uye"][0])]


def incele(D: Defter, a: str, b: str) -> dict:
    ids = {"küresel": kuresel(D, a, b), "kıtasal": kitasal(D, a, b), "bölgesel": bolgesel(D, a, b), "yerel": yerel(D, a, b)}
    T = {k["id"]: k for k in D.L}
    ids = {o: [i for L in ids.values() for i in L if T[i]["olcek"] == o] for o in ids}
    Z = zincir([T[i] for L in ids.values() for i in L], a, b)
    return {"start": a, "end": b, "ad": _aralik(a, b), "olcekler": ids, "kosullar": Z, "sonuc": sonuc(Z), "dilimler": [x["k"] for x in dilimler(D.G["bugun"]) if ortak(x["ilk"], x["son"], a, b)],
            "sessiz": (g(a) - D.K.bugun).days >= SESSIZ}


# --- olaylar -----------------------------------------------------------------------------------------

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
        out.append({"id": o["id"], "durum": o["durum"], "hal": k["hal"], "eslesmeyen_kosu": o.get("kacan", 0), "orta": o["orta"], "lead": k["lead"], "puan": o["iz"][-1][1], "iz": o["iz"], "isaretler": o["p"], "aileler": A,
                    "destek": [x for x in A if A[x]["oy"] == "destek"], "karsi": [x for x in A if A[x]["oy"] == "karşı"], "eksik": [x for x in A if A[x]["oy"] == "eksik"],
                    "bildirim_karari": {"haber": k["haber"], "neden": k["neden"]},
                    "takvim": {"ilk_sinyal_kosu": o["iz"][0][0], "ilk_gorulen_gun": o.get("gor"), "iki_aile": o.get("onay"), "bildirim": o.get("haber")}} | incele(D, a, b))
    # özet, ana soru ve metin en öndeki adayı anlatır: mevcut durum sırası, destekleyen aile, puan, yakınlık
    return sorted(out, key=lambda o: (-uyari.ONEM[o["hal"]], -len(o["destek"]), -o["puan"], o["start"]) if o["takvim"]["bildirim"] is None else (-99, 0, 0, o["start"]))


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
            "olaylar": [{k: o[k] for k in ("id", "start", "end", "orta", "hal", "puan", "isaretler", "takvim")} | {"oy": {a: t["oy"] for a, t in o["aileler"].items()}} for o in A["olaylar"]],
            "pencere": A["inceleme"] and [A["inceleme"]["start"], A["inceleme"]["end"]],
            "urunler": {k: {"kosu": K.bak(k)["baslangic"], "gun": {d: {x: r[x] for x in (*IZLENEN, "t850") if r.get(x) is not None} for d, r in u["gun"].items()}}
                        for k, u in G["urunler"].items() if K.kullanilir(k) and u["gun"]},
            "kaynaklar": {r["ad"]: r["durum"] if erisim(r, G["kesim"])[0] not in ("kesimden sonra", "yok") else "eksik" for r in G["kaynaklar"]}}


def fiziksel(dun: dict, S: dict, a: str, b: str) -> tuple[list[dict], list[str]]:
    """Aynı model, aynı bölge ve iki günde de verisi olan aynı geçerli günler. Modelin biri eksikse o model karşılaştırılmaz."""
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
            a0 = kaydir(a, -ONCE) if konu == "gecis" else a
            O = [d for d in gunler(a0, b) if konu in x["gun"].get(d, {}) and konu in y["gun"].get(d, {})]
            if not O:
                continue
            en = lambda u: max((u["gun"][d][konu] for d in O), key=pay)
            p, q = en(x), en(y)
            f = round(pay(q) - pay(p), 3)
            out.append({"konu": konu, "ad": KONU[konu][1], "bolge": KONU[konu][2], "urun": kod, "aile": aile.KOKEN[kod][0], "gunler": [O[0], O[-1]], "dun": p, "bugun": q, "fark": f,
                        "yon": "arttı" if f >= FARK else "azaldı" if f <= -FARK else "benzer", "ayni_kosu": ayni})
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
        L.append({"id": i, "yeni": x is None, "kayma_gun": k, "hal": [x and x["hal"], y["hal"]], "puan": [x and x["puan"], y["puan"]], "oy": oy_farki(x["oy"], y["oy"]) if x else [], "fiziksel": F,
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

def ana_soru(D: Defter, H: dict | None, OL: list[dict]) -> dict:
    """Üç alt soru: hangi düzen, hangi yol, hangi koşullar birlikte."""
    if not H:
        return {"duzen": "İncelenecek dönem yok; düzen için söz söylenemiyor.", "yol": "Geçiş verisi bir döneme bağlanamadı.", "kosul": [KONU[k][1] for k in ZINCIR]}
    T = {k["id"]: k for k in D.L}
    I = [T[i] for L in H["olcekler"].values() for i in L if T[i]["konu"].startswith("isaret_") and not T[i]["eksik"]]
    O = [T[i] for i in H["olcekler"]["kıtasal"] if T[i]["konu"] in ("oluk", "blok") and T[i]["uye"]]
    parca = [f"{k['bulgu']} [{k['id']}]." for k in sorted(I, key=lambda k: -k["deger"])[:2]] or [f"35 günlük GEFS'te {H['ad']} dönemi için öne çıkan işaret yok."]
    for konu, ad in (("oluk", "Türkiye–Balkan oluğu"), ("blok", "Kuzeyde blokaj")):
        L = [k for k in O if k["konu"] == konu]
        if L:
            parca.append(f"{ad}: " + "; ".join(f"{k['bulgu']} [{k['id']}]" for k in L) + ".")
    B, K, S = ([T[i] for i in H["olcekler"]["bölgesel"] if T[i]["konu"] == k and T[i]["uye"]] for k in ("balkan_kapi", "kirim_kapi", "sira"))
    if not B and not K:
        yol = "Kapı geçişi verisi bu dönem için yok; yol söylenemiyor."
    else:
        o = lambda L: sum(pay(k["uye"]) for k in L) / len(L) if L else 0
        b, k = o(B), o(K)
        yol = (("İki kapıda da geçiş gösteren üye yok." if not b and not k else "Balkan ve Kırım kapıları birbirine yakın; yol ayrılmıyor." if abs(b - k) < .05 else
                f"Üyelerde daha sık görülen kapı {'Balkanlar' if b > k else 'Kırım'}.") +
               " Balkan: " + ("; ".join(f"{x['bulgu']} [{x['id']}]" for x in B) or "veri yok") + ". Kırım: " + ("; ".join(f"{x['bulgu']} [{x['id']}]" for x in K) or "veri yok") + "." +
               (" Geçişten sonraki 48 saatte İstanbul'da soğuma: " + "; ".join(f"{x['bulgu']} [{x['id']}]" for x in S) + "." if S else "") +
               " Bu bir zaman sırasıdır; hava kütlesinin rotası izlenmedi.")
    return {"duzen": " ".join(parca), "yol": yol, "kosul": [KONU[k][1] for k in ZINCIR]}


def _kar_sozu(H: dict) -> str:
    z = next(z for z in H["kosullar"] if z["k"] == "kar")
    s = H["sonuc"]["kar"]
    if s["hal"] == "belirsiz":
        return s["neden"].split(";")[0] + "; kar sonucu belirsiz."
    P = [f"{URUN[x['urun']][2]} {x['uye'][0]}/{x['uye'][1]}" for r in z["aileler"].values() for x in r["urun"]]
    return f"Kar gösteren üye en çok {', '.join(P)}."


def ozet(G: dict, K: Kaynaklar, OL: list[dict], I: dict | None) -> list[str]:
    """En çok üç kısa cümle: ne bekleniyor, ne zaman, asıl belirsizlik."""
    if not K.kullanilir("gefs35") or not G.get("hareket"):
        ilk = "35 günlük izleme verisi alınamadı; uzakta aday olup olmadığı söylenemiyor."
    elif not OL:
        ilk = "Önümüzdeki 35 günde izlemeye alınmış aktif aday yok."
    else:
        o = OL[0]
        kim = f"destekleyen {_say([aile.KISA[a] for a in o['destek']])}" if o["destek"] else "güncel destek yok"
        return [f"{o['ad']} için hava hareketi izleniyor; {kim}" + (", modeller ayrışıyor" if o["karsi"] else ", sinyal zayıflıyor" if o["hal"] == uyari.ZAYIF else "") +
                (f"; toplam {len(OL)} aday var." if len(OL) > 1 else "."), _kar_sozu(o), _belirsizlik(o)]
    if not I:
        return [ilk, "Yakın dönem için de öne çıkan bir tarih seçilemedi."]
    hepsi = I.get("uye") and all(K.kullanilir(k) for k in I["modeller"])
    return [ilk, f"En yakın incelenen dönem {I['ad']}; " + (f"{uye(I['uye'])} kar gösteriyor." if hepsi and I["sonuc"]["kar"]["hal"] != "belirsiz" else kucuk(_kar_sozu(I))), _belirsizlik(I)]


def _belirsizlik(H: dict) -> str:
    Z = {z["k"]: z for z in H["kosullar"]}
    if H["sonuc"]["kar"]["hal"] == "belirsiz":
        return "Temel belirsizlik: İstanbul verisi eksik."
    ad = {"gecis": "soğuk geçişte", "soguma": "İstanbul'daki soğumada", "yagis": "yağışta", "birlikte": "soğuk ile yağışın aynı saate denk gelmesinde", "kar": "karda"}
    A = [k for k in ad if Z[k]["hal"] == "çelişkili"]
    if A:
        return f"Temel belirsizlik: modeller {ad[A[0]]} ayrışıyor."
    tek = [k for k in ("kar", "gecis", "soguma", "yagis", "birlikte") if Z[k]["hal"] == "tek aile"]
    if tek:
        a = next(a for a, r in Z[tek[0]]["aileler"].items() if r["hal"] == "görüyor")
        return f"Temel belirsizlik: {ad[tek[0]]} belirgin sinyal yalnız {aile.KISA[a]} ailesinde."
    zayif = [k for k in ad if Z[k]["hal"] in ("zayıf", "yok")]
    if zayif:
        return f"Temel belirsizlik: {ad[zayif[0]]} hiçbir model ailesi belirgin sinyal vermiyor."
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
    I = incele(D, w["start"], w["end"]) | {"secim": "Olay değildir. 15 günlük tahminde en çok üyenin kar gösterdiği dönem; mevcut karar bölümünden okundu.", "uye": w.get("uye"), "modeller": w.get("modeller") or []} if w and not OL else None
    celiski(D.L)
    H = OL[0] if OL else I
    KL = [r | dict(zip(("erisim", "erisim_not"), erisim(r, G["kesim"]))) for r in G["kaynaklar"]]
    uygunsuz = [r["ad"] for r in KL if r["erisim"] in ("kanıtlanamıyor", "kesimden sonra")]
    tam = not G["eksik_rapor"] and all(K.kullanilir(k) for k in ANA) and bool(G["urunler"].get("gefs16", {}).get("gun"))
    A = {"sema": SEMA, "gun": G["bugun"], "kesim": G["kesim"], "uretim": G["uretim"], "sabah_saati": G["sabah_saati"], "yer": IST, "ufuk": [kaydir(G["bugun"], 1), kaydir(G["bugun"], UFUK)],
         "tam": tam, "yeniden_kurulan": G.get("yeniden_kurulan"), "deneysel": True, "bildirim_uretir": False,
         "aktif_aday": len(OL) if K.kullanilir("gefs35") and G.get("hareket") else None, "ozet": ozet(G, K, OL, I), "ana_soru": ana_soru(D, H, OL), "olaylar": OL, "inceleme": I,
         "olasilik": {"deger": None, "gerekce": f"Bu raporun dönemleri için doğrulanmış geçmiş yok (deneysel kayıt: {gecmis_gun} gün). Üye sayısı gerçekleşme yüzdesi değildir."},
         "takvim": takvim(D, OL), "kanitlar": D.L, "kaynaklar": KL,
         "gecmis_sinavi": {"uygun": not uygunsuz and not G.get("yeniden_kurulan"), "disarida": uygunsuz,
                           "neden": "Rapor sonradan kuruldu." if G.get("yeniden_kurulan") else "Bu girdilerin kesim anında elde olduğu kanıtlanamıyor ya da sonradan yayımlandılar." if uygunsuz else ""},
         "eksikler": [{"kaynak": r["ad"], "neden": r["erisim_not"]} for r in KL if r["erisim"] in ("yok", "kesimden sonra")] +
                     [{"kaynak": r["ad"], "neden": f"{r['durum']}: {r['not']}"} for r in KL if r["durum"] in ("eski", "yedek", "kısmi") and r["erisim"] not in ("yok", "kesimden sonra")]}
    A["satir"] = satir(G, A)
    A["fark"] = fark(dun, A["satir"])
    return A


# --- telefon metni -----------------------------------------------------------------------------------

HAL = {"destekli": "iki aile ya da daha çoğu görüyor", "tek aile": "yalnız bir aile görüyor", "çelişkili": "aileler ayrışıyor", "zayıf": "belirgin değil", "yok": "hiçbir üye göstermiyor", "belirsiz": "belirsiz"}


def _kosul(H: dict) -> list[str]:
    out = []
    for i, z in enumerate(H["kosullar"], 1):
        out.append(f"{i}. {z['ad']}: {HAL[z['hal']]}." + (f" Neden: {z['neden']}." if z["hal"] == "belirsiz" else ""))
        for a, r in z["aileler"].items():
            out.append("   " + (aile.KISA.get(a, a) + " ailesi: " if len(r["urun"]) > 1 else "") + "; ".join(f"{URUN[x['urun']][2]} {uye(x['uye'])}, {_tarih(x['gun'])} [{x['kanit']}]" for x in r["urun"]) + ".")
    s = H["sonuc"]
    out.append(f"Kar yağışı: {HAL[s['kar']['hal']]}. {s['kar']['neden']}".strip())
    out.append(f"Yerde tutunma: {HAL[s['birikme']['hal']]}. {s['birikme']['neden']}".strip())
    return out


def _fark(F: dict, ad: str) -> list[str]:
    out = []
    for kod in dict.fromkeys(x["urun"] for x in F["fiziksel"]):
        X = [x for x in F["fiziksel"] if x["urun"] == kod]
        deg = [x for x in X if x["yon"] != "benzer"]
        a, b = min(x["gunler"][0] for x in X if x["konu"] != "gecis" or len(X) == 1), max(x["gunler"][1] for x in X)
        out.append(f"{ad}, {URUN[kod][2]}, {_aralik(a, b)}: " + ("; ".join(f"{KISA_KONU[x['konu']]} {x['dun'][0]}/{x['dun'][1]} → {x['bugun'][0]}/{x['bugun'][1]}" for x in deg) if deg else "üye payları dünle benzer") +
                   ("; dünkü koşunun aynısı, yeni bilgi değil" if X[0]["ayni_kosu"] else "") + ".")
    if not F["fiziksel"]:
        out.append(f"{ad}: iki günde de verisi olan model yok; fiziksel fark söylenemiyor.")
    return out + ["  " + n for n in F["notlar"]]


def metin(A: dict) -> str:
    """Telefonda okunacak Türkçe metin. Bütün sayılar analizden gelir; köşeli parantez JSON'daki `kanitlar` numarasıdır."""
    T = {k["id"]: k for k in A["kanitlar"]}
    ist = an(A["uretim"])
    L = [f"İSTANBUL 35 GÜN · {_tarih(A['gun'])} {A['gun'][:4]}", f"Deneme raporu. Hazırlanma {ist:%H.%M} (İstanbul), veri kesimi {an(A['kesim']):%d.%m.%Y %H.%M} UTC."]
    if A["yeniden_kurulan"]:
        L.append("YENİDEN KURULDU: " + A["yeniden_kurulan"])
    if not A["tam"]:
        L.append("EKSİK RAPOR: ana kaynakların bir bölümü yok. Eksiklik sakin hava demek değildir.")
    L += ["", "KISA ÖZET", *A["ozet"], "", "ANA SORU", "Hangi düzen? " + A["ana_soru"]["duzen"], "Hangi yoldan? " + A["ana_soru"]["yol"],
          "Birlikte gereken: " + " → ".join(kucuk(x) for x in A["ana_soru"]["kosul"]) + "."]
    for sira, H in enumerate(A["olaylar"] or ([A["inceleme"]] if A["inceleme"] else [])):
        L.append("")
        if "id" in H:
            t = H["takvim"]
            gy = lambda s, y: _tarih(s) if s else y
            L += [f"ADAY {H['id']} · {H['ad']}", f"Durum: {H['hal']}. Hareket puanı {H['puan']}/16 ({' → '.join(str(x[1]) for x in H['iz'][-4:])}), {H['lead']} gün kaldı." + (" Son koşuda bu kayıtla eşleşen ayrı bir dönem bulunmadı." if H["eslesmeyen_kosu"] else "") + (" Sessiz izleme: 20 günden uzak." if H["sessiz"] else ""),
                  "Model aileleri: " + "; ".join(f"{aile.KISA[a]} {r['oy']}" + (f" ({r['neden']})" if r["neden"] else "") for a, r in H["aileler"].items()) + ".",
                  f"İlk sinyal {_tarih(t['ilk_sinyal_kosu'])} koşusu. İki aile desteği: {gy(t['iki_aile'], 'henüz yok')}. Bildirim: {gy(t['bildirim'], 'verilmedi')}{' (sınavda; gönderilmedi)' if t['bildirim'] and A['yeniden_kurulan'] else ''}."]
        else:
            L += [f"İNCELENEN DÖNEM · {H['ad']}", H["secim"]]
        L += ["Koşullar", *_kosul(H)] if not sira else ["Koşullar: " + "; ".join(f"{KISA_KONU[z['k']]}, {HAL[z['hal']]}" for z in H["kosullar"]) + ". Sayıları JSON dosyasında."]
    H = (A["olaylar"] or [A["inceleme"]])[0]
    if H:
        L += ["", "DÖRT ÖLÇEK"]
        zincirde = {x["kanit"] for z in H["kosullar"] for r in z["aileler"].values() for x in r["urun"]}
        for o, ids in H["olcekler"].items():
            L.append(o.replace("i", "İ").replace("ı", "I").upper())
            KN: dict[str, list] = {}
            for i in ids:
                KN.setdefault(T[i]["konu"] if T[i]["konu"] in KONU else i, []).append(T[i])
            for konu, X in KN.items():
                P = [f"{k['bulgu']} [{k['id']}, {k['rol']}]" + (f"; güncel sayılmadı, {k['eski_not']}" if k["eski_not"] else "") + (f"; karşı bulgu {', '.join(k['celisen'])}" if k["celisen"] else "")
                     for k in X if not k["eksik"] and k["id"] not in zincirde]
                if P:
                    L.append("• " + (KONU[konu][1] + ": " if konu in KONU else "") + "; ".join(P))
            yok: dict[tuple, list] = {}
            for k in (T[i] for i in ids if T[i]["eksik"]):
                yok.setdefault((URUN[k["urun"]][2] if k["urun"] in URUN else "", k["eksik"]), []).append(kucuk(k["ad"]) if k["urun"] in URUN else k["ad"])
            grup: dict[tuple, list] = {}
            for (u, neden), X in yok.items():
                grup.setdefault((neden, tuple(X)), []).append(u)
            for (neden, X), U in grup.items():
                L.append(f"• Çıkarılamayan{', ' + _say(U) if U[0] else ''}: {', '.join(X)}. Neden: {neden}.")
        L.append("12/30: geçerli 30 üyeden 12'si. “Karar” yazan bulgu mevcut hesapta kullanılıyor; “bağlam” yazan yalnız açıklama. Endeksten İstanbul yağışı çıkarılmadı.")
    L += ["", "GÜNLER"]
    for x in A["takvim"]:
        ad = "Bugün" if x["k"] == "bugün" else f"{x['k']}. gün" if x["gun"] == 1 else f"{x['k']}. günler"
        L.append(f"{ad} · {_aralik(x['ilk'], x['son'])}: " + _gun(x))
    L += ["", "DÜNDEN FARK"]
    F = A["fark"]
    if F["var"]:
        L.append("Aynı geçerli günler, aynı bölge ve aynı model; üye sayısı dün → bugün. Payı 10 puandan az değişen koşul yazılmadı.")
    if not F["var"]:
        L.append(F["neden"])
    else:
        for o in F["olaylar"]:
            ad = f"Aday {o['id']}"
            if o["yeni"]:
                L.append(f"{ad}: dünkü raporda yoktu.")
            else:
                L.append(f"{ad}: " + ("tarih aynı" if not o["kayma_gun"] else f"{abs(o['kayma_gun'])} gün {'ileri' if o['kayma_gun'] > 0 else 'geri'} kaydı") + f"; " + (f"durum aynı ({o['hal'][1].lower()})" if o["hal"][0] == o["hal"][1] else f"durum {o['hal'][0].lower()} → {o['hal'][1].lower()}") + f"; puan {o['puan'][0]} → {o['puan'][1]}.")
                L += ["  " + n for n in o["oy"]]
            L += _fark(o, ad)
        L += [f"Aday {i} artık açık değil." for i in F["kapanan"]]
        if F["inceleme"]:
            L += _fark(F["inceleme"], "İncelenen dönem")
        if not F["olaylar"] and not F["inceleme"] and not F["kapanan"]:
            L.append("İki günde de karşılaştırılacak dönem yok.")
        if F["kaynak"]["eksilen"]:
            L.append("Bugün gelmeyen kaynak: " + ", ".join(F["kaynak"]["eksilen"]) + ". Bu bir zayıflama değildir.")
        if F["kaynak"]["gelen"]:
            L.append("Dün yoktu, bugün geldi: " + ", ".join(F["kaynak"]["gelen"]) + ".")
    L += ["", "GERÇEKLEŞME YÜZDESİ", "Boş. " + A["olasilik"]["gerekce"], "", "VERİ"]
    kullanilan = {k["kaynak"] for k in A["kanitlar"] if not k["eksik"]}
    for r in sorted(A["kaynaklar"], key=lambda r: (r["baslangic"] is None, r["ad"])):
        if r["ad"] not in kullanilan and r["erisim"] != "kesimden sonra":
            continue
        z = lambda s: "bilinmiyor" if not s else f"{an(s):%d.%m %H.%M}" if "T" in s else f"{g(s):%d.%m}" + ("" if s[:4] in (A["gun"][:4], A["ufuk"][1][:4]) else "." + s[:4])
        L.append(f"• {r['ad']} ({r['durum']}): başlangıç {z(r['baslangic'])}, yayın {z(r['yayin'])}, indirme {z(r['indirme'])}, geçerli {z(r['gecerli'][0])} – {z(r['gecerli'][1])}" +
                 ("" if r["erisim"] == "kanıtlı" else f". {buyuk(r['erisim_not'])}"))
    L.append("Saatler UTC. Kullanılmayan kaynakların zamanları JSON dosyasında.")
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
            s += f"; {x['gun']} günün {x['veri_gun']} tanesinde günlük veri var; kar gösteren üye en çok {say('kar') or 'veri yok'}."
    for w in x.get("ec46", []):
        s += f" EC46 haftası {_aralik(w['start'], w['end'])} ({w['ortak_gun']} gün ortak)" + (f": sıcaklık farkı {eksi(format(w['t_anom'], '+.1f'))} °C." if w.get("t_anom") is not None else ".")
    for w in x.get("hareket", []):
        s += f" Hareket puanı {_aralik(w['start'], w['end'])}: {w['puan']}/16 ({w['ortak_gun']} gün ortak)."
    if x["olaylar"]:
        s += " Aday " + ", ".join(map(str, x["olaylar"])) + "."
    return s
