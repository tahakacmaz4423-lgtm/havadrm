"""7I harita paketleri: kodlayıcı, türetmeler ve olgular. Ağ kullanmaz."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import harita_alan as ha
from havadrm.analysis import harita_paket as hp
from havadrm.sources import harita_kaynak as hk

KOK = Path(__file__).resolve().parents[1]
rng = np.random.default_rng(7)


# --- paket ------------------------------------------------------------------------------------------------

def _alan(n=5):
    a = np.cumsum(rng.normal(0, 2, (n, 141, 331)), 2)
    a[1, 40:60, 100:130] = np.nan
    a[2, 0, 0], a[2, 70, 71], a[2, 70, 72] = np.nan, 6400, -6400             # 16 bitte taşan komşu farkı
    return a


def test_paket_gidis_donus(tmp_path):
    a = _alan()
    x = hp.yaz(tmp_path, "ifs", "t850", {"g": (list(range(0, 30, 6)), a)})
    hp.ekle(tmp_path, {"ifs": {"ad": "x"}}, {"ifs/t850": x})
    s, b = hp.oku(tmp_path, "ifs/t850", "g")
    assert s == [0, 6, 12, 18, 24] and (np.isnan(a) == np.isnan(b)).all()
    assert np.nanmax(np.abs(a - b)) <= x["olcek"] / 2 + 1e-9
    assert all((tmp_path / p).stat().st_size == n < hp.SINIR for _, p, n in x["g"]["p"]) and sum(p[0] for p in x["g"]["p"]) == 5


@pytest.mark.skipif(not shutil.which("node"), reason="node yok")
def test_uygulamanin_cozucusu_ayni_degeri_verir(tmp_path):
    a = _alan(3)
    x = hp.yaz(tmp_path, "ifs", "z500", {"g": ([0, 6, 12], a)})
    a = np.concatenate([hp.coz(json.loads((tmp_path / p).read_text()), 1) for _, p, _ in x["g"]["p"]])
    js = """const H=require(process.argv[1]),fs=require("fs");(async()=>{const O=[];for(const f of process.argv.slice(3)){const J=JSON.parse(fs.readFileSync(f)),B=await H.ac(J.v);
      for(let k=0;k<J.saat.length;k++)O.push(...H.kare(B,k,JSON.parse(process.argv[2]),1,0).v)}process.stdout.write(Buffer.from(new Float32Array(O).buffer))})()"""
    r = subprocess.run(["node", "-e", js, str(KOK / "uygulama" / "hm_cekirdek.js"), json.dumps(hp.IZGARA["g"]), *[str(tmp_path / p) for _, p, _ in x["g"]["p"]]], capture_output=True, check=True)
    assert np.array_equal(np.frombuffer(r.stdout, "<f4").reshape(a.shape), a.astype("float32"), equal_nan=True)


def test_sigmayan_deger_kirpilmaz():
    with pytest.raises(ValueError):
        hp.tamsayi(np.array([[4000.0]]), .1)


def test_katalog_birlestirir_ve_baskasininkini_silmez(tmp_path):
    hp.ekle(tmp_path, {"s-1": {"tur": "senaryo"}}, {"s-1/msl": {"olcek": 1}})
    hp.ekle(tmp_path, {"ifs": {}}, {"ifs/t850": {"olcek": 1}}, [{"urun": "ifs", "alan": "cin", "neden": "kaynakta yok"}, {"urun": "ifs", "alan": "t850", "neden": "1 kare yok", "saat": [6]}], kesim="k")
    K = hp.katalog_oku(tmp_path)
    assert set(K["alan"]) == {"s-1/msl", "ifs/t850"} and len(K["eksik"]) == 2 and K["kesim"] == "k"
    K = hp.ekle(tmp_path, None, {"ifs/t850": {"olcek": 2}, "ifs/cin": {"olcek": 5}})
    assert K["eksik"] == [] and K["alan"]["ifs/t850"]["olcek"] == 2 and "s-1" in K["urun"]


def test_olcek():
    assert [hp.olcek(a) for a in ("t850", "z500", "z300", "u10", "u10hpa", "msls", "t850s", "ws250s", "w700", "pv300", "r700")] == [.2, 1, 2, .5, .5, .1, .2, .5, .02, .05, 2]


# --- türetmeler -------------------------------------------------------------------------------------------

def test_islak_termometre():
    q = lambda t, r, p: ha.ozgul_nem(t, p) * 0 + (e := r / 100 * ha.buhar_basinci(t)) * .622 / (p - .378 * e)
    assert ha.islak(20.0, q(20.0, 50, 1013.25), 1013.25) == pytest.approx(13.7, abs=.15)      # Stull (2011) örneği
    assert ha.islak(5.0, q(5.0, 100, 850.0), 850.0) == pytest.approx(5.0, abs=.02)
    assert ha.islak(5.0, q(5.0, 40, 700.0), 700.0) < ha.islak(5.0, q(5.0, 40, 1000.0), 1000.0) - .3   # alçak basınçta aynı nem daha çok soğutur
    assert np.isnan(ha.islak(np.nan, .003, 900.0))


def test_bagil_nem_ve_cig_noktasi():
    assert ha.bagil_nem(10.0, ha.ozgul_nem(10.0, 900.0), 900.0) == pytest.approx(100, abs=1e-6)
    assert ha.bagil_nem(-30.0, ha.ozgul_nem(-30.0, 500.0), 500.0) > 125                       # buz üstünde doygunluk daha düşüktür


def test_ivt_kutle_toplami():
    s = (2, 3)
    q, u, v = ({p: np.full(s, x) for p in ha.IVT_P} for x in (.004, 10.0, -5.0))
    a, b, c = ha.ivt(q, u, v, np.full(s, 1013.0))
    assert b == pytest.approx(.004 * 10 * 70000 / 9.80665) and c == pytest.approx(-b / 2) and a == pytest.approx(np.hypot(b, c))
    assert ha.ivt(q, u, v, np.full(s, 800.0))[1] == pytest.approx(.004 * 10 * 50000 / 9.80665)      # yer altı sayılmaz


def _pv_ortam(u0=0.0, w=0.0):
    """Eşit katmanlı (∂θ/∂ln p sabit) hava; bütün düzeylerde katı dönme w (rad/s) ve düşey makas u0 (m/s, ln p başına)."""
    lat = np.arange(60, 39.9, -.5)
    P, sek = (250, 300, 400), (len(lat), 30)
    t, u, v = {}, {}, {}
    for p in P:
        t[p] = np.full(sek, (300 - 40 * np.log(p / 1000)) * (p / 1000) ** ha.KAPPA)
        u[p] = np.repeat((w * ha.R * np.cos(np.radians(lat)) + u0 * np.log(p / 300))[:, None], 30, 1)
        v[p] = np.zeros(sek)
    return t, u, v, P, lat


def test_pv_durgun_ve_donen_hava():
    t, u, v, P, lat = _pv_ortam()
    f = 2 * ha.OMEGA * np.sin(np.radians(lat))[:, None]
    bek = 9.80665 * f * 40 / 30000 * 1e6                                                      # −g f ∂θ/∂p, ∂θ/∂p = −40/p
    q = ha.pv(t, u, v, P, lat, .5)
    assert np.allclose(q[1:-1, 1:-1], np.broadcast_to(bek, q.shape)[1:-1, 1:-1], rtol=1e-6) and np.isnan(q[0]).all()
    q = ha.pv(*_pv_ortam(w=1e-5)[:4], lat, .5)                                                # katı dönme: ζ = 2 w sin φ
    assert np.allclose(q[1:-1, 1:-1], np.broadcast_to(bek * (1 + 1e-5 / ha.OMEGA), q.shape)[1:-1, 1:-1], rtol=1e-4)


def test_pv_baroklinik_terim():
    t, u, v, P, lat = _pv_ortam(u0=-20.0)
    for p in P:
        t[p] = t[p] * (1 + .001 * (50 - lat))[:, None]                                       # θ güneye artar
    q0 = ha.pv({p: t[p] for p in P}, {p: 0 * u[p] for p in P}, v, P, lat, .5)
    q = ha.pv(t, u, v, P, lat, .5)
    j = 20
    ty = -.001 * (300 - 40 * np.log(.3)) / np.radians(1) / ha.R
    zeta_payi = 0                                                                             # 300 hPa'da u = 0, ζ değişmez
    assert (q - q0)[j, 5] == pytest.approx(-9.80665 * (-20 / 30000 * ty + zeta_payi) * 1e6, rel=1e-3) and q[j, 5] < q0[j, 5]


def test_donma_duzeyi():
    P = ha.DONMA_P
    z = {p: np.full(4, 44330 * (1 - (p / 1013.25) ** .19)) for p in P}
    kes = 6.5e-3
    t0 = np.array([13.0, -5.0, -2.0, 60.0])
    t = {p: t0 - kes * z[p] for p in P}
    t[925][2], t[850][2] = 3.0, 1.0                                                           # yerde don, yukarıda sıcak katman
    y = ha.donma(t, z, np.full(4, 1013.0), t0, np.zeros(4))
    assert y[0] == pytest.approx(2000, abs=1) and y[1] == 0 and z[850][2] < y[2] < z[700][2] and np.isnan(y[3])
    dag = ha.donma({p: x[:1] for p, x in t.items()}, {p: x[:1] for p, x in z.items()}, np.array([700.0]), np.array([-6.0]), np.array([3000.0]))
    assert dag[0] == 0                                                                        # yer altındaki düzeyler sayılmaz


def _deniz_ortam():
    la, lo = np.arange(50, 29.9, -.25), np.arange(10, 50.1, .25)
    deniz = np.repeat(((la >= 42) & (la <= 46))[:, None], len(lo), 1)
    sst = np.where(deniz, 10.0, np.nan)
    return la, lo, deniz, sst


def test_su_yolu():
    la, lo, deniz, sst = _deniz_ortam()
    u, v = np.zeros(deniz.shape), np.full(deniz.shape, -8.0)                                  # kuzeyden
    P = np.array([[43.0, 30], [41.5, 30], [40.0, 30], [45.75, 30]])
    y, isi = ha.su_yolu(deniz, sst, u, v, la, lo, P[:, 0], P[:, 1])
    assert y[0] == pytest.approx(3.125 * 111.2, abs=11) and y[1] == pytest.approx(4.25 * 111.2, abs=11) and np.isnan(y[2]) and y[3] < 45 and isi[1] == 10
    y, _ = ha.su_yolu(deniz, sst, u, -v, la, lo, P[:, 0], P[:, 1])                            # güneyden
    assert y[0] == pytest.approx(1.125 * 111.2, abs=11) and np.isnan(y[1])
    assert ha.su_yolu(deniz, sst, 0 * u, 0 * v, la, lo, P[:1, 0], P[:1, 1])[0][0] == 0         # rüzgâr yok


def test_deniz_etkisi_esikleri():
    f = lambda *a: ha.deniz_etkisi(*(np.array([x], float) for x in a))[0]
    assert f(10, -8, 5, 100) == 4 and f(10, -3, 5, 100) == 3 and f(4, -8, 4.9, 99) == 1 and f(4, -7, 4, 0) == 0 and np.isnan(f(np.nan, -9, 6, 200))


def test_blokaj():
    la, lo = np.arange(86, 13.9, -1.0), np.arange(-91, 76.1, 1.0)
    z = np.repeat((5900 - 12 * np.maximum(la - 20, 0))[:, None], len(lo), 1)
    G, O = np.meshgrid(lo, la)
    yuk = lambda x0: z + 450 * np.exp(-((O - 62) / 7) ** 2 - ((G - x0) / 15) ** 2) - 300 * np.exp(-((O - 44) / 6) ** 2 - ((G - x0) / 15) ** 2)
    S = list(range(0, 169, 6))
    Z = np.stack([yuk(10 + .1 * s) if s <= 120 else z for s in S])
    B = ha.blok_an(Z, la, 1.0)
    assert not B[-1].any() and B[0].any() and np.ptp(lo[B[0].any(0)]) >= 14
    A, olay = ha.blok_suren(B, S, la, lo)
    assert len(olay) == 1 and (olay[0]["ilk"], olay[0]["son"]) == (0, 120) and A.max() == 2 and set(np.unique(A)) <= {0, 1, 2}
    A, olay = ha.blok_suren(B[:15], S[:15], la, lo)                                           # 84 saat: sürmüş sayılmaz
    assert olay == [] and A.max() == 1


# --- olgular ----------------------------------------------------------------------------------------------

def _basinc(M):
    la, lo = hk.ENLEM["N"], hk.BOYLAM["N"]
    G, O = np.meshgrid(lo, la)
    return la, lo, 1013 + sum(g * np.exp(-(ha.km(O, G, a, b) / r) ** 2) for a, b, g, r in M)


def test_merkezler_ve_dag():
    la, lo, p = _basinc([(60, -20.25, -40, 900), (45.5, 20, 25, 1000), (35, 10, -1.5, 300), (70, 40, -12, 400)])
    L = ha.merkezler(p, la, lo, 2.0)
    assert {(m[0], m[1], m[3]) for m in L if m[5] > 5} == {(60.0, -20.25, "A"), (45.5, 20.0, "Y"), (70.0, 40.0, "A")}
    assert not any(abs(m[0] - 35) < 1 and abs(m[1] - 10) < 1 for m in L)                       # belirginliği 2 hPa altında
    dag = np.zeros(p.shape, bool)
    dag[(la >= 68) & (la <= 72)] = (lo >= 36) & (lo <= 44)
    assert all(m[:2] != [70.0, 40.0] for m in ha.merkezler(p, la, lo, 2.0, dag))


def test_iz_hiz_siniri():
    M = {s: [[50 + s / 12, 10 + s / 6, 1000.0 - s / 6, "A", 0, 5.0]] + ([[40.0, -40.0 + (60 if s == 12 else 0), 1030.0, "Y", 0, 5.0]] if s <= 12 else []) for s in range(0, 49, 6)}
    I = ha.izle(M)
    assert len(I) == 1 and I[0]["tur"] == "A" and len(I[0]["p"]) == 9 and M[24][0][4] == 1 and M[0][1][4] == 0


def test_jet_yonu():
    la, lo = hk.ENLEM["S"], hk.BOYLAM["S"]
    G, O = np.meshgrid(lo, la)
    u = 70 * np.exp(-((O - 50) / 6) ** 2 - ((G - 5) / 20) ** 2)
    assert ha.jetler(u, 0 * u, la, lo) == [[50.0, 5.0, 70.0, 270]]


# --- iklim, haftalar, kaynak ------------------------------------------------------------------------------

def test_iklim_makul():
    t = lambda *a: ha.iklim("t850", datetime(*a, tzinfo=timezone.utc))
    j, i = int((85.5 - 40.5) / 1.5), int((28.5 + 90) / 1.5)
    assert t(2026, 1, 20)[j, i] < 2 < 14 < t(2026, 7, 25)[j, i] and t(2026, 1, 20).shape == (48, 111)
    assert np.abs(t(2026, 12, 31) - t(2027, 1, 1)).max() < .5                                 # yıl dönümünde sıçrama yok
    s = ha.iklim("sst_y", datetime(2026, 12, 27, tzinfo=timezone.utc))
    assert s.shape == (81, 161) and 8 < s[int((50 - 42) / .25), int((30 - 10) / .25)] < 12 and np.isnan(s[int((50 - 39.5) / .25), int((33 - 10) / .25)])


def test_haftalar():
    U = timezone.utc
    g = datetime(2026, 11, 26, tzinfo=U)
    H = ha.hafta_gunleri(g)
    assert len(H) == 5 and (H[0][0].day, H[0][-1].day) == (27, 3)
    e = ha.hafta_saatleri("ecort", datetime(2026, 11, 25, 12, tzinfo=U), g)
    assert [len(x) for x in e] == [14, 14, 0, 0, 0] and e[1][-1] + 12 == 360                     # ikinci haftanın son karesi koşunun son adımı
    assert [len(x) for x in ha.hafta_saatleri("geort", datetime(2026, 11, 25, tzinfo=U), g)] == [14, 14, 14, 14, 10]


def test_kisa_gefs_haftasi_yazilir_ve_eksikte_soylenir(monkeypatch, tmp_path):
    U = timezone.utc
    g, k = datetime(2026, 11, 26, tzinfo=U), datetime(2026, 11, 25, tzinfo=U)
    monkeypatch.setattr(ha, "Oku", lambda *a: type("O", (), {"al": lambda s, ad, saat, b: np.full((145, 335), saat / 12.0)})())
    A, E = ha.uret_hafta(str(tmp_path), "geort", k, g, "t850", ha.hafta_saatleri("geort", k, g))
    assert A["geh/t850"]["k"]["saat"] == [0, 1, 2, 3, 4] and E == [{"urun": "geh", "alan": "t850", "neden": "hafta 5: son 2 gün koşuda yok, ortalama ilk 5 günündür", "saat": [4]}]
    A, E = ha.uret_hafta(str(tmp_path), "ecort", k, g, "t850", ha.hafta_saatleri("ecort", k, g))
    assert [x["saat"] for x in E] == [[h] for h in range(5) if h not in A["ech/t850"]["k"]["saat"]] and all("tam kapsamıyor" in x["neden"] for x in E)


# --- ECMWF 46 gün -----------------------------------------------------------------------------------------

def _ec46(kok, gun="2026-12-29", n=6, **ek):
    """Her düğümde değeri konumunu söyleyen dosya; 2. haftanın basıncı bütün, 3. haftada bir sıcaklık düğümü eksik."""
    from araclar import canli7i as cn
    from havadrm.analysis import fizik7g as f7
    O, G = np.meshgrid(f7.LA, f7.LO, indexing="ij")
    X = {"msl": np.stack([O / 10 + h for h in range(n)]), "t2m": np.stack([G / 20 + h / 10 for h in range(n)]), "yagis": np.stack([O - 50 + G / 10 - h for h in range(n)])}
    X["msl"][1] = np.nan
    X["t2m"][2, 10, 20] = np.nan
    b = {"gun": gun, "kosu": "2026-12-28T00:00Z", "yayin": "2026-12-28T20:04Z", "birim": {"msl": "hPa", "t2m": "°C", "yagis": "mm/hafta"}} | ek
    W = np.array([f"{datetime(2026, 12, 28) + timedelta(days=7 * h):%Y-%m-%d}" for h in range(n)])
    cn.yaz(kok / gun / "ec46.npz", b, {k: x.astype("f4") for k, x in X.items()} | {"hafta": W}, sapma=True)
    return X


def _gun_klasoru(kok, kesim="2026-12-29T14:00Z"):
    k = kok / "2026-12-29"
    a = hp.yaz(k, "geh", "msl", {"b": ([0, 4], np.full((2, 25, 67), 1013.0))})
    hp.ekle(k, {"geh": {"ad": "GEFS", "tur": "haftalık", "gun_sayisi": [7, 7, 7, 7, 5]}, "yz": {"ad": "yz", "tur": "yz", "x": 1.10}}, {"geh/msl": a, "yz/z500n": {"olcek": .05}}, [{"urun": "ifs", "alan": "cin", "neden": "kaynakta yok"}], kesim=kesim, hafta=[["2026-12-30", "2027-01-05"]])
    (k / "yz.json").write_text("{}")
    return k


def _bayt(k):
    return {str(p.relative_to(k)): p.read_bytes() for p in sorted(k.rglob("*")) if p.is_file()}


def test_ec46_yalniz_kendi_urununu_yazar(tmp_path):
    from araclar import harita7i as h7
    X, k = _ec46(tmp_path / "canli"), _gun_klasoru(tmp_path / "harita")
    eski, K0 = _bayt(k), hp.katalog_oku(k)
    h7.ec46("2026-12-29", tmp_path / "harita", tmp_path / "canli")
    yeni, K = _bayt(k), hp.katalog_oku(k)
    assert {p for p in yeni if yeni[p] != eski.get(p)} == {"katalog.json", *(f"ec46/{a}.b.0.json" for a in ("msln", "t2mn", "tpn"))} and set(eski) <= set(yeni)
    u = K["urun"].pop("ec46")
    assert (u["ad"], u["tur"], u["uye"], u["kosu"]) == ("ECMWF 46 gün", "haftalık", 101, "2026-12-28T00:00Z") and u["hafta"][0] == ["2026-12-28", "2027-01-03"] and len(u["hafta"]) == 6 and "model iklimi" in u["referans"]
    K["alan"] = {a: x for a, x in K["alan"].items() if not a.startswith("ec46/")}
    assert [x for x in K["eksik"] if x["urun"] == "ec46"] == [{"urun": "ec46", "alan": "msln", "neden": "hafta 2: kaynakta yok", "saat": [2]}]
    K["eksik"] = [x for x in K["eksik"] if x["urun"] != "ec46"]
    assert json.dumps(K) == json.dumps(K0)
    h7.ec46("2026-12-29", tmp_path / "harita", tmp_path / "canli")
    assert _bayt(k) == yeni                                                                    # ikinci çalıştırma hiçbir baytı değiştirmez
    la, lo = hp.dugum("b")
    s, t = hp.oku(k, "ec46/t2mn", "b")
    assert s == [1, 2, 3, 4, 5, 6] and np.isnan(t).sum() == 1 and np.isnan(t[2, 10, 20]) and np.nanmax(np.abs(t - X["t2m"][:, :, :67])) <= .031
    s, p = hp.oku(k, "ec46/msln", "b")
    assert s == [1, 3, 4, 5, 6] and np.allclose(p[1], la[:, None] / 10 + 2, atol=.06)            # 80° K üstte
    assert np.allclose(hp.oku(k, "ec46/tpn", "b")[1][0], la[:, None] - 50 + lo / 10, atol=.06) and [hp.katalog_oku(k)["alan"][f"ec46/{a}"]["birim"] for a in ("msln", "t2mn", "tpn")] == ["hPa", "°C", "mm/hafta"]


def test_ec46_kesim_gun_birim_denetimi(tmp_path):
    from araclar import harita7i as h7
    k = _gun_klasoru(tmp_path / "h", kesim="2026-12-28T20:00Z")
    eski, d = _bayt(k), "2026-12-29"
    with pytest.raises(SystemExit, match="yok"):
        h7.ec46(d, tmp_path / "h", tmp_path / "c")
    for ek, soz in (({}, "kesim"), ({"yayin": "2026-12-28T19:00Z", "birim": {"msl": "hPa", "t2m": "°C", "yagis": "mm/gün"}}, "birim"), ({"yayin": "2026-12-28T19:00Z", "gun": "2026-12-27"}, "günü için"), ({"yayin": "2026-12-28T19:00Z", "kosu": "2026-12-28T12:00Z"}, "hafta")):
        _ec46(tmp_path / "c", **({} if "gun" in ek else ek))
        if "gun" in ek:
            from araclar import canli7i as cn
            E = cn.oku(tmp_path / "c" / d / "ec46.npz")
            E["bilgi"] |= ek
            with pytest.raises(ValueError, match=soz):
                ha.uret_ec46(str(k), datetime(2026, 12, 29, tzinfo=timezone.utc), datetime(2026, 12, 29, 14, tzinfo=timezone.utc), E)
            continue
        with pytest.raises(SystemExit, match=soz):
            h7.ec46(d, tmp_path / "h", tmp_path / "c")
    assert _bayt(k) == eski
    with pytest.raises(SystemExit, match="katalogu yok"):
        h7.ec46(d, tmp_path / "bos", tmp_path / "c")


def test_kisa_hafta_var_olan_kataloga_eklenir(tmp_path):
    from araclar import harita7i as h7
    k = _gun_klasoru(tmp_path)
    K0 = hp.katalog_oku(k)
    h7.kisa("2026-12-29", tmp_path)
    b, K = _bayt(k), hp.katalog_oku(k)
    assert K["eksik"] == [*K0["eksik"], {"urun": "geh", "alan": "msl", "neden": "hafta 5: son 2 gün koşuda yok, ortalama ilk 5 günündür", "saat": [4]}] and {**K, "eksik": 0} == {**K0, "eksik": 0}
    h7.kisa("2026-12-29", tmp_path)
    assert _bayt(k) == b


def test_plan_her_isi_karsilar():
    for u in ha.TEK:
        Q = ha.istek(u)
        assert all(s % 6 == 0 and s <= ha.UZUN[u] for S in Q.values() for s in S) and max(Q["msl", "N"]) == ha.UZUN[u]
        assert max(ha.istek(u, "ABC", 12)["msl", "N"]) == ha.UZUN[u] - 12                       # önceki koşuda 12 saat erken biter; yayımlanmayan kare istenmez
        ad = [a for a, _ in ha._isler(u)]
        assert len(ad) == len(set(ad)) and not {*ad} & {a for a in ha.YOK[u] if a[1:] != "30" or u != "gfs"}
        for a in ad:
            hp.olcek(a)


def test_gfs_dizini_dogru_kaydi_secer():
    L = ["1:0:d=2026122700:PRMSL:mean sea level:48 hour fcst:", "2:100:d=2026122700:APCP:surface:42-48 hour acc fcst:", "3:200:d=2026122700:APCP:surface:0-2 day acc fcst:",
         "4:300:d=2026122700:CSNOW:surface:48 hour fcst:", "5:400:d=2026122700:CSNOW:surface:42-48 hour ave fcst:", "6:500:d=2026122700:UGRD:10 mb:48 hour fcst:", "7:600:d=2026122700:UGRD:10 m above ground:48 hour fcst:"]
    B = hk.bul("gfs", L, {"tp", "tp6", "cs", "msl", "u10", "u010"}, 48, lambda: 700)
    assert B == {"msl": (0, 100), "tp6": (100, 100), "tp": (200, 100), "cs": (400, 100), "u010": (500, 100), "u10": (600, 100)}


def _ileti(alan, deger, **ek):
    ec = pytest.importorskip("eccodes")
    h = ec.codes_grib_new_from_samples("regular_ll_sfc_grib2")
    A = {"Ni": 720, "Nj": 361, "latitudeOfFirstGridPointInDegrees": 90, "longitudeOfFirstGridPointInDegrees": 180, "latitudeOfLastGridPointInDegrees": -90, "longitudeOfLastGridPointInDegrees": 179.5, "iDirectionIncrementInDegrees": .5,
         "jDirectionIncrementInDegrees": .5, "dataDate": 20261227, "dataTime": 0, **ek}
    for k, v in A.items():
        ec.codes_set(h, k, v)
    ec.codes_set(h, "bitsPerValue", 16)
    ec.codes_set(h, "packingType", "grid_ccsds")
    ec.codes_set_values(h, deger.ravel())
    b = ec.codes_get_message(h)
    ec.codes_release(h)
    return b


def test_ileti_kimligi_ve_bas_bolum():
    U = timezone.utc
    a = 270 + 20 * np.cos(np.radians(np.arange(361)))[:, None] + 5 * np.sin(np.radians(np.arange(720)))
    b = _ileti("t850", a, discipline=0, parameterCategory=0, parameterNumber=0, typeOfFirstFixedSurface=100, scaleFactorOfFirstFixedSurface=0, scaledValueOfFirstFixedSurface=85000, stepUnits=1, forecastTime=24)
    kosu = datetime(2026, 12, 27, tzinfo=U)
    k = hk.kimlik(b)
    assert (k["kosu"], k["saat"], k["donem"], k["alan"], k["yuzey"], k["turev"]) == (kosu, 24, 0, (0, 0, 0), (100, 85000.0), None)
    hk.denetle(b, "ifs", "t850", kosu, 24)
    for yanlis in (("ifs", "t850", kosu, 30), ("ifs", "t700", kosu, 24), ("ifs", "z850", kosu, 24), ("ifs", "t850", datetime(2026, 12, 26, tzinfo=U), 24), ("ecort", "t850", kosu, 24)):
        with pytest.raises(ValueError):
            hk.denetle(b, *yanlis)
    tam = hk.tam_coz(b, "S")
    assert tam.shape == (145, 335) and np.array_equal(hk.bas_coz(b[:int(len(b) * .6)], "S"), tam) and np.abs(tam[2, 2] - a[10, 180]) < .01      # 85° K, 90° B
    with pytest.raises(hk.kismi.Kisa):
        hk.bas_coz(b[:int(len(b) * .3)], "S")


def test_gfs_kari_seyrek_kareler_arasinda_da_her_dilimi_toplar(monkeypatch, tmp_path):
    """10. günden sonra kare 12 saatte birdir, kar dilimi 6 saattir: aradaki dilim atlanmaz, eksik dilimden sonra birikim yazılmaz."""
    kay = {}
    monkeypatch.setattr(ha, "_kare", lambda o, ad, s: {(ad, "g"): np.full((2, 2), 1.0 if s else 0.0)} if s != kay.get("yok") else (_ for _ in ()).throw(KeyError("tp6")))
    monkeypatch.setattr(ha, "_topla", lambda klasor, urun, X, S, k: {"X": X, "S": S})
    t = datetime(2026, 12, 29, tzinfo=timezone.utc)
    S = ha.saatler(ha.A6, "gfs", 0)
    A, E = ha.uret(str(tmp_path), "gfs", t, t, "sf", S)
    assert A["S"]["sf"] == S and [float(x[0, 0]) for x in A["X"]["sf", "g"]] == [s / 6 for s in S] and not E
    kay["yok"] = 258
    A, E = ha.uret(str(tmp_path), "gfs", t, t, "sf", S)
    assert A["S"]["sf"][-1] == 252 and E[0]["saat"][0] == 258 and E[0]["saat"][-1] == 384
    assert set(range(6, 385, 6)) <= set(ha.istek("gfs")["tp6", "N"]) & set(ha.istek("gfs")["cs", "N"])
