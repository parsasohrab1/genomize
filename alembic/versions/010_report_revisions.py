"""Preserve finalized reports and link corrections to the previous version."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def upgrade():
    table = "genomic_reports"
    op.add_column(table, sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column(table, sa.Column("previous_report_id", UUID(as_uuid=True), sa.ForeignKey("genomic_reports.id")))
    op.add_column(table, sa.Column("revision_reason", sa.Text()))
    op.add_column(table, sa.Column("revised_by", UUID(as_uuid=True), sa.ForeignKey("users.id")))
    op.add_column(table, sa.Column("approval_snapshot", sa.JSON()))
    op.create_unique_constraint("uq_report_child", table, ["previous_report_id"])
    op.execute("""
        CREATE FUNCTION protect_final_report() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status = 'completed' THEN
                RAISE EXCEPTION 'Final reports are immutable' USING ERRCODE = '23514';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER protect_final_report BEFORE UPDATE OR DELETE ON genomic_reports
        FOR EACH ROW EXECUTE FUNCTION protect_final_report()
    """)


def downgrade():
    op.execute("LOCK TABLE genomic_reports IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM genomic_reports WHERE previous_report_id IS NOT NULL
                       OR approval_snapshot IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot discard report history';
            END IF;
        END $$;
    """)
    op.execute("DROP TRIGGER protect_final_report ON genomic_reports")
    op.execute("DROP FUNCTION protect_final_report()")
    for name in ("approval_snapshot", "revised_by", "revision_reason", "previous_report_id", "revision"):
        op.drop_column("genomic_reports", name)
