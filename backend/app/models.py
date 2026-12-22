"""Database tables (SQLAlchemy 2.0 ORM). The schema itself is created by Alembic migrations
(backend/alembic/versions), never by create_all(), so every change is versioned (decisions.md D-034).

Cost tables mirror the pipeline's Gold output (pipelines/gold.py, pipelines/anomalies.py).
`team` in the cost tables is plain text, not a foreign key, because untagged spend has team "untagged".
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

ROLES = ("admin", "finops", "team_lead", "viewer")
SEVERITIES = ("medium", "high", "critical")
ANOMALY_STATUSES = ("open", "acknowledged", "resolved")
RUN_STATUSES = ("running", "succeeded", "failed")
RECOMMENDATION_STATUSES = ("pending", "approved", "rejected", "executed")


class Vector(UserDefinedType):
    """pgvector's `vector(n)` column, without an extra dependency: values travel as "[1.0,2.0,...]"."""

    cache_ok = True

    def __init__(self, dim: int | None = None):
        self.dim = int(dim) if dim else None

    def get_col_spec(self, **kwargs) -> str:
        return f"vector({self.dim})" if self.dim else "vector"

    def bind_processor(self, dialect):
        return lambda value: None if value is None else "[" + ",".join(map(str, value)) + "]"

    def result_processor(self, dialect, coltype):
        return lambda value: None if value is None else [float(x) for x in value[1:-1].split(",")]


ischema_names["vector"] = Vector      # so reading the live schema recognises the column type


class Base(DeclarativeBase):
    pass


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)          # e.g. "payments"
    name: Mapped[str] = mapped_column(String(100))                          # e.g. "Payments"
    cost_center: Mapped[str] = mapped_column(String(20), unique=True)       # e.g. "CC-1001"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(f"role IN {ROLES}", name="ck_users_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    # team_lead / viewer belong to one team; admin / finops see every team, so it may be empty.
    team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("team_id", "month", name="uq_budgets_team_month"),
        CheckConstraint("amount >= 0", name="ck_budgets_amount_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[str] = mapped_column(ForeignKey("teams.id"))
    month: Mapped[date] = mapped_column(Date)                               # first day of the month
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), server_default="USD")


class DailyTeamCost(Base):
    """Gold daily_team_cost: one row per day + provider + team + environment + service."""

    __tablename__ = "daily_team_cost"
    __table_args__ = (
        UniqueConstraint("usage_date", "provider", "team", "environment", "cost_center", "service_name",
                         "service_category", name="uq_daily_team_cost_grain"),
        Index("ix_daily_team_cost_team_date", "team", "usage_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    usage_date: Mapped[date] = mapped_column(Date, index=True)
    provider: Mapped[str] = mapped_column(String(20))
    team: Mapped[str] = mapped_column(String(100))
    environment: Mapped[str] = mapped_column(String(50))
    cost_center: Mapped[str] = mapped_column(String(100))
    service_name: Mapped[str] = mapped_column(String(200))
    service_category: Mapped[str] = mapped_column(String(100))
    billed_cost: Mapped[Decimal] = mapped_column(Numeric(14, 6))            # Gold rounds to 6 decimals
    effective_cost: Mapped[Decimal] = mapped_column(Numeric(14, 6))
    line_count: Mapped[int] = mapped_column(Integer)
    period: Mapped[str] = mapped_column(String(30))     # pipeline partition, so a reload replaces it


class CostAnomaly(Base):
    """Gold cost_anomalies: one row per flagged day of a series, plus the review status set by users.
    The pipeline refreshes the numbers but never touches the status columns (decisions.md D-040)."""

    __tablename__ = "cost_anomalies"
    __table_args__ = (
        CheckConstraint(f"severity IN {SEVERITIES}", name="ck_cost_anomalies_severity"),
        CheckConstraint(f"status IN {ANOMALY_STATUSES}", name="ck_cost_anomalies_status"),
    )

    anomaly_id: Mapped[str] = mapped_column(String(20), primary_key=True)  # stable "anom-<12 hex>"
    usage_date: Mapped[date] = mapped_column(Date, index=True)
    day_type: Mapped[str] = mapped_column(String(10))                       # weekday | weekend
    provider: Mapped[str] = mapped_column(String(20))
    team: Mapped[str] = mapped_column(String(100))
    environment: Mapped[str] = mapped_column(String(50))
    cost_center: Mapped[str] = mapped_column(String(100))
    service_name: Mapped[str] = mapped_column(String(200))
    service_category: Mapped[str] = mapped_column(String(100))
    actual_cost: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    expected_cost: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    baseline_std: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    cost_delta: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    z_score: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    severity: Mapped[str] = mapped_column(String(10))
    period: Mapped[str] = mapped_column(String(30))
    # Review workflow (migration 0002)
    status: Mapped[str] = mapped_column(String(20), server_default="open")
    note: Mapped[str | None] = mapped_column(Text)
    status_updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DqResult(Base):
    """Latest data quality result per provider + period + check (pipelines/quality.py)."""

    __tablename__ = "dq_results"
    __table_args__ = (UniqueConstraint("provider", "period", "check_name", name="uq_dq_results_check"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    check_name: Mapped[str] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(20))
    period: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(10))                       # error | warning
    status: Mapped[str] = mapped_column(String(10))                         # pass | fail | warn
    failed_rows: Mapped[int] = mapped_column(Integer)
    total_rows: Mapped[int] = mapped_column(Integer)
    details: Mapped[str] = mapped_column(Text)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PipelineRun(Base):
    """One row per pipeline run record (quality/pipeline_runs/<run_id>.json, decisions.md D-031)."""

    __tablename__ = "pipeline_runs"
    __table_args__ = (CheckConstraint(f"status IN {RUN_STATUSES}", name="ck_pipeline_runs_status"),)

    run_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    period: Mapped[str] = mapped_column(String(30))
    providers: Mapped[str] = mapped_column(String(50))                      # e.g. "aws,azure"
    generate: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    error: Mapped[str | None] = mapped_column(Text)
    stages: Mapped[list] = mapped_column(JSONB)                             # per-stage status/seconds/summary


class AuditLog(Base):
    """Append-only audit trail (decisions.md D-046): who did what to which item, when, from what to what.

    Written in the same transaction as the change it records, so a change can't happen without its row.
    A database trigger (migration 0003) rejects UPDATE, DELETE and TRUNCATE, so the trail can't be rewritten.
    """

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)    # every action has an actor
    action: Mapped[str] = mapped_column(String(50), index=True)    # e.g. "anomaly.status_changed"
    entity_type: Mapped[str] = mapped_column(String(30))            # e.g. "anomaly", later "recommendation"
    entity_id: Mapped[str] = mapped_column(String(64))
    old_value: Mapped[dict | None] = mapped_column(JSONB)           # the changed fields before ...
    new_value: Mapped[dict | None] = mapped_column(JSONB)           # ... and after
    note: Mapped[str | None] = mapped_column(Text)


class BillingFocus(Base):
    """Silver billing_focus: one row per billing line item in FOCUS form (decisions.md D-048), ~50k per
    provider for 90 days. Loaded by the pipeline's publish stage; the API reads it, never writes it.

    Columns are the Silver (FOCUS) columns in snake_case: BilledCost -> billed_cost, ServiceName ->
    service_name, ResourceId -> resource_id, ChargePeriodStart -> charge_period_start, Tags -> tags, ...
    Our own extensions keep FOCUS's `x_` prefix (x_team, x_environment, ...).
    `provider` (aws | azure) and `period` are the pipeline partition, so a reload replaces exactly them.
    """

    __tablename__ = "billing_focus"
    __table_args__ = (
        UniqueConstraint("provider", "period", "line_item_id", name="uq_billing_focus_line"),
        Index("ix_billing_focus_team_start", "x_team", "charge_period_start"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    line_item_id: Mapped[str] = mapped_column(String(40))                   # x_LineItemId
    provider: Mapped[str] = mapped_column(String(20))
    provider_name: Mapped[str] = mapped_column(String(100))
    billing_account_id: Mapped[str] = mapped_column(String(200))
    sub_account_id: Mapped[str] = mapped_column(String(200))
    charge_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    charge_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    charge_category: Mapped[str] = mapped_column(String(50))
    charge_description: Mapped[str | None] = mapped_column(String(1000))
    service_name: Mapped[str] = mapped_column(String(200))
    service_category: Mapped[str] = mapped_column(String(100))
    resource_id: Mapped[str | None] = mapped_column(String(1024), index=True)
    region_id: Mapped[str | None] = mapped_column(String(100))
    consumed_quantity: Mapped[Decimal | None] = mapped_column(Numeric(30, 6))
    consumed_unit: Mapped[str | None] = mapped_column(String(100))
    billed_cost: Mapped[Decimal] = mapped_column(Numeric(14, 6))
    effective_cost: Mapped[Decimal] = mapped_column(Numeric(14, 6))
    billing_currency: Mapped[str] = mapped_column(String(3))
    tags: Mapped[dict | None] = mapped_column(JSONB)
    x_team: Mapped[str] = mapped_column(String(100))
    x_environment: Mapped[str] = mapped_column(String(50))
    x_cost_center: Mapped[str] = mapped_column(String(100))
    x_source_file: Mapped[str] = mapped_column(String(300))
    period: Mapped[str] = mapped_column(String(30))


class PolicyChunk(Base):
    """One section of a policy document with its embedding (ai/policy.py). Rebuilt when the text changes."""

    __tablename__ = "policy_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(50), index=True)    # the search's metadata filter
    doc_title: Mapped[str] = mapped_column(String(100))
    section: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)
    corpus_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(Vector(768))


class ResourceUsage(Base):
    """Daily utilisation per resizable resource, loaded by the pipeline's publish stage."""

    __tablename__ = "resource_usage"
    __table_args__ = (Index("ix_resource_usage_resource_date", "resource_id", "usage_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    resource_id: Mapped[str] = mapped_column(String(1024))
    usage_date: Mapped[date] = mapped_column(Date)
    size: Mapped[str] = mapped_column(String(30))
    cpu_avg_pct: Mapped[float] = mapped_column(Float)
    cpu_p95_pct: Mapped[float] = mapped_column(Float)
    memory_avg_pct: Mapped[float] = mapped_column(Float)
    hours_running: Mapped[float] = mapped_column(Float)
    period: Mapped[str] = mapped_column(String(30))


class Recommendation(Base):
    """A drafted optimisation action and its approval. anomaly_id is not a foreign key: the pipeline may
    drop an anomaly on a re-run, and the decision history has to stay."""

    __tablename__ = "recommendations"
    __table_args__ = (
        CheckConstraint(f"status IN {RECOMMENDATION_STATUSES}", name="ck_recommendations_status"),
        CheckConstraint("status = 'pending' OR decided_by IS NOT NULL", name="ck_recommendations_decided"),
        Index("uq_recommendations_open", "anomaly_id", unique=True,
              postgresql_where=text("status IN ('pending', 'approved')")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    anomaly_id: Mapped[str] = mapped_column(String(20))
    team: Mapped[str] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(20))
    service_name: Mapped[str] = mapped_column(String(200))
    resource_id: Mapped[str | None] = mapped_column(String(1024))
    action: Mapped[str] = mapped_column(String(20))
    current_size: Mapped[str | None] = mapped_column(String(30))
    target_size: Mapped[str | None] = mapped_column(String(30))
    estimated_savings: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    savings_period: Mapped[str] = mapped_column(String(10))
    savings_basis: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), server_default="pending")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
    executed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
