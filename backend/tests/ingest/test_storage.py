from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from ingest import storage
from ingest.chunking import Passage
from ingest.markdown import Filing, FilingMetadata


@pytest.fixture
def prepared():
    filing = Filing(
        FilingMetadata(
            accession_number="0000320193-25-000079",
            ticker="AAPL",
            cik="0000320193",
            form="10-K",
            filing_date=date(2025, 10, 31),
            report_date=date(2025, 9, 27),
            primary_document="aapl-20250927.htm",
            source_url="https://example.com/aapl.htm",
            local_path="2025/aapl.md",
        ),
        "AAPL 2025 financial statements",
    )
    return storage.prepare_filing(
        filing,
        [
            Passage(text, f"Revenue\n{text}", 5, ("Revenue",), (), None, None)
            for text in ("Services: 109,158", "iPhone: 209,586", "Mac: 33,708")
        ],
        "text-embedding-3-small",
    )


def test_rejects_legacy_chunks_before_embedding(prepared):
    with pytest.raises(ValueError, match="existing chunk 0 differs"):
        storage.pending_indexes(prepared, {0: (5, {})}, range(3))


def test_smoke_writes_one_chunk_then_full_ingest_resumes(prepared, monkeypatch):
    engine = MagicMock()
    client = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    engine.connect.return_value.__enter__.return_value.scalar.return_value = True
    document_id = uuid4()
    stored = {}
    persisted = []
    model = "text-embedding-3-small"

    monkeypatch.setattr(storage, "source_document", lambda *args, **kwargs: document_id)
    monkeypatch.setattr(storage, "stored_chunks", lambda *args: stored)

    def execute(statement, rows=None):
        if rows is None:
            row = persisted[-1]
            assert row["chunk_index"] == 1
            return SimpleNamespace(
                one=lambda: (
                    row["content"],
                    row["token_count"],
                    row["metadata"],
                    1536,
                    True,
                )
            )
        for row in rows:
            assert row["document_id"] == document_id
            stored[row["chunk_index"]] = row["token_count"], row["metadata"]
        persisted.extend(rows)

    def embed(*, model, dimensions, input):
        assert model == "text-embedding-3-small"
        assert dimensions == 1536
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=i, embedding=[0.25] * dimensions)
                for i in range(len(input))
            ]
        )

    connection.execute.side_effect = execute
    client.embeddings.create.side_effect = embed
    for _ in range(2):
        storage.ingest_filings(engine, client, model, 1536, [prepared], 1, "iPhone")
    assert [row["chunk_index"] for row in persisted] == [1]
    assert persisted[0]["metadata"]["ticker"] == "AAPL"
    assert persisted[0]["metadata"]["year"] == 2025
    assert persisted[0]["metadata"]["section"] == "Revenue"
    client.embeddings.create.assert_called_once_with(
        model=model, dimensions=1536, input=["Revenue\niPhone: 209,586"]
    )

    storage.ingest_filings(engine, client, model, 1536, [prepared])
    assert [row["chunk_index"] for row in persisted] == [1, 0, 2]
    assert client.embeddings.create.call_count == 2
