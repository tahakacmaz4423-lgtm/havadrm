"""Florya'nın anlık ölçümü: MGM'nin herkese açık "Son Gözlemler" sayfasındaki Florya satırı (`florya.js` sayfayı tarayıcıyla açar).

Sayfa okunamazsa ya da ölçüm eskiyse 3 km doğudaki Atatürk Havalimanı'nın METAR'ı, kaynağı açıkça yazılarak kullanılır.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from ..config import TZ, simdi
from ..net import FetchError
from . import metar

AY = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık")
ESKI_DK = 75                     # MGM ölçümü bundan eskiyse yedeğe bakılır
METAR_SON = "https://mesonet.agron.iastate.edu/api/1/currents.json"


def _say(s: str) -> float | None:
    m = re.fullmatch(r"-?\d+(?:[.,]\d+)?", (s or "").strip().replace("−", "-"))
    return float(m[0].replace(",", ".")) if m else None


def simge(ad: str) -> str | None:
    """MGM'nin hadise adı → ikon kodu (kendi.sinif ile aynı); yağış yoksa ""."""
    a = ad.replace("I", "ı").replace("İ", "i").lower()
    guc = "kuvvetli" in a or "yoğun" in a
    if "karla karışık" in a:
        return "s"
    if re.search(r"\bkar\b", a):
        return "k3" if guc else "k1" if "hafif" in a else "k2"
    if "yağmur" in a or "sağanak" in a:
        return "y3" if guc or "gökgürültülü" in a or "gök gürültülü" in a else "y1" if "hafif" in a else "y2"
    return "" if a else None


def hissedilen(t: float, kmh: float | None) -> float | None:
    """Rüzgarla hissedilen sıcaklık (JAG/TI); yalnız 10° altında ve 5 km/sa üstünde tanımlı, ötesinde ölçülen değer. Rüzgar ölçülmediyse 10° altında None."""
    if kmh is None and t <= 10:
        return None
    if t > 10 or kmh < 5:
        return t
    v = kmh ** 0.16
    return round(13.12 + 0.6215 * t - 11.37 * v + 0.3965 * t * v, 1)


def coz(r: dict, simdi: datetime) -> dict:
    """florya.js çıktısı → belge"""
    h = r["hucre"]
    m = re.search(r"(\d{1,2}) (\S+) - (\d{1,2})[.:](\d\d)", h[0])
    if "FLORYA" not in h[0].upper() or not m or m[2].replace("I", "ı").lower() not in AY:
        raise FetchError("MGM Florya: satır tanınmadı")
    y = simdi.astimezone(ZoneInfo(TZ))
    t = datetime(y.year, AY.index(m[2].replace("I", "ı").lower()) + 1, int(m[1]), int(m[3]), int(m[4]), tzinfo=ZoneInfo(TZ))
    if t > y + timedelta(days=2):                              # yılbaşı gecesi: ölçüm geçen yıldan
        t = t.replace(year=y.year - 1)
    sic, yag, ruz, nem, bas = _say(h[2]), _say(h[3]), _say(h[5]), _say(h[6]), _say(h[8])
    if sic is None or not -25 < sic < 48:
        raise FetchError("MGM Florya: sıcaklık boş")
    return {"kaynak": "MGM Florya", "t": t.astimezone(timezone.utc).isoformat(timespec="minutes"), "sicaklik": sic, "yagis": yag, "ruzgar": ruz,
            "yon": r.get("yon"), "nem": nem, "basinc": bas, "hadise": r.get("ad") or None, "sf": simge(r.get("ad") or ""),
            "hissedilen": hissedilen(sic, ruz)}


def mgm(simdi: datetime) -> dict:
    env = dict(os.environ)
    if not env.get("HAVADRM_CHROME") and Path("/opt/pw-browsers/chromium").exists() and Path("/opt/pw-browsers/chromium").is_file():
        env["HAVADRM_CHROME"] = "/opt/pw-browsers/chromium"
    try:
        p = subprocess.run(["node", str(Path(__file__).with_suffix(".js"))], capture_output=True, text=True, timeout=75, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise FetchError(f"MGM Florya: {type(e).__name__}") from e
    if p.returncode:
        raise FetchError(f"MGM Florya: {p.stderr.strip()[-120:]}")
    try:
        return coz(json.loads(p.stdout), simdi)
    except (ValueError, KeyError, IndexError) as e:
        raise FetchError(f"MGM Florya: sayfa düzeni değişmiş ({type(e).__name__})") from e


def havalimani() -> dict:
    """Yedek: Atatürk Havalimanı'nın son METAR'ı (yarım saatte bir)"""
    try:
        r = httpx.get(METAR_SON, params={"station": "LTBA", "network": "TR__ASOS"}, timeout=20)
        r.raise_for_status()
        d = r.json()["data"][0]
        sic, kmh = (d["tmpf"] - 32) / 1.8, None if d.get("sknt") is None else d["sknt"] * 1.852
        t = datetime.fromisoformat(d["utc_valid"].replace("Z", "+00:00"))
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
        raise FetchError(f"Atatürk Havalimanı: {type(e).__name__}") from e
    tur, sid = metar.hava("METAR " + re.sub(r"^(METAR|SPECI)\s*", "", d["raw"]))[:2]
    sf = {"kar": f"k{max(1, sid)}", "sulu kar": "s", "yağmur": f"y{max(1, sid)}"}.get(tur, "")
    return {"kaynak": "Atatürk Havalimanı", "t": t.isoformat(timespec="minutes"), "sicaklik": round(sic, 1), "yagis": None, "ruzgar": None if kmh is None else round(kmh),
            "yon": d.get("drct"), "nem": round(d["relh"]) if d.get("relh") is not None else None, "basinc": round(d["alti"] * 33.8639, 1) if d.get("alti") else None,
            "hadise": tur.capitalize() if tur != "yok" else None, "sf": sf, "hissedilen": hissedilen(round(sic, 1), kmh)}


def son(hatalar: list[str]) -> dict | None:
    su_an, x = simdi(), None
    try:
        x = mgm(su_an)
    except FetchError as e:
        hatalar.append(str(e))
    if x and su_an - datetime.fromisoformat(x["t"]) <= timedelta(minutes=ESKI_DK):
        return x
    try:
        y = havalimani()
        return y if not x or y["t"] > x["t"] else x
    except FetchError as e:
        hatalar.append(str(e))
        return x
