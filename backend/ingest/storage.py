from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from itertools import batched
from math import isfinite
from uuid import UUID

from openai import OpenAI
from sqlalchemy import Connection, Engine, func, literal_column, select
from sqlalchemy.dialects.postgresql import insert

from app.database.models import DocumentChunk, SourceDocument
from ingest.chunking import CHUNKING_VERSION, Passage
from ingest.markdown import Filing

DOCUMENTS = SourceDocument.__table__
CHUNKS = DocumentChunk.__table__
ENGLISH = literal_column("'pg_catalog.english'::regconfig")
EMBEDDING_BATCH_SIZE = 32


@dataclass(frozen=True)
class PreparedFiling:
    filing: Filing
    passages: list[Passage]
    chunk_metadata: list[dict]


def prepare_filing(
    filing: Filing, passages: list[Passage], model: str
) -> PreparedFiling:
    metadata = filing.metadata
    common = {
        "ticker": metadata.ticker,
        "form": metadata.form,
        "filing_date": metadata.filing_date.isoformat(),
        "year": (metadata.report_date or metadata.filing_date).year,
        "accession_number": metadata.accession_number,
        "embedding_model": model,
        "chunking_version": CHUNKING_VERSION,
    }
    return PreparedFiling(
        filing,
        passages,
        [
            {
                **common,
                "section": passage.headings[-1] if passage.headings else None,
                "headings": list(passage.headings),
                "pages": list(passage.pages),
                "start_char": passage.start_char,
                "end_char": passage.end_char,
                "content_sha256": sha256(passage.content.encode()).hexdigest(),
                "embedding_input_sha256": sha256(
                    passage.embedding_text.encode()
                ).hexdigest(),
            }
            for passage in passages
        ],
    )


def source_document(
    connection: Connection, filing: Filing, *, create: bool = False
) -> UUID | None:
    values = filing.metadata.model_dump(exclude={"local_path"})
    values["markdown"] = filing.markdown
    accession = filing.metadata.accession_number
    query = select(DOCUMENTS).where(DOCUMENTS.c.accession_number == accession)
    if create:
        connection.execute(
            insert(DOCUMENTS)
            .values(values)
            .on_conflict_do_nothing(index_elements=[DOCUMENTS.c.accession_number])
        )
        query = query.with_for_update()
    existing = connection.execute(query).mappings().one_or_none()
    if existing is None:
        return None
    if any(existing[key] != value for key, value in values.items()):
        raise ValueError(f"Stored filing differs from local filing: {accession}")
    return existing["id"]


def pending_indexes(
    prepared: PreparedFiling,
    stored: dict[int, tuple[int, dict]],
    requested: Iterable[int],
) -> list[int]:
    for index, (token_count, metadata) in stored.items():
        if (
            not 0 <= index < len(prepared.passages)
            or token_count != prepared.passages[index].token_count
            or metadata != prepared.chunk_metadata[index]
        ):
            accession = prepared.filing.metadata.accession_number
            raise ValueError(
                f"{accession}: existing chunk {index} differs from the current chunk plan. "
                "Ingest into an empty corpus or explicitly plan a reindex."
            )
    return [index for index in requested if index not in stored]


def stored_chunks(
    connection: Connection, document_id: UUID | None
) -> dict[int, tuple[int, dict]]:
    if document_id is None:
        return {}
    rows = connection.execute(
        select(CHUNKS.c.chunk_index, CHUNKS.c.token_count, CHUNKS.c.metadata).where(
            CHUNKS.c.document_id == document_id, CHUNKS.c.revision_id.is_(None)
        )
    )
    return {index: (tokens, metadata) for index, tokens, metadata in rows}


def embed_batch(
    client: OpenAI, model: str, dimensions: int, inputs: list[str]
) -> list[list[float]]:
    response = client.embeddings.create(
        model=model, dimensions=dimensions, input=inputs
    )
    embeddings = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in embeddings] != list(range(len(inputs))) or any(
        len(item.embedding) != dimensions or not all(map(isfinite, item.embedding))
        for item in embeddings
    ):
        raise ValueError("OpenAI returned an unexpected set of embeddings")
    return [item.embedding for item in embeddings]


def store_batch(
    engine: Engine,
    client: OpenAI,
    model: str,
    dimensions: int,
    prepared: PreparedFiling,
    requested: list[int],
    search_term: str | None,
) -> int:
    with engine.begin() as connection:
        document_id = source_document(connection, prepared.filing, create=True)
        assert document_id is not None
        stored = stored_chunks(connection, document_id)
        # Hold the source row lock through embedding and insertion to prevent duplicate charges.
        indexes = pending_indexes(prepared, stored, requested)
        if indexes:
            embeddings = embed_batch(
                client,
                model,
                dimensions,
                [prepared.passages[index].embedding_text for index in indexes],
            )
            connection.execute(
                CHUNKS.insert(),
                [
                    {
                        "document_id": document_id,
                        "chunk_index": index,
                        "content": prepared.passages[index].content,
                        "token_count": prepared.passages[index].token_count,
                        "metadata": prepared.chunk_metadata[index],
                        "embedding": embedding,
                    }
                    for index, embedding in zip(indexes, embeddings, strict=True)
                ],
            )
        if search_term is not None:
            (index,) = requested
            verify_smoke_chunk(
                connection, prepared, document_id, index, dimensions, search_term
            )
    return len(indexes)


def verify_smoke_chunk(
    connection: Connection,
    prepared: PreparedFiling,
    document_id: UUID,
    index: int,
    dimensions: int,
    search_term: str,
) -> None:
    query = func.plainto_tsquery(ENGLISH, search_term)
    actual = connection.execute(
        select(
            CHUNKS.c.content,
            CHUNKS.c.token_count,
            CHUNKS.c.metadata,
            func.vector_dims(CHUNKS.c.embedding),
            CHUNKS.c.search_vector.bool_op("@@")(query),
        ).where(
            CHUNKS.c.document_id == document_id,
            CHUNKS.c.chunk_index == index,
            CHUNKS.c.revision_id.is_(None),
        )
    ).one()
    passage = prepared.passages[index]
    if actual != (
        passage.content,
        passage.token_count,
        prepared.chunk_metadata[index],
        dimensions,
        True,
    ):
        raise ValueError(
            "Smoke test failed: stored content, metadata, dimensions, or full-text match differs"
        )


def ingest_filings(
    engine: Engine,
    client: OpenAI,
    model: str,
    dimensions: int,
    filings: list[PreparedFiling],
    chunk_index: int | None = None,
    search_term: str | None = None,
) -> None:
    with engine.connect() as connection:
        plans = []
        for prepared in filings:
            document_id = source_document(connection, prepared.filing)
            stored = stored_chunks(connection, document_id)
            requested = (
                range(len(prepared.passages))
                if chunk_index is None
                else range(chunk_index, chunk_index + 1)
            )
            indexes = pending_indexes(prepared, stored, requested)
            if search_term is not None:
                assert chunk_index is not None
                content = prepared.passages[chunk_index].content
                if not connection.scalar(
                    select(
                        func.to_tsvector(ENGLISH, content).bool_op("@@")(
                            func.plainto_tsquery(ENGLISH, search_term)
                        )
                    )
                ):
                    raise ValueError(
                        "The smoke test search term does not match the selected chunk"
                    )
            plans.append((prepared, indexes, len(requested)))

    for prepared, indexes, requested_count in plans:
        if search_term is not None and not indexes:
            assert chunk_index is not None
            indexes = [
                chunk_index
            ]  # Read back the existing result without another API request.
        inserted = sum(
            store_batch(
                engine, client, model, dimensions, prepared, list(batch), search_term
            )
            for batch in batched(indexes, EMBEDDING_BATCH_SIZE)
        )
        accession = prepared.filing.metadata.accession_number
        print(
            f"{accession}: {inserted} chunks inserted, {requested_count - inserted} already present",
            flush=True,
        )
    if search_term is not None:
        print(
            f"Smoke test passed: one chunk, {dimensions} dimensions, full-text match for {search_term!r}"
        )
