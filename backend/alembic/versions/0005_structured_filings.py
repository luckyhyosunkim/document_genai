"""Versioned SEC tables and financial evidence."""

from alembic import op

revision = "0005_structured_filings"
down_revision = "0004_first_message_thread_title"


def upgrade() -> None:
    op.execute("""
        SET LOCAL search_path TO public, extensions;
        ALTER TABLE public.source_documents ADD COLUMN source_sha256 text;
        CREATE TABLE public.extraction_revisions (
            id uuid PRIMARY KEY,
            document_id uuid NOT NULL REFERENCES public.source_documents,
            source_sha256 text NOT NULL,
            artifact_sha256 text NOT NULL UNIQUE,
            version text NOT NULL,
            expected_chunks integer NOT NULL CHECK (expected_chunks > 0),
            status text NOT NULL,
            previous_id uuid REFERENCES public.extraction_revisions
        );
        CREATE UNIQUE INDEX one_active_extraction ON public.extraction_revisions(document_id)
            WHERE status = 'active';
        CREATE TABLE public.document_tables (
            id uuid PRIMARY KEY,
            revision_id uuid NOT NULL REFERENCES public.extraction_revisions,
            table_index integer NOT NULL,
            data jsonb NOT NULL,
            UNIQUE(revision_id, table_index)
        );
        CREATE TABLE public.financial_facts (
            id uuid PRIMARY KEY,
            revision_id uuid NOT NULL REFERENCES public.extraction_revisions,
            source_id text NOT NULL, concept text, amount numeric, unit text,
            period_start date, period_end date, dimensions jsonb NOT NULL, details jsonb NOT NULL,
            UNIQUE(revision_id, source_id)
        );
        CREATE TABLE public.table_fact_links (
            table_id uuid REFERENCES public.document_tables,
            row_index integer, column_index integer,
            fact_id uuid NOT NULL REFERENCES public.financial_facts,
            method text NOT NULL,
            PRIMARY KEY(table_id, row_index, column_index)
        );
        CREATE INDEX ix_table_fact_links_fact_id ON public.table_fact_links(fact_id);
        ALTER TABLE public.document_chunks
            DROP CONSTRAINT document_chunks_document_id_chunk_index_key,
            ADD COLUMN revision_id uuid REFERENCES public.extraction_revisions,
            ADD COLUMN table_id uuid REFERENCES public.document_tables,
            ADD COLUMN active boolean NOT NULL DEFAULT true,
            ADD UNIQUE NULLS NOT DISTINCT (document_id, revision_id, chunk_index);
        CREATE UNIQUE INDEX active_chunk_position ON public.document_chunks(document_id, chunk_index)
            WHERE active;
        DROP INDEX public.ix_document_chunks_embedding_hnsw;
        CREATE INDEX ix_document_chunks_embedding_hnsw ON public.document_chunks
            USING hnsw (embedding vector_cosine_ops) WHERE active;
    """)
    for table in (
        "extraction_revisions",
        "document_tables",
        "financial_facts",
        "table_fact_links",
    ):
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON public.{table} FROM PUBLIC, anon, authenticated")
        op.execute(f"GRANT ALL ON public.{table} TO service_role")


def downgrade() -> None:
    op.execute("""
        SET LOCAL search_path TO public, extensions;
        DO $$ BEGIN
            IF EXISTS (SELECT FROM public.extraction_revisions) THEN
                RAISE EXCEPTION 'Structured revisions exist. Use corpus rollback to preserve citations.';
            END IF;
        END $$;
        DROP INDEX public.active_chunk_position;
        DROP INDEX public.ix_document_chunks_embedding_hnsw;
        ALTER TABLE public.document_chunks
            DROP COLUMN active, DROP COLUMN table_id, DROP COLUMN revision_id,
            ADD UNIQUE (document_id, chunk_index);
        CREATE INDEX ix_document_chunks_embedding_hnsw ON public.document_chunks
            USING hnsw (embedding vector_cosine_ops);
        DROP TABLE public.table_fact_links, public.financial_facts, public.document_tables;
        DROP TABLE public.extraction_revisions;
        ALTER TABLE public.source_documents DROP COLUMN source_sha256;
    """)
