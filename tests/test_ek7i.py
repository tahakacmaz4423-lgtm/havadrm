"""7I/B canlı girdileri ve yeniden tahmin arşivi: iletinin kimliği, kutu ortalaması, blosc parçasının kısmen açılması, paketleme. Ağ yok."""
import struct
from datetime import datetime, timedelta, timezone

import eccodes
import numpy as np
import pytest

from araclar import arsiv7i_gefs as ar, canli7i
from havadrm.analysis import fizik7g as f
from havadrm.sources import ek7i, kismi
from tests.test_kismi import O, uret

RUN = datetime(2026, 12, 29, tzinfo=timezone.utc)


def yagis(sablon: int = 11, bas: int = 18, son: int = 24, **ek) -> bytes:
    h = eccodes.codes_grib_new_from_samples("regular_ll_sfc_grib2")
    t = RUN + timedelta(hours=son)
    for k, v in ({"productDefinitionTemplateNumber": sablon, "Ni": 720, "Nj": 361, "latitudeOfFirstGridPointInDegrees": 90, "latitudeOfLastGridPointInDegrees": -90, "longitudeOfFirstGridPointInDegrees": 0,
                  "longitudeOfLastGridPointInDegrees": 359.5, "iDirectionIncrementInDegrees": .5, "jDirectionIncrementInDegrees": .5, "dataDate": 20261229, "dataTime": 0, "discipline": 0, "parameterCategory": 1, "parameterNumber": 8,
                  "typeOfFirstFixedSurface": 1, "indicatorOfUnitOfTimeRange": 1, "forecastTime": bas, "yearOfEndOfOverallTimeInterval": t.year, "monthOfEndOfOverallTimeInterval": t.month, "dayOfEndOfOverallTimeInterval": t.day,
                  "hourOfEndOfOverallTimeInterval": t.hour, "minuteOfEndOfOverallTimeInterval": 0, "secondOfEndOfOverallTimeInterval": 0, "numberOfTimeRange": 1, "typeOfStatisticalProcessing": 1, "indicatorOfUnitForTimeRange": 1,
                  "lengthOfTimeRange": son - bas, "packingType": "grid_complex_spatial_differencing", "bitsPerValue": 16} | ({"number": 5} if sablon == 11 else {}) | ek).items():
        eccodes.codes_set(h, k, v)
    la = np.repeat(90 - .5 * np.arange(361), 720)
    eccodes.codes_set_values(h, la + 100.)
    b = eccodes.codes_get_message(h)
    eccodes.codes_release(h)
    return b


@pytest.mark.parametrize("sablon,uye", [(11, 5), (8, 0)])
def test_birikimin_kimligi(sablon, uye):
    assert ek7i.birikim_kimlik(yagis(sablon)) == {"kosu": RUN, "saat": 24, "uye": uye, "alan": (0, 1, 8), "sure": 6}


def test_baska_birikim_reddedilir():
    b = yagis()
    x = ek7i.kutu(ek7i.yagis_coz(b, RUN, 24, 5))
    assert x.shape == (25, 89) and np.abs(x - (f.LA[:, None] + 100)).max() < .06          # doğrusal alanın kutu ortalaması düğümün değeridir (cos ağırlığı 80° K'de 0,05° kaydırır)
    for run, saat, uye in ((RUN - timedelta(days=1), 24, 5), (RUN, 30, 5), (RUN, 24, 4)):
        with pytest.raises(ValueError):
            ek7i.yagis_coz(b, run, saat, uye)
    with pytest.raises(ValueError):                                       # 24 saatlik toplam altı saatlik yerine geçmez
        ek7i.yagis_coz(yagis(bas=0), RUN, 24, 5)
    with pytest.raises(kismi.Tam):                                        # ortalama, birikim değildir
        ek7i.birikim_kimlik(yagis(typeOfStatisticalProcessing=0))
    with pytest.raises(kismi.Tam):
        ek7i.birikim_kimlik(uret("grid_simple", 16, 1))


def test_kutu_agirliklari_ve_noktalari():
    assert np.allclose(ek7i.KUTU_AGIR.sum(1), 1) and len(ek7i.KUTU_NOKTA) == 25 * 89 * 25
    assert ek7i.KUTU_NOKTA[0] == (79., -91.) and ek7i.KUTU_NOKTA[-1] == (21., 131.)
    assert len(ek7i.H_NOKTA) == 66 * 166 and ek7i.H_NOKTA[-1] == (20., 75.)


@pytest.mark.parametrize("cname,oynak", [("lz4", 0), ("zstd", 0), ("lz4", 1)])      # sonuncusu sıkışmaz: blosc onu olduğu gibi saklar
def test_blosc_parcasi_kismen_acilir(cname, oynak, monkeypatch):
    nc = pytest.importorskip("numcodecs")
    x = np.random.default_rng(1).normal(size=(37, 200, 300))
    x = (x if oynak else x.cumsum(2).round()).astype("<f4")
    b = nc.Blosc(cname=cname, clevel=5, shuffle=1).encode(x.tobytes())
    inen = []
    monkeypatch.setattr(ek7i.arsiv, "_get", lambda u, r: inen.append(r[1] - r[0]) or type("R", (), {"content": b[r[0]:r[1]]}))
    n = 200 * 300 * 4
    for k in (0, 17, 36):
        assert ek7i._blosc_ara("", n * k, n, b[:16384]) == x[k].tobytes()
    assert max(inen) < len(b)
    if not oynak:
        with pytest.raises(ValueError):
            ek7i._blosc_ara("", 0, n, b[:20])


def test_arco_saat_numarasi_ve_bos_saat(monkeypatch):
    nc = pytest.importorskip("numcodecs")
    U = []
    monkeypatch.setattr(ek7i.arsiv, "_get", lambda u, r=None: U.append(u) or type("R", (), {"content": nc.Blosc().encode(np.full((721, 1440), np.nan, "<f4").tobytes())}))
    assert ek7i.arco("snow_depth", datetime(1900, 1, 2, 3, tzinfo=timezone.utc)) is None and U[0].endswith("/snow_depth/27.0.0")      # depo gelecek saatleri NaN ile doldurur


def test_yayin_ani_son_yazilan_uyenindir(monkeypatch):
    """Ortadaki bir üye son numaralıdan geç çıkarsa vade onunla yayımlanmış sayılır; üyesi eksik vade yayımlanmamıştır."""
    def bas(url, head=False, bitis=None):
        m = 0 if "gec00" in url else int(url.split("gep")[1][:2])
        d = int(url.split(".f")[1][:3]) // 24
        if d == 3 and m == 12 or d > 3:
            return None
        dk = 47 if (d, m) == (2, 25) else 30 + m // 4
        return type("R", (), {"headers": {"last-modified": f"Thu, 26 Nov 2026 05:{dk:02d}:41 GMT"}})
    monkeypatch.setattr(ek7i.arsiv, "_get", bas)
    Y = ek7i.gefs_yayin(datetime(2026, 11, 26, tzinfo=timezone.utc))
    assert len(Y) == 35 and Y[:4] == ["2026-11-26T05:38Z", "2026-11-26T05:48Z", None, None]      # dakika yukarı yuvarlanır


def test_paketleme_geri_acilir(tmp_path):
    r = np.random.default_rng(2)
    X = {"z500": r.uniform(4700, 5990, (2, 3)), "t850": r.uniform(-50, 40, (2, 3)), "msl": r.uniform(930, 1075, (2, 3)), "yagis": r.uniform(0, 300, (2, 3)), "u250": r.uniform(-60, 120, (2, 3))}
    X["msl"][0, 1] = np.nan
    canli7i.yaz(tmp_path / "a.npz", {"gun": "x"}, X)
    Y = canli7i.oku(tmp_path / "a.npz")
    for a, x in X.items():
        assert np.array_equal(np.isnan(x), np.isnan(Y[a])) and np.nanmax(np.abs(x - Y[a])) <= .51 / canli7i.CARPAN[a]
    canli7i.yaz(tmp_path / "s.npz", {}, {"msl": np.array([-17.2, 18.3])}, sapma=True)      # sapma 1000 eklenmeden saklanır
    assert np.allclose(canli7i.oku(tmp_path / "s.npz")["msl"], [-17.2, 18.3], atol=.011)
    assert not list(tmp_path.glob("yarim*"))


def test_arsiv_kosulari_carsamba_ve_kis():
    L = ar.kosular()
    assert len(L) == len(set(L)) == 343 and {t.weekday() for t in L} == {2} and {t.month for t in L} == {11, 12, 1, 2}
    assert min(L).year == 2000 and max(L).year == 2019
    assert {t.year for t in L[:172]} == set(range(2000, 2020))            # yarım arşiv de her yılı kapsar


def test_arsiv_adresi():
    t = datetime(2018, 1, 3, tzinfo=timezone.utc)
    assert ar.adres(t, 0, "tmp_pres", False).endswith("/2018/2018010300/c00/Days%3A1-10/tmp_pres_2018010300_c00.grib2")
    assert ar.adres(t, 7, "apcp_sfc", True).endswith("/2018/2018010300/p07/Days%3A10-35/apcp_sfc_2018010300_p07.grib2")


def test_hizli_cozum_kismi_ile_ayni():
    if ar._derle() is None:
        pytest.skip("derleyici yok")
    P = ek7i.B_NOKTA + ek7i.H_NOKTA
    L = [(O / "gefs_t850.grib2").read_bytes()] + [uret("grid_complex_spatial_differencing", bit, t, orderOfSpatialDifferencing=der) for bit in (8, 12, 20) for t in (0, 1) for der in (1, 2)]
    for b in L:
        assert np.array_equal(ar.coz(b, P), kismi.coz(b, P))
        for pay in np.linspace(.02, 1, 40):                               # yetmeyen parçada ikisi de aynı yerde `Kisa` der
            s = []
            for g in (ar.coz, kismi.coz):
                try:
                    s.append(g(b[:int(len(b) * pay)], P))
                except kismi.Kisa:
                    s.append(None)
            assert (s[0] is None) == (s[1] is None) and (s[0] is None or np.array_equal(*s))
    with pytest.raises(kismi.Tam):
        ar.coz(uret("grid_simple", 16, 1), P)
    with pytest.raises(ValueError):
        ar.coz(L[1], P, {"uye": 6})
    assert ar.coz(L[1], P, {"uye": 7}).shape == (len(P),)
