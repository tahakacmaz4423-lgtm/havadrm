"""7C.2: 15–35. günlerin sessiz izlemesi. YAPAY işaretli testler elle kurulmuş değer kullanır; ötekiler depodaki gerçek girdilerdir."""
import ast
import json
import socket
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from havadrm import gunluk35
from havadrm.analysis import aile, analiz35 as a, hareket, izlem35 as z, senaryo35, systems, uzak35 as u

O = Path("ornek")
YOL = {"k25": O / "gunluk35_cift/kasim/2026-11-25_0541Z.girdi.json", "k26": O / "gunluk35_cift/kasim/2026-11-26_0541Z.girdi.json",
       "a26": O / "gunluk35_cift/aralik/2026-12-26_0541Z.girdi.json", "a27": O / "gunluk35_cift/aralik/2026-12-27_0541Z.girdi.json",
       "aksam": O / "gunluk35_canli/2026-12-27_1848Z.girdi.json"}
ORNEK = [("kasim_2026-11-26", "k26", "k25"), ("aralik_2026-12-27_sabah", "a27", "a26"), ("aralik_2026-12-27_aksam", "aksam", "a26")]
D = "2027-01-20"                                               # hedef 20–22 Ocak: blok sınırını aşar
S = "2027-01-15"                                               # hedef 15–17 Ocak: 18–24. gün bloğunun içinde
oku = lambda k: json.loads(YOL[k].read_text(encoding="utf-8"))
har = lambda G: G["buyuk"]["gefs16"]["hareket"]
kay = lambda G, k: next(r for r in G["kaynaklar"] if r["ad"] == a.KAYNAK[k])


@pytest.fixture(scope="module")
def R():
    return {g: z.analiz(oku(g), oku(d)) for _, g, d in ORNEK}


# --- hazır adım referans kalır -----------------------------------------------------------------------------

@pytest.mark.parametrize("ad,g,d", [("KASIM_SABAH", "k26", "k25"), ("ARALIK_SABAH", "a27", "a26"), ("ARALIK_AKSAM", "aksam", None)])
def test_hazir_metin_ayni(ad, g, d):
    assert u.metin(u.analiz(oku(g), d and oku(d))) + "\n" == (O / "izlem35/hazir" / f"{ad}.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("k", list(YOL))
def test_gruplar_hazirla_ayni(k):
    G = oku(k)
    X, Y = u.analiz(G), z.analiz(G)
    for d, x in X["pencereler"].items():
        assert {q: Y["pencereler"][d].get(q) for q in x} == x
    assert Y["bloklar"] == X["bloklar"]


# --- girdi zinciri -------------------------------------------------------------------------------------------

def test_zincir_00_utc_isaret_ve_tarih():
    """YAPAY: her güne ayrı sapma verilir; tarih kayarsa, işaret ya da normal yanlışsa düşer. Batı Rusya ve Balkan ham göstergede ters yazılıdır."""
    T, ilk = hareket.tablo()["isaret"], date(2026, 12, 31)
    g = [ilk + timedelta(i) for i in range(5)]
    ham = {k: np.array([[x["nrm"][hareket._doy(d)] for d in g]] * 31, float) for k, x in T.items()}
    for k in u.ALAN:
        ham[k] = ham[k] - np.arange(5) - 1                      # doğal yönde +1, +2, …
    from unittest.mock import patch
    with patch.object(gunluk35.arsiv, "koken", lambda _: {"x": 1}):
        h = gunluk35.buyuk_olcek({"hareket_uye": hareket.uye_sapmalari(ham, datetime(2026, 12, 26, tzinfo=timezone.utc), g)}, date(2026, 12, 27))["gefs16"]["hareket"]
    assert h["kosu"] == "2026-12-26T00:00+00:00" and a.numaralar(h) == list(range(31))
    for i, d in enumerate(g):
        assert all(h["gun"][str(d)][k] == [i + 1] * 31 for k in u.ALAN)


def test_kayma_vadesi_kosudan_ve_uzatma_yok():
    G = oku("aksam")
    x = u.analiz(G)["pencereler"][D]
    assert x["vade"] == [(date.fromisoformat(d) - date(2026, 12, 26)).days for d in x["once"] + x["hedef"]]
    T = hareket.tablo()
    for k in u.ALAN:
        assert u.ek(k, 10) is None and u.ek(k, 33) is None and u.ek(k, 32) == pytest.approx(T["isaret"][k]["kayma"][-1] * T["isaret"][k]["sd"])
        assert u.ek(k, 21.5) == pytest.approx(np.interp(21.5, T["hafta"], T["isaret"][k]["kayma"]) * T["isaret"][k]["sd"])


def test_vade_olcumu():
    M = z.vade_olcumu(oku("aksam"))
    assert M["gefs35"] == {"uye_gun": 775, "iki_sayim_farkli": 2, "rapor_vadesiyle_degisen": 117, "kosu_vadesiyle_degisen": 115, "tablo_disi_uye_gun": 124,
                           "tablo_disi_degisen": 14, "gun_farki": [1]}  # 124: koşudan 9–10, 10–11, 32–33 ve 33–34. günlere bakan dört gün × 31 üye; tablo 11–32
    assert M["gefs16"]["gun_farki"] == [0] and M["gefs16"]["iki_sayim_farkli"] == 0
    X = senaryo35.analiz(oku("aksam"))["gunler"]               # rapor vadesiyle değişen sayı 7C.1'in kendi çıktısıdır
    assert sum(d["urunler"]["gefs35"]["duyarlilik"]["kaymasiz"].get("degisen", 0) for d in X.values() if "neden" not in d["urunler"]["gefs35"]) == 117


# --- diziyi bozan değerler -------------------------------------------------------------------------------------

@pytest.mark.parametrize("k", ["a27", "k26"])
def test_bozanlar_bagimsiz(R, k):
    """Sekiz değer dosyadan doğrudan okunur."""
    g = har(oku(k))["gun"]
    for x in R[k]["pencereler"].values():
        if "neden" in x:
            continue
        Y = [("rusya", t) for t in x["once"]] + [(q, t) for q in ("balkan", "oluk") for t in x["hedef"]]
        kir = {m: [(q, t) for q, t in Y if not g[t][q][m] < 0] for m in range(31)}
        b = x["bozan"]
        assert [(s["alan"], s["gun"], s["uye"]) for s in b["anlar"]] == [(*y, sum(y in L for L in kir.values())) for y in Y]
        assert {(s["uye"], s["alan"], s["gun"]) for s in b["tek_deger"]} == {(m, *L[0]) for m, L in kir.items() if len(L) == 1}
        assert sum(not L for L in kir.values()) == x["ham"]["111"] <= b["sifir_eksi_olsa"]
        assert b["sifir_deger"] == sum(g[t][q][m] == 0 for q, t in Y for m in range(31))


def _yapay():
    """YAPAY: bütün üyelerde bütün sapmalar −1; tek tek değerler sonra bozulur."""
    G = oku("aksam")
    for x in har(G)["gun"].values():
        for k in u.ALAN:
            x[k] = [-1] * 31
    return G


def test_karsi_gruplar_yapay():
    G = _yapay()
    g = har(G)["gun"]
    g["2027-01-13"]["rusya"][0] = 2                             # yalnız Batı Rusya
    g["2027-01-16"]["balkan"][1] = 3                            # yalnız Balkan
    g["2027-01-17"]["oluk"][2] = 0                              # yalnız yükseklik; sıfıra yuvarlanmış
    x = z.analiz(G)["pencereler"][S]
    assert [x["ham"][k] for k in ("111", "011", "101", "110")] == [28, 1, 1, 1]
    assert x["bozan"]["tek_deger"] == [{"uye": 0, "alan": "rusya", "gun": "2027-01-13", "deger": 2}, {"uye": 1, "alan": "balkan", "gun": "2027-01-16", "deger": 3},
                                       {"uye": 2, "alan": "oluk", "gun": "2027-01-17", "deger": 0}]
    assert (x["bozan"]["sifir_deger"], x["bozan"]["sifir_eksi_olsa"]) == (1, 29)


def test_rusya_yalniz_onceki_gunlerde_okunur():
    G = _yapay()
    for t in ("2027-01-15", "2027-01-16", "2027-01-17"):
        har(G)["gun"][t]["rusya"] = [5] * 31
    assert z.analiz(G)["pencereler"][S]["ham"]["111"] == 31


def test_eksik_uye_olumsuz_sayilmaz():
    G = _yapay()
    har(G)["gun"]["2027-01-16"]["balkan"][4] = None
    R = z.analiz(G)
    x = R["pencereler"][S]
    assert x["ham"]["eksik"] == 1 and x["ham"]["111"] == 30 and x["bozan"]["eksik_uye"] == 1
    assert all(s["uye"] == 0 for s in x["bozan"]["anlar"]) and x["bozan"]["tek_deger"] == []
    for t in har(G)["gun"].values():                            # aynı üye başka pencerede de 111 değil: bilinmiyor
        t["oluk"][4] = 9
    b = z.analiz(G)["bloklar"][1]["ham"]
    assert (b["var"], b["yok"], b["bilinmiyor"]) == (30, 0, 1)


# --- pencere ve bloklar ------------------------------------------------------------------------------------------

def test_sinir_asanlar(R):
    r = R["aksam"]
    assert r["sinir_asan"] == ["2027-01-12", "2027-01-13", "2027-01-19", "2027-01-20", "2027-01-26", "2027-01-27"]
    assert Counter(x["blok"] for x in r["pencereler"].values()) == {"15–17": 1, "18–24": 5, "25–31": 5, "32–35": 2, None: 6}
    assert z.metin(r).count("[blok sınırını aşıyor]") == 6


def test_pencereler_tarih_sirasinda(R):
    for r in R.values():
        P = list(r["pencereler"])
        assert P == sorted(P) and P == a.gunler(P[0], P[-1]) and len(P) == 19
        t = z.metin(r)
        assert [t.index(f"Hedef {a._aralik(x['hedef'][0], x['hedef'][-1])},") for x in r["pencereler"].values()] == sorted(t.index(f"Hedef {a._aralik(x['hedef'][0], x['hedef'][-1])},") for x in r["pencereler"].values())


def test_son_hafta_kismi(R):
    r = R["aksam"]
    assert r["eksik_gun"] == ["2027-01-31"] and r["bloklar"][-1]["ham"]["bilinmiyor"] == 28
    assert r["dunden"]["bloklar"][-1]["soz"] is None and "yön yazılmadı" in z.metin(r)
    assert r["pencereler"]["2027-01-28"]["duyarlilik"] is None and r["pencereler"]["2027-01-29"]["neden"] == "gün eksik"


# --- dünle karşılaştırma ------------------------------------------------------------------------------------------

def test_dunden_ayni_tarihler(R):
    F = R["aksam"]["dunden"]
    x = F["pencereler"][D]
    assert x["gruplar"]["111"] == [1, 6] and x["soz"] == "arttı"
    A, B = (har(oku(k))["gun"] for k in ("a26", "aksam"))
    for d, x in F["pencereler"].items():                        # iki koşu ayrı ayrı, doğrudan
        T = [a.kaydir(d, i) for i in range(-2, 3)]
        if x["neden"]:
            assert any(t not in g for t in T for g in (A, B))
            continue
        say = lambda g: sum(all(g[t]["rusya"][m] < 0 for t in T[:2]) and all(g[t][k][m] < 0 for t in T[2:] for k in ("balkan", "oluk")) for m in range(31))
        assert x["gruplar"]["111"] == [say(A), say(B)]


def test_dunden_blok_bugunun_tarihleri(R):
    b = R["aksam"]["dunden"]["bloklar"]
    assert [(x["dun"][0], x["bugun"][0], x["soz"]) for x in b] == [(1, 3, "benzer"), (2, 7, "benzer"), (5, 10, "benzer"), (0, 3, None)]
    assert b[3]["dun"] == [0, 31, 31]                           # dünkü seri 29 Ocak'ta bitiyor: bu blokta tam penceresi yok, 0 "görülmedi" değildir
    assert [x["bugun"][0] for x in b] == [x["ham"]["var"] for x in R["aksam"]["bloklar"]]
    assert "uye" not in json.dumps(R["aksam"]["dunden"])


@pytest.mark.parametrize("bozan,neden", [("esit_kosu", "yeni koşu doğrulanamadı"), ("iki_gun", "doğrulanamadı"), ("ayni_gun", "doğrulanamadı"), ("bozuk", "okunamadı"), ("kaynak", "doğrulanamadı"), ("yok", "verilmedi")])
def test_dun_gecersiz(bozan, neden):
    G, E = oku("aksam"), oku("a26")
    if bozan == "esit_kosu":
        har(E)["kosu"] = kay(E, "gefs35")["baslangic"] = har(G)["kosu"]
    if bozan == "iki_gun":
        E = oku("k25")
    if bozan == "ayni_gun":
        E = oku("a27")
    if bozan == "bozuk":
        E = {"sema": 1}
    if bozan == "kaynak":
        kay(E, "gefs35")["durum"] = "eksik"
    if bozan == "yok":
        E = None
    r = z.analiz(G, E)
    assert not r["dunden"]["var"] and neden in r["dunden"]["neden"] and "bloklar" not in r["dunden"]
    assert r["pencereler"][D]["ham"]["111"] == 6 and "Dünle karşılaştırma yok" in z.metin(r)


def test_dun_eksik_uye_yon_yazmaz():
    G, E = oku("aksam"), oku("a26")
    har(E)["gun"]["2027-01-16"]["balkan"][0] = None
    F = z.analiz(G, E)["dunden"]
    assert F["pencereler"][S]["neden"] and "soz" not in F["pencereler"][S]
    E = oku("a26")
    for t in har(E)["gun"].values():
        t["balkan"][0] = None
    F = z.analiz(G, E)["dunden"]
    assert all(b["soz"] is None for b in F["bloklar"]) and all(p["neden"] for p in F["pencereler"].values())


# --- EC46 -----------------------------------------------------------------------------------------------------------

def test_ec46_isareti_koddan():
    """YAPAY: 2 m sapması −3 °C olan hafta z > 0 yazılır; bu modül onu yeniden −3 °C okur."""
    n = len(systems.week_grid())
    ec = {"weeks": [date(2027, 1, 11)], "data": {p.key: {"temperature_2m_anomaly": [-3.0], "pressure_msl_anomaly": [0.0]} for p in systems.week_grid()} | {"merkez": {"temperature_2m_anomaly": [-1.0]}}}
    w = systems.weekly(ec, date(2026, 12, 27))[0]
    assert n and w["z"]["balkan"] > 0 and w["z"]["rusya"] > 0
    G = oku("aksam")
    G["ec46"] = [w]
    x = z.ec46(G)["haftalar"][0]
    assert x["sapma"] == {"balkan": -3.0, "rusya": -3.0} and x["istanbul_2m"] == -1.0
    assert systems.WEEK_VAR == {"p": "pressure_msl_anomaly", "s": "temperature_2m_anomaly"} and set(x["alan"].values()) == {"2 m sıcaklığı"}


def test_ec46_oy_uretmez(R):
    G = oku("aksam")
    ilk = z.analiz(G)
    for w in G["ec46"]:
        w["z"] = {k: -9 * v for k, v in w["z"].items()}
    son = z.analiz(G)
    assert ilk["ec46"]["oy"] is None and son["ec46"]["haftalar"] != ilk["ec46"]["haftalar"]
    assert {k: v for k, v in ilk.items() if k != "ec46"} == {k: v for k, v in son.items() if k != "ec46"}


@pytest.mark.parametrize("bozan,neden", [("eski", "koşu eski"), ("eksik", "kullanılamıyor"), ("gec", "kullanılamıyor"), ("baslangic", "başlangıcı bilinmiyor"), ("naif", "başlangıcı bilinmiyor"), ("yok", "düşen hafta yok"), ("kayit", "kullanılamıyor")])
def test_ec46_belirsiz_kaynak(bozan, neden):
    G = oku("aksam")
    r = kay(G, "ec46")
    if bozan == "eski":
        r["baslangic"] = "2026-12-15T00:00+00:00"
    if bozan == "eksik":
        r["durum"] = "eksik"
    if bozan == "gec":
        r["yayin"] = "2026-12-28T00:00+00:00"
    if bozan == "baslangic":
        r["baslangic"] = None
    if bozan == "naif":
        r["baslangic"] = "2026-12-26T00:00"
    if bozan == "yok":
        G["ec46"] = []
    if bozan == "kayit":
        G["kaynaklar"].remove(r)
    R = z.analiz(G)
    assert neden in R["ec46"]["neden"] and R["ec46"]["haftalar"] == [] and R["pencereler"][D]["ham"]["111"] == 6
    z.metin(R)


def test_ec46_hafta_kapsami(R):
    G = oku("aksam")
    G["ec46"][2]["end"] = "2027-01-16"
    G["ec46"][3]["z"]["rusya"] = None
    G["ec46"].append({"start": "x"})
    E = z.ec46(G)
    assert [x["neden"] for x in E["haftalar"]] == ["takvim haftası değil", "Balkan ya da Batı Rusya değeri eksik", ""] and E["okunamayan_hafta"] == 1
    assert E["eksik_gun"] == a.gunler("2027-01-11", "2027-01-24")
    kay(G, "ec46")["gecerli"][1] = "2027-01-28"
    assert z.ec46(G)["haftalar"][2]["neden"] == "kaynağın bildirdiği sürenin dışında"
    assert R["k26"]["ec46"]["haftalar"][0]["izlenen_gun"] == 3  # 7–13 Aralık haftasının yalnız 11–13'ü izleniyor


def test_uretimdeki_ec46_tutumu_ayni():
    """Üretim davranışı yalnız denetlendi: işlev değişmedi, hâlâ yalnız kendi haftasını ve ters işaretli z'yi okuyor."""
    o = {"orta": date(2027, 1, 14), "p": {"balkan": 2, "rusya": 1}}
    w = [{"start": "2027-01-11", "end": "2027-01-17", "z": {"balkan": 1.5, "rusya": 1.0}}]
    assert aile.tutum_ec46(o, w, date(2026, 12, 26), date(2026, 12, 27))["oy"] == "destek"
    w[0]["z"] = {"balkan": -1.5, "rusya": -1.0}
    assert aile.tutum_ec46(o, w, date(2026, 12, 26), date(2026, 12, 27))["oy"] == "karşı"


# --- saat dilimi ve bozuk girdi ----------------------------------------------------------------------------------------

def test_saat_dilimi_ayni_an_ayni_sonuc():
    G, H = oku("aksam"), oku("aksam")
    H["kesim"] = "2026-12-27T21:48:09+03:00"
    for r in H["kaynaklar"]:
        if r["ad"] in (a.KAYNAK["gefs35"], a.KAYNAK["ec46"]):
            r["baslangic"] = "2026-12-26T03:00+03:00"
    har(H)["kosu"] = "2026-12-26T03:00+03:00"
    X, Y = z.analiz(G), z.analiz(H)
    assert X["pencereler"] == Y["pencereler"] and X["bloklar"] == Y["bloklar"] and X["telefon"] == Y["telefon"] and X["ec46"]["haftalar"] == Y["ec46"]["haftalar"]
    assert z.metin(X) == z.metin(Y)                              # metin her zaman UTC yazar


def test_istanbul_gece_yarisi():
    """UTC'de aynı gün olsa da İstanbul'da ertesi güne geçen kesim, rapor günüyle uyuşmaz."""
    G = oku("aksam")
    G["kesim"] = "2026-12-27T21:30:00+00:00"
    assert z.analiz(G)["neden"] == "İstanbul günü uyuşmuyor"


@pytest.mark.parametrize("bozan", ["buyuk", "no", "kosu", "gun"])
def test_bozuk_girdi_neden_yazar(bozan):
    G = oku("aksam")
    if bozan == "buyuk":
        G.pop("buyuk")
    else:
        har(G)[bozan] = None
    R = z.analiz(G, oku("a26"))
    assert R["neden"] and len(R["telefon"]) == 2 and "ölçülemedi" not in R["telefon"][0] and "GEFS dizisi kurulamadı" in z.metin(R)
    json.dumps(R, allow_nan=False)


def test_girdi_degismez():
    G, E = oku("aksam"), oku("a26")
    ilk = deepcopy((G, E))
    z.metin(z.analiz(G, E))
    z.vade_olcumu(G)
    assert (G, E) == ilk


# --- metin -----------------------------------------------------------------------------------------------------------------

YASAK = ("%", "yüzde", "sistem geliyor", "ihtimal", "uyarı", "blokaj", "soğuk hava dalgası", "güçleniyor", "destekliyor", "doğruladı", "nedeniyle", "yol açıyor")


@pytest.mark.parametrize("k", list(YOL))
def test_telefon(k):
    L = z.analiz(oku(k))["telefon"]
    assert len(L) == 3 and all(x.endswith(".") and x[:-1].count(". ") == 0 for x in L) and not any(w in " ".join(L).lower() for w in YASAK)
    assert "üyede bu sıra yok" in L[1] and "ölçülemedi" in L[2] and "kar tahmini değildir" in L[2]


def test_telefon_ornegi(R):
    L = R["aksam"]["telefon"]
    assert "31 üyeden 7'si, 14–20 Ocak içinde" in L[0] and L[1].startswith("24 üyede") and "7 yerine 5" in L[1] and L[2].startswith("31 Ocak ölçülemedi")


def test_telefon_blogu_sayiya_bakmaz(R):
    """25–31. gün bloğunda sayı daha yüksek (10); yine baştan belli 18–24. gün anlatılır. Orası eksikse tarih sırasıyla ilk tam blok gelir."""
    r = R["aksam"]
    assert r["bloklar"][2]["ham"]["var"] > r["bloklar"][1]["ham"]["var"] and z.telefon_blogu(r)["ilk"] == "2027-01-14"
    G = _yapay()
    for t in ("2027-01-16",):
        for k in u.ALAN:
            har(G)["gun"][t][k] = [None] * 31
    assert z.telefon_blogu(z.analiz(G))["ilk"] == "2027-01-11"


def test_metin_yasakli_soz_yok(R):
    for r in R.values():
        t = z.metin(r)
        assert not any(w in t.lower() for w in YASAK) and "None" not in t and "nan" not in t.lower().split()
        assert "Üye sayısı olasılık değildir" in t and "Gün ortalaması değildir" in t and "güçlenme kanıtı değildir" in t
    assert "o ayların dışında" in z.metin(R["k26"]) and "o ayların dışında" not in z.metin(R["a27"])
    assert "arşivden sonradan kuruldu" in z.metin(R["k26"]) and "arşivden sonradan kuruldu" not in z.metin(R["aksam"])


@pytest.mark.parametrize("ad,g,d", ORNEK)
def test_ornek_metinler_guncel(ad, g, d):
    assert (O / "izlem35" / f"{ad}.txt").read_text(encoding="utf-8") == z.metin(z.analiz(oku(g), oku(d))) + "\n"


# --- yalıtım ----------------------------------------------------------------------------------------------------------------

def test_hicbir_uretim_dosyasi_baglamaz():
    AD = ("izlem35", "uzak35", "senaryo35", "dallar35")
    for f in Path("havadrm").rglob("*.py"):
        if f.stem in (*AD, "motor7f", "senaryo7f"):            # 7F de kapalı denemedir; onu üretimin çağırmadığı tests/test_7f_motor.py'dedir
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            ad = [x.name for x in n.names] + [getattr(n, "module", "") or ""] if isinstance(n, (ast.Import, ast.ImportFrom)) else []
            assert not any(q in x for x in ad for q in AD), f


def test_agsiz(monkeypatch):
    def yok(*_, **__):
        raise AssertionError("ağ kullanıldı")
    monkeypatch.setattr(socket, "socket", yok)
    monkeypatch.setattr(socket, "create_connection", yok)
    z.metin(z.analiz(oku("aksam"), oku("a26")))


def test_arac(tmp_path):
    c = [sys.executable, "-m", "araclar.izlem35", str(YOL["aksam"])]
    x = subprocess.run([*c, "--dun", str(YOL["a26"]), "--json", "--cikti", str(tmp_path / "r.json")], capture_output=True, text=True, check=True)
    assert x.stdout == "" and json.loads((tmp_path / "r.json").read_text())["dunden"]["var"]
    x = subprocess.run([*c, "--telefon"], capture_output=True, text=True, check=True)
    assert x.stdout.splitlines() == z.analiz(oku("aksam"))["telefon"]
