"""initial medicine backend schema

Revision ID: 20260728_0001
Revises:
"""
from alembic import op
import sqlalchemy as sa


revision = "20260728_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(50), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "medicines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(255)),
    )
    op.create_table(
        "user_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("real_name", sa.String(50)),
        sa.Column("age", sa.Integer()),
        sa.Column("gender", sa.String(10)),
        sa.Column("phone", sa.String(20)),
        sa.Column("address", sa.String(255)),
        sa.UniqueConstraint("user_id"),
    )
    op.create_table(
        "relationships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("elder_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("family_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("relation", sa.String(50), nullable=False),
        sa.UniqueConstraint("elder_id", "family_id", name="uq_relationship_pair"),
    )
    op.create_table(
        "device",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("device_name", sa.String(50), nullable=False),
        sa.Column("sn_code", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("last_active", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("sn_code"),
    )
    op.create_table(
        "medicine_plan",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("medicine_name", sa.String(100), nullable=False),
        sa.Column("time", sa.Time(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "medicine_cabinets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("location", sa.String(100)),
        sa.Column("status", sa.String(20)),
    )
    op.create_table(
        "medicine_box",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("device.id"), nullable=False),
        sa.Column("slot_name", sa.String(20), nullable=False),
        sa.Column("medicine_id", sa.Integer(), sa.ForeignKey("medicines.id")),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("current_amount", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("device_id", "slot_name", name="uq_device_slot"),
        sa.CheckConstraint("capacity > 0", name="ck_box_capacity_positive"),
        sa.CheckConstraint("current_amount >= 0", name="ck_box_amount_nonnegative"),
        sa.CheckConstraint(
            "current_amount <= capacity", name="ck_box_amount_within_capacity"
        ),
    )
    op.create_table(
        "medicine_task",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("medicine_plan.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("device_id", sa.Integer()),
        sa.Column("medicine_name", sa.String(100), nullable=False),
        sa.Column("scheduled_time", sa.DateTime(), nullable=False),
        sa.Column("actual_time", sa.DateTime()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "plan_id", "scheduled_time", name="uq_task_plan_scheduled_time"
        ),
    )
    op.create_table(
        "cabinet_medicines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "cabinet_id",
            sa.Integer(),
            sa.ForeignKey("medicine_cabinets.id"),
            nullable=False,
        ),
        sa.Column(
            "medicine_id", sa.Integer(), sa.ForeignKey("medicines.id"), nullable=False
        ),
        sa.UniqueConstraint(
            "cabinet_id", "medicine_id", name="uq_cabinet_medicine"
        ),
    )
    op.create_table(
        "cabinet_inventory",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "cabinet_id",
            sa.Integer(),
            sa.ForeignKey("medicine_cabinets.id"),
            nullable=False,
        ),
        sa.Column(
            "medicine_id", sa.Integer(), sa.ForeignKey("medicines.id"), nullable=False
        ),
        sa.Column("quantity", sa.Integer()),
        sa.Column("expire_date", sa.Date()),
        sa.Column("created_at", sa.DateTime()),
    )
    op.create_table(
        "medicine_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("medicine_name", sa.String(100), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("task_id", "action", name="uq_task_action_log"),
    )
    op.create_table(
        "remind_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("medicine_name", sa.String(100), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("task_id"),
    )
    op.create_table(
        "device_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("device.id"), nullable=False),
        sa.Column("event", sa.String(30), nullable=False),
        sa.Column("detail", sa.String(255)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    for table, columns in {
        "relationships": ("elder_id", "family_id"),
        "device": ("user_id",),
        "medicine_box": ("device_id", "medicine_id"),
        "medicine_cabinets": ("user_id",),
        "medicine_plan": ("user_id",),
        "medicine_task": ("plan_id", "user_id", "scheduled_time", "status"),
        "medicine_log": ("plan_id", "task_id", "user_id"),
        "remind_logs": ("plan_id", "user_id"),
        "device_logs": ("device_id", "event", "created_at"),
    }.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    for table in (
        "device_logs",
        "remind_logs",
        "medicine_log",
        "cabinet_inventory",
        "cabinet_medicines",
        "medicine_task",
        "medicine_box",
        "medicine_cabinets",
        "medicine_plan",
        "device",
        "relationships",
        "user_profiles",
        "medicines",
        "user",
    ):
        op.drop_table(table)
