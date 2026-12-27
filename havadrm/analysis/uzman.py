"""Uzman tahmini: raporun bütün parçalarını okuyup bir tahmincinin yazdığı gibi hüküm, neden, güven ve yanılma payı üretir.

Yeni bir olasılık hesaplamaz; her cümle raporda ölçülmüş bir sayıya dayanır. Sıra:
hüküm → neden (büyük resim, soğuk nereye gidiyor) → kar için gereken altı koşul → dönem dönem beklenti → modeller → nerede yanılabilirim
→ fikrimi ne değiştirir.
"""
from __future__ import annotations

from datetime import date, timedelta

from ..config import T850_COLD, T850_MIXED, sea_effect_t850
from ..sources.marine import NOT, yedek_mi
from . import ssw
from .commentary import GUN_VADESI, _aralik, _g, _tarih, en_cok, pct, ulasma
from .senaryo import eksik_uye

GUNEY = (110.0, 290.0)                   # 850 hPa rüzgarı bu yönler arasından esiyorsa hava güneyden ya da batıdan gelir: ılık
TAMAM, SINIR, EKSIK = "tamam", "sınırda", "eksik"


def _d(x: float) -> str:
    return f"{x:.0f}°".replace("-", "−").replace("−0°", "0°")


def _durum(v: float, sinir: float, tam: float) -> str:
    return TAMAM if v >= tam else SINIR if v >= sinir else EKSIK


def _en(p: float, d: dict) -> str:
    return "Hiçbir üyede yok" if p <= 0 else f"En yüksek {pct(p)} ({_tarih(d['date'])})"


def _ust(ds: list[dict], part: str, k: str) -> tuple[float, dict | None]:
    c = [(_g(d.get(part), k), d) for d in ds if (d.get(part) or {}).get(k) is not None]
    return max(c, key=lambda x: x[0]) if c else (0.0, None)


def malzeme(days: list[dict], lo: int, hi: int, sst: float | None, su: str = "") -> list[dict]:
    """[lo, hi] vadedeki günlerde karın altı koşulu: bugünkü değer, gereken, durum."""
    ds = [d for d in days if lo <= d["lead"] <= hi]
    ens = [d for d in ds if d.get("ens")]
    out = []

    def ekle(ad, durum, simdi, gerek, neden):
        out.append({"ad": ad, "durum": durum, "simdi": simdi, "gerek": gerek, "neden": neden})
    once = [d for d in days if max(0, lo - 12) <= d["lead"] <= hi]
    b, bd = _ust(once, "block", "p_block")
    if bd:
        ekle("Kuzeyde engelleyici yüksek (blok)", _durum(b, .25, .40), _en(b, bd), "Üyelerin en az %40'ı",
             "Batıdan gelen ılık akışı keser. Tek başına yetmez; soğuğun doğru yere inmesi de gerekir.")
    k, kd = _ust(ds, "outbreak", "p_gate")
    if kd:
        ekle("Soğuğun Kırım ya da Balkan kapısından geçmesi", _durum(k, .15, .35), _en(k, kd) + (f"; {ulasma(en_cok(ds, 'p_reach_ist'))}" if k > 0 else ""), "Üyelerin en az %35'i",
             "Aynı üyede, aynı saatte soğuk ve en az 5 m/s kuzeyli rüzgâr aranır. Kapı açılmazsa soğuk doğuya ya da batıya kayar.")
    if ens:
        c, cd = _ust(ens, "ens", "p_cold")
        t = min(ens, key=lambda d: _g(d["ens"], "t850_min_mean", 99))
        ekle("İstanbul üzerinde yeterli soğuk", _durum(c, .25, .50), f"1500 metrede en düşük ortalama {_d(_g(t['ens'], 't850_min_mean', 99))} ({_tarih(t['date'])})", "Genellikle −8° ve altı",
             "İstasyon gözlemlerinde −8'in altında yağışın çoğu kar, −7 ile −5 arasında çoğu yağmur ya da karla karışık.")
        y, gun = _ust(ens, "ens", "p_soguk_yagis")
        if gun:
            ekle("Soğukla aynı anda yağış", _durum(y, .30, .50), _en(y, gun), "Üyelerin en az %50'si",
                 "Aynı üyede, aynı saatlerde hem −8° hem en az 1 mm yağış olmalı. Yağmurdan sonra gelen soğuk kar getirmez.")
        s, sd = _ust(ens, "ens", "p_sea_effect")
        if sd:
            ekle("Karadeniz bandı", _durum(s, .20, .40), _en(s, sd),
             f"1500 metrede {_d(sea_effect_t850(sst))} altı ve kuzeydoğu rüzgarı{su}" if sst is not None else "Soğuk hava ve kuzeydoğu rüzgarı",
             "Sıcak denizden beslenen bantlar İstanbul'un en bol karını getirir. Şart değildir, miktarı büyütür.")
        z = min(ens, key=lambda d: _g(d["ens"], "t2_min_mean", 99))
        tz = _g(z["ens"], "t2_min_mean", 99)
        ekle("Yerde tutacak soğuk", TAMAM if tz <= 1 else SINIR if tz <= 3 else EKSIK, f"En düşük sıcaklık ortalaması {_d(tz)} ({_tarih(z['date'])})", "1° ve altı",
             "Sahilde kar çoğu kez bu yüzden erir; yüksek kesimlerde önce tutar.")
    return out


def _akis(ds: list[dict]) -> str | None:
    y = [(d["ens"]["wdir850"], d) for d in ds if (d.get("ens") or {}).get("wdir850") is not None]
    if not y:
        return None
    gun = sum(GUNEY[0] <= a <= GUNEY[1] for a, _ in y)
    return "güney" if gun >= .7 * len(y) else "kuzey" if gun <= .3 * len(y) else "karışık"


def _neden(rep: dict, anomali: dict | None, ufuk: int) -> list[str]:
    """Büyük resim ve soğuğun neden geldiği ya da gelmediği."""
    days, out = rep["days"], []
    yakin = [d for d in days if 1 <= d["lead"] <= ufuk and d.get("ens")]
    hafta = ((anomali or {}).get("weeks") or [None])[0]
    M = {m["ad"]: m["t"] for m in ((hafta or {}).get("yorum") or {}).get("maddeler", [])}
    if M:
        s = " ".join(f"{ad}: {M[ad][0].lower() + M[ad][1:] if not M[ad].startswith(('Azor', 'İ')) else M[ad]}" for ad in ("Azor yükseği", "İskandinavya", "İzlanda alçağı") if ad in M)
        out.append(f"Bu haftanın haritası ({_aralik(hafta['start'], hafta['end'])}). {s}")
    b, bd = _ust(yakin, "block", "p_block")
    k, kd = _ust(yakin, "outbreak", "p_gate")
    sib, sd = _ust(yakin, "outbreak", "sh_west")
    if yakin:
        t = min(yakin, key=lambda d: _g(d["ens"], "t850_min_mean", 99))
        tm, yon, sebep = _g(t["ens"], "t850_min_mean", 99), _akis(yakin), []
        if k >= .35:
            sebep.append(f"Soğuk hava İstanbul'un kapısına iniyor: {_tarih(kd['date'])} civarında üyelerin {pct(k)} kadarı Kırım ya da Balkan kapısını açık gösteriyor.")
            if b >= .4:
                sebep.append(f"Bunu mümkün kılan, kuzeydeki blok ({pct(b)}, {_tarih(bd['date'])}): batıdan gelen ılık havanın önünü kesiyor.")
        else:
            if not bd:
                sebep.append("Blok verisi alınamadı.")
            elif b >= .4 and not kd:
                sebep.append(f"Kuzeyde blok bekleniyor ({pct(b)}, {_tarih(bd['date'])}), bu ilk koşul. Kırım ve Balkan kapısının verisi alınamadı.")
            elif b >= .4:
                sebep.append(f"Kuzeyde blok bekleniyor ({pct(b)}, {_tarih(bd['date'])}), bu ilk koşul. Ama soğuk bizim tarafa akmıyor: Kırım ve Balkan kapısı "
                              + ("kapalı kalıyor." if k <= 0 else f"en çok {pct(k)} olasılıkla açılıyor."))
            else:
                sebep.append(f"Kuzeyde batılı akışı kesecek bir blok yok (en çok {pct(b)}). Akış açık kaldıkça soğuk hava kutup çevresinde kalır, bize Atlantik havası gelir.")
            if sib >= 1035:
                sebep.append(f"Sibirya yükseği güçlü ({sib:.0f} hPa, {_tarih(sd['date'])}), yani doğuda soğuk hava var; onu Karadeniz'e itecek rüzgar eksik.")
        if yon == "güney":
            sebep.append("İstanbul'un 1500 metresinde rüzgar çoğu gün güneyden ve batıdan; bu hava ılıktır.")
        elif yon == "kuzey" and tm > T850_COLD:
            sebep.append("Rüzgar çoğu gün kuzeyden, ama getirdiği hava yeterince soğuk değil.")
        sebep.append(f"Sonuç: 1500 metrede en soğuk gün {_tarih(t['date'])}, ortalama {_d(tm)}; kar için genellikle −8° gerekir." if tm > T850_COLD else
                     f"Sonuç: 1500 metrede ortalama {_d(tm)} ({_tarih(t['date'])}); güçlü soğuk eşiği −8°'nin altına iniyor.")
        out.append(" ".join(sebep))
    S = {s["key"]: s for s in rep.get("signals") or []}
    u = []
    if "ao" in S and S["ao"].get("value") is not None:
        a = S["ao"]["value"]
        u.append(f"Kutup salınımı (AO) {a:+.1f}".replace("-", "−").replace(".", ",") + ". Soğuğun yönünü bölgesel akıştan izliyorum.")
    v = S.get("vortex") or S.get("polar")
    if v and v.get("value") is not None:
        hal, sw = _vorteks(rep, v["value"]), rep.get("ssw") or {}
        u.append(f"Kutup rüzgarı {v['value']:.0f} m/s" + (f", {hal}; ama {sw['b']}. Olursa asıl etkisi 2–6 hafta sonra görülür." if sw.get("asama") == "bekleniyor" else f", {hal}; 15 gün içinde yukarıdan gelecek bir bozulma beklemiyorum." if hal == "normalden güçlü" else ", zayıf; etkisi haftalar sonra ve çoğu kez önce Batı Avrupa'da görülür." if v["value"] < 20 else "."))
    for s in (rep.get("lagged") or {}).get("signals", []):
        for e in s["effects"]:
            if e["dir"] == "+" and e.get("factor", 1) > 1:
                u.append(f"{s['title']} geçmişte {_aralik(e['start'], e['end'])} arasına denk gelen günlerde karı artırmış; küçük bir artı sayıyorum.")
    if u:
        out.append("Uzun vadeli işaretler: " + " ".join(u))
    return out


def _vorteks(rep: dict, v: float) -> str:
    """Rüzgar o günün ölçülmüş normaline göre; eşik SSW bölümüyle aynı."""
    f = v - ssw.normal(date.fromisoformat(str(rep["days"][0]["date"])))
    return "normalden güçlü" if f > 10 else "normalden zayıf" if f < -12 else "normale yakın"


def _kisa(rep: dict, ufuk: int) -> list[dict]:
    """Üç kısa neden: soğuk yeterli mi, soğuğun yolu açık mı, kutup ne yapıyor. {"d": "+" kar lehine / "−" aleyhine / "·", "t"}"""
    yakin, out = [d for d in rep["days"] if 1 <= d["lead"] <= ufuk and d.get("ens")], []
    if yakin:
        t = min(yakin, key=lambda d: _g(d["ens"], "t850_min_mean", 99))
        tm, (b, bd), (k, kd) = _g(t["ens"], "t850_min_mean", 99), _ust(yakin, "block", "p_block"), _ust(yakin, "outbreak", "p_gate")
        out.append({"d": "−", "t": f"Soğuk yetmiyor: 1500 metrede en düşük {_d(tm)} ({_tarih(t['date'])}), kar için genellikle −8° gerekir."} if tm > T850_COLD else
                   {"d": "+", "t": f"Soğuk yeterli: 1500 metre {_d(tm)} ({_tarih(t['date'])}), sınır −8°."})
        out.append({"d": "+", "t": f"Soğuğun yolu açılıyor: Kırım ya da Balkan kapısı {pct(k)} olasılıkla açık ({_tarih(kd['date'])})."} if k >= .35 else
                   {"d": "·", "t": "Blok ya da kapı verisi alınamadı; soğuğun yolu için bir şey söylemiyorum."} if not (bd and kd) else
                   {"d": "−", "t": "Kuzeyde blok bekleniyor ama soğuk Karadeniz'e inmiyor." if b >= .4 else "Batıdan ılık hava geliyor; önünü kesecek bir blok yok."})
    S = {s["key"]: s for s in rep.get("signals") or []}
    v, ao = (S.get("vortex") or S.get("polar") or {}).get("value"), (S.get("ao") or {}).get("value")
    if v is not None and (_vorteks(rep, v) == "normalden güçlü" or v < 20):
        out.append({"d": "·", "t": f"Kutup rüzgarı güçlü (10 hPa, {v:.0f} m/s): soğuk kutupta kalır, ama geçmişte bizim karımızı azaltmadı."} if v >= 20 else
                   {"d": "+", "t": f"Kutup rüzgarı zayıf (10 hPa, {v:.0f} m/s): etkisi haftalar sonra görülebilir."})
    elif ao is not None:
        a = f"{ao:+.1f}".replace("-", "−").replace(".", ",")
        out.append({"d": "·", "t": f"Kutup salınımı (AO) {a}. İstanbul’a taşınım için tek başına yeterli bilgi vermiyor."})
    return out


def _donem(ad: str, ds: list[dict], gunluk: dict[str, dict], uzak: bool) -> dict | None:
    ens = [d for d in ds if d.get("ens")]
    if not ens:
        return None
    if len(ens) < len(ds):
        ad += f" ({len(ens)}/{len(ds)} günün verisi var)"
    t = min(ens, key=lambda d: _g(d["ens"], "t850_min_mean", 99))
    en = max(ens, key=lambda d: _g(d, "p"))
    p, tm = _g(en, "p"), _g(t["ens"], "t850_min_mean", 99)
    G = [gunluk[d["date"]] for d in ens if d["date"] in gunluk]
    c = []
    if G:
        a, z = G[0]["hi"], G[-1]["hi"]
        c.append(f"Gündüz {_d(min(g['hi'] for g in G))}–{_d(max(g['hi'] for g in G))}, gece {_d(min(g['lo'] for g in G))}–{_d(max(g['lo'] for g in G))}"
                 + (", giderek soğuyor." if a - z >= 3 else ", giderek ılıyor." if z - a >= 3 else "."))
        y = [g for g in G if g["sf"]]
        c.append("Yağış beklediğim günler: " + ", ".join(f"{_tarih(g['d'])} ({ {'k': 'kar', 's': 'karla karışık yağmur', 'y': 'yağmur'}[g['sf'][0]] })" for g in y) + "." if y else "Belirgin yağış beklemiyorum.")
    else:
        w = [d for d in ens if _g(d["ens"], "p_precip") >= .5]
        c.append(f"Yağış ihtimali en çok {_tarih(max(ens, key=lambda d: _g(d['ens'], 'p_precip'))['date'])} civarında." if w else "Yağış için öne çıkan bir gün yok.")
    c.append(f"850 hPa günlük minimumlarının en düşük üye ortalaması {_d(tm)} ({_tarih(t['date'])}).")
    ortak = [d for d in ens if d["ens"].get("p_soguk_yagis") is not None]
    if ortak:
        g = max(ortak, key=lambda d: d["ens"]["p_soguk_yagis"])
        c.append(f"Merkezde −8 °C ve altında en az 1 mm yağış gösteren en yüksek günlük pay {pct(g['ens']['p_soguk_yagis'])}.")
    c.append(f"En yüksek kar olasılığı {pct(p)} ({_tarih(en['date'])}), o günün normali {pct(_g(en, 'base'))}.")
    return {"ad": ad, "gun": _aralik(ds[0]["date"], ds[-1]["date"]), "t": " ".join(c), "p": round(p, 3), "uzak": uzak}


def _guven(k: dict, kd: list[dict]) -> str:
    """Güven cümlesi: aynı hükmün eski kışlardaki isabeti."""
    r = k.get("yakin")
    if k.get("hedef") == "yakin" and r:
        return f"Bu kadar gün kala, bu kadar üye buluşunca eski kışlarda 10 iddianın {round(10 * r['isabet'])} tanesi tuttu."
    yok = [x for x in kd if not x["var"]]
    if not yok:
        return ""
    s = "; ".join(f"{x['ad']} için 10'da {x['on']}" + (f" (takvim tek başına {x['tk']})" if x.get("tk") else "") for x in yok)
    return f"\"Kar yok\" dediğimde eski kışlarda haklı çıkma oranım: {s}. Takvimle fark küçükse güven modelden değil, mevsimden geliyor demektir."


def _yanilma(rep: dict, k: dict, days: list[dict]) -> list[dict]:
    out, r = [], k.get("yakin")
    if k.get("hedef") == "yakin" and r:
        g = [d for d in days if r["start"] <= d["date"] <= r["end"] and d.get("ens")]
        if g:
            pk = max(g, key=lambda d: _g(d, "p"))
            t = _g(pk["ens"], "t850_min_mean", -9)
            tz = _g(pk["ens"], "t2_min_mean", 0)
            if t > T850_COLD - 1 or tz > 2:
                out.append({"b": "Kar yerine yağmur", "t": f"1500 metre {_d(t)}, yer {_d(tz)}: bir iki derece ılık kalırsa sahil ilçelerinde kar, yağmura ya da sulu kara döner. En büyük riskim bu."})
            P = (pk["ens"].get("p_snow_point") or {})
            if P and max(P.values()) - P.get("merkez", 0) >= .15:
                out.append({"b": "Herkese aynı yağmaz", "t": f"Merkez ve sahilde kar olasılığı {pct(P['merkez'])}, kuzey ve yüksek kesimlerde {pct(max(P.values()))}. Şehirde yağmur varken Arnavutköy, Çatalca ya da Şile beyazlayabilir."})
            if (pk["ens"].get("model_spread") or 0) >= .25:
                out.append({"b": "Modeller anlaşmıyor", "t": "Biri belirgin kar gösterirken öteki göstermiyor. Birkaç güncelleme içinde birbirlerine yaklaşmazlarsa geri adım atarım."})
        if r.get("deniz") is not None and r["deniz"] >= .5:
            out.append({"b": "Miktar şaşırtabilir", "t": "Karadeniz bantları dardır: aynı gün bir ilçe 15 cm alırken komşusu 2 cm alabilir. Bandın yerini ancak radar gösterir."})
    elif r and r["uye"][0]:
        out.append({"b": "Yakında sürpriz olur mu", "t": f"{r['uye'][1]} üyenin {r['uye'][0]} tanesi {r['ad']} arasında kar gösteriyor{eksik_uye(r)}. Tutması için soğuğun beklediğimden güneye inmesi gerekir; "
                    + ("ihtimal küçük, gözüm orada." if r["pay"] < .15 else "bu payı küçümsemiyorum, bir sonraki raporda artarsa kararım değişir.")})
    u = k.get("uzak")
    if u and k.get("hedef") == "uzak":
        out.append({"b": "Uzak haftalar", "t": "Hareket görmek kar görmek değildir. 8–14 gün kala düzenin hareketleneceği görülebiliyor ama karın hangi haftaya geleceği takvimden iyi bilinemedi; 15. günden sonra hareket de az görülüyor. Bu haftaları plan yapmak için değil, izlemek için kullan."})
    ek = [e for e in rep.get("errors") or [] if e.startswith(("Ensemble", "Bloklama", "Soğuk hava", "ECMWF 46"))]
    if ek:
        out.append({"b": "Eksik veri", "t": "Bu raporda bazı kaynaklar alınamadı; güvenimi buna göre düşük tut."})
    return out


def _modeller(r: dict | None) -> list[dict]:
    """Seçilen dönemde her modelin kar gösteren üyeleri."""
    AD = {"ecmwf": "Avrupa (ECMWF)", "aifs": "Avrupa yapay zekâ (AIFS)", "gfs": "Amerikan (GFS)", "gem": "Kanada (GEM)"}
    out = []
    if r:
        for k, (a, n) in r["m"].items():
            out.append({"ad": AD[k], "n": a, "uye": n, "p": round(a / n, 3)})
    return out


def _degisim(k: dict, gecmis: list[dict], days: list[dict], bugun: str) -> str | None:
    old = max((h for h in gecmis if h.get("date", "9") < bugun), key=lambda h: h["date"], default=None)
    if not old:
        return None
    P = {d["date"]: _g(d, "p") for d in days if 1 <= d["lead"] <= GUN_VADESI}
    ort = [(P[g] - v, g, v) for g, v in (old.get("p") or {}).items() if g in P and v is not None]
    if not ort:
        return None
    f, g, v = max(ort, key=lambda x: abs(x[0]))
    ad = _tarih(old["date"])
    if abs(f) < .05:
        s = f"{ad} raporuna göre ilk 15 günde belirgin bir değişiklik yok; tahmin oturmuş görünüyor."
    else:
        s = f"{ad} raporuna göre en büyük değişiklik {_tarih(g)}: kar olasılığı {pct(v)} iken {pct(P[g])} oldu. " + ("Sinyal güçleniyor." if f > 0 else "Sinyal zayıflıyor.")
    esk = next((i for i in old.get("iddia") or [] if i.get("u") == (k.get("hedef") == "uzak")), None)
    r = k.get(k.get("hedef", ""), None)
    if esk and r and k.get("hedef") == "yakin":
        ayni = esk["start"] <= r["end"] and esk["end"] >= r["start"]
        s += " Tarihim yerinde duruyor." if ayni else f" O gün {_aralik(esk['start'], esk['end'])} demiştim, tarihim değişti."
    return s


def _bakilacak(rep: dict, k: dict, today: date) -> list[dict]:
    """Fikrimi değiştirecek somut işaretler, tarihiyle."""
    out = []
    r = k.get(k.get("hedef", ""), None)
    hz = rep.get("hareket")
    if k.get("hedef") == "uzak" and hz and hz["haftalar"]:
        w = next((w for w in hz["haftalar"] if w["start"] == hz["ozet"]["hafta"]), None)
        out.append({"t": "Uzak haftalarda", "ne": "Bir haftanın hareket puanı, o haftaya 8–14 gün kala 6'yı bulsun ve bağımsız bir model de (Avrupa ya da Kanada) aynı düzeni göstersin. Eski tahminlerde kar bu eşikten sonra belirgin arttı."})
        r = {"start": w["start"]} if w else None
    if not r:
        return out
    a = date.fromisoformat(r["start"])
    for x in r.get("oncu") or []:
        out.append({"t": _aralik(x["start"], x["end"]), "ne": f"{x['ad']}. Kar gösteren üyelerin {pct(x['kar'])} kadarında var, ötekilerin {pct(x['diger'])} kadarında."})
    gun = lambda n: (a - timedelta(n))
    for lo, hi, ne in ((12, 5, "İskandinavya ya da Batı Rusya'da blok olasılığı %40'ı geçsin."), (5, 2, "Kırım'da 1500 metre −10°'nin ya da Romanya'da −8°'nin altına insin ve rüzgar kuzeyden essin."),
                       (3, 1, "İstanbul'da 1500 metre −8°'nin altında kalsın ve Avrupa ile Amerikan modeli aynı günü göstersin.")):
        if gun(hi) > today:
            out.append({"t": _aralik(max(gun(lo), today).isoformat(), gun(hi).isoformat()), "ne": ne})
    if a - timedelta(GUN_VADESI) > today:
        out.insert(0, {"t": _tarih((a - timedelta(GUN_VADESI)).isoformat()), "ne": "Bu tarih 15 günlük ufka girer; o gün gerçek bir hüküm verebilirim."})
    return out


def build(rep: dict, anomali: dict | None = None, gecmis: list[dict] = ()) -> dict:
    """Rapor → {baslik, ozet, kisa[], neden[], malzeme[], malzeme_ad, malzeme_ozet, donem[], modeller[], guven, yanilma[], bakilacak[], degisim}"""
    days, k = rep.get("days") or [], rep.get("karar") or {}
    if not any(d.get("ens") for d in days):
        return {}
    today = date.fromisoformat(days[0]["date"])
    sst = (rep.get("sst") or {}).get("sst")
    y, hz = k.get("yakin"), rep.get("hareket")
    kar_var = k.get("hedef") == "yakin" and bool(y)
    # koşullar kar bekleniyorsa o döneme, beklenmiyorsa ilk 10 güne bakar: soru "neden var" ya da "neden yok"
    lo, hi = (y["lead"], y["lead"] + (date.fromisoformat(y["end"]) - date.fromisoformat(y["start"])).days) if kar_var else (1, 10)
    mal = malzeme(days, lo, hi, sst, f". Su sıcaklığı: {NOT}" if yedek_mi(rep.get("sst")) else "")
    tam, eks = [m for m in mal if m["durum"] == TAMAM], [m for m in mal if m["durum"] == EKSIK]
    donem_ad = y["ad"] if kar_var else _aralik(days[1]["date"], days[min(10, len(days) - 1)]["date"])
    ana = next((m for m in mal if m["ad"].startswith("İstanbul üzerinde") and m["durum"] != TAMAM), eks[0] if eks else None)
    ozet = []
    if kar_var:
        ozet.append(f"{y['ad']} arasında İstanbul'da kar bekliyorum." if y["isabet"] >= .45 else f"{y['ad']} arasında kar ihtimali ciddi, ama kesin değil.")
        if y["uye"][0]:
            ozet.append(f"{y['uye'][1]} model üyesinin {'tamamı' if y['uye'][0] == y['uye'][1] else str(y['uye'][0]) + ' tanesi'} bu dönemde kar yağdırıyor{eksik_uye(y)}; kar veren üyelerin ortası {y['cm'][1]:.0f} cm.")
        if k.get("ayrica"):
            ozet.append(k["ayrica"])
    else:
        yok = next((x for x in (k.get("baslik") or "", (k.get("alt") or "").split(". ")[0]) if "gününe kadar" in x), None)
        ozet.append(f"{yok.rstrip('.')}." if yok else "Yakın günlerde belirgin bir kar sinyali yok.")
        if ana:
            ozet.append(f"Asıl eksik, {ana['ad'] if ana['ad'].startswith('İ') else ana['ad'][0].lower() + ana['ad'][1:]}: {ana['simdi'][0].lower() + ana['simdi'][1:]}, gereken {ana['gerek'][0].lower() + ana['gerek'][1:]}.")
        if hz:
            ozet.append(f"{hz['ozet']['b']}. {hz['ozet']['t']}".strip())
    gun = {g["d"]: g for g in rep.get("gunluk") or []}
    donem = [x for x in (_donem("Bugün–2. gün", [d for d in days if 0 <= d["lead"] <= 2], gun, False), _donem("3–6. gün", [d for d in days if 3 <= d["lead"] <= 6], gun, False),
                         _donem("7–15. gün", [d for d in days if 7 <= d["lead"] <= GUN_VADESI], {}, False)) if x]
    if hz and hz["haftalar"]:
        H = hz["haftalar"]
        donem.append({"ad": "Uzak haftalar", "gun": _aralik(H[0]["start"], H[-1]["end"]), "p": None, "uzak": True,
                      "t": " ".join(f"{w['ad']}: {w['duzey']}{', ' + w['yon'] if w['yon'] in ('güçleniyor', 'zayıflıyor') else ''}." for w in H) + " Bu haftalarda gün ya da kar sözü vermiyorum, düzenin kıpırdayıp kıpırdamadığına bakıyorum."})
    return {"baslik": k.get("baslik") or (rep.get("commentary") or {}).get("verdict") or "", "ozet": ozet, "kisa": _kisa(rep, max(hi, 10) if kar_var else 10), "neden": _neden(rep, anomali, max(hi, 10) if kar_var else 10),
            "malzeme": mal, "malzeme_ad": donem_ad, "malzeme_ozet": f"{len(mal)} koşulun {len(tam)} tanesi tamam, {len(eks)} tanesi eksik.",
            "donem": donem, "modeller": _modeller(y), "avrupa": None, "model_ad": (y or {}).get("ad"),
            "guven": _guven(k, k.get("kademe") or []), "yanilma": _yanilma(rep, k, days), "bakilacak": _bakilacak(rep, k, today),
            "degisim": _degisim(k, list(gecmis), days, days[0]["date"])}
