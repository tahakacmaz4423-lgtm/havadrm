"""Tahmin karnesi için gerçekleşen kar ve kar bildirimi kararı.

Gerçekleşen kar, tahminin normaliyle aynı kaynaktan (ERA5; açık arşiv, olmazsa Open-Meteo API) ve aynı tanımla alınır:
İstanbul'un 4 noktasından herhangi birinde günlük kar (cm). Arşiv birkaç gün geriden gelir. Karşılaştırma uygulamada,
saklanan günlük raporlarla (history/…) yapılır.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from .. import dogrula, kaynak
from ..config import POINTS, TZ, now_local, simdi
from ..net import FetchError, fetch_json
from ..sources import metar, om
from .climatology import ARCHIVE_URL
from . import uyari
from .commentary import _aralik, _tarih, pct

DAYS = 120


def observed(today: date) -> dict:
    ad = "Gerçekleşen kar (ERA5)"
    try:
        r, yer = _archive(today), "Open-Meteo açık arşivi"
    except FetchError:
        try:
            r, yer = _api(today), "Open-Meteo API"
        except FetchError as e:
            kaynak.eksik(ad, "Open-Meteo", e)
            raise
    G = sorted(r["days"])
    yeni = bool(G) and (today - date.fromisoformat(G[-1])).days <= 10          # ERA5 yaklaşık bir hafta geriden gelir
    kaynak.yaz(ad, "güncel" if yeni else "eski", yer=yer, indirme=simdi(), gecerli=(G[0], G[-1]) if G else (None, None), not_="Yeniden analiz; birkaç gün geriden gelir.")
    return r


def _archive(today: date) -> dict:
    """ERA5 saatlik karı açık arşivden: günlük toplam yerel güne göre, 1 mm su = 0,7 cm kar (Open-Meteo ile aynı)."""
    tz = ZoneInfo(TZ)
    a = datetime.combine(today - timedelta(days=DAYS), datetime.min.time(), tz)
    key = ("copernicus_era5", "snowfall_water_equivalent")
    t, v = om.series([key], POINTS, a, datetime.combine(today, datetime.min.time(), tz))[key]
    per: dict[str, list] = {}
    for i, h in enumerate(t):                    # h anındaki değer önceki saatin toplamıdır
        per.setdefault(datetime.fromtimestamp((h - 1) * 3600, tz).date().isoformat(), []).append(v[:, i])
    days = {d: round(float(np.sum(x, axis=0).max() * 0.7), 1) for d, x in per.items()
            if len(x) == 24 and np.isfinite(x).all()}
    return {"generated": now_local().isoformat(timespec="minutes"), "days": days}


def _api(today: date) -> dict:
    data = fetch_json(ARCHIVE_URL, params={
        "latitude": ",".join(str(p.lat) for p in POINTS), "longitude": ",".join(str(p.lon) for p in POINTS),
        "start_date": (today - timedelta(days=DAYS)).isoformat(), "end_date": (today - timedelta(days=1)).isoformat(),
        "daily": "snowfall_sum", "models": "era5", "timezone": TZ}, ttl=6 * 3600)
    data = dogrula.noktalar(data, [(p.lat, p.lon) for p in POINTS], blok="daily", ad="ERA5", degisken=["snowfall_sum"], tz=TZ)
    days = {}
    for i, t in enumerate(data[0]["daily"]["time"]):
        v = [loc["daily"]["snowfall_sum"][i] for loc in data]
        if all(x is not None for x in v):          # eksik nokta varken "kar yok" denmez
            days[t] = round(max(v), 1)
    return {"generated": now_local().isoformat(timespec="minutes"), "days": days}


def havalimani(today: date, gecmis: list[dict]) -> dict:
    """Üç havalimanının METAR gözlemi: gün gün kar saati ve saatlik modelimizin karnesi (history'deki `saat` kayıtlarıyla)."""
    ad, yer = "Havalimanı gözlemleri (METAR)", "Iowa State arşivi"
    try:
        obs = metar.son(DAYS)
    except FetchError as e:
        kaynak.eksik(ad, yer, e)
        raise
    son = {k: max(v) + 1 for k, v in obs.items() if v}
    T = [h * 3600 for v in obs.values() for h in v]
    yas = simdi().timestamp() / 3600 - (min(son.values()) if len(son) == len(obs) else 0)
    kaynak.yaz(ad, "yedek" if metar.YEDEK else "güncel" if yas <= 6 else "eski", yer="NOAA AWC (yedek)" if metar.YEDEK else yer, indirme=simdi(),
               gecerli=(min(T), max(T) + 3600) if T else (None, None), not_=f"{len(son)}/{len(obs)} havalimanında gözlem var.")
    G = {k: metar.gunluk(v, ZoneInfo(TZ)) for k, v in obs.items()}
    gun = {d: {k: g[d][1:] for k, g in G.items() if d in g and g[d][0] >= 18} for d in sorted({d for g in G.values() for d in g}) if d < today.isoformat()}
    for h in sorted(gecmis, key=lambda h: h.get("generated", "")) if metar.YEDEK else ():        # yedek kaynak kısadır: eski günler saklanan gözlemden
        for d, x in (h.get("hava") or {}).items():
            gun[d] = x | gun.get(d, {})
    return {"hava": {d: gun[d] for d in sorted(gun) if gun[d]}, "saatlik": saat_karne(obs, gecmis)}


def saat_karne(obs: dict[str, dict[int, tuple[str, int]]], gecmis: list[dict]) -> dict:
    """{vade: {n, yagis: [söylenen, tutan, olan, yakalanan], kar: [...], brier: [yağış, kar]}}; vade 1 = ilk 24 saat.

    Vade, üretim anından (`an`; eski kayıtlarda ilk satırın saati) geçen süredir; listede eksik saat olması kaydırmaz."""
    out = {str(v): {"n": 0, "yagis": [0, 0, 0, 0], "kar": [0, 0, 0, 0], "brier": [0.0, 0.0]} for v in (1, 2, 3)}
    sa = lambda t: int(datetime.fromisoformat(t).timestamp() // 3600)
    for h in gecmis:
        for k, R in (h.get("saat") or {}).items():
            bas = sa(h["an"]) if h.get("an") else min((sa(r[0] + ":00+00:00") for r in R), default=0)
            for t, p, pk, sf in R:
                s = sa(t + ":00+00:00")
                o, v = obs.get(k, {}).get(s), (s - bas) // 24
                if o is None or not 0 <= v <= 2:
                    continue
                r = out[str(v + 1)]
                r["n"] += 1
                for j, (q, ol) in enumerate(((p, o[0] != "yok"), (pk, o[0] == "kar"))):
                    r["brier"][j] += ((q or 0.0) - ol) ** 2
                for ad, de, ol in (("yagis", bool(sf), o[0] != "yok"), ("kar", sf[:1] in ("k", "s") and bool(sf), o[0] in ("kar", "sulu kar"))):
                    r[ad] = [a + int(b) for a, b in zip(r[ad], (de, de and ol, ol, de and ol))]
    for r in out.values():
        r["brier"] = [round(x / r["n"], 3) if r["n"] else None for x in r["brier"]]
    return out


def read_history(path: str) -> list[dict]:
    """db_list as_file çıktısı (satır başına bir belge) → history belgeleri."""
    out = []
    for line in Path(path).read_text().splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        d = rec.get("data") if isinstance(rec, dict) else None
        if isinstance(d, dict) and "generated" in d and isinstance(d.get("p"), dict):
            out.append(d)
    return out


def read_sessiz(path: str) -> list[dict]:
    """Uygulamanın history/sessiz belgesine yazdığı susturulmuş dönemler: [{s, e, id}]; id: sistem takibindeki kimlik. Bozuk kayıt yok sayılır."""
    out = []
    for line in Path(path).read_text().splitlines():
        try:
            rec = json.loads(line)
            if rec.get("id") == "sessiz":
                out = [{"s": date.fromisoformat(x["s"]).isoformat(), "e": date.fromisoformat(x["e"]).isoformat(), "id": x.get("id")} for x in rec["data"]["L"]]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return out




def _peak(h: dict) -> dict | None:
    a = h.get("aday") or {}
    return a if a.get("p") is not None and a.get("peak") else None


def _modeller(h: dict, gun: str) -> set[str]:
    """O gün için kar payı veren modeller"""
    return {m for m, p in (h.get("mod") or {}).items() if p.get(gun) is not None}


def alert(new: dict, history: list[dict]) -> str | None:
    """Yeni rapor önceki rapora göre haber vermeye değer mi? Değerse bildirim metni (≤ 200 karakter).

    Uzak hafta yüzdesinin yükselmesi haber değildir: tek modelden (EC46) gelir. Uzak dönemin haberi yalnız `uyari` kararından çıkar.
    4 gün ve sonrası için kar artışı en az iki güncel model ailesinde görünmeli; 3 güne kadar kural değişmedi.
    Bir model alınamadığı için düşen olasılık "zayıfladı" diye haber verilmez."""
    a = _peak(new)
    if not a:
        return None
    old = max((h for h in history if h["generated"] < new["generated"]), key=lambda h: h["generated"], default=None)
    if a.get("hafta"):
        return None
    r, p, today = _aralik(a["start"], a["end"]), a["p"], date.fromisoformat(new["date"])
    lead = (date.fromisoformat(a["peak"]) - today).days
    o = _peak(old) if old else None
    o = None if o and o.get("hafta") else o              # haftalık aday günlük adayla kıyaslanmaz
    was = old["p"].get(a["peak"]) if old else None      # aynı günün önceki raporda aldığı değer
    iki = lambda h, gun: len(uyari.kar_destegi(h, gun)[0]) >= 2
    onceden = lambda gun: "kosu_an" not in old or iki(old, gun)      # dün tek modelle görünüp haber verilmeyen artış, ikinci model katılınca yeni sayılır
    if was is not None and not onceden(a["peak"]):
        was = None
    if o and onceden(o["peak"]) and o["p"] >= 0.30 and new["p"].get(o["peak"]) is not None and new["p"][o["peak"]] < 0.15 and _modeller(new, o["peak"]) >= _modeller(old, o["peak"]):
        dustu = f"{_aralik(o['start'], o['end'])} kar potansiyeli zayıfladı: {pct(o['p'])} → {pct(new['p'][o['peak']])}."
    else:
        dustu = None
    if lead > 3 and not iki(new, a["peak"]):
        return dustu
    if p >= 0.30 and (was is None or was < 0.30):
        return f"Kar potansiyeli güçlendi: {r}, olasılık {pct(p)} (normali {pct(a['base'])})."
    if lead <= 3 and p >= 0.40 and (was is None or p - was >= 0.10):
        return f"Kar yaklaşıyor: {r}, olasılık {pct(p)}."
    if was is not None and p >= 0.20 and p - was >= 0.10:
        return f"Kar olasılığı arttı: {r}, {pct(was)} → {pct(p)}."
    if dustu:
        return dustu
    if o and min(p, o["p"]) >= 0.20 and abs((date.fromisoformat(a["peak"]) - date.fromisoformat(o["peak"])).days) >= 3:
        return f"Potansiyel tarih değişti: {_aralik(o['start'], o['end'])} yerine {r}, olasılık {pct(p)}."
    return None


def _donem_ad(d: dict) -> str:
    """{kışın yılı: [son gözlem günü, saat]} → "3 kış ve bu kışın 23 Aralık'a kadarki bölümü" """
    tam = [y for y, (son, _) in d.items() if son >= f"{y}-03-25"]
    yarim = next((son for y, (son, _) in d.items() if y not in tam), None)
    t = f"Son {len(tam)} kış" if tam else "Geçmiş kışlar"
    return t + (f" ve başlamış olan kışın {_tarih(yarim)} gününe kadarki bölümü" if yarim else "")


def sinama() -> str:
    """Saatlik modelin eğitimde görmediği kışlardaki sınav sonucu, tek paragraf."""
    from . import kendi
    s, d = kendi.katsayi()["sinama"]["saat"], kendi.katsayi()["sinama"].get("donem") or {}
    y, k = s["yagis"], s["kar"]
    v = kendi.katsayi()["sinama"].get("vade")
    vade = ("Aynı sınavı 1 ve 2 gün önceden verilmiş tahminlerle de yaptım: yağış dediği her 100 saatin "
            f"{100 * v[0]['yagis'][1] / v[0]['yagis'][0]:.0f} ve {100 * v[1]['yagis'][1] / v[1]['yagis'][0]:.0f} tanesi yağışlı, kar dediği her 100 saatin "
            f"{100 * v[0]['kar'][1] / v[0]['kar'][0]:.0f} ve {100 * v[1]['kar'][1] / v[1]['kar'][0]:.0f} tanesi karlı ya da sulu karlı çıktı. ") if v else ""
    return (f"{_donem_ad(d)} ile sınadım; her kış, model ve eşikleri o kışı hiç görmeden kuruldu. En yeni tahminlerle, yağış dediği her 100 saatin {100 * y[1] / y[0]:.0f} tanesi yağışlı çıktı. "
            f"Kar dediği {k[0]} saatin {k[1]} tanesinde kar ya da sulu kar yağdı, kar yağan {k[2]} saatin {k[3]} tanesini yakaladı. " + vade +
            "Saatin şiddetini (hafif, orta, yoğun) tutturmak daha zor; şiddet ikonunu 3 saat ileri geri düşün.")
