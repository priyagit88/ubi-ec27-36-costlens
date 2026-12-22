"""Migration tests on a real PostgreSQL database (decisions.md D-034).

They DROP every table, so they only run against a separate, throw-away database named in
TEST_DATABASE_URL (CI starts one); without it they are skipped and never touch the dev database.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Base

TEST_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
TABLES = {"teams", "users", "budgets", "daily_team_cost", "cost_anomalies", "dq_results", "pipeline_runs",
          "audit_log", "billing_focus",
          "policy_chunks", "resource_usage", "recommendations"}


@pytest.fixture(scope="module")
def alembic_cfg():
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")          # start clean even if an earlier run stopped half-way
    command.upgrade(cfg, "head")
    yield cfg
    command.downgrade(cfg, "base")


@pytest.fixture(scope="module")
def engine(alembic_cfg):
    eng = create_engine(TEST_URL)
    yield eng
    eng.dispose()


def table_names(engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def test_upgrade_creates_all_tables(engine):
    assert table_names(engine) == TABLES


def test_migration_matches_models(engine):
    # Autogenerate compares the live schema with app/models.py: an empty diff means they agree.
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_role_check_constraint(engine):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO teams (id, name, cost_center) VALUES ('t1', 'Team 1', 'CC-T1')"))
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(text("INSERT INTO users (email, full_name, password_hash, role) "
                          "VALUES ('x@example.com', 'X', 'h', 'superuser')"))
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (email, full_name, password_hash, role, team_id) "
                          "VALUES ('lead@example.com', 'Lead', 'h', 'team_lead', 't1')"))
        row = conn.execute(text("SELECT is_active, created_at FROM users")).one()
        assert row.is_active is True and row.created_at is not None
        conn.execute(text("DELETE FROM users"))
        conn.execute(text("DELETE FROM teams"))


@pytest.mark.parametrize("statement", ["UPDATE audit_log SET note = 'edited'", "DELETE FROM audit_log",
                                       "TRUNCATE audit_log"])
def test_audit_log_is_append_only(engine, statement):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (email, full_name, password_hash, role) "
                          "VALUES ('audit@example.com', 'A', 'h', 'admin') ON CONFLICT DO NOTHING"))
        conn.execute(text("INSERT INTO audit_log (user_id, action, entity_type, entity_id, new_value) "
                          "SELECT id, 'anomaly.status_changed', 'anomaly', 'a1', '{\"status\": \"ok\"}' "
                          "FROM users WHERE email = 'audit@example.com'"))
    # The trigger raises, so the change is rolled back and every row is still there.
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as conn:
        conn.execute(text(statement))
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_log WHERE note IS NULL")).scalar() >= 1
        assert conn.execute(text("SELECT count(*) FROM audit_log WHERE note = 'edited'")).scalar() == 0


def test_downgrade_then_upgrade_again(alembic_cfg, engine):
    command.downgrade(alembic_cfg, "base")
    assert table_names(engine) == set()
    command.upgrade(alembic_cfg, "head")
    assert table_names(engine) == TABLES
