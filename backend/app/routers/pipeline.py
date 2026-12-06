"""Data health: pipeline runs, data quality checks and anomaly-detector quality (decisions.md D-042).

Read-only and open to every logged-in role: it contains no team cost data, and showing that the numbers
passed their checks builds trust in the dashboard. Runs are started outside the API
(`docker compose run --rm pipeline` or CI), never from here.
"""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.auth import CurrentUser
from app.db import DbSession
from app.models import DailyTeamCost, DqResult, PipelineRun

router = APIRouter(prefix="/pipeline", tags=["pipeline"])

# Order the checks so the ones that matter most come first.
STATUS_ORDER = {"fail": 0, "warn": 1, "pass": 2}
SEVERITY_ORDER = {"error": 0, "warning": 1}


class Stage(BaseModel):
    name: str
    status: str                    # succeeded | failed | skipped
    seconds: float
    summary: dict[str, Any]


class Run(BaseModel):
    run_id: str
    period: str
    providers: list[str]
    generate: bool                 # did this run generate new synthetic data first?
    status: Literal["running", "succeeded", "failed"]
    started_at: datetime
    finished_at: datetime | None
    duration_seconds: float | None
    error: str | None
    stages: list[Stage]


class DqCheck(BaseModel):
    check_name: str
    provider: str
    period: str
    severity: str                  # error | warning
    status: Literal["pass", "warn", "fail"]
    failed_rows: int
    total_rows: int
    details: str
    run_at: datetime


class DqCounts(BaseModel):
    total: int
    passed: int
    warnings: int
    failed: int
    run_at: datetime | None


class DetectorQuality(BaseModel):
    run_id: str
    planted: int                   # anomalies the generator planted on purpose
    caught: int                    # how many of them the detector found
    recall: float
    precision: float


class DataHealth(BaseModel):
    data_first_day: date | None
    data_last_day: date | None
    latest_run: Run | None
    last_success: Run | None
    dq: DqCounts
    detector: DetectorQuality | None


def _run(row: PipelineRun) -> Run:
    return Run(
        run_id=row.run_id, period=row.period, providers=[p for p in row.providers.split(",") if p],
        generate=row.generate, status=row.status, started_at=row.started_at, finished_at=row.finished_at,
        duration_seconds=row.duration_seconds, error=row.error,
        stages=[Stage(name=s["name"], status=s["status"], seconds=s.get("seconds", 0.0),
                      summary=s.get("summary") or {}) for s in row.stages],
    )


def _detector(runs: list[PipelineRun]) -> DetectorQuality | None:
    """Detector quality from the newest run whose `evaluate` stage succeeded."""
    for run in runs:
        for stage in run.stages:
            summary = stage.get("summary") or {}
            if stage["name"] == "evaluate" and stage["status"] == "succeeded" and "recall" in summary:
                return DetectorQuality(run_id=run.run_id, planted=summary["planted"],
                                       caught=summary["caught"], recall=summary["recall"],
                                       precision=summary["precision"])
    return None


@router.get("/health", response_model=DataHealth)
def data_health(user: CurrentUser, db: DbSession) -> DataHealth:
    """One-call summary for the page header: freshness, latest runs, DQ counts, detector quality."""
    runs = list(db.scalars(select(PipelineRun).order_by(PipelineRun.started_at.desc())))
    last_success = next((r for r in runs if r.status == "succeeded"), None)
    first_day, last_day = db.execute(
        select(func.min(DailyTeamCost.usage_date), func.max(DailyTeamCost.usage_date))
    ).one()
    checks = list(db.scalars(select(DqResult)))
    return DataHealth(
        data_first_day=first_day,
        data_last_day=last_day,
        latest_run=_run(runs[0]) if runs else None,
        last_success=_run(last_success) if last_success else None,
        dq=DqCounts(
            total=len(checks),
            passed=sum(c.status == "pass" for c in checks),
            warnings=sum(c.status == "warn" for c in checks),
            failed=sum(c.status == "fail" for c in checks),
            run_at=max((c.run_at for c in checks), default=None),
        ),
        detector=_detector(runs),
    )


@router.get("/runs", response_model=list[Run])
def pipeline_runs(
    user: CurrentUser, db: DbSession, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[Run]:
    """Run history, newest first, with each run's stages."""
    rows = db.scalars(select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(limit))
    return [_run(r) for r in rows]


@router.get("/dq", response_model=list[DqCheck])
def dq_checks(user: CurrentUser, db: DbSession) -> list[DqCheck]:
    """Latest result of every data quality check: failures first, then warnings, then passes."""
    rows = sorted(
        db.scalars(select(DqResult)),
        key=lambda c: (STATUS_ORDER.get(c.status, 3), c.provider, SEVERITY_ORDER.get(c.severity, 2),
                       c.check_name),
    )
    return [DqCheck.model_validate(r, from_attributes=True) for r in rows]
