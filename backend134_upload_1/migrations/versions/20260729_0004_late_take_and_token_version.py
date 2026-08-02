"""add configurable late take and token version

Revision ID: 20260729_0004
Revises: 20260729_0003
"""
from alembic import op
import sqlalchemy as sa


revision = "20260729_0004"
down_revision = "20260729_0003"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("user") as batch:
        batch.add_column(
            sa.Column(
                "token_version",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
    with op.batch_alter_table("medicine_plan") as batch:
        batch.add_column(
            sa.Column(
                "allow_late_take",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(sa.Column("late_take_window_minutes", sa.Integer()))
    with op.batch_alter_table("medicine_task") as batch:
        batch.add_column(
            sa.Column(
                "allow_late_take",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(sa.Column("late_take_window_minutes", sa.Integer()))


def downgrade():
    with op.batch_alter_table("medicine_task") as batch:
        batch.drop_column("late_take_window_minutes")
        batch.drop_column("allow_late_take")
    with op.batch_alter_table("medicine_plan") as batch:
        batch.drop_column("late_take_window_minutes")
        batch.drop_column("allow_late_take")
    with op.batch_alter_table("user") as batch:
        batch.drop_column("token_version")
