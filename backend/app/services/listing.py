"""Helpers shared by list endpoints: text search and pagination (decisions.md D-047)."""

from collections.abc import Sequence

from sqlalchemy import ColumnElement, Row, Select, func, or_, select
from sqlalchemy.orm import Session

from app.schemas.common import PageParams


def text_search(q: str | None, columns: Sequence) -> list[ColumnElement[bool]]:
    """`q` matches if any of the columns contains it (case-insensitive). Empty q -> no condition.

    % and _ are escaped, so a search for "50%" means the text "50%", not a wildcard."""
    text = (q or "").strip()
    if not text:
        return []
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return [or_(*(column.ilike(f"%{escaped}%", escape="\\") for column in columns))]


def paginate(db: Session, query: Select, params: PageParams) -> tuple[list[Row], int]:
    """Run one page of `query` (which must already be ordered) and count all its rows."""
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = list(db.execute(query.limit(params.limit).offset(params.offset)))
    return rows, total
