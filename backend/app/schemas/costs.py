from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import Page, SearchParams

GroupBy = Literal["day", "provider", "team", "environment", "service_category", "service_name"]
Measure = Literal["billed", "effective"]
CostSort = Literal["date_desc", "date_asc", "cost_desc", "cost_asc"]


class CostFilters(BaseModel):
    start: date | None = None
    end: date | None = None
    provider: str | None = None
    team: str | None = None
    environment: str | None = None
    service_category: str | None = None
    measure: Measure = "billed"


class CostListFilters(SearchParams):
    """GET /costs?team=&service= (§6.2): the Gold daily rows, filtered, searched, sorted, paged."""

    start: date | None = None
    end: date | None = None
    provider: str | None = None
    team: str | None = None
    environment: str | None = None
    service_category: str | None = None
    service: str | None = None          # exact service name, e.g. "Amazon EC2"
    sort: CostSort = "date_desc"


class CostRow(BaseModel):
    usage_date: date
    provider: str
    team: str
    environment: str
    service_name: str
    service_category: str
    billed_cost: float
    effective_cost: float


class CostPage(Page[CostRow]):
    billed_total: float                 # sums over every matching row, not just this page
    effective_total: float


class CostSummary(BaseModel):
    measure: Measure
    total_cost: float
    billed_cost: float
    effective_cost: float
    discount_savings: float        # billed - effective: what negotiated discounts saved
    days: int
    daily_average: float
    teams: int
    services: int
    first_day: date | None
    last_day: date | None


class BreakdownItem(BaseModel):
    key: str
    split: str | None = None
    cost: float


class CostBreakdown(BaseModel):
    group_by: GroupBy
    split_by: GroupBy | None
    measure: Measure
    items: list[BreakdownItem]


class FilterOptions(BaseModel):
    first_day: date | None
    last_day: date | None
    providers: list[str]
    teams: list[str]
    environments: list[str]
    service_categories: list[str]
    services: list[str]


class UntaggedMonth(BaseModel):
    month: date
    untagged_cost: float
    total_cost: float
    share: float                   # untagged / total, e.g. 0.055 = 5.5%


class UntaggedService(BaseModel):
    service_name: str
    provider: str
    cost: float


class UntaggedReport(BaseModel):
    untagged_cost: float
    total_cost: float
    share: float
    months: list[UntaggedMonth]
    top_services: list[UntaggedService]
