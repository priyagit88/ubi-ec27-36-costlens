"""Data health: pipeline runs, data quality checks and anomaly-detector quality (decisions.md D-042)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DailyTeamCost, DqResult, PipelineRun
from app.schemas.common import Page, PageParams
from app.schemas.pipeline import DataHealth, DetectorQuality, DqCheck, DqCounts, Run, Stage
from app.services.listing import paginate

# Order the checks so the ones that matter most come first.
STATUS_ORDER = {"fail": 0, "warn": 1, "pass": 2}
SEVERITY_ORDER = {"error": 0, "warning": 1}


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


def data_health(db: Session) -> DataHealth:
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


def pipeline_runs(db: Session, page: PageParams) -> Page[Run]:
    """Run history, newest first, with each run's stages."""
    query = select(PipelineRun).order_by(PipelineRun.started_at.desc(), PipelineRun.run_id)
    rows, total = paginate(db, query, page)
    return Page[Run](items=[_run(r) for (r,) in rows], total=total, limit=page.limit, offset=page.offset)


def dq_checks(db: Session) -> list[DqCheck]:
    """Latest result of every data quality check: failures first, then warnings, then passes."""
    rows = sorted(
        db.scalars(select(DqResult)),
        key=lambda c: (STATUS_ORDER.get(c.status, 3), c.provider, SEVERITY_ORDER.get(c.severity, 2),
                       c.check_name),
    )
    return [DqCheck.model_validate(r, from_attributes=True) for r in rows]
