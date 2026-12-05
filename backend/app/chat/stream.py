import asyncio
import json
import logging
from collections.abc import AsyncIterator
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException, Request
from pydantic import ValidationError

from app.chat.schemas import TextPart, UIMessage
from app.database.chats import save_turn

logger = logging.getLogger(__name__)

STREAM_HEADER = "x-vercel-ai-ui-message-stream"
STUB_CHUNKS = (
    "This is a stubbed reply. ",
    "Filing retrieval will be added ",
    "in a later phase.",
)


def _event(kind: str, **fields: str) -> str:
    return f"data: {json.dumps({'type': kind, **fields})}\n\n"


async def stream_reply(
    request: Request,
    thread_id: UUID,
    owner: UUID,
    user: UIMessage,
    saved: UIMessage | None,
) -> AsyncIterator[str]:
    reply = saved or UIMessage(
        id=str(uuid5(NAMESPACE_URL, f"document-genai/chat/{thread_id}/{user.id}")),
        role="assistant",
        parts=[TextPart(type="text", text="".join(STUB_CHUNKS))],
    )
    yield _event("start", messageId=reply.id)
    for index, part in enumerate(reply.parts):
        text_id = f"{reply.id}:{index}"
        yield _event("text-start", id=text_id)
        chunks = STUB_CHUNKS if saved is None else (part.text,)
        for chunk in chunks:
            await asyncio.sleep(0.05)
            yield _event("text-delta", id=text_id, delta=chunk)
        yield _event("text-end", id=text_id)

    if await request.is_disconnected():
        return

    if saved is None:
        try:
            committed = await save_turn(thread_id, owner, user, reply)
            if committed != reply:
                raise HTTPException(
                    409, "The saved reply differs from the streamed reply"
                )
        except (HTTPException, ValidationError) as exc:
            logger.warning(
                "Chat turn could not be confirmed for thread %s (%s)",
                thread_id,
                type(exc).__name__,
            )
            yield _event(
                "error", errorText="Could not save this turn. Reload history or retry."
            )
            yield "data: [DONE]\n\n"
            return

    yield _event("finish", finishReason="stop")
    yield "data: [DONE]\n\n"
