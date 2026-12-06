from argparse import ArgumentParser
from itertools import batched
from pathlib import Path
from uuid import UUID

import tiktoken
from openai import OpenAI
from sqlalchemy import Connection, Engine, create_engine, make_url, select
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.database.models import DocumentChunk, SourceDocument
from ingest.markdown import Filing, Passage, filing_passages, read_corpus

DOCUMENTS = SourceDocument.__table__
CHUNKS = DocumentChunk.__table__
CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "markdown"
EMBEDDING_BATCH_SIZE = 128


def store_documents(engine: Engine, filings: list[Filing]) -> list[UUID]:
    ids = []
    inserted = 0
    with engine.begin() as connection:
        for filing in filings:
            values = filing.metadata.model_dump(exclude={"local_path"})
            values["markdown"] = filing.markdown
            statement = (
                insert(DOCUMENTS)
                .values(values)
                .on_conflict_do_nothing(index_elements=[DOCUMENTS.c.accession_number])
                .returning(DOCUMENTS.c.id)
            )
            document_id = connection.execute(statement).scalar_one_or_none()
            if document_id is None:
                accession = filing.metadata.accession_number
                existing = (
                    connection.execute(
                        select(DOCUMENTS).where(
                            DOCUMENTS.c.accession_number == accession
                        )
                    )
                    .mappings()
                    .one()
                )
                if any(existing[key] != value for key, value in values.items()):
                    raise ValueError(
                        f"Stored filing differs from local filing: {accession}"
                    )
                document_id = existing["id"]
            else:
                inserted += 1
            ids.append(document_id)

    print(
        f"Source documents: {inserted} inserted, {len(ids) - inserted} already present",
        flush=True,
    )
    return ids


def has_chunks(connection: Connection, document_id: UUID) -> bool:
    return connection.scalar(
        select(select(CHUNKS.c.id).where(CHUNKS.c.document_id == document_id).exists())
    )


def embed_batch(client: OpenAI, passages: tuple[Passage, ...]) -> list[list[float]]:
    response = client.embeddings.create(
        model=settings.openai_embedding_model,
        dimensions=settings.openai_embedding_dimensions,
        input=[passage.content for passage in passages],
    )
    embeddings = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in embeddings] != list(range(len(passages))) or any(
        len(item.embedding) != settings.openai_embedding_dimensions
        for item in embeddings
    ):
        raise ValueError("OpenAI returned an unexpected set of embeddings")
    return [item.embedding for item in embeddings]


def store_chunks(
    engine: Engine, filings: list[Filing], document_ids: list[UUID]
) -> None:
    if settings.openai_embedding_dimensions != CHUNKS.c.embedding.type.dim:
        raise ValueError(
            "OpenAI embedding dimensions must match the document_chunks table"
        )

    encoding = tiktoken.encoding_for_model(settings.openai_embedding_model)
    with OpenAI(api_key=settings.openai_api_key, timeout=60) as client:
        for filing, document_id in zip(filings, document_ids, strict=True):
            metadata = filing.metadata
            accession = metadata.accession_number
            with engine.connect() as connection:
                if has_chunks(connection, document_id):
                    print(f"{accession}: chunks already present", flush=True)
                    continue

            rows = []
            for batch in batched(
                filing_passages(filing.markdown, encoding), EMBEDDING_BATCH_SIZE
            ):
                for passage, embedding in zip(
                    batch, embed_batch(client, batch), strict=True
                ):
                    rows.append(
                        {
                            "document_id": document_id,
                            "chunk_index": len(rows),
                            "content": passage.content,
                            "token_count": passage.token_count,
                            "embedding": embedding,
                            "metadata": {
                                "ticker": metadata.ticker,
                                "form": metadata.form,
                                "filing_date": metadata.filing_date.isoformat(),
                                "year": (
                                    metadata.report_date or metadata.filing_date
                                ).year,
                                "accession_number": accession,
                                "section": passage.section,
                                "start_char": passage.start,
                                "end_char": passage.end,
                            },
                        }
                    )

            with engine.begin() as connection:
                # Concurrent ingesters can finish an embedding batch in either order.
                connection.execute(
                    select(DOCUMENTS.c.id)
                    .where(DOCUMENTS.c.id == document_id)
                    .with_for_update()
                ).scalar_one()
                if has_chunks(connection, document_id):
                    print(f"{accession}: chunks already present", flush=True)
                    continue
                connection.execute(CHUNKS.insert(), rows)
            print(f"{accession}: {len(rows)} searchable chunks inserted", flush=True)


def main() -> None:
    parser = ArgumentParser(
        description="Import Docling Markdown filings into Supabase Postgres."
    )
    parser.add_argument("corpus", type=Path, nargs="?", default=CORPUS_DIR)
    args = parser.parse_args()

    filings = read_corpus(args.corpus)
    url = make_url(settings.database_url).set(drivername="postgresql+psycopg")
    engine = create_engine(url, hide_parameters=True)
    document_ids = store_documents(engine, filings)
    store_chunks(engine, filings, document_ids)


if __name__ == "__main__":
    main()
