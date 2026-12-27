"""7B.5 | Yalnız sıralı, yalıtılmış prova. Ana önbelleğe yazmaz."""
from __future__ import annotations

import hashlib
import json
import math
import time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Lock

import httpx

IZIN = {
    "https://api.open-meteo.com/v1/forecast",
    "https://api.open-meteo.com/v1/gfs",
    "https://ensemble-api.open-meteo.com/v1/ensemble",
    "https://marine-api.open-meteo.com/v1/marine",
    "https://seasonal-api.open-meteo.com/v1/seasonal",
}
TR = timezone(timedelta(hours=3))
PAY = 900          # saniye: koşu, yanıt indirilmeden en az bu kadar önce yayımlanmış olmalı (temkinli seçim, ölçülmedi)
_etkin = None
_kilit = Lock()


def _oku(p, sinir):
    a = p.lstat()
    if p.is_symlink() or not p.is_file() or not 0 < a.st_size <= sinir:
        raise ValueError("geçersiz önbellek")
    with p.open("rb") as f:
        b = f.read(sinir + 1)
    son = p.lstat()
    if len(b) != a.st_size or (a.st_ino, a.st_mtime_ns) != (son.st_ino, son.st_mtime_ns):
        raise ValueError("okunurken değişti")
    return b.decode("utf-8"), a


def _gun(t):
    return tuple(datetime.fromtimestamp(t, z).date() for z in (timezone.utc, TR))


def kosu_guvencesi(url, params, t, veri):
    """Yanıt yeniden kullanılabilir mi: (karar, neden). t: yanıtın asıl indirilme anı.

    Yanıt hangi koşudan olduğunu söylemez; koşu arşivin meta kaydından okunur. Model tek ve eşlemesi biliniyorsa, arşivdeki son koşu indirmeden en az PAY
    önce yayımlandıysa ve o günden beri yenisi çıkmadıysa etiket eski içerikle uyuşur. Eşlemesi olmayan uçlar (karma model, deniz, mevsim, saatlik) kapalıdır.
    Uygulamanın yanıt denetimleri burada, kullanılmadan önce yapılır: kötü yanıt kaynağı düşürmesin, olağan indirmeye dönsün."""
    from zoneinfo import ZoneInfo
    from . import dogrula, net
    from .config import simdi
    from .sources import ensemble, om
    model = params.get("models")
    if url != ensemble.ENS_URL or model not in om.API_KOSU:
        return False, "koşu eşlemesi yok"
    m = om.kosu(om.API_KOSU[model])
    if m["baslangic"] is None or m["yayin"] is None:
        return False, "koşu okunamadı"
    if m["yayin"].timestamp() + PAY > t:
        return False, "indirmeden sonra ya da hemen önce yeni koşu"
    try:
        P = list(zip(*([float(x) for x in str(params[k]).split(",")] for k in ("latitude", "longitude")), strict=True))
        L = dogrula.noktalar(veri, P, degisken=str(params["hourly"]).split(","), tz=params["timezone"], ilk=simdi().astimezone(ZoneInfo(params["timezone"])).date())
        dogrula.saatler(L[0]["hourly"]["time"], "yanıt")
        for x in L:
            if len({ensemble._MEMBER_RE.match(k).group("n") for k in x["hourly"] if k != "time"}) < ensemble.UYE[model]:
                return False, "üye eksik"
    except (net.FetchError, LookupError, ValueError, TypeError, AttributeError):
        return False, "yanıt denetimden geçmedi"
    return True, "aynı koşu"


class Kaynak:
    def __init__(self, dizin, baslangic, bitis, guvence=None):
        self.dizin = Path(dizin)
        self.ilk, self.son = baslangic, bitis
        self.guvence = guvence
        self.kararlar = {}         # dosya adı → neden: güvencenin son kararı
        self.bilgiler = {}
        self.vurus = 0

    def oku(self, url, params, ttl, kontrol, yol):
        # Yalnız fetch_json. Asıl saat korunur. Yerel eskimiş dosyaya bile dokunulmaz.
        from . import net
        self.bilgiler.pop(yol, None)
        if (kontrol is not net._json_kontrol or url not in IZIN or ttl <= 0
                or yol.exists() or yol.is_symlink() or not isinstance(params, dict)
                or any(str(k).lower() in {"key","api_key","apikey","token","access_token","password"} for k in params)):
            return None
        try:
            p = self.dizin / yol.name
            text, a = _oku(p, 32 * 1024**2)
            bilgi, b = _oku(p.with_suffix(".bilgi"), 4096)
            t = a.st_mtime
            now = time.time()
            if not (self.ilk <= t <= b.st_mtime <= self.son <= now
                    and now - t < min(900, ttl) and _gun(t) == _gun(now)):
                return None
            y = json.loads(bilgi)["yayin"]
            if y is not None:
                d = datetime.fromisoformat(y)
                if d.tzinfo is None or d.timestamp() > now:
                    return None
            kontrol(text)
            veri = json.loads(text)
            if not isinstance(veri, (list, dict)):
                return None
            if self.guvence is not None:
                olur, self.kararlar[yol.name] = self.guvence(url, params, t, veri)
                if not olur:
                    return None
            if p.lstat().st_mtime_ns != a.st_mtime_ns:
                return None
            self.bilgiler[yol] = {"indirme":net._an(t), "yayin":y}
            with _kilit:
                self.vurus += 1
            return text
        except (OSError, ValueError, TypeError, LookupError, AttributeError, OverflowError, RecursionError):
            return None


@contextmanager
def paylas(dizin, baslangic, bitis, guvence=None):
    """Bitmiş ana işin özel, sabit ve salt okunur dizini. Zamanlar Unix saniyesi.

    guvence: `kosu_guvencesi`. Verilmezse yalnız dosya ve zaman sınanır; bu, modelin yeni koşuya geçmediğini göstermez ve gerçek veride kullanılmaz."""
    global _etkin
    from . import net
    kaynak = Kaynak(dizin, baslangic, bitis, guvence)
    p = kaynak.dizin
    q = Path(net.CACHE_DIR).resolve()
    if (p.is_symlink() or not p.is_dir() or p.resolve() == q or q in p.resolve().parents
            or p.resolve() in q.parents or not all(map(math.isfinite, (baslangic, bitis)))
            or not 0 < baslangic <= bitis <= time.time()):
        raise ValueError("iki ayrı dizin ve tamamlanmış ana çalışma gerekli")
    with _kilit:
        if _etkin is not None:
            raise RuntimeError("iç içe prova yapılamaz")
        _etkin = kaynak
    try:
        yield kaynak
    finally:
        with _kilit:
            _etkin = None


@contextmanager
def say():
    """Bu süreçte HTTPX eşzamanlı isteklerini say. Kayıtlar yalnız bellekte."""
    from unittest.mock import patch
    ilk = httpx.Client._send_single_request
    if getattr(ilk, "_say75", False):
        raise RuntimeError("iç içe sayım yapılamaz")
    kayit = []
    def gonder(self, request, *args, **kwargs):
        durum = "hata"
        try:
            yanit = ilk(self, request, *args, **kwargs)
            durum = yanit.status_code
            return yanit
        finally:
            # Tam URL ve sorgu parametreleri dışarı yazılmaz.
            anahtar = json.dumps([request.method, str(request.url), request.headers.get("range")])
            with _kilit:
                kayit.append((request.url.host, hashlib.sha256(anahtar.encode()).digest(), durum))
    gonder._say75 = True
    with patch.object(httpx.Client, "_send_single_request", gonder):
        yield kayit


def ozet(ana, deneme):
    def satir(a, b):
        ids = {k for _, k, s in a if s in (200, 206)}
        return {"ana":len(a), "deneme":len(b), "ortak_adres_aralik":len(ids & {k for _, k, _ in b}),
                "ana_429":sum(s == 429 for _, _, s in a), "deneme_429":sum(s == 429 for _, _, s in b),
                "iletim_hatasi":sum(s == "hata" for _, _, s in [*a, *b])}
    return {"httpx":satir(ana, deneme), "sunucular":{
        host:satir([r for r in ana if r[0]==host], [r for r in deneme if r[0]==host])
        for host in sorted({r[0] for r in [*ana, *deneme]})}}
