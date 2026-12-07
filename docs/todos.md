# Document GenAI — implementation checklist

Work top to bottom. Each phase unlocks the next. Check items off as you go.

## Where to start: backend, frontend, or both?

**Start with foundation, then backend-led vertical slices.**

| Order                             | Why                                                                                                                    |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| 1. Supabase + sample data         | Everything persists here; you need a project and a corpus to test against.                                             |
| 2. Backend schema + migrations    | Auth, chat, retrieval, and citations all depend on the data model.                                                     |
| 3. Thin vertical slices           | Wire auth, then a stubbed chat stream, then real RAG — each slice touches frontend + backend together.                 |
| 4. Frontend in parallel (lightly) | Scaffold the SPA early, but don't build citation UI or chat polish until the backend can return real grounded answers. |

The critical path is **data model → ingestion → retrieval → LLM → citations**. The frontend is mostly a streaming chat shell with auth and citation display — it shouldn't get far ahead of working APIs.

---

## Phase 0 — Prerequisites & foundation

- [x] Install toolchain: Python 3.12+, `uv`, Node 20+, `pnpm` (see [README](../README.md))
- [x] Create Supabase project and collect credentials ([supabase-setup](guides/supabase-setup.md))
- [x] Create OpenAI API key (needed from Phase 6 onward)
- [x] Set `USER_AGENT` in `data/download.py` and download sample 10-K corpus:
  ```bash
  uv run data/download.py
  ```
- [x] Confirm `data/downloads/manifest.json` lists AAPL, MSFT, NVDA, TSLA, GOOGL filings (2021–2025)

---

## Phase 1 — Backend scaffold & database

Goal: a running FastAPI service with a migrated Supabase schema.

- [x] Init backend deps and project layout ([backend-setup](guides/backend-setup.md))
- [x] `app/config.py` — settings module, fail fast on missing env vars
- [x] `app/main.py` — FastAPI app, CORS, health check (`GET /health`)
- [x] SQLAlchemy models in `app/database/models/`:
  - [x] `users`
  - [x] `source_documents`
  - [x] `document_chunks` (embedding + generated `tsvector`)
  - [x] `chat_threads`
  - [x] `chat_messages`
  - [x] `message_citations`
- [x] Alembic init + first migration:
  - [x] `create extension if not exists vector`
  - [x] `vector(1536)` embedding column
  - [x] generated `tsvector` column on chunks
  - [x] HNSW index (vector) + GIN index (full-text)
  - [x] RLS policies (users see only their own chats)
- [x] `uv run alembic upgrade head` against Supabase direct connection
- [x] `app/database/supabase.py` — user-scoped and service-role clients
- [x] Verify: `uv run uvicorn app.main:app --reload` → health check returns 200

---

## Phase 2 — Auth (full stack)

Goal: analysts can sign in with email; backend rejects unauthenticated requests.

**Backend**

- [x] `app/auth/dependencies.py` — verify `Authorization: Bearer <supabase_jwt>`, expose `get_current_user`
- [x] Reject missing/expired tokens with `401` before any chat or retrieval work

**Frontend**

- [x] Scaffold Vite + React + TypeScript + Tailwind + shadcn ([frontend-setup](guides/frontend-setup.md))
- [x] `src/lib/env.ts` — validate `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`
- [x] `src/lib/supabase.ts` — browser Supabase client
- [x] `src/lib/http.ts` + `src/lib/api.ts` — fetch wrapper with automatic bearer token
- [x] Sign-in / sign-up pages (email only, no SSO)
- [x] Protected routes — redirect unauthenticated users to login
- [x] Verify: sign up, sign in, token reaches backend on a test authenticated endpoint

---

## Phase 3 — Chat shell (vertical slice, stubbed)

Goal: end-to-end chat UI streaming from FastAPI, no real retrieval yet.

**Backend**

- [x] Chat thread CRUD: list threads, create thread, load message history
- [x] `POST /chat/stream` — accepts AI SDK message format, streams a stubbed assistant reply
- [x] Persist user + assistant messages to `chat_messages` after stream completes
- [x] `403` when user accesses another user's thread

**Frontend**

- [x] React Router: login, chat list, chat thread routes
- [x] AI SDK chat primitives pointed at `POST /chat/stream` with Supabase bearer token
- [x] Thread sidebar (past conversations)
- [x] Basic message list + input + streaming indicator
- [x] Verify: create thread, send message, see streamed stub response, reload and see history

Verified locally in Chrome with the real FastAPI routes and an isolated PostgreSQL database behind a Supabase API substitute. Hosted Supabase and deployed deep-link verification are still pending.

---

## Phase 4 — Ingestion pipeline

Goal: SEC filings in the corpus are parsed, chunked, embedded, and stored in Supabase.

- [x] `ingest/` scripts (or CLI entrypoint) for one-off corpus loading
- [x] HTML → normalized Markdown extraction (preserve page/section metadata)
- [x] Chunking strategy (size + overlap; store chunk index, page, section, ticker, filing type, year)
- [x] Write `source_documents` rows with filing metadata from `manifest.json`
- [x] Write `document_chunks` rows with text + metadata
- [x] OpenAI embedding generation → store `vector(1536)` per chunk
- [x] Generated `tsvector` populated for full-text search
- [x] Idempotent re-run (skip already-ingested documents)
- [x] Unit tests: chunking logic, metadata extraction
- [x] Run ingestion on full sample corpus (25 filings × 5 companies)
- [x] Verify: chunks exist in Supabase; spot-check a known passage (e.g. Apple revenue mix table)

---

## Phase 5 — Retrieval

Goal: a user question returns ranked, relevant source passages.

- [x] `retrieval/queries.py` — pgvector semantic search over `document_chunks`
- [x] `retrieval/queries.py` — Postgres full-text search over `search_vector`
- [x] `retrieval/fusion.py` — Reciprocal Rank Fusion in Python
- [x] `retrieval/retriever.py` — query → fused ranked passages + neighbor chunks
- [x] Typed PydanticAI retrieval tools and a read-only CLI for inspecting ranks
- [x] Unit tests for fusion, SQL assembly, passage loading, and tool calls
- [x] Opt-in integration test against the ingested Supabase corpus
- [x] Verify representative [client brief](client-brief.md) searches on Apple revenue mix, Alphabet cloud revenue, and NVIDIA supply constraints

The live check found the expected evidence in the first fused result or its immediate neighbors for all six supported searches. The Amazon-filtered search returned zero results because the sample contains Tesla in its place. Apple's hosted revenue table spans consecutive chunks, so the verification checks both the selected passage and its neighbors. [Replay the checks](../backend/README.md#sec-filing-retrieval)

---

## Phase 6 — LLM agent & grounding

Goal: grounded answers with enforced citations — the core product contract.

- [x] `assistant/instructions.md` — require filing evidence for claims and abstain when evidence is insufficient
- [x] PydanticAI agent with typed deps (`DocumentAgentDeps`) and output (`GroundedAnswer`)
- [x] Register Phase 5 retrieval tools and track evidence returned during the current turn
- [x] Prepare and validate the answer, commit the turn, then stream the saved reply
- [x] Resolve each citation to a retrieved chunk and copy its exact source line
- [x] Stream text and citation metadata and preserve both in history and replay
- [x] Persist `message_citations` atomically with their assistant messages
- [x] Unit tests for citations, grounding, message conversion, retries, and failure handling
- [x] Verify rollback, authorization, and replay in isolated PostgreSQL and test stream and history reload in Chrome
- [ ] Apply migration `0003_commit_chat_citations` to a hosted test Supabase project and verify the deployed chat flow
- [x] Verify representative [client brief](client-brief.md#example-analyst-questions) questions against the live corpus
  - [x] Apple, Alphabet, and NVIDIA answers link exact excerpts to their filings and include sections and any available page numbers
  - [x] The Amazon question and a follow-up with an unspecified company return insufficient evidence
  - [x] Question 10 (generative AI margins) refuses to infer beyond filings

---

## Phase 7 — Trust UI (citations & source passages)

Goal: analysts can verify every claim in one click — this is what makes the product usable.

- [x] Inline citation buttons on assistant messages open the source panel with filing metadata and the exact excerpt
- [x] Empty states cover new conversations and insufficient evidence
- [x] Chat handles expired authentication, retrieval and verification failures, network failures, and unconfirmed saves
- [x] Show live stages during the assistant run and clear them when the request ends
- [x] Verify progress, citation access, keyboard navigation, narrow viewports, history reload, and retries in isolated Chrome

---

## Phase 8 — Pilot readiness

Goal: 5 senior analysts can use it for a week and report ≥3 hours saved per analyst per week.

- [ ] README "Running locally" section — copy-paste commands for backend + frontend + env vars
- [ ] Seed or document how to ingest/update the corpus
- [ ] Test all 10 example questions from the client brief
- [ ] Confirm chat history persists across sessions
- [ ] Confirm ~40-user scale assumptions (no hardcoded single-user shortcuts)
- [ ] Basic structured logging on backend (`structlog`) for debugging failed turns
- [ ] Review latency: streaming starts within a few seconds for typical queries

---

## Phase 9 — Deployment (Railway)

See [Deploy to Railway](../README.md#deploy-to-railway) for service configuration and the production rollout steps.

- [ ] Railway: backend service (Uvicorn, env vars, `ALLOWED_ORIGINS`)
- [ ] Railway: frontend service (Vite build, `VITE_*` env vars at build time)
- [ ] Supabase: re-enable email confirmation for production if disabled during dev
- [ ] Run `alembic upgrade head` against production Supabase (direct connection)
- [ ] Run ingestion against production database
- [ ] End-to-end test on deployed URLs with a real Document-GenAI email account

---

## Quick reference

| Doc                                                  | Purpose                                       |
| ---------------------------------------------------- | --------------------------------------------- |
| [client-brief.md](client-brief.md)                   | What Driftwood needs and example questions    |
| [architecture.md](architecture.md)                   | System design, data model, streaming contract |
| [guides/supabase-setup.md](guides/supabase-setup.md) | Hosted Postgres + Auth                        |
| [guides/backend-setup.md](guides/backend-setup.md)   | FastAPI + Alembic commands                    |
| [guides/frontend-setup.md](guides/frontend-setup.md) | Vite + React scaffold commands                |
