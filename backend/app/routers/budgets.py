"""Budget vs actual + month-end forecast API (decisions.md D-041); logic in app.services.budgets."""

from datetime import date

from fastapi import APIRouter

from app.auth import CurrentUser
from app.db import DbSession
from app.schemas.budgets import BudgetOverview
from app.services import budgets as budget_service

router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.get("/overview", response_model=BudgetOverview)
def budget_overview(user: CurrentUser, db: DbSession, month: date | None = None) -> BudgetOverview:
    """Budget vs actual and forecast per team for one month (default: the month of the latest data),
    plus the monthly totals for every budgeted month. Any day of a month selects that month."""
    return budget_service.overview(db, user, month)
