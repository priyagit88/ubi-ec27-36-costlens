import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app import seed as seed_module
from app.core.config import Settings
from app.models import Budget, Team, User
from app.security import hash_password, verify_password
from app.seed import BUDGET_MONTHS, DEMO_USERS, MONTHLY_BUDGET, TEAMS, seed
from pipelines.generator.catalog import COST_CENTERS
from pipelines.generator.catalog import TEAMS as PIPELINE_TEAMS

TEST_URL = os.getenv("TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set (throw-away Postgres)")
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"


# ---------- no database needed ----------

def test_seed_teams_match_the_data_generator():
    # The dashboard joins budgets (seeded) with costs (pipeline) by team id, so they must agree.
    assert {t["id"]: t["cost_center"] for t in TEAMS} == COST_CENTERS
    assert set(MONTHLY_BUDGET) == set(PIPELINE_TEAMS)


def test_demo_users_cover_every_role_with_safe_emails():
    assert {u["role"] for u in DEMO_USERS} == {"admin", "finops", "team_lead", "viewer"}
    assert all(u["email"].endswith("@costlens.example") for u in DEMO_USERS)
    team_ids = {t["id"] for t in TEAMS}
    assert all(u["team_id"] in team_ids for u in DEMO_USERS if u["role"] in ("team_lead", "viewer"))


def test_password_hashing():
    hashed = hash_password("s3cret")
    assert hashed.startswith("$argon2") and "s3cret" not in hashed
    assert verify_password("s3cret", hashed)
    assert not verify_password("wrong", hashed)
    assert hash_password("s3cret") != hashed        # salted: same password, different hash


def test_main_does_nothing_when_seeding_is_off(monkeypatch, caplog):
    monkeypatch.setattr(seed_module, "get_settings", lambda: Settings(seed_demo_data=False))
    monkeypatch.setattr(seed_module, "SessionLocal", lambda: pytest.fail("must not open a DB session"))
    with caplog.at_level("INFO"):
        seed_module.main()
    assert "SEED_DEMO_DATA is off" in caplog.text


# ---------- real PostgreSQL (throw-away test database) ----------

@pytest.fixture(scope="module")
def engine():
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    eng = create_engine(TEST_URL)
    yield eng
    eng.dispose()
    command.downgrade(cfg, "base")


def counts(session: Session) -> tuple[int, int, int]:
    return tuple(session.scalar(select(func.count()).select_from(m)) for m in (Team, Budget, User))


@needs_db
def test_seed_is_idempotent(engine):
    with Session(engine) as session:
        seed(session, "first-password")
        seed(session, "first-password")
        assert counts(session) == (6, 24, len(DEMO_USERS))
        assert len(BUDGET_MONTHS) * len(MONTHLY_BUDGET) == 24
        lead = session.scalars(select(User).where(User.email == "lead.payments@costlens.example")).one()
        assert (lead.role, lead.team_id, lead.is_active) == ("team_lead", "payments", True)
        assert verify_password("first-password", lead.password_hash)


@needs_db
def test_seed_updates_changed_values(engine):
    with Session(engine) as session:
        seed(session, "first-password")
        session.execute(Budget.__table__.update().values(amount=1))      # someone edited budgets
        seed(session, "new-password")
        assert counts(session) == (6, 24, len(DEMO_USERS))
        amounts = set(session.scalars(select(Budget.amount)))
        assert amounts == set(MONTHLY_BUDGET.values())
        admin = session.scalars(select(User).where(User.email == "admin@costlens.example")).one()
        assert verify_password("new-password", admin.password_hash)


@needs_db
def test_empty_password_skips_users(engine):
    with engine.begin() as conn:
        conn.execute(User.__table__.delete())
    with Session(engine) as session:
        seed(session, "")
        assert counts(session) == (6, 24, 0)
