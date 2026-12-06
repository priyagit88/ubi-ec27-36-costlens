"""Cost anomalies: list, detail with surrounding daily costs, review workflow (decisions.md D-040).

Visibility follows the costs API (admin/finops: all teams; team_lead/viewer: own team). Changing the status:
admin and finops for any anomaly, team_lead only for their own team, viewer never.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import ALL_TEAMS_ROLES, visible_team
from app.models import ANOMALY_STATUSES, CostAnomaly, DailyTeamCost, User
from app.schemas.anomalies import (
    AnomalyDetail,
    AnomalyFilters,
    AnomalyOut,
    AnomalyPage,
    SeriesPoint,
    StatusUpdate,
)
from app.services import audit
from app.services.errors import NotFoundError, PermissionDeniedError
from app.services.listing import paginate, text_search

SERIES_WINDOW_DAYS = 14
EDIT_ROLES = (*ALL_TEAMS_ROLES, "team_lead")
SEARCH_COLUMNS = (CostAnomaly.service_name, CostAnomaly.service_category, CostAnomaly.team,
                  CostAnomaly.environment, CostAnomaly.anomaly_id)


def _query():
    # Outer join: most anomalies were never reviewed, so they have no "updated by" user.
    updated_by = CostAnomaly.status_updated_by == User.id
    return select(CostAnomaly, User.full_name).join(User, updated_by, isouter=True)


def _out(anomaly: CostAnomaly, updated_by: str | None) -> AnomalyOut:
    return AnomalyOut(
        **{c: getattr(anomaly, c) for c in ("anomaly_id", "usage_date", "day_type", "provider", "team",
                                            "environment", "service_name", "service_category", "severity",
                                            "status", "note", "status_updated_at")},
        **{c: float(getattr(anomaly, c)) for c in ("actual_cost", "expected_cost", "cost_delta", "z_score")},
        status_updated_by=updated_by,
    )


def _get_visible(db: Session, user: User, anomaly_id: str) -> tuple[CostAnomaly, str | None]:
    row = db.execute(_query().where(CostAnomaly.anomaly_id == anomaly_id)).one_or_none()
    team = visible_team(user, None)
    # 404 (not 403) for another team's anomaly, so ids of other teams aren't confirmed to exist.
    if row is None or (team is not None and row[0].team != team):
        raise NotFoundError("Anomaly not found")
    return row[0], row[1]


def list_anomalies(db: Session, user: User, filters: AnomalyFilters) -> AnomalyPage:
    """Newest first; on the same day the largest z-score first. One page + counts per status."""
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
    conditions += text_search(filters.q, SEARCH_COLUMNS)
    query = _query().where(*conditions).order_by(
        CostAnomaly.usage_date.desc(), CostAnomaly.z_score.desc(), CostAnomaly.anomaly_id
    )
    rows, total = paginate(db, query, filters)
    counts = dict(db.execute(
        select(CostAnomaly.status, func.count()).where(*conditions).group_by(CostAnomaly.status)
    ).all())
    return AnomalyPage(
        items=[_out(a, name) for a, name in rows], total=total, limit=filters.limit, offset=filters.offset,
        status_counts={s: counts.get(s, 0) for s in ANOMALY_STATUSES},
    )


def get_anomaly(db: Session, user: User, anomaly_id: str) -> AnomalyDetail:
    """One anomaly + the daily billed cost of the same series, +/- 14 days, for the detail chart."""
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
    points = [SeriesPoint(day=d, cost=round(float(c), 4)) for d, c in series]
    return AnomalyDetail(**_out(anomaly, updated_by).model_dump(), series=points,
                         history=audit.history(db, "anomaly", anomaly.anomaly_id))


def update_status(db: Session, user: User, anomaly_id: str, body: StatusUpdate) -> AnomalyOut:
    """Set the review status + note. Viewers may not; a team lead only reaches their own team's anomalies
    (another team's is a 404 from _get_visible)."""
    anomaly, _ = _get_visible(db, user, anomaly_id)
    if user.role not in EDIT_ROLES:
        raise PermissionDeniedError("Viewers can't change anomalies")
    note = body.note.strip() if body.note and body.note.strip() else None
    # Same transaction as the change itself (decisions.md D-046): both are saved, or neither.
    audit.record(db, user, audit.ANOMALY_STATUS_CHANGED, "anomaly", anomaly.anomaly_id,
                 old_value={"status": anomaly.status}, new_value={"status": body.status}, note=note)
    anomaly.status = body.status
    anomaly.note = note
    anomaly.status_updated_by = user.id
    anomaly.status_updated_at = datetime.now(UTC)
    db.commit()
    return _out(anomaly, user.full_name)
