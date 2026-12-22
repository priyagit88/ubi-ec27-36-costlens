"""Budgets + untagged cost API on a real PostgreSQL (decisions.md D-041). Needs TEST_DATABASE_URL.

Test data, 1 Sep - 29 Nov 2026 (the 29th is a Sunday):
  payments  400 per weekday, 200 per weekend day  (budget 11,000 / month)
  checkout  360 every day                          (budget 10,500 / month)
  untagged   50 every day                          (no budget)
"""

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
from app.models import DailyTeamCost, User
from app.seed import seed

TEST_URL = os.getenv("TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")

FIRST, LAST = date(2026, 9, 1), date(2026, 11, 29)


def cost_rows():
    rows = []
    for d in range((LAST - FIRST).days + 1):
        day = FIRST + timedelta(days=d)
        weekend = day.weekday() >= 5
        for team, provider, cost in [("payments", "aws", 200 if weekend else 400),
                                     ("checkout", "azure", 360), ("untagged", "aws", 50)]:
            rows.append({"usage_date": day, "provider": provider, "team": team, "environment": "prod",
                         "cost_center": "CC-1001", "service_name": f"{team}-svc",
                         "service_category": "Compute",
                         "billed_cost": Decimal(cost), "effective_cost": Decimal(cost) * Decimal("0.9"),
                         "line_count": 1, "period": "test"})
    return rows


@pytest.fixture(scope="module")
def api():
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(TEST_URL)
    with Session(engine) as session:
        seed(session, "pw")
        session.execute(DailyTeamCost.__table__.insert(), cost_rows())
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


def by_team(body):
    return {row["team"]: row for row in body["teams"]}


def test_login_required():
    client = TestClient(app)
    assert client.get("/budgets/overview").status_code == 401
    assert client.get("/costs/untagged").status_code == 401


def test_default_month_is_the_month_of_the_latest_data(api):
    body = api("finops", "/budgets/overview").json()
    assert body["as_of"] == "2026-11-29"
    assert body["month"] == "2026-11-01"
    assert body["months"] == ["2026-09-01", "2026-10-01", "2026-11-01", "2026-12-01"]
    assert (body["days_in_month"], body["days_with_data"]) == (30, 29)
    assert "28 days" in body["method"]


def test_november_actual_forecast_and_status(api):
    teams = by_team(api("finops", "/budgets/overview").json())
    assert set(teams) == {"payments", "checkout", "search", "data-platform", "ml-platform", "web-frontend"}
    assert "untagged" not in teams
    # payments: 20 weekdays x 400 + 9 weekend days x 200; Nov 30 is a Monday -> +400
    assert teams["payments"]["actual"] == 9800
    assert teams["payments"]["forecast"] == 10200
    assert teams["payments"]["forecast_pct"] == pytest.approx(10200 / 11000, abs=1e-4)
    assert teams["payments"]["status"] == "at_risk"
    # checkout: 29 x 360, + 360 for the 30th -> above the 10,500 budget
    assert (teams["checkout"]["actual"], teams["checkout"]["forecast"]) == (10440, 10800)
    assert teams["checkout"]["status"] == "over"
    assert teams["search"] == {"team": "search", "budget": 13000, "actual": 0, "forecast": 0,
                               "forecast_pct": 0, "status": "on_track"}


def test_teams_are_sorted_most_at_risk_first(api):
    teams = [row["team"] for row in api("finops", "/budgets/overview").json()["teams"]]
    assert teams[:2] == ["checkout", "payments"]


def test_totals_add_up(api):
    body = api("finops", "/budgets/overview").json()
    assert body["budget"] == 79000
    assert body["actual"] == 9800 + 10440
    assert body["forecast"] == 10200 + 10800
    assert body["status"] == "on_track"  # other teams have no spend in the test data


def test_future_month_is_fully_forecast(api):
    body = api("finops", "/budgets/overview?month=2026-12-01").json()
    teams = by_team(body)
    assert body["days_with_data"] == 0
    assert teams["payments"]["actual"] == 0
    assert teams["payments"]["forecast"] == 23 * 400 + 8 * 200  # December: 23 weekdays, 8 weekend days
    assert teams["checkout"]["forecast"] == 31 * 360


def test_history_marks_complete_months(api):
    history = {h["month"]: h for h in api("finops", "/budgets/overview").json()["history"]}
    sept = history["2026-09-01"]
    assert sept["complete"] is True
    assert sept["actual"] == sept["forecast"] == (22 * 400 + 8 * 200) + 30 * 360
    assert history["2026-11-01"]["complete"] is False
    assert history["2026-12-01"]["actual"] == 0


def test_any_day_selects_its_month(api):
    assert api("finops", "/budgets/overview?month=2026-10-17").json()["month"] == "2026-10-01"


def test_month_without_budget_is_404(api):
    assert api("finops", "/budgets/overview?month=2027-01-01").status_code == 404


def test_team_roles_only_see_their_own_team(api):
    lead = api("team_lead", "/budgets/overview").json()
    assert [row["team"] for row in lead["teams"]] == ["payments"]
    assert lead["budget"] == 11000 and lead["forecast"] == 10200 and lead["status"] == "at_risk"
    viewer = api("viewer", "/budgets/overview").json()
    assert [row["team"] for row in viewer["teams"]] == ["checkout"]
    assert viewer["status"] == "over"


def test_untagged_report(api):
    body = api("finops", "/costs/untagged").json()
    sept = body["months"][0]
    assert sept["month"] == "2026-09-01"
    assert sept["untagged_cost"] == 30 * 50
    assert sept["total_cost"] == (22 * 400 + 8 * 200) + 30 * 360 + 30 * 50
    assert sept["share"] == pytest.approx(sept["untagged_cost"] / sept["total_cost"], abs=1e-4)
    assert body["untagged_cost"] == 90 * 50
    assert body["top_services"] == [{"service_name": "untagged-svc", "provider": "aws", "cost": 4500}]
    assert api("admin", "/costs/untagged").status_code == 200


@pytest.mark.parametrize("role", ["team_lead", "viewer"])
def test_untagged_is_admin_and_finops_only(api, role):
    assert api(role, "/costs/untagged").status_code == 403
