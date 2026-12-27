"""Gecikmeli etkiler: bugün görülen bir işaretin Türkiye'ye haftalar sonra yansıması.

Pencere ve büyüklükler 1979–2025 NCEP/NCAR yeniden analizinde olay bileşimiyle ölçüldü; yalnız iki yarıda da
(1979–2001, 2002–2025) aynı yönde ve rastgele yıllardan %3 düzeyinde ayrılan sonuçlar alındı. Kar oranları
1991–2020 ERA5 kar günlerindendir. factor: olasılığın dayandığı normale uygulanan çarpan; yalnız kışlar dışarıda
bırakılarak sınandığında isabeti (az da olsa) artıran işaretlerde 1'den farklıdır ve ölçülen oranın yarısına çekilmiştir.
"""
from __future__ import annotations

from datetime import date, timedelta

from .commentary import _tarih

VORTEX_WEAK = -24.0   # m/s, 5 günlük ortalamanın normalden farkı (Ara–Şub en zayıf %10)
VORTEX_DROP = -20.0   # m/s, 10 gündeki değişim
BLOCK_P = 0.5

EFFECTS = {
    "vorteks": [
        {"lo": 10, "hi": 20, "dir": "~", "factor": 1.0,
         "text": "AO düşer: soğuk hava kutuptan güneye sarkar, ama önce Batı ve Orta Avrupa'ya iner."},
        {"lo": 20, "hi": 40, "dir": "−", "factor": 1.0,
         "text": "Türkiye geçmişte bu dönemde ortalama 1°C daha ılık geçti; İstanbul'da kar günü normalin 0,93 katıydı. "
                 "Soğuk batıya inerken Türkiye lodos tarafında kalıyor."},
    ],
    "mjo78": [{"lo": 20, "hi": 40, "dir": "~", "factor": 1.0,
               "text": "Geçmişte bu dönemde İstanbul'da kar günü normalin 1,19 katıydı."}],
    "mjo56": [{"lo": 20, "hi": 40, "dir": "−", "factor": 1.0,
               "text": "Geçmişte Türkiye bu dönemde 0,3°C daha ılıktı; İstanbul'da kar günü normalin 0,91 katıydı."}],
    "blok": [{"lo": 1, "hi": 10, "dir": "+", "factor": 1.0,
              "text": "Türkiye ortalama 1,4°C soğur; geçmişte kar günü normalin 1,49 katıydı."},
             {"lo": 11, "hi": 20, "dir": "+", "factor": 1.18,
              "text": "Soğuk sürer (ortalama 0,6°C); geçmişte kar günü normalin 1,37 katıydı."}],
}
TITLES = {"vorteks": "Kutup rüzgarı yavaşladı", "mjo78": "MJO 7–8. fazda", "mjo56": "MJO 5–6. fazda",
          "blok": "İskandinavya bloğu"}


def _mean5(strat: list[dict], i: int, k: str) -> float | None:
    seg = strat[max(0, i - 4):i + 1]
    return sum(r[k] for r in seg) / len(seg) if len(seg) == 5 else None


def vortex_state(strat: list[dict]) -> dict | None:
    """Kutup rüzgarının son 45 gün + 15 günlük tahmindeki ilk yavaşlama olayı ve bugünkü durumu."""
    if len(strat) < 15:
        return None
    rows = [{**r, "a": r["u"] - r["clim"]} for r in strat]
    ev = None
    for i, r in enumerate(rows):
        u, a = _mean5(rows, i, "u"), _mean5(rows, i, "a")
        prev = _mean5(rows, i - 10, "u") if i >= 14 else None
        if u is None:
            continue
        drop = u - prev if prev is not None else 0.0
        if u < 0 or a <= VORTEX_WEAK or drop <= VORTEX_DROP:
            ev = {"date": r["date"], "forecast": r["forecast"], "u": u, "drop": drop}
            break
    past = [r for r in rows if not r["forecast"]]              # tamamlanmış gün yoksa "şimdi" de yoktur: tahminin son günü bugünün yerine geçmez
    now = past[-1] if past else {"u": None, "clim": None, "date": None}
    fc = [r for r in rows if r["forecast"]]
    return {"event": ev, "now": now["u"], "clim": now["clim"], "date": now["date"], "ago10": past[-11]["u"] if len(past) > 10 else None,
            "min_fc": min((r["u"] for r in fc), default=None)}


def detect(today: date, strat: list[dict], rmm: list[dict], sysd: dict[date, dict]) -> list[dict]:
    """Etkisi henüz bitmemiş işaretler: [{key, title, date, forecast, now, effects: [{start, end, dir, factor, text}]}]."""
    found = []
    v = vortex_state(strat)
    if v and v["event"]:
        e = v["event"]
        found.append(("vorteks", e["date"], e["forecast"], f"5 günlük ortalama {e['u']:.0f} m/s, 10 günde değişim {e['drop']:+.0f} m/s".replace("-", "−")))
    recent = [r for r in rmm if today - timedelta(days=40) <= r["date"] <= today and r["amp"] >= 1]
    for key, phases in (("mjo78", (7, 8)), ("mjo56", (5, 6))):
        hit = [r for r in recent if r["phase"] in phases]
        if hit:
            # son kesintisiz dönemin başlangıcı
            start = hit[-1]
            for r in reversed(hit[:-1]):
                if (start["date"] - r["date"]).days > 3:
                    break
                start = r
            found.append((key, start["date"], False, f"genlik {start['amp']:.1f}".replace(".", ",")))
    blk = next((d for d in sorted(sysd) if (d - today).days <= 10 and sysd[d]["p_isk"] >= BLOCK_P), None)
    if blk:
        found.append(("blok", blk, blk >= today, f"model üyelerinin %{round(100 * sysd[blk]['p_isk'])} kadarında kurulu"))
    out = []
    for key, d, fc, now in found:
        eff = [{"start": (d + timedelta(days=e["lo"])).isoformat(), "end": (d + timedelta(days=e["hi"])).isoformat(),
                **{k: e[k] for k in ("dir", "factor", "text")}} for e in EFFECTS[key]]
        eff = [e for e in eff if e["end"] >= today.isoformat()]
        if eff:
            out.append({"key": key, "title": TITLES[key], "date": d.isoformat(), "forecast": fc, "now": now, "effects": eff})
    return out


def factor(signals: list[dict], d: date) -> float:
    f = 1.0
    for s in signals:
        for e in s["effects"]:
            if e["start"] <= d.isoformat() <= e["end"]:
                f *= e["factor"]
    return f


def summary(today: date, strat: list[dict], signals: list[dict]) -> dict:
    """Uygulamada gösterilecek kutup rüzgarı cümlesi ve etki takvimi."""
    v = vortex_state(strat)
    text = "Kutup rüzgarı verisi alınamadı."
    if v:
        n = lambda x: f"{x:.0f}".replace("-", "−")
        text = (f"Kutup rüzgarının son tamamlanan günü {_tarih(str(v['date']))}: {n(v['now'])} m/s, normali {n(v['clim'])} m/s." if v["date"] else
                "Kutup rüzgarında tamamlanmış gün yok; yalnız tahmin var.")
        if not v["event"]:
            text += (f" Yavaşlama yok (15 günlük tahminde en düşük {n(v['min_fc'])} m/s), bu yüzden 20–40 günlük etki takvimi henüz başlamadı."
                     if v["min_fc"] is not None else " Yavaşlama yok, etki takvimi henüz başlamadı.")
    return {"text": text, "signals": signals}
