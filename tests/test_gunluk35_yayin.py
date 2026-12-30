"""35 günlük deneysel raporun uygulama belgeleri. Ana rapor üretimi yerine geçen `kur` YAPAY'dır, girdi depodaki gerçek kayıttır."""
import copy
import json
from datetime import datetime
from pathlib import Path

import pytest

from havadrm import gunluk35 as g35, gunluk35_yayin as y
from havadrm.analysis import analiz35

CIFT = Path(__file__).parents[1] / "ornek/gunluk35_cift/kasim"
GIRDI = {f.name[:10]: json.loads(f.read_bytes()) for f in sorted(CIFT.glob("*.girdi.json"))}
G1, G2 = GIRDI
ESKI_TAKIP, YENI_TAKIP = {"olay": [], "ana": 1}, {"olay": [], "deney": 1}


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    """Her çağrı boş klasörde: sabah görevi her gün yeni makinede çalışır; günler arasında yalnız depo taşınır."""
    H = tmp_path / "history.jsonl"
    H.write_text("\n".join(json.dumps({"id": d, "version": 1, "data": {"date": d, "generated": d + "T08:46+03:00", "p": {}, "takip": ESKI_TAKIP}}) for d in ("2026-11-23", "2026-11-24")))
    n, gorulen = [0], []

    def calis(gun, depo, tam=True, hata=None, klasor=None, olcu=None, **ek):
        n[0] += 1
        an = datetime.fromisoformat(gun + "T08:45:00+03:00")
        monkeypatch.setattr(g35, "now_local", lambda: an)
        monkeypatch.setattr(y, "now_local", lambda: an)
        D = tmp_path / f"depo{n[0]}.jsonl"
        D.write_text("\n".join(json.dumps({"id": k, **v}) for k, v in depo.items()))
        C = Path(klasor or tmp_path / f"makine{n[0]}")

        def kur(parca, cikti, gecmis, arsivle, gunluk35, gunluk35_gecmis):
            assert parca == "kar" and arsivle is False
            if hata:
                raise hata
            gorulen.append([json.loads(x)["data"].get("takip") for x in Path(gecmis).read_text().splitlines()])
            t = g35.geri_yukle(gunluk35, gunluk35_gecmis)
            G = copy.deepcopy(GIRDI[gun]) | ({} if tam else {"eksik_rapor": True})
            G.pop("yeniden_kurulan", None)
            r = g35.uret(gunluk35, G) | {"tasima": t}
            f = Path(cikti) / "history.json"
            f.write_text(json.dumps({"date": gun, "takip": YENI_TAKIP | ({"olcu": olcu()} if olcu else {})}))
            return {"files": [{"path": f"history/{gun}", "file_path": str(f)}, {"path": "forecast/snow", "file_path": "x"}], "errors": [], "bildirim": "GÖNDERİLMEMELİ", "nobet": {"x": 1},
                    "gunluk35": r | {"belge": g35.belge(gunluk35, t)}}
        return y.yayinla(str(H), str(D), str(C), kur, **ek)
    calis.gorulen, calis.H = gorulen, H
    return calis


def depo_bicimi(x):
    """Canlı depodan geri okunan belgede görülen değişiklik: alanlar başka sırada; tam sayıya eşit ondalık sayı tam sayı olabilir."""
    if isinstance(x, dict):
        return {k: depo_bicimi(x[k]) for k in sorted(x, reverse=True)}
    if isinstance(x, list):
        return [depo_bicimi(v) for v in x]
    return int(x) if isinstance(x, float) and x.is_integer() else x


def yaz(depo, S):
    """Uygulama deposunun kuralı: sürüm verilmişse aynı olmalı, verilmemişse belge olmamalı; çağrının tamamı ya yazılır ya yazılmaz."""
    for f in S["files"]:
        ad = f["path"].split("/")[1]
        assert f.get("ifVersion") == depo.get(ad, {}).get("version"), "version_mismatch"
    return depo | {ad: {"version": depo.get(ad, {}).get("version", 0) + 1, "data": depo_bicimi(json.loads(Path(f["file_path"]).read_text()))} for f in S["files"] for ad in [f["path"].split("/")[1]]}


def test_iki_sabah_ayri_makinede(ortam):
    a = ortam(G1, {})
    assert [f["path"] for f in a["files"]] == ["gunluk35/rapor", "gunluk35/gecmis", "gunluk35/takip"] and all("ifVersion" not in f for f in a["files"]) and a["gecmis_gun"] == 1
    d1 = yaz({}, a)
    b = ortam(G2, d1)
    d2 = yaz(d1, b)
    assert [f["ifVersion"] for f in b["files"]] == [1, 1, 1] and b["gecmis_gun"] == 2 and b["tasima"]["gun"] == [G1]
    assert set(g35._saglam(d2["gecmis"]["data"])) == {G1, G2} and d2["rapor"]["data"]["gecmis"] == {"n": 2, "ilk": G1}
    m = "\n".join(x for s in d2["rapor"]["data"]["bolum"] for x in s["satir"])
    assert "Dünden bugüne, aynı tarihlerde (2–8 Aralık)" in m                                # dünkü kayıt gerçekten taşındı
    assert "Dünden bugüne, aynı tarihlerde" not in "\n".join(x for s in d1["rapor"]["data"]["bolum"] for x in s["satir"])


def test_ana_takip_ile_deneyin_takibi_ayri(ortam):
    once = ortam.H.read_bytes()
    d = yaz({}, ortam(G1, {}))
    ortam(G2, d)
    assert ortam.gorulen == [[ESKI_TAKIP, ESKI_TAKIP], [None, YENI_TAKIP]] and ortam.H.read_bytes() == once and d["takip"]["data"] == {"sema": 1, "gun": G1, "takip": YENI_TAKIP}


def test_bildirim_nobet_ve_ana_belgeler_cikmaz(ortam):
    a = ortam(G1, {})
    assert not {"bildirim", "nobet", "arsiv"} & set(a) and "GÖNDERİLMEMELİ" not in json.dumps(a) and all(f["path"].startswith("gunluk35/") for f in a["files"])


def test_ayni_gun_ikinci_calistirma_yazmaz(ortam, tmp_path):
    d = yaz({}, ortam(G1, {}))
    n = len(ortam.gorulen)
    r = ortam(G1, d)
    assert r["files"] == [] and "zaten yayında" in r["durum"] and len(ortam.gorulen) == n       # kaynaklar da yeniden okunmaz
    k = tmp_path / "ayni"                                                                        # yazma başarısız olduysa aynı makinede yineleme aynı raporu verir
    a, b = ortam(G1, {}, klasor=k), ortam(G1, {}, klasor=k)
    oku = lambda S: [Path(f["file_path"]).read_text() for f in S["files"]]
    assert oku(a) == oku(b) and len(b["files"]) == 3


def test_eksik_rapor_sonra_tamamlanir(ortam):
    d = yaz({}, ortam(G1, {}, tam=False))
    assert d["rapor"]["data"]["tam"] is False and ortam(G1, d, tam=False)["files"] == []
    a = ortam(G1, d)
    assert a["tam"] and [f["ifVersion"] for f in a["files"]] == [1, 1, 1]


@pytest.mark.parametrize("boz", ["{bozuk", '{"id": "gecmis", "version": 1}', '{"id": "gecmis", "data": {}}'])
def test_okunamayan_depo_yazdirmaz(ortam, tmp_path, boz):
    f = tmp_path / "x.jsonl"
    f.write_text(boz)
    for p in (f, tmp_path / "yok.jsonl"):
        r = y.yayinla(str(ortam.H), str(p), str(tmp_path / "c"), lambda *a, **k: pytest.fail("kaynak okunmamalı"))
        assert r["files"] == [] and r["durum"].startswith("hata:")


def test_bozuk_gecmis_uzerine_yazilmaz(ortam):
    d = yaz({}, ortam(G1, {}))
    d["gecmis"]["data"] = {"gunler": "bozuk"}
    r = ortam(G2, d)
    assert [f["path"] for f in r["files"]] == ["gunluk35/rapor", "gunluk35/takip"] and r["tasima"]["hal"] == "okunamadı"


def test_hata_gorevi_dusurmez(ortam):
    r = ortam(G1, {}, hata=RuntimeError("ağ yok"))
    assert r["files"] == [] and "ağ yok" in r["durum"]


def test_belge_raporun_kendi_metnidir(ortam):
    d = yaz({}, ortam(G1, {}))["rapor"]["data"]
    A = json.loads(json.dumps(analiz35.analiz(copy.deepcopy({k: v for k, v in GIRDI[G1].items() if k != "yeniden_kurulan"}))))
    m = analiz35.metin(A)
    assert d["ozet"] == A["gelisim"]["ozet"] and [b["ad"] for b in d["bolum"]][:3] == ["KISA ÖZET", "METEOROLOJİK DEĞERLENDİRME", "ANA SORU"]
    say = lambda t: [x for x in t.split("\n") if x.strip()]
    assert [x for b in d["bolum"] for x in [b["ad"], *b["satir"]]] == [x.rstrip() for x in say(m)][2:] and len(json.dumps(d, ensure_ascii=False).encode()) < g35.BELGE_SINIR


def test_alan_sirasi_ve_sayi_yazimi_kaydi_bozmaz_icerik_bozar(ortam, monkeypatch):
    """27 Aralık canlı yazımında bulundu: depo alan sırasını değiştirince kayıt 'tutarsız' sayılıyordu, geçmiş ertesi güne taşınmayacaktı."""
    a = ortam(G1, {})
    H = json.loads(Path(next(f["file_path"] for f in a["files"] if f["path"].endswith("gecmis"))).read_text())
    T = depo_bicimi(H)
    assert list(T) != list(H) and g35._saglam(T) == g35._saglam(H) != None                    # noqa: E711
    T["satirlar"][0]["gun"] = "2026-11-01"                                                    # karşı örnek: içerik değişirse kayıt kullanılmaz
    assert g35._saglam(T) is None
    # aynı rapor: sıra yalnız özeti değil, ertesi günün yorumunu da değiştirmemeli
    d = {f["path"].split("/")[1]: {"version": 1, "data": json.loads(Path(f["file_path"]).read_text())} for f in a["files"]}
    oku = lambda S: json.loads(Path(S["files"][0]["file_path"]).read_text())
    assert oku(ortam(G2, d)) == oku(ortam(G2, {k: {"version": 1, "data": depo_bicimi(v["data"])} for k, v in d.items()}))


def test_7g_hatasi_belgeleri_degistirmez(ortam):
    """7G açık ama sabah küpü alan saklamamış (yapay `kur`): gerçek alt süreç hata verir, 35 günlük belgeler kapalı çalıştırmanınkiyle bayt bayt aynıdır."""
    a, b = ortam(G1, {}), ortam(G1, {}, motor7g=True)
    assert "motor7g" not in a and b["motor7g"]["files"] == [] and "saklamamış" in b["motor7g"]["durum"]
    oku = lambda S: {f["path"]: Path(f["file_path"]).read_bytes() for f in S["files"]}
    assert oku(a) == oku(b) and {k: v for k, v in b.items() if k not in ("files", "motor7g")} == {k: v for k, v in a.items() if k != "files"}


@pytest.fixture
def ag(tmp_path, monkeypatch):
    """`arsiv` gerçek hâliyle çalışır: plan, dizin okuma, ileti seçimi, küp, haftalık alan, dünya kaydı. Yalnız sunucu yanıtı ve GRIB çözümü YAPAY'dır; değer iletinin adresinden türer."""
    import contextlib
    from datetime import timedelta, timezone
    from types import SimpleNamespace
    from zlib import crc32

    import numpy as np

    from havadrm import net
    from havadrm.analysis import anomali
    from havadrm.sources import arsiv
    d0 = datetime.fromisoformat(G1).replace(tzinfo=timezone.utc)
    monkeypatch.setenv("HAVADRM_SIMDI", f"{G1}T05:45:00+00:00")
    K = {"ecmwf_ifs025": [(d0 - timedelta(hours=12 * k), 360) for k in (1, 2, 3)], "gfs05": [(d0 - timedelta(hours=6 * k), 840 if (4 - k) % 4 == 0 else 384) for k in range(1, 9)]}
    monkeypatch.setattr(arsiv, "runs", lambda model, *a: K[model])
    dunya, klasor = anomali.points()[::500], []
    monkeypatch.setattr(anomali, "points", lambda: dunya)

    def get(url, aralik=None, head=False):
        if head:
            return None if url.endswith((".idx", ".index")) else SimpleNamespace(headers={"content-length": "100000"})
        if url.endswith(".idx"):
            return SimpleNamespace(text="\n".join(f"{i}:{100 * i}:d=0:{a}:{b}:" for i, (a, b) in enumerate((arsiv.GE_FIELD | arsiv.GE_EK).values(), 1)))
        if url.endswith(".index"):
            return SimpleNamespace(text="\n".join(json.dumps({"param": a, "levtype": "pl" if d else "sfc", "type": "pf", "number": m, "_offset": 1000 * m + i, "_length": 1} | ({"levelist": d} if d else {})) for m in range(1, 22) for i, (a, d) in enumerate((arsiv.EC_FIELD | arsiv.EC_EK).values())))
        a, b = aralik
        return SimpleNamespace(content=b"".join(bytes([crc32(f"{url}{i}".encode()) % 251]) for i in range(a, b + 1)))
    monkeypatch.setattr(arsiv, "_get", get)
    monkeypatch.setattr(arsiv, "_decode", lambda b, P, *a: (b[0] + np.arange(len(P)) / 100).astype("float32"))
    monkeypatch.setattr(arsiv, "ProcessPoolExecutor", lambda *a, **k: contextlib.nullcontext())
    monkeypatch.setattr(arsiv, "_parallel", lambda ex, fn, L, *ek: [y for x in L for y in fn(x, *ek)])

    def olcu():
        klasor.append(tmp_path / f"onbellek{len(klasor)}")
        monkeypatch.setattr(net, "CACHE_DIR", klasor[-1])
        for x in ("_cube", "_parca", "_bilgi"):
            monkeypatch.setattr(arsiv, x, {})
        return {m: {f: [int(crc32(np.ascontiguousarray(a).tobytes())) for a in c[f]] for f in arsiv.MODELS[m][0]} | {"hafta": [crc32(x[1].tobytes()) if x else None for L in c[arsiv.WEEKS][1].values() for x in L]} for m in arsiv.MODELS for c in [arsiv.cube(m)]}
    return olcu


def test_dunya_acik_ve_kapaliyken_belgeler_ayni(ortam, ag, tmp_path, monkeypatch):
    """`--dunya` yalnız fazladan dosya bırakır: aynı sunucu yanıtlarıyla `gunluk35/` belgeleri bayt bayt aynıdır, klasöre yazılamasa da."""
    from havadrm.sources import arsiv
    D = tmp_path / "dunya"
    a, b = ortam(G1, {}, olcu=ag), ortam(G1, {}, olcu=ag, dunya=D)
    oku = lambda S: {f["path"]: Path(f["file_path"]).read_bytes() for f in S["files"]}
    assert set(oku(a)) == {"gunluk35/rapor", "gunluk35/gecmis", "gunluk35/takip"} and b'"hafta":[' in oku(a)["gunluk35/takip"]
    assert oku(a) == oku(b) and {k: v for k, v in a.items() if k != "files"} == {k: v for k, v in b.items() if k != "files"} and arsiv.DUNYA is None
    ad = {p.name.split("_")[0] for p in D.iterdir()}
    assert {"ecmwf", "gfs05", "dizin"} <= ad and any(p.name.endswith("_u850.npy") for p in D.iterdir())
    def dolu(*x):
        raise OSError("disk dolu")
    monkeypatch.setattr(arsiv, "dunya_yaz", dolu)
    assert oku(ortam(G1, {}, olcu=ag, dunya=tmp_path / "dunya2")) == oku(a)
