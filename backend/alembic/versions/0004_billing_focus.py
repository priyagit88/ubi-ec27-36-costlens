"""billing_focus: the Silver FOCUS line items in Postgres (Step G.5).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "billing_focus",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("line_item_id", sa.String(40), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_name", sa.String(50), nullable=False),
        sa.Column("billing_account_id", sa.String(50), nullable=False),
        sa.Column("sub_account_id", sa.String(100), nullable=False),
        sa.Column("charge_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("charge_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("charge_category", sa.String(30), nullable=False),
        sa.Column("charge_description", sa.String(200), nullable=True),
        sa.Column("service_name", sa.String(100), nullable=False),
        sa.Column("service_category", sa.String(50), nullable=False),
        sa.Column("resource_id", sa.String(300), nullable=True),
        sa.Column("region_id", sa.String(50), nullable=True),
        sa.Column("consumed_quantity", sa.Numeric(18, 6), nullable=True),
        sa.Column("consumed_unit", sa.String(30), nullable=True),
        sa.Column("billed_cost", sa.Numeric(14, 6), nullable=False),
        sa.Column("effective_cost", sa.Numeric(14, 6), nullable=False),
        sa.Column("billing_currency", sa.String(3), nullable=False),
        sa.Column("tags", JSONB, nullable=True),
        sa.Column("x_team", sa.String(50), nullable=False),
        sa.Column("x_environment", sa.String(20), nullable=False),
        sa.Column("x_cost_center", sa.String(20), nullable=False),
        sa.Column("x_source_file", sa.String(200), nullable=False),
        sa.Column("period", sa.String(30), nullable=False),
        sa.UniqueConstraint("provider", "period", "line_item_id", name="uq_billing_focus_line"),
    )
    # The agent looks up one resource's usage; dashboards-style queries go by team and date.
    op.create_index("ix_billing_focus_resource_id", "billing_focus", ["resource_id"])
    op.create_index("ix_billing_focus_team_start", "billing_focus", ["x_team", "charge_period_start"])


def downgrade() -> None:
    op.drop_table("billing_focus")
