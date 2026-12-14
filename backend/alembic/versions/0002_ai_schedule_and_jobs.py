"""Add per-machine AI schedule, AIAnalysisJob table, and Alert.source.

Revision ID: 0002_ai_schedule_and_jobs
Revises: 0001_initial_schema
Create Date: 2026-12-14
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_ai_schedule_and_jobs"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "machines",
        sa.Column("ai_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "machines",
        sa.Column("ai_interval_minutes", sa.Integer(), nullable=False, server_default="1440"),
    )
    op.add_column(
        "machines",
        sa.Column(
            "ai_fast_track_on_critical",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "machines",
        sa.Column("last_ai_run_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "machines",
        sa.Column("next_ai_run_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_machines_next_ai_run_at", "machines", ["next_ai_run_at"])

    op.add_column(
        "alerts",
        sa.Column("source", sa.String(length=32), nullable=False, server_default="ai"),
    )
    op.create_index("ix_alerts_source", "alerts", ["source"])

    op.create_table(
        "ai_analysis_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("trigger", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("readings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prediction_id", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["machine_id"], ["machines.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["prediction_id"], ["ai_predictions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_analysis_jobs_machine_id", "ai_analysis_jobs", ["machine_id"])
    op.create_index("ix_ai_analysis_jobs_status", "ai_analysis_jobs", ["status"])
    op.create_index("ix_ai_analysis_jobs_created_at", "ai_analysis_jobs", ["created_at"])


def downgrade() -> None:
    op.drop_table("ai_analysis_jobs")
    op.drop_index("ix_alerts_source", table_name="alerts")
    op.drop_column("alerts", "source")
    op.drop_index("ix_machines_next_ai_run_at", table_name="machines")
    op.drop_column("machines", "next_ai_run_at")
    op.drop_column("machines", "last_ai_run_at")
    op.drop_column("machines", "ai_fast_track_on_critical")
    op.drop_column("machines", "ai_interval_minutes")
    op.drop_column("machines", "ai_enabled")
