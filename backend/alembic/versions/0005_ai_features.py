"""AI features: policy search index, resource usage metrics, recommendations with approval.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.models import Vector

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")     # also in infra/db/init.sql; test DBs need it
    op.create_table(
        "policy_chunks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("doc_id", sa.String(50), nullable=False),
        sa.Column("doc_title", sa.String(100), nullable=False),
        sa.Column("section", sa.String(100), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("corpus_hash", sa.String(64), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
    )
    op.create_table(
        "resource_usage",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("resource_id", sa.String(300), nullable=False),
        sa.Column("usage_date", sa.Date, nullable=False),
        sa.Column("size", sa.String(30), nullable=False),
        sa.Column("cpu_avg_pct", sa.Float, nullable=False),
        sa.Column("cpu_p95_pct", sa.Float, nullable=False),
        sa.Column("memory_avg_pct", sa.Float, nullable=False),
        sa.Column("hours_running", sa.Float, nullable=False),
        sa.Column("period", sa.String(30), nullable=False),
    )
    op.create_index("ix_resource_usage_resource_date", "resource_usage", ["resource_id", "usage_date"])
    op.create_table(
        "recommendations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("anomaly_id", sa.String(20), nullable=False),
        sa.Column("team", sa.String(50), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("service_name", sa.String(100), nullable=False),
        sa.Column("resource_id", sa.String(300)),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("current_size", sa.String(30)),
        sa.Column("target_size", sa.String(30)),
        sa.Column("estimated_savings", sa.Numeric(14, 2), nullable=False),
        sa.Column("savings_period", sa.String(10), nullable=False),
        sa.Column("savings_basis", sa.Text, nullable=False),
        sa.Column("explanation", sa.Text, nullable=False),
        sa.Column("evidence", JSONB, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_by", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("decided_by", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_note", sa.Text),
        sa.Column("executed_by", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("executed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'executed')",
                           name="ck_recommendations_status"),
        # The database itself refuses an approved or executed row that nobody decided on.
        sa.CheckConstraint("status = 'pending' OR decided_by IS NOT NULL",
                           name="ck_recommendations_decided"),
    )
    # At most one open recommendation per anomaly, even if two requests arrive at once.
    op.create_index("uq_recommendations_open", "recommendations", ["anomaly_id"], unique=True,
                    postgresql_where=sa.text("status IN ('pending', 'approved')"))


def downgrade() -> None:
    op.drop_table("recommendations")
    op.drop_table("resource_usage")
    op.drop_table("policy_chunks")
