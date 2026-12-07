import pytest
from fastapi.testclient import TestClient

from app import db
from app.core.llm import get_llm
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def ai_status(monkeypatch):
    """The real Ollama isn't running in tests: fake its status (default "up"); tests can change it."""
    state = {"value": "up"}
    monkeypatch.setattr(type(get_llm()), "status", lambda self, timeout=2.0: state["value"])
    return state


def test_health_reports_db_up(monkeypatch):
    monkeypatch.setattr(db, "database_is_up", lambda: True)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "up", "ai": "up"}


@pytest.mark.parametrize("state", ["no_model", "down"])
def test_health_reports_ai_status_and_stays_200(monkeypatch, ai_status, state):
    # The app keeps working without the AI: /health stays 200 and just reports it.
    monkeypatch.setattr(db, "database_is_up", lambda: True)
    ai_status["value"] = state
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["ai"] == state


def test_health_reports_db_down(monkeypatch):
    monkeypatch.setattr(db, "database_is_up", lambda: False)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["database"] == "down"


def test_swagger_docs_available():
    assert client.get("/docs").status_code == 200
