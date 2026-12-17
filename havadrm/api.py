"""FastAPI uygulaması: /api/report JSON + statik gösterge paneli."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .report import build_report_json

WEB = Path(__file__).parent / "web"
app = FastAPI(title="havadrm — İstanbul kar potansiyeli")

_lock = threading.Lock()
_cache: dict = {"t": 0.0, "data": None}
TTL = 1800


@app.get("/api/report")
def report(refresh: bool = False) -> dict:
    with _lock:
        if refresh or _cache["data"] is None or time.time() - _cache["t"] > TTL:
            _cache["data"] = build_report_json()
            _cache["t"] = time.time()
        return _cache["data"]


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


app.mount("/static", StaticFiles(directory=WEB), name="static")
