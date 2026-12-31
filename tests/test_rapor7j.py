"""7J dönem raporu: dil kuralları, sekiz sorunun dalları, pay hesapları ve kaydın yalnız `yj*`e dokunması. Ağ ve arşiv istemez."""
import copy
import json
import re

import numpy as np
import pytest

from araclar import ufuk7j as m
from havadrm.analysis import harita_paket as hp, rapor7j as y, senaryo7j as sj

YASAK = re.compile(r"olasılığ|ihtimal|—|(?<!\d)-\d|\bnan\b|None|\{|\}")


def test_ekler_okunusa_uyar():
    assert [y.yuzde(p, "i") for p in (0, 1, 3, 6, 9, 10, 20, 30, 40, 60, 70, 90, 100)] == ["%0'ı", "%1'i", "%3'ü", "%6'sı", "%9'u", "%10'u", "%20'si", "%30'u", "%40'ı", "%60'ı", "%70'i", "%90'ı", "%100'ü"]
    assert [y.yuzde(p, "den") for p in (3, 10, 15, 40, 46, 70)] == ["%3'ten", "%10'dan", "%15'ten", "%40'tan", "%46'dan", "%70'ten"]
    assert y.yuzde(15.4, "inde") == "%15'inde" and y.yuzde(6, "inde") == "%6'sında" and y.yuzde(22, "e") == "%22'ye" and y.yuzde(12) == "%12" and y.yuzde(100 * .205) == "%21"
    assert [y.yerde(a) for a in ("Türkiye", "Grönland", "Baltık", "Kuzey Denizi", "İzlanda çevresi", "Kara Denizi (Sibirya)", "Balkanlar")] == ["Türkiye'de", "Grönland'da", "Baltık'ta", "Kuzey Denizi'nde", "İzlanda çevresinde", "Kara Denizi'nde (Sibirya)", "Balkanlar'da"]
    assert y.gun("2027-01-12", "de") == "12 Ocak'ta" and y.gun("2026-12-02", "e") == "2 Aralık'a" and y.aralik("2027-01-15", "2027-01-21") == "15–21 Ocak" and y.aralik("2027-01-27", "2027-02-02") == "27 Ocak–2 Şubat"
    assert [y.tamlayan(a) for a in ("Ural blokajı", "Akdeniz siklonu", "zonal dolaşım", "Avrupa oluğu", "güçlü Sibirya yükseği")] == ["Ural blokajının", "Akdeniz siklonunun", "zonal dolaşımın", "Avrupa oluğunun", "güçlü Sibirya yükseğinin"]
    assert y.sayi(-.04, 1, True) == "0,0" and y.sayi(-1.25, 2, True) == "−1,25" and y.normalden(-73.2, "z500") == "normalin 73 m altında"


def guz(t, n=30, b=0):
    return {k: {"pay": p, "normal": n, "belirgin": b} for k, p in zip(sj.GUZERGAH, (20, 25, t, 40))}


def kayit(ad="Bütün", t=15, **k):
    return {"ad": ad, "kimlik": ad[0], "pay": .4, "uye_sayisi": 37, "guzergah": guz(t), "istanbul": {"t850n": {"deger": -1.2, "p10": -5., "p90": 2.}},
            "merkez": [{"ad": "İzlanda çevresi", "tur": "A", "hpa": 985., "pay": 80, "yuksek_yer": False, "lo": -20., "la": 65., "degisim_hpa": -6.2, "belirgin": 2.}],
            "eksen": [{"tur": "sırt", "lo": -10., "la": 50., "guc": 60, "kayma": -8., "guc_degisim": 12}],
            "jet": {"guneyli_fark": -2.4, "yon": "kuzeybatı", "yon_normal": "batı", "hiz": 13., "hiz_normal": 10.},
            "rezerv": {"ad": "Batı Rusya", "sapma": -3.1, "pay": 55, "eksi5_enlem": 45., "eksi5_normal": 48.5},
            "tasinim": {"turkiye": {"deger": -.3, "normal": .5}, "balkan": {"soguk_gun": 35, "soguk_normal": 24}},
            "deniz": {"siklon_gun": 40, "siklon_normal": 42, "deniz_etkisi": 30, "deniz_etkisi_normal": 31}} | k


def girdi(**k):
    R = [{"tur": "gron_blok", "ad": "Grönland blokajı", "pay": 45.2, "normal": 30., "once": 26., "z": 3., "ayrik": True}, {"tur": "zonal", "ad": "Zonal dolaşım", "pay": 4., "normal": 14., "once": 9., "z": -2., "ayrik": False}]
    yer = lambda b, o: {"ad": "Kuzey Denizi", "alan": "msl", "bu": b, "obur": o}
    G = {"ilk": "2027-01-15", "son": "2027-01-21", "onceki_ad": "8–14 Ocak", "rejim": R, "uye": 93, "fizik": kayit(), "istanbul": {"t850n": {"deger": .9, "p10": -3., "p90": 5.1}}, "senaryo": [kayit("Ana gidiş", 5), kayit("Batı gidişi", 40, pay=.35)], "obek": {"ayrik": False, "p": .2, "sinirda": True, "sinir_k": [2, 3], "sinir": .7, "yinelenme": {"2": .64}},
         "gerekli": {"tanim": "esik", "n": [14, 31], "p": .002, "anlamli": True, "gunler": ["2027-01-11", "2027-01-14"], "yer": [yer(12., -2.), yer(3., -1.)]}, "kacis": {"uye": {"turkiye": 14, "bati": 20, "dogu": 5, "hicbiri": 54}, "bati": {"n": [20, 14], "p": .004, "anlamli": True, "yer": [yer(-3., 6.)]}, "dogu": {"neden": "az"}},
         "duyarlilik": {"gecti": False, "capraz": {"r": -.05, "p": .7, "uye": 93, "r_ogrenme": .4}}, "ayrisma": {"d": 14, "tarih": "2027-01-12", "bolge": "Grönland"}, "erken": ["Ural blokajı"], "onceki": {"neden": "Karşılaştırılacak eski koşu yok."}}
    return copy.deepcopy(G | k)


def metin(L):
    return " ".join([q["cevap"] + " " + " ".join(q["kanit"]) for q in L])


def test_sekiz_soru_sabit_sirada_ve_dayanakli():
    L = y.sorular(girdi())
    assert [q["soru"] for q in L] == list(y.SORU) and len(L) == 8 and all(q["cevap"].endswith(".") for q in L) and not YASAK.search(metin(L)), YASAK.search(metin(L))
    assert "Grönland blokajı öne çıkıyor" in L[0]["cevap"] and "%45 (modelin olağanı %30)" in L[0]["cevap"]
    assert "10° batıda" in L[1]["cevap"] and "8° batıya kaydı" in L[1]["cevap"] and "2,4 m/s daha kuzeyli" in L[1]["cevap"] and "3,5° güneye iniyor" in L[1]["cevap"]
    assert "“Ana gidiş”, üyelerin %40'ı" in L[2]["cevap"] and "önde giden yok" in L[2]["cevap"] and "en çok ulaştığı seçenek “Batı gidişi”" in L[3]["cevap"]
    assert L[4]["cevap"].startswith("Kuzey Denizi'nde yer basıncı artmalı: orası, dönemden hemen önceki 11–14 Ocak günlerinde") and "Soğuk batıda kaldığında birlikte görülen: Kuzey Denizi'nde" in L[5]["cevap"] and "Doğuya kaçış karşılaştırılamadı" in L[5]["cevap"]
    assert "bulunamadı" in L[6]["cevap"] and "12 Ocak'ta (14. gün) birbirinden ayrılıyor; o günkü en güçlü fark Grönland'da" in L[6]["cevap"] and "bugün izlenecek bir işaret değildir" in L[6]["cevap"]
    assert "0,017" in metin(L) and "0,010" not in metin(L)


def test_ayrisma_yeri_ancak_onceyse_ve_turkiye_disindaysa_soylenir():
    for a in ({"d": 18, "tarih": "2027-01-16", "bolge": "Grönland", "la": 70, "lo": -40}, {"d": 14, "tarih": "2027-01-12", "bolge": "Doğu Anadolu", "la": 40, "lo": 42.5}):
        c = y.sorular(girdi(ayrisma=a))[6]["cevap"]
        assert a["bolge"] not in c and ("dönemin içinde" in c) == (a["d"] == 18)


def test_senaryo_farklarinin_dili():
    c = lambda *P: y.sorular(girdi(senaryo=[kayit(f"Gidiş {i}", p, pay=.3, istanbul={"t850n": {"deger": v, "p10": -5., "p90": 2.}}) for i, (p, v) in enumerate(P)]))[3]["cevap"]
    assert "seçenekler “Gidiş 1” ve “Gidiş 2”" in c((3, 0), (22, 0), (24, 0)) and "%10 ile %20 arasında; bu kadar üyeyle fark kesin değil" in c((10, 0), (20, 0))
    assert "senaryolar birbirine yakın" in c((10, 0), (12, .5)) and "+0,0" not in c((10, 0), (12, 2)) and "0,0 ile +2,0 °C arasında" in c((10, 0), (12, 2))


def test_anlamli_ama_yersiz_fark_benzer_denmez():
    G = girdi()
    G["gerekli"]["yer"], G["kacis"]["bati"]["yer"] = [], []
    L = y.sorular(G)
    assert "bütün olarak ayrılıyor" in L[4]["cevap"] and "benzer" not in L[4]["cevap"] and "bütün olarak ayrılıyor" in L[5]["cevap"]


def test_terim_ve_ad_aciklamasi():
    assert y.acikla("Zonal dolaşım yönünde; zonal dolaşım") == "Zonal dolaşım (batıdan doğuya düz akış) yönünde; zonal dolaşım"
    x = kayit("Grönland çevresinde yüksek basınç, Türkiye ılıman", olcu=[{"tur": "yer basıncı", "kutu": "akdeniz", "sapma": -4.}, {"tur": "yer basıncı", "kutu": "gronland", "sapma": 7.7}])
    assert y.ozellik(x, "").startswith("“Grönland çevresinde yüksek basınç, Türkiye ılıman”: Grönland çevresinde basınç normalden 7,7 hPa yüksek, ") and "Akdeniz" not in y.ozellik(x, "")
    assert y.sayi(2.25) == "2,3" and y.sayi(1.15) == "1,2" and y.sayi(-2.5, 0) == "−3"      # ekrandaki yuvarlama: yarım yukarı


def test_merkez_degisimi_ham_bilesikten():
    M = {"la": 65., "lo": -20., "hpa": 985., "harita": {"la": 62.5, "lo": -20., "hpa": 992.}, "onceki": {"la": 65., "lo": -30., "hpa": 989.}, "degisim_hpa": -4., "kayma_km": 470, "kayma_yon": "doğu"}
    q = m._degisim(M)
    assert M["harita"]["hpa"] - q["onceki"]["hpa"] == -4 and (q["onceki"]["la"], q["onceki"]["lo"]) == (62.5, -30.) and q["kayma_yon"] == "doğu"


def test_kanit_yetmeyince_soylenir():
    G = girdi(senaryo=[], gerekli={"tanim": "esik", "neden": "Ulaşan üye sayısı az: 3.", "n": [3, 90]}, ayrisma={"neden": "x"})
    for q in G["rejim"]:
        q |= {"ayrik": False, "once": q["pay"]}
    L = y.sorular(G)
    assert "hiçbirinin payı modelin olağanından ayırt edilemiyor" in L[0]["cevap"] and "ana senaryo yazılamaz" in L[2]["cevap"] and "alternatif senaryo çıkmadı" in L[3]["cevap"] and "söylenemiyor" in L[4]["cevap"] and "daha sonra da güvenle ayrılmıyor" in L[6]["cevap"]
    assert not YASAK.search(metin(L))
    G["gerekli"] = girdi()["gerekli"] | {"tanim": "ceyrek"}
    assert "Türkiye'nin en soğuk kaldığı 14 üyede" in y.sorular(G)[4]["cevap"]


def test_ceyrek_grubu_ulasan_diye_yazilmaz():
    G = girdi() | {"gerekli": {"tanim": "ceyrek", "n": [24, 31], "p": .036, "anlamli": False, "yer": []}}
    x = y._s5(G)
    assert "24 ulaşan" not in str(x) and "ulaşmayan" not in str(x) and "en soğuk kaldığı 24, öbür 31" in x["kanit"][0]
    G["gerekli"] = G["gerekli"] | {"tanim": "esik"}
    assert "24 ulaşan, 31 ulaşmayan" in y._s5(G)["kanit"][0]


def test_cumle_sayinin_isaretini_izler():
    G = girdi()
    G["fizik"]["jet"]["guneyli_fark"], G["fizik"]["rezerv"]["eksi5_enlem"] = 2.4, 53.
    G["gerekli"]["yer"][0] |= {"bu": -12.}
    L = y.sorular(G)
    assert "daha güneyli; soğuk havanın güneye inmesini desteklemiyor" in L[1]["cevap"] and "kuzeyde kalıyor" in L[1]["cevap"] and "yer basıncı düşmeli" in L[4]["cevap"]


def test_onceki_analiz_sozleri():
    q = lambda e, n, z: {"eski": e, "yeni": n, "z": z}
    o = {"tur": "gun", "eski_ad": "27 Aralık", "yeni_ad": "29 Aralık", "vade": [19, 25], "n": [93, 93], "guzergah": {"italya": q(20, 21, .1), "balkanlar": q(20, 40, 2.5), "turkiye": q(8, 22, 2.4), "kafkasya": q(30, 29, 0)}, "ortalama": q(1.6, .7, -2.2), "rejim": []}
    c = y.sorular(girdi(onceki=o))[7]
    assert "aynı günler 19–25. güne düşüyordu" in c["cevap"] and "%8'den %22'ye çıktı; fark olağan oynaklığı aşıyor" in c["cevap"] and "+1,6 °C'den +0,7 °C'ye indi; bu, olağan oynaklığı aşıyor" in c["cevap"] and "Balkanlar %20'den %40'a çıktı" in c["cevap"]
    c = y.sorular(girdi(onceki=o | {"tur": "kosu"}))[7]
    assert "Daha eski bir analiz kaydı yok" in c["cevap"] and "GEFS koşuları karşılaştırıldı" in c["cevap"]


def test_motor_metni_kaniti_ve_kapali_alani_yazar():
    x = {"rms": 8.1, "istanbul": [21.7, 25.2], "aday": 25.2, "parca": {"NAO": .6, "deniz sıcaklığı": 2.4}, "karar": {"kilitli": [1.46, .28, 2.65], "kilitli_93": [.3, -.2, .9], "kilitli_avrupa": [-1., -2.4, -.5]}, "klim": [-.4, -2., 1.]}
    L = " ".join(y.motor_metni({"vade": [17, 23], "sinandi": True, "acik": ["z500"], "alan": {"z500": x, "t850": x, "msl": x}, "uye": 93}))
    assert "+21,7 m yerine +25,2 m" in L and "deniz sıcaklığı +2,4; NAO +0,6 m" in L and "1,5 puan az (%90 aralık +0,3 … +2,7): kanıtlı." in L and "%90 aralık −0,2 … +0,9): kanıtlı değil" in L and "1,0 puan çok" in L and "kötüleşme kanıtlı" in L and "sınamayı geçmedi" in L
    assert "Bugünkü gibi 93 üyeye" in L and "üye görüyor" not in L and "motor" not in L.lower()
    M = {"vade": [29, 35], "sinandi": True, "acik": ["z500"], "alan": {"z500": x, "t850": x, "msl": x}, "deniz": [3.2, 2.4], "deniz_kalan": .803, "uye": 62}
    L = " ".join(y.motor_metni(M))
    assert "Bugün bu dönemi 62 üye görüyor" in L and "Bugünkü gibi" not in L and "öğrenilen aralığın kenarına indirildi; %80'i kullanıldı" in L and "sınanmış aralığın dışında" not in L
    assert "sınanmış aralığın dışında" in " ".join(y.motor_metni(M | {"deniz_kalan": None})) and "Deniz sıcaklığının" not in " ".join(y.motor_metni(M | {"deniz": [2., 2.4]}))
    assert "sınanmadı" in y.motor_metni({"vade": [11, 15], "sinandi": False, "acik": []})[0]


def test_izle_yalniz_ilk_uc_gunun_degisenlerini_yazar():
    g = lambda t, o, c, P: {"tur": t, "ad": t, "olusum": o and {"d": o}, "cozulme": c and {"d": c}, "gun": [{"d": i + 1, "pay": p, "normal": 15, "tarih": f"2026-12-{30 + i}"} for i, p in enumerate(P)]}
    L = y.izle_satir([g("rossby", 2, None, (0, 90)), g("zonal", None, 1, (0, 0)), g("jet_kirilma", 9, None, (0, 0))], [{"tur": "rossby", "var": False, "once": None}, {"tur": "zonal", "var": True}, {"tur": "jet_kirilma", "var": False}], {"rossby": (50., 10.)},
                     [{"ad": "Baltık", "la": 57.5, "lo": 20., "alan": "msl", "bugun": 1000., "gun": {"1": 1004., "3": 1022.}, "ayni_yon": 100.}], lambda d: f"2027-01-0{d}" if d > 0 else "2026-12-30")
    assert [x["ne"] for x in L] == ["Belirgin Rossby dalga paketinin kurulması", "Zonal dolaşımın çözülmesi", "Baltık'ta yer basıncı artıyor"] and L[0]["la"] == 50. and "la" not in L[1] and L[2]["gun"] == [3, 3] and "hiçbir üye göstermiyor" in L[1]["esik"] and "tamamı" in L[2]["anlam"] and L[2]["esik"].startswith("30 Aralık'ta 1000 hPa, 3 Ocak'ta 1022 hPa")


def test_paylar_uye_gunu_ve_agirlik_sayar():
    v, al = np.zeros((3, 35, 2), bool), np.ones((3, 35), bool)
    v[0, 10:15, 0], v[1, 10:12, 0], al[2, 12:] = True, True, False
    p, sd = m.rejim_pay(v, al, np.array([.5, .5, 0]), 11, 15)
    assert p == pytest.approx([70, 0]) and sd == pytest.approx([30, 0])
    assert m.rejim_pay(v, al, np.array([.25, .75, 0]), 11, 15)[0][0] == pytest.approx(100 * (.25 * 5 + .75 * 2) / 5)


def havuz(pay, n=200, tohum=0):
    H, r = m.Havuz.__new__(m.Havuz), np.random.default_rng(tohum)
    H.C = np.zeros((n, 35, 4)); H.C[: int(n * pay), 12, 2] = -9
    H.kaynak, H.kosu, H.tur = np.full(n, "gefs"), np.full(n, "2026-12-29T00"), ["gron_blok", "zonal"]
    H.alan, H.var = np.ones((n, 35), bool), r.random((n, 35, 2)) < pay
    H.D = np.datetime64("2026-12-29")
    return H


def oynaklik(ic, r7=.7):
    """Ölçülmüş bağıntıların yerine verilen değer."""
    O = sj.Oynaklik.__new__(sj.Oynaklik)
    O.tur, O.olcum = ["gron_blok", "zonal"], lambda tur, a, L: {"ic": np.full({"gun": 2}.get(tur, 1), ic), "r7": r7, "sd": np.full(2, 40.)}
    return O


def test_karsilastirma_ayni_gunleri_eslestirir():
    A, B = havuz(.4), havuz(.1, tohum=1)
    B.C, B.D, B.kosu = np.roll(B.C, 2, 1), np.datetime64("2026-12-27"), np.full(200, "2026-12-27T00")
    w = np.full(200, 1 / 200)
    o = m.karsilastir(A, w, (11, 17), B, w, (13, 19), oynaklik(.005))
    assert o["guzergah"]["turkiye"]["eski"] == pytest.approx(10) and o["guzergah"]["turkiye"]["yeni"] == pytest.approx(40) and o["guzergah"]["turkiye"]["z"] > 4 and o["guzergah"]["italya"]["z"] == 0 and o["rejim"][0]["ayrik"] and o["ortalama"]["yeni"] < o["ortalama"]["eski"]
    k = m.karsilastir(A, w, (11, 17), B, w, (13, 19), oynaklik(.3, .3))       # koşudan koşuya değişen işaret büyükse aynı fark sıradandır
    assert 0 < k["guzergah"]["turkiye"]["z"] < 1.96 and k["rejim"][0]["z"] < o["rejim"][0]["z"] / 2
    s = m.karsilastir(A, w, (11, 17), A, w, (11, 17), oynaklik(.3))
    assert not any(x["ayrik"] for x in s["rejim"]) and s["guzergah"]["turkiye"]["z"] == 0


def test_kaydet_yalniz_yj_kayitlarina_dokunur(tmp_path):
    k = tmp_path / "2026-12-29"
    x = np.arange(71 * 166, dtype=float).reshape(1, 71, 166) % 50
    hp.ekle(k, {"yz": {"ad": "Yapay zekâ", "tur": "yz"}}, {"yz/t850n": hp.yaz(k, "yz", "t850n", {"k": ([480], x)}, "ham", .1)}, gun=k.name)
    once = {f: f.read_bytes() for f in k.rglob("*.b*") if f.is_file()}
    R = m.Rapor.__new__(m.Rapor); R.k, R.ad = k, {}
    paket = lambda u: {f"{u}/t850n": hp.yaz(k, u, "t850n", {"k": ([480], x + 1)}, "ham", .1)}
    J = {"sema": 1, "uretim": "a", "deger": 1.5}
    m.kaydet(R, {"yj": {"ad": "Yeni", "tur": "yz"}, "yj-s17-ayr": {"ad": "Fark", "tur": "yz"}}, paket("yj") | paket("yj-s17-ayr"), J)
    m.kaydet(R, {"yj": {"ad": "Yeni", "tur": "yz"}}, paket("yj"), J | {"uretim": "b"})
    K = hp.katalog_oku(k)
    assert set(K["urun"]) == {"yz", "yj"} and set(K["alan"]) == {"yz/t850n", "yj/t850n"} and json.loads((k / "yj.json").read_text())["uretim"] == "a"
    ilk = (k / "katalog.json").read_bytes()
    m.kaydet(R, {"yj": {"ad": "Yeni", "tur": "yz"}}, paket("yj"), J | {"uretim": "c"})
    assert (k / "katalog.json").read_bytes() == ilk and all(f.read_bytes() == b for f, b in once.items())
    m.kaydet(R, {"yj": {"ad": "Yeni", "tur": "yz"}}, paket("yj"), J | {"uretim": "d", "deger": 2})
    assert json.loads((k / "yj.json").read_text())["uretim"] == "d"


def test_harita_basligi_raporla_ayni_adi_tasir(tmp_path):
    k = tmp_path / "2026-12-30"
    x = np.zeros((1, 71, 166))
    hp.ekle(k, {"yz-g2-1": {"ad": "Türkiye soğuk", "tur": "yzsenaryo", "uye": 4}}, {"yz-g2-1/t850n": hp.yaz(k, "yz-g2-1", "t850n", {"k": ([264], x)}, "ham", .1)}, gun=k.name)
    R = m.Rapor.__new__(m.Rapor)
    R.k, R.ad, R.yz = k, {"yz-g2-1": "Türkiye normalden biraz serin"}, {"bant": [{"kimlik": "g2", "senaryo": [{"urun": "yz-g2-1", "ad": "Türkiye normalden biraz serin"}]}]}
    m.kaydet(R, {}, {}, {"uretim": "a"})
    assert hp.katalog_oku(k)["urun"]["yz-g2-1"] == {"ad": "Türkiye normalden biraz serin", "tur": "yzsenaryo", "uye": 4} and "biraz serin" in (k / "yz.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("ad, pay, beklenen", [
    ("Akdeniz'de yüksek basınç, Türkiye soğuk", 15, "Akdeniz'de yüksek basınç, Türkiye normalden biraz serin"),
    ("Akdeniz'de yüksek basınç, Balkanlar ve Türkiye soğuk", 17, "Akdeniz'de yüksek basınç, Balkanlar soğuk, Türkiye normalden biraz serin"),
    ("Akdeniz'de yüksek basınç, Türkiye soğuk", 24, "Akdeniz'de yüksek basınç, Türkiye soğuk"),
    ("Balkanlar ve Türkiye ılıman", 5, "Balkanlar ve Türkiye ılıman"), ("Kuzeyde yüksek basınç, Balkanlar soğuk", 10, "Kuzeyde yüksek basınç, Balkanlar soğuk")])
def test_turkiye_soguk_adi_olagan_payla_yazilmaz(ad, pay, beklenen):
    assert y.gorunen_ad(ad, {"pay": pay, "normal": 15}) == beklenen


def test_zayif_alcak_alcak_basinc_diye_yazilmaz():
    m_ = {"ad": "Doğu Akdeniz", "tur": "A", "hpa": 1016.6, "pay": 90, "yuksek_yer": False, "lo": 32.5, "la": 35., "belirgin": 3.}
    assert "Doğu Akdeniz'de çevresinden biraz düşük basınç (1017 hPa)" in y.ozellik(kayit(merkez=[m_]), "8–14 Ocak") and "İzlanda çevresinde alçak basınç 985 hPa" in y.ozellik(kayit(), "8–14 Ocak")


def test_son_gun_olculmeyince_duzen_kaybolmus_yazilmaz():
    from types import SimpleNamespace as N
    J = lambda v: {"simdi": [{"tur": "ural_blok", "ad": "Ural blokajı", "var": v, "once": None}]}
    G = [{"tur": "ural_blok", "ad": "Ural blokajı", "olusum": {"d": 7, "tarih": "2027-01-06"}}]
    assert "yeniden olağandan sık gösteriyor: Ural blokajı (6 Ocak gününden başlayarak)" in m.Rapor.degisim(N(gun="2026-12-31", gidis=G, E=N(gun="2026-12-30", J=J(True)), H=N(J=J(False))), {})["satir"][0]
    satir = lambda once, bugun: m.Rapor.degisim(N(gun="2026-12-31", E=N(gun="2026-12-30", J=J(once)), H=N(J=J(bugun))), {})["satir"]
    assert satir(True, None) == [m.OLCUM_YOK] and "önceki sabahın" in satir(None, True)[0].lower() and len(satir(None, True)) == 1
    assert satir(True, False) == ["Önceki sabah sürüyordu, son günün ölçümünde yok: Ural blokajı. Bu, tahmini değil bugünkü gözlemi anlatır."]


def test_temizle_sayi_olmayani_bos_birakir():
    assert m.temizle({1: np.float32(1.5), "a": [np.nan, -0.0], "b": np.bool_(True)}) == {"1": 1.5, "a": [None, 0.0], "b": True} and m.yuz_isareti("yüzde 25 (modelin olağanı 30); günde 0,5 (modelin olağanı −0,1 ve +0,5)") == "%25 (modelin olağanı %30); günde 0,5 (modelin olağanı −0,1 ve +0,5)"


def test_gidis_oynakligi_asmayan_farki_yazar():
    g = [{"d": q, "pay": 40, "normal": 25} for q in range(1, 36)]
    e = {"cumle": "Üye payı 29. günde normalin üstüne çıkıyor, 32. günde %45 (o günün normali %30).", "olusum": {"d": 29}, "alt": None, "cozulme": None, "yuksek": [29, 30], "gun": g}
    y_ = m.gidis_birlestir(e, e | {"olusum": None, "yuksek": [], "cumle": "başka"})
    assert y_["cumle"] == "Üye payı 29. günde normalin üstüne çıkıyor, 32. günde %45 (o günün normali %30); fark olağan oynaklık içinde." and y_["olusum"] is None and y_["yuksek"] == []
    assert m.gidis_birlestir(e, e) == e
    e = e | {"cumle": "Üye payı 1. günden sonra çoğu gün normalin altında (ortalama %3, normali %20).", "olusum": None, "alt": {"d": 1}}
    assert m.gidis_birlestir(e, e | {"alt": {"d": 29}})["cumle"].endswith("(ortalama %3, normali %20); fark ancak 29. günden sonra olağan oynaklığı aşıyor.")
