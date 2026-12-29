"""7J ekranının Python tarafı: normal dönemi eşitleme komutu ve önizlemenin boyut sınırı. Ağ ve arşiv istemez."""
import json

import numpy as np
import pytest

from araclar import harita_iklim as hi, onizleme7i as oz
from havadrm.analysis import durum7i as d7, harita_alan as ha, harita_paket as hp

NG, NK = (141, 331), (71, 166)


def gun_kur(k, gun, saat=(0, 6, 12, 18, 24, 30, 36)):
    rng = np.random.default_rng(1)
    U = {"ifs": {"ad": "ECMWF IFS", "tur": "tek", "kosu": f"{gun}T00:00Z"}, "yz": {"ad": "Yapay zekâ", "tur": "yz"}, "yj": {"ad": "Yeni motor", "tur": "yz"}, "s-1-a": {"ad": "A", "tur": "senaryo"}}
    x = lambda n, b: np.round(rng.normal(0, 5, (len(saat), *b)) * 0 + np.arange(b[1]) * .2 + np.arange(b[0])[:, None] + n, 1)
    A = {f"ifs/{a}": hp.yaz(k, "ifs", a, {"g": (saat, x(i, NG)), **({"y": (saat, np.zeros((len(saat), 81, 161)))} if a == "t850" else {})}, "ham", .1) for i, a in enumerate(("t850", "t500", "tp", "pv300"))}
    A |= {f"{u}/t850n": hp.yaz(k, u, "t850n", {"b": ([414], np.ones((1, 25, 67)))}, "ham", .1) for u in ("yz", "yj")} | {"s-1-a/t850": hp.yaz(k, "s-1-a", "t850", {"k": (saat, x(3, NK))}, "ham", .1)}
    hp.ekle(k, U, A, gun=gun)
    return hp.katalog_oku(k)


def test_ornek_gun_inceltilir_degerler_ayni_kalir(tmp_path):
    k = tmp_path / "2026-12-27"
    K0 = gun_kur(k, k.name)
    K = oz.hafiflet(k, tmp_path / "g", 1)
    saat = lambda K, ad, iz="k": K["alan"][ad][iz]["saat"]
    assert saat(K, "ifs/t850") == [0, 6, 12, 18, 24, 30, 36] == saat(K, "ifs/tp") and saat(K, "ifs/t500") == [0, 12, 24, 36] and saat(K, "ifs/pv300") == [0, 24]
    assert "y" not in K["alan"]["ifs/t850"] and "g" not in K["alan"]["ifs/t850"] and K["alan"]["yj/t850n"] == K0["alan"]["yj/t850n"] and K["alan"]["s-1-a/t850"] == K0["alan"]["s-1-a/t850"]
    tam, ince = hp.oku(k, "ifs/t500", "g", K0)[1], hp.oku(tmp_path / "g", "ifs/t500", "k", K)[1]
    assert np.array_equal(ince, tam[::2, ::2, ::2])                                        # 1° düğümleri ham değerdir, ortalama değil
    K2 = oz.hafiflet(k, tmp_path / "g2", 2)
    assert saat(K2, "ifs/t850") == [0, 12, 24, 36] and saat(K2, "ifs/tp") == [0, 6, 12, 18, 24, 30, 36]      # yağış farkları tam kareden hesaplanır
    assert oz.boy(K2) < oz.boy(K) < oz.boy(K0)


def test_onizleme_sinirda_kalir_ana_gun_tam_kalir(tmp_path, monkeypatch):
    for g in ("2026-12-29", "2026-12-27"):
        gun_kur(tmp_path / "h" / g, g)
        (tmp_path / "h" / g / "yj.json").write_text('{"sema":1}')
    monkeypatch.setattr(oz, "sayfa", lambda g: "<html>")
    c = tmp_path / "c"
    oz.yaz(tmp_path / "h", c)
    A, B = (json.loads((c / "h" / g / "katalog.json").read_text())["alan"] for g in ("2026-12-29", "2026-12-27"))
    assert "g" in A["ifs/t500"] and "y" in A["ifs/t850"] and "k" in B["ifs/t500"] and (c / "h" / "2026-12-29" / "yj.json").exists() and not list(c.glob("gecici*"))
    assert sum(f.stat().st_size for f in c.rglob("*") if f.is_file()) <= oz.SINIR <= 255_000_000 < 256 * 2 ** 20
    monkeypatch.setattr(oz, "SINIR", 1000)
    with pytest.raises(SystemExit):
        oz.yaz(tmp_path / "h", tmp_path / "c2")


def test_sayfa_yeni_bolumu_ve_kaba_gunleri_tasir():
    m = oz.sayfa(["2026-12-29", "2026-12-27", "2026-11-26"])
    assert "const HMJ" in m and m.index("const HMJ") < m.index("const HM =") and "27 Aralık ve 26 Kasım daha kaba" in m


def test_normal_donemi_esitlenir_ve_tekrar_calisinca_degismez(tmp_path, monkeypatch):
    k, S = tmp_path / "2026-12-29", (0, 24)
    normal = {"z500": 5500., "t850": 1., "msl": 1016., "t2": 5.}
    monkeypatch.setattr(ha, "iklim", lambda ad, t: np.full((48, 111), normal[ad]))
    A = {f"iklim/{a}": hp.yaz(k, "iklim", a, {"c": (S, np.full((2, 48, 111), v))}, "ham") for a, v in normal.items()}
    hp.ekle(k, {"iklim": {"ad": "ERA5 1990–2019", "tur": "iklim"}}, A, gun=k.name)
    F = {a: np.zeros((5, len(d7.NLA), len(d7.NLO))) for a in hi.ESIT}
    for a, v in (("z500", 7.), ("t850", .5), ("msl", -.4)):
        F[a][0] = v
    r = hi.donem(k, F)
    assert r["z500"] == pytest.approx([7, 7]) and r["msl"] == pytest.approx([-.4, -.4])
    K, once = hp.katalog_oku(k), {p.name: p.read_bytes() for p in (k / "iklim").iterdir()}
    assert {a: K["alan"][f"iklim/{a}"]["donem"] for a in normal} == {"z500": "1991–2020", "t850": "1991–2020", "msl": "1991–2020", "t2": "1990–2019"}
    assert np.allclose(hp.oku(k, "iklim/t850", "c", K)[1], 1.5, atol=.051) and np.allclose(hp.oku(k, "iklim/t2", "c", K)[1], 5, atol=.11)
    hi.donem(k, F)
    assert once == {p.name: p.read_bytes() for p in (k / "iklim").iterdir()}                 # fark iki kez eklenmez
    with pytest.raises(SystemExit):
        hi.fark_al(F, "t850", "2026-07-01", np.array([40.]), np.array([29.]))


def test_komsu_donem_geri_gelmez():
    """Ekranda komşu dönemin başarısını veren eski eşleme kalmamıştır."""
    js = (oz.U / "hm_yz.js").read_text(encoding="utf-8")
    assert 'g < 20 ? "h3"' not in js and "Z.vade" not in (oz.U / "hm_yorum.js").read_text(encoding="utf-8")


def test_normal_mevsim_disina_tasan_gunde_oldugu_gibi_kalir(tmp_path, monkeypatch):
    """Nisan'daki bir günün 35 günü 15 mayısı aşar: komut yarıda durmaz, hiçbir dosyaya dokunmaz."""
    k, S = tmp_path / "2027-04-20", (0, 24 * 34)
    A = {f"iklim/{a}": hp.yaz(k, "iklim", a, {"c": (S, np.full((2, 48, 111), 5.))}, "ham", None) for a in hi.ESIT}
    hp.ekle(k, {"iklim": {"ad": "ERA5 normali", "tur": "iklim"}}, A, gun=k.name)
    monkeypatch.setattr(hi, "donem_farki", lambda *a: pytest.fail("arşiv açılmamalı"))
    once = {f: f.read_bytes() for f in k.rglob("*") if f.is_file()}
    assert hi.donem(k) == {} and once == {f: f.read_bytes() for f in k.rglob("*") if f.is_file()}
    assert hi.mevsimde("2027-05-15") and hi.mevsimde("2026-10-01") and not hi.mevsimde("2027-05-16") and not hi.mevsimde("2026-09-30")
