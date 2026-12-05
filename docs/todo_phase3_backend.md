# Phase 3 backend chat shell

Phase 3 adds an authenticated chat API. Users can create and list their own threads, send a message, see a fixed assistant reply arrive in chunks, and reload the saved conversation. The reply is a stub. Retrieval, citations, thread rename and deletion, and the browser chat UI are outside this backend checklist.

## 1. Check implementation status

- [x] Register authenticated routes to list threads, create threads, and load message history. [Chat router](../backend/app/api/chat.py) · [FastAPI registration](../backend/app/main.py)
- [x] Validate AI SDK UI messages and stream a stubbed reply over SSE. [Request models](../backend/app/chat/schemas.py) · [Stream encoder](../backend/app/chat/stream.py)
- [x] Save the user and assistant messages in one transaction before sending the stream's success event. Replay a duplicate send without adding rows. [Supabase chat queries](../backend/app/database/chats.py) · [Alembic revision 0002](../backend/alembic/versions/0002_commit_chat_turn.py)
- [x] Return `403` for another user's thread and apply row-level security to history reads. [Ownership check and history queries](../backend/app/database/chats.py)
- [x] Verify the routes, migration, and stream-to-history flow locally. [Route tests](../backend/tests/chat/test_routes.py) · [Local verification results](#local-verification-results)
- [ ] Verify against a hosted test Supabase project. [Test project checklist](#4-verify-on-a-test-supabase-project)

## 2. Use the HTTP contract

Send a Supabase access token in the `Authorization: Bearer <token>` header for each request. The backend gets the owner ID from the verified Supabase user.

| Method and path | Input | Expected response |
| --- | --- | --- |
| `GET /chat/threads` | Optional `limit` from 1 to 100. Default is 25 | `200` with the caller's thread summaries sorted by `updatedAt` descending, then ID descending |
| `POST /chat/threads` | A JSON object. Send `{}` for an untitled thread or `{"title":"Research notes"}`. Titles are trimmed and limited to 120 characters | `201` with `id`, `title`, `createdAt`, and `updatedAt`. Omitted or blank titles are stored as null |
| `GET /chat/threads/{thread_id}/messages` | Thread UUID | `200` with `{"messages":[...]}` in saved position order. An empty thread returns `{"messages":[]}` |
| `POST /chat/stream` | JSON body with `threadId` and `messages` | `200` with an AI SDK UI message stream. The successful `finish` event follows the database commit |

```json
{
  "threadId": "30ab88bc-4ea0-4338-9704-231c6b376f93",
  "messages": [
    {
      "id": "user-message-1",
      "role": "user",
      "parts": [{ "type": "text", "text": "What is in this filing?" }]
    }
  ]
}
```

The stream accepts up to 200 messages containing text parts with `user` or `assistant` roles. Each message ID is an opaque string of up to 128 characters. Each message can contain up to 100 parts and 8,000 text characters. The final message must be a user message with non-blank text. The backend saves only the final user message and its assistant reply. The frontend can send just that final message in Phase 3 and load the canonical conversation from history. Rows with null `message_json` are reconstructed from their database ID, role, and text content.

| Outcome | What the client receives |
| --- | --- |
| Invalid or missing access token | `401` before the stream opens |
| Thread exists and belongs to another user | `403` before history or stream content is returned |
| Thread UUID has no matching row | `404` |
| Invalid request body or parameters | `422` |
| A saved message ID is reused with different canonical parts | `409` if detected before streaming. A conflict discovered during the commit produces an SSE error |
| The write fails after streaming starts | An SSE `error` event and `[DONE]`, with no success `finish` event |

The backend uses the caller's token for list, create, history, and replay reads so Supabase applies row-level security. RLS hides both missing and foreign-owned threads from the caller. To distinguish them, the backend uses its service role to fetch only the owner ID after verifying authentication. The `403` reveals that the supplied UUID exists, while the response leaves the owner and conversation private.

## 3. Follow a send from request to saved history

```mermaid
sequenceDiagram
    participant UI as Browser or HTTP client
    participant API as FastAPI
    participant Auth as Supabase Auth
    participant DB as Supabase Postgres

    UI->>API: POST /chat/stream with token and UI message
    API->>Auth: Verify bearer token
    Auth-->>API: Verified identity or rejection
    alt Invalid or missing token
        API-->>UI: HTTP 401
    else Verified identity
        API->>DB: Look up owner by thread UUID
        alt Missing thread or different owner
            API-->>UI: HTTP 404 or 403
        else Caller owns thread
            API->>DB: Look for a saved turn by user message ID under RLS
            alt Same ID with a different payload
                API-->>UI: HTTP 409
            else Saved turn matches
                API-->>UI: Replay saved reply and send finish then DONE
            else New turn
                API-->>UI: SSE start, text-start, deltas, text-end
                API->>DB: Lock thread and commit both messages together
                alt Commit confirmed
                    API-->>UI: SSE finish then DONE
                else Write failed or commit unconfirmed
                    API-->>UI: SSE error then DONE
                end
            end
        end
    end
```

The stream uses `Content-Type: text/event-stream` and `x-vercel-ai-ui-message-stream: v1`. FastAPI exposes the protocol header through CORS. Each event is an SSE `data:` frame followed by a blank line, and `[DONE]` terminates the stream. The browser uses the AI SDK transport for this request and the JSON API client for the other three endpoints. [AI SDK stream protocol](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) · [AI SDK transport](https://ai-sdk.dev/docs/ai-sdk-ui/transport)

The service-role-only `commit_chat_turn` function locks the thread row, rechecks the owner, and appends consecutive user and assistant positions. Both rows and the updated thread timestamp commit together. The unique index on thread and user message ID prevents duplicate turns, and the assistant ID stays stable for a retry. If the client disconnects before saving starts, the backend skips the write. If the connection drops during commit, reload history or retry with the same user message ID to determine the result.

Revision `0002_commit_chat_turn` also backfills `public.users` and adds a signup trigger. This satisfies the thread owner's foreign key for both existing accounts and new signups.

## 4. Verify on a test Supabase project

Run these steps in order. Local checks passed for the code and SQL. The hosted checks below remain open.

- [ ] **Apply the migration.** From `backend/`, point settings at a test Supabase project, using its direct or session-mode Postgres connection for Alembic. Run `uv run alembic upgrade head` and confirm `uv run alembic current` reports `0002_commit_chat_turn`. Verify that a user created before the migration and a user created after it can both create a thread.
- [ ] **Check ownership with two users.** With user A's bearer token, create a thread and confirm it appears in A's list with empty history. With user B's token, confirm A's thread is absent from B's list and that both history and streaming return `403` for A's thread. Use a valid unused UUID to verify `404`. Check that the authenticated role cannot call the commit function directly.
- [ ] **Send a turn and read it back.** Use an unbuffered client such as `curl -N` with A's token and the sample body above. Confirm multiple deltas arrive before `finish` and `[DONE]`. Fetch history and confirm exactly two messages in user-then-assistant order, with the assistant ID matching the SSE `start` frame.
- [ ] **Check replay and concurrent writes.** Resend the same body and confirm it replays the same assistant ID without adding rows. Change the text while preserving the ID and expect `409`. Send two distinct user message IDs concurrently to one thread and confirm the database has four new rows at distinct, consecutive positions, with each pair kept together.
- [ ] **Verify the browser integration.** Point the frontend at the backend configured for the test project, then send a message and check that the stub arrives incrementally. Refresh the page and confirm the same conversation loads from the history endpoint.

## Local verification results

- [x] All seven offline route tests passed. They cover verified ownership, `401`, `403`, `404`, malformed input, SSE framing, saved history, replay, legacy row conversion, and the SSE error on write failure.
- [x] A direct check of the async stream confirmed that text frames precede the persistence call, the `finish` frame follows it, and a disconnect before persistence skips the write.
- [x] The generated Alembic upgrade and downgrade SQL ran on local PostgreSQL. The checks covered signup provisioning, caller visibility under RLS, function grants, ordered inserts, rollback, duplicate retries, and retained chat rows after downgrade.
- [x] Ruff and `git diff --check` passed for the Phase 3 work. The local database run used a single connection. Parallel writes and live Supabase/PostgREST behavior remain part of the hosted checklist.
- [x] The local Chrome check used real FastAPI routes and isolated PostgreSQL behind a Supabase API substitute. It verified thread creation, incremental replies, retry, history reload, and second-user denial.

### Related documents

- [Phase 3 TODOs](todos.md#phase-3--chat-shell-vertical-slice-stubbed)
- [Architecture streaming contract](architecture.md#streaming-contract)
- [Initial chat schema and RLS policies](../backend/alembic/versions/0001_initial_schema.py)
