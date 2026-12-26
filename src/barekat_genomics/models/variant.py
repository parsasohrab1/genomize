"""Genomic variant model."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from barekat_genomics.core.database import Base


class Variant(Base):
    __tablename__ = "variants"

    __table_args__ = (
        ForeignKeyConstraint(
            ["pipeline_job_id", "sample_id"], ["pipeline_jobs.id", "pipeline_jobs.sample_id"],
            name="fk_variant_job_sample",
        ),
        UniqueConstraint(
            "pipeline_job_id", "chromosome", "position", "ref_allele", "alt_allele",
            name="uq_variant_job_allele",
        ),
    )
    # NULL preserves pre-009 rows whose original execution cannot be proven.
    pipeline_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sample_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sequencing_samples.id"), nullable=False, index=True
    )
    chromosome: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    ref_allele: Mapped[str] = mapped_column(String(500), nullable=False)
    alt_allele: Mapped[str] = mapped_column(String(500), nullable=False)
    variant_type: Mapped[str] = mapped_column(String(20), nullable=False)  # SNP, INDEL
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    depth: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rs_id: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    sample: Mapped["SequencingSample"] = relationship(back_populates="variants")
    annotations: Mapped[list["VariantAnnotation"]] = relationship(back_populates="variant")


class VariantAnnotation(Base):
    __tablename__ = "variant_annotations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("variants.id"), nullable=False, index=True
    )
    gene: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    consequence: Mapped[str | None] = mapped_column(String(100), nullable=True)
    clinical_significance: Mapped[str | None] = mapped_column(String(50), nullable=True)
    pharmacogenomic_effect: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ml_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ml_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    requires_genetic_review: Mapped[bool] = mapped_column(default=False)
    review_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    variant: Mapped["Variant"] = relationship(back_populates="annotations")


from barekat_genomics.models.sample import SequencingSample  # noqa: E402
