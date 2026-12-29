"""Bağımsız model doğrulaması ve erken sistem kararı: destek, eksik veri, karşıt sinyal, süreklilik, haber."""
import json
from datetime import date, timedelta

import numpy as np
import pytest

from havadrm.analysis import aile, destek, erken, gozum, hareket, sistem_takip as st, uyari
from havadrm.app_data import takip

R = date(2026, 12, 20)
C = R + timedelta(11)
DAY = timedelta(1)
GUC = {"balkan": 2, "ncp": 2, "rusya": 2}


def pen(run, guc=GUC, merkez=C, son=32):
    """Hedefin çevresinde verilen puanlı, başka yerde boş pencereler"""
    out = []
    for lead in range(8, son + 1):
        c = run + timedelta(lead)
        p = {k: guc.get(k, 0) if c == merkez else 0 for k in st.K}
        out.append({"c": c, "lead": lead, "p": p, "z": [float(v) - .3 for v in p.values()]})
    return out


def haftalar(run, guc=GUC, merkez=C):
    """Hareket raporunun takvim haftaları"""
    out = []
    for a, b in hareket.haftalar(run):
        p = guc if a <= merkez <= b else {}
        lead = (a - run).days + 3
        out.append({"start": str(a), "end": str(b), "ad": str(a), "lead": lead, "puan": sum(p.values()), "duzey": hareket.duzey(p, lead), "yon": "aynı", "avrupa": None, "guven": "aday", "iz": [[str(run), sum(p.values())]],
                    "isaret": [{"k": k, "ad": hareket.AD[k][0], "ne": "", "g": v, "kar": hareket.tablo()["isaret"][k]["kar"], "ec": None} for k, v in p.items()]})
    return out


def rapor(eski, run, ifs=None, gem=None, ec46=None, guc=GUC, merkez=C, bugun=None, gun=4):
    """Bir sabah raporu: kayıt ilerler. ifs/gem: puanlar ya da None (alınamadı)"""
    yok = {"neden": "veri alınamadı"}
    kay = lambda p: yok if p is None else p if "neden" in p or "kosu" in p else {"kosu": str(run), "P": pen(run, p, merkez, 12)}
    kosular = [(r, pen(r, guc, merkez)) for r in ([run - timedelta(gun), run] if eski is None else [run])]
    return st.ilerlet(eski, kosular, {"ifs_ens": kay(ifs), "gem": kay(gem), "ec46": ec46 or yok}, bugun or run, None, haftalar(run, guc, merkez))


olay = lambda S: S["olay"][0]
haber = lambda S, bugun=R, sessiz=(): uyari.haber(json.loads(json.dumps(S)), bugun, sessiz)


# --- köken -------------------------------------------------------------------------------------------

def test_ayni_kosunun_gostergeleri_tek_ailedir():
    assert {aile.KOKEN[k][:2] for k in ("gefs35", "gefs16", "gefs_jet", "gefs_ssw", "cpc_endeks")} == {("NCEP", "GEFS")}
    assert {aile.KOKEN[k][0] for k in ("ifs_ens", "ec46", "ifs", "aifs")} == {"ECMWF"} and aile.KOKEN["gem"][0] == "ECCC"
    assert aile.KOKEN["endeks_olcum"][0] not in aile.AD                              # ölçüm oy vermez


def test_ayni_aile_iki_kaynakla_da_tek_oydur():
    t = lambda k, oy: {"kaynak": k, "aile": aile.KOKEN[k][0], "oy": oy, "neden": "", "baslangic": str(R)}
    A = aile.birlestir([t("ifs_ens", "destek"), t("ec46", "destek"), t("aifs", "destek")])
    assert list(A) == ["ECMWF"] and A["ECMWF"]["oy"] == "destek"
    assert aile.birlestir([t("ifs_ens", "destek"), t("ec46", "karşı")])["ECMWF"]["oy"] == "kararsız"
    assert aile.birlestir([t("ifs_ens", "eksik"), t("ec46", "destek")])["ECMWF"]["oy"] == "destek"
    o = {"orta": str(C), "p": GUC, "iz": [["2026-12-16", 6, str(C)], [str(R), 6, str(C)]], "aileler": A}
    assert not uyari.karar(o, R)["haber"]


# --- olumlu denetim: iki bağımsız aile gerçekten destekliyorsa haber gelir -------------------------------

@pytest.mark.parametrize("k", [{"ifs": GUC}, {"gem": GUC}, {"ifs": GUC, "gem": GUC}, {"ifs": GUC, "gem": {}},
                               {"ec46": {"kosu": str(R), "hafta": [{"start": "2026-12-28", "end": "2027-01-03", "z": {"balkan": 1.0, "ncp": 1.0, "rusya": .9, "sirt": 0.1}}]}}])
def test_iki_guncel_aile_desteklerse_haber_gelir(k):
    S = rapor(None, R, **k)
    if k.get("gem") == {}:                                                         # üçüncü model karşı: haber yok
        assert olay(S)["aileler"]["ECCC"]["oy"] == "karşı" and uyari.karar(olay(S), R)["hal"] == uyari.AYRI and haber(S) is None
        return
    n = haber(S)
    assert n and len(n) <= 200 and "GEFS" in n and "Kar beklentisi ayrı" in n and "%" not in n
    assert uyari.karar(olay(S), R)["hal"] == uyari.DESTEK and olay(S)["onay"] == str(R)


def test_kontrol_dosyasinin_dort_durumu_ve_olumlu_karsiligi():
    B = date(2026, 12, 27)

    def alert(ec, gun=27, ec_kosu="2026-12-27"):
        s = [dict(k=k, ad=hareket.AD[k][0], g=2, kar=1.7, tekrar=True, ec=ec if k != "oluk" else None) for k in ("balkan", "ncp", "oluk")]
        w = dict(start="2027-01-04", end="2027-01-10", duzey="hareketli", ad="4–10 Ocak", isaret=s)
        return bool(hareket.haber({"kosu": f"2026-12-{gun}", "ec_kosu": ec_kosu, "haftalar": [w]}, [dict(date="2026-12-23", kosu="2026-12-23", hareket={"2027-01-04": [5]})], bugun=B))
    assert alert("+")                                                              # iki güncel aile
    assert not alert(None) and not alert("·") and not alert("−") and not alert("+", 24) and not alert("+", ec_kosu=None) and not alert("+", ec_kosu="2026-12-24")


# --- haber gelmemesi gerekenler, nedeni ayrı ayrı -------------------------------------------------------

def test_tek_model_silinmez_sessizce_izlenir():
    S = rapor(None, R)
    k = uyari.karar(olay(S), R)
    assert haber(S) is None and k["hal"] == uyari.TEKRAR and k["destek"] == ["NCEP"] and set(k["eksik"]) == {"ECMWF", "ECCC"} and not k["karsi"]
    for i in range(1, 4):
        S = rapor(S, R + timedelta(i))
    o = olay(S)
    assert len(S["olay"]) == 1 and len(o["iz"]) == 5 and [x[1] for x in o["oylar"]] == ["+??"] * 4


def test_ayni_modelin_yeni_kosulari_ikinci_aile_olmaz():
    S = None
    for i in range(4):
        S = rapor(S, R + timedelta(i))
        assert haber(S, R + timedelta(i)) is None
    assert "onay" not in olay(S)


@pytest.mark.parametrize("kosu,neden", [(None, "bilinmiyor"), (str(R - timedelta(3)), "eski"), (str(R + timedelta(1)), "gelecekte")])
def test_baslangici_bilinmeyen_ya_da_eski_kosu_destek_degildir(kosu, neden):
    S = rapor(None, R, ifs={"kosu": kosu, "P": pen(R, GUC, C, 12)})
    t = olay(S)["aileler"]["ECMWF"]
    assert t["oy"] == "eksik" and neden in t["neden"] and haber(S) is None


def test_kayittaki_destek_eskiyince_sayilmaz():
    S = rapor(None, R, ifs=GUC)
    assert haber(S, R + timedelta(2)) and haber(S, R + timedelta(3)) is None         # yeni koşu gelmedi: üçüncü gün kayıttaki görüşler eski


def test_eksik_veri_ile_karsit_sinyal_ayri():
    yok, karsi = rapor(None, R), rapor(None, R, ifs={})
    assert olay(yok)["aileler"]["ECMWF"]["oy"] == "eksik" and uyari.karar(olay(yok), R)["hal"] == uyari.TEKRAR
    assert olay(karsi)["aileler"]["ECMWF"]["oy"] == "karşı" and uyari.karar(olay(karsi), R)["hal"] == uyari.AYRI
    m = lambda S: uyari.destek_metni(uyari.karar(olay(S), R), olay(S)["aileler"])
    assert "ECMWF sayılmadı: veri alınamadı" in m(yok) and "aynı düzeni görmüyor" in m(karsi)


def test_tarih_bolge_ve_duzen_ayni_olmali():
    o = {"orta": C, "p": GUC, "z": pen(R)[3]["z"]}
    oy = lambda guc, kay=0: aile.tutum(o, pen(R, guc, C + timedelta(kay), 32), R, R, "ifs_ens")["oy"]
    assert oy(GUC) == "destek" and oy(GUC, 3) == "destek" and oy(GUC, 4) != "destek"  # dört gün ötedeki aynı düzen başka dönemdir
    assert oy({"blok": 2, "ural": 2, "gronland": 2}) == "karşı"                       # aynı tarihte başka mekanizma
    kuzey = {"rusya": 2, "blok": 2, "sirt": 2}
    x = {"orta": C, "p": kuzey, "z": pen(R, kuzey)[3]["z"]}
    assert aile.tutum(x, pen(R, kuzey), R, R, "ifs_ens")["oy"] == "kararsız"          # desen aynı ama Balkan ve Türkiye üzerinde ortak işaret yok


def test_ec46_tek_isaretle_ya_da_bolgesiz_desteklemez():
    o = {"orta": C, "p": GUC, "z": pen(R)[3]["z"]}
    w = lambda **z: [{"start": "2026-12-28", "end": "2027-01-03", "z": z}]
    oy = lambda p=GUC, **z: aile.tutum_ec46(o | {"p": p}, w(**z), R, R)["oy"]
    assert oy(balkan=1., ncp=1., rusya=1.) == "destek" and oy(balkan=1.) == "kararsız" and oy(balkan=-1., ncp=-1., rusya=0.) == "karşı"
    assert oy({"rusya": 2, "sirt": 2}, rusya=1., sirt=1.) == "kararsız" and oy({"oluk": 2, "blok": 2}, rusya=1.) == "eksik"


def test_ilk_kosuda_haber_yok_zayiflayana_haber_yok():
    ilk = st.ilerlet(None, [(R, pen(R))], {"ifs_ens": {"kosu": str(R), "P": pen(R, GUC, C, 12)}}, R, None, haftalar(R))
    assert "tekrarlanması bekleniyor" in uyari.karar(olay(ilk), R)["neden"] and haber(ilk) is None
    o = olay(rapor(None, R, ifs=GUC)) | {"iz": [["2026-12-16", 9, str(C)], ["2026-12-18", 8, str(C)], [str(R), 6, str(C)]]}
    assert uyari.karar(o, R)["hal"] == uyari.ZAYIF and not uyari.karar(o, R)["haber"]


def test_esik_takvim_haftasinda_aranir():
    S = rapor(None, R, ifs=GUC)
    olay(S)["hafta"] = {"duzey": "kıpırdanma", "kar": 6}
    assert haber(S) is None and "eşiğinin altında" in uyari.karar(olay(S), R)["neden"]
    olay(S)["hafta"] = {"duzey": "hareketli", "kar": 2}
    assert haber(S) is None and "kar yağdıran" in uyari.karar(olay(S), R)["neden"]


# --- sekiz durum ---------------------------------------------------------------------------------------

def test_sekiz_durum():
    A = lambda **oy: {a: {"oy": o, "neden": "", "baslangic": str(R)} for a, o in oy.items()}
    iz = lambda *x: [[str(R - timedelta(n)), p, str(C)] for n, p in x]
    hal = lambda i, A=A(NCEP="destek", ECMWF="eksik"), **k: uyari.karar({"orta": str(C), "p": GUC, "iz": i, "aileler": A} | k, R)["hal"]
    bulunan = [hal(iz((0, 4))), hal(iz((1, 4), (0, 4))), hal(iz((4, 4), (0, 4))), hal(iz((4, 4), (0, 4)), A(NCEP="destek", ECMWF="destek")), hal(iz((4, 4), (0, 6))),
               hal(iz((4, 8), (0, 6))), hal(iz((4, 4), (0, 6)), A(NCEP="destek", ECMWF="karşı")), hal(iz((4, 4)), durum="kapandı")]
    assert bulunan == list(uyari.HALLER)
    # 7A.2: eşleşme kaybı tek başına zayıflama değildir; durum eşleşmelerden, belirsizlik ayrı alandan okunur
    k = uyari.karar({"orta": str(C), "p": GUC, "iz": iz((8, 4), (4, 4), (0, 4)), "aileler": A(NCEP="destek", ECMWF="destek"), "kacan": 1}, R)
    assert hal(iz((4, 4), (0, 4)), kacan=1) == uyari.ILK and k["hal"] == uyari.DESTEK and k["eslesme"]["durum"] == "belirsiz" and not k["haber"] and k["neden"] == k["eslesme"]["neden"]
    assert uyari.karar({"orta": str(R - timedelta(4)), "p": GUC, "iz": iz((9, 4))}, R)["hal"] == uyari.SON


def test_durum_gecmisi_saklanir():
    S = rapor(None, R, merkez=C + DAY)
    S = rapor(S, R + timedelta(1), ifs=GUC, merkez=C + DAY)
    S = rapor(S, R + timedelta(2), ifs={}, merkez=C + DAY)
    for i in (3, 4):
        S = rapor(S, R + timedelta(i), guc={}, merkez=C + DAY)
        if i == 3:                                                  # ilk eşleşmeyen koşu: zayıflama değil belirsizlik; ikincisinde kayıt nedeniyle kapanır
            assert uyari.karar(olay(S), R + timedelta(3))["eslesme"]["durum"] == "belirsiz" and "ayrı eşleşme yok" in st.belge(S, [], R + timedelta(3))["acik"][0]["haber"]
    assert [h for _, h in olay(S)["haller"]] == [uyari.TEKRAR, uyari.DESTEK, uyari.AYRI, uyari.TEKRAR, uyari.SON] and olay(S)["neden"] == "puan" and olay(S)["onay"] == str(R + timedelta(1))


# --- kimlik: kayma, geri gelme, sahip değişimi -------------------------------------------------------------

def test_kayan_ve_geri_gelen_sistem_yeni_olay_acmaz():
    S = rapor(None, R, merkez=C + timedelta(6))
    S = rapor(S, R + timedelta(1), merkez=C + timedelta(8))
    assert len(S["olay"]) == 1 and olay(S)["orta"] == str(C + timedelta(8))
    for i in (2, 3):
        S = rapor(S, R + timedelta(i), guc={})
    assert olay(S)["durum"] == "kapandı"
    S = rapor(S, R + timedelta(4), merkez=C + timedelta(7))
    assert len(S["olay"]) == 1 and olay(S)["durum"] == "açık" and "neden" not in olay(S) and olay(S)["geri"] == str(R + timedelta(4))


def test_cok_kayan_sistemin_yeni_kaydi_eskisine_baglanir():
    S = rapor(None, R, merkez=C + timedelta(6), ifs=None)
    olay(S).update(haber=str(R), haber_orta=str(C))
    for i, k in ((1, 9), (2, 12)):
        S = rapor(S, R + timedelta(i), merkez=C + timedelta(k))
    a, b = S["olay"]
    assert b["onceki"] == a["id"] and b["haber"] == a["haber"]


def test_yalniz_baska_modelin_gordugu_sistem_de_izlenir():
    S = rapor(None, R, guc={}, ifs=GUC)
    o = olay(S)
    assert o["sahip"] == "ifs_ens" and o["aileler"]["NCEP"]["oy"] == "karşı" and haber(S) is None
    S = rapor(S, R + timedelta(1), ifs=GUC)                                          # GEFS de gördü: aynı kayıt, ikinci kimlik yok
    assert len(S["olay"]) == 1 and uyari.karar(olay(S), R + timedelta(1))["hal"] == uyari.DESTEK


def test_gefs_kaybetse_de_ecmwf_goruyorsa_kayit_surer():
    S = rapor(None, R, ifs=GUC)
    S = rapor(S, R + timedelta(1), guc={}, ifs=GUC)
    S = rapor(S, R + timedelta(2), guc={}, ifs=GUC)
    assert len(S["olay"]) == 1 and olay(S)["durum"] == "açık" and olay(S)["sahip"] == "ifs_ens" and haber(S, R + timedelta(2)) is None


def test_yalniz_ec46nin_haftasi_izlenir():
    h = {"kosu": str(R), "hafta": [{"start": "2027-01-11", "end": "2027-01-17", "z": {"balkan": 1.5, "ncp": 1.5, "rusya": -.5, "sirt": -.5}}]}
    S = rapor(None, R, guc={}, ec46=h)
    assert olay(S)["sahip"] == "ec46" and olay(S)["orta"] == "2027-01-14" and olay(S)["z"].count(None) == 4 and haber(S) is None
    json.dumps(st.belge(S, [], R))


# --- ekran, rapor ve haber aynı karardan --------------------------------------------------------------------

@pytest.mark.parametrize("ifs", [None, {}, GUC])
def test_ekran_rapor_ve_haber_ayni_seyi_soyler(ifs):
    H = haftalar(R)
    har = {"kosu": str(R), "haftalar": H, "pen": [{"kosu": str(r), "P": [w | {"c": str(w["c"])} for w in pen(r)]} for r in (R - timedelta(4), R)]}
    har["ozet"] = hareket.ozet(H)
    b = {"ifs_ens": {"neden": "veri alınamadı"} if ifs is None else {"kosu": str(R), "P": pen(R, ifs, C, 12)}, "gem": {"neden": "veri alınamadı"}, "ec46": {"neden": "veri alınamadı"}}
    S, belge = takip(har, [], [], None, R, None, b)
    w = next(w for w in H if w["puan"])
    snow = {"generated": f"{R}T08:41+03:00", "hareket": har, "erken": {"weeks": [{"start": w["start"], "end": w["end"], "lead": 11, "level": "", "rank": 0, "lines": []}], "focus": None},
            "karar": {"hedef": "uzak", "baslik": har["ozet"]["b"], "alt": har["ozet"]["t"]}}
    uyari.uygula(snow, S, R)
    k, n = uyari.karar(olay(S), R), haber(S)
    assert w["karar"]["hal"] == belge["acik"][0]["hal"] == snow["erken"]["weeks"][0]["level"] == k["hal"]
    assert snow["erken"]["focus"] == w["start"]
    tam = ifs == GUC
    assert bool(n) is tam and (gozum.build(snow)["duzey"] == "kritik") is tam and ("doğrulanmadı" in snow["karar"]["baslik"]) is not tam
    assert ("Verilmedi" in belge["acik"][0]["haber"]) is not tam and w["karar"]["metin"] in snow["karar"]["alt"]
    json.dumps([S, belge, snow])


def test_eski_rapordan_kalan_kayit_yeni_kurala_uyar():
    eski = {"kosu": str(R - timedelta(1)), "sira": 1, "olay": [{"id": 1, "durum": "açık", "ilk": str(C), "orta": str(C), "z": [-.3] * 8, "p": GUC, "iz": [[str(R - timedelta(1)), 6, str(C)]], "kacan": 0}]}
    assert haber(eski) is None and st.belge(eski, [], R)["acik"][0]["hal"] == uyari.ILK and uyari.haber(None, R) is None


# --- bağımsız modelin okunması ----------------------------------------------------------------------------

def test_isaretler_gefs_hesabiyla_ayni():
    P, T = hareket.noktalar(), hareket.tablo()["isaret"]
    r = np.random.default_rng(1)
    A = {f: r.normal(m, 5, (2, 11, len(P))) for f, m in (("z500", 5500), ("t850", -5))}
    I = destek.isaretler(A)
    balkan = -A["t850"][:, :, [P.index(p) for p in ((45.0, 20.0), (45.0, 30.0))]].mean(-1)
    assert set(I) == set(T) and np.allclose(I["balkan"], balkan)
    run = date(2027, 1, 1)
    W = destek.pencereler(A, run, [run + timedelta(i) for i in range(5, 16)])
    assert [w["lead"] for w in W] == list(range(8, 13))


def test_bir_modelin_hatasi_digerini_dusurmez(monkeypatch):
    monkeypatch.setattr(destek, "_ecmwf", lambda now: (_ for _ in ()).throw(RuntimeError("bağlantı")))
    monkeypatch.setattr(destek, "_gem", lambda now: {"kosu": str(R), "P": []})
    e = []
    b = destek.load([], e)
    assert b["ifs_ens"] == {"neden": "veri alınamadı"} and b["gem"]["kosu"] == str(R) and "neden" in b["ec46"] and len(e) == 1


def test_api_kosusu_yalniz_yayimdan_sonra_indirildiyse_bilinir(monkeypatch):
    from datetime import datetime, timezone
    from havadrm.sources import om
    an = lambda h: datetime(2026, 12, 20, h, tzinfo=timezone.utc)
    monkeypatch.setattr(om, "kosu", lambda m: {"baslangic": an(0), "yayin": an(7)})
    assert om.api_kosu("gem_global", an(8).isoformat())["baslangic"] == an(0)
    assert om.api_kosu("gem_global", an(6))["baslangic"] is None and om.api_kosu("gem_global", None)["baslangic"] is None and om.api_kosu("bilinmeyen", an(8))["baslangic"] is None
