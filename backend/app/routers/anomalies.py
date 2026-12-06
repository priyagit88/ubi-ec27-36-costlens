"""Cost anomalies API (decisions.md D-040); logic and permissions in app.services.anomalies."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.auth import CurrentUser
from app.db import DbSession
from app.schemas.anomalies import AnomalyDetail, AnomalyFilters, AnomalyOut, AnomalyPage, StatusUpdate
from app.services import anomalies as anomaly_service

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("", response_model=AnomalyPage)
def list_anomalies(
    user: CurrentUser, db: DbSession, filters: Annotated[AnomalyFilters, Query()]
) -> AnomalyPage:
    """Newest first; on the same day the largest z-score first. `q` searches service, team, environment
    and id; `limit`/`offset` page through the results."""
    return anomaly_service.list_anomalies(db, user, filters)


@router.get("/{anomaly_id}", response_model=AnomalyDetail)
def get_anomaly(anomaly_id: str, user: CurrentUser, db: DbSession) -> AnomalyDetail:
    """One anomaly with the daily cost of its series, +/- 14 days."""
    return anomaly_service.get_anomaly(db, user, anomaly_id)


@router.patch("/{anomaly_id}", response_model=AnomalyOut)
def update_status(anomaly_id: str, body: StatusUpdate, user: CurrentUser, db: DbSession) -> AnomalyOut:
    """Review workflow: open / acknowledged / resolved + optional note (not for viewers)."""
    return anomaly_service.update_status(db, user, anomaly_id, body)
