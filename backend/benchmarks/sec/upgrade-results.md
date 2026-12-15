# Structured SEC extraction evaluation

The evaluation used all 25 filings and an isolated PostgreSQL 17 instance with pgvector. Retrieval used live OpenAI query embeddings and the same ticker, filing year and lexical queries as the baseline. The five FY2025 filings remained held out from prototype selection. [Baseline](baseline.md) · [Fixtures](fixtures.json) · [Questions](questions.json)

| Measure | Original | Structured |
| --- | ---: | ---: |
| Exact citations on the 23 labeled financial rows | 1/23 | 23/23 |
| Exact citations on the five FY2025 rows | 0/5 | 5/5 |
| Relevant evidence in ranked top five | 15/17 | 17/17 |
| Relevant evidence with adjacent chunks | 17/17 | 17/17 |
| Local embedding input tokens | 3,787,024 | 1,920,887 |
| Local chunk count | 6,858 | 7,387 |
| Inputs over the 700-token cap | 0 | 0 |

Both retrieval scores count equivalent disclosures listed in the fixtures. The structured test matches labeled amounts and row context in ranked passages. For Alphabet, the segment notes qualified as an equivalent source. The exact fact lookup also found the 2024 Item 7 table. Its cited row showed USD 33,088 million and USD 43,229 million. The backend calculated 30.65% using the two linked facts.

## Parser choice and coverage

The prototypes both recovered the physical span coordinates on all 17 labeled tables. Using the same normalization, direct HTML recovered 23/23 labeled financial rows with their units and grouping. Docling's structured representation recovered 20/23 and had no links to the source iXBRL tags in the prototype. The HTML parser retained 393 tagged cells across the excerpts. Docling still provides the narrative export and token-aware narrative chunking.

| Status across the full corpus | Tables |
| --- | ---: |
| Normalized | 585 |
| Structured with cells flagged for review | 527 |
| Layout | 313 |
| Unsupported logical structure | 1,355 |

Unsupported tables retain physical cells in the structured artifact and visible text in retrieval. They require more normalization rules before they can provide structured citations. The full filing run preserved 33,835 numeric iXBRL occurrences, of which 33,519 parsed and 316 remain unresolved. The ingestion code handles the numeric transformations observed most often in the corpus. It does not perform Arelle taxonomy validation or interpret typed dimensions. Tagged values with unknown transformations, conflicting units or periods, or a different presentation sign are excluded from automated calculations.

## Reproduce

From `backend/`, build the structured artifacts with `uv run --locked --extra ingest python -m ingest.sec build`. Run the parser comparison and citation replay with `uv run --locked --extra ingest python -m benchmarks.sec.compare`. After staging and activating in a test database, set `DATABASE_URL` to that database for `uv run --locked --extra ingest python -m benchmarks.sec.search`. The last command calls OpenAI and reads ranked results from the active revisions.
