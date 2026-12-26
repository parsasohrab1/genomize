"""Keep pre-009 results unassigned and scope new results to one execution."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("pipeline_jobs", sa.Column(
        "results_scoped", sa.Boolean(), nullable=False, server_default=sa.false()
    ))
    op.alter_column("pipeline_jobs", "results_scoped", server_default=None)
    op.create_unique_constraint("uq_job_sample", "pipeline_jobs", ["id", "sample_id"])
    op.add_column("variants", sa.Column("pipeline_job_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_variant_job_sample", "variants", "pipeline_jobs",
        ["pipeline_job_id", "sample_id"], ["id", "sample_id"],
    )
    op.create_unique_constraint(
        "uq_variant_job_allele", "variants",
        ["pipeline_job_id", "chromosome", "position", "ref_allele", "alt_allele"],
    )
    # PostgreSQL enforces this for future writes without rewriting legacy rows.
    op.execute("ALTER TABLE variants ADD CONSTRAINT ck_new_variant_job "
               "CHECK (pipeline_job_id IS NOT NULL) NOT VALID")


def downgrade():
    op.execute("LOCK TABLE pipeline_jobs, variants IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM variants WHERE pipeline_job_id IS NOT NULL)
                OR EXISTS (SELECT FROM pipeline_jobs WHERE results_scoped) THEN
                RAISE EXCEPTION 'Cannot discard execution provenance. Restore the verified pre-009 backup.';
            END IF;
        END $$;
    """)
    op.drop_constraint("ck_new_variant_job", "variants", type_="check")
    op.drop_constraint("uq_variant_job_allele", "variants", type_="unique")
    op.drop_constraint("fk_variant_job_sample", "variants", type_="foreignkey")
    op.drop_column("variants", "pipeline_job_id")
    op.drop_constraint("uq_job_sample", "pipeline_jobs", type_="unique")
    op.drop_column("pipeline_jobs", "results_scoped")
