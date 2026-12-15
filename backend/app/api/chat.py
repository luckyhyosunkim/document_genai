from datetime import datetime
from typing import Annotated
from uuid import UUID

from app.auth.dependencies import bearer_scheme, get_current_user
from app.chat.schemas import (
    CitationContext,
    MessageHistory,
    StreamRequest,
    ThreadCreate,
    ThreadSummary,
    ThreadUpdate,
)
from app.chat.stream import STREAM_HEADER, stream_reply
from app.database import chats
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Security
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from supabase_auth.types import User

router = APIRouter(prefix="/chat", tags=["chat"])
CurrentUser = Annotated[User, Depends(get_current_user)]
Credentials = Annotated[HTTPAuthorizationCredentials, Security(bearer_scheme)]


@router.get("/threads")
async def list_threads(
    user: CurrentUser,
    credentials: Credentials,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    before_updated_at: Annotated[datetime | None, Query()] = None,
    before_id: Annotated[UUID | None, Query()] = None,
) -> list[ThreadSummary]:
    if (before_updated_at is None) != (before_id is None):
        raise HTTPException(422, "Both thread cursor fields are required")
    return await chats.list_threads(
        credentials.credentials, UUID(user.id), limit, before_updated_at, before_id
    )


@router.post("/threads", status_code=201)
async def create_thread(
    body: ThreadCreate, user: CurrentUser, credentials: Credentials
) -> ThreadSummary:
    return await chats.create_thread(
        credentials.credentials, UUID(user.id), body.title or None
    )


@router.patch("/threads/{thread_id}")
async def update_thread(
    thread_id: UUID,
    body: ThreadUpdate,
    user: CurrentUser,
    credentials: Credentials,
) -> ThreadSummary:
    return await chats.rename_thread(
        credentials.credentials, UUID(user.id), thread_id, body.title
    )


@router.delete("/threads/{thread_id}", status_code=204)
async def delete_thread(
    thread_id: UUID, user: CurrentUser, credentials: Credentials
) -> None:
    await chats.delete_thread(credentials.credentials, UUID(user.id), thread_id)


@router.get("/citations/{chunk_id}")
async def citation_context(
    chunk_id: UUID,
    _user: CurrentUser,
    document_id: Annotated[UUID, Query()],
    quote: Annotated[str, Query(min_length=8, max_length=2000)],
    row_id: Annotated[int | None, Query(ge=0)] = None,
) -> CitationContext:
    return CitationContext(
        table=await chats.citation_table(document_id, chunk_id, quote, row_id)
    )


@router.get("/threads/{thread_id}/messages")
async def message_history(
    thread_id: UUID, user: CurrentUser, credentials: Credentials
) -> MessageHistory:
    await chats.require_thread_owner(thread_id, UUID(user.id))
    return MessageHistory(
        messages=await chats.read_history(credentials.credentials, thread_id)
    )


@router.post("/stream", response_class=StreamingResponse)
async def chat_stream(
    body: StreamRequest, request: Request, user: CurrentUser, credentials: Credentials
) -> StreamingResponse:
    owner = UUID(user.id)
    await chats.require_thread_owner(body.thread_id, owner)
    message = body.messages[-1]
    saved = await chats.find_saved_reply(
        credentials.credentials, body.thread_id, message
    )
    return StreamingResponse(
        stream_reply(
            request, body.thread_id, owner, credentials.credentials, message, saved
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", STREAM_HEADER: "v1"},
    )
