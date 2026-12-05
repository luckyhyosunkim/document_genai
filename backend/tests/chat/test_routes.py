import json
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient, MockTransport, Request, Response
from supabase import AsyncClientOptions, create_async_client

OWNER = "12345678-1234-4234-8234-123456789abc"
OTHER = "22345678-1234-4234-8234-123456789abc"
THREAD = "32345678-1234-4234-8234-123456789abc"
TOKEN = "header.payload.signature"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
USER_MESSAGE = {
    "id": "user-message",
    "role": "user",
    "parts": [{"type": "text", "text": "Show the filing."}],
}
STREAM_BODY = {"threadId": THREAD, "messages": [USER_MESSAGE]}
THREAD_ROW = {
    "id": THREAD,
    "title": None,
    "created_at": "2026-01-01T12:00:00Z",
    "updated_at": "2026-01-01T12:00:00Z",
}


class MockSupabase:
    def __init__(self):
        self.thread_owner = OWNER
        self.rows = []
        self.commits = 0
        self.fail_commit = False

    def handle(self, request: Request) -> Response:
        path = request.url.path
        params = request.url.params
        if path == "/auth/v1/user":
            if request.headers["authorization"] != f"Bearer {TOKEN}":
                return Response(403, json={"message": "Invalid JWT"})
            return Response(
                200,
                json={
                    "id": OWNER,
                    "aud": "authenticated",
                    "created_at": THREAD_ROW["created_at"],
                    "app_metadata": {},
                    "user_metadata": {},
                },
            )

        service_role = request.headers["apikey"] == "service-role"
        bearer = "service-role" if service_role else TOKEN
        assert request.headers["authorization"] == f"Bearer {bearer}"

        if path == "/rest/v1/chat_threads":
            if service_role:
                assert params["select"] == "user_id"
                assert params["id"] == f"eq.{THREAD}"
                return Response(
                    200,
                    json=[{"user_id": self.thread_owner}] if self.thread_owner else [],
                )
            if request.method == "POST":
                assert json.loads(request.content) == {"user_id": OWNER, "title": None}
                return Response(201, json=THREAD_ROW)
            if "user_id" in params:
                assert params["user_id"] == f"eq.{OWNER}"
                assert params["order"] == "updated_at.desc,id.desc"
                assert params["limit"] == "25"
            return Response(
                200, json=[THREAD_ROW] if self.thread_owner == OWNER else []
            )

        if path == "/rest/v1/chat_messages":
            assert not service_role
            assert params["thread_id"] == f"eq.{THREAD}"
            rows = self.rows
            if "message_json->>id" in params:
                rows = [
                    row
                    for row in rows
                    if row["role"] == "user"
                    and params["message_json->>id"] == f"eq.{row['message_json']['id']}"
                ]
            if "position" in params:
                kind, position = params["position"].split(".")
                if kind == "gt":
                    rows = [row for row in rows if row["position"] > int(position)]
                else:
                    rows = [row for row in rows if row["position"] == int(position)]
            return Response(200, json=rows)

        assert path == "/rest/v1/rpc/commit_chat_turn" and service_role
        self.commits += 1
        if self.fail_commit:
            return Response(409, json={"code": "PT409", "message": "Conflict"})
        body = json.loads(request.content)
        assert body["p_thread_id"] == THREAD and body["p_owner_id"] == OWNER
        for position, role in enumerate(("user", "assistant"), start=len(self.rows)):
            self.rows.append(
                {
                    "id": THREAD,
                    "position": position,
                    "role": role,
                    "content": body[f"p_{role}_content"],
                    "message_json": body[f"p_{role}_message"],
                }
            )
        return Response(200, json=body["p_assistant_message"])


@pytest.fixture
def api(monkeypatch):
    for name, value in {
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_ANON_KEY": "anon",
        "SUPABASE_SERVICE_ROLE_KEY": "service-role",
        "DATABASE_URL": "postgresql://localhost/test",
        "OPENAI_API_KEY": "test",
        "OPENAI_EMBEDDING_MODEL": "test",
        "OPENAI_EMBEDDING_DIMENSIONS": "1536",
        "ALLOWED_ORIGINS": "http://localhost:5173",
    }.items():
        monkeypatch.setenv(name, value)
    from app.auth import dependencies
    from app.database import chats
    from app.main import app

    database = MockSupabase()

    async def client(key, token):
        return await create_async_client(
            "https://example.supabase.co",
            key,
            options=AsyncClientOptions(
                headers={"Authorization": f"Bearer {token}"},
                auto_refresh_token=False,
                persist_session=False,
                httpx_client=AsyncClient(transport=MockTransport(database.handle)),
            ),
        )

    async def user_client(token):
        return await client("anon", token)

    async def service_client():
        return await client("service-role", "service-role")

    monkeypatch.setattr(dependencies, "create_user_client", user_client)
    monkeypatch.setattr(chats, "create_user_client", user_client)
    monkeypatch.setattr(chats, "create_service_role_client", service_client)
    with TestClient(app) as http:
        yield http, database


def test_threads_use_verified_owner_and_serialize_dates(api):
    http, _ = api
    created = http.post(
        "/chat/threads", headers=HEADERS, json={"title": "  ", "user_id": OTHER}
    )
    assert created.status_code == 201
    assert created.json() == {
        "id": THREAD,
        "title": None,
        "createdAt": THREAD_ROW["created_at"],
        "updatedAt": THREAD_ROW["updated_at"],
    }
    assert http.get("/chat/threads", headers=HEADERS).json() == [created.json()]
    assert http.get(f"/chat/threads/{THREAD}/messages", headers=HEADERS).json() == {
        "messages": []
    }


@pytest.mark.parametrize(("owner", "expected"), [(OTHER, 403), (None, 404)])
def test_thread_denial_precedes_streaming(api, owner, expected):
    http, database = api
    database.thread_owner = owner
    history = http.get(f"/chat/threads/{THREAD}/messages", headers=HEADERS)
    stream = http.post("/chat/stream", headers=HEADERS, json=STREAM_BODY)
    assert history.status_code == stream.status_code == expected
    assert "x-vercel-ai-ui-message-stream" not in stream.headers
    assert database.commits == 0


def test_auth_and_input_validation(api):
    http, database = api
    assert http.post("/chat/stream", json=STREAM_BODY).status_code == 401
    rejected = http.post(
        "/chat/stream", json=STREAM_BODY, headers={"Authorization": "Bearer a.b.c"}
    )
    assert rejected.status_code == 401
    malformed = http.post(
        "/chat/stream", headers=HEADERS, json={**STREAM_BODY, "messages": []}
    )
    assert malformed.status_code == 422
    assert database.commits == 0


def events(response):
    return [
        json.loads(frame[6:])
        for frame in response.text.split("\n\n")
        if frame.startswith("data: {")
    ]


def test_stream_saved_history_and_replay(api):
    http, database = api
    streamed = http.post("/chat/stream", headers=HEADERS, json=STREAM_BODY)
    parts = events(streamed)
    assert streamed.headers["x-vercel-ai-ui-message-stream"] == "v1"
    assert streamed.text.endswith("data: [DONE]\n\n")
    assert [part["type"] for part in parts] == [
        "start",
        "text-start",
        "text-delta",
        "text-delta",
        "text-delta",
        "text-end",
        "finish",
    ]
    history = http.get(f"/chat/threads/{THREAD}/messages", headers=HEADERS).json()[
        "messages"
    ]
    assert history[0] == USER_MESSAGE
    assert history[1]["id"] == parts[0]["messageId"]
    assert history[1]["parts"][0]["text"] == "".join(
        part["delta"] for part in parts if part["type"] == "text-delta"
    )
    replay = http.post("/chat/stream", headers=HEADERS, json=STREAM_BODY)
    assert events(replay)[0] == parts[0] and database.commits == 1
    assert len(database.rows) == 2
    different = {**USER_MESSAGE, "parts": [{"type": "text", "text": "Changed"}]}
    conflict = http.post(
        "/chat/stream", headers=HEADERS, json={**STREAM_BODY, "messages": [different]}
    )
    assert conflict.status_code == 409


def test_failed_write_has_no_success_event(api):
    http, database = api
    database.fail_commit = True
    response = http.post("/chat/stream", headers=HEADERS, json=STREAM_BODY)
    kinds = [part["type"] for part in events(response)]
    assert kinds[-1] == "error" and "finish" not in kinds
    assert not database.rows


def test_existing_history_without_message_json(api):
    http, database = api
    database.rows = [
        {
            "id": THREAD,
            "position": 0,
            "role": "user",
            "content": "Earlier",
            "message_json": None,
        }
    ]
    history = http.get(f"/chat/threads/{THREAD}/messages", headers=HEADERS)
    assert history.json() == {
        "messages": [
            {
                "id": str(UUID(THREAD)),
                "role": "user",
                "parts": [{"type": "text", "text": "Earlier"}],
            },
        ]
    }
