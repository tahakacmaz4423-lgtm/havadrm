"""7J atmosfer rejimleri: alanlardan günlük rejim serileri ve her rejimin yaşam döngüsü (oluşum, gelişim, hareket, çözülme). Ağ, saat, dosya taraması yok; kapalıdır, üretim çağırmaz.

Aynı işlevler ERA5'e, yeniden tahmin üyelerine ve canlı üyelere uygulanır (`araclar/rejim7j.py`). Alan `b` ızgarasına (fizik7g LA × LO: 80–20° K, 90° B – 130° D, 2,5°) kesilir ve bütün sektör tanımları
yalnız bu alanın içinden okur; 360°'lik çözümleme ile sektörlük tahmin bu yüzden aynı sonucu verir. Yarıküre isteyen iki ölçü ayrıdır: `vorteks` (50 hPa) ve `dalga_sayilari`.

KULLANIM
  H = ham(X, N)                X {"z500","msl"[,"u250"]: [..., gün, 25, 89] (ya da 29 × 144) mutlak alan}, N aynı adlarda [gün, 25, 89] normal → {tür: {"s","la","lo","on"}} + `EK` serileri, hepsi [..., gün]
  R = degerlendir(H, K, gun)   K `klim_kur` çıktısı → {tür: {"var","z","s","la","lo"}}; `var` o günün anlık kararıdır
  olaylar(R[tür], tür, K, gun) tek dizi [gün] → yaşam döngüleri (aşağıda)       suren(var, s, la, lo, tür) → `var`ın en az `EN_AZ` gün süren parçalarının günleri
  simdi(R, K, gun), gidis(P, N, ...)   sözleşmedeki `rejim.simdi` ve `rejim.gidis` satırları; pay(var, gün var mı, ağırlık) üye payı
  V = yukle()                  canlı için normal ve ölçekler (son 20 arşiv kışı): V.normal(alan, gunler), V.K

TÜRLER ("s" şiddet; "var" o gün var mı). Eşikler kaynaklardan ya da ±1 standart sapmadan gelir, hiçbiri tahmin başarısına göre ayarlanmamıştır.
  gron_blok   Grönland blokajı: 70–20° B'da 57,5–70° K'nin birinde z(φ) − z(φ−15) > 0 (D'Andrea ve ark. 1998; Davini ve ark. 2012) ve aynı yerde sapma ≥ 100 m. Davini'nin kuzey koşulu
              (z(φ+15) − z(φ) < −10 m/°) 65°'nin kuzeyinde 80°'nin ötesini ister, tahminde yoktur; yerine pozitif sapma koşulu geçer (kuzeye kaymış alçağı dışlama görevi aynıdır).
  isk_blok, ural_blok   İskandinavya 0–40° D, Ural 40–80° D (Luo ve ark. 2016 dilimi): 50–65° K'nin birinde iki koşul birden: z(φ) − z(φ−15) > 0 ve z(φ+15) − z(φ) < −150 m (Tibaldi ve Molteni 1990'ın iki boyutlu
              biçimi; Scherrer ve ark. 2006, Davini ve ark. 2012); 67,5 ve 70° K'de Grönland'daki ölçüt. Bu ek, Şubat 2018 blokajının ilk biçimde kaçması üzerine kondu: 80°'de biten alanda kuzey koşulu
              yüksek enlem blokajını göremez. Üç blokajda da koşulu sağlayan boylamlar kesintisiz en az 15° (6 düğüm) olmalı; parça, orta boylamının düştüğü bölgeye yazılır.
              Şiddet: bölgede 7,5° × 17,5° düzgünleştirilmiş 500 hPa sapmasının en büyüğü (m).
  gron_sirt, isk_sirt, ural_sirt   ters akış yokken aynı bölgede kapalı sapma tepesi ve şiddet ≥ +1 sd: sırt var, blokaj yok
  atl_sirt    Atlantik sırtı: 45–62,5° K, 45–10° B içinde tepesi bulunan sapma, şiddet ≥ +1 sd (Vautard 1990 ve Cassou 2008'in "Atlantic ridge" rejiminin yeri)
  sib_yuk     Sibirya yükseği: 40–60° K, 80–120° D yer basıncı ortalaması (boylamlar Panagiotopoulos ve ark. 2005'inki, kuzey sınırı orada 65°) ≥ +1 sd: "güçlü". Merkez 42,5–65° K, 65–125° D'deki en yüksek düzgün basınç. Yüksek arazide indirgenmiş basınçtır.
  avr_oluk    Avrupa oluğu: 42,5° K'de 0–50° D'da ±25° boylamlık ortalamadan en büyük eksi fark (`fizik7g.eksen`) ≥ +1 sd; boylam, eğim ve derinlik verilir
  akd_siklon  32,5–45° K, 5° B – 37,5° D'da kapalı yer basıncı çukuru: 3 × 3 komşulukta en düşük, ±5° halkanın her yerinden en az 1 hPa alçak ve derinlik (halka ortalaması − merkez) en az 2,75 hPa
              (Trigo ve ark. 1999'un 1000 km'de 5,5 hPa koşulunun yarı yolu); yer yüksekliği 1000 m altında. 2,5° ve günde bir alan küçük ve bir günden kısa yaşayan alçakları kaçırır: sayılar 6 saatlik ince ızgara dökümlerinden (Trigo ve ark. 1999; Campins ve ark. 2011) düşüktür. Karadeniz (42,5–47,5° K, 27,5–40° D) ayrı işaretlenir
  zonal       60° B – 60° D'da 35° ile 55° K arasındaki jeostrofik batı rüzgârı (Rossby 1939 indeksi, 500 hPa, m/s) ≥ +1 sd
  meridyonal  aynı sektörde 30–70° K ortalama yüksekliğine eşit z500 eşyükseltisinin boyu / 50° K çemberinin aynı parçası (Cattiaux ve ark. 2016 dolambaçlılığı) ≥ +1 sd
  jet_kirilma 60° B – 60° D, 40–65° K'de z(φ) − z(φ−7,5) > 0 olan alan payı (%) ≥ +1 sd: dalganın devrilmesi (Barnes ve Hartmann 2012'deki gibi eşyükseltinin ters dönmesi). Yön, Davini ve ark. 2012'nin
              WBI işaretiyle: antisiklonik ya da siklonik (`kir_ac` payı). Gerçek jet hızı yalnız u250 verilirse hesaplanır; `jet_*` serileri z500 jeostrofik rüzgârıdır
  rossby      40–60° K'de sapmanın jeostrofik kuzey–güney rüzgârının dalga zarfı (6. dalga sayısı çevresinde Gauss süzgeci, yarı en 40°; Zimin ve ark. 2003 zarfının sektörde uygulanabilen biçimi), 47,5° B – 87,5° D'da en büyüğü
              ≥ +1 sd: belirgin dalga paketi. Paketin boylamı, yerel dalga sayısı ve faz hızı (°/gün) verilir
  vort_kay, vort_bol   yalnız yarıküre çözümlemesi ve canlı durum: z50'nin iki boyutlu momentleri (Waugh 1997; Matthewman ve ark. 2009; Seviour ve ark. 2013). Kenar, 60° K'nin kış ortalaması yüksekliğidir. Seviour'un 10 hPa eşikleri
              (merkez < 66° K, en/boy > 2,4, 7 gün) 50 hPa'ya taşınmaz: eşik, önceki kışların aralık–mart günlerinde merkez enleminin %5'lik, en/boy oranının %95'lik değeridir; süre 5 gün. Bölünme ayrıca
              kenar ile en derin yerin ortasındaki eşyükseltinin içinde, her biri toplam alanın en az %15'i olan iki ayrı parça varsa da sayılır. Yalnız kasım–mart (nisanda vorteks zaten dağılır). Bu biçim,
              10 hPa'daki 44 ani ısınmanın türüyle karşılaştırılan 21 biçim arasından seçildi: oradaki isabet örneklem içidir. GEFS'te z50 yoktur: tahmini yapılamaz

YAŞAM DÖNGÜSÜ (`olaylar`): var olan günler birleştirilir (arada en çok bir boş gün, merkez günde 1800 km'den hızlı sıçramıyorsa), `en_az` günden kısa olan sayılmaz. Alanı eksik gün ne var ne yok sayılır.
  dogus  ilk günden önceki 5 gün içinde şiddetin en düşük olduğu gün   ilk, tepe, son   gun (süre)   buyume, sonum  şiddet birimi/gün   hareket: merkezin doğrusal gidişi (km/gün, yön)
  yuzdelik  tepenin, mevsim etkisi çıkarılmış şiddetin son 20 kıştaki dağılımındaki yeri   acik_bas, acik_son  olay dizinin başından önce başlamış ya da sonunda sürüyor (süre alt sınırdır)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import durum7i as d7, fizik7g as f, ufuk7i as u

VERI = Path(__file__).resolve().parents[1] / "data" / "rejim7j.npz"
LA, LO, KM = f.LA, f.LO, f.KM
G0, OM = 9.80665, 7.292e-5
EN = 6                                                                    # düğüm: en az 15° kesintisiz ters akış
HIZ = 1800.0                                                              # km/gün: merkez bundan hızlı yer değiştiremez, yeni olay sayılır
NORMAL_KIS = 20
# kod: ad, bölge (enlem, boylam), en az gün, birim, basınç/yükseklik merkezi var mı
TUR = {
    "atl_sirt": ("Atlantik sırtı", ((45, 62.5), (-45, -10)), 3, "m"),
    "gron_blok": ("Grönland blokajı", ((57.5, 75), (-70, -20)), 5, "m"),
    "isk_blok": ("İskandinav blokajı", ((50, 70), (0, 40)), 5, "m"),
    "ural_blok": ("Ural blokajı", ((50, 70), (40, 80)), 5, "m"),
    "sib_yuk": ("Güçlü Sibirya yükseği", ((40, 60), (80, 120)), 3, "hPa"),
    "avr_oluk": ("Avrupa oluğu", ((42.5, 42.5), (0, 50)), 3, "m"),
    "akd_siklon": ("Akdeniz siklonu", ((32.5, 45), (-5, 37.5)), 1, "hPa"),
    "zonal": ("Zonal dolaşım", None, 3, "m/s"),
    "meridyonal": ("Meridyonal dolaşım", None, 3, "oran"),
    "jet_kirilma": ("Jet akımı kırılması", ((40, 65), (-60, 60)), 2, "%"),
    "rossby": ("Belirgin Rossby dalga paketi", ((40, 60), (-47.5, 87.5)), 2, "m/s"),
    "gron_sirt": ("Grönland sırtı", ((57.5, 75), (-70, -20)), 3, "m"),
    "isk_sirt": ("İskandinav sırtı", ((50, 70), (0, 40)), 3, "m"),
    "ural_sirt": ("Ural sırtı", ((50, 70), (40, 80)), 3, "m"),
}
SEKTOR = list(TUR)
VORTEKS = {"vort_kay": ("Polar vorteks yer değiştirmesi", None, 5, "°"), "vort_bol": ("Polar vorteks bölünmesi", None, 5, "oran")}
AD = {k: v[0] for k, v in {**TUR, **VORTEKS}.items()}
EN_AZ = {k: v[2] for k, v in {**TUR, **VORTEKS}.items()}
BLOKAJ = ("gron_blok", "isk_blok", "ural_blok")
KOSULLU = {"atl_sirt": 1.0, "sib_yuk": 1.0, "avr_oluk": 1.0, "zonal": 1.0, "meridyonal": 1.0, "jet_kirilma": 1.0, "rossby": 1.0, "gron_sirt": 1.0, "isk_sirt": 1.0, "ural_sirt": 1.0}      # şiddet eşiği, sd
EK = ("blok_en_gron", "blok_en_isk", "blok_en_ural", "oluk_egim", "sib_hpa", "kir_ac", "jet_la_atl", "jet_hiz_atl", "jet_la_avr", "jet_hiz_avr", "faz_hizi", "dalga_k", "karadeniz", "siklon_hpa", "siklon_n")
EK250 = ("jet250_la_atl", "jet250_hiz_atl", "jet250_la_avr", "jet250_hiz_avr")
_S = lambda la: int(round((80 - la) / 2.5))
_B = lambda lo: int(round((lo + 90) / 2.5))
_cos = np.cos(np.radians(LA))
YON = ("kuzey", "kuzeydoğu", "doğu", "güneydoğu", "güney", "güneybatı", "batı", "kuzeybatı")


def b_al(x: np.ndarray) -> np.ndarray:
    """[..., 29, 144] ya da [..., 25, 89] → `b` ızgarası."""
    if x.shape[-2:] == (len(LA), len(LO)):
        return x
    if x.shape[-2:] == (len(d7.NLA), len(d7.NLO)):
        return u.b_kes(x)
    raise ValueError(f"ızgara tanınmadı: {x.shape[-2:]}")


def duz(x: np.ndarray, j: int = 1, i: int = 3) -> np.ndarray:
    """(2j+1) × (2i+1) düğümlük ortalama; kenarda NaN."""
    a = np.full_like(x, np.nan)
    a[..., :, i:-i] = sum(x[..., :, k:x.shape[-1] - 2 * i + k] for k in range(2 * i + 1)) / (2 * i + 1)
    b = np.full_like(x, np.nan)
    b[..., j:-j, :] = sum(a[..., k:x.shape[-2] - 2 * j + k, :] for k in range(2 * j + 1)) / (2 * j + 1)
    return b


def _tepe(A: np.ndarray, kutu, yerel: bool = False) -> tuple[np.ndarray, ...]:
    """Kutudaki en büyük değer → (değer, enlem, boylam, gerçekten yerel tepe mi: 3 × 3 komşuları daha büyük değil)."""
    (a, b), (c, d) = kutu
    j0, j1, i0, i1 = _S(b), _S(a) + 1, _B(c), _B(d) + 1
    K = A[..., j0:j1, i0:i1]
    q = np.where(np.isfinite(K), K, -1e9).reshape(*K.shape[:-2], -1)
    k = q.argmax(-1)
    s = np.take_along_axis(q, k[..., None], -1)[..., 0]
    j, i = j0 + k // (i1 - i0), i0 + k % (i1 - i0)
    var = s > -1e8
    s = np.where(var, s, np.nan)
    la, lo = np.where(var, LA[j], np.nan), np.where(var, LO[i], np.nan)
    if not yerel:
        return s, la, lo, var
    ix = np.indices(s.shape)
    ust = np.full(s.shape, -1e9)
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            v = A[(*ix, np.clip(j + dj, 0, len(LA) - 1), np.clip(i + di, 0, len(LO) - 1))]
            ust = np.fmax(ust, v)
    return s, la, lo, var & (ust <= s + 1e-3)


def kosular(C: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """[..., boylam] bool → kesintisiz parçaların bittiği düğümde (uzunluk, orta düğüm), öbür yerlerde 0. Sektörün ucunda parça kesilir."""
    n = C.shape[-1]
    i = np.arange(n)
    bas = np.maximum.accumulate(np.where(~C, i, -1), -1) + 1
    son = C & ~np.concatenate([C[..., 1:], np.zeros((*C.shape[:-1], 1), bool)], -1)
    return np.where(son, i - bas + 1, 0), np.where(son, (i + bas) / 2, 0)


def ters_akis(z: np.ndarray, A: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """→ (Grönland ölçütü, iki koşullu ölçüt) [..., boylam] bool; tanımlar modül açıklamasında."""
    g = np.zeros((*z.shape[:-2], z.shape[-1]), bool)
    s = g.copy()
    with np.errstate(invalid="ignore"):
        for la in np.arange(57.5, 70.1, 2.5):
            j = _S(la)
            q = (z[..., j, :] - z[..., j + 6, :] > 0) & (A[..., j, :] >= 100)
            g |= q
            if la > 65:
                s |= q
        for la in np.arange(50, 65.1, 2.5):
            j = _S(la)
            s |= (z[..., j, :] - z[..., j + 6, :] > 0) & (z[..., j - 6, :] - z[..., j, :] < -150)
    return g, s


def _blok(C: np.ndarray, A: np.ndarray, kutu) -> tuple[np.ndarray, ...]:
    """Bölgenin en uzun ters akış parçası → (var, genişlik °, enlem, boylam): yer, parçanın boylamlarında 50–77,5° K'deki en büyük sapmadır."""
    L, M = kosular(C)
    lo = -90 + 2.5 * M
    uy = np.where((L >= EN) & (lo >= kutu[1][0]) & (lo < kutu[1][1]), L, 0)
    k = uy.argmax(-1)[..., None]
    n = np.take_along_axis(uy, k, -1)[..., 0]
    var = n > 0
    a, b = np.zeros(var.shape, int), np.zeros(var.shape, int)
    b[var] = k[..., 0][var]
    a[var] = b[var] - n[var] + 1
    la, bo = np.full(var.shape, np.nan), np.full(var.shape, np.nan)
    if var.any():
        i = np.arange(len(LO))
        D = A[var][:, _S(77.5):_S(50) + 1]
        D = np.where(np.isfinite(D) & ((i >= a[var][:, None]) & (i <= b[var][:, None]))[:, None], D, -1e9).reshape(var.sum(), -1)
        q = D.argmax(-1)
        la[var], bo[var] = LA[_S(77.5) + q // len(LO)], LO[q % len(LO)]
    return var, 2.5 * n, la, bo


def boy(z: np.ndarray, duzey: np.ndarray, la: np.ndarray, lo: np.ndarray) -> np.ndarray:
    """[..., la, lo] alanda `duzey` [...] eşyükseltisinin boyu (km), hücre hücre doğrusal; dört kesişmeli hücrede iki kısa parça."""
    v = z - duzey[..., None, None]
    a, b, c, d = v[..., :-1, :-1], v[..., :-1, 1:], v[..., 1:, 1:], v[..., 1:, :-1]      # KB, KD, GD, GB
    H, W = KM * 2.5, KM * 2.5 * np.cos(np.radians((la[:-1] + la[1:]) / 2))[:, None]
    n = 0
    S, K2 = [0, 0], 0
    with np.errstate(invalid="ignore", divide="ignore"):
        for p, q, x0, y0, x1, y1 in ((a, b, 0, 0, 1, 0), (b, c, 1, 0, 1, 1), (c, d, 1, 1, 0, 1), (d, a, 0, 1, 0, 0)):
            var = (p > 0) != (q > 0)
            t = np.where(var, p / np.where(var, p - q, 1), 0)
            x, y = (x0 + t * (x1 - x0)) * W, (y0 + t * (y1 - y0)) * H
            n = n + var
            S = [S[0] + var * x, S[1] + var * y]
            K2 = K2 + var * (x ** 2 + y ** 2)
        iki = np.sqrt(np.maximum(2 * K2 - S[0] ** 2 - S[1] ** 2, 0))      # tam iki kesişme: |P−Q|² = 2(|P|²+|Q|²) − |P+Q|²
    r = np.where(n == 2, iki, np.where(n == 4, np.sqrt(H * W), 0)).sum((-2, -1))
    return np.where(np.isfinite(z).all((-2, -1)), r, np.nan)


_JW, _JE = _B(-60), _B(60) + 1
_f = lambda la: 2 * OM * np.sin(np.radians(la))


def zonal_indeks(z: np.ndarray) -> np.ndarray:
    """60° B – 60° D ortalamasında 35–55° K jeostrofik batı rüzgârı, m/s."""
    return G0 / _f(45) * (z[..., _S(35), _JW:_JE].mean(-1) - z[..., _S(55), _JW:_JE].mean(-1)) / (20 * KM * 1000)


def dolambac(z: np.ndarray) -> np.ndarray:
    S = z[..., _S(80):_S(20) + 1, _JW:_JE]
    w = _cos[_S(70):_S(30) + 1]
    q = (z[..., _S(70):_S(30) + 1, _JW:_JE].mean(-1) * w).sum(-1) / w.sum()
    return boy(S, q, LA, LO[_JW:_JE]) / (120 * KM * np.cos(np.radians(50)))


def jet_yeri(ug: np.ndarray, la: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """[..., enlem] boylam ortalaması batı rüzgârı → (jetin enlemi, hızı): 25–70° K'de üç düğümlük ortalamanın tepesi (Woollings ve ark. 2010'un yaklaşımı, başka düzeyde)."""
    p = (ug[..., :-2] + ug[..., 1:-1] + ug[..., 2:]) / 3
    l = la[1:-1]
    m = (l >= 25) & (l <= 70)
    p, l = p[..., m], l[m]
    k = np.where(np.isfinite(p), p, -1e9).argmax(-1)
    ok = np.isfinite(p).all(-1)
    return np.where(ok, l[k], np.nan), np.where(ok, np.take_along_axis(p, k[..., None], -1)[..., 0], np.nan)


def kirilma(z: np.ndarray) -> dict[str, np.ndarray]:
    """Devrilen alan payı (%), antisiklonik payı ve en geniş devrilme parçasının yeri."""
    j = np.arange(_S(65), _S(40) + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        T = z[..., j, :] - z[..., j + 3, :] > 0                           # φ − 7,5
        T = T[..., _JW:_JE]
        g = z[..., j + 3, :]
        A = (g[..., _JW - 3:_JE - 3] - g[..., _JW + 3:_JE + 3]) > 0       # Davini WBI > 0: antisiklonik
        w = _cos[j][:, None]
        t = (T * w).sum((-2, -1))
        pay = np.where(np.isfinite(z[..., j[0]:j[-1] + 4, :]).all((-2, -1)), 100 * t / (w.sum() * T.shape[-1]), np.nan)
        ac = np.where(t > 0, ((T & A) * w).sum((-2, -1)) / np.where(t > 0, t, 1), np.nan)
    L, M = kosular(T.any(-2))
    k = L.argmax(-1)[..., None]
    n, m = np.take_along_axis(L, k, -1)[..., 0], np.take_along_axis(M, k, -1)[..., 0]
    i = np.arange(T.shape[-1])
    ic = (np.abs(i - m[..., None]) <= (n[..., None] - 1) / 2 + .1)[..., None, :] & T
    s = ic.sum((-2, -1))
    la = np.where(s > 0, (ic * LA[j][:, None]).sum((-2, -1)) / np.maximum(s, 1), np.nan)
    return {"s": pay, "la": la, "lo": np.where(s > 0, -60 + 2.5 * m, np.nan), "ac": ac}


_DX = 2.5 * np.arange(-16, 17)
_CEK = np.exp(-_DX ** 2 / (2 * 20.0 ** 2)) * np.exp(-1j * np.radians(6 * _DX))
_CEK -= np.exp(-_DX ** 2 / (2 * 20.0 ** 2)) * _CEK.sum() / np.exp(-_DX ** 2 / (2 * 20.0 ** 2)).sum()      # sabit alan sıfır verir
_CEK = (_CEK * 2 / abs((_CEK * np.exp(1j * np.radians(6 * _DX))).sum())).astype("c8")
ZLO = LO[17:-17]                                                          # süzgecin tam oturduğu boylamlar: 47,5° B – 87,5° D


def zarf(A: np.ndarray) -> np.ndarray:
    """Sapma [..., 25, 89] → 40–60° K ortalaması kuzey–güney jeostrofik rüzgârın karmaşık zarfı [..., 55]: mutlak değer genlik (m/s), açı faz."""
    j = np.arange(_S(60), _S(40) + 1)
    B = A[..., j, :]
    v = (B[..., 2:] - B[..., :-2]) / (5 * KM * 1000 * _cos[j][:, None]) * (G0 / _f(LA[j]))[:, None]
    w = _cos[j]
    v = (v * w[:, None]).sum(-2) / w.sum()                                # LO[1:-1]
    return np.einsum("...ik,k->...i", np.lib.stride_tricks.sliding_window_view(v, len(_DX), axis=-1), _CEK)


def dalga(A: np.ndarray) -> dict[str, np.ndarray]:
    """[..., gün, 25, 89] → paketin genliği, boylamı, yerel dalga sayısı, faz hızı (° boylam/gün, doğuya artı; ardışık iki gün gerekir)."""
    Z = zarf(A)
    E = np.abs(Z)
    k = np.where(np.isfinite(E), E, -1).argmax(-1)[..., None]
    al = lambda q: np.take_along_axis(q, k, -1)[..., 0]
    s, ok = al(E), np.isfinite(E).all(-1)
    ki = np.clip(k, 2, Z.shape[-1] - 3)
    dal = np.degrees(np.angle(np.take_along_axis(Z, ki + 2, -1) * np.conj(np.take_along_axis(Z, ki - 2, -1))))[..., 0] / 10
    dal = np.where(dal > 1, dal, np.nan)                                  # 1'in altında yerel dalga sayısı tanımsız sayılır
    P = np.full(Z.shape, np.nan, "f4")
    P[..., 1:, :] = np.degrees(np.angle(Z[..., 1:, :] * np.conj(Z[..., :-1, :])))
    sonra = np.concatenate([P[..., 1:, :], np.full_like(P[..., :1, :], np.nan)], -2)
    a, b = al(P), al(sonra)
    d = np.where(np.isnan(a), b, np.where(np.isnan(b), a, (a + b) / 2))
    return {"s": np.where(ok, s, np.nan), "lo": np.where(ok, ZLO[k[..., 0]], np.nan), "k": np.where(ok, dal, np.nan), "c": np.where(ok, -d / dal, np.nan)}


AKDENIZ, KARADENIZ = ((32.5, 45), (-5, 37.5)), ((42.5, 47.5), (27.5, 40))
KAPALI, DERIN = 1.0, 2.75                                                 # hPa: ±5° halkanın en düşüğüne ve ortalamasına göre


def siklonlar(msl: np.ndarray, oro: np.ndarray | None = None, n: int = 3) -> np.ndarray:
    """[..., 25, 89] hPa → [..., n, 5]: Akdeniz ve Karadeniz'de kapalı alçaklar (derinliğe göre): enlem, boylam, hPa, derinlik, Karadeniz mi. Yoksa NaN."""
    j0, j1, i0, i1 = _S(47.5), _S(32.5) + 1, _B(-5), _B(40) + 1
    c = msl[..., j0:j1, i0:i1]
    kay = lambda dj, di: msl[..., j0 + dj:j1 + dj, i0 + di:i1 + di]
    ic = np.minimum.reduce([kay(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b])
    halka = [kay(a, b) for a in range(-2, 3) for b in range(-2, 3) if max(abs(a), abs(b)) == 2]
    dis, ort = np.minimum.reduce(halka), sum(halka) / len(halka)
    la, lo = np.meshgrid(LA[j0:j1], LO[i0:i1], indexing="ij")
    ak = (la >= 32.5) & (la <= 45) & (lo <= 37.5)
    kr = (la >= 42.5) & (la <= 47.5) & (lo >= 27.5) & (lo <= 40)
    yer = ak | kr
    if oro is not None:
        yer = yer & (oro[j0:j1, i0:i1] < 1000)
    with np.errstate(invalid="ignore"):
        D = np.where(yer & (c <= ic) & (dis - c >= KAPALI) & (ort - c >= DERIN), ort - c, 0).reshape(*c.shape[:-2], -1)
    k = np.argsort(-D, -1, kind="stable")[..., :n]
    der = np.take_along_axis(D, k, -1)
    hp = np.take_along_axis(c.reshape(D.shape), k, -1)
    out = np.stack([la.ravel()[k], lo.ravel()[k], hp, der, kr.ravel()[k].astype(float)], -1)
    out[der <= 0] = np.nan
    return out


def ham(X: dict[str, np.ndarray], N: dict[str, np.ndarray], oro: np.ndarray | None = None) -> dict:
    """Günlük ham ölçüler; "on": şiddetten bağımsız koşul (ters akış, yerel tepe, kapalı çukur)."""
    z, p = b_al(np.asarray(X["z500"], "f4")), b_al(np.asarray(X["msl"], "f4"))
    dz = z - N["z500"].astype("f4")
    A = duz(dz)
    H = {}
    g, s2 = ters_akis(z, A)
    for bol, C in (("gron", g), ("isk", s2), ("ural", s2)):
        ku = TUR[f"{bol}_blok"][1]
        s, la, lo, yerel = _tepe(A, ku, True)
        var, en, bla, blo = _blok(C, A, ku)
        H[f"{bol}_blok"] = {"s": s, "la": np.where(var, bla, la), "lo": np.where(var, blo, lo), "on": var}
        H[f"{bol}_sirt"] = {"s": s, "la": la, "lo": lo, "on": yerel & ~var}
        H[f"blok_en_{bol}"] = np.where(np.isfinite(s), en, np.nan)
    s, la, lo, yerel = _tepe(A, TUR["atl_sirt"][1], True)
    H["atl_sirt"] = {"s": s, "la": la, "lo": lo, "on": yerel}
    q = duz(p, 1, 1)
    m, la, lo, _ = _tepe(q, ((42.5, 65), (65, 125)))
    H["sib_yuk"] = {"s": f.kutu(p, TUR["sib_yuk"][1]), "la": la, "lo": lo, "on": np.isfinite(m)}
    H["sib_hpa"] = m
    E = f.eksen(z, "oluk")
    y = -f._yuksek_gecir(z)[..., _S(42.5), _B(0):_B(50) + 1]
    ok = np.isfinite(E["yer"])
    H["avr_oluk"] = {"s": y.max(-1), "la": np.where(ok, 42.5, np.nan), "lo": E["yer"], "on": ok}
    H["oluk_egim"] = E["egim"]
    S = siklonlar(p, oro)
    ak = np.where(S[..., 4] == 1, 0, np.nan_to_num(S[..., 3]))            # Karadeniz'dekiler Akdeniz siklonu sayılmaz
    k = ak.argmax(-1)[..., None]
    al = lambda i: np.where(ak.max(-1) > 0, np.take_along_axis(S[..., i], k, -1)[..., 0], np.nan)
    gec = np.isfinite(p).all((-2, -1))
    H["akd_siklon"] = {"s": np.where(gec, ak.max(-1), np.nan), "la": al(0), "lo": al(1), "on": ak.max(-1) > 0}
    H["siklon_hpa"], H["siklon_n"] = al(2), np.where(gec, (ak > 0).sum(-1), np.nan)
    H["karadeniz"] = np.where(gec, np.where(S[..., 4] == 1, np.nan_to_num(S[..., 3]), 0).max(-1), np.nan)
    bos = np.full(z.shape[:-2], np.nan)
    for ad, v in (("zonal", zonal_indeks(z)), ("meridyonal", dolambac(z))):
        H[ad] = {"s": v, "la": bos, "lo": bos, "on": np.isfinite(v)}
    K = kirilma(z)
    H["jet_kirilma"] = {"s": K["s"], "la": K["la"], "lo": K["lo"], "on": np.isfinite(K["lo"])}
    H["kir_ac"] = K["ac"]
    D = dalga(dz)
    H["rossby"] = {"s": D["s"], "la": np.where(np.isfinite(D["lo"]), 50.0, np.nan), "lo": D["lo"], "on": np.isfinite(D["s"])}
    H["dalga_k"], H["faz_hizi"] = D["k"], D["c"]
    lm = (LA[1:] + LA[:-1]) / 2
    ug = -G0 / _f(lm)[:, None] * (z[..., :-1, :] - z[..., 1:, :]) / (2.5 * KM * 1000)
    for ad, (a, b) in (("atl", (-60, 0)), ("avr", (0, 50))):
        i = slice(_B(a), _B(b) + 1)
        H[f"jet_la_{ad}"], H[f"jet_hiz_{ad}"] = jet_yeri(ug[..., i].mean(-1), lm)
        if "u250" in X:
            H[f"jet250_la_{ad}"], H[f"jet250_hiz_{ad}"] = jet_yeri(b_al(np.asarray(X["u250"], "f4"))[..., i].mean(-1), LA)
    return H


# --- yarıküre ölçüleri -------------------------------------------------------------------------------------

def vorteks(z50: np.ndarray, kenar: float) -> dict[str, np.ndarray]:
    """z50 [..., 29, 144] (m), kenar yüksekliği → merkez enlemi/boylamı, en/boy oranı, alan (10⁶ km²), doluluk, kenarın altındaki ayrı büyük parça sayısı (Lambert eş alanlı izdüşüm)."""
    la, lo = np.radians(d7.NLA), np.radians(d7.NLO)
    r = 2 * np.sin((np.pi / 2 - la) / 2)
    x, y = (r[:, None] * np.cos(lo)).ravel(), (r[:, None] * np.sin(lo)).ravel()
    al = (np.cos(la).clip(0)[:, None] * np.ones(len(lo))).ravel()
    al[:len(lo)] = 2 * np.pi * (1 - np.cos(np.radians(1.25))) / len(lo) / np.radians(2.5) ** 2      # kutup satırı: 1,25° yarıçaplı daire düğümlere bölünür
    q = np.maximum(kenar - z50, 0).reshape(*z50.shape[:-2], -1) * al
    M = q.sum(-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        xc, yc = (q * x).sum(-1) / M, (q * y).sum(-1) / M
        dx, dy = x - xc[..., None], y - yc[..., None]
        a, b, c = (q * dx * dx).sum(-1) / M, (q * dy * dy).sum(-1) / M, (q * dx * dy).sum(-1) / M
        k = np.sqrt((a - b) ** 2 + 4 * c ** 2)
        ar = np.sqrt((a + b + k) / np.maximum(a + b - k, 1e-9))
        clat = 90 - np.degrees(2 * np.arcsin(np.hypot(xc, yc) / 2))
    alan = ((z50 < kenar).reshape(q.shape) * al).sum(-1) * np.radians(2.5) ** 2 * 6.371 ** 2
    return {"la": clat, "lo": np.degrees(np.arctan2(yc, xc)), "ar": ar, "alan": alan, "guc": M * np.radians(2.5) ** 2}


def parca_sayisi(z50: np.ndarray, kenar: float, en_az: float = .15) -> np.ndarray:
    """[gün, 29, 144] → 65° K'nin kuzey–güneyinde kenar altında kalan, toplamın en az `en_az`ı kadar alanlı ayrı parça sayısı (momentlerden bağımsız bölünme denetimi). Kenar burada en derin yer ile `kenar`ın ortasıdır."""
    from scipy.ndimage import label
    w = np.cos(np.radians(d7.NLA)).clip(.01)[:, None] * np.ones(144)
    out = np.zeros(len(z50), int)
    for t, z in enumerate(z50):
        m = z < (kenar + z.min()) / 2
        L, n = label(np.concatenate([m, m[:, :1]], 1))
        L = L[:, :-1].copy()
        for j in range(len(L)):                                           # 0 ve 360'ı birleştir
            if m[j, 0] and m[j, -1] and L[j, 0] != L[j, -1]:
                L[L == L[j, -1]] = L[j, 0]
        if m[0].any():
            for q in set(L[0][m[0]]):
                L[L == q] = L[0][m[0]][0]
        S = [w[L == q].sum() for q in np.unique(L[m])]
        out[t] = sum(s >= en_az * sum(S) for s in S) if S else 0
    return out


def dalga_sayilari(dz: np.ndarray, n: int = 8) -> np.ndarray:
    """Yarıküre sapması [..., 29, 144] → 40–60° K ortalamasının 1..n dalga sayısı genlikleri (m) [..., n]."""
    j = (d7.NLA >= 40) & (d7.NLA <= 60)
    w = np.cos(np.radians(d7.NLA[j]))
    x = (dz[..., j, :] * w[:, None]).sum(-2) / w.sum()
    return 2 * np.abs(np.fft.rfft(x, axis=-1))[..., 1:n + 1] / dz.shape[-1]


# --- ölçek ve karar ----------------------------------------------------------------------------------------

def klim_kur(s: np.ndarray, gun: np.ndarray) -> dict[str, np.ndarray]:
    """Şiddet serisi → mevsim ortalaması ve sapması (harmonik) ile ölçeklenmiş serinin 101 yüzdeliği. Yalnız verilen günlerden: hangi kışların verildiği çağıranın sorumluluğudur."""
    ok = np.isfinite(s)
    B = u.harmonik(gun)
    m = np.linalg.lstsq(B[ok], s[ok], rcond=None)[0]
    r = s - B @ m
    v = np.linalg.lstsq(B[ok][:, :3], r[ok] ** 2, rcond=None)[0]
    z = r / np.sqrt(np.maximum(B[:, :3] @ v, .05 * np.mean(r[ok] ** 2)))
    return {"m": m, "v": v, "t": np.array(.05 * np.mean(r[ok] ** 2)), "q": np.percentile(z[ok], np.arange(101))}


def olcekle(s: np.ndarray, k: dict, gun: np.ndarray) -> np.ndarray:
    B = u.harmonik(gun)
    return (s - B @ k["m"]) / np.sqrt(np.maximum(B[:, :3] @ k["v"], k["t"]))


def yuzdelik(z, k: dict) -> np.ndarray:
    return np.interp(z, k["q"], np.arange(101))


def degerlendir(H: dict, K: dict, gun: np.ndarray) -> dict[str, dict[str, np.ndarray]]:
    R = {}
    for t in SEKTOR:
        h = H[t]
        z = olcekle(h["s"], K[t], gun)
        with np.errstate(invalid="ignore"):
            var = h["on"] & (z >= KOSULLU[t]) if t in KOSULLU else h["on"] & np.isfinite(h["s"])
        R[t] = {"var": var, "z": z, "s": h["s"], "la": h["la"], "lo": h["lo"]}
    return R


def vorteks_degerlendir(V: dict, esik: dict, gun: np.ndarray) -> dict:
    """V: `vorteks` çıktısı ve "parca" (`parca_sayisi`); esik: {"la": merkez enlemi, "ar": en/boy}. Bölünme şartı sağlanan gün yer değiştirme sayılmaz."""
    ay = np.asarray(gun, "M8[M]").astype(int) % 12 + 1
    mev = (ay >= 11) | (ay <= 3)
    with np.errstate(invalid="ignore"):
        bol = mev & ((V["ar"] >= esik["ar"]) | (V["parca"] >= 2))
        kay = mev & (V["la"] <= esik["la"]) & ~bol
    return {"vort_kay": {"var": kay, "s": 90 - V["la"], "la": V["la"], "lo": V["lo"]}, "vort_bol": {"var": bol, "s": V["ar"], "la": V["la"], "lo": V["lo"]}}


# --- yaşam döngüsü -----------------------------------------------------------------------------------------

def uzaklik(la1, lo1, la2, lo2):
    a, b = np.radians(la1), np.radians(la2)
    h = np.sin((b - a) / 2) ** 2 + np.cos(a) * np.cos(b) * np.sin(np.radians(np.asarray(lo2) - lo1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.minimum(1, np.sqrt(h)))


def _parcalar(var: np.ndarray, eksik: np.ndarray, la, lo, bosluk: int = 1) -> list[list[int]]:
    """Var olan günlerin birleşmiş parçaları (gün sıraları). Eksik gün boşluk sayılmaz."""
    i = np.flatnonzero(var)
    if not len(i):
        return []
    P = [[int(i[0])]]
    nk = np.concatenate([[0], np.cumsum(~eksik)])
    for a, b in zip(i[:-1], i[1:]):
        bos = nk[b] - nk[a + 1]
        ayri = bos > bosluk
        if not ayri and np.isfinite(la[a] + la[b] + lo[a] + lo[b]):
            ayri = uzaklik(la[a], lo[a], la[b], lo[b]) > HIZ * (b - a)
        P.append([int(b)]) if ayri else P[-1].append(int(b))
    return P


BOSLUK = {"akd_siklon": 0}                                                # siklonlar gün gün başka alçaktır: boş gün köprülenmez, tek tek alçaklar `izle` ile izlenir


def suren(var: np.ndarray, s: np.ndarray, la, lo, tur: str) -> np.ndarray:
    """[gün] → en az `en_az` gün süren parçaların kapladığı günler (aradaki boş gün dahil)."""
    out = np.zeros(len(var), bool)
    for p in _parcalar(var, ~np.isfinite(s), la, lo, BOSLUK.get(tur, 1)):
        if p[-1] - p[0] + 1 >= EN_AZ[tur]:
            out[p[0]:p[-1] + 1] = True
    return out


def yon_adi(derece: float) -> str:
    return YON[int(round(derece / 45)) % 8]


def hareket(t: np.ndarray, la: np.ndarray, lo: np.ndarray) -> dict | None:
    """Merkezin doğrusal gidişi: {"km_gun", "derece" (gittiği yön, kuzeyden saat yönünde), "yon"}. Üç günden az ya da merkez yoksa None; 50 km/günden yavaşsa yön "yerinde"."""
    ok = np.isfinite(la + lo)
    if ok.sum() < 3:
        return None
    t, la, lo = t[ok].astype(float), la[ok], lo[ok]
    lo = lo[0] + (lo - lo[0] + 180) % 360 - 180
    y, x = np.polyfit(t, la, 1)[0] * KM, np.polyfit(t, lo, 1)[0] * KM * np.cos(np.radians(la.mean()))
    h, d = float(np.hypot(x, y)), float(np.degrees(np.arctan2(x, y)) % 360)
    return {"km_gun": round(h), "derece": round(d), "yon": yon_adi(d) if h >= 50 else "yerinde"}


def olaylar(R: dict, tur: str, K: dict | None = None, gun: np.ndarray | None = None) -> list[dict]:
    """Tek dizinin yaşam döngüleri. Gün değerleri dizi sırasıdır; `gun` verilirse tarihler de yazılır."""
    var, s, la, lo = R["var"], R["s"], R["la"], R["lo"]
    n, out = len(var), []
    for p in _parcalar(var, ~np.isfinite(s), la, lo, BOSLUK.get(tur, 1)):
        a, b = p[0], p[-1]
        if b - a + 1 < EN_AZ[tur]:
            continue
        i = np.array(p)
        c = int(i[np.nanargmax(s[i])])
        on = np.arange(max(0, a - 5), a + 1)
        d = int(on[::-1][np.nanargmin(s[on][::-1])]) if np.isfinite(s[on]).any() else a      # eşitlikte en yakını
        e = {"ilk": a, "tepe": c, "son": b, "dogus": d, "gun": b - a + 1, "siddet": float(s[c]), "la": float(la[c]), "lo": float(lo[c]), "la0": float(la[a]), "lo0": float(lo[a]), "la1": float(la[b]), "lo1": float(lo[b]),
             "buyume": float((s[c] - s[d]) / (c - d)) if c > d else None, "sonum": float((s[c] - s[b]) / (b - c)) if b > c else None,
             "hareket": hareket(i, la[i], lo[i]), "acik_bas": bool(not np.isfinite(s[:a]).any()), "acik_son": bool(not np.isfinite(s[b + 1:]).any())}
        if K is not None and "z" in R:
            e["yuzdelik"] = float(yuzdelik(R["z"][c], K[tur]))
        if gun is not None:
            e |= {f"{k}_t": str(gun[e[k]]) for k in ("ilk", "tepe", "son", "dogus")}
        out.append(e)
    return out


def egilim(s: np.ndarray, sd: float) -> str:
    """Son üç günün eğimi: günde 0,15 sd'den az değişim "değişmiyor"."""
    x = s[-3:]
    if np.isfinite(x).sum() < 3:
        return "bilinmiyor"
    d = (x[-1] - x[0]) / 2 / sd
    return "güçleniyor" if d > .15 else "zayıflıyor" if d < -.15 else "değişmiyor"


def izle(S: np.ndarray, en_cok: float = 1000.0) -> list[list[tuple]]:
    """`siklonlar` çıktısı [gün, n, 5] → izler [(gün, enlem, boylam, hPa, derinlik, Karadeniz)]: günden güne en yakın alçak, en çok `en_cok` km; her alçak tek ize girer."""
    acik, bit = [], []
    for t in range(len(S)):
        A = [tuple(float(q) for q in x) for x in S[t] if np.isfinite(x[0])]
        C = sorted((float(uzaklik(iz[-1][1], iz[-1][2], a[0], a[1])), i, k) for i, iz in enumerate(acik) for k, a in enumerate(A))
        ui, uk = set(), set()
        for d, i, k in C:
            if d <= en_cok and i not in ui and k not in uk:
                acik[i].append((t, *A[k]))
                ui.add(i), uk.add(k)
        bit += [iz for i, iz in enumerate(acik) if i not in ui]
        acik = [iz for i, iz in enumerate(acik) if i in ui] + [[(t, *a)] for k, a in enumerate(A) if k not in uk]
    return sorted(bit + acik, key=lambda q: q[0][0])


# --- bugünkü durum ve gidiş -------------------------------------------------------------------------------

BIRIM = {k: v[3] for k, v in {**TUR, **VORTEKS}.items()}
MERKEZLI = tuple(k for k in SEKTOR if TUR[k][1] is not None and k not in ("rossby", "jet_kirilma"))


def simdi(R: dict, K: dict, gun: np.ndarray) -> list[dict]:
    """Durum günlerinin (D−n .. D−1) rejimleri, sözleşmedeki `rejim.simdi` satırları: her tür için son günün hâli. R: `degerlendir` (ve `vorteks_degerlendir`) çıktısı [gün].

    "baslangic": son günde süren parçanın ilk günü; "acik_bas" doğruysa kayıt o gün başladığı için gerçek başlangıç daha eski olabilir. "once": bugün yok ama son beş günde biten olay (aynı olayın arası olabilir). Son günün ölçüsü yoksa "var" ve "once" None'dır: ne sürüyor ne bitti denir. Hareket son parçanın (en çok 7 gün) merkezindendir."""
    out = []
    for t in list(TUR) + [q for q in VORTEKS if q in R]:
        q = R[t]
        n = len(gun) - 1
        var = bool(q["var"][n])
        P = _parcalar(q["var"], ~np.isfinite(q["s"]), q["la"], q["lo"], BOSLUK.get(t, 1)) if var else []
        p = P[-1] if P else []
        i = np.array(p[-7:], int)
        x = {"tur": t, "ad": AD[t], "var": var, "siddet": None if not np.isfinite(q["s"][n]) else round(float(q["s"][n]), 1 if BIRIM[t] not in ("m", "oran") else 0 if BIRIM[t] == "m" else 2), "birim": BIRIM[t],
             "yuzdelik": None if t in VORTEKS or not np.isfinite(q["z"][n]) else round(float(yuzdelik(q["z"][n], K[t]))), "la": None if not np.isfinite(q["la"][n]) else round(float(q["la"][n]), 1), "lo": None if not np.isfinite(q["lo"][n]) else round(float(q["lo"][n]), 1),
             "baslangic": str(gun[p[0]]) if p else None, "gun": p[-1] - p[0] + 1 if p else 0, "acik_bas": bool(p and p[0] == 0), "egilim": egilim(q["z"] if t in SEKTOR else q["s"], 1.0 if t in SEKTOR else .1 if t == "vort_bol" else 3.0),
             "hareket": hareket(i, q["la"][i], q["lo"][i]) if var and t in MERKEZLI and t != "akd_siklon" else None}
        if x["siddet"] is None:
            x["var"] = var = None
        G = [] if var is None or var or t == "akd_siklon" else [e for e in olaylar(q, t, None, gun) if n - e["son"] <= 5]
        x["once"] = {"ilk": G[-1]["ilk_t"], "son": G[-1]["son_t"], "gun": G[-1]["gun"]} if G else None
        x["cumle"] = _simdi_cumle(x)
        out.append(x)
    return out


AY = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık")


def tarih_adi(t: str) -> str:
    return f"{int(t[8:10])} {AY[int(t[5:7]) - 1].capitalize()}"


def yer_adi(la: float | None, lo: float) -> str:
    b = f"{abs(lo):.0f}° {'doğu' if lo >= 0 else 'batı'}"
    return b if la is None else f"{la:.0f}° kuzey, {b}"


def _say(x: float, birim: str) -> str:
    return f"{x:.2f}".replace(".", ",") if birim == "oran" else f"{x:.0f} {birim}" if birim != "%" else f"yüzde {x:.0f}"


def _simdi_cumle(x: dict) -> str:
    if x["siddet"] is None:
        return ""
    if not x["var"]:
        return f"{x['ad']} yok." + (f" {tarih_adi(x['once']['son'])} günü sona eren {x['once']['gun']} günlük olayın ardından." if x["once"] else "") + (f" Mevsim içindeki yüzdeliği {x['yuzdelik']}." if x["yuzdelik"] is not None else "")
    s = f"{x['ad']} var"
    s += f", en az {x['gun']} gündür sürüyor" if x["acik_bas"] else f", {x['gun']} gündür sürüyor" if x["gun"] > 1 else ", son günde belirdi"
    if x["lo"] is not None and x["tur"] in MERKEZLI:
        s += f"; merkezi {yer_adi(None if x['tur'] == 'avr_oluk' else x['la'], x['lo'])}"
    if x["egilim"] != "bilinmiyor":
        s += f"; {x['egilim']}"
    h = x["hareket"]
    if h and h["yon"] != "yerinde":
        s += f", günde {h['km_gun']} km {h['yon']} yönünde gidiyor"
    return s + "."


def pay(v: np.ndarray, var: np.ndarray, w: np.ndarray | None = None) -> np.ndarray:
    """Üye rejimleri v [üye, gün, T] bool, alanı bulunan günler `var` [üye, gün] → [gün, T] yüzde pay (olasılık değildir); üye yoksa NaN."""
    a = var * (np.ones(len(v)) if w is None else w)[:, None]
    n = a.sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n[:, None] > 0, 100 * (v * a[..., None]).sum(0) / n[:, None], np.nan)


EN_PAY = 10.0                                                             # %: ender türlerde (sırtlar) birkaç üye "oluşum" sayılmaz


def gidis(P: np.ndarray, N: np.ndarray, gun: np.ndarray, simdi_: list[dict], omur: dict | None = None, n_etkin: float = 31, ilk: int = 1) -> list[dict]:
    """P [35, T] üye payı (%), N [35, T] aynı günlerin normal sıklığı (%) → sözleşmedeki `rejim.gidis` satırları.

    "olusum": bugün olmayan rejimin payının normalden belirgin yüksek olduğu (≥ 1,645 √(N(100−N)/n_etkin) fark ve en az %10, üç günün ikisinde) ilk gün. "cozulme": bugün olan rejimin payının normale indiği ilk gün. "alt": payın o günden sonra günlerin en az %70'inde (en az 5 gün) aynı ölçüyle normalin altında kaldığı ilk gün. n_etkin bir koşunun üye
    sayısıdır: ardışık günlerde başlayan koşular bağımsız örnek sayılmaz."""
    simdi_var = {x["tur"]: x["var"] for x in simdi_}
    once = {x["tur"] for x in simdi_ if x["once"]}
    out = []
    for k, t in enumerate(SEKTOR):
        p, n = P[:, k], np.clip(N[:, k], 1, 99)
        esik = n + 1.645 * np.sqrt(n * (100 - n) / n_etkin)
        with np.errstate(invalid="ignore"):
            y = np.where(np.isfinite(p), p >= np.maximum(esik, EN_PAY), False)
        sur = np.array([y[d] and y[d:d + 3].sum() >= 2 for d in range(len(y))])
        i = np.flatnonzero(sur)
        var = np.isfinite(p)
        dus = np.where(var, p, 100) <= n - (esik - n)
        j = [d for d in np.flatnonzero(dus) if dus[d:].sum() >= max(5, .7 * var[d:].sum())]
        alt = int(j[0]) if j else None
        x = {"tur": t, "ad": AD[t], "normal": round(float(np.nanmean(N[:, k]))), "gun": [{"d": d + ilk, "tarih": str(gun[d]), "pay": round(float(p[d])), "normal": round(float(N[d, k]))} for d in range(len(p)) if np.isfinite(p[d])], "olusum": None, "cozulme": None, "alt": None if alt is None else {"d": alt + ilk, "tarih": str(gun[alt])}}
        if simdi_var.get(t):
            j = [d for d in range(len(y)) if np.isfinite(p[d]) and p[d] < esik[d] and not sur[d:d + 3].any()]
            if j:
                x["cozulme"] = {"d": j[0] + ilk, "tarih": str(gun[j[0]])}
        elif len(i) and simdi_var.get(t, False) is not None:              # bugünü ölçülmeyen düzen için "kuruluyor" denmez
            x["olusum"] = {"d": int(i[0]) + ilk, "tarih": str(gun[i[0]])}
        if omur and t in omur:
            x["omur"] = omur[t]
        x["yuksek"] = [int(d) + ilk for d in np.flatnonzero(y)]
        c = f"{AD[t]}: "
        if simdi_var.get(t):
            c += f"şu an var; üye payı {x['cozulme']['d']}. günde normale iniyor." if x["cozulme"] else "şu an var; üye payı 35 gün boyunca normalin üstünde."
        elif x["olusum"]:
            d = x["olusum"]["d"]
            e = int(np.nanargmax(np.where(y[d - ilk:d - ilk + 7], p[d - ilk:d - ilk + 7], np.nan))) + d
            c += ("yeniden kuruluyor; " if t in once else "") + f"üye payı {d}. günde normalin üstüne çıkıyor, {e}. günde %{p[e - ilk]:.0f} (o günün normali %{N[e - ilk, k]:.0f})."
        elif alt is None:
            c += "üye payı normalden sürekli biçimde ayrılmıyor."
        if alt is not None:
            q = np.flatnonzero(var[alt:]) + alt
            c += f"{' ' if c[-1] == '.' else ''}{'Üye' if c[-1] == '.' else 'üye'} payı {alt + ilk}. günden sonra çoğu gün normalin altında (ortalama %{p[q].mean():.0f}, normali %{N[q, k].mean():.0f})."
        x["cumle"] = c
        out.append(x)
    return out


# --- sıklık, denetim -----------------------------------------------------------------------------------------

def ayri_olay(gun: np.ndarray, var: np.ndarray, ara: int = 5) -> np.ndarray:
    """Tarih damgalı var/yok dizisi (koşular karışık olabilir) → her satırın olay numarası (yoksa −1): aynı olay en çok `ara` gün aradaki günlerdir."""
    g = np.asarray(gun, "M8[D]").astype(int)
    G = np.unique(g[var])
    no = np.concatenate([[0], np.cumsum(np.diff(G) > ara + 1)]) if len(G) else G
    out = np.full(len(g), -1)
    out[var] = no[np.searchsorted(G, g[var])]
    return out


def bh(p: np.ndarray, q: float = .1) -> np.ndarray:
    """Benjamini ve Hochberg (1995): yanlış bulgu oranı q altında anlamlı sayılanlar. NaN sayılmaz."""
    ok = np.isfinite(p)
    s = np.sort(p[ok])
    k = np.flatnonzero(s <= q * np.arange(1, len(s) + 1) / max(len(s), 1))
    return ok & (p <= (s[k[-1]] if len(k) else -1))


class Olcek:
    """`havadrm/data/rejim7j.npz`: canlı kullanım için son 20 arşiv kışının normali ve ölçekleri."""

    def __init__(self, V: dict):
        self.V = V
        self.oro = V["oro"].astype("f4")
        self.K = {t: {k: V[f"k_{t}_{k}"] for k in ("m", "v", "t", "q")} for t in SEKTOR}
        self.esik = {"la": float(V["vort_la"]), "ar": float(V["vort_ar"])}
        self.kenar = float(V["vort_kenar"])

    def normal(self, alan: str, gun: np.ndarray) -> np.ndarray:
        """alan: z500, msl → [gün, 25, 89]; zn500 → yarıküre [gün, 29, 144]."""
        return np.tensordot(u.harmonik(gun), self.V[f"n_{alan}"], 1).astype("f4")

    def siklik(self, tur: str, gun: np.ndarray, surekli: bool = False) -> np.ndarray:
        """Rejimin o takvim günündeki normal sıklığı (0–1), son 20 arşiv kışı, 00 UTC ölçüsüyle, ±10 gün."""
        k = (np.asarray(gun, "M8[D]") - u.kis(gun).astype(str).astype("M8[Y]").astype("M8[D]")).astype(int) + 92
        return self.V["siklik_suren" if surekli else "siklik"][np.clip(k, 0, 226), SEKTOR.index(tur)]


def yukle(yol: Path = VERI) -> Olcek:
    with np.load(yol, allow_pickle=False) as z:
        return Olcek({k: z[k] for k in z.files})
