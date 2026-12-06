from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel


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
