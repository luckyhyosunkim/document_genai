# SEC benchmark

The [baseline](baseline.md) compares the local Markdown importer with the stored index as captured on 2026-12-15. The two runs have different chunk boundaries. The local run uses Docling 2.154.0 and Docling Core 2.108.0. Its 2,780 table objects include one-row layouts missed by the earlier Markdown separator scan.

[Fixtures](fixtures.json) identify the source accession, byte offset, SHA-256, zero-based table, row and physical cell positions, and one-based Markdown lines. Each [excerpt](excerpts/) is a byte slice from the original filing. Arrays in source_cells join split cells. Values preserve accounting parentheses, dashes and blank cells (null). Fact values use base units and XBRL signs. In particular, the change in receivables has the opposite sign to its effect on cash. The Apple authorization footnote records its first sentence. All five FY2025 accessions are reserved for evaluation.

Run from backend with the locked ingest environment. `uv run --locked --extra ingest python -m benchmarks.sec` prints the local baseline using [saved rankings](rankings.json). The tokenizer needs its vocabulary cached for offline use. `uv run --locked --extra ingest python -m benchmarks.sec.retrieve` refreshes the snapshot using live OpenAI embeddings and read-only database queries against the original index. Preserve the original snapshot for comparisons.

- Presence checks the label and ordered nonblank amounts, allowing repeated formatting cells and dash normalization. Exact citations additionally require an unambiguous row, correct highlight, values, headings, units and any applicable grouping or notes. Duplicate rows use a source anchor when unique within a chunk. The layout control is scored separately.
- [Fixed queries](questions.json) use explicit lexical terms and ticker and filing year filters. A direct hit contains a complete labeled row or a narrative sentence. Equivalent disclosures are listed in also_at. The context score includes immediate neighbors. Snapshot hashes identify the five ranked passage texts in order.
- The price is the repository's ingestion estimate. It excludes database hosting, query embeddings and chat calls.
