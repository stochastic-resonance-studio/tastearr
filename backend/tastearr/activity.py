"""In-memory ring buffer of recent tastearr.* log records for the Activity UI.

A logging.Handler appends each record to a bounded deque with a monotonic seq;
the UI polls events_since(cursor). Resets on process restart (docker logs is the
durable copy). Never attached to uvicorn's loggers, so HTTP access lines are
excluded.
"""
import logging
import threading
from collections import deque
from datetime import datetime, timezone

_MAX = 500
_lock = threading.Lock()
_events: deque = deque(maxlen=_MAX)
_seq = 0


class RingHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        global _seq
        try:
            msg = record.getMessage()
        except Exception:  # noqa: BLE001 — logging must never raise
            msg = str(record.msg)
        with _lock:
            _seq += 1
            _events.append({
                "seq": _seq,
                "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": msg,
            })


def install(level: int = logging.INFO) -> None:
    """Attach a single RingHandler to the tastearr logger tree (idempotent)."""
    lg = logging.getLogger("tastearr")
    lg.setLevel(level)
    if not any(isinstance(h, RingHandler) for h in lg.handlers):
        lg.addHandler(RingHandler())


def events_since(since: int = 0) -> tuple[list[dict], int]:
    with _lock:
        evts = [e for e in _events if e["seq"] > since]
        return evts, _seq


def _reset_for_tests() -> None:
    global _seq
    with _lock:
        _events.clear()
        _seq = 0
