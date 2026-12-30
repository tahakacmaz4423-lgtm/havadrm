"""7F analiz motoru: yapay üye alanlarıyla. Ağ yok; her denetim bir kuralı sınar."""
import copy
import json
import socket
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import akis, alan7f as al, analiz35 as a, duzen7f as dz, hafiza7f as hf, motor7f, senaryo7f as sn, sentez35

KOK = Path(__file__).resolve().parents[1]
UYE = {"gefs": 31, "ifs": 50}
UFUK = {"gefs": 35, "ifs": 15}


def kayit(bugun="2026-12-01", olay=(), aile=("gefs", "ifs"), tohum=1, sirt=0.0, kapsam=None):
    """Sakin gürültü + istenen olaylar. olay: [(ilk, son, {aile: üye oranı}, boylam)]: o günlerde o üyelerde (boylam) çevresinde 850 hPa soğuğu, kuzeyden akış."""
    r = np.random.default_rng(tohum)
    K, urun = {}, {}
    LA, LO = np.meshgrid(al.LA, al.LO, indexing="ij")
    for ad in aile:
        n = UYE[ad]
        G = a.gunler(a.kaydir(bugun, -1), a.kaydir(bugun, (kapsam or UFUK)[ad] - 1))
        b = min(len(G), al.BOLGE_GUN)
        taban = r.normal(0, 1, (n, len(G), 1, 1))
        t = (taban[:, :b] + r.normal(0, .4, (n, b, len(al.LA), len(al.LO)))).astype(float)
        z = r.normal(0, 25, (n, b, 1, 1)) + r.normal(0, 8, t.shape)
        p = r.normal(0, 2, (n, b, 1, 1)) + r.normal(0, .5, t.shape)
        isa = np.stack([r.normal(0, .25 * (dz.sd(k) or 60), (n, len(G))) for k in al.ISARET], -1)
        iz = np.broadcast_to(np.array([[41., 24.], [41., 19.]]), (n, len(G), 2, 2)).copy()
        tm = np.zeros((n, len(G), 3))
        for ilk, son, pay, lon in olay:
            u = np.arange(round(pay.get(ad, 0) * n))
            for g in a.gunler(ilk, son):
                if g not in G:
                    continue
                i = G.index(g)
                if i < b:
                    t[u, i] -= 11 * np.exp(-((LA - 43) / 9) ** 2 - ((LO - lon) / 9) ** 2)
                    z[u, i] -= 60 * np.exp(-((LA - 42) / 9) ** 2 - ((LO - lon) / 12) ** 2)
                isa[u, i, al.ISARET.index("balkan")] = -1.6 * sn.SD_T
                iz[u, i] = [[44., 31.], [47., 33.]] if lon >= 28 else [[42., 24.], [44., 20.]]
        isa[:, :, al.ISARET.index("sirt")] += sirt
        K |= {f"{ad}_t": np.rint(10 * t).astype("int16"), f"{ad}_z": np.rint(z).astype("int16"), f"{ad}_p": np.rint(10 * p).astype("int16"), f"{ad}_isaret": isa.astype("float32"), f"{ad}_tm": tm, f"{ad}_iz": iz,
              f"{ad}_merkez": np.full((n, len(G), 3, 3), np.nan), f"{ad}_siklon": np.full((n, len(G), 2, 4), np.nan), f"{ad}_eksen": np.tile([20., 50., -10., 50.], (n, len(G), 1)),
              f"{ad}_jet": np.tile([40., 30.], (n, len(G), 1)), f"{ad}_u60": np.full((n, len(G)), 25.), f"{ad}_gecerli": np.ones((n, len(G)), bool)}
        urun[ad] = {"kosu": f"{a.kaydir(bugun, -1)}T00:00+00:00", "yayin": f"{bugun}T03:00+00:00", "uye": list(range(n)), "gun": G, "strato_hpa": 50 if ad == "gefs" else 10, "ortalama": []}
    return K | {"bilgi": {"sema": al.SEMA, "gun": bugun, "kesim": f"{bugun}T05:41+00:00", "urun": urun}}


SOGUK = [("2026-12-07", "2026-12-10", {"gefs": .7, "ifs": .7}, 28)]


def yur(gunler, **k):
    """Ardışık sabahlar → [(rapor, hafıza)]; gunler: {gün: kayit() argümanları}."""
    H, out = None, []
    for i, (g, x) in enumerate(gunler.items()):
        A, H = motor7f.analiz(None, kayit(g, tohum=i + 1, **(k | x)), H)
        out.append((A, json.loads(json.dumps(H, default=float))))
        H = out[-1][1]
    return out


hal = lambda A: {x["id"]: x["hal"] for x in A["degisim"]}


# --- sistem ve senaryo -------------------------------------------------------------------------------

def test_sistem_yoksa_senaryo_uretilmez():
    A, H = motor7f.analiz(None, kayit())
    assert A["sistemler"] == [] and H["sistem"] == [] and len(A["ozet"]) == 3
    m = motor7f.metin(A)
    assert "zorla senaryo üretilmedi" in m and "Ana senaryo:" not in m


def test_sistem_ve_yol():
    A, _ = motor7f.analiz(None, kayit(olay=SOGUK))
    (s,) = A["sistemler"]
    assert a.ortak(s["ilk"], s["son"], "2026-12-07", "2026-12-10") == 4 and {r["hal"] for r in s["aileler"].values()} == {"gösteriyor"}
    assert s["donem"][0]["senaryo"][0]["tur"] == "karadeniz"
    m = motor7f.metin(A)
    for x in ("Başlangıç:", "Gelişim", "Olası güzergâh", "Olası etki", "Destekleyen:", "Karşı çıkan:", "Gerçekleşmesini engelleyecek koşul:"):
        assert x in m, x


def test_balkan_yolu_ayrilir():
    A, _ = motor7f.analiz(None, kayit(olay=[("2026-12-07", "2026-12-10", {"gefs": .7, "ifs": .7}, 24)]))
    assert A["sistemler"][0]["donem"][0]["senaryo"][0]["tur"] == "balkan"


def test_tek_aile_iki_oy_sayilmaz():
    A, _ = motor7f.analiz(None, kayit(olay=[("2026-12-07", "2026-12-10", {"ifs": .7}, 28)]))
    s = A["sistemler"][0]
    assert (s["aileler"]["ifs"]["hal"], s["aileler"]["gefs"]["hal"]) == ("gösteriyor", "göstermiyor") and "sessiz izlenir" in motor7f.metin(A)


def test_uzak_donemden_senaryo_kurulmaz():
    A, _ = motor7f.analiz(None, kayit(olay=[("2026-12-21", "2026-12-25", {"gefs": .8}, 28)]))
    (s,) = A["sistemler"]
    assert s["donem"] == [] and s["aileler"]["ifs"]["hal"] == "ölçemiyor"
    assert "yalnız olası bir değişim penceresidir" in motor7f.metin(A)


def test_uye_payi_aile_aile_kalir():
    A, _ = motor7f.analiz(None, kayit(olay=SOGUK))
    for x in A["sistemler"][0]["donem"][0]["senaryo"]:
        assert all(v[1] == UYE[ad] for ad, v in x["uye"].items())
    assert "/81" not in motor7f.metin(A)


# --- hafıza ------------------------------------------------------------------------------------------

def test_kimlik_ve_ilk_gorulme_surer():
    R = yur({"2026-12-01": {}, "2026-12-02": {}, "2026-12-03": {}}, olay=SOGUK)
    assert [hal(A) for A, _ in R] == [{1: "yeni"}, {1: "görüldü"}, {1: "görüldü"}]
    o = R[-1][1]["sistem"][0]
    assert o["gorulme"] == "2026-12-01" and o["onde"] == (a.g(o["ilk_tarih"][0]) - a.g("2026-12-01")).days and len(o["iz"]) == 3


def test_eksik_aile_zayiflama_sayilmaz():
    R = yur({"2026-12-01": {}, "2026-12-02": {"aile": ("ifs",), "olay": []}, "2026-12-03": {}}, olay=SOGUK)
    assert hal(R[1][0]) == {1: "ölçülemedi"} and R[1][1]["sistem"][0]["kacan"] == 0
    assert hal(R[2][0]) == {1: "görüldü"} and "zayıflama sayılmadı" in motor7f.metin(R[1][0])


def test_kapsanmayan_gun_zayiflama_sayilmaz():
    R = yur({"2026-12-01": {}, "2026-12-02": {"olay": [], "kapsam": {"gefs": 5, "ifs": 5}}}, olay=SOGUK)
    assert hal(R[1][0]) == {1: "ölçülemedi"}


def test_iki_sabah_gorulmezse_kapanir_ayni_kimlikle_doner():
    R = yur({"2026-12-01": {"olay": SOGUK}, "2026-12-02": {}, "2026-12-03": {}, "2026-12-04": {"olay": SOGUK}})
    assert [hal(A) for A, _ in R] == [{1: "yeni"}, {1: "görülmedi"}, {1: "kapandı"}, {1: "yeniden ortaya çıktı"}]
    assert R[-1][1]["sistem"][0]["gorulme"] == "2026-12-01"


def test_baska_tarihteki_olaya_sureklilik_yazilmaz():
    R = yur({"2026-12-01": {"olay": SOGUK}, "2026-12-02": {"olay": [("2026-12-13", "2026-12-16", {"gefs": .7, "ifs": .7}, 28)]}})
    assert hal(R[1][0]) == {1: "görülmedi", 2: "yeni"}


def test_deseni_benzemeyen_olay_eslesmez():
    K0, K1 = kayit(olay=SOGUK), kayit("2026-12-02", olay=SOGUK, tohum=2)
    for ad in al.AILE:                                         # aynı tarih, ters desen: soğuk Balkan işareti korunur, alan tersine döner
        for f in "zt":
            K1[f"{ad}_{f}"] = -K1[f"{ad}_{f}"]
    _, H = motor7f.analiz(None, K0)
    A, _ = motor7f.analiz(None, K1, H)
    assert "görüldü" not in hal(A).values() and 2 in hal(A)


def test_ayrilma_ve_birlesme_yazilir():
    U = [("2026-12-05", "2026-12-14", {"gefs": .7, "ifs": .7}, 28)]
    P = [("2026-12-05", "2026-12-08", {"gefs": .7, "ifs": .7}, 28), ("2026-12-11", "2026-12-14", {"gefs": .7, "ifs": .7}, 28)]
    R = yur({"2026-12-01": {"olay": U}, "2026-12-02": {"olay": P}, "2026-12-03": {"olay": U}})
    assert sorted(hal(R[1][0]).values()) == ["görüldü", "yeni"]
    y = next(x for x in R[1][0]["degisim"] if x["hal"] == "yeni")
    assert y["ayrilan"] == {"id": 1, "gorulme": "2026-12-01"}
    assert sorted(hal(R[2][0]).values()) == ["birleşti", "görüldü"] and all(o["kacan"] == 0 for o in R[2][1]["sistem"])


def test_tek_gunu_kalan_donem_zayiflamis_sayilmaz():
    R = yur({"2026-12-09": {"olay": SOGUK}, "2026-12-10": {"olay": SOGUK}, "2026-12-11": {}})
    assert hal(R[1][0]) == {1: "son günü"} and hal(R[2][0]) == {1: "geçti"}


def test_ayni_gun_ikinci_kez_islenmez():
    K = kayit(olay=SOGUK)
    A, H = motor7f.analiz(None, K)
    B, H2 = motor7f.analiz(None, K, H)
    assert H2 == H and B["sistemler"][0]["id"] == 1 and len(H2["sistem"][0]["iz"]) == 1


def test_girdiler_degismez_ve_sonuc_ayni():
    K = kayit("2026-12-02", olay=SOGUK, tohum=2)
    _, H = motor7f.analiz(None, kayit(olay=SOGUK))
    H0, K0 = copy.deepcopy(H), copy.deepcopy(K)
    m = [motor7f.metin(motor7f.analiz(None, K, H)[0]) for _ in range(2)]
    assert m[0] == m[1] and H == H0 and all(np.array_equal(K[k], K0[k], equal_nan=True) for k in K if k != "bilgi")


# --- düzen ve sınırlar -------------------------------------------------------------------------------

def test_atlayan_eksen_hareket_sayilmaz():
    L = [("2026-12-01", 10), ("2026-12-02", 14), ("2026-12-03", 58), ("2026-12-05", 60)]
    assert [len(x) for x in dz.parcala(L)] == [2, 1, 1]
    assert motor7f._parca(L[:3], lambda x: f"{x}").count("sonra") == 1


def test_jet_iki_kolu_ortalanmaz():
    K = kayit()
    K["gefs_jet"][::2, :, 0], K["gefs_jet"][1::2, :, 0] = 35, 60
    r = dz.jet(K, "gefs", dz.gunleri(K, "gefs", (4, 10)))
    assert r["guney"] + r["kuzey"] == 1 and min(r["guney"], r["kuzey"]) > .4


def test_merkez_uyelerin_yarisinda_yoksa_yer_yazilmaz():
    K = kayit()
    K["gefs_merkez"][:10, :, 0] = [62, -20, 970]
    r = dz.merkezler(K, "gefs", dz.gunleri(K, "gefs", (4, 10)))["İzlanda alçağı"]
    assert r["yer"] is None and 0 < r["pay"] < .5


def test_eksik_uye_gun_gostermeyen_sayilmaz():
    K = kayit(olay=SOGUK)
    i = K["bilgi"]["urun"]["gefs"]["gun"].index("2026-12-08")
    K["gefs_isaret"][25:, i - 2:i + 3] = np.nan                # günlük ortalama penceresinin tamamı eksik
    k, n = sn.paylar(K)["gefs"]["2026-12-08"]["balkan"][:2]
    assert k == 22 and n == 25


def test_cogu_uyesi_eksik_gun_olculmemis_sayilir():
    K = kayit(olay=SOGUK)
    i = K["bilgi"]["urun"]["gefs"]["gun"].index("2026-12-08")
    K["gefs_isaret"][10:, i - 2:i + 3] = np.nan
    P = sn.paylar(K)
    assert "2026-12-08" not in P["gefs"] and "2026-12-08" in P["ifs"]


def test_kapsanmayan_gun_ve_yok_olan_kaynak_yazilir():
    A, _ = motor7f.analiz(None, kayit())
    m = motor7f.metin(A)
    assert "Hiçbir kaynağın kapsamadığı günler: 5 Ocak" in m and "rapor girdisi yok" in m and "Bu girdide AO, NAO, MJO, ENSO ve QBO yok" in m


def test_her_veri_satirinin_kanidi_defterde():
    A, _ = motor7f.analiz(None, kayit(olay=SOGUK))
    D = {r["id"] for r in A["kanitlar"]}
    S = [r for b in A["bolumler"] for r in b["satirlar"]]
    assert all(set(r["k"]) <= D for r in S) and {r["tur"] for r in S} == {"veri", "çıkarım", "sınır", "başlık"}
    assert all(r["k"] for r in S if r["tur"] == "çıkarım" and not r["s"].startswith(("Bu güçlenme", "Bu zayıflama")))


def test_bolum_sirasi_ve_olasilik_dili():
    A, _ = motor7f.analiz(None, kayit(olay=SOGUK))
    assert [b["ad"] for b in A["bolumler"]] == ["ATMOSFERİN GENEL DURUMU", "İZLENEN SİSTEMLER VE TARİHLERİ", "ANA VE ALTERNATİF SENARYOLAR", "VADEYE GÖRE GÖRÜNÜM", "MODELLERİN ANLAŞMAZLIK NEDENLERİ", "DÜNDEN DEĞİŞENLER",
                                                "TÜRKİYE VE İSTANBUL'A OLASI ETKİLER", "BİR SONRAKİ ANALİZDE İZLENECEKLER", "BELİRSİZLİK VE VERİ EKSİKLERİ"]
    m = motor7f.metin(A, kanit=False).lower()
    assert "ihtimali" not in m and "olasılıkla" not in m and "bekleniyor" not in m


def test_uyusmayan_girdi_birlestirilmez():
    K = kayit()
    for G in ({"bugun": "2026-12-02", "kesim": "2026-12-02T05:41+00:00"}, {"bugun": "2026-12-01", "kesim": "2026-12-01T04:00+00:00"}):
        with pytest.raises(ValueError):
            motor7f._uygun(G, K)


# --- alan kaydı --------------------------------------------------------------------------------------

def test_merkezler_akis_ile_ayni():
    """Hızlı merkez arama, üretimdeki `akis.merkezler`in tuttuğu her merkezi aynı yer ve adla bulur (o liste yakınları ve yinelenen adları sonradan ayıklar)."""
    r = np.random.default_rng(3)
    LA, LO = np.meshgrid(np.radians(akis.LATS), np.radians(akis.LONS), indexing="ij")
    p = 1013 + sum(r.normal(0, 14) * np.exp(-((LA - r.uniform(.4, 1.2)) / .12) ** 2 - (np.angle(np.exp(1j * (LO - r.uniform(0, 6.28)))) / .2) ** 2) for _ in range(30))
    dag = np.zeros(p.shape, bool)
    Y = akis.merkezler(p, dag)
    assert len(Y) >= 6
    for tur in "YA":
        X = {(la, lo, ad) for la, lo, _, ad, _ in al.merkez_bul(p, dag, tur)}
        assert {(m[0], m[1], m[4]) for m in Y if m[3] == tur} <= X


# --- kapalılık ---------------------------------------------------------------------------------------

def test_ag_yok(monkeypatch):
    def yasak(*_, **__):
        raise AssertionError("ağ kullanıldı")
    monkeypatch.setattr(socket, "socket", yasak)
    motor7f.analiz(None, kayit(olay=SOGUK))


# üretimin 7F'i yüklemediği, bütün 7x modülleriyle birlikte tests/test_7g_motor.py'de sınanır


# --- 7C'den kalan iki işlev (`sentez35`) ---------------------------------------------------------------

@pytest.mark.parametrize("p,q,y", [([17, 31, 0], [10, 50, 0], -1), ([10, 50, 0], [17, 31, 0], 1), ([23, 31, 0], [31, 50, 0], 0), ([0, 31, 0], [0, 50, 0], 0),
                                   ([31, 31, 0], [50, 50, 0], 0), ([0, 31, 0], [0, 50, 50], 0), ([17, 31, 0], [10, 50, 10], 0), ([0, 1000, 0], [90, 1000, 0], 0), ([0, 1000, 0], [101, 1000, 0], 1)])
def test_fark_yonu(p, q, y):
    assert sentez35.fark_yonu(p, q) == y


@pytest.mark.parametrize("bozan", ["", "kosu", "no", "gecerli", "saat", "celiski"])
def test_yerel_sonuc_dogrulanamazsa_bos_kalir(bozan):
    """Gerçek satır: sayım ham bitlerle aynı; koşusu, üye numarası ya da geçerliliği doğrulanamayan satır sayı vermez, eksik saatte "göstermeyen" sayılmaz."""
    G = json.loads((KOK / "ornek/gunluk35_buyuk/2026-12-27_1240Z.girdi.json").read_text(encoding="utf-8"))
    U = G["uyeler"]["ifs_ens"]
    U["ek"] = []
    r = U["ist"]["2027-01-08"]
    kosu = r["kosu"]
    if bozan == "celiski":
        r["kar_yer"]["merkez"], r["kar"] = "1", "0"
    elif bozan:
        r[bozan] = {"kosu": "2020-01-01T00:00+00:00", "no": "1,1", "gecerli": "zz", "saat": 18}[bozan]
    x, neden = sentez35._yerel(G, "ifs_ens", "2027-01-08", kosu)
    if bozan in ("", "saat"):
        assert set(x) == set(sentez35.YEREL) and all(len(x[k][0]) == int(r[k], 16).bit_count() for k in ("kar", "yagis", "soguma"))
        assert (neden is None) == (not bozan) and all(len(v[0] | v[1]) == 50 if not bozan else not v[1] for v in x.values())
    else:
        assert x == {} and neden


# --- kayıtlı gerçek örnekler ------------------------------------------------------------------------

ORNEK = KOK / "ornek/motor7f"


@pytest.mark.parametrize("gun, girdi", [("2026-11-26", "gunluk35_cift/kasim/2026-11-26_0541Z"), ("2026-12-27", "gunluk35_buyuk/2026-12-27_1240Z")])
def test_gercek_ornek_ayni_cikar(gun, girdi):
    oku = lambda p: json.loads(p.read_text(encoding="utf-8"))
    G = oku(KOK / f"ornek/{girdi}.girdi.json")
    G0 = copy.deepcopy(G)
    A, H = motor7f.analiz(G, al.oku(ORNEK / f"{gun}.alan.npz"), oku(ORNEK / f"{gun}.onceki_hafiza.json"))
    assert motor7f.metin(A) + "\n" == (ORNEK / f"{gun}.txt").read_text(encoding="utf-8") and G == G0
    assert bool(A["sistemler"]) == (gun == "2026-11-26") and H["gun"] == gun
