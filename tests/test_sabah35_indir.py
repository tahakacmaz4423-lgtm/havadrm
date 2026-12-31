"""7L tek indirme: istek listeleri, kesim, süre sınırı, dosya biçimi ve ana küpten çevirme. Ağ kullanmaz."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from araclar import canli7i as cn
from havadrm import config, gunluk35_yayin, motor7g_sabah
from havadrm.sabah35 import gun as gn, indir as i, kup
from havadrm.sources import arsiv, ek7g, ek7i

U = timezone.utc
GUN, KESIM = "2026-12-30", datetime(2026, 12, 30, 5, 41, tzinfo=U)
D0 = datetime(2026, 12, 30, tzinfo=U)
D = D0.date()


def _yanit(an: datetime | None):
    return SimpleNamespace(headers={"last-modified": an.strftime("%a, %d %b %Y %H:%M:%S GMT")} if an else {}, content=b"", text="")


@pytest.fixture
def yer(tmp_path, monkeypatch):
    monkeypatch.setattr(i, "CANLI", tmp_path / "canli")
    monkeypatch.setattr(i, "SEKTOR", tmp_path / "sektor")
    monkeypatch.setattr(gn, "YER", tmp_path / "7l" / "gun")
    (tmp_path / "7l" / "gun").mkdir(parents=True)
    return tmp_path


# --- istek listeleri --------------------------------------------------------------------------------------

def test_ilk_komutun_biraktigi_alan_yeniden_istenmez():
    r = D0 - timedelta(1)
    A = ek7g.adimlar("gefs", r)[0]
    bos, dolu = i.istek("gefs", r, D, {}), i.istek("gefs", r, D, {a: dict.fromkeys(A) for a in ("z500", "t850", "msl", "u850", "v850", "z50")})
    assert bos[24]["z500"] == ("dunya", "b", "sektor", "harita") and dolu[24]["z500"] == ("harita",)
    assert "u850" not in dolu[24] and "z50" not in dolu[24] and dolu[24]["u250"] == "sektor"
    uzak = dolu[24 * 30]
    assert "z500" not in uzak and set(uzak) == {"u250", "yagis"}                 # 17. günden sonra 1° harita ve v250 yok


def test_eski_kosularda_yagis_yalniz_onuncu_gunden_sonra():
    for geri in (2, 3):
        I = i.istek_eski(geri)
        assert min(s for s, w in I.items() if "yagis" in w) == 24 * (10 + geri) + 6      # D+11'in ilk altı saati
        assert all({"z500", "t850", "msl", "u250"} <= set(I[24 * d]) for d in ek7i.GUN)


def test_yayimlanmamis_gun_istenmez():
    I = i.istek_yeni(10)
    assert max(I) == 240 and set(I[240]) == {"z500", "t850", "msl", "u250", "yagis"} and set(I[234]) == {"yagis"}


# --- kesim ------------------------------------------------------------------------------------------------

def test_ecmwf_kosusu_son_dosyasinin_yayinina_gore_secilir(monkeypatch):
    """12Z koşusunun son dosyası kesimden bir dakika sonra çıktıysa bir önceki koşu kullanılır."""
    def al(url, rng=None, head=False, bitis=None):
        r = next(t for t in (D0 - timedelta(hours=12 * k) for k in range(8)) if f"{t:%Y%m%d%H}0000-" in url)
        return None if r == D0 else _yanit(KESIM + timedelta(minutes=1) if r.hour == 12 and r.day == 29 and url.endswith("grib2") else r + timedelta(hours=9))
    monkeypatch.setattr(arsiv, "_get", al)
    assert i.ec_kosu("ifs", KESIM)[0] == D0 - timedelta(1)
    monkeypatch.setattr(arsiv, "_get", lambda *a, **k: None)
    assert i.ec_kosu("ifs", KESIM) is None


def test_gefs_gunu_kesintisiz_sayilir(monkeypatch):
    Y = [f"2026-12-30T05:{m:02d}Z" for m in (10, 20, 41, 42)] + ["2026-12-30T05:00Z"] + [None] * 30
    monkeypatch.setattr(ek7i, "gefs_yayin", lambda run, *a, **k: Y)
    assert i.gefs_gun(D0, KESIM) == 3 and i._yetisen(Y, KESIM) == 3
    assert i._yetisen([Y[0], None, Y[1]], KESIM) == 1


def test_kesimden_sonraki_dosya_kullanilmaz(monkeypatch):
    """Dizin kesimden sonra yayımlanmışsa o dosyadan ileti istenmez."""
    istek = []

    def al(url, rng=None, head=False, bitis=None):
        istek.append(url)
        y = _yanit(KESIM + timedelta(seconds=1))
        y.text = "1:0:d=2026123000:HGT:500 mb:24 hour fcst:ENS=+1\n2:100:d=2026123000:TMP:850 mb:24 hour fcst:ENS=+1\n"
        y.content = y.text.encode()
        return y
    monkeypatch.setattr(arsiv, "_get", al)
    T = ek7g.dizin(("gefs", D0, "https://x/f024", {"z500": ("b",)}, 1, 24), kesim=KESIM)
    assert len(istek) == 1 and not [t for t in T if t[0] not in ("#", "@")] and any(t[0] == "@" for t in T)


def test_kesimden_sonraki_durum_dosyasi_okunmaz(monkeypatch):
    monkeypatch.setattr(arsiv, "_get", lambda *a, **k: _yanit(KESIM + timedelta(minutes=5)))
    assert ek7i.gfs_ileti(D0, "z500", KESIM) is None
    assert ek7i._gec(_yanit(None), KESIM) and not ek7i._gec(_yanit(KESIM), KESIM) and not ek7i._gec(_yanit(None), None)


def test_deniz_olcumu_gecikirse_gercek_gunuyle_kullanilir(monkeypatch, tmp_path):
    """ERA5T D−7'yi vermiyorsa en çok üç gün eskisi okunur ve gerçek günü yazılır; o da yoksa alan boştur."""
    monkeypatch.setattr(cn, "KOK", tmp_path)
    monkeypatch.setattr(ek7i, "gfs_ileti", lambda t, ad, kesim=None: np.full((361, 720), 5.0, "f4"))
    for son, beklenen in (("2026-12-23", "2026-12-23"), ("2026-12-21", "2026-12-21"), ("2026-12-10", None)):
        monkeypatch.setattr(cn, "era_an", lambda ad, t, kesim=None: np.full((721, 1440), 8.0, "f4") if t < datetime.fromisoformat(son + "T00:00+00:00") + timedelta(days=1, hours=1) else None)
        (tmp_path / "2026-12-30" / "durum.npz").unlink(missing_ok=True)
        cn.durum("2026-12-30", kesim=KESIM)
        from havadrm.analysis import durum7i
        X = durum7i.oku(tmp_path / "2026-12-30" / "durum.npz")
        assert i._bilgi(tmp_path / "2026-12-30" / "durum.npz")["son_deniz_kar"] == beklenen
        assert np.isfinite(X["sst"][0]).any() == bool(beklenen) and not np.isfinite(X["sst"][1:]).any() and X["sst"].shape[0] == 7



# --- ilk komutun klasörü ----------------------------------------------------------------------------------

def test_ilk_komutun_yazdigi_alan_uye_sirasiyla_okunur(tmp_path):
    """`arsiv.dunya_yaz`ın dosyası; inmeyen üye NaN kalır, üyelerinin onda birinden çoğu eksik olan adım hiç sayılmaz."""
    from havadrm.analysis import anomali
    r, n = D0 - timedelta(1), anomali.SHAPE[0] * anomali.SHAPE[1]
    uye = [m for m in ek7g.KOSU["gefs"][1] if m != 5]
    got = {("z500", m, r, s): np.full(3 + n, 100 * m + s / 24, "f4") for m in uye for s in (24, 48) if s == 24 or m > 9}
    arsiv.dunya_yaz(tmp_path, "gfs05", got, uye, 3)
    v = i.dunya_oku(tmp_path, "gefs", r)
    assert {a: sorted(x) for a, x in v.items()} == {"z500": [24]}
    x, sira = v["z500"][24], list(ek7g.KOSU["gefs"][1])
    assert x.shape == (31, *anomali.SHAPE) and (x[sira.index(7)] == 701).all() and np.isnan(x[sira.index(5)]).all()
    assert i.dunya_oku(tmp_path, "ifs", r) == {} == i.dunya_oku(None, "gefs", r)


# --- dosyalar ---------------------------------------------------------------------------------------------

def _sahte_indir(gec_adim: int | None = None, cagri: list | None = None):
    """Her ızgaraya üye + adım/1000 yazan indirme; gec_adim'den sonrası kesimde yayımlanmamıştır."""
    def indir(ad, run, istek, ex, klasor=None, sakla=True, kesim=None, bitis=None):
        if cagri is not None:
            cagri.append((ad, run, istek))
        n, R, Y = len(ek7g.KOSU[ad][1]), {}, {}
        for s, w in istek.items():
            if gec_adim and s > gec_adim:
                Y[s] = None
                continue
            Y[s] = (run + timedelta(hours=5)).isoformat()
            for a, Z in w.items():
                for z in (Z,) if isinstance(Z, str) else Z:
                    taban = {"z500": 5400, "t850": 268, "msl": 101500}.get(a, 0)
                    R[(a, s) if isinstance(Z, str) else (a, z, s)] = np.broadcast_to(np.arange(n, dtype="f4")[:, None, None] * (.25 if a == "yagis" else 1) + taban, (n, *ek7g.BICIM[z])).astype("f4")
        return R, {"istek": len(istek), "bayt": 1, "yayin": Y}
    return indir


def test_gefs_dosyasi_yukleyicinin_bekledigi_bicimde(yer, monkeypatch):
    monkeypatch.setattr(ek7g, "indir", _sahte_indir(240))
    monkeypatch.setattr(i, "gefs_gun", lambda run, kesim, bitis: 11)
    monkeypatch.setattr(ek7i, "gefs_yayin", lambda *a, **k: [None] * 35)
    o = i.gefs("gefs_d", GUN, KESIM, None, None, 0)
    X, H = cn.oku(yer / f"canli/{GUN}/gefs_20261230.npz"), cn.oku(yer / f"canli/{GUN}/gefs1_D.npz")
    assert o["son_gun"] == X["bilgi"]["son_gun"] == X["bilgi"]["sabah_son_gun"] == 10 and len(X["bilgi"]["yayin"]) == 35
    assert all(X[a].shape == (31, 35, 25, 89) for a in ("z500", "t850", "msl", "u250", "yagis")) and H["z500"].shape == (31, 35, 71, 166)
    assert X["z500"][3, 9, 0, 0] == 5403 and np.isnan(X["z500"][:, 10:]).all() and X["yagis"][4, 0, 0, 0] == pytest.approx(4)      # dört altı saatliğin toplamı
    assert X["t850"][0, 0, 0, 0] == pytest.approx(268 - 273.15, abs=.01) and X["msl"][0, 0, 0, 0] == pytest.approx(1015, abs=.02)


def test_dunku_kosu_motorun_sektor_dosyasini_da_yazar(yer, monkeypatch):
    L = []
    monkeypatch.setattr(ek7g, "indir", _sahte_indir(cagri=L))
    monkeypatch.setattr(i, "gefs_gun", lambda run, kesim, bitis: 35)
    r = D0 - timedelta(1)
    A = ek7g.adimlar("gefs", r)[0]
    monkeypatch.setattr(i, "dunya_oku", lambda k, ad, run: {"z500": {s: np.full((31, 61, 144), 5000 + s, "f4") for s in A}})
    o = i.gefs("gefs", GUN, KESIM, None, None, 0)
    with np.load(yer / "sektor/gefs_2026122900.npz") as z:
        assert set(z.files) == set(ek7g.ALAN) and z["z500"].shape == (31, len(A), 25, 89) and z["z500"][0, A.index(48), 3, 3] == 5048      # ilk komutun alanı sektöre kesilir
    assert (yer / "sektor/gefs_2026122900.msl.npz").exists() and o["son_gun"] == 34 and o["ilk_komuttan"] == len(A)
    assert L[0][2][24]["z500"] == ("harita",) and cn.oku(yer / f"canli/{GUN}/gefs_20261229.npz")["z500"][0, 1, 0, 0] == 5048
    i.gefs("gefs", GUN, KESIM, None, None, 0)
    assert len(L) == 1                                                       # hazır dosya yeniden inmez


def test_dusen_blok_nedeniyle_yazilir_yerine_kosu_konmaz(yer, monkeypatch):
    from araclar import harita7i
    monkeypatch.setattr(i, "_havuz", lambda: __import__("contextlib").nullcontext())
    monkeypatch.setattr(i, "kucukler", lambda gun, kesim, O: O.update(durum={"durum": "tamam"}))
    monkeypatch.setattr(harita7i, "kosular", lambda gun, kesim: {"gfs": {"kosu": D0, "yayin": KESIM}})
    monkeypatch.setattr(i, "ec_kosu", lambda ad, kesim, bitis: (D0 - timedelta(hours=12), "2026-12-29T20:00:00+00:00") if ad == "ifs" else None)

    def ecmwf(*a):
        raise RuntimeError("hiçbir gün inmedi")
    monkeypatch.setattr(i, "ecmwf", ecmwf)
    monkeypatch.setattr(i, "gefs", lambda ad, *a: {"durum": "tamam", "yayin": "2026-12-30T03:19Z", "son_gun": 34})
    i.calistir(GUN, KESIM)
    G, O = gn.oku(GUN), json.loads((yer / f"7l/indirme_{GUN}.json").read_text(encoding="utf-8"))["blok"]
    assert G.run("ifs") is None and G.run("aifs") is None and G.run("gefs") == D0 - timedelta(1) and G.run("gfs") == D0
    assert "hiçbir gün inmedi" in O["ifs"]["neden"] and "tamamlanmış koşu yok" in O["aifs"]["neden"] and O["ec46"]["durum"] == "yok"
    i.calistir(GUN, KESIM, kat=-1)                                            # süre dolmuşsa hiçbir üye bloğu başlamaz
    assert all("süre doldu" in x["neden"] or "koşu yok" in x["neden"] for a, x in json.loads((yer / f"7l/indirme_{GUN}.json").read_text(encoding="utf-8"))["blok"].items() if a in i.BUTCE)


def test_yarida_kesilen_indirmenin_inen_kosulari_durur(yer, monkeypatch):
    from araclar import harita7i
    monkeypatch.setattr(i, "_havuz", lambda: __import__("contextlib").nullcontext())
    monkeypatch.setattr(i, "kucukler", lambda gun, kesim, O: None)
    monkeypatch.setattr(harita7i, "kosular", lambda gun, kesim: {})
    monkeypatch.setattr(i, "ec_kosu", lambda ad, kesim, bitis: (D0 - timedelta(hours=12), "2026-12-29T20:00:00+00:00"))
    monkeypatch.setattr(i, "gefs", lambda ad, *a: {"durum": "tamam", "yayin": "2026-12-30T03:19Z", "son_gun": 34, "bayt": 5})

    def ecmwf(*a):
        raise KeyboardInterrupt                                           # adım tam burada öldürülüyor
    monkeypatch.setattr(i, "ecmwf", ecmwf)
    with pytest.raises(KeyboardInterrupt):
        i.calistir(GUN, KESIM)
    G, o = gn.oku(GUN), json.loads((yer / f"7l/indirme_{GUN}.json").read_text(encoding="utf-8"))
    assert not G.tam and G.run("gefs") == D0 - timedelta(1) and G.run("ifs") is None and not o["tam"] and o["bayt"] == 5


def test_motor_kosulari_gun_kaydindan_alir():
    G = gn.Gun(GUN, "2026-12-30T05:41Z", {"gefs": "2026-12-29T00:00Z", "ifs": None}, {}, {"gefs": 34})
    assert set(motor7g_sabah.gun_kosusu(G)) == {"gefs"}
    G.son_gun["gefs"] = 20
    assert motor7g_sabah.gun_kosusu(G) == {}


def test_dunya_secenegi_raporu_degistirmez(tmp_path, monkeypatch):
    gorulen = []
    monkeypatch.setattr(gunluk35_yayin, "_yayinla", lambda *a: gorulen.append((arsiv.DUNYA, a[4])) or {"files": [1]})
    assert gunluk35_yayin.yayinla("g", "d", str(tmp_path), lambda: 0, dunya=tmp_path / "dunya") == gunluk35_yayin.yayinla("g", "d", str(tmp_path), lambda: 0)
    assert gorulen == [(tmp_path / "dunya", False), (None, False)] and arsiv.DUNYA is None


# --- ana küp ----------------------------------------------------------------------------------------------

def _deger(anahtar, n):
    f, m, r, s = anahtar
    return (np.random.default_rng([ord(f[0]), len(f), ord(f[-1]), m, int(r.timestamp()) // 3600, s]).random(n) * 100).astype("float32")


@pytest.mark.parametrize("an", ["2026-12-30T05:41", "2026-11-26T05:41", "2027-01-15T05:47"])
def test_ana_kupten_cevrilen_kup_indirilenin_aynisidir(an, tmp_path, monkeypatch):
    """main'in kuracağı küpten çevrilen dosya, `arsiv._build`in aynı iletilerden kurduğu dosyayla dizi dizi aynıdır."""
    from havadrm import net
    from havadrm.analysis import anomali
    t = datetime.fromisoformat(an + ":00+00:00")
    d0 = t.replace(hour=0, minute=0)
    for m in (config, arsiv):
        monkeypatch.setattr(m, "simdi", lambda: t)
    rs = [(d0 - timedelta(hours=12 * k), 360) for k in (1, 2, 3)]
    uye = list(range(1, 23))
    monkeypatch.setattr(kup, "UYE", uye)
    monkeypatch.setattr(arsiv, "runs", lambda *a: rs)
    monkeypatch.setattr(arsiv, "_get", lambda *a, **k: None)
    np_, dunya = len(arsiv.all_points()), anomali.points()[::400]
    monkeypatch.setattr(anomali, "points", lambda: dunya)
    monkeypatch.setattr(arsiv, "_index_one", lambda task, *a: [(f, m, *task[3]) for f in task[2] for m in uye])
    monkeypatch.setattr(arsiv, "_fetch_one", lambda k, pts, globe=None, ek=(): [(k, _deger(k, len(pts) + (len(dunya) if globe and k[0] in arsiv.GLOBAL else 0)))])
    monkeypatch.setattr(arsiv, "_parallel", lambda ex, fn, L, *ek: [y for x in L for y in fn(x, *ek)])
    monkeypatch.setattr(arsiv, "ProcessPoolExecutor", lambda *a, **k: __import__("contextlib").nullcontext())
    ilk, son = arsiv._window(15, config.TZ)
    a0 = min(ilk, ilk.replace(hour=0))
    A = kup.ana_plan(rs, a0, son)
    Z, G = {}, {(f, m, r, q): _deger((f, m, r, q), np_ + (len(dunya) if f in arsiv.GLOBAL else 0)) for f, L in A.items() for _, r, s, dt in L for m in uye for q in {s, max(0, s - dt)}}
    for f, L in A.items():
        x = np.stack([np.stack([np.maximum(G[f, m, r, s][:np_] - G[f, m, r, s - dt][:np_], 0) if f in arsiv.ACCUM and s > dt else G[f, m, r, s][:np_] for _, r, s, dt in L]) for m in uye])
        Z |= {f: x, f + "_t": np.array([q[0].timestamp() / 3600 for q in L]), f + "_d": np.array([q[3] for q in L])}
    wk = anomali.weeks(config.today_local())
    hafta = {}
    for f in arsiv.HAFTALIK:
        k = "t850" if f == "tmin" else f
        hafta[f] = [x or None for x in anomali.member_weeks(Z[k + "_t"], lambda j, k=k: np.stack([G[(k, m, *A[k][j][1:3])][np_:] for m in uye]), wk, f == "tmin")]
    arsiv.ortak_uyeler(hafta)
    Z |= {f"h_{f}_{q}": x[1] for f in hafta for q, x in enumerate(hafta[f]) if x} | {f"h_{f}_{q}_g": [g.isoformat() for g in x[0]] for f in hafta for q, x in enumerate(hafta[f]) if x}
    np.savez(tmp_path / f"arsiv_{kup.MODEL}_{rs[0][0]:%Y%m%d%H}_{rs[0][0]:%Y%m%d%H}_{a0:%Y%m%d}_{np_}s.npz", **Z)
    B = {}
    for ad, is_ in (("cevrilen", lambda: kup.cevir(tmp_path)), ("inen", lambda: arsiv._build(kup.MODEL))):
        monkeypatch.setattr(net, "CACHE_DIR", tmp_path / ad)
        s = is_()
        assert ad == "inen" or s == "ana küpten", s
        with np.load(next((tmp_path / ad).glob("*k.npz"))) as z:
            B[ad] = {k: z[k] for k in z.files}
    a, b = B["cevrilen"], B["inen"]
    assert a.keys() == b.keys() and [k for k in a if a[k].shape != b[k].shape or not (a[k] == b[k]).all()] == []


def test_ana_kup_yoksa_ya_da_plani_tutmazsa_yazilmaz(tmp_path, monkeypatch):
    from havadrm import net
    for m in (config, arsiv):
        monkeypatch.setattr(m, "simdi", lambda: KESIM)
    monkeypatch.setattr(net, "CACHE_DIR", tmp_path / "c")
    monkeypatch.setattr(arsiv, "runs", lambda *a: [(D0 - timedelta(hours=12 * k), 360) for k in (1, 2, 3)])
    assert "ana küp yok" in kup.cevir(tmp_path)
    np.savez(tmp_path / f"arsiv_{kup.MODEL}_2026122912_2026122912_20261229_{len(arsiv.all_points())}s.npz", **{f + e: np.zeros((2, 2, 2) if not e else 2) for f in arsiv.EC_FIELD for e in ("", "_t", "_d")})
    assert "planı başka" in kup.cevir(tmp_path) and not (tmp_path / "c").exists()


def test_istekte_ayni_ileti_iki_kez_yoktur():
    for ad, r in (("ifs", D0 - timedelta(hours=12)), ("aifs", D0 - timedelta(hours=6)), ("gefs", D0 - timedelta(1))):
        L = [(s, a) for s, w in i.istek(ad, r, D, {}).items() for a in w]
        assert max(Counter(L).values()) == 1
