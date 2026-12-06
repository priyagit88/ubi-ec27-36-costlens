from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.common import PageParams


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


class AuditFilters(PageParams):      # + limit, offset
    action: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    user_id: int | None = None
    start: date | None = None       # inclusive, by the day the entry was written (UTC)
    end: date | None = None         # inclusive
