"""NOAA CPC günlük teleconnection indeksleri: AO, NAO, PNA (gözlem + GEFS tahmini)."""
from __future__ import annotations

import csv
import io
import math
import logging
from datetime import date

from ..net import FetchError, fetch_text

CPC_FTP = "https://ftp.cpc.ncep.noaa.gov/cwlinks"
# CDAS tabanlı günlük indeks (1950'den bugüne, birkaç gün gecikmeli güncellenir)
OBS_URL = CPC_FTP + "/norm.daily.{idx}.cdas.z{lev}.19500101_current.csv"
# GEFS tabanlı 0–14 gün indeks tahmini (ensemble ortalaması ve üyeler)
FCST_URL = CPC_FTP + "/norm.daily.{idx}.gefs.z{lev}.120days.csv"
FCST_LEVEL = {"ao": "1000", "nao": "500", "pna": "500"}

INDICES = ("ao", "nao", "pna")


def parse_ymd_series(text: str) -> list[tuple[date, float]]:
    """'YYYY MM DD değer' satırlarını ayrıştırır; başlık ve eksik değerleri atlar."""
    out: list[tuple[date, float]] = []
    for line in text.splitlines():
        parts = line.replace(",", " ").split()
        if len(parts) < 4 or not parts[0].isdigit() or len(parts[0]) != 4:
            continue
        try:
            d = date(int(parts[0]), int(parts[1]), int(parts[2]))
            v = float(parts[3])
        except ValueError:
            continue
        if math.isnan(v) or abs(v) > 50:
            continue
        out.append((d, v))
    return out


def parse_gefs_csv(text: str) -> dict:
    """CPC GEFS indeks tahmin CSV'si (son başlangıç zamanı).

    Güncel biçim uzun formattır: lead,member,time,<idx>_index,valid_time — her satır bir üye/öngörü.
    """
    head = text[:200].splitlines()[0].lower() if text else ""
    if "member" in head and "valid_time" in head:
        return _parse_gefs_long(text)
    return _parse_gefs_wide(text)


def _parse_gefs_long(text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text))
    val_col = next((c for c in reader.fieldnames or [] if c.endswith("_index")), None)
    rows = []
    for r in reader:
        try:
            rows.append((r["time"], int(r["lead"]), int(r["member"]), float(r[val_col]), r["valid_time"]))
        except (ValueError, KeyError, TypeError):
            continue
    if not rows:
        return {"dates": [], "mean": [], "members": [], "init": None}
    init = max(r[0] for r in rows)
    by_valid: dict[str, dict[int,float]] = {}
    for t, lead, _m, v, vt in rows:
        if t == init and lead > 0 and abs(v)<50:
            by_valid.setdefault(vt[:10], {})[_m] = v
    dates = sorted(by_valid)
    return {
        "dates": [date.fromisoformat(d) for d in dates],
        "mean": [sum(by_valid[d].values()) / len(by_valid[d]) for d in dates],
        "members": [list(by_valid[d].values()) for d in dates],
        "init": date.fromisoformat(init[:10]),
    }


def _parse_gefs_wide(text: str) -> dict:
    """Eski/geniş biçim: tarih + üye sütunları.

    Biçim: ilk sütunlar tarih, ardından üye sütunları; ortalama yoksa üyelerden hesaplanır.
    Sütun adları farklı sürümlerde değişebildiği için esnek ayrıştırılır.
    """
    rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return {"dates": [], "mean": [], "members": []}
    header = [c.strip().lower() for c in rows[0]]
    has_header = not header[0][:4].isdigit()
    body = rows[1:] if has_header else rows
    dates: list[date] = []
    means: list[float] = []
    members: list[list[float]] = []
    for r in body:
        cells = [c.strip() for c in r]
        d, vals = _split_date(cells)
        if d is None:
            continue
        nums = []
        for c in vals:
            try:
                x = float(c)
            except ValueError:
                continue
            if not math.isnan(x) and abs(x) < 50:
                nums.append(x)
        if not nums:
            continue
        mean_idx = None
        if has_header:
            for i, h in enumerate(header):
                if "mean" in h or h in ("ens", "ensmean", "avg"):
                    mean_idx = i
        dates.append(d)
        if mean_idx is not None and mean_idx < len(cells):
            try:
                means.append(float(cells[mean_idx]))
            except ValueError:
                means.append(sum(nums) / len(nums))
        else:
            means.append(sum(nums) / len(nums))
        if mean_idx is not None:
            vals = []
            for j, cell in enumerate(cells):
                try:
                    if j!=mean_idx and abs(float(cell))<50:
                        vals.append(float(cell))
                except ValueError:
                    pass
            nums = vals
        members.append(nums)
    return {"dates": dates, "mean": means, "members": members}


def _split_date(cells: list[str]) -> tuple[date | None, list[str]]:
    c0 = cells[0]
    try:
        if "-" in c0 or "/" in c0:
            sep = "-" if "-" in c0 else "/"
            y, m, d = (int(x) for x in c0.split(sep)[:3])
            return date(y, m, d), cells[1:]
        if len(c0) == 8 and c0.isdigit():
            return date(int(c0[:4]), int(c0[4:6]), int(c0[6:])), cells[1:]
        if len(c0) == 4 and len(cells) >= 3:
            return date(int(c0), int(cells[1]), int(cells[2])), cells[3:]
    except ValueError:
        pass
    return None, cells


def load_observed(idx: str) -> list[tuple[date, float]]:
    return parse_ymd_series(fetch_text(OBS_URL.format(idx=idx, lev=FCST_LEVEL[idx]), ttl=6 * 3600, timeout=120))


def load_forecast(idx: str) -> dict | None:
    try:
        text = fetch_text(FCST_URL.format(idx=idx, lev=FCST_LEVEL[idx]), ttl=6 * 3600)
    except FetchError:
        return None
    fc = parse_gefs_csv(text)
    return fc if fc["dates"] else None


def load_all() -> dict:
    out = {}
    for idx in INDICES:
        try:
            obs = load_observed(idx)
        except (FetchError,ValueError) as e:
            logging.warning("CPC %s ölçümü eksik: %s",idx,e)
            obs = []
        try:
            fc = load_forecast(idx)
        except (FetchError,ValueError) as e:
            logging.warning("CPC %s tahmini eksik: %s",idx,e)
            fc = None
        if obs or fc:
            out[idx] = {"observed": obs, "forecast": fc}
    return out
