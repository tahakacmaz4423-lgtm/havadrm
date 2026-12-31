"""7K'nın tek sabahı: deftere ekleme, ikinci çalışma, atlanan ve ilk gün, durumun boyu, koşu ve mevsim seçimi, dönem adı, tohumlar. Boş kopyada çevrimdışı çalışır; tam `.cache/7k` varsa tohumlar ona karşı da sınanır."""
import json
import lzma
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import erken7k as e, olay7k as o, rapor7k as r
from havadrm.sabah35 import takip as t, tohum7k as t7

KOK = Path(__file__).parents[1]
PAKET = KOK / "havadrm/data/sabah35"
A7 = KOK / ".cache/7k"
no = lambda g: int(np.datetime64(g).astype(int))
tar = lambda g: str(np.int64(g).astype("M8[D]"))


@pytest.fixture
def c(monkeypatch):
    from araclar import sinama7k as c
    monkeypatch.chdir(KOK)
    X = json.loads(lzma.decompress((PAKET / "7k_ek_sinama.xz").read_bytes()))
    monkeypatch.setattr(c, "oynaklik", lambda: X["oynaklik"] | {"aday": X["aday"]})
    monkeypatch.setattr(c, "ayrinti", lambda H, E, b, g: {"siddet": -5.0})
    monkeypatch.setattr(c, "bilinenler", lambda G: ([kosu(G, i) for i in range(4)], []))
    return c


def kosu(G, i, olagan=.05, uye=31):
    """G'den i gün önceki yapay koşu: Türkiye'de hedefi 2027-01-20 olan belirgin bir soğuk."""
    from araclar import sinama7k as c
    D = no(G) - i
    son = 10 if i == 0 else 35
    n = np.where(np.arange(c.N)[:, None] <= son - 2, uye, 0) * np.ones((1, 5), int)
    K = np.round(n * olagan).astype(int)
    v = no("2027-01-20") - D
    for q in range(-2, 3):
        if 0 <= v + q < c.N and n[v + q, 3]:
            K[v + q, 3] = 22 - 3 * abs(q)
    ol = np.full((c.N, 5, len(o.SINIF)), olagan)
    O = {"asil": np.ones(1, bool), "ilk": np.array([v]), "siddet": np.array([-6.])}
    return {"kay": "gefs", "ad": tar(D).replace("-", "") + "00", "D": D, "son": son, "n": n, "K": {"asil": K, "kuvvetli": K // 2}, "ol": ol, "W": np.zeros((uye, c.N, 5)), "O": [O] * 5}


# --- defter ---------------------------------------------------------------------------------------------------------

def test_ilk_gun_kaydi_bugun_baslar(c):
    q = c.gun_ekle("2026-12-30")
    D = q["durum"]
    assert q["ekleme"] == "yeni" and q["onceki_gun"] is None and D["ilk_gun"] == "2026-12-30" and D["yeniden"] is None
    assert D["satir"] == len(q["satir"]) > 0 and all(json.loads(s)["yeni"] for s in q["satir"])
    assert c.zincir_denetle("", q["satir"]) == D["oz"]
    tr = [json.loads(s) for s in q["satir"] if json.loads(s)["bolge"] == "turkiye"]
    assert tr[0]["hedef"]["merkez"] == "2027-01-20" and tr[0]["durum"] == "var" and tr[0]["yeni_kosu_goruyor"] is False      # D koşusu yalnız 10. güne kadar


def test_ertesi_gun_ve_atlanan_gun_ayni_adayi_surdurur(c):
    a = c.gun_ekle("2026-12-30")
    b = c.gun_ekle("2027-01-02", json.loads(json.dumps(a["durum"])))
    k = next(x for x in b["aday"]["aday"] if x["bolge"] == "turkiye")
    assert b["onceki_gun"] == "2026-12-30" and k["ilk_gorulme"] == "2026-12-30" and not k["yeni"]
    assert [w["bilgi"] for w in k["gecmis"]] == ["2026-12-30", "2027-01-02"]      # aradaki günler uydurulmaz
    assert json.loads(b["satir"][0])["onceki"] == a["durum"]["oz"] and c.zincir_denetle(a["durum"]["oz"], b["satir"]) == b["durum"]["oz"]
    assert b["durum"]["satir"] == a["durum"]["satir"] + len(b["satir"]) and b["durum"]["ilk_gun"] == "2026-12-30"
    y = r.kayit(b["durum"], b["onceki_gun"], "2027-01-02")
    assert y["atlanan"] == 2 and "30 Aralık günündendir. Aradaki 2 gün çalışılmadı." in y["metin"][0]


def test_bozuk_kayit_ayirt_edilir(c):
    a = json.loads(json.dumps(c.gun_ekle("2026-12-31", c.gun_ekle("2026-12-30")["durum"])["durum"]))
    assert t.gecerli(a, c) and t.gecerli(t.onceki_oku("tohum"), c) and t.gecerli(json.loads(json.dumps(c.gun_ekle("2026-12-30")["durum"])), c)
    k = next(iter(a["acik"]))
    for x in ({"sema": 2}, {"gun": 5}, {"acik": None}, {"acik": {"tr": 3}}, {"gec": {k: 5}}, {"oz": None}, {"kosu": [{"ad": "x"}]}, {"once": None}, {"once": a["once"] | {"acik": []}}):
        assert not t.gecerli(a | x, c), x
    assert not t.gecerli({"sema": 1, "x": 2}, c) and not t.gecerli("x", c)


def test_ayni_sabah_iki_kez(c, monkeypatch):
    d0 = c.gun_ekle("2026-12-30")["durum"]
    a = c.gun_ekle("2026-12-31", d0)
    for bas in (a["durum"], json.loads(json.dumps(a["durum"]))):
        b = c.gun_ekle("2026-12-31", bas)
        assert b["ekleme"] == "aynı" and b["satir"] == [] and b["durum"] == bas and b["aday"] == a["aday"] and b["onceki_gun"] == "2026-12-30"
    H = [kosu("2026-12-31", i) for i in range(4)]
    H[1]["K"]["asil"][21, 3] += 3
    monkeypatch.setattr(c, "bilinenler", lambda G: (H, []))
    b = c.gun_ekle("2026-12-31", a["durum"])
    assert b["ekleme"] == "farklı" and b["satir"] == [] and b["durum"] == a["durum"] and b["aday"] != a["aday"]


def test_eski_gune_satir_eklenmez(c):
    with pytest.raises(ValueError, match="eski güne"):
        c.gun_ekle("2026-12-29", c.gun_ekle("2026-12-30")["durum"])


def test_gunu_gecen_aday_kapanir_ve_eski_kosu_iki_gun_tasinir(c):
    D = c.gun_ekle("2026-12-30")["durum"]
    q = c.gun_ekle("2027-01-01", D)
    assert [x["D"] for x in q["aday"]["eski_kosu"]] == ["2026-12-28", "2026-12-27"]
    k = c.kosu_ac(q["aday"]["eski_kosu"][0])
    x = kosu("2026-12-28", 0) | {"son": 35}
    assert k["uye"] == 31 and k["n"][:9].tolist() == x["n"][:9].tolist() and np.allclose(k["ol"][:, :5, c.J["asil"]], .05) and k["siddet"][no("2027-01-20") - no("2026-12-28"), 3] == -6
    s = c.gun_ekle("2027-01-20", q["durum"])["durum"]
    assert all(a[1] > "2027-01-20" for a in s["acik"].values()) and set(s["gec"]) == set(s["acik"])


def test_durum_altmis_kilobaytta_kalir(c):
    D = c.gun_ekle("2026-12-30")["durum"]
    k = next(iter(D["gec"]))
    w = D["gec"][k][0]
    D["gec"][k] = [w, *([[f"2026-11-{i % 30 + 1:02d}", *w[1:]] for i in range(900)]), w]
    q = c.sigdir(D)
    assert len(json.dumps(q, ensure_ascii=False, separators=(",", ":")).encode()) <= c.ENB_DURUM and q["gec"][k][0] == w == q["gec"][k][-1]


def test_bozulan_zincir_yakalanir(c):
    L = lzma.decompress((PAKET / "7k_defter.xz").read_bytes()).decode().splitlines()
    with pytest.raises(ValueError, match="bozulmuş"):
        c.zincir_denetle("", [L[0].replace('"yeni": true', '"yeni": false'), *L[1:]])
    assert c.zincir_denetle("", [*L[:-1], L[-1].replace("soguk", "sogu", 1)]) != t.onceki_oku("tohum")["oz"]      # son satırı durumdaki özet korur


def test_yeniden_yasatilan_kayit_isaretli_ve_zinciri_tam(c):
    L = lzma.decompress((PAKET / "7k_defter.xz").read_bytes()).decode().splitlines()
    D = t.onceki_oku("tohum")
    assert len(L) == D["satir"] == 113 and c.zincir_denetle("", L) == D["oz"]
    assert D["yeniden"] == ["2026-12-24", "2026-12-29"] and D["ilk_gun"] == "2026-12-24" and "Canlı kayıt değildir" in D["not"]
    b = c.gun_ekle("2026-12-30", D)["durum"]
    assert b["yeniden"] == D["yeniden"] and "sonradan yeniden hesaplandı" in r.kayit(b, "2026-12-29", "2026-12-30")["metin"][1]


# --- sabahın bağlamı ------------------------------------------------------------------------------------------------

def _npz(p, kos, yayin, gecerli=None):
    p.parent.mkdir(parents=True, exist_ok=True)
    np.savez(p, bilgi=json.dumps({"kosu": kos, "yayin": yayin}), **({"gecerli": np.array(gecerli)} if gecerli else {}))


@pytest.fixture
def canli(tmp_path, monkeypatch):
    from araclar import canli7i as cn, olay7k as ao
    from havadrm.sabah35 import gun as g
    monkeypatch.setattr(cn, "KOK", tmp_path)
    monkeypatch.setattr(ao.s7g, "KOK", tmp_path / "7g")
    k = {"gefs_d": "2026-12-30T00:00Z", "gefs": "2026-12-29T00:00Z", "ifs": "2026-12-29T12:00Z", "aifs": "2026-12-29T18:00Z"}
    monkeypatch.setattr(g, "oku", lambda gun: g.Gun(gun, "2026-12-30T05:41Z", k))
    for i, d in enumerate(("30", "29", "28", "27")):
        _npz(tmp_path / f"2026-12-30/gefs_202612{d}.npz", f"2026-12-{d}T00:00Z", ["2026-12-30T05:00Z"] * (10 if i == 0 else 35) + ["2026-12-30T06:30Z"] * (25 if i == 0 else 0))
    for m, h in (("ifs", "12"), ("aifs", "18")):
        _npz(tmp_path / f"2026-12-30/{m}.npz", k[m], "2026-12-30T01:00Z", ["2026-12-30", "2027-01-13"])
        _npz(tmp_path / f"7g/canli/{m}_20261229{h}.npz", k[m], "")
    return tmp_path


def test_kesimden_sonraki_vade_girmez(canli):
    S, eksik = t.baglam("2026-12-30")
    assert eksik == [] and S.kesim == "2026-12-30T05:41Z"
    assert [(k, a, str(d), son) for k, a, d, son in S.kosu] == [("gefs", "2026123000", "2026-12-30", 10), ("gefs", "2026122900", "2026-12-29", 35), ("gefs", "2026122800", "2026-12-28", 35), ("gefs", "2026122700", "2026-12-27", 35), ("ifs", "2026122912", "2026-12-30", 14), ("aifs", "2026122918", "2026-12-30", 14)]


def test_baska_gunun_klasoru_okunmaz(tmp_path, monkeypatch):
    """Aynı koşunun ertesi gün tamamlanmış kaydı (daha çok gün, başka değer) bu sabahın hesabına giremez; sektör kaydındaki kesim sonrası günler de silinir."""
    from araclar import canli7i as cn, olay7k as ao
    monkeypatch.setattr(ao, "UFUK", tmp_path)
    monkeypatch.setattr(ao.s7g, "KOK", tmp_path / "7g")
    def yaz(gun, son, deger):
        x = np.full((2, 35, 25, 89), np.nan, "f4")
        x[:, :son] = deger
        cn.yaz(tmp_path / f"canli/{gun}/gefs_20261230.npz", {"kosu": "2026-12-30T00:00Z"}, {a: x + (1000 if a == "msl" else 0) for a in ("z500", "t850", "msl", "u250", "yagis")})
    yaz("2026-12-30", 12, 1)
    yaz("2026-12-31", 35, 7)
    (tmp_path / "7g/canli").mkdir(parents=True)
    np.savez(tmp_path / "7g/canli/gefs_2026123000.npz", **{a: np.full((2, 36, 25, 89), 3, "f4") for a in ("u850", "v850")}, t850=np.full((2, 36, 25, 89), 275.15, "f4"))
    monkeypatch.setattr(ao, "SABAH", ao.Sabah("2026-12-30", "2026-12-30T05:41Z", tmp_path, (("gefs", "2026123000", np.datetime64("2026-12-30"), 10),)))
    assert [p.parent.name for p in ao.gefs_dosyalari("2026123000")] == ["2026-12-30"]
    X = ao.canli_oku("gefs", "2026123000")
    for a in ("z500", "t850", "msl", "yagis", "u850"):
        assert np.isfinite(X[a][:, 1:11]).all() and np.isnan(X[a][:, 11:]).all() and np.nanmax(X[a] - (1000 if a == "msl" else 0)) <= 3
    monkeypatch.setattr(ao, "SABAH", None)                               # araştırma günlerinde bütün klasörler görülür
    assert len(ao.gefs_dosyalari("2026123000")) == 2


def test_eksik_kosu_yerine_baskasi_konmaz(canli):
    _npz(canli / "2026-12-30/ifs.npz", "2026-12-29T00:00Z", "2026-12-29T08:00Z", ["2026-12-29", "2027-01-12"])
    (canli / "2026-12-30/gefs_20261228.npz").unlink()
    _npz(canli / "2026-12-30/gefs_20261230.npz", "2026-12-30T00:00Z", ["2026-12-30T06:30Z"] * 35)
    S, eksik = t.baglam("2026-12-30")
    assert [q[:2] for q in S.kosu] == [("gefs", "2026122900"), ("gefs", "2026122700"), ("aifs", "2026122918")]
    assert [q["neden"] for q in eksik] == ["kesimde yayımlanmamıştı", "bu sabah yok", "inen koşu günün kaydındaki koşu değil"]


def test_gefs_yoksa_adim_kapanir(canli):
    for p in canli.glob("2026-12-30/gefs_*"):
        p.unlink()
    with pytest.raises(t.Kapali, match="elde değil"):
        t.baglam("2026-12-30")


@pytest.mark.parametrize("gun, neden", [("2026-07-15", "ekim–nisan"), ("2025-12-30", "normalleri"), ("2027-12-30", "normalleri"), ("2026-10-01", "geçmiş koşu"), ("2027-04-15", "geçmiş koşu"), ("2026-10-20", None), ("2026-12-30", None), ("2027-03-15", None)])
def test_mevsim(gun, neden, tmp_path, monkeypatch):
    (tmp_path / ".cache/7k").mkdir(parents=True)
    (tmp_path / "havadrm").symlink_to(KOK / "havadrm")
    t7._olay_ac(PAKET / "7k_olay_gefsr.xz", tmp_path / ".cache/7k/olay_gefsr.npz")
    monkeypatch.chdir(tmp_path)
    if neden:
        with pytest.raises(t.Kapali, match=neden):
            t.mevsim(gun)
    else:
        t.mevsim(gun)


def test_kapali_adim_hata_degildir(tmp_path, monkeypatch):
    monkeypatch.setattr(t, "mevsim", lambda g: (_ for _ in ()).throw(t.Kapali("neden")))
    D = {"sema": 1, "gun": "2027-04-14"}
    J = t.calistir("2027-05-01", tmp_path, D)
    assert J["adim"]["durum"] == "yok" and J["adim"]["neden"] == "neden" and J["durum"] == D and J["defter"] is None
    assert json.loads((tmp_path / "2027-05-01/y7k.json").read_text(encoding="utf-8"))["durum"] == D


@pytest.mark.parametrize("gun, ad", [("2026-12-28", "14 Ocak–1 Şubat"), ("2026-12-29", "15 Ocak–2 Şubat"), ("2027-01-14", "15 Ocak–2 Şubat"), ("2027-01-15", "1–19 Şubat"), ("2027-02-20", "9–27 Mart")])
def test_donem_adi_tarihten_turer(gun, ad, monkeypatch):
    from araclar import olay7k as ao, yol7k as d
    monkeypatch.setattr(ao, "SABAH", ao.Sabah(gun, f"{gun}T05:41Z", KOK, ()))
    (a, ilk, son), = d.ana_donem(gun)
    assert a == ad and 1 <= no(ilk) - no(gun) and no(son) - no(gun) <= 35


# --- metin ----------------------------------------------------------------------------------------------------------

def test_motor_metni_denetimsiz_de_yazilir():
    m = json.loads((KOK / "havadrm/analysis/denetim7k.json").read_text(encoding="utf-8")) | {"canli_uye": {}, "deniz_canli": {}}
    st = {"gefs": "2026-12-30T05:41Z", "ecmwf": "2026-12-29T20:22Z", "sayfa": "2026-12-30T05:41Z", "son": 11}
    q = r.motor(m, "2026-12-30", [27, 61], st)
    assert "11. güne kadar" in q["uye"][0] and "daha yayımlanmamıştı" in q["uye"][0] and q["deniz"] == [] and q["eksik"] == ["üye denetimi", "deniz denetimi"]
    assert "kullanılmadı" in r.motor(m, "2026-12-30", [], st | {"son": 0})["uye"][0]


def test_deniz_metni_aralik_icinde():
    z = {"deniz": {"boy": 1.8, "en_buyuk": 2.36}, "girdi": [], "satir": []}
    L = r.deniz(z, "2027-02-10", "Son cümle.")
    assert "aralığın içindedir" in L[0] and "olduğu gibi" in L[0] and len(L) == 2


def test_yakinlasan_adayin_payi_yazilmaz():
    q = r.yakinlasan({"kimlik": "tr-0501a", "bolge": "turkiye", "hedef": {"merkez": "2027-01-05", "ilk": "2027-01-03", "son": "2027-01-07"}, "ilk_gorulme": "2026-12-25", "vade": 6})
    assert "3–7 Ocak" in q["metin"] and "25 Aralık'tan beri" in q["metin"] and "pay" not in q


# --- tohumlar -------------------------------------------------------------------------------------------------------

def test_sikistirma_kayipsiz_ve_adimli():
    x = np.random.default_rng(0).normal(0, 12, (40, 6, 5)).astype("f4")
    x[3, 2] = np.nan
    for eksen in (0, 1):
        assert np.array_equal(t7._ac(t7._sik(x, 0, eksen), 0, eksen), x, equal_nan=True)
        assert np.nanmax(np.abs(t7._ac(t7._sik(x, .001, eksen), .001, eksen) - x)) < .00051


def test_her_tohum_acilir_ve_boyu_makul(tmp_path):
    assert sum((PAKET / q.dosya).stat().st_size for q in t7.DOSYA) < 12e6
    for q in t7.DOSYA:
        h = tmp_path / Path(q.hedef).name
        q.ac(PAKET / q.dosya, h)
        if h.suffix == ".npz":
            with np.load(h) as z:
                assert all(z[a].size for a in z.files), q.dosya
        elif h.suffix == ".json":
            assert json.loads(h.read_text(encoding="utf-8"))


@pytest.mark.skipif(not (A7 / "seri_gefsr.npz").exists() or not (A7 / "defter.jsonl").exists(), reason="7K arşivi yok")
def test_tohum_tam_dosyaya_uyar(tmp_path):
    for q in t7.DOSYA:
        if not q.hedef.startswith("7k/") or not q.hedef.endswith(".npz"):
            continue
        q.ac(PAKET / q.dosya, h := tmp_path / Path(q.hedef).name)
        with np.load(h) as b, np.load(KOK / ".cache" / q.hedef) as a:
            for k in b.files:
                if k.startswith("o_") or k == "blok_pay" or a[k].shape != b[k].shape:
                    continue
                x, y = a[k], b[k]
                if k == "p_soguk":
                    x, y = x[..., :5], y[..., :5]
                    assert np.array_equal(np.where(x > 1000, 1001, x), y), q.hedef
                elif x.dtype.kind == "f":
                    m = np.isfinite(y)
                    kayipsiz = "ecr" not in q.hedef or k == "pay"
                    enb = 0 if k in ("t850", "pay") and kayipsiz or "seri" not in q.hedef else .0051 if k == "oluk" else .00051
                    assert not m.any() or np.abs(x[m] - y[m]).max() <= enb, (q.hedef, k)
                else:
                    assert np.array_equal(x, y), (q.hedef, k)
