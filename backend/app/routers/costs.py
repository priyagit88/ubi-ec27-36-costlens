"""Cost API for the dashboard (decisions.md D-039). Reads the daily_team_cost table published by the pipeline.

summary, breakdown and filters take the same filters. Team visibility is enforced here, not in the browser:
admin and finops see every team (including "untagged"); team_lead and viewer only ever get their own team.
GET /costs/untagged (decisions.md D-041) is for admin and finops only: untagged cost belongs to no team.
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import distinct, func, select

from app.auth import ALL_TEAMS_ROLES, CurrentUser, require_roles, visible_team
from app.db import DbSession
from app.models import DailyTeamCost, User

router = APIRouter(prefix="/costs", tags=["costs"])

GroupBy = Literal["day", "provider", "team", "environment", "service_category", "service_name"]
COLUMNS = {
    "day": DailyTeamCost.usage_date,
    "provider": DailyTeamCost.provider,
    "team": DailyTeamCost.team,
    "environment": DailyTeamCost.environment,
    "service_category": DailyTeamCost.service_category,
    "service_name": DailyTeamCost.service_name,
}


class CostFilters(BaseModel):
    start: date | None = None
    end: date | None = None
    provider: str | None = None
    team: str | None = None
    environment: str | None = None
    service_category: str | None = None
    measure: Literal["billed", "effective"] = "billed"


def cost_filters(
    user: CurrentUser,
    filters: Annotated[CostFilters, Query()],
) -> CostFilters:
    """Query parameters -> validated filters, with the team forced for team-scoped roles."""
    if filters.start and filters.end and filters.start > filters.end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="start must be on or before end")
    return filters.model_copy(update={"team": visible_team(user, filters.team)})


Filters = Annotated[CostFilters, Depends(cost_filters)]


def _where(f: CostFilters) -> list:
    conditions = []
    if f.start:
        conditions.append(DailyTeamCost.usage_date >= f.start)
    if f.end:
        conditions.append(DailyTeamCost.usage_date <= f.end)
    for name in ("provider", "team", "environment", "service_category"):
        value = getattr(f, name)
        if value:
            conditions.append(getattr(DailyTeamCost, name) == value)
    return conditions


def _cost_column(f: CostFilters):
    return DailyTeamCost.billed_cost if f.measure == "billed" else DailyTeamCost.effective_cost


# --- response models ------------------------------------------------------------------------------------

class CostSummary(BaseModel):
    measure: Literal["billed", "effective"]
    total_cost: float
    billed_cost: float
    effective_cost: float
    discount_savings: float        # billed - effective: what negotiated discounts saved
    days: int
    daily_average: float
    teams: int
    services: int
    first_day: date | None
    last_day: date | None


class BreakdownItem(BaseModel):
    key: str
    split: str | None = None
    cost: float


class CostBreakdown(BaseModel):
    group_by: GroupBy
    split_by: GroupBy | None
    measure: Literal["billed", "effective"]
    items: list[BreakdownItem]


class FilterOptions(BaseModel):
    first_day: date | None
    last_day: date | None
    providers: list[str]
    teams: list[str]
    environments: list[str]
    service_categories: list[str]


# --- endpoints ------------------------------------------------------------------------------------------

@router.get("/summary", response_model=CostSummary)
def cost_summary(f: Filters, db: DbSession) -> CostSummary:
    """Totals for the KPI cards."""
    row = db.execute(
        select(
            func.coalesce(func.sum(DailyTeamCost.billed_cost), 0),
            func.coalesce(func.sum(DailyTeamCost.effective_cost), 0),
            func.count(distinct(DailyTeamCost.usage_date)),
            func.count(distinct(DailyTeamCost.team)),
            func.count(distinct(DailyTeamCost.service_name)),
            func.min(DailyTeamCost.usage_date),
            func.max(DailyTeamCost.usage_date),
        ).where(*_where(f))
    ).one()
    billed, effective, days, teams, services, first_day, last_day = row
    total = billed if f.measure == "billed" else effective
    return CostSummary(
        measure=f.measure,
        total_cost=round(float(total), 2),
        billed_cost=round(float(billed), 2),
        effective_cost=round(float(effective), 2),
        discount_savings=round(float(billed - effective), 2),
        days=days,
        daily_average=round(float(total) / days, 2) if days else 0.0,
        teams=teams,
        services=services,
        first_day=first_day,
        last_day=last_day,
    )


@router.get("/breakdown", response_model=CostBreakdown)
def cost_breakdown(
    f: Filters,
    db: DbSession,
    group_by: GroupBy = "team",
    split_by: GroupBy | None = None,
) -> CostBreakdown:
    """Cost grouped by one dimension (optionally split by a second, e.g. day x provider for a line chart).
    Sorted by cost (largest first), except days, which are sorted by date."""
    if split_by == group_by:
        detail = "split_by must differ from group_by"
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail)
    key = COLUMNS[group_by]
    columns = [key] if split_by is None else [key, COLUMNS[split_by]]
    cost = func.sum(_cost_column(f)).label("cost")
    query = select(*columns, cost).where(*_where(f)).group_by(*columns)
    query = query.order_by(key) if group_by == "day" else query.order_by(cost.desc())

    items = [
        BreakdownItem(key=str(r[0]), split=str(r[1]) if split_by else None, cost=round(float(r[-1]), 2))
        for r in db.execute(query)
    ]
    return CostBreakdown(group_by=group_by, split_by=split_by, measure=f.measure, items=items)


@router.get("/filters", response_model=FilterOptions)
def filter_options(user: CurrentUser, db: DbSession) -> FilterOptions:
    """Values for the dashboard's dropdowns (teams limited to what the user may see)."""
    team = visible_team(user, None)
    scope = [DailyTeamCost.team == team] if team else []

    def values(column) -> list[str]:
        return list(db.scalars(select(column).distinct().where(*scope).order_by(column)))

    first_day, last_day = db.execute(
        select(func.min(DailyTeamCost.usage_date), func.max(DailyTeamCost.usage_date)).where(*scope)
    ).one()
    return FilterOptions(
        first_day=first_day,
        last_day=last_day,
        providers=values(DailyTeamCost.provider),
        teams=values(DailyTeamCost.team),
        environments=values(DailyTeamCost.environment),
        service_categories=values(DailyTeamCost.service_category),
    )


# --- untagged cost (admin + finops) ---------------------------------------------------------------------

UNTAGGED = "untagged"
TOP_UNTAGGED_SERVICES = 8


class UntaggedMonth(BaseModel):
    month: date
    untagged_cost: float
    total_cost: float
    share: float                   # untagged / total, e.g. 0.055 = 5.5%


class UntaggedService(BaseModel):
    service_name: str
    provider: str
    cost: float


class UntaggedReport(BaseModel):
    untagged_cost: float
    total_cost: float
    share: float
    months: list[UntaggedMonth]
    top_services: list[UntaggedService]


AllTeamsUser = Annotated[User, Depends(require_roles(*ALL_TEAMS_ROLES))]


@router.get("/untagged", response_model=UntaggedReport)
def untagged_cost(user: AllTeamsUser, db: DbSession) -> UntaggedReport:
    """Billed cost without a team tag: share of total spend per month and the services causing it."""
    month_col = func.date_trunc("month", DailyTeamCost.usage_date)
    untagged = func.coalesce(func.sum(DailyTeamCost.billed_cost).filter(DailyTeamCost.team == UNTAGGED), 0)
    total = func.sum(DailyTeamCost.billed_cost)

    def share(part: float, whole: float) -> float:
        return round(part / whole, 4) if whole else 0.0

    months = [
        UntaggedMonth(month=m.date(), untagged_cost=round(float(u), 2), total_cost=round(float(t), 2),
                      share=share(float(u), float(t)))
        for m, u, t in db.execute(select(month_col, untagged, total).group_by(month_col).order_by(month_col))
    ]
    cost = func.sum(DailyTeamCost.billed_cost).label("cost")
    top = db.execute(
        select(DailyTeamCost.service_name, DailyTeamCost.provider, cost)
        .where(DailyTeamCost.team == UNTAGGED)
        .group_by(DailyTeamCost.service_name, DailyTeamCost.provider)
        .order_by(cost.desc())
        .limit(TOP_UNTAGGED_SERVICES)
    )
    top_services = [UntaggedService(service_name=s, provider=p, cost=round(float(c), 2)) for s, p, c in top]
    untagged_total = sum(m.untagged_cost for m in months)
    grand_total = sum(m.total_cost for m in months)
    return UntaggedReport(
        untagged_cost=round(untagged_total, 2), total_cost=round(grand_total, 2),
        share=share(untagged_total, grand_total), months=months, top_services=top_services,
    )
