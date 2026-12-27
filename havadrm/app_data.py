"""Kişisel uygulamanın veri belgelerini üretir (her biri ayrı JSON dosyası).

  python -m havadrm uygulama --parca radar   → radar_info, radar_past, radar_sim, radar_ust, hourly, florya   (hafif, sık)
  python -m havadrm uygulama --parca kar     → snow, history, gozlem, anomali              (ağır, günde 1)
  --gecmis DOSYA: önceki raporlar; bildirim kararı bunlara göre verilir
Başarısız olan parça için dosya yazılmaz; uygulama son sağlam veriyi yaşıyla birlikte göstermeyi sürdürür.
"""
from __future__ import annotations

import base64
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from PIL import Image

from . import kaynak, net, nobet, radar_arsiv
from .analysis import jet, profil, anomali, bant, destek, diyagram, gozum, hareket, hourly, kar_harita, karne, nowcast, sistem_takip, uyari, uzman, watch, yaklasan
from .config import AIFS, ECMWF, GEFS, GEM, simdi, today_local
from .net import FetchError
from .report import _nan_to_none, build_report
from .sources import ensemble, florya, marine, metar
from .sources import hourly as src
from .sources import mgm_radar as radar

CROP = 252                       # ±252 piksel ≈ ±259 km, İstanbul merkezli
CENTRE = (41.05, 28.98)
FLORYA = "florya"
# mm/sa sınıfları: uygulamadaki renk ölçeğiyle aynı sırada
CLASSES = [0.1, 0.3, 0.8, 2.0, 4.0, 8.0, 16.0, 32.0]
LIMIT = 240_000                  # belge başına bayt sınırı (uygulama veritabanı 256 KiB)


def _png(rate: np.ndarray, x0: int, y0: int, step: int) -> str:
    """Yağış şiddeti alanı → sınıf numaralı (0 = yok) gri PNG, base64."""
    pad = np.pad(rate, CROP)
    c = pad[y0 + CROP:y0 + 3 * CROP, x0 + CROP:x0 + 3 * CROP]
    if step > 1:
        c = c.reshape(2 * CROP // step, step, 2 * CROP // step, step).mean((1, 3))
    q = np.digitize(c, CLASSES).astype(np.uint8)
    buf = io.BytesIO()
    im = Image.fromarray(q, "P")
    im.putpalette([v for i in range(256) for v in (i, i, i)])
    im.save(buf, "PNG", optimize=True, bits=4)
    return base64.b64encode(buf.getvalue()).decode()


UST_SIN = 7                      # yukarıdaki yağışın değerleri: 1–7 şiddet sınıfı, 8–14 aynı sınıflar ama yere inmiyor (haritada çizgili)


def _ust_png(ust: np.ndarray, yer: np.ndarray, x0: int, y0: int, step: int) -> str:
    """Alçak taramada (`yer`, mm/sa) olmayan yağışın şiddeti (`ust`, mm/sa) → sınıf numaralı PNG, base64"""
    q = np.where(yer >= CLASSES[0], 0, np.minimum(np.digitize(ust, CLASSES), UST_SIN))
    q = np.where((q > 0) & radar.ust_maske(q, yer), q + UST_SIN, q)
    im = Image.fromarray(np.pad(q, CROP)[y0 + CROP:y0 + 3 * CROP:step, x0 + CROP:x0 + 3 * CROP:step].astype(np.uint8), "P")
    im.putpalette([v for i in range(256) for v in (i, i, i)])
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True, bits=4)
    return base64.b64encode(buf.getvalue()).decode()


def _ust(frames: list, stack: np.ndarray, kare: dict, hareket, x0: int, y0: int) -> dict:
    """Bütün yüksekliklerdeki yağış: gözlem ve onun kendi hareketiyle yürütülen simülasyonu. MGM'nin birleşik haritası da bunu gösterir."""
    U, acik = radar.yukari(frames)
    mv = hareket(U)
    sim, olas = nowcast.simulate(U, mv)
    ust = nowcast.kareler(U, mv, olas, int(frames[-1].time.timestamp()) // 360, sim)
    fl = next(p for p in src.DISTRICTS if p.key == FLORYA)
    M = [(f.time, radar.ust_maske(u, f.dbz)) for f, u in zip(frames[::2], U[::2])]
    return {"radar": acik, "metin": nowcast.yukari_yorum(M, CENTRE, (fl.name, fl.lat, fl.lon)), "ham": lambda a, b: {
        "frames": [{"t": _iso(f.time), "png": _ust_png(nowcast.rain_rate(u), nowcast.rain_rate(f.dbz), x0, y0, a)} for f, u in zip(frames[::2], U[::2])],
        "sim": [{"m": m, "png": _ust_png(r, kare[m], x0, y0, b)} for m, r in ust.items()]}}


def _sigdir(docs: dict) -> None:
    """Yukarıdaki yağış belgesi kendi sınırına ve bir yazma çağrısının toplamına (960 KiB) sığana dek küçülür; sığmazsa yazılmaz, harita alçak taramayla sürer."""
    boy = lambda d: len(json.dumps(_nan_to_none(d), ensure_ascii=False).encode())
    u = docs.pop("radar_ust", None)
    if not u:
        return
    ham, sinir = u.pop("ham"), min(LIMIT, 930_000 - sum(map(boy, docs.values())))
    for a, b in ((1, 1), (1, 2), (2, 2)):
        d = u | ham(a, b)
        if boy(d) <= sinir:
            docs["radar_ust"] = d
            return


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="minutes")


def radar_docs(errors: list[str]) -> dict[str, dict]:
    olcum_hata: list[str] = []
    kaynak.temizle()
    with ThreadPoolExecutor(1) as ex:                          # tarayıcı açılırken öteki kaynaklar beklemesin
        olcum = ex.submit(florya.son, olcum_hata)
        docs = _radar_docs(errors)
        x = net.guvenli("Florya ölçümü", olcum_hata, olcum.result)
    errors.extend(olcum_hata + net.bayat())
    if x:
        docs["florya"] = {"generated": _iso(simdi()), **x}
        an = datetime.fromisoformat(x["t"])
        kaynak.yaz("Florya ölçümü", "yedek" if x["kaynak"] != "MGM Florya" else "güncel" if simdi() - an <= timedelta(minutes=florya.ESKI_DK) else "eski",
                   yer=x["kaynak"], indirme=simdi(), gecerli=(an, an), not_="Tek anlık ölçüm.")
        d = docs.get("hourly", {}).get("districts", {}).get("florya")
        if d:
            net.guvenli("Florya ölçümü", errors, lambda: hourly.olcume_yasla(d["rows"], x["sicaklik"], datetime.fromisoformat(x["t"])))
    return docs


def _radar_docs(errors: list[str]) -> dict[str, dict]:
    now = simdi()
    models = net.guvenli("Saatlik atmosfer verisi", errors, lambda: src.open_meteo(src.DISTRICTS), {})
    D = net.guvenli("Deniz sıcaklığı", errors, marine.load, marine.yedek()) if models else {"sst": 10.0}
    if D.get("yedek"):
        errors.append("Deniz sıcaklığı: ölçüm alınamadı, mevsim ortalaması kullanıldı")
    sst, yedek = D["sst"], marine.yedek_mi(D)
    main = models.get("fatih", {})
    # yağışın türü her ilçe ve saat için ayrı: Çatalca'da kar yağarken Fatih'in yağmuru onun miktarını belirlemesin
    tur = net.guvenli("Saatlik tahmin", errors, lambda: {k: {r["t"]: (r["fs"] or 0) >= 0.7 for r in hourly.build(m, now, None, None, 4, sst)} for k, m in models.items()}, {})
    snowing = next(iter(tur.get("fatih", {}).values()), False)
    docs: dict[str, dict] = {}
    series: dict = {}
    t0 = None
    with ThreadPoolExecutor(2) as ex:
        F = {k: ex.submit(radar.load, kod=k) for k in ("ist", "blk")}
    frames = net.guvenli("Radar", errors, F["ist"].result)
    if frames:                                                 # ikinci radar olmadan da çalışır; yalnız güney ve batı daha kör kalır
        radar_arsiv.ekle("ist", frames)                        # birleştirmeden önce: her radar kendi görüntüsüyle saklanır

        def blk():
            B = F["blk"].result()
            radar_arsiv.ekle("blk", B)
            return radar.birlestir(frames, B) > 0
        ikinci = net.guvenli("Balıkesir radarı", errors, blk, False)
        stack = np.stack([f.dbz for f in frames])
        steer = hourly.steering(main, now) if main else None
        deniz = yaklasan.deniz_etkisi(main, sst, now, 2) if main else {}
        hareket = lambda st, yon: bant.hareket(st, yon, deniz.get("yon"))
        mv = hareket(stack, steer)
        sim, olas = nowcast.simulate(stack, mv)
        checks = nowcast.hindcast(stack, steer, hareket)
        kare = nowcast.kareler(stack, mv, olas, int(frames[-1].time.timestamp()) // 360, sim)      # aynı görüntüden hep aynı kareler çıkar
        info = nowcast.interpret(frames, mv, sim, checks, CENTRE, snowing)
        t0 = frames[-1].time
        kar = lambda k, m: tur.get(k, {}).get((t0 + timedelta(minutes=m)).replace(minute=0, second=0, microsecond=0).isoformat(), snowing)
        series = nowcast.district_series(src.DISTRICTS, frames, sim, olas, kar, kare)
        info["lines"] = nowcast.ilcelerle(info["lines"], series, {p.key: p.name for p in src.DISTRICTS})
        x, y = radar.to_xy(*CENTRE)
        x0, y0 = int(round(x)) - CROP, int(round(y)) - CROP
        iy, ix = int(round(y)), int(round(x))
        docs["radar_info"] = {
            "generated": _iso(now), "radar_time": _iso(t0), **info, "snowing": snowing,
            "u": round(float(mv["u"][iy, ix])), "v": round(float(mv["v"][iy, ix])),
            "half_km": round(CROP * radar.KM_PER_PX, 1), "centre": list(CENTRE), "origin": [radar.LAT0, radar.LON0],
            "offset_px": [x0, y0], "km_per_px": radar.KM_PER_PX, "classes": CLASSES, "ikinci": ikinci, "sinama": nowcast.model()["sinama"],
        }
        docs["radar_karne"] = {"t": _iso(t0), "alan": round(float((frames[-1].dbz > 0).sum()) * radar.KM_PER_PX ** 2), "c": checks}
        past = [{"t": _iso(f.time), "png": _png(nowcast.rain_rate(f.dbz), x0, y0, 1)} for f in frames[::2]]
        docs["radar_past"] = {"generated": _iso(now), "frames": past}
        if len(frames) == radar.N_FRAMES and (u := net.guvenli("Yukarıdaki yağış", errors, lambda: _ust(frames, stack, kare, lambda st: hareket(st, steer), x0, y0))):
            docs["radar_ust"] = {"generated": _iso(now), **u}
        for adim in (1, 2):                                    # yaygın yağışta sığmazsa yarı çözünürlük
            docs["radar_sim"] = {"generated": _iso(now), "frames": [{"m": m, "png": _png(r, x0, y0, adim)} for m, r in kare.items()]}
            if len(json.dumps(docs["radar_sim"])) <= LIMIT:
                break
        # Aşırı yoğun yağışta sınırı aşarsa eski kareleri seyrelt
        while len(json.dumps(docs["radar_past"])) > LIMIT and len(docs["radar_past"]["frames"]) > 2:
            docs["radar_past"]["frames"].pop(0)
        while len(json.dumps(docs["radar_sim"])) > LIMIT and len(docs["radar_sim"]["frames"]) > 4:
            docs["radar_sim"]["frames"] = docs["radar_sim"]["frames"][::2]
    if models or series:
        out = {}
        for p in src.DISTRICTS:
            rows = hourly.build(models.get(p.key, {}), now, series.get(p.key), t0, sst=sst)
            if rows:
                out[p.key] = {"name": p.name, "lat": p.lat, "lon": p.lon, "summary": hourly.summary(rows), "rows": rows,
                              "nowcast": series.get(p.key)}
        if series and FLORYA in out:                           # model yoksa yağışın türü bilinmez: satırlar verilmez
            yer = out[FLORYA] if models else out[FLORYA] | {"rows": []}
            docs["radar_info"] |= net.guvenli("Florya radar yorumu", errors, lambda: _florya_radar(yer, deniz, now, frames, stack, errors), {})
        if models and out:                                     # yalnız radarla 3 saat çıkar; önceki 72 saatlik tahminin üzerine yazılmaz
            docs["hourly"] = {"generated": _iso(now), "radar_time": _iso(t0) if t0 else None,
                              "sources": sorted({m for v in models.values() for m in v}), "districts": out,
                              "yagis_esit": dict(src.ESIT), "sst_yedek": yedek}
            kucult(docs["hourly"])
            docs["hourly"]["yaklasan"] = yaklasan.build(out, main, sst, now, yedek)          # özet, gösterilen saatlerle aynı süreyi anlatsın
            k = net.guvenli("Kar haritası", errors, lambda: _kar_harita(models, sst, now, errors))
            if k:                                              # hesap yapılamadıysa uygulamada önceki harita kalır, kayda "hata" yazılır
                docs["karharita"] = {"generated": _iso(now), **k}
            docs["kar_guncel"] = kar_harita.ozet(k, _iso(now))
    _sigdir(docs)
    return docs


def _kar_harita(models: dict, sst: float, now: datetime, errors: list[str]) -> dict:
    """Önce ilçe noktalarıyla bakılır; yağan, gelen ya da yerde duran kar varsa ek noktalar da indirilip harita sıklaştırılır."""
    if not kar_harita.gerekli(models):
        return {"var": False}
    k = kar_harita.build(models, src.YUKSEK, sst, now)
    if k["var"] and (ek := net.guvenli("Kar haritasının ek noktaları", errors, lambda: src.open_meteo(kar_harita.EK), {})):
        k = kar_harita.build(models | ek, src.YUKSEK, sst, now)
    return k


def kucult(h: dict) -> None:
    """Uygulamanın okumadığı alanlar yazılmaz; belge yine de sınırı aşarsa bütün ilçelerin son saatleri altışar altışar atılır, en az 48 saat kalır."""
    for x in h["districts"].values():
        x["rows"] = [{k: v for k, v in r.items() if k not in ("lo", "hi", "src", "n")} for r in x["rows"]]
    while len(json.dumps(_nan_to_none(h), ensure_ascii=False, separators=(",", ":")).encode()) > LIMIT and (n := max(len(x["rows"]) for x in h["districts"].values())) > 48:
        for x in h["districts"].values():
            x["rows"] = x["rows"][:n - 6]


def _florya_radar(yer: dict, d: dict, now: datetime, frames: list, stack: np.ndarray, errors: list[str]) -> dict:
    """Radar sekmesinin Florya bölümü ve Karadeniz bandı"""
    x, y = radar.to_xy(yer["lat"], yer["lon"])
    try:
        tepe = radar.bulut_tepesi(frames[-1], x, y)
    except (FetchError, OSError, ValueError) as e:
        errors.append(f"Bulut yüksekliği: {e}")
        tepe = None
    out = {"florya": nowcast.nokta_yorumu(yer["name"], yer["nowcast"], frames[-1].time, now, yer["rows"], tepe)}
    s = yer["rows"][0]["fs"] if yer["rows"] else None
    tur = None if s is None else "kar" if s >= .6 else "sulu kar" if s >= .3 else "yağmur"
    out["bant"] = bant.bul(stack, (yer["lat"], yer["lon"]), yer["name"], d.get("yon"), d.get("fark"), tur, frames[-1].time)
    return out


def kar_belgesi(rep: dict) -> dict[str, dict]:
    """Rapor → {snow: uygulamanın okuduğu belge, history: karne ve bildirim için saklanan özet}"""
    slim = ("date", "lead", "p", "p_ensemble", "base", "source", "confidence", "reasons", "p_heavy", "p_accum")
    days = []
    for d in rep["days"]:
        r = {k: d.get(k) for k in slim}
        for k in ("p", "p_ensemble", "base", "p_heavy", "p_accum"):
            r[k] = round(r[k], 3) if r[k] is not None else None
        e = d.get("ens") or {}
        r["t850"] = round(e["t850_min_mean"], 1) if e.get("t850_min_mean") is not None else None
        r["points"] = {k: round(v, 2) for k, v in (e.get("p_snow_point") or {}).items()}
        r["models"] = {k: round(v["p_snow"], 2) for k, v in (e.get("models") or {}).items()}
        days.append(r)
    com = rep["commentary"]
    doc = {"generated": rep["generated"], "days": days, "commentary": com, "watch": watch.build(rep),
           "signals": [{k: s.get(k) for k in ("key", "title", "value", "status", "text")} for s in rep["signals"]],
           "events": rep["outbreak"]["events"], "sst": rep["sst"], "errors": rep["errors"], "method": rep["method"],
           "points": rep["points"], "yorum": rep.get("yorum", {}), "erken": rep.get("erken", {}), "karar": rep.get("karar"), "gunluk": rep.get("gunluk") or [], "weeks": rep["weeks"], "lagged": rep["lagged"],
           "hareket": rep.get("hareket"), "yollar": rep.get("yollar"), "mjo": rep.get("mjo"), "ssw": rep.get("ssw")}
    today = today_local().isoformat()
    hist = {"date": today, "generated": rep["generated"], "verdict": com.get("verdict"),
            "aday": {k: (com.get("aday") or {}).get(k) for k in ("start", "end", "peak", "p", "base", "hafta", "hp", "hbase")},
            "p": {d["date"]: d["p"] for d in days if d["source"] != "rejim"}, "base": {d["date"]: d["base"] for d in days}}
    # Yeni yöntem kendi sürümünde değerlendirilir. Kısmi günler dışarıda.
    analysis = rep.get("yorum") or {}
    hist["yorum1"] = {
        "day": {a["date"]: a["city"] for a in analysis.get("days", []) if a.get("hours")==24},
        "ec": {w["start"]: round(w["p"],3) for w in rep["weeks"] if w.get("p") is not None and w.get("base") is not None},
        "week": {a["start"]: a["any"] for a in analysis.get("weeks", []) if "any" in a},
    }
    an = {r["ad"]: r["baslangic"] for r in kaynak.liste()}
    hist["kosu_an"] = {ad: an.get(ensemble.AD[kod]) for kod, ad, _ in (ECMWF, AIFS, GEFS, GEM)}      # haber kararı: başlangıcı bilinmeyen model destek sayılmaz
    hist["mod"] = {}                                           # model model kar payı: hangisinin daha iyi bildiği kış sonunda ölçülebilsin
    for d in days:
        for m, p in d["models"].items():
            hist["mod"].setdefault(m, {})[d["date"]] = p
    k = rep.get("karar") or {}
    hist["iddia"] = [{"u": ad == "uzak", **{x: k[ad][x] for x in ("start", "end", "pay", "isabet")}} for ad in ("yakin",) if ad in k and k[ad]["isabet"] >= .25]
    H = (rep.get("hareket") or {}).get("haftalar") or []
    hist["iddia"] += [{"u": True, "start": w["start"], "end": w["end"], "pay": None, "isabet": w["kar"]["p"]} for w in H if w["duzey"] == "hareketli"]
    hist["hareket"] = {w["start"]: [w["puan"]] for w in H}
    hist["kosu"] = (rep.get("hareket") or {}).get("kosu")
    hist["ec46"] = {w["start"]: {k: round(v, 2) for k, v in w["z"].items() if v is not None} for w in rep["weeks"] if w.get("z")}      # Avrupa modelinin geçmişi başka yerde saklanmıyor
    if v := rep.get("ssw"):                                    # kış sonunda "SSW olacak" dediğimizin tutup tutmadığı ölçülebilsin
        hist["ssw"] = {"asama": v["asama"], "p": {x["start"] + "/" + x["end"]: [x["pay"], x["p"]] for x in v["ihtimal"]}}
    hist["hafta"] = {w["start"]: [round(w["p"], 3), round(w["base"], 3)] for w in rep["weeks"]}
    return {"snow": doc, "history": hist}


def gercek_kar(g: dict | None) -> dict[str, float]:
    """{gün: cm}: ERA5 toplamı; bir havalimanında en az 3 saat kar yağdıysa en az 1 (ERA5 dar bantları kaçırır). Uygulamadaki karne ile aynı ölçü."""
    g = g or {}
    kar = {d: v for d, v in (g.get("days") or {}).items() if v is not None}
    for d, x in (g.get("hava") or {}).items():
        if any(v[0] >= 3 for v in x.values()):
            kar[d] = max(kar.get(d, 0), 1.0)
    return kar


def takip(har: dict | None, weeks: list[dict], gecmis: list[dict], kar: dict | None, bugun: date, mjo: dict | None = None, baska: dict | None = None) -> tuple[dict, dict] | None:
    """(kayıt, belge): son kayıt yeni koşularla ilerletilir. Kayıt yoksa elde olan üç koşuyla baştan kurulur.

    baska: öteki model ailelerinin aynı döneme bakışı (`destek.load`)."""
    pen = (har or {}).pop("pen", None)
    eski = next((h["takip"] for h in sorted(gecmis, key=lambda h: h.get("generated") or h.get("date", ""), reverse=True) if h.get("takip")), None)
    if not pen:                                                # koşu alınamadı: kayıt olduğu gibi kalır
        return (eski, None) if eski else None
    S = eski
    baska = baska or {"ec46": destek.ec46(weeks)}
    pen = [(date.fromisoformat(x["kosu"]), [w | {"c": date.fromisoformat(w["c"])} for w in x["P"]]) for x in pen]
    S = sistem_takip.ilerlet(S, pen, baska, bugun, mjo, har.get("haftalar") or ())
    bilinen = {o["id"] for o in (eski or {}).get("olay", [])}
    for o in S["olay"]:                                        # koşunun tarihi ile uygulamanın onu ilk gördüğü gün ayrı şeydir
        if o["id"] not in bilinen:
            o["gor"] = str(bugun)
    S = sistem_takip.sonucla(S, kar or {})
    return S, sistem_takip.belge(S, weeks, bugun, mjo)


def snow_docs(errors: list[str], gecmis: list[dict] = (), ham: dict | None = None) -> dict[str, dict]:
    """ham: yalnız 35 günlük deneysel analiz açıkken verilir; hesabın ara değerleri oraya kopyalanır, belgeler değişmez."""
    rep = _nan_to_none(build_report(ham) if ham is not None else build_report())
    if ham is not None:
        ham["rep"] = rep
    errors.extend(rep["errors"])
    if not any(d.get("ens") for d in rep["days"]):
        errors.append("Kar raporu: hiçbir ensemble modeli alınamadı, eski rapor korunuyor.")
        return {}
    out = kar_belgesi(rep)
    hist = out["history"]
    out["snow"]["profil"] = net.guvenli("GFS dikey profil",errors,profil.load,[])

    def saat():                                                # saatlik modelin karnesi: havalimanlarında ne dediğimiz saklanır
        now, yer = simdi(), list(metar.HAVALIMANI.values())
        atm = src.open_meteo(yer)
        hist["an"] = now.replace(minute=0, second=0, microsecond=0).isoformat()
        hist["saat"] = {p.key: [[r["t"][:13], r["p"], r["pk"], r["sf"]] for r in hourly.build(atm.get(p.key, {}), now, None, None, 72, rep["sst"]["sst"])]
                        for p in yer}

    def gozlem():                                              # biri alınamazsa belge yazılmaz, uygulamada önceki karne kalır
        out["gozlem"] = g = karne.observed(today_local()) | karne.havalimani(today_local(), gecmis) | {"sinama": karne.sinama()}
        hist["hava"] = dict(list(g["hava"].items())[-8:])        # her günün kaydı 8 günü taşır; yedek kaynağa düşülürse karne bunlardan tamamlanır
        if metar.YEDEK:
            errors.append("Havalimanı gözlemi: ana kaynak yanıt vermedi, yedek kaynak kullanıldı. Saatlik karne bu raporda yalnız son 8 günü kapsıyor.")

    def diy():
        d = diyagram.build(today_local())
        hist["soguk8"] = {g["date"]: g["p5"] for g in d["gunler"]}
        errors.extend(f"Diyagram: {e}" for e in d["eksik"])
        out["diyagram"] = d
    net.guvenli("Saatlik karne kaydı", errors, saat)
    net.guvenli("Gerçekleşen kar (karne)", errors, gozlem)
    if a := net.guvenli("Haftalık anomali haritası", errors, lambda: anomali.build(today_local())):
        out["anomali"] = a
    net.guvenli("Diyagram", errors, diy)
    baska = net.guvenli("Bağımsız model desteği", errors, lambda: destek.load(rep["weeks"], errors), None)
    if ham is not None:                                        # deneysel analiz: takip kaydının son koşuda hangi pencereyle eşleştiği gösterilebilsin
        ham["pen"] = ((out["snow"].get("hareket") or {}).get("pen") or [None])[-1]
    if t := net.guvenli("Sistem takibi", errors, lambda: takip(out["snow"]["hareket"], rep["weeks"], gecmis, gercek_kar(out.get("gozlem")), today_local(), rep.get("mjo"), baska)):
        hist["takip"], out["snow"]["takip"] = t
    # hafta listesi, erken takip ve başlık bildirimle aynı kararı okur; kayıt yoksa "doğrulandı" denmez
    net.guvenli("Erken sistem kararı", errors, lambda: uyari.uygula(out["snow"], hist.get("takip"), today_local()))
    out["snow"]["gozum"] = z = net.guvenli("Gözüm bu haftada", errors, lambda: gozum.build(out["snow"], gecmis), None)
    if z:
        hist["gozum"] = [z["start"], z["duzey"]]
    out["snow"]["uzman"] = net.guvenli("Uzman tahmini", errors, lambda: uzman.build(rep, out.get("anomali"), gecmis), {})
    out["snow"]["jet_ok"] = net.guvenli("GEFS jet ve Ege",errors,lambda: jet.attach(out["snow"],today_local()),False)
    from . import veri43
    net.guvenli("Deneysel atmosfer göstergeleri", errors, lambda: veri43.attach(out))
    if not out["snow"]["jet_ok"] and out["snow"].get("erken"):
        out["snow"]["erken"]["now"].append("Jet ve Ege verileri eksik. Bu iki gösterge değerlendirmeye alınmadı.")
    errors.extend(e for e in net.bayat() if e.split(":")[0] not in {x.split(":")[0] for x in errors})
    out["snow"]["kaynaklar"] = kaynak.liste()
    return out


PATHS = {"radar_info": "radar/info", "radar_past": "radar/past", "radar_ust": "radar/ust", "radar_sim": "radar/sim", "hourly": "forecast/hourly",
         "snow": "forecast/snow", "gozlem": "forecast/gozlem", "florya": "forecast/florya",
         "anomali": "forecast/anomali", "diyagram": "forecast/diyagram", "karharita": "forecast/karharita"}


def kar_payi(docs: dict) -> float | None:
    """Florya'nın ilk saatindeki kar payı: arşivdeki radar karelerinin kar mı yağmur mu olduğunu söyler"""
    R = ((docs.get("hourly") or {}).get("districts", {}).get(FLORYA) or {}).get("rows") or []
    return R[0].get("fs") if R else None


def build(part: str, out: str, history: str | None = None, arsivle: bool = True, gunluk35: str | None = None, gunluk35_gecmis: str | None = None) -> dict:
    """Belgeleri yazar; {files: [{path, file_path, bytes}], errors, partial, bildirim} döner.

    bildirim: telefona gönderilmeye değer değişiklik varsa metni, yoksa None (eksik raporda hep None).

    nobet: 48 saat içinde kar bekleniyorsa radarın kendi kendine tazeleneceği aralık (havadrm/nobet.py), yoksa None.

    arsiv: yağış varsa saklanacak radar kareleri; `files`tan ayrı bir çağrıyla yazılır, yazılamazsa uygulama etkilenmez.

    partial: kar raporunda ağır kaynakların çoğu eksik; daha yeni tarihli tam bir rapor varsa üzerine yazılmamalı.

    gunluk35: klasör verilirse 35 günlük deneysel analiz oraya yazılır (havadrm/gunluk35.py); öteki belgeler ve bildirim aynı kalır.
    gunluk35_gecmis: önceki sabahın deneysel kaydı; verilirse saklanacak yeni kayıt `gunluk35.belge` içinde döner, `files` içine girmez.
    """
    dst = Path(out)
    dst.mkdir(parents=True, exist_ok=True)
    net.STALE.clear()
    docs: dict[str, tuple[str, dict]] = {}
    all_errors: list[str] = []
    partial = False
    gecmis = karne.read_history(history) if history else []
    ham = {} if gunluk35 and part != "radar" else None
    for name, fn in (("radar", radar_docs), ("kar", lambda e: snow_docs(e, gecmis) if ham is None else snow_docs(e, gecmis, ham))):
        if part not in (name, "hepsi"):
            continue
        errors: list[str] = []
        for k, d in net.guvenli("Radar bölümü" if name == "radar" else "Kar raporu", errors, lambda: fn(errors), {}).items():
            docs[k] = (PATHS.get(k) or ("radar_karne/" + d["t"][:16].replace(":", "") if k == "radar_karne" else "kar_guncel/" + d["t"][:16].replace(":", "") if k == "kar_guncel" else "history/" + d["date"]), d)
        if name == "kar":
            partial = sum(e.startswith(("Ensemble", "Bloklama", "Vorteks", "Soğuk hava", "Sistem deseni")) for e in errors) >= 3 or ("snow" in docs and not docs["snow"][1].get("karar"))
            if "snow" in docs:
                docs["snow"][1]["partial"] = partial
        uret = lambda k: docs[k][1].get("generated") if k in docs else None      # bu çalıştırma neyi yeniledi: uygulama başarısız denemeyi buradan anlar
        docs["status_" + name] = ("meta/" + name, {"generated": _iso(simdi()), "errors": errors, "kaynaklar": kaynak.liste()} | ({"radar": uret("radar_info"), "saatlik": uret("hourly")} if name == "radar" else {"rapor": uret("snow")}))
        all_errors += errors
    w = nobet.pencere(docs["hourly"][1] if "hourly" in docs else None, docs["snow"][1]["days"] if "snow" in docs else None, simdi())
    if "hourly" in docs:
        docs["hourly"][1]["nobet"] = w
    if "snow" in docs:
        docs["snow"][1]["nobet"] = w                           # radar tek başına tazelenince günlük olasılıktan gelen aralık kaybolmasın
    # yeni rapor kar görmüyorsa eski nöbet aralığı da silinir; belge üretilemediyse eldeki aralık korunur
    if part != "radar" and (w or "snow" in docs and "hourly" in docs):
        eski = json.loads((dst / "nobet.json").read_text()) if (dst / "nobet.json").exists() else {}
        (dst / "nobet.json").write_text(json.dumps({**eski, "pencere": w} if w else {k: v for k, v in eski.items() if k != "pencere"}))
    manifest = []
    for k, (path, d) in docs.items():
        f = dst / f"{k}.json"
        f.write_text(json.dumps(_nan_to_none(d), ensure_ascii=False, separators=(",", ":")))
        manifest.append({"path": path, "file_path": str(f.resolve()), "bytes": f.stat().st_size})
    note = None
    if history and not partial and "history" in docs:
        h = docs["history"][1]
        note = karne.alert(h, gecmis)
        if not note and "snow" in docs and (note := hareket.haber(docs["snow"][1].get("hareket"), gecmis, karne.read_sessiz(history), h.get("takip"), today_local())):
            for w in docs["snow"][1]["hareket"]["haftalar"]:
                if w.pop("haber", None):
                    h["hareket"][w["start"]].append(1)                # bu hafta için bir daha haber verilmesin
            (dst / "history.json").write_text(json.dumps(_nan_to_none(h), ensure_ascii=False, separators=(",", ":")))
    A = net.guvenli("Radar arşivi", all_errors, lambda: radar_arsiv.paketle(dst, kar_payi({k: d for k, (_, d) in docs.items()})), []) if arsivle else []
    sonuc = {"files": manifest, "arsiv": A, "errors": all_errors, "partial": partial, "bildirim": note, "nobet": w,
            "arsiv_hata": sorted(ensemble.ARSIV_HATA)}
    if ham is not None:                                        # bildirim kararı verildikten sonra: analiz yalnız okur, hatası raporu etkilemez
        from . import gunluk35 as g35
        sonuc["gunluk35"] = g35.gunun_raporu(gunluk35, ham, {k: d for k, (_, d) in docs.items()}, partial, all_errors, gunluk35_gecmis)
    return sonuc
