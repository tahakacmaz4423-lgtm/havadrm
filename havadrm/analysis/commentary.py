"""Uzman değerlendirmesi: tüm sinyalleri birleştirip potansiyel pencereleri ve Türkçe yorum üretir.

Günlük potansiyel endeksi (0–100), kar olasılığının yanında karın "malzemelerini" de tartar:
  kar olasılığı %45 · soğuk hava (850 hPa / Türkiye'ye soğuk giriş) %20 · soğuk hava boşalması %15 ·
  bloklama (0–3 gün önce) %10 · büyük ölçek rejim çarpanı %10
Endeks 3 günlük kayan ortalamayla yumuşatılır; ≥ 25 olan ardışık günler "potansiyel penceresi" sayılır.
"""
from __future__ import annotations

import math
from datetime import date

WINDOW_MIN = 25.0
STRONG = 55.0
MEDIUM = 38.0

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
         "Aralık"]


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
    return f"%{round(100 * x)}"


def components(days: list[dict]) -> list[dict]:
    """Her gün için endeks bileşenleri."""
    out = []
    for i, d in enumerate(days):
        e, o = d.get("ens"), d.get("outbreak")
        prev_blocks = [_g(days[j].get("block"), "p_block") for j in range(max(0, i - 3), i + 1)]
        f_snow = _clip(_g(d, "p") / 0.4)
        f_cold = max(_g(e, "p_cold"), _g(o, "p_turkey_cold"))
        f_out = _clip(max(_g(o, "p_reach"), 0.7 * _g(o, "p_gate")) / 0.5)
        f_block = _clip(max(prev_blocks) / 0.6) if prev_blocks else 0.0
        f_reg = _clip((_g(d, "lift", 1.0) - 1.0) / 1.0)
        raw = 100 * (0.45 * f_snow + 0.20 * f_cold + 0.15 * f_out + 0.10 * f_block + 0.10 * f_reg)
        out.append({"date": d["date"], "lead": d["lead"], "raw": raw, "f_snow": f_snow, "f_cold": f_cold,
                    "f_out": f_out, "f_block": f_block, "f_reg": f_reg})
    for i, c in enumerate(out):
        nb = [out[j]["raw"] for j in range(max(0, i - 1), min(len(out), i + 2))]
        c["index"] = sum(nb) / len(nb)
    return out


def find_windows(comp: list[dict]) -> list[dict]:
    wins: list[dict] = []
    cur = None
    for i, c in enumerate(comp):
        if c["index"] >= WINDOW_MIN:
            if cur and i - cur["end_i"] <= 2:  # 1 günlük boşluğu birleştir
                cur["end_i"] = i
            else:
                cur = {"start_i": i, "end_i": i}
                wins.append(cur)
    out = []
    for w in wins:
        seg = comp[w["start_i"]:w["end_i"] + 1]
        peak = max(seg, key=lambda c: c["index"])
        if len(seg) < 2 and peak["index"] < MEDIUM:
            continue
        out.append({"start": seg[0]["date"], "end": seg[-1]["date"], "peak": peak["date"],
                    "peak_index": peak["index"], "lead": seg[0]["lead"],
                    "strength": "güçlü" if peak["index"] >= STRONG else "orta" if peak["index"] >= MEDIUM else "zayıf"})
    return out


def _window_text(w: dict, days_by: dict, comp_by: dict) -> dict:
    ds = [days_by[k] for k in sorted(days_by) if w["start"] <= k <= w["end"]]
    pk = days_by[w["peak"]]
    pmax = max(_g(d, "p") for d in ds)
    cold = max(max(_g(d.get("ens"), "p_cold"), _g(d.get("outbreak"), "p_turkey_cold")) for d in ds)
    gate = max(_g(d.get("outbreak"), "p_gate") for d in ds)
    reach = max(_g(d.get("outbreak"), "p_reach") for d in ds)
    sib = max(_g(d.get("outbreak"), "p_siberian") for d in ds)
    ne = max(_g(d.get("outbreak"), "p_ne") for d in ds)
    nw = max(_g(d.get("outbreak"), "p_nw") for d in ds)
    blk = max(comp_by[d["date"]]["f_block"] for d in ds) * 0.6
    precip = max(_g(d.get("ens"), "p_precip") for d in ds)
    sea = max(_g(d.get("ens"), "p_sea_effect") for d in ds)
    lead = w["lead"]
    guven = "yüksek" if lead <= 5 else "orta" if lead <= 12 else "düşük (eğilim)"

    var, yok = [], []
    if cold >= 0.4:
        var.append(f"yeterli soğuk hava (üyelerin {pct(cold)} kadarında 850 hPa ≤ −5°C ya da Türkiye'ye soğuk giriş)")
    else:
        yok.append(f"soğuk hava zayıf (en fazla {pct(cold)})")
    if gate >= 0.25:
        tur = "Sibirya atağı" if sib >= 0.5 * max(ne, 1e-6) and ne >= nw else ("kuzeydoğu (Kırım) girişi" if ne >= nw else "Balkan kapısından kutup havası")
        var.append(f"{tur} (kapı {pct(gate)}, Türkiye'ye ulaşma {pct(reach)})")
    else:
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
           f"(endeks zirvesi {round(w['peak_index'])}/100, {_tarih(w['peak'])}; kar olasılığı en fazla {pct(pmax)}; "
           f"güven {guven}).")
    if var:
        txt += " Lehine olanlar: " + "; ".join(var) + "."
    if yok:
        txt += " Eksik olanlar: " + "; ".join(yok) + "."
    return {**w, "text": txt, "p_max": pmax, "confidence": guven, "peak_p": _g(pk, "p")}


def _period(days: list[dict], lo: int, hi: int) -> list[dict]:
    return [d for d in days if lo <= d["lead"] <= hi]


def _period_text(name: str, ds: list[dict]) -> str | None:
    if not ds:
        return None
    best = max(ds, key=lambda d: _g(d, "p"))
    ens = [d["ens"] for d in ds if d.get("ens")]
    t850 = min((_g(e, "t850_min_mean", 99) for e in ens), default=None)
    gate = max((_g(d.get("outbreak"), "p_gate") for d in ds), default=0.0)
    blk = max((_g(d.get("block"), "p_block") for d in ds), default=0.0)
    parts = [f"En yüksek kar olasılığı {pct(_g(best, 'p'))} ({_tarih(best['date'])}, klimatoloji {pct(_g(best, 'base'))})."]
    if t850 is not None and t850 < 90:
        if t850 <= -5:
            parts.append(f"850 hPa'da kar için yeterli soğuk hava giren günler var (en düşük ortalama {_t(t850)}).")
        elif t850 <= -2:
            parts.append(f"Soğuk hava sınırda kalıyor (850 hPa en düşük ortalama {_t(t850)}); kar ancak yüksek kesimlerde.")
        else:
            parts.append(f"Atmosfer kar için ılık (850 hPa en düşük ortalama {_t(t850)}).")
    if blk >= 0.3:
        parts.append(f"Avrupa–Batı Rusya bloğu var (üyelerin en fazla {pct(blk)} kadarı).")
    if gate >= 0.25:
        parts.append(f"Soğuk hava boşalması sinyali var (kapı olasılığı en fazla {pct(gate)}).")
    elif gate > 0:
        parts.append(f"Soğuk hava boşalması zayıf (kapı olasılığı en fazla {pct(gate)}).")
    return f"{name}: " + " ".join(parts)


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
        st = by["polar"]["status"]
        u = by["polar"]["value"]
        parts.append(f"Polar vorteks {u:.0f} m/s; "
                     + ("bölünme/kayma sinyali var, 2–5 hafta sonrası için soğuk hava riskini artırıyor." if st == "destekliyor"
                        else "güçlü ve kutupta ortalanmış, soğuğu kutupta tutuyor." if st == "aleyhte"
                        else "belirgin bir bozulma sinyali yok."))
    if "mjo" in by:
        parts.append(f"MJO faz {by['mjo'].get('phase')} (genlik {by['mjo']['value']:.1f}).")
    parts.append("Not: 1991–2020 ERA5 verisinde AO/NAO/MJO'nun İstanbul kar günlerine tek başına etkisi zayıf; "
                 "asıl belirleyici olan bölgesel desen (blok + kuzeydoğulu soğuk giriş + Karadeniz etkisi).")
    return "Büyük resim: " + " ".join(parts)


def _watch(days: list[dict], signals: list[dict], windows: list[dict]) -> list[str]:
    by = {s["key"]: s for s in signals}
    out = []
    blk_days = [d for d in days if _g(d.get("block"), "p_block") >= 0.4]
    gate_max = max((_g(d.get("outbreak"), "p_gate") for d in days), default=0.0)
    if blk_days and gate_max < 0.25:
        out.append(f"{_tarih(blk_days[0]['date'])} civarında blok kuruluyor ama soğuk hava kapılara inmiyor. "
                   "Kar için bloğun doğuya (40–60°D) kayıp Kırım üzerinden kuzeydoğulu akış başlatması gerekir: "
                   "Kırım'da 850 hPa ≤ −10°C ve K/KD rüzgar görülürse potansiyel hızla artar.")
    elif not blk_days:
        out.append("Skandinavya / Batı Rusya üzerinde blok yok: batılı (zonal) akış sürdükçe soğuk hava İstanbul'a inemez. "
                   "İlk izlenecek şey bu sektörde blok olasılığının %40'ı geçmesi.")
    if by.get("polar", {}).get("status") == "aleyhte":
        out.append("Polar vorteks güçlü: kutup kaçağı için GEFS 50 hPa'da rüzgarın belirgin zayıflaması ve "
                   "bölünme/kayma olasılığının %20'yi aşması beklenmeli.")
    if by.get("ao", {}).get("value", 0) >= 0.5:
        out.append("AO pozitif: GEFS AO tahmininin negatife dönmesi, Avrupa'ya soğuk hava boşalmasının erken habercisi olur.")
    if windows:
        w = windows[0]
        out.append(f"{_aralik(w['start'], w['end'])} penceresi için: ECMWF ve GEFS'in yakınsaması, 850 hPa ≤ −5°C üye oranının "
                   "%50'yi geçmesi ve yağış sinyalinin güçlenmesi gerekiyor.")
    out.append("Karadeniz suyu ılık (deniz etkisi için uygun): kuzeydoğulu soğuk giriş olursa Şile–Arnavutköy hattında "
               "deniz etkili kar beklenir.")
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
        top = max(comp, key=lambda c: c["index"])
        verdict = "Elimdeki tüm verilerle önümüzdeki 35 gün için İstanbul'da kar potansiyeli görmüyorum."
        if top["index"] >= 15:
            verdict += (f" En yakın aday {_tarih(top['date'])} civarı (endeks {round(top['index'])}/100), "
                        "ancak şu an potansiyel eşiğinin altında.")

    paragraphs = [p for p in (
        _big_picture(report.get("signals", [])),
        _period_text("Kısa vade (1–7 gün)", _period(days, 1, 7)),
        _period_text("Orta vade (8–15 gün)", _period(days, 8, 15)),
        _period_text("Uzun vade (16–35 gün, eğilim)", _period(days, 16, 35)),
    ) if p]

    return {
        "verdict": verdict,
        "windows": wins,
        "paragraphs": paragraphs,
        "watch": _watch(days, report.get("signals", []), wins),
        "index": [{"date": c["date"], "index": round(c["index"], 1)} for c in comp],
    }
