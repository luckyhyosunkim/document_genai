# Phase 3 frontend implementation plan

Build the signed-in chat shell for the stubbed FastAPI assistant. A user can create a thread, send a message, watch the assistant text arrive, return to a previous thread from the sidebar, and reload the conversation from Supabase-backed history. The frontend uses the existing browser Supabase session and React Router. FastAPI owns authorization, message positions, and persistence.

## 1. Add protected chat routes

- [ ] Keep the existing `BrowserRouter`, `/sign-in`, `/sign-up`, and `RequireSession`. Move the narrow authentication card into the auth layout so the protected chat workspace can use the full viewport.
- [ ] Add a protected `/chat` layout with a sidebar and an `Outlet`. Its index shows a prompt to choose a previous thread or create one. The detail route, `/chat/:threadId`, loads the selected thread by the URL parameter.
- [ ] Redirect `/` to `/chat` for signed-in users. Keep `/` as a working destination for existing signup confirmation links. Preserve `RequireSession`'s return path so a signed-out visitor opening a chat link returns to that same thread after signing in.
- [ ] Preserve sign-out in the protected workspace. Wait for session restoration before issuing chat requests. Scope the workspace to the authenticated user ID so a session change clears the old sidebar and conversation state. Verify the deployed frontend serves the SPA entry point for a direct request to `/chat/:threadId`.

| Path | Screen or behavior |
| --- | --- |
| `/` | Session-aware entry point that leads to the chat workspace |
| `/sign-in`, `/sign-up` | Existing email authentication forms |
| `/chat` | Protected thread sidebar and conversation selection |
| `/chat/:threadId` | Protected thread sidebar, history, and composer |

## 2. Connect the sidebar and saved history

- [ ] Add typed chat API functions in `src/lib/chat-api.ts` using the existing `api` singleton. Use the backend's `id`, nullable `title`, `createdAt`, and `updatedAt` for thread summaries and the AI SDK `UIMessage` shape for history.
- [ ] Load the thread list when the protected workspace mounts. Render the API order, most recently updated first. Use `NavLink` for each thread with the active state derived from the URL. Display `Untitled chat` for null titles. Keep the sidebar usable on a narrow screen with a collapsible or stacked layout.
- [ ] Let **New chat** submit `POST /chat/threads` with an empty JSON object. While it is pending, disable the control to avoid duplicate creates. On success, add the returned thread to the list and navigate to its UUID. On error, keep the user on the current route and offer a retry.
- [ ] Treat the thread URL as the source of selection. Fetch history even when the thread is outside the sidebar's latest 25 results. Show a loading state and mount the conversation only after history loads. Ignore late results for an old thread or user so a request begun before navigation cannot replace the currently visible history.
- [ ] Use separate loading, empty, and error states for the sidebar and thread detail. On a successful turn, refresh the sidebar so the updated thread moves to the correct position. A sidebar refresh failure should leave the open conversation usable.

| Backend endpoint | Frontend owner | How it is used |
| --- | --- | --- |
| `GET /chat/threads` | Chat layout | Load the latest 25 summaries by default and refresh ordering after a committed turn |
| `POST /chat/threads` | Chat layout | Create an untitled thread and navigate to the returned ID |
| `GET /chat/threads/{thread_id}/messages` | Thread page | Load canonical UI messages, in saved order, on open or reload |
| `POST /chat/stream` | AI SDK transport | Stream the latest user message's assistant reply as SSE |

## 3. Use the AI SDK for authenticated streaming

- [ ] Add compatible versions of `ai` and `@ai-sdk/react` with pnpm when implementing this step. Honor the repository's seven-day minimum release age and commit the resulting lockfile. Use `useChat` from `@ai-sdk/react` and `DefaultChatTransport` from `ai`. The transport consumes the backend's AI SDK UI SSE protocol. [AI SDK transport](https://ai-sdk.dev/docs/ai-sdk-ui/transport) · [useChat reference](https://ai-sdk.dev/docs/reference/ai-sdk-ui/use-chat)
- [ ] In `src/lib/chat-transport.ts`, configure the endpoint from `env.apiBaseUrl` and use `prepareSendMessagesRequest` to send the shape below. Pass the active route UUID as the chat ID. Resolve the current token through `supabase.auth.getSession()` for every send and attach it as a bearer header. If Supabase has no session, surface a sign-in state without opening the stream. Keep the token out of React props, request bodies, URLs, and logs.
- [ ] Let the SDK consume the streaming `Response` incrementally. Use the existing JSON client for list, create, and history, where buffering the full response is appropriate. If explicit HTTP status handling is needed for streaming, supply a thin transport fetch adapter that passes the SDK's abort signal through, preserves the body of successful responses for the SDK, and maps non-success responses into the existing `ApiError` shape.
- [ ] Mount one conversation instance per authenticated user and thread. Pass saved history to `useChat` as initial `messages` and key the component by thread ID. Abort an in-flight stream when leaving that conversation. Ignore stale completion callbacks after changing threads or signing out. Keep the SDK as the owner of the live message list and use history as the source of truth after reload. [AI SDK history loading](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-message-persistence)

```json
{
  "threadId": "<active-thread-uuid>",
  "messages": [
    {
      "id": "<stable-client-message-id>",
      "role": "user",
      "parts": [{ "type": "text", "text": "What is in this filing?" }]
    }
  ]
}
```

Send only the latest user message during the stub phase. The backend accepts the UI message shape and persists only that message and its reply. Generate each new message's ID once. Keep the same ID and canonical text parts for a retry of that turn. The backend uses the pair of thread UUID and user message ID to replay a committed reply without writing a duplicate.

Only treat a stream as successful when the SDK reports the backend's successful finish. An error, cancellation, disconnect, or stream end without a success marker should leave the outcome unconfirmed. On an unconfirmed turn, reload history before offering a retry. If the message was saved, show the saved user and assistant pair. Otherwise keep the draft and its original ID and allow the same turn to be sent again. Remove any optimistic copy or partial assistant text before resending. Editing the text creates a new ID. A known `409` conflict should prompt a reload so the user can see the already saved turn. [Backend retry and finish contract](todo_phase3_backend.md#3-follow-a-send-from-request-to-saved-history)

## 4. Build the message list and composer

- [ ] Implement the conversation in `src/components/chat/ChatConversation.tsx`. Use small child components for the message list and composer if the view grows. Render user and assistant text parts as text, with visible roles and preserved line breaks. Keep saved history accessible while an assistant reply is streaming.
- [ ] Use a labeled textarea in a native form and the existing shadcn Button for **Send**. Reject blank input and enforce the backend's 8,000-character per-message limit. Clear the composer after accepting a send and retain the submitted draft until the outcome is confirmed. Allow only one active send per thread.
- [ ] Use the SDK's `submitted` status for “Waiting for reply” and `streaming` for “Assistant is replying.” Put concise status text in a polite live region and keep the deltas out of the live region to avoid announcing every chunk. Scroll with new output when the user is already near the bottom. Leave the scroll position alone while they are reading past messages.
- [ ] Use existing Tailwind theme tokens and shadcn primitives. Show in-place guidance for failures. A `401` asks the user to sign in again and preserves the return URL, a `403` says the user lacks access, and a `404` says the thread could not be found. Keep a way back to the list. A `422` or connectivity problem should preserve the draft and explain the next action.

## Request and reload sequence

```mermaid
sequenceDiagram
    actor User
    participant UI as Protected React route
    participant Auth as Browser Supabase session
    participant API as FastAPI chat routes
    participant DB as Supabase Postgres

    User->>UI: Open chat workspace
    UI->>Auth: Wait for session restoration
    alt Signed out
        UI-->>User: Show sign-in and remember requested URL
    else Signed in
        UI->>API: GET /chat/threads
        API-->>UI: Thread summaries for this user
        User->>UI: Select New chat
        UI->>API: POST /chat/threads
        API-->>UI: New thread UUID
        UI->>API: Navigate to thread and GET messages
        API-->>UI: Saved history
        User->>UI: Submit message
        UI->>Auth: Read the current access token
        UI->>API: POST /chat/stream with token and latest UI message
        API-->>UI: SSE text deltas
        UI-->>User: Render the reply incrementally
        API->>DB: Save the user and assistant messages together
        alt Commit confirmed
            API-->>UI: SSE finish and DONE
            UI->>API: Refresh thread summaries
            User->>UI: Reload the same URL
            UI->>API: GET thread messages
            API-->>UI: Saved user message and assistant reply
        else Commit failed or outcome is unknown
            API-->>UI: Stream error or connection closes
            UI->>API: Reload saved history to check the outcome
            UI-->>User: Show the saved turn or allow retry with the same ID
        end
    end
```

## 5. Verify the vertical slice end to end

Use a test Supabase project with the Phase 3 backend migration applied. Point the frontend and backend at the same project, confirm `VITE_API_BASE_URL` reaches FastAPI, and include the frontend origin in the backend's allowed origins. Run `pnpm tsc --noEmit`, `pnpm lint`, and `pnpm build` from `frontend/`. Verify behavior in the browser with its Network panel. [Backend test-project checklist](todo_phase3_backend.md#4-verify-on-a-test-supabase-project)

| Check | Expected result |
| --- | --- |
| Open a thread deep link while signed out | The app waits for auth, shows sign-in, and returns to the same thread after authentication |
| Create a thread from the sidebar | One create request returns a UUID, the URL changes, and the new thread starts with empty history |
| Send one message | The request includes the current bearer token and the backend's `threadId` and `messages` fields. Waiting and streaming states appear, and assistant text arrives in multiple deltas |
| Reload and reopen from the sidebar | The same user and assistant messages appear in order from the history endpoint. Reload does not issue a new stream request |
| Switch threads while loading or streaming | The old response does not change the newly selected thread. Going back loads whichever turns the backend persisted |
| Interrupt a send and retry it | The app checks history first. It restores the saved reply or resends with the same message ID. A reload shows at most one saved pair for that ID |
| Open another user's thread and a valid unused UUID | The UI handles `403` and `404` with clear messages and preserves sidebar navigation |
| Sign out or switch accounts | Protected content disappears, and the next account sees only its own threads |

### Repository references

- [Phase 3 TODOs](todos.md#phase-3--chat-shell-vertical-slice-stubbed)
- [Phase 3 backend contract](todo_phase3_backend.md)
- [Existing React Router and session flow](../frontend/src/App.tsx)
- [Existing route guard](../frontend/src/components/RequireSession.tsx)
- [Existing JSON API client](../frontend/src/lib/api.ts)
