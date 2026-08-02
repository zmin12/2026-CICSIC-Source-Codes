"""add multi-member households

Revision ID: 20260728_0002
Revises: 20260728_0001
"""
from alembic import op
import sqlalchemy as sa


revision = "20260728_0002"
down_revision = "20260728_0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "households",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("invite_code_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("invite_code_hash"),
    )
    op.create_index("ix_households_owner_id", "households", ["owner_id"])

    op.create_table(
        "household_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "household_id",
            sa.Integer(),
            sa.ForeignKey("households.id"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("joined_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "household_id", "user_id", name="uq_household_member"
        ),
    )
    op.create_index(
        "ix_household_members_household_id",
        "household_members",
        ["household_id"],
    )
    op.create_index(
        "ix_household_members_user_id", "household_members", ["user_id"]
    )
    op.create_index(
        "ix_household_members_status", "household_members", ["status"]
    )


def downgrade():
    op.drop_table("household_members")
    op.drop_table("households")
