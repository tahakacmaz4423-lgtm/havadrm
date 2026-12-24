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

from ..config import MAIN_POINT, T850_COLD, now_local
from ..net import FetchError
from . import akis, soguk_yon

DATA = Path(__file__).resolve().parents[1] / "data" / "iklim.npz"
FIELDS = ("z500", "msl", "t850")
LATS = np.arange(90, -60.1, -2.5)
LONS = np.arange(0, 360, 2.5)
SHAPE = (len(LATS), len(LONS))
SCALE = {"z500": 4.0, "msl": 0.3, "t850": 0.2}     # belgede bir birimin karşılığı: m, hPa, °C
YOK = -128                                         # belgede değersiz nokta (yüksek dağ)
ESIK = 0.5                                         # sd; üye bazında "sapma var" sayılan sınır
KAR_VADESI = 14      # gün; GEFS'in 2000–2019 eski tahminlerinde haftalık kar becerisi bundan sonra sıfıra iniyor
EGILIM, BELIRGIN = 0.45, 0.60                      # üyelerin payı

GUNEY = -30.0                                      # belgede haritanın güney sınırı
NORMAL_KOD = {"z500": (5400.0, 5.0), "msl": (1010.0, 0.5), "t850": (-10.0, 0.5)}   # kuzey yarıküre normali: (sıfır, adım), 5° ızgara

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


def member_weeks(t: np.ndarray, get, wk: list[tuple[date, date]]) -> list[tuple[list[date], np.ndarray] | None]:
    """Üye bazında haftalık ortalama. t: epoch saat; get(j): [üye, nokta] o anın alanı. Eksik hafta None."""
    day = [datetime.fromtimestamp(x * 3600, timezone.utc).date() for x in t]
    out = []
    for a, b in wk:
        ds = [a + timedelta(days=i) for i in range((b - a).days + 1)]
        have, tot = [], 0.0
        for d in ds:
            ix = [j for j, x in enumerate(day) if x == d]
            if ix:
                tot = tot + sum(get(j) for j in ix) / len(ix)
                have.append(d)
        out.append((have, tot / len(have)) if len(have) >= min(5, len(ds)) else None)
    return out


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
    w = box_weight(LATS, LONS, (25, 50, -55, -7.5)) > 0

    def peak(a):
        j, i = np.unravel_index(np.argmax(np.where(w, a, -np.inf)), a.shape)
        return float(LATS[j]), float((LONS[i] + 180) % 360 - 180), float(a[j, i])
    (la, lo, p), (nla, nlo, np_) = peak(total), peak(norm)
    return {"lat": la, "lon": lo, "hpa": round(p), "nlat": nla, "nlon": nlo, "nhpa": round(np_)}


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
        s = 1 if up[k] >= dn[k] else -1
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
    sa, ga, pa = level("avrupa")
    sz = level("azor")[0]
    guc = {1: "normalden güçlü", -1: "normalden zayıf", 0: "normal güçte"}[sz]
    if guven == "düşük":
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
    rows.append(item("Türkiye ve Balkanlar", "turkiye", "Üzerimizde sırt var, hava sakin ve kuru olur", "Üzerimize oluk yerleşiyor, yağış ve soğuk hava için uygun",
                     "Oluk ya da sırt belirgin değil."))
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
    ist = {"lehine": f"Kar lehine: {var}. Geçmişte böyle haftalarda kar, normalin {kx} katı sıklıktaydı.",
           "aleyhine": f"Kar aleyhine: {var}. Geçmişte böyle haftalarda kar, normalin {kx} katı sıklıktaydı.",
           "nötr": "Kar açısından belirsiz: üyelerin deseni ne belirgin destek ne de engel veriyor."}[yon]
    if uzak:                                           # desen gösterilir ama kar hükmü verilmez
        ist = ("Kar için hüküm vermek erken. " + {"lehine": f"Desen şimdilik lehte ({var})", "aleyhine": f"Desen şimdilik aleyhte ({var})",
               "nötr": "Desen de belirgin değil"}[yon] + ". Geçmiş tahminlerde 14. günden sonrası, takvim normalinden daha iyi bilinemedi.")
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
                           ("turkiye", "Türkiye'de sırt var", "Türkiye oluk altında"),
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


def normal_kod(n: dict[str, np.ndarray]) -> dict[str, str]:
    """Haftanın normali, 0–90° K, 5° ızgara, int8; uygulama gerçek değeri (normal + sapma) bununla çizer."""
    return {f: _b64(np.clip(np.rint((n[f][:37:2, ::2] - z) / a), -127, 127).astype("int8")) for f, (z, a) in NORMAL_KOD.items()}


def istanbul850(an: dict, i: int, n: dict) -> dict:
    """İstanbul'da haftanın ortalama 850 hPa sıcaklığı: ortalama, normali, üyelerin %80'inin aralığı ve −8°C altındaki pay."""
    nk = float(akis.at(n["t850"], MAIN_POINT.lat, MAIN_POINT.lon))
    U = [nk + akis.at(a, MAIN_POINT.lat, MAIN_POINT.lon) for a in an["t850"][i].values()]
    q = np.mean([np.percentile(u, (10, 90)) for u in U], axis=0)
    return {"ort": round(float(np.mean([u.mean() for u in U])), 1), "normal": round(nk, 1), "alt": round(float(q[0]), 1), "ust": round(float(q[1]), 1),
            "p8": round(float(np.mean([np.mean(u <= T850_COLD) for u in U])), 3)}


def katmanlar(an: dict, i: int, n: dict, mean: dict) -> dict:
    """Haritanın okunur katmanları: sırt/oluk eksenleri, basınç merkezleri, akış okları ve Türkiye'ye gelen hava."""
    top = {f: n[f] + mean[f] for f in FIELDS}
    u, v = akis.ruzgar(top["msl"], top["t850"])
    uye = [akis.ruzgar(n["msl"] + an["msl"][i][m], n["t850"] + an["t850"][i][m]) for m in an["msl"][i]]
    g = akis.gelen(uye, u, v, top["t850"], n["t850"])
    iz = g.pop("iz", None)
    return {"eksen": akis.eksenler(top["z500"], mean["z500"]), "basinc": akis.merkezler(top["msl"], _const()["dag"]),
            "ok": akis.oklar(u, v, top["t850"], _const()["dag"], iz), "ist850": istanbul850(an, i, n), "gelen": {**g, "t": akis.gelen_cumle(g)}}


def document(an: dict, wk: list[tuple[date, date]], ec46: dict[int, np.ndarray], today: date | None = None) -> dict:
    out, today = [], today or wk[0][0]
    eu = box_weight(LATS, LONS, (30, 75, -60, 60))
    kuzey = LATS >= GUNEY
    normaller = []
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
        normaller.append(normal_kod(nrm))
        az = azores(nrm["msl"] + mean["msl"], nrm["msl"])
        rec = {"start": a.isoformat(), "end": b.isoformat(), "kapsam": [len(var), len(tam)], "modeller": sorted(an["z500"][i]), "azor": az, "alan": {},
               "ec46": round(uyum, 2) if uyum is not None else None, "yorum": comment(an, i, az, uyum, ((a - today).days + (b - today).days) / 2),
               **katmanlar(an, i, nrm, mean),
               "yon": soguk_yon.hafta(an["t850"][i], an["msl"][i], nrm["t850"], nrm["msl"], ((a - today).days + (b - today).days) / 2)}
        for f in FIELDS:
            m = _mean(an[f][i])
            agree = np.mean([np.mean(np.sign(x) == np.sign(m), axis=0) for x in an[f][i].values()], axis=0)
            if f == "msl" and i in ec46 and len(an["msl"][i]) == 1:                      # çizilen alan iki kaynağın karışımı: yönde ayrışıyorlarsa zayıf sayılır
                agree = np.where(np.sign(m) == np.sign(ec46[i]), agree, 0.0)
            v = np.clip(np.rint(mean[f] / SCALE[f]), -127, 127).astype("int8")
            if f != "z500":
                v[_const()["dag"]] = YOK
            rec["alan"][f] = {"d": _b64(v[kuzey]),
                              "uz": _b64(np.packbits(agree[kuzey][::2, ::2] >= 0.75)), "merkez": centres(mean[f], f)}
        out.append(rec)
    if not out:
        raise FetchError("haftalık anomali: tam kapsanan hafta yok")
    return {"generated": now_local().isoformat(timespec="minutes"), "grid": {"lat0": 90, "lon0": 0, "d": 2.5, "ny": int(kuzey.sum()), "nx": SHAPE[1]},
            "olcek": SCALE, "yon_bolge": [[b[0], b[1], *b[4]] for b in soguk_yon.BOLGE], "weeks": out,
            "normal": {"kod": {f: list(k) for f, k in NORMAL_KOD.items()}, "ilk": normaller[0], "son": normaller[-1]}}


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
