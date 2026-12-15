# SEC filing extraction, retrieval, and citation upgrade

**Status** — Proposed. The investigation covered 25 local 10-K filings for Apple, Alphabet, Microsoft, NVIDIA, and Tesla from fiscal years 2021–2025.

**Recommendation** — Preserve financial tables as structured data from extraction through citation rendering. Start with a dedicated SEC HTML table parser, keep Docling for narrative processing, and use Inline XBRL (iXBRL) to check financial facts where available. Benchmark the parser against a custom Docling table serializer before committing to either implementation.

The goal is for a reader to trace each quoted amount to the correct filing, table, row, period, and unit. Generate Markdown, search passages, and citation views from the same structured records.

## 1. What breaks today

### Google Cloud revenue

Alphabet's 2024 10-K reports the following figures in Item 7, under “Revenues by type.” Amounts are in USD millions for the years ended December 31. [Original SEC filing](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/goog-20241231.htm)

| Category | 2023 | 2024 |
| --- | ---: | ---: |
| Google Services total | 272,543 | 304,930 |
| **Google Cloud** | **33,088** | **43,229** |
| Other Bets | 1,527 | 1,648 |
| Hedging gains (losses) | 236 | 211 |
| Total revenues | 307,394 | 350,018 |

The HTML uses 18 physical grid positions to display three logical columns. The Google Cloud label spans three positions, each amount spans two, and the row includes hidden and spacer cells. The installed Docling version preserves those spans in its internal table model. Its Markdown export repeats the label and both amounts. [Generated Markdown](data/markdown/2024/googl_10-k_2025-02-05_0001652044-25-000014.md#L1311)

```text
| Google Cloud | Google Cloud | Google Cloud | | | | | | | 33,088 | 33,088 | | | | | 43,229 | 43,229 | |
```

| Stage | Observed behavior | Effect |
| --- | --- | --- |
| [Conversion](data/convert_to_markdown.py) | Exports the Docling document to Markdown. | Cell spans and source identities disappear. |
| [Chunking](backend/ingest/chunking.py) | Parses Markdown again and repeats recognized headers under a 700-token cap. | Empty cells and repeated text consume space. The real periods can fall outside the recognized header. |
| [Grounding](backend/app/grounding/tables.py) | Chooses one header row. For Google it reads “Year Ended December 31,” and misses the years below it. | The parser returns no structured table. In another chunk it interpreted amounts as headings. |
| [Citation lookup](backend/app/database/chats.py) | Searches the filing Markdown for the first matching quoted row, then tries the chunk. | Identical rows in separate tables can resolve to the wrong occurrence. |
| [Citation panel](frontend/src/components/chat/ChatCitation.tsx) | Falls back to rendering the quoted Markdown row. | Repeated labels push the amounts off screen and leave them without periods. |

### Corpus findings

| Observation | Count |
| --- | ---: |
| HTML tables | 2,780 |
| HTML tables with merged cells | 2,331 |
| HTML tables with explicit `display:none` cells | 257 |
| Tables containing numeric iXBRL facts | 1,152 |
| Numeric iXBRL fact occurrences inside tables | 30,147 |
| Detected Markdown tables | 2,454 |
| Markdown tables with a blank first header row | 2,285 |

Some HTML tables represent layout, including one-row bullet lists in older Microsoft filings. Classify these before measuring extraction coverage. None of the 1,152 tables containing numeric iXBRL facts used `<th>` for headings.

The local diagnostic selected the first row containing letters and a comma-grouped number in each qualifying Markdown table. It passed the complete table and row number to `citation_table()` and counted cases where the function returned `None`.

| Company | Tables sampled | No structured result | Rate |
| --- | ---: | ---: | ---: |
| Apple | 199 | 35 | 17.6% |
| Alphabet | 285 | 231 | 81.1% |
| Microsoft | 284 | 169 | 59.5% |
| NVIDIA | 213 | 122 | 57.3% |
| Tesla | 236 | 97 | 41.1% |
| **Total** | **1,217** | **654** | **53.7%** |

The sample measures reconstruction failures on complete Markdown tables. Returned tables also need semantic checks.

- **Apple** — Year selection discarded both percentage-change columns. [Product net sales](data/markdown/2024/aapl_10-k_2024-11-01_0000320193-24-000123.md#L753)
- **Microsoft** — “Intelligent Cloud” appears under revenue and operating income. The parser dropped the parent metric and percentage change. [Segment results](data/markdown/2024/msft_10-k_2024-07-30_0000950170-24-087843.md#L1355)
- **Tesla** — Three annual amounts merged into one cell, and dollar and percentage changes were combined. [Automotive sales](data/markdown/2024/tsla_10-k_2025-01-30_0001628280-25-003063.md#L1052)

### Local normalization experiment

An in-memory prototype grouped the Google revenue cells under their year spans. Both versions used the same Item 7 heading, caption, existing hybrid chunker, 700-token cap, and `cl100k_base` tokenizer.

| Measure | Current export | Normalized table |
| --- | ---: | ---: |
| Columns | 18 | 3 |
| Data rows | 10 | 10 |
| Chunks | 2 | 1 |
| Embedding input tokens | 886 | 208 |
| Correct row highlighted | No | Yes |

The reduction was 76.5% for this table. Measure corpus-wide token costs and retrieval quality separately during the benchmark.

## 2. Proposed architecture

```mermaid
flowchart TD
    A[Original SEC HTML] --> B[Document order and source anchors]
    B --> C[Docling narrative extraction]
    B --> D[Table structure and normalization]
    A --> E[Inline XBRL facts and contexts]
    D --> F[Financial validation]
    E --> F
    C --> G[Structured filing]
    F --> G
    G --> H[Readable Markdown]
    G --> I[Narrative and table chunks]
    G --> J[Tables and financial facts]
    I --> K[OpenAI embeddings and full-text index]
    K --> L[(Supabase Postgres and pgvector)]
    J --> L
    L --> M[Hybrid search and exact financial lookup]
    M --> N[Grounded answer and source cells]
```

### Extraction options

1. **Docling structured tables.** Use the original `TableItem.data.table_cells` with offsets and spans. Implement a financial table serializer before Markdown export. Docling supports custom serializers and preserves spans in JSON and HTML. [Docling serialization](https://docling-project.github.io/docling/concepts/serialization/)
2. **Direct HTML extraction.** Use an HTML parser such as `lxml` to retain source elements, visibility, styling, anchors, and iXBRL references. Pass the resulting physical cells through the same normalization rules. Declare any directly imported parser in the backend ingestion dependencies.

Compare both against identical fixtures. Prefer the implementation with the best verified cell associations, source traceability, and coverage. Use runtime and maintenance cost to break close results. The installed baseline is Docling 2.154.0 and Docling Core 2.108.0.

### Financial validation

The current environment lacks Arelle. Docling detects iXBRL and falls back to HTML-only processing. Evaluate Arelle as an ingestion dependency for standards-compliant fact extraction. Check whether each filing needs additional schema or taxonomy files and record unresolved facts explicitly. [Docling XBRL backend](https://github.com/docling-project/docling/blob/main/docling/backend/xml/xbrl_backend.py) · [Arelle Python API](https://arelle.readthedocs.io/en/2.41.4/python_api/python_api.html)

The Google Cloud Item 7 row is untagged. The financial statement notes contain equivalent tagged revenue figures. For FY2024, fact `f-465` references context `c-66`, the Google Cloud segment, USD, and scale 6. Its displayed 43,229 represents 43,229,000,000 USD. Retain the original Item 7 citation location when checking it against the notes.

Match facts using entity, concept, period, dimensions, unit, and value with declared precision. Distinguish direct tags from independently corroborated values. Equal numbers alone cannot establish a match. The SEC Company Facts API covers standard taxonomy facts applying to the entire entity, so segment validation needs filing-level evidence. [Inline XBRL primer](https://www.xbrl.org/WGN/inlineXBRL-part0/WGN-2026-05-19/inlineXBRL-part0-WGN-2026-05-19.html) · [SEC API scope](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)

## 3. Implementation plan

The structured pipeline has been implemented and tested on the full 25-filing corpus in an isolated PostgreSQL instance. The evaluation records the remaining extraction gaps and the results for the FY2025 holdout. [Evaluation](backend/benchmarks/sec/upgrade-results.md) · [Rollout commands](backend/README.md#structured-sec-filing-ingestion)

### Phase 1 — Establish the benchmark

- [x] Freeze representative source excerpts and manually verify expected cells, headers, row groups, periods, units, signs, footnotes, and source locations. Reserve held-out filings before tuning.
- [x] Include the examples above, NVIDIA financial statements, balance sheets, cash flows, mixed units, repeated equal values, blanks, dashes, and layout tables.
- [x] Record current extraction coverage, citation correctness, chunk counts, token costs, and top-five retrieval results for a fixed question set.

### Phase 2 — Compare the two extraction prototypes

- [x] Run the Docling and direct HTML prototypes against the same source excerpts. Score physical span recovery and logical financial accuracy independently.
- [x] Verify reading order and source anchors when combining narrative and tables. Ensure table content appears once.
- [x] Select the parser using the benchmark results and record exceptions that require review.

### Phase 3 — Produce structured filings

- [ ] Assign deterministic identities within each source revision using the accession, source hash, and original table, row, and cell locations.
- [ ] Reconstruct the grid with one identity per source cell. Track merged cells, hidden elements, alignment, indentation, and spacer positions.
- [ ] Build hierarchical column and row labels. Associate currency symbols, percentages, and split parentheses with the correct amounts. Preserve meaningful duplicates, blanks, dashes, and footnotes.
- [ ] Keep the displayed string and normalized decimal value separately. Apply transformations, sign, and scale once. Preserve instant and duration periods.
- [ ] Link verified iXBRL evidence. Mark ambiguous, conflicting, and unsupported cases explicitly. Preserve the original excerpt for review and exclude unresolved values from exact calculations.
- [ ] Generate readable Markdown and versioned structured artifacts from the same records. Include source hashes, parser versions, validation results, and a manifest so a clean checkout can reproduce ingestion.

### Phase 4 — Chunk, store, and index

- [ ] Keep Docling hybrid chunking for narrative passages. Preserve section hierarchy and source identifiers.
- [ ] Keep small tables whole. Split large tables by related rows and very wide tables by logical column groups. Repeat title, periods, units, parent labels, and row identifiers in each relevant chunk.
- [ ] Enforce the 700-token cap on the final embedding input, including context. Preserve a mapping from each citable line to its source cells.
- [ ] Put searchable context in the stored chunk content as well as the embedding input. The current full-text index derives from `content`. Benchmark grouped rows before adding individual fact embeddings.
- [ ] Extend the [SQLAlchemy models](backend/app/database/models/documents.py) through Alembic. Preserve the existing OpenAI embedding dimensions and Postgres full-text search.

| Record | Proposed responsibility |
| --- | --- |
| `source_documents` | Filing identity, source URL, original Markdown, and source hash |
| Extraction revisions | Versioned artifacts, parser and chunking versions, validation status, and active revision |
| `document_tables` | Revision, title, section, ordered rows and columns, source coordinates, and validation status in structured JSONB |
| `document_chunks` | Revision, passage type, table and row references, searchable text, embedding, and line-to-cell mapping |
| `financial_facts` | Source fact ID, accounting concept, decimal value, unit, period, dimensions, and precision |
| `table_fact_links` | Verified links between table cells and fact occurrences, including how each match was established |

### Phase 5 — Retrieve and ground financial answers

- [ ] Preserve [hybrid retrieval](backend/app/retrieval/README.md) with pgvector, full-text search, and reciprocal rank fusion. Add structured lookup for precise numeric questions.
- [ ] Distinguish the filing year from the financial period requested. Filter facts by company, metric, dimensions, period, and unit. Resolve repeated disclosures before aggregating.
- [ ] Use narrative passages for explanations and structured evidence for amounts. Calculate differences and growth rates in backend decimal arithmetic with explicit rounding and zero-denominator handling.
- [ ] Validate that each cited cell belongs to evidence retrieved in the current turn. For growth calculations, cite both source amounts.

### Phase 6 — Render citations and roll out

- [ ] Carry document, revision, chunk, table, row, and column references through the citation API. Resolve each reference against the corresponding source revision.
- [ ] Display the title, period, units, highlighted cells, and nearby rows in the panel. Right-align numbers, support grouped headers, keep row labels visible while scrolling, and provide full-table expansion and a filing link.
- [ ] Verify saved conversations against their original evidence. Retain the existing quote lookup for historical messages that lack structured references.
- [ ] Stage all 25 filings under a new revision. The [current importer](backend/ingest/storage.py) rejects changed Markdown and chunk plans. Scope uniqueness and resume checks to the revision before reindexing.
- [ ] Run the held-out benchmark, inspect failed cases, and compare retrieval and cost against the baseline. Switch the active revision atomically after validation. Keep the prior revision available for rollback and historical citations.

## 4. Proposed acceptance criteria

| Measure | Target |
| --- | ---: |
| Critical benchmark values, signs, scales, and period associations | 100% correct |
| Row and column associations across the benchmark | ≥99% correct |
| Benchmark citations resolving to the intended evidence | 100% |
| Benchmark financial values silently corrupted | 0 |
| Questions with relevant evidence in the top five results | ≥95% |
| Embedding inputs over 700 tokens | 0 |
| Unsupported tables silently discarded | 0 |

Report accuracy and coverage together, including unresolved cases in the evaluation. Break results down by issuer and table type. Track performance on narrative questions and existing saved citations alongside the financial benchmark.

**First milestone** — Deliver the labeled fixtures, baseline report, and side-by-side prototype comparison. Use those results to choose the extraction implementation before changing the production index.
