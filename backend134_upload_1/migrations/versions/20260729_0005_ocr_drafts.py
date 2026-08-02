"""add user-confirmed OCR medication drafts

Revision ID: 20260729_0005
Revises: 20260729_0004
"""
from alembic import op
import sqlalchemy as sa


revision = "20260729_0005"
down_revision = "20260729_0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ocr_drafts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("elder_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(50), nullable=False),
        sa.Column("file_key", sa.String(255), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("raw_text", sa.Text()),
        sa.Column("lines_json", sa.JSON()),
        sa.Column("extracted_json", sa.JSON()),
        sa.Column("confidence_json", sa.JSON()),
        sa.Column("warnings_json", sa.JSON()),
        sa.Column("error_message", sa.Text()),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("medicine_plan.id")),
        sa.Column("consent_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("file_key"),
    )
    for column in ("created_by", "elder_id", "file_sha256", "status"):
        op.create_index(f"ix_ocr_drafts_{column}", "ocr_drafts", [column])

def downgrade():
    op.drop_table("ocr_drafts")
