from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import PageParams

RecommendationStatus = Literal["pending", "approved", "rejected", "executed"]


class RecommendationFilters(PageParams):
    status: RecommendationStatus | None = None
    anomaly_id: str | None = None


class DecisionNote(BaseModel):
    """Optional body of approve / reject: why (stored in the recommendation and the audit log)."""
    note: str | None = Field(default=None, max_length=500)


class RecommendationOut(BaseModel):
    id: int
    anomaly_id: str
    team: str
    provider: str
    service_name: str
    resource_id: str | None
    action: Literal["stop", "resize", "investigate"]
    current_size: str | None
    target_size: str | None
    estimated_savings: float
    savings_period: Literal["month", "one-off"]
    savings_basis: str
    explanation: str
    evidence: dict
    status: RecommendationStatus
    created_by: str
    created_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    decision_note: str | None
    executed_by: str | None
    executed_at: datetime | None
    can_decide: bool        # whether the logged-in user may approve/reject it now
    can_execute: bool
