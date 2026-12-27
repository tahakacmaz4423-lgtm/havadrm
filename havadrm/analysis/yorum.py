"""İstanbul tahmin metinleri. Girdi, raporu hazırlayan aynı koşunun sayısal alanlarıdır."""
from datetime import date, timedelta
from math import isfinite
import numpy as np

from ..config import AVRUPA
from .snow import agirlik
from .commentary import GUN_VADESI

DAY = timedelta(days=1)
MONTH = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()


def label(d):
    return f"{d.day} {MONTH[d.month - 1]}"


def pct(p):
    if 0 < p < .005:
        return "%1’in altında"
    return f"%{int(100*p+.5)}"


def num(x):
    return f"{x:.1f}".replace(".", ",").replace("-", "−")


def daily(row, pool):
    d = date.fromisoformat(row["date"])
    e = row.get("ens") or {}
    records = {m: pool[m][d] for m in e.get("models", {}) if m in pool and d in pool[m]}
    if not records:
        return {"date": row["date"], "title": "Veri yetersiz", "text": "Bu günün model alanları eksik. Günlük tahmin üretmedim."}
    weights = agirlik(records, AVRUPA)
    def mean(key):
        return sum(weights[m]*r[key] for m,r in records.items())
    wet, snow, edge, rain = map(mean, ("p_precip", "faz", "sinir", "ilik"))
    cold, both = mean("p_cold"), mean("p_soguk_yagis")
    low, high = mean("t2_min_mean"), mean("t2_max_mean")
    city = row["p"]
    # Bir gün içinde farklı saatlerde birden fazla tür ortaya çıkabilir.
    wet = round(wet, 6)
    snow, edge, rain = [round(v, 6) for v in (snow,edge,rain)]
    if wet < .30:
        title = "Merkezde yağış ihtimali düşük"
    elif wet < .50:
        title = "Merkezde yağış ihtimali var"
    elif snow >= .5 and rain >= .5:
        title = "Merkezde yağış türü gün içinde değişebilir"
    elif snow >= .5:
        title = "Merkezde kar koşulları öne çıkıyor"
    elif edge >= .5:
        title = "Merkezde yağış türü sınırda"
    elif rain >= .5:
        title = "Merkezde yağmur öne çıkıyor"
    else:
        title = "Merkezde yağış bekleniyor, türü belirsiz"
    parts = [f"Merkez için ortalama en düşük sıcaklık {num(low)} °C, en yüksek {num(high)} °C. "
             f"En az 1 mm yağış gösteren ağırlıklı senaryo payı {pct(wet)}."]
    if cold >= .30 and wet >= .30 and both < .2 and snow < .10:
        parts.append(f"Soğuk ve yağış çoğu senaryoda çakışmıyor. 850 hPa sıcaklığı −8 °C veya altındayken en az 1 mm yağış gösterenlerin payı {pct(both)}.")
    elif wet >= .3:
        parts.append(f"Üst seviye ve yüzeyde kar koşulları varken en az 1 mm yağış gösteren senaryoların payı {pct(snow)}.")
    if city >= .1 and snow < .1:
        parts.append("İl geneli kar hesabı merkez dışındaki üç noktayı da içerir.")
    if row.get("lead", 0) > 7:
        parts.append("Yağışın günü kayabilir. Komşu günlerle birlikte izle.")
    spread = e.get("model_spread")
    if len(records) == 1:
        parts.append("Tek model var, modeller arası karşılaştırma yapılamadı.")
    elif spread is not None and spread >= .25:
        parts.append(f"İl genelinde modellerin kar payı arasında {round(100*spread)} puan fark var.")
    n = sum(r["members"] for r in records.values())
    total = sum(r["tum"] for r in records.values())
    hours = min(r["saat"] for r in records.values())
    if hours < 24:
        parts.append(f"Kısmi gün. En kısa model kapsamı {hours} saat.")
    for m, x in (e.get("eksik") or {}).items():
        parts.append(f"{m} bu günün yalnız {x['saat']} saatini veriyor, ortalamaya katılmadı. O saatlerde il genelinde {x['uye']} üyenin {x['gosteren']} tanesi kar gösteriyor, kalanı bilinmiyor.")
    if n < total:
        parts.append(f"Eksik alanlar nedeniyle {total-n} üye dışarıda kaldı.")
    if n < .9*total or hours < 24:                 # birkaç üyenin eksiği güveni düşürmez
        row["confidence"] = "Düşük"
    return {"date":row["date"], "title":title, "text":" ".join(parts), "low":round(low,1), "high":round(high,1),
            "wet":round(wet,3), "phase":round(snow,3), "overlap":round(both,3), "city":round(city,3),
            "members":n, "hours":hours, "models":list(records)}


def paths(days, pool):
    """Aynı modelin aynı üyesini takip et. Sadece yedi tam günü olan üyeleri say."""
    if len(days)!=7 or any(g.get("hours")!=24 for g in days):
        return {}
    shared = set.intersection(*(set(g["models"]) for g in days))
    votes = {}
    for m in sorted(shared):
        tracks = []
        K = {pool[m][date.fromisoformat(g["date"])].get("kosu", "") for g in days}
        if len(K) != 1 or None in K:                   # aynı numara, başka koşuda başka üyedir
            continue
        for g in days:
            ids, snowy, wet = pool[m][date.fromisoformat(g["date"])]["_rows"]
            tracks.append(dict(zip(ids, zip(snowy, wet))))
        ids = set.intersection(*(set(r) for r in tracks))
        if ids:
            events = np.array([[r[k] for r in tracks] for k in sorted(ids)],bool)
            votes[m] = (len(ids), float(events[:,:,0].any(1).mean()),float(events[:,:,1].sum(1).mean()))
    if not votes:
        return {}
    w = agirlik(votes, AVRUPA)
    return {"paths":sum(r[0] for r in votes.values()), "models":list(votes),
            "any":round(sum(w[m]*r[1] for m,r in votes.items()),3),
            "wet_days":round(sum(w[m]*r[2] for m,r in votes.items()),1)}


def weekly(start, today, daily_rows, ref, pool):
    end = start + 6*DAY
    use = [g for g in daily_rows if "wet" in g and start.isoformat() <= g["date"] <= end.isoformat()]
    lines = []
    summary = paths(use,pool)
    if use:
        wet = max(use,key=lambda x:x["wet"])
        cold = min(use,key=lambda x:x["low"])
        if len(use) < 7:
            lines.append(f"Günlük veri bu haftanın {len(use)} gününü kapsıyor.")
        elif not summary:
            lines.append("Yedi tam günü ortak kapsayan üyeler bulunmadığı için haftalık üye payı hesaplanmadı.")
        lines.append(f"Merkezde en düşük sıcaklık tahmini {label(date.fromisoformat(cold['date']))} için {num(cold['low'])} °C.")
        if wet["wet"] >= .30:
            peak = [label(date.fromisoformat(g["date"])) for g in use if g["wet"] == wet["wet"]]
            lines.append(f"Merkezde 1 mm yağış için en yüksek senaryo payı {pct(wet['wet'])} ({', '.join(peak)}).")
        else:
            lines.append("Kapsanan günlerde merkezde 1 mm yağış sinyali zayıf.")
        peak = max(use,key=lambda g:g["city"])
        if peak["city"] >= .1:
            lines.append(f"İl genelinde günlük kar olasılığı en yüksek {label(date.fromisoformat(peak['date']))} günü ({pct(peak['city'])}).")
        else:
            lines.append("İncelenen günlerde il genelinde günlük kar olasılığı %10’un altında.")
        if len(use)>=3 and (date.fromisoformat(use[-1]["date"])-date.fromisoformat(use[0]["date"])).days == len(use)-1:
            change = use[-1]["high"] - use[0]["high"]
            if abs(change) >= 3:
                direction = "artıyor" if change>0 else "azalıyor"
                lines.append(f"İlk ve son gün arasında merkezde en yüksek sıcaklık {num(abs(change))} °C {direction}.")
        if summary:
            lines.append(f"Haftanın tamamını gören {summary['paths']} üyede merkez için ortalama {num(summary['wet_days'])} yağışlı gün var. "
                         f"Dört noktadan birinde en az bir gün 1 cm kar gösteren ağırlıklı üye payı {pct(summary['any'])}.")
    if ref:
        temp, rain = ref.get("t_anom"),ref.get("precip_anom")
        def diff(x,unit,a,b):
            if x is None or not isfinite(x):
                return ""
            if abs(x) < .05:
                return "normaline yakın"
            return f"normalden {num(abs(x))} {unit} {a if x>0 else b}"
        for name,t in [("Merkezin haftalık ortalama yüzey sıcaklığı",diff(temp,"°C","yüksek","düşük")),
                       ("Haftalık toplam yağış", diff(rain,"mm","fazla","az"))]:
            if t:
                lines.append(f"{name} {t}.")
        p,b = ref.get("p"),ref.get("base")
        if (end-today).days > GUN_VADESI and p is not None and b is not None:
            lines.append(f"Haftalık atmosfer düzeninden hesaplanan en az bir kar günü olasılığı {pct(p)}, haftanın normali {pct(b)}.")
    if not use:
        if (end-today).days <= GUN_VADESI:
            lines.append("Günlük model verileri yetersiz.")
        else:
            lines.append("Tek bir gün seçmek için erken." if ref else "Haftalık model verisi bulunmuyor.")
    if ref and (end-today).days>GUN_VADESI:
        lines.append("Haftalık ortalama, kısa bir soğuk geçişinin zamanını göstermez.")
    return {"start":start.isoformat(),"end":end.isoformat(),"text":" ".join(lines),"covered":len(use),**summary}


def build(report,pool):
    rows = sorted(report["days"],key=lambda g:g["date"])
    if not rows:
        return {}
    today = date.fromisoformat(rows[0]["date"])
    daily_rows=[daily(r,pool) for r in rows if 0<=r["lead"]<=GUN_VADESI]
    refs = {w["start"]:w for w in report.get("weeks",[])}
    start=today-today.weekday()*DAY
    weeks=[]
    while start<=today+35*DAY:
        weeks.append(weekly(start,today,daily_rows,refs.get(start.isoformat()),pool))
        start+=7*DAY
    return {"days":daily_rows,"weeks":weeks,"version":1}
