"""Cost queries over daily_team_cost (decisions.md D-039, D-041). The caller passes filters whose team is
already limited to what the user may see (app.routers.costs does that)."""

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.models import DailyTeamCost
from app.schemas.costs import (
    BreakdownItem,
    CostBreakdown,
    CostFilters,
    CostListFilters,
    CostPage,
    CostRow,
    CostSummary,
    FilterOptions,
    GroupBy,
    UntaggedMonth,
    UntaggedReport,
    UntaggedService,
)
from app.services.errors import InvalidRequestError
from app.services.listing import paginate, text_search

COLUMNS = {
    "day": DailyTeamCost.usage_date,
    "provider": DailyTeamCost.provider,
    "team": DailyTeamCost.team,
    "environment": DailyTeamCost.environment,
    "service_category": DailyTeamCost.service_category,
    "service_name": DailyTeamCost.service_name,
}
UNTAGGED = "untagged"
TOP_UNTAGGED_SERVICES = 8


def _where(f: CostFilters | CostListFilters) -> list:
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


SEARCH_COLUMNS = (DailyTeamCost.service_name, DailyTeamCost.service_category, DailyTeamCost.team,
                  DailyTeamCost.environment)
# id last, so rows with the same date/cost always come in the same order and pages never overlap.
SORTS = {
    "date_desc": (DailyTeamCost.usage_date.desc(), DailyTeamCost.billed_cost.desc(), DailyTeamCost.id),
    "date_asc": (DailyTeamCost.usage_date, DailyTeamCost.billed_cost.desc(), DailyTeamCost.id),
    "cost_desc": (DailyTeamCost.billed_cost.desc(), DailyTeamCost.id),
    "cost_asc": (DailyTeamCost.billed_cost, DailyTeamCost.id),
}


def list_costs(db: Session, f: CostListFilters) -> CostPage:
    """The Gold daily rows matching the filters + search, one page at a time, with totals over all of them."""
    conditions = _where(f)
    if f.service:
        conditions.append(DailyTeamCost.service_name == f.service)
    conditions += text_search(f.q, SEARCH_COLUMNS)
    fields = ("usage_date", "provider", "team", "environment", "service_name", "service_category")
    query = (select(*(getattr(DailyTeamCost, c) for c in fields),
                    DailyTeamCost.billed_cost, DailyTeamCost.effective_cost)
             .where(*conditions).order_by(*SORTS[f.sort]))
    rows, total = paginate(db, query, f)
    billed, effective = db.execute(
        select(func.coalesce(func.sum(DailyTeamCost.billed_cost), 0),
               func.coalesce(func.sum(DailyTeamCost.effective_cost), 0)).where(*conditions)
    ).one()
    return CostPage(
        items=[CostRow(**dict(zip(fields, r[:6], strict=True)), billed_cost=round(float(r[6]), 2),
                       effective_cost=round(float(r[7]), 2)) for r in rows],
        total=total, limit=f.limit, offset=f.offset,
        billed_total=round(float(billed), 2), effective_total=round(float(effective), 2),
    )


def summary(db: Session, f: CostFilters) -> CostSummary:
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


def breakdown(db: Session, f: CostFilters, group_by: GroupBy, split_by: GroupBy | None) -> CostBreakdown:
    """Cost grouped by one dimension (optionally split by a second). Largest first; days by date."""
    if split_by == group_by:
        raise InvalidRequestError("split_by must differ from group_by")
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


def filter_options(db: Session, team: str | None) -> FilterOptions:
    """Dropdown values; `team` limits them to one team (None = all teams)."""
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
        services=values(DailyTeamCost.service_name),
    )


def untagged_report(db: Session) -> UntaggedReport:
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
