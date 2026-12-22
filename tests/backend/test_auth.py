import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session

from app.auth import ALGORITHM, create_access_token, decode_access_token, get_current_user, require_roles
from app.core.config import get_settings
from app.db import get_db
from app.main import app
from app.models import User
from app.seed import seed

TEST_URL = os.getenv("TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
PASSWORD = "test-demo-password"


# ---------- tokens (no database) ----------

def test_token_round_trip():
    claims = decode_access_token(create_access_token(User(id=7, role="finops")))
    assert claims["sub"] == "7" and claims["role"] == "finops"
    lifetime = claims["exp"] - claims["iat"]
    assert lifetime == get_settings().jwt_expire_minutes * 60


@pytest.mark.parametrize(
    ("token", "message"),
    [
        (jwt.encode({"sub": "1", "exp": datetime.now(UTC) - timedelta(minutes=1)},
                    get_settings().jwt_secret, algorithm=ALGORITHM), "Session expired"),
        (jwt.encode({"sub": "1", "exp": datetime.now(UTC) + timedelta(minutes=5)},
                    "someone-elses-secret-0123456789-abcdef", algorithm=ALGORITHM), "Invalid token"),
        ("not-a-jwt", "Invalid token"),
    ],
)
def test_bad_tokens_are_rejected(token, message):
    resp = TestClient(app).get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert message in resp.json()["detail"]


def test_me_without_token_is_401():
    resp = TestClient(app).get("/auth/me")
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"] == "Bearer"


def test_require_roles():
    mini = FastAPI()

    finops_or_admin = Annotated[User, Depends(require_roles("admin", "finops"))]

    @mini.get("/finops-only")
    def finops_only(user: finops_or_admin):
        return {"ok": user.email}

    client = TestClient(mini)
    for role, expected in [("finops", 200), ("admin", 200), ("viewer", 403), ("team_lead", 403)]:
        mini.dependency_overrides[get_current_user] = lambda role=role: User(email="x@y", role=role)
        assert client.get("/finops-only").status_code == expected


# ---------- login flow on a real PostgreSQL ----------

@pytest.fixture(scope="module")
def client():
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(TEST_URL)
    with Session(engine) as session:
        seed(session, PASSWORD)

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    yield TestClient(app), engine
    app.dependency_overrides.clear()
    engine.dispose()
    command.downgrade(cfg, "base")


def login(client, email, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


@needs_db
def test_login_and_me(client):
    http, _ = client
    resp = login(http, "lead.payments@costlens.example")
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == get_settings().jwt_expire_minutes * 60
    assert body["user"]["role"] == "team_lead" and body["user"]["team_name"] == "Payments"
    me = http.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json() == body["user"]


@needs_db
def test_email_is_case_insensitive(client):
    http, _ = client
    assert login(http, "  Admin@CostLens.example ").status_code == 200


@needs_db
def test_wrong_password_and_unknown_email_look_the_same(client):
    http, _ = client
    wrong = login(http, "admin@costlens.example", "nope")
    unknown = login(http, "nobody@costlens.example")
    assert wrong.status_code == unknown.status_code == 401
    # Same message; the bodies differ only by their own request_id (decisions.md D-043).
    assert wrong.json()["detail"] == unknown.json()["detail"] == "Invalid email or password"
    assert set(wrong.json()) == set(unknown.json()) == {"detail", "request_id"}


@needs_db
def test_inactive_user_cannot_log_in_or_use_old_token(client):
    http, engine = client
    email = "viewer.checkout@costlens.example"
    token = login(http, email).json()["access_token"]
    with engine.begin() as conn:
        conn.execute(update(User).where(User.email == email).values(is_active=False))
    assert login(http, email).status_code == 401
    assert http.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


# ---------- OAuth2 password flow: POST /auth/token (decisions.md D-045) ----------

def test_docs_advertise_the_oauth2_password_flow():
    schemes = TestClient(app).get("/openapi.json").json()["components"]["securitySchemes"]
    assert schemes == {"OAuth2PasswordBearer": {
        "type": "oauth2", "flows": {"password": {"scopes": {}, "tokenUrl": "/auth/token"}}}}


def test_non_bearer_authorization_is_401():
    resp = TestClient(app).get("/auth/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert resp.status_code == 401 and resp.json()["detail"] == "Not logged in"


@needs_db
def test_token_form_gives_a_working_token(client):
    http, _ = client
    resp = http.post("/auth/token", data={"username": "finops@costlens.example", "password": PASSWORD})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"access_token", "token_type", "expires_in"} and body["token_type"] == "bearer"
    me = http.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["role"] == "finops"


@needs_db
def test_token_form_rejects_a_wrong_password(client):
    http, _ = client
    resp = http.post("/auth/token", data={"username": "finops@costlens.example", "password": "nope"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password"
    assert resp.headers["WWW-Authenticate"] == "Bearer"


@needs_db
def test_token_needs_the_form_not_json(client):
    http, _ = client
    resp = http.post("/auth/token", json={"username": "finops@costlens.example", "password": PASSWORD})
    assert resp.status_code == 422


# ---------- login throttle (no database) ----------

def test_throttle_locks_after_max_failures_and_clears_on_success():
    from app.services.errors import RateLimitedError
    from app.services.throttle import LoginThrottle

    t = LoginThrottle(max_failures=3, window_seconds=60)
    for _ in range(3):
        t.check("a@x.com", "1.1.1.1")
        t.failed("a@x.com", "1.1.1.1")
    with pytest.raises(RateLimitedError) as err:
        t.check("A@x.com", "1.1.1.1")                 # email is case-insensitive
    assert err.value.status_code == 429 and err.value.retry_after >= 1
    t.check("a@x.com", "2.2.2.2")                      # another address is not locked
    t.reset()
    t.failed("a@x.com", "1.1.1.1")
    t.succeeded("a@x.com", "1.1.1.1")
    t.check("a@x.com", "1.1.1.1")


def test_production_refuses_placeholder_secret():
    from app.core.config import Settings

    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret="change-me-short")
    assert Settings(app_env="production", jwt_secret="x" * 40).secret_is_placeholder is False
