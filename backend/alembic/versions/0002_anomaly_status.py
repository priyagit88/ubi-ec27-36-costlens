"""Anomaly review workflow: status (open/acknowledged/resolved), note, who changed it and when (Step B.7).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing rows get status "open" through the server default.
    op.add_column("cost_anomalies", sa.Column("status", sa.String(20), nullable=False, server_default="open"))
    op.add_column("cost_anomalies", sa.Column("note", sa.Text, nullable=True))
    op.add_column("cost_anomalies", sa.Column("status_updated_by", sa.Integer, nullable=True))
    op.add_column("cost_anomalies", sa.Column("status_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_cost_anomalies_status_updated_by", "cost_anomalies", "users",
                          ["status_updated_by"], ["id"])
    op.create_check_constraint("ck_cost_anomalies_status", "cost_anomalies",
                               "status IN ('open', 'acknowledged', 'resolved')")


def downgrade() -> None:
    op.drop_constraint("ck_cost_anomalies_status", "cost_anomalies", type_="check")
    op.drop_constraint("fk_cost_anomalies_status_updated_by", "cost_anomalies", type_="foreignkey")
    op.drop_column("cost_anomalies", "status_updated_at")
    op.drop_column("cost_anomalies", "status_updated_by")
    op.drop_column("cost_anomalies", "note")
    op.drop_column("cost_anomalies", "status")
