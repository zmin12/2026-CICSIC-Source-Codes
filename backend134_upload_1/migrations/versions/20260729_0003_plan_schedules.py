"""add rich medicine schedules and task snapshots

Revision ID: 20260729_0003
Revises: 20260728_0002
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260729_0003"
down_revision = "20260728_0002"
branch_labels = None
depends_on = None


def upgrade():
    inspector = inspect(op.get_bind())
    plan_columns = {
        column["name"]
        for column in inspector.get_columns("medicine_plan")
    }
    with op.batch_alter_table("medicine_plan") as batch:
        batch.alter_column("time", existing_type=sa.Time(), nullable=True)
        if "dosage" not in plan_columns:
            batch.add_column(sa.Column("dosage", sa.String(30)))
        if "unit" not in plan_columns:
            batch.add_column(sa.Column("unit", sa.String(20)))
        if "instructions" not in plan_columns:
            batch.add_column(sa.Column("instructions", sa.String(255)))
        if "start_date" not in plan_columns:
            batch.add_column(
                sa.Column(
                    "start_date",
                    sa.Date(),
                    nullable=False,
                    server_default=sa.text("(CURRENT_DATE)"),
                )
            )
        if "end_date" not in plan_columns:
            batch.add_column(sa.Column("end_date", sa.Date()))
        if "weekdays" not in plan_columns:
            batch.add_column(
                sa.Column(
                    "weekdays",
                    sa.String(20),
                    nullable=False,
                    server_default="0,1,2,3,4,5,6",
                )
            )
        if "reminder_window_minutes" not in plan_columns:
            batch.add_column(
                sa.Column(
                    "reminder_window_minutes",
                    sa.Integer(),
                    nullable=False,
                    server_default="30",
                )
            )

    if not inspector.has_table("medicine_plan_times"):
        op.create_table(
            "medicine_plan_times",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "plan_id",
                sa.Integer(),
                sa.ForeignKey("medicine_plan.id"),
                nullable=False,
            ),
            sa.Column("time", sa.Time(), nullable=False),
            sa.UniqueConstraint(
                "plan_id",
                "time",
                name="uq_plan_schedule_time",
            ),
        )
        op.create_index(
            "ix_medicine_plan_times_plan_id",
            "medicine_plan_times",
            ["plan_id"],
        )
        op.execute(
            sa.text(
                "INSERT INTO medicine_plan_times (plan_id, time) "
                "SELECT id, time FROM medicine_plan WHERE time IS NOT NULL"
            )
        )

    task_columns = {
        column["name"]
        for column in inspect(op.get_bind()).get_columns("medicine_task")
    }
    with op.batch_alter_table("medicine_task") as batch:
        if "dosage" not in task_columns:
            batch.add_column(sa.Column("dosage", sa.String(30)))
        if "unit" not in task_columns:
            batch.add_column(sa.Column("unit", sa.String(20)))
        if "instructions" not in task_columns:
            batch.add_column(sa.Column("instructions", sa.String(255)))
        if "reminder_window_minutes" not in task_columns:
            batch.add_column(
                sa.Column(
                    "reminder_window_minutes",
                    sa.Integer(),
                    nullable=False,
                    server_default="30",
                )
            )


def downgrade():
    with op.batch_alter_table("medicine_task") as batch:
        batch.drop_column("reminder_window_minutes")
        batch.drop_column("instructions")
        batch.drop_column("unit")
        batch.drop_column("dosage")

    op.drop_table("medicine_plan_times")

    with op.batch_alter_table("medicine_plan") as batch:
        batch.drop_column("reminder_window_minutes")
        batch.drop_column("weekdays")
        batch.drop_column("end_date")
        batch.drop_column("start_date")
        batch.drop_column("instructions")
        batch.drop_column("unit")
        batch.drop_column("dosage")
        batch.alter_column("time", existing_type=sa.Time(), nullable=False)
