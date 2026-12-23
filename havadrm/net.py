"""Disk önbellekli HTTP istemcisi."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import httpx

from .config import CACHE_DIR

_UA = "havadrm/0.2 (personal weather tool)"
log = logging.getLogger(__name__)
MAX_STALE = 12 * 3600          # kaynağa ulaşılamazsa en fazla bu kadar eski veri kullanılır
STALE: list[tuple[str, float]] = []   # (sunucu, yaş saniye): bu çalıştırmada kullanılan eski veriler


class FetchError(RuntimeError):
    pass


def _cache_path(key: str, suffix: str) -> Path:
    h = hashlib.sha256(key.encode()).hexdigest()[:24]
    return CACHE_DIR / f"{h}.{suffix}"


def fetch_text(url: str, params: dict[str, Any] | None = None, ttl: float = 3600, timeout: float = 60,
               max_stale: float = MAX_STALE) -> str:
    """URL'yi indirir; ttl saniye boyunca diskten döner.

    Hata olursa yalnız max_stale süresinden yeni önbelleği kullanır ve bunu STALE listesine yazar;
    daha eskisi sessizce kullanılmaz, hata verilir.
    """
    key = url + "?" + json.dumps(params or {}, sort_keys=True)
    path = _cache_path(key, "txt")
    if path.exists() and (ttl < 0 or time.time() - path.stat().st_mtime < ttl):
        return path.read_text()
    last_err: Exception | None = None
    minute_waits = 0
    attempt = 0
    while attempt < 3:
        attempt += 1
        try:
            r = httpx.get(url, params=params, timeout=timeout, headers={"User-Agent": _UA}, follow_redirects=True)
            r.raise_for_status()
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(r.text)
            return r.text
        except httpx.HTTPStatusError as e:
            last_err = e
            if e.response.status_code == 429:
                # Dakikalık limit: bir dakika bekleyip yeniden dene. Saatlik/günlük limitte beklemek işe yaramaz.
                if "minute" in e.response.text.lower() and minute_waits < 3:
                    minute_waits += 1
                    attempt -= 1
                    time.sleep(65)
                    continue
                break
            time.sleep(1.5 * attempt)
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * attempt)
    if path.exists():
        age = time.time() - path.stat().st_mtime
        if age <= max_stale:
            STALE.append((httpx.URL(url).host, age))
            return path.read_text()
    raise FetchError(f"{httpx.URL(url).host}: {_describe(last_err)}")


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


def _describe(err: Exception | None) -> str:
    if isinstance(err, httpx.HTTPStatusError):
        code = err.response.status_code
        reason = ""
        try:
            reason = err.response.json().get("reason", "")
        except Exception:  # noqa: BLE001
            pass
        if code == 429:
            return f"istek limiti aşıldı (HTTP 429){' — ' + reason if reason else ''}"
        return f"HTTP {code}{' — ' + reason if reason else ''}"
    if isinstance(err, httpx.TimeoutException):
        return "zaman aşımı"
    return type(err).__name__ + (f": {err}" if str(err) else "")


def fetch_json(url: str, params: dict[str, Any] | None = None, ttl: float = 3600, timeout: float = 90,
               max_stale: float = MAX_STALE) -> Any:
    text = fetch_text(url, params=params, ttl=ttl, timeout=timeout, max_stale=max_stale)
    data = json.loads(text)
    if isinstance(data, dict) and data.get("error"):
        raise FetchError(f"{url}: {data.get('reason')}")
    return data
