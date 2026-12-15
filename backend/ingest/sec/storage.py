"""Stage immutable revisions in batches, then switch an entire manifest atomically."""

import json
from datetime import date
from decimal import Decimal
from hashlib import sha256
from itertools import batched
from pathlib import Path
from uuid import UUID, uuid5

from openai import OpenAI
from sqlalchemy import Connection, Engine, create_engine, make_url, select
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.database.models.documents import (
    DocumentTable,
    ExtractionRevision,
    FinancialFact,
    TableFactLink,
)
from ingest.markdown import Filing, read_corpus
from ingest.storage import CHUNKS, DOCUMENTS, EMBEDDING_BATCH_SIZE, embed_batch

REVISIONS = ExtractionRevision.__table__
TABLES = DocumentTable.__table__
FACTS = FinancialFact.__table__
LINKS = TableFactLink.__table__


def store_evidence(conn: Connection, revision: UUID, document: dict) -> None:
    facts = []
    for key, fact in document["facts"].items():
        facts.append(
            {
                "id": uuid5(revision, key),
                "revision_id": revision,
                "source_id": key,
                "amount": Decimal(fact["amount"])
                if fact["amount"] is not None
                else None,
                "concept": fact["concept"],
                "unit": fact["unit"],
                "dimensions": fact["dimensions"],
                "period_start": date.fromisoformat(fact["period_start"])
                if fact["period_start"]
                else None,
                "period_end": date.fromisoformat(fact["period_end"])
                if fact["period_end"]
                else None,
                "details": fact,
            }
        )
    for batch in batched(facts, 500):
        conn.execute(FACTS.insert(), list(batch))
    links = []
    tables = []
    for table in document["tables"]:
        table_id = uuid5(revision, str(table["index"]))
        tables.append(
            {
                "id": table_id,
                "revision_id": revision,
                "table_index": table["index"],
                "data": table,
            }
        )
        for row in table["rows"]:
            for column, cell in enumerate(row["cells"]):
                if cell["status"] in ("direct", "corroborated"):
                    links.append(
                        {
                            "table_id": table_id,
                            "row_index": row["id"],
                            "column_index": column,
                            "method": cell["status"],
                            "fact_id": uuid5(revision, cell["facts"][0]),
                        }
                    )
    if tables:
        conn.execute(TABLES.insert(), tables)
    for batch in batched(links, 500):
        conn.execute(LINKS.insert(), list(batch))


def stage(
    engine: Engine,
    client: OpenAI,
    filing: Filing,
    revision: UUID,
    digest: str,
    doc: dict,
) -> None:
    if (doc["model"], doc["dimensions"]) != (
        settings.openai_embedding_model,
        settings.openai_embedding_dimensions,
    ):
        raise ValueError("Rebuild with the configured embedding model and dimensions")
    meta = filing.metadata
    if (
        doc["metadata"] != meta.model_dump(mode="json")
        or sha256(filing.markdown.encode()).hexdigest() != doc["markdown_sha256"]
    ):
        raise ValueError("Filing metadata or narrative changed since extraction")
    chunks = doc["chunks"]
    with engine.begin() as conn:
        conn.execute(
            insert(DOCUMENTS)
            .values(
                **meta.model_dump(exclude={"local_path"}),
                markdown=filing.markdown,
                source_sha256=doc["source_sha256"],
            )
            .on_conflict_do_nothing(index_elements=["accession_number"])
        )
        existing = (
            conn.execute(
                select(DOCUMENTS)
                .where(DOCUMENTS.c.accession_number == doc["accession"])
                .with_for_update()
            )
            .mappings()
            .one()
        )
        document_id = existing["id"]
        if any(
            existing[k] != v for k, v in meta.model_dump(exclude={"local_path"}).items()
        ):
            raise ValueError("Stored accession metadata differs")
        previous = conn.scalar(
            select(REVISIONS.c.artifact_sha256).where(REVISIONS.c.id == revision)
        )
        if previous is None:
            conn.execute(
                REVISIONS.insert().values(
                    id=revision,
                    document_id=document_id,
                    source_sha256=doc["source_sha256"],
                    artifact_sha256=digest,
                    version=doc["version"],
                    expected_chunks=len(chunks),
                    status="staging",
                )
            )
            store_evidence(conn, revision, doc)
        elif previous != digest:
            raise ValueError("Revision digest mismatch")
    for batch in batched(range(len(chunks)), EMBEDDING_BATCH_SIZE):
        with engine.begin() as conn:
            status = conn.scalar(
                select(REVISIONS.c.status)
                .where(REVISIONS.c.id == revision)
                .with_for_update()
            )
            if status != "staging":
                return
            stored = set(
                conn.scalars(
                    select(CHUNKS.c.chunk_index).where(
                        CHUNKS.c.revision_id == revision,
                        CHUNKS.c.chunk_index.in_(batch),
                    )
                )
            )
            missing = [i for i in batch if i not in stored]
            if not missing:
                continue
            vectors = embed_batch(
                client,
                doc["model"],
                doc["dimensions"],
                [
                    chunks[i].get("embedding_text", chunks[i]["content"])
                    for i in missing
                ],
            )
            rows = []
            for i, vector in zip(missing, vectors, strict=True):
                c = chunks[i]
                metadata = {
                    k: v
                    for k, v in c.items()
                    if k not in ("token_count", "content", "embedding_text")
                }
                metadata.update(
                    chunking_version=doc["version"], embedding_model=doc["model"]
                )
                rows.append(
                    {
                        "document_id": document_id,
                        "revision_id": revision,
                        "active": False,
                        "table_id": uuid5(revision, str(c["table_index"]))
                        if "table_index" in c
                        else None,
                        "chunk_index": i,
                        "content": c["content"],
                        "token_count": c["token_count"],
                        "metadata": metadata,
                        "embedding": vector,
                    }
                )
            conn.execute(CHUNKS.insert(), rows)
    with engine.begin() as conn:
        conn.execute(
            REVISIONS.update()
            .where(REVISIONS.c.id == revision, REVISIONS.c.status == "staging")
            .values(status="ready")
        )


def switch(conn: Connection, revision: UUID, rollback: bool) -> None:
    target = (
        conn.execute(select(REVISIONS).where(REVISIONS.c.id == revision))
        .mappings()
        .one()
    )
    doc_id = target["document_id"]
    conn.execute(
        select(DOCUMENTS.c.id).where(DOCUMENTS.c.id == doc_id).with_for_update()
    )
    current = conn.scalar(
        select(REVISIONS.c.id).where(
            REVISIONS.c.document_id == doc_id, REVISIONS.c.status == "active"
        )
    )
    if rollback:
        if current != revision:
            raise ValueError("Only the active revision can be rolled back")
        revision = target["previous_id"]
    elif current == revision:
        return
    if revision is not None:
        selected = (
            conn.execute(
                select(REVISIONS).where(
                    REVISIONS.c.id == revision, REVISIONS.c.document_id == doc_id
                )
            )
            .mappings()
            .one()
        )
        if selected["status"] != "ready":
            raise ValueError("Revision is incomplete")
    scope = CHUNKS.c.document_id == doc_id
    eligible = CHUNKS.c.revision_id == revision
    indexes = list(
        conn.scalars(
            select(CHUNKS.c.chunk_index)
            .where(scope, eligible)
            .order_by(CHUNKS.c.chunk_index)
        )
    )
    if not indexes or indexes != list(
        range(selected["expected_chunks"] if revision else len(indexes))
    ):
        raise ValueError("No complete revision to switch to")
    conn.execute(CHUNKS.update().where(scope, CHUNKS.c.active).values(active=False))
    conn.execute(
        REVISIONS.update().where(REVISIONS.c.id == current).values(status="ready")
    )
    if revision:
        values = {"status": "active"}
        if not rollback:
            values["previous_id"] = current
        conn.execute(
            REVISIONS.update().where(REVISIONS.c.id == revision).values(**values)
        )
        conn.execute(
            DOCUMENTS.update()
            .where(DOCUMENTS.c.id == doc_id)
            .values(source_sha256=selected["source_sha256"])
        )
    else:
        conn.execute(
            DOCUMENTS.update()
            .where(DOCUMENTS.c.id == doc_id)
            .values(source_sha256=None)
        )
    conn.execute(CHUNKS.update().where(scope, eligible).values(active=True))


def publish(output: Path, action: str) -> None:
    entries = sorted(
        json.loads((output / "manifest.json").read_text()), key=lambda e: e["accession"]
    )
    filings = {
        f.metadata.accession_number: f
        for f in read_corpus(Path(__file__).resolve().parents[3] / "data" / "markdown")
    }
    if [e["accession"] for e in entries] != sorted(filings):
        raise ValueError("Revision manifest must cover the corpus exactly once")
    engine = create_engine(
        make_url(settings.database_url).set(drivername="postgresql+psycopg"),
        hide_parameters=True,
    )
    try:
        if action == "stage":
            with OpenAI(api_key=settings.openai_api_key, timeout=60) as client:
                for entry in entries:
                    revision = UUID(entry["revision"])
                    payload = (output / f"{revision}.json").read_bytes()
                    digest = sha256(payload).hexdigest()
                    if digest != entry["sha256"] or revision != UUID(digest[:32]):
                        raise ValueError(f"Changed artifact {revision}")
                    stage(
                        engine,
                        client,
                        filings[entry["accession"]],
                        revision,
                        digest,
                        json.loads(payload),
                    )
                    print("Staged", entry["accession"], revision, flush=True)
        else:
            with engine.begin() as conn:
                for entry in entries:
                    switch(conn, UUID(entry["revision"]), action == "rollback")
    finally:
        engine.dispose()
