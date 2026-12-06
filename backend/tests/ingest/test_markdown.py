import json
from itertools import pairwise

import pytest
from tiktoken import Encoding

from ingest.markdown import filing_passages, read_corpus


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


def test_filing_passages_keep_sections_and_unicode_offsets():
    encoding = Encoding(
        "test_bytes",
        pat_str=r"(?s:.)",
        mergeable_ranks={bytes([byte]): byte for byte in range(256)},
        special_tokens={},
    )
    first_section = "ITEM 1.BUSINESS\n\n" + "📚 café " * 120
    second_section = "\nItem 1A. Risk Factors\n\nSupply risks."
    markdown = first_section + second_section

    passages = list(filing_passages(markdown, encoding))
    business = passages[:-1]
    assert len(business) > 1
    assert {passage.section for passage in business} == {"ITEM 1.BUSINESS"}
    assert business[0].start == 0
    assert business[-1].end == len(first_section) + 1
    assert all(left.end > right.start for left, right in pairwise(business))
    assert passages[-1].section == "Item 1A. Risk Factors"
    assert passages[-1].end == len(markdown)
    for passage in passages:
        assert passage.content == markdown[passage.start : passage.end]
        assert passage.token_count == len(encoding.encode_ordinary(passage.content))
