"""Potansiyel tarih: sinyal zayıf olsa bile önümüzdeki günlerin kara en yatkın aralığı ve nedeni.

Seçim: 3 günlük ortalama kar olasılığı × √(normale oran). İlk çarpan en olası günleri, ikincisi yalnız takvim
yüzünden değil bir sistem/soğuk sinyali yüzünden yükselen günleri öne çıkarır. Gücü her zaman açıkça yazılır.
İlk 15 günde gün aralığı, sonrasında yalnız Pazartesi–Pazar haftası verilir: o vadede gün seçmenin ölçülebilir bir becerisi yok.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from . import systems
from .commentary import GUN_VADESI, _aralik, _g, _tarih, _t, en_cok, pct, ulasma

MIN_GAP = 6  # ikinci aday, birinciden en az bu kadar gün uzakta


def _score(c: dict) -> float:
    return c["p3"] * math.sqrt(max(c["ratio"] if c["ratio"] is not None else 1.0, 0.1))


def _span(comp: list[dict], i: int) -> tuple[int, int]:
    """Tepe gününün çevresinde sinyalin benzer kaldığı günler (en çok ±3; 8. günden sonra en az ±1)."""
    lim, lo, hi = 0.85 * _score(comp[i]), i, i
    pad = 1 if comp[i]["lead"] > 7 else 0
    same = lambda j: 0 <= j < len(comp) and 1 <= comp[j]["lead"] <= GUN_VADESI and comp[j]["has_model"] == comp[i]["has_model"]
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
            ("p_trough", "oluk", "Türkiye üzerindeki 500 hPa oluk sinyali {p}; olağanı {f}. "
                                 "Bu desende geçmişte kar günü normalin {r} katıydı.",
             "Türkiye üzerinde belirgin 500 hPa oluğu gösteren üye payı {p}; olağanı {f}."),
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
    gate, reach = top("outbreak", "p_gate"), en_cok(ds, "p_reach_ist")
    if gate >= 0.2:
        var.append(f"Kuzeyden soğuk hava girişi olasılığı {pct(gate)}, {ulasma(reach)}.")
    elif any(d.get("outbreak") for d in ds):
        yok.append(f"Kuzeyden soğuk hava girişi olasılığı düşük: {pct(gate)}.")
    blk = max((_g(d.get("block"), "p_block") for d in days[max(0, lo - 10):max(0, lo - 1)]), default=0.0)
    if blk >= 0.3:
        var.append(f"Öncesinde Avrupa'da blok olasılığı {pct(blk)}: batılı ılık akışı keser.")
    for w in (rep.get("weeks") or []):
        if w["start"] <= pk["date"] <= w["end"]:
            txt = (f"ECMWF 46 günlük tahmininin basınç ve sıcaklığından benim hesabıma göre {_aralik(w['start'], w['end'])} haftasında en az bir kar günü olasılığı "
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
        need.append("İstanbul üzerinde 850 hPa −8°C altına inen model üyesi oranı %50'yi geçmeli.")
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


def _weeks(comp: list[dict]) -> list[list[int]]:
    """15. günden sonraki günlerin Pazartesi–Pazar haftaları (en az 3 günü ufukta olanlar), gün sıralarıyla."""
    by: dict[date, list[int]] = {}
    for i, c in enumerate(comp):
        if c["lead"] > GUN_VADESI:
            d = date.fromisoformat(c["date"])
            by.setdefault(d - timedelta(days=d.weekday()), []).append(i)
    return [v for v in by.values() if len(v) >= 3]


def _week_score(comp: list[dict], ix: list[int]) -> float:
    p, b = (sum(comp[i][k] for i in ix) / len(ix) for k in ("p", "base"))
    return p * math.sqrt(max(p / b if b > 0.005 else 1.0, 0.1))


def izlenecek(mon: date, bugun: date) -> list[dict]:
    """Haftanın kara dönmesi için hangi tarihte neye bakılacağı; tarihi geçenler yazılmaz. _: sıralama günü"""
    out = []
    gir = mon - timedelta(days=GUN_VADESI)
    if gir > bugun:
        out.append({"t": _tarih(gir.isoformat()), "ne": "Bu hafta 15 günlük ufka girmeye başlar; gün gün tahmin gelir.", "_": gir})
    for a, b, ne in ((12, 5, "İskandinavya ya da Batı Rusya'da blok kurulmalı (olasılık %40 üstü)."),
                     (8, 3, "Sibirya yükseğinin batı ucu 1035 hPa'yı geçmeli."),
                     (5, 2, "Kırım'da 850 hPa −10°C ya da Romanya–Bulgaristan'da −8°C altına inmeli, rüzgar kuzeyden esmeli.")):
        x, y = max(mon - timedelta(days=a), bugun), mon - timedelta(days=b)
        if y >= bugun:
            out.append({"t": _aralik(x.isoformat(), y.isoformat()) if x < y else _tarih(y.isoformat()), "ne": ne, "_": x})
    return out


def _describe_week(ix: list[int], comp: list[dict], rep: dict) -> dict:
    """Uzak hafta. p/base geçmiş kayıtlarla kıyas için en olası günün değeri; ekranda hp/hbase (haftada ≥ 1 kar günü) kullanılır."""
    pk = max((comp[i] for i in ix), key=lambda c: c["p"])
    mon = date.fromisoformat(comp[ix[0]]["date"])
    mon -= timedelta(days=mon.weekday())
    start, end = mon.isoformat(), (mon + timedelta(days=6)).isoformat()
    ec = next((w for w in rep.get("weeks") or [] if w["start"] == start), None)
    if ec:
        hp, hbase = ec["p"], ec["base"]
    else:
        hbase, (p, b) = systems.week_base(mon), (sum(comp[i][k] for i in ix) / len(ix) for k in ("p", "base"))
        hp = systems.odds_mul(hbase, (p / (1 - p)) / (b / (1 - b))) if 0 < b < 1 and p < 1 else hbase
    r = hp / hbase if hbase > 0.005 else 1.0
    code, label = (("hafif", "Normalin üstünde, ama bu vadede zayıf bir eğilim") if r >= 1.2 else
                   ("düşük", "Normalin altında") if r <= 0.8 else
                   ("normal", "Belirgin sinyal yok, " + ("normalin biraz üstünde" if r >= 1.08 else "normalin biraz altında" if r <= 0.92
                                                         else "normal düzeyde")))
    var, yok = [], []
    if ec:
        txt = f"ECMWF 46 günlük tahmininin basınç ve sıcaklığından benim hesabıma göre bu hafta en az bir kar günü olasılığı {pct(hp)}, normali {pct(hbase)}."
        if hp >= 1.1 * hbase:
            var.append(txt)
        elif hp <= 0.9 * hbase:
            yok.append(txt)
    for s in (rep.get("lagged") or {}).get("signals", []):
        for e in s["effects"]:
            if e["start"] <= end and e["end"] >= start and e["dir"] in "+−":
                (var if e["dir"] == "+" else yok).append(
                    f"{s['title']} ({_tarih(s['date'])}), etkisi {_aralik(e['start'], e['end'])} arasına denk geliyor. {e['text']}")
    if hbase >= 0.85 * max(systems.week_base(mon + timedelta(days=7 * k)) for k in range(-26, 26)):
        var.append(f"Takvim uygun: yılın en karlı haftalarından, normal kar olasılığı {pct(hbase)}.")
    if not var:
        var.append("Şimdilik lehine bir işaret yok.")
    desen = _pattern(ix, rep.get("days") or [])
    guclu = sum(x["d"] == "+" for x in desen if x["n"] is not None)
    takip = ("yüksek" if r >= 1.2 or (r >= 1 and guclu == 2) else "orta" if r >= 0.92 or guclu else "düşük")
    izle = [{"t": x["t"], "ne": x["ne"]} for x in izlenecek(mon, date.fromisoformat(rep["days"][0]["date"]))]
    return {"start": start, "end": end, "peak": pk["date"], "p": pk["p"], "base": pk["base"], "p3": pk["p3"], "ratio": r,
            "strength": code, "label": label, "confidence": "düşük", "lead": pk["lead"], "range": f"{_aralik(start, end)} haftası",
            "hafta": True, "hp": hp, "hbase": hbase, "why": var, "missing": yok, "desen": desen, "takip": takip, "izle": izle,
            "need": [f"{x['t']}: {x['ne']}" for x in izle],
            "text": f"{BASLIK[code == 'düşük']} {_aralik(start, end)}: haftada en az bir kar günü olasılığı {pct(hp)}, normali {pct(hbase)}. {label}."}


BASLIK = ("Takibe değer hafta", "Uzakta takvime göre en karlı hafta")          # normalinin altındaki haftaya "takibe değer" denmez


def _pattern(ix: list[int], days: list[dict]) -> list[dict]:
    """Model üyelerinin o hafta için gösterdiği desen: [{ad, p, n: olağanı ya da None, d: +/−/·, t}]. Haftanın günlük ortalamaları."""
    ds = [days[i] for i in ix]
    out = []
    idx = systems.coefficients()["daily"]["index"]
    for part, k, key, ad, t in (("system", "p_trough", "oluk", "Türkiye üzerinde oluk", "500 hPa düzeni"),
                                ("system", "p_cold", "balkan", "Balkanlarda belirgin soğuk", "İstanbul'a gelen soğuğun kapısı")):
        v = [d[part][k] for d in ds if d.get(part)]
        if v:
            p, n = sum(v) / len(v), idx[key]["freq"]
            out.append({"ad": ad, "p": p, "n": n, "d": "+" if p >= 1.2 * n else "−" if p < 0.8 * n else "·", "t": t})
    v = [d["outbreak"]["p_gate"] for d in ds if d.get("outbreak")]
    if v:
        p = max(v)
        out.append({"ad": "Kuzeyden soğuk girişi", "p": p, "n": None, "d": "+" if p >= 0.25 else "·",
                    "t": "haftanın en güçlü gününde" + (f"; {ulasma(en_cok(ds, 'p_reach_ist'))}" if p > 0 else "")})
    v = [_g(d.get("block"), "p_block") for d in days[max(0, ix[0] - 10):ix[0]] if d.get("block")]
    if v:
        p = max(v)
        out.append({"ad": "Öncesinde Avrupa bloğu", "p": p, "n": None, "d": "+" if p >= 0.3 else "·", "t": "önceki 10 günün en yükseği"})
    return out


def far_weeks(rep: dict, comp: list[dict]) -> list[dict]:
    """15. günden sonraki her haftanın kendi analizi; en yatkını one_cikan."""
    wk = _weeks(comp)
    best = max(wk, key=lambda ix: _week_score(comp, ix), default=None)
    return [{**_describe_week(ix, comp, rep), "one_cikan": ix is best} for ix in wk]


def build(rep: dict, comp: list[dict], windows: list[dict]) -> list[dict]:
    """En fazla iki aday; gün listesi varsa ilki her zaman döner. Potansiyel penceresi varsa önce o gelir."""
    days = rep.get("days", [])
    near = [i for i, c in enumerate(comp) if 1 <= c["lead"] <= GUN_VADESI]
    near = [i for i in near if comp[i]["has_model"]] or near
    pos = {d["date"]: i for i, d in enumerate(days)}
    out = [_describe(pos[w["start"]], pos[w["end"]], pos[w["peak"]], days, comp, w, rep)
           for w in sorted(windows, key=lambda w: (-comp[pos[w["peak"]]]["p"], -w["peak_index"]))[:2]]           # bildirim en olası günü söylesin
    weeks = _weeks(comp)
    while len(out) < 2:
        used = [(date.fromisoformat(a["start"]), date.fromisoformat(a["end"])) for a in out]
        gap = lambda i: all(not (s - timedelta(days=MIN_GAP) <= date.fromisoformat(comp[i]["date"]) <= e + timedelta(days=MIN_GAP))
                            for s, e in used)
        opt = [(_score(comp[i]), 0, i) for i in near if gap(i)]
        opt += [(_week_score(comp, ix), 1, k) for k, ix in enumerate(weeks)
                if all(comp[ix[-1]]["date"] < a["start"] or comp[ix[0]]["date"] > a["end"] for a in out)]
        if not opt:
            break
        _, far, k = max(opt)
        out.append(_describe_week(weeks[k], comp, rep) if far else _describe(*_span(comp, k), k, days, comp, None, rep))
    if not out and comp:
        out.append(_describe(0, len(comp) - 1, max(range(len(comp)), key=lambda i: _score(comp[i])), days, comp, None, rep))
    return out


def day_reason(d: dict) -> list[dict]:
    """Seçili gün kartı için desen cümlesi."""
    s = d.get("system")
    if not s:
        return []
    f = systems.coefficients()["daily"]["index"]["oluk"]["freq"]
    k = "+" if s["p_trough"] >= 1.2 * f else "−" if s["p_trough"] < 0.8 * f else "~"
    return [{"k": k, "t": f"Türkiye üzerinde belirgin 500 hPa oluğu gösteren üye payı {pct(s['p_trough'])} (olağanı {pct(f)}); "
                          "bu oran İstanbul’daki yerel yağış olasılığını ölçmez."}]
