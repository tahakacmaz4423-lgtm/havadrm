"""7B.1: yerel sonuç grupları ve aynı üyede geçiş → soğuma → yerel sonuç. Elle kurulan girdiler YAPAY'dır; `kayıtlı` testleri depodaki gerçek örnekleri okur."""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gunluk35 as t35  # noqa: E402
import yerel_7b  # noqa: E402
from havadrm import gunluk35 as g35  # noqa: E402
from havadrm.analysis import analiz35 as a35, gelisim  # noqa: E402

KOSU = "2026-12-01T00:00+00:00"
KESIM = "2026-12-01T06:00+00:00"
D = [f"2026-12-{i:02d}" for i in range(1, 12)]
ORNEK = t35.ORNEK
KAYITLI = ["kasim/2026-11-25_0541Z", "kasim/2026-11-26_0541Z", "aralik/2026-12-26_0541Z", "aralik/2026-12-27_0541Z", "bugun/2026-12-27_1240Z"]


def h(L):
    return format(sum(1 << i for i in L), "x")


def satir(no, kosu=KOSU, saat=24, gecerli=None, **k):
    """YAPAY İstanbul satırı. k: gösteren üyelerin satırdaki sırası; no None ise üye numarası yazılmaz."""
    n = len(no) if no else 3
    r = {"n": n, "saat": saat, "kosu": kosu, "gecerli": h(range(n) if gecerli is None else gecerli)} | {q: h(k.get(q, [])) for q in ("kar", "birikme", "soguma", "yagis", "birlikte", "faz")}
    return r | ({"no": a35.numara_yaz(no)} if no else {})


def kapi(no, gun, kosu=KOSU, nw=(), hedef=None, son=None, gecerli=None):
    """YAPAY geçiş satırı; hedef: {gün: üyelerin sırası}; son: verinin bittiği gün (sonrası için bağ bilinmez)."""
    n = len(no) if no else 3
    r = {"n": n, "kosu": kosu, "gecerli": h(range(n) if gecerli is None else gecerli), "ist_tam": h(range(n)), "nw": h(nw), "ne": "0",
         "hedef": {g: {"nw": h(L), "ne": "0"} for g, L in (hedef or {}).items()}, "hedef_tam": {g: h(range(n)) for g in a35.gunler(gun, a35.kaydir(gun, 2)) if son is None or g <= son}}
    return r | ({"no": a35.numara_yaz(no)} if no else {})


def G(ist, kapi_=None, kod="gefs16", ek=()):
    return {"kesim": KESIM, "bugun": D[0], "urunler": {}, "uyeler": {kod: {"ist": ist, "kapi": kapi_ or {}, "ek": list(ek)}}}


def gecisli(no_i=(0, 1, 2), no_k=(0, 1, 2), kar=(0,), a=D[4], kar_gun=None, **k):
    """5 Aralık'lık bir günlük dönem; geçiş 4 Aralık'ta, soğuma 5 Aralık'ta (YAPAY)."""
    b = a35.kaydir(a, 2)
    I = {g: satir(list(no_i), kar=kar if g == (kar_gun or a) else [], yagis=kar if g == (kar_gun or a) else []) for g in a35.gunler(a, b)}
    X = {g: kapi(list(no_k), g, nw=[0] if g == D[3] else [], hedef={D[4]: [0]} if g == D[3] else {}, **k) for g in a35.gunler(a35.kaydir(a, -2), b)}
    return G(I, X), a, b


# --- numara -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("no,yazi", [([0, 1, 2, 3], "0-3"), ([1, 2, 7], "1-2,7"), ([2, 1], "2,1"), ([5], "5")])
def test_numara_sirasiyla_yazilir_ve_okunur(no, yazi):
    assert a35.numara_yaz(no) == yazi and a35.numaralar({"no": yazi, "n": len(no)}) == no


@pytest.mark.parametrize("r", [{"n": 3}, {"n": 3, "no": "0-1"}, {"n": 2, "no": "1,1"}, {"n": 2, "no": "a-b"}, {"n": 1, "no": None}])
def test_eksik_ya_da_tutarsiz_numara_uydurulmaz(r):
    assert a35.numaralar(r) is None


def test_sirasi_degisen_uye_numarasiyla_izlenir():
    """Pakette verilen karşı örnek: 1. gün sıra [1, 2], kar [1, 0]; 2. gün sıra [2, 1]. Aynı üye iki kez → 1/2; öteki üye → 2/2."""
    g = lambda ikinci: G({D[0]: satir([1, 2], kar=[0]), D[1]: satir([2, 1], kar=ikinci)})
    for ikinci, beklenen in (([1], 1), ([0], 2)):
        d = a35.donem(g(ikinci), "gefs16", "kar", D[0], D[1])
        assert (d["gosteren"], d["uye"]) == (beklenen, 2)
        assert gelisim.yerel(g(ikinci), "gefs16", D[0], D[1])["kar"] == beklenen


@pytest.mark.parametrize("ikinci,neden", [([1, 3], "günlerin üye numaraları farklı"), (None, "üye numarası yalnız bazı günlerde kayıtlı")])
def test_uyeleri_farkli_gunler_birlestirilmez(ikinci, neden):
    I = {D[0]: satir([1, 2], kar=[0]), D[1]: satir([1, 2], kar=[0])}
    I[D[1]] = satir(ikinci, kar=[0]) if ikinci else {k: v for k, v in I[D[1]].items() if k != "no"}
    r = a35.donem(G(I), "gefs16", "kar", D[0], D[1])
    assert r["gosteren"] is None and r["neden"] == neden and gelisim.yerel(G(I), "gefs16", D[0], D[1])["eksik"] == neden


# --- altı grup ----------------------------------------------------------------------------------------

def test_alti_grup_ayrik_ve_eksiksiz():
    """YAPAY, 6 üye: her grupta bir üye. 2. gün 18 saat, 5. üyenin yağışı olsa da kar sonucu bilinmez."""
    no = list(range(6))
    I = {D[0]: satir(no, kar=[0, 1], birikme=[0], yagis=[0, 1, 3]), D[1]: satir(no, yagis=[3])}
    r = gelisim.yerel(G(I), "gefs16", D[0], D[1])
    assert [r[g] for g in gelisim.GRUP] == [1, 1, 0, 1, 3, 0] and (r["kar"], r["kar_esigi_alti"], r["n"]) == (2, 4, 6)
    I[D[1]] = satir(no, saat=18, kar=[2], yagis=[2, 5])
    r = gelisim.yerel(G(I), "gefs16", D[0], D[1])
    assert [r[g] for g in gelisim.GRUP] == [1, 0, 2, 0, 0, 3] and r["kismi_gun"] == {D[1]: 18}


def test_gecersiz_uye_sifir_sayilmaz():
    r = gelisim.yerel(G({D[0]: satir([0, 1, 2], gecerli=[0, 1], kar=[0, 2])}), "gefs16", D[0], D[0])
    assert (r["kar"], r["iki_esik_de_alti"], r["kar_belirsiz"]) == (1, 1, 1)


@pytest.mark.parametrize("I,neden", [
    ({D[0]: satir([0, 1]), D[1]: satir([0, 1], kosu="2026-11-30T00:00+00:00")}, "farklı koşulardan"),
    ({D[0]: satir([0, 1], kosu=None)}, "bilinmiyor"),
    ({D[0]: satir([0, 1], kosu="2026-12-01T12:00+00:00")}, "veri kesiminden sonra"),
    ({D[0]: satir([0, 1], birikme=[0])}, "veri tutarsız"),
    ({}, "yerel üye verisi yok")])
def test_guvenilmeyen_veriden_grup_kurulmaz(I, neden):
    r = gelisim.yerel(G(I), "gefs16", D[0], D[len(I) - 1] if I else D[0])
    assert neden in r["eksik"] and "kar_belirsiz" not in r


def test_eksik_gunlu_donem_yalniz_alt_sinir_verir():
    r = gelisim.yerel(G({D[0]: satir([0, 1], kar=[1])}), "gefs16", D[0], D[2])
    assert r["eksik"] == "dönemin 3 gününden 1 günü ölçüldü" and r["gosteren"] == [1, 2]


@pytest.mark.parametrize("ad", KAYITLI)
def test_kayitli_gruplar_bagimsiz_sayimla_ayni(ad):
    """Gerçek kayıtlar: ortak işlevlerle kurulan gruplar, gönderilen bağımsız sayımla her gün ve dönemde aynıdır."""
    X = json.loads((ORNEK / f"{ad}.girdi.json").read_text())
    n = 0
    for kod, u in X["uyeler"].items():
        for d in a35.dilimler(X["bugun"]) + [{"ilk": a35.kaydir(X["bugun"], i), "son": a35.kaydir(X["bugun"], i + 6)} for i in range(1, 9)]:
            GN = a35.gunler(d["ilk"], d["son"])
            r = gelisim.yerel(X, kod, d["ilk"], d["son"])
            I, _, neden = a35._seri(X, kod, "ist", GN)
            if "eksik" in r:
                assert neden or len(I) < len(GN) or not I
                continue
            b = yerel_7b.say(I, GN, X["kesim"])
            assert {k: r[k] for k in b if k != "kosu"} == {k: v for k, v in b.items() if k != "kosu"} and sum(r[g] for g in gelisim.GRUP) == r["n"]
            n += 1
    assert n >= 25


def test_kayitli_8_10_ocak_paketteki_sayilar():
    X = json.loads((ORNEK / "bugun/2026-12-27_1240Z.girdi.json").read_text())
    A = a35.analiz(X)
    Y = A["gelisim"]["ana"][0]
    assert [Y["toplam"][g] for g in gelisim.GRUP] == [4, 21, 7, 61, 16, 44] and [Y["toplam"][k] for k in ("kar", "kar_esigi_alti", "kar_belirsiz")] == [32, 77, 44]
    assert A["olaylar"] == [] and A["aktif_aday"] == 0 and Y["tur"] == "inceleme"
    t = a35.metin(A)
    assert "8–10 Ocak · inceleme penceresi; olay ya da aday değildir." in t and "Bu toplam aile oyu ya da olasılık değildir; IFS ile AIFS aynı ailedir." in t
    assert "Bugünün tam günü önceki günün koşularından: GEFS 26.12 18.00, ECMWF IFS 26.12 12.00 UTC." in t


# --- gelişim ------------------------------------------------------------------------------------------

def test_ayni_uyede_gecis_soguma_ve_kar_baglanir():
    r = gelisim.bag(*(lambda g, a, b: (g, "gefs16", a, b))(*gecisli()))
    assert r["neden"] == "" and r["eslesen"] == 3 and r["gecis"]["bagli"] == 1 and r["bagli_kar"]["ayni_gun"] == 1 and r["uye_no"]["bagli_ve_ayni_gun_kar"] == "0"
    assert r["gecis"]["gecis_yok"] == 2 and sum(r["gecis"].values()) == 3 and r["kapi"] == {"yalniz_balkan": 1, "yalniz_kirim": 0, "ikisi": 0}


def test_kumelerin_sirasi_farkliysa_numara_eslestirir():
    """Geçişin ilk satırdaki üyesi 7, karın ilk satırdaki üyesi 3: bit sırası eşleşir, üye eşleşmez."""
    g, a, b = gecisli(no_i=(3, 7, 9), no_k=(7, 3, 9), kar=(0,))
    r = gelisim.bag(g, "gefs16", a, b)
    assert r["bagli_kar"] == {"ayni_gun": 0, "sonraki_gun": 0, "onceki_gun": 0, "yok_ya_da_belirsiz": 1} and r["uye_no"]["bagli"] == "7" and r["uye_no"]["kar"] == "3"
    g, a, b = gecisli(no_i=(3, 7, 9), no_k=(7, 3, 9), kar=(1,))
    assert gelisim.bag(g, "gefs16", a, b)["bagli_kar"]["ayni_gun"] == 1


def test_bir_kumede_eksik_uye_ortak_sayidan_duser():
    g, a, b = gecisli(no_i=(0, 1, 2), no_k=(0, 2))
    r = gelisim.bag(g, "gefs16", a, b)
    assert (r["eslesen"], r["yerel_n"], r["gecis_n"]) == (2, 3, 2)


@pytest.mark.parametrize("boz,neden", [
    (lambda X: [r.pop("no") for r in X["ist"].values()], "kaynak üye numarası bu girdide kayıtlı değil"),
    (lambda X: [r.pop("no") for r in X["kapi"].values()], "kaynak üye numarası bu girdide kayıtlı değil"),
    (lambda X: [r.update(kosu="2026-11-30T18:00+00:00") for r in X["kapi"].values()], "aynı koşudan okunamıyor"),
    (lambda X: [r.update(no="11-13") for r in X["kapi"].values()], "ortak üye numarası yok"),
    (lambda X: X["ist"].popitem(), "iki küme birlikte yok")])
def test_kimligi_ya_da_kosusu_tutmayan_kume_baglanmaz(boz, neden):
    g, a, b = gecisli()
    boz(g["uyeler"]["gefs16"])
    r = gelisim.bag(g, "gefs16", a, b)
    assert neden in r["neden"] and r["neden"].startswith("birlikte ölçülemedi") and r["eslesen"] == 0 and "capraz" not in r


def test_ayni_gun_ile_sonraki_gun_ayri_sayilir():
    """Karşı örnek: soğuma 5 Aralık'ta, kar 6 Aralık'ta. Aynı üye ama aynı gün değil; aynı saat hiç söylenmez."""
    g, a, b = gecisli(kar_gun=D[5])
    r = gelisim.bag(g, "gefs16", a, b)
    assert r["bagli_kar"] == {"ayni_gun": 0, "sonraki_gun": 1, "onceki_gun": 0, "yok_ya_da_belirsiz": 0} and r["bagli_ayni_saatte_yagis"] == 0


def test_baglanmayan_bilinmeyen_ve_gecissiz_ayri():
    """YAPAY 4 üye: 0 geçip bağlanmaz, 1 veri bitiminde geçer (bilinmez), 2 geçişsiz kar gösterir, 3 geçişi ölçülememiş."""
    no, a, b = [0, 1, 2, 3], D[4], D[5]
    I = {g: satir(no, kar=[2], yagis=[2]) for g in (a, b)}
    X = {g: kapi(no, g, nw=[0] if g == D[2] else [1] if g == D[5] else [], son=D[5], gecerli=[0, 1, 2]) for g in a35.gunler(D[2], b)}
    r = gelisim.bag(G(I, X), "gefs16", a, b)
    assert r["gecis"] == {"bagli": 0, "baglanti_bilinmiyor": 1, "donem_disina": 0, "baglanmadi": 1, "gecis_yok": 1, "gecis_olculemedi": 1}
    assert r["kar"] == 1 and r["kar_gecissiz"] == 1                        # geçiş olmaması karı dışlamaz


def test_iki_ayri_gunun_tepesi_tek_rota_sayilmaz():
    """Bir üyede geçiş, öteki üyede soğuk ve kar: iki yüksek sayı bir bağ etmez."""
    a, b, no = D[4], D[5], [0, 1]
    I = {g: satir(no, kar=[1], soguma=[1], yagis=[1]) for g in (a, b)}
    X = {g: kapi(no, g, nw=[0] if g == D[3] else []) for g in a35.gunler(D[2], b)}
    r = gelisim.bag(G(I, X), "gefs16", a, b)
    assert r["gecis"]["bagli"] == 0 and r["gecis"]["baglanmadi"] == 1 and r["bagli_kar"]["ayni_gun"] == 0


@pytest.mark.parametrize("ad", KAYITLI)
def test_kayitli_bag_eski_gecis_sayimiyla_tutarli(ad):
    """Gerçek kayıtlar: bağlanan üye sayısı 7A.2'nin sayımıyla aynı; altı geçiş durumu ve çapraz tablo bütün üyeleri bir kez sayar."""
    X = json.loads((ORNEK / f"{ad}.girdi.json").read_text())
    n = 0
    for x in a35.analiz(X)["gelisim"]["ana"]:
        for k, r in x["bag"].items():
            if r["neden"]:
                continue
            assert r["eslesen"] == r["yerel_n"] == r["gecis_n"] == {"gefs16": 31, "ifs_ens": 50}[k]
            e = a35.gecis_bagi(X, k, x["start"], x["end"])
            if e["toplam"] is not None and e["neden"] == "":
                assert r["gecis"]["bagli"] == e["toplam"]
            assert sum(r["gecis"].values()) == r["eslesen"] and all(sum(c.values()) == r["gecis"][q] for q, c in r["capraz"].items())
            assert sum(r["bagli_kar"].values()) == r["gecis"]["bagli"] and sum(r["kapi"].values()) == r["gecis"]["bagli"]
            n += 1
    assert n


@pytest.mark.parametrize("ad", KAYITLI)
def test_kayitli_sira_karistirilsa_da_rapor_ayni(ad):
    """Gerçek kaydın İstanbul satırlarında üye sırası her gün başka türlü karıştırılır; numaralar doğru taşındıkça bütün gelişim bölümü aynı kalır."""
    import random
    X = json.loads((ORNEK / f"{ad}.girdi.json").read_text())
    Y = copy.deepcopy(X)
    z = random.Random(7)
    for u in Y["uyeler"].values():
        for S in (u, *u["ek"]):
            for r in S.get("ist", {}).values():
                p = z.sample(range(r["n"]), r["n"])
                no = a35.numaralar(r)
                r["no"] = a35.numara_yaz([no[i] for i in p])
                for q in ("gecerli", "kar", "birikme", "soguma", "yagis", "birlikte", "faz"):
                    r[q] = h([j for j, i in enumerate(p) if int(r[q], 16) >> i & 1])
    assert a35.analiz(X)["gelisim"] == a35.analiz(Y)["gelisim"]


# --- rapor ---------------------------------------------------------------------------------------------

def test_numarasiz_eski_girdi_okunur_ama_kumeler_eslenmez():
    """7A.2 girdisi: gruplar kurulur, geçiş bağı kurulmaz, öteki bölümler aynı kalır."""
    X = json.loads((ORNEK / "kasim/2026-11-26_0541Z.girdi.json").read_text())
    E = copy.deepcopy(X)
    for u in E["uyeler"].values():
        for S in (u, *u["ek"]):
            for t in ("ist", "kapi"):
                for r in S.get(t, {}).values():
                    r.pop("no"), r.pop("faz", None)
    A, B = a35.analiz(X), a35.analiz(E)
    assert [r["neden"] for r in B["gelisim"]["ana"][0]["bag"].values()] == ["birlikte ölçülemedi: kaynak üye numarası bu girdide kayıtlı değil"] * 2
    assert B["gelisim"]["ana"][0]["toplam"] == A["gelisim"]["ana"][0]["toplam"] and {k: v for k, v in A.items() if k not in ("gelisim", "kanitlar")} == {k: v for k, v in B.items() if k not in ("gelisim", "kanitlar")}
    t = a35.metin(B)
    assert "geçiş ile yerel sonuç eşleştirilemedi: kaynak üye numarası bu girdide kayıtlı değil" in t and "kar koşullarında yağış" not in t.split("GÜNLER\n")[0].split("YEREL SONUÇLAR")[1].split("AYNI GÜN")[0].replace("yağışı kar koşullarında", "")


def test_gelisimsiz_eski_rapor_ayni_metni_verir():
    A = json.loads((ORNEK / "kasim/2026-11-26_0541Z.rapor.json").read_text())
    A.pop("gelisim")
    assert "YEREL SONUÇLAR" not in a35.metin(A) and "NASIL SONUÇLANABİLİR" not in a35.metin(A)


def test_uye_satiri_olmayan_girdide_bolum_acilmaz():
    A = a35.analiz(t35.girdi())
    assert A["gelisim"] is None and "YEREL SONUÇLAR" not in a35.metin(A)


def test_kasim_duzen_destegi_ile_yerel_kar_ayri():
    X = json.loads((ORNEK / "kasim/2026-11-26_0541Z.girdi.json").read_text())
    A = a35.analiz(X)
    f, t = A["gelisim"]["gun_farki"], a35.metin(A)
    assert f["gun"] == "2026-12-02" and f["kar"] == [[3, 31], [21, 50]] and f["birlikte_degisen"] == []
    assert f["nokta"][1]["catalca"] == [20, 50] and f["nokta"][1]["merkez"] == [3, 50]
    assert "GEFS ve ECMWF genel düzeni destekliyor, ama 2 Aralık günü kar göstergesi GEFS'te 3/31, ECMWF IFS'te 21/50 üyede." in t and "neden olduğu kanıtlanmadı" in t


@pytest.mark.parametrize("ad", KAYITLI)
def test_bolumde_yuzde_ve_kesinlik_yok(ad):
    A = a35.analiz(json.loads((ORNEK / f"{ad}.girdi.json").read_text()))
    s = "\n".join(A["gelisim"]["ozet"] + gelisim.teknik(A["gelisim"])).lower()
    assert "%" not in s and not any(x in s for x in ("kupkuru", "kesin", "ihtimal", "bekleniyor", "yağacak", "imkânsız"))
    assert A["olasilik"]["deger"] is None and len(A["gelisim"]["dilimler"]) == 15


def test_uzak_ve_tek_aile_sessiz():
    A = a35.analiz(json.loads((ORNEK / "bugun/2026-12-27_1240Z.girdi.json").read_text()))["gelisim"]
    assert all(x["sessiz"] for x in A["dilimler"] if x["tur"] == "dönem") and not A["dilimler"][5]["sessiz"]
    s = A["dilimler"][-1]
    assert s["toplam"] is None and s["hafta"] and "yalnız hafta bilgisi" in "\n".join(gelisim.teknik(A))


def test_karar_ve_takvim_gelisimden_etkilenmez(monkeypatch):
    """Bölüm yalnız ekler: kapatıldığında raporun öteki bütün alanları aynı kalır."""
    X = json.loads((ORNEK / "bugun/2026-12-27_1240Z.girdi.json").read_text())
    A = a35.analiz(X)
    monkeypatch.setattr(gelisim, "analiz", lambda *a: None)
    B = a35.analiz(X)
    assert {k: v for k, v in A.items() if k not in ("gelisim", "kanitlar")} == {k: v for k, v in B.items() if k not in ("gelisim", "kanitlar")} and A["kanitlar"][:len(B["kanitlar"])] == B["kanitlar"]


def test_ayni_gunun_iki_raporu_dun_bugun_sayilmaz(tmp_path):
    """27 Aralık 08.41 raporundan sonra aynı gün 15.40 raporu: ikincisi birinciyi dün saymaz."""
    g35.uret(tmp_path, json.loads((ORNEK / "aralik/2026-12-27_0541Z.girdi.json").read_text()))
    g35.uret(tmp_path, json.loads((ORNEK / "bugun/2026-12-27_1240Z.girdi.json").read_text()))
    assert g35.rapor(tmp_path / "yeniden", "2026-12-27")["fark"]["var"] is False


def test_uyelerin_numarasi_yukleyiciden_gelir():
    """YAPAY topluluk, üye numaraları 0, 3, 5: satır kaynağın numaralarını yazar; numara yoksa `no` hiç yazılmaz."""
    import numpy as np
    from datetime import date
    u = {q: np.array([True, False, True]) for q in ("gecerli", "kar", "birikme", "soguma", "yagis", "birlikte", "faz")}
    r = {"saat": 24, "kosu": KOSU, "_uye": u, "_no": [0, 3, 5]}
    ad = a35.URUN["gefs16"][0]
    f = lambda r: g35.uyeler({"kar": {ad: {date(2026, 12, 1): r}}}, date(2026, 12, 1))["gefs16"]["ist"]["2026-12-01"]
    assert f(r)["no"] == "0,3,5" and f(r)["kosu"] == KOSU and "no" not in f(r | {"_no": None}) and "no" not in f(r | {"_no": [0, 1]})
