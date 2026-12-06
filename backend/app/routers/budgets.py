"""Budget vs actual + month-end forecast (decisions.md D-041).

Compares each team's monthly budget (budgets table) with its billed cost (daily_team_cost) and forecasts
the month end with the weekday-aware run rate from app.forecast. Team visibility is the same as for costs:
admin and finops see every budgeted team, team_lead and viewer only their own. "untagged" has no budget,
so it never appears here (see GET /costs/untagged).
"""

from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select

from app.auth import CurrentUser, visible_team
from app.db import DbSession
from app.forecast import WINDOW_DAYS, budget_status, month_end, month_forecast, run_rates
from app.models import Budget, DailyTeamCost

router = APIRouter(prefix="/budgets", tags=["budgets"])

BudgetStatus = Literal["on_track", "at_risk", "over"]


class TeamBudget(BaseModel):
    team: str
    budget: float
    actual: float              # billed cost so far this month
    forecast: float            # actual + projected cost for the rest of the month
    forecast_pct: float | None  # forecast / budget, e.g. 1.04 = 4% over
    status: BudgetStatus


class MonthTotal(BaseModel):
    month: date
    budget: float
    actual: float
    forecast: float
    complete: bool             # True when the data covers the whole month
    status: BudgetStatus


class BudgetOverview(BaseModel):
    as_of: date | None         # last day with cost data (forecasts start the day after)
    month: date                # the month shown (first day of the month)
    months: list[date]         # months that have a budget, for the month picker
    days_in_month: int
    days_with_data: int
    budget: float
    actual: float
    forecast: float
    forecast_pct: float | None
    status: BudgetStatus
    method: str
    teams: list[TeamBudget]
    history: list[MonthTotal]


def _pct(forecast: float, budget: float) -> float | None:
    return round(forecast / budget, 4) if budget else None


@router.get("/overview", response_model=BudgetOverview)
def budget_overview(user: CurrentUser, db: DbSession, month: date | None = None) -> BudgetOverview:
    """Budget vs actual and forecast per team for one month (default: the month of the latest data),
    plus the monthly totals for every budgeted month."""
    team_scope = visible_team(user, None)
    budget_query = select(Budget.team_id, Budget.month, Budget.amount)
    if team_scope:
        budget_query = budget_query.where(Budget.team_id == team_scope)
    budgets = {(team, m): float(amount) for team, m, amount in db.execute(budget_query)}
    if not budgets:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No budgets set for your teams")
    teams = sorted({team for team, _ in budgets})
    months = sorted({m for _, m in budgets})

    first_day, as_of = db.execute(
        select(func.min(DailyTeamCost.usage_date), func.max(DailyTeamCost.usage_date))
    ).one()

    if month is None:
        current = as_of.replace(day=1) if as_of else None
        month = current if current in months else months[-1]
    month = month.replace(day=1)
    if month not in months:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No budget for {month:%Y-%m}")

    # Billed cost per team per month.
    month_col = func.date_trunc("month", DailyTeamCost.usage_date)
    actuals: dict[tuple[str, date], float] = defaultdict(float)
    for team, m, cost in db.execute(
        select(DailyTeamCost.team, month_col, func.sum(DailyTeamCost.billed_cost))
        .where(DailyTeamCost.team.in_(teams))
        .group_by(DailyTeamCost.team, month_col)
    ):
        actuals[(team, m.date())] = float(cost)

    # Daily cost per team over the forecast window -> each team's weekday / weekend run rate.
    rates = {team: (0.0, 0.0) for team in teams}
    if as_of:
        daily: dict[str, dict[date, float]] = defaultdict(dict)
        for team, day, cost in db.execute(
            select(DailyTeamCost.team, DailyTeamCost.usage_date, func.sum(DailyTeamCost.billed_cost))
            .where(DailyTeamCost.team.in_(teams),
                   DailyTeamCost.usage_date > as_of - timedelta(days=WINDOW_DAYS))
            .group_by(DailyTeamCost.team, DailyTeamCost.usage_date)
        ):
            daily[team][day] = float(cost)
        rates = {team: run_rates(daily[team], as_of, first_day) for team in teams}

    def team_row(team: str, m: date) -> TeamBudget:
        budget = budgets.get((team, m), 0.0)
        actual = actuals[(team, m)]
        forecast = month_forecast(actual, rates[team], m, as_of)
        return TeamBudget(team=team, budget=round(budget, 2), actual=round(actual, 2),
                          forecast=round(forecast, 2), forecast_pct=_pct(forecast, budget),
                          status=budget_status(forecast, budget))

    def total(m: date) -> MonthTotal:
        rows = [team_row(team, m) for team in teams]
        budget = sum(r.budget for r in rows)
        forecast = sum(r.forecast for r in rows)
        return MonthTotal(month=m, budget=round(budget, 2), actual=round(sum(r.actual for r in rows), 2),
                          forecast=round(forecast, 2), complete=bool(as_of and month_end(m) <= as_of),
                          status=budget_status(forecast, budget))

    team_rows = sorted((team_row(team, month) for team in teams),
                       key=lambda r: r.forecast_pct or 0, reverse=True)  # most at risk first
    shown = total(month)
    days_in_month = month_end(month).day
    days_with_data = 0
    if as_of and as_of >= month:
        days_with_data = min((as_of - month).days + 1, days_in_month)

    return BudgetOverview(
        as_of=as_of, month=month, months=months, days_in_month=days_in_month,
        days_with_data=days_with_data, budget=shown.budget, actual=shown.actual, forecast=shown.forecast,
        forecast_pct=_pct(shown.forecast, shown.budget), status=shown.status,
        method=f"Weekday-aware run rate: average weekday and weekend-day cost, last {WINDOW_DAYS} days",
        teams=team_rows, history=[total(m) for m in months],
    )
