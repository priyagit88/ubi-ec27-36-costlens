"""Data health API on a real PostgreSQL (decisions.md D-042). Needs TEST_DATABASE_URL (throw-away DB)."""

import os
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.auth import create_access_token
from app.db import get_db
from app.main import app
from app.models import DailyTeamCost, DqResult, PipelineRun, User
from app.seed import seed

TEST_URL = os.getenv("TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")

T0 = datetime(2026, 12, 5, 9, 0, tzinfo=UTC)
PERIOD = "2026-09-01_2026-11-29"


def stage(name, status="succeeded", seconds=1.0, summary=None):
    return {"name": name, "status": status, "seconds": seconds, "summary": summary or {}}


def run(run_id, hours, status, stages, error=None):
    return {"run_id": run_id, "period": PERIOD, "providers": "aws,azure", "generate": True, "status": status,
            "started_at": T0 + timedelta(hours=hours), "finished_at": T0 + timedelta(hours=hours, seconds=30),
            "duration_seconds": 30.0, "error": error, "stages": stages}


RUNS = [
    run("run-old-failed", 0, "failed", [stage("generate", "failed"), stage("bronze", "skipped", 0)],
        error="generate: PermissionError"),
    run("run-with-eval", 1, "succeeded", [
        stage("gold", summary={"billed_cost": 100.0}),
        stage("evaluate", summary={"planted": 20, "caught": 18, "recall": 0.9, "precision": 1.0}),
    ]),
    # newest run: publish-only, so no evaluate stage -> detector quality comes from the run before
    run("run-newest", 2, "succeeded", [stage("evaluate", "skipped", 0), stage("publish")]),
]


def check(name, provider, severity, status, failed):
    return {"check_name": name, "provider": provider, "period": PERIOD, "severity": severity,
            "status": status, "failed_rows": failed, "total_rows": 1000, "details": f"{failed} bad rows",
            "run_at": T0 + timedelta(hours=2)}


CHECKS = [
    check("billed_cost_not_null", "aws", "error", "pass", 0),
    check("tag_coverage", "azure", "warning", "warn", 120),
    check("no_duplicate_line_ids", "azure", "error", "fail", 3),
    check("billed_cost_numeric", "azure", "error", "pass", 0),
]


@pytest.fixture(scope="module")
def api():
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(TEST_URL)
    with Session(engine) as session:
        seed(session, "pw")
        session.execute(PipelineRun.__table__.insert(), RUNS)
        session.execute(DqResult.__table__.insert(), CHECKS)
        session.execute(DailyTeamCost.__table__.insert(), [
            {"usage_date": day, "provider": "aws", "team": "payments", "environment": "prod",
             "cost_center": "CC-1001", "service_name": "Amazon EC2", "service_category": "Compute",
             "billed_cost": Decimal(10), "effective_cost": Decimal(9), "line_count": 1, "period": PERIOD}
            for day in (date(2026, 9, 1), date(2026, 11, 29))
        ])
        session.commit()
        users = {u.role: u for u in session.scalars(select(User))
                 if u.role != "team_lead" or u.team_id == "payments"}

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    client = TestClient(app)

    def call(role, path):
        return client.get(path, headers={"Authorization": f"Bearer {create_access_token(users[role])}"})

    yield call
    app.dependency_overrides.clear()
    engine.dispose()
    command.downgrade(cfg, "base")


@pytest.mark.parametrize("path", ["/pipeline/health", "/pipeline/runs", "/pipeline/dq"])
def test_login_required(path):
    assert TestClient(app).get(path).status_code == 401


@pytest.mark.parametrize("role", ["admin", "finops", "team_lead", "viewer"])
def test_every_role_can_read(api, role):
    for path in ("/pipeline/health", "/pipeline/runs", "/pipeline/dq"):
        assert api(role, path).status_code == 200


def test_health_summary(api):
    body = api("viewer", "/pipeline/health").json()
    assert (body["data_first_day"], body["data_last_day"]) == ("2026-09-01", "2026-11-29")
    assert body["latest_run"]["run_id"] == "run-newest"
    assert body["last_success"]["run_id"] == "run-newest"
    assert body["dq"] == {"total": 4, "passed": 2, "warnings": 1, "failed": 1,
                          "run_at": "2026-12-05T11:00:00Z"}


def test_detector_quality_comes_from_the_newest_evaluated_run(api):
    detector = api("finops", "/pipeline/health").json()["detector"]
    assert detector == {"run_id": "run-with-eval", "planted": 20, "caught": 18,
                        "recall": 0.9, "precision": 1.0}


def test_runs_newest_first_with_stages(api):
    runs = api("finops", "/pipeline/runs").json()["items"]
    assert [r["run_id"] for r in runs] == ["run-newest", "run-with-eval", "run-old-failed"]
    failed = runs[2]
    assert failed["status"] == "failed"
    assert failed["error"] == "generate: PermissionError"
    assert failed["providers"] == ["aws", "azure"]
    stages = [(s["name"], s["status"]) for s in failed["stages"]]
    assert stages == [("generate", "failed"), ("bronze", "skipped")]
    assert runs[1]["stages"][0]["summary"] == {"billed_cost": 100.0}


def test_runs_are_paged(api):
    page = api("finops", "/pipeline/runs?limit=1&offset=1").json()
    assert [r["run_id"] for r in page["items"]] == ["run-with-eval"]
    assert (page["total"], page["limit"], page["offset"]) == (3, 1, 1)
    assert api("finops", "/pipeline/runs?offset=5").json()["items"] == []
    for bad in ("limit=0", "limit=501", "offset=-1"):
        assert api("finops", f"/pipeline/runs?{bad}").status_code == 422


def test_dq_failures_first(api):
    checks = api("team_lead", "/pipeline/dq").json()
    assert [(c["check_name"], c["status"]) for c in checks] == [
        ("no_duplicate_line_ids", "fail"),
        ("tag_coverage", "warn"),
        ("billed_cost_not_null", "pass"),     # aws before azure within the passes
        ("billed_cost_numeric", "pass"),
    ]
    assert checks[0]["failed_rows"] == 3 and checks[0]["total_rows"] == 1000
