import pytest
from fastapi.testclient import TestClient

from app import db
from app.core.llm import get_llm
from app.main import app
from app.routers import health as health_router

client = TestClient(app)


@pytest.fixture(autouse=True)
def ai_status(monkeypatch):
    """The real Ollama isn't running in tests: fake its status (default "up"); tests can change it."""
    state = {"value": "up"}
    health_router.ai_check.reset()          # the check caches its answer for a few seconds
    monkeypatch.setattr(type(get_llm()), "status", lambda self, timeout=2.0: state["value"])
    return state


def test_health_reports_db_up(monkeypatch):
    monkeypatch.setattr(db, "database_is_up", lambda: True)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert (body["status"], body["database"], body["ai"]) == ("ok", "up", "up")
    assert body["version"] and body["uptime_seconds"] >= 0 and body["database_ms"] >= 0


@pytest.mark.parametrize("state", ["no_model", "down"])
def test_health_reports_ai_status_and_stays_200(monkeypatch, ai_status, state):
    # The app keeps working without the AI: /health stays 200 and just reports it.
    monkeypatch.setattr(db, "database_is_up", lambda: True)
    ai_status["value"] = state
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["ai"] == state
    assert resp.json()["status"] == "degraded"


def test_health_reports_db_down(monkeypatch):
    monkeypatch.setattr(db, "database_is_up", lambda: False)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert (body["status"], body["database"], body["database_ms"]) == ("down", "down", None)


def test_live_needs_nothing(monkeypatch):
    monkeypatch.setattr(db, "database_is_up", lambda: False)
    assert client.get("/health/live").json() == {"status": "ok"}


def test_ready_follows_the_database_and_ignores_the_ai(monkeypatch, ai_status):
    ai_status["value"] = "down"
    monkeypatch.setattr(db, "database_is_up", lambda: True)
    assert client.get("/health/ready").json() == {"status": "ok", "database": "up"}
    monkeypatch.setattr(db, "database_is_up", lambda: False)
    resp = client.get("/health/ready")
    assert resp.status_code == 503 and resp.json() == {"status": "down", "database": "down"}


def test_a_slow_ai_check_cannot_slow_the_health_check(monkeypatch):
    """The reported bug: with Ollama unreachable /health took 3.8 s and Docker marked the API unhealthy."""
    import time

    monkeypatch.setattr(db, "database_is_up", lambda: True)
    monkeypatch.setattr(type(get_llm()), "status", lambda self, timeout=2.0: time.sleep(1.0) or "up")
    monkeypatch.setattr(health_router.ai_check, "wait", 0.1)
    health_router.ai_check.reset()
    start = time.perf_counter()
    body = client.get("/health").json()
    assert time.perf_counter() - start < 0.6
    assert (body["ai"], body["status"]) == ("down", "degraded")


def test_the_ai_answer_is_cached_briefly(monkeypatch, ai_status):
    monkeypatch.setattr(db, "database_is_up", lambda: True)
    assert client.get("/health").json()["ai"] == "up"
    ai_status["value"] = "down"
    assert client.get("/health").json()["ai"] == "up"      # still the cached answer
    health_router.ai_check.reset()
    assert client.get("/health").json()["ai"] == "down"


def test_swagger_docs_available():
    assert client.get("/docs").status_code == 200
