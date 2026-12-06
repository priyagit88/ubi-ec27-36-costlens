from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def test_health_reports_db_up(monkeypatch):
    monkeypatch.setattr(db, "database_is_up", lambda: True)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "up"}


def test_health_reports_db_down(monkeypatch):
    monkeypatch.setattr(db, "database_is_up", lambda: False)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["database"] == "down"


def test_swagger_docs_available():
    assert client.get("/docs").status_code == 200
