"""Add persisted analytics snapshots.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30

Creates ``analytics_records`` so the Phase 5 analytics view can store summary
records alongside forecast and anomaly history. The live analytics response is
still computed from the source tables; a snapshot records the totals at the
time it was saved.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analytics_records",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("start_timestamp", sa.DateTime(), nullable=True),
        sa.Column("end_timestamp", sa.DateTime(), nullable=True),
        sa.Column("total_observations", sa.BigInteger(), nullable=False),
        sa.Column(
            "total_consumption_kwh",
            sa.Numeric(precision=18, scale=9),
            nullable=False,
        ),
        sa.Column(
            "average_consumption_kwh",
            sa.Numeric(precision=18, scale=9),
            nullable=False,
        ),
        sa.Column(
            "peak_consumption_kwh",
            sa.Numeric(precision=18, scale=9),
            nullable=False,
        ),
        sa.Column("forecast_count", sa.BigInteger(), nullable=False),
        sa.Column("anomaly_count", sa.BigInteger(), nullable=False),
        sa.Column(
            "anomaly_percentage",
            sa.Numeric(precision=8, scale=4),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=120), nullable=True),
        sa.CheckConstraint(
            "total_observations >= 0",
            name="ck_analytics_records_total_observations_non_negative",
        ),
        sa.CheckConstraint(
            "total_consumption_kwh >= 0",
            name="ck_analytics_records_total_consumption_non_negative",
        ),
        sa.CheckConstraint(
            "average_consumption_kwh >= 0",
            name="ck_analytics_records_average_consumption_non_negative",
        ),
        sa.CheckConstraint(
            "peak_consumption_kwh >= 0",
            name="ck_analytics_records_peak_consumption_non_negative",
        ),
        sa.CheckConstraint(
            "forecast_count >= 0",
            name="ck_analytics_records_forecast_count_non_negative",
        ),
        sa.CheckConstraint(
            "anomaly_count >= 0",
            name="ck_analytics_records_anomaly_count_non_negative",
        ),
        sa.CheckConstraint(
            "anomaly_percentage >= 0 AND anomaly_percentage <= 100",
            name="ck_analytics_records_anomaly_percentage_range",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_analytics_records_created_at"),
        "analytics_records",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analytics_records_start_timestamp"),
        "analytics_records",
        ["start_timestamp"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_analytics_records_start_timestamp"),
        table_name="analytics_records",
    )
    op.drop_index(
        op.f("ix_analytics_records_created_at"),
        table_name="analytics_records",
    )
    op.drop_table("analytics_records")
