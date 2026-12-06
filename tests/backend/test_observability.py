"""Request IDs, request logging and error bodies (decisions.md D-043). No database needed."""

import json
import logging
import uuid

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from app.core.observability import REQUEST_ID_HEADER, JsonFormatter, install_request_handling
from app.main import app as real_app
from app.services.errors import AuthenticationError, NotFoundError, PermissionDeniedError


def build_app() -> FastAPI:
    test_app = FastAPI()
    install_request_handling(test_app)

    @test_app.get("/ok")
    def ok(request: Request):
        request.state.user_id = 7  # what get_current_user does for logged-in calls
        logging.getLogger("app.test").info("inside the endpoint")
        return {"ok": True}

    @test_app.get("/missing")
    def missing():
        raise HTTPException(404, detail="Thing not found")

    @test_app.get("/number/{n}")
    def number(n: int):
        return {"n": n}

    @test_app.get("/boom")
    def boom():
        raise RuntimeError("database password is hunter2")  # must never reach the client

    @test_app.get("/health")
    def health():
        return {"status": "ok"}

    # Errors from the service layer (decisions.md D-044)
    @test_app.get("/service/{kind}")
    def service(kind: str):
        errors = {"missing": NotFoundError, "denied": PermissionDeniedError, "login": AuthenticationError}
        raise errors[kind](f"service says {kind}")

    return test_app


@pytest.fixture
def client():
    return TestClient(build_app())


def is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False


def test_every_response_gets_a_new_request_id(client):
    first = client.get("/ok").headers[REQUEST_ID_HEADER]
    second = client.get("/ok").headers[REQUEST_ID_HEADER]
    assert is_uuid(first) and is_uuid(second) and first != second


def test_a_safe_incoming_request_id_is_reused(client):
    response = client.get("/ok", headers={REQUEST_ID_HEADER: "frontend-abc-123"})
    assert response.headers[REQUEST_ID_HEADER] == "frontend-abc-123"


@pytest.mark.parametrize("bad", ["has space", "x" * 65, "semi;colon", "new\tline"])
def test_an_unsafe_incoming_request_id_is_replaced(client, bad):
    response = client.get("/ok", headers={REQUEST_ID_HEADER: bad})
    assert is_uuid(response.headers[REQUEST_ID_HEADER])


def test_http_errors_keep_detail_and_add_the_request_id(client):
    response = client.get("/missing", headers={REQUEST_ID_HEADER: "req-404"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Thing not found", "request_id": "req-404"}
    assert response.headers[REQUEST_ID_HEADER] == "req-404"


def test_unknown_route_is_404_with_request_id(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert response.json()["request_id"] == response.headers[REQUEST_ID_HEADER]


def test_validation_errors_add_the_request_id(client):
    response = client.get("/number/abc")
    body = response.json()
    assert response.status_code == 422
    assert body["detail"][0]["loc"] == ["path", "n"]
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]


def test_crash_returns_500_without_internals_and_logs_the_traceback(client, caplog):
    with caplog.at_level(logging.INFO):
        response = client.get("/boom", headers={REQUEST_ID_HEADER: "req-boom"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error", "request_id": "req-boom"}
    assert "hunter2" not in response.text
    crash = next(r for r in caplog.records if r.getMessage() == "unhandled error")
    assert crash.levelno == logging.ERROR and crash.exc_info is not None
    request_line = next(r for r in caplog.records if r.getMessage() == "GET /boom 500")
    assert request_line.levelno == logging.ERROR


def test_one_log_line_per_request_with_fields(client, caplog):
    with caplog.at_level(logging.INFO):
        client.get("/ok", headers={REQUEST_ID_HEADER: "req-ok"})
    line = next(r for r in caplog.records if r.name == "app.request")
    assert line.getMessage() == "GET /ok 200"
    assert (line.method, line.path, line.status, line.user_id) == ("GET", "/ok", 200, 7)
    assert line.duration_ms >= 0
    assert line.levelno == logging.INFO


def test_log_lines_inside_the_request_carry_its_id(client, caplog):
    with caplog.at_level(logging.INFO):
        client.get("/ok", headers={REQUEST_ID_HEADER: "req-inside"})
    inside = next(r for r in caplog.records if r.getMessage() == "inside the endpoint")
    assert json.loads(JsonFormatter().format(inside))["request_id"] == "req-inside"


def test_client_errors_are_warnings_and_health_is_debug(client, caplog):
    with caplog.at_level(logging.DEBUG):
        client.get("/missing")
        client.get("/health")
    levels = {r.getMessage(): r.levelno for r in caplog.records if r.name == "app.request"}
    assert levels["GET /missing 404"] == logging.WARNING
    assert levels["GET /health 200"] == logging.DEBUG


def test_json_formatter_writes_one_json_object():
    record = logging.LogRecord("app.request", logging.WARNING, __file__, 1, "GET /x 404", None, None)
    record.status, record.path, record.request_id = 404, "/x", "req-1"
    line = json.loads(JsonFormatter().format(record))
    assert line["level"] == "WARNING" and line["logger"] == "app.request"
    assert line["message"] == "GET /x 404" and line["status"] == 404 and line["request_id"] == "req-1"
    assert line["time"].endswith("+00:00")


def test_real_app_errors_carry_the_request_id():
    response = TestClient(real_app).get("/auth/me", headers={REQUEST_ID_HEADER: "req-real"})
    assert response.status_code == 401
    assert response.json() == {"detail": "Not logged in", "request_id": "req-real"}
    assert response.headers["WWW-Authenticate"] == "Bearer"  # the 401's own header is kept


def test_real_app_exposes_the_header_to_the_browser():
    response = TestClient(real_app).get(
        "/auth/me", headers={"Origin": "http://localhost:5173", REQUEST_ID_HEADER: "req-cors"}
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert REQUEST_ID_HEADER.lower() in response.headers["access-control-expose-headers"].lower()


@pytest.mark.parametrize(("kind", "status"), [("missing", 404), ("denied", 403), ("login", 401)])
def test_service_errors_become_http_errors(client, kind, status):
    response = client.get(f"/service/{kind}", headers={REQUEST_ID_HEADER: "req-svc"})
    assert response.status_code == status
    assert response.json() == {"detail": f"service says {kind}", "request_id": "req-svc"}
    # a 401 tells the client which auth scheme to use, like FastAPI's own 401s
    assert ("www-authenticate" in response.headers) == (status == 401)
