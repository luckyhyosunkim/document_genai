# SEC filing retrieval

Retrieval searches the ingested SEC filings in Supabase by meaning and by keyword, then combines the two rankings. Run a read-only search from `backend/` with the CLI.

```bash
uv run python -m app.retrieval 'How did Apple break down net sales by product?' \
  --ticker AAPL --fiscal-year 2025
```

## Defaults

| Setting | Default and behavior |
| --- | --- |
| `query` | Required. The retriever trims it, accepts 1–2,000 characters, and generates one embedding. |
| `--lexical-query` | The CLI extracts three to five terms when this flag is omitted. An override follows the same length rules as `query` and accepts Postgres web-search syntax. |
| `--ticker` | Searches all tickers when omitted. A supplied ticker is trimmed, uppercased, and limited to 12 characters. It starts with a letter or digit and can also contain dots or hyphens. |
| `--fiscal-year` | Searches all years when omitted. Accepts 1–9999 and matches the filing’s report year, falling back to the filing date’s year when the report date is missing. |
| `--limit` | Returns up to 10 ranked hits by default in the CLI and direct retrieval. The chat tool defaults to 5. Both accept 1–10 and apply the limit after fusion. |
| Candidates | Each search branch contributes up to 50 chunks. Ticker and year filters apply to both branches. |
| Semantic search | Uses pgvector cosine distance. Unfiltered searches can use the HNSW index with `hnsw.ef_search = 100`. Filtered searches rank eligible chunks by exact distance. |
| Keyword search | Quotes each selected term and joins them with `OR`, so a chunk can match any of the selected phrases. Uses Postgres English full-text search with `websearch_to_tsquery` and `ts_rank_cd`. A query with no searchable terms contributes an empty keyword ranking. |
| Rank fusion | Reciprocal Rank Fusion uses `k = 60` and equal weight for both rankings. Ties sort by chunk UUID. |
| Context | Each hit includes up to one previous and one next chunk in the same filing. Missing section and page metadata appear as `null` and `[]`, respectively. |
| Timeouts | 10 seconds to connect to Postgres, 15 seconds per SQL statement, and a 30-second OpenAI client timeout. |

The retriever uses `DATABASE_URL` to connect to Postgres and `OPENAI_API_KEY` to generate query embeddings. Set `OPENAI_EMBEDDING_MODEL` to the model used for ingestion and `OPENAI_EMBEDDING_DIMENSIONS` to `1536` to match `document_chunks.embedding`. Direct searches use `OPENAI_CHAT_MODEL` to select keywords when no override is supplied. The chat agent selects those terms in its existing `search_filings` call. [Settings](../config.py) · [Agent tools](../assistant/retrieval_tools.py)

## How a search runs

```mermaid
flowchart TD
    request["CLI or search_filings tool"] --> validate["Validate question, filters, and limit"]
    validate --> embed["Embed the question with OpenAI"]
    validate --> terms["Select three to five terms or use a keyword override"]
    embed --> semantic["Rank up to 50 chunks by cosine distance"]
    terms --> lexical["Rank up to 50 chunks by keyword match"]
    semantic --> fuse["Fuse both rankings and apply the result limit"]
    lexical --> fuse
    fuse --> load["Load passages, filing metadata, and adjacent chunks"]
    load --> results["Return ranked hits with branch ranks and source URLs"]
```

The semantic query runs first, followed by the keyword query and passage loading. All three share one read-only, repeatable-read Postgres transaction with `public` and `extensions` on its search path. Semantic search compares the question vector to stored embeddings, and keyword search ranks matches against the `search_vector` generated from each chunk’s text. The pool checks connections before use, and SQLAlchemy hides bound parameters in logs and errors. [Retriever](retriever.py) · [Queries](queries.py)

Fusion takes the union of the two lists by chunk ID. A chunk earns `1 / (60 + rank)` for each list where it appears, with ranks starting at 1. The retriever loads the highest-scoring chunks and their neighbors with the filing details. The CLI prints each hit’s branch ranks, fused score, source URL, and a preview of up to 360 characters. [Fusion](fusion.py) · [CLI](__main__.py)

The agent tools also support reading a chunk and its immediate neighbors by UUID. These lookups use Postgres directly and require a chunk ID already returned by a tool in the same turn. [Agent tools](../assistant/retrieval_tools.py)
