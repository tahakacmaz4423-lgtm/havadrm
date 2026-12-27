"""Uzak vadede hareketlilik: hangi haftada hava düzeni olağanından ayrılmaya başlıyor, güçleniyor mu?

"O gün kar yağacak" demez; "o haftaya gözünü dik" der. Sekiz büyük ölçekli düzenin (blok, soğuk, oluk, kuzeyli akış…) haftalık
sapması GEFS'in 35 günlük üyelerinden alınır, eski tahminlerdeki dağılımının üst %20'sine (1 puan) ya da %10'una (2 puan)
girenler sayılır. Bugünkü, 3 gün ve 7 gün önceki koşular aynı hafta için karşılaştırılır. İkinci görüş ECMWF 46 günlük tahminidir.

Eşikler `araclar/hareket_olcum.py` ile 2000–2019'dan (257 eski tahmin) alındı, `araclar/hareket_sinav.py` ile o ölçüme girmeyen
2020–2026 kışlarının 78 gerçek tahmininde sınandı; sıklıklar ikisinin birleşimidir (data/hareket.json). Sonuç:
8–14. gün: tek tek düzenler olağanının 2–3 katı sıklıkta kuruluyor; kar yalnız puan 6 ve üstünde belirgin artıyor
(37 hafta; bunların yalnız 4'ü sınavdan, 2'sinde kar yağdı).
15–21. gün: düzenler olağanının yaklaşık 1,5 katı; karı söylemiyor. Sonrası: ilk ölçümde seçilen işaretler sınavda tutmadı;
puan gösterilir ama hüküm verilmez.
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from ..config import simdi
from ..net import FetchError
from .. import kaynak
from ..sources import arsiv
from .commentary import _aralik, pct

UYE = 31
ONCEKI = (3, 7)                    # karşılaştırılan eski koşular (gün)
YAKIN, ORTA = 14.5, 21.5           # haftanın ortasına kalan gün: işe yarar | zayıf | yalnız izleme
AD = {"balkan": ("Balkanlarda soğuk", "İstanbul'un soğuğu buradan girer"), "oluk": ("Türkiye üzerinde oluk", "500 hPa seviyesinde bölgesel alçak yükseklik"),
      "ncp": ("Kuzeyli akış", "havayı kuzeyden Türkiye'ye taşır"), "rusya": ("Batı Rusya'da soğuk", "Karadeniz'in kuzeyinde soğuk deposu"),
      "blok": ("İskandinavya bloğu", "batılı ılık akışı keser"), "ural": ("Ural bloğu", "Sibirya soğuğunu batıya iter"),
      "sirt": ("Britanya sırtı", "doğusundan soğuğu güneye indirir"), "gronland": ("Grönland bloğu", "Atlantik akışını bozar, soğuk önce Avrupa'ya iner")}
EC = {"balkan": "balkan", "rusya": "rusya", "ncp": "ncp", "sirt": "sirt"}      # EC46 haftalık göstergeleriyle karşılığı olanlar


@lru_cache
def tablo() -> dict:
    return json.loads((Path(__file__).resolve().parents[1] / "data" / "hareket.json").read_text())


@lru_cache
def noktalar() -> tuple:
    return tuple(sorted({(float(a), float(b)) for s in tablo()["isaret"].values() for _, p in s["terim"] for a, b in p}))


def _is(job):
    """Alt süreç: (koşu, adım, üye) dosyalarından z500 ve t850 değerleri."""
    run, liste = job
    out = []
    for t in arsiv._batch((arsiv._index_one, [("ge", arsiv._ge_url(run, s, m), ("z500", "t850"), (m, s)) for s, m in liste], ())):
        out.append(t)
    return arsiv._batch((arsiv._fetch_one, out, (noktalar(),)))


def kosu(run: datetime, adimlar: list[int], ex: ProcessPoolExecutor | None = None) -> dict[str, np.ndarray]:
    """{işaret: dizi[üye, adım] ham gösterge}; eksik alan NaN."""
    T = tablo()["isaret"]
    a = arsiv.sakla(f"hareket_{run:%Y%m%d%H}_{hashlib.sha256(repr((adimlar, T)).encode()).hexdigest()[:12]}", lambda: np.stack(list(_kosu(run, adimlar, ex).values())))
    return dict(zip(T, a))


def _kosu(run: datetime, adimlar: list[int], ex: ProcessPoolExecutor | None) -> dict[str, np.ndarray]:
    liste = [(s, m) for s in adimlar for m in range(UYE)]
    parca = [(run, liste[i::arsiv.PROCS]) for i in range(arsiv.PROCS)]
    if ex:
        R = [x for p in ex.map(_is, parca) for x in p]
    else:
        with ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn")) as e:
            R = [x for p in e.map(_is, parca) for x in p]
    P = noktalar()
    A = {f: np.full((UYE, len(adimlar), len(P)), np.nan) for f in ("z500", "t850")}
    for (f, m, s), v in R:
        A[f][m, adimlar.index(s)] = v - (273.15 if f == "t850" else 0)
    if max(np.isnan(x).mean() for x in A.values()) > .1:          # sıcaklık da sayılır: eksik alan "işaret yok" diye okunmasın
        raise FetchError(f"GEFS {run:%Y-%m-%d} 35 günlük koşusu eksik")
    return {k: sum(w * np.mean([A["z500" if s["alan"] == "z" else "t850"][:, :, P.index((float(a), float(b)))] for a, b in p], axis=0) for w, p in s["terim"])
            for k, s in tablo()["isaret"].items()}


def _doy(d: date) -> int:
    return min(d.timetuple().tm_yday, 365) - 1


def sapma(ham: dict[str, np.ndarray], gun: list[date], lead: float) -> dict[str, float]:
    """Haftanın topluluk ortalaması: kayması çıkarılmış sapma, sd. ham: {işaret: [üye, gün]}"""
    T = tablo()
    return {k: float(np.nanmean(ham[k] - np.array([s["nrm"][_doy(d)] for d in gun])) / s["sd"] - np.interp(lead, T["hafta"], s["kayma"]))
            for k, s in T["isaret"].items()}


def puanla(z: dict[str, float], lead: float) -> dict[str, int]:
    T = tablo()
    e = lambda k, a: float(np.interp(lead, T["hafta"], T["isaret"][k][a]))
    return {k: 2 if v >= e(k, "e90") else 1 if v >= e(k, "e80") else 0 for k, v in z.items()}


def duzey(p: dict[str, int], lead: float) -> str:
    """Vadenin ölçülmüş gücünü aşmayan söz: uzakta "hareketli" denmez."""
    t = sum(p.values())
    if lead <= YAKIN:
        return "hareketli" if t >= 6 else "kıpırdanma" if t >= 4 else "olağan" if t else "sakin"
    if lead <= ORTA:
        return "kıpırdanma" if t >= 4 else "olağan" if t else "sakin"
    return "izlemede"


# --- belge -------------------------------------------------------------------------------

def _var(run: datetime) -> bool:
    return all(arsiv._get(arsiv._ge_url(run, 840, m) + ".idx", head=True) is not None for m in (0, 15, 30))


def _son(now: datetime) -> datetime:
    """35 güne uzanan en yeni koşu (yalnız 00 UTC)."""
    t = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    for k in range(4):
        if _var(t - timedelta(k)):
            return t - timedelta(k)
    raise FetchError("GEFS 35 günlük koşusu bulunamadı")


def haftalar(bas: date) -> list[tuple[date, date]]:
    """Ortası 7–32 gün ileride olan Pazartesi–Pazar haftaları."""
    p = bas - timedelta(bas.weekday())
    L = [(p + timedelta(7 * i), p + timedelta(7 * i + 6)) for i in range(7)]
    return [(a, b) for a, b in L if 7 <= (a - bas).days + 3 <= 32]


def hafta_puani(ham: dict, run: date, gunler: list[date], a: date, b: date) -> dict | None:
    """Bir koşunun bir hafta için sapmaları ve puanları; hafta en az 5 gün kapsanmıyorsa None."""
    ix = [i for i, d in enumerate(gunler) if a <= d <= b]
    if len(ix) < 5:
        return None
    lead = (a - run).days + 3
    z = sapma({k: v[:, ix] for k, v in ham.items()}, [gunler[i] for i in ix], lead)
    if not np.isfinite(list(z.values())).all():               # hesaplanamayan işaret 0 puan değildir
        return None
    return {"lead": lead, "z": z, "p": puanla(z, lead)}


def _yon(p: list[int]) -> str:
    """p: eskiden yeniye toplam puanlar."""
    if len(p) < 2:
        return "yeni"
    f = p[-1] - p[0]
    return "güçleniyor" if f >= 2 and p[-1] >= p[-2] else "zayıflıyor" if f <= -2 and p[-1] <= p[-2] else "aynı"


def _avrupa(k: str, w: dict | None, esik: float) -> str | None:
    """ECMWF 46 günlük tahmini aynı işareti görüyor mu: + / − / ·"""
    z = ((w or {}).get("z") or {}).get(EC.get(k, ""))
    return None if z is None else "+" if z >= max(.2, .6 * esik) else "−" if z <= 0 else "·"


def _kar(t: int, lead: float) -> dict:
    """Aynı mesafede, bu kadar puanlı haftaların geçmişteki kar sıklığı: {t, p, n}"""
    m = min(tablo()["hafta"], key=lambda h: abs(h - (11 if lead <= YAKIN else 18 if lead <= ORTA else max(lead, 23))))
    x = next(g for g in tablo()["puan"] if g["m"] == m and g["lo"] <= t <= g["hi"])
    s = f"Geçmişte bu mesafeden böyle görünen {x['n']} haftanın {pct(x['kar'])} kadarında İstanbul'a kar yağdı, takvim normali {pct(x['nrm'])}."
    if lead <= YAKIN:
        o = x["kar"] / x["nrm"]
        s += " Bu bir geçmiş sıklığı; ayrı sınavda işaretler karı takvimden iyi seçemedi." if o >= 1.4 else " Yani kar için kötü bir görüntü." if o <= .6 else " Yani tek başına kar demek değil."
    elif lead <= ORTA:
        s += " Bu mesafede düzenin hareketleneceği biraz görülebiliyor, karın gelip gelmeyeceği görülmüyor."
    else:
        s = "Bu mesafede hiçbir işaret geçmişte karı takvimden iyi bilemedi. Hüküm vermiyorum; yaklaşırken puanın artıp artmadığına bak."
    return {"t": s, "p": x["kar"], "n": x["nrm"]}


def yaz(kosular: list[tuple[date, dict, list[date]]], ec: list[dict]) -> dict:
    """kosular: yeniden eskiye [(koşu günü, ham göstergeler, günler)] → uygulamanın okuduğu belge."""
    T, out = tablo(), []
    bas = kosular[0][0]
    for a, b in haftalar(bas):
        R = [(r, x) for r, ham, g in kosular if (x := hafta_puani(ham, r, g, a, b))]
        if not R or R[0][0] != bas:
            continue
        x, lead = R[0][1], R[0][1]["lead"]
        w = next((w for w in ec if w["start"] == a.isoformat()), None)
        it = lambda k, ad: float(np.interp(lead, T["hafta"], T["isaret"][k][ad]))
        isaret = [{"k": k, "ad": AD[k][0], "ne": AD[k][1], "g": v, "p": round(it(k, "p90" if v == 2 else "p80"), 2), "hep": round(it(k, "hep"), 2),
                   "kar": T["isaret"][k]["kar"], "ec": _avrupa(k, w, it(k, "e80"))} for k, v in x["p"].items() if v]
        for i in isaret:
            i["tekrar"] = len(R)>1 and R[1][0] < R[0][0] and bool(R[1][1]["p"].get(i["k"]))
        isaret.sort(key=lambda i: (-i["g"], -i["kar"]))
        t, d = sum(x["p"].values()), duzey(x["p"], lead)
        izi = [[str(r), sum(y["p"].values())] for r, y in reversed(R)]
        E = [i["ec"] for i in isaret if i["ec"]]
        out.append({"start": str(a), "end": str(b), "ad": _aralik(str(a), str(b)), "lead": lead, "duzey": d, "puan": t, "iz": izi, "yon": _yon([p for _, p in izi]),
                    "isaret": isaret, "avrupa": None if not E else "destekliyor" if E.count("+") > E.count("−") else "karşı" if E.count("−") > E.count("+") else "kararsız",
                    "guven": "aday" if lead <= YAKIN else "zayıf" if lead <= ORTA else "yalnız izleme", "kar": _kar(t, lead)})
    return {"kosu": str(bas), "haftalar": out, "ozet": ozet(out), "sinama": T.get("sinama", "")}


def _say(L: list[str]) -> str:
    return L[0] if len(L) == 1 else ", ".join(L[:-1]) + " ve " + L[-1]


def ozet(H: list[dict]) -> dict:
    """Ana cümle: {b: başlık, t: açıklama, hafta: ilk günü ya da None}"""
    if not H:
        return {"b": "Uzak haftalar için veri yok", "t": "", "hafta": None}
    ilgi = {"hareketli": 2, "kıpırdanma": 1}
    en = max(H, key=lambda w: (ilgi.get(w["duzey"], 0), w["yon"] == "güçleniyor", w["puan"]))
    if en["duzey"] not in ilgi:
        y = [w for w in H if w["duzey"] != "izlemede"]
        art = max((w for w in H if w["yon"] == "güçleniyor"), key=lambda w: w["iz"][-1][1] - w["iz"][0][1], default=None)
        return {"b": "Uzakta belirgin hareket yok", "hafta": None,
                "t": (f"{_aralik(y[0]['start'], y[-1]['end'])} arasındaki haftalar olağanından belirgin ayrılmıyor." + (" Sonrasını yalnız izliyorum." if len(y) < len(H) else "") if y else "")
                + (f" Puanı en çok artan hafta {art['ad']}; gözüm orada." if art else "")}
    ne = _say([i["ad"] if i["ad"].startswith(("İ", "U", "B", "T", "G")) else i["ad"].lower() for i in en["isaret"][:3]])
    b = {"hareketli": f"{en['ad']} haftası hareketli", "kıpırdanma": f"{en['ad']} haftasında kıpırdanma var"}[en["duzey"]]
    y = {"güçleniyor": "Son bir haftada güçleniyor.", "zayıflıyor": "Ama son bir haftada zayıflıyor.", "aynı": "Son bir haftada aynı güçte.", "yeni": "Yeni görünmeye başladı."}[en["yon"]]
    a = {"destekliyor": " Avrupa modeli de aynı yönü gösteriyor.", "karşı": " Avrupa modeli bunu görmüyor.", "kararsız": " Avrupa modeli kararsız."}.get(en["avrupa"], "")
    return {"b": b, "t": f"Görünen: {ne}. {y}{a}", "hafta": en["start"]}


def build(ec: list[dict], now: datetime | None = None) -> dict:
    """ec: systems.load_weeks çıktısı (EC46 haftaları)."""
    try:
        return _build(ec, now or simdi())
    except (FetchError, KeyError, ValueError):
        raise
    except Exception as e:  # noqa: BLE001  alt süreç hatası raporu düşürmesin
        raise FetchError(f"GEFS 35 günlük: {type(e).__name__}: {e}") from e


def _build(ec: list[dict], now: datetime) -> dict:
    son = _son(now)
    H = haftalar(son.date())
    K = []
    with ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn")) as ex:
        for n in (0, *ONCEKI):
            r = son - timedelta(n)
            ilk = min(H[0][0], son.date() + timedelta(5))                       # sistem takibinin kayan pencereleri 5. günden 35. güne
            adim = [24 * (ilk - r.date()).days + 24 * i for i in range(36)]
            adim = [s for s in adim if s <= 840]
            try:
                K.append((r.date(), kosu(r, adim, ex), [r.date() + timedelta(s // 24) for s in adim]))
            except FetchError as e:
                if not n:
                    kaynak.eksik("35 günlük GEFS koşusu", "NOAA AWS arşivi", e)
                    raise
    r, _, g = K[0]
    kaynak.yaz("35 günlük GEFS koşusu", "eski" if (now.date() - r).days > 2 else "güncel", yer="NOAA AWS arşivi", baslangic=son, gecerli=(g[0], g[-1]), indirme=simdi(),
               not_=f"Karşılaştırılan önceki koşular: {', '.join(f'{x[0]:%d.%m}' for x in K[1:]) or 'yok'}.")
    from .sistem_takip import pencereler
    pen = [{"kosu": str(r), "P": [w | {"c": str(w["c"])} for w in pencereler(ham, r, g)]} for r, ham, g in reversed(K)]
    return yaz(K, ec) | {"pen": pen}


def basliga(karar: dict | None, h: dict | None) -> None:
    """Yakında kar yoksa başlık yakın hükmü söyler, altına uzak haftaların hareketi yazılır; çıplak uzak yüzdesi yazılmaz."""
    if karar and h and karar.get("hedef") == "uzak":
        o = h["ozet"]
        yok = karar["alt"].split(". ")[0]
        if "gününe kadar" in yok:
            karar["baslik"] = yok
        elif o["hafta"]:
            karar["baslik"] = o["b"]
        else:
            karar["baslik"] = "Belirgin bir kar işareti yok"
        karar["alt"] = f"{o['b']}. {o['t']}" if karar["baslik"] != o["b"] else o["t"]


def haber(yeni: dict | None, gecmis: list[dict], sessiz: list[dict] = (), takip: dict | None = None) -> str | None:
    """Telefon haberi: iki ayrı koşuda hareketlenen, Avrupa modelinin karşı çıkmadığı yakın hafta; hafta başına bir kez.

    Önceki raporun koşusu bugünküyle aynıysa o rapor ikinci kanıt sayılmaz, daha eskisine bakılır.
    takip: sistem takibi kaydı. Aynı sistem hafta sınırını aşıp öteki haftaya kaydıysa önceki puanı ondan okunur, haberi ikinci kez verilmez;
    haber verilince kayda işlenir.
    sessiz: [{s, e, id}] kullanıcının Takip sayfasında susturduğu dönemler; en az 4 günü bunlardan birine düşen haftanın ya da aynı sistemin haberi verilmez
    (uygulamadaki `susar` ile aynı kural)."""
    G = sorted(gecmis, key=lambda h: h.get("date", ""))
    once = [h.get("hareket") or {} for h in G]
    ayri = [h.get("hareket") or {} for h in G if not h.get("kosu") or h["kosu"] < (yeni or {}).get("kosu", "9")]
    for w in (yeni or {}).get("haftalar", []):
        kar = sum(i["g"] for i in w["isaret"] if i["kar"] >= 1.5)
        c = date.fromisoformat(w["start"]) + timedelta(3)
        o = min((o for o in (takip or {}).get("olay", []) if o["durum"] != "kapandı" and abs((date.fromisoformat(o["orta"]) - c).days) <= 3),
                key=lambda o: abs((date.fromisoformat(o["orta"]) - c).days), default=None)
        onceki = max(ayri[-1].get(w["start"], [0])[0] if ayri else 0, o["iz"][-2][1] if o and len(o["iz"]) > 1 else 0)
        if w["duzey"] != "hareketli" or kar < 3 or w["avrupa"] == "karşı" or onceki < 4 or (o and o.get("haber")):
            continue
        if any(len(o.get(w["start"], [])) > 1 and o[w["start"]][1] for o in once):
            continue
        ortak = lambda x: (min(date.fromisoformat(w["end"]), date.fromisoformat(x["e"])) - max(date.fromisoformat(w["start"]), date.fromisoformat(x["s"]))).days + 1
        ayni = lambda x: o and x.get("id") == o.get("id", -1) and abs((date.fromisoformat(x["s"]) - date.fromisoformat(w["start"])).days) <= 14
        if any(ortak(x) >= 4 or ayni(x) for x in sessiz):
            continue
        w["haber"] = True
        if o:
            o["haber"] = (yeni or {}).get("kosu") or str(simdi().date())
        return f"Uzakta hareket var: {w['ad']} haftası. {_say([i['ad'] for i in w['isaret'][:3]])}. Böyle haftaların {pct(w['kar']['p'])} kadarında kar yağdı (normali {pct(w['kar']['n'])}).{'' if w['avrupa'] else ' Avrupa modeliyle karşılaştıramadım.'}{ {'+': ' MJO da biraz lehte.', '−': ' MJO ise aleyhte.'}.get(w.get('mjo'), '')}"
    return None
