"""Cost anomalies: list, detail with surrounding daily costs, review workflow (decisions.md D-040).

Visibility follows the costs API (admin/finops: all teams; team_lead/viewer: own team). Changing the status:
admin and finops for any anomaly, team_lead only for their own team, viewer never.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import ALL_TEAMS_ROLES, CurrentUser, visible_team
from app.db import DbSession
from app.models import CostAnomaly, DailyTeamCost, User

router = APIRouter(prefix="/anomalies", tags=["anomalies"])

Severity = Literal["medium", "high", "critical"]
Status = Literal["open", "acknowledged", "resolved"]
SERIES_WINDOW_DAYS = 14


class AnomalyFilters(BaseModel):
    start: date | None = None
    end: date | None = None
    provider: str | None = None
    team: str | None = None
    severity: Severity | None = None
    status: Status | None = None


class AnomalyOut(BaseModel):
    anomaly_id: str
    usage_date: date
    day_type: str
    provider: str
    team: str
    environment: str
    service_name: str
    service_category: str
    actual_cost: float
    expected_cost: float
    cost_delta: float
    z_score: float
    severity: Severity
    status: Status
    note: str | None
    status_updated_by: str | None     # the user's name
    status_updated_at: datetime | None


class SeriesPoint(BaseModel):
    day: date
    cost: float


class AnomalyDetail(AnomalyOut):
    series: list[SeriesPoint]          # the same team/env/service/provider, +/- 14 days, billed cost


class StatusUpdate(BaseModel):
    status: Status
    note: str | None = Field(default=None, max_length=500)


def _query():
    # Outer join: most anomalies were never reviewed, so they have no "updated by" user.
    updated_by = CostAnomaly.status_updated_by == User.id
    return select(CostAnomaly, User.full_name).join(User, updated_by, isouter=True)


def _out(anomaly: CostAnomaly, updated_by: str | None) -> dict:
    return {
        **{c: getattr(anomaly, c) for c in ("anomaly_id", "usage_date", "day_type", "provider", "team",
                                            "environment", "service_name", "service_category", "severity",
                                            "status", "note", "status_updated_at")},
        **{c: float(getattr(anomaly, c)) for c in ("actual_cost", "expected_cost", "cost_delta", "z_score")},
        "status_updated_by": updated_by,
    }


def _get_visible(db: Session, user: User, anomaly_id: str) -> tuple[CostAnomaly, str | None]:
    row = db.execute(_query().where(CostAnomaly.anomaly_id == anomaly_id)).one_or_none()
    team = visible_team(user, None)
    # 404 (not 403) for another team's anomaly, so ids of other teams aren't confirmed to exist.
    if row is None or (team is not None and row[0].team != team):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Anomaly not found")
    return row[0], row[1]


@router.get("", response_model=list[AnomalyOut])
def list_anomalies(
    user: CurrentUser, db: DbSession, filters: Annotated[AnomalyFilters, Query()]
) -> list[dict]:
    """Newest first; on the same day the largest z-score first."""
    team = visible_team(user, filters.team)
    conditions = []
    if filters.start:
        conditions.append(CostAnomaly.usage_date >= filters.start)
    if filters.end:
        conditions.append(CostAnomaly.usage_date <= filters.end)
    if team:
        conditions.append(CostAnomaly.team == team)
    for name in ("provider", "severity", "status"):
        value = getattr(filters, name)
        if value:
            conditions.append(getattr(CostAnomaly, name) == value)
    rows = db.execute(
        _query().where(*conditions).order_by(CostAnomaly.usage_date.desc(), CostAnomaly.z_score.desc())
    )
    return [_out(a, name) for a, name in rows]


@router.get("/{anomaly_id}", response_model=AnomalyDetail)
def get_anomaly(anomaly_id: str, user: CurrentUser, db: DbSession) -> dict:
    anomaly, updated_by = _get_visible(db, user, anomaly_id)
    window = timedelta(days=SERIES_WINDOW_DAYS)
    series = db.execute(
        select(DailyTeamCost.usage_date, func.sum(DailyTeamCost.billed_cost))
        .where(
            DailyTeamCost.provider == anomaly.provider,
            DailyTeamCost.team == anomaly.team,
            DailyTeamCost.environment == anomaly.environment,
            DailyTeamCost.service_name == anomaly.service_name,
            DailyTeamCost.usage_date.between(anomaly.usage_date - window, anomaly.usage_date + window),
        )
        .group_by(DailyTeamCost.usage_date)
        .order_by(DailyTeamCost.usage_date)
    )
    points = [{"day": d, "cost": round(float(c), 4)} for d, c in series]
    return {**_out(anomaly, updated_by), "series": points}


@router.patch("/{anomaly_id}", response_model=AnomalyOut)
def update_status(anomaly_id: str, body: StatusUpdate, user: CurrentUser, db: DbSession) -> dict:
    anomaly, _ = _get_visible(db, user, anomaly_id)
    if user.role not in (*ALL_TEAMS_ROLES, "team_lead"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Viewers can't change anomalies")
    anomaly.status = body.status
    anomaly.note = body.note.strip() if body.note and body.note.strip() else None
    anomaly.status_updated_by = user.id
    anomaly.status_updated_at = datetime.now(UTC)
    db.commit()
    return _out(anomaly, user.full_name)
