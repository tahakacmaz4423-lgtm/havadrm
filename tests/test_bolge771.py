import csv
from datetime import date
import struct

import pytest
from araclar import bolge771 as a

D = date(2025, 1, 1)


def dizi(x, tip="f"):
    return struct.pack(f">II{len(x)}{tip}", len(x), len(x), *x)


def ornek(k="temp", p=850, y=45, x=(20, 30), t=(28125, 28126), v=(273, 274, 275, 276)):
    head = f"""Dataset {{
    Grid {{
     ARRAY:
        Float32 {k}[T = 2][P = 1][Y = 1][X = 2];
     MAPS:
        Float32 T[T = 2];
        Int32 P[P = 1];
        Float32 Y[Y = 1];
        Float32 X[X = 2];
    }} {k};
}} {k};
Data:
"""
    return head.encode() + dizi(v) + dizi(t) + dizi([p], "i") + dizi([y]) + dizi(x)


def test_gercek_eksenler():
    z = a.kesit(ornek(), "temp", D, D+a.b.G)
    assert z[D] == pytest.approx((-.15, .85))
    assert z[D+a.b.G] == pytest.approx((1.85, 2.85))
    raw = ornek("phi", 500, 40, v=(5522, 5520, 5524, 5525))
    assert a.kesit(raw, "phi", D, D+a.b.G)[D] == (5522, 5520)
    assert a.kaynak("phi", D, D+a.b.G).endswith("phi[28125:1:28126][5:1:5][20:1:20][8:4:12]")


@pytest.mark.parametrize("veri", [
    ornek(p=700), ornek(y=40), ornek(x=(30, 20)), ornek(t=(28125, 28125)),
    ornek(t=(28125.5, 28126.5)), ornek(v=(275, 276, 9.999e20, 278)),
    ornek(v=(275, 276, float("nan"), 278)), ornek()[:-1], ornek()+b"a",
    ornek().replace(b"X = 2", b"Y = 2"),
    ornek().replace(b"\x00\x00\x00\x04", b"\x00\x00\x00\x05", 1),
    ornek("phi")
])
def test_yanlis_dap(veri):
    with pytest.raises(ValueError):
        a.kesit(veri, "temp", D, D+a.b.G)


DAS = """Attributes {
 T { String units "days since 1948-01-01 12:00:00"; String standard_name "time";
     String calendar "standard"; Float32 pointwidth 1.0; }
 X { String units "degree_east"; String standard_name "longitude"; }
 Y { String units "degree_north"; String standard_name "latitude"; }
 P { String units "mb"; }
 temp { String standard_name "air_temperature"; String units "Kelvin_scale"; }
}"""


@pytest.mark.parametrize("eski", ["mb", "degree_north", "12:00", "standard_name", "Kelvin_scale", "1.0"])
def test_ustveri(eski):
    a.ustveri(DAS, "temp")
    with pytest.raises(ValueError):
        a.ustveri(DAS.replace(eski, "hata"), "temp")


def satirlar():
    return [a.BASLIK.copy()]+[[str(D+i*a.b.G), i, i+2, 5400+i, 5410+i] for i in range(7)]


def yaz(p, x):
    with p.open("w", newline="") as f:
        csv.writer(f).writerows(x)
    return p


def test_hafta(tmp_path):
    son = [date(2026, 3, 18), date(2026, 3, 25)]
    veri = a.oku(yaz(tmp_path/"d", satirlar()), [D]+son)
    assert a.b.haftalar(veri, [D]+son) == [(D, 4., 5408.)]


@pytest.mark.parametrize("hata", ["eksik", "fazla", "tarih", "birim", "bos", "kaymis", "sonsuz"])
def test_gunluk_ret(tmp_path, hata):
    x = satirlar()
    if hata == "eksik":
        x.pop()
    elif hata == "fazla":
        x.append(x[1])
    elif hata == "tarih":
        x[2][0] = x[1][0]
    elif hata == "birim":
        x[0][2] = "t850_45N30E_K"
    elif hata == "bos":
        x[2][2] = ""
    elif hata == "kaymis":
        x[3][2] = 280
    else:
        x[6][3] = "inf"
    with pytest.raises(ValueError):
        a.oku(yaz(tmp_path/"d", x), [D])


def test_degisen_hedef(tmp_path):
    p = yaz(tmp_path/"yanlis", satirlar())
    with pytest.raises(ValueError, match="hedef"):
        a.uret(p, tmp_path/"d", tmp_path/"son")
    assert not (tmp_path/"son").exists()


@pytest.mark.parametrize("y", [2017, 2018])
def test_sicaklik_parcalari(y):
    d = date(y-1, 12, 1)
    gun = [d+i*a.b.G for i in range(119)]
    parcalar = list(a.parcalar(y, "temp", gun))
    assert [(z-b).days+1 for ad, b, z in parcalar] == [42, 42, 35]
    assert [b+i*a.b.G for ad, b, z in parcalar for i in range((z-b).days+1)] == gun
    assert list(a.parcalar(y, "phi", gun)) == [(str(y)+"phi", gun[0], gun[-1])]
