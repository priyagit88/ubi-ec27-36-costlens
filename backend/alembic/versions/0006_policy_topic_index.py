"""Index the policy document column: the assistant and the agent filter the policy search by it.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_policy_chunks_doc_id", "policy_chunks", ["doc_id"])


def downgrade() -> None:
    op.drop_index("ix_policy_chunks_doc_id", table_name="policy_chunks")
