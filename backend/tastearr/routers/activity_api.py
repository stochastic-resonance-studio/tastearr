import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends
from sqlmodel import Session

from tastearr.auth import require_auth
from tastearr.config import get_settings
from tastearr.db import get_session
from tastearr.settings_service import get_config
from tastearr import activity

router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


@router.get("/activity")
def get_activity(since: int = 0):
    events, max_seq = activity.events_since(since)
    return {"events": events, "max_seq": max_seq}


_UPSTREAM_CACHE = {"ts": 0.0, "data": None}
_UPSTREAM_TTL = 15.0


def _check(url: str, timeout: float = 5.0, headers: dict | None = None) -> dict:
    t = time.monotonic()
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as c:
            r = c.get(url)
        return {"ok": r.status_code < 500, "latency_ms": int((time.monotonic() - t) * 1000),
                "detail": f"HTTP {r.status_code}"}
    except Exception as e:  # noqa: BLE001 — any failure is an unreachable upstream
        return {"ok": False, "latency_ms": int((time.monotonic() - t) * 1000),
                "detail": type(e).__name__}


@router.get("/health/upstreams")
def upstreams(session: Session = Depends(get_session), force: bool = False):
    now = time.monotonic()
    if not force and _UPSTREAM_CACHE["data"] is not None and now - _UPSTREAM_CACHE["ts"] < _UPSTREAM_TTL:
        return _UPSTREAM_CACHE["data"]
    cfg = get_config(session)
    fs = (cfg.get("flaresolverr_url") or "").rstrip("/")
    lidarr = (cfg.get("lidarr_url") or "").rstrip("/")
    # MusicBrainz requires a descriptive User-Agent; a UA-less probe can get a
    # 503 and falsely report a healthy MB as down.
    mb_ua = {"User-Agent": f"Tastearr/1.0 ({get_settings().musicbrainz_contact})"}
    not_configured = {"ok": False, "latency_ms": 0, "detail": "not configured"}
    checks = {
        "musicbrainz": _check("https://musicbrainz.org/ws/2/artist/?query=a&fmt=json&limit=1", headers=mb_ua),
        "flaresolverr": _check(f"{fs}/") if fs else dict(not_configured),
        "lidarr": _check(f"{lidarr}/ping") if lidarr else dict(not_configured),
    }
    data = {"checked_at": datetime.now(timezone.utc).isoformat(), "upstreams": checks}
    _UPSTREAM_CACHE.update(ts=now, data=data)
    return data
