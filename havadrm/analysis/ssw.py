"""Ani stratosferik ısınma (SSW): kutup girdabının rüzgarı ters döndü mü, dönecek mi, dönerse İstanbul için ne demek?

Ölçümler `araclar/ssw_olcum.py` (ERA5, 1959–2026, 68 kıştaki 47 SSW) ve `araclar/ssw_tahmin.py` (GEFS'in 2000–2019 eski
tahminleri) ile yapıldı, sonuçları data/ssw.json'dadır:
- Üye payı doğrudan olasılık diye yazılmaz; eski tahminlerde o pay görüldüğünde kaç kez gerçekten döndüğü yazılır.
- Etki haftalar içinde yere iner: ilk etkiler 8. günden sonra, asıl dönem 14–42. günler, 60. güne doğru söner.
- SSW tek başına İstanbul'a soğuk getirmez (10–29. günlerin ortalaması ~1° daha ılık; bu ortalama içindeki soğuk dalgaları gizler). Belirleyen, ardından yüksek basıncın yeri:
  İskandinavya'ya oturursa soğuk, Grönland'a oturursa ılık. Kar yüzdesine katılmaz.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from .. import config, net
from ..net import FetchError
from . import polar
from .commentary import _aralik, _tarih, pct

BLOK = {"gronland": (60, 75, -65, -25), "isk": (57, 72, 0, 35)}        # enlem, boylam: araclar/ssw_olcum.py ile ortak
PENCERE = ((1, 15), (16, 25), (26, 35))
ETKI = 60                      # olaydan sonra izlenen gün
ETKI_PEN = [(0, 7), (8, 13), (14, 42), (43, 60)]          # yere iniş: daha inmez, ilk etkiler, asıl dönem (2–6. hafta), sönüş; kaynaklar README'de
ILK = (0, 45)                  # "SSW'den sonra kar yağdı mı" diye bakılan süre
ESIK = .35                     # sınanmış ihtimal bunu geçerse "bekleniyor" denir (olağanın yaklaşık iki katı)
YER = {"Avrupa / Batı Rusya": "Avrupa ve Batı Rusya", "Sibirya": "Sibirya", "Pasifik / Alaska": "Pasifik ve Alaska", "Kanada / Kuzey Atlantik": "Kanada ve Kuzey Atlantik"}


@lru_cache
def tablo() -> dict:
    return json.loads((Path(__file__).resolve().parents[1] / "data" / "ssw.json").read_text())


def _sira(d: date) -> int:
    """1 Ekim'den gün sayısı (ölçümdeki normallerin sırası)."""
    return (d - date(d.year - (d.month < 10), 10, 1)).days


def normal(d: date, ad: str = "u10") -> float:
    x = tablo()["normal"][ad]
    return x[min(_sira(d), len(x) - 1)]


def _sayi(x: float, n: int = 1) -> str:
    return f"{x:+.{n}f}".replace(".", ",").replace("-", "−")


def _ms(x: float) -> str:
    return f"{x:.0f}".replace("-0", "0").replace("-", "−") + " m/s"


def olaylar(u: dict[date, float]) -> list[date]:
    """Charlton ve Polvani (2007): kasım–martta rüzgarın sıfırın altına ilk indiği gün; yeni olay için arada 20 gün batılı rüzgar gerekir."""
    out, ters = [], None
    for d in sorted(u):
        if u[d] < 0:
            if d.month in (11, 12, 1, 2, 3) and (ters is None or (d - ters).days > 20):
                out.append(d)
            ters = d
    return out


def oran(pay: float, a: int, b: int) -> dict:
    """Üye payı → eski tahminlerde o pay görüldüğünde gerçekleşme oranı ve %80 aralığı."""
    T = tablo()["tahmin"][f"{a}-{b}"]
    k = [x for x in T["kova"] if pay >= x[0]][-1]
    return {"pay": round(pay, 2), "p": k[2], "lo": k[3], "hi": k[4], "n": k[1], "baz": T["baz"]}


def ihtimaller(run: date, u: np.ndarray, gunler: tuple[int, ...]) -> list[dict]:
    g = np.array(gunler)
    out = []
    for a, b in PENCERE:
        s, e = run + timedelta(a), run + timedelta(b)
        pay = float((u[:, (g >= a) & (g <= b)] < 0).any(1).mean())
        out.append({"start": str(s), "end": str(e), "ad": _aralik(str(s), str(e))} | oran(pay, a, b))
    return out


def _tur(m: dict | None) -> dict:
    """Olayın biçimi: ölçümdeki tanımla (en/boy oranı ≥ 3 gün eşik üstünde → bölünme)."""
    if not m:
        return {}
    ar = np.nan_to_num(m["ar"])
    return {"tur": "bölünme" if (ar > polar.SPLIT_AR).sum() >= 3 else "kayma",
            "yer": YER[polar.lon_sector(float(m["clon"][min(12, len(ar) - 1)]))]}


def _inis(kutup: dict[date, float], a: date, b: date) -> float | None:
    """150 hPa kutup yüksekliğinin normalden sapması (sd); artı: girdaptaki zayıflık aşağı inmiş."""
    v = [(z - normal(d, "z150")) / tablo()["normal"]["z150sd"] for d, z in kutup.items() if a <= d <= b]
    return float(np.mean(v)) if len(v) >= 3 else None


def _olay(d: date, bugun: date, u: dict[date, float], kutup: dict[date, float]) -> dict:
    T = tablo()
    k = (bugun - d).days
    enaz = min(v for x, v in u.items() if d <= x <= min(bugun, d + timedelta(20)))
    ust = [x for x in sorted(u) if d < x <= bugun and all(u.get(x + timedelta(i), -99) >= normal(x + timedelta(i)) for i in range(7) if x + timedelta(i) <= bugun) and (bugun - x).days >= 6]
    r = {"d": str(d), "ad": _tarih(str(d)), "k": k, "enaz": round(enaz, 1), "toparlandi": str(ust[0]) if ust else None, "inis": None if k < 5 else _inis(kutup, d + timedelta(3), min(bugun, d + timedelta(12)))}
    r["indi"] = None if r["inis"] is None else r["inis"] >= .5
    if r["inis"] is not None:
        r["inis"] = round(r["inis"], 1)
    return r


def _bloklar(har: dict | None) -> list[dict]:
    """35 günlük tahminde yüksek basıncın İskandinavya'ya ya da Grönland'a oturduğu haftalar."""
    out = []
    for w in (har or {}).get("haftalar") or []:
        for x in w.get("isaret") or []:
            if x["k"] in ("blok", "gronland") and x.get("g"):
                out.append({"ad": w["ad"], "yer": "İskandinavya" if x["k"] == "blok" else "Grönland", "lead": w["lead"]})
    return out


def _benzer(d: date) -> list[dict]:
    """Yılın aynı dönemindeki (±25 gün) geçmiş SSW'ler: mart olayı ocak için, aralık olayı mart için örnek sayılmaz."""
    return [x for x in tablo()["olay"] if abs(_sira(date.fromisoformat(x["d"])) - _sira(d)) <= 25]


def takvim(d: date | None, bugun: date, kesin: bool = False) -> dict:
    """SSW'nin etkisi yere ne zaman iner, o dönemlerde İstanbul'da kar yağdı mı. d: olayın ya da beklenen dönüşün günü; None: gün sayısı yazılır.

    Dönemler kutuptaki yer basıncının tepkisinden gelir (araclar/ssw_olcum.py: takvim), İstanbul'un ortalama sıcaklığından değil."""
    T = tablo()["takvim"]
    ad = lambda a, b: _aralik(str(d + timedelta(a)), str(d + timedelta(b))) if d else f"{a}–{b}. gün"
    X = _benzer(d) if d else []
    if len(X) < 8:
        X = []
    say = lambda a, b: sum(any(a <= k <= b for k in x["karli"]) for x in X)
    S = [("Etki daha yere inmez", "Bu günlerin havasını SSW değil, onu doğuran düzen belirler. Kar yağarsa SSW'nin sonucu sayılmaz.", ""),
         ("İlk etkiler başlayabilir", "Kutupta basınç yükselmeye, soğuk hava güneye taşmaya başlar.", "↓"),
         ("Asıl etki dönemi", "Soğuk taşmaları en çok bu dönemde beklenir. Bize mi, Batı Avrupa'ya mı ineceğini yüksek basıncın yeri belirler.", "!"),
         ("Etki sürebilir, sonra söner", "Kutuptaki basınç sinyali geçmişte ortalama 60. güne kadar sürdü, sonra kayboldu.", "")]
    k = (bugun - d).days if d else None
    R = []
    for i, ((a, b), (bas, t, im)) in enumerate(zip(ETKI_PEN, S)):
        o = T["kar"][i][min(_sira(d), 211)] if d else None
        R.append({"ad": ad(a, b), "b": bas, "t": t, "d": im, "simdi": kesin and a <= k <= b, "gecti": kesin and k > b,
                  "kar": f"Bu dönemde İstanbul'a kar: benzer SSW'lerde {pct(say(a, b) / len(X))}, bütün kışlarda {pct(o)}." if X and o is not None else None})
    bas, son = (_tarih(str(d + timedelta(ETKI_PEN[1][0]))), ad(*ETKI_PEN[2])) if d else (None, None)
    ne = "Etkisi" if kesin else "Olursa etkisi"
    oz = (f"{ne} {bas} civarında başlayabilir, asıl dönemi {son}. Soğuğun bize gelip gelmeyeceğini yüksek basıncın yeri belirler." if d else
          "SSW olursa ilk etkileri yaklaşık bir hafta sonra başlar, asıl dönemi 2–6. haftalardır.")
    ilk = sorted(next(q for q in x["karli"] if q <= ILK[1]) for x in X if any(q <= ILK[1] for q in x["karli"]))
    kar = None
    if ilk and (o := T["kar"][-1][min(_sira(d), 211)]) is not None:
        fark = len(ilk) / len(X) - o
        kar = (f"Benzer tarihli {len(X)} SSW'nin {len(ilk)} tanesinden sonra {ILK[1]} gün içinde İstanbul'a kar yağdı; {'hepsinde' if ilk[-1] <= 28 else f'{sum(q <= 28 for q in ilk)} tanesinde'} ilk kar dört hafta içinde geldi. "
               + (f"Bu {pct(len(ilk) / len(X))}; bütün kışlarda da oran yakın, {pct(o)}. " if abs(fark) < .15 else f"Bu {pct(len(ilk) / len(X))}; bütün kışlarda oran {pct(o)}. ") + "Yani SSW karı garanti etmez; her üç SSW'den yaklaşık biri yerde belirgin etki yapmaz.")
    return {"d": str(d) if d else None, "kesin": kesin, "ozet": oz, "satir": R, "kar": kar,
            "istisna": f"İzlenecek işaret: yüksek basınç {ad(5, 45) + ' arasında' if d else '5–45. günlerde'} İskandinavya'ya oturursa soğuk ve kar ihtimali belirgin artar, Grönland'a oturursa bize çoğu kez ılık hava kalır."}


def beklenen_gun(run: date, u: np.ndarray, gunler: tuple[int, ...]) -> date | None:
    """Dönüş gören üyelerin ilk ters döndüğü günlerin ortancası."""
    g = [gunler[int(np.argmax(x < 0))] for x in u if (x < 0).any()]
    return run + timedelta(int(np.median(g))) if g else None


def istanbul() -> dict:
    """Geçmişteki 47 SSW'den sonra İstanbul: değişmeyen kanıt bölümü."""
    T = tablo()
    B, H = T["blok"], T["sonra"]["hepsi"]
    i, g = B["ssw_isk"], B["ssw_gronland"]
    t = H["ist"][T["pencere"].index([10, 29])][0]
    return {"t": f"SSW tek başına İstanbul'a kar demek değil. {T['kis']} kıştaki {H['n']} SSW'den sonraki 10–29. günlerde İstanbul ortalama {_sayi(t).lstrip('+')}° daha ılık geçti, karlı gün sayısı da belirgin artmadı. Bu bir ortalamadır: aynı günlerde soğuk dalgalar ve kar da oldu. "
                 "Belirleyen, SSW'den sonra yüksek basıncın nereye oturduğu:",
            "yol": [{"yer": "İskandinavya", "d": "+", "t": f"Doğu kenarından kuzeyli akış iner. İstanbul haftalarının {pct(i['soguk'])} kadarı belirgin soğuk geçti; aralık–şubatta {pct(i['kar'])} kadarında kar yağdı."},
                    {"yer": "Grönland", "d": "−", "t": f"Soğuk Batı Avrupa'ya iner, bize çoğu kez ılık hava kalır. Haftaların yalnız {pct(g['soguk'])} kadarı belirgin soğuktu; kar oranı {pct(g['kar'])}."}],
            "not": f"SSW'den sonraki günlerin {pct(g['gun'])} kadarında yüksek basınç yalnız Grönland'da, {pct(i['gun'])} kadarında yalnız İskandinavya'daydı. Kalan günlerde ikisi de belirgin değildi ya da birlikteydi."}


def build(bugun: date, ruzgar: list[tuple[date, float]], uye: tuple[date, np.ndarray] | None, gunler: tuple[int, ...] = (), kutup: dict[date, float] | None = None,
          ec: dict | None = None, bicim=None, har: dict | None = None, onceki: list[tuple[date, float]] = (), son_tam: date | None = None) -> dict:
    """son_tam: analizi tamamlanmış son UTC günü; ondan sonraki değer tahmindir ve "SSW oldu" dedirtmez (verilmezse bugün). ruzgar: 10 hPa 60K günlük rüzgarı (geçmiş ve varsa tahmin); uye: GEFS üyeleri; bicim(gün) → vorteks momentleri; ec: ECMWF vorteks topluluğu."""
    T = tablo()
    u = dict(ruzgar)
    sinir = min(bugun, son_tam or bugun)
    gecmis = {d: v for d, v in u.items() if d <= sinir}
    kutup = {d: z for d, z in (kutup or {}).items() if d <= sinir}
    son = max(gecmis)
    simdi, nrm = gecmis[son], normal(son)
    E = [d for d in olaylar(gecmis) if (bugun - d).days <= 170]
    aktif = E[-1] if E and (bugun - E[-1]).days <= ETKI else None
    o = _olay(E[-1], bugun, gecmis, kutup) if E else None
    # sınama, son 20 günde ters dönmemiş kış girdabıyla yapıldı: dışında üye payı orana çevrilmez
    yeni = any(v < 0 for d, v in gecmis.items() if (bugun - d).days <= 20)
    mevsim = bugun.month in (11, 12, 1, 2) or (bugun.month, bugun.day) <= (3, 10) and bugun.month == 3
    I = ihtimaller(uye[0], uye[1], gunler) if uye and not yeni and mevsim else []
    hepsi = oran(float((uye[1] < 0).any(1).mean()), 1, 35) if I else None
    en = max(I, key=lambda x: x["p"] / max(x["baz"], .05)) if I else None
    canli = bool(o and aktif and not o["toparlandi"])
    if canli and bicim:
        o |= _tur(bicim(E[-1]))
    bekle = bool(en and en["p"] >= ESIK)

    t = []
    if canli:
        asama = "oldu"
        b = f"SSW oldu: {o['ad']}. Üzerinden {o['k']} gün geçti" if o["k"] else "SSW bugün başladı"
    elif bekle:
        asama = "bekleniyor"
        b = f"{en['ad']} arasında SSW ihtimali {'yüksek' if en['p'] >= .7 else 'arttı'}: {pct(en['p'])}"
    elif en and hepsi["p"] > hepsi["baz"]:
        asama, b = "izle", f"35 gün içinde SSW ihtimali {pct(hepsi['p'])}, olağanı {pct(hepsi['baz'])}. Tarihi henüz belirsiz"
    elif en:
        asama, b = "sakin", "Önümüzdeki 35 günde SSW beklenmiyor"
    elif not mevsim:
        asama, b = "mevsim", "SSW mevsimi değil"
    elif yeni:
        asama, b = "oldu", f"Rüzgar {o['ad']} günü kısa süre ters döndü" if o else "Kutup vorteksi daha kurulmadı"
    else:
        asama, b = "eksik", "SSW tahmini bu raporda alınamadı"

    fark = simdi - nrm
    hal = "ters dönmüş" if simdi < 0 else "normalden belirgin zayıf" if fark < -12 else "normalden belirgin güçlü" if fark > 10 else "normale yakın"
    t.append(f"Kutup vorteksinin rüzgarı {_tarih(str(son))} günü {_ms(simdi)}, bu tarihin normali {_ms(nrm)}: {hal}.")
    if bekle or asama == "izle":
        x = en
        t.append(f"GEFS'in {len(uye[1])} senaryosunun {pct(x['pay'])} kadarı {x['ad']} arasında rüzgarı ters döndürüyor. Eski tahminlerde bu kadar senaryo böyle dediğinde {pct(x['p'])} gerçekten oldu; bu mesafede olağanı {pct(x['baz'])}.")
    if len(onceki) >= 2:
        s = [p for _, p in onceki]
        yon = "koşudan koşuya artıyor" if s[-1] - s[0] >= .15 and s[-1] >= s[-2] - .05 else "koşudan koşuya azalıyor" if s[0] - s[-1] >= .15 else ""
        if yon:
            t.append(f"35 gün içinde dönüş gören senaryolar {yon}: " + ", ".join(f"{_tarih(str(d))} {pct(p)}" for d, p in onceki) + ".")
    e15 = None
    if ec:
        P = {k: max(((r.get(k) or 0, d) for d, r in ec.items()), default=(0, None)) for k in ("p_ssw", "p_split", "p_displace")}
        e15 = {k: round(v[0], 2) for k, v in P.items()}
        ps = P["p_ssw"][0]
        t.append(f"Avrupa modeli ilk 15 günde {'dönüş görmüyor' if ps < .05 else f'en çok {pct(ps)} dönüş görüyor'}.")
        if bekle and max(P["p_split"][0], P["p_displace"][0]) >= .3:
            v, d = max(P["p_split"], P["p_displace"])
            t.append(f"Öncesinde vorteks {'ikiye bölünüyor' if v == P['p_split'][0] else 'kutuptan kayıyor'} ({_tarih(str(d))}, {pct(v)}).")
    if canli:
        t.append(f"Rüzgar en düşük {_ms(o['enaz'])} düzeyine indi." + (f" Vorteks {'ikiye bölündü' if o['tur'] == 'bölünme' else o['yer'] + ' üzerine kaydı'}." if o.get("tur") else ""))
    if o and not canli:
        t.append(f"Bu kış {o['ad']} günü {'kısa ' if o['enaz'] > -10 else ''}bir SSW oldu (en düşük {_ms(o['enaz'])})."
                 + (f" Vorteks {_tarih(o['toparlandi'])} gününden sonra normalin üstüne çıktı; o olaydan artık bir etki beklemiyorum." if o["toparlandi"] else ""))

    # basamaklar: oldu | simdi | bekle | yok
    dip = float(np.median(uye[1], axis=0).min()) if uye else None
    A = [{"ad": "Vorteks yavaşlar", "d": "oldu" if canli or fark < -12 else "bekle" if bekle else "yok",
          "t": f"{_tarih(str(son))} günü {_ms(simdi)}." + (f" Senaryoların ortancası 35 gün içinde {_ms(dip)} düzeyine iniyor." if dip is not None and dip < simdi - 8 else "")},
         {"ad": "Rüzgar ters döner (SSW)", "d": "oldu" if canli else "bekle" if bekle else "yok",
          "t": (f"{o['ad']} günü döndü, en düşük {_ms(o['enaz'])}." if canli else f"{en['ad']} arası {pct(en['p'])}." if bekle else f"35 gün içinde {pct(hepsi['p'])}, olağanı {pct(hepsi['baz'])}." if hepsi else "İşaret yok.")}]
    z = _inis(kutup, sinir - timedelta(4), sinir)
    if canli:
        s3 = ("bekle", "Anlamak için olaydan sonra en az 5 gün gerekir.") if o["indi"] is None else \
             ("oldu", f"İndi: 11–13 km'de kutup yüksekliği normalin belirgin üstünde. Etkisi haftalarca sürebilir.") if o["indi"] else \
             ("yok", "Zayıflık aşağı inmedi; hava düzenini değiştirmesi daha az olası.") if o["k"] >= 12 else ("simdi", "Henüz inmedi, izleniyor.")
    else:
        s3 = ("bekle" if bekle else "yok", "SSW'den sonraki 3–12. günlerde belli olur." + ("" if z is None else f" Son tamamlanan günlerde 11–13 km yükseklikte vorteks {'zayıf' if z >= .5 else 'güçlü' if z <= -.5 else 'normale yakın'}."))
    A.append({"ad": "Zayıflık aşağı iner", "d": s3[0], "t": s3[1]})
    BL = _bloklar(har)
    isk, gro = ([x["ad"] for x in BL if x["yer"] == y] for y in ("İskandinavya", "Grönland"))
    yaz = "; ".join(x for x in (f"İskandinavya: {', '.join(isk)}" if isk else "", f"Grönland: {', '.join(gro)}" if gro else "") if x)
    A.append({"ad": "Yüksek basınç yerini bulur", "d": "simdi" if canli and BL else "bekle" if canli or bekle else "yok",
              "t": (f"35 günlük tahminde belirgin olduğu haftalar: {yaz}." if yaz else "35 günlük tahminde İskandinavya'da da Grönland'da da belirgin değil.") + (" Bunlar SSW'den bağımsız." if BL and not canli else "")})
    if canli:
        ist = f"Dönemleri {_tarih(str(aktif))} gününden sayılıyor; takvim yukarıda."
    elif bekle:
        ist = "Tarihleri yukarıdaki takvimde. Soğuk mu ılık mı olacağını yüksek basıncın yeri belirler."
    else:
        ist = "SSW olmadan bu yoldan bir etki beklenmez. Kar başka yollardan da gelebilir."
    A.append({"ad": "İstanbul'a yansır", "d": "simdi" if canli and o["k"] >= ETKI_PEN[1][0] else "bekle" if canli or bekle else "yok", "t": ist})

    tk = takvim(aktif, bugun, True) if canli else takvim(beklenen_gun(*uye, gunler) if bekle else None, bugun)
    G = sorted(d for d in gecmis if d >= bugun - timedelta(75))
    seri = {"bas": str(G[0]), "gun": [(d - G[0]).days for d in G], "u": [round(gecmis[d], 1) for d in G]}
    if uye:
        x = [uye[0] + timedelta(int(k)) for k in gunler]
        q = np.percentile(uye[1], [10, 50, 90], axis=0).round(1)
        k = [i for i, d in enumerate(x) if d > son]
        seri |= {"tg": [(x[i] - G[0]).days for i in k], "q": [[float(v[i]) for i in k] for v in q]}
    n = seri["gun"][-1] if not uye else max(seri["gun"][-1], *seri["tg"])
    seri["n"] = [round(normal(G[0] + timedelta(i)), 1) for i in range(n + 1)]
    return {"asama": asama, "b": b, "t": t, "adim": A, "ihtimal": I, "olay": o if canli else None, "takvim": tk, "bugun": str(bugun), "seri": seri, "ist": istanbul(), "ec": e15,
            "kosu": str(uye[0]) if uye else None, "gecmis": [{"d": x["d"], "tur": x["tur"], "t": x["t"][1], "kar": x["kar"], "ilk": next((q for q in x["karli"] if q <= 60), None)} for x in T["olay"]][-12:]}


def topla(bugun: date, ruzgar: list[tuple[date, float]], ec: dict | None, har: dict | None, errors: list[str], son_tam: date | None = None) -> dict:
    """Rüzgar dışında biri eksik kalırsa yorum onsuz kurulur. son_tam verilmezse tamamlanmış son UTC günü."""
    from ..sources import stratosphere as st
    son_tam = min(bugun, son_tam or config.son_tam_gun())
    if not any(d <= son_tam for d, _ in ruzgar):
        raise FetchError("SSW: kutup rüzgarı alınamadı")
    is_ = {"u0": lambda: st.uyeler(), "u3": lambda: st.uyeler(3), "u7": lambda: st.uyeler(7), "kutup": lambda: st.kutup(75)[150]}
    ad = {"u0": "SSW senaryoları", "kutup": "SSW alt stratosfer"}
    R = {k: net.guvenli(ad[k], errors, f) if k in ad else _dene(f) for k, f in is_.items()}      # sırayla: her biri kendi içinde koşut, birlikte başlayınca yavaşlıyor
    once = [(r[0], float((r[1] < 0).any(1).mean())) for r in (R["u7"], R["u3"], R["u0"]) if r]
    return build(bugun, ruzgar, R["u0"], st.GUNLER, R["kutup"], ec, lambda d: _dene(lambda: st.bicim(d)), har, once if R["u0"] else [], son_tam)


def _dene(f):
    try:
        return f()
    except Exception:  # noqa: BLE001  süs bilgisi: yokluğu hata sayılmaz
        return None
