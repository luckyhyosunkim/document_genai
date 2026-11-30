# Document GenAI

An internal AI chatbot that lets analysts query a corpus of documents in plain English and get sourced, citable answers.

## Stack

| Layer            | Choice                                              |
| ---------------- | --------------------------------------------------- |
| Backend          | Python + FastAPI                                    |
| Frontend         | Vite + React SPA + TypeScript                       |
| Database         | Supabase Postgres (users, chats, documents, chunks) |
| Migrations       | SQLAlchemy models + Alembic                         |
| Retrieval        | Supabase `pgvector` + Postgres full-text search     |
| Auth             | Supabase Auth (email only)                          |
| Hosting          | Railway                                             |
| LLM + embeddings | OpenAI                                              |

## Repo layout

```text
document-genai/
├── AGENTS.md           # agent instructions (read first)
├── README.md           # this file
├── data/               # local corpus + download script (payloads gitignored)
├── docs/
│   └── client-brief.md # the client one-pager
├── backend/            # FastAPI service
└── frontend/           # React SPA (Vite)
```

## Prerequisites

Install these before setting up `backend/` or `frontend/`:

| Tool                                                          | Version   | Used for                          | Install                                                      |
| ------------------------------------------------------------- | --------- | --------------------------------- | ------------------------------------------------------------ |
| [Python](https://www.python.org/downloads/)                   | 3.12+     | Backend runtime                   | OS package manager or python.org                             |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | latest    | Backend deps + `data/download.py` | `curl -LsSf https://astral.sh/uv/install.sh \| sh`           |
| [Node.js](https://nodejs.org/)                                | 20+ (LTS) | Frontend toolchain                | nodejs.org or `nvm install --lts`                            |
| [pnpm](https://pnpm.io/installation)                          | latest    | Frontend package manager          | `corepack enable && corepack prepare pnpm@latest --activate` |
