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
        self.agent_calls = []
        self.racing_reply = None
        self.filing_chunk = None
        self.filing_table = None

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
            if params.get("order") == "position.desc":
                rows = sorted(rows, key=lambda row: row["position"], reverse=True)[:10]
            return Response(200, json=rows)

        if path == "/rest/v1/document_chunks" and self.filing_chunk is not None:
            assert service_role
            assert params["id"] == f"eq.{OWNER}"
            assert params["document_id"] == f"eq.{THREAD}"
            return Response(200, json=[self.filing_chunk])
        if path == "/rest/v1/document_tables" and self.filing_table is not None:
            assert service_role
            assert params["id"] == f"eq.{self.filing_chunk['table_id']}"
            assert params["revision_id"] == f"eq.{self.filing_chunk['revision_id']}"
            return Response(200, json=[{"data": self.filing_table}])

        assert path == "/rest/v1/rpc/commit_chat_turn" and service_role
        self.commits += 1
        if self.fail_commit:
            return Response(409, json={"code": "PT409", "message": "Conflict"})
        body = json.loads(request.content)
        assert body["p_thread_id"] == THREAD and body["p_owner_id"] == OWNER
        if self.racing_reply is not None:
            body["p_assistant_message"] = self.racing_reply
            body["p_assistant_content"] = self.racing_reply["parts"][0]["text"]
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
    from app.chat import orchestrator
    from app.chat.schemas import CitationData, CitationPart, TextPart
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

    async def answer(question, history, report):
        database.agent_calls.append((question, history))
        for stage in (
            "preparing",
            "searching",
            "reviewing",
            "reviewing",
            "preparing",
            "checking",
        ):
            report(stage)
        return [
            TextPart(type="text", text="Apple reported net sales. [1]"),
            CitationPart(
                id="citation-1",
                data=CitationData.model_validate(
                    {
                        "number": 1,
                        "chunkId": OWNER,
                        "documentId": THREAD,
                        "accessionNumber": "0000320193-25-000079",
                        "ticker": "AAPL",
                        "form": "10-K",
                        "filingDate": "2025-10-31",
                        "reportDate": "2025-09-27",
                        "fiscalYear": 2025,
                        "sourceUrl": "https://www.sec.gov/filing",
                        "section": "Revenue",
                        "pages": [],
                        "quote": "The following table shows net sales by category",
                    }
                ),
            ),
        ]

    monkeypatch.setattr(orchestrator, "answer_question", answer)
    with TestClient(app) as http:
        yield http, database


def test_structured_citation_resolves_archived_row_from_chunk(api):
    http, database = api
    quote = "| r9 · Google Cloud | 33,088 USD millions | 43,229 USD millions |"
    database.filing_chunk = {
        "revision_id": OWNER,
        "table_id": OTHER,
        "content": f"Revenues by type\n{quote}",
        "metadata": {"line_refs": {"2": {"row": 9, "columns": [0, 1]}}},
    }
    database.filing_table = {
        "title": "Revenues by type",
        "headers": ["FY2023", "FY2024"],
        "notes": [],
        "rows": [
            {
                "id": 9,
                "label": "Google Cloud",
                "group": "",
                "cells": [
                    {
                        "display": number,
                        "unit": "USD millions",
                        "status": "corroborated",
                    }
                    for number in ("33,088", "43,229")
                ],
            }
        ],
    }
    url = f"/chat/citations/{OWNER}"
    params = {"document_id": THREAD, "quote": quote, "row_id": 9}
    response = http.get(url, params=params, headers=HEADERS)
    assert response.status_code == 200
    table = response.json()["table"]
    assert table["citedRow"] == 0
    assert table["headers"] == ["Category", "FY2023", "FY2024"]
    assert table["rows"] == [["Google Cloud", "33,088", "43,229"]]
    params["row_id"] = 10
    assert http.get(url, params=params, headers=HEADERS).json() == {"table": None}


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
    stages = [part for part in parts if part["type"] == "data-turn-status"]
    assert all(part["transient"] for part in stages)
    assert [part["data"]["stage"] for part in stages] == [
        "reading",
        "preparing",
        "searching",
        "reviewing",
        "preparing",
        "checking",
        "saving",
    ]
    assert parts[: len(stages)] == stages
    parts = parts[len(stages) :]
    assert streamed.headers["x-vercel-ai-ui-message-stream"] == "v1"
    assert streamed.text.endswith("data: [DONE]\n\n")
    assert [part["type"] for part in parts] == [
        "start",
        "text-start",
        "text-delta",
        "text-end",
        "data-citation",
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
    assert history[1]["parts"][1] == parts[-2]
    assert parts[-2]["data"]["chunkId"] == OWNER
    replay = http.post("/chat/stream", headers=HEADERS, json=STREAM_BODY)
    assert events(replay) == parts and database.commits == 1
    assert database.agent_calls == [("Show the filing.", [])]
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
    parts = [part for part in events(response) if part["type"] != "data-turn-status"]
    assert parts[0]["data"]["code"] == "save_unconfirmed"
    assert [part["type"] for part in parts] == ["data-turn-error", "error"]
    assert not database.rows


@pytest.mark.parametrize("code", ["grounding_failed", "retrieval_failed"])
def test_generation_failure_does_not_stream_or_save_a_reply(api, monkeypatch, code):
    from app.chat import orchestrator
    from app.chat.progress import RetrievalError
    from app.grounding.validator import GroundingError

    async def fail(*args):
        error = GroundingError if code == "grounding_failed" else RetrievalError
        raise error("Unverified private candidate text")

    monkeypatch.setattr(orchestrator, "answer_question", fail)
    http, database = api
    response = http.post("/chat/stream", headers=HEADERS, json=STREAM_BODY)
    parts = [part for part in events(response) if part["type"] != "data-turn-status"]
    assert parts[0]["data"]["code"] == code
    assert [part["type"] for part in parts] == ["data-turn-error", "error"]
    assert "Unverified private candidate text" not in response.text
    assert database.commits == 0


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


def test_streams_the_winning_committed_reply_after_a_race(api):
    http, database = api
    database.racing_reply = {
        "id": "racing-reply",
        "role": "assistant",
        "parts": [{"type": "text", "text": "Reply from the first commit"}],
    }
    response = http.post("/chat/stream", headers=HEADERS, json=STREAM_BODY)
    assert (
        next(part for part in events(response) if part["type"] == "start")["messageId"]
        == "racing-reply"
    )
    assert "Reply from the first commit" in response.text
    assert "Apple reported" not in response.text


def test_follow_up_uses_only_the_last_five_saved_pairs(api):
    http, database = api
    for index in range(7):
        body = {**STREAM_BODY, "messages": [{**USER_MESSAGE, "id": f"message-{index}"}]}
        response = http.post("/chat/stream", headers=HEADERS, json=body)
        assert events(response)[-1]["type"] == "finish"
    history = database.agent_calls[-1][1]
    assert len(history) == 10
    assert [message.id for message in history[::2]] == [
        f"message-{index}" for index in range(1, 6)
    ]
