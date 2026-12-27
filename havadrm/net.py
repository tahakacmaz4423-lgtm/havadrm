"""Disk önbellekli HTTP istemcisi.

Aynı adres bir çalıştırmada bir kez indirilir: süresi dolmamış yanıt diskten döner, eşzamanlı aynı istekler birbirini bekler,
yanıt vermeyen adres ve kotası dolan sunucu kısa süre yeniden yoklanmaz. Bozuk yanıt önbelleğe hiç yazılmaz.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable

import httpx

from .config import CACHE_DIR
from . import ortak75

_UA = "havadrm/0.2 (personal weather tool)"
log = logging.getLogger(__name__)
MAX_STALE = 12 * 3600          # kaynağa ulaşılamazsa en fazla bu kadar eski veri kullanılır
STALE: list[tuple[str, float]] = []   # (sunucu, yaş saniye): bu çalıştırmada kullanılan eski veriler
TEKRAR = 300                   # saniye: az önce yanıt vermeyen adres bu süre içinde yeniden denenmez
_olmadi: dict[str, tuple[float, str]] = {}      # önbellek dosyası → (an, neden)
_kilit: dict[str, threading.Lock] = {}
_kilitler = threading.Lock()


class FetchError(RuntimeError):
    pass


def _cache_path(key: str, suffix: str) -> Path:
    h = hashlib.sha256(key.encode()).hexdigest()[:24]
    return CACHE_DIR / f"{h}.{suffix}"


def _yol(url: str, params: dict[str, Any] | None) -> Path:
    return _cache_path(url + "?" + json.dumps(params or {}, sort_keys=True), "txt")


# --- istek sınırı (429) ------------------------------------------------------------------

def _kota_yolu() -> Path:
    return CACHE_DIR / "kota.json"


def _kota() -> dict[str, list]:
    try:
        return {h: x for h, x in json.loads(_kota_yolu().read_text()).items() if x[0] > time.time()}
    except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError):
        return {}


def kota_yaz(host: str, neden: str) -> float:
    """Sınırı dolan sunucuyu işaretler; dönüş: yeniden denenebileceği an. Günlük sınırda da en çok bir saat beklenir: sınır adrese bağlıdır, sunucunun adresi değişebilir."""
    s, n = time.time(), neden.lower()
    son = min(s + 3600, (s // 86400 + 1) * 86400) if "daily" in n else (s // 3600 + 1) * 3600 if "hour" in n else s + 600
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with _kilitler:
        t = _kota_yolu().with_suffix(".tmp")
        t.write_text(json.dumps(_kota() | {host: [son, neden]}))
        t.replace(_kota_yolu())
    return son


def kota_dolu(host: str) -> str | None:
    """Sunucunun istek sınırı az önce dolduysa nedeni: her analiz aynı duvara yeniden çarpmasın."""
    x = _kota().get(host)
    return x[1] if x else None


# --- indirme --------------------------------------------------------------------------------

def _zaman(r: httpx.Response) -> str | None:
    """Sunucunun bildirdiği yayımlanma anı (Last-Modified). Bildirmiyorsa None: tahmin edilmez."""
    try:
        return parsedate_to_datetime(r.headers["last-modified"]).astimezone(timezone.utc).isoformat(timespec="seconds")
    except (KeyError, TypeError, ValueError):
        return None


def _an(s: float) -> str:
    return datetime.fromtimestamp(s, timezone.utc).isoformat(timespec="seconds")


def bilgi(url: str, params: dict[str, Any] | None = None) -> dict:
    """Önbellekteki yanıtın {indirme, yayin} anları (UTC); bilinmeyen None."""
    p = _yol(url, params)
    if not p.exists():
        if (o := ortak75._etkin) is not None and p in o.bilgiler:
            return dict(o.bilgiler[p])
        return {"indirme": None, "yayin": None}
    try:
        y = json.loads(p.with_suffix(".bilgi").read_text())["yayin"]
    except (OSError, ValueError, KeyError, TypeError):
        y = None
    return {"indirme": _an(p.stat().st_mtime), "yayin": y}


def fetch_text(url: str, params: dict[str, Any] | None = None, ttl: float = 3600, timeout: float = 60,
               max_stale: float = MAX_STALE, kontrol: Callable[[str], Any] | None = None) -> str:
    """URL'yi indirir; ttl saniye boyunca diskten döner.

    kontrol: metni okuyan işlev; hata verirse (ValueError, KeyError…) yanıt bozuk sayılır ve önbelleğe yazılmaz.
    Hata olursa yalnız max_stale süresinden yeni önbelleği kullanır ve bunu STALE listesine yazar;
    daha eskisi sessizce kullanılmaz, hata verilir.
    """
    path = _yol(url, params)
    with _kilitler:
        k = _kilit.setdefault(str(path), threading.Lock())
    with k:                                                    # aynı istek aynı anda iki kez indirilmez
        return _fetch(url, params, ttl, timeout, max_stale, kontrol, path)


def _saglam(path: Path, kontrol) -> str | None:
    """Önbellekteki metin; bozuksa dosya silinir."""
    try:
        t = path.read_text()
        if kontrol:
            kontrol(t)
        return t
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        path.unlink(missing_ok=True)
        return None


def _fetch(url, params, ttl, timeout, max_stale, kontrol, path: Path) -> str:
    if path.exists() and (ttl < 0 or time.time() - path.stat().st_mtime < ttl) and (t := _saglam(path, kontrol)) is not None:
        return t
    if (o := ortak75._etkin) is not None:
        if (t := o.oku(url, params, ttl, kontrol, path)) is not None:
            return t
    host = httpx.URL(url).host
    at, neden = _olmadi.get(str(path), (0.0, ""))
    if time.time() - at >= TEKRAR:
        neden = ""
    if not neden and (dolu := kota_dolu(host)):
        neden = f"istek limiti aşıldı (HTTP 429) — {dolu} (az önce dolmuştu, yeniden denenmedi)"
    if not neden:
        t, neden = _indir(url, params, timeout, kontrol, path, host)
        if t is not None:
            _olmadi.pop(str(path), None)
            return t
        _olmadi[str(path)] = (time.time(), neden)
    if path.exists():
        age = time.time() - path.stat().st_mtime
        if age <= max_stale and (t := _saglam(path, kontrol)) is not None:
            STALE.append((host, age))
            return t
    raise FetchError(f"{host}: {neden}")


def _indir(url, params, timeout, kontrol, path: Path, host: str) -> tuple[str | None, str]:
    """(metin, "") ya da (None, neden)."""
    last_err: Exception | None = None
    minute_waits = 0
    attempt = 0
    while attempt < 3:
        attempt += 1
        try:
            r = httpx.get(url, params=params, timeout=timeout, headers={"User-Agent": _UA}, follow_redirects=True)
            r.raise_for_status()
            if kontrol:
                try:
                    kontrol(r.text)
                except (ValueError, LookupError, TypeError, AttributeError) as e:
                    return None, f"yanıt okunamadı ({e})" if type(e) is ValueError else f"yanıt okunamadı ({type(e).__name__})"
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            yarim = path.with_suffix(f".{threading.get_ident()}.yarim")          # yazarken kesilen dosya sağlam sanılmasın
            yarim.write_text(r.text)
            yarim.replace(path)
            path.with_suffix(".bilgi").write_text(json.dumps({"yayin": _zaman(r)}))
            return r.text, ""
        except httpx.HTTPStatusError as e:
            last_err = e
            kod = e.response.status_code
            if kod == 429:
                # Dakikalık limit: bir dakika bekleyip yeniden dene. Saatlik/günlük limitte beklemek işe yaramaz.
                if "minute" in e.response.text.lower() and minute_waits < 3:
                    minute_waits += 1
                    attempt -= 1
                    time.sleep(65)
                    continue
                kota_yaz(host, _neden(e.response) or "istek sınırı")
                break
            if 400 <= kod < 500 and kod != 408:                # yanlış ya da yasak istek tekrarla düzelmez
                break
            time.sleep(1.5 * attempt)
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * attempt)
    return None, _describe(last_err)


def guvenli(ad: str, errors: list[str], fn, default=None):
    """Bir kaynağın ya da belgenin beklenmedik hatası yalnız o parçayı düşürür: nedeni listeye ve (izle birlikte) günlüğe yazılır."""
    try:
        return fn()
    except (FetchError, KeyError, ValueError) as e:
        log.warning("%s alınamadı: %s", ad, e)
        errors.append(f"{ad}: {e}")
    except Exception as e:  # noqa: BLE001
        log.exception("%s: beklenmedik hata", ad)
        errors.append(f"{ad}: {type(e).__name__}: {e}")
    return default


def bayat() -> list[str]:
    """Bu çalıştırmada kaynağa ulaşılamadığı için önbellekten kullanılan eski veriler, sunucu başına bir satır."""
    return [f"{h}: kaynağa ulaşılamadı, {a / 3600:.0f} saat önceki veri kullanıldı" for h, a in {h: a for h, a in sorted(STALE, key=lambda x: x[1])}.items()]


def _neden(r: httpx.Response) -> str:
    try:
        return str(r.json().get("reason") or "")[:200]
    except Exception:  # noqa: BLE001
        return ""


def _describe(err: Exception | None) -> str:
    if isinstance(err, httpx.HTTPStatusError):
        code, reason = err.response.status_code, _neden(err.response)
        if code == 429:
            return f"istek limiti aşıldı (HTTP 429){' — ' + reason if reason else ''}"
        return f"HTTP {code}{' — ' + reason if reason else ''}"
    if isinstance(err, httpx.TimeoutException):
        return "zaman aşımı"
    return type(err).__name__ + (f": {err}" if str(err) else "")


def _json_kontrol(text: str) -> None:
    d = json.loads(text)
    if isinstance(d, dict) and d.get("error"):
        raise ValueError(str(d.get("reason")))


def fetch_json(url: str, params: dict[str, Any] | None = None, ttl: float = 3600, timeout: float = 90,
               max_stale: float = MAX_STALE) -> Any:
    return json.loads(fetch_text(url, params=params, ttl=ttl, timeout=timeout, max_stale=max_stale, kontrol=_json_kontrol))
