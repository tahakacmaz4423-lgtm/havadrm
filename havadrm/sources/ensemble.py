"""ECMWF IFS ENS ve NCEP GEFS üyeleri: önce ham model arşivi (`arsiv.py`, sınırsız), olmazsa Open-Meteo API (kotalı)."""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

from .. import dogrula, kaynak, net
from ..config import AIFS, GEM, POINTS, TZ, Point, simdi
from ..net import FetchError, fetch_json
from . import arsiv, om

ENS_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
YER = "Open-Meteo API"
AD = arsiv.AD | {AIFS[0]: "ECMWF yapay zekâ topluluğu (AIFS)", GEM[0]: "Kanada topluluğu (GEM)"}
UYE = {"ecmwf_ifs025": 51, "gfs05": 31, AIFS[0]: 51, GEM[0]: 21}

VARIABLES = [
    "temperature_2m",
    "dew_point_2m",
    "precipitation",
    "snowfall",
    "temperature_850hPa",
    "wind_speed_850hPa",
    "wind_direction_850hPa",
]

_MEMBER_RE = re.compile(r"^(?P<var>.+?)(?:_member(?P<n>\d+))?$")


def parse_members(hourly: dict) -> tuple[list[datetime], dict[str, np.ndarray]]:
    """'var', 'var_member01', ... anahtarlarını {var: dizi[üye, saat]} biçimine çevirir."""
    times = [datetime.fromisoformat(t) for t in hourly["time"]]
    groups: dict[str, dict[int, list]] = {}
    for key, vals in hourly.items():
        if key == "time":
            continue
        m = _MEMBER_RE.match(key)
        if not m:
            continue
        var = m.group("var")
        n = int(m.group("n") or 0)
        groups.setdefault(var, {})[n] = vals
    N = sorted({n for m in groups.values() for n in m})      # üyeler sırayla değil numarayla eşlenir; bir alanı gelmeyen üyenin o alanı NaN olur
    bos = [None] * len(times)
    return times, {var: np.array([[np.nan if v is None else v for v in m.get(n, bos)] for n in N], dtype=float) for var, m in groups.items()}


ZORUNLU = ("temperature_2m", "precipitation", "temperature_850hPa")


YAGIS_GURULTU = -0.1   # mm: AIFS (yapay zekâ) kuru saatlerde −0,05'e varan eksi yağış üretir; bu sıfırdır. Daha büyük eksi değer bozuk veridir, dokunulmaz.


def _kuru(out: dict[str, dict]) -> dict[str, dict]:
    """Yağıştaki sayısal gürültüyü sıfırlar: yoksa kuru üyeler "bozuk veri" diye ayıklanır ve kalanlar olduğundan yağışlı görünür."""
    for r in out.values():
        mm = r["data"].get("precipitation")
        if mm is not None:
            r["data"]["precipitation"] = np.where((mm < 0) & (mm >= YAGIS_GURULTU), 0.0, mm)
    return out


def tam_uyeler(out: dict[str, dict]) -> dict[str, dict]:
    """Zorunlu alanlarından biri, en dolu üyenin %80'inden azını taşıyan üye bütün noktalardan çıkarılır: yarım üye "kar yok" oyu vermesin."""
    ids = [r.get("member_ids") for r in out.values()]
    if ids and all(x is not None for x in ids):
        ortak = sorted(set.intersection(*(set(x) for x in ids)))
        if not ortak:
            raise FetchError("Noktalar arasında ortak üye yok")
        for r in out.values():
            if r["member_ids"] == ortak:
                continue
            ix = [r["member_ids"].index(x) for x in ortak]
            r["data"] = {v: a[ix] for v, a in r["data"].items()}
            r["member_ids"] = ortak
    kal = None
    for r in out.values():
        for v in ZORUNLU:
            if v in r["data"]:
                n = np.isfinite(r["data"][v]).sum(axis=1)
                q = n >= 0.8 * max(n.max(), 1)
                if kal is None:
                    kal = q
                elif len(kal) == len(q):
                    kal = kal & q
    if kal is None or kal.all():
        return out
    if not kal.any():
        raise FetchError("Geçerli üye kalmadı")
    for r in out.values():
        if "member_ids" in r:
            r["member_ids"] = np.asarray(r["member_ids"])[kal].tolist()
    return {k: {**r, "data": {v: a[kal] for v, a in r["data"].items()}} for k, r in out.items()}


ARSIV_HATA: set[str] = set()   # bu çalıştırmada arşivden alınamayanlar (günlüğe yazılır)
CHUNK = 40  # Open-Meteo dakikalık kotası için istek başına en fazla nokta


def load(model: str, points: list[Point] = POINTS, forecast_days: int = 16,
         variables: list[str] = VARIABLES, six_hourly: bool = False, tz: str = TZ) -> dict[str, dict]:
    """Her nokta için {times, data{var: [üye, saat]}} döner. Çok noktalı istekler parçalara bölünür."""
    if model in arsiv.MODELS:
        try:
            return tam_uyeler(_kuru(arsiv.load(model, points, forecast_days, variables, six_hourly, tz)))
        except FetchError as e:
            ARSIV_HATA.add(str(e))
    out: dict[str, dict] = {}
    for i in range(0, len(points), CHUNK):
        out.update(_load_chunk(model, points[i:i + CHUNK], forecast_days, variables, six_hourly, tz))
    return tam_uyeler(_kuru(out))


def _load_chunk(model: str, points: list[Point], forecast_days: int, variables: list[str],
                six_hourly: bool, tz: str) -> dict[str, dict]:
    params = {
        "latitude": ",".join(str(p.lat) for p in points),
        "longitude": ",".join(str(p.lon) for p in points),
        "hourly": ",".join(variables),
        "models": model,
        "timezone": tz,
        "forecast_days": forecast_days,
        "wind_speed_unit": "ms",
    }
    if six_hourly:
        params["temporal_resolution"] = "hourly_6"
    ad = AD.get(model, model)
    try:
        data = dogrula.noktalar(fetch_json(ENS_URL, params=params, ttl=3 * 3600, timeout=180), [(p.lat, p.lon) for p in points], ad=ad, degisken=variables, tz=tz,
                                ilk=simdi().astimezone(ZoneInfo(tz)).date())
        dogrula.saatler(data[0]["hourly"]["time"], ad)
    except FetchError as e:
        kaynak.eksik(ad, YER, e)
        raise
    out = {}
    for p, loc in zip(points, data):
        times, arrs = parse_members(loc["hourly"])
        ids = sorted({int(m.group("n") or 0) for key in loc["hourly"]
                      if key != "time" and (m := _MEMBER_RE.match(key))})
        out[p.key] = {"times": times, "data": arrs, "member_ids": ids}
    beklenen = UYE.get(model)
    bos = [v for v in variables if not np.isfinite(arrs[v]).any()]
    yerel = lambda t: t.replace(tzinfo=ZoneInfo(tz))
    ind = net.bilgi(ENS_URL, params)["indirme"]
    m = om.api_kosu(model, ind)
    kaynak.yaz(ad, "güncel" if not beklenen or len(ids) >= beklenen else "kısmi", yer=YER, indirme=ind, baslangic=m["baslangic"], yayin=m["yayin"],
               gecerli=(yerel(times[0]), yerel(times[-1])), not_=f"{len(ids)}{f'/{beklenen}' if beklenen else ''} üye. "
               + ("Son koşunun başlangıcı; uzak günler önceki koşudan gelebilir." if m["baslangic"] else "Model başlangıcını kaynak bildirmiyor.")
               + (f" Boş gelen alan: {', '.join(bos)}." if bos else ""))
    return out
