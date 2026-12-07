from sqlalchemy import Select, bindparam, extract, func, literal_column, select
from sqlalchemy.sql.elements import ColumnElement

from app.database.models import DocumentChunk, SourceDocument

CHUNKS = DocumentChunk.__table__
DOCUMENTS = SourceDocument.__table__
FILING_CHUNKS = CHUNKS.join(DOCUMENTS, CHUNKS.c.document_id == DOCUMENTS.c.id)
FISCAL_YEAR = extract(
    "year", func.coalesce(DOCUMENTS.c.report_date, DOCUMENTS.c.filing_date)
)
ENGLISH = literal_column("'pg_catalog.english'::regconfig")
CANDIDATE_LIMIT = 50


def filing_filters(
    ticker: str | None, fiscal_year: int | None
) -> list[ColumnElement[bool]]:
    filters = []
    if ticker is not None:
        filters.append(DOCUMENTS.c.ticker == ticker)
    if fiscal_year is not None:
        filters.append(FISCAL_YEAR == fiscal_year)
    return filters


def semantic_query(
    embedding: list[float], filters: list[ColumnElement[bool]]
) -> Select:
    vector = bindparam("query_embedding", embedding, type_=CHUNKS.c.embedding.type)
    if filters:
        # Rank the filtered set exactly. An HNSW scan can underfill after filtering.
        eligible = (
            select(CHUNKS.c.id, CHUNKS.c.embedding)
            .select_from(FILING_CHUNKS)
            .where(*filters)
            .cte("eligible_chunks")
            .prefix_with("MATERIALIZED", dialect="postgresql")
        )
        distance = eligible.c.embedding.cosine_distance(vector)
        return (
            select(eligible.c.id)
            .order_by(distance, eligible.c.id)
            .limit(CANDIDATE_LIMIT)
        )

    distance = CHUNKS.c.embedding.cosine_distance(vector).label("distance")
    # The inner ORDER BY must be a bare distance expression for the HNSW index.
    nearest = (
        select(CHUNKS.c.id, distance)
        .order_by(distance)
        .limit(CANDIDATE_LIMIT)
        .subquery()
    )
    return select(nearest.c.id).order_by(nearest.c.distance, nearest.c.id)


def lexical_query(query: str, filters: list[ColumnElement[bool]]) -> Select:
    terms = func.websearch_to_tsquery(ENGLISH, bindparam("lexical_query", query))
    rank = func.ts_rank_cd(CHUNKS.c.search_vector, terms)
    return (
        select(CHUNKS.c.id)
        .select_from(FILING_CHUNKS if filters else CHUNKS)
        .where(
            *filters,
            func.numnode(terms) > 0,
            CHUNKS.c.search_vector.bool_op("@@")(terms),
        )
        .order_by(rank.desc(), CHUNKS.c.id)
        .limit(CANDIDATE_LIMIT)
    )


def passage_query() -> Select:
    metadata = CHUNKS.c["metadata"]
    return select(
        CHUNKS.c.id.label("chunk_id"),
        CHUNKS.c.document_id,
        CHUNKS.c.chunk_index,
        CHUNKS.c.content,
        DOCUMENTS.c.accession_number,
        DOCUMENTS.c.ticker,
        DOCUMENTS.c.form,
        DOCUMENTS.c.filing_date,
        DOCUMENTS.c.report_date,
        FISCAL_YEAR.label("fiscal_year"),
        DOCUMENTS.c.source_url,
        metadata["section"].astext.label("section"),
        func.coalesce(metadata["pages"], literal_column("'[]'::jsonb")).label("pages"),
    ).select_from(FILING_CHUNKS)
