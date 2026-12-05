"""Initial schema: teams, users, budgets, cost tables, data quality and pipeline runs (Step B.1).

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "teams",
        sa.Column("id", sa.String(50), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("cost_center", sa.String(20), nullable=False, unique=True),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("team_id", sa.String(50), sa.ForeignKey("teams.id"), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('admin', 'finops', 'team_lead', 'viewer')", name="ck_users_role"),
    )

    op.create_table(
        "budgets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("team_id", sa.String(50), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("month", sa.Date, nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.UniqueConstraint("team_id", "month", name="uq_budgets_team_month"),
        sa.CheckConstraint("amount >= 0", name="ck_budgets_amount_non_negative"),
    )

    op.create_table(
        "daily_team_cost",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("usage_date", sa.Date, nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("team", sa.String(50), nullable=False),
        sa.Column("environment", sa.String(20), nullable=False),
        sa.Column("cost_center", sa.String(20), nullable=False),
        sa.Column("service_name", sa.String(100), nullable=False),
        sa.Column("service_category", sa.String(50), nullable=False),
        sa.Column("billed_cost", sa.Numeric(14, 6), nullable=False),
        sa.Column("effective_cost", sa.Numeric(14, 6), nullable=False),
        sa.Column("line_count", sa.Integer, nullable=False),
        sa.Column("period", sa.String(30), nullable=False),
        sa.UniqueConstraint("usage_date", "provider", "team", "environment", "cost_center", "service_name",
                            "service_category", name="uq_daily_team_cost_grain"),
    )
    op.create_index("ix_daily_team_cost_usage_date", "daily_team_cost", ["usage_date"])
    op.create_index("ix_daily_team_cost_team_date", "daily_team_cost", ["team", "usage_date"])

    op.create_table(
        "cost_anomalies",
        sa.Column("anomaly_id", sa.String(20), primary_key=True),
        sa.Column("usage_date", sa.Date, nullable=False),
        sa.Column("day_type", sa.String(10), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("team", sa.String(50), nullable=False),
        sa.Column("environment", sa.String(20), nullable=False),
        sa.Column("cost_center", sa.String(20), nullable=False),
        sa.Column("service_name", sa.String(100), nullable=False),
        sa.Column("service_category", sa.String(50), nullable=False),
        sa.Column("actual_cost", sa.Numeric(14, 4), nullable=False),
        sa.Column("expected_cost", sa.Numeric(14, 4), nullable=False),
        sa.Column("baseline_std", sa.Numeric(14, 4), nullable=False),
        sa.Column("cost_delta", sa.Numeric(14, 4), nullable=False),
        sa.Column("z_score", sa.Numeric(10, 2), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("period", sa.String(30), nullable=False),
        sa.CheckConstraint("severity IN ('medium', 'high', 'critical')", name="ck_cost_anomalies_severity"),
    )
    op.create_index("ix_cost_anomalies_usage_date", "cost_anomalies", ["usage_date"])

    op.create_table(
        "dq_results",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("check_name", sa.String(100), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("period", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("failed_rows", sa.Integer, nullable=False),
        sa.Column("total_rows", sa.Integer, nullable=False),
        sa.Column("details", sa.Text, nullable=False),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "period", "check_name", name="uq_dq_results_check"),
    )

    op.create_table(
        "pipeline_runs",
        sa.Column("run_id", sa.String(40), primary_key=True),
        sa.Column("period", sa.String(30), nullable=False),
        sa.Column("providers", sa.String(50), nullable=False),
        sa.Column("generate", sa.Boolean, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Float, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("stages", JSONB, nullable=False),
        sa.CheckConstraint("status IN ('running', 'succeeded', 'failed')", name="ck_pipeline_runs_status"),
    )
    op.create_index("ix_pipeline_runs_started_at", "pipeline_runs", ["started_at"])


def downgrade() -> None:
    # Reverse order of creation, so foreign keys never point at a dropped table.
    op.drop_table("pipeline_runs")
    op.drop_table("dq_results")
    op.drop_table("cost_anomalies")
    op.drop_table("daily_team_cost")
    op.drop_table("budgets")
    op.drop_table("users")
    op.drop_table("teams")
