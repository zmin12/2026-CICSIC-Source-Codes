"""add account security, audit logs, and family permission scopes

Revision ID: 20260730_0007
Revises: 20260729_0006
"""

from alembic import op
import sqlalchemy as sa


revision = "20260730_0007"
down_revision = "20260729_0006"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("user") as batch:
        batch.add_column(
            sa.Column(
                "is_frozen",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(
            sa.Column(
                "failed_login_attempts",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch.add_column(sa.Column("locked_until", sa.DateTime()))
        batch.add_column(sa.Column("last_login_at", sa.DateTime()))
        batch.add_column(sa.Column("frozen_at", sa.DateTime()))
        batch.add_column(sa.Column("freeze_reason", sa.String(255)))
        batch.create_index("ix_user_is_frozen", ["is_frozen"])

    with op.batch_alter_table("relationships") as batch:
        batch.add_column(
            sa.Column(
                "can_view_medication",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.add_column(
            sa.Column(
                "can_manage_plan",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.add_column(
            sa.Column(
                "can_confirm_take",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(
            sa.Column(
                "can_manage_device",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(
            sa.Column(
                "can_view_ocr",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    with op.batch_alter_table("medicine_log") as batch:
        batch.add_column(sa.Column("actor_id", sa.Integer()))
        batch.add_column(sa.Column("actor_role", sa.String(20)))
        batch.add_column(
            sa.Column(
                "source",
                sa.String(20),
                nullable=False,
                server_default="system",
            )
        )
        batch.create_foreign_key(
            "fk_medicine_log_actor_user",
            "user",
            ["actor_id"],
            ["id"],
        )
        batch.create_index("ix_medicine_log_actor_id", ["actor_id"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime()),
        sa.Column("requested_ip", sa.String(45)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "ix_password_reset_tokens_user_id",
        "password_reset_tokens",
        ["user_id"],
    )
    op.create_index(
        "ix_password_reset_tokens_expires_at",
        "password_reset_tokens",
        ["expires_at"],
    )

    op.create_table(
        "security_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "actor_user_id",
            sa.Integer(),
            sa.ForeignKey("user.id"),
        ),
        sa.Column(
            "target_user_id",
            sa.Integer(),
            sa.ForeignKey("user.id"),
        ),
        sa.Column("event", sa.String(50), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("detail", sa.String(500)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for column in (
        "actor_user_id",
        "target_user_id",
        "event",
        "outcome",
        "created_at",
    ):
        op.create_index(
            f"ix_security_audit_logs_{column}",
            "security_audit_logs",
            [column],
        )


def downgrade():
    op.drop_table("security_audit_logs")
    op.drop_table("password_reset_tokens")

    with op.batch_alter_table("medicine_log") as batch:
        batch.drop_index("ix_medicine_log_actor_id")
        batch.drop_constraint(
            "fk_medicine_log_actor_user",
            type_="foreignkey",
        )
        batch.drop_column("source")
        batch.drop_column("actor_role")
        batch.drop_column("actor_id")

    with op.batch_alter_table("relationships") as batch:
        batch.drop_column("can_view_ocr")
        batch.drop_column("can_manage_device")
        batch.drop_column("can_confirm_take")
        batch.drop_column("can_manage_plan")
        batch.drop_column("can_view_medication")

    with op.batch_alter_table("user") as batch:
        batch.drop_index("ix_user_is_frozen")
        batch.drop_column("freeze_reason")
        batch.drop_column("frozen_at")
        batch.drop_column("last_login_at")
        batch.drop_column("locked_until")
        batch.drop_column("failed_login_attempts")
        batch.drop_column("is_frozen")
