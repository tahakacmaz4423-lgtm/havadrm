"""Uzman değerlendirmesi: potansiyel pencereleri, normalle kıyas ve Türkçe yorum.

Pencere kuralı: 3 günlük ortalama kar olasılığı hem o tarihin normalinin (ERA5) en az 1.5 katı hem de en az
%12 olmalıdır. Böylece "sıradan bir ocak günü" potansiyel sayılmaz. Model verisi olmayan günlerde pencere
aranmaz (eksik veri sıfır kabul edilmez). Malzeme endeksi (0–100: kar olasılığı %50, soğuk hava %20, soğuk
hava boşalması %20, blok %10) yalnız eldeki bileşenlerle hesaplanır ve günleri karşılaştırmak içindir.
"""
from __future__ import annotations

import math
from datetime import date

from ..config import T850_COLD, T850_MIXED, sea_effect_t850
from ..sources.marine import ek

RATIO_MIN = 1.5
P_MIN = 0.12
STRONG = 0.50
MEDIUM = 0.30

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
         "Aralık"]


GUN_VADESI = 15      # bundan sonra tek gün söylenmez, yalnız hafta (araclar/vade_olcum.py: 16. günden sonra günlük beceri yok)


def _g(d: dict | None, k: str, default: float = 0.0) -> float:
    if not d:
        return default
    v = d.get(k)
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return default
    return float(v)


def _clip(x: float) -> float:
    return max(0.0, min(1.0, x))


def _tarih(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {AYLAR[d.month - 1]}"


def _aralik(a: str, b: str) -> str:
    da, db = date.fromisoformat(a), date.fromisoformat(b)
    if a == b:
        return _tarih(a)
    if da.month == db.month:
        return f"{da.day}–{db.day} {AYLAR[db.month - 1]}"
    return f"{_tarih(a)} – {_tarih(b)}"


def _t(x: float) -> str:
    return f"{x:+.0f}°C".replace("-", "−")


def pct(x: float) -> str:
    return "%1'den az" if 0 < x < .005 else f"%{round(100 * x)}"


def ulasma(p: float | None, hedef: str = "İstanbul'a") -> str:
    """Geçişten sonraki 6–48 saat. None: pencere tahminin sonunu aşıyor ya da üye eksik; sıfır demek değildir."""
    return f"{hedef} 6–48 saatte ulaşma " + ("ölçülemiyor" if p is None else pct(p))


def en_cok(ds: list[dict], k: str) -> float | None:
    """Dönemin en yüksek değeri; hiçbir günde ölçülemediyse None."""
    return max((o[k] for d in ds if (o := d.get("outbreak")) and o.get(k) is not None), default=None)


def components(days: list[dict]) -> list[dict]:
    """Her gün için bileşenler, 3 günlük ortalama olasılık ve normale oranı."""
    out = []
    for i, d in enumerate(days):
        e, o = d.get("ens"), d.get("outbreak")
        parts = [(0.50, _clip(_g(d, "p") / 0.4))]
        if e or o:
            parts.append((0.20, max(_g(e, "p_cold"), _g(o, "p_ist"))))
        if o:
            parts.append((0.20, _clip(max(_g(o, "p_reach_ist"), 0.7 * _g(o, "p_gate")) / 0.5)))
        blocks = [_g(days[j]["block"], "p_block") for j in range(max(0, i - 3), i + 1) if days[j].get("block")]
        if blocks:
            parts.append((0.10, _clip(max(blocks) / 0.6)))
        w = sum(x for x, _ in parts)
        out.append({"date": d["date"], "lead": d["lead"], "has_model": bool(e), "p": _g(d, "p"),
                    "base": _g(d, "base"), "raw": 100 * sum(x * f for x, f in parts) / w,
                    "block": max(blocks) if blocks else 0.0})
    for i, c in enumerate(out):
        nb = [x for x in out[max(0, i - 1):i + 2] if x["has_model"] == c["has_model"]]
        c["index"] = sum(x["raw"] for x in nb) / len(nb)
        c["p3"] = sum(x["p"] for x in nb) / len(nb)
        b3 = sum(x["base"] for x in nb) / len(nb)
        c["ratio"] = c["p3"] / b3 if b3 > 0.005 else None
    return out


def _is_window(c: dict) -> bool:
    if not c["has_model"] or c["lead"] > GUN_VADESI or c["p3"] < P_MIN:
        return False
    return c["ratio"] is None or c["ratio"] >= RATIO_MIN


def _bol(seg: list[dict]) -> list[list[dict]]:
    """Uzun pencereyi olaylara böler: iki tepe arasında olasılık yarının altına inerse ayrı olaydır; uçta kalan sönük günler atılır."""
    top = max(c["p"] for c in seg)
    while seg[0]["p"] < .4 * top:
        seg = seg[1:]
    while seg[-1]["p"] < .4 * top:
        seg = seg[:-1]
    for j in sorted(range(1, len(seg) - 1), key=lambda j: seg[j]["p"]):
        if seg[j]["p"] < .5 * min(max(c["p"] for c in seg[:j]), max(c["p"] for c in seg[j + 1:])):
            return _bol(seg[:j]) + _bol(seg[j + 1:])
    return [seg]


def find_windows(comp: list[dict]) -> list[dict]:
    wins: list[dict] = []
    cur = None
    for i, c in enumerate(comp):
        if _is_window(c):
            if cur and i - cur["end_i"] <= 2:  # 1 günlük boşluğu birleştir
                cur["end_i"] = i
            else:
                cur = {"start_i": i, "end_i": i}
                wins.append(cur)
    out = []
    for seg in (x for w in wins for x in _bol(comp[w["start_i"]:w["end_i"] + 1])):
        peak = max(seg, key=lambda c: (c["p"], c["index"]))
        top = max(c["p"] for c in seg)
        out.append({"start": seg[0]["date"], "end": seg[-1]["date"], "peak": peak["date"],
                    "peak_index": peak["index"], "lead": seg[0]["lead"], "ratio": max((c["ratio"] or 9.9) for c in seg),
                    "strength": "güçlü" if top >= STRONG else "orta" if top >= MEDIUM else "zayıf"})
    return out


def _window_text(w: dict, days_by: dict, comp_by: dict) -> dict:
    ds = [days_by[k] for k in sorted(days_by) if w["start"] <= k <= w["end"]]
    pk = days_by[w["peak"]]
    pmax = max(_g(d, "p") for d in ds)
    cold = max(max(_g(d.get("ens"), "p_cold"), _g(d.get("outbreak"), "p_ist")) for d in ds)
    gate = max(_g(d.get("outbreak"), "p_gate") for d in ds)
    reach = en_cok(ds, "p_reach_ist")
    sib = max(_g(d.get("outbreak"), "p_siberian") for d in ds)
    ne = max(_g(d.get("outbreak"), "p_ne") for d in ds)
    nw = max(_g(d.get("outbreak"), "p_nw") for d in ds)
    blk = max(comp_by[d["date"]]["block"] for d in ds)
    precip = max(_g(d.get("ens"), "p_precip") for d in ds)
    sea = max(_g(d.get("ens"), "p_sea_effect") for d in ds)
    lead = w["lead"]
    guven = "yüksek" if lead <= 5 else "orta" if lead <= 12 else "düşük (eğilim)"

    var, yok = [], []
    if cold >= 0.4:
        var.append(f"yeterli soğuk hava (üyelerin {pct(cold)} kadarında İstanbul üzerinde 850 hPa ≤ −8°C)")
    else:
        yok.append(f"soğuk hava zayıf (en fazla {pct(cold)})")
    if gate >= 0.25:
        tur = "Sibirya atağı" if sib >= 0.5 * max(ne, 1e-6) and ne >= nw else ("kuzeydoğu (Kırım) girişi" if ne >= nw else "Balkan kapısından kutup havası")
        var.append(f"{tur} (kapıdan geçiş {pct(gate)}, {ulasma(reach)})")
    elif any(d.get("outbreak") for d in ds):
        yok.append("belirgin soğuk hava boşalması yok")
    if blk >= 0.3:
        var.append(f"öncesinde Avrupa–Batı Rusya bloğu (en fazla {pct(blk)})")
    if precip >= 0.5:
        var.append(f"yağış sinyali ({pct(precip)})")
    elif precip and precip < 0.3:
        yok.append(f"yağış sinyali zayıf ({pct(precip)})")
    if sea >= 0.2:
        var.append(f"Karadeniz etkisi ({pct(sea)})")

    txt = (f"{_aralik(w['start'], w['end'])} arası {w['strength']} potansiyel görüyorum "
           f"(en olası gün {_tarih(w['peak'])}; kar olasılığı {pct(pmax)}, o tarihin normali {pct(_g(pk, 'base'))}; "
           f"güven {guven}).")
    if var:
        txt += " Lehine olanlar: " + "; ".join(var) + "."
    if yok:
        txt += " Eksik olanlar: " + "; ".join(yok) + "."
    return {**w, "text": txt, "p_max": pmax, "base": _g(pk, "base"), "sea": sea, "gate": gate, "ne": ne, "nw": nw, "cold": cold,
            "siberian": sib, "confidence": guven, "peak_p": _g(pk, "p")}


def _period(days: list[dict], lo: int, hi: int) -> list[dict]:
    return [d for d in days if lo <= d["lead"] <= hi]


def _period_text(name: str, ds: list[dict]) -> str | None:
    if not ds:
        return None
    best = max(ds, key=lambda d: _g(d, "p"))
    ens = [d["ens"] for d in ds if d.get("ens")]
    t850 = min((_g(e, "t850_min_mean", 99) for e in ens), default=None)
    gate, ulas = en_cok(ds, "p_gate") or 0.0, en_cok(ds, "p_reach_ist")
    blk = max((_g(d.get("block"), "p_block") for d in ds), default=0.0)
    parts = [f"En yüksek kar olasılığı {pct(_g(best, 'p'))} ({_tarih(best['date'])}, klimatoloji {pct(_g(best, 'base'))})."]
    if t850 is not None and t850 < 90:
        if t850 <= T850_COLD:
            parts.append(f"850 hPa'da kar için yeterli soğuk hava giren günler var (en düşük ortalama {_t(t850)}).")
        elif t850 <= T850_MIXED:
            parts.append(f"Soğuk hava sınırda kalıyor (850 hPa en düşük ortalama {_t(t850)}); yağış daha çok yağmur ya da karla karışık, kar ancak yüksek kesimlerde.")
        else:
            parts.append(f"Atmosfer kar için ılık (850 hPa en düşük ortalama {_t(t850)}).")
    if blk >= 0.3:
        parts.append(f"Avrupa–Batı Rusya bloğu var (üyelerin en fazla {pct(blk)} kadarı).")
    if gate >= 0.25:
        parts.append(f"Soğuk hava boşalması sinyali var (kapıdan geçiş en fazla {pct(gate)}, {ulasma(ulas)}).")
    elif gate > 0:
        parts.append(f"Soğuk hava boşalması zayıf (kapı olasılığı en fazla {pct(gate)}).")
    return f"{name}: " + " ".join(parts)


def _far_text(w: dict | None) -> str | None:
    if not w:
        return None
    return (f"Uzun vade (16–35 gün): Bu kadar önceden tek gün söylenemez; geçmiş tahminlerde 16. günden sonrası takvim normalinden "
            f"iyi bilinemedi. {'Uzakta takvime göre en karlı hafta' if w['strength'] == 'düşük' else 'Takibe değer hafta'} {_aralik(w['start'], w['end'])}: haftada en az bir kar günü olasılığı {pct(w['hp'])}, "
            f"normali {pct(w['hbase'])}. {w['label']}.")


def _big_picture(signals: list[dict]) -> str:
    by = {s["key"]: s for s in signals}
    parts = []
    if "ao" in by and "nao" in by:
        ao, nao = by["ao"]["value"], by["nao"]["value"]
        faz = "pozitif" if ao >= 0.5 else "negatif" if ao <= -0.5 else "nötr"
        parts.append(f"AO {ao:+.1f}, NAO {nao:+.1f}: Arktik salınım {faz} fazda".replace("-", "−")
                     + (" (GEFS 2. hafta ortalaması " + f"{by['ao']['forecast_mean']:+.1f}".replace("-", "−") + ")"
                        if by["ao"].get("forecast_mean") is not None else "") + ".")
    if "polar" in by:
        parts.append(f"Polar vorteks {by['polar']['value']:.0f} m/s; "
                     "yavaşlaması Türkiye'ye 20–40 gün sonra genelde ılık dönem olarak yansıyor.")
    if "mjo" in by:
        parts.append(f"MJO faz {by['mjo'].get('phase')} (genlik {by['mjo']['value']:.1f}).")
    parts.append("Not: 1991–2020 ERA5 verisinde AO/NAO/MJO'nun İstanbul kar günlerine tek başına etkisi zayıf; "
                 "asıl belirleyici olan bölgesel desen (blok + kuzeydoğulu soğuk giriş + Karadeniz etkisi).")
    return "Büyük resim: " + " ".join(parts)


def _watch(days: list[dict], signals: list[dict], windows: list[dict], sst: dict | None = None) -> list[str]:
    by = {s["key"]: s for s in signals}
    out = []
    blk_days = [d for d in days if _g(d.get("block"), "p_block") >= 0.4]
    gate_max = en_cok(days, "p_gate")
    if blk_days and gate_max is not None and gate_max < 0.25:
        out.append(f"{_tarih(blk_days[0]['date'])} civarında blok bekleniyor ama soğuk hava kapılara inmiyor. "
                   "Kar için bloğun doğuya (40–60°D) kayıp Kırım üzerinden kuzeydoğulu akış başlatması gerekir: "
                   "Kırım'da 850 hPa ≤ −10°C ve K/KD rüzgar aynı saatte görülürse potansiyel hızla artar.")
    elif not blk_days and any(d.get("block") for d in days):
        out.append("Skandinavya / Batı Rusya üzerinde blok yok: batılı (zonal) akış sürdükçe soğuk hava İstanbul'a inemez. "
                   "İlk izlenecek şey bu sektörde blok olasılığının %40'ı geçmesi.")
    if by.get("ao", {}).get("value", 0) >= 0.5:
        out.append("AO pozitif. Negatife dönerse soğuk önce Batı Avrupa'ya iner; Türkiye için bu yetmez, asıl işaret İskandinavya bloğudur.")
    if windows:
        w = windows[0]
        out.append(f"{_aralik(w['start'], w['end'])} penceresi için: ECMWF ve GEFS'in yakınsaması, 850 hPa ≤ −8°C üye oranının "
                   "%50'yi geçmesi ve yağış sinyalinin güçlenmesi gerekiyor.")
    if (su := (sst or {}).get("sst")) is not None:
        out.append(f"Karadeniz suyu {su:.0f}°C{ek(sst)}: kuzeydoğulu akışta 850 hPa sıcaklığı {_t(sea_effect_t850(su))} altına inerse "
                   "Şile–Arnavutköy hattında deniz etkili kar beklenir.")
    return out


def build(report: dict) -> dict:
    days = report.get("days", [])
    if not days:
        return {}
    comp = components(days)
    comp_by = {c["date"]: c for c in comp}
    days_by = {d["date"]: d for d in days}
    wins = [_window_text(w, days_by, comp_by) for w in find_windows(comp)]

    if wins:
        best = max(wins, key=lambda w: w["peak_index"])
        others = [w for w in wins if w is not best]
        verdict = f"{_aralik(best['start'], best['end'])} arası {best['strength']} potansiyel görüyorum."
        if others:
            verdict += " Diğer pencere(ler): " + ", ".join(f"{_aralik(w['start'], w['end'])} ({w['strength']})"
                                                         for w in others) + "."
    else:
        seen = [c for c in comp if c["has_model"] and c["lead"] <= GUN_VADESI]
        if not seen:
            verdict = "Şu anda model verisi alınamadı; kar potansiyeli hakkında yorum yapamıyorum."
        else:
            verdict = (f"{_tarih(seen[-1]['date'])} tarihine kadar İstanbul'da normalin üzerinde bir kar potansiyeli "
                       "görmüyorum.")
            top = max(seen, key=lambda c: c["p3"] if c["ratio"] is None else c["ratio"] * min(1, c["p3"] / 0.05))
            verdict += (f" En yüksek değer {_tarih(top['date'])} civarında {pct(top['p3'])}; "
                        f"o tarihin normali {pct(top['base'])}.")

    from . import candidate  # döngüsel içe aktarma olmasın
    adaylar = candidate.build(report, comp, wins)
    haftalar = candidate.far_weeks(report, comp)
    uzak = next((w for w in haftalar if w["one_cikan"]), None)

    paragraphs = [p for p in (
        _big_picture(report.get("signals", [])),
        _period_text("Kısa vade (1–7 gün)", _period(days, 1, 7)),
        _period_text("Orta vade (8–15 gün)", _period(days, 8, 15)),
        _far_text(uzak),
    ) if p]

    return {
        "verdict": verdict,
        "aday": adaylar[0] if adaylar else None,
        "aday2": adaylar[1] if len(adaylar) > 1 else None,
        "uzak": uzak,
        "haftalar": haftalar,
        "windows": wins,
        "paragraphs": paragraphs,
        "watch": _watch(days, report.get("signals", []), wins, report.get("sst")),
        "index": [{"date": c["date"], "index": round(c["index"], 1), "p3": round(c["p3"], 3), "base": round(c["base"], 3),
                   "ratio": round(c["ratio"], 2) if c["ratio"] is not None else None, "has_model": c["has_model"]}
                  for c in comp],
    }
