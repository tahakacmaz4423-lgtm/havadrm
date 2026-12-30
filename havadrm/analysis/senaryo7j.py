"""7J fiziksel senaryo çözümlemesi: senaryonun kendi üyelerinden basınç merkezleri, sırt ve oluk eksenleri, soğuk rezerv, taşınım, jet, blokaj, deniz etkisi ve soğuğun güzergâhları; soğuk ulaşan ve ulaşmayan üyelerin geriye doğru
gün gün ayrışması; ilk 72 saatin sonuca duyarlılığı. Kapalıdır, üretim çağırmaz. Üst yarı saf işlevlerdir (ağ, saat, dosya yok); dosya okuyan ve yazan kısım en alttaki `calistir`dır.

    python -m havadrm.analysis.senaryo7j dogrula            850 hPa rüzgâr türetmesinin sınaması → .cache/7j/senaryo_ruzgar.json
    python -m havadrm.analysis.senaryo7j referans           GEFS yeniden tahminlerinde güzergâh, taşınım ve deniz ölçüleri (modelin olağan payı) → .cache/7j/senaryo_ref.npz
    python -m havadrm.analysis.senaryo7j gecmis             duyarlılık ve ayrışma yönteminin geçmiş koşularda sınaması → .cache/7j/senaryo_gecmis.json
    python -m havadrm.analysis.senaryo7j canli KLASÖR [GÜN ...]   KLASÖR/GÜN/yz.json'daki senaryolar (değiştirilmez) → .cache/7k/senaryo_GÜN.json ve .npz (`canli_dosya`; 7J'nin ilk çıktısı .cache/7j'de durur)

Alan: `b` ızgarası (fizik7g LA × LO). Üye dizileri [üye, 35, 25, 89], d = 1..35 (D+d 00 UTC). Sapmalar gösterim normaline (1991–2020) göredir. Üyeler AYARSIZDIR, yalnız modelin bilinen kayması çıkarılmıştır: senaryo haritası
(`ufuk7i.birlestir` ile normale çekilmiş) ile küçük farklar bu yüzdendir; merkezin haritadaki karşılığı ayrıca "harita" altında yazılır.

TANIMLAR
  önceki dönem   pencereden hemen önceki eşit uzunlukta dönem (17–23 için 10–16)
  merkez         bileşik yer basıncının kapalı yerel ucu: 8 komşusundan yüksek/alçak ve ±5° halkanın ortalamasından en az `BELIRGIN` hPa farklı. pay: kendi dönem ortalamasında 1000 km içinde aynı türden merkezi olan üyeler
  eksen          500 hPa yüksekliğinin ±25° boylamlık ortalamadan farkının enlem enlem izlenen ucu (35–70° K), en az 10° enlem boyunca kesintisiz
  türetilmiş rüzgâr  850 hPa yüksekliği yer basıncı ve 850 hPa sıcaklığından hidrostatik olarak, rüzgâr ondan jeostrofik. Sınaması `ruzgar_olc`; ölçüt (sonuçtan önce): kutu ortalamasında u ve v bağıntısı ≥ 0,80, taşınım ≥ 0,70
  soğuk gün      kutunun 850 hPa sapması ≤ `SOGUK` (−4,3 °C, `ufuk7i_senaryo.SOGUK`). Güzergâh payı: dönemde en az bir soğuk günü olan üyeler. Giriş: önceki gün eşiğin üstündeyken eşiğin altına inilen gün; bir üyenin birden çok girişi olabilir
  ulaşan üye     Türkiye kutusunda en az bir soğuk günü olan üye. `EN_AZ_ULASAN`dan azsa grup "en soğuk çeyrek" (dönem ortalaması en düşük %25) olur; ikisi de her zaman yazılır
  ayrışma        Farklı gün başlayan koşuların üyeleri değiş tokuş edilemez: fark koşu içinde alınır, etiketler yalnız koşu içinde karıştırılır (`tabakali`). Alan ölçüsü 30–80° K'de t²'nin alan ağırlıklı ortalaması, üç alan birlikte.
                 Sınama pencerenin ORTA gününden geriye gün gün yürür ve %5'te geçemeyen ilk günde durur: sabit sıralı sınamadır, çok gün denendiği için ayrıca düzeltme gerekmez. Yer adı, o gün üç alanın bütün noktalarında
                 Benjamini–Hochberg %10'u geçen en güçlü noktadan verilir. Sınama gücü sınırlıdır: "ayrışma başlangıcı" bu kadar üyeyle GÖRÜLEBİLEN ilk gündür
  duyarlılık     1–3. gün alanlarıyla üyenin Türkiye sonucu arasındaki koşu içi bağıntı; noktalar öbür koşulardan seçilir, dışarıda bırakılan koşuda ölçülür; şans payı bütün seçimin yinelendiği karıştırmalardandır
  pay            üye payıdır, olasılık değildir
  belirgin       payın olağandan farkı, SIRADAN koşuların oynaklığını %90 düzeyinde aşıyor mu (`Oynaklik`). Üyeler bağımsız sayılmaz: aynı koşunun üyeleri koşunun ortak işaretini, art arda günlerin koşuları da birbirininkini taşır.
                 Bağıntılar olayın kendisinden, aynı vadede ölçülür (soğuk günü olan üye; düzenin üye günleri): 16. günden sonra 93 üyenin soğuk payı 15–30, düzen payı türüne göre 7–60 bağımsız üyeninki kadar oynar ("etkin"). Eski ölçü 1/Σw² (yaklaşık 91) idi. `ufuk7j.pay_sinamasi` benzetimi de aynı sayıları verir;
                 `ufuk7j.etkin_uye`nin "pay"ı (9–15) gizli değişken içindir, var/yok payının iki terimli formülüne konmaz

ÇIKTI  .cache/7k/senaryo_GÜN.json
  izle       {liste, metin}: yalnız sınamayı geçen dönemlerin yerleri; liste boşsa metin nedenini söyler
  donem      {g2 | h3 | h4 | h5 | s..: {vade: [a, b], ilk, son, havuz: fizik, senaryo: [{kimlik, ad, pay, ana, +fizik}],
             ayrisma: {tanim: esik|ceyrek (metne giren), bilinen: sayılar, duyarli: öbür tanımın sonucu, esik | ceyrek: {d, tarih, yer, p: {gün: [üç alan birlikte, z500, t850, msl]}, metin, not} | {neden}},
             gerekli: {n, p, anlamli, yer, metin}: Türkiye'ye soğuk gelmesi için ne farklı olmalı (pencereden hemen önceki dört günün, a−4..a−1, alanları; dönemin içi sayılmaz), kacis: {uye, bati, dogu}: soğuk yalnız batıda ya da yalnız doğuda kalan üyeler,
             duyarlilik: {capraz: {r, p, r_ogrenme, uye}, gecti, ozellik}}}
  fizik      onceki_donem, merkez, eksen, rezerv, tasinim, jet, blokaj, deniz, guzergah {pay, normal, belirgin −1|0|1, etkin, ilk_gun, giris, ..}, gelis (Türkiye'ye giriş kapısı), satir: [{baslik, metin}] sekiz başlık
  gelisme    önümüzdeki üç günde 500 hPa yüksekliği ve yer basıncının en çok değiştiği yerler (sonuca bağı sınanmamış betimleme);  gercek: geçmiş gün için kutu sapmaları ve `yakinlik` (yoksa null);  iki günün karşılaştırması `kiyasla(yeni, eski)`
       .cache/7k/senaryo_GÜN.npz
  uye_kaynak, uye_kosu, uye_no [üye];  kutu [üye, 35, 4 `bolge`] °C;  o, o_gercek [üye, 35, 6 `olcu`];  la, lo, alan (z500 m, t850 °C, msl hPa)
  <dönem>_{esik|ceyrek}_{fark|gecti} [35 gün, 3 alan, 25, 89]: ulaşan − ulaşmayan üyeler, koşu içi;  <dönem>_{esik|ceyrek}_uye, senaryo_<kimlik>_uye [üye]
  <dönem>_{gerekli|bati|dogu}_{fark|gecti} [3, 25, 89];  <dönem>_duyarlilik [9 `duyarlilik_sira`, 25, 89]. Karşılaştırma yapılamayan dönemin anahtarı yoktur
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import numpy as np

from . import durum7i as d7, fizik7g as f, harita_senaryo as hs, rejim7j as r, ufuk7i as u, ufuk7i_senaryo as s

LA, LO, KM = f.LA, f.LO, f.KM
W = np.cos(np.radians(LA))
G0, RD, OM, GAMMA = 9.80665, 287.05, 7.292e-5, .0065
SOGUK = s.SOGUK
ALAN = ("z500", "t850", "msl")
GUZERGAH = {"italya": f.KAPI["italya"], "balkanlar": f.KAPI["balkan"], "turkiye": s.KUTU["turkiye"], "kafkasya": f.KAPI["kafkasya"]}
AD = {"italya": "İtalya", "balkanlar": "Balkanlar", "turkiye": "Türkiye", "kafkasya": "Kafkasya"}
KARADENIZ = ((42.5, 45.0), (30.0, 37.5))                                  # yalnız deniz düğümleri
SST_HUCRE = ((45, 30), (45, 35), (45, 40), (40, 40))                      # 5° `s` ızgarasının Karadeniz hücreleri
DENIZ_FARK = 13.0                                                        # °C: deniz yüzeyi − 850 hPa; göl/deniz etkili kar için bilinen alt sınır (Holroyd 1971)
BELIRGIN, MERKEZ_KM = 1.0, 1000.0
EN_AZ_ULASAN, CEYREK = 10, .25
EKSEN_M, EKSEN_EN = 15.0, 5
EN_AZ_FARK = {"z500": 30.0, "t850": 1.5, "msl": 3.0}
ERKEN = 6                                                                # gün: 165 ECMWF koşusunda ayrışmanın dönem başından önceliğinin %90'lık değeri (5–6)
KARIS, ALFA, FDR = 1000, .05, .10
ALFA3 = ALFA / 3                                                         # dönem başına üç karşılaştırma: gerekli, batı, doğu
BOL = (LA >= 30) & (LA <= 80)                                            # alan ölçüsünün baktığı kuşak
ALAN_AD = {"z500": "500 hPa yüksekliği", "t850": "850 hPa sıcaklığı", "msl": "yer basıncı"}
BIRIM = {"z500": "m", "t850": "°C", "msl": "hPa"}


def sayi(x: float, n: int = 1, arti: bool = False) -> str:
    """Türkçe ondalık yazım; yarım yukarı (sıfırdan uzağa) yuvarlanır, ekrandaki yuvarlamayla aynı; −0 yazılmaz."""
    x = float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP)) + 0.0
    return (f"{x:+.{n}f}" if arti else f"{x:.{n}f}").replace(".", ",").replace("-", "−")


YER_EK = (((33.0, 36.0), (28.0, 34.0), "Doğu Akdeniz"), ((36.5, 38.5), (36.0, 41.0), "Güneydoğu Anadolu"),
          ((56.0, 67.0), (78.0, 112.0), "Orta Sibirya"), ((67.5, 77.5), (80.0, 112.0), "Taymır çevresi"), ((51.0, 56.0), (84.0, 112.0), "Güney Sibirya"), ((43.0, 47.0), (81.0, 94.0), "Çin'in kuzeybatısı"), ((47.0, 49.0), (82.0, 87.5), "Çin'in kuzeybatısı"),
          ((44.0, 51.0), (88.0, 116.0), "Moğolistan"), ((35.0, 44.0), (76.0, 108.0), "Çin'in kuzeybatısı"), ((20.0, 44.0), (108.0, 123.0), "Çin"), ((44.0, 50.0), (116.0, 130.0), "Çin'in kuzeydoğusu"), ((50.0, 73.0), (112.0, 130.0), "Doğu Sibirya"))
ADSIZ_KM = 1000.0                                                        # en yakın ad bundan uzaksa ve `YER_EK`te değilse o nokta metinde yer olarak gösterilmez


def buyukluk(x: float, alan: str) -> str:
    """Mutlak büyüklük ve birim; yükseklikte tam metre."""
    return f"{sayi(abs(x), 0 if alan == 'z500' else 1)} {BIRIM[alan]}"


def yer(la: float, lo: float) -> str:
    """En yakın yer adı; en yakın adın yanıltıcı olduğu yerler (Türkiye'nin güneyi ve İç Asya) `YER_EK`ten."""
    return next((ad for (a, b), (c, e), ad in YER_EK if a <= la <= b and c <= lo <= e), None) or hs.yer_adi(la, lo)


def adsiz() -> np.ndarray:
    """[25, 89] bool: adı güvenle söylenemeyen düğümler (Kuzey Kutbu çevresi, Çin'in güneyi, okyanusun ortası)."""
    if not hasattr(adsiz, "M"):
        adsiz.M = np.array([[not any(p <= a <= q and c <= o <= e for (p, q), (c, e), _ in YER_EK) and min(float(hs.km(a, o, y[1], y[2])) for y in hs.YERLER) > ADSIZ_KM for o in LO] for a in LA])
    return adsiz.M


# --- dönem ve kutu ----------------------------------------------------------------------------------------

def onceki(a: int, b: int) -> tuple[int, int]:
    n = b - a + 1
    return max(1, a - n), a - 1


def donem(X: np.ndarray, a: int, b: int, eksik: int = s.EKSIK) -> np.ndarray:
    """[üye, 35, ...] → [üye, ...]: a..b günlerinin ortalaması; `eksik`ten çok günü olmayan üye NaN."""
    x = X[:, a - 1:b]
    v = np.isfinite(x.reshape(*x.shape[:2], -1)).all(2) if x.ndim > 2 else np.isfinite(x)
    n = v.sum(1)
    k = v.reshape(*v.shape, *[1] * (x.ndim - 2))
    with np.errstate(invalid="ignore", divide="ignore"):
        o = np.where(k, x, 0).sum(1) / n.reshape(-1, *[1] * (x.ndim - 2))
    o[n < max(1, b - a + 1 - eksik)] = np.nan
    return o


def bilesik(P: np.ndarray, w: np.ndarray) -> np.ndarray:
    """[üye, ...] ve ağırlık → ağırlıklı ortalama; NaN üye düşer."""
    m = (w > 0) & np.isfinite(P.reshape(len(P), -1)).all(1)
    return np.tensordot(w[m] / w[m].sum(), P[m], 1) if m.any() else np.full(P.shape[1:], np.nan)


def kutu(x: np.ndarray, k, maske: np.ndarray | None = None) -> np.ndarray:
    """Alan ağırlıklı kutu ortalaması; `maske` [25, 89] verilirse yalnız o düğümler (arazi dışlaması)."""
    j, i = s.kesik(k)
    a = np.broadcast_to(W[j], (len(j), i.shape[1])) * (1 if maske is None else maske[j, i])
    return (x[..., j, i] * a).sum((-1, -2)) / a.sum()


def etkin(w: np.ndarray) -> float:
    """Yalnız ağırlıkların eşitsizliği: (Σw)²/Σw². Üyeleri bağımsız sayar, anlamlılık sınamasında kullanılmaz (`Oynaklik`)."""
    return float(w.sum() ** 2 / (w ** 2).sum()) if w.sum() > 0 else 0.0


def payla(b: np.ndarray, w: np.ndarray, var: np.ndarray | None = None) -> float:
    """b [üye] bool → ağırlık payı, %."""
    q = w if var is None else w * var
    return float(100 * (q * b).sum() / q.sum()) if q.sum() > 0 else np.nan


def belirgin(p: float, n: float, et: float, sd: float | None = None) -> int:
    """Pay olağandan şansla açıklanamayacak kadar farklı mı (%90): 1, −1, 0. et: BAĞIMSIZ üye karşılığı (`Oynaklik`), üye sayısı değil; sd: bir üyenin payının olağan sapması (%), yoksa var/yok sayılır."""
    g = min(max(n, 1.0), 99.0)
    return int(np.sign(p - n)) if abs(p - n) >= 1.645 * (np.sqrt(g * (100 - g)) if sd is None else sd) / np.sqrt(max(et, 1)) else 0


# --- sıradan koşuların oynaklığı ---------------------------------------------------------------------------------

US_PAY, US_FARK = .7, .44                                                # koşular arası bağıntının gün arasıyla azalma üssü. 1–3 gün arası arşivde yok; ölçülen (ECMWF, 3,5 ve 7 gün, `erken7k.json`) 0,44. İkisi de temkinli yandan:
#                                                                          payın sınamasında koşular daha benzer (0,7), iki analizin farkında daha az benzer (0,44) sayılır


class Oynaklik:
    """GEFS yeniden tahminlerinin (343 koşu, 11 üye, haftada bir) aynı vadedeki oynaklığı: bir üyenin payının değişintisi, aynı koşunun iki üyesinin bağıntısı `ic`, 7 gün arayla iki koşunun ortak işaretinin bağıntısı `r7`.
    olay "soguk": dönemde en az bir soğuk günü olmak (`GUZERGAH`, dört kutu birlikte; bağıntı gizli normal değişkende, `erken7k.cift_bul`). olay "gun": üyenin dönemdeki günlerinden kaçında düzenin bulunduğu (tür başına; bağıntıya bir standart hata eklenir). olay "ortalama": Türkiye kutusunun dönem ortalaması.
    7 gün arası ancak penceresi 35. günde bitenden bir hafta öncesine kadar ölçülür; sonrasında "soguk" için ölçülen ile `ufuk7j.kosu_bagi`ndan bağımlılığı BÜYÜK olan alınır, öbürlerinde son ölçülen r7 (en az 0,7) sürer."""

    def __init__(self, D):
        with np.load(_yol() / "7j/senaryo_ref.npz") as z:
            g = z["kosu"].astype("M8[D]")
            self.C = z["C"] + (u.kis(np.array([D], "M8[D]"))[0] - u.kis(g)).astype("f8")[:, None, None, None] * isinma(D)[:4]
        with np.load(_yol() / "7j/rejim_gefsr.npz") as z:
            assert (z["kosu"].astype("M8[D]") == g).all()
            self.var, self.ok, self.tur = z["var"].astype("f4"), np.isfinite(z["ek_v"][..., 0]), [str(x) for x in z["tur"]]
        y = u.yilgun(g)
        self.yak = (np.abs((y[:, None] - y[None] + 183) % 365.25 - 183) <= 30).astype("f8")      # olağan pay: aynı mevsimin koşuları
        self.cift = np.array([i for i in range(1, len(g)) if g[i] - g[i - 1] == np.timedelta64(7, "D")])      # i, i−1
        self._x, self._o = {}, {}

    def olay(self, tur: str, a: int, b: int) -> np.ndarray:
        """[koşu, üye, K]: a..b döneminde soğuk günü var mı (K kutu) ya da düzenin gün payı (K tür); eksik koşu NaN."""
        if (tur, a, b) not in self._x:
            if tur == "soguk":
                x = self.C[:, :, a - 1:b]
                y = np.where((np.where(np.isfinite(x), x, 99) <= SOGUK).any(2), 1.0, np.where(np.isfinite(x).sum(2) >= b - a + 1 - s.EKSIK, 0.0, np.nan))
            elif tur == "ortalama":
                y = self.C[:, :, a - 1:b, 2].mean(2)[..., None]
            else:
                k = self.ok[:, :, a - 1:b]
                with np.errstate(invalid="ignore"):
                    y = (self.var[:, :, a - 1:b] * k[..., None]).sum(2) / k.sum(2)[..., None]
            y[~np.isfinite(y).all((1, 2))] = np.nan
            v = np.isfinite(y[:, 0, 0])
            m = np.full((len(y), y.shape[2]), np.nan)
            m[v] = self.yak[np.ix_(v, v)] @ y[v].mean(1) / self.yak[np.ix_(v, v)].sum(1)[:, None]
            self._x[tur, a, b] = y, m
        return self._x[tur, a, b]

    def _olc(self, tur: str, a: int, L: int) -> dict:
        """Tek başlangıç günü: "kov" ve "top" [K] (soguk: gizli bağıntı ve 1), "hata", "c7" [K] 7 gün arayla ortak işaretlerin çarpımı."""
        from .erken7k import cift_bul
        x, m = self.olay(tur, a, a + L - 1)
        v, n = np.isfinite(m[:, 0]), x.shape[1]
        i = self.cift if a + L + 6 <= 35 else np.zeros(0, int)
        if len(i):
            x7, m7 = self.olay(tur, a + 7, a + L + 6)
            i = i[v[i] & np.isfinite(m7[i - 1, 0])]
        if tur == "soguk":
            k, q = x[v].sum(1), m[v].ravel()
            kov = cift_bul(float((k * (k - 1)).sum() / (n * (n - 1) * k.size)), q, q, np.ones(q.size))
            c7 = cift_bul(float((x[i].mean(1) * x7[i - 1].mean(1)).mean()), m[i].ravel(), m7[i - 1].ravel(), np.ones(m[i].size)) if len(i) else np.nan
            return {"kov": np.array([kov]), "top": np.ones(1), "hata": np.zeros(1), "c7": np.array([c7])}
        d = x[v] - m[v][:, None]
        k = (d.sum(1) ** 2 - (d ** 2).sum(1)) / (n * (n - 1))
        c7 = ((x[i].mean(1) - m[i]) * (x7[i - 1].mean(1) - m7[i - 1])).mean(0) if len(i) else np.full(x.shape[2], np.nan)
        return {"kov": k.mean(0), "top": (d ** 2).mean((0, 1)), "hata": k.std(0) * np.sqrt(2 / len(k)), "c7": c7}      # √2: art arda haftalar bağımsız değildir

    def olcum(self, tur: str, a: float, L: int) -> dict:
        """→ {"ic" [K], "r7", "sd" [K] (%)}; komşu üç başlangıç gününün ortalaması."""
        a = int(np.clip(round(a), 8, 36 - L))
        if (tur, a, L) not in self._o:
            son = 29 - L                                                  # r7'nin ölçülebildiği son başlangıç
            Q = lambda A: [self._ham(tur, q, L) for q in A if 8 <= q <= 36 - L]
            T = {k: np.mean([q[k] for q in Q((a - 1, a, a + 1))], 0) for k in ("kov", "top", "hata")}
            m = min(a, son)
            A7 = [q for q in range(m - 2, m + 3) if 8 <= q <= son]
            r7 = float(sum(self._ham(tur, q, L)["c7"].sum() for q in A7) / sum(np.sqrt(np.maximum(self._ham(tur, q, L)["kov"] * self._ham(tur, q + 7, L)["kov"], 1e-12)).sum() for q in A7))
            ic, r7 = np.clip((T["kov"] + T["hata"]) / T["top"], .005, .98), float(np.clip(r7, 0, 1))
            if a > son:
                if tur == "soguk":
                    from .ufuk7j import kosu_bagi
                    K = kosu_bagi((a, a + L - 1), (0, 7))
                    ic, r7 = np.maximum(ic, K["s"][0] / (1 + K["s"][0])), max(r7, float(K["ro"][0, 1]))
                else:
                    r7 = max(r7, .7)
            self._o[tur, a, L] = {"ic": ic, "r7": r7, "sd": 100 * np.sqrt(T["top"])}
        return self._o[tur, a, L]

    def _ham(self, tur: str, a: int, L: int) -> dict:
        if (tur, a, L, "ham") not in self._o:
            self._o[tur, a, L, "ham"] = self._olc(tur, a, L)
        return self._o[tur, a, L, "ham"]

    def bagi(self, tur: str, a: int, b: int, g: np.ndarray, us: float) -> tuple[np.ndarray, np.ndarray]:
        """g [koşu] gecikme (gün, D'ye göre) → (ic [koşu, K], R [koşu, koşu]). Her koşunun bağıntısı kendi vadesindendir; r7 en yeni koşununkidir."""
        g, L = np.asarray(g, "f8"), b - a + 1
        r7 = self.olcum(tur, a + g.min(), L)["r7"]
        return np.stack([self.olcum(tur, a + q, L)["ic"] for q in g]), np.clip(1 - (1 - r7) * (np.abs(g[:, None] - g[None]) / 7) ** us, 0, 1)

    def etkin(self, tur: str, a: int, b: int, K: dict) -> np.ndarray:
        """[K] bağımsız üye karşılığı; K: `kosulara`."""
        ic, R = self.bagi(tur, a, b, K["g"], US_PAY)
        return 1 / _degisinti(K["P"], K["n"], ic, R)

    def soguk(self, sg: np.ndarray, v: np.ndarray, t: np.ndarray, g: np.ndarray, a: int, b: int, normal: float) -> dict:
        """sg [üye] bool, v [üye] ağırlık, t [üye] koşu, g [üye] gecikme, normal %. → {"belirgin": −1|0|1, "etkin", "p": bu kadar uçta bir payın sıradan koşulardaki sıklığı (tek yan)}"""
        K = kosulara(v, t, g)
        ic, R = self.bagi("soguk", a, b, K["g"], US_PAY)
        S = _cekilis(normal / 100, ic[:, 0], R, K["n"], K["P"] / K["n"])
        P = float((v * sg).sum() / v.sum())
        ust, alt = ((k.sum() + 1) / (len(S) + 1) for k in (S >= P - 1e-9, S <= P + 1e-9))
        return {"belirgin": 1 if ust <= .05 else -1 if alt <= .05 else 0, "etkin": round(float(S.mean() * (1 - S.mean()) / max(S.var(), 1e-9))), "p": round(float(min(ust, alt)), 3)}

    def gun(self, p: np.ndarray, n: np.ndarray, v: np.ndarray, t: np.ndarray, g: np.ndarray, a: int, b: int, i: list[int]) -> dict:
        """Düzenlerin (i: `tur` sıraları) üye günü payları p, olağanları n (%) → {"z", "etkin", "sd"} [len(i)]"""
        N, sd = self.etkin("gun", a, b, kosulara(v, t, g))[i], self.olcum("gun", a + g[v > 0].min(), b - a + 1)["sd"][i]
        return {"z": (np.asarray(p) - n) / np.maximum(sd / np.sqrt(N), 1e-6), "etkin": N, "sd": sd}

    # iki analiz günü: ortak koşunun üyeleri iki havuzda da aynıdır, ayrı koşular birbirine benzer
    def fark_z(self, e: float, y: float, Y: dict, E: dict, a: int, b: int) -> float:
        """Soğuk payının (%) eskiden yeniye değişiminin, sıradan günlerdeki değişime göre z'si. Y, E: `kosulara`; ikisinin gecikmesi de YENİ güne göre, a..b yeni günün vadesi."""
        if e == y:
            return 0.0
        from scipy.stats import norm
        g, n, W_ = _fark_agirlik(Y, E)
        ic, R = self.bagi("soguk", a, b, g, US_FARK)
        S = _cekilis(np.clip((e + y) / 200, .02, .98), ic[:, 0], R, n, W_)
        return float(np.sign(y - e) * norm.isf(min((np.sum(np.abs(S) >= abs(y - e) / 100 - 1e-9) + 1) / (len(S) + 1), 1) / 2))

    def fark_sd(self, tur: str, Y: dict, E: dict, a: int, b: int) -> np.ndarray:
        """[K] bir üyenin sapması 1 iken iki havuzun payları arasındaki sıradan farkın sapması."""
        g, n, W_ = _fark_agirlik(Y, E)
        ic, R = self.bagi(tur, a, b, g, US_FARK)
        return np.sqrt(np.maximum(_degisinti(W_ * n, n, ic, R), 1e-9))


def kosulara(v: np.ndarray, t: np.ndarray, g: np.ndarray) -> dict:
    """[üye] ağırlık, koşu, gecikme → koşu başına {"t", "g", "n" üye, "P" ağırlık payı}."""
    T = [k for k in dict.fromkeys(np.asarray(t).tolist()) if (v[t == k] > 0).any()]
    m = [(t == k) & (v > 0) for k in T]
    return {"t": T, "g": np.array([float(g[q][0]) for q in m]), "n": np.array([int(q.sum()) for q in m]), "P": np.array([float(v[q].sum()) for q in m]) / float(v.sum())}


def _degisinti(P: np.ndarray, n: np.ndarray, ic: np.ndarray, R: np.ndarray) -> np.ndarray:
    """[K]: bir üyenin değişintisi 1 iken ΣP·(koşu payı)nın değişintisi."""
    q = P[:, None] * np.sqrt(ic)
    return ((P ** 2 / n)[:, None] * (1 - ic)).sum(0) + np.einsum("ik,ij,jk->k", q, R, q)


def _cekilis(p0: float, ic: np.ndarray, R: np.ndarray, n: np.ndarray, w: np.ndarray, tekrar: int = 20000) -> np.ndarray:
    """Sıradan günlerde Σ w·(koşunun olayı gösteren üye sayısı) [tekrar]; koşuların ortak işareti gizli normal değişkendir. Tohum sabittir."""
    from scipy.stats import norm
    q, v = np.linalg.eigh(R)
    r = np.random.default_rng(7)
    z = r.standard_normal((tekrar, len(n))) @ (v * np.sqrt(np.maximum(q, 0))).T
    return (r.binomial(n, norm.cdf((norm.ppf(np.clip(p0, .002, .998)) - np.sqrt(ic) * z) / np.sqrt(1 - ic))) * w).sum(1)


def _fark_agirlik(Y: dict, E: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """→ (gecikme, üye, bir üyenin yeni eksi eski ağırlığı) [koşuların birleşimi]"""
    T = {}
    for K, i in ((Y, 1), (E, -1)):
        for t, g, n, P in zip(K["t"], K["g"], K["n"], K["P"]):
            o = T.get(t, (g, n, 0.0))
            T[t] = o[0], max(o[1], n), o[2] + i * P / n
    return tuple(np.array(x) for x in zip(*T.values()))


# --- 850 hPa rüzgârı ---------------------------------------------------------------------------------------

def z850(msl: np.ndarray, t850: np.ndarray) -> np.ndarray:
    """Yer basıncı (hPa) ve 850 hPa sıcaklığından (°C) 850 hPa yüksekliği (m), 6,5 °C/km sabit düşüşle. Rüzgâr düşüş hızına duyarsızdır (0–6,5 °C/km arasında bağıntı değişmez)."""
    return (t850 + 273.15) / GAMMA * ((msl / 850.0) ** (RD * GAMMA / G0) - 1)


def jeostrofik(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """[..., enlem, boylam] yükseklik (m) → jeostrofik u, v (m/s)."""
    fc, dy = 2 * OM * np.sin(np.radians(LA))[:, None], 2.5 * KM * 1000
    zy, zx = -np.gradient(z, dy, axis=-2), np.gradient(z, dy, axis=-1) / W[:, None]
    return -G0 / fc * zy, G0 / fc * zx


def ruzgar850(msl: np.ndarray, t850: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return jeostrofik(z850(msl, t850))


OLC_BOLGE = {"Balkanlar": ((40, 47.5), (17.5, 27.5)), "Türkiye": s.KUTU["turkiye"], "Karadeniz": KARADENIZ, "İtalya": f.KAPI["italya"], "Kafkasya": f.KAPI["kafkasya"], "Orta Avrupa": ((45, 55), (0, 25)), "Doğu Avrupa": ((47.5, 60), (25, 50)),
             "Doğu Akdeniz": ((32.5, 37.5), (20, 35))}


def ruzgar_olc(msl, t850, ug, vg, oro: np.ndarray) -> dict[str, dict]:
    """Türetilmiş rüzgârın gerçeğe karşı sınaması, arazi (> 1000 m) düğümleri dışarıda. "nokta": düğüm düğüm, "kutu": kutu ortalaması. Bağıntı, yanlılık (türetilmiş − gerçek), yayılım oranı; taşınım °C/gün."""
    U, V = ruzgar850(msl, t850)
    X = {"u": (U, ug), "v": (V, vg), "tasinim": (f.tasinim(t850, U, V), f.tasinim(t850, ug, vg))}
    out = {}
    for ad, k in OLC_BOLGE.items():
        j, i = s.kesik(k)
        m, y = oro[j, i] < 1000, {}
        for a, (x, g) in X.items():
            p, q = x[..., j, i][..., m].ravel(), g[..., j, i][..., m].ravel()
            v = np.isfinite(p) & np.isfinite(q)
            pk, qk = kutu(x, k, oro < 1000).ravel(), kutu(g, k, oro < 1000).ravel()
            n = np.isfinite(pk) & np.isfinite(qk)
            y[a] = {"r_nokta": round(float(np.corrcoef(p[v], q[v])[0, 1]), 3), "r_kutu": round(float(np.corrcoef(pk[n], qk[n])[0, 1]), 3), "yanlilik": round(float((pk - qk)[n].mean()), 2),
                    "yayilim_orani": round(float(pk[n].std() / qk[n].std()), 2), "rms": round(float(np.sqrt(((pk - qk)[n] ** 2).mean())), 2)}
        out[ad] = y | {"dugum": int(m.sum()), "yeter": bool(min(y["u"]["r_kutu"], y["v"]["r_kutu"]) >= .80 and y["tasinim"]["r_kutu"] >= .70)}
    return out


# --- basınç merkezleri ---------------------------------------------------------------------------------------

def merkez_maske(p: np.ndarray, isaret: int, belirgin_: float = BELIRGIN) -> np.ndarray:
    """p [..., 25, 89] → bool: kapalı yerel uçlar (isaret 1 yüksek, −1 alçak). Kenardaki iki düğüm sayılmaz."""
    q = isaret * p
    c = q[..., 2:-2, 2:-2]
    kay = lambda a, b: q[..., 2 + a:q.shape[-2] - 2 + a, 2 + b:q.shape[-1] - 2 + b]
    ic = np.maximum.reduce([kay(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b])
    H = [kay(a, b) for a in range(-2, 3) for b in range(-2, 3) if max(abs(a), abs(b)) == 2]
    out = np.zeros(p.shape, bool)
    with np.errstate(invalid="ignore"):
        out[..., 2:-2, 2:-2] = (c >= ic) & (c - sum(H) / len(H) >= belirgin_) & (c > np.maximum.reduce([kay(-1, 0), kay(0, -1)]))      # eşit iki komşudan biri sayılır
    return out


def _uz() -> np.ndarray:
    """[2225, 2225] düğümler arası uzaklık, km."""
    if not hasattr(_uz, "D"):
        la, lo = (q.ravel() for q in np.meshgrid(LA, LO, indexing="ij"))
        a, o = np.radians(la), np.radians(lo)
        X = np.stack([np.cos(a) * np.cos(o), np.cos(a) * np.sin(o), np.sin(a)])
        _uz.D = (6371.0 * np.arccos(np.clip(X.T @ X, -1, 1))).astype("f4")
    return _uz.D


def merkezler(p: np.ndarray, oro: np.ndarray, kutu_=((35.0, 77.5), (-70.0, 70.0)), en_cok: int = 3, belirgin_: float = BELIRGIN, ara: float = MERKEZ_KM) -> list[dict]:
    """Bileşik yer basıncı [25, 89] (hPa) → [{"tur": "Y"|"A", "la", "lo", "hpa", "belirgin", "yuksek_yer"}], tür başına en çok `en_cok`, belirginliğe göre; aynı türün `ara` km içindeki ikinci ucu yazılmaz. 1000 m'den yüksek yerdeki alçak yazılmaz,
    yüksek işaretlenir ve sona kalır; bitişiğinde 1500 m'yi geçen düğüm olan yüksek de öyledir (indirgenmiş basıncın dağ yanında ürettiği uç). 75° doğunun ötesinde arazi kaydı yoktur ve indirgenmiş basınç yanıltır: oradan yalnız Sibirya yükseğinin (42,5–65° K, 75–120° D) en yüksek kapalı ucu alınır ("sibirya": True, sayıya girmez)."""
    ic = np.zeros(p.shape, bool)
    ic[s.kesik(kutu_)] = True
    out = []
    for tur, isr in (("Y", 1), ("A", -1)):
        L = []
        for j, i in zip(*np.nonzero(merkez_maske(p, isr, belirgin_) & ic)):
            h = np.delete(p[j - 2:j + 3, i - 2:i + 3].ravel(), [6, 7, 8, 11, 12, 13, 16, 17, 18]).mean()
            yuk = bool(oro[j, i] >= 1000 or tur == "Y" and oro[j - 1:j + 2, i - 1:i + 2].max() >= 1500)
            if not (yuk and tur == "A"):
                L.append({"tur": tur, "la": float(LA[j]), "lo": float(LO[i]), "ad": yer(LA[j], LO[i]), "hpa": round(float(p[j, i]), 1), "belirgin": round(float(isr * (p[j, i] - h)), 1), "yuksek_yer": yuk})
        T = []
        for x in sorted(L, key=lambda x: (x["yuksek_yer"], -x["belirgin"])):
            if all(hs.km(x["la"], x["lo"], q["la"], q["lo"]) > ara for q in T):
                T.append(x)
        out += T[:en_cok]
    j, i = s.kesik(((42.5, 65.0), (77.5, 120.0)))
    q = np.where(merkez_maske(p, 1)[j, i], p[j, i], -1e9)
    if q.max() > 0:
        a, b = np.unravel_index(q.argmax(), q.shape)
        la, lo = float(LA[j[a, 0]]), float(LO[i[0, b]])
        out.append({"tur": "Y", "la": la, "lo": lo, "ad": yer(la, lo), "hpa": round(float(q.max()), 1), "belirgin": None, "yuksek_yer": False, "sibirya": True})
    return out


def merkez_payi(P: np.ndarray, w: np.ndarray, m: dict, km: float = MERKEZ_KM) -> float:
    """Üyelerin dönem ortalamalarında (P [üye, 25, 89]) aynı türden merkezi `km` içinde olanların ağırlık payı, %."""
    v = (w > 0) & np.isfinite(P[:, 10, 40])
    n = int(round((80 - m["la"]) / 2.5)) * len(LO) + int(round((m["lo"] + 90) / 2.5))
    y = (_uz()[n] <= km).reshape(P.shape[1:])
    return round(payla((merkez_maske(P[v], 1 if m["tur"] == "Y" else -1) & y).any((1, 2)), w[v]))


def merkez_eslestir(simdi: list[dict], once: list[dict], km: float = 1800.0) -> list[dict]:
    """Her merkeze önceki dönemin en yakın aynı tür merkezi (bir kez kullanılır); yoksa "onceki": None."""
    Q = sorted((float(hs.km(a["la"], a["lo"], b["la"], b["lo"])), i, k) for i, a in enumerate(simdi) for k, b in enumerate(once) if a["tur"] == b["tur"] and a.get("sibirya") == b.get("sibirya"))
    E, dolu = {}, set()
    for d, i, k in Q:
        if d <= km and i not in E and k not in dolu:
            E[i] = k
            dolu.add(k)
    out = []
    for i, a in enumerate(simdi):
        b = once[E[i]] if i in E else None
        x = {"onceki": None} if b is None else {"onceki": {q: b[q] for q in ("la", "lo", "hpa")}, "degisim_hpa": round(a["hpa"] - b["hpa"], 1), "kayma_km": round(float(hs.km(a["la"], a["lo"], b["la"], b["lo"]))), "kayma_yon": yon(b, a)}
        out.append(a | x)
    return out


def yon(a: dict, b: dict) -> str | None:
    """a'dan b'ye gidişin sekiz yönden biri; yer değişmediyse None."""
    dy, dx = b["la"] - a["la"], (b["lo"] - a["lo"]) * np.cos(np.radians((a["la"] + b["la"]) / 2))
    return None if not dx and not dy else r.YON[int(round(np.degrees(np.arctan2(dx, dy)) / 45)) % 8]


# --- eksenler ------------------------------------------------------------------------------------------------

def eksenler(z: np.ndarray, en_cok: int = 3) -> list[dict]:
    """Bileşik 500 hPa (m, mutlak) → [{"tur": "sırt"|"oluk", "iz": [[enlem, boylam]], "guc": m, "lo": orta boylam, "egim"}], güçlüden zayıfa. Uçta (sektör kenarına 25°'den yakın) aranmaz."""
    h, J = f._yuksek_gecir(z), np.flatnonzero((LA >= 35) & (LA <= 70))
    out = []
    for tur, isr in (("sırt", 1), ("oluk", -1)):
        q = np.where(np.isfinite(h), isr * h, -1e9)
        U = {j: [i for i in range(11, len(LO) - 11) if q[j, i] >= EKSEN_M and q[j, i] >= q[j, i - 1] and q[j, i] > q[j, i + 1]] for j in J}
        zincir, acik = [], []
        for j in J:                                                       # kuzeyden güneye, komşu enlemde en çok 7,5°
            kalan, yeni = set(U[j]), []
            for c in sorted(acik, key=lambda c: -q[c[-1]]):
                e = min(kalan, key=lambda i: abs(i - c[-1][1]), default=None)
                if e is not None and abs(e - c[-1][1]) <= 3:
                    c.append((j, e))
                    kalan.discard(e)
                    yeni.append(c)
                else:
                    zincir.append(c)
            acik = yeni + [[(j, i)] for i in kalan]
        zincir += acik
        L = []
        for c in zincir:
            if len(c) >= EKSEN_EN:
                la, lo = np.array([LA[j] for j, _ in c]), np.array([LO[i] for _, i in c])
                L.append({"tur": tur, "iz": [[float(a), float(b)] for a, b in zip(la, lo)], "guc": round(float(np.mean([q[k] for k in c]))), "lo": round(float(lo.mean()), 1), "la": round(float(la.mean()), 1),
                          "egim": round(float(np.polyfit(la, lo, 1)[0]), 1)})
        out += sorted(L, key=lambda x: -x["guc"] * len(x["iz"]))[:en_cok]
    return out


def eksen_eslestir(simdi: list[dict], once: list[dict], en_cok: float = 25.0) -> list[dict]:
    """Önceki dönemin aynı tür ekseniyle ortak enlemlerdeki boylam farkı: "kayma" derece (artı doğuya), "guc_degisim" m. Ortak enlemi 3'ten az ya da farkı `en_cok`tan büyükse eşleşme yok."""
    out, dolu = [], set()
    for a in simdi:
        en = None
        for k, b in enumerate(once):
            o, y = {q[0]: q[1] for q in b["iz"]}, {q[0]: q[1] for q in a["iz"]}
            L = [y[e] - o[e] for e in y if e in o]
            if k not in dolu and b["tur"] == a["tur"] and len(L) >= 3 and abs(np.mean(L)) <= en_cok and (en is None or abs(np.mean(L)) < abs(en[1])):
                en = k, float(np.mean(L))
        if en:
            dolu.add(en[0])
        out.append(a | ({"onceki": once[en[0]]["iz"], "kayma": round(en[1], 1), "guc_degisim": a["guc"] - once[en[0]]["guc"]} if en else {"onceki": None}))
    return out


# --- soğuk rezerv ---------------------------------------------------------------------------------------------

def rezerv(S: np.ndarray, T: np.ndarray, P: np.ndarray, w: np.ndarray) -> dict:
    """Bileşik sapma S ve sıcaklık T [25, 89], üyelerin dönem sapmaları P [üye, 25, 89] → en soğuk sapmanın yeri (`hs.REZERV` kutusu, 7,5° düzgün), oradaki sapma, sıcaklık, −4,3 °C'nin altındaki üye payı;
    ve soğuk havanın güney sınırı: 20–45° D'da −5 °C eşsıcaklığının en güney enlemi (boylam ortalaması)."""
    q = r.duz(S, 1, 1)
    j, i = s.kesik(hs.REZERV)
    k = np.unravel_index(np.nanargmin(q[j, i]), q[j, i].shape)
    a, b = int(j[k[0], 0]), int(i[0, k[1]])
    v = (w > 0) & np.isfinite(P[:, 10, 40])
    return {"la": float(LA[a]), "lo": float(LO[b]), "ad": yer(LA[a], LO[b]), "sapma": round(float(q[a, b]), 1), "sicaklik": round(float(T[a, b]), 1), "pay": round(payla(P[v][:, a, b] <= SOGUK, w[v])),
            "istanbul_km": round(float(hs.km(LA[a], LO[b], *f.IST))), "eksi5_enlem": round(esicaklik(T), 1)}


def esicaklik(T: np.ndarray, t0: float = -5.0, lo=(20.0, 45.0)) -> float:
    """t0 eşsıcaklığının güney sınırı: boylam başına kuzeyden güneye son t0 geçişi, doğrusal; boylam ortalaması."""
    out = []
    for i in np.flatnonzero((LO >= lo[0]) & (LO <= lo[1])):
        x = T[:, i]
        k = np.flatnonzero(x <= t0)
        if len(k) and k[-1] < len(LA) - 1:
            q = k[-1]
            out.append(LA[q] - 2.5 * (t0 - x[q]) / (x[q + 1] - x[q]))
        else:
            out.append(np.nan)
    return float(np.mean(out)) if np.isfinite(out).all() else np.nan


# --- güzergâh ------------------------------------------------------------------------------------------------

def guzergah_seri(S: np.ndarray) -> np.ndarray:
    """850 hPa sapması [üye, gün, 25, 89] → [üye, gün, 4] kutu ortalamaları, `GUZERGAH` sırasında."""
    return np.stack([kutu(S, k) for k in GUZERGAH.values()], -1)


def kapi_seri(S: np.ndarray) -> np.ndarray:
    return np.stack([kutu(S, k) for k in f.KAPI.values()], -1)


def girisler(c: np.ndarray, a: int, b: int, esik: float = SOGUK) -> list[int]:
    """Tek üye, tek bölge [35] → a..b içinde soğuğun girdiği günler: o gün eşiğin altında, önceki gün üstünde (önceki gün bilinmiyorsa giriş sayılmaz)."""
    return [d for d in range(max(a, 2), b + 1) if c[d - 1] <= esik and c[d - 2] > esik]


def guzergah(C: np.ndarray, w: np.ndarray, a: int, b: int, N: dict | None = None, sina=None) -> dict:
    """C [üye, 35, 4] → {bölge: {"pay" dönemde en az bir soğuk günü olan üyeler %, "gun_pay" soğuk üye günü %, "normal", "gun_normal", "belirgin": −1|0|1 ve "etkin" (yalnız `sina` verilirse: sina(soğuk [üye], ağırlık [üye], normal %) → `Oynaklik.soguk`), "ortalama": °C, "giris": giriş/üye, "cok_giris": birden çok girişi olan üye %, "ilk_gun": ilk girişin ortanca günü}}."""
    out = {}
    for k, ad in enumerate(GUZERGAH):
        x = C[:, a - 1:b, k]
        v = (np.isfinite(x).sum(1) >= b - a + 1 - s.EKSIK) & (w > 0)
        q = w * v
        sog = np.where(np.isfinite(x), x, 99) <= SOGUK
        G = [girisler(C[m, :, k], a, b) if v[m] else [] for m in range(len(C))]
        ilk = [g[0] for g in G if g]
        y = {"pay": round(payla(sog.any(1), q)), "gun_pay": round(float(100 * (q @ sog.sum(1)) / (q @ np.isfinite(x).sum(1))), 1), "ortalama": round(float(q @ np.nan_to_num(np.nanmean(np.where(v[:, None], x, 0), 1)) / q.sum()), 1),
             "giris": round(float(q @ np.array([len(g) for g in G]) / q.sum()), 2), "cok_giris": round(payla(np.array([len(g) > 1 for g in G]), q)), "ilk_gun": int(np.median(ilk)) if len(ilk) >= 3 else None, "uye": int((sog.any(1) & v).sum())}
        if N:
            y |= {"normal": round(N[ad]["pay"]), "gun_normal": round(N[ad]["gun_pay"], 1)} | (sina(sog.any(1), q, N[ad]["pay"]) if sina else {})
        out[ad] = y
    return out


def gelis_kapisi(K: np.ndarray, T_: np.ndarray, w: np.ndarray, a: int, b: int) -> dict[str, float]:
    """K [üye, 35, 4] `fizik7g.KAPI` kutularının, T_ [üye, 35] Türkiye'nin sapması. Türkiye'ye girişlerden önceki iki günde en soğuk olan komşu kapı (`fizik7g.KAPI`): {kapı: girişlerin ağırlık payı %}; hiçbiri −4,3 °C'nin altında değilse "belirsiz"."""
    T, top, n = dict.fromkeys([*f.KAPI, "belirsiz"], 0.0), 0.0, 0
    for m in np.flatnonzero(w > 0):
        for d in girisler(T_[m], a, b):
            if d < 3:
                continue
            x = dict(zip(f.KAPI, (float(q) for q in K[m, d - 3:d - 1].mean(0))))
            if not all(np.isfinite(q) for q in x.values()):
                continue
            e = min(x, key=x.get)
            T[e if x[e] <= SOGUK else "belirsiz"] += w[m]
            top += w[m]
            n += 1
    return {k: round(100 * v / top) for k, v in T.items()} | {"giris": n} if top else {"giris": 0}


# --- iki üye grubu -----------------------------------------------------------------------------------------------

def merkezle(X: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Her tabakanın (koşunun) kendi ortalaması çıkarılır."""
    out = np.empty(X.shape, "f4")
    for k in np.unique(t):
        out[t == k] = X[t == k] - X[t == k].mean(0)
    return out


def etiketler(g: np.ndarray, t: np.ndarray, n: int, rs: np.random.Generator) -> np.ndarray:
    """[n, üye]: etiketler yalnız kendi koşusunun içinde karıştırılır; her koşudaki ulaşan sayısı değişmez."""
    out = np.empty((n, len(g)), "f4")
    for k in np.unique(t):
        i = np.flatnonzero(t == k)
        out[:, i] = g[i][rs.random((n, len(i))).argsort(1)]
    return out


def tabakali(X: np.ndarray, G: np.ndarray, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """X [üye, nokta], G [etiketleme, üye] 0/1, t koşu → (fark [etiketleme, nokta]: ulaşan − öbürü, koşu içinde; t değeri; serbestlik). Koşu sabit etkili bağlanımın tam çözümüdür; tek grubu olan koşu farka katkı vermez."""
    Y, H = merkezle(X, t), merkezle(G.T, t).T
    h = (H ** 2).sum(1, keepdims=True)
    d = (H @ Y) / h
    sd = len(t) - len(np.unique(t)) - 1
    kal = np.maximum((Y ** 2).sum(0) - h * d ** 2, 1e-12)
    return d, d * np.sqrt(h * sd / kal), sd


def alan_sinamasi(X: np.ndarray, g: np.ndarray, t: np.ndarray, n: int = KARIS, tohum: int = 7) -> dict:
    """X [üye, alan, 25, 89], g bool → {"fark", "t", "p" [alan, 25, 89], "gecti" (bütün alan ve noktalarda birlikte Benjamini–Hochberg), "p_alan": alan ölçüsünün karıştırma payı, "p_alanlar": alan başına}. Ölçü `BOL` kuşağındadır."""
    from scipy.stats import t as T
    a = np.sqrt(W[BOL] / W[BOL].sum() / len(LO))[:, None]
    x = X[:, :, BOL]
    A, sek = X.shape[1], x.shape[2:]
    E = np.concatenate([g[None].astype("f4"), etiketler(g.astype("f4"), t, n, np.random.default_rng(tohum))])
    O = []
    for k in range(A):
        d, tt, sd = tabakali(x[:, k].reshape(len(x), -1), E, t)
        O.append(((tt.reshape(-1, *sek) * a) ** 2).sum((1, 2)))
        if k == 0:
            D, TT = np.full((A, *X.shape[2:]), np.nan, "f4"), np.full((A, *X.shape[2:]), np.nan, "f4")
        D[k][BOL], TT[k][BOL] = d[0].reshape(sek), tt[0].reshape(sek)
    D[:, ~BOL] = tabakali(X[:, :, ~BOL].reshape(len(X), -1), E[:1], t)[0].reshape(A, -1, len(LO))
    O = np.stack(O)
    pay = lambda q: float((q[1:] >= q[0]).sum() + 1) / (len(q[1:]) + 1)
    p = 2 * T.sf(np.abs(TT), sd)
    return {"fark": D, "t": TT, "p": p, "gecti": r.bh(p, FDR), "p_alan": pay(O.sum(0)), "p_alanlar": [pay(q) for q in O]}


def guclu_yerler(R: dict, adlar=ALAN, n: int = 3, ara: float = 2000.0, haric=None, yalniz: bool = True, haric_t850=None) -> list[dict]:
    """Farkın en güçlü yerleri: |t| en büyük, birbirinden `ara` km uzak (alan ayırmadan); `yalniz` ise yalnız yanlış bulgu denetimini geçenler; `haric` kutusunun içi (`haric_t850`: yalnız 850 hPa sıcaklığında) ve `adsiz` düğümler sayılmaz. `EN_AZ_FARK`tan küçük fark
    (yayılımı çok küçük güney ve yüksek arazi düğümlerinde olur) anlamlı bile olsa yazılmaz."""
    t = np.where((R["gecti"] if yalniz else np.isfinite(R["t"])) & (np.abs(np.nan_to_num(R["fark"])) >= np.array([EN_AZ_FARK[a] for a in adlar])[:, None, None]), np.abs(np.nan_to_num(R["t"])), 0).copy()
    t[:, adsiz()] = 0
    if haric:
        t[(slice(None), *s.kesik(haric))] = 0
    if haric_t850 and "t850" in adlar:
        t[(list(adlar).index("t850"), *s.kesik(haric_t850))] = 0
    out = []
    for _ in range(n):
        k = np.unravel_index(t.argmax(), t.shape)
        if t[k] <= 0:
            break
        la, lo = float(LA[k[1]]), float(LO[k[2]])
        out.append({"alan": adlar[k[0]], "la": la, "lo": lo, "ad": yer(la, lo), "fark": round(float(R["fark"][k]), 1), "t": round(float(R["t"][k]), 1), "gecti": bool(R["gecti"][k])})
        t[:, (_uz()[k[1] * len(LO) + k[2]] <= ara).reshape(len(LA), len(LO))] = 0
    return out


def gruplar(C: np.ndarray, w: np.ndarray, a: int, b: int) -> dict[str, np.ndarray]:
    """{"var" [üye]: dönemi kapsayan üye, "esik": Türkiye'de en az bir soğuk gün, "ceyrek": dönem ortalaması KENDİ koşusundan bağımsız, havuzun en soğuk %25'i, "ort"}."""
    x = C[:, a - 1:b, 2]
    v = (np.isfinite(x).sum(1) >= b - a + 1 - s.EKSIK) & (w > 0)
    o = np.where(v, np.nanmean(np.where(v[:, None], x, 0), 1), np.nan)
    return {"var": v, "ort": o, "esik": v & (np.where(np.isfinite(x), x, 99) <= SOGUK).any(1), "ceyrek": v & (np.where(v, o, 99) <= np.quantile(o[v], CEYREK))}


def ayrisma(X: dict[str, np.ndarray], g: np.ndarray, v: np.ndarray, t: np.ndarray, a: int, b: int, n: int = KARIS, bas: int | None = None) -> dict:
    """X {alan: [üye, 35, 25, 89]}, g ulaşan, v çözümlemeye giren üyeler, t koşu → {"d": ayrışmanın görülebilen ilk günü ya da None, "p": {gün: [birlikte, z500, t850, msl]}, "fark" [35, alan, 25, 89], "gecti", "t"}.
    Yürüyüş pencerenin orta gününden (`bas`) geriyedir; harita ve p, bilgi olsun diye bütün günlerde hesaplanır."""
    ad = [k for k in ALAN if k in X]
    bas = (a + b) // 2 if bas is None else bas
    F, GE, TT = (np.full((35, len(ad), len(LA), len(LO)), np.nan, "f4") for _ in range(3))
    P = {}
    for d in range(b, 0, -1):
        k = v & np.isfinite(X[ad[0]][:, d - 1, 10, 40])
        G = g[k].astype(int)
        if G.sum() < 5 or (1 - G).sum() < 5 or not any(0 < G[t[k] == q].sum() < (t[k] == q).sum() for q in np.unique(t[k])):
            continue
        R = alan_sinamasi(np.stack([X[q][k, d - 1] for q in ad], 1), g[k], t[k], n, tohum=d)
        F[d - 1], GE[d - 1], TT[d - 1], P[d] = R["fark"], R["gecti"], R["t"], [R["p_alan"], *R["p_alanlar"]]
    ilk = None
    for d in range(bas, 0, -1):
        if d not in P or P[d][0] > ALFA:
            break
        ilk = d
    return {"d": ilk, "bas": bas, "p": P, "fark": F, "gecti": np.nan_to_num(GE).astype(bool), "t": TT}


# --- duyarlılık ----------------------------------------------------------------------------------------------------

def _ozellik(X: np.ndarray) -> np.ndarray:
    """[üye, alan, 25, 89] → `BOL` kuşağında [üye, nokta] (alanlar art arda)."""
    return X[:, :, BOL].reshape(len(X), -1)


def _sec(R: np.ndarray, k: int, ara: float) -> np.ndarray:
    """R [deneme, alan·nokta] bağıntılar → [deneme, k] seçilen sütunlar: |r| en büyük, seçilenlere `ara` km'den yakın yerler (hangi alan olursa olsun) elenir."""
    n = int(BOL.sum()) * len(LO)
    ic = np.repeat(BOL, len(LO))
    yak = _uz()[ic][:, ic] <= ara
    Q, out = np.abs(R).reshape(len(R), -1, n).copy(), []
    for _ in range(k):
        i = Q.reshape(len(R), -1).argmax(1)
        out.append(i)
        Q[np.broadcast_to(yak[i % n][:, None], Q.shape)] = -1
    return np.stack(out, 1)


def capraz(F: np.ndarray, y: np.ndarray, kat: np.ndarray, t: np.ndarray, n: int = 500, k: int = 3, ara: float = 2000.0, tohum: int = 7) -> dict:
    """F [üye, nokta], y [üye] sonuç, `kat` dışarıda bırakılan öbek, t koşu. Noktalar yalnız öğrenme öbeklerinden seçilir, işaretleriyle ortalanır, dışarıdaki öbekte y ile (koşu içi) bağıntısı ölçülür.
    → {"r": dışarıdaki bağıntı, "p": aynı seçimin karıştırılmış sonuçta en az bu kadar vermesinin payı, "r_ogrenme"}"""
    Y0 = merkezle(y[:, None], t)[:, 0]
    rs = np.random.default_rng(tohum)
    Y = np.concatenate([Y0[None], etiketler(Y0, t, n, rs)]) if n else Y0[None]
    pay, p2, y2, ic = (np.zeros(len(Y)) for _ in range(4))
    for q in np.unique(kat):
        o, d = kat != q, kat == q
        A, B = merkezle(F[o], t[o]), merkezle(F[d], t[d])
        Yo, Yd = merkezle(Y[:, o].T, t[o]).T, merkezle(Y[:, d].T, t[d]).T
        sa = np.sqrt((A ** 2).sum(0)) + 1e-9
        R = (Yo @ (A / sa)) / np.sqrt((Yo ** 2).sum(1, keepdims=True))
        i = _sec(R, k, ara)
        ri = np.take_along_axis(R, i, 1)
        P = (np.sign(ri)[:, None] * (B / sa)[:, i].transpose(1, 0, 2)).sum(2)      # [deneme, üye]
        P /= np.sqrt((P ** 2).sum(1, keepdims=True)) + 1e-12
        Q = Yd / np.sqrt((Yd ** 2).sum(1, keepdims=True))
        pay, ic = pay + d.sum() * (P * Q).sum(1), ic + d.sum() * np.abs(ri).mean(1)
    R = pay / len(y)
    return {"r": round(float(R[0]), 3), "p": round(float((R[1:] >= R[0]).sum() + 1) / (n + 1), 3) if n else None, "r_ogrenme": round(float(ic[0] / len(y)), 3), "uye": len(y)}


def duyarlilik(X: dict[str, np.ndarray], y: np.ndarray, t: np.ndarray, gun=(1, 2, 3), n: int = 500, k: int = 3) -> dict:
    """1–3. gün alanlarının Türkiye sonucuyla ilişkisi: önce koşu dışarıda bırakılarak `capraz`; geçerse (p ≤ 0,05 ve r > 0) bütün havuzda en güçlü `k` yer, her biri en büyük |r|'nin karıştırma dağılımına göre sınanır.
    X {alan: [üye, 35, 25, 89]}, y [üye]. → {"capraz", "gecti", "ozellik": [{"alan", "gun", "la", "lo", "ad", "r", "p", "ortanca", "ust_sonuc", "alt_sonuc"}], "harita" [alan·gün sırası, 25, 89], "sira"}"""
    sira = [(a, d) for a in ALAN if a in X for d in gun if np.isfinite(X[a][:, d - 1, 10, 40]).all()]
    A = np.stack([X[a][:, d - 1] for a, d in sira], 1)
    F = _ozellik(A)
    c = capraz(F, y, t, t, n, k)
    M = merkezle(F, t)
    M /= np.sqrt((M ** 2).sum(0)) + 1e-9
    Y0 = merkezle(y[:, None], t)[:, 0]
    Y = np.concatenate([Y0[None], etiketler(Y0, t, n, np.random.default_rng(3))])
    R = (Y @ M) / np.sqrt((Y ** 2).sum(1, keepdims=True))
    H = np.full((len(sira), len(LA), len(LO)), np.nan, "f4")
    H[:, BOL] = R[0].reshape(len(sira), -1, len(LO))
    out = {"capraz": c, "gecti": bool(c["r"] > 0 and c["p"] <= ALFA), "harita": H, "sira": [f"{a}-{d}" for a, d in sira], "ozellik": []}
    if out["gecti"]:
        mx, m = np.abs(R[1:]).max(1), int(BOL.sum()) * len(LO)
        for i in _sec(R[:1], k, 2000.0)[0]:
            a, d = sira[i // m]
            la, lo, x = float(LA[BOL][i % m // len(LO)]), float(LO[i % len(LO)]), F[:, i]
            p = float((mx >= abs(R[0, i])).sum() + 1) / (n + 1)
            if p <= ALFA:
                a1, a2 = np.quantile(x, (1 / 3, 2 / 3))
                out["ozellik"].append({"alan": a, "gun": d, "la": la, "lo": lo, "ad": yer(la, lo), "r": round(float(R[0, i]), 2), "p": round(p, 3), "ortanca": round(float(np.median(x)), 1), "alt_sinir": round(float(a1), 1), "ust_sinir": round(float(a2), 1),
                                       "ust_sonuc": round(float(y[x >= a2].mean()), 1), "alt_sonuc": round(float(y[x <= a1].mean()), 1)})
    return out


def yakinlik(D: np.ndarray, M0: np.ndarray, G: np.ndarray) -> float:
    """Gerçek G, grup farkı D (ulaşan − öbürü), öbür grubun ortalaması M0 [25, 89] → fark deseni üstündeki yer: 0 öbür grubun, 1 ulaşanların ortalaması (`BOL` kuşağı, alan ağırlıklı izdüşüm)."""
    a = W[BOL][:, None]
    x, d = (G - M0)[BOL], D[BOL]
    v = np.isfinite(x) & np.isfinite(d)
    return float((a * x * d * v)[v].sum() / (a * d * d * v)[v].sum())


# --- elle çalışan kısım: dosya okur, yazar ---------------------------------------------------------------------------

G1 = np.timedelta64(1, "D")
PENCERE = {"g2": (11, 15), "h3": (16, 21), "h4": (22, 28), "h5": (29, 35)}     # s<gün>: `ufuk7i.PENCERE`


def _yol():
    from pathlib import Path
    return Path(__file__).resolve().parents[2] / ".cache"


def canli_dosya(gun: str, uz: str = "json"):
    """senaryo_GÜN.json | .npz: 7K'nın düzeltilmiş çıktısı varsa o (ikisi birden), yoksa 7J'ninki."""
    k = _yol() / "7k"
    return (k if all((k / f"senaryo_{gun}.{q}").exists() for q in ("json", "npz")) else _yol() / "7j") / f"senaryo_{gun}.{uz}"


def _yaz(ad: str, y, yer_: str = "7j") -> None:
    import json
    p = _yol() / yer_ / ad
    p.write_text(json.dumps(y, ensure_ascii=False, indent=1, allow_nan=False))
    print(p)


def dogrula() -> None:
    """ERA5 00 UTC (2000–2013, üç günde bir) ve canlı arşivdeki koşuların gerçek 850 hPa rüzgârı; GEFS'te vade haftası başına."""
    from araclar import canli7i as cn, sinama7g as s7g
    oro, O = r.yukle().oro, {}
    L = []
    for p in sorted((_yol() / "7g/era").glob("egitim_20*.npz")):
        if int(p.stem[-4:]) <= 2013:
            with np.load(p) as z:
                L.append([s7g.ac(z, a)[::3] for a in ("msl", "t850", "u850", "v850")])
    O["ERA5 2000–2013"] = ruzgar_olc(*(np.concatenate(q) for q in zip(*L)), oro) | {"gun": sum(len(q[0]) for q in L)}
    X = {}
    for p in sorted((_yol() / "7g/canli").glob("*_*.npz")):
        if p.stem.endswith(".msl"):
            continue
        with np.load(p) as z:
            H = {a: z[a] for a in ("t850", "u850", "v850", "msl") if a in z.files}
        if "msl" not in H:
            q = p.with_name(p.stem + ".msl.npz")
            if not q.exists():
                continue
            with np.load(q) as z:
                H["msl"] = z["msl"]
        ad, m = p.stem.split("_")[0].upper(), 5 if p.stem.startswith("gefs") else 3
        for i in range(1, H["t850"].shape[1], 7):
            if i + 7 <= H["t850"].shape[1]:
                X.setdefault(f"{ad} {i}–{i + 6}. gün", []).append([(H["msl"] / 100 if H["msl"][0, 1, 10, 40] > 2000 else H["msl"])[::m, i:i + 7], (H["t850"] - (273.15 if H["t850"][0, 1, 10, 40] > 150 else 0))[::m, i:i + 7], H["u850"][::m, i:i + 7], H["v850"][::m, i:i + 7]])
    for k, L in X.items():
        O[k] = ruzgar_olc(*(np.concatenate([q[j].reshape(-1, 25, 89) for q in L]) for j in range(4)), oro) | {"kosu": len(L)}
    _yaz("senaryo_ruzgar.json", O)
    for k, y in O.items():
        print(k, {b: (q["u"]["r_kutu"], q["v"]["r_kutu"], q["tasinim"]["r_kutu"], q["tasinim"]["yanlilik"], q["yeter"]) for b, q in y.items() if isinstance(q, dict)})


def sst_kutu(x: np.ndarray) -> np.ndarray:
    """[..., 27, 72] deniz sıcaklığı → Karadeniz hücrelerinin ortalaması, °C (5° ızgara; kıyı hücrelerinde komşu denizin payı vardır)."""
    return np.nanmean(np.stack([x[..., int((70 - a) / 5), int(b / 5)] for a, b in SST_HUCRE], -1), -1)


OLCU = ("adv_balkan", "adv_turkiye", "adv_karadeniz", "kd_u", "kd_v", "kd_t850")


def olculer(T: np.ndarray, U: np.ndarray, V: np.ndarray, oro: np.ndarray) -> np.ndarray:
    """T (°C), U, V 850 hPa [üye, gün, 25, 89] → [üye, gün, 6], `OLCU` sırasında: taşınım °C/gün (arazi dışı düğümler), Karadeniz'de rüzgâr m/s ve 850 hPa sıcaklığı."""
    A, m = f.tasinim(T, U, V), oro < 1000
    return np.stack([kutu(A, ((40, 47.5), (17.5, 27.5)), m), kutu(A, GUZERGAH["turkiye"], m), kutu(A, KARADENIZ), kutu(U, KARADENIZ), kutu(V, KARADENIZ), kutu(T, KARADENIZ)], -1)


def _ref_kosu(ad: str) -> dict:
    from araclar import arsiv7i_gefs as ar
    L, D = u.yukle(), np.datetime64(f"{ad[:4]}-{ad[4:6]}-{ad[6:]}")
    with np.load(ar.KOK / f"{ad}.npz", allow_pickle=False) as z:
        X = {a: ar.ac(z, a) for a in ("t850", "msl")}
    X = {a: x - L.V[f"kayma_{a}"][:35].reshape(35, 25, 89).astype("f4") for a, x in X.items()}
    E = d7.oku(_yol() / f"7i_ufuk/era/{int(u.kis(D))}.npz", ("gun", "sst"))
    i = int(np.searchsorted(np.asarray(E["gun"], "M8[D]"), D))
    S = X["t850"] - L.gosterim("t850", D + np.arange(1, 36))
    return {"C": guzergah_seri(S), "K": kapi_seri(S), "o": olculer(X["t850"], *ruzgar850(X["msl"], X["t850"]), r.yukle().oro), "sst": float(sst_kutu(E["sst"][max(i - 8, 0):max(i - 8, 0) + 7].mean(0)))}


def referans() -> None:
    """343 koşu × 11 üye × 35 gün (2., 4., 6. günler NaN)."""
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    L = sorted(p.stem for p in (_yol() / "7i_ufuk/gefsr").glob("*.npz"))
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        R = list(ex.map(_ref_kosu, L, chunksize=8))
    np.savez(_yol() / "7j/senaryo_ref.npz", kosu=np.array([f"{x[:4]}-{x[4:6]}-{x[6:]}" for x in L]), bolge=np.array(list(GUZERGAH)), olcu=np.array(OLCU), C=np.stack([q["C"] for q in R]).astype("f4"), K=np.stack([q["K"] for q in R]).astype("f4"), o=np.stack([q["o"] for q in R]).astype("f4"), sst=np.array([q["sst"] for q in R]))
    print(len(R), "koşu")


def isinma(D) -> np.ndarray:
    """[8]: `GUZERGAH` ve `fizik7g.KAPI` kutularında 850 hPa sıcaklığının kıştan kışa eğimi (°C/yıl), ERA5 1990–2023 kışları, D'nin takvim gününden 30 gün önce ile 65 gün sonra arası; yıllık gidiş iki dalgayla ayrılır."""
    p = _yol() / "7j/senaryo_isinma.npz"
    if not p.exists():
        E = [d7.oku(_yol() / f"7i_ufuk/era/{w}.npz", ("gun", "t850")) for w in range(1990, 2024)]
        C = [np.concatenate([q(u.b_kes(e["t850"])[None])[0] for q in (guzergah_seri, kapi_seri)], -1) for e in E]
        np.savez(p, gun=np.concatenate([np.asarray(e["gun"], "M8[D]") for e in E]), C=np.concatenate(C).astype("f4"))
    with np.load(p) as z:
        g, C = z["gun"], z["C"].astype("f8")
    t = (u.yilgun(g) - u.yilgun(np.array([D], "M8[D]"))[0] + 30) % 365.25
    m, x = t <= 95, 2 * np.pi * t / 365.25
    H = np.stack([np.ones_like(x), np.cos(x), np.sin(x), np.cos(2 * x), np.sin(2 * x), u.kis(g) - 2005.0], 1)
    return np.linalg.lstsq(H[m], C[m], rcond=None)[0][-1]


class Ref:
    """Modelin olağan payı: D'nin takvim gününe ±30 gün koşular, aynı vade, aynı tanım. Koşular 2000–2020'dendir ve o kışlar bugünden soğuktu: 850 hPa sapmaları, kutunun gözlenen ısınma eğimiyle D'nin kışına taşınır (`isinma`).
    Taşınmazsa eşik altındaki pay olduğundan yüksek çıkar ve bugünkü üyeler haksız yere "olağandan az" görünür."""

    def __init__(self, D):
        with np.load(_yol() / "7j/senaryo_ref.npz") as z:
            g = z["kosu"].astype("M8[D]")
            m = np.abs((u.yilgun(g) - u.yilgun(np.array([D], "M8[D]"))[0] + 183) % 365.25 - 183) <= 30
            self.kosu, self.C, self.K, self.o, self.sst = g[m], z["C"][m], z["K"][m], z["o"][m], z["sst"][m]
        e, yil = isinma(D), (u.kis(np.array([D], "M8[D]"))[0] - u.kis(self.kosu)).astype("f8")[:, None, None, None]
        self.kayma = [round(float(q), 2) for q in yil.mean() * e]        # °C, ortalama taşıma
        self.C, self.K = (self.C + yil * e[:4]).astype("f4"), (self.K + yil * e[4:]).astype("f4")
        with np.load(_yol() / "7j/rejim_gefsr.npz") as z:
            self.suren, self.var, self.ek = z["suren"][m], z["var"][m], z["ek_v"][m]
            self.tur, self.ekad = [str(x) for x in z["tur"]], [str(x) for x in z["ek"]]

    def guzergah(self, a: int, b: int) -> dict:
        x = self.C[:, :, a - 1:b].reshape(-1, b - a + 1, 4)
        with np.errstate(invalid="ignore"):
            return {ad: {"pay": float(100 * (x[..., k] <= SOGUK).any(1).mean()), "gun_pay": float(100 * (x[..., k] <= SOGUK).sum() / np.isfinite(x[..., k]).sum())} for k, ad in enumerate(GUZERGAH)}

    def gelis(self, a: int, b: int) -> dict:
        return gelis_kapisi(self.K.reshape(-1, 35, 4), self.C[..., 2].reshape(-1, 35), np.ones(self.C.shape[0] * self.C.shape[1]), a, b)


def _ec(p: str) -> dict:
    """Bir gerçek zamanlı ECMWF koşusu (50 üye, 36 gün, z500 ve t850): duyarlılığın yarı havuz sınaması, gözlemle düzeltme ve ayrışma günü."""
    from araclar import sinama7g as s7g
    D = np.datetime64(f"{p[-12:-8]}-{p[-8:-6]}-{p[-6:-4]}")
    with np.load(p) as z:
        X = {a: s7g.ac(z, a)[:, 1:36] for a in ("z500", "t850")}
    w = int(u.kis(D))
    q = _yol() / f"7g/era/sinama_{w}.npz"
    with np.load(q if q.exists() else q.with_name(f"egitim_{w}.npz")) as z:
        i = int(np.searchsorted(z["gun"].astype("M8[D]"), D)) + 1
        E = {a: s7g.ac(z, a)[i:i + 35] for a in X}
    E = {a: np.concatenate([x, np.full((35 - len(x), 25, 89), np.nan, "f4")]) for a, x in E.items()}
    C, G = kutu(X["t850"], GUZERGAH["turkiye"]), kutu(E["t850"], GUZERGAH["turkiye"])
    rs = np.random.default_rng(int(p[-12:-4]))
    yari, t, out = rs.permutation(50) % 2, np.zeros(50, int), {"kis": w, "gun": str(D)}
    for ad, (a, b) in {"o11": (11, 15), "s15": (15, 21), "h4": (22, 28), "h5": (29, 35)}.items():
        y = C[:, a - 1:b].mean(1)
        for gn, gun in {"1-3": (1, 2, 3), "4-6": (4, 5, 6), "7-9": (7, 8, 9)}.items():
            A = np.stack([X[k][:, d - 1] for k in X for d in gun], 1)
            F = _ozellik(A)
            c = capraz(F, y, yari, t, 0)
            M, Y = merkezle(F, t), y - y.mean()                           # bütün havuzdan seçilen üç yer; gerçeğin aynı yerdeki farkı sonucu öngörüyor mu
            sd = np.sqrt((M ** 2).mean(0)) + 1e-9
            R = (Y @ (M / sd))[None] / (len(y) * y.std())
            i = _sec(R, 3, 2000.0)[0]
            ol, og = (np.sign(R[0, i]) * M[:, i] / sd[i]).sum(1), np.stack([E[k][d - 1] for k in X for d in gun])[None]
            g = float((np.sign(R[0, i]) * (_ozellik(og)[0, i] - F[:, i].mean(0)) / sd[i]).sum())
            out[f"{ad}/{gn}"] = [c["r"], c["r_ogrenme"], g * float(Y @ ol / (ol @ ol)), float(G[a - 1:b].mean() - y.mean())]
        if ad != "h5":
            v = np.ones(50, bool)
            A = ayrisma(X, y <= np.quantile(y, CEYREK), v, t, a, b, 200)
            out[f"{ad}/ayrisma"] = [A["d"] or 0, A["bas"]]
            o = (a + b) // 2                                              # şans denetimi: karıştırılmış etiketle orta günde geçme payı
            out[f"{ad}/sans"] = float(np.mean([alan_sinamasi(np.stack([X[k][:, o - 1] for k in X], 1), rs.permutation(50) < 13, t, 200, k)["p_alan"] <= ALFA for k in range(4)]))
    return out


def _kis_aralik(x: np.ndarray, K: np.ndarray, olc, n: int = 2000) -> list[float]:
    """olc(satırlar) → değer ve kış öbekli %90 aralık."""
    W_, rs = np.unique(K), np.random.default_rng(7)
    B = [olc(np.concatenate([x[K == k] for k in rs.choice(W_, len(W_))])) for _ in range(n)]
    return [round(float(q), 3) for q in (olc(x), *np.nanpercentile(B, (5, 95)))]


def iklim_duyarlilik() -> dict:
    """GEFS yeniden tahminleri: 1. ve 3. gün (z500, t850, msl) ile Türkiye sonucunun koşu içi bağıntısı önceki kışların bütün koşularından öğrenilir, sonraki kışın koşularında (2007–2020) ölçülür: akıştan bağımsız, sabit bir "izlenecek yer" var mı."""
    from araclar import arsiv7i_gefs as ar
    P = sorted((_yol() / "7i_ufuk/gefsr").glob("*.npz"))
    F, Y = [], []
    PEN = {"o11": (11, 15), "s15": (15, 21), "h4": (22, 28), "h5": (29, 35)}
    for p in P:
        with np.load(p) as z:
            X = {a: ar.ac(z, a) for a in ALAN}
        A = np.stack([X[a][:, d - 1] for a in ALAN for d in (1, 3)], 1)
        F.append(merkezle(_ozellik(A), np.zeros(11, int)))
        C = kutu(X["t850"], GUZERGAH["turkiye"])
        y = np.stack([C[:, a - 1:b].mean(1) for a, b in PEN.values()], 1)
        Y.append(y - y.mean(0))
    K = u.kis(np.array([f"{p.stem[:4]}-{p.stem[4:6]}-{p.stem[6:]}" for p in P], "M8[D]"))
    W_ = np.unique(K)
    F, Y = np.stack(F), np.stack(Y)                                       # [koşu, 11, nokta], [koşu, 11, pencere]
    CX = {k: np.einsum("kun,kuw->wn", F[K == k], Y[K == k], optimize=True) for k in W_}
    XX = {k: (F[K == k] ** 2).sum((0, 1)) for k in W_}
    YY = {k: (Y[K == k] ** 2).sum((0, 1)) for k in W_}
    out = {}
    for j, ad in enumerate(PEN):
        T, KK = [], []
        for k in W_[W_ >= 2007]:
            on = W_[W_ < k]
            xx = sum(XX[q] for q in on)
            R = (sum(CX[q][j] for q in on) / np.sqrt(xx * sum(YY[q][j] for q in on)))[None]
            i = _sec(R, 3, 2000.0)[0]
            for q in np.flatnonzero(K == k):
                g = (np.sign(R[0, i]) * F[q][:, i] / np.sqrt(xx[i])).sum(1)
                T.append([g @ Y[q][:, j], g @ g, Y[q][:, j] @ Y[q][:, j]])
                KK.append(k)
        out[ad] = {"r": _kis_aralik(np.array(T), np.array(KK), lambda x: x[:, 0].sum() / np.sqrt(x[:, 1].sum() * x[:, 2].sum())), "kosu": len(T), "kis": len(set(KK))}
    return out


def gecmis() -> None:
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    O = {"iklim_duyarlilik": iklim_duyarlilik()}
    print(O)
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        L = [q for q in ex.map(_ec, sorted(str(p) for p in (_yol() / "7g/ec").glob("*.npz")), chunksize=4)]
    K = np.array([q["kis"] for q in L])
    O["kosu"], O["kis"] = len(L), int(len(np.unique(K)))
    for k in L[0]:
        if "/" not in k:
            continue
        x = np.array([q[k] for q in L], float)
        if k.endswith("ayrisma"):
            a = x[:, 1] - 3 if k[0] in "sh" else x[:, 1] - 2              # pencerenin ilk günü
            v = x[:, 0] > 0
            one = np.where(v, a - x[:, 0], np.nan)                        # pencereden kaç gün önce
            O[k] = {"gorulen": int(v.sum()), "n": len(x), "one_gun_ortanca": float(np.nanmedian(one)), "one_gun_p10_p90": [float(q) for q in np.nanpercentile(one, (10, 90))], "ilk72": int((v & (x[:, 0] <= 3)).sum())}
        elif k.endswith("sans"):
            O[k] = {"gecme_payi": round(float(x.mean()), 3), "beklenen": ALFA}
        else:
            iyi = np.isfinite(x).all(1)
            y, kk = x[iyi].copy(), K[iyi]
            for w in np.unique(kk):                                       # modelin ortalama hatası öbür kışlardan
                y[kk == w, 3] -= x[iyi][kk != w, 3].mean()
            O[k] = {"r": _kis_aralik(y[:, :1], kk, lambda q: q.mean()), "r_ogrenme": round(float(y[:, 1].mean()), 3), "gozlem_r": _kis_aralik(y[:, 2:], kk, lambda q: np.corrcoef(q.T)[0, 1]), "n": int(iyi.sum())}
    _yaz("senaryo_gecmis.json", O)
    print(O)


# --- cümleler ----------------------------------------------------------------------------------------------------------

YONDEN = {"kuzey": "kuzeyden", "kuzeydoğu": "kuzeydoğudan", "doğu": "doğudan", "güneydoğu": "güneydoğudan", "güney": "güneyden", "güneybatı": "güneybatıdan", "batı": "batıdan", "kuzeybatı": "kuzeybatıdan"}
YONE = {"kuzey": "kuzeye", "kuzeydoğu": "kuzeydoğuya", "doğu": "doğuya", "güneydoğu": "güneydoğuya", "güney": "güneye", "güneybatı": "güneybatıya", "batı": "batıya", "kuzeybatı": "kuzeybatıya"}
KAPI_AD = {"italya": "İtalya", "balkan": "Balkanlar", "karadeniz": "Karadeniz'in kuzeyi", "kafkasya": "Kafkasya", "belirsiz": "belirsiz"}
BLOK_AD = {"gron_blok": "Grönland blokajı", "isk_blok": "İskandinav blokajı", "ural_blok": "Ural blokajı"}


def yon_adi(u_: float, v_: float) -> str:
    """Rüzgârın geldiği yönün adı."""
    return r.YON[int(round(float(f._yon(u_, v_)) / 45)) % 8]


def _pn(p: float, n: float) -> str:
    return f"yüzde {p:.0f} (modelin olağanı {n:.0f})"


def tasinim_soz(q: dict, gercek_pay: float | None) -> str:
    """Bir kutunun 850 hPa taşınımı. Üyelerin en az %60'ında gerçek rüzgâr varsa işaret ve büyüklük ondandır; olağana göre fark iki yanda da türetilmiş rüzgârdandır (geçmiş koşularda gerçek rüzgâr yok)."""
    v = q["gercek"] if (gercek_pay or 0) >= 60 and q.get("gercek") is not None else q["deger"]
    d = q["deger"] - q["normal"]
    return (f"günde {sayi(abs(v))} °C {'soğutan' if v < 0 else 'ısıtan'} yönde" if abs(v) >= .1 else "sıfıra yakın") + f" ({'olağan düzeyde' if abs(d) < .1 else f'olağandan {sayi(abs(d))} °C daha ' + ('soğutan' if d < 0 else 'ısıtan')})"


def satirlar(o: dict) -> list[dict]:
    """`Canli.fizik` çıktısından başlık başlık sayılı kısa metin."""
    L = []
    for x in o["merkez"]:
        if x["yuksek_yer"] or x["pay"] < 40:
            continue
        ad = "Sibirya yükseği" if x.get("sibirya") else "Yüksek basınç" if x["tur"] == "Y" else "Alçak basınç"
        once = "önceki dönemde burada bu türden bir merkez yoktu" if x["onceki"] is None else (f"önceki döneme göre {sayi(abs(x['degisim_hpa']))} hPa {'yükseldi' if x['degisim_hpa'] > 0 else 'düştü'}" if abs(x["degisim_hpa"]) >= 1 else "basıncı önceki dönemle aynı düzeyde") + (
            f", {x['kayma_km']} km {YONE[x['kayma_yon']]} kaydı" if x["kayma_km"] >= 500 else ", yeri hemen hemen aynı")
        L.append(f"{ad} {x['ad']} ({sayi(x['la'])}° K, {sayi(abs(x['lo']))}° {'D' if x['lo'] >= 0 else 'B'}), {sayi(x['hpa'], 0)} hPa; yakınında merkez olan üye payı yüzde {x['pay']}; {once}.")
    out = [{"baslik": "Basınç merkezleri", "metin": " ".join(L) or "Üyelerin çoğunluğunda aynı yerde bulunan kapalı bir merkez yok."}]
    L = []
    for x in o["eksen"]:
        g = "" if x["onceki"] is None else f"; önceki döneme göre {sayi(abs(x['kayma']), 0)}° {'doğuya' if x['kayma'] > 0 else 'batıya'} kaydı" if abs(x["kayma"]) >= 2.5 else "; önceki dönemle aynı boylamda"
        g += "" if x["onceki"] is None or abs(x["guc_degisim"]) < 10 else f", {abs(x['guc_degisim'])} m {'güçlendi' if x['guc_degisim'] > 0 else 'zayıfladı'}"
        L.append(f"{x['tur'].capitalize() if x['tur'][0] != 'i' else x['tur']} ekseni {sayi(abs(x['lo']), 0)}° {'doğu' if x['lo'] >= 0 else 'batı'} çevresinde ({x['guc']} m){g}.")
    out.append({"baslik": "Sırt ve oluk", "metin": " ".join(L) or "Bileşik haritada belirgin bir sırt ya da oluk ekseni yok."})
    x = o["rezerv"]
    t = f"En soğuk sapmanın yeri {x['ad']}: 850 hPa'da normalden {sayi(abs(x['sapma']))} °C {'soğuk' if x['sapma'] < 0 else 'sıcak'} (ortalama {sayi(x['sicaklik'])} °C), İstanbul'a {x['istanbul_km']} km. Orayı en az 4,3 °C soğuk gösteren üye payı yüzde {x['pay']}."
    if x["sapma"] > -1:
        t = f"Bileşikte normalden en az 1 °C soğuk bir bölge yok (en düşük sapma {sayi(x['sapma'])} °C, {x['ad']}); üyeler soğuğun yerinde birleşmiyor."
    elif x["onceki"] and x["onceki"]["sapma"] <= -1:
        t += f" Önceki dönemdeki yeri {x['onceki']['ad']} ({sayi(x['onceki']['sapma'])} °C)" + (f"; {x['kayma_km']} km {YONE[x['kayma_yon']]} yer değiştirdi." if x["kayma_km"] >= 500 else ", yeri değişmedi.")
    if np.isfinite(x["eksi5_enlem"]):
        t += f" 850 hPa'daki −5 °C sınırı 20–45° doğuda ortalama {sayi(x['eksi5_enlem'])}° kuzeyde; olağan yeri {sayi(x['eksi5_normal'])}°."
    out.append({"baslik": "Soğuk hava rezervi", "metin": t})
    x = o["tasinim"]
    t = f"850 hPa taşınımı Balkanlar'da {tasinim_soz(x['balkan'], x['gercek_pay'])}, Türkiye'de {tasinim_soz(x['turkiye'], x['gercek_pay'])}. Balkanlar'da günde 2 °C'den güçlü soğuk taşınımı olan üye günleri {_pn(x['balkan']['soguk_gun'], x['balkan']['soguk_normal'])}."
    t += " Yön ve büyüklük üyelerin kendi 850 hPa rüzgârından, olağana göre fark ve gün payı yer basıncı ile sıcaklıktan türetilen rüzgârdandır." if x["gercek_pay"] >= 60 else " Rüzgâr, yer basıncı ve sıcaklıktan türetilmiştir."
    out.append({"baslik": "Sıcaklık taşınımı", "metin": t})
    x = o["jet"]
    t = f"Balkanlar ile Türkiye'nin kuzeyinde 500 hPa akışı {YONDEN[x['yon']]}, {sayi(x['hiz'], 0)} m/s (olağanı {YONDEN[x['yon_normal']]}, {sayi(x['hiz_normal'], 0)} m/s); olağana göre {sayi(abs(x['guneyli_fark']))} m/s daha {'güneyli' if x['guneyli_fark'] > 0 else 'kuzeyli'}."
    if x["turkiye"]:
        t += f" 250 hPa jeti Türkiye boylamlarında {sayi(x['turkiye'][0])}° kuzeyde, {sayi(x['turkiye'][1], 0)} m/s" + (f" (normali {sayi(x['turkiye_normal'][0])}° ve {sayi(x['turkiye_normal'][1], 0)} m/s)." if x["turkiye_normal"] else ".")
    out.append({"baslik": "Jet akımının yönlendirmesi", "metin": t})
    L = []
    for k, x in o["blokaj"].items():
        soz = {1: "olağandan sık", -1: "olağandan seyrek", 0: "olağan düzeyde"}[x["belirgin"]]
        L.append(f"{BLOK_AD[k]} üye günlerinde {_pn(x['gun_pay'], x['normal'])}, {soz}" + (f"; bu dönemde en az bir gün görülme payı, önceki dönemde blokajı olan üyelerde yüzde {x['devam']}, olmayanlarda yüzde {x['yeni']}" if x["devam"] is not None else "") + ".")
    out.append({"baslik": "Blokajın sürekliliği", "metin": " ".join(L)})
    x = o["deniz"]
    t = f"Akdeniz'de kapalı alçak bulunan üye günleri {_pn(x['siklon_gun'], x['siklon_normal'])}; batı, orta ve doğu Akdeniz'de yüzde {x['siklon_bolge']['bati']}, {x['siklon_bolge']['orta']} ve {x['siklon_bolge']['dogu']}. Karadeniz'de alçak {_pn(x['karadeniz_alcak'], x['karadeniz_alcak_normal'])}."
    t += f" Karadeniz üzerinde rüzgârın 850 hPa'da kuzey ile doğu arasından estiği üye günleri {_pn(x['kuzeyli_gun'], x['kuzeyli_normal'])}."
    if x["sst"] is not None:
        t += f" Karadeniz yüzeyi {sayi(x['sst'])} °C ({x['sst_gun']} değeri, dönem boyunca sabit tutuldu); 850 hPa'dan ortalama {sayi(x['fark'])} °C sıcak. Farkın 13 °C'yi geçtiği ve rüzgârın kuzeyli olduğu günler {_pn(x['deniz_etkisi'], x['deniz_etkisi_normal'])}: denizden beslenen yağışa uygun hava bu kadar üye gününde var."
    out.append({"baslik": "Akdeniz ve Karadeniz", "metin": t})
    L = [f"{AD[k]} {_pn(x['pay'], x['normal'])}{ {1: ', olağandan çok', -1: ', olağandan az', 0: ''}[x['belirgin']]}" for k, x in o["guzergah"].items()]
    t, g = "Dönemde en az bir gün 850 hPa'da normalden 4,3 °C soğuk olan üyeler: " + "; ".join(L) + ".", o["gelis"]
    if g["giris"] >= 10:
        t += f" Türkiye'ye inen {g['giris']} soğuk girişinden önceki iki günde en soğuk komşu: " + ", ".join(f"{y} yüzde {g[k]} (olağanı {g['normal'][k]})" for k, y in KAPI_AD.items()) + "."
    out.append({"baslik": "Soğuğun güzergâhları", "metin": t})
    return out


def ayrisma_metni(A: dict, yerler: list[dict], ilk: int, tarih, n: tuple[int, int], tanim: str) -> str:
    """tarih: gün sırası → "14 Ocak"."""
    soz = f"{n[0]} üyede {'soğuk Türkiye’ye ulaşıyor' if tanim == 'esik' else 'Türkiye en soğuk çeyrekte'}, {n[1]} üyede değil. ".replace("’", "'")
    if A["d"] is None:
        return soz + "İki grubun haritaları dönemin ortasında bile şansla açıklanabilecek kadar benzer; ayrışma gösterilemedi."
    y = yerler[0] if yerler else None
    neresi = f" En güçlü farkın yeri {y['ad']}: {'soğuğun ulaştığı üyelerde' if tanim == 'esik' else 'soğuk çeyreğin üyelerinde'} {ALAN_AD[y['alan']]} {buyukluk(y['fark'], y['alan'])} daha {'yüksek' if y['fark'] > 0 else 'düşük'}." if y else " O gün yanlış bulgu denetimini geçen belirgin bir yer yok; farkın yeri yazılamaz."
    if A["d"] >= ilk:
        return soz + f"Gruplar ancak dönemin içinde, {tarih(A['d'])} günü ayrılıyor; daha önce şansı aşan bir fark yok.{neresi}"
    return soz + f"İki grubun haritaları {tarih(A['d'])} gününden başlayarak şansı aşan biçimde ayrılıyor, dönemin başından {ilk - A['d']} gün önce.{neresi}"


def fark_metni(q: dict, bu: str, obur: str) -> str:
    """`Canli.fark` → en güçlü farkların cümlesi; anlamlı değilse nedeni."""
    if "neden" in q:
        return q["neden"]
    if not q["yer"]:
        return "Haritalar bütün olarak ayrı, ama Türkiye çevresinin dışında yanlış bulgu denetimini geçen belirgin bir yer yok."
    n = lambda x, a: f"{buyukluk(x, a)} {'üstünde' if x > 0 else 'altında'}"
    L = [f"{x['ad']}, {ALAN_AD[x['alan']]}: {bu if i == 0 else 'ilkinde'} normalin {n(x['bu'], x['alan'])}, {obur if i == 0 else 'öbüründe'} {n(x['obur'], x['alan'])}" for i, x in enumerate(q["yer"])]
    return f"{q['n'][0]} ve {q['n'][1]} üyenin farkı, en güçlüden: " + "; ".join(L) + "."


def izle_metni(D: dict, P: dict | None) -> str:
    """İzlenecek yer listesinin gerekçesi. P: `senaryo_gecmis.json`."""
    t = "" if any(o["duyarlilik"]["gecti"] for o in D.values()) else "İlk üç günün hiçbir yeri, üyelerin Türkiye sonucunu şanstan iyi ayırmıyor; bu yüzden sonuca bağlanan bir izleme listesi verilmedi. "
    if P:
        a, b, c, d = P["o11/1-3"]["r"], P["s15/1-3"]["r"], P["o11/7-9"]["r"], P["s15/ayrisma"]
        t += f"Aynı yöntem geçmişteki {P['kosu']} ECMWF koşusunda da ilk üç günden sonuç vermedi: üyenin 11–15. gün sonucuyla bağıntı {sayi(a[0], 2)}, 15–21. günle {sayi(b[0], 2)}. 7–9. günlerin alanları 11–15. günle {sayi(c[0], 2)} bağıntı verdi. Üye grupları dönemden ortanca {sayi(d['one_gun_ortanca'], 0)} gün önce ayrıldı."
    return t


# --- canlı -----------------------------------------------------------------------------------------------------------------

class Canli:
    """Bir analiz gününün üyeleri ve senaryoları. `U`: `araclar.ufuk7i.Uretim` (dosya yazmaz; yalnız havuz ve ağırlıklar kullanılır)."""

    def __init__(self, gun: str, klasor):
        import json
        from pathlib import Path
        from araclar import canli7i as cn, ufuk7i as A
        self.gun, self.D, self.klasor = gun, np.datetime64(gun, "D"), Path(klasor)
        self.U = A.Uretim(gun, klasor)
        H = self.U.H
        self.g = self.D + np.arange(1, 36)
        self.S = {a: (H.X[a] + H.fk[a]).astype("f4") for a in ALAN}
        self.N = {a: H.goster[a].astype("f4") for a in ALAN}
        self.kimlik = [(b["kaynak"], b["kosu"], b["uye"]) for b in H.bilgi]
        ks = list(dict.fromkeys(k[:2] for k in self.kimlik))
        self.t = np.array([ks.index(k[:2]) for k in self.kimlik])
        self.gec = np.array([float((self.D - np.datetime64(k[1].rstrip("Z"))) / np.timedelta64(1, "h")) / 24 for k in self.kimlik])      # koşu D 00 UTC'den kaç gün önce başladı
        self.V, self.ref, self.oyn = r.yukle(), Ref(self.D), Oynaklik(self.D)
        P, T = self.S["msl"] + self.N["msl"], self.S["t850"] + self.N["t850"]
        self.C, self.K = guzergah_seri(self.S["t850"]), kapi_seri(self.S["t850"])
        self.o = olculer(T, *ruzgar850(P, T), self.V.oro)
        self.siklon = r.siklonlar(P, self.V.oro)
        # gerçek 850 hPa rüzgârı ve 250 hPa batı rüzgârı
        self.og, self.u250 = np.full_like(self.o, np.nan), np.full(P.shape, np.nan, "f4")
        for g in range(4):
            y = cn.KOK / gun / f"gefs_{str(self.D - g * G1).replace('-', '')}.npz"
            if not y.exists():
                continue
            Z = cn.oku(y)
            self.u250[31 * g:31 * g + 31, :35 - g] = Z["u250"][:, g:]
        self.u250[:124][~np.isfinite(P[:124, :, 10, 40])] = np.nan
        for q in H.kosu:                                                  # kayıtların gün başlangıcı farklıdır: ham 850 hPa sıcaklığıyla eşleştirilir
            yol = _yol() / "7g/canli" / f"{q['kaynak']}_{q['kosu'][:13].replace('-', '').replace('T', '')}.npz"
            if not q["uye"]:                                              # inmemiş koşu
                continue
            bas = self.kimlik.index((q["kaynak"], q["kosu"], next(k[2] for k in self.kimlik if k[:2] == (q["kaynak"], q["kosu"]))))
            if not yol.exists():
                continue
            with np.load(yol) as z:
                Y = {a: z[a] for a in ("t850", "u850", "v850", "u250")}
            ham = T[bas:bas + q["uye"]] + (self.U.L.V["kayma_t850"][q["gecikme_gun"]:35].reshape(-1, 25, 89).astype("f4")[4] if q["kaynak"] == "gefs" else 0)
            y = Y["t850"] - 273.15
            e = [k for k in range(y.shape[1]) if np.nanmax(np.abs(y[:, k, 4:20, 20:60] - ham[:, 4, 4:20, 20:60])) < .05]
            if len(e) != 1:
                print(f"{gun} {q['kaynak']} {q['kosu']}: gerçek rüzgâr günü eşleşmedi, kullanılmadı")
                continue
            n = min(35, y.shape[1] - (e[0] - 4))
            i = slice(e[0] - 4, e[0] - 4 + n)
            self.og[bas:bas + len(y), :n] = olculer(y[:, i], Y["u850"][:, i], Y["v850"][:, i], self.V.oro)
            if q["kaynak"] != "gefs":
                self.u250[bas:bas + len(y), :n] = Y["u250"][:, i]
        self.og[~np.isfinite(P[:, :, 10, 40])] = np.nan
        with np.load(_yol() / "7j" / f"rejim_canli_{gun}.npz") as z:
            assert [(str(a), str(b), int(c)) for a, b, c in zip(z["u_kaynak"], z["u_kosu"], z["u_uye"])] == self.kimlik
            self.rvar, self.ralan, self.rek, self.rtur, self.rekad = z["u_var"], z["u_alan"], z["u_ek_v"], [str(x) for x in z["tur"]], [str(x) for x in z["ek"]]
        S = d7.oku(cn.KOK / gun / "durum.npz")
        self.durum = {a: u.b_kes(S[a][-1]) for a in ALAN}
        self.sst = float(sst_kutu(S["sst_son"])) if np.isfinite(S["sst_son"]).any() else None
        self.sst_gun = json.loads(str(S["bilgi"]))["son_deniz_kar"] if isinstance(S["bilgi"], (str, np.str_, np.ndarray)) else S["bilgi"]["son_deniz_kar"]
        self.yz = json.loads((self.klasor / gun / "yz.json").read_text())
        self.un = self._u250_normal()

    def _u250_normal(self) -> np.ndarray:
        k = _yol() / "7i_ufuk/canli_iklim.npz"
        if not (_yol() / "7i_ufuk/era/2023.npz").exists() and k.exists():      # boş makine: aynı normalin hazır kaydı
            with np.load(k) as z:
                return z["u250"][[z["yilgun"].tolist().index(q) for q in u.yilgun(self.g)]]
        T, n = np.zeros((35, 25, 89)), np.zeros(35)
        for w in range(2004, 2024):
            E = d7.oku(_yol() / f"7i_ufuk/era/{w}.npz", ("gun", "u250"))
            y = u.yilgun(np.asarray(E["gun"], "M8[D]"))
            X = u.b_kes(E["u250"])
            for k, q in enumerate(u.yilgun(self.g)):
                m = np.abs((y - q + 183) % 365.25 - 183) <= 10
                T[k] += X[m].sum(0)
                n[k] += m.sum()
        return (T / n[:, None, None]).astype("f4")

    def tarih(self, d: int) -> str:
        return r.tarih_adi(str(self.D + int(d) * G1))

    def aralik(self, ad: str) -> tuple[int, int]:
        return PENCERE.get(ad) or u.PENCERE[ad]

    def agirlik(self, ad: str) -> np.ndarray:
        w = self.U.tahmin("B2" if ad == "g2" else ad)["w"].copy()
        return w / w.sum()

    def uyeler(self, x: dict, w: np.ndarray) -> np.ndarray:
        """yz.json senaryosunun üyeleri → havuz ağırlıkları (öbürleri 0)."""
        ic = {(*k.split(" "), n) for k, L in x["uyeler"].items() for n in L}
        m = np.array([k in ic for k in self.kimlik])
        assert m.sum() == len(ic)
        return w * m

    def fizik(self, v: np.ndarray, a: int, b: int, harita: np.ndarray | None = None) -> dict:
        a0, b0 = onceki(a, b)
        dn = lambda q, x, y: donem(self.S[q], x, y)
        nr = lambda q, x, y: self.N[q][x - 1:y].mean(0)
        B, B0 = ({q: bilesik(dn(q, x, y), v) for q in ALAN} for x, y in ((a, b), (a0, b0)))
        P = dn("msl", a, b) + nr("msl", a, b)
        bol = {"kutu_": ((30.0, 77.5), (-80.0, 75.0)), "en_cok": 20, "belirgin_": .3, "ara": 0}     # eşleştirilecek merkezler daha gevşek aranır
        m0 = merkezler(B0["msl"] + nr("msl", a0, b0), self.V.oro, **bol)
        M = merkez_eslestir(merkezler(B["msl"] + nr("msl", a, b), self.V.oro), m0)
        hm = [q for q in merkezler(harita, self.V.oro, **bol) if not q["yuksek_yer"]] if harita is not None else []
        for x in M:
            x["pay"] = merkez_payi(P, v, x)
            y = min((q for q in hm if q["tur"] == x["tur"]), key=lambda q: hs.km(q["la"], q["lo"], x["la"], x["lo"]), default=None)
            x["harita"] = {q: y[q] for q in ("la", "lo", "hpa")} if y and not x["yuksek_yer"] and hs.km(y["la"], y["lo"], x["la"], x["lo"]) <= 750 else None
        E = eksen_eslestir(eksenler(B["z500"] + nr("z500", a, b)), eksenler(B0["z500"] + nr("z500", a0, b0), 5))
        T = nr("t850", a, b)
        R, R0 = rezerv(B["t850"], B["t850"] + T, dn("t850", a, b), v), rezerv(B0["t850"], B0["t850"] + nr("t850", a0, b0), dn("t850", a0, b0), v)
        R |= {"eksi5_normal": round(esicaklik(T), 1), "onceki": {q: R0[q] for q in ("la", "lo", "ad", "sapma", "sicaklik", "eksi5_enlem")}, "kayma_km": round(float(hs.km(R["la"], R["lo"], R0["la"], R0["lo"]))), "kayma_yon": yon(R0, R)}
        # üye günleri
        W_ = np.where(np.isfinite(self.o[:, a - 1:b, 0]), v[:, None], 0)
        og = lambda x: float((W_ * np.nan_to_num(x)).sum() / W_.sum())
        rf, ro = self.ref, self.ref.o[:, :, a - 1:b]
        kn = lambda x: float(100 * x[np.isfinite(ro[..., 0])].mean())
        go = self.og[:, a - 1:b]
        gv = np.where(np.isfinite(go[..., 0]), v[:, None], 0)
        t = {"turetilmis": True, "gercek_pay": round(float(100 * gv.sum() / W_.sum()))}
        for k, ad in ((0, "balkan"), (1, "turkiye"), (2, "karadeniz")):
            x = self.o[:, a - 1:b, k]
            t[ad] = {"deger": round(og(x), 2), "normal": round(float(np.nanmean(ro[..., k])), 2), "soguk_gun": round(100 * og(np.nan_to_num(x) <= -2)), "soguk_normal": round(kn(ro[..., k] <= -2)),
                     "gercek": round(float((gv * np.nan_to_num(go[..., k])).sum() / gv.sum()), 2) if gv.sum() > 0 else None}
        zb, zn = B["z500"] + nr("z500", a, b), nr("z500", a, b)
        ST = ((40.0, 50.0), (15.0, 40.0))
        (ua, va), (un, vn) = ([float(kutu(q, ST)) for q in jeostrofik(z)] for z in (zb, zn))
        ub, ubn = bilesik(donem(self.u250, a, b), v), self.un[a - 1:b].mean(0)
        J, JN = (f.jet(q[None], np.zeros_like(q)[None]) for q in (ub, ubn))
        al = lambda q: [round(float(x), 1) for x in q[0]] if np.isfinite(q).all() else None
        jet = {"yon": yon_adi(ua, va), "hiz": round(float(np.hypot(ua, va)), 1), "yon_normal": yon_adi(un, vn), "hiz_normal": round(float(np.hypot(un, vn)), 1), "guneyli_fark": round(va - vn, 1), "batili_fark": round(ua - un, 1)}
        jet |= {k: al(J[k]) for k in ("guney", "kuzey", "turkiye")} | {f"{k}_normal": al(JN[k]) for k in ("guney", "kuzey", "turkiye")}
        BL, rg = {}, self.ralan[:, a - 1:b]
        for k in r.BLOKAJ:
            i = self.rtur.index(k)
            q = v[:, None] * rg
            p, nrm = float(100 * (q * self.rvar[:, a - 1:b, i]).sum() / q.sum()), float(100 * rf.var[:, :, a - 1:b, i][np.isfinite(rf.ek[:, :, a - 1:b, 0])].mean())
            on, si = self.rvar[:, a0 - 1:b0, i].any(1), self.rvar[:, a - 1:b, i].any(1)
            g = (on & (v > 0)).sum() >= 12 and (~on & (v > 0)).sum() >= 12
            y = self.oyn.gun(np.array([p]), nrm, v, self.t, self.gec, a, b, [self.oyn.tur.index(k)])
            BL[k] = {"gun_pay": round(p), "normal": round(nrm), "belirgin": belirgin(p, nrm, y["etkin"][0], y["sd"][0]), "etkin": round(float(y["etkin"][0])), "uye_pay": round(payla(si, v)), "devam": round(payla(si, v * on)) if g else None, "yeni": round(payla(si, v * ~on)) if g else None}
        C, kd = self.siklon[:, a - 1:b], self.rekad.index("karadeniz")
        ak = np.isfinite(C[..., 0]) & (C[..., 4] == 0)
        blg = lambda x, y: round(100 * og((ak & (C[..., 1] >= x) & (C[..., 1] < y)).any(-1)))
        ku, kv, kt = (self.o[:, a - 1:b, k] for k in (3, 4, 5))
        kd_v = lambda x, y: (y < 0) & (x < 0)                             # kuzey ile doğu arasından esen
        ia = self.rtur.index("akd_siklon")
        sg = np.isfinite(rf.ek[:, :, a - 1:b, kd])
        D = {"siklon_gun": round(100 * og(self.rvar[:, a - 1:b, ia])), "siklon_normal": round(float(100 * rf.var[:, :, a - 1:b, ia][sg].mean())), "siklon_bolge": {"bati": blg(-5, 10), "orta": blg(10, 20), "dogu": blg(20, 38)},
             "karadeniz_alcak": round(100 * og(np.nan_to_num(self.rek[:, a - 1:b, kd]) > 0)), "karadeniz_alcak_normal": round(float(100 * (rf.ek[:, :, a - 1:b, kd][sg] > 0).mean())),
             "kuzeyli_gun": round(100 * og(kd_v(ku, kv))), "kuzeyli_normal": round(kn(kd_v(ro[..., 3], ro[..., 4]))), "ruzgar": [round(og(ku), 1), round(og(kv), 1)], "ruzgar_normal": [round(float(np.nanmean(ro[..., k])), 1) for k in (3, 4)], "sst": None}
        if self.sst is not None:
            fn = rf.sst[:, None, None] - ro[..., 5]
            D |= {"sst": round(self.sst, 1), "sst_gun": r.tarih_adi(self.sst_gun), "sst_normal": round(float(rf.sst.mean()), 1), "fark": round(self.sst - og(kt), 1), "fark_normal": round(float(np.nanmean(fn)), 1),
                  "deniz_etkisi": round(100 * og((self.sst - kt >= DENIZ_FARK) & (kv < 0))), "deniz_etkisi_normal": round(kn((fn >= DENIZ_FARK) & (ro[..., 4] < 0)))}
        o = {"pay": round(float(v.sum()), 3), "uye_sayisi": int((v > 0).sum()), "esit_uye": round(etkin(v)), "onceki_donem": [a0, b0], "merkez": M, "eksen": E, "rezerv": R, "tasinim": t, "jet": jet, "blokaj": BL, "deniz": D,
             "guzergah": guzergah(self.C, v, a, b, rf.guzergah(a, b), lambda x, q, n: self.oyn.soguk(x, q, self.t, self.gec, a, b, n)), "gelis": gelis_kapisi(self.K, self.C[..., 2], v, a, b) | {"normal": rf.gelis(a, b)}}
        o["satir"] = satirlar(o)
        return o

    def fark(self, A: np.ndarray, B: np.ndarray, a: int, b: int, n: int = 3, haric_t850=None) -> dict | None:
        """A ile B üyelerinin dönem ortalaması farkı (A − B), koşu içinde: `alan_sinamasi` ve denetimi geçen en güçlü yerler. Türkiye'nin çevresi (tanımın kendisi) yerlerden sayılmaz; `haric_t850` bunu sıcaklık için genişletir. İki grupta da 8 üye yoksa None."""
        X = np.stack([donem(self.S[q], a, b) for q in ALAN], 1)
        k = (A | B) & np.isfinite(X[:, 0, 10, 40])
        g, t = A[k], self.t[k]
        if (A & k).sum() < 8 or (B & k).sum() < 8 or not any(0 < g[t == q].sum() < (t == q).sum() for q in np.unique(t)):
            return None
        R = alan_sinamasi(X[k], g, t, KARIS)
        L = guclu_yerler(R, n=n, haric=((30.0, 47.5), (20.0, 50.0)), haric_t850=haric_t850)
        for x in L:
            i = ALAN.index(x["alan"]), int(round((80 - x["la"]) / 2.5)), int(round((x["lo"] + 90) / 2.5))
            x["bu"], x["obur"] = (round(float(X[q & k][(slice(None), *i)].mean()), 1) for q in (A, B))
        return {"n": [int((A & k).sum()), int((B & k).sum())], "p": round(R["p_alan"], 3), "anlamli": R["p_alan"] <= ALFA3, "gun": [a, b], "yer": L if R["p_alan"] <= ALFA3 else [], "_fark": R["fark"], "_gecti": R["gecti"]}

    def pencere(self, ad: str, bant: dict) -> tuple[dict, dict]:
        """→ (json kaydı, npz dizileri)."""
        a, b = self.aralik(ad)
        w = self.agirlik(ad)
        o = {"kimlik": ad, "ad": bant["ad"], "vade": [a, b], "ilk": str(self.D + a * G1), "son": str(self.D + b * G1), "havuz": self.fizik(w, a, b, self.U.orta("B2" if ad == "g2" else ad)["msl"] + self.N["msl"][a - 1:b].mean(0)), "senaryo": []}
        Z = {}
        for i, x in enumerate(bant["senaryo"]):
            v = self.uyeler(x, w)
            M = self.U.goster("B2" if ad == "g2" else ad)["msl"]
            h = bilesik(M, v) + self.N["msl"][a - 1:b].mean(0)
            o["senaryo"].append({"kimlik": x["kimlik"], "ad": x["ad"], "urun": x["urun"], "ana": i == 0} | self.fizik(v, a, b, h))
            Z[f"senaryo_{x['kimlik']}_uye"] = v > 0
        G = gruplar(self.C, w, a, b)
        ana = "esik" if G["esik"].sum() >= EN_AZ_ULASAN else "ceyrek"
        o["ayrisma"] = {"tanim": ana, "bilinen": {"esik": int(G["esik"].sum()), "ceyrek": int(G["ceyrek"].sum()), "havuz": int(G["var"].sum())}}
        for k in ("esik", "ceyrek"):
            g = G[k]
            if g.sum() < 5:
                o["ayrisma"][k] = {"neden": f"Türkiye'ye soğuk ulaşan üye sayısı {int(g.sum())}; karşılaştırma için az."}
                continue
            A = ayrisma(self.S, g, G["var"], self.t, a, b)
            dd = A["d"]
            Y = guclu_yerler({q: A[q][dd - 1] for q in ("fark", "gecti", "t")}) if dd else []
            for y in Y:
                i = ALAN.index(y["alan"]), int(round((80 - y["la"]) / 2.5)), int(round((y["lo"] + 90) / 2.5))
                y["ulasan"], y["ulasmayan"] = (round(float(self.S[y["alan"]][q & G["var"], dd - 1, i[1], i[2]].mean()), 1) for q in (g, ~g))
            n = int(g.sum()), int((G["var"] & ~g).sum())
            iz = {d: guclu_yerler({q: A[q][d - 1] for q in ("fark", "gecti", "t")}, n=2) for d in range(dd, (a + b) // 2 + 1)} if dd else {}
            y0 = Y[0] if Y else {}
            o["ayrisma"][k] = {"d": dd, "tarih": str(self.D + dd * G1) if dd else None, "bolge": y0.get("ad"), "la": y0.get("la"), "lo": y0.get("lo"), "alan": y0.get("alan"), "ulasan": n[0], "ulasmayan": n[1], "yer": Y, "iz": iz,
                               "p": {d: [round(q, 3) for q in p] for d, p in sorted(A["p"].items())}, "metin": ayrisma_metni(A, Y, a, self.tarih, n, k)}
            for q in ("fark", "gecti"):
                Z[f"{ad}_{k}_{q}"] = A[q]
            Z[f"{ad}_{k}_uye"] = g
        q, z = o["ayrisma"][ana], o["ayrisma"]["ceyrek" if ana == "esik" else "esik"]
        if q.get("d") and a - q["d"] > ERKEN:
            q["not"] = f"Geçmişteki koşuların onda birinden azında ayrışma dönemden {ERKEN} günden çok önce görüldü; bu erken tarih ihtiyatla okunmalı."
        if "neden" in z:
            o["ayrisma"]["duyarli"] = z["neden"]
        else:
            ad_ = "en soğuk çeyrek" if ana == "esik" else "eşik"
            o["ayrisma"]["duyarli"] = f"Öbür tanımla ({ad_}, {z['ulasan']} üye) " + (f"ayrışma {self.tarih(z['d'])} günü başlıyor." if z["d"] else "ayrışma gösterilemedi.")
        g = G[ana]
        # ne değişmeli: dönemden önceki dört günün haritaları (dönemin içi alınırsa soğuğun kendisi "neden" görünür)
        ilk = self.uyeler(bant["senaryo"][0], w) > 0 if bant["senaryo"] else G["var"]
        q = self.fark(g & G["var"], ilk & G["var"] & ~g, max(1, a - 4), a - 1)
        o["gerekli"] = self._temiz(q, Z, f"{ad}_gerekli", "Ulaşan üye ya da karşılaştırılacak üye az.") | {"tanim": ana, "kiyas": bant["senaryo"][0]["kimlik"] if bant["senaryo"] else "havuz"}
        o["gerekli"]["metin"] = fark_metni(o["gerekli"], "soğuğun Türkiye'ye ulaştığı üyelerde", "ana senaryonun soğuk ulaşmayan üyelerinde" if bant["senaryo"] else "öbür üyelerde")
        sg = np.where(np.isfinite(self.C[:, a - 1:b]), self.C[:, a - 1:b], 99) <= SOGUK
        sg = sg.any(1) & G["var"][:, None]
        tr = sg[:, 2]
        BT, DG = (sg[:, 0] | sg[:, 1]) & ~tr & ~sg[:, 3], sg[:, 3] & ~tr & ~sg[:, 0] & ~sg[:, 1]
        o["kacis"] = {"uye": {"turkiye": int(tr.sum()), "bati": int(BT.sum()), "dogu": int(DG.sum()), "hicbiri": int((G["var"] & ~sg.any(1)).sum())}}
        o["kacis"]["uye"]["ikisi"] = int(G["var"].sum()) - sum(o["kacis"]["uye"].values())      # Türkiye'ye uğramadan hem batıya hem Kafkasya'ya inen
        for k, m in (("bati", BT), ("dogu", DG)):
            q = self.fark(m, tr, max(1, a - 4), a - 1, 2, ((27.5, 52.5), (0.0, 65.0)))      # bu kutuda sıcaklık farkı ayrımın kendisidir
            o["kacis"][k] = self._temiz(q, Z, f"{ad}_{k}", "İki gruptan birinde 8'den az üye var; karşılaştırılmadı.")
            o["kacis"][k]["metin"] = fark_metni(o["kacis"][k], "soğuğun yalnız İtalya ya da Balkanlar'da kaldığı üyelerde" if k == "bati" else "soğuğun yalnız Kafkasya'da kaldığı üyelerde", "Türkiye'ye ulaşan üyelerde")
        # ilk 72 saat
        q = duyarlilik({k: x[G["var"]] for k, x in self.S.items()}, G["ort"][G["var"]], self.t[G["var"]])
        Z[f"{ad}_duyarlilik"], Z["duyarlilik_sira"] = q.pop("harita"), np.array(q.pop("sira"))
        o["duyarlilik"] = q
        return o, Z

    @staticmethod
    def _temiz(q: dict | None, Z: dict, ad: str, neden: str) -> dict:
        if q is None:
            return {"neden": neden}
        Z[f"{ad}_fark"], Z[f"{ad}_gecti"] = q.pop("_fark"), q.pop("_gecti")
        return q | ({} if q["anlamli"] else {"neden": "İki grubun haritaları şansla açıklanabilecek kadar benzer."})

    def gelisme(self) -> list[dict]:
        """İlk 72 saatin beklenen büyük değişimleri (D−1 günlük ortalamasından D+3'e, 500 hPa ve yer basıncı; bütün havuz). Betimlemedir: Türkiye sonucuna bağı `duyarlilik`tadır. "ayni_yon": değişimin işaretinde birleşen üye payı."""
        w, out = self.agirlik("g3"), []
        for al, en in (("z500", 100.0), ("msl", 8.0)):
            X = self.S[al][:, 2] + self.N[al][2] - self.durum[al]
            M = r.duz(bilesik(X, w), 1, 1)
            t = np.where(np.isfinite(M), np.abs(M), 0)
            m = np.zeros_like(t, bool)
            m[s.kesik(((30, 75), (-60, 100)))] = True
            t = t * m
            for _ in range(3):
                j, i = np.unravel_index(t.argmax(), t.shape)
                if t[j, i] < en:
                    break
                x = X[:, j, i]
                q = lambda d, v=w > 0: round(float(w[v] @ (self.S[al][v, d - 1, j, i] + self.N[al][d - 1, j, i])), 1)      # ağırlığı sıfır olan üye (inmemiş koşu) boştur
                out.append({"alan": al, "la": float(LA[j]), "lo": float(LO[i]), "ad": yer(LA[j], LO[i]), "degisim": round(float(M[j, i]), 1), "bugun": round(float(self.durum[al][j, i]), 1), "gun": {d: q(d) for d in (1, 2, 3)}, "ayni_yon": round(payla(np.sign(x) == np.sign(M[j, i]), w * np.isfinite(x)))})
                t[(_uz()[j * len(LO) + i] <= 2000).reshape(t.shape)] = 0
        return out

    def gercek(self, O: dict, Z: dict) -> dict | None:
        """Olmuş günler: gerçeğin, grup farkı deseni üstündeki yeri gün gün (0 ulaşmayan, 1 ulaşan üyelerin ortalaması) ve Türkiye'nin gerçek sapması. Yalnız sınama içindir."""
        from araclar import canli7i as cn
        p = cn.KOK / self.gun / "gercek.npz"
        if not p.exists():
            return None
        G = cn.oku(p)
        d = (np.asarray(G["gecerli"], "M8[D]") - self.D).astype(int)
        X = {a: np.full((35, 25, 89), np.nan, "f4") for a in ALAN}
        for i, k in enumerate(d):
            if 1 <= k <= 35:
                for a in ALAN:
                    X[a][k - 1] = G[a][i] - self.N[a][k - 1]
        C = guzergah_seri(X["t850"][None])[0]
        out = {"kutu": {k: [None if not np.isfinite(x) else round(float(x), 1) for x in C[:, i]] for i, k in enumerate(GUZERGAH)}, "yakinlik": {}}
        for ad, o in O.items():
            k = o["ayrisma"]["tanim"]
            if f"{ad}_{k}_fark" not in Z:
                continue
            g, v = Z[f"{ad}_{k}_uye"], self.agirlik(ad) > 0
            y = {}
            for q in range(1, o["vade"][1] + 1):
                D = Z[f"{ad}_{k}_fark"][q - 1]
                m = v & ~g & np.isfinite(self.S["z500"][:, q - 1, 10, 40])
                if np.isfinite(X["z500"][q - 1]).all() and np.isfinite(D[0]).all():
                    y[q] = [round(yakinlik(D[i], self.S[a][m, q - 1].mean(0), X[a][q - 1]), 2) for i, a in enumerate(ALAN)]
            out["yakinlik"][ad] = y
        return out


def kiyasla(yeni: dict, eski: dict) -> list[dict]:
    """İki analiz gününün JSON'u: aynı takvim gününde başlayan yedi günlük dönemlerde havuzun güzergâh payları, taşınımı, blokaj ve akışı ne kadar değişti."""
    out = []
    E = {(o["ilk"], o["son"]): o for o in eski["donem"].values()}
    for ad, o in yeni["donem"].items():
        e = E.get((o["ilk"], o["son"]))
        if e:
            a, b = o["havuz"], e["havuz"]
            out.append({"yeni": ad, "eski": e["kimlik"], "ilk": o["ilk"], "son": o["son"], "guzergah": {k: [b["guzergah"][k]["pay"], a["guzergah"][k]["pay"]] for k in GUZERGAH}, "blokaj": {k: [b["blokaj"][k]["gun_pay"], a["blokaj"][k]["gun_pay"]] for k in r.BLOKAJ},
                        "guneyli_fark": [b["jet"]["guneyli_fark"], a["jet"]["guneyli_fark"]], "turkiye_ortalama": [b["guzergah"]["turkiye"]["ortalama"], a["guzergah"]["turkiye"]["ortalama"]], "siklon_gun": [b["deniz"]["siklon_gun"], a["deniz"]["siklon_gun"]]})
    return out


def _sozluk(x):
    """json için: anahtarlar metin, numpy sayıları düz, NaN → None."""
    if isinstance(x, dict):
        return {str(k): _sozluk(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_sozluk(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    return x.item() if isinstance(x, np.generic) else x


def canli(klasor, gunler: list[str]) -> None:
    import json
    import time
    for gun in gunler:
        t0, K = time.time(), Canli(gun, klasor)
        O, Z = {}, {"uye_kaynak": np.array([k[0] for k in K.kimlik]), "uye_kosu": np.array([k[1] for k in K.kimlik]), "uye_no": np.array([k[2] for k in K.kimlik]), "kutu": K.C, "bolge": np.array(list(GUZERGAH)), "olcu": np.array(OLCU), "o": K.o.astype("f4"), "o_gercek": K.og.astype("f4"), "alan": np.array(ALAN), "la": LA, "lo": LO}
        for x in K.yz["bant"]:
            if x["kimlik"] != "g1":
                O[x["kimlik"]], z = K.pencere(x["kimlik"], x)
                Z |= z
                print(gun, x["kimlik"], O[x["kimlik"]]["ayrisma"][O[x["kimlik"]]["ayrisma"]["tanim"]].get("metin"), O[x["kimlik"]]["duyarlilik"]["capraz"], flush=True)
        ks = list(O)
        gec = r.bh(np.array([O[k]["duyarlilik"]["capraz"]["p"] if O[k]["duyarlilik"]["capraz"]["r"] > 0 else 1.0 for k in ks]), FDR)
        for k, q in zip(ks, gec):                                         # aynı günde birden çok dönem denenir
            O[k]["duyarlilik"]["gecti"] = bool(q and O[k]["duyarlilik"]["gecti"])
        gp = _yol() / "7j/senaryo_gecmis.json"
        y = {"sema": 1, "gun": gun, "izle": {"liste": [x | {"donem": k} for k, o in O.items() if o["duyarlilik"]["gecti"] for x in o["duyarlilik"]["ozellik"]], "metin": izle_metni(O, json.loads(gp.read_text()) if gp.exists() else None)}, "sst": {"karadeniz": K.sst, "gun": K.sst_gun}, "donem": O, "gelisme": K.gelisme(), "gercek": K.gercek(O, Z)}
        (_yol() / "7k").mkdir(parents=True, exist_ok=True)
        _yaz(f"senaryo_{gun}.json", _sozluk(y), "7k")
        np.savez_compressed(_yol() / "7k" / f"senaryo_{gun}.npz", **{k: v.astype("f4") if isinstance(v, np.ndarray) and v.dtype == np.float64 else v for k, v in Z.items()})
        print(gun, f"{time.time() - t0:.0f} sn")


def calistir(k: list[str]) -> None:
    {"dogrula": dogrula, "referans": referans, "gecmis": gecmis}[k[0]]() if k[0] != "canli" else canli(k[1], k[2:] or ["2026-12-29", "2026-12-27", "2026-11-26"])


if __name__ == "__main__":
    import sys
    calistir(sys.argv[1:])
