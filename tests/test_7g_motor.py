"""7G deneysel motoru: fizik işaretleri, yol sınıfları, ayrışma sınaması, sızıntısızlık, eksik veri, kapalı seçenek. Yapay alanlar işaret ve kural içindir; gerçek örnekler en sonda."""
import ast
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from havadrm import gunluk35_yayin, motor7g_sabah
from havadrm.analysis import alan7g as al, fizik7g as f, motor7g, senaryo7g as sn
from havadrm.sources import arsiv, ek7g

KOK = Path(__file__).parents[1]
LAT, LON = np.meshgrid(f.LA, f.LO, indexing="ij")


def alan(u=0.0, v=0.0, t=None, z=None, gun=6, uye=1):
    """Durağan yapay alan [üye, gün, enlem, boylam]."""
    y = lambda x: np.broadcast_to(np.asarray(x, "float32"), (uye, gun, *LAT.shape)).copy()
    return {"u850": y(u), "v850": y(v), "t850": y(-.5 * LAT if t is None else t), "z500": y(5500 - 10 * (LAT - 45) if z is None else z)}


# --- fizik ------------------------------------------------------------------------------------------------

def test_tasinim_isareti_ve_buyuklugu():
    """Kuzeyden 10 m/s, kuzeye doğru derecede 0,5 °C soğuma: 24 saatte 864 km ≈ 7,8° enlem ≈ −3,9 °C."""
    X = alan(v=-10)
    T = f.tasinim(X["t850"], X["u850"], X["v850"])
    i, j = list(f.LA).index(40), list(f.LO).index(30)
    assert T[0, 0, i, j] == pytest.approx(-3.9, abs=.15)
    assert f.tasinim(X["t850"], X["u850"], -X["v850"])[0, 0, i, j] == pytest.approx(3.9, abs=.15)


@pytest.mark.parametrize("u, v, dla, dlo", [(0, -10, 7.8, 0), (10, 0, 0, -10.2)])
def test_yorunge_ruzgarin_geldigi_yere_gider(u, v, dla, dlo):
    X = alan(u, v)
    P = f.yorunge(X["u850"], X["v850"], np.array([3]), np.array([0]), saat=(24,))
    la0, lo0 = np.array(f.BASLA).T
    assert np.allclose(P[0, :, 0, 0] - la0, dla, atol=.4) and np.allclose(P[0, :, 0, 1] - lo0, dlo, atol=.5)


def test_yorunge_zamanla_degisen_ruzgari_kullanir():
    """Son gün kuzeyden, önceki gün batıdan: 48 saat önceki yer hem kuzeyde hem batıdadır; tek anın rüzgârı bunu veremez."""
    X = alan(gun=4)
    X["v850"][:, 3], X["v850"][:, 2], X["u850"][:, 1] = -12, -6, 15
    P = f.yorunge(X["u850"], X["v850"], np.array([3]), np.array([0]), saat=(24, 48))[0].mean(0)
    assert P[0, 0] > f.IST[0] + 4 and P[1, 1] < P[0, 1] - 4


def test_jet_gercek_ruzgarin_en_hizli_enlemi():
    X = {"u": np.zeros((1, 2, *LAT.shape), "float32"), "v": np.zeros((1, 2, *LAT.shape), "float32")}
    X["u"][:] = 60 * np.exp(-((LAT - 35) / 5) ** 2) + 35 * np.exp(-((LAT - 60) / 5) ** 2)
    J = f.jet(X["u"], X["v"])
    assert J["guney"][0, 0, 0] == pytest.approx(35, abs=2.5) and J["guney"][0, 0, 1] == pytest.approx(60, abs=3)
    assert J["kuzey"][0, 0, 0] == pytest.approx(60, abs=2.5) and J["kuzey"][0, 0, 1] == pytest.approx(35, abs=3)


def test_blok_olayi_bes_gun_ve_hareket():
    B = np.zeros((10, len(f.LO)), bool)
    for g in range(6):
        i = list(f.LO).index(10 + 2.5 * g)
        B[g, i - 3:i + 4] = True
    e, = f.blok_olaylari(B)
    assert (e["ilk"], e["son"]) == (0, 5) and e["hareket"] == pytest.approx(2.5, abs=.3)
    B[4] = False
    assert f.blok_olaylari(B) == []


def test_rota_iki_kanit_ister():
    r = f.rota
    assert r({"yorunge": "karadeniz", "tasinim": "karadeniz", "kapi": None}) == "karadeniz"
    assert r({"yorunge": "balkan", "tasinim": None, "kapi": None}) == "belirsiz"
    assert r({"yorunge": "karadeniz", "tasinim": "balkan", "kapi": "karadeniz"}) == "karma"
    assert r({"yorunge": None, "tasinim": None, "kapi": None}) == "belirsiz"


# --- kayıt ve gruplar ----------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def K():
    return al.oku(KOK / "ornek/motor7g/2026-11-26.alan7g.npz")


def test_rastgele_gruplar_ayri_cikmaz(K):
    """Üyeler rastgele iki gruba ayrılınca "ayıran ölçü" bulunma sıklığı en çok %5 (iki standart hata payıyla)."""
    r, n, var = np.random.default_rng(3), 120, 0
    R0 = sn.gruplar(K, "2026-12-03", "2026-12-09")
    for _ in range(n):
        R = {}
        for ad, q in R0.items():
            U = list(r.permutation(K["bilgi"]["urun"][ad]["uye"]))
            R[ad] = {"n": len(U), "w": q["w"], "tur": {"karadeniz": U[:len(U) // 3], "yok": U[len(U) // 3:]}}
        var += bool(sn.karsilastir(K, R, ("karadeniz",), ("yok",))["olcu"])
    assert var / n <= .05 + 2 * (.05 * .95 / n) ** .5


def test_gercek_ayrisma_yakalanir(K):
    R = sn.gruplar(K, "2026-12-03", "2026-12-09")
    bitis = sn.oncu_bitis(K, R)
    for ad, q in R.items():
        x = sn.oncu(K, ad, bitis)["oluk_guc"]
        s = np.argsort(x)
        no = np.array(K["bilgi"]["urun"][ad]["uye"])
        q["tur"] = {"karadeniz": list(no[s[len(s) // 2:]]), "yok": list(no[s[:len(s) // 2]])}
    L = sn.karsilastir(K, R, ("karadeniz",), ("yok",))["olcu"]
    assert L and "oluk_guc" in {o["k"] for o in L} and next(o for o in L if o["k"] == "oluk_guc")["fark"] > 0


def test_gruplar_uyeyi_zorla_yerlestirmez(K):
    R = sn.gruplar(K, "2026-11-29", "2026-12-08")
    for r in R.values():
        assert sum(map(len, r["tur"].values())) == r["n"] and set(r["tur"]) <= set(sn.AD)
        for t, L in r["tur"].items():
            for m in L:
                E = r["uye"][m]["kanit"]
                assert t not in f.YOL or sum(e == t for e in E.values()) >= 2 and not {e for e in E.values() if e} - {t}


def test_aifs_ve_ifs_tek_kurum(K):
    assert sn.denk(K, {"gefs": 1.0, "ifs": 0.0, "aifs": 0.0}) == .5 and sn.denk(K, {"gefs": 1.0, "ifs": 0.0, "aifs": 1.0}) == .75


def test_gem_destekleyicidir_paya_girmez(K, monkeypatch):
    from havadrm import net
    T = [f"2026-11-{d}T{h}" for d in range(26, 31) for h in ("00:00", "12:00")]

    def sahte(url, p, **_):
        assert "wind" not in p["hourly"] and p["end_date"] == "2026-12-10"
        return [{"hourly": {"time": T} | {f"{a}{'' if m == 0 else f'_member{m:02d}'}": [v] * 10 for a, v in (("geopotential_height_500hPa", 5400.0), ("temperature_850hPa", -9.0)) for m in range(21)}} for _ in range(5)]
    monkeypatch.setattr(net, "fetch_json", sahte)
    M = al.gem_olcu(ek7g.gem("2026-11-26"), "2026-11-26")
    assert M["ist"].shape == (21, 15) and np.isfinite(M["ist"][:, :5]).all() and np.isnan(M["ist"][:, 5:]).all()
    assert motor7g.gem_pay(M, "2026-11-27", "2026-11-30") == {"duzen": [21, 21], "soguk": [21, 21]} and motor7g.gem_pay(M, "2026-11-27", "2026-12-03") is None
    a, b = motor7g.analiz(None, None, K)[0], motor7g.analiz(None, None, K, None, M)[0]
    assert [h["olasilik"] for h in a["haftalar"]] == [h["olasilik"] for h in b["haftalar"]] and "gem" not in K["bilgi"]["urun"]


def test_kaydin_disi_doldurulmaz(K):
    son = max(u["gun"][-1] for u in K["bilgi"]["urun"].values())
    assert son == "2026-12-30"
    W = motor7g.haftalar(K)
    assert W[4]["gun"][1] == "2026-12-31" and W[4]["olculen"] == {"gefs": 6} and W[4]["olasilik"] == {"duzen": None, "soguk": None}
    assert any("analiz 30 Aralık gününde biter" in x for x in motor7g.sinir_bolumu(K)["satir"])
    assert "neden" in sn.gruplar(K, "2026-12-12", "2026-12-16")["ifs"]


def test_eksik_alan_eksik_kalir():
    X = alan(v=-10, gun=8, uye=3)
    X |= {"msl": np.full_like(X["z500"], 1015), "uj": X["u850"] + 30, "vj": X["v850"] * 0}
    X["t850"][1, 4] = np.nan
    G = [f"2026-12-{d:02d}" for d in range(1, 9)]
    Kk = al.kayit({"gefs": {"kosu": "x", "yayin": None, "uye": [0, 1, 2], "gun": G, "jet_hpa": 250, "alan": X}}, "2026-12-01", "2026-12-01T05:41+00:00")
    assert np.isnan(Kk["gefs.ist"][1, 4]) and np.isfinite(Kk["gefs.ist"][0]).all()
    R = sn.gruplar(Kk, "2026-12-02", "2026-12-07")
    assert R["gefs"]["eksik"] == [1] and R["gefs"]["n"] == 2


# --- hafıza -------------------------------------------------------------------------------------------------

def _satir(gun, p, kosu, ana="karadeniz"):
    return {"gun": gun, "donem": [gun, gun], "kosu": kosu, "duzen": p, "ulasan": p, "yol": {}, "kar": None, "ana": ana, "n": 50}


def test_degisim_ancak_oynamayi_gecince_yazilir():
    a, b = {"gefs": "a"}, {"gefs": "b"}
    assert "belirgin değişmedi" in " ".join(motor7g.degisim([_satir("2026-12-01", .50, a), _satir("2026-12-02", .58, b)]))
    assert "güçlendi" in " ".join(motor7g.degisim([_satir("2026-12-01", .30, a), _satir("2026-12-02", .70, b)]))
    assert "yeni koşu yok" in " ".join(motor7g.degisim([_satir("2026-12-01", .30, a), _satir("2026-12-02", .70, a)]))
    assert "kaydı yok" in motor7g.degisim([_satir("2026-12-01", .30, a)])[0]


# --- sınama ve kapalı özellik ----------------------------------------------------------------------------------

def test_sinama_gelecek_kisi_gormez():
    from araclar import sinama7g as s7
    r = np.random.default_rng(1)
    E = [{"kis": w, "t": 0.0, "x1": 0.0, "x2": 0.0, "p_soguk": float(x), "soguk": int(x + r.normal() > 0)} for w in range(2000, 2012) for x in r.normal(size=20)]
    S = [e for e in E if e["kis"] == 2008]
    a = s7.tahminler(E, S, "soguk")["alan"]
    bozuk = [e | ({"soguk": 1 - e["soguk"], "p_soguk": 99.0} if e["kis"] >= 2008 else {}) for e in E]
    assert np.allclose(a, s7.tahminler(bozuk, S, "soguk")["alan"])


def test_olasilik_yalniz_sinanmis_vadede():
    S = motor7g.sinama()
    assert motor7g.guvenilir("soguk", (1, 7)) and motor7g.guvenilir("duzen", (8, 14))
    for h in ("duzen", "soguk"):
        for b in ((15, 21), (22, 28), (29, 35)):
            assert not motor7g.guvenilir(h, b), (h, b)
    assert S["bilgi"]["ec"]["kosu"] >= 50


def test_adres_ve_ortak_dizi_birimleri():
    t = datetime(2026, 11, 25, 0, tzinfo=timezone.utc)
    assert ek7g.adimlar("gefs", t)[1][-1] == "2026-12-30" and ek7g.adimlar("ifs", t.replace(hour=12))[0][0] == 12
    assert len(ek7g.adres("aifs", t, 24)) == 2
    X = ek7g.birim({"t850": np.array([273.15]), "msl": np.array([101500.0]), "u250": np.array([40.0])})
    assert X["t850"][0] == pytest.approx(0, abs=1e-3) and X["msl"][0] == 1015 and "uj" in X


def test_dunya_kaydi_kosulari_karistirmaz(tmp_path):
    a, b = datetime(2026, 11, 25, 0, tzinfo=timezone.utc), datetime(2026, 11, 25, 18, tzinfo=timezone.utc)
    got = {("z500", 1, a, 24): np.arange(5.0), ("z500", 1, b, 6): np.ones(5), ("z500", 1, b, 9): np.zeros(5), ("prate", 1, a, 24): np.ones(5)}
    arsiv.dunya_yaz(tmp_path, "gfs05", got, [1, 2], 2)
    assert sorted(p.name for p in tmp_path.glob("*.npy")) == ["gfs05_2026112500_z500.npy", "gfs05_2026112518_z500.npy"]
    x = np.load(tmp_path / "gfs05_2026112500_z500.npy")
    assert x[0, 0].tolist() == [2, 3, 4] and np.isnan(x[1]).all()
    assert json.loads((tmp_path / "gfs05_2026112518.json").read_text())["adim"] == [6]


def test_kapali_gelir(monkeypatch, capsys):
    from havadrm import __main__ as m
    assert arsiv.DUNYA is None and not {"u250", "v250"} & (set(arsiv.EC_FIELD) | set(arsiv.GE_FIELD))
    L = []
    monkeypatch.setattr(gunluk35_yayin, "yayinla", lambda *_, **k: L.append(k["motor7g"]) or {})
    for ek in ([], ["--motor7g"]):
        monkeypatch.setattr("sys.argv", ["havadrm", "gunluk35-yayin", "--gecmis", "g", "--depo", "d", *ek])
        m.main()
    assert L == [False, True]


KAPALI = {"alan7f", "duzen7f", "hafiza7f", "motor7f", "senaryo7f",
          "alan7g", "fizik7g", "senaryo7g", "motor7g", "ek7g", "ekran7h", "kismi", "motor7g_sabah",
          "harita_kaynak", "harita_alan", "harita_paket", "harita_senaryo", "ek7i", "durum7i", "ufuk7i", "ufuk7i_senaryo",
          "rejim7j", "ufuk7j", "senaryo7j", "rapor7j", "olay7k", "erken7k", "yol7k", "rapor7k"}
KOPRU = {("gunluk35_yayin.py", "motor7g_sabah"), ("gunluk35_yayin.py", "sabah35"), ("__main__.py", "sabah35")}   # yalnız işlev içinde, yani seçenek ya da komut verilince
SERBEST = lambda p: p.stem in KAPALI or "sabah35" in p.relative_to(KOK / "havadrm").with_suffix("").parts


def _iceri(agac) -> list[tuple[set[str], bool]]:
    """[(içe aktarılan adların parçaları, işlev içinde mi)]"""
    ic = {id(n) for f in ast.walk(agac) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(f)}
    return [({q for x in (*(k.name for k in n.names), getattr(n, "module", None) or "") for q in x.split(".")}, id(n) in ic)
            for n in ast.walk(agac) if isinstance(n, (ast.Import, ast.ImportFrom))]


def test_uretim_deneme_motorunu_cagirmaz():
    """Ana rapor, bildirim, nöbet ve radar hiçbir 7F–7K modülünü, sabah akışını ve aracı içe aktarmaz. Tek geçit KOPRU'dür ve işlev içindedir. Yeni bir 7x modülü KAPALI'ya yazılmadan geçemez."""
    H = KOK / "havadrm"
    assert not {p.stem for p in H.rglob("*.py") if re.search(r"7[f-l]", p.stem) and "sabah35" not in p.parts} - KAPALI
    kopru = set()
    for p in H.rglob("*.py"):
        if SERBEST(p):
            continue
        for ad, islevde in _iceri(ast.parse(p.read_text(encoding="utf-8"))):
            assert "araclar" not in ad, p
            for x in ad & (KAPALI | {"sabah35"}):
                assert (p.name, x) in KOPRU and p.parent == H and islevde, (p, x)
                kopru.add((p.name, x))
        assert not re.search(r"[\"']-m[\"'], *[\"'](araclar|havadrm\.(sabah35|motor7))", p.read_text(encoding="utf-8")), p         # alt süreçle de çağırmaz
    assert ("gunluk35_yayin.py", "motor7g_sabah") in kopru


def test_uretim_yuklenince_deneme_motoru_yuklenmez():
    """Aynı söz çalışırken: üretimin bütün modülleri yüklenir, hiçbir kapalı modül belleğe girmez (dolaylı yol da yok)."""
    H = KOK / "havadrm"
    M = [".".join(p.relative_to(KOK).with_suffix("").parts) for p in sorted(H.rglob("*.py")) if not SERBEST(p) and p.stem not in ("__init__", "__main__")]
    assert {"havadrm.app_data", "havadrm.report", "havadrm.nobet", "havadrm.radar_arsiv", "havadrm.gunluk35", "havadrm.gunluk35_yayin", "havadrm.analysis.uyari", "havadrm.analysis.sistem_takip"} <= set(M)
    k = f"import importlib, sys\nfor m in {M!r}: importlib.import_module(m)\nprint(*sys.modules)"
    x = subprocess.run([sys.executable, "-W", "ignore", "-c", k], cwd=KOK, capture_output=True, text=True, check=True).stdout.split()
    assert not [m for m in x if m.startswith(("havadrm", "araclar")) and set(m.split(".")) & (KAPALI | {"sabah35", "araclar"})]


def _sahte(tmp_path, govde: str, monkeypatch, sure=20):
    (tmp_path / "k").mkdir()
    (tmp_path / "k/calis.py").write_text(govde)
    py = tmp_path / "py"
    py.write_text(f"#!/bin/sh\nwhile [ $# -gt 4 ]; do shift; done\nexec {os.sys.executable} {tmp_path}/k/calis.py \"$4\"\n")
    py.chmod(0o755)
    monkeypatch.setattr(motor7g_sabah.sys, "executable", str(py))
    D = tmp_path / "depo.jsonl"
    D.write_text('{"id": "motor", "version": 4, "data": {}}\n{"id": "rapor", "version": 1, "data": {}}\n')
    return motor7g_sabah.calistir(tmp_path / "d", tmp_path / "g.json", str(D), tmp_path / "c", sure)


def test_kopru_basari_ve_surum(tmp_path, monkeypatch):
    r = _sahte(tmp_path, "import sys,pathlib\nfor a in ('motor','motor_hafiza','olcum'): (pathlib.Path(sys.argv[1])/f'{a}.json').write_text('{}')", monkeypatch)
    assert r["durum"] == "hazır" and [(x["path"], x.get("ifVersion")) for x in r["files"]] == [("gunluk35/motor", 4), ("gunluk35/motor_hafiza", None)]


@pytest.mark.parametrize("govde, soz", [("raise ValueError('bozuk')", "bozuk"), ("import time; time.sleep(60)", "saniyede bitmedi"), ("import os; os.abort()", "hata"), ("pass", "hata")])
def test_kopru_hatasi_zararsiz(tmp_path, monkeypatch, govde, soz):
    r = _sahte(tmp_path, govde, monkeypatch, 3)
    assert r["files"] == [] and soz in r["durum"]


def test_kopru_ana_islem_olunce_beklemez_ve_isci_birakmaz(tmp_path, monkeypatch):
    """Bellek öldürücüsü gibi: ana işlem ölür, işçisi yaşar. Köprü süre sonunu beklemez, işçiyi de kapatır, eski belge kalmaz."""
    (tmp_path / "c").mkdir()
    (tmp_path / "c/motor.json").write_text("eski")
    t = time.time()
    r = _sahte(tmp_path, f"""import os, signal, subprocess, sys
q = subprocess.Popen(['sleep', '60'])
open({str(tmp_path / 'isci')!r}, 'w').write(str(q.pid))
os.kill(os.getpid(), signal.SIGKILL)""", monkeypatch, 30)
    assert r == {"files": [], "durum": "hata: SIGKILL ile öldürüldü"} and time.time() - t < 15 and not (tmp_path / "c/motor.json").exists()
    durum = Path(f"/proc/{(tmp_path / 'isci').read_text()}/stat")
    time.sleep(.2)
    assert not durum.exists() or durum.read_text().split()[2] == "Z"


def test_secim_eski_kosuyu_almaz(tmp_path):
    for t in ("2026112500", "2026112506", "2026112318"):
        d = datetime.strptime(t, "%Y%m%d%H").replace(tzinfo=timezone.utc)
        (tmp_path / f"gfs05_{t}.json").write_text(json.dumps({"kosu": d.isoformat(), "uye": [0], "adim": [0, 840 if t != "2026112506" else 384], "alan": []}))
    k = lambda g, s=6: datetime(2026, 11, g, s, tzinfo=timezone.utc)
    assert motor7g_sabah.secim(tmp_path, k(26))["gefs"][0] == k(25, 0)
    assert motor7g_sabah.secim(tmp_path, k(28)) == {} and motor7g_sabah.secim(tmp_path, k(24))["gefs"][0] == k(23, 18)


def test_tamamla_yalniz_eksigi_ister_ve_yerine_yazar(tmp_path, monkeypatch):
    run, istek = datetime(2026, 11, 25, 0, tzinfo=timezone.utc), []
    A, gun = ek7g.adimlar("ifs", run)
    n, B = 61 * 144, {"uye": list(range(1, 51)), "adim": A}
    for a in ("z500", "t850", "msl", "u850", "v850", "z10"):
        x = np.full((50, len(A), n), 1.0, "float32")
        if a == "t850":
            x[:, 3] = np.nan
            x[4, 3] = 2                                                   # sabahın sakladığı tek üye yerinde kalır
        np.save(tmp_path / f"ecmwf_ifs025_2026112500_{a}.npy", x)

    def indir(ad, r, ist, ex, klasor):
        istek.append((ad, r, ist, klasor))
        out = {(a, s): np.full((50, *ek7g.BICIM[z]), 5.0, "float32") for s, w in ist.items() for a, z in w.items()}
        return out, {"istek": 1}
    monkeypatch.setattr(ek7g, "indir", indir)
    X, Y, O = motor7g_sabah.tamamla("ifs", run, B, tmp_path, "2026-11-26", time.time(), None)
    assert len(istek) == 1 and istek[0][3] == tmp_path and O == {"istek": 1}
    I = istek[0][2]
    assert I[A[3]] == {"t850": "dunya", "u250": "sektor", "v250": "sektor"} and all(I[s] == {"u250": "sektor", "v250": "sektor"} for i, s in enumerate(A) if i != 3)
    assert X["t850"][6, 3, 0, 0] == 5 and X["t850"][4, 3, 0, 0] == 2 and (X["t850"][:, 2] == 1).all() and Y["t850"][6, 3, 0, 0] == 5 and Y["t850"][4, 3, 0, 0] == 2 and (Y["u250"] == 5).all()
    assert set(X) == {"z500", "t850", "msl", "z10"} and set(Y) == set(ek7g.ALAN)
    X, Y, O = motor7g_sabah.tamamla("ifs", run, B, tmp_path, "2026-11-26", time.time() - 1000, None)      # süre dolduysa hiçbir blok başlamaz, alan eksik kalır
    assert len(istek) == 1 and O["atlanan"] == ["ilk_gunler", "jet"] and np.isnan(Y["u250"]).all()


def test_uzak_jet_istenmez(tmp_path, monkeypatch):
    """Üye yolu 17. günden sonra yazılmaz; GEFS'in o günlerdeki jeti inmez, öbür alanları iner."""
    run, istek = datetime(2026, 11, 25, 0, tzinfo=timezone.utc), []
    monkeypatch.setattr(ek7g, "indir", lambda ad, r, ist, ex, k: istek.append(ist) or ({}, {}))
    A, gun = ek7g.adimlar("gefs", run)
    motor7g_sabah.tamamla("gefs", run, {"uye": [], "adim": []}, tmp_path, "2026-11-26", time.time(), None)
    assert max(g for g, s in zip(gun, A) if "u250" in istek[0][s]) == "2026-12-13" and all({"z500", "t850", "u850", "msl"} <= set(istek[0][s]) for s in A)
    from havadrm.analysis import senaryo7g
    assert motor7g_sabah.JET_GUN == senaryo7g.UFUK


def test_aifs_kesimden_sonra_yayimlanani_almaz(monkeypatch):
    from havadrm import net
    kesim = datetime(2026, 11, 26, 6, tzinfo=timezone.utc)
    son = {"06": "2026-11-26T09:00:00+00:00", "00": "2026-11-26T06:30:00+00:00", "18": "2026-11-26T01:00:00+00:00"}
    monkeypatch.setattr(arsiv, "_get", lambda u, head=False: u)
    monkeypatch.setattr(net, "_zaman", lambda u: son[re.search(r"/2026112[56]/?(\d\d)z|2026112[56](\d\d)0000", u).group(1) or re.search(r"2026112[56](\d\d)0000", u).group(1)])
    monkeypatch.setattr(ek7g, "indir", lambda ad, t, ist, ex: ({("t850", s): np.full((51, *ek7g.BICIM["sektor"]), 273.15) for s in ist}, {"alan": 1}))
    u = motor7g_sabah._aifs(kesim, time.time(), None)[0]
    assert u["kosu"].startswith("2026-11-25T18") and abs(u["alan"]["t850"]).max() < 1e-3
    monkeypatch.setattr(ek7g, "indir", lambda ad, t, alan, ex: ({}, {"alan": 0}))
    assert motor7g_sabah._aifs(kesim, time.time(), None)[0] is None


@pytest.mark.parametrize("h", [None, {}, [], {"sema": 2, "h7f": None, "h7g": None}, {"sema": 1, "h7f": {"sema": "hafiza7f/9"}, "h7g": None}])
def test_bozuk_hafiza_sifirdan_yazilmaz(tmp_path, h):
    (tmp_path / "g.json").write_text(json.dumps({"kesim": "2026-11-26T05:41:00+00:00", "bugun": "2026-11-26"}))
    (tmp_path / "h.json").write_text(json.dumps(h))
    with pytest.raises(ValueError, match="hafızası okunamadı"):
        motor7g_sabah.uret(tmp_path, tmp_path / "g.json", tmp_path / "h.json", tmp_path)


def test_eksik_uye_ve_gun_raporu_dusurmez():
    """Gerçek kayıtta tek üyenin bir günü, bir günün tamamı ve ilk gün silinir: rapor çıkar, eksik gün yazılır."""
    from havadrm.analysis import alan7f, motor7f
    K7, K = alan7f.oku(KOK / "ornek/motor7f/2026-11-26.alan.npz"), al.oku(KOK / "ornek/motor7g/2026-11-26.alan7g.npz")
    G = json.loads((KOK / "ornek/gunluk35_cift/kasim/2026-11-26_0541Z.girdi.json").read_text())
    for Q, ayir in ((K7, "_"), (K, ".")):
        for k, v in Q.items():
            if k != "bilgi" and v.dtype == np.float32 and v.ndim >= 2 and v.shape[0] in (31, 50, 51):
                v[3, 5] = np.nan
                if k.startswith(f"gefs{ayir}"):
                    v[:, 8] = np.nan
                if k.startswith(f"ifs{ayir}"):
                    v[:, 0] = np.nan
    K["bilgi"]["urun"]["gefs"]["eksik"] = [K["bilgi"]["urun"]["gefs"]["gun"][8]]
    A7, _ = motor7f.analiz(G, K7, None)
    A, _ = motor7g.analiz(A7, G, K, None)
    m = motor7g.metin(A)
    assert "inmeyen gün: 3 Aralık" in m and "GEFS payı yazılmadı" in m and not re.search(r"\bnan\b|None", m)


def test_ayni_gun_donem_degisirse_dusmez():
    from havadrm.analysis import alan7f, motor7f
    K7, K = alan7f.oku(KOK / "ornek/motor7f/2026-11-26.alan.npz"), al.oku(KOK / "ornek/motor7g/2026-11-26.alan7g.npz")
    _, H = motor7f.analiz(None, K7, None)
    for o in H["sistem"]:
        o["iz"][-1]["son"] = "2026-12-10"
    A7, H2 = motor7f.analiz(None, K7, H)
    assert H2 == H and [s["id"] for s in A7["sistemler"]] == [o["id"] for o in H["sistem"]]              # örtüşen dönem aynı sistemdir
    motor7g.analiz(A7, None, K, None)
    A7, _ = motor7f.analiz(None, K7, H | {"sistem": []})
    assert A7["sistemler"][0]["id"] == H["sira"] + 1 and "geçmişi yarın sabahtan başlar" in json.dumps(A7, ensure_ascii=False, default=str) and "İlk kez bu sabah" not in json.dumps(A7, ensure_ascii=False, default=str)
    motor7g.analiz(A7, None, K, None)
    assert np.isnan(alan7f.jet(np.full((1, 1, 61, 144), np.nan, "float32"))).all()


def test_kapaliyken_dunya_alani_istenmez():
    """Kapalıyken inen ileti yalnız eski alanların dünya ızgarasını okur; `ek` boşsa u850 noktalarla sınırlıdır."""
    s = (KOK / "havadrm/sources/arsiv.py").read_text(encoding="utf-8")
    assert "globe, DUNYA_ALAN if DUNYA else ())" in s and arsiv._fetch_one.__defaults__ == (None, ())


def test_secenek_acikken_oteki_belgeler_aynidir(tmp_path, monkeypatch):
    """7G çökse bile 35 günlük raporun sonucu, kapalı çalıştırmayla aynıdır; dünya klasörü işten sonra kapanır."""
    gorulen = []

    def sahte(gecmis, depo, cikti, kur, motor=False):
        gorulen.append((arsiv.DUNYA, motor))
        return {"files": [1]} | ({"motor7g": {"files": [], "durum": "hata"}} if motor else {})
    monkeypatch.setattr(gunluk35_yayin, "_yayinla", sahte)
    a, b = (gunluk35_yayin.yayinla("g", "d", str(tmp_path), lambda: 0, motor7g=m) for m in (False, True))
    assert gorulen == [(None, False), (tmp_path / "dunya7g", True)] and arsiv.DUNYA is None and a == {"files": [1]} and b["files"] == a["files"]


# --- gerçek örnekler ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("gun, girdi", [("2026-11-26", "gunluk35_cift/kasim/2026-11-26_0541Z"), ("2026-12-27", "gunluk35_buyuk/2026-12-27_1240Z")])
def test_gercek_ornek_ayni_cikar(gun, girdi):
    from araclar.motor7g import bir
    O = KOK / "ornek/motor7g"
    oku = lambda p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    A, _, _ = bir(O / f"{gun}.alan7g.npz", KOK / f"ornek/motor7f/{gun}.alan.npz", KOK / f"ornek/{girdi}.girdi.json", oku(KOK / f"ornek/motor7f/{gun}.onceki_hafiza.json"), oku(O / f"{gun}.onceki_hafiza.json"))
    assert motor7g.metin(A) + "\n" == (O / f"{gun}.txt").read_text(encoding="utf-8")
    B = motor7g.belge(A, "2026-01-01T00:00:00+00:00")
    assert len(json.dumps(B, ensure_ascii=False).encode()) < motor7g_sabah.SINIR and len(B["ozet"]) <= 7
    assert not any(x in " ".join(B["ozet"]) for x in ("nan", "None", "850 hPa"))
