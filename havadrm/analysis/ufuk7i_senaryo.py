"""7I 35 günlük ürün: üye havuzu, en iyi tahmin, senaryolar, blokaj payı, soğuk rezerv, yol, yağış eğilimi, adlar. Ağ, saat, dosya yok; kapalıdır, üretim çağırmaz. Elle: `araclar/ufuk7i.py`.

Izgara `b` (2,5°, `fizik7g.LA × LO`). Vade d: D+d 00 UTC. Kaydırılmış üye dizisi [üye, d = 1..35, 25, 89]; koşunun yetişmediği ya da kesimde yayımlanmamış günü NaN'dır.

  hazne     bütün üyeler tek sırada (`araclar/ufuk7i.py`: Hazne): D ve önceki üç GEFS koşusu, 15. güne kadar IFS ve AIFS
  pencere   GEFS'in önceki koşusu uzun vadede pencerenin son günlerine yetmez: en çok `EKSIK` günü eksik koşu eldeki günlerin ortalamasıyla girer, fazlası girmez
  senaryo   Avrupa–Atlantik kutusunda 500 hPa yüksekliği ve 850 hPa sıcaklığının ilk bileşenlerinde ağırlıklı k-ortalama. Öbek sayısı, havuzun rastgele yarılarında aynı öbekleri
            yeniden veren (`KARAR`) en büyük sayıdır; ikisi bile yinelenmiyorsa senaryo yazılmaz, eşiğe çok yakınsa sayının kesin olmadığı yazılır. Öbekler sürekli bir dağılımın bölümleri olabilir: `ayrik` bunu rastgele alanlarla sınar
  harita    senaryo haritası yalnız kendi üyelerinin ağırlıklı ortalamasıdır; ayarlı üyelerle (`ufuk7i.birlestir`), bu yüzden senaryoların paylı ortalaması en iyi tahmindir
  gerçek    blokaj, rezerv, yol ve temsilî gidiş ayarlı değil, yalnız kayması düzeltilmiş gerçek üyelerden okunur
  pay       üyelerin ağırlık payıdır, olasılık değildir
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import label

from . import fizik7g as f, harita_alan as ha, harita_senaryo as hs, ufuk7i as u

GUN = 35
EKSIK = 2                                                                # pencerenin en çok bu kadar son günü eksik olabilir; bedeli `ufuk7i.puan["eksik_gun"]`da 0, 1, 2 gün için ölçüldü
BOLGE = ((30.0, 75.0), (-60.0, 60.0))                                    # öbeklemenin baktığı Atlantik–Avrupa–Türkiye kutusu
VARYANS, KARAR, EN_AZ_PAY, EN_COK_OBEK = .60, .70, .10, 4                # Kasım–Aralık 2026'nın üç gününe bakılarak seçildi; geçmiş beceriyle sınanmadı
EN_AZ_BILESEN = 4                                                        # tek iki bileşende yarı havuzların merkezleri kendiliğinden bağıntılıdır, yinelenme ölçüsü anlamsızlaşır
YARI, RASTGELE = 2000, 100                                                # 40 yarıyla ölçünün hatası 0,02–0,05'ti ve senaryo sayısı tohumla değişiyordu; 2000 yarıyla 0,01'in altındadır
SINIRDA = .03                                                            # ölçü eşiğe bundan yakınsa senaryo sayısı kesin sayılmaz
SOGUK = hs.SOGUK
W = np.cos(np.radians(f.LA))
IZ_LO = f.LO <= 75.1                                                     # harita paketinin `b` ızgarası 75° doğuda biter
KUTU = {"turkiye": ((35.0, 42.5), (25.0, 45.0)), "balkan": ((40.0, 47.5), (17.5, 27.5))}


def kesik(b) -> tuple:
    return np.ix_((f.LA >= b[0][0]) & (f.LA <= b[0][1]), (f.LO >= b[1][0]) & (f.LO <= b[1][1]))


# --- ızgara ----------------------------------------------------------------------------------------------

def bire(x: np.ndarray) -> np.ndarray:
    """2,5° `b` → 1° harita düğümleri, iki doğrusal ara değer; 80° kuzeyin üstü ve 20°'nin altı NaN. Yeni ayrıntı eklemez."""
    return hs.tasi(x, f.LA, f.LO)


def ikibucuga(x: np.ndarray) -> np.ndarray:
    """1° → `b` düğümleri (boylam 75°'ye kadar), iki doğrusal ara değer."""
    y, z = hs.LA[0] - f.LA, f.LO[IZ_LO] - hs.LO[0]
    j, i = np.minimum(y.astype(int), hs.GUNEY_SATIR - 2), np.minimum(z.astype(int), len(hs.LO) - 2)      # 20° kuzeyin altındaki boş satıra dokunulmaz
    a, b = (y - j)[:, None], z - i
    g = lambda p, q: x[..., p, :][..., q]
    return (1 - a) * ((1 - b) * g(j, i) + b * g(j, i + 1)) + a * ((1 - b) * g(j + 1, i) + b * g(j + 1, i + 1))


def ince(x: np.ndarray) -> np.ndarray:
    """1° alanın 2,5°'nin taşıyamadığı ayrıntısı: alan − (2,5°'ye indirilip geri çıkarılmışı)."""
    b = ikibucuga(x)
    return x - hs.tasi(b, f.LA, f.LO[IZ_LO])


# --- pencere ve havuz ------------------------------------------------------------------------------------

def pencere(A: np.ndarray, ad: str) -> np.ndarray:
    """[üye, 35, 25, 89] → [üye, 25, 89]. Eksik gün yalnız pencerenin sonunda ve en çok `EKSIK` kadar olabilir (kısa pencerede gün başına bir); yoksa üye NaN."""
    a, b = u.PENCERE[ad]
    n, x = b - a + 1, A[:, a - 1:b]
    v = np.isfinite(x[:, :, 0, 0]) & np.isfinite(x[:, :, -1, -1])
    say = v.sum(1)
    izin = EKSIK if n >= 6 else 0
    iyi = (say >= n - izin) & (v.cumsum(1)[:, -1] == np.where(v, np.arange(1, n + 1), 0).max(1)) & v[:, 0]
    out = np.full((len(A), *A.shape[2:]), np.nan, "f4")
    for m in np.unique(say[iyi]):
        s = iyi & (say == m)
        out[s] = x[s, :m].mean(1)
    return out


def eksik_gun(A: np.ndarray, ad: str) -> np.ndarray:
    """[üye] pencerenin kaç gününün eksik olduğu."""
    a, b = u.PENCERE[ad]
    return (~np.isfinite(A[:, a - 1:b, 0, 0])).sum(1)


# --- öbekler ---------------------------------------------------------------------------------------------

def ozellik(X: dict[str, np.ndarray], w: np.ndarray) -> np.ndarray:
    """{alan: [üye, 25, 89]} (z500, t850) → [üye, bileşen]: kutuda alan ağırlıklı, alan başına toplam değişintisi eşit, `VARYANS`ı taşıyan ilk bileşenler (ağırlıklı ortalama çıkarılmış)."""
    j, i = kesik(BOLGE)
    P = []
    for a in ("z500", "t850"):
        y = X[a][:, j, i] * np.sqrt(W[j])
        y = (y - np.tensordot(w, y, 1)).reshape(len(w), -1)
        P.append(y / np.sqrt(w @ (y ** 2).sum(1)))
    F = np.concatenate(P, 1).astype("f8")
    U, s, _ = np.linalg.svd(np.sqrt(w)[:, None] * F, full_matrices=False)
    n = max(int(np.searchsorted((s ** 2).cumsum() / (s ** 2).sum(), VARYANS)) + 1, EN_AZ_BILESEN)
    return U[:, :n] * s[:n] / np.sqrt(w)[:, None]


def ortala(Y: np.ndarray, w: np.ndarray, k: int, r, tekrar: int) -> tuple[float, np.ndarray, np.ndarray]:
    """Ağırlıklı k-ortalama, `tekrar` başlangıcın en iyisi → (kalan değişinti, üye başına öbek, merkezler). Başlangıçlar birlikte yürür: 2000 yarı havuz böyle saniyelerde biter."""
    C = np.stack([Y[r.choice(len(Y), k, replace=False, p=w)] for _ in range(tekrar)])
    y2, p, Yt = (Y ** 2).sum(1)[None, :, None], Y.shape[1], np.ascontiguousarray(Y.T)
    def uzak(C):
        return y2 + (C ** 2).sum(2)[:, None] - 2 * (Y @ C.reshape(-1, p).T).reshape(len(Y), tekrar, k).transpose(1, 0, 2)
    for _ in range(100):
        G = (uzak(C).argmin(2)[..., None] == np.arange(k)) * w[None, :, None]
        n = G.sum(1)
        y = np.where(n[..., None] > 0, (Yt @ G.transpose(1, 0, 2).reshape(len(Y), -1)).reshape(p, tekrar, k).transpose(1, 2, 0) / np.maximum(n, 1e-300)[..., None], C)
        dur = bool((np.abs(y - C) <= 1e-8 + 1e-5 * np.abs(C)).all())      # np.allclose, denetimleri olmadan
        C = y
        if dur:
            break
    D = uzak(C)
    e = np.maximum(D.min(2), 0) @ w
    q = int(e.argmin())
    return float(e[q]), D[q].argmin(1), C[q]


def yinelenme(Y: np.ndarray, w: np.ndarray, C: np.ndarray, r, yari: int = YARI) -> float:
    """Havuzun rastgele yarılarında bulunan öbek merkezlerinin tam havuzunkilerle en kötü eşleşen bağıntısının ortalaması (Michelangeli ve öbürleri 1995'teki sınıflanabilirlik ölçüsü)."""
    out = []
    for _ in range(yari):
        i = r.choice(len(Y), len(Y) // 2, replace=False)
        B = ortala(Y[i], w[i] / w[i].sum(), len(C), r, 10)[2]
        out.append(((C @ B.T) / np.linalg.norm(C, axis=1)[:, None] / np.linalg.norm(B, axis=1)).max(1).min())
    return float(np.mean(out))


def sayi_sec(yin: dict[int, float], pay: dict[int, float], esik: float = KARAR) -> int:
    """Yinelenen (`yin` ≥ eşik, yuvarlanmamış) ve en küçük payı yeten en büyük öbek sayısı; yoksa 1."""
    return max((k for k in yin if yin[k] >= esik and pay[k] >= EN_AZ_PAY), default=1)


def obekle(X: dict[str, np.ndarray], w: np.ndarray, tohum: int = 7) -> tuple[np.ndarray | None, dict, np.ndarray]:
    """→ (üye başına öbek ya da None, {"k", "yinelenme": {k: değer}, "aciklanan", "p", "ayrik", "bilesen"}, özellik uzayı). w toplamı 1.

    Eşik `SINIRDA` kadar oynatıldığında sayı değişiyorsa "sinirda": True ve "sinir_k": olabilecek sayılar yazılır; seçim değişmez.
    p: aynı bileşen değişintisine sahip, öbeksiz (normal dağılımlı) rastgele havuzların bu kadar değişintiyi açıklama payı; 0,10'un altındaysa öbekler gerçekten ayrıdır."""
    Y, r = ozellik(X, w), np.random.default_rng(tohum)
    T, B, yin = float(w @ (Y ** 2).sum(1)), {}, {}
    for k in range(EN_COK_OBEK, 1, -1):
        e, g, C = ortala(Y, w, k, r, 60)
        yin[k], B[k] = yinelenme(Y, w, C, r), (1 - e / T, g)
    pay = {k: min(w[g == j].sum() for j in range(k)) for k, (_, g) in B.items()}
    k, S = sayi_sec(yin, pay), sorted({sayi_sec(yin, pay, KARAR + d) for d in (-SINIRDA, 0, SINIRDA)})
    bilgi = {"k": k, "yinelenme": {q: round(v, 3) for q, v in yin.items()}, "sinir": KARAR, "bilesen": Y.shape[1], "yari": YARI} | ({"sinirda": True, "sinir_k": S} if len(S) > 1 else {})
    if k == 1:
        return None, bilgi, Y
    ac, g = B[k]
    sd = np.sqrt(w @ Y ** 2)
    nul = []
    for _ in range(RASTGELE):
        Z = r.standard_normal(Y.shape) * sd
        Z -= w @ Z
        nul.append(1 - ortala(Z, w, k, r, 10)[0] / float(w @ (Z ** 2).sum(1)))
    p = float(np.mean(np.array(nul) >= ac))
    sira = np.argsort([-w[g == j].sum() for j in range(k)])               # en büyük pay ilk
    return np.argsort(sira)[g], bilgi | {"aciklanan": round(ac, 3), "p": round(p, 2), "ayrik": p < .10}, Y


def temsil_sec(X: dict[str, np.ndarray], M: dict[str, np.ndarray], w: np.ndarray, kutular: list[tuple[str, str]], eksik: np.ndarray) -> tuple[int, dict]:
    """Senaryonun haritasına (M) en çok benzeyen gerçek üye. X [üye, 25, 89]: üyelerin GÖSTERİLEN sapması; yalnız senaryonun üyeleri, w ağırlıkları.

    Önce adı kuran kutularda ("p"|"t", kutu) işareti senaryoyla aynı olan üyeler, sonra dönemi en az eksikle kapsayanlar aday olur; içlerinden `BOLGE`de üç alanın kareli farkı
    (enlem ağırlıklı, alan başına öbek içi değişintiyle ölçekli) en küçük olan seçilir. → (sıra, {"bagint": 500 ve 850 hPa bağıntılarının ortalaması 0–1, "uzaklik", "elendi": işaret elemesi yapılabildi mi})"""
    ok = np.ones(len(w), bool)
    for tur, ad in kutular:
        a, k = ("msl", BASINC) if tur == "p" else ("t850", SICAKLIK)
        b = next(q[1] for q in k if q[0] == ad)
        ok &= f.kutu(X[a], b) * float(f.kutu(M[a], b)) > 0
    aday = ok if ok.any() else np.ones(len(w), bool)
    aday = np.nonzero(aday & (eksik == eksik[aday].min()))[0]
    j, i = kesik(BOLGE)
    U = 0
    for a in X:
        e = ((X[a][:, j, i] - M[a][j, i]) ** 2 * W[j]).mean((1, 2))
        U = U + e / max(float(w @ e / w.sum()), 1e-12) / len(X)
    n = int(aday[U[aday].argmin()])
    b = float(np.mean([bagint(X[a][n], M[a], BOLGE) for a in ("z500", "t850")]))
    return n, {"bagint": round(min(max(b, 0.0), 1.0), 2), "uzaklik": round(float(np.sqrt(U[n])), 2), "elendi": bool(ok.any())}


# --- blokaj ----------------------------------------------------------------------------------------------

def blok(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Bir üyenin z500'ü [gün, 25, 89] (m, eksik gün NaN) → (o gün ters akış, en az 96 saat süren ters akışın parçası) bool; tanımlar `harita_alan.blok_an`, `blok_suren`. 2,5°'de merkez 45–65° kuzeydir."""
    with np.errstate(invalid="ignore"):
        B = ha.blok_an(z, f.LA, 2.5)
    S, _ = ha.blok_suren(B, [24 * k for k in range(len(z))], f.LA, f.LO)
    return B, S == 2


def pay_bolgeleri(P: np.ndarray, N: np.ndarray | None, n: float, en_cok: int = 3, kutu=((30.0, 80.0), (-90.0, 90.0)), en_az: float = 10.0) -> list[dict]:
    """Üye payının (P, %) kendi geçmişindeki paydan (N, %) belirgin büyük olduğu bitişik bölgeler: P ≥ `en_az` ve P − N ≥ 1,645 √(N(100−N)/n) (n etkin üye). Bölgenin en yüksek yeri yazılır."""
    if N is None:
        return []
    g = np.maximum(N, 1.0)
    ok = (P >= en_az) & (P - N >= 1.645 * np.sqrt(g * (100 - g) / n))
    m = np.zeros_like(ok)
    m[kesik(kutu)] = True
    L, k = label(ok & m, np.ones((3, 3)))
    out = []
    for q in range(1, k + 1):
        b = L == q
        if b.sum() < 2:                                                  # tek düğüm: gürültü
            continue
        j, i = np.unravel_index(np.where(b, P, -1).argmax(), P.shape)
        out.append({"la": float(f.LA[j]), "lo": float(f.LO[i]), "ad": hs.yer_adi(f.LA[j], f.LO[i]), "pay": round(float(P[j, i])), "normal": round(float(N[j, i])), "_b": float((np.where(b, P - N, 0) * W[:, None]).sum())})
    ad = {}
    for x in sorted(out, key=lambda x: -x.pop("_b")):                    # aynı yer adı bir kez
        ad.setdefault(x["ad"], x)
    return list(ad.values())[:en_cok]


# --- yağış -----------------------------------------------------------------------------------------------

KURAK = .25                                                              # mm/gün: normali bundan küçük düğümde oran yazılmaz


def yagis_orani(P: np.ndarray, w: np.ndarray, N: np.ndarray) -> np.ndarray:
    """P [üye, 25, 89] pencere ortalaması (mm/gün), N [üye, 25, 89] o üyenin kendi vadesindeki model normali → normalin yüzdesi. Modelin yağış yanlılığı böylece düşer. Kurak düğüm NaN."""
    m = np.isfinite(P).all((1, 2)) & (w > 0)
    if not m.any():
        return np.full(P.shape[1:], np.nan)
    q = w[m] / w[m].sum()
    a, b = np.tensordot(q, P[m], 1), np.tensordot(q, N[m], 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(b >= KURAK, 100 * a / b, np.nan)


# --- yol -------------------------------------------------------------------------------------------------

YOL_EN_AZ = 5


def orta_yol(P: np.ndarray, w: np.ndarray, en_az_pay: float = .5) -> list[list[float]]:
    """P [üye, an, (enlem, boylam)] → an an ortanca yer ve üyelerin yarısını içeren yarıçap (km): [[sıra, enlem, boylam, km]]. Üyelerin ağırlıkça yarısından azı izlenebiliyorsa ya da yarısı 1500 km'ye sığmıyorsa yol orada biter."""
    out = []
    for h in range(P.shape[1]):
        ok = np.isfinite(P[:, h]).all(-1)
        if ok.sum() < YOL_EN_AZ or w[ok].sum() < en_az_pay * w.sum():
            break
        la, lo = (hs.yuzdelik(P[ok, h, k], w[ok], .5) for k in (0, 1))
        km = hs.yuzdelik(ha.km(la, lo, P[ok, h, 0], P[ok, h, 1]), w[ok], .5)
        if km > 1500:
            break
        out.append([h, round(la, 1), round(lo, 1), round(km)])
    return out


def bilesik_yol(S: np.ndarray, w: np.ndarray, sd: np.ndarray, gun: list[int], tohum: int = 5) -> tuple[dict | None, str]:
    """15. günden sonra: senaryonun üyelerinin [üye, gün, 25, 89] 850 hPa sapmasının bileşik soğuk çekirdeği dönem boyunca yer değiştiriyor mu. sd [gün, 25, 89]: o vadede modelin kendi geçmiş üyelerinin günlük yayılımı.

    Yol yalnız (1) bileşik çekirdek ilk ve son günlerde en az bir sd soğuksa (senaryonun üyesi herhangi bir geçmiş üyeden ayırt edilebiliyorsa) ve (2) üyeler yeniden örneklendiğinde yer değiştirme belirsizliğinden büyükse yazılır."""
    n = S.shape[1]
    q, m = max(2, n // 3), kesik(hs.REZERV)
    v = np.isfinite(S).all((1, 2, 3))
    if v.sum() < 2 * YOL_EN_AZ:
        return None, "Dönemin bütün günlerine yetişen üye az; yol hesaplanmadı."
    X, p = S[v][:, :, m[0], m[1]], w[v] / w[v].sum()
    la, lo, s = f.LA[m[0][:, 0]], f.LO[m[1][0]], sd[:, m[0], m[1]]
    bas, son = X[:, :q].mean(1), X[:, -q:].mean(1)
    sb, ss = s[:q].mean(0), s[-q:].mean(0)

    def yer(x, k):
        z = np.tensordot(k, x, 1)
        return z
    zb, zs = yer(bas, p) / sb, yer(son, p) / ss
    en = min(-zb.min(), -zs.min())
    if en < 1:
        return None, f"Senaryonun ortak soğuk çekirdeği dönemin başında ya da sonunda modelin geçmiş üyelerinin olağan yayılımından ayırt edilmiyor ({en:.1f} standart sapma; en az 1 aranır).".replace(".", ",", 1)
    nk = lambda z: (float(la[np.unravel_index(z.argmin(), z.shape)[0]]), float(lo[np.unravel_index(z.argmin(), z.shape)[1]]))
    A, B = nk(zb), nk(zs)
    r, U = np.random.default_rng(tohum), []
    for _ in range(200):
        k = np.bincount(r.choice(len(p), len(p), p=p), minlength=len(p)) / len(p)
        a, b = nk(yer(bas, k) / sb), nk(yer(son, k) / ss)
        U.append((ha.km(*a, *A), ha.km(*b, *B)))
    bel, yol = np.percentile(np.array(U).sum(1), 80), float(ha.km(*A, *B))
    if yol <= bel:
        return None, f"Soğuk çekirdeğin yer değiştirmesi ({yol:.0f} km) belirsizliğinden ({bel:.0f} km) büyük değil."
    return {"p": [[24 * gun[0], *A], [24 * gun[-1], *B]], "km": round(yol), "belirsizlik_km": round(float(bel)), "uye": int(v.sum())}, ""


# --- adlar -----------------------------------------------------------------------------------------------

# kutu → (pencere ortalamasının bakıldığı alan, artı adı, eksi adı). Sıra, eşit güçte önceliktir
BASINC = (("kuzey", ((57.5, 70.0), (5.0, 40.0)), "Kuzeyde yüksek basınç", "Kuzeyde alçak basınç"),
          ("gronland", ((60.0, 77.5), (-60.0, -20.0)), "Grönland çevresinde yüksek basınç", "Grönland çevresinde alçak basınç"),
          ("atlantik", ((40.0, 55.0), (-40.0, -10.0)), "Atlantik'te yüksek basınç", "Atlantik'te alçak basınç"),
          ("orta", ((45.0, 55.0), (0.0, 25.0)), "Orta Avrupa'da yüksek basınç", "Orta Avrupa'da alçak basınç"),
          ("akdeniz", ((32.5, 42.5), (0.0, 25.0)), "Akdeniz'de yüksek basınç", "Akdeniz'de alçak basınç"),
          ("rusya", ((50.0, 65.0), (45.0, 70.0)), "Rusya'da yüksek basınç", "Rusya'da alçak basınç"))
SICAKLIK = (("turkiye", KUTU["turkiye"], "Türkiye"), ("balkan", KUTU["balkan"], "Balkanlar"), ("orta", ((45.0, 55.0), (0.0, 20.0)), "Orta Avrupa"), ("iskandinav", ((57.5, 70.0), (5.0, 30.0)), "İskandinavya"),
            ("rusya", ((50.0, 62.5), (32.5, 60.0)), "Rusya'nın batısı"))
AD_ESIK = {"msl": (.35, 1.0), "t850": (.35, 1.0)}                        # (havuzun o kutudaki üye yayılımına oran, hPa / °C): ikisini de geçmeyen sapma ada girmez


def ad_olculeri(M: dict[str, np.ndarray], sd: dict[str, dict[str, float]]) -> list[tuple[float, str, str, float, float]]:
    """Senaryo haritasının (gösterilen sapma) kutu ortalamaları → [(güç, "p"|"t", kutu, sapma, oran)], güçlüden zayıfa; eşiği geçmeyen yok."""
    out = []
    for tur, alan, L in (("p", "msl", BASINC), ("t", "t850", SICAKLIK)):
        for q in L:
            v = float(f.kutu(M[alan], q[1]))
            o = v / sd[alan][q[0]]
            if abs(o) >= AD_ESIK[alan][0] and abs(v) >= AD_ESIK[alan][1]:
                out.append((abs(o), tur, q[0], v, o))
    return sorted(out, reverse=True)


def kutu_sd(X: dict[str, np.ndarray], w: np.ndarray) -> dict[str, dict[str, float]]:
    """Havuzun kutu ortalamalarındaki ağırlıklı üye yayılımı."""
    def sd(x):
        return float(np.sqrt(w @ (x - w @ x) ** 2))
    return {a: {q[0]: sd(f.kutu(X[a], q[1])) for q in L} for a, L in (("msl", BASINC), ("t850", SICAKLIK))}


def _sicak(P: list[tuple]) -> str:
    """Aynı işaretli en çok iki bölge tek sözde: "Balkanlar ve Türkiye soğuk"."""
    y = {q[0]: q[2] for q in SICAKLIK}
    return f"{' ve '.join(y[k] for _, _, k, *_ in P)} {'soğuk' if P[0][3] < 0 else 'ılıman'}"


def adlar(O: list[list[tuple]]) -> tuple[list[str], list[list[tuple[str, str]]]]:
    """Senaryoların ölçülerinden (adlar, adı kuran kutular ("p"|"t", kutu)). Kural: en güçlü basınç sapması + Türkiye (geçmiyorsa Balkanlar, o da geçmiyorsa en güçlü) sıcaklık sapması.
    Türkiye ile Balkanlar'ın ikisi de eşiği geçerse ikisi de yazılır: aynı yöndeyse birlikte, ters yöndeyse güçlü olan önde ("Balkanlar soğuk, Türkiye ılıman").

    Hiçbiri eşiği geçmiyorsa "Normale yakın". İki senaryonun adı aynı çıkarsa her birine kendi sıradaki basınç sapması eklenir; o da ayırmıyorsa sıradaki sıcaklık sapması."""
    y = {q[0]: q for q in BASINC}

    def kur(L, ek):
        P, T = [x for x in L if x[1] == "p"][:1 + (ek > 0)], [x for x in L if x[1] == "t"]
        yakin = sorted((x for x in T if x[2] in ("turkiye", "balkan")), key=lambda x: x[2] != "turkiye")
        ters = len(yakin) == 2 and yakin[0][3] * yakin[1][3] < 0
        t = sorted(yakin, reverse=True) if ters else yakin or T[:1]
        fazla = [x for x in T if x not in t][:ek - 1] if ek > 1 else []
        parca = [y[x[2]][2 if x[3] > 0 else 3] for x in P] + ([_sicak([x]) for x in t] if ters else [_sicak(t[::-1])] if t else []) + [_sicak([x]) for x in fazla]
        return parca, [(x[1], x[2]) for x in (*P, *t, *fazla)]
    N = [kur(L, 0) for L in O]
    for ek in (1, 2, 3):
        if len({tuple(n[0]) for n in N}) == len(N):
            break
        A = [n[0] for n in N]
        N = [kur(L, ek) if A.count(n[0]) > 1 else n for L, n in zip(O, N)]
    out = [", ".join([n[0]] + [x if x[:1] in "İT" or x.split()[0] in ("Balkanlar", "Orta", "Rusya'nın", "Grönland", "Atlantik'te", "Akdeniz'de", "Rusya'da") else x[0].lower() + x[1:] for x in n[1:]]) if n else "Normale yakın" for n, _ in N]
    return [f"{a} ({k + 1})" if out.count(a) > 1 else a for k, a in enumerate(out)], [k for _, k in N]


def adlandir(O: list[list[tuple]]) -> list[str]:
    return adlar(O)[0]


DONUS = .5                                                               # °C: işaret değişimi sayılması için dönemin iki ucunda da aranan en küçük sapma


def donus_notu(x: list[float]) -> str | None:
    """Türkiye kutusunun günlük 850 hPa sapmaları dönem içinde işaret değiştiriyorsa söz; adda dönem ortalaması yazdığı için gerekir."""
    if x[0] * x[-1] >= 0 or min(abs(x[0]), abs(x[-1])) < DONUS:
        return None
    return "Türkiye önce ılıman, dönemin sonunda soğuyor." if x[0] > 0 else "Türkiye önce soğuk, dönemin sonunda ılıyor."


# --- karşılaştırma ---------------------------------------------------------------------------------------

def bagint(a: np.ndarray, b: np.ndarray, kutu=((20.0, 80.0), (-90.0, 75.0))) -> float:
    """İki sapma haritasının alan ağırlıklı bağıntısı (ortalama çıkarılmadan; `ufuk7i`nin "acc"si gibi)."""
    j, i = kesik(kutu)
    x, y = a[j, i], b[j, i]
    w = np.broadcast_to(W[j], x.shape)
    v = np.isfinite(x) & np.isfinite(y)
    return float((w * x * y)[v].sum() / np.sqrt((w * x * x)[v].sum() * (w * y * y)[v].sum()))


def rms(a: np.ndarray, kutu=((20.0, 80.0), (-90.0, 75.0))) -> float:
    j, i = kesik(kutu)
    x = a[j, i]
    w = np.broadcast_to(W[j], x.shape)
    return float(np.sqrt((w * x * x).sum() / w.sum()))


def gecis(A: dict[int, int], B: dict[int, int], w: np.ndarray, na: list[str], nb: list[str]) -> list[dict]:
    """İki dönemin senaryoları arasında üyelerin geçişi. A, B: {üye sırası: öbek}; yalnız iki dönemde de bulunan üyeler. pay: "den" senaryosunun üyelerinin "e"ye geçen ağırlık payı."""
    ort = [m for m in A if m in B]
    out = []
    for i, a in enumerate(na):
        L = [m for m in ort if A[m] == i]
        t = sum(w[m] for m in L)
        out += [{"den": a, "e": b, "pay": round(float(sum(w[m] for m in L if B[m] == j) / t), 2), "uye": sum(B[m] == j for m in L)} for j, b in enumerate(nb)] if t > 0 else []
    return out
