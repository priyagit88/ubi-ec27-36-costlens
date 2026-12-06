"""Cost API tests (decisions.md D-039).

Reconciliation (AC-03): for every filter combination below, the API's totals must equal the raw rows summed
independently in Python. Together with tests/pipelines/test_publish.py (database = Gold files) this proves
the dashboard shows exactly what the pipeline computed.
"""

import itertools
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

from app.auth import create_access_token, visible_team
from app.db import get_db
from app.main import app
from app.models import DailyTeamCost, User
from app.seed import seed
from app.services.errors import PermissionDeniedError

TEST_URL = os.getenv("TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"

START = date(2026, 9, 1)


# ---------- role scoping (no database) ----------

@pytest.mark.parametrize("role", ["admin", "finops"])
def test_all_team_roles_see_what_they_ask_for(role):
    user = User(role=role, team_id=None)
    assert visible_team(user, None) is None
    assert visible_team(user, "untagged") == "untagged"


@pytest.mark.parametrize("role", ["team_lead", "viewer"])
def test_team_roles_are_forced_to_their_team(role):
    user = User(role=role, team_id="payments")
    assert visible_team(user, None) == "payments"
    assert visible_team(user, "payments") == "payments"
    with pytest.raises(PermissionDeniedError) as err:  # the API answers 403 (decisions.md D-044)
        visible_team(user, "checkout")
    assert err.value.status_code == 403


def test_costs_need_login():
    assert TestClient(app).get("/costs/summary").status_code == 401


# ---------- API on a real PostgreSQL ----------

def make_rows() -> list[dict]:
    """10 days x 2 providers x 3 teams x 2 environments x 2 categories, with distinct, known costs."""
    rows = []
    combos = itertools.product(range(10), ["aws", "azure"], ["payments", "checkout", "untagged"],
                               ["prod", "dev"], ["Compute", "Storage"])
    for i, (day, provider, team, env, category) in enumerate(combos):
        billed = Decimal(i % 37 + 1) + Decimal("0.125")
        rows.append({
            "usage_date": START + timedelta(days=day), "provider": provider, "team": team,
            "environment": env, "cost_center": "CC-1001", "service_name": f"{provider}-{category}",
            "service_category": category, "billed_cost": billed,
            "effective_cost": billed * Decimal("0.9"), "line_count": 1, "period": "test",
        })
    return rows


ROWS = make_rows()


def expected(measure="billed", **filters) -> float:
    column = "billed_cost" if measure == "billed" else "effective_cost"
    start, end = filters.pop("start", None), filters.pop("end", None)
    total = sum(
        r[column] for r in ROWS
        if all(r[k] == v for k, v in filters.items())
        and (start is None or r["usage_date"] >= start) and (end is None or r["usage_date"] <= end)
    )
    return round(float(total), 2)


@pytest.fixture(scope="module")
def api():
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(TEST_URL)
    with Session(engine) as session:
        seed(session, "pw")
        session.execute(DailyTeamCost.__table__.insert(), ROWS)
        session.commit()
        users = {u.role: u for u in session.scalars(select(User))}

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    client = TestClient(app)

    def get(role: str, path: str, **params):
        token = create_access_token(users[role])
        return client.get(path, params=params, headers={"Authorization": f"Bearer {token}"})

    yield get
    app.dependency_overrides.clear()
    engine.dispose()
    command.downgrade(cfg, "base")


FILTER_CASES = [
    {},
    {"provider": "aws"},
    {"team": "untagged"},
    {"team": "payments", "environment": "prod"},
    {"service_category": "Storage", "provider": "azure"},
    {"start": START + timedelta(days=3), "end": START + timedelta(days=5)},
    {"start": START + timedelta(days=8), "team": "checkout", "measure": "effective"},
]


@needs_db
@pytest.mark.parametrize("filters", FILTER_CASES)
def test_summary_reconciles(api, filters):
    params = {k: str(v) for k, v in filters.items()}
    body = api("finops", "/costs/summary", **params).json()
    measure = filters.get("measure", "billed")
    plain = {k: v for k, v in filters.items() if k != "measure"}
    assert body["total_cost"] == expected(measure, **dict(plain))
    assert body["billed_cost"] == expected("billed", **dict(plain))
    assert body["discount_savings"] == round(body["billed_cost"] - body["effective_cost"], 2)


@needs_db
@pytest.mark.parametrize("group_by", ["team", "provider", "environment", "service_category", "day"])
def test_breakdown_adds_up_to_the_total(api, group_by):
    items = api("admin", "/costs/breakdown", group_by=group_by).json()["items"]
    assert round(sum(i["cost"] for i in items), 2) == pytest.approx(expected(), abs=0.01 * len(items))
    if group_by == "day":
        assert [i["key"] for i in items] == sorted(i["key"] for i in items)
        assert len(items) == 10
    else:
        assert [i["cost"] for i in items] == sorted((i["cost"] for i in items), reverse=True)


@needs_db
def test_breakdown_by_team_matches_each_team(api):
    items = api("finops", "/costs/breakdown", group_by="team").json()["items"]
    assert {i["key"]: i["cost"] for i in items} == {t: expected(team=t) for t in ("payments", "checkout",
                                                                                   "untagged")}


@needs_db
def test_daily_split_by_provider(api):
    items = api("finops", "/costs/breakdown", group_by="day", split_by="provider").json()["items"]
    assert len(items) == 20
    day1_aws = next(i for i in items if i["key"] == str(START) and i["split"] == "aws")
    assert day1_aws["cost"] == expected(provider="aws", start=START, end=START)


@needs_db
def test_team_lead_only_sees_own_team(api):
    assert api("team_lead", "/costs/summary").json()["total_cost"] == expected(team="payments")
    assert api("viewer", "/costs/summary").json()["total_cost"] == expected(team="checkout")
    assert [i["key"] for i in api("team_lead", "/costs/breakdown", group_by="team").json()["items"]] == [
        "payments"]
    forbidden = api("team_lead", "/costs/summary", team="checkout")
    assert forbidden.status_code == 403
    assert api("team_lead", "/costs/filters").json()["teams"] == ["payments"]


@needs_db
def test_filter_options_for_all_teams(api):
    body = api("admin", "/costs/filters").json()
    assert body["teams"] == ["checkout", "payments", "untagged"]
    assert body["providers"] == ["aws", "azure"]
    assert body["first_day"] == str(START) and body["last_day"] == str(START + timedelta(days=9))


@needs_db
def test_empty_range_and_bad_input(api):
    empty = api("finops", "/costs/summary", start="2030-01-01").json()
    assert (empty["total_cost"], empty["days"], empty["daily_average"]) == (0.0, 0, 0.0)
    assert api("finops", "/costs/summary", start="2026-09-05", end="2026-09-01").status_code == 422
    assert api("finops", "/costs/breakdown", group_by="team", split_by="team").status_code == 422
    assert api("finops", "/costs/breakdown", group_by="colour").status_code == 422
