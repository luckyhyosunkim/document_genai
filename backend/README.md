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

| Task                   | Command                       |
| ---------------------- | ----------------------------- |
| Install / update deps  | `uv sync`                     |
| Add a dependency       | `uv add <package>`            |
| Lint                   | `uv run ruff check .`         |
| Tests                  | `uv run pytest`               |
| DB migrations          | `uv run alembic upgrade head` |
| Import SEC filings     | `uv run python -m ingest`    |

Ingestion reads `../data/markdown/manifest.json` and its Markdown files. It stores
the full filings in Postgres, then creates embedded search chunks using the
backend's configured OpenAI model. Rerunning the command skips existing chunks
and resumes with the remaining filings.

Env vars are read from `.env` via `app.config.settings` — do not call `os.getenv` in app code.

More detail (Alembic init, Jupyter kernel, ingestion): [docs/guides/backend-setup.md](../docs/guides/backend-setup.md).
