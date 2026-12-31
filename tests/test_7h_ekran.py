"""7H: ekran belgesi ile 7G kaydı aynı sayıları mı söylüyor; olasılık, geçmiş karşılığı ve gün değişimi. Ağ yok."""
import copy
import json
import re
from pathlib import Path

import numpy as np
import pytest

from araclar.motor7g import bir
from havadrm.analysis import analiz35 as a, ekran7h, fizik7g as f, motor7g as m, senaryo7g as sn

KOK = Path(__file__).parents[1]
O = KOK / "ornek/motor7g"
GIRDI = {"2026-11-26": "gunluk35_cift/kasim/2026-11-26_0541Z", "2026-12-27": "gunluk35_buyuk/2026-12-27_1240Z"}


@pytest.fixture(scope="module", params=list(GIRDI))
def R(request):
    g = request.param
    oku = lambda p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    A, H2, _ = bir(O / f"{g}.alan7g.npz", KOK / f"ornek/motor7f/{g}.alan.npz", KOK / f"ornek/{GIRDI[g]}.girdi.json", oku(KOK / f"ornek/motor7f/{g}.onceki_hafiza.json"), oku(O / f"{g}.onceki_hafiza.json"))
    with np.load(O / f"{g}.alan7g.npz") as z:
        K = {k: z[k] for k in z.files}
    K["bilgi"] = json.loads(str(K["bilgi"]))
    return g, A, K, oku(O / f"{g}.belge.json"), H2


def test_kayitli_ornek_guncel(R):
    g, A, K, B, _ = R
    from havadrm.motor7g_sabah import _duz
    assert json.loads(json.dumps(_duz(A["ekran"]), ensure_ascii=False)) == B["ekran"]


def test_gunluk_paylar_kayittan_yeniden_sayilir(R):
    g, A, K, B, _ = R
    G = B["ekran"]["gunluk"]
    assert G["ilk"] == a.kaydir(g, 1)
    for ad, u in K["bilgi"]["urun"].items():
        ist = K[f"{ad}.ist"]
        for d in range(35):
            t, v = a.kaydir(G["ilk"], d), G["soguk"][ad][d]
            if t not in u["gun"]:
                assert v is None and G["duzen"][ad][d] is None
            elif v is not None:
                x = ist[:, u["gun"].index(t)]
                x = x[np.isfinite(x)]
                assert abs(v - 100 * (x <= -f.SD).mean()) <= .51
    assert all(G["soguk"][ad][20] is None for ad in ("ifs", "aifs")) and G["soguk"]["gefs"][20] is not None


def test_olasilik_yalniz_ilk_iki_haftada_ve_gecmisiyle(R):
    """15. günden sonrası izlenir ama olasılık yazılmaz; yazılan her olasılığın yanında geçmişte ne olduğu durur."""
    E = R[3]["ekran"]
    for h in E["haftalar"]:
        for k, o in h["olasilik"].items():
            assert h["bant"][1] <= 14 and o["gecmis"][0] >= o["gecmis"][1] >= 0 and o["gecmis"][0] > 20 and o["soz"] == m.olasilik_soz(o["p"])
        if h["bant"][0] > 14:
            assert not h["olasilik"] and h["soguk"]
    assert [h["bant"] for h in E["haftalar"]] == [list(b) for b in m.BANT] and E["haftalar"][1]["olasilik"]["soguk"]


def test_kart_sayilari_motorun_sayilaridir(R):
    g, A, K, B, _ = R
    E = B["ekran"]
    S = [*A["sistemler"], *([A["izlenen"]] if A["izlenen"] else [])]
    assert len(E["kartlar"]) == len(S)
    for k, s in zip(E["kartlar"], S):
        assert (k["ilk"], k["son"]) == (s["ilk"], s["son"])
        if s["yol"]:
            assert k["ulasan"] == {p: list(v) for p, v in s["yol"]["ulasan"].items()} and sum(x["ana"] for x in k["senaryo"]) <= 1
            for p, (x, n) in k["ulasan"].items():
                assert 0 <= x <= n
                assert sum(y["uye"].get(p, [0])[0] for y in k["senaryo"]) <= n
    tip = {"2026-11-26": "sistem", "2026-12-27": "izleme"}[g]
    assert E["durum"]["tip"] == tip and bool(E["neden"]) == (tip != "sistem") and len(E["atmosfer"]) >= 2
    assert sum(k["tur"] == "sistem" for k in E["kartlar"]) == (tip == "sistem")


def test_ekran_metni_temiz(R):
    s = json.dumps(R[3]["ekran"], ensure_ascii=False)
    assert not re.search(r"\bnan\b|NaN|\bNone\b|—|14\. günden sonra", s) and len(s.encode()) < 60_000


@pytest.mark.parametrize("p, s", [(0, "%5'ten az"), (.049, "%5'ten az"), (.05, "yaklaşık %5"), (.396, "yaklaşık %40"), (.424, "yaklaşık %40"), (.95, "yaklaşık %95"), (.951, "%95'ten çok"), (1, "%95'ten çok")])
def test_olasilik_sozu(p, s):
    assert m.olasilik_soz(p) == s


def test_guvenirlik_ve_beceri():
    """%40 denen 8–14. gün haftalarının 133'ünde 59 kez soğuk geldi; beceri azalır, hiçbir gün eksiye ya da yukarı sıçramaz."""
    assert m.gecmis_karsilik("soguk", (8, 14), .396)[:3] == [40, 133, 59]
    assert m.gecmis_karsilik("soguk", (15, 21), .4) is None
    for k in ("duzen", "soguk"):
        B = ekran7h.beceri()[k]
        assert len(B) == 35 and min(B) == 0 and B[0] > 60 and B[10] > B[13] > B[17] and B[-1] <= 1 and max(np.diff(B)) <= 1
    assert ekran7h.beceri()["kar"] == [30] * 7 + [19] * 7 + [0] * 21      # soğuğun becerisi karın altına yazılmaz


def test_karsilik_baska_soz_alan_haftayi_saymaz():
    """"%90" satırına "%95'ten çok" denen haftalar girmez: satırların uçları ayrıktır ve sözle aralık aynı haftaları anlatır."""
    G = m.sinama()["guvenirlik"]["duzen/1-7"]
    r = {x[0]: x for x in G}
    assert r[90][1] + r[100][1] <= 218 and r[90][1:3] == [71, 66] and r[5][1:3] == [66, 10] and r[0][1:3] == [183, 4]
    assert [m.karsilik_araligi(c) for c in (0, 5, 40, 90, 100)] == ["%5'ten az", "%5–15", "%30–50", "%80–95", "%95'ten çok"]


def _iki(gefs, ifs, aifs=None):
    return {"duzen": {k: [v, 50] for k, v in (("gefs", gefs), ("ifs", ifs), ("aifs", aifs)) if v is not None}}


def test_tek_aile_kurali():
    """"Yalnız X" ancak öbür kurumun ölçülen payı da daha azsa yazılır; gelmeyen ya da ölçemeyen aile "göstermiyor" sayılmaz."""
    var, yok, olc = ({"hal": x} for x in ("gösteriyor", "göstermiyor", "ölçemiyor"))
    t = lambda A, s: m.tek_aile(None, s, A)
    assert t({"gefs": yok, "ifs": var}, _iki(5, 20, 16)) == {"ad": "ECMWF", "oteki": "öbür model ailesi göstermiyor"}
    assert t({"gefs": yok, "ifs": var}, _iki(45, None)) is None and t({"gefs": yok, "ifs": var}, _iki(30, 20, 16)) is None      # iki ölçü ayrışıyor
    assert t({"ifs": var}, _iki(None, 20))["oteki"] == "öbür model ailesi bu analizde yok" and t({"gefs": var, "ifs": olc}, _iki(20, None)) == {"ad": "GEFS", "oteki": "öbür model ailesi bu günleri ölçemiyor"}
    assert t({"gefs": var, "ifs": var}, _iki(20, 20)) is None and t({}, _iki(20, 20)) is None


def test_tek_kurumun_isareti_sistem_diye_sunulmaz(R):
    """Başlık "etkin sistem yok" der; kart, özet ve bilimsel bölüm bunu yazar; payları değişmez. İki ailenin gösterdiği sistem varsa öne o geçer."""
    g, A, K, B, _ = R
    if g != "2026-11-26":
        return
    oku = lambda p: json.loads(p.read_text(encoding="utf-8"))
    from araclar.motor7f import bir as bir7f
    A7, _ = bir7f(KOK / f"ornek/motor7f/{g}.alan.npz", KOK / f"ornek/{GIRDI[g]}.girdi.json", oku(KOK / f"ornek/motor7f/{g}.onceki_hafiza.json"))
    T = copy.deepcopy(A7)
    T["sistemler"][0]["aileler"]["gefs"]["hal"] = "göstermiyor"
    X = m.analiz(T, None, K, None)[0]
    E = X["ekran"]
    k = E["kartlar"][0]
    assert k["tur"] == "tek" and k["tek"] == "ECMWF" and E["durum"] == {"tip": "izleme", "baslik": "Etkin sistem yok", "alt": "Yalnız ECMWF bir işaret gösteriyor: 30 Kasım – 11 Aralık"}
    assert any("yalnız ECMWF gösteriyor" in x for x in X["ozet"]) and "yalnız ECMWF gösteriyor" in E["neden"][0] and "etkin sistem değil" in X["bolum"][0]["ad"] and k["ulasan"] == B["ekran"]["kartlar"][0]["ulasan"]
    s = copy.deepcopy(A7["sistemler"][0]) | {"id": 9}                      # aynı günler, iki aile: tek ailenin işaretinden sonra gelse de öne geçer
    T["sistemler"].append(s)
    X = m.analiz(T, None, K, None)[0]
    assert [k["tur"] for k in X["ekran"]["kartlar"]][:2] == ["sistem", "tek"] and X["ekran"]["durum"]["baslik"] == "Bir soğuk hava sistemi izleniyor" and "yalnız" not in X["ozet"][1]


def test_iki_ayri_tek_isaret_kendi_adiyla():
    k = lambda ad, x, y: {"tur": "tek", "tek": ad, "ilk": x, "son": y}
    assert ekran7h._durum([k("GEFS", "2027-01-01", "2027-01-02"), k("ECMWF", "2027-01-06", "2027-01-09")])["alt"] == "Yalnız GEFS bir işaret gösteriyor: 1–2 Ocak; yalnız ECMWF bir işaret gösteriyor: 6–9 Ocak"
    assert ekran7h._durum([k("ECMWF", "2027-01-05", "2027-01-11") | {"oteki": m.AILE_YOK}])["alt"] == "ECMWF 5–11 Ocak için işaret veriyor; GEFS bu analizde yok, karşılaştırılamadı"


def test_genel_durumun_donemi_ve_yakin_gunler(R):
    g, A, K, B, _ = R
    E = B["ekran"]
    assert E["atmosfer_donem"] == {"2026-11-26": "30 Kasım – 6 Aralık", "2026-12-27": "31 Aralık – 6 Ocak"}[g] and not any("şu an" in x for x in E["atmosfer"])
    G = a.gunler(a.kaydir(g, 1), a.kaydir(g, 3))
    v = np.nanmean(K["ifs.ist"][:, [K["bilgi"]["urun"]["ifs"]["gun"].index(x) for x in G]].astype(float))
    assert f"ECMWF IFS {'+' if v > 0 else '−'}{abs(v):.1f}".replace(".", ",") in E["yakin"]


def test_atlanan_sabahta_ayni_yedi_gun_karsilastirilir(R):
    """Önceki kayıt iki gün öncedense haftanın geçmiş günü düşürülmez: haftayı bütünüyle kapsamayan ürün karşılaştırılmaz."""
    g, A, K, B, _ = R
    H = {"hafta": [{"gun": a.kaydir(g, -2), "kosu": {}, "L": [[a.kaydir(g, -1), a.kaydir(g, 5), {p: [1, 1, len(u["uye"])] for p, u in K["bilgi"]["urun"].items()}]]}]}
    for x in m.hafta_degisimi(H, K)["L"]:
        for p in x["urun"]:
            G = a.gunler(x["ilk"], x["son"])
            assert len(G) == 7 and set(G) <= set(K["bilgi"]["urun"][p]["gun"])


def test_sinama_paydalari():
    D, S = m.sinama()["denetim"]["ec"], m.sinama()["sistem_ec"]
    assert D["ayri_sistem"] == 52 and D["ayri_yakalanan"] == 40 and D["gun35_kesilen"] == 11
    for k, (ilan, tutmayan) in {k: (v[1] if len(v) > 2 else S[k]["ilan"], v[1]) for k, v in D["baslangici_tutmayan"].items()}.items():
        assert S[k]["yanlis"] <= tutmayan <= S[k]["ilan"]


def test_belirgin_uye_sayisina_bagli():
    assert m.belirgin(.26, .61, 31) and not m.belirgin(.88, .97, 31) and not m.belirgin(.3, .4, 31) and m.belirgin(.3, .4, 500)


def test_hafta_degisimi_ayni_takvim_gunleri(R):
    g, A, K, B, H2 = R
    assert m.hafta_degisimi(None, K) is None and m.hafta_degisimi({"hafta": []}, K) is None
    D = m.hafta_degisimi(json.loads((O / f"{g}.onceki_hafiza.json").read_text()), K)
    assert D["gun"] == a.kaydir(g, -1) and not D["ayni_kosu"] and D["L"][0]["ilk"] == g
    assert [x["urun"] for x in D["L"]][-1] == ["gefs"] and all(a.kaydir(x["ilk"], 6) == x["son"] for x in D["L"])
    H = copy.deepcopy(H2)                                                 # bugünün kaydı kendisiyle karşılaştırılmaz; ertesi gün aynı koşu "değişim yok" değil "yeni koşu yok" olur
    assert (m.hafta_degisimi(H, K) or {"gun": ""})["gun"] < g
    for x in H["hafta"]:
        x["gun"] = a.kaydir(x["gun"], -1)
    assert m.hafta_degisimi(H, K)["ayni_kosu"]
    for x in H["hafta"]:
        x["gun"] = a.kaydir(x["gun"], -9)
    assert m.hafta_degisimi(H, K) is None                                 # bir haftadan eski kayıt "dün" sayılmaz


def test_urun_eksikse_ekran_yine_kurulur(R):
    g, A, K, B, _ = R
    L = {k: v for k, v in K.items() if not k.startswith(("aifs.", "ifs."))}
    L["bilgi"] = K["bilgi"] | {"urun": {"gefs": K["bilgi"]["urun"]["gefs"]}}
    E = m.analiz(None, None, L, None, None)[0]["ekran"]
    assert set(E["gunluk"]["soguk"]) == {"gefs"} and any("gelmeyen model: IFS, AIFS" in x or "ECMWF IFS" in x for x in E["belirsizlik"]) and E["degisim"]["gun"] is None
    json.dumps(E, allow_nan=False, default=lambda x: x.item())
