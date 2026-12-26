"""Persist delivery deadlines and the bounded retry counter."""
import sqlalchemy as sa
from alembic import op

revision = "011"
down_revision = "010"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("pipeline_jobs", sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("pipeline_jobs", sa.Column("recover_at", sa.DateTime(timezone=True)))
    op.create_index("ix_pipeline_jobs_recover_at", "pipeline_jobs", ["recover_at"])


def downgrade():
    op.execute("LOCK TABLE pipeline_jobs IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pipeline_jobs WHERE recover_at IS NOT NULL OR retry_count > 0) THEN
                RAISE EXCEPTION 'Cannot remove active recovery state or retry history';
            END IF;
        END $$;
    """)
    op.drop_index("ix_pipeline_jobs_recover_at", table_name="pipeline_jobs")
    op.drop_column("pipeline_jobs", "recover_at")
    op.drop_column("pipeline_jobs", "retry_count")
