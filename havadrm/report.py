"""Tüm kaynakları birleştirip JSON'a hazır kar potansiyeli raporu üretir."""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta

from .analysis import erken, yorum, blocking, candidate, commentary, explain, gunluk, hareket, lagged, mjo_uyari, outbreak, polar, senaryo, snow, ssw, systems, yollar
from .analysis.climatology import Climatology, load_era5_snow
from .analysis.regime import RegimeModel
from . import net
from . import kaynak
from .config import AIFS, AIFS_FROM, AVRUPA, ECMWF, GEFS, GEM, HORIZON_DAYS, POINTS, now_local, today_local
from .net import FetchError
from .sources import ensemble, marine, mjo, stratosphere, teleconnections

log = logging.getLogger("havadrm")


def ensemble_weight(lead: int) -> float:
    """Ensemble olasılığının normal değere karşı ağırlığı.

    GEFSv12'nin 2000–2019 kışlarındaki 257 eski tahmininde ölçüldü (araclar/vade_olcum.py): en iyi ağırlık 2–6. günde ≈ 1,
    9–13. günde ≈ 0.67 (üye sayısı farkı düzeltilmiş), 16. günden sonra sıfırdan ayırt edilemiyor (%90 üst sınır ≈ 0.10–0.16).
    """
    if lead <= 13:
        return min(0.97, 0.97 - 0.025 * (lead - 1))
    return {14: 0.45, 15: 0.30}.get(lead, 0.10)


def _safe(fn, name: str, errors: list[str], default=None):
    return net.guvenli(name, errors, fn, default)


def build_report(ham: dict | None = None) -> dict:
    """ham verilirse model başına günlük değerler içine konur (`gunluk35.girdi` okur); hesap değişmez, yeni istek çıkmaz."""
    errors: list[str] = []
    net.STALE.clear()
    kaynak.temizle()
    today = today_local()

    tele = _safe(teleconnections.load_all, "CPC teleconnection", errors, {}) or {}
    rmm = _safe(mjo.load, "MJO RMM", errors, []) or []
    # SSW yorumu mevsimin başından bakar; öteki okuyucular son 45 günü kullanır
    kis = _safe(lambda: stratosphere.load(min(170, max(75, (today - date(today.year - (today.month < 8), 10, 20)).days))), "Stratosfer (GFS 10 hPa)", errors, []) or []
    strat = [s for s in kis if s["date"] >= today - timedelta(days=45)]
    sst = marine.load()
    if marine.yedek_mi(sst):
        errors.append("Deniz sıcaklığı: güncel ölçüm alınamadı, iklim normali kullanıldı")
    errors += [f"{k.upper()} tahmini: {v['tahmin']}, kullanılmadı" for k, v in tele.items() if v.get("tahmin") not in (None, "güncel")]
    clim = Climatology(_safe(load_era5_snow, "ERA5 klimatoloji", errors, {}) or {})

    # --- ensemble ------------------------------------------------------------
    models_daily: dict[str, dict] = {}
    uye_gun: dict[str, dict] = {}
    deniz = lambda d: marine.outlook(sst["sst"], today, d)
    for code, name, ndays in (ECMWF, GEFS):                     # indirme ve günlük dönüşüm birlikte korunur: bir modelin bozuk alanı ötekini düşürmesin
        def oku(c=code, n=ndays, name=name):
            p = ensemble.load(c, forecast_days=n)
            if ham is not None:                             # 35 günlük deneysel analiz dönemleri tek koşudan okur
                ham.setdefault("kar_ek", {})[name] = [snow.model_daily(x, deniz, True) for x in ensemble.kollar(c, forecast_days=n)]
                ham.setdefault("gecis_ek", {})[name] = outbreak.kollar(c, n, True)
            return p, snow.model_daily(p, deniz, ham is not None)
        pts, gun = _safe(oku, f"Ensemble {name}", errors) or (None, None)
        if gun:
            models_daily[name] = gun
            uye_gun[name] = _safe(lambda p=pts: gunluk.uyeler(p, deniz), f"Gün gün tahmin {name}", errors) or {}
    # AIFS ve GEM istek sınırı olan kaynaktan gelir: alınamazsa rapor eksik sayılmaz, kalan modellerle sürer
    for kod, ad, n in (AIFS, GEM):
        try:
            pts = ensemble.load(kod, forecast_days=n)
            gun = snow.model_daily(pts, deniz, ham is not None)
            uye = _safe(lambda: gunluk.uyeler(pts, deniz), f"Gün gün tahmin {ad}", errors) or {}
            bas = today + timedelta(days=AIFS_FROM if ad == AIFS[1] else senaryo.GEM_FROM)
            models_daily[ad], uye_gun[ad] = gun, {d: r for d, r in uye.items() if d >= bas}
        except Exception as e:  # noqa: BLE001 — ek modelin hatası raporu düşürmesin
            log.warning("%s alınamadı, kalan modellerle sürülüyor: %s", ad, e)
    ecmwf = models_daily.get(ECMWF[1], {})
    gefs = models_daily.get(GEFS[1], {})
    # ECMWF ufku içinde ağırlığın yarısı Avrupa'nın (AIFS_FROM'dan sonra IFS ile AIFS yarı yarıya), kalanı GEFS'in; GEM_FROM'dan sonra o yarıyı GEM ile paylaşır.
    # Sonrasında GEFS tek başına (uzatılmış)
    # ECMWF alınamazsa GEFS ilk 15 günde yine tam ağırlıklı kullanılır (klimatolojiye düşülmez)
    # ECMWF'nin 15 günü +14'te biter; +15. gün, ona uzanan modellerle (GEFS, GEM) hesaplanır (senaryo.modeller ile aynı liste)
    core_last = today + timedelta(days=commentary.GUN_VADESI)
    core = snow.combine_models({k: v for k, v in {
        ECMWF[1]: ecmwf,
        GEFS[1]: {d: r for d, r in gefs.items() if d <= core_last},
        AIFS[1]: {d: r for d, r in models_daily.get(AIFS[1], {}).items() if today + timedelta(days=AIFS_FROM) <= d <= core_last},
        GEM[1]: {d: r for d, r in models_daily.get(GEM[1], {}).items() if today + timedelta(days=senaryo.GEM_FROM) <= d <= core_last},
    }.items() if v}, half=AVRUPA)
    ext_only = snow.combine_models({GEFS[1] + " (uzatılmış)": {d: r for d, r in gefs.items() if d > core_last}})

    # (istek sınırı dolarsa önce bağlam verileri eksilsin diye blok ve vorteksten önce çekilir)
    # --- Türkiye'ye sistem gelişi: bölgesel desen, 46 günlük tahmin, gecikmeli etkiler ---
    sy_models = {}
    uyeli = lambda ad: () if ham is None else (ham.setdefault(ad, {}),)         # 35 günlük deneysel analiz aynı okumanın üye değerlerini de saklar
    for code, name, ndays in (ECMWF, GEFS):
        v = _safe(lambda c=code, n=ndays: systems.load(c, n, *uyeli("desen_uye")), f"Sistem deseni {name}", errors)
        if v:
            sy_models[name] = v
    sysd = systems.combine(sy_models)
    weeks = _safe(systems.load_weeks, "ECMWF 46 günlük tahmin", errors, []) or []

    # --- bloklama (Tibaldi–Molteni, 10–60°D) -----------------------------------
    blk_models = {}
    for code, name, ndays in (ECMWF, GEFS):
        b = _safe(lambda c=code, n=ndays: blocking.load(c, n, *uyeli("blok_uye")), f"Bloklama {name}", errors)
        if b:
            blk_models[name] = b
    blk = blocking.combine(blk_models)  # ECMWF ufku içinde iki model ortalaması, sonrasında GEFS

    # --- kutup dinamiği: vorteks geometrisi + soğuk hava boşalmaları -------------
    vortex_ens = {}
    for code in ("ecmwf_ifs025", "gfs05"):
        lvl, name, _ = polar.LEVELS[code]
        v = _safe(lambda c=code: polar.load(c), f"Vorteks {name} {lvl} hPa", errors)
        if v:
            vortex_ens[code] = v
    ob_models = {}
    for code, name, ndays in (ECMWF, GEFS):
        o = _safe(lambda c=code, n=ndays: outbreak.load(c, n, ham is not None), f"Soğuk hava boşalması {name}", errors)
        if o:
            ob_models[name] = o
    ob = outbreak.combine(ob_models)
    ob_events = outbreak.events({d: r for d, r in ob.items() if (d - today).days <= commentary.GUN_VADESI})
    strat_gfs = bool(strat)
    if not strat and "ecmwf_ifs025" in vortex_ens:
        # GFS deterministik alınamadıysa vorteks özetini ECMWF ensemble medyanından kur
        strat = [{"date": d, "u": r["u60_q"][1], "clim": stratosphere.climatology(d)[0],
                  "clim_sd": stratosphere.climatology(d)[1], "forecast": True}
                 for d, r in vortex_ens["ecmwf_ifs025"].items()]

    lag_signals = lagged.detect(today, strat, rmm, sysd)

    # --- rejim ---------------------------------------------------------------
    regime = RegimeModel(clim, tele, rmm, strat) if tele else None

    days = []
    for i in range(HORIZON_DAYS + 1):
        d = today + timedelta(days=i)
        lead = i
        prior = regime.prior(d) if regime else {"base": clim.base_rate(d), "lift": 1.0,
                                                 "p": clim.base_rate(d), "components": []}
        # Normal değer, 46 günlük tahmin ve sınanmış gecikmeli etkilerle düzeltilir
        f_week, f_lag = systems.week_factor(weeks, d), lagged.factor(lag_signals, d)
        p_prior = systems.odds_mul(prior["p"], f_week * f_lag)
        sy = sysd.get(d)
        e = core.get(d)
        source = "ensemble"
        if e is None:
            e = ext_only.get(d)
            source = "uzatılmış ensemble" if e else "rejim"
        if e is not None:
            w = ensemble_weight(lead)
            pe = e["p_snow"]
            if source == "uzatılmış ensemble" and sy:
                # 16. günden sonra modelin kendi karı yerine yarı yarıya, daha iyi tahmin edilen basınç deseni
                pe = 0.5 * pe + 0.5 * sy["p_pattern"]
            p = w * pe + (1 - w) * p_prior
        else:
            w = 0.0
            p = p_prior
        b = blk.get(d)
        o = ob.get(d)
        reasons = ((explain.ensemble_reasons(e, sst) if e else [])
                   + candidate.day_reason({"system": sy})
                   + (explain.blocking_reasons(b, e) if b else [])
                   + (explain.outbreak_reasons(o) if o else [])
                   + explain.regime_reasons(prior))
        cat = explain.category(p, prior["base"])
        days.append({
            "date": d.isoformat(),
            "lead": lead,
            "p": p,
            "p_ensemble": e["p_snow"] if e else None,
            "p_regime": prior["p"],
            "p_heavy": e.get("p_heavy") if e else None,
            "p_accum": e.get("p_accum") if e else None,
            "base": prior["base"],
            "lift": prior["lift"],
            "weight_ensemble": w,
            "source": source,
            "category": cat,
            "confidence": _confidence(lead, source, e),
            "reasons": reasons,
            "ens": _slim(e) if e else None,
            "block": b,
            "system": sy,
            "p_prior": p_prior,
            "outbreak": {k: o[k] for k in ("p_gate", "p_ne", "p_nw", "p_siberian", "p_reach", "p_reach_ist", "p_reach_ist_ne",
                                           "p_reach_ist_nw", "p_turkey_cold", "p_ist",
                                           "kirim_t850", "balkan_t850", "sh_west")} if o else None,
        })

    potentials = sorted([x for x in days if x["category"] != "Düşük" and 0 <= x["lead"] <= commentary.GUN_VADESI],
                        key=lambda x: -x["p"])
    mjo_now = rmm[-1] if rmm else None
    cards = explain.signal_cards(tele, mjo_now, regime.mjo_lifts if regime else {},
                                 regime.vortex if (regime and strat_gfs) else {},
                                 regime.lifts if regime else {}, sst)
    extra = []
    if vortex_ens:
        extra.append(explain.polar_vortex_card(vortex_ens, today))
    if ob:
        extra.append(explain.outbreak_card(ob, ob_events, today))
    if blk:
        extra.append(explain.blocking_card(blk, today))
    cards[4:4] = extra

    errors += net.bayat()
    if ham is not None:
        ham.update(kar=models_daily, gecis=ob_models, blok=blk_models, desen=sy_models)

    rep = {
        "generated": now_local().isoformat(timespec="minutes"),
        "location": "İstanbul",
        "points": [{"key": p.key, "name": p.name, "lat": p.lat, "lon": p.lon} for p in POINTS],
        "headline": _headline(days, potentials, cards),
        "days": days,
        "potential_days": [x["date"] for x in potentials],
        "signals": cards,
        "series": _series(tele, rmm, regime, strat if strat_gfs else [], today),
        "polar": {code: [{"date": d.isoformat(), **r, "clim": stratosphere.climatology(d)[0] if r["level"] == 10 else None}
                         for d, r in v.items()] for code, v in vortex_ens.items()},
        "outbreak": {"days": [{"date": d.isoformat(), **{k: r[k] for k in ("p_gate", "p_ne", "p_nw", "p_siberian",
                                                                           "p_reach", "p_reach_ist", "p_turkey_cold", "sh_center",
                                                                           "sh_west", "kirim_t850", "balkan_t850")}}
                              for d, r in ob.items()],
                     "events": ob_events},
        "climatology": _clim_info(clim, regime),
        "sst": sst,
        "weeks": weeks,
        "lagged": lagged.summary(today, strat, lag_signals),
        "errors": errors,
        "method": METHOD_NOTES,
    }
    rep["karar"] = _safe(lambda: senaryo.build(today, lambda d: marine.outlook(sst["sst"], today, d), clim.base_rate,
                                              lambda d: systems.week_factor(weeks, d)), "Karar ve senaryo", errors)
    rep["hareket"] = _safe(lambda: hareket.build(weeks) if ham is None else hareket.build(weeks, uye=ham.setdefault("hareket_uye", {})), "Uzak hafta hareketi", errors)
    hareket.basliga(rep["karar"], rep["hareket"])
    rep["ssw"] = _safe(lambda: ssw.topla(today, [(s["date"], s["u"]) for s in kis or strat], vortex_ens.get("ecmwf_ifs025"), rep["hareket"], errors,
                                         max((s["date"] for s in kis if not s["forecast"]), default=date.min)), "SSW yorumu", errors)
    # İkon, miktar ve takvim aynı gün için aynı üye kimliklerini kullansın.
    def gunler():
        secim = {}
        for d, r in core.items():
            for name in r["models"]:
                if d not in uye_gun.get(name, {}):
                    continue
                ids = models_daily[name][d]["_rows"][0]
                secim.setdefault(name, {})[d] = {k: v[ids] for k, v in uye_gun[name][d].items()}
        return gunluk.build(secim, today, {date.fromisoformat(d["date"]): d["p"] for d in days}, AVRUPA)
    rep["gunluk"] = _safe(gunler,
                          "Gün gün tahmin", errors, [])
    rep["mjo"] = _safe(lambda: mjo_uyari.build(rmm, today), "MJO uyarısı", errors)
    for w in (rep["hareket"] or {}).get("haftalar", []):
        w["mjo"] = ((rep["mjo"] or {}).get("gun") or {}).get((date.fromisoformat(w["start"]) + timedelta(days=3)).isoformat())
    rep["yollar"] = _safe(lambda: yollar.build([ECMWF, AIFS, GEFS]), "Soğuğun yolu", errors)
    rep["commentary"] = commentary.build(rep)
    rep["yorum"] = _safe(lambda: yorum.build(rep, models_daily), "Gün ve hafta analizi", errors, {})
    rep["erken"] = _safe(lambda: erken.build(rep, today, ob), "Erken takip", errors, {})
    return rep


def _confidence(lead: int, source: str, e: dict | None) -> str:
    if source == "rejim":
        return "Eğilim"
    if source == "uzatılmış ensemble":
        return "Düşük"
    spread = (e or {}).get("model_spread")
    if spread is None:                                       # tek model: kıyaslanacak ikinci görüş yok
        return "Orta" if lead <= 3 else "Düşük"
    if lead <= 3 and spread < 0.25:
        return "Yüksek"
    if lead <= 7 and spread < 0.35:
        return "Orta"
    return "Düşük"


def _slim(e: dict) -> dict:
    keys = ("p_snow", "p_heavy", "p_accum", "p_cold", "p_precip", "p_soguk_yagis", "p_sea_effect", "p_ne_flow", "t850_min_mean",
            "t2_min_mean", "t2_max_mean", "precip_mean", "snow_p90_any", "wdir850", "p_snow_point",
            "snow_mean_point", "model_spread", "members", "models")
    out = {k: e[k] for k in keys if k in e}
    if "wdir850" in out:
        out["wdir850_txt"] = explain.compass_tr(out["wdir850"])
    return out


def _headline(days: list[dict], potentials: list[dict], cards: list[dict]) -> dict:
    support = [c["title"] for c in cards if c["status"] == "destekliyor"]
    against = [c["title"] for c in cards if c["status"] == "aleyhte"]
    best = max(days, key=lambda x: x["p"]) if days else None
    if best and best["category"] != "Düşük":
        txt = (f"Önümüzdeki {HORIZON_DAYS} günde en güçlü kar sinyali {best['date']} için "
               f"(%{round(100 * best['p'])}, {best['category'].lower()} potansiyel, güven: {best['confidence'].lower()}).")
    else:
        txt = f"Önümüzdeki {HORIZON_DAYS} günde belirgin bir kar sinyali yok."
    if support:
        txt += " Destekleyen büyük ölçek sinyalleri: " + ", ".join(support) + "."
    if against:
        txt += " Aleyhte olanlar: " + ", ".join(against) + "."
    return {"text": txt, "best": best["date"] if best else None, "best_p": best["p"] if best else None,
            "count_potential": len(potentials)}


def _series(tele: dict, rmm: list[dict], regime: RegimeModel | None, strat: list[dict], today: date) -> dict:
    start = today - timedelta(days=60)
    out: dict = {}
    for k, v in tele.items():
        obs = [{"date": d.isoformat(), "v": x} for d, x in v["observed"] if d >= start]
        fc = v.get("forecast")
        fcs = []
        if fc:
            for i, d in enumerate(fc["dates"]):
                mem = fc["members"][i] if fc["members"] else []
                mem_sorted = sorted(mem)
                q = (lambda f: mem_sorted[min(len(mem_sorted) - 1, int(f * len(mem_sorted)))] if mem_sorted else None)
                fcs.append({"date": d.isoformat(), "v": fc["mean"][i], "lo": q(0.1), "hi": q(0.9)})
        init = v.get("init")
        out[k] = {"observed": obs, "forecast": fcs, "init": init.isoformat() if init else None, "tahmin": v.get("tahmin")}
    if rmm:
        recent = [r for r in rmm if r["date"] >= today - timedelta(days=40)]
        track = regime.track if regime else rmm
        ext = [r for r in track if r.get("extrapolated")][:15]
        out["mjo"] = {
            "observed": [{"date": r["date"].isoformat(), "x": r["rmm1"], "y": r["rmm2"], "phase": r["phase"],
                          "amp": r["amp"]} for r in recent],
            "extrapolated": [{"date": r["date"].isoformat(), "x": r["rmm1"], "y": r["rmm2"], "phase": r["phase"],
                              "amp": r["amp"]} for r in ext],
        }
    if strat:
        out["vortex"] = [{"date": s["date"].isoformat(), "u": s["u"], "clim": s["clim"],
                          "forecast": s["forecast"]} for s in strat]
    return out


def _clim_info(clim: Climatology, regime: RegimeModel | None) -> dict:
    info = {"snow_days_per_year": clim.winter_days_per_season(), "years": clim.years,
            "source": clim.source, "approximate": clim.approximate, "monthly": {}}
    for m in (11, 12, 1, 2, 3):
        d = date(2001, m, 15)
        info["monthly"][m] = clim.base_rate(d)
    if regime:
        info["ao_lifts"] = regime.lifts.get("ao")
        info["nao_lifts"] = regime.lifts.get("nao")
        info["mjo_lifts"] = regime.mjo_lifts
    return info


METHOD_NOTES = [
    "Olay tanımı: İstanbul'daki 4 noktadan (merkez, Çatalca/Arnavutköy, Şile, Sancaktepe/Çekmeköy) herhangi birinde günlük kar ≥ 1 cm.",
    "Ensemble olasılığı: ECMWF IFS ENS 0.25° (50 üye, 15 gün) ve NCEP GEFS 0.5° (31 üye) eşit ağırlıkla. 3–14. günlerde ECMWF'nin payını yapay zekâ topluluğu AIFS ENS (51 üye) ile yarı yarıya paylaşır: Aralık 2025–Şubat 2026'da sıcaklıkta eşit, 5–7. gün yağışında daha iyiydi. 4. günden sonra GEFS payını Kanada GEM GEPS (21 üye) ile paylaşır: 2001–2016 kışlarında kar tahminine katkısı 4–9 gün önceden ölçüldü. 16–35. günler yalnız GEFS (uzatılmış).",
    "Her üye için kar miktarı = model kar yağışı ile fiziksel faz tanısının (850 hPa ≤ −3°C ve yüzey ıslak termometre ≤ 1°C iken düşen yağış) ortalaması.",
    "Üst seviye soğuk takip eşiği = 850 hPa ≤ −8°C. 2005–2022'nin 34 654 yağışlı havalimanı saatinde −9…−8'de yağışın %77'si, −8…−7'de %36'sı, −6…−5'te %5'i kardı. Üyelerin kar hesabı buna yere yakın ıslak termometreyi de katar; o soğuksa −6'da da kar yağabilir.",
    "Normal değer = son 30 kışın ERA5 kar günü oranı (kış başına yaklaşık 8 gün; karneyle aynı kayıt). 1981–2026 kışlarında yalnız geçmişe bakılarak sınandı: son 5–15 kışa bakmak ya da düşüşü uzatmak sonraki kışı daha kötü bildi. AO/NAO/MJO çarpanları gösterilir ama olasılığı değiştirmez: 29 kışlık doğrulamada taban orana göre beceri katmadılar.",
    "Basınç deseni: Türkiye–Balkan oluğu, Britanya–Norveç sırtı, Kuzey Denizi–Hazar farkı, Balkan ve Rusya soğuğu ile Ukrayna–Türkiye basınç farkından kar olasılığı (1991–2020, NCEP/NCAR + ERA5). Her kış dışarıda bırakılarak sınandı: desen doğru bilindiğinde beceri haftalıkta +0.31, günlükte +0.35; uzun vadede desen tahmininin hatası buna eklenir.",
    "46 günlük tahmin: ECMWF EC46 haftalık basınç ve sıcaklık sapmaları aynı yöntemle haftalık kar olasılığına çevrilir; normal değeri olasılık oranının karekökü kadar (en çok 2 kat) değiştirir. Haftalara göre güveni GEFS'in 2000–2019 eski tahminlerinden alındı (gerçekle ilişkisi 2. haftada 0.62, 3. haftada 0.28, 4. haftada 0.20); EC46'nın kendisi sınanmadı.",
    "Gecikmeli etkiler: 1979–2025'te olay bileşimiyle ölçüldü. Yalnız İskandinavya bloğu (11–20 gün sonra ×1.18) normal değeri değiştirir. MJO yalnız izlenir; kutup rüzgarının etkisi gösterilir ama kar olasılığını değiştirmez, çünkü sınamada isabeti artırmadı.",
    "Uzak haftalarda hareket: sekiz büyük ölçekli düzenin haftalık sapması GEFS'in 35 günlük 31 üyesinden; eski tahminlerin üst %20'sine giren 1, üst %10'una giren 2 puan. 2000–2019'da ayarlandı, 2020–2026 kışlarında sınandı: 8–14. günde düzenler olağanının 2–3 katı sıklıkta kuruldu, 15–21. günde yaklaşık 1,5 katı; 22. günden sonra işaretler tutmadığı için hüküm verilmez.",
    "Nihai olasılık = w·ensemble + (1−w)·normal değer; w 1. günde 0.97, 13. günde 0.67, 15. günde 0.30, 16. günden sonra 0.10'dur; 2000–2019 kışlarının 257 eski GEFS tahmininde ölçüldü. GEFS'in uzak vadede Balkanları olduğundan soğuk gösteren kayması desenden çıkarılır.",
    "Deniz etkili kar kriteri: SST − T850 ≥ 13°C ve T850 ≤ −8°C (daha ılıkta bant yağmur getirir), 850 hPa rüzgarı KKB–DKD sektöründe ve ≥ 5 m/s, günde ≥ 6 saat.",
    "Polar vorteks geometrisi: vorteks momentleri (Seviour vd. 2013) — ECMWF ENS 10 hPa (15 gün) ve GEFS 50 hPa (35 gün) üyelerinde merkez enlemi < 66°K kayma, en/boy oranı > 2.4 bölünme; SSW = 60°K jeostrofik zonal rüzgar < 0. Kaba ızgara (10°×20°) nedeniyle yaklaşık tanıdır.",
    "Soğuk hava boşalması: kaynak (Sibirya, Urallar, Barents, Batı Rusya) → kapı (Kırım KD kapısı: T850 ≤ −10°C ve K–D akış; Balkan kapısı: T850 ≤ −8°C ve KB–KD akış; sıcaklık, yön ve en az 5 m/s hız aynı üyede, aynı saatte) → hedef (geçişten 6–48 saat sonra İstanbul T850 ≤ −8°C; Ankara ≤ −12°C ayrıca izlenir). KD kapısı + Sibirya yüksek basıncının batı uzantısı ≥ 1035 hPa = Sibirya atağı.",
    "Uzman değerlendirmesi: 3 günlük ortalama kar olasılığı o tarihin normalinin en az 1.5 katı ve en az %12 olan ardışık günler potansiyel penceresidir (≥ %30 orta, ≥ %50 güçlü). Model verisi olmayan günlerde pencere aranmaz.",
    "Bloklama: Tibaldi–Molteni ölçütü, her ensemble üyesinin günlük 500 hPa yüksekliklerinden 10–60°D boylamlarında (40/60/80°K); komşu iki boylam bloklu ise sektör bloklu sayılır. Verisi eksik üye sayıma girmez; geçerli üye %80'in altındaysa o gün sonuç verilmez. Olasılığa doğrudan eklenmez (ensemble zaten içerir), gerekçe ve senaryo analizinde kullanılır.",
]


def _nan_to_none(o):
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    if isinstance(o, dict):
        return {k: _nan_to_none(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_nan_to_none(v) for v in o]
    return o


def build_report_json() -> dict:
    return _nan_to_none(build_report())
