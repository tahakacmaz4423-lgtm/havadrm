"""Potansiyel tarih: sinyal zayıf olsa bile önümüzdeki günlerin kara en yatkın aralığı ve nedeni.

Seçim: 3 günlük ortalama kar olasılığı × √(normale oran). İlk çarpan en olası günleri, ikincisi yalnız takvim
yüzünden değil bir sistem/soğuk sinyali yüzünden yükselen günleri öne çıkarır. Gücü her zaman açıkça yazılır.
"""
from __future__ import annotations

import math


from . import systems
from .commentary import _aralik, _g, _tarih, _t, pct

MIN_GAP = 6  # ikinci aday, birinciden en az bu kadar gün uzakta


def _score(c: dict) -> float:
    return c["p3"] * math.sqrt(max(c["ratio"] if c["ratio"] is not None else 1.0, 0.1))


def _span(comp: list[dict], i: int) -> tuple[int, int]:
    """Tepe gününün çevresinde sinyalin benzer kaldığı günler (en çok ±3; 8. günden sonra en az ±1, 16. günden sonra en az ±2)."""
    lim, lo, hi = 0.85 * _score(comp[i]), i, i
    pad = 2 if comp[i]["lead"] > 15 else 1 if comp[i]["lead"] > 7 else 0
    same = lambda j: 0 <= j < len(comp) and comp[j]["lead"] >= 1 and comp[j]["has_model"] == comp[i]["has_model"]
    while same(lo - 1) and i - lo < 3 and (_score(comp[lo - 1]) >= lim or i - lo < pad):
        lo -= 1
    while same(hi + 1) and hi - i < 3 and (_score(comp[hi + 1]) >= lim or hi - i < pad):
        hi += 1
    return lo, hi


def _strength(ratio: float | None, p: float, window: dict | None) -> tuple[str, str]:
    if window:
        s = window["strength"]
        return s, {"güçlü": "Güçlü sinyal", "orta": "Orta güçte sinyal", "zayıf": "Zayıf ama normalin belirgin üstünde sinyal"}[s]
    r = ratio if ratio is not None else 1.0
    if r >= 1.15:
        return "hafif", "Normalin biraz üstünde"
    if r >= 0.85:
        return "normal", "Normal düzeyde, özel bir sinyal yok"
    return "düşük", "Normalin altında, yalnızca eldekilerin en iyisi"


def _describe(lo: int, hi: int, peak: int, days: list[dict], comp: list[dict], window: dict | None, rep: dict) -> dict:
    ds = days[lo:hi + 1]
    pk, c = days[peak], comp[peak]
    top = lambda part, k: max((_g(d.get(part), k) for d in ds), default=0.0)
    idx = systems.coefficients()["daily"]["index"]
    start, end = ds[0]["date"], ds[-1]["date"]
    var, yok, need = [], [], []

    if any(d.get("system") for d in ds):
        for k, key, good, bad in (
            ("p_trough", "oluk", "Türkiye üzerine yağışlı sistem (500 hPa oluğu) gelme olasılığı {p}; olağanı {f}. "
                                 "Bu desende geçmişte kar günü normalin {r} katıydı.",
             "Türkiye'ye yağışlı sistem gelme olasılığı {p}; olağanı {f}."),
            ("p_cold", "balkan", "Balkanlarda belirgin soğuk hava olasılığı {p}; olağanı {f}. Bu desende geçmişte kar günü normalin {r} katıydı.",
             "Balkanlarda belirgin soğuk hava olasılığı {p}; olağanı {f}."),
        ):
            p, f = top("system", k), idx[key]["freq"]
            fmt = {"p": pct(p), "f": pct(f), "r": f"{idx[key]['ratio']:.1f}".replace(".", ",")}
            if p >= 1.2 * f:
                var.append(good.format(**fmt))
            elif p < 0.8 * f:
                yok.append(bad.format(**fmt))
    if any(d.get("ens") for d in ds):
        cold, wet, sea = top("ens", "p_cold"), top("ens", "p_precip"), top("ens", "p_sea_effect")
        t = min(_g(d.get("ens"), "t850_min_mean", 99) for d in ds)
        if cold >= 0.4:
            var.append(f"İstanbul üzerinde kar için yeterli soğuk hava olasılığı {pct(cold)}.")
        else:
            yok.append(f"İstanbul üzerinde soğuk hava yetersiz: kar için yeterli soğuk olasılığı {pct(cold)}"
                       + (f", 1500 m'de ortalama en düşük {_t(t)}." if t < 90 else "."))
        if wet >= 0.5:
            var.append(f"Yağış olasılığı {pct(wet)}.")
        elif wet < 0.3:
            yok.append(f"Yağış olasılığı düşük: {pct(wet)}.")
        if sea >= 0.2:
            var.append(f"Karadeniz etkili kar koşulu olasılığı {pct(sea)}.")
    gate, reach = top("outbreak", "p_gate"), top("outbreak", "p_reach")
    if gate >= 0.2:
        var.append(f"Kuzeyden soğuk hava girişi olasılığı {pct(gate)}, Türkiye'ye ulaşması {pct(reach)}.")
    elif any(d.get("outbreak") for d in ds):
        yok.append(f"Kuzeyden soğuk hava girişi olasılığı düşük: {pct(gate)}.")
    blk = max((_g(d.get("block"), "p_block") for d in days[max(0, lo - 10):max(0, lo - 1)]), default=0.0)
    if blk >= 0.3:
        var.append(f"Öncesinde Avrupa'da blok olasılığı {pct(blk)}: batılı ılık akışı keser.")
    for w in (rep.get("weeks") or []):
        if w["start"] <= pk["date"] <= w["end"]:
            txt = (f"ECMWF 46 günlük tahminine göre {_aralik(w['start'], w['end'])} haftasında en az bir kar günü olasılığı "
                   f"{pct(w['p'])}, normali {pct(w['base'])}.")
            if w["p"] >= 1.1 * w["base"]:
                var.append(txt)
            elif w["p"] <= 0.9 * w["base"]:
                yok.append(txt)
    for s in (rep.get("lagged") or {}).get("signals", []):
        for e in s["effects"]:
            if e["start"] <= end and e["end"] >= start and e["dir"] in "+−":
                (var if e["dir"] == "+" else yok).append(
                    f"{s['title']} ({_tarih(s['date'])}), etkisi {_aralik(e['start'], e['end'])} arasına denk geliyor. {e['text']}")
    peak_base = max(d["base"] for d in days)
    if pk["base"] >= 0.85 * peak_base:
        var.append(f"Takvim uygun: bu tarihte normal kar olasılığı {pct(pk['base'])}, 35 günün en yüksek düzeylerinden.")
    if not var:
        var.append("Lehine güçlü bir işaret yok; yalnızca kar olasılığı diğer günlerden daha yüksek.")

    lead = days[lo]["lead"]
    if top("ens", "p_cold") < 0.5:
        need.append("İstanbul üzerinde 850 hPa −5°C altına inen model üyesi oranı %50'yi geçmeli.")
    if top("system", "p_trough") < 0.4:
        need.append("Türkiye üzerine oluk gelme olasılığı %40'ı geçmeli.")
    if gate < 0.35:
        need.append("Kırım'da 850 hPa −10°C ya da Romanya–Bulgaristan'da −8°C altına inmeli ve rüzgar kuzeyden esmeli.")
    code, label = _strength(c["ratio"], pk["p"], window)
    conf = "yüksek" if lead <= 5 else "orta" if lead <= 10 else "düşük"
    return {"start": start, "end": end, "peak": pk["date"], "p": pk["p"], "base": pk["base"], "p3": c["p3"],
            "ratio": c["ratio"], "strength": code, "label": label, "confidence": conf, "lead": lead,
            "range": _aralik(start, end), "why": var, "missing": yok, "need": need[:3],
            "text": f"En yatkın dönem {_aralik(start, end)}: kar olasılığı {pct(pk['p'])}, normali {pct(pk['base'])}. "
                    f"{label}. Güven {conf}" + (f", çünkü {lead} gün var." if conf == "düşük" else ".")}


def build(rep: dict, comp: list[dict], windows: list[dict]) -> list[dict]:
    """En fazla iki aday; gün listesi varsa ilki her zaman döner."""
    days = rep.get("days", [])
    pool = [i for i, c in enumerate(comp) if c["lead"] >= 1 and c["has_model"]] or \
           [i for i, c in enumerate(comp) if c["lead"] >= 1] or list(range(len(comp)))
    if not pool:
        return []
    pos = {d["date"]: i for i, d in enumerate(days)}
    out = []
    ranked = sorted(windows, key=lambda w: -w["peak_index"])
    if ranked:
        w = ranked[0]
        lo, hi, pk = pos[w["start"]], pos[w["end"]], pos[w["peak"]]
        out.append((lo, hi, pk, w))
    else:
        pk = max(pool, key=lambda i: _score(comp[i]))
        out.append((*_span(comp, pk), pk, None))
    lo, hi = out[0][0], out[0][1]
    rest = [i for i in pool if i < lo - MIN_GAP or i > hi + MIN_GAP]
    if len(ranked) > 1:
        w = ranked[1]
        out.append((pos[w["start"]], pos[w["end"]], pos[w["peak"]], w))
    elif rest:
        pk = max(rest, key=lambda i: _score(comp[i]))
        out.append((*_span(comp, pk), pk, None))
    return [_describe(lo, hi, pk, days, comp, w, rep) for lo, hi, pk, w in out]


def day_reason(d: dict) -> list[dict]:
    """Seçili gün kartı için desen cümlesi."""
    s = d.get("system")
    if not s:
        return []
    f = systems.coefficients()["daily"]["index"]["oluk"]["freq"]
    k = "+" if s["p_trough"] >= 1.2 * f else "−" if s["p_trough"] < 0.8 * f else "~"
    return [{"k": k, "t": f"Türkiye'ye yağışlı sistem gelme olasılığı {pct(s['p_trough'])} (olağanı {pct(f)}); "
                          f"basınç desenine göre kar olasılığı {pct(s['p_pattern'])}."}]


