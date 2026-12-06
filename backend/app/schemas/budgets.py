from datetime import date
from typing import Literal

from pydantic import BaseModel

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
