"""7B.4, ikinci adım: her pencerenin açıklaması, karşı senaryosu, ayıran ölçüsü ve eksiği.

Elle kurulan girdiler YAPAY'dır. Her sınamada temel yorumu değiştiren ya da geçersiz kılan bir karşı örnek de vardır."""
import copy
import json
import re
from pathlib import Path

import pytest

from havadrm.analysis import analiz35 as a, gelisim as g, revizyon35 as r, sentez35 as s

KOK = Path(__file__).parents[1] / "ornek"
KOSU, KESIM, BUGUN = "2026-12-01T00:00+00:00", "2026-12-01T06:00+00:00", "2026-12-01"
GUN = [f"2026-12-{i:02d}" for i in range(1, 12)]
N = {"gefs16": 30, "ifs_ens": 50, "aifs": 50, "gem": 20}
h = lambda L: format(sum(1 << i for i in L), "x")


def satir(n, kar=0, yagis=0, soguk=0, bilinmiyor=0, saat=24, kosu=KOSU, **ek):
    """YAPAY satır. Üyeler sırayla: karlı, karsız yağışlı, yağışsız soğuyan, geçersiz, kalanı yağışsız. ek: işaretin tam listesi."""
    i = iter(range(n))
    al = lambda k: [next(i) for _ in range(k)]
    K, Y, S, B = al(kar), al(yagis), al(soguk), al(bilinmiyor)
    v = {"kar": K, "birikme": [], "yagis": K + Y, "soguma": K + S, "birlikte": K, "faz": K} | ek
    return {"n": n, "no": f"0-{n - 1}", "saat": saat, "kosu": kosu, "gecerli": h(x for x in range(n) if x not in B)} | {q: h(x) for q, x in v.items()}


def dene(M, a_=GUN[4], b_=None, kaynak=None, **G):
    """M: {ürün: satır ya da {gün: satır}} → (girdi, pencere)"""
    b_ = b_ or a_
    U = {k: {"ist": x if "n" not in x else {d: x for d in a.gunler(a_, b_)}} for k, x in M.items()}
    K = [{"ad": a.KAYNAK[k], "durum": "güncel", "baslangic": KOSU, "yayin": KOSU, "indirme": KESIM, "not": ""} | (kaynak or {}).get(k, {}) for k in a.URUN]
    G = {"kesim": KESIM, "bugun": BUGUN, "urunler": {}, "uyeler": U, "kaynaklar": K} | G
    D = a.Kaynaklar(G)
    p = s.pencere(g.incele(G, D, a_, b_) | {"tur": "gün", "k": "4"}, D)
    p["yorum"] = s.yorumla(G, p, s.nokta_gunleri(G, D))
    p["kapsam"] = s.kapsam(G, D, a_, b_)
    return G, p


yorum = lambda *x, **k: dene(*x, **k)[1]["yorum"]
YAGIS = {"kar": 3, "yagis": 20}


@pytest.fixture(scope="module")
def gercek():
    out = {}
    for ad in ("kasim", "aralik"):
        d, y = [json.loads(f.read_bytes()) for f in sorted((KOK / "gunluk35_cift" / ad).glob("*.girdi.json"))]
        out[ad] = (d, y, a.analiz(copy.deepcopy(y), a.analiz(copy.deepcopy(d))["satir"] | {"revizyon35": r.sakla(d)}))
    y = json.loads((KOK / "gunluk35/bugun/2026-12-27_1240Z.girdi.json").read_bytes())
    out["bugun"] = (None, y, a.analiz(copy.deepcopy(y)))
    return out


Z = lambda gercek, ad: gercek[ad][2]["gelisim"]["sentez35"]


# --- açıklama ve karşı senaryo -----------------------------------------------------------------------------------

def test_iki_aile_ayni_sonuc_ve_karsi_ornegi():
    y = yorum({"gefs16": satir(30, **YAGIS), "ifs_ens": satir(50, kar=8, yagis=36)})
    assert y["hal"] == "ortak" and y["aciklama"] == {"k": "yagis"} and y["karsi"]["k"] == "kar" and not y["karsi"]["zayif"] and y["sonraki"]["k"] == "faz"
    y = yorum({"gefs16": satir(30, **YAGIS), "ifs_ens": satir(50, kar=36, yagis=8)})               # karşı örnek: ikinci aile tersini gösterirse açıklama kalmaz
    assert y["hal"] == "ayrisma" and y["aciklama"]["onde"] == {"gefs16": ["yagis"], "ifs_ens": ["kar"]} and "kazanan" not in y


def test_tek_aile_ikinci_aile_ister():
    G, p = dene({"gefs16": satir(30, **YAGIS)})
    y = p["yorum"]
    assert y["hal"] == "tek_aile" and y["aileler"] == {"NCEP": "gefs16"} and y["sonraki"]["ikinci_aile"] and {x["urun"] for x in y["eksik"]} == {"ifs_ens", "aifs", "gem"}
    assert "yalnız GEFS ölçülebiliyor" in s._tek_satir(p, {}, p["ad"]) and "İkinci bir ailenin" in s._sonraki(y)
    assert not yorum({"gefs16": satir(30, **YAGIS), "gem": satir(20, yagis=18)})["sonraki"]["ikinci_aile"]


def test_aifs_ifsin_yanina_ikinci_oy_olarak_eklenmez():
    M = {"gefs16": satir(30, yagis=25), "ifs_ens": satir(50, yagis=45)}
    y = yorum(M | {"aifs": satir(50, kar=45)})
    assert y["hal"] == "ortak" and y["aileler"] == {"NCEP": "gefs16", "ECMWF": "ifs_ens"} and y["aile_ici_ayrilik"] and "aifs" not in y["sonraki"]["simdi"]
    y = yorum({"gefs16": M["gefs16"], "aifs": satir(50, kar=45)})                                   # karşı örnek: IFS yoksa aile AIFS ile konuşur ve sonuç değişir
    assert y["aileler"]["ECMWF"] == "aifs" and y["hal"] == "ayrisma"


def test_iki_uc_aile_cogunlugu_kazanan_yapmaz():
    y = yorum({"gefs16": satir(30, kar=28), "ifs_ens": satir(50, yagis=45), "gem": satir(20, yagis=18)})
    assert y["hal"] == "ayrisma" and len(y["aciklama"]["onde"]) == 3


def test_dengede_aciklama_secilmez():
    y = yorum({"gefs16": satir(30, kar=14, yagis=14), "ifs_ens": satir(50, kar=24, yagis=24)})
    assert y["hal"] == "dengede" and y["aciklama"] is None and y["dengede"] == ["kar", "yagis"] and y["karsi"] is None
    y = yorum({"gefs16": satir(30, kar=14, yagis=14), "ifs_ens": satir(50, kar=8, yagis=38)})      # karşı örnek: IFS ayırıyorsa ortak sonuç vardır, GEFS'teki eşitlik gizlenmez
    assert y["hal"] == "ortak" and y["aciklama"]["k"] == "yagis" and y["karsi"] == {"k": "kar", "zayif": False, "yakin": ["gefs16"]} and "birbirine yakın" in s._karsi(y)


def test_bas_basa_giden_sonuc_kucuk_karin_arkasina_saklanmaz():
    """4 Aralık'taki gibi: GEFS'te yağışlı 13, yağışsız 12, karlı 4. Karşı senaryo büyük olan yağıştır."""
    y = yorum({"gefs16": satir(30, kar=4, yagis=13), "ifs_ens": satir(50, kar=6, yagis=14)})
    assert y["aciklama"]["k"] == "yagissiz" and y["karsi"]["k"] == "yagis" and y["karsi"]["yakin"] == ["gefs16"]


def test_bilinmeyen_uyeler_sonucu_degistirebiliyorsa_soz_yok():
    y = yorum({"gefs16": satir(30, yagis=12, bilinmiyor=14)})
    assert y["hal"] == "yetersiz" and y["aciklama"] is None and y["sonraki"]["k"] == "eksik" and any("14 üyenin" in x["neden"] for x in y["eksik"])
    assert yorum({"gefs16": satir(30, yagis=27, bilinmiyor=2)})["hal"] == "tek_aile"               # karşı örnek: iki üye ne gösterse sonuç değişmez


def test_onde_olma_sinirinin_iki_yani():
    X = lambda x, y, u=0, n=100: {"n": n, "bilinmiyor": u, "sayi": {"kar": x, "yagis": y, "soguk_kuru": 0, "yagissiz": n - x - y - u}}
    assert s.onde(X(45, 55)) == ["yagis"] and s.onde(X(46, 54)) == ["kar", "yagis"]
    assert s.onde(X(30, 65, 5)) == ["yagis"] and s.onde(X(43, 52, 5)) is None


# --- eksik, kısmi, bozuk, eski veri ------------------------------------------------------------------------------

def test_kismi_gun_yagissiz_diye_okunmaz():
    y = yorum({"gefs16": satir(30, kar=4, saat=23)})
    assert y["hal"] == "yetersiz" and y["uyeler"]["gefs16"]["bilinmiyor"] == 26
    assert yorum({"gefs16": satir(30, kar=4)})["aciklama"]["k"] == "yagissiz"


def test_olculmeyen_gunu_olan_donem():
    M = {"gefs16": {GUN[4]: satir(30, yagis=28), GUN[5]: satir(30, yagis=28)}}
    G, p = dene(M, GUN[4], GUN[6])
    assert p["yorum"]["hal"] == "yetersiz" and p["yorum"]["eksik"][0]["gunler"] == [GUN[6]]
    m = s._tek_satir(p, {}, p["ad"])
    assert "açıklama seçilmedi" in m and "7 Aralık" in m and "sakin hava demek değildir" in m
    assert dene(M, GUN[4], GUN[5])[1]["yorum"]["hal"] == "tek_aile"


def test_bozuk_uye_numarasi():
    x = satir(30, **YAGIS)
    bozuk = {GUN[4]: x, GUN[5]: x | {"no": "0-28,0"}}
    assert yorum({"gefs16": bozuk}, GUN[4], GUN[5])["hal"] == "yetersiz"
    assert yorum({"gefs16": {GUN[4]: x, GUN[5]: x}}, GUN[4], GUN[5])["hal"] == "tek_aile"
    assert s.nokta(x | {"no": "0-28,0", "kar_yer": {q: x["kar"] for q in s.NOKTA}}) is None and s.nokta(x | {"kar_yer": {q: x["kar"] for q in s.NOKTA}})["kar"] == 3


@pytest.mark.parametrize("boz", [{"kosu": "2026-11-28T00:00+00:00"}, {"kosu": "2026-12-01T12:00+00:00"}, {"kosu": None}])
def test_eskimis_ya_da_gelecekten_kosu(boz):
    assert yorum({"gefs16": satir(30, **YAGIS) | boz})["hal"] == "yetersiz" and yorum({"gefs16": satir(30, **YAGIS)})["hal"] == "tek_aile"


def test_kesimden_sonra_yayimlanan_kaynak():
    G, p = dene({"gefs16": satir(30, **YAGIS), "ifs_ens": satir(50, kar=40)}, kaynak={"ifs_ens": {"yayin": "2026-12-01T09:00+00:00"}})
    assert p["yorum"]["hal"] == "tek_aile" and "ifs_ens" not in p["yorum"]["uyeler"]


def test_zaman_disi_gosterge_donemde_kullanilmaz(gercek):
    """Nem taşınımı ve profil yalnız ilk günleri kapsar; başka döneme taşınmaz ve açıklamanın dayanağı olmaz."""
    P = {(p["tur"], p["start"]): p["kapsam"] for p in Z(gercek, "bugun")["pencereler"]}
    assert P["gün", "2026-12-28"]["ivt"] and P["gün", "2026-12-28"]["profil"] and not P["gün", "2027-01-02"]["ivt"] and not P["gün", "2027-01-02"]["profil"]
    H = Z(gercek, "bugun")["pencereler"][0]
    assert not H["kapsam"]["ivt"] and "nem taşınımı ve dikey sıcaklık ve nem profili bu günleri kapsamıyor" in s._eksik(H)
    assert H["kapsam"]["jet"]["guncel"] is False


# --- fizik ---------------------------------------------------------------------------------------------------------

def test_eksi_sekiz_kar_sarti_degil():
    """Hiçbir üye −8 °C'ye inmeden kar çoğunlukta olabilir; −8 °C'ye inen bütün üyeler karsız da olabilir."""
    A = {"gefs16": satir(30, kar=24, yagis=6, soguma=[]), "ifs_ens": satir(50, kar=40, yagis=10, soguma=[])}
    y = yorum(A)
    assert y["aciklama"]["k"] == "kar" and next(x for x in y["ayiran"] if x["k"] == "soguma")["sonuc"] == "ayırmıyor"
    y = yorum({"gefs16": satir(30, yagis=28, soguma=range(28)), "ifs_ens": satir(50, yagis=48, soguma=range(48))})
    assert y["aciklama"]["k"] == "yagis" and y["karsi"]["zayif"] and y["ayiran"] == []


def test_ters_yonde_sicaklik():
    """Soğuma bir modelde karlı, ötekinde karsız üyelerde sıksa ölçü ayırıyor sayılmaz ve açıklama değişmez."""
    ters = satir(50, kar=10, yagis=40, soguma=range(10, 50))
    y = yorum({"gefs16": satir(30, kar=8, yagis=22), "ifs_ens": ters})
    x = next(x for x in y["ayiran"] if x["k"] == "soguma")
    assert x["sonuc"] == "modeller uyuşmuyor" and "Modeller aynı yönü göstermiyor" in " ".join(s._ayiran_sozu(y)) and "daha sık" not in " ".join(s._ayiran_sozu(y))
    y = yorum({"gefs16": satir(30, kar=8, yagis=22), "ifs_ens": satir(50, kar=10, yagis=40)})
    assert next(x for x in y["ayiran"] if x["k"] == "soguma")["sonuc"] == "ayırıyor"


def test_az_uyeli_grubun_buyuk_farki_guven_sayilmaz():
    y = yorum({"gefs16": satir(30, kar=4, yagis=26)})
    assert {x["sonuc"] for x in y["ayiran"]} == {"az üye"} and "ayırdığı söylenemez" in " ".join(s._ayiran_sozu(y))
    assert {x["sonuc"] for x in yorum({"gefs16": satir(30, kar=5, yagis=25)})["ayiran"]} == {"ayırıyor"}


def test_kar_hesabinin_girdisi_ayri_kanit_sayilmaz():
    y = yorum({"gefs16": satir(30, kar=8, yagis=22)})
    assert {x["k"]: x["tanimin_parcasi"] for x in y["ayiran"]} == {"faz": True, "soguma": False}
    assert y["sonraki"] == {"k": "faz", "simdi": {"gefs16": [8, 30, 0]}, "ikinci_aile": True}
    assert "ayrı kanıt sayılmaz" in " ".join(s._ayiran_sozu(y))


def test_grup_sayilari_kayitli_gruplarla_ayni(gercek):
    for ad in gercek:
        G = gercek[ad][1]
        for p in Z(gercek, ad)["pencereler"]:
            for k, y in p["yorum"]["uyeler"].items():
                q = g.yerel(G, k, p["start"], p["end"])
                assert (y["n"], y["kar"], y["yagis"], y["soguk_kuru"] + y["yagissiz"], y["bilinmiyor"]) == (q["n"], q["kar"], q["kar_esigi_alti_merkez_yagisli"], q["iki_esik_de_alti"], q["kar_belirsiz"])
                assert sum(y[x] for x in s.SONUC) + y["bilinmiyor"] == y["n"]


# --- nokta denetimi --------------------------------------------------------------------------------------------------

def nokta_girdisi(gefs, ifs, **ek):
    """gefs, ifs: {nokta: üyeler}; YAPAY tek gün."""
    M, u = {}, lambda x: sorted({i for v in x.values() for i in v})
    for k, n, x in (("gefs16", 30, gefs), ("ifs_ens", 50, ifs)):
        M[k] = satir(n) | {"kar": h(u(x)), "yagis": h(range(n)), "kar_yer": {q: h(x.get(q, ())) for q in s.NOKTA}}
    S = {k: {"gun": {GUN[4]: {"kar": [int(M[k]["kar"], 16).bit_count(), M[k]["n"]]}}} for k in M}
    return dene(M, urunler=S, **ek)


KUP = {"koken": {"gefs16": {"gun": {GUN[4]: [KOSU]}}, "ifs_ens": {"gun": {GUN[4]: [KOSU]}}}}


def test_bir_noktaya_bagli_fark_ve_karsi_ornegi():
    G, p = nokta_girdisi({"sile": [0]}, {"catalca": range(30), "sile": [0]})
    x = s.nokta_gunleri(G, a.Kaynaklar(G))["gunler"]
    assert [d["duyarli"] for d in x] == [["catalca"]] and p["yorum"]["nokta"]["tasiyan"] and p["yorum"]["karsi"] == {"k": "nokta"}
    m = " ".join(s.yer_sozu(x[0], 10))
    assert "Çatalca / Arnavutköy çıkarılınca" in m and "0,5°" in m and "yaymıyorum" in m
    G, p = nokta_girdisi({"sile": [0]}, {"catalca": range(30), "merkez": range(20), "sile": [0]})
    x = s.nokta_gunleri(G, a.Kaynaklar(G))["gunler"]
    assert x[0]["duyarli"] == [] and not p["yorum"]["nokta"]["tasiyan"] and p["yorum"]["karsi"] == {"k": "yakinsama"} and p["yorum"]["nokta"]["ayni_yonde"] == [GUN[4]]


def test_ayni_hucreden_okunan_iki_nokta_birlikte_sinanir():
    """GEFS 0,5°'de merkez ile Sancaktepe aynı hücredir: farkı ikisi taşıyorsa tek tek çıkarmak bunu göstermez."""
    H = s.hucreler("gefs16")
    assert H["merkez"] == H["anadolu"] == [41.0, 29.0] and H["catalca"] != H["merkez"] != H["sile"] and len({tuple(x) for x in s.hucreler("ifs_ens").values()}) == 4
    G, p = nokta_girdisi({"merkez": range(12), "anadolu": range(12)}, {}, **KUP)
    x = s.nokta_gunleri(G, a.Kaynaklar(G))["gunler"][0]
    assert x["duyarli"] == [] and x["ortak_hucre"] == [{"model": "gefs16", "nokta": ["merkez", "anadolu"], "haric": {"gefs16": 0, "ifs_ens": 0}, "puan": 0.0, "duyarli": True}]
    assert p["yorum"]["nokta"]["duyarli"] == {GUN[4]: ["anadolu", "merkez"]} and "fark sürmüyor" in " ".join(s.yer_sozu(x, 10))
    x = s.nokta_gunleri(*(lambda G: (G, a.Kaynaklar(G)))(nokta_girdisi({"merkez": range(12), "anadolu": range(12), "sile": range(12)}, {}, **KUP)[0]))["gunler"][0]
    assert not x["ortak_hucre"][0]["duyarli"]
    assert s.nokta_gunleri(*(lambda G: (G, a.Kaynaklar(G)))(nokta_girdisi({"merkez": range(12)}, {})[0]))["gunler"][0]["hucre"] is None          # hücresi bilinmeyen kaynakta söz yok


def test_eksik_nokta_ya_da_saat_denetimi_atlar():
    G, _ = nokta_girdisi({"sile": [0]}, {"catalca": range(30)})
    for boz in (lambda x: x["kar_yer"].pop("sile"), lambda x: x.update(saat=23)):
        B = copy.deepcopy(G)
        boz(B["uyeler"]["ifs_ens"]["ist"][GUN[4]])
        n = s.nokta_gunleri(B, a.Kaynaklar(B))
        assert n["gunler"] == [] and [x["gun"] for x in n["atlanan"]] == [GUN[4]]


def test_butun_uygun_gunler_denetlenir(gercek):
    k, o = Z(gercek, "kasim")["nokta_gunleri"], Z(gercek, "aralik")["nokta_gunleri"]
    assert {x["gun"]: x["duyarli"] for x in k["gunler"]} == {"2026-12-01": ["catalca"], "2026-12-02": ["catalca"], "2026-12-03": ["catalca"], "2026-12-08": []}
    assert {x["gun"]: x["duyarli"] for x in o["gunler"]} == {"2027-01-08": ["sile"], "2027-01-09": []}
    b = Z(gercek, "bugun")["nokta_gunleri"]
    assert b["gunler"] == [] and len(b["atlanan"]) == 15                                      # nokta satırı olmayan kayıt: denetim yok, sonuç uydurulmaz
    x = o["gunler"][1]
    assert x["degismeyen"] == ["yagis"] and x["birlikte_degisen"] == ["soguk_yagis", "faz"] and "Neden kanıtı değildir" in " ".join(s.yer_sozu(x, 10))
    assert Z(gercek, "kasim")["pencereler"][0]["yorum"]["nokta"] == {"duyarli": {"2026-12-02": ["catalca"], "2026-12-03": ["catalca"]}, "saglam": ["2026-12-08"], "ayni_yonde": [], "ters": ["2026-12-08"], "tasiyan": True}


# --- öncü günler ve büyük ölçek ----------------------------------------------------------------------------------------

def test_oncu_gecis_gunu_ve_donem_ayri(gercek):
    o = Z(gercek, "kasim")["pencereler"][0]["oncul"]
    assert o["ortak"] and o["urun"]["gefs16"]["once"]["fark"] == -2.07 and o["urun"]["ifs_ens"]["once"]["fark"] == -2.1
    assert o["urun"]["gefs16"]["gecis_gunu"] != o["urun"]["gefs16"]["once"] and "gecissiz_donem_ort" in o["urun"]["gefs16"]
    z = Z(gercek, "aralik")["pencereler"][0]
    assert not z["oncul"]["ortak"] and z["oncul"]["neden"] == "iki modelin değerleri farklı örnekleniyor" and s._oncul_sozu(z) == []


def _oncul(f1, f2, h1=.5, h2=.5, k2="desen", olculen=(10, 10)):
    u = lambda f, h, k: {"neden": "", "kosu": KOSU, "buyuk": {"neden": "", "kaynak": k, "gruplar": {"bagli": {"once": {"rusya": {"fark": f, "hata": h, "olculen": list(olculen), "ters": 1, "ayni_yon": 9, "gunler": [GUN[2], GUN[3]]}}, "gecis_gunu": {"rusya": {"fark": f - 1}}}}}}
    G, _ = dene({"gefs16": satir(30), "ifs_ens": satir(50)})
    return s.oncul({"bag": {"gefs16": u(f1, h1, "desen"), "ifs_ens": u(f2, h2, k2)}}, a.Kaynaklar(G))


@pytest.mark.parametrize("x,neden", [((-2, 2), "ters yönde"), ((-2, -.9), "yeterince büyük değil"), ((-2, -2, .5, .5, "hareket"), "farklı örnekleniyor"), ((-2, -2, .5, .5, "desen", (9, 10)), "öncü günü ölçülmedi")])
def test_ortak_oncu_soz_kosullari(x, neden):
    assert _oncul(-2, -2)["ortak"] and not _oncul(*x)["ortak"] and neden in _oncul(*x)["neden"]


def test_uzak_gostergeler_aciklamayi_degistirmez(gercek):
    """AO, NAO, MJO, girdap, SSW, aylık endeksler ve EC46 haftası silinince ya da terslenince hiçbir yorum değişmez."""
    A = gercek["bugun"][2]
    G = copy.deepcopy(gercek["bugun"][1])
    for x in G["endeks"].values():
        x["tahmin"] = {d: -5 * (v or 1) for d, v in x["tahmin"].items()}
    G["mjo"], G["vorteks"], G["ssw"], G["aylik"], G["ec46"] = None, None, [], [], []
    B = a.analiz(G)["gelisim"]["sentez35"]
    assert [p["yorum"] for p in B["pencereler"]] == [p["yorum"] for p in A["gelisim"]["sentez35"]["pencereler"]]
    T = {k["id"]: k for k in A["kanitlar"]}
    O = A["gelisim"]["sentez35"]["pencereler"][0]["olcekler"]
    assert {x["kullanim"] for L in O.values() for x in L if T[x["kanit"]]["konu"] in s.UZAK} == {"uzak bağlam"}
    for L in O.values():
        for x in L:
            k = T[x["kanit"]]
            assert k["bolge"] and k["kaynak"] and len(k["gecerli"]) == 2 and not k["eksik"]


# --- özet, metin, kararlar -----------------------------------------------------------------------------------------------

def test_her_pencerede_tek_yapi(gercek):
    for ad in gercek:
        P = Z(gercek, ad)["pencereler"]
        assert len([p for p in P if p["tur"] == "gün"]) == 11 and [p["k"] for p in P if p["tur"] == "dönem"] == ["11–17", "18–24", "25–31", "32–35"]
        for p in P:
            y = p["yorum"]
            assert y["hal"] in ("ortak", "tek_aile", "ayrisma", "dengede", "yetersiz") and (y["aciklama"] is None) == (y["hal"] in ("dengede", "yetersiz"))
            assert y["sonraki"]["k"] in (*s.OLCU, "eksik") and "olasilik" not in y and "yuzde" not in y
        assert P[-1]["yorum"]["hal"] == "yetersiz" and P[-1]["hafta_baglam"]                     # haftalık ortalama varken bile açıklama seçilmez


def test_ozet_sonuc_gerekce_olcum(gercek):
    for ad in gercek:
        A = gercek[ad][2]["gelisim"]
        o = A["ozet"]
        assert len(o) == 3 and o[1].startswith("Gerekçe: ") and o[2].startswith("Yorumu değiştirecek ölçüm: ") and o == s.ozet(A, A["sentez35"]) and "%" not in " ".join(o)
        y = A["sentez35"]["pencereler"][0]["yorum"]
        assert all(f"{y['uyeler'][k]['kar']}/{y['uyeler'][k]['n']}" in o[1] for k in y["aileler"].values())
    assert gercek["bugun"][2]["gelisim"]["ozet"][1].endswith("GEFS içinde kar eşiği buna yakın.") and "yakın" not in gercek["aralik"][2]["gelisim"]["ozet"][1]   # 14/14 saklanmaz, 19/10 yakın sayılmaz
    assert "Çatalca" in gercek["kasim"][2]["gelisim"]["ozet"][2] and "Şile" not in " ".join(gercek["aralik"][2]["gelisim"]["ozet"])


def test_ozette_bilinmeyen_uye_ve_olculmeyen_olcu_acik():
    def o(x):
        G, p = dene({"gefs16": x})
        p |= {"tur": "inceleme", "ad": "5 Aralık"}
        return s.ozet({"ozet": ["sonuç"]}, {"pencereler": [p], "nokta_gunleri": {"gunler": [], "atlanan": []}})
    x = satir(30, kar=20, yagis=6, bilinmiyor=2)
    assert "GEFS 20 gösteriyor, 8 göstermiyor (2 bilinmiyor)" in o(x)[1]
    x.pop("faz")
    assert o(x)[2] == "Yorumu değiştirecek ölçüm: merkezde kar koşullarına denk gelen yağış; henüz ölçülemiyor."
    x = o(satir(30, kar=20, yagis=6))                                                         # karşı örnek: eksik yoksa kısa yazım
    assert "GEFS 20/30" in x[1] and "bilinmiyor" not in x[1] and x[2].endswith("şimdi GEFS 20/30.")


def test_degerlendirme_teknik_dokumden_once_ve_jsondan(gercek):
    for ad in gercek:
        A = gercek[ad][2]
        m = a.metin(A)
        assert m.index("KISA ÖZET") < m.index("METEOROLOJİK DEĞERLENDİRME") < m.index("ANA SORU") and m.count("METEOROLOJİK DEĞERLENDİRME") == 1
        t = "\n".join(s.metin(A["gelisim"]))
        assert t in m and "%" not in t and not re.search(r"bekleniyor|yağacak|kesin |ihtimal|olasılığı", t)
        B = json.loads(json.dumps(A["gelisim"]))
        B["sentez35"]["pencereler"][0]["yorum"]["uyeler"]["gefs16"]["kar"] = 777                 # metin sayıyı yapıdan okur
        assert "777/31" in "\n".join(s.metin(B)) + "\n".join(s.ozet(B, B["sentez35"]))


def test_soguma_olmadan_kar_goruldugu_saklanmaz(gercek):
    """9 Ocak dönemi: soğuma karlı üyelerde daha sık, ama GEFS'te 2, IFS'te 3 karlı üye −8 °C'ye hiç inmiyor."""
    assert "−8 °C'ye inmeden kar gösteriyor: GEFS 2/10, ECMWF IFS 3/4." in "\n".join(s.metin(gercek["aralik"][2]["gelisim"]))
    assert "inmeden" not in " ".join(s._ayiran_sozu(yorum({"gefs16": satir(30, kar=8, yagis=22)})))


def test_dunku_kayit_yapiya_girmez(gercek):
    for ad in ("kasim", "aralik"):
        d, y, A = gercek[ad]
        B = a.analiz(copy.deepcopy(y))
        assert B["gelisim"]["sentez35"] == A["gelisim"]["sentez35"] and B["gelisim"]["ozet"] == A["gelisim"]["ozet"] and "Dünden" not in "\n".join(s.metin(B["gelisim"]))


def test_ana_ayrisma_gunu_secilmese_de_model_farki_yazilir():
    """İlk canlı rapor (27 Aralık 21.48): 8 Ocak'ta GEFS 6/31, IFS 2/50; pencere iki ailede de karsız yağış, bu yüzden ayrışma günü seçilmemişti."""
    G = json.loads((KOK / "gunluk35_canli/2026-12-27_1848Z.girdi.json").read_bytes())
    A = a.analiz(copy.deepcopy(G))
    m = "\n".join(s.metin(A["gelisim"]))
    assert a.metin(A) == (KOK / "gunluk35_canli/2026-12-27_1848Z.txt").read_text(encoding="utf-8")
    assert "Model farkı: 8 Ocak, dört noktadan en az birinde kar eşiği: GEFS 6/31, ECMWF IFS 2/50." in m and "farkın kaynağı bu kayıttan söylenemiyor" in m
    assert "6 Ocak: aileler ayrılıyor; GEFS karsız yağış 21/31, ECMWF IFS karsız yağış 27/50 ile yağışsız 23/50, GEM yağışsız 12/21." in m
    G["uyeler"]["gefs16"]["ist"]["2027-01-08"].update(kar="3", birlikte="0", kar_yer={q: "3" for q in s.NOKTA})        # karşı örnek: iki model yakınsa fark sözü yok
    assert "Model farkı" not in "\n".join(s.metin(a.analiz(G)["gelisim"]))


def test_ortusen_kayitlar_toplanmaz(gercek):
    m = "\n".join(s.metin(gercek["kasim"][2]["gelisim"]))
    assert "Günleri örtüşenlerin sayıları toplanmaz" in m and len([p for p in Z(gercek, "kasim")["pencereler"] if p["tur"] == "aday"]) == 4


def test_karar_satir_ve_kanitlar_etkilenmez(gercek, monkeypatch):
    y = gercek["aralik"][1]
    A = a.analiz(copy.deepcopy(y))
    monkeypatch.setattr(s, "analiz", lambda G, A: {"pencereler": []})
    B = a.analiz(copy.deepcopy(y))
    for x in (A, B):
        x["gelisim"].pop("sentez35"), x["gelisim"].pop("ozet")
    assert A == B
