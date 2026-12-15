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
| Tests                 | `uv run --extra ingest pytest`      |
| DB migrations         | `uv run alembic upgrade head`       |
| Build structured SEC corpus | `uv run --locked --extra ingest python -m ingest.sec build` |

### Structured SEC filing ingestion

From `backend/`, build the corpus from `../data/downloads/` and the matching
Docling exports in `../data/markdown/`. The build writes a revision manifest,
structured data and readable Markdown under `../data/structured/`. It also
reports tables that require review. See the [benchmark and coverage](benchmarks/sec/upgrade-results.md).

```bash
uv run --locked --extra ingest python -m ingest.sec build
uv run --locked alembic upgrade head
uv run --locked --extra ingest python -m ingest.sec stage
uv run --locked --extra ingest python -m ingest.sec activate
```

Apply the migration before starting the upgraded backend. Upgrade every backend
reader before staging, because older readers query all chunk revisions. Staging
uses the configured OpenAI embeddings and resumes any interrupted revision.
Activation checks completeness and switches the whole manifest in one transaction.
Search uses the active revision. Saved citations continue to resolve archived
chunks by ID. Use `uv run --locked --extra ingest python -m ingest.sec rollback`
with the same manifest to reactivate the previous corpus when one exists.

### Original Markdown ingestion

Run these commands from `backend/`. The importer reads `../data/markdown/manifest.json`
and uses Docling's hybrid chunker with a 700-token cap on the text sent for embedding.
Preview mode reports the chunk count, input tokens, and estimated embedding cost
without calling the OpenAI API or connecting to Supabase.

```bash
uv run --extra ingest python -m ingest --dry-run
uv run --extra ingest python -m ingest --dry-run --accession 0000320193-25-000079 --chunk-index 59
```

The second command previews the Apple 2025 revenue-by-category table. After
reviewing that chunk, use the smoke test to insert and verify one embedding in
the configured Supabase database.

```bash
uv run --extra ingest python -m ingest --smoke-test --accession 0000320193-25-000079 --chunk-index 59 --search-term iPhone
```

Once the smoke test passes, use `uv run --extra ingest python -m ingest --write` to import the
remaining chunks. The importer resumes by chunk index and checks that existing
rows match the current chunk plan. An incompatible chunk set stops the import
before embeddings are requested. It requires a separate reindex.

Use the original importer for reproducing the Markdown baseline.

More detail (Alembic init, Jupyter kernel, ingestion): [docs/guides/backend-setup.md](../docs/guides/backend-setup.md).

### SEC filing retrieval

From `backend/`, run a read-only search to see fused results, the rank from each search branch, and links to the original filings. The command embeds the question and selects three to five terms for full-text search. Use `--lexical-query` to supply a custom full-text query. `--ticker` and `--fiscal-year` apply to both branches. [Retrieval defaults and pipeline](app/retrieval/README.md)

```bash
uv run python -m app.retrieval 'How did Apple break down net sales by product?' \
  --ticker AAPL --fiscal-year 2025
```

The default test suite runs locally. Run the opt-in check against the ingested corpus with `uv run pytest -m integration -s tests/retrieval/test_corpus.py`. It runs seven searches to verify keyword extraction, known evidence, and filing filters. The typed PydanticAI tools are in [retrieval_tools.py](app/assistant/retrieval_tools.py).

### Grounded chat

Apply the Alembic migrations to the target database before using the grounded chat backend. Revision `0003_commit_chat_citations` saves both messages and their verified citations in one transaction. Test the migration and chat flow on an isolated project before rolling it out. The answer model is configured with `OPENAI_CHAT_MODEL` and defaults to `gpt-5.4-mini`. It uses the existing OpenAI API key.

Chat shows live progress while the agent reads the conversation, searches filings, reviews evidence, prepares the answer, and verifies citations. The backend saves the reply before sending answer text. The stream and saved history carry matching `data-citation` parts, and clicking a numbered reference opens the exact excerpt and its filing link. `data-turn-status` and `data-turn-error` are transient stream events and stay out of chat history.

Run `uv run --extra ingest pytest` for local checks. Run `uv run pytest -m integration -s tests/chat/test_grounded_corpus.py` to send six acceptance questions to the configured OpenAI model and read evidence from the existing Supabase corpus. That suite exercises the agent without saving chat turns.
