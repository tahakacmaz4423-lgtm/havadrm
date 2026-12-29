"""GRIB2 iletisinin yalnız başını indirip çözen okuma: satırlar kuzeyden güneye dizilidir, gereken en güney satırdan sonrası indirilmez.

Değerler eccodes'un tam iletiden verdiğiyle bit bit aynıdır (`tests/test_kismi.py`); yalnız iki paketleme tanınır:
  5.42  CCSDS/AEC (ECMWF IFS ve AIFS): akış baştan sırayla açılır; kaç değer çıktığını libaec söyler
  5.3   karmaşık paketleme + uzaysal fark (NOAA GEFS): öbek tabloları baştadır, değerler sırayla gelir
Tanınmayan ızgara, paketleme ya da bit haritası `Tam` hatası verir: çağıran bütün iletiyi ister. İndirilen parça yetmezse `Kisa` hatası gelir; eksik değer uydurulmaz.
"""
from __future__ import annotations

import ctypes
import struct
from datetime import datetime, timezone
from functools import lru_cache

import numpy as np

class Kisa(Exception):
    """İndirilen parça istenen satırlara yetmiyor."""


class Tam(Exception):
    """Bu ileti parça parça okunamaz."""


class _Akis(ctypes.Structure):
    _fields_ = [("next_in", ctypes.c_char_p), ("avail_in", ctypes.c_size_t), ("total_in", ctypes.c_size_t), ("next_out", ctypes.c_void_p), ("avail_out", ctypes.c_size_t), ("total_out", ctypes.c_size_t),
                ("bits_per_sample", ctypes.c_uint), ("block_size", ctypes.c_uint), ("rsi", ctypes.c_uint), ("flags", ctypes.c_uint), ("state", ctypes.c_void_p)]


@lru_cache(1)
def _aec():
    """libaec, eccodes'un kendi yanında getirdiği kütüphane; yoksa kısmi okuma yapılmaz."""
    import ctypes.util
    from pathlib import Path
    L = []
    try:
        import eccodeslib
        L = [str(p) for q in {Path(eccodeslib.__file__).parent, *(Path(x) for x in eccodeslib.__path__)} for p in q.glob("lib*/libaec.so*")]
    except ImportError:
        pass
    for p in [*L, ctypes.util.find_library("aec"), "libaec.so.0"]:
        if p:
            try:
                k = ctypes.CDLL(p)
                k.aec_decode_init.argtypes = [ctypes.POINTER(_Akis)]
                k.aec_decode.argtypes = [ctypes.POINTER(_Akis), ctypes.c_int]
                k.aec_decode_end.argtypes = [ctypes.POINTER(_Akis)]
                return k
            except (OSError, AttributeError):
                continue
    raise Tam("libaec yok")


def _isaretli(x: int, bit: int) -> int:
    """GRIB2 işaret-büyüklük tamsayısı."""
    s = 1 << (bit - 1)
    return -(x & (s - 1)) if x & s else x


def _bolumler(b: bytes) -> dict[int, tuple[int, int]]:
    """{bölüm: (başlangıç, boy)}; 7. bölümün verisi yarım olabilir."""
    if b[:4] != b"GRIB" or b[7] != 2:
        raise Tam("GRIB2 değil")
    p, S = 16, {}
    while True:
        if len(b) < p + 5:
            raise Kisa
        n, k = struct.unpack(">IB", b[p:p + 5])
        if k in S or not 1 <= k <= 7:
            raise Tam(f"bölüm sırası {k}")
        S[k] = (p, n)
        if k == 7:
            return S
        p += n
        if len(b) < p:
            raise Kisa


def _izgara(b: bytes, p: int) -> tuple[int, int, float, float, float]:
    u = lambda o, n: int.from_bytes(b[p + o - 1:p + o - 1 + n], "big")
    if u(13, 2) != 0 or u(39, 4) not in (0, 0xFFFFFFFF) or u(72, 1) != 0:       # düzenli enlem–boylam, milyonda bir derece, batıdan doğuya, kuzeyden güneye
        raise Tam("ızgara")
    la0, la1 = (_isaretli(u(o, 4), 32) / 1e6 for o in (47, 56))
    if la0 <= la1 or u(64, 4) != u(68, 4):
        raise Tam("tarama yönü")
    return u(31, 4), u(35, 4), la0, _isaretli(u(51, 4), 32) / 1e6, u(64, 4) / 1e6


def _bitler(b: bytes, bas: int, n: int, w: int) -> np.ndarray:
    """bas bitinden başlayan n adet w bitlik işaretsiz tamsayı."""
    if not w:
        return np.zeros(n, "int64")
    if len(b) * 8 < bas + n * w:
        raise Kisa
    y = np.unpackbits(np.frombuffer(b, "uint8", count=(bas + n * w + 7) // 8 - bas // 8, offset=bas // 8))[bas % 8:bas % 8 + n * w].reshape(n, w)
    return y @ (1 << np.arange(w - 1, -1, -1, dtype="int64"))


def _ccsds(b: bytes, p5: int, p7: int, n: int) -> np.ndarray:
    u = lambda o, k: int.from_bytes(b[p5 + o - 1:p5 + o - 1 + k], "big")
    bit, bayrak, blok, rsi = u(20, 1), u(22, 1), u(23, 1), u(24, 2)
    if not 1 <= bit <= 24:
        raise Tam("bit sayısı")
    boy = 1 if bit <= 8 else 2 if bit <= 16 else 4
    bayrak = bayrak & ~(1 | 4 | 2)                                         # işaretsiz, değerler küçük uçlu ve 3 bayt yerine 4 bayt çıkar
    veri, cik = b[p7 + 5:], np.empty(n, {1: "u1", 2: "<u2", 4: "<u4"}[boy])
    k, s = _aec(), _Akis()
    s.next_in, s.avail_in, s.next_out, s.avail_out = veri, len(veri), cik.ctypes.data, cik.nbytes
    s.bits_per_sample, s.block_size, s.rsi, s.flags = bit, blok, rsi, bayrak
    if k.aec_decode_init(ctypes.byref(s)):
        raise Tam("aec")
    try:
        h = k.aec_decode(ctypes.byref(s), 0)
        if h:
            raise Tam(f"aec {h}")
        if s.avail_out:
            raise Kisa
    finally:
        k.aec_decode_end(ctypes.byref(s))
    return cik.astype("int64")


def _fark(b: bytes, p5: int, p7: int, n: int) -> np.ndarray:
    """Şablon 5.3: öbeklerin taban, en ve boyları; sonra değerler; birinci ya da ikinci fark geri alınır."""
    u = lambda o, k: int.from_bytes(b[p5 + o - 1:p5 + o - 1 + k], "big")
    if u(22, 1) != 1 or u(23, 1) != 0:
        raise Tam("öbek türü / eksik değer")
    bit, ng, w0, wb, l0, li, ls, lb, der, ek = u(20, 1), u(32, 4), u(36, 1), u(37, 1), u(38, 4), u(42, 1), u(43, 4), u(47, 1), u(48, 1), u(49, 1)
    if der not in (1, 2) or not ek:
        raise Tam("fark derecesi")
    p = p7 + 5
    if len(b) < p + ek * (der + 1):
        raise Kisa
    E = [int.from_bytes(b[p + i * ek:p + (i + 1) * ek], "big") for i in range(der + 1)]
    ilk, enk = [_isaretli(x, 8 * ek) for x in E[:der]], _isaretli(E[der], 8 * ek)
    q = 8 * (p + ek * (der + 1))
    T = []
    for w in (bit, wb, lb):
        T.append(_bitler(b, q, ng, w))
        q = (q + ng * w + 7) // 8 * 8
    taban, en, boy = T[0], T[1] + w0, T[2] * li + l0
    boy[-1] = ls
    son = int(np.searchsorted(np.cumsum(boy), n)) + 1                      # gereken öbekler
    taban, en, boy = taban[:son], en[:son], boy[:son]
    bas = q + np.concatenate([[0], np.cumsum(en * boy)])
    if len(b) * 8 < bas[-1]:
        raise Kisa
    W, G0 = np.repeat(en, boy), np.repeat(taban, boy)
    sira = np.arange(len(W)) - np.repeat(np.cumsum(boy) - boy, boy)
    yer = np.repeat(bas[:-1], boy) + sira * W                              # her değerin ilk biti
    if W.max(initial=0) > 25:
        raise Tam("öbek eni")
    d = np.frombuffer(b + b"\0\0\0\0", "uint8")
    o = yer // 8
    k32 = (d[o].astype("int64") << 24) | (d[np.minimum(o + 1, len(d) - 1)].astype("int64") << 16) | (d[np.minimum(o + 2, len(d) - 1)].astype("int64") << 8) | d[np.minimum(o + 3, len(d) - 1)]
    x = np.where(W > 0, (k32 >> (32 - yer % 8 - W)) & ((1 << W) - 1), 0) + G0 + enk
    x = x[:n]
    x[:der] = ilk
    if der == 1:
        return np.cumsum(x)
    f = np.cumsum(np.concatenate([[ilk[1] - ilk[0]], x[2:]]))              # birinci farklar
    return np.concatenate([[ilk[0]], ilk[0] + np.cumsum(f)])


def kimlik(b: bytes) -> dict:
    """İletinin kendi söylediği: {"kosu": başlangıç (UTC), "saat": tahmin saati, "uye", "alan": (disiplin, kategori, parametre), "duzey": basınç düzeyi (Pa); deniz düzeyi 0, öbür yüzeyler eksi yüzey kodu}. Şablon 4.1 (topluluk, tek an) dışı `Tam`dır."""
    S = _bolumler(b)
    p, q = S[1][0], S[4][0]
    if int.from_bytes(b[q + 7:q + 9], "big") != 1 or b[q + 17] != 1:
        raise Tam("ürün şablonu")
    kat = _isaretli(b[q + 23], 8)
    return {"kosu": datetime(int.from_bytes(b[p + 12:p + 14], "big"), *b[p + 14:p + 19], tzinfo=timezone.utc), "saat": int.from_bytes(b[q + 18:q + 22], "big"), "uye": b[q + 35],
            "alan": (b[6], b[q + 9], b[q + 10]), "duzey": round(int.from_bytes(b[q + 24:q + 28], "big") * 10.0 ** -kat) if b[q + 22] == 100 else 0 if b[q + 22] == 101 else -b[q + 22]}


def coz(b: bytes, pts: tuple, beklenen: dict | None = None) -> np.ndarray:
    """İletinin başından noktaların değeri (float32, `arsiv._decode` ile aynı). beklenen: `kimlik` ile aynı anahtarlar; biri tutmuyorsa ileti istenen koşu, an, üye ya da alan değildir: ValueError."""
    from .arsiv import _flat
    S = _bolumler(b)
    if beklenen:
        k = kimlik(b)
        if f := {a: k[a] for a, x in beklenen.items() if k[a] != x}:
            raise ValueError(f"istenen ileti değil: {f}")
    if b[S[6][0] + 5] != 255:
        raise Tam("bit haritası")
    ni, nj, la0, lo0, d = _izgara(b, S[3][0])
    ix = _flat(ni, nj, la0, lo0, d, pts)
    n = (int(ix.max()) // ni + 1) * ni
    p5, p7 = S[5][0], S[7][0]
    s = int.from_bytes(b[p5 + 9:p5 + 11], "big")
    if int.from_bytes(b[p5 + 5:p5 + 9], "big") != ni * nj:
        raise Tam("değer sayısı")
    if s == 42:
        x = _ccsds(b, p5, p7, n)
    elif s == 3:
        x = _fark(b, p5, p7, n)
    else:
        raise Tam(f"paketleme 5.{s}")
    R, E, D = struct.unpack(">f", b[p5 + 11:p5 + 15])[0], _isaretli(int.from_bytes(b[p5 + 15:p5 + 17], "big"), 16), _isaretli(int.from_bytes(b[p5 + 17:p5 + 19], "big"), 16)
    return ((x[ix] * 2.0 ** E + R) * 10.0 ** -D).astype("float32")
