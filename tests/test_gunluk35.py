"""35 günlük günlük analiz (7A) kabul testleri. Buradaki girdiler YAPAYDIR; ağ kullanılmaz."""
import copy
import json
import multiprocessing as mp
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from havadrm import app_data, config, gunluk35 as g35
from havadrm.analysis import aile, analiz35 as a35, uyari

BUGUN = "2026-12-27"
N = {"gefs16": 31, "ifs_ens": 50, "aifs": 51, "gem": 21}
SON = {"gefs16": 34, "ifs_ens": 14, "aifs": 14, "gem": 15}
KONULAR = ("oluk", "blok", "sirt", "balkan_kapi", "kirim_kapi", "gecis", "sira", "soguma", "yagis", "birlikte", "kuzeyli", "deniz", "kar", "birikme")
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
    return next(z for z in (H or A["inceleme"] or A["olaylar"][0])["kosullar"] if z["k"] == k)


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


@pytest.mark.parametrize("kac", [1, 2, 3, 4])
def test_yarida_kesilen_deneme_yeniden_baslar(tmp_path, monkeypatch, kac):
    """Dört yazma adımının (girdi, rapor, metin, geçmiş) her birinde kesilme; önceki günün raporu bozulmaz."""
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
    assert z["hal"] == "tek aile" and list(z["aileler"]) == ["NCEP"] and "geçerli 31 üyeden 12'si" in a35.metin(A)


def test_ayni_ailenin_iki_urunu_tek_gorus():
    A = a35.analiz(girdi(pay={("ifs_ens", "kar", 13): 30, ("aifs", "kar", 13): 31}, urunler=("ifs_ens", "aifs")))
    z = kosul(A, "kar")
    assert z["hal"] == "tek aile" and len(z["aileler"]["ECMWF"]["urun"]) == 2


def test_farkli_tarihli_iki_aile_uyumlu_sayilmaz():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 9): 25}, urunler=("gefs16", "ifs_ens")))
    assert kosul(A, "kar")["hal"] == "çelişkili" and kosul(A, "kar")["aileler"]["ECMWF"]["hal"] == "görmüyor"


def test_iki_uyumlu_aile():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 12): 25}, urunler=("gefs16", "ifs_ens")))
    assert kosul(A, "kar")["hal"] == "destekli"


def test_model_itirazi_karsi_bulguya_ve_adaya_yazilir():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 12): 20}, urunler=("gefs16", "ifs_ens"), olay=[olay(oy={"NCEP": "destek", "ECMWF": "karşı"})]))
    K = {k["id"]: k for k in A["kanitlar"]}
    x = next(k for k in K.values() if k["konu"] == "kar" and k["urun"] == "gefs16")
    assert [K[i]["urun"] for i in x["celisen"]] == ["ifs_ens"]
    o = A["olaylar"][0]
    assert o["karsi"] == ["ECMWF"] and not o["bildirim_karari"]["haber"] and o["hal"] == uyari.AYRI


def test_eski_kosu_destek_sayilmaz():
    G = girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 13): 25}, urunler=("gefs16", "ifs_ens"))
    G["kaynaklar"][1]["baslangic"] = f"{gun(-4)}T00:00+00:00"
    A = a35.analiz(G)
    z = kosul(A, "kar")
    assert z["hal"] == "tek aile" and "koşu eski" in z["disarda"][0]["neden"]


def test_bildirim_karari_mevcut_kuraldan_okunur_rapor_haber_uretmez(tmp_path):
    o = olay()
    G = girdi(olay=[o])
    once = json.dumps(G, sort_keys=True)
    A = a35.analiz(G)
    k = uyari.karar(copy.deepcopy(o), date.fromisoformat(BUGUN))
    assert A["olaylar"][0]["bildirim_karari"] == {"haber": k["haber"], "neden": k["neden"]} and k["haber"]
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
    G = girdi(pay={(u, "gecis", 11): 25 for u in ("gefs16", "ifs_ens")} | {(u, "soguma", 13): 20 for u in N}, urunler=("gefs16", "ifs_ens"))
    for u in G["urunler"].values():
        u["alan"].pop("yagis")
        for r in u["gun"].values():
            r.pop("yagis")
    A = a35.analiz(G)
    s = A["inceleme"]["sonuc"]
    assert kosul(A, "gecis")["hal"] == "destekli" and s["kar"]["hal"] == s["birikme"]["hal"] == "belirsiz" and "yağış verisi yok" in s["kar"]["neden"]
    assert "Kapıda geçiş görülmesi bu eksiği kapatmaz" in a35.metin(A)


def test_gecerli_sifir_yagis_veri_eksigi_degildir():
    A = a35.analiz(girdi())
    z = kosul(A, "yagis")
    assert z["hal"] == "yok" and z["aileler"]["NCEP"]["urun"][0]["uye"] == [0, 31] and A["inceleme"]["sonuc"]["kar"]["hal"] == "yok"
    assert "geçerli 31 üyenin hiçbiri" in a35.metin(A)


def test_baska_bolgenin_ve_baska_gunun_yagisi_olaya_baglanmaz():
    G = girdi()
    D = a35.Defter(G)
    seri = {gun(13): [30, 31]}
    D.ekle("yerel", "yagis", "yağış", "gefs16", "Balkanlar", (gun(13), gun(13)), uye=[30, 31], seri=seri, deger=.97)
    D.ekle("yerel", "yagis", "yağış", "gefs16", "İstanbul", (gun(3), gun(3)), uye=[30, 31], seri={gun(3): [30, 31]}, deger=.97)
    z = next(z for z in a35.zincir(D.L, gun(12), gun(14)) if z["k"] == "yagis")
    assert z["hal"] == "belirsiz" and not z["aileler"]


def test_sogumasi_ayri_kosul_rota_iddiasi_yok():
    A = a35.analiz(girdi(pay={("gefs16", "balkan_kapi", 11): 20, ("gefs16", "gecis", 11): 20}))
    assert kosul(A, "gecis")["hal"] != "yok" and kosul(A, "soguma")["hal"] == "yok"
    assert "hava kütlesinin rotası izlenmedi" in a35.metin(A)


def test_eksik_ivt_kar_kosulunu_degistirmez():
    P = {("gefs16", "kar", 13): 15}
    a, b = a35.analiz(girdi(pay=P)), a35.analiz(girdi(pay=P, ivt={"blok": [{"start": f"{gun(12)}T00:00+00:00", "end": f"{gun(13)}T00:00+00:00", "value": 0.0}], "eksik": None}))
    I = lambda A: next(k for k in A["kanitlar"] if k["konu"] == "ivt")
    assert I(a)["deger"] is None and I(a)["eksik"] and I(b)["deger"] == 0.0 and not I(b)["eksik"]                        # eksik ile geçerli sıfır ayrı
    hal = lambda A: [(z["k"], z["hal"]) for z in A["inceleme"]["kosullar"]]
    assert hal(a) == hal(b)


def test_kar_ile_yerde_tutunma_ayri():
    A = a35.analiz(girdi(pay={("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 13): 25}, urunler=("gefs16", "ifs_ens")))
    s = A["inceleme"]["sonuc"]
    assert s["kar"]["hal"] == "destekli" and s["birikme"]["hal"] == "yok" and any(k["konu"] == "yuzey" and k["eksik"] for k in A["kanitlar"])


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
    assert 1 <= len(A["ozet"]) <= 3 and all(len(s) <= 170 and s.endswith(".") and ". " not in s for s in A["ozet"]), A["ozet"]
    assert A["olasilik"]["deger"] is None and "doğrulanmış geçmiş yok" in a35.metin(A)


# --- veri kesimi -------------------------------------------------------------------------------------

def test_sonradan_ulasan_veri_kullanilmaz():
    P = {("gefs16", "kar", 13): 15, ("ifs_ens", "kar", 13): 40}
    G = girdi(pay=P, urunler=("gefs16", "ifs_ens"))
    G["kaynaklar"][1] |= {"yayin": f"{BUGUN}T08:21+00:00", "indirme": f"{BUGUN}T11:00+00:00"}
    A = a35.analiz(G)
    assert kosul(A, "kar")["hal"] == "tek aile" and all(k["deger"] is None for k in A["kanitlar"] if k["urun"] == "ifs_ens")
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
    assert "İstanbul'da −8 °C 20/31 → 5/31" in a35.metin(iki_gun(x, y))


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
    monkeypatch.setattr(g35, "gunun_raporu", lambda *a: pytest.fail("kapalıyken çağrıldı"))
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
    assert [o["id"] for o in A["olaylar"]] == [5, 4, 3] and "toplam 3 aday" in A["ozet"][0]
    assert a35.metin(A).count("Sayıları JSON dosyasında") == 2


def test_metindeki_farkin_tarihi_karsilastirilan_ortak_gunlerdir():
    d = gun(-1)
    A = iki_gun(girdi(d, pay={("gefs16", "kar", 13): 15}), girdi(pencere=(13, 15)))
    t = a35.metin(A)
    assert "İncelenen dönem, GEFS, 9–11 Ocak: " in t and "İncelenen dönem, ECMWF IFS, 9 Ocak: " in t        # dünkü IFS 9 Ocak'ta biter


@pytest.mark.parametrize("ad,gunler", [("bugun", ["2026-12-27"]), ("aralik", ["2026-12-26", "2026-12-27"]), ("kasim", ["2026-11-25", "2026-11-26"])])
def test_gercek_ornekler_ayni_metni_verir(tmp_path, ad, gunler):
    """Depodaki örnekler gerçek girdiden kurulmuştur; aynı girdi aynı raporu vermeli."""
    from pathlib import Path
    k = Path(__file__).parents[1] / "ornek/gunluk35" / ad
    for d in gunler:
        g35.uret(tmp_path, json.loads((k / f"{d}.girdi.json").read_text()))
        assert (tmp_path / "rapor" / f"{d}.txt").read_text() == (k / f"{d}.txt").read_text()
    A = g35.rapor(tmp_path, gunler[-1])
    assert A["fark"]["var"] == (len(gunler) == 2) and not A["gecmis_sinavi"]["uygun"]                       # sonradan kuruldu
    if ad == "kasim":
        o = A["olaylar"][0]
        assert o["takvim"] == {"ilk_sinyal_kosu": "2026-11-24", "ilk_gorulen_gun": "2026-11-25", "iki_aile": "2026-11-25", "bildirim": "2026-11-26"}
