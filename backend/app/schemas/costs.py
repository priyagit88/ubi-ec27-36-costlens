from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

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


# --- FR-S01 commitment discount simulation ---------------------------------------------------------------
class CommitmentParams(BaseModel):
    """What-if inputs: commit to `coverage` x the average daily compute spend, at `discount_pct` off."""
    coverage: float = Field(default=0.8, ge=0, le=1.5, description="commitment as a share of average "
                                                                       "daily compute spend")
    discount_pct: float = Field(default=28.0, ge=0, lt=100, description="discount of the commitment, %")
    window_days: int = Field(default=30, ge=7, le=180, description="days of history replayed")
    provider: str | None = None
    team: str | None = None


class CommitmentPoint(BaseModel):
    coverage: float
    monthly_savings: float
    utilisation: float


class CommitmentSimulation(BaseModel):
    window_start: date | None
    window_end: date | None
    days: int
    coverage: float
    discount_pct: float
    on_demand_cost: float              # compute spend in the window, as billed
    cost_with_commitment: float        # the same usage with the commitment in place
    savings: float
    savings_pct: float
    monthly_on_demand: float
    monthly_commitment: float          # what the commitment costs per month (after its discount)
    monthly_savings: float
    utilisation: float                 # share of the commitment actually used (unused part is waste)
    recommended_coverage: float        # the coverage with the largest saving in this window
    curve: list[CommitmentPoint]
    note: str
