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
| [Node.js](https://nodejs.org/)                                | 24 (LTS)  | Frontend toolchain                | nodejs.org or `nvm install 24`                               |
| [pnpm](https://pnpm.io/installation)                          | 12.25.1   | Frontend package manager          | `corepack enable` uses the version pinned in `frontend/package.json` |

You also need accounts/keys for external services once the app is wired up. Start with [docs/guides/supabase-setup.md](docs/guides/supabase-setup.md) (account + project), then create an [OpenAI API key](https://platform.openai.com/api-keys) when the LLM layer is wired up.

## Running locally

To be added during the build. Setup guides:

- [Supabase](docs/guides/supabase-setup.md) — account, hosted project (dashboard or CLI)
- [Backend](docs/guides/backend-setup.md)
- [Frontend](docs/guides/frontend-setup.md)

## Deploy to Railway

### Create the services

Connect the same GitHub repository and deployment branch to two services. Set each service's root directory so Railway detects its Dockerfile. In Public Networking, generate a public HTTPS domain for each service and set its target port as shown below. The Dockerfiles provide the start commands. [Railway monorepo setup](https://docs.railway.com/deployments/monorepo) · [Railway Dockerfiles](https://docs.railway.com/builds/dockerfiles)

| Service | Root directory | `PORT` and domain target port | Healthcheck path | Pre-deploy command |
| --- | --- | --- | --- | --- |
| `backend` | `/backend` | `8000` | `/health` | `alembic upgrade head` |
| `frontend` | `/frontend` | `8080` | `/` | |

Set `PORT` and the following variables on the corresponding Railway service. Use the same production Supabase project for both.

| Backend variable | Value |
| --- | --- |
| `SUPABASE_URL` | Production Supabase project URL |
| `SUPABASE_ANON_KEY` | Project's public `anon` key |
| `SUPABASE_SERVICE_ROLE_KEY` | Project's private `service_role` key |
| `DATABASE_URL` | Direct Supabase Postgres connection string with `sslmode=require` |
| `OPENAI_API_KEY` | OpenAI API key |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small`, or the model used to embed the production corpus |
| `OPENAI_EMBEDDING_DIMENSIONS` | `1536` |
| `ALLOWED_ORIGINS` | Frontend HTTPS origin without a trailing slash, for example `https://frontend.example.com` |

Enable **Outbound IPv6** on the Railway backend if the Supabase direct endpoint uses IPv6. The pre-deploy command runs with the backend's variables and stops deployment if the migration fails. [Railway outbound networking](https://docs.railway.com/networking/outbound-networking#outbound-ipv6) · [Railway pre-deploy commands](https://docs.railway.com/deployments/pre-deploy-command) · [Supabase connection options](https://supabase.com/docs/guides/database/connecting-to-postgres)

| Frontend variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | Backend public HTTPS URL, for example `https://backend.example.com` |
| `VITE_SUPABASE_URL` | Production Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Project's public `anon` key |

Vite includes `VITE_*` values in the public browser bundle at build time. Keep private keys and the database URL on the backend service. After changing any frontend variable, run a new build and deployment. [Railway build variables](https://docs.railway.com/builds/dockerfiles#using-variables-at-build-time)

### Configure production Auth

In Supabase Auth, enable **Confirm email** for the Email provider. Set **Site URL** to the frontend HTTPS origin and add the exact frontend root URL with its trailing slash to **Redirect URLs**. Configure custom SMTP for signup confirmation emails to users outside the Supabase organization. [Supabase redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls) · [Supabase Auth SMTP](https://supabase.com/docs/guides/auth/auth-smtp)

### Migrate and ingest

Deploy the upgraded backend and confirm that its pre-deploy command reached Alembic head. Build the corpus from a checkout with the matching SEC downloads and Docling exports. Configure that checkout with the production backend variables in the gitignored `backend/.env` and use a network that can reach the database. [Structured ingestion and rollback](backend/README.md#structured-sec-filing-ingestion)

```bash
cd backend
uv run --locked alembic current --check-heads
```

After the migration check passes, build the artifacts and review the manifest before staging. Activate the staged revision after verification.

```bash
uv run --locked --extra ingest python -m ingest.sec build
uv run --locked --extra ingest python -m ingest.sec stage
uv run --locked --extra ingest python -m ingest.sec activate
```

On a later corpus update, repeat the same sequence. Search keeps using the active revision until activation.

### Verify the deployed URLs

1. Open `/health` on the backend domain and confirm it returns `{"status":"ok"}`.
2. Open the frontend domain, sign up with a real Document GenAI test email, follow the confirmation link, and sign in.
3. Start a chat and ask how Apple broke down 2025 net sales by product. Confirm the answer streams and a citation opens the filing excerpt.
4. Reload the thread URL directly and confirm the saved chat and its citations reappear.

## Sample SEC data

Use the standalone downloader to fetch a small local 10-K sample from SEC EDGAR.
Edit the params at the top of `data/download.py`, especially `USER_AGENT`, then run:

```bash
uv run data/download.py
```

By default this downloads the latest 5 10-K filings for AAPL, MSFT, NVDA, AMZN, and GOOGL into year folders under `data/downloads/` and writes a `manifest.json`.
Downloaded files are gitignored; the `data/` folder itself stays in git for the script and notes.
