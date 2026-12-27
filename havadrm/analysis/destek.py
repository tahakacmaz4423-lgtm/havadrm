"""Hareket puanının bağımsız denetimi: aynı sekiz işaret, ECMWF ve Kanada topluluklarının ortalamasından.

GEFS'te gördüğümüz düzeni başka bir model de görüyor mu? Aynı 22 nokta, aynı alanlar (500 hPa yükseklik, 850 hPa sıcaklık), günde bir an (00 UTC).
ECMWF: açık veri deposundaki 50 üyelik topluluğun ortalaması, 00 UTC koşusu, 15. güne kadar. Kanada: Open-Meteo ensemble API'si, 16. güne kadar.
Yedi günlük pencerenin tamamı gerektiğinden ikisi de yalnız ortası 8–12 gün ilerideki dönemleri karşılaştırabilir; ötesinde yalnız EC46 vardır.
GEFS'in eski tahminlerinden ölçülen kayma bu modellerden çıkarılmaz (onların kayması ölçülmedi); puan eşikleri aynıdır.
Alınamayan kaynak "eksik"tir: karşı oy sayılmaz, rapor da düşmez.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import numpy as np

from .. import dogrula, kaynak, net
from ..config import GEM, simdi
from ..net import FetchError, fetch_json
from ..sources import arsiv, om
from ..sources.ensemble import ENS_URL, YER, parse_members
from . import hareket

F = ("z500", "t850")
ECMWF_AD, GEM_AD = "ECMWF topluluğu, erken sistem desteği", "Kanada topluluğu, erken sistem desteği"
GUN = {"ifs_ens": tuple(range(5, 16)), "gem": tuple(range(5, 16))}


def isaretler(A: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """{alan: [üye, gün, nokta]} → {işaret: [üye, gün]}"""
    P = hareket.noktalar()
    return {k: sum(w * np.mean([A["z500" if s["alan"] == "z" else "t850"][:, :, P.index((float(a), float(b)))] for a, b in p], axis=0) for w, p in s["terim"])
            for k, s in hareket.tablo()["isaret"].items()}


def pencereler(A: dict[str, np.ndarray], run: date, gunler: list[date]) -> list[dict]:
    from .sistem_takip import pencereler as pen
    return pen(isaretler(A), run, gunler, kayma=False)


# --- ECMWF ------------------------------------------------------------------------------------------

def ecmwf_dizin(d: date) -> list:
    """Koşunun `em` (topluluk ortalaması) iletilerinin yerleri; koşu yoksa boş. Klasör adı yıllar içinde değişti."""
    for yol in ("ifs/0p25", "0p25", "0p4-beta"):
        out = []
        for son in (240, 360):
            u = f"{arsiv.EC}/{d:%Y%m%d}/00z/{yol}/enfo/{d:%Y%m%d}000000-{son}h-enfo-ep"
            r = arsiv._get(u + ".index")
            for x in (json.loads(s) for s in r.text.splitlines()) if r else ():
                f = {("gh", "500"): "z500", ("t", "850"): "t850"}.get((x["param"], x.get("levelist")))
                if f and x["type"] == "em" and int(x["step"]) % 24 == 0 and int(x["step"]) // 24 in GUN["ifs_ens"]:
                    out.append((u + ".grib2", x["_offset"], x["_offset"] + x["_length"], [(0, x["_length"], (f, int(x["step"]) // 24))]))
        if out:
            return out
    return []


def ecmwf_kosu(d: date) -> np.ndarray:
    """[alan, gün, nokta]; eksik ileti NaN."""
    P, G = hareket.noktalar(), GUN["ifs_ens"]
    A = np.full((2, len(G), len(P)), np.nan)
    for (f, g), v in arsiv._batch((arsiv._fetch_one, ecmwf_dizin(d), (P,))):
        A[F.index(f), G.index(g)] = v - (273.15 if f == "t850" else 0)
    return A


def _ecmwf(now: datetime) -> dict:
    bugun = now.astimezone(timezone.utc).date()
    for k in range(3):                                             # son koşu yarım yüklüyse bir önceki; daha eskisi zaten destek sayılmaz
        d = bugun - timedelta(k)
        ad = f"destek_ifs_{d:%Y%m%d}00"
        A = arsiv.sakla(ad, lambda: ecmwf_kosu(d))
        if np.isfinite(A).all():
            G = [d + timedelta(g) for g in GUN["ifs_ens"]]
            kaynak.yaz(ECMWF_AD, "güncel", yer="ECMWF açık veri deposu (Google Cloud)", baslangic=datetime(d.year, d.month, d.day, tzinfo=timezone.utc), indirme=arsiv.saklanma(ad), gecerli=(G[0], G[-1]),
                       not_="50 üyenin ortalaması. GEFS'te görülen dönemi bağımsız modelde arar; kar yüzdesine katılmaz.")
            return {"kosu": str(d), "P": pencereler({f: A[i][None] for i, f in enumerate(F)}, d, G)}
    raise FetchError("son üç günün koşusu tam değil")


# --- Kanada -------------------------------------------------------------------------------------------

def _gem(now: datetime) -> dict:
    P, V = hareket.noktalar(), {"z500": "geopotential_height_500hPa", "t850": "temperature_850hPa"}
    params = {"latitude": ",".join(str(a) for a, _ in P), "longitude": ",".join(str(b) for _, b in P), "hourly": ",".join(V.values()), "models": GEM[0],
              "timezone": "GMT", "forecast_days": GEM[2], "temporal_resolution": "hourly_6"}
    L = dogrula.noktalar(fetch_json(ENS_URL, params=params, ttl=3 * 3600, timeout=120, max_stale=0), list(P), ad=GEM_AD, degisken=list(V.values()), tz="GMT", ilk=now.astimezone(timezone.utc).date())
    T = dogrula.saatler(L[0]["hourly"]["time"], GEM_AD)
    X = [parse_members(x["hourly"])[1] for x in L]
    ix = [i for i, t in enumerate(T) if t.hour == 0 and (t.date() - now.astimezone(timezone.utc).date()).days >= 5]
    ix = [i for i in ix if all(np.isfinite(x[v][:, i]).any() for x in X for v in V.values())]
    if len(ix) < 7:
        raise FetchError("yedi günlük dönem için yeterli gün yok")
    A = {f: np.stack([np.nanmean(x[v][:, ix], axis=0, keepdims=True) for x in X], axis=-1) for f, v in V.items()}
    ind = net.bilgi(ENS_URL, params)["indirme"]
    m = om.api_kosu(GEM[0], ind)
    bas = m["baslangic"]
    G = [T[i].date() for i in ix]
    kaynak.yaz(GEM_AD, "güncel" if bas and (now - bas).days <= 2 else "eski" if bas else "kısmi", yer=YER, baslangic=bas, yayin=m["yayin"], indirme=ind, gecerli=(G[0], G[-1]),
               not_="Üyelerin ortalaması. GEFS'te görülen dönemi bağımsız modelde arar; kar yüzdesine katılmaz." + ("" if bas else " Model başlangıcı bilinmediği için destek sayılmadı."))
    if not bas:
        return {"neden": "model başlangıcı bilinmiyor"}
    return {"kosu": str(bas.date()), "P": pencereler(A, bas.date(), G)}


# --- hepsi --------------------------------------------------------------------------------------------

def ec46(weeks: list[dict]) -> dict:
    b = om.EC46.get("baslangic")
    return {"neden": "veri alınamadı"} if not any(w.get("z") for w in weeks) else {"kosu": None if b is None else str(b.date()), "hafta": [{k: w.get(k) for k in ("start", "end", "z")} for w in weeks]}


def load(weeks: list[dict], errors: list[str], now: datetime | None = None) -> dict[str, dict]:
    """{kaynak: {kosu, P} | {kosu, hafta} | {neden}}; GEFS'in kendisi takip adımında eklenir."""
    now, out = now or simdi(), {}
    for k, ad, f in (("ifs_ens", ECMWF_AD, _ecmwf), ("gem", GEM_AD, _gem)):
        try:
            out[k] = f(now)
        except Exception as e:  # noqa: BLE001  bir modelin yokluğu ne raporu ne ötekini düşürür
            kaynak.eksik(ad, "ECMWF açık veri deposu (Google Cloud)" if k == "ifs_ens" else YER, e)
            errors.append(f"{ad}: {e}")
            out[k] = {"neden": "veri alınamadı"}
    return out | {"ec46": ec46(weeks)}
