"""Türkçe gerekçe üretimi."""
from __future__ import annotations

from ..config import POINTS, SEA_EFFECT_DT, T850_COLD, T850_MIXED, sea_effect_t850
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
    return "%1'den az" if 0 < x < .005 else f"%{round(100 * x)}"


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
        r.append({"k": "+", "t": f"850 hPa sıcaklığı −8°C'nin altına inen üye oranı {pct(pc)} "
                               f"(gün içi minimum ortalaması {_fmt_t(t)}); kıyıya kadar kar için yeterli soğuk hava."})
    elif pc >= 0.2:
        r.append({"k": "~", "t": f"Soğuk hava sınırda: 850 hPa'da −8°C altına inen üye oranı {pct(pc)} "
                               f"(ortalama minimum {_fmt_t(t)}). Kar daha çok yüksek kesimlerde."})
    elif T850_COLD < t <= T850_MIXED:
        r.append({"k": "~", "t": f"850 hPa minimumu ortalama {_fmt_t(t)}: sınırda, yağış daha çok yağmur ya da karla karışık düşer."})
    elif t > T850_MIXED:
        r.append({"k": "−", "t": f"850 hPa minimumu ortalama {_fmt_t(t)}: atmosfer kar için fazla ılık, yağış yağmur olarak düşer."})

    pp = e.get("p_precip", 0.0)
    if pp >= 0.6:
        r.append({"k": "+", "t": f"Yağış sinyali güçlü: ≥1 mm yağış veren üye oranı {pct(pp)} (ortalama {e.get('precip_mean', 0):.1f} mm)."})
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
                               f"deniz etkili kar sağanağı koşulu oluşan üye oranı {pct(ps)}. En çok Şile, Beykoz, Sarıyer ve Arnavutköy kıyıları etkilenir."})

    if e.get("p_snow", 0) >= 0.15 and e.get("t2_max_mean", -9) >= 3.5:
        r.append({"k": "−", "t": f"Gündüz yüzey sıcaklığı {_fmt_t(e['t2_max_mean'])}: kar kıyı ve merkezde yerde tutmakta zorlanır, sulu kar olasılığı."})
    elif e.get("p_accum", 0) >= 0.3:
        r.append({"k": "+", "t": f"Yüzey sıcaklığı donma civarında: karın yerde tuttuğu üye oranı {pct(e['p_accum'])}."})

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
            r.append({"k": k, "t": (f"MJO {c['lag']} gün önce faz {c['phase']}'te ({MJO_PHASE_TEXT[c['phase']]}, genlik {c['amp']:.1f}, {c['source']}): "
                                         f"geçmişte bu fazdan 8–16 gün sonra kar sıklığı {lift:.1f}×." if c["amp"] >= 1 else
                                         f"MJO {c['lag']} gün önce zayıftı (genlik {c['amp']:.1f}, {c['source']}): geçmişte zayıf MJO'dan 8–16 gün sonra kar sıklığı {lift:.1f}×.")})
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
            st = "bağlam"   # doğrulamada tek başına beceri göstermedi: destek/aleyhte sayılmaz
            if v <= -0.5:
                interp = (f"Negatif faz: kutup üzerindeki yüksek basınç soğuk havayı orta enlemlere iter; "
                          f"Balkanlar ve Karadeniz üzerinden soğuk hava girişleri kolaylaşır. Geçmiş veride kar günü sıklığı {lift:.1f}×.")
            elif v >= 0.5:
                interp = ("Pozitif faz: güçlü batılı akış soğuk havayı kutupta tutar, Avrupa'da ılık ve zonal desen baskın. "
                          f"Geçmiş veride kar günü sıklığı {lift:.1f}×.")
            else:
                interp = f"Nötr faz: tek başına belirleyici değil (geçmiş veride {lift:.1f}×)."
            if 0.87 < lift < 1.15 and abs(v) >= 0.5:
                interp += (" Ancak 1991–2020 verisinde bu fazın İstanbul kar sıklığına etkisi zayıf; İstanbul için "
                           "bölgesel desen (bloklama, kuzeydoğulu soğuk hava girişi) daha belirleyici.")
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
                      "date": mjo_now["date"].isoformat(), "status": "bağlam", "text": txt})

    if vortex:
        u = vortex["u"]
        fm = vortex.get("forecast_min")
        txt = (f"10 hPa / 60°K zonal rüzgar {u:.0f} m/s (normal {vortex['clim']:.0f} m/s, z = {vortex['z']:+.1f}). "
               f"Durum: {vortex['state']}.")
        if vortex.get("recovered"):
            txt += f" {vortex['recovered']:%d.%m} tarihindeki kısa rüzgar dönüşünden sonra vorteks toparlandı."
        if fm:
            txt += f" 16 günlük GFS minimumu {fm['u']:.0f} m/s ({fm['date']:%d.%m})."
            if fm["u"] < 0 and not vortex["ssw_dates"]:
                txt += " Tahminde rüzgar ters dönüyor: major SSW sinyali!"
        txt += (" Yavaşlama ya da SSW, 10–20 gün sonra AO'yu düşürür ve soğuğu önce Batı ve Orta Avrupa'ya indirir; "
                "Türkiye 20–40 gün sonra geçmişte ortalama 1°C daha ılık geçti.")
        st = "bağlam"
        cards.append({"key": "vortex", "title": "Stratosferik polar vorteks", "value": u, "status": st, "text": txt,
                      "date": vortex["date"].isoformat()})

    cards.append({"key": "sst", "title": "Karadeniz yüzey sıcaklığı", "value": sst["sst"], "status": "bağlam",
                  "text": (f"SW Karadeniz {sst['sst']:.1f}°C ({sst['source']}). 850 hPa sıcaklığı "
                           f"{_fmt_t(sea_effect_t850(sst['sst']))}'nin altına inerse ve rüzgar kuzeydoğudan eserse "
                           f"deniz etkili kar bantları oluşabilir.")})
    return cards


def lookup_lift(bins: list[dict] | None, v: float) -> float:
    if not bins:
        return 1.0
    for b in bins:
        if b["lo"] < v <= b["hi"]:
            return b["lift"]
    return 1.0


def blocking_reasons(b: dict, e: dict | None) -> list[dict]:
    p = b["p_block"]
    if p < 0.2:
        return []
    lon = max(b["p_lon"], key=b["p_lon"].get)
    where = "Skandinavya" if lon <= 30 else "Batı Rusya / Urallar"
    cold = (e or {}).get("p_cold", 0.0)
    ne = (e or {}).get("p_ne_flow", 0.0)
    txt = (f"{where} üzerinde blok görülen üye oranı {pct(p)} (Tibaldi–Molteni, en sık {lon}°D). "
           f"Bloğun doğu kenarındaki kuzeyli/kuzeydoğulu akış soğuk havayı Karadeniz üzerinden Türkiye'ye yönlendirir.")
    if e is not None and cold < 0.2 and ne < 0.3:
        txt += " Ancak bu gün soğuk hava henüz İstanbul'a ulaşmıyor; blok sürerse sonraki günler için zemin hazırlar."
        return [{"k": "~", "t": txt}]
    return [{"k": "+" if p >= 0.4 else "~", "t": txt}]


def blocking_card(blk: dict, today) -> dict:
    days = [(d, r) for d, r in blk.items() if d >= today]
    first = days[: 15]
    if not first:
        return {"key": "block", "title": "Avrupa bloklaması (ensemble)", "value": 0.0, "status": "nötr", "text": "Veri yok."}
    d, r = max(first, key=lambda x: x[1]["p_block"])
    lon = max(r["p_lon"], key=r["p_lon"].get)
    p = r["p_block"]
    models = ", ".join(f"{k} {pct(v)}" for k, v in r.get("models", {}).items())
    if p >= 0.4:
        txt = (f"{d:%d.%m} civarında 10–60°D sektöründe blok görülen üye oranı {pct(p)} (en sık {lon}°D; {models}). "
               f"Skandinavya/Batı Rusya bloğu, İstanbul'a kuzeydoğudan soğuk hava girişinin klasik ön koşuludur; "
               f"blok sonrasında Balkanlar–Karadeniz üzerinden soğuk hava boşalması izlenmeli.")
        st = "destekliyor"
    elif p >= 0.2:
        txt = f"15 gün içinde zayıf–orta blok sinyali: en yüksek {pct(p)} ({d:%d.%m}, {lon}°D; {models})."
        st = "nötr"
    else:
        txt = "15 gün içinde Avrupa–Batı Rusya sektöründe anlamlı blok sinyali yok; zonal (batılı) akış baskın."
        st = "aleyhte"
    return {"key": "block", "title": "Avrupa bloklaması (ensemble)", "value": p, "status": st, "text": txt,
            "date": d.isoformat()}


def _peak(recs: list, key: str):
    vals = [(d, r[key]) for d, r in recs if r.get(key) is not None]
    return max(vals, key=lambda x: x[1]) if vals else (None, 0.0)


def polar_vortex_card(vortex_ens: dict, today) -> dict:
    """Ensemble vorteks geometrisi: SSW, bölünme, kayma olasılıkları ve yönü."""
    from ..sources.stratosphere import climatology
    parts = []
    status = "nötr"
    signal = 0.0
    strong = False
    ec = sorted((d, r) for d, r in vortex_ens.get("ecmwf_ifs025", {}).items() if d >= today)
    if ec:
        d0, r0 = ec[0]
        clim, sd = climatology(d0)
        u = r0["u60_q"][1]
        z = (u - clim) / sd if sd else 0.0
        strong = z >= 1.0
        ds, ps = _peak(ec, "p_ssw")
        dsp, psp = _peak(ec, "p_split")
        dd, pdis = _peak(ec, "p_displace")
        signal = max(signal, ps, psp, max(r["p_displace_eurasia"] for _, r in ec))
        state = "çok güçlü" if z >= 1.5 else "güçlü" if z >= 0.75 else "zayıf" if z <= -0.75 else "normale yakın"
        parts.append(f"ECMWF 10 hPa: 60°K rüzgarı {u:.0f} m/s (normal {clim:.0f}, z = {z:+.1f}) → vorteks {state}.")
        parts.append(f"15 gün içinde en yüksek olasılıklar: SSW {pct(ps)}" + (f" ({ds:%d.%m})" if ps >= 0.05 else "")
                     + f", bölünme {pct(psp)}" + (f" ({dsp:%d.%m})" if psp >= 0.05 else "")
                     + f", kayma {pct(pdis)}" + (f" ({dd:%d.%m})" if pdis >= 0.05 else "") + ".")
        if pdis >= 0.1:
            secs = ec[[d for d, _ in ec].index(dd)][1]["displace_sectors"]
            if secs:
                top = max(secs, key=secs.get)
                parts.append(f"Kayan üyelerde vorteks merkezi en çok {top} tarafına gidiyor.")
    gf = sorted((d, r) for d, r in vortex_ens.get("gfs05", {}).items() if d >= today)
    if gf:
        later = [(d, r) for d, r in gf if not ec or d > ec[-1][0]] or gf
        dsp, psp = _peak(later, "p_split")
        dd, pdis = _peak(later, "p_displace")
        dr, prv = _peak(later, "p_reversal")
        u0, u1 = gf[0][1]["u60_q"][1], gf[-1][1]["u60_q"][1]
        signal = max(signal, 0.7 * max(psp, prv, max(r["p_displace_eurasia"] for _, r in later)))
        parts.append(f"GEFS 50 hPa (16–35. gün): rüzgar {u0:.0f} → {u1:.0f} m/s; en yüksek bölünme {pct(psp)}"
                     + (f" ({dsp:%d.%m})" if psp >= 0.05 else "") + f", kayma {pct(pdis)}"
                     + (f" ({dd:%d.%m})" if pdis >= 0.05 else "") + f", ters dönüş {pct(prv)}.")
    status = "bağlam"
    if signal >= 0.3:
        parts.append("Bölünme, kayma ya da ters dönüş soğuğu güneye salar, ama ilk hedef genelde Batı ve Orta Avrupa'dır; "
                     "Türkiye'nin payını İskandinavya–Rusya üzerindeki blok belirler.")
    elif strong and signal < 0.1:
        parts.append("Güçlü ve kutupta ortalanmış vorteks AO'yu pozitif tutmaya yatkındır. İstanbul karını tek başına "
                     "engellemez: geçmişte güçlü vorteks sonrası Türkiye sıcaklığı normalden farklı değildi.")
    else:
        parts.append("Belirgin bir bölünme/kayma sinyali yok; troposferdeki desen (bloklama, AO/NAO) belirleyici.")
    val = ec[0][1]["u60_q"][1] if ec else (gf[0][1]["u60_q"][1] if gf else 0.0)
    return {"key": "polar", "title": "Polar vorteks geometrisi (ensemble)", "value": val, "status": status,
            "text": " ".join(parts), "date": (ec or gf)[0][0].isoformat() if (ec or gf) else None}


def outbreak_reasons(o: dict) -> list[dict]:
    if o["p_gate"] < 0.15:
        return []
    k = "+" if o["p_gate"] >= 0.3 else "~"
    txt = (f"Soğuk hava boşalması: soğuk havanın kapıdan geçtiği üye oranı {pct(o['p_gate'])} "
           f"(Kırım/KD kapısı {pct(o['p_ne'])}, Balkan kapısı {pct(o['p_nw'])})")
    if o["p_siberian"] >= 0.1:
        txt += f"; Sibirya yüksek basıncının batı uzantısıyla birlikte olanlar (Sibirya atağı) {pct(o['p_siberian'])}"
    txt += f". 0–2 gün içinde Türkiye'ye ulaşma {pct(o['p_reach'])}."
    return [{"k": k, "t": txt}]


def outbreak_card(ob: dict, events: list[dict], today) -> dict:
    from .outbreak import SOURCE_NAMES
    recs = sorted((d, r) for d, r in ob.items() if d >= today)
    if not recs:
        return {"key": "outbreak", "title": "Soğuk hava boşalması (Sibirya / kutup)", "value": 0.0, "status": "nötr",
                "text": "Veri yok."}
    d0, r0 = recs[0]
    dg, pg = _peak(recs, "p_gate")
    dr, prc = _peak(recs, "p_reach")
    sh_max_d, sh_max = max(((d, r["sh_west"]) for d, r in recs), key=lambda x: x[1])
    src = r0["coldest_source"]
    parts = [f"Sibirya yüksek basıncı merkezi {r0['sh_center']:.0f} hPa; batı uzantısı (50°K 50°D) en fazla "
             f"{sh_max:.0f} hPa ({sh_max_d:%d.%m}). En soğuk kaynak bugün {SOURCE_NAMES[src]} "
             f"(850 hPa medyan {r0['source_t850'][src]:.0f}°C)."]
    if events:
        evs = "; ".join(f"{e['kind']} {_dm(e['start'])}–{_dm(e['end'])} (kapı {pct(e['p_gate'])}, "
                        f"Türkiye'ye ulaşma {pct(e['p_reach'])})" for e in events[:3])
        parts.append("Olaylar: " + evs + ".")
        status = "destekliyor" if max(e["p_reach"] for e in events) >= 0.25 else "nötr"
    else:
        parts.append(f"Kapılarda belirgin boşalma yok: en yüksek kapı olasılığı {pct(pg)}"
                     + (f" ({dg:%d.%m})" if pg >= 0.05 else "") + f", Türkiye'ye ulaşma en fazla {pct(prc)}.")
        status = "aleyhte" if pg < 0.1 else "nötr"
    parts.append("Sibirya atağı kuru ve çok soğuk hava getirir; Karadeniz üzerinden geçerken nem alırsa İstanbul'da "
                 "deniz etkili kar üretir. Balkan kapısından gelen kutup havası Trakya'yı önce etkiler.")
    return {"key": "outbreak", "title": "Soğuk hava boşalması (Sibirya / kutup)", "value": pg, "status": status,
            "text": " ".join(parts), "date": dg.isoformat() if dg else None}


def _dm(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}"
