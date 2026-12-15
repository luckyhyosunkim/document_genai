from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from httpx import RequestError
from postgrest import AsyncPostgrestClient
from supabase import PostgrestAPIError

from app.chat.schemas import CitationTable, TextPart, ThreadSummary, UIMessage
from app.database.supabase import create_service_role_client, create_user_client
from app.grounding.tables import structured_table, table_for_quote

THREAD_COLUMNS = "id,title,created_at,updated_at"
MESSAGE_COLUMNS = "id,position,role,content,message_json"


@asynccontextmanager
async def _database(
    access_token: str | None = None,
) -> AsyncIterator[AsyncPostgrestClient]:
    client = (
        await create_service_role_client()
        if access_token is None
        else await create_user_client(access_token)
    )
    try:
        async with client.auth, client.postgrest as db:
            yield db
    except (PostgrestAPIError, RequestError) as exc:
        raise HTTPException(502, "Chat storage is unavailable") from exc


def _message(row: dict) -> UIMessage:
    if row["message_json"] is not None:
        return UIMessage.model_validate(row["message_json"])
    return UIMessage(
        id=row["id"],
        role=row["role"],
        parts=[TextPart(type="text", text=row["content"])],
    )


async def list_threads(
    token: str,
    owner: UUID,
    limit: int,
    before_updated_at: datetime | None,
    before_id: UUID | None,
) -> list[ThreadSummary]:
    async with _database(token) as db:
        query = (
            db.from_("chat_threads")
            .select(THREAD_COLUMNS)
            .eq("user_id", str(owner))
            .order("updated_at", desc=True)
            .order("id", desc=True)
        )
        if before_updated_at is not None and before_id is not None:
            timestamp = before_updated_at.isoformat()
            query = query.or_(
                f"updated_at.lt.{timestamp},and(updated_at.eq.{timestamp},id.lt.{before_id})"
            )
        response = await query.limit(limit).execute()
    return [ThreadSummary.model_validate(row) for row in response.data]


async def citation_table(
    document_id: UUID, chunk_id: UUID, quote: str, row_id: int | None = None
) -> CitationTable | None:
    async with _database() as db:
        if row_id is not None:
            source = await (
                db.from_("document_chunks")
                .select("revision_id,table_id,metadata,content")
                .eq("id", str(chunk_id))
                .eq("document_id", str(document_id))
                .limit(1)
                .execute()
            )
            if not source.data:
                return None
            chunk = source.data[0]
            lines = chunk["content"].splitlines()
            refs = chunk["metadata"].get("line_refs", {})
            if not any(
                ref["row"] == row_id and lines[int(line) - 1].strip() == quote
                for line, ref in refs.items()
            ):
                return None
            result = await (
                db.from_("document_tables")
                .select("data")
                .eq("id", chunk["table_id"])
                .eq("revision_id", chunk["revision_id"])
                .limit(1)
                .execute()
            )
            if not result.data:
                return None
            return structured_table(result.data[0]["data"], row_id)
        document = await (
            db.from_("source_documents")
            .select("markdown")
            .eq("id", str(document_id))
            .limit(1)
            .execute()
        )
        if document.data:
            table = table_for_quote(document.data[0]["markdown"], quote)
            if table is not None:
                return table
        chunk = await (
            db.from_("document_chunks")
            .select("content")
            .eq("id", str(chunk_id))
            .eq("document_id", str(document_id))
            .limit(1)
            .execute()
        )
    if not chunk.data:
        return None
    return table_for_quote(chunk.data[0]["content"], quote)


async def create_thread(token: str, owner: UUID, title: str | None) -> ThreadSummary:
    async with _database(token) as db:
        response = await (
            db.from_("chat_threads")
            .insert({"user_id": str(owner), "title": title})
            .select(THREAD_COLUMNS)
            .single()
            .execute()
        )
    return ThreadSummary.model_validate(response.data)


async def rename_thread(
    token: str, owner: UUID, thread_id: UUID, title: str
) -> ThreadSummary:
    async with _database(token) as db:
        response = await (
            db.from_("chat_threads")
            .update({"title": title})
            .eq("id", str(thread_id))
            .eq("user_id", str(owner))
            .select(THREAD_COLUMNS)
            .execute()
        )
    if not response.data:
        raise HTTPException(404, "Thread not found")
    return ThreadSummary.model_validate(response.data[0])


async def delete_thread(token: str, owner: UUID, thread_id: UUID) -> None:
    async with _database(token) as db:
        response = await (
            db.from_("chat_threads")
            .delete()
            .eq("id", str(thread_id))
            .eq("user_id", str(owner))
            .select("id")
            .execute()
        )
    if not response.data:
        raise HTTPException(404, "Thread not found")


async def require_thread_owner(thread_id: UUID, owner: UUID) -> None:
    async with _database() as db:
        response = await (
            db.from_("chat_threads")
            .select("user_id")
            .eq("id", str(thread_id))
            .execute()
        )
    if not response.data:
        raise HTTPException(404, "Thread not found")
    if response.data[0]["user_id"] != str(owner):
        raise HTTPException(403, "Thread access denied")


async def read_history(token: str, thread_id: UUID) -> list[UIMessage]:
    messages: list[UIMessage] = []
    position = -1
    async with _database(token) as db:
        while True:
            response = await (
                db.from_("chat_messages")
                .select(MESSAGE_COLUMNS)
                .eq("thread_id", str(thread_id))
                .gt("position", position)
                .order("position")
                .limit(200)
                .execute()
            )
            if not response.data:
                break
            messages.extend(_message(row) for row in response.data)
            position = response.data[-1]["position"]

        visible = await (
            db.from_("chat_threads").select("id").eq("id", str(thread_id)).execute()
        )
        if not visible.data:
            raise HTTPException(404, "Thread not found")
    return messages


async def read_recent_history(token: str, thread_id: UUID) -> list[UIMessage]:
    async with _database(token) as db:
        response = await (
            db.from_("chat_messages")
            .select(MESSAGE_COLUMNS)
            .eq("thread_id", str(thread_id))
            .order("position", desc=True)
            .limit(10)
            .execute()
        )
    return [_message(row) for row in reversed(response.data)]


async def find_saved_reply(
    token: str, thread_id: UUID, user: UIMessage
) -> UIMessage | None:
    async with _database(token) as db:
        response = await (
            db.from_("chat_messages")
            .select(MESSAGE_COLUMNS)
            .eq("thread_id", str(thread_id))
            .eq("role", "user")
            .eq("message_json->>id", user.id)
            .execute()
        )
        if not response.data:
            return None
        row = response.data[0]
        if _message(row) != user:
            raise HTTPException(409, "Message ID already used for different content")
        reply = await (
            db.from_("chat_messages")
            .select(MESSAGE_COLUMNS)
            .eq("thread_id", str(thread_id))
            .eq("position", row["position"] + 1)
            .eq("role", "assistant")
            .execute()
        )
        if not reply.data:
            raise HTTPException(502, "Saved reply is unavailable")
        return _message(reply.data[0])


async def save_turn(
    thread_id: UUID, owner: UUID, user: UIMessage, reply: UIMessage
) -> UIMessage:
    async with _database() as db:
        response = await db.rpc(
            "commit_chat_turn",
            {
                "p_thread_id": str(thread_id),
                "p_owner_id": str(owner),
                "p_user_message": user.model_dump(mode="json"),
                "p_assistant_message": reply.model_dump(mode="json"),
                "p_user_content": user.content,
                "p_assistant_content": reply.content,
            },
        ).execute()
    return UIMessage.model_validate(response.data)
