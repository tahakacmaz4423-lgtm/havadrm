"""Hafta hafta dünya anomali haritaları (500 hPa, yer basıncı, 850 hPa sıcaklığı) ve sade yorumu.

Kaynak: `arsiv.py` küpündeki ECMWF (50) ve GEFS (31) üyelerinin haftalık ortalamaları; iki model eşit ağırlıklıdır,
ECMWF yalnız kapsadığı haftalarda vardır. Normal 1991–2020 NCEP/NCAR'dır; modellerin NCEP'ten kendi seviye farkı
çıkarılır (data/iklim.npz, `araclar/iklim_uret.py`). 3. haftadan sonra yer basıncına ECMWF 46 günlük tahmini de katılır.

Yorum üyelerden yapılır: bir bölge göstergesinin o haftaki sapması, haftalık doğal oynamanın (sd) yarısını aşan üyelerin
payına bakılır. Rastgele bir haftada bu pay yaklaşık %31'dir; %45 eğilim, %60 belirgin sayılır. İstanbul için anlamı,
aynı göstergelerin 1991–2020'deki karlı hafta oranından okunur.
"""
from __future__ import annotations

import base64
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.special import ndtr

from ..config import MAIN_POINT, T850_COLD, now_local
from ..net import FetchError
from . import akis, egilim, soguk_yon

DATA = Path(__file__).resolve().parents[1] / "data" / "iklim.npz"
SOGUK_GUN = DATA.with_name("soguk_gun.npz")           # haftanın en soğuk gününün olağanı (araclar/soguk_gun_uret.py)
EKSI8 = Path(__file__).resolve().parents[1] / "data" / "eksi8.npz"
YUMUSAK = 1.5                                                  # °C: az sayıda üyenin basamaklı payını yumuşatır
FIELDS = ("z500", "msl", "t850")
LATS = np.arange(90, -60.1, -2.5)
LONS = np.arange(0, 360, 2.5)
SHAPE = (len(LATS), len(LONS))
YOK = -128                                         # belgede değersiz nokta (yüksek dağ)
HARITA_M = 30                    # 500 hPa haritasının ilk renk sınırı (uygulama/anomali.js ile aynı), m
ESIK = 0.5                                         # sd; üye bazında "sapma var" sayılan sınır
KAR_VADESI = 11      # gün, hafta ortası. 11–17. günlerde desen uyumu 0,5'e, −8° uzaklığının becerisi sıfıra iniyor (araclar/harita_olcum.py)
EGILIM, BELIRGIN = 0.45, 0.60                      # üyelerin payı

GUNEY = -30.0                                      # belgede haritanın güney sınırı

# gösterge: (alan, [(işaret, (güney, kuzey, batı, doğu))], artı sapmanın anlamı)
BOX = {
    "azor": ("msl", [(1, (35, 45, -40, -10))], "Azor yükseği güçlü"),
    "avrupa": ("msl", [(1, (45, 55, -10, 20))], "Batı ve Orta Avrupa'da yüksek basınç"),
    "gronland": ("z500", [(1, (60, 75, -60, -20))], "Grönland bloğu"),
    "iskandinavya": ("z500", [(1, (55, 70, 10, 40))], "İskandinavya bloğu"),
    "izlanda": ("msl", [(1, (55, 65, -40, -10))], "İzlanda alçağı zayıf"),
    "sibirya": ("msl", [(1, (45, 60, 80, 110))], "Sibirya yükseği güçlü"),
    "sibirya_bati": ("msl", [(1, (45, 55, 40, 60))], "Sibirya yükseğinin batı ucu uzanmış"),
    "turkiye": ("z500", [(1, (35, 45, 20, 30))], "Türkiye–Balkan sırtı"),
    "soguk": ("t850", [(1, (40, 45, 20, 30))], "Balkanlar ve Marmara ılık"),
    "kuzeyli": ("msl", [(1, (40, 50, 10, 20)), (-1, (40, 50, 40, 50))], "Türkiye'ye kuzeyli akış"),
}


@lru_cache
def points() -> tuple:
    return tuple((float(a), float(b)) for a in LATS for b in LONS)


def to_unit(f: str, v):
    return v if f == "z500" else v / 100 if f == "msl" else v - 273.15


def harmonics(doy) -> np.ndarray:
    a = 2 * np.pi * np.asarray(doy, float)[:, None] / 365
    return np.concatenate([np.ones_like(a)] + [g(k * a) for k in (1, 2, 3) for g in (np.cos, np.sin)], axis=1)


@lru_cache
def _const() -> dict:
    with np.load(DATA) as z:
        return {k: z[k] for k in z.files}


def normal(f: str, days: list[date]) -> np.ndarray:
    c = _const()
    h = harmonics([min(d.timetuple().tm_yday, 365) for d in days])
    coef = c[f"normal_{f}"] * c[f"olcek_{f}"][:, None, None]
    return np.tensordot(h, coef, 1)


def box_weight(la, lo, box) -> np.ndarray:
    s, n, w, e = box
    x = (np.asarray(lo, float) + 180) % 360 - 180
    inside = ((np.asarray(la)[:, None] >= s) & (np.asarray(la)[:, None] <= n)) & ((x >= w) & (x <= e))[None, :]
    return inside * np.cos(np.radians(la))[:, None]


def index(field: np.ndarray, key: str, la=LATS, lo=LONS) -> np.ndarray:
    """field: [..., enlem, boylam] → [...]"""
    out = 0.0
    for sign, box in BOX[key][1]:
        w = box_weight(la, lo, box)
        out = out + sign * np.einsum("...ij,ij->...", field, w) / w.sum()
    return out


# --- haftalar ----------------------------------------------------------------------------

def weeks(today: date, days: int = 35) -> list[tuple[date, date]]:
    """Pazartesi–Pazar haftaları; içinde bulunulan haftanın kalanı en az 3 günse o da sayılır."""
    out, d = [], today
    while d + timedelta(days=4) <= today + timedelta(days=days):
        end = d + timedelta(days=6 - d.weekday())
        if (end - d).days >= 2:
            out.append((d, end))
        d = end + timedelta(days=1)
    return out[:6]


def member_weeks(t: np.ndarray, get, wk: list[tuple[date, date]], en_az: bool = False) -> list[tuple[list[date], np.ndarray] | None]:
    """Üye bazında haftalık ortalama; en_az: günlük ortalamaların en düşüğü. t: epoch saat; get(j): [üye, nokta] o anın alanı. Eksik hafta None."""
    day = [datetime.fromtimestamp(x * 3600, timezone.utc).date() for x in t]
    out = []
    for a, b in wk:
        ds = [a + timedelta(days=i) for i in range((b - a).days + 1)]
        have, tot = [], np.inf if en_az else 0.0
        for d in ds:
            ix = [j for j, x in enumerate(day) if x == d]
            if ix:
                gun = sum(get(j) for j in ix) / len(ix)
                tot = np.minimum(tot, gun) if en_az else tot + gun
                have.append(d)
        out.append((have, tot if en_az else tot / len(have)) if len(have) >= min(5, len(ds)) else None)
    return out


@lru_cache
def _soguk_gun() -> tuple[np.ndarray, np.ndarray]:
    """(fark [gün sayısı 3–7, ay, enlem, boylam] haritanın ızgarasında, İstanbul payı [gün sayısı, ay])"""
    with np.load(SOGUK_GUN) as z:
        a, pay = z["fark"] / 10, z["pay"].astype(float)
    a = np.concatenate([a, a[..., :1]], axis=-1)
    y, x = np.clip((80 - LATS) / 5, 0, 12), LONS / 10          # 80K'nin kuzeyi ve 20K'nin güneyi en yakın değeri alır
    j, i = np.minimum(y.astype(int), 11), np.minimum(x.astype(int), 35)
    u, v = (y - j)[:, None], (x - i)[None, :]
    al = lambda q, r: a[:, :, q][..., r]
    return (1 - u) * ((1 - v) * al(j, i) + v * al(j, i + 1)) + u * ((1 - v) * al(j + 1, i) + v * al(j + 1, i + 1)), pay


def en_soguk(days: list[date]) -> tuple[np.ndarray, float]:
    """Bu günlerin en soğuğunun olağan 850 hPa sıcaklığı [enlem, boylam] ve İstanbul'da en az bir günün ≤ −8°C olma sıklığı."""
    f, p = _soguk_gun()
    k, d = min(max(len(days), 3), 7) - 3, days[len(days) // 2]
    m = d.month - 1 + (d.day - 15.5) / 30.5                     # ay ortalarının arası doğrusal
    a, u = int(np.floor(m)), m - np.floor(m)
    ara = lambda x: (1 - u) * x[k, a % 12] + u * x[k, (a + 1) % 12]
    return normal("t850", days).mean(axis=0) + ara(f), float(ara(p))


def anomalies(cubes: dict[str, dict], wk: list[tuple[date, date]]) -> dict:
    """{alan: [hafta başına {model: dizi[üye, enlem, boylam]}]}. cubes: {model: {alan: member_weeks çıktısı}}"""
    c, out = _const(), {}
    for f in FIELDS:
        rows = []
        for i in range(len(wk)):
            r = {}
            for m, cube in cubes.items():
                x = cube[f][i]
                if x is not None:
                    base = normal(f, x[0]).mean(axis=0) + c[f"fark_{m}_{f}"]
                    r[m] = to_unit(f, x[1]).reshape(-1, *SHAPE) - base
            rows.append(r)
        out[f] = rows
    out["tmin"], out["model_gun"] = [], []                          # haftanın en soğuk günü: mutlak değer (NCEP seviyesinde) ve modelin gün sayısı
    for i in range(len(wk)):
        X = {m: cube["tmin"][i] for m, cube in cubes.items() if cube.get("tmin") and cube["tmin"][i] is not None}
        out["tmin"].append({m: x[1].reshape(-1, *SHAPE) - 273.15 - c[f"fark_{m}_t850"] for m, x in X.items()})
        out["model_gun"].append({m: x[0] for m, x in X.items()})
    # haftanın, çizilen bütün alan ve modellerde bulunan günleri
    ort = lambda i: [set(cube[f][i][0]) for cube in cubes.values() for f in FIELDS if cube[f][i] is not None]
    out["gunler"] = [sorted(set.intersection(*g)) if (g := ort(i)) else [] for i in range(len(wk))]
    return out


def _mean(models: dict[str, np.ndarray]) -> np.ndarray:
    return np.mean([a.mean(axis=0) for a in models.values()], axis=0)


def _share(models: dict[str, np.ndarray], fn) -> float:
    """Koşulu sağlayan üyelerin payı; modeller eşit ağırlıklı."""
    return float(np.mean([np.mean(fn(a)) for a in models.values()]))


# --- yorum -------------------------------------------------------------------------------

def _pct(p: float) -> str:
    return f"%{round(100 * p)}"


def _where(la: float, lo: float) -> str:
    if lo < -38:
        return "Atlantik'in ortasında"
    if lo < -20:
        return "Azor Adaları çevresinde" if 33 <= la <= 44 else "Azor Adaları'nın kuzeyinde" if la > 44 else "Azor Adaları'nın güneyinde"
    if la < 36:
        return "Kanarya Adaları–Fas açıklarında"
    if la <= 44:
        return "Portekiz açıklarında" if lo < -9 else "İspanya üzerinde"
    return "Biskay Körfezi ile Britanya arasında"


def azores(total: np.ndarray, norm: np.ndarray) -> dict:
    """Haftanın ortalama yer basıncında Azor yükseğinin merkezi ve olağan yeri."""
    w = box_weight(LATS, LONS, (25, 50, -55, -10)) > 0

    def peak(a):
        j, i = np.unravel_index(np.argmax(np.where(w, a, -np.inf)), a.shape)
        return float(LATS[j]), float((LONS[i] + 180) % 360 - 180), float(a[j, i]), not w[max(j - 1, 0):j + 2][:, [i - 1, i, (i + 1) % len(LONS)]].all()
    (la, lo, p, kenar), (nla, nlo, np_, _) = peak(total), peak(norm)
    # haritada Azor kutusunun hemen doğusunda (İspanya–Batı Akdeniz) daha güçlü ayrı bir merkez varsa metin de onu söyler
    v = np.where(box_weight(LATS, LONS, (25, 50, -7.5, 5)) > 0, total, -np.inf)
    j, i = np.unravel_index(np.argmax(v), v.shape)
    doruk = total[j, i] > p and total[j, i] >= total[j - 1:j + 2][:, [i - 1, i, (i + 1) % len(LONS)]].max()
    ek = {"dogu": [float(LATS[j]), float((LONS[i] + 180) % 360 - 180), round(float(total[j, i]))]} if doruk else {}
    return ek | {"lat": la, "lon": lo, "hpa": round(p), "nlat": nla, "nlon": nlo, "nhpa": round(np_), "kenar": kenar}     # kenar: en yüksek değer kutunun sınırında, merkez değil


def _shift(a: dict) -> str:
    dy, dx = a["lat"] - a["nlat"], (a["lon"] - a["nlon"]) * np.cos(np.radians(a["lat"]))
    if np.hypot(dx, dy) < 7:
        return "olağan yerine yakın"
    ns, ew = "kuzey" if dy > 0 else "güney", "doğu" if dx > 0 else "batı"
    ad = ns if abs(dy) > 2 * abs(dx) else ew if abs(dx) > 2 * abs(dy) else ns + ew
    return f"olağan yerinin {ad}sunda" if ad[-1] == "u" else f"olağan yerinin {ad}{'sında' if ad[-1] == 'ı' else 'inde'}"


def comment(an: dict, i: int, az: dict, ec_uyum: float | None, vade: float = 0) -> dict:
    """i. haftanın yorumu: {ozet, istanbul, yon, guven, maddeler: [{ad, t, d, p}]}. vade: hafta ortasına kalan gün."""
    uzak = vade > KAR_VADESI
    c = _const()
    sd = dict(zip(c["sd_ad"].tolist(), c["sd"].tolist()))
    z, up, dn = {}, {}, {}
    for k, (f, _, _) in BOX.items():
        ms = {m: index(a, k) / sd[k] for m, a in an[f][i].items()}
        z[k] = float(np.mean([v.mean() for v in ms.values()]))
        up[k], dn[k] = _share(ms, lambda v: v >= ESIK), _share(ms, lambda v: v <= -ESIK)
    kat = {k: v for k, v in zip(c["kat_ad"].tolist(), c["kat"].tolist())}

    def level(k):
        """(yön, güç): yön +1/−1/0; güç 'belirgin' | 'eğilim' | ''"""
        if abs(up[k] - dn[k]) < 1e-10:
            return (0, "", max(up[k], dn[k]))
        s = 1 if up[k] > dn[k] else -1
        p = max(up[k], dn[k])
        return (s, "belirgin" if p >= BELIRGIN else "eğilim", p) if p >= EGILIM else (0, "", p)

    def item(ad, k, plus, minus, none):
        s, g, p = level(k)
        if not s:
            return {"ad": ad, "t": none, "d": "·", "p": None}
        t = plus if s > 0 else minus
        lift = kat[f"{k}{'+' if s > 0 else '-'}"]
        etki = "+" if lift >= 1.2 else "−" if lift <= 0.8 else "·"
        return {"ad": ad, "t": t + ("." if g == "belirgin" else " (henüz yalnız eğilim)."), "d": etki, "p": round(p, 2), "kat": round(lift, 1)}

    # harita güveni: Avrupa–Atlantik'te üyelerin işarette uzlaşması
    m = _mean(an["z500"][i])
    agree = np.mean([np.mean(np.sign(a) == np.sign(m), axis=0) for a in an["z500"][i].values()], axis=0)
    w = box_weight(LATS, LONS, (30, 75, -60, 60))
    uz = float((agree * w).sum() / w.sum())
    guven = "yüksek" if uz >= 0.85 else "orta" if uz >= 0.70 else "düşük"
    yer = f"Merkezi {_where(az['lat'], az['lon'])}, {_shift(az)} ({az['hpa']} hPa)"
    if az.get("dogu") and "Merkezi" in yer:
        yer += f"; {_where(*az['dogu'][:2])} {az['dogu'][2]} hPa ile daha güçlü ikinci bir merkez var"
    sa, ga, pa = level("avrupa")
    sz = level("azor")[0]
    guc = {1: "normalden güçlü", -1: "normalden zayıf", 0: "normal güçte"}[sz]
    if guven == "düşük" or az.get("kenar"):
        yer = "Ortalamada yeri net seçilemiyor"
    if sa > 0:
        a_t = f"{yer}, {guc}. Avrupa'ya doğru uzanıyor: Batı ve Orta Avrupa'da basınç normalin üstünde"
    elif sa < 0:
        a_t = f"{yer}, {guc}. Avrupa'ya uzanamıyor: Batı ve Orta Avrupa'da alçak basınç hakim"
    else:
        a_t = f"{yer}, {guc}. Avrupa'ya doğru belirgin bir uzanma görünmüyor"
    lift = kat["avrupa+" if sa > 0 else "avrupa-"] if sa else 1.0
    rows = [{"ad": "Azor yükseği", "t": a_t + (" (henüz yalnız eğilim)." if ga == "eğilim" else "."), "d": "+" if lift >= 1.2 else "−" if lift <= 0.8 else "·",
             "p": round(pa, 2) if sa else None}]
    if sa:
        rows[0]["kat"] = round(lift, 1)
    rows += [
        item("İskandinavya", "iskandinavya", "Yüksek basınç bloğu kuruluyor", "Blok yok, alçak basınç hakim", "Blok işareti yok."),
        item("Grönland", "gronland", "Üzerinde blok var, Atlantik'in batılı akışı zayıflar", "Blok yok, batılı akış güçlü", "Blok işareti yok."),
        item("İzlanda alçağı", "izlanda", "Normalden zayıf", "Normalden derin, Avrupa'ya ılık batılı hava taşır", "Normaline yakın."),
        item("Sibirya yükseği", "sibirya", "Normalden güçlü", "Normalden zayıf", "Normaline yakın."),
    ]
    if level("sibirya_bati")[0] > 0:
        rows[-1]["t"] = rows[-1]["t"].rstrip(".") + "; batı ucu Karadeniz'in kuzeydoğusuna uzanıyor."
    st, sc = level("turkiye")[0], level("soguk")[0]
    rows.append(item("Türkiye ve Balkanlar", "turkiye", "Bölgesel 500 hPa yüksekliği normalin üzerinde", "Bölgesel 500 hPa yüksekliği normalin altında",
                     "Oluk ya da sırt belirgin değil."))
    # haritada 30 m'nin altı "belirgin değil" boyanır: metin de o zaman sırt ya da oluk var demez
    bm = float(index(m, "turkiye"))
    az_fark = bool(st) and abs(bm) < HARITA_M
    if az_fark:
        rows[-1]["t"] = rows[-1]["t"].rstrip(".") + f"; bölge ortalaması {'+' if bm > 0 else '−'}{abs(bm):.0f} m, haritada belirgin değil."
    rows[-1].update(z500_yon=int(st), t850_yon=int(sc), guc=level("turkiye")[1])
    rows[-1]["t"] += {1: " Balkanlar ve Marmara'nın ortalaması normalden ılık.", -1: " Balkanlar ve Marmara'nın ortalaması normalden soğuk.", 0: " Balkanlar ve Marmara'nın ortalama sıcaklığı normale yakın."}[sc]

    # İstanbul: her üyenin (oluk/sırt × soğuk/ılık) durumunun geçmişteki karlı hafta çarpanı, üyeler üzerinden ortalama
    tab = c["tablo"]
    cls = lambda v: np.where(v <= -ESIK, 0, np.where(v >= ESIK, 2, 1))
    carpan = float(np.mean([np.mean(tab[cls(index(an["z500"][i][m], "turkiye") / sd["turkiye"]),
                                        cls(index(an["t850"][i][m], "soguk") / sd["soguk"])]) for m in an["z500"][i]]))
    yon = "lehine" if carpan >= 1.2 else "aleyhine" if carpan <= 0.8 else "nötr"
    kx = f"{carpan:.1f}".replace(".", ",")
    var = {(-1, -1): "oluk ve soğuk hava birlikte", (-1, 0): "üzerimizde oluk var", (-1, 1): "oluk var ama hava ılık",
           (0, -1): "hava soğuk", (0, 0): "belirgin oluk ve soğuk hava yok", (0, 1): "hava ılık",
           (1, -1): "sırt var ama hava soğuk", (1, 0): "üzerimizde sırt var", (1, 1): "üzerimizde sırt var ve hava ılık"}[st, sc]
    if az_fark:
        var = f"500 hPa yüksekliği normalin biraz {'üzerinde' if st > 0 else 'altında'}" + {-1: ", hava soğuk", 0: "", 1: ", hava ılık"}[sc]
    ist = {"lehine": f"Kar lehine: {var}. Geçmişte böyle haftalarda kar, normalin {kx} katı sıklıktaydı.",
           "aleyhine": f"Kar aleyhine: {var}. Geçmişte böyle haftalarda kar, normalin {kx} katı sıklıktaydı.",
           "nötr": "Kar açısından belirsiz: üyelerin deseni ne belirgin destek ne de engel veriyor."}[yon]
    if uzak:                                           # desen gösterilir ama kar hükmü verilmez
        ist = ("Kar için hüküm vermek erken. " + {"lehine": f"Desen şimdilik lehte ({var})", "aleyhine": f"Desen şimdilik aleyhte ({var})",
               "nötr": "Desen de belirgin değil"}[yon] + ". Geçmiş tahminlerde iki haftadan sonrası, takvim normalinden daha iyi bilinemedi.")
        yon = "nötr"

    g_t = f"Avrupa–Atlantik'te üyelerin ortalama {_pct(uz)} kadarı aynı yönü gösteriyor (yazı tura %50 olurdu)."
    if guven == "düşük":
        g_t += " Bu haftanın haritası kesin bir tahmin değil, zayıf bir eğilimdir."
    g_t += " Bu, desenin güvenidir; kar olasılığı değildir."
    if ec_uyum is not None:
        g_t += (" ECMWF 46 günlük tahmini de benzer bir desen veriyor." if ec_uyum >= 0.5 else
                " ECMWF 46 günlük tahmini farklı bir desen veriyor; temkinli ol." if ec_uyum < 0.2 else
                " ECMWF 46 günlük tahminiyle kısmen örtüşüyor.")
    kesin, egilim = [], []                             # başlıkta eğilim, belirgin olandan ayrı söylenir
    for k, plus, minus in (("avrupa", "Azor yükseği Avrupa'ya uzanıyor", "Batı Avrupa alçak basınç altında"),
                           ("iskandinavya", "İskandinavya'da blok var", None), ("gronland", "Grönland'da blok var", None),
                           ("turkiye", *(f"Balkanlar ve batı Türkiye'de 500 hPa yüksekliği normalin biraz {y}" for y in ("üzerinde", "altında"))) if az_fark
                           else ("turkiye", "Balkanlar ve batı Türkiye'de sırt var", "Balkanlar ve batı Türkiye oluk altında"),
                           ("soguk", "Balkanlar ve Marmara ılık", "Balkanlar ve Marmara soğuk")):
        s, g, _ = level(k)
        t = plus if s > 0 else minus if s < 0 else None
        if t:
            (kesin if g == "belirgin" and guven != "düşük" and not uzak else egilim).append(t)
    kesin, egilim = kesin[:3], egilim[:max(0, 3 - len(kesin))]
    ozet = "; ".join([", ".join(kesin)] * bool(kesin) + [("zayıf eğilim: " if guven == "düşük" else "eğilim: ") + ", ".join(egilim)] * bool(egilim))
    ozet = ozet or "Belirgin bir desen yok"
    return {"ozet": ozet[0].upper() + ozet[1:], "istanbul": ist, "yon": yon, "carpan": round(carpan, 2), "uzlasma": round(uz, 2),
            "guven": guven, "guven_t": g_t, "maddeler": rows}


# --- belge -------------------------------------------------------------------------------

def centres(a: np.ndarray, f: str) -> list[list]:
    """Haritada adlandırılacak sapma merkezleri: [enlem, boylam, değer]; aynı işaretlilerin arası en az ~2500 km."""
    la, lo = np.radians(LATS)[:, None], np.radians(LONS)[None, :]
    use = (LATS >= -50) & (LATS <= 85)
    out = []
    if f != "z500":
        a = np.where(_const()["dag"], 0, a)
    floor = max({"z500": 25, "msl": 1.5, "t850": 1.0}[f], 0.25 * np.abs(a[use]).max())
    for s in (1, -1):
        b = np.where(use[:, None], a * s, -np.inf).copy()
        for _ in range(7):
            j, i = np.unravel_index(np.argmax(b), b.shape)
            if b[j, i] < floor:
                break
            near = a[max(j - 2, 0):j + 3][:, np.arange(i - 2, i + 3) % a.shape[1]] * s
            if b[j, i] >= near.max():                  # daha büyük bir merkezin yamacı değil, gerçek tepe/çukur
                out.append([float(LATS[j]), float((LONS[i] + 180) % 360 - 180), round(float(a[j, i]), 1)])
            cosd = np.sin(la) * np.sin(la[j]) + np.cos(la) * np.cos(la[j]) * np.cos(lo - lo[0, i])
            b[cosd > np.cos(0.40)] = -np.inf
    return out


def _b64(a: np.ndarray) -> str:
    return base64.b64encode(a.tobytes()).decode()


def ec46_msl(wk: list[tuple[date, date]], today: date) -> dict[int, np.ndarray]:
    """{hafta sırası: yer basıncı sapması [enlem, boylam]}; EC46 haftaları da Pazartesi–Pazar'dır."""
    from ..sources import om
    w, a = om.weekly_field("pressure_msl_anomaly", points(), today)
    return {i: a[:, w.index(s)].reshape(SHAPE) for i, (s, _) in enumerate(wk) if s in w and np.isfinite(a[:, w.index(s)]).all()}


def _ortanca(models: dict[str, np.ndarray]) -> np.ndarray:
    """Üyelerin ortancası; modeller eşit ağırlıklı."""
    if len(models) == 1:
        return np.median(next(iter(models.values())), axis=0)
    a = np.concatenate(list(models.values()))
    w = np.concatenate([np.full(len(x), 1 / len(x)) for x in models.values()])
    s = np.argsort(a, axis=0)
    k = (np.cumsum(w[s], axis=0) >= len(models) / 2 - 1e-9).argmax(axis=0)
    return np.take_along_axis(np.take_along_axis(a, s, 0), k[None], 0)[0]


def _yuzdelik(models: dict[str, np.ndarray], q: tuple[float, ...]) -> np.ndarray:
    """Üyelerin birleşik dağılımının yüzdelikleri; modeller eşit ağırlıklı. Modellerin yüzdeliklerini ortalamak, ayrıştıklarında hiçbir üyenin olmadığı bir aralık verir."""
    a = np.concatenate(list(models.values()))
    w = np.concatenate([np.full(len(x), 1 / len(x)) for x in models.values()])
    s = np.argsort(a)
    return np.interp(np.asarray(q) / 100, (np.cumsum(w[s]) - w[s] / 2) / w.sum(), a[s])


def soguk_gun(an: dict, i: int, tam: int) -> dict | None:
    """Haftanın en soğuk günü: İstanbul'da ≤ −8°C gören üyelerin payı, olağanı ve ortancanın olağandan farkı (haritada çizilen)."""
    U = (an.get("tmin") or {}) and an["tmin"][i]
    if not U:
        return None
    G = an["model_gun"][i]
    n = max(len(G[m]) for m in U)
    U = {m: a for m, a in U.items() if len(G[m]) == n}         # haftanın daha az gününü gören model en soğuk günü kaçırabilir
    gun = G[next(iter(U))]
    nrm, olagan = en_soguk(gun)
    v = [akis.at(a, MAIN_POINT.lat, MAIN_POINT.lon) for a in U.values()]
    return {"p": round(float(np.mean([np.mean(x <= T850_COLD) for x in v])), 3), "olagan": round(olagan, 3), "uye": sum(len(x) for x in v),
            "gun": [n, tam], "alan": _ortanca(U), "normal": nrm}


@lru_cache
def _kayma() -> tuple[np.ndarray, np.ndarray]:
    """GEFS'in uzak vadede en soğuk günü ne kadar soğuk gösterdiği: (vadeler, kayma [vade, harita ızgarası]); araclar/eksi8_olcum.py."""
    with np.load(EKSI8) as z:
        v, a = z["vade"].astype(float), z["kayma"] / 10
    a = np.concatenate([a, a[..., :1]], axis=-1)
    y, x = np.clip((80 - LATS) / 5, 0, 12), np.arange(0, 360, 2.5) / 10
    j, i = np.minimum(y.astype(int), 11), x.astype(int)
    f, g = (y - j)[:, None], (x - i)[None, :]
    al = lambda q, k: a[:, q][..., k]
    return v, (1 - f) * ((1 - g) * al(j, i) + g * al(j, i + 1)) + f * ((1 - g) * al(j + 1, i) + g * al(j + 1, i + 1))


def kar_sogugu(an: dict, i: int, vade: float, nrm: np.ndarray) -> dict | None:
    """Uzak hafta: haftanın en soğuk gününde −8°C ve altını gören üyelerin payı, 80–20K. 2020–2025'te söylenen pay kadar gerçekleşti."""
    U = (an.get("tmin") or {}) and an["tmin"][i]
    if not U:
        return None
    if G := an.get("model_gun"):                              # haftanın daha az gününü gören model en soğuk günü kaçırabilir
        U = {m: a for m, a in U.items() if len(G[i][m]) == max(len(G[i][q]) for q in U)}
    v, K = _kayma()
    k = np.array([np.interp(vade, v, K[:, a, b]) for a, b in np.ndindex(*SHAPE)]).reshape(SHAPE)
    p = np.mean([ndtr((T850_COLD - (a - (k if m == "gfs05" else 0))) / YUMUSAK).mean(axis=0) for m, a in U.items()], axis=0)
    q = (LATS <= 80) & (LATS >= 20)
    # −8 sınırının (üyelerin yarısı) Doğu Avrupa'da, 15–45D, olağan yerinden ne kadar kuzeyde olduğu
    la = np.arange(35, 75.1, .25)
    ilk = lambda x, e: np.array([(lambda w: w[0] if len(w) else 75.)(la[np.interp(la, LATS[::-1], x[::-1, j]) >= e]) for j in np.where((LONS >= 15) & (LONS <= 45))[0]])
    kuzey = float(np.mean(ilk(p, .5) - ilk(-nrm, -T850_COLD)))
    return {"d": _b64(np.rint(100 * p[q]).astype("uint8")), "ist": round(float(akis.at(p, MAIN_POINT.lat, MAIN_POINT.lon)), 3), "kuzey": round(kuzey * 111)}


def istanbul850(an: dict, i: int, n: dict) -> dict:
    """İstanbul'da haftanın ortalama 850 hPa sıcaklığı: ortalama, normali ve üyelerin %80'inin aralığı."""
    nk = float(akis.at(n["t850"], MAIN_POINT.lat, MAIN_POINT.lon))
    U = {m: nk + akis.at(a, MAIN_POINT.lat, MAIN_POINT.lon) for m, a in an["t850"][i].items()}
    q, ort = _yuzdelik(U, (10, 90)), float(np.mean([u.mean() for u in U.values()]))
    return {"ort": round(ort, 1), "fark": round(ort - nk, 1), "normal": round(nk, 1), "alt": round(float(q[0]), 1), "ust": round(float(q[1]), 1)}


def harita_kod(a: np.ndarray, carp: float, dag=None) -> str:
    """Küçük sonlu model değerleri. Eksik hücre -32768 ile kodlanır."""
    v = np.rint(np.asarray(a, float) * carp)
    valid = np.isfinite(v) & (np.abs(v) <= 32767)
    if dag is not None:
        valid &= ~np.asarray(dag, bool)
    return _b64(np.where(valid, v, -32768).astype("<i2"))


def sapma_kod(a: np.ndarray, dag: np.ndarray) -> dict:
    """Sapma, int8; adım ("k") haftanın en büyük sapmasına göre 0,05–0,2 arasıdır: kaba adım zayıf eğimde haritada dikdörtgen lekeler bırakır."""
    ok = np.isfinite(a) & ~np.asarray(dag, bool)
    k = float(np.clip(np.ceil(np.abs(a[ok]).max(initial=0) / 127 * 100) / 100, 0.05, 0.2))
    v = np.rint(np.where(ok, a, 0) / k).clip(-127, 127).astype("int8")
    v[~ok] = YOK
    return {"d": _b64(v), "k": k}


def basinc_kod(p: np.ndarray, dag: np.ndarray) -> str:
    """Merkezlerle aynı mutlak basınç, 0,1 hPa, little-endian uint16. Sıfır veri yok."""
    valid = np.isfinite(p) & ~np.asarray(dag, bool) & (p > 0) & (p < 6553)
    return _b64(np.rint(np.where(valid, p, 0.0) * 10).astype("<u2"))


def katmanlar(an: dict, i: int, n: dict, mean: dict) -> dict:
    """Haritanın okunur katmanları: basınç merkezleri, İstanbul'un 850 hPa özeti ve Türkiye'ye gelen hava."""
    top = {f: n[f] + mean[f] for f in FIELDS}
    u, v = akis.ruzgar(top["msl"], top["t850"])
    uye = [akis.ruzgar(n["msl"] + an["msl"][i][m], n["t850"] + an["t850"][i][m]) for m in an["msl"][i]]
    g = akis.gelen(uye, u, v, top["t850"], n["t850"])
    g.pop("iz", None)
    return {"basinc": akis.merkezler(top["msl"], _const()["dag"]), "ist850": istanbul850(an, i, n), "gelen": {**g, "t": akis.gelen_cumle(g)}}


def document(an: dict, wk: list[tuple[date, date]], ec46: dict[int, np.ndarray], today: date | None = None) -> dict:
    out, today = [], today or wk[0][0]
    eu = box_weight(LATS, LONS, (30, 75, -60, 60))
    kuzey = LATS >= GUNEY
    for i, (a, b) in enumerate(wk):
        if not all(an[f][i] for f in FIELDS):
            continue
        mean = {f: _mean(an[f][i]) for f in FIELDS}
        uyum = None
        if i in ec46:
            x, y = mean["msl"], ec46[i]
            cx, cy = x - (x * eu).sum() / eu.sum(), y - (y * eu).sum() / eu.sum()
            uyum = float((cx * cy * eu).sum() / np.sqrt((cx ** 2 * eu).sum() * (cy ** 2 * eu).sum()))
            if len(an["msl"][i]) == 1:                 # ECMWF üyeleri bitince yer basıncında 46 günlük tahmin de sayılır
                mean["msl"] = (x + y) / 2
        tam = [a + timedelta(days=k) for k in range((b - a).days + 1)]
        var = (an.get("gunler") or [None] * len(wk))[i] or tam            # normal, çizilen günlerin normalidir
        nrm = {f: normal(f, var).mean(axis=0) for f in FIELDS}
        vade = ((a - today).days + (b - today).days) / 2
        sg = soguk_gun(an, i, len(tam))
        az = azores(nrm["msl"] + mean["msl"], nrm["msl"])
        rec = {"start": a.isoformat(), "end": b.isoformat(), "kapsam": [len(var), len(tam)], "erken": vade > KAR_VADESI, "vade": vade, "modeller": sorted(an["z500"][i]), "azor": az, "alan": {},
               "ec46": round(uyum, 2) if uyum is not None else None, "yorum": comment(an, i, az, uyum, vade),
               **katmanlar(an, i, nrm, mean),
               "yon": soguk_yon.hafta(an["t850"][i], an["msl"][i], nrm["t850"], nrm["msl"], vade)}
        if rec["erken"]:                                   # uzak haftanın dört haritası aynı ölçütle boyanır
            rec["eg"] = egilim.hafta(an, i, vade)
        if sg:
            rec["soguk"] = {k: sg[k] for k in ("p", "olagan", "uye", "gun")}
            if rec["erken"] and (k8 := kar_sogugu(an, i, vade, sg["normal"])):
                rec["kar8"], rec["soguk"]["p"] = k8, k8["ist"]          # kart, çubuk ve harita aynı payı söyler
            if not rec["erken"]:
                rec["alan"]["tmin"] = {"t10": harita_kod(sg["alan"][LATS >= 0], 10, _const()["dag"][LATS >= 0])}
        if not rec["erken"]:                               # uzak hafta "kar8", "eg" ve "yon"dan çizilir; dağ maskesi belgede bir kez durur
            rec["alan"]["t850"] = sapma_kod(mean["t850"][kuzey], _const()["dag"][kuzey])
            rec["alan"]["z500"] = {"f1": harita_kod(mean["z500"][kuzey], 1), "z1": harita_kod((nrm["z500"] + mean["z500"])[kuzey], 1)}
            rec["alan"]["msl"] = {"hpa10": basinc_kod((nrm["msl"] + mean["msl"])[kuzey], _const()["dag"][kuzey])}
        out.append(rec)
    if not out:
        raise FetchError("haftalık anomali: tam kapsanan hafta yok")
    return {"generated": now_local().isoformat(timespec="minutes"), "grid": {"lat0": 90, "lon0": 0, "d": 2.5, "ny": int(kuzey.sum()), "nx": SHAPE[1]},
            "yon_bolge": [[b[0], b[1], *b[4]] for b in soguk_yon.BOLGE], "weeks": out,
            "dag": _b64(np.packbits(_const()["dag"][kuzey]))}


def build(today: date) -> dict:
    from ..sources import arsiv
    cubes, wk, errs = {}, None, []
    for m in arsiv.MODELS:
        try:
            wk, cubes[m] = arsiv.weekly(m)
        except FetchError as e:
            errs.append(str(e))
    if "gfs05" not in cubes:
        raise FetchError("; ".join(errs) or "GEFS yok")
    try:
        ec = ec46_msl(wk, today)
    except FetchError:
        ec = {}
    return document(anomalies(cubes, wk), wk, ec, today)
