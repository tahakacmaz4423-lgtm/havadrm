"""7L paketleyici: belge ve bütçe sınırları, düşen katmanların nedeni, okunan karelerin kaynağa yakınlığı. Küçük yapay gün; ağ kullanmaz."""
from __future__ import annotations

import json

import numpy as np
import pytest

from havadrm.analysis import harita_paket as hp
from havadrm.sabah35 import paket

SAAT = [0, 6, 12, 24, 36, 48, 72]
S = "20261230-0541"


def alan(iz, saat, orta, genlik, faz=0.):
    la, lo = hp.dugum(iz)
    return np.stack([orta + genlik * np.sin(np.radians(lo * 6 + h + faz))[None] * np.cos(np.radians(la * 7))[:, None] for h in saat])


@pytest.fixture(scope="module")
def gun(tmp_path_factory):
    d = tmp_path_factory.mktemp("harita") / "2026-12-30"
    A, rng = {}, np.random.default_rng(1)
    ekle = lambda u, a, izler, **k: A.__setitem__(f"{u}/{a}", hp.yaz(d, u, a, izler, **k))
    for n, u in enumerate(("ifs", "gfs")):
        for a, o, g in (("msl", 1012, 14), ("t850", -2, 12), ("z500", 5500, 200), ("u250", 20, 25), ("v250", 0, 25), ("z250", 10400, 300), ("t500", -25, 10), ("w700", 0, 1)):
            ekle(u, a, {"g": (SAAT, alan("g", SAAT, o, g, 9 * n))} | ({"y": (SAAT, alan("y", SAAT, o, g, 9 * n))} if a in ("msl", "t850") else {}))
        yag = np.maximum(np.cumsum(np.maximum(alan("g", SAAT, -4, 9), 0), 0), 0)
        ekle(u, "tp", {"g": (SAAT, yag)}, kaynak="ham")
        kar = np.maximum(alan("g", SAAT, 5, 30), 0)
        kar[:, :40, :60] = np.nan
        ekle(u, "kar", {"g": (SAAT, kar)})
    G = [24 * i for i in range(1, 13)]
    z = alan("k", G, 5450, 180)
    ekle("yz", "z500", {"k": (G, z)})
    y2 = z.copy()
    y2[6:8] += alan("k", G[6:8], 5, 20)
    ekle("yj", "z500", {"k": (G, y2)})
    N = alan("b", G, -5, 9)
    for i, u in enumerate(("ye-tr-0105", "ye-tr-0105-2912")):
        f = alan("b", G, i, 5, 40 * i)
        ekle(u, "t850n", {"b": (G, f)})
        ekle(u, "t850", {"b": (G, np.round(N, 1) + np.round(f / hp.olcek("t850n")) * hp.olcek("t850n"))})
    urun = {u: {"ad": u, "tur": t} for u, t in (("ifs", "tek"), ("gfs", "tek"), ("yz", "yz"), ("yj", "yz"), ("ye-tr-0105", "ye"), ("ye-tr-0105-2912", "ye"))}
    hp.ekle(d, urun, A, [{"urun": "gfs", "alan": "sf", "neden": "Kaynak bu sabah yayımlamadı"}], gun="2026-12-30", kesim="2026-12-30T05:41:00Z")
    m = {str(h): [["A", 990 + h, 50, 10]] for h in SAAT}
    (d / "olgu.json").write_text(json.dumps({"sema": 1, "merkez": {"ifs": {"msl": m}}, "jet": {"ifs": {"6": 1, "24": 2}}}), encoding="utf-8")
    (d / "yz.json").write_text(json.dumps({"sema": 1, "metin": "çığ " + "".join(map(chr, rng.integers(0x4E00, 0x9FFF, 90_000)))}), encoding="utf-8")
    return d


def oku(cikti):
    i = json.loads((cikti / "gunluk35/isaret.json").read_text(encoding="utf-8"))
    belge = lambda n: json.loads((cikti / i["taban"] / f"{n}.json").read_text(encoding="utf-8"))
    return i, belge, paket.meta(belge, i, "katalog")


def ornek(v, G, la, lo):
    """Görünen ızgaradan verilen düğümlere doğrusal ara değer."""
    y, x = (G["la"] - la) / G["d"], (lo - G["lo"]) / G["d"]
    j, i = (np.clip(np.floor(t + 1e-9).astype(int), 0, n - 2) for t, n in ((y, G["ny"]), (x, G["nx"])))
    b, a = (y - j)[:, None], (x - i)[None]
    al = lambda p, q: v[:, j + p][:, :, i + q]
    return (al(0, 0) * (1 - a) + al(0, 1) * a) * (1 - b) + (al(1, 0) * (1 - a) + al(1, 1) * a) * b


@pytest.fixture(scope="module")
def tam(gun, tmp_path_factory):
    c = tmp_path_factory.mktemp("cikti")
    o = paket.yaz(gun, c, S, isci=1)
    return c, o


def test_belge_sinirlari_ve_isaret(tam, gun):
    c, o = tam
    i, belge, K = oku(c)
    D = sorted((c / i["taban"]).glob("*.json"))
    assert [p.stem for p in D] == [f"{n:02d}" for n in range(i["n"])] and i["n"] <= paket.ADET
    assert max(p.stat().st_size for p in D) <= paket.BELGE and sum(p.stat().st_size for p in D) == i["bayt"] == o["bayt"]
    assert (i["sema"], i["gun"], i["surum"], i["taban"]) == (1, "2026-12-30", S, f"gunluk35/harita/{S}/")
    assert all(belge(p.stem)["surum"] == S and belge(p.stem)["sema"] == 1 for p in D)
    assert len(i["meta"]["yz"]) > 1 and paket.meta(belge, i, "yz") == json.loads((gun / "yz.json").read_text(encoding="utf-8"))
    assert "ye" not in i["meta"]


def test_katalog_yeri_dogru_kareler_kaynaga_yakin(tam, gun):
    c, _ = tam
    _, belge, K = oku(c)
    for ad, x in K["alan"].items():
        for iz in set(hp.IZGARA) & set(x):
            for (n, b, boy, s), k in zip(x[iz]["p"], np.cumsum([0] + [p[0] for p in x[iz]["p"]])):
                p = belge(b)["L"][s]
                assert p["iz"] == iz and p["saat"] == x[iz]["saat"][k:k + n] or ad.startswith("yj/")
                assert boy == len(json.dumps(p, separators=(",", ":")))
    for ad, kaynak, iz, sinir in (("ifs/msl", "g", "k", .4), ("gfs/t850", "y", "y", .4), ("ifs/u250", "g", "k", 1.6), ("yj/z500", "k", "c", 1.5)):
        saat, v, G = paket.ac(c, ad, iz)
        s0, a = hp.oku(gun, ad, kaynak)
        v = ornek(v, G, *hp.dugum(kaynak))
        for n, h in enumerate(saat):
            assert np.nanmax(np.abs(v[n] - a[list(s0).index(h)])) <= sinir, (ad, h)


def test_eksik_yer_eksik_kalir(tam, gun):
    _, v, _ = paket.ac(tam[0], "ifs/kar", "g")
    assert np.isnan(v[:, :40, :60]).all() and np.isfinite(v[:, 40:, 60:]).all() and v[:, 40:].min() >= 0


def test_alti_saatlik_kare_ve_olgusu_tasinmaz(tam):
    i, belge, K = oku(tam[0])
    O = paket.meta(belge, i, "olgu")
    assert K["alan"]["ifs/msl"]["k"]["saat"] == [0, 12, 24, 36, 48, 72]
    assert set(O["merkez"]["ifs"]["msl"]) == {"0", "12", "24", "36", "48", "72"} and O["jet"]["ifs"] == {"24": 2}
    assert O["merkez"]["ifs"]["msl"]["24"] == [["A", 1014, 50, 10]]


def test_ayni_kareler_bir_kez_yazilir(tam):
    _, _, K = oku(tam[0])
    ayri = [sum(p[2] for p in K["alan"][f"{u}/z500"]["c"]["p"] if (u == "yz") or p[1:] not in [q[1:] for q in K["alan"]["yz/z500"]["c"]["p"]]) for u in ("yz", "yj")]
    assert ayri[1] < .4 * ayri[0]
    s, a, _ = paket.ac(tam[0], "yz/z500", "c")
    _, b, _ = paket.ac(tam[0], "yj/z500", "c")
    f = np.abs(a - b).max((1, 2)) > 1.5
    assert [h for h, x in zip(s, f) if x] == [168, 192]


def test_ortak_normal_bir_kez_saklanir_mutlak_deger_bulunur(tam, gun):
    _, _, K = oku(tam[0])
    assert not [a for a in K["alan"] if a.startswith("ye-") and a.endswith("/t850")] and f"{paket.NORMAL}/t850" in K["alan"]
    s, n, _ = paket.ac(tam[0], f"{paket.NORMAL}/t850", "b")
    for u in ("ye-tr-0105", "ye-tr-0105-2912"):
        _, f, _ = paket.ac(tam[0], f"{u}/t850n", "b")
        _, m = hp.oku(gun, f"{u}/t850", "b")
        assert np.abs((n + f)[:, ::4, ::4] - m).max() <= .5


def test_butce_onem_sirasiyla_duser_nedeni_yazilir(tam, gun, tmp_path):
    o = tam[1]
    sinir = o["bayt"] - 20_000
    p = paket.yaz(gun, tmp_path, S, butce=sinir, isci=1)
    i, _, K = oku(tmp_path)
    assert p["bayt"] <= sinir < o["bayt"]
    X = {(x["urun"], x["alan"]): x for x in K["eksik"] if "saat" not in x}
    assert ("ifs", "w700") in X and X["ifs", "w700"]["neden"] == paket.YER_YOK and X["ifs", "w700"]["yer"]
    assert X["gfs", "sf"]["neden"] == "Kaynak bu sabah yayımlamadı"
    assert {"ifs/msl", "ifs/t850", "ifs/z500", "gfs/msl"} <= set(K["alan"])
    assert not {f"{u}/{a}" for u, a in X} & set(K["alan"])


def test_adet_siniri(gun, tmp_path, monkeypatch):
    monkeypatch.setattr(paket, "BELGE", 45_000)
    n = paket.yaz(gun, tmp_path / "a", S, isci=1)["n"]
    p = paket.yaz(gun, tmp_path / "b", S, adet=n - 1, isci=1)
    assert p["n"] <= n - 1 and p["eksik"] and max(p["belge"].values()) <= 45_000


def test_bozuk_dosya_gunu_dusurmez(gun, tmp_path):
    import shutil
    d = tmp_path / "2026-12-30"
    shutil.copytree(gun, d)
    K = hp.katalog_oku(d)
    (d / K["alan"]["gfs/z500"]["g"]["p"][0][1]).write_text("{", encoding="utf-8")
    paket.yaz(d, tmp_path / "c", S, isci=1)
    _, _, K = oku(tmp_path / "c")
    assert "gfs/z500" not in K["alan"] and "ifs/z500" in K["alan"]
    assert [x["neden"] for x in K["eksik"] if (x["urun"], x["alan"]) == ("gfs", "z500")] == [paket.OKUNMADI]


def test_surum_adi_ve_bos_klasor(gun, tmp_path):
    with pytest.raises(ValueError):
        paket.paketle(gun, "../kacak")
    with pytest.raises((SystemExit, OSError, ValueError)):
        paket.paketle(tmp_path, S)
