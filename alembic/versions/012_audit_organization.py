"""Attribute new audit events to the active organization without guessing historical ownership."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("audit_logs", sa.Column("organization_id", UUID(as_uuid=True), nullable=True))
    op.create_index("ix_audit_logs_organization_id", "audit_logs", ["organization_id"])


def downgrade():
    op.execute("LOCK TABLE audit_logs IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM audit_logs WHERE organization_id IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot remove audit organization history';
            END IF;
        END $$;
    """)
    op.drop_index("ix_audit_logs_organization_id", table_name="audit_logs")
    op.drop_column("audit_logs", "organization_id")
