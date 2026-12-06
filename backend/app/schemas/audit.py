from datetime import date, datetime

from pydantic import BaseModel, Field


class AuditEntry(BaseModel):
    id: int
    created_at: datetime
    user_id: int
    user_name: str
    user_role: str
    action: str
    entity_type: str
    entity_id: str
    old_value: dict | None
    new_value: dict | None
    note: str | None


class AuditFilters(BaseModel):
    action: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    user_id: int | None = None
    start: date | None = None       # inclusive, by the day the entry was written (UTC)
    end: date | None = None         # inclusive
    limit: int = Field(default=100, ge=1, le=500)
