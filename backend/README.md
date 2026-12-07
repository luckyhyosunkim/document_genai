# Backend

FastAPI service for Document Copilot. Python 3.12+, managed with [uv](https://docs.astral.sh/uv/).

## Setup

```bash
cd backend
cp .env.example .env   # fill in Supabase, Postgres, and OpenAI values
uv sync
```

## Run

```bash
uv run uvicorn app.main:app --reload
```

- API: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

Alternative: `uv run python app/main.py`

## Day-to-day

| Task                  | Command                             |
| --------------------- | ----------------------------------- |
| Install / update deps | `uv sync`                           |
| Add a dependency      | `uv add <package>`                  |
| Lint                  | `uv run ruff check .`               |
| Tests                 | `uv run pytest`                     |
| DB migrations         | `uv run alembic upgrade head`       |
| Preview SEC ingestion | `uv run python -m ingest --dry-run` |

### SEC filing ingestion

Run these commands from `backend/`. The importer reads `../data/markdown/manifest.json`
and uses Docling's hybrid chunker with a 700-token cap on the text sent for embedding.
Preview mode reports the chunk count, input tokens, and estimated embedding cost
without calling the OpenAI API or connecting to Supabase.

```bash
uv run python -m ingest --dry-run
uv run python -m ingest --dry-run --accession 0000320193-25-000079 --chunk-index 59
```

The second command previews the Apple 2025 revenue-by-category table. After
reviewing that chunk, use the smoke test to insert and verify one embedding in
the configured Supabase database.

```bash
uv run python -m ingest --smoke-test --accession 0000320193-25-000079 --chunk-index 59 --search-term iPhone
```

Once the smoke test passes, use `uv run python -m ingest --write` to import the
remaining chunks. The importer resumes by chunk index and checks that existing
rows match the current chunk plan. An incompatible chunk set stops the import
before embeddings are requested. It requires a separate reindex.

Env vars are read from `.env` via `app.config.settings` — do not call `os.getenv` in app code.

More detail (Alembic init, Jupyter kernel, ingestion): [docs/guides/backend-setup.md](../docs/guides/backend-setup.md).

### SEC filing retrieval

From `backend/`, run a read-only search to see fused results, the rank from each search branch, and links to the original filings. The command uses one OpenAI query embedding and reads the configured Supabase corpus. Use `--lexical-query` to give the full-text branch focused terms or quoted phrases. `--ticker` and `--fiscal-year` apply to both branches.

```bash
uv run python -m app.retrieval 'How did Apple break down net sales by product?' \
  --lexical-query 'iPhone Services Mac iPad' --ticker AAPL --fiscal-year 2025
```

The default test suite runs locally. Run the opt-in check against the ingested corpus with `uv run pytest -m integration -s tests/retrieval/test_corpus.py`. It uses seven query embeddings and verifies known evidence and filing filters. The typed PydanticAI tools are in [retrieval_tools.py](app/assistant/retrieval_tools.py).
