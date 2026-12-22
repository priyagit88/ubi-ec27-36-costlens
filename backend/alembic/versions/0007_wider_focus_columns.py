"""Wider text and quantity columns for real FOCUS exports.

The FinOps Foundation's 100,000-row FOCUS sample has Azure billing account ids of 52 characters, resource
ids over 300, long charge descriptions and a Google Cloud quantity of 6 trillion. The first widths were
sized for the synthetic data only.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

# table -> column -> (old type, new type)
CHANGES = {
    "billing_focus": {
        "provider_name": (sa.String(50), sa.String(100)),
        "billing_account_id": (sa.String(50), sa.String(200)),
        "sub_account_id": (sa.String(100), sa.String(200)),
        "charge_category": (sa.String(30), sa.String(50)),
        "charge_description": (sa.String(200), sa.String(1000)),
        "service_name": (sa.String(100), sa.String(200)),
        "service_category": (sa.String(50), sa.String(100)),
        "resource_id": (sa.String(300), sa.String(1024)),
        "region_id": (sa.String(50), sa.String(100)),
        "consumed_quantity": (sa.Numeric(18, 6), sa.Numeric(30, 6)),
        "consumed_unit": (sa.String(30), sa.String(100)),
        "x_team": (sa.String(50), sa.String(100)),
        "x_environment": (sa.String(20), sa.String(50)),
        "x_cost_center": (sa.String(20), sa.String(100)),
        "x_source_file": (sa.String(200), sa.String(300)),
    },
    "daily_team_cost": {
        "team": (sa.String(50), sa.String(100)),
        "environment": (sa.String(20), sa.String(50)),
        "cost_center": (sa.String(20), sa.String(100)),
        "service_name": (sa.String(100), sa.String(200)),
        "service_category": (sa.String(50), sa.String(100)),
    },
    "cost_anomalies": {
        "team": (sa.String(50), sa.String(100)),
        "environment": (sa.String(20), sa.String(50)),
        "cost_center": (sa.String(20), sa.String(100)),
        "service_name": (sa.String(100), sa.String(200)),
        "service_category": (sa.String(50), sa.String(100)),
    },
    "recommendations": {
        "team": (sa.String(50), sa.String(100)),
        "service_name": (sa.String(100), sa.String(200)),
        "resource_id": (sa.String(300), sa.String(1024)),
    },
    "resource_usage": {
        "resource_id": (sa.String(300), sa.String(1024)),
    },
}


def upgrade() -> None:
    for table, columns in CHANGES.items():
        with op.batch_alter_table(table) as batch:
            for column, (old, new) in columns.items():
                batch.alter_column(column, type_=new, existing_type=old)


def downgrade() -> None:
    # Narrowing fails if longer values were loaded since; delete those rows (or reload) first.
    for table, columns in CHANGES.items():
        with op.batch_alter_table(table) as batch:
            for column, (old, new) in columns.items():
                batch.alter_column(column, type_=old, existing_type=new)
