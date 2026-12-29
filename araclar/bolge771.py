"""7D.7.1 • IRI CDAS-1 günlük kesitini ağsız denetle ve 7D.7 ile haftaya çevir."""
import argparse
import csv
import hashlib
import re
import struct
from datetime import date
from pathlib import Path

from araclar import bolge77 as b

KOK = "https://iridl.ldeo.columbia.edu/SOURCES/.NOAA/.NCEP-NCAR/.CDAS-1/.DAILY/.Intrinsic/.PressureLevel/"
E = date(1948, 1, 1)  # Günlük ortalamanın zaman etiketi 12 UTC
HEDEF = "59d9e1e7709b4594e2e2b32fe0b70d6bd5a7ad0985830383de94724574089488"
BASLIK = ["gun_utc", "t850_45N20E_C", "t850_45N30E_C", "z500_40N20E_gpm", "z500_40N30E_gpm"]
BILGI = {"temp": ("air_temperature", "Kelvin_scale", 850, 45, 2, 18),
         "phi": ("geopotential_height", "gpm", 500, 40, 5, 20)}


def kaynak(k, ilk, son):
    p, y = BILGI[k][-2:]
    a, z = (ilk-E).days, (son-E).days
    return KOK + f".{k}/dods.dods?{k}[{a}:1:{z}][{p}:1:{p}][{y}:1:{y}][8:4:12]"


def ustveri(das, k):
    ad, birim = BILGI[k][:2]
    for alan, nitelik in {
        "T": {"units": "days since 1948-01-01 12:00:00", "calendar": "standard",
              "pointwidth": "1.0", "standard_name": "time"},
        "P": {"units": "mb"},
        "X": {"units": "degree_east", "standard_name": "longitude"},
        "Y": {"units": "degree_north", "standard_name": "latitude"},
        k: {"units": birim, "standard_name": ad}
    }.items():
        blok = re.findall(r"\b"+alan+r"\s*\{([^{}]*)\}", das)
        if len(blok) != 1 or re.search(r"\b(scale_factor|add_offset)\b", blok[0]):
            raise ValueError("Üst veri " + alan)
        for a, v in nitelik.items():
            if re.findall(r'\b'+a+r'\s+"?([^";]+)"?;', blok[0]) != [v]:
                raise ValueError(alan+" "+a)


def denetle(k, iki):
    lo, hi = {"temp": (-65, 60), "phi": (4300, 6200)}[k]
    if len(iki) != 2 or not all(lo <= x <= hi for x in iki):
        raise ValueError("Geçersiz hücre")


def kesit(raw, k, ilk, son):
    """Tek ızgaralı DAP2 sorgusu. Şema ve iki adet XDR uzunluğu sabit."""
    n = (son-ilk).days+1
    if not 1 <= n <= 150 or son > b.SON or len(raw) > 8192:
        raise ValueError("Kapsam")
    head, body = raw.split(b"Data:\n", 1)
    beklenen = f"""Dataset {{ Grid {{ ARRAY: Float32 {k}[T = {n}][P = 1][Y = 1][X = 2];
    MAPS: Float32 T[T = {n}]; Int32 P[P = 1]; Float32 Y[Y = 1]; Float32 X[X = 2]; }} {k}; }} {k};"""
    if head.decode("ascii").split() != beklenen.split() or len(body) != 56+12*n:
        raise ValueError("DAP2 boyutları")
    i = 0

    def oku(sayi, tip="f"):
        nonlocal i
        if struct.unpack_from(">II", body, i) != (sayi, sayi):
            raise ValueError("DAP2 uzunluğu")
        grup = struct.unpack_from(f">{sayi}{tip}", body, i+8)
        i += 8+4*sayi
        return grup

    deger, t, p, y, x = oku(n*2), oku(n), oku(1, "i"), oku(1), oku(2)
    if (p[0], y[0]) != BILGI[k][2:4] or x != (20, 30):
        raise ValueError("Yanlış seviye veya hücre")
    if t != tuple(range((ilk-E).days, (son-E).days+1)):
        raise ValueError("Günler")
    fark = 273.15 if k == "temp" else 0
    out = {}
    for j in range(n):
        iki = tuple(v-fark for v in deger[2*j:2*j+2])
        denetle(k, iki)
        out[ilk+j*b.G] = iki
    return out


def gereken(D):
    return [d+j*b.G for d in D if d+6*b.G <= b.SON for j in range(7)]


def kislar(D):
    yillar = {}
    for d in gereken(D):
        yillar.setdefault(d.year + (d.month > 6), []).append(d)
    return yillar


def parcalar(y, k, gun):
    # Bu iki kesit üç küçük sorgu ile alındı. Günleri ayrı ayrı doğrula.
    if y in (2017, 2018) and k == "temp":
        for a in range((gun[0]-E).days, (gun[-1]-E).days+1, 42):
            z = min(a+41, (gun[-1]-E).days)
            yield f"{y}{k}_{a}_{z}", E + a*b.G, E + z*b.G
    else:
        yield f"{y}{k}", gun[0], gun[-1]


def seri(depo, y, k, gun):
    out = {}
    for ad, bas, son in parcalar(y, k, gun):
        blok = kesit((depo/ad).read_bytes(), k, bas, son)
        if out.keys() & blok.keys():
            raise ValueError("Çakışan kesitler")
        out.update(blok)
    if len(out) != (gun[-1]-gun[0]).days+1 or any(d not in out for d in gun):
        raise ValueError("Parça eksik")
    return out


def arsiv(depo, D):
    for k in BILGI:
        ustveri((depo/(k+".das")).read_text(encoding="utf8"), k)
    for y, gun in kislar(D).items():
        t, z = [seri(depo, y, k, gun) for k in BILGI]
        for d in gun:
            yield (d, *t[d], *z[d])


def oku(p, D):
    veri = {"air": {}, "hgt": {}}
    with p.open(encoding="utf8", newline="") as f:
        r = csv.reader(f)
        if next(r, []) != BASLIK:
            raise ValueError("Birim veya hücre başlığı")
        for d in gereken(D):
            row = next(r, [])
            if len(row) != 5 or row[0] != d.isoformat():
                raise ValueError("Eksik veya kaymış gün " + str(d))
            v = tuple(map(float, row[1:]))
            denetle("temp", v[:2])
            denetle("phi", v[2:])
            veri["air"][d], veri["hgt"][d] = v[:2], v[2:]
        if next(r, None) is not None:
            raise ValueError("Fazla kayıt")
    return veri


def uret(hedef, gunluk, cikti, depo=None):
    if hashlib.sha256(hedef.read_bytes()).hexdigest() != HEDEF:
        raise ValueError("7D.7 hedef dosyası değişmiş")
    D = b.tarihler(hedef)
    if depo is not None:
        rows = list(arsiv(depo, D))
        with gunluk.open("x", encoding="utf8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(BASLIK)
            w.writerows(rows)
    veri = oku(gunluk, D)
    rows = b.haftalar(veri, D)
    if len(rows) != 459:
        raise ValueError("Eksik hafta")
    b.cikti(cikti, rows)
    print(f"{len(veri['air'])} gün, {len(rows)}/{len(D)} hafta. {rows[0][0]} – {rows[-1][0]+6*b.G}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for sec in ("hedef", "gunluk", "cikti", "depo"):
        p.add_argument("--"+sec, type=Path, required=sec!="depo")
    uret(**vars(p.parse_args()))
