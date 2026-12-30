"""7K: her üyede tek tek hava olayları. Alanlardan bölge bölge günlük ölçüler, yüzdelikler, olaylar (soğuk girişi, ani düşüş, derin oluk, siklon gelişimi, kuzeyli taşınım, yağış + soğuk, blokaj kuruluşu ve çözülmesi),
bağımsız sistemler, kayan olay pencereleri ve haftalık ortalamada kaybolma. Ağ, saat, dosya yok; kapalıdır, üretim çağırmaz. Arşivlere uygulayan: `araclar/olay7k.py`. Tanımlar `.cache/7k/tanim_kilit.json`da donmuştur.

Aynı işlevler ERA5'e, geçmiş tahmin üyelerine ve canlı üyelere uygulanır. Alan `b` ızgarası (fizik7g LA × LO, 2,5°), günde bir an (00 UTC).

SINIR   Günde tek an vardır: "24 saat" tek 00 UTC değeri, "48/72/96 saat" art arda 2/3/4 değerdir. Gün içinde başlayıp biten soğuk kaçar.

TANIMLAR
  bölge      `BOLGE`: beş ana bölge, Türkiye'nin üç dilimi (batı 25–30, orta 32,5–37,5, doğu 40–45° D). Dilimler 3'er boylam düğümüdür; bir düğümden küçük ayrıntı yoktur
  sapma      850 hPa sıcaklığının, o kıştan ÖNCEKİ `NORMAL_KIS` kıştan öğrenilen normalden (iki yıllık dalga + aynı kışlardan kestirilen doğrusal ısınma, o kışa taşınmış) farkı. Isınma çıkarılmazsa bugünkü kışlarda soğuğun olağan
             sıklığı kendiliğinden düşer ve her tahmin "olağandan az" görünür
  yüzdelik   değerin, aynı takvim çevresindeki (`YARI_ERA` / `YARI_MODEL` gün) dağılımdaki yeri, 0–100. ERA5'te dağılım önceki kışlardan, üyede MODELİN KENDİ önceki kışlarının aynı vadesindeki (±`YARI_VADE` gün) üyelerindendir:
             vadeye bağlı kayma ve kuyruk hatası böyle gider
  soğuk      yüzdelik ≤ `SOGUK_Y` (10), kuvvetli ≤ `KUVVETLI_Y` (5). Öbür ölçülerde aynı iki sınır, ölçü "olağandışı yanda küçük" olacak biçimde ters çevrilerek
  olay       aynı bölgede en çok `BOSLUK` (2) gün arayla kopan günler tek olaydır. "uzun": art arda en uzun gün sayısı (1 = 24 saat, 2 = 48 saat ...). "asil": uzun ≥ 2 ya da kuvvetli
  sistem     bir olayın sonu ile sonrakinin başı arasında en çok `SISTEM_ARA` (5) gün varsa ikisi tek bağımsız sistemdir
  düşüş      850 hPa sapmasının 24 ve 48 saatteki azalması (mevsim gidişi çıkmış)
  oluk       500 hPa yüksekliğinin ±25° boylamlık ortalamadan bölge içindeki en büyük eksi farkı (m)
  siklon     bölgeyi 5° geniş çevreleyen alanda kapalı yer basıncı çukurunun (rejim7j.siklonlar ölçütü) 24 saatlik derinleşmesi: merkezin basıncı ile bir gün önce 1000 km içindeki en düşük basınç farkı, sin60/sinφ ile
             (Sanders ve Gyakum 1980). `siklon500`: aynı ölçü 500 hPa yüksekliğinde (m); yer basıncı olmayan ECMWF arşivinde yalnız bu vardır. Kapalı çukur yoksa ya da derinleşmiyorsa olay yoktur
  kuzey      bölgenin arazisiz düğümlerinde ortalama 850 hPa kuzeyli rüzgârı, aynı gün soğuk taşınımı varken. `kuzey`: gerçek rüzgâr; `kuzey_t`: yer basıncı ve 850 hPa sıcaklığından türetilmiş jeostrofik rüzgâr (7J'de sınandı)
  yağış      soğuk gün ile yağışlı günün çakışması: 00 UTC anının iki yanındaki 24 saatlerden birinde bölge ortalaması, yağışın kendi dağılımının üst üçte birinde (yüzdelik ≥ `YAGIS_Y`). Kar demek değildir
  blokaj     rejim7j'nin üç blokajı; kuruluş = en az beş günlük parçanın ilk günü, çözülme = son gününden sonraki gün
  kayan pencere   d günü için: olayı d−2..d+2'de BAŞLAYAN üye payı (`pencere_pay`). Takvim haftası yoktur. Üye payı olasılık değildir
  kaybolan   olayı içeren hiçbir 7 günlük kayan ortalama, haftalık ortalamaların kendi dağılımında alt %10'a girmiyor (`kaybolur`). 7 günden uzun olayda olayın içindeki haftalara bakılır
Eksik gün doldurulmaz: soğuk sayılmaz, boşluk da sayılmaz; yanındaki başlangıç "acik" işaretlenir ve pencere payına girmez.
"""
from __future__ import annotations

import numpy as np

from havadrm.analysis import fizik7g as f, rejim7j as r, senaryo7j as s7, ufuk7i as u
from havadrm.analysis.fizik7g import LA, LO

BOLGE = {"batiavrupa": ((45.0, 55.0), (-5.0, 10.0)), **s7.GUZERGAH, "tr_bati": ((35.0, 42.5), (25.0, 30.0)), "tr_orta": ((35.0, 42.5), (32.5, 37.5)), "tr_dogu": ((35.0, 42.5), (40.0, 45.0))}
BOLGE_AD = {"batiavrupa": "Batı Avrupa", **s7.AD, "tr_bati": "Türkiye'nin batısı", "tr_orta": "Türkiye'nin ortası", "tr_dogu": "Türkiye'nin doğusu"}
BA = list(BOLGE)
SOGUK_Y, KUVVETLI_Y, YAGIS_Y = 10.0, 5.0, 100 * 2 / 3
BOSLUK, SISTEM_ARA, YARI_PENCERE = 2, 5, 2
NORMAL_KIS, YARI_ERA, YARI_MODEL, YARI_VADE = 30, 20, 30, 2
KIS_AY = (11, 12, 1, 2, 3)                                                # "kış" sayımı: bu aylarda başlayan olaylar
KAPALI = {"msl": (1.0, 2.75), "z500": (8.0, 22.0)}                       # halkanın en düşüğüne ve ortalamasına göre; 500 hPa'da hidrostatik karşılığı (1 hPa ≈ 8 m)
KM_SIKLON, YUKSEK = 1000.0, 1000.0
YOK = -99.0                                                              # kapalı çukur yok (eksik veri değildir)
HAM = ("t850", "oluk", "siklon", "siklon500", "vk", "ak", "vt", "at", "yagis")      # `olc` çıktısı: °C, m, hPa/24 sa, m/24 sa, m/s, °C/gün, m/s, °C/gün, mm
# olay türü → (ölçü, ad, birim)
TUR = {"soguk": "soğuk girişi", "dusus24": "24 saatte ani düşüş", "dusus48": "48 saatte ani düşüş", "oluk": "derin oluk", "siklon": "siklon gelişimi (yer basıncı)", "siklon500": "siklon gelişimi (500 hPa)", "kuzey": "kuvvetli kuzeyli taşınım (gerçek rüzgâr)",
       "kuzey_t": "kuvvetli kuzeyli taşınım (türetilmiş rüzgâr)", "yagis_soguk": "yağış ve soğuk birlikte"}
TU = list(TUR)
# kayan pencerelerde sayılan olay sınıfları
SINIF = ("soguk", "s48", "s72", "s96", "kuvvetli", "asil", "dusus24", "dusus48", "oluk", "siklon", "siklon500", "kuzey", "kuzey_t", "yagis_soguk")
BLOK = ("gron_blok", "isk_blok", "ural_blok")


# --- günlük ölçüler ----------------------------------------------------------------------------------------

def _uz() -> np.ndarray:
    if not hasattr(_uz, "M"):
        _uz.M = s7._uz() <= KM_SIKLON
    return _uz.M


def derinlesme(x: np.ndarray, alan: str, oro: np.ndarray) -> np.ndarray:
    """x [..., gün, 25, 89] (msl hPa ya da z500 m) → [..., gün, 8]: bölgenin çevresindeki kapalı çukurların en hızlı 24 saatlik derinleşmesi; çukur yoksa `YOK`, bu gün ya da önceki gün eksikse NaN."""
    kap, der = KAPALI[alan]
    j0, j1, i0, i1 = r._S(60.0), r._S(32.5) + 1, r._B(-10.0), r._B(55.0) + 1
    kay = lambda a, b: x[..., j0 + a:j1 + a, i0 + b:i1 + b]
    c = kay(0, 0)
    ic = np.minimum.reduce([kay(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b])
    H = [kay(a, b) for a in range(-2, 3) for b in range(-2, 3) if max(abs(a), abs(b)) == 2]
    with np.errstate(invalid="ignore"):
        cuk = (c <= ic) & (np.minimum.reduce(H) - c >= kap) & (sum(H) / len(H) - c >= der) & (True if alan == "z500" else oro[j0:j1, i0:i1] < YUKSEK)
    cuk[..., 0, :, :] = False
    D = np.full(c.shape, YOK, "f4")
    ix = np.nonzero(cuk)
    if len(ix[0]):
        j, i = ix[-2] + j0, ix[-1] + i0
        once = x[(*ix[:-3], ix[-3] - 1)].reshape(len(j), -1)
        en = np.where(_uz()[j * len(LO) + i] & np.isfinite(once), once, np.inf).min(1)
        D[ix] = (en - x[(*ix[:-2], j, i)]) * np.sin(np.radians(60)) / np.sin(np.radians(LA[j]))
    la, lo, out = LA[j0:j1], LO[i0:i1], []
    for a, b in BOLGE.values():
        m = np.ix_((la >= a[0] - 5) & (la <= a[1] + 5), (lo >= b[0] - 5) & (lo <= b[1] + 5))
        v = D[(..., *m)].max((-1, -2))
        out.append(np.where((v > 0) & np.isfinite(v), v, YOK))
    out = np.stack(out, -1)
    var = np.isfinite(c).all((-1, -2))
    out[~(var & np.concatenate([np.zeros_like(var[..., :1]), var[..., :-1]], -1))] = np.nan
    return out.astype("f4")


def olc(X: dict[str, np.ndarray], oro: np.ndarray) -> dict[str, np.ndarray]:
    """X {"t850" °C, "z500" m, "msl" hPa, "u850", "v850" m/s, "yagis" mm (o günün 00 UTC'sinde BİTEN 24 saat)} [..., gün, 25, 89] → `HAM` ölçüleri [..., gün, 8]; girdisi olmayan ölçü NaN."""
    T, Z, P = X["t850"], X["z500"], X.get("msl")
    bos = np.full((*T.shape[:-2], len(BA)), np.nan, "f4")
    q = lambda x, m=None: np.stack([s7.kutu(x, k, m) for k in BOLGE.values()], -1).astype("f4")
    alcak = (oro < YUKSEK).astype("f4")
    h = f._yuksek_gecir(Z)
    out = {a: bos for a in HAM} | {"t850": q(T), "oluk": np.stack([-h[..., s7.s.kesik(k)[0], s7.s.kesik(k)[1]].min((-1, -2)) for k in BOLGE.values()], -1).astype("f4"), "siklon500": derinlesme(Z, "z500", oro)}
    if P is not None:
        out["siklon"] = derinlesme(P, "msl", oro)
        ut, vt = s7.ruzgar850(P, T)
        out["vt"], out["at"] = q(vt, alcak), q(f.tasinim(T, ut, vt), alcak)
    if "v850" in X:
        out["vk"], out["ak"] = q(X["v850"], alcak), q(f.tasinim(T, X["u850"], X["v850"]), alcak)
    if "yagis" in X:
        out["yagis"] = q(X["yagis"])
    return out


def bloklar(z: np.ndarray, N: np.ndarray) -> np.ndarray:
    """z500 [..., gün, 25, 89] (kayması çıkarılmış), N [gün, 25, 89] normal → [..., gün, 3] int8: o gün en az beş günlük blokajın içinde mi (1/0), alan yoksa −1. rejim7j'nin ölçütleri olduğu gibi."""
    A = r.duz(z - N)
    g, s2 = r.ters_akis(z, A)
    var = np.isfinite(z).all((-1, -2))
    out = np.zeros((*var.shape, 3), "i1")
    for k, (t, C) in enumerate(zip(BLOK, (g, s2, s2))):
        s_, la, lo, _ = r._tepe(A, r.TUR[t][1], True)
        v, _, bla, blo = r._blok(C, A, r.TUR[t][1])
        la, lo = np.where(v, bla, la), np.where(v, blo, lo)
        for ix in np.ndindex(var.shape[:-1]):
            if v[ix].any():
                out[ix][:, k] = r.suren(v[ix], s_[ix], la[ix], lo[ix], t)
    out[~var] = -1
    return out


# --- normal, sapma, yüzdelik -------------------------------------------------------------------------------

def normal_kur(gun: np.ndarray, T: np.ndarray, w: int, n: int = NORMAL_KIS) -> np.ndarray:
    """Kış w'den önceki n kışın (kayıt daha önce bitiyorsa kaydın son n kışı, baştaki kışlarda kaydın ilk n kışı) günlerinden [6, bölge]: iki yıllık dalga ve kıştan kışa eğim (°C/yıl, w'de sıfır)."""
    K = u.kis(gun)
    son = min(max(w - 1, K.min() + n - 1), K.max())
    m = (K > son - n) & (K <= son) & np.isfinite(T).all(1)
    return np.linalg.lstsq(np.c_[u.harmonik(gun[m]), K[m] - float(w)], T[m].astype("f8"), rcond=None)[0]


def normal(C: np.ndarray, gun: np.ndarray, w: int) -> np.ndarray:
    """[gün, bölge] normal, °C; gün hangi kıştaysa eğim o kışa göredir."""
    g = np.asarray(gun, "M8[D]").ravel()
    return (np.c_[u.harmonik(g), u.kis(g) - float(w)] @ C).reshape(*np.shape(gun), -1)


def an_benzet(gun: np.ndarray, x: np.ndarray, gun00: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Günlük ortalamalardan (x) 00 UTC değeri: G−1 ve G'nin ortalaması, ortak günlerde ölçülen mevsimlik fark ve yayılım oranıyla. Bu bir ölçü birimi çevirisidir, iklim bilgisi taşımaz."""
    a = np.full(x.shape, np.nan)
    ard = (gun[1:] - gun[:-1]).astype(int) == 1
    a[1:][ard] = (x[1:].astype("f8") + x[:-1])[ard] / 2
    i = np.minimum(np.searchsorted(gun, gun00), len(gun) - 1)
    m = (gun[i] == gun00) & np.isfinite(a[i]).all(1) & np.isfinite(y).all(1)
    H, p, q = u.harmonik(gun00[m]), a[i[m]], y[m].astype("f8")
    cp, cq = np.linalg.lstsq(H, p, rcond=None)[0], np.linalg.lstsq(H, q, rcond=None)[0]
    B = u.harmonik(gun)
    return B @ cq + (a - B @ cp) * ((q - H @ cq).std(0) / (p - H @ cp).std(0))


def takvim(a, b) -> np.ndarray:
    """Yılın günü uzaklığı."""
    return np.abs((u.yilgun(a) - u.yilgun(b) + 183) % 365 - 183)


def sira(x: np.ndarray, S: np.ndarray, enaz: int = 100) -> np.ndarray:
    """x'in S örneğindeki yüzdeliği (eşitlerin yarısı); S'nin NaN'ları düşer, örnek azsa NaN."""
    S = np.sort(S[np.isfinite(S)])
    if len(S) < enaz:
        return np.full(x.shape, np.nan, "f4")
    p = 50 * (np.searchsorted(S, x, "left") + np.searchsorted(S, x, "right")) / len(S)
    return np.where(np.isfinite(x), p, np.nan).astype("f4")


def tersine(M: dict[str, np.ndarray], A: np.ndarray) -> dict[str, np.ndarray]:
    """Ölçüler [..., gün, bölge] ve 850 hPa sapması A → olay türü başına "olağandışı yanda küçük" dizi; `hafta`: o gün başlayan 7 günün ortalama sapması."""
    kay = lambda n: np.concatenate([np.full_like(A[..., :n, :], np.nan), A[..., n:, :] - A[..., :-n, :]], -2)
    H = np.full_like(A, np.nan)
    H[..., :-6, :] = np.lib.stride_tricks.sliding_window_view(A, 7, axis=-2).mean(-1)
    return {"soguk": A, "dusus24": kay(1), "dusus48": kay(2), "oluk": -M["oluk"], "siklon": -M["siklon"], "siklon500": -M["siklon500"], "kuzey": M["vk"], "kuzey_t": M["vt"], "yagis": M["yagis"], "hafta": H}


def bayrak(P: dict[str, np.ndarray], M: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Yüzdelikler ve ham ölçüler → (var [..., gün, bölge, tür] bool, eksik aynı biçimde)."""
    V, E = [], []
    ky = np.fmax(P["yagis"], np.concatenate([P["yagis"][..., 1:, :], np.full_like(P["yagis"][..., :1, :], np.nan)], -2))      # anın öncesindeki ve sonrasındaki 24 saat
    with np.errstate(invalid="ignore"):
        for t in TU:
            p = P["soguk"] if t == "yagis_soguk" else P[t]
            v, e = p <= SOGUK_Y, ~np.isfinite(p)
            if t in ("siklon", "siklon500"):
                v &= M[t] > 0
            elif t in ("kuzey", "kuzey_t"):
                v &= (M["ak" if t == "kuzey" else "at"] < 0) & (M["vk" if t == "kuzey" else "vt"] < 0)
            elif t == "yagis_soguk":
                v, e = v & (ky >= YAGIS_Y), e | ~np.isfinite(ky)
            V.append(v), E.append(e)
    return np.stack(V, -1), np.stack(E, -1)


# --- olaylar ------------------------------------------------------------------------------------------------

def parcala(var: np.ndarray, eksik: np.ndarray, bosluk: int = BOSLUK) -> dict[str, np.ndarray]:
    """[dizi, gün] bool → olaylar (dizi, ilk, son, gun: var olan gün sayısı, uzun: art arda en uzun, acik_bas, acik_son) ve "no": var olan günlerin sırasına göre olay numarası, "d", "t": o günlerin dizisi ve günü."""
    d, t = np.nonzero(var)
    if not len(d):
        z = np.zeros(0, int)
        return {k: z for k in ("dizi", "ilk", "son", "gun", "uzun", "no", "d", "t")} | {"acik_bas": z.astype(bool), "acik_son": z.astype(bool)}
    nk = np.concatenate([np.zeros((len(var), 1), int), np.cumsum(~eksik, 1)], 1)
    ayni = d[1:] == d[:-1]
    bos = nk[d[1:], t[1:]] - nk[d[1:], np.minimum(t[:-1] + 1, var.shape[1])]
    yeni = np.concatenate([[True], ~ayni | (bos > bosluk)])
    kop = np.concatenate([[True], ~ayni | (t[1:] - t[:-1] != 1)])        # art arda gün koşusu
    no, bas = np.cumsum(yeni) - 1, np.flatnonzero(yeni)
    kb = np.flatnonzero(kop)
    boy = np.diff(np.append(kb, len(d)))
    uzun = np.zeros(len(bas), int)
    np.maximum.at(uzun, no[kb], boy)
    son = np.append(bas[1:], len(d)) - 1
    ilk, s = t[bas], t[son]
    n = var.shape[1]
    return {"dizi": d[bas], "ilk": ilk, "son": s, "gun": np.diff(np.append(bas, len(d))), "uzun": uzun, "no": no, "d": d, "t": t,
            "acik_bas": (ilk == 0) | eksik[d[bas], np.maximum(ilk - 1, 0)], "acik_son": (s == n - 1) | eksik[d[bas], np.minimum(s + 1, n - 1)]}


def aralikta(x: np.ndarray, d: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Her olay için x[d, a..b] toplamı (uçlar dizinin içine kırpılır)."""
    c = np.concatenate([np.zeros((len(x), 1)), np.cumsum(np.nan_to_num(x.astype("f8")), 1)], 1)
    n = x.shape[1]
    return c[d, np.clip(b + 1, 0, n)] - c[d, np.clip(a, 0, n)]


def olaylar(P: dict[str, np.ndarray], M: dict[str, np.ndarray], S: np.ndarray, hafta: np.ndarray, pazartesi: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Bütün türlerin olay dökümü. P yüzdelikler, M ham ölçüler, S kayması düzeltilmiş 850 hPa sapması, hafta 7 günlük ortalama sapma: [dizi, gün, bölge]. pazartesi [dizi, gün] bool.

    Sütunlar: dizi, bolge, tur (`BA`, `TU` sırası), ilk, tepe, son (gün sırası), gun, uzun, yuzde (en uç yüzdelik), kuvvetli, siddet (türün kendi biriminde en uç değer; soğukta °C sapma), acik_bas, acik_son; yalnız soğukta: giris (°C: olay başlamadan önceki
    üç günün en ılığından en soğuk güne düşüş), asil, sistem (dizi içinde, yalnız asil olaylar; −1 yok), kuzeyli ve yagisli (gün sayısı; −1 veri yok), hafta_ort (°C, olayı içeren haftaların en soğuğu), hafta_y (onun yüzdeliği), kaybolur ve
    takvimde_kaybolur (1/0, −1 bakılamadı)."""
    V, E = bayrak(P, M)
    D = {"soguk": S, "yagis_soguk": S, "oluk": M["oluk"], "siklon": M["siklon"], "siklon500": M["siklon500"], "kuzey": M["vk"], "kuzey_t": M["vt"],
         "dusus24": np.concatenate([S[:, :1] * np.nan, np.diff(S, axis=1)], 1), "dusus48": np.concatenate([S[:, :2] * np.nan, S[:, 2:] - S[:, :-2]], 1)}
    out, n = [], S.shape[1]
    for ib in range(S.shape[2]):
        for it, t in enumerate(TU):
            Q = parcala(V[:, :, ib, it], E[:, :, ib, it])
            m = len(Q["dizi"])
            if not m:
                continue
            p = P["soguk" if t == "yagis_soguk" else t][Q["d"], Q["t"], ib]
            k = np.lexsort((p, Q["no"]))[np.flatnonzero(np.diff(Q["no"], prepend=-1))]      # olayın en uç günü
            q = {a: Q[a] for a in ("dizi", "ilk", "son", "gun", "uzun", "acik_bas", "acik_son")} | {"bolge": np.full(m, ib), "tur": np.full(m, it), "tepe": Q["t"][k], "yuzde": p[k], "siddet": D[t][Q["d"][k], Q["t"][k], ib]}
            q["kuvvetli"] = q["yuzde"] <= KUVVETLI_Y
            bos = np.full(m, -1)
            q |= {"giris": np.full(m, np.nan), "asil": np.zeros(m, bool), "sistem": bos, "kuzeyli": bos, "yagisli": bos, "hafta_ort": np.full(m, np.nan), "hafta_y": np.full(m, np.nan), "kaybolur": bos, "takvimde_kaybolur": bos}
            if t == "soguk":
                d, a, b = q["dizi"], q["ilk"], q["son"]
                once = np.stack([np.where(a - j >= 0, S[d, np.maximum(a - j, 0), ib], np.nan) for j in (1, 2, 3)])
                q["giris"] = np.where(np.isfinite(once).any(0), np.where(np.isfinite(once), once, -np.inf).max(0) - q["siddet"], np.nan)
                q["asil"] = (q["uzun"] >= 2) | q["kuvvetli"]
                q["sistem"] = sistemle(d, a, b, q["asil"])
                for ad, tt in (("kuzeyli", "kuzey"), ("yagisli", "yagis_soguk")):
                    i = TU.index(tt)
                    i = i if ad == "yagisli" or (~E[:, :, ib, i]).any() else TU.index("kuzey_t")
                    pay = 2 if ad == "kuzeyli" else 0                     # kuzeyli taşınım soğuktan en çok iki gün önce de sayılır
                    q[ad] = np.where(aralikta(~E[:, :, ib, i], d, a, b) > 0, aralikta(V[:, :, ib, i], d, a - pay, b), -1).astype(int)
                L = b - a + 1
                h0, h1 = np.where(L <= 7, b - 6, a), np.where(L <= 7, a, b - 6)      # olayı içeren (uzunsa içindeki) haftaların ilk günleri
                kol = np.arange(n)
                ic = (kol >= h0[:, None]) & (kol <= h1[:, None])
                y = np.where(ic, P["hafta"][d, :, ib], np.nan)
                tam = np.isfinite(y).any(1)
                j = np.where(np.isfinite(y), y, np.inf).argmin(1)
                q["hafta_y"], q["hafta_ort"] = np.where(tam, y[np.arange(m), j], np.nan), np.where(tam, hafta[d, j, ib], np.nan)
                butun = np.isfinite(y).sum(1) == h1 - h0 + 1
                q["kaybolur"] = np.where(tam & (q["hafta_y"] <= SOGUK_Y), 0, np.where(butun, 1, -1))
                if pazartesi is not None:
                    ic = pazartesi[d] & (kol >= a[:, None] - 6) & (kol <= b[:, None])
                    y = np.where(ic, P["hafta"][d, :, ib], np.nan)
                    var = np.isfinite(y).any(1)
                    q["takvimde_kaybolur"] = np.where(var, (np.where(np.isfinite(y), y, np.inf).min(1) > SOGUK_Y).astype(int), -1)
            out.append(q)
    if not out:
        return {}
    Z = {k: np.concatenate([q[k] for q in out]) for k in out[0]}
    i = np.lexsort((Z["ilk"], Z["tur"], Z["bolge"], Z["dizi"]))
    TIP = {"yuzde": "f4", "siddet": "f4", "giris": "f4", "hafta_ort": "f4", "hafta_y": "f4", "dizi": "i4", "sistem": "i2", "acik_bas": "?", "acik_son": "?", "kuvvetli": "?", "asil": "?"}
    return {k: v[i].astype(TIP.get(k, "i2")) for k, v in Z.items()}


def sistemle(d: np.ndarray, a: np.ndarray, b: np.ndarray, asil: np.ndarray, ara: int = SISTEM_ARA) -> np.ndarray:
    """Bölge içinde (dizi, ilk) sıralı olaylardan asil olanların sistem numarası (dizi başına 0'dan), öbürleri −1."""
    out = np.full(len(d), -1)
    i = np.flatnonzero(asil)
    if len(i):
        yd = np.concatenate([[True], d[i][1:] != d[i][:-1]])
        yeni = yd | np.concatenate([[True], a[i][1:] - b[i][:-1] - 1 > ara])
        s = np.cumsum(yeni)
        out[i] = s - s[np.flatnonzero(yd)[np.cumsum(yd) - 1]]
    return out


def sinif_maske(O: dict[str, np.ndarray], c: str) -> np.ndarray:
    s = O["tur"] == TU.index("soguk")
    return {"soguk": s, "s48": s & (O["uzun"] >= 2), "s72": s & (O["uzun"] >= 3), "s96": s & (O["uzun"] >= 4), "kuvvetli": s & O["kuvvetli"], "asil": s & O["asil"]}[c] if c in SINIF[:6] else O["tur"] == TU.index(c)


def baslangic(O: dict[str, np.ndarray], n_dizi: int, n: int) -> np.ndarray:
    """[dizi, gün, bölge, sınıf] bool: o gün başlayan olay var mı; başlangıcı görülmeyen (açık) olaylar girmez."""
    B = np.zeros((n_dizi, n, len(BA), len(SINIF)), bool)
    for k, c in enumerate(SINIF):
        m = sinif_maske(O, c) & ~O["acik_bas"]
        B[O["dizi"][m], O["ilk"][m], O["bolge"][m], k] = True
    return B


def bakilir(P: dict[str, np.ndarray], M: dict[str, np.ndarray]) -> np.ndarray:
    """[dizi, gün, bölge, sınıf] bool: o gün bir başlangıç görülebilir mi (o günün ve önceki günün ölçüsü var)."""
    E = bayrak(P, M)[1]
    v = ~E & np.concatenate([np.zeros_like(E[:, :1]), ~E[:, :-1]], 1)
    return np.stack([v[..., 0 if k < 6 else TU.index(c)] for k, c in enumerate(SINIF)], -1)


def kayan(B: np.ndarray, G: np.ndarray | None, yari: int = YARI_PENCERE) -> np.ndarray:
    """B [dizi, gün, ...] başlangıçlar, G aynı biçimde bakılabilen günler → [dizi, gün, ...] float: d−yari..d+yari'de başlangıç var mı (1/0); pencerenin bir günü bile bakılamıyorsa NaN."""
    w = 2 * yari + 1
    dol = lambda x: np.concatenate([np.zeros_like(x[:, :yari]), x, np.zeros_like(x[:, :yari])], 1)
    k = np.lib.stride_tricks.sliding_window_view(dol(B), w, axis=1).any(-1).astype("f4")
    if G is not None:
        k[~np.lib.stride_tricks.sliding_window_view(dol(G), w, axis=1).all(-1)] = np.nan
    return k


def pencere_pay(K: np.ndarray) -> np.ndarray:
    """[üye, gün, ...] → [gün, ...] üye payı, %; bakılabilen üye yoksa NaN. Olasılık değildir."""
    n = np.isfinite(K).sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, 100 * np.nansum(K, 0) / n, np.nan).astype("f4")


def blok_gecis(B: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """`bloklar` çıktısı [dizi, gün, 3] → (kuruluş, çözülme) bool: blokajlı parçanın ilk günü ve son gününden sonraki gün; komşu günü eksik olan geçiş sayılmaz."""
    o, s = B[:, :-1], B[:, 1:]
    z = np.zeros_like(B[:, :1], bool)
    return np.concatenate([z, (o == 0) & (s == 1)], 1), np.concatenate([z, (o == 1) & (s == 0)], 1)
