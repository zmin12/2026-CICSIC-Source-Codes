"""add account deletion and user-owned medicines

Revision ID: 20260730_0008
Revises: 20260730_0007
"""

from alembic import op
import sqlalchemy as sa


revision = "20260730_0008"
down_revision = "20260730_0007"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("user") as batch:
        batch.add_column(
            sa.Column(
                "is_deleted",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(sa.Column("deleted_at", sa.DateTime()))
        batch.create_index("ix_user_is_deleted", ["is_deleted"])

    with op.batch_alter_table("medicines") as batch:
        batch.add_column(sa.Column("created_by", sa.Integer()))
        batch.add_column(
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.create_foreign_key(
            "fk_medicines_created_by_user",
            "user",
            ["created_by"],
            ["id"],
        )
        batch.create_index("ix_medicines_created_by", ["created_by"])
        batch.create_index("ix_medicines_is_active", ["is_active"])


def downgrade():
    with op.batch_alter_table("medicines") as batch:
        batch.drop_index("ix_medicines_is_active")
        batch.drop_index("ix_medicines_created_by")
        batch.drop_constraint(
            "fk_medicines_created_by_user",
            type_="foreignkey",
        )
        batch.drop_column("is_active")
        batch.drop_column("created_by")

    with op.batch_alter_table("user") as batch:
        batch.drop_index("ix_user_is_deleted")
        batch.drop_column("deleted_at")
        batch.drop_column("is_deleted")
