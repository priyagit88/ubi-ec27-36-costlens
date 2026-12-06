"""Data health API: pipeline runs, data quality checks, detector quality (decisions.md D-042); logic in
app.services.pipeline.

Read-only and open to every logged-in role: it contains no team cost data. Runs are started outside the API
(`docker compose run --rm pipeline` or CI), never from here.
"""

from typing import Annotated

from fastapi import APIRouter, Query

from app.auth import CurrentUser
from app.db import DbSession
from app.schemas.common import Page, PageParams
from app.schemas.pipeline import DataHealth, DqCheck, Run
from app.services import pipeline as pipeline_service

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.get("/health", response_model=DataHealth)
def data_health(user: CurrentUser, db: DbSession) -> DataHealth:
    """One-call summary: freshness, latest runs, DQ counts, detector quality."""
    return pipeline_service.data_health(db)


@router.get("/runs", response_model=Page[Run])
def pipeline_runs(user: CurrentUser, db: DbSession, page: Annotated[PageParams, Query()]) -> Page[Run]:
    """Run history, newest first, with each run's stages; paged with `limit`/`offset`."""
    return pipeline_service.pipeline_runs(db, page)


@router.get("/dq", response_model=list[DqCheck])
def dq_checks(user: CurrentUser, db: DbSession) -> list[DqCheck]:
    """Latest result of every data quality check: failures first, then warnings, then passes."""
    return pipeline_service.dq_checks(db)
