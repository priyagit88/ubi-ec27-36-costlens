"""Cost API for the dashboard (decisions.md D-039) and the cost list (D-047); logic in app.services.costs.

summary, breakdown and filters take the same filters. Team visibility is enforced here, not in the browser:
admin and finops see every team (including "untagged"); team_lead and viewer only ever get their own team.
GET /costs/untagged (decisions.md D-041) is for admin and finops only: untagged cost belongs to no team.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import ALL_TEAMS_ROLES, CurrentUser, require_roles, visible_team
from app.db import DbSession
from app.models import User
from app.schemas.costs import (
    CommitmentParams,
    CommitmentSimulation,
    CostBreakdown,
    CostFilters,
    CostListFilters,
    CostPage,
    CostSummary,
    FilterOptions,
    GroupBy,
    UntaggedReport,
)
from app.services import costs as cost_service

router = APIRouter(prefix="/costs", tags=["costs"])


def cost_filters(
    user: CurrentUser,
    filters: Annotated[CostFilters, Query()],
) -> CostFilters:
    """Query parameters -> validated filters, with the team forced for team-scoped roles."""
    if filters.start and filters.end and filters.start > filters.end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="start must be on or before end")
    return filters.model_copy(update={"team": visible_team(user, filters.team)})


Filters = Annotated[CostFilters, Depends(cost_filters)]
AllTeamsUser = Annotated[User, Depends(require_roles(*ALL_TEAMS_ROLES))]


@router.get("", response_model=CostPage)
def list_costs(user: CurrentUser, db: DbSession, filters: Annotated[CostListFilters, Query()]) -> CostPage:
    """Daily cost rows (day x provider x team x environment x service), e.g. `/costs?team=payments&service=
    Amazon EC2`. Filters, `q` text search (service, category, team, environment), `sort`, `limit`/`offset`."""
    if filters.start and filters.end and filters.start > filters.end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="start must be on or before end")
    return cost_service.list_costs(db, filters.model_copy(update={"team": visible_team(user, filters.team)}))


@router.get("/summary", response_model=CostSummary)
def cost_summary(f: Filters, db: DbSession) -> CostSummary:
    """Totals for the KPI cards."""
    return cost_service.summary(db, f)


@router.get("/breakdown", response_model=CostBreakdown)
def cost_breakdown(
    f: Filters,
    db: DbSession,
    group_by: GroupBy = "team",
    split_by: GroupBy | None = None,
) -> CostBreakdown:
    """Cost grouped by one dimension (optionally split by a second, e.g. day x provider for a line chart).
    Sorted by cost (largest first), except days, which are sorted by date."""
    return cost_service.breakdown(db, f, group_by, split_by)


@router.get("/filters", response_model=FilterOptions)
def filter_options(user: CurrentUser, db: DbSession) -> FilterOptions:
    """Values for the dashboard's dropdowns (teams limited to what the user may see)."""
    return cost_service.filter_options(db, visible_team(user, None))


@router.get("/untagged", response_model=UntaggedReport)
def untagged_cost(user: AllTeamsUser, db: DbSession) -> UntaggedReport:
    """Billed cost without a team tag: share of total spend per month and the services causing it."""
    return cost_service.untagged_report(db)


@router.get("/commitment-simulation", response_model=CommitmentSimulation)
def commitment_simulation(user: CurrentUser, db: DbSession,
                          params: Annotated[CommitmentParams, Query()]) -> CommitmentSimulation:
    """FR-S01: what-if for a compute commitment (savings plan / reserved capacity). Replays the last
    `window_days` of compute spend with a commitment of `coverage` x the average day at `discount_pct`
    off. An estimate for planning, labelled as such in the app."""
    return cost_service.commitment_simulation(
        db, params.model_copy(update={"team": visible_team(user, params.team)}))
