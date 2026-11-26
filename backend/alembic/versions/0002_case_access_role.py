"""evaluation case access role

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("evaluation_cases", sa.Column("access_role", sa.String(20), sa.ForeignKey("roles.name"), nullable=True))


def downgrade() -> None:
    op.drop_column("evaluation_cases", "access_role")
