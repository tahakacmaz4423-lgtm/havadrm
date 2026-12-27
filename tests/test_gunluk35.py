"""35 günlük günlük analiz (7A) kabul testleri. Buradaki girdiler YAPAYDIR; ağ kullanılmaz."""
import copy
import json
import multiprocessing as mp
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from havadrm import app_data, config, gunluk35 as g35
from havadrm.analysis import aile, analiz35 as a35, sistem_takip, uyari

BUGUN = "2026-12-27"
N = {"gefs16": 31, "ifs_ens": 50, "aifs": 51, "gem": 21}
SON = {"gefs16": 34, "ifs_ens": 14, "aifs": 14, "gem": 15}
KONULAR = ("oluk", "blok", "sirt", "balkan_kapi", "kirim_kapi", "gecis", "sira", "soguma", "yagis", "birlikte", "kuzeyli", "deniz", "kar", "birikme")
ORNEK = Path(__file__).parents[1] / "ornek/gunluk35"
gun = lambda n, b=BUGUN: str(date.fromisoformat(b) + timedelta(n))


def kaynak(ad, b=BUGUN, durum="güncel", bas=None, yayin="05:00", indirme="05:30", **k):
    an = lambda s: s and (s if "T" in s else f"{b}T{s}+00:00")
    return {"ad": ad, "durum": durum, "yer": "sınav", "baslangic": bas or f"{b}T00:00+00:00", "yayin": an(yayin), "indirme": an(indirme), "gecerli": [b, gun(34, b)], "not": ""} | k


def girdi(b=BUGUN, saat="05:41", urunler=("gefs16", "ifs_ens", "aifs", "gem"), pay=None, olay=(), pencere=(12, 14), **k):
    """pay: {(ürün, konu, gün numarası): üye sayısı}; söylenmeyen her değer geçerli sıfırdır."""
    P = pay or {}
    U = {}
    for u in urunler:
        G = {gun(i, b): {q: [P.get((u, q, i), 0), N[u]] for q in KONULAR} | {"t850": -1.0, "balkan_t": -4.0, "kirim_t": -3.0} for i in range(SON[u] + 1)}
        U[u] = {"alan": {q: 1 for q in G[gun(0, b)]}, "gun": G}
    return {"sema": a35.SEMA, "bugun": b, "kesim": f"{b}T{saat}:00+00:00", "uretim": f"{b}T08:41+03:00", "sabah_saati": "08:41", "eksik_rapor": False, "yeniden_kurulan": None, "hatalar": [],
            "urunler": U, "endeks": {"ao": {"tahmin": {gun(i, b): -1.0 for i in range(15)}}, "nao": {"tahmin": {}}}, "mjo": {"gun": gun(-2, b), "faz": 4, "genlik": .5},
            "vorteks": {"gun": gun(-1, b), "u": 37.0, "normal": 36.0}, "ssw": [], "ec46": [{"start": "2027-01-04", "end": "2027-01-10", "p": .2, "base": .26, "z": {"balkan": -.5, "ncp": .2}, "t_anom": 1.0}],
            "hareket": {"kosu": b, "haftalar": []}, "jet": [], "takip": {"kosu": b, "olay": list(copy.deepcopy(olay))}, "pencere": pencere and {"start": gun(pencere[0], b), "end": gun(pencere[1], b), "uye": None, "modeller": []},
            "profil": [], "sst": {"sst": 9.3, "source": "sınav", "yedek": False}, "ivt": None, "aylik": [],
            "kaynaklar": [kaynak(a35.KAYNAK[u], b) for u in urunler] + [kaynak(a35.KAYNAK[x], b) for x in ("gefs35", "ec46", "destek_ifs_ens", "destek_gem", "ao", "mjo", "vorteks", "sst")]} | k


def olay(orta=12, b=BUGUN, oy=None, id=7, puan=6, iz=None, **k):
    """Erken takibin gerçek kayıt biçimi; oylar aile adıyla verilir."""
    KN = {"NCEP": "gefs35", "ECMWF": "ifs_ens", "ECCC": "gem"}
    A = {a: {"kaynak": KN[a], "aile": a, "baslangic": b if v != "eksik" else None, "oy": v, "neden": "veri alınamadı" if v == "eksik" else "", "kaynaklar": [KN[a]]}
         for a, v in (oy or {"NCEP": "destek", "ECMWF": "destek", "ECCC": "kararsız"}).items()}
    return {"id": id, "durum": "açık", "orta": gun(orta, b), "ilk": gun(orta, b), "iz": iz or [[gun(-8, b), 4, gun(orta, b)], [gun(-1, b), puan, gun(orta, b)]], "kacan": 0,
            "p": {"balkan": 2, "oluk": 2, "ncp": 2}, "z": [1] * 8, "sahip": "gefs35", "gor": gun(-7, b), "aileler": A, "haller": [[b, "İzleme"]], "hafta": {"duzey": "hareketli", "kar": 4}} | k


def kosul(A, k, H=None):
    return next(z for z in (H or A["inceleme"] or A["olaylar"][0])["gostergeler"] if z["k"] == k)


# --- takvim ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("b", ["2026-12-27", "2026-01-31", "2028-02-01", "2026-12-31", "2026-03-15", "2027-01-04"])
def test_35_gun_eksiksiz_ve_tekil(b):
    D = a35.dilimler(b)
    G = [d for x in D for d in a35.gunler(x["ilk"], x["son"])]
    assert G == [gun(i, b) for i in range(36)] and len(set(G)) == 36                # bugün + 35 gün; ay, yıl ve artık yıl geçişinde de
    assert [x["k"] for x in D] == ["bugün", *map(str, range(1, 11)), "11–17", "18–24", "25–31", "32–35"]
    assert D[1]["ilk"] == gun(1, b) and [x["gun"] for x in D[-4:]] == [7, 7, 7, 4]


@pytest.mark.parametrize("utc,beklenen", [("2026-12-31T20:59:00+00:00", "2026-12-31"), ("2026-12-31T21:00:00+00:00", "2027-01-01"), ("2026-11-30T21:30:00+00:00", "2026-12-01")])
def test_rapor_gunu_istanbul_gece_yarisinda_degisir(monkeypatch, tmp_path, utc, beklenen):
    monkeypatch.setenv("HAVADRM_SIMDI", utc)
    monkeypatch.setenv("HAVADRM_GUNLUK35_SAAT", "00:00")
    r = g35.gunun_raporu(str(tmp_path), {}, {}, False, [])
    assert r["gun"] == beklenen


def test_girdinin_gunu_kesimle_uyusmazsa_yazilmaz(tmp_path):
    with pytest.raises(ValueError):
        g35.uret(tmp_path, girdi() | {"kesim": f"{BUGUN}T21:30:00+00:00"})           # UTC günü aynı, İstanbul'da ertesi gün
    assert not (tmp_path / "rapor").exists()


def test_iki_doneme_tasan_tek_olay_ayni_kimlikte():
    A = a35.analiz(girdi(olay=[olay(18)]))                                                # 15–21. günler
    o, = A["olaylar"]
    assert o["id"] == 7 and o["dilimler"] == ["11–17", "18–24"]
    assert [x["olaylar"] for x in A["takvim"] if x["k"] in ("11–17", "18–24", "25–31")] == [[7], [7], []]
    assert A["inceleme"] is None and A["aktif_aday"] == 1


def test_kaynagin_haftasi_farkliysa_ortusme_yazilir_yuzde_dagitilmaz():
    A = a35.analiz(girdi())
    D = {x["k"]: x for x in A["takvim"]}
    assert D["11–17"]["ec46"] == [{"start": "2027-01-04", "end": "2027-01-10", "ortak_gun": 4, "hafta_p": .2, "hafta_normal": .26, "t_anom": 1.0}]
    assert "ec46" not in D["8"] and "(4 gün ortak)" in a35.metin(A)                      # 8. gün de o haftada ama haftalık değer güne yazılmaz


def test_gunluk_veri_bitince_ayrinti_uretilmez():
    A = a35.analiz(girdi(urunler=("ifs_ens", "aifs", "gem")))
    D = {x["k"]: x for x in A["takvim"]}
    assert D["11–17"]["veri_gun"] == 5 and D["18–24"]["modeller"] == {} and D["32–35"]["veri_gun"] == 0
    assert "18–24. günler · 14–20 Ocak: günlük model verisi yok." in a35.metin(A)


# --- günde tek rapor ---------------------------------------------------------------------------------

def test_ayni_gun_iki_calistirma_tek_rapor(tmp_path):
    assert g35.uret(tmp_path, girdi(olay=[olay()]))["durum"] == "yazıldı"
    ilk = {p.name: p.read_bytes() for p in tmp_path.rglob("*.*") if p.is_file()}
    r = g35.uret(tmp_path, girdi(olay=[olay(), olay(25, id=8)], saat="15:00"))            # yeni model koşusu, aynı gün
    assert r["durum"] == "bugünün raporu zaten var"
    assert ilk == {p.name: p.read_bytes() for p in tmp_path.rglob("*.*") if p.is_file()}
    assert len(list((tmp_path / "rapor").glob("*.json"))) == 1 and len(json.loads((tmp_path / "gecmis.json").read_text())["satirlar"]) == 1


def _yarisci(k, G, bekle, q):
    bekle.wait()
    q.put(g35.uret(k, G)["durum"])


def test_eszamanli_deneme_tek_rapor(tmp_path):
    C = mp.get_context("fork")
    b, q = C.Barrier(4), C.Queue()
    P = [C.Process(target=_yarisci, args=(tmp_path, girdi(), b, q)) for _ in range(4)]
    [p.start() for p in P]
    R = [q.get(timeout=60) for _ in P]
    [p.join() for p in P]
    assert R.count("yazıldı") == 1 and set(R) <= {"yazıldı", "başka çalıştırma sürüyor", "bugünün raporu zaten var"}
    assert len(json.loads((tmp_path / "gecmis.json").read_text())["satirlar"]) == 1


def test_kilit_varken_ikinci_yazan_bekletilmeden_doner(tmp_path):
    with g35._kilit(tmp_path) as a:
        assert a and g35.uret(tmp_path, girdi())["durum"] == "başka çalıştırma sürüyor"
    assert g35.uret(tmp_path, girdi())["durum"] == "yazıldı"


@pytest.mark.parametrize("kac", [1, 2, 3, 4, 5])
def test_yarida_kesilen_deneme_yeniden_baslar(tmp_path, monkeypatch, kac):
    """Beş yazma adımının (girdi, rapor, metin, önceki geçmiş, geçmiş) her birinde kesilme; önceki günün raporu bozulmaz."""
    dun = gun(-1)
    g35.uret(tmp_path, girdi(dun))
    eski = (tmp_path / "rapor" / f"{dun}.json").read_bytes()
    asil, say = os.replace, [0]

    def kes(a, b):
        say[0] += 1
        if say[0] == kac:
            raise KeyboardInterrupt
        return asil(a, b)
    monkeypatch.setattr(g35.os, "replace", kes)
    with pytest.raises(KeyboardInterrupt):
        g35.uret(tmp_path, girdi())
    monkeypatch.setattr(g35.os, "replace", asil)
    assert (tmp_path / "rapor" / f"{dun}.json").read_bytes() == eski
    r = g35.uret(tmp_path, girdi())
    assert r["durum"] == ("yazıldı" if kac <= 2 else "bugünün raporu zaten var")
    S = json.loads((tmp_path / "gecmis.json").read_text())["satirlar"]
    assert [s["gun"] for s in S] == [dun, BUGUN] and (tmp_path / "rapor" / f"{BUGUN}.txt").read_text() == a35.metin(g35.rapor(tmp_path, BUGUN))


def test_ertesi_gun_tek_yeni_rapor(tmp_path):
    g35.uret(tmp_path, girdi(gun(-1), olay=[olay(13, gun(-1))]))
    g35.uret(tmp_path, girdi(olay=[olay(12)]))
    assert sorted(p.name for p in (tmp_path / "rapor").glob("*.json")) == [f"{gun(-1)}.json", f"{BUGUN}.json"]
    F = g35.rapor(tmp_path, BUGUN)["fark"]
    assert F["var"] and F["olaylar"][0]["kayma_gun"] == 0 and not F["olaylar"][0]["yeni"]


def test_gecmisi_olmayan_ilk_gun(tmp_path):
    g35.uret(tmp_path, girdi())
    A = g35.rapor(tmp_path, BUGUN)
    assert not A["fark"]["var"] and "26 Aralık raporu yok; dünle karşılaştırma yapılamadı." in (tmp_path / "rapor" / f"{BUGUN}.txt").read_text()


def test_iki_gun_onceki_rapor_dun_yerine_gecmez(tmp_path):
    g35.uret(tmp_path, girdi(gun(-2)))
    g35.uret(tmp_path, girdi())
    assert not g35.rapor(tmp_path, BUGUN)["fark"]["var"]


def test_eski_rapor_bugunun_tarihiyle_sunulmaz(tmp_path, monkeypatch):
    g35.uret(tmp_path, girdi(gun(-1)))
    monkeypatch.setenv("HAVADRM_SIMDI", f"{BUGUN}T05:41:00+00:00")
    t = g35.bugunun(tmp_path)
    assert t == f"{BUGUN} raporu yok. En son rapor {gun(-1)} gününe ait."
    (tmp_path / "rapor" / f"{BUGUN}.json").write_bytes((tmp_path / "rapor" / f"{gun(-1)}.json").read_bytes())        # adı bugün, içi dün
    assert g35.rapor(tmp_path, BUGUN) is None


def test_eksik_rapor_gun_icinde_tamamlanir_tam_rapor_degismez(tmp_path):
    assert g35.uret(tmp_path, girdi(eksik_rapor=True))["durum"] == "eksik yazıldı"
    assert "Eksiklik sakin hava demek değildir" in (tmp_path / "rapor" / f"{BUGUN}.txt").read_text()
    assert g35.uret(tmp_path, girdi(eksik_rapor=True, saat="06:30"))["durum"] == "eksik rapor korundu"
    assert g35.uret(tmp_path, girdi(saat="07:00"))["durum"] == "eksik rapor tamamlandı"
    assert g35.uret(tmp_path, girdi(eksik_rapor=True, saat="08:00"))["durum"] == "bugünün raporu zaten var"
    assert g35.rapor(tmp_path, BUGUN)["tam"] and len(json.loads((tmp_path / "gecmis.json").read_text())["satirlar"]) == 1


def test_deneysel_gecmis_yalniz_tek_dosyayla_baska_makineye_tasinir(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    P = {("gefs16", "kar", 13): 12}
    g35.uret(a, girdi(gun(-1), pay=P))
    b.mkdir()
    (b / "gecmis.json").write_bytes((a / "gecmis.json").read_bytes())
    for k in (a, b):
        g35.uret(k, girdi())
    assert g35.rapor(a, BUGUN)["fark"] == g35.rapor(b, BUGUN)["fark"] and g35.rapor(b, BUGUN)["fark"]["var"]


def test_bozuk_gecmis_raporlardan_kurulur_ve_silinmez(tmp_path):
    g35.uret(tmp_path, girdi(gun(-1)))
    (tmp_path / "gecmis.json").write_text('{"satirlar": [')
    assert list(g35.gecmis(tmp_path)) == [gun(-1)] and (tmp_path / "gecmis.json.bozuk").exists()


def test_eski_satirlarin_olay_bilgisi_kalir(tmp_path):
    for i in range(-8, 1):
        g35.uret(tmp_path, girdi(gun(i), olay=[olay(12 - i, gun(i))]))
    S = g35.gecmis(tmp_path)
    assert S[gun(-8)]["urunler"] == {} and S[gun(-8)]["olaylar"][0]["id"] == 7 and S[gun(-5)]["urunler"]


# --- model aileleri ----------------------------------------------------------------------------------

def test_tek_aile():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 12}, urunler=("gefs16",)))
    z = kosul(A, "kar")
    assert z["hal"] == "tek veri" and list(z["aileler"]) == ["NCEP"] and "bütün dönemi ölçen başka aile yok" in a35.metin(A) and "yalnız GEFS" not in a35.metin(A)


def test_ayni_ailenin_iki_urunu_tek_gorus():
    A = a35.analiz(girdi(pay={("ifs_ens", "kar", 13): 30, ("aifs", "kar", 13): 31}, urunler=("ifs_ens", "aifs")))
    z = kosul(A, "kar")
    assert z["hal"] == "tek veri" and len(z["aileler"]["ECMWF"]["urun"]) == 2


def test_farkli_tarihli_iki_aile_uyumlu_sayilmaz():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 9): 25}, urunler=("gefs16", "ifs_ens")))
    assert kosul(A, "kar")["hal"] == "tek aile" and kosul(A, "kar")["aileler"]["ECMWF"]["hal"] == "görmüyor"           # 9. gün dönemin dışında
    assert "yalnız GEFS'te görünüyor; ECMWF'de hiçbir üye göstermiyor" in a35.metin(A)


def test_iki_uyumlu_aile():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 13): 25}, urunler=("gefs16", "ifs_ens")))
    assert kosul(A, "kar")["hal"] == "aynı gün" and kosul(A, "kar")["ortak_gunler"] == [gun(13)]


def test_model_itirazi_karsi_bulguya_ve_adaya_yazilir():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 12): 20}, urunler=("gefs16", "ifs_ens"), olay=[olay(oy={"NCEP": "destek", "ECMWF": "karşı"})]))
    K = {k["id"]: k for k in A["kanitlar"]}
    x = next(k for k in K.values() if k["konu"] == "kar" and k["urun"] == "gefs16")
    assert [K[i]["urun"] for i in x["celisen"]] == ["ifs_ens"]
    o = A["olaylar"][0]
    assert o["karsi"] == ["ECMWF"] and not o["bildirim_karari"]["haber"] and o["teshis"]["makine_durumu"] == uyari.AYRI


def test_eski_kosu_destek_sayilmaz():
    G = girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 13): 25}, urunler=("gefs16", "ifs_ens"))
    G["kaynaklar"][1]["baslangic"] = f"{gun(-4)}T00:00+00:00"
    A = a35.analiz(G)
    z = kosul(A, "kar")
    assert z["hal"] == "tek veri" and "koşu eski" in z["disarda"][0]["neden"]


def test_bildirim_karari_mevcut_kuraldan_okunur_rapor_haber_uretmez(tmp_path):
    o = olay()
    G = girdi(olay=[o])
    once = json.dumps(G, sort_keys=True)
    A = a35.analiz(G)
    k = uyari.karar(copy.deepcopy(o), date.fromisoformat(BUGUN))
    assert A["olaylar"][0]["bildirim_karari"] == {"haber": k["haber"], "neden": k["neden"], "verildi": None} and k["haber"]
    assert A["bildirim_uretir"] is False and A["olaylar"][0]["takvim"]["bildirim"] is None and json.dumps(G, sort_keys=True) == once


def test_ilk_sinyal_iki_aile_ve_bildirim_ayri():
    A = a35.analiz(girdi(olay=[olay(onay=gun(-3), haber=gun(-1))]))
    assert A["olaylar"][0]["takvim"] == {"ilk_sinyal_kosu": gun(-8), "ilk_gorulen_gun": gun(-7), "iki_aile": gun(-3), "bildirim": gun(-1)}
    assert "İlk sinyal 19 Aralık koşusu. İki aile desteği: 24 Aralık. Bildirim: 26 Aralık." in a35.metin(A)


def test_yirmi_gunden_uzak_aday_sessiz():
    A = a35.analiz(girdi(olay=[olay(27)]))
    assert A["olaylar"][0]["sessiz"] and "Sessiz izleme" in a35.metin(A) and not a35.analiz(girdi(olay=[olay(12)]))["olaylar"][0]["sessiz"]


# --- ölçekler ve eksik veri --------------------------------------------------------------------------

def test_gecis_var_istanbul_yagisi_yoksa_kar_belirsiz():
    G = girdi(pay={(u, "gecis", 11): 25 for u in ("gefs16", "ifs_ens")} | {(u, "gecis", 12): 25 for u in ("gefs16", "ifs_ens")} | {(u, "soguma", 13): 20 for u in N}, urunler=("gefs16", "ifs_ens"))
    for u in G["urunler"].values():
        u["alan"].pop("yagis")
        for r in u["gun"].values():
            r.pop("yagis")
    A = a35.analiz(G)
    s = A["inceleme"]["sonuc"]
    assert kosul(A, "gecis")["hal"] == "aynı gün" and s["kar"]["hal"] == s["birikme"]["hal"] == "belirsiz" and "yağış verisi yok" in s["kar"]["neden"]
    assert "Kapıda geçiş görülmesi bu eksiği kapatmaz" in a35.metin(A)


def test_gecerli_sifir_yagis_veri_eksigi_degildir():
    A = a35.analiz(girdi())
    z = kosul(A, "yagis")
    assert z["hal"] == "yok" and z["aileler"]["NCEP"]["urun"][0]["uye"] == [0, 31] and A["inceleme"]["sonuc"]["kar"]["hal"] == "yok"
    assert "En az 1 mm" not in a35.metin(A) and "GEFS 0/31" in a35.metin(A)


def test_baska_bolgenin_ve_baska_gunun_yagisi_olaya_baglanmaz():
    G = girdi()
    D = a35.Defter(G)
    seri = {gun(13): [30, 31]}
    D.ekle("yerel", "yagis", "yağış", "gefs16", "Balkanlar", (gun(13), gun(13)), uye=[30, 31], seri=seri, deger=.97)
    D.ekle("yerel", "yagis", "yağış", "gefs16", "İstanbul", (gun(3), gun(3)), uye=[30, 31], seri={gun(3): [30, 31]}, deger=.97)
    z = next(z for z in a35.gostergeler(D, D.L, gun(12), gun(14)) if z["k"] == "yagis")
    assert z["hal"] == "belirsiz" and not z["aileler"]


def test_sogumasi_ayri_kosul_rota_iddiasi_yok():
    A = a35.analiz(girdi(pay={("gefs16", "balkan_kapi", 12): 20, ("gefs16", "gecis", 12): 20}))
    assert kosul(A, "gecis")["hal"] != "yok" and kosul(A, "soguma")["hal"] == "yok"
    assert "hava kütlesinin rotası izlenmedi" in a35.metin(A)


def test_eksik_ivt_kar_kosulunu_degistirmez():
    P = {("gefs16", "kar", 13): 15}
    a, b = a35.analiz(girdi(pay=P)), a35.analiz(girdi(pay=P, ivt={"blok": [{"start": f"{gun(12)}T00:00+00:00", "end": f"{gun(13)}T00:00+00:00", "value": 0.0}], "eksik": None}))
    I = lambda A: next(k for k in A["kanitlar"] if k["konu"] == "ivt")
    assert I(a)["deger"] is None and I(a)["eksik"] and I(b)["deger"] == 0.0 and not I(b)["eksik"]                        # eksik ile geçerli sıfır ayrı
    hal = lambda A: [(z["k"], z["hal"]) for z in A["inceleme"]["gostergeler"]]
    assert hal(a) == hal(b)


def test_kar_ile_yerde_tutunma_ayri():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 13): 25}, urunler=("gefs16", "ifs_ens")))
    s = A["inceleme"]["sonuc"]
    assert s["kar"]["hal"] == "aynı gün" and s["birikme"]["hal"] == "yok" and any(k["konu"] == "yuzey" and k["eksik"] for k in A["kanitlar"])


def test_baglam_ve_karar_ayri_yazilir():
    A = a35.analiz(girdi(hareket={"kosu": BUGUN, "haftalar": [{"start": gun(8), "end": gun(14), "ad": "4–10 Ocak", "duzey": "olağan", "puan": 2, "isaret": [{"k": "ural", "p": .43, "hep": .2, "g": 2}]}]}))
    R = {k["konu"]: k["rol"] for k in A["kanitlar"]}
    assert R["ao"] == R["mjo"] == R["gecis"] == R["blok"] == "bağlam" and R["kar"] == R["isaret_ural"] == R["ec46_desen"] == "karar"
    assert all(k["karar_yeri"] for k in A["kanitlar"] if k["rol"] == "karar")


def test_her_iddia_kanita_izlenir():
    import re
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 12}, olay=[olay()]))
    K = {k["id"]: k for k in A["kanitlar"]}
    M = set(re.findall(r"K\d{2,}", a35.metin(A)))
    assert M and M <= set(K) and len(K) == len(A["kanitlar"])
    assert all({"deger", "birim", "aile", "kaynak", "bolge", "gecerli", "eksik", "rol", "erisim", "celisen"} <= set(k) for k in K.values())
    assert all(k["eksik"] or k["bulgu"] for k in K.values())


def test_aday_yoksa_acikca_soylenir_veri_yoksa_sakin_denmez():
    A = a35.analiz(girdi())
    assert A["aktif_aday"] == 0 and A["ozet"][0] == "Önümüzdeki 35 günde izlemeye alınmış aktif aday yok."
    G = girdi(hareket=None)
    next(r for r in G["kaynaklar"] if r["ad"] == a35.KAYNAK["gefs35"]).update(durum="eksik")
    B = a35.analiz(G)
    assert B["aktif_aday"] is None and "söylenemiyor" in B["ozet"][0] and not B["tam"]


@pytest.mark.parametrize("k", [{}, {"olay": [olay()]}, {"olay": [olay(), olay(25, id=8)]}, {"pencere": None}, {"urunler": ("gefs16",)}, {"hareket": None}])
def test_ozet_en_cok_uc_kisa_cumle_yuzde_bos(k):
    A = a35.analiz(girdi(**k))
    assert 1 <= len(A["ozet"]) <= 3 and all(len(s) <= 200 and s.endswith(".") and ". " not in s for s in A["ozet"]), A["ozet"]
    assert A["olasilik"]["deger"] is None and "doğrulanmış geçmiş yok" in a35.metin(A)


# --- veri kesimi -------------------------------------------------------------------------------------

def test_sonradan_ulasan_veri_kullanilmaz():
    P = {("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 13): 40}
    G = girdi(pay=P, urunler=("gefs16", "ifs_ens"))
    G["kaynaklar"][1] |= {"yayin": f"{BUGUN}T08:21+00:00", "indirme": f"{BUGUN}T11:00+00:00"}
    A = a35.analiz(G)
    assert kosul(A, "kar")["hal"] == "tek veri" and all(k["deger"] is None for k in A["kanitlar"] if k["urun"] == "ifs_ens")
    assert "ifs_ens" not in A["satir"]["urunler"] and not any("ifs_ens" in x["modeller"] for x in A["takvim"]) and not A["gecmis_sinavi"]["uygun"]
    assert "veri kesiminden sonra" in a35.metin(A)


def test_kesimden_sonra_yayimlanan_kosunun_oyu_ve_adayi_sayilmaz():
    G = girdi(olay=[olay()])
    s = lambda ad: next(r for r in G["kaynaklar"] if r["ad"] == a35.KAYNAK[ad])
    s("destek_ifs_ens")["yayin"] = f"{BUGUN}T08:21+00:00"
    o = a35.analiz(G)["olaylar"][0]
    assert o["destek"] == ["NCEP"] and o["aileler"]["ECMWF"]["neden"] == "veri kesiminden sonra yayımlandı"
    s("gefs35")["yayin"] = f"{BUGUN}T08:21+00:00"
    A = a35.analiz(G)
    assert A["olaylar"] == [] and A["aktif_aday"] is None and not A["tam"]


def test_bilinmeyen_zaman_uydurulmaz_ve_sinava_girmez():
    G = girdi()
    G["kaynaklar"][0] |= {"yayin": None, "indirme": f"{BUGUN}T09:00+00:00"}
    A = a35.analiz(G)
    r = next(r for r in A["kaynaklar"] if r["ad"] == "GEFS topluluğu")
    assert r["yayin"] is None and r["erisim"] == "kanıtlanamıyor" and A["gecmis_sinavi"]["disarida"] == ["GEFS topluluğu"]
    assert a35.erisim(kaynak("x", yayin=None), G["kesim"])[0] == "kanıtlı" and a35.erisim(kaynak("x", yayin="05:00", indirme="09:00"), G["kesim"])[0] == "kanıtlı"
    assert a35.analiz(girdi())["gecmis_sinavi"]["uygun"] and not a35.analiz(girdi(yeniden_kurulan="sonradan"))["gecmis_sinavi"]["uygun"]


# --- dünden fark -------------------------------------------------------------------------------------

def iki_gun(x, y):
    dun = a35.analiz(x)
    return a35.analiz(y, dun["satir"], 1)


def test_kaynak_kaybolunca_sahte_zayiflama_olusmaz():
    d = gun(-1)
    x = girdi(d, pay={("gefs16", "kar", 14): 15, ("ifs_ens", "kar", 14): 40}, urunler=("gefs16", "ifs_ens"), pencere=(13, 15), olay=[olay(13, d)])
    y = girdi(pay={("gefs16", "kar", 13): 15}, urunler=("gefs16",), olay=[olay(12, oy={"NCEP": "destek", "ECMWF": "eksik"})])
    A = iki_gun(x, y)
    o = A["fark"]["olaylar"][0]
    assert {f["urun"] for f in o["fiziksel"]} == {"gefs16"} and all(f["yon"] == "benzer" for f in o["fiziksel"])
    assert "ECMWF verisi bugün yok; desteğini çekmiş sayılmadı." in o["oy"] and any("zayıflama sayılmadı" in n for n in o["notlar"])
    assert "ECMWF topluluğu (IFS ENS)" in A["fark"]["kaynak"]["eksilen"] and "Bu bir zayıflama değildir" in a35.metin(A)


def test_fiziksel_bulgu_gercekten_degisince_ayni_gunlerde_aciklanir():
    d = gun(-1)
    x = girdi(d, pay={("gefs16", "soguma", 14): 20, ("gefs16", "soguma", 25): 31}, pencere=(13, 15))            # 25. gün pencere dışında, karışmamalı
    y = girdi(pay={("gefs16", "soguma", 13): 5})
    F = iki_gun(x, y)["fark"]["inceleme"]["fiziksel"]
    f = next(f for f in F if f["konu"] == "soguma" and f["urun"] == "gefs16")
    assert f["dun"] == [20, 31] and f["bugun"] == [5, 31] and f["yon"] == "azaldı" and f["bolge"] == "İstanbul" and f["gunler"] == [gun(12), gun(14)]
    assert "İstanbul'da −8 °C 20/31 (9 Ocak) → 5/31 (9 Ocak)" in a35.metin(iki_gun(x, y))


def test_tarih_kaymasi_ve_karsi_gorus_ayri():
    d = gun(-1)
    A = iki_gun(girdi(d, olay=[olay(13, d)]), girdi(olay=[olay(14, oy={"NCEP": "destek", "ECMWF": "karşı"})]))
    o = A["fark"]["olaylar"][0]
    assert o["kayma_gun"] == 2 and o["oy"][0] == "ECMWF dün destek, bugün karşı." and "2 gün ileri kaydı" in a35.metin(A)


def test_ayni_kosu_yeni_bilgi_sayilmaz():
    d = gun(-1)
    y = girdi()
    for r in y["kaynaklar"]:
        r["baslangic"] = f"{d}T00:00+00:00"
    assert all(f["ayni_kosu"] for f in iki_gun(girdi(d), y)["fark"]["inceleme"]["fiziksel"])


# --- mevcut akış -------------------------------------------------------------------------------------

def test_kapaliyken_hicbir_sey_cagrilmaz(monkeypatch, tmp_path):
    cagri = []
    monkeypatch.setattr(app_data, "snow_docs", lambda *a: cagri.append(a) or {})
    monkeypatch.setattr(g35, "gunun_raporu", lambda *a, **k: pytest.fail("kapalıyken çağrıldı"))
    assert "gunluk35" not in app_data.build("kar", str(tmp_path)) and len(cagri[0]) == 2


def test_acikken_belgeler_ayni_hata_raporu_dusurmez(monkeypatch, tmp_path):
    D = {"snow": {"days": [], "karar": {}, "generated": "x"}, "history": {"date": BUGUN, "p": {}}}
    monkeypatch.setenv("HAVADRM_SIMDI", f"{BUGUN}T05:41:00+00:00")
    monkeypatch.setattr(app_data, "snow_docs", lambda e, g=(), ham=None: (ham.update(rep={}) if ham is not None else None) or copy.deepcopy(D))
    monkeypatch.setattr(app_data.nobet, "pencere", lambda *a: None)
    monkeypatch.setattr(a35, "analiz", lambda *a: 1 / 0)
    a = app_data.build("kar", str(tmp_path / "a"), arsivle=False)
    b = app_data.build("kar", str(tmp_path / "b"), arsivle=False, gunluk35=str(tmp_path / "g"))
    assert b["gunluk35"]["durum"].startswith("hata") and b["errors"] == a["errors"] and b["bildirim"] == a["bildirim"]
    for f in ("snow.json", "history.json", "status_kar.json"):
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes()


def test_sabah_saatinden_once_yazilmaz(monkeypatch, tmp_path):
    monkeypatch.setenv("HAVADRM_SIMDI", f"{BUGUN}T05:40:00+00:00")                       # 08.40 İstanbul
    assert "gelmedi" in g35.gunun_raporu(str(tmp_path), {}, {}, False, [])["durum"] and not (tmp_path / "rapor").exists()
    monkeypatch.setenv("HAVADRM_GUNLUK35_SAAT", "07:00")
    assert "gelmedi" not in g35.gunun_raporu(str(tmp_path), {}, {}, False, [])["durum"] and g35.saat() == "07:00"


def test_uye_sayilari_payda_uydurulmaz():
    d = date.fromisoformat(BUGUN)
    ham = {"kar": {"NCEP GEFS": {d: {"members": 30, "p_snow": .4, "p_precip": 0.0, "p_cold": None, "t850_q": [0, 0, -2.04, 0, 0]}}},
           "gecis": {"NCEP GEFS": {d: {"kapsam": [30, 28, 31], "p_gate": .1, "p_nw": .1, "p_ne": 0.0, "p_reach_ist": None, "balkan_t850": -5.0, "kirim_t850": float("nan")}}},
           "desen": {"NCEP GEFS": {d: {"p_trough": .123, "p_ridge": 6 / 31}}}}
    r = g35.urunler(ham, d)["gefs16"]["gun"][BUGUN]
    assert r["kar"] == [12, 30] and r["yagis"] == [0, 30] and "soguma" not in r and "sira" not in r and "kirim_t" not in r and "oluk" not in r and r["sirt"] == [6, 31] and r["t850"] == -2.0
    assert a35.uye([12, 30]) == "geçerli 30 üyeden 12'si" and a35.uye([40, 50]).endswith("40'ı") and a35.uye([6, 9]).endswith("6'sı")


def test_kayitli_girdi_komutu_ag_kullanmaz(tmp_path, monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *a, **k: pytest.fail("ağ isteği"))
    f = tmp_path / "girdi.json"
    f.write_text(json.dumps(girdi()))
    t = g35.komut(str(tmp_path / "k"), str(f))
    assert t.startswith("[yazıldı]") and "KISA ÖZET" in t and g35.komut(str(tmp_path / "k"), str(f)).startswith("[bugünün raporu zaten var]")


def test_one_cikan_aday_bildirimi_ve_destegi_olandir():
    A = a35.analiz(girdi(olay=[olay(10, id=3, oy={"NCEP": "destek"}), olay(12, id=4), olay(20, id=5, haber=gun(-1), onay=gun(-2))]))
    assert [o["id"] for o in A["olaylar"]] == [5, 4, 3] and "3 takip kaydı var" in A["ozet"][0]
    assert a35.metin(A).count("Sayıları JSON dosyasında") == 2


def test_metindeki_farkin_tarihi_karsilastirilan_ortak_gunlerdir():
    d = gun(-1)
    A = iki_gun(girdi(d, pay={("gefs16", "kar", 13): 15}), girdi(pencere=(13, 15)))
    t = a35.metin(A)
    assert "İncelenen dönem, GEFS, 9–11 Ocak: " in t and "İncelenen dönem, ECMWF IFS, 9 Ocak: " in t        # dünkü IFS 9 Ocak'ta biter


@pytest.mark.parametrize("ad,gunler", [("bugun", ["2026-12-27_1240Z"]), ("aralik", ["2026-12-26_0541Z", "2026-12-27_0541Z"]), ("kasim", ["2026-11-25_0541Z", "2026-11-26_0541Z"])])
def test_gercek_ornekler_ayni_metni_verir(tmp_path, ad, gunler):
    """Depodaki örnekler gerçek girdiden kurulmuştur; aynı girdi aynı raporu vermeli."""
    k = ORNEK / ad
    for d in gunler:
        g35.uret(tmp_path, json.loads((k / f"{d}.girdi.json").read_text()))
        assert (tmp_path / "yeniden/rapor" / f"{d[:10]}.txt").read_text() == (k / f"{d}.txt").read_text()
    A = g35.rapor(tmp_path / "yeniden", gunler[-1][:10])
    assert A["fark"]["var"] == (len(gunler) == 2) and not A["gecmis_sinavi"]["uygun"]                       # sonradan kuruldu
    if ad == "kasim":
        o = A["olaylar"][0]
        assert o["takvim"] == {"ilk_sinyal_kosu": "2026-11-24", "ilk_gorulen_gun": "2026-11-25", "iki_aile": "2026-11-25", "bildirim": "2026-11-26"}


# --- 7A.1: aynı gün, aynı üye, aynı olay ----------------------------------------------------------------

KOSU = f"{BUGUN}T00:00+00:00"


def uyeli(gunler, u="gefs16", kapi=None, saat=None, kosu=None, konu="kar", n=4):
    """gunler: {gün numarası: gösteren üyelerin sırası}. Olmayan gün verisi olmayan gündür. kapi: {gün: {hedef gün: üyeler}}."""
    b = lambda L: format(sum(1 << i for i in L), "x")
    I = {gun(d): {"n": n, "saat": (saat or {}).get(d, 24), "gecerli": b(range(n))} | {q: b(L if q == konu else []) for q in ("kar", "birikme", "soguma", "yagis", "birlikte")} for d, L in gunler.items()}
    K = {gun(d): {"n": n, "gecerli": b(range(n)), "ist_tam": b(range(n)), "nw": b({i for L in H.values() for i in L}), "ne": "0", "hedef": {gun(h): {"nw": b(L), "ne": "0"} for h, L in H.items()}} for d, H in (kapi or {}).items()}
    return {"uyeler": {u: {"ist": I, "kapi": K}}, "koken": {u: {"parca": [], "gun": {gun(d): [(kosu or {}).get(d, KOSU)] for d in {*gunler, *(kapi or {})}}}}}


def test_ayri_gunlerin_zirveleri_ayni_tarihe_destek_sayilmaz():
    """GEFS'in zirvesi 14., IFS'inki 12. gün: ikisi de ölçütü geçse bile aynı tarihli destek değildir; aynı günün sayıları ayrıca yazılır."""
    P = {("gefs16", "kar", 14): 10, ("gefs16", "kar", 12): 3, ("ifs_ens", "kar", 12): 21, ("ifs_ens", "kar", 14): 2}
    A = a35.analiz(girdi(pay=P, urunler=("gefs16", "ifs_ens")))
    z = kosul(A, "kar")
    assert z["hal"] == "ayrı gün" and z["ortak_gunler"] == [] and z["ayni_gun"] == {"gun": gun(12), "uye": {"gefs16": [3, 31], "ifs_ens": [21, 50]}}
    t = a35.metin(A)
    assert "farklı günlerde" in t and "Aynı gün, 8 Ocak: GEFS 3/31, ECMWF IFS 21/50." in t


def test_zayif_sinyal_varken_yalniz_bir_aile_denmez():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 3, ("ifs_ens", "kar", 13): 21}, urunler=("gefs16", "ifs_ens")))
    t = a35.metin(A)
    assert kosul(A, "kar")["hal"] == "eşik" and "Yerel kar: ECMWF'de belirgin, GEFS'te daha zayıf." in t and "yalnız ECMWF" not in t
    assert "Günlük %25 ölçütünü geçen aile: ECMWF (9 Ocak, %42)." in t


def test_atmosfer_yerel_kar_ve_birikim_ayri_cumlelerde():
    A = a35.analiz(girdi(pay={("ifs_ens", "kar", 12): 21, ("ifs_ens", "birikme", 12): 8}, urunler=("gefs16", "ifs_ens"), olay=[olay(12)]))
    assert "atmosfer düzenini GEFS ve ECMWF destekliyor" in A["ozet"][0] and " kar" not in A["ozet"][0] and A["ozet"][1] == "Yerel kar için en güçlü gün 8 Ocak, GEFS 0/31, ECMWF IFS 21/50 üye."
    t = a35.metin(A)
    assert "Kar oyu değildir." in t and "\nYerel kar: " in t and "\nYerde birikim: hiçbir ailede belirgin değil" in t


def test_gostergeler_zorunlu_zincir_gibi_anlatilmaz():
    A = a35.analiz(girdi(pay={("ifs_ens", "kar", 13): 21}, urunler=("gefs16", "ifs_ens")))
    t = a35.metin(A)
    assert "Birlikte gereken" not in t and "kar hesabının ön şartı değildir" in t and A["inceleme"]["sonuc"]["birlikte"]["deger"] is None and "Birlikte gerçekleşme hesaplanamadı." in t
    assert kosul(A, "soguma")["hal"] == "yok" and kosul(A, "kar")["hal"] == "tek aile"                       # −8 °C hiç yokken kar göstergesi sürer
    assert "≤ −3 °C ve ıslak termometre ≤ 1 °C" in A["olcutler"]["kar"]["degisken"] and set(A["olcutler"]) == set(a35.GOSTERGE)


def test_oncu_gun_yalniz_ayni_uyede_ve_48_saatte_baglanir():
    """10. günün geçişi A ve B üyelerinde; yalnız A'nın soğuması dönemin (12–14) içinde. C dönem içinden bağlanır."""
    G = girdi(pay={("gefs16", "gecis", 10): 2, ("gefs16", "gecis", 12): 1}, urunler=("gefs16",)) | uyeli({}, kapi={10: {11: [1], 12: [0]}, 11: {}, 12: {13: [2]}, 13: {}, 14: {}})
    r = a35.gecis_bagi(G, "gefs16", gun(12), gun(14))
    assert (r["oncu"], r["icinde"], r["toplam"], r["uye"]) == (1, 1, 2, 4) and r["oncu_gun"][gun(10)] == [2, 4] and r["hedef"][gun(10)] == {gun(12): 1}
    t = a35.metin(a35.analiz(G))
    assert "Öncü günler, dönemin geçişi sayılmaz: 6 Ocak GEFS 2/4" in t and "6 Ocak → 8 Ocak 1 üye" in t
    v = a35.analiz({k: x for k, x in G.items() if k not in ("uyeler", "koken")})
    assert v["inceleme"]["gecis"]["gefs16"]["toplam"] is None and "geçiş bu döneme bağlanamadı" in a35.metin(v) and kosul(v, "gecis")["aileler"]["NCEP"]["urun"][0]["uye"] == [1, 31]


def test_gecis_bagi_baska_kosunun_uyesine_kurulmaz():
    G = girdi() | uyeli({}, kapi={10: {12: [0]}, 11: {}, 12: {}, 13: {}, 14: {}}, kosu={12: f"{gun(-1)}T00:00+00:00"})
    r = a35.gecis_bagi(G, "gefs16", gun(12), gun(14))
    assert r["toplam"] is None and "başka koşunun üyesi" in r["neden"]


def test_kismi_kapsam_donem_sonucu_gibi_yazilmaz():
    G = girdi(b=BUGUN, pay={("ifs_ens", "kar", 14): 30}, urunler=("gefs16", "ifs_ens"), pencere=(14, 16))
    A = a35.analiz(G)
    z = kosul(A, "kar")["aileler"]["ECMWF"]["urun"][0]
    assert (z["olculen_gun"], z["gunler"]) == (1, 3) and "(3 günün 1 günü ölçüldü)" in a35.metin(A)
    k = next(k for k in A["kanitlar"] if k["id"] == z["kanit"])
    assert "3 günün yalnız 1 günü ölçüldü, dönem sonucu değil" in k["bulgu"]
    B = a35.analiz(girdi(pay={("gefs16", "kar", 15): 20}, urunler=("gefs16", "ifs_ens"), pencere=(14, 16)))
    assert kosul(B, "kar")["hal"] == "tek veri" and "ECMWF'de hiçbir üye göstermiyor" not in a35.metin(B)      # tek gün ölçen aile "görmüyor" sayılmaz


# --- 7A.1: özetin hesabı -------------------------------------------------------------------------------

def test_dort_uye_ornegi_iki_gunde_de_goruleni_bir_kez_sayar():
    """A, B 1. gün; B, C 2. gün → günlük en çok 2/3, dönemde 3/3."""
    r = a35.donem(uyeli({12: [0, 1], 13: [1, 2]}, n=3), "gefs16", "kar", gun(12), gun(13))
    assert (r["gosteren"], r["uye"], r["bilinmiyor"]) == (3, 3, 0)


def test_eksik_gunu_olan_ve_gostermeyen_uye_bilinmiyor_kalir():
    G = uyeli({12: [0, 1], 13: [1, 2]})
    G["uyeler"]["gefs16"]["ist"][gun(13)]["gecerli"] = "7"                               # D'nin 2. günü yok
    r = a35.donem(G, "gefs16", "kar", gun(12), gun(13))
    assert (r["gosteren"], r["gostermeyen"], r["bilinmiyor"], r["uye"]) == (3, 0, 1, 4)
    r = a35.donem(uyeli({12: [0], 13: []}, saat={13: 23}), "gefs16", "kar", gun(12), gun(13))
    assert (r["gosteren"], r["gostermeyen"], r["bilinmiyor"]) == (1, 0, 3) and r["kismi_gun"] == {gun(13): 23}
    assert a35.donem(uyeli({12: [0]}), "gefs16", "kar", gun(12), gun(13))["bilinmiyor"] == 3            # ikinci gün hiç yok


def test_iki_kosudan_birlesen_donemde_uyeler_eslenmez():
    r = a35.donem(uyeli({12: [0], 13: [0]}, kosu={13: f"{gun(-1)}T00:00+00:00"}), "gefs16", "kar", gun(12), gun(13))
    assert r["gosteren"] is None and "farklı koşulardan" in r["neden"]


def _sayimli(uye_):
    G = girdi(pay={("gefs16", "kar", 12): 2, ("gefs16", "kar", 13): 2}, urunler=("gefs16",)) | uyeli({12: [0, 1], 13: [1, 2], 14: []})
    G["pencere"] |= {"uye": uye_, "modeller": ["gefs16"]}
    return G


def test_ozetteki_toplam_yalniz_uyelerden_dogrulaninca_yazilir():
    A = a35.analiz(_sayimli([3, 4]))
    assert A["inceleme"]["sayim"]["dogrulandi"] and "en az bir gününde kar gösteren üye 3/4: GEFS 3/4" in A["ozet"][1] and "Toplam 3/4: 3." in a35.metin(A)
    B = a35.analiz(_sayimli([4, 4]))
    assert not B["inceleme"]["sayim"]["dogrulandi"] and "4/4" not in " ".join(B["ozet"]) and "üyelerden sayılan 3/4" in a35.metin(B)
    G = {k: v for k, v in _sayimli([3, 4]).items() if k not in ("uyeler", "koken")} | {"sema": "gunluk35/1"}
    C = a35.analiz(G)                                                                          # 7A'nın eski girdisi: okunur, toplam doğrulanamaz
    assert "3/4" not in " ".join(C["ozet"]) and "Dönem toplamı doğrulanamadı" in a35.metin(C)


@pytest.mark.parametrize("ham,ornek,a,b,toplam,bilinmiyor", [("2026-12-27_0541Z", "aralik", "2027-01-07", "2027-01-09", (14, 81), 0), ("2026-12-27_1240Z", "bugun", "2027-01-08", "2027-01-10", (32, 153), 44),
                                                         ("2026-11-26_0541Z", "kasim", "2026-12-02", "2026-12-08", (41, 81), 0)])
def test_gercek_toplamlar_ham_veriden_bagimsiz_hesapla_ayni(ham, ornek, a, b, toplam, bilinmiyor):
    """Kontrol betiği paketin hesap kodunu kullanmaz; dört noktanın ham üye değerlerinden sayar."""
    import importlib.util
    s = importlib.util.spec_from_file_location("kontrol35", ORNEK.parents[1] / "araclar/gunluk35_kontrol.py")
    K = importlib.util.module_from_spec(s)
    s.loader.exec_module(K)
    H = K.say(str(ORNEK / "ham" / f"{ham}.npz"), a, b)
    G = json.loads((ORNEK / ornek / f"{ham}.girdi.json").read_text())
    kod = {"ECMWF IFS": "ifs_ens", "GEFS": "gefs16", "ECMWF AIFS": "aifs", "GEM": "gem"}
    if ornek == "bugun":                                                                       # 7A.1'de 33 göstermiyor, 88 bilinmiyordu: IFS'in son saati okunmuyordu. AIFS'in o saatini kaynak vermemişti
        assert H["modeller"]["ECMWF AIFS"]["gunun_saati"][b] == 23 and "32 gösteriyor, 77 göstermiyor, 44 bilinmiyor" in (ORNEK / ornek / f"{ham}.txt").read_text()
    assert (H["kar_toplami"]["gosteren"], H["kar_toplami"]["uye"], H["kar_toplami"]["bilinmiyor"]) == (*toplam, bilinmiyor)
    for ad, r in H["modeller"].items():
        for q in K.KONU:
            for g, x in r["konu"][q]["gun [gösteren, geçerli, geçersiz]"].items():
                if r["gunun_saati"][g] < 24 and q != "soguma":                                 # eksik günün birikimi günlük sayı olarak verilmez
                    assert q not in G["urunler"][kod[ad]]["gun"][g]
                    continue
                assert G["urunler"][kod[ad]]["gun"][g][q] == x[:2], (ad, q, g)
            d = a35.donem(G, kod[ad], q, a, b)
            assert (d["gosteren"], d["uye"]) == (r["konu"][q]["donemde_en_az_bir"]["gosteren"], r["konu"][q]["donemde_en_az_bir"]["uye"]), (ad, q)
    if G["pencere"] and [G["pencere"]["start"], G["pencere"]["end"]] == [a, b]:
        assert tuple(G["pencere"]["uye"]) == toplam


# --- 7A.1: kimlik, yön, kalan süre ----------------------------------------------------------------------

def test_eslesme_kaybi_ne_zayiflama_ne_guclenme():
    iz = [[gun(-3), 6, gun(12)], [gun(-1), 8, gun(12)]]
    A = a35.analiz(girdi(olay=[olay(12, iz=iz, kacan=1)]))
    o, t = A["olaylar"][0], a35.metin(A)
    assert o["yon"] == "belirsiz" and o["puan"] == 6 and o["ayni_tarih_puani"] == 8 and o["eslesme"]["tur"] == "önceki kayıt"
    assert "Bu koşuda ayrı eşleşme yok. Aynı tarihlerdeki puan 6 → 8, arttı; son eşleşme 24 Aralık koşusu. Sistemin yönü belirsiz." in t
    # 7A.2: motor da artık zayıflama yazmıyor; eşleşme ile aynı tarihlerin puanı ayrı
    assert o["teshis"]["makine_durumu"] != uyari.ZAYIF and o["teshis"]["eslesme"]["durum"] == "belirsiz" and (o["teshis"]["iz"], o["teshis"]["kars"]) == (iz[:1], iz[1:]) and "sistemin yönü belirsiz" in A["ozet"][0] and "zayıflıyor" not in A["ozet"][0]


def test_motorun_en_kucuk_ornegi_puani_artan_eslesmeyen_kayit_zayifliyor_yazilmaz():
    """7A.1'de bu kayıt hem “Zayıflıyor” hem “Güçleniyor” alıyordu; 7A.2'de yönü belirsizdir ve nedeni ayrı yazar."""
    o = olay(12, iz=[[gun(-3), 6, gun(12)], [gun(-1), 8, gun(12)]], kacan=1)
    k = uyari.karar(o, date.fromisoformat(BUGUN))
    assert not {uyari.ZAYIF, uyari.GUCLU} & set(k["haller"]) and not k["haber"] and "aynı tarihlerin şimdiki puanı 8" in k["neden"]
    assert uyari.karar(o | {"kacan": 0}, date.fromisoformat(BUGUN))["haber"]


def test_yakin_pencerenin_hangi_kayda_yazildigi_gosterilir():
    W = {"kosu": gun(-1), "puan": {}, "aday": [{"c": gun(12), "puan": 9, "z": [1.0, 1, 1, 1, 1, 1, 1, 0.9]}]}
    z = [1.0, 1, 1, 1, 1, 1, 1, 0.8]
    A = a35.analiz(girdi(pencereler=W, olay=[olay(12, id=2, z=z), olay(13, id=3, z=z, kacan=1, iz=[[gun(-2), 6, gun(13)], [gun(-1), 8, gun(13)]])]))
    o = next(o for o in A["olaylar"] if o["id"] == 3)
    assert o["eslesme"]["yakin"][0]["kayit"] == 2 and o["eslesme"]["yakin"][0]["uyar"] == (sistem_takip._uyar(o | {"z": z, "ilk": gun(13)}, {"c": date.fromisoformat(gun(12)), "z": W["aday"][0]["z"]}) is not None)
    r, = A["kayit_iliskileri"]
    assert r["kayit"] == [2, 3] and r["ortak_gun"] == 6 and "2 numaraya yazıldı" in r["neden"][0]
    assert "2 takip kaydı var; kaç ayrı sistem oldukları bilinmiyor" in a35.metin(A) and A["aktif_aday"] == 2


def test_haberin_dayanagi_mevcut_kuralin_degerleridir():
    A = a35.analiz(girdi(olay=[olay(12, iz=[[gun(-3), 8, gun(12)], [gun(-1), 7, gun(12)]], haber=BUGUN)]))
    t = a35.metin(A)
    assert "24 Aralık (8), 26 Aralık (7) (gereken en az iki koşu; puanın artması gerekmez)" in t and "Son yedi günün puanı 8 → 7; takip bunu güçlenme ya da zayıflama saymıyor." in t


@pytest.mark.parametrize("b,a,s,beklenen", [
    ("2026-11-26", "2026-12-02", "2026-12-08", "6–12 gün"), ("2026-11-26", "2026-12-08", "2026-12-14", "12–18 gün"), ("2026-11-26", "2026-12-09", "2026-12-15", "13–19 gün"),
    ("2026-11-26", "2026-11-30", "2026-12-06", "4–10 gün"), ("2026-12-27", "2026-12-25", "2026-12-31", "2 gün önce başladı, 4 gün sonra bitiyor"), ("2026-12-27", "2026-12-27", "2027-01-02", "bugün başlıyor, 6 gün sonra bitiyor"),
    ("2026-12-27", "2026-12-21", "2026-12-27", "6 gün önce başladı, bugün bitiyor"), ("2026-12-28", "2027-01-01", "2027-01-07", "4–10 gün"), ("2028-02-26", "2028-02-28", "2028-03-05", "2–8 gün"), ("2027-02-26", "2027-02-28", "2027-03-06", "2–8 gün")])
def test_kalan_sure_baslangic_ve_bitisten(b, a, s, beklenen):
    r = a35.kalan(date.fromisoformat(b), a, s)
    assert r["metin"] == beklenen and r["orta_gun"] * 2 == r["baslangic"] + r["bitis"]


# --- 7A.1: zaman ve kaynak güvenilirliği ------------------------------------------------------------------

def test_dosya_kosu_ve_karar_uygunlugu_ayri_alanlardir():
    G = girdi(jet=[{"start": gun(10), "end": gun(16), "south": .4, "north": .3, "ns": .1, "clim": {"south": .3, "north": .3, "ns": .1}}])
    G["kaynaklar"].append(kaynak(a35.KAYNAK["jet"], bas=None) | {"baslangic": None, "yayin": None, "not": "Model başlangıcını kaynak bildirmiyor."})
    A = a35.analiz(G)
    r = next(r for r in A["kaynaklar"] if r["ad"] == a35.KAYNAK["jet"])
    assert r["durum"] == "güncel" and r["dosya"]["alindi"] and r["kosu"]["dogrulandi"] is False and r["karar"]["hal"] == "yalnız bağlam" and "güncel destek de sayılmaz" in r["karar"]["neden"]
    g = next(r for r in A["kaynaklar"] if r["ad"] == a35.KAYNAK["gefs16"])
    assert g["kosu"]["dogrulandi"] and g["karar"]["hal"] == "karar hesabında"


def test_arsivden_sonradan_indirilen_o_gun_erisilebilir_olandan_ayrilir():
    G = girdi(yeniden_kurulan="sonradan")
    G["kaynaklar"][0]["indirme"] = "2026-12-29T10:00+00:00"
    G["kaynaklar"][1] |= {"indirme": "2026-12-29T10:00+00:00", "yayin": None}
    a, b = a35.analiz(G)["kaynaklar"][:2]
    assert a["dosya"]["nasil"] == b["dosya"]["nasil"] == "arşivden sonradan indirildi" and a["erisim"] == "kanıtlı" and b["erisim"] == "kanıtlanamıyor"


def test_kosudan_onceki_parcanin_kokeni_yazilir():
    G = girdi(koken={"gefs16": {"parca": [{"kosu": f"{gun(-1)}T18:00+00:00", "ilk": f"{gun(-1)}T18:00+00:00", "son": f"{gun(-1)}T18:00+00:00"}, {"kosu": KOSU, "ilk": KOSU, "son": f"{gun(16)}T00:00+00:00"}], "gun": {}}})
    G["kaynaklar"][2]["gecerli"][0] = f"{gun(-1)}T21:00+00:00"
    t = a35.metin(a35.analiz(G))
    assert "26.12 18.00 – 26.12 18.00 arası 26.12 18.00 koşusu; 27.12 00.00" in t and "Koşudan önceki saatlerin hangi koşudan geldiğini kaynak bildirmiyor." in t


def test_sabit_saatin_ani_indirme_saati_diye_yazilmaz(monkeypatch):
    k = datetime(2026, 12, 27, 5, 41, tzinfo=timezone.utc)
    L = [{"indirme": "2026-12-27T05:41+00:00"}, {"indirme": "2026-12-29T10:00+00:00"}]
    monkeypatch.delenv("HAVADRM_SIMDI", raising=False)
    assert g35._saatler(L, k) == L
    monkeypatch.setenv("HAVADRM_SIMDI", k.isoformat())
    x, y = g35._saatler(L, k)
    assert x["indirme"] is None and "kaydedilmedi" in x["indirme_not"] and y == L[1]


def test_sonradan_kurulan_rapor_canli_gecmise_girmez(tmp_path):
    g35.uret(tmp_path, girdi(gun(-1), yeniden_kurulan="sonradan"))
    g35.uret(tmp_path, girdi())
    assert not g35.rapor(tmp_path, BUGUN)["fark"]["var"] and [r for r in g35.gecmis(tmp_path)] == [BUGUN] and list(g35.gecmis(tmp_path / "yeniden")) == [gun(-1)]


# --- 7A.1: geçmişin sabah çalışmaları arasında taşınması (yerel prova; YAPAY girdi) ----------------------------

class Depo:
    """Uygulama deposunun sabah görevinde kullanılan iki özelliği: satır dökümü ve sürüm tutmazsa yazmama."""
    def __init__(self, d):
        self.d, self.surum, self.veri = d, 0, None

    def dok(self, ad):
        p = self.d / ad
        p.write_text("" if self.veri is None else json.dumps({"id": "gecmis", "data": self.veri}, ensure_ascii=False) + "\n")
        return str(p), self.surum

    def yaz(self, belge, surum):
        if belge is None or surum != self.surum:
            return False
        self.veri, self.surum = json.loads(Path(belge["file_path"]).read_text()), self.surum + 1
        return True


def sabah(monkeypatch, klasor, dokum, b, **k):
    monkeypatch.setenv("HAVADRM_GUNLUK35_SAAT", "00:00")
    monkeypatch.setattr(g35, "girdi", lambda *a: girdi(b, **k))
    monkeypatch.setattr(g35, "now_local", lambda: datetime.fromisoformat(f"{b}T08:41:00+03:00"))
    return g35.gunun_raporu(str(klasor), {"rep": 1}, {"snow": {}}, False, [], dokum)


def test_iki_temiz_klasorde_dunden_fark(tmp_path, monkeypatch):
    D = Depo(tmp_path)
    f, s = D.dok("1.txt")
    r = sabah(monkeypatch, tmp_path / "bir", f, gun(-1), pay={("gefs16", "kar", 14): 4})
    assert r["tasima"]["hal"] == "boş" and D.yaz(r["belge"], s)
    f, s = D.dok("2.txt")
    r = sabah(monkeypatch, tmp_path / "iki", f, BUGUN, pay={("gefs16", "kar", 13): 15})
    A = g35.rapor(tmp_path / "iki", BUGUN)
    assert r["tasima"] == {"hal": "yüklendi", "gun": [gun(-1)], "neden": ""} and "kar 4/31 (9 Ocak) → 15/31 (9 Ocak)" in a35.metin(A)
    assert D.yaz(r["belge"], s) and [x["gun"] for x in D.veri["satirlar"]] == [gun(-1), BUGUN]
    f, _ = D.dok("3.txt")                                                                  # aynı gün, üçüncü temiz klasör
    r = sabah(monkeypatch, tmp_path / "uc", f, BUGUN)
    assert r["durum"] == "bugünün raporu başka çalıştırmada tamamlandı" and not (tmp_path / "uc/rapor").exists()


@pytest.mark.parametrize("boz", ["yok", "yarım", "özet", "sürüm", "çift"])
def test_okunamayan_kayit_ne_kullanilir_ne_uzerine_yazilir(tmp_path, monkeypatch, boz):
    D = Depo(tmp_path)
    r = sabah(monkeypatch, tmp_path / "bir", D.dok("1.txt")[0], gun(-1))
    D.yaz(r["belge"], 0)
    p = Path(D.dok("2.txt")[0])
    t = p.read_text()
    {"yok": p.unlink, "yarım": lambda: p.write_text(t[:len(t) // 2]), "özet": lambda: p.write_text(t.replace('"tam": true', '"tam": false').replace('"tam":true', '"tam":false')),
     "sürüm": lambda: p.write_text(t.replace(a35.SEMA, "gunluk35/9")), "çift": lambda: p.write_text(t + t)}[boz]()
    r = sabah(monkeypatch, tmp_path / "iki", str(p), BUGUN)
    assert r["durum"] == "yazıldı" and r["tasima"]["hal"] == "okunamadı" and r["belge"] is None                # rapor çıkar, depodaki son sağlam kayıt yerinde kalır
    assert "karşılaştırma yapılamadı" in (tmp_path / "iki/rapor" / f"{BUGUN}.txt").read_text()


def test_eszamanli_iki_makineden_biri_saklar(tmp_path, monkeypatch):
    D = Depo(tmp_path)
    (f, s), (h, t) = D.dok("a.txt"), D.dok("b.txt")
    a, b = sabah(monkeypatch, tmp_path / "a", f, BUGUN), sabah(monkeypatch, tmp_path / "b", h, BUGUN)
    assert D.yaz(a["belge"], s) and not D.yaz(b["belge"], t) and D.surum == 1


def test_kesilen_yazma_onceki_saglam_kaydi_bozmaz(tmp_path):
    g35.uret(tmp_path, girdi(gun(-2)))
    g35.uret(tmp_path, girdi(gun(-1)))
    p = tmp_path / "gecmis.json"
    p.write_text(p.read_text()[:200])
    assert list(g35._satirlar(tmp_path)) == [gun(-2)] and (tmp_path / "gecmis.json.bozuk").exists()
    assert list(g35.gecmis(tmp_path)) == [gun(-2), gun(-1)]                                    # dün, duran rapordan geri gelir


def test_tasima_istenmezse_belge_uretilmez(tmp_path, monkeypatch):
    assert not {"belge", "tasima"} & set(sabah(monkeypatch, tmp_path, None, BUGUN))


# --- 7A.1: motorda bulunan, değiştirilmeyen davranışlar (en küçük örnek) --------------------------------------

def test_pencerenin_son_gunu_24_00_damgasiyla_tamdir():
    """7A.1'de son gün hep 23 saatle toplanıyordu. 7A.2: yükleyici 24.00 damgasını da verir (test_son_saat); damga kaynakta yoksa gün 23 saattir ve tam gün sayılmaz."""
    from havadrm.analysis import snow
    n = lambda k: {d: sl.stop - sl.start for d, sl in snow._day_slices([datetime(2027, 1, 9) + timedelta(hours=i) for i in range(k)], True).items()}
    assert n(49) == {date(2027, 1, 9): 24, date(2027, 1, 10): 24} and n(48) == {date(2027, 1, 9): 24, date(2027, 1, 10): 23}


def test_uye_kimligi_eklemek_gunluk_hesabi_degistirmez():
    import numpy as np
    from havadrm.analysis import snow
    r = np.random.default_rng(7)
    T = [datetime(2027, 1, 9) + timedelta(hours=i) for i in range(49)]
    P = {p.key: {"times": T, "data": {"precipitation": r.gamma(.4, .6, (6, 49)), "snowfall": r.gamma(.2, .4, (6, 49)), "temperature_850hPa": r.normal(-6, 4, (6, 49)), "temperature_2m": r.normal(1, 2, (6, 49)),
                                                              "dew_point_2m": r.normal(-1, 1, (6, 49)), "wind_speed_850hPa": r.uniform(2, 20, (6, 49)), "wind_direction_850hPa": r.uniform(0, 360, (6, 49))}} for p in config.POINTS}
    a, b = snow.model_daily(P, 10.0), snow.model_daily(P, 10.0, uye=True)
    for d in a:
        u, _ = b[d].pop("_uye"), b[d].pop("_no")
        assert repr(a[d]) == repr(b[d]) and u["kar"].sum() / u["gecerli"].sum() == pytest.approx(a[d]["p_snow"])


def test_motorun_gercek_orneginde_gecis_bagi_tek_kosudan():
    """26 Kasım kesimi: GEFS'in 11 Aralık'ı 7A.1'de iki koşudan birleşiyor, bağ verilemiyordu. 7A.2'de koşu sınırını aşan günler 25 Kasım 00Z'nin kendi serisinden okunur."""
    G = json.loads((ORNEK / "kasim/2026-11-26_0541Z.girdi.json").read_text())
    K, U = G["koken"]["gefs16"]["gun"], G["uyeler"]["gefs16"]
    assert all(len(v) == 1 for g, v in K.items() if g > G["bugun"])
    assert K["2026-12-10"] == ["2026-11-25T18:00+00:00"] and K["2026-12-11"] == ["2026-11-25T00:00+00:00"] == [U["kapi"]["2026-12-11"]["kosu"]]
    g = G["urunler"]["gefs16"]["gun"]
    assert (g["2026-12-11"]["sira"], g["2026-12-12"]["sira"]) == ([3, 31], [4, 31])          # 7A.1: 4/31 ve 4/31; ikincisi zaten tek koşudandı
    r = a35.gecis_bagi(G, "gefs16", "2026-12-08", "2026-12-14")
    assert (r["toplam"], r["bilinmiyor"], r["neden"]) == (10, 0, "")
