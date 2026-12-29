"""7I: atmosfer durumunun ortak tanımları. Aynı işlevler geçmiş arşive (`araclar/arsiv7i.py era`) ve canlı alanlara (`araclar/canli7i.py`) uygulanır; ağ, saat ve karar yok.

  ızgara `n`   durum: 90..20 K × 0..357,5 D, 2,5°        `b` hedef: fizik7g LA × LO, 2,5°        `s` deniz: 70..−60 × 0..355, 5°
  gün          G gününün değeri 00–24 UTC ortalamasıdır; yağış G 00 UTC → G+1 00 UTC toplamıdır. D günü 00 UTC çözümlemesinde bilinen son gün bu yüzden D−1'dir
               (`bilinen`): D'nin kendi günlük ortalamasını kullanmak geleceği kullanmaktır.
  00 UTC anı   G−1 ve G günlerinin ortalaması G 00 UTC anına ortalanır (`an00`); günlük ortalama ile 00 UTC tahmini arasında yarım günlük kayma vardır.
  ince alan    1,5°'den ince girdi önce 1,5° küre ızgarasına alan ağırlıklı indirilir, sonra iki doğrusal ara değer: arşiv de böyle yapılmıştır.

  kar basamağı ERA5 kar kaydı 2005 mevsiminde (sonbahar 2004) sıçrar: kasımda Avrasya kar örtüsü payı 1980–2004'te 0,415, sonra 0,342 (basamak 11 standart hata).
               Kar sapması bu yüzden yalnız aynı parçanın (`kar_parca`) önceki kışlarına göre alınmalıdır; bütün dönemin normali sahte bir eksi sapma üretir.

Birimler: z m, t ve sst °C, msl hPa, u m/s, tp mm/gün, kar m su eşdeğeri. Eksik NaN'dır, doldurulmaz.
"""
from __future__ import annotations

import base64
import zlib
from datetime import date, timedelta

import numpy as np

from . import fizik7g as f

NLA, NLO = np.arange(90, 19.9, -2.5), np.arange(0, 360, 2.5)
SLA, SLO = np.arange(70, -60.1, -5.0), np.arange(0, 360, 5.0)
WLA, WLO = np.arange(-90, 90.1, 1.5), np.arange(0, 360, 1.5)                # arşivin kaynak ızgarası (kutuplar dahil)
N_ALAN = ("z500", "z50", "t850", "msl", "u250")                             # `n` ızgarasındaki alanlar
SERI = ("u50eq", "u50_60", "nino34")
CARPAN = {"z500": 1, "z50": 1, "t850": 100, "msl": 50, "u250": 100, "tp": 100, "sst": 100, "kar": 3000}      # int16 saklama; msl'den 1000 çıkarılır
NINO34 = ((-5, 5), (190, 240))
SIBIRYA = ((40, 60), (80, 120))                                             # Sibirya yüksek basıncı (Gong ve Ho 2002)
AVRASYA = ((25, 80), (0, 180))
KAR_BASAMAK = 2005                                                          # bu mevsimden başlayarak ERA5 karı başka bir çözümlemedir
KAR_ESIK = .01                                                              # m su eşdeğeri: hücre "karla örtülü" sayılır
PNA = ((20, 200, 1), (45, 195, -1), (55, 245, 1), (30, 275, -1))            # Wallace ve Gutzler (1981) dört noktası
# `n` ızgarasında kara (ERA5 kara payı ≥ 0,5) ve sürekli buz olmayan hücreler: `araclar.arsiv7i maske` üretir
_KARA = ("eNq9kDFOBDEMRR0CDAXSUNKlpUTafmckDsV2yY24AQwS5d6BSBS0kabYETP4Y8cR3ABLiZOn2P/HRP8bYWuHu5avIsoo2W2f9X6gAIlEfL7fTQI8nlDjVbcbId2zAexk8a12jQbY5YhcdYYKttHlHvkg5NLeuInGDmUgOruOVpOIenBM5F6a"
         "kooAcaKLpmRGwOK0ERVxWFn3ctI+RljzW3kUshhBkW7pfV6B+0bEYkdhXuQ/SVEV6BYHIZ5+id8ewDoLjQHmyqZT/7iSOsf8R9RnwPdXMIMqXEsZPdrkfSPRf+RGjkp+ADaevSs=")


# --- ızgaralar -------------------------------------------------------------------------------------------

def _ortus(kaynak: np.ndarray, dk: float, hedef: np.ndarray, dh: float, boylam: bool) -> np.ndarray:
    """[hedef, kaynak] örtüşme ağırlığı; enlemde sin farkı (alan), boylamda derece."""
    ka, ku, ha, hu = kaynak - dk / 2, kaynak + dk / 2, hedef - dh / 2, hedef + dh / 2
    if boylam:
        return sum(np.clip(np.minimum(hu[:, None], ku + t) - np.maximum(ha[:, None], ka + t), 0, None) for t in (-720, -360, 0, 360, 720))
    s = lambda q: np.sin(np.radians(np.clip(q, -90, 90)))
    return np.clip(s(np.minimum(hu[:, None], ku)) - s(np.maximum(ha[:, None], ka)), 0, None)


def alan_indir(a: np.ndarray, la, lo, hla, hlo, enaz: float = .5) -> np.ndarray:
    """[..., la, lo] düzenli küresel ızgara → hedef hücrelerin alan ağırlıklı ortalaması. Hücrenin dolu payı `enaz` altındaysa NaN."""
    la, lo, hla, hlo = (np.asarray(q, float) for q in (la, lo, hla, hlo))
    wj, wi = (_ortus(k, abs(k[1] - k[0]), h, abs(h[1] - h[0]), b).astype("f4") for k, h, b in ((la, hla, False), (lo, hlo, True)))
    dolu = np.isfinite(a)
    pay = wj @ np.where(dolu, a, 0).astype("f4") @ wi.T
    w = wj @ dolu.astype("f4") @ wi.T
    tam = wj.sum(1)[:, None] * wi.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(w >= max(enaz, 1e-6) * tam * (1 - 1e-5), pay / w, np.nan).astype("f4")


def ara(a: np.ndarray, la, lo, hla, hlo) -> np.ndarray:
    """İki doğrusal ara değer; kaynak düzenli ızgaradır, enlem yönü serbest, boylam çevrimlidir. Enlem kapsamı dışı NaN."""
    la, lo, hla, hlo = (np.asarray(q, float) for q in (la, lo, hla, hlo))
    dj, di = la[1] - la[0], lo[1] - lo[0]
    if abs(len(lo) * di - 360) > 1e-6:
        raise ValueError("boylam bütün çemberi kapsamıyor")
    j, i = (hla - la[0]) / dj, ((hlo - lo[0]) % 360) / di
    j0, i0 = np.clip(np.floor(j + 1e-9).astype(int), 0, len(la) - 2), np.floor(i + 1e-9).astype(int)
    wj, wi = (j - j0).astype("f4")[:, None], (i - i0).astype("f4")
    r = a[..., j0, :] * (1 - wj) + a[..., j0 + 1, :] * wj
    r = r[..., i0 % len(lo)] * (1 - wi) + r[..., (i0 + 1) % len(lo)] * wi
    r[..., (j < -1e-6) | (j > len(la) - 1 + 1e-6), :] = np.nan
    return r


def _kaba(a, la, lo, enaz: float = .5):
    """1,5°'den ince girdi 1,5°'ye alan ağırlıklı indirilir; kabası olduğu gibi kalır."""
    return (alan_indir(a, la, lo, WLA, WLO, enaz), WLA, WLO) if abs(la[1] - la[0]) < 1.5 - 1e-6 else (a, la, lo)


def kutu(x: np.ndarray, k, la=NLA, lo=NLO) -> np.ndarray:
    """[..., la, lo] → kutunun alan ağırlıklı ortalaması; eksik hücre ağırlığıyla düşer. k = ((enlem), (boylam 0–360, başlangıç > bitiş ise 0'ı aşar)); düzgün ızgara hücreleri kenarda pay alır."""
    la, lo = np.asarray(la, float), np.asarray(lo, float)
    (a, b), (c, d) = k
    g = (d - c) % 360 or 360
    wj = _ortus(la, abs(la[1] - la[0]), np.array([(a + b) / 2]), b - a, False)[0]
    wi = _ortus(lo % 360, abs(lo[1] - lo[0]), np.array([(c + g / 2) % 360]), g, True)[0]
    w = wj[:, None] * wi
    ok = np.isfinite(x)
    with np.errstate(invalid="ignore"):
        return (np.where(ok, x, 0) * w).sum((-2, -1)) / np.where(ok, w, 0).sum((-2, -1))


def kara() -> np.ndarray:
    return np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(_KARA)), "u1"))[:len(NLA) * len(NLO)].reshape(len(NLA), len(NLO)).astype(bool)


# --- günler ----------------------------------------------------------------------------------------------

def bilinen(d: date, n: int = 7) -> list[date]:
    """D 00 UTC'de tamamlanmış son n gün: D−n .. D−1."""
    return [d - timedelta(days=k) for k in range(n, 0, -1)]


def an00(onceki: np.ndarray, gun: np.ndarray) -> np.ndarray:
    """G−1 ve G günlük ortalamalarından G 00 UTC'ye ortalanmış değer."""
    return (onceki + gun) / 2


def pencere00(x: np.ndarray, i: int, s: int, n: int = 7) -> np.ndarray:
    """Günlük ortalama dizisinden, i. günün 00 UTC'sine göre d = s..s+n−1'in 00 UTC anlarının ortalaması: uçlardaki günler yarım ağırlıklı. Kayıt dışına taşan pencere NaN.

    Ölçülen fark (2018–2022, `b`, 7 gün, gerçek 00 UTC anlarına göre rms): aynı günler z500 10,9 m, t850 0,74 °C, msl 1,2 hPa; bu ağırlıkla 6,4 m, 0,63 °C, 0,8 hPa."""
    a = i + s - 1
    if a < 0 or a + n + 1 > len(x):
        return np.full(x.shape[1:], np.nan, "f4")
    w = np.ones(n + 1, "f4")
    w[[0, -1]] = .5
    return np.tensordot(w / n, x[a:a + n + 1], 1)


def gun_ort(x: np.ndarray) -> np.ndarray:
    """[an, ...] 00 UTC'den ertesi 00 UTC'ye eşit aralıklı anlar (ikisi de dahil) → günlük ortalama (yamuk kuralı). 00/06/12/18'in düz ortalaması 09 UTC'ye kayar."""
    w = np.ones(len(x), "f4")
    w[[0, -1]] = .5
    return np.tensordot(w / w.sum(), x, 1)


def mevsim(t: date) -> int:
    """Kışın bittiği yıl: ekim 2015 – mayıs 2016 = 2016."""
    return t.year + (t.month >= 7)


def kar_parca(m) -> np.ndarray:
    """Mevsim(ler) → 0/1: ERA5 kar kaydının birbiriyle karşılaştırılabilir parçası."""
    return (np.asarray(m) >= KAR_BASAMAK).astype(int)


# --- durum -----------------------------------------------------------------------------------------------

def durum(G: dict[str, tuple]) -> dict[str, np.ndarray]:
    """{ad: (a [gün, enlem, boylam], enlemler, boylamlar)} küresel günlük alanlar → arşivle aynı tanımda alanlar ve seriler.

    Girdi adları: N_ALAN, tp, sst, kar ve u50 (son ikisi seriye dönüşür: u50 saklanmaz). Verilmeyen alanın çıktısı da olmaz."""
    out = {}
    for ad, (a, la, lo) in G.items():
        a = np.asarray(a, "f4")
        if ad in N_ALAN:
            out[ad] = ara(*_kaba(a, la, lo), NLA, NLO)
        elif ad == "tp":
            out[ad] = ara(*_kaba(a, la, lo), f.LA, f.LO)
        elif ad == "kar":
            out[ad] = np.where(kara(), alan_indir(*_kaba(a, la, lo), NLA, NLO), np.nan).astype("f4")
        elif ad == "sst":
            b = _kaba(a, la, lo, 0)                                       # kaynak depo da kıyı hücresinde denizi olan payı ortalar (ölçüldü: eksik hücreler birebir aynı)
            out[ad], out["nino34"] = alan_indir(*b, SLA, SLO), kutu(b[0], NINO34, *b[1:]).astype("f4")
        elif ad == "u50":
            b = _kaba(a, la, lo)
            out["u50eq"] = kutu(b[0], ((-5, 5), (0, 360)), *b[1:]).astype("f4")
            out["u50_60"] = ara(*b, [60.0], b[2])[..., 0, :].mean(-1).astype("f4")
        else:
            raise KeyError(ad)
    return out


# --- endeksler (normal ve ölçek dışarıdan, yalnız önceki kışlardan verilir) --------------------------------

def _enlem(x: np.ndarray, la: float) -> np.ndarray:
    return ara(x, NLA, NLO, [la], NLO)[..., 0, :]


def ao_kutu(msl: np.ndarray) -> np.ndarray:
    """msl sapması (`n`, hPa) → 35° K ile 65° K çember ortalamalarının farkı (Li ve Wang 2003). hPa; ölçekleme çağıranındır."""
    return _enlem(msl, 35).mean(-1) - _enlem(msl, 65).mean(-1)


def nao_kutu(msl: np.ndarray) -> np.ndarray:
    """Aynı fark, yalnız Atlantik: 80° B – 30° D."""
    a = ((NLO + 180) % 360 - 180)
    a = (a >= -80) & (a <= 30)
    return _enlem(msl, 35)[..., a].mean(-1) - _enlem(msl, 65)[..., a].mean(-1)


def pna_nokta(z500: np.ndarray) -> np.ndarray:
    """z500 sapması → enlemle ölçekli dört nokta toplamı / 4 (m)."""
    return sum(i * ara(z500, NLA, NLO, [la], [lo])[..., 0, 0] * np.sin(np.radians(45)) / np.sin(np.radians(la)) for la, lo, i in PNA) / 4


def sibirya(msl: np.ndarray) -> np.ndarray:
    return kutu(msl, SIBIRYA)


def kar_ortusu(kar: np.ndarray) -> np.ndarray:
    """Avrasya karasında karla örtülü alan payı (0–1)."""
    return kutu(np.where(np.isfinite(kar), kar >= KAR_ESIK, np.nan), AVRASYA)


def yukleme(x: np.ndarray, seri: np.ndarray) -> np.ndarray:
    """Seriye bağlanım deseni: standart seri birimi başına sapma. x [gün, enlem, boylam] yalnız öğrenme kışlarından olmalıdır."""
    ok = np.isfinite(seri) & np.isfinite(x).all((-2, -1))
    s = (seri[ok] - seri[ok].mean()) / seri[ok].std()
    return np.tensordot(s, x[ok] - x[ok].mean(0), 1) / ok.sum()


def izdusum(x: np.ndarray, desen: np.ndarray, la=NLA) -> np.ndarray:
    """Alan ağırlıklı izdüşüm; desenin kendisi 1 verir."""
    w = np.cos(np.radians(np.asarray(la)))[:, None].clip(0) * desen
    return np.tensordot(x, w, 2) / (desen * w).sum()


def _temel(gun: np.ndarray, n: int) -> np.ndarray:
    g = np.asarray(gun, "datetime64[D]")
    t = 2 * np.pi * (g - g.astype("datetime64[Y]")).astype(int) / 365.25
    return np.stack([np.ones(len(t))] + [h(k * t) for k in range(1, n + 1) for h in (np.cos, np.sin)], 1)


def normal_kur(gun: np.ndarray, x: np.ndarray, n: int = 2) -> np.ndarray:
    """Günlük düzgün normal: ortalama + n yıllık harmonik, en küçük kareler. Katsayı [1+2n, ...]; yalnız verilen günlerden (ekim–mayıs) öğrenir, yazı bilmez. Eksik hücre NaN kalır."""
    A = _temel(gun, n)
    ok = np.isfinite(x).reshape(len(x), -1).any(1)
    return np.tensordot(np.linalg.pinv(A[ok]), x[ok], 1).astype("f4")


def normal(K: np.ndarray, gun: np.ndarray) -> np.ndarray:
    return np.tensordot(_temel(gun, (len(K) - 1) // 2), K, 1).astype("f4")


# --- saklama ---------------------------------------------------------------------------------------------

def paketle(ad: str, x: np.ndarray) -> np.ndarray:
    if ad not in CARPAN:
        return np.asarray(x, "f4") if ad != "gun" else np.asarray(x)
    y = np.rint((x - 1000 if ad == "msl" else x) * float(CARPAN[ad]))
    return np.where(np.isfinite(y), np.clip(y, -32767, 32767), -32768).astype("i2")


def ac(ad: str, y: np.ndarray) -> np.ndarray:
    if ad not in CARPAN:
        return y
    x = y.astype("f4") / CARPAN[ad]
    x[y == -32768] = np.nan
    return x + 1000 if ad == "msl" else x


def oku(yol, adlar=None) -> dict[str, np.ndarray]:
    """Mevsim ya da canlı durum dosyası → açılmış diziler; `gun` metindir (YYYY-AA-GG)."""
    with np.load(yol, allow_pickle=False) as z:
        return {a: ac(a, z[a]) for a in (adlar or z.files)}
