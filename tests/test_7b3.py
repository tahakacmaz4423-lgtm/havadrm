"""7B.3: aynı tarihlerin iki koşusu ile aynı kimlikli sistemin değişimi ayrı okunur.

`gercek` testleri depodaki iki ardışık sabahın kayıtlı girdisini okur (25–26 Kasım, 26–27 Aralık 05.41 UTC; ham arşivden sonradan kuruldu).
Elle kurulan ya da değiştirilen veri YAPAY'dır."""
import copy
import itertools
import json
import logging
import random
import re
from pathlib import Path

import pytest

from havadrm import gunluk35 as g35
from havadrm.analysis import analiz35 as a35, buyuk, gelisim, revizyon35 as r35, sentez35
from tests.test_gunluk35 import girdi, gun, iki_gun, olay

KOK = Path(__file__).parents[1] / "ornek/gunluk35_cift"
CIFT = {"kasim": ("2026-11-25", "2026-11-26"), "aralik": ("2026-12-26", "2026-12-27")}


def oku(ad):
    return [json.loads((KOK / ad / f"{d}_0541Z.girdi.json").read_text(encoding="utf8")) for d in CIFT[ad]]


def satir(G):
    return a35.analiz(copy.deepcopy(G))["satir"] | {"revizyon35": r35.sakla(G)}


@pytest.fixture(scope="module")
def gercek(tmp_path_factory):
    out = {}
    for ad in CIFT:
        t = tmp_path_factory.mktemp(ad)
        d, s = oku(ad)
        g35.uret(t, d)
        g35.uret(t, s)
        k = t / "yeniden"
        out[ad] = {"dun_G": d, "G": s, "k": k, "dun": g35.rapor(k, d["bugun"]), "A": g35.rapor(k, s["bugun"]), "metin": (k / f"rapor/{s['bugun']}.txt").read_text(encoding="utf8")}
    return out


@pytest.mark.parametrize("ad", CIFT)
def test_gercek_cift_ornek_metni_ve_raporu_verir(gercek, ad, caplog):
    A = gercek[ad]
    b = CIFT[ad][1]
    assert A["metin"] == (KOK / ad / f"{b}_0541Z.txt").read_text(encoding="utf8")
    assert A["A"] == json.loads((KOK / ad / f"{b}_0541Z.rapor.json").read_text(encoding="utf8"))
    with caplog.at_level(logging.WARNING):
        a35.analiz(copy.deepcopy(A["G"]), satir(A["dun_G"]))
    assert "kurulamadı" not in caplog.text and A["A"]["bildirim_uretir"] is False


# --- kayıt boyutu ve bozuk kayıt ----------------------------------------------------------------------

def test_dosya_kayipsiz_ve_iki_tam_gun_sigar(gercek):
    for ad, A in gercek.items():
        p = A["k"] / "gecmis.json"
        S = g35._satirlar(A["k"])
        assert [x["revizyon35"] for x in S.values()] == [json.loads(json.dumps(r35.sakla(G))) for G in (A["dun_G"], A["G"])]
        assert S[A["G"]["bugun"]]["urunler"] == A["A"]["satir"]["urunler"]
        duz = sum(len(g35._json(x).encode()) for x in S.values())
        assert p.stat().st_size < g35.BELGE_SINIR < 256 * 1024 < duz                          # düz yazılsa sığmazdı


def test_altmis_gunluk_kayit_sinirda_kalir_YAPAY(gercek, tmp_path):
    """Gerçek dört kayıtlı satır 60 ayrı tarihe kopyalanır; yalnız boyut sınanır."""
    A = gercek["kasim"]
    x = g35._satirlar(A["k"])["2026-11-26"]
    S = {gun(-i): (x if i < 2 else {k: v for k, v in x.items() if k != "revizyon35"}) | {"gun": gun(-i)} for i in range(g35.SAKLA)}
    g35._sakla(tmp_path, S)
    M = g35._satirlar(tmp_path)
    assert (tmp_path / "gecmis.json").stat().st_size <= g35.BELGE_SINIR and len(M) == g35.SAKLA and [d for d in M if "revizyon35" in M[d]] == [gun(-1), gun(0)]


@pytest.mark.parametrize("sinir,satir_n,dilim", [(100_000, 60, 1), (55_000, None, 1)])
def test_sinir_asilirsa_once_eski_ayrinti_gider_bugun_kalir_YAPAY(gercek, tmp_path, monkeypatch, caplog, sinir, satir_n, dilim):
    x = g35._satirlar(gercek["aralik"]["k"])["2026-12-27"]
    S = {gun(-i): (x if i < 2 else {k: v for k, v in x.items() if k != "revizyon35"}) | {"gun": gun(-i)} for i in range(g35.SAKLA)}
    monkeypatch.setattr(g35, "BELGE_SINIR", sinir)
    g35._sakla(tmp_path, S)
    M = g35._satirlar(tmp_path)
    assert (tmp_path / "gecmis.json").stat().st_size <= sinir and "eski ayrıntı bırakıldı" in caplog.text
    assert len(M) == satir_n if satir_n else 2 <= len(M) < 60
    assert [d for d in M if "revizyon35" in M[d]] == [gun(0)] and M[gun(0)] == S[gun(0)]


def _yaz(k, S):
    k.mkdir(parents=True, exist_ok=True)
    (k / "gecmis.json").write_text(g35._json({"sema": a35.SEMA, "ozet": g35._ozet(S), "satirlar": S}), encoding="utf8")


@pytest.mark.parametrize("bozuk", [None, [], 5, {}, {"z": 3}, {"z": "!!"}, {"z": "AAAA"}, {"surum": 1, "z": "eJw="}, {"uyeler": []}, {"surum": 1}, "KES", "KOKENSIZ", "ESKI_SURUM", "URUNSUZ"])
def test_bozuk_ya_da_eski_uye_kaydi_raporu_durdurmaz_YAPAY(tmp_path, bozuk):
    d, s = oku("aralik")
    x = a35.analiz(copy.deepcopy(d))["satir"]
    tam = r35.sakla(d)
    bozuk = {"KES": {"z": g35._sik(tam)["z"][:4000]}, "KOKENSIZ": {k: v for k, v in tam.items() if k not in ("koken", "kaynaklar")}, "ESKI_SURUM": tam | {"surum": 0},
             "URUNSUZ": tam | {"uyeler": {"gefs16": None, "ifs_ens": {"ist": 3}}}}.get(bozuk, bozuk) if isinstance(bozuk, str) else bozuk
    _yaz(tmp_path / "yeniden", [x | {"revizyon35": bozuk}])
    r = g35.uret(tmp_path, s)
    A = g35.rapor(tmp_path / "yeniden", s["bugun"])
    assert r["durum"] == "yazıldı" and A["fark"]["var"] and A["gelisim"]["revizyon35"]["neden"] and "AYNI TARİHLERDE" not in a35.metin(A)
    assert len(A["gelisim"]["ozet"]) == 3 and "Dünden bugüne" not in " ".join(A["gelisim"]["ozet"])


def test_uye_kaydi_olmayan_eski_satir_calismaya_devam_eder(tmp_path):
    d, s = oku("kasim")
    _yaz(tmp_path / "yeniden", [a35.analiz(copy.deepcopy(d))["satir"]])                       # 7B.2 biçimi: sıkışık değil, üye dilimi yok
    g35.uret(tmp_path, s)
    A = g35.rapor(tmp_path / "yeniden", s["bugun"])
    assert A["fark"]["olaylar"][0]["kayma_gun"] == 1 and A["gelisim"]["revizyon35"]["neden"]


def test_acilamayan_model_degerleri_belgeyi_bozuk_sayar(tmp_path):
    x = a35.analiz(copy.deepcopy(oku("aralik")[0]))["satir"]
    _yaz(tmp_path, [x | {"urunler": {"z": "bozuk"}}])
    assert g35._satirlar(tmp_path) == {} and (tmp_path / "gecmis.json.bozuk").exists()


def test_iki_gun_once_dunun_yerine_gecmez():
    d, s = oku("aralik")
    x = satir(d)
    x["gun"] = x["revizyon35"]["bugun"] = "2026-12-25"
    R = r35.hesap(x, satir(s), a35.analiz(copy.deepcopy(s))["gelisim"])
    assert R["neden"] and "pencereler" not in R


# --- aynı kimlikle izlenen sistem ------------------------------------------------------------------------

def test_gercek_sistem_yalniz_iki_gun_de_eslesen_kayitta_yon_alir(gercek):
    R = {x["id"]: x for x in gercek["kasim"]["A"]["gelisim"]["revizyon35"]["sistemler"]}
    x = R[1]
    assert x["hal"] == "eşleşti" and x["onceki"] == ["2026-12-01", "2026-12-07"] and x["yeni"] == ["2026-12-02", "2026-12-08"] and x["kayma_gun"] == 1
    assert len(x["ortak"]) == 6 and x["gelen_gun"] == ["2026-12-08"] and x["giden_gun"] == ["2026-12-01"] and x["kosu"] == ["2026-11-24T00:00+00:00", "2026-11-25T00:00+00:00"]
    assert x["yon"] == next(o for o in gercek["kasim"]["A"]["olaylar"] if o["id"] == 1)["yon"]
    assert R[4]["hal"] == "yeni" and R[4]["yon"] is None and "oy" not in R[4] and R[3]["hal"] == "belirsiz" and R[3]["yon"] is None and "oy" not in R[3]
    assert gercek["aralik"]["A"]["gelisim"]["revizyon35"]["sistemler"] == [] and "İnceleme penceresi olay sayılmaz" in gercek["aralik"]["metin"]


def _sistem(x, y, **k):
    kd, ks = (a35.Kaynaklar(girdi(b, **k)) for b in (gun(-1), gun(0)))
    return r35.sistemler(x, y, kd, ks)


def test_kapanan_geri_gelen_ve_yeniden_eslesen_yon_almaz_YAPAY():
    o = {"id": 1, "start": gun(9), "end": gun(15), "orta": gun(12), "puan": 6, "oy": {"NCEP": "destek"}, "isaretler": [], "eslesti": True, "yon": "güçleniyor", "takvim": {"ilk_gorulen_gun": gun(-9)}}
    dun, simdi = ({"gun": gun(i), "olaylar": L} for i, L in ((-1, [o | {"id": 1}, o | {"id": 2, "start": gun(-7), "end": gun(-1)}, o | {"id": 3, "eslesti": False}, o | {"id": 5}, o | {"id": 6}]),
                                                            (0, [o | {"id": 3}, o | {"id": 4}, o | {"id": 5, "eslesti": False}, o | {"id": 6}, o | {"id": 8, "takvim": {"ilk_gorulen_gun": gun(0)}}])))
    R = {x["id"]: x for x in _sistem(dun, simdi)}
    assert {i: x["hal"] for i, x in R.items()} == {1: "bugün açık değil", 2: "dönemi geçti", 3: "yeniden eşleşti", 4: "geri gelen", 5: "belirsiz", 6: "eşleşti", 8: "yeni"}
    assert {i for i, x in R.items() if x["yon"]} == {6}
    for x in R.values():
        assert not (x["yon"] is None and re.search("güçleniyor|zayıflıyor|yönü", r35._sistem(x)))


def test_ayni_35_gunluk_kosuda_sistem_yonu_soylenmez_YAPAY():
    o = {"id": 6, "start": gun(9), "end": gun(15), "orta": gun(12), "puan": 6, "oy": {"NCEP": "destek"}, "isaretler": [], "eslesti": True, "yon": "güçleniyor", "takvim": {}}
    K = [a35.Kaynaklar(girdi(b)) for b in (gun(0), gun(0))]
    x, = r35.sistemler({"gun": gun(-1), "olaylar": [o]}, {"gun": gun(0), "olaylar": [o]}, *K)
    assert x["yon"] is None and x["neden"] == "yeni koşu yok"


def test_gercek_kesisen_kayitlar_ortak_gunuyle_yazilir(gercek):
    R = gercek["kasim"]["A"]["gelisim"]["revizyon35"]
    K = {tuple(x["kayit"]): x["gun"] for x in R["kesisen"]}
    assert K[1, 2] == ["2026-12-08"] and (1, 3) not in K
    assert "toplanmaz" in gercek["kasim"]["metin"] and gercek["aralik"]["A"]["gelisim"]["revizyon35"]["kesisen"] == []


# --- eski DÜNDEN FARK bölümü -----------------------------------------------------------------------------

def test_gercek_farkli_zirve_gunu_tarih_kaymasidir(gercek):
    o = next(o for o in gercek["kasim"]["A"]["fark"]["olaylar"] if o["id"] == 1)
    f = next(f for f in o["fiziksel"] if f["urun"] == "gefs16" and f["konu"] == "kar")
    assert f["zirve_gunu"] == ["2026-12-02", "2026-12-08"] and f["yon"] == "zirve günü değişti" and f["fark"] is None
    assert [(d["gun"], d["dun"][0], d["bugun"][0]) for d in f["ayni_gun"]] == [("2026-12-02", 2, 3), ("2026-12-08", 1, 7)]
    assert all(a35.an(q) > a35.an(p) for d in f["ayni_gun"] for p, q in [d["kosu"]])
    t = gercek["kasim"]["metin"]
    assert "kar en yüksek günü 2 Aralık → 8 Aralık, 6 gün ileri (aynı günler: 2 Aralık 2/31 → 3/31, 8 Aralık 1/31 → 7/31)" in t and "kar 2/31 (2 Aralık) → 7/31 (8 Aralık)" not in t
    for ad in gercek:
        F = gercek[ad]["A"]["fark"]
        for f in [f for o in F["olaylar"] for f in o["fiziksel"]] + (F["inceleme"] or {"fiziksel": []})["fiziksel"]:
            assert (f["fark"] is None) == (f["yon"] not in ("arttı", "azaldı", "benzer")) and (f["yon"] == "zirve günü değişti") <= (f["zirve_gunu"][0] != f["zirve_gunu"][1])


def test_eski_kosu_ve_farkli_payda_yon_vermez_YAPAY():
    d = gun(-1)
    x = girdi(d, pay={("gefs16", "kar", 14): 3}, pencere=(13, 15))
    y = girdi(pay={("gefs16", "kar", 13): 20})
    for r in y["kaynaklar"]:
        r["baslangic"] = f"{gun(-2)}T00:00+00:00"                                             # bugün okunan koşu dünkünden eski
    A = iki_gun(copy.deepcopy(x), y)
    F = A["fark"]["inceleme"]["fiziksel"]
    assert {f["yon"] for f in F} == {"yeni koşu yok"} and all(f["fark"] is None and not f["ayni_kosu"] for f in F) and "yeni koşu yok, yön söylenmedi" in a35.metin(A)
    y = girdi(pay={("gefs16", "kar", 13): 20})
    for G in y["urunler"]["gefs16"]["gun"].values():
        for k, v in G.items():
            if isinstance(v, list):
                v[1] = 21
    A = iki_gun(copy.deepcopy(x), y)
    F = [f for f in A["fark"]["inceleme"]["fiziksel"] if f["urun"] == "gefs16"]
    assert {f["yon"] for f in F} == {"üye sayısı değişti"} and "üye sayısı değişti, yön söylenmedi" in a35.metin(A) and "3/31 (9 Ocak) → 20/21" not in a35.metin(A)


# --- kapılar ---------------------------------------------------------------------------------------------

def _yapay_kapi(rnd, n=2):
    """Bir haftalık küçük geçiş satırları: rastgele eksik gün, eksik hedef."""
    b, s = "2027-01-10", "2027-01-11"
    X = {}
    for d in a35.gunler(a35.kaydir(b, -a35.ONCE), s):
        h = lambda p: format(sum((rnd.random() < p) << i for i in range(n)), "x")
        g_, w, e = h(.93), h(.12), h(.12)
        X[d] = {"n": n, "no": f"0-{n-1}", "saat": 24, "kosu": "2027-01-01T00:00+00:00", "gecerli": g_, "nw": w, "ne": e, "hedef": {}, "hedef_tam": {}}
        for t in a35.gunler(d, a35.kaydir(d, 2)):
            tam = h(.8)
            X[d]["hedef_tam"][t] = tam
            m = {k: format(int(h(.5), 16) & int(v, 16) & int(g_, 16) & int(tam, 16), "x") for k, v in (("nw", w), ("ne", e))}
            if any(int(v, 16) for v in m.values()):
                X[d]["hedef"][t] = m
    return b, s, X


def test_kapi_sinirlari_her_olasi_tamamlamayi_kapsar_YAPAY():
    """Eksik her hücre iki yöne de doldurulur; sınırlar bütün sonuçların tam zarfıdır."""
    rnd, denenen = random.Random(3), 0
    for _ in range(400):
        b, s, X = _yapay_kapi(rnd, 1)
        G = {"uyeler": {"gefs16": {"kapi": X, "ek": []}}}
        S = r35.kapi_sinir(G, "gefs16", b, s, "2027-01-01T00:00+00:00")
        # tek üye: her kapıda kesin bağ var mı, bilinmeyen bağ olabilir mi
        var, bos = {}, {}
        for y in ("nw", "ne"):
            var[y] = any(int(m[y], 16) for d in X for t, m in X[d]["hedef"].items() if b <= t <= s)
            bos[y] = any(not int(X[d]["gecerli"], 16) or int(X[d][y], 16) and any(not int(v, 16) for v in X[d]["hedef_tam"].values()) for d in X)
        U = [(w, e) for w, e in itertools.product((0, 1), repeat=2) if (var["nw"] <= w <= (var["nw"] or bos["nw"])) and (var["ne"] <= e <= (var["ne"] or bos["ne"]))]
        for k, f in (("yalniz_balkan", lambda w, e: w and not e), ("yalniz_kirim", lambda w, e: e and not w), ("ikisi", lambda w, e: w and e)):
            L = [int(bool(f(w, e))) for w, e in U]
            assert S[k] == [min(L), max(L)]
        denenen += len(U) > 1
    assert denenen > 50


def test_toplam_ayni_iken_bilesim_degisir(gercek):
    P = {x["k"]: x for x in gercek["kasim"]["A"]["gelisim"]["revizyon35"]["pencereler"]}
    U = P[2]["urunler"]["gefs16"]["gecis"]
    assert U["dun"][0] == U["bugun"][0] == 10 and U["yon"] == "aynı" and U["bilesim"]["sonuc"] == "toplam aynı, bileşim değişti"
    U = P[1]["urunler"]["ifs_ens"]["gecis"]
    assert U["yon"] == "belirsiz" and U["dun"] == [13, 50, 6] and U["bugun"] == [14, 50, 2]
    for A in gercek.values():
        for x in A["A"]["gelisim"]["revizyon35"]["pencereler"]:
            for U in x["urunler"].values():
                if B := U["gecis"].get("bilesim"):
                    assert not B["neden"] and all(s[0] <= v <= s[1] for q in B["gruplar"].values() for v, s in zip((q["dun"], q["bugun"]), q["sinir"]))


def test_bilinmeyen_kapi_yon_vermez_YAPAY():
    X, Y = ({"kapi": {"yalniz_balkan": a, "yalniz_kirim": 0, "ikisi": 0}} for a in (2, 4))
    sinir = lambda lo, hi: {"yalniz_balkan": [lo, hi], "yalniz_kirim": [0, 0], "ikisi": [0, 0]}
    f = lambda s, t: r35.bilesim(X, Y, [s, t], "aynı")
    assert f(sinir(1, 5), sinir(4, 4))["gruplar"]["yalniz_balkan"]["yon"] == "belirsiz" and f(sinir(1, 5), sinir(4, 4))["sonuc"] == "bileşimin yönü belirsiz"
    assert f(sinir(2, 3), sinir(4, 4))["gruplar"]["yalniz_balkan"]["yon"] == "arttı" and f(sinir(2, 2), None)["neden"]


def test_kucuk_fark_benzer_belirsiz_fark_yonsuz():
    assert r35.soz([10, 31, 0], [12, 31, 0]) == "benzer" and r35.soz([4, 31, 0], [13, 31, 0]) == "arttı" and r35.soz([13, 50, 6], [14, 50, 2]) == "yönü belirsiz" and r35.soz([5, 31, 0], [5, 31, 0]) == "aynı"


# --- öncü işaretler ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("ad", CIFT)
def test_gercek_dun_izlenecek_denen_her_isaret_bugun_bildirilir(gercek, ad):
    """Dünkü raporun kaydettiği `yarin` işaretleri ile izleme birebir; değerler iki raporun kendi hesabından gelir."""
    A = gercek[ad]
    dun, R = A["dun"], A["A"]["gelisim"]["revizyon35"]
    P = dun["gelisim"]["ana"]
    B = {(p["start"], p["end"], s["k"], k): m["yarin"] for p in P for s in p["alternatifler"] for k, m in s["modeller"].items() if m["yarin"]["isaret"]}
    I = {(x["start"], x["end"], x["grup"], x["urun"]): x for x in R["izleme"] if x["isaret"]}
    assert B and set(I) == set(B)
    for q, x in I.items():
        assert (x["isaret"], x["zaman"], x["dun"]["fark"], x["dun"]["hata"]) == (B[q]["isaret"], B[q]["zaman"], B[q]["fark"], B[q]["hata"])
        assert x["neden"] or (x["bugun"]["olculen"][0] > 0 and a35.an(x["kosu"][1]) > a35.an(x["kosu"][0]) and x["kaynak"][0] == x["kaynak"][1])
        assert f"{x['bugun']['ayni_yon']} aynı yönde" in r35._izle(x) if x["bugun"] else "karşılaştırılamadı" in r35._izle(x)


def test_gercek_siradan_dusen_isaret_ve_yeni_isaret(gercek):
    L = gercek["kasim"]["A"]["gelisim"]["revizyon35"]["izleme"]
    x = next(x for x in L if x["kayit"] == 1 and x["urun"] == "gefs16" and x["grup"] == "bagli")
    assert x["isaret"] != x["yeni"]["isaret"] == "rusya" and x["sira"] == x["sayi"] == 7
    assert round(x["yeni"]["bugun"]["fark"], 1) == -2.0 and x["bugun"]["olculen"] == [15, 15] and x["dun"]["olculen"] == [6, 6]
    t = gercek["kasim"]["metin"]
    assert "bugün 7 işaret içinde 7. sırada. Bugün öne geçen: Batı Rusya 850 hPa sıcaklığı −2,0 °C" in t and "değişimin nedeni gösterilmez" in t
    ilk = [x for x in gercek["aralik"]["A"]["gelisim"]["revizyon35"]["izleme"] if not x["isaret"]]
    assert ilk and all(x["neden"] == "dün bu grupta izlenecek işaret yoktu" and x["yeni"]["dun"] is None for x in ilk) and "Bugün öne çıkan:" in gercek["aralik"]["metin"]


def test_ayri_orneklenen_buyuk_olcek_ve_eski_kosu_birlestirilmez_YAPAY():
    d, s = oku("kasim")
    gercek_, say = buyuk.karsilastir, []

    def ayri(G, kod, *a):
        o = gercek_(G, kod, *a)
        return o | {"kaynak": "hareket" if o.get("kaynak") == "desen" else "desen"} if G["bugun"] == "2026-11-26" and o.get("kaynak") else o
    with pytest.MonkeyPatch.context() as m:
        m.setattr(buyuk, "karsilastir", ayri)
        R = a35.analiz(copy.deepcopy(s), satir(d))["gelisim"]["revizyon35"]
    L = [x for x in R["izleme"] if x["isaret"]]
    assert any(x["neden"] == "büyük ölçek iki koşuda ayrı örneklenmiş" for x in L) and all(x["bugun"] is None for x in L)
    assert all(not U["gecis"].get("oncu") for x in R["pencereler"] for U in x["urunler"].values())
    assert any("ayrı örneklenmiş" in k for x in R["pencereler"] for U in x["urunler"].values() for k in U["gecis"]["kapsam"])


def test_buyuk_olcek_uyesi_yoksa_oncu_uydurulmaz_YAPAY():
    d, s = oku("kasim")
    d["buyuk"] = {}
    A = a35.analiz(copy.deepcopy(s), satir(d))
    assert not [x for x in A["gelisim"]["revizyon35"]["izleme"] if x["isaret"]] and "öncü takibi yapılamadı" in a35.metin(A)


# --- uzak dönem, bugün, model kaybı, özet ------------------------------------------------------------------

def test_gercek_uzak_sinyal_aday_acmadan_saklanir(gercek):
    A = gercek["aralik"]["A"]
    U = A["gelisim"]["revizyon35"]["uzak"]
    assert [x["start"] for x in U] == ["2027-01-14", "2027-01-21", "2027-01-28"] and all(x["aday"] is False and x["bildirim"] is False for x in U)
    assert U[1]["urunler"]["gefs16"]["gecis"]["dun"] == [5, 31, 1] and U[1]["urunler"]["gefs16"]["gecis"]["bugun"] == [13, 31, 0]
    assert U[2]["eksik_gun"]["gefs16"] == ["2027-01-30", "2027-01-31"] and U[1]["ec46"] and A["aktif_aday"] == 0 and A["olaylar"] == [] and A["bildirim_uretir"] is False
    t = gercek["aralik"]["metin"]
    t = t[t.index("AYNI TARİHLERDE NE"):t.index("DÜNDEN FARK")]
    assert "GEFS'in ölçmediği gün: 30–31 Ocak" in t and "EC46 yalnız örtüşen haftalık bağlam" in t and not re.search(r"%|yüzde|olasılığı \d", t)


def test_bugun_ayri_ve_iki_kosu_saati_korunur(gercek):
    for ad, A in gercek.items():
        L = A["A"]["gelisim"]["revizyon35"]["pencereler"]
        x, = [x for x in L if x["k"] == "bugün"]
        assert x["start"] == x["end"] == CIFT[ad][1] and "\nBugün · " in A["metin"]
        for x in L:
            for U in x["urunler"].values():
                for h in U.values():
                    assert h["neden"] or a35.an(h["kosu"][0]) < a35.an(h["kosu"][1])


def test_kaybolan_ve_gelen_model_yon_degildir_YAPAY():
    d, s = oku("kasim")
    for once, sonra, soz in ((d, "s", "azalma sayılmadı"), ("d", s, "artış sayılmadı")):
        x, y = copy.deepcopy(d), copy.deepcopy(s)
        G = y if sonra == "s" else x
        G["uyeler"].pop("ifs_ens"), G["urunler"].pop("ifs_ens")
        R = a35.analiz(y, satir(x))["gelisim"]["revizyon35"]
        U = [w["urunler"]["ifs_ens"] for w in R["pencereler"] if "ifs_ens" in w["urunler"]]
        assert U and all(h["yon"] is None for u in U for h in u.values()) and any(soz in k for u in U for h in u.values() for k in h["kapsam"])


@pytest.mark.parametrize("ad", CIFT)
def test_ozet_uc_cumle_ve_yalniz_kesin_ana_degisim(gercek, ad):
    A = gercek[ad]["A"]["gelisim"]
    # 7B.4: dünün değişimi özetten çıktı; metin üretilirken `revizyon35`ten okunur
    x = r35.one_cikar(A)
    assert len(A["ozet"]) == 3 and "Dünden" not in " ".join(A["ozet"]) and all(len(s) <= 160 for s in A["ozet"])
    assert x.startswith("Dünden bugüne, aynı tarihlerde (") and "en az bir noktada" in x and x in "\n".join(sentez35.metin(A)) and x not in json.dumps(A, ensure_ascii=False)


def test_ozette_kucuk_ya_da_belirsiz_degisim_one_cikmaz_YAPAY():
    h = lambda p, q: {"dun": p, "bugun": q, "yon": r35.yon(p, q)}
    def dene(p, q):
        A = {"revizyon35": {"pencereler": [{"tur": "aday", "ad": "x", "urunler": {"gefs16": {"gecis": h([1, 31, 0], [1, 31, 0]), "kar": h(p, q)}}}]}}
        return r35.one_cikar(A)
    assert dene([10, 31, 0], [12, 31, 0]) is None and dene([13, 31, 6], [20, 31, 0]) is None and r35.one_cikar({}) is None
    assert dene([4, 31, 0], [13, 31, 0]) == "Dünden bugüne, aynı tarihlerde (x): GEFS en az bir noktada kar eşiği 4/31 → 13/31."


def test_dunku_kayit_rapor_satirini_ve_kararlari_degistirmez():
    for ad in CIFT:
        d, s = oku(ad)
        y, z = a35.analiz(copy.deepcopy(s), satir(d)), a35.analiz(copy.deepcopy(s), a35.analiz(copy.deepcopy(d))["satir"])
        assert "revizyon35" not in y["satir"]
        for A in (y, z):
            A["gelisim"].pop("revizyon35"), A.pop("fark")
        assert y == z


def test_kosusu_bilinmeyen_gunde_yon_soylenmez_YAPAY():
    d, s = oku("aralik")
    x = satir(d)
    x["revizyon35"]["koken"] = {"gefs16": {"gun": {}}}                                         # dünkü günlerin koşusu kayıttan silindi
    A = a35.analiz(copy.deepcopy(s), x)
    F = [f for f in A["fark"]["inceleme"]["fiziksel"] if f["urun"] == "gefs16" and f["konu"] not in ("gecis", "sira")]
    assert F and {f["yon"] for f in F} == {"koşu bilinmiyor"} and all(f["fark"] is None and f["kosular"][0] is None for f in F) and "günün koşusu bilinmiyor, yön söylenmedi" in a35.metin(A)
