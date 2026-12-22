from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.audit import AuditEntry
from app.schemas.common import Page, SearchParams

Severity = Literal["medium", "high", "critical"]
AnomalyStatus = Literal["open", "acknowledged", "resolved"]


class AnomalyFilters(SearchParams):      # + q (service, team, environment, id), limit, offset
    start: date | None = None
    end: date | None = None
    provider: str | None = None
    team: str | None = None
    severity: Severity | None = None
    status: AnomalyStatus | None = None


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
    status: AnomalyStatus
    note: str | None
    status_updated_by: str | None     # the user's name
    status_updated_at: datetime | None


class AnomalyPage(Page[AnomalyOut]):
    status_counts: dict[AnomalyStatus, int]   # over every matching anomaly, not just this page


class SeriesPoint(BaseModel):
    day: date
    cost: float


class AnomalyDetail(AnomalyOut):
    series: list[SeriesPoint]          # the same team/env/service/provider, +/- 14 days, billed cost
    history: list[AuditEntry]          # every status change, newest first (decisions.md D-046)


class StatusUpdate(BaseModel):
    status: AnomalyStatus
    note: str | None = Field(default=None, max_length=500)


class NotificationPreview(BaseModel):
    """FR-S02: the Slack message an anomaly would post. Nothing is sent; `blocks` is Slack Block Kit JSON."""
    channel: str
    text: str                    # fallback text (notifications, screen readers)
    blocks: list[dict]
