"""Demo data: teams, monthly budgets and one user per role (decisions.md D-036).

Runs at backend startup after the migrations when SEED_DEMO_DATA=true:
    python -m app.seed
Idempotent: rows are inserted, or updated if they already exist, so restarts never create duplicates.
All data is synthetic; emails use the reserved `.example` domain, which can never be a real address.
"""

import logging
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.observability import setup_logging
from app.db import SessionLocal
from app.models import Budget, Team, User
from app.security import hash_password, verify_password

log = logging.getLogger("app.seed")

# Same teams and cost centres as the data generator (pipelines/generator/catalog.py).
TEAMS = [
    {"id": "payments", "name": "Payments", "cost_center": "CC-1001"},
    {"id": "checkout", "name": "Checkout", "cost_center": "CC-1002"},
    {"id": "search", "name": "Search", "cost_center": "CC-1003"},
    {"id": "data-platform", "name": "Data Platform", "cost_center": "CC-1004"},
    {"id": "ml-platform", "name": "ML Platform", "cost_center": "CC-1005"},
    {"id": "web-frontend", "name": "Web Frontend", "cost_center": "CC-1006"},
]

# Monthly budget per team (USD). Chosen against the real monthly spend so the dashboard shows a mix:
# search and ml-platform run over budget, checkout is about on budget, the rest are under.
MONTHLY_BUDGET = {
    "payments": Decimal("11000"),       # spends ~10.4k
    "checkout": Decimal("10500"),       # ~10.6k
    "search": Decimal("13000"),         # ~13.5k
    "data-platform": Decimal("18500"),  # ~17.6k
    "ml-platform": Decimal("19000"),    # ~19.7k
    "web-frontend": Decimal("7000"),    # ~6.7k
}
BUDGET_MONTHS = [date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)]

DEMO_USERS = [
    {"email": "admin@costlens.example", "full_name": "Ada Admin", "role": "admin", "team_id": None},
    {"email": "finops@costlens.example", "full_name": "Fin Ops", "role": "finops", "team_id": None},
    {"email": "lead.payments@costlens.example", "full_name": "Pat Lead", "role": "team_lead",
     "team_id": "payments"},
    # One lead per other team: only a team's own lead can approve its recommendations.
    *[{"email": f"lead.{t['id']}@costlens.example", "full_name": f"{t['name']} Lead", "role": "team_lead",
       "team_id": t["id"]} for t in TEAMS if t["id"] != "payments"],
    {"email": "viewer.checkout@costlens.example", "full_name": "Vic Viewer", "role": "viewer",
     "team_id": "checkout"},
]


def seed_teams(session: Session) -> None:
    stmt = insert(Team).values(TEAMS)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Team.id],
        set_={"name": stmt.excluded.name, "cost_center": stmt.excluded.cost_center},
    )
    session.execute(stmt)


def seed_budgets(session: Session) -> None:
    rows = [
        {"team_id": team, "month": month, "amount": amount}
        for team, amount in MONTHLY_BUDGET.items()
        for month in BUDGET_MONTHS
    ]
    stmt = insert(Budget).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_budgets_team_month", set_={"amount": stmt.excluded.amount}
    )
    session.execute(stmt)


def seed_users(session: Session, password: str) -> None:
    for spec in DEMO_USERS:
        user = session.scalars(select(User).where(User.email == spec["email"])).one_or_none()
        if user is None:
            session.add(User(**spec, password_hash=hash_password(password)))
            continue
        user.full_name, user.role, user.team_id = spec["full_name"], spec["role"], spec["team_id"]
        # Argon2 hashes are salted (different every time), so only re-hash when the password changed.
        if not verify_password(password, user.password_hash):
            user.password_hash = hash_password(password)


def seed(session: Session, password: str) -> None:
    """Insert or update all demo data in one transaction."""
    seed_teams(session)
    seed_budgets(session)
    if password:
        seed_users(session, password)
    else:
        log.warning("DEMO_USER_PASSWORD is empty: teams and budgets seeded, demo users skipped")
    session.commit()


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)  # same JSON lines as the API
    if not settings.seed_demo_data:
        log.info("SEED_DEMO_DATA is off: nothing seeded")
        return
    with SessionLocal() as session:
        seed(session, settings.demo_user_password)
    log.info("demo data seeded: %d teams, %d budgets, %d users",
             len(TEAMS), len(MONTHLY_BUDGET) * len(BUDGET_MONTHS),
             len(DEMO_USERS) if settings.demo_user_password else 0)


if __name__ == "__main__":
    main()
