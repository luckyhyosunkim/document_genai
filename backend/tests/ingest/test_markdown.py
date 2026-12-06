import json

import pytest
from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter
from tiktoken import Encoding

from ingest.chunking import filing_passages, hierarchical_chunk_count, parse_markdown
from ingest.markdown import read_corpus


def test_read_corpus_preserves_filing_metadata_and_markdown(tmp_path):
    (tmp_path / "2024").mkdir()
    markdown = b"Item 1. Business\r\n\r\nA public filing.\r\n"
    (tmp_path / "2024" / "filing.md").write_bytes(markdown)
    metadata = {
        "accession_number": "0000320193-24-000123",
        "ticker": "AAPL",
        "cik": "0000320193",
        "form": "10-K",
        "filing_date": "2024-11-01",
        "report_date": "",
        "primary_document": "aapl-20240928.htm",
        "source_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm",
        "local_path": "2024/filing.md",
    }
    (tmp_path / "manifest.json").write_text(
        json.dumps({"downloaded_count": 1, "filings": [metadata]}), encoding="utf-8"
    )

    (filing,) = read_corpus(tmp_path)
    assert filing.markdown.encode() == markdown
    assert filing.metadata.cik == "0000320193"
    assert filing.metadata.filing_date.isoformat() == "2024-11-01"
    assert filing.metadata.report_date is None
    assert filing.metadata.source_url == metadata["source_url"]

    (tmp_path / "unlisted.md").write_text("Another filing", encoding="utf-8")
    with pytest.raises(ValueError, match="Markdown files missing from manifest"):
        read_corpus(tmp_path)


@pytest.fixture(scope="module")
def encoding():
    return Encoding(
        "test_bytes",
        pat_str=r"(?s:.)",
        mergeable_ranks={bytes([byte]): byte for byte in range(256)},
        special_tokens={},
    )


@pytest.fixture(scope="module")
def converter():
    return DocumentConverter(allowed_formats=[InputFormat.MD])


def test_filing_passages_keep_sections_and_verified_offsets(converter, encoding):
    markdown = (
        "PART I\n\nITEM 1.BUSINESS\n\n"
        + "📚 café " * 120
        + "\n\nItem 1A. Risk Factors\n\nSupply risks."
    )
    doc = parse_markdown(converter, markdown, "test.md")
    passages = filing_passages(doc, markdown, encoding)
    business = passages[:-1]
    assert len(business) > 1
    assert {passage.headings for passage in business} == {("PART I", "ITEM 1.BUSINESS")}
    assert passages[-1].headings == ("PART I", "Item 1A. Risk Factors")
    assert passages[-1].start_char == markdown.index("Supply risks.")
    assert passages[-1].end_char == len(markdown)
    for passage in passages:
        if passage.start_char is not None:
            assert passage.content == markdown[passage.start_char : passage.end_char]
        assert passage.token_count == len(
            encoding.encode_ordinary(passage.embedding_text)
        )
        assert passage.token_count <= 700
        assert passage.pages == ()


def test_hybrid_repeats_periods_and_preserves_financial_table_rows(converter, encoding):
    rows = [f"| Product {i:02} | {i + 100:,} | ({i + 50:,} | ) |" for i in range(30)]
    markdown = "\n".join(
        [
            "## Revenue",
            "",
            "The following table shows revenue in millions:",
            "",
            "| | | | |",
            "| --- | --- | --- | --- |",
            "| | 2025 | 2024 | 2024 |",
            *rows,
        ]
    )
    doc = parse_markdown(converter, markdown, "table.md")
    assert len(doc.tables) == 1
    assert hierarchical_chunk_count(doc) >= 1
    passages = filing_passages(doc, markdown, encoding, max_tokens=350)
    table_passages = [
        passage for passage in passages if "| Product " in passage.content
    ]
    assert len(table_passages) > 1
    assert all(
        "| 2025 | 2024 | 2024 |" in passage.content for passage in table_passages
    )
    assert all(passage.token_count <= 350 for passage in passages)
    assert any(
        "revenue in millions" in passage.embedding_text for passage in table_passages
    )
    for row in rows:
        assert (
            sum(passage.content.splitlines().count(row) for passage in table_passages)
            == 1
        )
