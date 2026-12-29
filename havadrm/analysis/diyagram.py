"""İstanbul topluluk diyagramları: GFS (GEFS), ECMWF, AIFS ve GEM üyelerinin 850 hPa sıcaklığı ve yağışı, sade yorumuyla.

Diyagram ham model değerini gösterir. Yorum, soğuğu (850 hPa günlük ortalama ≤ −8°C) gören üyelerin payını o günün
1991–2020 olağanıyla (data/t850_istanbul.json, `araclar/diyagram_iklim.py`) kıyaslar; modeller eşit ağırlıklıdır.
15. günden sonra yalnız GEFS vardır; oradaki payda modelin ölçülmüş soğuk kayması (systems.DRIFT) düşülür.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..config import AIFS, GEM, MAIN_POINT, T850_COLD, now_local
from ..net import FetchError
from ..sources import ensemble, om
from . import systems
from .commentary import GUN_VADESI, _aralik, _tarih, pct
from .snow import biten_gun
from .thermo import wet_bulb

MODELS = (("gfs", "GFS", "gfs05", 35, "ncep_gfs025"), ("ecmwf", "ECMWF", "ecmwf_ifs025", 15, "ecmwf_ifs025"),
          ("aifs", "AIFS", AIFS[0], AIFS[2], None), ("gem", "GEM", GEM[0], GEM[2], None))
VARS = ["temperature_850hPa", "precipitation"]
WET = 1.0            # mm / 6 saat
KAR = 0.1            # mm / 6 saat: aşağıdaki koşulda düşen yağış; yerde tutması şart değil
KAR_TW = 1.5         # °C ıslak termometre; 850 hPa ≤ T850_COLD ile birlikte. −6 ve −7 denendi, yanlış alarmı büyüttü (araclar/diyagram_kural.py)
KARMA = (-3.0, 2.0)  # °C 850 hPa ve ıslak termometre: kar ya da karla karışık. −8 kuralının kaçırdığı günler çoğunlukla bunlar
KARMA_VADESI = 11    # gün: bundan sonra kar satırına bir şey katmıyor


@lru_cache
def climate() -> dict:
    return json.loads((Path(__file__).resolve().parents[1] / "data" / "t850_istanbul.json").read_text())


def _clim(k: str, d: date) -> float:
    return climate()[k][min(d.timetuple().tm_yday, 365) - 1]


def six_hourly(rec: dict, toplam: np.ndarray | None = None, kural=None) -> tuple[list[datetime], np.ndarray, np.ndarray]:
    """Saatlik ya da 6 saatlik kayıt → (yerel 03/09/15/21 anları, t850[üye, an], önceki 6 saatin yağışı ya da `toplam`ı[üye, an]). kural: `toplam`ı veren işlev."""
    ts, t, p = rec["times"], rec["data"][VARS[0]], rec["data"][VARS[1]] if toplam is None else toplam
    if len(ts) > 1 and ts[1] - ts[0] >= timedelta(hours=6):
        return ts, t, p
    ix = [i for i, x in enumerate(ts) if x.hour % 6 == 3 and i >= 5]          # ilk dilim altı saatin tamamını içermiyorsa atılır
    pr = np.stack([p[:, max(0, i - 5):i + 1].sum(axis=1) for i in ix], axis=1)
    for d, e in (rec.get("dikis") or {}).items():                             # 21–03 dilimi koşu değişimine düştü: altı saatin hepsi başlayan günün koşusundan
        if d + 3 in ix:
            on = e["baslayan"]
            pr[:, ix.index(d + 3)] = (on["precipitation"] if toplam is None else kural(on)).sum(axis=1) + p[:, d + 1:d + 4].sum(axis=1)
    return [ts[i] for i in ix], t[:, ix], pr


def daily(ts: list[datetime], t: np.ndarray, p: np.ndarray, today: date, k: np.ndarray | None = None) -> dict[date, dict]:
    """{gün: {t: [üye] ortalama, kar: [üye] kar yağdırabilecek soğuk ve yağış birlikte mi}}; en az 3 anı olan günler.

    k: kar_yagisi'nin aynı dilimlerdeki toplamı; verilirse yüzeye yakın hava da sayılır, böylece bütün diyagramda tek kar ölçütü olur."""
    k = np.where(t <= T850_COLD, p, 0.0) if k is None else k
    out = {}
    for d in sorted({x.date() for x in ts}):
        ix = [i for i, x in enumerate(ts) if x.date() == d]
        a = t[:, ix]
        if d < today or len(ix) < 3 or not np.isfinite(a).all():
            continue
        out[d] = {"t": a.mean(axis=1), "mm": np.nan_to_num(p[:, ix]).sum(axis=1), "kar": (np.nan_to_num(k[:, ix]) >= WET).any(axis=1)}
    return out


def kar_yagisi(d: dict[str, np.ndarray], t850: float = T850_COLD, tw: float = KAR_TW) -> np.ndarray:
    """[üye, an] mm: kar olarak düşecek yağış; KARMA sınırlarıyla kar ya da karla karışık. Modelin kendi kar işareti kullanılmaz: ılık havadaki sulu karı da kar sayıyor."""
    ok = (d["temperature_850hPa"] <= t850) & (wet_bulb(d["temperature_2m"], d["dew_point_2m"]) <= tw)
    return np.where(ok, np.nan_to_num(d["precipitation"]), 0.0)


def kar_ozeti(ts: list[datetime], k: np.ndarray, saatlik: tuple | None = None) -> dict:
    """k[üye, an] mm; saatlik: (anlar, [üye, an] mm, [an] yağışı biliniyor mu) verilirse gün payları ondan, takvim gününün kendi 24 saatiyle hesaplanır; saati eksik günün payı yazılmaz.
    → {kar: her anda kar yağdıran üye sayısı, karg: {gün: o gün kar yağdıran üyelerin sıra numaraları}}"""
    v = k >= KAR
    T, K, *bilinen = saatlik or (ts, k)
    gun = np.array([(t - timedelta(hours=1)).date().isoformat() for t in T])          # damga, biten aralığın sonudur
    q = lambda g: np.nan_to_num(K[:, gun == g]).sum(axis=1) >= KAR if saatlik else v[:, gun == g].any(axis=1)
    G = {t.date().isoformat() for t in ts}
    if bilinen:
        G &= {str(g) for g in set(gun) if bilinen[0][gun == g].sum() >= 24}
    return {"kar": [int(x) for x in v.sum(axis=0)], "karg": {str(g): [int(i) for i in np.flatnonzero(q(g))] for g in dict.fromkeys(gun) if g in G}}


def kar_cumlesi(recs: list[dict], today: date) -> str:
    """İlk 15 günde modellerin ortalamasında en çok üyenin kar yağdırdığı gün."""
    son = (today + timedelta(days=GUN_VADESI)).isoformat()
    G = sorted({g for r in recs for g in r["karg"] if g <= son})
    G = [g for g in G if all(g in r["karg"] for r in recs)] or G                # modelleri aynı günlerde kıyasla
    pay = lambda g: {r["ad"]: len(r["karg"][g]) / r["uye"] for r in recs if g in r["karg"]}
    g = max(G, key=lambda g: np.mean(list(pay(g).values())))
    if max(pay(g).values()) < .005:
        return "İlk 15 günde kar yağdıran üye yok."
    if max(pay(g).values()) < .05:
        return "İlk 15 günde kar yağdıran üye neredeyse yok: en çok " + ", ".join(f"{x} {pct(p)}" for x, p in pay(g).items() if p) + f" ({_tarih(g)})."
    return f"İlk 15 günde en çok üyenin kar yağdırdığı gün {_tarih(g)}: " + ", ".join(f"{a} {pct(p)}" for a, p in pay(g).items()) + "."


def karma_cumlesi(recs: list[dict]) -> str | None:
    """Karla karışık da sayılınca belirgin biçimde artan en yüksek gün; yoksa hiçbir şey söylenmez."""
    R = [r for r in recs if r.get("karmag")]
    G = [g for g in sorted({g for r in R for g in r["karmag"]}) if all(g in r["karmag"] for r in R)]
    if not G:
        return None
    pay = lambda k, g: [len(r[k].get(g, [])) / r["uye"] for r in R]
    g = max(G, key=lambda g: np.mean(pay("karmag", g)))
    a = pay("karmag", g)
    if np.mean(a) < .1 or np.mean(a) - np.mean(pay("karg", g)) < .05:
        return None
    return f"Karla karışık yağmuru da sayınca öne çıkan gün {_tarih(g)}: " + ", ".join(f"{r['ad']} {pct(p)}" for r, p in zip(R, a)) + "."


def shares(models: dict[str, dict[date, dict]], today: date) -> list[dict]:
    """Gün gün: soğuğu (≤ −8°C) ve karı gören üyelerin payı, modellerin payları ve olağanı. p5/n5 adları eski eşikten kalmadır."""
    sd = systems.coefficients()["daily"]["index"]["balkan"]["sd"]
    out = []
    for d in sorted({d for m in models.values() for d in m}):
        lead = (d - today).days
        r = {"date": d.isoformat(), "lead": lead, "n5": _clim("f8", d), "m": {}, "kar": {}}
        for k, m in models.items():
            if d in m:
                off = float(np.interp(lead, systems.DRIFT_LEAD, systems.DRIFT["gfs05"]["balkan"])) * sd if k == "gfs" and lead > GUN_VADESI else 0.0
                r["m"][k] = float((m[d]["t"] + off <= T850_COLD).mean())
                r["kar"][k] = float(m[d]["kar"].mean())
        r["p5"], r["pk"] = (float(np.mean(list(r[x].values()))) for x in ("m", "kar"))
        out.append(r)
    return out


def coldest(rows: list[dict], lo: int, hi: int) -> dict | None:
    """[lo, hi] vadede üç günlük ortalaması olağanına göre en soğuk dönem."""
    rs = [r for r in rows if lo <= r["lead"] <= hi]
    if len(rs) < 3:
        return None
    best = None
    for i in range(len(rs) - 2):
        w = rs[i:i + 3]
        if w[2]["lead"] - w[0]["lead"] != 2:                    # arada eksik gün var: üç günlük dönem değildir
            continue
        p, n = (sum(x[k] for x in w) / 3 for k in ("p5", "n5"))
        s = p * math.sqrt(p / n) if n else p
        if best is None or s > best[0]:
            best = (s, w, p, n)
    if best is None:
        return None
    _, w, p, n = best
    ms = {k: float(np.mean([x["m"][k] for x in w if k in x["m"]])) for k in AD if sum(k in x["m"] for x in w) >= 2}
    return {"start": w[0]["date"], "end": w[-1]["date"], "p": p, "n": n, "m": ms, "kar": max(x["pk"] for x in w),
            "durum": "güçlü" if p >= 0.3 and p >= 1.5 * n else "var" if p >= 1.3 * n and p >= 0.1 else "olağan" if p >= 0.7 * n else "yok"}


def periods(rows: list[dict], models: dict[str, dict[date, dict]], today: date) -> list[dict]:
    """35 günün dönem dönem tahmini. İlk 15 günde aynı karakterdeki günler birleşir (en az 2 gün), sonrası takvim haftasıdır.

    fark: üyelerin ortalama sıcaklığının normalden farkı (850 hPa, °C); GEFS'in uzak vade soğuk kayması düşülür.
    """
    sd = systems.coefficients()["daily"]["index"]["balkan"]["sd"]
    g = []
    for r in rows:
        d = date.fromisoformat(r["date"])
        off = float(np.interp(r["lead"], systems.DRIFT_LEAD, systems.DRIFT["gfs05"]["balkan"])) * sd if r["lead"] > GUN_VADESI else 0.0
        g.append({"d": d, "lead": r["lead"], "f": float(np.mean([m[d]["t"].mean() for m in models.values() if d in m])) + off - _clim("ort", d),
                  "mm": float(np.mean([m[d]["mm"].mean() for m in models.values() if d in m])), "p5": r["p5"], "n5": r["n5"], "pk": r["pk"]})
    cls = lambda x: 0 if x["lead"] <= GUN_VADESI and x["f"] >= 2.5 or x["f"] >= 1.5 and x["lead"] > GUN_VADESI else 2 if x["f"] <= -1.5 else 1
    yakin = [x for x in g if x["lead"] <= GUN_VADESI]
    grup: list[list[dict]] = []
    for x in yakin:
        if grup and cls(grup[-1][-1]) == cls(x):
            grup[-1].append(x)
        else:
            grup.append([x])
    i = 0
    while len(grup) > 1 and i < len(grup):               # tek günlük parça, karakteri yakın komşusuna katılır
        if len(grup[i]) >= 2:
            i += 1
            continue
        ort = lambda k: abs(np.mean([x["f"] for x in grup[k]]) - grup[i][0]["f"]) if 0 <= k < len(grup) else 99
        j = i - 1 if ort(i - 1) <= ort(i + 1) else i + 1
        a, b = min(i, j), max(i, j)
        grup[a:b + 1] = [grup[a] + grup[b]]
        i = 0
    hafta: dict[date, list[dict]] = {}
    for x in g:
        if x["lead"] > GUN_VADESI:
            hafta.setdefault(x["d"] - timedelta(days=x["d"].weekday()), []).append(x)
    grup += [v for v in hafta.values() if len(v) >= 2]
    out = []
    for v in grup:
        f, mm, p5, pk = float(np.mean([x["f"] for x in v])), float(np.mean([x["mm"] for x in v])), *(max(x[k] for x in v) for k in ("p5", "pk"))
        uzak = v[0]["lead"] > GUN_VADESI
        ad = ("ılık" if f >= 2.5 or uzak and f >= 1.5 else "normalden serin" if f <= -1.5 else "mevsim normaline yakın")
        ad = f"Eğilim {ad}" if uzak else {"ılık": "Ilık"}.get(ad, ad[0].upper() + ad[1:])
        yag = "az yağışlı" if mm < 1 else "yer yer yağışlı" if mm < 4 else "yağışlı"
        der = f"{abs(f):.0f}"
        t = (f"{ad}, {yag}. 1500 metrede " + (f"normalin {der}° {'üstünde' if f > 0 else 'altında'}." if der != "0" else "sıcaklık normalinde."))
        t += (f" Üyelerin en çok {pct(pk)} kadarı kar için uygun soğuk ve yağışı birlikte görüyor." if pk >= 0.05 else " Kar beklenmiyor." if not uzak else "")
        a, b = v[0]["d"].isoformat(), v[-1]["d"].isoformat()
        out.append({"start": a, "end": b, "ad": _aralik(a, b), "t": t, "fark": round(f, 1), "mm": round(mm, 1), "p5": round(p5, 3), "pk": round(pk, 3), "uzak": uzak})
    return out


def spread_day(models: dict[str, dict[date, dict]], today: date) -> str | None:
    """Üyelerin %80'inin 10°C'den geniş bir aralığa dağıldığı ilk gün: bundan sonra tek çizgiye güvenilmez."""
    for d in sorted({d for m in models.values() for d in m}):
        q = [np.percentile(m[d]["t"], [10, 90]) for m in models.values() if d in m]
        if (d - today).days <= GUN_VADESI and max(b for _, b in q) - min(a for a, _ in q) > 10:
            return d.isoformat()
    return None


AD = {k: ad for k, ad, *_ in MODELS}


def comment(rows: list[dict], models: dict[str, dict[date, dict]], today: date) -> dict:
    a, b = coldest(rows, 1, GUN_VADESI), coldest(rows, GUN_VADESI + 1, 35)
    ay = spread_day(models, today)
    text = []
    if a:
        r = _aralik(a["start"], a["end"])
        bas = {"güçlü": f"Güçlü soğuk işareti: {r}", "var": f"Soğuk işareti var: {r}", "olağan": f"Olağan düzeyde soğuk: {r}",
               "yok": "15 günde soğuk işareti yok"}[a["durum"]]
        text.append(f"İlk 15 günün en soğuk dönemi {r}: üyelerin {pct(a['p'])} kadarı 1500 metrede −8°C altını görüyor, "
                    f"bu tarihlerin olağanı {pct(a['n'])}.")
        if len(a["m"]) > 1:
            fark = max(a["m"].values()) - min(a["m"].values())
            text.append("Modeller: " + ", ".join(f"{AD[k]} {pct(v)}" for k, v in a["m"].items()) + ". "
                        + ("Hemfikir değiller; soğuk gösteren modelin çizgisi sonraki raporlarda sürüyor mu diye bak." if fark >= 0.25 else "Hepsi benzer şeyi söylüyor." if len(a["m"]) > 2 else "Benzer şeyi söylüyorlar."))
        text.append(f"Aynı dönemde soğuk ve yağışı birlikte gören üyeler en çok {pct(a['kar'])}." if a["kar"] >= 0.01 else
                    "Aynı dönemde soğuk ve yağışı birlikte gören üye yok.")
    else:
        bas = "Diyagram yorumu için veri yetersiz"
    if ay:
        text.append(f"{_tarih(ay)} gününden sonra üyeler 10 dereceden geniş bir aralığa dağılıyor; oradan ötesi tahmin değil, olasılık.")
    if b:
        text.append({"güçlü": "Uzakta güçlü bir soğuk kümesi var: ", "var": "Uzakta bir soğuk işareti var: ",
                     "olağan": "Uzakta olağan dışı bir işaret yok. En soğuk dönem ", "yok": "Uzak günler de ılık tarafta. En soğuk dönem "}[b["durum"]]
                    + f"{_aralik(b['start'], b['end'])}, GFS üyelerinin {pct(b['p'])} kadarı (olağanı {pct(b['n'])}). "
                    "Bu kadar uzakta tek rapora değil, işaretin art arda raporlarda kalıp kalmadığına bak.")
    return {"baslik": bas, "metin": text, "yakin": a, "uzak": b, "ayrisma": ay}


def _ints(a: np.ndarray, k: float) -> list:
    return [[None if not np.isfinite(x) else int(round(x * k)) for x in row] for row in a]


def main_run(model: str | None, ts: list[datetime]) -> list | None:
    """Modelin tek, yüksek çözünürlüklü ana koşusu, aynı anlarda."""
    if not model:
        return None
    from zoneinfo import ZoneInfo
    from ..config import TZ
    hrs = np.array([t.replace(tzinfo=ZoneInfo(TZ)).timestamp() / 3600 for t in ts])
    try:
        t, v = om.series([(model, "temperature_850hPa")], [MAIN_POINT], datetime.fromtimestamp(hrs[0] * 3600, timezone.utc),
                         datetime.fromtimestamp(hrs[-1] * 3600, timezone.utc))[(model, "temperature_850hPa")]
    except (FetchError, KeyError):
        return None
    ok = np.isfinite(v[0])
    if ok.sum() < 10:
        return None
    T = t[ok]
    j = np.clip(np.searchsorted(T, hrs), 1, len(T) - 1)
    x = np.where(T[j] - T[j - 1] <= 6, np.interp(hrs, T, v[0][ok], left=np.nan, right=np.nan), np.nan)      # 6 saatten uzun boşluk ve baştaki eksik doldurulmaz
    return _ints(x[None], 10)[0]


bilinen_saat = lambda rec: np.isfinite(rec["data"]["precipitation"]).mean(axis=0) > .8


def uye_kosulari(rec: dict, code: str, n: int, today: date) -> dict:
    """Bütün günler tek koşudansa boş. Değilse kosug: {gün: koşu sırası, bilinmiyorsa None}; kargek: koşu değişen yeri tek koşudan veren günler, [{uye, gun: {gün: [üye]}}].
    Uygulama birkaç günlük dilimde üyeleri ancak aynı koşudan sayar; aynı sıra başka koşuda başka üyedir."""
    K = {d.isoformat(): k for d, k in ensemble.gun_kosulari(rec).items() if d >= today}
    if len(set(K.values())) == 1 and None not in K.values():
        return {}
    sira = {k: i for i, k in enumerate(dict.fromkeys(k for k in K.values() if k))}
    ek = []
    for x in ensemble.kollar(code, forecast_days=n):
        r = x[MAIN_POINT.key]
        ts, _, _ = six_hourly(r)
        kh = kar_yagisi(biten_gun(r))
        ek.append({"uye": len(kh), "gun": kar_ozeti(ts, six_hourly(r, kh, kar_yagisi)[2], (r["times"], kh, bilinen_saat(r)))["karg"]})
    return {"kosug": {d: sira.get(k) for d, k in K.items()}, "kargek": ek}


def build(today: date) -> dict:
    recs, days, errs = [], {}, []
    for key, ad, code, n, op in MODELS:
        try:
            rec = ensemble.load(code, forecast_days=n)[MAIN_POINT.key]          # kar tahminiyle aynı istek: önbellekten gelir
            ts, t, p = six_hourly(rec)
            biten = biten_gun(rec)
            kh, karma = kar_yagisi(biten), kar_yagisi(biten, *KARMA)
            k = six_hourly(rec, kh, kar_yagisi)[2]
        except (FetchError, KeyError) as e:
            errs.append(f"{ad}: {e}")
            continue
        keep = [i for i, x in enumerate(ts) if x.date() >= today and np.isfinite(t[:, i]).mean() > 0.8]
        ok = np.isfinite(t[:, keep]).all(axis=1)
        ts, t, p = [ts[i] for i in keep], t[ok][:, keep], np.nan_to_num(p[ok][:, keep])
        k = np.nan_to_num(k[ok][:, keep])
        days[key] = daily(ts, t, p, today, k)
        recs.append({"key": key, "ad": ad, "uye": len(t), "t0": ts[0].isoformat(timespec="hours"), "t": _ints(t, 10), "p": _ints(p, 10), **kar_ozeti(ts, k, (rec["times"], kh[ok], bilinen_saat(rec))),
                     "ana": main_run(op, ts), "anaad": "ana koşu" if op else None} | uye_kosulari(rec, code, n, today))
        son = (today + timedelta(days=KARMA_VADESI)).isoformat()
        recs[-1]["karmag"] = {g: u for g, u in kar_ozeti(ts, k, (rec["times"], karma[ok], bilinen_saat(rec)))["karg"].items() if g <= son}
        if key == "gem":                                 # GEM'de üye 0, bozulmamış kontrol koşusudur
            recs[-1].update(ana=recs[-1]["t"][0], anaad="kontrol koşusu")
    if not recs:
        raise FetchError("diyagram: " + "; ".join(errs))
    rows = shares(days, today)
    yorum = comment(rows, days, today)
    yer = next((i for i, x in enumerate(yorum["metin"]) if x.startswith("Aynı dönemde")), len(yorum["metin"]) - 1) + 1
    yorum["metin"][yer:yer] = [x for x in (kar_cumlesi(recs, today), karma_cumlesi(recs)) if x]
    n = max((r["lead"] for r in rows), default=15) + 1
    return {"generated": now_local().isoformat(timespec="minutes"), "adim": 6, "modeller": recs, "eksik": errs,
            "normal": [_clim("ort", today + timedelta(days=i)) for i in range(n)],
            "gunler": [{**r, "p5": round(r["p5"], 3), "pk": round(r["pk"], 3), "m": {k: round(v, 3) for k, v in r["m"].items()},
                        "kar": {k: round(v, 3) for k, v in r["kar"].items()}} for r in rows],
            "donemler": periods(rows, days, today), "yorum": yorum}
