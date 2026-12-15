from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class SourceDocument(Base):
    __tablename__ = "source_documents"

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    accession_number: Mapped[str] = mapped_column(Text, unique=True)
    ticker: Mapped[str] = mapped_column(Text)
    cik: Mapped[str] = mapped_column(Text)
    form: Mapped[str] = mapped_column(Text)
    filing_date: Mapped[date]
    report_date: Mapped[date | None]
    primary_document: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    markdown: Mapped[str] = mapped_column(Text)
    source_sha256: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ExtractionRevision(Base):
    __tablename__ = "extraction_revisions"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("source_documents.id"))
    source_sha256: Mapped[str] = mapped_column(Text)
    artifact_sha256: Mapped[str] = mapped_column(Text, unique=True)
    version: Mapped[str] = mapped_column(Text)
    expected_chunks: Mapped[int]
    status: Mapped[str] = mapped_column(Text)
    previous_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("extraction_revisions.id")
    )


class DocumentTable(Base):
    __tablename__ = "document_tables"
    __table_args__ = (UniqueConstraint("revision_id", "table_index"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    revision_id: Mapped[UUID] = mapped_column(ForeignKey("extraction_revisions.id"))
    table_index: Mapped[int]
    data: Mapped[dict] = mapped_column(JSONB)


class FinancialFact(Base):
    __tablename__ = "financial_facts"
    __table_args__ = (UniqueConstraint("revision_id", "source_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    revision_id: Mapped[UUID] = mapped_column(ForeignKey("extraction_revisions.id"))
    source_id: Mapped[str] = mapped_column(Text)
    concept: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[Decimal | None] = mapped_column(Numeric)
    unit: Mapped[str | None] = mapped_column(Text)
    period_start: Mapped[date | None]
    period_end: Mapped[date | None]
    dimensions: Mapped[dict] = mapped_column(JSONB)
    details: Mapped[dict] = mapped_column(JSONB)


class TableFactLink(Base):
    __tablename__ = "table_fact_links"

    table_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_tables.id"), primary_key=True
    )
    row_index: Mapped[int] = mapped_column(primary_key=True)
    column_index: Mapped[int] = mapped_column(primary_key=True)
    fact_id: Mapped[UUID] = mapped_column(ForeignKey("financial_facts.id"), index=True)
    method: Mapped[str] = mapped_column(Text)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "revision_id",
            "chunk_index",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("chunk_index >= 0"),
        CheckConstraint("token_count > 0"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("source_documents.id", ondelete="CASCADE")
    )
    chunk_index: Mapped[int]
    revision_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("extraction_revisions.id")
    )
    table_id: Mapped[UUID | None] = mapped_column(ForeignKey("document_tables.id"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int]
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, server_default=text("'{}'::jsonb")
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(1536))
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('pg_catalog.english'::regconfig, content)", persisted=True
        ),
    )
