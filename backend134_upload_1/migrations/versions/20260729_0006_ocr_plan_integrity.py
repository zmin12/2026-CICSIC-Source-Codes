"""enforce one medication plan per OCR draft

Revision ID: 20260729_0006
Revises: 20260729_0005
"""
from alembic import op
import sqlalchemy as sa


revision = "20260729_0006"
down_revision = "20260729_0005"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("medicine_plan") as batch:
        batch.add_column(sa.Column("source_ocr_draft_id", sa.Integer()))
        batch.create_unique_constraint(
            "uq_medicine_plan_source_ocr_draft",
            ["source_ocr_draft_id"],
        )
        batch.create_index(
            "ix_medicine_plan_source_ocr_draft_id",
            ["source_ocr_draft_id"],
        )


def downgrade():
    with op.batch_alter_table("medicine_plan") as batch:
        batch.drop_index("ix_medicine_plan_source_ocr_draft_id")
        batch.drop_constraint(
            "uq_medicine_plan_source_ocr_draft",
            type_="unique",
        )
        batch.drop_column("source_ocr_draft_id")
