"""Anomalies API on a real PostgreSQL (decisions.md D-040). Needs TEST_DATABASE_URL (throw-away DB)."""

import os
from datetime import date, timedelta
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
from app.models import CostAnomaly, DailyTeamCost, User
from app.seed import seed

TEST_URL = os.getenv("TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")

START = date(2026, 9, 1)
SPIKE_DAY = START + timedelta(days=20)


def anomaly(anomaly_id, team, provider, day, severity, z):
    return {
        "anomaly_id": anomaly_id, "usage_date": day, "day_type": "weekday", "provider": provider,
        "team": team, "environment": "prod", "cost_center": "CC-1001", "service_name": "Amazon EC2",
        "service_category": "Compute", "actual_cost": Decimal("400"), "expected_cost": Decimal("100"),
        "baseline_std": Decimal("5"), "cost_delta": Decimal("300"), "z_score": Decimal(z),
        "severity": severity, "period": "test",
    }


ANOMALIES = [
    anomaly("anom-payments1", "payments", "aws", SPIKE_DAY, "critical", "60"),
    anomaly("anom-checkout1", "checkout", "azure", SPIKE_DAY - timedelta(days=5), "high", "7"),
    anomaly("anom-untagged1", "untagged", "aws", SPIKE_DAY + timedelta(days=3), "medium", "3.5"),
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
        # 60 days of the payments EC2 series (100/day, 400 on the spike day) for the detail chart
        session.execute(DailyTeamCost.__table__.insert(), [
            {"usage_date": START + timedelta(days=i), "provider": "aws", "team": "payments",
             "environment": "prod", "cost_center": "CC-1001", "service_name": "Amazon EC2",
             "service_category": "Compute", "billed_cost": Decimal(400 if i == 20 else 100),
             "effective_cost": Decimal(90), "line_count": 1, "period": "test"}
            for i in range(60)
        ])
        session.execute(CostAnomaly.__table__.insert(), ANOMALIES)
        session.commit()
        users = {u.role: u for u in session.scalars(select(User))
                 if u.role != "team_lead" or u.team_id == "payments"}

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    client = TestClient(app)

    def call(role, method, path, **kwargs):
        headers = {"Authorization": f"Bearer {create_access_token(users[role])}"}
        return client.request(method, path, headers=headers, **kwargs)

    yield call
    app.dependency_overrides.clear()
    engine.dispose()
    command.downgrade(cfg, "base")


def ids(response):
    return [a["anomaly_id"] for a in response.json()["items"]]


def test_login_required():
    assert TestClient(app).get("/anomalies").status_code == 401


def test_list_newest_first_with_status_open(api):
    resp = api("finops", "GET", "/anomalies")
    assert ids(resp) == ["anom-untagged1", "anom-payments1", "anom-checkout1"]
    first = resp.json()["items"][1]
    assert first["status"] == "open" and first["status_updated_by"] is None
    assert (first["actual_cost"], first["expected_cost"], first["z_score"]) == (400.0, 100.0, 60.0)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"severity": "critical"}, ["anom-payments1"]),
        ({"provider": "azure"}, ["anom-checkout1"]),
        ({"team": "untagged"}, ["anom-untagged1"]),
        ({"start": str(SPIKE_DAY), "end": str(SPIKE_DAY)}, ["anom-payments1"]),
        ({"status": "resolved"}, []),
    ],
)
def test_filters(api, params, expected):
    assert ids(api("admin", "GET", "/anomalies", params=params)) == expected


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("ec2", ["anom-untagged1", "anom-payments1", "anom-checkout1"]),   # service name, any case
        ("CHECKOUT", ["anom-checkout1"]),                                   # team
        ("anom-untagged", ["anom-untagged1"]),                              # id
        ("50%", []),                                                        # % is literal, not a wildcard
        ("  ", ["anom-untagged1", "anom-payments1", "anom-checkout1"]),     # blank = no search
    ],
)
def test_search(api, q, expected):
    assert ids(api("admin", "GET", "/anomalies", params={"q": q})) == expected


def test_paging_and_status_counts(api):
    body = api("finops", "GET", "/anomalies", params={"limit": 2, "offset": 1}).json()
    assert [a["anomaly_id"] for a in body["items"]] == ["anom-payments1", "anom-checkout1"]
    assert (body["total"], body["limit"], body["offset"]) == (3, 2, 1)
    # Counted over all 3 matches, not only this page.
    assert body["status_counts"] == {"open": 3, "acknowledged": 0, "resolved": 0}
    assert api("finops", "GET", "/anomalies", params={"limit": 501}).status_code == 422
    assert api("finops", "GET", "/anomalies", params={"q": "x" * 101}).status_code == 422


def test_team_roles_only_see_their_team(api):
    assert ids(api("team_lead", "GET", "/anomalies")) == ["anom-payments1"]
    assert ids(api("viewer", "GET", "/anomalies")) == ["anom-checkout1"]
    assert api("viewer", "GET", "/anomalies", params={"team": "payments"}).status_code == 403
    assert api("viewer", "GET", "/anomalies/anom-payments1").status_code == 404


def test_detail_has_the_surrounding_series(api):
    body = api("team_lead", "GET", "/anomalies/anom-payments1").json()
    days = [p["day"] for p in body["series"]]
    assert len(days) == 29                               # 14 days before + the day + 14 after
    assert days[0] == str(SPIKE_DAY - timedelta(days=14)) and days[-1] == str(SPIKE_DAY + timedelta(days=14))
    assert next(p["cost"] for p in body["series"] if p["day"] == str(SPIKE_DAY)) == 400.0
    assert api("finops", "GET", "/anomalies/anom-nope").status_code == 404


def test_status_workflow_and_permissions(api):
    resp = api("team_lead", "PATCH", "/anomalies/anom-payments1",
               json={"status": "acknowledged", "note": "  nightly batch moved  "})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "acknowledged"
    assert body["note"] == "nightly batch moved"
    assert body["status_updated_by"] == "Pat Lead"
    assert body["status_updated_at"] is not None
    assert ids(api("finops", "GET", "/anomalies", params={"status": "acknowledged"})) == ["anom-payments1"]

    resolved = api("finops", "PATCH", "/anomalies/anom-checkout1", json={"status": "resolved", "note": " "})
    assert (resolved.json()["status"], resolved.json()["note"]) == ("resolved", None)

    assert api("team_lead", "PATCH", "/anomalies/anom-checkout1", json={"status": "open"}).status_code == 404
    assert api("viewer", "PATCH", "/anomalies/anom-checkout1", json={"status": "open"}).status_code == 403
    assert api("finops", "PATCH", "/anomalies/anom-checkout1", json={"status": "closed"}).status_code == 422
    too_long = {"status": "open", "note": "x" * 501}
    assert api("finops", "PATCH", "/anomalies/anom-checkout1", json=too_long).status_code == 422


# The tests below run after test_status_workflow_and_permissions (file order) and use the changes it made:
# team_lead acknowledged anom-payments1, finops resolved anom-checkout1; the refused calls wrote nothing.

def test_every_status_change_is_audited(api):
    entries = api("admin", "GET", "/audit").json()["items"]
    assert [(e["entity_id"], e["user_role"]) for e in entries] == [("anom-checkout1", "finops"),
                                                                   ("anom-payments1", "team_lead")]
    lead = entries[1]
    assert lead["action"] == "anomaly.status_changed" and lead["entity_type"] == "anomaly"
    assert (lead["old_value"], lead["new_value"]) == ({"status": "open"}, {"status": "acknowledged"})
    assert (lead["note"], lead["user_name"]) == ("nightly batch moved", "Pat Lead")
    assert lead["created_at"] is not None


def test_detail_shows_the_history(api):
    api("team_lead", "PATCH", "/anomalies/anom-payments1", json={"status": "resolved"})
    history = api("team_lead", "GET", "/anomalies/anom-payments1").json()["history"]
    assert [(h["old_value"]["status"], h["new_value"]["status"]) for h in history] == [
        ("acknowledged", "resolved"), ("open", "acknowledged")]           # newest first
    assert api("finops", "GET", "/anomalies/anom-untagged1").json()["history"] == []


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"entity_id": "anom-checkout1"}, ["anom-checkout1"]),
        ({"action": "recommendation.approved"}, []),
        ({"start": "2000-01-01", "end": "2000-12-31"}, []),
        ({"limit": 1}, ["anom-payments1"]),
        ({"limit": 1, "offset": 2}, ["anom-payments1"]),     # newest first: payments, checkout, payments
    ],
)
def test_audit_filters(api, params, expected):
    page = api("finops", "GET", "/audit", params=params).json()
    assert [e["entity_id"] for e in page["items"]] == expected


def test_audit_list_is_for_admin_and_finops_only(api):
    assert api("team_lead", "GET", "/audit").status_code == 403
    assert api("viewer", "GET", "/audit").status_code == 403
    assert api("finops", "GET", "/audit", params={"limit": 0}).status_code == 422
    # Read-only API: no way to change or delete an entry.
    assert api("admin", "DELETE", "/audit").status_code == 405


# ---------- FR-S02 Slack-style notification preview ----------

def test_notification_preview_is_slack_block_kit(api):
    body = api("finops", "GET", "/anomalies/anom-payments1/notification").json()
    assert body["channel"] == "#finops-payments"
    assert "Critical cost anomaly" in body["text"] and "$400.00" in body["text"]
    kinds = [b["type"] for b in body["blocks"]]
    assert kinds[0] == "header" and kinds[-2:] == ["actions", "context"]
    fields = {f["text"].split("\n")[0]: f["text"].split("\n")[1] for f in body["blocks"][1]["fields"]}
    assert fields["*Actual*"] == "$400.00" and fields["*Expected*"] == "$100.00 (+300%)"
    assert body["blocks"][-2]["elements"][0]["url"].endswith("/anomalies?id=anom-payments1")


def test_notification_preview_follows_visibility(api):
    assert api("team_lead", "GET", "/anomalies/anom-payments1/notification").status_code == 200
    assert api("viewer", "GET", "/anomalies/anom-payments1/notification").status_code == 404
    assert api("finops", "GET", "/anomalies/nope/notification").status_code == 404
