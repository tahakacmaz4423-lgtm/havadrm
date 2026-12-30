"""7K rapor kuralları ve takip7k'nın bileşik ortalaması: cümledeki sayı kayıttaki sayıdır, yasak söz yoktur, eksik üye ortalamaya girmez."""
import json
import os
import re
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import rapor7k as r

E = json.loads(Path("havadrm/analysis/erken7k.json").read_text(encoding="utf-8"))
DENETIM = Path("havadrm/analysis/denetim7k.json")
NORMAL = {b: .9 for b in r.AD}


def kosu(gun, uye, vade, durum="zayıf"):
    return {"kosu": gun, "vade": vade, "uye": uye, "toplam": 31, "pay": None if uye is None else round(uye / 31, 3), "olagan": .11, "alt": .03, "ust": .2, "siddet": -8., "merkez": "2027-01-18", "durum": durum}


def seri(*uye, **k):
    """Art arda koşularda gösteren üye sayıları → değişim cümlesi."""
    return r.degisim(aday(gecmis=[kosu(str(np.datetime64("2026-12-24") + np.timedelta64(i, "D")), u, 25 - i) for i, u in enumerate(uye)], **k))


def aday(**k):
    a = {"kimlik": "tr-1801a", "bolge": "turkiye", "bolge_ad": "Türkiye", "durum": "zayıf", "hedef": {"merkez": "2027-01-18", "ilk": "2027-01-16", "son": "2027-01-20"}, "vade": 20, "eski_merkez": None,
         "destek": {"uye": 13, "toplam": 93, "pay": .14, "olagan": .1, "aralik": [.03, .18]}, "siddet": {"t850n": [-7., -9., -5.], "yuzdelik": 3.}, "ecmwf": None, "birlikte": {"batiavrupa": 0, "balkanlar": 4, "italya": 1, "kafkasya": 0}, "haftada": [2, 13],
         "eslik": {"oluk": {"uye": 20, "toplam": 93, "olagan": .24}, "siklon": {"uye": 6, "toplam": 31, "olagan": None}}, "oynaklik": {"p": .22, "anlamli": False}, "guzergah": {"durum": "belirlenemedi", "metin": None}, "gecmis_basari": None,
         "gecmis": [kosu("2026-12-26", 7, 23), kosu("2026-12-27", 5, 22), kosu("2026-12-28", 1, 21), kosu("2026-12-29", None, 20, "yetişmiyor") | {"son": "2027-01-14"}],
         "gelisim": {"uye": 13, "bolge": [-3.8, -99.], "ayrilma": 1, "hedef": {"soguk": {"ad": "Ukrayna", "deger": -5.}, "alcak": {"ad": "Karadeniz", "deger": -120.}, "yuksek": {"ad": "İzlanda", "deger": 200.}}}}
    return a | k


def yaz(**k):
    a = aday(**k)
    r.aday_yaz(a, "2026-12-29", E, NORMAL)
    return a


@pytest.mark.parametrize("n,i,de", [(1, "1'i", "1'inde"), (2, "2'si", "2'sinde"), (3, "3'ü", "3'ünde"), (6, "6'sı", "6'sında"), (9, "9'u", "9'unda"), (10, "10'u", "10'unda"), (20, "20'si", "20'sinde"), (40, "40'ı", "40'ında"), (93, "93'ü", "93'ünde"), (100, "100'ü", "100'ünde")])
def test_sayi_ekleri(n, i, de):
    assert r.tanesi(n) == i and r.tanesi(n, "nde") == de


def test_gunler_ay_degisimi():
    assert r.gunler(["2026-12-28", "2026-12-27", "2026-12-26"]) == "28, 27 ve 26 Aralık"
    assert r.gunler(["2026-12-31", "2027-01-01"]) == "31 Aralık ve 1 Ocak"


def test_aday_metni_sayilari_kayittan():
    a = yaz()
    t = " ".join(a["metin"])
    assert "26 Aralık 7/31, 27 Aralık 5/31, 28 Aralık 1/31" in t and "29 Aralık koşusu bu günlere yetişmiyor" in t
    assert "Türkiye 850 hPa'da normalden 3,8 °C soğuk" in t and "99 m alçak" in t and "13 üyeden 2'sinde haftalık ortalamada kayboluyor" in t
    assert "derin oluk 20/93 (olağanı %24)" in t and "siklon" not in t                                # olağanı bilinmeyen tür yazılmaz
    assert "Balkanlar 4, İtalya 1" in t and "Batı Avrupa" not in t
    assert "ayrılmıyor" in a["oynaklik"]["metin"] and "%22" in a["oynaklik"]["metin"]
    assert "15 günlük koşuları 16–20 Ocak günlerinin hepsini ilk kez 5 Ocak" in " ".join(a["izle"])
    assert a["guzergah"]["metin"].startswith("Güzergâh belirlenemedi")


@pytest.mark.parametrize("uye,soz", [
    ((3, 3, 4, 5, 5), "azalmadan 3'ten 5'e çıktı; fark küçük"), ((4, 7, 8, 8, 10), "azalmadan 4'ten 10'a çıktı; fark küçük"), ((0, 1, 2, 5, 16), "azalmadan 0'dan 16'ya çıktı; fark tek koşu için büyük, ama tek başına işaret sayılmaz"),
    ((11, 9, 8, 7, 5), "artmadan 11'den 5'e indi"), ((0, 0, 2, 8, 6, 8), "İlk 2 koşuda hiç yoktu; sonra sırayla 2, 8, 6 ve 8 üye gösterdi"), ((3, 1, 4, 9, 1, 3), "En yüksek sayı 27 Aralık koşusundaydı (9/31); 28 ve 29 Aralık koşularında 1/31 ve 3/31 oldu"),
    ((2, 1, 4, 3, 4), "1'den 4'e kadar oynuyor, belirgin bir gidiş yok"), ((3, 2, 8), "En yüksek sayı son koşuda (26 Aralık, 8/31); tek koşuluk artış"), ((5, 5, 5), "koşudan koşuya değişmedi")])
def test_gidis_diziye_uyar(uye, soz):
    t = seri(*uye)
    assert soz in t and "tek yönde gitmiyor" not in t and "son koşuda yarısı" not in t


@pytest.mark.parametrize("t,hal,bek", [("%20", "i", "%20'yi"), ("%17", "i", "%17'yi"), ("%32", "i", "%32'yi"), ("%36", "i", "%36'yı"), ("%27,4", "i", "%27,4'ü"), ("%29,0", "i", "%29,0'ı"), ("%42", "i", "%42'yi"), ("%39", "i", "%39'u"), (100, "i", "100'ü"), (30, "e", "30'a"), (6, "e", "6'ya"), (13, "den", "13'ten"), (40, "den", "40'tan")])
def test_belirtme_yonelme_ayrilma(t, hal, bek):
    assert r.ekli(t, hal) == bek


def test_de_da_uyumu():
    assert [r.dahi(r.tanesi(n)) for n in (30, 13, 4, 2, 6)] == ["30'u da", "13'ü de", "4'ü de", "2'si de", "6'sı da"]


def test_yakin_iki_pay_ondalikla():
    assert r.ikili(.266, .274) == ("%26,6", "%27,4") and r.ikili(.14, .183) == ("%14", "%18")


def test_pencereyi_kismen_goren_kosu_yetismiyor_denmez():
    G = [kosu("2026-12-27", 5, 22), kosu("2026-12-28", 4, 21), kosu("2026-12-29", None, 20, "yetişmiyor") | {"son": "2027-01-17"}]
    t = r.degisim(aday(gecmis=G))
    assert "29 Aralık koşusu 17 Ocak'ta bitiyor; 16–20 Ocak günlerinin hepsini görmediği için sayılmadı" in t and "yetişmiyor" not in t
    t = r.degisim(aday(gecmis=[*G[:2], G[2] | {"son": "2027-01-14"}]))
    assert "29 Aralık koşusu bu günlere yetişmiyor" in t


def test_ortusen_aday_iki_soguk_sayilmaz():
    a = yaz(ortusen=[{"kimlik": "tr-2101a", "ilk": "2027-01-19", "son": "2027-01-23", "ortak": 9}])
    assert "19–23 Ocak adayıyla örtüşüyor: bu adayın 13 üyesinden 9'u onu da gösteriyor. İkisi ayrı iki soğuk sayılmaz." in a["metin"]


def test_uzak_adaya_yakin_gunlerin_basarisi_yazilmaz():
    g = {"vade": "11–17", "benzer_isaret": 140, "tuttu": 49, "sans": 24., "fark": [18., 12., 24.]}
    K = E["kirilim"]["uzaklik"]["16–17"]["bes"]
    uzak, yakin = (yaz(vade=v, durum="var", gecmis_basari=dict(g), oynaklik={"p": .03, "anlamli": True})["gecmis_basari"]["metin"] for v in (16, 12))
    assert f"16–17 gün önceden iki arşivdeki {K['aday']} adayın {r.tanesi(K['tuttu'])} tuttu" in uzak and "fark görülmüyor" in uzak and "16–17" not in yakin


def test_kirilim_yayimlanan_sayimla_ayni():
    K, q = E["kirilim"], [E["aday_gecmisi"][a]["dilim"]["11–17"]["ayrik"]["bes"] for a in ("gefsr", "ecr")]
    u = K["uzaklik"]
    assert u["11–17"]["bes"]["aday"] == sum(x["aday"] for x in q) == sum(u[d]["bes"]["aday"] for d in ("11–13", "14–15", "16–17")) and u["11–17"]["bes"]["tuttu"] == sum(x["tuttu"] for x in q)
    assert sum(K["kislar"][k]["bes"]["aday"] for k in K["kislar"]) == u["11–17"]["bes"]["aday"]
    for b in K["haftalik"].values():
        assert all(b["2007–2020"][m]["aday"] == b["2007–2020"]["aday"]["aday"] for m in ("aday", "haftalik"))      # iki yöntem aynı sayıda işaret
    assert u["11–13"]["bes"]["fark"][1] > 0 and u["16–17"]["bes"]["fark"][1] < 0


def test_ayrilma_kosullari():
    g = aday()["gelisim"]
    assert "bu üyelere özgü bir oluşum görülmüyor" in " ".join(yaz(gelisim=g | {"ayrilma": None})["metin"])
    assert "Üye çok az" in " ".join(yaz(gelisim=g | {"uye": 3, "ayrilma": None})["metin"])
    assert "haritası yok" in " ".join(yaz(gelisim=None, durum="yok")["metin"])


def test_sayilmayan_kosu_yetismiyor_denmez():
    a = yaz(gecmis=[kosu("2026-12-26", 7, 8), kosu("2026-12-27", None, 7, "sayılmadı") | {"uye": 9}])
    t = " ".join(a["metin"])
    assert "27 Aralık 9/31" in t and "27 Aralık koşusu, bu yakınlıkta olağan sıklık arşivde ölçülmediği için paya girmedi" in t and "yetişmiyor" not in t and "elde değil" not in " ".join(a["izle"])


def test_anlamli_aday_coklu_bakisi_soyler():
    a = yaz(oynaklik={"p": .039, "anlamli": True}, durum="var")
    assert "%4 sıklıkla" in a["oynaklik"]["metin"] and "çok sayıda güne bakılır" in a["oynaklik"]["metin"]


def donem(p=.2, ay=0, toplam=93):
    en = {"merkez": "2027-01-23", "ilk": "2027-01-21", "son": "2027-01-25", "uye": 16, "toplam": toplam, "pay": .172, "olagan": .122, "siradan": [.05, .19], "p": p}
    B = [{"bolge": b, "ad": ad, "en_yuksek": en | {"p": p + .01 * i}, "bakilan": 15, "ilk_pencere": "2027-01-15", "son_pencere": "2027-01-29", "ayrilan": ay if not i else 0} for i, (b, ad) in enumerate(r.AD.items())]
    return {"ad": "15 Ocak–2 Şubat", "gun": "2026-12-29", "ilk": "2027-01-15", "son": "2027-02-02", "bolge": B}


def test_hukum_olumsuzu_acikca_soyler():
    t = r.hukum([yaz()], [donem()], E)
    assert t.startswith("15 Ocak–2 Şubat için sıradan model oynamasından ayrılan bir soğuk işareti yok.")
    assert "Batı Avrupa'da 21–25 Ocak" in t and "30 Ocak–2 Şubat günlerine düşen pencereleri bütünüyle gören koşu henüz yok" in t and "geçemedi" in t


def test_hukum_ayrilani_guvenilir_saymaz():
    a = yaz(durum="var", bolge="batiavrupa", bolge_ad="Batı Avrupa")
    t = r.hukum([a], [donem(.03, 1)], E)
    assert t.startswith("Sıradan model oynamasını aşan 1 soğuk adayı var; bu henüz güvenilir bir işaret değil.") and "işareti yok" not in t
    q = E["aday_gecmisi"]["gefsr"]["dilim"]["18–24"]["ayrik"]["bes"]
    assert f"{q['aday']} adayın {r.tanesi(q['tuttu'])} tuttu" in t


def test_sinama_blogu_kayitla_ayni():
    s = r.sinama(E, 8)
    for q in s["dilim"][1:]:
        k = next(x for x in E["sinama"]["dilim"] if x["vade"] == q["vade"])
        for m in ("yeni", "m1", "m2", "m3", "yalin"):
            assert all(q[m][x] == k[m][x] for x in ("yakalanan", "kacan", "bosa", "sans")) and q[m]["yakalanan"] + q[m]["kacan"] == q["sistem"]
        assert sum(w["yeni"]["yakalanan"] for w in s["kis_kis"] if w["vade"] == q["vade"]) == q["yeni"]["yakalanan"]      # kışların toplamı tablo
        assert sum(w["eski"]["bosa"] for w in s["kis_kis"] if w["vade"] == q["vade"]) == q["m1"]["bosa"]
    assert s["guvenilir"]["ortanca"] == E["sinama"]["guvenilir"]["ortanca"] and "8 tanedir" in s["kaybolan"]["metin"]
    assert "rastlantıyla 12)" in s["ilk_sinyal"]["metin"] and "rastlantıyla 15,5)" in s["ilk_sinyal"]["metin"] and "erkenlikte fark yok" in s["daha_erken_metin"]      # her yöntem kendi rastlantısıyla
    assert len({w["kis"] for w in s["kis_kis"]}) == E["sinama"]["kis"][1] - E["sinama"]["kis"][0] + 1       # bütün kışlar


@pytest.mark.skipif(not DENETIM.exists(), reason="denetim yok")
@pytest.mark.parametrize("gun", ["2026-11-26", "2026-12-27", "2026-12-29"])
def test_motor_o_gunun_kosulari(gun):
    m = r.motor(json.loads(DENETIM.read_text(encoding="utf-8")), gun, [27, 61], {"gefs": f"{gun}T06:30Z", "ecmwf": f"{gun}T08:21Z", "sayfa": f"{gun}T05:41Z"}, {"g2": 7, "h3": 19, "h4": 23})
    t = " ".join(m["uye"] + m["nao"] + m["deniz"])
    on = np.datetime64(gun)
    assert r.gunler([str(on - np.timedelta64(k, "D")) for k in (1, 2, 3)]) in m["uye"][0] and "93 üyeden" in m["uye"][0] and "62 üye" in m["uye"][0] and "05:41 UTC kesimlidir" in m["uye"][0] and "08:21 UTC" in m["uye"][0] and "19–23 bağımsız" in m["uye"][2]
    assert not re.search(r"yüzde \d| -\d|—", t) and m["etkin"]["h3"] < 31


@pytest.mark.skipif(not DENETIM.exists(), reason="denetim yok")
def test_motor_eksik_kosuda_sayiyi_bugunden_alir():
    m = json.loads(DENETIM.read_text(encoding="utf-8"))
    C = m["canli_uye"]["2026-12-29"]
    k = [x for x in C["kosu"] if x["ad"] == "NOAA GEFS" and x["son_gun"] >= 28]
    soz = lambda: " ".join(r.motor(m, "2026-12-29", [])["uye"])
    C["kosu"].remove(k[2])                                                     # bir koşu gelmemiş, 35. günü yalnız bir koşu görüyor
    C["pencere"]["h5"] |= {"gecikme": [1], "uye": 31}
    assert "62 üyeden kurulur" in soz() and "2 GEFS koşusunun 31'er üyesi" in soz() and "yalnız bir koşu yetişir, 31 üye" in soz() and "93 üyeden" not in soz() and "Üç koşu" not in soz() and "Bu koşular aynı tarihe" in soz()
    k[1]["uye"] = 28
    del C["pencere"]["h5"]
    assert "59 üyeden" in soz() and "31'er" not in soz() and "29–35. günlere" not in soz()
    C["kosu"] = [x for x in C["kosu"] if x["ad"] != "NOAA GEFS"]
    del C["pencere"]["h3"]
    assert "gören GEFS koşusu yok" in soz() and "0 üye" not in soz() and "16–28. günlerde bu" not in soz()

def test_yasak_soz_ve_uzun_cizgi():
    a = yaz()
    assert not r.YASAK.search(json.dumps(a, ensure_ascii=False)) and "—" not in json.dumps(a, ensure_ascii=False)
    J = {"aday": [a], "yollar": {"metin": "x", "ayiran": [], "d": [{"kosul": ["Bu olasılık yüksek."]}]}}
    assert r.yasak(J) == ["Bu olasılık yüksek."]


def test_uclar_kutunun_icinde():
    Z = {"t850n": np.zeros((25, 89)), "z500n": np.zeros((25, 89))}
    i, j = 14, 52                                                              # 45° K, 40° D
    Z["t850n"][i, j], Z["z500n"][i, j], Z["z500n"][i, j - 10], Z["t850n"][0, 0] = -7.26, -120, 90, -40
    u = r.uclar(Z)
    assert (u["soguk"]["la"], u["soguk"]["lo"], u["soguk"]["deger"]) == (45., 40., -7.3) and u["alcak"]["deger"] == -120 and u["yuksek"]["lo"] == 15.


# --- takip7k: bileşik --------------------------------------------------------------------------------------------------

class Kosu:
    def __init__(self, d, n=4, son=35):
        self.d = np.datetime64(d)
        self.M = {a: np.stack([np.full((36, 25, 89), float(m), "f4") for m in range(n)]) for a in ("z500", "t850", "msl")}
        for x in self.M.values():
            x[:, son + 1:] = np.nan


def test_bilesik_eksik_uyeli_gunu_yazmaz(monkeypatch):
    t = pytest.importorskip("araclar.takip7k")
    R = object.__new__(t.Takip)
    monkeypatch.setattr(R, "normal", lambda a, g: np.ones((len(g), 25, 89)), raising=False)
    a, b = Kosu("2026-12-28"), Kosu("2026-12-29", son=16)
    g = np.arange(t.gun_no("2027-01-12"), t.gun_no("2027-01-17"))
    gg, Z = R.ortala([(a, np.array([1, 3])), (b, np.array([2]))], g)
    assert [t.tarih(x) for x in gg] == ["2027-01-12", "2027-01-13", "2027-01-14"]          # 29 Aralık koşusu 14 Ocak'ta biter
    assert np.allclose(Z["z500"], 2) and np.allclose(Z["t850n"], 1)


HARITA = sorted(Path(os.environ.get("HARITA7K", "yok")).glob("*/ye.json"))      # HARITA7K=<günlerin klasörü> verilirse yazılmış belgeler denetlenir


@pytest.mark.parametrize("p", HARITA or [None])
def test_belge(p):
    if p is None:
        pytest.skip("HARITA7K verilmedi")
    ham = p.read_text(encoding="utf-8")
    J, K, D = json.loads(ham), json.loads((p.parent / "katalog.json").read_text(encoding="utf-8")), np.datetime64(p.parent.name)
    assert J["sema"] == 1 and J["gun"] == p.parent.name and len(J["zaman"]) == 35 and not r.yasak(J) and "—" not in ham and "NaN" not in ham and not re.search(r"\b7[A-K]\b|° (batı|doğu)da|Gerçekte de|tek yönde gitmiyor", ham)
    yj = json.loads((p.parent / "yj.json").read_text(encoding="utf-8"))
    H = {(q["ilk"], q["son"]): q["butun"]["guzergah"]["turkiye"] for q in yj["donem"].values()}
    for d in J["donem"]:
        for h in d["haftalik"]:
            assert (h["pay"], h["normal"]) == tuple(H[h["ilk"], h["son"]][k] for k in ("pay", "normal"))      # haftalık raporla aynı sayı
    for a in J["aday"]:
        assert a["duzey"] == "sessiz" and a["tek_kaynak"] is True and a["destek"]["uye"] / a["destek"]["toplam"] == pytest.approx(a["destek"]["pay"], abs=6e-4)
        z = next(z for z in J["zaman"] if z["tarih"] == a["hedef"]["merkez"])["bolge"][a["bolge"]]
        assert z["pay"] == a["destek"]["pay"] and (a["harita"] is None) == (a["durum"] == "yok")
        for g in a["gecmis"]:
            assert g["pay"] is None or g["uye"] / g["toplam"] == pytest.approx(g["pay"], abs=6e-4)
        if h := a["harita"]:
            assert K["urun"][h["urun"]]["uye"] == a["destek"]["uye"] and "tahmin değildir" in K["urun"][h["urun"]]["ad"]
            assert str(D + np.timedelta64(h["saat"][1] // 24, "D")) == a["hedef"]["merkez"]
            for u in [h["urun"], *h["kosular"]]:
                S = [K["alan"][f"{u}/{x}"]["b"]["saat"] for x in ("z500", "t850", "msl", "z500n", "t850n", "msln")]
                assert all(s == S[0] for s in S) and h["saat"][1] in S[0] and (p.parent / u).is_dir()
            for u in h["kosular"]:
                assert K["urun"][u]["uye"] == next(g["uye"] for g in a["gecmis"] if g["kosu"] == K["urun"][u]["kosu"][:10])
    ye = {u for u in K["urun"] if u.startswith("ye-")}
    assert ye == {q.name for q in p.parent.glob("ye-*") if q.is_dir()} == {k.split("/")[0] for k in K["alan"] if k.startswith("ye-")}
