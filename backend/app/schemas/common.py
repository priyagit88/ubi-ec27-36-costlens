"""Shared request/response shapes for list endpoints (decisions.md D-047)."""

from pydantic import BaseModel, Field

DEFAULT_LIMIT = 50
MAX_LIMIT = 500


class PageParams(BaseModel):
    """?limit=&offset= on every list endpoint. List filter models extend this."""

    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT)
    offset: int = Field(default=0, ge=0)


class SearchParams(PageParams):
    q: str | None = Field(default=None, max_length=100, description="Text search, case-insensitive")


class Page[T](BaseModel):
    """One page of a list: `items` plus what the client needs for "Showing 51-100 of 312"."""

    items: list[T]
    total: int          # rows matching the filters, across all pages
    limit: int
    offset: int
