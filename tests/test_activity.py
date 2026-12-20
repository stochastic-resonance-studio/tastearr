import logging
from fastapi.testclient import TestClient
from tastearr import activity
from tastearr.main import app


def test_ring_handler_captures_and_events_since():
    activity._reset_for_tests()
    activity.install()
    log = logging.getLogger("tastearr.pipeline")
    log.info("hello one")
    log.warning("hello two")
    evts, max_seq = activity.events_since(0)
    msgs = [e["message"] for e in evts]
    assert "hello one" in msgs and "hello two" in msgs
    assert max_seq >= 2
    assert all(set(e) == {"seq", "ts", "level", "logger", "message"} for e in evts)
    # cursor: nothing newer than the max
    newer, _ = activity.events_since(max_seq)
    assert newer == []


def test_install_is_idempotent():
    activity.install()
    activity.install()
    lg = logging.getLogger("tastearr")
    assert sum(isinstance(h, activity.RingHandler) for h in lg.handlers) == 1


def test_buffer_caps_at_maxlen():
    activity._reset_for_tests()
    activity.install()
    log = logging.getLogger("tastearr.runner")
    for i in range(activity._MAX + 50):
        log.info("m%d", i)
    evts, _ = activity.events_since(0)
    assert len(evts) == activity._MAX


def test_activity_endpoint_returns_since():
    activity._reset_for_tests()
    activity.install()
    logging.getLogger("tastearr.pipeline").info("event A")
    c = TestClient(app)
    body = c.get("/api/activity").json()
    assert body["max_seq"] >= 1
    assert any(e["message"] == "event A" for e in body["events"])
    assert c.get(f"/api/activity?since={body['max_seq']}").json()["events"] == []
