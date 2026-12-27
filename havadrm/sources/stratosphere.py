"""Stratosferik polar vorteks: 10 hPa, 60°K zonal ortalama zonal rüzgar (GFS analiz + 16 gün tahmin)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import numpy as np

from .. import dogrula, kaynak, net
from ..analysis.thermo import zonal_wind
from ..config import Point, gun_bitti, simdi
from ..net import FetchError, fetch_json
from . import arsiv, om

GFS_URL = "https://api.open-meteo.com/v1/gfs"
LONS = list(range(-180, 180, 15))  # 24 boylam → zonal ortalama (Open-Meteo −180…180 ister)
LAT = 60.0

# 10 hPa / 60°K zonal rüzgar günlük klimatolojisi (yaklaşık, m/s); ekim–nisanda yerini data/ssw.json'daki ölçülmüş ERA5 normali alır.
# Ay ortası değerleri; günlere doğrusal enterpolasyon yapılır.
CLIM_MONTH_MID = {1: 31.0, 2: 26.0, 3: 16.0, 4: 3.0, 5: -6.0, 6: -12.0,
                  7: -14.0, 8: -7.0, 9: 3.0, 10: 15.0, 11: 24.0, 12: 30.0}
CLIM_SD = {1: 14.0, 2: 15.0, 3: 12.0, 4: 7.0, 5: 3.0, 6: 2.0,
           7: 2.0, 8: 2.0, 9: 4.0, 10: 6.0, 11: 9.0, 12: 12.0}


def climatology(d: date) -> tuple[float, float]:
    """Gün için (ortalama, standart sapma)."""
    mid = date(d.year, d.month, 15)
    if d >= mid:
        m2 = d.month % 12 + 1
        y2 = d.year + (1 if d.month == 12 else 0)
        nxt = date(y2, m2, 15)
        f = (d - mid).days / (nxt - mid).days
        a, b = d.month, m2
    else:
        m0 = (d.month - 2) % 12 + 1
        y0 = d.year - (1 if d.month == 1 else 0)
        prv = date(y0, m0, 15)
        f = (d - prv).days / (mid - prv).days
        a, b = m0, d.month
    mean = CLIM_MONTH_MID[a] * (1 - f) + CLIM_MONTH_MID[b] * f
    if d.month in (10, 11, 12, 1, 2, 3, 4):                                         # kışın ölçülmüş ERA5 normali: her bölüm aynı normali söylesin
        from ..analysis import ssw
        mean = ssw.normal(d)
    sd = CLIM_SD[a] * (1 - f) + CLIM_SD[b] * f
    return mean, sd


DILIM = 4                      # günün altışar saatlik dört dilimi


def _tam(gecerli: np.ndarray, saat: np.ndarray) -> bool:
    """gecerli: [nokta, an], bir UTC gününün anları. Her noktada günün dört diliminin her birinden en az bir değer olmalı:
    toplam sayıya bakmak, 24 boylamın dördü tam geldiğinde günü tam gösterirdi."""
    return all(gecerli[:, saat % 24 // 6 == q].any(1).all() for q in range(DILIM))


def _kusak(t: np.ndarray, a: np.ndarray) -> list[tuple[date, float]]:
    """t: UTC epoch saatleri; a: [boylam, an] batı rüzgarı → [(UTC günü, kuşak ortalaması)]. Önce her boylamın günlük ortalaması alınır:
    çok saati olan boylam ortalamayı kendine çekmesin."""
    t = np.asarray(t, dtype=int)
    a = np.where(np.abs(a) < 150, a, np.nan)
    out = []
    for k in np.unique(t // 24):
        m = t // 24 == k
        b = a[:, m]
        if _tam(np.isfinite(b), t[m]):
            out.append((date(1970, 1, 1) + timedelta(days=int(k)), float(np.nanmean(b, axis=1).mean())))
    return out


def daily_zonal_mean(payload: list[dict]) -> list[tuple[date, float]]:
    """Open-Meteo çok noktalı yanıtından (UTC) günlük zonal ortalama u; bir boylamı eksik gün verilmez."""
    if not payload:
        return []
    T = [datetime.fromisoformat(x).replace(tzinfo=timezone.utc) for x in payload[0]["hourly"]["time"]]
    if any(x["hourly"]["time"] != payload[0]["hourly"]["time"] for x in payload):
        raise FetchError("GFS 10 hPa: boylamların saatleri farklı")
    u = np.array([zonal_wind(np.array(x["hourly"]["wind_speed_10hPa"], dtype=float), np.array(x["hourly"]["wind_direction_10hPa"], dtype=float)) for x in payload])
    return _kusak(np.array([x.timestamp() // 3600 for x in T]), u)


def _archive(past_days: int) -> list[tuple[date, float]]:
    """Açık arşivden günlük zonal ortalama; u bileşeni doğrudan okunur."""
    t0 = datetime.combine(simdi().date(), datetime.min.time(), timezone.utc)
    t, a = om.series([("ncep_gfs025", "wind_u_component_10hPa")], [Point(str(x), "", LAT, x) for x in LONS],
                     t0 - timedelta(days=past_days), t0 + timedelta(days=16))[("ncep_gfs025", "wind_u_component_10hPa")]
    out = _kusak(t, a)
    if not any(d > simdi().date() for d, _ in out) or len(out) < past_days // 2:
        raise FetchError("GFS 10 hPa arşivi eksik")
    return out


def _istek(past_days: int) -> dict:
    return {
        "latitude": ",".join([str(LAT)] * len(LONS)),
        "longitude": ",".join(str(x) for x in LONS),
        "hourly": "wind_speed_10hPa,wind_direction_10hPa",
        "wind_speed_unit": "ms",
        "timezone": "UTC",
        "past_days": past_days,
        "forecast_days": 16,
    }


def _api(past_days: int) -> list[tuple[date, float]]:
    data = fetch_json(GFS_URL, params=_istek(past_days), ttl=3 * 3600)
    L = dogrula.noktalar(data, [(LAT, float(x)) for x in LONS], ad="GFS 10 hPa", degisken=["wind_speed_10hPa", "wind_direction_10hPa"], tz="UTC",
                         ilk=simdi().date() - timedelta(days=past_days))
    return daily_zonal_mean(L)


KAYNAK = "Kutup rüzgarı (GFS 10 hPa)"


def gecmis_mi(d: date, baslangic: datetime | None) -> bool:
    """Gün geçmiş analiz sayılır mı: UTC günü bitmiş ve (koşu biliniyorsa) son altı saatini başlatan 18Z koşusu arşive girmiş olmalı.
    Yoksa değer, eski bir koşunun ileri tahminidir."""
    return gun_bitti(d) and (baslangic is None or baslangic >= datetime(d.year, d.month, d.day, 18, tzinfo=timezone.utc))


def load(past_days: int = 45) -> list[dict]:
    """[{date (UTC günü), u, clim, clim_sd, forecast}]; bitmemiş ya da henüz analizi gelmemiş gün `forecast` işaretlidir."""
    k = {"baslangic": None, "yayin": None}
    try:
        rows, yer = _archive(past_days), "Open-Meteo açık arşivi"
        k, ind = om.kosu("ncep_gfs025"), simdi()
    except FetchError:
        try:
            rows, yer = _api(past_days), "Open-Meteo API"
        except FetchError as e:
            kaynak.eksik(KAYNAK, "Open-Meteo", e)
            raise
        ind = net.bilgi(GFS_URL, _istek(past_days))["indirme"]
    out = []
    for d, u in rows:
        m, sd = climatology(d)
        out.append({"date": d, "u": u, "clim": m, "clim_sd": sd, "forecast": not gecmis_mi(d, k["baslangic"])})
    son = max((r["date"] for r in out if not r["forecast"]), default=None)
    yeni = son is not None and (simdi().date() - son).days <= 2
    kaynak.yaz(KAYNAK, "güncel" if yeni else "eski", yer=yer, **k, indirme=ind, gecerli=(rows[0][0], rows[-1][0]) if rows else (None, None),
               not_=f"Tamamlanan son UTC günü {son:%d.%m.%Y}; sonrası tahmin." if son else "Tamamlanmış gün yok; bütün değerler tahmin.")
    return out


KUTUP_LAT = (62.5, 67.5, 72.5, 77.5, 82.5, 87.5)
KUTUP_SEV = (150,)


def kutup(past_days: int = 60) -> dict[int, dict[date, float]]:
    """{seviye: {gün: 60K kuzeyinin ortalama yüksekliği (m)}}; GFS analizi ve 15 günlük tahmini. Vorteksteki zayıflama aşağı iniyor mu?"""
    P = [Point(f"{la}_{lo}", "", la, float(lo)) for la in KUTUP_LAT for lo in range(-180, 180, 45)]
    w = np.repeat(np.cos(np.radians(KUTUP_LAT)), 8)
    t0 = datetime.combine(simdi().date(), datetime.min.time(), timezone.utc)
    ad = lambda s: f"geopotential_height_{s}hPa"
    D = om.series([("ncep_gfs025", ad(s)) for s in KUTUP_SEV], P, t0 - timedelta(days=past_days), t0 + timedelta(days=16))
    out: dict[int, dict[date, float]] = {}
    for s in KUTUP_SEV:
        t, a = D[("ncep_gfs025", ad(s))]
        z = (a * w[:, None]).sum(0) / w.sum()                                   # tek nokta eksikse o saat sayılmaz
        for k in np.unique(t // 24):
            m = t // 24 == k
            q = z[m]
            if _tam(np.isfinite(q)[None], t[m]):
                out.setdefault(s, {})[date(1970, 1, 1) + timedelta(days=int(k))] = float(np.nanmean(q))
    if not out or max(max(v) for v in out.values()) < simdi().date():
        raise FetchError("GFS alt stratosfer arşivi eksik")
    return out


UYE = 31
GUNLER = tuple(range(1, 36, 2))        # araclar/ssw_tahmin.py ile aynı günler: üye payı oradaki sınavla okunur


def _uye(is_: tuple) -> float:
    """Bir üyenin bir gündeki 10 hPa, 60K kuşak ortalama batı rüzgarı (m/s)."""
    import eccodes as ec
    run, g, m = is_
    url = arsiv._ge_url(run, 24 * g, m)
    r = arsiv._get(url + ".idx")
    L = r.text.splitlines() if r is not None else []
    i = next((i for i, x in enumerate(L) if ":UGRD:10 mb:" in x), None)
    if i is None:
        return np.nan
    b = arsiv._get(url, (int(L[i].split(":")[1]), int(L[i + 1].split(":")[1])))
    if b is None:
        return np.nan
    h = ec.codes_new_from_message(b.content)
    try:
        nj, ni = ec.codes_get(h, "Nj"), ec.codes_get(h, "Ni")
        if ec.codes_get(h, "units") != "m s**-1" or ec.codes_get(h, "latitudeOfFirstGridPointInDegrees") != 90:
            return np.nan
        return float(ec.codes_get_values(h).reshape(nj, ni)[round(30 / (180 / (nj - 1)))].mean())
    finally:
        ec.codes_release(h)


def uyeler(once: int = 0) -> tuple[date, np.ndarray]:
    """(koşunun günü, u[üye, GUNLER]): GEFS'in 35 günlük son koşusu; once: ondan bu kadar gün önceki."""
    t0 = datetime.combine(simdi().date(), datetime.min.time(), timezone.utc) - timedelta(days=once)
    run = next((r for r in (t0 - timedelta(days=k) for k in range(4))
                if all(arsiv._get(arsiv._ge_url(r, 840, m) + ".idx", head=True) is not None for m in (0, 15, 30))), None)
    if run is None:
        raise FetchError("GEFS 10 hPa: 35 günlük koşu yok")
    def indir():
        with ThreadPoolExecutor(arsiv.THREADS) as ex:
            return np.array(list(ex.map(_uye, [(run, g, m) for m in range(UYE) for g in GUNLER]))).reshape(UYE, -1)
    u = arsiv.sakla(f"u10_{run:%Y%m%d}", indir)                # koşu değişmez: önceki koşular her raporda yeniden inmesin
    u = u[np.isfinite(u).all(1)]
    if len(u) < 20:
        raise FetchError(f"GEFS 10 hPa: yalnız {len(u)} tam üye")
    if not once:
        kaynak.yaz("SSW senaryoları (GEFS 10 hPa)", "güncel" if simdi() - run <= timedelta(days=2) else "eski", yer="NOAA AWS arşivi", baslangic=run,
                   indirme=arsiv.saklanma(f"u10_{run:%Y%m%d}"), gecerli=(run + timedelta(days=GUNLER[0]), run + timedelta(days=GUNLER[-1])), not_=f"{len(u)}/{UYE} üye tam.")
    return run.date(), u


def bicim(gun: date, yari: int = 10) -> dict | None:
    """Olayın iki yanındaki 10'ar günde vorteks moment dizileri (tür ve kaydığı yön için); GFS analizi."""
    from ..analysis import polar
    a = datetime.combine(gun - timedelta(days=yari), datetime.min.time(), timezone.utc)
    b = min(a + timedelta(days=2 * yari + 1), datetime.combine(simdi().date(), datetime.min.time(), timezone.utc))
    ad = "geopotential_height_10hPa"
    t, z = om.series([("ncep_gfs025", ad)], polar.GRID, a, b)[("ncep_gfs025", ad)]
    z = z[:, (t % 24 == 12) & np.isfinite(z).all(0)].T
    if len(z) < 5:
        raise FetchError("GFS 10 hPa yükseklik arşivi eksik")
    return polar.moments(z.reshape(len(z), len(polar.LATS), len(polar.LONS)))
