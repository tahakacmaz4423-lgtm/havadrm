"""Soğuk hava geçişi: uygulamadaki tek hesap. Günlük, haftalık, erken takip ve "Soğuğun yolu" bölümleri buradan okur.

Geçiş: aynı model üyesinde, aynı noktada ve aynı saatte 850 hPa sıcaklığı eşiğin altında, rüzgâr kuzeyli kesimden ve en az 5 m/s.
Soğuğun taşınması sıcaklıkla rüzgârın aynı andaki çarpımıdır (−V·∇T). Günün en düşük sıcaklığı bir saatten, ortalama yönü bütün
günden alınırsa güneyli rüzgârdaki soğuk ile soğuk gittikten sonra dönen kuzeyli rüzgâr "geçiş" sanılır.

İki kapı ayrı izlenir: Balkan (44,5°K 26°D) ve Kırım (46°K 34°D). Ulaşma ayrı sorudur: aynı üyede, geçiş saatinden 6–48 saat sonra
İstanbul'da 850 hPa ≤ −8 °C. İki nokta arası 500–800 km'dir; 5–25 m/s'lik akış bunu kabaca bu sürede alır.

Eksik veri oy değildir: dört saati tam olmayan üye sayılmaz; 48 saatlik penceresi tamamlanmayan günün ulaşması None kalır.
Üye numarası yalnız kendi koşusunda aynı üyedir: geçiş ile sonraki 48 saatin hepsi aynı ve bilinen koşudan değilse o bağ kurulmaz, nedeni yazılır (`neden`).
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from ..config import T850_COLD
from .thermo import in_sector

NE_T850 = -10.0
NE_SECTOR = (330.0, 100.0)   # K → D
NW_T850 = -8.0
NW_SECTOR = (290.0, 40.0)    # KB → KD
IST_T850 = T850_COLD
ANK_T850 = -12.0
SH_WEST_STRONG = 1035.0
MIN_RUZGAR = 5.0             # m/s
ADIM = timedelta(hours=6)
PENCERE = 8                  # geçişten sonraki adım sayısı: 6, 12, …, 48 saat
KAPSAM = 0.8                 # günün sayılması için gereken geçerli üye payı
KAPI = {"nw": ("balkan", NW_T850, NW_SECTOR), "ne": ("kirim", NE_T850, NE_SECTOR)}
T, YON, HIZ, MSL = "temperature_850hPa", "wind_direction_850hPa", "wind_speed_850hPa", "pressure_msl"


def kosu_kodu(kayitlar: list[dict], n: int) -> np.ndarray:
    """[an]: aynı koşudan gelen anlar aynı sayı, bilinmeyen −1. Kayıtların anında koşuları farklıysa o an bilinmiyordur.

    Köken alanını hiç taşımayan seri (elle kurulan sınama verisi) tek parça sayılır; yükleyiciler alanı her zaman yazar, bilmediğinde None yazar."""
    L = [r["kosu"] for r in kayitlar if r.get("kosu") is not None]
    if not L:
        return np.zeros(n, int)
    if len(L) != len(kayitlar):
        return np.full(n, -1)
    ad: dict[str, int] = {}
    return np.array([ad.setdefault(x[0], len(ad)) if x[0] is not None and len(set(x)) == 1 else -1 for x in zip(*L)])


def _ayni(kod: np.ndarray) -> np.ndarray:
    """[an]: bu an ile sonraki 6–48 saat aynı ve bilinen koşudan mı."""
    out = np.zeros(len(kod), bool)
    for i in range(len(kod) - PENCERE):
        out[i] = kod[i] >= 0 and (kod[i:i + PENCERE + 1] == kod[i]).all()
    return out


def _sonra(x: np.ndarray, how) -> np.ndarray:
    """[üye, an]: her andan 6–48 saat sonrasının özeti; penceresi veri dışına taşan an False."""
    out = np.zeros(x.shape, bool)
    if x.shape[1] > PENCERE:
        out[:, :-PENCERE] = how(np.lib.stride_tricks.sliding_window_view(x[:, 1:], PENCERE, axis=1), axis=2)
    return out


def anlar(pts: dict) -> dict | None:
    """Üye ve an çözünürlüğünde geçiş: {"times", "ne", "nw", "tam", "ist", "tam_ist", …}, diziler [üye, an]. Saatler düzenli değilse None."""
    try:
        ts, sekil = pts["istanbul"]["times"], pts["istanbul"]["data"][T].shape
        if any(b - a != ADIM for a, b in zip(ts, ts[1:])) or any(pts[k]["times"] != ts for k in ("balkan", "kirim")):
            return None
        out = {"times": ts, "tam": np.ones(sekil, bool), "kosu": kosu_kodu([pts[k] for k in ("istanbul", "balkan", "kirim")], len(ts))}
        for ad, (nokta, sinir, kesim) in KAPI.items():
            t, yon, hiz = (pts[nokta]["data"][k] for k in (T, YON, HIZ))
            out[ad] = (t <= sinir) & in_sector(yon, kesim) & (hiz >= MIN_RUZGAR)
            out["tam"] &= np.isfinite(t) & np.isfinite(yon) & np.isfinite(hiz) & (hiz >= 0)
    except (KeyError, ValueError):
        return None

    def oteki(nokta, alan):                       # Ankara ve Sibirya yan bilgidir; yoksa yalnız kendi payları None olur
        r = pts.get(nokta)
        x = r["data"].get(alan) if r and r["times"] == ts else None
        return x if x is not None and x.shape == sekil else np.full(sekil, np.nan)
    ist, ank, sib = pts["istanbul"]["data"][T], oteki("ankara", T), oteki("sh_bati", MSL)
    out |= {"ist": ist <= IST_T850, "tam_ist": np.isfinite(ist), "ank": ank <= ANK_T850, "tam_ank": np.isfinite(ank),
            "sib": sib >= SH_WEST_STRONG, "tam_sib": np.isfinite(sib)}
    return out


def scan(pts: dict) -> dict[date, dict]:
    """{gün: üye payları}. gate/ne/nw: geçiş var; both/ne_ist/nw_ist: geçişten 6–48 saat sonra İstanbul soğuk; tr: İstanbul ya da Ankara."""
    a = anlar(pts)
    if a is None:
        return {}
    gunler: dict[date, list[int]] = {}
    for i, t in enumerate(a["times"]):
        gunler.setdefault(t.date(), []).append(i)
    tr, tam_tr = a["ist"] | a["ank"], a["tam_ist"] & a["tam_ank"]
    ulas, pencere = _sonra(a["ist"], np.any), _sonra(a["tam_ist"], np.all)
    ulas_tr, pencere_tr = _sonra(tr, np.any), _sonra(tam_tr, np.all)
    ayni = _ayni(a["kosu"])
    pencere, pencere_tr = pencere & ayni, pencere_tr & ayni
    kapi = a["ne"] | a["nw"]
    out = {}

    def neden(ix):
        """Ulaşma ölçülemediyse nedeni; koşu değişimi veri eksiğiyle karıştırılmaz."""
        if ix[-1] + PENCERE >= len(ts):
            return "sonraki 48 saat tahminin sonunu aşıyor"
        k = a["kosu"][ix[0]:ix[-1] + PENCERE + 1]
        return "koşu başlangıcı bilinmiyor" if (k < 0).any() else "geçiş ile sonraki 48 saat ayrı koşulardan" if not ayni[ix].all() else "geçerli üye yetersiz"
    ts = a["times"]
    for d, ix in gunler.items():
        def pay(olay, tam):
            """Dört anı da geçerli üyeler içinde olayın görüldüğü pay; geçerli üye %80'den azsa None."""
            ok = tam[:, ix].all(1)
            return float(olay[ok][:, ix].any(1).mean()) if ok.any() and ok.mean() >= KAPSAM else None
        if len(ix) != 4 or pay(kapi, a["tam"]) is None:
            continue
        tam, son = a["tam"], a["tam"] & pencere
        out[d] = {"gate": pay(kapi, tam), "ne": pay(a["ne"], tam), "nw": pay(a["nw"], tam),
                  "siberian": pay(a["ne"] & a["sib"], tam & a["tam_sib"]),
                  "both": pay(kapi & ulas, son), "ne_ist": pay(a["ne"] & ulas, son), "nw_ist": pay(a["nw"] & ulas, son),
                  "tr": pay(kapi & ulas_tr, tam & pencere_tr),
                  "ist": pay(a["ist"], a["tam_ist"]), "tr_cold": pay(tr, tam_tr),
                  "n": int(tam[:, ix].all(1).sum()), "n_ulas": int(son[:, ix].all(1).sum()), "uye": int(tam.shape[0])}
        out[d]["neden"] = neden(ix) if out[d]["both"] is None else ""
    return out


def baglanti(pts: dict) -> dict[date, dict]:
    """Üye üye geçiş ve bağlandığı gün: {geçiş günü: {gecerli, nw, ne: [üye], ist_tam: [üye], hedef: {gün: {nw, ne: [üye]}}, hedef_tam: {gün: [üye]}}}.

    hedef: o üyede geçiş saatinden 6–48 saat sonra İstanbul'da 850 hPa ≤ −8 °C olan günler. `scan` ile aynı saatlerden okunur; yalnız deneysel analiz kullanır.
    Hedef an geçişle aynı koşudan değilse bağ yazılmaz. hedef_tam: o günün İstanbul verisi aynı koşudan ve tam olan üyeler; olmayan günde "ulaşmadı" denmez."""
    a = anlar(pts)
    if a is None:
        return {}
    gun = [t.date() for t in a["times"]]
    yer = {d: [i for i, x in enumerate(gun) if x == d] for d in dict.fromkeys(gun)}
    out = {}
    for d, ix in yer.items():
        if len(ix) != 4:
            continue
        ok = a["tam"][:, ix].all(1)
        r = {"gecerli": ok, "ist_tam": a["tam_ist"][:, ix].all(1), "nw": a["nw"][:, ix].any(1) & ok, "ne": a["ne"][:, ix].any(1) & ok, "hedef": {}, "hedef_tam": {}}
        kod = a["kosu"]
        for h in (d, d + timedelta(1), d + timedelta(2)):
            if len(jx := yer.get(h, [])) == 4 and (kod[jx] >= 0).all() and len(set(kod[ix]) | set(kod[jx])) == 1:
                r["hedef_tam"][h] = a["tam_ist"][:, jx].all(1)
        for i in ix:
            for j in range(i + 1, min(i + PENCERE, len(gun) - 1) + 1):
                if kod[i] < 0 or kod[j] != kod[i]:
                    continue
                for k in ("nw", "ne"):
                    x = a[k][:, i] & a["ist"][:, j] & ok
                    if x.any():
                        h = r["hedef"].setdefault(gun[j], {"nw": np.zeros(len(ok), bool), "ne": np.zeros(len(ok), bool)})
                        h[k] |= x
        out[d] = r
    return out
