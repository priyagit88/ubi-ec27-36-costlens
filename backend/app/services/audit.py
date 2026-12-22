"""Audit trail (decisions.md D-046): write one row per change, read the history back.

`record` only adds the row to the session; the caller commits, so the change and its audit row are saved
together or not at all. Rows are never updated or deleted (a database trigger enforces that).
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.schemas.audit import AuditEntry, AuditFilters
from app.schemas.common import Page
from app.services.listing import paginate

# Action names, kept here so the strings are spelled the same everywhere.
ANOMALY_STATUS_CHANGED = "anomaly.status_changed"
RECOMMENDATION_CREATED = "recommendation.created"
RECOMMENDATION_APPROVED = "recommendation.approved"
RECOMMENDATION_REJECTED = "recommendation.rejected"
RECOMMENDATION_EXECUTED = "recommendation.executed"


def record(db: Session, user: User, action: str, entity_type: str, entity_id: str,
           old_value: dict | None, new_value: dict | None, note: str | None = None) -> None:
    db.add(AuditLog(user_id=user.id, action=action, entity_type=entity_type, entity_id=entity_id,
                    old_value=old_value, new_value=new_value, note=note))


def _query():
    return (select(AuditLog, User.full_name, User.role)
            .join(User, AuditLog.user_id == User.id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()))


def _out(entry: AuditLog, name: str, role: str) -> AuditEntry:
    return AuditEntry(
        **{c: getattr(entry, c) for c in ("id", "created_at", "user_id", "action", "entity_type",
                                          "entity_id", "old_value", "new_value", "note")},
        user_name=name, user_role=role,
    )


def history(db: Session, entity_type: str, entity_id: str) -> list[AuditEntry]:
    """All entries for one item, newest first. The caller checks the user may see that item."""
    rows = db.execute(_query().where(AuditLog.entity_type == entity_type, AuditLog.entity_id == entity_id))
    return [_out(*row) for row in rows]


def list_entries(db: Session, filters: AuditFilters) -> Page[AuditEntry]:
    """The whole trail, newest first, one page at a time (admin/finops only: the router checks the role)."""
    conditions = []
    for name in ("action", "entity_type", "entity_id", "user_id"):
        value = getattr(filters, name)
        if value is not None:
            conditions.append(getattr(AuditLog, name) == value)
    if filters.start:
        conditions.append(AuditLog.created_at >= filters.start)
    if filters.end:
        conditions.append(AuditLog.created_at < filters.end + timedelta(days=1))
    rows, total = paginate(db, _query().where(*conditions), filters)
    return Page[AuditEntry](items=[_out(*row) for row in rows], total=total, limit=filters.limit,
                            offset=filters.offset)
