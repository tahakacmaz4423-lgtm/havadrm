"""Takip rehberi: karın öncüllerini zaman sırasıyla izler — şu an nereye, hangi eşiğe bakılmalı?"""
from __future__ import annotations


from ..config import sea_effect_t850
from ..sources.marine import ek
from .commentary import _t, _tarih, pct

STATES = ("tamam", "yaklaşıyor", "uzak", "veri yok")


KISA = {"vorteks": "kutup vorteksi zayıfladı", "sibirya": "Sibirya yükseğinin batıya uzanması bekleniyor", "kirim": "Kırım kapısı", "balkan": "Balkan kapısı",
        "istanbul": "İstanbul üzerinde yeterli soğuk", "karadeniz": "Karadeniz bandı"}


def _olasi(ad: str, x: tuple) -> str:
    """"en çok %0" yerine düz söz"""
    return f"{ad} beklenmiyor" if x[0] <= 0 else f"{ad} olasılığı en çok {pct(x[0])} ({_tarih(x[1])})"


def ozet(steps: list[dict]) -> str:
    """Tek cümle: ne bekleniyor, ne eksik. Bunlar bugünkü gözlem değil, tahmindeki en elverişli günlerdir."""
    S = {s["key"]: s["state"] for s in steps}
    blok, gun = next(((s["name"], s.get("date")) for s in steps if s["key"] == "blok"), ("blok", None))
    on = [f"{blok} bekleniyor{f' ({_tarih(gun)})' if gun else ''}" if k == "blok" else KISA[k] for k in ("blok", "sibirya") if S.get(k) == "tamam"]
    kapi = [KISA[k] for k in ("kirim", "balkan") if S.get(k) == "tamam"]
    if S.get("istanbul") == "tamam":
        return "Soğuk İstanbul'a ulaşıyor" + (" ve Karadeniz bandı da kurulabilir." if S.get("karadeniz") == "tamam" else "; kar için yağışın aynı saatlere denk gelmesi gerekiyor.")
    if kapi:
        return f"{' ve '.join(kapi)} açılıyor, yani soğuk yola çıktı; ama İstanbul üzerinde henüz kar için yeterli soğuk görünmüyor."
    yakin = [KISA[k] for k in ("kirim", "balkan") if S.get(k) == "yaklaşıyor"]
    eksik = f"{yakin[0]} henüz tam açılmadı" if yakin else "soğuğu bize getirecek kapılar (Kırım ve Balkanlar) kapalı"
    if any(S.get(k) == "veri yok" for k in ("blok", "kirim", "balkan", "istanbul")):
        return "Kar koşullarının bir bölümünün verisi alınamadı; bu raporda kar var ya da yok demiyorum."
    if on:
        t = "; ".join(on)
        return f"{t[0].upper() + t[1:]}, yani ilk koşul{'lar' if len(on) > 1 else ''} oluşabilir. Ama {eksik}; o yüzden yakında kar beklemiyorum."
    return f"Tahminlerde ilk koşullar bile yok: batılı akışı kesecek bir blok görünmüyor ve {eksik}. O yüzden yakında kar beklemiyorum."


def _best(days: list[dict], lo: int, hi: int, f, high: bool = True):
    """[lo, hi] öngörü gününde en iyi (değer, gün)."""
    c = [(f(d), d["date"]) for d in days if lo <= d["lead"] <= hi and f(d) is not None]
    if not c:
        return None
    return max(c, key=lambda x: x[0]) if high else min(c, key=lambda x: x[0])


def _state(value, near, met, high=True):
    if value is None:
        return "veri yok"
    v, n, m = (value, near, met) if high else (-value, -near, -met)
    return "tamam" if v >= m else "yaklaşıyor" if v >= n else "uzak"


def build(rep: dict) -> dict:
    """Rapor → {steps: [...], focus: anahtar, text}. Adımlar, kara uzaklık sırasıyla (haftalar → saatler)."""
    days = rep.get("days", [])
    sst, yol = ((rep.get("sst") or {}).get(k) for k in ("sst", "yol"))
    kay = ek(rep.get("sst"))
    su = f", rüzgarın geçeceği açık denizde {yol:.0f}°C" if yol and round(yol) != round(sst) else ""
    ob = lambda k: (lambda d: (d.get("outbreak") or {}).get(k))
    ens = lambda k: (lambda d: (d.get("ens") or {}).get(k))
    pol = (rep.get("polar") or {}).get("ecmwf_ifs025") or []
    steps = []

    def add(key, name, lat, lon, when, need, best, state, now, why):
        steps.append({"key": key, "name": name, "lat": lat, "lon": lon, "when": when, "need": need, "now": now,
                      "date": best[1] if best else None, "state": state, "why": why})

    u = pol[0]["u60_q"][1] if pol else None
    umin = min(pol, key=lambda r: r["u60_q"][1]) if pol else None
    add("vorteks", "Kutup vorteksi", 82.0, 20.0, "2–6 hafta önce", "10 hPa rüzgarı 15 m/s altına insin ya da bölünme olasılığı %20'yi geçsin",
        (None, umin["date"]) if umin else None,
        "veri yok" if not pol else "tamam" if max(r["p_split"] for r in pol) >= .2 or umin["u60_q"][1] < 15 else
        "yaklaşıyor" if umin["u60_q"][1] < 24 else "uzak",
        f"Bugünün tahmini {u:.0f} m/s, 15 günde en düşük {umin['u60_q'][1]:.0f} m/s" if pol else "Veri alınamadı",
        "Zayıflarsa AO 10–20 gün sonra düşer ve soğuk önce Batı Avrupa'ya iner; Türkiye 20–40 gün sonra çoğu kez ılık kalır.")

    b = _best(days, 0, 15, lambda d: (d.get("block") or {}).get("p_block"))
    bl = next((d["block"] for d in days if b and d["date"] == b[1]), None)
    lon = float(max(bl["p_lon"], key=bl["p_lon"].get)) if bl else 35.0
    where = "İskandinavya" if lon <= 30 else "Batı Rusya"
    add("blok", f"{where} bloğu", 62.0, lon, "5–12 gün önce", "Blok olasılığı %40'ı geçsin", b, _state(b and b[0], .25, .40),
        f"En yüksek {pct(b[0])} ({_tarih(b[1])})" if b else "Veri alınamadı",
        "Batılı akışı keser, doğu kenarından soğuk havayı güneye iter.")

    s = _best(days, 0, 12, ob("sh_west"))
    add("sibirya", "Sibirya yüksek basıncı, batı ucu", 50.0, 50.0, "3–8 gün önce", "Basınç 1035 hPa'yı geçsin", s,
        _state(s and s[0], 1029, 1035), f"En yüksek {s[0]:.0f} hPa ({_tarih(s[1])})" if s else "Veri alınamadı",
        "Batıya uzanırsa Karadeniz'e kuzeydoğulu soğuk akış başlatır.")

    k = _best(days, 0, 12, ob("p_ne"))
    kt = _best(days, 0, 12, ob("kirim_t850"), high=False)
    add("kirim", "Kırım (kuzeydoğu kapısı)", 46.0, 34.0, "2–5 gün önce", "Aynı saatte 850 hPa −10°C altı ve kuzey–doğu arası en az 5 m/s rüzgar", k,
        _state(k and k[0], .15, .35), f"{_olasi('Kapının açılma', k) if k[0] > 0 else 'Kapı kapalı'}; en soğuk {_t(kt[0])}" if k else "Veri alınamadı",
        "İstanbul'un en kuvvetli karları genelde bu kapıdan gelir.")

    n = _best(days, 0, 12, ob("p_nw"))
    nt = _best(days, 0, 12, ob("balkan_t850"), high=False)
    add("balkan", "Romanya–Bulgaristan (Balkan kapısı)", 44.5, 26.0, "1–3 gün önce", "Aynı saatte 850 hPa −8°C altı ve kuzeybatı–kuzeydoğu arası en az 5 m/s rüzgar", n,
        _state(n and n[0], .15, .35), f"{_olasi('Kapının açılma', n) if n[0] > 0 else 'Kapı kapalı'}; en soğuk {_t(nt[0])}" if n else "Veri alınamadı",
        "Soğuk hava Trakya'ya buradan girer.")

    c = _best(days, 0, 10, ens("p_cold"))
    ct = _best(days, 0, 10, ens("t850_min_mean"), high=False)
    add("istanbul", "İstanbul üzeri (1500 m)", 41.01, 28.98, "0–3 gün önce", "850 hPa −8°C altı, üyelerin en az yarısında", c,
        _state(c and c[0], .25, .50), f"{f'En çok {pct(c[0])} ({_tarih(c[1])})' if c[0] > 0 else 'Hiçbir üyede yok'}; en soğuk ortalama {_t(ct[0])}" if c else "Veri alınamadı",
        "Yağışın kar olarak inmesi için gereken soğuk.")

    e = _best(days, 0, 10, ens("p_sea_effect"))
    add("karadeniz", "Güneybatı Karadeniz", 42.2, 29.8, "Aynı gün",
        (f"850 hPa {_t(sea_effect_t850(sst))} altına insin (bant için su ile fark 13°C, kar için −8°C) ve rüzgar kuzeydoğudan essin" if sst else "Deniz etkisi koşulu"), e,
        _state(e and e[0], .20, .40), (f"Su {sst:.0f}°C{kay}{su}; " if sst else "") + (_olasi("deniz etkisi", e) if e else "veri alınamadı"),
        "Radarda Şile–Zonguldak açığından gelen bantları bu bölgede ara.")

    known = [s for s in steps if s["state"] != "veri yok"]
    ladder = [s for s in known if s["key"] != "vorteks"]
    wins = (rep.get("commentary") or {}).get("windows") or []
    if wins:
        lead = wins[0]["lead"]
        order = ["blok", "sibirya"] if lead > 8 else ["kirim", "balkan"] if lead > 3 else ["istanbul", "karadeniz"]
        focus = next((k for k in order if any(s["key"] == k and s["state"] != "tamam" for s in known)), order[0])
    else:
        focus = next((s["key"] for s in ladder if s["state"] != "tamam"), ladder[-1]["key"] if ladder else None)
    fs = next((s for s in steps if s["key"] == focus), None)
    text = f"Şu an {fs['name']} bölgesini izle: {fs['need'][0].lower() + fs['need'][1:]}." if fs else "Veri alınamadığı için takip önerisi yok."
    return {"steps": steps, "focus": focus, "text": text, "ozet": ozet(steps) if len(known) > 3 else ""}
