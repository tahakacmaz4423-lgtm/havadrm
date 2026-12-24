"""Havalimanı ve istasyon gözlemleri: METAR hava kodlarından yağışın türü ve şiddeti."""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta, timezone

import httpx

from ..config import Point, simdi
from ..net import FetchError

# ISD kimliği → istasyon
ISTASYON = {"170600": Point("LTBA", "Atatürk Havalimanı", 40.977, 28.821), "170630": Point("LTFJ", "Sabiha Gökçen", 40.899, 29.309),
            "170610": Point("sariyer", "Sarıyer", 41.133, 29.067), "170640": Point("kartal", "Kartal", 40.900, 29.150),
            "LTFM": Point("LTFM", "İstanbul Havalimanı", 41.262, 28.742)}

HAVALIMANI = {"LTBA": Point("LTBA", "Atatürk", 40.977, 28.821), "LTFJ": Point("LTFJ", "Sabiha Gökçen", 40.899, 29.309),
              "LTFM": Point("LTFM", "İstanbul Havalimanı", 41.262, 28.742)}
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"      # Iowa Eyalet Üniversitesi METAR arşivi: birkaç dakika geriden gelir

_WX = re.compile(r"^(-|\+)?(TS|SH|FZ|BL|DR|MI|BC|PR)?((?:RA|SN|DZ|SG|GS|GR|PL|UP|IC)+)?$")
_KAR, _YAGMUR = ("SN", "SG"), ("RA", "DZ")


def hava(metar: str) -> tuple[str, int, bool, bool]:
    """METAR metni → (tür, şiddet 0–3, sağanak, gök gürültüsü). Tür: yok, yağmur, sulu kar, kar, dolu."""
    s = re.split(r"\b(?:RMK|NOSIG|TEMPO|BECMG)\b", metar)[0]
    tur, sid, sh, ts = set(), 0, False, False
    for w in s.split()[2:]:
        if w.startswith("RE"):                                    # geçmiş hava
            continue
        m = _WX.match(w)
        if not m or not (m[2] or m[3]):
            continue
        ts |= m[2] == "TS"
        if m[2] in ("BL", "DR", "MI", "BC", "PR") or not m[3]:
            continue
        p = [m[3][i:i + 2] for i in range(0, len(m[3]), 2)]
        tur |= {"kar" if x in _KAR else "yağmur" if x in _YAGMUR else "dolu" if x in ("GR", "GS", "PL") else "?" for x in p}
        sh |= m[2] in ("SH", "TS")
        sid = max(sid, {"-": 1, None: 2, "+": 3}[m[1]])
    tur.discard("?")
    if not tur:
        return "yok", 0, sh, ts
    k = "sulu kar" if {"kar", "yağmur"} <= tur else "kar" if "kar" in tur else "yağmur" if "yağmur" in tur else "dolu"
    return k, sid, sh, ts


def kod(w: int) -> tuple[str, int, bool, bool]:
    """SYNOP şimdiki hava kodu (ww) → hava() ile aynı biçim."""
    if 50 <= w <= 67:
        if w in (56, 57, 66, 67):
            return "yağmur", 1 if w in (56, 66) else 2, False, False
        return "yağmur", 1 if w in (50, 51, 58, 60, 61) else 2 if w in (52, 53, 59, 62, 63) else 3, False, False
    if w in (68, 69, 83, 84):
        return "sulu kar", 1 if w in (68, 83) else 2, w > 80, False
    if 70 <= w <= 78:
        return "kar", 1 if w in (70, 71, 76, 77, 78) else 2 if w in (72, 73) else 3, False, False
    if w in (80, 81, 82):
        return "yağmur", w - 79, True, False
    if w in (85, 86):
        return "kar", w - 84, True, False
    if w in (79, 87, 88, 89, 90):
        return "dolu", 2, True, False
    if 91 <= w <= 99:
        return ("yağmur" if w in (91, 92, 95, 97) else "dolu"), 1 if w == 91 else 3 if w in (92, 97, 99) else 2, True, True
    return "yok", 0, False, False


def isd(rows: list[dict]) -> list[tuple]:
    """NOAA Global Hourly satırları → (UTC epoch dakikası, tür, şiddet, sağanak, gök gürültüsü, °C, çiy, görüş m, kar kalınlığı cm)"""
    def say(x, k=0, yok="9999", b=10.0):
        p = (x or "").split(",")
        return None if len(p) <= k or p[k].strip("+-").startswith(yok) or not p[k] else float(p[k]) / b
    out = []
    for r in rows:
        t = int(datetime.fromisoformat(r["DATE"]).replace(tzinfo=timezone.utc).timestamp() // 60)
        i = r["REM"].find("METAR") if "METAR" in r["REM"] else r["REM"].find("SPECI")
        if r["REPORT_TYPE"].strip() in ("FM-15", "FM-16") and i >= 0:
            m = re.sub(r"^(METAR|SPECI)( COR)?", "METAR", r["REM"][i:])
            h = hava(m)
        elif r["REPORT_TYPE"].strip() == "FM-12":
            w = (r.get("MW1") or "").split(",")[0]
            h = kod(int(w)) if w.isdigit() else ("yok", 0, False, False)
        else:
            continue
        out.append((t, *h[:2], int(h[2]), int(h[3]), say(r["TMP"]), say(r["DEW"]), say(r["VIS"], 0, "999999", 1.0),
                    say(r.get("AJ1"), 0, "9999", 1.0)))
    return out


def iem(kod_: str, a: date, b: date) -> list[tuple]:
    """Bir havalimanının [a, b) METAR'ları → (UTC epoch dakikası, tür, şiddet, sağanak, gök gürültüsü, °C, çiy, görüş m)"""
    try:
        r = httpx.get(IEM, timeout=90, params={"station": kod_, "data": "metar", "year1": a.year, "month1": a.month, "day1": a.day,
                                               "year2": b.year, "month2": b.month, "day2": b.day, "tz": "Etc/UTC", "format": "onlycomma",
                                               "latlon": "no", "elev": "no", "missing": "M", "trace": "T", "direct": "no", "report_type": ["3", "4"]})
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise FetchError(f"METAR arşivi: {type(e).__name__}") from e
    return coz(r.text)


AWC = "https://aviationweather.gov/api/data/metar"                       # ABD havacılık servisi: aynı raporlar; istek başına 400 rapor, yaklaşık 8 gün


def awc(kod_: str, saat: int = 360) -> list[tuple]:
    """Yedek kaynak: iem() ile aynı biçim. Yalnız IEM alınamazsa kullanılır, böylece aynı rapor iki kez sayılmaz."""
    try:
        r = httpx.get(AWC, timeout=60, params={"ids": kod_, "format": "json", "hours": saat})
        r.raise_for_status()
        L = r.json() if r.content else []
    except (httpx.HTTPError, ValueError) as e:
        raise FetchError(f"METAR yedeği: {type(e).__name__}") from e
    return coz("istasyon,an,metar\n" + "\n".join(f"{kod_},{datetime.fromtimestamp(x['obsTime'], timezone.utc):%Y-%m-%d %H:%M},{x['rawOb']}"
                                                 for x in sorted(L, key=lambda x: x["obsTime"]) if x.get("obsTime") and x.get("rawOb")))


def coz(metin: str) -> list[tuple]:
    out = []
    for s in metin.splitlines()[1:]:
        p = s.split(",", 2)
        if len(p) < 3 or len(p[2]) < 12:
            continue
        t = int(datetime.fromisoformat(p[1]).replace(tzinfo=timezone.utc).timestamp() // 60)
        m = re.sub(r"^(METAR|SPECI)?\s*(COR)?\s*", "", p[2].strip())
        x = re.search(r" (M?\d\d)/(M?\d\d)? ", m)
        say = lambda v: None if not v else float(v.replace("M", "-"))
        g = re.search(r" (\d{4})(?:NDV)? ", m.split(" RMK")[0])
        out.append((t, *hava("METAR " + m)[:2], *(int(q) for q in hava("METAR " + m)[2:]), say(x[1]) if x else None, say(x[2]) if x else None,
                    10000.0 if " CAVOK" in m or (g and g[1] == "9999") else float(g[1]) if g else None))
    return out


SIRA = {"yok": 0, "yağmur": 1, "dolu": 1, "sulu kar": 2, "kar": 3}


def ozetle(R: list[tuple[str, int]]) -> tuple[str, int]:
    """Bir saatteki bütün (tür, şiddet) bildirimleri → tek (tür, şiddet). Sıradan bağımsızdır: saatte hem kar hem yağmur varsa sulu kardır;
    şiddet, varılan türü bildiren gözlemlerin en kuvvetlisidir (kuvvetli yağmurdan sonraki hafif kar "kuvvetli kar" olmaz)."""
    T = {t for t, _ in R}
    k = "sulu kar" if {"kar", "yağmur"} <= T else max(sorted(T), key=SIRA.get)
    ayni = ("kar", "sulu kar") if k in ("kar", "sulu kar") else (k,)
    return k, max(s for t, s in R if t in ayni)


def saatlik(satirlar: list[tuple]) -> dict[int, tuple[str, int]]:
    """{UTC epoch saati h: (h, h+1] içindeki (tür, şiddet)}"""
    G: dict[int, list] = {}
    for r in satirlar:
        G.setdefault((r[0] - 1) // 60, []).append((r[1], r[2]))
    return {h: ozetle(R) for h, R in G.items()}


def gunluk(saat: dict[int, tuple[str, int]], tz) -> dict[str, list]:
    """{yerel gün: [gözlem saati, kar saati, karın en yüksek şiddeti]}"""
    out: dict[str, list] = {}
    for h, (t, s) in saat.items():
        g = out.setdefault(datetime.fromtimestamp(h * 3600, tz).date().isoformat(), [0, 0, 0])
        g[0] += 1
        if t in ("kar", "sulu kar"):
            g[1] += 1
            g[2] = max(g[2], s)
    return out


YEDEK: set[str] = set()                                                    # son çağrıda yedekten okunan havalimanları
BEKLE = (5, 15, 0)                                                         # ana kaynağın denemeleri arası, saniye


def son(gun: int = 120) -> dict[str, dict[int, tuple[str, int]]]:
    b = simdi().date() + timedelta(1)
    YEDEK.clear()

    def al(k):
        for bekle in BEKLE:                                                # anlık kesinti yüzünden 8 günlük yedeğe düşülmesin
            try:
                return iem(k, b - timedelta(gun), b)
            except FetchError:
                time.sleep(bekle)
        r = awc(k)
        YEDEK.add(k)
        return r
    return {k: saatlik(al(k)) for k in HAVALIMANI}
