"""7C.1: atmosferik senaryo özeti. YAPAY işaretli testler elle kurulmuş alanlar kullanır; ötekiler depodaki gerçek girdilerdir."""
import ast
import json
import socket
import subprocess
import sys
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import fmean

import numpy as np
import pytest

from havadrm import gunluk35
from havadrm.analysis import analiz35 as a, dallar35 as m, hareket, senaryo35 as s, systems

O = Path("ornek")
YOL = {"k25": O / "gunluk35_cift/kasim/2026-11-25_0541Z.girdi.json", "k26": O / "gunluk35_cift/kasim/2026-11-26_0541Z.girdi.json",
       "a26": O / "gunluk35_cift/aralik/2026-12-26_0541Z.girdi.json", "a27": O / "gunluk35_cift/aralik/2026-12-27_0541Z.girdi.json",
       "aksam": O / "gunluk35_canli/2026-12-27_1848Z.girdi.json", "eski": O / "gunluk35/kasim/2026-11-26_0541Z.girdi.json"}
J, K = "2027-01-08", "2026-12-02"
oku = lambda k: json.loads(YOL[k].read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def R():
    return {"aksam": s.analiz(oku("aksam"), oku("a26")), "a27": s.analiz(oku("a27"), oku("a26")), "k26": s.analiz(oku("k26"), oku("k25"))}


# --- girdi zinciri (YAPAY alanlar) -----------------------------------------------------------------------

BUGUN = date(2026, 12, 27)
KOSU = datetime(2026, 12, 26, 18, tzinfo=timezone.utc)


def _ham(dt, dz, saatler=(3, 9, 15, 21), n=4):
    """Her noktada normal + üye sapması olan alanlar. dt, dz: üyelerin istenen sapması (°C, m); normal, hesabın kullandığı tablodan ters yönde okunur."""
    C = systems.coefficients()
    S = C["daily"]["index"]
    gun = [BUGUN + timedelta(i) for i in range(4)]
    T = [datetime(d.year, d.month, d.day, h) for d in gun for h in saatler]
    doy = [systems._doy(t.date()) for t in T]
    pts = {}
    for p in systems.grid():
        D = {}
        for f, v in systems.FIELD_VAR.items():
            k, e = {"t": ("balkan", dt), "z": ("oluk", dz), "p": ("poyraz", [0] * n)}[f]
            taban = np.array([-S[k]["clim"][i] for i in doy]) if f != "p" else np.full(len(T), 1015.0)
            D[v] = taban[None, :] + np.array(e, float)[:, None] + (np.array([-3, -1, 1, 3] * 4)[None, :] if len(saatler) == 4 else 0)       # gün içi salınımın ortalaması sıfır
        pts[p.key] = {"times": T, "data": D, "member_ids": list(range(n)), "kosu": ["2026-12-26T18:00+00:00"] * len(T), "kosu_b": ["2026-12-26T18:00+00:00"] * len(T)}
    return pts


def test_zincir_isaret_birim_gun_ortalamasi(monkeypatch):
    """YAPAY: normalden 5 °C soğuk ve 60 m alçak üye −5 ve −60 okunur, grubu serin ve düşüktür. İşaret iki kez ya da hiç çevrilirse bu test düşer."""
    monkeypatch.setattr(gunluk35.arsiv, "koken", lambda _: {"parca": [], "gun": {}})
    U = systems.uye_sapmalari(_ham([-5, -5, 5, 5], [-60, 60, -60, 60]))
    B = gunluk35.buyuk_olcek({"desen_uye": {"gfs05": U}}, BUGUN)["gefs16"]["desen"]
    r = B["2026-12-28"]
    assert r["d"]["balkan"] == [-5, -5, 5, 5] and r["d"]["oluk"] == [-60, 60, -60, 60]
    assert [m.dal([B[g]["d"]["balkan"][u] for g in ("2026-12-27", "2026-12-28")], [B[g]["d"]["oluk"][u] for g in ("2026-12-27", "2026-12-28")]) for u in range(4)] \
        == ["serin_dusuk", "serin_yuksek", "ilik_dusuk", "ilik_yuksek"]


def test_zincir_eksik_saat_gun_yazmaz():
    assert systems.uye_sapmalari(_ham([0] * 4, [0] * 4, (3, 9, 15))) == {}


def test_zincir_00_utc_serisi():
    """YAPAY: 35 günlük seri günün tek anıdır; ham gösterge ters yazılı, normali ayrı tablodan."""
    T = hareket.tablo()["isaret"]
    g = [date(2027, 1, 6), date(2027, 1, 7)]
    ham = {k: np.array([[x["nrm"][hareket._doy(d)] for d in g]] * 31, float) for k, x in T.items()}
    ham["balkan"] += 4                                          # gösterge: soğuk artı
    ham["oluk"] += 50                                           # gösterge: alçak artı
    from unittest.mock import patch
    with patch.object(gunluk35.arsiv, "koken", lambda _: {"x": 1}):
        B = gunluk35.buyuk_olcek({"hareket_uye": hareket.uye_sapmalari(ham, KOSU, g)}, BUGUN)["gefs16"]["hareket"]
    assert B["gun"]["2027-01-06"]["balkan"] == [-4] * 31 and B["gun"]["2027-01-07"]["oluk"] == [-50] * 31


def test_iki_normal_ayni_degil():
    """İki ürünün normali eşdeğer gösterilemez; fark küçüktür ama sıfır değildir."""
    H, D = hareket.tablo()["isaret"], systems.coefficients()["daily"]["index"]
    for k, sinir in (("balkan", .3), ("oluk", 6)):
        f = np.abs(np.array(H[k]["nrm"]) - np.array(D[k]["clim"]))
        assert 0 < f.max() < sinir and H[k]["terim"] == D[k]["terms"]
    assert s.IKLIM["desen"] != s.IKLIM["hareket"] and s.ORNEKLEME["desen"] != s.ORNEKLEME["hareket"]


# --- duyarlılık ------------------------------------------------------------------------------------------

def test_duzeltmeler_dogru_yonde():
    """Sapma + ek: öteki normalle yeniden kurulan sapma, o normalden doğrudan hesaplananla aynı; GEFS'in soğuk kayması çıkınca değer ısınır."""
    g = ["2027-01-06", "2027-01-07"]
    H, D = hareket.tablo()["isaret"], systems.coefficients()["daily"]["index"]
    e = s._ekler("desen", "NCEP", "2026-12-27", g)
    for k in s.ALAN:
        for i, t in enumerate(g):
            n = systems._doy(date.fromisoformat(t))
            deger = 7.0                                         # doğal yönde ham değer
            assert deger + D[k]["clim"][n] + e["oteki_normal"][k][i] == pytest.approx(deger + H[k]["nrm"][n])
            assert e["kaymasiz"][k][i] > 0
    ters = s._ekler("hareket", "NCEP", "2026-12-27", g)["oteki_normal"]
    assert all(x == pytest.approx(-y) for k in s.ALAN for x, y in zip(ters[k], e["oteki_normal"][k]))


def test_kayma_uydurulmaz():
    assert s._ekler("desen", "ECMWF", "2026-12-27", ["2027-01-06", "2027-01-07"])["kaymasiz"] is None
    assert s._ekler("desen", "NCEP", "2026-12-27", ["2026-12-28", "2026-12-29"])["kaymasiz"] is None
    assert s._ekler("hareket", "NCEP", "2026-12-27", ["2027-01-03", "2027-01-04"])["kaymasiz"] is None
    assert s._ekler("hareket", "NCEP", "2026-12-27", ["2027-01-04", "2027-01-05"])["kaymasiz"]


def test_duyarlilik_grubu_degistirmez(R):
    A = m.analiz(oku("aksam"))["gunler"]
    for d, X in R["aksam"]["gunler"].items():
        for k, x in X["urunler"].items():
            assert x.get("gruplar") == A[d][k].get("gruplar")
    x = R["aksam"]["gunler"][J]["urunler"]["gefs16"]["duyarlilik"]
    assert x["kaymasiz"]["gruplar"]["serin_dusuk"] == 14 and x["kaymasiz"]["degisen"] == 5 and x["oteki_normal"]["degisen"] == 1
    assert "neden" in R["aksam"]["gunler"][J]["urunler"]["ifs_ens"]["duyarlilik"]["kaymasiz"]


# --- gruplar ve yerel sonuç --------------------------------------------------------------------------------

@pytest.mark.parametrize("k,d", [("aksam", J), ("aksam", "2027-01-09"), ("k26", K)])
def test_nokta_sayimi_bagimsiz(R, k, d):
    """Üyeler bit bit, işlevler kullanılmadan yeniden sayılır."""
    G = oku(k)
    for u in s.IKILI:
        x, r = R[k]["gunler"][d]["urunler"][u], G["uyeler"][u]["ist"][d]
        ilk = 0 if u == "gefs16" else 1                          # 0–30 ve 1–50
        gec = {q: {ilk + i for i in range(r["n"]) if int(h, 16) >> i & 1} for q, h in r["kar_yer"].items()}
        for g, z in x["noktalar"]["gruplar"].items():
            S = set(x["gruplar"][g]["no"])
            assert z["nokta"] == {q: len(S & v) for q, v in gec.items()}
            assert z["haric"] == {q: len(S & set().union(*(v for p, v in gec.items() if p != q))) for q in gec}
            for h in z["ortak_hucre_haric"]:
                assert h["kalan"] == len(S & set().union(*(v for p, v in gec.items() if p not in h["nokta"])))


def test_ortak_hucre_yalniz_gefs(R):
    X = R["aksam"]["gunler"][J]["urunler"]
    assert [h["nokta"] for h in X["gefs16"]["noktalar"]["gruplar"]["serin_dusuk"]["ortak_hucre_haric"]] == [["merkez", "anadolu"]]
    assert X["ifs_ens"]["noktalar"]["gruplar"]["serin_dusuk"]["ortak_hucre_haric"] == []


def test_tek_noktaya_duyarli_ornek(R):
    """8 Ocak IFS: serin ve düşük gruptaki tek kar üyesi yalnız Şile'den gelir."""
    z = R["aksam"]["gunler"][J]["urunler"]["ifs_ens"]["noktalar"]["gruplar"]["serin_dusuk"]
    assert z["nokta"] == {"merkez": 0, "catalca": 0, "sile": 1, "anadolu": 0} and z["haric"]["sile"] == 0 and z["haric"]["catalca"] == 1


@pytest.mark.parametrize("bozan", ["yok", "saat", "nokta", "celiski", "kosu"])
def test_yerel_kesinti_bilinmiyor_kalir(bozan):
    G = oku("aksam")
    U = G["uyeler"]["ifs_ens"]
    r = U["ist"][J]
    if bozan == "yok":
        U["ist"].pop(J)
        U["ek"] = []
    if bozan == "saat":
        r["saat"] = 18
    if bozan == "nokta":
        r["kar_yer"].pop("sile")
    if bozan == "celiski":
        r["kar_yer"]["sile"] = "0"
    if bozan == "kosu":
        r["kosu"] = "2026-12-26T12:00+00:00"
        U["ek"] = []
    x = s.analiz(G)["gunler"][J]["urunler"]["ifs_ens"]
    assert x["noktalar"]["neden"] and "gruplar" not in x["noktalar"]
    assert [z["n"] for z in x["gruplar"].values()] == [8, 2, 14, 13, 13, 0]       # atmosferik grup yerel kayda bakmaz
    if bozan in ("yok", "kosu"):
        assert not x["karsi"]["olculdu"] and x["karsi"]["grup_disi_kar"] is None and x["karsi"]["grupta_karsiz"] is None
        assert x["gruplar"]["serin_dusuk"]["yerel"]["kar"] == [0, 0, 8]


def test_karsi_ornekler(R):
    X = R["aksam"]["gunler"][J]["urunler"]
    assert X["gefs16"]["karsi"] == {"olculdu": True, "grupta_karsiz": 11, "grup_disi_kar": {"karisik": 2}}
    assert X["gefs35"]["karsi"]["grup_disi_kar"] == {"ilik_yuksek": 1, "karisik": 2}


# --- iki model -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("p,q,y", [([17, 31, 0], [10, 50, 0], -1), ([10, 50, 0], [17, 31, 0], 1), ([23, 31, 0], [31, 50, 0], 0), ([0, 31, 0], [0, 50, 0], 0),
                                   ([31, 31, 0], [50, 50, 0], 0), ([0, 31, 0], [0, 50, 50], 0), ([17, 31, 0], [10, 50, 10], 0), ([0, 1000, 0], [90, 1000, 0], 0), ([0, 1000, 0], [101, 1000, 0], 1)])
def test_fark_yonu(p, q, y):
    assert s.fark_yonu(p, q) == y


def test_ayrisma_sicaklikta(R):
    A = R["aksam"]["gunler"][J]["ayrisma"]
    assert A["ayrilan"] == ["balkan"]
    assert [A["alanlar"]["balkan"]["sayim"][k]["alt"] for k in s.IKILI] == [17, 10]
    G = oku("aksam")                                            # aynı sayı, ham satırlardan
    for k in s.IKILI:
        D = [G["buyuk"][k]["desen"][t]["d"]["balkan"] for t in ("2027-01-06", "2027-01-07")]
        assert sum(x < 0 and y < 0 for x, y in zip(*D)) == A["alanlar"]["balkan"]["sayim"][k]["alt"]


def test_farkli_ornekleme_karsilastirilmaz():
    G = oku("aksam")
    G["buyuk"]["gefs16"].pop("desen")
    X = s.analiz(G)["gunler"][J]
    assert "neden" not in X["urunler"]["gefs35"] and X["aileler"] == ["ECMWF", "NCEP"]
    assert X["ayrisma"]["neden"].startswith("GEFS:") and not X["ikisi"]


def test_eksik_uye_ayrilik_uretmez():
    G = oku("aksam")
    r = G["buyuk"]["ifs_ens"]["desen"]["2027-01-07"]["d"]["balkan"]
    for i in range(25):
        r[i] = None
    X = s.analiz(G)["gunler"][J]
    assert X["urunler"]["ifs_ens"]["gruplar"]["eksik"]["n"] == 25 and X["ayrisma"]["alanlar"]["balkan"]["sayim"]["ifs_ens"]["eksik"] == 25
    assert "alt" not in X["ayrisma"]["alanlar"]["balkan"]["ayrilan_yon"]


# --- bozuk girdi -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("bozan", ["yinelenen", "kosu_gecisi", "kisa", "metin", "sonsuz", "gun_yok", "kaynak_yok"])
def test_bozuk_urun_otekini_bozmaz(bozan):
    G = oku("aksam")
    D = G["buyuk"]["gefs16"]["desen"]
    r = D["2027-01-07"]
    if bozan == "yinelenen":
        r["no"] = "0-29,29"
    if bozan == "kosu_gecisi":
        r["kosu"] = "2026-12-27T06:00+00:00"
    if bozan == "kisa":
        r["d"]["balkan"].pop()
    if bozan == "metin":
        r["d"]["balkan"] = "abc"
    if bozan == "sonsuz":
        r["d"]["balkan"] = [float("inf")] * 31
    if bozan == "gun_yok":
        D.pop("2027-01-07")
    if bozan == "kaynak_yok":
        G["kaynaklar"] = [k for k in G["kaynaklar"] if k["ad"] != a.KAYNAK["gefs16"]]
    X = s.analiz(G)["gunler"][J]
    x = X["urunler"]["gefs16"]
    assert "neden" in x or x["gruplar"]["eksik"]["n"] == 31
    assert "neden" not in X["urunler"]["ifs_ens"] and X["ayrisma"].get("ayrilan", []) == []
    json.dumps(X, allow_nan=False)


def test_sira_onemsiz(R):
    G = oku("aksam")
    for d, r in G["buyuk"]["ifs_ens"]["desen"].items():
        if d == "2027-01-07":
            r["no"] = ",".join(str(x) for x in range(50, 0, -1))
            for v in r["d"].values():
                v.reverse()
    assert s.analiz(G)["gunler"][J] == R["aksam"]["gunler"][J]


def test_yanlis_isaret_gorunur():
    """Sapma ters işaretle gelirse gruplar yer değiştirir; sayım sessizce aynı kalmaz."""
    G = oku("aksam")
    for r in G["buyuk"]["ifs_ens"]["desen"].values():
        r["d"]["balkan"] = [-x for x in r["d"]["balkan"]]
    z = s.analiz(G)["gunler"][J]["urunler"]["ifs_ens"]["gruplar"]
    assert [z[k]["n"] for k in m.DALLAR[:4]] == [14, 13, 8, 2]


def test_girdi_degismez():
    G, D = oku("aksam"), oku("a26")
    ilk = deepcopy((G, D))
    s.analiz(G, D)
    assert (G, D) == ilk


# --- bloklar ve dönemler -----------------------------------------------------------------------------------

def test_bloklar_35_gunu_bir_kez_kapsar(R):
    for r in R.values():
        G = [d for b in r["bloklar"] for d in a.gunler(b["ilk"], b["son"])]
        assert G == list(r["gunler"]) and len(G) == 35
        assert [b["k"] for b in r["bloklar"]] == [*map(str, range(1, 11)), "11–17", "18–24", "25–31", "32–35"]
        for b in r["bloklar"]:
            for k in m.KAYNAK:
                ek = [d for g in b["kapsam"]["eksik"][k].values() for d in g]
                assert sorted(b["kapsam"]["olculen"][k] + ek) == a.gunler(b["ilk"], b["son"])


def test_son_gun_uydurulmaz(R):
    b = R["aksam"]["bloklar"][-1]["kapsam"]
    assert b["olculmeyen"] == ["2027-01-31"] and b["olculen"]["gefs35"] == ["2027-01-28", "2027-01-29", "2027-01-30"] and not b["iki_aile"]


def test_uzak_tek_aile_sessiz(R):
    t = s.metin(R["aksam"])
    uzak = t[t.index("18–24. gün"):t.index("DÜNDEN FARK")]
    assert "yalnız bir aile ölçülebildi" in uzak and not any(w in uzak for w in ("Serin", "Ilık", "Kar eşiği", "Ayrılıyorlar"))
    F = R["aksam"]["dunden"]["gunler"]["2027-01-20"]
    assert all(r["neden"] for r in F.values()) and "tek aile" in F["gefs35"]["neden"]


def test_aday_ve_inceleme_ayri(R):
    Z = R["k26"]["donemler"]
    assert [(x["id"], x["ilk"], x["son"]) for x in Z["aday"]][:3] == [(4, "2026-11-30", "2026-12-06"), (1, "2026-12-02", "2026-12-08"), (2, "2026-12-08", "2026-12-14")]
    assert (Z["inceleme"]["ilk"], Z["inceleme"]["son"]) == ("2026-12-02", "2026-12-04")
    Z = R["aksam"]["donemler"]
    assert Z["aday"] == [] and Z["kapanan_kayit"] == 2
    t = s.metin(R["aksam"])
    assert "Takipte açık aday yok. Kapanmış kayıt 2" in t and "\nAday " not in t


def test_bozuk_takip_kaydi():
    G = oku("k26")
    G["takip"]["olay"][0].pop("orta")
    Z = s.analiz(G)["donemler"]
    assert Z["okunamayan_kayit"] == 1 and 1 not in [x["id"] for x in Z["aday"]]


# --- dünden fark -----------------------------------------------------------------------------------------

def test_dunden_grup_duzeyinde(R):
    F = R["a27"]["dunden"]
    r = F["gunler"][J]["gefs16"]
    assert F["var"] and r["kosu"] == ["2026-12-25T18:00+00:00", "2026-12-26T18:00+00:00"]
    assert r["gruplar"]["serin_dusuk"] == {"dun": [3, 31, 0], "bugun": [11, 31, 0], "soz": "arttı"}
    assert set(r) == {"neden", "kosu", "gruplar"}                # üye numarası taşınmaz
    assert F["yeniden_kurulan"] == [True, True] and R["aksam"]["dunden"]["yeniden_kurulan"] == [True, False]


def test_dunden_eksik_kapsam_azalma_degil():
    G, D = oku("a27"), oku("a26")
    G["buyuk"]["ifs_ens"]["desen"].pop("2027-01-07")
    F = s.analiz(G, D)["dunden"]["gunler"][J]
    assert F["ifs_ens"]["neden"] == "bugün: iki öncü gün tam değil" and "gruplar" not in F["ifs_ens"]
    assert "tek aile" in F["gefs16"]["neden"]
    G = oku("a27")
    G["buyuk"]["ifs_ens"]["desen"]["2027-01-07"]["d"]["balkan"] = [None] * 50
    assert {q["soz"] for q in s.analiz(G, D)["dunden"]["gunler"][J]["ifs_ens"]["gruplar"].values()} == {"yönü belirsiz"}


@pytest.mark.parametrize("p,q,soz", [([3, 31, 0], [11, 31, 0], "arttı"), ([7, 50, 0], [2, 50, 0], "benzer"), ([5, 50, 0], [5, 50, 0], "aynı"), ([20, 50, 0], [2, 50, 30], "yönü belirsiz")])
def test_soz(p, q, soz):
    assert s._soz(p, q) == soz


@pytest.mark.parametrize("dun,neden", [(None, "dünün girdisi verilmedi"), ("a27", "verilen girdi bir önceki günün değil"), ("k25", "verilen girdi bir önceki günün değil")])
def test_dun_dogru_gun_olmali(dun, neden):
    F = s.analiz(oku("aksam"), dun and oku(dun))["dunden"]
    assert not F["var"] and F["neden"] == neden and "gunler" not in F


def test_ayni_kosu_karsilastirilmaz():
    G, D = oku("a27"), oku("a26")
    for r in D["buyuk"]["ifs_ens"]["desen"].values():
        r["kosu"] = "2026-12-26T12:00+00:00"
    for r in D["kaynaklar"]:
        if r["ad"] == a.KAYNAK["ifs_ens"]:
            r["baslangic"], D["kesim"] = "2026-12-26T12:00+00:00", "2026-12-26T23:00:00+00:00"
            r["yayin"] = "2026-12-26T21:00+00:00"
    F = s.analiz(G, D)["dunden"]["gunler"][J]["ifs_ens"]
    assert F["neden"] == "aynı veya daha eski koşu"


# --- metin -----------------------------------------------------------------------------------------------

YASAK = ("%", "olasılık ", "ihtimal", "yüzde", "uyarı", "blokaj", "soğuk hava taşı", "yol açıyor", "nedeniyle", "doğrulandı")


@pytest.mark.parametrize("k", list(YOL))
def test_telefon_en_cok_uc_cumle(k):
    L = s.analiz(oku(k))["telefon"]
    assert 1 <= len(L) <= 3 and all(x.endswith(".") and x[:-1].count(". ") == 0 for x in L)
    assert not any(w in " ".join(L).lower() for w in YASAK)


def test_telefon_ornekleri(R):
    L = R["aksam"]["telefon"]
    assert L[0].startswith("8 Ocak için GEFS ve IFS Balkan sıcaklığı konusunda ayrılıyor") and "31 üyeden 17'si" in L[0] and "50 üyeden 10'u" in L[0]
    assert "6–7 Ocak" in L[1] and "8–10 Ocak inceleme aralığından" in L[2]
    assert "500 hPa" in R["k26"]["telefon"][0] and "kayması çıkarılınca ayrılık sınırın altına iniyor" in R["k26"]["telefon"][2]
    assert "kayma" not in " ".join(L)
    r = R["k26"]["gunler"][K]["ayrisma"]["alanlar"]["oluk"]
    assert (r["ayrilan_yon"], r["kaymasiz_ayrilan_yon"]) == (["alt"], []) and [r["sayim"]["gefs16"]["alt"], r["gefs_kaymasiz"]["alt"]] == [30, 28]


def test_kayitli_donem_yoksa_tarih_secilmez():
    G = oku("aksam")
    G["pencere"] = None
    L = s.analiz(G)["telefon"]
    assert L == ["Kayıtlı aday dönem ya da inceleme aralığı yok; anlatılacak bir tarih seçilmedi."]


def test_aday_varsa_inceleme_yoksa():
    G = oku("k26")
    G["pencere"] = None
    assert "takipteki aday dönemden" in s.analiz(G)["telefon"][2]


def test_telefon_gunu_sonuca_bakmaz():
    """Seçilen tarih kar, grup ya da ayrılık sayısına göre değişmez."""
    G = oku("aksam")
    for d, r in G["uyeler"]["gefs16"]["ist"].items():
        for q in r["kar_yer"]:
            r["kar_yer"][q] = "0"
        r["kar"] = "0"
    for r in G["buyuk"]["gefs16"]["desen"].values():
        r["d"]["balkan"] = [5.0] * 31
    R2 = s.analiz(G)
    assert s.telefon_gunu(R2)[0] == J


def test_metin_yasakli_soz_yok(R):
    for r in R.values():
        t = s.metin(r)
        assert "%" not in t and "blokaj" not in t.lower() and "NaN" not in t and "None" not in t
        assert "Hava gözlemiyle karşılaştırma yapılmadı" in t
    assert "arşivden sonradan kuruldu" in s.metin(R["a27"]) and "arşivden sonradan kuruldu" not in s.metin(R["aksam"])


# --- yalıtım ----------------------------------------------------------------------------------------------

def test_hicbir_uretim_dosyasi_baglamaz():
    """Araç yalnız elle çağrılır: paketin geri kalanı iki modülü de içe aktarmaz. izlem35 ile 7F de deneme aracıdır; onları üretimin çağırmadığı tests/test_izlem35.py ve tests/test_7f_motor.py'dedir."""
    for f in Path("havadrm").rglob("*.py"):
        if f.name in ("senaryo35.py", "dallar35.py", "izlem35.py", "motor7f.py", "senaryo7f.py"):
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            ad = [x.name for x in n.names] + [getattr(n, "module", "") or ""] if isinstance(n, (ast.Import, ast.ImportFrom)) else []
            assert not any("senaryo35" in x or "dallar35" in x for x in ad), f


def test_agsiz(monkeypatch):
    def yok(*_, **__):
        raise AssertionError("ağ kullanıldı")
    monkeypatch.setattr(socket, "socket", yok)
    monkeypatch.setattr(socket, "create_connection", yok)
    s.metin(s.analiz(oku("aksam"), oku("a26")))


def test_arac(tmp_path):
    x = subprocess.run([sys.executable, "-m", "araclar.senaryo35", str(YOL["aksam"]), "--dun", str(YOL["a26"]), "--json", "--cikti", str(tmp_path / "r.json")], capture_output=True, text=True, check=True)
    assert x.stdout == "" and json.loads((tmp_path / "r.json").read_text())["dunden"]["var"]
    x = subprocess.run([sys.executable, "-m", "araclar.senaryo35", str(YOL["aksam"]), "--telefon"], capture_output=True, text=True, check=True)
    assert x.stdout.splitlines() == s.analiz(oku("aksam"))["telefon"]


@pytest.mark.parametrize("ad,g,d", [("kasim_2026-11-26", "k26", "k25"), ("aralik_2026-12-27_sabah", "a27", "a26"), ("aralik_2026-12-27_aksam", "aksam", "a26")])
def test_ornek_metinler_guncel(ad, g, d):
    assert (O / "senaryo35" / f"{ad}.txt").read_text(encoding="utf-8") == s.metin(s.analiz(oku(g), oku(d))) + "\n"
