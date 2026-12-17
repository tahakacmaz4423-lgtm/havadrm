"""Türkçe gerekçe üretimi."""
from __future__ import annotations

from ..config import POINTS, SEA_EFFECT_DT
from .regime import status_of
from .thermo import compass_tr

POINT_NAMES = {p.key: p.name for p in POINTS}

MJO_PHASE_TEXT = {
    1: "Batı Yarımküre / Afrika",
    2: "Hint Okyanusu batısı",
    3: "Hint Okyanusu doğusu",
    4: "Denizcil Kıta",
    5: "Denizcil Kıta doğusu",
    6: "Batı Pasifik",
    7: "Batı–orta Pasifik",
    8: "Batı Yarımküre",
}


def pct(x: float) -> str:
    return f"%{round(100 * x)}"


def _fmt_t(x: float) -> str:
    return f"{x:+.1f}°C".replace("+-", "−").replace("-", "−")


def category(p: float, base: float) -> str:
    if p >= 0.6:
        return "Yüksek"
    if p >= 0.35:
        return "Orta"
    if p >= max(0.12, 1.8 * base):
        return "İzlenmeli"
    return "Düşük"


def ensemble_reasons(e: dict, sst: float) -> list[dict]:
    r: list[dict] = []
    pc, t = e.get("p_cold", 0.0), e.get("t850_min_mean", 99.0)
    if pc >= 0.5:
        r.append({"k": "+", "t": f"Üyelerin {pct(pc)}'inde 850 hPa sıcaklığı −5°C'nin altına iniyor "
                               f"(gün içi minimum ortalaması {_fmt_t(t)}); kıyıya kadar kar için yeterli soğuk hava."})
    elif pc >= 0.2:
        r.append({"k": "~", "t": f"Soğuk hava sınırda: üyelerin {pct(pc)}'i 850 hPa'da −5°C altında "
                               f"(ortalama minimum {_fmt_t(t)}). Kar daha çok yüksek kesimlerde."})
    elif t > -2:
        r.append({"k": "−", "t": f"850 hPa minimumu ortalama {_fmt_t(t)}: atmosfer kar için fazla ılık, yağış yağmur olarak düşer."})

    pp = e.get("p_precip", 0.0)
    if pp >= 0.6:
        r.append({"k": "+", "t": f"Yağış sinyali güçlü: üyelerin {pct(pp)}'inde ≥1 mm (ortalama {e.get('precip_mean', 0):.1f} mm)."})
    elif pp < 0.25 and pc >= 0.2:
        r.append({"k": "−", "t": f"Soğuk var ama yağış sinyali zayıf ({pct(pp)}): kuru soğuk senaryosu ağır basıyor."})

    if "wdir850" in e:
        d = e["wdir850"]
        name = compass_tr(d)
        if e.get("p_ne_flow", 0) >= 0.5:
            r.append({"k": "+", "t": f"850 hPa akışı {name} yönlü: Balkanlar ve Karadeniz üzerinden soğuk hava adveksiyonu."})
        elif 170 <= d <= 260:
            r.append({"k": "−", "t": f"850 hPa akışı {name} (lodos/kıble): güneyden ılık hava taşınımı."})

    ps = e.get("p_sea_effect", 0.0)
    if ps >= 0.2:
        r.append({"k": "+", "t": f"Karadeniz etkisi: deniz suyu {sst:.1f}°C, 850 hPa ile fark ≥{SEA_EFFECT_DT:.0f}°C ve kuzeydoğulu rüzgar; "
                               f"üyelerin {pct(ps)}'inde deniz etkili kar sağanağı koşulu. En çok Şile, Beykoz, Sarıyer ve Arnavutköy kıyıları etkilenir."})

    if e.get("p_snow", 0) >= 0.15 and e.get("t2_max_mean", -9) >= 3.5:
        r.append({"k": "−", "t": f"Gündüz yüzey sıcaklığı {_fmt_t(e['t2_max_mean'])}: kar kıyı ve merkezde yerde tutmakta zorlanır, sulu kar olasılığı."})
    elif e.get("p_accum", 0) >= 0.3:
        r.append({"k": "+", "t": f"Yüzey sıcaklığı donma civarında: üyelerin {pct(e['p_accum'])}'inde kar yerde tutuyor."})

    pts = e.get("p_snow_point", {})
    if pts:
        best = max(pts, key=pts.get)
        if pts[best] - pts.get("merkez", 0) >= 0.15:
            r.append({"k": "~", "t": f"En yüksek olasılık {POINT_NAMES[best]} ({pct(pts[best])}); merkez {pct(pts.get('merkez', 0))}."})

    sp = e.get("model_spread")
    if sp is not None and sp >= 0.3:
        ms = ", ".join(f"{k} {pct(v['p_snow'])}" for k, v in e["models"].items())
        r.append({"k": "−", "t": f"Modeller ayrışıyor ({ms}): belirsizlik yüksek."})
    return r


def regime_reasons(prior: dict) -> list[dict]:
    r = []
    for c in prior["components"]:
        lift = c["lift"]
        if 0.87 < lift < 1.15:
            continue
        k = "+" if lift >= 1.15 else "−"
        if c["signal"] in ("AO", "NAO"):
            v = f"{c['value']:+.1f}".replace("-", "−")
            if c["n"]:
                r.append({"k": k, "t": f"{c['signal']} {v} ({c['source']}): 1991–2020 kışlarında bu aralıkta ({c['bin']}) "
                                       f"İstanbul'da kar günü sıklığı normalin {lift:.1f} katı (n={c['n']} gün)."})
            else:
                r.append({"k": k, "t": f"{c['signal']} {v} ({c['source']}): bu aralıkta ({c['bin']}) kar günü sıklığı "
                                       f"normalin yaklaşık {lift:.1f} katı (literatür tabanlı varsayılan)."})
        elif c["signal"] == "MJO":
            r.append({"k": k, "t": f"MJO {c['lag']} gün önce faz {c['phase']}'te ({MJO_PHASE_TEXT[c['phase']]}, genlik {c['amp']:.1f}, {c['source']}): "
                                   f"geçmişte bu fazdan 8–16 gün sonra kar sıklığı {lift:.1f}×."})
        elif c["signal"] == "Vorteks":
            r.append({"k": k, "t": f"Stratosfer: {c['note']} (çarpan {lift:.2f}×)."})
    return r


def signal_cards(tele: dict, mjo_now: dict | None, mjo_lifts: dict, vortex: dict, lifts: dict, sst: dict) -> list[dict]:
    """Panelin üst kısmındaki büyük ölçek özet kartları."""
    cards = []
    for name, title in (("ao", "Arktik Salınım (AO)"), ("nao", "Kuzey Atlantik Salınımı (NAO)"), ("pna", "Pasifik–Kuzey Amerika (PNA)")):
        if name not in tele or not tele[name]["observed"]:
            continue
        obs = tele[name]["observed"]
        d, v = obs[-1]
        week = [x for _, x in obs[-7:]]
        trend = v - week[0]
        fc = tele[name].get("forecast")
        fmean = sum(fc["mean"][-7:]) / len(fc["mean"][-7:]) if fc and fc["mean"] else None
        if name == "pna":
            interp = ("PNA İstanbul'u doğrudan etkilemez; Kuzey Amerika–Atlantik dalga düzenini ve dolaylı olarak "
                      "Atlantik sırtlarını gösterir.")
            st = "bağlam"
        else:
            lift = lookup_lift(lifts.get(name), v)
            st = status_of(lift)
            if v <= -0.5:
                interp = (f"Negatif faz: kutup üzerindeki yüksek basınç soğuk havayı orta enlemlere iter; "
                          f"Balkanlar ve Karadeniz üzerinden soğuk hava girişleri kolaylaşır. Geçmiş veride kar günü sıklığı {lift:.1f}×.")
            elif v >= 0.5:
                interp = (f"Pozitif faz: güçlü batılı akış soğuk havayı kutupta tutar, Türkiye'de ılık ve lodoslu desen baskın. "
                          f"Geçmiş veride kar günü sıklığı {lift:.1f}×.")
            else:
                interp = f"Nötr faz: tek başına belirleyici değil (geçmiş veride {lift:.1f}×)."
        cards.append({"key": name, "title": title, "value": v, "date": d.isoformat(), "trend7": trend,
                      "forecast_mean": fmean, "status": st, "text": interp})

    if mjo_now:
        ph, amp = mjo_now["phase"], mjo_now["amp"]
        ml = mjo_lifts.get(str(ph) if amp >= 1 else "zayif", {"lift": 1.0, "n": 0})
        if amp < 1:
            txt = "MJO zayıf (genlik < 1): tropikal zorlama düşük, orta enlem akışına etkisi sınırlı."
        elif ph in (6, 7, 8):
            txt = (f"Faz {ph} ({MJO_PHASE_TEXT[ph]}): 10–15 gün gecikmeyle NAO'nun negatife dönmesini ve Avrupa'da "
                   f"bloklanmayı destekleyen klasik sinyal (Cassou 2008). İstanbul'da faz sonrası kar sıklığı {ml['lift']:.1f}×.")
        elif ph in (2, 3, 4):
            txt = (f"Faz {ph} ({MJO_PHASE_TEXT[ph]}): 1–2 hafta sonra NAO pozitif eğilimi; Avrupa'da zonal akış. "
                   f"İstanbul'da faz sonrası kar sıklığı {ml['lift']:.1f}×.")
        else:
            txt = f"Faz {ph} ({MJO_PHASE_TEXT[ph]}): geçiş fazı. İstanbul'da faz sonrası kar sıklığı {ml['lift']:.1f}×."
        cards.append({"key": "mjo", "title": "Madden–Julian Salınımı (MJO)", "value": amp, "phase": ph,
                      "date": mjo_now["date"].isoformat(), "status": status_of(ml["lift"]), "text": txt})

    if vortex:
        u = vortex["u"]
        fm = vortex.get("forecast_min")
        txt = (f"10 hPa / 60°K zonal rüzgar {u:.0f} m/s (normal {vortex['clim']:.0f} m/s, z = {vortex['z']:+.1f}). "
               f"Durum: {vortex['state']}.")
        if fm:
            txt += f" 16 günlük GFS minimumu {fm['u']:.0f} m/s ({fm['date']:%d.%m})."
            if fm["u"] < 0 and not vortex["ssw_dates"]:
                txt += " Tahminde rüzgar ters dönüyor: major SSW sinyali!"
        txt += (" Zayıf vorteks / SSW, 1–8 hafta içinde AO-NAO negatif fazını ve Avrupa'ya soğuk hava "
                "boşalmalarını destekler; güçlü vorteks soğuğu kutupta tutar.")
        st = "destekliyor" if vortex["z"] <= -1 or vortex["ssw_dates"] else ("aleyhte" if vortex["z"] >= 1 else "nötr")
        cards.append({"key": "vortex", "title": "Stratosferik polar vorteks", "value": u, "status": st, "text": txt,
                      "date": vortex["date"].isoformat()})

    cards.append({"key": "sst", "title": "Karadeniz yüzey sıcaklığı", "value": sst["sst"], "status": "bağlam",
                  "text": (f"SW Karadeniz {sst['sst']:.1f}°C ({sst['source']}). 850 hPa sıcaklığı "
                           f"{sst['sst'] - SEA_EFFECT_DT:.1f}°C'nin altına inerse ve rüzgar kuzeydoğudan eserse "
                           f"deniz etkili kar bantları oluşabilir.")})
    return cards


def lookup_lift(bins: list[dict] | None, v: float) -> float:
    if not bins:
        return 1.0
    for b in bins:
        if b["lo"] < v <= b["hi"]:
            return b["lift"]
    return 1.0
