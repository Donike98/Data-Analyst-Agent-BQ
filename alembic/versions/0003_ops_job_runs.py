"""ops_job_runs — audit trail for learning-loop jobs (sync, eval)."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_ops_job_runs"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ops_job_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("records_in", sa.Integer(), server_default="0", nullable=False),
        sa.Column("records_out", sa.Integer(), server_default="0", nullable=False),
        sa.Column("details_json", sa.Text(), server_default="{}", nullable=False),
        sa.Column("error_message", sa.Text(), server_default="", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ops_job_runs_job_type", "ops_job_runs", ["job_type"])
    op.create_index("ix_ops_job_runs_started_at", "ops_job_runs", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_ops_job_runs_started_at", table_name="ops_job_runs")
    op.drop_index("ix_ops_job_runs_job_type", table_name="ops_job_runs")
    op.drop_table("ops_job_runs")
